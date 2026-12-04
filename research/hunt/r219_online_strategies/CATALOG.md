# R219: catalogue of online option-buying strategies for Indian indices

Written 4 Dec 2026. Research only, nothing in the app changes. Boss asked for more than Donchian strategies: "find all indian options buying
strategies online, and test each and every strategies, with multiple parameters changes also". This is the first half, the catalogue. Another
study will backtest it with the R218 engine (`research/hunt/r218_small_account`: NIFTY / SENSEX 1-minute index and option data, 1 lot, 15:15
square-off, premium stops, 1x / 2x costs). No number in this file is a result: every win rate quoted is the source's own claim, unverified.

Machine-readable twin: `catalog.json` (same ids, rules, grids, data flags, repo verdicts).

## How it was built

- Searched Indian broker blogs (Zerodha Varsity / Z-Connect, Upstox, Angel One, Dhan, Fyers, 5paisa, Groww, Kotak, Sahi, mStock, Bajaj),
  AlgoTest / Tradetron / StockMock pages, OneTradeJournal's strategy library, Elearnmarkets, TradingView ideas and scripts for NIFTY /
  BANKNIFTY / SENSEX, and course / video write-ups. Reddit (r/IndianStreetBets) gave only option-selling posts, none kept.
- Kept only INTRADAY or short-swing OPTION-BUYING rules on Indian indices. Option selling, straddle / strangle selling, net-short spreads and
  long-term investing were dropped. Rules from several sources were merged into one entry listing every URL.
- Signal source: every entry is read on the index, then the option is bought (CLAUDE.md, 14 Oct). S097 reads the option's own chart: it is
  listed, labelled, and excluded from the search.
- Most online rules are loose ("strong candle", "good volume"). Where a rule was vague the grid turns the vague word into a parameter; the
  source's own wording is kept in the rules.
- Repo check: `research/experiments/entries` was searched for each name; matching entry ids and their verdicts are listed. A match is the same
  or a near rule, usually on other spans, indices or exits.

## Data we have (what decides testable / proxy / no)

- R218 cubes (`~/.cache/iraalgo/r218`): NIFTY and SENSEX index 1-minute OHLC (no volume), option 1-minute OHLC + volume for the nearest weekly
  series, strikes within 12 steps, Aug 2021 - Nov 2026 (SENSEX options from 15 May 2023), expiry-day flags, previous-day high / low.
- Dhan lake (outside the cubes, needs a join): INDIAVIX 1-minute, option files with `oi` and `iv`, index futures 1-minute (`fut_1m`, volume / OI).
- Not held: GIFT Nifty / SGX, pre-open auction prices, foreign indices, news.
- `yes` = the R218 cubes alone; `proxy` = a stand-in (TWAP for VWAP, option or futures volume) or a lake join (OI, PCR, VIX, IV), or a rule
  outside R218's account rules (overnight); `no` = not testable or excluded.
- Two R218 account rules collide with some families: no entry after 14:30 (S009 last hour, S010 3 PM) and no entry on expiry day (S096,
  S101-S103). The backtest must open those windows for those families only, and say so.

## Counts

- Strategies: **113** (S001-S113).
- By category: trend-indicator 20, pivot-level 12, price-action 12, volatility 10, opening-range 8, oscillator 8, smc-ict 6, option-chain 6, vwap 5, combo 5, gap 4, expiry 4, momentum-volume 4, time-of-day 3, calendar 3, vix 3.
- Testable with our data: yes 89, proxy 20, no 4.
- Already tested in repo research: 98 of 113 (76 with the same or nearly the same entry rule, 22 only as a
  filter, mirror or related rule). Their verdicts are almost all `rejected`; the exceptions are R16 (descriptive, max pain, adopted as a
  finding), R53 GB13 (inconclusive, on gold), R104's bull / bear trap (proposed, never run) and R51 / R72 (app arms that failed the gates).
  A re-test under R218's rules is still a new test and counts in the Benjamini-Hochberg family.

## Variant budget

