# R227: a direction filter from R226's best direction-finders on R51, R72 and Liquidity 15+5 (pre-registration)

Written 9 Dec 2026, BEFORE any R227 number was computed: no arm trade list exists in this container yet and no filtered trade
has been priced. Research only: nothing in the app changes. Owner: Boss (they/them).

Boss, 9 Dec 2026, after R226's direction check: "Can we use that in our strategies?", then "Yes" to testing a direction filter
on all three arms.

**Signal source: the index.** The arms' entries are unchanged (their index signals). The filter reads another strategy's
position, computed by PyneCore on the same index's bars. Only the option is bought.

## What is known before this file (stated, so the choice is not hidden)

The three filter strategies were chosen from R226's direction check (r226direction.py, 9 Dec), which read NIFTY / SENSEX over
2021 - 2026, a span that includes this study's window. That check picked them for calling direction both ways, beating the
market's own up / down rate in every year and on both indices. So there is no untouched holdout, and the choice is in-sample
for NIFTY / SENSEX. BANKNIFTY, FINNIFTY and MIDCPNIFTY were never scored by it.

## The arms (R224's rebuild, exactly)

The rebuild follows R224's line:
- The Drive lake for 2024 - 13 Nov 2026 (five indices plus INDIA VIX) is joined by `r195data.py`.
- R186's clean day stores are built by `r186study.py gap-build`.
- R224's `run_arm` produces the walked base trades at 1x and 2x.

The arms run as the app runs them, at 1 lot, from 20 Nov 2024 to 13 Nov 2026:
- **R51 Donchian 20** and **R72 Breadth Donchian**: V5 (the arm's own exits, breakeven at +10%, the L500 step lock) and the
  R151 picker.
- **Liquidity 15+5**: V4 (its own exits, breakeven at +10% or +Rs 1,000).

Parity, checked before any filter: R224's numbers.

| Arm | Trades | Net at 1x | Net at 2x |
|---|---|---|---|
| R51 | 3,014 | Rs 2,26,092 | Rs 1,11,318 |
| R72 | 2,315 | Rs 3,56,892 | Rs 2,72,043 |
| Liquidity | 1,296 | Rs 2,28,558 | Rs 1,43,311 |

If parity fails, nothing is priced and the reason is reported.

## The filter strategies (fixed now)

| Id | R226 strategy | Setting | Chart |
|---|---|---|---|
| TS | Trend Surfers - Breakout + Alerts | s2 | 5 min |
| HULL | 72s Strategy: Adaptive Hull Moving Average+ | s1 | 15 min |
| LUBE | LUBE | s0 | 5 min |

- Each is run unmodified by PyneCore, as R226 did, on each index the arm trades.
  - NIFTY and SENSEX: R226's existing runs (bars from 2021).
  - BANKNIFTY, FINNIFTY and MIDCPNIFTY: new runs on bars built the same way (`r226data.bars`) from the joined lake, from 1 Jan
    2024.
- **Position state at a minute T** (an index, a day and a minute row): long, short or flat.
  - A PyneCore position is open at T when its entry's decision minute is at or before T and its exit's decision minute is
    after T.
  - Decision minutes follow R226's mapping, Amendment G included: a fill at a bar's open is decided on the previous minute;
    with process_orders_on_close, a fill at the close is decided at the bar's last minute; otherwise a fill is decided on the
    first minute touching its price.
  - Exits are mapped the same way, on whatever day they fall. A position held overnight stays open into the next session.
  - Several open positions resolve to the last one entered.
- **The arm's decision minute T** is its trade's signal row (`er_sig`), the minute whose close decides the entry. (Corrected
  by Amendment A: `er_sig - 1`.)

## The rules (fixed now)

- **AGREE**: take a CE buy only when the filter is long at T, and a PE buy only when it is short. Flat or opposite: skip.
- **NOTOPP**: skip only when the filter is in the opposite position at T. Flat or same side: take.
- A skipped trade is removed from the walked list, and the walk is not re-run. This matches the app's skips (the picker's): a
  skipped break still holds its side and counts in the day's caps, so it never frees a place for another trade.
- **Primary tests**: 3 strategies x 2 rules x 3 arms = 18.
- **Neighbours**, also in the Benjamini-Hochberg count: the same strategy and rule at its other two settings (s0 / s1 / s2), on
  the same chart, giving 36 more.
- **54 tests in all, in one BH pass.**

## Costs and periods

- **2x** (primary): R186's SLIP2, as R224. **1x**: SLIP1. Dated charges and whole lots.
- **Periods**: P1 20 Nov 2024 - 30 Jun 2025; P2 1 Jul 2025 - 28 Feb 2026; P3 1 Mar - 13 Nov 2026.

## Pass bar (per arm and primary rule, all at 2x, 1 lot; every test must hold)

1. **Costs and walk-forward.** The filtered arm's 2x net is at least the base's in each of P1, P2 and P3, and above 0 in each.
   Nothing is fitted, so each period judges the same fixed rule.
2. **Luck (random-skip twin).** Draw 1,000 random sets of the base's trades, each the same size as the filter's skip count
   (seed 227).
   - p = (1 + the number of twins whose net is at least the filter's) / 1,001.
   - p < 0.05, and BH q < 0.10 over the 54.
   - Paired day sign-flip p (filtered day P&L minus base day P&L) is reported beside it.
3. **Monte Carlo.** The Rs 50,000 ruin chance (touching Rs 25,000; 10,000 resampled day paths) is not above the base's.
4. **Overfitting.** Both neighbours (the other two settings, same rule) also have a 2x net at least the base's over the whole
   window.
5. **Look-ahead.**
   - Unit tests: the position state at T reads only decisions at or before T, and a planted later decision changes nothing
     before it.
   - R226's scramble result for each filter strategy, which must be clean with entries checked.
6. **Survivorship.** Not applicable (index options).
7. **Unseen years 2021 - 24.** Not run: the 2021 - 24 arm stores and trades (R210 / R211 U) are not in this container, and
   rebuilding them is a separate job. Stated now; it counts against the walk-forward test.
8. **Paper / forward.** A pass would go to the app only as a shadow switch, off by default, logging "would have skipped (direction
   filter)". Live skips would need Boss's choice under the safety rules.

## Reported for every test

Trades kept and skipped; win rate; 2x and 1x net; each period's net; worst month; max drawdown; ruin; twin and sign-flip p; and
q. For the skipped trades: their count, net and win rate. A filter that only skips losers would show a negative skipped net.

A fail is reported as a fail, never re-tuned.

## Amendment A (9 Dec 2026, before any filtered number; a mapping error found by the code's own check)

The arm's decision minute is **`er_sig - 1`**, not `er_sig`. In R186's rows `er_sig` is the candidate's fill row: the entry is
tried at that minute's open (`r106engine.entry_info`), so the signal was decided at the close of the minute before. Reading the
filter at `er_sig` would have used one minute after the decision. `r227study.decision_T` now uses `er_sig - 1`. The
assertion that stopped the first run (fill row not after the decision) now checks `er >= er_sig` (the real fill is never
before the tried row). The base trades and parity were computed; no filtered trade had been priced.
