"""R220 building blocks (PREREG.md): the index context, bars built from 1-minute index rows, causal indicators, and the
helpers that turn signal masks into entries with their index exits.

Every indicator runs on one continuous series per index (all sessions in a row, like a chart), so it is causal by
construction: a value at a bar reads that bar and earlier bars only. Bars of tf minutes start at 09:15 each day and never
straddle two sessions; a bar's decision row is its last minute (its close is known at the end of that minute) and the
trade fills from the next minute's open. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
from numba import njit

N = 375
SENSEX_X = 3.3           # "points on NIFTY" turned into SENSEX points (SENSEX / NIFTY ~ 3.27 - 3.35 over 2021 - 2026)


def row(hhmm: str) -> int:
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m - 555


def dec(hhmm: str) -> int:
    """The decision row whose close time is hhmm (the bar or minute ending just before hhmm)."""
    return row(hhmm) - 1


LAST = dec("14:30")      # 314: R218's last decision
RESERVED = {"i", "t", "side", "b", "xrow"}   # an entry's own fields: no level may be stored under these names


# ================================================================================================ the context
class Ctx:
    """One index's minutes (nd, 375) with day-level values and cached bars. `extras` holds the lake context (VIX, OI)
    and `atmvol` the ATM option volume per minute (S105), both (nd, 375), NaN where missing."""

    def __init__(self, idx, days, exp=None, extras=None, und="NIFTY", atmvol=None):
        idx = np.asarray(idx, float)
        self.nd = idx.shape[0]
        self.O, self.H, self.L, self.C = (np.ascontiguousarray(idx[:, k]) for k in range(4))
        self.days = np.asarray(days, np.int64)
        self.exp = np.zeros(self.nd, bool) if exp is None else np.asarray(exp, bool)
        self.x = extras or {}
        self.atmvol = atmvol
        self.und = und
        self.pts = SENSEX_X if und == "SENSEX" else 1.0
        self.dO = _first_valid(self.O)
        self.dC = _last_valid(self.C)
        dH = np.nanmax(np.where(np.isfinite(self.H), self.H, -np.inf), axis=1)
        dL = np.nanmin(np.where(np.isfinite(self.L), self.L, np.inf), axis=1)
        dH[~np.isfinite(dH)] = np.nan
        dL[~np.isfinite(dL)] = np.nan
        self.pH, self.pL, self.pC = _shift1(dH), _shift1(dL), _shift1(self.dC)
        self._dH, self._dL = dH, dL                      # today's full-day values: only ever read shifted (previous days)
        self.wd = np.array([date.fromordinal(int(d)).weekday() for d in self.days])
        self.pwd = _shift1(self.wd.astype(float))
        # running day high / low up to and including each minute (causal)
        self.runH = _run(self.H, np.fmax)
        self.runL = _run(self.L, np.fmin)
        self.twap = _twap(self.H, self.L, self.C)
        self._bars = {}

    def bars(self, tf: int) -> "Bars":
        if tf not in self._bars:
            self._bars[tf] = Bars(self, tf)
        return self._bars[tf]

    def range_hl(self, r0: int, r1: int):
        """High / low of minute rows r0..r1 (inclusive) of each day."""
        h = self.H[:, r0:r1 + 1]
        lo = self.L[:, r0:r1 + 1]
        with np.errstate(all="ignore"):
            hh = np.where(np.isfinite(h).any(1), np.nanmax(np.where(np.isfinite(h), h, -np.inf), 1), np.nan)
            ll = np.where(np.isfinite(lo).any(1), np.nanmin(np.where(np.isfinite(lo), lo, np.inf), 1), np.nan)
        return hh, ll


def _shift1(a):
    out = np.full(a.shape, np.nan)
    out[1:] = a[:-1]
    return out


def _first_valid(a):
    ok = np.isfinite(a)
    j = np.argmax(ok, axis=1)
    out = a[np.arange(a.shape[0]), j]
    out[~ok.any(1)] = np.nan
    return out


def _last_valid(a):
    ok = np.isfinite(a)
    j = a.shape[1] - 1 - np.argmax(ok[:, ::-1], axis=1)
    out = a[np.arange(a.shape[0]), j]
    out[~ok.any(1)] = np.nan
    return out


def _run(a, f):
    out = np.full(a.shape, np.nan)
    cur = np.full(a.shape[0], np.nan)
    for j in range(a.shape[1]):
        cur = f(cur, a[:, j])
        out[:, j] = cur
    return out


def _twap(H, L, C):
    tp = (H + L + C) / 3.0
    ok = np.isfinite(tp)
    s = np.cumsum(np.where(ok, tp, 0.0), axis=1)
    k = np.cumsum(ok, axis=1)
    with np.errstate(all="ignore"):
        return np.where(k > 0, s / np.maximum(k, 1), np.nan)


class Bars:
    """tf-minute bars of every day: o h l c (nd, nb), end (nb,) decision rows, valid (nd, nb); flat views for the
    indicators (`f*`: one continuous series, closes carried forward over empty bars)."""

    def __init__(self, ctx: Ctx, tf: int):
        nd = ctx.nd
        nb = -(-N // tf)
        pad = nb * tf - N

        def rs(a):
            return np.concatenate([a, np.full((nd, pad), np.nan)], 1).reshape(nd, nb, tf)

        O, H, L, C = rs(ctx.O), rs(ctx.H), rs(ctx.L), rs(ctx.C)
        okc = np.isfinite(C)
        self.tf, self.nb = tf, nb
        self.end = np.minimum(np.arange(nb) * tf + tf - 1, N - 1)
        self.start = np.arange(nb) * tf
        with np.errstate(all="ignore"):
            self.h = np.where(np.isfinite(H).any(2), np.nanmax(np.where(np.isfinite(H), H, -np.inf), 2), np.nan)
            self.l = np.where(np.isfinite(L).any(2), np.nanmin(np.where(np.isfinite(L), L, np.inf), 2), np.nan)
        jo = np.argmax(np.isfinite(O), axis=2)
        self.o = np.take_along_axis(O, jo[..., None], 2)[..., 0]
        self.o[~np.isfinite(O).any(2)] = np.nan
        jc = tf - 1 - np.argmax(okc[..., ::-1], axis=2)
        self.c = np.take_along_axis(C, jc[..., None], 2)[..., 0]
        self.c[~okc.any(2)] = np.nan
        self.valid = np.isfinite(self.c) & np.isfinite(self.h) & np.isfinite(self.l) & np.isfinite(self.o)
        fc = pd.Series(self.c.reshape(-1)).ffill().to_numpy()
        self.fc = fc
        self.fo = np.where(np.isfinite(self.o.reshape(-1)), self.o.reshape(-1), fc)
        self.fh = np.where(np.isfinite(self.h.reshape(-1)), self.h.reshape(-1), fc)
        self.fl = np.where(np.isfinite(self.l.reshape(-1)), self.l.reshape(-1), fc)
        self.shape = (nd, nb)

    def grid(self, flat):
        return np.asarray(flat).reshape(self.shape)

    def prev(self, a, k=1):
        """a (nd, nb) shifted back k bars along the continuous series (the previous bar may be yesterday's last)."""
        f = np.asarray(a, float).reshape(-1)
        out = np.full(f.shape, np.nan)
        if k < len(f):
            out[k:] = f[:-k]
        return out.reshape(self.shape)

    def to_minutes(self, vals):
        """For each day and minute row, the value of the last bar COMPLETED by that minute (bar end <= row); before the
        day's first bar ends, the previous day's last bar (continuous series). Used to read a higher timeframe causally."""
        v = np.asarray(vals, float).reshape(self.shape)
        nd = self.shape[0]
        out = np.full((nd, N), np.nan)
        prev_last = np.r_[np.nan, v[:-1, -1]]
        for r in range(N):
            b = (r + 1) // self.tf - 1
            out[:, r] = v[:, b] if b >= 0 else prev_last
        return out


# ================================================================================================ indicators (flat, causal)
def _s(x):
    return pd.Series(np.asarray(x, float))


def ema(x, n):
    return _s(x).ewm(span=n, adjust=False, min_periods=n).mean().to_numpy()


def rma(x, n):
    return _s(x).ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean().to_numpy()


def sma(x, n):
    return _s(x).rolling(n).mean().to_numpy()


def wma(x, n):
    w = np.arange(1, n + 1, dtype=float)
    return _s(x).rolling(n).apply(lambda a: (a * w).sum() / w.sum(), raw=True).to_numpy()


def rstd(x, n):
    return _s(x).rolling(n).std(ddof=0).to_numpy()


def rmax(x, n, lag=0):
    out = _s(x).rolling(n).max()
    return out.shift(lag).to_numpy() if lag else out.to_numpy()


def rmin(x, n, lag=0):
    out = _s(x).rolling(n).min()
    return out.shift(lag).to_numpy() if lag else out.to_numpy()


def shift(x, k=1):
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = np.asarray(x, float)[:-k]
    return out


def rsi(c, n):
    d = np.diff(np.asarray(c, float), prepend=np.nan)
    up = rma(np.where(d > 0, d, 0.0), n)
    dn = rma(np.where(d < 0, -d, 0.0), n)
    with np.errstate(all="ignore"):
        rs = up / dn
        out = 100.0 - 100.0 / (1.0 + rs)
    out[(dn == 0) & (up > 0)] = 100.0
    out[~np.isfinite(d)] = np.nan
    return out


def true_range(h, l, c):
    pc = shift(c)
    return np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))


