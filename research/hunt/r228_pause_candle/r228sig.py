"""R228 signals (PREREG.md): the "Pause Candle" pattern on the index's 3 / 5 / 15-minute bars. Signal source: the index.

`scan(ctx, tf, rev, run, k)` returns every breakout of one setting over all of ctx's days:
    i (day), t (decision row = the breakout bar's last minute), side (+1 buy CE / -1 buy PE), b (breakout bar),
    level (the natural stop: the pause bar's low for a CE, its high for a PE), close (the breakout bar's close),
    dist (|close - level|, index points).

The pattern (PREREG.md "The pattern, made concrete"): after a reversal (rev), a run of n same-colour bars (n in the run
set, counted within today), exactly one opposite bar (the pause), then the very next bar closes beyond the pause bar's
high / low and is not itself of the pause's colour; a breakout bar whose range is > k x the mean range of the 20 bars
before it is skipped. A decision at bar q reads bars <= q only (EMA20, swings and the average range are causal on the
continuous series, like a chart); the trade fills from the next minute (never the signal close).

Bars, EMA and swings are R220's (`r220ind.Bars`, `r220ind.ema`, `r220ind.swings`), imported, not copied. Numba.
Plain-English notes, 11 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r220_online_backtest"))
import r220ind as I  # noqa: E402

LAST = I.LAST                      # 314: no entry decided after 14:30
REVS = ("ema", "swing", "flip")
REV_CODE = {"none": -1, "ema": 0, "swing": 1, "flip": 2}   # "none" only for the hand-made tests (not in the grid)
RUNS = {"234": (2, 3, 4), "23": (2, 3), "3": (3,)}
EMA_N, EMA_SIDE, CROSS_BACK = 20, 5, 2      # EMA20; 5 bars on the other side; the cross up to 2 bars before the run
SWING_S = 2                                 # 5-bar fractal
AVG_N, AVG_MIN = 20, 15                     # the size filter's average: the 20 bars before q (at least 15 non-empty)
FIRST_Q = 3                                 # the earliest breakout bar of a day (2-bar run + pause before it)


def colours(B: I.Bars) -> np.ndarray:
    """+1 green, -1 red, 0 doji or empty bar, on B's (nd, nb) grid."""
    with np.errstate(invalid="ignore"):
        col = np.where(B.c > B.o, 1, np.where(B.c < B.o, -1, 0))
    col[~B.valid] = 0
    return col.astype(np.int64)


def avg_range(B: I.Bars) -> np.ndarray:
    """Mean range of the AVG_N bars before each bar on the continuous series (empty bars skipped, >= AVG_MIN needed)."""
    r = np.where(B.valid, B.h - B.l, np.nan).reshape(-1)
    m = pd.Series(r).rolling(AVG_N, min_periods=AVG_MIN).mean().shift(1).to_numpy()
    return m.reshape(B.shape)


class Feats:
    """The per-timeframe inputs of the scan (flat continuous arrays), built once per (ctx, tf)."""

    def __init__(self, ctx: I.Ctx, tf: int):
        B = ctx.bars(tf)
        self.B, self.nb, self.end = B, B.nb, B.end.astype(np.int64)
        self.col = colours(B).reshape(-1)
        self.o, self.h, self.l, self.c = (np.ascontiguousarray(a.reshape(-1)) for a in (B.o, B.h, B.l, B.c))
        self.fc = np.ascontiguousarray(B.fc, dtype=float)
        self.ema = np.ascontiguousarray(I.ema(B.fc, EMA_N), dtype=float)
        sw = I.swings(np.ascontiguousarray(B.fh, dtype=float), np.ascontiguousarray(B.fl, dtype=float), SWING_S)
        self.sh1, self.sh2, self.sl1, self.sl2 = sw[0], sw[2], sw[4], sw[6]
        self.avgr = avg_range(B).reshape(-1)
        self.nd = B.shape[0]


@njit(cache=True)
def _flip_ok(col, base, jb, d):
    """Run flip: before bar jb today, the most recent maximal run of 2+ has colour -d, and no earlier run of 2+ of colour
    d followed a run of 2+ of colour -d (the day's first flip that way)."""
    seq = np.zeros(jb + 1, np.int64)
    ns = 0
    cur, ln = 0, 0
    for b in range(jb):
        x = col[base + b]
        if x != 0 and x == cur:
            ln += 1
        else:
            if cur != 0 and ln >= 2:
                seq[ns] = cur
                ns += 1
            cur, ln = x, 1
    if cur != 0 and ln >= 2:
        seq[ns] = cur
        ns += 1
    if ns == 0 or seq[ns - 1] != -d:
        return False
    for z in range(1, ns):
        if seq[z - 1] == -d and seq[z] == d:
            return False
    return True


