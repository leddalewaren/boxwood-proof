"""Does it find what is there, refuse what is not, and keep its promise on real walks?"""
import math
import random
import re
from fractions import Fraction
from pathlib import Path

import highspy
import pytest

import example
from guaranteed import Contract, Node, check, graph, solve

race = lambda name, bid, ask, low, high: Contract(name, bid, ask, low=low, high=high)


@pytest.mark.parametrize("bid, price", [(.36, 48_000), (.90, 44_000), (.25, 48_000), (.10, 45_000)])
def test_one_race_is_worth_at_most_the_known_ceiling(bid, price):
    """Without costs the ceiling is (high - price) / (high - low), by Brown, Hobson and Rogers (2001)."""
    c = [race("r", bid, bid + .02, 40_000, 50_000)]
    assert solve(price, c).profit == pytest.approx(100 * max(0, bid - (50_000 - price) / 10_000), abs=1e-6)


def test_a_cheap_yes_is_a_bet_and_not_a_lock():
    """The hedge would cover it if either level is reached. If neither is, everything that was paid is gone."""
    assert solve(45_000, [race("r", .09, .10, 40_000, 50_000)]).profit == pytest.approx(0, abs=1e-6)


def test_a_race_inside_a_race_needs_no_hedge_at_first():
    """If 50,000 comes first, both are worthless together. If 45,000 comes first, the inner ones pay exactly what the outer ones can then be worth."""
    plan = solve(47_500, [race("outer", .30, .31, 40_000, 50_000), race("inner", .37, .38, 45_000, 50_000)])
    assert plan.contracts == {"outer": -100, "inner": 50} and plan.profit == pytest.approx(100 * .30 - 50 * .38, abs=1e-6)
    assert plan.hedge[Node(0, 0, 47_500)] == pytest.approx(0) and plan.hedge[Node(1, 0, 45_000)] == pytest.approx(-.01)


@pytest.mark.parametrize("unit", [1e-11, 1e-6, 1e6])
def test_the_answer_does_not_depend_on_what_one_unit_costs(unit):
    plan = solve(100 * unit, [race("r", .60, .61, 90 * unit, 110 * unit)], .0012)
    same = solve(100, [race("r", .60, .61, 90, 110)], .0012)
    assert plan.profit == pytest.approx(same.profit, abs=1e-6) and plan.hedge[Node(0, 0, 100 * unit)] == pytest.approx(same.hedge[Node(0, 0, 100)] / unit)


@pytest.mark.parametrize("sixth", [94, 94.9])
def test_twelve_races_are_checked_in_a_moment(sixth):
    """They have ten million paths, but fewer than 300 nodes. If two levels are closer than the fees, only the last step to them is remembered, not every path."""
    c = [race(f"r{i}", .5 - .02 * i, .52 - .02 * i, sixth if i == 5 else 99 - i, 101.5 + i) for i in range(12)]
    plan = solve(100, c, .0012)
    assert len(plan.hedge) < 300 and float(check(plan, 100, c, .0012)) == pytest.approx(plan.profit, abs=.02)


def test_refuses_a_ladder_with_steps_smaller_than_the_fees():
    """Every step would have to remember every way to it, and there are millions."""
    with pytest.raises(ValueError, match="closer together"):
        solve(100, [race(f"r{i}", .5, .52, 99.95 - i / 20, 100.05 + i / 20) for i in range(12)], .0012)


def test_nothing_above_means_no_short_hedge():
    """Selling "falls to 50" at 90 cents looks safe with a short position, until the price goes to 500."""
    plan = solve(100, [Contract("falls", .90, .91, low=50)])
    assert plan.profit == pytest.approx(0, abs=1e-6) and all(x >= -1e-9 for x in plan.hedge.values())


@pytest.mark.parametrize("price", [39_990, 40_000, 50_000, 50_010])
def test_refuses_a_contract_that_is_already_decided(price):
    with pytest.raises(ValueError):
        solve(price, [race("r", .5, .52, 40_000, 50_000)])


