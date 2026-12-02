# R215: the Bollinger squeeze filter on Boss's three strategies (pre-registration)

Written 2 Dec 2026, before any R215 number was computed. Research only: nothing in the app changes.

Boss, 2 Dec 2026: "Test the squeeze filter on all 3 strategies".

## Signal source

The index. Every entry stays each arm's own signal on the index (R51's 5-minute Donchian-20 break, R72's breadth Donchian
break, Liquidity 15+5's sweep / reclaim on its book's bars). The filter reads only the index's own bars and acts on entries
only, as one more gate on top of each strategy's existing gates. The option bought, its price and its exit are unchanged.

Earlier Bollinger work on this data (all rejected, none a squeeze gate on these arms): book-fmchan-01 (Chan's 5-minute
Bollinger fade, R104: 6,113 design trades, -Rs 26.5 lakh), book-heitkoetter-08 (Bollinger 21 / 2 fade, covered by
OBUY_GB MR-02, -Rs 90,790 walk-forward), r52-h43-2 (Bollinger(20, 2) state entries, 640 trades, net -Rs 698).

## The three strategies (Boss's final versions, priced exactly as R214's S0, 1-ITM)

| Arm | Rows | Kept fixed | Exit (E's engine) | Lots |
|---|---|---|---|---|
| R51 V3 | R202's R51 trades (3,014), breadth15 >= 4 (missing taken) | not re-walked | step lock 1000/500, -30%, 45 min | 1 |
| R72 combo | R202's R72 trades (2,315), R211 W's per-block f_ret5 gate and r15 sizing (T1 - T3) | not re-walked | lock 1500/1000, 90 min | 2 / 1 |
| Liquidity K75 | R213 C's 1,303 candidates, per-block fk_semi30 gate and LR r15 skip | RE-WALKED (one position a book) | lock 750/250, 30 min | 1 |

Prices are R214's own S0 arrays (~/.cache/iraalgo/r214, E's engines at 2x = R186 SLIP2 and 1x = SLIP1, dated charges,
whole lots, brokerage per order). Parity, asserted before any comparison: the unfiltered run equals R214's S0 per block
(trades and net to the rupee): R51 V3 T1 - T3 1,349 trades Rs 2,97,102; R72 combo 1,298 Rs 13,58,343; Liquidity K75 591
Rs 1,96,136; and R214's S0 phones A Rs 18,61,368 / B Rs 17,02,266.

## The filter

