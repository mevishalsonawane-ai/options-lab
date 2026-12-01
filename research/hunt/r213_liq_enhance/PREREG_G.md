# R213 Amendment G (1 Dec 2026, family G: entry gates as rules on the app's Liquidity 15+5 trades; written before any block or variant number)

What PREREG.md leaves open for family G, fixed now. Nothing here changes after a result. The design mirrors R211 Amendment
G (R72) and R209 G (R51), adapted to Liquidity 15+5. Signal source: the index (Liquidity's sweep / reclaim of a liquidity
pool on the index's 15- and 5-minute bars; FINNIFTY's books are 5 and 30). Only the option is bought.

## Before this amendment
- Seen so far: the app's Liquidity trade count (1,296, equal to R202's; trades by index and book: BANKNIFTY 5 / 15 = 370 /
  119, FINNIFTY 5 / 30 = 322 / 51, MIDCPNIFTY 5 / 15 = 313 / 121; the app trades only these three indices), the fields of
  one walked trade, and feature ranges of the 1,299 raw signals on those three indices from 20 Nov 2024 WITHOUT outcomes
  (to set the grids: break_atr median 0.44 (q20 0.15, q80 1.08); sweep_atr median 0.76 (0.34 - 1.69); opp_wick median
  0.13, q80 0.32; breadth5 1 - 5, mostly 1; breadth15 1 - 5; VIX 9 - 27, median 13.7; dte 1 - 43 trading days (all
  monthly expiries); ret5_dir median 0.0009; ret15_dir 0.0018; ret60_dir 0.0028; signal minute 5 - 285).
  R212's printed Liquidity 2x total (Rs 1,43,311, 1 lot, levels at SLIP2) was in its log; no block figure, no win rate,
  no feature-by-outcome number was computed. Other R213 families' files were not read. R211 G's summary (one weak goal
  row on f_ret5, R195 wick < 35% failing on R72) and R200's Liquidity summary (break_atr, the move in the trade's
  direction and a low opposing wick ranked app-exit outcomes on 2021 - 2025) were read.

## Rows and the baseline
- Rows: R202's Liquidity trades rebuilt by `G/r213gdata.py walk` (R202's code line for line: R186's engine, the app's walk,
  every book and index the app runs, exit V4 / V5 = breakeven at +10% or +Rs 1,000 a lot, 1 lot), checked trade by trade
  (und, day, er, side, net) against `r202/trades.json`.
- **2x (primary) = R186's SLIP2 with the breakeven / lock levels built at SLIP2** (engine.SLIP set before pricing), the same
  walked trades repriced (no re-walk); asserted equal to R212's Rs 1,43,311. 2 lots: the same at 2 whole lots (qty, charges,
  brokerage per order, the 2-lot slippage bucket, rupee levels x 2; `net2_2`). Secondary 2x: ticks doubled, bps unchanged
  (`net2t`). 1x reported.
- Features (`G/r213gdata.py feats`): R199's Liquidity signal table (all 10 books on the five indices, R199's causal features,
  scramble-tested by R199), R200's row features (sweep_atr, target_atr, no_target) and pool facts (level_age,
  level_known_age, level_tests, zone_width_atr) rebuilt on the whole window from the index minutes, cross counts
  (liq_prior_same / opp: other indices' signals closed by this close; liq_same30 / opp30: any other signal closed in the last
  30 minutes; r72_same30 / opp30: R72 raw breaks in the last 30 minutes), vix_regime (VIX / median of the previous 20
  sessions' closes), and the app's own Liquidity trades earlier today (nliq_same_today, nliq_all_today; entry strictly
  earlier). Join on (und, day, book minutes, entry row, side). A missing feature is TAKEN. A gate removes a trade from the
  list; nothing else changes (no re-walk): a skipped signal keeps its place and its side, as the app's gates do.

## Blocks, folds and the goal
- T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026; pre-T1 (20 Nov 2024 - 31 Mar 2025) reported.
  Training rows for a block: trades from 20 Nov 2024 dated before the 5th-last trading day before the block's first day
  (expanding).
- Win = 2x net > 0 at the row's lots. Goal (PREREG): every block, win >= max(baseline's win there, 50%) and net >
  baseline's net, at 2x, 1 lot (primary); the same at 2 lots reported as `goal_2l` (vs the baseline at 2 lots).
- Pooled T1 - T3 at 2x: trades, win, net, PF, max drawdown of day P&L, worst month, payoff, breakeven win; 1x and ticks-only
  nets; 2-lot net. Paired test: day P&L (variant - baseline) at 2x over every T1 - T3 day with a baseline trade,
  `robust.sign_flip_p` (10,000 flips, seed 2, one-sided), at 1 lot (primary) and 2 lots. Family BH q for reference;
  PREREG's BH across families at the end. Monte Carlo (`robust.mc_days`) of the max drawdown for the baseline and the top 20.
- "Raises win rate a lot while keeping net" (reported, not a pass): pooled T1 - T3 win >= baseline + 5 points and pooled
  2x net >= baseline's.

