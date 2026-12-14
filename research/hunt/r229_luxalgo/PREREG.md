# R229: backtest of every strategy / indicator in the LuxAlgo Library (pre-registration)

Written 14 Dec 2026, before any R229 option price was read and before any R229 profit or loss was computed. Research
only: nothing in the app changes.

Boss asked (14 Dec 2026): "LuxAlgo Library: The Trading & Technical Analysis Encyclopedia https://share.google/ILl2aizgB06fKyygO
- Go through each and every strategies indicator present the above url, and find the results from the back test".

## What was done before this file was committed

- The link was resolved: `share.google/ILl2aizgB06fKyygO` -> `https://www.luxalgo.com/library/`. The library lists every
  indicator in its own markdown index (`https://www.luxalgo.com/library.md`, 16 families) and serves every page as
  markdown for machine readers; the sitemaps give 857 indicator pages and 801 concept ("encyclopedia") pages. All 1,658
  were fetched (3 at a time, 14 Dec 2026); none was refused. The page text stays outside git.
- 8 agents each catalogued one slice (`parts/catalog_<x>.json`, merged by `r229catalog.py` into `catalog.json` and
  `CATALOG.md`) and coded the testable items (`r229sig_<x>.py`) with tests (`test_r229_<x>.py`,
  `test_r229_lookahead.py`). The lead read and checked their work (below).
- The data stores were rebuilt in this container from the Drive lake exactly as R186 / R211 U / R218 / R220 built them
  (their code imported). Parity: R220's own top variant and two others re-priced on the rebuilt stores equal R220's
  committed `all_variants.csv.gz` to the rupee and the trade (`results/parity_r220.json`). Those are R220's published
  numbers; no R229 item was priced.
- The signals were run on the INDEX only to count entries per item (`r229study.py signals`; no option price read).
- Nothing else. No R229 variant has been priced.

## Signal source

The index. Every entry is computed on the NIFTY or SENSEX index's 1-minute bars, or bars of tf minutes built from them
(starting 09:15, never spanning two sessions), with every indicator on one continuous series per index (causal). The
option is then bought ATM at the decision minute: CE for an up signal, PE for a down signal. Context around an index
signal, only where an item needs it and says so (`testable: proxy`):
- VWAP -> R220's TWAP proxy (the index has no volume);
- a volume weight or filter -> the ATM option's CE + PE volume (R220's S105 proxy);
- India VIX minutes and the NIFTY weekly chain's OI from the Dhan lake (R220's extras).
No rule reads an option's own price chart. Stops and targets are on the bought option's premium (CLAUDE.md allows this),
plus each item's own index exit where its page has one.

## Data (outside git)

As R220 (its PREREG "Data"): R218's cubes rebuilt here (`~/.cache/iraalgo/r218/`): NIFTY and SENSEX index minutes
2 Aug 2021 - 13 Nov 2026, option minutes of the nearest weekly series (NIFTY every day; SENSEX only from 15 May 2023),
the stores' expiry flags; R220's lake extras (`~/.cache/iraalgo/r220/`). 1,308 calendar days with options.

## The span, and what has already been read (honest)

- The test is the whole span, 2 Aug 2021 - 13 Nov 2026, for every variant. There is no untouched holdout:
  - R218 read 2021-24 and its 2026 holdout on 4 Dec 2026; R219 - R228 (and R186 - R217 before them) read these years
    for other rules, and R220 priced 109 online strategies on exactly this span and these costs, with nothing passing.
  - I have seen R220's results (its best per strategy) and R228's. The LuxAlgo rules were coded from the pages and
    their own defaults, not from any result; items whose rule equals an R220 strategy are marked and priced again at
    LuxAlgo's defaults (R220's code reused).
- Because nothing is held out, nothing is chosen by eye: every item is priced at its page defaults, every variant is
  reported, BH runs over all of them, and the pass bar needs profit in every calendar year.
- A "pass" here would only be a candidate for a paper arm or a shadow switch (off by default), never for live use.

## Account rules (every variant; R218's, fixed)

- 1 lot; NIFTY and SENSEX index options only (SENSEX on BFO); dated lot sizes (R218 `r218data.LOTS`).
- One open position at a time across both indices; at most 2 trades a day; no new entry once the day's realised net (2x)
  is -Rs 2,000 or worse. R218's `r218sim.walk` on the 2x prices; 1x prices the same trades.
- Intraday MIS: square-off at the open of 15:15. Decisions 09:30 - 14:30 (an item's session-anchored rule may decide
  from earlier, never later than 14:30). No entry on that index's expiry day. No exceptions in R229.
