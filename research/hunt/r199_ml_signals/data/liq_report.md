# R199 Liquidity 15+5 dataset (data only; no model, no feature-label numbers)

Written 30 Nov 2026 for Boss by `liqdata.py` (PREREG.md, Amendment B). One row per raw signal of R197 fk_liq's 10
books (room, no expiry-day entry, sessions >= 300 minutes; no wick / straddle / FK gate, no walk) that has an option
print at its entry minute, 1 Aug 2021 - 13 Nov 2026. Signal source: the index; only the option is bought (ATM; 1-ITM
as a second label set). Dataset: `~/.cache/iraalgo/r199/liq_dataset.parquet` (outside git), 3,937 rows x 93 columns.

## Funnel per era

| era | dates | signals (10 books) | short-day book-days | room fails | expiry day | candidates | no option minute | rows |
|---|---|---|---|---|---|---|---|---|
| a | 2021-08-01 - 2023-12-31 | 3,648 | 62 | 1,517 | 321 | 1,748 | 608 | 1,140 |
| b | 2024-01-01 - 2024-06-30 | 928 | 20 | 312 | 126 | 470 | 0 | 470 |
| c | 2024-07-01 - 2026-11-13 | 4,362 | 20 | 1,656 | 339 | 2,347 | 20 | 2,327 |

Each era's levels start from its own history (as R196 / R198). Indices with no options yet (SENSEX before May
2023, MIDCPNIFTY's thin 2022, FINNIFTY's thin 2021) lose their candidates as "no option minute"; on such days R29's
expiry detection has no series, so an expiry-day signal there is dropped as no option rather than as expiry day.

## Rows per year and index

| year | BANKNIFTY | FINNIFTY | MIDCPNIFTY | NIFTY | SENSEX | all |
|---|---|---|---|---|---|---|
| 2021 | 57 | 19 | 0 | 59 | 0 | 135 |
| 2022 | 168 | 118 | 1 | 148 | 0 | 435 |
| 2023 | 164 | 145 | 78 | 118 | 65 | 570 |
| 2024 | 207 | 170 | 182 | 207 | 179 | 945 |
| 2025 | 244 | 177 | 205 | 161 | 169 | 956 |
| 2026 | 222 | 170 | 212 | 160 | 132 | 896 |
| all | 1062 | 799 | 678 | 853 | 545 | 3937 |

## Rows per year and book

| year | BN15 | BN5 | FIN30 | FIN5 | MID15 | MID5 | NIFTY15 | NIFTY5 | SENSEX15 | SENSEX5 | all |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 13 | 44 | 4 | 15 | 0 | 0 | 17 | 42 | 0 | 0 | 135 |
| 2022 | 41 | 127 | 18 | 100 | 0 | 1 | 37 | 111 | 0 | 0 | 435 |
| 2023 | 40 | 124 | 23 | 122 | 28 | 50 | 36 | 82 | 14 | 51 | 570 |
| 2024 | 60 | 147 | 23 | 147 | 45 | 137 | 63 | 144 | 51 | 128 | 945 |
| 2025 | 59 | 185 | 25 | 152 | 60 | 145 | 41 | 120 | 40 | 129 | 956 |
| 2026 | 56 | 166 | 21 | 149 | 58 | 154 | 43 | 117 | 33 | 99 | 896 |
| all | 269 | 793 | 114 | 685 | 191 | 487 | 237 | 616 | 138 | 407 | 3937 |

## Candidates dropped for no option minute (or no ATM strike)

| year | FINNIFTY | MIDCPNIFTY | SENSEX | all |
|---|---|---|---|---|
| 2021 | 39 | 0 | 68 | 107 |
| 2022 | 26 | 157 | 181 | 364 |
| 2023 | 0 | 76 | 61 | 137 |
| 2025 | 4 | 0 | 0 | 4 |
| 2026 | 16 | 0 | 0 | 16 |
| all | 85 | 233 | 310 | 628 |

Reasons: no_atm_strike 601, no_option_minute 27.

