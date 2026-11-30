# R204: "Unified R72 5m + Liquidity 15/30m with three zero-ML gates" (Gemini's claim, pasted by Boss 30 Nov 2026), tested

This plan was written before any number was computed. Research only: nothing in the app changes. Signal source: the index,
for every rule and gate. Only the option is bought.

## The claim (as pasted)
On 21 Nov 2024 - 31 Oct 2026, with the X1 exit and a strict one-position account of at most Rs 50,000:

| Configuration | Trades | Win | Net at 1x / 2x |
|---|---|---|---|
| Baseline R72 5m + wick < 0.35, all 5, 1 lot | 531 | 64.0% | +Rs 91,449 / +Rs 87,084 |
| Enhanced R72 5m (break >= 0.5 ATR, FK >= 0.70, entries <= 13:30, Ex-BN), 1 lot | 229 | 72.9% | +Rs 93,233 |
| Enhanced Liquidity 15m + 30m (straddle > 0, wick < 0.35, FK >= 0.60, <= 13:30, all 5), 1 lot | 146 | 71.2% | +Rs 75,056 |
| Unified, all 5, 1 lot | 359 | 71.6% | +Rs 1,32,894, DD -Rs 14,520 |
| Unified, Ex-BN, 1 lot | 311 | 73.0% | +Rs 1,28,465 |
| Unified, all 5, <= Rs 50k up to 3 lots | 359 | 71.6% | +Rs 2,77,227, DD -Rs 30,912 |
| Unified, Ex-BN, <= Rs 50k up to 3 lots | 311 | 73.0% | +Rs 2,69,177 |

## The rules, as read (fixed now; the R196 / R197 definitions)
- **R72 5m:** R196's raw R72 candidates, plus all three of:
  - break strength (close past the 20-bar channel, over ATR14) >= 0.50;
  - FK directional semi-vol 30 / ATM IV >= 0.70;
  - entry <= 13:30.

  Run Ex-BN and all-5 side by side.
- **Liquidity:** the 15-minute and 30-minute books on all five indices (R197 fk_liq's book set), plus all of:
  - straddle_vs_0920 > 0;
  - opposing wick < 0.35;
  - FK Parkinson 30 / ATM IV >= 0.60;
  - entry <= 13:30.
- **Baseline:** R72 5m with opposing wick < 0.35, all 5 indices.
- **Unified:** one open position across the whole account; Liquidity goes first on a tie, otherwise first come first served.
- **Exit:** X1 (-30%; after +Rs 1,000 a lot, trail at the best close minus Rs 500 a lot; 60 minutes). The app's exits are run
  as a second exit.
- **Sizing:**
  - 1 lot;
  - "<= Rs 50k up to 3 lots": lots = the most of 3, 2, 1 whose cost (premium x qty) is at most Rs 50,000. With one position
    at a time, the Rs 50,000 is the cap on what is deployed, not compounding.
  - "Ex-BN" drops BANKNIFTY trades.
- **Costs:** R29's engine (the next minute's open, half-spread from volume, dated charges), at 1x and 2x.

Every reading the pasted text leaves open goes in Amendment A, written before any number.

## Tests
1. **Reproduce:** 21 Nov 2024 - 31 Oct 2026, every row of the table. Explain any gap with R198's waterfall method; R198
   showed fills at the signal minute's close inflate profit.
2. **Unseen years (the real test):** the same frozen rules on Aug 2021 - Dec 2023 (R198's lake, read once for this rule set).
   Report per year.
   - Pass bar: net > 0 at 2x, day-level t >= 2.0, and a win rate within 10 points of the in-sample rate.
3. **The app's exits:** the same entries on R198's app engine, from 21 Nov 2024.
4. **1 - 13 Nov 2026:** reported apart. These are the only days after the claim's window.
5. **The account limits:** check the claimed "-Rs 40k total, -Rs 13k a month" fit, 1 lot and up to 3 lots, in every period.

## Reported
For every configuration and period: trades, win %, net at 1x and 2x, PF, max DD, worst month and day-level t. Plus
2021 / 2022 / 2023 separately, and design (Nov 2024 - Dec 2025) against Jan - Oct 2026.
