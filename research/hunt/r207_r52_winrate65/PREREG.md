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

## Amendment A (1 Dec 2026, written before any number was computed)

What the plan above leaves open, fixed now. Nothing here changes after a result. (Amendment B below replaces the period;
everything else here stands.)

### Before this amendment
- The only thing computed for R207 before this amendment is a count of the contracts the lake's tables hold for the R206
  rows before 2026 (ATM / 2-ITM paths found per index). No outcome, price or net was computed or seen. So no R207 row exists
  under the old 2021-2025 period, and nothing is marked superseded.

### Rows, prices and the baseline
- Rows: R206's dataset (~/.cache/iraalgo/r206/r52_dataset.parquet), baseline-eligible rows only (not on the index's own
  expiry day; filled in 09:20 - 09:22 at the 1-ITM strike), through r207data.load(), which keeps only the period in
  Amendment B (pytest guard).
- Engine: R206's (r206sim; R29 fills, dated charges, the dated lot), extended in r207sim by two knobs only: a rupee
  breakeven move (once the best high is worth +Rs Y a lot gross over the real fill, the lock rises to breakeven = the fill
  plus the round trip's charges, acting from the next minute) and partial exits (below). With those off, r207sim gives
  r206sim's prices exactly (test).
- Win = the trade's net at 2x > 0. 2x = R206's 2x (half-spread ticks doubled). 1 lot unless stated.
- Baseline: R52 as the app runs it = R206's baseline (r206sim.exit_spec(), 1-ITM, 1 lot), on the same blocks.
- Strikes: ATM = R206's strike_atm; 1-ITM = R206's strike (its saved path); 2-ITM = ATM - 2 steps for a call, + 2 steps for a
  put. The dataset holds 1-ITM paths only, so the ATM and 2-ITM paths are built from the same R29 era tables the R206 way
  (r206data.load_tables, op.path), for the rows of the period only, into ~/.cache/iraalgo/r207 (outside git). A row whose
  ATM / 2-ITM contract has no minute rows, or does not fill in 09:20 - 09:22, is not traded under that strike (counted).
  The rebuilt 1-ITM path must equal R206's saved path (checked).

### Family A, geometry (each cell one row; all without R206's lock ladder and without the no-progress exit unless stated)
- A1 target x stop x time stop x strike: rupee target T (net per lot, R106's resting limit) in {300, 500, 750, 1000, 1500,
  2000, 3000, none}; premium stop in {15, 20, 30, 40, 50, 60 %, none}; time stop in {5, 10, 15, 30, 60, 120 minutes}
  (square-off 15:10 always); strike in {ATM, 1-ITM, 2-ITM}. 8 x 7 x 6 x 3 = 1,008 rows. Grid axes: T, stop, time (strike
  is a separate grid).
- A2 breakeven move: T in {500, 1000, 1500, 2000, 3000} x stop {30, 50 %, none} x time {30, 60, 120} x breakeven arm
  {+Rs 250, 500, 1000 a lot} (only arm < T) x strike: grid axes T, stop, time, arm.
- A3 step lock (R206's rupee step lock: once the best is +arm, lock +arm - step, then up a step per further step): (arm,
  step) in {(500, 250), (1000, 500), (1500, 500)} x T {1000, 1500, 2000, 3000, none} (only arm < T) x stop {30, 50 %, none}
  x time {30, 60, 120} x strike.
- A4 partial exits on 2 lots: lot 1 sells at target T in {300, 500, 750, 1000, 1500}; lot 2 has no target and a % trail
  (arm, gap) in {(10 %, 10 %), (20 %, 15 %)}; both share the stop {30, 50 %, none}, time stop {30, 60, 120} and strike. One
  buy order of 2 lots (charges on 2 lots), two sales (charges on each). Win = the two lots' combined net > 0. Its drawdown
  and the finalist drawdown test compare with the baseline at 2 lots.
- A5 references: the baseline itself (as a row), and the baseline's exit at ATM and 2-ITM.

### Family B, rules (a row whose feature is missing is taken, R206's convention)
- On four geometries: the baseline exit, and the top 3 rows of A by the ranking key K (below).
- Single rules: f_gap_atr >= q33, >= q67, <= q33, <= q67; f_va_width >= q33, >= q67, <= q33, <= q67; f_vix <= q33, in
  [q33, q67], >= q67, <= 14, <= 16, >= 13, >= 15; f_breadth >= 2, >= 3; f_breadth_opp == 0; f_f5_ret >= 0; f_f5_body > 0;
  f_f5_beyond_atr >= q50; f_f5_wick < 0.35; weekday == k and != k (Mon - Fri); f_dte <= 1, <= 2, >= 3; f_monthly == 0; index
  == u and != u (five indices). qNN = the feature's quantile over the rows of T1's training span only (20 Nov 2024 - the
  embargo cut before 1 Apr 2025; features only, no outcome), so no threshold sees a test block.
- Pairs: per geometry, every pair of its 8 best single rules by K (AND).

### Family C, learned (for each of the four B geometries)
- Label: this geometry's 2x net > 0 on the row. Inputs: R206's NUMERIC features, the index one-hot and the side (R206's
  design; missing = the training median).
- Models: logistic (L2, C = 0.1), HGB (R206's settings), R197's ResMLP (width 16, L2 0.01, 3 seeds averaged, early stop on
  the last 20 % of the training days), and the rank ensemble of the three.
- Threshold, on the training rows only: out-of-fold scores of the training rows (4 time-ordered blocks of training days, each
  scored by the model fitted on the other three); the smallest x among the OOF scores' quantiles {0, 5, ..., 90 %} whose
  training rows with OOF score >= x win >= the target share and number at least max(30, 10 % of the training rows). Targets
  65 % and 70 % (two rows). None qualifies: the block takes no trade. The final model is then refitted on all the training
  rows; its test scores are compared with x. (OOF scores, because an in-sample tree or net would show a win rate it cannot
  keep.)
- AUC on the pooled test rows with r197nn.boot_auc's day-cluster CI.
- 4 models x 4 geometries x 2 targets = 32 rows.

### Family D, combinations
- Per B geometry: (its best single rule + its best C model) and (its best pair + its best C model), the C threshold re-chosen
  on the training rows that pass the rule. Best = by K. 8 rows at most.

### Ranking key K (used only to pick what B, C and D build on, and the frontier)
- Goal met; then the number of blocks meeting both parts; then pooled net at 2x.

### Tests and selection
- Day test: one-sided Student t on the variant's own day P&L at 2x over the pooled blocks (net > 0). BH over every row of
  A-D (the superseded rows, if any, excluded).
- Finalists: the PREREG's rule. Drawdown: pooled max drawdown <= the baseline's at the same lots. Neighbours: for a grid row,
  every existing cell one step away on each axis also meets the goal. At most 3, by pooled net, ties by drawdown.
- Monte Carlo: robust.mc_days on the pooled day P&L (Rs 2 lakh start, floor Rs 1.6 lakh), and the chance of a losing year
  = the share of 10,000 draws of one year's worth of trading days (the pooled days x 252 / the trading days the blocks span)
  whose sum is <= 0.
- Permutation: robust.sign_flip_p on the variant's day P&L; 200 random-entry twins with the variant's geometry: each trade
  replaced by a random index (with a table that day, not on its own expiry day) and a random side on the same day, entered
  at 09:20 at the geometry's strike and priced with its exit at 2x; robust.twin_p on pooled net (and on win rate, reported).
- With no finalist, the same checks run on the frontier's best row (labelled "for information").
- Frontier: the highest pooled net among rows with each block's win rate >= 55 / 60 / 65 / 70 %; and the highest minimum
  block win rate with net > 0 in every block.

## Amendment B (1 Dec 2026, Boss's change of period, written before any R207 result)

Boss (1 Dec 2026, through the coordinator): use only 20 Nov 2024 - 13 Nov 2026, the latest data, nothing before.
- No R207 result had been computed (see Amendment A): no row is superseded. A `superseded` column stays in the registry
  (all False).
- Data: R206 dataset rows dated 20 Nov 2024 - 13 Nov 2026. This includes 2026. 2026 is read only after R206's holdout step
  finished (results/HOLDOUT_READ and holdout.json present; checked by the loader). 2026 is NOT virgin: R206's holdout read it
  once (for three other R52 variants), and R52, R106 and R142 read Jan - Oct 2026 earlier.
- Walk-forward: expanding, from 20 Nov 2024, 5-trading-day embargo (training = rows before the 5th-last trading day before
  the block). Test blocks: T1 = 1 Apr - 31 Dec 2025 (trained on 20 Nov 2024 - Mar 2025); T2 = 1 Jan - 30 Jun 2026; T3 =
  1 Jul - 13 Nov 2026. Learned parts and thresholds are fitted only on rows before each block.
- Fixed (non-learned) geometry and rule variants are scored on all three blocks with the same numbers; choosing among them is
  in-sample over the window, which BH and the neighbour rule guard. The B quantile thresholds come from T1's training span.
- Goal: win rate >= 65 % and net > 0 at 2x in each of T1, T2 and T3; ranked by pooled net, then the smaller drawdown. The
  registry's per-year columns become per-block columns (T1, T2, T3).
- There is no further locked holdout. The PREREG's "Confirmation" (a second 2026 read) is dropped: the blocks are the test.
  The only evidence left after this is a forward shadow on new days. finalists.json still holds exact recipes (for a future
  shadow), each checked to reproduce its T3 block exactly.
- The Monte Carlo's "one year's worth of days" stays as in Amendment A.

## Amendment C (1 Dec 2026, after the first results and a code review; Boss: "fix and rerun")

The first run's results were read before this amendment. These fixes come from the code review, not from the numbers.
The rerun replaces the first registry, which is kept as `registry_v1.csv` and marked superseded.

1. **Targets fill only when traded through.** A target counts as filled only when a minute's high is at least the target
   plus one tick. The fill is at the target less the same exit slippage a market sale would pay (x FS, less tk x ticks).
2. **Win rates per lot.** For 2-lot rows, each lot's own win rate is reported. The 65% goal is judged on the **lower** of
   the two lots' win rates in each block. The combined-position rate is reported beside it, labelled.
3. **Ranking per lot.** Rows are ranked by net per lot. The q value comes from a paired one-sided day-level test of (row
   minus the R52 baseline at the same lots), with BH across all rows.
4. **Rules and geometries chosen on training data only.** For each block, B's rules and pairs, and the geometries carried
   into B / C / D, are picked on that block's training span (the same expanding folds). The block is then scored with
   them. Rows built the old way are dropped.
5. **Neighbours for every row.** A B / C / D row inherits the neighbour result of its base A-grid cell, and must pass it.
6. **Learned thresholds must filter.** The threshold search starts at the 10% quantile of the out-of-fold scores. A
   learned row that keeps more than 95% of its block's rows is labelled "no filtering" and cannot be a finalist as
   "learned".
7. **2-lot orders.** Entry slippage for 2 lots uses the order's own quantity (2 x qty) in the volume bucket.

Everything else in the plan stands: the window, the blocks, 2x as primary, the finalist rule (with 2 - 6 applied), and the
eight tests.
