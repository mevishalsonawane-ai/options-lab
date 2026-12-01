# R206: enhancing R52 "Open outside value" for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "start with R52, and do the best using tests/neuronetwork enhance the strategy with max profit and
winrate". This plan was written before any number was computed. Research only: nothing in the app changes. It follows the
standard tests (CLAUDE.md, research/validation/robust.py): every test is run, and each is recorded in the entry.

Signal source: the index (the previous session's TPO value area and the 09:20 open, from research/hunt/h37/sigs.py
`profile_levels` / `mp_signals`; the app's OovArm). Only the option is bought.

## The arm today (the baseline)
R52 as the app runs it:
- the OovArm signal at 09:20 on the five indices;
- the app's strike;
- the R57 Solo layer as its stop;
- R142's 09:25 no-progress exit (on for new trades since 1 Nov);
- 1 lot.

Its exact rules are taken from OovArm.kt and its research code. Any difference between the two goes in Amendment A, before
any number is computed.

## Data
- Every raw R52 signal, Aug 2021 - 13 Nov 2026, built the way R199 built R72's dataset: the three eras and R29's engine
  (the next minute's open, half-spread from volume, dated charges, the lot size of the date).
- Causal features at 09:20, each with a look-ahead scramble test:
  - the gap to the value area, in ATR;
  - the value area's width;
  - the prior day's range and trend;
  - the first 5 minutes' move and wick;
  - VIX and its overnight change;
  - ATM IV;
  - the straddle at 09:20;
  - days to expiry;
  - weekday;
  - how many indices signal the same way;
  - the overnight global cue, if the lake has it.
- Exit-free labels: ret 15 / 30 / 60 / to 15:15; MFE / MAE over 60 minutes and to the close.
- Reference nets under:
  - the app's exit;
  - R106's +Rs 500 / +Rs 1,000 / +Rs 1,500 targets;
  - X1 and X4;
  - fixed holds.

## Search (walk-forward only; 2026 is never read during the search)
- **Splits:** expanding folds with a 5-trading-day embargo. Test years are 2023, 2024 and 2025. Training starts at Aug
  2021.
- **Families (every variant is one registry row, failures included):**
  1. Exits:
     - fixed targets and stops in rupees per lot;
     - trails and step locks;
     - time stops;
     - the 09:25 no-progress exit on or off.
  2. Entry gates, rules only:
     - a minimum gap size;
     - a minimum or maximum VIX;
     - breadth agreement;
     - a first-5-minute confirmation.
  3. Learned scores, used to cut the weakest third to 1 lot from 2 (primary) or to skip it (secondary):
     - logistic;
     - boosted trees;
     - R197's ResMLP (3-5 seeds), small widths and strong L2;
     - rank ensembles.
     - Labels: the app exit's net > 0, ret to a fixed horizon > 0, barrier labels.
  4. Combinations of the best of 1-3.
- **Objective (Boss's "max profit and win rate"):**
  - the primary measure is net at 2x cost;
  - win rate is reported for every row and must not fall below the baseline's;
  - a variant that raises win rate by cutting profit is reported as such, never as an improvement.

## Finalists (at most 3, fixed rule)
1. BH q <= 0.10 across all registry rows (the one-sided day-level test of the variant minus the baseline, at 2x).
2. Beats the baseline in all three walk-forward years at 2x.
3. Its win rate is at least the baseline's in the pooled walk-forward.
4. Its max drawdown is no worse than the baseline's.
5. For a parameter grid, its neighbours also beat the baseline.
6. Ranked by pooled day t.

## Locked holdout
- 1 Jan - 13 Nov 2026, read once, for the finalists only, by a separate step after the search is frozen.
- Caveat stated now: R52's 2026 has been read by earlier studies (R52, R106, R142). The only fully unseen days are 1 - 13
  Nov 2026 and the forward shadow.
- **Holdout pass:** beats the baseline at 2x, day t >= 2.0, win rate >= the baseline's, and drawdown no worse.

## The eight tests, recorded in the entry
1. **Costs:** 1x and 2x.
2. **Walk-forward:** the folds above, plus the locked holdout.
3. **Monte Carlo:** day resampling, the drawdown spread and the chance of a loss.
4. **Permutation:** sign-flip on the difference from the baseline, and random-entry twins (same count, random index and
   side on the same days).
5. **Overfitting:** BH and neighbours.
6. **Look-ahead:** the scramble tests.
7. **Survivorship:** n/a (indices).
8. **Paper / forward:** a pass leads only to a logged-only shadow switch, off by default, if Boss chooses one.

## Amendment A (1 Dec 2026, written before any number was computed)

What the plan above leaves open, fixed now. Nothing here changes after a result.

### The baseline, as the app runs it (OovArm.kt, PassedArms.kt, PassedArmsHost.kt `exitsOf`)
- Levels: the previous session's TPO profile (h37 `profile_levels`: 30-minute periods, bin 0.02% of that session's last close,
  70% value area, none under 200 minutes). Signal (OovArm `signal`): today's first open and the first 5-minute bar's close
  (its last minute with a close among 09:15-09:19) both above VAH: call; both below VAL: put. The bar must hold a minute in
  09:15-09:19 (the app's `first.b != 0` refusal).
- Strike: 1-ITM of the index close at 09:19 (`OrbRules.atmStrike`, half up; call ATM - step, put ATM + step), nearest expiry.
- Entry: the first minute in 09:20-09:22 whose open trades (OovArm `LAST_FILL`); never on the index's own expiry day; one trade
  per index a day; NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX; 1 lot.
- Exits, in exitOnBars' order, minute by minute: the -30% stop (R57's Solo layer) and the lock on the minute's low first, then
  no target; the lock is R64 A4 with R66's L25 (`withLock(x, l25 = true)`, on by the 16 Oct update): +5% once +25%, breakeven
  (fill + round-trip charges) once +30%, +30% once +60%, +60% once +100%, set by a minute's high and acting from the next
  minute (it replaces Solo's +10%-once-+40%, as `withLock` does); R142 NP5-52: sold at the close of the 5th minute (entry
  minute included) when no high of those 5 minutes reached the fill +5% and all 5 minutes are known; the 60-minute time stop
  at the close of the 60th minute; square-off 15:10.
- Differences from the app, recorded: (1) prices are R29's fill model on the lake's minute bars, not live fills; (2) levels are
  set on the minute's open that filled (R64 / R106's held-contract engine), the app sets them on its paper fill; (3) a stop or
  lock sells at R29's stop fill (level or gap-open x 0.999 less twice the half-spread ticks), the app's paper books at the
  level; (4) expiry days are R25's rule on the lake's tables (r29data.expiry_days), not the instrument list; (5) the previous
  session is the previous session in the lake; (6) a strike whose contract has no minute rows in the lake table is dropped
  and logged; (7) the forward bar, the paper book's restarts, live copies (none: R52 is paper) and Boss's switches are not
  modelled; (8) the dated lot (r29cfg.LOTS) and dated charges (obuy Costs("dated")).
- Costs: 1x = R29 fills (buy open x 1.0005 + 1 / 2 / 4 half-spread ticks by the previous 5 minutes' volume in lots; market sell
  x 0.9995 less the ticks; stop sell x 0.999 less twice the ticks; a target fills at its price). 2x = the half-spread ticks
  doubled, bps unchanged (R29 / R199's 2x). The primary measure is 2x.

### Data
- Eras: Aug 2021 - Dec 2023 R199's seg_a tables (R198's, BANKNIFTY from bn_lake); Jan - Jun 2024 R199's seg_b tables; Jul 2024
  on R196's tables. Index and VIX minutes: R199 `index_minutes_all` (R198's lake + the joined lake), one continuous series.
