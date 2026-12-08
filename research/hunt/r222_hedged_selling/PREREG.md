# R222: hedged option selling for a small account (pre-registration)

Written 4 Dec 2026, before any R222 structure was priced or any R222 profit or loss was computed. Research only: nothing in
the app changes.

Boss has about Rs 46,000 - 50,000. Our option-BUYING searches found nothing that passes (R218; R220: 113 online strategies,
2,196 variants; R221: 538 combinations). Boss chose: "study hedged option selling (defined-risk credit structures, time
decay on our side)".

## What was done before this file was committed

- The strike coverage of the stores was measured (below). No option price was turned into a trade, a P&L or a credit.
- The margin model was checked against two public numbers (below).
- Today's spot for the margin screen was read: the last close in the stores, 13 Nov 2026 (NIFTY 25,144, SENSEX 81,592).

## Honest history of the span (corrected)

The brief said 2021-26 "was read by earlier studies for buying, but not for selling". That is not quite true, and is
corrected here:
- R103 (Oct 2026) priced NIFTY and BANKNIFTY short iron condors and iron flies (expiry day and every other day) on Aug 2021 -
  Oct 2026, all rejected (e.g. NIFTY expiry-day condor x1: 249 trades, +Rs 28,347 at 1x, BH q 0.63; NIFTY every-day fly:
  959 trades, -Rs 1,15,087).
- R173 (Nov 2026) and R201 (30 Nov 2026) priced credit spreads on the arms' signals (R72, R51, Liquidity), all rejected.
- R218 - R221 read every day of 2021-26 for buying.
So the span has been read for SELLING too, in other shapes (strike rules, exits, entry times differ). I have not seen any
R222 rule's outcome. There is no untouched holdout. The defences are: every grid point priced and reported, one BH pass over
all variants, profit in every calendar year at 2x, walk-forward selection inside the span, and the rest of the bar.

## Signal source

The index. Every entry time, strike and direction is computed on the NIFTY / SENSEX index's own 1-minute bars (or 5-minute
bars built from them). The strikes are placed from the index close at the decision minute. India VIX and the day's gap are
context filters only (family 4). Stops, targets and the daily cap are on the structure's own premium (CLAUDE.md allows this).
No rule reads an option's own chart to decide an entry.

## Data (outside git; found 4 Dec 2026)

- R218's cubes joined by `r220data.Market` (`~/.cache/iraalgo/r218/`): index 1-minute O H L C, 2 Aug 2021 - 13 Nov 2026; option
  1-minute O H L C V of the NEAREST WEEKLY series (the lake's rolling "WEEK" chain), every strike the chain carried that
  minute, within 12 steps of spot. India VIX minutes from R220's extras (from 4 Aug 2021).
- The lake's rolling chain holds ATM +/- 10 strikes, so the outermost strike in the stores is about 500 NIFTY points
  (10 x 50) or 1,000 SENSEX points (10 x 100) from spot. Measured share of option days with every leg at ATM +/- k present
  at 09:20's next minute (NIFTY, 2021 / 22 / 23 / 24 / 25 / 26):
  - 100 points: 1.00 / 0.98 / 0.98 / 0.98 / 0.96 / 0.99;
  - 300 points: 1.00 / 0.98 / 1.00 / 0.98 / 0.96 / 0.99;
  - 450 points: 0.90 / 0.97 / 0.98 / 0.99 / 0.99 / 0.99;
  - 500 points: 0.67 / 0.78 / 0.80 / 0.74 / 0.82 / 0.85;
  - 550 points and beyond: 0.
  At 10:00 and 13:00 the 500-point share is 0.82 - 0.95.
- SENSEX options only from 15 May 2023 (none in 2021 - 22). SENSEX coverage at 09:20: 300 points 0.68 (2023) / 0.91 (2024) /
  0.96 (2025) / 0.98 (2026); 600 points 0.42 / 0.75 / 0.94 / 0.96; 1,000 points 0.06 / 0.33 / 0.65 / 0.68.
- What is missing, stated now: no NIFTY strike beyond 500 points and no SENSEX strike beyond 1,000 points from spot; no
  SENSEX option before 15 May 2023; no monthly or next-week series (only the nearest weekly), so a multi-day hold is always on
  the nearest weekly contract held until its expiry day; no bid / ask (spreads are modelled from volume, R29).
- Covered days only: a structure whose four (or two) legs do not all have a traded open in the 3 minutes after the decision
  is not entered that day ("no fill"), and the share of such days is reported per variant.
- A leg whose minute is missing later (it drifted beyond the chain's +/- 10 strikes): its value is carried from its last
  close for the stop / target checks. At an exit minute with no traded open in that minute or the next 3: a short leg is
  bought back at the larger of its last close and its intrinsic value from the index close; a long leg is sold at its
  intrinsic value (usually 0) - both against us. The count of such "stale" exits is reported.
- Expiry days: the stores' flags (R51: the ATM straddle's time value at 15:15 under 0.6% of spot and the next session's
  above twice it). Sessions to expiry (DTE) are counted in trading sessions to the next flagged day.
- Event days: `research/hunt/r98/events.csv` (RBI policy, Union budget, election results; sources listed in the file).

## Account rules (every variant; fixed, not tuned)

- 1 lot (dated lot sizes, R218: NIFTY 50 / 25 from 26 Apr 2024 / 75 from 28 Nov 2024 / 65 from 31 Dec 2025; SENSEX 10 /
  20 from 28 Nov 2024). One index per variant. At most one structure open at a time and at most one entry per session.
- Daily loss cap Rs 2,000: at every minute close, the day's P&L of the open structure (its mark-to-market change since the
  day's start, or since the entry on the entry day, less the entry's charges on the entry day) at -Rs 2,000 or worse exits
  everything at the next minute's open. No new entry that day.
