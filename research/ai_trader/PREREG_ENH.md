# R246 pre-registration: the enhanced selector - one fixed rule, tested forward and on never-tested years (paper research)

*Written 10 Dec 2026 before any number of this study, after R235 - R245. Boss: "Can we enhance it more". Seen before
writing (stated): in five earlier runs the top-5% cell was positive in 18 of 20 year-cells, although the pre-set
walk-forward rule often chose another cell. That observation is post-hoc; this study fixes ONE rule in advance and adds
the only fresh evidence the data can give: 2021 and 2022, which every earlier run used for training only.*

## One design, no cells
- Proposers: R236's 15 plus **R52** (open outside value, 09:20; R242's rebuild) = 16. Same pricing as R235 (1-ITM,
  -15% / +30% / 30 minutes, 1 lot, r220sim, dated charges).
- Inputs: everything in R245 (market state, flow proxies, zones / pivots, the indicator library, gamma, OI walls, max
  pain, trend lines).
- Score: the average of two percentiles, each measured against the model's own training scores:
  (a) P(2x net > 0) from 3 LightGBM classifiers (R230's settings, seeds 1-3, averaged);
  (b) expected 2x net from 3 LightGBM regressors (same settings, Huber loss, the net clipped to +-Rs 5,000, seeds 1-3).
- Rule: take a proposal whose score is at or above the 95th percentile of the training scores; one open trade per
  index; at most 3 a day. Nothing else is varied.

## Tests
1. **Walk-forward** (as R235): 2023, 2024, 2025, 2026 each scored by models trained on earlier sessions only (5-session
   embargo). These years were read by earlier runs (stated).
2. **Leave-one-year-out** for every year 2021 - 2026: the year is scored by models trained on all other years, with a
   5-session embargo on both sides. This is not a forward test (the models see later years); its value is that **2021
   and 2022 have never been test years** in any earlier run.

## Pass bar (all, 2x)
Walk-forward: 2024, 2025 and 2026 each net > 0; day sign-flip p < 0.05 over 2024-26; random-pick twins p < 0.05 (the same
number of trades each day from that day's proposals); Monte Carlo chance of a Rs 50,000 account touching Rs 25,000
under 10%; BH q < 0.10 over 19 cells (R235 - R245's 18 and this one). And leave-one-year-out: 2021 and 2022 each net > 0.
Reported: trades a day, win rate, drawdown, each proposer's share, and each year both ways. A fail is a fail; no re-tuning.
If it passes, the only thing proposed is a paper-only arm (Boss's choice); nothing live.
