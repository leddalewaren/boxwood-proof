"""Three questions about made-up quotes. Needs no key, no account and no internet: uv run example.py"""
import math

from guaranteed import Contract, Node, check, solve

FEE = 0.0012                            # 0.12% for each dollar of the hedge, bought or sold
exact = "{:,.15g}".format               # a number as it was typed, not rounded: 47,500 or 0.0123


def moment(n: Node, price: float, contracts: list[Contract]) -> str:
    """What has happened when the plan gets to this node, in words."""
    levels = sorted(set().union(*(c.levels for c in contracts)))
    down, up = [x for x in reversed(levels) if x < price], [x for x in levels if x > price]
    last = [x for x in (*n.before, n.price) if x != price]
    first = sorted({*down[:n.below], *up[:n.above]} - {*last})  # reached before those, in any order
    if len(first + last) < 2:
        return f"if {exact(n.price)} is reached first" if last else "now"
    return "after " + ", then ".join([" and ".join(map(exact, first))] * bool(first) + [exact(x) for x in last])


def show(title: str, price: float, contracts: list[Contract]) -> None:
    """Prints the answer. What is checked is what is printed: the same hedge with the same decimals, and the sum in whole cents, rounded down."""
    print(f"\n{title}\nThe price is {exact(price)}, and buying or selling the hedge costs {exact(100 * FEE)}%. "
          + " ".join(f"{c.name}: bid {exact(100 * c.bid)}c, offered at {exact(100 * c.ask)}c." for c in contracts))
    plan = solve(price, contracts, FEE)
    best, places = plan.profit, math.ceil(math.log10(price)) + 1        # the hedge gets steps of 1 to 10 cents. Below zero places: whole tens, hundreds, ...
    if best < 1e-5:
        odds = {c.name: min(max(round(plan.fair[c.name], 6), c.bid), c.ask) for c in contracts}         # rounded, but not past a quote
        return print("  No mix is sure of a profit. These odds explain every quote: " + ", ".join(f"{k} {exact(100 * v)}%" for k, v in odds.items()))
    while not all(plan.contracts.values()):                             # leave out what is not traded: it only makes the plan longer
        contracts = [c for c in contracts if plan.contracts[c.name]]
        plan = solve(price, contracts, FEE)
    plan.hedge = {n: round(x, places) for n, x in plan.hedge.items()}
    sure = math.floor(100 * check(plan, price, contracts, FEE, lot=10.0 ** -places)) / 100
    if sure <= 0:
        return print(f"  Too close to call. Before rounding, a mix would be sure of ${best:.4f}. Rounding costs more than that.")
    for name, n in plan.contracts.items():
        print(f"  {'buy' if n > 0 else 'sell'} {exact(abs(n))} of {name}")
    for n, x in plan.hedge.items():
        if x or any(plan.hedge[s.start] for s in plan.steps if s.end == n):         # something to hold, or something to give up
            print(f"  {moment(n, price, contracts)}: " + (f"be {'short' if x < 0 else 'long'} {abs(x):,.{max(0, places)}f} units" if x else "hold no hedge"))
    print(f"  Close the hedge when every contract is decided or time is up. Whatever the price does, at least ${sure:,.2f} is left.")


show("1. A race that costs more than it can be worth", 48_000, [Contract("40,000 before 50,000", .34, .37, low=40_000, high=50_000)])
show("2. Two races. Nothing has to be hedged until the inner one is over", 47_500, [Contract("40,000 before 50,000", .24, .26, low=40_000, high=50_000), Contract("45,000 before 50,000", .36, .38, low=45_000, high=50_000)])
show("3. Quotes that make sense together", 48_000, [Contract("40,000 before 50,000", .15, .18, low=40_000, high=50_000), Contract("ever below 45,000", .33, .37, low=45_000), Contract("ever above 50,000", .60, .65, high=50_000)])
