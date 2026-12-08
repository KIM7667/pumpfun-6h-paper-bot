"""Pump.fun 6H Paper Bot: buy the pullback.

Pure-stdlib Python 3.13 entry for the make.fun pumpfun-replay/v2 harness.
It speaks agent-fun/replay/v2 through vendor/makefun_bot.py -- the kit's
own SDK, copied in verbatim and not authored here -- and is ranked on net
PnL over a six-hour replay window with 10 SOL of paper capital.

Chasing the first spike loses. Orders land two slots late, and in the dev
window a spike-chaser that won 58% of its trades at zero latency won only
22% at two slots of latency: by the time the buy fills, the move is over.
What wins instead is a coin that has already run at least 3.5x off its
opening price and then pulled back 15% from its peak, taken with a tight
-5% stop. In the dev window the -5% stop beat a -10% stop by about 0.9
SOL, because the big losers are the coins that keep sliding after the dip
instead of bouncing.

Every trade updates the tape's running peak, and any coin that clears the
peak bar joins a small armed set that is re-checked against the live price
on EVERY batch. A slot that frees up therefore buys the freshest pullback
at once instead of waiting for the next batch boundary. Every position is
exited by rule: take-profit, stop, trailing stop, or a maximum hold.

Dev-window sweep (grade-local), one parameter moved at a time:
  base (0.30 SOL stake, -10% stop)  -0.315 SOL
  stop -5%                          +0.568 SOL
  stake 0.50 SOL                    +0.681 SOL
  stake 0.80 SOL                    +0.664 SOL
Deeper pullbacks, a looser peak bar, a tighter take-profit and a tighter
trailing stop all scored worse. Final parameters: 0.50 SOL stake, -5%
stop, +40% take-profit. Dev result: +0.681 SOL, 90 round trips across 90
distinct mints, 25.6% win rate, 5.7% max drawdown.

Determinism: no clock, no environment, no unseeded randomness. Iteration
happens only over insertion-ordered dicts and the batch's own event list.
Sets are used for membership and length only, never iterated. The armed
set is always visited in a fixed order: newest peak first, mint as the
tiebreak.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

SOL = makefun_bot.LAMPORTS_PER_SOL

STAKE_LAMPORTS = SOL // 2          # 0.50 SOL per bet
MIN_BUY_LAMPORTS = SOL // 100      # smallest buy worth sending
PEAK_MULT = 3.50                   # peak must clear 3.5x the open
PULLBACK = 0.15                    # buy 15% below the peak
MIN_BUYERS = 3                     # distinct buyers before the peak
MIN_BUY_SOL = 300_000_000          # 0.30 SOL of buys before the peak
MAX_AGE_SLOTS = 3600               # ignore coins older than this
BUY_SLIPPAGE_BPS = 10_000          # accept any fill (paper market)
SELL_SLIPPAGE_BPS = 10_000
TP_MULT = 1.40                     # take profit at +40%
SL_MULT = 0.95                     # stop out at -5%
TRAIL_ARM = 1.30                   # trailing stop arms at +30%
TRAIL_MULT = 0.85                  # ...then exits 15% below the peak
MAX_HOLD_SLOTS = 7200              # give up after this many slots


class Tape:
    """Per-mint tape: open price, running peak, and buy flow before the peak."""

    __slots__ = ("p0", "created_slot", "peak", "peak_slot", "buys", "buyers", "buy_sol", "decided")

    def __init__(self, p0, created_slot):
        self.p0 = p0
        self.created_slot = created_slot
        self.peak = p0
        self.peak_slot = created_slot
        self.buys = 0
        self.buyers = set()
        self.buy_sol = 0
        self.decided = False


# Insertion-ordered by first sight; never re-sorted, never pruned.
tapes = {}         # mint -> Tape
armed = {}         # mint -> peak slot, for coins that cleared PEAK_MULT
held = {}          # mint -> (entry slot, running peak price)
pending_buys = {}  # client_id -> mint, buys awaiting their fill
pending_sells = {}  # client_id -> mint, sells awaiting their fill


def price_of(curve):
    """Quote per token from a curve's virtual reserves."""
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    # (a) Fold this batch's events into the tapes.
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in tapes:
                tapes[mint] = Tape(
                    int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"]),
                    e["slot"],
                )
        elif kind == "TradeEvent":
            tape = tapes.get(mint)
            if tape is None:
                tape = Tape(
                    int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"]),
                    e["slot"],
                )
                tapes[mint] = tape
            sol = int(e["sol_amount"])
            if e["is_buy"]:
                tape.buys += 1
                tape.buyers.add(e["user"])
                tape.buy_sol += sol
            price = int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"])
            if price > tape.peak:
                tape.peak = price
                tape.peak_slot = e["slot"]
            if not tape.decided and mint not in armed and tape.peak >= tape.p0 * PEAK_MULT:
                armed[mint] = tape.peak_slot

    # (b) Clear the pending flags of orders the harness just reported.
    for f in batch["fills"]:
        pending_buys.pop(f["client_id"], None)
        pending_sells.pop(f["client_id"], None)

    # (c) Exits first: selling frees a slot for a fresh entry this same batch.
    for mint, holding in list(state.positions.items()):
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            held.pop(mint, None)
            continue
        if mint in pending_sells.values():
            continue
        entry_price = holding.cost_lamports / holding.token_amount
        now = price_of(curve)
        info = held.get(mint)
        if info is None:
            info = (state.slot, now)
            held[mint] = info
        entry_slot, peak = info
        if now > peak:
            peak = now
            held[mint] = (entry_slot, peak)
        reason = None
        if now >= entry_price * TP_MULT:
            reason = "tp"
        elif now <= entry_price * SL_MULT:
            reason = "sl"
        elif peak >= entry_price * TRAIL_ARM and now <= peak * TRAIL_MULT:
            reason = "trail"
        elif state.slot - entry_slot >= MAX_HOLD_SLOTS:
            reason = "time"
        if reason is not None:
            cid = state.client_id()
            orders.append(
                {
                    "side": "sell",
                    "client_id": cid,
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": SELL_SLIPPAGE_BPS,
                }
            )
            pending_sells[cid] = mint
            held.pop(mint, None)
            if len(orders) >= caps["max_orders_per_batch"]:
                return orders

    # (d) Entries: newest peak first, mint as tiebreak, so the order is fixed.
    for mint in sorted(armed, key=lambda m: (-armed[m], m)):
        if len(orders) >= caps["max_orders_per_batch"] or slots <= 0:
            break
        tape = tapes.get(mint)
        if tape is None or tape.decided or mint in pending_buys.values():
            armed.pop(mint, None)
            continue
        if mint in state.positions:
            tape.decided = True
            armed.pop(mint, None)
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            tape.decided = True
            armed.pop(mint, None)
            continue
        age = state.slot - tape.created_slot
        if age > MAX_AGE_SLOTS:
            tape.decided = True
            armed.pop(mint, None)
            continue
        now = price_of(curve)
        if now > tape.peak:
            # New high this batch: move the peak here, so the coin waits
            # for its own pullback instead of buying the top.
            tape.peak = now
            tape.peak_slot = state.slot
            armed[mint] = state.slot
        if now > tape.peak * (1.0 - PULLBACK):
            continue
        if len(tape.buyers) < MIN_BUYERS:
            continue
        if tape.buy_sol < MIN_BUY_SOL:
            continue
        cap = state.max_buy_lamports(mint)
        if cap < MIN_BUY_LAMPORTS:
            continue
        amount = STAKE_LAMPORTS if STAKE_LAMPORTS < cap else cap
        if free < amount + tx:
            continue
        tape.decided = True
        armed.pop(mint, None)
        cid = state.client_id()
        orders.append(
            {
                "side": "buy",
                "client_id": cid,
                "mint": mint,
                "quote_lamports": amount,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            }
        )
        pending_buys[cid] = mint
        free -= amount + tx
        slots -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
