# R211 results (every table)

Pre-registration: `PREREG.md` (with Amendments A and B). Signal source: the underlying; option-chain data as context only. Research only: nothing in the app changes.

## Walk-forward, 2023 Q1 - 2026 Q1 (design)

Decision points scored: 170,187.

| model | n | AUC | p (AUC > 0.5) | right | top 20% right | quarters with top 20% >= 55% | NIFTY / BANKNIFTY / SENSEX AUC |
|---|---|---|---|---|---|---|---|
| M1-LOG-B | 170,110 | 0.5275 | 0.0000 | 52.0% | 54.2% | 7 of 13 | 0.5309 / 0.5219 / 0.5295 |
| M2-LOG | 170,110 | 0.5278 | 0.0000 | 52.2% | 54.5% | 7 of 13 | 0.5302 / 0.5273 / 0.5258 |
| M3-GBM | 170,110 | 0.5125 | 0.0010 | 51.0% | 51.6% | 3 of 13 | 0.5130 / 0.5126 / 0.5122 |
| M4-DEEP | 170,110 | 0.5251 | 0.0000 | 51.9% | 54.0% | 6 of 13 | 0.5274 / 0.5220 / 0.5263 |
| M5-SEQ | 170,110 | 0.5222 | 0.0000 | 51.7% | 53.7% | 4 of 13 | 0.5265 / 0.5188 / 0.5219 |

Chosen for the holdout and the money test (highest walk-forward AUC of M2 - M5): **M2-LOG**.

### Selective prediction: keep only the most confident calls (walk-forward)

| model | top 100% | top 50% | top 30% | top 20% | top 10% | top 5% | top 2% | top 1% |
|---|---|---|---|---|---|---|---|---|
| M1-LOG-B | 52.0% (170,110) | 53.2% (85,055) | 53.8% (51,033) | 54.2% (34,022) | 55.4% (17,011) | 56.1% (8,506) | 58.0% (3,403) | 58.2% (1,702) |
| M2-LOG | 52.2% (170,110) | 53.2% (85,055) | 54.0% (51,033) | 54.5% (34,022) | 55.0% (17,011) | 56.0% (8,506) | 56.1% (3,403) | 58.3% (1,702) |
| M3-GBM | 51.0% (170,110) | 51.4% (85,055) | 51.7% (51,033) | 51.6% (34,022) | 51.7% (17,011) | 52.6% (8,506) | 55.0% (3,403) | 57.3% (1,702) |
| M4-DEEP | 51.9% (170,110) | 53.0% (85,055) | 53.6% (51,033) | 54.0% (34,022) | 54.6% (17,011) | 55.7% (8,506) | 55.6% (3,403) | 54.6% (1,702) |
| M5-SEQ | 51.7% (170,110) | 52.7% (85,055) | 53.3% (51,033) | 53.7% (34,022) | 54.4% (17,011) | 55.2% (8,506) | 56.3% (3,403) | 58.8% (1,702) |

### By quarter: AUC / top-20% right

