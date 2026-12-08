"""R198 simulator (PREREG.md): R186's held-contract simulator (r186engine.simulate) copied line for line, without its
index lock and rupee entry stop (R198 uses neither), plus three options that are off by default:

    tr_arm / tr_gap  Boss's X1 trail as R29 runs it: once a minute CLOSE is >= tr_arm rupees (the trade's quantity) over
                     the REAL fill, the stop rises to best close - tr_gap / qty; it only rises and acts from the next minute
                     (sold as a stop, R17 stop fill); tr_arm <= 0: off
    tnext            the time stop as R29: after the minute e + tmax - 1, sold at the NEXT minute's open (market fill);
                     off: R186's (sold at that minute's close, only if not up `need`)
    stop_real        the fractional stop on the real fill (R29) instead of the raw open (R186)

With all three off it returns what r186engine.simulate returns (test_r198.py checks it on synthetic minutes; the run checks
it on every app candidate). Pure: numpy and numba only, so the tests need no data. Fills: buy = open x fb + tk half-spread
ticks (1 / 2 / 4 by the last 5 minutes' volume in lots); market sale = x fs - tk ticks; stop sale = x fst - 2 tk ticks.
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import numpy as np
from numba import njit

R_STOP, R_LOCK, R_TARGET, R_TIME, R_SQ, R_FX, R_MISSING, R_CSTOP = 1, 2, 3, 4, 5, 6, 7, 8
R_TGAP, R_RLOCK, R_TRAIL = 10, 11, 13
REASONS = {0: "no_fill", R_STOP: "stop", R_LOCK: "lock", R_TARGET: "target", R_TIME: "time", R_SQ: "squareoff",
           R_FX: "index_exit", R_MISSING: "missing_price", R_CSTOP: "close_stop", R_TGAP: "target_gap",
           R_RLOCK: "step_lock", R_TRAIL: "trail"}
NONE = np.zeros(0)
NOSTEPS = np.zeros((0, 2))


@njit(cache=True)
def _ticks(v_lots):
    if v_lots >= 20.0:
        return 1.0
    if v_lots > 0.0:
        return 2.0
    return 4.0


@njit(cache=True)
def _r2(x):
    return np.round(x * 100.0) / 100.0


@njit(cache=True)
def _vol5(v, r, qty):
    s = 0.0
    for j in range(max(r - 4, 0), r + 1):
        if j >= 0 and v[j] == v[j]:
            s += v[j]
    return s / qty


@njit(cache=True)
def simulate(C, e, sq, fx, stop_f, lk_trig, lk_keep, lk_trail, steps, tmax, need, cstop, tick, qty, be, tgt_abs,
             rl_trig, rl_lock, fb, fs, fst, tk, tr_arm, tr_gap, tnext, stop_real):
    """Returns (raw entry, exit price, real entry, real exit, fill row, exit row, reason, peak (highest high seen))."""
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    nan = np.nan
    n = o.shape[0]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            ef = j
            break
    if ef < 0:
        return nan, nan, nan, nan, -1, -1, 0, nan
    E_ = float(o[ef])
    real_e = _r2(E_ * fb) + tk * _ticks(_vol5(v, ef - 1, qty)) * tick
    stop = E_ * (1.0 - stop_f) if stop_f >= 0 else -1.0
    if stop_real and stop_f >= 0:
        stop = real_e * (1.0 - stop_f)
    tgt = tgt_abs if tgt_abs > 0 else 1e18
    lock = -1.0
    rlock = -1.0
    trl = -1.0
    peakc = real_e
    nl = rl_trig.shape[0]
    k = 0
    peak = E_
    last = E_
    tend = ef + tmax - 1 if tmax > 0 else 10 ** 6
    end = sq
    if fx >= 0 and fx < end:
        end = fx
    m = ef
    pend_cstop = False
    pend_time = False
    while m < end:
        if pend_cstop:
            if o[m] == o[m]:
                real_x = max(_r2(o[m] * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * tick, 0.0)
                return E_, float(o[m]), real_e, real_x, ef, m, R_CSTOP, peak
        if pend_time:
            if o[m] == o[m]:
                real_x = max(_r2(o[m] * fs) - tk * _ticks(_vol5(v, m - 1, qty)) * tick, 0.0)
                return E_, float(o[m]), real_e, real_x, ef, m, R_TIME, peak
        if not (l[m] == l[m]):
            if m == tend:
                if tnext:
                    pend_time = True
                    m += 1
                    continue
                break
            m += 1
            continue
        if o[m] == o[m] and o[m] >= tgt:                       # opened above the resting limit: filled at the open
            return E_, float(o[m]), real_e, float(o[m]), ef, m, R_TGAP, peak
        lvl = stop if stop >= lock else lock
        rs = R_LOCK if lock >= stop and lock > 0 else R_STOP
        if rlock > lvl:
            lvl = rlock
            rs = R_RLOCK
        if trl > lvl:
            lvl = trl
            rs = R_TRAIL
        if lvl > 0 and l[m] <= lvl:
            px = o[m] if (o[m] == o[m] and o[m] < lvl) else lvl
            real_x = max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * tick, 0.0)
            return E_, px, real_e, real_x, ef, m, rs, peak
        if h[m] >= tgt:
            return E_, tgt, real_e, tgt, ef, m, R_TARGET, peak
        last = c[m]
        if h[m] > peak:
            peak = h[m]
        while k < nl and peak >= rl_trig[k]:                   # the step lock: acts from the next minute
            if rl_lock[k] > rlock:
                rlock = rl_lock[k]
            k += 1
        if lk_trig > 0 and (peak - E_) * qty >= lk_trig:
            lv = E_ + lk_keep / qty
            if lk_trail > 0:
                lv = max(lv, peak - lk_trail / qty)
            if lv > lock:
                lock = lv
        if steps.shape[0] > 0:
            g = peak / E_ - 1.0
            for j in range(steps.shape[0]):
                if g >= steps[j, 0] - 1e-12:
                    lv = E_ * (1.0 + steps[j, 1]) if steps[j, 1] == steps[j, 1] else be
                    if lv > lock:
                        lock = lv
        if tr_arm > 0 and c[m] == c[m]:                        # X1's close trail (R29): acts from the next minute
            if c[m] > peakc:
                peakc = c[m]
            if (peakc - real_e) * qty >= tr_arm - 1e-9:
                lv = peakc - tr_gap / qty
                if lv > trl:
                    trl = lv
        if cstop >= 0 and c[m] <= E_ * (1.0 - cstop):
            pend_cstop = True
        if m == tend:
            if tnext:
                pend_time = True
                m += 1
                continue
            if need < 0 or c[m] < E_ * (1.0 + need):
                real_x = max(_r2(c[m] * fs) - tk * _ticks(_vol5(v, m, qty)) * tick, 0.0)
                return E_, float(c[m]), real_e, real_x, ef, m, R_TIME, peak
        m += 1
    if not tnext and m == tend and m < end:
        real_x = max(_r2(last * fs) - tk * _ticks(_vol5(v, m, qty)) * tick, 0.0)
        return E_, last, real_e, real_x, ef, m, R_MISSING, peak
    xr = end
    rs = R_FX if (fx >= 0 and fx < sq) else R_SQ
    if pend_time:
        rs = R_TIME
    px = o[xr] if (xr < n and o[xr] == o[xr]) else nan
    if not (px == px):
        for j in range(xr + 1, min(xr + 4, n)):
            if o[j] == o[j]:
                px = o[j]
                break
    if not (px == px):
        px = last
        rs = R_MISSING
    real_x = max(_r2(px * fs) - tk * _ticks(_vol5(v, xr - 1, qty)) * tick, 0.0)
    return E_, px, real_e, real_x, ef, xr, rs, peak


# ------------------------------------------------------------------------------------------------ exit sets (pure)
X1_ARM, X1_GAP = 1000.0, 500.0           # Rs a lot (R29 X1)
EXIT_IDS = ("APP", "X1", "X4", "HYB", "X1BE")


def exit_spec(name: str, own: dict) -> dict:
    """The simulator's settings for one exit set. own: the arm's exits as a dict (stop, steps (array), tmax, need, cstop,
    lock: 'L500' / 'LBE'). Returns dict(stop, steps, tmax, need, cstop, be_x, lock, tr, tnext, stop_real, fx).
      APP   the arm's own exits + breakeven at +10% + its step lock (V5)
      HYB   APP with the step lock replaced by X1's trail
      X1    -30% on the real fill, X1 trail, 60 min (next open), no arm exit
      X4    -40% on the real fill, 30 min (next open)
      X1BE  X1 + the breakeven at +10%"""
    if name in ("APP", "HYB"):
        return dict(stop=own["stop"], steps=own["steps"], tmax=own["tmax"], need=own["need"], cstop=own["cstop"],
                    be_x=0.10, lock=own["lock"] if name == "APP" else "", tr=name == "HYB", tnext=False,
                    stop_real=False, fx=True)
    if name in ("X1", "X1BE"):
        return dict(stop=0.30, steps=NOSTEPS, tmax=60, need=-1.0, cstop=-1.0, be_x=0.10 if name == "X1BE" else 0.0,
                    lock="", tr=True, tnext=True, stop_real=True, fx=False)
    if name == "X4":
        return dict(stop=0.40, steps=NOSTEPS, tmax=30, need=-1.0, cstop=-1.0, be_x=0.0, lock="", tr=False, tnext=True,
                    stop_real=True, fx=False)
    raise ValueError(name)
