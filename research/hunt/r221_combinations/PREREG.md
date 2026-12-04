# R221: combinations of all the online strategies (pre-registration)

Written 4 Dec 2026, before any R221 combination was priced or any R221 profit or loss was computed. Research only:
nothing in the app changes.

Boss asked, after R220 rejected all 2,196 variants of R219's 109 strategies one by one: "Now try combination of all
strategies togather". R221 tests five pre-registered ways of combining them. Every variant below is counted in one
Benjamini-Hochberg pass (538 variants).

What was done before this file was committed:
- the code (`r221comb.py`: votes, entries, features, selection; `r221study.py`: the runner; `test_r221.py`: tests);
- `r221rebuild.py` re-ran R220's own code to rebuild R220's per-trade records (its 2,196 variants, standalone), checked
  equal to R220's published rows (trades and 2x net). These are R220 numbers already published in R220's results; no R221
  combination was priced.
- The signal code was run on the index only to count R220 setting-0 entries (no option price read).

## Signal source

The index, as in R220. Every vote is an entry signal of an R220 strategy (`r220sig.STRATS`), computed on the NIFTY / SENSEX
index minutes (and bars built from them), with the lake context (India VIX, the chain's OI, the ATM option's volume) only
as R220's filters around index signals. The combination decides on the index; the option is bought ATM at the decision
minute (CE for up, PE for down). No rule reads an option's own price chart. Family D's label is the option trade's 2x
net (an outcome on the training days only, never a feature).

## What has already been read (honest)

- The span is 2 Aug 2021 - 13 Nov 2026, the same as R218 and R220. There is no untouched holdout:
  - R218 read 2021-24 and its 2026 holdout (4 Dec 2026);
  - R220 priced every one of its 2,196 variants over the whole span, and I have read its results (nothing passed; the
    best single variants, e.g. S022 Camarilla H4 / L4 and S105 volume breakout, are known).
- Defences:
  - Families A and B use ONE fixed setting per strategy: R220's setting 0 (every parameter at the first value of R219's
    trimmed grid; a parameter missing from it at the first value of the full grid). This is the catalogue's first listed
    setting, NOT the best R220 setting, so A and B do not use R220's results to choose their members.
  - Families C, D and E choose only on walk-forward training days (strictly before each test block, 5 trading days'
    embargo). This is the main defence. The code asserts that no training row is on or after the cut, and a test plants a
    huge profit in the test block and checks the selection does not change.
  - Every variant is reported and counted in BH; nothing is chosen by eye.
- A pass would be a candidate for a paper arm or a shadow switch, never for live use on its own.

## The vote pool

- 104 strategies: R220's 109 testable strategies less S096, S101, S102, S103 (expiry-day-only rules) and S104 (BTST,
  overnight). Each votes with its R220 setting 0 entries.
- Categories (R219's field): 15 remain (expiry is removed with S101 - S104).
- A strategy's vote at minute t of a day: the side (+1 CE / -1 PE) of its most recent entry decided in the last w minutes
  of the same day (decision rows t - w + 1 .. t); 0 if none. Two entries in the same minute with both sides: 0.
- up(t) / dn(t): the number of strategies whose vote is +1 / -1.

## Common trading rules (every family; R218 / R220's account rules)

- 1 lot; NIFTY and SENSEX index options (SENSEX on BFO, options from 15 May 2023); dated lot sizes.
- The ATM option at the decision minute (strike nearest the index close), filled at the next minute's open (within 3
  minutes, else no trade). Fills, slippage and charges as R220 (`r220sim`): 2x = R186 SLIP2 (primary), 1x = SLIP1.
- One position at a time across both indices; at most 2 trades a day; no new entry once the day's realised 2x net is
  -Rs 2,000 or worse (`r218sim.walk`).
- No entry decided after 14:30 or before 09:20; no entry on that index's expiry day; square-off at 15:15's open.
- Exits: the premium stop and target only (no index exit) for A, B, C-vote and D. C-portfolio and E keep each member
  variant's own R220 exits (premium stop / target and its own index exit), exactly as R220 priced them.
