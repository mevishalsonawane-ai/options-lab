# R211 Amendment G (1 Dec 2026, family G: entry gates as rules on the app's R72 trades; written before any block or variant number)

What PREREG.md leaves open for family G, fixed now. Nothing here changes after a result. The design mirrors R209
Amendment G (R51), adapted to R72. Signal source: the index (R72's breadth Donchian-20 break on the index's 5-minute
bars, M = 4 of the five indices). Only the option is bought.

## Before this amendment
- Seen so far: the app's R72 trade count (2,315, equal to R202's, und / day / 1x net matched trade by trade, no total
  printed), the join (2,315 of 2,315 rows joined to the rebuilt candidate table; chain features for 1,776; R199 has no
  BANKNIFTY rows), the parity of the recomputed index features with R199's (8,009 common rows, max abs diff 0 on all 18),
  and feature ranges without outcomes (to set the grids: f_breadth5 / f_breadth15 take only 4 or 5 on R72 trades; f_wick
  median 0.115; f_brk_atr median 0.87; ch_atr median 3.8, IQR 2.9 - 4.9; n72_same_today 0 - 3; n72_all_today 0 - 18;
  er_sig 5 - 355, a quarter at 5). No net, no win rate, no block figure and no feature-by-outcome number was computed.
- Other R211 families' files were not read.

## Rows and the baseline
- Rows: R202's R72 trades, rebuilt by `G/r211gdata.py walk` (R202's code line for line: R186's engine, the app's walk,
  the R151 R72 picker after the walk, 1-ITM, V5 L500 lock, 1 lot), checked against `r202/trades.json` trade by trade.
- **2x (primary) = R186's engine at SLIP2** (twice the bps and the half-spread ticks; charges unchanged; the breakeven /
  L500 levels built at that SLIP, R209 Amendment C's primary): the same walked trades repriced (no re-walk). Secondary
  2x = ticks doubled, bps unchanged (`net2t`, `goal_tk`), reported beside it. Goal, paired test and BH use the primary.
- Features (`G/r211gdata.py feats`): every raw R72 candidate on all five indices (R199's `breaks` with BANKNIFTY added;
  R199 left it out, the app trades it), R199's index-level features recomputed by R199's own `row_features` (parity
  above), R199's chain features merged where R199 has the row (BANKNIFTY none: its chain gates take every BANKNIFTY
  trade), R200's R72 nf_* built by R200's pure `build_new_features` on the whole window (raw candidates = all five
  indices), R200's r51feat bar features at the signal bar (bar of day = er_sig // 5 - 1), and the app's own R72 trades
  earlier today (`n72_same_today` same index, `n72_all_today` any index; entry row strictly earlier). BANKNIFTY's expiry
  days are FINNIFTY's (both monthly, the same day, since Nov 2024).
