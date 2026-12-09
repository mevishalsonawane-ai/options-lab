# R230 for Boss: what the AI now understands, and whether it can trade by itself

*9 Dec 2026. Paper research only; nothing in the app changed. Pre-registration: `PREREG.md` (written before any result).
Numbers: `results/*.json`. Experiment entry: `research/experiments/entries/r230-ai-trader.yaml`.*

## The short answer

- **It cannot call the direction.** One model now reads the whole market at once for all five indices, every 5 minutes.
  That covers price and momentum, volatility, India VIX, the option chain (IV, skew, PCR, OI changes, straddle),
  liquidity signs, breadth across the five indices, FII / client positions and the event calendar. Even so, it calls
  the next 15, 30 or 60 minutes' direction no better than a coin and no better than simple rules. The 2026 test it had
  never seen: 50.9% ranking quality (AUC 0.509), where 50% is chance. This agrees with every earlier study (R226-R229,
  the brain, N1).
- **It can tell when a big move is coming, better than option prices do.** "Will the index move more in the next 30
  minutes than the option market expects?" happens about 10% of the time. The model ranks it well: AUC 0.69 on 2026
  (0.70-0.73 in 2023-25), and it beats both simple baselines every year. Its probabilities are close to honest: when it says
  10%, 10% happens; when it says 20%, 16% happens; at its most confident it says 30% and 25% happens, so it runs
  slightly over-confident at the top.
  What it mostly reads is whether options are cheap relative to how much the index has really been moving.
- **The paper agent that trades on this lost money, so it is not going into the app.** It bought the 1-ITM option
  when the models agreed on a direction and a big move. With 2x costs:

  | period | trades | won | net |
  |---|---|---|---|
  | 2024 + 2025, walk-forward (all 9 settings lost in both years) | 969 | 45.5% | **-Rs 1,35,530** |
  | 2026 locked test, read once | 312 | 44.2% | **-Rs 41,182** |

  A Rs 50,000 account would have touched Rs 25,000 in 98% of the 2024-25 Monte Carlo runs. The cause is simple:
  knowing a move is coming does not help an option buyer who picks the wrong side half the time.

## What the AI understands now

| ability | works? | evidence (2026 test, 215 days, ~68,000 decision points) |
|---|---|---|
| Direction, 15 / 30 / 60 min | **No** | AUC 0.51 / 0.51 / 0.50; Brier score worse than baselines |
| A move bigger than option prices imply, 15 / 30 / 60 min | **Yes** | AUC 0.71 / 0.69 / 0.66; Brier score better than both baselines; calibrated (error 1-2 points) |
| A trending (one-way) hour | **No** | AUC 0.51 |
| Event days | **Partly** | moves bigger than implied: 23% on Budget days (4 days), 14% on RBI days (12), 9.4% after US Fed nights (40), against 9.3% on normal days. Few days, so not a tested rule |
| Liquidity | **Only signs** | the option's 1-minute range and its minutes with no trade are inputs. There is no bid / ask history, so no real spread model |
| News headlines | **Not testable yet** | there is no legal archive of time-stamped Indian market headlines for 2021-26. A headline log now records them with the time first seen (`r230news.py`), so a fair test can be run after a few months |

## Why "do everything a human can" is not possible with this data

A human trader also guesses direction, and the data says a 15-60 minute direction call is close to a coin toss after
costs. That held for 449 public strategies, order flow, and now one model of everything we have. What can be read is
how much the market will move. That suits a non-directional trade (for example, buying a straddle when the model
says options are cheap). That trade was **not** tested here, and it would need its own pre-registered study before
any claim.

## What extra data would most likely help

1. **Tick data with bid / ask and depth (for example TrueData's API).** This gives real spreads, true order flow over
   years instead of 37 days, and a fill-cost model. It is the most likely to help, mainly by cutting costs and
   avoiding bad fills.
2. **A licensed, time-stamped news archive** (a vendor feed, or GDELT with an API quota). This would let headline
   sentiment be tested honestly instead of only logged from today.
3. **Economic surprise data** (actual vs expected CPI, GDP, Fed / RBI decisions). An event calendar says when a move
   may come, not which way. The surprise sometimes does.

## What changed, and what did not

- Added (research only): a leak-free feature store (`r230data.py`, `r230features.py`) with a scramble test; the models
  and their walk-forward and holdout scores (`r230models.py`); the paper agent and its tests (`r230agent.py`,
  `r230eval.py`); a forward-only headline log (`r230news.py`); 48 Fed dates from federalreserve.gov
  (`events_extra.csv`).
- The app, Jarvis and every live setting are unchanged. Jarvis's own trades stay on paper.
- **The suggested next step, if Boss wants one:** a pre-registered test of a non-directional paper trade (a straddle or
  strangle when `p_big` is high). Separately, a shadow log of the big-move probability, so it can be shown beside
  Jarvis's warnings without acting.
