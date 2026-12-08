"""R206 held-contract simulator (Amendment A): the app's exit order (PassedArms.exitOnBars) on the lake's option minutes,
with R29's fills, and every exit knob the search turns.

One bought option, filled at the first minute in e .. e + 2 whose open trades (OovArm's 09:20 - 09:22 window): the raw fill
E = that open, the real fill = E x 1.0005 + tk x half-spread ticks (1 / 2 / 4 by the previous 5 minutes' volume in lots; R29
/ R51). Then minute by minute, as exitOnBars:
  1. the resting stop / lock on the minute's LOW (the higher of the two; a gap below sells at the open): stop sale x 0.999
     less 2 x tk x ticks;
  2. the limit target on its HIGH (filled at the target);
  3. the best high, then the locks it earns (from the next minute): the % ladder `steps` (keep NaN = breakeven `be`), the
     rupee step lock (arm, step), the % trail (arm, gap);
  4. the no-progress exit: at the close of the np_m-th minute (the fill minute counted) when every one of those minutes is
     known and none's high reached E x (1 + np_g);
  5. the time stop at the close of the tmax-th minute;
then the square-off at the open of row sq. Market sells x 0.9995 less tk x ticks. Levels are on E (R64 / R106's engine).

With np off, rupee lock off and trail off this is R64's `simulate` line for line (test_r206.py checks it on random paths).
Pure: numba / numpy. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

from datetime import date

import numpy as np
from numba import njit

TICK = 0.05
FB, FS, FST = 1.0005, 0.9995, 0.999
R_NOFILL, R_STOP, R_LOCK, R_TARGET, R_TIME, R_SQ, R_NP, R_MISSING = 0, 1, 2, 3, 4, 5, 6, 7
REASONS = {R_NOFILL: "nofill", R_STOP: "stop", R_LOCK: "lock", R_TARGET: "target", R_TIME: "time", R_SQ: "squareoff",
           R_NP: "no_progress", R_MISSING: "missing"}
NOSTEPS = np.zeros((0, 2))
# R64 A4 + R66 L25 (PassedArms.LOCK_L25): (gain, keep); keep NaN = breakeven
L25 = np.array([[0.25, 0.05], [0.30, np.nan], [0.60, 0.30], [1.00, 0.60]])
L306100 = np.array([[0.30, np.nan], [0.60, 0.30], [1.00, 0.60]])
SOLO = np.array([[0.40, 0.10]])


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
def entry_fill(C, e, sq, qty, tk):
    """(raw fill E, real fill, fill row, half-spread ticks) or (nan, nan, -1, nan)."""
    o, v = C[0], C[4]
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            t = _ticks(_vol5(v, j - 1, qty))
            return float(o[j]), _r2(o[j] * FB) + tk * t * TICK, j, t
    return np.nan, np.nan, -1, np.nan


@njit(cache=True)
def simulate(C, e, sq, stop_f, stop_abs, tgt_f, tgt_abs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, np_m, np_g,
             qty, tk):
    """Returns (E, real entry, real exit, fill row, exit row, reason). stop_f / tgt_f < 0: none; stop_abs / tgt_abs > 0: a
    premium level (the stop replaces stop_f; the nearer target acts); rs_arm <= 0 / tr_arm < 0 / tmax <= 0 / np_m <= 0: off."""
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
    real_e = _r2(E_ * FB) + tk * _ticks(_vol5(v, ef - 1, qty)) * TICK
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
        if h[m] >= tgt:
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
def hold_exit(C, ef, row, qty, tk):
    """The market sale at the open of `row` (a missing open: the last close in ef..row-1, R29's rule)."""
    o, c, v = C[0], C[3], C[4]
    px = o[row] if row < o.shape[0] and o[row] == o[row] else np.nan
    if not (px == px):
        px = np.nan
        for j in range(row - 1, ef - 1, -1):
            if c[j] == c[j]:
                px = c[j]
                break
        if not (px == px):
            px = o[ef]
    return max(_r2(px * FS) - tk * _ticks(_vol5(v, row - 1, qty)) * TICK, 0.0)


# ------------------------------------------------------------------------------------------------ the exit spec
APP = dict(stop_f=0.30, stop_rs=0.0, tgt_f=-1.0, tgt_rs=0.0, steps="L25", rs_arm=0.0, rs_step=0.0, tr_arm=-1.0,
           tr_gap=0.0, tmax=60, np_m=5, np_g=0.05)
LADDERS = {"L25": L25, "L306100": L306100, "SOLO": SOLO, "NONE": NOSTEPS}


def exit_spec(**kw) -> dict:
    """The baseline (the app's exit) with the given knobs changed."""
    bad = set(kw) - set(APP)
    if bad:
        raise KeyError(bad)
    return {**APP, **kw}


# ------------------------------------------------------------------------------------------------ charges and rupee levels
_COSTS = None


def costs():
    global _COSTS
    if _COSTS is None:
        from obuy.costs import Costs
        _COSTS = Costs("dated")
    return _COSTS


EPOCH = date(1970, 1, 1)


def dn_of(days) -> np.ndarray:
    return np.array([(d - EPOCH).days for d in days], dtype=np.int64)


def round_trip(entry, exit_px, qty, dn, bse) -> np.ndarray:
    """Charges of the buy and the sale (dated), vectorised. bse: bool array."""
    entry, exit_px, qty, dn, bse = (np.asarray(x) for x in (entry, exit_px, qty, dn, bse))
    C = costs()
    out = np.zeros(len(entry))
    for b in (False, True):
        k = bse == b
        if k.any():
            out[k] = C.charge(True, entry[k], qty[k], dn[k], b) + C.charge(False, exit_px[k], qty[k], dn[k], b)
    return out


def net(real_e, real_x, qty, dn, bse, lots=1.0) -> np.ndarray:
    """Net of each trade at `lots` lots (charges on the whole quantity; NaN where no fill)."""
    real_e, real_x = np.asarray(real_e, float), np.asarray(real_x, float)
    q = np.asarray(qty, float) * np.asarray(lots, float)
    ok = np.isfinite(real_e) & np.isfinite(real_x)
    e, x = np.where(ok, real_e, 0.0), np.where(ok, real_x, 0.0)
    out = (x - e) * q - round_trip(e, x, q, dn, bse)
    return np.where(ok, out, np.nan)


def _ceil_tick(x):
    return np.ceil(np.round(np.asarray(x, float) / TICK, 6)) * TICK


def target_prices(real_e, qty, T, dn, bse) -> np.ndarray:
    """R106 target_price, vectorised: the premium X whose sale nets +T after charges (rounded up to the tick)."""
    x = real_e + T / qty
    for _ in range(6):
        x = real_e + (T + round_trip(real_e, x, qty, dn, bse)) / qty
    return _ceil_tick(x)


def stop_prices(real_e, qty, T, dn, bse, ticks_e, tk) -> np.ndarray:
    """R106 stop_price, vectorised: the stop premium S whose stop sale (x 0.999 less 2 x tk x ticks) nets -T after charges;
    -1 when the premium is worth less than T."""
    rx = real_e - T / qty
    for _ in range(6):
        rx = real_e + (round_trip(real_e, np.maximum(rx, 0.0), qty, dn, bse) - T) / qty
    s = (rx + 2.0 * tk * ticks_e * TICK) / FST
    return np.where(rx > 0, _ceil_tick(s), -1.0)


def breakeven(real_e, qty, dn, bse) -> np.ndarray:
    """The fill plus the round trip's charges per unit (PassedArms' NaN-keep step)."""
    return real_e + round_trip(real_e, real_e, qty, dn, bse) / qty


# ------------------------------------------------------------------------------------------------ pricing many rows
def price(P, qty, days, bse, spec: dict, tk: float, e: int = 5, sq: int = 355) -> dict:
    """Price every row (P: (n, 5, 375)) under the exit `spec` at tk x the half-spread. Returns arrays: E, real_e, real_x,
    ef, xr, why, net (1 lot)."""
    n = len(P)
    qty = np.asarray(qty, float)
    dn = dn_of(days)
    bse = np.asarray(bse, bool)
    ent = np.array([entry_fill(P[i], e, sq, qty[i], tk) for i in range(n)]) if n else np.zeros((0, 4))
    real_e0, ticks_e = ent[:, 1], ent[:, 3]
    ok = np.isfinite(real_e0)
    re_ = np.where(ok, real_e0, 1.0)
    be = np.where(ok, breakeven(re_, qty, dn, bse), np.nan)
    sabs = np.full(n, -1.0)
    tabs = np.full(n, -1.0)
    if spec["stop_rs"] > 0:
        sabs = np.where(ok, stop_prices(re_, qty, float(spec["stop_rs"]), dn, bse, np.nan_to_num(ticks_e), tk), -1.0)
    if spec["tgt_rs"] > 0:
        tabs = np.where(ok, target_prices(re_, qty, float(spec["tgt_rs"]), dn, bse), -1.0)
    steps = spec["steps"]
    steps = LADDERS[steps] if isinstance(steps, str) else np.asarray(steps, float).reshape(-1, 2)
    out = np.zeros((n, 6))
    for i in range(n):
        out[i] = simulate(P[i], e, sq, float(spec["stop_f"]) if spec["stop_rs"] <= 0 else -1.0, sabs[i],
                          float(spec["tgt_f"]), tabs[i], steps, be[i] if np.isfinite(be[i]) else 0.0,
                          float(spec["rs_arm"]), float(spec["rs_step"]) or 1.0, float(spec["tr_arm"]), float(spec["tr_gap"]),
                          int(spec["tmax"]), int(spec["np_m"]), float(spec["np_g"]), qty[i], tk)
    r = dict(E=out[:, 0], real_e=out[:, 1], real_x=out[:, 2], ef=out[:, 3].astype(int), xr=out[:, 4].astype(int),
             why=out[:, 5].astype(int))
    r["net"] = net(r["real_e"], r["real_x"], qty, dn, bse)
    return r
