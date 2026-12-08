# R200 overnight, R72 Breadth Donchian: can a learned score improve it?

Written 30 Nov 2026 (about 04:30 IST) for Boss, under `../PREREG.md`, which was frozen before the search. Research only:
nothing in the app changes. Signal source: the index. Only the option is bought. The subagent could not write this file,
so it is saved from its report.

## Short answer
- **677 variants**, all in `registry.csv`, built from 79 scores (model x label x inputs). No 2026 row was read.
- **Three finalists by the PREREG rule.** All are sizing scores (2 lots, cut to 1 on the weakest third of a ResMLP score),
  judged under **"hold 15 minutes"**, not the app's exit.

| # | variant | 2023 | 2024 | 2025 | day t | DD sys / base |
|---|---|---|---|---|---|---|
| 1 | E_rank_tb10_tb20_y15_new / size3 / h15 | +30,600 | +1,04,359 | +2,72,350 | 5.70 | 8.39 / 11.11 lakh |
| 2 | K_M2_tb10_new / size3 / h15 | +38,137 | +87,468 | +2,52,780 | 5.45 | 8.41 / 11.02 lakh |
| 3 | E_rank_tb20_y15_new / size3 / h15 | +15,066 | +1,09,858 | +2,21,458 | 5.19 | 9.02 / 11.22 lakh |

Figures are sized minus baseline, in rupees, at 2x cost.

- **The app's exit cannot produce a finalist.** It is priced only from 21 Nov 2024, so 2023 has no rows. Best app-exit lead:
  H_M2_tb20_new / size4, +17,634 on 2024's 400 rows and +2,09,301 on 2025's 3,700 rows, day t 4.20. Finalist 1's score under
  the app's exit: +7,951 / +1,75,022, day t 3.51.
- **The money is still negative.** Finalist 1 loses Rs 5.39 lakh pooled, against the baseline's Rs 9.46 lakh. The score moves
  lots away from bad candidates; it does not make raw R72 profitable at 2x cost.

## What carried it
- Labels: the 15-minute and the +10% / +20% barrier labels, in ResMLP ensembles.
- New features: today's break counts (this index, the other side, all indices) and the time since the last break. ResMLP AUC
  on ret15 > 0 rises from 0.541 to 0.552 with the new features.

## What failed
- Regression labels (AUC 0.48 - 0.52).
- Cost-aware thresholds.
- Per-index and per-side models.
- Boosted-tree grids.
- 1-ITM vs ATM (t -1.1 to 0.9).
- Delayed entry (t -1.6 to 0.1).
- Per-trade exit choice: it mostly picks the 15-minute hold, and "always hold 15" alone gives t 2.05.

## Honesty checks
- **Placebo:** 200 random scores give a day t with mean about 0 and sd about 1, and a maximum of 2.4 - 3.6. None reached the
  finalists'.
- **Newey-West t for the finalists:** 4.0 - 5.0.
- **Breadth of the gain:** finalist 1 gains on all four indices and on both calls and puts.
- **Recipe parity:** the holdout recipe, pointed at 2025, reproduces the 2025 fold exactly.

## Caveats
- **Adaptive search:** 501 of 677 rows have q <= 0.10, but the rows are strongly dependent.
- **The finalists' exit (a 15-minute hold) is close to their own labels.** A pass would first need that exit, or this sizing
  under the app's exit, adopted through its own study.
- **Ranking test, not an account:** the money is a sum over overlapping raw candidates.
- **The 2026 holdout is not virgin:** R199 scored it.
