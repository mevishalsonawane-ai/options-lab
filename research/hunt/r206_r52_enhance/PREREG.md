# R206: enhancing R52 "Open outside value" for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "start with R52, and do the best using tests/neuronetwork enhance the strategy with max profit and
winrate". This plan was written before any number was computed. Research only: nothing in the app changes. It follows the
standard tests (CLAUDE.md, research/validation/robust.py): every test is run, and each is recorded in the entry.

Signal source: the index (the previous session's TPO value area and the 09:20 open, from research/hunt/h37/sigs.py
`profile_levels` / `mp_signals`; the app's OovArm). Only the option is bought.

## The arm today (the baseline)
R52 as the app runs it:
- the OovArm signal at 09:20 on the five indices;
- the app's strike;
- the R57 Solo layer as its stop;
- R142's 09:25 no-progress exit (on for new trades since 1 Nov);
- 1 lot.

Its exact rules are taken from OovArm.kt and its research code. Any difference between the two goes in Amendment A, before
any number is computed.

## Data
- Every raw R52 signal, Aug 2021 - 13 Nov 2026, built the way R199 built R72's dataset: the three eras and R29's engine
  (the next minute's open, half-spread from volume, dated charges, the lot size of the date).
- Causal features at 09:20, each with a look-ahead scramble test:
  - the gap to the value area, in ATR;
  - the value area's width;
  - the prior day's range and trend;
  - the first 5 minutes' move and wick;
  - VIX and its overnight change;
  - ATM IV;
  - the straddle at 09:20;
  - days to expiry;
  - weekday;
  - how many indices signal the same way;
  - the overnight global cue, if the lake has it.
- Exit-free labels: ret 15 / 30 / 60 / to 15:15; MFE / MAE over 60 minutes and to the close.
- Reference nets under:
  - the app's exit;
  - R106's +Rs 500 / +Rs 1,000 / +Rs 1,500 targets;
  - X1 and X4;
  - fixed holds.

## Search (walk-forward only; 2026 is never read during the search)
- **Splits:** expanding folds with a 5-trading-day embargo. Test years are 2023, 2024 and 2025. Training starts at Aug
  2021.
- **Families (every variant is one registry row, failures included):**
  1. Exits:
     - fixed targets and stops in rupees per lot;
     - trails and step locks;
     - time stops;
     - the 09:25 no-progress exit on or off.
  2. Entry gates, rules only:
     - a minimum gap size;
     - a minimum or maximum VIX;
     - breadth agreement;
     - a first-5-minute confirmation.
  3. Learned scores, used to cut the weakest third to 1 lot from 2 (primary) or to skip it (secondary):
     - logistic;
     - boosted trees;
     - R197's ResMLP (3-5 seeds), small widths and strong L2;
     - rank ensembles.
     - Labels: the app exit's net > 0, ret to a fixed horizon > 0, barrier labels.
  4. Combinations of the best of 1-3.
- **Objective (Boss's "max profit and win rate"):**
  - the primary measure is net at 2x cost;
  - win rate is reported for every row and must not fall below the baseline's;
  - a variant that raises win rate by cutting profit is reported as such, never as an improvement.

## Finalists (at most 3, fixed rule)
1. BH q <= 0.10 across all registry rows (the one-sided day-level test of the variant minus the baseline, at 2x).
2. Beats the baseline in all three walk-forward years at 2x.
3. Its win rate is at least the baseline's in the pooled walk-forward.
4. Its max drawdown is no worse than the baseline's.
5. For a parameter grid, its neighbours also beat the baseline.
6. Ranked by pooled day t.

## Locked holdout
- 1 Jan - 13 Nov 2026, read once, for the finalists only, by a separate step after the search is frozen.
- Caveat stated now: R52's 2026 has been read by earlier studies (R52, R106, R142). The only fully unseen days are 1 - 13
  Nov 2026 and the forward shadow.
- **Holdout pass:** beats the baseline at 2x, day t >= 2.0, win rate >= the baseline's, and drawdown no worse.

## The eight tests, recorded in the entry
1. **Costs:** 1x and 2x.
2. **Walk-forward:** the folds above, plus the locked holdout.
3. **Monte Carlo:** day resampling, the drawdown spread and the chance of a loss.
4. **Permutation:** sign-flip on the difference from the baseline, and random-entry twins (same count, random index and
   side on the same days).
5. **Overfitting:** BH and neighbours.
6. **Look-ahead:** the scramble tests.
7. **Survivorship:** n/a (indices).
8. **Paper / forward:** a pass leads only to a logged-only shadow switch, off by default, if Boss chooses one.