## Share missing per feature (NaN), by era

| feature | a | b | c | all |
|---|---|---|---|---|
| book_atr_pct | 0.000 | 0.000 | 0.000 | 0.000 |
| break_atr | 0.000 | 0.000 | 0.000 | 0.000 |
| opp_wick | 0.000 | 0.000 | 0.000 | 0.000 |
| body_share | 0.000 | 0.000 | 0.000 | 0.000 |
| ret5_dir | 0.212 | 0.174 | 0.182 | 0.190 |
| ret15_dir | 0.345 | 0.291 | 0.309 | 0.317 |
| ret60_dir | 0.475 | 0.428 | 0.486 | 0.476 |
| day_range | 0.000 | 0.000 | 0.000 | 0.000 |
| gap_dir | 0.006 | 0.000 | 0.000 | 0.002 |
| prev_range | 0.000 | 0.000 | 0.000 | 0.000 |
| dist_high | 0.000 | 0.000 | 0.000 | 0.000 |
| dist_low | 0.000 | 0.000 | 0.000 | 0.000 |
| breadth5 | 0.000 | 0.000 | 0.000 | 0.000 |
| breadth15 | 0.000 | 0.000 | 0.000 | 0.000 |
| vix | 0.002 | 0.000 | 0.000 | 0.001 |
| vix_chg | 0.002 | 0.000 | 0.000 | 0.001 |
| atm_iv | 0.001 | 0.000 | 0.000 | 0.000 |
| atm_iv_chg | 0.247 | 0.174 | 0.187 | 0.203 |
| strad_vs_0920 | 0.273 | 0.179 | 0.206 | 0.222 |
| fk_park30 | 0.241 | 0.198 | 0.215 | 0.220 |
| fk_semi30 | 0.346 | 0.291 | 0.309 | 0.318 |
| oi_chg15_own | 0.459 | 0.353 | 0.327 | 0.368 |
| oi_chg15_opp | 0.459 | 0.353 | 0.333 | 0.372 |
| oi_chg30_own | 0.503 | 0.406 | 0.410 | 0.436 |
| oi_chg30_opp | 0.504 | 0.406 | 0.419 | 0.442 |
| pcr3 | 0.170 | 0.113 | 0.032 | 0.082 |
| opt_vol5_lots | 0.000 | 0.000 | 0.000 | 0.000 |
| minute_of_day | 0.000 | 0.000 | 0.000 | 0.000 |
| dte | 0.003 | 0.000 | 0.014 | 0.009 |
| monthly_expiry | 0.003 | 0.000 | 0.014 | 0.009 |
| weekday | 0.000 | 0.000 | 0.000 | 0.000 |
| era_post | 0.000 | 0.000 | 0.000 | 0.000 |
| book_minutes | 0.000 | 0.000 | 0.000 | 0.000 |
| subbar_against_first | 0.000 | 0.000 | 0.000 | 0.000 |
| subbar_gap | 0.000 | 0.000 | 0.000 | 0.000 |
| htf_agree | 0.354 | 0.279 | 0.310 | 0.319 |
| other_book_same_side | 0.000 | 0.000 | 0.000 | 0.000 |

OI and option volume exist only where the lake has those minutes; ret60_dir is NaN in the first hour (it reads
today only); htf_agree is NaN before the first higher-timeframe bar closes; dte is NaN where no later expiry is
known inside the era (the last days of an era).

## Label base rates per year (primary label y = the +30-minute net at 2x cost > 0; ATM, 1 lot, dated charges)

