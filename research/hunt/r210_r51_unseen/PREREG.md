# R210: do R209's best R51 leads hold on unseen years (Aug 2021 - Oct 2024)? (pre-registered 1 Dec 2026)

Boss asked (1 Dec 2026): "can we enhance it more?" Searching the Nov 2024 - Nov 2026 window again would only raise the
chance of a lucky fit: 2,394 variants were already tried there (R209). This study instead tests R209's leads, **frozen**,
on years they were never chosen on. This plan was written before any number was computed. Research only: nothing in the
app changes. The eight standard tests apply.

Signal source: each index's own 5-minute Donchian-20 break. Only the option is bought.

## The leads (frozen exactly as R209 found them; R209's registry / recipes give the exact settings)
1. **LOCK+NQ33:** the rupee step lock (+Rs 1,000 gross locks +Rs 500, steps Rs 500), no target, 30 minutes, 1-ITM, plus the
   NIFTY 15-minute return in the trade's direction >= R209's q33 threshold. The threshold is the value R209 fixed, not
   recomputed.
2. **NQ20:** the NIFTY 15-minute-return gate alone, >= R209's q20 threshold, on the app's exit.
3. **B15:** breadth15 >= 4, on the app's exit.
4. **LOCK30:** the step lock alone (30 minutes, 1-ITM, no stop).

## Data and baseline (unseen years)
- R200's R51 raw breaks on Aug 2021 - Oct 2024 (~/.cache/iraalgo/r200/r51_dataset.parquet), walked with the app's taking
  rules as far as the research can express them. Amendment A says exactly how, before any number:
  - one position per side per index;
  - at most 2 per side a day;
  - the Supertrend filter if R186's code can compute it on these years;
  - the R151 picker if its model can score them.
- The app engine (R186) has no stores before Nov 2024. So the baseline here is R51's taking rules with R51's own exit (-15% /
  +30% / 30 minutes, V4 breakeven at +10% and the L500 step lock) on R29's engine, 1-ITM, dated charges and lots, 2x
  primary.
- Each lead is applied to the same walked breaks.
- **Caveat stated now:** R151's picker and V4/V5 were themselves chosen on Apr 2025 - Oct 2026, so they are also unseen
  here.

## Pass bar (per lead, 2x, Aug 2021 - Oct 2024 pooled, and reported by year)
A lead passes if all of these hold:
1. Its net beats the baseline (a paired one-sided day test, p <= 0.05).
2. BH holds across the 4 leads at q <= 0.10.
3. Its win rate is at least the baseline's.
4. Its drawdown is no worse than the baseline's.
5. It beats the baseline in at least 2 of the 3 full years (2022, 2023, 2024).

A lead that passes has real out-of-sample support. Under CLAUDE.md, the next step is still a logged-only shadow switch,
unless Boss makes an owner's exception.

## The eight tests, recorded in the entry
- **costs:** 1x and 2x.
- **walk_forward:** unseen years (this study).
- **monte_carlo:** a losing year, and the Rs 50k floor.
- **permutation:** sign-flip against the baseline, and 200 random-selection twins.
- **overfitting:** the leads are frozen, and BH runs over 4.
- **lookahead:** scramble.
- **survivorship:** n/a.
- **paper_forward:** shadow next.
