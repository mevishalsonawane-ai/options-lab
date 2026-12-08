# R213 family U: Liquidity 15+5 and three frozen rules on unseen 2021 - 2024: FAIL (1 Dec 2026)

Plan: `../PREREG_U.md` (written before any number). Signal source: the index (each book's sweep / reclaim on its 15-, 30- or
5-minute index bars); only the 1-ITM option is bought. Research only: nothing in the app changes.

## Baseline: Liquidity 15+5 as the app runs it, 2 Aug 2021 - 19 Nov 2024
R202's chain line for line (R101 units, R186 engine, own exits + V4 breakeven at +10% + V5 breakeven at +Rs 1,000 a lot,
BANKNIFTY 15+5 / FINNIFTY 30+5 / MIDCPNIFTY 15+5, expiry days skipped, 1-ITM, 1 lot, dated lots and charges). 2x = R186
SLIP2 with the breakeven levels also at SLIP2 (R212's method), same walked trades.

Parity (seen window 20 Nov 2024 - 31 Mar 2025, same code on R211 U's parity stores): 224 / 224 trades match R202 to the
paisa at 1x (Rs 31,314) and R212's levels-at-SLIP2 2x (Rs 18,963). The re-walk path with no gate gives the same 224 trades.
The lock child engine reproduces R209 C's own nets of the R51-V3 recipe on 3,014 R51 trades (1x and 2x, max diff 0).

| year (2x) | trades | win | net | max DD | worst month | PF | payoff / BE win |
|---|---|---|---|---|---|---|---|
| 2021 (Aug - Dec) | 76 | 40.8% | -Rs 20,563 | 24,428 | Dec -6,939 | 0.43 | 0.63 / 61.3% |
| 2022 | 272 | 40.4% | +Rs 6,744 | 14,117 | Apr -10,672 | 1.06 | 1.57 / 39.0% |
| 2023 | 388 | 42.3% | -Rs 12,770 | 34,142 | Jul -8,242 | 0.89 | 1.21 / 45.2% |
| 2024 (to 19 Nov) | 492 | 45.5% | +Rs 50,537 | 21,934 | Nov -9,123 | 1.32 | 1.58 / 38.8% |
| pooled | 1,228 | 43.1% | +Rs 23,949 | 47,764 | Apr 2022 -10,672 | 1.06 | day t 0.36 |

1x pooled: 1,228 / 43.5% / +Rs 37,928 (DD 42,335). By index (2x): BANKNIFTY 582 / 43.8% / -Rs 2,690; FINNIFTY 407 / 39.1% /
-Rs 9,731; MIDCPNIFTY 239 / 48.1% / +Rs 36,370 (all of it 2024: 160 / 53.1% / +Rs 43,470). Monte Carlo (Rs 50k start):
P(final <= 0) 38%, P(touch Rs 25k floor) 58%. So the app's Liquidity is roughly flat on years it was never built on
(+Rs 24k over 3.3 years, carried by 2024), against Rs 1.43 lakh at 2x on Nov 2024 - Nov 2026.

Data gaps (counted, never filled): BANKNIFTY / FINNIFTY index from 4 Aug 2021; FINNIFTY 2021 options thin (35 of 45
signals no fill), FINNIFTY 2022 34 of 138 no fill; MIDCPNIFTY index from 31 Jan 2022 but options on 44 of 228 days in 2022
(all 31 signals no fill) and 182 of 245 days in 2023 (28 of 107 no fill); expiry days (weekly then on all three) skipped by
the arm's rule; 75 candidates (47 trades) took the nearest listed 1-ITM strike (FINNIFTY / MIDCPNIFTY's wider old strike gap).

## Frozen rules (read once each; BH over 3; 2x)
| rule | trades | win | net | vs base (p) | q | goal years (2022/23/24) | DD |
|---|---|---|---|---|---|---|---|
| U-a R51-V3 exit (-30%, lock 1000/500, 45 min) | 1,228 | 50.7% | -Rs 34,327 | -58k (0.84) | 0.84 | no / no / no | 65,654 |
| U-b R72 combo exit (lock 1500/1000, no stop, 90 min) | 1,228 | 49.9% | +Rs 26,111 | +2k (0.49) | 0.77 | yes / no (46.1% win) / no (net) | 53,545 |
| U-c R195 wick >= 0.35 skipped (re-walk, the app's live skip) | 1,042 | 43.7% | +Rs 23,657 | -0.3k (0.51) | 0.77 | no / no / no | 47,114 |

- U-a per year: -8.5k / -13.8k / -13.1k / +1.0k. It lifts the win rate ~8 points and loses money in every full year.
- U-b per year: -32.6k / +8.9k / +31.0k / +18.8k: +6.8 points of win rate for the same net, but a worse 2021, a worse
  drawdown (Rs 53.5k vs 47.8k), and 2024 Rs 31.7k below the baseline. Not a pass; the "win rate up, net kept" row, flagged.
- U-c: 210 candidates skipped (186 trades; no place was re-filled, so re-walk = removal here). Random-skip twins (200, seed
  213): real Rs 23,657 vs twin mean Rs 20,868, p 0.47; win 43.7% vs 43.2%, p 0.23. Its effect is chance.
- U-d R200's finalist: NOT priced. It trained on R199's 2021 - 2025 Liquidity rows and was chosen on its 2023 / 2024 / 2025
  folds, so these years are not unseen for it.

Verdict: no rule holds (goal in every full year and q <= 0.10). Each FAILS as read. Liquidity 15+5 itself is near zero on
2021 - 2024 at 2x (43% win), so its Nov 2024 - Nov 2026 record should not be taken as a stable edge.

## For family C: pricing a later frozen rule on these years
`U/u_price.py: price_rule(spec, window="unseen")` (`window="parity"` for a dry run on the seen 20 Nov 2024 - Mar 2025 window):
- `id` unique (the ledger `results/reads.json` refuses a second unseen read of the same id);
- `exit`: `"app"`, `{"recipe_id": "<R209 E id>"}` or `{"recipe": r209esim shape}` (money 1 only; it replaces every
  Liquidity exit; priced in two child processes, 1x and SLIP2 / tk 2);
- `keep`: None, `{"column", "op", "thr", "nan"}` or `{"file": parquet, "column": "keep"}` (keys und, day, er_sig, side for a
  trade gate; und, day, er, side, book for a re-walk gate; absent rows are taken);
- `rewalk`: True = the gate acts on candidates before the walk (Liquidity's own live skip; exit "app" only).
Returns `trades` (the rule's 1-lot trades with net1 / net2), `keep`, `n_dropped`. Then `u_study.report(trades, base)` with
`base = u_price.trades("unseen")` gives the per-year 1x / 2x table, paired day test, goal, Monte Carlo and by-index; for a
re-walk gate `u_study.drop_twins(u_price.cands("unseen"), n_dropped, "unseen")` gives the random-skip twins. Prices 1 lot
only (k-lot whole-lot pricing would need the stores; not built here).

Run: `u_env.py link`; `u_run.py parity`; `u_price.py lockparity`; `u_study.py check`; `u_study.py flag`;
`u_run.py unseen`; `u_study.py run`. Tests: `python3 -m pytest research/hunt/r213_liq_enhance/U/test_u.py -q` (16 pass).
Files: `U/results/results.json`, `U/results/registry.csv`, `reads.json`, parity jsons; caches `~/.cache/iraalgo/r213/U/`.
