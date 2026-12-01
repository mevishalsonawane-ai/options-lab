# R209: enhancing R51 Donchian 20 for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "use multiple agents to look into R51, and do the best using tests/neuronetwork enhance the
strategy with max profit and winrate". This plan was written before any number was computed. Research only: nothing in the
app changes. The eight standard tests apply (CLAUDE.md, research/validation/robust.py), and R207 Amendment C's corrections
are applied throughout:
- targets fill only when traded through, less exit slippage;
- per-lot win rates;
- paired tests against the baseline;
- rules and shapes chosen per block on training rows only;
- neighbours for every row;
- learned filters must actually filter.

Signal source: the index (each index's own 5-minute Donchian-20 break). Only the option is bought.

## Window and blocks (Boss's earlier instruction for R52: "test only from Nov 2024 till latest")
- 20 Nov 2024 - 13 Nov 2026.
- **Blocks:** T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026.
- Each block is scored only by choices and models fixed on data before it, with a 5-trading-day embargo.
- **Caveat stated now:** this window has been read for R51 by R186, R195, R200, R202 and R203. No locked data is left, so
  a pass leads at most to a logged-only shadow switch.

## Baseline
R51 as the app runs it:
- R186's engine, as in R202's trades;
- the R151 picker;
- the app's taking walk;
- 1-ITM;
- the app's exit (-15% / +30% / 30 minutes with V4 / V5's breakeven at +10% and the Rs 500 step lock);
- 1 lot.

## The goal (Boss's "max profit and win rate")
- A variant counts only if, in **every** block at 2x:
  - its win rate is **at least the baseline's in that block** and at least 60%;
  - its net is **above the baseline's** in that block.
- It is ranked by pooled net per lot.
- Every row also reports its payoff ratio and breakeven win rate.

## Families (separate agents, one registry each, one BH at the end across all of them)
- **E, exits** on the app's own R51 trades (the same entries): stops, targets, rupee and % trails, step locks, breakeven
  moves, time stops (15 - 90 minutes), and ATM / 1-ITM / 2-ITM.
- **G, entry gates (rules):** break strength, channel width / ATR, opposing wick, breadth (how many indices broke the same
  way), the day's break count so far, time of day, VIX band, days to expiry, and index. Singles, then pairs chosen on
  training rows.
- **L, learned scores:**
  - models: logistic, boosted trees, and R197's ResMLP (3 - 5 seeds) on R200's R51 features plus R200's new causal ones;
  - labels: the app exit's net > 0, ret 15 / 30 > 0, barriers;
  - uses: skip the weakest share (threshold from training rows only), or 2 lots / 1 lot sizing.
- **C, combinations** of the best of E, G and L. Each block's choices are made on its training rows.

## Selection
- **BH** across every row of every family (the one-sided paired day test, variant minus baseline at the same lots, 2x).
- **A finalist needs:**
  - the goal;
  - q <= 0.10;
  - drawdown no worse than the baseline's;
  - neighbours meeting the goal.
- At most 3, ranked by pooled net per lot.

## The eight tests, recorded in the entry
- **costs:** 1x and 2x.
- **walk_forward:** the blocks, with the in-sample caveat.
- **monte_carlo:** a losing year, and a Rs 50,000 floor test (Boss's capital).
- **permutation:** sign-flip against the baseline, and 200 random-entry twins.
- **overfitting:** BH and neighbours.
- **lookahead:** scramble tests.
- **survivorship:** n/a.
- **paper_forward:** shadow only.

## Amendment L (1 Dec 2026, family L: learned scores and the neural network; written before any variant's number)

Seen before this amendment, while checking the join only: the join count and the baseline's pooled 1x win rate (62.4% of
3,014 trades). No score, threshold or block result had been computed.

1. **Baseline at 1x and 2x.** The app's R51 trades are `~/.cache/iraalgo/r202/trades.json` key "R51" (R202, R186's engine,
   R151 picker, 1-ITM, V4 / V5 with the Rs 500 step lock, 1 lot). The 2x net of each trade is R186's engine at 2x: the
   same trade (entry row, side, strike) repriced by R198's `Engine.price` (APP exit, V5 lock L500, R186's engine) with
   the engine's SLIP2, exactly as R198's `walked` makes `net2`. Script `L/r209lbase.py`, own process, output cached in
   `~/.cache/iraalgo/r209/L/base2x.parquet`; 1x parity against trades.json is reported. A trade the engine cannot reprice
   keeps its 1x net minus the 1x-to-2x gap of the median joined trade of its index (counted and reported).
2. **Join.** App trades to R200's dataset (plus R200's `newfeat.parquet`) on (und, day, er, side), er = minutes after
   09:15 of the entry row. The join rate is reported. A trade that does not join has no score: it is taken as before
   (skip use) and sized at the normal size (sizing use), the way the app's picker takes a break it cannot score.
