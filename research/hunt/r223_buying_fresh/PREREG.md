# R223: option buying with a fresh angle (pre-registration)

Written 4 Dec 2026, BEFORE any R223 profit, loss, signal count or volatility statistic was computed. Research only:
nothing in the app changes. Boss: "Only option buying, start a new session with fresh perspective."

What had been done when this file was committed: the repo's earlier buying work was read (R192, R209 - R222, R128 T1 / T4,
h28, the book-bennett / fmbjork long-straddle entries); data files were located and their shapes printed (columns, first and
last dates, strikes per day, the expiry of each day). No option price was turned into a P&L, no realised or implied
volatility was computed, no signal was counted.

## 1. Why everything failed so far, and where a buyer can have an edge (the reasoning)

A bought option's P&L over a hold, to second order, is

    P&L  ~  delta x (index move)  +  1/2 gamma S^2 (realised variance - implied variance) x time  -  costs

The theta a buyer pays is, by construction, the market's price for the expected gamma P&L at the IMPLIED volatility. So a
buyer can only win from three things:

1. **Direction** (delta x move): the index must drift the buyer's way more than chance.
2. **The volatility gap** (realised > implied): the buyer wins on gamma only when the move that follows is bigger than the
   option priced. On average, index options are priced ABOVE what follows (the variance risk premium): R128 T4 measured it on
   4,194 intraday NIFTY straddles: -Rs 87 a trade before any cost. A buyer can only win this term in states where the premium
   turns negative, and those states must be visible beforehand.
3. **Costs** are a fixed toll per trade (spread, slippage, brokerage, STT on the sale). They do NOT grow with the holding time,
   while the move a buyer is paid for grows with the square root of the time held.

R209 - R222 traded 1-minute signals held minutes to hours: the most trades, the smallest move per trade, so the fixed toll is
the largest share of every rupee of move. That is the structural reason 2,196 + 538 intraday variants failed, not the choice of
indicator. A fresh angle therefore has to (a) trade rarely, (b) hold for days rather than minutes where the data allow, and
(c) buy only in states where term 1 or term 2 is plausibly in the buyer's favour. R223 tests exactly that, and nothing that
the repo has already tested (R192 K1 - K11 covered one-night directional holds, gap follow / fade, VIX spikes and 52-week
highs; gap continuation is therefore NOT re-tested here, see section 5).

## 2. Data (outside git) and the honest limits

The Drive lake and the R218 cubes used by R218 - R222 are NOT in this container (the Dhan token has expired; the Drive copy
needs a tool this session was not allowed to install). What exists:

- **Real option minutes**: the repo's public release `research-data` (`nifty_prev.parquet`, `nifty_year.parquet`): NIFTY
  index minutes and NIFTY weekly option minutes (O H L C, volume, OI), 1 Apr 2024 - 13 Apr 2026, one series per day (the
  nearest expiry that is not today), 20 strikes a day around the morning price (ATM +/- 10 x 50 points).
  `expiry_days.parquet`: the expiring NIFTY contract on expiry days, 9 Apr 2025 - 13 Apr 2026. `extra_series.parquet`: India
  VIX 1-minute, 1 Feb 2024 - 27 Feb 2026. SENSEX: index only, no options: **SENSEX is not tested** (stated now).
- **Daily history**: NIFTY 50 and India VIX daily O H L C from Yahoo Finance's public chart API, NIFTY from 17 Sep 2007 and
  VIX from 3 Mar 2008, to 3 Dec 2026. Cached in `~/.cache/iraalgo/r223/daily`.
- **Event calendar**: `research/hunt/r98/events.csv` (RBI, FOMC, US CPI, Budget, election; Aug 2021 - 2026 only).
- **No monthly series** and no next-week series exist here: the "positional with next-month options" direction is
  UNTESTABLE as stated. R223 holds the nearest weekly for up to 4 sessions instead (section 3).

Two layers, never added together:

- **Layer P (proxy, SYNTHETIC prices)**: every rule run on the daily NIFTY / VIX history 1 Jan 2009 - 13 Nov 2026 (2008 is the
  warm-up for the 252-day percentiles). The option is priced by Black-Scholes (r = 0, no dividends) with implied volatility
  = VIX / 100 x k(DTE) x skew(moneyness), where k and skew are MEASURED ONCE on the real data of 1 Apr - 31 Dec 2024 only
  (ATM implied volatility from the mid of the call and put closes at 09:17 and 15:19 vs the VIX minute; the median ratio per
  calendar DTE 1 - 8; skew: median IV / ATM IV per moneyness bin in units of sigma sqrt(T), per side). Synthetic money tests
  whether the UNDERLYING edge exists over 18 years; it cannot prove a real option profit (VIX is a 30-day index, weekly options
  only exist from 2019, spreads were wider early on).
