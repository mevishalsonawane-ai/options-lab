# R196 (Liquidity) pre-registration: rebuilding PR 19's "UP-3" Liquidity 15+5 claim

Written 29 Nov 2026, BEFORE any R196 number was computed (no signal count, no trade, no P&L). Only the code of PR 19
(commit d360fc15, `LiquidityRules.kt` section "Verified UP-3 Options-Buying Upgrades"), R29 / R30 / R195 / h4 code and
the lake's file list and schemas had been read. Research only: nothing in `android/**` changes. Owner: Boss (they/them).

**Signal source: the index.** Every entry and the gates are read from the index's own 5 / 15 / 30-minute candles (the
straddle gate is option-chain context around that index signal, allowed by the rules). Only options are bought.

## The claim being checked (PR 19, d360fc15)

- UP-3 (Ex-BN + straddle_vs_0920 > 0 + oppWick < 0.35 + HTF-first tie-break, 1-pos Rs 56k): N=292, 68.8% win,
  +Rs 1,20,233 (2x slippage +Rs 1,18,802), PF 1.90 / 1.88, max DD -Rs 9,499, worst month -Rs 2,689, day-t +3.92.
- HTF-only fallback (books FIN30, MID15, NIFTY15, SENSEX15): N=309, 64.1% win, +Rs 77,699 (2x +Rs 72,816), PF 1.48 / 1.44,
  max DD -Rs 12,205, day-t +2.54.
- "Real 1m option prices, Jul 2024 - Oct 2026 (design Jul 2024 - Dec 2025, holdout Jan - Oct 2026)". The PR's research
  code is not in the repo, so its exact recipe is read from the code and the coordinator's notes (below). Where the PR is
  silent, the choice is written here before running and tested both ways where it could matter (variants).

## Data

`~/.cache/iraalgo/r186ext_nov/lake_joined` (Drive lake copied 29 Nov 2026, 2026 files joined to the 20 Oct - 13 Nov fill
parts, R195's `r195data.py`): `index_1m_<IDX>_<YEAR>` and `opt_<IDX>_WEEK_<YEAR>` (the nearest expiry, ATM-10..+10; for
BANKNIFTY / FINNIFTY / MIDCPNIFTY after Nov 2024 the nearest monthly), 2024-2026. Trades from **1 Jul 2024 to 13 Nov
2026** (the last day in the lake); candles from 20 Jun 2024 feed the levels. Built tables go to `~/.cache/iraalgo/r196/`
(never git); trade lists to `~/.cache/iraalgo/r196/liq_trades_<variant>.parquet`.

## Periods (all reported separately; none is fitted on here)

| part | dates | status |
|---|---|---|
| design | 1 Jul 2024 - 31 Dec 2025 | PR 19's design period |
| holdout | 1 Jan - 31 Oct 2026 | PR 19's "holdout" (it chose UP-3 after seeing it: in its sample) |
| post | 1 - 13 Nov 2026 | after PR 19's window: the only out-of-sample days (9 sessions) |

## The base recipe (variant A = PR 19's UP-3 as read)

- **Levels and signal:** LiquidityRules.kt (`swingZones` 20, `poolZones` 2 contacts / 5 bars / 10 confirm / age 300,
  `signal()` = a pool taken on the bar's close that overlaps a still-active swing zone of its side), the h4 port
  (`research/hunt/h4/comps.py`, reused): candles folded from 09:15 each day over the session and the 10 calendar days
  before it (h4's history), bar closes 09:20 - 14:00, **room** filter (`hasRoom`, >= 1 index stop to the next level),
  **no entry on the index's own expiry day** (the app's rule; expiry days from R29's detection on the nearest-expiry
  series). A session with fewer than 300 index minutes is not traded (counted). Index stops (`indexStopPointsEx`):
  NIFTY 15, FINNIFTY 15, MIDCPNIFTY 8, SENSEX 50, BANKNIFTY 30.
- **Books (Ex-BN):** FIN30, MID15, NIFTY15, SENSEX15, FIN5, MID5, NIFTY5, SENSEX5 (`EX_BN_BOOKS`, that order).
- **Gates:** opposing wick of the signal candle (call: upper wick / range; put: lower wick / range; flat bar 0) < 0.35;
  `straddle_vs_0920 > 0` at the signal bar's last minute t, R30's definition (`r30data.chain_features`):
  straddle = (ATM CE close + ATM PE close) / spot x 100 at minute row t (ATM = offset 0 of the rolling series), divided
  by the same at row 5 (the 09:20 minute), minus 1. Unknown (no ATM pair or spot at t or at row 5) fails; **t < 5 fails**
  (the 09:20 value is not known yet: R30 never needed it, its first row was 14).
- **Trade:** ATM option (offset-0 strike at t, R29 `strike_for`, itm 0), CE for a call break, PE for a put, **1 lot** (lot
  in force that day, `obuy/config.py LOT_SCHEDULE`), bought at the open of minute t + 1. **X1** exit as R29 `sim.py`
  (stop -30% resting; lock once a minute close is >= +Rs 1,000 open profit for the lot: stop = best close - Rs 500 / qty,
  only rises; time stop 60 min; square-off at the open of 15:20, 15:05 on expiry days). R29's fills (`Fills("liq")`:
  5 bps + 1/2/4-tick half-spread by 5-minute volume, stops 10 bps and 2x ticks) and charges (`Costs("app")`, BSE rates
  for SENSEX). 2x slippage = R29's `spread_mult` 2.
