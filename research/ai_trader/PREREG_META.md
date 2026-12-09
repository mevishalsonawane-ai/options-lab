# R235 pre-registration: the AI as a selector over many strategies (paper research)

*Written 9 Dec 2026 before any number of this study. Boss: "he should not only follow a single strategy, it should check
each and every strategy, data, charts and all the other things and learn to trade". R230-R234 showed the AI cannot call
raw direction, but can tell better moments from worse ones (R233). This tests the natural design: many strategies
propose trades, the AI learns from past outcomes which proposals to take, and takes its best few a day.*

## Proposers (12 rules on the index, 5-minute bars, all five indices; decision at the bar's close, CE up / PE down)
DON20 (close beyond the previous 20 bars), BREADTH (DON20 on at least 4 of 5 indices, not traded on BANKNIFTY), ORB15
(first close beyond the 09:15-09:30 range), PDHL (first close beyond the previous day's high / low), EMA (9 / 21 cross),
ST (Supertrend 10, 3 flip), RSI (14: back up through 30 / down through 70), BB (close through the 20, 2 band), SWEEP (a
bar takes the previous day's low and closes back above it -> CE; mirror -> PE: the liquidity-sweep / smart-money read),
PIVOT (first close beyond the floor pivot's R1 / S1), BIGBAR (range over 2x the previous 20 bars' mean, close in its
outer quarter), ENGULF (an engulfing bar after 3 closes the other way). Entries 09:20 - 14:45.

Every proposal is priced the same way: 1-ITM option, fill at the next minute's open, -15% stop, +30% target, out after
30 minutes, 15:15 / 15:05 square-off, 1 lot, dated charges, 1x and 2x (r220sim / r206sim).

## The learner
LightGBM (R230's fixed settings), label: the proposal's 2x net > 0. Inputs at the latest 5-minute grid minute at or
before the decision: R230's 57 market-state inputs, R234's 10 order-flow proxies, the proposer's id, the side, 14
side-signed inputs (momentum, day position, flow, breadth, skew, PCR, FII futures), and the confluence count (how many
other proposers called the same index and side in the last 15 minutes). Walk-forward: each test year (2023, 2024, 2025,
2026) is scored by a model trained on every earlier session with a 5-session embargo. 2026's outcomes for DON20 /
BREADTH were read by R233; stated.

## The agent
Walking each day in time: take a proposal when its score is in the top 20% / 10% / 5% of the model's own training scores
(3 cells), one open trade per index, at most 3 trades a day. Cell choice walk-forward (2024 on 2023, 2025 on 2023-24,
2026 on 2023-25, by 2x net).

## Pass bar (all, 2x)
2024, 2025 and 2026 each net > 0; day sign-flip p < 0.05; BH q < 0.10 among the 3 cells; random-pick twins p < 0.05
(1,000 twins: the same number of trades each day drawn at random from that day's proposals); Monte Carlo chance of a
Rs 50,000 account touching Rs 25,000 under 10%. Reported beside it: win rate, trades a day, each proposer's own record.
Any fail is reported as a fail; nothing is re-tuned; nothing goes to the app without Boss's explicit choice (paper only).
