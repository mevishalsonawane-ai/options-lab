# R210: do R209's best R51 leads hold on unseen years (Aug 2021 - Oct 2024)? (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "can we enhance it more?" Searching the Nov 2024 - Nov 2026 window again would only raise the
chance of a lucky fit: 2,394 variants were already tried there (R209). This study instead tests R209's leads, **frozen**,
on years they were never chosen on. This plan was written before any number was computed. Research only: nothing in the
app changes. The eight standard tests apply.

Signal source: each index's own 5-minute Donchian-20 break. Only the option is bought.

## The leads (frozen exactly as R209 found them; R209's registry / recipes give the exact settings)
1. **LOCK+NQ33:** the rupee step lock (+Rs 1,000 gross locks +Rs 500, steps Rs 500), no target, 30 minutes, 1-ITM, plus the
   NIFTY 15-minute return in the trade's direction >= R209's q33 threshold. The threshold is the value R209 fixed, not
   recomputed.
2. **NQ20:** the NIFTY 15-minute-return gate alone, >= R209's q20 threshold, on the app's exit.
3. **B15:** breadth15 >= 4, on the app's exit.
4. **LOCK30:** the step lock alone (30 minutes, 1-ITM, no stop).

## Data and baseline (unseen years)
- R200's R51 raw breaks on Aug 2021 - Oct 2024 (~/.cache/iraalgo/r200/r51_dataset.parquet), walked with the app's taking
  rules as far as the research can express them. Amendment A says exactly how, before any number:
  - one position per side per index;
  - at most 2 per side a day;
  - the Supertrend filter if R186's code can compute it on these years;
  - the R151 picker if its model can score them.
- The app engine (R186) has no stores before Nov 2024. So the baseline here is R51's taking rules with R51's own exit (-15% /
  +30% / 30 minutes, V4 breakeven at +10% and the L500 step lock) on R29's engine, 1-ITM, dated charges and lots, 2x
  primary.
- Each lead is applied to the same walked breaks.
- **Caveat stated now:** R151's picker and V4/V5 were themselves chosen on Apr 2025 - Oct 2026, so they are also unseen
  here.

## Pass bar (per lead, 2x, Aug 2021 - Oct 2024 pooled, and reported by year)
A lead passes if all of these hold:
1. Its net beats the baseline (a paired one-sided day test, p <= 0.05).
2. BH holds across the 4 leads at q <= 0.10.
3. Its win rate is at least the baseline's.
4. Its drawdown is no worse than the baseline's.
5. It beats the baseline in at least 2 of the 3 full years (2022, 2023, 2024).

A lead that passes has real out-of-sample support. Under CLAUDE.md, the next step is still a logged-only shadow switch,
unless Boss makes an owner's exception.

## The eight tests, recorded in the entry
- **costs:** 1x and 2x.
- **walk_forward:** unseen years (this study).
- **monte_carlo:** a losing year, and the Rs 50k floor.
- **permutation:** sign-flip against the baseline, and 200 random-selection twins.
- **overfitting:** the leads are frozen, and BH runs over 4.
- **lookahead:** scramble.
- **survivorship:** n/a.
- **paper_forward:** shadow next.

## Amendment A (1 Dec 2026, written before any number on the unseen years)

Seen before this amendment (no outcome): R200's row counts on 2 Aug 2021 - 31 Oct 2024 (21,461 raw breaks; per year and
index), that every row joins R200's `newfeat.parquet` (NIFTY 15-minute return missing on 2,233 rows, breadth15 on none),
and the lot sizes in R200's rows. No net, win, exit or gate result on these years was computed. R209's files were read
in full (its baseline and leads are on 20 Nov 2024 - 13 Nov 2026 only).

### A1. Rows and option paths
- Rows: R200's R51 dataset (`~/.cache/iraalgo/r200/r51_dataset.parquet`) dated 2 Aug 2021 - 31 Oct 2024: every raw
  5-minute Donchian-20 break on the five indices, entry row er = 5 .. 355 (09:20 - 15:10), never on the index's own expiry
  day (R25's rule in R29's tables), with an ATM option minute at the entry (R200 drops the others; counted in its meta).
