# R240 pre-registration: buy CE and PE together, each leg with its own stop and target (paper research)

*Written 10 Dec 2026 before any number of this study. Boss: "What if we buy both put and call together, and one with stop
loss of like 10% and second one with stop loss of 10% and go for 20%, something like that? Can you test". R231 tested a
straddle with ONE combined target and stop (failed: 19-34% wins). This is different: each leg is managed on its own, so
the losing side is cut at its stop while the winning side runs to its target.*

- Structure: buy the ATM CE and the ATM PE (same strike, the decision minute's ATM, nearest expiry), 1 lot each, at the
  next minute's open. Each leg: stop -s% of its own fill, target +t% of its own fill, (s, t) in {(10, 20), (10, 30),
  (15, 30)}. Whatever is still open is sold at the time cap: 30 minutes after the fill, or the 15:15 square-off
  (15:05 on expiry day). 6 cells (3 exits x 2 caps). Stop checked before target inside a minute; the stop sale slips,
  the target fills at its level (r220sim); dated charges per leg (r206sim); 1x and 2x.
- When: two timings, reported side by side.
  - **AI**: R230's `p_big30` (walk-forward predictions 2023-25, holdout predictions 2026) at or above the 90th
    percentile of the model's training predictions - "a move bigger than option prices imply is likely". One open pair
    per index, at most 3 a day, 09:30 - 14:45, none on the index's expiry day after 13:30.
  - **ANY**: every 5-minute decision point (no AI), as the average per pair: what the idea does by itself.
- Walk-forward cell choice for the AI timing (2x net): 2024 on 2023, 2025 on 2023-24, 2026 on 2023-25. 2026's model
  scores were read once by R230 (stated).
- Pass bar (AI timing, 2x): 2024, 2025, 2026 each net > 0; day sign-flip p < 0.05; BH q < 0.10 over the 6 cells;
  random-time twins p < 0.05 (the same number of pairs each day at random decision points, the same exit); Monte Carlo
  chance of a Rs 50,000 account touching Rs 25,000 under 10%. Reported: win rate of the pair, how often each outcome
  happens (both stopped / one stopped and one at target / others), per-index nets. A fail is a fail; no re-tuning.
- Signal source: the index state (the AI timing); the legs are bought by the strike rule.
