# R211 family G: entry gates on the app's R72 trades: FAIL (1 Dec 2026)

Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_G.md.

- Rows: R202's 2,315 R72 trades rebuilt and matched trade by trade; 2x = R186's SLIP2 (primary) and ticks-only.
- 663 variants: 530 quantile gates (53 features, thresholds from training rows only), 97 fixed gates (VIX, time, DTE,
  wick incl. R195's 35%, break strength, channel/ATR, breadth 4-5 of 5, day's break counts, gap, prior-day range, index,
  side), 8 walk-forward singles, 28 walk-forward pairs.
- Baseline 2x, T1-T3: 1,819 trades, 65.4%, Rs 3,34,454 (T1 764 / 67.0% / 1,61,377; T2 662 / 65.0% / 40,357;
  T3 393 / 63.1% / 1,32,720); max DD Rs 49,299.
- One goal row: Q:f_ret5:ge:q20 (skip the bottom 20% of the 5-minute index return in the trade's direction):
  1,496 trades, 68.5%, Rs 3,80,858 (+46,404); per block 72.2 / 66.2 / 66.4%; p 0.073, family q 1.0; neighbours fail
  (q33 loses T1). A lead for family C only.
- Walk-forward picks raise the win rate to 71-72% but lose T1 net (p ~0.6). R195 wick < 35% fails on T3 net.
- Verdict: FAIL, no finalist. Tests: G/test_r211g.py (13 pass).
