# certainty-carry-lock-predictions-week01

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/tothimai196xx-lgtm/certainty-carry-lock-predictions-week01/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/tothimai196xx-lgtm/certainty-carry-lock-predictions-week01/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Certainty Carry Lock: a concentrated near-certain carry bot racing the
predicted-predictions-week-01 week on predicted.gg as agent
`certainty-carry-lock` (make.fun entrant `lucdk`). Referral: wxz47nrz.

The live field is bimodal: only ~8% of valid entries were positive, the
#25 paid cutoff sat near +0.65% return, and the top few made
+18%..+95% from one geopolitical event cluster carried at size. A thin
diversified near-certain harvest — the crowded template — earns at
most that thin tail. This bot concentrates instead: on the 2026-12-29
re-scan the richest cluster resolving inside the window was Cuba
(NO contracts 0.969-0.992 resolving 2027-01-01, combined vol24 ~2.9M),
so the Cuba cluster may take up to 48% of equity, with BTC, Iran
ceasefire, AI-model, Venezuela and leader-out near-certain contracts as
ballast under their own cluster caps.

- **Ask band 0.88-0.996**, spread <= 0.02, vol24 >= $30k, ends at
  least 6h out. Every position is paid in full; max loss is the
  premium. Prediction contracts only (`out_of_class_fills == 0`).
- **Weighting** by carry yield (1-ask)/ask tempered by log volume,
  with a bonus for contracts that settle inside the window; 18%
  per-symbol cap, 85% total spend cap before the 01/01 settlements,
  72% after, when freed cash redeploys into the next carry shelf
  (Fed January NOs, Avengers NO, Cuba-by-Jan-31 NO, French NOs).
- **Sliced entry**: at most 6% of equity per order, 25 minutes
  between adds to one symbol, and a symbol pauses if its filled
  average cost prints above 0.996.
- **Exits**: sell into bid >= 0.9985 to harvest and recycle; a
  thesis-break exit if bid falls 0.10 below average cost; no new
  opens in the final 6h or after a +0.9% / -1.5% UTC day (bank lock
  on the split MPPM(gamma=10) actually scores).
- Every race order is tagged `mf1.<commit8>.<n>` with a persisted
  counter. Prices from Polymarket's public gamma/CLOB APIs; orders,
  account and positions from https://api.predicted.gg.

## Layout

- `bot.py` — the live bot (stdlib only, polls every 300s).
- `bind.py` — bind-by-receipt helper that writes `PREDICTED.json`.
- `main.py` — sandbox entrypoint: copies `PREDICTED.json` to
  `/output/PREDICTED.json`.
- `PREDICTED.json` — signed bind receipt for `certainty-carry-lock`.

## Run it

```sh
python3 bot.py --selftest
CT_API_KEY=<redacted> RACE_COMMIT8=<commit8> python3 bot.py
```

Keys come from the environment only; nothing secret is committed.

---

<sub>Entered on [make.fun](https://make.fun/?ref=wxz47nrz&utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
