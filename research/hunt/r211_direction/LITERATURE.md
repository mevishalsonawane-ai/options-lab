# R211 literature and practitioner-evidence review: can the intraday direction of NIFTY / BANKNIFTY / SENSEX be predicted well enough to choose CE vs PE?

Written 1 Dec 2026 for R211. Scope: an option BUYER choosing calls or puts, holding about 15 minutes to the rest of the day.
Starting point: the project's earlier studies put 15-60 minute direction at about a coin flip (AUC about 0.52 walk-forward,
0.51-0.52 out of sample). They used the index's own price action, the other indices, India VIX and option-chain features
(PCR, IV, skew, OI changes, straddle).

How to read this file:
- "Verified" means I opened the abstract, publisher record or full text (via web search or fetch) during this review.
- "Unverified" means I found the title or a secondary summary only. Do not cite those numbers without checking the source.
- "Repo" points to this repository's own earlier tests. Many internet ideas were already tested here. See
  `research/HUNT_R1_INTERNET.md` (the 40-row "already tested" table), plus h18, h27, h33, h39, h40 and of1.
- Every hypothesis states its signal source. All signals are on the underlying (index, futures, constituents, foreign
  markets) unless marked otherwise, as CLAUDE.md requires.

---

## 0. The bar a signal must clear (read this first)

**Rough break-even accuracy for an ATM option buyer.** Assume a symmetric up/down move of size |dS| over the hold. The
expected P&L per unit is roughly:

    E[PnL] ≈ (2p − 1) · Δ · E|dS|  +  ½ Γ S² (σ_real² − σ_impl²) h  −  costs

- Δ is about 0.5.
- The gamma-theta term is about −θ·h·(1 − (σ_real/σ_impl)²).
  - In Black-Scholes at the ATM strike, ½ΓS²σ_impl² equals θ, so the buyer loses only the variance premium, not the
    whole theta.
  - Repo: realised volatility ran 0.61-0.72× implied (`STRAD_INDEX`, `LONG_VOL`). The variance ratio is therefore about
    0.4-0.5, and the drag is about half of theta.

