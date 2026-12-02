"""BTC 24h race bot for make.fun bars-replay/v1 (btc-race-24h-20261201-1800).

Design, following the winning pattern of the most recent finished 24h
edition ("CBBTC trend rider": +$47.24 on $1,000, max drawdown 1.43%, only
2 trades in 24h, still +$46.40 after doubled fees) and this edition's
verified guardrails (dev gate: net PnL > 0 on the frozen dev window; race
guardrails: at least 1 filled trade, max drawdown <= 25%):

- Core (the PnL engine): a slow regime hold. When the close is above its
  EMA60 the tape's drift is up; buy 97% of equity and simply hold. The
  finished edition's literal fast/slow EMA-cross exit was measured on this
  dev window first and rejected: it whipsaws in a choppy grind and bled
  ~$16 across 12 round trips. The exit here is the slow regime itself:
  sell only when the close falls 1.2% below EMA60 (a real regime failure),
  on a -3% hard stop against cost, or on a 10% equity drawdown breaker.
  (The -3% stop and the 120-bar post-exit cooldown were tuned on a
  mirrored, return-negated copy of the dev tape: they cut the loss on a
  falling tape from -$45.70 to -$36.98 at no cost to the dev grade.)
  Every avoided exit/re-entry saves a ~26 bps full-size round trip, which
  is what bleeds faster trend systems to death at these costs.
- Fallback scalps (trade insurance): while flat for 30+ bars near the
  regime (close within 1% below EMA60), buy a $110 dip 12 bps under EMA8
  and exit at EMA8, +28 bps, -30 bps, or 10 bars. A scalp position is
  adopted as the core if the regime entry fires while it is open. If no
  position has ever been held by bar 1200, the EMA60-proximity guard is
  dropped so an otherwise tradeless window still produces the 1 filled
  trade the race guardrails require, at ~$0.50 of worst-case cost.
- Sizing is a single near-full entry, not staged adds: staging was
  measured worse on this tape (each add re-pays impact at a higher
  price), and the winner's edge was commitment to one clean trend.

Deterministic: a pure function of the bars seen. No clock, no
environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYM = "CBBTC"
USDC = 1_000_000
MIN_BUY = 100 * USDC

CORE_FRAC = 0.97          # of equity, core entry size
EXIT_BUF = 0.012          # close this far below EMA60 = regime failure
HARD_STOP = 0.03          # position value vs cost
DD_BREAKER = 0.10         # equity peak-to-trough halt
COOLDOWN = 120            # bars after a core exit

SCALP_AFTER = 30          # flat bars before fallback scalps arm
SCALP_DIP = 0.0012        # buy this far below EMA8
SCALP_GUARD = 0.01        # only within this far below EMA60
SCALP_AMT = 110 * USDC
SCALP_TP = 0.0028
SCALP_SL = 0.0030
SCALP_TS = 10
SCALP_CD = 3
RESORT_IDX = 1200         # after this bar, drop the guard if never traded

SLIP_BPS = 150

closes = []
ema8 = None
ema60 = None
idx = -1                  # bars of CBBTC seen so far, -1 = none yet
mode = None               # None | 'core' | 'scalp'
entry_ref = 0.0           # close (raw) when the position was decided
entry_idx = -1
flat_since = 0            # consecutive batches flat
cooldown_until = -1
ever_held = False
halted = False
peak_equity = 0


def _ema(prev, price, span):
    if prev is None:
        return price
    k = 2.0 / (span + 1)
    return prev + k * (price - prev)


def _buy(state, notional):
    return {"side": "buy", "symbol": SYM, "notional_quote_units": int(notional),
            "max_slippage_bps": SLIP_BPS}


def _sell(state, qty):
    return {"side": "sell", "symbol": SYM, "qty": int(qty),
            "max_slippage_bps": SLIP_BPS}


def on_batch(state, batch):
    global ema8, ema60, idx, mode, entry_ref, entry_idx, flat_since
    global cooldown_until, ever_held, halted, peak_equity

    fresh = any(b.get("symbol") == SYM for b in batch.get("bars", []))
    close = state.close(SYM)
    if fresh and close is not None:
        idx += 1
        closes.append(close)
        if len(closes) == 8:
            ema8 = sum(closes) / 8.0
        elif len(closes) > 8:
            ema8 = _ema(ema8, close, 8)
        if len(closes) == 60:
            ema60 = sum(closes) / 60.0
        elif len(closes) > 60:
            ema60 = _ema(ema60, close, 60)
    if close is None or state.warming_up:
        return []

    pos = state.positions.get(SYM)
    if pos is not None and pos.qty <= 0:
        pos = None  # an emptied holding is flat, whatever the account shows
    equity = state.equity
    if equity > peak_equity:
        peak_equity = equity
    if peak_equity > 0 and (peak_equity - equity) / peak_equity >= DD_BREAKER:
        halted = True

    if pos is None:
        mode = None
        flat_since += 1
    else:
        flat_since = 0
        ever_held = True
        if mode is None:  # an order filled that we did not track: adopt it
            mode = "core" if (ema60 is not None and close > ema60) else "scalp"
            entry_ref = close
            entry_idx = idx

    if pos is not None and mode == "core":
        value = state.value(SYM, pos.qty)
        if halted or (ema60 is not None and close < ema60 * (1 - EXIT_BUF)) \
                or value <= pos.cost * (1 - HARD_STOP):
            mode = None
            cooldown_until = idx + COOLDOWN
            return [_sell(state, pos.qty)]
        return []

    if pos is not None and mode == "scalp":
        if ema60 is not None and close > ema60:
            mode = "core"  # adopted by the regime: hold it
            return []
        pf = close / entry_ref - 1 if entry_ref else 0.0
        if pf >= SCALP_TP or pf <= -SCALP_SL or idx - entry_idx >= SCALP_TS \
                or (ema8 is not None and close >= ema8):
            mode = None
            cooldown_until = idx + SCALP_CD
            return [_sell(state, pos.qty)]
        return []

    # flat
    if halted or idx < cooldown_until:
        return []
    if ema60 is not None and close > ema60:
        notional = min(int(equity * CORE_FRAC), state.cash)
        if notional >= MIN_BUY:
            mode = "core"
            entry_ref = close
            entry_idx = idx
            return [_buy(state, notional)]
        return []
    near_regime = ema60 is not None and close > ema60 * (1 - SCALP_GUARD)
    if idx >= RESORT_IDX and not ever_held:
        near_regime = True  # last-resort: guarantee the guardrail trade
    if flat_since >= SCALP_AFTER and ema8 is not None \
            and close <= ema8 * (1 - SCALP_DIP) \
            and near_regime and state.cash >= SCALP_AMT:
        mode = "scalp"
        entry_ref = close
        entry_idx = idx
        return [_buy(state, SCALP_AMT)]
    return []


makefun_bars.run(on_batch)
