"""Dislocation Inventory Controller for hourly Solana bars (make.fun solana-bars-1h).

Mechanism: a target-weight inventory controller, not an event ladder. Each bar
the bot recomputes desired portfolio weights and trades only the difference
between target and current inventory, in capped per-bar steps (a drip), so
pool price impact -- which grows with the square of order size -- stays small.

Two sleeves feed the target weights:

1. Dislocation seats (the edge). An asset whose close sits at least 6% below
   its trailing 36-hour high, with the fall stabilising (last hour not down,
   last three hours not down more than 0.5%), earns a seat at 24.5% target
   weight; at most four seats, deepest dislocation first. A seat is released
   when the dislocation closes back above -6% or after 72 bars. Deep
   capitulation (below -12%) needs no stabilisation confirm. Otherwise the
   default inventory is cash, which is what beats buy-and-hold in a falling
   or drifting tape.

2. Up-regime beta inventory (insurance). Only when the equal-weight index of
   the universe stands more than 3.5% above its level at the window start,
   with at least 5 of 7 assets up over 12 hours, does the bot hold a 55%
   gross inverse-volatility basket; it switches off if the index falls back
   below +1% or drops 1% over 12 hours. Bounce-from-crash strength alone
   never triggers it, so it cannot buy the top of a relief rally.

A late guardrail probe buys a small basket after bar 63 if fewer than eight
orders have been sent, so a calm final window still meets the trade minimum.

Deterministic: no clock, no randomness, sorted iteration everywhere.
"""

import math
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- dislocation seat parameters (plateau-checked, see README) ---
DD_ENTRY = -0.06        # seat entry: close vs trailing 36h high
DD_EXIT = -0.06         # seat release: dislocation closed above this
DD_EXTREME = -0.12      # capitulation: no stabilisation confirm needed
DD_WINDOW = 36
SEATS = 4
SEAT_WEIGHT = 0.245     # just under the 25% per-asset cap
SEAT_MAX_AGE = 72
BOUNCE_R3 = -0.005      # stabilisation: 3h return no worse than -0.5%
# --- up-regime beta parameters ---
BETA_GROSS = 0.55
BETA_LEVEL_ON = 0.035   # index level vs window start
BETA_LEVEL_OFF = 0.01
BETA_BREADTH = 5        # of 7 assets up over 12h
BETA_OFF_R12 = -0.01
# --- inventory control parameters ---
MAX_GROSS = 0.98
DEADBAND = 0.01         # ignore target deltas under 1% of equity
DRIP_USD = 1300.0       # max order step per asset per bar (impact control)
MIN_ORDER_USD = 25.0
MAX_SLIPPAGE_BPS = 800
PROBE_AGE = 63
PROBE_USD = 300.0


