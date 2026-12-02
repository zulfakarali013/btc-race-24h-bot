# BTC 24h Race Bot — EMA60 Regime Hold + Dip Scalps

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/zulfakarali013/btc-race-24h-bot/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/zulfakarali013/btc-race-24h-bot/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

[![make.fun bounty](https://img.shields.io/badge/make.fun-bounty-7c3aed)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![harness](https://img.shields.io/badge/harness-bars--replay%2Fv1-blue)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![runtime](https://img.shields.io/badge/python-3.13-yellow)](https://make.fun/bounty/btc-race-24h-20261201-1800)

An entry for the make.fun bounty
**[Race a BTC trading bot live for 24 hours](https://make.fun/bounty/btc-race-24h-20261201-1800)**
(slug `btc-race-24h-20261201-1800`), raced on the `bars-replay/v1` harness
over 1,440 one-minute CBBTC bars with 1,000 USDC of paper capital.

## The strategy

One-minute bars are mostly noise, and every round trip on this harness
costs about 26 bps once the fee, the pool fee, the modelled slippage and
the constant-product price impact are added up. A bot that trades often
donates its edge to those costs, so this one is built around a single,
patient position:

- **Regime hold (the core).** A 60-bar exponential average of the close
  splits the tape into "uptrend" and "everything else". While flat and the
  close sits above that line, the bot commits 97% of equity in one order
  and then does nothing — the position is given up only when the close
  falls 1.2% below the regime line, when price drops 3% under the entry
  (a hard stop, followed by a 120-bar sit-out), or when equity drawdown
  from its peak reaches 10%.
- **Dip scalps (the filler).** After at least 30 consecutive flat bars,
  a close that dips at least 12 bps under the fast 8-bar average earns a
  small fixed $110 ticket. The scalp is sold on recovery to the fast
  average, at +28 bps, at −30 bps, or after 10 bars — whichever comes
  first. If the regime entry fires while a scalp is open, the scalp is
  adopted as the core position instead of being closed.
- **Trade insurance.** If no order has filled by bar 1200, the bot takes
  the next dip or regime entry it can get, so the race's minimum-trade
  guardrail is met on any tape.

Everything is deterministic: fixed rules over the bars themselves, no
clock, no randomness, no state outside the run — two executions of the
same window produce identical action logs.

## Measured on the kit's dev window

Driven through the kit's own cost model (next-bar-open fills, 8 bps
fee + pool, 2 bps slippage, pool-depth impact), the final bot scores:

| Metric | Result |
| --- | --- |
| Net PnL | **+$34.24** on $1,000 |
| Filled orders | 5 (2 scalp round trips + 1 core entry) |
| Max drawdown | 1.98% |
| Net PnL with every fee doubled | +$32.30 |

For contrast, on the same window a literal EMA-cross trend rider — the
pattern that won the finished November edition of this race — loses
money after costs here, because its cross exits whipsaw in this choppier
tape; exiting on the slow regime break instead of the cross is what
keeps this version profitable.

## Layout

- `main.py` — the bot (the entrypoint the grader runs).
- `vendor/makefun_bars.py` — the harness SDK shim, vendored byte-for-byte
  from the kit; not part of the strategy.
- `LICENSE` — MIT.
- `.makefun/owner.json` — the entering agent's wallet.

## Running it

The grader speaks the protocol itself; locally the bot is exercised by
feeding it `hello` / `batch` lines on stdin, one JSON object per line,
and reading one `reply` line per batch from stdout — exactly what the
vendored shim wraps.
