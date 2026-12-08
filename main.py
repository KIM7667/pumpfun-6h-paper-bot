"""Pump.fun 6H Paper Bot: "buy the pullback" — enter runners after they dump.

Pure-stdlib Python 3.13, speaks agent-fun/replay/v2 on stdin/stdout through
the kit's SDK shim (vendor/makefun_bot.py, copied from the kit, not authored).

Ranked by net PnL on a 6-hour forward pump.fun replay window. Buying a fresh
launch on its first spike loses — the 2-slot execution latency means a spike
buy lands near the top of the spike (measured on the kit's dev window: 58%
win at zero latency, 22% at 2 slots). What wins is the other side of the
same move: a coin that ran to 3.5x or more and then pulled back 15% from its
peak. Those bounces are taken with a tight stop: on this kit's dev window a
-5% stop beats a -10% stop by ~0.9 SOL, because the big losers are the
coins that keep falling after the dip instead of bouncing.

One execution lesson is built into the structure: with only 5 open
positions, a bot that only looks at a coin when it trades buys the dip
far too late (the dev run's fills landed a median 67 slots after the
pullback, 26% above the dip price). So the peak is tracked on every trade
as it arrives, coins that clear the peak bar sit in a small armed set, and
that set is re-checked on EVERY batch against live prices — a freed slot
buys the freshest pullback at once instead of waiting for the coin to
trade again. Exits are whole-position: take-profit, stop-loss, a trailing
stop, or a time limit. One small bet per coin.

Sweep on the kit's dev window (grade-local, --driver process): base
(0.30 SOL stake, -10% stop) -0.315 SOL; -5% stop +0.568; 0.50 SOL stake
+0.681; 0.80 SOL stake +0.664; deeper pullback, looser peak, tighter
take-profit and tighter trailing stop all scored worse. Final: 0.50 SOL
stake, -5% stop, +40% take-profit. Dev: net PnL +0.681 SOL, 90 round
trips on 90 distinct mints, win rate 25.6%, max drawdown 5.7%.

Determinism: no clock, no environment, no unseeded random. Iteration only
over insertion-ordered dicts and the batch's own event list; sets are used
for membership/count only, never iterated. The armed set is visited in a
fixed order (freshest peak first, mint as tiebreak).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# ---- entry filter -------------------------------------------------------
STAKE_LAMPORTS = SOL // 2           # 0.50 SOL per bet
MIN_BUY_LAMPORTS = SOL // 100       # 0.01 SOL: smallest buy worth sending
PEAK_MULT = 3.50                    # coin must have run to 3.5x creation
PULLBACK = 0.15                     # ... then pulled back 15% off its peak
MIN_BUYERS = 3                      # distinct buying wallets on the tape
MIN_BUY_SOL = 300_000_000           # >= 0.3 SOL of buys on the tape
MAX_AGE_SLOTS = 3600                # peak + pullback within ~24 min of creation
BUY_SLIPPAGE_BPS = 10_000           # fills matter more than a moved price
SELL_SLIPPAGE_BPS = 10_000          # exits must land

# ---- exits --------------------------------------------------------------
TP_MULT = 1.40                      # take profit: +40% vs cost basis
SL_MULT = 0.95                      # stop loss: -5% vs cost basis
TRAIL_ARM = 1.30                    # arm the trail once +30%
TRAIL_MULT = 0.85                   # then exit at 15% below the peak
MAX_HOLD_SLOTS = 7200               # time exit: ~48 minutes held


class Tape:
    """Opening tape of one mint, from its CreateEvent onward."""

    __slots__ = ("p0", "created_slot", "peak", "peak_slot", "buys",
                 "buyers", "buy_sol", "decided")

    def __init__(self, p0, created_slot):
        self.p0 = p0                # creation price, quote per token
        self.created_slot = created_slot
        self.peak = p0              # highest price seen since creation
        self.peak_slot = created_slot
        self.buys = 0
        self.buyers = set()
        self.buy_sol = 0
        self.decided = False        # entry decided (bought or skipped) once


# mint -> Tape, insertion order (first-seen order)
tapes = {}
# mint -> peak slot, for coins that cleared the peak bar and may be bought.
# Small: only recent runners sit here, so re-checking it every batch is cheap.
armed = {}
# mint -> (entry_slot, peak_price) for positions we hold
held = {}
# client_id -> mint for orders currently in flight
pending_buys = {}
pending_sells = {}


def price_of(curve):
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    slots = caps["max_open_positions"] - state.committed_position_count()
    orders = []

    # Fold this batch's events into the tapes; track every coin's peak on
    # every trade, whether or not we can buy right now.
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            if mint not in tapes:
                vq = int(e["virtual_quote_reserves"])
                vt = int(e["virtual_token_reserves"])
                tapes[mint] = Tape(vq / vt, e["slot"])
        elif kind == "TradeEvent":
            tape = tapes.get(mint)
            if tape is None:
                vq = int(e["virtual_quote_reserves"])
                vt = int(e["virtual_token_reserves"])
                tape = Tape(vq / vt, e["slot"])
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
            if (not tape.decided and mint not in armed
                    and tape.peak >= tape.p0 * PEAK_MULT):
                armed[mint] = tape.peak_slot

    # Drop finished pending flags: a fill for a client id we sent clears it.
    for f in batch["fills"]:
        cid = f["client_id"]
        pending_buys.pop(cid, None)
        pending_sells.pop(cid, None)

    # ---- exits first: they free slots and lock in the trade's result. ----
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
            orders.append({
                "side": "sell", "client_id": cid, "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            pending_sells[cid] = mint
            held.pop(mint, None)
            if len(orders) >= caps["max_orders_per_batch"]:
                return orders

    # ---- entries: re-check the whole armed set every batch, freshest first.
    # A slot freed by an exit above buys at once; nobody waits for a trade.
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
        orders.append({
            "side": "buy", "client_id": cid, "mint": mint,
            "quote_lamports": amount,
            "max_slippage_bps": BUY_SLIPPAGE_BPS,
        })
        pending_buys[cid] = mint
        free -= amount + tx
        slots -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
