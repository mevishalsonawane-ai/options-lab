# R198: PR 19's rules on unseen years (2021 - 2023)

Written 30 Nov 2026 for Boss. Research only. The R196 code ran with its thresholds frozen on 2021 - 2023. These years were never
used to choose PR 19's rules, and they were read once. The full tables are in `tables.md`; the numbers are in `r198.json`
and `r198_posthoc.json`. Signal source: the index. Only the option is bought (ATM, next minute's open, X1 exit, dated charges,
1 lot at the lot size in force on each date).

**Verdict: every one of the 9 variants fails the pre-registered bar.** The bar was net > 0 at 2x cost, day-t >= 2, and a win rate
within 10 points of the in-sample rate.

| variant | trades | win (in-sample) | net 1x | net 2x | day-t 2x |
|---|---|---|---|---|---|
| R72 B2x | 376 | 51.1% (62.0%) | -Rs 29,286 | -Rs 32,294 | -0.91 |
| R72 D | 177 | 48.6% (61.6%) | -Rs 20,537 | -Rs 22,441 | -1.17 |
| R72 F1 (FK) | 224 | 50.0% (65.7%) | -Rs 30,310 | -Rs 32,458 | -1.01 |
| R72 F1s (FK) | 185 | 46.5% (67.7%) | -Rs 41,306 | -Rs 43,241 | -1.39 |
| R72 FD (FK) | 107 | 43.0% (68.7%) | -Rs 26,764 | -Rs 28,249 | -1.66 |
| Liq A | 107 | 44.9% (69.6%) | -Rs 7,713 | -Rs 9,219 | -0.78 |
| Liq FK | 58 | 44.8% (74.7%) | +Rs 755 | +Rs 430 | 0.04 |
| PR19 combo, sized | 268 | 47.0% (66.2%) | -Rs 97,797 | -Rs 1,08,675 | -1.52 |
| PR19+FK combo, sized | 159 | 43.4% (72.7%) | -Rs 68,371 | -Rs 72,779 | -1.23 |

The 70 - 78% win rates do not hold: they fall to 43 - 51%. Fewer trades reach X1's lock (R72 B2x 34% vs 56% in sample).

Post-hoc checks (Amendment A; neither changes the verdict):
- With today's lot sizes on every trade, R72 still loses at 2x. Liquidity turns slightly positive, but its day-t stays under 0.7.
- Without FINNIFTY 2021 (bad prints), R72 still loses.

Caveats:
- 2021 covers only Aug - Dec.
- SENSEX options start in May 2023, and MIDCPNIFTY and early FINNIFTY are thin.
- So 2021 - 22 is mostly NIFTY; only 2023 has all four indices.
- The X1 exit itself was chosen by R29 partly on 2021 - 22, which biases the test toward passing. It still fails.