def test_a_touch_above_is_worth_at_most_price_over_level():
    """By hand: whoever sells it for 90 cents and holds 1/120 of the thing for each contract keeps 100 x (.90 - 100/120), even if the price falls to nothing."""
    plan = solve(100, [Contract("rises", .90, .91, high=120)])
    assert plan.profit == pytest.approx(100 * (.90 - 100 / 120), abs=1e-6) and plan.fair["rises"] == pytest.approx(100 / 120)


def test_a_level_next_to_zero_is_no_problem():
    """The fee for a trade down there is too small for the solver. It used to give up with an error of its own."""
    c = [Contract("ever below 0.05", .02, .03, low=.05), race("r", .60, .61, 90_000, 110_000)]
    plan = solve(101_250, c, .0012)
    assert plan.profit > 10 and float(check(plan, 101_250, c, .0012)) == pytest.approx(plan.profit, abs=.02)


def test_size_is_the_most_of_each_contract():
    plan = solve(48_000, [race("r", .36, .38, 40_000, 50_000)], size=30)
    assert plan.contracts == {"r": -30} and plan.profit == pytest.approx(30 * .16, abs=1e-6)


def test_the_second_check_does_not_trust_the_plan():
    """Take the hedge away, and it has to say what is lost: 100 contracts were sold at 36 cents, and each can cost a dollar."""
    c = [race("r", .36, .38, 40_000, 50_000)]
    plan = solve(48_000, c)
    plan.hedge = dict.fromkeys(plan.hedge, 0.0)
    assert check(plan, 48_000, c) == -64
    falls = [Contract("falls", .90, .91, low=50)]
    plan = solve(100, falls)
    plan.hedge = dict.fromkeys(plan.hedge, -1.0)
    with pytest.raises(ValueError):
        check(plan, 100, falls)


def test_a_plan_rounded_to_whole_contracts_can_be_checked_again():
    c = [race("outer", .24, .26, 40_000, 50_000), race("inner", .36, .38, 45_000, 50_000)]
    plan = solve(47_500, c, .0012)
    plan.contracts = {k: round(n) for k, n in plan.contracts.items()}
    assert plan.contracts == {"outer": -100, "inner": 51} and 4.5 < check(plan, 47_500, c, .0012) < plan.profit


def test_the_example_does_not_call_a_rounding_error_a_profit(capsys):
    """The solver finds a hundredth of a cent. Once the hedge is rounded to what can be traded, it is a loss."""
    example.show("at the edge", 48_000, [race("r", .657345, .667345, 41_700, 59_750)])
    assert "Too close to call" in capsys.readouterr().out


def follow(text: str, contracts: list[Contract]) -> tuple[Fraction, Fraction]:
    """What is left at worst, and what is promised. Both come from the printed lines alone, traded as a reader would, against an opponent who picks the path."""
    number = lambda x: Fraction(x.replace(",", ""))
    price, percent = (number(x) for x in re.search(r"The price is (\S+), and buying or selling the hedge costs (\S+)%", text).groups())
    trades = {name: number(n) * (1 if side == "buy" else -1) for side, n, name in re.findall(r"^  (buy|sell) (\S+) of (.+)$", text, re.M)}
    quotes = {name: [number(x) / 100 for x in re.search(re.escape(name) + r": bid (\S+)c, offered at (\S+)c", text).groups()] for name in trades}
    held = [Contract(c.name, 0, 1, *(None if x is None else Fraction(str(x)) for x in (c.low, c.high))) for c in contracts if c.name in trades]
    told, fee = {}, percent / 100       # "after 90 and 110, then 80": the first ones in any order, then one by one
    for when, side, units in re.findall(r"^  ((?:now|if|after).*): (?:be (short|long) (\S+) units|hold no hedge)$", text, re.M):
        first, *then = [[number(x) for x in part.split(" and ")] for part in re.sub(r"now|if | is reached first|after ", "", when).split(", then ") if part] or [[]]
        moment = frozenset(first), tuple(x for part in then for x in part)
        assert moment not in told, "two lines for one moment"
        told[moment] = number(units) * (-1 if side == "short" else 1) if side else Fraction(0)

    def worst(path: tuple, at: Fraction, cash: Fraction, had: Fraction) -> Fraction:
        has = next((told[m] for m in ((frozenset(path[:k]), path[k:]) for k in range(len(path) + 1)) if m in told), had)
        cash -= (has - had) * at + fee * at * abs(has - had)
        close = lambda x, cash: cash + has * x - fee * x * abs(has)
        left = {x for c in held for x in c.levels} - set(path)
        below, above = max((x for x in left if x < price), default=None), min((x for x in left if x > price), default=None)
        ends = [close(x, cash) for x in (at, below or Fraction(0), above or 1000 * price)]                      # time is up, anywhere up to the next levels
        for x in (x for x in (below, above) if x is not None):
            got = cash + sum(trades[c.name] for c in held if not c.levels & set(path) and yes(c, x))
            ends.append(close(x, got) if all(c.levels & {*path, x} for c in held) else worst((*path, x), x, got, has))
        return min(ends)
    return worst((), price, -sum(n * quotes[k][n > 0] for k, n in trades.items()), Fraction(0)), number(re.search(r"at least \$(\S+) is left", text)[1])


