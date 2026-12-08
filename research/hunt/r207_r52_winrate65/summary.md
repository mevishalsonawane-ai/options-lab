# R207: R52 "Open outside value" at 65%+ win rate, 20 Nov 2024 - 13 Nov 2026

Written 1 Dec 2026 for Boss and re-run the same day after a code review (Amendment C). Research only: nothing in the app
changes. The plan is `PREREG.md`: Amendments A and B were written before any number, and Amendment C lists the review's
seven fixes. The numbers are in `results/search.json`, every variant is in `registry.csv`, and the first run is kept as
`registry_v1.csv` (superseded).

**Test blocks:** T1 = Apr - Dec 2025 (387 trades), T2 = Jan - Jun 2026 (304), T3 = Jul - 13 Nov 2026 (168). All money is at
2x cost.

**The goal:** a win rate of 65% or more and a profit in every block. For 2 lots, each lot must reach 65% on its own.

## What the review changed
1. **Targets:** a target fills only when the price trades at least one tick through it, at the target less exit slippage.
2. **2-lot trades:** each lot is judged on its own, and the goal reads the lower lot's win rate.
3. **Ranking:** rows are ranked by net per lot. q comes from a paired day test against R52 today at the same lots.
4. **No in-sample picking:** the rules, pairs and trade shapes carried into B / C / D are chosen per block on training rows
   only.
5. **Neighbours:** every B / C / D row must pass the neighbour check of the trade shape it builds on.
6. **Learned filters must filter:** the threshold starts at the 10% quantile, and a learned row keeping more than 95% of a
   block is labelled "no filtering".
7. **2-lot slippage:** the entry slippage of a 2-lot buy is read for its full size.

## Results after the fixes
- **2,273 variants tried.** 707 reach 65% in every block, and 216 of those also make money in every block. All 216 are
  1-lot shapes.
- **No 2-lot version meets the goal.** The trailed second lot wins only 61 - 69%.
- **No finalist.** The best paired test against R52 today gives p 0.005, which becomes q 0.996 once all 2,273 variants are
  counted.
- **R52 today:** 859 trades, 42.7% won, +Rs 97,244, max DD Rs 41,888.

| Version | T1 | T2 | T3 | Total | Max DD |
|---|---|---|---|---|---|
| Best 1 lot meeting the goal: step lock (+Rs 1,500 locks +Rs 1,000, steps Rs 500), target Rs 3,000, -30% stop, 60 min | 69.5% / +1.07 lakh | 65.1% / +72k | 69.1% / +81k | +Rs 2.61 lakh | Rs 50.4k (above today's; neighbours fail) |
| Earlier 1-lot step lock (+Rs 1,000 locks +Rs 500), target Rs 1,500, -30%, 30 min | 70.3% / +74k | 68.1% / +26k | 72.6% / +60k | +Rs 1.60 lakh | Rs 34.8k (neighbours pass) |
| Closest 2-lot version, ATM: lot 1 at +Rs 1,500, lot 2 trails 10% after +10%, no stop, 60 min (misses the goal) | lot 1 67.0% / lot 2 62.0% | 65.1% / 60.6% | 67.7% / 68.9% | +Rs 4.55 lakh (Rs 2.28 lakh a lot) | Rs 77.3k |

The earlier 2-lot finalists all fail now. Their second lot wins 57 - 70%, and the first one's logistic filter had been
keeping nearly every trade.

## Luck tests (for information)
- **R52's direction beats random entries:** twin p 0.005.
- **The best 1-lot row:** sign-flip p 0.002; a losing year in 1.2% of resamples; the Rs 1.6 lakh floor on a Rs 2 lakh start
  is hit in 7.7% of resamples.
- **R52 today:** a losing year in 20% of resamples; the floor is hit in 30.5%.
- **What is not shown:** that the new exits beat today's exit by more than luck once all variants are counted.

## Why this is not proven
- The trade shapes are chosen on the same window.
- When chosen on training rows only, the best shape changes in every block, so the choice is unstable.
- The learned filters have no skill (AUC 0.47 - 0.58).
- No locked data is left. The only clean test is a logged-only shadow on new days.

## Sturdiest choice
The earlier 1-lot step lock (+Rs 1,000 locks +Rs 500, target Rs 1,500, -30% stop, 30 minutes):
- about 70% wins in every block;
- its neighbours also work;
- its drawdown is smaller than today's.

It fails only the multiple-testing bar (paired p 0.23).