- **Layer R (real prices)**: every rule run on the real NIFTY option minutes 1 Apr 2024 - 13 Apr 2026.
- **Locked slice L**: the daily data from 14 Nov 2026 to 3 Dec 2026 (newer than any data any study has read) is not opened
  until every other number is written to `results/`; it is then read once, proxy layer only (`results/LOCKED_READ`). It is
  ~14 sessions: reported, not judged.

What has been read before (honest): 2021 - 2026 option minutes were read by R186 - R222. The real layer's dates (Apr 2024 -
Apr 2026) are therefore NOT unseen. The daily NIFTY history 2006 - 2026 was read by R192 (synthetic, one-night holds) and
R102 (sign rules). No R223 rule is fitted on any of it; the guard against luck is BH over all variants, profit in every year
at 2x on both layers, walk-forward picks inside the proxy layer, and the locked slice.

## 3. Common rules (every variant)

- **Signal source: the NIFTY index** (daily closes / highs / lows), India VIX daily closes as the implied-volatility context,
  and the calendar. No rule reads an option's own price to decide. Option BUYING only.
- **Decision** after the close of session t-1 from completed daily bars only; **entry** at the open of session t: real = the
  open of the 09:17 minute (row 2) per leg; proxy = Black-Scholes at NIFTY's daily open with VIX(t-1 close).
- **Contract**: the nearest weekly expiry that is not today (real: the day's series in the file; proxy: a synthetic weekly
  calendar, Thursday to 31 Aug 2025 and Tuesday from 1 Sep 2025, moved to the previous session on a holiday; checked against
  the real expiries and every mismatch reported). ATM = the index at the decision price rounded to 50. Strikes as each family
  says. The same contract is held to the exit.
- **Exit**: at 15:20 (real: the open of the 15:20 minute, row 365; proxy: Black-Scholes at the daily close with that day's VIX
  close) on the first of: the hold's last session; the session BEFORE the contract's expiry session (the hold is cut there,
  so nothing is held into expiry day; F2 alone may exit at 15:20 ON the expiry session, section 4); the stop; the target.
- **Stop and target are judged at 15:20 each session on the position's whole premium** (closing basis; a long option's
  loss is also capped at its premium). Every trade has a stop and an exit.
- One position at a time per variant: a signal while a position is open is skipped.
- **Size**: 1 lot at TODAY's NIFTY lot (65) as the primary. Proxy: 65 x 25,000 / index at entry (constant notional, so a
  2009 rupee is a 2026 rupee). Real: 65; the dated lot (25 / 75 / 65) is also reported.
- **Costs**: per leg and order. Real: R218's fills (price x FB / FS, plus half-spread ticks from the leg's 5-minute volume:
  >= 20 lots 1 tick, > 0 2 ticks, none 4; stop exits x FST and twice the ticks). Proxy: 1 tick per side for strikes within 3
  steps of ATM, 2 beyond; doubled before 2016 (thinner early markets). **2x = R186 SLIP2 (1.001 / 0.999 / 0.998, 2 x ticks),
  the primary; 1x = SLIP1 (1.0005 / 0.9995 / 0.999, 1 x ticks).** Charges: `obuy.costs.Costs("dated")` per order.
- A real-layer leg with no print in the 3 minutes from its fill row is no trade (entry) or exits at its last close before
  (exit, priced against us: x FS less the ticks); counts are reported.

## 4. The families and their grids (signal on the index; every grid point is priced and reported)

**M0 (measurement, not a test)**: the variance gap. Proxy: VIX(t) vs the realised volatility of the next 5 sessions, by
year and by state (VIX percentile, RV10 / VIX, pre-event, compression). Real: the weekly ATM implied volatility at 15:19 vs
the realised volatility to the session before expiry. It decides nothing; it shows where term 2 of section 1 is negative.

**F1 cheap volatility: buy the ATM straddle (call + put, same strike) when implied looks cheap against realised** (36):
- trigger (6): RV10 / VIX >= 0.9; >= 1.0; >= 1.1 (RV10 = annualised close-to-close volatility of the last 10 sessions);
  VIX in the lowest 20% of its last 252 sessions; HAR forecast / VIX >= 1.0; >= 1.1 (HAR: next-5-day variance regressed on
  1 / 5 / 22-day realised variance, refitted each January on all earlier years only, first fit Jan 2011 on 2008 - 2010).
- hold (3): 1, 2, 3 sessions (1 = out the same day at 15:20).
- exit (2): stop -30% of the straddle premium; stop -30% plus target +40%.