## Singles
- Quantile gates (thresholds per block from its training rows only): keep `>= q` or `<= q` for q in {q20, q33, q50, q67,
  q80}. 45 features: break_atr, sweep_atr, opp_wick, body_share, ret5_dir, ret15_dir, ret60_dir, day_range, gap_dir,
  prev_range, dist_high, dist_low, vix, vix_chg, vix_regime, atm_iv, atm_iv_chg, strad_vs_0920, fk_park30, fk_semi30,
  oi_chg15_own, oi_chg15_opp, oi_chg30_own, oi_chg30_opp, pcr3, opt_vol5_lots, minute_of_day, dte, book_atr_pct,
  subbar_gap, level_age, level_known_age, level_tests, zone_width_atr, target_atr, liq_prior_same, liq_prior_opp,
  liq_same30, liq_opp30, r72_same30, r72_opp30, other_book_same_side, breadth15, nliq_same_today, nliq_all_today.
  450 rows. Neighbour axis: the quantile.
- Fixed gates (neighbour axis = the threshold list):
  - VIX: keep < {12, 13, 14, 15, 16, 18, 20}; keep >= {11, 12, 13, 14, 15, 16}. 13 rows.
  - VIX change today: keep <= {-0.02, 0, 0.02, 0.05}; keep >= {-0.05, -0.02, 0, 0.02}. 8 rows.
  - time of day (entry row er): keep <= {5, 15, 30, 60, 120, 240}; keep >= {10, 30, 60, 120, 180}. 11 rows.
  - DTE (trading days): keep <= {2, 3, 5, 7, 10}; keep >= {2, 3, 5, 7, 10}. 10 rows.
  - breadth (distinct indices with a same-side Liquidity signal, itself included): breadth5 >= {2, 3, 4}, <= {1, 2};
    breadth15 the same. 10 rows.
  - opposing wick: keep < {0.2, 0.35, 0.5, 0.65} (0.35 = R195 / the app's shadow filter). 4 rows.
  - reclaim strength (break_atr, the close past the level in the book's ATR): keep >= {0.1, 0.2, 0.3, 0.5, 0.8, 1.0};
    keep <= {0.5, 1.0, 1.5, 2.0}. 10 rows.
  - sweep depth (sweep_atr): keep >= {0.2, 0.4, 0.6, 1.0}; keep <= {0.5, 1.0, 1.5, 2.0, 3.0}. 9 rows.
  - index return in the trade's direction: ret5_dir >= {0, 0.0005, 0.001}; ret15_dir >= {0, 0.001, 0.002}; ret60_dir >=
    {0.001, 0.002, 0.004}. 9 rows.
  - the day's signal count so far: nliq_same_today <= {0, 1, 2}; nliq_all_today <= {0, 1, 2, 4, 6}; liq_prior_same <=
    {0, 1, 2, 4}. 12 rows.
  - gap in the trade's direction: keep >= {-0.002, 0, 0.002}; keep <= {0, 0.002, 0.005}. 6 rows.
  - prior-day range: keep >= {0.008, 0.01, 0.012}; keep <= {0.01, 0.012, 0.015}. 6 rows.
  - no neighbours: htf_agree = +1 only; htf_agree >= 0; subbar_against_first = 1; index only (3) / drop (3); book only
    (6) / drop (6); calls only / puts only; 5-minute books only / 15- and 30-minute books only. 25 rows.
- 583 singles in all, each scored on T1 - T3 with each block's own thresholds.

## Pairs and walk-forward picks (per-block choice, as R211 G)
- Per block, on its training rows only: singles keeping >= 30% of the training trades, ranked by (training goal met,
  training 2x net); the best 8 (one per feature); their 28 pairs ranked by training 2x net (a pair keeping < 30% ranks
  last). Rows `S-WF-k` (k = 1..8) and `P-WF-k` (k = 1..28); neighbours ranks k +- 1. `P-FIX`: pairs of singles in the
  best 8 of all three blocks, each single moved one step on its own axis as neighbours.

## Outputs and tests
- `G/registry.csv` (every row), `G/results.json`, `G/recipes.json`, `G/summary.md`.
- `G/test_r213g.py`: the join and app counts; the folds' embargo; the keep rule (missing taken); thresholds and best-8
  unchanged when a block's labels or every row from the cut-off are scrambled; the look-ahead scramble
  (`robust.scramble_guard`) of a gate decision, of `app_counts`, `cross_counts` and the R200 row features.
- A fail is reported as a fail. A pass leads at most to a logged-only shadow switch (no locked data is left).

## Addendum: Goal 65 (1 Dec 2026, PREREG Amendment B; written after the 620-row search had run)
- Seen before this addendum: the whole 620-row registry at the original goal (no goal row; the baseline per block, T1 51.2%,
  T2 42.3%, T3 47.5%; the best T2 win rates about 51%; no row near 65% in T2 was looked for or computed). The original goal
  and selection stay as written and are reported unchanged.
- Goal 65 (reported beside it): win >= 65% per lot at 2x in EVERY block and net > 0 in every block; ranked by pooled net.
  Reported with payoff, breakeven win, max DD, paired p (1 lot) and the trades kept per block. If none reaches it: the row
  with the highest minimum block win rate among rows with net > 0 in every block.
- Added variants (counted in the same registry and family BH), chosen on training rows only, aimed at win rate: per block,
  singles keeping >= 10% of the training trades with training 2x net > 0, ranked by training win rate (then net), best 8
  (one per feature) -> rows `S65-WF-k` (k = 1..8); their 28 pairs keeping >= 10% (ranked by training win rate; a pair below
  10% or with net <= 0 ranks last) -> rows `P65-WF-k` (k = 1..28). Neighbours k +- 1. 36 rows; 656 in all.
- A Goal-65 row is never called a pass on the win rate alone (BH, neighbours, walk-forward, unseen years still apply).
