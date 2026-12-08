# R211: enhancing R72 Breadth Donchian for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "use multiple agents to look into R72, and do the best using tests/neuronetwork enhance the
strategy with max profit and winrate". Written before any number was computed. Research only: nothing in the app changes.
Same design as R209 (R51), with R207 Amendment C's corrections and the eight standard tests (research/validation/robust.py).

Signal source: the index (R72's breadth Donchian break on the index's 5-minute bars). Only the option is bought.

## Window and blocks
- 20 Nov 2024 - 13 Nov 2026. Blocks: T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026; pre-T1 reported.
- Each block is scored only by choices and models fixed before it (5-trading-day embargo).
- Caveat stated now: this window has been read for R72 by R186, R195, R198, R200 and R202. No locked data is left, so a pass
  leads at most to a logged-only shadow switch, unless Boss chooses an owner exception.
- Family U also prices R72 and every frozen lead on unseen 2021 - 2024 (R198 / R210 data), read once.

## Baseline
R72 as the app runs it: R202's trades (`~/.cache/iraalgo/r202/trades.json` "R72"): R186's engine, the R151 R72 picker, the
app's walk, 1-ITM, V4 / V5 with the step lock (+Rs 500 at +Rs 1,000, steps Rs 500), 1 lot. 2x by R186's engine SLIP2.

## The goal
In every block at 2x: win rate >= the baseline's and >= 60%, and net > the baseline's. Ranked by pooled net per lot. Every
row reports payoff ratio and breakeven win rate.

## Families (separate agents, one registry each, one BH at the end across all)
- E exits, G entry gates, L learned scores (incl. R197's ResMLP neural network), U unseen 2021-24, then C combinations.
- Each family writes its own amendment file (PREREG_E.md, ...) before computing any variant's number.

## Selection
BH across every row (paired one-sided day test vs the baseline at the same lots, 2x). A finalist needs the goal, q <= 0.10,
drawdown no worse than the baseline's, and neighbours meeting the goal. At most 3.
