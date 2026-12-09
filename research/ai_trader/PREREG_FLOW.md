# R234 pre-registration: delta, absorption and exhaustion as inputs to the AI (paper research)

*Written 9 Dec 2026 before any number of this study. Boss: "Use delta study, and absorption and exhaustion to the study".
Earlier: R77 (absorption proxy as a strategy) rejected; R181 C1 / C2 (absorption at VAL, exhaustion at VAH) and OF1 /
R86B footprints; R228 found tick delta moves with price but does not lead it (20 recorded days). True order flow history
is not available for 2021-26 (the index has no volume; expired futures minutes are not in the lake), so this uses the
option chain's 1-minute volume as the proxy (R77 measured its rank correlation with futures volume at only 0.18-0.38).*

## New inputs (as of the decision minute; option minutes ATM-2..+2, both sides, nearest expiry)
- **Delta proxy** (tick rule on minute bars): each contract-minute's volume signed by its close vs the previous close;
  bullish flow = calls bought + puts sold = signed CE volume - signed PE volume. `of_delta5`, `of_delta15`, `of_delta30`:
  the sum over the last 5 / 15 / 30 minutes divided by the total option volume over the same window (-1..+1);
  `of_cvd_day`: the same since the open.
- **Absorption**: heavy volume that does not move the index. `of_vol_z5`: option volume over the last 5 minutes over its
  mean 5-minute volume so far today; `of_absorb5`: `of_vol_z5` divided by (the index's 5-minute range / its mean 5-minute
  range so far today); `of_absorb_lo` / `of_absorb_hi`: `of_absorb5` where the index is in the bottom / top 20% of
  today's range so far (else 0) - absorption at lows reads bullish, at highs bearish.
- **Exhaustion**: a move that runs while its flow fades. `of_exh15`: the sign of the 15-minute index return times
  (`of_delta15` - `of_delta30`) (negative: flow fading against the move); `of_climax`: the 5-minute option volume over
  its day maximum so far, when the index made a new day high or low in the last 5 minutes (else 0).

## Test
R230's models, settings, splits and baselines unchanged, re-fit with these 9 inputs added (walk-forward 2023, 2024, 2025
and 2026 with models trained to 23 Dec 2025; 2026 was read once by R230 - stated, so it is not a clean holdout here).
Labels: `y_dir15`, `y_dir30`, `y_dir60`, `y_big30`.

Pass bar for "order flow makes the AI read direction": for `y_dir15` or `y_dir30`, Brier skill > 0 against both
baselines in every year 2023-2026, AND better Brier than R230's own model in every year, AND the 2026 AUC's 95% day-block
interval above 0.5. Only if direction passes is the R230 agent re-run (pre-registered there, unchanged). For `y_big30`:
better Brier than R230 in every year is reported as an improvement, nothing more. Any fail: reported, no re-tuning.
Look-ahead: the scramble test extended to every new input.