- No naked short, ever: the wings are bought first and sold last. Each entry sends the long legs, then the short legs;
  each exit sends the short buy-backs, then the long sales (the order list is tested). In the minute data both go at the same
  minute's open; the order is the sequence within that minute. A per-leg stop (family 3) buys back its short leg and then
  sells that side's wing; the other side stays a hedged spread.
- Intraday structures are MIS: time exit at the open of 15:15 (row 360). Multi-day holds (DTE 1 and DTE 2-4) are NRML,
  carried overnight; the gap is in the data (the next session's first minutes), so gap risk is counted; they exit by 15:15
  on the expiry day at the latest. Nothing is held to settlement, so there is no STT on exercise.
- Decisions at a minute's close; every fill at a LATER minute's open (never the decision bar's close). Stops, targets and
  the cap are judged on minute closes and filled at the next minute's open.

## Fills and charges (R29 / R218 per leg)

- Leg fill at the minute's open o: a buy at o x FB + tk x ticks x 0.05, a sale at o x FS - tk x ticks x 0.05, where ticks =
  1 / 2 / 4 by the leg's own volume in the 5 minutes before (>= 20 lots / > 0 / none). Stop and cap exits use the stop
  slippage: FST and 2 x ticks (a buy-back at o x (2 - FST) + 2 x tk x ticks x 0.05).
- 1x = SLIP1 (FB 1.0005, FS 0.9995, FST 0.999, tk 1); 2x (THE PRIMARY) = R186 SLIP2 (1.001 / 0.999 / 0.998, tk 2).
- Tail stress (for the ruin test): every stop and cap exit re-priced with its slippage 50% larger (1.5 x the 2x price
  impact and ticks).
- Charges: `obuy.costs.Costs("dated")` per ORDER and per LEG (8 orders for a four-leg structure, 4 for a spread):
  brokerage Rs 20 an order; STT on the sell side of every leg (the short legs' opening sales and the wings' closing sales)
  at the dated rate; exchange transaction charge (NSE, or BSE for SENSEX) and SEBI fee on both sides; stamp duty 0.003% on
  the buy side; GST 18% on brokerage + exchange + SEBI.

## Margin model (documented approximation; pre-registered screen)

NSE / BSE margin = SPAN + exposure (extreme loss margin, ELM):
- SPAN with the hedge benefit is approximated by the structure's worst-side maximum loss: the wing width x quantity (for a
  condor or fly, the wider side only: both sides cannot lose at expiry). A credit is not netted off.
- ELM: 2% of the index's notional (spot x quantity) for EVERY short option leg. NSE gives no ELM offset for long legs.
- Expiry-day add-on (SEBI, from 20 Nov 2024): another 2% of notional per short leg on the contract's expiry day, hedged or not,
  intraday or not.
- Check against public numbers: a 2020 Zerodha calculator comment for a NIFTY 9600 / 9700 call spread (lot 75) showed SPAN
  Rs 7,437 and exposure Rs 14,370 (the model: 7,500 and 14,400); Zerodha Varsity's iron condor example was Rs 44,303 (the
  model, at NIFTY ~11,500 and lot 75: 7,500 + 2 x 17,250 = Rs 42,000).
