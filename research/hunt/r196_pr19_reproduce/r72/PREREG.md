# R196 (R72 part) pre-registration: reproduce PR 19's R72 Breadth Donchian claim

Written 29 Nov 2026, BEFORE any R196 number was computed. Only the PR's code (commit 457588dc, `BreadthDonchianArm.kt`,
"Verified Options-Buying Upgrades"; `HybridBudgetSizing.kt` at 88428d91, 09cc2e75, 6abd822d), R29's PREREG / `sim.py`,
R30's `r30data.py`, R72's `r72rules.py`, R195's `r195rules.py` and the lake's file list / schema had been read. Research only:
nothing in `android/**` changes. Owner: Boss (they/them).

**Signal source: the index.** The five indices' (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX) own 5-minute bars. Option
data enters only as a filter (the ATM straddle vs 09:20, ATM IV for the FK gate) and as the traded instrument. Only options are
bought (ATM call on an up break, ATM put on a down break).

## The claim being checked

PR 19 (`BreadthDonchianArm.kt`, `MAX_OPPOSING_WICK`): "Verified across 4/4 Ex-BANKNIFTY indices in both Design (Jul 2024 -
Dec 2025) and Holdout (Jan - Oct 2026): multi-slot str>0 & brk>=0.50 lifts 1x PnL +Rs 1,66,233 -> +Rs 2,11,404 (2x
+Rs 2,04,878), PF 1.33 -> 1.48, day-t +2.49 -> +2.88". Read here as: on Jul 2024 - Oct 2026, the Ex-BN breaks with
straddle_vs_0920 > 0 and breakStrength >= 0.50 make +Rs 1,66,233 at 1x slippage; adding the wick < 0.35 filter makes
+Rs 2,11,404 (+Rs 2,04,878 at 2x). The PR's research code is not in the repository, so its exit, slot model and window are
inferred (below); every inference is a stated reading, not the author's code.

## Data

`~/.cache/iraalgo/r186ext_nov/lake_joined` (R195's join of the Drive lake, 2024-2026, ends 13 Nov 2026): index 1-minute
files and rolling nearest-expiry options (`opt_<IDX>_WEEK_<YEAR>`, ATM-10..+10; after Nov 2024 the nearest expiry of
BANKNIFTY / FINNIFTY / MIDCPNIFTY is the monthly). Option tables are built with R29's `r29data.build` (LAST_DAY moved to
13 Nov 2026) into `~/.cache/iraalgo/r196/r29` (outside git). Index history from 1 Jan 2024 warms the channels; signals are
used from 1 Jul 2024.

## Signals (fixed)

- 5-minute bars: session-anchored at 09:15, bar b = minutes 5b..5b+4 (R51 `fam_r44.bars5`: open of the first printed
  minute, max high, min low, last close; a bar with no printed minute is absent). One continuous series per index.
- R72 C1 breadth break (`r72rules.breadth_breakout`, M = 4): close above the previous 20 bars' highest high (below the
  lowest low) on at least 4 of the 5 indices on the same (day, bar); each breaking index gets the signal, after 100 bars of
  warm-up. BANKNIFTY votes but is never traded (Ex-BN execution: NIFTY, FINNIFTY, MIDCPNIFTY, SENSEX).
