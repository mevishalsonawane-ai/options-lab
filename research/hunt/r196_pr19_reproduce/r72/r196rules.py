"""R196 (R72 part) rules (PREREG.md): the pure pieces of PR 19's R72 recipe that R29 / R72 / R195 do not already have.

    bars5            5-minute bars from one index's minutes (R51 fam_r44.bars5's rule)
    straddle_vs_0920 R30's chain feature at one row
    semi_vol_pct / fk_ratio / fk_pass   PR 19's Feynman-Kac directional semi-vol gate (BreadthDonchianArm.kt, 457588dc)
    walk             the slot models: MS (one open trade per index), S1 (one in the account, highest break strength first,
                     a cost cap), B2 (S1 with one trade a day and an entry cut-off)
    stats            trades, win rate, net, profit factor, max drawdown, worst day / month, day-t

The wick and break-strength filters are R195's ports (r195rules.py). Pure: numpy only. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import math

import numpy as np

N = 375
ANCHOR_ROW = 5                                  # the 09:20 minute
FK_WINDOW, FK_MIN_BARS, FK_MIN_RATIO = 30, 15, 0.70
ANNUALIZE_1M_PCT = math.sqrt(252.0 * 375.0) * 100.0
EPS = 1e-12


def bars5(day: np.ndarray, m: np.ndarray, o, h, l, c):
    """5-minute bars of one index from its minutes (day ordinal, row m = 09:15 + m, sorted by day then m): bar b = rows
    5b..5b+4 with at least one printed close; open = the first printed minute's open, high / low over the minutes, close
    = the last printed close. Returns (day, b, o, h, l, c) arrays, oldest first."""
    day, m = np.asarray(day), np.asarray(m)
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    ok = np.isfinite(c) & (m >= 0) & (m < N)
    day, m, o, h, l, c = day[ok], m[ok], o[ok], h[ok], l[ok], c[ok]
    if not len(day):
        e = np.zeros(0)
        return np.zeros(0, np.int64), np.zeros(0, np.int64), e, e, e, e
    b = m // 5
    key = day.astype(np.int64) * 100 + b
    starts = np.r_[0, np.flatnonzero(np.diff(key)) + 1]
    ends = np.r_[starts[1:], len(key)]
    D = day[starts].astype(np.int64)
    B = b[starts].astype(np.int64)
    O = o[starts]
    H = np.array([np.nanmax(h[s:e]) for s, e in zip(starts, ends)])
    L = np.array([np.nanmin(l[s:e]) for s, e in zip(starts, ends)])
    C = c[ends - 1]
    return D, B, O, H, L, C


def straddle_vs_0920(strad, t: int, anchor: int = ANCHOR_ROW) -> float:
    """R30's straddle_vs_0920 at row t: strad[t] / strad[anchor] - 1 (strad = (ATM CE + ATM PE close) / spot per row).
    NaN when t < anchor (not known yet), a value is missing or the anchor is not positive."""
    if strad is None or t < anchor or t >= len(strad):
        return float("nan")
    a, b = strad[t], strad[anchor]
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0:
        return float("nan")
    return float(a / b - 1.0)


def straddle_expanding(x) -> bool:
    """PR 19 straddleExpanding: strictly > 0; unknown is False."""
    return x is not None and np.isfinite(x) and x > 0.0


def semi_vol_pct(closes, side: int, window: int = FK_WINDOW, min_bars: int = FK_MIN_BARS):
    """PR 19 directionalSemiVolPct on one day's 1-minute closes up to the signal (oldest first; NaN / <= 0 dropped): of
    the last `window` log returns, the squares of those in the trade's direction, mean x 2, sqrt, annualised (%).
    None with fewer than `min_bars` returns or side 0."""
    if side == 0 or window <= 0:
        return None
    c = np.asarray(closes, float)
    c = c[np.isfinite(c) & (c > 0)]
    if len(c) < 2:
        return None
    r = np.diff(np.log(c))[-window:]
    if len(r) < min_bars:
        return None
    sq = np.where(r > 0, r * r, 0.0) if side > 0 else np.where(r < 0, r * r, 0.0)
    return float(math.sqrt(sq.sum() / len(r) * 2.0) * ANNUALIZE_1M_PCT)


def fk_ratio(semi, atm_iv_pct):
    """PR 19 feynmanKacSemiVolRatio: semi / max(1, IV%); None when either is unknown or invalid."""
    if semi is None or atm_iv_pct is None or not np.isfinite(semi) or not np.isfinite(atm_iv_pct):
        return None
    if semi < 0 or atm_iv_pct <= 0:
        return None
    return float(semi / max(1.0, atm_iv_pct))


def fk_pass(ratio, min_ratio: float = FK_MIN_RATIO) -> bool:
    return ratio is not None and np.isfinite(ratio) and ratio >= min_ratio - EPS


# ------------------------------------------------------------------------------------------------ slot models
def walk(cands: list, slot: str, *, cap: float | None = None, max_per_index_day: int = 3,
         last_entry_row: int | None = None, max_per_day: int | None = None) -> list:
    """Take candidates under a slot model. Each candidate: dict with day, er (entry row), und, brk, and its priced result
    (filled bool, exit_row, cost = entry x qty). Unfilled candidates never take a place.
      MS: one open trade per index (a break while that index's trade is open, er <= its exit row, is skipped);
      S1 / B2: one open trade in the account; same-bar breaks in descending break strength; a 1-lot cost above `cap`
          skips to the next. `last_entry_row` / `max_per_day` (B2) cut late entries and cap trades a day.
    Every model caps entries per index a day at `max_per_index_day`. Returns the taken candidates in time order."""
    if slot not in ("MS", "S1", "B2"):
        raise ValueError(slot)
    order = sorted(cands, key=lambda c: (c["day"], c["er"], -(c["brk"] if c["brk"] is not None else -1e9), c["und"]))
    busy_idx: dict = {}           # und -> (day, exit_row)
    busy_acc = None
    n_idx: dict = {}
    n_day: dict = {}
    out = []
    for c in order:
        if not c.get("filled"):
            continue
        d, er, u = c["day"], c["er"], c["und"]
        if last_entry_row is not None and er > last_entry_row:
            continue
        if cap is not None and not (c["cost"] <= cap + EPS):
            continue
        if n_idx.get((u, d), 0) >= max_per_index_day:
            continue
        if max_per_day is not None and n_day.get(d, 0) >= max_per_day:
            continue
        if slot == "MS":
            b = busy_idx.get(u)
            if b is not None and b[0] == d and er <= b[1]:
                continue
            busy_idx[u] = (d, c["exit_row"])
        else:
            if busy_acc is not None and busy_acc[0] == d and er <= busy_acc[1]:
                continue
            busy_acc = (d, c["exit_row"])
        n_idx[(u, d)] = n_idx.get((u, d), 0) + 1
        n_day[d] = n_day.get(d, 0) + 1
        out.append(c)
    return out


# ------------------------------------------------------------------------------------------------ stats
def stats(nets, days, nets2=None) -> dict:
    """Aggregates of one trade list: nets (1 lot, after charges), days (any sortable day label; months from str[:7] of an
    ISO date), nets2 the same trades at 2x slippage."""
    nets = np.asarray(nets, float)
    n = len(nets)
    if n == 0:
        return dict(trades=0, win=None, net=0, net_2x=0 if nets2 is not None else None, pf=None, max_dd=0,
                    worst_day=None, worst_month=None, days=0, day_t=None)
    by_day, by_mon = {}, {}
    for x, d in zip(nets, days):
        by_day[d] = by_day.get(d, 0.0) + x
        by_mon[str(d)[:7]] = by_mon.get(str(d)[:7], 0.0) + x
    dv = np.array([by_day[d] for d in sorted(by_day)])
    eq = np.r_[0.0, np.cumsum(dv)]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    gw, gl = nets[nets > 0].sum(), -nets[nets < 0].sum()
    t = None
    if len(dv) >= 2 and dv.std(ddof=1) > 0:
        t = float(dv.mean() / (dv.std(ddof=1) / math.sqrt(len(dv))))
    wd = min(by_day.items(), key=lambda z: z[1])
    wm = min(by_mon.items(), key=lambda z: z[1])
    return dict(trades=n, win=round(float((nets > 0).mean()), 4), net=round(float(nets.sum())),
                net_2x=None if nets2 is None else round(float(np.sum(nets2))),
                pf=None if gl <= 0 else round(float(gw / gl), 3), max_dd=round(dd),
                worst_day=[str(wd[0]), round(wd[1])], worst_month=[wm[0], round(wm[1])], days=len(by_day),
                day_t=None if t is None else round(t, 3))


def bh(pvals: dict) -> dict:
    """Benjamini-Hochberg q-values for {name: p} (None kept as None)."""
    items = [(k, p) for k, p in pvals.items() if p is not None]
    m = len(items)
    out = {k: None for k in pvals}
    if not m:
        return out
    items.sort(key=lambda z: z[1])
    q = [0.0] * m
    prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, items[i][1] * m / (i + 1))
        q[i] = prev
    for (k, _), v in zip(items, q):
        out[k] = round(v, 4)
    return out
