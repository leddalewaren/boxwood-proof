# boxwood-proof

Some exchanges sell contracts that pay $1 if a price reaches one level before another, for example 40,000 before 50,000. You can also trade the thing itself.

**At today's quotes, is there a mix of the two that cannot lose, whatever the price does?** This program answers "yes, and here is the plan", or "no, and here are odds that explain every quote".

```bash
uv run example.py      # three questions with made-up quotes. No key, no account
uv run pytest          # 458 tests, a few seconds
```

Without [uv](https://docs.astral.sh/uv/): `pip install highspy pytest`, then `python example.py` and `pytest`.

```
2. Two races. Nothing has to be hedged until the inner one is over
The price is 47,500. 40,000 before 50,000: bid 24c, offered at 26c. 45,000 before 50,000: bid 36c, offered at 38c.
  sell 100 of 40,000 before 50,000
  buy 51.08 of 45,000 before 50,000
  if 45,000 is reached first: be short 0.0100 units
  Whatever the price does, at least $4.59 is left.
```

## How it works

"Whatever the price does" sounds infinite. But nothing about these contracts is decided until the price reaches the next level below or above, or time runs out. So every path without jumps becomes a walk on a small graph.

On that graph, one linear program picks the contracts to trade today, and a hedge for every point of the graph, so that the worst ending is as good as possible. The plan is then checked again in exact fractions, because a rounding error must never pass for a profit. If there is no sure profit, the other side of the same linear program (its dual) gives the odds that explain the quotes.

The tests compare it with a second program that uses no graph, and follow its plans along random price walks. Start with `guaranteed.py`. It has about 140 lines.

## What it assumes

- **The price does not jump** over a level. Real prices sometimes do, and then the hedge is late.
- **The price itself decides.** Many exchanges use an average over a minute. By the time the average reaches a level, the price can be past it.
- **Orders fill at the quotes,** and holding the hedge costs nothing.

So a real trade needs a reserve on top. "Cannot lose" is a statement about this model, not about an account.

## The larger project

This is a small part of a larger project of mine, called Boxwood. It has a pricing core in C++20, a trading program that recovers from crashes and lost replies, and a paper. That part is private for now.

- **Paper trading only.** It has run on recorded prices, on live prices with pretend money, and on an exchange's demo site. No real money has been traded.
- **What its replay shows.** On 18 days of recorded prices from December 2026, with orders a minute late and at most half of the volume, $2,000 would have made $70. Drawing those days again at random gives $22 to $127.
- **What it doesn't show.** That it goes on, or that it was skill. It was five finished positions, all on the same pair of levels, in one wild fortnight. My own test for luck stands at 1.05 and needs 20. The replay also can't know how others would have reacted to my orders.

## Who did what

AI agents built this, and I directed them: I set the goal and the limits on money, and I chose between the options they offered. Claude wrote the code and the tests. Codex and other Claude agents reviewed the larger project.

The limit for a single race is not new. It is a case of a bound by Brown, Hobson and Rogers, *Robust hedging of barrier options* (2001).

Boxwood is the shrub that hedges are made of, and a box is the textbook trade with a fixed payoff.
