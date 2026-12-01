# R211 family U: R72 and three frozen rules on unseen 2021-2024: FAIL (1 Dec 2026)

Written from the family agent's report (its own write of this file was refused). Amendment: ../PREREG_U.md.

- R72 as the app runs it (R186 engine, V4 + V5 L500, R151 R72 picker 0.4656, side2 walk, 1-ITM, 1 lot) on 2 Aug 2021 -
  19 Nov 2024. Parity: the same code on 20 Nov 2024 - 31 Mar 2025 reproduces R202's 496 trades exactly.
- Baseline 2x: 2021 (Sep-Dec) 221 / 49.8% / -39,554; 2022 1,183 / 50.6% / -1,56,759; 2023 726 / 52.2% / -27,675;
  2024 804 / 47.9% / -1,00,159. Pooled 2,934 / 50.2% / -Rs 3,24,147 (1x -2,78,236); max DD 3.30 lakh; PF 0.75.
  Every index lost. Rs 50k account: floor always hit.
- Gaps: no SENSEX options before 15 May 2023; MIDCPNIFTY none before 31 Jan 2022; thin FINNIFTY 2021-22; a listed-strike
  fallback on 273 trades. The picker read Dec 2022 - Nov 2024 once in R151.
- Frozen rules (2x, BH over 3): R51-V3 exit -3,65,601 (q 0.94); R52 exit -4,40,753 (q 0.94); R195 wick < 0.35
  -2,90,580 (+33,567 vs baseline, q 0.39; random-skip twins p 0.67). All FAIL. R200's NN sizing not priced (2021-24 are
  its training years).
- Pricing a later frozen rule: u_price.price_rule(spec), u_study.report(...) (see the agent's report in the session;
  spec keys id / exit / keep). Tests: U/test_u.py (14 pass).