def typed(seed: int) -> tuple[float, list[Contract]]:
    """What somebody could type: a coin, a share or an index at any price, levels far away or closer than the fees, quotes near a fair one or far off."""
    r, out = random.Random(seed), []
    price, near = r.choice([47_500, 101_250.5, 187.32, 5.25, .62, .0123, 1.7e-8, 2.5e7, 1.2e9]), r.random() < .4
    for i in range(r.randint(1, 4)):
        low, high = (float(f"{price * (1 + side * r.choice([.0002, .001, .002, .0025, .01, .1] if near else [.02, .05, .1, .2, .5])):.7g}") for side in (-1, 1))
        kind = r.choice(["race", "race", "race", "down", "up"])
        fair = {"race": (high - price) / (high - low), "up": price / high, "down": r.random()}[kind]
        bid = round(min(.98, max(.01, r.gauss(fair, r.choice([.003, .03, .2])))), r.choice([2, 3, 4]))
        out.append(Contract(f"{kind} {i}", bid, round(bid + r.choice([0, .001, .01]), 4), low if kind != "up" else None, high if kind != "down" else None))
    return price, out


@pytest.mark.parametrize("seed", range(250))
def test_what_the_example_prints_is_true(seed, capsys):
    price, contracts = typed(seed)
    example.show("", price, contracts)
    text, to_100 = capsys.readouterr().out, lambda x: x and x * 100 / price                                     # the solver refuses very small numbers
    if "at least" in text:
        left, promised = follow(text, contracts)
        assert promised <= left < promised + Fraction(1, 100) and " 0 of " not in text
        return
    best = by_brute_force(100, [Contract(c.name, c.bid, c.ask, to_100(c.low), to_100(c.high)) for c in contracts], example.FEE)
    if "Too close" in text:
        assert best == pytest.approx(float(re.search(r"sure of \$(\S+)\. ", text)[1]), abs=1e-3) and best > 0
        return
    assert best < 1e-4
    for c in contracts:
        assert c.bid - 1e-9 <= float(re.search(re.escape(c.name) + r" ([\d.e-]+)%", text)[1]) / 100 <= c.ask + 1e-9


def test_a_hedge_that_has_to_be_given_up_gets_a_line(capsys):
    """Together these two lose only if 130 comes first and 90 later. Whoever is still long on that way down, because nobody said otherwise, pays twice."""
    contracts = [race("90 before 130", .36, .37, 90, 130), Contract("ever below 90", .76, .77, low=90)]
    example.show("", 100, contracts)
    text, line = capsys.readouterr().out, "  if 130 is reached first: hold no hedge\n"
    left, promised = follow(text, contracts)
    assert line in text and left >= promised > 13 and follow(text.replace(line, ""), contracts)[0] < 0


def test_the_readme_shows_what_the_program_prints(capsys):
    example.show("2. Two races. Nothing has to be hedged until the inner one is over", 47_500, [race("40,000 before 50,000", .24, .26, 40_000, 50_000), race("45,000 before 50,000", .36, .38, 45_000, 50_000)])
    assert capsys.readouterr().out.strip() in Path(__file__).with_name("README.md").read_text()


