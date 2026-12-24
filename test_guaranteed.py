"""Does it find what is there, refuse what is not, and keep its promise on real walks?"""
import random

import highspy
import pytest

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


def test_nothing_above_means_no_short_hedge():
    """Selling "falls to 50" at 90 cents looks safe with a short position, until the price goes to 500."""
    plan = solve(100, [Contract("falls", .90, .91, low=50)])
    assert plan.profit == pytest.approx(0, abs=1e-6) and all(x >= -1e-9 for x in plan.hedge.values())


def test_refuses_a_contract_that_is_already_decided():
    with pytest.raises(ValueError):
        solve(39_990, [race("r", .5, .52, 40_000, 50_000)])


def some(seed: int) -> tuple[float, list[Contract], float]:
    """Two to four random contracts at random quotes around a price of 100."""
    r, out = random.Random(seed), []
    for i in range(r.randint(2, 4)):
        low, high, mid = r.choice([70, 80, 90, 95]), r.choice([105, 110, 120, 130]), r.uniform(.05, .95)
        kind = r.choice(["race", "race", "down", "up"])
        out.append(Contract(f"c{i}", mid - .01, mid + .01, low if kind != "up" else None, high if kind != "down" else None))
    return 100.0, out, r.choice([0.0, .001])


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
                if reached in c.levels and not c.levels & hit and c.pays(reached):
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
                cash += sum(plan.contracts[c.name] for c in contracts if x in c.levels and not c.levels & hit and c.pays(x))
                hit.add(x)
                node = Node(sum(y < price for y in hit), sum(y > price for y in hit), x)
                new = plan.hedge.get(node, 0.0)
                cash, held = cash - (new - held) * x - fee * x * abs(new - held), new
                if all(c.levels & hit for c in contracts):
                    break
        assert cash + held * x - fee * x * abs(held) >= plan.profit - .02
