# R197 (fk_liq) pre-registration: re-testing two Gemini suites (FK robustness; Liquidity full book audit)

Written 29 Nov 2026, BEFORE any R197 number was computed. What was already known when this was written: R196's results
(`research/hunt/r196_pr19_reproduce/*/results/summary.md`: Liq FK, R72 F1 / F1s and the combine's 113 trades, 78.8%,
+Rs 65,230 on Jan - Oct 2026) and Gemini's claims as relayed by the coordinator (below). No grid, walk-forward, book or
ablation number had been seen. Research only: nothing in `android/**` changes. Owner: Boss (they/them).

**Signal source: the index.** Every entry, both FK ratios and every ablation filter are read from the index's own 1 / 5 /
15 / 30-minute candles; ATM IV, the ATM straddle and ATM OI are option-chain context around that index signal (allowed).
Only options are bought (ATM CE on an up break, ATM PE on a down break). No rule reads an option's own price chart.

**Engine (unchanged, imported from R196 / R29):** R29's simulator, fills (`Fills("liq")`: 5 bps + 1/2/4-tick half-spread
by 5-minute volume; stops 10 bps and 2x ticks) and charges (`Costs("app")`, BSE for SENSEX); 1 lot at the lot in force;
X1 exit (-30% resting stop; lock once a minute close is >= +Rs 1,000 open profit for the lot: stop = best close - Rs 500
/ qty, only rises; 60 min; square-off 15:20, 15:05 on expiry days). 2x cost = R29's `spread_mult` 2 on the same entries.
Data: `~/.cache/iraalgo/r186ext_nov/lake_joined` (Jul 2024 - 13 Nov 2026), R196's tables in `~/.cache/iraalgo/r196`.
R197's own tables go to `~/.cache/iraalgo/r197` (never git).

**Statistics (all suites):** trades, win rate (net > 0), net Rs at 1x and 2x, profit factor (gross wins / gross losses),
max drawdown of the day-by-day equity, worst month, day-t = mean / standard error of the daily totals on days with a
trade. A sample size goes with every number.

---------------------------------------------------------------------------------------------------------------------------

## Suite 4: FK robustness

### Claim being checked (Gemini, Jan - Oct 2026, "Zero-ML PR 19 + FK", both arms)

167 trades, 76.0% wins, +Rs 72,790, PF 1.80, max DD -Rs 12,789, day-t +2.86; 2x cost +Rs 70,670. Implicit claim: the FK
gates (Liquidity Parkinson-30 RV / ATM IV >= 0.60; R72 directional semi-vol-30 / ATM IV >= 0.70) are robust, not tuned.

### The two arms (R196's definitions, imported)

- **R72 arm** = R196 `F1`'s pool: Ex-BN R72 breadth breaks (4 of 5 indices) with straddle_vs_0920 > 0, breakStrength >=
  0.50, opposing wick < 0.35, then the FK gate; ATM, X1.
- **Liq arm** = R196 `A` (UP-3: Ex-BN books FIN30 MID15 NIFTY15 SENSEX15 + the four 5m books, room, no expiry day, wick <
  0.35, straddle_vs_0920 > 0, HTF-first) then the FK gate; ATM, X1, Rs 56k check.
