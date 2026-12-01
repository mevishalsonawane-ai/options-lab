# R207: R52 "Open outside value" at 65%+ win rate, 20 Nov 2024 - 13 Nov 2026

Written 1 Dec 2026 for Boss. Research only: nothing in the app changes. The plan is `PREREG.md`, with Amendments A and B
written before any number; Amendment B is Boss's window. The numbers are in `results/search.json`, and every variant is in
`registry.csv`.

**Test blocks:** T1 = Apr - Dec 2025 (387 trades), T2 = Jan - Jun 2026 (304), T3 = Jul - 13 Nov 2026 (168). All money is at
2x cost.

**The goal:** a win rate of 65% or more and a profit in every block.

- **2,265 variants tried.** 958 reach 65% in every block. 445 of those also make money in every block. 513 reach 65% but
  lose money in at least one block; their small targets and wide stops risk far more than they win.
- **R52 today** (the app's exit, 1 lot): 859 trades, 42.7% won, +Rs 97,244, max DD Rs 41,888.
- **The plain 60-minute hold, no stop:** 53-56% won, +Rs 3.60 lakh. Most of the gain comes from not stopping out early.

## The best versions

| Version | T1 | T2 | T3 | Total | Max DD |
|---|---|---|---|---|---|
| 2 lots: lot 1 sells at +Rs 750, lot 2 trails 10% once +10%, no stop, 60 min; skip when an opposite signal is present | 76.0% / +1.89 lakh | 68.0% / +1.38 lakh | 78.0% / +1.66 lakh | +Rs 4.92 lakh | Rs 60.5k |
| Same, lot 1 at +Rs 1,000; not Tuesday | 74.3% / +1.91 lakh | 66.5% / +1.33 lakh | 75.7% / +1.53 lakh | +Rs 4.77 lakh | Rs 65.5k |
| 1 lot, step lock (+Rs 1,000 locks +Rs 500), target Rs 1,500, -30% stop, 30 min | 70.3% | 68.1% | 72.6% | +Rs 1.67 lakh | Rs 34.4k |

**The luck tests pass.** Against 200 random entries with the same trade shape, R52's direction wins clearly (twin p 0.005).
The random entries win about 62% too, because of the shape, but they lose money. Sign-flip p is 0.001 - 0.002.

## Why this is not yet proven
- **The trade shape and the rules were chosen on this same window.** Only the learned parts were trained before each block.
- **The learned models had no skill** (AUC 0.44 - 0.51). Their part in finalist 1 is noise.
- **The 2-lot setups fail their own neighbour check.** With a looser trail, T2's win rate falls to about 62%.
- **They break even at about 62 - 64% wins.** They sit only a few points above it: average wins are about 0.55 - 0.6 of
  the average loss.
- **The edge depends on the period.** Before Boss's window, the 60-minute hold behind it lost money in 2023 (-Rs 14.8k)
  and 2024 (-Rs 83.9k) (R206's registry).
- **No locked data is left.** 2026 had already been read. The only clean test now is a logged-only shadow on new days.
- **The Rs 1.6 lakh floor:** on a Rs 2 lakh start, the 2-lot finalists still hit it in 16 - 19% of Monte Carlo
  resamples.

## Sturdier choice
The 1-lot step locks: 31 pass the whole rule on their own grid. An example is the step-lock row in the table above: about
70% wins in every block, +Rs 1.67 lakh, and a smaller drawdown than today's R52.
