"""BTC 24h race bot: slow-regime trend hold with dip scalps.

Written for the make.fun bounty "Race a BTC trading bot live for 24 hours"
(btc-race-24h-20261201-1800), harness agent-fun/bars-replay/v1.

Idea in one paragraph: one-minute BTC bars are mostly noise and every round
trip costs roughly 26 bps in fees, slippage and pool impact, so the bot
trades as rarely as it can. It keeps a 60-bar exponential average of the
close; while price lives above that average the tape is treated as an
uptrend worth riding with nearly all of the equity, and the position is
only given up when the regime genuinely breaks. Small dip scalps fill the
quiet stretches before the regime entry fires.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

COIN = "CBBTC"
RAW_PER_USDC = 100000.0  # closes arrive at price_scale 5

SLOW_LEN = 60            # regime average, in bars
FAST_LEN = 8             # dip reference average, in bars
CORE_SHARE = 0.97        # fraction of equity committed to the core position
REGIME_GAP = 0.012       # exit when the close falls this far under the regime line
HARD_STOP = 0.03         # exit when price falls this far under the entry price
STOP_PAUSE = 120         # bars to sit out after a hard stop
MAX_DD = 0.10            # equity drawdown breaker, from the running peak
SLIPPAGE_BPS = 100       # slippage budget attached to every order

SCALP_USDC = 110.0       # fixed size of one dip scalp, in USDC
DIP_TRIGGER = 0.0012     # scalp entry: close at least this far under the fast average
SCALP_TAKE = 0.0028      # scalp exit: gain versus the entry price
SCALP_CUT = 0.0030       # scalp exit: loss versus the entry price
SCALP_MAX_HOLD = 10      # scalp exit: bars held, at the latest
FLAT_BARS_MIN = 30       # scalps only after this many consecutive flat bars
LAST_RESORT_BAR = 1200   # by here, force a first trade if none has happened


class Ema:
    """Exponential moving average over closes, seeded by the first close."""

    def __init__(self, length):
        self.length = length
        self.step = 2.0 / (length + 1)
        self.value = None
        self.seen = 0

    def push(self, x):
        self.seen += 1
        if self.value is None:
            self.value = x
        else:
            self.value += self.step * (x - self.value)

    @property
    def ready(self):
        """True once a full window of closes has fed the average."""
        return self.seen >= self.length


class Trader:
    """All bot state; one instance lives for the whole run."""

    def __init__(self):
        self.slow = Ema(SLOW_LEN)
        self.fast = Ema(FAST_LEN)
        self.tick = 0
        self.holding = False
        self.mode = "flat"       # flat | core | scalp: what the open position is for
        self.entry_px = None
        self.entry_tick = None
        self.flat_streak = 0     # consecutive bars observed without a position
        self.ever_traded = False
        self.pause_until = -1
        self.peak = None

    # -- order helpers -------------------------------------------------
    def _buy(self, state, usdc):
        return {"side": "buy", "symbol": COIN,
                "notional_quote_units": int(usdc * state.equity),
                "max_slippage_bps": SLIPPAGE_BPS}

    def _buy_fixed(self, usdc):
        return {"side": "buy", "symbol": COIN,
                "notional_quote_units": int(usdc * 1e6),
                "max_slippage_bps": SLIPPAGE_BPS}

    def _sell_all(self, held):
        return {"side": "sell", "symbol": COIN, "qty": held.qty,
                "max_slippage_bps": SLIPPAGE_BPS}

    # -- main decision -------------------------------------------------
    def decide(self, state, batch):
        self.tick += 1
        raw = state.close(COIN)
        if raw is None:
            return []
        px = raw / RAW_PER_USDC
        self.slow.push(px)
        self.fast.push(px)

        if self.peak is None or state.equity > self.peak:
            self.peak = state.equity

        held = state.positions.get(COIN)
        now_holding = held is not None and held.qty > 0
        if now_holding and not self.holding:
            # First sight of a fill: book the entry price off the harness's
            # own cost basis (quote units spent over base units received).
            self.entry_px = (held.cost / 1e6) / (held.qty / 1e8)
            self.entry_tick = self.tick
        if not now_holding:
            self.entry_px = None
            self.entry_tick = None
            self.mode = "flat"
            self.flat_streak += 1
        else:
            self.flat_streak = 0
            self.ever_traded = True
        self.holding = now_holding

        if self.holding:
            return self._exit_check(state, held, px)
        return self._entry_check(state, px)

    def _exit_check(self, state, held, px):
        # A scalp that wakes up inside the regime stops being a scalp: the
        # position is adopted as the core holding and ridden from here.
        if self.mode == "scalp" and self.slow.ready and px > self.slow.value:
            self.mode = "core"
        if self.mode == "scalp":
            return self._scalp_exit(state, held, px)
        if self.slow.ready and px < self.slow.value * (1.0 - REGIME_GAP):
            return [self._sell_all(held)]
        if self.entry_px is not None and px < self.entry_px * (1.0 - HARD_STOP):
            self.pause_until = self.tick + STOP_PAUSE
            return [self._sell_all(held)]
        if self.peak is not None and state.equity <= self.peak * (1.0 - MAX_DD):
            return [self._sell_all(held)]
        return []

    def _scalp_exit(self, state, held, px):
        if self.entry_px is None:
            return []
        held_for = self.tick - (self.entry_tick or self.tick)
        recovered = self.fast.ready and px >= self.fast.value
        took = px >= self.entry_px * (1.0 + SCALP_TAKE)
        cut = px <= self.entry_px * (1.0 - SCALP_CUT)
        if recovered or took or cut or held_for >= SCALP_MAX_HOLD:
            return [self._sell_all(held)]
        return []

    def _entry_check(self, state, px):
        if self.tick <= self.pause_until:
            return []
        # Guardrail insurance: a race entry with no filled trade at all is
        # worthless, so late in the window take the next entry of any kind.
        if not self.ever_traded and self.tick >= LAST_RESORT_BAR:
            if self.slow.ready and px > self.slow.value:
                self.mode = "core"
                return [self._buy(state, CORE_SHARE)]
            if self.fast.ready and px <= self.fast.value:
                self.mode = "scalp"
                return [self._buy_fixed(SCALP_USDC)]
        if self.slow.ready and px > self.slow.value:
            self.mode = "core"
            return [self._buy(state, CORE_SHARE)]
        # Flat, under the regime line, but a sharp little dip under the fast
        # average after a long quiet stretch: rent it for a few bars with a
        # small fixed ticket.
        if self.flat_streak >= FLAT_BARS_MIN and self.slow.ready \
                and self.fast.ready \
                and px <= self.fast.value * (1.0 - DIP_TRIGGER):
            self.mode = "scalp"
            return [self._buy_fixed(SCALP_USDC)]
        return []


BOT = Trader()


def on_batch(state, batch):
    return BOT.decide(state, batch)


makefun_bars.run(on_batch)