| quarter | M1-LOG-B | M2-LOG | M3-GBM | M4-DEEP | M5-SEQ |
|---|---|---|---|---|---|
| 2023-01-01 | 0.519 / 51.1% | 0.521 / 52.3% | 0.501 / 50.4% | 0.520 / 51.0% | 0.517 / 51.6% |
| 2023-04-01 | 0.503 / 49.5% | 0.505 / 52.1% | 0.499 / 48.5% | 0.497 / 52.9% | 0.502 / 52.8% |
| 2023-07-01 | 0.530 / 54.5% | 0.536 / 56.2% | 0.510 / 51.1% | 0.537 / 55.4% | 0.535 / 53.5% |
| 2023-10-01 | 0.535 / 56.4% | 0.532 / 56.2% | 0.506 / 52.2% | 0.510 / 52.6% | 0.506 / 50.0% |
| 2024-01-01 | 0.539 / 55.3% | 0.541 / 57.5% | 0.515 / 51.4% | 0.528 / 56.9% | 0.524 / 54.8% |
| 2024-04-01 | 0.518 / 53.6% | 0.529 / 55.4% | 0.502 / 52.4% | 0.516 / 53.8% | 0.514 / 53.9% |
| 2024-07-01 | 0.537 / 55.2% | 0.540 / 55.9% | 0.546 / 58.1% | 0.535 / 56.0% | 0.538 / 57.7% |
| 2024-10-01 | 0.556 / 55.8% | 0.553 / 55.5% | 0.541 / 54.4% | 0.558 / 56.4% | 0.560 / 57.0% |
| 2025-01-01 | 0.536 / 56.4% | 0.521 / 55.0% | 0.543 / 56.0% | 0.529 / 57.7% | 0.537 / 55.6% |
| 2025-04-01 | 0.529 / 55.9% | 0.527 / 53.1% | 0.510 / 51.2% | 0.515 / 51.8% | 0.513 / 50.8% |
| 2025-07-01 | 0.521 / 52.1% | 0.514 / 53.9% | 0.504 / 48.1% | 0.516 / 49.3% | 0.508 / 49.1% |
| 2025-10-01 | 0.540 / 58.7% | 0.537 / 53.4% | 0.528 / 55.5% | 0.540 / 58.1% | 0.541 / 58.5% |
| 2026-01-01 | 0.520 / 50.2% | 0.513 / 48.6% | 0.499 / 47.5% | 0.523 / 50.5% | 0.513 / 50.3% |

### Input-group ablation (M3 trees, walk-forward AUC)

| inputs | AUC | right | top 20% right |
|---|---|---|---|
| B+C | 0.5192 | 51.5% | 52.5% |
| B+D | 0.5185 | 51.6% | 52.0% |
| B+M | 0.5163 | 51.4% | 51.9% |
| B+N | 0.5107 | 50.9% | 51.6% |
| B | 0.5181 | 51.5% | 52.1% |
| B+C+D+M+N | 0.5125 | 51.0% | 51.6% |

### 15-minute label (secondary, not gated)

| model | AUC | right | top 20% right |
|---|---|---|---|
| M2-LOG | 0.5315 | 52.3% | 55.1% |
| M3-GBM | 0.5255 | 52.1% | 53.8% |

### Money test in the walk-forward (M2-LOG, ATM option, 30 minutes, 1 lot, real fills and charges)

| keep top X% | trades | net | per trade | won | direction right | quarters > 0 |
|---|---|---|---|---|---|---|
| 2% | 2,270 | Rs -40,058 | Rs -18 | 41.2% | 57.8% | 6 of 13 |
| 5% | 4,673 | Rs -243,453 | Rs -52 | 41.9% | 56.2% | 2 of 13 |
| 10% | 7,869 | Rs -455,606 | Rs -58 | 41.9% | 54.9% | 3 of 13 |
| 20% | 12,620 | Rs -735,265 | Rs -58 | 42.1% | 54.8% | 2 of 13 |

X chosen on the design: 2%.

### The literature rules, design

| rule | calls | right | p | option trades | net | per trade |
|---|---|---|---|---|---|---|
| H1a | 3,137 | 52.5% | 0.024 | 2,801 | Rs -307,224 | Rs -110 |
| H1b | 2,575 | 49.0% | 0.817 | 2,574 | Rs -244,596 | Rs -95 |
| H2 | 555 | 40.4% | 1.000 | 555 | Rs -311,119 | Rs -561 |
| H3 | 13,018 | 48.9% | 0.968 | 11,788 | Rs -1,242,849 | Rs -105 |
| H4 | 13,435 | 51.5% | 0.001 | 10,715 | Rs -700,948 | Rs -65 |
| H5 | 1,430 | 50.8% | 0.349 | 1,258 | Rs -144,979 | Rs -115 |
| H6a | 7,189 | 48.8% | 0.908 | 7,187 | Rs -1,048,142 | Rs -146 |
| H6b | 9,484 | 51.0% | 0.113 | 9,486 | Rs -566,042 | Rs -60 |

H2 (expiry day) by era: before 20 Nov 2024: 386 calls, 40.4% right, Rs -190,545; 20 Nov 2024 - 3 Jul 2025: 78 calls, 38.5% right, Rs -81,155; after 3 Jul 2025: 91 calls, 41.8% right, Rs -39,418.