def atr(h, l, c, n):
    return rma(true_range(h, l, c), n)


def adx(h, l, c, n):
    up = h - shift(h)
    dn = shift(l) - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    a = atr(h, l, c, n)
    with np.errstate(all="ignore"):
        pdi = 100.0 * rma(pdm, n) / a
        mdi = 100.0 * rma(mdm, n) / a
        dx = 100.0 * np.abs(pdi - mdi) / (pdi + mdi)
    return pdi, mdi, rma(np.nan_to_num(dx, nan=0.0), n)


def macd(c, f, s, g):
    m = ema(c, f) - ema(c, s)
    return m, ema(m, g)


def stoch(h, l, c, k, smooth, d):
    hh, ll = rmax(h, k), rmin(l, k)
    with np.errstate(all="ignore"):
        raw = 100.0 * (c - ll) / (hh - ll)
    kk = sma(raw, smooth) if smooth > 1 else raw
    return kk, sma(kk, d)


def cci(h, l, c, n):
    tp = (h + l + c) / 3.0
    m = sma(tp, n)
    md = _s(tp).rolling(n).apply(lambda a: np.abs(a - a.mean()).mean(), raw=True).to_numpy()
    with np.errstate(all="ignore"):
        return (tp - m) / (0.015 * md)


def boll(c, n, k):
    m = sma(c, n)
    s = rstd(c, n)
    return m - k * s, m, m + k * s