- Candidates are the minutes where a rule first becomes true (the rising edge, per side); the walk takes them in time
  order (NIFTY before SENSEX in a minute).

## Family A: vote (378 variants)

- A-raw: CE when up(t) >= k and dn(t) <= m; PE when dn(t) >= k and up(t) <= m.
  - k in (3, 5, 8, 12, 20); w in (1, 5, 15) minutes; m in (0, 2). = 30 settings.
- A-bal (category-balanced, one vote per category): a category votes +1 when at least one of its strategies votes +1
  and none votes -1 (mirror for -1). CE when at least k categories vote +1 and none votes -1 (mirror PE).
  - k in (2, 3, 4, 6); w in (1, 5, 15). = 12 settings.
- x the R220 exit grid: stop -20 / -30 / -40 % x target +30 / +60 % / none = 9. 42 x 9 = 378.

## Family B: category consensus (108 variants)

- Three groups (fixed here):
  - T trend: trend-indicator (20 strategies);
  - O oscillator: oscillator + momentum-volume (12);
  - L level / price action: pivot-level + price-action + opening-range + smc-ict + vwap + gap (47).
  - Not in B: volatility, combo, option-chain, vix, calendar, time-of-day.
- A group votes +1 when at least g of its strategies vote +1 and more of them vote +1 than -1 (mirror -1).
- Rules: "2of3" (at least 2 groups +1, none -1; mirror) and "3of3" (all three +1; mirror).
- rule (2of3, 3of3) x w (5, 15, 30) x g (1, 2) = 12 settings x 9 exits = 108.

## Walk-forward blocks (C, D, E, and the walk-forward test for A, B)

- Blocks: calendar years 2022, 2023, 2024, 2025, 2026 (to 13 Nov). Training for block Y: every calendar day before the
  cut = the 5th-last trading day before 1 Jan Y (expanding window, 5 trading days' embargo; R220's rule).
- C, D and E trade only the blocks: they have no 2021 trades. Their "every calendar year" is 2022 - 2026 (5 years).

## Family C: walk-forward-selected ensembles (40 variants)

- Pool: R220's variants (rebuilt per-trade records) of the 104 pool strategies.
- Selection for block Y: variants with >= 30 trades and a positive 2x net on the training days, ranked by training 2x net
  (ties: fewer trades first), at most one variant per strategy; the top N.
- N in (3, 5, 10, 20).
- C-port (4 variants): each selected variant's candidates (its own R220 entries and exits) are traded together on block Y
  under the account walk; in the same minute the better-ranked variant comes first.
- C-vote (36 variants): the selected variants' signal settings vote (their entries, last w = 15 minutes, as above): CE
  when at least k = max(2, ceil(N / 4)) of the N vote +1 and none -1 (mirror PE); x the 9 exits.
- If fewer than N qualify, the ones that do are used; if none, the block has no trade.

## Family D: learned combination (6 variants)

- Rows: each decision minute t in 09:24, 09:29, ..., 14:29 (5-minute bar closes, 62 a day) on every
  non-expiry day with options, for each index, for each side s (CE +1, PE -1).
