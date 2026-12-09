# R230 pre-registration: the AI market reader and its paper agent

*Written 9 Dec 2026, before any feature, label, model or trade below was computed. No result of this study had been
read when this file was committed. Boss's ask (9 Dec): "make it smarter ... it should understand the market, the news,
the momentum, the direction, the data, the liquidity ... take its own trades". This study answers it on PAPER only
(CLAUDE.md: Jarvis's own trades stay on paper).*

What earlier work already says (and this study must not pretend otherwise): R226 / R227 found index direction over
15-60 minutes barely predictable (best ~57-61% vs ~50%), too small to pay an option buy's costs; R228 found order-flow
delta moves with price but does not lead it. So the honest question is narrower: **can one leak-free model of the whole
market state (price, volatility, option chain, participants, breadth, calendar, events) forecast direction, move size
and regime better than simple baselines, with calibrated probabilities, and can a paper agent turn that into net
profit as an option buyer at 2x costs?** A "no" is an acceptable answer.

## Data (all outside git, `~/.cache/iraalgo/ai/`)

- Boss's Drive lake (`gdrive:IraAlgo-data-lake`): `index_1m` (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX, INDIAVIX;
  `_fill1020-1113` / `_gap1113` parts appended), `options_rolling_1m/opt_<IDX>_WEEK_*` (nearest-expiry ATM-10..+10, OHLC,
  volume, OI, vendor IV, spot), `participants/oi` (NSE participant-wise OI, public), `index_daily`.
- Scheduled events: `research/brain/calendar_data/events.csv` plus FOMC decision dates (federalreserve.gov) and RBI MPC
  decision dates (rbi.org.in press releases), each row with its source. Known in advance, so usable as-of.
- Headlines: no legal minute-stamped Indian market headline archive is at hand for 2021-2026 (GDELT's API is
  rate-limited here; scraping sites whose terms forbid it is not allowed). The news layer is therefore (a) the
  scheduled-event calendar, tested historically, and (b) a live RSS headline reader with timestamps and a lexicon
  sentiment score, logged forward only; it is NOT backtested and NOT used by the agent in this study.

Span: 2 Aug 2021 - 13 Nov 2026 (MIDCPNIFTY from its first option day in 2022; SENSEX from its first weekly option day in
2023). A session enters only if its index minutes and its option file both exist.

## Decision grid and features (as of the decision minute t, never later)

Every 5 minutes from 09:30 to 14:45 IST (64 points a session) per index. A feature at t reads only minute bars that
closed at or before t (bar t included), daily data of earlier sessions only (participant OI of the previous session),
and the event calendar (known in advance). Families: price and momentum (returns 1/5/15/30/60 min, since open, gap,
distance to the previous day's high / low / close and to today's high / low in ATR units, EMA slopes, efficiency
ratio), volatility (realised 15/60 min, today's range so far, previous day's range), VIX (level, change today and over
15 min, 1-year percentile), option chain (ATM IV and its change since 09:20, ATM straddle / spot, put-call IV skew,
PCR of OI over ATM+-10, OI change since the open by side, ATM option volume over 5 min, days to expiry), liquidity
proxies (the ATM option's 1-minute high-low range / price and its zero-volume minutes over 15), breadth (how many of the
five indices are up over 15 / 60 min and since the open, the mean of their 15-minute returns), participants (FII and
client index-futures net long share, FII index call / put net, previous session), calendar (minute of day, weekday,
expiry day, sessions to expiry, scheduled-event day kind). The feature list is frozen in code (`r230features.py`) and
every feature is checked by the look-ahead scramble (changing every minute after t must not change any feature at t).

## Labels (on the underlying, after t only, same session)

- `dir_H`: the index close at t+H above the close at t (H = 15, 30, 60; rows where t+H passes 15:29 are dropped).
- `big_H`: |ln(close[t+H] / close[t])| above the option market's implied move over H (ATM IV x sqrt(H / minutes a year),
  minutes a year = 252 x 375). Rows with no ATM IV are dropped.