- **FK ratios with window w (minutes)**: Liq = Parkinson RV over the last w valid 1-minute index bars up to the signal
  minute t (R196 `parkinson_rv_pct`); R72 = directional semi-vol of the last w 1-minute log returns up to t (R196
  `semi_vol_pct`); both divided by max(1, ATM IV %) at t. The minimum bars is ceil(w / 2) (R196's 15 for w = 30). Unknown
  fails.

### Systems (how the two arms make one record)

- **P1 (primary) = R196's combine**: each arm independently, one trade a day per arm (its first taken trade), entries <=
  13:30 (R72: the arm's multi-slot list; Liq: its one-position walk; with one trade a day both reduce to the first
  candidate of the day that fills and passes the arm's cost rule). The arms may overlap. No tie-breaker is needed.
- **P2 (secondary) = one shared account, one position**: both arms' candidates in time order; a candidate is taken only
  when no trade is open (its entry minute after the open trade's exit minute); R72 keeps its cost cap Rs 56,000 and 3
  entries per index a day, same-bar R72 breaks by breakStrength; Liq keeps its Rs 56k check and HTF-first order. No day
  cap. **Tie-breakers when both arms have a candidate on the same entry minute** (the grid): `liq` (Liq first), `r72`
  (R72 first), `fk` (the higher ratio / own threshold first; equal -> Liq).

### Grid (in sample, Jul 2024 - Oct 2026 and each period; descriptive)

Windows w in {20, 30, 45, 60}; thresholds 0.40, 0.45, ..., 1.00 (13) per arm: 52 configs per arm, each arm reported alone
(P1 reading: first trade a day <= 13:30). The combined grid reports P1 for the 4 x 4 window pairs at each arm's fixed
threshold and the 13 x 13 threshold pairs at w = 30, plus the three tie-breakers in P2 at the fixed 0.60 / 0.70 / 30.

### Anchored walk-forward (the honest test)

OOS quarters (6): Q1 Apr - Jun 2025, Q2 Jul - Sep 2025, Q3 Oct - Dec 2025, Q4 Jan - Mar 2026, Q5 Apr - Jun 2026, Q6 Jul -
Oct 2026 (four months: October is folded into Q6 so the walk ends on 31 Oct 2026). Training for each = 1 Jul 2024 to the
day before the quarter starts (anchored, growing). A 7th step trained to 31 Oct 2026 is applied to 1 - 13 Nov 2026
(reported separately, with the fixed config beside it).

Selection, on the training days only, per arm separately: among the 52 (window, threshold) configs with >= 30 training
trades, the highest **day-t** of the arm's own record under the system (P1: first trade a day <= 13:30; P2: the arm alone in
the one-position walk), 1x cost. Ties: the higher threshold, then the shorter window. No config with 30 trades: the
fixed one (0.60 / 30 Liq, 0.70 / 30 R72). P2 also picks its tie-breaker on the training days (highest combined day-t;
ties: `liq`, `r72`, `fk` in that order). The chosen config is applied, unchanged, to its quarter only. The quarters are
stitched; reported per quarter and in total at 1x and 2x: trades, win, net, PF, max DD, day-t.

**Comparison (fixed now):** the in-sample-fixed config (Liq 0.60 / 30, R72 0.70 / 30; chosen by PR 19 / Gemini with
2026 in view) run on the same six quarters, and the arms with no FK gate on the same quarters. **Overfit gap** = fixed
OOS-quarter net minus walk-forward net (and the same for win and day-t). Read: the walk-forward stitched record is the
honest number; a gap of more than half of the fixed net, or a walk-forward day-t below 2, means the 2026 claim leans on
the choice of threshold. No gate is passed or adopted here.

**Look-ahead guard:** the selection function sees only trades dated before the quarter (a pytest asserts the pick is
unchanged when every test-quarter trade is replaced with noise and that no training day reaches the quarter).

### Reproduction of Gemini's 167 (descriptive)

The combined Jan - Oct 2026 record at the fixed config is shown under: P1; P2 with each tie-breaker; P2 with one trade a
day in total; the arms' own records without day caps added together. "Reproduces" = N within +-15%, win within +-4
points, net within +-25% of Gemini's numbers; whichever reading is closest is named, none is chosen to match.

---------------------------------------------------------------------------------------------------------------------------

## Suite 3 extension: Liquidity full book audit

### Claims being checked (Gemini, 10 Liquidity charts)

Expanding straddle: PF 1.51, +Rs 1,20,550, DD Rs 19,179. Opposing wick: +Rs 1,02,650 vs +Rs 64,258 raw. Decaying
straddle: -Rs 37,606. Period not stated: read on Jul 2024 - Oct 2026 (PR 19's window) and shown on every period.

### Books

The 10 charts = 5 indices x (5m + one higher timeframe) = R196's `BOOKS`: FIN30, MID15, NIFTY15, SENSEX15, BN15, FIN5,
MID5, NIFTY5, SENSEX5, BN5. Extension (descriptive, labelled): FIN15, MID30, NIFTY30, SENSEX30, BN30, built with the same
R196 signal code (`liq196signals.book_signals` takes any book length; h4's `fold` is generic).

- **Raw** = LiquidityRules' own signal (pool taken on a swing zone, bar closes 09:20 - 14:00) with its own rules only:
  room (>= 1 index stop to the next level), no entry on the index's expiry day, sessions >= 300 minutes. No wick, no
  straddle. ATM, X1, Rs 56k check, one position.
- **Per book**: each of the 15 books alone, one position, raw and with UP-3's two gates (wick < 0.35, straddle > 0).
  Descriptive only.
- **Pooled raw (the ablation base)**: the 10 books in one account, one position, HTF-first (30 > 15 > 5, then the order
  above).

### Single-filter ablations (12, each applied alone to the pooled raw base; one-position walk re-run)

| id | keeps a signal when |
|---|---|
| wick | opposing wick of the signal bar < 0.35 (R196 `passes_wick`) |
| subhl | inside the signal bar's 1-minute index candles, the extreme against the trade came first: call, the minute of the bar's low is before the minute of its high; put, the high before the low (same minute or unknown: fails) |
| body | directional body (close - open for a call, open - close for a put) >= 0.50 of the bar's range |
| strad_exp | straddle_vs_0920 > 0 (R196) |
| strad_dec | straddle_vs_0920 < 0 |
| ema | NIFTY's last closed 5-minute bar (end <= the signal bar's end) closes above its EMA20 for a call, below for a put (EMA20 of NIFTY's continuous 5-minute closes, alpha 2/21, from 20 Jun 2024) |
| oi | 30-minute ATM OI unwinding: the OI of the bought option (the ATM strike at t, the trade's side) at minute t is below its OI at t - 30 (t < 30 or unknown: fails) |
| dte | calendar days from the signal day to the index's next detected expiry day (R29's) >= 3 (no later expiry known: fails) |
| morning | entry minute before 12:00 |
| afternoon | entry minute at or after 12:00 |
| ltf5 | 5-minute books only |
| htf | 15 / 30-minute books only |

**Test per filter (fixed now):** on Jul 2024 - Oct 2026, a paired day-level t-test of (filtered daily net - raw daily
net) over the days either system traded, one-sided for "the filter adds money" (p from Student t). Benjamini-Hochberg
across the 12 at q = 0.10. Also reported: the filtered system's own day-t, and both on design (Jul 2024 - Dec 2025),
Jan - Oct 2026 and 1 - 13 Nov 2026. A filter "helps" only if its BH q <= 0.10 on Jul 2024 - Oct 2026 AND its paired mean
is > 0 on both design and Jan - Oct 2026. Since Gemini picked these filters on this same window, even a pass is an
in-sample result, never a change to the app.

**Claims, verdict rule (fixed now):** a Gemini number "reproduces" when ours is within +-25% (net, DD) or +-0.15 (PF) on
the same reading; "partly" when the sign and ranking agree; "doesn't" otherwise. The gap's likely reasons are named.

Variants tried and counted: Suite 4 = 52 + 52 configs per arm (grid, descriptive) + 3 tie-breakers + the walk-forward (1
procedure, 2 systems); Suite 3 = 30 per-book runs (descriptive) + 12 ablations (tested, BH).
