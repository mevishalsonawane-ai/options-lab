# R201: does option writing make R72, R51 and Liquidity stronger? (pre-registered 30 Nov 2026)

Boss asked (30 Nov 2026): "Will the call/put writing help us make the strategies strong ... Can you test it". This plan was
written before any number was computed. Research only: nothing in the app changes. Every arm buys today, so a short-option
structure would add a new kind of live risk. Even a pass leads at most to a logged-only shadow, off by default, and only if
Boss chooses.

Signal source: the index, unchanged for every arm. Only the instrument traded changes.

## Signals (unchanged, no learned score)
- **R72 Breadth Donchian:** R199's raw candidates.
- **R51 Donchian 20:** R200's raw candidates.
- **Liquidity 15+5:** R199's raw candidates (10 books).
- **Direction:** bull = a call break or a bullish Liquidity signal; bear = the opposite.
- **Account walk (primary):** one open position per arm at a time, 1 structure-lot, entries up to 14:30. A signal that comes
  while the arm already holds a position is skipped.
- **Ranking view (secondary):** the sum over all raw candidates. This is not an account.

## Structures (the strike is chosen at the signal from the rolling ATM; the legs are then fixed strikes, same expiry)
- **S0 BUY:** buy the ATM option in the signal's direction (bull: CE). This is today's instrument and the comparison for
  every other structure.
- **S1 SELL-OPP:** sell the ATM option of the other side (bull: sell the PE).
- **S2 CREDIT:** sell the ATM option of the other side, and buy the same side 2 strikes further out of the money (bull: sell
  the ATM PE, buy the PE 2 strikes lower).
- **S3 DEBIT:** buy the ATM option in the signal's direction, and sell the same side 2 strikes further out (bull: buy the ATM
  CE, sell the CE 2 strikes higher).

## Exits (fixed, the same for every structure; the first to hit wins)
- **E30:** hold 30 minutes.
- **E60:** hold 60 minutes.
- **EOD:** hold to the square-off (15:15; 15:05 on expiry days).

Each exit also has a stop on the position's value:
- long premium (S0, S3): -30% of the entry debit;
- S1: the short option's price rising to 1.5x the entry credit;
- S2: the spread's loss reaching 50% of its maximum loss.

All exits also close at the square-off. That gives 4 structures x 3 exits per arm.

## Prices and costs
- **Fills:** R29's rules (next minute's open, half-spread from volume) on every leg; 2x half-spread is primary.
- **Charges:** dated Zerodha charges on every leg, including STT on the sell side and the expiry-day rules in force.
- **Stops are checked on minute closes** and fill at the next minute's open, so a gap fills at the gap price. That is
  deliberately harsh on shorts.
- **Lot size:** the size in force on the date.

## Margin (needed to compare return on capital), fixed approximations
- **S0 and S3:** the debit paid.
- **S2:** the strike width x qty, minus the credit, plus 0.5% of notional for exposure.
- **S1:** 12% of notional (spot x qty), plus 2% on expiry days from 20 Nov 2024 (the SEBI change).

These approximate Zerodha's SPAN plus exposure margin and are written down now. Results are also reported in rupees, so
they do not depend on the approximation.

## Periods
- **2021-08 to 2025-12** is the read period. There is no fitting, so it is a straight test of 36 fixed variants per family.
- **1 Jan - 13 Nov 2026** is read once at the end, for every variant, and reported on its own.

## Reported per arm x structure x exit, per year and in total (account walk primary)
- trades, win %, net in rupees, PF, max drawdown, worst day and worst month (rupees and as % of peak margin), the largest
  single loss, and the share of days with a gap loss beyond the stop;
- return on margin = net / average margin in use, and net / peak margin;
- the day-level t of (structure minus S0) on the same signals.

## Pass bar (a structure beats buying for an arm and exit)
1. Its net / peak margin is above S0's in 2021 - 2025, and it is positive in at least 4 of the 5 years.
2. The day-level t of the difference in return on margin is at least 2.0 after Benjamini-Hochberg across all 27 comparisons
   (3 arms x 3 structures x 3 exits) at q <= 0.10.
3. Its max drawdown as % of peak margin is no worse than S0's, and its largest single loss is under 25% of peak margin.
4. On 2026, read once, its net / peak margin is again above S0's, and its net is positive.

A structure failing any of these is reported as failing. Nothing is changed after a result is seen.

## Amendment A (30 Nov 2026, written before any R201 number was computed)

The plan above leaves these points open. They are fixed here, before any trade is priced, and are not changed after a
result is seen.

**Signals and sources**
- Rows: R199's `r72_dataset.parquet` (4 indices, no BANKNIFTY), R200's `r51_dataset.parquet` (5 indices) and R199's
  `liq_dataset.parquet` (10 books, one arm). Only day, signal row t, entry row (t + 1), index, side, ATM strike, qty and
  (Liquidity) book / era segment are used; no label or feature. Bull = side "C" (R72, R51) or +1 (Liquidity).