- `trend60`: efficiency ratio of the next 60 minutes (|net move| / sum of |1-minute moves|) at least 0.35 (a trending
  hour rather than a balanced or choppy one).

## Models and baselines (fixed settings, no tuning on test years)

- LightGBM classifier per label, all five indices pooled with an index id: 300 trees, learning rate 0.03, 15 leaves,
  min 800 rows a leaf, feature and row subsampling 0.7, seed 1. Also an L2 logistic regression on standardised
  features (C = 0.1), as a check that the gain is not the boosting's.
- Baselines: B0 the training base rate by index x 30-minute time-of-day bucket; B1 for `dir_H` the sign of the last H
  minutes' move scored at the B0 rate +-0 (momentum persistence) and for `big_H` / `trend60` the training rate given
  the decile of the last 60 minutes' realised vol.
- Splits: walk-forward test years 2023, 2024, 2025, each trained on every session before it with a 5-session embargo.
  **Locked holdout: 1 Jan - 13 Nov 2026**, read once, with models trained to 23 Dec 2025. (2026 was read by earlier
  studies for other rules, so it is unseen to these models only; stated.)
- Metrics per year: AUC, Brier skill score against B0, log loss, expected calibration error (10 bins) and a reliability
  table. **Pre-set bar for "understands this label better than the baseline":** Brier skill > 0 against both B0 and B1
  in every walk-forward year and in the holdout, and the holdout AUC's 95% day-block bootstrap interval above 0.5.

## The paper agent (option buyer, 1 lot, paper only)

At each decision minute, for each index with no open agent trade: the models' `p_up30` (dir_30) and `p_big30`
(big_30). It buys the 1-ITM CE when `p_up30 >= 0.5 + d` and `p_big30 >= m`, the 1-ITM PE when `p_up30 <= 0.5 - d` and
`p_big30 >= m` (signal source: the index state; the option bought by the strike rule; nearest weekly / nearest expiry
file). Grid, 9 cells: `d` in {0.04, 0.07, 0.10}, `m` the training years' 70th / 80th / 90th percentile of `p_big30`.
Limits: one open trade per index, at most 3 entries a day across indices, entries 09:30 - 14:45, none on the index's
expiry day after 13:30. Exit: -30% premium stop on the fill, out at the open of the 31st minute after the fill, square-
off 15:15 (15:05 on expiry day). Fill: the next minute's open (never the signal bar's close), R218 / R220's simulator
(`r220sim.simulate`) and dated charges (`r206sim.net`), at 1x and 2x slippage. Lots: the dated lot sizes (r214data).

Cell choice is walk-forward: 2024's cell is the best (2x net) on 2023's out-of-sample trades, 2025's on 2023-24, the
holdout's on 2023-25. All 9 cells are reported for every year.

**Pre-set pass bar for proposing a paper arm** (all must hold, 2x costs): holdout net > 0; 2024 and 2025 each > 0;
day sign-flip p < 0.05 on the walk-forward-chosen days 2024 - holdout; random-twin p < 0.05 (200 twins: the same
number of entries each day at random grid minutes, random side, the same exit and engine); BH q < 0.10 for the chosen
cell among the 9; the chosen cell's grid neighbours positive on 2024-25; Monte Carlo (10,000 day resamples, Rs 50,000
start) chance of touching Rs 25,000 under 10%. If any fails, the agent is reported as failed, nothing goes to the app,
and nothing is re-tuned into a pass.

## The eight standard tests

costs (1x / 2x, dated charges), walk-forward + locked 2026 holdout, Monte Carlo, permutation (sign-flip) + random
twins, overfitting (9 cells counted with the 3 x 2 model / label variants, BH, neighbours), look-ahead scramble on every
feature, survivorship (n/a: indices), paper / forward (only if it passes: a paper-only arm behind an off-by-default
switch, proposed and not switched on).
