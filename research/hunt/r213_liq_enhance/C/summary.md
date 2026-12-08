# R213 family C: combinations on Liquidity 15+5, the joint selection and the unseen reads: FAIL (1 Dec 2026)
Written from the family agent's report (its own write of this file was refused).
Plan: ../PREREG_C.md (written before any C number). Signal: the index (sweep / reclaim); only the option is bought. Research only.
Step 0: E / G / L baselines identical trade by trade (R186 SLIP2, levels at SLIP2): T1-T3 1,072, 47.5%, Rs 1,24,347 (T1 51.2% / 85,726;
T2 42.3% / -3,036; T3 47.5% / 41,657), DD 66,469; all rows Rs 1,43,311 (1 lot) / 3,34,096 (2 lots) = R212. C reproduces E / G / L lead rows exactly.
E's build took the other book's candidate for 11 twin trades (fx / book), touching only E's index-exits-kept rows.
Rows: 7 exits x 4 gates x 2 skips x 2 sizes -> 344 combos nr / rw + 13 alone + 8 WF = 705 parents + 6,078 neighbours = 6,787 C rows.
Joint BH 21,849 rows (E 14,163, G 656, L 243, C 6,787).
Original goal: 1,551 C rows (q<=0.10: 1,151; with neighbours: 33). Best C-TR-FK-noskip-ZNN-nr (% trail 10/10 2-ITM + fk_semi30 >= q50 +
ResMLP 2/1): 612 (506 at 2 lots), 59.0% (63.8/53.7/57.5), Rs 9,01,795 vs 2,04,466 same lots, 2,88,040 at 2 lots every trade; DD 59,097;
payoff 1.50; p 0.0001; q 0.018; neighbours pass. 1-lot core 577, 59.5%, Rs 4,72,470, q 0.036, neighbours fail.
No finalist: C-WF-nr 650, 51.7%, Rs 5,76,478 but T2 47.9%; C-WF-rw T2 46.3%.
Goal 65: 1,731 C rows (E 18, G 0, L 0); parent q >= 0.30. Best C-K10L-FK-SLR-ZNN-nr 577, 75.7% (78.0/75.7/71.2), Rs 3,49,937 vs 2,02,205,
payoff 0.50, p 0.10, q 0.61. 1 lot: C-K75-FK-SLR-1lot-rw 591, 74.6%, Rs 1,96,136 vs 1,24,347, p 0.20, q 0.90, neighbours fail.
C-WF-65 T2 59.8%.
Eight tests (top 3): costs 2x/1x 9.02/9.43, 3.50/4.00, 9.73/10.15 L; MC touch Rs 25k 11.2/13.2/12.7% (base 26.1%); twins p 0.005;
paired p 0.0001/0.10/0.0001; test_r213c.py 18 pass; survivorship n/a; paper shadow only.
Unseen 2021-24 (1 lot, frozen; 2-ITM top rows not priceable): baseline 1,228, 43.1%, +23,949; X1+fk+lr skip 803, 43.6%, -25,759;
K10+fk 837, 49.8%, -51,176; X1+fk 837, 44.0%, -11,208; paired p 0.73-0.90.
Verdict: FAIL. Shadow at most.
