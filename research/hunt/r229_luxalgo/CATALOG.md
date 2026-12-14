# R229 catalogue: the LuxAlgo Library (every page)

Boss asked (14 Dec 2026): "LuxAlgo Library: The Trading & Technical Analysis Encyclopedia https://share.google/ILl2aizgB06fKyygO - Go through each and every strategies indicator present the above url, and find the results from the back test".

- The link: https://share.google/ILl2aizgB06fKyygO -> 302 https://www.google.com/share.google?q=ILl2aizgB06fKyygO -> https://www.luxalgo.com/library/.
- The list: https://www.luxalgo.com/library.md (857 indicators in 16 families) + sitemaps https://www.luxalgo.com/sitemap-0.xml, https://www.luxalgo.com/server-sitemap.xml (857 indicator + 801 concept pages).
- Reading: each page read as its markdown copy (<page>.md, served by the site for machine readers); fetched 14 Dec 2026, 3 at a time; none refused.
- Licence: https://www.luxalgo.com/library/license/ (v1.0, free with attribution).
- Rules below are short paraphrases; every row links its page. Built by the 8 slice agents, checked and merged by `r229catalog.py`. Machine-readable: `catalog.json`.

## Counts

- Pages: 1658 (857 indicators, 801 concepts); 716 merged into another row (a concept page into its indicator, or a true duplicate), leaving 942 distinct items.
- By class (distinct items): long_term 25, needs_external 110, no_rule 286, rule 521.
- Testable: yes / proxy 507; priced in R229 306 (x 9 exits = 2754 variants); testable but not priced (the 3,000-variant cap) 201.
- Already tested in R219 / R220 (same rule): 13; near an R219 rule: 113; the rest are new.

Classes: rule = a tradable entry with a direction on price; no_rule = definition, education or display only; needs_external = a rule needing data we lack (index volume, order flow, other symbols, news...); option_selling / long_term = listed, not tested (Boss buys options intraday); duplicate = merged.

## Concepts: unlabelled (43)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0001 | [0DTE Flow Effects](https://www.luxalgo.com/library/concept/0dte-flow-effects/) | needs_external | no: dealer / 0DTE option flow data |  |  |  |
| C0026 | [ALMA](https://www.luxalgo.com/library/concept/alma/) | no_rule | no: definition of the ALMA average; no entry rule on the page |  |  |  |
| C0048 | [Autocorrelation Periodogram](https://www.luxalgo.com/library/concept/autocorrelation-periodogram/) | no_rule | no: cycle-measurement method; no entry rule |  |  |  |
| C0064 | [Beta](https://www.luxalgo.com/library/concept/beta/) | needs_external | no: beta needs a benchmark / second asset |  |  |  |
| C0078 | [Breakeven Move Rules](https://www.luxalgo.com/library/concept/breakeven-move-rules/) | no_rule | no: trade-management rules for moving a stop to breakeven; no entry |  |  |  |
| C0086 | [Bullish Percent Index](https://www.luxalgo.com/library/concept/bullish-percent-index/) | needs_external | no: market breadth (point-and-figure buy signals across stocks) |  |  |  |
| C0140 | [Credit Spreads](https://www.luxalgo.com/library/concept/credit-spreads/) | needs_external | no: corporate bond spreads |  |  |  |
| C0157 | [Dark Pool Prints](https://www.luxalgo.com/library/concept/dark-pool-prints/) | needs_external | no: off-exchange print data |  |  |  |
| C0168 | [DEMA](https://www.luxalgo.com/library/concept/dema/) | no_rule | no: definition of the DEMA average; no entry rule on the page |  |  |  |
| C0197 | [DXY Correlation Regimes](https://www.luxalgo.com/library/concept/dxy-correlation-regimes/) | needs_external | no: dollar index (a second asset) |  |  |  |
| C0222 | [Equal-weight vs Cap-weight Ratio](https://www.luxalgo.com/library/concept/equal-weight-vs-cap-weight-ratio/) | needs_external | no: equal-weight and cap-weight index pair |  |  |  |
| C0225 | [ES Fair-value Basis](https://www.luxalgo.com/library/concept/es-fair-value-basis/) | needs_external | no: ES futures vs cash fair value (US data) |  |  |  |
| C0237 | [Expected Move](https://www.luxalgo.com/library/concept/expected-move/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0269 | [Futures Basis](https://www.luxalgo.com/library/concept/futures-basis/) | needs_external | no: futures basis (futures and spot series side by side) |  |  |  |
| C0292 | [Geometric MA](https://www.luxalgo.com/library/concept/geometric-ma/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0306 | [Heikin Ashi](https://www.luxalgo.com/library/concept/heikin-ashi/) | rule | yes | cap | S040 (near) |  |
| C0309 | [Hidden Markov / Markov-switching Regimes](https://www.luxalgo.com/library/concept/hidden-markov-markov-switching-regimes/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0386 | [LOESS Smoothing](https://www.luxalgo.com/library/concept/loess-smoothing/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0391 | [LSMA](https://www.luxalgo.com/library/concept/lsma/) | no_rule | no: definition of the least-squares moving average; no entry rule on the page |  |  |  |
| C0392 | [LSTM / Recurrent Networks](https://www.luxalgo.com/library/concept/lstm-recurrent-networks/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0403 | [Market Efficiency & Regime Persistence Measures](https://www.luxalgo.com/library/concept/market-efficiency-and-regime-persistence-measures/) | no_rule | no: statistical measures (efficiency ratio, Hurst); no entry rule |  |  |  |
| C0411 | [Max Pain](https://www.luxalgo.com/library/concept/max-pain/) | needs_external | no: strike-level open interest (the chain) |  | S096 (near) |  |
| C0415 | [McGinley Dynamic](https://www.luxalgo.com/library/concept/mcginley-dynamic/) | no_rule | no: definition of the McGinley Dynamic; no entry rule on the page |  |  |  |
| C0485 | [PCA](https://www.luxalgo.com/library/concept/pca/) | needs_external | no: principal components across many series |  |  |  |
| C0546 | [Real Yields](https://www.luxalgo.com/library/concept/real-yields/) | no_rule | no: concept page: definition / education |  |  |  |
| C0547 | [Realized Volatility](https://www.luxalgo.com/library/concept/realized-volatility/) | no_rule | no: no entry rule on the page |  |  |  |
| C0569 | [Risk Reversals](https://www.luxalgo.com/library/concept/risk-reversals/) | needs_external | no: option implied-volatility skew (25-delta risk reversals) |  |  |  |
| C0590 | [Santa Claus Rally](https://www.luxalgo.com/library/concept/santa-claus-rally/) | long_term | no: a calendar window of daily closes (last 5 December + first 2 January sessions); multi-day, no intraday form |  |  |  |
| C0599 | [sell-in-May](https://www.luxalgo.com/library/concept/sell-in-may/) | long_term | no: a half-year equity calendar rule |  |  |  |
| C0610 | [Signal Decomposition](https://www.luxalgo.com/library/concept/signal-decomposition/) | no_rule | no: concept page: definition / education |  |  |  |
| C0615 | [SKEW Index](https://www.luxalgo.com/library/concept/skew-index/) | needs_external | no: another index |  |  |  |
| C0635 | [Stationarity & Efficiency Tests](https://www.luxalgo.com/library/concept/stationarity-and-efficiency-tests/) | no_rule | no: statistical tests; no entry rule |  |  |  |
| C0645 | [Strike Walls](https://www.luxalgo.com/library/concept/strike-walls/) | no_rule | no: option-positioning context (call / put walls); no entry rule stated |  |  |  |
| C0666 | [Tax-loss Selling Season](https://www.luxalgo.com/library/concept/tax-loss-selling-season/) | long_term | no: a year-end stock-selection calendar effect |  |  |  |
| C0667 | [TEMA](https://www.luxalgo.com/library/concept/tema/) | no_rule | no: concept page: definition / education |  |  |  |
| C0700 | [TRIN](https://www.luxalgo.com/library/concept/trin/) | needs_external | no: needs NYSE breadth internals (advancers / decliners and their volume) |  |  | TRIN well below 1.0 (buying pressure); TRIN well above 1.0 |
| C0726 | [Vanna/charm Flows](https://www.luxalgo.com/library/concept/vanna-charm-flows/) | needs_external | no: dealer vanna / charm needs the whole chain's OI and greeks with dealer-side assumptions |  |  |  |
| C0730 | [VIX Term Structure](https://www.luxalgo.com/library/concept/vix-term-structure/) | no_rule | no: concept page: definition / education |  |  |  |
| C0743 | [Volatility Term Structure](https://www.luxalgo.com/library/concept/volatility-term-structure/) | needs_external | no: implied-volatility term structure |  |  |  |
| C0763 | [VVIX](https://www.luxalgo.com/library/concept/vvix/) | needs_external | no: needs the VVIX index (options on VIX); no Indian equivalent in the lake |  |  |  |
| C0767 | [VWMA](https://www.luxalgo.com/library/concept/vwma/) | no_rule | no: a volume-weighted average; the VWMA vs SMA spread is a read, not an entry (index volume also missing) |  |  |  |
| C0786 | [WMA](https://www.luxalgo.com/library/concept/wma/) | no_rule | no: no entry rule on the page |  |  |  |
| C0795 | [Yield Curve](https://www.luxalgo.com/library/concept/yield-curve/) | needs_external | no: government bond yields |  |  |  |

## Concepts: Backtesting & Validation (2)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0335 | [In-sample / Out-of-sample Split](https://www.luxalgo.com/library/concept/in-sample-out-of-sample-split/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0125 |
| C0481 | [Parameter Stability](https://www.luxalgo.com/library/concept/parameter-stability/) | no_rule | no: concept page; its Library implementation L0007 carries the rule |  |  | merged into L0007 |

## Concepts: Breadth, Sentiment & External Data (38)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0022 | [Advance/decline Internals](https://www.luxalgo.com/library/concept/advance-decline-internals/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0794 (market-breadth-toolkit) |  |  | merged into L0794 |
| C0073 | [Breadth Omens](https://www.luxalgo.com/library/concept/breadth-omens/) | needs_external | no: NYSE new highs / new lows (Hindenburg Omen) |  |  |  |
| C0074 | [Breadth Thrusts](https://www.luxalgo.com/library/concept/breadth-thrusts/) | needs_external | no: advance / decline breadth (Zweig thrust) |  |  | 10-day EMA of A/(A+D) from < 0.40 to > 0.615 within 10 sessions |
| C0138 | [COT Analysis](https://www.luxalgo.com/library/concept/cot-analysis/) | needs_external | no: CFTC COT reports |  |  |  |
| C0141 | [Cross-exchange Price Spread](https://www.luxalgo.com/library/concept/cross-exchange-price-spread/) | needs_external | no: two-venue prices |  |  |  |
| C0143 | [Crypto Cycle Models](https://www.luxalgo.com/library/concept/crypto-cycle-models/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0796 (bitcoin-power-law) |  |  | merged into L0796 |
| C0144 | [Crypto Dominance](https://www.luxalgo.com/library/concept/crypto-dominance/) | needs_external | no: crypto market caps |  |  |  |
| C0150 | [Currency Strength Meter](https://www.luxalgo.com/library/concept/currency-strength-meter/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0807 (currency-strength) |  |  | merged into L0807 |
| C0178 | [Distribution Days](https://www.luxalgo.com/library/concept/distribution-days/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0815 (distribution-days) |  |  | merged into L0815 |
| C0231 | [Exchange & Stablecoin Flows](https://www.luxalgo.com/library/concept/exchange-and-stablecoin-flows/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0805 (stablecoin-dominance) |  |  | merged into L0805 |
| C0243 | [Fear & Greed Index](https://www.luxalgo.com/library/concept/fear-and-greed-index/) | needs_external | no: CNN / crypto Fear & Greed composite |  |  |  |
| C0262 | [Follow-through Day](https://www.luxalgo.com/library/concept/follow-through-day/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0816 (follow-through-day) |  |  | merged into L0816 |
| C0268 | [Funding Rate](https://www.luxalgo.com/library/concept/funding-rate/) | needs_external | no: perpetual funding rates |  |  |  |
| C0272 | [Gamma Exposure](https://www.luxalgo.com/library/concept/gamma-exposure/) | needs_external | no: gamma exposure needs every strike's gamma x OI; a regime read, not an entry |  |  |  |
| C0331 | [Implied Volatility](https://www.luxalgo.com/library/concept/implied-volatility/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0806 (implied-volatility) |  |  | merged into L0806 |
| C0340 | [Intermarket Analysis](https://www.luxalgo.com/library/concept/intermarket-analysis/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0799 (intermarket-swing-projection) |  |  | merged into L0799 |
| C0382 | [Liquidation Clusters](https://www.luxalgo.com/library/concept/liquidation-clusters/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0793 (liquidation-levels) |  |  | merged into L0793 |
| C0389 | [Long/short Account Ratio](https://www.luxalgo.com/library/concept/long-short-account-ratio/) | needs_external | no: exchange long/short account ratios |  |  |  |
| C0414 | [McClellan Oscillator](https://www.luxalgo.com/library/concept/mcclellan-oscillator/) | needs_external | no: NYSE net advances |  |  |  |
| C0438 | [MVRV](https://www.luxalgo.com/library/concept/mvrv/) | needs_external | no: on-chain realized cap |  |  |  |
| C0445 | [New Highs − New Lows](https://www.luxalgo.com/library/concept/new-highs-new-lows/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0794 (market-breadth-toolkit) |  |  | merged into L0794 |
| C0451 | [NVT Ratio](https://www.luxalgo.com/library/concept/nvt-ratio/) | needs_external | no: on-chain transaction value |  |  |  |
| C0454 | [On-chain Valuation Suite](https://www.luxalgo.com/library/concept/on-chain-valuation-suite/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0803 (on-chain-analysis) |  |  | merged into L0803 |
| C0460 | [Open Interest](https://www.luxalgo.com/library/concept/open-interest/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0801 (open-interest-chart) |  |  | merged into L0801 |
| C0483 | [Participation Divergence at Index Highs](https://www.luxalgo.com/library/concept/participation-divergence-at-index-highs/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0814 (participation-divergence-at-index-highs) |  |  | merged into L0814 |
| C0489 | [% Stocks Above 20/50/200-day MA](https://www.luxalgo.com/library/concept/percent-stocks-above-20-50-200-day-ma/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0794 (market-breadth-toolkit) |  |  | merged into L0794 |
| C0507 | [Power-law Growth Curves](https://www.luxalgo.com/library/concept/power-law-growth-curves/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0796 (bitcoin-power-law) |  |  | merged into L0796 |
| C0524 | [Put/call Ratio](https://www.luxalgo.com/library/concept/put-call-ratio/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0812 (put-call-ratio) |  |  | merged into L0812 |
| C0541 | [Ratio Charts](https://www.luxalgo.com/library/concept/ratio-charts/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0805 (stablecoin-dominance) |  |  | merged into L0805 |
| C0555 | [Relative Rotation Graphs](https://www.luxalgo.com/library/concept/relative-rotation-graphs/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0810 (relative-strength-scatter-plot) |  |  | merged into L0810 |
| C0556 | [Relative Strength Comparative](https://www.luxalgo.com/library/concept/relative-strength-comparative/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0810 (relative-strength-scatter-plot) |  |  | merged into L0810 |
| C0595 | [Sector Breadth](https://www.luxalgo.com/library/concept/sector-breadth/) | needs_external | no: sector constituents' breadth |  |  |  |
| C0596 | [Sector Rotation Model](https://www.luxalgo.com/library/concept/sector-rotation-model/) | needs_external | no: sector relative performance |  |  |  |
| C0621 | [SOPR](https://www.luxalgo.com/library/concept/sopr/) | needs_external | no: on-chain spent outputs |  |  |  |
| C0677 | [TICK Index](https://www.luxalgo.com/library/concept/tick-index/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0808 (tick-arbitrage-toolkit) |  |  | merged into L0808 |
| C0718 | [Up/down Volume](https://www.luxalgo.com/library/concept/up-down-volume/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0809 (up-down-volume) |  |  | merged into L0809 |
| C0729 | [VIX](https://www.luxalgo.com/library/concept/vix/) | no_rule | no: US VIX reading guide: regime filter and contrarian context, 'not a timing signal by themselves' |  |  |  |
| C0777 | [Whale-wallet Tracking](https://www.luxalgo.com/library/concept/whale-wallet-tracking/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0811 (crypto-wallets-profitability-performance) |  |  | merged into L0811 |

## Concepts: Chart & Candlestick Patterns (88)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0006 | [Abandoned Baby](https://www.luxalgo.com/library/concept/abandoned-baby/) | duplicate | no: merged into L0629, its Library implementation, which carries the rule |  |  | merged into L0629 |
| C0036 | [Ascending Base](https://www.luxalgo.com/library/concept/ascending-base/) | duplicate | no: merged into L0569, its Library implementation, which carries the rule |  |  | merged into L0569 |
| C0037 | [Ascending/descending/symmetrical Triangle](https://www.luxalgo.com/library/concept/ascending-descending-symmetrical-triangle/) | duplicate | no: merged into L0630, its Library implementation, which carries the rule |  |  | merged into L0630 |
| C0059 | [Bart Pattern](https://www.luxalgo.com/library/concept/bart-pattern/) | duplicate | no: merged into L0580, its Library implementation, which carries the rule |  |  | merged into L0580 |
| C0062 | [Belt Hold](https://www.luxalgo.com/library/concept/belt-hold/) | duplicate | no: merged into L0587, its Library implementation, which carries the rule |  |  | merged into L0587 |
| C0076 | [Breakaway Gap](https://www.luxalgo.com/library/concept/breakaway-gap/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0497 |  |  | merged into L0497 |
| C0080 | [Breakout Confirmation](https://www.luxalgo.com/library/concept/breakout-confirmation/) | no_rule | no: a confirmation checklist (closes, buffers, volume, retest) for any level; no direction of its own |  |  |  |
| C0082 | [Broadening Formation](https://www.luxalgo.com/library/concept/broadening-formation/) | no_rule | no: a regime read (widening swings); the page says it establishes regime, not direction |  |  |  |
| C0083 | [Bull/bear Flag](https://www.luxalgo.com/library/concept/bull-bear-flag/) | duplicate | no: merged into L0576, its Library implementation, which carries the rule |  |  | merged into L0576 |
| C0084 | [Bullish/bearish Engulfing](https://www.luxalgo.com/library/concept/bullish-bearish-engulfing/) | duplicate | no: merged into L0583, its Library implementation, which carries the rule |  |  | merged into L0583 |
| C0087 | [Bump-and-run Reversal](https://www.luxalgo.com/library/concept/bump-and-run-reversal/) | duplicate | no: merged into L0631, its Library implementation, which carries the rule |  |  | merged into L0631 |
| C0094 | [Candlestick Patterns](https://www.luxalgo.com/library/concept/candlestick-patterns/) | no_rule | no: an overview of the candlestick catalogue |  |  |  |
| C0111 | [Channel Continuation](https://www.luxalgo.com/library/concept/channel-continuation/) | duplicate | no: merged into L0573, its Library implementation, which carries the rule |  |  | merged into L0573 |
| C0116 | [Classic Bar Setups](https://www.luxalgo.com/library/concept/classic-bar-setups/) | duplicate | no: merged into L0607, its Library implementation, which carries the rule |  |  | merged into L0607 |
| C0122 | [Common Gap](https://www.luxalgo.com/library/concept/common-gap/) | duplicate | no: merged into L0592, its Library implementation, which carries the rule |  |  | merged into L0592 |
| C0123 | [Complex H&S](https://www.luxalgo.com/library/concept/complex-h-and-s/) | duplicate | no: merged into L0632, its Library implementation, which carries the rule |  |  | merged into L0632 |
| C0147 | [Cup & Handle](https://www.luxalgo.com/library/concept/cup-and-handle/) | duplicate | no: merged into L0606, its Library implementation, which carries the rule |  |  | merged into L0606 |
| C0148 | [Cup-with-handle Base](https://www.luxalgo.com/library/concept/cup-with-handle-base/) | duplicate | no: merged into L0633, its Library implementation, which carries the rule |  |  | merged into L0633 |
| C0156 | [Dark Cloud Cover](https://www.luxalgo.com/library/concept/dark-cloud-cover/) | duplicate | no: merged into L0626, its Library implementation, which carries the rule |  |  | merged into L0626 |
| C0160 | [Dead-cat Bounce](https://www.luxalgo.com/library/concept/dead-cat-bounce/) | duplicate | no: merged into L0634, its Library implementation, which carries the rule |  |  | merged into L0634 |
| C0173 | [Diamond Top/bottom](https://www.luxalgo.com/library/concept/diamond-top-bottom/) | duplicate | no: merged into L0603, its Library implementation, which carries the rule |  |  | merged into L0603 |
| C0182 | [Doji](https://www.luxalgo.com/library/concept/doji/) | duplicate | no: concept page; its Library implementation L0420 carries the rule |  |  | merged into L0420 |
| C0190 | [Double-bottom Base](https://www.luxalgo.com/library/concept/double-bottom-base/) | duplicate | no: merged into L0622, its Library implementation, which carries the rule |  |  | merged into L0622 |
| C0192 | [Double Top/bottom](https://www.luxalgo.com/library/concept/double-top-bottom/) | duplicate | no: merged into L0602, its Library implementation, which carries the rule |  |  | merged into L0602 |
| C0194 | [Dragonfly Doji](https://www.luxalgo.com/library/concept/dragonfly-doji/) | duplicate | no: merged into L0620, its Library implementation, which carries the rule |  |  | merged into L0620 |
| C0217 | [Engulfing Bar](https://www.luxalgo.com/library/concept/engulfing-bar/) | duplicate | no: merged into L0582, its Library implementation, which carries the rule |  |  | merged into L0582 |
| C0227 | [Evening Star](https://www.luxalgo.com/library/concept/evening-star/) | duplicate | no: merged into L0578, its Library implementation, which carries the rule |  |  | merged into L0578 |
| C0233 | [Exhaustion Bar](https://www.luxalgo.com/library/concept/exhaustion-bar/) | duplicate | no: merged into L0589, its Library implementation, which carries the rule |  |  | merged into L0589 |
| C0234 | [Exhaustion Gap](https://www.luxalgo.com/library/concept/exhaustion-gap/) | duplicate | no: merged into L0595, its Library implementation, which carries the rule |  |  | merged into L0595 |
| C0254 | [Final Flag](https://www.luxalgo.com/library/concept/final-flag/) | duplicate | no: merged into L0635, its Library implementation, which carries the rule |  |  | merged into L0635 |
| C0260 | [Flat Base](https://www.luxalgo.com/library/concept/flat-base/) | duplicate | no: merged into L0624, its Library implementation, which carries the rule |  |  | merged into L0624 |
| C0280 | [Gap-and-go](https://www.luxalgo.com/library/concept/gap-and-go/) | rule | yes | cap | S012 (near) | a gap up that holds; buy the break of the opening-range high; gap-down mirror; exit: trade back into the gap kills it |
| C0281 | [Gap Fill](https://www.luxalgo.com/library/concept/gap-fill/) | duplicate | no: merged into L0568, its Library implementation, which carries the rule |  |  | merged into L0568 |
| C0296 | [Gravestone Doji](https://www.luxalgo.com/library/concept/gravestone-doji/) | duplicate | no: merged into L0596, its Library implementation, which carries the rule |  |  | merged into L0596 |
| C0299 | [Hammer](https://www.luxalgo.com/library/concept/hammer/) | duplicate | no: merged into L0583, its Library implementation, which carries the rule |  |  | merged into L0583 |
| C0300 | [Hanging Man](https://www.luxalgo.com/library/concept/hanging-man/) | duplicate | no: merged into L0579, its Library implementation, which carries the rule |  |  | merged into L0579 |
| C0301 | [Harami](https://www.luxalgo.com/library/concept/harami/) | duplicate | no: merged into L0599, its Library implementation, which carries the rule |  |  | merged into L0599 |
| C0305 | [Head & Shoulders](https://www.luxalgo.com/library/concept/head-and-shoulders/) | duplicate | no: merged into L0584, its Library implementation, which carries the rule |  |  | merged into L0584 |
| C0311 | [High Tight Flag](https://www.luxalgo.com/library/concept/high-tight-flag/) | duplicate | no: merged into L0636, its Library implementation, which carries the rule |  |  | merged into L0636 |
| C0312 | [High-wave Candle](https://www.luxalgo.com/library/concept/high-wave-candle/) | duplicate | no: merged into L0623, its Library implementation, which carries the rule |  |  | merged into L0623 |
| C0314 | [Hikkake](https://www.luxalgo.com/library/concept/hikkake/) | duplicate | no: merged into L0613, its Library implementation, which carries the rule |  |  | merged into L0613 |
| C0338 | [Inside Bar](https://www.luxalgo.com/library/concept/inside-bar/) | duplicate | no: merged into L0575, its Library implementation, which carries the rule |  |  | merged into L0575 |
| C0347 | [Inverse Head & Shoulders](https://www.luxalgo.com/library/concept/inverse-head-and-shoulders/) | duplicate | no: merged into L0610, its Library implementation, which carries the rule |  |  | merged into L0610 |
| C0349 | [Inverted Hammer](https://www.luxalgo.com/library/concept/inverted-hammer/) | duplicate | no: merged into L0601, its Library implementation, which carries the rule |  |  | merged into L0601 |
| C0351 | [IPO Base](https://www.luxalgo.com/library/concept/ipo-base/) | duplicate | no: merged into L0627, its Library implementation, which carries the rule |  |  | merged into L0627 |
| C0352 | [Island Reversal](https://www.luxalgo.com/library/concept/island-reversal/) | duplicate | no: merged into L0600, its Library implementation, which carries the rule |  |  | merged into L0600 |
| C0366 | [Key Reversal](https://www.luxalgo.com/library/concept/key-reversal/) | duplicate | no: merged into L0577, its Library implementation, which carries the rule |  |  | merged into L0577 |
| C0367 | [Kicking](https://www.luxalgo.com/library/concept/kicking/) | duplicate | no: merged into L0637, its Library implementation, which carries the rule |  |  | merged into L0637 |
| C0406 | [Marubozu](https://www.luxalgo.com/library/concept/marubozu/) | duplicate | no: merged into L0617, its Library implementation, which carries the rule |  |  | merged into L0617 |
| C0408 | [Mat Hold](https://www.luxalgo.com/library/concept/mat-hold/) | rule | yes | cap |  | mat hold: long white, gapped small dark candle, two more small, long white at a new high; bearish mirror; exit: the low of the pause |
| C0409 | [Matching Low/high](https://www.luxalgo.com/library/concept/matching-low-high/) | duplicate | no: merged into L0625, its Library implementation, which carries the rule |  |  | merged into L0625 |
| C0416 | [Measure Rule](https://www.luxalgo.com/library/concept/measure-rule/) | no_rule | no: the measure rule: targets only |  |  |  |
| C0418 | [Measured-move Up/down](https://www.luxalgo.com/library/concept/measured-move-up-down/) | duplicate | no: merged into L0618, its Library implementation, which carries the rule |  |  | merged into L0618 |
| C0432 | [Morning Star](https://www.luxalgo.com/library/concept/morning-star/) | duplicate | no: merged into L0605, its Library implementation, which carries the rule |  |  | merged into L0605 |
| C0455 | [On-neck / In-neck / Thrusting](https://www.luxalgo.com/library/concept/on-neck-in-neck-thrusting/) | duplicate | no: merged into L0570, its Library implementation, which carries the rule |  |  | merged into L0570 |
| C0458 | [O'Neil Base Analysis](https://www.luxalgo.com/library/concept/oneil-base-analysis/) | duplicate | no: merged into L0591, its Library implementation, which carries the rule |  |  | merged into L0591 |
| C0473 | [Outside Bar](https://www.luxalgo.com/library/concept/outside-bar/) | duplicate | no: an outside bar with a directional close is L0582's full-range engulfing bar |  |  | merged into L0582 |
| C0487 | [Pennant](https://www.luxalgo.com/library/concept/pennant/) | duplicate | no: merged into L0597, its Library implementation, which carries the rule |  |  | merged into L0597 |
| C0493 | [Piercing Line](https://www.luxalgo.com/library/concept/piercing-line/) | duplicate | no: merged into L0619, its Library implementation, which carries the rule |  |  | merged into L0619 |
| C0494 | [Pin Bar](https://www.luxalgo.com/library/concept/pin-bar/) | duplicate | no: merged into L0574, its Library implementation, which carries the rule |  |  | merged into L0574 |
| C0539 | [Rare Candlestick Formations](https://www.luxalgo.com/library/concept/rare-candlestick-formations/) | duplicate | no: merged into L0598, its Library implementation, which carries the rule |  |  | merged into L0598 |
| C0540 | [Rare Reversal Patterns](https://www.luxalgo.com/library/concept/rare-reversal-patterns/) | duplicate | no: merged into L0604, its Library implementation, which carries the rule |  |  | merged into L0604 |
| C0549 | [Rectangle](https://www.luxalgo.com/library/concept/rectangle/) | duplicate | no: merged into L0586, its Library implementation, which carries the rule |  |  | merged into L0586 |
| C0567 | [Rising/falling Three Methods](https://www.luxalgo.com/library/concept/rising-falling-three-methods/) | duplicate | no: merged into L0571, its Library implementation, which carries the rule |  |  | merged into L0571 |
| C0568 | [Rising/falling Wedge](https://www.luxalgo.com/library/concept/rising-falling-wedge/) | duplicate | no: merged into L0594, its Library implementation, which carries the rule |  |  | merged into L0594 |
| C0579 | [Rounding Top/bottom](https://www.luxalgo.com/library/concept/rounding-top-bottom/) | duplicate | no: merged into L0606, its Library implementation, which carries the rule |  |  | merged into L0606 |
| C0588 | [Runaway Gap](https://www.luxalgo.com/library/concept/runaway-gap/) | duplicate | no: merged into L0612, its Library implementation, which carries the rule |  |  | merged into L0612 |
| C0592 | [Scallop](https://www.luxalgo.com/library/concept/scallop/) | duplicate | no: merged into L0614, its Library implementation, which carries the rule |  |  | merged into L0614 |
| C0607 | [Shooting Star](https://www.luxalgo.com/library/concept/shooting-star/) | duplicate | no: merged into L0583, its Library implementation, which carries the rule |  |  | merged into L0583 |
| C0625 | [Spike and Channel](https://www.luxalgo.com/library/concept/spike-and-channel/) | duplicate | no: merged into L0638, its Library implementation, which carries the rule |  |  | merged into L0638 |
| C0627 | [Spinning Top](https://www.luxalgo.com/library/concept/spinning-top/) | duplicate | no: merged into L0608, its Library implementation, which carries the rule |  |  | merged into L0608 |
| C0669 | [The Strat](https://www.luxalgo.com/library/concept/the-strat/) | duplicate | no: merged into L0575, its Library implementation, which carries the rule |  |  | merged into L0575 |
| C0670 | [Three-bar Reversal](https://www.luxalgo.com/library/concept/three-bar-reversal/) | duplicate | no: merged into L0590, its Library implementation, which carries the rule |  |  | merged into L0590 |
| C0671 | [Three Black Crows](https://www.luxalgo.com/library/concept/three-black-crows/) | duplicate | no: merged into L0609, its Library implementation, which carries the rule |  |  | merged into L0609 |
| C0673 | [Three Inside Up/down](https://www.luxalgo.com/library/concept/three-inside-up-down/) | duplicate | no: merged into L0616, its Library implementation, which carries the rule |  |  | merged into L0616 |
| C0674 | [Three Outside Up/down](https://www.luxalgo.com/library/concept/three-outside-up-down/) | rule | yes | cap |  | three outside up: body-engulfing white candle after a dark one, third close higher; three outside down; exit: the pattern's far extreme |
| C0675 | [Three Rising Valleys/falling Peaks](https://www.luxalgo.com/library/concept/three-rising-valleys-falling-peaks/) | duplicate | no: merged into L0639, its Library implementation, which carries the rule |  |  | merged into L0639 |
| C0676 | [Three White Soldiers](https://www.luxalgo.com/library/concept/three-white-soldiers/) | duplicate | no: merged into L0640, its Library implementation, which carries the rule |  |  | merged into L0640 |
| C0697 | [Tri-star](https://www.luxalgo.com/library/concept/tri-star/) | duplicate | no: merged into L0628, its Library implementation, which carries the rule |  |  | merged into L0628 |
| C0701 | [Triple Top/bottom](https://www.luxalgo.com/library/concept/triple-top-bottom/) | duplicate | no: merged into L0641, its Library implementation, which carries the rule |  |  | merged into L0641 |
| C0708 | [Tweezer Top/bottom](https://www.luxalgo.com/library/concept/tweezer-top-bottom/) | duplicate | no: merged into L0593, its Library implementation, which carries the rule |  |  | merged into L0593 |
| C0710 | [Two-bar Reversal](https://www.luxalgo.com/library/concept/two-bar-reversal/) | duplicate | no: merged into L0572, its Library implementation, which carries the rule |  |  | merged into L0572 |
| C0720 | [Upside/downside Tasuki Gap](https://www.luxalgo.com/library/concept/upside-downside-tasuki-gap/) | duplicate | no: merged into L0621, its Library implementation, which carries the rule |  |  | merged into L0621 |
| C0723 | [V-top/V-bottom](https://www.luxalgo.com/library/concept/v-top-v-bottom/) | duplicate | no: merged into L0611, its Library implementation, which carries the rule |  |  | merged into L0611 |
| C0755 | [Volume Signature per Pattern](https://www.luxalgo.com/library/concept/volume-signature-per-pattern/) | duplicate | no: merged into L0615, its Library implementation, which carries the rule |  |  | merged into L0615 |
| C0773 | [Weekend Gap](https://www.luxalgo.com/library/concept/weekend-gap/) | no_rule | no: the weekend gap of FX / CME crypto; a risk note with a 'modest lean' |  |  |  |
| C0780 | [Wide-range Bar](https://www.luxalgo.com/library/concept/wide-range-bar/) | duplicate | no: merged into L0581, its Library implementation, which carries the rule |  |  | merged into L0581 |
| C0787 | [Wolfe Waves](https://www.luxalgo.com/library/concept/wolfe-waves/) | duplicate | no: merged into L0594, its Library implementation, which carries the rule |  |  | merged into L0594 |

## Concepts: Elliott & Harmonics (33)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0003 | [5-0](https://www.luxalgo.com/library/concept/5-0/) | duplicate | no: merged into L0549, its Library implementation, which carries the rule |  |  | merged into L0549 |
| C0007 | [ABCD](https://www.luxalgo.com/library/concept/abcd/) | duplicate | no: merged into L0550, its Library implementation, which carries the rule |  |  | merged into L0550 |
| C0032 | [Anti-patterns](https://www.luxalgo.com/library/concept/anti-patterns/) | duplicate | no: merged into L0560, its Library implementation, which carries the rule |  |  | merged into L0560 |
| C0055 | [BAMM](https://www.luxalgo.com/library/concept/bamm/) | duplicate | no: merged into L0564, its Library implementation, which carries the rule |  |  | merged into L0564 |
| C0060 | [Bat](https://www.luxalgo.com/library/concept/bat/) | duplicate | no: merged into L0548, its Library implementation, which carries the rule |  |  | merged into L0548 |
| C0088 | [Butterfly](https://www.luxalgo.com/library/concept/butterfly/) | duplicate | no: merged into L0548, its Library implementation, which carries the rule |  |  | merged into L0548 |
| C0121 | [Combination Corrections](https://www.luxalgo.com/library/concept/combination-corrections/) | no_rule | no: Elliott combination corrections: a counting guideline, no entry |  |  |  |
| C0135 | [Corrective Wave](https://www.luxalgo.com/library/concept/corrective-wave/) | duplicate | no: merged into L0545, its Library implementation, which carries the rule |  |  | merged into L0545 |
| C0139 | [Crab](https://www.luxalgo.com/library/concept/crab/) | duplicate | no: the Crab's 1.618 XA completion is one of L0558's auto-fitted templates (Deep Crab) |  |  | merged into L0558 |
| C0154 | [Cypher](https://www.luxalgo.com/library/concept/cypher/) | duplicate | no: merged into L0547, its Library implementation, which carries the rule |  |  | merged into L0547 |
| C0172 | [Diagonals](https://www.luxalgo.com/library/concept/diagonals/) | duplicate | no: merged into L0555, its Library implementation, which carries the rule |  |  | merged into L0555 |
| C0211 | [Elliott Guidelines](https://www.luxalgo.com/library/concept/elliott-guidelines/) | duplicate | no: merged into L0563, its Library implementation, which carries the rule |  |  | merged into L0563 |
| C0212 | [Elliott Hard Rules](https://www.luxalgo.com/library/concept/elliott-hard-rules/) | duplicate | no: merged into L0551, its Library implementation, which carries the rule |  |  | merged into L0551 |
| C0213 | [Elliott Wave Theory](https://www.luxalgo.com/library/concept/elliott-wave-theory/) | duplicate | no: merged into L0545, its Library implementation, which carries the rule |  |  | merged into L0545 |
| C0235 | [Exotic Harmonics](https://www.luxalgo.com/library/concept/exotic-harmonics/) | duplicate | no: merged into L0565, its Library implementation, which carries the rule |  |  | merged into L0565 |
| C0251 | [Fib Wave Relationships](https://www.luxalgo.com/library/concept/fib-wave-relationships/) | duplicate | no: merged into L0545, its Library implementation, which carries the rule |  |  | merged into L0545 |
| C0259 | [Flat](https://www.luxalgo.com/library/concept/flat/) | duplicate | no: merged into L0567, its Library implementation, which carries the rule |  |  | merged into L0567 |
| C0287 | [Gartley](https://www.luxalgo.com/library/concept/gartley/) | duplicate | no: merged into L0548, its Library implementation, which carries the rule |  |  | merged into L0548 |
| C0302 | [Harmonic & Fib Ratio Set](https://www.luxalgo.com/library/concept/harmonic-and-fib-ratio-set/) | duplicate | no: merged into L0548, its Library implementation, which carries the rule |  |  | merged into L0548 |
| C0304 | [Harmonic Patterns](https://www.luxalgo.com/library/concept/harmonic-patterns/) | duplicate | no: merged into L0548, its Library implementation, which carries the rule |  |  | merged into L0548 |
| C0332 | [Impulse](https://www.luxalgo.com/library/concept/impulse/) | duplicate | no: merged into L0545, its Library implementation, which carries the rule |  |  | merged into L0545 |
| C0433 | [Motive Wave](https://www.luxalgo.com/library/concept/motive-wave/) | duplicate | no: merged into L0556, its Library implementation, which carries the rule |  |  | merged into L0556 |
| C0442 | [NeoWave Logic](https://www.luxalgo.com/library/concept/neowave-logic/) | duplicate | no: merged into L0559, its Library implementation, which carries the rule |  |  | merged into L0559 |
| C0506 | [Potential Reversal Zone](https://www.luxalgo.com/library/concept/potential-reversal-zone/) | duplicate | no: merged into L0558, its Library implementation, which carries the rule |  |  | merged into L0558 |
| C0521 | [PRZ Execution](https://www.luxalgo.com/library/concept/prz-execution/) | duplicate | no: merged into L0566, its Library implementation, which carries the rule |  |  | merged into L0566 |
| C0582 | [RSI BAMM](https://www.luxalgo.com/library/concept/rsi-bamm/) | duplicate | no: merged into L0561, its Library implementation, which carries the rule |  |  | merged into L0561 |
| C0606 | [Shark](https://www.luxalgo.com/library/concept/shark/) | duplicate | no: merged into L0562, its Library implementation, which carries the rule |  |  | merged into L0562 |
| C0672 | [Three Drives](https://www.luxalgo.com/library/concept/three-drives/) | duplicate | no: merged into L0552, its Library implementation, which carries the rule |  |  | merged into L0552 |
| C0698 | [Triangle](https://www.luxalgo.com/library/concept/triangle/) | duplicate | no: merged into L0553, its Library implementation, which carries the rule |  |  | merged into L0553 |
| C0704 | [Truncation](https://www.luxalgo.com/library/concept/truncation/) | duplicate | no: merged into L0546, its Library implementation, which carries the rule |  |  | merged into L0546 |
| C0769 | [Wave Degree Hierarchy](https://www.luxalgo.com/library/concept/wave-degree-hierarchy/) | duplicate | no: merged into L0554, its Library implementation, which carries the rule |  |  | merged into L0554 |
| C0770 | [Wave Extension](https://www.luxalgo.com/library/concept/wave-extension/) | duplicate | no: merged into L0557, its Library implementation, which carries the rule |  |  | merged into L0557 |
| C0798 | [Zigzag](https://www.luxalgo.com/library/concept/zigzag/) | no_rule | no: the Elliott zigzag correction: a structure definition |  |  |  |

## Concepts: Machine Learning (22)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0051 | [Bagging](https://www.luxalgo.com/library/concept/bagging/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0753 (bagging) |  |  | merged into L0753 |
| C0061 | [Bayesian Classifiers](https://www.luxalgo.com/library/concept/bayesian-classifiers/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0162 | [Decision Trees](https://www.luxalgo.com/library/concept/decision-trees/) | duplicate | no: concept page; its rule is carried by its implementation L0745 (decision-trees) |  |  | merged into L0745 |
| C0200 | [Dynamic Time Warping Similarity](https://www.luxalgo.com/library/concept/dynamic-time-warping-similarity/) | duplicate | no: concept page; its rule is carried by its implementation L0737 (dynamic-time-warping-similarity) |  |  | merged into L0737 |
| C0218 | [Ensemble Voting of Signals](https://www.luxalgo.com/library/concept/ensemble-voting-of-signals/) | duplicate | no: concept page; its rule is carried by its implementation L0750 (ensemble-voting-of-signals) |  |  | merged into L0750 |
| C0290 | [Gaussian Mixture Models](https://www.luxalgo.com/library/concept/gaussian-mixture-models/) | duplicate | no: concept page; its rule is carried by its implementation L0748 (gaussian-mixture-models) |  |  | merged into L0748 |
| C0291 | [Gaussian Process Regression](https://www.luxalgo.com/library/concept/gaussian-process-regression/) | duplicate | no: concept page; its rule is carried by its implementation L0744 (machine-learning-gaussian-process-regression) |  |  | merged into L0744 |
| C0295 | [Gradient Boosting](https://www.luxalgo.com/library/concept/gradient-boosting/) | duplicate | no: concept page; its rule is carried by its implementation L0749 (gradient-boosting) |  |  | merged into L0749 |
| C0357 | [K-means Regime Clustering](https://www.luxalgo.com/library/concept/k-means-regime-clustering/) | duplicate | no: concept page; its rule is carried by its implementation L0743 (ai-channels-clustering) |  |  | merged into L0743 |
| C0364 | [Kernel Density Estimation](https://www.luxalgo.com/library/concept/kernel-density-estimation/) | duplicate | no: concept page; its rule is carried by its implementation L0740 (kde-value-clouds) |  |  | merged into L0740 |
| C0365 | [Kernel Regression](https://www.luxalgo.com/library/concept/kernel-regression/) | duplicate | no: concept page; its rule is carried by its implementation L0738 (nadaraya-watson-smoothers) |  |  | merged into L0738 |
| C0370 | [kNN Analog Forecasting](https://www.luxalgo.com/library/concept/knn-analog-forecasting/) | duplicate | no: concept page; its rule is carried by its implementation L0739 (the-echo-forecast) |  |  | merged into L0739 |
| C0387 | [Logistic Signal Calibration](https://www.luxalgo.com/library/concept/logistic-signal-calibration/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0751 (logistic-signal-calibration) |  |  | merged into L0751 |
| C0410 | [Matrix Profile](https://www.luxalgo.com/library/concept/matrix-profile/) | duplicate | no: concept page; its rule is carried by its implementation L0747 (matrix-profile) |  |  | merged into L0747 |
| C0424 | [Model Stacking](https://www.luxalgo.com/library/concept/model-stacking/) | duplicate | no: concept page; its rule is carried by its implementation L0746 (model-stacking) |  |  | merged into L0746 |
| C0443 | [Neural Networks](https://www.luxalgo.com/library/concept/neural-networks/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0459 | [Online/incremental Learning](https://www.luxalgo.com/library/concept/online-incremental-learning/) | duplicate | no: concept page; its rule is carried by its implementation L0695 (recursive-least-squares-forecast) |  |  | merged into L0695 |
| C0535 | [Random Forest](https://www.luxalgo.com/library/concept/random-forest/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0552 | [Reinforcement-learning Policies](https://www.luxalgo.com/library/concept/reinforcement-learning-policies/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0598 | [Self-organizing Maps](https://www.luxalgo.com/library/concept/self-organizing-maps/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0623 | [Spectral Clustering](https://www.luxalgo.com/library/concept/spectral-clustering/) | no_rule | no: definition / method; no chart implementation and no entry rule |  |  |  |
| C0653 | [Support Vector Machines](https://www.luxalgo.com/library/concept/support-vector-machines/) | duplicate | no: concept page; its rule is carried by its implementation L0741 (structural-svm-ranker) |  |  | merged into L0741 |

## Concepts: Market Structure (33)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0002 | [1-2-3 Reversal](https://www.luxalgo.com/library/concept/1-2-3-reversal/) | duplicate | no: concept page; its Library implementation L0402 carries the rule |  |  | merged into L0402 |
| C0014 | [Accumulation vs Distribution Ranges](https://www.luxalgo.com/library/concept/accumulation-vs-distribution-ranges/) | duplicate | no: concept page; its Library implementation L0428 carries the rule |  |  | merged into L0428 |
| C0058 | [Bar Counting H1/H2](https://www.luxalgo.com/library/concept/bar-counting-h1-h2/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0444 |  |  | merged into L0444 |
| C0075 | [Break of Structure](https://www.luxalgo.com/library/concept/break-of-structure/) | duplicate | no: concept page; its Library implementation L0386 carries the rule |  |  | merged into L0386 |
| C0081 | [Breakout-pullback-continuation](https://www.luxalgo.com/library/concept/breakout-pullback-continuation/) | duplicate | no: concept page; its Library implementation L0393 carries the rule |  |  | merged into L0393 |
| C0109 | [Change of Character](https://www.luxalgo.com/library/concept/change-of-character/) | duplicate | no: concept page; its Library implementation L0398 carries the rule |  |  | merged into L0398 |
| C0126 | [Compression Into Level](https://www.luxalgo.com/library/concept/compression-into-level/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0432 |  |  | merged into L0432 |
| C0134 | [Corrective Leg](https://www.luxalgo.com/library/concept/corrective-leg/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0443 |  |  | merged into L0443 |
| C0171 | [Deviation Above/below Range](https://www.luxalgo.com/library/concept/deviation-above-below-range/) | rule | yes | cap | S085 (near) | deviation below a range, close back inside (fade up); deviation above, close back inside; exit: stop beyond the deviation |
| C0193 | [Dow Theory](https://www.luxalgo.com/library/concept/dow-theory/) | duplicate | no: concept page; its Library implementation L0418 carries the rule |  |  | merged into L0418 |
| C0236 | [Expansion → Retracement → Consolidation Cycle](https://www.luxalgo.com/library/concept/expansion-retracement-consolidation-cycle/) | duplicate | no: concept page; its Library implementation L0412 carries the rule |  |  | merged into L0412 |
| C0241 | [False Breakout](https://www.luxalgo.com/library/concept/false-breakout/) | duplicate | no: concept page; its Library implementation L0413 carries the rule |  |  | merged into L0413 |
| C0266 | [Fractal Nesting](https://www.luxalgo.com/library/concept/fractal-nesting/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0441 |  |  | merged into L0441 |
| C0333 | [Impulse Leg](https://www.luxalgo.com/library/concept/impulse-leg/) | duplicate | no: concept page; its Library implementation L0424 carries the rule |  |  | merged into L0424 |
| C0342 | [Internal vs External Structure](https://www.luxalgo.com/library/concept/internal-vs-external-structure/) | duplicate | no: concept page; its Library implementation L0429 carries the rule |  |  | merged into L0429 |
| C0385 | [Livermore Pivotal Point](https://www.luxalgo.com/library/concept/livermore-pivotal-point/) | duplicate | no: concept page; its Library implementation L0411 carries the rule |  |  | merged into L0411 |
| C0417 | [Measured Move](https://www.luxalgo.com/library/concept/measured-move/) | duplicate | no: concept page; its Library implementation L0407 carries the rule |  |  | merged into L0407 |
| C0436 | [Multi-timeframe Structure Alignment](https://www.luxalgo.com/library/concept/multi-timeframe-structure-alignment/) | duplicate | no: concept page; its Library implementation L0389 carries the rule |  |  | merged into L0389 |
| C0478 | [Parabolic Phase](https://www.luxalgo.com/library/concept/parabolic-phase/) | duplicate | no: concept page; its Library implementation L0423 carries the rule |  |  | merged into L0423 |
| C0496 | [Pivot Strength](https://www.luxalgo.com/library/concept/pivot-strength/) | duplicate | no: concept page; its Library implementation L0403 carries the rule |  |  | merged into L0403 |
| C0543 | [Re-accumulation](https://www.luxalgo.com/library/concept/re-accumulation/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0439 |  |  | merged into L0439 |
| C0545 | [Re-distribution](https://www.luxalgo.com/library/concept/re-distribution/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0436 |  |  | merged into L0436 |
| C0646 | [Strong vs Weak Swings](https://www.luxalgo.com/library/concept/strong-vs-weak-swings/) | duplicate | no: concept page; its Library implementation L0410 carries the rule |  |  | merged into L0410 |
| C0647 | [Structure Invalidation](https://www.luxalgo.com/library/concept/structure-invalidation/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0430 |  |  | merged into L0430 |
| C0656 | [Swing Breakout Sequence](https://www.luxalgo.com/library/concept/swing-breakout-sequence/) | duplicate | no: concept page; its Library implementation L0419 carries the rule |  |  | merged into L0419 |
| C0657 | [Swing Failure Pattern](https://www.luxalgo.com/library/concept/swing-failure-pattern/) | duplicate | no: concept page; its Library implementation L0401 carries the rule |  |  | merged into L0401 |
| C0658 | [Swing High/low](https://www.luxalgo.com/library/concept/swing-high-low/) | duplicate | no: concept page; its Library implementation L0404 carries the rule |  |  | merged into L0404 |
| C0660 | [Swing Magnitude Filters](https://www.luxalgo.com/library/concept/swing-magnitude-filters/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0434 |  |  | merged into L0434 |
| C0661 | [Swing Structure Grammar](https://www.luxalgo.com/library/concept/swing-structure-grammar/) | duplicate | no: concept page; its Library implementation L0405 carries the rule |  |  | merged into L0405 |
| C0683 | [Trading Range](https://www.luxalgo.com/library/concept/trading-range/) | duplicate | no: concept page; its Library implementation L0399 carries the rule |  |  | merged into L0399 |
| C0707 | [Turtle Soup](https://www.luxalgo.com/library/concept/turtle-soup/) | rule | yes | yes | S091 (near) | new n-bar low with the prior n-bar low >= 4 bars old, then a buy stop back above the prior low; mirror at highs; exit: stop under the new extreme |
| C0782 | [Williams Fractal](https://www.luxalgo.com/library/concept/williams-fractal/) | duplicate | no: concept page; its Library implementation L0438 carries the rule |  |  | merged into L0438 |
| C0799 | [Zigzag Structure](https://www.luxalgo.com/library/concept/zigzag-structure/) | duplicate | no: concept page; its Library implementation L0421 carries the rule |  |  | merged into L0421 |

## Concepts: Meta & Composition (22)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0020 | [Adaptive Parameterization](https://www.luxalgo.com/library/concept/adaptive-parameterization/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0830 (luxalgo-signals-overlays) |  |  | merged into L0830 |
| C0027 | [Alternative Bar Types](https://www.luxalgo.com/library/concept/alternative-bar-types/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0845 (alternative-bar-types) |  |  | merged into L0845 |
| C0112 | [Chart Scales](https://www.luxalgo.com/library/concept/chart-scales/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0796 (bitcoin-power-law) |  |  | merged into L0796 |
| C0125 | [Composite Oscillators](https://www.luxalgo.com/library/concept/composite-oscillators/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0831 (luxalgo-oscillator-matrix) |  |  | merged into L0831 |
| C0127 | [Confluence & Scoring Systems](https://www.luxalgo.com/library/concept/confluence-and-scoring-systems/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0830 (luxalgo-signals-overlays) |  |  | merged into L0830 |
| C0142 | [Cross-instrument Composition](https://www.luxalgo.com/library/concept/cross-instrument-composition/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0834 (arbitrage-detector) |  |  | merged into L0834 |
| C0149 | [Currency-adjusted Charting](https://www.luxalgo.com/library/concept/currency-adjusted-charting/) | no_rule | no: re-denominating charts in another currency |  |  |  |
| C0152 | [Custom Indices/baskets](https://www.luxalgo.com/library/concept/custom-indices-baskets/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0852 (custom-indices-baskets) |  |  | merged into L0852 |
| C0223 | [EquiVolume](https://www.luxalgo.com/library/concept/equivolume/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0846 (equivolume) |  |  | merged into L0846 |
| C0318 | [HTF Candle Overlay](https://www.luxalgo.com/library/concept/htf-candle-overlay/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0839 (htf-candle-dynamics) |  |  | merged into L0839 |
| C0319 | [HTF-level Proximity Filters](https://www.luxalgo.com/library/concept/htf-level-proximity-filters/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0853 (htf-level-proximity-filters) |  |  | merged into L0853 |
| C0358 | [Kagi](https://www.luxalgo.com/library/concept/kagi/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0850 (kagi) |  |  | merged into L0850 |
| C0375 | [Lead-lag Instrument Triggers](https://www.luxalgo.com/library/concept/lead-lag-instrument-triggers/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0857 (lead-lag-instrument-triggers) |  |  | merged into L0857 |
| C0379 | [Line Break](https://www.luxalgo.com/library/concept/line-break/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0832 (line-break) |  |  | merged into L0832 |
| C0435 | [MTF Alignment & Confluence Scoring](https://www.luxalgo.com/library/concept/mtf-alignment-and-confluence-scoring/) | no_rule | no: concept page; its Library implementation L0085 carries the rule |  |  | merged into L0085 |
| C0498 | [Point & Figure](https://www.luxalgo.com/library/concept/point-and-figure/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0847 (point-and-figure) |  |  | merged into L0847 |
| C0542 | [Ratio/spread Charts](https://www.luxalgo.com/library/concept/ratio-spread-charts/) | needs_external | no: two-instrument ratio / spread |  |  |  |
| C0560 | [Renko](https://www.luxalgo.com/library/concept/renko/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0838 (renko-boxes) |  |  | merged into L0838 |
| C0679 | [Top-down Analysis](https://www.luxalgo.com/library/concept/top-down-analysis/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0471 |  |  | merged into L0471 |
| C0693 | [Trend/range Classifiers](https://www.luxalgo.com/library/concept/trend-range-classifiers/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0842 (market-state-matrix) |  |  | merged into L0842 |
| C0739 | [Volatility Regime Switches](https://www.luxalgo.com/library/concept/volatility-regime-switches/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0848 (volatility-regime-switches) |  |  | merged into L0848 |
| C0745 | [Volume-adjusted Time](https://www.luxalgo.com/library/concept/volume-adjusted-time/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0856 (volume-adjusted-time) |  |  | merged into L0856 |

## Concepts: Momentum & Oscillators (85)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0004 | [5/35 Oscillator](https://www.luxalgo.com/library/concept/5-35-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0151 |
| C0011 | [Accelerator Oscillator](https://www.luxalgo.com/library/concept/accelerator-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0187 |
| C0015 | [Accumulative Swing Index](https://www.luxalgo.com/library/concept/accumulative-swing-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0175 |
| C0017 | [Adaptive/dynamic RSI](https://www.luxalgo.com/library/concept/adaptive-dynamic-rsi/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0126 |
| C0021 | [Adaptive Stochastic](https://www.luxalgo.com/library/concept/adaptive-stochastic/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0174 |
| C0033 | [APO](https://www.luxalgo.com/library/concept/apo/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0186 |
| C0050 | [Awesome Oscillator](https://www.luxalgo.com/library/concept/awesome-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0206 |
| C0052 | [Balance of Power](https://www.luxalgo.com/library/concept/balance-of-power/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0192 |
| C0068 | [Bill Williams Profitunity](https://www.luxalgo.com/library/concept/bill-williams-profitunity/) | duplicate | no: concept page; its Library implementation L0217 carries the rule |  |  | merged into L0217 |
| C0095 | [Cardwell Positive/negative Reversals](https://www.luxalgo.com/library/concept/cardwell-positive-negative-reversals/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0164 |
| C0097 | [CCI](https://www.luxalgo.com/library/concept/cci/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0209 |
| C0098 | [Center of Gravity](https://www.luxalgo.com/library/concept/center-of-gravity/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0149 |
| C0099 | [Centerline Regime](https://www.luxalgo.com/library/concept/centerline-regime/) | duplicate | no: concept page; its rule is carried by L0218 |  |  | merged into L0218 |
| C0104 | [Chande Forecast Oscillator](https://www.luxalgo.com/library/concept/chande-forecast-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0193 |
| C0106 | [Chande Momentum Oscillator](https://www.luxalgo.com/library/concept/chande-momentum-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0208 |
| C0128 | [Connors RSI](https://www.luxalgo.com/library/concept/connors-rsi/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0196 |
| C0130 | [Constance Brown Studies](https://www.luxalgo.com/library/concept/constance-brown-studies/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0161 |
| C0132 | [Coppock Curve](https://www.luxalgo.com/library/concept/coppock-curve/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0211 |
| C0153 | [Cyber Cycle](https://www.luxalgo.com/library/concept/cyber-cycle/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0173 |
| C0170 | [Detrended Price Oscillator](https://www.luxalgo.com/library/concept/detrended-price-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0214 |
| C0175 | [Disparity Index](https://www.luxalgo.com/library/concept/disparity-index/) | no_rule | no: concept page; its Library implementation L0046 carries the rule |  |  | merged into L0046 |
| C0181 | [Divergence Variants & Confirmation](https://www.luxalgo.com/library/concept/divergence-variants-and-confirmation/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0130 |
| C0191 | [Double Stochastic](https://www.luxalgo.com/library/concept/double-stochastic/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0181 |
| C0196 | [DSS Bressert](https://www.luxalgo.com/library/concept/dss-bressert/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0194 |
| C0198 | [Dynamic Momentum Index](https://www.luxalgo.com/library/concept/dynamic-momentum-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0191 |
| C0207 | [Elder Impulse System](https://www.luxalgo.com/library/concept/elder-impulse-system/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0197 |
| C0208 | [Elder Ray](https://www.luxalgo.com/library/concept/elder-ray/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0202 |
| C0210 | [Elegant Oscillator](https://www.luxalgo.com/library/concept/elegant-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0199 |
| C0216 | [Embedded Readings](https://www.luxalgo.com/library/concept/embedded-readings/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0207 |
| C0224 | [Ergodic Oscillator](https://www.luxalgo.com/library/concept/ergodic-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0170 |
| C0255 | [Firefly Oscillator](https://www.luxalgo.com/library/concept/firefly-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0205 |
| C0256 | [Fisher Transform](https://www.luxalgo.com/library/concept/fisher-transform/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0184 |
| C0288 | [Gator Oscillator](https://www.luxalgo.com/library/concept/gator-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0135 |
| C0308 | [Hidden Divergence](https://www.luxalgo.com/library/concept/hidden-divergence/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0131 |
| C0334 | [Impulse MACD](https://www.luxalgo.com/library/concept/impulse-macd/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0143 |
| C0344 | [Intraday Momentum Index](https://www.luxalgo.com/library/concept/intraday-momentum-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0163 |
| C0346 | [Inverse Fisher Transform](https://www.luxalgo.com/library/concept/inverse-fisher-transform/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0152 |
| C0371 | [Know Sure Thing](https://www.luxalgo.com/library/concept/know-sure-thing/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0210 |
| C0373 | [Laguerre RSI](https://www.luxalgo.com/library/concept/laguerre-rsi/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0180 |
| C0397 | [MACD](https://www.luxalgo.com/library/concept/macd/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0157 |
| C0398 | [MACD-V](https://www.luxalgo.com/library/concept/macd-v/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0144 |
| C0425 | [Momentum](https://www.luxalgo.com/library/concept/momentum/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0145 |
| C0426 | [Momentum Expansion vs Contraction](https://www.luxalgo.com/library/concept/momentum-expansion-vs-contraction/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0155 |
| C0427 | [Momentum Thrust](https://www.luxalgo.com/library/concept/momentum-thrust/) | duplicate | no: concept page; its rule is carried by L0219 |  |  | merged into L0219 |
| C0469 | [Oscillator of Oscillator](https://www.luxalgo.com/library/concept/oscillator-of-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0195 |
| C0470 | [Oscillator Swing Failure](https://www.luxalgo.com/library/concept/oscillator-swing-failure/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0177 |
| C0471 | [OsMA](https://www.luxalgo.com/library/concept/osma/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0179 |
| C0474 | [Overbought/oversold](https://www.luxalgo.com/library/concept/overbought-oversold/) | duplicate | no: concept page; its Library implementation L0084 carries the rule |  |  | merged into L0084 |
| C0501 | [Polarized Fractal Efficiency](https://www.luxalgo.com/library/concept/polarized-fractal-efficiency/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0166 |
| C0508 | [PPO](https://www.luxalgo.com/library/concept/ppo/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0201 |
| C0510 | [Premier Stochastic](https://www.luxalgo.com/library/concept/premier-stochastic/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0212 |
| C0512 | [Pretty Good Oscillator](https://www.luxalgo.com/library/concept/pretty-good-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0132 |
| C0522 | [Psychological Line](https://www.luxalgo.com/library/concept/psychological-line/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0204 |
| C0526 | [QQE](https://www.luxalgo.com/library/concept/qqe/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0150 |
| C0527 | [Qstick](https://www.luxalgo.com/library/concept/qstick/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0213 |
| C0532 | [Rahul Mohindar Oscillator](https://www.luxalgo.com/library/concept/rahul-mohindar-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0169 |
| C0534 | [Rainbow Oscillator](https://www.luxalgo.com/library/concept/rainbow-oscillator/) | rule | yes | cap |  | the rainbow oscillator breaks away from zero as the rainbow bandwidth expands out of compression; the mirror |
| C0550 | [Reflex/Trendflex](https://www.luxalgo.com/library/concept/reflex-trendflex/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0159 |
| C0551 | [Regular Bullish/bearish Divergence](https://www.luxalgo.com/library/concept/regular-bullish-bearish-divergence/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0831 (luxalgo-oscillator-matrix) |  |  | merged into L0831 |
| C0554 | [Relative Momentum Index](https://www.luxalgo.com/library/concept/relative-momentum-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0158 |
| C0557 | [Relative Vigor Index](https://www.luxalgo.com/library/concept/relative-vigor-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0215 |
| C0571 | [ROC](https://www.luxalgo.com/library/concept/roc/) | duplicate | no: concept page; its rule is carried by L0216 |  |  | merged into L0216 |
| C0572 | [ROC-of-ROC](https://www.luxalgo.com/library/concept/roc-of-roc/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0165 |
| C0580 | [RSI](https://www.luxalgo.com/library/concept/rsi/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0178 |
| C0581 | [RSI-2](https://www.luxalgo.com/library/concept/rsi-2/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0133 |
| C0583 | [RSI Bands](https://www.luxalgo.com/library/concept/rsi-bands/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0160 |
| C0584 | [RSI Failure Swing](https://www.luxalgo.com/library/concept/rsi-failure-swing/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0129 |
| C0585 | [RSI of Other Sources](https://www.luxalgo.com/library/concept/rsi-of-other-sources/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0141 |
| C0586 | [RSI Range Rules](https://www.luxalgo.com/library/concept/rsi-range-rules/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0148 |
| C0593 | [Schaff Trend Cycle](https://www.luxalgo.com/library/concept/schaff-trend-cycle/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0153 |
| C0622 | [Special K](https://www.luxalgo.com/library/concept/special-k/) | duplicate | no: concept page; its rule is carried by L0220 |  |  | merged into L0220 |
| C0636 | [Stochastic Momentum Index](https://www.luxalgo.com/library/concept/stochastic-momentum-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0190 |
| C0637 | [Stochastic Oscillator](https://www.luxalgo.com/library/concept/stochastic-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0176 |
| C0638 | [Stochastic Pop](https://www.luxalgo.com/library/concept/stochastic-pop/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0182 |
| C0639 | [Stochastic RSI](https://www.luxalgo.com/library/concept/stochastic-rsi/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0183 |
| C0659 | [Swing Index](https://www.luxalgo.com/library/concept/swing-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0185 |
| C0682 | [Traders Dynamic Index](https://www.luxalgo.com/library/concept/traders-dynamic-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0139 |
| C0702 | [TRIX](https://www.luxalgo.com/library/concept/trix/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0198 |
| C0703 | [True Strength Index](https://www.luxalgo.com/library/concept/true-strength-index/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0189 |
| C0713 | [Ultimate Oscillator](https://www.luxalgo.com/library/concept/ultimate-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0203 |
| C0758 | [Volume-weighted MACD](https://www.luxalgo.com/library/concept/volume-weighted-macd/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0142 |
| C0771 | [Wave Trend Oscillator](https://www.luxalgo.com/library/concept/wave-trend-oscillator/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0138 |
| C0783 | [Williams %R](https://www.luxalgo.com/library/concept/williams-percent-r/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0200 |
| C0789 | [Woodies CCI Conventions](https://www.luxalgo.com/library/concept/woodies-cci-conventions/) | rule | yes | cap |  | with-trend Zero-Line Reject on CCI 14 (trend = 6+ bars on one side of zero), Turbo CCI 6 for confirmation; the mirror |
| C0797 | [Zero-lag MACD](https://www.luxalgo.com/library/concept/zero-lag-macd/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0156 |

## Concepts: Risk & Exits (10)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0209 | [Elder SafeZone Stop](https://www.luxalgo.com/library/concept/elder-safezone-stop/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0818 (elder-safezone-stop) |  |  | merged into L0818 |
| C0257 | [Fixed Stops](https://www.luxalgo.com/library/concept/fixed-stops/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0828 (risk-management-tool) |  |  | merged into L0828 |
| C0484 | [Pattern-invalidation Stop](https://www.luxalgo.com/library/concept/pattern-invalidation-stop/) | no_rule | no: a stop-placement principle (exit), no entry |  |  |  |
| C0518 | [Profit Target Taxonomy](https://www.luxalgo.com/library/concept/profit-target-taxonomy/) | duplicate | no: concept page; its Library implementation L0408 carries the rule |  |  | merged into L0408 |
| C0530 | [R-multiple Framework](https://www.luxalgo.com/library/concept/r-multiple-framework/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0828 (risk-management-tool) |  |  | merged into L0828 |
| C0640 | [Stop-and-reverse](https://www.luxalgo.com/library/concept/stop-and-reverse/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0825 (stop-and-reverse) |  |  | merged into L0825 |
| C0641 | [Stop Placement vs Liquidity Pools](https://www.luxalgo.com/library/concept/stop-placement-vs-liquidity-pools/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0824 (stop-placement-vs-liquidity-pools) |  |  | merged into L0824 |
| C0648 | [Structure Stop](https://www.luxalgo.com/library/concept/structure-stop/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0823 (market-structure-trailing-stop) |  |  | merged into L0823 |
| C0686 | [Trailing Method Taxonomy](https://www.luxalgo.com/library/concept/trailing-method-taxonomy/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0830 (luxalgo-signals-overlays) |  |  | merged into L0830 |
| C0741 | [Volatility Stop](https://www.luxalgo.com/library/concept/volatility-stop/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0829 (statistical-trailing-stop) |  |  | merged into L0829 |

## Concepts: Smart Money Concepts / ICT (55)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0013 | [Accumulation-manipulation-distribution](https://www.luxalgo.com/library/concept/accumulation-manipulation-distribution/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0453 |  |  | merged into L0453 |
| C0054 | [Balanced Price Range](https://www.luxalgo.com/library/concept/balanced-price-range/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0506 |  |  | merged into L0506 |
| C0077 | [Breaker Block](https://www.luxalgo.com/library/concept/breaker-block/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0484 |  |  | merged into L0484 |
| C0085 | [Bullish/bearish Order Block](https://www.luxalgo.com/library/concept/bullish-bearish-order-block/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0461 |  |  | merged into L0461 |
| C0090 | [Buy-side Liquidity](https://www.luxalgo.com/library/concept/buy-side-liquidity/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0465 |  |  | merged into L0465 |
| C0093 | [Candle Range Theory](https://www.luxalgo.com/library/concept/candle-range-theory/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0456 |  |  | merged into L0456 |
| C0108 | [Change in State of Delivery](https://www.luxalgo.com/library/concept/change-in-state-of-delivery/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0478 |  |  | merged into L0478 |
| C0129 | [Consequent Encroachment](https://www.luxalgo.com/library/concept/consequent-encroachment/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0518 |  |  | merged into L0518 |
| C0177 | [Displacement](https://www.luxalgo.com/library/concept/displacement/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0517 |  |  | merged into L0517 |
| C0195 | [Draw on Liquidity](https://www.luxalgo.com/library/concept/draw-on-liquidity/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0503 |  |  | merged into L0503 |
| C0221 | [Equal Highs/lows As Liquidity](https://www.luxalgo.com/library/concept/equal-highs-lows-as-liquidity/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0469 |  |  | merged into L0469 |
| C0240 | [Fair Value Gap](https://www.luxalgo.com/library/concept/fair-value-gap/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0480 |  |  | merged into L0480 |
| C0271 | [FVG Behavior Rules](https://www.luxalgo.com/library/concept/fvg-behavior-rules/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0521 |  |  | merged into L0521 |
| C0326 | [ICT Macros](https://www.luxalgo.com/library/concept/ict-macros/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0481 |  |  | merged into L0481 |
| C0327 | [ICT Session Ranges](https://www.luxalgo.com/library/concept/ict-session-ranges/) | no_rule | no: Asian / London / New York session ranges of a 24-hour market; reference levels |  |  |  |
| C0328 | [ICT Time Anchors](https://www.luxalgo.com/library/concept/ict-time-anchors/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0501 |  |  | merged into L0501 |
| C0329 | [Immediate Rebalance](https://www.luxalgo.com/library/concept/immediate-rebalance/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0521 |  |  | merged into L0521 |
| C0330 | [Implied FVG](https://www.luxalgo.com/library/concept/implied-fvg/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0498 |  |  | merged into L0498 |
| C0336 | [Inducement](https://www.luxalgo.com/library/concept/inducement/) | duplicate | no: concept page; its Library implementation L0397 carries the rule |  |  | merged into L0397 |
| C0339 | [Institutional Order Flow](https://www.luxalgo.com/library/concept/institutional-order-flow/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0482 |  |  | merged into L0482 |
| C0341 | [Internal vs External Range Liquidity](https://www.luxalgo.com/library/concept/internal-vs-external-range-liquidity/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0524 |  |  | merged into L0524 |
| C0348 | [Inversion FVG](https://www.luxalgo.com/library/concept/inversion-fvg/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0451 |  |  | merged into L0451 |
| C0350 | [IPDA & Price Delivery Theory](https://www.luxalgo.com/library/concept/ipda-and-price-delivery-theory/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0478 |  |  | merged into L0478 |
| C0355 | [Judas Swing](https://www.luxalgo.com/library/concept/judas-swing/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0450 |  |  | merged into L0450 |
| C0368 | [Killzones](https://www.luxalgo.com/library/concept/killzones/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0489 |  |  | merged into L0489 |
| C0383 | [Liquidity Pool](https://www.luxalgo.com/library/concept/liquidity-pool/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0465 |  |  | merged into L0465 |
| C0384 | [Liquidity Sweep](https://www.luxalgo.com/library/concept/liquidity-sweep/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0459 |  |  | merged into L0459 |
| C0390 | [Low-resistance vs High-resistance Liquidity Runs](https://www.luxalgo.com/library/concept/low-resistance-vs-high-resistance-liquidity-runs/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0511 |  |  | merged into L0511 |
| C0404 | [Market Maker Models](https://www.luxalgo.com/library/concept/market-maker-models/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0487 |  |  | merged into L0487 |
| C0421 | [Mitigation Block](https://www.luxalgo.com/library/concept/mitigation-block/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0525 |  |  | merged into L0525 |
| C0423 | [Model 2022](https://www.luxalgo.com/library/concept/model-2022/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0523 |  |  | merged into L0523 |
| C0444 | [New Day Opening Gap](https://www.luxalgo.com/library/concept/new-day-opening-gap/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0499 |  |  | merged into L0499 |
| C0446 | [New Week Opening Gap](https://www.luxalgo.com/library/concept/new-week-opening-gap/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0499 |  |  | merged into L0499 |
| C0456 | [One-shot-one-kill](https://www.luxalgo.com/library/concept/one-shot-one-kill/) | long_term | no: concept page; its rule (if any) is carried by the implementation indicator L0507 |  |  | merged into L0507 |
| C0462 | [Opening Gap](https://www.luxalgo.com/library/concept/opening-gap/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0494 |  |  | merged into L0494 |
| C0464 | [Optimal Trade Entry](https://www.luxalgo.com/library/concept/optimal-trade-entry/) | duplicate | no: concept page; its Library implementation L0390 carries the rule |  |  | merged into L0390 |
| C0466 | [Order Block Anatomy & Refinement](https://www.luxalgo.com/library/concept/order-block-anatomy-and-refinement/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0461 |  |  | merged into L0461 |
| C0486 | [PD Arrays](https://www.luxalgo.com/library/concept/pd-arrays/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0463 |  |  | merged into L0463 |
| C0511 | [Premium & Discount](https://www.luxalgo.com/library/concept/premium-and-discount/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0527 |  |  | merged into L0527 |
| C0520 | [Propulsion Block](https://www.luxalgo.com/library/concept/propulsion-block/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0514 |  |  | merged into L0514 |
| C0529 | [Quarterly Theory](https://www.luxalgo.com/library/concept/quarterly-theory/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0505 |  |  | merged into L0505 |
| C0548 | [Reclaimed Order Block](https://www.luxalgo.com/library/concept/reclaimed-order-block/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0485 |  |  | merged into L0485 |
| C0553 | [Rejection Block](https://www.luxalgo.com/library/concept/rejection-block/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0496 |  |  | merged into L0496 |
| C0597 | [Seek & Destroy Profile](https://www.luxalgo.com/library/concept/seek-and-destroy-profile/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0500 |  |  | merged into L0500 |
| C0600 | [Sell-side Liquidity](https://www.luxalgo.com/library/concept/sell-side-liquidity/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0465 |  |  | merged into L0465 |
| C0601 | [Session & Weekly Profiles](https://www.luxalgo.com/library/concept/session-and-weekly-profiles/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0509 |  |  | merged into L0509 |
| C0603 | [Session Liquidity](https://www.luxalgo.com/library/concept/session-liquidity/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0474 |  |  | merged into L0474 |
| C0611 | [Silver Bullet](https://www.luxalgo.com/library/concept/silver-bullet/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0486 |  |  | merged into L0486 |
| C0617 | [Smart Money Concepts](https://www.luxalgo.com/library/concept/smart-money-concepts/) | duplicate | no: concept page; its Library implementation L0386 carries the rule |  |  | merged into L0386 |
| C0619 | [Smart Money Reversal](https://www.luxalgo.com/library/concept/smart-money-reversal/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0528 |  |  | merged into L0528 |
| C0620 | [Smart Money Technique Divergence](https://www.luxalgo.com/library/concept/smart-money-technique-divergence/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0479 |  |  | merged into L0479 |
| C0632 | [Standard-deviation Projections](https://www.luxalgo.com/library/concept/standard-deviation-projections/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0478 |  |  | merged into L0478 |
| C0696 | [Trendline Liquidity](https://www.luxalgo.com/library/concept/trendline-liquidity/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0492 |  |  | merged into L0492 |
| C0717 | [Unicorn](https://www.luxalgo.com/library/concept/unicorn/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0490 |  |  | merged into L0490 |
| C0751 | [Volume Imbalance](https://www.luxalgo.com/library/concept/volume-imbalance/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0494 |  |  | merged into L0494 |

## Concepts: Statistics (39)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0019 | [Adaptive-parameter Technique](https://www.luxalgo.com/library/concept/adaptive-parameter-technique/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0145 |
| C0034 | [ARIMA Forecasts](https://www.luxalgo.com/library/concept/arima-forecasts/) | duplicate | no: concept page; its rule is carried by its implementation L0734 (arima-forecasts) |  |  | merged into L0734 |
| C0047 | [Autocorrelation](https://www.luxalgo.com/library/concept/autocorrelation/) | duplicate | no: concept page; its rule is carried by its implementation L0720 (autocorrelation) |  |  | merged into L0720 |
| C0110 | [Change-point Detection](https://www.luxalgo.com/library/concept/change-point-detection/) | duplicate | no: concept page; its rule is carried by its implementation L0694 (change-point-detection-cusum) |  |  | merged into L0694 |
| C0120 | [Cointegration](https://www.luxalgo.com/library/concept/cointegration/) | duplicate | no: concept page; its rule is carried by its implementation L0726 (cointegration) |  |  | merged into L0726 |
| C0136 | [Correlation](https://www.luxalgo.com/library/concept/correlation/) | duplicate | no: concept page; its rule is carried by its implementation L0733 (correlation-coefficient) |  |  | merged into L0733 |
| C0163 | [Decycler](https://www.luxalgo.com/library/concept/decycler/) | duplicate | no: concept page; its rule is carried by its implementation L0732 (decycler) |  |  | merged into L0732 |
| C0179 | [Distribution Moments](https://www.luxalgo.com/library/concept/distribution-moments/) | duplicate | no: concept page; its rule is carried by its implementation L0731 (distribution-moments) |  |  | merged into L0731 |
| C0180 | [Distribution-of-returns Profiling](https://www.luxalgo.com/library/concept/distribution-of-returns-profiling/) | duplicate | no: concept page; its rule is carried by its implementation L0693 (probability-grid) |  |  | merged into L0693 |
| C0185 | [Dominant Cycle Measurement](https://www.luxalgo.com/library/concept/dominant-cycle-measurement/) | duplicate | no: concept page; its rule is carried by its implementation L0707 (normalized-resonator) |  |  | merged into L0707 |
| C0203 | [Ehlers Bandpass Filter](https://www.luxalgo.com/library/concept/ehlers-bandpass-filter/) | duplicate | no: concept page; its rule is carried by its implementation L0707 (normalized-resonator) |  |  | merged into L0707 |
| C0219 | [Entropy Measures](https://www.luxalgo.com/library/concept/entropy-measures/) | duplicate | no: concept page; its rule is carried by its implementation L0690 (precision-market-entropy-heatmap) |  |  | merged into L0690 |
| C0226 | [Even-better Sinewave](https://www.luxalgo.com/library/concept/even-better-sinewave/) | duplicate | no: concept page; its rule is carried by its implementation L0718 (even-better-sinewave) |  |  | merged into L0718 |
| C0239 | [Exponential Smoothing Forecasts](https://www.luxalgo.com/library/concept/exponential-smoothing-forecasts/) | duplicate | no: concept page; its Library implementation L0101 carries the rule |  |  | merged into L0101 |
| C0244 | [FFT/spectral Analysis](https://www.luxalgo.com/library/concept/fft-spectral-analysis/) | duplicate | no: concept page; its rule is carried by its implementation L0696 (adaptive-harmonic-forecast) |  |  | merged into L0696 |
| C0265 | [Fractal Dimension](https://www.luxalgo.com/library/concept/fractal-dimension/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0172 |
| C0315 | [Hilbert Transform](https://www.luxalgo.com/library/concept/hilbert-transform/) | duplicate | no: concept page; its rule is carried by its implementation L0728 (hilbert-transform) |  |  | merged into L0728 |
| C0317 | [Hodrick-Prescott Filter](https://www.luxalgo.com/library/concept/hodrick-prescott-filter/) | no_rule | no: concept page; its Library implementation L0078 carries the rule |  |  | merged into L0078 |
| C0321 | [Hurst Exponent](https://www.luxalgo.com/library/concept/hurst-exponent/) | duplicate | no: concept page; its rule is carried by its implementation L0719 (hurst-exponent) |  |  | merged into L0719 |
| C0359 | [Kalman Filter](https://www.luxalgo.com/library/concept/kalman-filter/) | duplicate | no: concept page; its rule is carried by its implementation L0699 (kalman-filter) |  |  | merged into L0699 |
| C0374 | [Lead-lag Detection](https://www.luxalgo.com/library/concept/lead-lag-detection/) | duplicate | no: concept page; its rule is carried by its implementation L0725 (lead-lag-detection) |  |  | merged into L0725 |
| C0380 | [Linear Regression](https://www.luxalgo.com/library/concept/linear-regression/) | duplicate | no: concept page; its rule is carried by its implementation L0695 (recursive-least-squares-forecast) |  |  | merged into L0695 |
| C0413 | [Maximum-entropy Spectrum](https://www.luxalgo.com/library/concept/maximum-entropy-spectrum/) | duplicate | no: concept page; its rule is carried by its implementation L0724 (maximum-entropy-spectrum) |  |  | merged into L0724 |
| C0420 | [Min-max Scaling](https://www.luxalgo.com/library/concept/min-max-scaling/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0855 (circular-barplot-oscillators-sentiment) |  |  | merged into L0855 |
| C0430 | [Monte Carlo Price Paths](https://www.luxalgo.com/library/concept/monte-carlo-price-paths/) | duplicate | no: concept page; its rule is carried by its implementation L0715 (monte-carlo-shuffled-projection) |  |  | merged into L0715 |
| C0472 | [Outlier Detection](https://www.luxalgo.com/library/concept/outlier-detection/) | duplicate | no: concept page; its rule is carried by its implementation L0694 (change-point-detection-cusum) |  |  | merged into L0694 |
| C0477 | [Pairs Trading Stack](https://www.luxalgo.com/library/concept/pairs-trading-stack/) | needs_external | no: two instruments (a spread) |  |  |  |
| C0490 | [Percentile Rank](https://www.luxalgo.com/library/concept/percentile-rank/) | no_rule | no: concept page; its Library implementation L0019 carries the rule |  |  | merged into L0019 |
| C0502 | [Polynomial Regression](https://www.luxalgo.com/library/concept/polynomial-regression/) | duplicate | no: concept page; its rule is carried by its implementation L0713 (polynomial-regression-extrapolation) |  |  | merged into L0713 |
| C0516 | [Probability Cones](https://www.luxalgo.com/library/concept/probability-cones/) | duplicate | no: concept page; its rule is carried by its implementation L0693 (probability-grid) |  |  | merged into L0693 |
| C0528 | [Quantile Regression](https://www.luxalgo.com/library/concept/quantile-regression/) | duplicate | no: concept page; its rule is carried by its implementation L0689 (spline-quantile-regression-channel) |  |  | merged into L0689 |
| C0561 | [Resampling Tests](https://www.luxalgo.com/library/concept/resampling-tests/) | duplicate | no: concept page; its rule is carried by its implementation L0715 (monte-carlo-shuffled-projection) |  |  | merged into L0715 |
| C0576 | [Roofing Filter](https://www.luxalgo.com/library/concept/roofing-filter/) | duplicate | no: concept page; its rule is carried by its implementation L0717 (roofing-filter) |  |  | merged into L0717 |
| C0609 | [Sigmoid/softmax Transforms](https://www.luxalgo.com/library/concept/sigmoid-softmax-transforms/) | duplicate | no: concept page; its rule is carried by its implementation L0729 (arctan-oscillator) |  |  | merged into L0729 |
| C0613 | [Sinewave Indicator](https://www.luxalgo.com/library/concept/sinewave-indicator/) | duplicate | no: concept page; its rule is carried by its implementation L0697 (correlated-sine-oscillator) |  |  | merged into L0697 |
| C0630 | [Standard Deviation](https://www.luxalgo.com/library/concept/standard-deviation/) | duplicate | no: concept page; its rule is carried by its implementation L0730 (standard-deviation) |  |  | merged into L0730 |
| C0643 | [Streak Analysis](https://www.luxalgo.com/library/concept/streak-analysis/) | duplicate | no: concept page; its rule is carried by its implementation L0692 (consecutive-candle-streak-analysis) |  |  | merged into L0692 |
| C0772 | [Wavelet Decomposition](https://www.luxalgo.com/library/concept/wavelet-decomposition/) | duplicate | no: concept page; its rule is carried by its implementation L0721 (wavelet-decomposition) |  |  | merged into L0721 |
| C0796 | [Z-score](https://www.luxalgo.com/library/concept/z-score/) | duplicate | no: concept page; its Library implementation L0332 carries the rule |  |  | merged into L0332 |

## Concepts: Support/Resistance & Levels (39)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0024 | [All-time & 52-week Extremes](https://www.luxalgo.com/library/concept/all-time-and-52-week-extremes/) | duplicate | no: concept page; its rule is carried by its implementation L0684 (52-week-high-low) |  |  | merged into L0684 |
| C0030 | [Anchored VWAP As Level](https://www.luxalgo.com/library/concept/anchored-vwap-as-level/) | no_rule | no: concept page: definition / education, merged into its implementation L0303 |  |  | merged into L0303 |
| C0092 | [Camarilla](https://www.luxalgo.com/library/concept/camarilla/) | duplicate | no: concept page; its rule is carried by its implementation L0672 (camarilla) |  |  | merged into L0672 |
| C0100 | [Central Pivot Range](https://www.luxalgo.com/library/concept/central-pivot-range/) | duplicate | no: concept page; its rule is carried by its implementation L0670 (central-pivot-range) |  |  | merged into L0670 |
| C0151 | [Curve Position](https://www.luxalgo.com/library/concept/curve-position/) | duplicate | no: concept page; its rule is carried by its implementation L0683 (curve-position) |  |  | merged into L0683 |
| C0174 | [DiNapoli Levels](https://www.luxalgo.com/library/concept/dinapoli-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0678 (dinapoli-levels) |  |  | merged into L0678 |
| C0245 | [Fib Clusters](https://www.luxalgo.com/library/concept/fib-clusters/) | duplicate | no: concept page; its rule is carried by its implementation L0659 (fibonacci-confluence-toolkit) |  |  | merged into L0659 |
| C0246 | [Fib Extension](https://www.luxalgo.com/library/concept/fib-extension/) | duplicate | no: concept page; its rule is carried by its implementation L0657 (fibonacci-toolkit) |  |  | merged into L0657 |
| C0247 | [Fib Geometry Tools](https://www.luxalgo.com/library/concept/fib-geometry-tools/) | duplicate | no: concept page; its rule is carried by its implementation L0657 (fibonacci-toolkit) |  |  | merged into L0657 |
| C0248 | [Fib Projection](https://www.luxalgo.com/library/concept/fib-projection/) | duplicate | no: concept page; its rule is carried by its implementation L0680 (fibonacci-progression-with-breaks) |  |  | merged into L0680 |
| C0249 | [Fib Retracement](https://www.luxalgo.com/library/concept/fib-retracement/) | duplicate | no: concept page; its rule is carried by its implementation L0647 (dtfx-algo-zones) |  |  | merged into L0647 |
| C0250 | [Fib Time Tools](https://www.luxalgo.com/library/concept/fib-time-tools/) | duplicate | no: concept page; its rule is carried by its implementation L0657 (fibonacci-toolkit) |  |  | merged into L0657 |
| C0253 | [Fibonacci Pivots](https://www.luxalgo.com/library/concept/fibonacci-pivots/) | duplicate | no: concept page; its rule is carried by its implementation L0661 (fibonacci-pivots) |  |  | merged into L0661 |
| C0261 | [Floor Pivots](https://www.luxalgo.com/library/concept/floor-pivots/) | duplicate | no: concept page; its rule is carried by its implementation L0673 (floor-pivots) |  |  | merged into L0673 |
| C0278 | [Gann Square-of-9 Levels](https://www.luxalgo.com/library/concept/gann-square-of-9-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0651 (gann-square-of-9-vibration-levels) |  |  | merged into L0651 |
| C0294 | [Golden Pocket](https://www.luxalgo.com/library/concept/golden-pocket/) | duplicate | no: concept page; its rule is carried by its implementation L0654 (golden-pocket) |  |  | merged into L0654 |
| C0376 | [Level Clustering Algorithms](https://www.luxalgo.com/library/concept/level-clustering-algorithms/) | duplicate | no: concept page; its rule is carried by its implementation L0669 (rolling-liquidity-clusters-channel) |  |  | merged into L0669 |
| C0377 | [Level Freshness & Decay](https://www.luxalgo.com/library/concept/level-freshness-and-decay/) | duplicate | no: concept page; its rule is carried by its implementation L0682 (level-freshness-and-decay) |  |  | merged into L0682 |
| C0378 | [Level Interaction Rules](https://www.luxalgo.com/library/concept/level-interaction-rules/) | duplicate | no: concept page; its Library implementation L0010 carries the rule |  |  | merged into L0010 |
| C0400 | [Malaysian SnR](https://www.luxalgo.com/library/concept/malaysian-snr/) | duplicate | no: concept page; its rule is carried by its implementation L0686 (malaysian-snr) |  |  | merged into L0686 |
| C0412 | [Max Pain Level](https://www.luxalgo.com/library/concept/max-pain-level/) | needs_external | no: strike-level open interest |  | S096 (near) | fade extensions away from max pain into expiry |
| C0428 | [Monday Range](https://www.luxalgo.com/library/concept/monday-range/) | duplicate | no: concept page; its rule is carried by its implementation L0671 (monday-range) |  |  | merged into L0671 |
| C0437 | [Murrey Math Levels](https://www.luxalgo.com/library/concept/murrey-math-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0662 (murrey-math-levels) |  |  | merged into L0662 |
| C0440 | [Naked POC As Level](https://www.luxalgo.com/library/concept/naked-poc-as-level/) | no_rule | no: concept page: definition / education, merged into its implementation L0310 |  |  | merged into L0310 |
| C0465 | [Option Strike Walls](https://www.luxalgo.com/library/concept/option-strike-walls/) | needs_external | no: option chain open interest by strike |  | S030 (near) |  |
| C0475 | [Overnight & ETH Levels](https://www.luxalgo.com/library/concept/overnight-and-eth-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0667 (overnight-and-eth-levels) |  |  | merged into L0667 |
| C0491 | [Period Opens](https://www.luxalgo.com/library/concept/period-opens/) | no_rule | no: concept page: definition / education, merged into its implementation L0687 |  |  | merged into L0687 |
| C0495 | [Pivot Points](https://www.luxalgo.com/library/concept/pivot-points/) | duplicate | no: concept page; its rule is carried by its implementation L0677 (pivot-points-standard) |  |  | merged into L0677 |
| C0515 | [Prior Period Levels](https://www.luxalgo.com/library/concept/prior-period-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0649 (previous-highs-lows) |  |  | merged into L0649 |
| C0562 | [Resistance Level](https://www.luxalgo.com/library/concept/resistance-level/) | duplicate | no: concept page; its rule is carried by its implementation L0653 (candle-body-support-resistance) |  |  | merged into L0653 |
| C0574 | [Role Reversal](https://www.luxalgo.com/library/concept/role-reversal/) | duplicate | no: concept page; its rule is carried by its implementation L0688 (role-reversal) |  |  | merged into L0688 |
| C0578 | [Round Numbers](https://www.luxalgo.com/library/concept/round-numbers/) | duplicate | no: concept page; its rule is carried by its implementation L0665 (round-numbers) |  |  | merged into L0665 |
| C0589 | [S/R Zone](https://www.luxalgo.com/library/concept/s-r-zone/) | duplicate | no: concept page; its rule is carried by its implementation L0653 (candle-body-support-resistance) |  |  | merged into L0653 |
| C0651 | [Supply & Demand Zones](https://www.luxalgo.com/library/concept/supply-and-demand-zones/) | duplicate | no: merged into L0643, its Library implementation, which carries the rule |  |  | merged into L0643 |
| C0652 | [Support Level](https://www.luxalgo.com/library/concept/support-level/) | duplicate | no: concept page; its rule is carried by its implementation L0653 (candle-body-support-resistance) |  |  | merged into L0653 |
| C0678 | [Tirone Levels](https://www.luxalgo.com/library/concept/tirone-levels/) | duplicate | no: concept page; its rule is carried by its implementation L0681 (tirone-levels) |  |  | merged into L0681 |
| C0779 | [Wickless Candle Levels](https://www.luxalgo.com/library/concept/wickless-candle-levels/) | rule | yes | yes |  | first return to a bullish wickless open that holds (support); first return to a bearish one; exit: a slow grind through the level |
| C0788 | [Woodie Pivots](https://www.luxalgo.com/library/concept/woodie-pivots/) | duplicate | no: concept page; its rule is carried by its implementation L0674 (woodie-pivots) |  |  | merged into L0674 |
| C0801 | [Zone Scoring & Refinement](https://www.luxalgo.com/library/concept/zone-scoring-and-refinement/) | duplicate | no: concept page; its rule is carried by its implementation L0655 (support-resistance-zones-strength-classifier) |  |  | merged into L0655 |

## Concepts: Time, Sessions & Seasonality (29)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0016 | [ACD Method](https://www.luxalgo.com/library/concept/acd-method/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0789 (acd-method) |  |  | merged into L0789 |
| C0038 | [Asset-class Seasonality](https://www.luxalgo.com/library/concept/asset-class-seasonality/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0785 (asset-class-seasonality) |  |  | merged into L0785 |
| C0039 | [Astro Cycles](https://www.luxalgo.com/library/concept/astro-cycles/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0775 (astro-cycles) |  |  | merged into L0775 |
| C0091 | [Buyback Blackout Windows](https://www.luxalgo.com/library/concept/buyback-blackout-windows/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0764 (buyback-blackout-windows) |  |  | merged into L0764 |
| C0145 | [Crypto Halving Cycle](https://www.luxalgo.com/library/concept/crypto-halving-cycle/) | long_term | no: four-year Bitcoin halving cycle |  |  |  |
| C0158 | [Day-of-week Effects](https://www.luxalgo.com/library/concept/day-of-week-effects/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0773 (day-of-week-price-distribution) |  |  | merged into L0773 |
| C0164 | [Defining Range](https://www.luxalgo.com/library/concept/defining-range/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0767 (dr-idr-candles) |  |  | merged into L0767 |
| C0166 | [Delta Phenomenon](https://www.luxalgo.com/library/concept/delta-phenomenon/) | no_rule | no: Wilder's Delta turning-point sequences, no published testable rule |  |  |  |
| C0184 | [Dominant-cycle Detection](https://www.luxalgo.com/library/concept/dominant-cycle-detection/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0147 |
| C0238 | [Expiration Effects](https://www.luxalgo.com/library/concept/expiration-effects/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0786 (expiration-effects) |  |  | merged into L0786 |
| C0258 | [Fixed Time Cycles](https://www.luxalgo.com/library/concept/fixed-time-cycles/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0779 (fixed-time-cycles) |  |  | merged into L0779 |
| C0270 | [Futures Roll Dates](https://www.luxalgo.com/library/concept/futures-roll-dates/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0772 (futures-roll-dates) |  |  | merged into L0772 |
| C0279 | [Gann Time Cycles/anniversaries](https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/) | no_rule | no: Gann anniversary / count dates; turns without a direction |  |  |  |
| C0282 | [Gap Rules Interaction](https://www.luxalgo.com/library/concept/gap-rules-interaction/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0774 (gap-rules-interaction) |  |  | merged into L0774 |
| C0320 | [Hurst Cycle Analysis](https://www.luxalgo.com/library/concept/hurst-cycle-analysis/) | no_rule | no: Hurst cycle framework; no fixed entry rule |  |  |  |
| C0345 | [Intraday Time-of-day Effects](https://www.luxalgo.com/library/concept/intraday-time-of-day-effects/) | no_rule | no: concept page; its Library implementation L0054 carries the rule |  |  | merged into L0054 |
| C0353 | [January Effect](https://www.luxalgo.com/library/concept/january-effect/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0787 (january-effect) |  |  | merged into L0787 |
| C0388 | [Long-horizon Calendar Cycles](https://www.luxalgo.com/library/concept/long-horizon-calendar-cycles/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0788 (long-horizon-calendar-cycles) |  |  | merged into L0788 |
| C0399 | [Macro Event Days](https://www.luxalgo.com/library/concept/macro-event-days/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0770 (nfp-price-zones) |  |  | merged into L0770 |
| C0431 | [Month-of-year Seasonality](https://www.luxalgo.com/library/concept/month-of-year-seasonality/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0780 (seasonality-chart) |  |  | merged into L0780 |
| C0463 | [Opening Range & ORB](https://www.luxalgo.com/library/concept/opening-range-and-orb/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0760 (opening-range-with-breakouts-targets) |  |  | merged into L0760 |
| C0476 | [Overnight vs Intraday Returns](https://www.luxalgo.com/library/concept/overnight-vs-intraday-returns/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0791 (overnight-vs-intraday-returns) |  |  | merged into L0791 |
| C0509 | [Pre-holiday Drift](https://www.luxalgo.com/library/concept/pre-holiday-drift/) | rule | yes | yes |  | be long into the session before an exchange holiday; exit: hold to the close |
| C0587 | [RTH vs ETH](https://www.luxalgo.com/library/concept/rth-vs-eth/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0776 (rth-vs-eth) |  |  | merged into L0776 |
| C0594 | [Seasonality Tooling](https://www.luxalgo.com/library/concept/seasonality-tooling/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0780 (seasonality-chart) |  |  | merged into L0780 |
| C0602 | [Session High/low Statistics](https://www.luxalgo.com/library/concept/session-high-low-statistics/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0771 (high-low-location-frequency) |  |  | merged into L0771 |
| C0604 | [Session Open/close Behaviors](https://www.luxalgo.com/library/concept/session-open-close-behaviors/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0762 (session-streaks) |  |  | merged into L0762 |
| C0685 | [Trading Sessions](https://www.luxalgo.com/library/concept/trading-sessions/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0758 (sessions) |  |  | merged into L0758 |
| C0706 | [Turn-of-month Effects](https://www.luxalgo.com/library/concept/turn-of-month-effects/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0784 (turn-of-month-effects) |  |  | merged into L0784 |

## Concepts: Trend (96)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0018 | [Adaptive-lookback MA](https://www.luxalgo.com/library/concept/adaptive-lookback-ma/) | duplicate | no: concept page; its Library implementation L0029 carries the rule |  |  | merged into L0029 |
| C0023 | [ADX / DMI System](https://www.luxalgo.com/library/concept/adx-dmi-system/) | duplicate | no: concept page; its Library implementation L0071 carries the rule |  |  | merged into L0071 |
| C0025 | [Alligator](https://www.luxalgo.com/library/concept/alligator/) | duplicate | no: concept page; its Library implementation L0074 carries the rule |  |  | merged into L0074 |
| C0028 | [Anchored MA](https://www.luxalgo.com/library/concept/anchored-ma/) | duplicate | no: concept page; its Library implementation L0077 carries the rule |  |  | merged into L0077 |
| C0031 | [Andrews' Pitchfork](https://www.luxalgo.com/library/concept/andrews-pitchfork/) | duplicate | no: concept page; its Library implementation L0060 carries the rule |  |  | merged into L0060 |
| C0035 | [Aroon](https://www.luxalgo.com/library/concept/aroon/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0112 |
| C0044 | [ATR Trailing Regime](https://www.luxalgo.com/library/concept/atr-trailing-regime/) | duplicate | no: concept page; its rule is carried by L0233 |  |  | merged into L0233 |
| C0063 | [Bessel Filter](https://www.luxalgo.com/library/concept/bessel-filter/) | duplicate | no: concept page; its Library implementation L0100 carries the rule |  |  | merged into L0100 |
| C0079 | [Breakout](https://www.luxalgo.com/library/concept/breakout/) | duplicate | no: concept page; its Library implementation L0010 carries the rule |  |  | merged into L0010 |
| C0089 | [Butterworth Filter](https://www.luxalgo.com/library/concept/butterworth-filter/) | duplicate | no: concept page; its Library implementation L0106 carries the rule |  |  | merged into L0106 |
| C0105 | [Chande Kroll Stop](https://www.luxalgo.com/library/concept/chande-kroll-stop/) | duplicate | no: concept page; its Library implementation L0094 carries the rule |  |  | merged into L0094 |
| C0107 | [Chandelier Stop](https://www.luxalgo.com/library/concept/chandelier-stop/) | no_rule | no: concept page; its Library implementation L0086 carries the rule |  |  | merged into L0086 |
| C0113 | [Chebyshev Filters](https://www.luxalgo.com/library/concept/chebyshev-filters/) | duplicate | no: concept page; its Library implementation L0043 carries the rule |  |  | merged into L0043 |
| C0118 | [Climactic Moves](https://www.luxalgo.com/library/concept/climactic-moves/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0118 |
| C0131 | [Continuation](https://www.luxalgo.com/library/concept/continuation/) | duplicate | no: concept page; its Library implementation L0049 carries the rule |  |  | merged into L0049 |
| C0133 | [Coral Trend](https://www.luxalgo.com/library/concept/coral-trend/) | duplicate | no: concept page; its Library implementation L0082 carries the rule |  |  | merged into L0082 |
| C0137 | [Correlation Trend Indicator](https://www.luxalgo.com/library/concept/correlation-trend-indicator/) | duplicate | no: concept page; its Library implementation L0027 carries the rule |  |  | merged into L0027 |
| C0161 | [Death Cross](https://www.luxalgo.com/library/concept/death-cross/) | duplicate | no: concept page; its Library implementation L0072 carries the rule |  |  | merged into L0072 |
| C0176 | [Displaced MA](https://www.luxalgo.com/library/concept/displaced-ma/) | duplicate | no: concept page; its Library implementation L0102 carries the rule |  |  | merged into L0102 |
| C0187 | [Donchian Trend Rules](https://www.luxalgo.com/library/concept/donchian-trend-rules/) | duplicate | no: concept page; its Library implementation L0040 carries the rule |  |  | merged into L0040 |
| C0199 | [Dynamic S/R Via MA](https://www.luxalgo.com/library/concept/dynamic-s-r-via-ma/) | duplicate | no: concept page; its Library implementation L0061 carries the rule |  |  | merged into L0061 |
| C0204 | [Ehlers Instantaneous Trendline](https://www.luxalgo.com/library/concept/ehlers-instantaneous-trendline/) | duplicate | no: concept page; its Library implementation L0065 carries the rule |  |  | merged into L0065 |
| C0205 | [Ehlers SuperSmoother](https://www.luxalgo.com/library/concept/ehlers-supersmoother/) | duplicate | no: concept page; its Library implementation L0063 carries the rule |  |  | merged into L0063 |
| C0206 | [Elastic Volume-weighted MA](https://www.luxalgo.com/library/concept/elastic-volume-weighted-ma/) | duplicate | no: concept page; its Library implementation L0079 carries the rule |  |  | merged into L0079 |
| C0214 | [Elliptic Filter](https://www.luxalgo.com/library/concept/elliptic-filter/) | duplicate | no: concept page; its Library implementation L0055 carries the rule |  |  | merged into L0055 |
| C0215 | [EMA](https://www.luxalgo.com/library/concept/ema/) | duplicate | no: concept page; its Library implementation L0029 carries the rule |  |  | merged into L0029 |
| C0242 | [Fan Principle](https://www.luxalgo.com/library/concept/fan-principle/) | duplicate | no: concept page; its rule is carried by its implementation L0722 (linear-regression-fan) |  |  | merged into L0722 |
| C0267 | [FRAMA](https://www.luxalgo.com/library/concept/frama/) | duplicate | no: concept page; its Library implementation L0073 carries the rule |  |  | merged into L0073 |
| C0273 | [Gann Box](https://www.luxalgo.com/library/concept/gann-box/) | duplicate | no: concept page; its Library implementation L0056 carries the rule |  |  | merged into L0056 |
| C0274 | [Gann Fan & Angles](https://www.luxalgo.com/library/concept/gann-fan-and-angles/) | duplicate | no: concept page; its Library implementation L0081 carries the rule |  |  | merged into L0081 |
| C0275 | [Gann HiLo Activator](https://www.luxalgo.com/library/concept/gann-hilo-activator/) | duplicate | no: concept page; its Library implementation L0016 carries the rule |  |  | merged into L0016 |
| C0276 | [Gann Method](https://www.luxalgo.com/library/concept/gann-method/) | duplicate | no: concept page; its Library implementation L0056 carries the rule |  |  | merged into L0056 |
| C0277 | [Gann Square of 9](https://www.luxalgo.com/library/concept/gann-square-of-9/) | duplicate | no: concept page; its rule is carried by its implementation L0651 (gann-square-of-9-vibration-levels) |  |  | merged into L0651 |
| C0289 | [Gaussian Filter](https://www.luxalgo.com/library/concept/gaussian-filter/) | duplicate | no: concept page; its Library implementation L0058 carries the rule |  |  | merged into L0058 |
| C0293 | [Golden Cross](https://www.luxalgo.com/library/concept/golden-cross/) | duplicate | no: concept page; its Library implementation L0050 carries the rule |  |  | merged into L0050 |
| C0297 | [Guppy GMMA](https://www.luxalgo.com/library/concept/guppy-gmma/) | duplicate | no: concept page; its Library implementation L0092 carries the rule |  |  | merged into L0092 |
| C0298 | [Halftrend](https://www.luxalgo.com/library/concept/halftrend/) | duplicate | no: concept page; its Library implementation L0088 carries the rule |  |  | merged into L0088 |
| C0303 | [Harmonic MA](https://www.luxalgo.com/library/concept/harmonic-ma/) | duplicate | no: concept page; its Library implementation L0090 carries the rule |  |  | merged into L0090 |
| C0313 | [Higher-timeframe Trend Filter](https://www.luxalgo.com/library/concept/higher-timeframe-trend-filter/) | no_rule | no: concept page; its Library implementation L0053 carries the rule |  |  | merged into L0053 |
| C0316 | [HMA](https://www.luxalgo.com/library/concept/hma/) | duplicate | no: concept page; its Library implementation L0066 carries the rule |  |  | merged into L0066 |
| C0323 | [Ichimoku Signals](https://www.luxalgo.com/library/concept/ichimoku-signals/) | rule | yes | yes | S044 (near) | bullish TK cross graded strong: close above the cloud, Chikou clear; the mirror; exit: the opposite TK cross |
| C0324 | [Ichimoku System](https://www.luxalgo.com/library/concept/ichimoku-system/) | duplicate | no: concept page; its Library implementation L0025 carries the rule |  |  | merged into L0025 |
| C0325 | [Ichimoku Theories](https://www.luxalgo.com/library/concept/ichimoku-theories/) | no_rule | no: concept page; its Library implementation L0012 carries the rule |  |  | merged into L0012 |
| C0354 | [JMA](https://www.luxalgo.com/library/concept/jma/) | duplicate | no: concept page; its Library implementation L0057 carries the rule |  |  | merged into L0057 |
| C0360 | [KAMA](https://www.luxalgo.com/library/concept/kama/) | duplicate | no: concept page; its Library implementation L0077 carries the rule |  |  | merged into L0077 |
| C0362 | [Kaufman Efficiency Ratio](https://www.luxalgo.com/library/concept/kaufman-efficiency-ratio/) | duplicate | no: concept page; its Library implementation L0077 carries the rule |  |  | merged into L0077 |
| C0372 | [Laguerre Filter](https://www.luxalgo.com/library/concept/laguerre-filter/) | duplicate | no: concept page; its Library implementation L0047 carries the rule |  |  | merged into L0047 |
| C0381 | [Linear-regression Channel](https://www.luxalgo.com/library/concept/linear-regression-channel/) | duplicate | no: concept page; its rule is carried by its implementation L0714 (linear-regression-histogram) |  |  | merged into L0714 |
| C0393 | [MA Envelope](https://www.luxalgo.com/library/concept/ma-envelope/) | duplicate | no: concept page; its Library implementation L0116 carries the rule |  |  | merged into L0116 |
| C0394 | [MA of MA](https://www.luxalgo.com/library/concept/ma-of-ma/) | duplicate | no: concept page; its Library implementation L0038 carries the rule |  |  | merged into L0038 |
| C0395 | [MA Ribbon](https://www.luxalgo.com/library/concept/ma-ribbon/) | no_rule | no: concept page; its Library implementation L0087 carries the rule |  |  | merged into L0087 |
| C0396 | [MA Slope Filter](https://www.luxalgo.com/library/concept/ma-slope-filter/) | no_rule | no: concept page; its Library implementation L0085 carries the rule |  |  | merged into L0085 |
| C0401 | [MAMA/FAMA](https://www.luxalgo.com/library/concept/mama-fama/) | duplicate | no: concept page; its Library implementation L0070 carries the rule |  |  | merged into L0070 |
| C0422 | [MLMA](https://www.luxalgo.com/library/concept/mlma/) | duplicate | no: concept page; its Library implementation L0032 carries the rule |  |  | merged into L0032 |
| C0434 | [Moving Average Crossovers](https://www.luxalgo.com/library/concept/moving-average-crossovers/) | duplicate | no: concept page; its Library implementation L0033 carries the rule |  |  | merged into L0033 |
| C0450 | [NRTR](https://www.luxalgo.com/library/concept/nrtr/) | duplicate | no: concept page; its Library implementation L0039 carries the rule |  |  | merged into L0039 |
| C0468 | [Order-statistic Filters](https://www.luxalgo.com/library/concept/order-statistic-filters/) | duplicate | no: concept page; its rule is carried by its implementation L0705 (percentile-nearest-rank-using-arrays) |  |  | merged into L0705 |
| C0479 | [Parabolic SAR](https://www.luxalgo.com/library/concept/parabolic-sar/) | duplicate | no: concept page; its Library implementation L0099 carries the rule |  |  | merged into L0099 |
| C0480 | [Parallel Channel](https://www.luxalgo.com/library/concept/parallel-channel/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0488 |  |  | merged into L0488 |
| C0503 | [Polynomial Regression Band](https://www.luxalgo.com/library/concept/polynomial-regression-band/) | duplicate | no: concept page; its Library implementation L0024 carries the rule |  |  | merged into L0024 |
| C0523 | [Pullback](https://www.luxalgo.com/library/concept/pullback/) | duplicate | no: concept page; its Library implementation L0015 carries the rule |  |  | merged into L0015 |
| C0531 | [R-squared Trend Fit](https://www.luxalgo.com/library/concept/r-squared-trend-fit/) | duplicate | no: concept page; its Library implementation L0104 carries the rule |  |  | merged into L0104 |
| C0533 | [Rainbow MA Stack](https://www.luxalgo.com/library/concept/rainbow-ma-stack/) | duplicate | no: concept page; its Library implementation L0068 carries the rule |  |  | merged into L0068 |
| C0536 | [Random Walk Index](https://www.luxalgo.com/library/concept/random-walk-index/) | duplicate | no: concept page; its Library implementation L0098 carries the rule |  |  | merged into L0098 |
| C0538 | [Range Filter](https://www.luxalgo.com/library/concept/range-filter/) | rule | yes | yes |  | first long condition (close above the rising range filter) after a short state; first short condition after a long state; exit: the opposite signal |
| C0565 | [Retest](https://www.luxalgo.com/library/concept/retest/) | duplicate | no: concept page; its Library implementation L0393 carries the rule |  |  | merged into L0393 |
| C0566 | [Reversal](https://www.luxalgo.com/library/concept/reversal/) | duplicate | no: concept page; its Library implementation L0006 carries the rule |  |  | merged into L0006 |
| C0570 | [RMA](https://www.luxalgo.com/library/concept/rma/) | duplicate | no: concept page; its Library implementation L0108 carries the rule |  |  | merged into L0108 |
| C0591 | [Savitzky-Golay Filter](https://www.luxalgo.com/library/concept/savitzky-golay-filter/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0120 |
| C0612 | [Sine-weighted MA](https://www.luxalgo.com/library/concept/sine-weighted-ma/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0109 |
| C0616 | [SMA](https://www.luxalgo.com/library/concept/sma/) | duplicate | no: concept page; its Library implementation L0093 carries the rule |  |  | merged into L0093 |
| C0624 | [Speed Resistance Lines](https://www.luxalgo.com/library/concept/speed-resistance-lines/) | duplicate | no: concept page; its Library implementation L0095 carries the rule |  |  | merged into L0095 |
| C0633 | [Standard-error Channel](https://www.luxalgo.com/library/concept/standard-error-channel/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0115 |
| C0649 | [Supertrend](https://www.luxalgo.com/library/concept/supertrend/) | duplicate | no: concept page; its Library implementation L0026 carries the rule |  |  | merged into L0026 |
| C0662 | [Swiss Army Knife Filter](https://www.luxalgo.com/library/concept/swiss-army-knife-filter/) | duplicate | no: concept page; its Library implementation L0062 carries the rule |  |  | merged into L0062 |
| C0663 | [SWMA](https://www.luxalgo.com/library/concept/swma/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0114 |
| C0664 | [T3](https://www.luxalgo.com/library/concept/t3/) | duplicate | no: concept page; its Library implementation L0064 carries the rule |  |  | merged into L0064 |
| C0687 | [TRAMA](https://www.luxalgo.com/library/concept/trama/) | duplicate | no: concept page; its Library implementation L0011 carries the rule |  |  | merged into L0011 |
| C0688 | [Trend Acceleration/inflection](https://www.luxalgo.com/library/concept/trend-acceleration-inflection/) | duplicate | no: concept page; its Library implementation L0069 carries the rule |  |  | merged into L0069 |
| C0689 | [Trend Exhaustion](https://www.luxalgo.com/library/concept/trend-exhaustion/) | duplicate | no: concept page; its Library implementation L0045 carries the rule |  |  | merged into L0045 |
| C0690 | [Trend Intensity Index](https://www.luxalgo.com/library/concept/trend-intensity-index/) | duplicate | no: concept page; its Library implementation L0091 carries the rule |  |  | merged into L0091 |
| C0691 | [Trend Magic](https://www.luxalgo.com/library/concept/trend-magic/) | duplicate | no: concept page; its Library implementation L0018 carries the rule |  |  | merged into L0018 |
| C0692 | [Trend-quality Composites](https://www.luxalgo.com/library/concept/trend-quality-composites/) | no_rule | no: concept page; its Library implementation L0096 carries the rule |  |  | merged into L0096 |
| C0694 | [Trend Regime Label](https://www.luxalgo.com/library/concept/trend-regime-label/) | duplicate | no: concept page; its Library implementation L0051 carries the rule |  |  | merged into L0051 |
| C0695 | [Trendline](https://www.luxalgo.com/library/concept/trendline/) | duplicate | no: concept page; its Library implementation L0008 carries the rule |  |  | merged into L0008 |
| C0699 | [Triangular MA](https://www.luxalgo.com/library/concept/triangular-ma/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0162 |
| C0711 | [UHL Adaptive MA](https://www.luxalgo.com/library/concept/uhl-adaptive-ma/) | duplicate | no: concept page; its Library implementation L0107 carries the rule |  |  | merged into L0107 |
| C0714 | [Ultimate Smoother](https://www.luxalgo.com/library/concept/ultimate-smoother/) | duplicate | no: concept page; its Library implementation L0097 carries the rule |  |  | merged into L0097 |
| C0727 | [Vertical Horizontal Filter](https://www.luxalgo.com/library/concept/vertical-horizontal-filter/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0113 |
| C0728 | [VIDYA](https://www.luxalgo.com/library/concept/vidya/) | duplicate | no: concept page; its Library implementation L0076 carries the rule |  |  | merged into L0076 |
| C0744 | [Volume-adjusted MA](https://www.luxalgo.com/library/concept/volume-adjusted-ma/) | duplicate | no: concept page; its Library implementation L0052 carries the rule |  |  | merged into L0052 |
| C0760 | [Vortex](https://www.luxalgo.com/library/concept/vortex/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0110 |
| C0775 | [Weinstein Stage Analysis](https://www.luxalgo.com/library/concept/weinstein-stage-analysis/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0121 |
| C0778 | [Whittaker–Henderson Smoother](https://www.luxalgo.com/library/concept/whittaker-henderson-smoother/) | no_rule | no: concept page; its Library implementation L0078 carries the rule |  |  | merged into L0078 |
| C0785 | [Windowed FIR Smoothing](https://www.luxalgo.com/library/concept/windowed-fir-smoothing/) | duplicate | no: concept page; its implementation carries the rule |  |  | merged into L0111 |
| C0800 | [ZLEMA](https://www.luxalgo.com/library/concept/zlema/) | duplicate | no: concept page; its Library implementation L0028 carries the rule |  |  | merged into L0028 |

## Concepts: Volatility (58)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0010 | [Acceleration Bands](https://www.luxalgo.com/library/concept/acceleration-bands/) | duplicate | no: concept page; its rule is carried by L0254 |  |  | merged into L0254 |
| C0040 | [ATR](https://www.luxalgo.com/library/concept/atr/) | no_rule | no: concept page: definition / education, merged into its implementation L0252 |  |  | merged into L0252 |
| C0041 | [ATR Bands](https://www.luxalgo.com/library/concept/atr-bands/) | duplicate | no: concept page; its rule is carried by L0222 |  |  | merged into L0222 |
| C0042 | [ATR-based Stop Distance](https://www.luxalgo.com/library/concept/atr-based-stop-distance/) | no_rule | no: concept page: definition / education, merged into its implementation L0234 |  |  | merged into L0234 |
| C0043 | [ATR Expansion/contraction](https://www.luxalgo.com/library/concept/atr-expansion-contraction/) | no_rule | no: concept page: definition / education, merged into its implementation L0239 |  |  | merged into L0239 |
| C0049 | [Average Daily Range](https://www.luxalgo.com/library/concept/average-daily-range/) | no_rule | no: concept page: definition / education, merged into its implementation L0221 |  |  | merged into L0221 |
| C0056 | [Band Walk](https://www.luxalgo.com/library/concept/band-walk/) | duplicate | no: concept page; its rule is carried by L0257 |  |  | merged into L0257 |
| C0057 | [BandWidth](https://www.luxalgo.com/library/concept/bandwidth/) | no_rule | no: concept page: definition / education, merged into its implementation L0253 |  |  | merged into L0253 |
| C0070 | [Bollinger Band Tag Reversion](https://www.luxalgo.com/library/concept/bollinger-band-tag-reversion/) | duplicate | no: concept page; its rule is carried by L0250 |  |  | merged into L0250 |
| C0071 | [Bollinger Bands](https://www.luxalgo.com/library/concept/bollinger-bands/) | no_rule | no: concept page: definition / education, merged into its implementation L0245 |  |  | merged into L0245 |
| C0072 | [Bollinger Squeeze](https://www.luxalgo.com/library/concept/bollinger-squeeze/) | duplicate | no: concept page; its rule is carried by L0235 |  |  | merged into L0235 |
| C0103 | [Chaikin Volatility](https://www.luxalgo.com/library/concept/chaikin-volatility/) | no_rule | no: concept page: definition / education, merged into its implementation L0272 |  |  | merged into L0272 |
| C0114 | [Choppiness Index](https://www.luxalgo.com/library/concept/choppiness-index/) | no_rule | no: concept page: definition / education, merged into its implementation L0241 |  |  | merged into L0241 |
| C0119 | [Close-to-close Historical Volatility](https://www.luxalgo.com/library/concept/close-to-close-historical-volatility/) | no_rule | no: concept page: definition / education, merged into its implementation L0276 |  |  | merged into L0276 |
| C0155 | [Damiani Volatmeter](https://www.luxalgo.com/library/concept/damiani-volatmeter/) | no_rule | no: concept page: definition / education, merged into its implementation L0261 |  |  | merged into L0261 |
| C0186 | [Donchian Channels](https://www.luxalgo.com/library/concept/donchian-channels/) | duplicate | no: concept page; its rule is carried by L0259 |  |  | merged into L0259 |
| C0188 | [Donchian Width](https://www.luxalgo.com/library/concept/donchian-width/) | duplicate | no: concept page; its rule is carried by L0256 |  |  | merged into L0256 |
| C0189 | [Double Bollinger Zones](https://www.luxalgo.com/library/concept/double-bollinger-zones/) | duplicate | no: concept page; its rule is carried by L0232 |  |  | merged into L0232 |
| C0220 | [Envelope](https://www.luxalgo.com/library/concept/envelope/) | no_rule | no: concept page; its Library implementation L0078 carries the rule |  |  | merged into L0078 |
| C0228 | [Event-driven Volatility](https://www.luxalgo.com/library/concept/event-driven-volatility/) | no_rule | no: concept page: definition / education |  |  |  |
| C0229 | [EWMA Volatility](https://www.luxalgo.com/library/concept/ewma-volatility/) | no_rule | no: concept page: definition / education, merged into its implementation L0255 |  |  | merged into L0255 |
| C0252 | [Fibonacci Bollinger Bands](https://www.luxalgo.com/library/concept/fibonacci-bollinger-bands/) | duplicate | no: concept page; its rule is carried by L0231 |  |  | merged into L0231 |
| C0283 | [Gap-volatility Relation](https://www.luxalgo.com/library/concept/gap-volatility-relation/) | no_rule | no: concept page: definition / education, merged into its implementation L0271 |  |  | merged into L0271 |
| C0284 | [GARCH-family Clustering](https://www.luxalgo.com/library/concept/garch-family-clustering/) | no_rule | no: concept page: definition / education, merged into its implementation L0247 |  |  | merged into L0247 |
| C0285 | [Garman-Klass Estimator](https://www.luxalgo.com/library/concept/garman-klass-estimator/) | no_rule | no: concept page: definition / education, merged into its implementation L0251 |  |  | merged into L0251 |
| C0286 | [Garman-Klass–Yang-Zhang Hybrid](https://www.luxalgo.com/library/concept/garman-klass-yang-zhang-hybrid/) | no_rule | no: concept page: definition / education, merged into its implementation L0246 |  |  | merged into L0246 |
| C0356 | [Jump Detection](https://www.luxalgo.com/library/concept/jump-detection/) | no_rule | no: concept page: definition / education, merged into its implementation L0230 |  |  | merged into L0230 |
| C0361 | [Kase Studies](https://www.luxalgo.com/library/concept/kase-studies/) | duplicate | no: concept page; its rule is carried by L0248 |  |  | merged into L0248 |
| C0363 | [Keltner Channels](https://www.luxalgo.com/library/concept/keltner-channels/) | no_rule | no: concept page: definition / education, merged into its implementation L0260 |  |  | merged into L0260 |
| C0407 | [Mass Index](https://www.luxalgo.com/library/concept/mass-index/) | no_rule | no: concept page: definition / education, merged into its implementation L0274 |  |  | merged into L0274 |
| C0449 | [NR4/NR7 Narrow-range Bars](https://www.luxalgo.com/library/concept/nr4-nr7-narrow-range-bars/) | duplicate | no: concept page; its rule is carried by L0225 |  |  | merged into L0225 |
| C0482 | [Parkinson Estimator](https://www.luxalgo.com/library/concept/parkinson-estimator/) | no_rule | no: concept page: definition / education, merged into its implementation L0273 |  |  | merged into L0273 |
| C0488 | [%B](https://www.luxalgo.com/library/concept/percent-b/) | duplicate | no: concept page; its rule is carried by L0244 |  |  | merged into L0244 |
| C0519 | [Projection Bands](https://www.luxalgo.com/library/concept/projection-bands/) | duplicate | no: concept page; its rule is carried by L0263 |  |  | merged into L0263 |
| C0537 | [Range Expansion/contraction](https://www.luxalgo.com/library/concept/range-expansion-contraction/) | no_rule | no: concept page: definition / education, merged into its implementation L0236 |  |  | merged into L0236 |
| C0558 | [Relative Volatility Index](https://www.luxalgo.com/library/concept/relative-volatility-index/) | duplicate | no: concept page; its rule is carried by L0264 |  |  | merged into L0264 |
| C0573 | [Rogers-Satchell Estimator](https://www.luxalgo.com/library/concept/rogers-satchell-estimator/) | no_rule | no: concept page: definition / education, merged into its implementation L0268 |  |  | merged into L0268 |
| C0629 | [Squeeze Release Direction](https://www.luxalgo.com/library/concept/squeeze-release-direction/) | duplicate | no: concept page; its rule is carried by L0243 |  |  | merged into L0243 |
| C0631 | [Standard-deviation Channel Width](https://www.luxalgo.com/library/concept/standard-deviation-channel-width/) | no_rule | no: concept page: definition / education, merged into its implementation L0262 |  |  | merged into L0262 |
| C0634 | [STARC Bands](https://www.luxalgo.com/library/concept/starc-bands/) | duplicate | no: concept page; its rule is carried by L0269 |  |  | merged into L0269 |
| C0654 | [SVE Bands](https://www.luxalgo.com/library/concept/sve-bands/) | duplicate | no: concept page; its rule is carried by L0270 |  |  | merged into L0270 |
| C0668 | [The Range Indicator](https://www.luxalgo.com/library/concept/the-range-indicator/) | no_rule | no: concept page: definition / education, merged into its implementation L0227 |  |  | merged into L0227 |
| C0705 | [TTM Squeeze](https://www.luxalgo.com/library/concept/ttm-squeeze/) | duplicate | no: concept page; its rule is carried by L0229 |  |  | merged into L0229 |
| C0712 | [Ulcer Index](https://www.luxalgo.com/library/concept/ulcer-index/) | no_rule | no: concept page: definition / education, merged into its implementation L0267 |  |  | merged into L0267 |
| C0731 | [Volatility Breakout](https://www.luxalgo.com/library/concept/volatility-breakout/) | duplicate | no: concept page; its rule is carried by L0277 |  |  | merged into L0277 |
| C0732 | [Volatility Cones](https://www.luxalgo.com/library/concept/volatility-cones/) | no_rule | no: concept page: definition / education, merged into its implementation L0258 |  |  | merged into L0258 |
| C0733 | [Volatility Contraction Pattern](https://www.luxalgo.com/library/concept/volatility-contraction-pattern/) | long_term | no: concept page: definition / education, merged into its implementation L0224 |  |  | merged into L0224 |
| C0734 | [Volatility Estimators](https://www.luxalgo.com/library/concept/volatility-estimators/) | no_rule | no: concept page: definition / education, merged into its implementation L0275 |  |  | merged into L0275 |
| C0735 | [Volatility of Volatility](https://www.luxalgo.com/library/concept/volatility-of-volatility/) | no_rule | no: concept page: definition / education, merged into its implementation L0242 |  |  | merged into L0242 |
| C0736 | [Volatility Percentile/rank](https://www.luxalgo.com/library/concept/volatility-percentile-rank/) | no_rule | no: concept page: definition / education, merged into its implementation L0223 |  |  | merged into L0223 |
| C0737 | [Volatility Ratio](https://www.luxalgo.com/library/concept/volatility-ratio/) | no_rule | no: concept page: definition / education, merged into its implementation L0265 |  |  | merged into L0265 |
| C0738 | [Volatility Regime Classification](https://www.luxalgo.com/library/concept/volatility-regime-classification/) | no_rule | no: concept page: definition / education, merged into its implementation L0278 |  |  | merged into L0278 |
| C0740 | [Volatility Signature Plot](https://www.luxalgo.com/library/concept/volatility-signature-plot/) | no_rule | no: concept page: definition / education, merged into its implementation L0226 |  |  | merged into L0226 |
| C0742 | [Volatility Switch](https://www.luxalgo.com/library/concept/volatility-switch/) | no_rule | no: concept page: definition / education, merged into its implementation L0266 |  |  | merged into L0266 |
| C0768 | [Waddah Attar Explosion](https://www.luxalgo.com/library/concept/waddah-attar-explosion/) | duplicate | no: concept page; its rule is carried by L0228 |  |  | merged into L0228 |
| C0774 | [Weekend/overnight Volatility Profile](https://www.luxalgo.com/library/concept/weekend-overnight-volatility-profile/) | no_rule | no: concept page: definition / education |  |  |  |
| C0784 | [Williams VIX Fix](https://www.luxalgo.com/library/concept/williams-vix-fix/) | duplicate | no: concept page; its rule is carried by L0279 |  |  | merged into L0279 |
| C0794 | [Yang-Zhang Estimator](https://www.luxalgo.com/library/concept/yang-zhang-estimator/) | no_rule | no: concept page: definition / education, merged into its implementation L0249 |  |  | merged into L0249 |

## Concepts: Volume & Order Flow (91)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0005 | [80% Rule](https://www.luxalgo.com/library/concept/80-percent-rule/) | duplicate | no: concept page; its rule is carried by L0315 |  |  | merged into L0315 |
| C0009 | [Absorption & Exhaustion](https://www.luxalgo.com/library/concept/absorption-and-exhaustion/) | no_rule | no: concept page; its rule (if any) is carried by the implementation indicator L0475 |  |  | merged into L0475 |
| C0012 | [Accumulation/Distribution Line](https://www.luxalgo.com/library/concept/accumulation-distribution-line/) | duplicate | no: concept page; its Library implementation L0355 carries the rule |  |  | merged into L0355 |
| C0029 | [Anchored VWAP](https://www.luxalgo.com/library/concept/anchored-vwap/) | no_rule | no: concept page: definition / education, merged into its implementation L0326 |  |  | merged into L0326 |
| C0045 | [Auction Failure](https://www.luxalgo.com/library/concept/auction-failure/) | duplicate | no: concept page; its Library implementation L0334 carries the rule |  |  | merged into L0334 |
| C0046 | [Auction Market Theory](https://www.luxalgo.com/library/concept/auction-market-theory/) | no_rule | no: concept page: definition / education, merged into its implementation L0308 |  |  | merged into L0308 |
| C0053 | [Balance vs Imbalance](https://www.luxalgo.com/library/concept/balance-vs-imbalance/) | duplicate | no: concept page; its Library implementation L0351 carries the rule |  |  | merged into L0351 |
| C0065 | [Better Volume Classifications](https://www.luxalgo.com/library/concept/better-volume-classifications/) | duplicate | no: concept page; its Library implementation L0339 carries the rule |  |  | merged into L0339 |
| C0066 | [Bid/ask Imbalance](https://www.luxalgo.com/library/concept/bid-ask-imbalance/) | needs_external | no: concept page: definition / education, merged into its implementation L0318 |  |  | merged into L0318 |
| C0067 | [Bill Williams Market Facilitation Index](https://www.luxalgo.com/library/concept/bill-williams-market-facilitation-index/) | duplicate | no: concept page; its Library implementation L0369 carries the rule |  |  | merged into L0369 |
| C0069 | [Block Trades](https://www.luxalgo.com/library/concept/block-trades/) | needs_external | no: tape / block data |  |  |  |
| C0101 | [Chaikin Money Flow](https://www.luxalgo.com/library/concept/chaikin-money-flow/) | duplicate | no: concept page; its Library implementation L0378 carries the rule |  |  | merged into L0378 |
| C0102 | [Chaikin Oscillator](https://www.luxalgo.com/library/concept/chaikin-oscillator/) | duplicate | no: concept page; its Library implementation L0380 carries the rule |  |  | merged into L0380 |
| C0115 | [Churn](https://www.luxalgo.com/library/concept/churn/) | duplicate | no: concept page; its Library implementation L0381 carries the rule |  |  | merged into L0381 |
| C0117 | [Climactic Action](https://www.luxalgo.com/library/concept/climactic-action/) | duplicate | no: concept page; its Library implementation L0340 carries the rule |  |  | merged into L0340 |
| C0146 | [Cumulative Volume Delta](https://www.luxalgo.com/library/concept/cumulative-volume-delta/) | needs_external | no: concept page: definition / education, merged into its implementation L0295 |  |  | merged into L0295 |
| C0159 | [Day-type Taxonomy](https://www.luxalgo.com/library/concept/day-type-taxonomy/) | duplicate | no: concept page; its Library implementation L0349 carries the rule |  |  | merged into L0349 |
| C0165 | [Delta Divergence](https://www.luxalgo.com/library/concept/delta-divergence/) | duplicate | no: concept page; its Library implementation L0332 carries the rule |  |  | merged into L0332 |
| C0167 | [Delta Profile](https://www.luxalgo.com/library/concept/delta-profile/) | no_rule | no: concept page: definition / education, merged into its implementation L0290 |  |  | merged into L0290 |
| C0169 | [Demand Index](https://www.luxalgo.com/library/concept/demand-index/) | duplicate | no: concept page; its Library implementation L0350 carries the rule |  |  | merged into L0350 |
| C0183 | [DOM](https://www.luxalgo.com/library/concept/dom/) | no_rule | no: concept page: definition / education, merged into its implementation L0291 |  |  | merged into L0291 |
| C0201 | [Ease of Movement](https://www.luxalgo.com/library/concept/ease-of-movement/) | duplicate | no: concept page; its Library implementation L0377 carries the rule |  |  | merged into L0377 |
| C0230 | [Excess](https://www.luxalgo.com/library/concept/excess/) | duplicate | no: concept page; its Library implementation L0353 carries the rule |  |  | merged into L0353 |
| C0232 | [Execution Algo Footprints](https://www.luxalgo.com/library/concept/execution-algo-footprints/) | needs_external | no: concept page: definition / education, merged into its implementation L0311 |  |  | merged into L0311 |
| C0263 | [Footprint Concepts](https://www.luxalgo.com/library/concept/footprint-concepts/) | no_rule | no: concept page: definition / education, merged into its implementation L0282 |  |  | merged into L0282 |
| C0264 | [Force Index](https://www.luxalgo.com/library/concept/force-index/) | duplicate | no: concept page; its Library implementation L0372 carries the rule |  |  | merged into L0372 |
| C0307 | [Herrick Payoff Index](https://www.luxalgo.com/library/concept/herrick-payoff-index/) | needs_external | no: futures OI and volume |  |  |  |
| C0310 | [High/low-volume Nodes](https://www.luxalgo.com/library/concept/high-low-volume-nodes/) | no_rule | no: concept page: definition / education, merged into its implementation L0292 |  |  | merged into L0292 |
| C0322 | [Iceberg Detection](https://www.luxalgo.com/library/concept/iceberg-detection/) | needs_external | no: order book |  |  |  |
| C0337 | [Initial Balance](https://www.luxalgo.com/library/concept/initial-balance/) | duplicate | no: concept page; its rule is carried by L0306 |  |  | merged into L0306 |
| C0343 | [Intraday Intensity](https://www.luxalgo.com/library/concept/intraday-intensity/) | duplicate | no: concept page; its Library implementation L0365 carries the rule |  |  | merged into L0365 |
| C0369 | [Klinger Volume Oscillator](https://www.luxalgo.com/library/concept/klinger-volume-oscillator/) | duplicate | no: concept page; its Library implementation L0376 carries the rule |  |  | merged into L0376 |
| C0402 | [Manipulation Footprints](https://www.luxalgo.com/library/concept/manipulation-footprints/) | needs_external | no: order book |  |  |  |
| C0419 | [Midpoint/half-back of Session](https://www.luxalgo.com/library/concept/midpoint-half-back-of-session/) | duplicate | no: concept page; its Library implementation L0370 carries the rule |  |  | merged into L0370 |
| C0429 | [Money Flow Index](https://www.luxalgo.com/library/concept/money-flow-index/) | duplicate | no: concept page; its rule (if any) is carried by the implementation L0359 (money-flow-index) |  |  | merged into L0359 |
| C0439 | [Naked POC](https://www.luxalgo.com/library/concept/naked-poc/) | no_rule | no: concept page: definition / education, merged into its implementation L0310 |  |  | merged into L0310 |
| C0441 | [Negative Volume Index](https://www.luxalgo.com/library/concept/negative-volume-index/) | duplicate | no: concept page; its Library implementation L0379 carries the rule |  |  | merged into L0379 |
| C0448 | [No-demand / No-supply Bars](https://www.luxalgo.com/library/concept/no-demand-no-supply-bars/) | duplicate | no: concept page; its Library implementation L0335 carries the rule |  |  | merged into L0335 |
| C0452 | [OBV](https://www.luxalgo.com/library/concept/obv/) | duplicate | no: concept page; its Library implementation L0374 carries the rule |  |  | merged into L0374 |
| C0453 | [OBV Divergence](https://www.luxalgo.com/library/concept/obv-divergence/) | duplicate | no: concept page; its Library implementation L0323 carries the rule |  |  | merged into L0323 |
| C0457 | [One-timeframing](https://www.luxalgo.com/library/concept/one-timeframing/) | duplicate | no: concept page; its Library implementation L0344 carries the rule |  |  | merged into L0344 |
| C0461 | [Open Types](https://www.luxalgo.com/library/concept/open-types/) | duplicate | no: concept page; its Library implementation L0383 carries the rule |  |  | merged into L0383 |
| C0467 | [Order-book Imbalance](https://www.luxalgo.com/library/concept/order-book-imbalance/) | needs_external | no: order book |  |  |  |
| C0492 | [Periodic VWAPs](https://www.luxalgo.com/library/concept/periodic-vwaps/) | no_rule | no: concept page: definition / education, merged into its implementation L0303 |  |  | merged into L0303 |
| C0497 | [Pocket Pivot](https://www.luxalgo.com/library/concept/pocket-pivot/) | duplicate | no: concept page; its Library implementation L0342 carries the rule |  |  | merged into L0342 |
| C0500 | [Point of Control](https://www.luxalgo.com/library/concept/point-of-control/) | no_rule | no: concept page: definition / education, merged into its implementation L0298 |  |  | merged into L0298 |
| C0504 | [Poor High/poor Low](https://www.luxalgo.com/library/concept/poor-high-poor-low/) | duplicate | no: concept page; its Library implementation L0361 carries the rule |  |  | merged into L0361 |
| C0505 | [Positive Volume Index](https://www.luxalgo.com/library/concept/positive-volume-index/) | duplicate | no: concept page; its Library implementation L0357 carries the rule |  |  | merged into L0357 |
| C0513 | [Price Volume Trend](https://www.luxalgo.com/library/concept/price-volume-trend/) | duplicate | no: concept page; its Library implementation L0373 carries the rule |  |  | merged into L0373 |
| C0514 | [Price Zone Oscillator](https://www.luxalgo.com/library/concept/price-zone-oscillator/) | duplicate | no: concept page; its rule is carried by L0317 |  |  | merged into L0317 |
| C0517 | [Profile Shape Taxonomy](https://www.luxalgo.com/library/concept/profile-shape-taxonomy/) | no_rule | no: concept page: definition / education, merged into its implementation L0307 |  |  | merged into L0307 |
| C0525 | [PVO](https://www.luxalgo.com/library/concept/pvo/) | duplicate | no: concept page; its Library implementation L0367 carries the rule |  |  | merged into L0367 |
| C0559 | [Relative Volume](https://www.luxalgo.com/library/concept/relative-volume/) | duplicate | no: concept page; its Library implementation L0336 carries the rule |  |  | merged into L0336 |
| C0563 | [Responsive vs Initiative Activity](https://www.luxalgo.com/library/concept/responsive-vs-initiative-activity/) | duplicate | no: concept page; its Library implementation L0375 carries the rule |  |  | merged into L0375 |
| C0564 | [Resting Liquidity / Liquidity Heatmap](https://www.luxalgo.com/library/concept/resting-liquidity-liquidity-heatmap/) | no_rule | no: concept page: definition / education, merged into its implementation L0320 |  |  | merged into L0320 |
| C0575 | [Rolling VWAP](https://www.luxalgo.com/library/concept/rolling-vwap/) | no_rule | no: concept page: definition / education, merged into its implementation L0314 |  |  | merged into L0314 |
| C0577 | [Rotation Factor](https://www.luxalgo.com/library/concept/rotation-factor/) | duplicate | no: concept page; its Library implementation L0364 carries the rule |  |  | merged into L0364 |
| C0605 | [Session VWAP](https://www.luxalgo.com/library/concept/session-vwap/) | duplicate | no: concept page; its rule is carried by L0294 |  |  | merged into L0294 |
| C0614 | [Single Prints](https://www.luxalgo.com/library/concept/single-prints/) | duplicate | no: concept page; its Library implementation L0362 carries the rule |  |  | merged into L0362 |
| C0618 | [Smart Money Index](https://www.luxalgo.com/library/concept/smart-money-index/) | duplicate | no: concept page; its Library implementation L0345 carries the rule |  |  | merged into L0345 |
| C0626 | [Spike Rules](https://www.luxalgo.com/library/concept/spike-rules/) | duplicate | no: concept page; its Library implementation L0384 carries the rule |  |  | merged into L0384 |
| C0642 | [Stopping Volume](https://www.luxalgo.com/library/concept/stopping-volume/) | duplicate | no: concept page; its Library implementation L0325 carries the rule |  |  | merged into L0325 |
| C0644 | [Strength/weakness Background](https://www.luxalgo.com/library/concept/strength-weakness-background/) | duplicate | no: concept page; its Library implementation L0360 carries the rule |  |  | merged into L0360 |
| C0655 | [Sweep Detection](https://www.luxalgo.com/library/concept/sweep-detection/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0515 |  |  | merged into L0515 |
| C0665 | [Tape Reading](https://www.luxalgo.com/library/concept/tape-reading/) | needs_external | no: time & sales |  |  |  |
| C0680 | [TPO Profile](https://www.luxalgo.com/library/concept/tpo-profile/) | no_rule | no: concept page: definition / education, merged into its implementation L0308 |  |  | merged into L0308 |
| C0681 | [Trade Volume Index](https://www.luxalgo.com/library/concept/trade-volume-index/) | duplicate | no: concept page; its Library implementation L0346 carries the rule |  |  | merged into L0346 |
| C0709 | [Twiggs Money Flow](https://www.luxalgo.com/library/concept/twiggs-money-flow/) | duplicate | no: concept page; its Library implementation L0368 carries the rule |  |  | merged into L0368 |
| C0715 | [Unfinished Auction](https://www.luxalgo.com/library/concept/unfinished-auction/) | duplicate | no: concept page; its Library implementation L0361 carries the rule |  |  | merged into L0361 |
| C0716 | [Unfinished Business](https://www.luxalgo.com/library/concept/unfinished-business/) | duplicate | no: concept page; its Library implementation L0343 carries the rule |  |  | merged into L0343 |
| C0719 | [Up/down Volume Ratio](https://www.luxalgo.com/library/concept/up-down-volume-ratio/) | duplicate | no: concept page; its Library implementation L0366 carries the rule |  |  | merged into L0366 |
| C0724 | [Value Area](https://www.luxalgo.com/library/concept/value-area/) | duplicate | no: merged into L0643, its Library implementation, which carries the rule |  |  | merged into L0643 |
| C0725 | [Value Migration](https://www.luxalgo.com/library/concept/value-migration/) | duplicate | no: concept page; its Library implementation L0338 carries the rule |  |  | merged into L0338 |
| C0746 | [Volume at Breakout](https://www.luxalgo.com/library/concept/volume-at-breakout/) | duplicate | no: concept page; its Library implementation L0034 carries the rule |  |  | merged into L0034 |
| C0747 | [Volume Delta](https://www.luxalgo.com/library/concept/volume-delta/) | no_rule | no: concept page: definition / education, merged into its implementation L0283 |  |  | merged into L0283 |
| C0748 | [Volume Divergence](https://www.luxalgo.com/library/concept/volume-divergence/) | needs_external | no: concept page: definition / education, merged into its implementation L0316 |  |  | merged into L0316 |
| C0749 | [Volume Dry-up](https://www.luxalgo.com/library/concept/volume-dry-up/) | duplicate | no: concept page; its rule is carried by L0305 |  |  | merged into L0305 |
| C0750 | [Volume Flow Indicator](https://www.luxalgo.com/library/concept/volume-flow-indicator/) | duplicate | no: concept page; its Library implementation L0347 carries the rule |  |  | merged into L0347 |
| C0752 | [Volume Oscillator](https://www.luxalgo.com/library/concept/volume-oscillator/) | duplicate | no: concept page; its Library implementation L0371 carries the rule |  |  | merged into L0371 |
| C0753 | [Volume Price Trend](https://www.luxalgo.com/library/concept/volume-price-trend/) | duplicate | no: concept page; its Library implementation L0373 carries the rule |  |  | merged into L0373 |
| C0754 | [Volume Profile](https://www.luxalgo.com/library/concept/volume-profile/) | no_rule | no: concept page: definition / education, merged into its implementation L0293 |  |  | merged into L0293 |
| C0756 | [Volume Spike](https://www.luxalgo.com/library/concept/volume-spike/) | needs_external | no: concept page: definition / education, merged into its implementation L0301 |  |  | merged into L0301 |
| C0757 | [Volume Spread Analysis](https://www.luxalgo.com/library/concept/volume-spread-analysis/) | duplicate | no: concept page; its Library implementation L0335 carries the rule |  |  | merged into L0335 |
| C0759 | [Volume Zone Oscillator](https://www.luxalgo.com/library/concept/volume-zone-oscillator/) | duplicate | no: concept page; its Library implementation L0363 carries the rule |  |  | merged into L0363 |
| C0761 | [VPCI](https://www.luxalgo.com/library/concept/vpci/) | duplicate | no: concept page; its Library implementation L0385 carries the rule |  |  | merged into L0385 |
| C0762 | [VSA Test Bar](https://www.luxalgo.com/library/concept/vsa-test-bar/) | duplicate | no: concept page; its Library implementation L0352 carries the rule |  |  | merged into L0352 |
| C0764 | [VWAP Bands](https://www.luxalgo.com/library/concept/vwap-bands/) | no_rule | no: concept page: definition / education, merged into its implementation L0322 |  |  | merged into L0322 |
| C0765 | [VWAP Mean-reversion vs Trend Regimes](https://www.luxalgo.com/library/concept/vwap-mean-reversion-vs-trend-regimes/) | duplicate | no: concept page; its Library implementation L0330 carries the rule |  |  | merged into L0330 |
| C0766 | [VWAP Pinch](https://www.luxalgo.com/library/concept/vwap-pinch/) | duplicate | no: concept page; its Library implementation L0337 carries the rule |  |  | merged into L0337 |
| C0776 | [Weis Wave Volume](https://www.luxalgo.com/library/concept/weis-wave-volume/) | duplicate | no: concept page; its Library implementation L0356 carries the rule |  |  | merged into L0356 |
| C0781 | [Williams A/D](https://www.luxalgo.com/library/concept/williams-a-d/) | duplicate | no: concept page; its Library implementation L0358 carries the rule |  |  | merged into L0358 |

## Concepts: Wyckoff (18)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| C0008 | [Absorption](https://www.luxalgo.com/library/concept/absorption/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0529 |  |  | merged into L0529 |
| C0096 | [Cause & Effect](https://www.luxalgo.com/library/concept/cause-and-effect/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0530 |  |  | merged into L0530 |
| C0124 | [Composite Man](https://www.luxalgo.com/library/concept/composite-man/) | no_rule | no: Wyckoff's narrative device; no entry rule |  |  |  |
| C0202 | [Effort vs Result](https://www.luxalgo.com/library/concept/effort-vs-result/) | duplicate | no: merged into L0538, its Library implementation, which carries the rule |  |  | merged into L0538 |
| C0405 | [Markup & Markdown](https://www.luxalgo.com/library/concept/markup-and-markdown/) | duplicate | no: merged into L0541, its Library implementation, which carries the rule |  |  | merged into L0541 |
| C0447 | [Nine Buying/selling Tests](https://www.luxalgo.com/library/concept/nine-buying-selling-tests/) | duplicate | no: merged into L0540, its Library implementation, which carries the rule |  |  | merged into L0540 |
| C0499 | [Point & Figure Cause Counting](https://www.luxalgo.com/library/concept/point-and-figure-cause-counting/) | duplicate | no: merged into L0542, its Library implementation, which carries the rule |  |  | merged into L0542 |
| C0544 | [Re-accumulation vs Re-distribution Diagnosis](https://www.luxalgo.com/library/concept/re-accumulation-vs-re-distribution-diagnosis/) | duplicate | no: merged into L0539, its Library implementation, which carries the rule |  |  | merged into L0539 |
| C0608 | [Shortening of the Thrust](https://www.luxalgo.com/library/concept/shortening-of-the-thrust/) | duplicate | no: merged into L0544, its Library implementation, which carries the rule |  |  | merged into L0544 |
| C0628 | [Spring](https://www.luxalgo.com/library/concept/spring/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0533 |  |  | merged into L0533 |
| C0650 | [Supply & Demand](https://www.luxalgo.com/library/concept/supply-and-demand/) | no_rule | no: general supply / demand zone concept; no fixed trigger |  |  |  |
| C0684 | [Trading-range Position](https://www.luxalgo.com/library/concept/trading-range-position/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0531 |  |  | merged into L0531 |
| C0721 | [Upthrust](https://www.luxalgo.com/library/concept/upthrust/) | duplicate | no: merged into L0543, its Library implementation, which carries the rule |  |  | merged into L0543 |
| C0722 | [Upthrust After Distribution](https://www.luxalgo.com/library/concept/upthrust-after-distribution/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0535 |  |  | merged into L0535 |
| C0790 | [Wyckoff Accumulation Schematic](https://www.luxalgo.com/library/concept/wyckoff-accumulation-schematic/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0534 |  |  | merged into L0534 |
| C0791 | [Wyckoff Distribution Schematic](https://www.luxalgo.com/library/concept/wyckoff-distribution-schematic/) | duplicate | no: merged into L0537, its Library implementation, which carries the rule |  |  | merged into L0537 |
| C0792 | [Wyckoff Method](https://www.luxalgo.com/library/concept/wyckoff-method/) | duplicate | no: concept page; its rule (if any) is carried by the implementation indicator L0532 |  |  | merged into L0532 |
| C0793 | [Wyckoff Wave & Volume Studies](https://www.luxalgo.com/library/concept/wyckoff-wave-and-volume-studies/) | needs_external | no: concept page; its rule (if any) is carried by the implementation indicator L0536 |  |  | merged into L0536 |

## Indicators: Breadth, Sentiment & External Data (25)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0792 | [Crypto Liquidation Heatmap](https://www.luxalgo.com/library/indicator/crypto-liquidation-heatmap/) | needs_external | no: crypto liquidation estimates across exchanges |  |  |  |
| L0793 | [Liquidation Levels](https://www.luxalgo.com/library/indicator/liquidation-levels/) | needs_external | no: leverage liquidation levels from bar volume |  |  |  |
| L0794 | [Market Breadth Toolkit](https://www.luxalgo.com/library/indicator/market-breadth-toolkit/) | needs_external | no: NYSE / NASDAQ breadth thrusts |  |  | breadth thrust |
| L0795 | [Bitcoin Power Law Clock](https://www.luxalgo.com/library/indicator/bitcoin-power-law-clock/) | long_term | no: Bitcoin power-law cycle clock, daily all-time history |  |  |  |
| L0796 | [Bitcoin Power Law](https://www.luxalgo.com/library/indicator/bitcoin-power-law/) | long_term | no: Bitcoin daily power-law channel (accumulation / overheated zones) |  |  |  |
| L0797 | [Open Interest Inflows & Outflows](https://www.luxalgo.com/library/indicator/open-interest-inflows-outflows/) | needs_external | no: crypto perpetual open interest flows |  |  |  |
| L0798 | [Liquidations Meter](https://www.luxalgo.com/library/indicator/liquidations-meter/) | needs_external | no: crypto liquidation leverage tiers |  |  |  |
| L0799 | [Intermarket Swing Projection](https://www.luxalgo.com/library/indicator/intermarket-swing-projection/) | needs_external | no: an external symbol's swings |  |  |  |
| L0800 | [Relative Performance Areas](https://www.luxalgo.com/library/indicator/relative-performance-areas/) | needs_external | no: a benchmark symbol (SPX) |  |  |  |
| L0801 | [Open Interest Chart](https://www.luxalgo.com/library/indicator/open-interest-chart/) | needs_external | no: futures / COT open interest |  |  |  |
| L0802 | [Liquidation Estimates (Real-Time)](https://www.luxalgo.com/library/indicator/liquidation-estimates-real-time/) | needs_external | no: crypto liquidation estimates |  |  |  |
| L0803 | [On-Chain Analysis](https://www.luxalgo.com/library/indicator/on-chain-analysis/) | needs_external | no: on-chain metrics |  |  |  |
| L0804 | [On-Chain Signals](https://www.luxalgo.com/library/indicator/on-chain-signals/) | needs_external | no: on-chain metrics |  |  |  |
| L0805 | [Stablecoin Dominance](https://www.luxalgo.com/library/indicator/stablecoin-dominance/) | needs_external | no: stablecoin supply data |  |  |  |
| L0806 | [Implied Volatility](https://www.luxalgo.com/library/indicator/implied-volatility/) | no_rule | no: IV regime / expected move; no directional entry |  |  |  |
| L0807 | [Currency Strength](https://www.luxalgo.com/library/indicator/currency-strength/) | needs_external | no: currency pairs basket |  |  |  |
| L0808 | [TICK Arbitrage Toolkit](https://www.luxalgo.com/library/indicator/tick-arbitrage-toolkit/) | needs_external | no: NYSE TICK |  |  | fade an extension-3 TICK extreme |
| L0809 | [Up/down Volume](https://www.luxalgo.com/library/indicator/up-down-volume/) | rule | proxy: index volume does not exist: the ATM CE+PE option volume per bar is the volume | yes |  | smoothed net (up - down) volume crosses above 0; crosses below 0; exit: none stated |
| L0810 | [Relative Strength Scatter Plot](https://www.luxalgo.com/library/indicator/relative-strength-scatter-plot/) | needs_external | no: relative rotation against a benchmark |  |  |  |
| L0811 | [Crypto Wallets Profitability & Performance](https://www.luxalgo.com/library/indicator/crypto-wallets-profitability-performance/) | needs_external | no: on-chain wallet data |  |  |  |
| L0812 | [Put/call Ratio](https://www.luxalgo.com/library/indicator/put-call-ratio/) | rule | proxy: Cboe volume PCR replaced by the index option chain's OI PCR (ATM +/- 5 strikes) | yes | S093 (near) | smoothed PCR leaves the 90th-percentile fear band (contrarian); leaves the 10th-percentile complacency band; exit: extreme exit alerts |
| L0813 | [Relative Crypto Dominance Polar Chart](https://www.luxalgo.com/library/indicator/relative-crypto-dominance-polar-chart/) | needs_external | no: crypto dominance across coins |  |  |  |
| L0814 | [Participation Divergence at Index Highs](https://www.luxalgo.com/library/indicator/participation-divergence-at-index-highs/) | needs_external | no: participation witnesses (% members above 200-day, equal-weight ratio) |  |  | structure break while armed |
| L0815 | [Distribution Day Count](https://www.luxalgo.com/library/indicator/distribution-days/) | no_rule | no: distribution-day count for risk context (needs volume); the page says not entry signals |  |  |  |
| L0816 | [Follow-through Day](https://www.luxalgo.com/library/indicator/follow-through-day/) | needs_external | no: follow-through day needs index volume (daily) |  |  | day 4+ rally of >= 1.25% on higher volume |

## Indicators: Chart & Candlestick Patterns (74)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0568 | [Gap Fill Breakouts](https://www.luxalgo.com/library/indicator/gap-fill-breakouts/) | rule | yes | cap |  | a close through a resistance pivot that sits below an active bearish FVG; a close through a support pivot tied to an active gap; exit: none |
| L0569 | [Ascending Base](https://www.luxalgo.com/library/indicator/ascending-base/) | long_term | no: an O'Neil growth-stock base on daily bars (40-85 bars), volume-confirmed |  |  | close above the third-pullback high on 1.4x volume; exit: 7% stop after the breakout |
| L0570 | [On-neck / In-neck / Thrusting](https://www.luxalgo.com/library/indicator/on-neck-in-neck-thrusting/) | rule | yes | yes |  | on-neck / in-neck / thrusting after a long dark candle below SMA50; a break of the pattern low confirms; exit: invalidation: a push above the second candle's high |
| L0571 | [Rising/falling Three Methods](https://www.luxalgo.com/library/indicator/rising-falling-three-methods/) | rule | yes | yes |  | R3M: long white, 2-5 small contained candles, long white closing above the first close; F3M mirror; exit: invalidation: back through the first candle's far extreme |
| L0572 | [Candle 2 Closure](https://www.luxalgo.com/library/indicator/candle-2-closure/) | rule | yes | yes |  | candle 2 sweeps candle 1's low and closes back inside; candle 3 closes above candle 2's high; mirror; exit: none (equilibrium zones only) |
| L0573 | [Channel Continuation](https://www.luxalgo.com/library/indicator/channel-continuation/) | rule | yes | yes |  | after an up impulse (3+ ATR / 20 bars), a down-sloping parallel channel; a close above its top by the 5% buffer; mirror; exit: width / measured-move targets; a close back inside within 8 bars is a false break |
| L0574 | [Long Wick Detector](https://www.luxalgo.com/library/indicator/long-wick-detector/) | no_rule | no: a map of long-wick levels; the page only says to 'watch for a reaction' on a revisit |  |  |  |
| L0575 | [The Strat](https://www.luxalgo.com/library/indicator/the-strat/) | no_rule | no: numbers candles and finds combos; no trade rule |  |  |  |
| L0576 | [Bull/bear Flag](https://www.luxalgo.com/library/indicator/bull-bear-flag/) | rule | yes | yes |  | bull flag: pole >= 3 ATR, a 4-15 bar pause, a close above the flag; bear flag mirror; exit: target = pole height from the breakout; a close beyond the far flag edge invalidates |
| L0577 | [N Bar Reversal Detector](https://www.luxalgo.com/library/indicator/n-bar-reversal-detector/) | duplicate | yes |  |  | merged into L0590 |
| L0578 | [Evening Star](https://www.luxalgo.com/library/indicator/evening-star/) | rule | yes | yes |  | evening star; a trade below the third candle's low; exit: stop: the star's high |
| L0579 | [Hanging Man](https://www.luxalgo.com/library/indicator/hanging-man/) | rule | yes | yes |  | hanging man after an advance; a close below the body within 3 bars; exit: stop: the pattern high (a new high invalidates) |
| L0580 | [Bart Pattern](https://www.luxalgo.com/library/indicator/bart-pattern/) | no_rule | no: retrospective study tool ('detection is retrospective rather than real-time') |  |  |  |
| L0581 | [Wide-range Bar](https://www.luxalgo.com/library/indicator/wide-range-bar/) | rule | yes | cap | S106 (near) | a wide-range bar closing near its high; closing near its low; exit: none |
| L0582 | [Engulfing Bar](https://www.luxalgo.com/library/indicator/engulfing-bar/) | rule | yes | yes | S075 (near) | full-range bullish engulfing bar (range >= its 14-bar average); a trade above its high; mirror; exit: stop: the signal bar's opposite extreme |
| L0583 | [Candlestick Channels](https://www.luxalgo.com/library/indicator/candlestick-channels/) | rule | yes | cap |  | a cross above the converging upper extremity; a cross below the lower one; exit: none |
| L0584 | [Head & Shoulders](https://www.luxalgo.com/library/indicator/head-and-shoulders/) | rule | yes | yes |  | inverse H&S: a close through the neckline; H&S top: a close through the neckline; exit: measured objective; failure on closes back through the neckline or beyond the right shoulder |
| L0585 | [Session Gap Fill](https://www.luxalgo.com/library/indicator/session-gap-fill/) | no_rule | no: a session-gap statistics dashboard |  |  |  |
| L0586 | [Rectangle](https://www.luxalgo.com/library/indicator/rectangle/) | rule | yes | yes | S083 (near) | a decisive close above a proven rectangle ceiling; below its floor; exit: measured target = box height; a close back inside is a failed break |
| L0587 | [Belt Hold](https://www.luxalgo.com/library/indicator/belt-hold/) | rule | yes | yes |  | bullish belt hold after a decline (opens at its low, closes strongly into the prior range); mirror; exit: invalidation: a trade back through the opening extreme |
| L0588 | [CBC Flip with Targets and Filters](https://www.luxalgo.com/library/indicator/cbc-flip-with-targets-and-filters/) | rule | yes | yes |  | the bias flips up: a close above the previous bar's high; flips down: a close below its low; exit: ATR target / stop (no default multiples on the page) |
| L0589 | [Exhaustion Bar](https://www.luxalgo.com/library/indicator/exhaustion-bar/) | rule | yes | yes |  | selling exhaustion: a fresh 20-bar low on a wide bar closing in its top 25% after a 2-ATR fall; buying exhaustion mirror; exit: stop beyond the wick tip |
| L0590 | [Three Bar Reversal Pattern](https://www.luxalgo.com/library/indicator/three-bar-reversal-pattern/) | rule | yes | yes | S076 (near) | two falling bars then a bar whose high clears bar 1's high; mirror; exit: none |
| L0591 | [O'Neil Base Analysis](https://www.luxalgo.com/library/indicator/oneil-base-analysis/) | long_term | no: O'Neil base cycle on growth stocks (30% prior uptrend, volume surge, 7% stop) |  |  | pivot breakout on +40% volume; exit: 7% base-failure stop |
| L0592 | [Rising & Falling Window Signals](https://www.luxalgo.com/library/indicator/rising-falling-window-signals/) | rule | yes | cap |  | a test of a rising window holding (Regular / Engulfing / Wick); falling window mirror; exit: a clean trade through the window ends it |
| L0593 | [Tweezer Top/bottom](https://www.luxalgo.com/library/indicator/tweezer-top-bottom/) | rule | yes | cap |  | tweezer bottom after a 1-ATR fall; tweezer top; exit: a close past the matched level invalidates |
| L0594 | [Wolfe Wave Detector](https://www.luxalgo.com/library/indicator/wolfe-wave-detector/) | rule | yes | cap |  | a bullish Wolfe wave at point D (reversal toward the 1-4 target line); bearish mirror; exit: target line |
| L0595 | [Exhaustion Gap](https://www.luxalgo.com/library/indicator/exhaustion-gap/) | rule | proxy: true gaps + climactic volume (ATM option proxy) | cap |  | a down exhaustion gap re-entered by a close; an up exhaustion gap re-entered; exit: fill within 5 bars confirms |
| L0596 | [Gravestone Doji](https://www.luxalgo.com/library/indicator/gravestone-doji/) | rule | yes | yes |  | gravestone doji after an advance; a close below the body within 3 bars; exit: stop: the shadow high |
| L0597 | [Pennant](https://www.luxalgo.com/library/indicator/pennant/) | rule | proxy: OHLC and ATR; the breakout volume expansion uses the ATM option volume proxy | yes |  | bull pennant: pole >= 4 ATR, a 4-15 bar converging coil, a close through its upper line; bear pennant mirror; exit: target = pole length from the breakout; a close through the wrong boundary invalidates |
| L0598 | [Rare Candlestick Formations](https://www.luxalgo.com/library/indicator/rare-candlestick-formations/) | rule | yes | cap |  | the bullish rare formations (three stars in the south, stick sandwich, ladder bottom ...); the bearish ones (advance block, deliberation, ladder top ...); exit: none |
| L0599 | [Harami](https://www.luxalgo.com/library/indicator/harami/) | rule | yes | yes |  | bullish harami below SMA50; a close above the first body; bearish mirror; exit: a close through the void level cancels |
| L0600 | [Island Reversal](https://www.luxalgo.com/library/indicator/island-reversal/) | rule | yes | cap |  | bullish island (down gap, pause, up gap); bearish island; exit: none |
| L0601 | [Inverted Hammer](https://www.luxalgo.com/library/indicator/inverted-hammer/) | rule | yes | yes |  | inverted hammer after a decline, confirmed within 3 bars; exit: stop: the pattern low |
| L0602 | [McDonald's Pattern](https://www.luxalgo.com/library/indicator/mcdonalds-pattern/) | no_rule | no: a joke indicator: 'How to trade it? You don't.' |  |  |  |
| L0603 | [Diamond Top/bottom](https://www.luxalgo.com/library/indicator/diamond-top-bottom/) | rule | yes | cap |  | a decisive close up through a diamond's contracting edge; down through it; exit: measure-rule target; failure watch 12 bars |
| L0604 | [Horns Pattern Identifier](https://www.luxalgo.com/library/indicator/horns-pattern-identifier/) | rule | yes | cap |  | price breaches a bullish horn's confirmation line; bearish mirror; exit: measured take-profit |
| L0605 | [Morning Star](https://www.luxalgo.com/library/indicator/morning-star/) | rule | yes | yes |  | morning star; a trade above the third candle's high; exit: stop: the star's low |
| L0606 | [Half Cup](https://www.luxalgo.com/library/indicator/half-cup/) | rule | yes | cap |  | green dot: a close above a half-cup channel's upper line; red dot: below its lower line; exit: none |
| L0607 | [Classic Bar Setups](https://www.luxalgo.com/library/indicator/classic-bar-setups/) | rule | yes | yes | S091 (near) | Oops below yesterday's low / 80-20 / gimmee bar at the lower band; mirrors; exit: the protective stops drawn with each order |
| L0608 | [Spinning Top](https://www.luxalgo.com/library/indicator/spinning-top/) | rule | yes | yes |  | a spinning top resolved by the next close above its high; by a close below its low; exit: none |
| L0609 | [Three Black Crows](https://www.luxalgo.com/library/indicator/three-black-crows/) | rule | yes | yes | S077 (near) | three black crows after an advance; exit: none (bounce levels only) |
| L0610 | [Inverse Head & Shoulders](https://www.luxalgo.com/library/indicator/inverse-head-and-shoulders/) | rule | yes | cap |  | inverse head & shoulders: a close through the neckline; exit: measured target; a close below the right-shoulder low invalidates |
| L0611 | [V-top/V-bottom](https://www.luxalgo.com/library/indicator/v-top-v-bottom/) | rule | yes | cap |  | V-bottom climax / first pullback; V-top mirror; exit: invalidation: the spike extreme taken out |
| L0612 | [Runaway Gap](https://www.luxalgo.com/library/indicator/runaway-gap/) | rule | proxy: true gaps + a 1-3x volume band (ATM option proxy) | cap |  | a with-trend up gap; a with-trend down gap; exit: gap filled ends it; measured target |
| L0613 | [Hikkake](https://www.luxalgo.com/library/indicator/hikkake/) | rule | yes | yes |  | an inside bar falsely broken down, then a trade back above it within 3 bars; mirror; exit: stop past the false break's extreme |
| L0614 | [Scallop](https://www.luxalgo.com/library/indicator/scallop/) | rule | yes | cap |  | ascending scallop: a close above its starting lip; descending mirror; exit: target 50% of the curve; stop at the turn |
| L0615 | [Volume Signature per Pattern](https://www.luxalgo.com/library/indicator/volume-signature-per-pattern/) | needs_external | no: the item IS a volume audit (contracting then expanding volume) |  |  | a Confirmed up break; a Confirmed down break |
| L0616 | [Three Inside Up/down](https://www.luxalgo.com/library/indicator/three-inside-up-down/) | rule | yes | yes |  | three inside up: third close above the first candle's high; three inside down mirror; exit: a close back through the far extreme |
| L0617 | [Marubozu](https://www.luxalgo.com/library/indicator/marubozu/) | rule | yes | cap | S078 (near) | a bullish marubozu (with-trend drive); a bearish marubozu; exit: midpoint lost / fully retraced |
| L0618 | [Measured-move Up/down](https://www.luxalgo.com/library/indicator/measured-move-up-down/) | rule | yes | yes |  | measured move up: a 33-67% correction of the first leg confirmed (C low); measured move down; exit: stop at C; target = the first leg projected from C |
| L0619 | [Piercing Line](https://www.luxalgo.com/library/indicator/piercing-line/) | rule | yes | yes |  | piercing line below SMA50; a trade above the pattern high; exit: stop: the second candle's low |
| L0620 | [Dragonfly Doji](https://www.luxalgo.com/library/indicator/dragonfly-doji/) | rule | yes | yes | S074 (near) | dragonfly doji after a decline; a close above the body within 3 bars; exit: stop: the shadow low |
| L0621 | [Upside/downside Tasuki Gap](https://www.luxalgo.com/library/indicator/upside-downside-tasuki-gap/) | rule | yes | cap |  | upside tasuki gap; a trade above the second candle's high; downside mirror; exit: a close through the whole gap voids |
| L0622 | [Double-bottom Base](https://www.luxalgo.com/library/indicator/double-bottom-base/) | long_term | no: W-shaped growth-stock base over 35-250 daily bars, volume breakout |  |  | close above the buy point on 1.4x volume; exit: 7% stop |
| L0623 | [High-wave Candle](https://www.luxalgo.com/library/indicator/high-wave-candle/) | rule | yes | yes |  | a high-wave candle's bracket resolves up (close above its high); resolves down; exit: the other end of the bracket |
| L0624 | [Flat Base](https://www.luxalgo.com/library/indicator/flat-base/) | long_term | no: IBD flat base, 'reads best on weekly charts' |  |  | close above the pivot on 1.4x volume; exit: range low |
| L0625 | [Matching Low/high](https://www.luxalgo.com/library/indicator/matching-low-high/) | rule | yes | yes |  | matching low held: a close above its band within 10 bars; matching high held: a close below its band; exit: the stop just past the matched closes |
| L0626 | [Dark Cloud Cover](https://www.luxalgo.com/library/indicator/dark-cloud-cover/) | rule | yes | cap |  | dark cloud cover; a trade below the pattern low; exit: stop above the second candle's high |
| L0627 | [IPO Base](https://www.luxalgo.com/library/indicator/ipo-base/) | long_term | no: a recent listing's first base (daily, lockup window, volume) |  |  | close above the base high on +40% volume; exit: base low |
| L0628 | [Tri-star](https://www.luxalgo.com/library/indicator/tri-star/) | rule | yes | cap |  | a bullish tri-star confirmed within 3 bars; bearish mirror; exit: middle doji extreme |
| L0629 | [Abandoned Baby](https://www.luxalgo.com/library/indicator/abandoned-baby/) | rule | yes | cap |  | a bullish abandoned baby (gapped doji); bearish mirror; exit: stop at the doji extreme; 2R target |
| L0630 | [Ascending/Descending/Symmetrical Triangle](https://www.luxalgo.com/library/indicator/ascending-descending-symmetrical-triangle/) | rule | yes | cap | S082 (near) | a decisive close above a triangle's upper boundary; below its lower one; exit: measured target; stop near the last swing |
| L0631 | [Bump-and-Run Reversal](https://www.luxalgo.com/library/indicator/bump-and-run-reversal/) | rule | yes | cap |  | bump-and-run bottom: a close back up through the lead-in line; top mirror; exit: bump-height target; stop at the rollover extreme |
| L0632 | [Complex H&S](https://www.luxalgo.com/library/indicator/complex-h-and-s/) | rule | yes | cap |  | complex inverse H&S: a close through the neckline; complex top mirror; exit: head-to-neckline target; stop at the nearest right shoulder |
| L0633 | [Cup-with-Handle Base](https://www.luxalgo.com/library/indicator/cup-with-handle-base/) | long_term | no: O'Neil cup-with-handle on growth stocks (12-35% cup after a 30% advance, volume) |  |  | close above the handle pivot on 1.4x volume; exit: 7% stop, 20-25% profit zone |
| L0634 | [Dead Cat Bounce](https://www.luxalgo.com/library/indicator/dead-cat-bounce/) | rule | no: needs a one-day collapse of 15-70%, which an index never prints |  |  | rollover: a close below the bounce's short-term low; exit: stop above the bounce high; target the event low |
| L0635 | [Final Flag](https://www.luxalgo.com/library/indicator/final-flag/) | rule | yes | cap |  | a failed final-flag breakout to a new low, back inside the flag; mirror at highs; exit: stop beyond the breakout extreme; target the final leg's start |
| L0636 | [High Tight Flag](https://www.luxalgo.com/library/indicator/high-tight-flag/) | long_term | no: a 90%+ pole in 40 bars: a growth-stock pattern an index never prints |  |  | close above the flag high on 1.4x volume; exit: flag-low stop |
| L0637 | [Kicking Pattern](https://www.luxalgo.com/library/indicator/kicking/) | rule | yes | cap |  | bullish kicker (gapped opposite marubozu); bearish kicker; exit: a close back through the gap; 2R target |
| L0638 | [Spike and Channel](https://www.luxalgo.com/library/indicator/spike-and-channel/) | rule | yes | cap |  | after a down spike and channel: trendline break, failed test of the low, break above the test; mirror; exit: target the channel start; stop beyond the test extreme |
| L0639 | [Three Rising Valleys & Falling Peaks](https://www.luxalgo.com/library/indicator/three-rising-valleys-falling-peaks/) | rule | yes | cap |  | three rising valleys: a close above the highest peak; three falling peaks: a close below the lowest valley; exit: target % of height; stop beyond the third swing |
| L0640 | [Three White Soldiers](https://www.luxalgo.com/library/indicator/three-white-soldiers/) | rule | yes | cap | S077 (near) | three white soldiers after a decline (entry at the midpoint, first close or third close); exit: stop at the pattern low; 2R target |
| L0641 | [Triple Top/Bottom](https://www.luxalgo.com/library/indicator/triple-top-bottom/) | rule | yes | cap |  | triple bottom: a decisive close above the confirmation level; triple top mirror; exit: measured target; stop beyond the third test |

## Indicators: Elliott & Harmonics (23)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0545 | [Elliott Wave](https://www.luxalgo.com/library/indicator/elliott-wave/) | no_rule | no: automatic wave labels and Fib zones; no entry |  |  |  |
| L0546 | [Truncation](https://www.luxalgo.com/library/indicator/truncation/) | rule | yes | yes |  | a truncated down-impulse (wave 5 short of wave 3) confirmed by a close through the wave-4 extreme; a truncated up-impulse confirmed by a close through wave 4; exit: refuted by any trade beyond the wave-3 extreme |
| L0547 | [Cypher](https://www.luxalgo.com/library/indicator/cypher/) | rule | yes | yes |  | bullish Cypher: trade into D (0.786 of XC), then a close back above D; bearish mirror; exit: stop: a decisive close beyond X; staged targets 0.382 / 0.618 of CD, then C |
| L0548 | [Harmonic Pattern Detection](https://www.luxalgo.com/library/indicator/harmonic-pattern-detection/) | no_rule | no: a manual drawing tool: Boss places the five vertices by hand; nothing to compute on its own |  |  |  |
| L0549 | [Half-Retracement Reversal Detector](https://www.luxalgo.com/library/indicator/5-0/) | rule | yes | yes |  | bullish 5-0: trade into the 0.50 BC retracement, then a close back up; bearish mirror; exit: invalidation: a close through 0.618 of BC; target the C extreme |
| L0550 | [Measured Move Detector](https://www.luxalgo.com/library/indicator/abcd/) | rule | yes | yes |  | bullish AB=CD completion: D's swing low confirms at 1.0 (or 1.272 / 1.618) x AB; bearish mirror; exit: voids before completion only; no exit |
| L0551 | [Elliott Hard Rules](https://www.luxalgo.com/library/indicator/elliott-hard-rules/) | no_rule | no: validates a count and draws invalidation levels; no entry |  |  |  |
| L0552 | [Three Drive Pattern Detector](https://www.luxalgo.com/library/indicator/three-drive-pattern-detector/) | rule | yes | cap |  | a completed bullish three-drive pattern (third drive low); bearish mirror; exit: common practice: stop at the 1.618 extension of the final drive |
| L0553 | [Triangle](https://www.luxalgo.com/library/indicator/triangle/) | rule | yes | yes |  | thrust: a close through the B-D line after an E low; mirror after an E high; exit: target widest part x 1; invalidation depth 0.5 |
| L0554 | [Wave Degree Hierarchy](https://www.luxalgo.com/library/indicator/wave-degree-hierarchy/) | no_rule | no: degree context and invalidation levels; notation is bookkeeping, not an entry |  |  |  |
| L0555 | [Diagonals](https://www.luxalgo.com/library/indicator/diagonals/) | rule | yes | yes |  | a falling diagonal (wedge) broken back up through its 2-4 line; a rising diagonal broken down through its 2-4 line; exit: ending diagonal: origin target; invalidation beyond wave 5 |
| L0556 | [Motive Wave](https://www.luxalgo.com/library/indicator/motive-wave/) | no_rule | no: a completed count 'argues for a corrective phase' with no trigger |  |  |  |
| L0557 | [Wave Extension](https://www.luxalgo.com/library/indicator/wave-extension/) | no_rule | no: extension labels and wave-5 targets; no entry |  |  |  |
| L0558 | [Potential Reversal Zone](https://www.luxalgo.com/library/indicator/potential-reversal-zone/) | rule | yes | yes |  | bullish PRZ: a test of the zone then a close back through its near edge; bearish mirror; exit: stop beyond the far edge; targets 0.382 / 0.618 of AD |
| L0559 | [NeoWave Logic](https://www.luxalgo.com/library/indicator/neowave-logic/) | no_rule | no: labels structures and grades them later; no entry |  |  |  |
| L0560 | [Anti-patterns](https://www.luxalgo.com/library/indicator/anti-patterns/) | rule | yes | cap |  | an anti-pattern completing at a trough (react up); at a peak (react down); exit: the completion zone; no stop stated |
| L0561 | [RSI BAMM](https://www.luxalgo.com/library/indicator/rsi-bamm/) | rule | yes | yes |  | W: second low on a higher RSI low inside the 0.886-1.13 zone, RSI swing low confirmed; M: second high on a lower RSI high inside the zone, RSI swing high confirmed; exit: exit cue: RSI recrosses 50; a close beyond 1.13 voids |
| L0562 | [Overextension Reversal Detector](https://www.luxalgo.com/library/indicator/shark/) | rule | yes | yes |  | bullish Shark: trade into the 0.886-1.13 band of 0X, then a close back through the near edge; bearish mirror; exit: invalidation: a close past the far 1.13 edge; targets 0.382 / 0.618 of BC |
| L0563 | [Elliott Guidelines](https://www.luxalgo.com/library/indicator/elliott-guidelines/) | no_rule | no: a guideline scorecard 'not a trade signal' |  |  |  |
| L0564 | [BAMM](https://www.luxalgo.com/library/indicator/bamm/) | rule | yes | yes |  | a bearish Bat front half: a close through B upward starts the magnet leg to 0.886; bullish Bat front half: a close through B downward; exit: arrival at 0.886 (target); a close back through B (reclaim) invalidates |
| L0565 | [Exotic Harmonics](https://www.luxalgo.com/library/indicator/exotic-harmonics/) | rule | yes | cap |  | a swing-low D inside the Nen Star / White Swan / Black Swan windows; swing-high D mirror; exit: invalidation beyond the D extreme; T1 0.382, T2 0.618 of CD |
| L0566 | [PRZ Execution](https://www.luxalgo.com/library/indicator/prz-execution/) | rule | yes | cap |  | terminal-bar rejection in a bullish 0.786-0.886 PRZ; bearish mirror; exit: invalidation: 2 closes beyond the limit; 100-bar timeout |
| L0567 | [Flat](https://www.luxalgo.com/library/indicator/flat/) | no_rule | no: detects flats and projects wave-C targets; no entry |  |  |  |

## Indicators: Machine Learning (19)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0735 | [Nadaraya-Watson Envelope](https://www.luxalgo.com/library/indicator/nadaraya-watson-envelope/) | rule | yes | yes |  | price crosses below the lower envelope (stretched decline, mean-reversion long); price crosses above the upper envelope; exit: back toward the centre |
| L0736 | [kNN Market Architecture](https://www.luxalgo.com/library/indicator/knn-market-architecture/) | rule | yes | cap | S089 (near) | break of structure upward on the bias layer; downward |
| L0737 | [Dynamic Time Warping Similarity](https://www.luxalgo.com/library/indicator/dynamic-time-warping-similarity/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0738 | [Nadaraya-Watson Smoothers](https://www.luxalgo.com/library/indicator/nadaraya-watson-smoothers/) | rule | yes | yes |  | the endpoint smoother turns up; turns down; exit: the opposite turn |
| L0739 | [The Echo Forecast](https://www.luxalgo.com/library/indicator/the-echo-forecast/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0740 | [KDE Value Clouds](https://www.luxalgo.com/library/indicator/kde-value-clouds/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0741 | [Structural SVM Ranker](https://www.luxalgo.com/library/indicator/structural-svm-ranker/) | rule | proxy: relative volume via the ATM option volume proxy | cap | S089 (near) | BOS / CHoCH up with a score above 60-70; the mirror |
| L0742 | [Historical Price Projection](https://www.luxalgo.com/library/indicator/historical-price-projection/) | no_rule | no: manual anchor |  |  |  |
| L0743 | [AI Channels (Clustering)](https://www.luxalgo.com/library/indicator/ai-channels-clustering/) | rule | yes | yes |  | price moves above the upper extremity (uptrend); below the lower extremity; exit: none stated |
| L0744 | [Machine Learning: Gaussian Process Regression](https://www.luxalgo.com/library/indicator/machine-learning-gaussian-process-regression/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0745 | [Decision Trees](https://www.luxalgo.com/library/indicator/decision-trees/) | rule | proxy: one of five features is relative volume | cap |  | prediction crosses above the centre (Bullish Flip); below (Bearish Flip) |
| L0746 | [Model Stacking](https://www.luxalgo.com/library/indicator/model-stacking/) | rule | proxy: a volume/volatility base learner | cap |  | stacked probability crosses above 60; below 40 |
| L0747 | [Matrix Profile](https://www.luxalgo.com/library/indicator/matrix-profile/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0748 | [Gaussian Mixture Models](https://www.luxalgo.com/library/indicator/gaussian-mixture-models/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0749 | [Gradient Boosting](https://www.luxalgo.com/library/indicator/gradient-boosting/) | rule | yes | cap |  | P(up) crosses above the centre / above the 60% threshold; the mirror |
| L0750 | [Ensemble Voting of Signals](https://www.luxalgo.com/library/indicator/ensemble-voting-of-signals/) | rule | proxy: OBV and MFI voters need volume: left out (7 price voters) | yes |  | consensus crosses above +20 (Buy rating); crosses below -20 (Sell); exit: the opposite rating |
| L0751 | [Logistic Signal Calibration](https://www.luxalgo.com/library/indicator/logistic-signal-calibration/) | rule | proxy: index OHLC plus the ATM option volume as the volume-flow feature's volume | yes |  | logistic score crosses above 0.7; score crosses below 0.3; exit: none stated (10-bar horizon grades the score) |
| L0752 | [Machine Learning: Anchored Gaussian Process Regression](https://www.luxalgo.com/library/indicator/machine-learning-anchored-gaussian-process-regression/) | no_rule | no: forecast line drawn between two hand-placed anchors; the page says it is never an entry trigger |  |  |  |
| L0753 | [Bagging](https://www.luxalgo.com/library/indicator/bagging/) | rule | proxy: index OHLC; the k-NN ensemble is retrained causally every bar on the last 100 labelled bars | yes |  | bagged prediction crosses above 0; crosses below 0; exit: opposite zero cross (as coded) |

## Indicators: Market Structure (61)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0386 | [Smart Money Concepts (SMC)](https://www.luxalgo.com/library/indicator/smart-money-concepts-smc/) | rule | yes | yes | S089 (near) | swing-structure BOS (with trend) or CHoCH (against) up; mirror down; exit: opposite structure; order blocks / FVG as context |
| L0387 | [MSS Sweeps](https://www.luxalgo.com/library/indicator/mss-sweeps/) | rule | yes | cap |  | sweep and reclaim of a protected higher low after a bullish BOS (continuation); mirror |
| L0388 | [Structure & Trend Dashboard](https://www.luxalgo.com/library/indicator/structure-trend-dashboard/) | duplicate | no: same rule as L0386 |  |  | merged into L0386 |
| L0389 | [HTF Swing Structure Signals](https://www.luxalgo.com/library/indicator/htf-swing-structure-signals/) | rule | yes | yes | S089 (near) | after a bullish CHoCH with price above the HTF EMA, a touch of the 50% level of the break leg; mirror; exit: level expires after Max Bars |
| L0390 | [MSS Sweep Fib Retrace](https://www.luxalgo.com/library/indicator/mss-sweep-fib-retrace/) | rule | yes | yes | S087 (near) | sweep of a pivot low, MSS up with momentum candles, then a tap of the 50% of the sweep leg; mirror; exit: ATR-sized stop and target |
| L0391 | [Price Action Concepts](https://www.luxalgo.com/library/indicator/luxalgo-price-action-concepts/) | duplicate | no: same rule as L0386 |  |  | merged into L0386 |
| L0392 | [Market Structure & Fibonacci Zones + RR](https://www.luxalgo.com/library/indicator/market-structure-fibonacci-zones-rr/) | rule | yes | yes | S027 (near) | after a bullish BOS (trend flip), pullback into the 38.2-50% zone with a bullish close; mirror; exit: stop at the trend origin, target at RR |
| L0393 | [Retest & Break Setup](https://www.luxalgo.com/library/indicator/retest-break-setup/) | rule | yes | yes | S112 (near) | pivot high broken, K retests hold, close above the retest phase high within N bars; mirror at pivot lows |
| L0394 | [Market Structure Break & OB Probability Toolkit](https://www.luxalgo.com/library/indicator/market-structure-break-ob-probability-toolkit/) | rule | yes | yes | S088 (near) | momentum-validated bullish MSB, then retracement into the order block; mirror |
| L0395 | [Structural Leg Profiler](https://www.luxalgo.com/library/indicator/structural-leg-profiler/) | no_rule | no: no entry rule on the page |  |  |  |
| L0396 | [Market Structure & Scatter Dashboard](https://www.luxalgo.com/library/indicator/market-structure-scatter-dashboard/) | duplicate | no: same rule as L0408 |  |  | merged into L0408 |
| L0397 | [Market Structure with Inducements & Sweeps](https://www.luxalgo.com/library/indicator/market-structure-with-inducements-sweeps/) | rule | yes | yes | S089 (near) | CHoCH up from major swings; BOS up after an inducement; mirror |
| L0398 | [Market Structure CHoCH/BOS (Fractal)](https://www.luxalgo.com/library/indicator/market-structure-choch-bos-fractal/) | rule | yes | yes | S089 (near) | close above the latest unbroken up-fractal high (CHoCH or BOS); close below the latest unbroken down-fractal low; exit: opposite structure label (reversal read) |
| L0399 | [Range Detector](https://www.luxalgo.com/library/indicator/range-detector/) | rule | yes | yes | S083 (near) | break above a detected range's top; break below its bottom |
| L0400 | [Market Structure (Breakers)](https://www.luxalgo.com/library/indicator/market-structure-breakers/) | rule | yes | yes | S029 (near) | return to a bullish breaker (support event) after a break of structure; return to a bearish breaker; exit: breaker giving way = exit |
| L0401 | [Swing Failure Pattern (SFP)](https://www.luxalgo.com/library/indicator/swing-failure-pattern-sfp/) | rule | yes | yes | S085 (near) | bullish SFP: wick under a swing low, close back above; bearish SFP: wick above a swing high, close back below; exit: confirmation level frames target / stop |
| L0402 | [1-2-3 Reversal](https://www.luxalgo.com/library/indicator/1-2-3-reversal/) | rule | yes | yes | S089 (near) | 1-2-3 bottom: close above point 2 after a decline; 1-2-3 top: close below point 2 after an advance; exit: stop at point 1 |
| L0403 | [Pivot Strength](https://www.luxalgo.com/library/indicator/pivot-strength/) | no_rule | no: no entry rule on the page |  |  |  |
| L0404 | [Swing Highs/Lows & Candle Patterns](https://www.luxalgo.com/library/indicator/swing-highs-lows-candle-patterns/) | rule | yes | cap |  | hammer / bullish engulfing at a confirmed swing low; shooting star / hanging man at a swing high |
| L0405 | [Pure Price Action Structures](https://www.luxalgo.com/library/indicator/pure-price-action-structures/) | rule | yes | yes | S089 (near) | close above the latest swing high at the chosen rank (MSS/CHoCH or BOS); close below the latest swing low; exit: opposite label |
| L0406 | [Market Structure (Intrabar)](https://www.luxalgo.com/library/indicator/market-structure-intrabar/) | duplicate | no: same rule as L0405 |  |  | merged into L0405 |
| L0407 | [Measured Move](https://www.luxalgo.com/library/indicator/measured-move/) | rule | yes | yes |  | enter at C of an A-B-C up structure (33-67% retracement); mirror; exit: stop A, target C + (B - A) |
| L0408 | [Market Structure Targets Model](https://www.luxalgo.com/library/indicator/market-structure-targets-model/) | rule | yes | yes | S089 (near) | MSS or MSB up (close through the latest pivot high); mirror; exit: projected % target from the structure leg |
| L0409 | [Market Structure Oscillator](https://www.luxalgo.com/library/indicator/market-structure-oscillator/) | rule | yes | cap |  | oscillator crosses above 50; crosses below 50 |
| L0410 | [Protected Swings](https://www.luxalgo.com/library/indicator/protected-swings/) | rule | yes | yes | S090 (near) | protected swing low: sweep then body close above the down-run open (CISD); protected swing high; exit: confirmation level = invalidation |
| L0411 | [Livermore Pivotal Point](https://www.luxalgo.com/library/indicator/livermore-pivotal-point/) | long_term | no: percent thresholds far beyond intraday moves |  |  |  |
| L0412 | [Master Pattern](https://www.luxalgo.com/library/indicator/master-pattern/) | rule | yes | yes |  | close above a contraction range (lower high + higher low); close below it; exit: liquidity levels as targets (not coded) |
| L0413 | [False Breakout](https://www.luxalgo.com/library/indicator/false-breakout/) | rule | yes | yes | S085 (near) | bear trap: close below a swing low, back above inside the window; bull trap: close above a swing high, back below; exit: stop beyond the false-break extreme |
| L0414 | [Pivot Point Profile](https://www.luxalgo.com/library/indicator/pivot-point-profile/) | no_rule | no: no entry rule on the page |  |  |  |
| L0415 | [ICT Anchored Market Structures with Validation](https://www.luxalgo.com/library/indicator/ict-anchored-market-structures-with-validation/) | rule | yes | yes | S089 (near) | bullish CHoCH/BOS confirmed by a close beyond the level + ATR(17); bearish mirror; exit: a close back through the ATR zone = sweep (no trade) |
| L0416 | [Delta ZigZag](https://www.luxalgo.com/library/indicator/delta-zigzag/) | needs_external | no: order-flow delta |  |  |  |
| L0417 | [Multi Timeframe Market Formation](https://www.luxalgo.com/library/indicator/multi-timeframe-market-formation/) | no_rule | no: no entry rule on the page |  |  |  |
| L0418 | [Dow Theory](https://www.luxalgo.com/library/indicator/dow-theory/) | rule | yes | yes | S089 (near) | primary trend turns up (rising swing pair, or failure swing then close through the prior swing high); turns down; exit: next primary trend change |
| L0419 | [Swing Breakout Sequence](https://www.luxalgo.com/library/indicator/swing-breakout-sequence/) | rule | yes | cap |  | third (decisive) break after the five-point sequence; mirror |
| L0420 | [Candlestick Structure](https://www.luxalgo.com/library/indicator/candlestick-structure/) | rule | yes | cap |  | trend-aligned bullish candle formation (16 patterns); bearish |
| L0421 | [Zig Zag Channels](https://www.luxalgo.com/library/indicator/zig-zag-channels/) | no_rule | no: no entry rule on the page |  |  |  |
| L0422 | [Range Intelligence Suite](https://www.luxalgo.com/library/indicator/range-intelligence-suite/) | needs_external | no: order-flow delta |  |  |  |
| L0423 | [Parabolic Phase](https://www.luxalgo.com/library/indicator/parabolic-phase/) | no_rule | no: no entry rule on the page |  |  |  |
| L0424 | [Impulse Leg](https://www.luxalgo.com/library/indicator/impulse-leg/) | no_rule | no: no entry rule on the page |  |  |  |
| L0425 | [Pivot High/Low Analysis & Forecast](https://www.luxalgo.com/library/indicator/pivot-high-low-analysis-forecast/) | no_rule | no: no entry rule on the page |  |  |  |
| L0426 | [Swing Structure Scanner](https://www.luxalgo.com/library/indicator/swing-structure-scanner/) | no_rule | no: no entry rule on the page |  |  |  |
| L0427 | [Range Average Retest Model](https://www.luxalgo.com/library/indicator/range-average-retest-model/) | rule | yes | yes |  | close back below a bullish swing area's average after a close above; close back above a bearish area's average; exit: ATR(200)-scaled TP / SL zones |
| L0428 | [Accumulation vs Distribution Ranges](https://www.luxalgo.com/library/indicator/accumulation-vs-distribution-ranges/) | rule | proxy: volume -> ATM option volume proxy | cap |  | range resolved up with an accumulation lean; down with a distribution lean |
| L0429 | [Internal Pivot Pattern](https://www.luxalgo.com/library/indicator/internal-pivot-pattern/) | rule | yes | cap |  | candles turn blue (latest intrabar pivot a low); turn orange (latest pivot a high) |
| L0430 | [Structure Invalidation](https://www.luxalgo.com/library/indicator/structure-invalidation/) | rule | yes | yes | S089 (near) | close above the protected swing high under a bearish thesis (invalidation flips bias up); close below the protected swing low under a bullish thesis; exit: the next invalidation (opposite flip); reclaim tag within 3 bars |
| L0431 | [Wave Consolidation](https://www.luxalgo.com/library/indicator/wave-consolidation/) | no_rule | no: profile-based consolidation zones; rejection / breakthrough reads with no stated trigger (volume profile optional) |  |  |  |
| L0432 | [Compression Into Level](https://www.luxalgo.com/library/indicator/compression-into-level/) | rule | yes | cap |  | Break: close through the level's outer edge after >= 3 shrinking swings into a level tested >= 2 times (or Reject the other way); mirror; exit: Reject target: the compression origin |
| L0433 | [Range Sentiment Profile](https://www.luxalgo.com/library/indicator/range-sentiment-profile/) | no_rule | no: profile of close-open variation per price row; no entry |  |  |  |
| L0434 | [Swing Magnitude Filters](https://www.luxalgo.com/library/indicator/swing-magnitude-filters/) | rule | yes | yes |  | a filtered swing low confirmed (price reverses 3 ATR up from the leg's low); a filtered swing high confirmed; exit: the next confirmed swing |
| L0435 | [Donchian Zig-Zag](https://www.luxalgo.com/library/indicator/donchian-zig-zag/) | rule | no: the page does not define the bounce-speed recursion of the line, so it cannot be rebuilt from the text |  |  | price crossing the line at bounce speed 1 (entry cue); mirror |
| L0436 | [Re-distribution](https://www.luxalgo.com/library/indicator/re-distribution/) | rule | proxy: index OHLC; the page's breakdown-volume evidence is dropped (no index volume) | yes |  | breakdown holds 3 closes below the range low after a qualifying decline; exit: acceptance above the range high invalidates |
| L0437 | [Price Simplification](https://www.luxalgo.com/library/indicator/price-simplification/) | no_rule | no: RDP simplification over a window (repaints); structure display with no entry |  |  |  |
| L0438 | [Williams Fractal](https://www.luxalgo.com/library/indicator/williams-fractal/) | rule | yes | yes |  | a break above the most recent up fractal; a break below the most recent down fractal; exit: trailing stop behind each fresh opposite fractal |
| L0439 | [Re-accumulation](https://www.luxalgo.com/library/indicator/re-accumulation/) | rule | proxy: index OHLC; the page's breakout-volume multiple is dropped (no index volume) | yes |  | breakout holds 3 closes above the range high after a qualifying advance; exit: closes held below support invalidate |
| L0440 | [Pivot Based Trailing Maxima & Minima](https://www.luxalgo.com/library/indicator/pivot-based-trailing-maxima-minima/) | no_rule | no: trailing maxima / minima reset at pivots: a trend read with no entry trigger |  |  |  |
| L0441 | [Fractal Nesting](https://www.luxalgo.com/library/indicator/fractal-nesting/) | rule | yes | yes |  | all three degrees in up legs (full bullish alignment alert); full bearish alignment; exit: alignment broken |
| L0442 | [ZigZag](https://www.luxalgo.com/library/indicator/zigzag/) | no_rule | no: plain zigzag; the page says it draws structure rather than entries |  |  |  |
| L0443 | [Corrective Leg](https://www.luxalgo.com/library/indicator/corrective-leg/) | rule | yes | cap |  | trend resumption: price retakes the retraced leg's extreme after a corrective leg; mirror; exit: invalidation at the retraced leg's origin |
| L0444 | [Bar Counting H1/H2](https://www.luxalgo.com/library/indicator/bar-counting-h1-h2/) | rule | yes | yes |  | H2: second attempt above a pullback bar's high in a bull leg with a rising EMA (buy stop one tick above the signal bar); L2 mirrored; exit: stop at the signal bar's other end (or the pullback extreme); target the prior extreme or an R multiple; max hold |
| L0445 | [MS Fib Quarters](https://www.luxalgo.com/library/indicator/ms-fib-quarters/) | rule | yes | cap |  | pullback into the 25-75% Fibonacci zone after a bullish BOS / CHoCH; mirror; exit: zone mitigation |
| L0446 | [Valid BOS Pullback](https://www.luxalgo.com/library/indicator/valid-bos-pullback/) | rule | yes | yes |  | after a close above a swing high, a retest of that level, then a new extreme (confirmed BOS); mirror; exit: a close back through the level by more than the tolerance invalidates |

## Indicators: Meta & Composition (28)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0830 | [Signals & Overlays](https://www.luxalgo.com/library/indicator/luxalgo-signals-overlays/) | rule | no: closed-source invite-only algorithm (Confirmation signals); not reproducible from the page |  |  | bullish Confirmation signal; bearish; exit: exit marks |
| L0831 | [Oscillator Matrix](https://www.luxalgo.com/library/indicator/luxalgo-oscillator-matrix/) | rule | no: closed-source invite-only oscillator (HyperWave, Smart Money Flow) |  |  | HyperWave turning point oversold; overbought |
| L0832 | [Line Break](https://www.luxalgo.com/library/indicator/line-break/) | rule | yes | yes |  | turnaround line up; turnaround down; exit: the next turnaround |
| L0833 | [HTF Candle Projections](https://www.luxalgo.com/library/indicator/htf-candle-projections/) | no_rule | no: HTF candle projection display |  |  |  |
| L0834 | [Arbitrage Detector](https://www.luxalgo.com/library/indicator/arbitrage-detector/) | needs_external | no: multi-exchange price spreads |  |  |  |
| L0835 | [Backtester (S&O)](https://www.luxalgo.com/library/indicator/luxalgo-backtester-s-o/) | duplicate | no: backtester of the closed-source Signals & Overlays signals |  |  | merged into L0830 |
| L0836 | [Backtester (PAC)](https://www.luxalgo.com/library/indicator/luxalgo-backtester-pac/) | rule | no: closed-source Price Action Concepts toolkit with user-chained conditions; no single default rule |  |  | e.g. bullish CHoCH + bearish FVG mitigation; mirror; exit: user conditions |
| L0837 | [Backtester (OSC)](https://www.luxalgo.com/library/indicator/luxalgo-backtester-osc/) | duplicate | no: backtester of the closed-source Oscillator Matrix |  |  | merged into L0831 |
| L0838 | [Renko Boxes](https://www.luxalgo.com/library/indicator/renko-boxes/) | rule | yes | yes | S050 (near) | reversal dot up; reversal dot down; exit: the next reversal |
| L0839 | [HTF Candle Dynamics](https://www.luxalgo.com/library/indicator/htf-candle-dynamics/) | no_rule | no: HTF candle with a volume profile (needs volume); context |  |  |  |
| L0840 | [Market Sentiment Technicals](https://www.luxalgo.com/library/indicator/market-sentiment-technicals/) | rule | no: the per-component normalisation and the meter's bullish / bearish thresholds are not given on the page |  |  | sentiment meter bullish; bearish |
| L0841 | [Indicator Configuration Forecasting](https://www.luxalgo.com/library/indicator/indicator-configuration-forecasting/) | no_rule | no: k-NN forecast bands, no entry |  |  |  |
| L0842 | [Market State Matrix](https://www.luxalgo.com/library/indicator/market-state-matrix/) | no_rule | no: radial state dashboard |  |  |  |
| L0843 | [Arbitrage Matrix](https://www.luxalgo.com/library/indicator/arbitrage-matrix/) | needs_external | no: multi-venue price matrix |  |  |  |
| L0844 | [Multi-Chart Widget](https://www.luxalgo.com/library/indicator/multi-chart-widget/) | no_rule | no: mini-chart widget |  |  |  |
| L0845 | [Alternative Bar Types](https://www.luxalgo.com/library/indicator/alternative-bar-types/) | no_rule | no: activity-driven synthetic bars (volume by default), no entry |  |  |  |
| L0846 | [EquiVolume](https://www.luxalgo.com/library/indicator/equivolume/) | no_rule | no: volume-width candles, no entry |  |  |  |
| L0847 | [Point & Figure](https://www.luxalgo.com/library/indicator/point-and-figure/) | rule | yes | yes |  | double-top breakout; double-bottom breakdown; exit: the opposite breakout |
| L0848 | [Volatility Regime Switches](https://www.luxalgo.com/library/indicator/volatility-regime-switches/) | no_rule | no: volatility regime gate; 'rather than giving entries' |  |  |  |
| L0849 | [Omni-Flow Consensus](https://www.luxalgo.com/library/indicator/omni-flow-consensus/) | rule | no: the Adaptive Spectral Filter, Signal Boost and injection persistence are not specified on the page and no defaults are given |  |  | flow injection above zero; below zero |
| L0850 | [Kagi](https://www.luxalgo.com/library/indicator/kagi/) | rule | yes | yes |  | yang flip; yin flip; exit: the opposite flip |
| L0851 | [Normalized Oscillators Spider Chart](https://www.luxalgo.com/library/indicator/normalized-oscillators-spider-chart/) | no_rule | no: oscillator spider chart; no directional rule |  |  |  |
| L0852 | [Custom Indices/baskets](https://www.luxalgo.com/library/indicator/custom-indices-baskets/) | needs_external | no: custom basket of other symbols |  |  |  |
| L0853 | [HTF-level Proximity Filters](https://www.luxalgo.com/library/indicator/htf-level-proximity-filters/) | no_rule | no: a location filter for other signals ('the gates never generate signals') |  |  |  |
| L0854 | [Christmas Toolkit](https://www.luxalgo.com/library/indicator/christmas-toolkit/) | rule | yes | yes |  | star's Last Switch to the bullish camp; to the bearish camp; exit: the opposite switch |
| L0855 | [Circular Barplot - Oscillators Sentiment](https://www.luxalgo.com/library/indicator/circular-barplot-oscillators-sentiment/) | no_rule | no: oscillator sentiment widget |  |  |  |
| L0856 | [Volume-adjusted Time](https://www.luxalgo.com/library/indicator/volume-adjusted-time/) | no_rule | no: volume-clock candles (needs volume); prints, not entries |  |  |  |
| L0857 | [Lead-lag Instrument Triggers](https://www.luxalgo.com/library/indicator/lead-lag-instrument-triggers/) | needs_external | no: a leader instrument (BTCUSDT by default) |  |  | chart breaks its 20-bar high inside the leader's armed window |

## Indicators: Momentum & Oscillators (99)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0122 | [Higher Timeframe Stochastic Buckets](https://www.luxalgo.com/library/indicator/higher-timeframe-stochastic-buckets/) | rule | proxy: the bucket's volume / delta labels need index volume; the entry itself is price-based | cap |  | an RSI triangle inside a higher-timeframe stochastic oversold bucket; the overbought mirror; exit: a close beyond the bucket |
| L0123 | [LTF Momentum Projection](https://www.luxalgo.com/library/indicator/ltf-momentum-projection/) | rule | proxy: lower-timeframe candles = the 1-minute index inside each bar | cap |  | a green momentum-shift triangle (thrust, exhaustion, confirming close) on the lower-timeframe projection; a red triangle |
| L0124 | [RSI Regime Filter](https://www.luxalgo.com/library/indicator/rsi-regime-filter/) | rule | yes | cap |  | a bullish RSI divergence at confirmed pivots while the regime method reads neutral; the bearish mirror |
| L0125 | [RSI Divergence: Out-of-Sample Optimizer](https://www.luxalgo.com/library/indicator/rsi-divergence-out-of-sample-optimizer/) | no_rule | no: a research dashboard that optimises the RSI period in-sample; its divergence rule is covered by L0130 |  |  |  |
| L0126 | [Ultimate RSI](https://www.luxalgo.com/library/indicator/ultimate-rsi/) | rule | yes | cap |  | Ultimate RSI crosses above the overbought level (robust uptrend, follow it); crosses below the oversold level |
| L0127 | [HTF Reversal Divergences](https://www.luxalgo.com/library/indicator/htf-reversal-divergences/) | rule | yes | cap |  | a higher-timeframe bullish engulfing / pin bar together with a regular bullish RSI divergence; the bearish mirror |
| L0128 | [Internal Candle Strength](https://www.luxalgo.com/library/indicator/internal-candle-strength/) | no_rule | no: an intrabar strength display (rows scored from a lower timeframe), no entry |  |  |  |
| L0129 | [RSI Failure Swing](https://www.luxalgo.com/library/indicator/rsi-failure-swing/) | rule | yes | yes |  | Bull FS: RSI swing low under 30, swing high (fail point), higher low above 30, then RSI breaks the fail point; Bear FS mirrored; exit: the opposite signal |
| L0130 | [Divergence Variants & Confirmation](https://www.luxalgo.com/library/indicator/divergence-variants-and-confirmation/) | rule | yes | yes | S053 (near) | a regular / hidden / exaggerated bullish RSI divergence at confirmed swings, confirmed by a structure break within 30 bars; the bearish mirror; exit: failed on a close beyond the second swing |
| L0131 | [Hidden Divergence](https://www.luxalgo.com/library/indicator/hidden-divergence/) | rule | yes | yes |  | Hidden Bull: a higher price low with a lower RSI low, after a higher high (structure filter); Hidden Bear mirrored; exit: a close beyond the anchoring swing (invalidation) |
| L0132 | [Pretty Good Oscillator](https://www.luxalgo.com/library/indicator/pretty-good-oscillator/) | rule | yes | yes |  | PGO crosses above +3; PGO crosses below -3; exit: zero cross back |
| L0133 | [RSI-2](https://www.luxalgo.com/library/indicator/rsi-2/) | rule | yes | yes | S054 (near) | RSI(2) below 10 with price above the 200-bar trend filter; RSI(2) above 90 below the filter; exit: first close back above (long) / below (short) the 5-bar exit average |
| L0134 | [Adaptive MACD](https://www.luxalgo.com/library/indicator/adaptive-macd/) | rule | yes | cap |  | MACD crosses above its signal / above zero (R-squared adaptive MACD); the mirror |
| L0135 | [Gator Oscillator](https://www.luxalgo.com/library/indicator/gator-oscillator/) | no_rule | no: unsigned Alligator spreads: phase reads with no direction |  |  |  |
| L0136 | [RSI Candlestick Oscillator](https://www.luxalgo.com/library/indicator/rsi-candlestick-oscillator/) | rule | yes | cap |  | an RSI-candle body clearing a level / a filtered bullish divergence at an extreme; the mirror |
| L0137 | [RSI Multi Length](https://www.luxalgo.com/library/indicator/rsi-multi-length/) | no_rule | no: a breadth display of many RSI lengths; context only |  |  |  |
| L0138 | [Wave Trend Oscillator](https://www.luxalgo.com/library/indicator/wave-trend-oscillator/) | rule | yes | yes |  | WT1 crosses above WT2 with both below -53; WT1 crosses below WT2 with both above +53; exit: the opposite signal |
| L0139 | [Traders Dynamic Index](https://www.luxalgo.com/library/indicator/traders-dynamic-index/) | rule | yes | yes |  | the RSI price line (SMA 2) crosses above the signal line (SMA 7); crosses below; exit: the opposite signal |
| L0140 | [MACD Based Price Forecasting](https://www.luxalgo.com/library/indicator/macd-based-price-forecasting/) | no_rule | no: a forecast cone built from post-signal prices; no entry |  |  |  |
| L0141 | [RSI of Other Sources](https://www.luxalgo.com/library/indicator/rsi-of-other-sources/) | needs_external | no: the default source is On-Balance Volume: index volume is not available |  |  | derived RSI crosses above 50 / out of oversold; the mirror |
| L0142 | [Volume-weighted MACD](https://www.luxalgo.com/library/indicator/volume-weighted-macd/) | rule | proxy: VWMA weights would come from the ATM option volume proxy | cap |  | the volume-weighted MACD crosses above its signal; crosses below |
| L0143 | [Impulse MACD](https://www.luxalgo.com/library/indicator/impulse-macd/) | rule | yes | yes |  | ignition: the impulse line's first print above zero; the first print below zero; exit: return to zero |
| L0144 | [MACD-V](https://www.luxalgo.com/library/indicator/macd-v/) | rule | yes | yes | S045 (near) | MACD-V crosses above its signal outside the +/-50 neutral zone; crosses below outside the zone; exit: the opposite signal |
| L0145 | [Adaptive Momentum Oscillator](https://www.luxalgo.com/library/indicator/adaptive-momentum-oscillator/) | rule | yes | cap |  | the signal line crosses above 0 (adaptive momentum oscillator); below 0 |
| L0146 | [Adaptive Bounds RSI](https://www.luxalgo.com/library/indicator/adaptive-bounds-rsi/) | rule | yes | cap |  | RSI crosses below the adaptive (k-means) lower bound; RSI crosses above the upper bound; exit: reset at the 50 midline |
| L0147 | [Momentum Cycle Sentry](https://www.luxalgo.com/library/indicator/momentum-cycle-sentry/) | no_rule | no: a momentum cloud display; its reads are descriptive |  |  |  |
| L0148 | [RSI Prediction by Range Segmentation](https://www.luxalgo.com/library/indicator/rsi-prediction-by-range-segmentation/) | no_rule | no: an RSI path forecast display; no entry |  |  |  |
| L0149 | [Center of Gravity](https://www.luxalgo.com/library/indicator/center-of-gravity/) | rule | yes | yes |  | COG crosses above its trigger (COG one bar back); crosses below; exit: the opposite signal |
| L0150 | [QQE Weighted Oscillator](https://www.luxalgo.com/library/indicator/qqe-weighted-oscillator/) | rule | yes | cap |  | the weighted QQE crosses its trailing stop upward; downward |
| L0151 | [5/35 Oscillator](https://www.luxalgo.com/library/indicator/5-35-oscillator/) | rule | yes | cap |  | the 5/35 oscillator crosses above zero; below zero |
| L0152 | [Inverse Fisher Transform](https://www.luxalgo.com/library/indicator/inverse-fisher-transform/) | rule | yes | yes |  | IFT crosses up through -0.5; IFT crosses down through +0.5; exit: the opposite signal |
| L0153 | [Schaff Trend Cycle](https://www.luxalgo.com/library/indicator/schaff-trend-cycle/) | rule | yes | yes |  | STC crosses up through 25; STC crosses down through 75; exit: the opposite signal |
| L0154 | [Momentum Terrain 3D](https://www.luxalgo.com/library/indicator/momentum-terrain-3d/) | no_rule | no: a 3D momentum surface display |  |  |  |
| L0155 | [Momentum Expansion vs Contraction](https://www.luxalgo.com/library/indicator/momentum-expansion-vs-contraction/) | no_rule | no: grades expansion / contraction; the page: 'neither read predicts on its own' |  |  |  |
| L0156 | [Zero-lag MACD](https://www.luxalgo.com/library/indicator/zero-lag-macd/) | rule | yes | cap |  | the zero-lag MACD crosses above its signal; crosses below |
| L0157 | [MACD](https://www.luxalgo.com/library/indicator/macd/) | rule | yes | yes | S045 (same) | MACD (12, 26, 9) crosses above the signal line; crosses below; exit: the opposite signal |
| L0158 | [Relative Momentum Index](https://www.luxalgo.com/library/indicator/relative-momentum-index/) | rule | yes | yes |  | RMI crosses back above 20; RMI crosses back below 80; exit: the opposite signal |
| L0159 | [Reflex/Trendflex](https://www.luxalgo.com/library/indicator/reflex-trendflex/) | rule | yes | yes |  | Reflex crosses above zero while Trendflex is positive; Reflex below zero while Trendflex negative; exit: the opposite signal |
| L0160 | [RSI Bands](https://www.luxalgo.com/library/indicator/rsi-bands/) | duplicate | no: the bands are RSI 14's levels solved into price |  |  | merged into L0178 |
| L0161 | [Constance Brown Studies](https://www.luxalgo.com/library/indicator/constance-brown-studies/) | rule | yes | cap |  | the Composite Index crosses its fast average (13), layered on a divergence with RSI; the mirror |
| L0162 | [Triangular Momentum Oscillator & Real Time Divergences](https://www.luxalgo.com/library/indicator/triangular-momentum-oscillator-real-time-divergences/) | rule | yes | cap |  | the triangular momentum oscillator rising / a real-time bullish divergence; the mirror |
| L0163 | [Intraday Momentum Index](https://www.luxalgo.com/library/indicator/intraday-momentum-index/) | rule | yes | yes |  | IMI crosses back above 30; IMI crosses back below 70; exit: the opposite signal |
| L0164 | [Cardwell Positive/negative Reversals](https://www.luxalgo.com/library/indicator/cardwell-positive-negative-reversals/) | rule | yes | yes |  | Positive Reversal: higher price low with a lower RSI low, both RSI lows mid-range, close above SMA 200; Negative Reversal mirrored; exit: Cardwell's price target |
| L0165 | [ROC-of-ROC](https://www.luxalgo.com/library/indicator/roc-of-roc/) | rule | yes | cap |  | ROC-of-ROC (acceleration) crosses above zero; below zero |
| L0166 | [Polarized Fractal Efficiency](https://www.luxalgo.com/library/indicator/polarized-fractal-efficiency/) | rule | yes | cap |  | PFE crosses beyond +50 (efficient uptrend; pullback entries); below -50 |
| L0167 | [Multi-Length Stochastic Average](https://www.luxalgo.com/library/indicator/multi-length-stochastic-average/) | rule | yes | cap |  | the multi-length stochastic crosses back above 20; back below 80 |
| L0168 | [Rainbow Adaptive RSI](https://www.luxalgo.com/library/indicator/rainbow-adaptive-rsi/) | rule | yes | cap |  | the rainbow adaptive RSI crosses its trigger line upward; downward |
| L0169 | [Rahul Mohindar Oscillator](https://www.luxalgo.com/library/indicator/rahul-mohindar-oscillator/) | rule | yes | yes |  | SwingTrd 2 crosses above SwingTrd 3 with RMO > 0; crosses below with RMO < 0; exit: SwingTrd 2 crossing back |
| L0170 | [Ergodic Oscillator](https://www.luxalgo.com/library/indicator/ergodic-oscillator/) | duplicate | no: the same 20 / 5 / 5 double-smoothed momentum as SMI Ergodic |  |  | merged into L0190 |
| L0171 | [Inertial RSI](https://www.luxalgo.com/library/indicator/inertial-rsi/) | rule | yes | cap |  | inertial RSI crosses above its signal line above 50 / exits 40; the mirror |
| L0172 | [Chaos Weighted RSI](https://www.luxalgo.com/library/indicator/chaos-weighted-rsi/) | rule | yes | cap |  | chaos-weighted RSI pivot divergence / above 50; the mirror |
| L0173 | [Cyber Cycle](https://www.luxalgo.com/library/indicator/cyber-cycle/) | rule | yes | yes |  | the Cyber Cycle crosses above its trigger (one bar back); crosses below; exit: the opposite signal |
| L0174 | [Stochastic Adaptive %D](https://www.luxalgo.com/library/indicator/stochastic-adaptive-d/) | no_rule | no: fill expansion / contraction reads; no stated entry |  |  |  |
| L0175 | [Accumulative Swing Index](https://www.luxalgo.com/library/indicator/accumulative-swing-index/) | rule | yes | yes |  | Confirmed Bullish Breakout: close above the prior swing high with the ASI above its own swing high; Confirmed Bearish Breakdown; exit: the opposite signal |
| L0176 | [Stochastic](https://www.luxalgo.com/library/indicator/stochastic/) | rule | yes | yes | S056 (same) | %K crosses above %D inside the oversold zone (<20); %K crosses below %D above 80; exit: the opposite signal |
| L0177 | [Oscillator Swing Failure](https://www.luxalgo.com/library/indicator/oscillator-swing-failure/) | duplicate | no: RSI swing failure (RSI 14, swing 3) = L0129 |  |  | merged into L0129 |
| L0178 | [Relative Strength Index](https://www.luxalgo.com/library/indicator/relative-strength-index/) | rule | yes | yes | S052 (near) | RSI(14) crosses back above 30; RSI crosses back below 70; exit: the opposite signal |
| L0179 | [OsMA](https://www.luxalgo.com/library/indicator/osma/) | duplicate | no: the OsMA zero cross is the MACD / signal cross at 12 / 26 / 9 |  | S045 (same) | merged into L0157 |
| L0180 | [Laguerre RSI](https://www.luxalgo.com/library/indicator/laguerre-rsi/) | rule | yes | yes |  | Laguerre RSI recovers up through 0.2; drops back below 0.8; exit: the opposite signal |
| L0181 | [Double Stochastic](https://www.luxalgo.com/library/indicator/double-stochastic/) | rule | yes | yes |  | the double stochastic turns up from a trough at or below 20; turns down from a crest at or above 80; exit: the opposite signal |
| L0182 | [Stochastic Pop](https://www.luxalgo.com/library/indicator/stochastic-pop/) | rule | yes | yes |  | %K crosses above 80 with ADX < 20 and price above the higher-timeframe EMA 20; %K crosses below 20 with ADX < 20 below the EMA; exit: %K hooks back through its threshold |
| L0183 | [Stochastic RSI](https://www.luxalgo.com/library/indicator/stochastic-rsi/) | rule | yes | yes | S055 (near) | %K crosses above %D from oversold (%D < 20); %K crosses below %D from overbought (%D > 80); exit: the opposite signal |
| L0184 | [Fisher Transform](https://www.luxalgo.com/library/indicator/fisher-transform/) | rule | yes | yes |  | Fisher crosses above its trigger from below -1.5; crosses below from above +1.5; exit: the opposite signal |
| L0185 | [Swing Index](https://www.luxalgo.com/library/indicator/swing-index/) | rule | yes | cap |  | Validated New High: a fresh 20-bar high with a strong swing index (> 50); the new-low mirror |
| L0186 | [Price Oscillator](https://www.luxalgo.com/library/indicator/price-oscillator/) | rule | yes | cap | S034 (near) | the price oscillator (EMA 12 - EMA 26) crosses above zero; below zero |
| L0187 | [Accelerator Oscillator](https://www.luxalgo.com/library/indicator/accelerator-oscillator/) | rule | yes | yes |  | AC: two rising columns above zero, or three below zero; the mirrored sell rules; exit: the opposite signal |
| L0188 | [Inertial Stochastic](https://www.luxalgo.com/library/indicator/inertial-stochastic/) | rule | yes | cap |  | inertial stochastic K/D cross above 50; below 50 |
| L0189 | [True Strength Index](https://www.luxalgo.com/library/indicator/true-strength-index/) | rule | yes | yes |  | TSI crosses above its signal while above zero; below its signal while below zero; exit: the opposite signal |
| L0190 | [SMI Ergodic](https://www.luxalgo.com/library/indicator/smi-ergodic/) | rule | yes | yes |  | SMI crosses above its signal (20, 5, 5); crosses below; exit: the opposite signal |
| L0191 | [Dynamic Momentum Index](https://www.luxalgo.com/library/indicator/dynamic-momentum-index/) | rule | yes | cap |  | the dynamic momentum index leaves 30 upward; leaves 70 downward |
| L0192 | [Balance of Power](https://www.luxalgo.com/library/indicator/balance-of-power/) | rule | yes | cap |  | smoothed BOP crosses above zero; below zero |
| L0193 | [Chande Forecast Oscillator](https://www.luxalgo.com/library/indicator/chande-forecast-oscillator/) | rule | yes | cap |  | CFO crosses above zero (close above its regression forecast); below zero |
| L0194 | [DSS Bressert](https://www.luxalgo.com/library/indicator/dss-bressert/) | rule | yes | yes |  | DSS hooks up from below 20; hooks down from above 80; exit: the opposite signal |
| L0195 | [Oscillator of Oscillator](https://www.luxalgo.com/library/indicator/oscillator-of-oscillator/) | duplicate | no: stochastic of RSI 14 / 14 / 3 / 3 = L0183 |  |  | merged into L0183 |
| L0196 | [Connors RSI](https://www.luxalgo.com/library/indicator/connors-rsi/) | rule | yes | yes |  | CRSI drops below 10; CRSI rises above 90; exit: crossing back out of the extreme band |
| L0197 | [Elder Impulse System](https://www.luxalgo.com/library/indicator/elder-impulse-system/) | rule | yes | cap |  | the bar turns green (EMA 13 and MACD histogram both rising); turns red; exit: green degrading to neutral |
| L0198 | [TRIX](https://www.luxalgo.com/library/indicator/trix/) | rule | yes | yes |  | TRIX crosses above its signal while above zero; below its signal while below zero; exit: the opposite signal |
| L0199 | [Elegant Oscillator](https://www.luxalgo.com/library/indicator/elegant-oscillator/) | rule | yes | cap |  | the elegant oscillator crosses above zero / fades from the rail; the mirror |
| L0200 | [Williams %R](https://www.luxalgo.com/library/indicator/williams-percent-r/) | rule | yes | yes | S057 (same) | %R crosses up through -80; %R crosses down through -20; exit: the opposite signal |
| L0201 | [PPO](https://www.luxalgo.com/library/indicator/ppo/) | duplicate | no: the PPO / signal cross at 12 / 26 / 9 is the MACD cross scaled by the slow EMA |  | S045 (same) | merged into L0157 |
| L0202 | [Elder Ray](https://www.luxalgo.com/library/indicator/elder-ray/) | rule | yes | yes |  | EMA 13 rising and Bear Power negative but rising; EMA falling and Bull Power positive but falling; exit: the opposite signal |
| L0203 | [Ultimate Oscillator](https://www.luxalgo.com/library/indicator/ultimate-oscillator/) | rule | yes | yes |  | bullish divergence from the oversold zone (first UO trough < 30), then UO clears the high between its troughs; the bearish mirror; exit: the opposite signal |
| L0204 | [Psychological Line](https://www.luxalgo.com/library/indicator/psychological-line/) | rule | yes | yes |  | PSY recovers up through 25; PSY steps back below 75; exit: the opposite signal |
| L0205 | [Firefly Oscillator](https://www.luxalgo.com/library/indicator/firefly-oscillator/) | rule | yes | cap |  | the firefly oscillator fades back up through 20 / crosses 50; the mirror |
| L0206 | [Awesome Oscillator](https://www.luxalgo.com/library/indicator/awesome-oscillator/) | rule | yes | yes |  | AO crosses above zero; AO crosses below zero; exit: the opposite signal |
| L0207 | [Embedded Readings](https://www.luxalgo.com/library/indicator/embedded-readings/) | no_rule | no: flags embedded extremes as trend strength; explicitly not an entry |  |  |  |
| L0208 | [Chande Momentum Oscillator](https://www.luxalgo.com/library/indicator/chande-momentum-oscillator/) | no_rule | no: OB / OS is 'context decides'; the zero line is a filter for other signals |  |  |  |
| L0209 | [Commodity Channel Index](https://www.luxalgo.com/library/indicator/commodity-channel-index/) | rule | yes | yes | S058 (same) | CCI crosses above +100 (Lambert: join the strength); CCI crosses below -100; exit: CCI back inside the level |
| L0210 | [Know Sure Thing](https://www.luxalgo.com/library/indicator/know-sure-thing/) | rule | yes | yes |  | KST crosses above its signal; crosses below; exit: the opposite signal |
| L0211 | [Coppock Curve](https://www.luxalgo.com/library/indicator/coppock-curve/) | rule | yes | cap |  | the Coppock curve turns up from below zero; turns down from above zero (not in the original) |
| L0212 | [Premier Stochastic](https://www.luxalgo.com/library/indicator/premier-stochastic/) | rule | yes | cap |  | premier stochastic crosses above +0.2; below -0.2; exit: exit from +/-0.9 |
| L0213 | [Qstick](https://www.luxalgo.com/library/indicator/qstick/) | rule | yes | cap |  | Qstick crosses above zero; below zero |
| L0214 | [Detrended Price Oscillator](https://www.luxalgo.com/library/indicator/detrended-price-oscillator/) | rule | yes | cap |  | DPO crosses above zero; below zero |
| L0215 | [Relative Vigor Index](https://www.luxalgo.com/library/indicator/relative-vigor-index/) | rule | yes | cap |  | RVGI crosses above its signal; crosses below |
| L0216 | [Rate of Change](https://www.luxalgo.com/library/indicator/rate-of-change/) | rule | yes | yes |  | ROC crosses above zero; ROC crosses below zero; exit: the opposite zero cross |
| L0217 | [Bill Williams Profitunity](https://www.luxalgo.com/library/indicator/bill-williams-profitunity/) | rule | yes | yes |  | close beyond a valid up fractal above the teeth, or the divergent bar's high (not in a red zone); mirror below the teeth (not in a green zone); exit: close beyond the teeth (or an opposite fractal break) |
| L0218 | [Centerline Regime](https://www.luxalgo.com/library/indicator/centerline-regime/) | rule | yes | yes |  | oscillator holds above the neutral band for the confirmation closes (bull regime flip); holds below it (bear flip); exit: opposite regime flip |
| L0219 | [Momentum Thrust](https://www.luxalgo.com/library/indicator/momentum-thrust/) | rule | proxy: volume expansion vote read from the ATM option volume proxy | yes |  | thrust closing above a quiet base on expanded range, near its high, RSI through 50, heavy volume; mirror below the base; exit: invalidation (base's other side) or the holding clock |
| L0220 | [Special K](https://www.luxalgo.com/library/indicator/special-k/) | rule | yes | yes |  | SK crosses above its 10-bar MA while above the 100/100 signal; mirror; exit: none stated |

## Indicators: Risk & Exits (13)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0817 | [Universal Signal Backtester](https://www.luxalgo.com/library/indicator/universal-signal-backtester/) | no_rule | no: a backtesting framework for any signal (its predefined crosses are standard MA crosses) |  |  |  |
| L0818 | [Elder SafeZone Stop](https://www.luxalgo.com/library/indicator/elder-safezone-stop/) | rule | yes | yes | S048 (near) | flip to long (Auto mode); flip to short; exit: stop hit |
| L0819 | [Volume Delta Trailing Stop](https://www.luxalgo.com/library/indicator/volume-delta-trailing-stop/) | needs_external | no: lower-timeframe volume delta |  |  |  |
| L0820 | [Targets For Overlay Indicators](https://www.luxalgo.com/library/indicator/targets-for-overlay-indicators/) | no_rule | no: targets for any overlay source; no source or entry of its own |  |  |  |
| L0821 | [Targets For Many Indicators](https://www.luxalgo.com/library/indicator/targets-for-many-indicators/) | no_rule | no: targets for a user-defined condition; no entry of its own |  |  |  |
| L0822 | [Sigmoid Transition Trailing Stop](https://www.luxalgo.com/library/indicator/sigmoid-transition-trailing-stop/) | rule | no: the page gives neither the base trail's update rule nor any default (ATR length / multiplier, sigmoid length / amplitude, minimum distance) |  |  | close through the stop flips up; flips down; exit: the stop |
| L0823 | [Market Structure Trailing Stop](https://www.luxalgo.com/library/indicator/market-structure-trailing-stop/) | rule | yes | yes | S089 (near) | bullish CHoCH (stop resets); bearish CHoCH; exit: trailing stop break |
| L0824 | [Stop Placement vs Liquidity Pools](https://www.luxalgo.com/library/indicator/stop-placement-vs-liquidity-pools/) | no_rule | no: stop-pocket map; sweep / break labels without a trade direction rule |  |  |  |
| L0825 | [Stop-and-reverse](https://www.luxalgo.com/library/indicator/stop-and-reverse/) | rule | yes | yes | S042 (near) | flip to long; flip to short; exit: the next flip |
| L0826 | [Neighboring Trailing Stop](https://www.luxalgo.com/library/indicator/neighboring-trailing-stop/) | rule | no: the k-NN distribution, percentile and smoothing have no defaults and the B / S escape test is not defined on the page |  |  | B label; S label; exit: the stop |
| L0827 | [Fibonacci Trailing Stop](https://www.luxalgo.com/library/indicator/fibonacci-trailing-stop/) | rule | yes | yes |  | a breach of the down-trend stop flips up; breach of the up-trend stop flips down; exit: the opposite breach |
| L0828 | [Risk Management Tool](https://www.luxalgo.com/library/indicator/risk-management-tool/) | no_rule | no: position sizing / risk tool |  |  |  |
| L0829 | [Statistical Trailing Stop](https://www.luxalgo.com/library/indicator/statistical-trailing-stop/) | rule | yes | yes | S048 (near) | flip up; flip down; exit: the opposite flip |

## Indicators: Smart Money Concepts / ICT (82)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0447 | [Short-Term Order Block Rejections](https://www.luxalgo.com/library/indicator/short-term-order-block-rejections/) | rule | yes | yes | S088 (near) | 'OB' rejection: a strong bullish candle out of the order block formed at a bullish CHoCH; mirror; exit: close beyond the block |
| L0448 | [AMD POC Trade Setup](https://www.luxalgo.com/library/indicator/amd-poc-trade-setup/) | rule | proxy: index OHLC; the volume-profile POC is replaced by a time-at-price (TPO) POC | yes |  | after a sweep below the accumulation range, a strong close above the POC; mirror; exit: stop at the sweep-side range boundary, target the opposite boundary |
| L0449 | [Displacement Sweep Reversal](https://www.luxalgo.com/library/indicator/displacement-sweep-reversal/) | rule | yes | yes |  | sweep of a swing low, displacement close through the last lower high, bullish FVG; pullback into the FVG; mirror; exit: entry window expiry |
| L0450 | [Ultimate AMD Indicator](https://www.luxalgo.com/library/indicator/ultimate-amd-indicator/) | rule | yes | cap |  | manipulation below an accumulation box, then price back into the box (distribution leg up); mirror |
| L0451 | [Sweeps & IFVGs](https://www.luxalgo.com/library/indicator/sweeps-ifvgs/) | rule | yes | cap |  | a wick sweep of a swing low, or a retest of a bullish IFVG; mirror |
| L0452 | [Significant Breakout Levels (FVG)](https://www.luxalgo.com/library/indicator/significant-breakout-levels-fvg/) | rule | yes | yes |  | close through a pivot resistance with a body >= k ATR and a bullish FVG; mirror |
| L0453 | [AMD FVG Trade Setup](https://www.luxalgo.com/library/indicator/amd-fvg-trade-setup/) | rule | yes | yes | S087 (near) | sweep below a narrow accumulation range, reversal back above it with a bullish FVG >= k ATR; mirror; exit: ATR stop and R:R target |
| L0454 | [FVG + Liquidity Sweep + CISD](https://www.luxalgo.com/library/indicator/fvg-liquidity-sweep-cisd/) | rule | yes | yes |  | inside a bullish HTF FVG: sweep of a recent low, close above the sweep candle's high (CISD), local bullish FVG; mirror |
| L0455 | [EQH/EQL FVG Breakouts](https://www.luxalgo.com/library/indicator/eqh-eql-fvg-breakouts/) | rule | yes | yes |  | close above an equal-highs zone with a strong body and a bullish FVG; mirror |
| L0456 | [CRT Sweep & Setup Highlighter](https://www.luxalgo.com/library/indicator/crt-sweep-setup-highlighter/) | rule | yes | yes | S085 (near) | sweep of the previous HTF low closing back inside, confirmed by a bullish FVG; mirror at the HTF high; exit: stop beyond the sweep, target the opposite HTF extreme |
| L0457 | [Session Sweep & iFVG RR](https://www.luxalgo.com/library/indicator/session-sweep-ifvg-rr/) | rule | no: the swept range is a London / New York / Tokyo / Sydney session: those sessions do not exist on NSE's single session |  |  | sweep of the session low back inside, then a trendline break; mirror; exit: iFVG or ATR stop, ATR target |
| L0458 | [PDH/L FVG (CRT)](https://www.luxalgo.com/library/indicator/pdh-l-fvg-crt/) | rule | proxy: the page body is empty; the rule is only implied by the title (PDH / PDL sweep then FVG) | cap | S087 (near) | sweep of the previous day's low then a bullish FVG (implied); mirror |
| L0459 | [Liquidity Sweeps](https://www.luxalgo.com/library/indicator/liquidity-sweeps/) | rule | yes | yes |  | a wick through a swing low that closes back above it; a wick through a swing high closing back below; exit: the sweep area acts as support / resistance |
| L0460 | [HTF CISD Projections](https://www.luxalgo.com/library/indicator/htf-cisd-projections/) | rule | yes | yes | S090 (near) | bullish CISD with price above the 1H and 4H EMAs; mirror; exit: close back through the setup range (CHoCH invalidation); projection targets |
| L0461 | [Order Block Detector](https://www.luxalgo.com/library/indicator/order-block-detector/) | needs_external | no: blocks are anchored on volume pivots; the index has no volume |  |  | return into a bullish volume-pivot order block; mirror; exit: mitigation |
| L0462 | [HTF Sweep Signals](https://www.luxalgo.com/library/indicator/htf-sweep-signals/) | rule | yes | yes | S091 (near) | HTF candle trades below the previous HTF low and closes above the previous HTF close; mirror |
| L0463 | [ICT Concepts](https://www.luxalgo.com/library/indicator/ict-concepts/) | rule | yes | cap | S089 (near) | MSS (bullish CHoCH); bearish MSS |
| L0464 | [Liquidity Structure & Order Flow](https://www.luxalgo.com/library/indicator/liquidity-structure-order-flow/) | needs_external | no: volume profile and per-bin delta flow |  |  | breaks beyond the value area; mirror |
| L0465 | [Liquidity Swings](https://www.luxalgo.com/library/indicator/liquidity-swings/) | no_rule | no: descriptive volume-labelled swing zones, 'descriptive by design' |  |  |  |
| L0466 | [Inversion Fair Value Gaps (IFVG)](https://www.luxalgo.com/library/indicator/inversion-fair-value-gaps-ifvg/) | rule | yes | yes |  | retest of a bullish inversion zone exiting through the top; retest of a bearish inversion zone rejected; exit: zone mitigation |
| L0467 | [Order Blocks & Breaker Blocks](https://www.luxalgo.com/library/indicator/order-blocks-breaker-blocks/) | rule | yes | yes | S088 (near) | return into a bullish order block (holds) / retest of a bearish breaker; mirror; exit: close beyond the zone |
| L0468 | [Buyside & Sellside Liquidity](https://www.luxalgo.com/library/indicator/buyside-sellside-liquidity/) | no_rule | no: states both a sweep-and-fade and a continuation read at the same levels; no single rule |  |  |  |
| L0469 | [EQH/EQL Liquidity Zones](https://www.luxalgo.com/library/indicator/eqh-eql-liquidity-zones/) | rule | yes | cap |  | sweep of an EQL zone followed by rejection; mirror at EQH |
| L0470 | [Rubber Band Liquidity Signals](https://www.luxalgo.com/library/indicator/rubber-band-liquidity-signals/) | rule | yes | yes |  | 'B' label: after an uptrend and a consolidation, a sweep below the box then a close above it; mirror |
| L0471 | [HTF PO3](https://www.luxalgo.com/library/indicator/htf-po3/) | no_rule | no: HTF candle projection with volume delta; display only |  |  |  |
| L0472 | [ICT Killzones Toolkit](https://www.luxalgo.com/library/indicator/ict-killzones-toolkit/) | no_rule | no: Asian / London / New York killzone windows of a 24-hour market; zone retests stated as a general practice |  |  |  |
| L0473 | [Pure Price Action Liquidity Sweeps](https://www.luxalgo.com/library/indicator/pure-price-action-liquidity-sweeps/) | rule | yes | cap |  | wick through an intermediate-term swing low snapping back; mirror |
| L0474 | [Session Sweeps](https://www.luxalgo.com/library/indicator/session-sweeps/) | rule | no: sweeps of Asian / London / New York session extremes: those sessions do not exist on NSE |  |  | sweep of a session low + bullish CHoCH, FVG entry; mirror |
| L0475 | [Fair Value Gap Absorption Indicator](https://www.luxalgo.com/library/indicator/fair-value-gap-absorption-indicator/) | no_rule | no: mitigation-percentage gauge of the latest gap; continuation is a 'working scenario', no trigger |  |  |  |
| L0476 | [Liquidity Levels](https://www.luxalgo.com/library/indicator/liquidity-levels/) | needs_external | no: levels from volume peaks; the index has no volume |  |  |  |
| L0477 | [3-Step Institutional Trap](https://www.luxalgo.com/library/indicator/3-step-institutional-trap/) | rule | yes | yes | S085 (near) | sweep of the recent low, close back above it, close above the trap bar's high; mirror |
| L0478 | [CISD Projections](https://www.luxalgo.com/library/indicator/cisd-projections/) | rule | yes | yes | S090 (near) | bullish CISD (close above the open of the bearish manipulation leg) at a 20-bar extreme; mirror; exit: CHoCH invalidation; 1 / 2 / 2.5 / 4 / 4.5 projections |
| L0479 | [SMT Divergences](https://www.luxalgo.com/library/indicator/smt-divergences/) | needs_external | no: compares swings with correlated tickers (ES, YM) |  |  |  |
| L0480 | [Fair Value Gap](https://www.luxalgo.com/library/indicator/fair-value-gap/) | rule | yes | yes | S086 (near) | return of price into a bullish FVG (zone of interest) before continuing; mirror; exit: close through the far edge deletes the gap |
| L0481 | [ICT Macros](https://www.luxalgo.com/library/indicator/ict-macros/) | no_rule | no: classifies New York / London clock macros (US / UK times outside NSE hours); no entry |  |  |  |
| L0482 | [Institutional Order Flow Strength Classifier](https://www.luxalgo.com/library/indicator/institutional-order-flow-strength-classifier/) | needs_external | no: zone score is 40% relative volume; the index has no volume |  |  |  |
| L0483 | [Pure Price Action ICT Tools](https://www.luxalgo.com/library/indicator/pure-price-action-ict-tools/) | rule | yes | cap | S089 (near) | MSS / BOS; mirror |
| L0484 | [Breaker Blocks with Signals](https://www.luxalgo.com/library/indicator/breaker-blocks-with-signals/) | rule | yes | yes |  | retest of a +BB breaker after a market structure shift; retest of a -BB; exit: close beyond the block's 50% line |
| L0485 | [Reclaimed Order Block](https://www.luxalgo.com/library/indicator/reclaimed-order-block/) | rule | yes | cap |  | reclaim of a bullish order block (rejection wick or displacement within 10 bars), structure filter; mirror; exit: retired after 3 uses or acceptance |
| L0486 | [ICT Silver Bullet](https://www.luxalgo.com/library/indicator/ict-silver-bullet/) | rule | no: New York clock windows (3-4, 10-11, 14-15 NY) fall outside NSE hours |  | S087 (near) | FVG tested inside the window; mirror |
| L0487 | [Market Maker Models](https://www.luxalgo.com/library/indicator/market-maker-models/) | rule | yes | cap |  | smart money reversal at the curve's low, return leg to the mapped zones; mirror; exit: re-delivery into the origin completes; a close back through the sweep extreme voids |
| L0488 | [FVG Channel](https://www.luxalgo.com/library/indicator/fvg-channel/) | rule | yes | cap |  | all bearish gaps mitigated and a bullish engulfing candle; mirror |
| L0489 | [ICT Killzones](https://www.luxalgo.com/library/indicator/ict-killzones/) | no_rule | no: forex killzone windows with Fibonacci levels of each window's range |  |  |  |
| L0490 | [ICT Unicorn Model](https://www.luxalgo.com/library/indicator/ict-unicorn-model/) | rule | yes | yes |  | bullish unicorn: LL then HH, FVG over the breaker, retest closing back out; mirror; exit: stop area, R:R target, optional trailing stop |
| L0491 | [Dynamic Order Blocks](https://www.luxalgo.com/library/indicator/dynamic-order-blocks/) | rule | yes | cap |  | return into the latest bullish order block / break above the bearish block; mirror |
| L0492 | [Trendline Liquidity](https://www.luxalgo.com/library/indicator/trendline-liquidity/) | rule | yes | cap |  | sweep of a rising support line's liquidity reclaimed (or a break of a falling line); mirror |
| L0493 | [Pure Price Action Order & Breaker Blocks](https://www.luxalgo.com/library/indicator/pure-price-action-order-breaker-blocks/) | rule | yes | cap | S088 (near) | order block / breaker retests; mirror |
| L0494 | [Imbalance Detector](https://www.luxalgo.com/library/indicator/imbalance-detector/) | no_rule | no: counts imbalances and their fill rate; no entry |  |  |  |
| L0495 | [FVG Instantaneous Mitigation Signals](https://www.luxalgo.com/library/indicator/fvg-instantaneous-mitigation-signals/) | rule | yes | yes |  | a bearish FVG mitigated on the next bar; a bullish FVG mitigated on the next bar; exit: ATR TP / SL areas and a trailing stop |
| L0496 | [Rejection Block](https://www.luxalgo.com/library/indicator/rejection-block/) | rule | yes | yes |  | first retest of a bullish rejection block; mirror; exit: body close beyond the wick's extreme |
| L0497 | [Breakaway Fair Value Gaps](https://www.luxalgo.com/library/indicator/breakaway-fair-value-gaps/) | no_rule | no: states a continuation read and a reversal read of the same gap, deciding by its own statistics; no single rule |  |  |  |
| L0498 | [ICT Implied Fair Value Gap (IFVG)](https://www.luxalgo.com/library/indicator/ict-implied-fair-value-gap-ifvg/) | rule | yes | yes |  | return into a bullish implied FVG (support); mirror |
| L0499 | [ICT NWOG/NDOG & EHPDA](https://www.luxalgo.com/library/indicator/ict-nwog-ndog-ehpda/) | no_rule | no: opening gaps and EHPDA as reference levels; reactions not specified |  |  |  |
| L0500 | [Seek & Destroy Profile](https://www.luxalgo.com/library/indicator/seek-and-destroy-profile/) | no_rule | no: classifies the day as seek & destroy (a stand-aside read); New York clock windows |  |  |  |
| L0501 | [Midnight Open Retracement](https://www.luxalgo.com/library/indicator/midnight-open-retracement/) | needs_external | no: anchored on the New York midnight open of a 24-hour futures session; NSE has no overnight session |  |  |  |
| L0502 | [FVG Sessions](https://www.luxalgo.com/library/indicator/fvg-sessions/) | rule | yes | cap | S086 (near) | reaction at the session's first FVG; mirror |
| L0503 | [Draw on Liquidity](https://www.luxalgo.com/library/indicator/draw-on-liquidity/) | no_rule | no: names the target pool; no entry |  |  |  |
| L0504 | [Dynamic Delta FVG](https://www.luxalgo.com/library/indicator/dynamic-delta-fvg/) | needs_external | no: lower-timeframe volume delta inside each gap |  |  |  |
| L0505 | [Quarterly Theory](https://www.luxalgo.com/library/indicator/quarterly-theory/) | needs_external | no: quarters clocked on New York time over a 24-hour day (18:00-18:00) |  |  |  |
| L0506 | [Balanced Price Range](https://www.luxalgo.com/library/indicator/balanced-price-range/) | rule | yes | yes |  | first retest of a bullish balanced price range; mirror; exit: violation through the far side |
| L0507 | [One-shot-one-kill](https://www.luxalgo.com/library/indicator/one-shot-one-kill/) | long_term | no: one weekly campaign held to a weekly draw, gated by New York killzones; no intraday form |  |  |  |
| L0508 | [Liquidity Voids (FVG)](https://www.luxalgo.com/library/indicator/liquidity-voids-fvg/) | no_rule | no: voids as magnets; the page says to treat fills as opportunities, not timed signals |  |  |  |
| L0509 | [Session & Weekly Profiles](https://www.luxalgo.com/library/indicator/session-and-weekly-profiles/) | needs_external | no: Asian / London / New York session templates of a 24-hour market |  |  |  |
| L0510 | [HTF Fair Value Gap](https://www.luxalgo.com/library/indicator/htf-fair-value-gap/) | no_rule | no: HTF gap shading as context; no entry |  |  |  |
| L0511 | [Low-resistance vs High-resistance Liquidity Runs](https://www.luxalgo.com/library/indicator/low-resistance-vs-high-resistance-liquidity-runs/) | no_rule | no: classifies the path to the next pool; no entry |  |  |  |
| L0512 | [FVG Price & Volume Graph](https://www.luxalgo.com/library/indicator/fvg-price-volume-graph/) | needs_external | no: volume inside each gap from intrabar data |  |  |  |
| L0513 | [FVG Trailing Stop](https://www.luxalgo.com/library/indicator/fvg-trailing-stop/) | rule | yes | yes |  | close above the smoothed bearish-gap average (trend up); close below the smoothed bullish-gap average; exit: the opposite flip |
| L0514 | [ICT Propulsion Block](https://www.luxalgo.com/library/indicator/ict-propulsion-block/) | rule | yes | cap |  | retest of a bullish propulsion block; mirror |
| L0515 | [Sweep Volume Index](https://www.luxalgo.com/library/indicator/sweep-volume-index/) | needs_external | no: intrabar volume beyond swept levels |  |  |  |
| L0516 | [Fair Value Gaps Mitigation Oscillator](https://www.luxalgo.com/library/indicator/fair-value-gaps-mitigation-oscillator/) | no_rule | no: oscillator of unfilled gap area; no stated trigger |  |  |  |
| L0517 | [Displacement](https://www.luxalgo.com/library/indicator/displacement/) | rule | yes | cap |  | a qualifying displacement leg up (through structure); mirror |
| L0518 | [Consequent Encroachment](https://www.luxalgo.com/library/indicator/consequent-encroachment/) | rule | yes | cap |  | reaction at a bullish gap's 50% line (CE tested); mirror; exit: CE breached (close through) |
| L0519 | [ICT Immediate Rebalance Toolkit](https://www.luxalgo.com/library/indicator/ict-immediate-rebalance-toolkit/) | duplicate | yes |  |  | merged into L0521 |
| L0520 | [FVG Positioning Average](https://www.luxalgo.com/library/indicator/fvg-positioning-average/) | no_rule | no: averages of gap initiation prices as dynamic support / resistance; no stated trigger |  |  |  |
| L0521 | [ICT Immediate Rebalance](https://www.luxalgo.com/library/indicator/ict-immediate-rebalance/) | rule | yes | cap |  | an immediate rebalance (expect two extension candles in its direction); mirror; exit: failed if the extensions do not come |
| L0522 | [CHoCH Sweep](https://www.luxalgo.com/library/indicator/choch-sweep/) | rule | yes | yes |  | after a bullish CHoCH, a sweep of its origin low closing back inside; mirror; exit: ATR or sweep-wick stop, ATR target |
| L0523 | [ICT Model 2022](https://www.luxalgo.com/library/indicator/model-2022/) | rule | yes | yes |  | raid of a sell-side pool, MSS with an FVG, retrace into the FVG; mirror; exit: stop beyond the raid, target the nearest opposing pool |
| L0524 | [Internal & External Range Liquidity](https://www.luxalgo.com/library/indicator/internal-vs-external-range-liquidity/) | rule | yes | cap |  | raid of the range low closing back inside, draw to the nearest internal gap; mirror |
| L0525 | [Mitigation Blocks](https://www.luxalgo.com/library/indicator/mitigation-block/) | rule | yes | yes |  | first return into a bullish mitigation block; first return into a bearish block; exit: stop beyond the block (or failed swing), 2R target |
| L0526 | [NQ/ES - Week Day Probability](https://www.luxalgo.com/library/indicator/nq-es-week-day-probability/) | no_rule | no: NQ / ES close-in-range statistics by weekday |  |  |  |
| L0527 | [Premium & Discount Dealing Range](https://www.luxalgo.com/library/indicator/premium-and-discount/) | rule | yes | yes |  | first trade into discount in a bullish dealing range; first trade into premium in a bearish range; exit: range flips on a CHoCH |
| L0528 | [Smart Money Reversal](https://www.luxalgo.com/library/indicator/smart-money-reversal/) | rule | yes | yes |  | sweep closed back, displacement CHoCH, retrace into the leg's FVG; mirror; exit: stop past the sweep, opposing pool target |

## Indicators: Statistics (46)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0689 | [Spline Quantile Regression Channel](https://www.luxalgo.com/library/indicator/spline-quantile-regression-channel/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0690 | [Precision Market Entropy Heatmap](https://www.luxalgo.com/library/indicator/precision-market-entropy-heatmap/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0691 | [Predictive Monte Carlo Engine](https://www.luxalgo.com/library/indicator/predictive-monte-carlo-engine/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0692 | [Consecutive Candle Streak Analysis](https://www.luxalgo.com/library/indicator/consecutive-candle-streak-analysis/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0693 | [Probability Grid](https://www.luxalgo.com/library/indicator/probability-grid/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0694 | [Change-Point Detection (CUSUM)](https://www.luxalgo.com/library/indicator/change-point-detection-cusum/) | rule | yes | yes |  | pressure crosses the threshold into a new bullish regime (trade fresh regimes directionally); a new bearish regime; exit: the opposite regime |
| L0695 | [Recursive Least Squares Forecast](https://www.luxalgo.com/library/indicator/recursive-least-squares-forecast/) | rule | yes | yes |  | BUY label: price crosses back inside the lower band; SELL label: back inside the upper band; exit: the RLS mean (profit objective) |
| L0696 | [Adaptive Harmonic Forecast](https://www.luxalgo.com/library/indicator/adaptive-harmonic-forecast/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0697 | [Correlated Sine Oscillator](https://www.luxalgo.com/library/indicator/correlated-sine-oscillator/) | rule | yes | yes |  | oscillator crosses above zero (bullish triangle); crosses below zero; exit: the opposite cross |
| L0698 | [Monte Carlo Expected Move Distribution](https://www.luxalgo.com/library/indicator/monte-carlo-expected-move-distribution/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0699 | [Kalman Filter](https://www.luxalgo.com/library/indicator/kalman-filter/) | rule | yes | yes |  | price crosses above the Kalman line; price crosses below it; exit: the opposite cross |
| L0700 | [Bitcoin Expectile Model](https://www.luxalgo.com/library/indicator/bitcoin-expectile-model/) | long_term | no: multi-year model for Bitcoin |  |  |  |
| L0701 | [Monte Carlo Mean Reversion Heatmap](https://www.luxalgo.com/library/indicator/monte-carlo-mean-reversion-heatmap/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0702 | [Rolling Segment](https://www.luxalgo.com/library/indicator/rolling-segment/) | rule | yes | cap |  | bullish triangle (ATR-confirmed reversal up); bearish triangle |
| L0703 | [Daily Polynomial Regressions](https://www.luxalgo.com/library/indicator/daily-polynomial-regressions/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0704 | [Sector Correlation Matrix](https://www.luxalgo.com/library/indicator/sector-correlation-matrix/) | needs_external | no: correlation with a benchmark symbol |  |  |  |
| L0705 | [Percentile Nearest Rank Using Arrays](https://www.luxalgo.com/library/indicator/percentile-nearest-rank-using-arrays/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0706 | [Variable Sine Wave Fit](https://www.luxalgo.com/library/indicator/variable-sine-wave-fit/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0707 | [Normalized Resonator](https://www.luxalgo.com/library/indicator/normalized-resonator/) | rule | yes | yes |  | oscillator crosses above its signal line while below oversold (bullish label); crosses below the signal while above overbought; exit: none stated |
| L0708 | [Extrapolated Previous Trend](https://www.luxalgo.com/library/indicator/extrapolated-previous-trend/) | rule | yes | cap |  | trade in the direction of the extrapolated previous interval's slope when persistence is high |
| L0709 | [3D Opportunity Cone](https://www.luxalgo.com/library/indicator/3d-opportunity-cone/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0710 | [Anchored Monte Carlo Shuffled Projection](https://www.luxalgo.com/library/indicator/anchored-monte-carlo-shuffled-projection/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0711 | [Correlation Clusters](https://www.luxalgo.com/library/indicator/correlation-clusters/) | needs_external | no: correlations of up to ten other tickers |  |  |  |
| L0712 | [Periodic Linear Regressions](https://www.luxalgo.com/library/indicator/periodic-linear-regressions/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0713 | [Polynomial Regression Extrapolation](https://www.luxalgo.com/library/indicator/polynomial-regression-extrapolation/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0714 | [Linear Regression Histogram](https://www.luxalgo.com/library/indicator/linear-regression-histogram/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0715 | [Monte Carlo Shuffled Projection](https://www.luxalgo.com/library/indicator/monte-carlo-shuffled-projection/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0716 | [Historical Correlation](https://www.luxalgo.com/library/indicator/historical-correlation/) | needs_external | no: ticker-pair correlations |  |  |  |
| L0717 | [Roofing Filter](https://www.luxalgo.com/library/indicator/roofing-filter/) | rule | yes | yes |  | roofed output crosses above zero; crosses below zero; exit: the opposite cross |
| L0718 | [Even-better Sinewave](https://www.luxalgo.com/library/indicator/even-better-sinewave/) | rule | yes | yes |  | wave crosses above zero (cycling market); wave crosses below zero; exit: the opposite cross |
| L0719 | [Hurst Exponent](https://www.luxalgo.com/library/indicator/hurst-exponent/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0720 | [Autocorrelation](https://www.luxalgo.com/library/indicator/autocorrelation/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0721 | [Wavelet Decomposition](https://www.luxalgo.com/library/indicator/wavelet-decomposition/) | rule | proxy: a rolling 256-bar wavelet pyramid with a revising edge; causal endpoint only | cap |  | price crosses above the denoised reconstruction / trend turns up; the mirror |
| L0722 | [Linear Regression Fan](https://www.luxalgo.com/library/indicator/linear-regression-fan/) | no_rule | no: manual anchors |  |  |  |
| L0723 | [Visible Range Mean Deviation Histogram](https://www.luxalgo.com/library/indicator/visible-range-mean-deviation-histogram/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0724 | [Maximum-entropy Spectrum](https://www.luxalgo.com/library/indicator/maximum-entropy-spectrum/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0725 | [Lead-lag Detection](https://www.luxalgo.com/library/indicator/lead-lag-detection/) | needs_external | no: cross-correlation with SP:SPX |  |  |  |
| L0726 | [Cointegration](https://www.luxalgo.com/library/indicator/cointegration/) | needs_external | no: a pairs spread against a second symbol |  |  | spread z-score below -2 while cointegrated; above +2; exit: z back to 0 |
| L0727 | [Cubic Bézier Curve Extrapolation](https://www.luxalgo.com/library/indicator/cubic-b-zier-curve-extrapolation/) | no_rule | no: manual anchors |  |  |  |
| L0728 | [Hilbert Transform](https://www.luxalgo.com/library/indicator/hilbert-transform/) | rule | yes | yes |  | lead line crosses above the sinewave (Cycle Turn Up); lead crosses below (Cycle Turn Down); exit: the opposite cross |
| L0729 | [ArcTan Oscillator](https://www.luxalgo.com/library/indicator/arctan-oscillator/) | rule | no: the page never says which normalised oscillator is squashed |  |  | oscillator above zero; below zero |
| L0730 | [Standard Deviation](https://www.luxalgo.com/library/indicator/standard-deviation/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0731 | [Distribution Moments](https://www.luxalgo.com/library/indicator/distribution-moments/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0732 | [Decycler](https://www.luxalgo.com/library/indicator/decycler/) | rule | yes | yes |  | oscillator crosses above zero (fast decycler overtakes the slow); crosses below zero; exit: the opposite cross |
| L0733 | [Correlation Coefficient](https://www.luxalgo.com/library/indicator/correlation-coefficient/) | needs_external | no: correlation with SP:SPX |  |  |  |
| L0734 | [ARIMA Forecasts](https://www.luxalgo.com/library/indicator/arima-forecasts/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |

## Indicators: Support/Resistance & Levels (47)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0642 | [Support & Resistance Pro Toolkit](https://www.luxalgo.com/library/indicator/support-resistance-pro-toolkit/) | rule | yes | cap |  | a confirmed break up through a zone plus its ATR buffer; down through a support zone; exit: none |
| L0643 | [Supply Demand Profiles](https://www.luxalgo.com/library/indicator/supply-demand-profiles/) | needs_external | no: volume profile / volume delta of a hand-picked range |  |  |  |
| L0644 | [Support and Resistance Levels with Breaks](https://www.luxalgo.com/library/indicator/support-and-resistance-levels-with-breaks/) | rule | proxy: index has no volume: the break's volume oscillator reads the ATM option volume (ctx.atmvol) | yes |  | close breaks above a pivot resistance with the volume oscillator above the threshold (bull break tag); close breaks below a pivot support with the volume filter; exit: none stated |
| L0645 | [Support and Resistance Signals MTF](https://www.luxalgo.com/library/indicator/support-and-resistance-signals-mtf/) | rule | yes | yes | S029 (near) | breakout above a swing zone, then a retest of the broken level that holds; breakdown below a swing zone, then a retest from below that holds; exit: none stated |
| L0646 | [Supply and Demand Visible Range](https://www.luxalgo.com/library/indicator/supply-and-demand-visible-range/) | no_rule | no: visible-range volume profile; needs volume |  |  |  |
| L0647 | [DTFX Algo Zones](https://www.luxalgo.com/library/indicator/dtfx-algo-zones/) | rule | yes | yes | S027 (near) | after a bullish structure shift, a pullback that holds a fib level of the shift's zone; after a bearish shift, a pullback that holds the zone's fib level; exit: a close through the zone cancels it |
| L0648 | [Supply and Demand Daily](https://www.luxalgo.com/library/indicator/supply-and-demand-daily/) | rule | proxy: prior-day volume zones; a time-at-price proxy would serve, and the zone's outer edge is the prior day's high / low | cap | S025 (near) | close climbs above the prior day's supply zone; close drops below the prior day's demand zone |
| L0649 | [Previous Highs & Lows](https://www.luxalgo.com/library/indicator/previous-highs-lows/) | rule | yes | yes | S025 (same) | clean break above the previous period's high; clean break below the previous period's low; exit: none stated (R220 S025 keeps its break-bar stop) |
| L0650 | [Rally Base Drop Signals](https://www.luxalgo.com/library/indicator/rally-base-drop-signals/) | rule | yes | yes |  | Drop-Base-Rally or Rally-Base-Rally confirmed (second candle of the new rally); Rally-Base-Drop or Drop-Base-Drop confirmed; exit: none stated |
| L0651 | [Gann Square of 9 Vibration Levels](https://www.luxalgo.com/library/indicator/gann-square-of-9-vibration-levels/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0652 | [Supply and Demand Anchored](https://www.luxalgo.com/library/indicator/supply-and-demand-anchored/) | no_rule | no: manual anchors; needs volume |  |  |  |
| L0653 | [Candle Body Support/Resistance](https://www.luxalgo.com/library/indicator/candle-body-support-resistance/) | rule | yes | yes |  | a wick pierces a support line (from a volatile bullish body) and the close holds above it; a wick pierces a resistance line and the close holds below; exit: a close through the level |
| L0654 | [Golden Pocket](https://www.luxalgo.com/library/indicator/golden-pocket/) | rule | yes | yes | S027 (near) | a wick into a bullish golden pocket (0.618-0.65) with the close back above it (rejection); the mirror in a bearish pocket; exit: a close through the 0.786 invalidation |
| L0655 | [Support & Resistance Zones Strength Classifier](https://www.luxalgo.com/library/indicator/support-resistance-zones-strength-classifier/) | rule | yes | cap |  | pullback or reversal at a tested support zone; the same at a resistance zone; exit: a close beyond the zone removes it |
| L0656 | [Support Resistance Classification](https://www.luxalgo.com/library/indicator/support-resistance-classification/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0657 | [Fibonacci Toolkit](https://www.luxalgo.com/library/indicator/fibonacci-toolkit/) | no_rule | no: manual anchors |  |  |  |
| L0658 | [Fibonacci Ranges (Real-Time)](https://www.luxalgo.com/library/indicator/fibonacci-ranges-real-time/) | rule | yes | yes |  | more than Break-count consecutive closes above the channel's upper break level (Break Up); the same below the lower break level (Break Down); exit: none stated |
| L0659 | [Fibonacci Confluence Toolkit](https://www.luxalgo.com/library/indicator/fibonacci-confluence-toolkit/) | rule | yes | cap |  | bullish CHoCH, then a bullish engulfing at a retracement level inside the area of interest; the bearish mirror |
| L0660 | [Fibonacci Grid](https://www.luxalgo.com/library/indicator/fibonacci-grid/) | no_rule | no: manual anchors |  |  |  |
| L0661 | [Fibonacci Pivots](https://www.luxalgo.com/library/indicator/fibonacci-pivots/) | rule | yes | yes | S023 (near) | close crosses above Fib R1 (0.382), leaving the R1-S1 rotation zone (cross alerts on every tier); close crosses below Fib S1; exit: none stated |
| L0662 | [Murrey Math Levels](https://www.luxalgo.com/library/indicator/murrey-math-levels/) | rule | yes | yes |  | close above the 4/8 line (bullish territory, alerted); close below the 4/8 line; exit: the opposite 4/8 cross |
| L0663 | [Pivot Points](https://www.luxalgo.com/library/indicator/pivot-points/) | duplicate | yes |  | S024 (near) | merged into L0673 |
| L0664 | [Predictive Channels](https://www.luxalgo.com/library/indicator/predictive-channels/) | rule | yes | cap |  | price above the estimated trend (green); price below it (red); exit: channel renewal |
| L0665 | [Round Numbers](https://www.luxalgo.com/library/indicator/round-numbers/) | rule | yes | yes | S030 (same) | close through a big figure upward (break alert); close through a figure downward; exit: R220 S030: a close back across the figure |
| L0666 | [Rally Base Drop SND Pivots](https://www.luxalgo.com/library/indicator/rally-base-drop-snd-pivots/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0667 | [Overnight & ETH Levels](https://www.luxalgo.com/library/indicator/overnight-and-eth-levels/) | needs_external | no: NSE indices have no overnight (ETH) session; would need GIFT Nifty |  |  | open / acceptance outside the overnight range |
| L0668 | [All Time High (ATH) Levels](https://www.luxalgo.com/library/indicator/all-time-high-ath-levels/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0669 | [Rolling Liquidity Clusters Channel](https://www.luxalgo.com/library/indicator/rolling-liquidity-clusters-channel/) | rule | yes | yes |  | decisive close above the previous bar's upper level (stop fading, hunt continuation); decisive close below the previous bar's lower level; exit: none stated |
| L0670 | [Central Pivot Range](https://www.luxalgo.com/library/indicator/central-pivot-range/) | rule | yes | yes | S019 (same) | close above TC (acceptance beyond the band, bullish lean); close below BC; exit: R220 S019: the CPR's other side |
| L0671 | [Monday Range](https://www.luxalgo.com/library/indicator/monday-range/) | rule | yes | yes |  | close through Monday's high (weekly range extension up); close through Monday's low; exit: failed break: back inside the frame |
| L0672 | [Camarilla](https://www.luxalgo.com/library/indicator/camarilla/) | rule | yes | yes | S021 (same) | push into L3 that closes back above (fade, open inside L3-H3); push into H3 that closes back below; exit: R220 S021: beyond L4 / H4 |
| L0673 | [Floor Pivots](https://www.luxalgo.com/library/indicator/floor-pivots/) | rule | yes | yes | S024 (near) | close crosses above P (long lean); close crosses below P; exit: the opposite P cross |
| L0674 | [Woodie Pivots](https://www.luxalgo.com/library/indicator/woodie-pivots/) | rule | yes | yes | S024 (near) | close crosses above the Woodie pivot (P = (H + L + 2C) / 4); close crosses below it; exit: the opposite P cross |
| L0675 | [Support Resistance Classification (VR)](https://www.luxalgo.com/library/indicator/support-resistance-classification-vr/) | duplicate | no: no entry rule on the page (a display / statistic / level map) |  |  | merged into L0656 |
| L0676 | [ATH/ATL Tracker](https://www.luxalgo.com/library/indicator/ath-atl-tracker/) | no_rule | no: no entry rule on the page (a display / statistic / level map) |  |  |  |
| L0677 | [Pivot Points Standard](https://www.luxalgo.com/library/indicator/pivot-points-standard/) | rule | yes | yes | S023 (same) | acceptance beyond R1 (a trending period); acceptance beyond S1; exit: R220 S023: back at P |
| L0678 | [DiNapoli Levels](https://www.luxalgo.com/library/indicator/dinapoli-levels/) | rule | yes | cap |  | first pullback into the F38 of a fresh thrust (single penetration, with the trend); the mirror |
| L0679 | [Birdies](https://www.luxalgo.com/library/indicator/birdies/) | rule | yes | cap |  | close through the active wing curve (plus an ATR buffer); the mirror |
| L0680 | [Fibonacci Progression with Breaks](https://www.luxalgo.com/library/indicator/fibonacci-progression-with-breaks/) | rule | yes | yes |  | B label: the central level re-based upward after the sequence of deviations; S label: re-based downward; exit: none stated |
| L0681 | [Tirone Levels](https://www.luxalgo.com/library/indicator/tirone-levels/) | rule | yes | yes |  | close crosses above the Center line; close crosses below it; exit: none stated |
| L0682 | [Level Freshness & Decay](https://www.luxalgo.com/library/indicator/level-freshness-and-decay/) | rule | yes | yes |  | first test of a fresh, zero-touch support level; first test of a fresh resistance; exit: 2 closes beyond the zone delete the level |
| L0683 | [Curve Position](https://www.luxalgo.com/library/indicator/curve-position/) | long_term | no: a full-history curve fit; no intraday form |  |  |  |
| L0684 | [52 Week High/Low](https://www.luxalgo.com/library/indicator/52-week-high-low/) | rule | yes | yes |  | close crosses above the 52-week high (New 52 Week High); close crosses below the 52-week low; exit: none stated |
| L0685 | [10am Open Key Levels](https://www.luxalgo.com/library/indicator/10am-open-key-levels/) | rule | proxy: US session times; rejection blocks are OHLC but the key levels need a mapping to India | cap |  | rejection block reclaim / reaction at the 10:00 ET open and session levels |
| L0686 | [Malaysian SnR](https://www.luxalgo.com/library/indicator/malaysian-snr/) | rule | yes | yes |  | first wick touch of a fresh support that holds, storyline bullish (target: next fresh level); first wick touch of a fresh resistance that holds, storyline bearish; exit: stop beyond the level (ATR buffer) |
| L0687 | [Period Opens](https://www.luxalgo.com/library/indicator/period-opens/) | rule | yes | yes | S026 (near) | Reclaim: a close through the daily open from below (with an ATR acceptance buffer); Lose: a close through it from above; exit: none stated |
| L0688 | [Role Reversal](https://www.luxalgo.com/library/indicator/role-reversal/) | rule | yes | yes | S029 (near) | Flip Held after an upside break (old resistance holds as support) / Failed Flip after a downside break; Flip Held after a downside break / Failed Flip after an upside break; exit: planned 2R trade (stop beyond the zone) |

## Indicators: Time, Sessions & Seasonality (38)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0754 | [Asia Sweep Reversals](https://www.luxalgo.com/library/indicator/asia-sweep-reversals/) | rule | proxy: the Asia range has no NSE counterpart: the previous session's high / low stands in | yes | S091 (near) | sweep of the Asia low, then a bullish CHoCH within N bars, with the trend filter; sweep of the Asia high, then a bearish CHoCH; exit: automatic TP / SL risk boxes (no stated rule) |
| L0755 | [8AM 1H Range & Breaks](https://www.luxalgo.com/library/indicator/8am-1h-range-breaks/) | rule | proxy: the 08:00-09:00 New York hour mapped to the NSE session's first hour | yes | S004 (near) | first bar trading above the hour's high; first bar trading below its low; exit: none (order blocks / IFVGs are zones to watch) |
| L0756 | [8am Road Map Zone](https://www.luxalgo.com/library/indicator/8am-road-map-zone/) | rule | proxy: NSE has no pre-market: the first 15 minutes stand for the 08:00-08:15 window | yes | S003 (near) | the bar at/after 09:30 closes above the range; closes below it; exit: none |
| L0757 | [Ultimate Opening Range Breakout](https://www.luxalgo.com/library/indicator/ultimate-opening-range-breakout/) | rule | yes | yes | S001 (near) | close above the opening range high (BULL BREAK); close below the low (BEAR BREAK); exit: ATR trailing stop |
| L0758 | [Sessions](https://www.luxalgo.com/library/indicator/sessions/) | no_rule | no: session boxes, trendlines and a dashboard; no entry rule |  |  |  |
| L0759 | [9:30 AM 15m Fib Breakout](https://www.luxalgo.com/library/indicator/9-30-am-15m-fib-breakout/) | rule | yes | yes | S006 (near) | qualified bullish opening 15-min candle, pullback to its 50% level; bearish mirror; exit: none stated; far end of the candle used as the invalidation |
| L0760 | [Opening Range with Breakouts & Targets](https://www.luxalgo.com/library/indicator/opening-range-with-breakouts-targets/) | rule | yes | yes | S001 (near) | bar close above the opening range high; close below the low; exit: range mean or opposite edge as stop; target ladder |
| L0761 | [Moon Phases Strategy](https://www.luxalgo.com/library/indicator/moon-phases-strategy/) | long_term | no: buys full moons / sells new moons and holds between phases (multi-day); the page advises higher timeframes |  |  | full moon; new moon; exit: opposite phase |
| L0762 | [Session Streaks](https://www.luxalgo.com/library/indicator/session-streaks/) | no_rule | no: streak statistics dashboard |  |  |  |
| L0763 | [Buy Sell Calendar](https://www.luxalgo.com/library/indicator/buy-sell-calendar/) | no_rule | no: calendar of graded days / months; no entry |  |  |  |
| L0764 | [Buyback Blackout Windows](https://www.luxalgo.com/library/indicator/buyback-blackout-windows/) | no_rule | no: corporate buyback windows, context only (never a standalone signal) |  |  |  |
| L0765 | [Volume by Time](https://www.luxalgo.com/library/indicator/volume-by-time/) | no_rule | no: volume-by-time baseline display, no entry rule |  |  |  |
| L0766 | [Peak Trading Activity Graphs](https://www.luxalgo.com/library/indicator/peak-trading-activity-graphs/) | no_rule | no: median volume / volatility graphs by period |  |  |  |
| L0767 | [DR/IDR Candles](https://www.luxalgo.com/library/indicator/dr-idr-candles/) | duplicate | yes |  | S004 (near) | merged into L0306 |
| L0768 | [Power Hour Breakout Signals](https://www.luxalgo.com/library/indicator/power-hour-breakout-signals/) | rule | proxy: the US power hour mapped to the NSE session's last hour (14:30-15:30); its break can only come the next session | yes |  | price breaks above the power-hour high; breaks below its low; exit: extensions as targets (not coded) |
| L0769 | [Session Levels Predictor](https://www.luxalgo.com/library/indicator/session-levels-predictor/) | no_rule | no: percentile-projected session levels for targets / stops; no entry |  |  |  |
| L0770 | [NFP Price Zones](https://www.luxalgo.com/library/indicator/nfp-price-zones/) | needs_external | no: US Non-Farm Payrolls calendar; the release falls after NSE hours |  |  | break of the projected expansion zone; mirror |
| L0771 | [High/Low Location Frequency](https://www.luxalgo.com/library/indicator/high-low-location-frequency/) | no_rule | no: statistics of where highs / lows print |  |  |  |
| L0772 | [Futures Roll Dates](https://www.luxalgo.com/library/indicator/futures-roll-dates/) | no_rule | no: futures roll calendar and contract volume / OI display |  |  |  |
| L0773 | [Day Of Week Price Distribution](https://www.luxalgo.com/library/indicator/day-of-week-price-distribution/) | no_rule | no: weekday box plots |  |  |  |
| L0774 | [Gap Rules Interaction](https://www.luxalgo.com/library/indicator/gap-rules-interaction/) | rule | yes | yes | S012 (near) | gap up beyond prior range accepted by the 30-min OR (continuation), or a rejected gap down (fade); mirror; exit: negation through the gapped-over level; fill at prior close |
| L0775 | [Astro Cycles](https://www.luxalgo.com/library/indicator/astro-cycles/) | no_rule | no: lunar calendar; the page says context, never a signal |  |  |  |
| L0776 | [RTH vs ETH](https://www.luxalgo.com/library/indicator/rth-vs-eth/) | needs_external | no: needs extended-hours trade (the overnight range); NSE index has none |  |  | RTH open above the ETH high; open below the ETH low |
| L0777 | [Periodic Activity Tracker](https://www.luxalgo.com/library/indicator/periodic-activity-tracker/) | needs_external | no: buy / sell volume per period |  |  | positive expanding delta; negative |
| L0778 | [Volume Forecasting](https://www.luxalgo.com/library/indicator/volume-forecasting/) | no_rule | no: volume forecast; 'never which direction' |  |  |  |
| L0779 | [Fixed Time Cycles](https://www.luxalgo.com/library/indicator/fixed-time-cycles/) | no_rule | no: time-cycle windows with no direction |  |  |  |
| L0780 | [Seasonality Chart](https://www.luxalgo.com/library/indicator/seasonality-chart/) | no_rule | no: seasonality statistics display |  |  |  |
| L0781 | [Seasonality Widget](https://www.luxalgo.com/library/indicator/seasonality-widget/) | no_rule | no: seasonality statistics display |  |  |  |
| L0782 | [Weekly Stacked Daily Changes](https://www.luxalgo.com/library/indicator/weekly-stacked-daily-changes/) | no_rule | no: seasonality statistics display |  |  |  |
| L0783 | [Market Performance by Yearly Seasons](https://www.luxalgo.com/library/indicator/market-performance-by-yearly-seasons/) | no_rule | no: seasonality statistics display |  |  |  |
| L0784 | [Turn-of-month Effects](https://www.luxalgo.com/library/indicator/turn-of-month-effects/) | long_term | no: calendar tilt held over the turn-of-month window (multi-day) |  |  | hold through the window |
| L0785 | [Asset-class Seasonality](https://www.luxalgo.com/library/indicator/asset-class-seasonality/) | long_term | no: annual / month-end seasonal windows; context, not a signal |  |  |  |
| L0786 | [Expiration Effects](https://www.luxalgo.com/library/indicator/expiration-effects/) | no_rule | no: US expiration calendar statistics |  |  |  |
| L0787 | [January Effect](https://www.luxalgo.com/library/indicator/january-effect/) | long_term | no: January effect / barometer, monthly-yearly |  |  |  |
| L0788 | [Long-horizon Calendar Cycles](https://www.luxalgo.com/library/indicator/long-horizon-calendar-cycles/) | no_rule | no: multi-year cycle tilt; 'never a standalone trigger' |  |  |  |
| L0789 | [ACD Method](https://www.luxalgo.com/library/indicator/acd-method/) | rule | yes | yes |  | A up held (or C up after a failed A down); A down held (or C down after a failed A up); exit: a failed A (back inside the OR) |
| L0790 | [NY Opens](https://www.luxalgo.com/library/indicator/ny-opens/) | rule | no: New York opens (midnight, 08:30, 09:30, 10:00) have no NSE counterpart beyond the open, and the page gives no default for the reaction size, acceptance bars, tolerance or how the EMA / VWAP trend filter combines |  |  | retest / accepted break of an open level with the trend; mirror; exit: ATR stop / target |
| L0791 | [Overnight vs Intraday Returns](https://www.luxalgo.com/library/indicator/overnight-vs-intraday-returns/) | no_rule | no: overnight vs intraday return split statistics |  |  |  |

## Indicators: Trend (121)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0001 | [No-Wick Retest Levels](https://www.luxalgo.com/library/indicator/no-wick-retest-levels/) | rule | yes | yes |  | price returns to an untapped no-wick (no lower wick) level while the 1-minute EMA trend is up; price returns to an untapped no-upper-wick level while the 1-minute EMA trend is down; exit: ATR take-profit and stop-loss boxes (ATR multiple) |
| L0002 | [SuperTrend AI (Clustering)](https://www.luxalgo.com/library/indicator/supertrend-ai-clustering/) | rule | yes | yes | S031 (near) | the final SuperTrend (factor from the best performance cluster) flips up; it flips down; exit: the opposite flip |
| L0003 | [Signal Forge](https://www.luxalgo.com/library/indicator/signal-forge/) | rule | yes | cap |  | all enabled filters agree bullish (Strict Mode orb); all agree bearish; exit: optional ATR TP / SL / trail |
| L0004 | [Volumetric Regression Heatmap](https://www.luxalgo.com/library/indicator/volumetric-regression-heatmap/) | rule | proxy: the fit is index-only but the heat bands need volume; signals repaint on refit | cap |  | close beyond the lower SD band while the channel is flat (oversold); close beyond the upper band (overbought) |
| L0005 | [KNN Supertrend Horizon](https://www.luxalgo.com/library/indicator/knn-supertrend-horizon/) | rule | proxy: kNN classifier on RSI / ATR features (past bars only) is codable; volume orbs are context | cap |  | the horizon vote flips bullish; flips bearish; exit: the opposite flip |
| L0006 | [Reversal Signals](https://www.luxalgo.com/library/indicator/reversal-signals/) | rule | yes | yes |  | a completed bullish momentum phase (9 closes below the close 4 bars back) followed by a bullish price flip (L label); the mirror (S label); exit: optional risk levels (not used) |
| L0007 | [Supertrend Parameter Sensitivity 3D](https://www.luxalgo.com/library/indicator/supertrend-parameter-sensitivity-3d/) | no_rule | no: a parameter-sensitivity surface and dashboard, no entry rule |  |  |  |
| L0008 | [Trendlines with Breaks](https://www.luxalgo.com/library/indicator/trendlines-with-breaks/) | rule | yes | yes | S082 (near) | close breaks above the pivot-anchored descending resistance trendline (break of the upper trendline); close breaks below the ascending support trendline; exit: the opposite break (the page: also usable as an exit trigger) |
| L0009 | [Trendline Breakout Navigator](https://www.luxalgo.com/library/indicator/trendline-breakout-navigator/) | rule | proxy: three self-optimising trendlines from swings; refit details not published | cap |  | background turns green (break above a bearish trendline or a new higher high); background turns red |
| L0010 | [Breakouts with Tests & Retests](https://www.luxalgo.com/library/indicator/breakouts-with-tests-retests/) | rule | yes | yes | S112 (near) | after a close up through a swing-high area (breakout), a bar opening inside it and closing above it (retest); after a close down through a swing-low area, a bar opening inside it and closing below it; exit: none stated |
| L0011 | [Trend Regularity Adaptive Moving Average](https://www.luxalgo.com/library/indicator/trend-regularity-adaptive-moving-average/) | rule | yes | yes |  | close crosses above TRAMA; close crosses below TRAMA; exit: the opposite cross |
| L0012 | [Ichimoku Theories](https://www.luxalgo.com/library/indicator/ichimoku-theories/) | no_rule | no: an analysis framework (time cycles, wave classes, price targets); no entry rule |  |  |  |
| L0013 | [SuperTrend Recovery](https://www.luxalgo.com/library/indicator/supertrend-recovery/) | rule | yes | yes | S031 (near) | BULL flip label; BEAR flip label; exit: the opposite flip |
| L0014 | [Evasive SuperTrend](https://www.luxalgo.com/library/indicator/evasive-supertrend/) | rule | yes | yes | S031 (near) | BULL flip label (confirmed flip); BEAR flip label; exit: the opposite flip |
| L0015 | [Trending Market Toolkit](https://www.luxalgo.com/library/indicator/trending-market-toolkit/) | rule | proxy: reversal areas and trend models from swings; trigger rules only loosely described | cap |  | trade from the reversal area of a bullish model; the mirror; exit: model stop and target |
| L0016 | [Gann HiLo Activator](https://www.luxalgo.com/library/indicator/gann-hilo-activator/) | rule | yes | yes |  | close above the previous bar's SMA(3) of highs (bullish flip); close below the previous bar's SMA(3) of lows; exit: the flip back (the close that flips the state) |
| L0017 | [Reversal Candlestick Structure](https://www.luxalgo.com/library/indicator/reversal-candlestick-structure/) | rule | yes | cap | S075 (near) | a bullish pattern highlighted by the stochastic reversal filter; a bearish pattern so highlighted |
| L0018 | [Trend Magic](https://www.luxalgo.com/library/indicator/trend-magic/) | rule | yes | yes |  | CCI(20, hlc3) crosses up through zero (bullish flip); CCI crosses below zero; exit: the opposite flip |
| L0019 | [Reversal Probability Zone & Levels](https://www.luxalgo.com/library/indicator/reversal-probability-zone-levels/) | no_rule | no: statistical reversal zones and percentile levels; context, no entry rule |  |  |  |
| L0020 | [Reversal Probability Rows](https://www.luxalgo.com/library/indicator/reversal-probability-rows/) | no_rule | no: a level map of reversal probabilities; no entry rule |  |  |  |
| L0021 | [Breakout Detector (Previous MTF High Low Levels)](https://www.luxalgo.com/library/indicator/breakout-detector-previous-mtf-high-low-levels/) | rule | yes | yes | S025 (near) | close above the previous higher-timeframe bar's high; close below its low; exit: TP / SL boxes sized W:L from a base (RCM, ATR 200 or last swing) |
| L0022 | [Trendlines with Breaks Oscillator](https://www.luxalgo.com/library/indicator/trendlines-with-breaks-oscillator/) | rule | yes | cap |  | oscillator crosses above its signal line; crosses below |
| L0023 | [Machine Learning Moving Average](https://www.luxalgo.com/library/indicator/machine-learning-moving-average/) | rule | yes | yes |  | turning point: close above the upper band while the average rises (colour flips to the uptrend); close below the lower band while it falls; exit: the opposite turning point |
| L0024 | [Polynomial Regression Band](https://www.luxalgo.com/library/indicator/polynomial-regression-band/) | rule | yes | yes |  | the causal end-point line turns up (slope turn); it turns down; exit: the opposite slope turn |
| L0025 | [SuperIchi](https://www.luxalgo.com/library/indicator/superichi/) | rule | yes | cap |  | read like classic Ichimoku (e.g. Tenkan over Kijun); the mirror |
| L0026 | [SuperTrend](https://www.luxalgo.com/library/indicator/supertrend/) | rule | yes | yes | S031 (same) | flip to an uptrend (close above the upper band); flip to a downtrend; exit: the opposite flip |
| L0027 | [Correlation Trend Indicator](https://www.luxalgo.com/library/indicator/correlation-trend-indicator/) | rule | yes | yes |  | CTI enters the bullish regime (crosses above +0.5); enters the bearish regime (< -0.5); exit: the regime ends (back inside +/- 0.5, 'return to neutral' alert) |
| L0028 | [ZLEMA](https://www.luxalgo.com/library/indicator/zlema/) | rule | yes | cap |  | slope flips up / close crosses above ZLEMA 21; the mirror |
| L0029 | [Moving Average Converging](https://www.luxalgo.com/library/indicator/moving-average-converging/) | rule | yes | cap |  | the fast MA crosses above the converging MA; crosses below |
| L0030 | [SuperTrend Oscillator](https://www.luxalgo.com/library/indicator/supertrend-oscillator/) | duplicate | yes |  | S031 (near) | merged into L0026 |
| L0031 | [Auto Trend Drawing](https://www.luxalgo.com/library/indicator/auto-trend-drawing/) | no_rule | no: a repainting retrospective spline of structure; the page says not a real-time trigger |  |  |  |
| L0032 | [MLMA](https://www.luxalgo.com/library/indicator/mlma/) | rule | yes | cap |  | close crosses above the fitted mean / slope turns up; the mirror |
| L0033 | [Signal Moving Average](https://www.luxalgo.com/library/indicator/signal-moving-average/) | rule | yes | cap |  | price crosses above the signal MA; crosses below |
| L0034 | [Luminance Breakout Engine](https://www.luxalgo.com/library/indicator/luminance-breakout-engine/) | rule | yes | cap |  | bullish Glow zone breach; bearish Glow zone breach |
| L0035 | [SuperTrend Polyfactor Oscillator](https://www.luxalgo.com/library/indicator/supertrend-polyfactor-oscillator/) | rule | yes | cap |  | consensus line turns blue (bullish); turns orange |
| L0036 | [AI SuperTrend Clustering Oscillator](https://www.luxalgo.com/library/indicator/ai-supertrend-clustering-oscillator/) | rule | yes | cap |  | consensus output crosses above zero; crosses below zero |
| L0037 | [Chandelier Exit Oscillator](https://www.luxalgo.com/library/indicator/chandelier-exit-oscillator/) | no_rule | no: a chandelier-stop oscillator for exits; no entry rule |  |  |  |
| L0038 | [MA of MA](https://www.luxalgo.com/library/indicator/ma-of-ma/) | rule | yes | yes | S034 (near) | the first EMA(20) crosses above the EMA of itself (turn detector); crosses below; exit: the opposite cross |
| L0039 | [NRTR](https://www.luxalgo.com/library/indicator/nrtr/) | rule | yes | yes |  | the NRTR reverses up (close crosses above the line in force); reverses down; exit: the opposite reversal |
| L0040 | [Donchian Trend Rules](https://www.luxalgo.com/library/indicator/donchian-trend-rules/) | rule | yes | yes | S047 (same) | close above the prior 20-bar high; close below the prior 20-bar low; exit: a close beyond the prior 10-bar opposite extreme; direct reversal on an opposite entry |
| L0041 | [Supertrend Channels](https://www.luxalgo.com/library/indicator/supertrend-channels/) | no_rule | no: channel extremities and middle line as S/R; no entry rule stated |  |  |  |
| L0042 | [Trendlines Oscillator](https://www.luxalgo.com/library/indicator/trendlines-oscillator/) | rule | yes | cap |  | green line crosses above red (signal-line cross dot); red crosses above green |
| L0043 | [Chebyshev Filters](https://www.luxalgo.com/library/indicator/chebyshev-filters/) | rule | yes | cap |  | slope turns up / close crosses above the Chebyshev filter; the mirror |
| L0044 | [Probabilistic Breakout Forecaster](https://www.luxalgo.com/library/indicator/probabilistic-breakout-forecaster/) | no_rule | no: breakout probabilities as a filter; no entry rule |  |  |  |
| L0045 | [Sequencer](https://www.luxalgo.com/library/indicator/sequencer/) | rule | yes | yes |  | a completed bullish Lead-Up (blue); a completed bearish Lead-Up (orange); exit: none stated (completion levels are references) |
| L0046 | [Moving Averages Proximity Oscillator](https://www.luxalgo.com/library/indicator/moving-averages-proximity-oscillator/) | no_rule | no: trend strength and proximity reads; no entry rule |  |  |  |
| L0047 | [Laguerre Filter](https://www.luxalgo.com/library/indicator/laguerre-filter/) | rule | yes | cap |  | close crosses above the Laguerre filter; crosses below |
| L0048 | [Candle Breakout Oscillator](https://www.luxalgo.com/library/indicator/candle-breakout-oscillator/) | rule | yes | cap |  | bullish plot crosses above bearish; bearish crosses above bullish |
| L0049 | [Continuation](https://www.luxalgo.com/library/indicator/continuation/) | rule | yes | yes | S084 (near) | price clears the up-impulse extreme after a valid pause (continuation triangle); the mirror in a downtrend; exit: stop at the pause extreme (dotted stop level); a close through the prior swing resets |
| L0050 | [Golden Cross](https://www.luxalgo.com/library/indicator/golden-cross/) | rule | yes | yes | S035 (near) | SMA 50 crosses above SMA 200 (golden cross); none (bullish event only); exit: invalidation mark: the fast MA closes back under the slow |
| L0051 | [HyperTrend](https://www.luxalgo.com/library/indicator/hypertrend/) | rule | yes | cap |  | average slopes up / channel average break up; the mirror |
| L0052 | [Volume-adjusted MA](https://www.luxalgo.com/library/indicator/volume-adjusted-ma/) | rule | proxy: Arms' volume increments need volume: ATM option volume proxy | cap |  | close crosses above the VAMA; crosses below |
| L0053 | [HTF Candle Consistency](https://www.luxalgo.com/library/indicator/htf-candle-consistency/) | no_rule | no: a higher-timeframe colour vote used as a filter; no entry event |  |  |  |
| L0054 | [Power Hour Trendlines](https://www.luxalgo.com/library/indicator/power-hour-trendlines/) | no_rule | no: power-hour regression lines as S/R and a slope filter; no entry rule |  |  |  |
| L0055 | [Elliptic Filter](https://www.luxalgo.com/library/indicator/elliptic-filter/) | rule | yes | cap |  | filter turns up / close crosses above it; the mirror |
| L0056 | [Gann Box](https://www.luxalgo.com/library/indicator/gann-box/) | rule | yes | cap |  | close above the box top (edge break); close below the box bottom |
| L0057 | [JMA](https://www.luxalgo.com/library/indicator/jma/) | rule | yes | yes |  | JMA slope turns up; JMA slope turns down; exit: the opposite slope turn |
| L0058 | [Gaussian Filter](https://www.luxalgo.com/library/indicator/gaussian-filter/) | rule | yes | cap |  | slope turns up / close crosses above the Gaussian filter; the mirror |
| L0059 | [Machine Learning Trendlines Cluster](https://www.luxalgo.com/library/indicator/machine-learning-trendlines-cluster/) | no_rule | no: clustered regression trendlines for structure; no entry rule |  |  |  |
| L0060 | [Andrews' Pitchfork](https://www.luxalgo.com/library/indicator/andrews-pitchfork/) | rule | yes | cap |  | close breaks outside the fork upward (survives its retest); the mirror; exit: median line as objective |
| L0061 | [Expanded Cloud](https://www.luxalgo.com/library/indicator/expanded-cloud/) | rule | yes | cap |  | a dot marks a new uptrend phase (cloud below price); the mirror; exit: cloud flip |
| L0062 | [Swiss Army Knife Filter](https://www.luxalgo.com/library/indicator/swiss-army-knife-filter/) | rule | yes | cap |  | close crosses above the filter (Gaussian type); crosses below |
| L0063 | [Ehlers SuperSmoother](https://www.luxalgo.com/library/indicator/ehlers-supersmoother/) | rule | yes | cap |  | slope turns up / close crosses above the SuperSmoother; the mirror |
| L0064 | [T3](https://www.luxalgo.com/library/indicator/t3/) | rule | yes | cap |  | T3 slope flips up / close crosses above; the mirror |
| L0065 | [Ehlers Instantaneous Trendline](https://www.luxalgo.com/library/indicator/ehlers-instantaneous-trendline/) | rule | yes | yes |  | trigger crosses above the trendline; trigger crosses below; exit: the opposite cross |
| L0066 | [Hull Butterfly Oscillator](https://www.luxalgo.com/library/indicator/hull-butterfly-oscillator/) | rule | yes | cap |  | oscillator turns above zero (green dot below the lower level as exhaustion); the mirror |
| L0067 | [D-Shape Breakout Signals](https://www.luxalgo.com/library/indicator/d-shape-breakout-signals/) | rule | yes | cap |  | green dot: price breaks above the D-shape arc; red dot: breaks below; exit: trailing stop at the broken shape's midline |
| L0068 | [Rainbow MA Stack](https://www.luxalgo.com/library/indicator/rainbow-ma-stack/) | rule | yes | yes |  | close above the whole band (all 10 lines); close below the whole band; exit: the opposite close through the band |
| L0069 | [MA Sabres](https://www.luxalgo.com/library/indicator/ma-sabres/) | rule | yes | cap |  | a new bullish sabre after a sustained MA run flips up; the mirror; exit: a cross back through the blade |
| L0070 | [MAMA/FAMA](https://www.luxalgo.com/library/indicator/mama-fama/) | rule | yes | yes |  | MAMA crosses above FAMA; MAMA crosses below FAMA; exit: the opposite cross |
| L0071 | [Average Directional Index](https://www.luxalgo.com/library/indicator/average-directional-index/) | rule | yes | yes | S043 (near) | +DI crosses above -DI while the ADX rises; -DI crosses above +DI while the ADX rises; exit: the opposite DI cross |
| L0072 | [Death Cross](https://www.luxalgo.com/library/indicator/death-cross/) | rule | yes | yes | S035 (near) | none (bearish event only); SMA 50 crosses below SMA 200 (death cross); exit: recovery mark: the fast MA closes back above the slow |
| L0073 | [FRAMA](https://www.luxalgo.com/library/indicator/frama/) | rule | yes | cap |  | regime turns bullish / hl2 crosses above FRAMA; the mirror |
| L0074 | [Williams Alligator](https://www.luxalgo.com/library/indicator/williams-alligator/) | rule | yes | yes |  | Lips (SMMA 5 of hl2) cross above Teeth (SMMA 8); Lips cross below Teeth; exit: the opposite Lips / Teeth cross |
| L0075 | [Rolling Trendline](https://www.luxalgo.com/library/indicator/rolling-trendline/) | rule | yes | cap |  | pullback into a rising projection; rally into a falling projection; exit: beyond the outer band |
| L0076 | [VIDYA](https://www.luxalgo.com/library/indicator/vidya/) | rule | yes | cap |  | close crosses above VIDYA / breakout from flat; the mirror |
| L0077 | [Anchored Powered KAMA](https://www.luxalgo.com/library/indicator/anchored-powered-kama/) | rule | yes | cap |  | pullback to a sloped KAMA in its direction; the mirror |
| L0078 | [Whittaker Envelope](https://www.luxalgo.com/library/indicator/whittaker-envelope/) | no_rule | no: a repainting research envelope; the page says not for live signals |  |  |  |
| L0079 | [Elastic Volume-weighted MA](https://www.luxalgo.com/library/indicator/elastic-volume-weighted-ma/) | rule | proxy: eVWMA needs volume: ATM option volume proxy | cap |  | close crosses above the eVWMA; crosses below |
| L0080 | [Range Breakout Signals (Intrabar)](https://www.luxalgo.com/library/indicator/range-breakout-signals-intrabar/) | rule | yes | yes | S068 (near) | price crosses above a ranging candle's high (Trend Following mode); price crosses below its low; exit: none stated |
| L0081 | [Gann Fan & Angles](https://www.luxalgo.com/library/indicator/gann-fan-and-angles/) | rule | yes | cap |  | close crosses above the 1x1 line; crosses below |
| L0082 | [Coral Trend](https://www.luxalgo.com/library/indicator/coral-trend/) | rule | yes | yes |  | the Coral line's colour flips to rising; flips to falling; exit: the opposite flip |
| L0083 | [Parallel Pivot Lines](https://www.luxalgo.com/library/indicator/parallel-pivot-lines/) | no_rule | no: a drawing tool of parallel pivot lines; no entry rule |  |  |  |
| L0084 | [Parabolic SAR Oscillator](https://www.luxalgo.com/library/indicator/parabolic-sar-oscillator/) | rule | yes | cap | S042 (near) | oscillator crosses below zero toward -100 (bullish polarity); crosses above zero |
| L0085 | [SMA Directional Matrix](https://www.luxalgo.com/library/indicator/sma-directional-matrix/) | no_rule | no: a panel of SMA directions; no entry rule |  |  |  |
| L0086 | [Chandelier Exit](https://www.luxalgo.com/library/indicator/chandelier-exit/) | no_rule | no: an exit stop only (the page: entries come from elsewhere) |  | S048 (near) |  |
| L0087 | [Directional Matrix](https://www.luxalgo.com/library/indicator/directional-matrix/) | no_rule | no: a dashboard of MA directions; no entry rule |  |  |  |
| L0088 | [Halftrend](https://www.luxalgo.com/library/indicator/halftrend/) | rule | yes | yes |  | bullish flip arrow; bearish flip arrow; exit: the opposite flip |
| L0089 | [Machine Learning Regression Trend](https://www.luxalgo.com/library/indicator/machine-learning-regression-trend/) | no_rule | no: a robust regression channel as S/R; no entry rule |  |  |  |
| L0090 | [Harmonic MA](https://www.luxalgo.com/library/indicator/harmonic-ma/) | rule | yes | cap |  | slope turns up / close crosses above the harmonic MA; the mirror |
| L0091 | [Trend Intensity Index](https://www.luxalgo.com/library/indicator/trend-intensity-index/) | rule | yes | cap |  | TII crosses above 80 (established uptrend) / midline cross; below 20 / midline |
| L0092 | [GMMA / MA Ribbon](https://www.luxalgo.com/library/indicator/gmma-ma-ribbon/) | rule | yes | yes |  | short-group average crosses above the long-group average (Bullish Ribbon Cross); crosses below; exit: the opposite ribbon cross |
| L0093 | [Moving Average](https://www.luxalgo.com/library/indicator/moving-average/) | rule | yes | yes |  | close crosses above MA 1 (SMA 20); close crosses below MA 1; exit: the opposite cross |
| L0094 | [Chande Kroll Stop](https://www.luxalgo.com/library/indicator/chande-kroll-stop/) | rule | yes | yes |  | price closes above both stop lines; price closes below both lines; exit: close under Stop Long (long exit) / over Stop Short (short exit) |
| L0095 | [Speed Resistance Lines](https://www.luxalgo.com/library/indicator/speed-resistance-lines/) | rule | yes | cap |  | a speedline holds / role-reversal retest; cascade breaks |
| L0096 | [Trend-quality Composites](https://www.luxalgo.com/library/indicator/trend-quality-composites/) | no_rule | no: a trend-quality score used as a gate; no entry rule |  |  |  |
| L0097 | [Ultimate Smoother](https://www.luxalgo.com/library/indicator/ultimate-smoother/) | rule | yes | cap |  | slope turns up / close crosses above the Ultimate Smoother; the mirror |
| L0098 | [Random Walk Index](https://www.luxalgo.com/library/indicator/random-walk-index/) | rule | yes | yes |  | RWI High above 1 and above RWI Low (Uptrend Confirmed); the mirror; exit: the confirmed state ends (Random Walk regime) |
| L0099 | [Parabolic SAR](https://www.luxalgo.com/library/indicator/parabolic-sar/) | rule | yes | yes | S042 (near) | bullish flip (SAR moves under price); bearish flip; exit: the opposite flip |
| L0100 | [Bessel Filter](https://www.luxalgo.com/library/indicator/bessel-filter/) | rule | yes | cap |  | slope turns up / close crosses above the Bessel filter; the mirror |
| L0101 | [Forward-Backward Exponential Oscillator](https://www.luxalgo.com/library/indicator/forward-backward-exponential-oscillator/) | rule | yes | cap |  | Forward-Backward line crosses above the Backward line; crosses below |
| L0102 | [Displaced MA](https://www.luxalgo.com/library/indicator/displaced-ma/) | rule | yes | yes |  | close crosses above the displaced SMA 7 (displaced 5); close crosses below; exit: the opposite cross |
| L0103 | [Linear Regression](https://www.luxalgo.com/library/indicator/linear-regression/) | rule | yes | cap |  | regression slope crosses above zero / price above the curve; the mirror |
| L0104 | [R-squared Trend Fit](https://www.luxalgo.com/library/indicator/r-squared-trend-fit/) | rule | yes | yes |  | significant fit with a rising slope (Clean Uptrend Qualified); significant fit with a falling slope; exit: the gate is lost (reading below the critical value) |
| L0105 | [Adjustable MA & Alternating Extremities](https://www.luxalgo.com/library/indicator/adjustable-ma-alternating-extremities/) | rule | yes | cap |  | lower extremity tag (range rebound); upper extremity tag |
| L0106 | [Butterworth Filter](https://www.luxalgo.com/library/indicator/butterworth-filter/) | rule | yes | cap |  | slope turns up / close crosses above the Butterworth filter; the mirror |
| L0107 | [UHL Adaptive MA](https://www.luxalgo.com/library/indicator/uhl-adaptive-ma/) | rule | yes | yes |  | the trend-step line crosses above the corrected MA; crosses below; exit: the opposite cross |
| L0108 | [RMA](https://www.luxalgo.com/library/indicator/rma/) | rule | yes | cap |  | slope turns up / close crosses above the RMA 14; the mirror |
| L0109 | [Sine-weighted MA](https://www.luxalgo.com/library/indicator/sine-weighted-ma/) | rule | yes | cap |  | the sine-weighted MA (20) turns up (slope color flips bullish), or price crosses above it; the mirror |
| L0110 | [Vortex Indicator](https://www.luxalgo.com/library/indicator/vortex-indicator/) | rule | yes | yes |  | VI+ crosses above VI- (len 14); VI+ crosses below VI-; exit: the opposite signal |
| L0111 | [Windowed FIR Smoothing](https://www.luxalgo.com/library/indicator/windowed-fir-smoothing/) | rule | yes | cap |  | the Hann-windowed FIR average (21) turns up, or price crosses above it; the mirror |
| L0112 | [Aroon](https://www.luxalgo.com/library/indicator/aroon/) | rule | yes | cap |  | Aroon Up crosses above Aroon Down (14); Aroon Down crosses above Aroon Up |
| L0113 | [Vertical Horizontal Filter](https://www.luxalgo.com/library/indicator/vertical-horizontal-filter/) | no_rule | no: direction-blind trend / range regime (the page: pair it with a directional tool) |  |  |  |
| L0114 | [SWMA](https://www.luxalgo.com/library/indicator/swma/) | rule | yes | cap |  | the symmetric 1-2-2-1 WMA (4) turns up; it turns down |
| L0115 | [Standard Error Bands](https://www.luxalgo.com/library/indicator/standard-error-bands/) | rule | yes | cap |  | pullback to the regression basis in an up-sloping trend, or a close beyond a band reverting; the mirror |
| L0116 | [MA Envelope](https://www.luxalgo.com/library/indicator/ma-envelope/) | rule | yes | cap |  | a lower-band tag (2.5% under SMA 20) with a flat basis (fade), or a pullback to a rising basis; the mirror |
| L0117 | [9:29 ET Fair Price Reversal](https://www.luxalgo.com/library/indicator/9-29-et-fair-price-reversal/) | rule | proxy: built for NQ at the US open; on NIFTY / SENSEX the session's first minute would stand in for the 9:29 candle | cap |  | after an ATR-multiple excursion below the 9:29 ET candle body, a market-structure shift (close above the pivot of a lower-high structure) back toward the body; the mirror above the body |
| L0118 | [Climactic Moves](https://www.luxalgo.com/library/indicator/climactic-moves/) | rule | proxy: volume legs need the ATM option volume proxy | cap |  | after a capitulation (vertical decline on expanding range and heavy volume), an exhaustion tell then a weak retest on lower volume; the blow-off mirror; exit: the continuation case voids it |
| L0119 | [Gann Method](https://www.luxalgo.com/library/indicator/gann-method/) | rule | yes | cap | S089 (near) | the Gann swing trend turns up (a close above the last swing high of the mechanical swing chart); it turns down (a close below the last swing low); exit: the swing chart's stop levels |
| L0120 | [Savitzky-Golay Filter](https://www.luxalgo.com/library/indicator/savitzky-golay-filter/) | rule | yes | cap |  | the real-time Savitzky-Golay fit's slope turns positive (above a minimum ATR slope); the slope turns negative (only with Long & Short; the default is Long Only); exit: the next down-turn |
| L0121 | [Weinstein Stage Analysis](https://www.luxalgo.com/library/indicator/weinstein-stage-analysis/) | long_term | no: a 30-week moving average; position trading |  |  | Stage 2 breakout above a Stage 1 base and the 30-week MA; Stage 4 breakdown; exit: trailed pivot stops |

## Indicators: Volatility (59)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0221 | [Average Daily Range](https://www.luxalgo.com/library/indicator/average-daily-range/) | no_rule | no: levels for fades, breaks or targets; no mechanical entry |  |  |  |
| L0222 | [Predictive Ranges](https://www.luxalgo.com/library/indicator/predictive-ranges/) | rule | yes | yes |  | price escapes the range upward (new levels print higher); escapes downward; exit: opposite range break |
| L0223 | [Hot Zone Radar](https://www.luxalgo.com/library/indicator/hot-zone-radar/) | no_rule | no: volume heatmap status display |  |  |  |
| L0224 | [Volatility Contraction Pattern](https://www.luxalgo.com/library/indicator/volatility-contraction-pattern/) | long_term | no: Minervini base on daily bars (200 SMA, 52-week range qualifiers) |  |  |  |
| L0225 | [NR4 & NR7 with Breakouts](https://www.luxalgo.com/library/indicator/nr4-nr7-with-breakouts/) | rule | yes | yes |  | close above the NR4 / NR7 box; close below it; exit: none (reset at the range mean) |
| L0226 | [Volatility Signature Plot](https://www.luxalgo.com/library/indicator/volatility-signature-plot/) | no_rule | no: sampling diagnostic |  |  |  |
| L0227 | [The Range Indicator](https://www.luxalgo.com/library/indicator/the-range-indicator/) | no_rule | no: churn / efficiency regime, no direction |  |  |  |
| L0228 | [Waddah Attar Explosion](https://www.luxalgo.com/library/indicator/waddah-attar-explosion/) | rule | yes | yes |  | green column above the explosion line and dead zone; red column above both; exit: column back below the line |
| L0229 | [TTM Squeeze](https://www.luxalgo.com/library/indicator/ttm-squeeze/) | rule | yes | yes | S065 (near) | squeeze fires with a positive momentum histogram; fires with a negative one; exit: histogram fading toward zero |
| L0230 | [Jump Detection](https://www.luxalgo.com/library/indicator/jump-detection/) | no_rule | no: jump flags for risk, no direction |  |  |  |
| L0231 | [Fibonacci Bollinger Bands](https://www.luxalgo.com/library/indicator/fibonacci-bollinger-bands/) | rule | yes | yes |  | close crosses above the 200-bar basis; close crosses below it; exit: opposite basis cross |
| L0232 | [Double Bollinger Zones](https://www.luxalgo.com/library/indicator/double-bollinger-zones/) | rule | yes | yes |  | 2nd consecutive close above the upper 1-SD band (uptrend qualified); mirror below the lower band; exit: zone lost: a close back inside the inner band |
| L0233 | [Proximal Range Filter](https://www.luxalgo.com/library/indicator/proximal-range-filter/) | rule | yes | yes |  | regime flips green; regime flips red; exit: opposite flip |
| L0234 | [ATR-based Stop Distance](https://www.luxalgo.com/library/indicator/atr-based-stop-distance/) | no_rule | no: stop-placement gauge |  |  |  |
| L0235 | [Bollinger Squeeze](https://www.luxalgo.com/library/indicator/bollinger-squeeze/) | rule | yes | yes | S059 (near) | close above the squeeze box with bands expanding; close below it with bands expanding; exit: none stated |
| L0236 | [Squeeze Index](https://www.luxalgo.com/library/indicator/squeeze-index/) | no_rule | no: compression gauge; direction left to the break |  |  |  |
| L0237 | [ATR Exceedance Probability Model](https://www.luxalgo.com/library/indicator/atr-exceedance-probability-model/) | no_rule | no: volatility statistics |  |  |  |
| L0238 | [Bollinger Bands Breakout Oscillator](https://www.luxalgo.com/library/indicator/bollinger-bands-breakout-oscillator/) | rule | yes | yes |  | bullish area overtakes the bearish one; bearish overtakes bullish; exit: opposite cross |
| L0239 | [ATR Expansion/contraction](https://www.luxalgo.com/library/indicator/atr-expansion-contraction/) | no_rule | no: volatility regime, no direction |  |  |  |
| L0240 | [Donchian MA Bands](https://www.luxalgo.com/library/indicator/donchian-ma-bands/) | rule | yes | yes |  | first close above the outermost band since the last down breakout; mirror below; exit: opposite dot |
| L0241 | [Choppiness Index](https://www.luxalgo.com/library/indicator/choppiness-index/) | no_rule | no: trend / range regime filter |  |  |  |
| L0242 | [Volatility of Volatility](https://www.luxalgo.com/library/indicator/volatility-of-volatility/) | no_rule | no: volatility of volatility |  |  |  |
| L0243 | [Squeeze Release Direction](https://www.luxalgo.com/library/indicator/squeeze-release-direction/) | rule | proxy: volume vote from the ATM option volume proxy; daily EMA50 from previous days' closes | yes | S065 (near) | squeeze fire with net votes >= +2 (Moderate / Strong bullish); net votes <= -2; exit: none stated |
| L0244 | [%B](https://www.luxalgo.com/library/indicator/percent-b/) | rule | yes | yes | S061 (near) | %B crosses back above 0 (threshold exit); %B crosses back below 1; exit: none stated |
| L0245 | [Bollinger Bands](https://www.luxalgo.com/library/indicator/bollinger-bands/) | no_rule | no: page: a band touch is not an instruction; direction from elsewhere |  |  |  |
| L0246 | [Garman-Klass–Yang-Zhang Hybrid](https://www.luxalgo.com/library/indicator/garman-klass-yang-zhang-hybrid/) | no_rule | no: volatility estimator |  |  |  |
| L0247 | [GARCH-family Clustering](https://www.luxalgo.com/library/indicator/garch-family-clustering/) | no_rule | no: volatility model |  |  |  |
| L0248 | [Kase Studies](https://www.luxalgo.com/library/indicator/kase-studies/) | rule | yes | yes |  | Peak Oscillator crosses above zero; crosses below zero; exit: opposite zero cross (DevStops not used) |
| L0249 | [Yang-Zhang Estimator](https://www.luxalgo.com/library/indicator/yang-zhang-estimator/) | no_rule | no: volatility estimator |  |  |  |
| L0250 | [Bollinger Band Tag Reversion](https://www.luxalgo.com/library/indicator/bollinger-band-tag-reversion/) | rule | yes | yes | S061 (near) | lower-band tag, then a close back inside within 5 bars, range filter on, no expansion veto; upper-band mirror; exit: target the basis; stop the tag extreme -/+ 0.5 ATR |
| L0251 | [Garman-Klass Estimator](https://www.luxalgo.com/library/indicator/garman-klass-estimator/) | no_rule | no: volatility estimator |  |  |  |
| L0252 | [Average True Range](https://www.luxalgo.com/library/indicator/average-true-range/) | no_rule | no: volatility measure |  |  |  |
| L0253 | [BandWidth](https://www.luxalgo.com/library/indicator/bandwidth/) | no_rule | no: non-directional width |  |  |  |
| L0254 | [Acceleration Bands](https://www.luxalgo.com/library/indicator/acceleration-bands/) | rule | yes | yes |  | 2nd consecutive close above the upper band; 2nd consecutive close below the lower band; exit: first close back inside |
| L0255 | [EWMA Volatility](https://www.luxalgo.com/library/indicator/ewma-volatility/) | no_rule | no: volatility estimator |  |  |  |
| L0256 | [Donchian Width](https://www.luxalgo.com/library/indicator/donchian-width/) | rule | yes | yes | S047 (near) | width rising while the close takes out the upper channel; width rising, close takes out the lower channel; exit: none stated |
| L0257 | [Band Walk](https://www.luxalgo.com/library/indicator/band-walk/) | rule | yes | yes | S062 (near) | 3 closes at / above the upper band within 5 bars, midline rising (walk confirmed); lower-band mirror; exit: walk ends: close across the midline or 5 closes off the band |
| L0258 | [Volatility Cones](https://www.luxalgo.com/library/indicator/volatility-cones/) | no_rule | no: volatility context |  |  |  |
| L0259 | [Donchian Channels](https://www.luxalgo.com/library/indicator/donchian-channels/) | rule | yes | yes | S047 (near) | close above the prior bar's upper band (20-bar high); close below the lower band; exit: far band as trailing exit |
| L0260 | [Keltner Channels](https://www.luxalgo.com/library/indicator/keltner-channels/) | no_rule | no: readings (trend pullbacks, fades) without a stated entry |  |  |  |
| L0261 | [Damiani Volatmeter](https://www.luxalgo.com/library/indicator/damiani-volatmeter/) | no_rule | no: trade / no-trade filter, no direction |  |  |  |
| L0262 | [Standard-deviation Channel Width](https://www.luxalgo.com/library/indicator/standard-deviation-channel-width/) | no_rule | no: width gauge |  |  |  |
| L0263 | [Projection Bands](https://www.luxalgo.com/library/indicator/projection-bands/) | rule | yes | yes |  | projection oscillator crosses above its 3-bar signal; crosses below; exit: opposite cross |
| L0264 | [Relative Volatility Index](https://www.luxalgo.com/library/indicator/relative-volatility-index/) | rule | yes | yes |  | RVI crosses above 50; RVI crosses below 50; exit: opposite cross |
| L0265 | [Volatility Ratio](https://www.luxalgo.com/library/indicator/volatility-ratio/) | no_rule | no: size of bars only |  |  |  |
| L0266 | [Volatility Switch](https://www.luxalgo.com/library/indicator/volatility-switch/) | no_rule | no: regime label |  |  |  |
| L0267 | [Ulcer Index](https://www.luxalgo.com/library/indicator/ulcer-index/) | no_rule | no: drawdown meter |  |  |  |
| L0268 | [Rogers-Satchell Estimator](https://www.luxalgo.com/library/indicator/rogers-satchell-estimator/) | no_rule | no: volatility estimator |  |  |  |
| L0269 | [STARC Bands](https://www.luxalgo.com/library/indicator/starc-bands/) | rule | yes | yes |  | single tag of the lower band closing back inside; single tag of the upper band closing back inside; exit: centreline cross |
| L0270 | [SVE Bands](https://www.luxalgo.com/library/indicator/sve-bands/) | rule | yes | yes |  | close back inside above the lower band; close back inside below the upper band; exit: centreline |
| L0271 | [Gap-volatility Relation](https://www.luxalgo.com/library/indicator/gap-volatility-relation/) | no_rule | no: daily gap statistics |  |  |  |
| L0272 | [Chaikin Volatility](https://www.luxalgo.com/library/indicator/chaikin-volatility/) | no_rule | no: range expansion gauge |  |  |  |
| L0273 | [Parkinson Estimator](https://www.luxalgo.com/library/indicator/parkinson-estimator/) | no_rule | no: volatility estimator |  |  |  |
| L0274 | [Mass Index](https://www.luxalgo.com/library/indicator/mass-index/) | no_rule | no: reversal bulge without a direction |  |  |  |
| L0275 | [Volatility Estimators](https://www.luxalgo.com/library/indicator/volatility-estimators/) | no_rule | no: volatility estimators |  |  |  |
| L0276 | [Historical Volatility](https://www.luxalgo.com/library/indicator/historical-volatility/) | no_rule | no: volatility measure |  |  |  |
| L0277 | [Volatility Breakout](https://www.luxalgo.com/library/indicator/volatility-breakout/) | rule | yes | yes | S066 (same) | price trades k x prior range above the session open; k x below it; exit: stop / period close |
| L0278 | [Volatility Regime Classification](https://www.luxalgo.com/library/indicator/volatility-regime-classification/) | no_rule | no: regime classes, sizing |  |  |  |
| L0279 | [Williams VIX Fix](https://www.luxalgo.com/library/indicator/williams-vix-fix/) | rule | yes | yes |  | spike, then an unwind bar holding the spike low and closing above the prior high; none (long only); exit: stop at the spike low |

## Indicators: Volume & Order Flow (106)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0280 | [Value Area Reversion Signals](https://www.luxalgo.com/library/indicator/value-area-reversion-signals/) | rule | proxy: value area from a time-at-price profile; volume from the ATM option volume proxy | yes |  | drop below VAL, then a bullish engulfing bar back inside on expanding volume; break above VAH, then a bearish engulfing bar back inside; exit: none stated |
| L0281 | [Structure Volume Profile Setups](https://www.luxalgo.com/library/indicator/structure-volume-profile/) | rule | proxy: leg profile POC from time at price (no index volume) | yes |  | bullish CHoCH after >= 2 bearish BOS, then a pullback to the leg's POC; mirror; exit: target the value-area edge, stop POC -/+ ATR multiple |
| L0282 | [Volume Footprint](https://www.luxalgo.com/library/indicator/volume-footprint/) | no_rule | no: per-candle footprint display (tick volume) |  |  |  |
| L0283 | [Volume Delta Candles](https://www.luxalgo.com/library/indicator/volume-delta-candles/) | no_rule | no: delta-coloured candles, no entry |  |  |  |
| L0284 | [Liquidity Delta Profiler](https://www.luxalgo.com/library/indicator/liquidity-delta-profiler/) | needs_external | no: sweep reversals judged by volume delta inside zones |  |  |  |
| L0285 | [Order Flow VWAP Deviation](https://www.luxalgo.com/library/indicator/order-flow-vwap-deviation/) | needs_external | no: stop-run circles need volume surges / order flow; VWAP-band readings vague |  |  |  |
| L0286 | [Volumetric Order Flow Structure](https://www.luxalgo.com/library/indicator/volumetric-order-flow-structure/) | no_rule | no: structure display; BOS / CHoCH readings, no stated entry |  |  |  |
| L0287 | [Volume Bubbles & Liquidity Heatmap](https://www.luxalgo.com/library/indicator/volume-bubbles-liquidity-heatmap/) | needs_external | no: buy / sell volume bubbles and delta |  |  |  |
| L0288 | [Money Flow Profile](https://www.luxalgo.com/library/indicator/money-flow-profile/) | no_rule | no: profile display |  |  |  |
| L0289 | [Peak Activity Range](https://www.luxalgo.com/library/indicator/peak-activity-range/) | rule | proxy: volume pivots from the ATM option volume proxy | yes |  | close above the spike candle's range; close below it; exit: none (midpoint resets) |
| L0290 | [Delta Flow Profile](https://www.luxalgo.com/library/indicator/delta-flow-profile/) | no_rule | no: profile display (delta) |  |  |  |
| L0291 | [Depth of Market (DOM)](https://www.luxalgo.com/library/indicator/depth-of-market-dom/) | no_rule | no: order-book ladder display |  |  |  |
| L0292 | [Volume Profile with Node Detection](https://www.luxalgo.com/library/indicator/volume-profile-with-node-detection/) | no_rule | no: profile nodes display |  |  |  |
| L0293 | [Volume Profile (Maps)](https://www.luxalgo.com/library/indicator/volume-profile-maps/) | no_rule | no: profile display |  |  |  |
| L0294 | [VWAP](https://www.luxalgo.com/library/indicator/vwap/) | rule | proxy: VWAP -> session TWAP proxy | yes | S069 (same) | close crosses above VWAP; close crosses below VWAP; exit: close back across |
| L0295 | [Volume Delta Methods (Chart)](https://www.luxalgo.com/library/indicator/volume-delta-methods-chart/) | needs_external | no: delta / CVD divergences need order-flow data |  |  |  |
| L0296 | [Swing Volume Profiles](https://www.luxalgo.com/library/indicator/swing-volume-profiles/) | no_rule | no: swing profiles display |  |  |  |
| L0297 | [Clusters Volume Profile](https://www.luxalgo.com/library/indicator/clusters-volume-profile/) | no_rule | no: cluster profiles display |  |  |  |
| L0298 | [POC Sweep Reclaim](https://www.luxalgo.com/library/indicator/poc-sweep-reclaim/) | rule | proxy: candle POC from the time-weighted mean of its minutes (no index volume) | yes |  | buyside sweep of the prior POC, then the next close above it (BSR); sellside sweep then close below (SSR); exit: none stated |
| L0299 | [Anchored Clusters Volume Profile](https://www.luxalgo.com/library/indicator/anchored-clusters-volume-profile/) | no_rule | no: anchored cluster profiles |  |  |  |
| L0300 | [Volume Profile Matrix](https://www.luxalgo.com/library/indicator/volume-profile-matrix/) | no_rule | no: profile matrix display |  |  |  |
| L0301 | [HTF Volume Spike & Imbalance Projection](https://www.luxalgo.com/library/indicator/htf-volume-spike-imbalance-projection/) | needs_external | no: lower-timeframe volume spikes and stacked imbalances |  |  |  |
| L0302 | [Session Volume Moving Average](https://www.luxalgo.com/library/indicator/session-volume-moving-average/) | no_rule | no: volume display |  |  |  |
| L0303 | [VWAP Periodic Close](https://www.luxalgo.com/library/indicator/vwap-periodic-close/) | no_rule | no: VWAP close levels |  |  |  |
| L0304 | [Market Structure Volume Distribution](https://www.luxalgo.com/library/indicator/market-structure-volume-distribution/) | no_rule | no: breaks weighed by volume |  |  |  |
| L0305 | [Volume Dry-up](https://www.luxalgo.com/library/indicator/volume-dry-up/) | rule | proxy: volume from the ATM option volume proxy | yes |  | dry-up bar, then an up close on 1.5x volume within 5 bars; a down close on 1.5x volume; exit: none stated |
| L0306 | [Initial Balance Breakout Signals](https://www.luxalgo.com/library/indicator/initial-balance-breakout-signals/) | rule | yes | yes | S004 (near) | close above the first-hour high; close below the first-hour low; exit: IB's other side |
| L0307 | [Profile Shape Taxonomy](https://www.luxalgo.com/library/indicator/profile-shape-taxonomy/) | no_rule | no: profile shape classification |  |  |  |
| L0308 | [TPO Profile](https://www.luxalgo.com/library/indicator/tpo-profile/) | duplicate | no: merged |  |  | merged into L0306 |
| L0309 | [Volume Grid Heatmap](https://www.luxalgo.com/library/indicator/volume-grid-heatmap/) | no_rule | no: volume heatmap |  |  |  |
| L0310 | [Naked POC](https://www.luxalgo.com/library/indicator/naked-poc/) | no_rule | no: naked POC levels; reaction either way |  |  |  |
| L0311 | [Execution Algo Footprints](https://www.luxalgo.com/library/indicator/execution-algo-footprints/) | needs_external | no: intrabar slices and delta |  |  |  |
| L0312 | [Liquidity Sentiment Profile](https://www.luxalgo.com/library/indicator/liquidity-sentiment-profile/) | no_rule | no: profile display |  |  |  |
| L0313 | [Historical Liquidity Proximity Heatmap](https://www.luxalgo.com/library/indicator/historical-liquidity-proximity-heatmap/) | no_rule | no: pivot liquidity map |  |  |  |
| L0314 | [Rolling VWAP Channel](https://www.luxalgo.com/library/indicator/rolling-vwap-channel/) | no_rule | no: VWAP percentile channel |  |  |  |
| L0315 | [80% Rule](https://www.luxalgo.com/library/indicator/80-percent-rule/) | rule | yes | yes |  | open below prior value, re-entry, 60 minutes accepted inside; open above prior value, same; exit: target the opposite value-area boundary |
| L0316 | [Volumetric Toolkit](https://www.luxalgo.com/library/indicator/volumetric-toolkit/) | needs_external | no: volume required (impulses, divergences, ranges of interest) |  |  |  |
| L0317 | [Price Zone Oscillator](https://www.luxalgo.com/library/indicator/price-zone-oscillator/) | rule | yes | yes |  | PZO crosses above +40; PZO crosses below -40; exit: none stated |
| L0318 | [Bid/ask Imbalance](https://www.luxalgo.com/library/indicator/bid-ask-imbalance/) | needs_external | no: footprint bid / ask volume |  |  |  |
| L0319 | [Volume Anchored Price Map](https://www.luxalgo.com/library/indicator/volume-anchored-price-map/) | needs_external | no: volume z-score bubbles |  |  |  |
| L0320 | [Liquidity Heatmap LTF](https://www.luxalgo.com/library/indicator/liquidity-heatmap-ltf/) | no_rule | no: lower-timeframe volume heatmap |  |  |  |
| L0321 | [Liquidity Price Depth Chart](https://www.luxalgo.com/library/indicator/liquidity-price-depth-chart/) | no_rule | no: depth-chart display |  |  |  |
| L0322 | [VWAP Bands - Event Based](https://www.luxalgo.com/library/indicator/vwap-bands-event-based/) | no_rule | no: VWAP bands with resets; no stated entry |  |  |  |
| L0323 | [OBV Divergence](https://www.luxalgo.com/library/indicator/obv-divergence/) | rule | proxy: volume -> ATM option volume proxy | cap | S053 (near) | bullish OBV divergence, traded once price structure breaks; bearish divergence |
| L0324 | [Volume Profile Regression Channel](https://www.luxalgo.com/library/indicator/volume-profile-regression-channel/) | no_rule | no: no entry rule on the page |  |  |  |
| L0325 | [Stopping Volume](https://www.luxalgo.com/library/indicator/stopping-volume/) | rule | proxy: volume -> ATM option volume proxy | cap |  | stopping-volume zone stalls, then a low-volume test holds; exit: close beyond the event extreme |
| L0326 | [Anchored VWAP](https://www.luxalgo.com/library/indicator/anchored-vwap/) | no_rule | no: no entry rule on the page |  |  |  |
| L0327 | [Gaussian Volume Profile](https://www.luxalgo.com/library/indicator/gaussian-volume-profile/) | no_rule | no: no entry rule on the page |  |  |  |
| L0328 | [Liquidity Sentiment Profile (Auto-Anchored)](https://www.luxalgo.com/library/indicator/liquidity-sentiment-profile-auto-anchored/) | no_rule | no: no entry rule on the page |  |  |  |
| L0329 | [Multi Ranges Volume Distribution](https://www.luxalgo.com/library/indicator/multi-ranges-volume-distribution/) | no_rule | no: no entry rule on the page |  |  |  |
| L0330 | [VWAP Mean-reversion vs Trend Regimes](https://www.luxalgo.com/library/indicator/vwap-mean-reversion-vs-trend-regimes/) | rule | proxy: VWAP -> TWAP proxy | cap | S073 (near) | trend regime: pullback into VWAP / first band in the hold direction; MR regime: fade the lower outer band; mirrors; exit: stop beyond the band |
| L0331 | [Liquidity Levels/Voids (VP)](https://www.luxalgo.com/library/indicator/liquidity-levels-voids-vp/) | no_rule | no: no entry rule on the page |  |  |  |
| L0332 | [Standardized Cumulative Deltas](https://www.luxalgo.com/library/indicator/standardized-cumulative-deltas/) | needs_external | no: other symbols / delta |  |  |  |
| L0333 | [Temporal Volume Profile 3D](https://www.luxalgo.com/library/indicator/temporal-volume-profile-3d/) | no_rule | no: no entry rule on the page |  |  |  |
| L0334 | [Auction Failure](https://www.luxalgo.com/library/indicator/auction-failure/) | rule | yes | yes | S085 (near) | failed probe below a reference (prior session low, IB low, rolling low); failed probe above a reference; exit: rotation targets: mid, then the opposite extreme |
| L0335 | [No-demand / No-supply Bars](https://www.luxalgo.com/library/indicator/no-demand-no-supply-bars/) | rule | proxy: volume -> ATM option volume proxy | yes |  | qualified no-supply bar then an up close (confirmation); qualified no-demand bar then a down close |
| L0336 | [Volume Surprise](https://www.luxalgo.com/library/indicator/volume-surprise/) | no_rule | no: no entry rule on the page |  |  |  |
| L0337 | [VWAP Pinch](https://www.luxalgo.com/library/indicator/vwap-pinch/) | rule | proxy: VWAP -> anchored TWAP proxy | yes |  | 2 closes above both anchored lines after a pinch; 2 closes below both; exit: 2 closes back through the pair (failed handoff) |
| L0338 | [Value Migration](https://www.luxalgo.com/library/indicator/value-migration/) | no_rule | no: no entry rule on the page |  |  |  |
| L0339 | [Better Volume Classifications](https://www.luxalgo.com/library/indicator/better-volume-classifications/) | no_rule | no: no entry rule on the page |  |  |  |
| L0340 | [Climactic Action](https://www.luxalgo.com/library/indicator/climactic-action/) | rule | proxy: volume -> ATM option volume proxy | cap |  | selling climax confirmed (no close below its low in the window); buying climax confirmed; exit: close beyond the climax extreme |
| L0341 | [Volume Zones Internal Visualizer](https://www.luxalgo.com/library/indicator/volume-zones-internal-visualizer/) | no_rule | no: no entry rule on the page |  |  |  |
| L0342 | [Pocket Pivot](https://www.luxalgo.com/library/indicator/pocket-pivot/) | long_term | no: multi-day daily rule |  |  |  |
| L0343 | [Unreached Highs/Lows Oscillator](https://www.luxalgo.com/library/indicator/unreached-highs-lows-oscillator/) | rule | yes | cap |  | green above 80 with red below 20; red above 80 with green below 20 |
| L0344 | [One-timeframing](https://www.luxalgo.com/library/indicator/one-timeframing/) | rule | yes | yes |  | One-TF Up becomes active (trade with it); One-TF Down; exit: invalidation: trade through the prior period's opposite extreme |
| L0345 | [Smart Money Index](https://www.luxalgo.com/library/indicator/smart-money-index/) | long_term | no: multi-week read; intraday it only moves in the first 30 and last 60 minutes |  |  |  |
| L0346 | [Trade Volume Index](https://www.luxalgo.com/library/indicator/trade-volume-index/) | rule | proxy: volume -> ATM option volume proxy | cap |  | confirmed upside breakout (price and TVI new 20-bar highs); confirmed downside |
| L0347 | [Volume Flow Indicator](https://www.luxalgo.com/library/indicator/volume-flow-indicator/) | rule | proxy: volume -> ATM option volume proxy | yes |  | VFI crosses above zero; below zero |
| L0348 | [Initial Balance Volume Deficit](https://www.luxalgo.com/library/indicator/initial-balance-volume-deficit/) | no_rule | no: no entry rule on the page |  |  |  |
| L0349 | [Day-type Taxonomy](https://www.luxalgo.com/library/indicator/day-type-taxonomy/) | rule | yes | yes |  | Trend Day Developing up (join strength); down |
| L0350 | [Demand Index](https://www.luxalgo.com/library/indicator/demand-index/) | rule | proxy: volume -> ATM option volume proxy | cap |  | Demand Index crosses above zero; crosses below zero |
| L0351 | [Balance vs Imbalance](https://www.luxalgo.com/library/indicator/balance-vs-imbalance/) | rule | proxy: volume profile -> TPO / ATM volume proxy | cap |  | acceptance above the balance area / look-below-and-fail; acceptance below / look-above-and-fail |
| L0352 | [VSA Test Bar](https://www.luxalgo.com/library/indicator/vsa-test-bar/) | rule | proxy: volume -> ATM option volume proxy | cap |  | VSA test confirmed (up bar on rising volume within 5 bars); exit: close below the test low |
| L0353 | [Excess](https://www.luxalgo.com/library/indicator/excess/) | rule | yes | cap |  | excess low holds on retest (support); excess high holds on retest; exit: trade-through retires it |
| L0354 | [Trailing Peak Activity Level](https://www.luxalgo.com/library/indicator/trailing-peak-activity-level/) | no_rule | no: no entry rule on the page |  |  |  |
| L0355 | [Accumulation/Distribution](https://www.luxalgo.com/library/indicator/accumulation-distribution/) | rule | proxy: volume -> ATM option volume proxy | cap |  | bullish A/D divergence; bearish divergence |
| L0356 | [Trend Volume Accumulations](https://www.luxalgo.com/library/indicator/trend-volume-accumulations/) | no_rule | no: no entry rule on the page |  |  |  |
| L0357 | [Positive Volume Index](https://www.luxalgo.com/library/indicator/positive-volume-index/) | rule | proxy: volume -> ATM option volume proxy | cap |  | PVI crosses above its 255-EMA; crosses below |
| L0358 | [Williams A/D](https://www.luxalgo.com/library/indicator/williams-a-d/) | rule | yes | yes | S053 (near) | bullish divergence (lower price low, higher A/D low); bearish divergence |
| L0359 | [Money Flow Index](https://www.luxalgo.com/library/indicator/money-flow-index/) | rule | proxy: volume -> ATM option volume proxy | yes |  | MFI crosses back above 20; crosses back below 80 |
| L0360 | [Strength/weakness Background](https://www.luxalgo.com/library/indicator/strength-weakness-background/) | no_rule | no: no entry rule on the page |  |  |  |
| L0361 | [Unfinished Auction](https://www.luxalgo.com/library/indicator/unfinished-auction/) | no_rule | no: no entry rule on the page |  |  |  |
| L0362 | [Single Prints](https://www.luxalgo.com/library/indicator/single-prints/) | no_rule | no: no entry rule on the page |  |  |  |
| L0363 | [Volume Zone Oscillator](https://www.luxalgo.com/library/indicator/volume-zone-oscillator/) | rule | proxy: volume -> ATM option volume proxy | yes |  | VZO crosses above +5 (bullish regime start); crosses below -5 |
| L0364 | [Rotation Factor](https://www.luxalgo.com/library/indicator/rotation-factor/) | rule | yes | yes |  | rotation factor turns strongly one-sided up; strongly down |
| L0365 | [Intraday Intensity](https://www.luxalgo.com/library/indicator/intraday-intensity/) | rule | proxy: volume -> ATM option volume proxy | yes |  | II% crosses above zero; below zero |
| L0366 | [Up/down Volume Ratio](https://www.luxalgo.com/library/indicator/up-down-volume-ratio/) | rule | proxy: volume -> ATM option volume proxy | yes |  | ratio crosses above 1.0; below 1.0 |
| L0367 | [PVO](https://www.luxalgo.com/library/indicator/pvo/) | no_rule | no: no entry rule on the page |  |  |  |
| L0368 | [Twiggs Money Flow](https://www.luxalgo.com/library/indicator/twiggs-money-flow/) | rule | proxy: volume -> ATM option volume proxy | yes |  | TMF crosses above +0.05; crosses below -0.05 |
| L0369 | [Bill Williams Market Facilitation Index](https://www.luxalgo.com/library/indicator/bill-williams-market-facilitation-index/) | no_rule | no: no entry rule on the page |  |  |  |
| L0370 | [Midpoint/half-back of Session](https://www.luxalgo.com/library/indicator/midpoint-half-back-of-session/) | rule | yes | yes |  | control passes to buyers: 2 closes above the session half-back; to sellers; exit: the opposite flip |
| L0371 | [Volume Oscillator](https://www.luxalgo.com/library/indicator/volume-oscillator/) | no_rule | no: no entry rule on the page |  |  |  |
| L0372 | [Force Index](https://www.luxalgo.com/library/indicator/force-index/) | rule | proxy: volume -> ATM option volume proxy | cap |  | Force Index above zero (long-friendly backdrop); below zero |
| L0373 | [Price Volume Trend](https://www.luxalgo.com/library/indicator/price-volume-trend/) | rule | proxy: volume -> ATM option volume proxy | cap |  | bullish PVT divergence; bearish divergence |
| L0374 | [On Balance Volume](https://www.luxalgo.com/library/indicator/on-balance-volume/) | rule | proxy: volume -> ATM option volume proxy | cap |  | OBV confirms / divergence read; mirror |
| L0375 | [Responsive vs Initiative Activity](https://www.luxalgo.com/library/indicator/responsive-vs-initiative-activity/) | rule | proxy: value area -> TPO / ATM volume proxy | cap |  | initiative buying accepted above prior value (5 bars, 20% of volume); initiative selling accepted below |
| L0376 | [Klinger Oscillator](https://www.luxalgo.com/library/indicator/klinger-oscillator/) | rule | proxy: volume -> ATM option volume proxy | yes |  | KVO crosses above its signal; below |
| L0377 | [Ease of Movement](https://www.luxalgo.com/library/indicator/ease-of-movement/) | no_rule | no: no entry rule on the page |  |  |  |
| L0378 | [Chaikin Money Flow](https://www.luxalgo.com/library/indicator/chaikin-money-flow/) | rule | proxy: volume -> ATM option volume proxy | cap |  | CMF above zero (accumulation); below zero |
| L0379 | [Negative Volume Index](https://www.luxalgo.com/library/indicator/negative-volume-index/) | rule | proxy: volume -> ATM option volume proxy | cap |  | NVI crosses above its 255-EMA; crosses below |
| L0380 | [Chaikin Oscillator](https://www.luxalgo.com/library/indicator/chaikin-oscillator/) | rule | proxy: volume -> ATM option volume proxy | yes |  | oscillator crosses above zero; below zero |
| L0381 | [Churn](https://www.luxalgo.com/library/indicator/churn/) | rule | proxy: volume -> ATM option volume proxy | cap |  | churn zone resolved by an expanding-range break up; break down |
| L0382 | [Multi-Day Volume Profile Vwap](https://www.luxalgo.com/library/indicator/multi-day-volume-profile-vwap/) | no_rule | no: no entry rule on the page |  |  |  |
| L0383 | [Open Types](https://www.luxalgo.com/library/indicator/open-types/) | rule | yes | yes | S107 (near) | Open Drive / Open Test Drive up, or Open Rejection Reverse up; the mirrors; exit: void: a close back through the open beyond tolerance (conviction opens) |
| L0384 | [Spike Rules](https://www.luxalgo.com/library/indicator/spike-rules/) | rule | yes | yes |  | next-day acceptance above an up spike (or rejection of a down spike); acceptance below a down spike, or rejection of an up spike; exit: stop at the spike base (accepted) / extreme (rejected) |
| L0385 | [Volume Price Confirmation Indicator](https://www.luxalgo.com/library/indicator/vpci/) | rule | proxy: volume -> ATM option volume proxy | yes |  | VPCI crosses above its signal, price above SMA(long), VPCI > 0; mirror; exit: VPCI back through its signal (or zero) |

## Indicators: Wyckoff (16)

| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |
|---|---|---|---|---|---|---|
| L0529 | [Absorption](https://www.luxalgo.com/library/indicator/absorption/) | needs_external | no: absorption is graded by bar volume (1.5x average); the index has no volume |  |  |  |
| L0530 | [Cause & Effect](https://www.luxalgo.com/library/indicator/cause-and-effect/) | rule | yes | yes |  | close above a 20+ bar cause range (markup); close below (markdown); exit: projected objective; stop across the range |
| L0531 | [Trading-range Position](https://www.luxalgo.com/library/indicator/trading-range-position/) | rule | yes | yes |  | price enters the lowest third of a confirmed range (buy territory); upper third (sell territory); exit: two closes beyond an edge resolve the range |
| L0532 | [Wyckoff Method](https://www.luxalgo.com/library/indicator/wyckoff-method/) | rule | yes | cap |  | markup: a decisive close above an accumulation range; markdown; exit: range objective |
| L0533 | [Spring](https://www.luxalgo.com/library/indicator/spring/) | rule | yes | yes |  | spring: undercut of tested support reclaimed within 5 bars; exit: close below the spring low |
| L0534 | [Wyckoff Accumulation Schematic](https://www.luxalgo.com/library/indicator/wyckoff-accumulation-schematic/) | needs_external | no: each schematic event requires a volume signature (climactic, modest, expanding) |  |  |  |
| L0535 | [Upthrust After Distribution](https://www.luxalgo.com/library/indicator/upthrust-after-distribution/) | rule | proxy: index OHLC; the breakout-volume test is dropped (no index volume) | yes |  | UTAD: a late break above a mature range failing back inside within 5 bars; exit: acceptance above invalidates |
| L0536 | [Wyckoff Wave & Volume Studies](https://www.luxalgo.com/library/indicator/wyckoff-wave-and-volume-studies/) | needs_external | no: wave volume totals; the index has no volume |  |  |  |
| L0537 | [Wyckoff Distribution Schematic](https://www.luxalgo.com/library/indicator/wyckoff-distribution-schematic/) | needs_external | no: the BC / SC, SOW and LPSY events are graded on climactic and dull volume, which the index lacks |  |  | UTAD / phase-C failure back inside the range, or an LPSY rally stalling under the broken ice after a SOW; exit: sustained closes above resistance print Failed; 1:1 markdown target below the ice |
| L0538 | [Effort vs Result](https://www.luxalgo.com/library/indicator/effort-vs-result/) | needs_external | no: effort = bar volume vs its average; the index has no volume |  |  | exit: none (absorption / ease-of-movement flags, no entry) |
| L0539 | [Re-accumulation vs Re-distribution Diagnosis](https://www.luxalgo.com/library/indicator/re-accumulation-vs-re-distribution-diagnosis/) | needs_external | no: the up-resolution score weighs volume asymmetry and climactic volume |  |  | lean crossing to re-accumulation / held break up; lean crossing to distribution / held break down; exit: none stated |
| L0540 | [Nine Buying/selling Tests](https://www.luxalgo.com/library/indicator/nine-buying-selling-tests/) | needs_external | no: needs a benchmark (SP:SPX relative strength) and climax volume; the page calls it a checklist, not a trigger |  |  | accumulation score at the threshold / 9 of 9; distribution score at the threshold / 9 of 9; exit: 3:1 objective; no stop rule |
| L0541 | [Markup & Markdown](https://www.luxalgo.com/library/indicator/markup-and-markdown/) | rule | proxy: range exit qualified by widening spread and expanding volume (ATM option volume proxy) | cap |  | SOS: a compressed range (20 bars, <= 3.5 ATR(200)) broken up on spread >= 1.25x and volume >= 1.25x; markup confirmed when the first reaction holds; SOW mirror; exit: a broken stride or a close through the latest stride step ends the phase |
| L0542 | [Point & Figure Cause Counting](https://www.luxalgo.com/library/indicator/point-and-figure-cause-counting/) | no_rule | no: point & figure objective zones only; no entry |  |  |  |
| L0543 | [Upthrust](https://www.luxalgo.com/library/indicator/upthrust/) | rule | yes | yes |  | UT: a poke above a mature, uptrend-entered resistance (two swing highs within 0.5 ATR) that closes back inside within the 3-bar acceptance window; exit: invalidation: acceptance back above the upthrust high (stop) |
| L0544 | [Shortening of the Thrust](https://www.luxalgo.com/library/indicator/shortening-of-the-thrust/) | rule | yes | yes |  | three or more shrinking pushes to new lows, then a change of character: a close back above the last reaction high; mirror at highs; exit: stop beyond the final push; target the reaction where the sequence began; a watch window |