@njit(cache=True)
def _scan(col, o, h, l, c, fc, ema, sh1, sh2, sl1, sl2, avgr, end, nd, nb, rev, allowed, k, last):
    cap = nd * nb
    oi = np.zeros(cap, np.int64)
    ot = np.zeros(cap, np.int64)
    osd = np.zeros(cap, np.int64)
    ob = np.zeros(cap, np.int64)
    olv = np.zeros(cap)
    ocl = np.zeros(cap)
    m = 0
    for i in range(nd):
        base = i * nb
        for q in range(3, nb):
            if end[q] > last:
                break
            f = base + q
            p = f - 1
            cp = col[p]
            if cp == 0:
                continue
            d = -cp
            n = 0
            bx = q - 2
            while bx >= 0 and col[base + bx] == d:
                n += 1
                bx -= 1
            if n >= allowed.shape[0] or not allowed[n]:
                continue
            if col[f] == cp:                       # a second opposite candle: invalid
                continue
            if not (c[f] == c[f]) or not (h[f] == h[f]) or not (l[f] == l[f]):
                continue
            if d > 0:
                if not (c[f] > h[p]):              # closed back inside, or no break
                    continue
            else:
                if not (c[f] < l[p]):
                    continue
            if k > 0:
                a = avgr[f]
                if not (a == a) or a <= 0:
                    continue
                if (h[f] - l[f]) > k * a:          # an unusually large breakout candle
                    continue
            j = p - n                              # the run's first bar (flat)
            ok = False
            if rev < 0:
                ok = True
            elif rev == 0:
                r = p - 1
                if ema[r] == ema[r] and ((d > 0 and fc[r] > ema[r]) or (d < 0 and fc[r] < ema[r])):
                    for x in range(max(j - 2, 5), p):
                        if not (ema[x] == ema[x]):
                            continue
                        if not ((d > 0 and fc[x] > ema[x]) or (d < 0 and fc[x] < ema[x])):
                            continue
                        good = True
                        for y in range(x - 5, x):
                            if not (ema[y] == ema[y]):
                                good = False
                                break
                            if (d > 0 and fc[y] > ema[y]) or (d < 0 and fc[y] < ema[y]):
                                good = False
                                break
                        if good:
                            ok = True
                            break
            elif rev == 1:
                for x in range(max(j - 2, 1), p):
                    if d > 0:
                        s1, s2 = sh1[x - 1], sh2[x - 1]
                        if s1 == s1 and s2 == s2 and s1 < s2 and fc[x] > s1 and fc[x - 1] <= s1:
                            ok = True
                            break
                    else:
                        s1, s2 = sl1[x - 1], sl2[x - 1]
                        if s1 == s1 and s2 == s2 and s1 > s2 and fc[x] < s1 and fc[x - 1] >= s1:
                            ok = True
                            break
            else:
                ok = _flip_ok(col, base, q - 1 - n, d)
            if not ok:
                continue
            oi[m], ot[m], osd[m], ob[m] = i, end[q], d, q
            olv[m] = l[p] if d > 0 else h[p]
            ocl[m] = c[f]
            m += 1
    return oi[:m], ot[:m], osd[:m], ob[:m], olv[:m], ocl[:m]


def scan_feats(F: Feats, rev: str, run: str, k, last: int = LAST) -> dict:
    allowed = np.zeros(8, np.bool_)
    for n in RUNS[run]:
        allowed[n] = True
    kk = -1.0 if k is None else float(k)
    i, t, sd, b, lv, cl = _scan(F.col, F.o, F.h, F.l, F.c, F.fc, F.ema, F.sh1, F.sh2, F.sl1, F.sl2, F.avgr, F.end,
                                F.nd, F.nb, REV_CODE[rev], allowed, kk, last)
    return dict(i=i, t=t, side=sd, b=b, level=lv, close=cl, dist=np.abs(cl - lv))


def scan(ctx: I.Ctx, tf: int, rev: str, run: str, k, last: int = LAST) -> dict:
    return scan_feats(Feats(ctx, tf), rev, run, k, last)


def window(tf: int) -> tuple:
    """The entry window (first, last decision row) the twins draw from: the end of today's 4th bar to 14:30."""
    return FIRST_Q * tf + tf - 1, LAST


@njit(cache=True)
def nat_rows(L, H, i, start, side, level, out):
    """The natural stop's sale row: the first minute r >= start (the fill-from minute) whose index LOW (CE) / HIGH (PE)
    touches the level; the option is sold at the open of r + 1. -1: never touched today."""
    n = L.shape[1]
    for k in range(len(i)):
        out[k] = -1
        for r in range(start[k], n):
            if side[k] > 0:
                x = L[i[k], r]
                if x == x and x <= level[k]:
                    out[k] = r + 1
                    break
            else:
                x = H[i[k], r]
                if x == x and x >= level[k]:
                    out[k] = r + 1
                    break