- Exit block, full: premium stop [-20, -30, -40] % x premium target [30, 60, 100, None] % (None = hold to the
  strategy's own exit or 15:15) x strike ['ATM', 'ITM1'] = 24 exits per signal setting.
- Full grids as published (signal settings x 24 exits), summed over all 113 strategies: **24,840 variants**. Far too many to
  test honestly.
- Trimmed grid (proposed): each strategy keeps 1-8 signal settings around the published default, and the exit block is cut to stop
  [-20, -30, -40] % x target [30, 60, None] % x ATM = 9 exits. Sum over the 109
  testable strategies: **2,196 variants**. The trimmed grid is in each section and in `catalog.json` (`param_grid_trimmed`).
- A parameter left out of a trimmed grid is held at the first value of its full grid.
- Every variant counts in the BH family, and each finalist must pass the eight standard tests (`research/validation/robust.py`).

## Summary table

| id | category | strategy | data | full | trimmed | repo verdict |
|---|---|---|---|---:|---:|---|
| S001 | opening-range | Opening range breakout (ORB) 15-min, 1-min/5-min close | yes | 3,456 | 36 | rejected |
| S002 | opening-range | 5-minute ORB (first 5-min candle high/low) | yes | 576 | 18 | rejected |
| S003 | opening-range | 9:20 high/low marking (BANKNIFTY 'first 5 minutes' setup) | yes | 192 | 18 | close variant rejected |
| S004 | opening-range | First-hour breakout (09:15-10:15 range) with EMA 20/50 trend and RSI guard | yes | 288 | 18 | rejected |
| S005 | opening-range | Opening range reversal / failed ORB fade | yes | 288 | 18 | rejected |
| S006 | opening-range | First candle 50% retracement entry | yes | 288 | 18 | not tested |
| S007 | opening-range | Open = High / Open = Low (OHOL) | yes | 432 | 18 | rejected |
| S008 | opening-range | Pre-market / gap-confirmed ORB (GIFT Nifty gap >= 0.4%, pre-open equilibrium) | proxy | 72 | 18 | related gap and ORB filters rejected |
| S009 | time-of-day | Last-hour breakout (14:30-15:20): VWAP hold + OR side + RSI 60/40 | proxy | 192 | 18 | rejected |
| S010 | time-of-day | 3 PM breakout (afternoon range break, ITM) | yes | 96 | 18 | rejected |
| S011 | time-of-day | Midday trend continuation after 12:00 (noon range break) | yes | 96 | 9 | rejected |
| S012 | gap | Gap and go (gap holds first 15-30 min -> continuation) | yes | 384 | 36 | rejected |
| S013 | gap | Gap fill / gap fade (target previous close) | yes | 384 | 18 | rejected |
| S014 | gap | Gap-up short (big gap up fails) | yes | 72 | 18 | rejected |
| S015 | gap | Gap-down buy (big gap down, reversal above opening high) | yes | 72 | 18 | mirror rejected |
| S016 | calendar | Monday reversal (fade Friday's >1% move) | yes | 144 | 18 | not tested |
| S017 | calendar | GIFT Nifty / SGX gap bias (pre-open direction) | no | 48 | 0 | not tested |
| S018 | calendar | Global cues bias (US close / Asia open) | no | 48 | 0 | rejected |
| S019 | pivot-level | CPR breakout on narrow-CPR days | yes | 240 | 18 | rejected |
| S020 | pivot-level | CPR pullback to TC/BC (open above CPR, buy the retest) | yes | 96 | 18 | rejected |
| S021 | pivot-level | Camarilla H3/L3 reversal | yes | 96 | 18 | rejected |
| S022 | pivot-level | Camarilla H4/L4 breakout | yes | 96 | 18 | not tested |
| S023 | pivot-level | Standard pivot R1/S1 breakout | yes | 96 | 18 | rejected |
| S024 | pivot-level | Pivot bounce (P / S1 support, R1 resistance) | yes | 144 | 9 | pivot used as a filter, rejected |
| S025 | pivot-level | Previous-day high / low breakout (PDH/PDL) | yes | 288 | 36 | rejected |
| S026 | pivot-level | Previous close (PDC) cross with first-hour trend | yes | 96 | 18 | not tested |
| S027 | pivot-level | Fibonacci 61.8% retracement entry (intraday swing, 3-min) | yes | 288 | 18 | rejected |
| S028 | pivot-level | Fibonacci of the first hour (38.2% / 61.8% of 09:15-10:15) | yes | 48 | 18 | related |
| S029 | pivot-level | Support/resistance flip (resistance turning support) with engulfing | yes | 96 | 18 | rejected |
| S030 | pivot-level | Round-number / OI-wall level break (00 / 500 strikes) | proxy | 144 | 18 | rejected |
| S031 | trend-indicator | Supertrend (10,3) flip on 5-min (session strategy) | yes | 1,728 | 36 | rejected |
| S032 | trend-indicator | Dual Supertrend (fast + slow agree) | yes | 192 | 18 | rejected |
| S033 | trend-indicator | Multi-timeframe Supertrend (15-min trend, 5-min entry) | yes | 384 | 18 | rejected |
| S034 | trend-indicator | EMA 9/21 crossover | yes | 864 | 27 | rejected |
| S035 | trend-indicator | EMA 20/50 crossover (AlgoTest template) | yes | 144 | 18 | rejected |
| S036 | trend-indicator | EMA 4/9/18 triple alignment ('golden crossover') | yes | 72 | 18 | related EMA settings rejected |
| S037 | trend-indicator | 5 EMA alert-candle strategy (Power of Stocks) | yes | 192 | 18 | not tested |
| S038 | trend-indicator | 20 EMA bias + pullback continuation | yes | 288 | 18 | rejected |
| S039 | trend-indicator | Moving-average ribbon expansion | yes | 96 | 18 | rejected |
| S040 | trend-indicator | Heikin-Ashi trend (no lower wick, 3rd strong candle) | yes | 288 | 18 | rejected |
| S041 | trend-indicator | Heikin-Ashi + WMA + RSI + ADX (QuantInsti EPAT) | yes | 96 | 18 | related HA rejected |
| S042 | trend-indicator | Parabolic SAR flip with ADX > 25 and DI alignment | yes | 144 | 18 | not tested |
| S043 | trend-indicator | ADX / DMI crossover | yes | 288 | 36 | rejected |
| S044 | trend-indicator | Ichimoku Kijun break / cloud direction | yes | 192 | 18 | not tested |
| S045 | trend-indicator | MACD 12/26/9 signal-line crossover | yes | 288 | 36 | rejected |
| S046 | trend-indicator | MACD + 18 EMA trend filter (Brain Auto Tech index option intraday) | yes | 48 | 9 | related rejected |
| S047 | trend-indicator | Donchian / Turtle channel breakout | yes | 288 | 9 | R51 / R72 run in the app but failed the gates; lost in every unseen year 2021-24 |
| S048 | trend-indicator | ATR trailing-stop / Chandelier flip | yes | 96 | 18 | inconclusive |
| S049 | trend-indicator | Option-buying strategy 9 EMA + daily pivots (Raj Pandya script) | yes | 144 | 18 | not tested |
| S050 | trend-indicator | Renko brick trend | yes | 240 | 18 | rejected |
| S051 | oscillator | RSI 60/40 momentum (cross above 60 -> CE, below 40 -> PE) | yes | 576 | 36 | rejected |
| S052 | oscillator | RSI 30/70 reversal (fade the extremes) | yes | 288 | 36 | rejected |
| S053 | oscillator | RSI divergence (3-min, ATM) | yes | 192 | 18 | rejected |
| S054 | oscillator | RSI(2) extremes (Connors) | yes | 96 | 18 | rejected |
| S055 | oscillator | Stochastic RSI cross (9,9,3,3) for index scalps | yes | 192 | 18 | not tested |
| S056 | oscillator | Stochastic (14,3,3) cross out of 20/80 in trend | yes | 96 | 18 | rejected |
| S057 | oscillator | Williams %R (9-10) with -50 midline, ADX < 25 | yes | 216 | 18 | not a test |
| S058 | oscillator | CCI(20) +/-100 breakout | yes | 96 | 9 | rejected |
| S059 | volatility | Bollinger squeeze breakout | yes | 288 | 18 | rejected |
| S060 | volatility | Bollinger 5-min band close breakout (AlgoTest #7) | yes | 96 | 18 | rejected |
| S061 | volatility | Bollinger + RSI confluence reversal | yes | 96 | 18 | rejected |
| S062 | volatility | Bollinger band walk (pullback to middle band in a walk) | yes | 96 | 18 | not tested |
| S063 | volatility | Bollinger + MACD F&O breakout (mid-week) | yes | 192 | 18 | not tested |
| S064 | volatility | Keltner channel breakout (EMA10, 1.5 ATR) | yes | 192 | 36 | not tested |
| S065 | volatility | TTM squeeze (Bollinger inside Keltner) release | yes | 192 | 18 | rejected |
| S066 | volatility | ATR / range-expansion candle breakout (Larry Williams volatility breakout) | yes | 144 | 18 | rejected |
| S067 | volatility | NR4 / NR7 day -> next-day range breakout | yes | 96 | 18 | rejected |
| S068 | volatility | Inside bar breakout (intraday 15-min mother bar) | yes | 192 | 36 | rejected |
| S069 | vwap | VWAP side filter: CE above VWAP, PE below (trend) | proxy | 144 | 18 | rejected |
| S070 | vwap | VWAP bounce / pullback in trend (engulfing at VWAP) | proxy | 144 | 9 | rejected |
| S071 | vwap | VWAP reclaim / rejection | proxy | 96 | 18 | rejected |
| S072 | vwap | EMA 9 + VWAP ITM option signal | proxy | 144 | 9 | rejected |
| S073 | vwap | VWAP stretch mean reversion (VWAP bands / ATR distance) | proxy | 72 | 18 | rejected |
| S074 | price-action | Hammer at support (break of hammer high) | yes | 144 | 18 | rejected |
| S075 | price-action | Bullish / bearish engulfing near support / resistance | yes | 96 | 18 | rejected |
| S076 | price-action | Three-bar reversal | yes | 96 | 18 | rejected |
| S077 | price-action | Three white soldiers / three black crows | yes | 144 | 18 | rejected |
| S078 | price-action | Marubozu breakout (full-body candle) | yes | 192 | 18 | body filter on R72 rejected |
| S079 | price-action | Golden rejection candle (long-wick rejection, next-candle break) | yes | 144 | 18 | rejected |
| S080 | price-action | 15-min candle breakout plan (close beyond level, next-candle break, +/-50 pts) | yes | 216 | 36 | related |
| S081 | price-action | Double top / double bottom neckline break | yes | 96 | 18 | rejected |
| S082 | price-action | Trendline break (with retest) | yes | 144 | 18 | rejected |
| S083 | price-action | Darvas box breakout | yes | 96 | 18 | rejected |
| S084 | price-action | Flag / pole continuation | yes | 144 | 18 | rejected |
| S085 | price-action | Bull trap / bear trap (failed break of day high/low reclaimed) | yes | 144 | 18 | proposed |
| S086 | smc-ict | Fair value gap (first FVG of the day, retrace entry) | yes | 288 | 18 | rejected |
| S087 | smc-ict | Liquidity sweep -> FVG (Silver Bullet style, Indian windows) | yes | 288 | 18 | rejected |
| S088 | smc-ict | Order block (first return to the block) | yes | 96 | 18 | rejected |
| S089 | smc-ict | Break of structure / CHoCH (market structure) | yes | 192 | 18 | rejected |
| S090 | smc-ict | CISD (change in state of delivery) | yes | 96 | 18 | rejected |
| S091 | smc-ict | Turtle soup (false break of PDH/PDL) | yes | 144 | 18 | rejected |
| S092 | option-chain | OI build-up quadrant (long build-up / short covering -> CE) | proxy | 96 | 18 | rejected |
| S093 | option-chain | PCR level (PCR > 1 bullish / < 0.7 bearish) bias | proxy | 96 | 18 | rejected |
| S094 | option-chain | PCR change (15-min rise -> CE) | proxy | 144 | 18 | rejected |
| S095 | option-chain | Call OI unwinding at resistance -> breakout (put OI unwinding at support -> breakdown) | proxy | 72 | 18 | rejected |
| S096 | option-chain | Max-pain drift on expiry (noon above max pain -> PE) | proxy | 96 | 18 | R16 descriptive |
| S097 | option-chain | Option-premium breakout (signal on the option's own chart) | no | 24 | 0 | rejected |
| S098 | vix | VIX filter: buy breakouts only when VIX > 13-14 and rising | proxy | 288 | 36 | rejected |
| S099 | vix | VIX spike -> CE (panic reversal) | proxy | 96 | 18 | rejected |
| S100 | vix | VIX regime sizing / skip (VIX < 13 normal, high VIX smaller) | no | 72 | 0 | rejected |
| S101 | expiry | Hero-zero: cheap OTM after 13:30 on expiry day on a breakout | yes | 432 | 36 | rejected |
| S102 | expiry | Gamma blast (expiry 13:30-14:30 high-volume breakout, ATM) | yes | 192 | 18 | rejected |
| S103 | expiry | Expiry-day +10% scalp / expiry ORB | yes | 96 | 18 | rejected |
| S104 | expiry | BTST strong close (buy at 15:15, sell next morning) | proxy | 96 | 18 | rejected |
| S105 | momentum-volume | Volume breakout (range break on option-volume spike) | proxy | 288 | 18 | rejected |
| S106 | momentum-volume | Momentum burst / big-candle continuation (body >= k x ATR, avoid chasing) | yes | 288 | 36 | rejected |
| S107 | momentum-volume | Opening-drive momentum (first 30 min move > x%, ride it) | yes | 144 | 36 | rejected |
| S108 | momentum-volume | Scalping 1-min EMA ribbon / Bank Nifty VWAP scalp | proxy | 72 | 18 | rejected |
| S109 | combo | EMA cross + RSI + ADX autotrade (V2) | yes | 192 | 36 | rejected |
| S110 | combo | 9/21 EMA + ADX>25 + 1h trend + VWAP + 2 ATR stop (full PDF rule) | proxy | 96 | 18 | rejected |
| S111 | combo | Supertrend + EMA on Heikin-Ashi 5-min (TunoTrend-style) | yes | 96 | 18 | related rejected |
| S112 | combo | Breakout + retest + VWAP algorithm | proxy | 144 | 18 | not tested |
| S113 | combo | RSI-SMA crossover + ADX + EMA option buy (ATM weekly, 25-30% stop) | yes | 96 | 18 | not tested |

## Strategies

### S001 Opening range breakout (ORB) 15-min, 1-min/5-min close

- Category: opening-range. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/fifteen-minute-orb-strategy>, <https://dhan.co/blog/trading-strategies/opening-range-breakout-strategy.md>, <https://www.angelone.in/knowledge-center/online-share-trading/opening-range-breakout-strategy>, <https://www.5paisa.com/stock-market-guide/online-trading/opening-range-breakout-strategy>, <https://in.tradingview.com/script/afVqYlou-Opening-Range-Breakout/>
- Entry: candle close above the 09:15-09:30 high (long) or below its low (short). Direction: up-break -> CE, down-break -> PE.
- Timeframe: OR 15 min; trigger on 1-min or 5-min close. Window: entry 09:30 - 11:30 (some: any time). Strike: ATM or 1-ITM.
- Stop: opposite side of the OR (or its midpoint on wide ranges). Target / trail: 1:1 to 1:3 of OR height; trail under 15-min swing lows. Exit: 13:30 (OTJ) or square-off.
- Grid (as published, signal part): or_min = [5, 15, 30, 60]; confirm_tf = [1, 5]; last_entry = ["10:30", "11:30", "14:30"]; max_or_pct = [null, 0.6]; index_exit = ["or_opposite", "or_mid", "none"]. Full variants with the exit block: 3,456.
- Trimmed grid: or_min = [15, 30]; confirm_tf = [5]; last_entry = ["11:30"]; index_exit = ["or_opposite", "none"]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (OR, closes and premium all in the cubes; R218 family 1 already has an ORB scan).
- Source claims (unverified): OTJ: directional mornings run 150-300 BANKNIFTY points (no sample).
- Repo (direct (same or nearly the same entry rule)): r92-r-orb, r154-e1-nifty-a, r154-e1-sensex-a, r168-orb-finnifty-a, R218 family ORB; rejected (R92, R154, R168; ~940 ORB entries rejected).

### S002 5-minute ORB (first 5-min candle high/low)

- Category: opening-range. Signal source: the index.
- Sources: <https://www.groww.in/blog/5-minute-orb-system-for-option-scalping>, <https://www.mstock.com/articles/5-minute-orb-strategy>
- Entry: underlying breaks the first 5-min candle's high / low. Direction: high break -> ATM CE, low break -> ATM PE.
- Timeframe: 5 min. Window: after 09:20; 1-2 trades a day. Strike: ATM or ITM (no OTM).
- Stop: other side of the first candle (option: its first-candle low). Target / trail: 1:1 or 1:2 RR; option target 2x first-candle range. Exit: exit when momentum fades / square-off.
- Grid (as published, signal part): break_on = ["touch", "close"]; max_trades = [1, 2]; rr = [1, 2, null]; last_entry = ["10:15", "12:00"]. Full variants with the exit block: 576.
- Trimmed grid: break_on = ["close"]; max_trades = [1]; rr = [1, null]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (first candle from index minutes).
- Source claims (unverified): 'works pretty well' (no data).
- Repo (direct (same or nearly the same entry rule)): r92-r-orb, r23-vol40; rejected (OR-length sweep in R92).

### S003 9:20 high/low marking (BANKNIFTY 'first 5 minutes' setup)

- Category: opening-range. Signal source: the index.
- Sources: <https://en.rattibha.com/thread/1648182073147142145>, <https://in.tradingview.com/chart/BANKNIFTY/gWhHigEK-Bank-Nifty-1st-15-Minutes-Setup-The-Secret-Timing-of-Big-Players/>
- Entry: mark the day high/low at 09:20; trade the first break, ideally within 20-30 min. Direction: break up -> CE, down -> PE.
- Timeframe: 1-min/5-min. Window: 09:20 - ~09:50. Strike: ATM.
- Stop: other side of the 09:20 range. Target / trail: not stated (trail). Exit: not stated.
- Grid (as published, signal part): skip_gap_pts_nifty = [null, 100]; entry_deadline_min = [30, 60]; break_on = ["touch", "close1m"]. Full variants with the exit block: 192.
- Trimmed grid: skip_gap_pts_nifty = [null, 100]; entry_deadline_min = [30]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): large option-buying profits credited to a trader (marketing).
- Repo (near (as a filter, mirror or related rule)): r92-r-orb, r23-vol40; close variant rejected (R92 OR length).

### S004 First-hour breakout (09:15-10:15 range) with EMA 20/50 trend and RSI guard

- Category: opening-range. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/first-hour-breakout-strategy>, <https://onetradejournal.com/strategies/expiry-day-strategy>
- Entry: break of the first-hour high/low; EMA20>EMA50 for longs; RSI(14) not >70 for longs / <30 for shorts. Direction: up -> CE, down -> PE.
- Timeframe: 5 min. Window: after 10:15. Strike: not stated (ATM).
- Stop: not stated (OR opposite). Target / trail: not stated. Exit: square-off.
- Grid (as published, signal part): or_min = [45, 60, 75]; ema_filter = [true, false]; rsi_guard = [true, false]. Full variants with the exit block: 288.
- Trimmed grid: or_min = [60]; ema_filter = [true, false]; rsi_guard = [true]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (volume filter (20% above average) cannot be applied on the index: dropped or replaced by option volume).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r92-r-orb, r23-va60-15m; rejected (OR length incl. 60 min).

### S005 Opening range reversal / failed ORB fade

- Category: opening-range. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/opening-range-reversal-strategy>
- Entry: price trades beyond the 15-min OR, then a 5-min candle closes back inside. Direction: failed up-break -> PE, failed down-break -> CE.
- Timeframe: OR 15 min, trigger 5 min. Window: after 09:30. Strike: ATM.
- Stop: beyond the failed-break wick. Target / trail: opposite side of the OR, half off, trail; 1:2. Exit: time stop 45-60 min.
- Grid (as published, signal part): or_min = [15, 30]; time_stop_min = [45, 60, null]; min_or_pct = [null, 0.3]. Full variants with the exit block: 288.
- Trimmed grid: or_min = [15, 30]; time_stop_min = [60]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): worked example only (BANKNIFTY 5 May 2025).
- Repo (direct (same or nearly the same entry rule)): r92-r-fade, r92-t-fade-first; rejected (R92 Range Fade).

### S006 First candle 50% retracement entry

- Category: opening-range. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/BANKNIFTY/2l8enepa-The-Sicilian-Defense-Two-Variations/>
- Entry: if the first candle is too big for the breakout's risk-reward, place the order at 50% of the first candle in the trend's direction. Direction: first candle green / trend up -> CE at 50%; red -> PE.
- Timeframe: 5 or 15 min. Window: after the first candle. Strike: ATM.
- Stop: first candle's far end. Target / trail: not stated (1:2). Exit: square-off.
- Grid (as published, signal part): first_tf = [5, 15]; retrace = [0.382, 0.5, 0.618]; trend = ["first_candle_colour", "prev_day_close"]. Full variants with the exit block: 288.
- Trimmed grid: first_tf = [5, 15]; retrace = [0.5]; trend = ["first_candle_colour"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S007 Open = High / Open = Low (OHOL)

- Category: opening-range. Signal source: the index.
- Sources: <https://www.kotaksecurities.com/investing-guide/intraday-trading/understand-open-high-open-low-strategy>, <https://www.angelone.in/knowledge-center/online-share-trading/open-high-low-strategy>, <https://groww.in/blog/open-high-open-low-trading-strategy>, <https://vn.tradingview.com/script/3y2AAyAB-Open-High-Low-Strategy/>, <https://www.scribd.com/document/583691286/Open-High-Strategy-Manual>
- Entry: at a check time the day's open equals its low (long) or high (short), within a tolerance. Direction: open=low -> CE, open=high -> PE.
- Timeframe: 1-15 min. Window: check at 09:20 / 09:30 / 09:45. Strike: ATM.
- Stop: 0.25% on the underlying. Target / trail: 0.5% on the underlying. Exit: square-off.
- Grid (as published, signal part): check_time = ["09:20", "09:30", "09:45"]; tol_pct = [0.0, 0.02, 0.05]; index_sl_tp_pct = [[0.25, 0.5], null]. Full variants with the exit block: 432.
- Trimmed grid: check_time = ["09:30", "09:45"]; tol_pct = [0.02]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index open/high/low; the futures-confirmation variant (Scribd) needs futures (lake fut_1m: proxy)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-obuy-ga-1; rejected.

### S008 Pre-market / gap-confirmed ORB (GIFT Nifty gap >= 0.4%, pre-open equilibrium)

- Category: opening-range. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/pre-market-breakout-strategy>
- Entry: 5-min close beyond the 09:15-09:30 OR on a day GIFT Nifty and the 09:08 pre-open price show a gap >= 0.4% clearing PDH/PDL. Direction: up -> CE, down -> PE.
- Timeframe: OR 15 min, trigger 5 min. Window: 09:30 - 13:30. Strike: ATM.
- Stop: OR opposite (or midpoint). Target / trail: 1:1 then trail 15-min swing lows. Exit: 13:30.
- Grid (as published, signal part): gap_min_pct = [0.3, 0.4, 0.6]; or_min = [15]. Full variants with the exit block: 72.
- Trimmed grid: gap_min_pct = [0.4, 0.6]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), GIFT Nifty / pre-open (not held). Testable: **proxy** (GIFT Nifty and the pre-open auction are not in our data: the index's own open gap vs the previous close stands in).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r105b-r72-d1, r92-r-orb; related gap and ORB filters rejected.

### S009 Last-hour breakout (14:30-15:20): VWAP hold + OR side + RSI 60/40

- Category: time-of-day. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/last-hour-trading-strategy>, <https://tradingqna.com/t/option-trading-strategy-based-on-bank-nifty-last-30-mins-movement/78256>
- Entry: after 14:30: two 5-min closes on the VWAP side that are also beyond the 09:15-09:30 OR, RSI(5-min) crossing 60 (long) / 40 (short). Direction: long -> CE, short -> PE.
- Timeframe: 5 min. Window: 14:30 - 15:05 (R218 stops new entries at 14:30: needs the window opened). Strike: ATM / slightly OTM.
- Stop: back through VWAP. Target / trail: ~1x 5-min ATR. Exit: 15:15.
- Grid (as published, signal part): start = ["14:00", "14:30"]; rsi_lv = [[60, 40], [55, 45]]; vwap_proxy = ["twap", "optvol_vwap"]. Full variants with the exit block: 192.
- Trimmed grid: start = ["14:00", "14:30"]; rsi_lv = [[60, 40]]; vwap_proxy = ["twap"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP needs volume: TWAP of the index (R154 E2) or option-volume weighting; R218's 14:30 entry cut-off must be relaxed).
- Source claims (unverified): illustrative example +Rs 2,990 on one lot; TradingQnA: <3% of days move wildly 14:45-15:15 (10 yrs BANKNIFTY).
- Repo (direct (same or nearly the same entry rule)): r52-r1-4, r128-t3a; rejected (rest-of-day -> last-30-min momentum; late-day momentum).

### S010 3 PM breakout (afternoon range break, ITM)

- Category: time-of-day. Signal source: the index.
- Sources: <https://bankniftyoptions-com.pages.dev/artigos/banknifty-expiry-day-scalping>, <https://optionx.trade/blogs/expiry-day-trading-strategies-nifty-banknifty>
- Entry: break of the 13:30-14:45 (or day) range after 14:30 / 15:00 with a strong candle. Direction: up -> CE, down -> PE (ITM for delta).
- Timeframe: 5 min. Window: 14:30 - 15:10. Strike: ITM.
- Stop: range opposite / 30% premium. Target / trail: fast scalp, exit by 15:15. Exit: 15:15.
- Grid (as published, signal part): range_from = ["12:00", "13:30"]; start = ["14:30", "15:00"]. Full variants with the exit block: 96.
- Trimmed grid: range_from = ["13:30"]; start = ["14:30", "15:00"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes; needs the 14:30 entry cut-off lifted).
- Source claims (unverified): sources disagree; one says 15:00-15:30 'avoid'.
- Repo (direct (same or nearly the same entry rule)): r128-t3a, r119-p3; rejected.

### S011 Midday trend continuation after 12:00 (noon range break)

- Category: time-of-day. Signal source: the index.
- Sources: <https://www.udemy.com/course/liquidity-fvg-mastery-for-banknifty/>, <https://in.tradingview.com/chart/NIFTY/YDOywvci-Nifty-Bank-Nifty-Options-Smart-Trading-Strategies/>
- Entry: break of the 11:30-12:30 lunch range in the direction of the morning trend. Direction: trend up -> CE, down -> PE.
- Timeframe: 5 min. Window: 12:30 - 14:30 (second window 13:45-15:15 in the course). Strike: ATM.
- Stop: lunch-range opposite. Target / trail: not stated. Exit: square-off.
- Grid (as published, signal part): range_win = [["11:30", "12:30"], ["12:00", "13:00"]]; trend_ref = ["open", "vwap_proxy"]. Full variants with the exit block: 96.
- Trimmed grid: range_win = [["11:30", "12:30"]]; trend_ref = ["open"]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r92-h12-orb, r52-r1-14; rejected (12:00-12:59 ORB lead; midday reversal).

### S012 Gap and go (gap holds first 15-30 min -> continuation)

- Category: gap. Signal source: the index.
- Sources: <https://groww.in/blog/gap-and-go-strategy>, <https://onetradejournal.com/strategies/gap-and-go-strategy>, <https://getbelong.com/blog/nifty-open-gap-up-or-gap-down/>, <https://upstox.com/market-talk/intraday-gap-up-and-price-action-strategy-2/>
- Entry: gap >= threshold; if price holds the gap side (above VWAP / first candle) for 15-30 min, enter on break of the first-15 extreme. Direction: gap up -> CE, gap down -> PE.
- Timeframe: 5-15 min. Window: 09:30 - 11:00. Strike: ATM.
- Stop: first-candle opposite / VWAP. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): gap_pct = [0.3, 0.5, 0.8, 0.6]; hold_min = [15, 30]; hold_ref = ["first_candle", "twap"]. Full variants with the exit block: 384.
- Trimmed grid: gap_pct = [0.3, 0.6]; hold_min = [15, 30]; hold_ref = ["first_candle"]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (gap from previous close in the index store; GIFT bias replaced by the actual open).
- Source claims (unverified): GIFT guide: 50-120 pt gaps trade with confirmation, 120+ expect traps.
- Repo (near (as a filter, mirror or related rule)): r105b-r72-d1, r58-gap-go-1; rejected (stock version R58; gap filter on R72).

### S013 Gap fill / gap fade (target previous close)

- Category: gap. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/gap-fill-strategy>, <https://niftytradingpro-com.pages.dev/artigos/nifty-gap-up-strategy>, <https://in.tradingview.com/chart/BANKNIFTY/pJkb3vkv-Gap-up-gap-down-intraday-strategy-with-simple-entry-exit>
- Entry: gap >= 50-60 NIFTY pts; after the first 15 min, break of the opening low (gap up) / high (gap down) toward the previous close. Direction: gap up fade -> PE, gap down fade -> CE.
- Timeframe: 15 min. Window: 09:30 - 11:30. Strike: ATM.
- Stop: 20 pts beyond the open / first-candle extreme. Target / trail: previous close (full fill). Exit: square-off.
- Grid (as published, signal part): gap_pts_nifty = [50, 80, 120, 100]; trigger = ["first15_break", "below_twap"]; target = ["prev_close", "half_gap"]. Full variants with the exit block: 384.
- Trimmed grid: gap_pts_nifty = [50, 100]; trigger = ["first15_break"]; target = ["prev_close"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes + previous close).
- Source claims (unverified): 65% accuracy (TV post, no method); 70% fill on expiry Thursdays (promo page).
- Repo (direct (same or nearly the same entry rule)): r110-nifty-s2, r58-gap-fade-1, app-lab-lab-block-entry-gap-fade; rejected.

### S014 Gap-up short (big gap up fails)

- Category: gap. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/gap-up-short-strategy>, <https://dev.to/shaktitiwari/nse-pre-open-market-mastery-how-to-trade-the-900-908-am-session-like-institutions-4oa0>
- Entry: gap up > 1-2%; first 15 min forms; break of the opening low. Direction: PE only.
- Timeframe: 15 min. Window: 09:30 - 11:00. Strike: ATM.
- Stop: day high. Target / trail: VWAP / previous close. Exit: square-off.
- Grid (as published, signal part): gap_pct = [0.8, 1.2, 2.0]. Full variants with the exit block: 72.
- Trimmed grid: gap_pct = [0.8, 1.2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): 'gaps > 2% in pre-open often reverse in 15 min' (unverified).
- Repo (direct (same or nearly the same entry rule)): r110-nifty-s2; rejected (gap fade >= 1%).
- Note: one-sided half of S013 with a bigger gap; kept separate because the source sizes the gap in % and trades only the short side.

### S015 Gap-down buy (big gap down, reversal above opening high)

- Category: gap. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/gap-down-buy-strategy>
- Entry: gap down > threshold; break of the first 15-min high. Direction: CE only.
- Timeframe: 15 min. Window: 09:30 - 11:00. Strike: ATM.
- Stop: day low. Target / trail: previous close / VWAP. Exit: square-off.
- Grid (as published, signal part): gap_pct = [0.8, 1.2, 2.0]. Full variants with the exit block: 72.
- Trimmed grid: gap_pct = [0.8, 1.2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r110-nifty-s2; mirror rejected.

### S016 Monday reversal (fade Friday's >1% move)

- Category: calendar. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/monday-reversal-strategy>
- Entry: Friday's net move > 1%; Monday gaps against it or reverses the 15-min OR in the first hour; enter on the 15-min candle break with RSI turning (from >60 / <40). Direction: up Friday -> PE Monday, down Friday -> CE.
- Timeframe: daily + 15 min. Window: Monday 09:30 - 12:30. Strike: ATM.
- Stop: OR extreme; option -35/-40%. Target / trail: 1:2. Exit: close.
- Grid (as published, signal part): fri_move_pct = [0.7, 1.0, 1.5]; need_gap_against = [true, false]. Full variants with the exit block: 144.
- Trimmed grid: fri_move_pct = [1.0]; need_gap_against = [true, false]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (daily bars from the index minutes).
- Source claims (unverified): 52-55% naive, 57-60% with an opposing gap, NIFTY 2021-2025 ~250 Mondays (illustrative, unaudited).
- Repo (none): none; not tested in repo.

### S017 GIFT Nifty / SGX gap bias (pre-open direction)

- Category: calendar. Signal source: the index.
- Sources: <https://optionx.trade/blogs/gift-nifty-index-guide-pre-market>, <https://moneycontain.com/?p=13685>, <https://www.equitypandit.com/giftnifty/>
- Entry: GIFT Nifty at 08:30-09:00 vs previous NIFTY futures close sets the bias; trade the first confirmed break in that direction. Direction: GIFT up -> CE, down -> PE.
- Timeframe: pre-open + 5 min. Window: 09:15 - 10:00. Strike: ATM.
- Stop: first-candle opposite. Target / trail: not stated. Exit: square-off.
- Grid (as published, signal part): gift_gap_pts = [50, 120]. Full variants with the exit block: 48.
- Trimmed grid: -. Trimmed variants: 0.
- Data: GIFT Nifty quotes (not held). Testable: **no** (no GIFT Nifty / SGX history in our stores; the realised open gap is S012 / S013).
- Source claims (unverified): '85% accuracy' (marketing).
- Repo (none): none; not tested (no data).

### S018 Global cues bias (US close / Asia open)

- Category: calendar. Signal source: the index.
- Sources: <https://onetradejournal.com/learn/how-to-prepare-for-the-trading-day>, <https://www.5paisa.com/blog/using-india-vix-for-intraday-trading>
- Entry: direction of the overnight US session / Asian open sets the day's side; first-hour break in that direction. Direction: up -> CE, down -> PE.
- Timeframe: daily + 5 min. Window: 09:15 - 10:30. Strike: ATM.
- Stop: not stated. Target / trail: not stated. Exit: square-off.
- Grid (as published, signal part): cue = ["spx_close_chg", "nikkei_open"]. Full variants with the exit block: 48.
- Trimmed grid: -. Trimmed variants: 0.
- Data: S&P / Nikkei daily (not in the R218 stores). Testable: **no** (no foreign index series joined to the R218 cubes).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r140-e5; rejected (US close vote, on XAUUSD).

### S019 CPR breakout on narrow-CPR days

- Category: pivot-level. Signal source: the index.
- Sources: <https://groww.in/blog/central-pivot-range>, <https://optionx.trade/blogs/cpr-trading-strategy-nifty-banknifty>, <https://www.5paisa.com/blog/cpr-central-pivot-range-trading-strategy-understanding-market-structure>, <https://th.tradingview.com/script/XlFTdolq-VK-CPR-Buy-Options/>, <https://www.kotaksecurities.com/investing-guide/share-market/what-is-cpr-in-trading>
- Entry: CPR width (TC-BC)/P below a threshold; 5-min close above TC (long) / below BC (short). Direction: above TC -> CE, below BC -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: other side of the CPR. Target / trail: R1/S1 then R2/S2. Exit: square-off.
- Grid (as published, signal part): cpr_width_max_pct = [0.1, 0.2, 0.3, null, 0.15]; confirm = ["close", "two_closes"]. Full variants with the exit block: 240.
- Trimmed grid: cpr_width_max_pct = [0.15, null]; confirm = ["close"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C from the cubes).
- Source claims (unverified): sources conflict: narrow CPR = trend day vs wide CPR = sideways.
- Repo (direct (same or nearly the same entry rule)): r127-cpr-v2, r127-cpr-claims; rejected (R127 V2 narrow-CPR days).

### S020 CPR pullback to TC/BC (open above CPR, buy the retest)

- Category: pivot-level. Signal source: the index.
- Sources: <https://it.tradingview.com/chart/NIFTY/ebcsu0dN-Understanding-CPR-and-its-Strategies>, <https://nseoptionchain.odoo.com/blog/technical-knowledge-1/cpr-pivot-9>
- Entry: open above CPR (bullish); 5-min pullback touches TC and closes back above -> long; mirror below BC. Direction: open above -> CE on TC retest; open below -> PE on BC retest.
- Timeframe: 5 min (V3: 1 min). Window: 09:20 - 13:00. Strike: ATM.
- Stop: below BC / above TC. Target / trail: R1 / S1. Exit: square-off.
- Grid (as published, signal part): tf = [1, 5]; need_pivot_rising = [true, false]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5]; need_pivot_rising = [true, false]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C).
- Source claims (unverified): 'open above CPR = bullish' (R127 checked: not a test).
- Repo (direct (same or nearly the same entry rule)): r127-cpr-v1, r127-cpr-v3; rejected.

### S021 Camarilla H3/L3 reversal

- Category: pivot-level. Signal source: the index.
- Sources: <https://www.barchart.com/education/technical-indicators/camarilla_pivots>, <https://in.tradingview.com/ideas/camerilla>, <https://lemonn.co.in/blog/glossary/camarilla-pivot-points/>, <https://in.tradingview.com/script/XD35Ita3-Camarilla-Pivot-Points-V2-Strategy>
- Entry: open between L3 and H3; price tests H3 and closes back below (short) / L3 and back above (long). Direction: H3 rejection -> PE, L3 rejection -> CE.
- Timeframe: 5-15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond H4 / L4. Target / trail: H1-H2 / pivot. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; stop_ref = ["H4L4", "premium_only"]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5, 15]; stop_ref = ["H4L4"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C).
- Source claims (unverified): 'typical day trades to H3/L3 and reverses' (no data).
- Repo (direct (same or nearly the same entry rule)): r52-obuy-gb-1; rejected (R3/S3 rejection fade).

### S022 Camarilla H4/L4 breakout

- Category: pivot-level. Signal source: the index.
- Sources: <https://www.barchart.com/education/technical-indicators/camarilla_pivots>, <https://lemonn.co.in/blog/glossary/camarilla-pivot-points/>, <https://www.bajajfinserv.in/camarilla-pivot-points>
- Entry: 5-min close above H4 (long) / below L4 (short). Direction: H4 break -> CE, L4 break -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: back inside H3/L3. Target / trail: H5/L5 or trail. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; confirm = ["close", "retest"]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5, 15]; confirm = ["close"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo (only the H3/L3 fade).

### S023 Standard pivot R1/S1 breakout

- Category: pivot-level. Signal source: the index.
- Sources: <https://www.kotakneo.com/investing-guide/intraday-trading/how-to-use-pivot-point-in-intraday-trading/>, <https://algotest.in/blog/pivot-point-calculator.md>, <https://fyers.in/blog/what-are-pivot-points/>, <https://onetradejournal.com/strategies/pivot-point-trading-strategy>
- Entry: decisive close through R1 (long) / S1 (short). Direction: R1 break -> CE, S1 break -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: near the pivot P. Target / trail: R2 / S2. Exit: square-off.
- Grid (as published, signal part): n_closes = [1, 2]; level = ["R1S1", "R2S2"]. Full variants with the exit block: 96.
- Trimmed grid: n_closes = [1, 2]; level = ["R1S1"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r20c-1, r52-r20c-1n; rejected (R1/S1 break, 2 closing 5-min candles).

### S024 Pivot bounce (P / S1 support, R1 resistance)

- Category: pivot-level. Signal source: the index.
- Sources: <https://www.angelone.in/knowledge-center/intraday-trading/how-to-use-pivot-point-in-intraday-trading>, <https://www.5paisa.com/blog/how-to-use-pivot-points-in-intraday-trading>
- Entry: price touches P/S1 and a 5-min candle closes back above (long) or touches P/R1 and closes back below (short). Direction: support bounce -> CE, resistance reject -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond the level. Target / trail: next level. Exit: square-off.
- Grid (as published, signal part): levels = [["P"], ["P", "S1", "R1"]]; touch_tol_pct = [0.02, 0.05, 0.03]. Full variants with the exit block: 144.
- Trimmed grid: levels = [["P", "S1", "R1"]]; touch_tol_pct = [0.03]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous day H/L/C).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r155-f5-e1-a; pivot used as a filter, rejected.

### S025 Previous-day high / low breakout (PDH/PDL)

- Category: pivot-level. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/BANKNIFTY/IqkPBOpC-Banknifty-Trading-Plan-for-24-Jan-2022>, <https://in.tradingview.com/chart/BANKNIFTY/gZnE2kfO-Banknifty-Trading-Strategy-for-8-Feb-22>, <https://pl.tradingview.com/chart/BANKNIFTY/DiAAihbw-BANNIFTY-Trading-Levels-and-Plan-for-06-Nov-2024>
- Entry: 5-min (or 15-min) close above PDH (long) / below PDL (short); inside the range = no trade. Direction: PDH break -> CE, PDL break -> PE.
- Timeframe: 5 / 15 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: about half the spot stop on ATM; below the breakout candle. Target / trail: 1:1 first lot, trail 1:3. Exit: square-off.
- Grid (as published, signal part): tf = [1, 5, 15]; buffer_pct = [0.0, 0.05]; need_retest = [false, true]. Full variants with the exit block: 288.
- Trimmed grid: tf = [5, 15]; buffer_pct = [0.0]; need_retest = [false, true]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (R218 family PDH scan exists).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r89-c-f1, r89-c-t5, R218 family PDH; rejected (R89 Boss previous-day high/low break).

### S026 Previous close (PDC) cross with first-hour trend

- Category: pivot-level. Signal source: the index.
- Sources: <https://www.kotakneo.com/investing-guide/intraday-trading/how-to-use-pivot-point-in-intraday-trading/>, <https://in.tradingview.com/chart/NIFTY/xqvE7iXB-NIFTY-15-min-strategy>
- Entry: price crosses back above the previous close after trading below it (long), mirror for short. Direction: cross up -> CE, down -> PE.
- Timeframe: 15 min. Window: 09:30 - 13:30. Strike: ATM.
- Stop: day extreme. Target / trail: PDH / PDL. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; first_only = [true, false]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5, 15]; first_only = [true]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (previous close in the store).
- Source claims (unverified): none.
- Repo (none): none; not tested as an entry.

