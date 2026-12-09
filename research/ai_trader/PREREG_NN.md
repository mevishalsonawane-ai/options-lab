# R238 pre-registration: a deep network over 1-minute sequences + all inputs, as the trade selector (paper research)

*Written 9 Dec 2026 before any number of this study, after R235-R237. Boss: "create a neural network with multiple max
layers of the data + indicator + prices + OI + AI multiple trading data, 1-min data from [the Drive lake] and all things
we could add, and find a best path to make a best AI based trading system with best profit and win rate". The linked
folder is the lake already used (IraAlgo-data-lake). Earlier networks here (R41, R123's N1, R136, R145) found direction a
coin flip; R235-R237's tree model ranks strategy proposals a little (AUC 0.53-0.54) and beats random picks, but fails the
profit bar. This tests whether a deep sequence network does better at the same job, alone or together with the trees.*

## The network (fixed before any result)
- Sequence branch: the last 120 one-minute steps up to the decision minute (same session; earlier minutes padded and
  masked), 14 channels: the five indices' 1-minute returns, the traded index's range, India VIX change, ATM IV change,
  straddle / spot change, option flow (signed volume / volume), option volume against its running mean, call and put OI
  changes, the mask. A temporal convolution network: 6 residual blocks of 48 channels, kernel 3, dilations 1-32
  (receptive field 127 minutes), dropout 0.1; the last step and the mean are kept.
- Table branch: every input of R237 (market state, order-flow proxies, zones / pivots / volume, the 55 library
  indicators, side-signed copies, confluence), standardised on the training years: 256 -> 128 units, dropout 0.2; the
  proposer and the index as learned embeddings.
- Fusion: 128 -> 64 units, two heads: P(the proposal's 2x net > 0) and its net (Huber). 16 layers in all.
- Training: AdamW 1e-3, weight decay 1e-4, batch 512, at most 8 epochs, early stop on the last 10% of the training
  sessions (patience 2), 2 seeds averaged. Walk-forward exactly as R235: each test year 2023, 2024, 2025, 2026 is scored
  by networks trained on every earlier session (5-session embargo).

## Variants and test
Same proposals (R236's 15 proposers, 216,708), pricing, agent (top 20 / 10 / 5% of training scores, one trade per index,
max 3 a day) and walk-forward cell choice as R235. Two variants: **NN** (the network's score) and **ENS** (the mean of
the network's and R236's LightGBM probabilities). 6 cells; BH over 15 with R235-R237's 9.
Pass bar (each variant, 2x): 2024, 2025, 2026 each net > 0; day sign-flip p < 0.05; random-pick twins p < 0.05; BH
q < 0.10; Monte Carlo chance of a Rs 50,000 account touching Rs 25,000 under 10%. Reported beside it: AUC against R235-
R237, win rate, trades a day. A fail is a fail; the architecture and training are not changed after results.
Look-ahead: the sequence window is scramble-tested (no minute after the decision), the table inputs already are.
