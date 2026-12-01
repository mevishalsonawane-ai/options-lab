# R211 pre-registration: one more deep look at intraday direction - new input families, deep networks, a fresh holdout

Written 1 Dec 2026, **before any R211 number was computed**. Only file coverage (dates, symbols, row counts) was looked
at. Committed and pushed on `claude/r211-direction` before the first run of the study code. Research only: nothing in
`android/**` changes. Owner: Boss.

Boss, 1 Dec: *"Can we do a 1 more deep research for the direction finding with all the knowledge we have and all the
required parameters and intraday information we could fetch, use whole internet, data from drive, and every knowledge
you could fetch"*. Then: *"save it from neuro network with all the tiny details, save the data in effective and max
multiple layers"*. When asked, Boss chose both a layered dataset (uploaded to Drive) and a deep, many-layer network
tested like everything else. Then: *"save the neuro network in local, for future reference"*.

**Signal source: the underlying.** Every prediction is about the index's own direction, read from the index, its
constituent stocks, the other indices, India VIX, foreign markets and daily NSE positioning files. Option-chain data
(OI, IV, volume, dealer-gamma estimates) is used only as **context** (CLAUDE.md allows this). The money test then buys
the ATM option on the side the prediction gives. No rule reads an option's own price chart for its signal.

## 0. What was already done, and the honest prior

Eleven direction studies came before this one. All of them found 15 to 60 minute direction close to a coin:
- R16: AUC 0.51 - 0.54.
- The 35-feature BANKNIFTY model (`research/DIRECTION_MODEL.md`): 51 - 53%.
- B2, F1 (0 of 20), R41, R79 (0 of 6), R87 (0 of 3), R88 (0 of 8), R105B, R146 (0 of 36).
- R206: the arms' own calls are right 49 - 53%.
- `audit_v3`: GRU / MLP / logistic on price only, AUC 0.49 - 0.51.
- R187: a shared neural network, 0 of 20.
- **R209**: all five indices, India VIX and the option chain, three models. Walk-forward AUC 0.526; holdout
  (Apr - Oct 2026) 0.511 - 0.519; 0 of 8 pass.

Input families that were **never or barely tested** before R211:
- **C, constituent stocks at the minute:** breadth, signed-volume order-flow proxy, the stocks' move against the index,
  dispersion. Only BANKNIFTY's top-5 bank "leads" were tried, in the old direction model, and they failed.
- **D, dealer gamma as a direction switch:** GEX was only tested for move SIZE (h18).
- **The expiry-day morning / afternoon pattern** described in SEBI's 3 Jul 2025 interim order on Jane Street.
- **N, daily positioning as intraday context:** FII / Client / Pro index futures and options positions and FPI cash
  flow. OF1 tested following them day to day and found nothing, and they predicted only the gap; never used intraday.
- **G, foreign markets during NSE hours:** ES, NQ, Nikkei, Hang Seng, USDINR, Brent, DXY. Earlier work was daily or
  only at the open.
- **Deep networks over every channel:** R209's network had 2 layers on 58 summary inputs; `audit_v3`'s GRU saw price only.

The literature review (`LITERATURE.md`, written for this study, with sources and an "unverified" mark wherever a paper
could not be checked) gives the bar for an ATM option buyer:
- About **57 - 61% right on the trades taken**, depending on the hold.
- The best-documented intraday effect anywhere (Baltussen, Da, Lammers & Martens 2021, JFE: hedging demand and market
  intraday momentum, 62 futures, 1974 - 2020) is right on about **55 - 56% of days**.
- It has weakened in the US since it was published.

**Expected result: R211 fails like the eleven before it.** The bar below is set so a pass would mean something usable.

## 1. Data (nothing raw in git)

From the Drive lake `gdrive:IraAlgo-data-lake` (copied to `~/.cache/iraalgo/lake`; Boss's Drive link of 1 Dec is the
same folder: 5,249 files, 16.3 GB). Read with pandas only, run with `python3 -I`:

