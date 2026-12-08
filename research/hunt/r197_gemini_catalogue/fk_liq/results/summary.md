# R197 (fk_liq): re-testing Gemini's FK robustness suite and Liquidity full book audit

Pre-registration: `PREREG.md` (written before any R197 number). Signal source: the index (1 / 5 / 15 / 30-minute candles); ATM IV, straddle and OI are chain context; only ATM options are bought. R196 / R29's engine, fills and charges (`Costs('app')`), X1 exit, 1 lot, rupees net. 2x = twice the half-spread. Day-t = t of daily totals on days with a trade. Sample sizes are the trade counts in each row.

**Honesty caveat.** PR 19 / Gemini chose the arms' filters (UP-3; str + brk + wick), the X1 exit and the FK gates on Jul 2024 - Oct 2026. The walk-forward below only removes the look-ahead in the FK threshold and window choice; it cannot remove the rest. Only 1 - 13 Nov 2026 (9 sessions) is truly after the data. Nothing here changes the app.

## Reading (plain English)

**Suite 4 (FK robustness).**
- Gemini's 167 is the two arms in ONE shared account with one position at a time and R72 first on a tie: 172 trades, 73.8% wins, Rs 74,293 (2x Rs 72,180) on Jan - Oct 2026 - within the tolerance on N, win and net, but PF 1.68 (claim 1.80), max DD Rs 14,995 (claim 12,789) and day-t 2.19 (claim 2.86) are weaker. R196's combine (one trade a day per arm) is 113 / 78.8% / Rs 65,230.
- The published Liquidity gate (Parkinson 30 min >= 0.60) is the single best of 52 configs on BOTH Jul 2024 - Dec 2025 and Jan - Oct 2026, and the published pair is the best of 169 threshold pairs on the design period: a peak, not a plateau. R72's semi-vol gate is flatter (0.40 - 0.65 all similar; 0.70 is mid-pack in 2026).
- Liquidity's 45 / 60-minute windows collapse (Jan - Oct 2026 about -Rs 5k to -Rs 15k) because the ratio needs 23 / 30 bars of today's session, so nothing before about 09:38 / 09:45 can pass. Of the 419 gated UP-3 candidates (before FK), the 100 with a signal minute up to 09:36 net +Rs 83,586 together, the other 319 +Rs 63,267 (each priced alone, all periods). The window choice is really 'trade the first half hour or not'.
- The honest number: the 6-quarter anchored walk-forward (P1) made 187 trades, 74.9%, Rs 1,04,934 (2x Rs 1,02,642), PF 2.28, max DD Rs 9,828, day-t 4.23 on Apr 2025 - Oct 2026, against Rs 1,31,385 (220 trades, day-t 4.92) for the fixed in-sample config: an overfit gap of Rs 26,451 (20%; Liquidity 26%, R72 14%). It still beats no FK gate (304 trades, 68.1%, Rs 83,820, PF 1.48, day-t 2.45). Every quarter is positive, but Q3 2025 (t 0.37) and Q6 2026 (t 0.93) are weak.
- In the shared one-position account (P2) the gap is larger: walk-forward Rs 1,05,133 (279 trades, 72.0%, PF 1.62, t 2.84) against Rs 1,57,170 fixed (tie r72): 33%; and the walk-forward FK system makes about the same as no FK gate (Rs 1,08,030, 465 trades, 65.2%). There the gate buys a higher win rate and PF, not more money.
- Caveat that no walk-forward fixes: the arms' other filters and the X1 exit were chosen by PR 19 on all of Jul 2024 - Oct 2026, so even the walk-forward 2025 quarters are in its sample. 1 - 13 Nov 2026: 3 - 5 trades, all variants lost money.

