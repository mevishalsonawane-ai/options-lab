# R231 pre-registration: an AI scalp (paper research)

*Written 9 Dec 2026 before any number of this study was computed. Boss, 9 Dec: "create a scalping using the AI, make it
sure that it's profitable, high win rate". No rule can be made sure of in advance; this study tests one honestly.*

Why this design: R230 found direction unpredictable but a move beyond the option market's implied move predictable
(p_big15 holdout AUC 0.713). A scalp that needs no direction is to BUY the ATM straddle (CE + PE, same strike) when the
AI expects a big move in the next 15 minutes, and take a small profit quickly (small targets give high win rates).

- Signal: R230's `p_big15` (LightGBM, walk-forward predictions; holdout predictions) >= the training years' q-th
  percentile, q in {0.8, 0.9}. Signal source: the index state; the straddle is bought by the strike rule (ATM at the
  decision minute, nearest expiry).
- Entry: the next minute's open of both legs (x FB plus half-spread ticks per leg, r220sim). One trade per index at a
  time, at most 5 a day across indices, 09:30 - 14:45, none on the index's expiry day after 13:30.
- Exit: the sum of the two legs' minute closes at or above entry x (1 + t) (target) or at or below entry x (1 - s)
  (stop) -> both legs sold at the next minute's open; else out at the open of the 16th minute after the fill;
  15:15 / 15:05 square-off. t in {3%, 5%, 8%}, s in {10%, 20%}. 12 cells.
- Costs: dated charges per leg (r206sim.net), 1x and 2x; 1 lot per leg (dated lot sizes).
- Walk-forward: 2024's cell is chosen on 2023, 2025's on 2023-24, 2026's on 2023-25 (2x net). 2026 is NOT unseen to
  the project (R230 read its model scores once); it is unseen to this rule's P&L only - stated in every report.
- Pass bar (all, 2x): 2024, 2025 and 2026 each net > 0; win rate >= 60% on the chosen series; day sign-flip p < 0.05;
  BH q < 0.10 among the 12 cells; chosen cell's neighbours positive on 2024-25; Monte Carlo chance of a Rs 50,000
  account touching Rs 25,000 under 10%. Any fail: reported as a fail, nothing goes to the app, no re-tuning.
