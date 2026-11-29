# R198 pre-registration: PR 19's entries under the app's exits, and how much of the win rate is X1's

Written 29 Nov 2026, BEFORE any R198 number was computed. I had read R195's `r195study.py` / `r195rules.py` and results (the
app's exits on R186's engine), R196's R72 / Liquidity / combine code and results (PR 19 + FK under X1 on R29's engine),
R186's `r186engine.py`, R176 / R106's walk and R51's engine. Research only: nothing in `android/**` changes. Owner: Boss
(they/them).

**Signal source: the index.** R72: the five indices' 5-minute Donchian-20 breadth break. Liquidity 15+5: the index's own
5 / 15 / 30-minute candles. Option data enters only as filters (the ATM straddle vs 09:20, ATM IV for the FK gates) and as
the traded instrument. Only options are bought.

## Questions

1. What would PR 19's entries (R72 B2x-equivalent, Liquidity UP-3), with and without the FK volatility gates, earn under
   the exits the app runs today (V5: R72 breakeven at +10% plus the Rs 500 step lock "L500"; Liquidity breakeven at +10% or
   +Rs 1,000 "LBE"), on the app's own engine, strikes, fills and walk?
2. How much of R196's 70-78% win rate comes from Boss's X1 exit rather than from the entries?

## Part 1: the app's engine, entries x exits (main)

Engine: R186's (R195's run): R51 clean stores to 13 Nov 2026 (`~/.cache/iraalgo/r186ext_nov`), real option minutes, the
app's 1-ITM strike, R17 fills (SLIP1; 2x cost = SLIP2: twice the bps and twice the half-spread ticks, charges unchanged),
dated Zerodha charges (BSE for SENSEX), 1 lot. Candidates and walk: R195's (`S6.units` + `R7.apply_rule`, then `S6.walk`):
Liquidity one position a book (every book is its own unit), R72 one open position a side, at most 2 fresh fills a side a
day per index. The stores start on 20 Nov 2024, so the first period starts there.

### Entry sets (a candidate dropped before the walk frees its place, as R195's `_filtered`)