- Features (all from rows 09:15-09:19 of today and earlier sessions): f_gap_atr (open beyond the value-area edge in the trade's
  direction / ATR14, ATR14 = mean true range of the 14 sessions before today), f_gap_pct (open vs previous close, trade's
  direction), f_va_width (VAH - VAL over the previous close), f_open_poc_atr, f_prev_range, f_prev_trend (previous session's
  close / open - 1, trade's direction), f_prev_pos (previous close's place in its range, trade's direction), f_f5_ret (bar
  close / open - 1, trade's direction), f_f5_wick (R195 opposing wick), f_f5_body, f_f5_range_atr, f_f5_beyond_atr (bar close
  beyond the edge / ATR14), f_vix (VIX close at or before 09:19), f_vix_chg (vs the previous session's last VIX), f_atm_iv
  (the saved Liquidity ATM IV grids, latest at or before 09:19), f_straddle (ATM call + put close at 09:19 / spot, from the era
  table), f_opt_vol5 (the bought contract's 09:15-09:19 volume, in lots), f_dte (trading sessions to the next expiry),
  f_monthly, f_weekday, f_breadth (indices signalling the same way at 09:20, itself included), f_breadth_opp, f_index, f_side,
  f_era. The overnight global cue is not in the lake: left out.
- Labels (exit-free, from the fill minute on): ret15 / ret30 / ret60 (market sell at the open of fill + H) and ret_1515 (at the
  15:15 open), at 2x; mfe60 / mae60 and mfe_close / mae_close (best high / worst low vs the fill, in rupees, gross); y_bar =
  +20% on the premium touched before -15% within 60 minutes (a tie is a loss).
- Reference nets (1x and 2x): the app's exit; R106's +Rs 500 / 1,000 / 1,500 targets on it; R29's X1 and X4 (R29 `simulate`,
  signal row 09:19, square-off 15:10); fixed holds (the ret labels). The 2026 rows are built (Part 1) but no 2026 outcome is
  summarised, printed or used anywhere in this search.

### Search
- Loader: every row dated 2026 or later is dropped. Walk-forward rows: baseline-eligible rows (not an expiry day, filled).
  Test years 2023, 2024, 2025 (`robust.walk_forward_folds`, 5-day embargo); pooled = the three test years.
- Every row compares the variant with the baseline on the same test years at 2x: per year system - baseline; pooled net, PF,
  max drawdown and win rate (trade net > 0) for both; the paired day test: day P&L differences over every day either traded,
  t and one-sided p (Student t). BH over the p of every row.
- Family 1, exits (each changes one thing in the baseline's exit): rupee target T in {500, 1000, 1500, 2000, 3000} (R106's
  resting limit, net per lot); rupee stop S in {500, 1000, 1500, 2000, 3000} in place of -30% (R106's stop premium); 1:1 rupee
  target and stop in {500, 1000, 1500, 2000}; % stop in {10, 15, 20, 25, 35, 40, 50, none}; % trail arm {10, 20, 30} x gap
  {10, 15, 20}; rupee step lock (arm, step) in {(500, 250), (1000, 500), (1500, 500), (2000, 1000)} (once the best is +arm,
  lock +arm - step, then up a step for each further step); lock ladder none / Solo's +10% once +40% / R64 without L25; time stop
  {15, 30, 45, 90, 120, 180 minutes, none}; NP off and NP (minutes, gain) in {3, 5, 10} x {3%, 5%, 8%} but (5, 5%); and the
  reference exits X1, X4 and the fixed holds 15 / 30 / 60 / to 15:15 (no stop).
- Family 2, rule gates (a row whose feature is missing is taken): f_gap_atr >= {0.05, 0.1, 0.2, 0.3, 0.5}; f_gap_atr <= {0.5,
  1.0, 1.5}; VIX >= {11, 13, 15}; VIX <= {14, 16, 18, 20, 25}; f_breadth >= {2, 3, 4}; no opposite signal; f_f5_ret >= {0,
  0.0005, 0.001, 0.002}; f_f5_body > 0; f_f5_beyond_atr >= {0.05, 0.1, 0.2}; f_f5_wick < {0.35, 0.5}; f_prev_trend > 0.
- Family 3, learned scores, fitted per fold on the earlier rows only: logistic (L2, C = 0.1), HGB (depth 3, 100 iterations,
  learning rate 0.05, L2 1.0, 40 rows a leaf), R197's ResMLP (width 16, L2 0.01, 5 seeds averaged; early stop on the last 20%
  of the training days), and the rank ensemble (the mean of the three models' rank percentiles). Labels: app (the app exit's
  2x net > 0), r30 (ret30 > 0), bar (y_bar). Inputs: the numeric features above, the index one-hot and the side; missing
  values take the training median. The weakest third = scores under the 1/3 quantile of the model's own training scores.
  Size (primary): 2 lots, the weakest third 1 lot, compared with the baseline at 2 lots on every trade. Skip (secondary): the
  weakest third skipped, compared with the baseline at 1 lot. AUC with a day-cluster bootstrap CI (r197nn.boot_auc) on the
  pooled test rows. 4 models x 3 labels x 2 uses = 24 rows.
- Family 4, combinations: the best row of each of families 1-3 (highest pooled day t among rows with a positive pooled
  difference and a win rate at least the baseline's) combined: exit + gate, exit + score, gate + score, all three. A family
  with no such row forms no combination (logged).
- Finalists: the PREREG's rule. Neighbours: for a grid row, every row one step away on each axis of its grid must also have a
  positive pooled difference. Recipes in finalists.json; each must reproduce its 2025 fold exactly before it is written.
- Also on the walk-forward years: `robust.mc_days` (10,000 day resamples, Rs 2 lakh start, floor Rs 1.6 lakh = the -Rs 40k
  account stop) for the baseline and each finalist; `robust.sign_flip_p` on the finalist-minus-baseline day differences;
  200 random-entry twins of the baseline (each baseline trade replaced by a random index with a table that day, not on its
  expiry day, and a random side, entered at 09:20 at its 1-ITM strike, priced with the app exit at 2x), `robust.twin_p`.