### S027 Fibonacci 61.8% retracement entry (intraday swing, 3-min)

- Category: pivot-level. Signal source: the index.
- Sources: <https://upstox.com/market-talk/intraday-3-mins-fibonacci-retracement-short-strategy/>, <https://www.kotakneo.com/intraday-trading/fibonacci-trading/>, <https://zerodha.com/varsity/chapter/fibonacci-retracements/>, <https://onetradejournal.com/strategies/fibonacci-trading-strategy>
- Entry: after an intraday swing, price retraces to 61.8% and prints a reversal candle in the swing's direction. Direction: down swing retrace -> PE; up swing retrace -> CE.
- Timeframe: 3 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond 78.6% / the swing start. Target / trail: the swing extreme. Exit: square-off.
- Grid (as published, signal part): level = [0.5, 0.618, 0.786]; swing_lookback_bars = [10, 20]; tf = [3, 5]. Full variants with the exit block: 288.
- Trimmed grid: level = [0.5, 0.618]; swing_lookback_bars = [20]; tf = [3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-h37-2-nifty, r52-r4-2, h37; rejected.

### S028 Fibonacci of the first hour (38.2% / 61.8% of 09:15-10:15)

- Category: pivot-level. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/Ae4nNCmG-FIBONACCI-RETRACEMENT-POINT-TO-CONSIDER>, <https://www.finowings.com//technical-analysis/fibonacci/what-is-fibonacci-retracement/>
- Entry: draw Fib on the first-hour range; bounce at 38.2% (or 61.8%) in the first hour's direction. Direction: first hour up + bounce -> CE; mirror -> PE.
- Timeframe: 5 min. Window: 10:15 - 14:30. Strike: ATM.
- Stop: beyond 61.8% / 78.6%. Target / trail: first-hour extreme. Exit: square-off.
- Grid (as published, signal part): level = [0.382, 0.618]. Full variants with the exit block: 48.
- Trimmed grid: level = [0.382, 0.618]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): author's theory.
- Repo (near (as a filter, mirror or related rule)): r52-r4-2; related (previous-day Fib) rejected.

