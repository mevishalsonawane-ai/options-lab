# R213 Amendment E (1 Dec 2026, family E: exits on the app's own Liquidity 15+5 trades; written before any variant's number)

What PREREG.md leaves open for family E, fixed now. Nothing here changes after a result. Mirrors R211's Amendment E
(research/hunt/r211_r72_enhance/PREREG_E.md) and R209's, adapted to Liquidity 15+5.

Signal source: the index (Liquidity 15+5's sweep / reclaim of a liquidity pool on the index's 15- / 30- and 5-minute bars,
research/hunt/r51/fam_liq.py). Only the option is bought; every exit below is set on the option premium, except the app's
own index exits (index stop through the broken level, next-level target, failed break), which are an axis of the grid.

## Before this amendment
- Seen: R211 E's and R209 E's summaries and registries (other arms: R72, R51). For Liquidity: R212's parity file (1,296
  trades in R202's "LIQ"; its 2x total at SLIP2 with the levels at SLIP2, Rs 1,43,311; R198's levels-at-1x figure Rs 1,83,484),
  the first two R202 LIQ trade dicts (fields), the trade count per index (BANKNIFTY 489, MIDCPNIFTY 434, FINNIFTY 373), and
  the app's Liquidity exit (fam_liq.EX: -15% premium stop, 20-minute time stop unless +5%, 15:10 square-off, the index exits
  as one forced exit row; plus V4 / V5: breakeven at +10% and LBE, breakeven once +Rs 1,000 a lot net). No block figure, win
  rate or variant number was computed or printed. Nothing else.

## Rows, paths and the baseline
- Rows: R202's 1,296 Liquidity trades (`~/.cache/iraalgo/r202/trades.json` "LIQ"), rebuilt by `E/r213edata.py build`
  re-running R202's / R212's Liquidity walk (R186's engine, `S6.units("LIQ")`, `R7.apply_rule`, the app's walk, one
  position per book, lock "LBE", 1-ITM, 1 lot; the R186ext_nov lake and stores) and checked trade by trade (und, day, side,
  strike, fill row, 1x net within Rs 1). Every column is stored per row in R202's order (tested), including the book, the
  signal row and the forced index-exit row `fx`.
- Baseline 1x = R202's nets. **Primary 2x = R186's engine with `E.SLIP = SLIP2` (1.001 / 0.999 / 0.998, two half-spread
  ticks; the +10% breakeven and LBE levels built at that SLIP)**, priced on the same candidates (not re-walked), at 1 and 2
  whole lots (k-lot quantity, charges on it, brokerage once per order, the k-lot slippage bucket). It must equal R212's
  `LIQ_net_s2_1` / `LIQ_net_s2_2` (asserted; Rs 1,43,311 at 1 lot). Secondary 2x = ticks doubled only (SLIP1 multipliers,
  two ticks; `*_tk` columns). The goal, paired test and BH use the primary.
- Paths: each trade's day store, contracts at ATM / 1-ITM (the trade's own strike) / 2-ITM (strike steps BANKNIFTY 100,
  FINNIFTY 50, MIDCPNIFTY 25). A contract missing, or with no traded open in fill row .. +2, is a `nofill` (0 in the day
  test, not a trade in the win rate).