| family | files | coverage used |
|---|---|---|
| index minutes | `index_1m/` (+ `_fill1020-1113`, `dhan/*/..._gap1113`) | NIFTY, BANKNIFTY, SENSEX, FINNIFTY, MIDCPNIFTY, BANKEX, INDIA VIX; 1 Oct 2021 - 13 Nov 2026 |
| option chain minutes | `options_rolling_1m/opt_{NIFTY,BANKNIFTY,SENSEX}_{WEEK,MONTH}_*` (+ `dhan/*/opt_*_gap1113`) | ATM-10 .. ATM+10, calls and puts, close / OI / IV / volume / strike / spot; nearest expiry (WEEK when it has rows that day, else MONTH), as R209 |
| stock minutes | `equity_1m/` (+ `_fill1013-1113`) | 59 stocks (today's NIFTY 50 plus banks), 2017 - 13 Nov 2026 |
| daily positioning | `participants/oi/` (NSE participant-wise OI), `participants/fpi/fpi_daily.csv` (NSDL), `participants/bhav_index/` | 2012 - 13 Oct 2026. Fetched from NSE / NSDL archives for 14 Oct - 13 Nov 2026 where they can be reached; days that cannot be fetched are missing (recorded in `results/coverage.json`) |
| foreign markets, hourly | Yahoo Finance via `yfinance`, 1-hour bars, last 730 days: ES=F, NQ=F, ^N225, ^HSI, INR=X, BZ=F, DX-Y.NYB | from about Jul 2024 (ES) or Dec 2023 (Asia) to 13 Nov 2026; exact coverage recorded at fetch time. 1-minute foreign history is not reachable from here (Dukascopy refuses this container; Yahoo keeps only 30 days) |

Known limitations, written now:
- The stock list is **today's** (no point-in-time index membership): names that left the index are absent. The
  constituent inputs are aggregates (breadth, flow), so the bias is expected to be small, but it is a bias.
- Live index futures minutes exist only from Jul 2026 (`fut_1m_live_index`): too short, so they are not used.
- The tick-depth recordings (`dhan_live_recordings/`) cover only one day (16 Nov 2026), so order flow from depth
  cannot be tested; the signed-volume proxy from stock minutes stands in.
- GIFT Nifty, the pre-open auction and DII cash flows have no free history reachable from here, so they are untested.

## 2. Layers saved (Boss's "effective and max multiple layers")

Built by `r211data.py`. Each layer has a manifest (rows, columns, date range, sha256), is compressed Parquet (zstd) or
NumPy `.npz`, and is uploaded to `gdrive:IraAlgo-data-lake/derived/r211/` with `rclone copy --checksum` and checked with
`rclone check`. Nothing is written to git except small JSON and markdown summaries.

- **L0 raw:** the lake files themselves, untouched, listed by path and sha256 in `L0_manifest.json`.
- **L1 clean minutes:** one row per session minute (09:15 - 15:29), all symbols aligned on one minute grid:
  - index and VIX OHLC;
  - the nearest-expiry chain summary (ATM call / put IV, skew, OI, volume, straddle, per-strike OI and IV for the gamma
    estimate);
  - the 59 stocks' close and volume;
  - the daily positioning row of the previous trading day;
  - foreign hourly bars mapped to the IST minute at which each becomes known.
- **L2 features:** every input of section 3, at every minute, computed only from the past.
- **L3 decision table:** the decision points of section 4, with their inputs (L2), labels and option prices for the
  money test.
- **L4 sequence tensors:** for the sequence network, the last 120 minutes of the per-minute channels at each decision
  point (float16 `.npz`, one file a year).
- **Models:** every trained network's weights (PyTorch `state_dict`), scaler, input list and fold. Kept in
  `research/hunt/r211_direction/models/` when small (Boss: "save the neuro network in local, for future reference"),
  and always in `gdrive:IraAlgo-data-lake/brain_models/r211/`.

## 3. Inputs (all causal: at decision minute e, only bars that closed at or before e - 1)

| group | inputs |
|---|---|
| **B** baseline = R209's P + X + V + O | own index returns over 1, 5, 15, 30, 60 min and since the open; gap; yesterday's return; position in today's range; distance to the day's average price; 30-min realised volatility; Donchian-20 (5-min) position; Supertrend(10, 3); EMA20 - EMA50 (5-min); minute of day; weekday; the other indices' 5 / 15 / 60-min returns and how many are up; India VIX level and 5 / 15 / 60-min and since-open change; ATM call / put IV, skew at 2 strikes, their 15-min changes, put / call OI (ATM +-5) and its 15 / 30-min change, call / put OI 15-min change, straddle / spot and its 15-min change, put / call volume over 15 min |
| **C** constituents (new) | over the stocks of the index (NIFTY and SENSEX: all 59 minus the non-NIFTY banks; BANKNIFTY: the 14 banks), each weighted by its traded value over the previous 20 sessions (causal): share of stocks up over 5, 15, 30 min and since the open (equal and value-weighted); signed-volume imbalance (each minute's traded value signed by that minute's close - open) over 5, 15, 30 min, as a share of the absolute traded value; the value-weighted stock return minus the index return over 5 and 15 min; cross-section spread (standard deviation) of 15-min returns; the top-5 stocks' value-weighted 5 and 15-min return |
| **D** dealer gamma (new) | from the nearest expiry's ATM-10 .. ATM+10 strikes at minute e - 1, Black-Scholes gamma from each strike's own IV and the time to expiry (expiry at 15:30 on its day): GEX = sum(call gamma x call OI) - sum(put gamma x put OI), times spot squared / 100, divided by the total OI x spot (D1, the market convention: dealers long calls, short puts); total gamma intensity (sum over both sides, same scaling; D2); spot's distance to the strike of the largest total OI (pin) and to the largest-gamma strike, in % of spot; days to expiry (fraction); D1's 30-min change |
| **M** momentum structure (new) | return from the previous close to now (the "rest of day" of Baltussen et al.); the first 30 minutes' return (0 before 09:45); the gap times minutes left; expiry-day flag; expiry-day flag x return since the open; minutes to 15:30; D1's sign x return since the open (the gamma switch as an input) |
| **N** daily positioning (new) | from the previous trading day's NSE participant-wise OI file: FII index futures long / (long + short), its 1 and 5-day change; FII, Client and Pro index options net long (calls long - calls short) - (puts long - puts short), as a share of their gross; FPI equity net flow (NSDL), the latest row whose report date is two or more trading days before today (it reports the previous session's trades), over its 60-day spread; yesterday's near-expiry put / call OI ratio from the bhavcopy |

