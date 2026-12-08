# R205: the live arms through the standard tests

Written 1 Dec 2026 for Boss. The first study under the new rule: every strategy goes through the eight standard tests after
every change (CLAUDE.md, `research/validation/robust.py`, `research/experiments/README.md`). It covers R51, R72 and
Liquidity 15+5 as the app runs them today: R186's engine, the app's exits, 1 lot, 20 Nov 2024 - 13 Nov 2026. Research
only: nothing in the app changes. The numbers are in `results/r205.json`.

| Test | R51 | R72 | Liquidity | All three | Rs 50k, 3 lots, compounding |
|---|---|---|---|---|---|
| Backtest with costs (1x) | +Rs 2,26,092, day t 1.92 | +Rs 3,56,892, t 2.75 | +Rs 2,28,558, t 2.36 | +Rs 8,11,543, t 3.04 | Rs 27.4 lakh |
| 2x costs | not priced on this engine yet | | | | |
| First half / second half (Nov 24 - Dec 25 / 2026) | +51k (t 0.59) / +1.75 lakh (t 2.20) | +1.47 / +2.10 lakh | +1.32 lakh / +97k | +3.30 / +4.81 lakh | |
| Unseen years | not possible: the app engine starts 20 Nov 2024 | | | | |
| Monte Carlo: chance of a loss | 2.6% | 0.25% | 0.47% | 0.06% | 0.01% |
| Monte Carlo: 95% worst drawdown (seen) | Rs 1.36 lakh (86k) | Rs 1.23 lakh (1.01 lakh) | Rs 73k (60k) | Rs 2.22 lakh (1.48 lakh) | Rs 4.61 lakh (3.28 lakh) |
| Chance of falling to Rs 15k | | | | | **48%** |
| Permutation p (sign-flip) | 0.028 | 0.003 | 0.008 | 0.001 | |

## Reading
- **Luck test:** all three arms pass. R51 is the weakest. Its first 13 months were close to flat (t 0.59), and most of its
  profit is in 2026.
- **The drawdown to plan for is larger than the one seen.** In 5% of resampled orders the combined 1-lot drawdown passes
  Rs 2.2 lakh.
- **The Rs 50,000 / 3-lot compounding plan fails the Monte Carlo test.** In about half of the resampled day orders the
  account falls to Rs 15,000 or below at some point. This resampling keeps the 3-lot rupee results even when the account
  is small, so it overstates both the loss and the recovery. Still, it says the start is fragile.
- **Two tests cannot pass yet:**
  - 2x costs on the app engine;
  - unseen years. The app engine's stores only begin 20 Nov 2024, and the picker and exits were chosen on this same span.
  These are the next things to build: R186's stores for 2021 - 2023, then the arms run there once.
