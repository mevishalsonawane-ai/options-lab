"""R197 scans: the pure pieces (PREREG.md). numpy only; no file, clock or network. Plain-English notes, 29 Nov 2026.

    bollinger / bb_breaks        suite 5: Bollinger Band (population SD) and its fresh close-beyond breaks
    orb_breaks / app_strike      suite 6: opening-range breaks on 5-minute bars, the app's held 09:20 strike
    dt_range / dt_breaks         suite 6: Dual Thrust range and its first break per side a day
    path_measures / label        suite 7: cash-day %, range %, efficiency ratio, the regime label
    flow_grid / flow_score       suite 7: buyer vs seller option volume and OI flow per minute, its 15-minute score
    lazy_walk                    the MS slot model (one open trade per index, a day cap), pricing only what it needs
    screen / percentile / cost   the screen, the twins' percentile, the cost-stressed net
Every signal value at bar / minute i reads only bars / minutes <= i (test_scans.py proves it by changing later data).
"""
from __future__ import annotations

import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

EPS = 1e-9
N = 375


# ------------------------------------------------------------------------------------------------ suite 5
def bollinger(close, n: int, k: float):
    """(mid, upper, lower) of the last n closes including the current one; population SD (ddof 0, as TradingView's
    ta.stdev). NaN until n closes exist or when a window holds a NaN."""
    c = np.asarray(close, float)
    mid = np.full(len(c), np.nan)
    sd = np.full(len(c), np.nan)
    if n >= 1 and len(c) >= n:
        w = sliding_window_view(c, n)
        mid[n - 1:] = w.mean(axis=1)
        sd[n - 1:] = w.std(axis=1)
    return mid, mid + k * sd, mid - k * sd


def bb_breaks(close, upper, lower):
    """+1 where the close is above the upper band and the previous close was at or below the previous upper band
    (a fresh break), -1 for the mirror below the lower band, else 0. Unknown bands give 0."""
    c, u, lo = (np.asarray(x, float) for x in (close, upper, lower))
    out = np.zeros(len(c), np.int8)
    if len(c) < 2:
        return out
    up = (c[1:] > u[1:] + EPS) & (c[:-1] <= u[:-1] + EPS)
    dn = (c[1:] < lo[1:] - EPS) & (c[:-1] >= lo[:-1] - EPS)
    out[1:][up] = 1
    out[1:][dn] = -1
    return out


# ------------------------------------------------------------------------------------------------ suite 6: ORB
def orb_breaks(B, H, L, C, n_range: int, last_bar: int):
    """One day's 5-minute bars (B = bar number, 0 = 09:15). The range = high / low of bars 0 .. n_range-1 (it exists only
    once bar n_range-1 is in). Returns [(position, side)] for bars n_range .. last_bar whose close is beyond it."""
    B = np.asarray(B)
    if not len(B) or (n_range - 1) not in set(B.tolist()):
        return []
    r = B < n_range
    hi, lo = float(np.max(np.asarray(H)[r])), float(np.min(np.asarray(L)[r]))
    out = []
    for i, b in enumerate(B):
        if n_range <= b <= last_bar:
            if C[i] > hi + EPS:
                out.append((i, 1))
            elif C[i] < lo - EPS:
                out.append((i, -1))
    return out


def app_strike(spot: float, step: float) -> float:
    """OrbRules.atmStrike: half-up, floor(spot / step + 0.5) x step."""
    return float(math.floor(spot / step + 0.5) * step)


# ------------------------------------------------------------------------------------------------ suite 6: Dual Thrust
def dt_range(highs, lows, closes) -> float:
    """max(HH - LC, HC - LL) over the given (previous) sessions; NaN when empty."""
    h, l, c = (np.asarray(x, float) for x in (highs, lows, closes))
    if not len(h):
        return float("nan")
    return float(max(h.max() - c.min(), c.max() - l.min()))


