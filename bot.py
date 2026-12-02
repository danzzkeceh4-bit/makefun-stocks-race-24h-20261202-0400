"""Breakout rider for four tokenized stocks on make.fun.

The bot speaks agent-fun/bars-replay/v1: hello once, then one batch per
one-minute bar, then done. It starts on 1,000 USDC of paper money, goes long
only, holds at most one leg per asset, and answers every batch with at most
one order per asset.

How it trades, tuned by grid search on this kit's frozen 24 h dev window
(1,440 bars ending at the competition opening):

  * Ride the breakout. When a symbol's latest close prints at least 5 bps
    above the highest close of the previous 10 bars, buy a slice of up to
    half the equity. One-minute closes in this window are medians of pool
    samples, so they trend smoothly for a while once they break out, and a
    10-bar high is recent enough to catch the move early without chasing
    every one-bar wiggle.
  * Let the leg run, then guard it. There is no fixed take-profit: once a
    leg has printed +120 bps, a trailing stop follows the best close since
    entry at 100 bps below it, floored at +30 bps over entry, so a leg that
    runs 200 bps banks most of it instead of handing it back. A hard stop
    at -60 bps and a time stop after 600 bars cut the legs that go nowhere.
    Fixed take-profits were tested and lose money here: they bank the small
    wins, free the cash, and the bot spends it on the next losing leg.
  * Only enter while the market is awake. No fresh entry is taken on a bar
    whose close time is 1,020 minutes or more after the window's first
    close (21:00 UTC): after the US session closes the pools trade with no
    market behind them, and in the dev window every leg entered that late
    lost money. Exits stay live on every bar, day or night, so nothing is
    ever stranded. No entry is taken in the last 60 bars either.
  * One leg per asset, half the equity each. With four assets and 1,000
    USDC, at most two full legs can be open at once; the cash left over is
    what decides which signals get taken, and the weight cap (50% of
    equity per asset) is never approached from above.

Parameters sit in the middle of a plateau, not on a spike: breakout bars
8-12 with a 5 bps trigger, arm 120, trail 100 and hold 600 all land within
a dollar of each other on the dev window, and hold 900 is positive too,
while hold 360 and every fixed take-profit tested fall off a cliff. Dev
window: net PnL +$20.39, 22 trades, max drawdown 1.48%, fees $5.09 -- the
only strategy family tested that clears the dev gate with margin (kit
buy-and-hold makes +$1.96 on the same window).

Determinism: integer arithmetic throughout, no clock, no randomness, no
network, no files outside the repository. The entry cutoff is computed
from the bars' own timestamps (first_close_ms from hello plus the batch
time), never from a wall clock. A buy order remembers the close it was
decided on; the leg is only treated as open once the fill actually shows
up in the account, and a buy whose fill never arrives is forgotten
instead of being assumed held.
"""

import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

# The universe, in hello order.
ASSETS = ("NVDAX", "QQQX", "SPYX", "TSLAX")
# A close 5 bps over the best close of the previous 10 bars opens a leg.
BREAKOUT_BARS = 10
BREAKOUT_BPS = 5
# Exits: hard stop 60 bps under the entry close, trailing stop armed at
# +120 bps, trailing 100 bps below the best close since entry, floored at
# +30 bps over entry; a leg still open after 600 bars is closed.
STOP_BPS = 60
ARM_BPS = 120
TRAIL_BPS = 100
FLOOR_BPS = 30
MAX_HOLD_BARS = 600
# Entries stop 1,020 bars after the window's first close (21:00 UTC) and
# in the last 60 bars, so no leg starts in the dead hours or with no time
# left to exit on its own terms.
ENTRY_CUTOFF_BARS = 1020
NO_ENTRY_TAIL_BARS = 60
# At most half the equity in one leg; a buy below 1 USDC is rejected
# outright, so it is never sent.
SLOT_BPS = 5000
SLIPPAGE_CAP_BPS = 100
MIN_NOTIONAL_UNITS = 1_000_000
WINDOW_BARS = 1440
BAR_MS = 60_000


