# R198 pre-registration: why R196 is 15-20% below PR 19, and both arms under one account-wide position

Written 29 Nov 2026, BEFORE any R198 number was computed. Read before writing: R196's code, PREREGs and results (R72 B2x:
895 trades, 62.0%, +Rs 1,83,508, PF 1.32; Liquidity A: 303 trades, 69.6%, +Rs 97,177, PF 1.63), PR 19's commits (its
description is empty; its research harness was never committed). Research only: nothing in `android/**` changes, and
R196's modules are imported unchanged (no edit to them). Owner: Boss (they/them).

**Signal source: the index** for both arms (R72: the five indices' 5-minute bars; Liquidity: the index's 5 / 15 / 30-minute
candles). Option-chain data enters only as context filters (straddle_vs_0920, ATM IV for FK). Only options are bought.

## What PR 19 says about its assumptions

PR 19 has no description. Its code comments say only: "real 1m option prices", "Jul 2024 - Oct 2026 (design Jul 2024 - Dec
2025, holdout Jan - Oct 2026)", "1x" and "2x" slippage, "1-pos Rs 56k" (Liquidity), "multi-slot" (R72), and, for the later
sizing class only (88428d91), "Post-Nov 2024 SEBI regime, Nov 2024 - Oct 2026". It says nothing on the fill minute, the
charges, the slippage model, lot sizes or the exit's time stop. Its arm code buys **1 strike in the money** (R72
`filteredSignals` -> `PassedArms.itmStrike(.., DonchianArm.MONEY = 1)`; Liquidity `ITM_STEPS = 1`), where R196 bought ATM.
So each "PR side" below is a stated reading of what an unpublished harness most likely did, not the author's code.
One clue is used: PR 19's 1x -> 2x cost is Rs 1,431 on 292 Liquidity trades (Rs 4.9 a trade) and Rs 6,526 on the R72 claim,
against R196's Rs 2,360 on 303 (Rs 7.8) and Rs 7,735 on 895: its slippage was smaller than R29's.

## Task A: the gap, one assumption at a time

Base = R196's defaults, rebuilt here with a re-implemented simulator that must equal R196's to the rupee (a test; the trade
counts and nets of R72 B2x and Liquidity A must match R196's saved lists). Window: Jul 2024 - Oct 2026 (PR 19's), 1x.

| switch | R196 (base) | PR side (reading) |
|---|---|---|
| fill | the option's open of the minute after the signal (row t+1), + slippage | the option's close of the signal's last minute (row t), + slippage |
| charges | Costs('app'): today's rates (STT 0.15% on every date) | Costs('dated'): the rates in force on the day |
| slippage | R29 'liq': 5 bps + 1/2/4-tick half-spread by volume; stops 10 bps + 2x ticks | 1 tick a side, no bps, stops 1 tick |
| lot size | the lot in force on the day | today's lot (Nov 2026) on every day |
| time stop (X1) | 60 minutes | none (lock / stop / square-off only) |
| strike | ATM | 1 in the money (PR 19's arm code) |
| period start | 1 Jul 2024 | 1 Jul 2024 (the PR states it): no step; 28 Nov 2024 shown as a sensitivity only |

Reported: (1) each switch alone from the base (one at a time), and (2) a cumulative waterfall in the fixed order fill ->
charges -> slippage -> lot size -> time stop -> strike, each step on top of the last, with its rupee change, against the
gap to PR 19's claim (R72: +Rs 2,11,404, PF 1.48, multi-slot; Liquidity: 292 trades, 68.8%, +Rs 1,20,233, PF 1.90).
Sensitivities shown one at a time only (never in the waterfall): charges none (gross), slippage zero, time stop 30 / 90
minutes, period start 28 Nov 2024. Everything else is R196's (filters, slot rules, X1's -30% stop and +Rs 1,000 / Rs 500
lock, square-offs, the Rs 56k one-position rule of Liquidity A, R72's multi-slot with 3 a day per index).

Which is more realistic is judged on mechanics, not on which is closer to the PR: a fill at a minute's close that the
signal needs to see first cannot be had; today's charges are what a trade pays from now on; a volume-based spread is closer
to a thin option's real book than one tick.

## Task B: one position across the whole account

- **Liquidity lists with the exit minute:** re-run R196's Liquidity A and FK through R196's own `candidates` / `walk` with
  a copy of its `make_sim` that also records the exit row; saved to `~/.cache/iraalgo/r198_gap/liq_trades_<v>_exit.parquet`
  (outside git) with `exit_time`. They must equal R196's lists in every other column (a test).
- **Candidates:** R72: every filtered, filled break (B2x: str + brk + wick; F1: + FK), X1, ATM, R196 defaults; Liquidity:
  every gated signal (A or FK) priced alone (X1, ATM, R196 defaults). Entry minute <= 13:30.
- **Strict rule:** candidates in time order of entry minute; on the same minute Liquidity first (then its HTF-first book
  rank), then R72 (highest break strength first); a candidate is taken only when no trade of either arm is open (its entry
  row must be after the open trade's exit row) and its arm has not traded that day (PR 19's one a day per arm). As sized: a
  candidate whose one lot costs more than its arm's budget (R72 Rs 40k, Liquidity Rs 50k) is skipped and the next one may be
  taken; lots = floor(budget / lot cost), R72 up to 2, Liquidity up to 5; net = 1-lot net x lots (as R196's combine). At 1
  lot: no budget skip.
- **Compared with:** R196's per-arm combine as it is (its saved lists, first trade a day), and a per-arm walk of the same
  candidates without the account rule (so the overlap's own effect is separate from the candidate walk's).
- **Combos:** PR19 = R72 B2x + Liquidity A; PR19+FK = R72 F1 + Liquidity FK. **Periods:** Jul 2024 - Dec 2025, Jan - Oct
  2026, 1 - 13 Nov 2026. **Reported:** trades, win %, net, PF, max drawdown (daily equity), worst month, at 1 lot and as sized.

## Honesty

All of Jul 2024 - Oct 2026 is inside PR 19's own sample, and every switch here is a reading of an unpublished harness: the
waterfall explains a gap, it tests no edge. Only 1 - 13 Nov 2026 (9 sessions) is after it. No gate is passed, no Benjamini-
Hochberg decision is taken, nothing in the app changes. Runs counted: per arm 6 single switches + 5 sensitivities + 5 further
cumulative steps (16), and 2 combos x 3 walks in Task B; all are shown.