### S029 Support/resistance flip (resistance turning support) with engulfing

- Category: pivot-level. Signal source: the index.
- Sources: <https://upstox.com/?p=23715>, <https://onetradejournal.com/strategies/support-resistance-trading>
- Entry: a broken resistance level (prior swing high) is retested and a bullish engulfing prints there; mirror for support. Direction: flip up -> CE, flip down -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: below the reversal candle. Target / trail: 1:1. Exit: square-off.
- Grid (as published, signal part): level_src = ["prev_day_swing", "intraday_swing"]; lookback_bars = [20, 50]. Full variants with the exit block: 96.
- Trimmed grid: level_src = ["intraday_swing"]; lookback_bars = [20, 50]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index minutes).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r126-sr, r150-b3; rejected (wick S/R; 3-month S/R filter).

### S030 Round-number / OI-wall level break (00 / 500 strikes)

- Category: pivot-level. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/JQTL8XYx-Smart-OI-Analysis-Read-Positioning-Not-Just-Numbers/>, <https://groww.in/blog/advanced-option-chain>
- Entry: close beyond the nearest round 100 (NIFTY) / 500 (SENSEX) level or the max-OI strike. Direction: up -> CE, down -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: back under the level. Target / trail: next round level. Exit: square-off.
- Grid (as published, signal part): step_nifty = [100, 200, 500]; use_oi_wall = [false, true]. Full variants with the exit block: 144.
- Trimmed grid: step_nifty = [100, 500]; use_oi_wall = [false]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option OI (lake, for the wall variant). Testable: **proxy** (round levels from index minutes; the OI-wall variant needs the lake's option OI joined).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r4-6, r129-gamma-claims; rejected (Fib + round-100 confluence).

### S031 Supertrend (10,3) flip on 5-min (session strategy)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://tradingview.com/script/LTRBSQI1-BankNifty-5min-Supertrend-Based-Strategy>, <https://www.luxalgo.com/library/indicator/LTRBSQI1-banknifty-5min-supertrend-based-strategy/>, <https://algotest.in/blog/supertrend-indicator/>, <https://in.tradingview.com/ideas/supertrend_candle_breakout>
- Entry: wait N candles after 09:15, then trade each Supertrend direction change; exit on the opposite flip. Direction: green -> CE, red -> PE.
- Timeframe: 5 min (AlgoTest example 15 min). Window: 09:15+N bars to 14:30. Strike: ATM.
- Stop: SL + trailing SL inputs (premium). Target / trail: opposite flip. Exit: end of session.
- Grid (as published, signal part): atr_len = [7, 10, 14, 50]; mult = [2.0, 3.0, 4.0]; tf = [3, 5, 15]; wait_bars = [1, 3]. Full variants with the exit block: 1,728.
- Trimmed grid: atr_len = [10]; mult = [2.0, 3.0]; tf = [5, 15]; wait_bars = [1]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r126-st, r140-e4, R51 Donchian 20 + Supertrend (filter); rejected (R126 18 settings; supertrend only as filter in R51).

### S032 Dual Supertrend (fast + slow agree)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://tr.tradingview.com/script/uGBRC9VR-NIFTY-Options-Dual-Supertrend-Strategy/>, <https://tradingzenith-net.pages.dev/artigos/supertrend-indicator-india>
- Entry: enter when Supertrend(10,1/2) flips and Supertrend(11,2/3) already points the same way. Direction: both green -> CE, both red -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: slow Supertrend line. Target / trail: fast flip against. Exit: square-off.
- Grid (as published, signal part): fast = [[10, 1], [10, 2]]; slow = [[11, 2], [10, 3]]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: fast = [[10, 2]]; slow = [[10, 3]]; tf = [5, 15]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 60-65% win rate (no source).
- Repo (direct (same or nearly the same entry rule)): r126-st; rejected (settings sweep).

### S033 Multi-timeframe Supertrend (15-min trend, 5-min entry)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://in.tradingview.com/script/wgRmJy5s-Multi-Timeframe-Supertrend-Strategy>, <https://tradingtitans.substack.com/p/a-practical-multi-timeframe-trading>, <https://tradingzenith-net.pages.dev/artigos/supertrend-indicator-india>
- Entry: 5-min Supertrend(10,2) flips in the direction of the 15-min Supertrend(7,3). Direction: both up -> CE, both down -> PE.
- Timeframe: 15 + 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: 5-min Supertrend line. Target / trail: 5-min flip against. Exit: square-off.
- Grid (as published, signal part): htf = [15, 60]; ltf = [3, 5]; htf_mult = [2, 3]; ltf_mult = [2, 3]. Full variants with the exit block: 384.
- Trimmed grid: htf = [15, 60]; ltf = [5]; htf_mult = [3]; ltf_mult = [2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 60-65% (unverified).
- Repo (near (as a filter, mirror or related rule)): r161-base-r51-e6-3lot, r105b-r51t-d5; rejected (HTF filters on R51).

### S034 EMA 9/21 crossover

- Category: trend-indicator. Signal source: the index.
- Sources: <https://www.sahi.com/blogs/ema-scalping-strategy-the-9-21-crossover-setup-for-nifty-and-bank-nifty>, <https://algotest.in/blog/automate-ema-indicator-without-coding.md>, <https://www.tradingview.com/chart/NIFTY/VEajZFS7-Haresh-EMA-Crossover-Strategy-Backtester/>
- Entry: EMA9 crosses EMA21 on candle close (3-min in Sahi). Direction: up-cross -> CE, down-cross -> PE.
- Timeframe: 3 / 5 / 15 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: crossover candle's low/high. Target / trail: opposite cross. Exit: square-off.
- Grid (as published, signal part): fast = [5, 8, 9, 13]; slow = [21, 26, 34]; tf = [3, 5, 15]. Full variants with the exit block: 864.
- Trimmed grid: fast = [9]; slow = [21]; tf = [3, 5, 15]. Trimmed variants: 27.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r177-ema-plain, r154-e3-nifty-a, r44-ema921-adx20, r126-cross; rejected (R177, R154, R44).

### S035 EMA 20/50 crossover (AlgoTest template)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://algotest.in/blog/automate-ema-indicator-without-coding.md>, <https://onetradejournal.com/strategies/golden-cross-strategy>
- Entry: EMA20 crosses EMA50. Direction: up -> CE, down -> PE.
- Timeframe: 5 / 15 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: premium stop. Target / trail: opposite cross. Exit: square-off.
- Grid (as published, signal part): pair = [[20, 50], [13, 34], [50, 200]]; tf = [5, 15]. Full variants with the exit block: 144.
- Trimmed grid: pair = [[20, 50]]; tf = [5, 15]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC; 50/200 needs prior-day bars (in the cube)).
- Source claims (unverified): 'trend markets good, ranges give back' (no data).
- Repo (direct (same or nearly the same entry rule)): r126-cross, r140-h03a; rejected.

### S036 EMA 4/9/18 triple alignment ('golden crossover')

- Category: trend-indicator. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/FmlQzFf3-GOLDEN-CROSSOVER-Golden-Strategy>
- Entry: EMA4 > EMA9 > EMA18 newly aligned (all rising) -> long; reverse -> short. Direction: aligned up -> CE, down -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: EMA18. Target / trail: alignment breaks. Exit: square-off.
- Grid (as published, signal part): emas = [[4, 9, 18], [5, 8, 13], [8, 13, 21]]; tf = [5]. Full variants with the exit block: 72.
- Trimmed grid: emas = [[4, 9, 18], [8, 13, 21]]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r126-ema; related EMA settings rejected.

### S037 5 EMA alert-candle strategy (Power of Stocks)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://in.tradingview.com/script/0cUu6m0O-PowerOfStocks-5EMA>, <https://in.tradingview.com/script/Izq4mHhD-FalconRed-5-EMA-Indicator-Powerofstocks>, <https://in.tradingview.com/script/EaZHR7q6-5-ema-strategy>
- Entry: alert candle = candle wholly below EMA5 (buy) / above (sell) not touching it; enter when the next candle breaks the alert candle's high (buy) / low (sell). Direction: buy -> CE, sell -> PE.
- Timeframe: 15 min for buying (5 min for selling side). Window: 09:30 - 14:30. Strike: ATM.
- Stop: alert candle's low (buy) / high (sell). Target / trail: 1:3 minimum. Exit: square-off.
- Grid (as published, signal part): ema = [5, 8]; tf = [5, 15]; rr = [2, 3]. Full variants with the exit block: 192.
- Trimmed grid: ema = [5]; tf = [5, 15]; rr = [3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 60% success rate attributed to the author (relayed).
- Repo (none): none; not tested in repo.

### S038 20 EMA bias + pullback continuation

- Category: trend-indicator. Signal source: the index.
- Sources: <https://www.mstock.com/mlearn/share-market-videos/basics-of-technical-analysis/option-timing-101-technical-analysis-every-trader-must-know>, <https://onetradejournal.com/strategies/pullback-trading-strategy>, <https://www.kotakneo.com/stockshaala/swing-trading-strategies/bollinger-bands-strategy/>
- Entry: price above a rising EMA20; pullback touches EMA20 and a bullish candle closes -> long; mirror short. Direction: above -> CE, below -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: swing low / EMA20 close-through. Target / trail: prior swing high, 1:2. Exit: square-off.
- Grid (as published, signal part): ema = [20, 34]; tf = [5, 15]; touch_tol_pct = [0.02, 0.05, 0.03]. Full variants with the exit block: 288.
- Trimmed grid: ema = [20]; tf = [5, 15]; touch_tol_pct = [0.03]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r73-t1-q, book-aziz-04; rejected (EMA20 as a filter; Aziz MA trend).

### S039 Moving-average ribbon expansion

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/moving-average-ribbon-strategy>
- Entry: ribbon of EMAs (e.g. 8..55) fans out in order after compression. Direction: fan up -> CE, down -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: ribbon middle. Target / trail: ribbon re-twists. Exit: square-off.
- Grid (as published, signal part): n_emas = [6, 8]; spread_min_atr = [0.25, 0.5]. Full variants with the exit block: 96.
- Trimmed grid: n_emas = [6]; spread_min_atr = [0.25, 0.5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r51-r29-boss-p11-5, f1c-p09; rejected (squeeze then fan-out).

### S040 Heikin-Ashi trend (no lower wick, 3rd strong candle)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/heikin-ashi-trend-strategy>, <https://blog.quantinsti.com/epat-project-intraday-nifty-futures-strategy-heikin-ashi-adx/>, <https://in.tradingview.com/script/PsWFfuyV/>, <https://in.tradingview.com/chart/BANKNIFTY1!/fhrtqKeq-ARR-Heikin-Ashi-Signals-on-Candles>
- Entry: long on the 3rd consecutive green HA candle with no lower wick (body >= 50% range, lower wick <= 15% body); exit on first red HA. Direction: green run -> CE, red run -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: signal candle HA low. Target / trail: first opposite HA candle. Exit: square-off.
- Grid (as published, signal part): n_strong = [1, 2, 3]; wick_max_body = [0.0, 0.15]; tf = [5, 15]. Full variants with the exit block: 288.
- Trimmed grid: n_strong = [2, 3]; wick_max_body = [0.15]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r71-p6-o, r71-p6-rt; rejected (HA flip in trend).

### S041 Heikin-Ashi + WMA + RSI + ADX (QuantInsti EPAT)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://blog.quantinsti.com/epat-project-intraday-nifty-futures-strategy-heikin-ashi-adx/>
- Entry: strong HA candle, close above WMA, RSI > 50, ADX > threshold -> long; mirror. Direction: long -> CE, short -> PE.
- Timeframe: 5-15 min. Window: 09:30 - 15:00. Strike: ATM.
- Stop: ATR stop. Target / trail: trend reversal. Exit: square-off before close.
- Grid (as published, signal part): wma = [20, 50]; adx_min = [20, 25]. Full variants with the exit block: 96.
- Trimmed grid: wma = [20]; adx_min = [20, 25]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC (project used futures)).
- Source claims (unverified): project's backtest on NIFTY futures (not options; not checked).
- Repo (near (as a filter, mirror or related rule)): r71-p6-o; related HA rejected.

### S042 Parabolic SAR flip with ADX > 25 and DI alignment

- Category: trend-indicator. Signal source: the index.
- Sources: <https://in.tradingview.com/script/xoCNFc4W-Trend-Following-ADX-Parabolic-SAR>, <https://my.tradingview.com/script/xZ9IlWfi-RJ-Trend-Engine-Final-Version>
- Entry: ADX > 25, +DI > -DI and price above SAR -> long (mirror short); exit when it reverses. Direction: long -> CE, short -> PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: SAR level. Target / trail: SAR flip. Exit: square-off.
- Grid (as published, signal part): sar = [[0.02, 0.2], [0.01, 0.1]]; adx_min = [null, 20, 25]. Full variants with the exit block: 144.
- Trimmed grid: sar = [[0.02, 0.2]]; adx_min = [null, 25]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): RJ Trend Engine 'calibrated and backtested for NIFTY 5-min' (author).
- Repo (none): none; not tested in repo (no PSAR entry).

### S043 ADX / DMI crossover

- Category: trend-indicator. Signal source: the index.
- Sources: <https://groww.in/blog/directional-movement-index-dmi>, <https://algotest.in/blog/how-to-automate-adx-indicator/>, <https://tr.tradingview.com/script/PEGQed2H-astropark-DMI-ADX-strategy-strategy>
- Entry: +DI crosses -DI while ADX > threshold. Direction: +DI over -> CE, -DI over -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: opposite DI cross. Exit: square-off.
- Grid (as published, signal part): len = [7, 14]; adx_min = [20, 25, 30]; tf = [5, 15]. Full variants with the exit block: 288.
- Trimmed grid: len = [14]; adx_min = [20, 25]; tf = [5, 15]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r104-new-n5, r105b-r52-d8, r73-t6-q; rejected (as filters).

### S044 Ichimoku Kijun break / cloud direction

- Category: trend-indicator. Signal source: the index.
- Sources: <https://www.finowings.com/Trading/advanced-ichimoku-cloud-strategies>, <https://www.marketcalls.in/nifty-technicals/nifty-shorter-term-ichimoku-cloud-trade.html>, <https://br.tradingview.com/chart/BANKNIFTY/sl2aLa3W-Ichimoku-Cloud-strategy-with-BankNifty-1h-4h-and-1d>
- Entry: close crosses the Kijun-sen in the cloud's direction with at least two Ichimoku elements agreeing. Direction: above cloud + Kijun up-cross -> CE; mirror -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: below Kijun / cloud. Target / trail: close back inside the cloud. Exit: square-off.
- Grid (as published, signal part): settings = [[9, 26, 52], [7, 22, 44]]; tf = [5, 15]; need_cloud = [true, false]. Full variants with the exit block: 192.
- Trimmed grid: settings = [[9, 26, 52]]; tf = [5, 15]; need_cloud = [true]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC; 52-bar span needs prior session bars (in the cube)).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S045 MACD 12/26/9 signal-line crossover

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/macd-crossover-strategy>, <https://onetradejournal.com/learn/how-to-trade-macd-crossover>, <https://aliceblueonline.com/blog/macd-indicator-settings-strategies-indian-trading>
- Entry: MACD crosses its signal line (optionally above/below zero). Direction: up -> CE, down -> PE.
- Timeframe: 15 min (5 min noisy). Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: opposite cross. Exit: square-off.
- Grid (as published, signal part): set = [[12, 26, 9], [8, 17, 9], [5, 13, 5]]; tf = [5, 15]; zero_filter = [false, true]. Full variants with the exit block: 288.
- Trimmed grid: set = [[12, 26, 9], [5, 13, 5]]; tf = [5, 15]; zero_filter = [true]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r126-macd, book-heitkoetter-05; rejected (R126 6 settings).

