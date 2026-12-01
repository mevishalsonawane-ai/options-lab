# R213 Amendment L (1 Dec 2026, family L: learned scores and the neural network on Liquidity 15+5; written before any variant's number)

Mirrors R211's Amendment L (`research/hunt/r211_r72_enhance/PREREG_L.md`) adapted to Liquidity 15+5, with two fixes asked
for this time: (a) every 2x label and net is built with the breakeven / lock levels at SLIP2 (R211 C step 0 found R211 L
priced its 2x with the levels at 1x; not repeated here), and (b) whole lots only (1 or 2), each priced at the k-lot
quantity (R211 W's method). Code: `L/r213lfeat.py` (features), `L/r213lbase.py` (whole-lot 2x / 1x pricing),
`L/r213lstudy.py` (fits, registry), `L/test_r213l.py` (guards). Caches in `~/.cache/iraalgo/r213/L/` (outside git).
Signal source: the index (Liquidity 15+5's sweep / reclaim on the index's 5-, 15- and 30-minute bars); only the option is
bought; option-chain columns (OI change, PCR, IV) are context only.

## Seen before this amendment (data checks only; no variant number computed)
- R212's Liquidity totals at the primary 2x, 1 lot every trade Rs 1,43,311 and 2 lots every trade Rs 3,34,096 (1,296
  trades, 20 Nov 2024 - 13 Nov 2026, all blocks together); R198's 2x with 1x levels Rs 1,83,484.
- R200's Liquidity finalists (`r200_overnight/liq/finalists.json`, summary.md) and R211 L's summary (no goal row on R72;
  sizing beat the same-lots net, skip never did; ResMLP not the best scorer).
- R199's Liquidity dataset: 3,937 raw signals (2 Aug 2021 - 13 Nov 2026), 10 books on 5 indices; app29 / x1 / ret15 known
  on every row, R198's app exit from 21 Nov 2024. The app's 1,296 Liquidity trades are on BANKNIFTY (489), MIDCPNIFTY (434)
  and FINNIFTY (373) only; joined on (und, day, entry row, side) 1,359 rows for 1,296 trades (two books can share an entry
  minute, so the book is part of the key: R186's unit key carries it); 98.7% of the joined trades buy the dataset's 1-ITM
  strike. No label rate, AUC, model score or block number was looked at.

## The plan, fixed now
1. **Baseline (whole lots).** R202's 1,296 trades (R186's engine, V4 / V5 "LBE"), priced by `r186engine.price(lots=k)`
   for k = 1, 2 at SLIP2 with `engine.SLIP = SLIP2` (levels at SLIP2) and at SLIP1. Parity asserted: k = 1 at SLIP1 = R202's
   nets; k = 1, 2 at SLIP2 = R212's `today_lots.npz` (Rs 1,43,311 / 3,34,096). Reported per block (pre-T1, T1, T2, T3) at
   1 lot first. No re-walk at 2 lots (the convention of R211 G / C / W / R212).
2. **Join.** App trades to R199's rows on (und, day, entry row, side, book) with book = R186's unit book (5 / 15 / 30) mapped
   to BN5 / BN15, MID5 / MID15, FIN5 / FIN30. A trade that does not join has no score: taken (skip) and at 2 lots (size).
3. **Features.** R200's F1 design: R199's 37 Liquidity features, R200's 13 causal new features (`r200feat.NEW_ALL`:
   sweep depth, target room, level age / tests / zone, other indices' prior signals, recent R72 breaks, VIX regime), the five
   index one-hots and side. The new features on every row to 13 Nov 2026 are built once by R200's own holdout path
   (`r200holdout.holdout_frame`), parity against R200's cached pre-2026 features reported. (The OI-at-level set F7 is not
   used: R200 found it adds nothing, t 1.96 alone, and it needs the 2026 option minutes per row.)