| year | rows | y (ATM) | y (1-ITM) | ret15 > 0 | ret60 > 0 | +30 cut by square-off | X1 2x > 0 | X4 2x > 0 | app (R29 port) 2x > 0 | app engine rows |
|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 135 | 0.407 | 0.444 | 0.370 | 0.393 | 0.000 | 0.489 | 0.400 | 0.415 | 0 |
| 2022 | 435 | 0.416 | 0.431 | 0.400 | 0.418 | 0.000 | 0.478 | 0.414 | 0.405 | 0 |
| 2023 | 570 | 0.412 | 0.431 | 0.418 | 0.386 | 0.000 | 0.430 | 0.414 | 0.442 | 0 |
| 2024 | 945 | 0.428 | 0.441 | 0.413 | 0.421 | 0.000 | 0.497 | 0.428 | 0.472 | 113 |
| 2025 | 956 | 0.497 | 0.497 | 0.475 | 0.471 | 0.000 | 0.624 | 0.497 | 0.517 | 956 |
| 2026 | 896 | 0.464 | 0.469 | 0.469 | 0.441 | 0.000 | 0.604 | 0.464 | 0.364 | 896 |
| all | 3937 | 0.449 | 0.460 | 0.438 | 0.431 | 0.000 | 0.540 | 0.448 | 0.445 | 1965 |

Win shares only (a base rate per label); no rupee total, no feature is compared with a label here.

## Parity (era c, 1 Jul 2024 - 13 Nov 2026)

- R197 fk_liq audit, 10 books: 2,347 candidates, 2,327 with an option minute; ours 2,327 rows, 0 rows not in the audit, the 20 audit rows we lack are all ['no_fill']. X1 net (today's charges, 1x) on 2,324 shared filled rows: max difference Rs 0.0.
- R197's pooled 10-book raw one-position walk rebuilt from our rows (trades, net): design ours (754, 46433) vs R197 (754, 46433); jan_oct_2026 ours (438, -20298) vs R197 (438, -20298); nov_2026 ours (11, 3851) vs R197 (11, 3851); jul24_oct26 ours (1192, 26135) vs R197 (1192, 26135).
- R196 variant H (10 books + UP-3 gates, one position): ours (375, 98047) vs R196 (375, 98047).
- Era a: R198's Liq A (Ex-BN 8 books, UP-3, today's charges), from 1 Aug 2021: ours (107, -8013) vs R198 (107, -8013).
- R198's app engine (liqapp.py) priced 1,965 of the 1,965 rows from 20 Nov 2024; its index exits were found for 1,965.

Edge noted: R29's expiry rule needs the next session, so an era's last trading day cannot be found as an expiry
day (29 Dec 2023 in era a, as in R198's own tables; era b's tables run to 12 Jul 2024 to avoid it).

## Columns

- ids: day, signal_minute (bar close, minute of day), t (its last row), entry_row (t + 1), und, book, minutes, side (+1 call / -1 put), seg (era a / b / c), era (pre / post 20 Nov 2024), strike (ATM at t), strike_itm1, lots (1), qty, expiry_day, the signal bar (sig_o/h/l/c), level, target.
- features: book_atr_pct, break_atr, opp_wick, body_share, ret5_dir, ret15_dir, ret60_dir, day_range, gap_dir, prev_range, dist_high, dist_low, breadth5, breadth15, vix, vix_chg, atm_iv, atm_iv_chg, strad_vs_0920, fk_park30, fk_semi30, oi_chg15_own, oi_chg15_opp, oi_chg30_own, oi_chg30_opp, pcr3, opt_vol5_lots, minute_of_day, dte, monthly_expiry, weekday, era_post, book_minutes, subbar_against_first, subbar_gap, htf_agree, other_book_same_side.
- labels (ATM, 2x half-spread, dated charges, 1 lot): entry_2x, ret15 / ret30 / ret60 (Rs; *_cut = sold at the square-off before the horizon), mfe60 / mae60 (best high / worst low in 60 minutes over the entry, minus 1), y = ret30 > 0; the same with _itm1.
- references (never for fitting; dated charges): x1_net_1x / _2x, x4_net_1x / _2x, app29_net_1x / _2x (R196's port of the app's exits on R29's engine, every row), app_net_1x / _2x (R198's app engine, from 20 Nov 2024; app_fx_matched = its index exits were found), x1_net_1x_appch and buy_cost_1x (parity only).
