# R211 Amendment C (1 Dec 2026, family C: combinations of E, G and L on R72, and the joint selection; written before any C number)

What PREREG.md leaves open for family C and the joint selection, fixed now. Nothing here changes after a result. Mirrors R209
Amendment C (`research/hunt/r209_r51_enhance/PREREG.md`), adapted to R72, with one addition asked for this time: the
re-walk of longer holds. Signal source: the index (R72's breadth Donchian break on the index's 5-minute bars). Only the
option is bought; every exit is set on the option premium; gates and scores read the index (option-chain columns only as
context, as in G and L).

## Before this amendment
- Seen: E, G and L's PREREG amendments, summaries, registries and results as their agents wrote them (E: 41 goal rows at the
  primary 2x, none with neighbours or drawdown no worse, all rupee step locks held 45 - 90 minutes; G: one goal row,
  `Q:f_ret5:ge:q20`, p 0.073, its q33 neighbour losing T1; L: no goal row, best sizing rows `L_size_lr_r15_raw` /
  `L_size_ens_r15_raw` beating the same-lots baseline's net but not T3's 60% win bar). U is still running and is not read.
- To reconcile the 2x methods, the baseline's own per-trade 2x nets of G (`net2`, `net2t`), E (`r72_paths.npz` `net2`) and L
  (`base2x.parquet` `e2x`) were compared trade by trade (numbers below). Nothing else: no C row, no combination, no L row at
  the primary, no re-walk.