def dt_breaks(closes, rows, day_open: float, rng: float, k: float, first: int, last: int):
    """The first minute (row in [first, last]) whose close is above open + k x range (CE, +1) and the first below open -
    k x range (PE, -1), at most one per side. Returns [(row, side)] in time order."""
    if not (np.isfinite(rng) and rng > 0 and np.isfinite(day_open)):
        return []
    up, dn = day_open + k * rng, day_open - k * rng
    out, seen = [], set()
    for r, c in zip(rows, closes):
        if r < first or r > last or not np.isfinite(c):
            continue
        if 1 not in seen and c > up + EPS:
            seen.add(1); out.append((int(r), 1))
        elif -1 not in seen and c < dn - EPS:
            seen.add(-1); out.append((int(r), -1))
        if len(seen) == 2:
            break
    return out


# ------------------------------------------------------------------------------------------------ suite 7: regimes
def path_measures(m, o, h, l, c, upto: int | None = None):
    """(cash %, range %, ER) of one day's minutes (rows m sorted) up to row `upto` (None = the whole day).
    cash % = |last close - first open| / first open x 100; range % = (high - low) / first open x 100; ER = |end - start| /
    sum |steps| on the path first open -> the closes of each 5-minute bar -> the last close. NaN when too short."""
    m = np.asarray(m)
    sel = np.isfinite(np.asarray(c, float))
    if upto is not None:
        sel &= m <= upto
    if sel.sum() < 2:
        return float("nan"), float("nan"), float("nan")
    m, o, h, l, c = m[sel], np.asarray(o, float)[sel], np.asarray(h, float)[sel], np.asarray(l, float)[sel], np.asarray(c, float)[sel]
    op = o[0] if np.isfinite(o[0]) and o[0] > 0 else c[0]
    cash = abs(c[-1] - op) / op * 100.0
    rng = (np.nanmax(h) - np.nanmin(l)) / op * 100.0
    b = m // 5
    last_in_bar = np.r_[b[1:] != b[:-1], True]
    path = np.r_[op, c[last_in_bar]]
    steps = np.abs(np.diff(path)).sum()
    er = abs(path[-1] - path[0]) / steps if steps > 0 else float("nan")
    return float(cash), float(rng), float(er)


def thresholds(cash, rng, er) -> dict:
    cash, rng, er = (np.asarray(x, float) for x in (cash, rng, er))
    f = lambda x, q: float(np.nanpercentile(x, q))
    return dict(er_hi=f(er, 67), er_lo=f(er, 33), cash_med=f(cash, 50), range_med=f(rng, 50))


def label(cash: float, rng: float, er: float, thr: dict) -> str:
    if not (np.isfinite(cash) and np.isfinite(rng) and np.isfinite(er)):
        return "unknown"
    if er >= thr["er_hi"] and cash >= thr["cash_med"]:
        return "trending"
    if er <= thr["er_lo"] and rng <= thr["range_med"]:
        return "sideways"
    return "mixed"


# ------------------------------------------------------------------------------------------------ suite 7: flow
FLOW_COLS = ("cbuy", "csell", "pbuy", "psell", "oiflow", "tot")


def flow_grid(day_idx, m, side, dp, doi, vol, valid, n_days: int):
    """Per-minute flow of n_days days from per strike-minute rows (day_idx = the row's day position, m its minute row;
    dp / doi = the same strike's change from its previous row that day; valid = inside ATM +- 2 with a previous row).
    Returns (n_days, 375, 6): CE buyer / seller volume, PE buyer / seller volume (tick rule: buyer when the price rose,
    seller when it fell), OI flow (sum over CE of dOI x sign(dP) minus the same over PE) and total volume."""
    out = np.zeros(n_days * N * 6)
    di, m = np.asarray(day_idx, np.int64), np.asarray(m, np.int64)
    side, valid = np.asarray(side), np.asarray(valid, bool)
    dp, doi, vol = (np.nan_to_num(np.asarray(x, float)) for x in (dp, doi, vol))
    cell = (di * N + m) * 6
    for j, (sd, pos) in enumerate((("C", True), ("C", False), ("P", True), ("P", False))):
        s = valid & (side == sd) & ((dp > 0) if pos else (dp < 0))
        np.add.at(out, cell[s] + j, vol[s])
    sg = np.sign(dp) * doi
    sg = np.where(side == "C", sg, -sg)
    np.add.at(out, cell[valid] + 4, sg[valid])
    np.add.at(out, cell[valid] + 5, vol[valid])
    return out.reshape(n_days, N, 6)