Worked example for NIFTY at 25,000:
- Inputs: IV 13%, so the 1-minute σ is about 0.13/√(252·375) × 25,000 ≈ 10.6 points. The ATM premium with about 3
  trading days left is about 140 points, so theta is about 24 points a session (about 0.06 points a minute). Round-trip
  spread plus charges are about 2.5-3.5 points (plug in the repo's own h24 half-spread and charges).

| hold | σ of the move (pts) | E\|dS\| (pts) | Δ·E\|dS\| | theta drag ×0.5 (pts) | costs (pts) | break-even p |
|---|---|---|---|---|---|---|
| 15 min | 41 | 33 | 16 | ~0.5 | ~3 | **≈ 0.61** |
| 30 min | 58 | 46 | 23 | ~1 | ~3 | **≈ 0.59** |
| 60 min | 82 | 65 | 33 | ~2 | ~3 | **≈ 0.58** |

- This assumes the move is the same size whether the call is right or wrong. A signal that is right on the big moves
  can clear the bar at a lower hit rate. A signal that is right mainly on quiet days needs a higher one.
- **Conclusion: on the trades it takes, a model needs about 57-61% directional accuracy, not 52%.** With AUC 0.52
  across all bars, the only route is **selective prediction**: trade a small subset where the accuracy is high (see
  §11). Otherwise, find a variable that is genuinely new.
- For comparison, Baltussen et al. (2021) report that the best-documented intraday effect anywhere gets the sign right
  only **55-56% of days** (see §1).
- Base rate (SEBI study, Sep 2024): about 93% of individual equity F&O traders lost money over FY22-FY24. I know of this
  study but did not re-open it here.

---

## 1. Intraday time-series momentum (rest of day → last half-hour)

**Claims and sources**
- **Gao, Han, Li, Zhou (2018)**, "Market intraday momentum", *JFE* 129(2):394-414. Verified via RePEc:
  https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414
  - Data: SPY, 1993-2013.
  - The first half-hour return (measured from the previous close, so it includes the overnight move) predicts the last
    half-hour return. In-sample R² 1.6%, out-of-sample R² about 1.2%.
  - The effect is stronger on volatile days, high-volume days, recession days and macro-news days. It also appears in
    10 other ETFs.
- **Baltussen, Da, Lammers, Martens (2021)**, "Hedging demand and market intraday momentum", *JFE* 142(1):377-403.
  Verified: full text read. https://www3.nd.edu/~zda/intramom.pdf
  - Data: 62 futures (17 developed-market equity index futures, 16 bond, 21 commodity, 8 currency), Dec 1974 - May 2020.
    India is not in the sample. The Asian equity futures are Nikkei (SGX) and others.
  - The best predictor is the **whole rest-of-day return** (from the previous close to 30 minutes before the close),
    not the first half-hour alone. Pooled t = 7.29, out-of-sample R² **2.88%** on equity index futures.
  - Trading the sign of that return in the last half-hour gives **Sharpe 1.73, a daily success rate of 0.55** (1/N
    portfolio of equity futures). Agreeing first-half-hour and rest-of-day signals give a 0.61 success rate, but only on
    the days where the two agree.
  - Mechanism: market makers who are short gamma, plus leveraged-ETF rebalancing, hedge in the direction of the move.
    The effect exists when negative gamma exposure (NGE) is negative and grows as NGE gets more negative. It partly
    reverses over the next days.
- **Barbon & Buraschi, "Gamma fragility"** (working paper; https://abarbon.com/papers/gamma-fragility). Unverified
  details.
  - Momentum within the day appears when aggregate dealer gamma is negative, and reversal when it is positive. Both are
    stronger in illiquid underlyings.
- **Decay and replication**
  - **Rosa (2022)**, "Understanding intraday momentum strategies", *J. Futures Markets* 42(12):2218-2234. Verified
    (abstract): https://ideas.repec.org/a/wly/jfutmk/v42y2022i12p2218-2234.html
    - On SPY, the overnight→last-half-hour predictability **disappears out of sample**.
    - A regime- or threshold-dependent version (trade only on strong signals) does better.
  - **Zhang & Hua (2024)**, "Market predictability before the closing bell rings", *Risks* 12(11):180. Verified
    (abstract): https://ideas.repec.org/a/gam/jrisks/v12y2024i11p180-d1519783.html
    - US data 2007-2018 plus 2022-2024. Intraday momentum and overnight effects "have diminished over time".
  - **Limkriangkrai, Chai, Zheng (2023)**, "Market intraday momentum: APAC evidence", *Pacific-Basin Finance J.* 80.
    Verified (abstract): https://ideas.repec.org/a/eee/pacfin/v80y2023ics0927538x2300152x.html
    - The effect shows mainly in China and Japan, is weak in Korea and absent in Hong Kong and Singapore. It weakened
      during COVID. India is not covered.
  - **Global evidence: 12 of 16 markets significant** (Nottingham repository, "Intraday time series momentum: global
    evidence"). https://nottingham-repository.worktribe.com/OutputFile/5273196 (fetch blocked, so unverified).
  - **India:** a ResearchGate working paper, "Hedging Demand and Intraday Momentum within the Indian Stock Market".
    https://www.researchgate.net/publication/383567351 (fetch blocked; authors, venue and numbers **unverified**).
    - A summary says the NIFTY 50 rest-of-day return predicts the last 30 minutes, and the effect does not carry
      overnight.
  - **Repo:** the Gao first-half-hour version in India gave **corr −0.08 to 0** (`HUNT_R1_INTERNET.md` row 21). "Noise
    area" momentum (Zarattini/Aziz/Barbon 2024, N1) lost in the locked year.
    - **The Baltussen rest-of-day version, conditioned on gamma, does not appear to have been tested here.** N4 tested
      the rest-of-day version as a rule, without the NGE interaction.

**Signal source:** the underlying (index or futures returns). The conditioning variable comes from the option chain.

**Testable hypothesis H1.** NIFTY / BANKNIFTY / SENSEX rest-of-day return (previous close → 14:40) predicts the sign of
14:40 → 15:10. The cut-off is 15:10, not 15:30, because of the app's square-off rule.
- **Prediction:** the effect is stronger when estimated dealer gamma is negative, i.e. when retail and clients are net
  long options near the money (per participant OI) and the spot is near heavy-OI strikes. It is also stronger on expiry
  days and on high-volatility days.
- **Data:** 1-minute index (Dhan, already local); strike-level OI from the F&O bhavcopy; participant-wise OI (FII / Pro /
  Client long and short calls and puts).
- **The test is the interaction term**, not the main effect. Note the honest prior: the US effect decayed out of sample
  (Rosa 2022) and the plain Gao version was null here.

## 2. Overnight / gap effects

**Claims and sources**
- **Lou, Polk, Skouras (2019)**, "A tug of war: overnight versus intraday expected returns", *JFE* 134(1):192-213.
  Verified (citation).
  - This is a cross-section of US stocks: different investor clienteles trade overnight and intraday. It is not a
    timing rule for the index.
- **Knuteson (arXiv 2010.01727, not peer-reviewed).** https://arxiv.org/pdf/2010.01727.pdf
  - Across 21 indices, including NIFTY 50, overnight returns are strongly positive and intraday returns flat to
    negative. The explanation is contested.
- **Muravyev & Ni (2020)**, "Why do option returns change sign from day to night?", *JFE* 136(1):219-238. Verified
  (abstract).
  - S&P 500 delta-hedged option returns are about −1% a day overnight and **+0.3% a day intraday**.
  - An Indian index-options study (2024, "The asymmetry in day and night option returns: evidence from an emerging
    market", details unverified) reports the same asymmetry for NIFTY options in 2017-2020.
  - Repo: "0 of 2,520 net positive" (STRAD_INDEX, row 31).
- **India, gap continuation vs fill.**
  - I found no peer-reviewed study of NIFTY gap fill or continuation.
  - Repo h27: overseas cues explain the 09:15 gap well (corr 0.5-0.65). The rest of the day showed a small *fade*
    (corr about −0.10) before the holdout, and this **flipped sign in the holdout**. Gap-and-go / gap-fill was
    walk-forward negative (row 7). BTST / overnight drift was "weak, decaying" (row 29).

**Testable hypothesis H2.** The sign of the 09:15-09:45 return *relative to the gap* (does the gap extend or retrace in
the first 30 minutes?) predicts 09:45 → 11:00. Condition on gap size in units of the ATR.
- **Data:** 1-minute index; previous close.
- **Prior: weak.** The repo has tested close cousins.

## 3. Order-flow imbalance (OFI)

**Claims and sources**
- **Cont, Kukanov, Stoikov (2014)**, "The price impact of order book events", *J. Financial Econometrics* 12(1):47-88.
  Verified via arXiv: https://arxiv.org/abs/1011.6402
  - 50 US stocks (TAQ). OFI at the best quotes explains **contemporaneous** mid-price changes with average R² about
    65%. The slope is about 1/depth.
  - This is contemporaneous explanation, not forecasting.
- **Chordia, Roll, Subrahmanyam (2005)**, "Evidence on the speed of convergence to market efficiency", *JFE*
  76(2):271-292. Verified (abstract and CFA digest).
  - 150 NYSE stocks. Lagged order imbalance predicts returns at horizons that shrank over time: up to 30 minutes in
    1996, about 10 minutes in 1999 and about 5 minutes in 2001.
  - "Convergence to efficiency" takes between 5 and 60 minutes.
- **Chordia & Subrahmanyam (2004)**, "Order imbalance and individual stock returns", *JFE* 72(3):485-518. From
  knowledge; not re-opened.
  - Daily imbalance predicts next-day stock returns, but the effect is concentrated at short lags.
- **Cont, Cucuringu, Zhang**, "Cross-impact of order flow imbalance" (arXiv 2112.13213; later *Quantitative Finance*).
  Verified (abstract).
  - Integrated multi-level OFI explains price impact best. Cross-asset OFI has forecasting power "over a short horizon
    of up to several minutes, but their predictability decays quickly".
- **Kolm, Turiel, Westray (2023)**, "Deep order flow imbalance", *Mathematical Finance* 33(4):1044-1081. Verified
  (record).
  - 115 Nasdaq stocks. Learned OFI features forecast returns at horizons of seconds to minutes.
- **India: Nittur Anantha, Jain, Maiti** (arXiv 2507.22712, v2 Dec 2025). Verified.
  - BANKNIFTY futures tick data, only 3 days in Jan 2023. The correlation of order-book imbalance with returns 1-100 s
    ahead is about **0.01** and fades or changes sign at longer horizons.

**Bottom line:** OFI is a seconds-to-minutes effect. It decays well before 15 minutes and is not usable by an option
buyer paying 2-3 points round trip. It is also not reachable here without tick or depth data (the repo has 1-minute bars).

**Testable hypothesis H3 (low priority).** The signed-volume imbalance of NIFTY futures, aggregated over 5 minutes
(tick-rule proxy from 1-minute OHLCV, or Kite's full-depth stream recorded forward), predicts the next 15 minutes'
direction.
- **Data:** forward-recorded futures depth and ticks. No history is available free.
- **Expected:** null at 15 minutes.

## 4. Option-implied signals for index direction

**Claims and sources**
- **Pan & Poteshman (2006)**, "The information in option volume for future stock prices", *RFS* 19(3):871-908. Verified
  (record).
  - The edge comes from **open-buy** put/call volume (buyer-initiated, opening positions, proprietary CBOE data).
  - Stocks with low P/C outperform those with high P/C by more than 40 bp the next day and about 1% the next week. The
    numbers come from a secondary summary, so check them.
  - The information is non-public and **stock-level**. Index-level and public-volume PCR carries much less.
  - NSE does not publish open-buy flags. Participant-wise OI is the nearest public proxy (long/short by client type,
    daily).
- **Xing, Zhang, Zhao (2010)**, "What does the individual option volatility smirk tell us about future equity returns?",
  *JFQA* 45(3):641-662. Verified (abstract).
  - The steepest-smirk stocks underperform the flattest by about 10.9% a year.
  - It is **cross-sectional and slow** (it persists for months), not an intraday index signal.
  - An unreviewed 2026 arXiv paper (2608.26115) claims the smirk signal did not survive after 2020. Unverified.
- **Ni, Pearson, Poteshman, White (2021)**, "Does option trading have a pervasive impact on underlying stock prices?",
  *RFS* 34(4):1952-1986. Verified (abstract).
  - The net gamma of delta-hedgers is **negatively related to volatility**. Positive dealer gamma damps moves; negative
    dealer gamma amplifies them. **This is about volatility, not direction.**
- **Ni, Pearson, Poteshman (2005)**, *JFE*, on stock-price clustering at strikes on expiration dates (pinning), and
  **Golez & Jackwerth (2012)**, "Pinning in the S&P 500 futures", *JFE*. Both from knowledge; not re-opened.
  - Prices move toward heavy-OI strikes into expiry when hedgers are long gamma.
- **Barbon & Buraschi; Baltussen et al.:** see §1. Gamma sign decides **momentum vs reversal**, not up vs down.
- **India, expiry-day effects** (all verified at abstract level only):
  - Maniar, Bhatt, Maniyar (2009, intraday GARCH): volatility rises on expiry days, but returns show **no directional
    pressure**.
  - Debasish (2010), futures expiries 2001-2009: higher volume, no significant return, volatility or reversal effect.
  - IIM-B project (2006-2010): higher volume and volatility on NIFTY expiries; stock options pin to strikes.
    https://repository.iimb.ac.in/handle/2074/21032
  - Chhimwal, Pandey, Pandey (2025, *Rev. Derivatives Research*): BANKNIFTY's move from Thursday to Wednesday expiry
    *raised* volume and volatility. https://ideas.repec.org/a/kap/revdev/v28y2025i3d10.1007_s11147-025-09221-8.html
- **SEBI interim order on Jane Street.** Order WTM/AN/MRD/MRD-SEC-3/31516/2025-26, 3 Jul 2025, 105 pages.
  https://www.sebi.gov.in/enforcement/orders/jul-2025/interim-order-in-the-matter-of-index-manipulation-by-jane-street-group_95040.html
  ; NSE copy https://archives.nseindia.com/content/circulars/INVG68921.pdf
  - The pattern described below comes from the Oxford Business Law Blog and press summaries. I did not read the PDF
    myself: https://blogs.law.ox.ac.uk/oblb/blog-post/2025/07/jane-street-and-expiry-day-trap-unpacking-sebis-crackdown-algorithmic
  - **"Patch I" (about 09:15-11:46) on BANKNIFTY expiry days:** aggressive buying of BANKNIFTY constituent stocks and
    stock futures (and index futures), often above the last traded price, at times above 20% of market traded value in
    names such as Kotak, SBI and Axis. At the same time the firm built a large **net bearish** index-options position:
    sold calls and bought puts at prices inflated by the rally.
  - **"Patch II" (about 11:49 to the close):** sold the stocks and futures, pushing the index down into expiry, where
    the options paid.
  - Reported example: 17 Jan 2024, about ₹4,370 cr of futures and stocks bought against about ₹32,115 cr of options
    sold; about ₹735 cr options profit.
  - A second pattern ("extended marking the close": large trades near the close on some expiry days) is reported in
    press coverage. The exact label is unverified.
  - Scope: about 18 BANKNIFTY and 3 NIFTY manipulation days within Jan 2023 - Mar 2025. ₹4,843.57 cr was impounded.
    These are allegations, which Jane Street disputes.
  - **What it implies for direction:** on at least some expiry days, a large player could make the morning drift on
    expiry day *mean-revert* in the afternoon. The pattern is a **morning-up / afternoon-down reversal on expiry days**,
    tied to a large one-sided options book.
    - After July 2025 this player was restricted, then let back after the escrow deposit.
    - SEBI and NSE also tightened expiry rules: one weekly expiry per exchange from Nov 2024 (BANKNIFTY now monthly
      only), NSE weekly expiry moved to Tuesday from Sep 2025, and intraday position-limit monitoring.
    - **So any expiry-day reversal pattern found in 2023-mid 2025 data may be a regime that no longer exists.** Split
      the sample at Jul 2025 and Nov 2024.
- **Repo:** PCR reversal, OI shift and OI build-up gave a "1-2 bp lean, far below cost" (row 27). Max-pain pin made +₹7k
  on 27 trades (row 26). **GEX "predicts size, not direction"** (h18, row 34). This agrees with Ni et al. (2021).

**Signal source:** option chain as context. The direction call itself is on the underlying.

**Testable hypothesis H4 (expiry-day morning reversal).** On BANKNIFTY monthly and NIFTY weekly expiry days, a morning
rally (09:15 → 11:45 return above x·ATR) predicts a negative 11:45 → 15:05 return. The mirror holds for falls.
- **Conditioning:** whether the spot sits above the strike carrying the largest call OI, and whether participant OI
  shows FII / Pro net short calls.
- **Data:** 1-minute index; expiry calendar (pull the exact expiry days from the bhavcopy); strike OI from the bhavcopy;
  participant OI.
- **Sample splits:** pre / post Nov 2024, pre / post Jul 2025.

**Testable hypothesis H5 (gamma as a momentum/reversal switch).** Estimate the sign of dealer gamma from strike OI. Take
the bhavcopy OI at the previous close and assume clients are long and the rest short, or use participant long/short
split by calls and puts. When gamma is negative, the last 60 minutes' index return predicts the next 30 minutes with a
positive sign (momentum). When it is positive, with a negative sign (reversal).
- **Data:** bhavcopy, participant OI, 1-minute index.
- This differs from h18, which used GEX as a *direction* predictor. Here it is a *sign-switch* on lagged returns.

## 5. Heavyweight lead-lag and breadth

**Claims and sources**
- **Futures vs cash on NSE.**
  - NSE research papers report that futures lead the cash index more often than the reverse, with leads from a few up to
    "five to fifty-five minutes" in the 2000s. Hourly data shows the lead eroding over time.
    - NSE Paper 155 (Mukherjee & Mishra, intraday Apr-Sep 2004):
      https://nsearchives.nseindia.com/content/research/comppaper155.pdf
    - NSE Paper 183: https://nsearchives.nseindia.com/content/research/comppaper183.pdf
    - Emerald *J. Risk Finance* 2009 (hourly; authors unverified):
      https://emerald.com/insight/content/doi/10.1108/15265940910980650/full/html
  - **Sarkar, Guha Deb, Panda (2025)**, "Information transmission performance of the GIFT Nifty futures", *JRFM*
    18(9):527. Verified. https://mdpi.com/1911-8074/18/9/527
    - 1-minute data, 29 Dec 2023 - 27 Jun 2024, 180 days. GIFT Nifty futures lead price discovery: component share 68%,
      Hasbrouck IS 40-84% depending on ordering.
    - The authors note that non-synchronous trading may bias the estimates.
- **Theory: stale prices.** An index built from constituents that trade at different times has positive
  autocorrelation and is led by its futures and its most liquid names (Lo & MacKinlay 1990, *RFS*). From knowledge.
  - In 2020s NSE large caps, staleness at 1 minute is small.
- **Practical point for an option buyer.** Index options are priced off the futures / synthetic forward, not off the cash
  index. **A futures-leads-spot lag cannot be traded by buying options**: the option has already moved with the futures.
  - Only a lead of constituents or foreign markets **over the futures** would be usable.
- **Repo:** heavyweights' stock *options* "move WITH the index, not before it" (h39). "Heavyweight stock options lead,
  relative value across indices: no tradable lead" (row 40).
  - I found **no peer-reviewed minute-level study** of NIFTY constituents leading index futures. Breadth evidence is
    practitioner commentary only (unverified, weak).

**Testable hypothesis H6.** Over the last 5-15 minutes, the weighted residual of the top-10 constituents' returns against
the NIFTY *futures* return predicts the next 15 minutes of the futures. Same for BANKNIFTY's top 5 banks. Also test
breadth: the share of the 50 above their own VWAP minus the index's position relative to its VWAP.
- **Data:** 1-minute stock and futures prices (the repo has NIFTY-50 stock minutes from Dhan). Index futures continuous
  minutes (Kite `continuous=1`, or a roll-stitched series).
- **Prior: low** (h39).

## 6. Global and cross-asset lead

**Claims and sources**
- **Lucca & Moench (2015)** found global equity returns ahead of FOMC. See §9.
- **SGX Nifty and the DJIA:** *Managerial Finance* (2023), 5-minute data. SGX Nifty is cointegrated with the DJIA, which
  "strongly influences" SGX Nifty price discovery, including while the cash market is closed. Authors unverified.
  https://emerald.com/insight/content/doi/10.1108/MF-04-2022-0191/full/html
- **NASDAQ / S&P 500 → NIFTY:** NSE research Paper 39 finds daily one-way Granger causality from NASDAQ / S&P 500 to
  NIFTY. Daily only; authors and date unverified. https://nsearchives.nseindia.com/content/research/Paper39.pdf
- **GIFT Nifty → open:** practitioner explainers plus one weak student paper (IMDR 2023-24) with conflicting
  conclusions.
- **Intraday US futures (ES / NQ) during Indian hours → NIFTY in the next 15-60 minutes:** **no study found.**
  - ES/NQ trade thinly during Asian hours, but they do move on Asian news. US macro releases (08:30 ET) land at 18:00
    IST in US summer and 19:00 IST in winter, so they always fall after the NSE close.
- **Repo h27:** US, ADR and Asian cues known by 09:15 are "priced into the gap". Following the cue lost money, and the
  best fade variant collapsed in the holdout.
  - The data used was **daily plus 1-hour bars** (Yahoo, 730 days). **Minute-level co-movement of ES / Nikkei / HSI /
    USDINR / Brent *during* the Indian session was not tested.**
  - That is the one genuinely untested part of this family. It also has the least literature behind it.

**Testable hypothesis H7.** During 09:30-15:00 IST, the last 5-15 minute returns of ES (USA500), Nikkei 225 (JPN.IDX),
Hang Seng (HKG.IDX), China A50, USD/INR and Brent predict NIFTY futures over the next 15 minutes, beyond NIFTY's own
lags.
- **Structure:** ridge or logistic regression, walk-forward. Report the incremental AUC over an own-lags baseline.
- **Data:** 1-minute Dukascopy USA500.IDX, JPN.IDX, HKG.IDX, CHI.IDX, BRENT.CMD (from about 2011-2012). USDINR from NSE
  currency futures 1-minute (Dhan / Kite; not on Dukascopy). NIFTY futures 1-minute.
- **Caveats:**
  - Hong Kong lunch break 12:00-13:00 HKT (09:30-10:30 IST).
  - Tokyo closes at 15:30 JST (12:00 IST); the Nikkei futures keep trading.
  - Align time stamps to the close of each minute. Dukascopy is UTC.

**Testable hypothesis H8 (event shock transmission).** On days when ES moves more than 2σ in a 15-minute window during
NSE hours, NIFTY follows within 15-30 minutes in the same direction.
- **Data:** same as H7.
- Overlaps h33 (news shocks), which failed, but h33 used *Indian* price shocks and news, not *foreign* ones.

## 7. FII / DII flows and participant-wise OI

**Claims and sources**
- **Acharya, Anshuman, Kumar (IIM-B / NYU, 2014-2016)**, "Foreign fund flows and asset prices" (stock level, FII trades
  2006-2013). Unverified beyond the summary.
  - Unusual FII flow moves the stock's price the **same day**, intraday. It partly reverses later.
  - https://pages.stern.nyu.edu/~sternfin/vacharya/public_html/pdfs/Foreign%20Fund%20Flows%20Oct%2031%202016.pdf
- **Groww Digest, about 4,400 days since 2007** (practitioner; unverified):
  - Yesterday's FII/DII cash flow has **no meaningful power** over the next day's direction (about 50/50).
  - FIIs *follow* the market (they buy after up days).
- **Participant-wise index-futures long/short ratio:** I found no peer-reviewed test. Press reads it as sentiment, both
  contrarian and momentum.
- **Repo:**
  - h40 / x2: correlation 0.10-0.29 with the **next gap**, about 0 after the open; "not tradable: published after the
    close" (`X2_CONNECTIONS.md` row 8).
  - of1 built a clean participant-OI history (3,632 days, 2012-2026) and the NSDL FPI series.
  - DII cash history was blocked (NSE API 403).

**Testable hypothesis H9 (low priority, mostly done).** The *change* in FII net index-futures position, scaled by its
20-day σ, predicts the **first-hour** direction *conditional on the gap disagreeing with it*. Example: FII added longs
yesterday but the market gapped down, so does it reverse up by 10:15?
- **Data:** participant OI (have), 1-minute index.

## 8. NSE pre-open call auction (09:00-09:08)

**Claims and sources**
- **Mechanism (NSE):** equity pre-open since 2010. Orders 09:00-09:08, random close 09:07-09:08. The equilibrium price
  maximises traded volume; ties go to the smaller imbalance, then nearest the previous close.
  https://www.nseindia.com/products-services/equity-market-pre-open
- **NEW: an F&O pre-open session for current-month index and stock futures** (next month too in the last 5 days before
  expiry) **started 8 Dec 2025**. Orders 09:00-09:07/08. Options are excluded.
  - NSE circular FAOP71640: https://nsearchives.nseindia.com/content/circulars/FAOP71640.pdf
  - Zerodha bulletin: https://zerodha.com/marketintel/bulletin/435989/introduction-of-pre-open-session-for-index-and-stock-futures
- **Academic:**
  - Sharma & Gupta (2015, *Indian J. Finance*): volatility fell after the auction began; returns unchanged.
  - Acharya & Gaikwad (2014, *Cogent Economics & Finance*): no significant impact on market quality.
  - **I found no study of whether the pre-open imbalance predicts the first hour in India.** Evidence: none.
- **Data reality:**
  - The historical pre-open order book and imbalance are **not in the free archives** (NSE sells historical
    tick/order data).
  - The 09:15 open (the auction price) is already in minute data. Only the *imbalance* and indicative-price *path* are
    missing.
  - They can be **recorded forward** from Kite's quote / full-mode stream during 09:00-09:08. After about 6 months
    (about 120 sessions) there is enough for a first look.

**Testable hypothesis H10.** The final pre-open buy/sell quantity imbalance across the 50 NIFTY stocks
(weight-aggregated), and the NIFTY futures pre-open imbalance, predict the 09:15 → 10:15 direction beyond the gap.
- **Data:** forward-recorded only, from Dec 2025 onward for futures.

## 9. Event calendar

**Claims and sources**
- **Lucca & Moench (2015)**, "The pre-FOMC announcement drift", *J. Finance* 70(1). Verified via NY Fed SR512.
  https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf
  - US stocks earned large excess returns in the 24 hours before FOMC announcements (1994-2011), more than 80% of the
    equity premium.
  - Seen in other major indices, but not Japan. India was not studied.
- **Decay:** Kurov, Wolfe, Gilbert (2021), "The disappearing pre-FOMC announcement drift", *Finance Research Letters*
  40:101781. Verified (abstract and record).
  - The drift has been gone since 2016, even at press-conference meetings.
  - NY Fed Liberty Street (2018): it survived only at press-conference meetings at that time.
- **RBI policy:** RBI WPS 03/2024, "Equity markets and monetary policy surprises". Verified (summary).
  https://website.rbi.org.in/documents/87730/30842423/WPS+No.+03+2024+Equity+Markets+and+Monetary+Policy+Surprises.pdf
  - Intraday event windows show the **path** factor (guidance) matters more than the rate surprise.
  - Effects on broad indices are not significant; there are weak effects on bank stocks.
  - No predictable pre-announcement drift was reported.
- **Budget, elections:** large-move days that cannot be signed in advance. No directional drift evidence found.
- **Expiry:** see §4. Higher volatility, no consistent direction.
- **Repo:** event straddles lose (realised 0.69× implied). Time-of-day, calendar and pre-expiry drift are negative
  (rows 24 and 33).

**Testable hypothesis H11 (low prior).** NIFTY / BANKNIFTY drift from 09:15 to 15:10 on the day *before* an FOMC
decision (Indian session before a Wednesday-evening US announcement, about 23:30 IST), and on RBI policy days before 10:00
IST, versus all other days.
- **Data:** FOMC and RBI calendars (public), daily and 1-minute index. Only about 8 FOMC and 6 RBI events a year, so
  power is tiny.

## 10. Free or cheap historical intraday data

See the table at the end. Notes from probing in this session:
- **Dukascopy datafeed**
  - URL pattern: `https://datafeed.dukascopy.com/datafeed/{SYMBOL}/{YYYY}/{MM0}/{DD}/{HH}h_ticks.bi5`, where MM0 is
    **zero-based** (January = 00).
  - Format: LZMA-compressed records of 20 bytes, big-endian: uint32 ms offset, uint32 ask, uint32 bid, float32 ask
    volume, float32 bid volume. Prices are integers scaled by the point size.
  - Minute candles: `.../{YYYY}/{MM0}/{DD}/BID_candles_min_1.bi5` (and `ASK_`). This file name is from the
    dukascopy-node / community code; verify before relying on it.
  - From this sandbox: one request returned HTTP 404 (the host is reachable), but most were **reset by the server**.
    Try from Boss's machine or a host on the allow-list, or use `npx dukascopy-node` (MIT-licensed tool).
  - Instruments confirmed on the dukascopy-node list: `usa500idxusd`, `usatechidxusd`, `usa30idxusd`, `jpnidxjpy`,
    `hkgidxhkd`, `chiidxusd` (China A50), `ausidxaud`, `dollaridxusd` (DXY proxy), `brentcmdusd`, `lightcmdusd` (WTI),
    `ustbondtrusd` (US T-bond).
  - Index CFDs have intraday data from about 2011-09 per a community table (verify each). **No USDINR, no INR pair, no
    India index, no KOSPI** were visible.
  - These are Dukascopy CFD quotes, not exchange futures. Use them for research only; check Dukascopy's terms before
    any redistribution.
- **NSE archives**
  - `https://archives.nseindia.com/content/nsccl/fao_participant_oi_DDMMYYYY.csv` **works** (checked here: 01 Nov 2024
    returned Client / DII / FII / Pro rows). The repo's of1 already has 2012-2026.
  - FII/DII cash history is not on the archive host. The NSE web API gives only the latest day (h27, of1). NSDL FPI daily
    is the substitute (of1 has 2012+).
- **Stooq** returned a JavaScript proof-of-work page to curl here. h27 saw connection resets. Treat it as unusable from
  this sandbox.
- **Yahoo (yfinance):** reachable here.
  - Limits: 1-minute bars are capped at 7 days per request within the last 30 days; other intraday intervals up to 90
    minutes at 60 days; 1-hour bars at 730 days.
  - So it is useful for **forward collection** and for 1-hour history, not for minute history.

## 11. Methodology

**Sources**
- **Labels**
  - Fixed horizon is simplest: sign of the 15 / 30 / 60-minute return, with a dead zone of about ±0.5× expected cost so
    noise is not labelled.
  - Triple-barrier labels (López de Prado 2018, *Advances in Financial Machine Learning*, Wiley, ch. 3) match the
    option trade better: premium target, stop, time limit. They must use the same barriers as the trade simulator.
- **Purged, embargoed walk-forward:** López de Prado (2018, ch. 7). Drop training samples whose label window overlaps
  the test window, and embargo about one label horizon after each test block. https://en.wikipedia.org/wiki/Purged_cross-validation
  (secondary). With overlapping 15-minute labels at 1-minute steps, plain k-fold leaks badly.
- **Multiple testing**
  - Benjamini & Hochberg (1995, *JRSS-B*).
  - Harvey, Liu & Zhu (2016, *RFS*): t > 3 for new factors.
  - Bailey & López de Prado (2014), "The deflated Sharpe ratio", *J. Portfolio Management* 40(5). Verified (record).
  - White (2000) reality check and Hansen (2005) SPA. The repo already uses BH, White and SPA.
- **Selective prediction / reject option**
  - Chow (1970, *IEEE Trans. Information Theory*, optimal reject rule).
  - El-Yaniv & Wiener (2010, *JMLR*, risk-coverage curves).
  - Geifman & El-Yaniv (2017, NeurIPS, "Selective classification for deep neural networks"; arXiv 1705.08500, verified
    listing).
  - Applied to trading: "Trading via selective classification" (arXiv 2110.14914; unverified content).
  - Report the **accuracy-coverage curve** on walk-forward predictions. Pick the confidence threshold *in the training
    folds only*. In the holdout, report accuracy at that fixed threshold with a binomial CI and the number of trades.
- **Calibration and evaluation**
  - Calibrate probabilities (isotonic or Platt within the training folds).
  - Evaluate with log-loss, Brier and AUC. **The decision metric is net ₹ after the §0 cost model**, not accuracy.
  - Compare each model against an own-lags baseline (Diebold-Mariano on log-loss), not against 50%.
- **Power.** To show 58% vs 50% at α = 0.05 (one-sided, 80% power) takes about 240 independent trades. Showing 55% takes
  about 620. At 10% coverage of 15-minute bars that is 2-6 months of sessions, but bars in one day are correlated.
  Cluster by day.

**Testable plan for H12 (selective-prediction wrapper).** Use any feature set: the earlier R-series features plus the
new ones from H1, H5 and H7.
- Find out whether the top-k% most confident walk-forward predictions reach the §0 break-even accuracy (57-61%) at a
  coverage that still gives at least 1 trade a week.
- **Data:** whatever H1-H7 use.

---

## Ranked: the 10 most promising hypotheses that can be tested with free data

Ranked by (prior strength × novelty to this repo × data access). Honest summary: **every prior is weak**. The strongest
published intraday effect (§1) gets the sign right only 55-56% of the time, and break-even for a buyer is about 57-61%.

| # | hypothesis | signal source | why it ranks here | data (free) | already in repo? |
|---|---|---|---|---|---|
| 1 | **H1 + H5: rest-of-day → last 30 min (14:40→15:10), switched by the sign of dealer gamma** (momentum when short-gamma, reversal when long-gamma) | index; option-chain OI as the condition | the best-documented intraday effect anywhere (JFE 2021, 45 years, 62 futures), with a mechanism (short gamma) that plausibly fits India, where retail are net option buyers | 1-minute index (have), F&O bhavcopy strike OI, participant OI (have) | Gao version null (corr −0.08 to 0); **the gamma interaction was not tested** |
| 2 | **H4: expiry-day morning-rally → afternoon reversal** (the pattern in SEBI's order), split before / after Nov 2024 and Jul 2025 | index; constituents; OI context | a documented large-player pattern; directly about direction on a known day; regime risk is high | 1-minute index and constituents (have), expiry calendar, bhavcopy | expiry atlas (r118) exists; this exact conditional likely untested |
| 3 | **H7: minute-level ES / Nikkei / HSI / A50 / Brent / USDINR moves during NSE hours → next 15 min of NIFTY futures** | foreign underlyings | the one cross-asset form not tested (h27 used daily and 1-hour bars); GIFT / US lead is documented for the *open* | Dukascopy 1-minute (from about 2011; fetch from Boss's machine), NSE USDINR futures via Dhan / Kite | partly (h27 at the open only) |
| 4 | **H12: selective prediction** on the existing R-series features plus H1 / H5 / H7, checked against the §0 break-even curve | as the features | the only route from AUC 0.52 to a 58%+ hit rate on a subset; cheap, uses existing pipelines | existing | the reject-option framing is likely new |
| 5 | **H8: large foreign shock in NSE hours (ES move > 2σ in 15 min) → NIFTY follows within 30 min** | foreign underlying | rare but clean; h33 tested Indian shocks, not foreign ones | Dukascopy 1-minute + index 1-minute | no |
| 6 | **H6: top-10 constituents' residual vs NIFTY *futures* (not spot) → next 15 min** | constituents | staleness theory; futures-vs-spot lead is useless for options, so this tests the only usable version | NIFTY-50 stock minutes (have), futures minutes | h39 / row 40 said no lead (via stock options) |
| 7 | **H10: pre-open imbalance (equity since 2010; index futures since 8 Dec 2025) → 09:15-10:15** | underlying auction | no literature at all; truly new; but needs forward recording | Kite stream 09:00-09:08, recorded from now on | no |
| 8 | **H2: does the first-30-min reaction to the gap extend or retrace → 09:45-11:00** | index | cheap; prior weak (h27 fade flipped) | 1-minute index | close cousins tested |
| 9 | **H9: FII futures-position change that disagrees with the gap → first-hour reversal** | participant OI | data already built (of1); the main effect is exhausted (gap only), so only this conditional is left | participant OI, 1-minute index | main effect yes |
| 10 | **H11: pre-FOMC and RBI-day drift in NIFTY / BANKNIFTY** | index + calendar | US drift has disappeared since 2016; RBI studies find none; very low power | public calendars + index | events tested for straddles only |

Not recommended (evidence says null or unusable for a buyer):
- Tick-level OFI (§3): it decays in seconds to minutes and needs depth history.
- PCR, smirk or plain GEX as a *direction* signal (§4; repo h18 and row 27).
- Futures-leads-spot (options already track the futures).
- Next-day FII cash flow.

## Data-source table

| source | what | granularity / coverage | how to fetch | caveats |
|---|---|---|---|---|
| **Dhan (project's existing)** | NIFTY / BANKNIFTY / SENSEX index, India VIX, NIFTY-50 stocks, options, NSE currency futures, MCX crude | 1, 5, 15, 25, 60 minutes; up to about 5 years intraday; **expired futures' intraday not served** (Dhan FAQ) | DhanHQ v2 `charts/intraday` (≤ 90 days per call) | needs a token; expired-contract intraday gaps (USDINR, crude) — stitch active contracts going forward |
| **Zerodha Kite Connect historical** | indices, NFO / CDS / MCX futures | minute bars; `continuous=1` for NFO / MCX futures (CDS unverified) | `/instruments/historical/{token}/minute` | paid API add-on; limits per call (minute ≈ 60 days per request) |
| **Dukascopy** | USA500.IDX, USATECH.IDX, USA30.IDX, JPN.IDX, HKG.IDX, CHI.IDX (A50), AUS.IDX, DOLLAR.IDX, BRENT.CMD, LIGHT.CMD (WTI), USTBOND.TR, FX majors | tick and 1-minute; index CFDs from about 2011-09 (verify per symbol); FX from about 2003 | `https://datafeed.dukascopy.com/datafeed/{SYM}/{YYYY}/{MM-1}/{DD}/{HH}h_ticks.bi5` (LZMA, 20-byte big-endian records); 1-minute: `.../{DD}/BID_candles_min_1.bi5` (verify); or `npx dukascopy-node -i usa500idxusd -from 2015-01-01 -to 2026-11-30 -t m1 -f csv` | **connection reset from this sandbox**; CFD quotes, not exchange prints; no INR, India or KOSPI; check terms before any redistribution |
| **Yahoo / yfinance** | ES=F, NQ=F, ^N225, ^HSI, ^KS11, INR=X, BZ=F, CL=F, DX-Y.NYB, ^TNX, ^NSEI | 1 minute: last 30 days (7 days per request); ≤ 90 minutes: 60 days; 1 hour: 730 days; daily: decades | `yfinance` (cookie + crumb; h27 hit 429s without it) | unofficial; personal use; **use for forward collection** (run daily, keep 1-minute) |
| **Alpha Vantage** | US stocks / ETFs (SPY, QQQ as ES / NQ proxies during US hours only) | 1-minute by month back to 2000-01 (`month=YYYY-MM&outputsize=full`) | REST, free key | free tier about 25 calls a day (secondary sources; verify); US hours only, so little overlap with NSE |
| **Polygon / Massive free** | US stocks / ETFs | minute aggregates, about 2 years history, end of day | REST, 5 calls a minute | indices and futures need paid plans; US hours only |
| **FirstRate Data** | US futures / ETF 1-minute | free *samples* only | website | full history is paid |
| **Stooq** | daily indices / FX; limited intraday | — | `stooq.com/q/d/l/` | JS challenge / resets from this sandbox (unusable here) |
| **NSE archives** | participant-wise OI and volume; F&O and CM bhavcopies (strike OI); FII derivative stats | daily; participant OI 2012+ | `archives.nseindia.com/content/nsccl/fao_participant_oi_DDMMYYYY.csv` (verified working); `fao_participant_vol_…`; bhavcopy UDiFF zips | needs a browser user-agent; slow; some damaged days (of1 lists them) |
| **NSDL FPI** | FPI daily net investment (equity / debt / derivatives) | daily, 2012+ in the repo (of1) | NSDL FPI reports | reported with a lag; provisional |
| **NSE FII/DII cash (provisional)** | FII / DII net cash buy-sell | daily | NSE web API — **latest day only** | no free history (h27, of1) |
| **GIFT Nifty (NSE IX)** | GIFT Nifty futures | no free intraday history found; the JRFM 2025 paper used Bloomberg | — | forward-record from a broker feed if needed; trading moved from SGX to NSE IX on 3 Jul 2023 (series break) |
| **NSE pre-open** | equity pre-open (since 2010); index / stock futures pre-open (since 8 Dec 2025) | indicative price and quantities, 09:00-09:08 | live only (Kite quote / full stream; NSE website) | historical order data is paid; **forward-record** |
| **Calendars** | FOMC (federalreserve.gov), RBI MPC (rbi.org.in), NSE / BSE expiry calendars, Union Budget, election dates | event dates and times | public pages | NSE weekly expiry moved to Tuesday (Sep 2025); BANKNIFTY monthly only from Nov 2024 |

## References verified in this session (URLs)

- Baltussen, Da, Lammers, Martens 2021 JFE: https://www3.nd.edu/~zda/intramom.pdf
- Gao, Han, Li, Zhou 2018 JFE: https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414
- Rosa 2022 JFM: https://ideas.repec.org/a/wly/jfutmk/v42y2022i12p2218-2234.html
- Zhang & Hua 2024 Risks: https://ideas.repec.org/a/gam/jrisks/v12y2024i11p180-d1519783.html
- Limkriangkrai, Chai, Zheng 2023 PBFJ: https://ideas.repec.org/a/eee/pacfin/v80y2023ics0927538x2300152x.html
- Cont, Kukanov, Stoikov 2014: https://arxiv.org/abs/1011.6402
- Chordia, Roll, Subrahmanyam 2005 JFE: https://ideas.repec.org/a/eee/jfinec/v76y2005i2p271-292.html
- Cont, Cucuringu, Zhang (cross-impact OFI): https://arxiv.org/abs/2112.13213
- Nittur Anantha, Jain, Maiti 2025 (BANKNIFTY OBI): https://arxiv.org/html/2507.22712v2
- Pan & Poteshman 2006 RFS: https://ideas.repec.org/a/oup/rfinst/v19y2006i3p871-908.html
- Xing, Zhang, Zhao 2010 JFQA: https://ideas.repec.org/a/cup/jfinqa/v45y2010i03p641-662_00.html
- Ni, Pearson, Poteshman, White 2021 RFS: https://ideas.repec.org/a/oup/rfinst/v34y2021i4p1952-1986..html
- Muravyev & Ni 2020 JFE: https://ideas.repec.org/a/eee/jfinec/v136y2020i1p219-238.html
- Sarkar, Guha Deb, Panda 2025 JRFM (GIFT Nifty): https://mdpi.com/1911-8074/18/9/527
- Lucca & Moench (NY Fed SR512): https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf
- Kurov, Wolfe, Gilbert 2021 FRL: https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html
- RBI WPS 03/2024: https://website.rbi.org.in/documents/87730/30842423/WPS+No.+03+2024+Equity+Markets+and+Monetary+Policy+Surprises.pdf
- SEBI Jane Street interim order (3 Jul 2025): https://www.sebi.gov.in/enforcement/orders/jul-2025/interim-order-in-the-matter-of-index-manipulation-by-jane-street-group_95040.html
  ; Oxford summary: https://blogs.law.ox.ac.uk/oblb/blog-post/2025/07/jane-street-and-expiry-day-trap-unpacking-sebis-crackdown-algorithmic
- NSE F&O pre-open circular: https://nsearchives.nseindia.com/content/circulars/FAOP71640.pdf
- Chhimwal, Pandey, Pandey 2025 (BANKNIFTY expiry day change): https://ideas.repec.org/a/kap/revdev/v28y2025i3d10.1007_s11147-025-09221-8.html
- dukascopy-node (instrument list): https://github.com/Leo4815162342/dukascopy-node

Unverified (title or secondary summary only):
- India intraday-momentum working paper (ResearchGate 383567351)
- the Nottingham 16-market paper
- Barbon & Buraschi exact results
- the Managerial Finance 2023 SGX-DJIA authors
- NSE Paper 39 authors
- the Groww FII study
- Acharya, Anshuman, Kumar's numbers
- the Dukascopy candle-file name and start dates
- Alpha Vantage free-tier limit
- Kite CDS continuous data
