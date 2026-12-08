# R213 family E: exits on the app's Liquidity 15+5 trades: FAIL (1 Dec 2026)
Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_E.md (Addendum 1: R207's
breakeven padded for the stop sale's slippage as R186 / the app do, fixed before any variant; Addendum 2: Goal 65).
- Baseline 2x (levels at SLIP2): 1 lot Rs 1,43,311, 2 lots Rs 3,34,096 (= R212). T1-T3 1,072 trades, 47.5%, Rs 1,24,347; DD 66,469.
- 14,160 rows + 3 walk-forward picks, at 1x / ticks-only 2x / primary 2x / 2 whole lots.
- Original goal: 112 rows meet it, all dropping the app's index exits; none has passing neighbours; best p 0.0012; within-E BH min
  q 0.80. Steadiest lead: lock 2000/1000, no stop, 30 min, no index exits: 1-ITM Rs 2,84,136, 54.9% (56.1 / 52.7 / 55.9%), DD
  38,416, p 0.008; 2-ITM Rs 3,12,870, 53.9%, p 0.0055. Top net: % trail 10/10, 30 min, 2-ITM: Rs 4,56,501, 51.4%, p 0.003.
- Goal 65: 18 rows (small-step locks 500-1000/250, index exits dropped); none beats the baseline's net or has passing neighbours
  (p 0.56-0.8). Best: lock 750/250, 30 min, 1-ITM: 66.8% (68.2 / 65.1 / 66.5%), Rs 1,11,747, payoff 0.62. The small-target
  extension (E6) gave 0 Goal-65 rows at 2x.
- Named rows fail: R51 V3 exit (T2 -22,586), R52 exit (T3 -3,999), R72 combo exit (T2 -23,431). Walk-forward picks fail.
- Pattern: the app's index exits cut Liquidity's winners; a wide lock held ~30 min without them lifts net and win modestly.
- Tests: E/test_r213e.py (20 pass).
