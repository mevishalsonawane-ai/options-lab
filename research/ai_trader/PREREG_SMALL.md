# R248 pre-registration: the enhanced AI without Donchian strategies, small targets, low risk (paper research)

*Written 10 Dec 2026 before any number of this study, after R246 / R247. Boss: "No donchain strategies, small targets,
minimum risk, max profit, good winrate". Earlier small-target tests lost (R239: 5-10 points on the older network's picks;
R242: 5-20% pairs on rebuilt arms; R247: wider exits were worse than R246's). This re-tests small targets on R246's
stronger picks with the Donchian family removed.*

## Picks
R246's own scores (no re-training; they rank "likeliest to pay" under the -15% / +30% / 30-minute exit, so here they are
a proxy for "likeliest to move the right way soon"; stated). The Donchian proposers - **DON20** and **BREADTH** (breadth
Donchian) - are removed from what the agent may take; the other 14 stay (ORB, previous-day levels, EMA, Supertrend, RSI,
Bollinger, sweep, pivots, big bar, engulfing, zones, pivot break / reject, R52). Same rule: score at or above the 95th
percentile of the training scores, one open trade per index, at most 3 a day. The pick list is walked once with R246's
30-minute occupancy and every exit below is priced on that same list.

## Exits: 12 cells, premium percent on the fill, 1-ITM, 1 lot
target / stop in {10 / 10, 10 / 15, 15 / 10, 15 / 15, 20 / 10, 20 / 15} %, each with a 15-minute and a 30-minute cap.
Reference on the same picks: R246's exit (-15% / +30% / 30 minutes). r220sim fill rules, dated charges, 2x (1x reported).

## Judging
A cell passes only if, at 2x: walk-forward 2024, 2025 and 2026 each net > 0; leave-one-year-out 2021 and 2022 each > 0;
**win rate over 2024-26 at least 55%**; max drawdown over 2024-26 no larger than the reference's; day sign-flip p giving
Benjamini-Hochberg q < 0.10 over the 12 cells. Among passing cells the one with the highest 2024-26 net is named.
Reported for every cell: trades, win rate, net by year, average win and loss, worst day, max drawdown. If none passes,
that is the answer; no second grid. Signal source: the index; options by the strike rule.