def test_a_line_for_each_way_to_get_there(capsys):
    """After 90 the short hedge depends on whether 110 came before. Both lines used to begin with "if 90 is reached first"."""
    contracts = [race("a", .60, .61, 90, 110), race("b", .60, .61, 80, 120), race("c", .52, .53, 70, 130)]
    example.show("", 100, contracts)
    lines = [x.split(":")[0].strip() for x in capsys.readouterr().out.splitlines() if x.startswith(("  now", "  if", "  after"))]
    assert "if 90 is reached first" in lines and "after 110, then 90" in lines and len(set(lines)) == len(lines)


fine = race("r", .60, .61, 90, 110)


@pytest.mark.parametrize("price, contracts, more", [
    (100, [fine, race("r", .30, .31, 95, 110)], {}),                    # with one name they would be traded as one, and $36.75 would be missed
    (100, [race("bid above the offer", .55, .50, 90, 110)], {}),        # it said $5, and to trade nothing
    (100, [race("in cents", 55, 57, 90, 110)], {}), (100, [race("nobody bids", math.nan, .61, 90, 110)], {}),
    (100, [race("nobody offers", .60, math.inf, 90, 110)], {}),
    (100, [race("a gap in a table", .60, .61, math.nan, 110)], {}),     # it said that this can never pay, and that selling it earns $60 for sure
    (100, [Contract("no level", .60, .61)], {}), (100, [race("below zero", .60, .61, -10, 110)], {}),
    (0, [Contract("rises", .1, .2, high=10)], {}), (math.nan, [fine], {}),
    (100, [race("a hair from the price", .60, .61, 100 - 1e-6, 110)], {}), (100, [fine, race("a hair apart", .60, .61, 90 + 1e-6, 110)], {}),
    (100, [fine], dict(size=0)), (100, [fine], dict(size=.001)),        # it said that there is no sure profit, with odds outside the quotes
    (100, [fine], dict(fee=1.5)), (100, [fine], dict(fee=-.001))])
def test_refuses_what_it_cannot_answer(price, contracts, more):
    with pytest.raises(ValueError):
        solve(price, contracts, **more)


def some(seed: int) -> tuple[float, list[Contract], float]:
    """Two to four random contracts at random quotes around a price of 100."""
    r, out = random.Random(seed), []
    for i in range(r.randint(2, 4)):
        low, high, mid = r.choice([70, 80, 90, 95]), r.choice([105, 110, 120, 130]), r.uniform(.05, .95)
        kind = r.choice(["race", "race", "down", "up"])
        out.append(Contract(f"c{i}", mid - .01, mid + .01, low if kind != "up" else None, high if kind != "down" else None))
    return 100.0, out, r.choice([0.0, .001])


def yes(c: Contract, reached: float) -> bool:
    """Written down once more, so that the second program shares no rule with the first: with a level below, that one pays. Without, the one above."""
    return reached == (c.high if c.low is None else c.low)


def by_brute_force(price: float, contracts: list[Contract], fee: float) -> float:
    """The same question, asked again without the graph: every order in which the levels can be reached is a branch of its own."""
    lp, inf = highspy.Highs(), highspy.kHighsInf
    lp.setOptionValue("output_flag", False)
    buy, sell = ({c.name: lp.addVariable(0, 100) for c in contracts} for _ in range(2))
    worst, levels = lp.addVariable(-inf, inf), set().union(*(c.levels for c in contracts))

    def walk(hit: frozenset, at: float, wealth, held) -> None:
        low, high = max((x for x in levels - hit if x < price), default=None), min((x for x in levels - hit if x > price), default=None)
        ends = [(low if low is not None else 0.0, None), *([(high, None)] if high is not None else []), *((x, x) for x in (low, high) if x is not None)]
        for px, reached in ends:
            gain, now = (px - at) * held, hit | ({reached} if reached is not None else set())
            for c in contracts if reached is not None else ():
                if not c.levels & hit and yes(c, reached):
                    gain = gain + buy[c.name] - sell[c.name]
            over = reached is None or all(c.levels & now for c in contracts)
            after = 0 * worst if over else lp.addVariable(-inf if any(x > price for x in levels - now) else 0, inf)
            then, traded = worst if over else lp.addVariable(-inf, inf), lp.addVariable(0, inf)
            lp.addConstr(traded >= after - held)
            lp.addConstr(traded >= held - after)
            lp.addConstr(then <= wealth + gain - fee * px * traded)
            if not over:
                walk(now, px, then, after)

    wealth, held, first = lp.addVariable(-inf, inf), lp.addVariable(-inf if any(x > price for x in levels) else 0, inf), lp.addVariable(0, inf)
    lp.addConstr(first >= held)
    lp.addConstr(first >= -1 * held)
    lp.addConstr(wealth <= sum((c.bid * sell[c.name] - c.ask * buy[c.name] for c in contracts), start=0 * worst) - fee * price * first)
    walk(frozenset(), price, wealth, held)
    lp.maximize(worst)
    return lp.val(worst)


