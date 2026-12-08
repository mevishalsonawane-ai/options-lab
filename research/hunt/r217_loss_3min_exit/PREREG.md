# R217: "sell the trade if it is in loss for more than 3 minutes" on Boss's four strategies (pre-registration)

Written 4 Dec 2026, before any R217 number was computed. Research only: nothing in the app changes.

Boss, 4 Dec 2026, after live R72 trades sat at -39% and a big part of a small account was lost: "sell the trade if it is
in loss for more than 3 minutes".

## Signal source

The index. Every entry stays each strategy's own signal on the index (R51's 5-minute Donchian-20 break, R72's breadth
Donchian break, Liquidity 15+5's sweep / reclaim, R52's value area and 09:20 open). The new exit reads only the bought
option's own minute closes against its own fill (an exit on the option premium, which CLAUDE.md allows: stops, targets,
trails and locks may be set on the premium). Entries are unchanged.

## The four strategies (final rules as built, 1-ITM, the rows and prices of the existing studies)

| Arm | Rows | Exit (engine) | Lots | Prices |
|---|---|---|---|---|
| R51 V3 | R214's R51 rows (R202's 3,014 R51 trades), breadth15 >= 4 (missing taken), not re-walked | lock 1000/500, -30% stop, 45 min (R209 E) | 1 | R214 S0 arrays |
| R72 combo (R211 C/W "C-L1590-R33-SLR-nr") | R214's R72 rows (2,315), R211 W's per-block f_ret5 5-minute move gate and r15 sizing | lock 1500/1000 a lot, 90 min (R211 E) | 2 / 1 | R214 S0 arrays at 1 and 2 lots |
| Liquidity K75 (R213 C / Y) | R213 C's 1,303 candidates, per-block fk_semi30 gate and LR r15 skip, RE-WALKED (one position a book) | lock 750/250, 30 min, no index exits (R213 E) | 1 | R214 S0 arrays |
| R52 step lock (R207 "Step lock Tnone M90", R212 final4) | R207's 1,036 rows (20 Nov 2024 - 13 Nov 2026, index expiry days excluded) | -30% stop, lock 1000/500, 90 min, entry 09:20 - 09:22 (R207 engine, Amendment C) | 1 | priced here by R207's engine |

The disaster stops (-80% on R72 and Liquidity) are not in the research prices: R211 X and R213 Y found they change 0
trades. R217 re-checks it on its own rows (any baseline trade whose option low between the fill and the exit reaches 20%
of the raw fill is counted and reported; if any exists, it is reported as a deviation). Liquidity's "expiry days
refused": the main window has 0 Liquidity candidates on an expiry day (checked: chain dn == exp_dn on 0 of 1,303); on the
unseen years the 3 expiry-day trades are dropped (parity with R214 unseen is asserted before the drop).

Costs: the primary 2x = R186 SLIP2 (buy x 1.001, market sale x 0.999, stop sale x 0.998, 2 x the half-spread ticks), lock
levels at SLIP2; 1x = SLIP1 (1.0005 / 0.9995 / 0.999, 1 x ticks). Dated Zerodha charges on the k-lot quantity, brokerage
once per order, whole lots. For R52, R207's own "2x" (2 x ticks at SLIP1 multipliers) is also priced, only to check parity
with R207 / R212 final4 (859 T1-T3 trades, +Rs 2,36,984); R52's 2x in R217 is SLIP2 like the others (R52 at SLIP2 is
priced here for the first time in its own process and numba cache, the R214 method).

Parity asserted before any comparison: R51 V3 / R72 combo / Liquidity K75 baselines equal R215's "none" (= R214 S0) in
every span to the rupee (T1 - T3: 1,349 trades Rs 2,97,102; 1,298 Rs 13,58,343; 591 Rs 1,96,136); R52 at R207's 2x
equals 859 trades +Rs 2,36,984.

## The new exit (added on top; everything else unchanged; first exit wins)

