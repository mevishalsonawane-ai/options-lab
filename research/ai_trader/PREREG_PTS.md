# R239 pre-registration: the network's picks as a 5-10 point option scalp (paper research)

*Written 9 Dec 2026 before any number of this study, after R238. Boss: "Can you check 5-10 points options buying /
scalping strategy from the network".*

- Picks: R238's scores, unchanged (no re-training): **NN** (the deep network) and **ENS** (network + LightGBM), on the
  same 15-proposer pool; a proposal is taken when its score is in the top 10% of the model's training scores, one open
  trade per index, at most 3 a day (R235's agent). The scores were trained on the -15% / +30% / 30-minute outcome, so
  here they act as "which proposal is likeliest to go the right way"; stated.
- The scalp: buy the 1-ITM option at the next minute's open; target +T premium points, stop -S premium points on the
  fill, (T, S) in {(5, 5), (5, 10), (10, 5), (10, 10)}; out after 15 minutes; 15:15 / 15:05 square-off. Points are on
  the option's premium for every index (as Boss's 10-point rule for his own Kite buys); results are also shown per index
  because 10 points is a different size on NIFTY, BANKNIFTY and SENSEX. The stop is checked before the target inside a
  minute; the target fills at its level, the stop with slippage (r220sim); dated charges (r206sim); 1 lot; 1x and 2x.
- 8 cells (2 scorers x 4 exits). Walk-forward choice of the exit per scorer: 2024 on 2023, 2025 on 2023-24, 2026 on
  2023-25 (2x net).
- Pass bar (per scorer, 2x): 2024, 2025, 2026 each net > 0; day sign-flip p < 0.05; BH q < 0.10 over the 8 cells;
  random-pick twins p < 0.05 (the same number of trades each day from that day's proposals, the same exit); Monte Carlo
  chance of a Rs 50,000 account touching Rs 25,000 under 10%. Reported: win rate, trades a day, per-index nets, and the
  same exits on ALL proposals (no AI) as the baseline. A fail is a fail; nothing is re-tuned.
