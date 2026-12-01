# R213 Amendment C (1 Dec 2026, family C: combinations of E, G and L on Liquidity 15+5, the joint selection and the unseen reads; written before any C number)

What PREREG.md (and its Amendment B, Goal 65) leaves open for family C, fixed now. Nothing here changes after a result.
Mirrors R211 Amendment C (`research/hunt/r211_r72_enhance/PREREG_C.md`) and R211 W (whole lots), adapted to Liquidity 15+5.
Signal source: the index (Liquidity 15+5's sweep / reclaim of a liquidity pool on the index's 15- / 30- and 5-minute bars).
Only the option is bought; every exit is set on the option premium; gates and learned scores read the index (option-chain
columns, e.g. the option's 5-minute volume, only as context around the index signal, as in G and L).

## Before this amendment
- Seen: PREREG.md (with Amendment B), PREREG_E / G / L / U, the four families' summaries (E, G, L, U are finished) and their
  code; R211's C / W / visual code and summaries. From the registries: only the rows of the leads named in the task (E: the
  lock 2000/1000 no-stop 30-min no-index-exit rows at 1- and 2-ITM, the % trail 10/10 30-min 2-ITM row, the lock 750/250 and
  1000/250 30-min rows, the list of E's 18 Goal-65 rows with their block win rates and nets, the three E walk-forward rows'
  picks and totals). No G or L row's numbers beyond their summaries. Nothing of U beyond its summary.
- **One 2x for every family, checked before any C number** (the only computation run): E's `liq_paths.npz` `net2` /
  `net2_k2` / `net2t` / `net1`, G's `trades.parquet` `net2` / `net2_2` / `net2t` / `net` and L's `base_lots.parquet`
  `net_s2_1` / `net_s2_2` are the same 1,296 trades in the same order (R202's), equal trade by trade (max abs difference 0 for
  every pair): R186's engine at SLIP2 with the breakeven / LBE levels at SLIP2, k-lot quantity at 2 lots. T1 - T3: 1,072
  trades, 47.5% win, Rs 1,24,347; all rows Rs 1,43,311 at 1 lot and Rs 3,34,096 at 2 lots (= R212). So E, G and L need no
  re-scoring (unlike R211 C step 0); their registry rows enter the joint BH as they are. One difference noted: for 28
  trades E's `book` column (from the candidate / unit key) and G's (from the walked trade dict) disagree (15 / 30 vs 5); the
  walk does not read it (one position per unit = index-day-book), C keys its feature joins as G did.

## 1. The universe and the re-walk (C/r213cwalk.py)
- Every Liquidity candidate of 20 Nov 2024 - 13 Nov 2026 that the app's own pricing fills (R202's chain: R186's engine,
  `S6.units("LIQ")`, `R7.apply_rule`, lock "LBE", 1-ITM), with its unit (index-day-book), signal row, fill row, strike,
  lot size, square-off row, the app's forced index-exit row, its ATM / 1-ITM / 2-ITM minute paths (E's layout), and the
  app exit's own nets (R186's engine) at 1x, ticks-only 2x and the primary 2x at 1 lot and at 1x / primary 2x at 2 whole
  lots, and its 1x exit row. The app's 1,296 trades are marked (R202's order). Parity: the walk on the app's own 1x exit
  rows reproduces the 1,296 exactly; the candidates' app nets equal E's for those trades.
- The walk is Liquidity's (R106's `walk_day` with re = False, how = "book"): per unit, a candidate is taken when it fills
  and its signal row is after the exit row of the unit's last taken trade. The re-walk runs it with each candidate's exit
  row set by the row's exit at 1x (no fill under the exit = not taken, holds nothing).
- **Gates and learned skips in a re-walk act on the candidates BEFORE the walk** (Liquidity's own live skip: it has no
  paper twin while live, so a skipped signal frees its book; U's `rewalk=True` convention). In a `-nr` row they remove
  trades from the app's list (no re-fill; E / G / L's convention). Sizing acts on the taken trades in both.

