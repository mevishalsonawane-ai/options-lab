# R199: can a learned score improve R72 and Liquidity 15+5? (pre-registered 30 Nov 2026)

This plan was written for Boss before any data was built or any model trained. It is research only: nothing in the app
changes. Anything that passes would go to the app only as a logged-only shadow switch, off by default, with Boss's choice.

Signal source: the index, for every rule and every feature that drives an entry. Option-chain data (IV, OI, straddle)
is used only as context around an index signal. Only the option is bought.

## Why
- R197 and R198 found that Gemini's network failed for two reasons: it learned from a few hundred already-filtered trades,
  and its labels were tied to one exit (X1).
- PR 19's rules failed on unseen years (2021 - 2023).
- This study changes the data and the labels, not the network.

## Candidates (no entry filters)
- **R72:** every raw Breadth Donchian-20 break, all five indices, Aug 2021 - 13 Nov 2026. These are R196's raw R72
  candidates (variant B0 / A0); R198's era handling covers 2021 - 2023.
- **Liquidity 15+5:** every raw signal of the 10 books in R197 fk_liq (5 indices: the 5m book plus one higher-timeframe
  book each), over the same span.
- A candidate with no tradable option minute is logged and dropped, never filled.

## Labels (exit-free first)
Entry is the ATM option (and 1-ITM as a second column) at the next minute's open, after R29's fill and spread.
1. The forward option return at +15, +30 and +60 minutes, net of 2x half-spread and charges for 1 lot.
2. The best rise (MFE) and the worst fall (MAE) within 60 minutes.
3. For reference only, not for fitting: the net under X1, X4 and the app's exit.

The primary label is **y = the +30-minute net return > 0**. This was fixed now and is not changed later.

## Features (causal: known at the signal bar's close)
- **Index:** break strength / ATR, opposing wick, body share, returns over 5/15/60 minutes, the day's range so far, the gap
  from the previous close, the previous day's range, and the distance to the day's high and low.
- **Breadth:** how many of the five indices broke the same way in the last 5 / 15 minutes.
- **Volatility:** India VIX level and its change today; ATM IV and its change since 09:20; straddle_vs_0920; FK
  Parkinson / ATM IV and directional semi-vol / ATM IV.
- **Option chain:** OI change at the ATM and nearest strikes over the last 15 / 30 minutes, the PCR of those strikes,
  and the option's volume over the last 5 minutes. Each only where the minutes exist; missing is coded as missing.
- **Calendar:** minute of the day, trading days to expiry, weekly vs monthly expiry, weekday, index, side, and era
  (before or after the Nov 2024 SEBI change).
- A pytest guard must show that every feature is unchanged when all minutes after the signal are scrambled.

## Models
- M0: logistic regression (scaled, L2).
- M1: gradient-boosted trees (scikit-learn HistGradientBoosting, early stopping on the inner validation slice).
- M2: R197's 3-seed ResMLP, averaged.

One model per arm, with index and side as features. Hyper-parameters come only from a small fixed grid, chosen on the
inner validation slice of each fold.

## Testing (walk-forward with an embargo)
- Expanding folds: train on everything before year Y, embargo the last 5 trading days, then test on year Y.
- Test years: Y = 2023, 2024, 2025 and 2026 (Jan - Oct).
- 1 - 13 Nov 2026 is reported separately.
- No setting is ever chosen on a test year.
- The 2026 test year has been read by many studies for rules, but never for this model.
- The only truly new data will be the forward shadow, if the study passes.

## How the score is used (decided now)
- **Sizing (primary):** base 2 lots. The bottom third of scores (cut-offs taken from the training fold) gets 1 lot; the
  rest get 2. This only lowers risk.
- **Skip (secondary, reported only):** drop the bottom third.
- **Baseline:** every candidate at the same average lots, under the same exit.
- Exits are evaluated under the app's exits (R198 app engine where it covers the period) and under X4. R29's X1 is
  reported for reference.

## Pass bar (all must hold, per arm, for the primary sizing use)
1. The pooled out-of-sample AUC's 95% day-cluster bootstrap lower bound is above 0.52.
2. The sized system beats the baseline in at least 3 of the 4 test years, at 2x cost.
3. The day-level t of (sized minus baseline) is at least 2.0 over the pooled test years, after Benjamini-Hochberg
   across 2 arms x 3 models x 2 exits (q <= 0.10).
4. Max drawdown is no worse than the baseline's.

If no model passes, the verdict is "rejected", and that is reported the same way. The pass bar, the label and the
splits are not changed after any result is seen.

## Amendment A (R72 data, 30 Nov 2026, written before the R72 dataset was built; no label or result seen)

- **R72's candidates are the four traded indices, not five.** The plan says "all five indices" and also "these are R196's
  raw R72 candidates (variant B0 / A0)". R196's candidates are Ex-BANKNIFTY: all five indices vote in the breadth count
  (4 of 5 breaking the same way), but only NIFTY, FINNIFTY, MIDCPNIFTY and SENSEX breaks are candidates (PR 19 never trades
  BANKNIFTY in R72). The two cannot both hold, and the parity check is against R196's lists, so the dataset follows R196:
  BANKNIFTY votes in the breadth (and in the breadth features) but has no candidate rows. No BANKNIFTY option data is needed.