4. **Labels (5), every 2x level at the 2x convention it fills at.**
   - `app`: the app's exit (R186's engine, V4 / V5) at the primary 2x with the levels at SLIP2, net > 0. App trades: their
     own k = 1 net. Raw rows: every app candidate of the window priced the same way (`cands2x.parquet`), joined on the same
     key; known only for the app's three indices' books from 20 Nov 2024 (NaN elsewhere: not used for fitting).
   - `r15` / `r30`: the 1-ITM option's 15 / 30-minute return net of 2x cost > 0 (`ret15_itm1` / `ret30_itm1`, ATM where the
     1-ITM is missing). No stop levels involved.
   - `barrier`: R29's X1 barrier (`x1_net_2x`, ATM) > 0. Its stop and lock levels are set from the 2x fill and the 2x tick
     multiplier inside the same call (R196's `x1`), so they are 2x levels.
   - `own`: Liquidity's own exits as R196 ported them (`app29_net_2x`, ATM: the -15% stop, index stop, next-level target,
     failed-break exit, 20-minute time stop, breakeven at +10% / +Rs 1,000), known from 2021. Its breakeven level is built
     from the 2x fill and the 2x tick multiplier in the same call (R196's `app`, `be_price(entry, qty, cost, ticks)`): a 2x
     level. Stated limit: R196's 2x doubles the half-spread ticks only (R186's SLIP2 also moves 0.9995 -> 0.999 / 0.998).
5. **Training sets (2).** `raw`: every R199 raw signal (all 10 books, 5 indices) from Aug 2021 with the label known, dated
   before the block's cut-off. `app`: the app's joined trades before the cut-off (label `app` = the trade's own k = 1
   primary 2x net > 0).
6. **Models (4).** As R211 L exactly: `lr` (standardised, C = 0.05), `hgb` (150 trees, lr 0.05, 15 leaves, min leaf 80; 20
   for `app` training; L2 1.0; no early stop), `nn` = R197's ResMLP (`r197nn.ResMLP`, seeds 0, 1, 2, L2 1e-2, Adam 1e-3,
   batch 256, <= 60 epochs, patience 10 on the AUC of the last 15% of training days after a 5-day gap, seeds averaged),
   `ens` = mean of the three ranks against each model's own training scores. Missing feature values: training-median fill
   (medians from the training rows only).
7. **Blocks and folds.** T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026. Cut-off = the 5th
   trading day before the block's first day; training rows strictly before it. Pre-T1 (20 Nov 2024 - 31 Mar 2025): the
   baseline only (no model can be trained on app trades before it).
8. **Out-of-fold threshold.** The training-span app trades in 3 consecutive day groups, each scored by the same recipe
   trained outside it (+/- 5 trading days); their out-of-fold scores and k = 1 primary 2x nets choose the cut.
9. **Uses (2), whole lots.**
   - `skip` (1 lot): first q in 0.10, 0.15, ..., 0.60 whose kept training trades (plus every unscored one) win >=
     max(training baseline's win, 50%) at 2x, else the q with the best training win (flag `train_target_missed`). Block
     trades below the cut are skipped (no re-walk: the skipped trade keeps its place). > 95% kept in a block: `no_filtering`
     (cannot pass). Compared with the baseline at 1 lot.
   - `size`: 2 lots, 1 lot below the out-of-fold 1/3 quantile; every trade's net is its own whole-lot price (k = 2 net for a
     2-lot trade, k = 1 net for a 1-lot trade). Compared with three baselines at whole lots: (i) 1 lot every trade, (ii) 2
     lots every trade, (iii) the same count of 2-lot trades in the block placed at random (exact expectation: each trade
     (1 - pi) x its 1-lot net + pi x its 2-lot net, pi = the block's 2-lot share; plus 1,000 random draws for the row's
     percentile). The goal and the paired test use (iii), the same-lots baseline. Per-lot win of a size row = the lower of
     (all trades' win at their lots, the 2-lot trades' win).
10. **Goal (PREREG).** Every block T1, T2, T3 at the primary 2x: win >= the baseline's (1 lot) and >= 50%, and net > the
    same-lots baseline's net. Also flagged: `win_up_net_kept` (every block win >= baseline + 3 points and net >= 95% of the
    same-lots baseline's).
