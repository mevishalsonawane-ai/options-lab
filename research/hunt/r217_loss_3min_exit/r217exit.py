"""R217 exit overlay (PREREG.md "The new exit"): "sell the trade once it has been in loss for N minutes", added on top of a
strategy's own exit by truncating its baseline trade.

A minute is "in loss" when its close (the last traded price carried over a minute with no trade; before any close, the
raw fill price) is below the threshold: the real fill (variant L) or the premium whose sale at that close nets Rs 0 after
the round trip's charges (variant N, "net"). After N such minutes in a row (the fill minute's close is the first), the
trade is sold at the next minute's open as a market sale (open x FS less tk x the half-spread ticks of the volume up to
the minute before; a missing open: the last close before it), r206sim.hold_exit's rule with the cost level passed in.
The trigger acts only while the baseline trade is still open at the N-th close (t < the baseline exit row): a stop, lock
or target inside minute t, or a time stop at its close, comes first; the sale at t + 1's open comes before anything in
minute t + 1. So the combined trade is the baseline trade cut at t + 1.

Pure numpy (no numba), so one process serves both cost levels. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (HUNT / "r206_r52_enhance",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r206cfg  # noqa: E402,F401  (puts research/ on the path for obuy.costs, which r206sim's charges use)

TICK = 0.05
# (FS, tk) of each cost level: the primary 2x = R186 SLIP2 with 2 x ticks; 1x = SLIP1 with 1 x ticks
SALE = {"s2": (0.999, 2.0), "1x": (0.9995, 1.0), "r207": (0.9995, 2.0)}
VARIANTS = {"L2": (2, "fill"), "L3": (3, "fill"), "L5": (5, "fill"), "L10": (10, "fill"), "N3": (3, "net")}
PRIMARY = "L3"
NEIGHBOURS = ("L2", "L5")


def _r2(x: float) -> float:
    return float(np.round(x * 100.0) / 100.0)


def _ticks(v_lots: float) -> float:
    if v_lots >= 20.0:
        return 1.0
    if v_lots > 0.0:
        return 2.0
    return 4.0


def _vol5(v: np.ndarray, r: int, qty: float) -> float:
    s = 0.0
    for j in range(max(r - 4, 0), r + 1):
        if j >= 0 and v[j] == v[j]:
            s += v[j]
    return s / qty


def trigger_minute(c: np.ndarray, ef: int, xr: int, raw_e: float, thr: float, n: int) -> int:
    """The minute t (ef <= t < xr) whose close completes the n-th minute in a row in loss, or -1."""
    last, run = float(raw_e), 0
    for m in range(ef, xr):
        if c[m] == c[m]:
            last = float(c[m])
        run = run + 1 if last < thr else 0
        if run >= n:
            return m
    return -1


def sale_at(C: np.ndarray, ef: int, row: int, qty: float, fs: float, tk: float) -> float:
    """The market sale at the open of `row` (a missing open: the last close in ef .. row - 1, else the fill's open)."""
    o, c, v = C[0], C[3], C[4]
    px = float(o[row]) if row < o.shape[0] and o[row] == o[row] else np.nan
    if px != px:
        for j in range(row - 1, ef - 1, -1):
            if c[j] == c[j]:
                px = float(c[j])
                break
        if px != px:
            px = float(o[ef])
    return max(_r2(px * fs) - tk * _ticks(_vol5(v, row - 1, qty)) * TICK, 0.0)


def net_zero_premium(real_e, qty, dn, bse) -> np.ndarray:
    """X with (X - fill) x qty = the round trip's charges (buy at the fill, sale at X), per row (6 fixed-point steps)."""
    import r206sim as S6
    real_e = np.asarray(real_e, float)
    x = real_e.copy()
    for _ in range(6):
        x = real_e + S6.round_trip(real_e, x, qty, dn, bse) / np.asarray(qty, float)
    return x


def overlay(P: np.ndarray, ef, xr, real_e, net0, qty, dn, bse, cost: str, variant: str) -> dict:
    """Apply the variant to every filled row. P: (n, 5, 375) the bought contract's minutes. Returns net (the combined
    trade's net), xr (its exit row), cut (bool), t (trigger minute or -1), real_x of the cut rows (NaN otherwise)."""
    import r206sim as S6
    n_min, kind = VARIANTS[variant]
    fs, tk = SALE[cost]
    n = len(ef)
    ef, xr = np.asarray(ef, int), np.asarray(xr, int)
    real_e, net0 = np.asarray(real_e, float), np.asarray(net0, float)
    qty, dn, bse = np.asarray(qty, float), np.asarray(dn, np.int64), np.asarray(bse, bool)
    ok = np.isfinite(net0) & (ef >= 0)
    thr = real_e.copy()
    if kind == "net":
        thr = np.where(ok, net_zero_premium(np.where(ok, real_e, 1.0), qty, dn, bse), np.nan)
    t = np.full(n, -1)
    rx = np.full(n, np.nan)
    for i in np.flatnonzero(ok):
        C = P[i]
        tt = trigger_minute(C[3], int(ef[i]), int(xr[i]), float(C[0, ef[i]]), float(thr[i]), n_min)
        if tt >= 0:
            t[i] = tt
            rx[i] = sale_at(C, int(ef[i]), tt + 1, float(qty[i]), fs, tk)
    cut = t >= 0
    net = net0.copy()
    if cut.any():
        net[cut] = S6.net(real_e[cut], rx[cut], qty[cut], dn[cut], bse[cut])
    xr_new = np.where(cut, t + 1, xr)
    return dict(net=net, xr=xr_new, cut=cut, t=t, real_x=rx)


def net_if_sold(P: np.ndarray, rows, ef, xr, real_e, qty, dn, bse, cost: str, hmax: int) -> np.ndarray:
    """(len(rows), hmax + 1): the net of each row sold at the open of ef + h (h = 1 .. hmax) while the baseline trade is
    still open at the close of ef + h - 1 (ef + h - 1 < xr); NaN otherwise. For the random-exit twins."""
    import r206sim as S6
    fs, tk = SALE[cost]
    rows = np.asarray(rows, int)
    out = np.full((len(rows), hmax + 1), np.nan)
    for h in range(1, hmax + 1):
        live = (ef[rows] + h - 1) < xr[rows]
        if not live.any():
            continue
        rr = rows[live]
        px = np.array([sale_at(P[i], int(ef[i]), int(ef[i]) + h, float(qty[i]), fs, tk) for i in rr])
        out[np.flatnonzero(live), h] = S6.net(real_e[rr], px, qty[rr], dn[rr], bse[rr])
    return out


# ------------------------------------------------------------------------------------------------ the reference (tests)
def reference_sim(C, e, sq, stop_f, rs_arm, rs_step, tmax, qty, tk, fb, fs, fst, n_min=0, thr_mode="fill", thr_abs=None):
    """A plain-Python, minute-by-minute copy of r207sim.simulate (stop_f, rupee step lock, time stop, no target / ladder /
    trail / no-progress, Amendment C) with the loss exit inserted after the minute's own checks: (real_e, real_x, ef, xr,
    reason). For test_r217.py only: the overlay must equal it."""
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            ef = j
            break
    if ef < 0:
        return np.nan, np.nan, -1, -1, "nofill"
    E_ = float(o[ef])
    real_e = _r2(E_ * fb) + tk * _ticks(_vol5(v, ef - 1, qty)) * TICK
    thr = real_e if thr_abs is None else thr_abs
    stop = E_ * (1.0 - stop_f) if stop_f >= 0 else -1.0
    lock, peak, last = -1.0, E_, E_
    tend = ef + tmax - 1
    lastc, run = E_, 0
    m = ef
    while m < sq:
        if c[m] == c[m]:
            lastc = float(c[m])
        if not (l[m] == l[m]):
            if m == tend:
                break
            run = run + 1 if lastc < thr else 0
            if n_min > 0 and run >= n_min:
                return real_e, sale_at(C, ef, m + 1, qty, fs, tk), ef, m + 1, "loss"
            m += 1
            continue
        lvl = stop if stop >= lock else lock
        if lvl > 0 and l[m] <= lvl:
            px = o[m] if (o[m] == o[m] and o[m] < lvl) else lvl
            return real_e, max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, "stop"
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
            return real_e, max(_r2(c[m] * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, "time"
        run = run + 1 if lastc < thr else 0
        if n_min > 0 and run >= n_min:
            return real_e, sale_at(C, ef, m + 1, qty, fs, tk), ef, m + 1, "loss"
        m += 1
    if m == tend and m < sq:
        return real_e, max(_r2(last * fs) - tk * _ticks(_vol5(v, m, qty)) * TICK, 0.0), ef, m, "missing"
    xr = sq
    px = o[xr] if (xr < o.shape[0] and o[xr] == o[xr]) else np.nan
    if px != px:
        for j in range(xr + 1, min(xr + 4, o.shape[0])):
            if o[j] == o[j]:
                px = o[j]
                break
    if px != px:
        px = last
    return real_e, max(_r2(px * fs) - tk * _ticks(_vol5(v, xr - 1, qty)) * TICK, 0.0), ef, xr, "squareoff"
