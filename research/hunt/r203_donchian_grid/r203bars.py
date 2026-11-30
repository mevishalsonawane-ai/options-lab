"""R203 bars and Donchian breaks for any timeframe TF and lookback N (PREREG.md + Amendment A2 / A3).

r196rules.bars5 generalised to TF minutes (09:15-anchored, one continuous series across sessions), the channel of the
previous N bars (r72rules.Panel's rule: NaN-propagating max / min of bars i-N .. i-1, a break needs i >= N), the raw breaks
with their entry rows (er = TF * (b + 1), kept 09:20 - 15:10), and G2's higher-timeframe mid-line filter.

Every function reads bars 0..i only for a break at bar i (tested by a scramble). Signal source: the index's own bars.
Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HUNT = ROOT / "research" / "hunt"
sys.path.insert(0, str(HUNT / "r200_overnight" / "r51"))
import r51data as R51  # noqa: E402  (R200: the data eras, option loaders and R199's r72data as R51.R)

R = R51.R
N_ROWS = 375
FIRST_ENTRY_ROW, LAST_ENTRY_ROW = 5, 355
UNDS = R51.UNDS
CACHE = Path(os.environ.get("R203_OUT", str(R.CACHE / "r203"))).expanduser()


# ------------------------------------------------------------------------------------------------ bars
def bars_tf(day, m, o, h, l, c, tf: int):
    """TF-minute bars of one index from its minutes (day ordinal, row m = 09:15 + m, sorted by day then m): bar b = rows
    tf*b .. tf*b + tf - 1 with at least one printed close; open = the first printed minute's open, high / low over the
    minutes (NaN ignored), close = the last printed close. Returns (day, b, o, h, l, c), oldest first. tf = 5 is
    r196rules.bars5 exactly."""
    day, m = np.asarray(day), np.asarray(m)
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    ok = np.isfinite(c) & (m >= 0) & (m < N_ROWS)
    day, m, o, h, l, c = day[ok], m[ok], o[ok], h[ok], l[ok], c[ok]
    if not len(day):
        e = np.zeros(0)
        return np.zeros(0, np.int64), np.zeros(0, np.int64), e, e, e, e
    b = m // tf
    key = day.astype(np.int64) * 1000 + b
    starts = np.r_[0, np.flatnonzero(np.diff(key)) + 1]
    ends = np.r_[starts[1:], len(key)]
    D = day[starts].astype(np.int64)
    B = b[starts].astype(np.int64)
    O = o[starts]
    with np.errstate(invalid="ignore"):
        H = np.fmax.reduceat(h, starts)
        L = np.fmin.reduceat(l, starts)
    C = c[ends - 1]
    return D, B, O, H, L, C


def channel(H, L, n: int):
    """chi[i] = max(H[i-n:i]), clo[i] = min(L[i-n:i]) (NaN where i < n or a NaN is in the window, as Panel's .max())."""
    T = len(H)
    chi, clo = np.full(T, np.nan), np.full(T, np.nan)
    if T > n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        chi[n:] = sw(np.asarray(H, float), n)[:T - n].max(axis=1)
        clo[n:] = sw(np.asarray(L, float), n)[:T - n].min(axis=1)
    return chi, clo


def flags(bars, n: int):
    """(up, dn) per bar: close strictly beyond the previous n bars' extreme (r72rules.Panel's up / dn)."""
    D, B, O, H, L, C = bars
    chi, clo = channel(H, L, n)
    idx = np.arange(len(C)) >= n
    with np.errstate(invalid="ignore"):
        up = np.nan_to_num(C > chi).astype(bool) & idx
        dn = np.nan_to_num(C < clo).astype(bool) & idx
    return up, dn


def breaks(bars, tf: int, n: int, first: date | None = None, last: date | None = None) -> dict:
    """Raw breaks of one index: arrays bar_i, day, er (entry row), t (signal row), s (+1 call / -1 put), sorted by day,
    er, side (calls before puts on the same bar, as R200 sorts C < P). Entry rows 5 - 355 only."""
    D, B = bars[0], bars[1]
    up, dn = flags(bars, n)
    i_up, i_dn = np.flatnonzero(up), np.flatnonzero(dn)
    bi = np.r_[i_up, i_dn].astype(np.int64)
    s = np.r_[np.ones(len(i_up), np.int64), -np.ones(len(i_dn), np.int64)]
    d = D[bi].astype(np.int64)
    er = (tf * (B[bi] + 1)).astype(np.int64)
    keep = (er >= FIRST_ENTRY_ROW) & (er <= LAST_ENTRY_ROW)
    if first is not None:
        keep &= d >= first.toordinal()
    if last is not None:
        keep &= d <= last.toordinal()
    bi, s, d, er = bi[keep], s[keep], d[keep], er[keep]
    o = np.lexsort((-s, er, d))
    return dict(bar_i=bi[o], day=d[o], er=er[o], t=er[o] - 1, s=s[o])


# ------------------------------------------------------------------------------------------------ G2 filter
def htf_agree(hbars, htf: int, nh: int, day, er, s) -> np.ndarray:
    """G2 (Amendment A3): for each break (day, entry row er, side s), is the last closed HTF bar's close strictly beyond the
    mid-line of the nh HTF bars before it, in the break's direction? The last closed bar is the latest bar of the series
    ending before er (htf * (b + 1) <= er today, else an earlier session's). Unknown (no such bar, warm-up) is False."""
    HD, HB, HO, HH, HL, HC = hbars
    chi, clo = channel(HH, HL, nh)
    mid = (chi + clo) / 2.0
    end_key = HD.astype(np.int64) * 1000 + htf * (HB.astype(np.int64) + 1)     # the row after the bar's last row
    q = np.asarray(day, np.int64) * 1000 + np.asarray(er, np.int64)
    j = np.searchsorted(end_key, q, side="right") - 1                           # latest bar with end <= er
    out = np.zeros(len(q), bool)
    ok = j >= 0
    jj = j[ok]
    c, md = HC[jj], mid[jj]
    sv = np.asarray(s)[ok]
    with np.errstate(invalid="ignore"):
        agree = np.where(sv > 0, c > md, c < md) & np.isfinite(md)
    out[ok] = agree
    return out


# ------------------------------------------------------------------------------------------------ inputs
def minutes(unds=UNDS) -> dict:
    """{und: (day, m, o, h, l, c)} index minutes over R198's lake and the joined lake (R199 index_minutes_all), cached as
    npz in CACHE (outside git)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for u in unds:
        f = CACHE / f"min_{u}.npz"
        if not f.exists():
            a = R.index_minutes_all(u)
            np.savez(f, d=a[0], m=a[1], o=a[2], h=a[3], l=a[4], c=a[5])
        z = np.load(f)
        out[u] = (z["d"], z["m"], z["o"], z["h"], z["l"], z["c"])
    return out
