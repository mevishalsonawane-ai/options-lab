"""R220 pricing (PREREG.md): R218's held-contract simulator (r218sim.simulate: next-minute-open fill x FB plus half-spread
ticks from volume, the premium stop on the low x FST less 2 x ticks, the target at its level, the square-off at the
open of its row) with the lock and time stop left out (not in R219's trimmed grid) and one addition: the strategy's own
index exit, a row whose option OPEN is the sale (the trigger was the index close of the minute before). Dated charges
(r206sim.net), 1x = SLIP1, 2x = R186 SLIP2. test_r220.py checks it equals r218sim.simulate when no index exit is set.
Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r218_small_account"))
import r218sim as SM  # noqa: E402

S6 = SM.S6
TICK = SM.TICK
SLIP = SM.SLIP
SQ_ROW = SM.SQ_ROW          # 360: 15:15 open
SQ_EXPIRY = 350             # 15:05 open: the expiry-day square-off (CLAUDE.md market times)
BTST_EXIT = 375 + 45        # the next session's 10:00 open on the joined two-day path
R_NOFILL, R_STOP, R_TARGET, R_SQ, R_MISSING, R_INDEX = 0, 1, 3, 5, 7, 8
EPOCH_ORD = SM.EPOCH_ORD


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
        if j >= 0 and j < v.shape[0] and v[j] == v[j]:
            s += v[j]
    return s / qty


@njit(cache=True)
def _r2(x):
    return np.round(x * 100.0) / 100.0


@njit(cache=True)
def simulate(C, e, sq, xrow, stop_f, tgt_f, qty, fb, fs, fst, tk):
    """(E, real entry, real exit, fill row, exit row, reason). stop_f / tgt_f < 0: none; xrow < 0: no index exit."""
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
    xr_i = xrow
    if xr_i >= 0 and xr_i <= ef:
        xr_i = ef + 1                    # the index exit fired before the fill: sold at the next minute
    last = E_
    m = ef
    xr = sq
    rs = R_SQ
    while m < sq:
        if xr_i >= 0 and m >= xr_i:
            xr = m
            rs = R_INDEX
            break
        if not (l[m] == l[m]):
            m += 1
            continue
        if stop > 0 and l[m] <= stop:
            px = o[m] if (o[m] == o[m] and o[m] < stop) else stop
            return E_, real_e, max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, R_STOP
        if h[m] >= tgt:
            return E_, real_e, tgt, ef, m, R_TARGET
        last = c[m]
        m += 1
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
def _price_rows(P, rows, e, sq, xrow, stop_f, tgt, qty, fb, fs, fst, tk):
    n = rows.shape[0]
    out = np.full((n, 6), np.nan)
    for k in range(n):
        if rows[k] < 0 or e[k] < 0:
            out[k, 3], out[k, 4], out[k, 5] = -1, -1, R_NOFILL
            continue
        C = P[rows[k]].astype(np.float64)
        a0, a1, a2, a3, a4, a5 = simulate(C, e[k], sq[k], xrow[k], stop_f, tgt[k], qty[k], fb, fs, fst, tk)
        out[k, 0], out[k, 1], out[k, 2], out[k, 3], out[k, 4], out[k, 5] = a0, a1, a2, a3, a4, a5
    return out


@njit(cache=True)
def _price_paths(Paths, e, sq, xrow, stop_f, tgt, qty, fb, fs, fst, tk):
    n = Paths.shape[0]
    out = np.full((n, 6), np.nan)
    for k in range(n):
        if e[k] < 0:
            out[k, 3], out[k, 4], out[k, 5] = -1, -1, R_NOFILL
            continue
        a0, a1, a2, a3, a4, a5 = simulate(Paths[k], e[k], sq[k], xrow[k], stop_f, tgt[k], qty[k], fb, fs, fst, tk)
        out[k, 0], out[k, 1], out[k, 2], out[k, 3], out[k, 4], out[k, 5] = a0, a1, a2, a3, a4, a5
    return out


def price(c: dict, stop_f: float, tgt_f, cost: str) -> dict:
    """Price packed candidates c (see r220study.pack) under one exit (stop_f > 0; tgt_f None = no target) at one cost
    level. A strategy's own premium target (c['own_tgt'], S103) applies too: the nearer one wins."""
    fb, fs, fst, tk = SLIP[cost]
    n = len(c["e"])
    tg = np.full(n, -1.0 if tgt_f is None else float(tgt_f))
    if "own_tgt" in c:
        ot = c["own_tgt"]
        tg = np.where(np.isfinite(ot) & ((tg < 0) | (ot < tg)), ot, tg)
    if c.get("paths") is not None:
        out = _price_paths(c["paths"], c["e"], c["sq"], c["xrow"], float(stop_f), tg, c["qty"], fb, fs, fst, tk)
    else:
        out = _price_rows(c["P"], c["rows"], c["e"], c["sq"], c["xrow"], float(stop_f), tg, c["qty"], fb, fs, fst, tk)
    r = dict(real_e=out[:, 1], real_x=out[:, 2], ef=out[:, 3].astype(int), xr=out[:, 4].astype(int),
             why=out[:, 5].astype(int))
    dn = np.asarray(c["day"], np.int64) - EPOCH_ORD
    r["net"] = S6.net(r["real_e"], r["real_x"], c["qty"], dn, c["bse"]) if n else np.zeros(0)
    return r


walk = SM.walk