**F2 scheduled events: buy the ATM straddle the session before** (8):
- event set (4): RBI policy; FOMC (the India session after the US decision); Budget + Lok Sabha results; all of these.
- exit (2): 15:20 on the event session; 15:20 on the session after.
- entry at the open of the session BEFORE the event session; stop -30%. Contract: the nearest weekly whose expiry session is
  ON or after the exit session (exit on the expiry session at 15:20 is allowed for this family; real prices for that come
  from `expiry_days.parquet`, which starts 9 Apr 2025; earlier such trades are "no data" and counted).
- Events exist from Aug 2021 only: the proxy layer runs F2 on Aug 2021 - Nov 2026.

**F3 positional trend: buy the ATM call on a daily breakout up, the ATM put on a breakout down** (24):
- breakout (3): close above the highest close / below the lowest close of the previous 10, 20, 55 sessions.
- hold (2): 2, 4 sessions (cut at the session before expiry).
- strike (2): ATM; 1 in the money (call ATM - 50, put ATM + 50).
- volatility filter (2): none; VIX at or below its 252-session median (options not dear).
- stop -35% of premium, target +60%.

**F4 compression then expansion: buy the ATM straddle after a quiet stretch** (9):
- trigger (3): NR7 (the day's high - low the smallest of the last 7); NR7 and an inside day; RV20 in the lowest 10% of its
  last 120 sessions.
- hold (3): 1, 2, 3 sessions. Stop -30%, no target.

**F6 convexity / tail: far out-of-the-money, tiny cost** (16):
- trigger (2): the first session after each weekly expiry (every week); the same, only when VIX is in the lowest 20% of its
  252 sessions AND NIFTY closed within 2% of its 252-session high (complacency).
- structure (2): the put only; put + call (strangle).
- distance (2): 8 or 10 strikes (400 / 500 points) out of the money.
- target (2): 3x or 5x the premium paid. Stop -60%. Held at most to the session before expiry.

Total: **93 variants** (36 + 8 + 24 + 9 + 16). Every one is priced on both layers at 1x and 2x. Not run (with the reason):
gap continuation (R192 K6, R146: tested); next-month positional (no data); SENSEX (no options here).

## 5. The bar (all must hold for a PASS)

1. **Real layer, 2x**: net > 0 in each of 2024 (Apr - Dec), 2025 and 2026 (Jan - 13 Apr), and >= 30 trades.
2. **Proxy layer, 2x**: net > 0 in every calendar year with a trade (2009 - 2026; F2 2021 - 2026).
3. **Walk-forward (proxy)**: in each family, each test year 2013 - 2026 (F2: 2023 - 2026) is traded by the variant with the
   best 2x net on all earlier years (5-session embargo); the family's walk-forward series must be > 0 in total and in at
   least 2 / 3 of its test years. The variant must belong to a family that passes.
4. **Ruin** (`robust.mc_days`, Rs 50,000 start, touching Rs 25,000, 10,000 resamples of trading days, no-trade days as 0):
   under 10% on the proxy (paths of 1,250 sessions, about 5 years) AND on the real layer (paths as long as the layer).
5. **Luck**: day sign-flip p (proxy) < 0.05, random-entry twins (200: the same number of entries on random eligible sessions,
   same structure, hold and exits; proxy) p < 0.05, and **BH q < 0.10 across all 93** (on the proxy sign-flip p; the real-layer
   q is also reported).
6. **Neighbours**: every one-step grid neighbour is profitable at 2x on the proxy.
7. **Look-ahead**: `robust.scramble_guard` on every family's signal and the HAR forecast: replacing every daily bar after the
   decision changes no decision.
8. **Locked slice**: read once after all the above are written, reported (too short to judge alone).

A variant that fails any line is a fail and is reported as one. Nothing is re-tuned after the numbers. A pass would be a
candidate for a paper arm / shadow switch only, never for live use.

## 6. Outputs

`results/` (summary JSON, every variant at 1x / 2x on both layers, per-year, walk-forward, M0), `visual/r223.html`,
`research/experiments/entries/r223-buying-fresh.yaml` with the `validation:` block.

## Amendment A (4 Dec 2026, after the first run, before any amended number)

The first run (kept as it ran in `results/original_calendar_clock/`) priced the proxy with CALENDAR time to expiry. Its
proxy straddles made Rs 9 - 36 lakh while the same rules on real option prices lost in almost every variant, and M0 showed
realised volatility BELOW VIX in every year and every state. The cause is the clock, not the rules: with calendar time a
09:17 -> 15:20 hold is charged a quarter of a calendar day of variance, while the market charges (and the index delivers)
most of a whole trading day's variance in those hours; overnight and weekends are charged too much. The calendar-clock proxy
therefore hands a same-day option buyer free variance. Its numbers are reported as they came, labelled "biased (calendar
clock)", and are NOT used for any pass.

