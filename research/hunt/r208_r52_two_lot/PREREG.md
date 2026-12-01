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
