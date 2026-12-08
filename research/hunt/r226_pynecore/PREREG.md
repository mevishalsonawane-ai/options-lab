# R226: every PyneCore strategy, as NIFTY / SENSEX option buys (pre-registration)

Written 7 Dec 2026, before any R226 option price was read and before the strategy runs. Research only: nothing in the app
changes.

Boss asked (6 Dec 2026): "test each and every strategies from https://github.com/theonetrade/pynecore-strategies.git, use
multiple agents to test it, for data fetch it from https://drive.google.com/drive/folders/1RMzDhy1DUya9YEkBCkDsL6DDs0h0QG5L".
The brief named the folder `r224_pynecore`; R224 (`r224_stop10`) and R225 (`r225_vcp`) were already taken on the branch, so
this study is R226.

## What was done before this file was committed (honest)

- The repository was cloned outside git (commit at clone time: `--depth 1`, 6 Dec 2026). It is third-party code. Its
  compiled scripts were read as text first: they import only PyneCore, `typing`, `dataclasses`, `enum` and the repo's own
  compiled Pine libraries (no file, shell or network calls). Running them was refused twice by the session's safety check;
  Boss then chose (7 Dec, "1") to run them through PyneCore.
- PyneCore 6.12.1 (`pynesys-pynecore[cli]`, the version the clone's README tested) was installed in a scratch venv.
- Test runs before this file, all on the NIFTY index only, no option price read:
  - SuperTrend STRATEGY (`P5Gu6F8k`) on NIFTY 15 minutes, defaults: PyneCore's own index statistics were seen (978 trades,
    40.4% won, +20,978 index points on 1 unit, its author's sizing, no costs). Also at ATR period 20 (1,050 trades; only the
    count was read) and on 5 minutes (the trade file's line count only).
  - "5min MACD scalp by Joel" (`qN11DuKy`) and "3 Candle Strike" (`zqbs2shU`) on NIFTY 15 / 5 minutes, to check the
    multi-timeframe data files: only that they ran and their trade-file line counts were read.
- The settings plan (`r226run.py plan`, `~/.cache/iraalgo/r226/plan.json`) was made with PyneCore's `--list-data`, which
  writes a script's settings file without running a bar. No result existed when the settings were chosen.
- The strategy list `results/strategies.csv` was written from the files as text (`r226inventory.py`).

## The span, and what has already been read

- 2 Aug 2021 - 13 Nov 2026, every variant. NIFTY options on every day; SENSEX options only from 15 May 2023 (the lake has
  none earlier), so 2021 - Apr 2023 is NIFTY only.
- There is no untouched holdout: R218 - R222 (and R186 - R217 before them) read these years for other rules. None of those
  studies ran these 449 scripts. Because nothing is held out, nothing is chosen by eye: every variant is priced and
  reported, BH runs across all of them, and the bar below asks for profit in every calendar year at 2x and in every
  walk-forward block.
- A pass here would be a candidate for a paper arm or a shadow switch only, never for live use (CLAUDE.md).

## The strategies

- 449 strategy scripts (`scripts/strategy_*.py`: 384 bit-exact, 65 verified against TradingView by PyneSys). One row each in
  `results/strategies.csv`: file, TradingView id and link, title, category, Pine version, licence line, inputs, the main
  input and its neighbours, and what each needs:
  - 105 read volume. The NSE index has no volume (0 on every bar), so these run as published on volume 0. Whatever they do
    then (often no trade) is reported; they are flagged "volume: not the published input".
  - 97 call `request.security` (other timeframes): every timeframe below is supplied from the same 1-minute index. A request
    for another symbol (or a timeframe not listed) fails in PyneCore and is listed as not testable, with its error.
  - 26 import a compiled Pine library (in the clone; run as is). 16 use `lookahead_on` (the scramble test below judges them).
- Licences: the clone is MIT. Each Pine source keeps its TradingView licence (241 carry an MPL-2.0 line, 10 a Creative
  Commons line, the rest none). No third-party code is committed; only names, ids, links and our results.
- The data the published versions were verified on was Gate.io BTC/USDT (README). This study runs them on the NSE index:
  a different instrument, session and volatility. Their "as published" numbers below are therefore context, not a replication.

## Data (outside git)

- The Drive folder is Boss's IraAlgo data lake (public link). Used: `index_1m/index_1m_{NIFTY,SENSEX,INDIAVIX}_2021-2026`
  (2026 joined with its `fill1020-1113` and `gap1113` parts, to 13 Nov 2026) and `options_rolling_1m/opt_{NIFTY,SENSEX}_WEEK_*`
  (ATM -10..+10, 1-minute O H L C V, OI; nearest weekly expiry).
- Options: R51's loader with Amendment A cleaning (`lakeclean`), packed into R218's cubes and read through R220's
  `r220data.Market` (the same code R220 used; rebuilt here from the Drive copy because this container had no cache). NIFTY
  1,309 index days / 1,308 with options / 65,002 contracts; SENSEX 1,306 / 869 / 46,595; India VIX on 1,306 days; SENSEX OI on
  640 days (R220's PREREG states the same 640). R51 / R72's own trade rows (R218 family 5) could not be rebuilt (their caches
  are not in this container); R226 does not use them, and the app-strategy comparison uses R218's committed results.
- Index bars for PyneCore (`r226data.py bars`): 09:15 - 15:29 IST, built per session (no bar spans two sessions), OHLC
  clamped so high >= open/close >= low (3 of 36,204 NIFTY 15-minute bars broke it), volume 0. Chart timeframes 5 and 15
  minutes; other timeframes supplied to `request.security`: 1, 3, 5, 10, 15, 30, 45, 60, 120, 180, 240 minutes, 1D, 1W,
  1M, 3M, 12M (higher bars stamped 09:15 of their calendar start). NIFTY bars from 1 Jan 2021 (warm-up), SENSEX from
  4 Aug 2021 (the lake's first SENSEX minute).

## Settings (every one counted in BH)

- s0: the published defaults (unchanged settings file).
- s1 / s2: the main input x0.5 / x2 (ints rounded, held inside the input's min / max). The main input is chosen by a fixed
  rule (`r226run.main_input`): the first int or float input of default >= 2 whose name or title reads as a length / period
  (len, length, period, lookback, atr, rsi, ema, sma, fast, slow, window, bars, pivot, channel, ...) and not as a date,
  display or sizing field; failing that the first such int input. 404 strategies have one; 45 run at s0 only (3 have only
  one neighbour after the min / max clip). 1,254 settings in all.
- Chart timeframe: 5 and 15 minutes.
- Strike: ATM and 1-ITM (CE one step below the ATM strike, PE one step above).
- Exits: premium stop -20 / -30 / -40 % of the fill x premium target +30 / +60 % / none (R219's trimmed block, R220's).
- Variants = settings x 2 timeframes x 2 strikes x 9 exits = 1,254 x 36 = 45,144. Each variant pools NIFTY and SENSEX.

## From a PyneCore trade to an option trade (signal on the underlying, trade the option)

- PyneCore runs each script unmodified on the index bars with its own broker emulator (its own order types, pyramiding,
  sizing and costs). Only the trade list is used: each trade's entry (bar time T, price P, long / short) and its exit.
- Long -> buy a CE; short -> buy a PE (option buying only). Strike from the index close at the decision minute (ATM: the
  nearest step; 1-ITM one step in the money). The contract is the nearest weekly expiry, held to its own minutes
  (R218 cubes).
- Decision minute (never after the fill, never before the information):
  - a fill at the bar's open (a market order from the previous bar's close): the decision is the previous bar's last
    1-minute row; the option is bought at the fill bar's first minute open. If T is a session's first bar (the signal came
    from the previous session's close), the decision is 09:15's close and the option is bought at 09:16's open (later
    than the index fill, never earlier);
  - any other fill price (a stop or limit filled inside the bar): the first 1-minute row of that bar whose low <= P <= high
    is the decision; the option is bought at the next minute's open. Not found: no trade (counted).
- The strategy's own exit, the same day only, is an index exit (R220's `xrow`): at the bar's open -> sold at that
  minute's open; inside the bar -> the first minute touching the exit price, sold at the next minute's open. An exit on a
  later session is not used (the 15:15 square-off comes first).
- Then R220's simulator (`r220sim.price`, R218's held-contract pricing): next-minute-open fill x FB plus half-spread ticks
  from volume, within 3 minutes else no trade; the premium stop on the minute low; the target at its level; the index
  exit; the square-off at 15:15's open. The first exit hit wins. 2x = R186 SLIP2 (primary), 1x = SLIP1; dated Zerodha
  charges (BSE rates for SENSEX).

## Account rules (R218's, fixed, not tuned; `r218sim.walk`)

- 1 lot, NIFTY and SENSEX index options only, dated lot sizes; one open position at a time across both indices.
- At most 2 trades a day; no new entry once the day's realised 2x net is -Rs 2,000 or worse.
- No entry decided after 14:30; no entry on that index's expiry day; intraday, square-off at 15:15.
- Start capital Rs 50,000; ruin = touching Rs 25,000 (`robust.mc_days`, day resampling).

## Reported for every variant (`results/all_variants.csv.gz`)

Trades, win %, 2x and 1x net, per-year 2x net and trades (2021 - 2026), years profitable, worst trade, worst month, max
drawdown, ruin, NIFTY / SENSEX split, sign-flip p on day P&L (R220's `signflip_p`), BH q across all 45,144 variants.
Plus, per strategy: PyneCore's own index statistics at s0 on both indices and timeframes ("as published": the author's
sizing and costs, on the index, context only, not in BH), the run status (ok / error / timeout, with the error), and the
entry counts.

## The pass bar (all must hold, at 2x)

1. Profit in every calendar year 2021 - 2026 (2021 = Aug - Dec, 2026 = Jan - 13 Nov).
2. Walk-forward profit in every block: per strategy, for each year Y in 2022 - 2026, the strategy's variant with the best
   2x net on the days before 1 Jan Y (5 trading days' embargo, at least 30 trades) is scored on Y (R220's rule).
3. Ruin under 10%.
4. Sign-flip p < 0.05 and random-twin p < 0.05 (200 twins: each real trade replaced by one on the same day and index, the
   decision minute uniform in 09:15 - 14:30, the side at random, the same strike rule, stop, target and square-off).
5. BH q < 0.10 across all 45,144 variants.
6. Neighbours profitable (`robust.neighbours_ok` on the strategy's grid: setting order s1 - s0 - s2, timeframe, strike,
   stop, target).
7. Look-ahead clean (below).
8. 1x and 2x both profitable.

## The eight standard tests (`research/validation/robust.py`) on the top 10

Ranked by years profitable at 2x (desc), BH q (asc), 2x net (desc) (R220's rank). Each of the top 10 gets: costs (1x / 2x);
walk-forward (above); Monte Carlo (`mc_days`: 5 / 50 / 95% final, 50 / 95 / 99% drawdown, ruin); permutation (sign-flip
and twins); overfitting (BH over every variant, neighbours, the count of variants); look-ahead (below); survivorship (n/a:
two indices that exist throughout; the strategy list is every script in the clone, none dropped for its result);
paper / forward test (none yet: a pass could only start as a paper arm or shadow switch).

## Look-ahead scramble (every strategy)

- On NIFTY at 15 minutes and s0: a 140-session slice; at a random cut (session 100 - 135, a random minute), every index
  minute after the cut is replaced by a random walk from the cut's close; every timeframe (chart and `request.security`) is
  rebuilt from the scrambled minutes. PyneCore runs the script on the base slice and on the scrambled slice; every entry
  whose signal bar ended at or before the cut must be the same (time, side, price). Two cuts per strategy. Any change
  fails the strategy's look-ahead test (and its `lookahead_on` use is named).
- The top 10 are also scrambled at their own setting and timeframe.
- Pricing never fills at the signal bar's close (the decision-minute rule above).

## Tests in code (`test_r226.py`)

The decision-minute and exit mapping on hand-made trades; the strike rule; the main-input rule; the settings-file override;
a PyneCore run on synthetic bars against an independent numpy re-implementation of two scripts' signals (SuperTrend
`P5Gu6F8k` and one moving-average cross) on a few hundred bars; the walk and the pass-bar logic; a look-ahead scramble per
strategy (the results of the scramble runs are checked in the test from the stored run files).

## Agents

The 449 strategies are split into four slices (every 4th strategy). Four agents each run their slice through PyneCore with
the shared runner (`r226run.py run k/4`), the scramble runs, and triage the failures; one pooled step (`r226study.py`) then
prices every variant with R220's simulator, runs BH over all 45,144 and the eight tests on the top 10. The agents' results are
checked before reporting.

## Amendment A (7 Dec 2026, before any scramble or strategy run)

The scramble slice keeps every NIFTY minute from 1 Jan 2021 up to the end of its 140-session window (not the 140 sessions
alone): with only 140 sessions the 1M / 3M / 12M files have fewer than two bars and PyneCore refuses them, and long
look-backs (200-day averages) would have no warm-up. The cut is still at session 100 - 135 of the window; everything
after it is scrambled.

## Amendment B (7 Dec 2026, before any option pricing or result was read)

The runner gave PyneCore the daily / weekly / monthly charts only as `1D` / `1W` / `1M`. PyneCore matches a
`request.security` timeframe by its exact text, and Pine scripts ask for `D` / `W` / `M`, so 19 strategies that read the index's own
daily or weekly chart errored ("No OHLCV data found for security context ... timeframe='D'"). The runner now passes both
spellings for the same files (`r226run.SEC_ALIAS`), the 220 cached runs that failed only for this reason were deleted and run again,
and their scramble runs use the same fix. Found by the slice agents from error messages alone; no trade, price or P&L was looked at.
Also fixed: the scramble's `first_diff` now names the first extra entry when one entry list is a longer copy of the other (the
clean / changed verdict itself was already right). Nothing else in the plan changes.