- Bars: the index's own minutes (the same day stores the strategies were priced on), folded into bars of the strategy's
  signal timeframe from 09:15 (h4 comps.fold: a bar is the minutes in [09:15 + k x tf, 09:15 + (k+1) x tf); a bar with
  no minute is not formed; close = its last minute's close). 5-minute for R51 and R72; each Liquidity book's own
  timeframe (5 / 15 / 30, R213 C's book_unit) for Liquidity. The bars run on across days (earlier sessions first, as R51's
  own channel does); no reset at the open.
- Bollinger(L, m) on closes: middle = the mean of the last L closes, sd = their population sd (ddof 0), upper / lower =
  middle +/- m x sd. Bandwidth = (upper - lower) / middle.
- The signal bar: the bar that ends at the signal minute er_sig (it holds minutes er_sig - tf .. er_sig - 1; it closed
  before the fill at er >= er_sig). Its index within the day is er_sig // tf - 1.
- Squeeze at bar j: bandwidth_j is in the lowest X% of its own trailing 120 bandwidths (bars j-119 .. j, itself included):
  the share of those 120 values strictly below bandwidth_j is under X / 100. It needs all 120 bandwidths (so L + 119 bars).
- "A squeeze within K": a squeeze at any of the K bars s-K .. s-1 before the signal bar s (closed bars only).
- Missing history (the bars needed are not there, the signal bar is not formed): the signal is TAKEN, as before (counted).

Note fixed in advance: bandwidth = 2 m sd / middle, so its rank among its own 120 values does not depend on m. The
multiplier neighbours of F1 and F2 are therefore identical to F1 / F2 by construction; they are still counted in BH.

## Variants (thresholds fixed, nothing fitted)

- F1 (THE PRE-REGISTERED PRIMARY): take a signal only if a squeeze occurred within the last K = 6 bars. L 20, m 2, X 20.
- F2 (direction check): skip a signal if a squeeze occurred within the last K = 6 bars (the inverse of F1).
- F3 (band breakout): F1, and the signal bar's close beyond the band in the trade's direction (close > upper for a call /
  long, close < lower for a put / short), the band of bars s-L+1 .. s.
- Neighbours, one at a time around each of F1 / F2 / F3: X in {10, 30}, K in {3, 12}, L in {15, 30}, m in {1.5, 2.5}
  (8 each). Per strategy 3 x (1 + 8) = 27 variants; 81 over the three strategies.

## Skip semantics

- R51 V3 and R72 combo: a skipped signal holds its side and counts in the day's caps, as each strategy's own skips do
  (R51's breadth keep, R72's gate): the trade list is not re-walked; a skipped row simply takes 0 lots, nothing new is added.
- Liquidity K75: a skipped candidate leaves the eligible set and the book is RE-WALKED (one position a book), exactly as K75's
  own gate / skip refusals are, so a later candidate in the same book may now be taken.

## Spans

pre-T1 20 Nov 2024 - 31 Mar 2025 (R51 V3 only: R72's and Liquidity's gates have no out-of-fold model there); T1 1 Apr - 31
Dec 2025; T2 1 Jan - 30 Jun 2026; T3 1 Jul - 13 Nov 2026.

## Goal (pre-registered)

Only the three primaries F1, F2, F3 can count (the neighbour cells are their checks; they are in BH and reported). A variant
COUNTS for a strategy only if ALL of:
1. in every block T1, T2, T3 at 2x its net beats the unfiltered strategy's net; and
2. its win rate is not lower than the unfiltered win rate in each of those blocks; and
3. its BH q <= 0.10, BH across all 81 variants (27 x 3 strategies) in one pass, on the paired one-sided day sign-flip p
   against the unfiltered strategy (T1 - T3 days with any trade of either; a day without a trade counts 0; 10,000 flips);
4. its neighbours agree: every one of its 8 neighbours beats the unfiltered T1 - T3 net at 2x;
5. its walk-forward holds: the filter has no fitted parameter, so each block is out-of-sample for it; "holds" = it also
   beats the unfiltered net at 1x in every block T1, T2, T3, AND on the unseen years 2021 - 24 (read once, below) its pooled
   net at 2x beats the unfiltered pooled net.
Pre-T1 is reported for R51 V3 but is not part of the goal.

Per strategy and variant, per block and T1 - T3: trades, share of the unfiltered trades kept, win %, net at 2x and 1x,
max drawdown, worst month, p and q; per strategy the count of signals taken for missing history.

## The eight tests (research/validation/robust.py)

1. costs: 1x and 2x for every row.
2. walk_forward: per block T1 / T2 / T3 (no fitted parameter), plus the unseen years 2021 - 24.
3. monte_carlo: robust.mc_days on the T1 - T3 day P&L at Rs 50,000 and Rs 1,00,000 starts (chance of touching half).
4. permutation: the paired sign flip against the unfiltered strategy, plus 200 random-skip twins per primary and strategy,
   skipping the same count per block (R51 / R72: the same number of the unfiltered trades in each block, at random;
   Liquidity: the same number of eligible candidates in each block, at random, then re-walked); twin p = robust.twin_p on
   the T1 - T3 net (and on the win rate).
5. overfitting: BH over the 81 variants; the neighbour grid (condition 4).
6. lookahead: robust.scramble_guard on the filter decision: every index minute from the signal minute er_sig on (the fill
   minute included) replaced by noise must not change the decision (200 rows per strategy and per primary), plus pytest.
7. survivorship: n/a (indices).
8. paper_forward: n/a unless a variant passes; then only as a shadow switch (logged only), never straight to live.

## Two phones

R212 final's account (r212account.simulate) as R214 ran it: phone A Rs 1,00,000, B Rs 50,000, lots setting 2, the cash
rule, compounding, whole lots, 1 Apr 2025 - 13 Nov 2026, the three arms from one cash pool. Unfiltered must equal R214's
S0 phones. Then each strategy's BEST primary (the primary meeting the goal with the highest T1 - T3 net; if none meets it,
the primary with the highest T1 - T3 net at 2x, labelled "did not meet the goal") replaces the unfiltered arm, one arm at
a time and all three together.

## Unseen years (read once)

After the main results are written, results/UNSEEN_READ is created; only then are R211 U's index day stores (2 Aug 2021 -
19 Nov 2024) folded into bars and every variant applied once to R214's unseen rows (R210's breadth-kept R51 with V3's exit;
R211 U's R72 trades with the combo's exit at 1 lot, no gate or sizing; R213 U's Liquidity trades with K75's exit at 1 lot,
NOT re-walked: only the app's trades exist there, not the candidates, so a skip there just drops the trade). The gates that
cannot be priced there are the same as in R214. The frozen best primary per strategy is named before the read.

## Visual

research/hunt/r215_bb_squeeze/visual/r215.html, white background, as R214's: switchable calendars per strategy x variant
with each day's P&L inside its box, per-block tables, the share of signals kept, unseen-year bars, the two-phone balances
and an honest verdict. Every total in the page is checked against results.json within Rs 1.