def flow_score(F, win: int = 15):
    """(score, oi) per minute t from the `win` minutes t-win+1 .. t: score = ((CE buy - CE sell) - (PE buy - PE sell)) /
    total volume, in [-2, 2] (NaN when no volume); oi = the summed OI flow."""
    F = np.asarray(F, float)
    cs = np.vstack([np.zeros((1, F.shape[1])), np.cumsum(F, axis=0)])
    t = np.arange(F.shape[0])
    lo = np.maximum(0, t - win + 1)
    S = cs[t + 1] - cs[lo]
    num = (S[:, 0] - S[:, 1]) - (S[:, 2] - S[:, 3])
    with np.errstate(invalid="ignore", divide="ignore"):
        score = np.where(S[:, 5] > 0, num / S[:, 5], np.nan)
    return score, S[:, 4]


def flow_side(score: float, oi: float, theta: float) -> int:
    if not (np.isfinite(score) and np.isfinite(oi)):
        return 0
    if score >= theta - EPS and oi > 0:
        return 1
    if score <= -theta + EPS and oi < 0:
        return -1
    return 0


# ------------------------------------------------------------------------------------------------ slot model
def lazy_walk(cands, pricer, cap: int = 3, cooldown: bool = False):
    """The MS slot model on one index's candidates (dicts with day, er; any order), pricing a candidate only when it could
    be taken. A candidate is skipped while the index's trade is open (er <= its exit row; with `cooldown`, the app's ORB
    rule instead: its signal bar must start after the exit's bar), after `cap` entries that day, or when unfilled.
    pricer(c) -> dict with filled, exit_row, .... Returns the taken candidates merged with their priced result."""
    out = []
    busy = {}
    n = {}
    for c in sorted(cands, key=lambda z: (z["day"], z["er"])):
        d = c["day"]
        if n.get(d, 0) >= cap:
            continue
        x = busy.get(d)
        if x is not None:
            if cooldown:
                if not (c["er"] - 5 > (x // 5) * 5):
                    continue
            elif c["er"] <= x:
                continue
        r = pricer(c)
        if not r.get("filled"):
            continue
        busy[d] = r["exit_row"]
        n[d] = n.get(d, 0) + 1
        out.append({**c, **r})
    return out


# ------------------------------------------------------------------------------------------------ verdict helpers
def screen(s: dict, pf=1.30, t=2.0, dd=40_000.0) -> dict:
    """Suite 6's screen on one stats dict: PF > pf, day-t >= t, max DD <= dd."""
    ok_pf = s.get("pf") is not None and s["pf"] > pf
    ok_t = s.get("day_t") is not None and s["day_t"] >= t - EPS
    ok_dd = s.get("trades", 0) > 0 and s["max_dd"] <= dd + EPS
    return dict(pf=bool(ok_pf), t=bool(ok_t), dd=bool(ok_dd), all=bool(ok_pf and ok_t and ok_dd))


def percentile(real: float, twins) -> float:
    """Share (0-100) of twins strictly below the real value."""
    tw = np.asarray(twins, float)
    return float(100.0 * (tw < real).mean()) if len(tw) else float("nan")


def cost_net(entry, exit_px, qty, charges, k: float) -> float:
    """Net with the statutory charges x k (the k x spread is in the fill prices already)."""
    return float((exit_px - entry) * qty - k * charges)


def p_one_sided(t, days) -> float | None:
    if t is None or days is None or days < 3:
        return None
    from scipy.stats import t as T
    return float(1.0 - T.cdf(t, days - 1))
