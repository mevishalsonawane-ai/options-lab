"""R197 Suite B features (PREREG.md): causal features of one R72 trade from the traded index's minutes up to its signal
minute t (the signal bar's last minute, entry row - 1), its earlier sessions, and India VIX up to t. Pure numpy.

`features` takes the WHOLE day dictionary and slices it itself, so the look-ahead guard in test_r197.py can change every
minute after t (and every later day) and check that no feature moves. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import math

import numpy as np

import r195rules as RR
import r196rules as R

N = 375
UNDS4 = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
NAMES = ["ret1", "ret3", "ret6", "ret12", "day_move", "gap", "bar_range_atr", "body", "opp_wick", "brk", "atr_pct",
         "rv30", "ext_atr", "room_atr", "prev_range", "minute", "side", "dte", "dte0", "vix", "vix_chg"] + \
        [f"is_{u}" for u in UNDS4]
DTE_CAP = 6


def _bars(rows: np.ndarray, upto: int):
    """5-minute bars (o, h, l, c arrays) from a (375, 4) OHLC day array, minutes 0..upto only."""
    m = np.arange(min(upto + 1, N))
    a = rows[: upto + 1]
    ok = np.isfinite(a[:, 3])
    if not ok.any():
        e = np.zeros(0)
        return e, e, e, e
    _, _, o, h, l, c = R.bars5(np.zeros(ok.sum(), np.int64), m[ok], a[ok, 0], a[ok, 1], a[ok, 2], a[ok, 3])
    return o, h, l, c


def features(days: dict, order: list, d, t: int, side: str, brk, dte, und: str, vix_day) -> np.ndarray:
    """days: {day: (375, 4) OHLC minutes (NaN missing)} of the traded index; order: its sessions sorted; d: the trade's day;
    t: the signal minute row; side 'C' / 'P'; brk: the list's break strength; dte: trading DTE or None; vix_day: (375,)
    VIX closes of day d or None. Only rows <= t of day d and earlier sessions are read."""
    s = 1.0 if side == "C" else -1.0
    i = order.index(d)
    prev = days[order[i - 1]] if i > 0 else None
    cur = days[d]
    po, ph, pl, pc = _bars(prev, N - 1) if prev is not None else (np.zeros(0),) * 4
    co, chh, cl, cc = _bars(cur, t)
    O, H, L, C = (np.r_[a, b] for a, b in ((po, co), (ph, chh), (pl, cl), (pc, cc)))
    nan = float("nan")
    f = dict.fromkeys(NAMES, nan)
    if len(C) >= 2:
        for k in (1, 3, 6, 12):
            if len(C) > k:
                f[f"ret{k}"] = s * (C[-1] / C[-1 - k] - 1.0) * 100
        tr = np.maximum(H[1:] - L[1:], np.maximum(abs(H[1:] - C[:-1]), abs(L[1:] - C[:-1])))[-14:]
        atr = float(tr.mean()) if len(tr) else nan
        f["atr_pct"] = atr / C[-1] * 100
        rng = H[-1] - L[-1]
        f["bar_range_atr"] = rng / atr if atr > 0 else nan
        f["body"] = s * (C[-1] - O[-1]) / rng if rng > 0 else 0.0
        f["opp_wick"] = RR.opposing_wick(O[-1], H[-1], L[-1], C[-1], int(s))
        if len(cc):
            dh, dl = float(np.max(chh)), float(np.min(cl))
            ext = (C[-1] - dl) if s > 0 else (dh - C[-1])
            room = (dh - C[-1]) if s > 0 else (C[-1] - dl)
            f["ext_atr"] = ext / atr if atr > 0 else nan
            f["room_atr"] = room / atr if atr > 0 else nan
    cur_t = cur[: t + 1]
    ok = np.isfinite(cur_t[:, 3])
    if ok.any():
        first_open = cur_t[ok][0, 0]
        last = cur_t[ok][-1, 3]
        f["day_move"] = s * (last / first_open - 1.0) * 100
        if prev is not None and np.isfinite(prev[:, 3]).any():
            pcl = prev[np.isfinite(prev[:, 3])][-1, 3]
            f["gap"] = s * (first_open / pcl - 1.0) * 100
        cl_ = cur_t[ok, 3]
        r = np.diff(np.log(cl_))[-30:]
        f["rv30"] = float(r.std(ddof=1) * math.sqrt(N) * 100) if len(r) >= 5 else nan
    if prev is not None and np.isfinite(prev[:, 3]).any():
        pv = prev[np.isfinite(prev[:, 3])]
        f["prev_range"] = (np.max(pv[:, 1]) - np.min(pv[:, 2])) / pv[-1, 3] * 100
    f["brk"] = nan if brk is None else float(brk)
    f["minute"] = float(t)
    f["side"] = s
    f["dte"] = float(DTE_CAP if dte is None else min(int(dte), DTE_CAP))
    f["dte0"] = 1.0 if dte == 0 else 0.0
    if vix_day is not None:
        v = vix_day[: t + 1]
        v = v[np.isfinite(v)]
        if len(v):
            f["vix"] = float(v[-1])
            f["vix_chg"] = float(v[-1] / v[0] - 1.0) * 100
    for u in UNDS4:
        f[f"is_{u}"] = 1.0 if und == u else 0.0
    return np.array([f[k] for k in NAMES], float)
