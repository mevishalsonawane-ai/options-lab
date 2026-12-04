# R218: a strategy for a small account (pre-registration)

Written 4 Dec 2026, before any R218 number was computed. Research only: nothing in the app changes.

Boss, 4 Dec 2026: "Yes, start the search", for a strategy that suits a small account (about Rs 46,000 - 50,000 live, about
half of it lost). The four strategies Boss runs (R72 combo, R51 V3, Liquidity K75, R52 step lock) all failed the gates;
R51 and R72 lost in every unseen year 2021 - 24, Liquidity was about flat there, and R217 rejected a 3-minute loss exit.

## Signal source

The index. Every entry below is computed on the NIFTY or SENSEX index's own 1-minute (or 5-minute, built from the 1-minute)
bars, and then the option is bought by a strike rule (ATM or 1-ITM, read at the decision minute). Stops, targets and locks
are on the bought option's premium (CLAUDE.md allows this). No rule reads an option's own price to decide an entry.

## Data (found 4 Dec 2026; built once, outside git, `~/.cache/iraalgo/r218/`)

- R186's clean day stores (`~/.cache/iraalgo/r186ext_nov/cache/r51/clean_post`, the stores R202 - R217 priced on): index
  minutes 2 Sep 2024 - 13 Nov 2026, option minutes (nearest weekly series, O H L C V, strikes within 12 steps of spot) 21
  Nov 2024 - 13 Nov 2026, NIFTY and SENSEX, with the stores' expiry-day flags.
- R211 U's unseen day stores (`~/.cache/iraalgo/r211/U/cache_unseen/r51/clean_post`, built the same way): index minutes 2
  Aug 2021 - 19 Nov 2024; NIFTY options 2 Aug 2021 - 19 Nov 2024; SENSEX options only from 15 May 2023 (the weekly
  relaunch). SENSEX before 15 May 2023 cannot be priced: those days are NIFTY only. Stated now, not filled.
- 20 Nov 2024 is a market holiday, so the two stores join with no gap.
- Family 5's rows (the existing signals): R51 Donchian 20 = R209 G's R202 trades (main) and R210's walked unseen trades (all
  rows, no breadth filter, so both windows are the raw R51 break as the app walks it); R72 breadth Donchian = R211 C's base
  rows (main) and R211 U's unseen app trades. Only the NIFTY and SENSEX rows are kept. Liquidity 15+5 has NO NIFTY or
  SENSEX rows in any store (it runs on BANKNIFTY, FINNIFTY and MIDCPNIFTY), so it cannot be re-cut under this study's rules:
  reported as "not applicable", not priced.

## The split (locked now)

| span | dates | use |
|---|---|---|
| D (design) | 21 Nov 2024 - 30 Jun 2025 | the earliest priced months of the main window |
| W1 | 1 Jul - 30 Sep 2025 | walk-forward block |
| W2 | 1 Oct - 31 Dec 2025 | walk-forward block |
| W3 | 1 Jan - 15 May 2026 | walk-forward block |
| H (locked holdout) | 16 May - 13 Nov 2026 | the most recent ~6 months, read ONCE at the end |
| U (unseen years) | 2 Aug 2021 - 19 Nov 2024 | read ONCE at the end, with H |

- The search (`r218study.py search`) can only open days 21 Nov 2024 - 15 May 2026 (its loader refuses others; the unseen
  stores are not opened). `r218study.py final` writes `results/UNSEEN_READ` (UTC time) first, refuses to run if it exists,
  and prices H and U for the five finalists (one per family) and their parameter neighbours only.
- Honest caveat, stated now: H and U are locked for R218's rules, but they are not virgin data. Earlier studies read them
  for other rules (R186 - R217 on the main window; R198, R210, R211 U, R213 U on 2021 - 24; R29's X1 was mined on 2021 - 24;
  older ORB and previous-day-break hunts such as R89 / R92 looked at similar families). I have not seen any R218 rule's
  outcome on any span.

## Account rules (every variant; fixed, not tuned)

- 1 lot only, NIFTY and SENSEX index options only (SENSEX on BFO), dated lot sizes (r51cfg.LOTS: NIFTY 50 / 25 from 26 Apr
  2024 / 75 from 28 Nov 2024 / 65 from 31 Dec 2025; SENSEX 10 / 20 from 28 Nov 2024).
- One open position at a time across both indices. At most 2 trades a day. A daily loss cap of Rs 2,000: once the day's
  realised net (after charges, at the cost level of the walk) is -Rs 2,000 or worse, no new entry that day (an open trade
  is not cut by the cap; it exits by its own rules). The walk takes signals in time order (NIFTY before SENSEX in the same
  minute); a signal while a position is open, or after the cap or the 2 trades, is skipped. The walk is run on the 2x
  prices; 1x prices the same trades (the exit rows are equal at 1x and 2x: every level is on the raw fill or gross rupees).
- No entry on that index's own expiry day (the store's flag). Intraday MIS: square-off at the open of 15:15 (row 360);
  no entry decided after 14:30.

## Fills and costs (R29 / R206's engine)

