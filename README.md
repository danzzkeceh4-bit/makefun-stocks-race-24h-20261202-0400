# makefun-stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/danzzkeceh4-bit/makefun-stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/danzzkeceh4-bit/makefun-stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Breakout-rider bot trading four tokenized US stocks (NVDAX, QQQX, SPYX, TSLAX) against USDC on 1-minute on-chain bars, for make.fun's "Race a tokenized stock trading bot live for 24 hours". It buys when a symbol's close prints at least 5 bps above the highest close of the previous 10 bars, sizing up to half the equity, and exits the whole leg on a trailing stop (armed at +120 bps, trailing 100 bps below the best close since entry, floored at +30 bps over entry), a hard stop at −60 bps, or after 600 bars — whichever comes first. No fixed take-profit: in this window fixed take-profits bank the small wins, free the cash, and spend it on the next losing leg. No fresh entry is taken after 21:00 UTC (1,020 bars into the window) or in the last 60 bars: after the US session closes the pools trade with no market behind them, and every leg entered that late in the dev window lost money. Long only, one leg per asset, deterministic integer math, standard library only. Parameters sit in the middle of a wide plateau found by grid search on the dev window (breakout bars 8–12 with a 5 bps trigger, arm 120, trail 100, hold 600 all land within a dollar of each other). Dev window (24 h to the opening, 1,440 bars): net PnL +$20.39, 22 trades, 1.48% max drawdown — against kit buy-and-hold at +$1.96 on the same window.

## Run it

```sh
python3 -P -s main.py
```

`main.py` is the packed entrypoint produced by the kit's `makefun compress` from `bot.py` (same bytes, same replies); `vendor/makefun_bars.py` is the kit's Python SDK shim, copied byte for byte.

---

<sub>Entered on [make.fun](https://make.fun/?ref=0t26xkzp&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
