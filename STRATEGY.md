# Strategy note — Pump.fun 6H Paper Bot ("buy the pullback")

## Idea

The bounty ranks by net PnL on a 6-hour forward window of pump.fun chain
data, and a prize needs net PnL above holding cash (0 SOL). Pump.fun
launches mostly bleed, so a bot that buys everything loses a little on
nearly every coin. This bot instead grinds: it takes small, filtered bets
with fast exits, so most trades lose a little and the winners pay for them.

## Why a pullback, not a spike

Buying a fresh launch on its first spike loses: the 2-slot execution
latency means a spike buy lands near the top of the spike (measured on the
kit's dev window: 58% win at zero latency, 22% at 2 slots). What wins is
the other side of the same move: a coin that ran to 3.5x or more and then
pulled back 15% from its peak. Those bounces are taken with a tight stop:
on this kit's dev window a −5% stop beats a −10% stop by ~0.9 SOL, because
the big losers are the coins that keep falling after the dip instead of
bouncing.

## Entry filter (all must pass, decided within 3,600 slots of CreateEvent)

- Price ran to at least 3.5x creation (peak tracked on every trade).
- Price has since pulled back 15% off that peak.
- At least 3 distinct buying wallets and at least 0.3 SOL of buys on the
  tape (real demand, not a one-wallet pump).
- The harness size cap on the mint must allow at least a 0.01 SOL buy.
- A free position slot (max 5 open) and enough free cash.

## Execution detail: the armed set

With only 5 open positions, a bot that only looks at a coin when it trades
buys the dip far too late (the dev run's fills landed a median 67 slots
after the pullback, 26% above the dip price). So the peak is tracked on
every trade as it arrives, coins that clear the peak bar sit in a small
armed set, and that set is re-checked on EVERY batch against live prices —
a freed slot buys the freshest pullback at once instead of waiting for the
coin to trade again. The set is visited freshest-peak-first.

## Sizing

- 0.50 SOL per bet, capped at 1% of the curve's real SOL reserves (the
  harness cap). One buy per coin, ever. The larger stake earns its keep:
  the per-order transaction fee is fixed, so it bites less per bet. Dev
  net PnL rose from −0.315 SOL at 0.30 SOL stake to +0.681 SOL at 0.50
  SOL; 0.80 SOL scored slightly worse (+0.664).

## Exits (position sold whole on the first trigger)

- Take-profit +40% vs cost basis.
- Stop-loss −5% vs cost basis.
- Trailing stop: armed at +30%, exits when the price falls 15% below the
  peak seen since entry.
- Time exit: after 7,200 slots held (~48 minutes).
- The replay closes a position itself when its curve completes, and
  flattens what is left at the end.

## Costs

A 0.50 SOL round trip pays ~1.25% curve fees each way plus 0.000105 SOL
of transaction fees per order — about 2.6% of the stake. At +40% / −5%
the filter needs roughly a 17% win rate to break even; the dev window
showed 25.6%.

## Tuning

Parameters live as constants at the top of `main.py` (stake, entry
thresholds, exits). They were set from the kit's dev window with the
official local grader (`grade-local --driver process`), sweeping one
parameter at a time and keeping the variant with the best dev net PnL,
then checking it with the kit's stress copies — the final window is fresh
chain data, so the dev number is a backtest, not a promise. Sweep results
(dev net PnL, SOL): base (0.30 stake, −10% stop) −0.315; take-profit
1.25x −0.091; take-profit 2.00x −0.314; −5% stop +0.568; peak 2.5x
−1.952; 0.50 SOL stake +0.681; 0.80 SOL stake +0.664; take-profit 1.60x
+0.293; deeper pullback 25% −0.456; −7% stop −0.102; peak 3.0x +0.339;
trailing arm 1.20x +0.416. Final version dev result: net PnL +0.681 SOL,
Sharpe 0.176, max drawdown 5.7%, 90 round trips over 90 distinct coins,
25.6% win rate, 0 rejected orders, L1 reproduced.