## 1. The reconciliation: one 2x for every family
- Same 2,315 trades in the same order (R202's), same 1x nets (all 2,315 equal), same win definition (2x net > 0). E's and
  G's baseline 2x are identical trade by trade (2,315 of 2,315): R186's engine with `E.SLIP = SLIP2` (1.001 / 0.999 / 0.998,
  two half-spread ticks), so the V4 breakeven and the V5 L500 lock levels are built at that SLIP.
- L's `r211lbase.py` repriced with R198's `Engine.price(..., slip=SLIP2)` (as R209 L). That passes SLIP2 to the fill
  simulation only; the breakeven level (`stop_price(..., E.SLIP[2], E.SLIP[3])`) and the L500 levels
  (`r186engine.lock_levels`) read the engine's module `E.SLIP`, still SLIP1. So in L's 2x the breakeven stop rests at a level
  padded for one tick and 0.999, and its 2x stop sale nets about -Rs 16 instead of about +Rs 1: 65 trades turn from small
  wins into small losses (60 breakeven-lock exits, 5 step-lock exits; median net +Rs 0.94 under E / G, -Rs 16.37 under L)
  and 2 the other way. This is exactly R209 C's finding for R51.
- Per block (trades; win; net) E / G vs L: T1 764; 67.0% vs 63.9%; Rs 1,61,377 vs Rs 1,60,758. T2 662; 65.0% vs 63.4%;
  Rs 40,357 vs Rs 36,691. T3 393; 63.1% vs 59.8%; Rs 1,32,720 vs Rs 1,33,487. Pooled T1 - T3 1,819; 65.4% vs 62.8%;
  Rs 3,34,454 vs Rs 3,30,936. Ticks-only 2x (bps unchanged): 65.7%, Rs 3,78,636. 1x: 65.6%, Rs 3,96,723.
- **Primary 2x (adopted) = R186's SLIP2 with the levels at that SLIP** (E's / G's `net2`, R209 Amendment C). Secondary =
  ticks-only (`net2t`, `*_tk`). The goal, the paired test, BH and the finalists use the primary.
- **E and G need no re-scoring**: both already used the primary for the baseline and their variants (E's variants through
  R207's engine with r206sim's FB / FS / FST at SLIP2 and two ticks, R209 C's method). Their registry rows enter the joint BH
  as they are (their `p` is the same test: `robust.sign_flip_p`, 10,000 flips, seed 2, one-sided, day P&L of row minus
  baseline over every T1 - T3 day with a baseline trade); a parity check recomputes a sample of E and G rows with C's scorer.
- **L re-scored at the primary** with L's own code (`r211lstudy.variant` / `evaluate`, imported, not edited) on L's trade
  table with `net2` replaced by G's `net2` (same trade order, checked). Every training-row choice is made again on those
  nets (each skip row's q; the sizing cut is the out-of-fold 1/3 quantile and does not read nets). The three `app|app` fits
  (label = the trade's own 2x net > 0) are refitted on the primary labels with L's `block_fit`; every other fit's label does
  not read the baseline net and is reused from L's `fits.pkl`. The R200 named row is re-scored (its lots do not read nets).
  L's own numbers stay beside each row (`L_r198_*`). Parity: the same code with L's own `net2` and fits reproduces L's
  registry (block wins / nets, goal, p).

## 2. One scorer for every C row
- A row = a trade list (the app's 2,315 trades, or a re-walked list) with lots per trade (0 / 1 / 2) and per-lot nets at
  1x, ticks-only 2x and the primary 2x (a no fill is not a trade). Per block: trades, per-lot win (a sizing row: the lower
  of the all-trade and the 2-lot win rates, as L), net; the baseline (the app's 2,315 trades at the primary) at the same
  average lots in that block (1 for every 1-lot row). Goal: every block, win >= max(the baseline's win there, 60%) and net
  > the baseline's net at the same lots; `goal_tk` the same at ticks-only.
- Pooled T1 - T3 at the primary: trades, lots, net, net per lot (pooled net / average lots of a taken trade; = the net for a
  1-lot row), PF, max drawdown of day P&L and the baseline's at the same lots, payoff, breakeven win, overlaps.
- Paired test: `robust.sign_flip_p` (10,000 flips, seed 2, one-sided, row better) on the day P&L of (row - baseline at the
  same lots) over every T1 - T3 day with a baseline trade or a row trade; a no fill is 0.

## 3. Components (each block's choices on its training rows only; folds = E / G's: from 20 Nov 2024, before the 5th-last
trading day before the block)
- **Exits (E):** `app` (the baseline's own nets); `V3` = `E3|lock 1000/500 tgt none stop 30% time 45|1ITM` (R209-V3);
  `L90` = `E3|lock 1000/500 tgt none stop none time 90|1ITM`; `L1590` = `E3|lock 1500/1000 tgt none stop none time 90|1ITM`;
  `EWF` = E's walk-forward pick, re-picked per block on training rows with E's `train_pick` at the primary.
- **Gates (G):** none; `R20` = `Q:f_ret5:ge:q20`; `R33` = `Q:f_ret5:ge:q33` (its neighbour). Threshold per block = G's
  `threshold` on that block's training trades (the app's walked trades; a feature quantile reads no outcome), applied with
  G's `keep` (a missing feature is taken). A gated-out trade keeps its place (no re-walk for a gate: the app's picker
  convention).
- **Sizing (L):** 1 lot; `SLR` = `L_size_lr_r15_raw`; `SEN` = `L_size_ens_r15_raw`: 2 lots, 1 lot below the out-of-fold
  1/3 quantile of the training app trades' scores (L's `variant`), an unscored trade at 2 lots (L's rule). Lots scale the
  1-lot net linearly (L's stated limit).

## 4. Family C rows (every one in `C/registry.csv` and in the joint BH)
- **Fixed combinations (flagged `in_sample_pick`: the leads were chosen after reading E / G / L over the whole window; the
  thresholds and cuts inside them are training-only):** exit x gate (4 x 2 = 8: V3, L90, L1590, EWF x R20, R33), exit x
  sizing (8), gate x sizing (2 x 2 = 4), exit x gate x sizing (16): 36 rows, not re-walked (`-nr`: the app's entries, a
  longer hold counted in `overlaps`).
- **Re-walked (`-rw`)**: every row with an exit other than the app's (32 combinations + the 4 exits alone = 36 rows). The
  app's own taking walk (R202 / R186: `S6.walk("R72", ...)`, one open trade per index and side, at most 2 fresh fills a side
  a day, the R151 picker applied after the walk so a skipped break holds its place) is re-run on every R72 candidate of the
  window with each candidate's exit row set by the variant's exit at 1x (EWF: the block's pick on the block's days, the T1
  pick before T1). Its trades are priced by the variant's exit at 1x, ticks-only and the primary (R207's engine as E,
  the candidate's own contract paths from the day stores, E's `r211esim.Pricer`). Gates and sizing then act on the
  re-walked list. A re-walked trade that is not in the app's list: its gate feature is joined from G's candidate features
  (`feats.parquet`, (und, day, er_sig, side)), missing = taken; its sizing score is the block model's (L's recipe refitted
  per block with L's `fit_on`, parity on the app trades' stored scores reported; if the refit does not reproduce the
  stored scores within 1e-6 on the lr model, new trades are taken as unscored, 2 lots, and that is stated). Parity: the
  re-walk with the app's own exit rows reproduces the 2,315 trades; the variant pricing of the 2,315 trades on the
  candidate paths reproduces E's own nets.
- **Neighbours (one registry row each, both `-nr` and `-rw` where the row has an exit):** the exit moved one step on each
  E grid axis (E's own neighbours at the same strike; EWF: E's rank-2 training pick per block), the gate one step on its
  quantile axis (R20 -> R33; R33 -> R20, `Q:f_ret5:ge:q50`), the sizing cut at the 1/4 and 5/12 quantiles. A combination's
  neighbours pass when all its neighbour rows meet the goal.
- **C-WF (walk-forward, not in-sample):** per block, among the 36 `-nr` combinations, the 4 exits, 2 gates and 2 sizings
  alone and the baseline, the recipe ranked first on the block's training rows by (training goal met against the training
  baseline at the same average lots, training net per lot); the block is scored with it. `C-WF-nr` and `C-WF-rw` (the
  chosen recipe re-walked in its block), and `C-WF-nb` (rank 2). Training-span sizing lots use the out-of-fold scores
  (unscored = 2 lots); training gate decisions use the block's threshold.

## 5. The joint selection
- BH (`robust.bh`) once across every row: E (4,371 shapes + E-WF), G (663), L (82, at the primary), C (all of section 4);
  the baselines are not rows.
- Finalist: the goal in every block at the primary; joint q <= 0.10; max drawdown <= the baseline's at the same lots;
  neighbours meeting the goal by each family's own rule (E: its grid at the same strike, E-WF none; G: its axis rule; L:
  q -/+0.05, sizing cut 1/4 and 5/12; C: section 4). At most 3, ranked by pooled net per lot. A pass leads at most to a
  logged-only shadow switch (no locked data is left).
- If there is no finalist, the top rows "for information": rows meeting the goal at the primary, at most one per family,
  ranked by the number of the other three checks they pass, then joint q, then net per lot; the best 3 (filled from the
  lowest joint q if fewer than 3 meet the goal).

## 6. The eight tests for the top 3 rows (and the baseline for reference), `research/validation/robust.py`
- costs: `robust.stats` at 1x, ticks-only 2x and the primary 2x.
- walk_forward: the per-block rows (fixed combinations are in-sample picks; C-WF is the walk-forward one).
- monte_carlo: `robust.mc_days` (10,000 resamples of T1 - T3 day P&L) with start Rs 50,000 (Boss's capital) and floor
  Rs 25,000, and floor Rs 0 (ruin); the losing-year chance (R207's `p_losing_year`, 10,000 draws, seed 7).
- permutation: the paired sign-flip p against the baseline, and 200 random-entry twins per row: each taken trade's own
  contract on its day, entry row uniform in [5, square-off row - 31] (seed 211 + block), priced by the row's own exit at
  the primary through E's engine (the app's exit as E's parity row APPX), lots as the row; `robust.twin_p` on net and win.
- overfitting: the joint BH, neighbours, the variant count. lookahead: `C/test_r211c.py` (the per-block choices unchanged
  when a test block's nets are scrambled; the gate threshold reads training rows only; the re-walk's decision at a
  candidate unchanged when every later candidate's exit is changed) and the families' scramble guards. survivorship: n/a
  (indices). paper_forward: shadow only.
- Outputs: `C/registry.csv`, `C/results.json`, `C/summary.md`, `C/frozen_rules.json` (the top rows in the form family U's
  `price_rule(spec)` takes, with what it cannot express stated). Trade lists and nets stay in `~/.cache/iraalgo/r211/C/`.