@njit(cache=True)
def supertrend(h, l, c, a, mult):
    """Direction (+1 / -1) and line: TradingView's recursion (up = hl2 - mult x ATR held up while the previous close is
    above it; dn = hl2 + mult x ATR held down; the trend turns up on a close above the previous dn, down below the
    previous up)."""
    n = len(c)
    d = np.zeros(n)
    line = np.full(n, np.nan)
    up1, dn1 = np.nan, np.nan
    cur = 1.0
    pc = np.nan
    for i in range(n):
        if not (a[i] == a[i]) or not (c[i] == c[i]):
            d[i] = 0.0 if not (up1 == up1) else cur
            if c[i] == c[i]:
                pc = c[i]
            continue
        m = (h[i] + l[i]) / 2.0
        up, dn = m - mult * a[i], m + mult * a[i]
        if up1 == up1:
            if pc > up1:
                up = max(up, up1)
            if pc < dn1:
                dn = min(dn, dn1)
            if cur < 0 and c[i] > dn1:
                cur = 1.0
            elif cur > 0 and c[i] < up1:
                cur = -1.0
        d[i] = cur
        line[i] = up if cur > 0 else dn
        up1, dn1, pc = up, dn, c[i]
    return d, line


@njit(cache=True)
def psar(h, l, af0, afmax):
    n = len(h)
    out = np.full(n, np.nan)
    dirn = np.zeros(n)
    if n < 2:
        return out, dirn
    up = True
    af = af0
    ep = h[0]
    sar = l[0]
    for i in range(1, n):
        if not (h[i] == h[i]) or not (l[i] == l[i]):
            out[i], dirn[i] = sar, 1.0 if up else -1.0
            continue
        sar = sar + af * (ep - sar)
        if up:
            if l[i] < sar:
                up, sar, ep, af = False, ep, l[i], af0
            else:
                if h[i] > ep:
                    ep = h[i]
                    af = min(af + af0, afmax)
        else:
            if h[i] > sar:
                up, sar, ep, af = True, ep, h[i], af0
            else:
                if l[i] < ep:
                    ep = l[i]
                    af = min(af + af0, afmax)
        out[i] = sar
        dirn[i] = 1.0 if up else -1.0
    return out, dirn


