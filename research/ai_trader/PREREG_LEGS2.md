# R241 pre-registration: a parameter grid for "buy CE and PE together, per-leg exits" (paper research)

*Written 10 Dec 2026 before any number of this study, after R240 (6 cells, all lost). Boss: "Test different parameters
for the same".*

## The grid: 480 cells, every one counted
- per-leg stop: 5, 10, 15, 20, 30% of the leg's fill;
- per-leg target: 10, 20, 30, 50, 100%, or none (the leg runs to the time cap);
- time cap: 15, 30, 60 minutes after the fill, or the square-off (15:15; 15:05 on expiry day);
- strikes: ATM both (straddle), or one strike out of the money each side (strangle);
- breakeven rule: off, or on (once one leg is stopped, the other leg's stop moves up to its own fill from the next minute).
Entry at every 5-minute decision point 09:30 - 14:45 (to 13:30 on expiry day), fill at the next minute's open, 1 lot a
leg, R240's pricing (stop before target inside a minute, the stop sale slips, dated charges per leg), 2x costs for the
grid and 1x for the finalist.

## Judging (so the best of 480 is not just luck)
- Design years 2023 - 2025: each cell's day series (the mean net per pair that day). The finalist is the cell with the
  highest 2023-25 mean net per pair. It must be positive in each of 2023, 2024, 2025, have a day sign-flip p giving
  Benjamini-Hochberg q < 0.10 over all 480 cells, and its grid neighbours (one step in stop, target or cap) must be
  positive too.
- Test year 2026, looked at for the finalist only: must be positive at 2x. (R240 saw 2026 for six of these cells, all
  negative; stated.)
- Reported for the finalist whether it passes or not: 1x and 2x by year, win rate, and slices by time of day (09:30-
  10:30, 10:30-13:00, 13:00-14:45), expiry day or not, index, and AI timing (R230 p_big30 in the top 10%) - slices are
  descriptive, not tests. Also reported: how many of the 480 cells were positive in each year and in all four.
- A fail is a fail; no second grid is run to rescue it.