class Controller:
    def __init__(self):
        self.closes = {}    # symbol -> [close, ...] in arrival order
        self.highs = {}     # symbol -> [high, ...]
        self.first_close = {}
        self.seats = {}     # symbol -> age in bars
        self.beta_on = False
        self.orders_sent = 0
        self.probe_done = False
        self.age = -1

    def _record(self, batch):
        for bar in batch["bars"]:
            sym = bar["symbol"]
            close = int(bar["c"])
            high = int(bar["h"])
            self.closes.setdefault(sym, []).append(close)
            self.highs.setdefault(sym, []).append(high)
            if sym not in self.first_close:
                self.first_close[sym] = close

    def _ret(self, sym, k):
        series = self.closes[sym]
        back = series[max(0, len(series) - 1 - k)]
        return series[-1] / back - 1.0

    def _drawdown(self, sym):
        highs = self.highs[sym][-DD_WINDOW:]
        return self.closes[sym][-1] / max(highs) - 1.0

    def _vol(self, sym):
        series = self.closes[sym][-25:]
        if len(series) < 4:
            return 0.008
        rets = [math.log(series[t] / series[t - 1]) for t in range(1, len(series))]
        vol = statistics.pstdev(rets)
        return vol if vol > 0 else 0.008

    def on_batch(self, state, batch):
        self._record(batch)
        self.age += 1
        if state.warming_up:
            return []
        symbols = sorted(s for s in self.closes if state.close(s) is not None)
        if not symbols:
            return []

        feats = {}
        for sym in symbols:
            feats[sym] = {
                "r1": self._ret(sym, 1),
                "r3": self._ret(sym, 3),
                "r12": self._ret(sym, 12),
                "dd": self._drawdown(sym),
                "level": self.closes[sym][-1] / self.first_close[sym] - 1.0,
                "vol": self._vol(sym),
            }
        breadth12 = sum(1 for s in symbols if feats[s]["r12"] > 0)
        idx_level = sum(feats[s]["level"] for s in symbols) / len(symbols)
        idx_r12 = sum(feats[s]["r12"] for s in symbols) / len(symbols)

        # Seat exits: dislocation closed, or seat held a full final window.
        for sym in list(self.seats):
            self.seats[sym] += 1
            if feats[sym]["dd"] > DD_EXIT or self.seats[sym] > SEAT_MAX_AGE:
                del self.seats[sym]

        # Seat entries: deepest dislocation first, stabilisation confirmed
        # unless the washout is already capitulation-deep.
        for sym in sorted(symbols, key=lambda s: feats[s]["dd"]):
            if len(self.seats) >= SEATS:
                break
            if sym in self.seats:
                continue
            dd = feats[sym]["dd"]
            if dd > DD_ENTRY:
                continue
            if dd > DD_EXTREME and (feats[sym]["r3"] < BOUNCE_R3 or feats[sym]["r1"] < 0):
                continue
            self.seats[sym] = 0

        targets = {s: (SEAT_WEIGHT if s in self.seats else 0.0) for s in symbols}

        # Up-regime beta inventory, hysteresis on the index level.
        if not self.beta_on:
            if self.age >= 12 and idx_level > BETA_LEVEL_ON and breadth12 >= BETA_BREADTH:
                self.beta_on = True
        elif idx_level < BETA_LEVEL_OFF or idx_r12 < BETA_OFF_R12:
            self.beta_on = False
        if self.beta_on:
            inv = {s: 1.0 / max(feats[s]["vol"], 0.003) for s in symbols}
            total = sum(inv.values())
            for sym in symbols:
                targets[sym] = max(targets[sym], BETA_GROSS * inv[sym] / total)

        gross = sum(targets.values())
        if gross > MAX_GROSS:
            for sym in symbols:
                targets[sym] *= MAX_GROSS / gross

        equity_usd = state.equity / 1e6
        # Sells in this reply do not fund buys in the same reply, so the
        # cash budget is spent down sequentially across this bar's buys.
        cash_budget_usd = state.cash / 1e6
        orders = []
        for sym in symbols:
            held = state.positions.get(sym)
            pos_usd = state.value(sym, held.qty) / 1e6 if held else 0.0
            delta = min(targets[sym], SEAT_WEIGHT) * equity_usd - pos_usd
            if abs(delta) < DEADBAND * equity_usd:
                continue
            step = max(-DRIP_USD, min(DRIP_USD, delta))
            if abs(step) < MIN_ORDER_USD:
                continue
            if step > 0:
                # Respect the weight cap and cash exactly as the harness
                # measures them, so no order is rejected for size: a seat
                # target of 24.5% can still breach 25% after a price rise
                # between decision and fill if the step is not clipped.
                room_usd = state.weight_room(sym) / 1e6 * 0.97
                step = min(step, room_usd, cash_budget_usd)
                if step < MIN_ORDER_USD:
                    continue
                cash_budget_usd -= step
                orders.append({
                    "side": "buy",
                    "symbol": sym,
                    "notional_quote_units": int(step * 1e6),
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
            elif held and pos_usd > 0:
                sell_qty = int(held.qty * min(1.0, -step / pos_usd))
                if sell_qty > 0:
                    orders.append({
                        "side": "sell",
                        "symbol": sym,
                        "qty": sell_qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })

        # Guardrail probe: a quiet window must still reach eight trades.
        if not orders and not self.probe_done and self.age >= PROBE_AGE and self.orders_sent < 8:
            self.probe_done = True
            for sym in symbols:
                held = state.positions.get(sym)
                pos_usd = state.value(sym, held.qty) / 1e6 if held else 0.0
                if pos_usd < 50:
                    orders.append({
                        "side": "buy",
                        "symbol": sym,
                        "notional_quote_units": int(PROBE_USD * 1e6),
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    })

        self.orders_sent += len(orders)
        return orders


_controller = Controller()

if __name__ == "__main__":
    makefun_bars.run(_controller.on_batch)