### S046 MACD + 18 EMA trend filter (Brain Auto Tech index option intraday)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://brainautotech.gitbook.io/brain-auto-tech/strategies-logics/strategies-and-their-logics-working-setup-and-guide-with-screenshots/b.a.t.-strategy-index-option-intraday>
- Entry: 5-min MACD rising (more than previous) and price above EMA18 -> CE; mirror -> PE; exit on MACD bearish cross. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: vendor SL. Target / trail: MACD cross against. Exit: square-off.
- Grid (as published, signal part): ema = [18, 21]; tf = [5]. Full variants with the exit block: 48.
- Trimmed grid: ema = [18]; tf = [5]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r126-macd; related rejected.

### S047 Donchian / Turtle channel breakout

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/turtle-trading-strategy>, <https://onetradejournal.com/strategies/breakout-trading-strategy>
- Entry: close above the N-bar high (long) / below N-bar low (short); exit on the M-bar opposite channel. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: 2 ATR / opposite channel. Target / trail: M-bar channel exit. Exit: square-off.
- Grid (as published, signal part): n = [10, 20, 55]; m = [5, 10]; tf = [5, 15]. Full variants with the exit block: 288.
- Trimmed grid: n = [20]; m = [10]; tf = [5]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r44-donchian20, R51 Donchian 20 (app arm), R72, r52-obuy-ga-12; R51 / R72 run in the app but failed the gates; lost in every unseen year 2021-24 (R218 PREREG).
- Note: included for completeness: Boss asked for strategies other than Donchian; give it a minimal grid.

### S048 ATR trailing-stop / Chandelier flip

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/atr-trailing-stop-strategy>
- Entry: price closes beyond the ATR trailing line (k x ATR from the extreme) -> direction flip. Direction: flip up -> CE, down -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: the trail line. Target / trail: trail. Exit: square-off.
- Grid (as published, signal part): atr_len = [14, 22]; k = [2, 3]. Full variants with the exit block: 96.
- Trimmed grid: atr_len = [14]; k = [2, 3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r53-gb13; inconclusive (gold, as a lock).

### S049 Option-buying strategy 9 EMA + daily pivots (Raj Pandya script)

- Category: trend-indicator. Signal source: the index.
- Sources: <https://my.tradingview.com/script/LPxQSiAv-Option-Buying-Strategy-By-Raj-Pandya>
- Entry: 5-min close above EMA9 and above the day's pivot -> CE (mirror PE). Direction: CE / PE.
- Timeframe: 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: previous candle low/high. Target / trail: fixed 50 pts (BANKNIFTY) + auto trail. Exit: square-off.
- Grid (as published, signal part): ema = [9, 20]; target_pts_nifty = [20, 30, null]. Full variants with the exit block: 144.
- Trimmed grid: ema = [9]; target_pts_nifty = [20, null]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S050 Renko brick trend

- Category: trend-indicator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/renko-trading-strategy>
- Entry: two bricks in a new direction. Direction: up bricks -> CE, down -> PE.
- Timeframe: renko (box from ATR or fixed pts). Window: 09:30 - 14:30. Strike: ATM.
- Stop: one brick back. Target / trail: reversal brick. Exit: square-off.
- Grid (as published, signal part): box_pts_nifty = [10, 20, 30, 15, 25]; n_bricks = [2, 3]. Full variants with the exit block: 240.
- Trimmed grid: box_pts_nifty = [15, 25]; n_bricks = [2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index 1-min closes).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): h37; rejected (Renko in the classic-tools sweep).

### S051 RSI 60/40 momentum (cross above 60 -> CE, below 40 -> PE)

- Category: oscillator. Signal source: the index.
- Sources: <https://imdr.edu/public/IMDR_JOURNAL_2023_24_Updated/files/basic-html/page143.html>, <https://www.sahi.com/blogs/ema-scalping-strategy-the-9-21-crossover-setup-for-nifty-and-bank-nifty>
- Entry: RSI(14) crosses above 60 (long) / below 40 (short), optionally with the 1-hour RSI on the same side. Direction: CE / PE.
- Timeframe: 15 min (with 1h filter). Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium / swing. Target / trail: RSI back through 50. Exit: square-off.
- Grid (as published, signal part): len = [7, 14]; levels = [[60, 40], [55, 45], [70, 30]]; tf = [5, 15]; htf_filter = [false, true]. Full variants with the exit block: 576.
- Trimmed grid: len = [14]; levels = [[60, 40], [55, 45]]; tf = [5, 15]; htf_filter = [false]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r44-rsi-momo, r43-rsi-momo, r126-rsi; rejected.

### S052 RSI 30/70 reversal (fade the extremes)

- Category: oscillator. Signal source: the index.
- Sources: <https://www.sahi.com/blogs/rsi-scalping-strategy-using-divergence-and-momentum-on-lower-timeframes>, <https://onetradejournal.com/strategies/mean-reversion-strategy>
- Entry: RSI crosses back above 30 (long) / below 70 (short). Direction: CE / PE.
- Timeframe: 3 / 5 min (RSI 7 on 3-min). Window: 09:30 - 14:30. Strike: ATM.
- Stop: swing extreme. Target / trail: RSI 50 / VWAP. Exit: square-off.
- Grid (as published, signal part): len = [5, 7, 14]; levels = [[30, 70], [20, 80]]; tf = [3, 5]. Full variants with the exit block: 288.
- Trimmed grid: len = [7, 14]; levels = [[30, 70]]; tf = [3, 5]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r44-rsi-fade, r140-e2, book-heitkoetter-07; rejected.

### S053 RSI divergence (3-min, ATM)

- Category: oscillator. Signal source: the index.
- Sources: <https://upstox.com/market-talk/intraday-rsi-negative-divergence-strategy>, <https://onetradejournal.com/strategies/rsi-divergence-strategy>
- Entry: price makes a higher high while RSI makes a lower high (bearish) then breaks the swing low; mirror. Direction: bearish div -> PE, bullish -> CE.
- Timeframe: 3 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: above the higher high. Target / trail: 1:2 / previous swing. Exit: square-off.
- Grid (as published, signal part): len = [9, 14]; swing_bars = [5, 10]; tf = [3, 5]. Full variants with the exit block: 192.
- Trimmed grid: len = [14]; swing_bars = [5, 10]; tf = [3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 'the 10:30 signal may fail at 12:15' (time filter advice).
- Repo (direct (same or nearly the same entry rule)): book-tom-02, book-carli-01; rejected (stochastic / CCI divergence book rules).

### S054 RSI(2) extremes (Connors)

- Category: oscillator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/rsi-2-strategy>
- Entry: RSI(2) < 10 in an up-trend (price > EMA200 of 5-min) -> long; > 90 in a down-trend -> short. Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: RSI(2) back through 50-70. Exit: square-off.
- Grid (as published, signal part): lv = [[10, 90], [5, 95]]; trend_ema = [50, 200]. Full variants with the exit block: 96.
- Trimmed grid: lv = [[10, 90]]; trend_ema = [50, 200]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-sadowski-09; rejected.

### S055 Stochastic RSI cross (9,9,3,3) for index scalps

- Category: oscillator. Signal source: the index.
- Sources: <https://onetradejournal.com/indicators/stochastic-rsi>, <https://in.tradingview.com/education/oscillator>
- Entry: StochRSI %K crosses above 0.2 (long) / below 0.8 (short). Direction: CE / PE.
- Timeframe: 3 / 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: opposite cross. Exit: square-off.
- Grid (as published, signal part): set = [[9, 9, 3, 3], [14, 14, 3, 3]]; lv = [[0.2, 0.8], [0.1, 0.9]]; tf = [3, 5]. Full variants with the exit block: 192.
- Trimmed grid: set = [[9, 9, 3, 3]]; lv = [[0.2, 0.8]]; tf = [3, 5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S056 Stochastic (14,3,3) cross out of 20/80 in trend

- Category: oscillator. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/stochastic-trading-strategy>
- Entry: %K crosses %D below 20 in an up-trend -> long; above 80 in a down-trend -> short. Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: swing. Target / trail: opposite extreme. Exit: square-off.
- Grid (as published, signal part): set = [[14, 3, 3], [5, 3, 3]]; trend_ema = [null, 50]. Full variants with the exit block: 96.
- Trimmed grid: set = [[14, 3, 3]]; trend_ema = [null, 50]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-sadowski-10, book-tom-02; rejected.

### S057 Williams %R (9-10) with -50 midline, ADX < 25

- Category: oscillator. Signal source: the index.
- Sources: <https://onetradejournal.com/indicators/williams-r>, <https://lemonn.co.in/blog/knowledge-hub/williams-percent-r/>
- Entry: %R leaves oversold (< -80 -> above -80) in a range (ADX < 25) -> long; mirror short. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: %R crosses -50 against. Exit: square-off.
- Grid (as published, signal part): len = [9, 14, 10]; adx_max = [20, 25, null]. Full variants with the exit block: 216.
- Trimmed grid: len = [10]; adx_max = [25, null]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): book-heitkoetter-06; not a test (covered by earlier RSI-type studies).

### S058 CCI(20) +/-100 breakout

- Category: oscillator. Signal source: the index.
- Sources: <https://www.tradingview.com/scripts/banknifty/>
- Entry: CCI crosses above +100 (long) / below -100 (short). Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: CCI back through 0. Exit: square-off.
- Grid (as published, signal part): len = [14, 20]; lv = [100, 150]. Full variants with the exit block: 96.
- Trimmed grid: len = [20]; lv = [100]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r95-l20, r95-xt; rejected (R95 CCI signals).

### S059 Bollinger squeeze breakout

- Category: volatility. Signal source: the index.
- Sources: <https://algotest.in/blog/bollinger-bands-strategies-for-indian-traders/>, <https://www.sahi.com/blogs/bollinger-bands-scalping-squeeze-breakouts-and-mean-reversion-setups>, <https://cn.tradingview.com/script/v7qmcxJZ-Squeeze-Breakout-Strategy-KedArc-Quant>, <https://www.kotakneo.com/stockshaala/swing-trading-strategies/bollinger-bands-volatility-breakouts-and-reversals/>
- Entry: band width at an N-bar low; next close outside a band (Sahi: 3-min close, volume >= 1.5x). Direction: upper -> CE, lower -> PE.
- Timeframe: 3 / 5 / 15 min. Window: 09:15 - 11:30 (AlgoTest). Strike: ATM.
- Stop: inside the squeeze range. Target / trail: 1-2x squeeze range; exit on close through the middle band. Exit: square-off.
- Grid (as published, signal part): len = [20]; sd = [2.0, 2.5]; squeeze_lookback = [50, 100]; tf = [3, 5, 15]. Full variants with the exit block: 288.
- Trimmed grid: len = [20]; sd = [2.0]; squeeze_lookback = [50, 100]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC; the volume condition is dropped or uses option volume).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r215-bb-squeeze, book-sadowski-07, r71-p3-o; rejected.

### S060 Bollinger 5-min band close breakout (AlgoTest #7)

