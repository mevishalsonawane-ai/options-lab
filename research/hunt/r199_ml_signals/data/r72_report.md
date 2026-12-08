# R199 R72 dataset: data report

Built 2026-11-29 by `r72data.py` (PREREG.md, Amendment A). Dataset: `~/.cache/iraalgo/r199/r72_dataset.parquet`
(outside git), one row per raw R72 candidate with a tradable ATM option minute. Signal source: the index; only the option
is bought. No model was trained and no feature was compared with a label here. Sample sizes are row counts.

- Raw candidates (Aug 2021 - 13 Nov 2026, the four traded indices): 20471; kept 16523;
  dropped (no tradable option minute, logged in `r72_dropped.parquet`) 3948.
- 1-ITM: built for every kept row where the 1-ITM strike has a fill (`filled_itm1`); the rest are NaN.
- The app's exit (R198 APP on R186's engine) covers 20 Nov 2024 - 13 Nov 2026 only; earlier rows are `app_cover =
  before_20nov2024`, NaN nets.

## Parity

- R196 (Jul 2024 - 13 Nov 2026): raw candidates 8843 vs R196's 8843;
  with an ATM strike 8790 vs 8790.
- R196 B0's walked X1 trades: 4857, matched 4857, same strike
  4857; largest |net difference| Rs 0.0; total Rs
  -89958.22 vs R196's Rs -89958.22 (1x, app charges, as R196).
- R198 (2021 - 2023): breaks 10031 vs R198's 10031; without
  an ATM strike 3477 vs 3477.
- ATM IV grid recomputed from the raw files vs the saved R196 / R198 grids (max |diff|, by index): {"NIFTY": {"old": {"days": 573, "max_abs_diff": 0.0}, "new": {"days": 560, "max_abs_diff": 0.0}}, "FINNIFTY": {"old": {"days": 571, "max_abs_diff": 0.0}, "new": {"days": 559, "max_abs_diff": 0.0}}, "MIDCPNIFTY": {"old": {"days": 196, "max_abs_diff": 0.0}, "new": {"days": 505, "max_abs_diff": 0.0}}, "SENSEX": {"old": {"days": 148, "max_abs_diff": 0.0}, "new": {"days": 558, "max_abs_diff": 0.0}}}

## Rows per year and index

| year | FINNIFTY | MIDCPNIFTY | NIFTY | SENSEX | all |
|---|---|---|---|---|---|
| 2021 | 216 | 0 | 427 | 0 | 643 |
| 2022 | 1162 | 14 | 1357 | 0 | 2533 |
| 2023 | 1061 | 328 | 1096 | 614 | 3099 |
| 2024 | 839 | 506 | 858 | 841 | 3044 |
| 2025 | 1001 | 634 | 1039 | 1028 | 3702 |
| 2026 | 856 | 702 | 979 | 965 | 3502 |
| all | 5135 | 2184 | 5756 | 3448 | 16523 |

## Share missing per feature (kept rows)

| feature | missing share |
|---|---|
| f_brk_atr | 0.0 |
| f_wick | 0.0 |
| f_body | 0.0 |
| f_ret5 | 0.1121 |
| f_ret15 | 0.1415 |
| f_ret60 | 0.2357 |
| f_day_range | 0.0 |
| f_gap | 0.0 |
| f_prev_range | 0.0 |
| f_dist_high | 0.0 |
| f_dist_low | 0.0 |
| f_breadth5 | 0.0 |
| f_breadth15 | 0.0 |
| f_vix | 0.0 |
| f_vix_chg | 0.0002 |
| f_atm_iv | 0.0018 |
| f_iv_chg_0920 | 0.1433 |
| f_str_0920 | 0.1771 |
| f_fk_park | 0.1298 |
| f_fk_semi | 0.1428 |
| f_oi_own_chg15 | 0.2661 |
| f_oi_own_chg30 | 0.3027 |
| f_oi_opp_chg15 | 0.2706 |
| f_oi_opp_chg30 | 0.3074 |
| f_pcr3 | 0.1479 |
| f_opt_vol5 | 0.0004 |
| f_minute | 0.0 |
| f_dte | 0.0077 |
| f_monthly | 0.0077 |
| f_weekday | 0.0 |
| f_index | 0.0 |
| f_side | 0.0 |
| f_era | 0.0 |

## Candidates dropped for having no tradable option minute

