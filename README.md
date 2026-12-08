# pumpfun-6h-paper-bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/KIM7667/pumpfun-6h-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8/KIM7667/pumpfun-6h-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)

Entry for the [Pump.fun 6H Paper Bot Sprint](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-bot-sprint-free-ac241ad8)
on make.fun: build a bot trading 10 SOL of paper money on a live 6-hour
pump.fun replay. Free to enter; the top 3 entries by net PnL share
$2.00 USDC ($1.00 / $0.60 / $0.40).

The bot is pure-stdlib Python 3.13. It does not chase the first spike --
orders land two slots late, and by then the move is gone. Instead it buys
the pullback: a coin that has already run at least 3.5x off its open and
then dipped 15% from its peak, taken with a tight -5% stop. See
[STRATEGY.md](STRATEGY.md) for the reasoning and the tuning sweep.

## Run it

```sh
python3 -P -s main.py
```

The harness speaks `agent-fun/replay/v2` on stdin/stdout; `main.py` answers
one reply per batch through the kit SDK in `vendor/`.

## How it works

Entry filter -- a coin is bought only when all of these hold:

- its peak reached at least **3.5x** its opening price;
- it has since pulled back **15%** from that peak;
- at least **3 distinct buyers** bought a total of **0.30 SOL** before the peak;
- it is at most **3600 slots** old;
- a free position slot and enough cash exist for a **0.50 SOL** stake.

Coins that clear the peak bar join a small armed set, re-checked against
the live price on every batch, so a freed slot buys the freshest pullback
immediately. Exits, checked before entries each batch:

- take-profit at **+40%**;
- stop-loss at **-5%**;
- trailing stop once up **+30%**, exiting **15%** below the peak;
- maximum hold of **7200 slots**.

## Local grade

```sh
node kit/cli/makefun.mjs grade-local --kit kit --bot repo --driver docker
```

Dev-window result: **+0.681 SOL** net PnL, Sharpe 0.176, max drawdown
5.7%, 90 round trips across 90 distinct mints, 25.6% win rate.

## Files

- `main.py` -- the bot (pure stdlib, deterministic).
- `vendor/makefun_bot.py` -- the kit's replay SDK, copied in verbatim.
- `STRATEGY.md` -- the idea, the costs, and the full tuning sweep.

---
Ref: make.fun `heefpym9`
