# R200: overnight search for R72 Breadth Donchian, R51 Donchian 20 and Liquidity 15+5 with learned scores (pre-registered 30 Nov 2026, 03:35 IST)

Boss asked for a deep search overnight, until 08:00 IST, using a neural network, many settings and new ideas, with results
at 08:05 IST. A search over many settings will find something that fits the past by luck. These rules exist so that
whatever is reported in the morning is still honest. Research only: nothing in the app changes.

Signal source: the index for every entry rule. Only the option is bought.

## Data and the locked holdout
- **Datasets:** R199's R72 and Liquidity datasets (Aug 2021 - 13 Nov 2026), plus an R51 Donchian 20 dataset built tonight
  the same way (raw breaks, the same causal features and exit-free labels).
- **The search may use only rows dated up to 31 Dec 2025.**
  - Walk-forward: test years 2023, 2024 and 2025, each trained only on earlier rows, with a 5-trading-day embargo.
- **Locked holdout: 1 Jan - 13 Nov 2026.** It is read once, at about 06:45 IST, only for the finalists chosen by the rule
  below. Nothing is tuned after that read.
- **Caveat stated now:** R199 already scored its three fixed models on 2026. Tonight's ideas are new, but the holdout is
  not virgin for this family. The 1 - 13 Nov 2026 slice and the forward shadow are the only fully unseen data.

## What may be tried (a registry row for every variant)
- Models: logistic, boosted trees, the ResMLP and wider or deeper variants, ensembles, and per-index or per-side models.
- Labels:
  - ret15 / ret30 / ret60 > 0, or > a cost-aware threshold;
  - triple-barrier on the option;
  - MFE / MAE regression;
  - "which exit wins" (exit selection).
- Features: R199's, plus new causal ones built tonight (cross-index lead / lag, intraday regime so far, option-chain
  dynamics). Each new feature must pass a look-ahead scramble test.
- Uses:
  - sizing: 2 lots normally, 1 lot on the weakest third;
  - skip;
  - exit choice per trade (choosing among the app's exits, X4, X1, and fixed holds of 15 / 30 / 60 minutes);
  - entry delay.
- Exits for money: the app's exits are primary. Others are allowed but must be named.
- Every variant run, failed or not, is one row in `registry.csv`, with its walk-forward numbers. Nothing is deleted.

## Scoring during the search (2023 - 2025 walk-forward only)
- Per variant: pooled out-of-sample AUC (where a classifier), and money at 2x cost against the matching baseline (every
  candidate at the same average lots, under the same exit). Report net, PF, max DD and day-level t, per year.
- Benjamini-Hochberg is applied across **all** registry rows of the arm at the end of the night, not only the good ones.

## Finalists (fixed now)
At most 3 per arm, chosen at the cut-off (about 06:30 IST) by:
1. BH q <= 0.10 within the arm's registry;
2. beating its baseline in all three walk-forward years;
3. drawdown no worse than the baseline;
4. ranked by the pooled day-level t.

An arm with no variant meeting 1 - 3 has no finalist. That is the result, and it is reported.

## Holdout pass bar (read once)
On 1 Jan - 13 Nov 2026 a finalist passes if:
- it beats its baseline at 2x cost under its named exit;
- the day-level t is >= 2.0;
- its drawdown is no worse than the baseline's.

A pass would only lead to a logged-only shadow switch, off by default, if Boss chooses one. A pass under any exit other
than the app's would first need that exit adopted through its own study.

## Compute
4 CPU cores are shared. Each agent uses at most one core-heavy job at a time.