- Category: volatility. Signal source: the index.
- Sources: <https://algotest.in/blog/bollinger-bands-strategies-for-indian-traders/>
- Entry: 5-min close above the upper band -> long at next open; below lower -> short. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:15 - 11:30 entries. Strike: ATM.
- Stop: 50% of band width from entry. Target / trail: middle band or trail. Exit: 15:15.
- Grid (as published, signal part): sd = [2.0, 2.5]; last_entry = ["11:30", "14:30"]. Full variants with the exit block: 96.
- Trimmed grid: sd = [2.0]; last_entry = ["11:30", "14:30"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 'one of the most used intraday setups'.
- Repo (direct (same or nearly the same entry rule)): r52-h43-2, r126-bb; rejected.

### S061 Bollinger + RSI confluence reversal

- Category: volatility. Signal source: the index.
- Sources: <https://algotest.in/blog/bollinger-bands-strategies-for-indian-traders/>
- Entry: close below the lower band with RSI < 30 -> long next open; above upper with RSI > 70 -> short. Direction: CE / PE.
- Timeframe: 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: recent swing. Target / trail: middle band, then opposite band. Exit: square-off.
- Grid (as published, signal part): rsi_lv = [[30, 70], [25, 75]]; tf = [5, 15]. Full variants with the exit block: 96.
- Trimmed grid: rsi_lv = [[30, 70]]; tf = [5, 15]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r140-e3, book-fmchan-01; rejected (band reversion).

### S062 Bollinger band walk (pullback to middle band in a walk)

- Category: volatility. Signal source: the index.
- Sources: <https://algotest.in/blog/bollinger-bands-strategies-for-indian-traders/>
- Entry: 2+ closes at/above the upper band with a rising middle band, then pullback to the middle band -> long; mirror. Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: close beyond the middle band. Target / trail: hold while on the right side of the middle band. Exit: square-off.
- Grid (as published, signal part): n_walk = [2, 3]; tf = [5, 15]. Full variants with the exit block: 96.
- Trimmed grid: n_walk = [2]; tf = [5, 15]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S063 Bollinger + MACD F&O breakout (mid-week)

- Category: volatility. Signal source: the index.
- Sources: <https://algotest.in/blog/bollinger-bands-strategies-for-indian-traders/>
- Entry: 15-min close above the upper band with MACD above/crossing its signal -> CE; mirror PE; mid-week, not expiry day. Direction: CE / PE.
- Timeframe: 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: not stated. Target / trail: 20-30 NIFTY pts / exit through middle band or MACD cross. Exit: square-off.
- Grid (as published, signal part): target_pts_nifty = [20, 30, null, 25]; weekday_only = [true, false]. Full variants with the exit block: 192.
- Trimmed grid: target_pts_nifty = [25, null]; weekday_only = [false]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S064 Keltner channel breakout (EMA10, 1.5 ATR)

- Category: volatility. Signal source: the index.
- Sources: <https://fyers.in/blog/keltner-channel-trading-strategy/>, <https://id.tradingview.com/script/ek2aOo0g-Optimized-Keltner-Channels-Strategy-NIFTY/>, <https://www.stockgro.club/blogs/trading/keltner-channel-strategy/>
- Entry: close above the upper Keltner band (long) / below the lower (short). Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: just inside the channel. Target / trail: trail / middle line. Exit: square-off.
- Grid (as published, signal part): ema = [10, 20]; mult = [1.5, 2.0]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: ema = [10, 20]; mult = [1.5]; tf = [5, 15]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 'optimized for NIFTY' (script author).
- Repo (none): none; not tested in repo.

### S065 TTM squeeze (Bollinger inside Keltner) release

- Category: volatility. Signal source: the index.
- Sources: <https://cn.tradingview.com/script/v7qmcxJZ-Squeeze-Breakout-Strategy-KedArc-Quant>, <https://www.tradingview.com/script/M4iDUamP-Squeeze-Breakout-Confirmation-Strategy>
- Entry: BB(20,2) inside KC(20,1.5) for >= k bars; first bar out with momentum sign gives the side. Direction: momentum up -> CE, down -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: opposite KC band. Target / trail: momentum fades (2 bars). Exit: square-off.
- Grid (as published, signal part): min_squeeze_bars = [3, 6]; kc_mult = [1.5, 2.0]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: min_squeeze_bars = [3, 6]; kc_mult = [1.5]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r71-p3-o, r51-r29-boss-p5-15; rejected (squeeze release).

### S066 ATR / range-expansion candle breakout (Larry Williams volatility breakout)

- Category: volatility. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/breakout-trading-strategy>, <https://vn.tradingview.com/script/vvP1Wl1t-Options-Breakout-System-GS/>
- Entry: price moves k x previous-day range (or ATR) from today's open. Direction: up -> CE, down -> PE.
- Timeframe: 1 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: open. Target / trail: trail / close. Exit: square-off.
- Grid (as published, signal part): k = [0.3, 0.5, 0.7]; range_ref = ["prev_range", "atr5d"]. Full variants with the exit block: 144.
- Trimmed grid: k = [0.3, 0.5]; range_ref = ["prev_range"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC; R218 family 'mom' is close).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r1-2-nifty, r52-r1-1; rejected.

### S067 NR4 / NR7 day -> next-day range breakout

- Category: volatility. Signal source: the index.
- Sources: <https://www.kotakneo.com/stockshaala/swing-trading-strategies/bollinger-bands-volatility-breakouts-and-reversals/>, <https://onetradejournal.com/strategies/inside-bar-strategy>
- Entry: yesterday the narrowest range of 4 / 7 days; today trade the break of yesterday's high/low (or of the first 15 min). Direction: up -> CE, down -> PE.
- Timeframe: daily + 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: other side. Target / trail: 1-2x yesterday's range. Exit: square-off.
- Grid (as published, signal part): n = [4, 7]; trigger = ["prev_hl", "or15"]. Full variants with the exit block: 96.
- Trimmed grid: n = [4, 7]; trigger = ["prev_hl"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (daily bars from minutes).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-obuy-ga-11, book-sadowski-08, book-woods-12; rejected.

### S068 Inside bar breakout (intraday 15-min mother bar)

- Category: volatility. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/inside-bar-strategy>, <https://cn.tradingview.com/chart/BANKNIFTY/WkPAKcIa-Inside-Candle-Strategy-using-the-20MA-BANKNIFTY>
- Entry: a 15-min candle inside the previous one; close beyond the mother bar (with the 20 MA side in the TV variant). Direction: up -> CE, down -> PE.
- Timeframe: 15 min (5 min). Window: 09:45 - 14:30. Strike: ATM.
- Stop: other side of the mother bar. Target / trail: 1x / 1.5x / 2x mother range. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; ma_filter = [null, 20]; target_x = [1.0, 2.0]. Full variants with the exit block: 192.
- Trimmed grid: tf = [5, 15]; ma_filter = [null, 20]; target_x = [1.0]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r71-p1-o, book-porwal-01, book-woods-09; rejected.

### S069 VWAP side filter: CE above VWAP, PE below (trend)

- Category: vwap. Signal source: the index.
- Sources: <https://rupeezy.in/blog/vwap-trading-strategy-intraday-options>, <https://bankniftyoptions-com.pages.dev/artigos/banknifty-vwap-strategy>, <https://onetradejournal.com/strategies/vwap-trading-strategy>, <https://www.kotaksecurities.com/stockshaala/algorithmic-trading/algo-strategy-vwap-strategy-trade-like-big-players>
- Entry: 5-min close crosses VWAP (index futures VWAP); hold while on that side. Direction: above -> CE, below -> PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: close back across VWAP. Target / trail: trail. Exit: square-off.
- Grid (as published, signal part): vwap_src = ["twap_index", "fut_vwap", "opt_chain_volume_vwap"]; confirm_closes = [1, 2]. Full variants with the exit block: 144.
- Trimmed grid: vwap_src = ["twap_index"]; confirm_closes = [1, 2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), NIFTY futures volume (lake fut_1m) for a true VWAP. Testable: **proxy** (the index has no volume: TWAP (R154 E2, R218 family vwap) or a futures-volume VWAP from the lake).
- Source claims (unverified): '60% success, 1:1' (Scribd, no method).
- Repo (direct (same or nearly the same entry rule)): r154-e2-nifty-a, R218 family vwap (TWAP), app-lab-lab-block-entry-vwap-reclaim; rejected.

### S070 VWAP bounce / pullback in trend (engulfing at VWAP)

- Category: vwap. Signal source: the index.
- Sources: <https://www.tradingview.com/chart/BANKNIFTY/7JXBxPSe-The-VWAP-Bounce-Strategy-BankNifty-Traders-Favourite-Setup>, <https://rupeezy.in/blog/vwap-trading-strategy-intraday-options>
- Entry: trend up (higher highs above VWAP); price returns to VWAP and a bullish engulfing / rejection prints -> long; mirror. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: below the pullback low. Target / trail: day high / 1:2. Exit: square-off.
- Grid (as published, signal part): vwap_src = ["twap_index", "fut_vwap"]; touch_tol_pct = [0.02, 0.05, 0.03]. Full variants with the exit block: 144.
- Trimmed grid: vwap_src = ["twap_index"]; touch_tol_pct = [0.03]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), futures volume (lake). Testable: **proxy** (VWAP needs volume (TWAP proxy)).
- Source claims (unverified): 'one of the most popular and reliable' (TV idea).
- Repo (direct (same or nearly the same entry rule)): book-aziz-03, book-aziz-04; rejected.

### S071 VWAP reclaim / rejection

- Category: vwap. Signal source: the index.
- Sources: <https://www.sahi.com/blogs/vwap-scalping-strategy-for-nifty-and-bank-nifty-3-setups-that-work>, <https://in.tradingview.com/ideas/vwaprejection>
- Entry: price below VWAP reclaims it with momentum (close above + next candle holds) -> long; repeated failure at VWAP -> short. Direction: CE / PE.
- Timeframe: 3 / 5 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: back across VWAP. Target / trail: not stated. Exit: square-off.
- Grid (as published, signal part): vwap_src = ["twap_index", "fut_vwap"]; hold_bars = [1, 2]. Full variants with the exit block: 96.
- Trimmed grid: vwap_src = ["twap_index"]; hold_bars = [1, 2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP needs volume).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): app-lab-lab-block-entry-vwap-reclaim, book-aziz-02; rejected.

### S072 EMA 9 + VWAP ITM option signal

- Category: vwap. Signal source: the index.
- Sources: <https://cn.tradingview.com/script/rBNnn5TH-NIFTY-EMA-9-VWAP-ITM-Option-Signals/>, <https://www.tradingview.com/script/2dvhxn9p-EMA-VWAP-Strategy/>, <https://th.tradingview.com/script/yA31QHRX-Rajiv-MTF-VWAP-EMA-Cross/>
- Entry: EMA9 crosses VWAP (or price above both EMA9 and VWAP after a cross). Direction: up -> ITM CE, down -> ITM PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ITM.
- Stop: 1.5 ATR / swing. Target / trail: 1:2 first target. Exit: square-off.
- Grid (as published, signal part): ema = [8, 9, 20]; vwap_src = ["twap_index", "fut_vwap"]. Full variants with the exit block: 144.
- Trimmed grid: ema = [9]; vwap_src = ["twap_index"]. Trimmed variants: 9.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP needs volume (TWAP proxy)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-obuy-gb-4, r177-ema-trend-vwap; rejected (EMA9 x TWAP).

### S073 VWAP stretch mean reversion (VWAP bands / ATR distance)

- Category: vwap. Signal source: the index.
- Sources: <https://in.tradingview.com/ideas/vwapbands>, <https://rupeezy.in/blog/vwap-trading-strategy-intraday-options>
- Entry: price more than k x ATR (or k sd band) from VWAP and a reversal candle -> trade back toward VWAP. Direction: stretched up -> PE, down -> CE.
- Timeframe: 5 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: beyond the stretch extreme. Target / trail: VWAP. Exit: square-off.
- Grid (as published, signal part): k = [1.5, 2.0, 2.5]; vwap_src = ["twap_index"]. Full variants with the exit block: 72.
- Trimmed grid: k = [2.0, 2.5]; vwap_src = ["twap_index"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP needs volume (TWAP proxy)).
- Source claims (unverified): 'highly probable' (unsupported).
- Repo (direct (same or nearly the same entry rule)): book-aziz-03; rejected.

### S074 Hammer at support (break of hammer high)

- Category: price-action. Signal source: the index.
- Sources: <https://upstox.com/?p=22501>, <https://onetradejournal.com/strategies/hammer-reversal-strategy>
- Entry: hammer (lower wick >= 2x body) at a support zone; entry on break of its high. Direction: CE (mirror shooting star -> PE).
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: hammer low. Target / trail: 1:1. Exit: square-off.
- Grid (as published, signal part): wick_body = [2.0, 3.0]; zone = ["prev_day_low", "intraday_swing_low", "any"]. Full variants with the exit block: 144.
- Trimmed grid: wick_body = [2.0]; zone = ["prev_day_low", "intraday_swing_low"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-atb-01, r126-candle; rejected.

### S075 Bullish / bearish engulfing near support / resistance

- Category: price-action. Signal source: the index.
- Sources: <https://upstox.com/?p=22511>, <https://in.tradingview.com/chart/SIEMENS/z3hydBNi-Bullish-Engulfing-Pattern-Spotting-Reversals-with-Discipline>
- Entry: after a down move, a green body engulfing the prior red body at a support zone -> long on its high break; mirror. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: pattern low. Target / trail: 1:1. Exit: square-off.
- Grid (as published, signal part): need_zone = [true, false]; min_prior_move_atr = [1.0, 2.0]. Full variants with the exit block: 96.
- Trimmed grid: need_zone = [true]; min_prior_move_atr = [1.0, 2.0]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-sadowski-04, book-porwal-03; rejected.

### S076 Three-bar reversal

- Category: price-action. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/three-bar-reversal-strategy>
- Entry: bar 1 trend bar, bar 2 new extreme, bar 3 closes beyond bar 1's mid / high. Direction: bullish -> CE, bearish -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: bar 2 extreme. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; at_day_extreme = [true, false]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5, 15]; at_day_extreme = [true]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r71-p7-o, r71-p7-rt; rejected (three-bar reversal at the day's extreme).

### S077 Three white soldiers / three black crows

- Category: price-action. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/three-white-soldiers-strategy>
- Entry: three consecutive strong same-colour candles closing near their highs after a decline. Direction: soldiers -> CE, crows -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: first candle low. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; min_body_pct = [0.5, 0.7, 0.6]. Full variants with the exit block: 144.
- Trimmed grid: tf = [5, 15]; min_body_pct = [0.6]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-atb-04; rejected.

### S078 Marubozu breakout (full-body candle)

- Category: price-action. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/marubozu-breakout-strategy>
- Entry: a marubozu (body >= 90% of range, range >= k x ATR); next candle breaks its high/low. Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: candle midpoint. Target / trail: 1-2x candle range. Exit: square-off.
- Grid (as published, signal part): body_min = [0.85, 0.9]; range_atr = [1.0, 1.5]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: body_min = [0.85]; range_atr = [1.0, 1.5]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r155-f18-r72-a; body filter on R72 rejected.

### S079 Golden rejection candle (long-wick rejection, next-candle break)

- Category: price-action. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/KtetgZfc-Golden-Rejection-Candle-Strategy-Catch-Explosive-Intraday-Moves>
- Entry: a candle with a long rejection wick at a level; enter when the next candle breaks its high (bullish) / low. Direction: CE / PE (ATM or slightly ITM).
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM / ITM1.
- Stop: rejection extreme. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): wick_range = [0.5, 0.66, 0.6]; tf = [5, 15]. Full variants with the exit block: 144.
- Trimmed grid: wick_range = [0.6]; tf = [5, 15]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r126-candle, R195 opposing-wick filter; rejected (wick patterns).

### S080 15-min candle breakout plan (close beyond level, next-candle break, +/-50 pts)

- Category: price-action. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/7iAIDqZZ-Nifty-Trading-Strategy-for-01st-December-2025>, <https://in.tradingview.com/chart/NIFTY1%21/eoMItu2V-Nifty-Futures-Trading-Strategy-for-01st-July-2025>, <https://in.tradingview.com/chart/NIFTY/7TECkjAK-Nifty-Trading-Strategy-for-07th-August-2025>
- Entry: 15-min candle closes beyond a marked level (prior swing / day range); next candle breaks its high (long) / low (short). Direction: CE / PE.
- Timeframe: 15 min. Window: 09:30 - 14:30 (avoid lunch). Strike: ATM.
- Stop: breakout candle extreme or 50 pts. Target / trail: +50 NIFTY pts or 1:2. Exit: square-off.
- Grid (as published, signal part): level = ["prev_day_hl", "first_15_hl", "swing20"]; target_pts_nifty = [30, 50, null]. Full variants with the exit block: 216.
- Trimmed grid: level = ["first_15_hl", "swing20"]; target_pts_nifty = [50, null]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r154-e1-nifty-a; related (OR15 break) rejected.

### S081 Double top / double bottom neckline break

