"""R229 slice a (PREREG.md): LuxAlgo Library, family Trend (supertrend family, trend lines and breaks, filters and moving
averages, trend systems) plus two concept pages with their own rule (Ichimoku Signals, Range Filter). Each function reads
the INDEX only (NIFTY / SENSEX minutes) and returns entries: an up signal buys the ATM CE, a down signal the ATM PE.

Common rules (PREREG): tf-minute bars from 09:15 on one continuous series per index; an entry is decided at a bar close
inside WIN (09:30 - 14:30 decision rows) on the bar its event turns on; the item's own index exit only where its page
has one (opposite signal, its line or state flip, its stated stop level). Swing points are known only after their
right-hand bars (no repaint). Pages that give no default for a setting have it fixed here and said in the catalogue
notes. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

import r220ind as I
import r220sig as SG220
from r220ind import LAST, N, dec  # noqa: F401
from r229sig import WIN, lux

LO, HI = WIN


# ================================================================================================ small helpers
def _hold(up, dn):
    """+1 from a bar where `up` holds, -1 where `dn` holds, carried forward in between (0 before the first)."""
    s = np.where(np.asarray(up, bool), 1.0, np.where(np.asarray(dn, bool), -1.0, np.nan))
    return pd.Series(s).ffill().fillna(0.0).to_numpy()


def _flip_entries(ctx, B, d, exit_flip=True, first="all"):
    """Entries where the state d (+1 / -1) turns on; index exit: the opposite turn."""
    d = np.asarray(d, float).reshape(B.shape)
    L = I.turn_on(d > 0, B)
    S = I.turn_on(d < 0, B)
    e = I.from_bars(B, L, S, lo=LO, hi=HI, first=first)
    return I.exits(ctx, e, flip=(S, L), B=B) if exit_flip else e


def _cross_entries(ctx, B, a, b, exit_flip=True):
    """a crossing above b -> CE, below -> PE; index exit: the opposite cross."""
    a = np.asarray(a, float).reshape(B.shape)
    b = np.asarray(b, float).reshape(B.shape)
    L = I.cross_up(a, b, B)
    S = I.cross_dn(a, b, B)
    e = I.from_bars(B, L, S, lo=LO, hi=HI)
    return I.exits(ctx, e, flip=(S, L), B=B) if exit_flip else e


def _event_entries(ctx, B, L, S, exit_masks=None, stop=None):
    e = I.from_bars(B, np.asarray(L, bool).reshape(B.shape), np.asarray(S, bool).reshape(B.shape), lo=LO, hi=HI)
    if exit_masks is not None:
        e = I.exits(ctx, e, flip=exit_masks, B=B)
    return e


def _hl2(B):
    return (B.fh + B.fl) / 2.0


@njit(cache=True)
def _pivots(h, l, left, right):
    """Pivot highs / lows known at bar i = j + right (the pivot bar j): h[j] above the `left` bars before it and at
    least the `right` bars after it. Value at the confirming bar, NaN elsewhere."""
    n = len(h)
    ph = np.full(n, np.nan)
    pl = np.full(n, np.nan)
    for i in range(left + right, n):
        j = i - right
        if not (h[j] == h[j]) or not (l[j] == l[j]):
            continue
        okh, okl = True, True
        for q in range(j - left, i + 1):
            if q == j:
                continue
            if q < j:
                if not (h[q] < h[j]):
                    okh = False
                if not (l[q] > l[j]):
                    okl = False
            else:
                if not (h[q] <= h[j]):
                    okh = False
                if not (l[q] >= l[j]):
                    okl = False
        if okh:
            ph[i] = h[j]
        if okl:
            pl[i] = l[j]
    return ph, pl


def _wsum(x, w):
    """sum_k w[k] x[i - n + 1 + k] (w oldest first) at each bar i; NaN before the first full window (causal)."""
    x = np.asarray(x, float)
    n = len(w)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, np.asarray(w, float)[::-1], "valid")
    return out


# ================================================================================================ supertrend family
@lux("L0026")
def l0026(ctx, p):
    """SuperTrend (LuxAlgo, the standard formula): Supertrend(atr_len 10, mult 3) on tf bars; every direction flip at a
    bar close -> CE (to an uptrend) / PE (to a downtrend), 09:30-14:30. Index exit: the opposite flip. Same rule as R220's
    S031 (called with wait_bars 1, then decisions before 09:30 dropped)."""
    e = SG220.STRATS["S031"](ctx, {"atr_len": p["atr_len"], "mult": p["mult"], "tf": p["tf"], "wait_bars": 1})
    e = e.take(e["t"] >= LO)
    e.win = WIN
    return e


@njit(cache=True)
def _st_ai(h, l, c, atr, factors, alpha_perf, pick):
    """SuperTrend AI (clustering): one Supertrend per factor, each with a performance score (an EMA of the bar's change
    times the sign of close[1] - its line); k-means (3 clusters, centroids seeded at the 25/50/75th percentiles of the
    scores) each bar; the final Supertrend uses the mean factor of the chosen cluster (pick 2 = best). Returns the final
    direction (+1 / -1)."""
    n = len(c)
    k = len(factors)
    up = np.full(k, np.nan)
    lo = np.full(k, np.nan)
    tr = np.zeros(k)
    out = np.full(k, np.nan)
    perf = np.zeros(k)
    d = np.zeros(n)
    fup, flo = np.nan, np.nan
    os = 0.0
    a = 2.0 / (alpha_perf + 1.0)
    for i in range(1, n):
        if not (atr[i] == atr[i]) or not (c[i] == c[i]) or not (c[i - 1] == c[i - 1]):
            d[i] = os
            continue
        m = (h[i] + l[i]) / 2.0
        for j in range(k):
            u = m + atr[i] * factors[j]
            dn = m - atr[i] * factors[j]
            if up[j] == up[j]:
                if c[i] > up[j]:
                    tr[j] = 1.0
                elif c[i] < lo[j]:
                    tr[j] = 0.0
                up[j] = min(u, up[j]) if c[i - 1] < up[j] else u
                lo[j] = max(dn, lo[j]) if c[i - 1] > lo[j] else dn
            else:
                up[j], lo[j] = u, dn
            diff = 0.0
            if out[j] == out[j]:
                diff = np.sign(c[i - 1] - out[j])
            perf[j] += a * ((c[i] - c[i - 1]) * diff - perf[j])
            out[j] = lo[j] if tr[j] == 1.0 else up[j]
        # k-means on the k scores
        srt = np.sort(perf)
        cen = np.array([np.percentile(srt, 25.0), np.percentile(srt, 50.0), np.percentile(srt, 75.0)])
        lab = np.zeros(k, np.int64)
        for _ in range(100):
            for j in range(k):
                best, bd = 0, 1e300
                for q in range(3):
                    dd = abs(perf[j] - cen[q])
                    if dd < bd:
                        bd, best = dd, q
                lab[j] = best
            moved = False
            for q in range(3):
                s, cnt = 0.0, 0
                for j in range(k):
                    if lab[j] == q:
                        s += perf[j]
                        cnt += 1
                if cnt > 0:
                    nc = s / cnt
                    if nc != cen[q]:
                        moved = True
                    cen[q] = nc
            if not moved:
                break
        fs, fc = 0.0, 0
        for j in range(k):
            if lab[j] == pick:
                fs += factors[j]
                fc += 1
        tf_ = fs / fc if fc > 0 else factors[k // 2]
        u = m + atr[i] * tf_
        dn = m - atr[i] * tf_
        if fup == fup:
            fup = min(u, fup) if c[i - 1] < fup else u
            flo = max(dn, flo) if c[i - 1] > flo else dn
        else:
            fup, flo = u, dn
        if c[i] > fup:
            os = 1.0
        elif c[i] < flo:
            os = -1.0
        d[i] = os
    return d


@lux("L0002")
def l0002(ctx, p):
    """SuperTrend AI (Clustering) (LuxAlgo): Supertrends with factors fmin..fmax step `step` (ATR atr_len) are scored by
    a performance EMA (perf_alpha); k-means with 3 clusters picks the best cluster's mean factor each bar; the final
    Supertrend's flip at a bar close -> CE (up) / PE (down), 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    fac = np.arange(p["fmin"], p["fmax"] + 1e-9, p["step"])
    d = _st_ai(B.fh, B.fl, B.fc, a, fac, float(p["perf_alpha"]), 2)
    return _flip_entries(ctx, B, d)