- **Jan - Jun 2024.** R196 starts on 1 Jul 2024 and R198 ends on 31 Dec 2023. The months between are built with the same
  R29 rules (R29 option table, ATM IV, straddle) from the joined lake's 2024 files, so the span is whole. The index series
  of the five indices is read as one continuous series over both lakes (the Donchian channel of early Jan 2024 sees late
  Dec 2023); R196's window (Jul 2024 on) and R198's (2021 - 2023) are unchanged by this.
- No other part of the plan changes.

## Amendment B (Liquidity data, 30 Nov 2026, written before the Liquidity dataset was built; no label or result seen)

- **Candidates are R197 fk_liq's "raw" signals.** R197's raw is LiquidityRules' own signal with its own rules only: room
  (>= 1 index stop to the next level), no entry on the index's own expiry day, sessions of >= 300 index minutes. No wick,
  straddle or FK gate is applied, and there is no walk (every signal is a row, not only those a one-position account would
  take). This is how "every raw signal of the 10 books in R197 fk_liq" is read; the parity check is against that table.
- **The span is whole, in three eras built with the same R196 / R29 code:** 1 Aug 2021 - 31 Dec 2023 on R198's tables
  (r198cfg.setup_liq's lake), 1 Jan - 30 Jun 2024 built from the joined lake's 2024 files (index history from late Dec
  2023), and 1 Jul 2024 - 13 Nov 2026 on R196's own tables and signals. The BANKNIFTY books need BANKNIFTY options for
  2021 - 2023, which R198's lake does not hold: `opt_BANKNIFTY_WEEK_2021..2023` are copied from the Drive lake
  (options_rolling_1m) and built with R196's code. The level logic of each era starts from that era's own history (as
  R196 and R198 did).
- **Charges.** Labels and reference nets use the charges in force on each day (`Costs("dated")`, R198's primary), because
  the span crosses three charge regimes. The X1 net at today's rates (`Costs("app")`) is kept only for the parity check.
- **Breadth for Liquidity** = how many of the five indices had a Liquidity signal (any of the 10 books, before any gate) on
  the same side whose bar closed in the last 5 / 15 minutes (the signal itself counts).
- **The app's exit reference.** R198's app engine (R186's, from 20 Nov 2024) is not built for these candidates here (it needs
  R186's stores and a separate process); the reference column `app29_*` is R196's port of the app's Liquidity exits
  (liq196sim.app: -15% stop, breakeven at +10% or +Rs 1,000, index stop, 20-minute +5% time stop, next level, failed break /
  new liquidity, 15:10 square-off) on R29's engine, for every row. It is a reference only, never fitted on.
- No other part of the plan changes.

## Amendment B2 (Liquidity data, 30 Nov 2026, before the app-engine labels were priced; only the per-year label base rates of the built rows had been printed as a check, no feature-label number and no model)

- Correction to Amendment B's "app's exit reference": R198's app engine does run for these candidates in its own process,
  so it is used as the plan says. `app_net_*` = R198's app engine (R186's, from 20 Nov 2024, where its stores start), each
  row priced as R198 Part 2 priced R196's lists: fixed entry at the row's ATM strike, the APP exit set, its index exits
  from the R186 candidate with the same index, day, entry minute, side and book (none found: no index exits, flagged
  `app_fx_matched`). Before 20 Nov 2024 it is missing. `app29_*` (R196's port on R29's engine, every row) is kept beside
  it. Both are references only, never fitted on.

## Amendment C (models, 29 Nov 2026, written before any model was fitted and before any out-of-sample number was computed)

The plan's label, splits, models, sizing use, baseline, exits and pass bar are unchanged. This fixes only what the plan
left open. Code: `models/r199models.py` (pieces) and `models/r199study.py` (the run).

**Inputs.**
- R72: the 33 `f_*` columns. `f_index` becomes 4 one-hot columns (NIFTY, FINNIFTY, MIDCPNIFTY, SENSEX), `f_side` is 1 for a
  call and 0 for a put; `f_era`, `f_weekday`, `f_monthly` stay numeric.
- Liquidity: the 37 features of `liqfeatures.FEATURES`, plus the identity columns the plan names: the index (`und`, 5 one-hot
  columns) and `side` (+1 / -1). Era is already in (`era_post`); the book's timeframe is `book_minutes`.
- The label is `y` only. No reference net, no other label and no 1-ITM column is ever an input or a fitting target.

**Folds.** Trading calendar = the sorted union of the days that have a row in either dataset (a trading
day missing from that union can only make the embargo longer, never shorter). For test year Y the training fold is every
row whose day is before the 5th-last calendar day before 1 Jan Y (the last 5 trading days before Y are dropped); the test set is every row of Y (2026:
1 Jan - 31 Oct). 1 - 13 Nov 2026 is a fifth fold of the same kind (train on every row before 1 Nov 2026 less the last 5
trading days of Oct), reported apart and never in the pass bar.

**Inner validation slice.** The last 20% of the training fold's distinct days (by date; no day is split) is the inner
validation slice; the rest is the inner training part. No embargo between them (labels end the same day). Hyper-parameters
(and the number of boosting iterations / epochs) are chosen on that slice by its AUC (HGB's iteration count by its log-loss,
below); then the model is refitted on the WHOLE training fold with the chosen settings, and that refitted model scores the
test year. Imputation, scaling and the tercile cut-offs are always fitted on the rows the model is fitted on (inner training
part while choosing, the whole training fold for the final model) and never see a test row.

**Missing values.**
- M1 (trees): native NaN handling of HistGradientBoosting; no imputation, no flags.
- M0 and M2: for every input column with any NaN in the fold's training rows, a 0/1 missing flag is added; then each column's
  NaN is filled with its training median (0 if all missing), standardised with the training mean / sd and clipped to +-6
  (R197's `Scaler`, applied after the flags are added).

**Grids (fixed).**
- M0: `LogisticRegression(penalty="l2", solver="lbfgs", max_iter=5000)`, C in {0.01, 0.1, 1.0}.
- M1: `HistGradientBoostingClassifier(learning_rate=0.05, max_iter=500, early_stopping=False, random_state=199)`,
  max_leaf_nodes in {7, 15, 31} x min_samples_leaf in {20, 80}. Early stopping: for each grid point the iteration count is
  the one (1 - 500) with the lowest inner-validation log-loss (staged predictions); the grid point is then chosen by the
  inner-validation AUC at that count. The final model is refitted on the whole fold with that grid point and count.
- M2: R197's `ResMLP` (imported, unchanged), seeds 0, 1, 2 averaged, lr 1e-3, batch 64, at most 300 epochs, patience 30 on
  the inner-validation AUC (R197's own `fit`); l2 in {1e-4, 1e-3, 1e-2}, chosen by the 3-seed ensemble's inner-validation
  AUC. Final: each seed is retrained on the whole fold for its own best epoch + 1 epochs (the class's own `step` / `grads`),
  same seed.

**Scores and lots.** Tercile cut-off = the 1/3 quantile of the final model's scores on its own training fold. A test row
scoring below it gets 1 lot, the rest 2 lots (sized). Skip (secondary): below it 0 lots, the rest 2.

**Money.** Every money figure is a sum over candidates: candidates overlap within a day (raw signals, no walk, no one-position
rule), so the totals are a ranking test, not an account. Sized net of a row = its 1-lot reference net at 2x cost x its lots
(R198's convention). Exits: the app's (R72 `ref_app_2x`, Liquidity `app_net_2x`, R198's app engine, both from 21 Nov 2024) and
X4 (`ref_x4_2x`, `x4_net_2x`). X1 (`ref_x1_2x`, `x1_net_2x`) and, for Liquidity, `app29_net_2x` (R196's port of the app's
exits, every row) are references only, outside the pass bar and the BH family. Baseline = every candidate of the same test
year and exit at the sized system's average lots over those same rows (so both use the same total lots); the skip variant
has its own baseline at its own average lots. Rows without a net under an exit are left out of that exit only.
PF = sum of winning rows / |sum of losing rows|. Max drawdown and worst month are on the daily totals in date order (pooled:
the test years concatenated). The 1 - 13 Nov fold uses the same rules.

**Pass bar, read exactly as written.** A cell is (arm, model, exit) for exit in {app, X4}: 12 cells.
1. Pooled out-of-sample AUC of `y` over the four test years (all test rows; it does not depend on the exit), with a 2,000-draw
   day-cluster bootstrap (seed 199): the 2.5% bound must be above 0.52.
2. Sized net > baseline net in at least 3 of the 4 test years under the cell's exit. A test year with no row priced under
   that exit counts as NOT beaten. So under the app's exits, which start 21 Nov 2024, 2023 cannot count and the cell must
   beat the baseline in all three of 2024 (21 Nov - 31 Dec only), 2025 and 2026. Under X4 every year counts.
3. Day-level t of (sized - baseline) over the pooled test rows of that exit (one value per day with a priced row) >= 2.0,
   and BH q <= 0.10 over the 12 cells, from the one-sided p (Student t, n - 1 df) of that t.
4. Pooled max drawdown of the sized system no worse (no larger) than the baseline's, under that exit.
- A model passes for an arm only under the exit whose cell passes all four. Only a pass under the app's exits could go to
  the app (as a logged-only shadow switch, off by default, with Boss's choice); a pass under X4 alone is reported as a lead
  that needs X4 itself first. If no cell passes, the verdict is "rejected".

**What is fixed for reporting.** Per arm and model: per-year and pooled AUC (with the bootstrap on the pooled one), and per
year and pooled for each exit (app, X4, X1, and Liquidity's app29): sized, baseline and skip net, PF, max drawdown, worst
month, rows and average lots. The 1 - 13 Nov fold the same, apart. Models and test predictions are kept in
`~/.cache/iraalgo/r199/models/` (outside git).