- Category: price-action. Signal source: the index.
- Sources: <https://in.tradingview.com/ideas/doubletoporbottom/page-3>, <https://vn.tradingview.com/chart/NIFTY/Ec5JafxZ-Nifty-confirms-double-bottom-but-is-it-enough>
- Entry: two swing lows within tol, neckline break on close (bottom -> long); mirror. Direction: bottom -> CE, top -> PE.
- Timeframe: 5 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: inside the pattern. Target / trail: measured move. Exit: square-off.
- Grid (as published, signal part): tol_pct = [0.05, 0.1]; swing_bars = [5, 10]. Full variants with the exit block: 96.
- Trimmed grid: tol_pct = [0.05, 0.1]; swing_bars = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): RR 1:11+ (one post).
- Repo (direct (same or nearly the same entry rule)): r71-p5-o, r71-p5-rt, book-atb-13; rejected.

### S082 Trendline break (with retest)

- Category: price-action. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/trendline-breakout-strategy>, <https://in.tradingview.com/ideas/optionstrader>
- Entry: close beyond a line through the last two swing highs (lows); optional retest hold and VWAP side. Direction: break up -> CE, down -> PE.
- Timeframe: 5 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: back inside the line. Target / trail: previous swing / 1:2. Exit: square-off.
- Grid (as published, signal part): swing_bars = [3, 5, 8]; need_retest = [false, true]. Full variants with the exit block: 144.
- Trimmed grid: swing_bars = [5]; need_retest = [false, true]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC (algorithmic trendline = pivots)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-porwal-04, book-atb-06; rejected.

### S083 Darvas box breakout

- Category: price-action. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/darvas-box-strategy>
- Entry: box = N bars without a new high/low; close above box top (long) / below bottom (short). Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: other side of the box. Target / trail: trail. Exit: square-off.
- Grid (as published, signal part): box_bars = [3, 5]; tf = [5, 15]. Full variants with the exit block: 96.
- Trimmed grid: box_bars = [3, 5]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-porwal-05; rejected.

### S084 Flag / pole continuation

- Category: price-action. Signal source: the index.
- Sources: <https://www.tradingview.com/ideas/goldencandle>
- Entry: impulse of >= k x ATR, then a tight counter-drift of 3-8 bars; break of the flag in the impulse direction. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: flag extreme. Target / trail: pole length. Exit: square-off.
- Grid (as published, signal part): pole_atr = [2, 3]; flag_bars = [3, 6, 4]. Full variants with the exit block: 144.
- Trimmed grid: pole_atr = [2, 3]; flag_bars = [4]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r71-p4-o, r71-p4-rt; rejected.

### S085 Bull trap / bear trap (failed break of day high/low reclaimed)

- Category: price-action. Signal source: the index.
- Sources: <https://in.tradingview.com/ideas/marketrap>, <https://onetradejournal.com/strategies/opening-range-reversal-strategy>
- Entry: price breaks the day's high (or PDH), then closes back below within k bars -> short; mirror at the low. Direction: failed high -> PE, failed low -> CE.
- Timeframe: 5 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: trap extreme. Target / trail: day's other side / 1:2. Exit: square-off.
- Grid (as published, signal part): level = ["day_hl", "pdh_pdl"]; k_bars = [2, 4, 3]. Full variants with the exit block: 144.
- Trimmed grid: level = ["day_hl", "pdh_pdl"]; k_bars = [3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): book-porwal-10, book-porwal-11, r52-r1-7; proposed (R104 books) / turtle-soup rejected.

### S086 Fair value gap (first FVG of the day, retrace entry)

- Category: smc-ict. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/fair-value-gap>, <https://www.tradingview.com/script/bWCnYln2/>
- Entry: 3-candle imbalance; limit entry on the first return into the gap in its direction. Direction: bullish FVG -> CE, bearish -> PE.
- Timeframe: 1 / 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: beyond candle 1. Target / trail: 2R. Exit: square-off.
- Grid (as published, signal part): tf = [1, 5]; min_gap_pct = [0.02, 0.05, 0.03]; rr = [1.5, 2.0]. Full variants with the exit block: 288.
- Trimmed grid: tf = [1, 5]; min_gap_pct = [0.03]; rr = [2.0]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r1-6-nifty, r130-sweep-v2, r133-s2-v1-e2; rejected.

### S087 Liquidity sweep -> FVG (Silver Bullet style, Indian windows)

- Category: smc-ict. Signal source: the index.
- Sources: <https://www.tradingview.com/script/bWCnYln2/>, <https://www.udemy.com/course/liquidity-fvg-mastery-for-banknifty/>, <https://www.tradingview.com/ideas/ictsilverbullet>
- Entry: a swing high/low (or PDH/PDL) is swept, then the first FVG in the opposite direction is entered on retrace. Direction: sweep of lows -> CE, highs -> PE.
- Timeframe: 1 / 5 / 15 min. Window: 09:15-10:45 and 13:45-15:15 (course); ICT 10-11 NY has no IST equivalent. Strike: ATM.
- Stop: sweep wick. Target / trail: 2R. Exit: square-off.
- Grid (as published, signal part): swing_src = ["pdh_pdl", "swing_1h", "or15"]; tf = [1, 5]; window = ["all", "course_windows"]. Full variants with the exit block: 288.
- Trimmed grid: swing_src = ["pdh_pdl", "or15"]; tf = [5]; window = ["course_windows"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): '70% win rate' (Silver Bullet video digest, not Indian).
- Repo (direct (same or nearly the same entry rule)): r91-s15, r130-sweep-v2, r133-s2-v1-e2, r126-sweep; rejected.

### S088 Order block (first return to the block)