## Holdout, read once (A = 1 Apr - 5 Oct 2026, a second look; B = 6 Oct - 13 Nov 2026, fresh)

| model | A + B n | AUC | p | top 20% right | A AUC / top 20% | B AUC / top 20% | vs M1 (AUC diff, p) |
|---|---|---|---|---|---|---|---|
| M1-LOG-B | 32,791 | 0.5098 | 0.1220 | 51.6% | 0.5125 / 51.9% | 0.4887 / 50.3% | - |
| M2-LOG | 32,791 | 0.5130 | 0.0471 | 52.2% | 0.5149 / 53.0% | 0.4866 / 49.7% | +0.0031, 0.193 |
| M3-GBM | 32,791 | 0.4964 | 0.6548 | 49.1% | 0.5005 / 49.9% | 0.4617 / 47.5% | -0.0134, 0.920 |
| M4-DEEP | 32,791 | 0.5147 | 0.0355 | 52.2% | 0.5135 / 52.0% | 0.5067 / 52.3% | +0.0048, 0.160 |
| M5-SEQ | 32,791 | 0.5205 | 0.0072 | 53.4% | 0.5254 / 53.8% | 0.4819 / 52.3% | +0.0106, 0.020 |

### Selective prediction on the holdout (A + B)

| model | top 100% | top 50% | top 30% | top 20% | top 10% | top 5% | top 2% | top 1% |
|---|---|---|---|---|---|---|---|---|
| M1-LOG-B | 50.4% (32,791) | 51.0% (16,396) | 51.6% (9,838) | 51.6% (6,559) | 52.6% (3,280) | 54.7% (1,640) | 55.5% (656) | 57.0% (328) |
| M2-LOG | 50.8% (32,791) | 51.5% (16,396) | 51.9% (9,838) | 52.2% (6,559) | 52.5% (3,280) | 53.0% (1,640) | 54.7% (656) | 60.4% (328) |
| M3-GBM | 49.7% (32,791) | 49.5% (16,396) | 50.0% (9,838) | 49.1% (6,559) | 49.4% (3,280) | 48.6% (1,640) | 50.0% (656) | 50.3% (328) |
| M4-DEEP | 51.3% (32,791) | 51.4% (16,396) | 52.0% (9,838) | 52.2% (6,559) | 52.4% (3,280) | 54.5% (1,640) | 56.6% (656) | 56.4% (328) |
| M5-SEQ | 51.4% (32,791) | 52.2% (16,396) | 52.8% (9,838) | 53.4% (6,559) | 53.0% (3,280) | 52.9% (1,640) | 54.9% (656) | 57.3% (328) |

### Money test on the holdout (M2-LOG, top 2%)

| window | trades | net | per trade | won | direction right |
|---|---|---|---|---|---|
| A+B | 177 | Rs 8,629 | Rs 49 | 49.7% | 59.9% |
| A | 141 | Rs 16,002 | Rs 113 | 49.6% | 60.3% |
| B | 36 | Rs -7,373 | Rs -205 | 50.0% | 58.3% |

Random-side twin p (A + B): 0.030.

### The literature rules, holdout

| rule | A + B calls | right | p | trades | net | A right | B right |
|---|---|---|---|---|---|---|---|
| H1a | 462 | 48.5% | 0.672 | 462 | Rs -87,367 | 48.6% | 48.1% |
| H1b | 462 | 50.6% | 0.410 | 462 | Rs -91,979 | 51.2% | 48.1% |
| H2 | 73 | 52.1% | 0.362 | 73 | Rs -5,948 | 55.0% | 38.5% |
| H3 | 2,667 | 49.8% | 0.562 | 2,602 | Rs -288,463 | 49.6% | 50.5% |
| H4 | 1,884 | 52.2% | 0.044 | 1,819 | Rs -62,229 | 51.6% | 55.2% |
| H5 | 229 | 50.2% | 0.482 | 229 | Rs -29,786 | 48.9% | 56.1% |
| H6a | 2,636 | 51.4% | 0.163 | 2,637 | Rs -5,866 | 51.6% | 50.5% |
| H6b | 2,622 | 50.4% | 0.405 | 2,622 | Rs -178,294 | 49.7% | 53.6% |

