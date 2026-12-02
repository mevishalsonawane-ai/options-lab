# R216: the phone's lessons as rules on Boss's three strategies (pre-registration)

Written 2 Dec 2026, before any R216 number was computed. Research only: nothing in the app changes.

Boss, 2 Dec 2026: "create a new session and try to use this learning, and find if anything is useful". "This learning" is
the phone's nightly lessons bundle, imported without money as research/app_lessons/2026-11-05.json / .md (commit a36bfa1)
and research/experiments/entries/app-lab-*.yaml. It covers 13 Oct - 5 Nov 2026 only (the export was truncated): 285
lessons, 19 strong, 128 building, 138 weak.

## Signal source

The index. Every entry stays each arm's own signal on the index (R51's 5-minute Donchian-20 break, R72's breadth Donchian
break, Liquidity 15+5's sweep / reclaim on its book's bars). The gates below read the signal minute, the index's own closed
bars before the signal bar, or the option's last closed minute before the signal minute (context around an index signal,
CLAUDE.md "signal on the underlying"). The exit X1 is set on the option premium.

## What was seen before writing this

- The lessons bundle (.md and .json) and the app-lab entries.
- Earlier tests of the same ideas, from committed registries (their own baselines, not these strategies):
  - Time of day as a fixed gate: R209 G (R51, 11 rows `F:tod_le` {5, 15, 30, 60, 120, 240} / `F:tod_ge` {10, 30, 60, 120,
    180} minutes after 09:15 on er_sig), R211 G (R72, the same 11), R213 G (Liquidity, the same 11 on the entry row). None
    met its goal. R51's `F:tod_le:60` (signals to 10:15) lost T2 (Rs 2,973 vs Rs 52,414); `F:tod_le:120` lost T2 (Rs 12,089).
    Quantile gates on the minute (f_minute / minute_of_day, 10 rows each) failed too.
  - Exits: R209 E / R211 E / R213 E grids (time stops 15 - 120 min, stops, targets, trails, rupee locks, breakeven moves;
    R213 E5 "time stop unless +5%" and E6 time stops of 5 - 15 min). None of them used r207sim's no-progress exit (`np_m`,
    `np_g`): R209 / R211 E's pricers pass 0, R213's engine has none.
  - Liquidity's exits: R213 E picked K75 (rupee lock 750 / 250, 30 min, the app's index exits DROPPED). R214's committed
    S0 rows: Liquidity as the app ran it then (APPX: -15%, BE at +10% and +Rs 1,000, 20 min unless +5%, index exits kept)
    T1 - T3 1,072 trades, 47.9% won, Rs 1,15,182; K75 591 trades, 74.6%, Rs 1,96,136 (K75 also has its gate and skip).
  - No order-book depth, bots' votes or trap-guard state exists in the history (R199 - R215 data: index and option minutes,
    OI minutes, VIX).
- No R216 number. The price caches (~/.cache/iraalgo/r214, r215) were not in this container when this was written.

## Lessons, one by one

