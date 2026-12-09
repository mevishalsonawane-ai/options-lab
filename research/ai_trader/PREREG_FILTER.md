# R233 pre-registration: the AI's big-move forecast as a filter on R72 and R51 (paper research)

*Written 9 Dec 2026 before any number of this study. Boss: "Try to make at least 2-3 trades daily" / "Use all the study we
have till now". The arms already trade a few times a day; R230's one skill (a move beyond implied, holdout AUC 0.69) may
tell an option buyer when NOT to buy (calm moments, where time decay wins).*

Arms (rebuilt from their written rules on the R230 grids; NOT the app's exact walk, which needs caches not in this
container - stated): continuous 5-minute bars per index (09:15-anchored), Donchian 20 on the previous 20 bars.
- R72 C1 breadth break: close beyond the previous 20 bars' high (low) on at least 4 of the 5 indices on the same bar;
  traded on NIFTY, FINNIFTY, MIDCPNIFTY, SENSEX (BANKNIFTY votes only); 100 bars warm-up.
- R51 raw Donchian 20: close beyond its own previous 20 bars' high (low), all five indices.
- Both: 1-ITM CE (up) / PE (down), nearest expiry, decision at the bar's last minute, fill at the next minute's open,
  -15% stop, +30% target, out after 30 minutes, 15:15 / 15:05 square-off; window 09:20 - 15:10; one open trade per arm
  and index; 1 lot (dated lots); 1x and 2x (r220sim fills, r206sim dated charges).

Filter: take the trade only if R230's `p_big30` at the latest 5-minute grid minute at or before the decision minute
(walk-forward predictions 2023-25, holdout predictions 2026) is at or above the q-th percentile of that model's own
training predictions, q in {0.3, 0.5}. A trade before 09:30 (no grid prediction) is taken. 4 tests (2 arms x 2 q).

Years: 2023, 2024, 2025, 2026 (2026's model scores were read once by R230: stated). No parameter is chosen on results.

Pass bar for a filter (all, 2x): filtered net > unfiltered net in each of 2024, 2025, 2026; filtered net > 0 in each of
them; day sign-flip p < 0.05 on (filtered - unfiltered) day P&L 2024-26; BH q < 0.10 over the 4; random-skip twins
(1,000, the same number skipped each year at random) p < 0.05. A pass would go to the app only as a shadow switch (logs
"would have skipped", off by default). Any fail: reported as a fail, nothing re-tuned.
