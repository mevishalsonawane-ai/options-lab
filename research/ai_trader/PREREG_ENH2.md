# R247 pre-registration: stress tests of R246, and a small exit / size / risk family on its picks (paper research)

*Written 10 Dec 2026 before any number of this study, after R246 passed its bar. Boss: "Study more and make it more
enhanced". Every further change tried on the same years weakens the evidence, so this study has two parts: (A) stress
tests that change NOTHING in R246 and only try to break it, and (B) seven enhancement candidates on its picks with a
strict bar and a multiple-testing correction. R246's entry model, inputs and top-5% rule are not touched.*

## A. Stress tests (R246's own walk-forward picks 2023 - 2026 and leave-one-year-out picks 2021 - 2022)
- **S1 costs x3**: slippage three times the standard (fill x 1.0015 / 0.9985, stop sale x 0.997, three half-spread
  ticks), dated charges.
- **S2 late fill**: the entry one minute later than planned (2x costs).
- **S3 both**: x3 costs and the late fill.
- **S4 other seeds**: the walk-forward re-fitted with seeds 4, 5, 6 instead of 1, 2, 3 (everything else the same).
- **S5 without its biggest proposer**: the picks from Bollinger-band breakouts removed (descriptive).
R246 "survives" a stress if 2024, 2025 and 2026 are each still positive (and, for S1 - S3, 2021 and 2022 too).

## B. Enhancement candidates (each changes one thing; picks = R246's, re-priced; 2x costs)
- **E1** exit -20% / +40% / 60 minutes.
- **E2** exit -15% stop, no target, 60 minutes (let winners run).
- **E3** exit -15% / +30%, 60 minutes.
- **E4** breakeven: R246's exit, and once the option has traded 15% above the fill the stop moves to the fill from the
  next minute.
- **E5** size: 2 lots when the score is at or above the 97.5th percentile of the training scores, else 1.
- **E6** up to 5 trades a day instead of 3 (re-walked).
- **E7** a day stop: no new trade once the day's closed trades have lost Rs 3,000 or more (re-walked).
For E1 - E4 the pick list is R246's (the one-open-trade rule is not re-walked for the longer holds; stated).

A candidate counts as an enhancement only if ALL hold: it nets more than R246 in each walk-forward year 2024, 2025, 2026
and in at least 5 of the 6 leave-one-year-out years; its max drawdown over 2024-26 is not more than 1.25x R246's; and
the day sign-flip p of (candidate - R246) over 2024-26 gives Benjamini-Hochberg q < 0.10 across the seven. Otherwise
R246 stays as it is. A fail is a fail; no second round.
