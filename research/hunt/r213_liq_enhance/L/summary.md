# R213 family L: learned scores incl. R197's ResMLP on Liquidity 15+5: FAIL (1 Dec 2026)
Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_L.md (+ Addendum B, Goal 65,
written after the first 83 rows, stating so).
- Baseline whole lots, 2x with levels at SLIP2 (R186 engine at the k-lot quantity): 1 lot Rs 1,43,311, 2 lots Rs 3,34,096 over 1,296
  trades (= R212). T1-T3: 1,072 trades, 47.5%, Rs 1,24,347 (51.2 / 42.3 / 47.5%); DD Rs 66,469; payoff 1.37, breakeven 42.2%.
- 243 variants (80 base: 5 labels x 2 training sets x 4 models x 2 uses; 3 R200 finalists; 160 Goal-65 strict / top-50/40/30% skips).
- Original goal: 0 rows (no row reaches 50% in T2). Best skip L_skip_lr_r15_app: Rs 1,72,829, p 0.0001, q 0.008, but no_filtering in
  T1 and neighbours fail.
- Sizing (2/1 lots): best L_size_nn_r15_app (ResMLP) Rs 3,43,999 vs Rs 2,41,086 for random placement of the same 2-lot count
  (100th pct, p 0.0006, q 0.017; neighbours pass); vs 2 lots every trade p 0.022. Per-lot win unchanged, so no goal pass.
- R200 finalists on the app's trades: beat the same-lots baseline (lr_c001 p 0.015, q 0.068) but vs 2 lots every trade p 0.21.
- AUC on the app's 2x outcome (1,053 trades): ens own-exit raw 0.599 [0.565, 0.638]; R200 lr_c001 0.598; ResMLP 0.50-0.58.
- Goal 65: 0 rows. Highest minimum win with net > 0 in every block: L_keep30_ens_own_raw (top 30% of scores): 115 / 113 / 64 trades,
  57.4 / 58.4 / 57.8%, Rs 1,52,238 vs Rs 1,24,347, DD Rs 20,110, p 0.27 (loses T1 net).
- Tests: L/test_r213l.py (21 pass).