**Suite 3 (Liquidity books).**
- Raw Liquidity (its own rules only) on the 10 charts in one account: 1,192 trades, 59.2%, Rs 26,135, PF 1.03, max DD Rs 75,096, day-t 0.43; Jan - Oct 2026 -Rs 20,298. On its own it has no edge.
- No single filter passes Benjamini-Hochberg (0 of 12 at q <= 0.10). The opposing wick is the strongest (+Rs 83,609 on 1,061 trades; paired p 0.019, BH q 0.23); the expanding straddle makes Rs 77,726 on 419 trades (PF 1.31, DD Rs 27,425) but its paired test is weak (p 0.17) and it lost Rs 2,913 on Jan - Oct 2026; the decaying straddle loses Rs 17,391 (753). NIFTY EMA20 alignment passes 96% of signals (nearly redundant); sub-HL order, body, OI unwinding, DTE >= 3, morning / afternoon and 5m / HTF all add nothing.
- Gemini's raw +Rs 64,258 and wick +Rs 1,02,650 look like the 10 books each run alone and summed (ours Rs 68,388 and Rs 1,20,763), not one account. Its expanding-straddle PF 1.51 / DD Rs 19,179 is better than any reading here (PF 1.28 - 1.33, DD Rs 15,861 - 27,425).
- Per book, BANKNIFTY loses with UP-3's gates (BN15 -Rs 1,982, BN5 -Rs 14,751), in line with PR 19's Ex-BN choice; of the extension books SENSEX30 and BN30 lose raw and gated.

## Suite 4: FK robustness