- "In loss" at a minute: the minute's close is below the trade's real entry fill (the fill the app records, slippage
  included: R29's fill = the open x FB + tk x the half-spread ticks).
- Minute closes are read from the fill minute on (the fill minute's own close is the first). A minute in which the option
  did not trade has no close: the app's last traded price is unchanged, so the last close (or, before any close, the raw
  fill price) is carried and the minute counts with that value (it continues a run of loss minutes or of non-loss minutes).
- Trigger: N consecutive minutes in loss; at the close of the N-th the trade is sold at the NEXT minute's open (a market
  sale: open x FS less tk x the half-spread ticks read from the volume up to the minute before, as the engines' square-off
  sale; a missing open: the last close before it, r206sim.hold_exit's rule).
- First exit wins: the trigger acts only while the trade is still open at the close of the N-th minute t, i.e. t < the
  baseline exit row (a stop / lock / target filled inside minute t, or a time stop at its close, comes first); a sale at
  the open of t + 1 comes before anything inside minute t + 1. Because the new exit only ever ends a trade earlier, the
  combined trade equals the baseline trade truncated at t + 1.
- Liquidity K75: the earlier exit frees the book earlier, so the books are RE-WALKED with the new exit rows (one position
  a book; the walk reads the 1x exit row, as R214 / R215 did) and a later candidate may now be taken.
- R51 / R72 / R52: the trade lists are not re-walked (as the strategies' own lists are fixed); a trade ends earlier.

Variants (all counted, nothing fitted):
- L3 (THE PRE-REGISTERED PRIMARY): N = 3, "in loss" = close < the real fill.
- Neighbours: L2, L5, L10 (N = 2 / 5 / 10, the same "in loss").
- N3 (net): N = 3, "in loss" = the net P&L if sold at that close, after the round trip's charges on the trade's quantity,
  is below 0 (close < the premium X with (X - fill) x qty = charges(fill, X, qty); no sale slippage in the test).
5 variants x 4 strategies = 20 in BH.

## Spans

pre-T1 20 Nov 2024 - 31 Mar 2025 (R51 V3 and R52 only; reported, not in the goal); T1 1 Apr - 31 Dec 2025; T2 1 Jan - 30
Jun 2026; T3 1 Jul - 13 Nov 2026. Unseen 2 Aug 2021 - 19 Nov 2024 for R51 / R72 / Liquidity (exit-only versions, as
R214 / R215: R210's breadth-kept R51 with V3's exit; R211 U's R72 trades with the combo's exit at 1 lot, no gate or
sizing; R213 U's Liquidity trades with K75's exit at 1 lot, not re-walked). R52 has no unseen rows.

## Goal (pre-registered)

The 3-minute exit L3 COUNTS for a strategy only if ALL of:
1. in every block T1, T2, T3 at 2x its net is at least the baseline's net; and
2. its T1 - T3 max drawdown at 2x is not higher than the baseline's; and
3. its BH q <= 0.10 (BH over the 20 variants in one pass) on the paired one-sided day sign-flip p against the baseline
   (T1 - T3 days with a trade of either; 10,000 flips); and
4. its neighbours agree: L2 and L5 both beat the baseline's T1 - T3 net at 2x; and
5. walk-forward holds: no fitted parameter, so each block is out of sample for it; it also beats the baseline's net at 1x
   in every block, and on the unseen years (where the strategy has them, read once after the main results) its pooled
   net at 2x beats the baseline's.
The other four variants are reported with the same measures; N3 (net) is judged by the same five conditions (with its
neighbours being L2 and L5 too) and reported beside L3, never in place of it.

Reported per strategy and variant, per span and T1 - T3, at 2x and 1x: trades, win %, net, average a trade, worst trade,
worst month, max drawdown, trades the new exit cut (and how many of those had been winners at the baseline exit), p, q.

## The eight tests (research/validation/robust.py)

1. costs: 1x and 2x for every row.
2. walk_forward: per block T1 / T2 / T3 (no fitted parameter) plus the unseen years 2021 - 24 (read once).
3. monte_carlo: robust.mc_days on the T1 - T3 day P&L, chance of touching half of Rs 50,000 and Rs 1,00,000.
4. permutation: the paired sign flip against the baseline, plus 200 random-exit twins per variant and strategy: in each
   block the same number of trades is cut, each at the same holding minute as a real cut, but on a trade drawn at random
   from that block's trades still open at that minute (sold at the next minute's open, the same pricing); twin p =
   robust.twin_p on the T1 - T3 net at 2x. Liquidity twins act on the baseline walk (no re-walk).
5. overfitting: BH over the 20 variants; the neighbour check (condition 4).
6. lookahead: robust.scramble_guard on the trigger: every option minute after the trigger minute t replaced by noise must
   not change the trigger row (200 cut trades per strategy for L3); the sale is at t + 1's open, never at t's close;
   pytest checks the overlay against a minute-by-minute reference simulator.
7. survivorship: n/a (index options).
8. paper_forward: n/a unless L3 passes; then only as a shadow switch (logged only), never straight to live (CLAUDE.md:
   anything new that could change live trades starts in shadow).

A fail is reported as it is, never re-tuned into a pass.