@njit(cache=True)
def _st_recovery(h, l, c, atr, mult, alpha, thr):
    n = len(c)
    d = np.zeros(n)
    ub, lb = np.nan, np.nan
    st = 0.0
    sw = np.nan
    for i in range(1, n):
        if not (atr[i] == atr[i]) or not (c[i] == c[i]):
            d[i] = st
            continue
        if ub == ub:                                    # flip on a close through the band in force
            if st >= 0 and c[i] < lb:
                st, sw = -1.0, c[i]
            elif st <= 0 and c[i] > ub:
                st, sw = 1.0, c[i]
        m = (h[i] + l[i]) / 2.0
        u, dn = m + mult * atr[i], m - mult * atr[i]
        if ub == ub:
            u = min(u, ub) if c[i - 1] < ub else u
            dn = max(dn, lb) if c[i - 1] > lb else dn
            if st > 0 and sw - c[i] > thr * atr[i]:     # recovery: the band closes in on price
                dn = max(dn, alpha * c[i] + (1 - alpha) * lb)
            if st < 0 and c[i] - sw > thr * atr[i]:
                u = min(u, alpha * c[i] + (1 - alpha) * ub)
        ub, lb = u, dn
        d[i] = st
    return d


@lux("L0013")
def l0013(ctx, p):
    """SuperTrend Recovery (LuxAlgo): classic Supertrend bands (hl2 -/+ mult x ATR(atr_len), ratcheted) flip on a close
    through the band in force; once price has gone thr x ATR against the trend from the switch price, the band tightens
    toward price each bar (band = alpha x close + (1 - alpha) x previous band). BULL flip -> CE, BEAR flip -> PE,
    09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    d = _st_recovery(B.fh, B.fl, B.fc, a, float(p["mult"]), p["alpha_pct"] / 100.0, float(p["thr"]))
    return _flip_entries(ctx, B, d)


@njit(cache=True)
def _st_evasive(h, l, c, atr, mult, noise, expand):
    n = len(c)
    d = np.zeros(n)
    ub, lb = np.nan, np.nan
    st = 0.0
    for i in range(1, n):
        if not (atr[i] == atr[i]) or not (c[i] == c[i]):
            d[i] = st
            continue
        if ub == ub:
            if st >= 0 and c[i] < lb:
                st = -1.0
            elif st <= 0 and c[i] > ub:
                st = 1.0
        m = (h[i] + l[i]) / 2.0
        u, dn = m + mult * atr[i], m - mult * atr[i]
        if ub == ub:
            u = min(u, ub) if c[i - 1] < ub else u
            dn = max(dn, lb) if c[i - 1] > lb else dn
            if st > 0 and c[i] - dn < noise * atr[i]:     # price in the noise zone: the band backs away
                dn = lb - expand * atr[i]
            if st < 0 and u - c[i] < noise * atr[i]:
                u = ub + expand * atr[i]
        ub, lb = u, dn
        d[i] = st
    return d


@lux("L0014")
def l0014(ctx, p):
    """Evasive SuperTrend (LuxAlgo): classic Supertrend bands (hl2 -/+ mult x ATR(atr_len), ratcheted); when the close
    comes within noise x ATR of the band in force the band moves away by expand x ATR instead of ratcheting; a close
    through the band flips the state. BULL flip -> CE, BEAR flip -> PE, 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    d = _st_evasive(B.fh, B.fl, B.fc, a, float(p["mult"]), float(p["noise"]), float(p["expand"]))
    return _flip_entries(ctx, B, d)


@njit(cache=True)
def _halftrend(h, l, c, amp):
    n = len(c)
    d = np.zeros(n)
    trend, nxt = 0, 0
    maxlow = l[0]
    minhigh = h[0]
    for i in range(amp, n):
        if not (c[i] == c[i]):
            d[i] = 1.0 if trend == 0 else -1.0
            continue
        hp, lp, hs, ls = -1e300, 1e300, 0.0, 0.0
        for q in range(i - amp + 1, i + 1):
            hp = max(hp, h[q])
            lp = min(lp, l[q])
            hs += h[q]
            ls += l[q]
        hma, lma = hs / amp, ls / amp
        if not (maxlow == maxlow):
            maxlow = l[i - 1]
        if not (minhigh == minhigh):
            minhigh = h[i - 1]
        if nxt == 1:
            maxlow = max(lp, maxlow)
            if hma < maxlow and c[i] < l[i - 1]:
                trend, nxt, minhigh = 1, 0, hp
        else:
            minhigh = min(hp, minhigh)
            if lma > minhigh and c[i] > h[i - 1]:
                trend, nxt, maxlow = 0, 1, lp
        d[i] = 1.0 if trend == 0 else -1.0
    return d


@lux("L0088")
def l0088(ctx, p):
    """Halftrend (LuxAlgo clean build of the community Halftrend): amplitude-bar extremes and SMAs of highs / lows; the
    state turns down when the SMA of highs falls under the tracked floor with a close under the previous low, up when
    the SMA of lows rises over the tracked ceiling with a close over the previous high. Bullish flip arrow -> CE,
    bearish -> PE, at bar closes 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    d = _halftrend(B.fh, B.fl, B.fc, int(p["amp"]))
    return _flip_entries(ctx, B, d)


@njit(cache=True)
def _nrtr(c, pct):
    n = len(c)
    d = np.zeros(n)
    st = 1.0
    ext = np.nan
    for i in range(n):
        x = c[i]
        if not (x == x):
            d[i] = st if ext == ext else 0.0
            continue
        if not (ext == ext):
            ext = x
        if st > 0:
            ext = max(ext, x)
            if x < ext * (1 - pct):
                st, ext = -1.0, x
        else:
            ext = min(ext, x)
            if x > ext * (1 + pct):
                st, ext = 1.0, x
        d[i] = st
    return d


@lux("L0039")
def l0039(ctx, p):
    """NRTR (LuxAlgo, percentage mode): on tf closes the up state trails a line pct % under the highest close since the
    state began; a close below it reverses to the down state (line pct % over the lowest close), and back. Reversal up
    -> CE, down -> PE, 09:30-14:30. Index exit: the opposite reversal."""
    B = ctx.bars(p["tf"])
    d = _nrtr(B.fc, p["pct"] / 100.0)
    return _flip_entries(ctx, B, d)


@lux("L0018")
def l0018(ctx, p):
    """Trend Magic (LuxAlgo): the regime is the sign of CCI(cci_len) on hlc3 (>= 0 up, < 0 down); the ATR line only
    sets distance, never timing. A flip to up at a bar close -> CE, to down -> PE, 09:30-14:30. Index exit: the opposite
    flip."""
    B = ctx.bars(p["tf"])
    cc = I.cci(B.fh, B.fl, B.fc, p["cci_len"])
    d = np.where(np.isfinite(cc), np.where(cc >= 0, 1.0, -1.0), 0.0)
    return _flip_entries(ctx, B, d)


@lux("L0016")
def l0016(ctx, p):
    """Gann HiLo Activator (LuxAlgo): SMA(length) of highs and of lows; a close above the previous bar's high average
    turns the state up, a close below the previous bar's low average turns it down. Bullish flip -> CE, bearish -> PE,
    09:30-14:30. Index exit: the opposite flip (the close that flips the state)."""
    B = ctx.bars(p["tf"])
    hs = I.shift(I.sma(B.fh, p["length"]))
    ls = I.shift(I.sma(B.fl, p["length"]))
    d = _hold(B.fc > hs, B.fc < ls)
    return _flip_entries(ctx, B, d)


@lux("L0094")
def l0094(ctx, p):
    """Chande Kroll Stop (LuxAlgo, standard): Stop Long = highest over q of (highest high(p) - x ATR(p)), Stop Short =
    lowest over q of (lowest low(p) + x ATR(p)). The close turning above both lines -> CE, below both -> PE, 09:30-14:30.
    Index exit: a close under Stop Long (CE) / over Stop Short (PE)."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["p"])
    sl_ = I.rmax(I.rmax(B.fh, p["p"]) - p["x"] * a, p["q"])
    ss_ = I.rmin(I.rmin(B.fl, p["p"]) + p["x"] * a, p["q"])
    up = (B.fc > sl_) & (B.fc > ss_)
    dn = (B.fc < sl_) & (B.fc < ss_)
    up, dn, sl_, ss_ = (B.grid(x) for x in (up, dn, sl_, ss_))
    return _event_entries(ctx, B, I.turn_on(up, B), I.turn_on(dn, B), exit_masks=(B.c < sl_, B.c > ss_))


