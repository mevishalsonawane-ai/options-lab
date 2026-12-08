# R225: market-lab's "VCP tightening break" swing rule, tested properly (pre-registration)

Written 6 Dec 2026, BEFORE any R225 signal, trade or return was computed. Research only: nothing in the app changes.

Boss, 6 Dec 2026: "Test the VCP rule properly", after the review of github.com/heysanjeevv/market-lab (commit ba3f771,
3 Nov 2026, MIT licence), whose Swing Lab promotes this rule as its candidate on survivorship-biased data.

What had been done when this file was written: the market-lab code was read; NSE's bhavcopy archive was checked to be
reachable (two files fetched, sizes only) and the download of every session's file from 1 Jan 2016 was started. No price
from those files has been read into any calculation.

## 1. The rule (market-lab's own, ported line for line from lab/swing.py `s_vcp`, `features`, `follow` and
lab/swing_live.py `CAND`)

Signal source: the stock's own daily bars, and NIFTY 50's daily close for the market filter. Long only, delivery (CNC).
- Stock trend: close > SMA200, SMA50 > SMA200, EMA20 > SMA50.
- Near the high: close >= 0.92 x the highest high of the previous 252 sessions.
- Tightening: the previous 10 sessions' range (highest high - lowest low) < 3.6 x ATR(14) (the code's `1.8 * atr * 2`; its
  docstring says 1.8 ATR, its rules text and code say 3.6: the code is what is tested).
- Trigger: close > the previous 10 sessions' highest high, and volume > 1.3 x the previous 50 sessions' average volume.
- Market filter: NIFTY 50 closed above its 200-day average on the signal day.
- Entry: the next session's open. Stop: the previous 10 sessions' lowest low - 0.3 x ATR(14), set before entry; a trade
  whose risk is over 25% of the entry is skipped (as the code).
- Exit "rr3_40": target entry + 3 x risk, or the close of the 40th session; a session opening through the stop sells at the
  open, else at the stop; stop before target in the same session.
- One trade at a time per stock. Portfolio: at most 10 positions of equal size (1/10 of equity at the day's open... see
  below), signals of a day taken in order of 63-day strength against NIFTY, one position per stock.

## 2. What is fixed against market-lab's test

1. **Survivorship**: market-lab tests today's Nifty 500 + F&O list over 5 years. R225 uses NSE's daily cash-market
   bhavcopy (every EQ-series stock traded that session, delisted ones included), identity by ISIN (renames kept). The
   universe each session = the 500 EQ stocks with the highest average traded value over the previous 60 sessions, among
   those with at least 260 sessions of history: known on that day, no future membership.