@pytest.mark.parametrize("seed", range(150))
def test_a_second_program_finds_the_same_answer(seed):
    price, contracts, fee = some(seed)
    assert solve(price, contracts, fee).profit == pytest.approx(by_brute_force(price, contracts, fee), abs=1e-5)


def test_the_order_counts_if_two_levels_are_closer_than_the_fees():
    """With one hedge for both orders there is no sure profit here. Whoever remembers which side came first has one."""
    c = [race("a", .818, .828, 47_330, 47_740), race("b", .516, .526, 47_295, 47_740), race("c", 0, .005, 47_325, 47_505), race("d", .674, .684, 47_330, 47_505)]
    plan = solve(47_500, c, .0012)
    assert plan.profit == pytest.approx(by_brute_force(47_500, c, .0012), abs=1e-5) and float(check(plan, 47_500, c, .0012)) > .8


@pytest.mark.parametrize("seed", range(150))
def test_a_second_program_agrees_if_levels_are_closer_than_the_fees(seed):
    r, contracts = random.Random(seed), []
    fee, step = r.choice([.0012, .01, .04]), [.4, .9, 1.4, 1.9, 2.1, 2.6, 5, 9]
    for i in range(r.randint(2, 4)):
        low, high, mid, kind = 100 * (1 - fee * r.choice(step)), 100 * (1 + fee * r.choice(step)), r.uniform(.05, .95), r.choice(["race", "race", "down", "up"])
        contracts.append(Contract(f"c{i}", mid - .01, mid + .01, low if kind != "up" else None, high if kind != "down" else None))
    assert solve(100, contracts, fee).profit == pytest.approx(by_brute_force(100, contracts, fee), abs=1e-5)


@pytest.mark.parametrize("seed", range(150))
def test_exact_fractions_confirm_the_solver_and_the_odds_fit_the_quotes(seed):
    price, contracts, fee = some(seed)
    plan = solve(price, contracts, fee)
    assert float(check(plan, price, contracts, fee)) == pytest.approx(plan.profit, abs=.02)          # contracts and hedge are rounded to what can be traded
    if plan.profit < 1e-7:
        assert all(c.bid - 1e-6 <= plan.fair[c.name] <= c.ask + 1e-6 for c in contracts)


@pytest.mark.parametrize("seed", range(150))
def test_the_promise_holds_on_random_walks(seed):
    """Follow the plan step by step along prices that move by one at a time and stop anywhere."""
    price, contracts, fee = some(seed)
    plan, r = solve(price, contracts, fee), random.Random(seed)
    start, _ = graph(price, contracts)
    levels = set().union(*(c.levels for c in contracts))
    for _ in range(30):
        x, node, hit, held = price, start, set(), plan.hedge[start]
        cash = sum(-n * (c.ask if n > 0 else c.bid) for c in contracts for n in [plan.contracts[c.name]]) - fee * price * abs(held) - held * price
        for _ in range(r.randint(1, 400)):
            x += r.choice((-1, 1))
            if x in levels - hit:
                cash += sum(plan.contracts[c.name] for c in contracts if not c.levels & hit and yes(c, x))
                hit.add(x)
                node = Node(sum(y < price for y in hit), sum(y > price for y in hit), x)
                new = plan.hedge.get(node, 0.0)
                cash, held = cash - (new - held) * x - fee * x * abs(new - held), new
                if all(c.levels & hit for c in contracts):
                    break
        assert cash + held * x - fee * x * abs(held) >= plan.profit - .02
