# Phase 1 inventory: the AI that exists today (9 Dec 2026)

## Jarvis (the app's assistant)
- Rules make every decision; an on-device LLM (Qwen2.5 Instruct 0.5B / 1.5B / 3B GGUF via llama.cpp, no cloud) only
  rewrites wording (numbers checked against facts), picks intents and writes chat / Hindi lines (`IraModel.kt`).
- Reads: index and VIX minutes (Upstox public feed), nine RSS feeds (ET, Livemint, Business Standard, BusinessLine,
  Moneycontrol, FXStreet, RBI, SEBI, NSE circulars), NSE FII/DII flows, a nightly range-rule regime, paper quotes / chain.
- Its own trades (paper only): `NewsTrade.idea` (lexicon headline tone >= 0.6, fresh 15 min, trend agrees, 09:20-14:30,
  2 a day) -> `Confidence.score` stars -> `ActAlone.ok` (needs `!goesLive`) -> `IraNewsTrades.place(paperOnly = true)`
  -> `Paper.place(mirror = NO_LIVE)`. 1 lot ATM, 30-point stop, +60 target. Solo and Solo 2.0 are paper-only too.
- Kept off live: `paperOnly`, `OWN_TRADES_PAPER`, `NO_LIVE` mirror, `paperFirst` default on.

## Learned models in the engine (`android/engine/.../orb/`)
| model | file | type | decides |
|---|---|---|---|
| R151 R72 / R51 pickers | R72Picker.kt, R51Picker.kt | logistic, 28 inputs | skip weak Donchian breaks |
| R72 combo sizing | R72ComboModel.kt | logistic, 51 inputs (14 median-filled) | 2 or 1 lots |
| Liquidity K75 skip | LiqK75Model.kt | logistic, 56 inputs (7 median-filled) | refuse weak Liquidity signals |
| N1 network (R123) | S5Trail.kt, CisdNet.kt | TCN over 120 min x 7 channels + MLP on 42 inputs | EV of target / stop cells |
| Solo 2.0 meta-label | Solo2.kt | logistic, 29 inputs | which of 4 setups (paper only) |
All but Solo 2.0 are "failed gates, Boss's exception".

## research/brain (Data Brain v1)
- 290 point-in-time features with a look-ahead guard; labels for range, returns, MFE / MAE, what-if option outcomes.
- Models (HistGradientBoosting vs baselines, walk-forward, BH over 24): **move size (range 30 / 60 min) predictable on
  all six indices (11-23% better than the best baseline); day type and regime not predictable.** None shipped to the phone.
- Older results agree: direction ~51-53% (DIRECTION_MODEL, MCX brain, N1), size has skill.

## News and events
- App: RSS reader + word-list tone (`News.kt`), story grouping, event calendar 2026-27 (RBI, Budget, elections), Event
  shield (warns; pause mode off / shadow / on, paper only), MarketBrain news windows (pause entries, on by default).
- Research: 16 curated events (`calendar_data/events.csv`); Event shield study: BANKNIFTY range 1.48x on RBI / Budget
  days (holdout 1.35x); NIFTY not significant. No historical headline archive, no learned sentiment.

## Gaps this work addresses (or states it cannot)
1. No single model reads the whole market state (price + vol + chain + participants + breadth + events) for all five
   indices with calibrated probabilities -> R230 builds one, with baselines and a locked holdout.
2. Direction and regime have no passing model -> R230 re-tests them with the wider state; a fail is reported as a fail.
3. Size forecasts that work are not used for trade decisions -> the R230 paper agent uses `p_big` (move beyond implied).
4. News is a keyword lexicon with no historical archive -> scheduled events are tested; headline sentiment can only be
   logged forward (no legal minute-stamped archive for 2021-26 at hand).
5. Liquidity is a quote check only -> 1-minute option range / zero-volume proxies as features (no bid / ask history;
   TrueData-style tick data with quotes would be needed for a real fill-cost model).
6. No unified evaluation of an AI agent's own trades -> R230's agent runs through the existing pricing engine at 2x costs
   with the eight tests.