- Variant engine `E/r213esim.py`: R207's `simulate` line for line (Amendment C on: a target fills only when a minute's high
  is at least the target plus a tick, at the target x FS less a market sale's half-spread ticks; the rupee step lock and the
  breakeven move gross over the raw / real fill as R207) with three additions, all off unless set: (1) the fill
  multipliers FB / FS / FST are arguments (one process prices every cost; parity with R207's module constants tested);
  (2) `fx` = the app's forced index-exit row: with the index exits kept the trade is sold at the open of min(fx, square-off)
  exactly as the square-off sale (R186's reason 6); (3) `need`: the time stop acts only if the minute's close is under the
  fill x (1 + need) (the app's 20-minute stop unless +5%). Entry row = the trade's own fill row; square-off = its own row
  (15:10; expiry days are not traded by Liquidity). At k lots: qty x k and every rupee level x k (R211 W's `scale_shape`).
- Parity row APPX (not a candidate): stop 15%, BE at +10% (ladder step), breakeven move once +Rs 1,000 gross, 20 minutes
  unless +5%, index exits kept, 1-ITM; reported against the baseline (mean abs gap, total gap, share within Rs 50).

## Grid (one registry row each, failures included; strike and the index-exit switch are separate grids for neighbours)
Stops S = {10, 15, 20, 25, 30, 40, 50 %, none}; times T = {15, 30, 45, 60, 90, 120 min}; strikes {ATM, 1-ITM, 2-ITM};
index exits IX = {kept (`ix`), dropped (`noix`)}. Each family below is crossed with strike x IX.
- E1R stop x rupee target {Rs 500, 1000, 1500, 2000, 3000 net a lot, none} x time: 8 x 6 x 6 = 288 a cell.
- E1P stop x % target {20, 30, 50, 75, 100 %} x time: 8 x 5 x 6 = 240.
- E2 % trail: arm {10, 20, 30, 50 %} x gap {10, 20, 30 %} x stop {15, 30 %, none} x time {30, 60, 90, 120} x target
  {none, Rs 2,000}: 4 x 3 x 3 x 4 x 2 = 288.
- E3 rupee step lock (R207's, per lot gross): (arm, step) in {500, 750} x {250, 500} and {1000, 1500, 2000} x {250, 500,
  1000} (13 pairs; axis = pair index ordered by arm then step) x target {none, Rs 3,000} x stop {15, 20, 30, 40 %, none}
  x time T: 13 x 2 x 5 x 6 = 780.
- E4 breakeven move: kind {+10 % (ladder step, the app's V4), +Rs 250, 500, 1000 gross (Rs 1,000 = the app's V5)} x target
  {Rs 1000, 1500, 2000, 3000, none} (rupee kind < target only) x stop {15, 30 %, none} x time {30, 60, 90, 120}: 228.
- E5 the app's shape varied: APPX's exit (BE10 + BE at +Rs 1,000, time stop unless +5%) with stop S x time {15, 20, 30, 45,
  60, 90, 120}: 56 (APPX is one).
- Per (strike, IX) cell 1,880 rows; total 1,880 x 6 = **11,280 rows**, plus E-WF and E-WF-W.
- Named rows (cells inside E3, labelled, not counted twice), each with the index exits dropped (as in their own arms) and kept
  (`+ix`): **R209-V3 (R51 V3)** = lock 1000 / 500, no target, -30 %, 45 min, 1-ITM; **R52** = lock 1000 / 500, no target,
  -30 %, 90 min, 1-ITM; **R72-combo** = lock 1500 / 1000, no target, no stop, 90 min, 1-ITM.
- **E-WF**: per block, the row with the highest training net at the primary 2x among those whose training win >=
  max(baseline's there, 50 %) and training net > baseline's (none qualifying: the highest training net); the block is scored
  with it. **E-WF-W** (the win-rate study's own pick): per block, the row with the highest training win among those with
  training net > baseline's (none: highest training net). Training span = rows from 20 Nov 2024 dated before the 5th-last
  trading day before the block (R207 / R209 / R211 folds). Each block is scored only by that pick.

## Scoring
- Blocks T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026; pre-T1 priced, training only.
- Win = 2x net > 0 (1 lot = per lot). Goal: every block at the primary 2x, 1 lot, win >= max(baseline's there, 50 %) and
  net > baseline's; `goal_tk` the same at ticks-only; `goal_k2` the same at 2 whole lots against the baseline at 2 lots.
- Pooled T1 - T3 at the primary: trades, net (= net per lot), per trade, win, PF, max DD of day P&L, payoff, breakeven
  win = 1 / (1 + payoff); 1x net; 2-lot net; nofill; overlaps.
- Overlaps: entries made while the variant still holds the previous trade of the same book (the app holds one per book;
  `overlaps_book`) and of the same index (either book; `overlaps_index`); the baseline's own shown beside. Entries are not
  re-walked.
- Paired test: day P&L (variant - baseline) at the primary 2x, 1 lot, over every T1 - T3 day with a baseline trade (nofill 0),
  sign flip (10,000 flips, seed 2, one-sided, = `robust.sign_flip_p`); Student t p beside (`p_t`); the same at 2 lots
  (`p_k2`). BH within E for information; the PREREG's BH across families is done at the end.
- neighbours_ok per (family, strike, IX) grid, value = goal met. dd_ok = max DD <= baseline's.
- Reported: the frontier (highest pooled net with every block's win >= 50 / 55 / 60 / 65 %, no net condition); **the
  highest-win-rate rows that still beat the baseline's net in every block** (sorted by the lowest block win, then pooled
  net); rows that raise the lowest block win by >= 10 points while keeping pooled net >= the baseline's; the named rows.
- Diagnostic fixed now (R211 needed it after its run): every goal row and the top win rows again with every entry dropped
  that the variant would still be holding in the same book (per book and day, in entry order, an entry kept only if it fills
  at or after the last kept trade's exit row; not a re-walk, a lower bound), scored with the same goal and test.
- Look-ahead: pytest scramble tests (an exit is unchanged when every minute after its exit row is noise; no exit before the
  fill; the index-exit row is the signal's, fixed before the fill) and a fold-leak test (E-WF's and E-WF-W's picks are
  unchanged when every test-block net is replaced).

## Addendum 1 (1 Dec 2026, after the data build and the APPX parity row only; before any variant's number)
- Seen: the build reproduced R202's 1,296 trades and R212's 2x nets exactly (Rs 1,43,311 at 1 lot, Rs 3,34,096 at 2 lots;
  ticks-only Rs 2,19,852; 1x Rs 2,28,558); 1,226 rows have an index-exit row. The parity row APPX with R207's unpadded
  breakeven (the fill plus charges) was Rs 1,72,196 at the primary 2x against the baseline's Rs 1,43,311 (86% of trades
  within Rs 50): R186 and the app put the breakeven at the premium whose STOP SALE nets Rs 0 (padded for the stop sale's
  slippage at that cost), R207 does not, so at 2x the variant's breakeven sat lower than the app's.
- Fixed now, for every row, before any variant is priced: the breakeven premium (the +10 % step and the rupee breakeven
  move) is the padded one (r106engine.stop_price at Rs 0 with the cost's stop multiplier and two x tk half-spread ticks at
  the fill), as R186 / the app (CLAUDE.md, Boss's exit rule: "padded for the stop sale's slippage"). With it APPX is
  Rs 1,32,571 at 2x (98% within Rs 50, total gap -Rs 10,740: the app's V5 trigger is +Rs 1,000 net, R207's gross), Rs 2,24,885
  at 1x (98%). The rupee step lock stays R207's gross lock (not a breakeven). Nothing else changes.

## Addendum 2 (1 Dec 2026, Boss's Goal 65, PREREG.md Amendment B; written before reading any variant's number)
- Seen before this addendum: the data build and the APPX parity row (Addendum 1); the grid of 11,280 rows was priced and a
  first scoring run wrote `E/registry.csv` and then failed on a bug in the parity summary (no results.json); a second run was
  stopped when this request came. Only progress lines (row counts, seconds) were printed; no registry row, block figure, win
  rate or variant net was opened or printed. The baseline's own totals were seen (Addendum 1), not its block win rates.
- Goal 65 (beside the original goal, which stays and is reported): win >= 65 % (per lot, primary 2x, 1 lot) in EVERY block
  T1 / T2 / T3 and net > 0 in every block; ranked by pooled net per lot. If none: the rows with the highest lowest-block win
  that keep net > 0 in every block. Each with payoff, breakeven win, max DD, paired sign-flip p against the baseline and
  neighbours (`g65_neighbours_ok`: the cell and its one-step neighbours meet Goal 65, per (family, strike, IX) grid). Also at
  2 lots (`k2_g65`) and ticks-only (`tk_g65`). BH within E over every row as before (the cross-family BH at the end).
- Grid extension **E6** (for a high win rate; every row counted, in the same registry and BH): target {Rs 150, 250, 350, 500,
  750 net a lot; 5, 10, 15 % of the raw fill} (filled only when traded through) x quick protection {none; breakeven (padded)
  once +Rs 150 gross; breakeven once +Rs 300 gross; rupee step lock arm Rs 300 / step Rs 150 (keeps +Rs 150 gross)} x stop
  {30, 50 %, none} x time {5, 10, 15, 30, 60 min} x strike x IX: 8 x 4 x 3 x 5 x 3 x 2 = **2,880 rows**. Total 14,160 rows.
- Walk-forward for Goal 65 (**E-WF-65**): per block, among rows whose training win >= 65 % and training net > 0, the highest
  training net (none: the highest training win with training net > 0); the block is scored with it only.
