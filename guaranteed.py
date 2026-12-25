"""How much can a position be sure to earn, whatever the price does, as long as it does not jump?

Some contracts pay $1 if a price reaches a level in time (a touch), or one level before another (a race). Beside them you can trade the thing itself, or a future
on it, at any time and at a cost. Is there a mix at today's quotes that is sure to make money? All contracts have to end at the same moment.

"Whatever the price does" sounds infinite. But nothing about these contracts is decided until the price reaches the next level below or above, or time runs out. So
every path without jumps becomes a walk on a small graph:

    node = (levels reached below, levels reached above, the level where the price stands now)

With a fee, the best hedge can also depend on the way that led to a node, but only while the next level is closer than about twice the fee: then it can be
better to keep what one has. There, and only there, a node remembers the way too.

On that graph, `solve` finds one linear program's best answer: contracts to trade today and a hedge for every node, so that the worst ending is as good as possible.
`check` then walks every path again in exact fractions, because a rounding error of the solver must never pass for a profit.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from functools import cache

import highspy


@dataclass(frozen=True)
class Contract:
    """Pays $1 if YES. With both levels it is a race: YES if the price gets down to `low` before it gets up to `high`. With one level it is a touch."""
    name: str
    bid: float                          # what a seller gets and a buyer pays today, fees included
    ask: float
    low: float | None = None
    high: float | None = None

    @property
    def levels(self) -> set[float]:
        return {x for x in (self.low, self.high) if x is not None}

    def pays(self, level: float) -> bool:
        """Whether reaching this level first makes it a YES."""
        return level == self.low or (self.low is None and level == self.high)


@dataclass(frozen=True)
class Node:
    below: int                          # how many levels under the starting price have been reached
    above: int
    price: float
    before: tuple[float, ...] = ()      # where it stood before, if that matters


@dataclass(frozen=True)
class Step:
    start: Node
    end: Node | None                    # None: everything is decided, and the hedge is closed
    price: float
    yes: tuple[str, ...] = ()           # contracts that pay here


@dataclass
class Plan:
    profit: float                       # dollars that are left at the worst ending
    contracts: dict[str, float]         # positive bought, negative sold
    hedge: dict[Node, float]            # units of the thing itself held after each node, negative is short
    fair: dict[str, float]              # odds under which nobody can be sure of a profit. They explain the quotes if `profit` is zero
    steps: list[Step]


def graph(price: float, contracts: list[Contract], fee: float = 0.0) -> tuple[Node, list[Step]]:
    if len({c.name for c in contracts}) < len(contracts):
        raise ValueError("two contracts have the same name")
    for c in contracts:
        if not c.levels or not all(0 <= x < math.inf for x in c.levels):
            raise ValueError(f"{c.name}: a contract needs a level, and a level is a number from 0 up")
        if not -math.inf < c.bid <= c.ask < math.inf or c.bid > 1 or c.ask < 0:
            raise ValueError(f"{c.name}: quotes are in dollars for a contract that pays $1, and the bid is not above the offer")
    levels = sorted(set().union(*(c.levels for c in contracts)))
    if not 0 < price < math.inf or any((c.low is not None and price <= c.low) or (c.high is not None and price >= c.high) for c in contracts):
        raise ValueError("a contract is already decided at this price, or it is no price")
    marks = sorted({*levels, price})
    if any(b - a < 5e-8 * price for a, b in zip(marks, marks[1:])):    # the solver works with about nine digits
        raise ValueError("two levels, or a level and the price, are closer together than 0.000005% of the price")
    down, up = [x for x in reversed(levels) if x < price], [x for x in levels if x > price]
    near = lambda a, b: a * (1 + fee) > b * (1 - fee)
    start = Node(0, 0, price)
    steps, seen, todo = [], {start}, [start]
    while todo:
        n = todo.pop()
        hit = {*down[:n.below], *up[:n.above]}
        for i, side in enumerate((down, up)):
            k = (n.below, n.above)[i]
            if k == len(side):
                continue
            x, below, above, live = side[k], n.below + (i == 0), n.above + (i == 1), [c for c in contracts if not c.levels & hit]
            wait = any(near(a, x) for a in down[below:below + 1]) or any(near(x, b) for b in up[above:above + 1])
            child = Node(below, above, x, (*n.before, n.price) if wait else ())
            over = all(c.levels & {*hit, side[k]} for c in contracts)
            steps.append(Step(n, None if over else child, side[k], tuple(c.name for c in live if side[k] in c.levels and c.pays(side[k]))))
            if not over and child not in seen:
                if len(seen) > 5_000:
                    raise ValueError("too many levels, or too many that are closer together than about twice the fee")
                seen.add(child)
                todo.append(child)
        # Time runs out. What is still open pays nothing, and the hedge is worth least at one end of where the price can be.
        steps.append(Step(n, None, down[n.below] if n.below < len(down) else 0.0))
        if n.above < len(up):
            steps.append(Step(n, None, up[n.above]))
    return start, steps


def solve(price: float, contracts: list[Contract], fee: float = 0.0, size: float = 100.0) -> Plan:
    """The best plan with up to `size` of each contract. `fee` is what a dollar of the hedge costs, each time it is bought or sold."""
    if not (size >= .01 and 0 <= fee < 1):
        raise ValueError("a size is at least 0.01 contracts, and a fee is a share of the price, for example 0.001")
    start, steps = graph(price, contracts, fee)
    lp, inf = highspy.Highs(), highspy.kHighsInf
    lp.setOptionValue("output_flag", False)
    nodes, roof = list(dict.fromkeys(s.start for s in steps)), {s.start for s in steps if s.price > s.start.price}
    buy, sell = ({c.name: lp.addVariable(0, size) for c in contracts} for _ in range(2))
    wealth = {n: lp.addVariable(-inf, inf) for n in nodes}
    # The hedge is counted in dollars at today's price, because the solver refuses numbers below a billionth, and some coins cost less than a millionth.
    # For the same reason a fee near a price of zero is left out here. The exact check counts it.
    # If no level is left above, the price may rise without limit, so a short hedge is forbidden there.
    hold = {n: lp.addVariable(-inf if n in roof else 0, inf) for n in nodes}
    worst, first = lp.addVariable(-inf, inf), lp.addVariable(0, inf)
    lp.addConstr(first >= hold[start])
    lp.addConstr(first >= -1 * hold[start])
    lp.addConstr(wealth[start] <= sum((c.bid * sell[c.name] - c.ask * buy[c.name] for c in contracts), start=0 * worst) - fee * first)
    rows = []
    for s in steps:
        traded, after, cost = lp.addVariable(0, inf), hold[s.end] if s.end else 0 * worst, fee * s.price / price
        lp.addConstr(traded >= after - hold[s.start])
        lp.addConstr(traded >= hold[s.start] - after)
        gain = (s.price - s.start.price) / price * hold[s.start] + sum((buy[c] - sell[c] for c in s.yes), start=0 * worst)
        rows.append(lp.addConstr((wealth[s.end] if s.end else worst) <= wealth[s.start] + gain - (cost if cost > 1e-9 else 0) * traded))
    lp.maximize(worst)
    if lp.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError(f"the solver stopped: {lp.getModelStatus()}")
    odds = [abs(lp.getSolution().row_dual[r.index]) for r in rows]
    return Plan(lp.val(worst), {c.name: round(lp.val(buy[c.name]) - lp.val(sell[c.name]), 2) for c in contracts}, {n: lp.val(hold[n]) / price for n in nodes},
                {c.name: sum(p for p, s in zip(odds, steps) if c.name in s.yes) for c in contracts}, steps)


def check(plan: Plan, price: float, contracts: list[Contract], fee: float = 0.0, lot: float = 1e-6) -> Fraction:
    """What the plan keeps at the worst ending, in exact fractions, with the hedge rounded to `lot`."""
    q = lambda x: Fraction(str(x))
    have, hold = {k: q(v) for k, v in plan.contracts.items()}, {n: round(x / lot) * q(lot) for n, x in plan.hedge.items()}
    following = {n: [] for n in hold}
    for s in plan.steps:
        following[s.start].append(s)
    if any(x < 0 and not any(s.price > n.price for s in following[n]) for n, x in hold.items()):
        raise ValueError("a short hedge with no level above it can lose without limit")

    @cache                              # what can still be lost after a node is the same on every path to it
    def worst(n: Node) -> Fraction:
        ends = []
        for s in following[n]:
            after = hold[s.end] if s.end else Fraction(0)
            ends.append(hold[n] * (q(s.price) - q(n.price)) + sum((have[c] for c in s.yes), Fraction(0)) - q(fee) * q(s.price) * abs(after - hold[n]) + (worst(s.end) if s.end else 0))
        return min(ends)

    start = Node(0, 0, price)
    cash = sum((-have[c.name] * q(c.ask if have[c.name] > 0 else c.bid) for c in contracts), Fraction(0))
    return cash - q(fee) * q(price) * abs(hold[start]) + worst(start)
