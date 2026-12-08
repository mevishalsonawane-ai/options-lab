# R201: does option writing beat buying on R72, R51 and Liquidity 15+5?

Written 30 Nov 2026 for Boss. Research only: nothing in the app changes. The plan is `PREREG.md`, with Amendment A written
before any trade was priced. Signal source: the index, the same for every structure. 2026 was read once
(`HOLDOUT_READ` 2026-11-30T07:24:50Z).

## Verdict: 0 of 27 comparisons pass. Keep buying.

What was compared, on the same signals:
- **S0:** buy the ATM option (today's app).
- **S1:** sell the opposite ATM option.
- **S2:** a credit spread (sell ATM, buy 2 strikes further out).
- **S3:** a debit spread (buy ATM, sell 2 strikes further out).

Each structure was run with three exits: 30 minutes, 60 minutes, and to the square-off. The account walk holds one position
per arm, 1 lot, at 2x half-spread, with dated charges on every leg (sell-side STT included). Stops fill at the next minute's
open, so gaps hurt.

| Arm (2021-2025) | Buy S0, net | Sell-opposite S1, net | Credit spread S2 | Debit spread S3 |
|---|---|---|---|---|
| R72 (E30 / E60 / EOD) | -2.30 / -2.47 / -1.52 lakh | -1.18 / -0.86 / **+0.32** lakh | -3.26 / -3.11 / -1.54 lakh | -3.59 / -3.35 / -1.77 lakh |
| R51 | -5.88 / -4.41 / -3.87 lakh | -3.20 / -1.56 / -1.12 lakh | -8.63 / -6.01 / -2.17 lakh | -9.47 / -7.08 / -3.15 lakh |
| Liquidity | -0.74 / -0.23 / -0.82 lakh | +0.04 / **+0.78** / -0.15 lakh | -2.66 / -2.23 / -1.65 lakh | -2.70 / -2.37 / -1.70 lakh |

## Reading
- **Buying raw signals loses money** on all three arms. Writing does not fix that.
- **Selling the opposite option (S1) loses less, but it is not an edge.**
  - It made a profit in at most 2 of 5 years, mostly 2025.
  - It ties up about Rs 2.5 lakh of margin a lot, against about Rs 7-9k to buy.
  - Its worst day in rupees is as bad as buying's or worse (R72 EOD -Rs 23.6k against -Rs 16.3k).
  - Its single losses reached Rs 13.7-22k a lot.
  - Gap buy-backs above 1.75x the credit happened up to about 30 times per variant.
  - Its strong-looking statistics come from dividing by a 15-20x larger margin.
- **The spreads are clearly worse.** Two legs double the charges and the spread costs.
- **2026, read once, doesn't rescue writing.** On R72, buying beat every writing structure. S1 beat buying only on R51 EOD and
  Liquidity EOD, and both had already failed the 2021-2025 bar.

The full tables per arm, structure, exit and year are in `results/r201.json`.