| id | arm | rule |
|---|---|---|
| R72:APP | R72 | the app today: every R72 break, R151 picker (applied after the walk, as R195) |
| R72:PR19 | R72 | Ex-BN + opposing wick < 0.35 + break strength >= 0.50 + straddle_vs_0920 > 0 (R196 B2x's filter set) + picker |
| R72:PR19FK | R72 | PR19 + FK directional semi-vol / ATM IV >= 0.70 (R196 F1's set) + picker |
| R72:PR19_NP | R72 | PR19 without the picker (closest to B2x) |
| R72:PR19FK_NP | R72 | PR19FK without the picker (closest to F1) |
| LIQ:APP | Liquidity | the app today: every book, no PR 19 gate |
| LIQ:UP3 | Liquidity | Ex-BN + wick < 0.35 + straddle_vs_0920 > 0 (R196 A's gates) |
| LIQ:FK | Liquidity | UP3 + FK Parkinson RV / ATM IV >= 0.60 (R196 FK's gate) |

Gate values come from R196's own functions and data, computed at each R186 candidate (und, day, entry row er, side), with
the signal row t = er - 1: `r196rules.straddle_vs_0920` on R196's straddle grids; R72's FK = `r196rules.semi_vol_pct` on
the lake's index 1-minute closes (`r196study.index_minutes`) over `r196rules.fk_ratio` with R196's R72 IV grid; Liquidity's
FK = `liq196data.parkinson_rv_pct` on R29's index table (`r29data.load_index`) over `liq196data.fk_ratio` with R196's
Liquidity IV grid. Unknown fails (as PR 19). The wick and break strength are R195's (`r195rules`, R195's bars), as R195
filtered. UP-3's HTF-first tie-break and R196's one-position / Rs 56k account do not exist in the app's per-book walk and
are not applied (the question is what the app would earn). These are computed in a separate process (R29's `engine.py`
shares a module name with R51's).

### Exit sets (all with the arm's own square-off: R72 15:15, Liquidity 15:10, 15:05 on expiry days)

| id | rule |
|---|---|
| APP | V5 as R195 priced it: the arm's own exits (R72: -15% stop, ladder + L25, 30 min; Liquidity: -15% stop, 20-minute +5% time stop, index stop / next level / failed break) + breakeven at +10% (option high) + L500 (R72) / LBE (Liquidity) |
| X1 | Boss's X1 (R29): -30% stop on the real fill; once a minute close is +Rs 1,000 a lot over the real fill, stop = best close - Rs 500 a lot (only up, from the next minute); 60-minute time stop sold at the next minute's open; none of the arm's own exits |
| X4 | R29's X4: -40% stop, 30-minute time stop (next open) |
| HYB | the app's exits with its step lock (L500 / LBE) replaced by X1's trail: own stop, own exits and breakeven at +10% kept |
| X1BE | X1 plus the app's breakeven at +10% (R196 WR6's idea, on the app's high-based breakeven) |

APP is priced by my own copy of R186's simulator (extended with X1's close trail, a next-open time stop and a stop on the
real fill); with those off it must equal R186's `r186engine.price` trade for trade (checked on every candidate in the run).

## Part 2: the other way (R196's entries under each exit, on the app's engine where possible)

R196's trade lists (R72 B2x and F1; Liquidity A = UP-3 and FK; R29 engine, ATM, X1) are taken as fixed entries (und, day,
entry minute, side, R196's ATM strike) from 20 Nov 2024 (where the R186 stores exist) and priced on R186's engine under X1,
X4, APP, HYB and X1BE. No re-walk: under another exit a trade's hold changes and R196's one-position / multi-slot walk would
take other trades; this is stated with every number. Liquidity's own exits (APP / HYB) need its index levels: taken from the
R186 candidate with the same (index, day, entry row, side, book); a trade with no such candidate gets no index exits
(counted). R72's entries have no index exits. R196's own X1 nets (R29) on the same trades are reported beside them (parity
of the two engines).

## Periods (reported separately)

| part | dates |
|---|---|
| P1 | 20 Nov 2024 (Part 1 / 2 on R186: the stores' first day) - 31 Dec 2025 (PR 19's design ran from 1 Jul 2024) |
| P2 | 1 Jan - 31 Oct 2026 (PR 19's "holdout", in its sample) |
| P3 | 1 - 13 Nov 2026 (after PR 19's window; 9 sessions) |
| all | 20 Nov 2024 - 13 Nov 2026 |

## Reported per cell and period

Trades, win rate (net > 0), net at 1x and 2x cost, profit factor (gross wins / gross losses), max drawdown of the daily
equity, worst month, worst day, day-level t (mean / standard error of daily totals) at 1x and at 2x, exit-reason mix (all).
One-sided p of the day-t at 1x on all; Benjamini-Hochberg across every cell of Parts 1 and 2 (60), descriptive only.

## Attribution (fixed now)

For each arm, with E_app / E_fk the app's entries and PR19FK (R72) / FK (Liquidity), and exits APP / X1, per period:
exit effect = mean of [win(E, X1) - win(E, APP)] over E in {E_app, E_fk}; entry effect = mean of [win(E_fk, X) -
win(E_app, X)] over X in {APP, X1} (a two-factor Shapley split; the same for net). **"X1 drives the win rate"** if the exit
effect on win rate is larger than the entry effect in P1 and in P2, for both arms; "the entries drive it" if the reverse
holds in both; otherwise "mixed".

## Which exit to put in shadow (fixed now)

Among X1, X4, HYB and X1BE, an exit is **eligible** only if, on the app's entries (R72:APP and LIQ:APP) AND on the FK
entries (R72:PR19FK, LIQ:FK), its net at 2x cost beats APP's in P1 and in P2 (8 comparisons), and its max drawdown is at most
1.25 x APP's in each of those (arm, entries, period). Among the eligible, the recommendation is the one with the highest
total 2x net over P1 + P2 on the app's entries; none eligible: keep APP (no shadow proposed). Whatever is recommended can
only go into the app in shadow (logged only, switch off by default), per CLAUDE.md; P1 / P2 are in PR 19's sample and
were read many times by earlier studies, so no gate is passed here.

## Honesty caveats

- PR 19's filters and the FK gates were chosen on Jul 2024 - Oct 2026; only 1 - 13 Nov 2026 is after it.
- X1 and X4 were chosen on R29's data; the app's V5 exits were tested (R186) on Oct 2025 - Oct 2026.
- Every number is 1 lot. Nothing in the app changes.

## Amendment A (29 Nov 2026, after the candidate list and the gate coverage counts; BEFORE any trade, P&L or win rate)

Building the gates showed that the app's Liquidity candidates on R186's engine cover only its own books (BANKNIFTY 15 / 5,
FINNIFTY 30 / 5, MIDCPNIFTY 15 / 5; `LiquidityRules.BOOKS` on main), while PR 19's UP-3 runs the Ex-BN books FIN30, FIN5,
MID15, MID5, NIFTY15, NIFTY5, SENSEX15 and SENSEX5. To price what the app would run with PR 19, the NIFTY and SENSEX 15 / 5
books are added on R186's engine with the app's rules unchanged (R101's `liq_units` recipe: `fam_liq.signals(und, tf, room
1.0)`, its forced index-exit row, one position a book, no expiry-day entry), index stops as PR 19's `indexStopPointsEx`:
NIFTY 15, SENSEX 50 points. Entry sets for Liquidity become:

| id | rule |
|---|---|
| LIQ:APP | the app today: its six books, no PR 19 gate (unchanged) |
| LIQ:EXBN8 | the app's rule on PR 19's eight Ex-BN books, no gate (separates the book change from the gates; added) |
| LIQ:UP3 | the eight Ex-BN books + wick < 0.35 + straddle_vs_0920 > 0 |
| LIQ:FK | UP3 + FK Parkinson / ATM IV >= 0.60 |

The attribution and the shadow rule keep LIQ:APP and LIQ:FK as written. Cells: 9 entry sets x 5 exits = 45 in Part 1 plus
20 in Part 2 (65 in the BH pass). Nothing else changes.
