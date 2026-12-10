# AI trader: running status (R230 - R246)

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

Next (Boss's choice, nothing started): a paper-only arm for R246 in the app, off by default; or a forward research log.
Limits: no tick order flow / footprint history; no headline archive (`r230news.py` logs headlines forward).