- Entry minute = the bar's close time (row 5(b+1)); window 09:20 - 15:10 (`DonchianArm.inWindow`). Expiry days are traded
  (the PR's `filteredSignals` has no expiry rule) with R29's 15:05 square-off; one sensitivity variant drops them.
- Filters (PR's `filteredSignals`, as R195 ported them): opposing wick < 0.35 of the bar's range; breakStrength =
  (close - previous 20-bar high) / ATR (mean true range of bars i-13..i, the bar included), mirror for puts, >= 0.50;
  str > 0: straddle_vs_0920 > 0, R30's definition: (ATM CE close + ATM PE close) / spot at the signal bar's last minute,
  divided by the same at the 09:20 minute (row 5), minus 1; unknown (no ATM pair, or a signal before 09:21) fails, as the
  PR's `straddleExpanding` does.
- FK gate (optional in the PR): directional semi-vol of the day's index 1-minute log returns up to the signal minute (the
  last 30, at least 15; only returns in the trade's direction squared, mean x 2, sqrt, annualised by sqrt(252 x 375) x 100)
  divided by max(1, ATM IV %) (mean of CE / PE IV at offset 0 at the signal minute, IV > 0 only) >= 0.70.

## Trades (R29's simulator, unchanged)

ATM strike (offset 0 at the signal row t = 5b+4; R29 `strike_for`), filled at the option's open of row t+1, R29 fills
(`Fills("liq")`: 5 bps + 1/2/4-tick half-spread by volume, stops 10 bps + 2x ticks) and `Costs("app")` charges; 1 lot at the
lot in force (R29's schedule). 2x = twice the half-spread. Exits (R29 `EXITS`): X1 lock (-30% stop; at +Rs 1,000 a lot on a
minute close the stop goes to best close - Rs 500 / qty, only up; 60 min), X4 time (30 min, -40% catastrophic stop); square-off
15:20 (15:05 expiry days).

## Slot models (fixed)

- MS "multi-slot" (my reading; R29's own rule): one open trade per index at a time (a break on an index with a trade still
  open is skipped), at most 3 entries per index a day.
- S1 "strict 1-position": one open trade in the whole account; breaks on the same bar ranked by breakStrength (highest first);
  a break whose 1 lot costs more than Rs 56,000 is skipped and the next one tried; per-index cap 3 a day.
- B2 (HybridBudgetSizing at 6abd822d): S1 with at most 1 R72 trade a day, entry minute <= 13:30, cost cap Rs 50,000, X1.
A trade list is always 1 lot; entry premium and lot size are saved so the coordinator can apply the PR's sizing.

## Variants (all counted; 20)

| id | filters | exit | slot |
|---|---|---|---|
| A0 | none (Ex-BN breaks) | X4 | MS |
| A1 | str + brk | X4 | MS |
| A2 | str + brk + wick | X4 | MS |
| A2n | as A2, no expiry days | X4 | MS |
| B0, B1, B2x | as A0, A1, A2 | X1 | MS |
| C4 | str + brk + wick | X4 | S1 |
| C1 | str + brk + wick | X1 | S1 |
| D | str + brk + wick | X1 | B2 |
| F4 | A2 + FK | X4 | MS |
| FD | D + FK | X1 | B2 |
| H1-H8 | str + brk + wick | below | MS |

Win-rate hunt exits (stop / target / time; R29 simulator, target fills a tick through): H1 -30% / +10% / 30 min; H2 -40% /
+10% / 60; H3 -30% / +15% / 30; H4 -40% / +15% / 60; H5 -30% / +20% / 45; H6 X1 with lock at +Rs 500 a lot, gap Rs 250, 60
min; H7 R29 X3 (-20% / +40% / 30); H8 R29 X2 (trail).

**Selection rule for the hunt (fixed now):** on design (Jul 2024 - Dec 2025) only, among H1-H8 pick the one with win rate
>= 70% and the highest net; none at >= 70%: the highest win rate with net > 0. Its Jan - Oct 2026 and 1 - 13 Nov 2026 numbers
are then read once and reported as they come. A "~75% win with good profit" claim needs >= 70% wins and net > 0 at 2x in both
later periods.

## Reported

Per variant and period (Jul 2024 - Dec 2025; Jan - Oct 2026; 1 - 13 Nov 2026; and Jul 2024 - Oct 2026 for the PR
comparison): trades, win rate, net at 1x and 2x, profit factor, max drawdown (daily), worst month, worst day, day-t (t of daily
nets), per index. Day-t p-values (one-sided) get Benjamini-Hochberg across all variants (20 pre-registered + 4 post hoc), descriptive only.

**Honesty caveat:** Jul 2024 - Oct 2026 is inside the PR's own sample (its filters were chosen there), so agreement is a
reproduction, not evidence. Only 1 - 13 Nov 2026 (9 sessions) is after it. No gate is passed here; nothing in the app changes.

## Amendment A (29 Nov 2026, after the 20 variants above were read; before these two were computed)

The 20 pre-registered variants are reported as they came. The PR's "multi-slot" may have had no per-index day cap (R29's cap of
3 is my reading). Two post-hoc sensitivity variants, labelled post hoc and counted (22 in all): `B1u` and `B2xu` = B1 and B2x
(X1, multi-slot) with no per-index day cap. They do not change the hunt's pick or any verdict above; they only show how much
of the gap to the PR's number the cap explains.

## Amendment B (29 Nov 2026, post hoc, requested by the coordinator after all 22 variants above were read)

To match a third-party report Boss shared ("R72 Zero-ML PR19 + FK Dir >= 0.70 (X1, strict 1-position <= Rs 56k)", Jan - Oct
2026: 117 trades, 76.9% win, +Rs 47,595), two more variants, labelled post hoc and counted (24 in all): `F1` = str + brk +
wick + fk, X1, multi-slot (as B2x); `F1s` = the same with the strict 1-position slot (S1, Rs 56,000 cap). Same data, code and
periods; they change no earlier pick or verdict.
