# R200 R51 Donchian 20 dataset: data report

Built 2026-11-29 by `r51data.py` (PREREG.md Amendment D). Dataset: `~/.cache/iraalgo/r200/r51_dataset.parquet`
(outside git), one row per raw R51 break with a tradable ATM option minute. Signal source: the index; only the option is
bought. No model was trained and no feature was compared with a label here. Sample sizes are row counts.

- R51's rule (the app's `DonchianArm`): the index's own 5-minute bar closes beyond the previous 20 bars' high (call) / low
  (put); entry at the bar's close, 09:20 - 15:10; never on the index's own expiry day. No breadth vote, no walk, no caps, no
  Supertrend, no R151 picker: every break bar is a row.
- Indices: all five (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX), the app's `DonchianArm.UNDERLYINGS`.
- Raw breaks (Aug 2021 - 13 Nov 2026): 57715; kept 41163; dropped 16552
  ({"no_atm_strike": 8231, "own_expiry_day": 7784, "no_option_path": 273, "no_option_minute_at_entry": 264}). `no_atm_strike` is mostly MIDCPNIFTY and SENSEX before their option files
  start in the old lake (as in R199's R72 data) and BANKNIFTY / FINNIFTY / MIDCPNIFTY days without a nearest-expiry table.
- Strikes: ATM at the signal minute (primary, as R199); the 1-ITM strike (the app's) in `*_itm1`.
- Exits: ret15 / 30 / 60 (exit-free), X1 / X4 (R29), `ref_own_*` = R51's own exits (-15% / +30% / 30 minutes) on R29's
  engine for every row (R29's square-off 15:20 / 15:05, not the app's 15:15), and `ref_app_*` = R198's APP engine for arm
  R51 (its V5 step lock L500) from 20 Nov 2024 only.

## Parity

- R199's R72 dataset (every R72 candidate is also a single-index Donchian break): 16523 R72 rows;
  16523 found among R51's raw breaks; 13867 matched to a kept R51 row, strike equal on
  13867; the R72 rows not kept here were dropped as {"own_expiry_day": 2656}. Largest
  |difference| on the matched rows, by column: {"ret15": 0.0, "ret30": 0.0, "ret60": 0.0, "mfe60": 0.0, "mae60": 0.0, "ref_x1_2x": 0.0, "ref_x4_2x": 0.0, "ret30_itm1": 0.0, "f_ret15": 0.0, "f_atm_iv": 0.0, "f_oi_own_chg15": 0.0, "f_vix": 0.0, "f_dte": 0.0, "f_brk_atr": 0.0, "f_wick": 0.0, "f_breadth5": 0.0, "f_breadth15": 0.0}; NaN mismatches:
  {"ret15": 0, "ret30": 0, "ret60": 0, "mfe60": 0, "mae60": 0, "ref_x1_2x": 0, "ref_x4_2x": 0, "ret30_itm1": 0, "f_ret15": 0, "f_atm_iv": 0, "f_oi_own_chg15": 0, "f_vix": 0, "f_dte": 0, "f_brk_atr": 0, "f_wick": 0, "f_breadth5": 0, "f_breadth15": 0}.
- R186's R51 candidates (R198 `Engine.units('R51')`, R186's own candidate units before its walk, app-engine stores, 2024-11-21 - 2026-11-13): 18185; found among this dataset's raw breaks (not on an expiry day) at the same entry row: 18185 (shifted by -1 / +1 / -5 / +5 rows: 0 / 0 / 6655 / 6394); strike equal to this dataset's 1-ITM: 17966, to its ATM: 47. This dataset's raw breaks in the span: 21789 (19443 not dropped as expiry-day breaks).

## Rows per year and index

| year | BANKNIFTY | FINNIFTY | MIDCPNIFTY | NIFTY | SENSEX | all |
|---|---|---|---|---|---|---|
| 2021 | 678 | 421 | 0 | 815 | 0 | 1914 |
| 2022 | 1769 | 1652 | 57 | 2025 | 0 | 5503 |
| 2023 | 1498 | 1635 | 1152 | 1864 | 1178 | 7327 |
| 2024 | 1556 | 1545 | 1847 | 1633 | 1640 | 8221 |
| 2025 | 1941 | 1952 | 2407 | 1731 | 1770 | 9801 |
| 2026 | 1660 | 1647 | 1981 | 1526 | 1583 | 8397 |
| all | 9102 | 8852 | 7444 | 9594 | 6171 | 41163 |

## Share missing per feature (kept rows)

| feature | missing share |
|---|---|
| f_brk_atr | 0.0 |
| f_wick | 0.0 |
| f_body | 0.0 |
| f_ret5 | 0.0674 |
| f_ret15 | 0.1049 |
| f_ret60 | 0.2236 |
| f_day_range | 0.0 |
| f_gap | 0.0003 |
| f_prev_range | 0.0003 |
| f_dist_high | 0.0 |
| f_dist_low | 0.0 |
| f_breadth5 | 0.0 |
| f_breadth15 | 0.0 |
| f_vix | 0.0016 |
| f_vix_chg | 0.0021 |
| f_atm_iv | 0.0015 |
| f_iv_chg_0920 | 0.0988 |
| f_str_0920 | 0.1266 |
| f_fk_park | 0.0888 |
| f_fk_semi | 0.1062 |
| f_oi_own_chg15 | 0.1982 |
| f_oi_own_chg30 | 0.2418 |
| f_oi_opp_chg15 | 0.2019 |
| f_oi_opp_chg30 | 0.2462 |
| f_pcr3 | 0.1058 |
| f_opt_vol5 | 0.0002 |
| f_minute | 0.0 |
| f_dte | 0.01 |
| f_monthly | 0.01 |
| f_weekday | 0.0 |
| f_index | 0.0 |
| f_side | 0.0 |
| f_era | 0.0 |

## Candidates dropped

| year index | no_atm_strike | no_option_minute_at_entry | no_option_path | own_expiry_day | all |
|---|---|---|---|---|---|
| 2021 BANKNIFTY | 8 | 0 | 0 | 197 | 205 |
| 2021 FINNIFTY | 315 | 78 | 76 | 63 | 532 |
| 2021 NIFTY | 0 | 0 | 0 | 223 | 223 |
| 2021 SENSEX | 1043 | 0 | 0 | 0 | 1043 |
| 2022 BANKNIFTY | 0 | 0 | 0 | 497 | 497 |
| 2022 FINNIFTY | 143 | 98 | 23 | 470 | 734 |
| 2022 MIDCPNIFTY | 2221 | 0 | 62 | 0 | 2283 |
| 2022 NIFTY | 0 | 0 | 0 | 559 | 559 |
| 2022 SENSEX | 2624 | 0 | 0 | 0 | 2624 |
| 2023 BANKNIFTY | 0 | 0 | 0 | 430 | 430 |
| 2023 FINNIFTY | 0 | 0 | 0 | 386 | 386 |
| 2023 MIDCPNIFTY | 859 | 22 | 80 | 251 | 1212 |
| 2023 NIFTY | 0 | 0 | 0 | 536 | 536 |
| 2023 SENSEX | 934 | 5 | 0 | 253 | 1192 |
| 2024 BANKNIFTY | 0 | 0 | 0 | 288 | 288 |
| 2024 FINNIFTY | 0 | 0 | 0 | 310 | 310 |
| 2024 MIDCPNIFTY | 0 | 4 | 0 | 327 | 331 |
| 2024 NIFTY | 0 | 0 | 0 | 387 | 387 |
| 2024 SENSEX | 2 | 2 | 0 | 395 | 399 |
| 2025 BANKNIFTY | 0 | 0 | 0 | 105 | 105 |
| 2025 FINNIFTY | 7 | 6 | 0 | 110 | 123 |
| 2025 MIDCPNIFTY | 0 | 0 | 0 | 91 | 91 |
| 2025 NIFTY | 0 | 0 | 0 | 433 | 433 |
| 2025 SENSEX | 11 | 0 | 0 | 424 | 435 |
| 2026 BANKNIFTY | 0 | 0 | 0 | 85 | 85 |
| 2026 FINNIFTY | 63 | 41 | 28 | 66 | 198 |
| 2026 MIDCPNIFTY | 1 | 8 | 4 | 115 | 128 |
| 2026 NIFTY | 0 | 0 | 0 | 385 | 385 |
| 2026 SENSEX | 0 | 0 | 0 | 398 | 398 |
| all  | 8231 | 264 | 273 | 7784 | 16552 |

## Label base rates per year (kept rows)

| year | rows | y = ret30 > 0 | ret15 > 0 | ret60 > 0 | mean ret30 (Rs) | 1-ITM rows | own 2x > 0 | X4 2x > 0 | app rows |
|---|---|---|---|---|---|---|---|---|---|
| 2021 | 1914.0 | 0.4018 | 0.3689 | 0.4253 | -94.0 | 1506.0 | 0.3882 | 0.3924 | 0.0 |
| 2022 | 5503.0 | 0.4154 | 0.3947 | 0.4169 | -51.4 | 4221.0 | 0.3909 | 0.4125 | 0.0 |
| 2023 | 7327.0 | 0.3989 | 0.3865 | 0.4114 | -42.9 | 6915.0 | 0.3828 | 0.3984 | 0.0 |
| 2024 | 8221.0 | 0.3823 | 0.3689 | 0.3923 | -132.5 | 8212.0 | 0.3644 | 0.3821 | 1076.0 |
| 2025 | 9801.0 | 0.4275 | 0.4207 | 0.4308 | -85.3 | 9788.0 | 0.4152 | 0.4272 | 9798.0 |
| 2026 | 8397.0 | 0.4433 | 0.4366 | 0.4466 | 26.0 | 8275.0 | 0.4358 | 0.4431 | 8396.0 |

## New causal features (r51feat.py; all pass the scramble test)

| feature | count | mean | 50% | min | max |
|---|---|---|---|---|---|
| n_same_today | 57715.0 | 3.39 | 2.0 | 0.0 | 26.0 |
| n_opp_today | 57715.0 | 1.477 | 0.0 | 0.0 | 20.0 |
| since_same | 46451.0 | 36.715 | 10.0 | 5.0 | 350.0 |
| first_same | 57715.0 | 0.195 | 0.0 | 0.0 | 1.0 |
| ch_atr | 57715.0 | 4.833 | 4.477 | 0.555 | 19.879 |
| twap_dist | 57715.0 | 2.724 | 2.45 | -4.515 | 11.959 |
| open_dist | 57715.0 | 3.672 | 3.386 | -17.295 | 27.485 |
| lead_others | 57715.0 | 1.508 | 1.0 | 0.0 | 4.0 |
| rel_ret15 | 51462.0 | 0.0 | 0.0 | -0.008 | 0.014 |
| nifty_ret15 | 51578.0 | 0.002 | 0.001 | -0.003 | 0.02 |

## Definitions

As R199's R72 dataset (research/hunt/r199_ml_signals/data/r72_report.md), with `f_breadth5` / `f_breadth15` = how many of
the five indices made a same-way Donchian-20 break in this 5-minute bar / the day's last three bars (the break itself
counts), and `ch_width` = the channel's width as % of the close (not a model input; `ch_atr` is).
