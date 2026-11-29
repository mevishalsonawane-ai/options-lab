# R200: overnight search for R72 Breadth Donchian, R51 Donchian 20 and Liquidity 15+5 with learned scores (pre-registered 30 Nov 2026, 03:35 IST)

Boss asked for a deep search overnight, until 08:00 IST, using a neural network, many settings and new ideas, with results
at 08:05 IST. A search over many settings will find something that fits the past by luck. These rules exist so that
whatever is reported in the morning is still honest. Research only: nothing in the app changes.

Signal source: the index for every entry rule. Only the option is bought.

## Data and the locked holdout
- **Datasets:** R199's R72 and Liquidity datasets (Aug 2021 - 13 Nov 2026), plus an R51 Donchian 20 dataset built tonight
  the same way (raw breaks, the same causal features and exit-free labels).
- **The search may use only rows dated up to 31 Dec 2025.**
  - Walk-forward: test years 2023, 2024 and 2025, each trained only on earlier rows, with a 5-trading-day embargo.
- **Locked holdout: 1 Jan - 13 Nov 2026.** It is read once, at about 06:45 IST, only for the finalists chosen by the rule
  below. Nothing is tuned after that read.
- **Caveat stated now:** R199 already scored its three fixed models on 2026. Tonight's ideas are new, but the holdout is
  not virgin for this family. The 1 - 13 Nov 2026 slice and the forward shadow are the only fully unseen data.

## What may be tried (a registry row for every variant)
- Models: logistic, boosted trees, the ResMLP and wider or deeper variants, ensembles, and per-index or per-side models.
- Labels:
  - ret15 / ret30 / ret60 > 0, or > a cost-aware threshold;
  - triple-barrier on the option;
  - MFE / MAE regression;
  - "which exit wins" (exit selection).
- Features: R199's, plus new causal ones built tonight (cross-index lead / lag, intraday regime so far, option-chain
  dynamics). Each new feature must pass a look-ahead scramble test.
- Uses:
  - sizing: 2 lots normally, 1 lot on the weakest third;
  - skip;
  - exit choice per trade (choosing among the app's exits, X4, X1, and fixed holds of 15 / 30 / 60 minutes);
  - entry delay.
- Exits for money: the app's exits are primary. Others are allowed but must be named.
- Every variant run, failed or not, is one row in `registry.csv`, with its walk-forward numbers. Nothing is deleted.

## Scoring during the search (2023 - 2025 walk-forward only)
- Per variant: pooled out-of-sample AUC (where a classifier), and money at 2x cost against the matching baseline (every
  candidate at the same average lots, under the same exit). Report net, PF, max DD and day-level t, per year.
- Benjamini-Hochberg is applied across **all** registry rows of the arm at the end of the night, not only the good ones.

## Finalists (fixed now)
At most 3 per arm, chosen at the cut-off (about 06:30 IST) by:
1. BH q <= 0.10 within the arm's registry;
2. beating its baseline in all three walk-forward years;
3. drawdown no worse than the baseline;
4. ranked by the pooled day-level t.

An arm with no variant meeting 1 - 3 has no finalist. That is the result, and it is reported.

## Holdout pass bar (read once)
On 1 Jan - 13 Nov 2026 a finalist passes if:
- it beats its baseline at 2x cost under its named exit;
- the day-level t is >= 2.0;
- its drawdown is no worse than the baseline's.

A pass would only lead to a logged-only shadow switch, off by default, if Boss chooses one. A pass under any exit other
than the app's would first need that exit adopted through its own study.

## Compute
4 CPU cores are shared. Each agent uses at most one core-heavy job at a time.

## Amendment D (R51 data, 30 Nov 2026 ~03:50 IST, written before the R51 dataset was built; no R51 label or result seen)

- **R51's rule, from the app (`android/engine/.../orb/DonchianArm.kt`, R44-donchian20-RT):** on the index's own 5-minute bars
  (09:15-anchored, one continuous series across sessions), a close above the highest high of the previous 20 bars is a call
  break, a close below the lowest low of the previous 20 bars a put break. Entries 09:20 - 15:10 (the bar's close), never on
  that index's own expiry day. No breadth vote. The app buys the 1-ITM option, 1 lot, -15% / +30% / 30 minutes (now V4 / V5
  and the R151 picker on top).
- **Indices: all five** (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX), the app's `DonchianArm.UNDERLYINGS`.
- **Candidates are the raw breaks:** every 5-minute bar that breaks (r72rules.Panel's per-index `up` / `dn` flags, which are
  R44's `donchian` on r196rules.bars5), with its entry row 5 - 355, on a day that is not the index's expiry day (R29 option
  table's expiry set). There is no walk: no one-position-a-side rule, no 2-a-side cap, no Supertrend, no R151 picker. A break
  on consecutive bars is a row each. A candidate with no tradable option minute is logged and dropped.
- **The span and eras are R199's:** 1 Aug 2021 - 31 Dec 2023 (R198's lake; BANKNIFTY's option tables from R199's
  `liq/seg_a`, built from the Drive files), 1 Jan - 30 Jun 2024 (R199's `liq/seg_b` tables, all five indices), 1 Jul 2024 -
  13 Nov 2026 (R196's tables, `~/.cache/iraalgo/r186ext_nov/lake_joined`). The index series is one continuous series over
  both lakes.
- **Labels and features are R199's R72 ones** (r72data.labels / row_features, imported): ATM at the signal minute as the
  primary strike, 1-ITM (the app's strike) as `_itm1`; next minute's open at 2x half-spread, dated charges, 1 lot at the dated
  lot size; ret15 / 30 / 60, mfe60, mae60, y = ret30 > 0; references X1, X4 and the app's exit (R198's APP engine, arm R51, its
  V5 step lock L500, from 20 Nov 2024). `f_breadth5` / `f_breadth15` = how many of the five indices made a same-way Donchian
  break in this bar / the day's last three bars (the break itself counts). `f_brk_atr`, `f_wick`, `f_body` as R72.
- **2026 rows are built** (for the holdout agent) but the search loader drops every day >= 1 Jan 2026 (pytest guard).
- No other part of the plan changes.
