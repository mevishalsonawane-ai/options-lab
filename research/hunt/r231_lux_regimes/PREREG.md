# R231: when do the LuxAlgo indicators work, and when do they fail? (pre-registration)

Written 14 Dec 2026, before any R231 condition was compared with any profit or loss. Research only: nothing in the app
changes.

Boss asked (14 Dec 2026, after R229 / R230): "this indicator are been used by lakhs of persons, and they find it good, can
you find patt[ern], when its getting passed/failed ... create a simple strategy ... with good profit, less loss, and good
winrate".

## The question

R229 priced every LuxAlgo item mechanically on every signal. Traders use them on some days and not others. R231 asks:
1. **The pattern (descriptive):** in which market conditions at the moment of entry do the indicators' trades win, and in
   which do they lose? Measured on all R229 trades at one fixed exit, by condition and by year.
2. **The test (decisive):** a simple filter of at most 2 conditions, learned ONLY on earlier data, applied to every item on
   later data it never saw. Does it turn indicators into strategies with profit, small losses and a good win rate?

## Data

R229's walked trades at its middle exit (premium stop -30%, no target, plus the item's own index exit; chosen now as the
grid's centre, not by result): 365,757 trades over 306 items, 2 Aug 2021 - 13 Nov 2026, NIFTY + SENSEX, 1 lot, R218's
account rules, 2x costs (R229 `trades.pkl`, outside git). Return per trade = 2x net / (fill price x quantity), so lot-size
changes do not weigh years differently; rupee net is reported too.

## The conditions at entry (all known at the decision minute; `r231ctx.py`)

- `vix`: India VIX at the decision minute; `vix_chg`: VIX vs its previous session's last value.
- `gap_al`: today's open vs the previous close, signed in the trade's direction (+ = gap the trade's way).
- `move_al`: the index's move from today's open to the decision minute, in the trade's direction.
- `trend_al`: the index vs the mean of its previous 20 sessions' closes, in the trade's direction.
- `prev_rng`: the previous session's high - low over its close.
- `rng_sofar`: today's high - low so far over the mean of the previous 10 sessions' ranges.
- `tod`: minutes since 09:15; `dte`: sessions until the index's next weekly expiry (the exchange publishes the calendar in
  advance; the store's flags are used); `dow`, `und`, `side` (CE / PE): reported, not used in filters.
Buckets: quintiles with thresholds from the design trades of each split.

## Splits (both reported)

- **S1, old -> new:** design 2 Aug 2021 - 31 Dec 2024; test 1 Jan 2025 - 13 Nov 2026. Consistency years 2021, 2022, 2023, 2024.
- **S2, new market only** (NSE's weekly-expiry change of 20 Nov 2024): design 21 Nov 2024 - 31 Dec 2025; test 1 Jan -
  13 Nov 2026. Consistency halves: 21 Nov 2024 - 30 Jun 2025 and 1 Jul - 31 Dec 2025.

## Learning the filter (design trades only, all items pooled)

- Candidates: each of the 9 numeric conditions (vix, vix_chg, gap_al, move_al, trend_al, prev_rng, rng_sofar, tod, dte) x
  {keep <= its 40th percentile, <= 60th, >= 40th, >= 60th} = 36.
- Greedy, at most 2: pick the candidate with the highest mean return per trade on the design trades, subject to (a) its
  uplift over all design trades positive in EVERY consistency period, (b) it keeps >= 25% of the design trades; then add a
  second the same way only if it raises the design mean return again under the same rules, where (a) for the second is
  its uplift over the trades the first already kept (it must help on top of the first in every consistency period).
- Nothing else is tuned. The filter is frozen before any test trade is read.

## Testing the filter

1. Pooled, post hoc on R229's walked trades: test mean return per trade, win %, rupee net, with vs without the filter.
2. Properly re-walked: every item's entries are filtered BEFORE the account walk (a skipped signal frees its slot, as live),
   priced by R220's engine at the same exit, over the split's test window only. Per item: trades, win %, 2x / 1x net, per
   period, worst month, drawdown, ruin, sign-flip p. BH over all 612 (306 items x 2 splits).
3. Rank by (test periods profitable, BH q, 2x net); the top 10 get the full tests on their test window.

## The pass bar (a candidate = one item + its split's filter; all on the test window, 2x unless said)

1. Profit in every test period (S1: 2025 and 2026; S2: Jan - Jun 2026 and Jul - 13 Nov 2026).
2. 1x and 2x net positive.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples of the test days).
4. Sign-flip p < 0.05 and R220 random-entry twin p < 0.05.
5. BH q < 0.10 over the 612.
6. Neighbours: the 8 other exits (stop / target one step) with the same filter, priced, all profitable.
7. Look-ahead clean: the conditions scrambled after a random cut on real slices change nothing before it; `test_r231.py`.
8. Walk-forward: the filter is learned on the design window only and judged only on the test window (by construction).

Win rate, average win / loss and worst trade are reported for every candidate, because Boss asked for a good win rate and
small losses. A fail is reported as a fail; the filter is not re-tuned after the test is read.

## What has been read (honest)

All years were read by R218 - R230 (R229 per item, R230 as a network). R231's conditions have not been compared with any
result before this file. The S1 test years (2025 - 26) and S2's (2026) are unseen only by the filter's learning, not by
the earlier studies.
