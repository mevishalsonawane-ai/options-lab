# R230: all LuxAlgo items at once in a neural network (pre-registration)

Written 14 Dec 2026, before any R230 model was fitted and before any R230 option price was read. Research only: nothing in
the app changes.

Boss asked (14 Dec 2026, after R229): "Try combination of all at once, add all indicator togather in neuro network, find
the best results".

## What was done before this file was committed

- R229 (committed 45aa528f) priced each of its 306 LuxAlgo items alone; nothing passed. Its results are known to me.
- The R230 feature cube was built from R229's 306 causal item functions on the INDEX only (`r230feat.py build`): no option
  price, no model fit, and no feature-vs-label statistic was looked at.
- Tests: `test_r230.py` (8 pass: hand-made feature, label, embargo and entry checks; every item's feature scrambled on
  synthetic sessions). One network was timed on random synthetic data (speed only).

## Signal source

The index. The inputs are the 306 R229 items' own index signals; the target is the index's direction; the option is bought
ATM (CE for a predicted rise, PE for a fall). No option price is an input.

## Inputs (one row per index per 5-minute decision bar, 09:30 - 14:30 decisions: 61 a day)

- For each of the 306 items: side x exp(-age / 15 minutes) of its latest entry decided at or before the bar on the same day
  (0 if none yet today). R229's functions are causal (R229's scrambles), so a row reads only minutes up to its bar.
- Time of day and the index (NIFTY 0 / SENSEX 1). 308 inputs; standardised on the training rows only.

## Target (training only)

The index's return from the bar's close to the close h minutes later (h = 15 or 30; capped at 15:14), as 3 classes:
up (> +x), down (< -x), flat, with x = 0.07% (h 15) and 0.10% (h 30).

## Models (the "neural network" and two baselines)

- `mlp64`: a neural network, one hidden layer of 64 (ReLU, Adam, L2 1e-3, batch 512, early stopping on a 10% validation
  split of the TRAINING rows, at most 100 epochs); an average of 3 seeds.
- `mlp128x64`: two hidden layers (128, 64), the same settings, 3 seeds.
- `logreg`: a multinomial logistic regression (C 1), the linear baseline: does the network add anything?
- `vote`: no learning: the plain sum of the 306 item features.
- The model's call: edge = P(up) - P(down) (vote: the sum). Trade only when |edge| >= the q-quantile of |edge| on that
  model's own TRAINING rows (q = 0.90 / 0.95 / 0.98): CE if edge > 0, PE if < 0.

## Walk-forward (no row of a test year is ever seen in training)

- Test years 2022, 2023, 2024, 2025, 2026 (to 13 Nov). For each, the model is trained on every row of both indices on
  days up to 5 trading days before 1 Jan of that year (embargo; every label ends the same day), and predicts that year
  only. 2021 (Aug - Dec) is training data only and is never traded.
- Thresholds come from the training rows of the same fit.

## Account rules and exits (R218 / R229, fixed)

1 lot; NIFTY and SENSEX options (SENSEX only from 15 May 2023); one position at a time; at most 2 trades a day; no new
entry after -Rs 2,000 realised (2x); no expiry-day entry; fills at the next minute's open; square-off 15:15. Exits:
premium stop -20 / -30 / -40 % x target +30 / +60 % / none, plus a time exit h minutes after the fill (the target's
horizon). Costs: 2x = R186 SLIP2 (primary), 1x = SLIP1, dated Zerodha charges.

## The variants (every one counted in BH)

- `R230-NN`: model (logreg, mlp64, mlp128x64) x h (15, 30) x q (0.90, 0.95, 0.98) x 9 exits = 162.
- `R230-VOTE`: h x q x 9 exits = 54.
- 216 variants in one BH pass (`len(variants()) == 216` is asserted). They are reported beside R229's 2,754 single-item
  variants; R229's BH was its own.

## The rank, top 10 and the pass bar

Rank by (1) out-of-sample years profitable at 2x (2022 - 2026, of 5), (2) BH q, (3) 2x net. The top 10 get the tests.
All must hold:
1. Profit in every out-of-sample year 2022 - 2026 at 2x (2021 is training only, so it cannot be traded).
2. Walk-forward pick: per family (R230-NN, R230-VOTE), each year 2023 - 2026 traded by the variant best on the earlier
   out-of-sample years (R220's `walk_forward`, 5-day embargo, >= 30 trades; 2022 has no earlier out-of-sample year); every
   block must make money.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples).
4. Sign-flip p < 0.05 and random-entry twin p < 0.05 (R220's twins, 200 sets).
5. BH q < 0.10 over the 216.
6. Neighbours profitable: every variant one step away on one axis (model capacity, h, q, stop, target) makes money at 2x.
7. Look-ahead clean: every item's feature on real 30-session slices with everything after a random cut (index minutes,
   lake context, ATM volume) replaced by noise changes no feature at or before the cut (`feature_lookahead`), plus
   `test_r230.py` and R229's scrambles; the training cut asserted before each test year.
8. Costs: 1x and 2x net both positive.

Survivorship n/a (index options). A fail is reported as a fail; nothing is re-tuned after the run.

## What has been read (honest)

2021 - 2026 has been read by R218 - R229 for other rules, and R229's single items on exactly these years. The walk-forward
keeps each model blind to its own test year, but the choice of the items (R229's catalogue) and of this design was made
after R229's results were seen; a pass here would still be only a candidate for a paper arm or a shadow switch.

## Outputs

`results/`: all_variants.csv.gz, top10.json, summary.json, walk_forward.json (no raw data);
`research/experiments/entries/r230-lux-nn.yaml`; `visual/r230.html` (built by `visual/r230html.py`).