| year index | no_atm_strike | no_option_minute_at_entry | no_option_path | all |
|---|---|---|---|---|
| 2021 FINNIFTY | 128 | 49 | 31 | 208 |
| 2021 NIFTY | 0 | 3 | 0 | 3 |
| 2021 SENSEX | 424 | 0 | 0 | 424 |
| 2022 FINNIFTY | 83 | 79 | 13 | 175 |
| 2022 MIDCPNIFTY | 750 | 0 | 24 | 774 |
| 2022 NIFTY | 0 | 16 | 0 | 16 |
| 2022 SENSEX | 1368 | 0 | 0 | 1368 |
| 2023 FINNIFTY | 0 | 11 | 0 | 11 |
| 2023 MIDCPNIFTY | 253 | 9 | 22 | 284 |
| 2023 NIFTY | 0 | 13 | 0 | 13 |
| 2023 SENSEX | 471 | 9 | 0 | 480 |
| 2024 FINNIFTY | 0 | 9 | 0 | 9 |
| 2024 MIDCPNIFTY | 0 | 4 | 0 | 4 |
| 2024 NIFTY | 0 | 8 | 0 | 8 |
| 2024 SENSEX | 2 | 11 | 0 | 13 |
| 2025 FINNIFTY | 3 | 10 | 0 | 13 |
| 2025 MIDCPNIFTY | 0 | 5 | 0 | 5 |
| 2025 NIFTY | 0 | 12 | 0 | 12 |
| 2025 SENSEX | 4 | 8 | 0 | 12 |
| 2026 FINNIFTY | 46 | 31 | 18 | 95 |
| 2026 MIDCPNIFTY | 0 | 5 | 1 | 6 |
| 2026 NIFTY | 0 | 6 | 0 | 6 |
| 2026 SENSEX | 0 | 9 | 0 | 9 |
| all  | 3532 | 307 | 109 | 3948 |

## Label base rates per year (kept rows)

| year | rows | y = ret30 > 0 | ret15 > 0 | ret60 > 0 | mean ret30 (Rs) | 1-ITM rows | y_itm1 | X1 1x > 0 | X4 1x > 0 | app rows | app 1x > 0 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2021 | 643 | 0.3577 | 0.3204 | 0.367 | -139.1 | 433 | 0.4249 | 0.3779 | 0.3468 | 0 |  |
| 2022 | 2533 | 0.4283 | 0.4043 | 0.4208 | -17.4 | 1573 | 0.4406 | 0.4355 | 0.4161 | 0 |  |
| 2023 | 3099 | 0.3901 | 0.3927 | 0.3946 | -52.4 | 2998 | 0.4209 | 0.4066 | 0.3882 | 0 |  |
| 2024 | 3044 | 0.3706 | 0.3693 | 0.3814 | -169.7 | 3039 | 0.3847 | 0.4336 | 0.365 | 400 | 0.435 |
| 2025 | 3702 | 0.4384 | 0.4292 | 0.4222 | -32.9 | 3694 | 0.4526 | 0.5257 | 0.4319 | 3700 | 0.5276 |
| 2026 | 3502 | 0.462 | 0.4412 | 0.468 | 87.4 | 3432 | 0.4679 | 0.58 | 0.4589 | 3498 | 0.5529 |

Share of rows whose horizon was capped by R29's square-off (15:20; 15:05 on expiry days):

| year | ret15_trunc | ret30_trunc | ret60_trunc |
|---|---|---|---|
| 2021 | 0.0249 | 0.07 | 0.1882 |
| 2022 | 0.028 | 0.0869 | 0.1919 |
| 2023 | 0.0345 | 0.0939 | 0.1943 |
| 2024 | 0.0148 | 0.0664 | 0.1649 |
| 2025 | 0.023 | 0.0716 | 0.1599 |
| 2026 | 0.0188 | 0.0782 | 0.1776 |

## Definitions

- Entry: the ATM strike at the signal minute (R29 `strike_for`), bought at the next minute's open with R29's fill at 2x
  half-spread; dated charges (obuy `Costs("dated")`), 1 lot at the dated lot size.
- ret15 / ret30 / ret60: net (Rs, 1 lot) sold at market at the open of entry + H minutes (R29's time-stop rule: a minute
  with no print moves the exit to the next printed one), no stop or target; capped at the square-off (`_trunc`).
  `_pct` = net / (entry x qty). y = ret30 > 0.
- mfe60 / mae60: (best high / worst low over the 60 minutes from the entry minute - the 2x fill) x qty, gross.
- ref_x1_* / ref_x4_*: R29's X1 / X4 (r29/sim.py) at 1x and 2x, dated charges; ref_x1_1x_app: X1 at 1x with the app's
  charges (R196's number). ref_app_*: R198 APP (the app's V5 exits, R186 engine, R17 fills SLIP1 / SLIP2). Reference only.
- Features (all at the signal bar's close, rows <= t): f_brk_atr, f_wick (R195), f_body (body in the trade's direction /
  range); f_ret5 / 15 / 60 (index return in the trade's direction, same day only); f_day_range, f_dist_high, f_dist_low
  (% of the close); f_gap (trade's direction), f_prev_range; f_breadth5 / 15 (indices of the five with the same-way
  Donchian break in this 5-minute bar / the last three bars of the day); f_vix and f_vix_chg (vs the previous close);
  f_atm_iv (R196's ATM IV at t), f_iv_chg_0920 (vs 09:20); f_str_0920 (R30 / R196); f_fk_park (R196 Liquidity's
  Parkinson RV / ATM IV) and f_fk_semi (R196 R72's directional semi-vol / ATM IV); f_oi_own / opp_chg15 / 30 (OI of the
  ATM and the two nearest strikes of the bought / other type, now vs 15 / 30 minutes ago) and f_pcr3 (put / call OI of
  those three strikes); f_opt_vol5 (the ATM option's volume over the last 5 minutes, in lots); f_minute (entry row,
  minutes after 09:15), f_dte (trading days to the next expiry), f_monthly (that expiry is the month's last), f_weekday,
  f_index, f_side, f_era (0 before 20 Nov 2024, 1 from it).