- Category: smc-ict. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/order-block-trading>, <https://in.tradingview.com/chart/NIFTY/6ON7BvLY-NIFTY-50-ICT-SMC-Analysis-April-7-2025>
- Entry: last opposite candle before an impulse that breaks structure; enter on the first return. Direction: bullish OB -> CE, bearish -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond the block. Target / trail: 2R / next liquidity. Exit: square-off.
- Grid (as published, signal part): tf = [5, 15]; impulse_atr = [1.5, 2.0]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5, 15]; impulse_atr = [1.5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r131-s8-v2, r132-s8-v1-nev, r62b-15m-tch-x-st; rejected.

### S089 Break of structure / CHoCH (market structure)

- Category: smc-ict. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/market-structure-trading>, <https://onetradejournal.com/strategies/smart-money-concepts>, <https://in.tradingview.com/ideas/optionstrategies/>
- Entry: close beyond the last swing high after a higher low (BOS) or the first opposite break (CHoCH). Direction: bullish -> CE, bearish -> PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: last swing. Target / trail: next swing / 2R. Exit: square-off.
- Grid (as published, signal part): swing_len = [3, 5]; kind = ["bos", "choch"]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: swing_len = [3, 5]; kind = ["choch"]; tf = [5]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r90-a1, r140-j1, r90b-c5l; rejected.

### S090 CISD (change in state of delivery)

- Category: smc-ict. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/ict-trading>, <https://in.tradingview.com/ideas/ictconcepts/page-3>
- Entry: after a run of down candles, a close above the open of the last down run (bullish CISD); mirror. Direction: CE / PE.
- Timeframe: 1 / 5 min. Window: 09:20 - 14:30. Strike: ATM.
- Stop: run extreme. Target / trail: 2R. Exit: square-off.
- Grid (as published, signal part): tf = [1, 5]; min_run = [2, 3]. Full variants with the exit block: 96.
- Trimmed grid: tf = [5]; min_run = [2, 3]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r132-s3-v1-e2, r133-s3-v3-e0, app-cisd-network-paper; rejected (S3-V2-E3 runs as Boss's paper exception).

### S091 Turtle soup (false break of PDH/PDL)

- Category: smc-ict. Signal source: the index.
- Sources: <https://in.tradingview.com/ideas/marketrap>, <https://onetradejournal.com/strategies/smart-money-concepts>
- Entry: price takes out PDH/PDL by a little, then closes back inside within k bars. Direction: PDH false break -> PE, PDL -> CE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond the false break. Target / trail: VWAP / opposite level. Exit: square-off.
- Grid (as published, signal part): k_bars = [1, 3, 2]; max_poke_pct = [0.1, 0.2]. Full variants with the exit block: 144.
- Trimmed grid: k_bars = [2]; max_poke_pct = [0.1, 0.2]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r1-7; rejected.
- Note: close to S085; S085 also covers the intraday day-high trap.

### S092 OI build-up quadrant (long build-up / short covering -> CE)

- Category: option-chain. Signal source: the index.
- Sources: <https://www.tradingview.com/chart/BANKNIFTY/oomgZYtu-Option-Chain-Analysis-Open-Interest-OI>, <https://in.tradingview.com/chart/NIFTY/JQTL8XYx-Smart-OI-Analysis-Read-Positioning-Not-Just-Numbers/>
- Entry: 15-min change: price up + futures OI up (long build-up) or price up + OI down (short covering) -> CE; price down + OI up / down -> PE. Direction: CE / PE.
- Timeframe: 15 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: quadrant flips. Exit: square-off.
- Grid (as published, signal part): window_min = [15, 30]; oi_src = ["futures_oi", "chain_oi_atm5"]. Full variants with the exit block: 96.
- Trimmed grid: window_min = [15, 30]; oi_src = ["chain_oi_atm5"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option / futures OI (lake). Testable: **proxy** (OI is in the lake's option files (r54data reads 'oi'), not in the R218 cubes: needs a join).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r155-f11-e3-b, r167-r51-flow-t-3lot, r139a-of1; rejected (as filters).

### S093 PCR level (PCR > 1 bullish / < 0.7 bearish) bias

- Category: option-chain. Signal source: the index.
- Sources: <https://www.indmoney.com/learn/fno/put-call-ratio-pcr>, <https://groww.in/blog/advanced-option-chain>
- Entry: intraday PCR (OI, ATM +/- 5) above / below thresholds gives the side; enter on the next 5-min break. Direction: PCR high -> CE, low -> PE (contrarian at extremes).
- Timeframe: 15 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: PCR crosses back. Exit: square-off.
- Grid (as published, signal part): hi_lo = [[1.0, 0.8], [1.2, 0.7]]; mode = ["trend", "contrarian"]. Full variants with the exit block: 96.
- Trimmed grid: hi_lo = [[1.0, 0.8]]; mode = ["trend", "contrarian"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option OI (lake). Testable: **proxy** (needs the lake OI join).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r105f-b-o1, r105f-c-o1; rejected (PCR filter on R51 / R72).

### S094 PCR change (15-min rise -> CE)

- Category: option-chain. Signal source: the index.
- Sources: <https://dev.to/shaktitiwari/nifty-options-trading-with-live-order-flow-oi-pcr-and-xgboost-complete-guide-1gg0>, <https://www.indmoney.com/learn/fno/put-call-ratio-pcr>
- Entry: PCR rose by >= d over 15 min (put writing) -> CE; fell -> PE. Direction: CE / PE.
- Timeframe: 15 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: PCR change reverses. Exit: square-off.
- Grid (as published, signal part): d = [0.05, 0.1, 0.2]; window_min = [15, 30]. Full variants with the exit block: 144.
- Trimmed grid: d = [0.1]; window_min = [15, 30]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option OI (lake). Testable: **proxy** (needs the lake OI join).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r139a-of1, r155-f12-e1-a; rejected.

### S095 Call OI unwinding at resistance -> breakout (put OI unwinding at support -> breakdown)

- Category: option-chain. Signal source: the index.
- Sources: <https://www.tradingview.com/chart/BANKNIFTY/oomgZYtu-Option-Chain-Analysis-Open-Interest-OI>
- Entry: highest-call-OI strike above spot loses >= x% OI in 15 min while price approaches it -> CE on the strike break. Direction: CE / PE.
- Timeframe: 5-15 min. Window: 09:45 - 14:30. Strike: ATM.
- Stop: back below the strike. Target / trail: next OI wall. Exit: square-off.
- Grid (as published, signal part): unwind_pct = [5, 10, 20]. Full variants with the exit block: 72.
- Trimmed grid: unwind_pct = [10, 20]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option OI (lake). Testable: **proxy** (needs the lake OI join).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): iv1-o3, r105f-b-o2; rejected.

### S096 Max-pain drift on expiry (noon above max pain -> PE)

- Category: option-chain. Signal source: the index.
- Sources: <https://www.sahi.com/blogs/nifty-expiry-day-strategies-scalping-guide>, <https://groww.in/blog/max-pain-theory>, <https://www.niftytrader.in/markets/max-pain-in-options-expiry-trading-guide-india/>
- Entry: expiry day 12:00: spot well above max pain -> PE (below -> CE), only with ORB / VWAP / OI agreement. Direction: CE / PE.
- Timeframe: 15 min. Window: 12:00 - 14:00 on expiry day. Strike: ATM.
- Stop: premium. Target / trail: max pain. Exit: 15:05.
- Grid (as published, signal part): dist_pct = [0.3, 0.5]; need_confirm = [true, false]. Full variants with the exit block: 96.
- Trimmed grid: dist_pct = [0.3, 0.5]; need_confirm = [false]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), option OI (lake). Testable: **proxy** (needs OI for max pain; R218 bars expiry-day entries (rule must be lifted for this study)).
- Source claims (unverified): 'more theory than fact' (sources).
- Repo (near (as a filter, mirror or related rule)): r16, r25-t2; R16 descriptive (adopted as a finding); R25 T2 hero rule rejected.

### S097 Option-premium breakout (signal on the option's own chart)

- Category: option-chain. Signal source: the index.
- Sources: <https://www.wavesstrategy.com/blog/Option-using-keltnerchannel-volumeprofile-kst>, <https://in.tradingview.com/chart/BANKNIFTY/IqkPBOpC-Banknifty-Trading-Plan-for-24-Jan-2022>
- Entry: breakout of the option premium above its own range / Keltner band. Direction: the option itself.
- Timeframe: 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: premium trail. Exit: square-off.
- Grid (as published, signal part): src = ["option_chart"]. Full variants with the exit block: 24.
- Trimmed grid: -. Trimmed variants: 0.
- Data: option minute OHLCV (R218 cubes). Testable: **no** (NOT the default: the signal is on the option's price (CLAUDE.md: label, report separately, Boss switches on). Excluded from the search).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r51-r45-f-a, r129-gamma-g1; rejected (option-chart rules).

### S098 VIX filter: buy breakouts only when VIX > 13-14 and rising

- Category: vix. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/KNEHC3RH-Survive-Succeed-as-an-Option-Buyer-Use-This-2-Step-Filter/>, <https://www.5paisa.com/blog/using-india-vix-for-intraday-trading>, <https://www.tradingview.com/chart/NIFTY/tVtKiBKA-How-to-Use-India-VIX-to-Size-Your-Positions>
- Entry: base entry = ORB (S001) / Supertrend (S031); take it only if VIX >= level and VIX up on the day. Direction: base side.
- Timeframe: as base. Window: as base. Strike: ATM.
- Stop: as base. Target / trail: as base. Exit: square-off.
- Grid (as published, signal part): vix_min = [12, 13, 14]; need_rising = [true, false]; base = ["S001", "S031"]. Full variants with the exit block: 288.
- Trimmed grid: vix_min = [13]; need_rising = [true, false]; base = ["S001", "S031"]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), INDIAVIX 1-min (lake index_1m_INDIAVIX). Testable: **proxy** (VIX minutes are in the lake, not the R218 cubes: needs a join).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r188-s5-vix313, r144c-vixdiv-gap-low, r170-orb-e10-3lot; rejected.

### S099 VIX spike -> CE (panic reversal)

- Category: vix. Signal source: the index.
- Sources: <https://www.5paisa.com/blog/using-india-vix-for-intraday-trading>, <https://www.tradingview.com/chart/NIFTY/gyC0ZB4A-Power-of-India-Vix>
- Entry: India VIX up >= x% intraday with the index down; first 5-min higher low -> CE. Direction: CE.
- Timeframe: 5 min. Window: 10:00 - 14:30. Strike: ATM.
- Stop: day low. Target / trail: VWAP / 1:2. Exit: square-off.
- Grid (as published, signal part): vix_jump_pct = [5, 8, 12, 10]. Full variants with the exit block: 96.
- Trimmed grid: vix_jump_pct = [5, 10]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), INDIAVIX (lake). Testable: **proxy** (needs the VIX join).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r1-9; rejected.

### S100 VIX regime sizing / skip (VIX < 13 normal, high VIX smaller)

- Category: vix. Signal source: the index.
- Sources: <https://www.tradingview.com/chart/NIFTY/tVtKiBKA-How-to-Use-India-VIX-to-Size-Your-Positions>
- Entry: risk filter on any base strategy: skip or halve size above a VIX band. Direction: base side.
- Timeframe: daily. Window: all day. Strike: ATM.
- Stop: as base. Target / trail: as base. Exit: square-off.
- Grid (as published, signal part): vix_skip = [18, 22, 25]. Full variants with the exit block: 72.
- Trimmed grid: -. Trimmed variants: 0.
- Data: INDIAVIX (lake). Testable: **no** (a 1-lot account cannot size down; a skip-only version is S098's mirror (covered there)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r104-new-n3, r167-r72-ctx-t-3lot; rejected.
- Note: sizing rule, not an entry; kept for completeness.

### S101 Hero-zero: cheap OTM after 13:30 on expiry day on a breakout

- Category: expiry. Signal source: the index.
- Sources: <https://fyers.in/community/t/what-is-zero-to-hero-options-strategy-on-expiry-day/18841>, <https://www.samco.in/knowledge-center/articles/zero-to-hero-option-trading-strategy/>, <https://upstox.com/learning-center/futures-and-options/expiry-trading-strategies-risk-and-opportunities-in-the-stock-market/article-1536/>, <https://in.tradingview.com/chart/CNXFINANCE/pPf2esO5-Expiry-Day-Special-Analysis-Hero-Zero-Trade-will-be-by-1-15pm/>
- Entry: expiry afternoon: index breaks the day's range (or 13:00-13:30 range); buy a Rs 2-10 OTM option on that side. Direction: break up -> OTM CE, down -> OTM PE.
- Timeframe: 5 min. Window: 13:00 - 15:00 expiry day. Strike: OTM priced Rs 2-10 / 2-4 strikes out.
- Stop: full premium (or -50%). Target / trail: 5x / 10x or 15:15. Exit: 15:15.
- Grid (as published, signal part): start = ["13:00", "13:30", "14:00"]; price_band = [[2, 5], [5, 10], [10, 20]]; trigger = ["day_hl", "range_1300"]. Full variants with the exit block: 432.
- Trimmed grid: start = ["13:30", "14:00"]; price_band = [[5, 10], [10, 20]]; trigger = ["day_hl"]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (option minutes cover strikes within 12 steps; R218's no-expiry-entry rule must be lifted for this family).
- Source claims (unverified): Samco example Rs 5 option; Upstox: avoid for beginners.
- Repo (direct (same or nearly the same entry rule)): r98-hero-75, r25-h0, r43-base, r129-gamma-g3; rejected.

### S102 Gamma blast (expiry 13:30-14:30 high-volume breakout, ATM)

- Category: expiry. Signal source: the index.
- Sources: <https://enrichmoney.in/blog/gamma-blast-strategy-nse-options-expiry>, <https://groww.in/blog/expiry-day-trading>
- Entry: expiry day after 13:30/13:45: index breaks out with an IV spike; buy ATM or 1-OTM. Direction: CE / PE.
- Timeframe: 5 min. Window: 13:30 - 14:30 entries. Strike: ATM / OTM1.
- Stop: 50 pts or 30% premium. Target / trail: 1.5-2x. Exit: 15:15.
- Grid (as published, signal part): start = ["13:30", "13:45"]; iv_spike = [false, true]; strike = ["ATM", "OTM1"]. Full variants with the exit block: 192.
- Trimmed grid: start = ["13:30", "13:45"]; iv_spike = [false]; strike = ["ATM"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), IV (lake) for the IV-spike variant. Testable: **yes** (the IV-spike variant needs the lake's iv column (proxy); the rest is in the cubes; needs expiry entries allowed).
- Source claims (unverified): gamma > 0.002 threshold (blog).
- Repo (direct (same or nearly the same entry rule)): r129-gamma-g3, r129-gamma-g4, r197-expiry-d6; rejected.

### S103 Expiry-day +10% scalp / expiry ORB

- Category: expiry. Signal source: the index.
- Sources: <https://www.angelone.in/knowledge-center/futures-and-options/expiry-day-option-buying-strategy>, <https://algotest.in/blog/nifty-expiry-day/>, <https://www.sahi.com/blogs/nifty-expiry-day-strategies-scalping-guide>
- Entry: expiry day: 15-min ORB or VWAP break; buy ATM; take +10-20% quickly. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 12:00 expiry day. Strike: ATM.
- Stop: -20 / -30%. Target / trail: +10% / +20%. Exit: 15:05.
- Grid (as published, signal part): target_pct = [10, 20]; trigger = ["or15", "twap_cross"]. Full variants with the exit block: 96.
- Trimmed grid: target_pct = [10, 20]; trigger = ["or15"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (needs expiry entries allowed).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-obuy-gc-3, r92-c-orb; rejected.

### S104 BTST strong close (buy at 15:15, sell next morning)

- Category: expiry. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/btst-momentum-strategy>
- Entry: index closes in the top 10% of the day's range with a >= x% day; buy ATM CE near close, sell next day 09:20-10:00. Direction: CE (mirror PE).
- Timeframe: daily. Window: 15:10 entry. Strike: ATM (next weekly).
- Stop: next-day open gap against. Target / trail: next-morning exit. Exit: next day 10:00.
- Grid (as published, signal part): close_pos = [0.8, 0.9]; day_move_pct = [0.5, 1.0]. Full variants with the exit block: 96.
- Trimmed grid: close_pos = [0.9]; day_move_pct = [0.5, 1.0]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (overnight hold: outside R218's intraday MIS rule; prices exist across days for the same weekly series (an NRML side study)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-obuy-gc-14; rejected.

### S105 Volume breakout (range break on option-volume spike)

- Category: momentum-volume. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/volume-breakout-strategy>, <https://www.tradingview.com/ideas/goldencandle>
- Entry: close beyond the last N-bar range while volume >= k x average (index has none: ATM option volume or futures volume). Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: range opposite. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): n = [10, 20]; k = [1.5, 2.0, 3.0]; vol_src = ["atm_opt_vol", "fut_vol"]. Full variants with the exit block: 288.
- Trimmed grid: n = [20]; k = [2.0, 3.0]; vol_src = ["atm_opt_vol"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes), futures volume (lake) for the fut variant. Testable: **proxy** (option volume is in the R218 cubes (5th row); futures volume in the lake).
- Source claims (unverified): '77% historical accuracy' (promoter).
- Repo (direct (same or nearly the same entry rule)): r104-new-n1, r139a-v1, r167-r51-flow-t-3lot; rejected.

### S106 Momentum burst / big-candle continuation (body >= k x ATR, avoid chasing)

- Category: momentum-volume. Signal source: the index.
- Sources: <https://in.tradingview.com/chart/NIFTY/lks04vh7-Volatile-Market-Follow-These-Rules-Before-Trading/>, <https://onetradejournal.com/strategies/five-minute-scalping-strategy>
- Entry: a candle whose range >= k x ATR(14) closes in its top/bottom quarter; enter on the next candle's break (or on a 50% pullback). Direction: CE / PE.
- Timeframe: 1 / 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: candle midpoint. Target / trail: 1x candle range. Exit: square-off.
- Grid (as published, signal part): k = [1.5, 2.0, 3.0]; entry = ["next_break", "half_pullback"]; tf = [1, 5]. Full variants with the exit block: 288.
- Trimmed grid: k = [2.0, 3.0]; entry = ["next_break", "half_pullback"]; tf = [5]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC; R218 family 'mom' is close).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r52-r1-1, R218 family mom; rejected (noise-area momentum).

### S107 Opening-drive momentum (first 30 min move > x%, ride it)

- Category: momentum-volume. Signal source: the index.
- Sources: <https://www.elearnmarkets.com/webinars/intraday-momentum-trading-using-options>, <https://onetradejournal.com/strategies/intraday-trading-strategies>
- Entry: at 09:45 the index is >= x% from the open with closes near the extreme; buy in that direction. Direction: CE / PE.
- Timeframe: 15-30 min. Window: 09:45 - 10:15 entry. Strike: ATM.
- Stop: the open. Target / trail: trail / 13:30. Exit: 13:30 or square-off.
- Grid (as published, signal part): x_pct = [0.3, 0.5, 0.7]; check = ["09:45", "10:15"]. Full variants with the exit block: 144.
- Trimmed grid: x_pct = [0.3, 0.5]; check = ["09:45", "10:15"]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r128-t3b, r52-obuy-search-4; rejected.

### S108 Scalping 1-min EMA ribbon / Bank Nifty VWAP scalp

- Category: momentum-volume. Signal source: the index.
- Sources: <https://onetradejournal.com/strategies/bank-nifty-scalping-strategy>, <https://onetradejournal.com/strategies/scalping-strategy>, <https://www.5paisa.com/finschool/course/fno-360-an-ultimate-guide-to-futures-and-options-trading/scalping-strategies-in-fno-360/>
- Entry: 1-min: price above VWAP and EMA9 > EMA21, pullback to EMA9 -> long; fixed 10-15 pt targets. Direction: CE / PE.
- Timeframe: 1 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: -10 pts / -15%. Target / trail: +10-15 pts. Exit: square-off.
- Grid (as published, signal part): target_pts_nifty = [10, 15, 20]; vwap_src = ["twap_index"]. Full variants with the exit block: 72.
- Trimmed grid: target_pts_nifty = [10, 20]; vwap_src = ["twap_index"]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP leg needs volume (TWAP proxy)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r154-e3-nifty-b, r170-orb-z1-1lot, r168-fresh-banknifty-a; rejected (10-15 point scalps).

### S109 EMA cross + RSI + ADX autotrade (V2)

- Category: combo. Signal source: the index.
- Sources: <https://in.tradingview.com/script/e7XQPek8-EMA-Cross-RSI-ADX-Autotrade-Strategy-V2/>
- Entry: EMA fast/slow cross with RSI on the trade's side of 50 and ADX > threshold. Direction: CE / PE.
- Timeframe: 5 / 15 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: premium. Target / trail: opposite cross. Exit: square-off.
- Grid (as published, signal part): emas = [[9, 21], [8, 21]]; adx_min = [20, 25]; tf = [5, 15]. Full variants with the exit block: 192.
- Trimmed grid: emas = [[9, 21]]; adx_min = [20, 25]; tf = [5, 15]. Trimmed variants: 36.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r177-ema-adx, r44-ema821-adx15, r43-ema921-adx20; rejected.

### S110 9/21 EMA + ADX>25 + 1h trend + VWAP + 2 ATR stop (full PDF rule)

- Category: combo. Signal source: the index.
- Sources: <https://www.sahi.com/blogs/ema-scalping-strategy-the-9-21-crossover-setup-for-nifty-and-bank-nifty>, <https://in.tradingview.com/script/R5xQUH7D-KIRA-INVESTORS>
- Entry: 9/21 cross on 15-min with ADX > 25, H1 close > H1 EMA21, price on the VWAP side; index stop 2 x ATR(14). Direction: CE / PE.
- Timeframe: 15 min. Window: 09:30 - 14:30. Strike: ATM / ITM1.
- Stop: 2 x ATR on the index. Target / trail: 2R. Exit: square-off.
- Grid (as published, signal part): adx_min = [20, 25]; atr_stop = [1.5, 2.0]. Full variants with the exit block: 96.
- Trimmed grid: adx_min = [25]; atr_stop = [1.5, 2.0]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP leg needs volume (TWAP)).
- Source claims (unverified): none.
- Repo (direct (same or nearly the same entry rule)): r177-ema-all-three, r177-ema-all-variants, r177-ema-atr-stop; rejected (R177 tested Boss's PDF version).

### S111 Supertrend + EMA on Heikin-Ashi 5-min (TunoTrend-style)

- Category: combo. Signal source: the index.
- Sources: <https://www.tradingview.com/script/PcEJvRil-TunoTrend-Buy-and-Sell-Signals-Intraday-Options>
- Entry: HA candles; Supertrend green and close above EMA -> CE; mirror PE. Direction: CE / PE.
- Timeframe: 5 min (15 min if VIX >= 13). Window: 09:30 - 14:30. Strike: ATM.
- Stop: Supertrend line. Target / trail: flip. Exit: square-off.
- Grid (as published, signal part): st = [[10, 2], [10, 3]]; ema = [20, 50]. Full variants with the exit block: 96.
- Trimmed grid: st = [[10, 3]]; ema = [20, 50]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC (HA built from it)).
- Source claims (unverified): none.
- Repo (near (as a filter, mirror or related rule)): r71-p6-o, r126-st; related rejected.

### S112 Breakout + retest + VWAP algorithm

- Category: combo. Signal source: the index.
- Sources: <https://in.tradingview.com/ideas/optionstrader>
- Entry: break of the N-bar range, retest of the broken level within k bars that holds, price on the VWAP side -> enter on the retest bar's close. Direction: CE / PE.
- Timeframe: 5 min. Window: 09:30 - 14:30. Strike: ATM.
- Stop: beyond the retest low. Target / trail: 1:2. Exit: square-off.
- Grid (as published, signal part): n = [12, 24]; k = [3, 6, 4]. Full variants with the exit block: 144.
- Trimmed grid: n = [12, 24]; k = [4]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **proxy** (VWAP leg needs volume (TWAP proxy)).
- Source claims (unverified): none.
- Repo (none): none; not tested in repo.

### S113 RSI-SMA crossover + ADX + EMA option buy (ATM weekly, 25-30% stop)

- Category: combo. Signal source: the index.
- Sources: <https://my.tradingview.com/script/pQtYceGa-RSI-SMA-ADX-EMA-Optimized-Strategy>
- Entry: RSI crosses its SMA upward with ADX rising and price above EMA -> buy ATM CE (mirror PE). Direction: CE / PE.
- Timeframe: 15 min. Window: 09:30 - 14:30. Strike: ATM current week.
- Stop: 25-30% of premium. Target / trail: opposite crossover. Exit: square-off.
- Grid (as published, signal part): rsi_sma = [[14, 9], [14, 14]]; adx_min = [null, 20]. Full variants with the exit block: 96.
- Trimmed grid: rsi_sma = [[14, 9]]; adx_min = [null, 20]. Trimmed variants: 18.
- Data: index OHLC 1-min (R218 cubes), option minute OHLCV (R218 cubes). Testable: **yes** (index OHLC).
- Source claims (unverified): 'optimized' (author).
- Repo (none): none; not tested in repo.
