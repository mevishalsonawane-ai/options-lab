# R249: the frozen small-target AI and its forward test (pre-registered 10 Dec 2026)

*Boss, 10 Dec 2026: "Small targets it is" (after R248). Written before the model was frozen and before any day after
13 Nov 2026 was fetched or seen. From here nothing below may change; a change is a new study with a new number.*

## The frozen rule (R248's named cell on R246's selector)
- **Proposers** (5-minute index bars, five indices): ORB15, PDHL, EMA, ST, RSI, BB, SWEEP, PIVOT, BIGBAR, ENGULF, SDZ,
  PIVBRK, PIVREJ, R52. The Donchian family (DON20, BREADTH) is still computed, because the confluence input counts it,
  but is never traded.
- **Inputs**: R246's 217 (market state, VIX, IV / skew / PCR / OI changes, participant OI, flow proxies, zones / pivots,
  indicator library, gamma, OI walls, max pain, trend lines).
- **Model**: R246's blend - 3 LightGBM classifiers (2x net > 0) and 3 LightGBM regressors (2x net, clipped +-5,000,
  Huber delta 1,000), R230's settings, seeds 1-3 - trained ONCE on every priced proposal from 2 Aug 2021 to 13 Nov 2026
  under the -15% / +30% / 30-minute outcome (the label R246 and R248 used). Score = the mean of the two percentiles
  against the frozen training scores.
- **Take** a non-Donchian proposal whose score is at or above the frozen threshold (the 95th percentile of the training
  scores); one open trade per index; at most 3 a day; entries 09:20 - 14:45; R52 never on its index's expiry day.
- **Trade**: buy the 1-ITM option of the nearest expiry at the NEXT minute's open, 1 lot; target +10% of the fill, stop
  -15% of the fill, out 30 minutes after the fill; 15:15 square-off (15:05 on expiry day).
- **Paper only.** Nothing here places or proposes a live order.

## The forward test
- Period: every session after 13 Nov 2026, in order, as the lake receives it. No session is skipped or re-run.
- Priced as R248: r220sim fill rules, dated charges, at 1x and 2x slippage; the ledger keeps every pick.
- Reported at each review: sessions, trades, win rate, net at 1x and 2x, max drawdown, worst day, and the same exit on
  random picks from the same days' proposals (the twins).
- What R248 leads us to expect (2024-26, 2x): about 1 trade a day (more in favourable regimes), ~64% won, about
  +Rs 230 a trade, max drawdown ~Rs 20k. A one-minute-late fill halves this (R248's stress), so the test is only valid
  for next-minute entries.
- **Reviews, fixed now**: after 20 sessions (too few to judge - reported only) and after 60 sessions.
- **Verdict at 60 sessions**: "holding" if the net is > 0 at 2x and the win rate is at least 55%; "failed" if the net at
  1x is <= 0; otherwise "undecided", continue to 120 sessions and judge by the same two lines. A "failed" verdict ends
  the idea; it is not re-tuned.

## Files
- Frozen model and training-score tables: `~/.cache/iraalgo/ai/frozen_r249/` and Drive `IraAlgo-data-lake/brain_models/r249/`
  (not in git); their sha256 in `results/frozen_manifest.json`.
- Runner: `r249forward.py` (`freeze`, `check`, `run`); ledger: `results/forward_ledger.csv`.
