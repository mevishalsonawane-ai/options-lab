"""R213 family E engine and grid (PREREG_E.md): R207's held-contract simulator (r207sim.simulate, Amendment C on: a target
fills only when traded through by a tick, less a market sale's slippage) with three additions for Liquidity 15+5, all off
unless set:
  - fb / fs / fst (the buy, market-sale and stop-sale multipliers) are arguments, so one process prices 1x, ticks-only 2x
    and the primary 2x (SLIP2) (parity with r207sim at its module constants is tested);
  - fx: the app's forced index-exit row (index stop through the broken level, next-level target, failed break). With the
    index exits kept the trade is sold at the open of min(fx, square-off), exactly as the square-off sale (R186's reason 6);
  - need: the time stop acts only if the minute's close is under the fill x (1 + need) (the app's 20 minutes unless +5%).

Knobs of a shape (`recipe` in recipes.json): money (0 ATM / 1 1-ITM / 2 2-ITM), ix (1 = the app's index exits kept),
stop_f (premium stop as a fraction under the raw fill, -1 none), tgt_rs (net-per-lot rupee target, R106's premium, 0 none),
tgt_f (% target over the raw fill, -1 none), steps ("NONE" / "BE10"), rs_arm / rs_step (R207's rupee step lock, gross over
the raw fill), tr_arm / tr_gap (% trail, -1 off), tmax (time stop, minutes from the fill minute), need (-1 off), be_rs
(breakeven once the best is +Rs be_rs gross over the real fill, 0 off). At k lots: qty x k and the rupee knobs x k.

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent.parent
for p in (HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r206cfg  # noqa: E402,F401  (puts research/ on the path for obuy.costs)
import r206sim as S6  # noqa: E402
from r206sim import (R_LOCK, R_MISSING, R_NOFILL, R_SQ, R_STOP, R_TARGET, R_TIME, TICK, _r2, _ticks,  # noqa: E402
                     _vol5)

R_IX = 8                                  # the app's index exit (forced row)
NAN = np.nan
COST = {"1x": (1.0005, 0.9995, 0.999, 1.0), "tk": (1.0005, 0.9995, 0.999, 2.0), "s2": (1.001, 0.999, 0.998, 2.0)}
BE10 = np.array([[0.10, NAN]])            # breakeven at +10% as a ladder step (keep NaN = the breakeven premium)
LADDERS = {"NONE": np.zeros((0, 2)), "BE10": BE10}
SHAPE = dict(money=1, ix=1, stop_f=-1.0, tgt_rs=0.0, tgt_f=-1.0, steps="NONE", rs_arm=0.0, rs_step=0.0, tr_arm=-1.0,
             tr_gap=0.0, tmax=30, need=-1.0, be_rs=0.0)
APPX = dict(SHAPE, stop_f=0.15, steps="BE10", be_rs=1000.0, tmax=20, need=0.05, ix=1)


def shape(**kw) -> dict:
    bad = set(kw) - set(SHAPE)
    if bad:
        raise KeyError(bad)
    return {**SHAPE, **kw}


def scale_shape(g: dict, k: int) -> dict:
    """A shape for a k-lot position priced on the k-lot quantity: rupee amounts (per lot) x k (R211 W)."""
    out = dict(g)
    for key in ("tgt_rs", "rs_arm", "rs_step", "be_rs"):
        out[key] = float(g.get(key, 0.0)) * k
    return out


# Addendum 1 (PREREG_E.md, after the APPX parity check only): the breakeven premium of the +10% step and of the rupee
# breakeven move is padded for the stop sale's slippage, as R186 and the app build it (R106 stop_price at net Rs 0 with the
# cost's stop multiplier and half-spread ticks at the fill): "levels at SLIP2" at the primary 2x. BE_PAD = False is R207's
# unpadded breakeven (the fill plus the round trip's charges), kept for the parity tests.
BE_PAD = True


def be_padded(real_e, qty, dn, bse, ticks_e, tk, fst) -> np.ndarray:
    """The stop premium whose stop sale (x fst less 2 x tk x ticks_e half-spread ticks) nets Rs 0 after the round trip's
    charges, rounded up to the tick (r106engine.stop_price with T = 0, vectorised)."""
    real_e = np.asarray(real_e, float)
    rx = real_e.copy()
    for _ in range(6):
        rx = real_e + S6.round_trip(real_e, np.maximum(rx, 0.0), qty, dn, bse) / qty
    s = (rx + 2.0 * tk * np.asarray(ticks_e, float) * TICK) / fst
    return np.ceil(np.round(s / TICK, 6)) * TICK


# ------------------------------------------------------------------------------------------------ the simulator
@njit(cache=True)
def entry_fill(C, e, sq, qty, tk, fb):
    """(raw fill E, real fill, fill row, half-spread ticks) or (nan, nan, -1, nan) (r206sim.entry_fill with fb)."""
    o, v = C[0], C[4]
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            t = _ticks(_vol5(v, j - 1, qty))
            return float(o[j]), _r2(o[j] * fb) + tk * t * TICK, j, t
    return np.nan, np.nan, -1, np.nan


@njit(cache=True)
def simulate(C, e, sq, fx, stop_f, tgt_f, tgt_abs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, need, qty, tk,
             be_rs, fb, fs, fst):
    """r207sim.simulate (stop_abs off, no no-progress exit, Amendment C's target traded through, one order) with fx and
    need. Returns (E, real entry, real exit, fill row, exit row, reason)."""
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
    if tgt_abs > 0 and tgt_abs < tgt:
        tgt = tgt_abs
    end = sq
    rs_end = R_SQ
    if fx >= 0 and fx < sq:
        end = fx
        rs_end = R_IX
    lock = -1.0
    peak = E_
    last = E_
    tend = ef + tmax - 1 if tmax > 0 else 10 ** 6
    m = ef
    while m < end:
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
        if h[m] >= tgt + TICK - 1e-9:              # traded through by at least a tick (R207 Amendment C fix 1)
            return E_, real_e, max(_r2(tgt * fs) - tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, R_TARGET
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
        if m == tend:
            if need < 0 or c[m] < E_ * (1.0 + need):
                return E_, real_e, max(_r2(c[m] * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_TIME
        m += 1
    if m == tend and m < end:
        return E_, real_e, max(_r2(last * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, R_MISSING
    xr = end
    rs = rs_end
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
def _entries(P, e, sq, qty, tk, fb):
    n = P.shape[0]
    out = np.full((n, 4), np.nan)
    for i in range(n):
        a, b, c, d = entry_fill(P[i], e[i], sq[i], qty[i], tk, fb)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3] = a, b, c, d
    return out


@njit(cache=True)
def _sim_rows(P, e, sq, fx, stop_f, tgt_f, tabs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, need, qty, tk, be_rs,
              fb, fs, fst):
    n = P.shape[0]
    out = np.full((n, 6), np.nan)
    for i in range(n):
        a, b, c, d, f, g = simulate(P[i], e[i], sq[i], fx[i], stop_f, tgt_f, tabs[i], steps, be[i], rs_arm, rs_step,
                                    tr_arm, tr_gap, tmax, need, qty[i], tk, be_rs, fb, fs, fst)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3], out[i, 4], out[i, 5] = a, b, c, d, f, g
    return out


class Pricer:
    """Prices shapes on a set of rows: P (n, 3, 5, 375) float64, e / sq / fx int64 rows, qty (1 lot), dn, bse."""

    def __init__(self, P, e, sq, fx, qty, dn, bse):
        self.P = [np.ascontiguousarray(P[:, m]) for m in range(P.shape[1])]
        self.e, self.sq = np.asarray(e, np.int64), np.asarray(sq, np.int64)
        self.fx = np.asarray(fx, np.int64)
        self.nofx = np.full(len(self.e), -1, np.int64)
        self.qty1, self.dn, self.bse = np.asarray(qty, float), np.asarray(dn, np.int64), np.asarray(bse, bool)
        self._ent, self._tabs = {}, {}

    def entries(self, m: int, cost: str, k: int):
        key = (m, cost, k)
        if key not in self._ent:
            fb, _, fst, tk = COST[cost]
            q = self.qty1 * k
            ent = _entries(self.P[m], self.e, self.sq, q, tk, fb)
            ok = np.isfinite(ent[:, 1])
            re_ = np.where(ok, ent[:, 1], 1.0)
            if BE_PAD:
                be = np.where(ok, be_padded(re_, q, self.dn, self.bse, np.where(ok, ent[:, 3], 1.0), tk, fst), 0.0)
            else:
                be = np.where(ok, S6.breakeven(re_, q, self.dn, self.bse), 0.0)
            self._ent[key] = (ok, re_, be)
        return self._ent[key]

    def tabs(self, m: int, cost: str, k: int, T: float):
        key = (m, cost, k, T)
        if key not in self._tabs:
            ok, re_, _ = self.entries(m, cost, k)
            q = self.qty1 * k
            self._tabs[key] = (np.where(ok, S6.target_prices(re_, q, float(T), self.dn, self.bse), -1.0) if T > 0
                               else np.full(len(ok), -1.0))
        return self._tabs[key]

    def price(self, g: dict, cost: str, k: int = 1) -> dict:
        """net (NaN = no fill), real_e, real_x, ef, xr, why of every row under the shape g (per-lot knobs) at `cost`
        ('1x' / 'tk' / 's2') and k whole lots."""
        g = scale_shape({**SHAPE, **g}, k)
        m = int(g["money"])
        fb, fs, fst, tk = COST[cost]
        q = self.qty1 * k
        _, _, be = self.entries(m, cost, k)
        out = _sim_rows(self.P[m], self.e, self.sq, self.fx if int(g["ix"]) else self.nofx, float(g["stop_f"]),
                        float(g["tgt_f"]), self.tabs(m, cost, k, float(g["tgt_rs"])), LADDERS[g["steps"]], be,
                        float(g["rs_arm"]), float(g["rs_step"]) or 1.0, float(g["tr_arm"]), float(g["tr_gap"]),
                        int(g["tmax"]), float(g["need"]), q, float(tk), float(g["be_rs"]), fb, fs, fst)
        r = dict(real_e=out[:, 1], real_x=out[:, 2], ef=np.nan_to_num(out[:, 3], nan=-1).astype(int),
                 xr=np.nan_to_num(out[:, 4], nan=-1).astype(int), why=np.nan_to_num(out[:, 5], nan=0).astype(int))
        r["net"] = S6.net(r["real_e"], r["real_x"], q, self.dn, self.bse)
        return r


# ------------------------------------------------------------------------------------------------ the grid (PREREG_E)
STOPS = (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, -1.0)
RTGTS = (500.0, 1000.0, 1500.0, 2000.0, 3000.0, 0.0)
PTGTS = (0.20, 0.30, 0.50, 0.75, 1.00)
TIMES = (15, 30, 45, 60, 90, 120)
TIMES4 = (30, 60, 90, 120)
E5_TIMES = (15, 20, 30, 45, 60, 90, 120)
LOCK_PAIRS = ((500.0, 250.0), (500.0, 500.0), (750.0, 250.0), (750.0, 500.0), (1000.0, 250.0), (1000.0, 500.0),
              (1000.0, 1000.0), (1500.0, 250.0), (1500.0, 500.0), (1500.0, 1000.0), (2000.0, 250.0), (2000.0, 500.0),
              (2000.0, 1000.0))
IXN = {1: "ix", 0: "noix"}
# E6 (Addendum 2, Boss's Goal 65): small targets x quick protection x wide stops x short times
E6_TGTS = (("rs", 150.0), ("rs", 250.0), ("rs", 350.0), ("rs", 500.0), ("rs", 750.0), ("pc", 0.05), ("pc", 0.10),
           ("pc", 0.15))
E6_QUICK = (("none", {}), ("be150", dict(be_rs=150.0)), ("be300", dict(be_rs=300.0)),
            ("lock300/150", dict(rs_arm=300.0, rs_step=150.0)))
E6_TIMES = (5, 10, 15, 30, 60)
NAMED = {"R209-V3 (R51 V3)": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM|noix",
         "R209-V3 (R51 V3) +ix": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM|ix",
         "R52": "E3|lock 1000/500 tgt none stop 30% time 90|1ITM|noix",
         "R52 +ix": "E3|lock 1000/500 tgt none stop 30% time 90|1ITM|ix",
         "R72-combo": "E3|lock 1500/1000 tgt none stop none time 90|1ITM|noix",
         "R72-combo +ix": "E3|lock 1500/1000 tgt none stop none time 90|1ITM|ix"}
APPX_VID = "E5|app BE10+BE Rs1000 need 5% stop 15% time 20|1ITM|ix"


def _s(x):
    return "none" if x < 0 else f"{int(round(x * 100))}%"


def _t(x):
    return "none" if x <= 0 else f"Rs{int(x)}"


def grid() -> list:
    """[(vid, fam, axes, cell, desc, shape)] for E1R, E1P, E2-E5 at every strike and index-exit setting (each (strike, ix)
    a separate grid for neighbours)."""
    rows = []

    def add(fam, axes, cell, desc, g):
        rows.append((f"{fam}|{desc}|{['ATM', '1ITM', '2ITM'][g['money']]}|{IXN[g['ix']]}", fam, axes, tuple(cell), desc, g))

    for ix in (1, 0):
        for m in (0, 1, 2):
            for (i, s), (j, T), (k, tm) in itertools.product(enumerate(STOPS), enumerate(RTGTS), enumerate(TIMES)):
                add("E1R", ("stop", "tgt", "time"), (i, j, k), f"stop {_s(s)} tgt {_t(T)} time {tm}",
                    shape(money=m, ix=ix, stop_f=s, tgt_rs=T, tmax=tm))
            for (i, s), (j, T), (k, tm) in itertools.product(enumerate(STOPS), enumerate(PTGTS), enumerate(TIMES)):
                add("E1P", ("stop", "tgt", "time"), (i, j, k), f"stop {_s(s)} tgt {int(T * 100)}% time {tm}",
                    shape(money=m, ix=ix, stop_f=s, tgt_f=T, tmax=tm))
            for (a, ar), (b, gp), (i, s), (k, tm), (j, T) in itertools.product(
                    enumerate((0.10, 0.20, 0.30, 0.50)), enumerate((0.10, 0.20, 0.30)), enumerate((0.15, 0.30, -1.0)),
                    enumerate(TIMES4), enumerate((0.0, 2000.0))):
                add("E2", ("arm", "gap", "stop", "time", "tgt"), (a, b, i, k, j),
                    f"trail {int(ar * 100)}/{int(gp * 100)} stop {_s(s)} time {tm} tgt {_t(T)}",
                    shape(money=m, ix=ix, tr_arm=ar, tr_gap=gp, stop_f=s, tmax=tm, tgt_rs=T))
            for (a, (ar, st)), (j, T), (i, s), (k, tm) in itertools.product(
                    enumerate(LOCK_PAIRS), enumerate((0.0, 3000.0)), enumerate((0.15, 0.20, 0.30, 0.40, -1.0)),
                    enumerate(TIMES)):
                add("E3", ("lock", "tgt", "stop", "time"), (a, j, i, k),
                    f"lock {int(ar)}/{int(st)} tgt {_t(T)} stop {_s(s)} time {tm}",
                    shape(money=m, ix=ix, rs_arm=ar, rs_step=st, tgt_rs=T, stop_f=s, tmax=tm))
            for (a, kind), (j, T), (i, s), (k, tm) in itertools.product(
                    enumerate(("10%", 250.0, 500.0, 1000.0)), enumerate((1000.0, 1500.0, 2000.0, 3000.0, 0.0)),
                    enumerate((0.15, 0.30, -1.0)), enumerate(TIMES4)):
                if kind != "10%" and T > 0 and not kind < T:
                    continue
                kw = dict(steps="BE10") if kind == "10%" else dict(be_rs=kind)
                add("E4", ("be", "tgt", "stop", "time"), (a, j, i, k),
                    f"be {kind if kind == '10%' else 'Rs' + str(int(kind))} tgt {_t(T)} stop {_s(s)} time {tm}",
                    shape(money=m, ix=ix, tgt_rs=T, stop_f=s, tmax=tm, **kw))
            for (i, s), (k, tm) in itertools.product(enumerate(STOPS), enumerate(E5_TIMES)):
                add("E5", ("stop", "time"), (i, k), f"app BE10+BE Rs1000 need 5% stop {_s(s)} time {tm}",
                    dict(APPX, money=m, ix=ix, stop_f=s, tmax=tm))
            for (a, tg), (b, (qn, qk)), (i, s), (k, tm) in itertools.product(
                    enumerate(E6_TGTS), enumerate(E6_QUICK), enumerate((0.30, 0.50, -1.0)), enumerate(E6_TIMES)):
                kw = dict(tgt_rs=tg[1]) if tg[0] == "rs" else dict(tgt_f=tg[1])
                tdesc = f"Rs{int(tg[1])}" if tg[0] == "rs" else f"{int(round(tg[1] * 100))}%"
                add("E6", ("tgt", "quick", "stop", "time"), (a, b, i, k),
                    f"g65 tgt {tdesc} quick {qn} stop {_s(s)} time {tm}",
                    shape(money=m, ix=ix, stop_f=s, tmax=tm, **kw, **qk))
    return rows
