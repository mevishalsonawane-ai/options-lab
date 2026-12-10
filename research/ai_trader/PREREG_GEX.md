# R245 pre-registration: gamma exposure, OI walls, max pain and trend lines as inputs to the AI selector (paper research)

*Written 10 Dec 2026 before any number of this study, after R235 - R238. Boss: "Does this all strategies checks trend
lines, support resistance, OI, gamma, delta ... data". Audit: R230 - R238 gave the AI price, volatility, VIX, IV, skew,
PCR, OI change by side, participant OI, S/R levels (R236) and option-volume flow proxies (R234), but NOT gamma exposure,
NOT strike-by-strike OI (walls, max pain) and NOT trend lines (R243 traded them as rules only). Earlier gamma studies
here (R28, R36) used GEX as a single filter and were rejected. This adds the missing inputs to the selector.*

## New inputs (at the decision bar's last minute; nearest-expiry chain, strikes ATM-10..+10; nothing later)
- **Gamma**: Black-Scholes gamma per strike from its own IV (the ATM IV where missing) and the time to expiry;
  dealer-style exposure = gamma x OI x spot^2 / 100, calls positive, puts negative. `gex_net` = (call - put) / (call +
  put) exposure; `gex_size` = total exposure / (spot x total OI); `gex_flip_dist` = (spot - the strike where the
  cumulative net exposure changes sign) / spot, in %; `gex_atm_share` = the share of the exposure within 2 strikes of ATM.
- **OI walls**: `call_wall_dist`, `put_wall_dist` = distance in % from spot to the strike with the largest call OI above
  spot / put OI below spot; `call_wall_share`, `put_wall_share` = that strike's share of its side's OI; `wall_skew` =
  put_wall_dist - call_wall_dist.
- **Max pain**: `maxpain_dist` = (spot - the max-pain strike) / spot, in %.
- **Trend lines** (R243's lines: through the last two confirmed 5-minute swings): `tl_sup_dist`, `tl_res_dist` = distance
  from the close to the rising support line / falling resistance line in ATR (missing when no such line), `tl_sup_slope`,
  `tl_res_slope` in ATR a bar.
14 inputs; the directional ones also enter side-signed.

## Test
R237's selector unchanged (15 proposers, every earlier input, LightGBM with R230's settings, top 20 / 10 / 5% cells, at
most 3 trades a day, walk-forward 2023 - 2026, cell chosen on earlier years) with these inputs added. Pass bar: R235's
(2024, 2025, 2026 each > 0 at 2x; day sign-flip p < 0.05; random-pick twins p < 0.05; Monte Carlo floor chance < 10%; BH
q < 0.10, now over 18 cells with R235 - R238's 15). Reported: the learner's AUC against R235 - R237 and how much the model
uses the new inputs. Prefix / scramble look-ahead tests on every new input. A fail is a fail; no re-tuning.