- **One account, one position (Rs 56k):** across all books in the variant, signals in time order; signals on the same
  bar close ranked HTF-first (30 > 15 > 5 minutes, then book order); a signal is taken only when no position is open
  (its entry minute must come after the previous trade's exit minute) and the buy (price x qty + buy charges) is
  <= Rs 56,000. No daily cap. A signal with no option print at its entry minute is lost and leaves the book flat.

## Variants (all run, all reported; 20 in total)

| id | change from A |
|---|---|
| A | PR 19's UP-3 as read above |
| B | HTF-only fallback: books FIN30, MID15, NIFTY15, SENSEX15; wick on; no straddle gate ("zero extra feed") |
| B0 | B without the wick filter |
| C | A without the straddle gate |
| D | A with the app's current exits instead of X1, ATM (below) |
| D2 | D with the app's 1-ITM strike (the app as it trades) |
| E | A, expiry days traded |
| F | A, 1-ITM strike |
| G | A without the wick filter |
| H | A plus the BANKNIFTY books (BN15, BN5): the Ex-BN effect |
| I | A, lower timeframe first (5 > 15 > 30) |
| J | A without the Rs 56k check |
| WR1 | A, X1's lock earlier: arm at +Rs 500, gap Rs 250 |
| WR2 | A, X1 time stop 30 min |
| WR3 | A, straddle_vs_0920 > +0.05 |
| WR4 | A, wick < 0.20 |
| WR5 | A, higher-timeframe books only (B's books) with both gates |
| WR6 | A, plus breakeven once the option's close is +10% over the fill |
| WR7 | A, plus a resting target sell at the premium that nets +Rs 1,000 for the lot |
| WR8 | A, stop -20% |

**App's current exits (D, D2):** LiquidityRules `exitNow` + Boss's exit rule V5 for Liquidity: resting stop at the fill
x 0.85 (tick-floored); breakeven (the premium whose stop sale nets Rs 0 after the round trip's charges) once the option's
high is >= fill x 1.10 or the high's open P&L is >= +Rs 1,000 net for the lot, from the next minute; index stop (a minute
low below level - points for a call, high above level + points for a put: market sell at the next minute's open); time
stop decided once on the first minute close 20 minutes after the entry (out at the next open if < fill x 1.05); next
liquidity level touched by the index (next open); failed break and new liquidity at the chart bar's close (sell at the
open of the minute after it, h4's `exit_at`); square-off at 15:10. A resting stop is checked first in each minute.

## What is reported

For every variant and period and per index: trades, win rate (net > 0), net Rs at 1x and 2x slippage, profit factor
(gross wins / gross losses), max drawdown of the day-by-day equity, worst month, worst day, day-t (mean / standard error
of the daily totals on days with a trade), plus counts of signals, gate drops, busy drops, Rs 56k drops and no-fills.

**Reproduction verdict (fixed now):** the claim "reproduces" if A over Jul 2024 - Oct 2026 gives N within +-15% of 292,
win rate within +-4 points of 68.8% and net within +-25% of Rs 1,20,233; otherwise it does not, and the report names
the most likely reason (from the variants).

**The 70-75% question (fixed now):** among WR1-WR8, a variant is "selected" only if on the DESIGN period alone it has a
win rate >= 70% and a design net >= 75% of A's design net; the highest design net among those is the pick, and its
Jan - Oct 2026 and 1 - 13 Nov 2026 rows are then read as its check. All eight are shown on every period whatever the
pick, labelled as tried. No Benjamini-Hochberg pass is claimed: Jul 2024 - Oct 2026 is where PR 19 chose the idea (in
sample); only 1 - 13 Nov 2026 is after it, and 9 sessions cannot pass any gate. Any variant here is a candidate for a
proper forward test, never a change to the app by itself.

## Amendment A (29 Nov 2026, POST-HOC: after the 20 variants' results were read, before any number of this one)

The coordinator asked for PR 19's Feynman-Kac Parkinson gate (commit 2d597bf8) on top of UP-3, because a third-party report
Boss shared claims for it on Jan - Oct 2026 only: "Liq Zero-ML PR19 + FK Park >= 0.60 (No NN): 68 trades, 77.9% win,
+Rs 46,626 (2x +Rs 45,727), PF 2.69, max DD -Rs 9,204, day-t +2.64". It is a 21st variant, counted, and labelled post-hoc.

- **FK** = A plus `passesFeynmanKacParkinsonGate`: Parkinson RV % = sqrt(mean(ln(high / low)^2) / (4 ln 2)) x sqrt(252 x
  375) x 100 over the last 30 valid 1-minute index bars of today's session up to and including the signal bar's last minute
  t (at least 15, else unknown); ATM IV % = mean of the ATM (offset 0) CE / PE `iv` > 0 at minute t (the R72 agent's
  `iv_grid` rule, same lake); ratio = RV / max(1, IV); pass if >= 0.60. Unknown fails. X1, ATM, one position, Rs 56k.
- Reported for Jul 2024 - Dec 2025, Jan - Oct 2026 and 1 - 13 Nov 2026 like the others. "Matches the claim" is read
  descriptively (no tolerance was fixed for it before).
