# R203: Donchian across timeframes and parameters (pre-registered 30 Nov 2026)

Boss asked (30 Nov 2026): "Can we check donchain with multiple timeframes and multiple parameters". This plan was written
before any number was computed. Research only: nothing in the app changes.

Signal source: the index's own bars, for every rule. Only the option is bought.

## The rule family (R51 Donchian 20 generalised)
On an index's bars of timeframe **TF**, a bar that closes above the highest high of the previous **N** bars is a call break,
and one that closes below the lowest low of the previous **N** bars is a put break. The app's R51 is TF = 5 minutes, N = 20.

All variants share the app's taking rules:
- entries 09:20 - 15:10, at the minute after the break bar closes;
- never on the index's own expiry day;
- one open position per index;
- at most 2 entries per side per day;
- all five indices (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX);
- 1 lot;
- the strike is 1-ITM (the app's), with ATM reported as a check.

The bars are 09:15-anchored and run as one continuous series across sessions, as R51 does.

## The grid (fixed)
- **G1, single timeframe:** TF in {1, 3, 5, 10, 15, 30} minutes x N in {10, 15, 20, 30, 40, 55}. That is 36 cells.
- **G2, two timeframes:** an entry on the TF = 5 or 3-minute Donchian (N from G1's set) is taken only if the higher
  timeframe agrees. Agreement means the last closed bar of the higher timeframe (HTF in {15, 30, 60}) is above (for a call)
  or below (for a put) the mid-line of its own N_H-bar channel, N_H in {10, 20}. That is 2 x 6 x 3 x 2 = 72 cells.
- **Exits (each cell runs all three):**
  - **OWN:** R51's own -15% / +30% / 30 minutes;
  - **X4:** a -40% stop and a 30-minute hold;
  - **SCALED:** -15% / +30% with the time stop set to 6 bars of the signal's timeframe, capped at the 15:15 square-off.
- The total is (36 + 72) x 3 = 324 variants. All are logged; none is dropped.

## Prices and costs
- R29's engine: the next minute's open, half-spread from volume, 2x half-spread primary, and dated Zerodha charges.
- The lot size in force on the date.
- The data runs Aug 2021 - 13 Nov 2026 (the same eras as R199 / R200).

## Periods
- **Design:** Aug 2021 - Dec 2024. Every variant is computed and ranked here.
- **Confirm:** 2025, read after the design table is written, for every variant.
- **Locked holdout:** 1 Jan - 13 Nov 2026, read once, only for the finalists.
- Caveat: 2026 has been read for R51 by earlier studies (R195, R200), though never for these timeframes and lookbacks.

## Stability rule (stated now)
A cell counts only if its neighbours agree. Every G1 cell adjacent to it in TF or N must also be positive at 2x on design.
A lone peak does not count.

## Finalists (fixed)
At most 3, chosen on design + confirm only:
1. net > 0 at 2x cost on design AND on 2025;
2. day-level t >= 2.0 on design + 2025 pooled, after Benjamini-Hochberg across all 324 at q <= 0.10;
3. it passes the stability rule (for G2 cells, the same rule applies to the cells around its base G1 cell);
4. its max drawdown is no worse than the app's own cell (TF 5, N 20, OWN) over the same period;
5. ranked by pooled day t.

The app's own cell (5 / 20 / OWN) is always reported, as the comparison.

## Holdout pass bar (2026, read once)
A finalist passes if:
- its net is > 0 at 2x;
- its day t is >= 2.0;
- its net is above the app's cell on the same days.

A pass leads at most to a logged-only shadow arm, off by default, if Boss chooses one.

## Reported
For every variant, per year and per period: trades, win %, net, PF, max DD, worst day, day t.
- G1: a heatmap per exit (TF x N).
- G2: a table.
- Every variant has a registry row.
