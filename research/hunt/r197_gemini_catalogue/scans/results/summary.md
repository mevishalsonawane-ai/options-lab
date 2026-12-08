# R197 scans: Gemini's suites 5, 6 and 7 re-tested

Pre-registration: `PREREG.md` (written before any number). 1 lot, R29's fills and `Costs("app")` charges, ATM option bought at the next minute's open. Signal source: the index's own bars (suite 7's flow-only arm reads the option chain: labelled, not the default rule). Suites 5-6: design Jul 2024 - Dec 2025, holdout Jan - Oct 2026 (read by many earlier studies: weak); suite 7: Nov 2024 - Oct 2026. **1 - 13 Nov 2026 (9 sessions) is the only out-of-sample period** and is shown on its own. Holdout reads by this script: 1. BH across all 95 variants tried here.

## Suite 5: Bollinger Band breakout (25, 2.25 SD, 5-minute index bars, 5 indices, X1) - 6 kill tests

Breaks found: 8300.

| | trades | win | net | PF | max DD | day-t |
|---|---|---|---|---|---|---|
| X1 1x, design | 4107 | 49.4% | -Rs 335,381 | 0.87 | Rs 408,957 | -2.25 |
| X1 1x, holdout | 2252 | 58.0% | Rs 7,389 | 1.00 | Rs 176,175 | 0.06 |
| X1 1x, full | 6359 | 52.4% | -Rs 327,993 | 0.92 | Rs 408,957 | -1.68 |
| X1 1x, oos_nov | 96 | 65.6% | Rs 12,197 | 1.19 | Rs 6,033 | 0.81 |

| kill test | result | numbers |
|---|---|---|
| 1 cost stress (spread and charges x1 / x2 / x3) | FAIL | full: -Rs 327,993 / -Rs 882,973 / -Rs 1,438,657 (6359 / 6359 / 6358 trades) |
| 2 X1 vs X4 | FAIL | X1 -Rs 327,993 (6359), X4 Rs 217,571 (6313) |
| 3 49-cell surface | FAIL | 11 of 49 cells net > 0; base's 8 neighbours' median -Rs 297,024 |
| 4 design vs holdout sign | FAIL | design -Rs 335,381 (4107), holdout Rs 7,389 (2252) |
| 5 100 random twins | PASS | real -Rs 327,993 on 6359 trades; twins median -Rs 872,320 (5th-95th -Rs 1,098,137 .. -Rs 677,569); percentile 100 |
| 6 survives all | FAIL | |

Reading: test 5 passes only in the narrow sense written in PREREG (the real rule loses less than random entries, which pay the spread and time decay at random); the rule itself loses money at 1x. X4 is positive on the full window, so the exit, not the break, decides the sign.

By index (X1, full window):

| | trades | win | net | PF | max DD | day-t |
|---|---|---|---|---|---|---|
| NIFTY | 1293 | 46.1% | -Rs 124,955 | 0.85 | Rs 145,533 | -2.26 |
| BANKNIFTY | 1266 | 54.9% | -Rs 26,153 | 0.97 | Rs 98,475 | -0.43 |
| FINNIFTY | 1196 | 53.4% | -Rs 18,997 | 0.97 | Rs 103,901 | -0.34 |
| MIDCPNIFTY | 1330 | 61.4% | -Rs 57,796 | 0.94 | Rs 95,849 | -0.72 |
| SENSEX | 1274 | 46.1% | -Rs 100,092 | 0.87 | Rs 113,945 | -1.92 |

Secondary: the same rule on raw 1-minute bars (X1):

| | trades | win | net | PF | max DD | day-t |
|---|---|---|---|---|---|---|
| design | 5601 | 49.1% | -Rs 635,069 | 0.83 | Rs 650,638 | -4.26 |
| holdout | 3073 | 55.2% | -Rs 244,878 | 0.89 | Rs 300,650 | -1.70 |
| full | 8674 | 51.3% | -Rs 879,947 | 0.85 | Rs 913,467 | -4.25 |
| oos_nov | 138 | 50.0% | -Rs 68,180 | 0.56 | Rs 68,180 | -1.49 |

Surface (full-window net, X1, 1x; rows = length, columns = SD multiplier):

