# R198 pre-registration: PR 19's rules on 2021-2023, years never used to choose them

Written 29 Nov 2026, BEFORE any 2021-2023 signal, trade or P&L was computed. Only R196's code, PREREG files and results
(Jul 2024 - 13 Nov 2026), R29's simulator and loader, `obuy/costs.py` and the Drive lake's file list had been read. Research
only: nothing in `android/**` changes. Owner: Boss (they/them).

**Signal source: the index.** As R196: R72 reads the five indices' own 5-minute bars, Liquidity 15+5 reads each book's index
candles. Option data enters only as filters (the ATM straddle vs 09:20, ATM IV for the FK gates) and as the traded instrument.
Only options are bought (ATM CE on an up signal, ATM PE on a down signal).

## Why this test

PR 19's filters (straddle_vs_0920 > 0, breakStrength >= 0.50, opposing wick < 0.35, the FK gates, the HybridBudgetSizing) were
chosen on Jul 2024 - Oct 2026. R196 reproduced them there (in sample). The lake also holds 2021-2023, which no step of PR 19,
R72 (designed Nov 2024 - Oct 2026) or R196 has read. This is the first genuinely out-of-sample check of those filters.

**Not fully unseen (stated now):** R29's X1 exit (-30% stop, Rs 1,000 lock, 60 min), which every variant here uses, was mined
by R29 on 2021-2022 (discovery) and 2024 (selection), and R29 read 2023 once as its holdout. The Liquidity level logic
(LiquidityRules.kt, h4's port) is older than this lake. So 2021-2023 is unseen for PR 19's filters and sizing, not for the
X1 exit.

## Data (read once)

- Drive lake `gdrive:IraAlgo-data-lake`: `index_1m/index_1m_<IDX>_2021..2023` and `options_rolling_1m/opt_<IDX>_WEEK_<YEAR>`
  (the nearest expiry, ATM-10..+10) copied to `~/.cache/iraalgo/r198_lake/` (NIFTY files reused from R197's copy, hard-linked).
  Only the WEEK (nearest-expiry) files are read, exactly as R196. BANKNIFTY options are not needed (Ex-BN: BANKNIFTY votes in
  R72's breadth but is never traded; Liquidity A / FK have no BANKNIFTY book).
- Built tables (R29's format) and trade lists go to `~/.cache/iraalgo/r198/` (never git). Results (aggregates) to `results/`.
- `index_daily` is not read by R72 or Liquidity (only R195's join used it); its coverage is reported only.

## Era differences (handled, not tuned)

- **Indices present:** BANKNIFTY / FINNIFTY / SENSEX index minutes start 4 Aug 2021, NIFTY 1 Jan 2021, MIDCPNIFTY 31 Jan 2022.
  R72's breadth rule (`r72rules.breadth_breakout`, M = 4) counts breaks among the indices that have a bar; before MIDCPNIFTY
  exists, 4 of 4 must break. Not changed.
- **Options present:** a signal on an index with no option minutes that day cannot be priced: R72 leaves it unfilled (it takes
  no place in any slot model, as in R196) and Liquidity drops it at the straddle gate (unknown fails). Counted and reported.
  Expected from the file list: SENSEX options only in 2023 (weekly relaunch, May 2023), MIDCPNIFTY options from 2023 (the
  2022 file is near empty), FINNIFTY thin in 2021.
- **Weekly expiries** (BANKNIFTY / FINNIFTY / MIDCPNIFTY / SENSEX had weeklies then): the rolling nearest-expiry series already
  is the weekly; expiry days come from R29's own detection (R25's time-value rule) on that series, era-agnostic. Unchanged.
- **Lot sizes:** R29's dated schedule (`r29cfg.LOTS`, from `obuy/config.py`): NIFTY 75 then 50 from 23 Jul 2021, FINNIFTY 40,
  MIDCPNIFTY 75, SENSEX 10, BANKNIFTY 25 then 15 from 21 Jul 2023. 1 lot = the lot in force that day.
- **Charges:** primary = `Costs("dated")` (the rates in force on the trade date: STT 0.05% to 31 Mar 2023, 0.0625% after;
  NSE exchange 0.053% in 2021-2022, 0.0495% in 2023; BSE 0.05%). R196 used `Costs("app")` (today's rates); the app-rate
  net is kept in the JSON as a sensitivity. The X1 lock reads gross open profit, so the charge model never changes an exit.
- **Fills:** R29's `Fills("liq")` unchanged (5 bps + 1/2/4-tick half-spread by 5-minute volume; stops 10 bps + 2x ticks).
  **2x cost** = R196's 2x: twice the half-spread (R29 `spread_mult` 2), dated charges.

## Rules (frozen: R196's code and thresholds, no retuning)

R72 (`r196_pr19_reproduce/r72`): every Ex-BN R72 C1 break (M = 4), entry 09:20 - 15:10, ATM, R29 X1, filters str > 0,
brk >= 0.50, wick < 0.35, FK semi-vol / IV >= 0.70; slot models MS (one open trade per index, 3 a day per index), S1 (one in
the account, Rs 56k), B2 (S1 + 1 a day, entry <= 13:30, Rs 50k).

| id | filters | exit | slot |
|---|---|---|---|
| B2x | str + brk + wick | X1 | MS |
| D | str + brk + wick | X1 | B2 |
| F1 | str + brk + wick + FK | X1 | MS |
| F1s | str + brk + wick + FK | X1 | S1 |
| FD | str + brk + wick + FK | X1 | B2 |

Liquidity 15+5 (`r196_pr19_reproduce/liq`): A = UP-3 (Ex-BN books FIN30, MID15, NIFTY15, SENSEX15, FIN5, MID5, NIFTY5,
SENSEX5; room; no expiry day; wick < 0.35; straddle_vs_0920 > 0; HTF-first; one position, Rs 56k; ATM; X1). FK = A + the
Parkinson RV / IV >= 0.60 gate.

Combined (`r196combine` functions, PR 19's HybridBudgetSizing "B2-50k Asym"): one trade a day per arm, entries until 13:30,
R72 Rs 40k up to 2 lots, Liquidity Rs 50k up to 5 lots, a lot costing more than its budget skipped; net = 1-lot net x lots.
PR19 = R72 B2x + Liq A; PR19+FK = R72 F1 + Liq FK.

The code is imported, not copied or edited. Only the lake / cache paths and the date window (module settings) are pointed at
2021-2023 from this folder (`r198cfg.py`). One deviation, forced: R196's R72 `iv_grid` keeps IV only from 1 Jun 2024, so the
same rule (mean of ATM CE / PE IV > 0 per minute) is re-run here without that date floor (Liquidity's own `iv_grid` already
takes its start from the config).

## Periods

2021 (signals from the first day all inputs exist), 2022, 2023, and the total 1 Jan 2021 - 31 Dec 2023. Read once. Nothing
is fitted, picked or dropped after the read.

## Pass bar (fixed now; on the total 2021-2023, 1 lot; the combos as sized by PR 19)

A variant PASSES only if all three hold:
1. net > 0 at 2x cost;
2. day-level t >= 2 (mean / standard error of the daily nets on days with a trade, at 2x cost);
3. win rate (net > 0 at 1x) within 10 points of its in-sample rate (R196, Jul 2024 - Oct 2026, 1 lot, app charges):

| variant | in-sample trades | in-sample win |
|---|---|---|
| R72 B2x | 895 | 62.0% |
| R72 D | 232 | 61.6% |
| R72 F1 | 607 | 65.7% |
| R72 F1s | 362 | 67.7% |
| R72 FD | 179 | 68.7% |
| Liq A | 303 | 69.6% |
| Liq FK | 190 | 74.7% |
| PR19 combo (sized) | 432 | 66.2% |
| PR19+FK combo (sized) | 326 | 72.7% |

Per-year rows and the by-index split are descriptive. Day-t one-sided p-values get Benjamini-Hochberg across the 9 rows
(descriptive). "The 70-78% win rates hold" is read as: the FK variants' 2021-2023 win rate >= 70%.

## Reported

Per variant, per year and total, at 1 lot: trades, win %, net at 1x and 2x, PF, max drawdown (daily equity), worst month,
day-t (1x and 2x); by index; the combos at 1 lot and as sized. Coverage: per index and year, index days, option days,
index days with no option minutes, signals lost for no option / no fill.

## Amendment A (29 Nov 2026, POST HOC: after the pre-registered read above; before these numbers were computed)

The read failed every row (results/summary.md). Two checks on whether the failure is an artefact of the era, labelled post
hoc, never changing a verdict above:

- **S1 "today's lots":** the same signals and code with every trade's quantity set to the lot in force on 1 Jan 2026 (NIFTY
  65, FINNIFTY 60, MIDCPNIFTY 120, SENSEX 10 -> 20; `r29cfg.lot(und, 2026-01-01)`). X1's lock is in rupees a lot (arms at
  +Rs 1,000), so with 2021-2023's smaller lots it needs a larger premium move; this asks whether that alone explains the
  lower win rate. Dated charges as above. R72 B2x, D, F1, F1s, FD and Liquidity A, FK; combos not re-run.
- **S2 "no FINNIFTY 2021":** the read's own trade lists with FINNIFTY's 2021 trades removed (its options were thin: a
  09:20 straddle on 3 of 102 days, and two 24 Dec 2021 trades filled on a 440 print of a ~130 put). Trade-list filter only
  (slot interactions are not re-walked).
