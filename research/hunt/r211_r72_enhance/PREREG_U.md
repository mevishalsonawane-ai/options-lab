# R211 Amendment U (1 Dec 2026, family U: R72 and frozen rules on unseen 2021 - 2024; written before any number)

What PREREG.md leaves open for family U, fixed now. Nothing here changes after a result. Mirrors R210
(`research/hunt/r210_r51_unseen`, R51 on the same years), with one difference: here the app's own R72 code path (R186's
engine, the R151 picker, the app's walk) runs end to end on day stores built for the old years.

Signal source: the index (R72's breadth Donchian-20 break, 4 of the 5 indices, on each index's 5-minute bars). Only the
option is bought; every exit is set on the option premium.

## Before this amendment
- Seen (no R72 outcome on these years): R210's R51 results on 2 Aug 2021 - 31 Oct 2024 (another arm; its app-exit
  baseline lost at 1x and 2x in every year); R199's R72 row counts per year (data report only); R200's R72 summary (raw
  R72 under a 15-minute hold loses at 2x on 2023 - 2025; finalists are ResMLP sizing scores scored on 2023 / 2024 / 2025
  folds); that R198 read 2021 - 2023 once for PR 19's R72 filters with R29's X1 exit (its table not opened); R202's
  window and R209 E's recipes. No R72 trade, net, win rate or exit result on 2021 - 2024 under the app's rules was
  computed or printed by me.