@njit(cache=True)
def heikin(o, h, l, c):
    n = len(c)
    ho, hc = np.full(n, np.nan), np.full(n, np.nan)
    hh, hl = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        hc[i] = (o[i] + h[i] + l[i] + c[i]) / 4.0
        if i == 0 or not (ho[i - 1] == ho[i - 1]):
            ho[i] = (o[i] + c[i]) / 2.0
        else:
            ho[i] = (ho[i - 1] + hc[i - 1]) / 2.0
        hh[i] = max(h[i], max(ho[i], hc[i]))
        hl[i] = min(l[i], min(ho[i], hc[i]))
    return ho, hh, hl, hc


@njit(cache=True)
def chandelier(h, l, c, a, n, k):
    m = len(c)
    d = np.zeros(m)
    cur = 0.0
    for i in range(m):
        if i < n or not (a[i] == a[i]):
            d[i] = cur
            continue
        hh, ll = -1e18, 1e18
        for j in range(i - n + 1, i + 1):
            hh = max(hh, h[j])
            ll = min(ll, l[j])
        if cur >= 0 and c[i] < hh - k * a[i]:
            cur = -1.0
        elif cur <= 0 and c[i] > ll + k * a[i]:
            cur = 1.0
        d[i] = cur
    return d


@njit(cache=True)
def renko(c, box):
    """Classic renko on closes: the direction after each close (+1 / -1 / 0) and the count of bricks in that direction
    so far; a reversal needs two boxes. box is per close (NIFTY / SENSEX points)."""
    n = len(c)
    d = np.zeros(n)
    cnt = np.zeros(n)
    top, bot = np.nan, np.nan
    cur, k = 0.0, 0.0
    for i in range(n):
        x = c[i]
        if not (x == x):
            d[i], cnt[i] = cur, k
            continue
        if not (top == top):
            top, bot = x, x
        b = box[i]
        while True:
            if cur >= 0 and x >= top + b:
                if cur <= 0:
                    k = 0.0
                cur = 1.0
                bot, top = top, top + b
                k += 1
            elif cur <= 0 and x <= bot - b:
                if cur >= 0:
                    k = 0.0
                cur = -1.0
                top, bot = bot, bot - b
                k += 1
            elif cur > 0 and x <= bot - b:
                cur = -1.0
                k = 1.0
                top, bot = bot, bot - b
            elif cur < 0 and x >= top + b:
                cur = 1.0
                k = 1.0
                bot, top = top, top + b
            else:
                break
        d[i], cnt[i] = cur, k
    return d, cnt


@njit(cache=True)
def swings(h, l, s):
    """Confirmed swing points: a swing high at bar j (h[j] the max of j-s..j+s) is known from bar j+s on. Returns, as
    of each bar, the last two confirmed swing highs and lows (value, bar), NaN / -1 before any."""
    n = len(h)
    sh1, sh1b, sh2, sh2b = np.full(n, np.nan), np.full(n, -1.0), np.full(n, np.nan), np.full(n, -1.0)
    sl1, sl1b, sl2, sl2b = np.full(n, np.nan), np.full(n, -1.0), np.full(n, np.nan), np.full(n, -1.0)
    a1, a1b, a2, a2b = np.nan, -1.0, np.nan, -1.0
    b1, b1b, b2, b2b = np.nan, -1.0, np.nan, -1.0
    for i in range(n):
        j = i - s
        if j - s >= 0:
            ok_h, ok_l = True, True
            for q in range(j - s, j + s + 1):
                if not (h[q] <= h[j]):
                    ok_h = False
                if not (l[q] >= l[j]):
                    ok_l = False
            if ok_h and h[j] == h[j]:
                a2, a2b = a1, a1b
                a1, a1b = h[j], float(j)
            if ok_l and l[j] == l[j]:
                b2, b2b = b1, b1b
                b1, b1b = l[j], float(j)
        sh1[i], sh1b[i], sh2[i], sh2b[i] = a1, a1b, a2, a2b
        sl1[i], sl1b[i], sl2[i], sl2b[i] = b1, b1b, b2, b2b
    return sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b


