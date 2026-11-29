# R197 (expiry + NN part) pre-registration: re-test two suites Gemini reported to Boss

Written 29 Nov 2026, BEFORE any R197 number was computed. Read before writing: CLAUDE.md, R196's R72 PREREG / code / trade
lists' schema (not re-aggregated by DTE), R195's `r195d6.py` (D6 reading) and R29's `r29data.py` / `sim.py`. The Drive
files' list and date ranges were checked (NIFTY options and the other indices start 2 / 4 Aug 2021; MIDCPNIFTY's index starts
31 Jan 2022). Research only: nothing in `android/**` changes. Owner: Boss (they/them).

**Signal source: the index** in every rule here (R72: the five indices' 5-minute Donchian-20 breadth break; D6: the NIFTY
5-minute close crossing a round 100 with chain filters; NN features: the traded index's own minutes and India VIX). Only
options are bought. Option-chain data enters only as filters (D6's OI / volume / delta; R196's straddle / IV gates).

## The claims checked (Gemini, as relayed)

- A1. R72 on DTE = 0 of a monthly expiry: 25.0% wins, PF 0.25.
- A2. DTE >= 3 gave R72's best returns.
- A3. D6 ("DVOSR / D6 gamma squeeze") works as a selective 0DTE arm (PR 19 claimed 50 trades, 48% wins, +Rs 7,677; R195's
  reading gave 39 trades, 30.8%, +Rs 3,303 on Nov 2024 - Nov 2026).
- Descriptive (no number given): weekly vs monthly, high- vs low-IV, strike offset (ATM / 1-ITM / 1-OTM; "target delta").
- B1. A 3-seed NumPy ResMLP on raw R72 candidates lifts holdout P&L +Rs 12,708 -> +Rs 51,386, holdout AUC 0.571.
- B2. On already-filtered pools (PR 19, PR 19 + FK) its holdout AUC is 0.414 - 0.473 and it loses to the plain rules.

## Data

- Jul 2024 - 13 Nov 2026: R196's R72 trade lists (`~/.cache/iraalgo/r196/r72_trades_<V>.parquet`, R29 simulator, R29 fills,
  `Costs("app")`, 1 lot) and R196's R29 tables (`~/.cache/iraalgo/r196/r29`). Not re-simulated except the strike scan.
- 2021 - 2023: Drive `index_1m_<U>_<Y>` (five indices + INDIAVIX) and `opt_NIFTY_WEEK_<Y>` copied to
  `~/.cache/iraalgo/r197/lake`; R29 tables built from them with R29's own `r29data.build` into `~/.cache/iraalgo/r197/r29`.
- R72 cannot run before MIDCPNIFTY exists (its rule is 4 of FIVE indices), so the 2021 data (Aug - Dec) is used for D6 only.
  R72's extension runs on NIFTY signals 1 Mar 2022 - 29 Dec 2023 (one month of MIDCPNIFTY warm-up). Only NIFTY's options
  are in the copy, so only NIFTY is traded in the extension; per-index slot models (MS) make that list identical to the NIFTY
  part of an all-index run. Variants whose slot spans indices (D, FD) are not extended.

## Expiry calendar and DTE (fixed)

Expiry days per index = R29's rule (ATM time value at 15:15 < 0.6% of spot and the next session's > 2x it), from the
nearest-expiry option table. Trading DTE of day d = the number of sessions of that index from d to its next expiry day
(0 on the expiry day). Monthly = the last expiry day of its calendar month; a day's type is its next expiry's type. Days
with no known expiry after them (the last week of the data) are left out and counted. The calendar is public in advance, so
using it is not look-ahead. Buckets: DTE 0, 1, 2, 3, 4+; and DTE 0 monthly / DTE 0 weekly / DTE >= 3.

## Suite A tests (fixed)

- Primary list: R196 `B0` (raw R72 breaks, X1 exit, multi-slot), NIFTY only, because Gemini's audit was NIFTY's. Shown also:
  `A0` (raw, X4), `B2x` (PR 19 filters, X1), `F1` (+FK), and the same lists on all four traded indices.
- A1 is reproduced if NIFTY DTE-0-monthly B0 has win <= 35% and PF <= 0.5 in at least one of the periods with N >= 8, in the
  same direction in the other period; "partly" if only the sign (PF < 1) agrees.
- A2 is reproduced if the DTE >= 3 bucket has the highest net per trade of the buckets 0, 1, 2, 3+ in BOTH 2022-23 and
  Jul 2024 - Oct 2026 for B0 NIFTY, and its day-t is > 0 in both. Each bucket's one-sided day-t p (mean > 0) goes into one BH
  family with every other Suite A cell (buckets x periods x lists), descriptive.