## Amendment C (7 Dec 2026, before any option pricing or result was read)

Three faults reported by the slice agents (from PyneCore's trade rows and the code; no option price or P&L was read), fixed
before the study runs:

1. **Sizes floored to zero.** The index data's TOML said `mincontract = 1`; PyneCore's own default is `0.0001`. Scripts that size
   in cash or percent of a small capital (35 of slice 2's 48 zero-trade strategies) ordered under one unit of the index, which
   PyneCore floored to 0, so they never traded, and partial exits under one unit vanished. The TOML now uses `0.0001`, and every
   run made before the switch is run again (sizes do not reach the option trade: 1 lot is bought; only the entry and exit times,
   which a floor can change, do).
2. **Look-ahead at the bar's close.** With `process_orders_on_close` (40 scripts), market orders fill at the bar's CLOSE, but the
   mapping took the first minute of that bar touching the fill price, which can come before the close. Now such a fill (within
   the tolerance below) is decided on the bar's last minute and bought the minute after; an exit there sells the minute after the
   bar's last minute. Checked on NIFTY 15m: 9,428 of 9,445 such fills sit on the bar's close; 17 fall back to first touch.
3. **One entry, several rows.** Partial take-profits and split closes give several trade rows for one entry (two_take_profits:
   4,956 rows, 2,478 entries). They are now one option buy (same entry time, side and price), exited at the last of its exits,
   when the strategy is flat. Pyramided adds (another time or price) stay separate entries; the account rules (2 trades a day)
   still apply.

Also: the "filled at the bar's open / close" tolerance adds the script's declared `slippage` (ticks of 0.05; 73 scripts declare
one), which PyneCore adds to every market fill. Tests: `test_map_close_fill_with_process_orders_on_close_*`,
`test_map_close_exit_with_poc_*`, `test_map_slippage_tolerance_matches_open`, `test_unique_entries_*`, `test_fill_tol_*`.

## Amendment D (7 Dec 2026, after the scramble, before any option pricing)

The scramble compared the list of entries before the cut row by row. PyneCore lists trades in the order they close and splits
a partial exit into several rows, and both depend on prices after the cut, so 13 of 370 strategies showed a "change" that was only
a reordering (e.g. 14 Jan before 7 Jan) or one entry split differently. The check now compares the unique entries before the cut
in time order (`entries_before`), which is what "no entry before the cut changes" means. It is weaker than the old list check, so a
strategy clean before stays clean; the 13 were run again: all clean. 79 strategies had no entry before either cut to check (66 of
them never trade); they are shown as "not checked", never as clean.

## Amendment E (7 Dec 2026, AFTER the results were read; additions only, nothing re-tuned)

1. **Top 10 strategies.** The pre-registered "top 10 by the rank" turned out to be ten variants of one strategy (Hybrid: RSI +
   Breakout + Dashboard, setting s1). The same eight tests were therefore also run on the best variant (same rank) of each of
   the ten best strategies (`r226study.py strategies` -> `results/top10_strategies.json`). The pre-registered top 10 and every
   count are kept as they were. Two strategies passed all eight: Hybrid: RSI + Breakout + Dashboard and VoVix DEVMA.
2. **Minute-accurate fills (bar magnifier).** Both passes take nearly all exits from a tight ATR trailing stop filled inside a
   15-minute bar, where PyneCore (like TradingView without its bar magnifier) must assume the order of the bar's high and low.
   Each top-10 strategy's best variant was re-run in PyneCore with `use_bar_magnifier=True` on the 1-minute index (chart still
   at its 5 / 15 minutes; the only change to the script is that one argument of its strategy() declaration) and priced exactly
   as before (`r226magnifier.py` -> `results/magnifier.json`). Both passes lose money in every year once filled minute by
   minute (VoVix: the same 1,098 + 1,013 entries, only the exits move; its average index gain per trade falls from +14.25 to
   +3.33 points). This was added after the results as a check of the fills, not as a gate chosen to fail anything; it is
   reported beside the pre-registered verdict, which it overrides for the conclusion: no winner.

