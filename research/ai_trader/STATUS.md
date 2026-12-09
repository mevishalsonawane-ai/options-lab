# AI trader (R230): running status

Boss's ask, 9 Dec 2026: make the app's AI understand the market (news, momentum, direction, data, liquidity) and take its
own trades. Paper only (CLAUDE.md). Pre-registration: `PREREG.md` (committed before any result). Report: `REPORT.md`.

| phase | state | note |
|---|---|---|
| 1. Inventory | done | `INVENTORY.md` |
| 2. Feature store | done | 364,809 rows (5 indices x sessions x 5-min grid, Aug 2021 - 13 Nov 2026), 57 features, scramble test clean; `r230data.py`, `r230features.py`, `events_extra.csv` (48 FOMC dates, federalreserve.gov) |
| 3. Market models | done | direction and trending hour: NOT predictable (holdout AUC 0.50-0.51); move beyond implied: predictable and calibrated (holdout big30 AUC 0.687, CI 0.662-0.712); `r230models.py`, `results/models_*.json`; holdout read once |
| 4. Paper agent | done: FAILED | 2x costs: 2024-25 -Rs 1,35,530 (969 trades), 2026 holdout -Rs 41,182 (312 trades); nothing proposed for the app; `r230agent.py`, `r230eval.py` |
| 5. Report to Boss | done | `REPORT.md`; entry `research/experiments/entries/r230-ai-trader.yaml` (rejected) |

Forward-only: `r230news.py poll` logs headlines with seen-at times for a later honest test.
Possible next study (not started, needs its own pre-registration): a non-directional paper trade when p_big is high.