| length | 1.50 | 1.75 | 2.00 | 2.25 | 2.50 | 2.75 | 3.00 |
|---|---|---|---|---|---|---|---|
| 10 | -943,580 | -829,439 | -653,823 | -532,481 | -148,026 | 122,537 | 0 |
| 15 | -977,480 | -845,532 | -739,967 | -486,566 | -413,288 | -56,238 | 101,584 |
| 20 | -840,809 | -684,860 | -583,932 | -386,618 | -248,592 | -86,912 | 160,054 |
| 25 | -951,603 | -823,577 | -535,770 | -327,993 | -96,971 | -3,946 | 247,946 |
| 30 | -816,054 | -587,739 | -345,455 | -128,166 | -67,375 | 94,169 | 260,251 |
| 35 | -884,761 | -510,942 | -170,806 | -107,231 | -87,928 | 186,836 | 255,912 |
| 40 | -739,811 | -500,828 | -83,866 | -26,589 | 138,891 | 143,266 | 242,312 |

## Suite 6: alternative scans (screen: PF > 1.30, day-t >= 2.0, max DD <= Rs 40k on Jul 2024 - Oct 2026; a standalone pass also needs net > 0 in design and holdout and BH q <= 0.10)

| variant | trades | net full | PF | day-t | max DD | design | holdout | 1-13 Nov (trades) | screen | q | arm? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| ORB_APP | 1290 | -Rs 202,992 | 0.771 | -4.7 | Rs 209,982 | -Rs 140,828 | -Rs 62,164 | -Rs 3,082 (22) | FAIL | 1.0 | no |
| ORB_APP5 | 6446 | -Rs 1,119,916 | 0.732 | -8.917 | Rs 1,121,108 | -Rs 666,620 | -Rs 453,296 | -Rs 24,732 (99) | FAIL | 1.0 | no |
| ORB15_PTS_F | 2760 | -Rs 382,034 | 0.777 | -4.722 | Rs 398,390 | -Rs 217,831 | -Rs 164,203 | -Rs 5,148 (43) | FAIL | 1.0 | no |
| ORB15_X1_F | 2760 | -Rs 403,987 | 0.804 | -3.012 | Rs 427,610 | -Rs 298,112 | -Rs 105,874 | -Rs 14,393 (43) | FAIL | 1.0 | no |
| ORB15_X4_F | 2760 | -Rs 395,307 | 0.808 | -2.563 | Rs 426,683 | -Rs 233,258 | -Rs 162,049 | Rs 9,531 (43) | FAIL | 1.0 | no |
| ORB15_PTS_R | 7733 | -Rs 1,300,660 | 0.735 | -9.12 | Rs 1,324,520 | -Rs 712,713 | -Rs 587,947 | -Rs 32,323 (118) | FAIL | 1.0 | no |
| ORB15_X1_R | 7766 | -Rs 1,265,349 | 0.774 | -5.556 | Rs 1,276,699 | -Rs 769,555 | -Rs 495,794 | -Rs 13,697 (113) | FAIL | 1.0 | no |
| ORB15_X4_R | 7851 | -Rs 1,184,014 | 0.776 | -4.893 | Rs 1,190,664 | -Rs 644,103 | -Rs 539,911 | -Rs 22,230 (111) | FAIL | 1.0 | no |
| ORB30_PTS_F | 2626 | -Rs 428,285 | 0.742 | -5.411 | Rs 446,899 | -Rs 272,332 | -Rs 155,953 | -Rs 16,615 (42) | FAIL | 1.0 | no |
| ORB30_X1_F | 2626 | -Rs 394,201 | 0.791 | -3.114 | Rs 424,827 | -Rs 292,378 | -Rs 101,823 | -Rs 14,970 (42) | FAIL | 1.0 | no |
| ORB30_X4_F | 2626 | -Rs 435,810 | 0.769 | -3.129 | Rs 487,427 | -Rs 303,650 | -Rs 132,160 | -Rs 12,833 (42) | FAIL | 1.0 | no |
| ORB30_PTS_R | 7065 | -Rs 1,174,685 | 0.737 | -8.583 | Rs 1,200,420 | -Rs 685,460 | -Rs 489,224 | -Rs 58,777 (113) | FAIL | 1.0 | no |
| ORB30_X1_R | 7092 | -Rs 1,091,876 | 0.78 | -5.119 | Rs 1,149,003 | -Rs 772,010 | -Rs 319,866 | -Rs 45,437 (104) | FAIL | 1.0 | no |
| ORB30_X4_R | 7210 | -Rs 1,100,073 | 0.765 | -4.919 | Rs 1,143,055 | -Rs 745,497 | -Rs 354,576 | -Rs 42,756 (104) | FAIL | 1.0 | no |
| ORB50_PTS_F | 2467 | -Rs 345,362 | 0.774 | -4.593 | Rs 375,154 | -Rs 189,370 | -Rs 155,992 | -Rs 27,714 (40) | FAIL | 1.0 | no |
| ORB50_X1_F | 2467 | -Rs 361,982 | 0.79 | -2.999 | Rs 408,580 | -Rs 204,736 | -Rs 157,246 | -Rs 49,946 (40) | FAIL | 1.0 | no |
| ORB50_X4_F | 2467 | -Rs 350,263 | 0.79 | -2.533 | Rs 380,676 | -Rs 139,797 | -Rs 210,467 | -Rs 41,297 (40) | FAIL | 1.0 | no |
| ORB50_PTS_R | 6384 | -Rs 995,622 | 0.751 | -7.685 | Rs 1,012,166 | -Rs 621,676 | -Rs 373,946 | -Rs 44,055 (99) | FAIL | 1.0 | no |
| ORB50_X1_R | 6387 | -Rs 841,251 | 0.806 | -4.189 | Rs 868,321 | -Rs 511,042 | -Rs 330,209 | -Rs 45,552 (93) | FAIL | 1.0 | no |
| ORB50_X4_R | 6559 | -Rs 796,812 | 0.802 | -3.734 | Rs 838,939 | -Rs 563,014 | -Rs 233,798 | -Rs 46,386 (92) | FAIL | 1.0 | no |
| DT_N2_k0.3_X1 | 2691 | -Rs 348,103 | 0.832 | -2.768 | Rs 381,904 | -Rs 244,444 | -Rs 103,660 | -Rs 26,903 (43) | FAIL | 1.0 | no |
| DT_N2_k0.3_X4 | 2697 | -Rs 173,788 | 0.919 | -1.072 | Rs 230,270 | -Rs 197,129 | Rs 23,341 | -Rs 38,092 (43) | FAIL | 1.0 | no |
| DT_N2_k0.5_X1 | 1626 | -Rs 21,324 | 0.981 | -0.213 | Rs 105,770 | -Rs 55,950 | Rs 34,626 | -Rs 8,901 (14) | FAIL | 1.0 | no |
| DT_N2_k0.5_X4 | 1626 | Rs 57,442 | 1.051 | 0.454 | Rs 86,837 | -Rs 16,998 | Rs 74,439 | -Rs 3,181 (14) | FAIL | 1.0 | no |
| DT_N2_k0.7_X1 | 972 | Rs 60,254 | 1.091 | 0.807 | Rs 62,786 | -Rs 3,985 | Rs 64,239 | Rs 8,736 (8) | FAIL | 0.9405 | no |
| DT_N2_k0.7_X4 | 972 | -Rs 2,703 | 0.996 | -0.03 | Rs 89,104 | -Rs 76,230 | Rs 73,527 | Rs 6,722 (8) | FAIL | 1.0 | no |
| DT_N4_k0.3_X1 | 1731 | -Rs 30,054 | 0.975 | -0.297 | Rs 147,996 | -Rs 70,295 | Rs 40,241 | -Rs 6,106 (9) | FAIL | 1.0 | no |
| DT_N4_k0.3_X4 | 1731 | -Rs 70,705 | 0.943 | -0.609 | Rs 173,155 | -Rs 144,275 | Rs 73,570 | Rs 66 (9) | FAIL | 1.0 | no |
| DT_N4_k0.5_X1 | 733 | -Rs 2,202 | 0.996 | -0.034 | Rs 67,687 | -Rs 29,370 | Rs 27,168 | -Rs 9,928 (3) | FAIL | 1.0 | no |
| DT_N4_k0.5_X4 | 733 | -Rs 68,826 | 0.883 | -0.789 | Rs 122,978 | -Rs 83,638 | Rs 14,812 | -Rs 7,604 (3) | FAIL | 1.0 | no |
| DT_N4_k0.7_X1 | 323 | -Rs 12,547 | 0.95 | -0.3 | Rs 37,981 | -Rs 1,881 | -Rs 10,666 | Rs 0 (0) | FAIL | 1.0 | no |
| DT_N4_k0.7_X4 | 323 | -Rs 52,459 | 0.811 | -0.984 | Rs 92,233 | -Rs 56,897 | Rs 4,438 | Rs 0 (0) | FAIL | 1.0 | no |

