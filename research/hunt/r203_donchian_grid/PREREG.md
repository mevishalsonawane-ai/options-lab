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

## Amendment A (30 Nov 2026, written before any R203 number was computed)

Everything here fills a gap the plan leaves open or states a difference from the app; nothing in the plan above changes.

**A1. The app's taking rules (android/engine/.../orb/DonchianArm.kt) against the plan.** Same: the index's 5-minute
bars, 09:15-anchored, one continuous series; a close above / below the previous 20 bars' extreme; entries 09:20 - 15:10;
never on the index's own expiry day; at most 2 entries a side a day; five indices; 1 lot; 1-ITM; -15% / +30% / 30 minutes.
Differences, kept as the plan says (the plan is frozen):
- the app allows one open position a SIDE per index (`mayTake`); the plan says one open position per INDEX. The plan's
  rule is used for every variant. The app cell (5 / 20 / OWN, 1-ITM) is also walked with the app's one-a-side rule as a
  labelled check (not a variant, not in BH, not a finalist candidate);
- the app squares off at 15:15; OWN and X4 use R29's square-off (open of 15:20; 15:05 on expiry days, which are never
  traded), as R200's `ref_own_*` did, so the parity holds. SCALED uses the plan's 15:15 cap (A4);
- the app may fill up to 2 minutes after the bar; R29 fills only at the next minute's open (no open there: no fill);
- the app picks the strike from the index close; R29 from its ATM table at the signal minute, 1 strike in the money
  (`sim.strike_for`, as R200);
- the app's optional Supertrend filter (R73 T7), R151's picker and Boss's exit rule V4 / V5 are not part of the plan's
  raw rule and are not applied.

**A2. Bars and breaks for any TF / N.** r196rules.bars5 generalised: bar b of a session holds rows TF*b .. TF*b+TF-1
(row 0 = 09:15) that have a printed close; open = the first printed minute's open, high / low over the minutes, close = the
last printed close. The session's last bar may be short (TF 10, 30: 15:25 / 15:15 onward). The channel of bar i is the
highest high / lowest low of bars i-N .. i-1 of the continuous series (NaN-propagating, as r72rules.Panel); a break needs
i >= N. Entry row er = TF*(b+1) (the minute after the bar's last minute), signal row t = er - 1, kept only when
5 <= er <= 355 (09:20 - 15:10). TF 5 / N 20 is R200's raw set by construction (tested).

**A3. G2's higher-timeframe filter.** HTF bars are built the same way. At an entry row er, the "last closed HTF bar" is
the latest HTF bar of the continuous series whose last row is before er (HTF*(j+1) <= er today, else the last bar of an
earlier session). Its mid-line is (highest high + lowest low) / 2 of the N_H HTF bars before it (r72rules.Panel's `mid`
convention: the channel excludes the bar itself). A call is kept if that bar's close is strictly above the mid-line, a put
if strictly below; equal or unknown (warm-up, NaN) is not kept. The filter removes a break before the walk: a removed break
holds no place and counts in no cap.

**A4. SCALED.** R29's `simulate` with -15% / +30% and the time stop at 6 bars of the ENTRY timeframe (6 x TF minutes from
the entry minute, counted as R29 counts its 30 minutes; G2: 6 x 3 or 6 x 5), and the square-off at min(R29's, 15:15 = row
360). A thin wrapper (r203run.scaled), tested.

**A5. The walk.** R51's `common.take` convention per index and day: breaks in time order; a break is passed over while a
trade is open (its entry row <= the open trade's exit row); a break with no strike, no option path or no fill is passed
over and does not count; the 2-a-side cap counts filled entries. The 1x and 2x costs are each walked on their own (the
exit row, so the next place, can differ). Every exit and cost is a separate walk.

**A6. Strikes.** 1-ITM is primary (every rule of the plan is judged on it). ATM is the check: walked for all 36 G1 cells x 3
exits and the finalists, at both costs; reported only, never ranked, never in BH.

**A7. Statistics.** On the walk's trades, 2x (primary) and 1x: trades, win % (net > 0), net, PF (row level), max DD on the
daily totals from 0 (r199models.money_stats), worst day (lowest daily total), day t = r199models.day_t on the daily totals
over days with at least one trade, one-sided p (t > 0). Years are calendar years (2021 = 1 Aug - 31 Dec). Finalist bar 2:
pooled design + 2025 day t >= 2.0 AND its BH q <= 0.10, BH over the 324 pooled one-sided p values (a variant with no p
counts in m with p = 1). Bar 4: the variant's max DD on design + 2025 pooled at 2x <= the app cell's on the same span.
Ties in pooled day t: lower variant id first.

**A8. Stability.** Same exit, 1-ITM, design net at 2x. A G1 cell's neighbours are the cells one step away in the ordered
TF list (1, 3, 5, 10, 15, 30) at the same N, and one step away in the ordered N list (10, 15, 20, 30, 40, 55) at the same TF
(2 - 4 neighbours; edges have fewer). All must be > 0. A G2 cell uses the neighbours of its base G1 cell (its entry TF and
N, same exit); the base cell itself is not required (it is a different variant).

**A9. Parity with R200.** The row keys (index, day, entry row, side) of every raw 5 / 20 break, Aug 2021 - 13 Nov 2026,
must equal R200's r51_base + r51_dropped; the OWN and X4 nets at 1x / 2x on ATM and 1-ITM must equal R200's `ref_own_*` /
`ref_x4_*` on the rows up to 31 Dec 2025 (2026 nets are not computed before the holdout step). Tolerance 1e-6 rupees.

**A10. The holdout guard.** The main run prices nothing after 31 Dec 2025 (a guard refuses 2026 days unless
results/HOLDOUT_READ exists). The final step writes results/HOLDOUT_READ (UTC time) and then walks the finalists AND the
app cell (5 / 20 / OWN, 1-ITM; needed for pass bar 3) over 1 Jan - 13 Nov 2026, once. With no finalist the holdout is not
read at all (the app cell's 2026 is not read either).

**A11. Data and costs.** As R200: index minutes from R198's lake and the joined lake; option tables by era (R199's for
the four indices, R199 liq's segments for BANKNIFTY); R29's fills (next open + 5 bps + 1 / 2 / 4 half-spread ticks by
volume, 2x half-spread primary, stops 10 bps and twice the ticks); obuy Costs("dated") charges; the dated lot size.

**A12. Run order if time runs short.** G1 (all exits) first, then G2 HTF 15 / 30, then HTF 60. Whatever is not run is
reported as not run; BH m stays 324 (a variant not run counts with p = 1).