# ================================================================================================ entries and exits
class Ev(dict):
    """Entries: i (day), t (decision row), side (+1 CE / -1 PE), b (bar, -1 if minute-level), xrow (the index exit's
    fill row: the option is sold at that minute's open; -1 none). Attributes: win (first, last decision row, the twins'
    window), kind ('intraday' | 'btst'), expiry (True: expiry-day family), band (OTM premium band or None), sq (square-off
    row override or None)."""

    def __init__(self, i, t, side, b=None, win=(5, LAST)):
        super().__init__()
        n = len(i)
        self["i"] = np.asarray(i, np.int64)
        self["t"] = np.asarray(t, np.int64)
        self["side"] = np.asarray(side, np.int64)
        self["b"] = np.full(n, -1, np.int64) if b is None else np.asarray(b, np.int64)
        self["xrow"] = np.full(n, -1, np.int64)
        self.win = win
        self.kind = "intraday"
        self.expiry = False
        self.band = None
        self.late = False

    def __len__(self):
        return len(self["i"])

    def take(self, m):
        e = Ev(self["i"][m], self["t"][m], self["side"][m], self["b"][m], self.win)
        e["xrow"] = self["xrow"][m]
        for k in self:
            if k not in e:
                e[k] = self[k][m]
        e.kind, e.expiry, e.band, e.late = self.kind, self.expiry, self.band, self.late
        return e

    def as_tuples(self):
        return list(zip(self["i"].tolist(), self["t"].tolist(), self["side"].tolist()))


def from_bars(B: Bars, long, short, lo=dec("09:20"), hi=LAST, first="all", day_ok=None, extra=None) -> Ev:
    """Entries at bar closes where `long` / `short` (nd, nb) hold, in the window lo <= decision row <= hi, on valid bars.
    A bar where both hold is skipped. first: 'all' | 'day' (the day's first entry only) | 'side' (first per side a day).
    extra: dict of (nd, nb) arrays copied to the entries (levels for the exits)."""
    L = np.asarray(long, bool) & B.valid
    S = np.asarray(short, bool) & B.valid
    both = L & S
    L, S = L & ~both, S & ~both
    wmask = (B.end >= lo) & (B.end <= hi)
    L &= wmask[None, :]
    S &= wmask[None, :]
    if day_ok is not None:
        L &= np.asarray(day_ok, bool)[:, None]
        S &= np.asarray(day_ok, bool)[:, None]
    i1, b1 = np.nonzero(L)
    i2, b2 = np.nonzero(S)
    i = np.r_[i1, i2]
    b = np.r_[b1, b2]
    sd = np.r_[np.ones(len(i1), np.int64), -np.ones(len(i2), np.int64)]
    o = np.lexsort((b, i))
    i, b, sd = i[o], b[o], sd[o]
    keep = _first_mask(i, sd, first)
    i, b, sd = i[keep], b[keep], sd[keep]
    e = Ev(i, B.end[b], sd, b, (lo, hi))
    if extra:
        assert not set(extra) & RESERVED, set(extra) & RESERVED
        for k, a in extra.items():
            a = np.asarray(a, float)
            e[k] = a[i, b] if a.ndim == 2 else a[i]
    return e


def _first_mask(i, sd, first):
    n = len(i)
    keep = np.ones(n, bool)
    if first == "all" or n == 0:
        return keep
    seen = set()
    for k in range(n):
        key = (i[k],) if first == "day" else (i[k], sd[k])
        if key in seen:
            keep[k] = False
        else:
            seen.add(key)
    return keep


def from_minutes(ctx: Ctx, long, short, lo=dec("09:20"), hi=LAST, first="all", day_ok=None, extra=None) -> Ev:
    """The same at 1-minute rows (long / short (nd, 375))."""
    L = np.asarray(long, bool) & np.isfinite(ctx.C)
    S = np.asarray(short, bool) & np.isfinite(ctx.C)
    both = L & S
    L, S = L & ~both, S & ~both
    w = np.zeros(N, bool)
    w[max(lo, 0):hi + 1] = True
    L &= w[None, :]
    S &= w[None, :]
    if day_ok is not None:
        L &= np.asarray(day_ok, bool)[:, None]
        S &= np.asarray(day_ok, bool)[:, None]
    i1, r1 = np.nonzero(L)
    i2, r2 = np.nonzero(S)
    i, r = np.r_[i1, i2], np.r_[r1, r2]
    sd = np.r_[np.ones(len(i1), np.int64), -np.ones(len(i2), np.int64)]
    o = np.lexsort((r, i))
    i, r, sd = i[o], r[o], sd[o]
    keep = _first_mask(i, sd, first)
    i, r, sd = i[keep], r[keep], sd[keep]
    e = Ev(i, r, sd, None, (lo, hi))
    if extra:
        assert not set(extra) & RESERVED, set(extra) & RESERVED
        for k, a in extra.items():
            a = np.asarray(a, float)
            e[k] = a[i, r] if a.ndim == 2 else a[i]
    return e


