# R250: the small-target AI as the phone can run it (pre-registered 11 Dec 2026, before any number here)

*Boss, 11 Dec 2026: "Add it to paper, and whenever i click live, it should go live." Before it can be an arm, the model
has to be what the phone can actually compute. Written before running anything below.*

## What the phone can and cannot feed the model
- **Can** (173 of the 217 inputs): the five indices' minute bars (today and earlier sessions), India VIX, the calendar
  (days to expiry, weekday, minute, events), NSE's daily participant-wise OI file (yesterday's, a public file), the
  proposer, index, side and confluence.
- **Cannot** (44 inputs, about 17% of the frozen model's gain): everything read from the option chain - ATM IV and its
  change, the straddle, skew, PCR, OI changes, ATM volume and liquidity, implied against realised, the option-volume
  flow proxies, the abnormal-volume inputs, gamma, OI walls and max pain - and VIX's one-year percentile. (The app's arms
  can read only ATM +-6 strikes without IV, and a chain read for five indices at every five-minute bar is too heavy.)
  The list is `r250phone.PHONE_MISSING_BASE` and each one's signed twin.

## Two variants, nothing else
- **A - the frozen design with those inputs blank.** R246's walk-forward and leave-one-year-out models exactly as
  trained (all 217 inputs); the test rows' 44 inputs set to missing. This is what the frozen R249 model would do on the
  phone.
- **B - the same design trained without them.** Same proposers, seeds, settings, blend and top-5% rule; 173 inputs.

The rule is R248's named cell for both: no Donchian picks, 1-ITM, 1 lot, target +10% / stop -15% / 30 minutes, at most
3 a day, one per index, fill at the next minute's open; r220sim fills, dated charges, 1x and 2x.

## The bar (R248's, unchanged) and the choice
A variant passes if, at 2x costs: each of 2024, 2025, 2026 is positive walk-forward; 2021 and 2022 are positive as
left-out years; the 2024-26 win rate is at least 55%; the 2024-26 max drawdown is no more than Rs 26,689; the day
sign-flip p passes Benjamini-Hochberg at 0.10 over the two variants; and random picks of the same days (twins) p < 0.05.
- If both pass: the higher 2024-26 net at 2x; a tie goes to B.
- If B is chosen it is frozen once on everything to 13 Nov 2026 (`frozen_r250/`, Drive `brain_models/r250`) and that
  frozen model - not R249's - is the one the app runs; R249's research forward test continues unchanged.
- If neither passes: reported as failed. It may then run in the app only as Boss's explicitly named exception.

Also reported for both (not part of the bar): 1x and x3 costs, a one-minute-late fill, the Monte Carlo floor chance,
trades a day. After the choice, descriptive only: the chosen variant with the participant file missing too (a day the
download fails).

## Known limits, stated now
- The phone's bars come from another vendor (Upstox / Zerodha) than the lake's (Dhan); its history is about 11
  sessions of minutes, so slow indicators start from a shorter warm-up than in research. Neither is measurable here;
  the paper arm is where it shows.
- 2024-26 and the left-out years have been looked at many times in R235 - R249; this adds two more looks.

## Addendum, 11 Dec 2026 - written before any R250 result was read (only pick counts had printed)
The phone also has a short history (about 20 sessions of minute bars for this arm), so recursive indicators and some
proposers start from a shorter warm-up than in research. `r250ref.py` builds every session's proposals and inputs
exactly as the phone can (the research's own functions on the 20 sessions before; with the whole history it reproduces
the research inputs to 1e-9 on four test sessions). Two **phone rows** are added, same rule, same bar:
- **P - the chosen of A / B, scored on the phone's inputs** (trained on the research inputs).
- **C - the design trained AND scored on the phone's own inputs and proposals** (172 inputs).
The app runs a phone row, never A or B as such: of P and C that pass the bar (Benjamini-Hochberg now over all four
rows), the higher 2024-26 net at 2x; a tie goes to C. That one is frozen once to 13 Nov 2026 (`frozen_r250/`). If
neither phone row passes, it is reported as failed as the phone runs it, and may run only as Boss's named exception.
- The phone rows walk "one open trade per index" on the trade's OWN exit (the +10% / -15% / 30-minute exit row), which is
  what the app can know; A and B keep R248's walk (busy to the -15% / +30% / 30-minute exit row). Written before any
  result.