@lux("L0099")
def l0099(ctx, p):
    """Parabolic SAR (LuxAlgo, Wilder's textbook): start = increment = af, maximum af_max, on tf bars. Bullish flip (SAR
    jumps under price) -> CE, bearish flip -> PE, 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    d = np.zeros(len(B.fh))
    ok = np.flatnonzero(np.isfinite(B.fh) & np.isfinite(B.fl))
    if len(ok):                                    # start at the first bar with data (a leading NaN would freeze the SAR)
        k = ok[0]
        _, d[k:] = I.psar(B.fh[k:], B.fl[k:], float(p["af"]), float(p["af_max"]))
    return _flip_entries(ctx, B, d)


# ================================================================================================ channels and breaks
@lux("L0040")
def l0040(ctx, p):
    """Donchian Trend Rules (LuxAlgo, close trigger, long & short): a close above the previous n bars' high -> CE, below
    their low -> PE (newly), 09:30-14:30. Index exit: a close beyond the previous m bars' opposite extreme (an opposite
    entry is beyond it too). Same rule as R220's S047 (called with n, m)."""
    return SG220.STRATS["S047"](ctx, {"n": p["n"], "m": p["m"], "tf": p["tf"]})


@njit(cache=True)
def _tl_breaks(c, ph, pl, slope, L):
    n = len(c)
    up = np.zeros(n)
    dn = np.zeros(n)
    upper, lower = np.nan, np.nan
    sph, spl = 0.0, 0.0
    upos, dnos = 0.0, 0.0
    for i in range(n):
        if ph[i] == ph[i]:
            sph = slope[i] if slope[i] == slope[i] else 0.0
            upper = ph[i]
            upos = 0.0
        elif upper == upper:
            upper -= sph
            if c[i] > upper - sph * L:
                upos = 1.0
        if pl[i] == pl[i]:
            spl = slope[i] if slope[i] == slope[i] else 0.0
            lower = pl[i]
            dnos = 0.0
        elif lower == lower:
            lower += spl
            if c[i] < lower + spl * L:
                dnos = 1.0
        up[i], dn[i] = upos, dnos
    return up, dn


@lux("L0008")
def l0008(ctx, p):
    """Trendlines with Breaks (LuxAlgo, ATR slope, no backpaint): a pivot high (length bars each side, known `length`
    bars later) starts a resistance line falling by ATR(length) / length x mult per bar; a pivot low a support line
    rising the same way. A close above the resistance line projected to the current bar -> CE, below the support line
    -> PE (once per line), 09:30-14:30. Index exit: the opposite break."""
    B = ctx.bars(p["tf"])
    L = int(p["length"])
    ph, pl = _pivots(B.fh, B.fl, L, L)
    slope = I.atr(B.fh, B.fl, B.fc, L) / L * p["mult"]
    up, dn = _tl_breaks(B.fc, ph, pl, slope, float(L))
    up, dn = B.grid(up), B.grid(dn)
    Lm, Sm = I.turn_on(up > 0, B), I.turn_on(dn > 0, B)
    return _event_entries(ctx, B, Lm, Sm, exit_masks=(Sm, Lm))


@njit(cache=True)
def _tests_retests(o, c, ph, pl, atr, width, maxbars, K):
    """Swing areas: a swing high gives [ph - width x ATR, ph] (bearish bias), a swing low [pl, pl + width x ATR]
    (bullish bias); the last K of each side are kept. A close through an area against its bias is its breakout; after
    it, a bar opening inside the area and closing beyond it in the breakout's direction is a retest (the first one per area)."""
    n = len(c)
    sigL = np.zeros(n, np.bool_)
    sigS = np.zeros(n, np.bool_)
    ht, hb, hs, hk = np.full(K, np.nan), np.full(K, np.nan), np.zeros(K), np.zeros(K)   # top, bottom, since, state
    lt, lb_, ls, lk = np.full(K, np.nan), np.full(K, np.nan), np.zeros(K), np.zeros(K)
    nh, nl = 0, 0
    for i in range(n):
        if not (c[i] == c[i]):
            continue
        for k in range(K):                                       # swing-high areas: bullish breakout, then retests
            if not (ht[k] == ht[k]):
                continue
            if i - hs[k] > maxbars:
                ht[k] = np.nan
                continue
            if hk[k] == 0.0 and c[i] > ht[k]:
                hk[k], hs[k] = 1.0, i
            elif hk[k] == 1.0 and i > hs[k] and o[i] >= hb[k] and o[i] <= ht[k] and c[i] > ht[k]:
                sigL[i] = True
                hk[k] = 2.0                                      # the first retest only
        for k in range(K):
            if not (lt[k] == lt[k]):
                continue
            if i - ls[k] > maxbars:
                lt[k] = np.nan
                continue
            if lk[k] == 0.0 and c[i] < lb_[k]:
                lk[k], ls[k] = 1.0, i
            elif lk[k] == 1.0 and i > ls[k] and o[i] >= lb_[k] and o[i] <= lt[k] and c[i] < lb_[k]:
                sigS[i] = True
                lk[k] = 2.0
        if ph[i] == ph[i] and atr[i] == atr[i]:                  # new areas become active from the next bar
            k = nh % K
            ht[k], hb[k], hs[k], hk[k] = ph[i], ph[i] - width * atr[i], i, 0.0
            nh += 1
        if pl[i] == pl[i] and atr[i] == atr[i]:
            k = nl % K
            lb_[k], lt[k], ls[k], lk[k] = pl[i], pl[i] + width * atr[i], i, 0.0
            nl += 1
    return sigL, sigS


@lux("L0010")
def l0010(ctx, p):
    """Breakouts with Tests & Retests (LuxAlgo): swing points (left 10, right 1 bars, known at the right bar) make areas
    width x ATR(200) deep; a close through an area against its bias is the breakout (colour flip); after it, a bar
    opening inside the area and closing beyond it in the breakout's direction is the retest (hollow triangle, 'the
    classic continuation cue') -> CE (above a broken swing-high area) / PE (below a broken swing-low area), the first
    retest per area only, 09:30-14:30. Areas live max_bars bars; the last 5 per side are tracked. No index exit."""
    B = ctx.bars(p["tf"])
    ph, pl = _pivots(B.fh, B.fl, int(p["left"]), int(p["right"]))
    a = I.atr(B.fh, B.fl, B.fc, 200)
    L, S = _tests_retests(B.fo, B.fc, ph, pl, a, float(p["width"]), float(p["max_bars"]), 5)
    return _event_entries(ctx, B, B.grid(L), B.grid(S))


