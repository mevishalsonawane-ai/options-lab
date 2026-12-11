# R228: the "Pause Candle" video strategy (pre-registration)

Written 11 Dec 2026, before any R228 code was run and before any R228 number (signal count, points, or rupees) was seen.
Research only: nothing in the app changes.

Boss shared a Hindi reel, "Pause Candle" (Trade Perfect). Its claims are unverified. The reel's rule, as Boss gave it:

- After a market reversal, wait for 2-4 consecutive candles of the same colour in the new direction.
- Then exactly ONE candle of the opposite colour: the pause candle. Two or more opposite candles invalidate the pattern.
- Entry: the next candle must CLOSE above the pause candle's high (uptrend: buy CE) or below its low (downtrend: buy PE).
  A break that closes back inside is skipped.
- Skip the trade if the breakout candle is unusually large compared with the chart's average candle.
- The reel shows index-point wins (+88, +55, +46 in a day). These are hand-picked examples, not a record.

## Signal source

The index (CLAUDE.md, 14 Oct). Every candle, colour, EMA, swing and range below is read from the NIFTY or SENSEX index's
1-minute bars, built into 3 / 5 / 15-minute bars from 09:15 (R220's `r220ind.Bars`: never spanning two sessions, a bar's
decision row is its last minute). The option is then bought by the strike rule. Stops and targets are on the option's
premium, plus one index level (the natural stop, below). No rule reads an option's own chart.

## Data and what has already been read (honest)

- R218's cubes, joined per index by R220's `r220data.Market` (outside git, `~/.cache/iraalgo/r218/`): index and option
  1-minute bars, 2 Aug 2021 - 13 Nov 2026; NIFTY options every day; SENSEX options only from 15 May 2023 (NIFTY only
  before). Nothing new is downloaded.
- There is no untouched holdout. R218 read 2021-24 and its 16 May - 13 Nov 2026 holdout on 4 Dec 2026
  (`r218_small_account/results/UNSEEN_READ`), and R219 - R227 read the whole span 2021-26 for other rules (R186 - R217,
  R198, R210, R211 U, R213 U before them). I have not seen any pause-candle outcome on any span.
- So, as in R220: every grid point is priced on the whole span and reported; the guard against luck is BH over every
  variant, profit in every calendar year at 2x, walk-forward inside the span, and the rest of the bar below.
- A pass would be a candidate for a paper arm or a logged-only shadow switch, never for live use on its own.

## The related earlier rejections, and how this differs

- `book-atb-12` (R104, bullish flag, Strategy 7 of the Advanced Trading Book): needs a flag (a pole and a channel); candle
  A closes above the flag's highest high; candle B closes red (one pullback); buy at the close of the next GREEN candle C
  (no need to clear B's high), up to 6 bars' wait; stop below B's low; target the pole length. Rejected (15-min IDX: 20
  design trades, 10% wins, -Rs 12,862, q 1.00).
  - The pause candle needs no flag, pole or prior level: it needs a reversal, then a 2-4 candle run, then exactly one
    opposite candle, then the VERY NEXT candle closing beyond the pause candle's high / low (not just any green candle),
    with a size filter and no wait.
- `r127-cpr-v3` (R127, CPR video, V3 with 1-minute pullback candles): a level strategy (yesterday's pivot range, open
  above the CPR, a pullback to TC that holds, stop below BC, target R1 / R2). Rejected (2,602 trades, 33% wins, -Rs 9.18
  lakh, every year 2022-26 negative).
  - The pause candle uses no levels at all: it is a pure candle-sequence rule on the trend that just turned.

## The pattern, made concrete (fixed now)

Colours: green = close > open, red = close < open; a doji (close = open) or an empty bar has no colour and ends a run.
For a breakout bar q of today (q >= 3), with the pause bar p = q - 1:

1. **Pause**: bar p has a colour; the run direction is the other colour (green run -> uptrend -> CE; red run -> PE).
2. **Run**: the maximal run of bars of the run colour that ends at p - 1, counted within today only (the day's first bar
   is a boundary), has length n in the run set (published {2, 3, 4}; neighbours {2, 3} and {3}). A longer run (5+) is not
   the pattern.
3. **Breakout bar q**: if q has the pause's colour, that is a second opposite candle: the pattern is invalid. Otherwise
   (run colour or doji) q must CLOSE beyond the pause bar: above p's high (CE) / below p's low (PE). A close back inside
   (or no break) is skipped. Only the very next bar counts (no waiting).
