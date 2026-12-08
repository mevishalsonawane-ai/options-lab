# R211 Amendment E (1 Dec 2026, family E: exits on the app's own R72 trades; written before any variant's number)

What PREREG.md leaves open for family E, fixed now. Nothing here changes after a result. Mirrors R209's Amendment E
(research/hunt/r209_r51_enhance/PREREG.md) with R209 Amendment C's corrections (one primary 2x, one paired test, the
per-row index / side fix).

Signal source: the index (R72's breadth Donchian break on the index's 5-minute bars). Only the option is bought; every
exit below is set on the option premium.

## Before this amendment
- Seen: R209's R51 E / C registries and results (another arm). For R72: only that R186's `S6.exits("R72")` is the same
  exit as R51's (stop 15%, the L25 ladder, 30 minutes, square-off row 360). No R72 trade count, net, block figure or
  variant number was computed or printed. Nothing else.

## Rows, paths and the baseline
- Rows: R202's R72 trades (`~/.cache/iraalgo/r202/trades.json` "R72"), rebuilt by `E/r211edata.py build` re-running
  R202's R72 walk line for line (R186's engine, `R7.apply_rule`, the R151 R72 picker after the walk, the app's walk, 1-ITM,
  V4 / V5 L500 lock, 1 lot; the R186ext_nov lake and stores) and checked trade by trade (count, und, day, side, strike,
  fill row, net within Rs 1). Every column is stored per row in R202's order (R209 E's grouped und / side bug is not
  repeated; a test checks it). Entries are fixed: a longer hold is not re-walked; entries made while the variant still
  holds the previous same-index trade that day are counted in `overlaps` (the baseline's own overlaps shown beside).
- Baseline 1x = R202's nets. **Primary 2x = R186's engine with `E.SLIP = SLIP2` (1.001 / 0.999 / 0.998, two half-spread
  ticks; breakeven and L500 levels built at that SLIP)** on the same candidates (not re-walked), as R209 Amendment C /
  G's `net2`. Secondary 2x = ticks doubled only (`*_tk` columns). The goal, paired test and BH use the primary.
- Paths: each trade's day store (the stores the baseline was priced on), contracts at ATM / 1-ITM (the trade's own
  strike) / 2-ITM, as R209 E. A contract missing, or with no traded open in fill row .. +2, is a `nofill` (0 in the day
  test, not a trade in the win rate).
