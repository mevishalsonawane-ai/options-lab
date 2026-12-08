# R211 family E: exits on the app's own R72 trades (1 Dec 2026)

Plan: ../PREREG_E.md (written before any number; its addendum after the first run). Signal source: the index (R72's
breadth Donchian break); only the option is bought. Research only; nothing in the app changes.

## What was tested
- Rows: R202's 2,315 R72 trades, rebuilt by re-running R202's walk and matched trade by trade (und, day, side, strike,
  fill row, net within Rs 1); every column stored per row (R209 E's grouped und / side bug not repeated; tested).
- 4,371 exit rows (E1R 630, E1P 525, E2 648, E3 1,950, E4 513, E5 105) + the walk-forward pick E-WF, each priced at 1x,
  ticks-only 2x and the primary 2x (SLIP2), R207's engine with targets filled only when traded through.
- Scored on T1 / T2 / T3 (1,819 trades) at the primary 2x against the baseline (R186's engine at SLIP2).

## Baseline at 2x (SLIP2), 1 lot
T1 764 trades, 67.0% won, Rs 1,61,377. T2 662, 64.9%, Rs 40,357. T3 393, 63.1%, Rs 1,32,720. Pooled Rs 3,34,454, 65.4%,
max DD Rs 49,299, payoff 0.71 (breakeven win 58.5%). The parity row APPX (the app's exit in R207's engine) is Rs 13,147
under it at 2x (mean gap Rs 231 a trade, 51% within Rs 50): R207's lock is gross, R186's net.

## Results (primary 2x)
- 41 rows meet the goal in every block (46 at ticks-only); every one is a rupee step lock (E3) or the app's shape at 45 min
  (E5). **None has its neighbours meeting the goal; none has drawdown <= the baseline's.** Best sign-flip p 0.0017, best
  within-E BH q 0.30 (cross-family BH can only be higher). No finalist.
- Top goal row by net: lock 1500 / 1000, no target, no stop, 90 min, 1-ITM: Rs 6,37,293 (+Rs 3,02,839), 68.8% won;
  T1 70.6% Rs 3,03,857 / T2 68.9% Rs 1,48,396 / T3 65.1% Rs 1,85,040; max DD Rs 63,155; p 0.016; 311 of 1,819 entries
  were made while it still held the previous same-index trade. Fails neighbours (60 min: T2 win 63.9%; target Rs 3,000:
  T3 net; lock 2000 / 250: T3 win). It sits on the 90-minute edge of the grid.
- Highest win rate that still beats the baseline's net in every block: lock 1000 / 500, no stop, 90 min, 1-ITM: 74.6%
  (T1 76.1% / T2 74.2% / T3 72.3%), Rs 4,42,762, but T3 beats the baseline by only Rs 1,491; p 0.12, max DD Rs 55,161,
  134 overlaps; fails neighbours (60 min, -40% stop, target, lock 1000 / 250 all miss T3's net).
- Named rows: R209-V3 (lock 1000 / 500, -30%, 45 min): meets the goal, 70.3% (72.1 / 68.9 / 69.2%), Rs 3,96,861
  (+Rs 62,407; per block +12,235 / +22,836 / +27,336), p 0.15, max DD Rs 50,637 (baseline 49,299), 71 overlaps, neighbours
  fail (stop 20% and 60 min miss T1's net; lock 1000 / 250 misses T3). R52's (-30%, 1000 / 500, 90 min): 73.9% but T3
  Rs 3,051 under the baseline: fails.
- E-WF (choices on training rows only): fails. T1's pick, made on Nov 2024 - Mar 2025, was a Rs 500 target in 15 min at
  ATM (T1 74.2% won but Rs 1,34,278 under the baseline); T2 / T3 picked lock 2000 / 1000, no stop, 90 min, 2-ITM (T3 win
  61.8% < 63.1%). Pooled Rs 3,56,038, p 0.45.
- Highest net overall (no goal): % targets / trails at 2-ITM, 90 min, e.g. 50% target no stop: Rs 10,23,688 but 54.2%
  won (each block under 60%).
- Diagnostic (after the result): with entries the variant would still be holding dropped (one R72 trade per index at a
  time; not a re-walk), 23 of the 41 goal rows still meet the goal; R209-V3 does (Rs 3,73,816, 70.3%, p 0.26).

## Verdict
Fail as pre-registered: no row meets the goal with its neighbours, drawdown no worse and q <= 0.10. The lock-and-hold
family (rupee step lock, no or wide stop, 45 - 90 min) consistently raises both win rate and net on this window, but its
margins are thin in one block (T2 or T3), it is on the edge of the time grid, it holds past later entries, and this window
was read by R186 - R202 already. At most a shadow-logged comparison.

Files: PREREG_E.md (amendment), r211edata.py, r211esim.py, r211eprice.py, r211esearch.py, r211ediag.py, test_r211e.py
(64 pass), registry.csv, results.json, recipes.json, diag.json. Caches in ~/.cache/iraalgo/r211/E (outside git).
