# R209: enhancing R51 Donchian 20 for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "use multiple agents to look into R51, and do the best using tests/neuronetwork enhance the
strategy with max profit and winrate". This plan was written before any number was computed. Research only: nothing in the
app changes. The eight standard tests apply (CLAUDE.md, research/validation/robust.py), and R207 Amendment C's corrections
are applied throughout:
- targets fill only when traded through, less exit slippage;
- per-lot win rates;
- paired tests against the baseline;
- rules and shapes chosen per block on training rows only;
- neighbours for every row;
- learned filters must actually filter.

Signal source: the index (each index's own 5-minute Donchian-20 break). Only the option is bought.

## Window and blocks (Boss's earlier instruction for R52: "test only from Nov 2024 till latest")
- 20 Nov 2024 - 13 Nov 2026.
- **Blocks:** T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026.
- Each block is scored only by choices and models fixed on data before it, with a 5-trading-day embargo.
- **Caveat stated now:** this window has been read for R51 by R186, R195, R200, R202 and R203. No locked data is left, so
  a pass leads at most to a logged-only shadow switch.

## Baseline
R51 as the app runs it:
- R186's engine, as in R202's trades;
- the R151 picker;
- the app's taking walk;
- 1-ITM;
- the app's exit (-15% / +30% / 30 minutes with V4 / V5's breakeven at +10% and the Rs 500 step lock);
- 1 lot.

## The goal (Boss's "max profit and win rate")
- A variant counts only if, in **every** block at 2x:
  - its win rate is **at least the baseline's in that block** and at least 60%;
  - its net is **above the baseline's** in that block.
- It is ranked by pooled net per lot.
- Every row also reports its payoff ratio and breakeven win rate.

## Families (separate agents, one registry each, one BH at the end across all of them)
- **E, exits** on the app's own R51 trades (the same entries): stops, targets, rupee and % trails, step locks, breakeven
  moves, time stops (15 - 90 minutes), and ATM / 1-ITM / 2-ITM.
- **G, entry gates (rules):** break strength, channel width / ATR, opposing wick, breadth (how many indices broke the same
  way), the day's break count so far, time of day, VIX band, days to expiry, and index. Singles, then pairs chosen on
  training rows.
- **L, learned scores:**
  - models: logistic, boosted trees, and R197's ResMLP (3 - 5 seeds) on R200's R51 features plus R200's new causal ones;
  - labels: the app exit's net > 0, ret 15 / 30 > 0, barriers;
  - uses: skip the weakest share (threshold from training rows only), or 2 lots / 1 lot sizing.
- **C, combinations** of the best of E, G and L. Each block's choices are made on its training rows.

## Selection
- **BH** across every row of every family (the one-sided paired day test, variant minus baseline at the same lots, 2x).
- **A finalist needs:**
  - the goal;
  - q <= 0.10;
  - drawdown no worse than the baseline's;
  - neighbours meeting the goal.
- At most 3, ranked by pooled net per lot.

## The eight tests, recorded in the entry
- **costs:** 1x and 2x.
- **walk_forward:** the blocks, with the in-sample caveat.
- **monte_carlo:** a losing year, and a Rs 50,000 floor test (Boss's capital).
- **permutation:** sign-flip against the baseline, and 200 random-entry twins.
- **overfitting:** BH and neighbours.
- **lookahead:** scramble tests.
- **survivorship:** n/a.
- **paper_forward:** shadow only.
