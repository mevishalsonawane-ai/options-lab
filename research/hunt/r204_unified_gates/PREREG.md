# R204: "Unified R72 5m + Liquidity 15/30m with three zero-ML gates" (Gemini's claim, pasted by Boss 30 Nov 2026), tested

This plan was written before any number was computed. Research only: nothing in the app changes. Signal source: the index,
for every rule and gate. Only the option is bought.

## The claim (as pasted)
On 21 Nov 2024 - 31 Oct 2026, with the X1 exit and a strict one-position account of at most Rs 50,000:

| Configuration | Trades | Win | Net at 1x / 2x |
|---|---|---|---|
| Baseline R72 5m + wick < 0.35, all 5, 1 lot | 531 | 64.0% | +Rs 91,449 / +Rs 87,084 |
| Enhanced R72 5m (break >= 0.5 ATR, FK >= 0.70, entries <= 13:30, Ex-BN), 1 lot | 229 | 72.9% | +Rs 93,233 |
| Enhanced Liquidity 15m + 30m (straddle > 0, wick < 0.35, FK >= 0.60, <= 13:30, all 5), 1 lot | 146 | 71.2% | +Rs 75,056 |
| Unified, all 5, 1 lot | 359 | 71.6% | +Rs 1,32,894, DD -Rs 14,520 |
| Unified, Ex-BN, 1 lot | 311 | 73.0% | +Rs 1,28,465 |
| Unified, all 5, <= Rs 50k up to 3 lots | 359 | 71.6% | +Rs 2,77,227, DD -Rs 30,912 |
| Unified, Ex-BN, <= Rs 50k up to 3 lots | 311 | 73.0% | +Rs 2,69,177 |

## The rules, as read (fixed now; the R196 / R197 definitions)
- **R72 5m:** R196's raw R72 candidates, plus all three of:
  - break strength (close past the 20-bar channel, over ATR14) >= 0.50;
  - FK directional semi-vol 30 / ATM IV >= 0.70;
  - entry <= 13:30.

  Run Ex-BN and all-5 side by side.
- **Liquidity:** the 15-minute and 30-minute books on all five indices (R197 fk_liq's book set), plus all of:
  - straddle_vs_0920 > 0;
  - opposing wick < 0.35;
  - FK Parkinson 30 / ATM IV >= 0.60;
  - entry <= 13:30.
- **Baseline:** R72 5m with opposing wick < 0.35, all 5 indices.
- **Unified:** one open position across the whole account; Liquidity goes first on a tie, otherwise first come first served.
- **Exit:** X1 (-30%; after +Rs 1,000 a lot, trail at the best close minus Rs 500 a lot; 60 minutes). The app's exits are run
  as a second exit.
- **Sizing:**
  - 1 lot;
  - "<= Rs 50k up to 3 lots": lots = the most of 3, 2, 1 whose cost (premium x qty) is at most Rs 50,000. With one position
    at a time, the Rs 50,000 is the cap on what is deployed, not compounding.
  - "Ex-BN" drops BANKNIFTY trades.
- **Costs:** R29's engine (the next minute's open, half-spread from volume, dated charges), at 1x and 2x.

Every reading the pasted text leaves open goes in Amendment A, written before any number.

## Tests
1. **Reproduce:** 21 Nov 2024 - 31 Oct 2026, every row of the table. Explain any gap with R198's waterfall method; R198
   showed fills at the signal minute's close inflate profit.
