# Strategy: buy the pullback

## Idea

A pump.fun coin that is going to pay usually does not pay at the first
spike -- it pays after it has already proven it can run, dipped, and
bounced. This bot buys only that second leg: a coin up at least 3.5x off
its open, bought 15% below its peak, with a tight -5% stop underneath.
One stake, one coin at a time, up to 5 open positions, every exit decided
by rule before the next entry is considered.

## Why a pullback, not a spike

Execution latency is two slots. In the dev window a spike-chaser won 58%
of its trades at zero latency and only 22% at two slots: the order lands
after the move, at the top, into the sellers. A pullback entry pays the
latency tax once and then waits for the bounce; the dip itself is the
confirmation that early buyers are taking profit without killing the coin.

The stop is what makes the pullback survivable. A -10% stop gave a base
of -0.315 SOL; tightening it to -5% alone moved the dev result to
+0.568 SOL, a swing of about 0.9 SOL. The big losers in this market are
not the coins that dip 5% and recover -- they are the coins that dip and
keep falling. Cutting those early is worth more than letting winners run
a little longer.

## Entry filter

A coin is bought only when all five hold:

1. **Peak >= 3.5x the open.** The run has to be real, not noise.
2. **Price <= 85% of the peak.** The 15% pullback is the entry, not the
   top.
3. **At least 3 distinct buyers** bought before the peak -- one wallet
   pumping its own coin does not count.
4. **At least 0.30 SOL of buys** before the peak -- real money was in.
5. **Age <= 3600 slots** since creation -- stale coins do not bounce.

## Execution detail: the armed set

The peak is tracked on every trade, not sampled once per batch. Any coin
whose peak clears the 3.5x bar joins a small armed set, and that set is
re-checked against the live price on EVERY batch. Two things follow:

- A coin that makes a fresh high re-arms at the new peak instead of
  being bought at the top; the pullback is always measured from the
  latest high.
- A slot freed by an exit in this batch can buy the freshest pullback in
  the same batch -- no waiting for the next boundary.

The armed set is visited in a fixed order (newest peak first, mint as
tiebreak), so the choice among several ready coins is deterministic.
A coin gets exactly one entry attempt: once it is bought, or fails a
filter (complete curve, too old, position already held, buy pending),
it is marked decided and never reconsidered.

## Sizing

The stake is **0.50 SOL** per bet, capped by the harness at 1% of the
coin's real reserves (`max_order_bps_of_real_reserve` = 100 bps), so a
small coin simply gets a smaller buy. Sizing was the single biggest
lever after the stop: at a 0.30 SOL stake the base lost -0.315 SOL;
raising the stake to 0.50 SOL moved it to +0.681 SOL. Pushing further
to 0.80 SOL was slightly worse (+0.664 SOL) -- bigger bets hit the
reserve cap and the fee drag more often than they helped.

## Exits

Exits run before entries in every batch, so a sale frees its slot
immediately. Four triggers, first hit wins:

- **Take-profit** at +40% over the entry price.
- **Stop-loss** at -5% under the entry price.
- **Trailing stop**: once the position is up +30%, it exits if the price
  falls 15% below the running peak.
- **Time**: after 7200 slots held, out regardless of price.

Whatever is still held when the replay window ends is closed by the
replay itself.

## Costs

A 0.50 SOL round trip pays about 1.25% in protocol + creator fees on
each side (95 + 30 bps), plus 0.000105 SOL of transaction fees per
order -- roughly 2.6% of the stake per round trip. At +40% wins and -5%
losses, the breakeven win rate including those costs is around 17%.
The dev window ran at 25.6%, which is where the edge lives: the strategy
does not need to be right often, it needs its losers cut at -5%.

## Tuning

One parameter moved at a time from the base (0.30 SOL stake, -10% stop,
+40% take-profit, 3.5x peak, 15% pullback), dev window, grade-local:

| Change | Net PnL (SOL) |
| --- | --- |
| Base | -0.315 |
| Take-profit 1.25x | -0.091 |
| Take-profit 2.00x | -0.314 |
| Stop -5% | +0.568 |
| Peak 2.5x | -1.952 |
| Stake 0.50 SOL | +0.681 |
| Stake 0.80 SOL | +0.664 |
| Take-profit 1.60x | +0.293 |
| Pullback 25% | -0.456 |
| Stop -7% | -0.102 |
| Peak 3.0x | +0.339 |
| Trailing arm 1.20x | +0.416 |

Final parameters -- 0.50 SOL stake, -5% stop, +40% take-profit -- scored
**+0.681 SOL, Sharpe 0.176, max drawdown 5.7%, 90 round trips across 90
distinct mints, 25.6% win rate, 0 rejected orders, L1 reproduced.**
