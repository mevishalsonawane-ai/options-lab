"""R218 signals (PREREG.md): each family's scan over one day's index minutes. Signal source: the index only.

Every scan takes the day's (4, 375) O H L C index array (rows from 09:15) and returns an (k, 2) int array of (decision row
t, side +1 = buy CE / -1 = buy PE) in time order. A decision at row t reads rows <= t only (test_r218.py and the study's
scramble check); the trade fills from row t + 1 (never at the signal close). Numba. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import numpy as np
from numba import njit

ORB_END = 164        # decisions up to the close of 11:59 (12:00)
PDH_FIRST, PDH_END = 5, 224          # 09:20 - 13:00
VWAP_FIRST = 29                      # 09:45
LAST = 314                           # 14:30


@njit(cache=True)
def scan_orb(a, n_or, conf5):
    O, H, L, C = a[0], a[1], a[2], a[3]
    out = np.zeros((1, 2), np.int64)
    hi, lo, seen = -1e18, 1e18, 0
    for j in range(n_or):
        if H[j] == H[j] and L[j] == L[j]:
            hi = max(hi, H[j])
            lo = min(lo, L[j])
            seen += 1
    if seen < n_or // 2:
        return out[:0]
    for t in range(n_or, ORB_END + 1):
        if conf5 and (t % 5) != 4:
            continue
        c = C[t]
        if not (c == c):
            continue
        if c > hi:
            out[0, 0], out[0, 1] = t, 1
            return out
        if c < lo:
            out[0, 0], out[0, 1] = t, -1
            return out
    return out[:0]


@njit(cache=True)
def scan_mom(a, t, theta):
    O, H, L, C = a[0], a[1], a[2], a[3]
    out = np.zeros((1, 2), np.int64)
    op = np.nan
    for j in range(t + 1):
        if O[j] == O[j]:
            op = O[j]
            break
    c = C[t]
    if not (op == op) or not (c == c):
        return out[:0]
    hi, lo = -1e18, 1e18
    for j in range(t + 1):
        if H[j] == H[j]:
            hi = max(hi, H[j])
        if L[j] == L[j]:
            lo = min(lo, L[j])
    if not (hi > lo):
        return out[:0]
    mv = c / op - 1.0
    pos = (c - lo) / (hi - lo)
    if mv >= theta and pos >= 0.7:
        out[0, 0], out[0, 1] = t, 1
        return out
    if mv <= -theta and pos <= 0.3:
        out[0, 0], out[0, 1] = t, -1
        return out
    return out[:0]


@njit(cache=True)
def twap(a):
    """The VWAP proxy: running mean of (H + L + C) / 3 over the day's minutes so far (the index has no volume)."""
    H, L, C = a[1], a[2], a[3]
    n = C.shape[0]
    out = np.full(n, np.nan)
    s, k = 0.0, 0
    for j in range(n):
        if H[j] == H[j] and L[j] == L[j] and C[j] == C[j]:
            s += (H[j] + L[j] + C[j]) / 3.0
            k += 1
        if k > 0:
            out[j] = s / k
    return out


@njit(cache=True)
def scan_vwap(a, m, end):
    C = a[3]
    vw = twap(a)
    out = np.zeros((2, 2), np.int64)
    k = 0
    for t in range(VWAP_FIRST, end + 1):
        if (t % 5) != 4 or t - m < 0:
            continue
        c = C[t]
        if not (c == c) or not (vw[t] == vw[t]):
            continue
        below, above, ok = True, True, True
        for j in range(t - m, t):
            if not (C[j] == C[j]) or not (vw[j] == vw[j]):
                ok = False
                break
            if C[j] > vw[j]:
                below = False
            if C[j] < vw[j]:
                above = False
        if not ok:
            continue
        if c > vw[t] and below:
            out[k, 0], out[k, 1] = t, 1
            k += 1
        elif c < vw[t] and above:
            out[k, 0], out[k, 1] = t, -1
            k += 1
        if k == 2:
            break
    return out[:k]


@njit(cache=True)
def scan_pdh(a, pdh, pdl, b, conf5):
    C = a[3]
    out = np.zeros((2, 2), np.int64)
    if not (pdh == pdh) or not (pdl == pdl):
        return out[:0]
    up, dn = pdh * (1.0 + b), pdl * (1.0 - b)
    k = 0
    step = 5 if conf5 else 1
    for t in range(PDH_FIRST, PDH_END + 1):
        if conf5 and (t % 5) != 4:
            continue
        c, p = C[t], C[t - step]
        if not (c == c) or not (p == p):
            continue
        if c > up and p <= up:
            out[k, 0], out[k, 1] = t, 1
            k += 1
        elif c < dn and p >= dn:
            out[k, 0], out[k, 1] = t, -1
            k += 1
        if k == 2:
            break
    return out[:k]


# ------------------------------------------------------------------------------------------------ the families' entries
ENTRIES = {
    "ORB": [dict(n_or=n, conf5=c) for n in (15, 30) for c in (0, 1)],
    "MOM": [dict(t=t, theta=th) for t in (59, 119) for th in (0.003, 0.005)],
    "VWAP": [dict(m=m, end=e) for m in (15, 30) for e in (164, 284)],
    "PDH": [dict(b=b, conf5=c) for b in (0.0, 0.001) for c in (0, 1)],
}
# each entry's parameter axes (for the neighbour check): position of each value on its axis
AXES = {"ORB": (("n_or", (15, 30)), ("conf5", (0, 1))), "MOM": (("t", (59, 119)), ("theta", (0.003, 0.005))),
        "VWAP": (("m", (15, 30)), ("end", (164, 284))), "PDH": (("b", (0.0, 0.001)), ("conf5", (0, 1)))}


def scan(fam: str, a: np.ndarray, p: dict, pdh=np.nan, pdl=np.nan) -> np.ndarray:
    if fam == "ORB":
        return scan_orb(a, p["n_or"], p["conf5"])
    if fam == "MOM":
        return scan_mom(a, p["t"], p["theta"])
    if fam == "VWAP":
        return scan_vwap(a, p["m"], p["end"])
    if fam == "PDH":
        return scan_pdh(a, pdh, pdl, p["b"], p["conf5"])
    raise KeyError(fam)


def window(fam: str, p: dict) -> tuple:
    """The family's entry window (first, last decision row): the twins draw their minute from it."""
    if fam == "ORB":
        return p["n_or"], ORB_END
    if fam == "MOM":
        return p["t"], p["t"]
    if fam == "VWAP":
        return VWAP_FIRST, p["end"]
    if fam == "PDH":
        return PDH_FIRST, PDH_END
    return 5, LAST
