# R242 pre-registration: Boss's stop / target pairs and the CE + PE pair at R51, R52 and R72 signals (paper research)

*Written 10 Dec 2026 before any number of this study, after R240 / R241. Boss: "What about we use it in r51, r52, r72".
"It" can mean the CE + PE pair or the small stop / target pairs (5-10, 10-15, 5-15, 10-20); both are tested at the three
arms' signal moments.*

## Signals (rebuilt from the written rules on the R230 grids; NOT the app's own walk - no picker, Supertrend, caps or other app filters; stated)
- **R51** Donchian 20 and **R72** breadth Donchian: exactly R233's rebuild (5-minute bars, previous 20 bars; R72 needs 4
  of 5 indices, BANKNIFTY votes only).
- **R52** open outside value: the previous session's TPO value area (research/hunt/h37/sigs.py `profile_levels`: 30-minute
  periods, 0.02% bins, 70%, at least 200 minutes); today's first open above the value-area high and the first 5-minute
  bar's close above it -> CE at 09:20; below the value-area low -> PE; never on the index's own expiry day; five indices.
- One open trade per arm and index. The signal list is fixed by the arm's BASE walk (below), so every variant is priced
  on the same signals.

## Variants at each signal (1 lot a leg, fill at the next minute's open, r220sim fills, dated charges, 1x and 2x)
- **BASE**: the arm's simple own exit - R51 / R72: 1-ITM, -15% stop, +30% target, 30 minutes (as R233); R52: 1-ITM, -30%
  stop, no target, 90 minutes (the frame of its step-lock version without the lock; the app's Solo layer and 09:25
  exit are not rebuilt; stated).
- **ONE** (the arm's one-sided 1-ITM buy with Boss's pairs): stop / target 5 / 10, 10 / 15, 5 / 15, 10 / 20 %, 30 minutes.
- **BOTH** (ATM CE + PE, each leg on its own): the same four pairs, 30 minutes.
24 new cells (3 arms x 8) and 3 baselines; square-off 15:15 / 15:05.

## Judging
A new cell passes only if, at 2x: its net is > 0 in each of 2024, 2025 and 2026 (2023 reported too); it beats the arm's
BASE in each of those years; and its day sign-flip p (2024-26) gives Benjamini-Hochberg q < 0.10 over the 24 cells.
2026 was already read for the rebuilt R51 / R72 by R233 (stated). Reported for every cell: trades, win rate, net by
year at 1x and 2x. A fail is a fail; no re-tuning.