- Features at t (all read at or before t; the side's features signed by s):
  - each of the 104 strategies' vote x s (last 15 minutes);
  - agreement counts: the votes with s and against s for w = 1, 5, 15; the category-balanced counts with / against (w 15);
  - time of day; the day's move so far (close / day open - 1) x s; the gap (day open / previous close - 1) x s;
    the last 30 minutes' return x s; ATR (the mean 1-minute high - low over the last 30 minutes / close);
    the index (SENSEX flag); the side.
- Label: the ATM buy on side s decided at t, under the variant's fixed exit, makes money at 2x (net > 0).
- Models: logistic regression (standardised, L2, C = 1) and a small gradient-boosting model
  (HistGradientBoostingClassifier: depth 3, 200 iterations, learning rate 0.05, seed 221).
- For block Y: the model is fitted on the first 80% of the training days; the threshold is chosen on the last 20%
  (validation) as the one of the validation probabilities' quantiles (0.90, 0.95, 0.98, 0.99, 0.995) with the best
  walked 2x net there (>= 20 trades and > 0; else the block has no trade). That model and threshold trade block Y:
  a candidate is a (minute, index) whose better side has probability above the threshold (the better side is bought).
- Exits (both label and trading): (stop -30%, target +60%), (stop -30%, none), (stop -20%, target +30%).
- 2 models x 3 exits = 6 variants.

## Family E: portfolio of uncorrelated variants (6 variants)

- Pool and qualification as C (>= 30 training trades, training 2x net > 0, one per strategy), ranked by training net.
- Greedy: take the best; add the next only if the Pearson correlation of its training day P&L (calendar days with
  options; no-trade days 0) with every one already taken is at most cap (absolute value).
- N in (3, 5, 10) x cap in (0.1, 0.3) = 6. Traded as C-port.

## Total: 378 + 108 + 40 + 6 + 6 = 538 variants, one BH pass.

## What is reported for every variant (`results/all_variants.csv.gz`)

- Trades, win rate, net at 1x and 2x, net and trades per calendar year (2x), years profitable, worst trade, worst month,
  max drawdown, NIFTY / SENSEX split.
- Ruin: `robust.mc_days` on the day P&L over every calendar day with options in the variant's span (A, B: Aug 2021 on;
  C, D, E: 2022 on), Rs 50,000 start, touching Rs 25,000; 1,000 resamples (10,000 for the top 10 and each family's best).
- Sign-flip p on the day P&L (10,000 flips; 200,000 when below 0.002) and one BH pass over the 538.

## The rank, the top 10 and each family's best

- Rank: share of eligible years profitable at 2x (A, B: 6 years; C, D, E: 5) descending, then BH q, then 2x net.
- The top 10 and the best of each family (A-raw, A-bal, B, C-port, C-vote, D, E) by the same rank get the full tests.

## The pass bar (R218 / R220's, all must hold, at 2x unless said)

1. Profit in every eligible calendar year at 2x (a year with no trade is not a profit).
2. Walk-forward profit in every block 2022 - 2026:
   - A, B: per sub-family (A-raw, A-bal, B), the variant with the best 2x net before the cut (>= 30 trades) is scored on
     the block; every block must make money;
   - C, D, E: they are walk-forward by construction; every block's 2x net must be positive.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples).
4. Sign-flip p < 0.05 AND random-entry twin p < 0.05. Twins: 200 sets; each real trade replaced by one on the same day
   and index with a random decision minute in 09:20 - 14:30, a random side, ATM, the trade's own premium stop / target,
   the square-off (no index exit), 2x.
5. BH q < 0.10 over all 538.
6. Neighbours profitable at 2x (one step on one axis): A-raw (k, w, m, stop, target), A-bal (k, w, stop, target),
   B (rule, w, g, stop, target), C-vote (N, stop, target), C-port (N), E (N, cap), D (model, exit).
7. Look-ahead clean: scramble guard (every index minute and the lake context after a random cut replaced by noise) on
   real data for every family's entries (A, B, C-vote: the combined entries; D: the features) - no decision at or before
   the cut may change; C, E: the selection never reads a row on or after the cut (asserted and tested).
8. Costs: 1x and 2x both positive.

Survivorship: not applicable (index options). Paper / forward: only if something passes.

## Known limits (stated now)

- SENSEX options only from 15 May 2023; SENSEX chain OI only on 640 days (the OI strategies vote mostly on NIFTY).
- Many R220 strategies take one entry a day, so their votes are sparse; high k may give few or no trades. Kept, counted.
- R220's per-trade records are standalone (each variant walked alone); C and E select on them, then trade the selected
  variants' candidates together under one walk.
