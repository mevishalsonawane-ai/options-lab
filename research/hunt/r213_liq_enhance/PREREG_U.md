# R213 Amendment U (1 Dec 2026, family U: Liquidity 15+5 and frozen rules on unseen 2021 - 2024; written before any number)

What PREREG.md leaves open for family U, fixed now. Nothing here changes after a result. Mirrors R211 U
(`research/hunt/r211_r72_enhance/U`, R72 on the same years): the app's own Liquidity code path (R101's units, R186's engine,
R106's walk, R202's chain line for line) runs end to end on R211 U's day stores for the old years.

Signal source: the index (Liquidity 15+5's sweep / reclaim of a liquidity pool on each book's 15-, 30- or 5-minute index
bars). Only the 1-ITM option is bought; every exit is set on the option premium (plus the arm's own index exits).

## Before this amendment (what I had seen)
- R211 U's results for R72 on these years (the app's R72 lost at 2x in every year; R51-V3 / R52 exits and R195's wick
  failed there). R210's R51 failure on the same years (from R211's summary). R200's Liquidity summary (learned sizing scores
  with walk-forward folds 2023 / 2024 / 2025; "2023 thin"). R202's LIQ totals on 20 Nov 2024 - 13 Nov 2026 (1,296 trades,
  +Rs 2.29 lakh at 1x) and R212's Liquidity 2x (Rs 1.43 lakh, levels at SLIP2). The names of R198's Liquidity A / FK caches
  (PR 19's variants with R29's X1 exit; their 2021 - 23 tables not opened by me).
- No Liquidity trade, net, win rate or exit result on 2021 - 19 Nov 2024 under the app's rules was computed or printed by me.

## Data (no new build; R211 U's stores are linked read-only)
- `~/.cache/iraalgo/r213/U/cache_{unseen,parity}/r51/clean_post/` holds symlinks to R211 U's day stores
  (`~/.cache/iraalgo/r211/U/cache_*`), built by `u_env.py build` from R211 U's lake of links (index minutes 2021 - 23 from
  R198's lake, 2024 - 25 from `r186ext_nov/lake_joined`; WEEK option files; BANKNIFTY options from R199's `bn_lake`).
  Unseen: WARM_START = START = 2 Aug 2021, END = 19 Nov 2024. Parity: R186's settings (1 Sep 2024 / 20 Nov 2024 /
  31 Mar 2025). Anything the chain writes goes to my own cache folder.