- Variant engine: R207's `simulate` (Amendment C on: a target fills only when traded through, less a market sale's
  slippage), per row with the trade's own fill row as entry row and its own square-off row (15:15 / 15:05 expiry), 1 lot,
  no no-progress exit. Variants at the primary 2x: r206sim's FB / FS / FST set to SLIP2's before anything compiles, in
  its own process and numba cache, tk = 2 (R209 C's method). Rupee lock and breakeven move: R207's (gross over the raw /
  real fill). Rupee target: R106's net-per-lot target premium; % target: on the raw fill.
- Parity row APPX (not a candidate): stop 15%, the L25 ladder + BE at +10%, rupee step lock 1000 / 500 gross, 30 min,
  1-ITM; reported against the baseline (mean abs gap, total gap, share within Rs 50).

## Grid (one registry row each, failures included; strike is a separate grid for neighbours)
Stops S = {10, 15, 20, 25, 30, 40 %, none}; times T = {15, 30, 45, 60, 90 min}; strikes {ATM, 1-ITM, 2-ITM}.
- E1R stop x rupee target {Rs 500, 1000, 1500, 2000, 3000 net a lot, none} x time: 7 x 6 x 5 x 3 = 630.
- E1P stop x % target {20, 30, 50, 75, 100 %} x time: 7 x 5 x 5 x 3 = 525.
- E2 % trail: arm {10, 20, 30, 50 %} x gap {10, 20, 30 %} x stop {15, 30 %, none} x time {30, 60, 90} x target {none,
  Rs 2000}: 4 x 3 x 3 x 3 x 2 x 3 = 648.
- E3 rupee step lock (R207's): (arm, step) in {500, 750} x {250, 500}, {1000, 1500, 2000} x {250, 500, 1000} (13 pairs;
  axis = the pair index ordered by arm then step) x target {none, Rs 3000} x stop {15, 20, 30, 40 %, none} x time T:
  13 x 2 x 5 x 5 x 3 = 1,950.
- E4 breakeven move: kind {+10 % (ladder step), +Rs 250, 500, 1000 gross} x target {Rs 1000, 1500, 2000, 3000, none}
  (rupee kind < target only) x stop {15, 30 %, none} x time {30, 60, 90} x strike: 513.
- E5 the app's shape varied: APPX's exit with stop S x time T x strike: 105 (APPX is one).
- Named rows (the same cells inside E3, labelled, not counted twice): **R209-V3** = lock 1000 / 500, no target, -30 %,
  45 min, 1-ITM; **R52** = lock 1000 / 500, no target, -30 %, 90 min, 1-ITM.
- Total 4,371 rows, plus **E-WF**: per block, the row with the highest training net at the primary 2x among those whose
  training win >= max(baseline's there, 60 %) and training net > baseline's (none qualifying: highest training net);
  the block is scored with it. Training span = rows from 20 Nov 2024 dated before the 5th-last trading day before the
  block (R207 / R209 folds). Each block is scored only by that pick.

## Scoring
- Blocks T1 = Apr - Dec 2025, T2 = Jan - Jun 2026, T3 = Jul - 13 Nov 2026; pre-T1 priced, training only.
- Win = 2x net > 0 (1 lot = per lot). Goal: every block at the primary 2x, win >= max(baseline's there, 60 %) and net >
  baseline's; `goal_tk` the same at ticks-only.
- Pooled T1 - T3 at the primary: trades, net (= net per lot), per trade, win, PF, max DD of day P&L, payoff, breakeven
  win = 1 / (1 + payoff); 1x net; nofill; overlaps.
- Paired test: day P&L (variant - baseline) at the primary 2x over every T1 - T3 day with a baseline trade (nofill 0),
  `robust.sign_flip_p` (10,000 flips, seed 2, one-sided); Student t p kept beside (`p_t`). BH within E for information;
  the PREREG's BH across families is done at the end.
- neighbours_ok per (family, strike) grid, value = goal met. dd_ok = max DD <= baseline's.
- Also reported (as asked): the frontier (highest pooled net with every block's win >= 60 / 65 / 70 / 75 %, no net
  condition) and **the highest-win-rate rows that still beat the baseline's net in every block** (sorted by the lowest
  block win, then pooled net), with the named rows.
- Look-ahead: pytest scramble tests (an exit is unchanged when every minute after its exit row is noise; no exit before
  the fill) and a fold-leak test (E-WF's pick is unchanged when every test-block net is replaced).

## Addendum (1 Dec 2026, written AFTER the first full run; changes no registry row, goal or test)
- Seen: the registry and results.json. 41 rows meet the goal, none with neighbours; every goal row is an E3 rupee lock
  (or E5 at 45 min), most at the 90-minute edge of the time axis, and they hold past the next same-index entry often
  (`overlaps` up to 329 of about 1,800 trades; the baseline 5).
- Diagnostic added because of that (`E/r211ediag.py`, reported beside the rows, never replacing them): the same rows with
  every entry dropped that the variant would still be holding (per index and day, in entry order, an entry is kept only
  if it fills at or after the last kept trade's exit row): the app holds one R72 trade per index at a time. It is not a
  re-walk (a dropped break's place is not given to a later candidate), so it is a lower bound on what a re-walk could
  take. Scored with the same goal, block nets and sign-flip test against the full baseline. Also listed for each goal row:
  which neighbour cells fail the goal and why.