Reading: ORB_APP takes more trades than R169's ORB (1,290 here on Jul 2024 - Oct 2026 vs R169's 231 in Apr 2025 - Mar 2026) because this rebuild lets it re-enter after an exit (the app's cool-down, cap 3 a day) and uses R29's fills; the first-break-only rows (F) are the closer read of one-trade-a-day, and they lose too.

S10: skipped. no definition of 'own-expiry DTE=0 vs non-expiry DTE>=1' in research/ or TODO.md (S10 there = R65 step trail, h40 rollover, R131 OTE, R139 BOS, TODO manual-trade learning).

## Suite 7: regimes and order flow (Nov 2024 - Oct 2026)

Regime thresholds (design Nov 2024 - Dec 2025, 5 indices pooled): {"er_hi": 0.177, "er_lo": 0.079, "cash_med": 0.456, "range_med": 0.953}; index-days by end-of-day label: {"trending": 761, "mixed": 1188, "sideways": 516}.

End-of-day labels use the whole day (look-ahead, descriptive only); 'so far' labels use only the minutes up to the trade's signal (tradable).

| arm | label kind | label | trades | win | net | PF | net / trade |
|---|---|---|---|---|---|---|---|
| R72_A0 | all | all | 4104 | 44.6% | Rs 294,933 | 1.105 | Rs 72 |
| | eod | trending | 1445 | 51.3% | Rs 631,175 | 1.772 | Rs 437 |
| | eod | mixed | 1924 | 43.1% | -Rs 97,271 | 0.935 | -Rs 51 |
| | eod | sideways | 735 | 35.4% | -Rs 238,971 | 0.508 | -Rs 325 |
| | sofar | trending | 1209 | 43.4% | Rs 25,457 | 1.028 | Rs 21 |
| | sofar | mixed | 2380 | 45.4% | Rs 283,080 | 1.174 | Rs 119 |
| | sofar | sideways | 515 | 43.7% | -Rs 13,603 | 0.948 | -Rs 26 |
| R72_D | all | all | 200 | 65.0% | Rs 42,740 | 1.358 | Rs 214 |
| | eod | trending | 81 | 69.1% | Rs 30,660 | 1.761 | Rs 379 |
| | eod | mixed | 89 | 64.0% | Rs 17,336 | 1.302 | Rs 195 |
| | eod | sideways | 30 | 56.7% | -Rs 5,257 | 0.756 | -Rs 175 |
| | sofar | trending | 113 | 66.4% | Rs 14,272 | 1.194 | Rs 126 |
| | sofar | mixed | 80 | 62.5% | Rs 24,935 | 1.562 | Rs 312 |
| | sofar | sideways | 7 | 71.4% | Rs 3,533 | 3.781 | Rs 505 |
| R72_B2x | all | all | 786 | 64.9% | Rs 183,791 | 1.355 | Rs 234 |
| | eod | trending | 389 | 68.6% | Rs 196,928 | 2.084 | Rs 506 |
| | eod | mixed | 332 | 63.9% | Rs 4,443 | 1.015 | Rs 13 |
| | eod | sideways | 65 | 47.7% | -Rs 17,580 | 0.62 | -Rs 270 |
| | sofar | trending | 402 | 61.9% | Rs 52,236 | 1.18 | Rs 130 |
| | sofar | mixed | 354 | 68.4% | Rs 119,317 | 1.549 | Rs 337 |
| | sofar | sideways | 30 | 63.3% | Rs 12,238 | 2.387 | Rs 408 |
| R72_F1 | all | all | 520 | 69.2% | Rs 219,059 | 1.739 | Rs 421 |
| | eod | trending | 257 | 73.5% | Rs 197,756 | 3.212 | Rs 769 |
| | eod | mixed | 221 | 68.3% | Rs 28,057 | 1.155 | Rs 127 |
| | eod | sideways | 42 | 47.6% | -Rs 6,754 | 0.743 | -Rs 161 |
| | sofar | trending | 274 | 67.5% | Rs 107,372 | 1.654 | Rs 392 |
| | sofar | mixed | 227 | 71.4% | Rs 104,641 | 1.823 | Rs 461 |
| | sofar | sideways | 19 | 68.4% | Rs 7,046 | 2.388 | Rs 371 |
| R72_F1s | all | all | 315 | 70.8% | Rs 115,790 | 1.63 | Rs 368 |
| | eod | trending | 146 | 75.3% | Rs 108,302 | 3.397 | Rs 742 |
| | eod | mixed | 141 | 68.1% | Rs 3,218 | 1.025 | Rs 23 |
| | eod | sideways | 28 | 60.7% | Rs 4,269 | 1.343 | Rs 152 |
| | sofar | trending | 151 | 68.9% | Rs 46,109 | 1.494 | Rs 305 |
| | sofar | mixed | 153 | 72.5% | Rs 64,591 | 1.731 | Rs 422 |
| | sofar | sideways | 11 | 72.7% | Rs 5,089 | 3.317 | Rs 463 |
| R72_FD | all | all | 151 | 72.2% | Rs 73,577 | 2.135 | Rs 487 |
| | eod | trending | 66 | 74.2% | Rs 39,214 | 2.714 | Rs 594 |
| | eod | mixed | 65 | 75.4% | Rs 33,559 | 2.097 | Rs 516 |
| | eod | sideways | 20 | 55.0% | Rs 804 | 1.071 | Rs 40 |
| | sofar | trending | 85 | 68.2% | Rs 25,798 | 1.601 | Rs 304 |
| | sofar | mixed | 60 | 76.7% | Rs 44,701 | 3.151 | Rs 745 |
| | sofar | sideways | 6 | 83.3% | Rs 3,078 | 3.72 | Rs 513 |
| LIQ_A | all | all | 264 | 71.6% | Rs 93,120 | 1.684 | Rs 353 |
| | eod | trending | 107 | 76.6% | Rs 72,429 | 2.628 | Rs 677 |
| | eod | mixed | 133 | 73.7% | Rs 41,188 | 1.658 | Rs 310 |
| | eod | sideways | 24 | 37.5% | -Rs 20,497 | 0.294 | -Rs 854 |
| | sofar | trending | 135 | 75.6% | Rs 47,921 | 1.68 | Rs 355 |
| | sofar | mixed | 107 | 68.2% | Rs 36,724 | 1.649 | Rs 343 |
| | sofar | sideways | 22 | 63.6% | Rs 8,475 | 1.938 | Rs 385 |
| LIQ_FK | all | all | 162 | 75.9% | Rs 91,232 | 2.224 | Rs 563 |
| | eod | trending | 63 | 87.3% | Rs 71,800 | 5.081 | Rs 1,140 |
| | eod | mixed | 82 | 73.2% | Rs 29,318 | 1.739 | Rs 358 |
| | eod | sideways | 17 | 47.1% | -Rs 9,886 | 0.427 | -Rs 582 |
| | sofar | trending | 93 | 81.7% | Rs 56,107 | 2.304 | Rs 603 |
| | sofar | mixed | 59 | 69.5% | Rs 29,220 | 2.039 | Rs 495 |
| | sofar | sideways | 10 | 60.0% | Rs 5,905 | 2.764 | Rs 590 |
| PR19_FK | all | all | 682 | 70.8% | Rs 310,291 | 1.837 | Rs 455 |
| | eod | trending | 320 | 76.2% | Rs 269,555 | 3.519 | Rs 842 |
| | eod | mixed | 303 | 69.6% | Rs 57,375 | 1.26 | Rs 189 |
| | eod | sideways | 59 | 47.5% | -Rs 16,640 | 0.618 | -Rs 282 |
| | sofar | trending | 367 | 71.1% | Rs 163,478 | 1.789 | Rs 445 |
| | sofar | mixed | 286 | 71.0% | Rs 133,861 | 1.862 | Rs 468 |
| | sofar | sideways | 29 | 65.5% | Rs 12,951 | 2.538 | Rs 447 |

Reading: on end-of-day labels both arms earn most of their money on trending days and lose on sideways days (PR 19 + FK: trending 320 trades +Rs 2.70 lakh, sideways 59 trades -Rs 16,640), but that label needs the whole day. On the tradable 'so far' label the split disappears (sideways-so-far is small and positive), so no regime switch built from these three measures would have kept the trending-day money and dropped the sideways losses.

Flow as a filter (keep a trade only when the 15-minute option flow at its signal agrees with its side):

| arm | unfiltered full (N) | kept full (N) | filter's lift, full | kept holdout (N) | kept 1-13 Nov (N) | flow agrees with side | no flow data |
|---|---|---|---|---|---|---|---|
| R72_A0 | Rs 294,933 (4104) | Rs 228,253 (3716) | -Rs 66,680 | Rs 323,356 (1560) | -Rs 25,236 (91) | 90.8% of 4201 | 7 |
| R72_D | Rs 42,740 (200) | Rs 43,664 (197) | Rs 924 | Rs 31,866 (84) | -Rs 8,659 (6) | 98.5% of 206 | 0 |
| R72_B2x | Rs 183,791 (786) | Rs 176,348 (778) | -Rs 7,443 | Rs 117,877 (350) | -Rs 10,075 (13) | 99.0% of 799 | 0 |
| R72_F1 | Rs 219,059 (520) | Rs 209,612 (515) | -Rs 9,447 | Rs 107,605 (213) | -Rs 6,545 (5) | 99.1% of 525 | 0 |
| R72_F1s | Rs 115,790 (315) | Rs 107,716 (312) | -Rs 8,074 | Rs 58,873 (126) | -Rs 6,545 (5) | 99.1% of 320 | 0 |
| R72_FD | Rs 73,577 (151) | Rs 69,851 (149) | -Rs 3,726 | Rs 34,323 (57) | -Rs 5,013 (3) | 98.7% of 154 | 0 |
| LIQ_A | Rs 93,120 (264) | Rs 86,317 (251) | -Rs 6,803 | Rs 19,731 (116) | Rs 1,245 (1) | 95.1% of 265 | 0 |
| LIQ_FK | Rs 91,232 (162) | Rs 83,773 (151) | -Rs 7,459 | Rs 35,499 (62) | Rs 0 (0) | 93.2% of 162 | 0 |
| PR19_FK | Rs 310,291 (682) | Rs 293,385 (666) | -Rs 16,906 | Rs 143,104 (275) | -Rs 6,545 (5) | 97.7% of 687 | 0 |

Reading: tick-rule flow (buyer volume = the option's price rose that minute) mostly restates the index move: at an index break up, the CE rose and the PE fell, so the score agrees with the side 91-99% of the time. It adds no independent information, and the filter removes a few trades and lowers net in 8 of 9 lists.

Flow-only arm (signal from the option chain's own volume and OI: NOT the default rule; X1, MS slots):

| | trades | win | net | PF | max DD | day-t |
|---|---|---|---|---|---|---|
| FLOW_t0.10 design | 4314 | 54.5% | -Rs 638,462 | 0.81 | Rs 643,066 | -4.00 |
| FLOW_t0.10 holdout | 3072 | 55.3% | -Rs 422,408 | 0.82 | Rs 518,275 | -3.22 |
| FLOW_t0.10 full | 7386 | 54.9% | -Rs 1,060,870 | 0.81 | Rs 1,134,345 | -5.14 |
| FLOW_t0.10 oos_nov | 140 | 67.1% | -Rs 12,258 | 0.90 | Rs 37,587 | -0.51 |
| FLOW_t0.10: screen FAIL, stands in for R72 / Liquidity: no | | | | | | |
| FLOW_t0.20 design | 4312 | 53.5% | -Rs 727,273 | 0.78 | Rs 734,052 | -4.59 |
| FLOW_t0.20 holdout | 3072 | 55.0% | -Rs 532,825 | 0.78 | Rs 603,338 | -3.96 |
| FLOW_t0.20 full | 7384 | 54.1% | -Rs 1,260,098 | 0.78 | Rs 1,306,113 | -6.07 |
| FLOW_t0.20 oos_nov | 140 | 60.7% | -Rs 35,747 | 0.72 | Rs 65,529 | -1.03 |
| FLOW_t0.20: screen FAIL, stands in for R72 / Liquidity: no | | | | | | |
| FLOW_t0.30 design | 4306 | 53.8% | -Rs 530,261 | 0.83 | Rs 543,008 | -3.63 |
| FLOW_t0.30 holdout | 3071 | 54.7% | -Rs 510,224 | 0.79 | Rs 595,910 | -3.93 |
| FLOW_t0.30 full | 7377 | 54.1% | -Rs 1,040,486 | 0.81 | Rs 1,097,606 | -5.33 |
| FLOW_t0.30 oos_nov | 139 | 61.2% | -Rs 14,122 | 0.88 | Rs 38,708 | -0.42 |
| FLOW_t0.30: screen FAIL, stands in for R72 / Liquidity: no | | | | | | |

## BH (all variants)

Variants passing every gate: S7_filter_R72_F1, S7_filter_R72_F1s, S7_filter_R72_FD, S7_filter_LIQ_A, S7_filter_LIQ_FK, S7_filter_PR19_FK.

The only rows that pass are the S7_filter rows: they are R196's R72 / Liquidity trade lists (already chosen on this window by PR 19, so in sample) with 1-5% of trades removed by the flow filter, and the filter lowers their net. They are not new arms and are not evidence for the filter. No suite 5, suite 6 or flow-only variant passes.

