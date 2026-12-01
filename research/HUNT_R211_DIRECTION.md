# R211: can we tell which way NIFTY, BANKNIFTY and SENSEX will go in the next 30 minutes, well enough to choose calls or puts?

Written 1 Dec 2026 for Boss's request: "one more deep research for the direction finding with all the knowledge we have
and all the required parameters and intraday information we could fetch, use whole internet, data from drive, and every
knowledge you could fetch". Research only: nothing in the app changes. Research, not financial advice.

- Pre-registered in `research/hunt/r211_direction/PREREG.md` (commit `873f78e`, before any outcome), with Amendments A
  (data facts found while building, before any fit) and B (a pooling layer in the sequence network, for speed, before any
  fit).
- The walk-forward results and the model choice were committed (`66b6846`) **before** the holdout was read. The holdout
  was read once (`results/HOLDOUT_READ`, 1 Dec 2026 13:58).
- What the internet says: `research/hunt/r211_direction/LITERATURE.md`.
- Code: `r211cfg.py`, `r211lib.py`, `r211data.py` (the data layers), `r211nets.py` (the networks), `r211study.py`,
  `r211report.py`. Tests: `test_r211.py` (28, including the look-ahead guard).
- Every table: `research/hunt/r211_direction/results/report.md`. Entries: `research/experiments/entries/r211-*.yaml` (13).
- Signal source of every model and rule: **the underlying** (index, its stocks, VIX, foreign markets). Option-chain data
  (OI, PCR, IV, skew, dealer gamma) is used only as context. The money test buys the option.

## Verdict for Boss

**No. Even with every input we could get and a deep neural network, the next 30 minutes' direction is only a little
better than a coin flip, and it does not pay an option buyer. 0 of 13 tests passed. Nothing goes to paper or live.**

1. **The best models are right about 51-52% of the time on all decisions, and about 52-53% on their most confident
   20%,** on the months they had never seen (1 Apr - 13 Nov 2026, 32,791 decisions).
   - The bar was 55% on the most confident 20%, and AUC 0.53 (0.50 = coin flip).
   - The best holdout AUC was 0.520 (the sequence network); the 6-layer deep network 0.515; the simple logistic model 0.513.
2. **The deep networks did not beat the simple model in any way that matters.**
   - In the walk-forward (2023-2026, 170,110 decisions) the simple logistic model was the best (AUC 0.528). The deep
     network got 0.525, the sequence network 0.522, the tree model 0.513.
   - On the holdout the sequence network came first (0.520), but its edge over the plain baseline (+0.011) is too small
     to matter for money, and on the fresh 6 weeks (6 Oct - 13 Nov) its AUC was 0.482, below a coin flip.
3. **More inputs did not help.** Stock breadth and order flow, dealer gamma (GEX), momentum shape and FII / client
   positioning each added nothing (tree AUC 0.511-0.519 against 0.518 for the basic inputs), and all of them together
   made it worse (0.513).
4. **Being right is not enough to make money with options.** The money test bought the ATM option on the model's most
   confident 2% of calls and sold it 30 minutes later, with real fills and charges, 1 lot:
   - Walk-forward: right about the direction **57.8%** of the time, yet only 41% of trades made money: **−₹40,058** on
     2,270 trades, positive in 6 of 13 quarters.
   - Holdout: right **59.9%**, 177 trades, **+₹8,629** (Apr - early Oct +₹16,002 on 141 trades; the fresh 6 weeks
     −₹7,373 on 36). Too small and too mixed to trust.
   - Trading more of its calls lost more: top 5% −₹2.43 lakh, top 10% −₹4.56 lakh, top 20% −₹7.35 lakh (walk-forward).
   - Why: the spread, the charges and the option's time value take more than a 30-minute move pays. The research says
     an ATM buyer needs about 57-61% right just to break even, and the model reaches that only on a handful of calls.
5. **All 8 rules from the published research failed, in both periods, and every one lost money as an option trade.**