**G** (foreign hourly) is used **only in hypotheses H6a / H6b** (section 6), not in the models: its history (from Jul 2024)
is too short for the walk-forward of section 5. A foreign hourly bar is known at an IST minute only when its start +
60 minutes + 2 minutes has passed.

**Per-minute channels for the sequence network (L4):** own index 1-min log return, high - low range and close's position
in the bar; VIX change; the other two target indices' and FINNIFTY / MIDCPNIFTY / BANKEX 1-min returns; the stocks'
1-min breadth, signed-volume imbalance and value-weighted return; the chain's straddle change, put / call OI change and
call / put volume share; minute of day. 18 channels x 120 minutes (missing = 0 plus a mask channel per group).

## 4. What is predicted

**Indices predicted:** NIFTY, BANKNIFTY and SENSEX (Boss's three). FINNIFTY, MIDCPNIFTY, BANKEX and VIX are inputs only.

**Decision points:** every index, every trading day, every minute e = 5, 10, ..., 355 (09:20 - 15:10, as R209).

**Primary target y30:** 1 when the index's last close at or before e + 29 is above its last close at or before e - 1.
30 minutes because the option buyer's bar (section 0) falls with the hold and the money test holds 30 minutes.
Decision points whose e + 29 is past 15:29 use the 15:29 close. Exact ties are dropped from scoring.
**Secondary target y15** (R209's), for the linear and tree models only, reported, never gated.

## 5. Models (fixed now; nothing tuned on the holdout)

| id | inputs | model |
|---|---|---|
| **M1-LOG-B** | B | logistic regression, C = 1.0, standardised, inputs clipped to the training fold's 0.5% / 99.5% quantiles, missing = 0 plus a flag (R209's Amendment A). **The baseline: R209 repeated on y30.** Reported, not gated. |
| **M2-LOG** | B + C + D + M + N | as M1 |
| **M3-GBM** | B + C + D + M + N | `HistGradientBoostingClassifier`, R209's settings (300 rounds, learning rate 0.05, 31 leaves, at least 500 a leaf, L2 1.0, no early stopping), seed 211 |
| **M4-DEEP** | B + C + D + M + N | PyTorch network, **6 hidden layers** (512, 512, 256, 256, 128, 64), batch norm, GELU, dropout 0.25; AdamW (learning rate 1e-3, weight decay 1e-4), batch 1,024, at most 30 epochs, early stopping (patience 4) on the log loss of the **latest 15% of the training days** (whole days, chronological); an average of 3 seeds (211, 212, 213); inputs clipped and standardised as M1 |
| **M5-SEQ** | the 120-minute channels (L4) + the M4 inputs | PyTorch: a 1-D convolution stack (32 filters, kernel 5; 64 filters, kernel 5, dilation 2; 64 filters, kernel 5, dilation 4; each batch norm, GELU) into a GRU (64 units) on the sequence; an MLP (256, 128) on the tabular inputs; both joined into (128, 64) -> 1; dropout 0.25; training as M4; 3 seeds |

**Walk-forward (the design):**
- Training starts 3 Jan 2022 (Oct - Dec 2021 warms up the inputs).
- The quarters 2023 Q1 - 2026 Q1 (13 quarters) are each predicted by a model trained only on decision points before
  that quarter's first day.
- M1 - M3 are refitted every quarter. M4 and M5 are refitted every half year: on 1 Jan and 1 Jul, a quarter is
  predicted by the latest refit on or before its first day, so it is still strictly out of sample. This is a cost
  choice for a 4-core machine.

**The model chosen for the holdout and the money test** is the one of M2 - M5 with the highest pooled walk-forward AUC
on y30, chosen before the holdout is read. Its final version is trained on every decision point up to 31 Mar 2026.
Every one of M1 - M5 is also refitted on the same data and scored on the holdout (one read, all models together).

Also reported from the walk-forward, descriptive only: an input-group ablation for M3 (B; B + C; B + D; B + M; B + N;
all), and the coverage / accuracy curve (the share of calls kept against the share right).

## 6. Simple rules from the literature (no fitting)

Each rule names its side in advance and is scored on y-labels of its own window, on design (2022 - Mar 2026) and the
holdout:

| id | rule | window and label |
|---|---|---|
| **H1a** | late-day momentum: the side of the return from yesterday's close to 14:39 (Baltussen et al.) | 14:40 -> 15:10 |
| **H1b** | the same, switched by dealer gamma: momentum when D1 at 14:39 < 0 (dealers short gamma), reversal when D1 > 0 | 14:40 -> 15:10 |
| **H2** | expiry day: the opposite of the side of the move from 09:15's open to 11:59's close, on the index's own expiry days (the pattern described in SEBI's 3 Jul 2025 interim order) | 12:00 -> 15:00 |
| **H3** | constituent order flow: the side of C's 15-min signed-volume imbalance, at every decision point where its size is in the top 20% of the training period's values (design: of 2022 alone; the holdout: of everything before 1 Apr 2026) | next 30 min |
| **H4** | constituents ahead of the index: the side of (value-weighted stock return - index return) over 5 min, same top-20% rule | next 30 min |
| **H5** | FII disagreeing with the gap: on days when the side of yesterday's change in FII index-futures long share differs from the gap's side, that FII side | 09:20 -> 10:15 |
| **H6a** | ES leads: the side of the latest completed ES=F hour, once an hour (the first decision point after each new bar), NIFTY and BANKNIFTY and SENSEX | next 30 min |
| **H6b** | Hang Seng leads: the same with ^HSI (Asian hours only) | next 30 min |

