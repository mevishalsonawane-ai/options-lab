# R211 Amendment L (1 Dec 2026, family L: learned scores and the neural network on R72; written before any variant's number)

Mirrors R209's Amendment L (`research/hunt/r209_r51_enhance/PREREG.md`), adapted to R72 Breadth Donchian. Code:
`L/r211lbase.py` (baseline 2x), `L/r211lstudy.py` (fits, registry), `L/test_r211l.py` (guards). Caches in
`~/.cache/iraalgo/r211/L/` (outside git). Signal source: the index (R72's breadth Donchian break on the index's 5-minute
bars); only the option is bought; option-chain columns are context only.

Seen before this amendment, while checking the data only: R199's R72 dataset has 16,523 raw breaks (4 Aug 2021 - 13 Nov
2026) on NIFTY, FINNIFTY, MIDCPNIFTY and SENSEX only (R72's candidates are "Ex-BN"); the app's R72 list (R202) has 2,315
trades, of which 76.9% join the dataset on (und, day, er, side): BANKNIFTY 0% (506 trades, not in the dataset), FINNIFTY
94%, MIDCPNIFTY / NIFTY / SENSEX ~100%. Label coverage counts (app exit known on 7,533 rows, X4 / 15-minute on 15,169).
R200's R72 summary and holdout results (read before; R200 is a prior study). No baseline or variant number of this study
had been computed.

1. **Baseline at 1x and 2x.** The app's R72 trades = `~/.cache/iraalgo/r202/trades.json` key "R72" (R202: R186's engine,
   R151 R72 picker, the app's walk, 1-ITM, V4 / V5 with the step lock L500, 1 lot). 2x = the same trade (entry row, side,
   strike) repriced by R198's `Engine.price("R72", ..., "APP", SLIP2)` (R186's engine SLIP2), exactly as R209's
   `r209lbase.py`. 1x parity against trades.json reported. A trade the engine cannot reprice keeps its 1x net minus its
   index's median 1x-to-2x gap (counted).
2. **Join.** App trades to R199's `r72_dataset.parquet` on (und, day, er, side). A trade that does not join (all of
   BANKNIFTY, a few FINNIFTY) has no score: taken as before (skip) and sized at the normal size (size: 2 lots), as the app's
   picker takes a break it cannot score. Stated limit: the learned scores never touch BANKNIFTY's ~22% of the trades.
3. **Features.** R200's R72 "new" design (`r200run.design(df, "new")`): R199's 31 R72 numeric features, the four index
   one-hots, side, and R200's 15 causal `nf_*` features. The `nf_*` features for every row (2021 - 13 Nov 2026) are built
   once by R200's own pure function `r200data.build_new_features` (dataset + dropped candidates, the lake minutes), cached
   as `~/.cache/iraalgo/r211/L/newfeat_all.parquet`; parity against R200's cached pre-2026 file is reported.