- The app's Liquidity books (R101 `LIQ_BOOKS`, as R202): BANKNIFTY 15 + 5, FINNIFTY 30 + 5, MIDCPNIFTY 15 + 5. Expiry days
  skipped (the arm's own rule; the old years had weekly expiries on all three, so many days drop: counted, never changed).
- Coverage gaps reported as found, never filled: BANKNIFTY / FINNIFTY index minutes from 4 Aug 2021; MIDCPNIFTY index only
  from 31 Jan 2022 and its options thin before 2023; FINNIFTY options thin in 2021. A signal with no option minutes or no
  traded open does not fill (R186's walk). Counted by index and year.
- Strike gap (R211 U's rule, adapted): Liquidity names its 1-ITM strike itself (ATM -/+ one step of `r51cfg.STEP`), so
  FINNIFTY (strikes 100 apart until about Oct 2022) and MIDCPNIFTY (50 apart until mid 2023) can name an unlisted strike.
  On days before 20 Nov 2024 only, when the named strike is not in the day's store, it becomes the nearest LISTED strike one
  step or more in the money (call: highest listed <= ATM - step; put: lowest listed >= ATM + step; ATM = the signal's own
  ATM). Counted (`itm_fallback`). Never applied on the parity window.

## Window and years
- Signals from the stores' start (2 Aug 2021; the levels need 10 calendar days of minutes, so the first trades come mid
  August) to 19 Nov 2024. Years: 2021 (Aug - Dec), 2022, 2023, 2024 (to 19 Nov), pooled. `results/UNSEEN_READ` (UTC) is
  written before any pricing on these years.
- Caveats stated now: Liquidity's level logic (h4 port of LiquidityRules.kt) is older than this lake; V4 / V5 and the books
  were chosen on Nov 2024 - 2026, never on these years. R200 trained and selected on 2021 - 2025 rows of Liquidity (R199's raw
  books), so these years are not unseen for any R200 model.

## Baseline: Liquidity 15+5 as the app runs it (R202's chain, line for line)
`S6.units("LIQ")` -> `R7.apply_rule("LIQ", ., None)` -> `S6.walk("LIQ", ., Z.priced("LIQ", ., 1, lock="LBE"))`: R186's
engine, the arm's exits (-15% premium stop, 20-minute time stop unless +5%, index exits, 15:10), V4 breakeven at +10% and
V5 breakeven at +Rs 1,000 a lot (LBE), one position per book, 1-ITM, 1 lot (dated lots), dated charges, 1x = SLIP1.
Primary 2x = R212's method: the same walked trades (not re-walked) priced again by `Z.priced(..., 1, lock="LBE")` with
`engine.SLIP = SLIP2` set first, so the fills AND the breakeven levels are at SLIP2.
- Parity (reported, never tuned): the same code on the parity stores, 20 Nov 2024 - 31 Mar 2025, against R202's LIQ trades
  in that window (count, und / day / side / strike / fill row, 1x net within Rs 1) and R212's `LIQ_net_s2_1` (2x).

## Step 2: frozen rules (fixed now; no tuning on 2021 - 2024)
Each prices the baseline's walked trades with no re-walk unless stated.
- **U-a R51-V3 exit**: R209 E `E3|lock 1000/500 tgt none stop 30% time 45|1ITM` (gross rupee step lock +Rs 1,000 locks
  +Rs 500, steps Rs 500; -30% premium stop; 45 minutes; no target). It REPLACES every Liquidity exit (index exits and
  breakeven included), as R211 U did for R72. Square-off = the arm's own row (15:10; 15:05 on expiry - none here).
- **U-b R72 combo exit**: R211 C's frozen exit of `R211C:C-L1590-R33-SLR-nr` (`frozen_rules.json`): lock 1500/1000, no stop,
  90 minutes, no target, the exit part only (its f_ret5 gate and lots model belong to R72 and are not priced).
  Both on R209 E's Pricer (R207's simulate, Amendment C), the trade's own fill row, the path = the trade's own 1-ITM
  contract minutes from the same day store; 1x with the module's constants, tk = 1; 2x in its own process with
  FB / FS / FST = SLIP2 set before numba compiles, tk = 2 (R211 U's method). Engine parity: the child on R209 E's cached
  R51 paths reproduces R209 C's own nets of U-a's recipe (1x and 2x).
- **U-c R195 opposing-wick filter**: skip a signal whose book candle's wick against it (call: upper; put: lower) is >= 35%
  of its range (`r195study.liq_bar` = the index minutes er - book .. er - 1; `r195rules.passes_absorption`). Primary =
  the app's live behaviour for Liquidity (R195 Amendment A's `run_final`): the signal is refused before the walk, so the
  book is free for a later signal (re-walk); a candle that cannot be read is taken. Information only (not in BH): the
  walked trades with the wicked ones removed (no re-walk).
  Random-skip twins: 200 (seed 213), each drops the same number of candidates at random (from the same pool) and re-walks.
- **U-d R200's Liquidity finalist (SC_lr_c001_app29_pos_F0_size)**: NOT priced. Its training rows are R199's 2021 - 2025
  Liquidity rows, and it was selected on its 2023 / 2024 walk-forward folds; any score of a 2021 - 2024 trade would be
  in-sample or selected there. Training it on later years only and scoring backwards would still use years chosen on these
  ones (its recipe was picked by its 2023 / 2024 results). Stated as not priceable on unseen data.

## Report and tests
- Per year and pooled, 1x and 2x: trades, win (net > 0, 1 lot = per lot), net, max drawdown of day P&L, worst month, PF,
  payoff, breakeven win, day t (`robust.stats`); by index. Coverage by index and year.
- Per rule vs the baseline at 2x: paired one-sided sign-flip day test (`robust.sign_flip_p`, 10,000, seed 2) over every
  baseline day (a removed trade = 0, re-walked days added); BH over U-a, U-b, U-c. The PREREG goal per full year (2022, 2023,
  2024) at 2x: win >= max(baseline's, 50%) and net > baseline's. A rule "holds" if it meets the goal in all three full
  years with q <= 0.10. Rows that raise win rate a lot while keeping net are reported too.
- Monte Carlo (`robust.mc_days`, Rs 50k start, Rs 25k floor) of each 2x day series.
- Look-ahead tests in pytest: the wick reads only minutes before the entry row; the path pricer ignores minutes before the
  fill; the strike fallback reads only the day's listed keys and the signal's ATM; the read ledger refuses a second read.
- Read once per rule: `results/reads.json`; a rule id already priced on the unseen years is refused.
- `price_rule(spec)` (exit 'app' or a recipe; keep None / a column gate / a per-trade file; `rewalk` for a candidate gate) is
  the entry point for family C's later frozen leads (documented in summary.md); each read logged with its UTC time.
