# R237 pre-registration: an indicator library fed to the R235 / R236 selector (paper research)

*Written 9 Dec 2026 before any number of this study, after R235 and R236. Boss sent
github.com/f13end/tradingview-custom-indicators (155 files: 45 moving averages, 49 oscillators, 4 channels, ~50 mixed
indicators, 3 strategies; the moving averages / oscillators / channels carry MIT notices, the mixed folder is CC
BY-NC-ND). Context: research/brain already holds 118 indicator inputs and found direction unpredictable with them.*

## What is built
54 inputs on the index's continuous 5-minute bars, written here from the standard definitions with the library's
default lengths where it lists them (not a line-by-line port; no file of the CC BY-NC-ND folder is used):
- 19 moving-average inputs, each as (close - average) / ATR: Hull 14, KAMA 14, FRAMA 20, VIDYA 9, T3 5, zero-lag EMA
  20, ALMA 9, McGinley 14, least squares 14, Ehlers super smoother 15, Laguerre filter 0.7, DEMA 14, triangular 20,
  sine-weighted 20, Holt 20, moving median 14, Ahrens 9, Wilder 14, parabolic SAR.
- 4 channel positions: Donchian 20, acceleration bands 20, STARC (6, 15, 2), moving-average channel 20.
- 31 oscillators: Laguerre RSI, Chande momentum 9, DeMarker 14, centre of gravity 10, Ehlers roofing filter (48, 10)
  and its stochastic 20, ergodic / TSI (25, 13), forecast oscillator 14, intraday momentum index 14, Kairi 14, kurtosis
  20, relative vigor 10, PPO (12, 26), pretty good oscillator 14, price momentum oscillator (35, 20), random walk index
  14 (high minus low), RAVI (7, 65, signed), relative momentum index (14, 5), relative volatility index (10, 14),
  smoothed ROC (13, 21), Connors RSI (3, 2, 100), stochastic momentum index (10, 3, 3), trend continuation factor 35,
  trend detection index 20, trend intensity index (60, 30), trend trigger factor 15, vertical horizontal filter 28,
  volatility ratio 14, z-score 20, derivative oscillator (14, 5, 3, 9), rapid RSI 14.
- Each directional input also enters side-signed (side x (value - its neutral level)).
Left out, stated: volume-based ones (the index has no volume), Commitment of Traders, multi-exchange BTC, manual
harmonic patterns, plain SMA / EMA / WMA variants the model already has, and long-cycle ones (Pring's Special K).

## Test
R236's selector unchanged (15 proposers, same learner settings, pricing, agent, 3 cells, walk-forward) with these inputs
added. Pass bar: R235's own (2024, 2025, 2026 each > 0 at 2x; day sign-flip p < 0.05; random-pick twins p < 0.05; Monte
Carlo floor chance < 10%; BH q < 0.10, now over 9 cells: R235, R236 and these). Reported: the learner's AUC and the
chosen series against R235 and R236, year by year. Prefix look-ahead test on every input. A fail is a fail; no re-tuning.
