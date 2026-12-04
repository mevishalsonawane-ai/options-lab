# R220: backtest of every online Indian option-buying strategy (pre-registration)

Written 4 Dec 2026, before any R220 option price was read or any R220 profit or loss was computed. Research only: nothing in
the app changes.

Boss asked: "find all indian options buying strategies online, and test each and every strategies, with multiple parameters
changes also". R219 (`research/hunt/r219_online_strategies/`) is the first half: 113 strategies, 109 testable (89 from our
cubes, 20 with a proxy), and a trimmed grid of 2,196 variants. R220 is the second half: it prices every one of them.

What was done before this file was committed: the signal code (`r220ind.py`, `r220sig.py`), the pricing code (`r220sim.py`),
the study runner (`r220study.py`), the lake join (`r220data.py extras`: India VIX and the weekly chain's OI, no outcome)
and the tests (`test_r220.py`, 153 pass). The signals were run once on the index only, to count entries per setting
(`r220study.py signals`, no option price read). One variant (S001's first setting, -30% stop, no target) was priced
once as a speed check of the pricing code; only its trade count (1,145) was printed, never its profit or loss. No other
variant has been priced.

## Signal source

The index. Every entry is computed on the NIFTY or SENSEX index's 1-minute bars (or bars of 3 / 5 / 15 / 60 minutes built from
them, starting 09:15, never spanning two sessions). The option is then bought by the strike rule (ATM at the decision
minute; S101 an OTM premium band, as its rule says). Context around an index signal, as R219 states for the proxies:
- India VIX minutes (S098, S099), from the Dhan lake;
- the weekly chain's OI at ATM +/- 5 / +/- 10 strikes (S092 - S096), from the Dhan lake;
- the ATM option's volume (S105), from the R218 cubes.
No rule reads an option's own price chart to decide an entry. S097, which does, is excluded (R219). Stops and targets are on
the bought option's premium (CLAUDE.md allows this), plus each strategy's own index exit where its rule has one.

## Data (outside git)

- R218's cubes (`~/.cache/iraalgo/r218/`, built by `r218data.py`):
  - index 1-minute O H L C for NIFTY and SENSEX, 2 Aug 2021 - 13 Nov 2026;
  - option 1-minute O H L C V for the nearest weekly series, strikes within 12 steps of spot;
  - NIFTY options on every day; SENSEX options only from 15 May 2023 (before that, NIFTY only);
  - the stores' expiry-day flags.
- Joined into one series per index by `r220data.Market`: the unseen store to 19 Nov 2024, the main store from 21 Nov 2024
  (20 Nov 2024 was a holiday).
- Lake context (`~/.cache/iraalgo/r220/extras_<UND>.npz`, built by `r220data.py extras` from `r198_lake` and
  `r186ext_nov/lake`):
  - India VIX 1-minute from 4 Aug 2021;
  - NIFTY weekly chain OI 2 Aug 2021 - 13 Nov 2026 (1,308 days);
  - SENSEX weekly chain OI only on 640 days (the lake's SENSEX OI is zero in 2023 and in part of 2024).
  - Where the OI or VIX is missing, those strategies take no entry. Stated now, not filled.

## The span, and what has already been read (honest)

- The test is the whole span, 2 Aug 2021 - 13 Nov 2026, for every variant. There is no untouched holdout left:
  - R218 read 2021-24 and its 2026 holdout on 4 Dec 2026 (`r218_small_account/results/UNSEEN_READ`, 17:46:28Z);
  - R186 - R217, R198, R210, R211 U, R213 U and R29 X1 read these years before, for other rules;
  - R219 lists the 98 catalogue entries already tested in the repo, almost all rejected.
- I have not seen any R220 rule's outcome. The rules were written from R219's catalogue text, not tuned to any result.
- Because nothing is held out, nothing is chosen by eye:
  - every grid point is priced and reported;
  - the guard against luck is BH across all 2,196 variants, plus profit in every calendar year at 2x, plus the rest of
    the bar below;
  - walk-forward is done inside the span (below).
- A "pass" here would be a candidate for a paper arm or a shadow switch, never for live use on its own.

## Account rules (every variant; R218's, fixed, not tuned)

- 1 lot only; NIFTY and SENSEX index options only (SENSEX on BFO); dated lot sizes (R218 `r218data.LOTS`).
- One open position at a time across both indices.
- At most 2 trades a day.
- No new entry once the day's realised net (at 2x) is -Rs 2,000 or worse.
- The walk takes entries in time order (NIFTY before SENSEX in the same minute). It is R218's `r218sim.walk`, run on the
  2x prices; 1x prices the same trades.
- Intraday MIS: square-off at the open of 15:15. No entry decided after 14:30. No entry on that index's expiry day.
- Fills: the next minute's open after the decision (never the signal close), within 3 minutes, else no trade. Slippage and
  charges: R218 / R206 (fill x FB plus half-spread ticks from volume; stops on the low x FST less 2 x ticks; targets at
  their level).
  - 2x = R186 SLIP2 (1.001 / 0.999 / 0.998, 2 x ticks), the primary cost.
  - 1x = SLIP1.
  - Dated Zerodha charges (BSE rates for SENSEX).

### Exceptions to the account rules (only for these families)

- S009 (last-hour breakout) and S010 (3 PM breakout) may enter after 14:30:
  - S009 up to 15:05, S010 up to 15:10;
  - square-off 15:15.
- S096 (max-pain drift), S101 (hero-zero), S102 (gamma blast) and S103 (expiry ORB) trade expiry days, and ONLY expiry days
  (their rules are expiry-day rules):
  - square-off at 15:05 on those days (the app's expiry square-off);
  - no entry after 14:30. S101's source window runs to 15:00, but the stated exception allows only S009 / S010 after
    14:30, so S101 is cut at 14:30.
- S104 (BTST) needs an overnight NRML hold, which R219 marked as a side study. To test it at all, this file adds one
  exception for S104 only:
  - entry decided at 15:10 on a non-expiry day;
  - held to the next session's 10:00 open, unless the premium stop or target hits first on either day;
  - priced on the same contract's two-day minute path; the next session must have the contract, else no trade.
  - This exception is declared here, before any result, and is reported separately.

## Exits (the trimmed exit block, R219)

- Premium stop -20 / -30 / -40 % of the fill.
- Premium target +30 / +60 % or none.
- = 9 exits per signal setting.
- Every strategy also keeps its own index exit where its rule (or its grid) has one:
  - a 1-minute index close at or beyond its level, or an indicator flip at a later bar close;
  - plus the strategy's own time stop or clock exit (S005 60 minutes; S008 and S107 13:30);
  - the option is sold at the NEXT minute's open.
- S103 also keeps its own premium target (+10 / +20 %), so the nearer target wins.
- Then the square-off. The first exit hit wins. No lock and no time stop beyond these (not in R219's trimmed grid).

## The variants (every one counted in BH)

- The list is `r220study.variants()`:
  - for each testable strategy, every combination of its `param_grid_trimmed`;
  - a parameter missing from it is held at the first value of its full `param_grid` (R219's note);
  - x 3 stops x 3 targets, ATM.
- 2,196 variants over 109 strategies (asserted in the run and in `test_r220.py`). The 4 not testable are skipped and listed:
  - S017 GIFT Nifty bias: no GIFT / SGX data;
  - S018 global cues: no foreign index data;
  - S097 option-premium breakout: the signal reads the option's own chart (CLAUDE.md: not the default; excluded);
  - S100 VIX regime sizing: a sizing rule, not an entry; its skip-only form is S098.
- Some grid points give identical trades (for example S103's grid target is always behind its own +10 / +20 % target, and
  S049 / S080 / S063's index target does not change the entries). They are still counted and reported: duplicates make
  BH harsher, never kinder.

## What is reported for every variant (`results/all_variants.csv.gz`)

- Trades and win rate (2x).
- Net at 1x and 2x.
- Net at 2x per calendar year 2021 (Aug - Dec) to 2026 (to 13 Nov), with trades per year, and the count of profitable years.
- Worst trade, worst month, max drawdown (2x).
- NIFTY / SENSEX split.
- Ruin chance: `robust.mc_days` on the day P&L over every calendar day either index has options (no-trade days 0),
  Rs 50,000 start, the chance of touching Rs 25,000. 1,000 resamples for every variant; 10,000 for the top 10.
- Sign-flip p on the day P&L (`robust.sign_flip_p`'s null, 10,000 flips; 200,000 flips when p < 0.002, so the floor of
  1 / 10,001 cannot block BH).
- BH q: one Benjamini-Hochberg pass over the 2,196 sign-flip p values.

## The rank and the top 10

- Rank every variant by:
  1. years profitable at 2x (descending, 0 - 6);
  2. then BH q (ascending);
  3. then 2x net (descending).
- The top 10 of that list (variants, as they come) get the full eight tests and their neighbours.

## The pass bar (R218's, all must hold, at 2x unless said)

1. Profit in every calendar year 2021 - 2026 at 2x (a year with no trade is not a profit).
2. Walk-forward profit in every block. Per strategy, for each block year Y in 2022, 2023, 2024, 2025, 2026:
   - the variant with the best 2x net on the days before Y (5 trading days' embargo, >= 30 trades) is scored on Y;
   - every block's pick must make money.
3. Ruin from Rs 50,000 touching Rs 25,000 under 10% (10,000 resamples).
4. Permutation: sign-flip p < 0.05 AND random-entry twin p < 0.05. Twins: 200 sets; each real trade is replaced by one on
   the same day and index, with:
   - a decision minute uniform in the strategy's entry window;
   - a random side;
   - the same strike rule and the same premium stop / target and square-off (no index exit);
   - p = `robust.twin_p` at 2x.
5. BH q < 0.10 over all 2,196.
6. Neighbours profitable: `robust.neighbours_ok` over the strategy's grid (every variant one step away on one parameter
   axis, stop or target, makes money at 2x over the span).
7. Look-ahead clean:
   - the study's scramble guard on the strategy's every setting with real data (30-session slices; every index minute and
     the lake context after a random cut replaced by noise; no entry at or before the cut may change);
   - plus `test_r220.py` (all 109 strategies on synthetic sessions, and a leaky control that must be caught).
8. Costs: 1x and 2x net both positive (reported with item 1).

- Survivorship: n/a (index options).
- Paper / forward: n/a unless something passes, and then only as a proposal to Boss (a paper arm or a shadow switch, off by
  default).
- A fail is reported as a fail; no setting is changed after the run to make anything pass.

## Comparison

The four current app strategies' R218 rows (`r218_small_account/results/compare.json`: R51 V3, R72 combo, Liquidity K75,
R52) are shown beside the results, as R218 built them. They are not like for like: other indices, gates and lots.

## Outputs

- `results/all_variants.csv.gz`: every variant, no raw market data.
- `results/top10.json`: the top 10 with the eight tests.
- `results/summary.json`: counts by year and by bar.
- `results/walk_forward.json`: every strategy's walk-forward picks.
- `research/experiments/entries/r220-online-backtest.yaml`: the experiment entry, with `validation:`.
- `visual/r220.html` (built by `visual/r220html.py`):
  - a plain-English verdict;
  - the top 30 with per-year bars;
  - every strategy's best variant;
  - how many variants made money in each year;
  - the four current strategies' R218 row.

## Each strategy's operational rule (from the code's docstrings; R219's wording is in catalog.json)

Common to all:
- Decisions at bar closes; "first" = the day's first such entry.
- Indicators run on one continuous series per index (like a chart), so they are causal.
- Points quoted for NIFTY are x 3.3 on SENSEX.
- "Newly" = the condition holds on this bar and did not on the bar before (an event, not a state).


| id | strategy | data | settings x 9 | rule as coded |
|---|---|---|---:|---|
| S001 | Opening range breakout (ORB) 15-min, 1-min/5-min close | yes | 4 x 9 = 36 | Opening range of or_min minutes (09:15 on); the day's first 5-minute close above its high (CE) or below its low (PE), decided up to 11:30. index_exit or_opposite: a 1-minute close beyond the range's other side. Grid: or_min [15, 30], confirm_tf [5], last_entry ["11:30"], index_exit ["or_opposite", "none"]. |
| S002 | 5-minute ORB (first 5-min candle high/low) | yes | 2 x 9 = 18 | First 5-minute candle's high / low; the first 5-minute close beyond it from 09:20 to last_entry (one trade a day). Index stop: the candle's other side; rr 1: index target one risk (entry close to that side) beyond the entry. Grid: break_on ["close"], max_trades [1], rr [1, null]. |
| S003 | 9:20 high/low marking (BANKNIFTY 'first 5 minutes' setup) | yes | 2 x 9 = 18 | The 09:15-09:19 high / low marked at 09:20; the first 1-minute touch beyond it (break_on 'touch': the minute's high above / low below) up to entry_deadline_min after 09:20. skip_gap_pts_nifty: no trade when the open gaps more than that from the previous close. Index stop: the range's other side. Grid: skip_gap_pts_nifty [null, 100], entry_deadline_min [30]. |
| S004 | First-hour breakout (09:15-10:15 range) with EMA 20/50 trend and RSI guard | yes | 2 x 9 = 18 | First-hour (09:15-10:14) high / low; the first 5-minute close beyond it after 10:15 that passes the filters: ema_filter: EMA20 > EMA50 (5-min) for CE, < for PE; rsi_guard: RSI14 (5-min) <= 70 for CE, >= 30 for PE. Index stop: the first hour's other side. Grid: or_min [60], ema_filter [true, false], rsi_guard [true]. |
| S005 | Opening range reversal / failed ORB fade | yes | 2 x 9 = 18 | Failed opening-range break: after the or_min range, once a 1-minute high has gone above the range high, the first 5-minute close back inside (below the high) buys PE; mirror for the low (CE). First a day. Index stop: a close beyond the failed break's extreme so far; time stop time_stop_min after the fill. Grid: or_min [15, 30], time_stop_min [60]. |
| S006 | First candle 50% retracement entry | yes | 2 x 9 = 18 | First candle of first_tf minutes: green -> CE when a later 1-minute low reaches its 50% level (retrace), red -> PE when a high reaches it. First a day, to 14:30. Index stop: the candle's far end (its low for CE, high for PE). Grid: first_tf [5, 15], retrace [0.5], trend ["first_candle_colour"]. |
| S007 | Open = High / Open = Low (OHOL) | yes | 2 x 9 = 18 | Open = low (CE) / open = high (PE) at check_time, within tol_pct % of the open. Index stop / target index_sl_tp_pct (0.25% / 0.5% from the decision close). Grid: check_time ["09:30", "09:45"], tol_pct [0.02]. |
| S008 | Pre-market / gap-confirmed ORB (GIFT Nifty gap >= 0.4%, pre-open equilibrium) | proxy | 2 x 9 = 18 | Gap-confirmed ORB (GIFT gap proxy: the index's own open gap): the open is >= gap_min_pct % above the previous close AND above the previous day's high (CE side only), or the mirror (PE). Then the first 5-minute close beyond the or_min range on that side, 09:30-13:30. Index stop: the range's other side; clock exit 13:30. Grid: gap_min_pct [0.4, 0.6]. |
| S009 | Last-hour breakout (14:30-15:20): VWAP hold + OR side + RSI 60/40 | proxy | 2 x 9 = 18 | Last-hour breakout (entries allowed after 14:30, PREREG exception): from `start` to 15:05, two 5-minute closes in a row above the TWAP proxy and above the 09:15-09:29 range high, with RSI14 (5-min) >= 60 -> CE; mirror (below, RSI <= 40) -> PE. First a day. Index exit: a 5-minute close back across the TWAP. Square-off 15:15. Grid: start ["14:00", "14:30"], rsi_lv [[60, 40]], vwap_proxy ["twap"]. |
| S010 | 3 PM breakout (afternoon range break, ITM) | yes | 2 x 9 = 18 | 3 PM breakout (entries after 14:30 allowed, PREREG exception): range = 1-minute high / low from range_from to the start time; the first strong 5-minute close (body >= 50% of the bar's range) beyond it from start to 15:10. Index stop: the range's other side. Square-off 15:15. Grid: range_from ["13:30"], start ["14:30", "15:00"]. |
| S011 | Midday trend continuation after 12:00 (noon range break) | yes | 1 x 9 = 9 | Lunch range (range_win, 11:30-12:29 1-minute high / low); morning trend = the 12:30 close against the day's open; the first 5-minute close beyond the range in the trend's direction, 12:30-14:30. Index stop: the range's other side. Grid: range_win [["11:30", "12:30"]], trend_ref ["open"]. |
| S012 | Gap and go (gap holds first 15-30 min -> continuation) | yes | 4 x 9 = 36 | Gap and go: open gap >= gap_pct % (up: CE side). The gap holds: every 1-minute low from 09:20 to hold_min after 09:15 stays above the first 5-minute candle's low (mirror: highs below its high). Then the first 5-minute close beyond the first 15 minutes' extreme, to 11:00. Index stop: the first candle's other side. Grid: gap_pct [0.3, 0.6], hold_min [15, 30], hold_ref ["first_candle"]. |
| S013 | Gap fill / gap fade (target previous close) | yes | 2 x 9 = 18 | Gap fade: /open - previous close/ >= gap_pts_nifty points; after 09:30, the first 15-minute close below the first 15 minutes' low (gap up -> PE) or above their high (gap down -> CE), to 11:30. Index target: the previous close; index stop: 20 points beyond the open. Grid: gap_pts_nifty [50, 100], trigger ["first15_break"], target ["prev_close"]. |
| S014 | Gap-up short (big gap up fails) | yes | 2 x 9 = 18 | Gap-up short: open >= gap_pct % above the previous close; the first 15-minute close below the first 15 minutes' low, 09:30-11:00 -> PE only. Index stop: the day's high so far. Grid: gap_pct [0.8, 1.2]. |
| S015 | Gap-down buy (big gap down, reversal above opening high) | yes | 2 x 9 = 18 | Gap-down buy: open >= gap_pct % below the previous close; the first 15-minute close above the first 15 minutes' high, 09:30-11:00 -> CE only. Index stop: the day's low so far. Grid: gap_pct [0.8, 1.2]. |
| S016 | Monday reversal (fade Friday's >1% move) | yes | 2 x 9 = 18 | Monday reversal: today Monday, the previous session a Friday that moved >= fri_move_pct % (close to close). need_gap_against: Monday's open gaps against Friday's move. Friday up -> PE on the first 15-minute close below the 09:15-09:29 low with RSI14 (15-min) falling; Friday down -> CE mirror. 09:30-12:30. Index stop: the range's other side. Grid: fri_move_pct [1.0], need_gap_against [true, false]. |
| S017 | GIFT Nifty / SGX gap bias (pre-open direction) | no | 0 | not testable (listed above) |
| S018 | Global cues bias (US close / Asia open) | no | 0 | not testable (listed above) |
| S019 | CPR breakout on narrow-CPR days | yes | 2 x 9 = 18 | CPR from yesterday's H L C (P, BC = (H+L)/2, TC = 2P - BC). Narrow day: (top - bottom) / P <= cpr_width_max_pct % (null: any day). The first 5-minute close above the top (CE) or below the bottom (PE), first per side, 09:20-14:30. Index stop: the CPR's other side. Grid: cpr_width_max_pct [0.15, null], confirm ["close"]. |
| S020 | CPR pullback to TC/BC (open above CPR, buy the retest) | yes | 2 x 9 = 18 | CPR pullback: open above the CPR top -> CE on a 5-minute bar whose low touches the top and closes above it; open below the bottom -> PE mirror. need_pivot_rising: today's P above yesterday's (CE) / below (PE). First a day, 09:20-13:00. Index stop: a close beyond the CPR's other side. Grid: tf [5], need_pivot_rising [true, false]. |
| S021 | Camarilla H3/L3 reversal | yes | 2 x 9 = 18 | Camarilla H3 / L3 reversal (yesterday's H L C): open between L3 and H3; a tf bar whose high reaches H3 and closes below it -> PE; low reaches L3 and closes above -> CE. First per side, 09:30-14:30. Index stop: a close beyond H4 (PE) / L4 (CE). Grid: tf [5, 15], stop_ref ["H4L4"]. |
| S022 | Camarilla H4/L4 breakout | yes | 2 x 9 = 18 | Camarilla H4 / L4 breakout: a tf close crossing above H4 -> CE, below L4 -> PE, first per side, 09:20-14:30. Index exit: back inside H3 / L3 (a close below H3 for CE, above L3 for PE). Grid: tf [5, 15], confirm ["close"]. |
| S023 | Standard pivot R1/S1 breakout | yes | 2 x 9 = 18 | Standard pivot R1 / S1 break: n_closes 5-minute closes in a row above R1 (the n-th, after a close not above) -> CE; below S1 -> PE. First per side, 09:20-14:30. Index exit: a close back at the pivot P. Grid: n_closes [1, 2], level ["R1S1"]. |
| S024 | Pivot bounce (P / S1 support, R1 resistance) | yes | 1 x 9 = 9 | Pivot bounce: a 5-minute bar that opens above P or S1, dips to within touch_tol_pct % of it and closes above -> CE; opens below P or R1, reaches within tol and closes below -> PE. 09:30-14:30. Index stop: a close beyond the level by the tolerance. Grid: levels [["P", "S1", "R1"]], touch_tol_pct [0.03]. |
| S025 | Previous-day high / low breakout (PDH/PDL) | yes | 4 x 9 = 36 | Previous-day high / low break: a tf close crossing above PDH (1 + buffer) -> CE, below PDL -> PE (first per side, 09:20-14:30). need_retest: instead, after that break, the first later bar whose low comes back to PDH and closes above it (mirror). Index stop: the breakout (or retest) bar's low (CE) / high (PE). Grid: tf [5, 15], buffer_pct [0.0], need_retest [false, true]. |
| S026 | Previous close (PDC) cross with first-hour trend | yes | 2 x 9 = 18 | Previous close cross: a tf close above the previous close after a close below it -> CE (mirror PE); first a day, 09:30-13:30. Index stop: the day's low so far (CE) / high (PE). Grid: tf [5, 15], first_only [true]. |
| S027 | Fibonacci 61.8% retracement entry (intraday swing, 3-min) | yes | 2 x 9 = 18 | Fibonacci retracement on tf bars: over the previous swing_lookback_bars bars, an up swing (its high after its low, size >= 0.25% of price); the current bar's low reaches the `level` retracement and it closes green above it -> CE; a down swing mirrored -> PE. 09:30-14:30. Index stop: beyond the 78.6% retracement. Grid: level [0.5, 0.618], swing_lookback_bars [20], tf [3]. |
| S028 | Fibonacci of the first hour (38.2% / 61.8% of 09:15-10:15) | yes | 2 x 9 = 18 | Fibonacci of the first hour (09:15-10:14): first hour up (10:14 close above the open) -> CE on the first 5-minute bar after 10:15 whose low reaches the `level` retracement and closes above it; down -> PE mirror. First a day. Index stop: the next Fibonacci level (61.8% for 38.2%, 78.6% for 61.8%). Grid: level [0.382, 0.618]. |
| S029 | Support/resistance flip (resistance turning support) with engulfing | yes | 2 x 9 = 18 | Support / resistance flip (5-min): R = highest high of bars b-lookback .. b-6; some close in b-5 .. b-1 above R (broken); bar b's low comes back to within 0.05% of R, it is a bullish engulfing and closes above R -> CE. Mirror with the lowest low (PE). 09:30-14:30. Index stop: the reversal candle's low (CE) / high (PE). Grid: level_src ["intraday_swing"], lookback_bars [20, 50]. |
| S030 | Round-number / OI-wall level break (00 / 500 strikes) | proxy | 2 x 9 = 18 | Round number: a 5-minute close crossing a multiple of step (NIFTY step_nifty; SENSEX 500 for 100 and 2,000 for 500) upward -> CE, downward -> PE. 09:30-14:30. Index exit: a close back across that level. Grid: step_nifty [100, 500], use_oi_wall [false]. |
| S031 | Supertrend (10,3) flip on 5-min (session strategy) | yes | 4 x 9 = 36 | Supertrend(atr_len, mult) on tf bars: every direction change at a bar close after wait_bars bars of the day -> CE (green) / PE (red), to 14:30. Index exit: the opposite flip. Grid: atr_len [10], mult [2.0, 3.0], tf [5, 15], wait_bars [1]. |
| S032 | Dual Supertrend (fast + slow agree) | yes | 2 x 9 = 18 | Dual Supertrend: the fast one (fast) flips while the slow one (slow) already points the same way -> CE / PE, 09:20-14:30. Index exit: the slow Supertrend turns against the trade. Grid: fast [[10, 2]], slow [[10, 3]], tf [5, 15]. |
| S033 | Multi-timeframe Supertrend (15-min trend, 5-min entry) | yes | 2 x 9 = 18 | Multi-timeframe Supertrend: the 5-minute Supertrend(10, ltf_mult) flips in the direction of the htf-minute Supertrend(7, htf_mult) as of the last completed htf bar -> CE / PE, 09:30-14:30. Index exit: the 5-minute flip back. Grid: htf [15, 60], ltf [5], htf_mult [3], ltf_mult [2]. |
| S034 | EMA 9/21 crossover | yes | 3 x 9 = 27 | EMA fast / slow cross on tf closes -> CE (up) / PE (down), 09:20-14:30. Index stop: the crossover candle's low (CE) / high (PE). Grid: fast [9], slow [21], tf [3, 5, 15]. |
| S035 | EMA 20/50 crossover (AlgoTest template) | yes | 2 x 9 = 18 | EMA 20 / 50 cross on tf closes -> CE / PE, 09:20-14:30. No index exit (premium stop / target, square-off). Grid: pair [[20, 50]], tf [5, 15]. |
| S036 | EMA 4/9/18 triple alignment ('golden crossover') | yes | 2 x 9 = 18 | Triple EMA alignment (emas, 5-min): e1 > e2 > e3 with all three rising, newly true -> CE; mirror -> PE. 09:20-14:30. Index exit: a close beyond the slowest EMA. Grid: emas [[4, 9, 18], [8, 13, 21]], tf [5]. |
| S037 | 5 EMA alert-candle strategy (Power of Stocks) | yes | 2 x 9 = 18 | 5 EMA alert candle (tf): a candle wholly below EMA5 (its high under it) is the buy alert; the next candle's 1-minute high above the alert's high -> CE. Wholly above -> PE on a low break. 09:30-14:30. Index stop: the alert's low (CE) / high (PE); index target rr x that risk from the alert's high / low. Grid: ema [5], tf [5, 15], rr [3]. |
| S038 | 20 EMA bias + pullback continuation | yes | 2 x 9 = 18 | 20 EMA pullback (tf): close above a rising EMA20, the bar's low within touch_tol_pct % of the EMA and a green close -> CE; mirror -> PE (newly true). 09:30-14:30. Index exit: a close through the EMA. Grid: ema [20], tf [5, 15], touch_tol_pct [0.03]. |
| S039 | Moving-average ribbon expansion | yes | 2 x 9 = 18 | EMA ribbon (5-min; 6 EMAs 5, 8, 13, 21, 34, 55): strictly fanned up with fastest - slowest >= spread_min_atr x ATR14, newly (after a bar that was not) -> CE; mirror -> PE. 09:30-14:30. Index exit: a close beyond the ribbon's middle (mean of the 13 and 21 EMAs). Grid: n_emas [6], spread_min_atr [0.25, 0.5]. |
| S040 | Heikin-Ashi trend (no lower wick, 3rd strong candle) | yes | 2 x 9 = 18 | Heikin-Ashi (5-min): the n_strong-th strong green HA candle in a row (body >= 50% of its range, lower wick <= wick_max_body x body) -> CE; red mirror -> PE. 09:20-14:30. Index exit: the first opposite-colour HA candle. Grid: n_strong [2, 3], wick_max_body [0.15], tf [5]. |
| S041 | Heikin-Ashi + WMA + RSI + ADX (QuantInsti EPAT) | yes | 2 x 9 = 18 | Heikin-Ashi + WMA + RSI + ADX (5-min): a strong HA candle (as S040, wick <= 0.15 body), close above WMA(wma), RSI14 > 50 and ADX14 > adx_min, newly all true -> CE; mirror -> PE. 09:30-14:30. Index stop: 2 x ATR14 from the entry close. Grid: wma [20], adx_min [20, 25]. |
| S042 | Parabolic SAR flip with ADX > 25 and DI alignment | yes | 2 x 9 = 18 | Parabolic SAR (sar) on 5-minute bars: price above SAR with +DI > -DI (and ADX14 > adx_min when set), newly true -> CE; mirror -> PE. 09:20-14:30. Index exit: the SAR reverses. Grid: sar [[0.02, 0.2]], adx_min [null, 25]. |
| S043 | ADX / DMI crossover | yes | 4 x 9 = 36 | DMI cross (len, tf): +DI crosses above -DI while ADX > adx_min -> CE; -DI over +DI -> PE. 09:30-14:30. Grid: len [14], adx_min [20, 25], tf [5, 15]. |
| S044 | Ichimoku Kijun break / cloud direction | yes | 2 x 9 = 18 | Ichimoku (9, 26, 52) on tf bars: a close crossing above the Kijun with the close above the cloud (spans as of 26 bars back) and Tenkan > Kijun -> CE; mirror -> PE. 09:30-14:30. Index exit: a close back through the Kijun. Grid: settings [[9, 26, 52]], tf [5, 15], need_cloud [true]. |
| S045 | MACD 12/26/9 signal-line crossover | yes | 4 x 9 = 36 | MACD (set) signal-line cross on tf closes; zero_filter: a CE cross only with MACD above zero, a PE cross only below. 09:30-14:30. Grid: set [[12, 26, 9], [5, 13, 5]], tf [5, 15], zero_filter [true]. |
| S046 | MACD + 18 EMA trend filter (Brain Auto Tech index option intraday) | yes | 1 x 9 = 9 | MACD(12, 26, 9) rising (above the previous bar's) and close above EMA(ema), newly true -> CE; mirror -> PE (5-min). 09:20-14:30. Index exit: the MACD crosses its signal line against the trade. Grid: ema [18], tf [5]. |
| S047 | Donchian / Turtle channel breakout | yes | 1 x 9 = 9 | Donchian (tf): a close above the previous n bars' high -> CE, below their low -> PE (newly). 09:30-14:30. Index exit: a close beyond the previous m bars' opposite extreme. Grid: n [20], m [10], tf [5]. |
| S048 | ATR trailing-stop / Chandelier flip | yes | 2 x 9 = 18 | Chandelier flip (5-min, 22-bar extremes, ATR atr_len x k): the trail direction turns up (a close above the lowest low + k ATR while short) -> CE; turns down -> PE. 09:30-14:30. Index exit: the opposite flip. Grid: atr_len [14], k [2, 3]. |
| S049 | Option-buying strategy 9 EMA + daily pivots (Raj Pandya script) | yes | 2 x 9 = 18 | EMA9 + daily pivot (5-min): the close above EMA(ema) and above the day's pivot P, newly true -> CE; both below -> PE. 09:20-14:30. Index stop: the previous candle's low (CE) / high (PE); target_pts_nifty: index target that many points. Grid: ema [9], target_pts_nifty [20, null]. |
| S050 | Renko brick trend | yes | 2 x 9 = 18 | Renko on 1-minute index closes (box box_pts_nifty points; a reversal needs two boxes): the n_bricks-th brick in a new direction -> CE (up) / PE (down), at that minute. 09:30-14:30. Index exit: the first brick the other way. Grid: box_pts_nifty [15, 25], n_bricks [2]. |
| S051 | RSI 60/40 momentum (cross above 60 -> CE, below 40 -> PE) | yes | 4 x 9 = 36 | RSI(len) on tf closes crossing above the upper level -> CE, below the lower -> PE. 09:30-14:30. Grid: len [14], levels [[60, 40], [55, 45]], tf [5, 15], htf_filter [false]. |
| S052 | RSI 30/70 reversal (fade the extremes) | yes | 4 x 9 = 36 | RSI(len) on tf closes crossing back above 30 -> CE, back below 70 -> PE. 09:30-14:30. Index stop: the lowest low (CE) / highest high (PE) of the last 10 bars. Grid: len [7, 14], levels [[30, 70]], tf [3, 5]. |
| S053 | RSI divergence (3-min, ATM) | yes | 2 x 9 = 18 | RSI divergence (tf, RSI len): over the last s bars against the s before them, a higher high with a lower RSI high (bearish), then a close below the last s bars' low -> PE; a lower low with a higher RSI low, then a close above the last s bars' high -> CE. 10:00-14:30. Index stop: the last s bars' high (PE) / low (CE). Grid: len [14], swing_bars [5, 10], tf [3]. |
| S054 | RSI(2) extremes (Connors) | yes | 2 x 9 = 18 | Connors RSI(2) (5-min): RSI2 falls below the low level while the close is above EMA(trend_ema) -> CE; rises above the high level below the EMA -> PE. 09:30-14:30. Grid: lv [[10, 90]], trend_ema [50, 200]. |
| S055 | Stochastic RSI cross (9,9,3,3) for index scalps | yes | 2 x 9 = 18 | Stochastic RSI (rsi 9, stoch 9, K 3, D 3) on tf closes: %K crosses above 0.2 -> CE, below 0.8 -> PE. 09:30-14:30. Grid: set [[9, 9, 3, 3]], lv [[0.2, 0.8]], tf [3, 5]. |
| S056 | Stochastic (14,3,3) cross out of 20/80 in trend | yes | 2 x 9 = 18 | Stochastic (14, 3, 3) on 5-minute bars: %K crosses above %D below 20 -> CE (with trend_ema: close above EMA50); crosses below above 80 -> PE (close below). 09:30-14:30. Grid: set [[14, 3, 3]], trend_ema [null, 50]. |
| S057 | Williams %R (9-10) with -50 midline, ADX < 25 | yes | 2 x 9 = 18 | Williams %R(len) on 5-minute bars: crosses up through -80 -> CE, down through -20 -> PE; adx_max: only while ADX14 < 25. 09:30-14:30. Grid: len [10], adx_max [25, null]. |
| S058 | CCI(20) +/-100 breakout | yes | 1 x 9 = 9 | CCI(len) on 5-minute bars crossing above +lv -> CE, below -lv -> PE. 09:30-14:30. Grid: len [20], lv [100]. |
| S059 | Bollinger squeeze breakout | yes | 2 x 9 = 18 | Bollinger squeeze (len, sd, tf): the previous bar's band width is the lowest of the last squeeze_lookback bars; this close above the upper band -> CE, below the lower -> PE. 09:15-11:30. Index exit: a close back beyond the squeeze bar's low (CE) / high (PE). Grid: len [20], sd [2.0], squeeze_lookback [50, 100], tf [5]. |
| S060 | Bollinger 5-min band close breakout (AlgoTest #7) | yes | 2 x 9 = 18 | Bollinger(20, sd) 5-minute close breakout: a close above the upper band (newly) -> CE, below the lower -> PE, 09:15 to last_entry. Index stop: half the band width from the entry close. Grid: sd [2.0], last_entry ["11:30", "14:30"]. |
| S061 | Bollinger + RSI confluence reversal | yes | 2 x 9 = 18 | Bollinger(20, 2) + RSI14 (tf): a close below the lower band with RSI < 30 -> CE; above the upper with RSI > 70 -> PE (newly). 09:30-14:30. Index stop: the last 5 bars' low (CE) / high (PE). Grid: rsi_lv [[30, 70]], tf [5, 15]. |
| S062 | Bollinger band walk (pullback to middle band in a walk) | yes | 2 x 9 = 18 | Bollinger band walk (tf): >= n_walk closes at / above the upper band in the previous 10 bars, the middle band above its value 5 bars back, and this bar's low touches the middle band and closes above it -> CE; mirror -> PE. 09:30-14:30. Index exit: a later close beyond the middle band. Grid: n_walk [2], tf [5, 15]. |
| S063 | Bollinger + MACD F&O breakout (mid-week) | yes | 2 x 9 = 18 | Bollinger(20, 2) + MACD(12, 26, 9) on 15-minute bars: a close above the upper band with MACD above its signal, newly -> CE; mirror -> PE. weekday_only false (any non-expiry day). 09:30-14:30. target_pts_nifty: index target. Grid: target_pts_nifty [25, null], weekday_only [false]. |
| S064 | Keltner channel breakout (EMA10, 1.5 ATR) | yes | 4 x 9 = 36 | Keltner (EMA ema, mult x ATR10) on tf bars: a close crossing above the upper band -> CE, below the lower -> PE. 09:30-14:30. Index exit: a close back inside the channel (below the upper band / above the lower). Grid: ema [10, 20], mult [1.5], tf [5, 15]. |
| S065 | TTM squeeze (Bollinger inside Keltner) release | yes | 2 x 9 = 18 | TTM squeeze (tf): Bollinger(20, 2) inside Keltner(20, kc_mult x ATR20) for >= min_squeeze_bars bars, then the first bar out; momentum = close - mean(midpoint of the 20-bar range, SMA20): up -> CE, down -> PE. 09:30-14:30. Index exit: a close beyond the opposite Keltner band. Grid: min_squeeze_bars [3, 6], kc_mult [1.5], tf [5]. |
| S066 | ATR / range-expansion candle breakout (Larry Williams volatility breakout) | yes | 2 x 9 = 18 | Volatility breakout: a 1-minute close at least k x the previous day's range above today's open -> CE (below -> PE), the day's first, 09:20-14:30. Index exit: a close back through the open. Grid: k [0.3, 0.5], range_ref ["prev_range"]. |
| S067 | NR4 / NR7 day -> next-day range breakout | yes | 2 x 9 = 18 | NR4 / NR7: yesterday's range the narrowest of the last n sessions; today the first 5-minute close above yesterday's high -> CE, below its low -> PE. 09:20-14:30. Index stop: yesterday's other side. Grid: n [4, 7], trigger ["prev_hl"]. |
| S068 | Inside bar breakout (intraday 15-min mother bar) | yes | 4 x 9 = 36 | Inside bar (tf): bar b-1 inside bar b-2 (the mother); bar b closes above the mother's high -> CE (ma_filter: and above SMA(20)); below its low -> PE. 09:45-14:30. Index stop: the mother's other side; target target_x x the mother's range from the break level. Grid: tf [5, 15], ma_filter [null, 20], target_x [1.0]. |
| S069 | VWAP side filter: CE above VWAP, PE below (trend) | proxy | 2 x 9 = 18 | VWAP side (TWAP proxy of the typical price from 09:15): the confirm_closes-th 5-minute close in a row above the TWAP (after one below) -> CE; mirror -> PE. 09:30-14:30. Index exit: a close back across the TWAP. Grid: vwap_src ["twap_index"], confirm_closes [1, 2]. |
| S070 | VWAP bounce / pullback in trend (engulfing at VWAP) | proxy | 1 x 9 = 9 | VWAP (TWAP proxy) bounce in trend (5-min): close above the TWAP, the last 6 bars' high above the 6 before (higher highs), the bar's low within touch_tol_pct % of the TWAP, and a bullish engulfing or a rejection (lower wick >= 50% of the range) -> CE; mirror -> PE. 09:45-14:30. Index stop: the pullback bar's low (CE) / high (PE). Grid: vwap_src ["twap_index"], touch_tol_pct [0.03]. |
| S071 | VWAP reclaim / rejection | proxy | 2 x 9 = 18 | VWAP (TWAP) reclaim / rejection (5-min): a close above the TWAP after a close below it, held for hold_bars closes above (the entry at the last) -> CE; the mirror rejection -> PE. 09:45-14:30. Index exit: a close back across. Grid: vwap_src ["twap_index"], hold_bars [1, 2]. |
| S072 | EMA 9 + VWAP ITM option signal | proxy | 1 x 9 = 9 | EMA(ema) of 5-minute closes crossing the TWAP proxy upward -> CE, downward -> PE. 09:30-14:30. Index stop: 1.5 x ATR14 from the entry close. Grid: ema [9], vwap_src ["twap_index"]. |
| S073 | VWAP stretch mean reversion (VWAP bands / ATR distance) | proxy | 2 x 9 = 18 | VWAP (TWAP) stretch (5-min): the close more than k x ATR14 above the TWAP and a red candle -> PE; below and green -> CE. 10:00-14:30. Index target: the TWAP at entry; index stop: beyond the last 3 bars' extreme. Grid: k [2.0, 2.5], vwap_src ["twap_index"]. |
| S074 | Hammer at support (break of hammer high) | yes | 2 x 9 = 18 | Hammer at support (5-min): lower wick >= wick_body x body, upper wick <= body, its low within 0.1% of the zone (zone: the previous day's low, or the previous 20 bars' low) -> CE when a 1-minute high breaks its high within the next bar; the shooting star at resistance mirrored -> PE. 09:30-14:30. Index stop: the hammer's low (CE) / high (PE). Grid: wick_body [2.0], zone ["prev_day_low", "intraday_swing_low"]. |
| S075 | Bullish / bearish engulfing near support / resistance | yes | 2 x 9 = 18 | Engulfing near support (5-min): after a fall (the previous close >= min_prior_move_atr x ATR14 under the highest close of the 5 bars before), a bullish engulfing whose low is within 0.1% of the previous day's low or the previous 20 bars' low (need_zone) -> CE on a 1-minute break of its high within the next bar; mirror -> PE. 09:30-14:30. Index stop: the pattern's low (CE) / high (PE). Grid: need_zone [true], min_prior_move_atr [1.0, 2.0]. |
| S076 | Three-bar reversal | yes | 2 x 9 = 18 | Three-bar reversal (tf): bar 1 red, bar 2 a lower low (at_day_extreme: the day's low so far), bar 3 closes above bar 1's high -> CE; mirror -> PE. 09:30-14:30. Index stop: bar 2's low (CE) / high (PE). Grid: tf [5, 15], at_day_extreme [true]. |
| S077 | Three white soldiers / three black crows | yes | 2 x 9 = 18 | Three white soldiers / black crows (tf): three green bars in a row, each body >= min_body_pct of its range and each close above the last, after a decline (the close before them below the close 5 bars earlier) -> CE; mirror -> PE. 09:30-14:30. Index stop: the first soldier's low (CE) / crow's high (PE). Grid: tf [5, 15], min_body_pct [0.6]. |
| S078 | Marubozu breakout (full-body candle) | yes | 2 x 9 = 18 | Marubozu (tf): body >= body_min of the range and the range >= range_atr x ATR14 (previous bar's); green -> CE on a 1-minute break of its high within the next bar, red -> PE on its low. 09:30-14:30. Index stop: the candle's midpoint. Grid: body_min [0.85], range_atr [1.0, 1.5], tf [5]. |
| S079 | Golden rejection candle (long-wick rejection, next-candle break) | yes | 2 x 9 = 18 | Rejection candle (tf): lower wick >= wick_range of the range with its low the lowest of the last 10 bars (at a level) -> CE on a 1-minute break of its high within the next bar; the upper-wick mirror at a 10-bar high -> PE. 09:30-14:30. Index stop: the rejection's extreme. Grid: wick_range [0.6], tf [5, 15]. |
| S080 | 15-min candle breakout plan (close beyond level, next-candle break, +/-50 pts) | yes | 4 x 9 = 36 | 15-minute candle plan: a 15-minute close beyond the level (first_15_hl: the 09:15-09:29 high / low; swing20: the previous 20 bars' high / low), then a 1-minute break of that candle's high (CE) / low (PE) within the next candle. 09:30-14:30. Index stop: the breakout candle's other extreme; target_pts_nifty: index target from the break level. Grid: level ["first_15_hl", "swing20"], target_pts_nifty [50, null]. |
| S081 | Double top / double bottom neckline break | yes | 2 x 9 = 18 | Double bottom / top (5-min, swings confirmed swing_bars bars later): the last two confirmed swing lows within tol_pct % of each other; a close crossing above the highest high between them (the neckline) -> CE; mirror with swing highs -> PE. 10:00-14:30. Index stop: the pattern's midpoint (between the neckline and the lows). Grid: tol_pct [0.05, 0.1], swing_bars [5]. |
| S082 | Trendline break (with retest) | yes | 2 x 9 = 18 | Trendline break (5-min, swings confirmed swing_bars later): a falling line through the last two confirmed swing highs, extended to this bar; a close crossing above it -> CE (need_retest: instead the first later bar whose low comes back to the line and closes above it). Rising line through two swing lows, mirror -> PE. 10:00-14:30. Index exit: a close back through the line (its value at the entry). Grid: swing_bars [5], need_retest [false, true]. |
| S083 | Darvas box breakout | yes | 2 x 9 = 18 | Darvas box (5-min): the top = the highest high of the previous 2 x box_bars bars, set at least box_bars bars ago (no new high since); the bottom = the lowest low since it; a close above the top -> CE, below the bottom -> PE. 09:45-14:30. Index stop: the box's other side. Grid: box_bars [3, 5], tf [5]. |
| S084 | Flag / pole continuation | yes | 2 x 9 = 18 | Flag (5-min): a pole (the close 4 bars ago minus the close 7 bars ago >= pole_atr x ATR14), then flag_bars bars drifting against it (the last close at or below the flag's first close) inside half the pole; a close above the flag's high -> CE; mirror -> PE. 09:45-14:30. Index stop: the flag's low (CE) / high (PE). Grid: pole_atr [2, 3], flag_bars [4]. |
| S085 | Bull trap / bear trap (failed break of day high/low reclaimed) | yes | 2 x 9 = 18 | Bull / bear trap (5-min): within the last k_bars bars a high went above the level (day_hl: the day's high before those bars; pdh_pdl: the previous day's high) and this bar closes back below it -> PE; the low mirror -> CE. First per side, 10:00-14:30. Index stop: the trap's extreme (the highest high of those bars, CE: lowest low). Grid: level ["day_hl", "pdh_pdl"], k_bars [3]. |
| S086 | Fair value gap (first FVG of the day, retrace entry) | yes | 2 x 9 = 18 | Fair value gap (tf): the day's first 3-candle gap (bullish: this low above the high two bars back, the gap >= min_gap_pct % of price); entered when a later 1-minute low comes back to the gap's top (bullish -> CE; bearish -> PE on a high back to its bottom), within 12 bars. 09:20-14:30. Index stop: candle 1's far side; target rr x risk. Grid: tf [1, 5], min_gap_pct [0.03], rr [2.0]. |
| S087 | Liquidity sweep -> FVG (Silver Bullet style, Indian windows) | yes | 2 x 9 = 18 | Liquidity sweep then FVG (5-min), the course's windows (entries 09:15-10:45 and 13:45-14:30): after a 1-minute low below the level (pdh_pdl: the previous day's low; or15: the 09:15-09:29 low, after 09:30), the first bullish 5-minute FVG, entered when a later 1-minute low returns to its top (within 12 bars) -> CE; the high-side sweep and bearish FVG mirrored -> PE. Index stop: the sweep's extreme (the day's low / high so far). Grid: swing_src ["pdh_pdl", "or15"], tf [5], window ["course_windows"]. |
| S088 | Order block (first return to the block) | yes | 2 x 9 = 18 | Order block (tf): a red bar followed by a green impulse bar (body >= impulse_atr x ATR14) that closes above the previous 10 bars' high (a break of structure) marks the block (the red bar's high / low); the first later 1-minute low back into the block (at or under its high) within 12 bars -> CE; mirror -> PE. 09:30-14:30. Index stop: a close beyond the block's far side. Grid: tf [5, 15], impulse_atr [1.5]. |
| S089 | Break of structure / CHoCH (market structure) | yes | 2 x 9 = 18 | Change of character (5-min, swings of swing_len confirmed later): structure down (the last two confirmed swing highs and lows both falling), then a close above the last swing high -> CE; mirror -> PE. 09:30-14:30. Index stop: a close beyond the last confirmed swing low (CE) / high (PE). Grid: swing_len [3, 5], kind ["choch"], tf [5]. |
| S090 | CISD (change in state of delivery) | yes | 2 x 9 = 18 | CISD (tf): a run of >= min_run red bars ending at the previous bar; this bar closes above the open of the run's first bar -> CE; green-run mirror -> PE. 09:20-14:30. Index stop: the run's extreme. Grid: tf [5], min_run [2, 3]. |
| S091 | Turtle soup (false break of PDH/PDL) | yes | 2 x 9 = 18 | Turtle soup (5-min): a high pokes above PDH by at most max_poke_pct % (the bar's high) and within k_bars bars a close comes back below PDH -> PE; the PDL mirror -> CE. First per side, 09:30-14:30. Index stop: a close beyond the poke's extreme. Grid: k_bars [2], max_poke_pct [0.1, 0.2]. |
| S092 | OI build-up quadrant (long build-up / short covering -> CE) | proxy | 2 x 9 = 18 | OI build-up quadrant (lake: call + put OI at ATM +/- 5): at 15-minute closes, the index change over window_min minutes up (long build-up if OI rose, short covering if it fell) -> CE; down -> PE; an entry when the side changes from the previous bar's. Needs the OI at both ends. 09:45-14:30. Grid: window_min [15, 30], oi_src ["chain_oi_atm5"]. |
| S093 | PCR level (PCR > 1 bullish / < 0.7 bearish) bias | proxy | 2 x 9 = 18 | PCR level (lake OI, ATM +/- 5): the PCR at the last 15-minute close above hi (trend mode -> CE bias) or below lo (-> PE bias), contrarian mode the other way; the bias is taken on the next 5-minute close above the previous 5-minute bar's high (CE) / below its low (PE). First per side, 09:45-14:30. Grid: hi_lo [[1.0, 0.8]], mode ["trend", "contrarian"]. |
| S094 | PCR change (15-min rise -> CE) | proxy | 2 x 9 = 18 | PCR change (lake OI): at 15-minute closes, the PCR up >= d over window_min minutes -> CE (put writing), down >= d -> PE (newly). 09:45-14:30. Grid: d [0.1], window_min [15, 30]. |
| S095 | Call OI unwinding at resistance -> breakout (put OI unwinding at support -> breakdown) | proxy | 2 x 9 = 18 | Call-wall unwinding (lake OI): the call wall (the strike above spot with the most call OI) at the previous 5-minute close has lost >= unwind_pct % of its OI over 15 minutes; this 5-minute close above that strike -> CE. The put wall (below spot) unwinding and a close under it -> PE. 09:45-14:30. Index exit: a close back across the strike. Grid: unwind_pct [10, 20]. |
| S096 | Max-pain drift on expiry (noon above max pain -> PE) | proxy | 2 x 9 = 18 | Max-pain drift (expiry days only, PREREG exception; lake OI at 12:00, ATM +/- 10 strikes): the first 5-minute close from 12:05 to 14:00 with spot more than dist_pct % above max pain -> PE, below -> CE. Square-off 15:05. Grid: dist_pct [0.3, 0.5], need_confirm [false]. |
| S097 | Option-premium breakout (signal on the option's own chart) | no | 0 | not testable (listed above) |
| S098 | VIX filter: buy breakouts only when VIX > 13-14 and rising | proxy | 4 x 9 = 36 | VIX filter: the base strategy's entries (S001: 15-minute OR, 5-minute close, to 11:30, OR-opposite exit; S031: Supertrend(10, 2) on 5-minute bars, flip exit) taken only when India VIX at the decision minute >= vix_min and, with need_rising, above the previous session's last VIX. Missing VIX: no entry. Grid: vix_min [13], need_rising [true, false], base ["S001", "S031"]. |
| S099 | VIX spike -> CE (panic reversal) | proxy | 2 x 9 = 18 | VIX spike: India VIX >= vix_jump_pct % above the previous session's last value, the index below its previous close, and the first 5-minute higher low (this low above the previous bar's, which was the day's low so far) -> CE only. 10:00-14:30. Index stop: a close below the day's low so far. Grid: vix_jump_pct [5, 10]. |
| S100 | VIX regime sizing / skip (VIX < 13 normal, high VIX smaller) | no | 0 | not testable (listed above) |
| S101 | Hero-zero: cheap OTM after 13:30 on expiry day on a breakout | yes | 4 x 9 = 36 | Hero-zero (expiry days only, PREREG exception): from `start` to 14:30 (the source's 15:00 is cut by the account rule; only S009 / S010 may enter later), the first 5-minute close above the day's high so far (before this bar) -> an OTM CE whose premium at the decision minute is inside price_band (the one nearest the band's middle); below the day's low -> OTM PE. Square-off 15:05. Grid: start ["13:30", "14:00"], price_band [[5, 10], [10, 20]], trigger ["day_hl"]. |
| S102 | Gamma blast (expiry 13:30-14:30 high-volume breakout, ATM) | yes | 2 x 9 = 18 | Gamma blast (expiry days only, PREREG exception): from `start` to 14:30, the first 5-minute close beyond the day's high / low so far -> ATM CE / PE. Index stop 50 NIFTY points against the entry close. Square-off 15:05. Grid: start ["13:30", "13:45"], iv_spike [false], strike ["ATM"]. |
| S103 | Expiry-day +10% scalp / expiry ORB | yes | 2 x 9 = 18 | Expiry ORB (expiry days only, PREREG exception): the first 5-minute close beyond the 09:15-09:29 range, 09:30 - 12:00 -> ATM CE / PE, with the strategy's own premium target target_pct % (the grid's target also applies; the first hit wins). Square-off 15:05. Grid: target_pct [10, 20], trigger ["or15"]. |
| S104 | BTST strong close (buy at 15:15, sell next morning) | proxy | 2 x 9 = 18 | BTST (PREREG exception: an overnight NRML hold): at 15:10 the index in the top close_pos of the day's range and up >= day_move_pct % on the day -> CE; bottom (1 - close_pos) and down -> PE. Not on expiry day (the series must exist tomorrow). Sold at the next session's 10:00 open unless a premium stop / target hits first. Grid: close_pos [0.9], day_move_pct [0.5, 1.0]. |
| S105 | Volume breakout (range break on option-volume spike) | proxy | 2 x 9 = 18 | Volume breakout (ATM option volume: CE + PE at the strike nearest the index, each minute): a 5-minute close above the previous n bars' high with that bar's ATM volume >= k x the average of the previous n bars -> CE; below their low -> PE (newly). 09:30-14:30. Index stop: the range's other side. Grid: n [20], k [2.0, 3.0], vol_src ["atm_opt_vol"]. |
| S106 | Momentum burst / big-candle continuation (body >= k x ATR, avoid chasing) | yes | 4 x 9 = 36 | Momentum burst (5-min): a bar with range >= k x ATR14 (previous bars) closing in its top quarter -> CE (bottom quarter -> PE); entry next_break: a 1-minute break of its high within the next bar (stop: its midpoint); half_pullback: a 1-minute low back to its midpoint within the next 6 bars (stop: its low). 09:30-14:30. Grid: k [2.0, 3.0], entry ["next_break", "half_pullback"], tf [5]. |
| S107 | Opening-drive momentum (first 30 min move > x%, ride it) | yes | 4 x 9 = 36 | Opening drive: at `check` the index is >= x_pct % from the open with the close in the top 20% of the day's range so far -> CE (bottom 20%, down -> PE). Index exit: a close back through the open; clock exit 13:30. Grid: x_pct [0.3, 0.5], check ["09:45", "10:15"]. |
| S108 | Scalping 1-min EMA ribbon / Bank Nifty VWAP scalp | proxy | 2 x 9 = 18 | 1-minute scalp: close above the TWAP proxy, EMA9 > EMA21 (1-min), the minute's low touches EMA9 and closes above it, newly -> CE; mirror -> PE. 09:30-14:30. Index stop 10 NIFTY points; index target target_pts_nifty. Grid: target_pts_nifty [10, 20], vwap_src ["twap_index"]. |
| S109 | EMA cross + RSI + ADX autotrade (V2) | yes | 4 x 9 = 36 | EMA 9 / 21 cross (tf) with RSI14 on the trade's side of 50 and ADX14 > adx_min -> CE / PE. 09:30-14:30. Grid: emas [[9, 21]], adx_min [20, 25], tf [5, 15]. |
| S110 | 9/21 EMA + ADX>25 + 1h trend + VWAP + 2 ATR stop (full PDF rule) | proxy | 2 x 9 = 18 | 15-minute EMA 9 / 21 cross with ADX14 > adx_min, the last completed hourly close above its EMA21 (CE) / below (PE) and the close on the TWAP proxy's side. 09:30-14:30. Index stop: atr_stop x ATR14 (15-min) from the entry close. Grid: adx_min [25], atr_stop [1.5, 2.0]. |
| S111 | Supertrend + EMA on Heikin-Ashi 5-min (TunoTrend-style) | yes | 2 x 9 = 18 | Heikin-Ashi 5-minute bars: Supertrend(st) on the HA candles green and the HA close above EMA(ema) of HA closes, newly -> CE; red and below -> PE. 09:30-14:30. Index exit: the HA Supertrend flips. Grid: st [[10, 3]], ema [20, 50]. |
| S112 | Breakout + retest + VWAP algorithm | proxy | 2 x 9 = 18 | Breakout + retest + TWAP (5-min): a close above the previous n bars' high (the level) at bar j; within the next k bars the first bar whose low comes back to within 0.05% of the level and closes above it, on the TWAP's upper side -> CE; mirror -> PE. 09:30-14:30. Index stop: the retest bar's low (CE) / high (PE). Grid: n [12, 24], k [4]. |
| S113 | RSI-SMA crossover + ADX + EMA option buy (ATM weekly, 25-30% stop) | yes | 2 x 9 = 18 | RSI14 crossing above its SMA9 (rsi_sma) on 15-minute bars with ADX14 rising (and > adx_min when set) and the close above EMA20 -> CE; mirror -> PE. 09:30-14:30. Grid: rsi_sma [[14, 9]], adx_min [null, 20]. |

Total: 2196 variants.

## Added after the run (4 Dec 2026, written after the results; nothing above was changed)

- One code bug was found after the first full run: S083 (Darvas box) passed its box top to `from_bars` under the key `t`,
  which overwrote the entries' own decision rows, so it took no trade. The key was renamed (`top` / `bot`); the rule did not
  change. `r220ind.py` now refuses level names that clash with an entry's own fields, and `test_r220.py` has a Darvas test.
  All 2,196 variants were re-run. Only S083's rows (and the q values, which share one BH pass) changed; the top 10 did not.
  The first run's numbers are not used anywhere.
- Five other strategies (S027, S081, S082, S089, S090) stored a level under the key `b` (the entry's bar). They never read
  the bar afterwards, so their trades were right; the key was renamed for safety (same trades).
