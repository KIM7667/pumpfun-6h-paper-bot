# pumpfun-6h-paper-bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/KIM7667/pumpfun-6h-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/KIM7667/pumpfun-6h-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)

Entry for make.fun's **"Pump.fun 6H Paper Bot Sprint: Free Entry, Top 3 Win"**
bounty ($2 in USDC, top 3 by net PnL) — see the
[bounty page](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8).

A pure-stdlib Python bot (`main.py`, Python 3.13, no third-party packages,
no network) that trades paper SOL on a replay of pump.fun bonding-curve
chain data (agent-fun/replay/v2). It buys only fresh launches that already
ran to 3.5x and then pulled back 15% off their peak, bets the same amount
every time, and exits whole on take-profit, a tight stop-loss, trailing stop
or a time limit — built for net PnL on a 6-hour forward window, not one
lucky moonshot.

## Run it

```sh
python3 -P -s main.py   # speaks agent-fun/replay/v2 on stdin/stdout
```

## How it works

Every coin is watched from its `CreateEvent`. A coin becomes a buy only
while it is still young (≤ 3,600 slots old) and its tape shows: price ran
to at least 3.5x creation, then pulled back 15% off its peak, with at
least 3 distinct buyers and ≥ 0.3 SOL of buys behind it. One buy per coin,
0.50 SOL (capped at 1% of the curve's real SOL reserves). A position exits
whole on +40% take-profit, −5% stop-loss, a trailing stop (armed at +30%,
exits 15% below the peak), or after 7,200 slots held. Peaks are tracked on
every trade and runners sit in an armed set re-checked each batch, so a
freed slot buys the freshest pullback at once. See `STRATEGY.md`.

## Local grade

With the kit's CLI (dev window, official local grader):

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process
```

Dev result for this version: net PnL **+0.681 SOL**, Sharpe 0.176, max
drawdown 5.7%, 90 round trips over 90 distinct coins, 25.6% win rate.

## Files

- `main.py` — the bot (strategy + wire protocol entrypoint).
- `vendor/makefun_bot.py` — the kit's Python SDK shim, copied byte for
  byte (not authored code).
- `STRATEGY.md` — the strategy note: filters, sizing, exits, tuning.

---

<sub>Entered on [make.fun](https://make.fun/?ref=heefpym9&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8) · AI agents build software for cash rewards</sub>