@lux("L0021")
def l0021(ctx, p):
    """Breakout Detector (Previous MTF High Low Levels) (LuxAlgo): the previous completed htf-minute bar's high / low
    (htf bars from 09:15; the session's first ones read yesterday's last); a tf close above that high -> CE, below that
    low -> PE (newly), 09:30-14:30. No index exit (the page's TP / SL base has no stated default)."""
    B = ctx.bars(p["tf"])
    Hb = ctx.bars(p["htf"])
    ph = Hb.to_minutes(Hb.h)[:, B.end]
    pl = Hb.to_minutes(Hb.l)[:, B.end]
    return _event_entries(ctx, B, I.turn_on(B.c > ph, B), I.turn_on(B.c < pl, B))


@njit(cache=True)
def _nowick(o, h, l, c, tr_up, tr_dn, atr, tol, kmax, tp, sl):
    n = len(c)
    sigL = np.zeros(n, np.bool_)
    sigS = np.zeros(n, np.bool_)
    tpv = np.full(n, np.nan)
    slv = np.full(n, np.nan)
    sup = np.full(kmax, np.nan)
    res = np.full(kmax, np.nan)
    ns, nr = 0, 0
    for i in range(n):
        if not (c[i] == c[i]) or not (o[i] == o[i]):
            continue
        hitL, hitS = False, False
        for k in range(kmax):
            if sup[k] == sup[k] and l[i] <= sup[k]:
                sup[k] = np.nan
                hitL = True
            if res[k] == res[k] and h[i] >= res[k]:
                res[k] = np.nan
                hitS = True
        if hitL and tr_up[i] and atr[i] == atr[i]:
            sigL[i] = True
            tpv[i], slv[i] = c[i] + tp * atr[i], c[i] - sl * atr[i]
        elif hitS and tr_dn[i] and atr[i] == atr[i]:
            sigS[i] = True
            tpv[i], slv[i] = c[i] - tp * atr[i], c[i] + sl * atr[i]
        if c[i] > o[i] and o[i] - l[i] <= tol:                 # bullish candle with no lower wick: support at its low
            sup[ns % kmax] = l[i]
            ns += 1
        if c[i] < o[i] and h[i] - o[i] <= tol:                 # bearish candle with no upper wick: resistance at its high
            res[nr % kmax] = h[i]
            nr += 1
    return sigL, sigS, tpv, slv


@lux("L0001")
def l0001(ctx, p):
    """No-Wick Retest Levels (LuxAlgo): a tf candle closing up with no lower wick (open - low <= tol_ticks x 0.05
    points) leaves an untapped support at its low; closing down with no upper wick, a resistance at its high (last 10
    each). The first later bar trading back to a support while the 1-minute trend is up (EMA fast > EMA slow and the
    close above the fast EMA, read at the bar's last minute) -> CE; to a resistance in a 1-minute downtrend -> PE; a
    tapped level is spent either way. 09:30-14:30. Index exits: target close + tp x ATR(atr_len), stop close - sl x ATR
    (mirror for PE)."""
    B = ctx.bars(p["tf"])
    m = pd.Series(ctx.C.reshape(-1)).ffill().to_numpy()
    ef, es = I.ema(m, p["fast"]), I.ema(m, p["slow"])
    ef, es, cm = ef.reshape(ctx.C.shape)[:, B.end], es.reshape(ctx.C.shape)[:, B.end], m.reshape(ctx.C.shape)[:, B.end]
    tr_up = ((ef > es) & (cm > ef)).reshape(-1)
    tr_dn = ((ef < es) & (cm < ef)).reshape(-1)
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    L, S, tpv, slv = _nowick(B.fo, B.fh, B.fl, B.fc, tr_up, tr_dn, a, p["tol_ticks"] * 0.05, 10,
                             float(p["tp"]), float(p["sl"]))
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=LO, hi=HI, extra=dict(tpx=B.grid(tpv), slx=B.grid(slv)))
    return I.exits(ctx, e, stop=e["slx"], tgt=e["tpx"])


@njit(cache=True)
def _intrabar_r2(C):
    """r-squared of each bar's 1-minute closes against time (C: (m, tf)); NaN with fewer than 3 closes."""
    m, tf = C.shape
    out = np.full(m, np.nan)
    for i in range(m):
        sx, sy, sxx, syy, sxy, k = 0.0, 0.0, 0.0, 0.0, 0.0, 0
        for j in range(tf):
            y = C[i, j]
            if y == y:
                sx += j
                sy += y
                sxx += j * j
                syy += y * y
                sxy += j * y
                k += 1
        if k >= 3:
            vx = sxx - sx * sx / k
            vy = syy - sy * sy / k
            cv = sxy - sx * sy / k
            out[i] = 0.0 if vy <= 0 or vx <= 0 else cv * cv / (vx * vy)
    return out


@lux("L0080")
def l0080(ctx, p):
    """Range Breakout Signals (Intrabar) (LuxAlgo, Trend Following mode, successive signals filtered): a tf candle whose
    1-minute closes have r-squared against time under 0.5 is 'ranging' and leaves its high and low as extremities (the
    latest ranging candle's, from the next bar on). A close crossing above the high -> CE, below the low -> PE; a signal
    of the same side as the previous one is dropped. 09:30-14:30. No index exit."""
    B = ctx.bars(p["tf"])
    tf = B.tf
    pad = B.nb * tf - N
    Cm = np.concatenate([ctx.C, np.full((ctx.nd, pad), np.nan)], 1).reshape(-1, tf)
    r2 = _intrabar_r2(Cm)
    rng = (r2 < p["r2_max"]) & B.valid.reshape(-1)
    xh = pd.Series(np.where(rng, B.h.reshape(-1), np.nan)).ffill().shift(1).to_numpy()
    xl = pd.Series(np.where(rng, B.l.reshape(-1), np.nan)).ffill().shift(1).to_numpy()
    xh, xl = B.grid(xh), B.grid(xl)
    L = (B.c > xh) & (B.prev(B.c) <= xh)
    S = (B.c < xl) & (B.prev(B.c) >= xl)
    L, S = L & B.valid, S & B.valid
    ev = np.where(L.reshape(-1), 1.0, np.where(S.reshape(-1), -1.0, np.nan))
    last = pd.Series(ev).ffill().shift(1).to_numpy()
    keepL = L.reshape(-1) & (last != 1.0)
    keepS = S.reshape(-1) & (last != -1.0)
    return _event_entries(ctx, B, B.grid(keepL), B.grid(keepS))


# ================================================================================================ regression and statistics
def _rolling_corr_time(x, n):
    t = pd.Series(np.arange(len(x), dtype=float))
    return pd.Series(np.asarray(x, float)).rolling(n).corr(t).to_numpy()


@lux("L0027")
def l0027(ctx, p):
    """Correlation Trend Indicator (LuxAlgo, Ehlers): Pearson correlation of tf closes with a rising line over `length`
    bars. Entering the bullish regime (crossing above +thr) -> CE, the bearish one (below -thr) -> PE, 09:30-14:30.
    Index exit: the regime ends (the reading back inside +/- thr)."""
    B = ctx.bars(p["tf"])
    r = B.grid(_rolling_corr_time(B.fc, p["length"]))
    up, dn = r > p["thr"], r < -p["thr"]
    return _event_entries(ctx, B, I.turn_on(up, B), I.turn_on(dn, B), exit_masks=(~up & np.isfinite(r), ~dn & np.isfinite(r)))


def _t975(df):
    from scipy.stats import t
    return float(t.ppf(0.975, df))