## Amendment F (7 Dec 2026, after the results; a data-setup fault, fixed and re-run)

Five strategies "could not run" only because the data files declared a Monday - Friday market while the index data holds six
special weekend sessions (Sat 20 Jan, 2 Mar and 18 May 2024; budget days Sat 1 Feb 2025 and Sun 1 Feb 2026; Muhurat Sun 8 Nov
2026): PyneCore's request.security rejected those bars ("the child's chart bar stream diverged from the bar loop's"). The data
files now open every day of the week (`r226data.toml_text`), the 60 failed runs of the five (Breakout Trend Follower, MA
Candles Supertrend, MTF Trailing SL, TrendMaster Pro 2.3, x48 MA Type Cross) and their scrambles were run again, and the whole
study (one BH pass over all 45,144 variants, the top 10, the top 10 strategies, the bar magnifier for any new top-10 strategy)
was run again. The other 435 strategies were not re-run: the weekend bars were in their data all along, and only the calendar
label of six days changed. The triage now names the exception line of an error, not the trailing warning.

## Amendment G (8 Dec 2026, after the results; review fixes, re-priced)

A deep review before merging found two faults in this study's code. Both are fixed, tested and the study re-priced:

1. **Close fills checked in the wrong order (look-ahead).** For the 40 scripts with process_orders_on_close, a fill at a bar's
   close was first compared with the bar's open; when the close price was also within the tolerance of the open, the trade
   was decided on the minute before the bar, a bar before its signal existed (exits likewise sold at the bar's open). The
   close is now checked first for these scripts (`map_trades`), then the open, then the first touching minute. All 45,144
   variants were priced again (one BH pass), and both top-10 test sets were run again. No top-10 strategy uses the flag.
2. **The look-ahead gate could pass with nothing checked.** A scramble that compared no entries was counted as clean. The gate
   now needs at least one entry compared in each scramble (`lookahead_ok`), and the page shows "not checked" for such
   strategies instead of "clean".

Also: the shared `robust.bh` counts a missing p as 1 (one NaN used to make every q NaN; no committed result had one), and
`validate.py` refuses a `validation:` block that is not a mapping instead of crashing. Known limit, stated not fixed: the
scramble compares entries only, from 2021 to its cut; a daily or weekly look-ahead leak shows only in entries on the cut day,
so its power against such leaks is low (the bar magnifier and the walk-forward are the stronger checks here).