3. **Features.** R200's "new" design: R199's 31 numeric features, five index flags, side, and R200's ten causal features
   (`r51search.design(df, "new")`). Nothing else.
4. **Labels (5).** `app`: the app exit's 2x net > 0 (app trades: the trade's own 2x net; raw rows: R200's `ref_app_2x_itm1`,
   known from 20 Nov 2024 only; rows without it are not used for this label). `r15` / `r30`: `ret15_itm1` / `ret30_itm1`
   > 0 (the app's 1-ITM strike; ATM `ret15` / `ret30` where the 1-ITM is missing). `bx1`: a barrier label, R29's X1
   (-30%, Rs 1,000 lock, 60 minutes) on the 1-ITM, 2x net > 0 (`ref_x1_2x_itm1`, ATM fallback). `tb`: R200's own-exit
   label, R51's own exit (-15% / +30% / 30 min) on R29's engine, `ref_own_2x` > 0.
5. **Training sets (2).** `raw` (option A): every R200 raw break from Aug 2021 with the label known, day before the
   block's cut-off. `app` (option B): only the app's own joined trades before the cut-off (from 20 Nov 2024).
6. **Models (4).** `lr`: standardised logistic regression, C = 0.05 (L2). `hgb`: HistGradientBoosting, 150 trees, learning
   rate 0.05, 15 leaves, min 80 rows a leaf (min 20 for `app` training), L2 1.0, no early stopping. `nn`: R197's ResMLP
   (`r197nn.ResMLP`, d -> 48 -> 48 + skip -> 1), 3 seeds, L2 1e-2, Adam 1e-3, batch 256, at most 60 epochs, early stop
   (patience 10) on the AUC of the last 15% of the training days (by date, after a 5-day gap), seeds averaged. `ens`:
   the mean of the three models' ranks, each rank being the share of that model's own training-row scores below the
   score (so a row's ensemble score never depends on other test rows). n_jobs = 1 everywhere.
7. **Blocks and folds.** T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026. Cut-off = the
   5th trading day before the block's first day (trading days = the dataset's distinct days); training rows are dated
   before the cut-off. Each block's model and threshold are fixed before it.
8. **Out-of-fold scores for the threshold.** The threshold and the sizing cut are read only from training rows: the app
   trades in the training span are split into 3 consecutive day groups; each group is scored by the same recipe trained
   on the training rows outside that group (+/- 5 trading days). These out-of-fold scores of the training app trades
   (with their 2x nets) choose the cut.
9. **Uses (2).** `skip`: scan the out-of-fold quantile q = 0.10, 0.15, ..., 0.60; take the first q whose kept training
   trades win >= max(the training baseline's win rate, 60%) at 2x; if none does, the q with the highest training win
   rate (ties to the smaller q), flagged `train_target_missed`. The cut is that quantile of the out-of-fold scores; a
   block trade scoring below it is skipped (dropped from the app's list; nothing else changes, as the app's picker keeps
   a skipped break's place). A block row keeping more than 95% of the block's trades is flagged `no_filtering`.
   `size`: 2 lots, 1 lot below the out-of-fold 1/3 quantile; compared with the baseline at the same average lots in the
   block. Lots scale the 1-lot 2x net linearly on both sides of the comparison (flat brokerage not halved, the larger
   order's slippage bucket not modelled: the same approximation on both sides, stated as a limit). Per-lot win rate = the
   lower of the two lots' win rates (each lot exits with the trade); the goal is judged on it.
10. **Variants.** 5 labels x 2 training sets x 4 models x 2 uses = 80 rows in `L/registry.csv`, each with per-block
    trades, per-lot win rate and net at 2x and 1x, the baseline beside it, pooled net per lot, PF, max drawdown, payoff
    ratio and breakeven win rate, the paired one-sided day sign-flip p (row minus the baseline at the same lots, 2x, over
    the blocks' days; `robust.sign_flip_p`), and `goal` (every block: win >= max(baseline's, 60%) and net > baseline's).
    BH is done once across every family at the end (PREREG); a family-only q is reported beside it for reference.
11. **Neighbours.** A skip row's neighbours are the same score with each block's chosen q moved by -0.05 and +0.05; a
    size row's are the cut at the 1/4 and 5/12 quantiles. Both must meet the goal.
12. **AUC.** For each recipe, AUC on the block trades of its own label and of the app's 2x outcome, pooled over the three
    blocks (each block scored by its own model), with a 95% day-cluster bootstrap CI (2,000 draws, `r197nn.boot_auc`).
13. **Guards (tests in `L/test_r209l.py`).** Fold leak: no training row on or after the cut-off. Permuting a block's
    labels leaves its predictions unchanged. The threshold is a function of training rows only. The join.

## Amendment E (1 Dec 2026, family E: exits on the app's own R51 trades; written before any variant's number)

What the plan leaves open for family E, fixed now. Nothing here changes after a result.

### Before this amendment
- Seen so far: the row count of R202's R51 trades (3,014) and their 1x net summed over the whole window (printed once while
  checking the file's fields). No variant, no block figure and no 2x figure was computed. Nothing else.

### Rows, paths and the baseline
- Rows: R202's R51 trades (~/.cache/iraalgo/r202/trades.json "R51", 20 Nov 2024 - 13 Nov 2026), rebuilt by re-running
  R202's R51 walk (the same code and environment: R186's engine, R151 picker, the app's walk, 1-ITM, V5 L500 lock) and
  checked trade by trade against the file (count, und, day, side, strike, fill row, net within Rs 1). The entries are fixed:
  every variant prices the same entries; a longer hold is not re-walked (the app holds one R51 trade at a time per index,
  so a variant that holds past the next entry of the same index on the same day is counted in an `overlaps` column, not
  dropped).
- Baseline 1x = those trades' nets. Baseline 2x = the same trades (the same candidates, not re-walked) priced by R186's
  engine with its half-spread ticks doubled (R51 engine SLIP = (1.0005, 0.9995, 0.999, 2.0)): R206 / R207's 2x, with the
  breakeven and L500 levels built from the 2x fill and their stop-slippage padding at 2 ticks, as R186's code does at that
  SLIP. (R51's SLIP2 also doubles the bps; it is not used, so 2x means the same thing for the baseline and the variants.)
- Paths: each trade's day store (R186's r51data stores, the same contracts the baseline was priced on: offsets -10..+10
  joined per strike from lake_joined opt_<IDX>_WEEK_<YEAR>.parquet, cleaned as R51_CLEAN=1). 1-ITM = the trade's own
  strike; ATM = 1-ITM + 1 step for a call, - 1 step for a put; 2-ITM = 1-ITM - 1 step for a call, + 1 step for a put. A
  contract missing from the store, or with no traded open in the fill row .. +2, is not traded under that strike (counted
  as `nofill`; its net is 0 in the paired day test, and it is not a trade in the win rate).
- Engine for every variant: R207's simulate (r207sim.simulate, Amendment C on: targets fill only when traded through by a
  tick, less a market sale's slippage; 1 lot so no 2-lot settings), called per row with the trade's own fill row as the
  entry row (fill in that row .. +2) and the trade's own square-off row (15:15, 15:05 on expiry day, as R51's exits). No
  % ladder, no no-progress exit unless stated. The rupee step lock and breakeven move are R207's (gross over the raw /
  real fill), not R186's net levels; the target is R106's net-per-lot target premium.
- Parity row APPX: R207's engine with R51's app exit as close as it can express it: stop 15%, R51's ladder (L25 steps:
  +25% keep +5%, +30% breakeven, +60% keep 30%, +100% keep 60%) plus breakeven at +10% (as a ladder step), R207's rupee
  step lock (arm Rs 1,000, step Rs 500), time stop 30 minutes, 1-ITM. Reported against R202's nets (1x) and R186's 2x:
  per-trade mean absolute gap, total gap, share of trades within Rs 50. The goal and the paired test always compare with
  the R186 baseline nets, never with APPX.

### Family E grid (one registry row each, failures included)
- E1 stop x target x time x strike: stop {10, 15, 20, 30 %, none} x target {Rs 500, 1000, 1500, 2000, 3000 net a lot,
  none} x time {15, 30, 45, 60, 90 min} x strike {ATM, 1-ITM, 2-ITM}: 450 rows. Axes: stop, target, time.
- E2 % trail: arm {10, 20, 30 %} x gap {10, 20 %} x stop {15, 30 %, none} x time {30, 60, 90} x target {none, Rs 2000} x
  strike: 324 rows. Axes: arm, gap, stop, time, target.
- E3 rupee step lock (R207's: once the best is +arm gross, lock +arm - step, then up a step each step): arm {500, 1000,
  1500}, step 500 x target {none, Rs 1500, 3000} (arm < target only) x stop {15, 20, 30 %, none} x time {30, 45, 60, 90}
  x strike: 384 rows. Axes: arm, target, stop, time.
- E4 breakeven move: kind {+10 % (ladder step), +Rs 250, 500, 1000 gross over the real fill} x target {Rs 1000, 1500,
  2000, 3000, none} (a rupee arm < target only) x stop {15, 30 %, none} x time {30, 60, 90} x strike: 513
  rows. Axes: kind, target, stop, time.
- E5 the app's shape varied: APPX's exit with stop {10, 15, 20, 30 %, none} x time {15, 30, 45, 60, 90} x strike: 75 rows
  (APPX is one of them). Axes: stop, time.
- Total about 1,700 rows. The square-off at the trade's own row always applies.
- E-WF (one row, the walk-forward pick): for each block, the variant of E1-E5 with the highest training-span net at 2x
  among those whose training-span win rate is >= max(the baseline's there, 60 %) and whose training net is above the
  baseline's (none: the one with the highest training net); the block is scored with it. Training span = rows from 20 Nov
  2024 dated before the 5th-last trading day before the block (R207's folds).

### Scoring
- Blocks: T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026; rows 20 Nov 2024 - 31 Mar 2025 are
  priced but not scored (they are training rows for E-WF only).
- Win = the trade's net at 2x > 0 (1 lot, so per lot). Per block: trades (filled), win, net at 1x and 2x.
- Goal (PREREG): in every block at 2x, win >= max(the baseline's win in that block, 60 %) and net > the baseline's net.
- Pooled over T1-T3 at 2x: net (= net per lot, 1 lot), net per trade, PF, max drawdown on day P&L, payoff (average win /
  average loss), breakeven win = 1 / (1 + payoff).
- Paired test: day P&L of (variant - baseline) at 2x over T1-T3 (robust.day_pnl; days with a baseline trade; a nofill is
  0), one-sided Student t on robust.day_t (p = 1 - t_cdf(t, n - 1)). A within-E BH q is reported for information; the
  PREREG's BH across all families is done at the end.
- neighbours_ok (robust.neighbours_ok) on each family's grid per strike, value = goal met (1 / 0).
- results.json: the top 20 rows meeting the goal by pooled 2x net; the frontier = the highest pooled 2x net among rows whose
  every block's 2x win >= 60 / 65 / 70 / 75 % (no net condition; each block's net shown). recipes.json: each row's exact
  shape (the knobs passed to r207sim.simulate).
- Look-ahead: a pytest scramble test that a trade's exit is unchanged when every minute after its exit row is replaced by
  noise, and that no exit row is before the fill row.

## Amendment G (1 Dec 2026, family G: entry gates as rules; written before any block or variant number)

What the plan leaves open for family G, fixed now. Nothing here changes after a result.

### Before this amendment
- Seen so far: the app's R51 trade count (3,014), the join rate (2,987 of 3,014 joined, 99.1%), and the baseline's net
  summed over the whole window at 1x (Rs 2,26,092), at R186's SLIP2 (Rs 1,11,318) and at ticks-only 2x (Rs 2,00,271), each
  printed once while checking the rebuild. Feature ranges (no outcome) were read to set the fixed grids. No block figure,
  no gate and no feature-by-outcome number was computed.

### Rows and the baseline
- Rows: R202's R51 trades, rebuilt by `G/r209gdata.py walk` (R202's code line for line: R186's engine, the app's walk, the
  R151 picker after the walk, 1-ITM, V5 L500 lock, 1 lot) and checked against `r202/trades.json` trade by trade (count,
  und, day, net within Rs 1e-6). The walk also keeps each trade's signal row (er_sig) and R151 picker score.
- **2x (primary) = R186's engine at the R51 engine's SLIP2** (twice the bps and twice the half-spread ticks; charges
  unchanged; the breakeven / L500 levels built at that SLIP, as R186's code does): the same walked trades (no re-walk),
  each candidate repriced with `E.SLIP = SLIP2` (R198's `walked` / R204's "no re-walk"; the same 2x as Amendment L).
  **Secondary 2x** = ticks doubled, bps unchanged (`net2t`, R206 / Amendment E's 2x), reported beside it in every row
  (`goal_tk`) so the combination step can line up with family E. The goal and the paired test use the primary.
- Join: each trade to R200's `r51_dataset.parquet` and `r51/newfeat.parquet` on (und, day, er_sig = R200's er, side).
  A trade whose gate feature is missing (not joined, or NaN) is TAKEN (a gate only skips what it can read, as the app's
  picker takes a break it cannot score). A gate removes a trade from the list; nothing else changes (no re-walk: a
  skipped break keeps its place, as the picker's skips do).

### Blocks, folds and the goal
- T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026. Training rows for a block: trades from
  20 Nov 2024 dated before the 5th-last trading day (distinct trade days) before the block's first day (expanding).
- Win = the trade's 2x net > 0 (1 lot: per lot). Goal (PREREG): every block, win >= max(baseline's win there, 60%) and
  net > baseline's net there, at 2x.
- Pooled over T1-T3 at 2x: trades, win, net (= net per lot), PF, max drawdown of day P&L, payoff (average win / average
  loss), breakeven win = 1 / (1 + payoff); also 1x net and ticks-only 2x net and goal.
- Paired test: day P&L (variant - baseline) at 2x over every T1-T3 day with a baseline trade, `robust.sign_flip_p`
  (10,000 flips, one-sided, variant better). Family-only BH q for reference; the PREREG's BH across families is at the end.

### Singles (fixed rule identities; quantile thresholds re-read per block from that block's training rows only)
- Quantile gates: on each numeric feature, keep `>= q` or keep `<= q` for q in {q20, q33, q50, q67, q80} of the
  block's training trades (NaN excluded). Features: R200's f_brk_atr, f_wick, f_body, f_breadth5, f_breadth15, f_ret5,
  f_ret15, f_ret60, f_day_range, f_gap, f_prev_range, f_dist_high, f_dist_low, f_vix, f_vix_chg, f_atm_iv,
  f_iv_chg_0920, f_str_0920, f_fk_park, f_fk_semi, f_oi_own_chg15, f_oi_own_chg30, f_oi_opp_chg15, f_oi_opp_chg30,
  f_pcr3, f_opt_vol5, f_minute, f_dte, ch_width; R200's new causal n_same_today, n_opp_today, since_same, ch_atr,
  twap_dist, open_dist, lead_others, rel_ret15, nifty_ret15; and the R151 picker score (`pick`, the app's own model
  numbers, read at the signal minute). 39 features x 2 x 5 = 390 rows. Neighbour axis: the quantile (same direction).
- Fixed gates (thresholds fixed now; neighbour axis = the threshold list, same family and direction):
  - VIX: keep < {12, 13, 14, 15, 16, 18, 20}; keep >= {11, 12, 13, 14, 15, 16}. 13 rows.
  - index: keep only one index (5); drop one index (5). 10 rows (no neighbours: each must meet the goal alone).
  - side: calls only, puts only. 2 rows (no neighbours).
  - time of day (signal row, minutes after 09:15): keep er_sig <= {5, 15, 30, 60, 120, 240}; keep er_sig >= {10, 30, 60,
    120, 180}. 11 rows.
  - DTE (f_dte, R199's): keep <= {1, 2, 3, 5, 7}; keep >= {2, 3, 5, 7}. 9 rows. Monthly expiry only / weekly only: 2 rows
    (no neighbours).
  - breadth (f_breadth5 and f_breadth15 each): keep >= {2, 3, 4, 5}; keep <= {1, 2, 3}. 14 rows.
  - opposing wick (f_wick): keep < {0.2, 0.35, 0.5, 0.65}. 4 rows.
  - break strength (f_brk_atr): keep >= {0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.2}. 7 rows.
  - the day's break count so far (n_same_today): keep <= {0, 1, 2, 3}; first_same = 1 is the same as <= 0. 4 rows.
- A single row is scored on T1-T3 with each block's own thresholds (fixed ones do not move).

### Pairs (per-block choice, R207 Amendment C)
- For each block, on that block's training rows only: rank every single by training 2x net, among singles keeping at
  least 30% of the training trades; the "best 8" are the top 8 of those meeting the training goal (win >= max(the
  training baseline's, 60%) and net > the training baseline's), filled from the rest by training net if fewer than 8.
  Not two from the same feature (the higher-ranked kept). Their 28 pairs (both gates must pass) are ranked by training 2x
  net (keeping >= 30% of training trades; a pair under that ranks last). The choices per block go in `recipes.json`.
- Registry rows (walk-forward, the block scored by what its training chose): `S-WF-k` (k = 1..8, the k-th single) and
  `P-WF-k` (k = 1..28, the k-th pair). Neighbours of rank k: ranks k - 1 and k + 1.
- Also `P-FIX`: every pair of the fixed-identity singles that are in the best 8 of ALL THREE blocks' training choices
  (if any), scored as a fixed pair (thresholds re-read per block); no neighbours beyond its two singles' own.

### Outputs
- `G/registry.csv` (every row, failures included), `G/results.json` (top 20 meeting the goal by pooled 2x net, with
  neighbours, p and family q), `G/recipes.json` (each block's thresholds for every row, and the per-block best 8 and pairs).
- Tests (`G/test_r209g.py`): the join; the train-only threshold choice unchanged when a block's labels (2x nets) are
  scrambled; the per-block best-8 choice unchanged when the block's and later rows' nets are scrambled; and the
  look-ahead scramble (`robust.scramble_guard`) of R200's new features used here (n_same_today, since_same, ch_atr,
  twap_dist) on a synthetic bar series.

## Amendment C (1 Dec 2026, family C and the joint selection; written before any C number and before E was repriced)

What the plan leaves open for family C and the joint selection, fixed now. Nothing here changes after a result.

### Before this amendment
- Seen: the E, G and L registries and results as their agents wrote them (E: 2 goal rows at ticks-only 2x, both R207's
  rupee lock 1000/500, 30 minutes, 1-ITM, no stop / -30%; G: 40 goal rows, best family q 0.18, leads breadth15 >= 4,
  NIFTY 15-minute return, breadth5 >= 3; L: 0 goal rows, best near-miss "skip LR ret30, raw").
- To find why the families' baselines disagree, the baseline's own per-trade 2x nets of G (`net2`, `net2t`) and of L
  (`base2x.parquet`) were compared trade by trade. Nothing else: no C row, no E row at SLIP2, no combination.

### 1. One 2x for every family (the reconciliation)
- **Primary 2x = R186's engine at the R51 engine's SLIP2** (1.001 / 0.999 / 0.998, two half-spread ticks; charges
  unchanged; the V4 breakeven and V5 L500 levels built at that SLIP, as R186's code does when `E.SLIP = SLIP2`): G's
  `net2`. **Secondary 2x = ticks doubled, bps unchanged** (G's `net2t`, equal to E's own baseline 2x). Every row reports
  both (`*_slip2` and `*_tk` columns, `goal` and `goal_tk`); the goal, the paired test, BH and the finalists use the primary.
- **Why L's baseline differs from G's although both say SLIP2.** Same 3,014 trades in the same order, same win definition
  (2x net > 0), same 1x nets. The difference is in the levels: L's `r209lbase.py` reprices with R198's `Engine.price(...,
  slip=SLIP2)`, which passes SLIP2 only to the fill simulation; the breakeven level (`r106engine.stop_price(..., E.SLIP[2],
  E.SLIP[3])`) and the L500 lock levels (`r186engine.lock_levels`, same call) read the engine's module `E.SLIP`, which stays
  SLIP1. So in L's 2x the breakeven stop rests at a level padded for one tick and 0.999, and its 2x stop sale nets about
  -Rs 15 instead of about +Rs 1: 92 of the 3,014 trades (all breakeven / lock exits at 1x) turn from small wins into small
  losses (47 of T1's 1,231: G 61.7%, L 57.9%), and the lower lock levels change a few step-lock and time exits (T1 net: G
  Rs 57,166, L Rs 47,615; whole window G Rs 1,11,318, L Rs 1,18,867). G's construction is the one R186's code makes at
  SLIP2, so it is the primary.
- **L re-scored at the primary.** L's 80 rows are rebuilt with L's own code (`r209lstudy.variant` / `evaluate`, imported,
  not edited) on L's trade table with `net2` replaced by G's `net2` (same trade index). Every training-row choice is made
  again on those nets (each block's skip q, the sizing cut is unchanged by construction). The three `app|app` fits (label =
  the trade's own 2x net > 0) are refitted on the primary labels with L's `block_fit`; every other fit's label does not read
  the baseline net and is reused from L's `fits.pkl`. L's original numbers stay beside each row (`L_r198_*`). Parity: the
  same code with L's own `net2` and L's own fits must reproduce L's registry (every row's block wins / nets, goal, p).
- **E repriced at the primary through E's own code.** `r209esim.Pricer.price(shape, tk=2)` with `r206sim`'s fill
  multipliers set to SLIP2's (FB 1.001, FS 0.999, FST 0.998) before anything is compiled, in its own process with an
  empty numba cache directory (the numba functions read those module constants when they compile; `r207sim` imports them
  from `r206sim`). No E file is edited. Every E shape (1,746) is priced at 1x, ticks-only 2x (unpatched, E's own numbers)
  and SLIP2. Parity: the unpatched run reproduces E's registry row for row (1x and ticks-only 2x nets, block wins, goal).
  E-WF is re-picked per block at SLIP2 with E's own `train_pick` (baseline = the primary). E's goal rows and top rows are
  reported at both 2x columns.

### 2. One scorer for every row (E, G, L, C)
- A row = per trade: lots (0 skip / 1 / 2) and the per-lot nets of the exit it uses at 1x, ticks-only 2x and SLIP2 (a no
  fill is not a trade). Per block: trades, per-lot win (a sizing row: the lower of the two lots' win rates, as L), net;
  the baseline at the same average lots in that block (1 for every 1-lot row). Goal: every block at the primary 2x, win
  >= max(the baseline's win there, 60%) and net > the baseline's net at the same lots; `goal_tk` the same at ticks-only.
- Pooled over T1 - T3 at the primary: trades, lots, net, net per lot, PF, max drawdown of day P&L, payoff, breakeven win.
  DD check: the row's max drawdown <= the baseline's at the same lots (Rs 73,099 class for a 1-lot row; measured).
- **The paired test for every row** (PREREG: "the one-sided paired day test"): `robust.sign_flip_p` (10,000 flips, seed 2,
  one-sided, row better) on the day P&L of (row - baseline at the same lots) over every T1 - T3 day with a baseline
  trade; a no fill is 0. This is G's and L's test; E's Student-t p is kept beside it (`p_t_E`) for reference.

### 3. Family C rows (every one in `C/registry.csv` and in the joint BH)
- Training rows and folds: E / G's folds (from 20 Nov 2024, before the 5th-last trading day before the block; L's own
  fits keep L's cut-off). Components:
  - **E (exit):** the 1,746 E shapes at the primary, ranked on the block's training rows by (training goal met, training
    net) - E's `train_pick` key; rank 1 = E-WF's pick.
  - **G (gate):** G's own per-block best 8 singles (G's `choose`); rank 1 = its first.
  - **L (skip):** the 40 L skip recipes; each one's training q from its out-of-fold training scores (L's
    `choose_skip_q`), its kept training trades (OOF score >= cut, plus unscored) ranked by (training goal met, training
    net).
- **Walk-forward rows `C-WF-<combo>-<mode>`**, combo in {EG, EL, GL, EGL}, mode:
  - `ind`: each component chosen as above on its own (G and L against the baseline exit), then combined;
  - `seq`: exit first; then the gate ranked on training rows priced with the chosen exit (G's `train_rank` / `best8` on
    those nets, no-fill rows dropped); then the skip chosen on training rows priced with that exit and passing that gate.
  8 rows. **Neighbours:** each component's rank-1 choice replaced by its rank 2 in every block (later components re-chosen
  in `seq`), one registry row each (`C-WF-...-nbE` / `-nbG` / `-nbL`): 18 rows. A WF row's neighbours pass when all of its
  neighbour rows meet the goal.
- **Fixed rows (fixed identity, flagged `in_sample_pick`: chosen after reading E / G / L across the whole window):**
  - `C-FX1` lock = `E3|lock 1000/500 tgt none stop none time 30|1ITM` + `F:b15_ge:4`;
  - `C-FX2` lock + `Q:nifty_ret15:ge:q50` (threshold per block from training rows, G's `threshold`);
  - `C-FX3` lock + `L_skip_lr_r30_raw` (its per-block cut as rebuilt at the primary);
  - `C-FX4` `F:b15_ge:4` + `L_skip_lr_r30_raw` (the app's exit);
  - `C-FX5` lock + `F:b15_ge:4` + `L_skip_lr_r30_raw`.
  **Neighbours** (one registry row each, `C-FXk-nb...`): the lock moved one step on each E3 axis (arm 500 / 1500, target
  Rs 1,500, stop -30%, time 45; 4 rows), each gate one step on its own axis (b15 >= 3 / 5; nifty_ret15 q33 / q67; 2 rows),
  the skip's q -0.05 / +0.05 in every block (2 rows). FX1 / FX2 / FX3: 6 each, FX4: 4, FX5: 8; 30 rows. A fixed row's
  neighbours pass when all its neighbour rows meet the goal.
- C = 26 + 35 = 61 rows. Lots: 1 (no C row sizes).

### 4. The joint selection
- BH (`robust.bh`) once across every row: E 1,747 (1,746 shapes + E-WF, at SLIP2), G 502, L 80 (at SLIP2), C 61; the
  baselines are not rows.
- Finalist: the goal in every block at the primary 2x; joint q <= 0.10; max drawdown <= the baseline's at the same lots;
  neighbours meeting the goal at the primary, by each family's own rule (E: `robust.neighbours_ok` on its grid at the same
  strike, E-WF has none and cannot be a finalist; G: its axis rule, rows without an axis judged alone, P-FIX by its singles'
  steps; L: q -/+0.05, sizing cut at 1/4 and 5/12; C: as in 3). At most 3, ranked by pooled net per lot. None is a result.
- **Leads (only if there is no finalist), "for information":** rows meeting the goal at the primary in every block; at
  most one per family (E, G, L, C); ranked by the number of the other three finalist checks they pass, then joint q, then
  net per lot; the best 3.

### 5. The eight tests for each finalist (or lead), and for the baseline for reference
- costs: `robust.stats` at 1x, ticks-only 2x and SLIP2.
- walk_forward: the per-block rows (with the in-sample caveat; fixed rows are in-sample picks).
- monte_carlo: `robust.mc_days` (10,000 resamples of T1 - T3 day P&L at 1 lot) with start Rs 50,000 and floor Rs 25,000;
  the losing-year chance as R207 (`p_losing_year`: 10,000 draws of n_year days, n_year = traded days x 252 / trading days
  in T1 - T3, seed 7).
- permutation: the paired sign-flip p against the baseline, and 200 random-entry twins: each taken trade's own contract
  (the row's strike) on its day, entry row uniform in [5, square-off row - 31] (seed 209), priced by the row's own exit
  at SLIP2 through E's engine (the app's exit as E's parity row APPX); the real side is the same trades priced by the same
  engine at their own fill rows, so only the entry differs. `robust.twin_p` on net and on win rate.
- overfitting: joint BH and neighbours. lookahead: `C/test_r209c.py` (per-block choices unchanged when a test block's
  labels are scrambled) and the families' scramble guards. survivorship: n/a (indices). paper_forward: shadow only.

### 6. The visual (three versions; daily totals only in the HTML, trade lists in ~/.cache/iraalgo/r209/)
- R51 today (the baseline at the primary 2x); the best finalist (else the first lead); the highest pooled win rate among
  every row with net > 0 in every block at the primary. A fixed-identity row is shown over the whole window (20 Nov 2024 -
  13 Nov 2026, as R207); a row with per-block choices only in its blocks.
- Correction to item 3, written before any C number (counting error found while coding): the lock has 5 one-step
  neighbours, not 4 (arm 500 and arm 1500 are both one step from 1000). So the fixed rows have 34 neighbour rows (FX1 /
  FX2 / FX3 7 each, FX4 4, FX5 9) and C has 26 + 5 + 34 = 65 rows.
- Correction 2, written before any C number (found by the C code's key check): E's path cache `r51_paths.npz` stores
  `und` and `side` grouped by index (E's build appends them in its per-index loop) while every other column is in R202's
  order, so 846 of the 3,014 rows carry another trade's index and BSE flag, and E priced their charges with that flag
  (the paths, strikes, rows, days and baseline nets are in line). E's files are not edited. C prices every E shape with
  the index and side taken from R202's trades (G's `trades.parquet`, same order; checked on strike, row and 1x net), so
  the charges are right; E's own flags are kept in a separate pricing (`enets_std_asE`) only to show parity with E's
  registry. The E rows in the joint selection use the corrected prices.
- Clarification 3, written after the first full C run (it changes no finalist: there is none either way): "pooled net per
  lot" (the finalists' and leads' ranking) is the pooled net divided by the average lots of a taken trade, i.e. the
  pooled net for every 1-lot row, as E and G read it. The first run had used L's registry column `net_per_lot` (pooled net
  / total lots, a per-trade average that favours rows taking few trades); it is kept beside as `net_per_lot_trade`.
- Fix 4, written 1 Dec 2026 after every R209 number (it changes no plan, row, choice, finalist or lead): E's path cache
  is fixed at its source (Correction 2's bug). `E/r209edata.py` now writes `und` and `side` in R202's row order, the cache
  carries `layout = "by_row"`, and `load()` refuses a cache built before the fix. `E/test_r209e.py` checks every cached
  row's index, side, day, strike, fill row and BSE flag against `~/.cache/iraalgo/r202/trades.json`. The caches were rebuilt
  from the Drive lake in a fresh container, each step reproducing its committed numbers: R195, R202 (3,014 R51 trades,
  Rs 2,26,092 at 1x), G's walk (2x Rs 1,11,318), R196 / R198 / R199 / R200, and L's fit and report (byte for byte).
  - E re-run on the fixed cache (ticks-only 2x, E's own scoring): the same 2 goal rows (`E3|lock 1000/500 tgt none stop
    none / 30% time 30|1ITM`, now Rs 3,07,834 / 2,94,283, q within E 0.759 / 0.917). Pooled net moves by -Rs 268 a row on
    average (-Rs 4,248 to +Rs 2,738). The `overlaps` column (counted per index) falls from a mean of 1,671 to 217 trades
    a row. `dd_ok` flips on 2 rows, neither a goal row. The parity row APPX sits closer to R186's nets at 1x (trades
    within Rs 1: 42.8% -> 49.3%). Lowest q within E: 0.548 -> 0.554. `recipes.json` is unchanged.
  - C re-run on the rebuilt caches: `C/registry.csv`, `results/joint.csv`, the joint BH (lowest q 0.137), the finalists
    (none), the leads and the visual are unchanged. C had already priced E with R202's index (Correction 2), so only
    the parity block moves (E's index in line on 3,014 rows, 0 wrong BSE flags, BSE-fix shift 0). `enets_std_asE` now
    equals `enets_std`.
  - One parity tolerance in `C/r209csearch.py`: E's block nets must match within Rs 1, as its 1x net already did. On the
    rebuilt cache, two rows' T2 sums are exactly Rs x.5 (Rs 1,99,536.5 and Rs 22,824.5). C sums with zeros in place of
    no-fills and E sums only the filled rows, so they round to different sides. With the tolerance, E, G and L parity
    are all 0 mismatches.