- Strike: R200's `strike_itm1` (R29's `strike_for` at the signal minute er - 1, one strike in the money): the app's 1-ITM.
- Paths: that contract's minutes from R200's era tables through R200's own loader (`r51data.load_opts`): R198's R29
  tables (2021 - 2023, from `r198_lake`; BANKNIFTY from R199's seg_a built on `r199/liq/bn_lake`), R199's Jan - Jun 2024
  tables (`h1`; BANKNIFTY seg_b), R196's from Jul 2024 (`r186ext_nov/lake_joined`). Cached in `~/.cache/iraalgo/r210`.
- A row whose 1-ITM contract has no minutes, or no traded open in er .. er + 2 (the app's 2-minute fill slack), does not
  fill: it is not a trade and takes no place in the walk (as R186's walk: a None candidate is skipped). Counted.
- Engine-and-path parity (reported, never tuned): (a) the baseline pricer below, run on R209 E's cached R186-store paths of
  R202's 3,014 trades, must give R202's 1x nets and R209 G's SLIP2 nets (`net2`) to the rupee; (b) on the seen window
  20 Nov 2024 - 31 Mar 2025 (R209's training-only rows), the same pricer on R200's R29-table paths is compared with R200's
  `ref_app_1x_itm1` (R186's engine on R186's stores) row by row, to show how much the path source alone moves a trade.

### A2. Supertrend (computed)
- R73's `supertrend_dir` (ATR 10, multiple 3, Wilder ATR, hl2 bands) on R200's continuous 5-minute bars of each index
  (`r196rules.bars5` over the two lakes: the series R200's breaks were read on; a row's `bar_i` is its signal bar). A break is
  kept only when the direction at its signal bar is its side (+1 call, -1 put); 0 (not yet known) is not taken, as the app.
  This reads bars 0 .. i only.
- Parity (reported, never tuned): on 20 Nov 2024 - 13 Nov 2026, the share of R186's own Supertrend-kept R51 candidates
  (`r200/r186_r51_cands.parquet`) that my filter keeps among R200's rows, and the share of my kept rows that are R186's.

### A3. The R151 picker (omitted)
- The picker's 28 features are built by R151's code from R51's day stores (`r51data.load`) and R150's level store
  (`study_b.Lv`), which exist for 2022 - 2024 only as R143's old store (`~/.cache/iraalgo/r51/r143_old`). Neither is in this
  environment (only R186's clean logs are), and a re-implementation of the 28 features could not be held to parity. So the
  picker is NOT applied: the same walk, without the picker, is the baseline and the trade list of every lead.
- Consequence, stated now: R209's leads were found and measured on picker-kept trades; here they act on the un-picked walk,
  so the question is "do the leads beat R51 + Supertrend + the app's walk and exit", not "R51 exactly as the app runs it".
  (R151 also read Dec 2022 - Nov 2024 once, as its own "old" check; the picker is not used here, so that read does not touch
  this study.)

### A4. The walk
- R106's `r106walk.walk_day` with `how = 'side2'`, imported, line for line (R186 / R202's walk): per index and day, the
  Supertrend-kept breaks in time order; one open position a side (a break at or before the open trade's exit row is
  skipped); at most 2 fresh fills a side a day; a no-fill takes no place; no re-entries, no day goal.
- Walked once, at 1x, with the baseline exit's exit rows. The 2x prices and every lead price the same walked trades (no
  re-walk), as R209 (Amendment G: "no re-walk") and R198 / R204 did.
- A lead with a gate takes the walk's trades that pass its gate. Freed places are NOT re-filled (R209 did not either: a
  gated-out break keeps its place, as the app's picker keeps a skipped break's place). A lead with the lock exit holds its
  trade to its own exit; the walk's places stay the baseline's (R209 E: "a longer hold is not re-walked").

### A5. The baseline exit (primary) and the PREREG's words
- PRIMARY: the app's R51 exit as R186 prices it, the exit of R202's trades and of R209's baseline: -15% premium stop, R51's
  L25 ladder (+25% keeps +5%, +30% breakeven, +60% keeps 30%, +100% keeps 60%; no fixed target), 30-minute time stop,
  15:15 square-off, V4's breakeven at +10% (once the high is +10% over the raw fill, the stop rises to the premium whose stop
  sale nets Rs 0: R162 / `r186engine.price`'s `base_lock`) and V5's L500 net step lock (`r186engine.lock_levels('L500')`:
  at +Rs 1,000 net a lot the stop rises to the premium whose stop sale nets +Rs 500, then up Rs 500 for each further Rs 500,
  padded for the stop sale's slippage). Priced with `r186engine.simulate`, the levels built exactly as `r186engine.price`
  builds them (no target, no index lock, no cap).
- The PREREG's parenthesis says "-15% / +30% / 30 minutes". `DonchianArm.EXITS` does carry a +30% target, but every R51
  trade the app takes with the lock on (since 16 Oct, `PassedArms.withLock`) has no fixed target and the L25 ladder, and
  R209's leads were measured against that exit. So the pass bar uses the app's real exit above. The literal shape
  (-15% stop, +30% limit target on the raw fill, 30 minutes, 15:15, breakeven at +10% and L500; no ladder) is priced on the
  same walked trades and reported beside it with each lead's paired p against it, for information only (not in BH, not in
  the pass bar).

### A6. Costs (1x and the primary 2x)
- 1x: R186's SLIP1 (buy x 1.0005, market sale x 0.9995, stop sale x 0.999, one half-spread tick of 1 / 2 / 4 by the last
  5 minutes' volume in lots). 2x (primary, R209 Amendment C): SLIP2 = 1.001 / 0.999 / 0.998 and two half-spread ticks, i.e.
  both the bps and the ticks doubled; charges unchanged.
  - Baseline: R51's `engine.SLIP` set to SLIP2 while pricing, so the fills AND the breakeven / L500 levels (their stop-sale
    padding) use SLIP2, exactly as R209 G's `net2`.
  - Lock leads: R209 E's `Pricer` -> `r207sim.simulate` (Amendment C on: no target here, one lot), with `r206sim.FB / FS /
    FST` set to SLIP2 before anything compiles, in its own process with an empty numba cache directory, and tk = 2 (R209 C's
    `r209ceng.setup('slip2')` method); 1x in another process with the module's own constants and tk = 1.
- Dated Zerodha charges (`obuy.costs.Costs("dated")`, BSE for SENSEX), dated lots (`r51cfg.lot`, checked equal to R200's
  `qty` on every row; a mismatch is reported). One lot.

### A7. The leads (frozen; R209's recipes)
1. LOCK+NQ33 = R209 `C-FX2-nb:Q:nifty_ret15:ge:q33`: exit `E3|lock 1000/500 tgt none stop none time 30|1ITM` (recipe:
   money 1, stop_f -1, tgt_rs 0, steps NONE, rs_arm 1000, rs_step 500, tr_arm -1, tmax 30, be_rs 0; R207's gross rupee lock:
   once the best high is +Rs 1,000 gross over the raw fill, the lock is raw + Rs 500 / qty, then up Rs 500 for each further
   Rs 500), gate nifty_ret15 >= q33.
2. NQ20 = `Q:nifty_ret15:ge:q20` on the app's exit (A5).
3. B15 = `F:b15_ge:4` (R200's f_breadth15 >= 4) on the app's exit.
4. LOCK30 = the E3 lock shape above, no gate.
- Thresholds: R209 re-read each quantile per block from its training rows, so three values exist: q20 T1 0.000897, T2
  0.000706, T3 0.000726; q33 T1 0.001335, T2 0.001011, T3 0.001073 (`G/recipes.json`). The fixed value used here is T3's
  (q20 = 0.000726, q33 = 0.001073): the last one R209 fixed, from every training row before T3, and the one a shadow switch
  would carry. Nothing is recomputed on these years. T1's and T2's values are priced too and reported for information only
  (not in BH, not in the pass bar).
- A trade whose gate feature is missing (NaN) is taken (R209 G's rule: a gate skips only what it can read).

### A8. Report and tests
- Years: 2021 (2 Aug - 31 Dec), 2022, 2023, 2024 (1 Jan - 31 Oct), and pooled; at 1x and 2x; `robust.stats` (trades, win,
  net, PF, max drawdown of day P&L, worst month, worst day, day t). Win = the trade's net > 0 (1 lot).
- Paired test: `robust.sign_flip_p` (10,000 flips, seed 2, one-sided, lead better) on the day P&L of (lead - baseline) at
  2x over every day with a baseline trade (a lead's skipped trade is 0). BH (`robust.bh`) over the 4 leads.
- Pass bar exactly as the PREREG (2x, pooled, by year): p <= 0.05; BH q <= 0.10; win >= the baseline's; max drawdown <= the
  baseline's; net above the baseline's in at least 2 of 2022, 2023, 2024.
- Monte Carlo: `robust.mc_days` (10,000 resamples of the 2x day P&L, seed 1) with a Rs 50,000 start at 1 lot and a
  Rs 25,000 floor; the losing-year chance as R207 / R209 (`p_losing_year`: 10,000 draws of n_year days, n_year = traded days
  x 252 / trading days in the window, seed 7).
- 200 random-selection twins (seed 210): for each year, as many trades as the lead kept that year, drawn without
  replacement from the baseline's walked trades of that year, each priced with the lead's own exit at 2x; `robust.twin_p`
  on net and on win rate. LOCK30 keeps every trade, so its twin is itself (p = 1 by construction; stated, not a fail of the
  lead).
- Look-ahead: pytest scramble tests of the gate features (R200's NIFTY 15-minute return and breadth15 on synthetic bars,
  every bar after the signal bar scrambled) and of Supertrend; exits never read before the fill.
- `results/UNSEEN_READ` (UTC time) is written before any pricing on these years; the years are read once.
- Correction 1 to A1 (written before any outcome number; found by the data build's path count): in R198's R29 tables
  FINNIFTY's weekly strikes are 100 points apart from Aug 2021 to about Oct 2022 and MIDCPNIFTY's 50 apart until mid 2023,
  so R200's `strike_itm1` (ATM -/+ 50 / 25, the later strike gap) has no minutes on those days (1,504 FINNIFTY and 430
  MIDCPNIFTY rows, and 10 SENSEX rows, of 21,461). For such a row the 1-ITM is the nearest LISTED strike one gap or more in
  the money in that day's table (a call: the highest listed strike at or below ATM - step; a put: the lowest at or above
  ATM + step; ATM = R200's `strike`), i.e. one listed strike in the money, as the app's "the listed strike at or beyond"
  rule reads a wider gap. The row is flagged `itm_fallback`; a row with no such strike still does not fill. Every count is
  reported. Supertrend parity, computed by the build (no outcome): of R186's 18,023 Supertrend-kept candidates found among
  R200's rows on 21 Nov 2024 - 13 Nov 2026 my filter keeps all (recall 1.000), and 99.93% of my kept rows are R186's.