The amended proxy (the only change; rules, grid, costs and the bar are unchanged):
- **Trading-time clock**: variance time to 15:30 on the expiry session = f x (1 - g) + m, in sessions, / 252 years, where f
  = the share of today's session still to run (minutes to 15:30 / 375), m = the number of sessions after today up to and
  including the expiry session (each a full overnight + day), and g = the share of a session's variance that arrives
  overnight, measured once on NIFTY's daily bars 2009 - 2023 (mean squared open gap / mean squared close-to-close return;
  index only, no option, no rule).
- k(DTE) and the skew are measured again under this clock, on the same Apr - Dec 2024 real data, by the same method.
- A new diagnostic: for every structure, the same entry sessions priced on both layers in Apr 2024 - Apr 2026: the
  correlation of the per-trade net and the mean difference (proxy - real), for both clocks. It says how far the proxy can be
  trusted; it chooses nothing.

## Amendment B (5 Dec 2026, after Boss shared the Drive lake, before any lake option price is turned into a P&L)

Boss shared the Drive data lake (`IraAlgo-data-lake`, public link) on 5 Dec 2026. It holds NIFTY index and VIX minutes and
NIFTY WEEK and MONTH rolling option minutes (ATM-10..+10, Dhan expiry code 1) from 2 Aug 2021 (weekly to 13 Nov 2026 with the
16 Nov fill; monthly to 19 Oct 2026). Copied to `~/.cache/iraalgo/r223/lake` (outside git). What changes:

1. **Real layer L (lake)**: the same 93 variants priced on the lake's weekly series 2 Aug 2021 - 13 Nov 2026, same code and
   costs. Contracts are rebuilt from the rolling rows by (side, strike); the expiry of each day's series comes from the
   weekly calendar (Thursday, Tuesday from 1 Sep 2025, holiday -> previous session), checked against the price behaviour on
   expiry days and against the release files on their overlap (1 Apr 2024 - 13 Apr 2026) BEFORE any outcome: matched contracts
   must agree (median absolute close difference reported); if they do not, the build is fixed and the check repeated, still
   before any outcome.
2. **Bar line 1 becomes**: real (lake) 2x net > 0 in every calendar year 2021 (Aug - Dec) to 2026 (to 13 Nov), and >= 30
   trades. Ruin and sign-flip on the real layer use the lake span. The release-layer numbers stay reported as they were.
   For these rules the lake's Aug 2021 - Mar 2024 and 14 Apr - 13 Nov 2026 are unseen; this run is their one read.
3. **F7, longer-dated (monthly) options, positional** (10 new variants; BH is over all 103):
   - contract: the near-month series (the only monthly series in the lake); entry only when its expiry session is at least
     hold + 3 sessions after the entry session, so nothing is cut by expiry; exit at 15:20 of the hold's last session, or the
     stop / target (15:20 closing basis);
   - F7a trend (4): F3's 20- / 55-day closing breakout (no VIX filter), ATM call / put, hold 5 / 10 sessions, stop -35%,
     target +60%;
   - F7b cheap volatility (4): F1's RV10 / VIX >= 1.0 and VIX percentile <= 0.2 triggers, ATM straddle, hold 5 / 10, stop -30%;
   - F7c drift (2): an ATM call whenever no position is open (always), and only when NIFTY closed above its 200-session average;
     hold 10, stop -35%, target +60%.
   - Proxy: a synthetic monthly calendar (last Thursday; last Tuesday from Sep 2025; holiday -> previous session). k(DTE) for
     9 - 35 days is measured on the monthly series Apr - Dec 2024 by the same method (buckets 9 - 15, 16 - 25, 26 - 35).
4. The locked slice (14 Nov - 3 Dec 2026) stays as read (proxy only); the lake ends 13 Nov 2026.

## Amendment C (5 Dec 2026, a pricing bug found by checking the lake run, before its results were reported)

A real-layer leg with no 15:20 print was valued at its last close within 5 sessions, else Rs 0. On 10-session monthly holds
a strike often leaves the ATM +/- 10 window for longer, so whole straddles were valued at Rs 0 (e.g. 7 Jun 2022, 7 Jun 2024)
and stopped out. That is a data artefact, not a market price. From now on a missing leg is valued at its intrinsic value on
the 15:20 index (R222's rule for bought legs: no time value, so still priced against the buyer). Both real layers (release
and lake) are re-run with this one change; the earlier release-layer numbers stay in git history (commit ea67a04f4), and
results/ holds the re-run. Nothing else changes.
