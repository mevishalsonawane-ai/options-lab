# R213: enhancing Liquidity 15+5 for profit and win rate (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "use multiple agents to look into liquidity 15+5, and do the best using tests/neuronetwork enhance
the strategy with max profit and winrate". Written before any number was computed. Research only: nothing in the app changes.
Same design as R209 (R51) and R211 (R72), with R207 Amendment C's corrections, whole lots, and the eight standard tests
(research/validation/robust.py).

Signal source: the index (Liquidity 15+5's sweep / reclaim on the index's 15- and 5-minute bars). Only the option is bought.

## Window and blocks
- 20 Nov 2024 - 13 Nov 2026. Blocks: T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026; pre-T1 reported.
- Each block is scored only by choices and models fixed before it (5-trading-day embargo).
- Caveat stated now: this window has been read for Liquidity by R186, R198, R200, R202 and R212. No locked data is left, so a
  pass leads at most to a logged-only shadow switch, unless Boss chooses an owner exception.
- Family U prices Liquidity and every frozen lead on unseen 2021 - 2024 (R198 / R211 U data), read once per rule.

## Baseline
Liquidity 15+5 as the app runs it: R202's trades (`~/.cache/iraalgo/r202/trades.json` "LIQ"): R186's engine, every book and
index as the app runs them, Boss's exit rule V4 / V5 (breakeven at +10% or +Rs 1,000 a lot), 1 lot. 2x = R186's SLIP2 with the
breakeven / lock levels also at SLIP2 (R211 C step 0; R212 found Liquidity's 2x Rs 1.43 lakh this way, not R198's Rs 1.83 lakh).

## The goal
In every block at 2x: win rate >= the baseline's and >= 50% (Liquidity's baseline win rate is ~41-45%; the bar is stated now),
and net > the baseline's. Ranked by pooled net per lot. Every row reports payoff ratio and breakeven win rate. Lots are whole
(1 or 2), priced at the k-lot quantity with brokerage per order.

## Families (separate agents, one registry each, one BH at the end across all)
- E exits, G entry gates, L learned scores (incl. R197's ResMLP neural network), U unseen 2021 - 24, then C combinations.
- Each family writes its own amendment file (PREREG_E.md, ...) before computing any variant's number.

## Selection
BH across every row (paired one-sided day test vs the baseline at the same whole lots, 2x). A finalist needs the goal,
q <= 0.10, drawdown no worse than the baseline's, neighbours meeting the goal, and the walk-forward version passing. At most 3.

## Amendment B (1 Dec 2026, Boss: "enhance it to get around 65% winrate and positive max profit")
Added while families E, G and L were running (some may have seen their own rows; family U had finished: Liquidity about flat on
2021 - 24). The pre-registered goal and selection stay as written and are reported. Added beside them, not replacing them:
- **Goal 65:** win rate >= 65% (per lot, 2x) in EVERY block T1 / T2 / T3 and net > 0 in every block; among those, the highest
  pooled net per lot. Every family reports its best Goal-65 rows (and the highest win rate with net > 0 in every block if none
  reaches 65%), with payoff ratio, breakeven win rate, drawdown and the paired p against the baseline.
- A Goal-65 row is still subject to the BH, neighbours, walk-forward and unseen-years checks; it is never called a pass on the win
  rate alone. Family C combines toward Goal 65 as well as the original goal.