def concat(evs, win=None) -> Ev:
    evs = [e for e in evs if e is not None]
    keys = set.intersection(*[set(e.keys()) for e in evs]) if evs else set()
    i = np.concatenate([e["i"] for e in evs])
    t = np.concatenate([e["t"] for e in evs])
    o = np.lexsort((t, i))
    out = Ev(i[o], t[o], np.concatenate([e["side"] for e in evs])[o], np.concatenate([e["b"] for e in evs])[o],
             win or evs[0].win)
    for k in keys:
        if k not in ("i", "t", "side", "b"):
            out[k] = np.concatenate([e[k] for e in evs])[o]
    return out


@njit(cache=True)
def _level_rows(C, i, t, side, stop, tgt, out):
    for k in range(len(i)):
        out[k] = -1
        s, g = stop[k], tgt[k]
        for r in range(t[k] + 1, C.shape[1]):
            c = C[i[k], r]
            if not (c == c):
                continue
            if side[k] > 0:
                if (s == s and c <= s) or (g == g and c >= g):
                    out[k] = r + 1
                    break
            else:
                if (s == s and c >= s) or (g == g and c <= g):
                    out[k] = r + 1
                    break


@njit(cache=True)
def _flip_rows(F_long, F_short, end, i, b, side, out):
    """The first later bar the same day whose exit flag (for the trade's side) is set: fill at the next minute."""
    nb = F_long.shape[1]
    for k in range(len(i)):
        out[k] = -1
        if b[k] < 0:
            continue
        for q in range(b[k] + 1, nb):
            f = F_long[i[k], q] if side[k] > 0 else F_short[i[k], q]
            if f:
                out[k] = end[q] + 1
                break


@njit(cache=True)
def _flip_rows_min(F_long, F_short, i, t, side, out):
    for k in range(len(i)):
        out[k] = -1
        for r in range(t[k] + 1, F_long.shape[1]):
            f = F_long[i[k], r] if side[k] > 0 else F_short[i[k], r]
            if f:
                out[k] = r + 1
                break


def exits(ctx: Ctx, e: Ev, stop=None, tgt=None, flip=None, flip_min=None, B: Bars = None, tstop=0, xtime=None) -> Ev:
    """Set e['xrow']: the earliest of the index stop / target (a 1-minute index close at or beyond the level; stop and
    tgt are per-entry index levels, NaN = none), the indicator flip (flip = (exit_long, exit_short) masks on B's bars, or
    flip_min on minutes), the time stop (tstop minutes after the fill) and a clock exit (xtime row). The exit is the
    option's open in the minute after the trigger (never the trigger's own close)."""
    n = len(e)
    cand = []
    if n == 0:
        return e
    if stop is not None or tgt is not None:
        s = np.full(n, np.nan) if stop is None else np.asarray(stop, float)
        g = np.full(n, np.nan) if tgt is None else np.asarray(tgt, float)
        out = np.full(n, -1, np.int64)
        _level_rows(ctx.C, e["i"], e["t"], e["side"], s, g, out)
        cand.append(out)
    if flip is not None:
        out = np.full(n, -1, np.int64)
        _flip_rows(np.asarray(flip[0], np.bool_) & B.valid, np.asarray(flip[1], np.bool_) & B.valid, B.end.astype(np.int64),
                   e["i"], e["b"], e["side"], out)
        cand.append(out)
    if flip_min is not None:
        out = np.full(n, -1, np.int64)
        _flip_rows_min(np.asarray(flip_min[0], np.bool_), np.asarray(flip_min[1], np.bool_), e["i"], e["t"], e["side"], out)
        cand.append(out)
    if tstop:
        cand.append(e["t"] + 1 + int(tstop))
    if xtime is not None:
        cand.append(np.where(e["t"] + 1 < xtime, xtime, -1).astype(np.int64))
    x = e["xrow"].copy()
    for c in cand:
        c = np.asarray(c, np.int64)
        x = np.where((c >= 0) & ((x < 0) | (c < x)), c, x)
    e["xrow"] = x
    return e


