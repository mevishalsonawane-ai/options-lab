# R211 family L: learned scores incl. R197's ResMLP neural network: FAIL (1 Dec 2026)

Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_L.md.

- 81 rows: 5 labels x 2 training sets x 4 models (lr, hgb, ResMLP nn, ens) x 2 uses (skip, 2/1-lot sizing) + R200's R72
  finalist #1 under the app's exit. 0 rows meet the goal in all three blocks (per block 30 / 43 / 19).
- Baseline 2x (L's own repricing): T1 764 / 63.9% / Rs 1,60,758; T2 662 / 63.4% / Rs 36,691; T3 393 / 59.8% /
  Rs 1,33,487. NOTE: E and G report 67.0 / 65.0 / 63.1% on the same trades (lock levels rebuilt at SLIP2 there, as R209
  Amendment C); L's 2x win rates differ. Family C must reconcile to one 2x method.
- Skip: win rate up, net always down (T1 loses 40-50% of trades). 0 / 40 beat the baseline's net in every block.
- Size: 28 / 40 beat the same-lots baseline's net in every block; none can pass T3's 60% win bar (sizing does not change
  per-lot wins). Best: L_size_lr_r15_raw, +Rs 1,07,996 pooled vs the same-lots baseline, p 0.0003, family q 0.024,
  neighbours pass, DD 73.7k vs 88.1k. Net half of the goal only; adding a lot raises live risk.
- AUC on the app's 2x outcome (1,408 trades): hgb r15 0.550 [0.515, 0.586]; lr 0.533; ResMLP 0.50-0.54. The neural
  network is not the best scorer.
- R200's R72 NN sizing re-check: replicates on R200's own 15-minute raw test (+Rs 3.77L, p 0.0001), but per-lot wins
  43-46% and T2 sized net is negative; on the app's trades +Rs 53,589, p 0.035, fails T3's win bar.
- BANKNIFTY (506 trades) is never scored (not in R72's raw dataset). Lots scale linearly (stated limit).
- Tests: L/test_r211l.py (17 pass).