| # | Lesson (topic, confidence, rate) | Decision it could change | R216 |
|---|---|---|---|
| L1 | R51 entered in the morning won 38 of 53, midday 10 of 28, afternoon 6 of 14 (TIME_OF_DAY, building) | R51: no new trade after 10:30 | G1 (primary for R51) |
| L2 | Big index moves: midday 67 of 126 days, morning 31, afternoon 28 (TIME_OF_DAY, strong) | trade only at midday / not in the afternoon | G2, G3 |
| L3 | R72 entered morning 14 of 19, midday 10 of 13 (building) | none (R72 won both) | covered by G1 - G3 on R72 |
| L4 | Liquidity morning 6 of 17, midday 3 of 14 (building) | none alone | covered by G1 - G3 on Liquidity |
| L5 | R51 live: charges ate the day's gross 3 of 51 days (ORDERS, strong) | skip trades too small to pay charges | G4 (premium floor), G5 (move floor) |
| L6 | R51 live: time in the trade with no move 4 of 51 (ORDERS, strong); US-night silver 3 of 28 | an early no-progress exit | X1 |
| L7 | Liquidity paper underperformed, 0 of 32 (STRATEGY, strong); "exited early: price went much further" 4 of 60 (strong); "gave back most of its best gain" 3 of 41 (building) | Liquidity's exit | already addressed by K75 (R213 E dropped the index exits and added the 750 / 250 lock); no new grid (R213 E tried 11,280 exit rows). X1 is applied to K75 too; a descriptive check below |
| L8 | Entries during trap alerts 22 of 60; the trap guard's "pull detected (bids)" flag 19 of 51; with the bots' consensus 16 of 45; against it 2 of 7 (REGIME / ORDER_FLOW, building / weak) | a trap / pull / consensus gate | NOT TESTABLE ON HISTORY (the app's live depth, trap guard and bots' votes are not in any stored data); shadow-only forward logging proposed |
| L9 | Liquidity FinNifty trades against the order flow; ORB against the order flow 6 of 12 (building) | an order-flow gate | NOT TESTABLE ON HISTORY (live depth imbalance). R213 G's OI-change gates (oi_chg15 / 30 own / opp, 20 rows) are the nearest history proxy and failed; not re-run |
| L10 | R72 / Liquidity "on normal days" (REGIME, building) | a regime gate | not testable exactly (the app's day classifier is not reconstructed in history); R211 G / R213 G VIX and range gates failed |
| L11 | LAB (strong): every phone idea on gap fade, ORB break, previous-day break, range compression, VWAP reclaim, time-of-day momentum, OI build-up failed; so did fixed premium stop + target, index-level exits, no-progress exits, plain time stops; level sweep and VIX divergence net positive but none passed | no new entry family | skipped (cited). X1 re-tests the no-progress exit honestly on the three final strategies, which the phone's lab did not run |
| L12 | STUDY / CANDLES (descriptive two-year snapshots, capped at "building") | none | skipped: their p-values are not evidence |
| L13 | EXECUTION / ORDERS: live fills, order rejected 14 of 14, order path slower than normal, diary errors | app engineering, not a rule | out of scope; reported to Boss as an engineering note |

## The three strategies (Boss's final versions, priced exactly as R214's S0, 1-ITM)

As R215: R51 V3 (R202's R51 trades, breadth15 >= 4 with missing taken, lock 1000 / 500, -30%, 45 min, 1 lot), R72 combo
(R202's R72 trades, R211 W's per-block f_ret5 gate and r15 sizing, lock 1500 / 1000, 90 min, 2 / 1 lots), Liquidity K75
(R213 C's 1,303 candidates, per-block fk_semi30 gate and LR r15 skip, lock 750 / 250, 30 min, index exits dropped, 1 lot,
RE-WALKED one position a book). Prices are R214's S0 arrays (E's engines at 2x = R186 SLIP2 and 1x = SLIP1, dated
charges, whole lots, brokerage per order). Parity, asserted before any comparison: the run with no rule equals R214's S0
in every span to the rupee (T1 - T3: R51 V3 1,349 trades Rs 2,97,102; R72 combo 1,298 Rs 13,58,343; Liquidity K75 591
Rs 1,96,136) and R214's S0 phones (A Rs 18,61,368, B Rs 17,02,266).

## The rules (thresholds fixed now, nothing fitted)

Minutes are counted from 09:15 (minute 0 = 09:15). er_sig = the signal minute (the minute the signal bar closed; R214 /
R215's er_sig per row). A gate decides once per signal from inputs known at er_sig.

- G1 "morning only" (L1; THE PRIMARY for R51): take a signal only if er_sig < 75 (before 10:30). Neighbours: er_sig < 60,
  er_sig < 90.
- G2 "midday only" (L2): take only if 75 <= er_sig < 255 (10:30 - 13:30). Neighbours: [60, 240), [90, 270).
- G3 "no afternoon" (L1 / L2): take only if er_sig < 255 (before 13:30). Neighbours: < 240, < 270.
- G4 "premium floor" (L5): take only if the trade's own 1-ITM option's lot premium at the last closed minute before the
  signal minute is at least Rs 3,000: close[m] x qty (1 lot) with m the last minute in er_sig - 5 .. er_sig - 1 with a
  finite close (R214's chain, position S0). No finite close there: taken (counted as missing). Neighbours: Rs 2,000,
  Rs 4,000.
- G5 "move floor" (L5 / L6): on the index's own bars in the strategy's signal timeframe (R215's bars: folded from 09:15,
  run on across days; 5-minute for R51 / R72, each Liquidity book's 5 / 15 / 30), a = the mean of |close_j / close_{j-1}
  - 1| over the 12 closed bars s-12 .. s-1 before the signal bar s. Skip the signal if a_{s-1} (that mean, ending at bar
  s-1) is in the lowest X% of its own trailing 120 values (bars s-120 .. s-1, the share strictly below it < X / 100). X =
  20. Any of those values missing: taken (missing). Neighbours: X 10, X 30.
- X1 "no-progress exit" (L6): r207sim's own no-progress block on top of each strategy's exit, first exit wins: if every
  minute from the fill minute ef to ef + N - 1 traded (a finite low) and the best high over them is under the raw fill x
  (1 + g), the trade is sold at minute ef + N - 1's close as a market sale (x FS, less tk half-spread ticks read from the
  volume to that minute, as r207sim's R_NP). N = 15, g = 5%. Neighbours: N 10, N 20, g 3%, g 10%. Implemented as an
  overlay on the engine's own output: it acts only where the engine's own exit row is after ef + N - 1 (an exit at that row
  or before stands; a time stop at that same row sells at the same price), so it equals r207sim.simulate with `np_m`,
  `np_g` set (tested). At 2 lots the quantity is doubled (the ticks read 2 x qty), as the engines do.

Per strategy 6 primaries (G1 - G5, X1) and 14 neighbours = 20 variants; 60 over the three strategies.

## Skip and exit semantics

- R51 V3 and R72 combo: a skipped signal holds its side and counts in the day's caps, as their own skips do; the trade list
  is not re-walked; a skipped row takes 0 lots. X1 changes only the exit of a taken trade (no re-walk: R51 / R72's entries
  are fixed lists, as in R209 E / R211 E).
- Liquidity K75: a skipped candidate leaves the eligible set and the books are RE-WALKED (one position a book), as K75's
  own refusals are. Under X1 the books are re-walked with X1's own 1x exit rows (an earlier exit frees the book earlier,
  so a later candidate may be taken), exactly as R214 walks K75 on its 1x exit rows.

## Spans

pre-T1 20 Nov 2024 - 31 Mar 2025 (R51 V3 only; reported, not in the goal); T1 1 Apr - 31 Dec 2025; T2 1 Jan - 30 Jun 2026;
T3 1 Jul - 13 Nov 2026.

## Goal (pre-registered)

Only the primaries can count (the neighbours are their checks; they are in BH and reported). A primary COUNTS for a
strategy only if ALL of:
1. in every block T1, T2, T3 at 2x its net beats the strategy without it; and
2. its win rate is not lower than the strategy's without it in each of those blocks; and
3. its BH q <= 0.10. BH in one pass over every R216 variant on all three strategies (60) PLUS the 33 earlier fixed
   time-of-day rows (R209 G / R211 G / R213 G `F:tod_le` / `F:tod_ge`, their committed p), so time of day is not tested
   twice without counting it: 93 p-values. The R216 p is the paired one-sided day sign-flip p against the strategy without
   the rule (T1 - T3 days with any trade of either; a day without a trade counts 0; 10,000 flips; robust.sign_flip_p);
4. its neighbours agree: every neighbour beats the strategy's T1 - T3 net at 2x;
5. its walk-forward holds: no rule has a fitted parameter, so each block is out-of-sample for it; "holds" = it also beats
   the strategy's net at 1x in every block T1, T2, T3, AND on the unseen years 2021 - 24 (read once, below) its pooled net
   at 2x beats the strategy's pooled net there.

Per strategy and variant, per block and T1 - T3: trades, share of trades kept, win %, net at 2x and 1x, max drawdown,
worst month, p and q; the count of signals taken for missing inputs; for X1 the count of trades it cut.

## The eight tests (research/validation/robust.py)

1. costs: 1x and 2x for every row.
2. walk_forward: per block T1 / T2 / T3 (no fitted parameter), plus the unseen years 2021 - 24.
3. monte_carlo: robust.mc_days on the T1 - T3 day P&L at Rs 50,000 and Rs 1,00,000 starts (chance of touching half).
4. permutation: the paired sign flip against the strategy, plus 200 twins per primary and strategy (seed 216): gates skip
   the same count per block at random (R51 / R72: from the strategy's trades of the block; Liquidity: from the eligible
   candidates of the block, then re-walked); X1 cuts the same count of trades per block at minute ef + N - 1, at random
   among the trades still open then (engine exit row after ef + N - 1); twin p = robust.twin_p on the T1 - T3 net (and win).
5. overfitting: BH over the 93 (condition 3); the neighbour grid (condition 4).
6. lookahead: robust.scramble_guard on each gate's decision (every index minute from er_sig on, and every option minute
   from er_sig on, replaced by noise must not change it; 200 rows per strategy and gate) and on X1 (every option minute
   after ef + N - 1 replaced by noise must not change X1's decision or its sale price), plus pytest.
7. survivorship: n/a (indices).
8. paper_forward: n/a unless a primary passes; then only as a shadow switch (logged only, off by default), never straight
   to live. For L8 / L9 (not testable on history) a shadow-only forward log is proposed instead (below).

## Descriptive check for L7 (not a rule, not in BH, no goal)

On the T1 - T3 trades of Liquidity as the app ran it (R214's LIQT, APPX exit with index exits) and of K75: (a) "gave back":
best open gain ((best high - real fill) x qty from the fill to the exit row) >= Rs 1,000 a lot and the trade's 2x net
under half of it; (b) "exited early": within the 30 minutes after the exit row the option traded at >= the exit price x
1.30. Shares and counts for each. It shows whether K75 already fixes what the phone saw; it decides nothing.

## Two phones

R212 final's account (r212account.simulate) as R214 / R215 ran it: phone A Rs 1,00,000, B Rs 50,000, lots setting 2, the
cash rule, compounding, whole lots, 1 Apr 2025 - 13 Nov 2026, the three arms from one cash pool. The run with no rule must
equal R214's S0 phones. Then each strategy's BEST primary (the primary meeting the goal with the highest T1 - T3 net; if
none meets it, the primary with the highest T1 - T3 net at 2x, labelled "did not meet the goal") replaces the strategy,
one arm at a time and all three together.

## Unseen years (read once)

After the main results are written, results/UNSEEN_READ is created; only then are R214's unseen rows read and every
variant applied once (R210's breadth-kept R51 with V3's exit; R211 U's R72 trades with the combo's exit at 1 lot, no gate
or sizing; R213 U's Liquidity trades with K75's exit at 1 lot, NOT re-walked: only the app's trades exist there, so a skip
just drops the trade and X1 only changes the exit). The frozen best primary per strategy is named before the read.

## Shadow-only forward test for the lessons history cannot test (L8, L9)

Proposed to Boss, not built: log, for every R51 / R72 / Liquidity entry (paper and live), whether a trap alert was up,
the trap guard's "pull detected (bids)" flag, the bots' consensus (with / against / none) and the order-flow side at the
fill, with the trade's net. No skip. After at least 100 trades per arm, one pre-registered test per flag (the same goal
as above on the logged trades, BH over the flags), then Boss decides.

## Visual

research/hunt/r216_app_lessons/visual/r216.html, white background, as R215's: switchable calendars per strategy x
variant with each day's P&L inside its box, per-block tables, a table lesson -> hypothesis -> result, the two-phone
balances and an honest verdict. Every total in the page is checked against results.json within Rs 1.
