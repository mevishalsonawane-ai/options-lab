# R195 pre-registration: PR 19's filters, 20 Nov 2024 - 13 Nov 2026

Written 29 Nov 2026, before any R195 number was computed. Research only; nothing in `android/**` changes and PR 19 is
not touched. Owner: Boss (they/them). Boss, 29 Nov 2026: "first check git PR 19, then on basis of that do complete back
test", then "I said test from November 2024 till now".

**Signal source: the index.** R72: the five indices' 5-minute Donchian-20 breadth break. Liquidity 15+5: the index's 15 / 5
minute candles. D6: a NIFTY index cross of a round 100 with option-chain filters. Only options are bought.

## Data
The Drive lake (`gdrive:IraAlgo-data-lake`), copied 29 Nov 2026: index 1-minute and rolling index options (ATM-10..+10)
2024-2026 with the 20 Oct - 13 Nov 2026 fill / gap files joined (`r195data.py`). **The lake ends on 13 Nov 2026.** 14 - 28
Nov could not be fetched: the Dhan token in the environment had expired and no newer data exists on Drive. R51 clean
stores built with R186's `gap-build` (first tradable day 21 Nov 2024; 492 option days).

## Base (the app today) and variants
- R72: R186's engine, 1 lot, R151 picker (0.4656, a skipped break holds its place), breakeven at +10% and Boss's step lock
  (+Rs 1,000 a lot -> lock +500, ...; R186 `L500`). Variants: `EXBN` (no BANKNIFTY trades; BANKNIFTY still votes), `WICK`
  (opposing wick < 0.35), `BRK` (break >= 0.50 ATR(14)), `PR19` = all three (PR 19's `filteredSignals` defaults),
  `PR19+DAY1` = PR19 plus HybridBudgetSizing's one R72 trade a day and no entry after 13:30. A filtered break is removed
  before the walk (it frees its place), as PR 19's code does. Not tested: the optional straddle and FK semi-vol gates (off
  by default in the PR), and the same-bar ranking by break strength (the walk keeps its own order).
- Liquidity 15+5: R186's engine, 1 lot, breakeven at +10% or +Rs 1,000 a lot (R186 `LBE`). Variants: `EXBN`, `WICK`,
  `UP3_NO_STRADDLE` (both). The research engine has only the BANKNIFTY / FINNIFTY / MIDCPNIFTY books: PR 19's new NIFTY and
  SENSEX books and its straddle gate are not tested.
- D6 (NIFTY 0DTE): PR 19 does not define its inputs (max-OI distance, volume ratio and its rolling mean, OI changes, the
  delta's 3-bar change) or any exit but the 15:05 square-off. Tested in `r195d6.py` on the reading written there before it
  ran; labelled as that reading.

## Reported (no gate is passed or failed here)
Per variant and period (all; Nov 2024 - Dec 2025; Jan - Oct 2026; 1 - 13 Nov 2026), and per index: trades, win rate, net
rupees after charges, worst day, max drawdown, worst month. PR 19's own research (Jul 2024 - Oct 2026, not in the repo)
overlaps all of this window except 1 - 13 Nov 2026, so this is a check of its claims, not out-of-sample proof. No
Benjamini-Hochberg decision is taken; the log entries count the variants tried.

## Amendment A (29 Nov 2026, before any Amendment A number): the code PR 19 now ships (commit 00f3cc2d)

Boss: "You made file changes, as per that do backtest again". The app's opposing-wick filter is now a switch, off by default,
that only ever holds back LIVE entries; paper always enters. Re-run on the same data, window, engine and exits:
- `OFF` (the default): exactly today's app (no trade changes) - R72 `APP` and Liquidity `APP` again.
- `ON`, R72: today's app trades, minus those whose break bar's opposing wick is 35%+ (the live copy is not sent). The paper trade
  still enters, so its place in the caps stays taken: nothing is re-filled. (R195's `WICK` removed the break before the walk and
  let another break take its place - not what the app does.) The mark is made at the buy, after the caps and the picker, so a
  picker-skipped break is never counted.
- `ON`, Liquidity: the live entry is refused and its bar spent; a later bar can enter - R195's `WICK` (removed before the walk).
- Reported as before (periods, per index, trades, win rate, net, worst day, max drawdown, worst month), plus how many trades the
  switch holds back. Descriptive, same caveat: the filter was chosen on these years.
