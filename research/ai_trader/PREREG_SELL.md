# R232 pre-registration: AI-timed hedged straddle SALE (iron fly), paper research

*Written 9 Dec 2026 before any number of this study. Boss: "Make it more smart". R230's only skill is forecasting a move
beyond the option market's implied move (holdout AUC 0.66-0.71); the base rate is ~10%, so most of the time the index
moves LESS than option prices imply. A seller earns that gap; R222 sold without timing and nothing passed. This tests
whether the AI's calm-moment timing turns the same structure into a profit.*

- Signal: R230 `p_big60` (LightGBM; walk-forward predictions, holdout predictions) <= the training years' q-th
  percentile of its own training predictions, q in {0.1, 0.2}. Entries 09:30 - 13:30 only, none on the index's expiry
  day (R222's worst tails), one per index per day, at most 3 a day. Signal source: the index state; strikes by rule.
- Structure: sell the ATM CE and PE (the decision minute's ATM), buy the CE and PE 4 strikes out (wings), 1 lot each,
  nearest expiry. Fills: next minute's open per leg (sell x FS, buy x FB, half-spread ticks per leg), dated charges per leg.
- Exit (checked on minute closes, all four legs closed at the next minute's open): profit >= k x credit (k in {0.3,
  0.5}), loss >= L x credit (L in {0.5, 1.0}), else 15:15. 8 cells.
- Walk-forward cell choice (2x net): 2024 on 2023, 2025 on 2023-24, 2026 on 2023-25. 2026 is unseen to this rule's P&L
  only (R230 read its model scores once).
- Pass bar (all, 2x): 2024, 2025, 2026 each > 0; day sign-flip p < 0.05; BH q < 0.10 among 8 cells; Monte Carlo chance
  of a Rs 50,000 account touching Rs 25,000 under 10% (stated: an iron fly needs ~Rs 1.5 lakh margin, R222). Any fail is
  reported as a fail; nothing goes to the app; no re-tuning.