- Fills: the next minute's open after the decision, within 3 minutes, else no trade. Slippage and charges R218 / R206:
  2x = R186 SLIP2 (primary), 1x = SLIP1; dated Zerodha charges (BSE rates for SENSEX).

## Exits (R218 / R220's trimmed block)

- Premium stop -20 / -30 / -40 % of the fill; premium target +30 / +60 % or none; = 9 exits per signal setting; ATM.
- Plus the item's own index exit where its page has one (the opposite signal, a flip of its line or state, its own
  stop / target level on the index): the option is sold at the NEXT minute's open.
- Then the square-off at 15:15. The first exit hit wins.

## The variants (every one counted in BH)

- Each priced item at its page's DEFAULT settings on tf = 5-minute bars (a session-anchored rule keeps its own clock),
  x 9 exits. `r229study.variants()`; `len == 9 x items <= 3,000` is asserted.
- Why one setting per item: the library has more testable items than 3,000 / 9 / 2. Each item's small grid (`grid`:
  tf 3 / 5 / 15 and at most one main parameter, about half / default / double, or the page's documented alternatives)
  is written in `catalog.json` now and used for the neighbour test of the top 10 (below). Those neighbour variants are
  priced only then and every one is added to a SECOND BH pass with all the base variants (R228's method).
- Over the cap: a slice with more than 41 testable items priced the 41 whose page states the most explicit mechanical
  entry (decided from the page text only, before any result); the rest are listed `priced: false` with the reason.

## What is reported for every variant (`results/all_variants.csv.gz`)

As R220: trades, win rate (2x), net at 1x and 2x, net at 2x and trades per calendar year 2021 (Aug - Dec) - 2026 (to
13 Nov), years profitable, worst trade, worst month, max drawdown, NIFTY / SENSEX split, ruin (`robust.mc_days` on the day
P&L over every calendar day with options, no-trade days 0, Rs 50,000 start, touching Rs 25,000; 1,000 resamples, 10,000
for the top 10), sign-flip p on the day P&L (10,000 flips; 200,000 when p < 0.002), BH q over all base variants (q) and
over base + neighbours (q2).

## The rank and the top 10

Rank every base variant by (1) years profitable at 2x (descending), (2) BH q (ascending), (3) 2x net (descending)
(R220's `rank_key`). The top 10 variants get the eight tests and their neighbours.

## The pass bar (R218 / R220's; all must hold, at 2x unless said)

1. Profit in every calendar year 2021 - 2026 at 2x (a year with no trade is not a profit).
2. Walk-forward profit in every block: per item, for each block year Y in 2022 - 2026, the variant (of its 9) with the
   best 2x net on the days before Y (5 trading days' embargo, >= 30 trades) is scored on Y; every block must make money.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples).
4. Permutation: sign-flip p < 0.05 AND random-entry twin p < 0.05 (R220's twins: 200 sets, same day and index, a random
   decision minute in the item's window, a random side, the same premium exits, no index exit).
5. BH q < 0.10 in BOTH passes (base variants; base + every priced neighbour).
6. Neighbours profitable: `robust.neighbours_ok` over every variant one step away on one axis (stop, target, tf, the
   main parameter) at 2x over the span.
7. Look-ahead clean: R220's scramble guard on real data (30-session slices, everything after a random cut replaced by
   noise; no entry at or before the cut may change) on the item's defaults and its neighbours, plus
   `test_r229_lookahead.py` (every priced item on synthetic sessions; a leaky control that must be caught).
8. Costs: 1x and 2x net both positive.

- Survivorship: n/a (index options). Paper / forward: n/a unless something passes, and then only as a proposal to Boss.
- A fail is reported as a fail; no setting is changed after the run to make anything pass.

## Comparison rows (not like for like)

R220's best (S022 Camarilla H4 / L4 5-min, stop -20%, no target: 914 trades, +Rs 1,07,645 at 2x, 5 of 6 years), R228's
best (its `summary.json` / `finalists.json`), and the four app strategies' R218 rows (`r218_small_account/results/compare.json`:
R51 V3, R72 combo, Liquidity K75, R52), shown as built.

## Outputs

`results/`: all_variants.csv.gz, top10.json, top30.json, best_per_item.json, summary.json, walk_forward.json,
lookahead.json, parity_r220.json (no raw data, under 20 MB); `catalog.json`, `CATALOG.md`;
`research/experiments/entries/r229-luxalgo.yaml`; `visual/r229.html` (built by `visual/r229html.py`).

## Each priced item's operational rule

The table is generated from `catalog.json` (each function's docstring, `rule_as_coded`), below.
