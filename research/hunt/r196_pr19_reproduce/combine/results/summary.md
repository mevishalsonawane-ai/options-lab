# R196 combine: both PR 19 arms together, as PR 19 sized them

Written 30 Nov 2026 for Boss. Research only. Signal source: the index for both arms; only options are bought.

- **Rules:** PR 19's HybridBudgetSizing "B2-50k Asym": one trade a day per arm, entries until 13:30. R72 has a Rs 40k budget
  and at most 2 lots. Liquidity has a Rs 50k budget and at most 5 lots. A lot costing more than its budget is skipped.
- **Inputs:** the R196 trade lists (R29 engine, ATM option, Boss's X1 lock, real option minutes, dated charges).
- **Sizing:** net at more than 1 lot = the 1-lot net times the lots. This is slightly conservative: the flat Rs 20 brokerage
  is counted again for each lot.
- **Caveat:** Jul 2024 - Oct 2026 is the data PR 19 and Gemini picked these rules on. Only 1 - 13 Nov 2026 is after it.

| Combo | Period | Trades (1 lot) | Win | Net 1 lot | PF | Max DD | Net as sized | Max DD sized |
|---|---|---|---|---|---|---|---|---|
| PR 19 (R72 wick X1 + Liq UP-3) | Jul 24 - Dec 25 | 268 | 62.7% | Rs 58,858 | 1.40 | Rs 14,339 | Rs 1,26,050 | Rs 40,155 |
| | Jan - Oct 26 | 167 | 71.9% | Rs 44,526 | 1.46 | Rs 11,693 | Rs 1,19,169 | Rs 30,916 |
| | 1 - 13 Nov 26 | 7 | 42.9% | -Rs 7,414 | 0.27 | Rs 7,414 | -Rs 10,856 | Rs 11,606 |
| PR 19 + FK (R72 F1 + Liq FK) | Jul 24 - Dec 25 | 215 | 69.8% | Rs 97,032 | 2.08 | Rs 9,287 | Rs 2,36,804 | Rs 25,148 |
| | Jan - Oct 26 | 113 | 78.8% | Rs 65,230 | 2.42 | Rs 6,875 | Rs 1,17,384 | Rs 18,684 |
| | 1 - 13 Nov 26 | 3 | 33.3% | -Rs 5,013 | 0.07 | Rs 5,013 | -Rs 5,013 | Rs 5,013 |

Gemini's claim for Jan - Oct 2026 (Zero-ML PR 19 + FK) was 167 trades, 76.0% wins, +Rs 72,790. Here it is 113 trades,
78.8% wins, +Rs 65,230 at 1 lot. The win rate reproduces. The profit is close but comes from fewer trades.

Reading: the "75% win rate" is real **in sample**, and only with the FK volatility gates and Boss's X1 lock (not the app's
exits). On the 9 sessions after the data it was chosen on, both combos lost money (3 - 7 trades: far too few to judge).