- The SCREEN ("only structures whose margin fits Rs 50k at 1 lot count"): a variant is ELIGIBLE only if its margin at TODAY'S
  lot and spot (NIFTY 65 x 25,144; SENSEX 20 x 81,592; ELM Rs 32,687 / Rs 32,637 per short leg), with the expiry add-on if
  it holds on an expiry day, is at most Rs 50,000. Worked out from the design alone, before any price:
  - NIFTY single spread on a non-expiry day: 32,687 + wing x 65 = Rs 39,187 (wing 100) / Rs 45,687 (200) / Rs 52,187 (300, out).
  - Any spread held on an expiry day: + Rs 32,687 (Rs 71,874 or more): out.
  - Any four-leg structure (condor, fly, hedged straddle / strangle): two short legs, Rs 65,374 + SPAN or more: out.
  So only family 2 (directional spreads, non-expiry days, wings 100 / 200) and its family-4 filters can be eligible.
  Families 1 and 3 are still priced and reported in full (they count in BH), but none of them can pass. The dated margin of
  every trade (the lot and spot of its day) is reported too; in 2021 - Nov 2024 (lots 50 / 25) four-leg structures were
  often under Rs 50,000.

## The variants (461, one BH pass)

Strikes: ATM = the index close at the decision minute rounded to the step (NIFTY 50, SENSEX 100). Call short = ATM + s, put
short = ATM - s; call wing = call short + w, put wing = put short - w. Credit C = the real fills' sale value of the short legs
less the cost of the wings (per unit); no trade if C <= 0. Mark-to-market per unit = C - (sum of short legs' closes - sum of
long legs' closes). Target T: exit when MTM >= T x C. Stop k x credit: exit when MTM <= -k x C. "maxloss": no premium stop
(the wings bound the loss; the daily cap still applies).

Exit set E6 (family 1, NIFTY expiry day): T30 / S1x, T30 / S2x, T50 / S1x, T50 / S1.5x, T50 / S2x, T50 / maxloss.

**Family 1: iron condor and iron fly (s = 0 is the fly)** - 304
- 1a NIFTY, expiry day (DTE 0): entry 09:20 / 10:00 / 11:00 / 13:00 x s 0 / 100 / 200 x w 100 / 200 / 300 x E6 = 216.
- 1b NIFTY, entry the session before expiry (DTE 1, NRML overnight, exit by 15:15 on expiry day): 4 entries x 3 s x 3 w,
  exit T50 / S1.5x = 36.
- 1c NIFTY, entry on the first session of each expiry cycle with 2 - 4 sessions to expiry (NRML, held to expiry day 15:15):
  4 x 3 x 3, T50 / S1.5x = 36.
- 1d SENSEX, expiry day: 4 entries x s 0 / 300 x w 300 / 600 (SENSEX ~3.3 x NIFTY; s 600 + w 600 is beyond the stores'
  1,000 points), T50 / S1.5x = 16. 2023 - 26 only.
(Decisions at 09:19 / 09:59 / 10:59 / 12:59 closes, fills at 09:20 / 10:00 / 11:00 / 13:00 or within 3 minutes.)

**Family 2: directional credit spreads (NIFTY, non-expiry days, intraday MIS)** - 72
- An up signal sells a bull put spread (short put ATM - s, long put s + w below ATM); a down signal sells a bear call spread.
- 9 directions, the day's first signal only:
  - D1 first 15 minutes: the 09:29 close vs the day's open (up / down; equal: no trade); entry 09:30.
  - D2 first 30 minutes: the 09:44 close vs the open; entry 09:45.
  - D3 EMA 20 / 50 trend on 5-minute closes (a continuous series across sessions): EMA20 above EMA50 at the 09:55 - 09:59 bar
    close = up; entry 10:00.
  - D4 previous day: the previous session's close above its open = up, below = down; decided on the 09:19 close, entry 09:20.
  - D5 / D6 / D7 R220's S105 (volume breakout: n 20, k 2.0, ATM option volume), S106 (momentum burst: k 2.0, next_break,
    5-minute) and S022 (Camarilla H4 / L4 break: 5-minute, close) at R220 setting 0 (the catalogue's first listed setting);
    their own decision minute (09:30 - 14:30); their index exits are not used (the spread keeps its own exits).
  - D8 always-on neutral, put side: a bull put spread every non-expiry day at 10:00.
  - D9 always-on neutral, call side: a bear call spread every non-expiry day at 10:00.
- x s 0 / 100 x w 100 / 200 x exits T50 / S1x and T50 / S2x.

**Family 3: hedged short straddle / strangle ("9:20 straddle" family, NIFTY, intraday)** - 64
- Entry 09:20 / 10:00 x s 0 (straddle) / 100 (strangle) x wings w 200 / 300 beyond the shorts x stop: per-leg 25% / 40% /
  50% of that short leg's raw fill (that side's short bought back, then its wing sold; the other side runs on) or combined
  (exit all when the two shorts' closes sum to 1.25 x their raw fills) x days: expiry day / non-expiry days.
- No target; time exit 15:15; daily cap; wings always held while a short is open.

**Family 4: context filters (skip rules read at or before the decision)** - 21
On three bases fixed now (the middle of each grid, not chosen on any result):
- B1 (family 1): NIFTY expiry-day condor, 10:00, s 100, w 200, T50 / S1.5x;
- B2 (family 2): D3 EMA trend, s 100, w 200, T50 / S1x;
- B3 (family 3): 09:20 hedged straddle, s 0, w 200, per-leg 25%, non-expiry days.
Filters: X1 India VIX >= 12 at the decision minute; X2 VIX <= 20; X3 VIX at or below the previous session's last VIX
(falling or flat); X4 |gap| (the open vs the previous close) <= 0.5%; X5 |gap| <= 1.0%; X6 event days skipped (RBI, budget,
election results; for a multi-day hold, any event day in the hold); X7 = X2 and X5 and X6. 7 x 3 = 21.
(VIX missing at the decision: the filtered variant takes no trade.)

## The bar (as R218 / R220). A variant PASSES only if all hold:

1. eligible on the margin screen (above);
2. profit at 2x in every calendar year the index has options (NIFTY 2021 - 2026; SENSEX 2023 - 2026), and net > 0 at 1x;
3. walk-forward: per family, for each block year 2022 - 2026, the family's variant with the best 2x net on the days before
   (5 trading days' embargo, >= 30 trades) is scored on the block; every block must make money;
4. Monte Carlo (`robust.mc_days`, 10,000 day resamples, Rs 50,000 start): the chance of touching Rs 25,000 under 10%, ON THE
   TAIL STRESS: day P&L with stop / cap exits at +50% slippage, and each resampled path also replays the variant's 5 worst
   historical days (the largest index-gap days included where it traded) once each;
5. permutation: day sign-flip p < 0.05 and random-entry twins (200; same days and structure, entry minute uniform in
   09:20 - 14:30, family 2 also a random side) p < 0.05;
6. BH q < 0.10 over all 461 sign-flip p-values;
7. neighbours profitable at 2x (each grid axis one step);
8. look-ahead scramble clean (every index minute and VIX value after the decision replaced by noise changes no entry, side or
   strike; fills never at the decision bar's close).
Survivorship: n/a (indices). Paper / forward: n/a unless something passes (then a paper arm or a shadow switch only).

Reported for every variant: trades, win rate, average win vs average loss, net at 1x / 2x / tail, per-year 2x, the worst
single day, the worst month, max drawdown, ruin (plain and tail), today's and the largest dated margin, the share of trades
whose dated margin was over Rs 50,000, the no-fill and stale-exit counts. For each family's best (rank: eligible, years
profitable, BH q, 2x net): the eight tests, the 5 worst days with dates, and the largest-gap days.

A fail is reported as a fail; nothing is re-tuned after a result.
