"""R228 footprint study (Boss, 9 Dec 2026: "study the footprint charts, and understand it deeply, check how it works and check if
this is useful for our strategies"). Pure functions that build a footprint from a tick / quote feed, plus its usual reads.

A footprint splits each bar's traded volume by PRICE and by the AGGRESSOR: a trade at the ask (a buyer crossing the spread)
counts as buy volume, one at the bid as sell volume. From that grid come:
- delta: buy - sell volume (per price, per bar, cumulative);
- POC: the price with the most volume in the bar (or session);
- diagonal imbalance: ask volume at price p against bid volume one tick below (p - step); a ratio of 3x or more (with a minimum
  volume) is a buy imbalance, and the mirror image a sell imbalance; three or more in a row ("stacked") mark aggressive
  one-sided pressure;
- absorption: heavy volume at a price with little movement (the opposite side soaked it up);
- unfinished auction: the bar's high (low) still shows two-sided trade, so the auction did not exhaust there.

Indian specifics: the index has no volume, so footprints come from the near futures (or an option). Zerodha's and Dhan's
streams carry no aggressor flag; it is inferred:
- quote rule (Lee-Ready): a trade at or above the prevailing ask = buy, at or below the bid = sell, inside the spread -> tick rule;
- tick rule: an up-tick = buy, a down-tick = sell, unchanged = the previous label (what the phone's OrderFlow.kt uses).
A snapshot feed (about one packet a second) also lumps several trades into one volume step, so every footprint built from it is
an estimate. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def trades_from_feed(f: pd.DataFrame) -> pd.DataFrame:
    """Trades from full-mode packets of ONE instrument (columns recv, ltp, volume, bid_px1, ask_px1), time-ordered: each
    rise of the cumulative volume is one trade print at that packet's last price, quoted against the PREVIOUS packet's best
    bid / ask (the quote before the trade). Returns ts, price, qty, bid, ask."""
    f = f.sort_values("recv")
    v = f.volume.values.astype(float)
    dv = np.diff(v, prepend=np.nan)
    bid0 = np.r_[np.nan, f.bid_px1.values[:-1]]
    ask0 = np.r_[np.nan, f.ask_px1.values[:-1]]
    m = np.isfinite(dv) & (dv > 0)
    ts = f.recv.iloc[np.where(m)[0]].reset_index(drop=True)          # keeps the time zone (.values would drop it to UTC)
    return pd.DataFrame(dict(ts=ts, price=f.ltp.values[m].astype(float), qty=dv[m], bid=bid0[m], ask=ask0[m]))


def tick_rule(price: np.ndarray) -> np.ndarray:
    """+1 buy / -1 sell by the tick rule: up = buy, down = sell, unchanged = the previous label (0 until the first move)."""
    out = np.zeros(len(price), int)
    last = 0
    for k in range(1, len(price)):
        d = price[k] - price[k - 1]
        if d > 0:
            last = 1
        elif d < 0:
            last = -1
        out[k] = last
    return out


def quote_rule(price: np.ndarray, bid: np.ndarray, ask: np.ndarray) -> np.ndarray:
    """+1 / -1 by the prevailing quote (Lee-Ready): at or above the ask = buy, at or below the bid = sell; inside the spread,
    or no quote: the tick rule."""
    t = tick_rule(price)
    out = t.copy()
    ok = np.isfinite(bid) & np.isfinite(ask)
    out[ok & (price >= ask)] = 1
    out[ok & (price <= bid)] = -1
    return out


def footprint(tr: pd.DataFrame, side: np.ndarray, bar: str = "5min", step: float = 5.0) -> pd.DataFrame:
    """Per bar and price bin (price floored to `step`): buy, sell, volume, delta."""
    d = pd.DataFrame(dict(bar=pd.to_datetime(tr.ts).dt.floor(bar), px=np.floor(tr.price.values / step) * step,
                          buy=np.where(side > 0, tr.qty.values, 0.0), sell=np.where(side < 0, tr.qty.values, 0.0)))
    g = d.groupby(["bar", "px"], as_index=False)[["buy", "sell"]].sum()
    g["volume"] = g.buy + g.sell
    g["delta"] = g.buy - g.sell
    return g


def bar_summary(fp: pd.DataFrame) -> pd.DataFrame:
    """Per bar: volume, delta, POC (price bin with the most volume; tie: the lower), high / low bins."""
    rows = []
    for b, x in fp.groupby("bar"):
        x = x.sort_values("px")
        rows.append(dict(bar=b, volume=x.volume.sum(), delta=x.delta.sum(), poc=float(x.px.values[int(np.argmax(x.volume.values))]),
                         lo=float(x.px.min()), hi=float(x.px.max())))
    s = pd.DataFrame(rows)
    s["cum_delta"] = s.delta.cumsum()
    return s


def diagonal_imbalances(x: pd.DataFrame, step: float, ratio: float = 3.0, min_vol: float = 0.0) -> tuple[list, list]:
    """One bar's buy / sell imbalance prices. Buy at p: ask (buy) volume at p >= ratio x bid (sell) volume at p - step (and
    >= min_vol); sell at p: sell volume at p >= ratio x buy volume at p + step. Only where the diagonal neighbour is a traded
    price of the bar (the bar's lowest price has no bid below it to compare, so it is never an imbalance by default)."""
    b = dict(zip(x.px.values, x.buy.values))
    s = dict(zip(x.px.values, x.sell.values))
    buys, sells = [], []
    for p in sorted(x.px.values):
        if (p - step) in s:
            bv, sv_below = b[p], s[p - step]
            if bv > 0 and bv >= min_vol and bv >= ratio * sv_below:
                buys.append(float(p))
        if (p + step) in b:
            sv, bv_above = s[p], b[p + step]
            if sv > 0 and sv >= min_vol and sv >= ratio * bv_above:
                sells.append(float(p))
    return buys, sells


def stacked(prices: list, step: float, n: int = 3) -> list:
    """Runs of at least n imbalance prices one step apart: [(low, high), ...]."""
    out, run = [], []
    for p in sorted(prices):
        if run and abs(p - run[-1] - step) < 1e-9:
            run.append(p)
        else:
            if len(run) >= n:
                out.append((run[0], run[-1]))
            run = [p]
    if len(run) >= n:
        out.append((run[0], run[-1]))
    return out


def agreement(a: np.ndarray, b: np.ndarray, w: np.ndarray | None = None) -> float:
    """Share (volume-weighted if w) of trades where two aggressor labels agree, over trades both label."""
    ok = (a != 0) & (b != 0)
    if not ok.any():
        return float("nan")
    w = np.ones(len(a)) if w is None else np.asarray(w, float)
    return float((w[ok] * (a[ok] == b[ok])).sum() / w[ok].sum())
