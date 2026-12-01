# R207: can R52 "Open outside value" win more than 65% of its trades and still make money? (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "i want to deep research and try to make more than 65% winrate". This plan was written before any
number was computed. Research only: nothing in the app changes. It follows the eight standard tests (CLAUDE.md,
research/validation/robust.py).

Signal source: the index (R52's value area and 09:20 open). Only the option is bought.

## The goal, stated so it cannot be gamed
- A variant counts only if, in **each** walk-forward test year (2023, 2024, 2025) at 2x cost:
  1. its win rate (net > 0 after charges) is >= 65%;
  2. its net is > 0.
- Among those, the best is the one with the highest pooled net at 2x. Ties are broken by the smaller drawdown.
- Why both: win rate rises easily with a small target and a wide stop, and the losses then grow. A 65% rule that loses
  money is reported as a failure.
- Every variant also reports its payoff ratio (average win / average loss) and its breakeven win rate.

## Data
- R206's R52 dataset (~/.cache/iraalgo/r206/r52_dataset.parquet; its features, labels and minute paths).
- The search reads rows up to 31 Dec 2025 only, through a loader with a pytest guard.
- Walk-forward: test years 2023 / 2024 / 2025, each trained only on earlier rows, with a 5-trading-day embargo.

## Families (every variant is one registry row, failures included)
- **A. Trade geometry:**
  - rupee targets per lot (Rs 300 - 3,000) against stops (-15% to -60%, or none until a time stop);
  - time stops of 5 - 120 minutes;
  - breakeven moves;
  - step locks;
  - partial exits (half at the target, the rest on a trail);
  - ATM vs 1-ITM vs 2-ITM (deeper ITM moves more with the index).
- **B. Selective entry (rules):** gap size, value-area width, VIX band, breadth agreement, first-5-minute confirmation,
  weekday, days to expiry, and index. Each is a single rule, then the best pairs.
- **C. Selective entry (learned):**
  - a classifier for "this trade's chosen geometry wins" (logistic, boosted trees, ResMLP 3-5 seeds, rank ensemble);
  - take only trades whose score clears a threshold chosen on the training fold to give >= 65% wins there. The threshold
    is never chosen on the test year.
- **D. Combinations** of the best of A-C. The number of combinations is counted, and they count in BH.

## Selection
- BH across every row of A-D (one-sided day-level test of net > 0 at 2x).
- A finalist needs:
  - the goal above in all three years;
  - q <= 0.10;
  - drawdown no worse than the R52 baseline's (the app's exit) over the same years;
  - for grids, neighbours that also meet the goal.
- At most 3 finalists, ranked by pooled net.

## Confirmation
- **2026 has already been read once, by R206's holdout.** A read here is a second read, and it is labelled so. It is
  reported, but it cannot by itself prove the result.
- The only clean evidence left is 1 - 13 Nov 2026 (a few trades) and a forward shadow on new days.
- The 2026 pass bar: win rate >= 65%, net > 0 at 2x, and day t >= 2.0.

## The eight tests, recorded in the entry
- **costs:** 1x / 2x;
- **walk_forward:** the folds, plus the second 2026 read;
- **monte_carlo:** day resampling, including the chance of a losing year;
- **permutation:** sign-flip, plus random-entry twins with the finalist's geometry;
- **overfitting:** BH and neighbours, with the combination count;
- **lookahead:** scramble tests on every new feature;
- **survivorship:** n/a;
- **paper_forward:** a pass leads only to a logged-only shadow switch, off by default, if Boss chooses.
