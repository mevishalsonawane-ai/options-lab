# R197 scans: re-testing Gemini's suites 5, 6 and 7 (pre-registration)

Written 29 Nov 2026, before any number below was computed. Research only: nothing in the app changes. Gemini's scripts are
not in the repo, so every rule here is rebuilt from the plain description Boss was given. Where the description is
ambiguous, the reading chosen is written here first and not changed after seeing a result.

**Signal source (every rule unless said otherwise): the index's own 1-minute bars (or 5-minute bars built from them); the
ATM option of that index is bought at the next minute's open.** The one exception is suite 7's flow-only arm, whose signal
is read from the option chain's own OI and volume: it is NOT the default rule (CLAUDE.md), is labelled as such and is
reported separately.

## Shared machinery (reused, not rewritten)

- Data: the lake `~/.cache/iraalgo/r186ext_nov/lake_joined` (index 1-minute bars and rolling ATM +- 10 option minutes,
  Jul 2024 - 13 Nov 2026) through R29's cached tables in `~/.cache/iraalgo/r196/r29` (R196's build).
- Fills, exits and charges: R29's `sim.simulate` (Fills "liq": market +-5 bps, stop sells -10 bps, half-spread 1 / 2 / 4
  ticks by the 5-minute traded volume, stops 2x) and `Costs("app")`, 1 lot at the dated lot size. Exits as R196 /
  r196cfg.py: **X1** (Boss's lock) = -30% option stop, once +Rs 1,000 a lot the stop trails at best close - Rs 500 a lot,
  60-minute time stop; **X4** = -40% stop, 30-minute hold. Square-off at 15:20 (15:05 on the index's expiry day).
- Strike: ATM (offset 0) at the signal minute (R29 `strike_for`), unless a rule says otherwise.
- 5-minute bars: R196 `bars5` (bar b = rows 5b..5b+4); a bar's signal is known at its close, so the entry is the open of
  row 5(b+1). Entries only for fill rows 5..355 (09:20 - 15:10).
- Slot model (unless a rule says otherwise): R196 "MS": one open trade per index, at most 3 entries per index a day.
- Stats: R196 `stats` (net, win, PF, max drawdown on the daily equity, worst day / month, day-level t). One-sided p from
  the day-t; Benjamini-Hochberg across every variant of every suite here (one family, all counted).
- Look-ahead guard: a pytest test per signal function proves a value at bar / minute i never changes when later data is
  changed. The trade simulator only reads the held option's path from the fill minute on.

## Periods

- Suites 5 and 6: design 1 Jul 2024 - 31 Dec 2025; holdout 1 Jan - 31 Oct 2026; full window Jul 2024 - Oct 2026.
- Suite 7: Nov 2024 - Oct 2026; its design part Nov 2024 - Dec 2025 (thresholds fixed there), its holdout Jan - Oct 2026.
- **1 - 13 Nov 2026 (9 sessions) is reported separately as the only out-of-sample days** (after every earlier study and
  after Gemini). Caveat written now: Jan - Oct 2026 has been read by many earlier studies (R196 and before), so it is a weak
  holdout; it is read once by `scanstudy.py all` (a flag file counts the reads and the count is printed in the results).

## Suite 5: Sentinel 6-kill test on a Bollinger Band breakout

Rule (base cell): Bollinger Band of length 25, 2.25 standard deviations (population SD, as TradingView), on the index's
**5-minute** closes, carried across sessions (the bands use earlier sessions' bars). A break = a bar whose close is
above the upper band while the previous bar's close was at or below its own upper band (buy the ATM CE), or the mirror
below the lower band (buy the ATM PE). 5 indices (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX), each trading its own
option, MS slots, exit X1 (Boss's lock) as the arm's exit. Reading chosen: Gemini said "1-minute data"; the bars are built
from 1-minute data, and the same rule on raw 1-minute bars is reported as a secondary line (base cell, X1, no kill
tests on it).

Kill tests (each pass / fail on the full window Jul 2024 - Oct 2026 unless said):

1. **Cost stress**: k = 1, 2, 3: the half-spread ticks x k (R29's spread_mult) and the statutory charges x k. Pass: net > 0
   at k = 2 and at k = 3.
2. **X1 vs X4**: the same breaks with X4. Pass: net > 0 under both exits (the edge is not one exit's artefact).
3. **49-cell surface**: lengths {10, 15, 20, 25, 30, 35, 40} x multipliers {1.50, 1.75, 2.00, 2.25, 2.50, 2.75, 3.00}, X1,
   1x. Pass: at least 60% of the 49 cells have net > 0 AND the median net of the base cell's 8 neighbours is > 0.
4. **Design vs holdout sign**: base cell, X1. Pass: net > 0 in design and in the holdout.
5. **100 random twins**: each twin keeps every real trade's index and day, draws a random 5-minute bar in the entry window
   and a random CE / PE side (seed 197), the same slot model is NOT re-applied (each twin has exactly N trades), X1, 1x.
   Pass: the real net is above at least 95 of the 100 twins (percentile >= 95).
6. **Verdict**: the breakout survives only if tests 1-5 all pass.

## Suite 6: alternative strategy scans

Screen (each variant, full window Jul 2024 - Oct 2026, 1 lot, 1x): PF > 1.30 AND day-t >= 2.0 AND max drawdown <= Rs 40,000.
A variant "passes as a standalone arm" only if it also has net > 0 in both design and holdout and BH q <= 0.10.
Gemini's claim (all rejected as standalone arms) is confirmed if no variant passes.

**ORB family** (start: the app's ORB, `android/engine/.../orb/OrbRules.kt`):
- `ORB_APP`: BANKNIFTY only; range = high / low of the 5-minute bars 09:15 .. 10:00; a completed 5-minute bar labelled
  10:05 .. 13:55 that closes above the range buys the CE, below buys the PE; strike = ATM at 09:20 rounded to 100, held all
  day; exits -40 / +40 premium points, 15:10 square-off; a new entry only on a bar starting after the last exit's bar (the
  app's cool-down); at most 3 a day (research cap; the app has no side cap by default).
- `ORB_APP5`: the same rule on all 5 indices, points scaled by strike step (40 x step / 100: NIFTY 20, FINNIFTY 20,
  MIDCPNIFTY 10, BANKNIFTY / SENSEX 40), strike held from 09:20.
- Structural grid on all 5 indices (strike ATM at the signal; MS slots): opening range {15, 30, 50 minutes} x exit {PTS
  (the scaled points above), X1, X4} x entry mode {F: the first break of the day only; R: re-entries, cap 3}. 18 variants.

**Dual Thrust** (5 indices, 1-minute index closes): range = max(HH - LC, HC - LL) over the previous N sessions' daily
high / low / close; upper = today's 09:15 open + k x range, lower = open - k x range. The first 1-minute close above upper
buys the CE, the first below lower buys the PE (at most one entry per side a day), signal minutes 09:20 - 14:30, MS
slots. N {2, 4} x k {0.3, 0.5, 0.7} x exit {X1, X4}: 12 variants.

**S10**: searched research/ and TODO.md (29 Nov). "S10" is used for R65's step trail, h40's rollover signal, R131's OTE,
R139's break of structure and TODO's "learning from manual trades"; none is "own-expiry DTE = 0 vs non-expiry DTE >= 1".
Nothing defines it, so it is skipped (not rebuilt from a guess).

## Suite 7: regime and order-flow audit (Nov 2024 - Oct 2026)

**Regime labels** per index-day, from the index's minutes:
- cash-day % = |close 15:29 - open 09:15| / open x 100; range % = (high - low) / open x 100; efficiency ratio ER =
  |last close - first open| / sum of |5-minute close changes| (5-minute bars of the day).
- Thresholds fixed on Nov 2024 - Dec 2025 (all 5 indices pooled): **trending** = ER >= its 67th percentile AND cash-day %
  >= its median; **sideways** = ER <= its 33rd percentile AND range % <= its median; else **mixed**.
- Two versions: the end-of-day label (descriptive only: it uses the whole day, so it is look-ahead and can never be
  traded) and the label "so far" at the trade's signal minute (the same three measures from 09:15 to the signal minute;
  the same thresholds; tradable). The thresholds for "so far" are the design percentiles of the so-far measures at
  11:00 (row 105), fixed once.

**Arms**: R196's trade lists in `~/.cache/iraalgo/r196/`: R72 variants A0 (read as "A"; the file named A does not
exist: A0 is R196's plain R72), D, B2x, F1, F1s, FD and Liquidity A, FK. "PR 19 + FK" = R72 F1 + Liquidity FK (R196's
combine). Per regime: trades, win, net, PF, net per trade.

**Order flow from the option minutes** (ATM +- 2 strikes, CE and PE, the lake's OI and volume):
- per strike-minute: dP = close change, dOI = OI change (same strike, consecutive minutes); buyer volume = volume when dP
  > 0, seller volume when dP < 0 (tick rule). Bullish flow = CE buyer - CE seller volume - (PE buyer - PE seller); OI flow
  = sum over CE of dOI x sign(dP) - the same over PE (long build-up on calls / short build-up on puts are bullish).
- Score at minute t = the 15-minute sums (t-14 .. t) of volume flow divided by total volume (in [-2, 2]); OI flow
  agreeing in sign is required.
- **Flow-only arm** (option-chain signal, not the default): score >= theta buys the ATM CE, <= -theta the PE, signal
  minutes 09:30 - 14:30, MS slots, X1. theta {0.10, 0.20, 0.30} (3 variants). "Stands in" for R72 / Liquidity only if it
  passes suite 6's screen on Nov 2024 - Oct 2026 AND net > 0 in both of its halves.
- **Flow as a filter** (allowed: chain data as context around an index signal): each R72 / Liquidity trade kept only when
  the score at its signal minute agrees with its side (> 0 for CE, < 0 for PE). Reported against the unfiltered list.

## What is fixed now and not changed later

Every rule, grid, exit, threshold, period, pass mark and the BH family above. Any later change is written below as a
dated amendment, marked post hoc, and counted in BH.

## Amendments

(none at writing)

### Amendment 1 (29 Nov 2026, post hoc, after the first run; a diagnostic, no new P&L test)

The first run's flow-filter table counted "no flow data" over every trade from Jul 2024, before the flow grids start (Oct
2024). `scanstudy.py agree` recounts it over Nov 2024 - 13 Nov 2026 and adds the share of trades whose flow score agrees
with their side (labels only: no P&L is read, the holdout read count is unchanged). The report also shows the filter's lift
(kept net - unfiltered net). Nothing else changed.