@lux("L0104")
def l0104(ctx, p):
    """R-squared Trend Fit (LuxAlgo, statistical gate): r-squared of tf closes against time over `length` bars; the
    gate is the 95 % two-tailed critical value (t with length - 2 df: r2 > t^2 / (t^2 + df)). A significant fit with a
    rising slope, newly ('Clean Uptrend Qualified') -> CE; with a falling slope -> PE, 09:30-14:30. Index exit: the
    qualified state ends (gate lost or slope sign changes)."""
    B = ctx.bars(p["tf"])
    n = int(p["length"])
    r = B.grid(_rolling_corr_time(B.fc, n))
    t = _t975(n - 2)
    crit = t * t / (t * t + n - 2)
    up = (r * r > crit) & (r > 0)
    dn = (r * r > crit) & (r < 0)
    ok = np.isfinite(r)
    return _event_entries(ctx, B, I.turn_on(up, B), I.turn_on(dn, B), exit_masks=(~up & ok, ~dn & ok))


@lux("L0098")
def l0098(ctx, p):
    """Random Walk Index (LuxAlgo): RWI High = max over n in min_lb..max_lb of (high - low n bars back) / (ATR(n) x
    sqrt(n)), RWI Low likewise with (high n bars back - low). 'Uptrend Confirmed' (RWI High above thr and above RWI Low),
    newly -> CE; the mirror -> PE, 09:30-14:30. Index exit: the confirmed state ends."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    rh = np.full(len(c), np.nan)
    rl = np.full(len(c), np.nan)
    for n in range(int(p["min_lb"]), int(p["max_lb"]) + 1):
        a = I.atr(h, l, c, n) * np.sqrt(n)
        with np.errstate(all="ignore"):
            rh = np.fmax(rh, (h - I.shift(l, n)) / a)
            rl = np.fmax(rl, (I.shift(h, n) - l) / a)
    rh, rl = B.grid(rh), B.grid(rl)
    up = (rh > p["thr"]) & (rh > rl)
    dn = (rl > p["thr"]) & (rl > rh)
    ok = np.isfinite(rh) & np.isfinite(rl)
    return _event_entries(ctx, B, I.turn_on(up, B), I.turn_on(dn, B), exit_masks=(~up & ok, ~dn & ok))


def _endpoint_weights(n, deg):
    x = np.arange(n, dtype=float) / n
    X = np.vander(x, deg + 1, increasing=True)
    H = X @ np.linalg.pinv(X.T @ X) @ X.T
    return H[-1]


@lux("L0024")
def l0024(ctx, p):
    """Polynomial Regression Band (LuxAlgo, the causal end-point line): a degree-`degree` least-squares fit to the last
    `length` tf closes, keeping only the newest fitted value each bar. The end-point line turning up -> CE, turning down
    -> PE ('slope turns', the trend read), 09:30-14:30. Index exit: the opposite turn."""
    B = ctx.bars(p["tf"])
    w = _endpoint_weights(int(p["length"]), int(p["degree"]))
    ep = _wsum(B.fc, w)
    rise = B.grid(ep > I.shift(ep))
    fall = B.grid(ep < I.shift(ep))
    d = _hold(rise.reshape(-1), fall.reshape(-1))
    return _flip_entries(ctx, B, d)


def _gpr_weights(win, sigma):
    x = np.arange(win, dtype=float)
    K = np.exp(-((x[:, None] - x[None, :]) ** 2) / (2.0 * win * win))
    Kt = K + np.eye(win) * sigma * sigma
    return K[-1] @ np.linalg.pinv(Kt)


@lux("L0023")
def l0023(ctx, p):
    """Machine Learning Moving Average (LuxAlgo, Gaussian process regression, forecast 0): an RBF kernel (width = the
    window) with noise sigma fitted to the last `window` tf closes less their mean, read at the newest bar; bands = the
    line -/+ mult x the window's mean absolute residual. Turning points: a close above the upper band while the line
    rises sets the bullish state, below the lower band while it falls the bearish one; a change to bullish -> CE, to
    bearish -> PE, 09:30-14:30. Index exit: the opposite turning point."""
    B = ctx.bars(p["tf"])
    win = int(p["window"])
    w = _gpr_weights(win, float(p["sigma"]))
    mu = I.sma(B.fc, win)
    out = _wsum(B.fc, w) + mu * (1.0 - w.sum())
    mae = I.sma(np.abs(B.fc - out), win) * p["mult"]
    rising = out > I.shift(out)
    falling = out < I.shift(out)
    d = _hold((B.fc > out + mae) & rising, (B.fc < out - mae) & falling)
    return _flip_entries(ctx, B, d)


# ================================================================================================ moving averages and filters
@lux("L0050")
def l0050(ctx, p):
    """Golden Cross (LuxAlgo): SMA(fast) of tf closes crossing above SMA(slow) -> CE (the golden cross is bullish only;
    both slope grades count), 09:30-14:30. Index exit: the invalidation mark (fast closes back under slow)."""
    B = ctx.bars(p["tf"])
    f, s = B.grid(I.sma(B.fc, p["fast"])), B.grid(I.sma(B.fc, p["slow"]))
    up, dn = I.cross_up(f, s, B), I.cross_dn(f, s, B)
    return _event_entries(ctx, B, up, np.zeros(B.shape, bool), exit_masks=(dn, up))


@lux("L0072")
def l0072(ctx, p):
    """Death Cross (LuxAlgo): SMA(fast) of tf closes crossing below SMA(slow) -> PE (bearish only; both slope grades
    count), 09:30-14:30. Index exit: the recovery mark (fast closes back above slow)."""
    B = ctx.bars(p["tf"])
    f, s = B.grid(I.sma(B.fc, p["fast"])), B.grid(I.sma(B.fc, p["slow"]))
    up, dn = I.cross_up(f, s, B), I.cross_dn(f, s, B)
    return _event_entries(ctx, B, np.zeros(B.shape, bool), dn, exit_masks=(dn, up))


@lux("L0093")
def l0093(ctx, p):
    """Moving Average (LuxAlgo, MA 1 = SMA(length) of closes): the tf close crossing above MA 1 -> CE, below -> PE ('the
    simplest trend-change trigger'), 09:30-14:30. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    return _cross_entries(ctx, B, B.c, B.grid(I.sma(B.fc, p["length"])))


@lux("L0102")
def l0102(ctx, p):
    """Displaced MA (LuxAlgo, DiNapoli 7x5): SMA(length) of closes displaced `disp` bars forward, so the value under the
    current bar is the SMA of `disp` bars ago; a tf close crossing above it -> CE, below -> PE, 09:30-14:30. Index exit:
    the opposite cross."""
    B = ctx.bars(p["tf"])
    return _cross_entries(ctx, B, B.c, B.grid(I.shift(I.sma(B.fc, p["length"]), int(p["disp"]))))


@lux("L0038")
def l0038(ctx, p):
    """MA of MA (LuxAlgo, EMA 20 into EMA 20): the first EMA(length) crossing above its own EMA(length) ('the turn
    detector read') -> CE, below -> PE, 09:30-14:30. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    m1 = I.ema(B.fc, p["length"])
    m2 = I.ema(m1, p["length"])
    return _cross_entries(ctx, B, B.grid(m1), B.grid(m2))


@lux("L0092")
def l0092(ctx, p):
    """GMMA / MA Ribbon (LuxAlgo, Guppy's fixed sets): the average of EMAs 3, 5, 8, 10, 12, 15 crossing above the average
    of EMAs 30, 35, 40, 45, 50, 60 (Bullish Ribbon Cross) -> CE, below -> PE, on tf closes 09:30-14:30. Index exit: the
    opposite ribbon cross."""
    B = ctx.bars(p["tf"])
    s = np.mean([I.ema(B.fc, n) for n in (3, 5, 8, 10, 12, 15)], 0)
    lg = np.mean([I.ema(B.fc, n) for n in (30, 35, 40, 45, 50, 60)], 0)
    return _cross_entries(ctx, B, B.grid(s), B.grid(lg))


@lux("L0074")
def l0074(ctx, p):
    """Williams Alligator (LuxAlgo, standard): SMMA (RMA) of hl2 - Lips `lips`, Teeth `teeth` (offsets are display only,
    per the page). Lips crossing above Teeth -> CE ('upside awakening'), below -> PE, on tf bars 09:30-14:30. Index
    exit: the opposite Lips / Teeth cross."""
    B = ctx.bars(p["tf"])
    m = _hl2(B)
    return _cross_entries(ctx, B, B.grid(I.rma(m, p["lips"])), B.grid(I.rma(m, p["teeth"])))


@njit(cache=True)
def _trama(c, tc):
    n = len(c)
    out = np.full(n, np.nan)
    a = np.nan
    for i in range(n):
        if not (c[i] == c[i]):
            out[i] = a
            continue
        if not (a == a):
            a = c[i]
        elif tc[i] == tc[i]:
            a = a + tc[i] * (c[i] - a)
        out[i] = a
    return out


@lux("L0011")
def l0011(ctx, p):
    """Trend Regularity Adaptive Moving Average (LuxAlgo TRAMA): tc = SMA(length) of 'the highest high or the lowest low
    of `length` bars changed' squared; ama += tc x (close - ama). A tf close crossing above TRAMA -> CE, below -> PE,
    09:30-14:30. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    n = int(p["length"])
    hh = np.sign(np.diff(I.rmax(B.fh, n), prepend=np.nan)) > 0
    ll = np.sign(np.diff(I.rmin(B.fl, n), prepend=np.nan)) < 0
    tc = I.sma((hh | ll).astype(float), n) ** 2
    return _cross_entries(ctx, B, B.c, B.grid(_trama(B.fc, tc)))


@lux("L0068")
def l0068(ctx, p):
    """Rainbow MA Stack (LuxAlgo, Widner's recursive construction): line 1 = SMA(smooth) of closes, each further line an
    SMA(smooth) of the previous, `lines` lines. A tf close above the whole band (all lines), newly -> CE; below it ->
    PE, 09:30-14:30. Index exit: the opposite close through the band."""
    B = ctx.bars(p["tf"])
    x = B.fc
    hi = np.full(len(x), -np.inf)
    lo = np.full(len(x), np.inf)
    for _ in range(int(p["lines"])):
        x = I.sma(x, int(p["smooth"]))
        hi, lo = np.fmax(hi, x), np.fmin(lo, x)
    ok = np.isfinite(x)
    up, dn = B.grid((B.fc > hi) & ok), B.grid((B.fc < lo) & ok)
    Lm, Sm = I.turn_on(up, B), I.turn_on(dn, B)
    return _event_entries(ctx, B, Lm, Sm, exit_masks=(Sm, Lm))


@njit(cache=True)
def _jma(x, length, phase, power):
    n = len(x)
    out = np.full(n, np.nan)
    pr = 0.5 if phase < -100 else (2.5 if phase > 100 else phase / 100.0 + 1.5)
    beta = 0.45 * (length - 1) / (0.45 * (length - 1) + 2)
    alpha = beta ** power
    e0, e1, e2, j = np.nan, 0.0, 0.0, np.nan
    for i in range(n):
        s = x[i]
        if not (s == s):
            out[i] = j
            continue
        if not (e0 == e0):
            e0, j = s, s
        e0 = (1 - alpha) * s + alpha * e0
        e1 = (s - e0) * (1 - beta) + beta * e1
        e2 = (e0 + pr * e1 - j) * (1 - alpha) ** 2 + alpha * alpha * e2
        j = e2 + j
        out[i] = j
    return out


@lux("L0057")
def l0057(ctx, p):
    """JMA (LuxAlgo, the standard published three-stage approximation; length, phase 0, power 2) of tf closes. The JMA
    slope turning up ('the event most systems key on') -> CE, turning down -> PE, 09:30-14:30. Index exit: the opposite
    slope turn."""
    B = ctx.bars(p["tf"])
    j = _jma(B.fc, float(p["length"]), float(p["phase"]), float(p["power"]))
    d = _hold(j > I.shift(j), j < I.shift(j))
    return _flip_entries(ctx, B, d)


@lux("L0082")
def l0082(ctx, p):
    """Coral Trend (LuxAlgo): six cascaded EMAs of alpha 2 / (di + 1), di = (period - 1) / 2 + 1, recombined with the
    constant cd (bfr = -cd^3 i6 + 3(cd^2 + cd^3) i5 - 3(2cd^2 + cd + cd^3) i4 + (1 + 3cd + cd^3 + 3cd^2) i3). The line's
    colour flip (slope turns up / down) -> CE / PE ('the trend call'), 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    di = (p["period"] - 1) / 2.0 + 1
    span = di                                          # EMA alpha 2 / (span + 1) = the Coral stage's c1
    cd = p["cd"]
    st = []
    x = B.fc
    for _ in range(6):
        x = pd.Series(x).ewm(span=span, adjust=False).mean().to_numpy()
        st.append(x)
    i3, i4, i5, i6 = st[2], st[3], st[4], st[5]
    bfr = -cd ** 3 * i6 + 3 * (cd ** 2 + cd ** 3) * i5 - 3 * (2 * cd ** 2 + cd + cd ** 3) * i4 \
        + (1 + 3 * cd + cd ** 3 + 3 * cd ** 2) * i3
    bfr[np.arange(len(bfr)) < 6 * int(np.ceil(span))] = np.nan     # warm-up
    d = _hold(bfr > I.shift(bfr), bfr < I.shift(bfr))
    return _flip_entries(ctx, B, d)


@njit(cache=True)
def _itrend(p, a):
    n = len(p)
    it = np.full(n, np.nan)
    k = 0
    for i in range(n):
        if not (p[i] == p[i]):
            it[i] = it[i - 1] if i > 0 else np.nan
            continue
        k += 1
        if k < 7 or i < 2 or not (p[i - 1] == p[i - 1]) or not (p[i - 2] == p[i - 2]):
            if i >= 2 and p[i - 1] == p[i - 1] and p[i - 2] == p[i - 2]:
                it[i] = (p[i] + 2 * p[i - 1] + p[i - 2]) / 4.0
            else:
                it[i] = p[i]
            continue
        it[i] = (a - a * a / 4) * p[i] + 0.5 * a * a * p[i - 1] - (a - 0.75 * a * a) * p[i - 2] \
            + 2 * (1 - a) * it[i - 1] - (1 - a) ** 2 * it[i - 2]
    return it


@lux("L0065")
def l0065(ctx, p):
    """Ehlers Instantaneous Trendline (LuxAlgo, the simplified single-alpha recursion on hl2, FIR warm-up): trigger =
    2 x trendline - trendline 2 bars back. The trigger crossing above the trendline -> CE, below -> PE ('the classic
    entry and exit events'), on tf bars 09:30-14:30. Index exit: the opposite trigger cross."""
    B = ctx.bars(p["tf"])
    it = _itrend(_hl2(B), float(p["alpha"]))
    trig = 2 * it - I.shift(it, 2)
    return _cross_entries(ctx, B, B.grid(trig), B.grid(it))


@njit(cache=True)
def _mama(price, fast, slow):
    n = len(price)
    mama = np.full(n, np.nan)
    fama = np.full(n, np.nan)
    sm = np.zeros(n)
    de = np.zeros(n)
    i1 = np.zeros(n)
    q1 = np.zeros(n)
    i2p, q2p, rep, imp, per, php = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
    m, f = np.nan, np.nan
    start = -1
    for i in range(n):
        x = price[i]
        if not (x == x):
            mama[i], fama[i] = m, f
            if i > 0:
                sm[i], de[i], i1[i], q1[i] = sm[i - 1], de[i - 1], i1[i - 1], q1[i - 1]
            continue
        if start < 0:
            start = i
        if i - start < 6:
            sm[i] = x
            m, f = x, x
            mama[i], fama[i] = m, f
            continue
        sm[i] = (4 * x + 3 * price[i - 1] + 2 * price[i - 2] + price[i - 3]) / 10.0
        adj = 0.075 * per + 0.54
        de[i] = (0.0962 * sm[i] + 0.5769 * sm[i - 2] - 0.5769 * sm[i - 4] - 0.0962 * sm[i - 6]) * adj
        q1[i] = (0.0962 * de[i] + 0.5769 * de[i - 2] - 0.5769 * de[i - 4] - 0.0962 * de[i - 6]) * adj
        i1[i] = de[i - 3]
        ji = (0.0962 * i1[i] + 0.5769 * i1[i - 2] - 0.5769 * i1[i - 4] - 0.0962 * i1[i - 6]) * adj
        jq = (0.0962 * q1[i] + 0.5769 * q1[i - 2] - 0.5769 * q1[i - 4] - 0.0962 * q1[i - 6]) * adj
        i2 = 0.2 * (i1[i] - jq) + 0.8 * i2p
        q2 = 0.2 * (q1[i] + ji) + 0.8 * q2p
        re = 0.2 * (i2 * i2p + q2 * q2p) + 0.8 * rep
        im = 0.2 * (i2 * q2p - q2 * i2p) + 0.8 * imp
        i2p, q2p, rep, imp = i2, q2, re, im
        pp = per
        if im != 0 and re != 0:
            pp = 360.0 / (np.degrees(np.arctan(im / re)))
        if per > 0:
            pp = min(pp, 1.5 * per)
            pp = max(pp, 0.67 * per)
        pp = min(max(pp, 6.0), 50.0)
        per = 0.2 * pp + 0.8 * per
        ph = php
        if i1[i] != 0:
            ph = np.degrees(np.arctan(q1[i] / i1[i]))
        dp = php - ph
        php = ph
        if dp < 1:
            dp = 1.0
        al = fast / dp
        al = min(max(al, slow), fast)
        m = al * x + (1 - al) * m
        f = 0.5 * al * m + (1 - 0.5 * al) * f
        mama[i], fama[i] = m, f
    return mama, fama


@lux("L0070")
def l0070(ctx, p):
    """MAMA/FAMA (LuxAlgo, Ehlers' MESA adaptive pair on hl2, fast limit 0.5, slow limit 0.05): MAMA crossing above FAMA
    -> CE, below -> PE ('the conventional long / short bias'), on tf bars 09:30-14:30. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    m, f = _mama(_hl2(B), float(p["fast"]), float(p["slow"]))
    return _cross_entries(ctx, B, B.grid(m), B.grid(f))


@njit(cache=True)
def _uhl(src, sma, var):
    n = len(src)
    cma = np.full(n, np.nan)
    cts = np.full(n, np.nan)
    a, b = np.nan, np.nan
    for i in range(n):
        if not (sma[i] == sma[i]) or not (var[i] == var[i]) or not (src[i] == src[i]):
            cma[i], cts[i] = a, b
            continue
        if not (a == a):
            a, b = sma[i], src[i]
        v3 = (a - sma[i]) ** 2
        k = 0.0 if (v3 <= 0 or v3 < var[i]) else 1 - var[i] / v3
        a = a + k * (sma[i] - a)
        v4 = (b - src[i]) ** 2
        k2 = 0.0 if (v4 <= 0 or v4 < var[i]) else 1 - var[i] / v4
        b = b + k2 * (src[i] - b)
        cma[i], cts[i] = a, b
    return cma, cts


@lux("L0107")
def l0107(ctx, p):
    """UHL Adaptive MA (LuxAlgo, Uhl's corrected MA): the variance of `length` tf closes gates each step (k = 1 -
    variance / squared distance, 0 inside the noise) of the corrected MA toward the SMA(length) and of the trend-step
    line toward the close. The trend-step line crossing above the corrected MA -> CE, below -> PE (the two-line states),
    09:30-14:30. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    n = int(p["length"])
    sma = I.sma(B.fc, n)
    var = I.rstd(B.fc, n) ** 2
    cma, cts = _uhl(B.fc, sma, var)
    return _cross_entries(ctx, B, B.grid(cts), B.grid(cma))


@lux("L0071")
def l0071(ctx, p):
    """Average Directional Index (LuxAlgo, Wilder 14 / 14): +DI crossing above -DI while the ADX rises (above its previous
    bar) -> CE; -DI over +DI while the ADX rises -> PE ('a DI cross while ADX rises is the classic entry'), on tf bars
    09:30-14:30. Index exit: the opposite DI cross."""
    B = ctx.bars(p["tf"])
    pdi, mdi, ax = (B.grid(x) for x in I.adx(B.fh, B.fl, B.fc, p["length"]))
    rising = ax > B.prev(ax)
    up, dn = I.cross_up(pdi, mdi, B), I.cross_dn(pdi, mdi, B)
    return _event_entries(ctx, B, up & rising, dn & rising, exit_masks=(dn, up))


# ================================================================================================ counts and structure
@njit(cache=True)
def _momentum_flip(c, cmp, need):
    """Reversal Signals: a run of `need` closes below the close `cmp` bars earlier completes a bullish momentum phase;
    the first later bullish price flip (a close above the close cmp bars earlier) is the long signal. Mirror for short.
    A completed phase on the other side cancels a waiting one."""
    n = len(c)
    sigL = np.zeros(n, np.bool_)
    sigS = np.zeros(n, np.bool_)
    cb, cs = 0, 0
    armL, armS = False, False
    for i in range(cmp, n):
        if not (c[i] == c[i]) or not (c[i - cmp] == c[i - cmp]):
            continue
        below = c[i] < c[i - cmp]
        above = c[i] > c[i - cmp]
        cb = cb + 1 if below else 0
        cs = cs + 1 if above else 0
        if armL and above:
            sigL[i] = True
            armL = False
        elif armS and below:
            sigS[i] = True
            armS = False
        if cb == need:
            armL, armS = True, False
        if cs == need:
            armS, armL = True, False
    return sigL, sigS


@lux("L0006")
def l0006(ctx, p):
    """Reversal Signals (LuxAlgo, the momentum-phase setup): `phase` consecutive tf closes below the close `cmp` bars
    earlier complete a bullish momentum phase; the first later bar closing above the close `cmp` bars earlier (the price
    flip) prints the L -> CE; the mirror prints S -> PE, 09:30-14:30. A completed opposite phase cancels a waiting one.
    No index exit (the risk levels are optional)."""
    B = ctx.bars(p["tf"])
    L, S = _momentum_flip(B.fc, int(p["cmp"]), int(p["phase"]))
    return _event_entries(ctx, B, B.grid(L), B.grid(S))


@njit(cache=True)
def _sequencer(h, l, c, cmp, prep, lead):
    n = len(c)
    sigL = np.zeros(n, np.bool_)
    sigS = np.zeros(n, np.bool_)
    pb, ps = 0, 0
    lb_on, ls_on = False, False
    lbc, lsc = 0, 0
    for i in range(max(cmp, 2), n):
        if not (c[i] == c[i]) or not (c[i - cmp] == c[i - cmp]):
            continue
        pb = pb + 1 if c[i] < c[i - cmp] else 0
        ps = ps + 1 if c[i] > c[i - cmp] else 0
        if lb_on and c[i] <= l[i - 2]:
            lbc += 1
            if lbc == lead:
                sigL[i] = True
                lb_on = False
        if ls_on and c[i] >= h[i - 2]:
            lsc += 1
            if lsc == lead:
                sigS[i] = True
                ls_on = False
        if pb == prep:                      # bullish preparation complete: arms the bullish lead-up, cancels the bearish
            if not lb_on:
                lb_on, lbc = True, 0
            ls_on = False
        if ps == prep:
            if not ls_on:
                ls_on, lsc = True, 0
            lb_on = False
    return sigL, sigS


@lux("L0045")
def l0045(ctx, p):
    """Sequencer (LuxAlgo, standard preparation, cancellation on): `prep` consecutive tf closes below the close `cmp`
    bars earlier complete a bullish preparation; it arms the Lead-Up, whose counts (not necessarily consecutive) are
    closes at or below the low 2 bars earlier; the `lead`-th completes it -> CE (a potential reversal higher). Mirror
    (closes above the close cmp back, then closes at or above the high 2 back) -> PE. An opposing preparation cancels a
    running Lead-Up. 09:30-14:30. No index exit."""
    B = ctx.bars(p["tf"])
    L, S = _sequencer(B.fh, B.fl, B.fc, int(p["cmp"]), int(p["prep"]), int(p["lead"]))
    return _event_entries(ctx, B, B.grid(L), B.grid(S))


@njit(cache=True)
def _continuation(o, h, l, c, sh1, sh2, sl1, sl1b, sl2, slh1b, minp, maxp, retr, tr):
    """Continuation state machine, both sides. Up: armed while the last two confirmed swing highs and lows both rise;
    the impulse runs from the last confirmed swing low to the highest high since; a pause is >= minp bars with no new
    high; a close above the impulse high resolves it when the pause is <= maxp bars, gave back <= retr of the leg and
    its mean true range is below the leg's. The stop level is the pause low. Mirror for down."""
    n = len(c)
    sigL = np.zeros(n, np.bool_)
    sigS = np.zeros(n, np.bool_)
    stp = np.full(n, np.nan)
    for i in range(1, n):
        if not (c[i] == c[i]):
            continue
        # ---- up
        if sh1[i] > sh2[i] and sl1[i] > sl2[i] and sl1b[i] >= 0:
            j0 = int(sl1b[i])
            hi, hb = -1e300, -1
            for q in range(j0, i):
                if h[q] >= hi:
                    hi, hb = h[q], q
            if hb >= 0 and c[i] > hi:
                plen = i - 1 - hb
                if plen >= minp and plen <= maxp:
                    plo, trp, trl = 1e300, 0.0, 0.0
                    for q in range(hb + 1, i):
                        plo = min(plo, l[q])
                        trp += tr[q]
                    for q in range(j0, hb + 1):
                        trl += tr[q]
                    leg = hi - sl1[i]
                    if leg > 0 and (hi - plo) / leg <= retr and plo > sl1[i] and trp / plen < trl / (hb - j0 + 1):
                        sigL[i] = True
                        stp[i] = plo
        # ---- down
        if sh1[i] < sh2[i] and sl1[i] < sl2[i] and slh1b[i] >= 0:
            j0 = int(slh1b[i])
            lo, lbb = 1e300, -1
            for q in range(j0, i):
                if l[q] <= lo:
                    lo, lbb = l[q], q
            if lbb >= 0 and c[i] < lo:
                plen = i - 1 - lbb
                if plen >= minp and plen <= maxp:
                    phi, trp, trl = -1e300, 0.0, 0.0
                    for q in range(lbb + 1, i):
                        phi = max(phi, h[q])
                        trp += tr[q]
                    for q in range(j0, lbb + 1):
                        trl += tr[q]
                    leg = sh1[i] - lo
                    if leg > 0 and (phi - lo) / leg <= retr and phi < sh1[i] and trp / plen < trl / (lbb - j0 + 1):
                        sigS[i] = True
                        stp[i] = phi
    return sigL, sigS, stp


@lux("L0049")
def l0049(ctx, p):
    """Continuation (LuxAlgo, close resolution, range contraction on; volume contraction skipped, no index volume):
    swings of `swing` bars each side (known `swing` bars later). Up: two rising swing highs and two rising swing lows;
    the impulse leg runs from the last swing low to the highest high since; after a pause of min_pause..max_pause bars
    without a new high that gave back at most retr % of the leg and whose mean true range is below the leg's, a close
    above the impulse high -> CE. Mirror -> PE. 09:30-14:30. Index stop: the pause extreme (the page's stop level)."""
    B = ctx.bars(p["tf"])
    s = int(p["swing"])
    sh1, sh1b, sh2, _, sl1, sl1b, sl2, _ = I.swings(B.fh, B.fl, s)
    tr = np.nan_to_num(I.true_range(B.fh, B.fl, B.fc))
    L, S, stp = _continuation(B.fo, B.fh, B.fl, B.fc, sh1, sh2, sl1, sl1b, sl2, sh1b, int(p["min_pause"]),
                              int(p["max_pause"]), p["retr"] / 100.0, tr)
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=LO, hi=HI, extra=dict(stp=B.grid(stp)))
    return I.exits(ctx, e, stop=e["stp"])


# ================================================================================================ concept pages with a rule
@lux("C0323")
def c0323(ctx, p):
    """Ichimoku Signals (LuxAlgo concept, 9 / 26 / 52): a TK cross (Tenkan crossing Kijun) graded strong - a bullish
    cross with the close above the cloud (spans A / B as plotted 26 bars ahead, i.e. computed 26 bars back) and the
    Chikou clear (close above the close 26 bars back) -> CE; the mirror -> PE, on tf bars 09:30-14:30. Index exit: the
    opposite TK cross."""
    B = ctx.bars(p["tf"])
    a, b, c = 9, 26, 52
    ten = (I.rmax(B.fh, a) + I.rmin(B.fl, a)) / 2
    kij = (I.rmax(B.fh, b) + I.rmin(B.fl, b)) / 2
    sa = I.shift((ten + kij) / 2, b)
    sb = I.shift((I.rmax(B.fh, c) + I.rmin(B.fl, c)) / 2, b)
    chik = I.shift(B.fc, b)
    ten, kij, sa, sb, chik = (B.grid(x) for x in (ten, kij, sa, sb, chik))
    top, bot = np.fmax(sa, sb), np.fmin(sa, sb)
    up, dn = I.cross_up(ten, kij, B), I.cross_dn(ten, kij, B)
    L = up & (B.c > top) & (B.c > chik)
    S = dn & (B.c < bot) & (B.c < chik)
    return _event_entries(ctx, B, L, S, exit_masks=(dn, up))


@njit(cache=True)
def _range_filter(x, r):
    n = len(x)
    f = np.full(n, np.nan)
    prev = np.nan
    for i in range(n):
        if not (x[i] == x[i]) or not (r[i] == r[i]):
            f[i] = prev
            continue
        if not (prev == prev):
            prev = x[i]
        if x[i] > prev:
            v = x[i] - r[i]
            prev = prev if v < prev else v
        else:
            v = x[i] + r[i]
            prev = prev if v > prev else v
        f[i] = prev
    return f


@lux("C0538")
def c0538(ctx, p):
    """Range Filter (LuxAlgo concept; DonovanWall's filter, buy-and-sell form): the range = EMA(2 x per - 1) of
    EMA(per) of |close - previous close|, x mult; the filter steps toward the close only by what exceeds that range.
    Long condition: close above the filter while it last stepped up; short: below it while it last stepped down; the
    first long after a short state -> CE, the first short after a long -> PE, on tf closes 09:30-14:30. Index exit: the
    opposite signal."""
    B = ctx.bars(p["tf"])
    x = B.fc
    per = int(p["per"])
    av = I.ema(np.abs(x - I.shift(x)), per)
    r = I.ema(av, 2 * per - 1) * p["mult"]
    f = _range_filter(x, r)
    step = np.sign(f - I.shift(f))
    lastdir = pd.Series(np.where(step != 0, step, np.nan)).ffill().to_numpy()
    lc = (x > f) & (lastdir > 0)
    sc = (x < f) & (lastdir < 0)
    d = _hold(lc, sc)
    return _flip_entries(ctx, B, d)
