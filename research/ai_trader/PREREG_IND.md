# R236 pre-registration: three public indicators fed to the R235 selector (paper research)

*Written 9 Dec 2026 before any number of this study, after R235's results. Boss sent
github.com/razorbladekisses/Tradingview-Indicators: "use all the indicator, and feed this to ai". The repository holds
three Pine v5 indicators (licence CC BY-NC 4.0: non-commercial, attribution). Their LOGIC is re-implemented here in our
own code from their inputs and descriptions; no Pine code is copied; attribution: razorbladekisses / Alerio.*

## The three indicators, as built here (index 5-minute bars; every value at a bar uses bars up to it only)
- **Institutional Supply & Demand Zones** (default scale 1.8), on 30-minute candles: a red candle after a green or
  neutral one whose body is at least 1.8x the previous body makes a SUPPLY zone from the previous candle's open up to the
  higher of the two highs; the mirror makes a DEMAND zone down to the lower of the two lows. Known at the candle's close;
  removed once a 5-minute bar trades through its far side (or after 10 sessions). Inputs: `sd_dem_dist`, `sd_sup_dist`
  (distance from the close to the nearest demand zone's top below / supply zone's bottom above, in ATR), `sd_in_dem`,
  `sd_in_sup`. Proposer **SDZ**: a bar dips into a demand zone and closes back above its top (the previous close was
  above it) -> CE; mirror at a supply zone -> PE.
- **Reversal Pivot Points** (left 3, right 2), on 15-minute candles: an unbroken pivot high / low is a liquidity level,
  known 2 candles after it forms, removed once a 5-minute bar trades through it. Inputs: `pv_res_dist`, `pv_sup_dist`
  (ATR distance to the nearest unbroken pivot high above / low below). Proposers **PIVBRK** (a close through the nearest
  pivot high -> CE; low -> PE) and **PIVREJ** (a bar trades through the pivot high but closes back under it -> PE;
  mirror -> CE).
- **Abnormal Volume Scanner** (3 candles, multiplier 0.4): the index has no volume, so the option chain's volume
  (ATM-2..+2, both sides; R234's proxy) per 5-minute bar is used - stated. Inputs: `av_ratio` (volume over its 3-bar
  mean), `av_spike` (> 1.4x), `av_loss` (< 0.6x), `av_inc_run`, `av_dec_run` (bars of rising / falling volume in a row).

## Test
R235 unchanged (same learner settings, pricing, agent, 3 cells, walk-forward) with the 11 inputs and 3 proposers added:
15 proposers. Pass bar: R235's own (2024, 2025, 2026 each > 0 at 2x; day sign-flip p < 0.05; random-pick twins p < 0.05;
Monte Carlo floor chance < 10%; BH q < 0.10 - now over 6 cells, R235's 3 and these 3). Also reported: whether it beats
R235 (its chosen series' 2x net and the learner's AUC, year by year) and each new proposer's own record. A fail is
reported as a fail; nothing is re-tuned.
