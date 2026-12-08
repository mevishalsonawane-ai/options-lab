# R208: R52's 2-lot partial + trail with a "free trade" link (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "can we enhance 2 lots: partial + trail (lot 2 under 65%) more to get more win rate and profit".
This plan was written before any number was computed. Research only: nothing in the app changes. The eight standard tests
apply.

Signal source: the index (R52's value area and 09:20 open). Only the option is bought.

## The idea
In R207, the two lots were priced independently: lot 2 never reacted to lot 1's target being hit. Here lot 2 is linked to
lot 1. Once lot 1 sells at its target, lot 2's stop moves up to a locked level and lot 2 then trails. This raises lot 2's
floor once the trade has proved itself. It is the one structural change tested. A small grid sets its levels.

## The rule (2 lots bought in one order at the 09:20 fill, R207's engine with Amendment C on)
Pricing rules:
- targets fill only when traded through by a tick, less exit slippage;
- 2-lot entry slippage is read for the full order;
- dated charges, 2x primary.

Until lot 1's target fills, both lots share:
- the initial stop S0;
- the time stop M.

Lot 1 is sold at target T (net per lot).

From the minute after lot 1 fills, lot 2:
- has its stop raised to the lock L (a premium whose sale nets L rupees per lot after charges);
- then trails with trail X;
- keeps the time stop M.

If lot 1's target never fills, both lots exit together by S0 or M (or the square-off).

## The grid (fixed): 2 x 3 x 2 x 3 x 3 x 2 = 216 variants
- **Strike:** ATM, 1-ITM.
- **T** (lot 1 target, net per lot): Rs 1,000, Rs 1,500, Rs 2,000.
- **S0** (initial stop): none, -30%.
- **L** (lot 2's lock after lot 1 fills): breakeven (net 0), +Rs 250, +Rs 500 per lot.
- **X** (lot 2's trail after lot 1 fills):
  - 10% under the best price;
  - 20% under the best price;
  - a step lock rising Rs 500 for each Rs 500 of further gain.
- **M** (time stop): 60, 90 minutes.

## Data, blocks and the goal (R207 Amendment B / C)
- The period is 20 Nov 2024 - 13 Nov 2026. The blocks are T1 Apr - Dec 2025, T2 Jan - Jun 2026, and T3 Jul - 13 Nov 2026.
- **The goal:** in every block, **each lot** wins >= 65% and the 2-lot trade's net is > 0, at 2x.
- **Ranking:** by net per lot. q comes from the paired day-level test against R52 today at 2 lots, with BH counted over
  these 216 rows **plus R207's 2,273** (all tried on this window).
- **A finalist needs:**
  - the goal;
  - q <= 0.10;
  - drawdown no worse than R52 today at 2 lots;
  - all grid neighbours meeting the goal.

  At most 3.

## Honesty
- There is no locked data left. The window has been searched by R206 and R207. These are in-sample results guarded only by
  BH and the neighbour rule.
- The only real test is a logged-only shadow switch on new days, off by default, if Boss chooses one.
- The result is reported as it comes, including "no finalist".

## The eight tests, recorded in the entry
- **costs:** 1x and 2x.
- **walk_forward:** the blocks, which is the in-sample caveat.
- **monte_carlo:** a losing year and the floor.
- **permutation:** sign-flip against the baseline, and 200 random-entry twins with the finalist's shape.
- **overfitting:** BH across 2,489 rows, and neighbours.
- **lookahead:** lot 2's lock acts only from the minute after lot 1's fill, with a scramble test.
- **survivorship:** n/a.
- **paper_forward:** shadow only.

## Amendment A (1 Dec 2026, written before any R208 number was computed)

What the plan above leaves open, fixed now. Nothing here changes after a result. Before this amendment nothing of R208
was priced or seen (no outcome, net or win rate of any R208 row, and no R208 twin pool).

### Rows, engine and costs
- Rows: r207data.load() (R206's R52 rows of 20 Nov 2024 - 13 Nov 2026, not on the index's own expiry day), its ATM paths
  (R207's) and 1-ITM paths (R206's). A row whose contract has no minute rows, or does not fill in 09:20 - 09:22, is not
  traded under that strike (counted). The goal, the tests and the ranking read the blocks T1 - T3 only; the rows of
  20 Nov 2024 - 31 Mar 2025 are priced and shown in the visual, never scored.
- Engine: r208sim, built on r207sim.simulate's order and fills with Amendment C on: R29's fills, the 2-lot buy's entry
  slippage read on 2 x qty, dated charges, the dated lot. 2x (half-spread ticks doubled) is primary; 1x is reported.
- Each minute, as the app's exitOnBars: (1) the resting stop / lock on the low (a gap below sells at the open; stop sale x
  0.999 less 2 x tk ticks); (2) lot 1's target on the high (traded through by a tick; sold at the target x 0.9995 less tk
  ticks); (3) the best high and the locks it earns, acting from the next minute; (4) the time stop at the close of the M-th
  minute (the fill minute counted); then the square-off at the open of row 355 (15:10). A missing low at the time-stop
  minute ends the trade at the last close (R207's "missing" rule). Every sale is one lot; its slippage reads one lot.
- Lot 1's target T: the premium whose sale nets +T on one lot after that lot's round trip (r206sim.target_prices), as
  R207's A4.
- Before lot 1's target fills, both lots have the same level (S0) and the same time stop; when it is hit both are sold in
  that minute at the same price (two one-lot sales). The stop is checked before the target in the same minute.

### The link
- L's premium: L = 0 is r206sim.breakeven (the fill plus one lot's round-trip charges per unit); L = +250 / +500 is
  r206sim.target_prices with T = L. It is a resting stop level: its sale (x 0.999 less 2 x tk ticks, or a gap's open) nets
  a little under L. It is not padded.
- From the minute after lot 1's fill, lot 2's level = the highest of S0, L's premium and the trail X's lock. It never moves
  down. In lot 1's fill minute lot 2 keeps S0 (the lock is not known to have rested before that minute's low).
- The best high = the highest minute high since the entry fill, the fill minute of lot 1 included.
- X = 10% / 20%: the lock is the best high x 0.90 / x 0.80, on from lot 1's fill (no further arm).
- X = step500: "further gain" is counted from lot 1's target: the lock = L's premium + k x 500 / qty with
  k = floor((best high - T's premium) x qty / 500), k >= 0. So +Rs 500 of best above T raises the lock Rs 500 a lot. (The
  literal "L + 500 for each 500 of gain above L" would put the lock at the best itself the moment lot 1 sells, which is
  lot 2 sold at lot 1's target; it is not used.)
- Lot 2 keeps the time stop M (counted from the entry fill) and the square-off.
- Link off (for the parity test only): lot 2 runs R207's A4 trail (arm, gap) from the entry, independent of lot 1. Then the
  simulator equals r207sim.price for A4 exactly (test).

### Wins, nets and the goal
- Each lot's own net: r207sim.lot_nets (the 2-lot buy's charges shared equally, each sale's on its own lot). Win = the lot's
  own net at 2x > 0. The goal, per block T1 / T2 / T3 at 2x: the LOWER of the two lots' win rates >= 65% and the 2-lot net
  > 0 (r207search.summarize). The whole position's win rate is reported beside it.
- Ranking: pooled net per lot over T1 - T3 (2-lot net / 2), ties by the smaller drawdown.

### q, drawdown, neighbours, finalists
- p: r207search.summarize's paired one-sided day test of (the row - R52 today at 2 lots) over the blocks' days. R52 today at
  2 lots = R207's baseline (the app's exit, 1-ITM) at the same prices, charges on 2q (r207search.baseline_nets[2]).
- BH over 2,489 p-values: these 216 and the `p` column of R207's registry.csv (2,273 rows, Amendment C: that column is the
  same paired one-sided day test against R52 today at the row's own lots). The q of an R208 row is its BH value in the joint
  set.
- Drawdown: the pooled blocks' max drawdown of day P&L <= R52 today's at 2 lots.
- Neighbours: one grid per strike (as R207). Axes, in order: T (1,000 / 1,500 / 2,000), S0 (none / -30%), L (0 / 250 /
  500), X (10% / 20% / step500, ordered as R207 ordered its A4 trails), M (60 / 90). A cell passes when it and every cell
  one step away on each axis meet the goal (robust.neighbours_ok).
- Finalists: the goal, q <= 0.10, the drawdown rule and the neighbours; at most 3 by net per lot.

### Robustness (the finalists; with none, the row with the highest lower-lot win rate in its weakest block among rows with
net > 0 in every block, ties by net per lot, labelled "for information"; R52 today at 2 lots alongside)
- Monte Carlo: robust.mc_days on the blocks' day P&L at 2x (Rs 2 lakh start, Rs 1.6 lakh floor); the chance of a losing
  year as R207 (10,000 draws of one year's worth of days: the days traded x 252 / the trading days the blocks span).
- Sign-flip: robust.sign_flip_p on the day series of (the row - R52 today at 2 lots), the PREREG's "against the baseline";
  the row's own day P&L is reported beside it.
- Twins: 200 random-entry twins with the same shape (R207's method): each trade replaced by a random index x side at 09:20
  on the same day (a table that day, not its own expiry day) at the shape's strike, priced by r208sim at 2x; robust.twin_p on
  the pooled net and on the lower-lot win rate. R207's twin pool file is not in the cache, so the pool is rebuilt by
  R207's own rule (r207data.cmd_build's pool part, ATM and 1-ITM) into ~/.cache/iraalgo/r208 (outside git).

### The visual
- Three versions over the whole window (as R207's page): R52 today at 2 lots (both lots on the app's exit), R207's
  A4_ATM_T1500_TR10_10_Snone_M60, and the best R208 row (the first finalist; with none, the robustness row above). Daily
  totals only in the page; trade lists in ~/.cache/iraalgo/r208.