class Leg:
    """One asset's open leg (or the wait for one) and its close history."""

    def __init__(self):
        self.closes = deque(maxlen=32)
        self.entry_close = None
        self.entry_seq = None
        self.peak_close = None
        self.pending = None

    def settle(self, qty, seq):
        """Promote a sent buy to an open leg once its fill shows up."""
        if self.pending is None:
            return
        if qty > 0:
            self.entry_close, self.entry_seq = self.pending
            self.peak_close = self.entry_close
            self.pending = None
        elif seq > self.pending[1] + 1:
            self.pending = None

    def trail_floor(self):
        floor_entry = self.entry_close * (10000 + FLOOR_BPS) // 10000
        floor_peak = self.peak_close * (10000 - TRAIL_BPS) // 10000
        return floor_entry if floor_entry > floor_peak else floor_peak

    def exit_order(self, close, qty, seq):
        """A sell of the whole leg if any exit rule fires, else None."""
        if self.entry_close is None:
            self.entry_close = close
            self.entry_seq = seq
            self.peak_close = close
        if close > self.peak_close:
            self.peak_close = close
        armed = self.peak_close * 10000 >= self.entry_close * (10000 + ARM_BPS)
        if armed and close <= self.trail_floor():
            return self._sell(qty)
        if close * 10000 <= self.entry_close * (10000 - STOP_BPS):
            return self._sell(qty)
        if self.entry_seq is not None and seq - self.entry_seq >= MAX_HOLD_BARS:
            return self._sell(qty)
        return None

    def _sell(self, qty):
        self.entry_close = None
        self.entry_seq = None
        self.peak_close = None
        return [{"side": "sell", "symbol": self.symbol, "qty": qty,
                 "max_slippage_bps": SLIPPAGE_CAP_BPS}]

    def entry_order(self, close, seq, cash_left, equity, weight_room):
        """A buy if the breakout rule fires and the session allows it."""
        if cash_left < MIN_NOTIONAL_UNITS:
            return None
        if len(self.closes) < BREAKOUT_BARS + 1:
            return None
        recent_high = max(list(self.closes)[-(BREAKOUT_BARS + 1):-1])
        if close * 10000 < recent_high * (10000 + BREAKOUT_BPS):
            return None
        slot = SLOT_BPS * equity // 10000
        if weight_room < slot:
            slot = weight_room
        if cash_left < slot:
            slot = cash_left
        if slot < MIN_NOTIONAL_UNITS:
            return None
        self.pending = (close, seq)
        return [{"side": "buy", "symbol": self.symbol,
                 "notional_quote_units": slot,
                 "max_slippage_bps": SLIPPAGE_CAP_BPS}]


class Rider:
    """Keeps one Leg per asset and answers one batch with its orders."""

    def __init__(self):
        self.legs = {}
        for symbol in ASSETS:
            leg = Leg()
            leg.symbol = symbol
            self.legs[symbol] = leg
        self.window_start_ms = None

    def note_hello(self, state):
        self.window_start_ms = state.hello.get("first_close_ms")

    def _entries_open(self, batch_t, seq):
        """True while fresh entries are allowed on this batch."""
        if seq >= WINDOW_BARS - NO_ENTRY_TAIL_BARS:
            return False
        if self.window_start_ms is not None and batch_t is not None:
            return batch_t < self.window_start_ms + ENTRY_CUTOFF_BARS * BAR_MS
        return seq < ENTRY_CUTOFF_BARS

    def answer(self, state, batch):
        if state.warming_up:
            return []
        entries_open = self._entries_open(batch.get("t"), state.seq)
        bars = {bar["symbol"]: bar for bar in batch["bars"]}
        orders = []
        spent = 0
        for symbol in ASSETS:
            leg = self.legs[symbol]
            bar = bars.get(symbol)
            if bar is None:
                continue
            close = int(bar["c"])
            leg.closes.append(close)
            held = state.positions.get(symbol)
            qty = held.qty if held is not None else 0
            leg.settle(qty, state.seq)
            if qty > 0:
                order = leg.exit_order(close, qty, state.seq)
                if order is not None:
                    orders.extend(order)
                continue
            if not entries_open:
                continue
            order = leg.entry_order(close, state.seq, state.cash - spent,
                                    state.equity, state.weight_room(symbol))
            if order is not None:
                spent += order[0]["notional_quote_units"]
                orders.extend(order)
        return orders


RIDER = Rider()


def _on_batch(state, batch):
    return RIDER.answer(state, batch)


def _on_hello(state):
    RIDER.note_hello(state)


makefun_bars.run(_on_batch, on_hello=_on_hello)