11. **Variants.** 5 labels x 2 training sets x 4 models x 2 uses = 80 rows, plus R200's three Liquidity finalists as named
    size rows = 83 in `L/registry.csv`. Columns: per block trades, per-lot win and net at 2x and 1x, the baselines beside
    them, payoff, breakeven win, pooled net and net per lot, PF, max drawdown (row and same-lots baseline), paired one-sided
    day sign-flip p (`robust.sign_flip_p`, row minus same-lots baseline, every T1 - T3 day with a baseline trade), `goal`.
    A family-only BH q is reported; the joint BH is done at the end (PREREG).
12. **R200's finalists (named rows, re-checked honestly).** `SC_lr_c001_app29_pos_F0_size`, `SC_hgb_app29_pos_F2_size`,
    `SC_lr_app29_pos_F0_size`: R200's recipe unchanged (`r200run.FIT[model]`, its feature set, label app29_pos, its inner
    grids), trained per block on every raw row before the block's cut-off; 1 lot below the 1/3 quantile of the training
    scores, else 2. Scored (a) on the app's trades at whole lots (registry rows, goal-eligible) and (b) on R200's own raw
    test per block (every raw row of the block, app29 2x, sized vs all rows at the same average lots, a ranking test, not
    an account; reported only). Neighbours: the 1/4 and 5/12 cuts. T2 / T3 overlap R200's own 2026 holdout read.
13. **Neighbours.** Skip: each block's chosen q -0.05 and +0.05. Size: cut at the 1/4 and 5/12 quantiles. Both must meet
    the goal for a finalist.
14. **AUC.** Per recipe (label x training set x model), pooled over T1 - T3 on the joined block trades: AUC on its own label
    and on the app's primary 2x outcome, with a 95% day-cluster bootstrap CI (2,000 draws).
15. **Guards (`L/test_r213l.py`).** Fold leak (no training row on or after the cut-off); permuting a block's labels leaves
    its predictions unchanged; the threshold reads training rows only; the join is one-to-one; whole-lot pricing (a
    2-lot trade uses the k = 2 net, the random baseline's expectation equals the mean of draws); the R200 rows' training
    mask.
16. **The eight standard tests** for any row meeting the goal: costs (1x / 2x), walk-forward blocks, Monte Carlo of
    drawdown (`robust.mc_days`), the paired permutation test, BH and neighbours, look-ahead (R200's features were
    scramble-tested by R200; the fold-leak tests here), survivorship (the app's own trade list, every index it trades),
    paper / shadow before live. Unseen 2021 - 24 pricing is family U's. A fail is reported as a fail.

## Addendum B (1 Dec 2026, PREREG Amendment B "Goal 65"; written after the 83 rows above were computed, before any row below)
Seen before this addendum: the whole 83-row registry. No row met the original goal; per-lot win rates of every row were at
most ~55% in any block, and T2's best skip row won 45.5% (baseline 42.3%). Baseline 2x 1 lot: T1 51.2%, T2 42.3%, T3 47.5%.
So a 65% row is not expected from these scores; the scan below is run to report that honestly.
1. **Goal 65** flagged on every row: per-lot win >= 65% at 2x in every block T1 / T2 / T3 and net > 0 in every block; ranked
   by pooled net per lot. If none, the row with the highest min-block win among rows with net > 0 in every block is reported.
   The original goal stays as written.
2. **Stricter skip rows** (1 lot), for each of the 40 recipes (5 labels x 2 training sets x 4 models):
   - `skip65`: q chosen on training rows only (out-of-fold scores of the training app trades, as item 8) from 0.10, 0.15, ...,
     0.70: the first q whose kept training trades win >= 65% with net > 0; else the q with the best training win among those
     with training net > 0 (flag `met_on_train` false). Neighbours: q -/+ 0.05.
   - `keep50`, `keep40`, `keep30`: keep only the top 50% / 40% / 30% of each block's training out-of-fold score quantile
     (q = 0.50 / 0.60 / 0.70, a fixed cut, no outcome read). Neighbours: q -/+ 0.05.
   160 rows added (243 in all), every one in `L/registry.csv` and the family BH. Same scorer, same paired test vs the
   1-lot baseline, same 2x (levels at SLIP2).