- Decision at a minute's close; the fill is the first traded open in the next 3 minutes (no fill: no trade, no place).
- Raw fill E; real fill = E x FB + tk x the half-spread ticks (1 / 2 / 4 by the previous 5 minutes' volume in lots).
- Exits in each minute: the stop / lock on the LOW (a gap below sells at the open) x FST less 2 x tk x ticks; the target on
  the HIGH (filled at the target); the time stop at the close of the tmax-th minute x FS less tk x ticks; the square-off at
  15:15's open x FS less tk x ticks.
- 1x = SLIP1 (FB 1.0005, FS 0.9995, FST 0.999, tk 1); 2x (THE PRIMARY) = R186 SLIP2 (1.001 / 0.999 / 0.998, tk 2).
- Dated Zerodha charges (`obuy.costs.Costs("dated")`, BSE rates for SENSEX), brokerage once per order, whole lots.

## The exit grid (families 1 - 4; every trade has a premium stop and a time stop, plus a lock or a target)

- strike: ATM (the strike nearest the index close at the decision minute) or 1-ITM (one step in the money: call ATM - step,
  put ATM + step; NIFTY step 50, SENSEX 100). A strike not listed that day: no trade.
- premium stop: -20% or -30% of the raw fill.
- profit: "lock" = R207's rupee step lock (once the best gross open profit reaches Rs 1,000 on the lot, the stop rises to
  lock Rs 500; then Rs 500 under each further Rs 500 step), no target; or "target" = sell at +40% of the raw fill, no lock.
- time stop: 60 or 120 minutes.
16 exits.

## The families (signal on the index; each its own 4 entries x 16 exits = 64 variants)

Rows are 1-minute bars from 09:15 (row 0). A 5-minute bar is rows 5k .. 5k+4, decided at the close of 5k+4.

1. **ORB** (opening-range breakout): the range = high / low of the first N minutes, N in {15, 30}. Signal: the first close
   above the range high (buy CE) or below the range low (buy PE) after the range ends, read on 1-minute or 5-minute closes
   ("confirm" in {1m, 5m}), up to 12:00. One signal an index a day.
2. **First-hour momentum / trend day**: at T in {10:15, 11:15} (the close of row 59 / 119): the move from the day's first
   open is at least theta in {0.30%, 0.50%} and the close is in the top 30% of the day's range so far (buy CE), or the move
   is at most -theta and the close is in the bottom 30% (buy PE). One signal an index a day.
3. **VWAP reclaim / reject**: the index has no volume, so the "VWAP" is a TWAP proxy: the running mean of the 1-minute
   typical price (H + L + C) / 3 from 09:15 (stated and labelled as a proxy). On 5-minute closes from 09:45 to the window end
   E in {12:00, 14:00}: a reclaim (close above the proxy after the previous M minutes' closes were all at or below it) buys
   CE; a reject (close below after M minutes all at or above) buys PE; M in {15, 30}. Up to 2 signals an index a day.
4. **Previous-day high / low break**: PDH / PDL = the high / low of the index's previous session in the store. A cross: a
   close above PDH x (1 + b) with the previous close (the day's open for the first bar) at or below it buys CE; below PDL x
   (1 - b) from at or above buys PE; b in {0, 0.10%}; on 1-minute or 5-minute closes; 09:20 - 13:00. Up to 2 an index a day.
5. **Existing signals re-cut (comparison)**: R51 Donchian 20 and R72 breadth Donchian, their own NIFTY / SENSEX entries
   (their fill row and their own 1-ITM strike), under these account rules, at 1 lot, with stop {-20%, -30%} x profit {lock,
   target} x time {60, 120} = 8 each, 16. Liquidity: not applicable (above).

Total: 4 x 64 + 16 = 272 variants, all in one BH pass.

## Selection and walk-forward (fixed now)

- Selection score: the 2x net over the training days, among variants with at least 30 trades there (ties: fewer trades).
- Walk-forward: for W1 the training days are D; for W2, D + W1; for W3, D + W1 + W2 (each less a 5-trading-day embargo
  before the block). The per-family pick is scored on the block at 2x. Walk-forward holds if every block's pick nets > 0.
- Finalist per family: the best 2x net on D + W1 + W2 + W3 (21 Nov 2024 - 15 May 2026).

## Pass bar (pre-registered, ALL required for a finalist)

1. profit at 2x in EVERY calendar year: 2021 (Aug - Dec), 2022, 2023, 2024, 2025, 2026 (H and U included);
2. walk-forward profit in every block W1, W2, W3 (the picks made before each block);
3. Monte Carlo (`robust.mc_days`, 10,000 day resamples, every trading day of all spans, no-trade days as 0) from Rs 50,000:
   the chance of touching Rs 25,000 under 10%;
4. day sign-flip p < 0.05 (D + W spans) and random-entry twin p < 0.05 (200 twins: each trade replaced by one on the same
   day and index, entry minute drawn uniformly from the family's entry window, side at random, the same strike rule and
   exit, priced the same way) and BH q < 0.10 (sign-flip p of all 272 variants);
5. parameter neighbours (one step on each axis: each entry parameter, strike, stop, profit mode, time) all net > 0 at 2x on
   D + W (and, read once, on H + U at 2x);
6. look-ahead scramble clean: for each family, `robust.scramble_guard` on the signal scan (every index minute after t
   replaced by noise changes no signal at or before t), 300 random (day, t) per family; fills never at the signal close.
Win rate is reported, not a pass condition.

Reported for every finalist and for the four current strategies (as built, from R217's baselines and unseen rows): per year
at 2x and 1x, trades, win rate, net, worst trade, worst month, max drawdown, the Rs 50,000 ruin chance (touching Rs 25,000).

## The eight tests

costs (1x and 2x), walk_forward (W1 - W3 plus H and U once), monte_carlo, permutation (sign flip + twins), overfitting (BH
over 272 + neighbours), lookahead (scramble + pytest), survivorship (n/a: index options), paper_forward (n/a unless a
finalist passes; then only a logged-only shadow switch, never straight to live). A fail is reported as it is, never
re-tuned into a pass.
