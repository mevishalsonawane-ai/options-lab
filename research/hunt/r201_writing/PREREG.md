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
