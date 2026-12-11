# AI trader: running status (R230 - R250)

Boss's ask, 9 Dec 2026: make the app's AI understand the market and take its own trades. Paper only (CLAUDE.md). Every
study below was pre-registered before its numbers (`PREREG*.md`) and logged in `research/experiments/entries/`.
Data: Boss's Drive lake, cached outside git (`~/.cache/iraalgo/ai`). Nothing in the app has changed.

| study | what | result (2x costs) |
|---|---|---|
| R230 | one model of the whole market state; paper agent | direction and trend NOT predictable (AUC 0.50-0.51); a move beyond implied IS (AUC 0.69, calibrated); agent lost |
| R231 | AI straddle scalp | lost every cell and year |
| R232 | AI-timed iron fly sale | failed |
| R233 | AI big-move filter on rebuilt R72 / R51 | cut losses every year (BH q <= 0.006) but the arms still lose |
| R234 | delta / absorption / exhaustion proxies as inputs | no gain in direction |
| R235 | AI selector over 12 strategy proposers | every year positive, beats random picks, but not significant |
| R236 | + supply / demand zones, reversal pivots, abnormal volume | no pass |
| R237 | + 54 library indicators | no pass |
| R238 | deep network (TCN + table) as the selector; blend | no better than trees |
| R239 | 5-10 point scalp on the network's picks | lost every cell and year (wins up to 66%) |
| R240 | CE + PE together, per-leg stop / target | lost |
| R241 | 560-cell grid of the same | 0 of 560 positive in any year |
| R242 | Boss's stop / target pairs and CE + PE at R51 / R52 / R72 signals | no variant beats the arms' own exits |
| R243 | S/R + trend lines + absorption / exhaustion + flow / footprint proxies | none passes; breakouts ~ break-even, reversals lose |
| R244 | R52 traded less / cheaper (breadth, gap, hold, debit spread, monthly expiry) | no robust gain; rebuilt R52 lost 2021-24, made money 2025-26 |
| R245 | + gamma (GEX), OI walls, max pain, trend lines as inputs | ranking unchanged |
| **R246** | **enhanced selector: 16 proposers, win + expected-value blend, bagging, one fixed top-5% rule** | **passes its pre-set bar: 2024-26 +Rs 2.21 lakh on 739 trades, 52% won, drawdown Rs 30k, p 0.0012; 2021-22 positive as never-tested years. Paper / forward test only** |
| R247 | stress tests of R246; 7 exit / size / risk candidates | survives x3 costs, other seeds, loss of its biggest proposer; a 1-minute-late fill cuts profit ~40% and fails; no candidate qualifies - R246 stays as it is |
| R248 | R246 without Donchian proposers; 12 small-target exits | no Donchian costs nothing (+Rs 2.36 lakh, 53% won, drawdown 26.7k); target 10% / stop 15% / 30 min passes: 64% won, +Rs 1.65 lakh, drawdown 19.6k - less profit, more fragile to a late fill |
| R249 | Boss chose small targets: the model and rule FROZEN on 10 Dec (Drive `brain_models/r249`, hashes in `results/frozen_manifest.json`); forward test registered (`FORWARD.md`) | **no forward session yet**: the lake ends 13 Nov and the Dhan token has expired. Found: the expiry reading in the inputs is wrong on ~half the sessions from 29 Jul 2026; corrected, R248's 2026 year is +Rs 1.18 lakh against +1.14 lakh as tested (not flattered). Forward sessions take expiry from the exchange calendar |
| **R250** | **Boss, 11 Dec: "Add it to paper, and whenever i click live, it should go live". The AI as the phone can run it: no option-chain inputs (45 of 217 left out), 20 sessions of history** | **passes R248's bar and is the app arm's model (frozen, Drive `brain_models/r250`): 2024-26 at 2x 732 trades, 64.2% won, +Rs 1.76 lakh, drawdown Rs 25.5k, p 0.0003; every year positive but 2021-24 small; a 1-minute-late fill makes +Rs 0.75 lakh with 2024 negative** |

App (11 Dec): the arm "AI picks, small target (R250)" is in the app (CLAUDE.md has its rules): the Kotlin evaluator, indicator
library and inputs are held to the research numbers; its paper trades are kept in its own paper book (never the shared paper
account), on once by this update, logged and undoable; its live copy goes only through the existing live gates, 1 lot, with its
own Trade live switch OFF by default (on takes the PIN). Two independent reviews; watch its CI before installing.

Next:
1. Boss refreshes the Dhan access token (`DHAN_ACCESS_TOKEN` in the cloud environment; it answers 401 DH-901 since 10 Dec), or
   fills the lake with the usual data job (`research/data/lake_fetch.py ... --since 2026-11-14` -> `lake_build.py` ->
   `publish_gdrive.py`). Then, in order: `r249forward.py restore` (new machine only), `sync`, `rebuild`, `run` ->
   `results/forward_ledger.csv` and `results/forward.json`. Reviews at 20 (reported only), 60 and 120 sessions.
   Dry run, 10 Dec: the whole pipeline rebuilt from the lake gives the frozen scores exactly on 3,426 reference proposals;
   0 forward sessions. NSE's participant OI files to 10 Dec are already fetched.
2. Boss's choice, not started: a paper-only arm in the app, off by default.
3. Before the sessions they touch: NSE's 2027 holiday list (`holidays_fwd.csv` + `r249cal.LISTS_ENTERED`, needed from
   30 Dec 2026) and the 2027 Union Budget day (`research/brain/calendar_data/events.csv`, needed from 1 Feb 2027). The
   runner stops, writing nothing, until they are entered.
Limits: no tick order flow / footprint history; no headline archive (`r230news.py` logs headlines forward).