Design for H6a / H6b is from the first day the bars exist to 31 Mar 2026. Expiry days come from the bhavcopy's option
expiries; after 13 Oct 2026, from the exchange's rule (NIFTY every Tuesday, BANKNIFTY the last Tuesday of the month,
SENSEX every Thursday; a holiday moves it to the previous trading day).

## 7. The money test (option buyer, real prices)

- **Entry:** at decision point e the ATM option of the predicted side (offset 0 of the nearest expiry's rolling chain:
  CE for up, PE for down) is bought at minute e's open (or the first print up to 2 minutes later).
- **Exit:** sold at the open of minute e + 30 (at most 15:10; on the index's expiry day, at most 15:05), or the next
  print up to 10 minutes later.
- **Costs:** 1 lot at the lot size in force (NIFTY 75 / 50 / 25 / 75 / 65; BANKNIFTY 25 / 15 / 30 / 35 / 30; SENSEX
  10 / 20, on the repo's dates). Fills from `research/obuy/costs.py` mode 'liq' (5 bps plus 1 - 4 ticks by the 5-minute
  volume); charges from mode 'dated' (BSE rates for SENSEX).
- **One trade at a time per index;** a signal while one is open is skipped.
- **Models (T2):** the chosen model trades when its confidence |p - 0.5| is in the top X% of its own training period's
  confidences. X comes from {2, 5, 10, 20}, chosen on the design walk-forward as the X with the highest total net
  (ties: the smaller X).
- **Rules (T3):** each rule trades every call it makes.

## 8. The tests and the gate

**Holdout:** read **once**, all of it together, after `results/HOLDOUT_READ` is written:
- **A = 1 Apr - 5 Oct 2026.** R209 read these months for direction once, with the B inputs, so this is a **second look**
  for B and a first look for C / D / M / N / G and the deep networks.
- **B = 6 Oct - 13 Nov 2026.** Never scored by any direction model: the **fresh** part. About 27 sessions, so its
  numbers are wide; it is a check, not the main evidence.

| id | question | passes only if |
|---|---|---|
| **T1-LOG, T1-GBM, T1-DEEP, T1-SEQ** (M2 - M5) | is the model usefully better than a coin? | on A + B: AUC > 0.5 with day-block bootstrap p < 0.05 **and** AUC >= 0.530 **and** its most confident 20% right >= 55%; **and** on B alone, the most confident 20% right >= 53%; **and** on A + B its AUC is above M1-LOG-B's (paired day-block bootstrap p < 0.05: the new inputs add something); **and** in the walk-forward the most confident 20% was right >= 55% in at least 9 of 13 quarters |
| **T2-MONEY** | does the chosen model make money as an option buyer? | net > 0 in the design walk-forward, on A and on B; on A + B the random-side twin (the same entries and exits, side drawn at random, 2,000 draws) p < 0.05; net > 0 in at least 8 of the 13 design quarters; at least 40 trades in the design and 40 in A + B |
| **T3-H1a .. T3-H6b** (8) | does the rule call the side, and pay? | share right > 50% with day-block p < 0.05 in the design **and** on A + B, and >= 53% on A + B; the option trades' net > 0 in the design and on A + B; at least 40 calls in each |

**Benjamini-Hochberg:** one family of 13 tests, each on its normal-tail p (T1: the AUC's; T2: the twin's; T3: the hit
rate's on A + B). m = 4,922 earlier entry files (distinct across `main`, `claude/trend-exit-study`,
`research/audit-direction-20261114` and `claude/r187-neural-meta`) + 13 = **4,935**, q <= 0.10. A test passes only if
its own items and q <= 0.10 hold.

**What a pass would mean:**
- T1: direction at 30 minutes is predictable beyond a coin, usefully, and the new inputs are why.
- T2 / T3: it pays an option buyer after costs.
- Even a pass changes nothing in the app: any new skip or entry rule on live would start in shadow (CLAUDE.md), after
  new days.

## 9. Order of work

1. This file and `LITERATURE.md` are committed and pushed before any number.
2. `r211data.py` builds layers L1 - L4 and the coverage file; the layers are uploaded to Drive.
3. `r211study.py wf` writes the walk-forward, the model choice, T2's X and the design side of T3 to `results/wf.json`;
   these are committed with the code **before the holdout is read**.
4. `r211study.py holdout` writes `results/HOLDOUT_READ` first, then `results/holdout.json`. `decide` writes
   `results/decision.json`, then the report `research/HUNT_R211_DIRECTION.md` and 13 entries in
   `research/experiments/entries/`.
5. Nothing in sections 3 - 8 changes after the walk-forward numbers. Any amendment is dated and written here first.

## 10. Tests (pytest, synthetic, no data)

- **The look-ahead guard:** every input of a decision point, and every sequence tensor, is unchanged when every minute
  from e on (index, stocks, VIX, options, foreign bars) is replaced by noise. The label reads only up to e + 29.
- **Inputs and timing:** the daily positioning row is the previous trading day's; a foreign bar is known only from
  start + 62 minutes.
- **Gamma:** GEX on a hand-made chain (calls only: positive; puts only: negative).
- **Expiry calendar:** after 13 Oct 2026, a Tuesday holiday moves to the Monday.
- **Folds:** the walk-forward split, including the half-year refit, puts no training row on or after the quarter's
  first day.
- **Statistics:** the day-block AUC bootstrap and the paired bootstrap (a real signal is found, a coin is not);
  top-20% accuracy.
- **The money test:** fills, exits capped at 15:10 / 15:05, one trade at a time, the twin.
- **The gates:** each item fails alone.

## Amendment A (1 Dec 2026, while building the layers; before any label was scored or model fitted)

Choices the code had to make that sections 1 - 8 did not spell out, written before any outcome was computed:

1. **Trading days:** NIFTY sessions with at least 300 index minutes. The Sunday muhurat hour of 8 Nov 2026 is not a
   trading day. This gives 1,262 sessions, 1 Oct 2021 - 13 Nov 2026.
2. **Expiries:**
   - NIFTY and BANKNIFTY: the actual option expiries in NSE's bhavcopies, from the lake to 13 Oct 2026 and from the
     UDiFF F&O bhavcopies fetched from NSE's archive for 14 Oct - 13 Nov 2026. Section 6 had said "the exchange's rule"
     after 13 Oct; actual dates are better, and the rule stays in the code only as a fallback.
   - SENSEX (not in NSE's files): the repo's `research/brain/calendar_data/expiries.csv` to 8 Oct 2026, then the
     Thursday rule.
   - The nearest expiry of a day is the first expiry on or after it.
3. **Participant OI:** 21 of 23 weekdays in 14 Oct - 13 Nov 2026 were fetched from NSE's archive. 20 Oct and 10 Nov
   were not served (holidays) and are simply absent. A day reads the latest earlier file.
   - FPI (NSDL) after 13 Oct 2026 could not be fetched, so `fpi_z` repeats the last known row's value under the "latest
     row on or before two sessions back" rule. It is not missing.
   - SENSEX has no NSE bhavcopy, so its `pcr_bhav` is missing.
4. **Foreign hourly bars:** a bar counts only if it started within 18 hours before the session's 09:15, so a Friday bar is
   never read as fresh news on Monday.
5. **H1** uses the y30 label and the standard trade of decision point 14:40 (e = 325), which is exactly 14:40 -> 15:10
   (capped at 15:05 on expiry days).
6. **H3 / H4:**
   - In the design, the top-20% threshold comes from 2022, and the design is scored from 1 Jan 2023.
   - On the holdout, the threshold comes from 3 Jan 2022 - 31 Mar 2026.
   - Their trades, and H6's, follow "one trade at a time per index".
7. **T2's thresholds** are the confidence quantiles of each fit's own training rows, scored in-sample, as section 7
   says. For the holdout, the final fit's.
8. **Missing values:** a constituent value-weighted input is missing before the first 20 sessions of stock data
   (inside the warm-up, before 3 Jan 2022).
9. **Days to expiry** (and so gamma) are missing when no listed expiry is within 45 days. This only affects SENSEX before
   its options were relaunched in May 2023, a span with no chain at all.

## Amendment B (1 Dec 2026, after timing the networks on synthetic data; before any model was fitted)

On this 4-core machine M5-SEQ as written takes about 0.7 s per batch of 1,024. That is about 6 hours for its 24 fits:
8 refits (7 walk-forward and the final one) x 3 seeds.
- **A max-pool of 4 is added between the convolution stack and the GRU**, so the GRU reads 30 steps of 4 minutes
  instead of 120 single minutes. This roughly halves the time. The convolutions still see every minute.
- Nothing else in section 5 changes.
- The networks run beside the linear and tree models, with 2 threads each (`R211_THREADS`).
