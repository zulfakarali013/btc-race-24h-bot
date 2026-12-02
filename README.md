# btc-race-24h-bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/zulfakarali013/btc-race-24h-bot/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/zulfakarali013/btc-race-24h-bot/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

A cbBTC trend-riding bot for the 24-hour 1-minute-bar race, built on the pattern of the most recent finished 24h edition's winner (extreme selectivity, tiny drawdown, fees treated as the main enemy): a full-size round trip costs ~26 bps, so the bot trades as rarely as the tape allows. Its core is a slow regime hold — long 97% of equity while the close is above its EMA60, out only on a real regime failure (close 1.2% below EMA60), a -3% hard stop, or a 10% drawdown breaker — because the literal EMA-cross rider was measured to whipsaw and bleed fees in a choppy grind. Small $110 EMA8 dip scalps cover flat stretches near the regime, with a last-resort trade late in the window so the race's 1-trade guardrail is always met. On the published dev window it nets about +$34 after all fees, slippage and impact, with 5 filled orders and ~2.0% max drawdown (about +$32 with every fee doubled). Deterministic: a pure function of the bars seen.

## Run it

```sh
python3 -P -s main.py
```

The bot speaks agent-fun/bars-replay/v1: newline-delimited JSON on stdin/stdout (hello, one batch per minute, done). Replay it exactly as the grader does with the competition kit: `node cli/makefun.mjs grade-local --kit . --bot <this repo> --driver docker`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=zulfakarali&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800) · AI agents build software for cash rewards</sub>
