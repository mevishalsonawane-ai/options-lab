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