## Gates (BH over m = 4,935)

| test | p | q | pass | why not |
|---|---|---|---|---|
| T1-LOG | 0.0471 | 1.000 | no | holdout AUC 0.5130 < 0.53; holdout top-20% right 52.2% < 55%; fresh months (B) top-20% right 49.7% < 53%; not above the baseline M1-LOG-B (AUC difference +0.0031, p 0.193); walk-forward top-20% >= 55% in 7 of 13 quarters < 9; BH q 1 > 0.1 |
| T1-GBM | 0.6548 | 1.000 | no | holdout AUC not above 0.5 (p 0.6548); holdout AUC 0.4964 < 0.53; holdout top-20% right 49.1% < 55%; fresh months (B) top-20% right 47.5% < 53%; not above the baseline M1-LOG-B (AUC difference -0.0134, p 0.920); walk-forward top-20% >= 55% in 3 of 13 quarters < 9; BH q 1 > 0.1 |
| T1-DEEP | 0.0355 | 1.000 | no | holdout AUC 0.5147 < 0.53; holdout top-20% right 52.2% < 55%; fresh months (B) top-20% right 52.3% < 53%; not above the baseline M1-LOG-B (AUC difference +0.0048, p 0.160); walk-forward top-20% >= 55% in 6 of 13 quarters < 9; BH q 1 > 0.1 |
| T1-SEQ | 0.0072 | 1.000 | no | holdout AUC 0.5205 < 0.53; holdout top-20% right 53.4% < 55%; fresh months (B) top-20% right 52.3% < 53%; walk-forward top-20% >= 55% in 4 of 13 quarters < 9; BH q 1 > 0.1 |
| T2-MONEY | 0.0305 | 1.000 | no | net design Rs -40,058 <= 0; net B Rs -7,373 <= 0; net > 0 in 6 of 13 design quarters < 8; BH q 1 > 0.1 |
| T3-H1a | 0.6720 | 1.000 | no | holdout share right 48.5% (p 0.672); holdout share right 48.5% < 53%; design option net Rs -307,224 <= 0; holdout option net Rs -87,367 <= 0; BH q 1 > 0.1 |
| T3-H1b | 0.4095 | 1.000 | no | design share right 49.0% (p 0.817); holdout share right 50.6% (p 0.410); holdout share right 50.6% < 53%; design option net Rs -244,596 <= 0; holdout option net Rs -91,979 <= 0; BH q 1 > 0.1 |
| T3-H2 | 0.3622 | 1.000 | no | design share right 40.4% (p 1.000); holdout share right 52.1% (p 0.362); holdout share right 52.1% < 53%; design option net Rs -311,119 <= 0; holdout option net Rs -5,948 <= 0; BH q 1 > 0.1 |
| T3-H3 | 0.5621 | 1.000 | no | design share right 48.9% (p 0.968); holdout share right 49.8% (p 0.562); holdout share right 49.8% < 53%; design option net Rs -1,242,849 <= 0; holdout option net Rs -288,463 <= 0; BH q 1 > 0.1 |
| T3-H4 | 0.0435 | 1.000 | no | holdout share right 52.2% < 53%; design option net Rs -700,948 <= 0; holdout option net Rs -62,229 <= 0; BH q 1 > 0.1 |
| T3-H5 | 0.4822 | 1.000 | no | design share right 50.8% (p 0.349); holdout share right 50.2% (p 0.482); holdout share right 50.2% < 53%; design option net Rs -144,979 <= 0; holdout option net Rs -29,786 <= 0; BH q 1 > 0.1 |
| T3-H6a | 0.1634 | 1.000 | no | design share right 48.8% (p 0.908); holdout share right 51.4% (p 0.163); holdout share right 51.4% < 53%; design option net Rs -1,048,142 <= 0; holdout option net Rs -5,866 <= 0; BH q 1 > 0.1 |
| T3-H6b | 0.4047 | 1.000 | no | design share right 51.0% (p 0.113); holdout share right 50.4% (p 0.405); holdout share right 50.4% < 53%; design option net Rs -566,042 <= 0; holdout option net Rs -178,294 <= 0; BH q 1 > 0.1 |

**Passed: 0 of 13.**
