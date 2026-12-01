"""R207 held-contract simulator (Amendment A): R206's engine (r206sim.simulate, the app's exit order, R29's fills) with
two knobs added - a rupee breakeven move and partial exits - and a numba loop that prices many rows at once.

simulate(...) is r206sim.simulate line for line plus `be_rs`: once the best high is worth +be_rs a lot gross over the real
fill ((peak - real fill) x qty), the lock rises to breakeven (the fill plus the round trip's charges), acting from the next
minute like every other lock. With be_rs <= 0 it returns r206sim.simulate's numbers exactly (test_r207.py checks it).

Amendment C (1 Dec 2026): the target fills only when traded through by a tick, less a market sale's slippage (fix 1); a
2-lot buy's entry slippage reads its own size, 2 x qty (fix 7); each lot's own net (fix 2). Both pricing settings are off
with price(..., amend_c=False), which is R206's engine again.

Partial exits (A4): 2 lots bought in one order. Lot 1: the target T (net per lot) and the shared stop / time stop; lot 2:
no target, a % trail, the same stop / time stop. Charges: one buy of 2 lots, one sale per lot.
Pure: numba / numpy. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r206_r52_enhance"))
import r206sim as S6  # noqa: E402
from r206sim import (FB, FS, FST, R_LOCK, R_MISSING, R_NOFILL, R_NP, R_SQ, R_STOP, R_TARGET, R_TIME, TICK,  # noqa: E402
                     _r2, _ticks, _vol5)

LADDERS = S6.LADDERS


@njit(cache=True)
def simulate(C, e, sq, stop_f, stop_abs, tgt_f, tgt_abs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, np_m, np_g,
             qty, tk, be_rs, tgt_thru, eq_mult):
    """r206sim.simulate + the rupee breakeven move (be_rs > 0) + Amendment C's two settings:
    - tgt_thru > 0 (fix 1): the target fills only when a minute's high is at least the target plus one tick, at the
      target x FS less tk x the half-spread ticks of a market sale (the ticks read from the volume up to the minute before,
      as the stop's are); tgt_thru = 0: R206's fill at the target price on a touch.
    - eq_mult (fix 7): the entry order's size in lots for the entry's volume bucket (2 for A4's 2-lot buy; 1 otherwise).
      Every sale is one lot.
    With be_rs = 0, tgt_thru = 0 and eq_mult = 1 it is r206sim.simulate exactly. Returns (E, real entry, real exit, fill
    row, exit row, reason)."""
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
    real_e = _r2(E_ * FB) + tk * _ticks(_vol5(v, ef - 1, qty * eq_mult)) * TICK
    stop = E_ * (1.0 - stop_f) if stop_f >= 0 else -1.0
    if stop_abs > 0:
        stop = stop_abs
    tgt = E_ * (1.0 + tgt_f) if tgt_f >= 0 else 1e18
    if tgt_abs > 0 and tgt_abs < tgt:
        tgt = tgt_abs
    lock = -1.0
    peak = E_
    last = E_
    tend = ef + tmax - 1 if tmax > 0 else 10 ** 6
    npend = ef + np_m - 1 if np_m > 0 else -10
    np_seen = 0
    np_high = -1.0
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
            return E_, real_e, max(_r2(px * FST) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, rs
        if tgt_thru > 0:
            if h[m] >= tgt + TICK - 1e-9:          # traded through by at least a tick (1 Dec 2026, Amendment C fix 1)
                return E_, real_e, max(_r2(tgt * FS) - tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, R_TARGET
        elif h[m] >= tgt:
            return E_, real_e, tgt, ef, m, R_TARGET
        last = c[m]
        if h[m] > peak:
            peak = h[m]
        if steps.shape[0] > 0:
            g = peak / E_ - 1.0
            for j in range(steps.shape[0]):
                if g >= steps[j, 0] - 1e-12:
                    lv = E_ * (1.0 + steps[j, 1]) if steps[j, 1] == steps[j, 1] else be
                    if lv > lock:
                        lock = lv
        if rs_arm > 0:
            gr = (peak - E_) * qty
            if gr >= rs_arm - 1e-9:
                k = np.floor((gr - rs_arm) / rs_step + 1e-9)
                lv = E_ + (rs_arm - rs_step + k * rs_step) / qty
                if lv > lock:
                    lock = lv
        if be_rs > 0 and (peak - real_e) * qty >= be_rs - 1e-9:
            if be > lock:
                lock = be
        if tr_arm >= 0 and peak >= E_ * (1.0 + tr_arm) - 1e-12:
            lv = peak * (1.0 - tr_gap)
            if lv > lock:
                lock = lv
        if np_m > 0 and m <= npend:
            np_seen += 1
            if h[m] > np_high:
                np_high = h[m]
            if m == npend and np_seen == np_m and np_high < E_ * (1.0 + np_g) - 1e-9 and c[m] == c[m]:
                return E_, real_e, max(_r2(c[m] * FS) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_NP
        if m == tend:
            return E_, real_e, max(_r2(c[m] * FS) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_TIME
        m += 1
    if m == tend and m < sq:
        return E_, real_e, max(_r2(last * FS) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_MISSING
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
    return E_, real_e, max(_r2(px * FS) - tk * _ticks(_vol5(v, xr - 1, qty)) * TICK, 0.0), ef, xr, rs


@njit(cache=True)
def _entries(P, e, sq, qty, tk, eq_mult):
    n = P.shape[0]
    out = np.full((n, 4), np.nan)
    for i in range(n):
        a, b, c, d = S6.entry_fill(P[i], e, sq, qty[i] * eq_mult, tk)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3] = a, b, c, d
    return out


@njit(cache=True)
def _sim_all(P, e, sq, stop_f, sabs, tgt_f, tabs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, np_m, np_g, qty, tk,
             be_rs, tgt_thru, eq_mult):
    n = P.shape[0]
    out = np.full((n, 6), np.nan)
    for i in range(n):
        a, b, c, d, f, g = simulate(P[i], e, sq, stop_f, sabs[i], tgt_f, tabs[i], steps, be[i], rs_arm, rs_step, tr_arm,
                                    tr_gap, tmax, np_m, np_g, qty[i], tk, be_rs, tgt_thru, eq_mult)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3], out[i, 4], out[i, 5] = a, b, c, d, f, g
    return out


# ------------------------------------------------------------------------------------------------ the geometry spec
BASE = dict(money=1, stop_f=0.30, tgt_rs=0.0, steps="L25", be_rs=0.0, rs_arm=0.0, rs_step=0.0, tr_arm=-1.0, tr_gap=0.0,
            tmax=60, np_m=5, np_g=0.05, partial=None)
# Amendment C (1 Dec 2026): the search prices every row with the target filled only when traded through (fix 1) and a
# 2-lot buy's entry slippage on 2 x qty (fix 7). price(..., amend_c=False) keeps R206's engine (parity tests).
AMEND_C = True
PLAIN = dict(BASE, stop_f=-1.0, steps="NONE", np_m=0, np_g=0.0)   # family A's start: no ladder, no no-progress exit


def geo(**kw) -> dict:
    """A family-A geometry: PLAIN with the given knobs. partial = dict(tr_arm, tr_gap) for lot 2 (A4)."""
    bad = set(kw) - set(BASE)
    if bad:
        raise KeyError(bad)
    return {**PLAIN, **kw}


def baseline(money: int = 1) -> dict:
    """R52 as the app runs it (r206sim.exit_spec()) at the given strike."""
    return dict(BASE, money=money)


def price(P, qty, days, bse, g: dict, tk: float, e: int = 5, sq: int = 355, amend_c: bool | None = None) -> dict:
    """Price every row of P ((n, 5, 375); NaN paths give no fill) under the geometry g at tk x the half-spread. Returns
    real_e, real_x (lot 1; for a partial also real_x2 for lot 2), why, net (the trade: 1 lot, or 2 lots for a partial) and
    lot_nets (a list with each lot's own net: [net] for 1 lot; [lot 1, lot 2] for a partial, split as lot_nets() does).
    amend_c (default AMEND_C): the target trades through (fix 1) and a partial's entry slippage reads 2 x qty (fix 7)."""
    n = len(P)
    qty = np.asarray(qty, float)
    dn = S6.dn_of(days)
    bse = np.asarray(bse, bool)
    P = np.ascontiguousarray(P, dtype=np.float64) if P.dtype != np.float64 else P
    ac = AMEND_C if amend_c is None else bool(amend_c)
    thru = 1.0 if ac else 0.0
    eqm = 2.0 if (ac and g.get("partial")) else 1.0
    ent = _entries(P, e, sq, qty, tk, eqm) if n else np.zeros((0, 4))
    ok = np.isfinite(ent[:, 1])
    re_ = np.where(ok, ent[:, 1], 1.0)
    be = np.where(ok, S6.breakeven(re_, qty, dn, bse), 0.0)
    tabs = np.full(n, -1.0)
    if g["tgt_rs"] > 0:
        tabs = np.where(ok, S6.target_prices(re_, qty, float(g["tgt_rs"]), dn, bse), -1.0)
    sabs = np.full(n, -1.0)
    steps = LADDERS[g["steps"]] if isinstance(g["steps"], str) else np.asarray(g["steps"], float).reshape(-1, 2)
    rs_step = float(g["rs_step"]) or 1.0
    out = _sim_all(P, e, sq, float(g["stop_f"]), sabs, -1.0, tabs, steps, be, float(g["rs_arm"]), rs_step, float(g["tr_arm"]),
                   float(g["tr_gap"]), int(g["tmax"]), int(g["np_m"]), float(g["np_g"]), qty, tk, float(g["be_rs"]), thru, eqm)
    r = dict(real_e=out[:, 1], real_x=out[:, 2], why=np.nan_to_num(out[:, 5], nan=0).astype(int))
    if not g.get("partial"):
        r["net"] = S6.net(r["real_e"], r["real_x"], qty, dn, bse)
        r["lot_nets"] = [r["net"]]
        return r
    pt = g["partial"]
    out2 = _sim_all(P, e, sq, float(g["stop_f"]), sabs, -1.0, np.full(n, -1.0), steps, be, float(g["rs_arm"]), rs_step,
                    float(pt["tr_arm"]), float(pt["tr_gap"]), int(g["tmax"]), int(g["np_m"]), float(g["np_g"]), qty, tk,
                    float(g["be_rs"]), thru, eqm)
    r["real_x2"] = out2[:, 2]
    r["net"] = partial_net(r["real_e"], r["real_x"], r["real_x2"], qty, dn, bse)
    r["lot_nets"] = list(lot_nets(r["real_e"], r["real_x"], r["real_x2"], qty, dn, bse))
    return r


def partial_net(real_e, x1, x2, qty, dn, bse) -> np.ndarray:
    """Two lots bought in one order, sold one lot at x1 and one at x2: (x1 - e) q + (x2 - e) q less the buy's charges on 2q
    and each sale's on q. NaN where no fill."""
    real_e, x1, x2 = (np.asarray(a, float) for a in (real_e, x1, x2))
    qty, dn, bse = np.asarray(qty, float), np.asarray(dn), np.asarray(bse, bool)
    ok = np.isfinite(real_e) & np.isfinite(x1) & np.isfinite(x2)
    e, a, b = (np.where(ok, z, 0.0) for z in (real_e, x1, x2))
    C = S6.costs()
    ch = np.zeros(len(e))
    for bb in (False, True):
        k = bse == bb
        if k.any():
            ch[k] = (C.charge(True, e[k], 2 * qty[k], dn[k], bb) + C.charge(False, a[k], qty[k], dn[k], bb)
                     + C.charge(False, b[k], qty[k], dn[k], bb))
    out = (a - e) * qty + (b - e) * qty - ch
    return np.where(ok, out, np.nan)


def lot_nets(real_e, x1, x2, qty, dn, bse):
    """Each lot's own net of a 2-lot partial (Amendment C fix 2): the buy's charges on 2q shared equally by the two lots,
    each sale's charges on its own lot. lot 1 + lot 2 = partial_net. NaN where no fill."""
    real_e, x1, x2 = (np.asarray(a, float) for a in (real_e, x1, x2))
    qty, dn, bse = np.asarray(qty, float), np.asarray(dn), np.asarray(bse, bool)
    ok = np.isfinite(real_e) & np.isfinite(x1) & np.isfinite(x2)
    e, a, b = (np.where(ok, z, 0.0) for z in (real_e, x1, x2))
    C = S6.costs()
    buy, s1, s2 = np.zeros(len(e)), np.zeros(len(e)), np.zeros(len(e))
    for bb in (False, True):
        k = bse == bb
        if k.any():
            buy[k] = C.charge(True, e[k], 2 * qty[k], dn[k], bb)
            s1[k] = C.charge(False, a[k], qty[k], dn[k], bb)
            s2[k] = C.charge(False, b[k], qty[k], dn[k], bb)
    n1 = (a - e) * qty - buy / 2.0 - s1
    n2 = (b - e) * qty - buy / 2.0 - s2
    return np.where(ok, n1, np.nan), np.where(ok, n2, np.nan)
