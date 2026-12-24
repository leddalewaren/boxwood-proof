"""Three questions about made-up quotes. Needs no key, no account and no internet: uv run example.py"""
from guaranteed import Contract, check, solve

FEE = 0.0012                            # 0.12% for each dollar of the hedge, bought or sold


def show(title: str, price: float, contracts: list[Contract]) -> None:
    plan = solve(price, contracts, FEE)
    print(f"\n{title}\nThe price is {price:,.0f}. " + " ".join(f"{c.name}: bid {100 * c.bid:.0f}c, offered at {100 * c.ask:.0f}c." for c in contracts))
    if plan.profit < 1e-6:
        return print("  No mix is sure of a profit. These odds explain every quote: " + ", ".join(f"{k} {100 * v:.1f}%" for k, v in plan.fair.items()))
    for name, n in plan.contracts.items():
        print(f"  {'buy' if n > 0 else 'sell'} {abs(n):g} of {name}")
    for n, x in plan.hedge.items():
        if abs(x) > 1e-6:
            print(f"  {'now' if not n.below + n.above else f'if {n.price:,.0f} is reached first'}: be {'short' if x < 0 else 'long'} {abs(x):.4f} units")
    print(f"  Whatever the price does, at least ${float(check(plan, price, contracts, FEE)):.2f} is left.")


show("1. A race that costs more than it can be worth", 48_000, [Contract("40,000 before 50,000", .34, .37, low=40_000, high=50_000)])
show("2. Two races. Nothing has to be hedged until the inner one is over", 47_500, [Contract("40,000 before 50,000", .24, .26, low=40_000, high=50_000), Contract("45,000 before 50,000", .36, .38, low=45_000, high=50_000)])
show("3. Quotes that make sense together", 48_000, [Contract("40,000 before 50,000", .15, .18, low=40_000, high=50_000), Contract("ever below 45,000", .33, .37, low=45_000), Contract("ever above 50,000", .60, .65, high=50_000)])
