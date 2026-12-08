# R224: a 10-point premium stop on the app's strategies (pre-registration)

Written 6 Dec 2026, BEFORE any R224 number with the new stop was computed. Research only: nothing in the app changes.

Boss, 6 Dec 2026: "What if we add a stop loss for the existing strategies we created liquidity, r51, r52, r72", then "Run
the 10 points stop test on all four", choosing the exact rebuild.

## What was done before this file

- The Drive lake (2024 - 13 Nov 2026, five indices) was copied, joined (`r195data.py`) and R186's clean day stores were
  rebuilt (`r186study.py gap-build`: 492 option days from 21 Nov 2024, as R195 recorded).
- R195 `run` was re-run: its `results/r195.json` came out identical to the committed file except the timestamp (R72 APP
  2,315 trades Rs 3,56,892; Liquidity APP 1,296 trades Rs 2,28,558 at 1x).
- R202 `r202trades.py` was re-run: R51 3,014 trades Rs 2,26,092, R72 2,315 Rs 3,56,892, Liquidity 1,296 Rs 2,28,558 (1x),
  the counts every later study cites.
- No trade with the new stop has been priced.

## The strategies (as the app runs them; R202's rules, 1 lot, 20 Nov 2024 - 13 Nov 2026)

- **R51 Donchian 20 (+ Supertrend)** and **R72 Breadth Donchian**: R186's engine, R177 `apply_rule`, the app's walk, 1-ITM,
  the arm's own exits (stop -15% of premium, ladder, 30-minute time stop, square-off), breakeven at +10%, Boss's step lock
  L500 (V5), the R151 picker after the walk.
- **Liquidity 15+5**: the same engine, its own exits (stop -15%), breakeven at +10% or +Rs 1,000 (LBE, V4).
- **R52 (Open outside value)**: tested only if R207's "app exit" baseline can be rebuilt to its published numbers in this
  container (859 trades in T1 - T3 at R207's 2x); otherwise reported as NOT RUN, with the reason. R52's rebuild needs R196's
  option tables and R206's dataset; if it is attempted, its parity is checked before its stop is priced.

These are the app's rules, not R217's research versions (R51 V3, R72 combo, Liquidity K75): those need R199 / R200 learned
datasets built from 2021 - 2023 raw files, several layers deeper. Stated now.

## The new stop (the only change)

- A resting stop on the bought option at **the real entry fill minus P premium points** (the fill the app records,
  slippage included; Boss's Kite-buy rule is "10 premium points under its average").
- It acts only where it is TIGHTER than the arm's own entry stop (-15% of the premium), so it never loosens a stop; where
  P points is looser (premium under 66.7 for P = 10) the arm's own stop stays, and that trade is unchanged.
- It uses R186's existing entry-stop hook (`stop_abs`, Amendment C of R186): a stop order from the fill minute; a minute
  opening below it fills at that open; the sale takes R17's stop slippage (x FST and twice the half-spread ticks). Every
  other exit (breakeven, step lock, ladder, time stop, square-off) is unchanged; the first exit wins; the lock may later
  lift the stop above it.
- The app's walk is re-run with the new exits (an earlier exit frees the arm's slot, so a later signal may be taken), and
  the picker is applied as in R202 (scores do not depend on exits).
- **Variants: P = 10 (primary), and neighbours 5, 15, 20.** 4 x 3 arms = 12 tests (16 with R52). BH across all of them.

## Costs

1x = R202's prices (SLIP1). 2x = R186's SLIP2 (x 1.001 / 0.999 / 0.998, twice the half-spread ticks, lock levels at the same
SLIP), the walked trades re-priced as R209 G did. Primary = 2x. Baseline 2x parity (R214's `r202_r186_s2`): R51 Rs 1,11,318,
R72 Rs 2,72,043, Liquidity Rs 1,43,311.

## Periods and the bar (all at 2x, 1 lot)

P1 20 Nov 2024 - 30 Jun 2025, P2 1 Jul 2025 - 28 Feb 2026, P3 1 Mar - 13 Nov 2026. Nothing is fitted, so walk-forward means
the same fixed rule judged in each period.

A variant PASSES for an arm only if all hold:
1. 2x net at least the baseline's in P1, P2 and P3, and the variant's own 2x net > 0 in each (1x reported beside it);
2. paired day sign-flip p (variant - baseline day P&L) < 0.05, and BH q < 0.10 over all tests;
3. Rs 50,000 ruin (touching Rs 25,000; `robust.mc_days`-style resampling of days, 10,000 paths of the window's length)
   under 10%, and not above the baseline's;
4. its neighbours (P +/- 5) also at least the baseline's total 2x net;
5. the look-ahead test: the stop reads only minutes from the fill on (unit test with a scrambled future and a planted
   leak); survivorship n/a (index options); paper / forward: a pass would go to a shadow switch only.

Reported for every variant: trades, win rate, avg win / loss, net 1x / 2x, by period, worst trade, worst day, worst month,
max drawdown, ruin, how many trades the stop changed and the net effect on those.

Unseen 2021 - 2024: not run (the 2021 - 2024 stores need R198's lake and R211 U's store build); stated now.