2. **Unseen years (the real test):** the same frozen rules on Aug 2021 - Dec 2023 (R198's lake, read once for this rule set).
   Report per year.
   - Pass bar: net > 0 at 2x, day-level t >= 2.0, and a win rate within 10 points of the in-sample rate.
3. **The app's exits:** the same entries on R198's app engine, from 21 Nov 2024.
4. **1 - 13 Nov 2026:** reported apart. These are the only days after the claim's window.
5. **The account limits:** check the claimed "-Rs 40k total, -Rs 13k a month" fit, 1 lot and up to 3 lots, in every period.

## Reported
For every configuration and period: trades, win %, net at 1x and 2x, PF, max DD, worst month and day-level t. Plus
2021 / 2022 / 2023 separately, and design (Nov 2024 - Dec 2025) against Jan - Oct 2026.

## Amendment A (30 Nov 2026, written BEFORE any R204 number was computed: no candidate count, trade, win rate or P&L)

Only R196 / R197 / R198 / R199 code, PREREGs, data reports and the cache's file list had been read. The plan above is
unchanged; this fixes every reading it leaves open.

**Data and windows.**
- In sample: R196's tables (`~/.cache/iraalgo/r196`, the joined lake to 13 Nov 2026). Claim window = 21 Nov 2024 - 31 Oct
  2026 (Test 1); split design 21 Nov 2024 - 31 Dec 2025 vs Jan - Oct 2026; 1 - 13 Nov 2026 apart (Test 4).
- Unseen (Test 2): R199's era-a tables (`~/.cache/iraalgo/r199/liq/seg_a` and `lake_a`: R198's 2021-2023 tables for the four
  indices plus BANKNIFTY's options built by R199 from the Drive files), read through R196's code. Trades 1 Aug 2021 - 31 Dec
  2023 (options exist from Aug 2021); reported 2021 / 2022 / 2023 and total. `results/UNSEEN_READ` (UTC time first) is
  written before the 2021-2023 tables are built; the build refuses to run again once it exists.

**R72 5m.** R196's raw candidates (`r196study.candidates` rule: M = 4 of 5 breadth break, entry 09:20 - 15:10, ATM at t,
expiry days traded with R29's 15:05 square-off) re-built by R204 so that BANKNIFTY is also traded (the "all 5" rows); its ATM
IV is R196's Liquidity IV grid (the same rule: mean ATM CE / PE IV > 0 per minute). Gates: break strength, wick, FK
semi-vol 30 / IV, straddle_vs_0920 are R196's / R195's functions, unknown fails. "Enhanced R72" = raw + brk >= 0.50 + FK >=
0.70 + entry <= 13:30 only (no straddle or wick gate, as the plan reads). Same-bar breaks rank by break strength (highest
first); at most 3 entries per index a day (R196's S1). An extra row "Enhanced R72, all 5" is reported, labelled extra.

**Liquidity.** 10 books = {FINNIFTY, MIDCPNIFTY, NIFTY, SENSEX, BANKNIFTY} x {15, 30} minutes (R196 `signals.parquet` and
R197 `signals_extra.parquet`; for 2021-2023 the same `liq196signals.index_signals` run on era a, from 1 Aug 2021). Its own
rules stay (room, no entry on the index's expiry day, sessions >= 300 minutes, bar closes 09:20 - 14:00). Same entry minute:
30 before 15, then the order FIN, MID, NIFTY, SENSEX, BN. Gates: straddle_vs_0920 > 0 (R196, unknown fails), opposing wick <
0.35 (`passes_wick`), FK Parkinson 30 / ATM IV >= 0.60 (R196, unknown fails), entry minute <= 13:30.

**Account (every row).** Strict one position across the rows' arms: candidates in time order of the entry row; same entry
row: Liquidity first, then the arm's own rank. A candidate is taken only if its entry row is after the open trade's exit row
(R196's busy rule). A candidate with no fill, or whose cost fails the cap, never takes the slot. No per-arm daily cap.
Cost cap for every row and both arms: fill price x qty x lots <= Rs 50,000 (this replaces R196's Rs 56k checks); at 1 lot a
lot over Rs 50,000 is skipped. "Up to 3 lots": lots = the largest of 3, 2, 1 within Rs 50,000, else skipped. The exit path is
the same per lot (X1's lock is per lot); net at L lots = (exit - entry) x qty x L - dated charges on qty x L, fills as one
lot (R198's convention). Entries <= 13:30 apply to the rows that name it (Baseline has none). Ex-BN removes BANKNIFTY
candidates of both arms before the walk. The walk is decided at 1x; 2x is the same trades at twice the half-spread (a trade
that would not fill at 2x keeps its 1x net, R196).

**Costs.** R29 X1 through `r198_gap_overlap/r198sim.x1` (equal to R29's at the defaults), next minute's open, R29 'liq'
fills, `Costs("dated")` at 1x and 2x. The waterfall (Test 1, every row re-walked): cumulative, fill at the signal minute's
close -> slippage 1 tick -> today's lots (the lot in force on 13 Nov 2026); one at a time: app charges, zero slippage, no X1
time stop.

**Statistics.** `r198_app_exits/r198lib.stats`: trades, win (net > 0 at 1x), net 1x / 2x, PF, max DD of the daily equity,
worst month, worst day, day-t (days with a trade) at 1x and 2x. "Reproduces" (descriptive, R196's tolerance): trades within
+-15%, win within +-4 points, net within +-25%.

**Unseen pass bar (Test 2), per row, on the total 1 Aug 2021 - 31 Dec 2023:** net at 2x > 0, day-t at 2x >= 2.0, and win
within 10 points of the same row's Test 1 win. Years are descriptive.

**Test 3 (app exits).** R198 Part 2's method: each trade a row took under X1 (und, day, entry row, side, our ATM strike) is
priced on R186's engine under APP (R72: its own exits + breakeven at +10% + L500; Liquidity: its own exits + LBE, index exits
from the R186 candidate with the same index, day, entry row, side and book minutes; none found: no index exits, counted).
No re-walk. 1x = SLIP1, 2x = SLIP2, dated charges, lots as walked. X1 on the same engine is shown for parity.

**Test 5.** "Fits the limits" = max DD of the daily equity <= Rs 40,000 and worst calendar month >= -Rs 13,000, at 1x and 2x,
per period and row.

## Amendment B (30 Nov 2026, POST HOC: after Test 1's base table and the pre-registered waterfall were read; before these were computed)

Test 1 did not reproduce (more trades, lower win rate and net than the claim). Two post-hoc readings, labelled post hoc
wherever shown, on the claim window only, every row re-walked. They change no table, verdict or pass bar above, and the
unseen years (Test 2) are not re-read for them.
- R198's two remaining cumulative waterfall steps, in its own order: `wf4` = wf3 + no X1 time stop (out only by the stop,
  the lock or the square-off); `wf5` = wf4 + the 1-ITM strike (PR 19's arm code).
- One trade a day per arm (PR 19's HybridBudgetSizing, as R198 Task B's strict walk), on the base pricing and on wf5: asks
  whether a day cap explains the claim's smaller trade counts.
