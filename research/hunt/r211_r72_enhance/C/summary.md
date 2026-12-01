# R211 family C: combinations of E, G and L on R72, and the joint selection: FAIL (1 Dec 2026)
Written from the family agent's report (its own write of this file was refused).
Plan: ../PREREG_C.md (committed before any C number). Signal: the index; only the option is bought. Research only.
Step 0: L's 2x put SLIP2 on the fills only; its breakeven / L500 levels stayed at 1x, so 65 small breakeven / lock wins
became ~-Rs 16 losses. Primary = R186 SLIP2 with levels at SLIP2 (E / G). E, G unchanged (parity exact); L's 81 rows
rebuilt at the primary (L parity 0 mismatches): 21 sizing rows now meet the goal (their per-lot win ties the baseline's).
Baseline (primary): T1 764 67.0% Rs 1,61,377; T2 662 65.0% Rs 40,357; T3 393 63.1% Rs 1,32,720; DD Rs 49,299.
C: 564 rows (36 combinations nr, 36 re-walked, 488 neighbours, C-WF x4). Best: C-L1590-R33-SLR-nr (lock 1500/1000, no
stop, 90 min + f_ret5 >= q33 + L lr r15 2/1 lots): 1,298 trades, 72.8% (76.8/70.9/69.6), Rs 13.09 L vs Rs 6.18 L same
lots, DD 63k vs 88k, p 0.0004, neighbours pass; re-walked Rs 11.82 L, p 0.0031. 1-lot core Rs 6.34 L, neighbours fail.
C-WF (walk-forward) fails T1. Joint BH over 5,680 rows: 364 goal rows, min q 0.148: no finalist.
Eight tests: costs 1x 13.98 / tk 13.74 / 2x 13.09 L; MC Rs 50k start: floor 25k 24.8% (base 20.2%), ruin 9.4% (5.5%);
twins p 0.005; lookahead test_r211c.py 14 pass; survivorship n/a; paper shadow only.
Unseen 2021-24 (family U): R72 itself lost every year (-Rs 3.24 L at 2x, 2,934 trades); the C stack was not priced there
(BANKNIFTY has no gate features and the sizing model trained on those years).
Verdict: FAIL. In-sample stack on a window read many times; WF fails; sizing adds live risk. Shadow at most.
