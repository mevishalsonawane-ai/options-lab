# R213 family G: entry gates on the app's Liquidity 15+5 trades: FAIL (1 Dec 2026)
Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_G.md (with the Goal 65 addendum).
- Rows: R202's 1,296 Liquidity trades rebuilt and matched (BANKNIFTY 5/15, FINNIFTY 5/30, MIDCPNIFTY 5/15); 2x = R186 SLIP2 with
  levels at SLIP2 (1-lot total Rs 1,43,311 = R212); 2 whole lots priced at the 2-lot quantity.
- Baseline 2x, T1-T3: 1,072 trades, 47.5%, Rs 1,24,347 (T1 471 / 51.2% / 85,726; T2 338 / 42.3% / -3,036; T3 263 / 47.5% / 41,657);
  payoff 1.37, breakeven win 42.2%, DD Rs 66,469. Pre-T1 224 / 50.4% / 18,963.
- 656 variants; 0 meet the original goal (T2's 42.3% baseline: no row reaching 50% there keeps net in T1 / T3); min family q 0.62.
- Goal 65: 0 rows. Highest win with net > 0 in every block: option volume (5 min) >= q67: 204 trades, 57.8%
  (56.5 / 57.1 / 60.7%), Rs 1,09,493 (below the baseline), p 0.60.
- Leads for C: prior-day range <= median (597 trades, 49.9%, Rs 2,10,800, DD Rs 17,005, p 0.022; fails T3 win); fk_semi30 >= median;
  R195 wick < 35% (896, 48.8%, Rs 1,66,507, p 0.007; fails T2 / T3 win); option volume >= q67 for win rate.
- Tests: G/test_r213g.py (15 pass).