4. **Labels (5).** `app`: app exit 2x net > 0 (app trades: the trade's own 2x net; raw rows: `ref_app_2x_itm1`, known from
   20 Nov 2024 only). `r15` / `r30`: `ret15_itm1` / `ret30_itm1` > 0 (ATM where the 1-ITM is missing). `bx1`: R29's X1
   barrier (`ref_x1_2x_itm1`, ATM fallback) > 0. `tb`: R72's own exit, R29's X4 (-40%, 30 minutes; R196's A0 for R72)
   (`ref_x4_2x_itm1`, ATM fallback) > 0.
5. **Training sets (2).** `raw`: every R199 raw R72 break from Aug 2021 with the label known, dated before the block's
   cut-off. `app`: only the app's joined trades before the cut-off.
6. **Models (4).** As R209 L exactly: `lr` (standardised, C = 0.05), `hgb` (150 trees, lr 0.05, 15 leaves, min leaf 80;
   20 for `app` training; L2 1.0; no early stop), `nn` = R197's ResMLP (`r197nn.ResMLP`, d -> 48 -> 48 + skip -> 1),
   seeds 0, 1, 2, L2 1e-2, Adam 1e-3, batch 256, <= 60 epochs, patience 10 on the AUC of the last 15% of training days
   (after a 5-day gap), seeds averaged; `ens` = mean of the three ranks against each model's own training scores.
7. **Blocks and folds.** T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026. Cut-off = the 5th
   trading day before the block's first day (days of the raw dataset); training rows strictly before it.
8. **Out-of-fold threshold.** As R209: the training-span app trades in 3 consecutive day groups, each scored by the same
   recipe trained outside it (+/- 5 trading days); their out-of-fold scores and 2x nets choose the cut.
9. **Uses (2).** `skip`: first q in 0.10, 0.15, ..., 0.60 whose kept training trades (plus every unscored one) win >=
   max(training baseline's win, 60%) at 2x, else the best training win rate (flag `train_target_missed`); block trades
   below the cut skipped (no re-walk). A row keeping > 95% of a block's trades is flagged `no_filtering` (cannot pass).
   `size`: 2 lots, 1 lot below the out-of-fold 1/3 quantile; compared with the baseline at the same average lots in the
   block; per-lot win rate = the lower of the two lots' win rates; lots scale the 1-lot 2x net linearly on both sides
   (flat brokerage not halved, larger-order slippage not modelled; stated limit).
10. **Variants.** 5 labels x 2 training sets x 4 models x 2 uses = 80 rows, plus the two named R200 rows below = 82 in
    `L/registry.csv`. Columns as R209 L: per block trades, per-lot win and net at 2x and 1x, the baseline beside it,
    pooled net per lot, PF, max drawdown, payoff, breakeven win, paired one-sided day sign-flip p (row minus baseline at the
    same lots, 2x, `robust.sign_flip_p`), `goal` (every block: win >= max(baseline's, 60%) and net > baseline's). The BH
    across families is done at the end (PREREG); a family-only q is reported.
11. **Named R200 rows (R200's R72 finalist #1, re-checked here).** `L_R200_E_rank_tb10_tb20_y15_size3`: R200's recipe
    unchanged (`r200run` SPECS K_M2_tb10_new, H_M2_tb20_new, G_M2_y15_new: R199's M2 ResMLP with its own l2 grid and inner
    validation, R200's labels tb10 / tb20 / y15 on the ATM, R200's "new" inputs, rank average of each member's percentile
    within its own training scores; 1 lot below 1/3 of the training percentiles, else 2), trained per block on all raw rows
    before the block's cut-off. Scored on (a) the app's R72 trades under the app exit at 2x (registry row, goal-eligible,
    vs the baseline at the same average lots; unjoined trades at 2 lots), and (b) `..._h15raw`: R200's own test, every raw
    R72 break in the block under the 15-minute hold (ATM `ret15`, 2x) against all raw breaks at the same average lots, money
    = sum over overlapping breaks (a ranking test, not an account), day t and sign-flip p. (b) is reported beside the
    registry, not goal-eligible (it is not the app's trade list). T2 (trained before late Dec 2025) is close to R200's own
    2026 holdout read; T1 and T3 are new walk-forward blocks for it.
12. **Neighbours.** Skip: each block's chosen q moved -0.05 and +0.05. Size: cut at the 1/4 and 5/12 quantiles. Both must
    meet the goal. The R200 rows' neighbours: the 1/4 and 5/12 cuts of its training percentiles.
13. **AUC.** Per recipe (label x training set x model), pooled over the three blocks, on the joined block trades: AUC on its
    own label and on the app's 2x outcome, with a 95% day-cluster bootstrap CI (2,000 draws). The R200 recipe also on its
    raw-row labels.
14. **Guards (`L/test_r211l.py`).** Fold leak (no training row on or after the cut-off); permuting a block's labels leaves
    its predictions unchanged; the threshold reads training rows only; the join; the R200 rows' training mask.
15. **The eight standard tests** for any row meeting the goal: costs (1x / 2x reported), walk-forward blocks, Monte Carlo
    of drawdown (`robust`), the paired permutation test, BH and neighbours, look-ahead (R200's features were scramble-tested
    by R200; the fold-leak tests here), survivorship (the app's own trade list, every index), and paper / shadow before live.
    A fail is reported as a fail.
