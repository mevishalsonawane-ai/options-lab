"""R208 2-lot linked simulator (PREREG.md, Amendment A): R52's 2-lot partial + trail with a "free trade" link. Built on
r207sim.simulate's order and fills with R207's Amendment C on (targets fill only when traded through by a tick, less a
market sale's slippage; the 2-lot buy's entry slippage read on 2 x qty).

Two lots bought in one order at the 09:20 - 09:22 fill. Minute by minute:
  1. each open lot's resting level on the LOW (a gap below sells at the open): sale x 0.999 less 2 x tk ticks;
  2. lot 1's target on the HIGH, traded through by a tick: sold at the target x 0.9995 less tk ticks;
  3. the best high, then lot 2's lock (acting from the next minute);
  4. the time stop at the close of the M-th minute (the fill minute counted);
then the square-off at the open of row sq (355 = 15:10).

Until lot 1's target fills both lots share the stop S0 and the time stop. From the minute AFTER lot 1's fill, lot 2's level
= max(S0, L's premium, its trail lock), never down:
  - trail 0 / 1 (10% / 20%): best high x (1 - gap);
  - step (step_rs > 0): L's premium + k x step_rs / qty, k = floor((best high - T's premium) x qty / step_rs), k >= 0.
Link off (link = 0; the parity test): lot 2 runs R207's A4 trail (tr_arm, tr_gap) from the entry, as r207sim.price does.

Signal source: the index (R52's value area and 09:20 open); only the option is bought. Pure numba / numpy.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
R207 = HERE.parent / "r207_r52_winrate65"
for _p in (str(R207), str(HERE.parent / "r206_r52_enhance")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import r207sim as S7  # noqa: E402
import r206sim as S6  # noqa: E402
from r206sim import (FB, FS, FST, R_LOCK, R_MISSING, R_NOFILL, R_SQ, R_STOP, R_TARGET, R_TIME, TICK, _r2, _ticks,  # noqa: E402
                     _vol5)


@njit(cache=True)
def simulate2(C, e, sq, stop_f, tgt, lprem, link, tr_gap, step_rs, tr_arm2, tr_gap2, tmax, qty, tk, eq_mult):
    """One 2-lot trade. C: (5, 375) open / high / low / close / volume. tgt: lot 1's target premium (> 0). lprem: L's
    premium (link on). link = 1: lot 2 locked at max(lprem, trail) from the minute after lot 1's fill, the trail being
    best x (1 - tr_gap) when step_rs <= 0, else the step lock; link = 0: lot 2 runs R207's trail (tr_arm2, tr_gap2) from the
    entry (tr_arm2 < 0: none). stop_f < 0: no S0. tmax <= 0: no time stop.
    Returns (E, real entry, lot 1 exit, lot 2 exit, fill row, lot 1 exit row, lot 2 exit row, lot 1 reason, lot 2 reason,
    lot 1 fill row (-1 when its target never filled))."""
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    nan = np.nan
    n = o.shape[0]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            ef = j
            break
    if ef < 0:
        return nan, nan, nan, nan, -1, -1, -1, R_NOFILL, R_NOFILL, -1
    E_ = float(o[ef])
    real_e = _r2(E_ * FB) + tk * _ticks(_vol5(v, ef - 1, qty * eq_mult)) * TICK
    stop = E_ * (1.0 - stop_f) if stop_f >= 0 else -1.0
    lock2 = -1.0
    peak = E_
    last = E_
    tend = ef + tmax - 1 if tmax > 0 else 10 ** 6
    open1, open2 = True, True
    x1, x2 = nan, nan
    r1, r2 = -1, -1
    w1, w2 = R_NOFILL, R_NOFILL
    f1 = -1                        # the minute lot 1's target filled
    m = ef
    while m < sq:
        if not (l[m] == l[m]):
            if m == tend:
                break
            m += 1
            continue
        # 1. resting levels on the low (lot 2's lock was set at the end of an earlier minute)
        tk_s = 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK
        if open1 and stop > 0 and l[m] <= stop:
            px = o[m] if (o[m] == o[m] and o[m] < stop) else stop
            x1, r1, w1, open1 = max(_r2(px * FST) - tk_s, 0.0), m, R_STOP, False
        if open2:
            lvl = stop if stop >= lock2 else lock2
            if lvl > 0 and l[m] <= lvl:
                px = o[m] if (o[m] == o[m] and o[m] < lvl) else lvl
                rs = R_LOCK if lock2 >= stop and lock2 > 0 else R_STOP
                x2, r2, w2, open2 = max(_r2(px * FST) - tk_s, 0.0), m, rs, False
        if not open1 and not open2:
            break
        # 2. lot 1's target, traded through by a tick
        if open1 and h[m] >= tgt + TICK - 1e-9:
            x1 = max(_r2(tgt * FS) - tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0)
            r1, w1, open1, f1 = m, R_TARGET, False, m
        if not open2:
            if not open1:
                break
        # 3. the best high and lot 2's lock (from the next minute)
        last = c[m]
        if h[m] > peak:
            peak = h[m]
        if open2:
            if link > 0:
                if f1 >= 0:
                    lv = lprem
                    if step_rs > 0:
                        k = np.floor((peak - tgt) * qty / step_rs + 1e-9)
                        if k > 0:
                            lv = lprem + k * step_rs / qty
                    else:
                        tv = peak * (1.0 - tr_gap)
                        if tv > lv:
                            lv = tv
                    if lv > lock2:
                        lock2 = lv
            elif tr_arm2 >= 0 and peak >= E_ * (1.0 + tr_arm2) - 1e-12:
                lv = peak * (1.0 - tr_gap2)
                if lv > lock2:
                    lock2 = lv
        # 4. the time stop at the close of the M-th minute
        if m == tend:
            px = max(_r2(c[m] * FS) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0)
            if open1:
                x1, r1, w1, open1 = px, m, R_TIME, False
            if open2:
                x2, r2, w2, open2 = px, m, R_TIME, False
            break
        m += 1
    if open1 or open2:
        if m == tend and m < sq:
            px = max(_r2(last * FS) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0)
            rs, xr = R_MISSING, m
        else:
            xr = sq
            rs = R_SQ
            p0 = o[xr] if (xr < n and o[xr] == o[xr]) else nan
            if not (p0 == p0):
                for j in range(xr + 1, min(xr + 4, n)):
                    if o[j] == o[j]:
                        p0 = o[j]
                        break
            if not (p0 == p0):
                p0 = last
                rs = R_MISSING
            px = max(_r2(p0 * FS) - tk * _ticks(_vol5(v, xr - 1, qty)) * TICK, 0.0)
        if open1:
            x1, r1, w1 = px, xr, rs
        if open2:
            x2, r2, w2 = px, xr, rs
    return E_, real_e, x1, x2, ef, r1, r2, w1, w2, f1


@njit(cache=True)
def _sim_all2(P, e, sq, stop_f, tabs, labs, link, tr_gap, step_rs, tr_arm2, tr_gap2, tmax, qty, tk, eq_mult):
    n = P.shape[0]
    out = np.full((n, 10), np.nan)
    for i in range(n):
        if not (tabs[i] > 0):
            continue
        a0, a1, a2, a3, a4, a5, a6, a7, a8, a9 = simulate2(P[i], e, sq, stop_f, tabs[i], labs[i], link, tr_gap, step_rs,
                                                           tr_arm2, tr_gap2, tmax, qty[i], tk, eq_mult)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3], out[i, 4] = a0, a1, a2, a3, a4
        out[i, 5], out[i, 6], out[i, 7], out[i, 8], out[i, 9] = a5, a6, a7, a8, a9
    return out


# ------------------------------------------------------------------------------------------------ the shape
X_NAMES = ("TR10", "TR20", "STEP500")
X_GAP = {"TR10": 0.10, "TR20": 0.20}


def shape(money: int, T: float, S0: float, L: float | None, X: str | None, M: int, tr_arm2: float = -1.0,
          tr_gap2: float = 0.0) -> dict:
    """A 2-lot linked shape. L None (link off) = R207's A4 with lot 2's trail (tr_arm2, tr_gap2) from the entry."""
    return dict(money=int(money), T=float(T), S0=float(S0), L=None if L is None else float(L), X=X, M=int(M),
                tr_arm2=float(tr_arm2), tr_gap2=float(tr_gap2))


def price2(P, qty, days, bse, g: dict, tk: float, e: int = 5, sq: int = 355) -> dict:
    """Price every row of P ((n, 5, 375)) under the 2-lot shape g at tk x the half-spread. Returns real_e, x1, x2 (each
    lot's exit), why1, why2, r1, r2 (exit rows), f1 (lot 1's target row, -1 none), net (both lots, r207sim.partial_net) and
    lot_nets [lot 1, lot 2] (r207sim.lot_nets: the buy's charges shared equally)."""
    n = len(P)
    qty = np.asarray(qty, float)
    dn = S6.dn_of(days)
    bse = np.asarray(bse, bool)
    P = np.ascontiguousarray(P, dtype=np.float64)
    ent = S7._entries(P, e, sq, qty, tk, 2.0) if n else np.zeros((0, 4))
    ok = np.isfinite(ent[:, 1])
    re_ = np.where(ok, ent[:, 1], 1.0)
    tabs = np.where(ok, S6.target_prices(re_, qty, float(g["T"]), dn, bse), -1.0)
    link = 0 if g["L"] is None else 1
    if link and g["L"] > 0:
        labs = np.where(ok, S6.target_prices(re_, qty, float(g["L"]), dn, bse), -1.0)
    elif link:
        labs = np.where(ok, S6.breakeven(re_, qty, dn, bse), -1.0)
    else:
        labs = np.full(n, -1.0)
    X = g["X"]
    step_rs = 500.0 if X == "STEP500" else 0.0
    tr_gap = X_GAP.get(X, 0.0) if X else 0.0
    out = _sim_all2(P, e, sq, float(g["S0"]), tabs, labs, link, tr_gap, step_rs, float(g["tr_arm2"]), float(g["tr_gap2"]),
                    int(g["M"]), qty, tk, 2.0)
    r = dict(real_e=out[:, 1], x1=out[:, 2], x2=out[:, 3], ef=np.nan_to_num(out[:, 4], nan=-1).astype(int),
             r1=np.nan_to_num(out[:, 5], nan=-1).astype(int), r2=np.nan_to_num(out[:, 6], nan=-1).astype(int),
             why1=np.nan_to_num(out[:, 7], nan=0).astype(int), why2=np.nan_to_num(out[:, 8], nan=0).astype(int),
             f1=np.nan_to_num(out[:, 9], nan=-1).astype(int), tgt=tabs, lprem=labs)
    r["net"] = S7.partial_net(r["real_e"], r["x1"], r["x2"], qty, dn, bse)
    r["lot_nets"] = list(S7.lot_nets(r["real_e"], r["x1"], r["x2"], qty, dn, bse))
    return r