4. **Size filter**: q's range (high - low) > k x the mean range of the 20 bars before q (the continuous series, like a
   chart) is skipped; k in {1.5, 2, 3, none}. A missing average (the series' first 20 bars) is no trade.
5. **Reversal first** (the run's first bar j = p - n; definitions read only bars up to the run's last bar p - 1):
   - **EMA** (`ema`): some bar x in j - 2 .. p - 1 closed above EMA20 (of closes, the continuous series) while the 5 bars
     before x all closed at or below their EMA20; and bar p - 1 closed above its EMA20. Mirror for PE.
   - **Swing** (`swing`, change of character): with 5-bar fractal swings (`r220ind.swings`, s = 2, a swing known only 2
     bars after it), some bar x in j - 2 .. p - 1 closed above the last confirmed swing high as known at x - 1, that swing
     high was LOWER than the one before it (a down-trend of lower highs), and bar x - 1 had closed at or below it (a fresh
     cross). Mirror for PE (a close below the last swing low that was higher than the one before it).
   - **Run flip** (`flip`): today, before j, the most recent maximal run of 2+ same-colour bars has the other colour, and
     there was no earlier flip the same way today (no run of 2+ of the run colour that followed a run of 2+ of the other
     colour): the day's first flip in that direction.
6. **Decision** at q's close (its last minute row); no entry decided after 14:30 (row 314). The trade fills at the next
   minute's open (never the signal close).

The natural stop level is p's opposite extreme: p's LOW for a CE, p's HIGH for a PE.

## Account rules (R218's, fixed, not tuned)

- 1 lot only; NIFTY and SENSEX index options (SENSEX on BFO); dated lot sizes (`r218data.LOTS`); Rs 50,000 start.
- One open position at a time across both indices; at most 2 trades a day; no new entry once the day's realised net (at
  2x) is -Rs 2,000 or worse. The walk is R218's `r218sim.walk` (via `r220sim.walk`), on the 2x prices; 1x prices the same
  trades.
- No entry on that index's expiry day; no entry decided after 14:30; square-off at the open of 15:15 (row 360).
- Fills and costs: R220's `r220sim.price` (R218 / R206 engine): next minute's open x FB plus half-spread ticks from
  volume; the premium stop on the low x FST less 2 x ticks; the target at its level; index-level and time exits at the
  next minute's open x FS less ticks. 2x = R186 SLIP2 (1.001 / 0.999 / 0.998, 2 x ticks), the primary; 1x = SLIP1. Dated
  Zerodha charges (BSE rates for SENSEX), brokerage once per order, whole lots.

## Exits

- **Stop** (one of): premium -20% / -30% / -40% of the raw fill, or `nat` = the natural stop: the first index minute from
  the fill-from minute on whose LOW (CE) / HIGH (PE) touches p's opposite extreme; the option is sold at the next minute's
  open (no premium stop in `nat`).
- **Target**: premium +30% / +60% of the raw fill, or none.
- **Time**: 60 minutes (sold at the open of the fill row + 60) or none (to the 15:15 square-off).
- The first exit hit wins.
- **Strike**: ATM (the strike nearest the index close at the decision minute) or 1-ITM (one step in the money; NIFTY 50,
  SENSEX 100), `r218study.strike_for`. A strike not listed that day: no trade.

## The variants (every one counted in BH; 270)