@njit(cache=True)
def first_break(H, L, i, r0, r1, level, side, out):
    """For each entry candidate: the first minute row in [r0, r1] whose high is above level (side +1) or whose low is
    below it (side -1); -1 if none. Used for 'enter when the next candle breaks the signal candle's high / low'."""
    for k in range(len(i)):
        out[k] = -1
        lv = level[k]
        if not (lv == lv):
            continue
        for r in range(max(r0[k], 0), min(r1[k], H.shape[1] - 1) + 1):
            if side[k] > 0:
                if H[i[k], r] == H[i[k], r] and H[i[k], r] > lv:
                    out[k] = r
                    break
            else:
                if L[i[k], r] == L[i[k], r] and L[i[k], r] < lv:
                    out[k] = r
                    break


@njit(cache=True)
def first_touch(H, L, i, r0, r1, level, side, out):
    """The first minute row in [r0, r1] whose low comes down to level (side +1: a return into a zone from above) or whose
    high comes up to it (side -1); -1 if none."""
    for k in range(len(i)):
        out[k] = -1
        lv = level[k]
        if not (lv == lv):
            continue
        for r in range(max(r0[k], 0), min(r1[k], H.shape[1] - 1) + 1):
            if side[k] > 0:
                if L[i[k], r] == L[i[k], r] and L[i[k], r] <= lv:
                    out[k] = r
                    break
            else:
                if H[i[k], r] == H[i[k], r] and H[i[k], r] >= lv:
                    out[k] = r
                    break


def breakout_next(ctx: Ctx, B: Bars, long, short, lvl_long, lvl_short, nbars=1, lo=dec("09:30"), hi=LAST, first="all",
                  extra=None, mode="break") -> Ev:
    """A signal bar b (long / short masks) is entered when, within the next `nbars` bars, a 1-minute high breaks
    lvl_long[b] (long) or a low breaks lvl_short[b] (short) (mode 'break'), or a low comes back down to lvl_long[b]
    (long) / a high up to lvl_short[b] (short) (mode 'touch'); the decision row is that minute. extra arrays are read at
    the signal bar."""
    e = from_bars(B, long, short, lo=-1, hi=N - 1, first="all")
    if len(e) == 0:
        e.win = (lo, hi)
        for k in list(extra or {}) + ["sig_b", "lvl"]:
            e[k] = np.zeros(0)
        return e
    lv = np.where(e["side"] > 0, np.asarray(lvl_long, float)[e["i"], e["b"]], np.asarray(lvl_short, float)[e["i"], e["b"]])
    r0 = B.end[e["b"]] + 1
    r1 = np.minimum(B.end[e["b"]] + nbars * B.tf, N - 1)
    out = np.full(len(e), -1, np.int64)
    fn = first_break if mode == "break" else first_touch
    fn(ctx.H, ctx.L, e["i"], r0.astype(np.int64), r1.astype(np.int64), lv, e["side"], out)
    ok = (out >= lo) & (out <= hi)
    assert not set(extra or {}) & RESERVED
    ex = {k: np.asarray(a, float)[e["i"], e["b"]] for k, a in (extra or {}).items()}
    ex["sig_b"] = e["b"].astype(float)
    ex["lvl"] = lv
    e2 = Ev(e["i"][ok], out[ok], e["side"][ok], None, (lo, hi))
    for k, a in ex.items():
        e2[k] = a[ok]
    o = np.lexsort((e2["t"], e2["i"]))
    e2 = e2.take(o)
    keep = _first_mask(e2["i"], e2["side"], first)
    return e2.take(keep)


def cross_up(a, b, B: Bars):
    return (a > b) & (B.prev(a) <= B.prev(b))


def cross_dn(a, b, B: Bars):
    return (a < b) & (B.prev(a) >= B.prev(b))


def turn_on(m, B: Bars):
    """True where the condition holds and did not hold on the previous bar (an event, not a state)."""
    m = np.asarray(m, bool)
    p = B.prev(m.astype(float)) > 0.5
    return m & ~p


def turn_on_min(m):
    m = np.asarray(m, bool)
    p = np.zeros_like(m)
    p[:, 1:] = m[:, :-1]
    return m & ~p
