# R200 R51 Donchian 20: overnight search summary (walk-forward 2023 / 2024 / 2025 only)

Research only; nothing in the app changes. Signal source: the index (R51's single-index Donchian-20 break); only the
option is bought. Data: `~/.cache/iraalgo/r200/r51_dataset.parquet` (PREREG Amendment D; `data_report.md`); the search
read only rows dated up to 31 Dec 2025 (32766 rows; per year {2021: 1914, 2022: 5503, 2023: 7327, 2024: 8221, 2025: 9801}). Every variant is a row of `registry.csv`
(493 rows), nothing deleted. Money is a sum over raw, overlapping candidates at 2x cost (a ranking test, not an
account); system minus baseline at the same total lots (R199 Amendment C). Exits: `own` = R51's own -15% / +30% / 30
minutes on R29's engine (every year); `app` = R198's APP engine for R51 (from 20 Nov 2024 only, so it has no 2023 and can
never meet "beats the baseline in all three years"); `x4` = R29's X4; `h30` = sold at +30 minutes.

## The count

- Rows: 493. BH q over all of them (one-sided day-level t p values): 343 rows with q <= 0.10.
- Rows beating their baseline in all three test years: 182.
- Finalists by the plan's rule (q <= 0.10, all three years, DD no worse, ranked by t): 3.

## Top 10 by pooled day-level t

| variant_id | d2023 | d2024 | d2025 | sys_net | base_net | sys_dd | base_dd | t | q | auc | auc_lo | auc_hi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M1_tb_new:skip:own | 123373.55 | 337180.89 | 924275.94 | -1941760.97 | -3326591.35 | 2144480.72 | 3405845.59 | 4.997 | 0.0001 | 0.5261 | 0.5154 | 0.5366 |
| M1_tb_new:size:own | 61686.77 | 168590.45 | 462137.97 | -3343148.94 | -4035564.13 | 3441042.52 | 4131937.78 | 4.997 | 0.0001 | 0.5261 | 0.5154 | 0.5366 |
| ENS_tb_new:size:own | 52626.92 | 186784.05 | 449799.8 | -2994827.7 | -3684038.47 | 3094097.45 | 3766830.71 | 4.668 | 0.0002 | 0.5282 | 0.5173 | 0.5396 |
| ENS_tb_new:skip:own | 105253.85 | 373568.09 | 899599.6 | -1245118.49 | -2623540.03 | 1539688.01 | 2675631.45 | 4.668 | 0.0002 | 0.5282 | 0.5173 | 0.5396 |
| M0_tb_base:size:own | 95733.46 | 197496.22 | 397188.42 | -2866744.32 | -3557162.41 | 2983043.89 | 3634527.25 | 4.47 | 0.0003 | 0.5157 | 0.5045 | 0.5266 |
| M0_tb_base:skip:own | 191466.93 | 394992.43 | 794376.83 | -988951.72 | -2369787.91 | 1430680.95 | 2411024.54 | 4.47 | 0.0003 | 0.5157 | 0.5045 | 0.5266 |
| M0_tb_new:size:own | 100016.43 | 181575.26 | 401196.08 | -2861826.08 | -3544613.84 | 2954234.03 | 3621842.38 | 4.433 | 0.0003 | 0.5178 | 0.5068 | 0.5293 |
| M0_tb_new:skip:own | 200032.85 | 363150.52 | 802392.15 | -979115.24 | -2344690.76 | 1350868.06 | 2385654.8 | 4.433 | 0.0003 | 0.5178 | 0.5068 | 0.5293 |
| ENS_tb_new:skip:own_i | 125701.61 | 397612.58 | 877255.54 | -999445.28 | -2400015.02 | 1454319.11 | 2468294.47 | 4.389 | 0.0003 | 0.5282 | 0.5173 | 0.5396 |
| ENS_tb_new:size:own_i | 62850.81 | 198806.29 | 438627.77 | -2625792.31 | -3326077.18 | 2812690.51 | 3434643.74 | 4.389 | 0.0003 | 0.5282 | 0.5173 | 0.5396 |

## The plan's three models on the primary label (y = ret30 > 0), R199 features, sizing use

| variant_id | d2023 | d2024 | d2025 | sys_net | base_net | sys_dd | base_dd | t | q | auc | auc_lo | auc_hi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M0_y_base:size:own | 85575.19 | 120717.14 | 281077.63 | -3107836.84 | -3595206.8 | 3197614.33 | 3673544.59 | 2.951 | 0.0079 | 0.5132 | 0.5015 | 0.5249 |
| M0_y_base:size:app |  | 24230.7 | 175810.83 | -1964996.38 | -2165037.91 | 1994779.49 | 2213811.03 | 1.946 | 0.0475 | 0.5132 | 0.5015 | 0.5249 |
| M0_y_base:size:x4 | 98214.07 | 51939.46 | 331178.68 | -3150813.22 | -3632145.42 | 3408200.61 | 3702516.0 | 2.547 | 0.0169 | 0.5132 | 0.5015 | 0.5249 |
| M0_y_base:size:h30 | 92629.73 | 51188.47 | 316898.46 | -3014182.64 | -3474899.31 | 3295310.91 | 3547150.65 | 2.419 | 0.0212 | 0.5132 | 0.5015 | 0.5249 |
| M1_y_base:size:own | 23893.33 | 22390.23 | 159936.03 | -3700604.38 | -3906823.97 | 3810567.57 | 3997922.19 | 1.423 | 0.1074 | 0.5184 | 0.5065 | 0.5318 |
| M1_y_base:size:app |  | -28902.19 | 72615.16 | -2411919.38 | -2455632.35 | 2480438.27 | 2511526.99 | 0.481 | 0.3544 | 0.5184 | 0.5065 | 0.5318 |
| M1_y_base:size:x4 | 46755.22 | -47560.3 | 140722.89 | -3748429.44 | -3888347.26 | 3844364.54 | 3969991.48 | 0.799 | 0.2494 | 0.5184 | 0.5065 | 0.5318 |
| M1_y_base:size:h30 | 54079.91 | -36317.89 | 156678.92 | -3534338.02 | -3708778.96 | 3649089.44 | 3792652.15 | 0.997 | 0.1922 | 0.5184 | 0.5065 | 0.5318 |
| M2_y_base:size:own | -30040.86 | 109722.32 | 250965.76 | -3234444.89 | -3565092.11 | 3272536.36 | 3644366.24 | 1.986 | 0.045 | 0.5193 | 0.5073 | 0.5305 |
| M2_y_base:size:app |  | 11165.07 | 132417.96 | -2005227.12 | -2148810.15 | 2035354.7 | 2196877.72 | 1.308 | 0.1256 | 0.5193 | 0.5073 | 0.5305 |
| M2_y_base:size:x4 | -7305.71 | 104595.9 | 296063.33 | -3197318.95 | -3590672.46 | 3503579.04 | 3661587.17 | 2.017 | 0.0437 | 0.5193 | 0.5073 | 0.5305 |
| M2_y_base:size:h30 | -15402.16 | 99070.39 | 306805.31 | -3042663.86 | -3433137.4 | 3364307.35 | 3506021.11 | 1.983 | 0.045 | 0.5193 | 0.5073 | 0.5305 |
| M0_y_base:size:own_i | 105279.43 | 125749.95 | 241124.25 | -2781729.64 | -3253883.27 | 2911433.12 | 3356440.44 | 2.665 | 0.0137 | 0.5132 | 0.5015 | 0.5249 |
| M0_y_base:size:app_i |  | 27217.03 | 165348.08 | -1776092.37 | -1968657.48 | 1809218.47 | 2016322.12 | 1.816 | 0.059 | 0.5132 | 0.5015 | 0.5249 |
| M1_y_base:size:own_i | 24192.17 | 42128.38 | 94639.78 | -3352191.56 | -3513151.9 | 3499664.55 | 3632513.05 | 1.034 | 0.1842 | 0.5184 | 0.5065 | 0.5318 |
| M1_y_base:size:app_i |  | -26562.34 | 25686.64 | -2231502.04 | -2230626.34 | 2301626.33 | 2285242.92 | -0.009 | 0.5417 | 0.5184 | 0.5065 | 0.5318 |
| M2_y_base:size:own_i | -22125.98 | 117619.74 | 217821.7 | -2909403.04 | -3222718.51 | 3066697.85 | 3327190.91 | 1.734 | 0.0671 | 0.5193 | 0.5073 | 0.5305 |
| M2_y_base:size:app_i |  | 19015.3 | 131378.03 | -1804479.74 | -1954873.07 | 1833889.06 | 2001841.16 | 1.312 | 0.1256 | 0.5193 | 0.5073 | 0.5305 |

## Finalists

| variant_id | d2023 | d2024 | d2025 | sys_net | base_net | sys_dd | base_dd | t | q | auc | auc_lo | auc_hi |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M1_tb_new:size:own | 61686.77 | 168590.45 | 462137.97 | -3343148.94 | -4035564.13 | 3441042.52 | 4131937.78 | 4.997 | 0.0001 | 0.5261 | 0.5154 | 0.5366 |
| M1_tb_new:skip:own | 123373.55 | 337180.89 | 924275.94 | -1941760.97 | -3326591.35 | 2144480.72 | 3405845.59 | 4.997 | 0.0001 | 0.5261 | 0.5154 | 0.5366 |
| ENS_tb_new:size:own | 52626.92 | 186784.05 | 449799.8 | -2994827.7 | -3684038.47 | 3094097.45 | 3766830.71 | 4.668 | 0.0002 | 0.5282 | 0.5173 | 0.5396 |

See `finalists.json` for exact recipes.

## Reading (written at the cut-off, before any 2026 row was read)

- **Everything loses in absolute terms.** Every raw R51 break bought at 2x cost loses money under every exit (the top
  row's baseline: -Rs 40.4 lakh over 25,349 test rows on 742 days, about -Rs 160 a break at its average lots), and so does
  every sized or skipped system. "Beats the baseline" means "loses less at the same total
  lots". Raw breaks overlap heavily (a trend gives a break on bar after bar), so these totals are a ranking test, not an
  account; the app's own walk (one position a side, 2 a side a day, the R151 picker) was not applied.
- **What carried it: the label, not the network.** Training on the arm's own exit outcome (triple barrier `tb` = R51's
  own -15% / +30% / 30 minutes on R29, net > 0) beat training on the plan's primary y (ret30 > 0) for every model: M0
  4.43 - 4.47, M1 5.00, M2 3.80, ENS 4.67, and a regression on the same net (R1) 4.12, against 1.42 - 3.56 on y. AUCs stay
  small (0.513 - 0.528 against y; lower 95% bounds 0.502 - 0.517), so this is a weak ranking that pays mostly through sizing.
- **The new features helped a little and passed the scramble test;** alone (`new_only`, or one feature as the score)
  they do not carry it: every single-feature score has |t| < 2.4, and n_same_today's sign flipped out of sample (t -2.38).
- **Not robust to every knob:** the 5-seed ResMLP on y fell to t 1.0 (3 seeds 2.56); per-side models fell to t 0.9 - 2.0, per-index
  HGB on tb to 2.54, the 96-wide ResMLP on tb to 2.41, and tb on X1's barriers to 1.85;
  the ITM-vs-ATM strike choice lost to always buying the app's 1-ITM (t -2.2); "which exit wins" beat its fixed exit in all
  three years (t 2.87 / 2.62) but ranks below the tb scores.
- **The app's exit cannot be a finalist here:** R198's APP engine starts 20 Nov 2024, so it has no 2023 test year (the
  plan's rule 2). Under it the same tb scores still beat the baseline in Nov - Dec 2024 and 2025 (M1_tb_new t 3.87).
- **Skip and size are one test:** for the same score the skip difference is exactly twice the sizing difference, so their
  t is equal; both are rows (BH counts both), ties broken to the plan's primary use (sizing) first.
- Finalists are therefore leads under R51's own exit on R29's engine (a named exit, close to but not the app's V5), and a
  pass on 2026 would still need the app's exit and the app's walk checked before any shadow switch.

## Where the top rows' gain comes from (system minus baseline, Rs, pooled 2023 - 2025, by index and side)

### M1_tb_new:size:own (t 4.997)

| und | 2023 | 2024 | 2025 | side C | side P |
|---|---|---|---|---|---|
| BANKNIFTY | -7702.0 | 41325.0 | 61677.0 | 62022.0 | 33278.0 |
| FINNIFTY | 822.0 | 30513.0 | 154678.0 | 95731.0 | 90282.0 |
| MIDCPNIFTY | 28908.0 | 60385.0 | 133558.0 | 90458.0 | 132393.0 |
| NIFTY | 5923.0 | 37546.0 | 64766.0 | 30483.0 | 77752.0 |
| SENSEX | 33736.0 | -1178.0 | 47460.0 | 53892.0 | 26125.0 |

### ENS_tb_new:size:own (t 4.668)

| und | 2023 | 2024 | 2025 | side C | side P |
|---|---|---|---|---|---|
| BANKNIFTY | 13381.0 | 31298.0 | 79263.0 | 54404.0 | 69537.0 |
| FINNIFTY | 3285.0 | 46168.0 | 171397.0 | 109047.0 | 111804.0 |
| MIDCPNIFTY | 30241.0 | 73689.0 | 139429.0 | 110872.0 | 132487.0 |
| NIFTY | -8779.0 | 13703.0 | 19161.0 | -27366.0 | 51452.0 |
| SENSEX | 14498.0 | 21926.0 | 40549.0 | 28497.0 | 48476.0 |

### M0_tb_base:size:own (t 4.47)

| und | 2023 | 2024 | 2025 | side C | side P |
|---|---|---|---|---|---|
| BANKNIFTY | 42691.0 | 58806.0 | 109643.0 | 98259.0 | 112881.0 |
| FINNIFTY | 22965.0 | 64364.0 | 140695.0 | 137814.0 | 90209.0 |
| MIDCPNIFTY | 18169.0 | 37494.0 | 78916.0 | 78366.0 | 56214.0 |
| NIFTY | 11498.0 | 26709.0 | 29149.0 | -30160.0 | 97517.0 |
| SENSEX | 409.0 | 10123.0 | 38785.0 | 9782.0 | 39536.0 |