## Data (built once, outside git, `~/.cache/iraalgo/r211/U/`)
- A lake of links (no copies changed): index minutes 2021 - 2023 from R198's lake (`r198_lake`), 2024 - 2025 from
  `r186ext_nov/lake_joined`; options (WEEK files only, as R51's store builder reads) 2021 - 2023 from `r198_lake`
  (NIFTY, FINNIFTY, MIDCPNIFTY, SENSEX) and R199's `liq/bn_lake` (BANKNIFTY), 2024 - 2025 from `lake_joined`;
  `index_daily` from `lake_joined`.
- R51's day stores (`r51data.build`, R51_CLEAN=1: the clean stores the app-path research uses) built from that lake with
  `r51cfg.WARM_START = 2 Aug 2021`, `START = 2 Aug 2021`, `END = 19 Nov 2024` (unseen) - and a second, parity set with
  R186's own window settings (`WARM_START 1 Sep 2024`, `START 20 Nov 2024`, `END 31 Mar 2025`).
- Coverage gaps, reported as found, never filled: no SENSEX options before the 2023 weekly relaunch, MIDCPNIFTY index
  only from 31 Jan 2022 and options thin before 2023, FINNIFTY options thin in 2021. A break whose 1-ITM contract has no
  minutes, or no traded open in the fill window, does not fill and takes no place (R186's walk). Counted by index and year.
- Strike gap (R210 Correction 1, fixed now): FINNIFTY's strikes were 100 apart until about Oct 2022 and MIDCPNIFTY's 50
  apart until mid 2023, so R51's `strike_for` (ATM -/+ one step of 50 / 25) can name an unlisted strike. On days before
  20 Nov 2024 only, when the named 1-ITM contract is not in the day's store, the 1-ITM is the nearest LISTED strike one
  step or more in the money (call: highest listed <= ATM - step; put: lowest listed >= ATM + step), the app's "listed
  strike at or beyond" rule. Counted (`itm_fallback`). Never applied on the parity window.

## Window and years
- Trades 1 Sep 2021 - 19 Nov 2024 (August 2021 is warm-up for the picker's 20-day features). Years: 2021 (Sep - Dec),
  2022, 2023, 2024 (to 19 Nov), and pooled. `results/UNSEEN_READ` (UTC) is written before any pricing on these years.
- Caveats stated now: R151 read Dec 2022 - Nov 2024 once ("old") for its pickers, so the picker is not virgin on the last
  two years; R72's breadth rule, the ladder, V4 and V5 were designed on Nov 2024 - Oct 2026 and never on these years;
  R29's X1 (not used here) was mined on 2021 - 2024.

## Baseline: R72 as the app runs it (R202's chain, line for line)
`S6.units("R72")` -> `R7.apply_rule(None)` -> `P.scores("R72")` (R151's exported R72 model and threshold 0.4656) ->
`S6.walk("R72", ..., Z.priced(..., 1, lock="L500"))` -> `P.kept`. R186's engine: XL exit (-15%, L25 ladder, 30 min,
15:15 / 15:05 on expiry), V4 breakeven at +10%, V5 L500 step lock, 1-ITM, 1 lot, dated lots (`r51cfg.LOTS`) and dated
charges, 1x = SLIP1. Primary 2x = the same candidates (not re-walked) with `E.SLIP = SLIP2` (1.001 / 0.999 / 0.998, two
half-spread ticks), as R209 G / R211 E. A break the picker cannot score is taken (the app's rule).
- Parity (reported, never tuned): the same code on the parity stores, 20 Nov 2024 - 31 Mar 2025, against R202's R72
  trades in that window (count, und / day / side / strike / fill row, net within Rs 1).

## Step 2: frozen rules (fixed now; no tuning on 2021 - 2024)
Each prices the baseline's walked trades (no re-walk, R209 / R210's convention).
- **U-a R51-V3 exit**: R209 E `E3|lock 1000/500 tgt none stop 30% time 45|1ITM` (R207's gross rupee step lock: +Rs 1,000
  locks +Rs 500, steps Rs 500; -30% premium stop; 45 minutes; no target; 1-ITM).
- **U-b R52 exit**: `E3|lock 1000/500 tgt none stop 30% time 90|1ITM`.
  Both on R209 E's `Pricer` (R207's simulate, Amendment C), each trade's own fill row and square-off row, the path = the
  trade's own 1-ITM contract from the same day store; 1x with the module's constants and tk = 1, primary 2x in its own
  process with r206sim's FB / FS / FST = SLIP2 set before compiling, tk = 2 (R209 C / R210's method). Engine parity:
  the same call on R209 E's cached R51 paths must reproduce R209 C's own nets of these two recipes (1x and 2x).
- **U-c R195 opposing-wick filter**: skip a break whose signal 5-minute bar's wick against it (call: upper; put: lower) is
  >= 35% of the bar's range (`r195rules.opposing_wick`, `r195study.r72_bar_lookup`, the bar R72 reads). Primary: the
  app's live behaviour - the paper trade keeps its place, so the walked trades are kept and the skipped ones removed
  (no re-walk), the app's exit. Information only (not in BH): R195's own form (dropped before the walk, places re-filled).
- **U-d R200's NN 15-minute-hold sizing**: NOT priced. 2021 - 2024 are not unseen for it: R200 trained its models on
  2021 - 2022 (and earlier folds) and scored 2023 and 2024 as its own walk-forward folds (published in R200's
  summary). Any number here would be in-sample. Stated as not reproducible on unseen data.

## Report and tests
- Per year and pooled, 1x and 2x: trades, win (net > 0, 1 lot), net, max drawdown of day P&L, worst month, PF, payoff,
  breakeven win, day t (`robust.stats`). Coverage by index and year.
- Per rule vs the baseline at 2x: paired one-sided sign-flip day test (`robust.sign_flip_p`, 10,000, seed 2) over every
  baseline day; BH over U-a, U-b, U-c (q); the PREREG goal per full year (2022, 2023, 2024) at 2x: win >= max(baseline's,
  60%) and net > baseline's. A rule "holds" if it meets the goal in all three full years with q <= 0.10.
- Monte Carlo (`robust.mc_days`, Rs 50k start, Rs 25k floor) of each 2x day series; 200 random-selection twins (seed 211)
  for U-c; U-a / U-b keep every trade (twin = itself).
- Look-ahead: pytest scramble tests (the wick reads bar i only; the path pricer ignores minutes before the fill; the
  fallback strike reads only the day's listed keys and ATM at the decision minute).
- Read once per rule: `u_price.py` keeps `results/reads.json`; a rule id already priced on the unseen years is refused.
- Later frozen rules from the other families use the same function (`price_rule(spec)`; see `summary.md`); each such read
  is logged in `reads.json` with its UTC time and is reported as it is.
