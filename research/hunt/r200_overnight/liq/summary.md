# R200 overnight: a learned score for Liquidity 15+5 (search on 2021 - 2025 only)

Written 30 Nov 2026, about 04:00 IST, for Boss. Research only: nothing in the app changes. It follows `../PREREG.md`, which
was frozen before the search. Signal source: the index for every entry rule. Only the ATM option is bought. The subagent
could not write this file, so it is saved from its report.

## What was done
- **Data and holdout:** R199's Liquidity dataset (10 raw books). The loader `r200load.py` drops every 2026 row, and a test
  proves it.
- **Walk-forward:** test years 2023 (570 rows), 2024 (945) and 2025 (956), each trained only on earlier years, less a
  5-trading-day embargo.
- **New causal features**, each with a look-ahead scramble test: sweep depth past the level, room to the next level, the
  pool's age and test count, zone width, other indices' signals, recent R72 breaks, VIX against its 20-day median, and OI
  build-up at the level's strike.
- **252 variants, 471 registry rows**, append-only, in `registry.csv`, with BH q in `registry_bh.csv`. The families:
  - book / index / side selection;
  - per-trade exit choice;
  - ITM vs ATM;
  - entry delay;
  - learned scores (logistic, boosted trees, ResMLP, ensembles) on many labels.
- **Money:** 2x cost. The sized system runs 2 lots, cut to 1 on the weakest third of training-fold scores. The baseline is
  every candidate at the same average lots. The money is a sum over overlapping raw candidates, so it is a ranking test, not
  an account.

## Result: three finalists, one idea
The idea: score "did the app's exit (app29) make money on this signal", then cut the weakest third to 1 lot.

| # | variant | 2023 | 2024 | 2025 | pooled sized / base | DD sized / base | day t | BH q | AUC (95%) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | SC_lr_c001_app29_pos_F0_size (logistic, C 0.001) | +Rs 8,435 | +Rs 39,940 | +Rs 62,158 | Rs 3,46,513 / Rs 2,35,979 | Rs 64,200 / Rs 66,688 | 3.83 | 0.020 | 0.586 (0.559 - 0.612) |
| 2 | SC_hgb_app29_pos_F2_size (shallow trees, new features) | +Rs 4,214 | +Rs 36,622 | +Rs 78,573 | Rs 3,44,191 / Rs 2,24,782 | Rs 59,942 / Rs 66,660 | 3.60 | 0.020 | 0.555 (0.529 - 0.579) |
| 3 | SC_lr_app29_pos_F0_size (logistic, C from a grid) | +Rs 4,305 | +Rs 34,267 | +Rs 62,054 | Rs 3,34,322 / Rs 2,33,696 | Rs 63,022 / Rs 68,038 | 3.59 | 0.020 | 0.577 (0.550 - 0.602) |

These are under app29 (R196's port of the app's exits), on 2,471 rows over 643 days. Under the real app engine, which runs
only from 21 Nov 2024 to Dec 2025, the day t values are 3.46, 2.77 and 3.37.

## Reading
- **Why this works when R199 didn't:** R199 trained on "up 30 minutes later". Trained on the app exit's own outcome instead,
  the same inputs rank it. Median AUC is 0.557 with the app-exit label, against 0.503 with the 30-minute label.
- **The main driver** is how far the bar closed past the level (break_atr, AUC 0.55 - 0.62 in every year), plus the move in
  the trade's direction and a low opposing wick. This fits the app's "failed break" exit.
- **Nothing else worked:** book selection (t 1.2), exit choice (1.27), ITM vs ATM (1.24), entry delay (0.35), and level OI
  alone (1.96).

## Caveats
- **2023 is thin:** +Rs 4k - 8k, and flat or negative when each book is ranked only against itself.
- **The search was adaptive:** groups E - I were added after the first rows were seen, so treat the q values as optimistic.
- **The finalists are one idea:** they will pass or fail together.
- **The 2026 holdout is not virgin:** R199 already read it.
- **app29 is a port** of the app's exits, not the real app engine.
- **Not computed:** the combined R72 / Liquidity priority view.

The holdout recipe is `python r200holdout.py <finalist ids>`, run from this folder. It is for the holdout agent only.
