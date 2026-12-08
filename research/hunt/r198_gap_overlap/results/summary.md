# R198: why R196 sits below PR 19, and both arms under one account-wide position

Written 29 Nov 2026 for Boss. Pre-registration: `PREREG.md` (written before any number). Research only; nothing in the app
changes. Signal source: the index for both arms; only options are bought. Jul 2024 - Oct 2026 is PR 19's own sample (its
rules were chosen there); only 1 - 13 Nov 2026 (9 sessions) is after it. Every number is 1 lot unless it says "sized".

**Checks:** with the base settings, R198's re-implemented simulator gives R196's saved lists exactly (R72 B2x 908 trades
to 13 Nov, Liquidity A 304, Liquidity FK 190; every trade and net equal, largest difference Rs 0.00). R196's code was not
changed.

## Task A: the gap

PR 19 has no description and never committed its harness. Its code comments state only the window (Jul 2024 - Oct 2026),
"real 1m option prices", 1x / 2x slippage and the Rs 56k one position. It says nothing on the fill minute, charges,
slippage model, lot sizes or time stop, so each "PR side" below is a reading (PREREG). Its 1x -> 2x cost (Rs 4.9 a
Liquidity trade vs R196's Rs 7.8) shows its slippage was smaller than R29's.

### What explains it

- **The fill minute is the biggest single cause.** Buying at the signal minute's close instead of the next minute's open
  adds Rs 52,268 to R72 (more than its whole Rs 27,896 gap) and Rs 11,527 to Liquidity (half its gap). After a break, the
  next minute's open is on average 0.28% (about Rs 50 a lot) above the signal minute's close (1,183 R72 breaks; higher on
  54% of them).
- **Smaller slippage and today's lot sizes** add the rest for Liquidity: Rs 4,608 and Rs 3,876. **Dated charges** add
  little: Rs 1,791 (Liquidity) and Rs 4,739 (R72).
- **For Liquidity, the first four steps land almost exactly on PR 19's claim.** That is 308 trades, 69.8%, Rs 1,18,979,
  PF 1.75, against the claim of 292, 68.8%, Rs 1,20,233, PF 1.90.
- **For R72, the fill step alone overshoots the claim.** Fill alone: 898 trades, PF 1.44, Rs 2,35,776. Fill plus dated
  charges: Rs 2,40,515 against Rs 2,11,404 claimed. Its other differences are not pinned down here. Amendment A of R196
  showed the per-index day cap can move R72 by about Rs 20k.
- **Dropping the X1 time stop or buying 1-ITM moves the numbers away from the claim.** Liquidity's win rate jumps to about
  80% against the claimed 68.8%. So PR 19's harness most likely kept the 60-minute stop and bought ATM, even though its
  arm code buys 1-ITM.
- **Period start is not a cause.** PR 19 states Jul 2024. Starting on 28 Nov 2024 instead removes Rs 5,857 (R72) and
  Rs 6,776 (Liquidity), which takes the numbers further from the claim.

### Which assumptions are more realistic

- **Fill:** ours (the next minute's open) is more realistic. A break is known only when its bar closes, so an order can
  reach the market only after that. PR 19's reading is a fill at a price nobody could trade at, and it is worth +Rs 50 a
  lot on every trade.
- **Slippage:** ours (R29's volume-based half-spread, 5 bps, stops 2x) is closer to a thin option's real book than 1
  tick.
- **Charges:** ours (Costs('app'), today's 0.15% STT) is the cost a trade pays from now on. The dated rates are right for
  history but flatter what Boss would earn going forward.
- **Lots:** the lot in force on the day is right for history. Today's lot only rescales the rupees of 2024.
- **Overall:** R196's numbers, 15-20% below PR 19's, are the better guide to what these rules earn.

### R72 B2x: R196 base 895 trades, 62.0%, Rs 1,83,508, PF 1.32; PR 19 claim - trades, -, Rs 2,11,404, PF 1.48; gap Rs 27,896

One switch at a time (from R196's base):

| switch | trades | win | net | change | PF |
|---|---|---|---|---|---|
| fill at the signal minute's close | 898 | 63.2% | Rs 2,35,776 | +Rs 52,268 | 1.44 |
| charges at the day's rates (dated) | 895 | 62.0% | Rs 1,88,238 | +Rs 4,730 | 1.33 |
| slippage 1 tick, no bps | 895 | 62.4% | Rs 2,07,180 | +Rs 23,672 | 1.37 |
| today's lot on every day | 906 | 63.7% | Rs 1,73,535 | -Rs 9,973 | 1.28 |
| no X1 time stop | 873 | 67.5% | Rs 1,58,329 | -Rs 25,179 | 1.24 |
| 1-ITM strike (PR 19's arm code) | 899 | 63.7% | Rs 2,09,512 | +Rs 26,004 | 1.37 |
| charges none (gross) (sensitivity) | 895 | 62.9% | Rs 2,54,708 | +Rs 71,200 | 1.47 |
| slippage zero (sensitivity) | 895 | 62.6% | Rs 2,13,830 | +Rs 30,322 | 1.38 |
| X1 time stop 30 min (sensitivity) | 914 | 55.0% | Rs 1,33,529 | -Rs 49,979 | 1.25 |
| X1 time stop 90 min (sensitivity) | 893 | 63.4% | Rs 1,67,660 | -Rs 15,848 | 1.27 |
| period from 28 Nov 2024 (sensitivity) | 766 | 64.9% | Rs 1,77,651 | -Rs 5,857 | 1.35 |

Cumulative waterfall (each step on top of the last):

| step | trades | win | net | step change | share of the gap | PF |
|---|---|---|---|---|---|---|
| R196 base | 895 | 62.0% | Rs 1,83,508 | | | 1.32 |
| + fill at the signal minute's close | 898 | 63.2% | Rs 2,35,776 | +Rs 52,268 | 187% | 1.44 |
| + charges at the day's rates (dated) | 898 | 63.4% | Rs 2,40,515 | +Rs 4,739 | 17% | 1.45 |
| + slippage 1 tick, no bps | 898 | 63.8% | Rs 2,59,474 | +Rs 18,959 | 68% | 1.49 |
| + today's lot on every day | 910 | 65.0% | Rs 2,55,008 | -Rs 4,466 | -16% | 1.44 |
| + no X1 time stop | 892 | 70.2% | Rs 2,26,680 | -Rs 28,328 | -102% | 1.34 |
| + 1-ITM strike (PR 19's arm code) | 900 | 72.7% | Rs 2,83,078 | +Rs 56,398 | 202% | 1.43 |
| PR 19 claim | - | - | Rs 2,11,404 | residual -Rs 71,674 | | 1.48 |

### Liquidity A: R196 base 303 trades, 69.6%, Rs 97,177, PF 1.63; PR 19 claim 292 trades, 68.8%, Rs 1,20,233, PF 1.9; gap Rs 23,056

One switch at a time (from R196's base):

| switch | trades | win | net | change | PF |
|---|---|---|---|---|---|
| fill at the signal minute's close | 305 | 68.5% | Rs 1,08,704 | +Rs 11,527 | 1.72 |
| charges at the day's rates (dated) | 303 | 69.6% | Rs 98,962 | +Rs 1,785 | 1.65 |
| slippage 1 tick, no bps | 303 | 69.6% | Rs 1,04,044 | +Rs 6,867 | 1.69 |
| today's lot on every day | 307 | 70.4% | Rs 1,00,956 | +Rs 3,779 | 1.61 |
| no X1 time stop | 285 | 79.3% | Rs 1,40,927 | +Rs 43,750 | 1.93 |
| 1-ITM strike (PR 19's arm code) | 304 | 70.1% | Rs 1,09,168 | +Rs 11,991 | 1.71 |
| charges none (gross) (sensitivity) | 303 | 69.6% | Rs 1,22,947 | +Rs 25,770 | 1.84 |
| slippage zero (sensitivity) | 303 | 69.6% | Rs 1,05,952 | +Rs 8,775 | 1.7 |
| X1 time stop 30 min (sensitivity) | 306 | 61.4% | Rs 94,975 | -Rs 2,202 | 1.75 |
| X1 time stop 90 min (sensitivity) | 298 | 71.5% | Rs 1,03,888 | +Rs 6,711 | 1.63 |
| period from 28 Nov 2024 (sensitivity) | 258 | 71.3% | Rs 90,401 | -Rs 6,776 | 1.66 |

Cumulative waterfall (each step on top of the last):

| step | trades | win | net | step change | share of the gap | PF |
|---|---|---|---|---|---|---|
| R196 base | 303 | 69.6% | Rs 97,177 | | | 1.63 |
| + fill at the signal minute's close | 305 | 68.5% | Rs 1,08,704 | +Rs 11,527 | 50% | 1.72 |
| + charges at the day's rates (dated) | 305 | 68.5% | Rs 1,10,495 | +Rs 1,791 | 8% | 1.74 |
| + slippage 1 tick, no bps | 305 | 68.8% | Rs 1,15,103 | +Rs 4,608 | 20% | 1.77 |
| + today's lot on every day | 308 | 69.8% | Rs 1,18,979 | +Rs 3,876 | 17% | 1.75 |
| + no X1 time stop | 291 | 79.7% | Rs 1,45,337 | +Rs 26,358 | 114% | 1.86 |
| + 1-ITM strike (PR 19's arm code) | 296 | 81.8% | Rs 1,68,892 | +Rs 23,555 | 102% | 2.07 |
| PR 19 claim | 292 | 68.8% | Rs 1,20,233 | residual -Rs 48,659 | | 1.9 |

## Task B: one position across the whole account

- **Liquidity lists with the exit minute:** `~/.cache/iraalgo/r198_gap/liq_trades_A_exit.parquet` (304 trades) and
  `liq_trades_FK_exit.parquet` (190), outside git, with `exit_time` and `exit_row`. They equal R196's lists in every
  other column. R196's `liq196sim` was not touched; the lists come from a wrapper in this folder.
- **Rules:** PR 19's sizing, as in R196's combine. That is one trade a day per arm, entries until 13:30, R72 Rs 40k up to
  2 lots, Liquidity Rs 50k up to 5. Net at more than 1 lot is the 1-lot net times the lots.
- **The strict walk:** every filtered and priced candidate of both arms goes in time order, with Liquidity first on the
  same minute. A candidate is taken only when no trade of either arm is open and its arm has not traded that day.
- **Three walks are shown:**
  - R196's per-arm combine as it is: each arm's first trade a day, and the arms may overlap.
  - The same candidates walked per arm without the account rule. This differs only where a lot too dear for the budget
    lets the next break in.
  - The strict one-position walk.

### PR19 (R72 B2x + Liq A)

| period | walk | trades | win | net | PF | max DD | worst month | trades sized | net sized | PF sized | max DD sized | worst month sized |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Jul 2024 - Dec 2025 | R196 per-arm combine (as is) | 268 | 62.7% | Rs 58,858 | 1.4 | Rs 14,339 | 2024-08 -Rs 6,951 | 267 | Rs 1,26,050 | 1.35 | Rs 40,155 | 2024-08 -Rs 28,974 |
| Jul 2024 - Dec 2025 | per-arm walk (no account rule) | 268 | 62.7% | Rs 58,858 | 1.4 | Rs 14,339 | 2024-08 -Rs 6,951 | 268 | Rs 1,37,209 | 1.38 | Rs 40,155 | 2024-08 -Rs 28,974 |
| Jul 2024 - Dec 2025 | strict one position | 247 | 64.4% | Rs 83,454 | 1.67 | Rs 9,669 | 2024-08 -Rs 6,010 | 247 | Rs 1,76,137 | 1.56 | Rs 37,026 | 2024-08 -Rs 27,092 |
| Jan - Oct 2026 | R196 per-arm combine (as is) | 167 | 71.9% | Rs 44,526 | 1.46 | Rs 11,693 | 2026-02 -Rs 5,297 | 165 | Rs 1,19,169 | 1.68 | Rs 30,916 | 2026-02 -Rs 14,004 |
| Jan - Oct 2026 | per-arm walk (no account rule) | 167 | 71.9% | Rs 44,526 | 1.46 | Rs 11,693 | 2026-02 -Rs 5,297 | 166 | Rs 1,20,530 | 1.69 | Rs 30,916 | 2026-02 -Rs 14,004 |
| Jan - Oct 2026 | strict one position | 149 | 71.8% | Rs 46,754 | 1.55 | Rs 9,847 | 2026-10 -Rs 3,950 | 148 | Rs 1,24,254 | 1.78 | Rs 30,954 | 2026-02 -Rs 12,467 |
| 1 - 13 Nov 2026 | R196 per-arm combine (as is) | 7 | 42.9% | -Rs 7,414 | 0.27 | Rs 7,414 | 2026-11 -Rs 7,414 | 7 | -Rs 10,856 | 0.27 | Rs 11,606 | 2026-11 -Rs 10,856 |
| 1 - 13 Nov 2026 | per-arm walk (no account rule) | 7 | 42.9% | -Rs 7,414 | 0.27 | Rs 7,414 | 2026-11 -Rs 7,414 | 7 | -Rs 10,856 | 0.27 | Rs 11,606 | 2026-11 -Rs 10,856 |
| 1 - 13 Nov 2026 | strict one position | 6 | 50.0% | -Rs 4,235 | 0.39 | Rs 6,919 | 2026-11 -Rs 4,235 | 6 | -Rs 7,677 | 0.34 | Rs 11,606 | 2026-11 -Rs 7,677 |

Strict walk skips (whole sample): 1 lot {'late': 322, 'arm_done': 721, 'budget': 0, 'busy': 157, 'taken': 402}; sized {'late': 322, 'arm_done': 720, 'budget': 3, 'busy': 156, 'taken': 401}

### PR19+FK (R72 F1 + Liq FK)

| period | walk | trades | win | net | PF | max DD | worst month | trades sized | net sized | PF sized | max DD sized | worst month sized |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Jul 2024 - Dec 2025 | R196 per-arm combine (as is) | 215 | 69.8% | Rs 97,032 | 2.08 | Rs 9,287 | 2024-08 -Rs 5,775 | 214 | Rs 2,36,804 | 2.1 | Rs 25,148 | 2024-08 -Rs 23,492 |
| Jul 2024 - Dec 2025 | per-arm walk (no account rule) | 215 | 69.8% | Rs 97,032 | 2.08 | Rs 9,287 | 2024-08 -Rs 5,775 | 215 | Rs 2,47,963 | 2.15 | Rs 25,148 | 2024-08 -Rs 23,492 |
| Jul 2024 - Dec 2025 | strict one position | 199 | 72.4% | Rs 1,13,640 | 2.48 | Rs 9,287 | 2025-03 -Rs 4,291 | 199 | Rs 2,70,597 | 2.43 | Rs 21,945 | 2024-08 -Rs 20,290 |
| Jan - Oct 2026 | R196 per-arm combine (as is) | 113 | 78.8% | Rs 65,230 | 2.42 | Rs 6,875 | 2026-07 -Rs 741 | 112 | Rs 1,17,384 | 2.19 | Rs 18,684 | 2026-08 -Rs 8,518 |
| Jan - Oct 2026 | per-arm walk (no account rule) | 113 | 78.8% | Rs 65,230 | 2.42 | Rs 6,875 | 2026-07 -Rs 741 | 112 | Rs 1,17,384 | 2.19 | Rs 18,684 | 2026-08 -Rs 8,518 |
| Jan - Oct 2026 | strict one position | 103 | 76.7% | Rs 54,396 | 2.18 | Rs 6,875 | 2026-07 -Rs 1,946 | 102 | Rs 1,05,702 | 2.07 | Rs 19,632 | 2026-08 -Rs 9,466 |
| 1 - 13 Nov 2026 | R196 per-arm combine (as is) | 3 | 33.3% | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 | 3 | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 |
| 1 - 13 Nov 2026 | per-arm walk (no account rule) | 3 | 33.3% | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 | 3 | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 |
| 1 - 13 Nov 2026 | strict one position | 3 | 33.3% | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 | 3 | -Rs 5,013 | 0.07 | Rs 5,013 | 2026-11 -Rs 5,013 |

Strict walk skips (whole sample): 1 lot {'late': 218, 'arm_done': 431, 'budget': 0, 'busy': 94, 'taken': 305}; sized {'late': 218, 'arm_done': 431, 'budget': 2, 'busy': 93, 'taken': 304}


### Reading

- **Over the whole sample, the strict rule skipped 157 PR19 candidates and 94 PR19+FK candidates** because the other
  arm's trade was still open (1 lot).
- **PR19 (R72 B2x + Liquidity A): the strict rule helps.** Jul 2024 - Dec 2025 at 1 lot: 247 trades, 64.4%,
  Rs 83,454, PF 1.67, against 268, 62.7%, Rs 58,858, PF 1.40 per arm. Jan - Oct 2026: Rs 46,754 against Rs 44,526. Max
  drawdown is lower in both periods.
- **Why it helps:** when one arm's trade is still open, the other arm's break is skipped and that arm may take a later
  break the same day instead. Here, on this sample, the swaps happened to help. Which trades were swapped is not studied.
- **PR19+FK (R72 F1 + Liquidity FK): the strict rule helps in Jul 2024 - Dec 2025 and costs in Jan - Oct 2026.** It adds
  Rs 16,608 in 2024-25 (Rs 1,13,640 against Rs 97,032) but costs Rs 10,834 in Jan - Oct 2026 (103 trades, 76.7%,
  Rs 54,396 against 113, 78.8%, Rs 65,230).
- **1 - 13 Nov 2026 loses money under every walk** (3 - 7 trades: far too few to judge).
- **These numbers do not decide anything.** They are in PR 19's own sample, and the order of priority (Liquidity first)
  and the later-break effect are untested ideas. Nothing passes a gate here.