| rule (from the literature) | design: right, net | holdout: right, net |
|---|---|---|
| H1a late-day momentum (the day's move at 14:39 continues) | 52.5%, −₹3.07 lakh (2,801 trades) | 48.5%, −₹87,367 (462) |
| H1b momentum when dealers are short gamma, reversal when long | 49.0%, −₹2.45 lakh (2,574) | 50.6%, −₹91,979 (462) |
| H2 expiry-day afternoon reverses the morning | 40.4%, −₹3.11 lakh (555) | 52.1%, −₹5,948 (73) |
| H3 strong buying imbalance in the stocks | 48.9%, −₹12.4 lakh (11,788) | 49.8%, −₹2.88 lakh (2,602) |
| H4 the leading stocks moved first | 51.5%, −₹7.01 lakh (10,715) | 52.2%, −₹62,229 (1,819) |
| H5 FII futures positioning against the gap | 50.8%, −₹1.45 lakh (1,258) | 50.2%, −₹29,786 (229) |
| H6a US futures (ES) overnight move | 48.8%, −₹10.5 lakh (7,187) | 51.4%, −₹5,866 (2,637) |
| H6b Hang Seng's morning move | 51.0%, −₹5.66 lakh (9,486) | 50.4%, −₹1.78 lakh (2,622) |

   - One curiosity, not tested and not a finding: on expiry days in 2022 - Mar 2026 the afternoon went the **same** way as
     the morning about 60% of the time (555 days), the opposite of H2. On the holdout it did not hold (47.9%, 73 days).
6. **Multiple testing:** with all 4,935 ideas tested so far in this project counted (Benjamini-Hochberg), every R211 test
   has q = 1.0.

## What was tried (so Boss knows nothing was left out)

- **Data (Drive lake + outside, exact coverage in `results/coverage.json`):** 1,262 trading days, 1 Oct 2021 - 13 Nov 2026,
  every minute of NIFTY, BANKNIFTY, SENSEX, FINNIFTY, MIDCPNIFTY, BANKEX and India VIX; 59 stocks (NIFTY's heavyweights and
  the banks) every minute; the nearest-expiry option chain every minute (SENSEX from 15 May 2023); NSE participant open
  interest (FII / client / pro), bhavcopies and expiries; NSDL FPI flows; Yahoo hourly bars for US futures, Nikkei,
  Hang Seng, dollar-rupee, Brent and the dollar index (from Dec 2023 / Jul 2024).
- **Decisions:** every 5 minutes from 09:20 to 15:10, on all three indices. Each uses only what was known one minute
  earlier (checked by the look-ahead guard test).
- **90 inputs** in 5 groups (plus which index it is), plus the last 120 minutes as a sequence (18 channels) for the sequence network.
- **5 models:** two logistic regressions, gradient-boosted trees, a 6-layer deep network (512-512-256-256-128-64), and a
  convolution + GRU sequence network; each refitted as time moves on (walk-forward: train on the past, test on the next
  quarter or half-year), the networks averaged over 3 seeds.
- **8 rules** from the research papers (`LITERATURE.md`).
- **Gates:** holdout AUC ≥ 0.53, most confident 20% right ≥ 55% (≥ 53% on the fresh weeks), better than the simple
  baseline, steady across quarters; the option trade must make money in the design and both holdout parts and beat
  random sides.

## What is saved (Boss: "save the neuro network in local, for future reference")

- **The trained networks, in the repo:** `research/hunt/r211_direction/models/` (the deep and sequence networks, 3 seeds
  each, float16, 4.4 MB, plus the two logistic models and how to load them, in `models/README.md`).
- **On Drive:** the same files in `gdrive:IraAlgo-data-lake/brain_models/r211/final/`, and every walk-forward fold model
  plus the tree model in `.../brain_models/r211/walk_forward/`.
- **The data in layers, on Drive** (`gdrive:IraAlgo-data-lake/derived/r211/`, see its `README.txt` and `MANIFEST.json`):
  - L1: clean minutes (indices, stocks, option chain), daily files, expiries, foreign bars;
  - L2: the inputs at every minute, per index;
  - L3: the 268,806 decision rows with inputs, labels and each side's option trade result;
  - L4: the 120-minute sequences, per index and year.
  Any future direction study can start from L3 / L4 without rebuilding.

## What this means for the app

- Nothing changes. Choosing calls or puts from a 30-minute direction forecast is not supported by the data.
- R51, R72 and Liquidity 15+5 do not forecast direction this way: they trade breakouts and let the stops and locks do
  the work. This study gives no reason to change them.
- If direction is studied again, the open leads are: longer horizons than 30 minutes, data we do not have (GIFT Nifty,
  pre-open orders, DII flows, full order-book depth), or selling options instead of buying them. Each would need its own
  pre-registration.
