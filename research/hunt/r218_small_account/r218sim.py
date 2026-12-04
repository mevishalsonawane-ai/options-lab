"""R218 pricing and the account walk (PREREG.md).

simulate() is R206's held-contract simulator (r206sim.simulate) cut to the knobs R218 uses (premium stop, % target, rupee
step lock, time stop, square-off) with the slippage multipliers as arguments, so 1x (SLIP1) and 2x (R186 SLIP2) price in one
process. test_r218.py checks it against r206sim.simulate at SLIP1 on random paths.

walk() applies the account rules: one position at a time over both indices, at most 2 trades a day, no new entry once the
day's realised net is -Rs 2,000 or worse. Pure numpy / numba. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(ROOT / "research"), str(HERE.parent / "r206_r52_enhance")):
    if p not in sys.path:
        sys.path.append(p)
import r206sim as S6  # noqa: E402  (dated charges: round_trip / net)

TICK = 0.05
SLIP = {"1x": (1.0005, 0.9995, 0.999, 1.0), "2x": (1.001, 0.999, 0.998, 2.0)}
SQ_ROW = 360            # 15:15's open: the square-off
LAST_DECISION = 314     # 14:30: no entry decided later
DAY_CAP = -2000.0
MAX_TRADES = 2
EPOCH_ORD = 719163      # date(1970, 1, 1).toordinal()
R_NOFILL, R_STOP, R_LOCK, R_TARGET, R_TIME, R_SQ, R_MISSING = 0, 1, 2, 3, 4, 5, 7


@njit(cache=True)
def _ticks(v_lots):
    if v_lots >= 20.0:
        return 1.0
    if v_lots > 0.0:
        return 2.0
    return 4.0


@njit(cache=True)
def _vol5(v, r, qty):
    s = 0.0
    for j in range(max(r - 4, 0), r + 1):
        if j >= 0 and v[j] == v[j]:
            s += v[j]
    return s / qty


@njit(cache=True)
def _r2(x):
    return np.round(x * 100.0) / 100.0


@njit(cache=True)
def simulate(C, e, sq, stop_f, tgt_f, rs_arm, rs_step, tmax, qty, fb, fs, fst, tk):
    """(E, real entry, real exit, fill row, exit row, reason). stop_f / tgt_f < 0: none; rs_arm <= 0: no lock."""
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    nan = np.nan
    n = o.shape[0]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            ef = j
            break
    if ef < 0:
        return nan, nan, nan, -1, -1, R_NOFILL
    E_ = float(o[ef])
    real_e = _r2(E_ * fb) + tk * _ticks(_vol5(v, ef - 1, qty)) * TICK
    stop = E_ * (1.0 - stop_f) if stop_f >= 0 else -1.0
    tgt = E_ * (1.0 + tgt_f) if tgt_f >= 0 else 1e18
    lock = -1.0
    peak = E_
    last = E_
    tend = ef + tmax - 1 if tmax > 0 else 10 ** 6
    m = ef
    while m < sq:
        if not (l[m] == l[m]):
            if m == tend:
                break
            m += 1
            continue
        lvl = stop if stop >= lock else lock
        if lvl > 0 and l[m] <= lvl:
            px = o[m] if (o[m] == o[m] and o[m] < lvl) else lvl
            rs = R_LOCK if lock >= stop and lock > 0 else R_STOP
            return E_, real_e, max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, rs
        if h[m] >= tgt:
            return E_, real_e, tgt, ef, m, R_TARGET
        last = c[m]
        if h[m] > peak:
            peak = h[m]
        if rs_arm > 0:
            gr = (peak - E_) * qty
            if gr >= rs_arm - 1e-9:
                k = np.floor((gr - rs_arm) / rs_step + 1e-9)
                lv = E_ + (rs_arm - rs_step + k * rs_step) / qty
                if lv > lock:
                    lock = lv
        if m == tend:
            return E_, real_e, max(_r2(c[m] * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_TIME
        m += 1
    if m == tend and m < sq:
        return E_, real_e, max(_r2(last * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_MISSING
    xr = sq
    rs = R_SQ
    px = o[xr] if (xr < n and o[xr] == o[xr]) else nan
    if not (px == px):
        for j in range(xr + 1, min(xr + 4, n)):
            if o[j] == o[j]:
                px = o[j]
                break
    if not (px == px):
        px = last
        rs = R_MISSING
    return E_, real_e, max(_r2(px * fs) - tk * _ticks(_vol5(v, xr - 1, qty)) * TICK, 0.0), ef, xr, rs


@njit(cache=True)
def _price_all(P, e, qty, stop_f, tgt_f, rs_arm, rs_step, tmax, fb, fs, fst, tk):
    n = P.shape[0]
    out = np.full((n, 6), np.nan)
    for i in range(n):
        if e[i] < 0:
            out[i, 3], out[i, 4], out[i, 5] = -1, -1, R_NOFILL
            continue
        a0, a1, a2, a3, a4, a5 = simulate(P[i], e[i], SQ_ROW, stop_f, tgt_f, rs_arm, rs_step, tmax, qty[i], fb, fs,
                                          fst, tk)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3], out[i, 4], out[i, 5] = a0, a1, a2, a3, a4, a5
    return out


EXIT_KEYS = ("stop", "profit", "time")


def exit_args(ex: dict) -> tuple:
    """(stop_f, tgt_f, rs_arm, rs_step, tmax) of an exit {stop: 0.2|0.3, profit: 'lock'|'target', time: 60|120}."""
    if ex["profit"] == "lock":
        return float(ex["stop"]), -1.0, 1000.0, 500.0, int(ex["time"])
    if ex["profit"] == "target":
        return float(ex["stop"]), 0.40, 0.0, 1.0, int(ex["time"])
    raise KeyError(ex["profit"])


def price(P, e, qty, ordinal, bse, ex: dict, cost: str) -> dict:
    """Price candidates (P (n, 5, 375), fill-from rows e (-1: no contract)) under one exit at one cost level."""
    fb, fs, fst, tk = SLIP[cost]
    a = exit_args(ex)
    out = _price_all(np.ascontiguousarray(P, dtype=np.float64), np.asarray(e, np.int64), np.asarray(qty, float),
                     a[0], a[1], a[2], a[3], a[4], fb, fs, fst, tk)
    r = dict(real_e=out[:, 1], real_x=out[:, 2], ef=out[:, 3].astype(int), xr=out[:, 4].astype(int),
             why=out[:, 5].astype(int))
    dn = np.asarray(ordinal, np.int64) - EPOCH_ORD
    r["net"] = S6.net(r["real_e"], r["real_x"], qty, dn, np.asarray(bse, bool)) if len(out) else np.zeros(0)
    return r


def walk(day, t, und_order, ef, xr, net) -> np.ndarray:
    """The account rules over candidates (any order): returns the taken mask. A candidate with no fill takes no place.
    Order: day, decision row t, NIFTY (0) before SENSEX (1). One position at a time (a new fill row must come after the
    open trade's exit row), at most MAX_TRADES a day, no new entry once the day's realised net <= DAY_CAP."""
    n = len(day)
    take = np.zeros(n, bool)
    if n == 0:
        return take
    order = np.lexsort((np.asarray(und_order), np.asarray(t), np.asarray(day)))
    cur, busy_until, cnt, pnl = None, -1, 0, 0.0
    for i in order:
        if day[i] != cur:
            cur, busy_until, cnt, pnl = day[i], -1, 0, 0.0
        if not np.isfinite(net[i]) or ef[i] < 0:
            continue
        if cnt >= MAX_TRADES or pnl <= DAY_CAP + 1e-9 or ef[i] <= busy_until:
            continue
        take[i] = True
        cnt += 1
        pnl += float(net[i])
        busy_until = int(xr[i])
    return take
