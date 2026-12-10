# R243 pre-registration: trend lines + support / resistance + absorption / exhaustion + order flow + footprint proxy (paper research)

*Written 10 Dec 2026 before any number of this study. Boss: "Can also check trend line + support and resistance +
absorption and exhaustion + orderflow + footchart, for all the data we have". Earlier: R20 / R150 (S/R), R77 and R181
(absorption / exhaustion proxies), R228 (20 recorded days of real tick delta), R234 (order-flow proxies as AI inputs):
all rejected or inconclusive. This tests them COMBINED as trade setups on every year with options (Aug 2021 - 13 Nov 2026).*

**What "order flow" and "footprint" can be here (stated):** the index has no volume and tick-by-tick trades with bid / ask
are not in the lake (the phone's recordings are sealed in another repository). So delta, absorption, exhaustion and the
footprint-style imbalance all use the option chain's 1-minute volume signed by the tick rule (R234's proxy; R77 measured
its rank correlation with futures volume at 0.18 - 0.38). A true footprint test needs tick data.

## Building blocks (5-minute index bars; everything at a bar uses bars up to it only)
- Support / resistance: unbroken 15-minute pivot lows / highs (3 left, 2 right; R236's rule) plus the previous day's low /
  high; a level is dropped once a bar trades through it. S = the nearest support under the previous close, R = the
  nearest resistance above it.
- Trend lines: through the last two confirmed 5-minute swing lows (5 left, 5 right) when the second is higher (a rising
  support line), through the last two swing highs when the second is lower (a falling resistance line), extended to now.
- Flow per bar: delta = (signed call volume - signed put volume) / volume over the bar; volume ratio = the bar's volume /
  the mean of the previous 20 bars; minutes up / down = how many of the bar's 5 minutes had a one-way imbalance over 0.2.
- ATR = the mean range of the previous 75 bars.

## Setups (decision at the bar's close; CE = up, PE = the mirror)
1. **SR_ABSORB**: the bar touches S (low <= S + 0.1 ATR), closes back above it, volume ratio >= 1.5 and delta <= -0.1
   (heavy selling that did not break the level) -> CE.
2. **SR_REJECT** (price only, the control for 1): the same touch and close back, no flow condition -> CE.
3. **EXHAUST**: a new 30-bar low, volume ratio < 1.0, delta at least 0.1 above the previous bar's, close in the bar's
   upper half (a low on fading selling) -> CE.
4. **SR_BREAK_FLOW**: a close above R with delta >= +0.2 and volume ratio >= 1.2 -> CE.
5. **SR_BREAK** (price only, the control for 4): a close above R -> CE.
6. **TL_BREAK_FLOW**: a close more than 0.1 ATR above the falling resistance line (the previous close at or under it)
   with delta >= +0.2 -> CE.
7. **TL_BREAK** (price only, the control for 6).
8. **TL_BOUNCE**: the bar touches the rising support line (low <= line + 0.1 ATR), closes above it, delta >= 0 -> CE.
9. **FP_STACK** (footprint proxy): at least 4 of the bar's 5 minutes imbalanced upward, bar delta >= +0.3, and a close
   above the previous 20 bars' high -> CE.

## Trade and test
1-ITM option, fill at the next minute's open, entries 09:20 - 14:45, one open trade per setup and index, 1 lot, r220sim
fills, dated charges, 1x and 2x. Two exits, fixed: A = -15% / +30% / 30 minutes; B = -20% / +40% / 60 minutes. 18 cells.
All five indices, every session with options (NIFTY / BANKNIFTY / FINNIFTY from Aug 2021, MIDCPNIFTY from 2022, SENSEX
from 2023). Nothing is chosen on results.
Pass bar (per cell, 2x): net > 0 in each of 2023, 2024, 2025 and 2026 (2021 - 22 reported); day sign-flip p giving
Benjamini-Hochberg q < 0.10 over the 18 cells; random-entry twins p < 0.05 (the same number of CE and PE buys each
day at random bars, the same exit); Monte Carlo chance of a Rs 50,000 account touching Rs 25,000 under 10%. Reported:
each flow setup against its price-only control. A fail is a fail; no re-tuning.