Both arms as R196 built them (R72 = F1's pool: str + brk + wick, X1; Liquidity = UP-3, X1), ATM, 1 lot. Parity: R72 alone = R196 F1s (367 trades, both), Liquidity alone = R196 FK (190), the R196 combine on Jan - Oct 2026 = 113 trades, 78.8%, Rs 65,230 (R196: 113 / 78.8% / Rs 65,230).

### Gemini's 167 (Jan - Oct 2026, fixed 0.60 / 0.70, 30 minutes): which reading gives it

| reading | trades | win | net Rs | net 2x | PF | max DD | day-t | verdict vs claim |
|---|---|---|---|---|---|---|---|---|
| **Gemini's claim** | 167 | 76.0% | 72,790 | 70,670 | 1.8 | 12,789 | 2.86 | - |
| P1 one a day per arm (R196 combine) | 113 | 78.8% | 65,230 | 63,743 | 2.42 | 6,875 | 3.275 | partly |
| P2 shared one position, tie liq | 172 | 73.3% | 58,059 | 55,936 | 1.53 | 15,329 | 2.109 | reproduces |
| P2 shared, one trade a day in total, tie liq | 96 | 76.0% | 54,449 | 53,195 | 2.17 | 6,875 | 3.023 | partly |
| P2 shared one position, tie r72 | 172 | 73.8% | 74,293 | 72,180 | 1.68 | 14,995 | 2.188 | reproduces |
| P2 shared, one trade a day in total, tie r72 | 96 | 76.0% | 54,956 | 53,695 | 2.18 | 6,875 | 3.05 | partly |
| P2 shared one position, tie fk | 170 | 71.8% | 48,963 | 46,849 | 1.43 | 16,801 | 1.563 | partly |
| P2 shared, one trade a day in total, tie fk | 96 | 76.0% | 47,067 | 45,825 | 1.98 | 7,783 | 2.654 | partly |
| arms alone summed (R72 S1 + Liq one position) | 195 | 76.4% | 105,033 | 102,577 | 1.95 | 14,065 | 2.523 | partly |
| arms summed (R72 multi-slot F1 + Liq one position) | 283 | 73.9% | 153,625 | 150,203 | 1.91 | 16,334 | 2.372 | partly |

### Grid (each arm alone, first trade a day <= 13:30; net Rs / trades)

- R72, Jul 24-Dec 25: the published config (w30_t0.70) makes Rs 41,649 (120 trades), rank 2 of 52; best w45_t0.65 Rs 42,516; median of all 52 Rs 29,191, of the 20 / 30-minute ones Rs 24,615.
- R72, Jan-Oct 26: the published config (w30_t0.70) makes Rs 38,049 (59 trades), rank 19 of 52; best w45_t0.45 Rs 50,840; median of all 52 Rs 36,520, of the 20 / 30-minute ones Rs 35,214.
- LIQ, Jul 24-Dec 25: the published config (w30_t0.60) makes Rs 55,382 (95 trades), rank 1 of 52; best w30_t0.60 Rs 55,382; median of all 52 Rs 28,642, of the 20 / 30-minute ones Rs 48,626.
- LIQ, Jan-Oct 26: the published config (w30_t0.60) makes Rs 27,181 (54 trades), rank 1 of 52; best w30_t0.60 Rs 27,181; median of all 52 Rs 3,609, of the 20 / 30-minute ones Rs 19,874.

| R72 net Rs, Jan-Oct 26 | 0.40 | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 | 0.80 | 0.85 | 0.90 | 0.95 | 1.00 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w20 | 36,157 | 36,364 | 37,831 | 36,551 | 37,622 | 36,489 | 31,969 | 34,270 | 31,097 | 18,833 | 14,188 | 14,290 | 14,365 |
| w30 | 44,047 | 46,942 | 45,368 | 45,273 | 45,304 | 42,187 | 38,049 | 32,121 | 24,240 | 23,823 | 26,618 | 22,209 | 20,867 |
| w45 | 49,265 | 50,840 | 46,662 | 48,881 | 48,457 | 43,489 | 38,751 | 37,834 | 30,200 | 27,409 | 25,499 | 21,433 | 15,987 |
| w60 | 49,104 | 47,540 | 44,511 | 45,953 | 37,811 | 37,839 | 38,364 | 37,252 | 28,490 | 31,232 | 23,753 | 19,591 | 16,248 |

| Liq net Rs, Jan-Oct 26 | 0.40 | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 | 0.80 | 0.85 | 0.90 | 0.95 | 1.00 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| w20 | 17,486 | 14,628 | 19,455 | 11,836 | 16,951 | 22,028 | 20,576 | 20,293 | 19,402 | 22,137 | 21,600 | 21,693 | 21,693 |
| w30 | 18,464 | 20,511 | 18,918 | 12,468 | 27,181 | 23,705 | 23,705 | 17,937 | 16,043 | 18,778 | 19,417 | 21,829 | 21,914 |
| w45 | -10,826 | -11,180 | -12,528 | -5,121 | -7,666 | -9,989 | -11,517 | -11,941 | -8,393 | -6,463 | -8,101 | -4,618 | -5,413 |
| w60 | -11,807 | -12,819 | -13,737 | -5,881 | -7,367 | -4,663 | -10,222 | -14,659 | -13,807 | -13,807 | -8,149 | -5,716 | -6,818 |

Combined (R196 combine), 13 x 13 threshold pairs at 30 minutes, Jul 24-Dec 25: the published pair makes Rs 97,032, rank 1 of 169; min Rs 41,646, median Rs 72,035, max Rs 97,032.

Combined (R196 combine), 13 x 13 threshold pairs at 30 minutes, Jan-Oct 26: the published pair makes Rs 65,230, rank 37 of 169; min Rs 33,336, median Rs 56,967, max Rs 74,123.

Combined, window pairs at 0.70 / 0.60 (Jan - Oct 2026 net Rs): r72w20_liqw20 48,920; r72w20_liqw30 59,150; r72w20_liqw45 24,302; r72w20_liqw60 24,601; r72w30_liqw20 55,000; r72w30_liqw30 65,230; r72w30_liqw45 30,382; r72w30_liqw60 30,681; r72w45_liqw20 55,702; r72w45_liqw30 65,932; r72w45_liqw45 31,085; r72w45_liqw60 31,384; r72w60_liqw20 55,316; r72w60_liqw30 65,545; r72w60_liqw45 30,698; r72w60_liqw60 30,997.

Tie-breakers (P2, one shared position, fixed config):

| tie, period | trades | win | net Rs | net 2x | PF | max DD | day-t |
|---|---|---|---|---|---|---|---|
| liq, Jul 24-Dec 25 | 310 | 67.1% | 103,179 | 100,223 | 1.62 | 16,553 | 3.363 |
| liq, Jan-Oct 26 | 172 | 73.3% | 58,059 | 55,936 | 1.53 | 15,329 | 2.109 |
| liq, 1-13 Nov 26 | 5 | 40.0% | -6,545 | -6,611 | 0.18 | 6,545 | -1.59 |
| r72, Jul 24-Dec 25 | 306 | 67.7% | 105,837 | 102,939 | 1.66 | 14,717 | 3.388 |
| r72, Jan-Oct 26 | 172 | 73.8% | 74,293 | 72,180 | 1.68 | 14,995 | 2.188 |
| r72, 1-13 Nov 26 | 5 | 40.0% | -6,545 | -6,611 | 0.18 | 6,545 | -1.59 |
| fk, Jul 24-Dec 25 | 305 | 68.8% | 122,168 | 119,141 | 1.81 | 8,773 | 3.901 |
| fk, Jan-Oct 26 | 170 | 71.8% | 48,963 | 46,849 | 1.43 | 16,801 | 1.563 |
| fk, 1-13 Nov 26 | 5 | 40.0% | -6,545 | -6,611 | 0.18 | 6,545 | -1.59 |

### Anchored walk-forward, P1 (R196 combine; primary)

Each quarter's windows and thresholds picked per arm on 1 Jul 2024 - the day before the quarter (highest day-t, >= 30 trades), then applied to the quarter only.

| quarter | R72 pick (w, thr) | Liq pick (w, thr) | WF trades | WF win | WF net | WF net 2x | WF PF | WF DD | WF day-t | fixed net | fixed trades | no-FK net |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 Apr-Jun 25 | 45, 0.65 | 30, 0.40 | 38 | 73.7% | 24,951 | 24,603 | 2.37 | 6,018 | 2.098 | 28,511 | 34 | 16,121 |
| Q2 Jul-Sep 25 | 45, 0.95 | 30, 1.00 | 25 | 60.0% | 11,439 | 11,127 | 2.48 | 3,487 | 1.911 | 19,998 | 37 | 12,568 |
| Q3 Oct-Dec 25 | 45, 0.95 | 20, 0.95 | 22 | 68.2% | 3,361 | 3,079 | 1.25 | 9,828 | 0.366 | 17,646 | 36 | 10,604 |
| Q4 Jan-Mar 26 | 45, 0.65 | 20, 0.95 | 41 | 85.4% | 39,075 | 38,519 | 5.27 | 3,009 | 3.593 | 35,747 | 45 | 13,994 |
| Q5 Apr-Jun 26 | 45, 0.65 | 20, 0.95 | 18 | 88.9% | 15,375 | 15,150 | 2.65 | 6,875 | 1.534 | 10,542 | 21 | 13,507 |
| Q6 Jul-Oct 26 | 45, 0.65 | 20, 0.95 | 43 | 72.1% | 10,732 | 10,164 | 1.45 | 7,571 | 0.931 | 18,941 | 47 | 17,025 |

| Apr 2025 - Oct 2026 (6 quarters) | trades | win | net Rs | net 2x | PF | max DD | day-t |
|---|---|---|---|---|---|---|---|
| walk-forward (honest) | 187 | 74.9% | 104,934 | 102,642 | 2.28 | 9,828 | 4.229 |
| fixed 0.60 / 0.70, 30 min (in sample) | 220 | 75.9% | 131,385 | 128,685 | 2.51 | 9,287 | 4.915 |
| no FK gate | 304 | 68.1% | 83,820 | 81,271 | 1.48 | 11,693 | 2.45 |
| R72 arm, walk-forward | 103 | 71.8% | 55,738 | 54,549 | 2.26 | 8,612 | 3.23 |
| R72 arm, fixed | 117 | 72.7% | 64,491 | 63,139 | 2.35 | 7,977 | 3.592 |
| Liq arm, walk-forward | 84 | 78.6% | 49,196 | 48,093 | 2.3 | 7,003 | 2.918 |
| Liq arm, fixed | 103 | 79.6% | 66,894 | 65,546 | 2.72 | 7,681 | 3.886 |

**Overfit gap (P1):** fixed minus walk-forward = Rs 26,451 (20% of the fixed net; 2x Rs 26,043), win +1.0 points, day-t +0.69. Per arm: R72 Rs 8,753 (14%), Liquidity Rs 17,698 (26%).

1 - 13 Nov 2026 (7th step, trained to 31 Oct; R72 [45, 0.65], Liq [30, 0.6]): walk-forward 5 trades, 40.0%, Rs -4,946; fixed 3 trades, Rs -5,013; no FK 7 trades, Rs -7,414. Too few to judge.

### Anchored walk-forward, P2 (one shared position; tie-breaker also picked on training)

| quarter | R72 pick | Liq pick | tie | trades | win | net | net 2x | PF | DD | day-t |
|---|---|---|---|---|---|---|---|---|---|---|
| Q1 Apr-Jun 25 | 30, 0.95 | 20, 0.40 | r72 | 47 | 76.6% | 32,084 | 31,693 | 2.15 | 7,084 | 2.013 |
| Q2 Jul-Sep 25 | 45, 0.95 | 20, 0.90 | fk | 32 | 59.4% | 12,419 | 12,074 | 2.13 | 3,487 | 1.783 |
| Q3 Oct-Dec 25 | 45, 0.95 | 20, 0.90 | fk | 30 | 73.3% | 8,815 | 8,423 | 1.55 | 8,891 | 0.96 |
| Q4 Jan-Mar 26 | 30, 0.70 | 20, 0.90 | fk | 66 | 72.7% | 32,558 | 31,840 | 1.8 | 8,970 | 1.431 |
| Q5 Apr-Jun 26 | 20, 0.75 | 20, 0.90 | liq | 36 | 69.4% | 1,180 | 791 | 1.04 | 16,373 | 0.081 |
| Q6 Jul-Oct 26 | 30, 0.75 | 20, 0.90 | liq | 68 | 75.0% | 18,077 | 17,130 | 1.45 | 12,771 | 1.1 |

| Apr 2025 - Oct 2026, P2 | trades | win | net Rs | net 2x | PF | max DD | day-t |
|---|---|---|---|---|---|---|---|
| walk-forward | 279 | 72.0% | 105,133 | 101,950 | 1.62 | 16,373 | 2.841 |
| fixed, tie liq | 325 | 72.0% | 139,340 | 135,357 | 1.76 | 15,329 | 3.929 |
| fixed, tie r72 | 325 | 72.9% | 157,170 | 153,178 | 1.86 | 14,995 | 3.873 |
| fixed, tie fk | 323 | 72.5% | 137,487 | 133,459 | 1.75 | 16,801 | 3.553 |
| no FK gate (tie liq) | 465 | 65.2% | 108,030 | 103,735 | 1.37 | 17,646 | 2.559 |

Overfit gap (P2, fixed tie r72 - walk-forward): Rs 52,037 (33%). 1 - 13 Nov 2026: walk-forward 2 trades Rs 1,394; fixed 5 trades Rs -6,545.

## Suite 3 extension: Liquidity full book audit

Parity: the 8 Ex-BN books with UP-3's gates give R196 A (304 trades, Rs 98,422, both), the 10 books give R196 H (375). Raw = LiquidityRules' own rules only (room, no expiry day); X1, ATM, 1 lot, one position.

### Every book alone (Jul 2024 - Oct 2026; descriptive)

| book | raw trades | raw win | raw net | raw PF | raw day-t | raw Jan-Oct 26 | UP-3 trades | UP-3 win | UP-3 net | UP-3 PF | UP-3 day-t | UP-3 Jan-Oct 26 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| FIN30 | 56 | 60.7% | 5,485 | 1.16 | 0.413 | -2,282 | 15 | 73.3% | 7,445 | 2.07 | 0.797 | -2,087 |
| MID15 | 140 | 66.4% | 24,044 | 1.26 | 1.045 | -5,423 | 54 | 79.6% | 33,024 | 2.42 | 2.337 | 15,807 |
| NIFTY15 | 107 | 60.8% | 18,829 | 1.31 | 1.065 | 11,842 | 34 | 64.7% | 14,990 | 1.85 | 1.231 | 8,718 |
| SENSEX15 | 95 | 47.4% | -5,652 | 0.91 | -0.37 | 1,257 | 27 | 55.6% | 10,512 | 1.73 | 1.021 | 11,421 |
| BN15 | 138 | 62.3% | -1,068 | 0.99 | -0.044 | -6,531 | 44 | 65.9% | -1,982 | 0.95 | -0.116 | -18,888 |
| FIN5 | 340 | 58.8% | 34,494 | 1.17 | 0.99 | 28,229 | 65 | 63.1% | 18,424 | 1.54 | 1.287 | 14,543 |
| MID5 | 358 | 66.8% | 22,348 | 1.09 | 0.582 | -5,620 | 84 | 73.8% | 18,224 | 1.35 | 1.029 | -2,818 |
| NIFTY5 | 290 | 51.7% | -37,082 | 0.83 | -1.278 | -19,873 | 69 | 68.1% | 17,370 | 1.51 | 1.211 | 10,638 |
| SENSEX5 | 281 | 53.7% | -6,986 | 0.96 | -0.27 | -17,606 | 61 | 60.7% | 22,051 | 1.9 | 1.872 | 2,229 |
| BN5 | 399 | 60.7% | 13,975 | 1.05 | 0.384 | 1,040 | 89 | 57.3% | -14,751 | 0.78 | -0.905 | -12,316 |
| FIN15 (extension) | 137 | 57.7% | 5,287 | 1.05 | 0.215 | 25,625 | 42 | 66.7% | 16,676 | 1.68 | 1.175 | 14,501 |
| MID30 (extension) | 52 | 67.3% | 10,777 | 1.31 | 0.762 | 2,573 | 17 | 70.6% | 3,132 | 1.21 | 0.287 | -2,049 |
| NIFTY30 (extension) | 41 | 61.0% | 8,394 | 1.42 | 0.94 | -6,806 | 16 | 56.2% | 4,595 | 1.7 | 1.052 | 583 |
| SENSEX30 (extension) | 46 | 47.8% | -4,944 | 0.83 | -0.492 | -2,687 | 15 | 40.0% | -4,512 | 0.49 | -1.038 | -311 |
| BN30 (extension) | 55 | 45.5% | -18,346 | 0.62 | -1.346 | -12,461 | 21 | 47.6% | -7,755 | 0.68 | -0.71 | -7,011 |

### Single-filter ablations on the pooled 10-chart raw base (one position)

Paired test: daily (filtered - raw) over the days either traded, one-sided for 'adds money'; BH across the 12.

| filter | pass rate | trades | win | net | net 2x | PF | max DD | own day-t | paired mean Rs/day | paired t | p | BH q | design paired mean | Jan-Oct 26 net | Jan-Oct 26 paired t | helps |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| raw (base) | 100% | 1192 | 59.2% | 26,135 | 16,718 | 1.03 | 75,096 | 0.426 | - | - | - | - | - | -20,298 | - | - |
| wick | 84.3% | 1061 | 60.0% | 83,609 | 75,540 | 1.13 | 53,956 | 1.448 | 109.7 | 2.08 | 0.01899 | 0.22788 | 85.6 | 8,423 | 1.383 | no |
| subhl | 87.2% | 1097 | 58.4% | -1,096 | -9,632 | 1.0 | 74,281 | -0.019 | -52.0 | -1.324 | 0.90695 | 0.90695 | -4.9 | -45,883 | -1.712 | no |
| body | 71.9% | 962 | 58.4% | 7,584 | 706 | 1.01 | 49,927 | 0.138 | -35.4 | -0.566 | 0.71426 | 0.90695 | -99.8 | -5,314 | 0.697 | no |
| strad_exp | 28.3% | 419 | 67.1% | 77,726 | 74,714 | 1.31 | 27,425 | 2.045 | 98.5 | 0.961 | 0.16853 | 0.90695 | 101.8 | -2,913 | 0.487 | no |
| strad_dec | 52.1% | 753 | 54.0% | -17,391 | -23,019 | 0.96 | 61,328 | -0.354 | -83.1 | -1.092 | 0.86234 | 0.90695 | -96.3 | -31,478 | -0.453 | no |
| ema | 96.3% | 1152 | 58.9% | 15,533 | 6,599 | 1.02 | 70,404 | 0.256 | -20.2 | -0.874 | 0.80869 | 0.90695 | -41.7 | -16,905 | 0.431 | no |
| oi | 22.1% | 383 | 52.5% | -2,725 | -5,676 | 0.99 | 24,660 | -0.085 | -55.1 | -0.545 | 0.70706 | 0.90695 | -150.1 | 1,265 | 0.613 | no |
| dte | 80.5% | 1054 | 59.9% | 13,025 | 5,815 | 1.02 | 79,611 | 0.215 | -25.0 | -0.626 | 0.73427 | 0.90695 | -7.0 | -31,045 | -0.971 | no |
| morning | 71.9% | 813 | 61.1% | 24,041 | 17,742 | 1.04 | 74,180 | 0.448 | -4.0 | -0.065 | 0.52587 | 0.90695 | 23.4 | -30,257 | -0.477 | no |
| afternoon | 28.1% | 397 | 55.4% | 5,318 | 2,034 | 1.02 | 24,983 | 0.163 | -39.7 | -0.382 | 0.64851 | 0.90695 | -141.2 | 6,338 | 0.767 | no |
| ltf5 | 66.7% | 1048 | 58.4% | 14,140 | 7,528 | 1.02 | 62,117 | 0.241 | -22.9 | -0.46 | 0.67726 | 0.90695 | -69.2 | -9,055 | 0.629 | no |
| htf | 33.3% | 409 | 60.2% | 14,786 | 10,588 | 1.05 | 46,749 | 0.396 | -21.7 | -0.207 | 0.58178 | 0.90695 | -26.7 | -22,659 | -0.066 | no |

Filters that pass the pre-registered bar (BH q <= 0.10 and a positive paired mean on both design and Jan - Oct 2026): 0 of 12.

### Gemini's numbers under three readings (Jul 2024 - Oct 2026)

| reading | raw net | wick net | expanding net / PF / DD | decaying net |
|---|---|---|---|---|
| **Gemini** | 64,258 | 102,650 | 120,550 / 1.51 / 19,179 | -37,606 |
| pooled 10 books, one position | 26,135 (1192) | 83,609 (1061) | 77,726 / 1.31 / 27,425 (419) | -17,391 (753) |
| 10 books each alone, summed | 68,388 (2204) | 120,763 (1863) | 104,753 / 1.28 / 27,244 (613) | -98,621 (1156) |
| pooled Ex-BN 8 books, one position | 15,651 (1029) | 67,885 (909) | 68,100 / 1.33 / 15,861 (345) | -32,362 (611) |