## 2. Components (each block's choices on its training rows only; folds = E / G's: from 20 Nov 2024, before the 5th-last
trading day before the block)
- **Exits (E's engine `r213esim`, Amendment C fills, padded breakeven, at the trade's own fill row):**
  `X1` = `E3|lock 2000/1000 tgt none stop none time 30|1ITM|noix`; `X2` = the same at 2ITM; `TR` = `E2|trail 10/10 stop none
  time 30 tgt none|2ITM|noix`; `K75` = `E3|lock 750/250 tgt none stop none time 30|1ITM|noix`; `K10` = `E3|lock 1000/250 tgt
  none stop none time 30|1ITM|noix` (as named in the task; it is not one of E's Goal-65 rows); `K10L` = `E3|lock 1000/250 tgt
  none stop none time 90|2ITM|noix` (E's Goal-65 row with the 1000/250 lock); `EWF` = E's walk-forward pick (E's `train_pick`
  by net, re-picked here per block on training rows at the primary; parity with E's own picks asserted).
- **Gates (G's `threshold` / `keep`, threshold per block from that block's training trades; a missing feature is taken):**
  `PR` = `Q:prev_range:le:q50`; `FK` = `Q:fk_semi30:ge:q50`; `WK` = `F:wick_lt:0.35` (R195's opposing wick on `opp_wick`);
  `OV` = `Q:opt_vol5_lots:ge:q67`. Candidates outside the app's list take G's candidate features (`feats.parquet`, R199's
  signal table) joined on (und, day, book minutes, entry row, side), missing = taken.
- **Learned skips (L's `variant`, unchanged: per block q / cut on training rows' out-of-fold scores):** `K30` =
  `L_keep30_ens_own_raw` (keep the top 30%); `SLR` = `L_skip_lr_r15_app`. **Sizing (2 whole lots, 1 below the cut):**
  `ZNN` = `L_size_nn_r15_app` (cut = the out-of-fold 1/3 quantile); `Z200` = `L_R200_SC_lr_c001_app29_pos_F0_size` (R200's
  recipe, cut = the 1/3 quantile of its training scores). An unscored trade is taken (skip) or 2 lots (size), L's rule. The
  cut of a skip or size is L's (read on the app exit's training nets for SLR's q), not re-chosen per exit.
  Candidates outside the app's list are scored by the block's final model refitted with L's `fit_on` on the same training
  rows (C/r213cl.py; parity: the refit's scores of the app trades equal L's stored test scores; if not within 1e-6 for a
  model, new trades are taken unscored and it is stated); R200's scores are R200's own per raw row (`r200.pkl`).

## 3. Rows (every one in C/registry.csv and in the joint BH)
- **Fixed combinations** (flagged `in_sample_pick`: the leads were chosen after E / G / L read the whole window; thresholds,
  cuts and EWF's picks inside them are training-only): exit x gate (7 x 4 = 28), exit x skip (14), gate x skip (8),
  exit x gate x skip (56) = 106; sizing on top of each (x 2 = 212); and sizing on one component (exit x size 14, gate x size
  8, skip x size 4). 344 combinations, each `-nr` (the app's entries) and `-rw` (re-walked; for the app's exit a re-walk only
  re-fills places freed by a gate or skip), plus the 7 exits and the 4 gates and 2 skips alone re-walked.
- **Neighbours** (one registry row each, same walk mode): the exit one step on each of E's grid axes at the same strike and
  index-exit setting (EWF: E's rank-2 training pick per block); the gate one step on its axis (q50 -> q33 / q67; q67 -> q50 /
  q80; wick 0.35 -> 0.20 / 0.50); a skip's q -/+ 0.05 (L's shift); a size cut at the 1/4 and 5/12 quantiles. A combination's
  neighbours pass when all its neighbour rows meet the goal (separately for the original goal and for Goal 65).
- **C-WF** (walk-forward, not in-sample): per block, among the 344 `-nr` combinations without Z200 (R200's training rows have
  no out-of-fold score), the components alone and the baseline, the recipe ranked first on the block's training rows by
  (training goal met against the training baseline at the same lots, training net per lot); **C-WF-65** the same ranked by
  (training win >= 65% with training net > 0, training net per lot; none: the highest training win with net > 0). Each is
  scored `-nr` and `-rw` with its block's recipe; rank 2 is its neighbour.

## 4. One scorer, whole lots (C/r213cfam.py)
- A row = lots per universe row (0 / 1 / 2) under one exit per block. Nets at whole lots: 1 lot = the k = 1 price, 2 lots =
  the k = 2 price (qty x 2, charges on it, brokerage per order, the 2-lot slippage bucket, rupee knobs x 2; R211 W). For
  the app's exit, R186's engine at k = 1 / 2; for a variant exit, `r213esim` at k = 1 / 2. Primary 2x (SLIP2, two
  half-spread ticks, levels at SLIP2) and 1x at both lots; ticks-only 2x at 1 lot only (2-lot rows report it as not priced).
- Per block at the primary: trades (filled), per-lot win (a sizing row: the lower of the all-trade and the 2-lot win
  rates, L's rule), net; **the baseline at the same whole lots**: 1-lot rows the app's trades at 1 lot; sizing rows the
  app's trades with the same number of 2-lot trades per block at random (its exact expectation per trade, L / R211 W),
  and also reported against 1 lot every trade, 2 lots every trade and 1,000 random placements (percentile).
- **Original goal** (PREREG): every block, win >= max(the 1-lot baseline's win there, 50%) and net > the same-lots
  baseline's net. **Goal 65** (Amendment B): every block, win >= 65% and net > 0. Ranked by pooled net per lot (pooled net /
  average lots of a taken trade).
- Pooled T1 - T3: trades, lots, net, net per lot, win, PF, max DD of day P&L and the same-lots baseline's, payoff,
  breakeven win (1 / (1 + payoff)), 1x net, overlaps (entries while the row still held the unit's previous trade; 0 when
  re-walked), new trades (not in the app's list), dropped app trades.
- Paired test: one-sided day sign flip (10,000 flips, seed 2; `robust.sign_flip_p`'s draw, made once over the fixed list
  of every T1 - T3 day with any candidate; zero days do not change the statistic) of (row - same-lots baseline) day P&L.
  For sizing rows also p against 2 lots every trade.

## 5. The joint selection
- BH (`robust.bh`) once across every row of E (14,160 + 3 walk-forward), G (656), L (243) and C (section 3), each with its
  own family's p (the same paired one-sided day test against the baseline at the same whole lots at the primary 2x).
- Finalist (PREREG): the original goal; joint q <= 0.10; max DD <= the same-lots baseline's; neighbours meeting the goal;
  and its walk-forward version passing (C-WF meeting the goal). At most 3, by pooled net per lot. A pass leads at most to a
  logged-only shadow switch (no locked data is left).
- Reported for BOTH goals: the best rows (per block trades / win / net, pooled, DD, payoff, breakeven win, p, q,
  neighbours). Goal 65: if no Goal-65 row beats the baseline's pooled net, the Goal-65 row with the highest net and the
  highest-win row with net > 0 in every block.
- The top 3 rows (finalists, else: the best original-goal row, the best Goal-65 row, and the best combination by joint q
  among goal rows; filled from the lowest joint q) get the eight tests.

## 6. The eight tests (`research/validation/robust.py`) for the top 3 rows (and the baseline beside)
- costs: `robust.stats` at 1x and the primary 2x (and ticks-only at 1 lot). walk_forward: the per-block rows, and C-WF.
- monte_carlo: `robust.mc_days` (10,000 resamples of T1 - T3 day P&L) from Rs 50,000, floor Rs 25,000 and floor 0 (ruin);
  P(losing year) (R207's, 10,000 draws, seed 7).
- permutation: the paired p, and 200 random-entry twins per row (each taken trade's own contract on its day, entry row
  uniform in [5, square-off row - 31], seed 213 + block, priced by the row's own exit through `r213esim` at the primary; the
  app's exit as E's parity row APPX), lots as the row; `robust.twin_p` on net and on win.
- overfitting: the joint BH, neighbours, the variant count. lookahead: `C/test_r213c.py` (per-block choices, thresholds and
  cuts unchanged when a test block's nets are scrambled; the re-walk decides a candidate from earlier exits only; the
  refit's training rows end before the block's cut-off) and the families' own scramble tests. survivorship: n/a (indices).
  paper_forward: shadow only.

## 7. Unseen 2021 - 24 (family U's `price_rule(spec)`, read once each)
- The top 3 combinations (C rows), frozen at 1 lot, not re-walked (U prices lock exits on the walked trades only): exit =
  the T3 block's exit shape (money 1 only: a 2-ITM exit cannot be priced by U; then the row is replaced by the next C row
  that U can express, stated); gate = the T3 training threshold, applied through a keep file computed from R199's signal
  table for 2021 - 24 (same columns as G), missing = taken; a learned skip trained only on the app's trades from Nov 2024
  (`app` training set) is applied with T3's model and cut to R199's 2021 - 24 rows; a component trained on raw rows from
  2021 (K30, Z200) is not unseen there and is dropped from the priced rule (stated); sizing is dropped (U prices 1 lot).
  Each is reported with `u_study.report` (per year 1x / 2x, paired day test vs the baseline, goal, Monte Carlo, by index).
