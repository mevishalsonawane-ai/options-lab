# R229: Drysdale's VWAP Wave (four setups) on NIFTY / SENSEX as option buys (pre-registration)

Written 9 Dec 2026, BEFORE any R229 signal or number was computed. Research only: nothing in the app changes.
Owner: Boss (they/them).

Boss, 9 Dec 2026, shared Trader Drysdale's "VWAP Wave" video summary and the "VWAP WAVE Core Setup Guide" PDF (Drysdale
Trading Group, 2025). That followed my offer to test steps 1-3 and 5. This file turns the guide's four setups into exact
rules. The source text is quoted where a choice was made.

**Signal source: the index** (NIFTY and SENSEX one-minute bars), traded as option buys. A long buys a CE, a short buys a PE,
at 1-ITM (or ATM as a neighbour).

## What cannot be tested as written (stated now)

- **VWAP needs volume, and the index has none.** The Drive lake has no index-futures minutes. The session VWAP and its bands
  are built from the time-weighted typical price (H + L + C) / 3 of the index's one-minute bars from 09:15. This is R218's
  TWAP proxy. A futures-volume VWAP can shift the line; this is a limit of the test, not a rule choice.
- **Step 4 (delta and tape) is not tested.** No order-flow history exists for 2021-26. It is left for the phone's recorded
  days or bought tick data, as a second stage.
- **The guide is discretionary** ("precision isn't the goal"). Each judgement word is fixed below. Other readings are
  possible, and only the neighbours listed are tried.

## Bands (fixed now)

At each minute r of a session:
- V(r) = the mean of the typical price over minutes 0..r.
- S(r) = the square root of the mean of (typical price - V(r))² over 0..r.
- U = V + k·S and L = V - k·S, with k = 1.0 as the primary and 0.75 / 1.5 as neighbours.
- A bar is read only at its close, its last minute: the bands are those at that minute.

Other fixed terms:
- The value area is [L, U]. A bar is "above" if its close > U, "below" if its close < L, and "inside" otherwise.
- "Few points" b = 0.01% of the index (about 2.5 NIFTY points).
- "Touch area" = within 0.1·S of the line.
- Bars are 5-minute (the guide's charts; primary) or 1-minute (neighbour), aligned to 09:15.
- No decision before 09:45 (the bands need 30 minutes) or after 14:30 (R218's account rule).

## The four setups (long side; short is the mirror)

1. **Price discovery continuation.**
   - "Price breaks out of VWAP value area. Must show price 'acceptance,' time or distance outside": the last 2 bar closes
     above U, or one close above U by at least 0.5·S.
   - "Entry is on backtest pullback of VWAP deviation band": a later bar whose low is within the touch area of U (low ≤ U +
     0.1·S) and whose close is above V.
   - "Enter on first sign of strength after backtest": within the next 3 bars, a bar closing above the backtest bar's high.
     The trade is decided at that close.
   - Stop: index below the backtest bar's low - b.
   - Exit ("let the trade breathe"): the stop, or the 15:15 square-off.
2. **Fade value-area extremes.**
   - "Price is spending time inside": the last 6 bars all closed inside.
   - "First sign of weakness or rejection on test of the band area": a bar whose low is within the touch area of L, which
     closes above L and above its open. It is a long at that close.
   - Stop: below that bar's low - b.
   - Target: V (index touches it).
   - Also exit when a bar closes below L ("a strong break ... through the VWAP band is a sign to get out").
3. **Return to value.**
   - "After spending some time and distance outside in price discovery": at least 3 consecutive closes below L, with the low
     at least 0.5·S beyond L during them.
   - Then a close back inside, "shows acceptance" (the next close also inside).
   - "Entry is on backtest pullback of the band": a bar whose low is within the touch area of L, then, within the next 6
     bars, a close above that bar's high. It is a long.
   - Stop: the backtest bar's low - b.
   - Target: V.
4. **VWAP bounce.**
   - After a break into value from above (setup 3's break, mirrored), price tests V from below: a bar whose high is within
     the touch area of V and whose close is below V.
   - "Enter on strength in direction away from VWAP": within the next 3 bars, a close below the test bar's low. It is a
     short.
   - Stop: the test bar's high + b.
   - Target: L ("expect a move toward the most recent extreme value band").

Common rules:
- One open signal per setup per index; a setup re-arms only after its trade's exit.
- Index exits are decided at a minute's close and sold the next minute.
- The option is priced by R220 / R226's engine: fill at the next minute's open plus the half-spread, the premium stop
  (below), dated charges, 2x slippage (R186 SLIP2) primary and 1x reported.
- Account rules (R218): 1 lot, one position at a time over both indices, at most 2 trades a day, no new entry after -Rs 2,000
  realised, no expiry-day entry, square-off 15:15.

## Variants (fixed now)

- 4 setups x k {0.75, 1.0, 1.5} x bars {5, 1} x strike {1-ITM, ATM} x premium stop {-40%, -30%} (no premium target; the
  setup's own exits) = **96 variants, one BH pass**.
- Primary per setup: k 1.0, 5-minute, 1-ITM, -40%.

## Pass bar (per setup, its primary variant; every test must hold)

1. Profit at 2x in every calendar year 2021 - 2026 (SENSEX from 15 May 2023), and above 0 at 1x.
2. Walk-forward: per setup, each year 2022 - 2026 traded by the variant best on the years before (5 trading days' embargo,
   at least 30 trades), with every block above 0.
3. Rs 50,000 ruin chance (touching Rs 25,000) under 10%.
4. Day sign-flip p < 0.05, random-entry twin p < 0.05 (200 twins, R226's twin), and BH q < 0.10 over the 96.
5. Neighbours: the primary's one-step neighbours (k, bars, strike, stop) all above 0 at 2x.
6. Look-ahead: the signal code reads only minutes at or before the decision. A scramble test replaces every minute after a
   cut with noise and must change no decision before the cut.

Survivorship: not applicable (two indices). Paper / forward: a pass would go to a shadow switch only.

**Win rate** is reported for every variant beside the money (Boss, 9 Dec: "the accuracy of trade is important").

No holdout is untouched: 2021 - 26 were read by R218 - R228. The guards against luck are BH, every-year profit and the
walk-forward. A fail is reported as a fail.

## Amendment A (9 Dec 2026, before any signal on real data; found by the unit tests)

A setup whose entry close is already at or beyond its target (for example, a fade bar that touches L but closes above V)
is not traded: the target would be met on the next minute, with nothing to gain. This applies to setups 2, 3 and 4, which
have targets. Setup 1 has none.