- Join on (und, day, er_sig = R199's `er`, side). A missing feature is TAKEN. A gate removes a trade from the list;
  nothing else changes (no re-walk): a skipped break keeps its place, holds its side and counts in the day caps, exactly
  as the app's picker's skips do.

## Blocks, folds and the goal (as R209 G)
- T1 = 1 Apr - 31 Dec 2025, T2 = 1 Jan - 30 Jun 2026, T3 = 1 Jul - 13 Nov 2026. Training rows for a block: trades from
  20 Nov 2024 dated before the 5th-last trading day before the block's first day (expanding).
- Win = 2x net > 0 (1 lot). Goal: every block, win >= max(baseline's win there, 60%) and net > baseline's net, at 2x.
- Pooled T1 - T3 at 2x: trades, win, net, PF, max drawdown of day P&L, worst month, payoff, breakeven win; 1x and
  ticks-only 2x nets. Paired test: day P&L (variant - baseline) at 2x over every T1 - T3 day with a baseline trade,
  `robust.sign_flip_p` (10,000 flips, seed 2, one-sided). Family BH q for reference; PREREG's BH across families at the end.
- Monte Carlo (`robust.mc_days`, 10,000) of the max drawdown for the baseline and the top 20 goal rows.

## Singles
- Quantile gates (thresholds re-read per block from that block's training rows only): keep `>= q` or `<= q` for q in
  {q20, q33, q50, q67, q80}. 53 features: f_brk_atr, f_wick, f_body, f_ret5, f_ret15, f_ret60, f_day_range, f_gap,
  f_prev_range, f_dist_high, f_dist_low, f_vix, f_vix_chg, f_atm_iv, f_iv_chg_0920, f_str_0920, f_fk_park, f_fk_semi,
  f_oi_own_chg15, f_oi_own_chg30, f_oi_opp_chg15, f_oi_opp_chg30, f_pcr3, f_opt_vol5, f_minute, f_dte, n_same_today,
  n_opp_today, since_same, ch_atr, twap_dist, open_dist, lead_others, rel_ret15, nifty_ret15, pick, nf_er_day,
  nf_trend_share, nf_rv30, nf_lead_bn5, nf_lead_nf5, nf_lag_bn, nf_xret5, nf_nbrk_idx, nf_nbrk_opp, nf_nbrk_all,
  nf_since_last, nf_iv_pct20, nf_vix_pct20, nf_prem_proxy, nf_brk_breadth, n72_same_today, n72_all_today.
  530 rows. (Breadth is not a quantile gate: it takes only 4 or 5.) Neighbour axis: the quantile.
- Fixed gates (neighbour axis = the threshold list):
  - VIX: keep < {12, 13, 14, 15, 16, 18, 20}; keep >= {11, 12, 13, 14, 15, 16}. 13 rows.
  - index: only one (5); drop one (5). Side: calls only, puts only. 12 rows, no neighbours.
  - time of day (er_sig): keep <= {5, 15, 30, 60, 120, 240}; keep >= {10, 30, 60, 120, 180}. 11 rows.
  - DTE: keep <= {1, 2, 3, 5, 7}; keep >= {2, 3, 5, 7}; monthly only / weekly only (no neighbours). 11 rows.
  - breadth (R72's own vote count f_breadth5, R51-style f_breadth15 over the last 3 bars): each keep = 5 (all five
    broke) or keep = 4; both = 5. 5 rows, no neighbours.
  - opposing wick (f_wick): keep < {0.2, 0.35, 0.5, 0.65} (0.35 = R195 / the app's shadow filter). 4 rows.
  - break strength (f_brk_atr): keep >= {0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.2}. 7 rows.
  - channel width / ATR (ch_atr): keep >= {2.5, 3, 3.5, 4, 4.5}; keep <= {3.5, 4, 4.5, 5, 6}. 10 rows.
  - the day's break count so far: n72_same_today <= {0, 1, 2}; n72_all_today <= {0, 2, 4, 6, 8}; n_same_today (the
    index's earlier Donchian breaks) <= {0, 1, 2, 3}. 12 rows.
  - gap (f_gap, in the trade's direction): keep >= {-0.002, 0, 0.002}; keep <= {0, 0.002, 0.005}. 6 rows.
  - prior-day range (f_prev_range): keep >= {0.008, 0.01, 0.012}; keep <= {0.01, 0.012, 0.015}. 6 rows.
- 627 singles in all, each scored on T1 - T3 with each block's own thresholds.

## Pairs (per-block choice, as R209 G)
- Per block, on its training rows only: singles keeping >= 30% of the training trades, ranked by (training goal met,
  training 2x net); the best 8 (one per feature); their 28 pairs ranked by training 2x net (a pair keeping < 30% ranks
  last). Rows `S-WF-k` (k = 1..8) and `P-WF-k` (k = 1..28); neighbours ranks k +- 1. `P-FIX`: pairs of singles in the
  best 8 of all three blocks, with each single moved one step on its own axis as neighbours.
- Choices per block in `G/recipes.json`.

## Outputs and tests
- `G/registry.csv` (every row), `G/results.json` (top 20 goal rows by pooled 2x net, neighbours, p, family q, MC DD),
  `G/recipes.json`, `G/summary.md`.
- `G/test_r211g.py`: the join; the app-count and bar-of-day features; the folds' embargo; the keep rule; threshold and
  best-8 choice unchanged when a block's labels or every row from the cut-off are scrambled; the look-ahead scramble
  (`robust.scramble_guard`) of a gate decision, of `app_counts` and of R200's r51feat / R199 features.
- A fail is reported as a fail. A pass leads at most to a logged-only shadow switch (no locked data is left).