Nine cells: timeframe {3, 5, 15} x reversal {ema, swing, flip}. The **base exit** is ATM, `nat` stop, no target, no time
stop (the reel's own stop, held to the square-off). The **published entry** is run {2, 3, 4} with k = 2. In each cell:

- entry block (base exit): run {2, 3, 4} x k {1.5, 2, 3, none} = 4, plus run {2, 3} and {3} at k = 2 = 2;  -> 6
- exit block (published entry, ATM): stop {nat, -20, -30, -40} x target {+30, +60, none} x time {60, none} = 24, one of
  which is the base;  -> 23 more
- strike block: 1-ITM at the published entry and base exit;  -> 1 more

= 30 a cell, 270 in all (asserted in the run and in the tests).

## Statistics

For every variant (`r220study.summarise`): trades, win rate, net at 1x and 2x, net at 2x per calendar year 2021 (Aug -
Dec) to 2026 (to 13 Nov) and the count of profitable years, worst trade, worst month, max drawdown, NIFTY / SENSEX split,
the ruin chance (`robust.mc_days` on the day P&L over every calendar day either index has options, no-trade days 0, Rs
50,000 start, touching Rs 25,000; 1,000 resamples, 10,000 for the finalists) and the day sign-flip p (`r220study.signflip_p`,
10,000 flips; 200,000 when p < 0.002). One BH pass over the 270 sign-flip p values.

## The rank, the finalists

- Rank by (1) years profitable at 2x (descending, 0 - 6), (2) BH q (ascending), (3) 2x net (descending).
- Finalists: the top 10 by the rank, plus the best by the rank in each timeframe (the union). They get 10,000-resample
  ruin, 200 twins and the neighbour check.

## The pass bar (all required, at 2x unless said; R218 / R220's)

1. Profit in every calendar year 2021 - 2026 at 2x (a year with no trade is not a profit); 1x net and 2x net > 0.
2. Walk-forward profit in every block: within the finalist's timeframe (its 90 variants), for each block year Y in
   2022 - 2026, the variant with the best 2x net on the days before Y (5 trading days' embargo, >= 30 trades) is scored on
   Y (`r220study.walk_forward`); every block's pick must make money. The same over all 270 is reported.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples).
4. Permutation: sign-flip p < 0.05 AND random-entry twin p < 0.05. Twins: 200 sets; each real trade replaced by one on the
   same day and index, the decision minute uniform in the timeframe's entry window (the end of today's 4th bar to 14:30),
   a random side, the same strike rule, premium stop / target / time exit and square-off; for a `nat` variant, an index
   stop at the same distance in index points (from the index close at the decision minute) as the real trade's natural
   stop. p = `robust.twin_p` at 2x.
5. BH q < 0.10 over all variants priced (the 270, plus any extra neighbours priced in item 6: the q used for the bar is
   from the larger pass).
6. Neighbours profitable: every variant one step away on one ordinal axis (timeframe 3-5-15; run {2,3,4}-{2,3}-{3}; k
   1.5-2-3-none; stop nat - -20 - -30 - -40; target +30 - +60 - none; time 60 - none; strike ATM - 1-ITM) nets > 0 at 2x
   over the span. The reversal definition is a category, not an axis. Neighbours missing from the grid are priced for the
   finalists only and counted in the BH of item 5.
7. Look-ahead scramble clean: on real data, for every cell and every k / run setting, 30-session slices: every index minute
   after a random cut replaced by noise; no entry at or before the cut may change (R220's method); plus the pytest scramble.

Win rate is reported, not a pass condition. A fail is reported as a fail; nothing is re-tuned after the run.

## The index-points view (context only, not a test)

As the reel measures it: for each cell's published entry (run {2,3,4}, k = 2), every signal on a tradable day (options
listed, not expiry), no account rules, no costs: points = the index move from the breakout bar's close to the exit, the
exit being the natural stop level (if touched; a gap beyond it exits at that minute's open) or else the 15:15 open.
Reported: signals, points per trade, win %, NIFTY and SENSEX separately (SENSEX also / 3.3 in NIFTY-equivalent points).

## The eight tests

costs (1x and 2x), walk_forward (inside the span; no holdout left, stated), monte_carlo, permutation (sign flip + twins),
overfitting (BH over every variant priced + neighbours), lookahead (scramble on real data + pytest), survivorship (n/a:
index options), paper_forward (n/a unless something passes; then only a proposal for a logged-only shadow switch).

## Comparison rows (not like for like)

R220's best by its rank (S022 Camarilla H4 / L4, 5-min, -20%, no target) from `r220_online_backtest/results/top10.json`,
and the four app strategies' R218 rows (`r218_small_account/results/compare.json`: R51 V3, R72 combo, Liquidity K75,
R52), as they were built (other indices, gates and lots).

## Outputs

- `results/all_variants.csv.gz` (every variant, no raw market data), `results/finalists.json`, `results/summary.json`,
  `results/walk_forward.json`, `results/points.json`, `results/lookahead.json`.
- `research/experiments/entries/r228-pause-candle.yaml` with `validation:`.
- `visual/r228.html`: a plain-English verdict, per-year 2x bars for the best variants, the best per timeframe, the
  comparison rows.
