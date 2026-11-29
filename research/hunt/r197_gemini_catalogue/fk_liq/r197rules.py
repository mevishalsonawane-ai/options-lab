"""R197 (fk_liq) pure pieces (PREREG.md). numpy / pandas only; no data is read here.

    min_bars_for         ceil(w / 2): the FK gates' minimum bars for a window
    subhl_pass / body_pass / ema / ema_pass / oi_unwind / dte_days    Suite 3's ablation filters
    first_per_day        P1: an arm's first usable candidate a day at or before 13:30
    shared_walk          P2: one account, one position, both arms, a tie-breaker on equal entry minutes
    day_t / summary      day-level t, PF, max DD and friends on a trade table (day, net, net_2x)
    select_config        the walk-forward pick on training days only (highest day-t, >= 30 trades, ties fixed)
    walk_forward         stitches the quarters: pick on [FIRST, start), apply to [start, end]
    paired_day_test      filtered - raw daily nets, one-sided t; bh() is R196's

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
from scipy.stats import t as T

EPS = 1e-12


def min_bars_for(window: int) -> int:
    """PREREG: the minimum valid bars / returns of a window is ceil(w / 2) (R196's 15 for 30). Pure."""
    return int(math.ceil(window / 2))


# ------------------------------------------------------------------------------------------------ Suite 3 filters
def subhl_pass(h_rows, l_rows, side: int) -> bool:
    """Inside the signal bar's 1-minute candles (oldest first), the extreme against the trade came first: call, the low's
    minute before the high's; put, the high's before the low's. First occurrence of each; NaN minutes ignored. Same
    minute, no data or side 0: False. Pure."""
    h, l = np.asarray(h_rows, float), np.asarray(l_rows, float)
    if side == 0 or not len(h) or not np.isfinite(h).any() or not np.isfinite(l).any():
        return False
    ih = int(np.nanargmax(h))
    il = int(np.nanargmin(l))
    if ih == il:
        return False
    return il < ih if side > 0 else ih < il


def body_pass(o: float, h: float, l: float, c: float, side: int, min_body: float = 0.50) -> bool:
    """The body in the trade's direction (call: close - open; put: open - close) >= min_body of the range. Flat bar,
    non-finite price or side 0: False. Pure."""
    if side == 0 or not all(np.isfinite(x) for x in (o, h, l, c)):
        return False
    rng = h - l
    if not rng > 0:
        return False
    body = (c - o) if side > 0 else (o - c)
    return body / rng >= min_body - EPS


def ema(closes, n: int = 20) -> np.ndarray:
    """EMA with alpha 2 / (n + 1), seeded with the first close; NaN closes carry the last value. Causal. Pure."""
    x = np.asarray(closes, float)
    out = np.full(len(x), np.nan)
    a = 2.0 / (n + 1.0)
    cur = np.nan
    for i, v in enumerate(x):
        if np.isfinite(v):
            cur = v if not np.isfinite(cur) else cur + a * (v - cur)
        out[i] = cur
    return out


def ema_pass(close: float, ema_val: float, side: int) -> bool:
    """Call: close above its EMA; put: below. Unknown: False. Pure."""
    if side == 0 or not (np.isfinite(close) and np.isfinite(ema_val)):
        return False
    return close > ema_val if side > 0 else close < ema_val


def oi_unwind(oi, t: int, lookback: int = 30) -> bool:
    """OI at minute t below OI at t - lookback (both known, > 0). t < lookback or unknown: False. Pure."""
    if oi is None or t < lookback or t >= len(oi):
        return False
    a, b = float(oi[t]), float(oi[t - lookback])
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0 or a < 0:
        return False
    return a < b


def dte_days(d_ord: int, expiries_sorted) -> float:
    """Calendar days from day `d_ord` to the first expiry day >= it; NaN when none is known. Pure."""
    e = np.asarray(expiries_sorted, np.int64)
    i = int(np.searchsorted(e, d_ord, side="left"))
    return float(e[i] - d_ord) if i < len(e) else float("nan")


# ------------------------------------------------------------------------------------------------ systems
def first_per_day(c: pd.DataFrame, last_row: int = 255) -> pd.DataFrame:
    """P1: per day, the first usable candidate (ok == True) by (er, order) with er <= last_row. `c` needs day, er, order,
    ok. An unusable earlier candidate (no fill, cost rule) is skipped, as the arm's own walk would. Pure."""
    x = c[c.ok & (c.er <= last_row)]
    return x.sort_values(["day", "er", "order"], kind="mergesort").groupby("day", sort=False).head(1)


def shared_walk(c: pd.DataFrame, tiebreak: str = "liq", cap_r72: float = 56_000.0, max_per_index_day: int = 3,
                max_per_day: int | None = None) -> pd.DataFrame:
    """P2: one account, one position. `c` columns: arm ('LIQ' / 'R72'), day, er (entry row), exit_row, ok (filled and,
    for LIQ, its Rs 56k check passed), cost (R72: entry x qty), und, order (within-arm rank: R72 -brk, LIQ HTF-first),
    fkn (ratio / own threshold). Same entry minute across arms: `tiebreak` 'liq' / 'r72' / 'fk' (higher fkn first; equal ->
    LIQ). R72 keeps its cost cap and per-index-day cap; unusable candidates never take the slot. Returns the taken rows."""
    if tiebreak not in ("liq", "r72", "fk"):
        raise ValueError(tiebreak)
    if not len(c):
        return c.iloc[0:0]
    x = c.copy()
    if tiebreak == "liq":
        x["_tb"] = np.where(x.arm == "LIQ", 0.0, 1.0)
    elif tiebreak == "r72":
        x["_tb"] = np.where(x.arm == "R72", 0.0, 1.0)
    else:
        x["_tb"] = -x.fkn.astype(float).fillna(-1e9) + np.where(x.arm == "LIQ", -1e-9, 0.0)
    x = x.sort_values(["day", "er", "_tb", "order"], kind="mergesort")
    taken = []
    day, free_after, n_idx, n_day = None, -1, {}, 0
    for r in x.itertuples(index=True):
        if r.day != day:
            day, free_after, n_idx, n_day = r.day, -1, {}, 0
        if not r.ok:
            continue
        if r.arm == "R72":
            if not (r.cost <= cap_r72 + EPS):
                continue
            if n_idx.get(r.und, 0) >= max_per_index_day:
                continue
        if max_per_day is not None and n_day >= max_per_day:
            continue
        if r.er <= free_after:
            continue
        taken.append(r.Index)
        free_after = r.exit_row
        n_day += 1
        if r.arm == "R72":
            n_idx[r.und] = n_idx.get(r.und, 0) + 1
    return x.loc[taken].drop(columns=["_tb"])


# ------------------------------------------------------------------------------------------------ statistics
def summary(tr: pd.DataFrame, col: str = "net") -> dict:
    """trades, days, win, net, PF, max DD (daily equity), worst month, day-t on a table with day (date) and `col`. Pure."""
    if tr is None or not len(tr):
        return dict(trades=0, days=0, win=None, net=0, pf=None, max_dd=0, worst_month=None, day_t=None)
    x = tr[col].astype(float)
    byd = x.groupby(tr.day.values).sum().sort_index()
    eq = np.r_[0.0, np.cumsum(byd.values)]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    mon = x.groupby([str(d)[:7] for d in tr.day]).sum()
    gw, gl = float(x[x > 0].sum()), float(-x[x < 0].sum())
    return dict(trades=int(len(tr)), days=int(len(byd)), win=round(float((x > 0).mean()), 4), net=round(float(x.sum())),
                pf=(round(gw / gl, 2) if gl > 0 else None), max_dd=round(dd),
                worst_month=[str(mon.idxmin()), round(float(mon.min()))], day_t=day_t(byd.values))


def day_t(daily) -> float | None:
    d = np.asarray(daily, float)
    if len(d) < 3 or d.std(ddof=1) <= 0:
        return None
    return round(float(d.mean() / (d.std(ddof=1) / math.sqrt(len(d)))), 3)


def both(tr: pd.DataFrame) -> dict:
    s = summary(tr)
    s2 = summary(tr, "net_2x") if len(tr) else summary(None)
    s.update(net_2x=s2["net"], pf_2x=s2["pf"], max_dd_2x=s2["max_dd"], day_t_2x=s2["day_t"])
    return s


def in_period(tr: pd.DataFrame, a: date, b: date) -> pd.DataFrame:
    return tr[(tr.day >= a) & (tr.day <= b)]


# ------------------------------------------------------------------------------------------------ walk-forward
def select_config(records: dict, train_end_excl: date, min_trades: int = 30, fallback=None):
    """records: {config (window, threshold): trade table with day, net}. Uses only rows dated < train_end_excl. Returns
    (config, train day-t, train trades). Highest day-t among configs with >= min_trades; ties: higher threshold, then
    shorter window; none qualifies: `fallback`. Pure."""
    best, key = None, None
    info = {}
    for cfg, tr in records.items():
        x = tr[tr.day < train_end_excl]
        assert not len(x) or x.day.max() < train_end_excl
        if len(x) < min_trades:
            continue
        t = day_t(x.groupby("day").net.sum().values)
        tt = -1e9 if t is None else t
        k = (tt, cfg[1], -cfg[0])
        info[cfg] = (t, len(x))
        if key is None or k > key:
            best, key = cfg, k
    if best is None:
        return fallback, None, 0
    return best, info[best][0], info[best][1]


def walk_forward(records: dict, quarters, fallback, min_trades: int = 30):
    """For each (label, start, end): pick on days < start, take the picked config's rows in [start, end]. Returns
    (stitched trade table with a 'quarter' column, picks list). Pure."""
    parts, picks = [], []
    for lab, a, b in quarters:
        cfg, tt, n = select_config(records, a, min_trades, fallback)
        x = in_period(records[cfg], a, b).copy()
        x["quarter"] = lab
        parts.append(x)
        picks.append(dict(quarter=lab, train=f"to {a}", config=list(cfg), train_day_t=tt, train_trades=n))
    st = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    return st, picks


# ------------------------------------------------------------------------------------------------ tests of filters
def daily(tr: pd.DataFrame, col: str = "net") -> pd.Series:
    return tr.groupby("day")[col].sum() if len(tr) else pd.Series(dtype=float)


def paired_day_test(filtered: pd.DataFrame, raw: pd.DataFrame) -> dict:
    """Daily (filtered - raw) over the days either traded; one-sided p for mean > 0 (Student t). Pure."""
    f, r = daily(filtered), daily(raw)
    idx = f.index.union(r.index)
    d = f.reindex(idx, fill_value=0.0) - r.reindex(idx, fill_value=0.0)
    n = len(d)
    if n < 3 or d.std(ddof=1) <= 0:
        return dict(days=n, mean=None, t=None, p=None)
    t = float(d.mean() / (d.std(ddof=1) / math.sqrt(n)))
    return dict(days=n, mean=round(float(d.mean()), 1), t=round(t, 3), p=round(float(1.0 - T.cdf(t, n - 1)), 5))


def bh(pvals: dict) -> dict:
    """Benjamini-Hochberg q-values for {name: p}; None stays None. Pure."""
    items = sorted([(k, p) for k, p in pvals.items() if p is not None], key=lambda z: z[1])
    m = len(items)
    out = {k: None for k in pvals}
    prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, items[i][1] * m / (i + 1))
        out[items[i][0]] = round(prev, 5)
    return out