2. **Corporate actions**: bhavcopy prices are raw. A split, bonus or rights issue is detected from NSE's own adjusted
   previous close (PREVCLOSE / previous session's CLOSE differs by more than 2%), and earlier prices (and volumes, inversely)
   are back-adjusted by that factor. market-lab's own guard stays: no trade within 5 sessions of a daily move over 35%.
3. **Costs at Boss's size**: Rs 50,000, 10 positions of Rs 5,000 (market-lab assumes Rs 1 lakh a position). Delivery:
   brokerage Rs 0, STT 0.1% on the buy and the sell, stamp 0.015% on the buy, NSE transaction 0.00297% a side, SEBI 0.0001% a
   side, DP charge Rs 15.93 (incl. GST) per sale, GST 18% on transaction + SEBI. Slippage: 1x 0.05% a side (market-lab's),
   2x 0.10% a side (primary). Whole shares only (a Rs 5,000 slot buys floor(5,000 / price) shares; a stock above Rs 5,000
   cannot be bought and the next signal is taken). Also reported at Rs 1 lakh a position for comparison with market-lab.
4. **Look-ahead in market-lab's portfolio**: it sizes a day's buys from that day's closes. R225 sizes from the previous
   close's equity.
5. **Unseen years**: market-lab's history is Yahoo's last 5 years (about Nov 2021 - Nov 2026). 2017 - 2021 (to 31 Oct
   2021) was not available to its author: it is the out-of-sample test. 4 Nov - today 2026 is newer than its commit
   (reported, too short to judge).

## 3. Grid (every variant reported; BH across all)

Tightening {3.0, 3.6, 4.2} ATR x near-high {0.90, 0.92, 0.94} x volume {1.2, 1.3, 1.5} = 27 entry variants, each with exits
{rr3_40 (primary), rr2_20, trail3 (3-ATR chandelier from the close, breakeven after 1R, 120 sessions)} = 81. Primary =
3.6 / 0.92 / 1.3 / rr3_40, market-lab's rule. Portfolio size k = 10 primary; k = 5 (Rs 10,000 a position) reported for the
primary only (counted: 82 tests).

## 4. Periods

Signals from 1 Jan 2017 (2016 is indicator warm-up). U = 1 Jan 2017 - 31 Oct 2021 (unseen by market-lab), M = 1 Nov 2021 -
3 Nov 2026 (market-lab's own years), N = 4 Nov 2026 - last file (new, reported only).

## 5. The bar (all, at 2x, Rs 5,000 positions, for a PASS)

1. Trades: average net per trade > 0 in U and in M, and positive in at least 7 of the 10 calendar years 2017 - 2026.
2. Portfolio (Rs 50,000, k = 10): ends above NIFTY 50 (price index, buy and hold from the same start) over U, over M and
   over 2017 - 2026, after all costs.
3. Ruin: chance that Rs 50,000 touches Rs 25,000 under 10% (10,000 block-bootstrap paths of 20-session blocks of the
   portfolio's daily returns, the length of 2017 - 2026).
4. Luck: 200 random-entry twins (the same number of entries per year, drawn from stock-days in the universe that pass only
   the trend filter and the market filter, same stop rule and exit): twin p < 0.05 on the average net per trade; and BH q
   < 0.10 across the 82 tests (one-sided t-test of the per-trade net > 0).
5. Neighbours: every one-step neighbour of the primary in the 27-grid has a positive average net per trade at 2x over
   2017 - 2026.
6. Look-ahead: `robust.scramble_guard` on the signal and the universe (bars after the decision day replaced by noise change
   no decision); entries only at the next open.
7. Survivorship: pass by construction (section 2.1), with the count of universe names that later stopped trading reported.
8. Paper / forward: n/a for research; a pass would be a paper idea only (the app has no stock-delivery arm).

Reported for the primary: trades, win rate, average win / loss, net per trade 1x / 2x, by year, portfolio CAGR, max
drawdown, worst month, against NIFTY 50 and against market-lab's own universe (today's Nifty 500 list only, same code) to
show the size of the survivorship effect.

## Amendment A (6 Dec 2026, before any R225 signal, trade or return was computed)

Section 2.2's method does not work: NSE's bhavcopy PREVCLOSE is NOT adjusted on split / bonus ex-dates (checked by hand on
TATASTEEL 28 Jul 2022 1:10, IRCTC 28 Oct 2021 1:5, NESTLEIND 5 Jan 2024 1:10: PREVCLOSE = the old unadjusted close). NSE's
corporate-actions service was not used (not reachable from this environment). Replacement, decided on these three checks and on
the event counts only:

- A session is a split / bonus / consolidation ex-date when its open / the previous close is within 4% of a standard ratio
  (1/2, 1/3, 2/3, 1/4, 1/5, 2/5, 3/5, 1/10, 1/20, 2, 3, 4, 5, 10), the previous close is Rs 10 or more (a one-tick jump in a penny
  stock is not a split), and the median of that session's and the next 4 closes is within 25% of previous close x ratio (a split's
  level holds; a bad print reverts). Where PREVCLOSE does differ from the previous close by more than 2% (97 cases), that ratio is
  used as before. The factor is the standard ratio, not the measured gap.
- Splits that change the ISIN are chained by symbol (the new ISIN's first session = the session after the old one's last, same
  symbol): 464 links.
- Result on 2016 - 2026: 679 events (582 by the gap, 179 of them on an ISIN-link day; 97 by PREVCLOSE). Known checks pass:
  TATASTEEL 2022-07-28 0.1, IRCTC 2021-10-28 0.2, NESTLEIND 2024-01-05 0.1 and 2025-08-08 0.5, HDFCBANK 2019 / 2025 0.5, RELIANCE
  2017 / 2024 0.5, INFY 2018 0.5, WIPRO 2017 / 2024 0.5, BAJFINANCE 2016 / 2025 0.1.
- Risk: a real crash (or jump) that happens to land on a standard ratio and holds would be read as a split and hidden. Sensitivity,
  added to the report: the primary re-run without any trade on a stock with a gap-detected event NOT on an ISIN-link day inside
  [signal - 260 sessions, exit]. Missed actions (a rights issue, a ratio not in the list) stay as raw moves; market-lab's 35% guard
  catches the large ones.
- Rights issues and special dividends are not adjusted (no ratio in the data); their gaps are small.

## Amendment B (6 Dec 2026, AFTER Amendment A's trades were seen: a data fix, stated as such)

What had been seen: a smoke run of the primary on Amendment A's panel (6,736 trades from 2017, average +1.71% a trade at 2x,
by year 2017 - 2026), its 23 worst trades (losses past -1.3R), and the per-variant counts and averages a full run printed before
it crashed in the sensitivity step (nothing was saved). The worst trades showed missed bonus issues: GAIL Jan 2017, WIPRO Mar 2019,
ASTRAL Mar 2021 (1:3, a 0.75 gap), VBL Jun 2021, MHRIL Sep 2021 and others: Amendment A's gap rule looked only outside 0.7 - 1.4,
so 1:3 / 1:4 / 1:5 bonuses (0.75 / 0.80 / 0.83) were missed and booked as losses. ADANIENT Aug 2018 is the Adani Gas
demerger (not adjustable from these data).

Fix (no rule, grid, period or bar changes): Yahoo Finance's split events for every stock ever in the universe or in
today's Nifty 500 list (1,419 symbols; no other stock's prices are used) (Yahoo records bonuses as
splits; one request per symbol, cached outside git), each used only where the bhavcopy's own open gap on that ex-date agrees with
Yahoo's ratio within 10% (a wrong-symbol match is refused). Amendment A's gap rule still covers every other session (and stocks
Yahoo does not know, mostly delisted ones). Demergers stay unadjusted (a known bias: a demerger's ex-date drop is booked as a
loss when a trade holds through it). Amendment A's run is reported beside B's, so the effect of this fix is visible. Because
it was found by looking at losses, it can only be judged as a data fix: the bar is unchanged and nothing else is re-tuned.