- IV regime: India VIX at the signal minute vs the median of its daily closes over the previous 250 sessions (prior days
  only); high = above. Reported by bucket, no claim to test.
- Strike scan: B0's NIFTY signals re-priced on R29's simulator with the strike `itm` = +2, +1, 0, -1, -2 (ITM positive;
  R29 `strike_for`), the same exit and slot; reported overall and on DTE 0. Delta is not in R29's tables, so the "target
  delta" scan is approximated by these offsets (said in the summary).
- D6: R195's reading unchanged (rule, chain inputs, fills x1.0005 / x0.9995, 15:05 exit, and D6S with the -15% stop;
  dated Zerodha charges `hunt/r51/engine.charges`), on every NIFTY expiry day by R29's rule. First on 21 Nov 2024 -
  13 Nov 2026 to check it gives R195's 39 trades (the expiry calendar differs from R195's r51data list; any gap is shown);
  then ONCE on Aug 2021 - Dec 2023, which is outside PR 19's sample. A3 holds if D6 there has net > 0 and win >= 45% with
  N >= 20; "partly" if net > 0 only. Split by weekly / monthly expiry and by entry strike offset (ATM / 1-ITM / 1-OTM for D6's
  signals, same exit).

## Suite B (fixed)

- Pools (R196 trade lists, 1 lot, `net` at 1x): `A0` (raw R72, X4, multi-slot; Gemini's "raw R72"), `B2x` (PR 19 filters, X1,
  multi-slot), `D` (PR 19 B2 slot), `F1` (PR 19 + FK, multi-slot), `FD` (PR 19 + FK, B2). `B0` (raw, X1) as a sensitivity.
- Label: net > 0. Features (causal; computed from the traded index's minutes up to the signal bar's last minute t = entry
  row - 1, earlier sessions, and India VIX up to t): returns over the last 1 / 3 / 6 / 12 five-minute bars (in the trade's
  direction), the day's move open -> t and gap vs the previous close (signed by side), signal bar range / ATR14, body / range,
  opposing wick, break strength (the list's `brk`), ATR14 / close, realised vol of the last 30 minutes, distance from the
  day's high / low so far over ATR, previous day's range / close, minutes since 09:15, side, DTE (and 0DTE flag), VIX at t and
  its change from the day's first minute, one-hot index. A pytest guard proves that changing every minute after t (and every
  later day) changes no feature.
- Splits: train 1 Jul 2024 - 30 Jun 2025, validation 1 Jul - 31 Dec 2025, holdout 1 Jan - 31 Oct 2026 (read once, guarded by a
  flag file), 1 - 13 Nov 2026 reported separately.
- Models: ResMLP d -> 48 -> 48 (+ skip from the first hidden layer) -> 1, ReLU, sigmoid, BCE + L2 1e-3, Adam lr 1e-3, batch
  64, up to 300 epochs, early stop on validation AUC (patience 30), 3 seeds (0, 1, 2) averaged; standardised with train
  statistics. Baseline: L2 logistic regression (C = 1, NumPy, same features).
- Keep rule chosen on validation only: keep the trades whose score is >= the validation quantile q, q in {0, 0.2, 0.4, 0.5,
  0.6, 0.8} picked by the highest validation net (q = 0 keeps all). The cut-off value is frozen, then applied to the holdout.
- Reported per pool and model: AUC with a 2,000-draw day-cluster bootstrap 95% CI (train, validation, holdout, Nov), net
  kept vs dropped, trades kept, win rate kept. One-sided bootstrap p of holdout AUC <= 0.5 goes into a BH family of the
  12 pool x model cells (6 pools x 2 models).
- B1 reproduced if the raw pool's ResMLP holdout AUC CI excludes 0.5 and kept net > all net; "partly" if one holds. B2 reproduced
  if every filtered pool's ResMLP holdout AUC < 0.5 and kept net < all net.

## Honesty caveats (fixed)

R72's 2024-26 lists are the same data PR 19 chose its filters on and Gemini audited, so their DTE splits are descriptive. Only
the 2022-23 R72 extension and the 2021-23 D6 run are outside PR 19's sample (not outside Gemini's 2021-2026 audit). The NN
holdout (Jan - Oct 2026) was not used to choose any model setting here, but R196 and PR 19 have already looked at it. No gate
is passed by anything here; nothing in the app changes.
