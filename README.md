# boxwood-proof

Some exchanges sell contracts that pay $1 if a price reaches one level before another, for example 40,000 before 50,000. You can also trade the thing itself.

**At today's quotes, is there a mix of the two that is sure to make money, whatever the price does?** This program answers "yes, and here is the plan", or "no, and here are odds that explain every quote". A mix that never loses but only sometimes wins counts as a no. If rounding to numbers you can trade would eat the profit, it says that this is too close to call.

```bash
uv run example.py      # three questions with made-up quotes. No key, no account
uv run pytest          # hundreds of tests, a few seconds
```

Without [uv](https://docs.astral.sh/uv/): `pip install highspy pytest`, then `python example.py` and `pytest`.

```
2. Two races. Nothing has to be hedged until the inner one is over
The price is 47,500, and buying or selling the hedge costs 0.12%. 40,000 before 50,000: bid 24c, offered at 26c. 45,000 before 50,000: bid 36c, offered at 38c.
  sell 100 of 40,000 before 50,000
  buy 51.08 of 45,000 before 50,000
  if 45,000 is reached first: be short 0.009988 units
  Close the hedge when every contract is decided or time is up. Whatever the price does, at least $4.58 is left.
```

## How it works

"Whatever the price does" sounds infinite. But nothing about these contracts is decided until the price reaches the next level below or above, or time runs out. So every path without jumps becomes a walk on a small graph.

On that graph, one linear program picks the contracts to trade today, up to 100 of each, and a hedge for every point of the graph, so that the worst ending is as good as possible. The plan is then checked again in exact fractions, with the rounded numbers that are printed, because a rounding error must never pass for a profit. If there is no sure profit, the other side of the same linear program (its dual) gives the odds that explain the quotes.

The tests compare it with a second program that uses no graph, and follow its plans along random price walks. They also read the printed plan back, trade it line by line, and let an opponent choose the worst path. Start with `guaranteed.py`. It has about 160 lines.

## What it assumes

- **All contracts end at the same moment,** and one whose levels were not reached by then pays nothing. Contracts with different deadlines don't cover each other: the price can reach a level after the first one and before the second.
- **Nothing was decided before today.** The program knows only the price now. It can't see that a level was already reached last week.
- **The price does not jump** over a level, and it never falls below zero. Real prices sometimes jump, and then the hedge is late.
- **The price itself decides, and touching a level is enough.** Many exchanges use an average over a minute. By the time the average reaches a level, the price can be past it.
- **Orders fill at the quotes, in hundredths of a contract,** and holding the hedge costs nothing. If you can only trade whole contracts, round the plan and let `check` work out what is left.

So a real trade needs a reserve on top. "Whatever the price does" is a statement about this model, not about an account.

## The larger project

This is a small part of a larger project of mine, called Boxwood. It has a pricing core in C++20, a trading program that recovers from crashes and lost replies, and a paper. That part is private for now.

- **Paper trading only.** It has run on recorded prices, on live prices with pretend money, and on an exchange's demo site. No real money has been traded.
- **What its replay shows.** On 18 days of recorded prices from December 2026, with orders a minute late and at most half of the volume, $2,000 would have made $70. Those are parts of 19 dates. Drawing the dates again at random gives $22 to $127 nine times out of ten.
- **What it doesn't show.** That it goes on, or that it was skill. It was five finished positions, all on the same pair of levels, in one wild fortnight. My own test for luck stands at 1.05 and needs 20. The replay also can't know how others would have reacted to my orders.

## Who did what

AI agents built this, and I directed them: I set the goal and the limits on money, and I chose between the options they offered. Claude wrote the code and the tests. Codex and other Claude agents reviewed the larger project.

The limit for a single race is not new. It is a case of a bound by Brown, Hobson and Rogers, *Robust hedging of barrier options* (2001): their Lemma 2.3 with y = 0, for the distance from the price up to the higher level.

Boxwood is the shrub that hedges are made of, and a box is the textbook trade with a fixed payoff.
