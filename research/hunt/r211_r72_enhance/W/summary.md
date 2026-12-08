# R211 W: C's lot comparison with whole lots only (1 Dec 2026)
Written from the agent's report (its own write of this file was refused).
Boss, 1 Dec 2026: "indian market dont support only whole number of lots"; "re-run the comparison properly with whole lots only".
Research only. No new idea or search: the same rows, priced again. Signal: the index (R72's breadth Donchian break); only the option is bought.
What was wrong: C compared C-L1590-R33-SLR-nr with R72 today x ~1.83 lots (Rs 6,17,704), which no account can trade, and scaled lots linearly.
Pricing (r211wprice.py): each trade by its own engine at the 1- or 2-lot quantity: charges on that quantity, brokerage once per order,
the bigger order's slippage on buy and sale, rupee levels per lot. R72: R186 engine (lots=k), SLIP2 with levels at SLIP2, and SLIP1.
Combination exit: E's engine. 1-lot parity with G / C is exact. No re-walk at 2 lots.
T1-T3, 2x, pooled: R72 1 lot 1,819 trades, 65.4%, Rs 3,34,454, DD 49,299 | R72 2 lots 65.8%, 7,38,117, DD 88,750 |
core 1 lot 1,298, 72.8%, 6,34,388 | core 2 lots 73.1%, 13,27,855, DD 82,191 |
combination 2/1 (1,076 at 2 lots, 222 at 1) 73.0%, 13,58,343, DD 61,014, PF 1.863 (C's linear figure: 13,09,112) |
L sizing alone 65.6%, 7,53,098.
Random 2-lot control (405/401/270 two-lot trades, 200 draws): mean 5,76,968; the combination is at the 100th percentile.
Paired p, combination vs R72 at 2 lots: 0.0011 (1x 0.0027). L sizing alone vs R72 at 2 lots: p 0.36.
Rs 50k account, lots setting 2: R72 ends 6.53 L (55.5% fall, MC 37.4% to Rs 25k); combination ends 11.85 L (73.9% fall, MC 25.6%).
All four accounts fell below Rs 25k in Apr 2025.
Verdict: unchanged, FAIL (in-sample; C-WF fails T1; the core fails its neighbours; not priced on 2021-24; joint BH min q 0.148). Shadow at most.
Tests: test_r211w.py, 15 pass.
