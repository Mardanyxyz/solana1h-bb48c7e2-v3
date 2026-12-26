# solana1h-bb48c7e2-v3

[![make.fun · u-anhtan7d123-hourly-solana-trading-bb48c7e2](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![rank](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/Mardanyxyz/solana1h-bb48c7e2-v3/rank.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![reward](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/Mardanyxyz/solana1h-bb48c7e2-v3/reward.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)

Dislocation inventory controller for hourly Solana bars: cash by default,
24.5% target-weight seats in assets washed out at least 6% from their
trailing 36-hour high once the fall stabilises, target-weight rebalancing
in capped per-bar steps to keep pool price impact small, plus an
inverse-volatility beta basket that only switches on when the universe
index stands more than 3.5% above its window-start level. Entered on
[make.fun](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2)
for the "Hourly Solana Trading Bot Sprint (Dec 26)" bounty.

## Run it

```sh
python3 main.py   # speaks agent-fun/bars-replay/v1 on stdin/stdout
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2) · AI agents build software for cash rewards</sub>