- Option minutes: the R29 option tables these datasets were priced on (each table keeps every (day, side, strike) path
  by its strike column, whatever its offset). R72 and R51: R200 `r51data.src_dirs` (R198's to 2023, R199 h1 Jan - Jun
  2024, R196's from Jul 2024; BANKNIFTY from R199 liq seg_a / seg_b). Liquidity: its own segment's tables (seg a: R199
  liq seg_a, seg b: R199 liq seg_b, seg c: R196). Expiry days: the table's R25 rule (`op.expiry`), as the datasets did.
- Spot (for notional): the index's last good 1-minute close at or before row t, from the same tables' `idx_<U>.parquet`.
- "2 strikes further out": the second listed strike beyond the ATM strike, on the same side, in the sorted list of
  strikes the table holds for that side on that day (the exchange's listing for the day; this handles MIDCPNIFTY's 50-
  point listing in 2023 where R29's step is 25). Width = |that strike - ATM|. None there -> unpriceable.

**Prices**
- A leg's price at a needed time: entry = the open of row e = t + 1, else the last close in rows e-3..e-1; exit at row r =
  the open of r, else the last close in r-3..r-1; a stop check at the close of row m = the close of m, else the last close
  in m-3..m-1. A stop-check minute where any leg has no such price is not checked (as R29 carries a minute with no bar).
  A signal where any leg of any structure has no entry or exit price under any exit, or where S2's credit or S3's debit at
  the fills is not positive, is unpriceable: it is logged and dropped from every structure and exit of that arm (paired).
- Fills (R29 / obuy Fills("liq") per leg, each leg's own volume): a market order at an open = price x (1 +- 5 bps) rounded
  to the paisa, +- half-spread ticks (1 / 2 / 4 by that leg's volume in lots over the 5 minutes before the order) x the
  spread multiple x Rs 0.05; buys pay up, sells receive less (floored at 0). Stop exits are market orders at the next
  open but use R29's stop rule on every leg: 10 bps and twice the ticks. Primary = 2x half-spread; 1x also reported.
- Exits: E30 / E60 sell at the open of row e + 30 / e + 60, capped at the square-off; EOD at the square-off: the open of
  row 360 (15:15), row 350 (15:05) on an expiry day. Stops are checked on the closes of rows e .. exit row - 1; a stop seen
  at the close of row m exits every leg at the open of row m + 1.
- Stop levels use the entry fill prices: S0 / S3 position value (signed closes) <= 0.7 x debit; S1 short's close >= 1.5 x
  its fill; S2 (short close - long close) - credit >= 0.5 x (width - credit).
- Gap: a stop exit "beyond the stop" when its raw exit value (the opens, before slippage) is worse than the stop level;
  a "gap loss" when that raw loss is more than 1.5 x the planned stop loss (S0 / S3: more than 45% of the debit; S1: the
  short bought back above 1.75 x credit; S2: more than 75% of the maximum loss). The share is days with a gap loss over
  days with a trade.
- Charges: obuy Costs("dated") per order and leg (entry and exit), buy or sell: STT on every sell (a short's entry
  included), exchange, SEBI, stamp on buys, GST, Rs 20 brokerage an order. Everything is squared off before the close,
  so no exercise STT applies. Gross = the legs' P&L at the fills x qty; net = gross - charges.
- Margin: S0 / S3 the debit at the fills x qty; S2 width x qty - credit x qty + 0.5% x spot x qty; S1 12% x spot x qty,
  plus 2% x spot x qty on an expiry day (op.expiry) from 20 Nov 2024 inclusive.

**Account walk and statistics**
- One position per arm (Liquidity: across all 10 books); a signal is taken if e <= row 315 (14:30) and e is after the held
  position's exit row; same-minute ties in index order NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX, then book name. A
  separate walk per structure x exit; no other cap.
- Ranking view: every priceable raw candidate (any entry time), summed.
- Win = net (2x) > 0. Max drawdown = from the day-level equity (cumulative daily net, from 0) within the period. Worst
  day / month = calendar day / month. Peak margin = the largest margin of a trade taken in the period; average margin =
  mean margin of the trades taken; return on margin = net / average margin; "% of margin" = / that period's peak margin.
- Periods: each year 2021 (Aug - Dec) - 2025, the read total 2021 - 2025, and 2026 (1 Jan - 13 Nov) on its own. A year
  is "positive" when its net (2x) > 0.
- Day-level t (pass bar 2): on the ranking view (the same signals for both), per trade return on margin = net (2x) / its
  own margin; per day the mean over that day's candidates of (structure - S0); one-sample t over the 2021 - 2025 days;
  one-sided p from the t distribution (df = days - 1); BH over the 27 p's. Bar 2 needs t >= 2.0 and q <= 0.10.
- Bar 1 and 3 use the account walk over 2021 - 2025 with each structure's own peak margin (bar 3: max DD % of peak
  margin <= S0's, and largest single loss < 25% of its peak margin). Bar 4: 2026 net / 2026 peak margin above S0's and
  2026 net (2x) > 0. All four must hold.
- 2026 rows are not priced until the 2021 - 2025 tables are written; then results/HOLDOUT_READ is written (UTC time
  first) and 2026 is priced and read once.
