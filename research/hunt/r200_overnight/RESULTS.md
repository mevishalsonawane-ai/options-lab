# R200 overnight results: R72, R51 and Liquidity with learned scores

For Boss, 30 Nov 2026 (searched 03:35 - 04:50 IST, locked holdout read 04:49 IST). Research only: nothing in the app changed.
Signals are read on the index, and only the option is bought.

## How it was done (rules fixed before starting: PREREG.md)
- **Data:** every raw signal, Aug 2021 - 13 Nov 2026.
  - R72: 16,523 signals.
  - R51 Donchian 20: 41,163, a new dataset built tonight.
  - Liquidity: 3,937 across its 10 books.
- **Search:** only on data up to Dec 2025. Each test year (2023, 2024, 2025) was scored by a model trained only on earlier
  years.
- **Variants:** 1,641 registry rows were logged, failures included.
  - R72: 677.
  - R51: 493.
  - Liquidity: 471 (252 variants).
  - They cover logistic regression, boosted trees, the neural network (ResMLP) and ensembles, with many labels (15 / 30 / 60
    minutes, barriers, "did the exit make money", "which exit wins"), new causal features, and uses (lot size, skip, exit
    choice, ITM vs ATM, delayed entry).
- **The use being tested:** 2 lots normally, 1 lot on the weakest third of signals. This only lowers risk.
- **Comparison:** every signal at the same average lots. All money is at **double costs**.
- **Locked test:** the 3 finalists per arm, picked by a fixed rule, were tested **once** on Jan - 13 Nov 2026, with nothing
  tuned.

## Results on the locked 2026 data

| Arm | Finalist | Gain vs taking every signal | Day t | Drawdown | Verdict |
|---|---|---|---|---|---|
| R72 | #1 neural-net ensemble (barrier + 15-min labels, break counts) | +Rs 2,20,881 | 3.27 | Rs 4.47 lakh vs 5.53 | **PASS** |
| R72 | #3 neural-net ensemble (2 labels) | +Rs 2,08,024 | 2.96 | Rs 4.57 lakh vs 5.40 | **PASS** |
| R72 | #2 single neural net | +Rs 1,02,382 | 1.26 | | fail |
| Liquidity | #3 logistic on "app exit made money" | +Rs 46,400 | 2.34 | Rs 1.54 lakh vs 1.56 | **PASS (borderline)** |
| Liquidity | #1, #2 (same idea) | +Rs 38,825 / +Rs 53,857 | 1.88 / 1.92 | slightly worse | fail |
| R51 | #1, #2 boosted trees | -Rs 76,929 / -Rs 1,53,857 | -0.74 | worse | fail |
| R51 | #3 ensemble | +Rs 2,03,285 | 1.98 | better | fail (t 0.02 short) |

**The same scores under the app's real exits** (shown for information, not part of the pass bar):

| Arm | Gain vs every signal | Day t |
|---|---|---|
| R72 #1 / #2 / #3 | +Rs 1.67 / 1.63 / 1.31 lakh | 2.94 / 3.40 / 2.49 |
| Liquidity #3 | +Rs 43,245 | 2.33 |
| R51 #1 / #3 | -Rs 1.45 lakh / +Rs 22,933 | -2.11 / 0.34 |

## What this means
- **R72: the clearest result.** A neural-network ensemble that cuts its weakest third of breaks to 1 lot held up on 2026. It
  added about Rs 2 lakh with about Rs 1 lakh less drawdown, and stayed ahead under the app's own exits (t 2.5 - 2.9).
  - The inputs that mattered: how many breaks have already happened today, and the time since the last break.
- **Liquidity: a borderline pass.** It comes from one idea, scoring "would the app's exit make money", and only one of its
  three versions passed.
- **R51: failed.** Its score did not hold on 2026.

## Caveats
- **The R72 pass is under a fixed 15-minute hold, not the app's exit.** The plan says such a pass first needs that exit, or
  this sizing under the app's exit, checked in its own study. Under the app's exit it also looks good (t 2.5 - 2.9).
- **The only fully unseen days are 1 - 13 Nov 2026** (10 days), and the gains there are mixed or tiny: R72 #1 +Rs 6.5k, #3
  -Rs 7.0k. My earlier R199 study had already read 2026 for this family of models.
- **The search adapted to what it saw,** so its significance numbers are optimistic. The locked test is the honest number, and
  R72's 2 passes and Liquidity's 1 are really 2 independent ideas.
- **The money is a sum over overlapping raw signals, a ranking test, not an account.** Raw R72 and R51 signals lose money at
  double costs; the score loses less.

## Recommended next steps (your choice)
1. Build **R72's score as a logged-only shadow switch, off by default**. It logs "would have sized 1 lot" on live days and
   changes nothing, which gives truly new data.
2. Run **a study of R72's sizing under the app's own exit, on the app's own walk** (one trade per side, caps, R151 picker),
   before the switch could ever act.
3. Liquidity: shadow only, as a second candidate. R51: no.

Files: `r72/`, `liq/` and `r51/` (each has registry.csv, finalists.json and summary.md), `holdout/results.json`, and
`PREREG.md`.
