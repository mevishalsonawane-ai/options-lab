"""R229 slice g (PREREG.md): Support/Resistance & Levels, Statistics, Machine Learning. Plain-English notes, 14 Dec 2026.

Every rule below is read on the index (NIFTY / SENSEX) on tf-minute bars from 09:15 (one continuous series per index, as a
chart), decided at a bar close, filled at the next minute's open; up -> CE, down -> PE. Swing points are known only after
their right-hand bars (R220's `swings`). Numbers a LuxAlgo page does not print are fixed here and stated in the catalogue
row's notes ("assumed"). Items whose rule is an R220 strategy call R220's own function.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit

from r229sig import WIN, lux  # noqa: I001  (first: it puts R220's folders on the path)
import r220ind as I
import r220sig as SG220
from r220ind import LAST, N, dec  # noqa: F401

NAN = np.nan


# ================================================================================================ helpers
def _up(a, b):
    """Flat cross up: a above b now, at or below it on the previous bar (NaN never crosses)."""
    return (a > b) & (I.shift(a) <= I.shift(b))


def _dn(a, b):
    return (a < b) & (I.shift(a) >= I.shift(b))


def _ent(B, L, S, extra=None, first="all"):
    """Entries from flat masks (or (nd, nb) grids) in the default window."""
    L = B.grid(L) if np.ndim(L) == 1 else L
    S = B.grid(S) if np.ndim(S) == 1 else S
    ex = None if extra is None else {k: (B.grid(v) if np.ndim(v) == 1 else v) for k, v in extra.items()}
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], first=first, extra=ex)


def _flip(ctx, e, B, xl, xs):
    """The item's own index exit: a later bar where the exit flag for the trade's side holds (flat masks)."""
    return I.exits(ctx, e, flip=(B.grid(np.asarray(xl, bool)), B.grid(np.asarray(xs, bool))), B=B)


def _stop(ctx, e, key="st", tkey=None):
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e[key], tgt=None if tkey is None else e[tkey])


def _barsum(ctx, B, a):
    """Per-bar sum of a minute series (NaN where the bar has none), flat."""
    if a is None:
        return np.full(B.nb * ctx.nd, np.nan)
    nd, tf, nb = ctx.nd, B.tf, B.nb
    pad = nb * tf - N
    x = np.concatenate([np.asarray(a, float), np.full((nd, pad), np.nan)], 1).reshape(nd, nb, tf)
    ok = np.isfinite(x).any(2)
    return np.where(ok, np.nansum(np.where(np.isfinite(x), x, 0.0), 2), np.nan).reshape(-1)


def _run(f, x, *args):
    """Run a recursive filter from the series' first value on (the flat closes start with NaN where an index has no
    early data; a recursion would carry that NaN forever). Output NaN before it."""
    x = np.asarray(x, float)
    ok = np.isfinite(x)
    if not ok.any():
        return np.full(len(x), np.nan)
    k = int(np.argmax(ok))
    out = f(np.ascontiguousarray(x[k:]), *args)
    if isinstance(out, tuple):
        return tuple(np.r_[np.full(k, np.nan), o] for o in out)
    return np.r_[np.full(k, np.nan), out]


def _first(x):
    ok = np.isfinite(x)
    return int(np.argmax(ok)) if ok.any() else len(x)


def _atr(B, n):
    return I.atr(B.fh, B.fl, B.fc, n)


# ================================================================================================ numba engines
@njit(cache=True)
def _retest(h, l, c, R, S, win):
    """After a close crosses a swing level, the first later bar (within win bars) that comes back to it and closes on the
    break side; a close back through the level cancels."""
    n = len(c)
    L = np.zeros(n, np.bool_)
    Sx = np.zeros(n, np.bool_)
    lu, tu, ld, td = np.nan, -1, np.nan, -1
    for i in range(1, n):
        if lu == lu:
            if i - tu > win:
                lu = np.nan
            elif l[i] <= lu and c[i] > lu:
                L[i] = True
                lu = np.nan
            elif c[i] < lu:
                lu = np.nan
        if ld == ld:
            if i - td > win:
                ld = np.nan
            elif h[i] >= ld and c[i] < ld:
                Sx[i] = True
                ld = np.nan
            elif c[i] > ld:
                ld = np.nan
        if R[i] == R[i] and R[i - 1] == R[i - 1] and c[i] > R[i] and c[i - 1] <= R[i - 1]:
            lu, tu = R[i], i
        if S[i] == S[i] and S[i - 1] == S[i - 1] and c[i] < S[i] and c[i - 1] >= S[i - 1]:
            ld, td = S[i], i
    return L, Sx


@njit(cache=True)
def _dtfx(h, l, c, sh, shb, sl, slb, lev):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    ua, da = False, False
    u0, u1, d0, d1 = 0.0, 0.0, 0.0, 0.0
    used_h, used_l = -1.0, -1.0
    for i in range(1, n):
        if ua:
            lv = u0 + lev * (u1 - u0)
            if c[i] < u0:
                ua = False
            elif l[i] <= lv and c[i] > lv:
                L[i] = True
                st[i] = u0
                ua = False
        if da:
            lv = d0 - lev * (d0 - d1)
            if c[i] > d0:
                da = False
            elif h[i] >= lv and c[i] < lv:
                S[i] = True
                st[i] = d0
                da = False
        if sh[i] == sh[i] and shb[i] != used_h and c[i] > sh[i] and not (c[i - 1] > sh[i - 1]):
            j0 = int(shb[i])
            mn = 1e18
            for j in range(j0, i + 1):
                if l[j] < mn:
                    mn = l[j]
            u0, u1, ua = mn, sh[i], True
            used_h = shb[i]
        if sl[i] == sl[i] and slb[i] != used_l and c[i] < sl[i] and not (c[i - 1] < sl[i - 1]):
            j0 = int(slb[i])
            mx = -1e18
            for j in range(j0, i + 1):
                if h[j] > mx:
                    mx = h[j]
            d0, d1, da = mx, sl[i], True
            used_l = slb[i]
    return L, S, st


@njit(cache=True)
def _golden(h, l, c, sh, shb, sl, slb, a1, a2, inv):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    ba, sa = False, False
    bt, bb, bi, tb = 0.0, 0.0, 0.0, -1
    stp, sbo, si, ts = 0.0, 0.0, 0.0, -1
    for i in range(1, n):
        if ba and i > tb:
            if c[i] < bb:
                ba = False
            elif l[i] <= bt and c[i] > bt:
                L[i] = True
                st[i] = bi
                ba = False
        if sa and i > ts:
            if c[i] > sbo:
                sa = False
            elif h[i] >= stp and c[i] < stp:
                S[i] = True
                st[i] = si
                sa = False
        if shb[i] != shb[i - 1] and shb[i] >= 0 and slb[i] >= 0 and shb[i] > slb[i]:
            H, Lo = sh[i], sl[i]
            R = H - Lo
            if R > 0:
                bt, bb, bi, tb, ba = H - a1 * R, H - a2 * R, H - inv * R, i, True
        if slb[i] != slb[i - 1] and slb[i] >= 0 and shb[i] >= 0 and slb[i] > shb[i]:
            H, Lo = sh[i], sl[i]
            R = H - Lo
            if R > 0:
                stp, sbo, si, ts, sa = Lo + a1 * R, Lo + a2 * R, Lo + inv * R, i, True
    return L, S, st


@njit(cache=True)
def _fibrange(c, sh, shb, sl, slb, b0, b1, cnt):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    act = False
    up, dn = 0.0, 0.0
    cu, cd = 0, 0
    for i in range(1, n):
        if act:
            cu = cu + 1 if c[i] > up else 0
            cd = cd + 1 if c[i] < dn else 0
            if cu > cnt:
                L[i] = True
                act = False
            elif cd > cnt:
                S[i] = True
                act = False
            continue
        if (shb[i] != shb[i - 1] or slb[i] != slb[i - 1]) and sh[i] == sh[i] and sl[i] == sl[i] and sh[i] > sl[i]:
            R = sh[i] - sl[i]
            up, dn = sl[i] + b1 * R, sl[i] + b0 * R
            cu, cd, act = 0, 0, True
    return L, S


@njit(cache=True)
def _murrey_frame(hi, lo):
    """Murrey Math frame (the common public script): fractal, octave by powers of two, then the x / y refinement."""
    if hi >= 25000 and hi <= 250000:
        fr = 100000.0
    elif hi >= 2500:
        fr = 10000.0
    elif hi >= 250:
        fr = 1000.0
    elif hi >= 25:
        fr = 100.0
    else:
        fr = 12.5
    if hi > 250000:
        fr = 1000000.0
    rng = hi - lo
    if not (rng > 0):
        return np.nan, np.nan
    s = math.floor(math.log(fr / rng) / math.log(2.0))
    octave = fr * 0.5 ** s
    mn = math.floor(lo / octave) * octave
    mx = mn + octave if mn + octave > hi else mn + 2 * octave
    d = mx - mn
    x1 = mn + d / 2 if (lo >= 3 * d / 16 + mn and hi <= 9 * d / 16 + mn) else 0.0
    x2 = mn + d / 2 if (lo >= mn - d / 8 and hi <= 5 * d / 8 + mn and x1 == 0) else 0.0
    x3 = mn + 3 * d / 4 if (lo >= mn + 7 * d / 16 and hi <= 13 * d / 16 + mn) else 0.0
    x4 = mx if (lo >= mn + 3 * d / 8 and hi <= 9 * d / 8 + mn and x3 == 0) else 0.0
    x5 = mn + 3 * d / 4 if (lo >= mn + d / 8 and hi <= 7 * d / 8 + mn and x1 + x2 + x3 + x4 == 0) else 0.0
    x6 = mx if (x1 + x2 + x3 + x4 + x5 == 0) else 0.0
    fh = x1 + x2 + x3 + x4 + x5 + x6
    y1 = mn if x1 > 0 else 0.0
    y2 = mn + d / 4 if x2 > 0 else 0.0
    y3 = mn + d / 4 if x3 > 0 else 0.0
    y4 = mn + d / 2 if x4 > 0 else 0.0
    y5 = mn + d / 2 if x5 > 0 else 0.0
    y6 = mn if (fh > 0 and y1 + y2 + y3 + y4 + y5 == 0) else 0.0
    fl = y1 + y2 + y3 + y4 + y5 + y6
    return fl, fh


@njit(cache=True)
def _murrey(h, l, c, F):
    n = len(c)
    mid = np.full(n, np.nan)
    fresh = np.zeros(n, np.bool_)
    last = -10 ** 9
    lo8, hi8 = np.nan, np.nan
    esc = False
    for i in range(F, n):
        if i - last >= F or esc or not (lo8 == lo8):
            hh, ll = -1e18, 1e18
            for j in range(i - F, i):
                if h[j] > hh:
                    hh = h[j]
                if l[j] < ll:
                    ll = l[j]
            lo8, hi8 = _murrey_frame(hh, ll)
            last = i
            fresh[i] = True
            esc = False
        if lo8 == lo8:
            mid[i] = (lo8 + hi8) / 2
            m = (hi8 - lo8) / 8
            if c[i] > hi8 + 2 * m or c[i] < lo8 - 2 * m:
                esc = True
    return mid, fresh


@njit(cache=True)
def _liqchan(o, h, l, c, w):
    n = len(c)
    up = np.full(n, np.nan)
    dn = np.full(n, np.nan)
    for i in range(w - 1, n):
        bt, bb = -1e18, 1e18
        for j in range(i - w + 1, i + 1):
            t = max(o[j], c[j])
            b = min(o[j], c[j])
            if t > bt:
                bt = t
            if b < bb:
                bb = b
        u, d = 1e18, -1e18
        for j in range(i - w + 1, i + 1):
            if h[j] >= bt and h[j] < u:
                u = h[j]
            if l[j] <= bb and l[j] > d:
                d = l[j]
        up[i], dn[i] = u, d
    return up, dn


@njit(cache=True)
def _fibprog(c, atr, size, seq):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    fib = np.array([1.0, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 34.0, 55.0, 89.0, 144.0, 233.0, 377.0, 610.0])
    cen = np.nan
    k, cnt = 0, 0
    for i in range(n):
        if not (atr[i] == atr[i]) or not (c[i] == c[i]):
            continue
        if not (cen == cen):
            cen = c[i]
            continue
        thr = size * atr[i] * fib[min(k, 14)]
        if abs(c[i] - cen) > thr:
            cnt += 1
            k += 1
            if cnt > seq:
                if c[i] > cen:
                    L[i] = True
                elif c[i] < cen:
                    S[i] = True
                cen = c[i]
                k, cnt = 0, 0
    return L, S


@njit(cache=True)
def _fresh(h, l, c, shn, sln, atr, mult, maxlv, gap, acc):
    """Level Freshness & Decay: swing-born levels; the first test of a zero-touch level that is not closed beyond."""
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    sv = np.full(maxlv, np.nan)
    sb = np.zeros(maxlv, np.int64)
    stc = np.zeros(maxlv, np.int64)
    slt = np.full(maxlv, -1000000, np.int64)
    sbr = np.zeros(maxlv, np.int64)
    rv = np.full(maxlv, np.nan)
    rb = np.zeros(maxlv, np.int64)
    rtc = np.zeros(maxlv, np.int64)
    rlt = np.full(maxlv, -1000000, np.int64)
    rbr = np.zeros(maxlv, np.int64)
    for i in range(1, n):
        hw = mult * atr[i]
        if hw == hw:
            for k in range(maxlv):
                v = sv[k]
                if not (v == v) or i <= sb[k]:
                    continue
                if c[i] < v - hw:
                    sbr[k] += 1
                    if sbr[k] >= acc:
                        sv[k] = np.nan
                    continue
                sbr[k] = 0
                if l[i] <= v + hw and i - slt[k] >= gap:
                    if stc[k] == 0:
                        L[i] = True
                        st[i] = v - hw if not (st[i] == st[i]) else st[i]
                    stc[k] += 1
                    slt[k] = i
            for k in range(maxlv):
                v = rv[k]
                if not (v == v) or i <= rb[k]:
                    continue
                if c[i] > v + hw:
                    rbr[k] += 1
                    if rbr[k] >= acc:
                        rv[k] = np.nan
                    continue
                rbr[k] = 0
                if h[i] >= v - hw and i - rlt[k] >= gap:
                    if rtc[k] == 0:
                        S[i] = True
                        if not L[i]:
                            st[i] = v + hw
                    rtc[k] += 1
                    rlt[k] = i
        if sln[i] == sln[i]:                      # a new swing low confirmed on this bar: a support level (oldest out)
            k = int(np.argmin(sb))
            for q in range(maxlv):
                if not (sv[q] == sv[q]):
                    k = q
                    break
            sv[k], sb[k], stc[k], slt[k], sbr[k] = sln[i], i, 0, -1000000, 0
        if shn[i] == shn[i]:
            k = int(np.argmin(rb))
            for q in range(maxlv):
                if not (rv[q] == rv[q]):
                    k = q
                    break
            rv[k], rb[k], rtc[k], rlt[k], rbr[k] = shn[i], i, 0, -1000000, 0
    return L, S, st


@njit(cache=True)
def _malay(h, l, c, an, vn, sa, sv_, atr, buf, life, maxlv):
    """Malaysian SnR: close-chart peaks (A, resistance) and valleys (V, support), fresh until a wick touches them, role
    flipped (and fresh again) by a close through; a storyline from a larger close-chart turn."""
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    val = np.full(maxlv, np.nan)
    role = np.zeros(maxlv)
    fr = np.zeros(maxlv, np.bool_)
    born = np.zeros(maxlv, np.int64)
    story = 0.0
    for i in range(1, n):
        if sa[i] == sa[i] and c[i] > sa[i] and c[i - 1] <= sa[i - 1]:
            story = 1.0
        if sv_[i] == sv_[i] and c[i] < sv_[i] and c[i - 1] >= sv_[i - 1]:
            story = -1.0
        a = atr[i]
        hitL, hitS = np.nan, np.nan
        for k in range(maxlv):
            v = val[k]
            if not (v == v) or i <= born[k]:
                continue
            if i - born[k] > life:
                val[k] = np.nan
                continue
            if role[k] > 0:
                if c[i] < v:
                    role[k], fr[k] = -1.0, True
                elif fr[k] and l[i] <= v:
                    fr[k] = False
                    if story > 0 and not (hitL == hitL):
                        hitL = v
            else:
                if c[i] > v:
                    role[k], fr[k] = 1.0, True
                elif fr[k] and h[i] >= v:
                    fr[k] = False
                    if story < 0 and not (hitS == hitS):
                        hitS = v
        if hitL == hitL and a == a:
            L[i] = True
            st[i] = hitL - buf * a
            best = np.nan
            for k in range(maxlv):
                if val[k] == val[k] and fr[k] and role[k] < 0 and val[k] > c[i] and (not (best == best) or val[k] < best):
                    best = val[k]
            tg[i] = best
        elif hitS == hitS and a == a:
            S[i] = True
            st[i] = hitS + buf * a
            best = np.nan
            for k in range(maxlv):
                if val[k] == val[k] and fr[k] and role[k] > 0 and val[k] < c[i] and (not (best == best) or val[k] > best):
                    best = val[k]
            tg[i] = best
        for which in range(2):
            x = an[i] if which == 0 else vn[i]
            if x == x:
                k = int(np.argmin(born))
                for q in range(maxlv):
                    if not (val[q] == val[q]):
                        k = q
                        break
                val[k], role[k], fr[k], born[k] = x, (-1.0 if which == 0 else 1.0), True, i
    return L, S, st, tg


@njit(cache=True)
def _rolerev(o, h, l, c, newp, atr, tol, mint, bbuf, exc, win, sbuf, rr, maxlv):
    """Role Reversal: swing levels touched >= mint times (swings within tol ATR merge); a full-bodied close through a
    level (open on one side, close beyond it by bbuf ATR); price then travels exc ATR away; the first return to the level
    within win bars: a close on the break side = Flip Held (with the break), else = Failed Flip (against it)."""
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    val = np.full(maxlv, np.nan)
    cntv = np.zeros(maxlv)
    state = np.zeros(maxlv)
    bt = np.zeros(maxlv, np.int64)
    ext = np.zeros(maxlv)
    age = np.zeros(maxlv, np.int64)
    for i in range(1, n):
        a = atr[i]
        if not (a == a):
            continue
        done = False
        for k in range(maxlv):
            v = val[k]
            if not (v == v):
                continue
            if state[k] == 0:
                if cntv[k] >= mint:
                    if o[i] < v and c[i] > v + bbuf * a:
                        state[k], bt[k], ext[k] = 1.0, i, h[i]
                    elif o[i] > v and c[i] < v - bbuf * a:
                        state[k], bt[k], ext[k] = -1.0, i, l[i]
                continue
            if i - bt[k] > win:
                val[k] = np.nan
                continue
            if state[k] > 0:
                if ext[k] >= v + exc * a and l[i] <= v + bbuf * a and not done:
                    if c[i] > v:
                        L[i] = True
                        st[i] = v - sbuf * a
                        tg[i] = c[i] + rr * (c[i] - st[i])
                    else:
                        S[i] = True
                        st[i] = ext[k]
                        tg[i] = c[i] - rr * (st[i] - c[i])
                    done = True
                    val[k] = np.nan
                    continue
                if h[i] > ext[k]:
                    ext[k] = h[i]
            else:
                if ext[k] <= v - exc * a and h[i] >= v - bbuf * a and not done:
                    if c[i] < v:
                        S[i] = True
                        st[i] = v + sbuf * a
                        tg[i] = c[i] - rr * (st[i] - c[i])
                    else:
                        L[i] = True
                        st[i] = ext[k]
                        tg[i] = c[i] + rr * (c[i] - st[i])
                    done = True
                    val[k] = np.nan
                    continue
                if l[i] < ext[k]:
                    ext[k] = l[i]
        x = newp[i]
        if x == x:
            hit = -1
            for k in range(maxlv):
                if val[k] == val[k] and state[k] == 0 and abs(val[k] - x) <= tol * a:
                    hit = k
                    break
            if hit >= 0:
                val[hit] = (val[hit] * cntv[hit] + x) / (cntv[hit] + 1)
                cntv[hit] += 1
                age[hit] = i
            else:
                k = int(np.argmin(age))
                for q in range(maxlv):
                    if not (val[q] == val[q]):
                        k = q
                        break
                val[k], cntv[k], state[k], age[k] = x, 1.0, 0.0, i
    return L, S, st, tg


@njit(cache=True)
def _cusum(z, k, h):
    n = len(z)
    reg = np.zeros(n)
    sp, sn, cur = 0.0, 0.0, 0.0
    for i in range(n):
        if z[i] == z[i]:
            sp = max(0.0, sp + z[i] - k)
            sn = max(0.0, sn - z[i] - k)
            if sp > h:
                cur, sp, sn = 1.0, 0.0, 0.0
            elif sn > h:
                cur, sp, sn = -1.0, 0.0, 0.0
        reg[i] = cur
    return reg


@njit(cache=True)
def _rls(y, lam):
    """Recursive least squares line (level + slope per bar) with forgetting lam; the mean is the level after this
    bar's update; sd: exponentially weighted (lam) residual of the one-step prediction."""
    n = len(y)
    mean = np.full(n, np.nan)
    sd = np.full(n, np.nan)
    a, b = np.nan, 0.0
    p00, p01, p11 = 1e6, 0.0, 1e6
    var = np.nan
    seen = 0
    for i in range(n):
        if not (y[i] == y[i]):
            continue
        if not (a == a):
            a = y[i]
            continue
        a = a + b                                  # move the origin one bar on
        q00 = p00 + 2 * p01 + p11
        q01 = p01 + p11
        q11 = p11
        e = y[i] - a
        den = lam + q00
        k0, k1 = q00 / den, q01 / den
        a += k0 * e
        b += k1 * e
        p00 = (q00 - k0 * q00) / lam
        p01 = (q01 - k0 * q01) / lam
        p11 = (q11 - k1 * q01) / lam
        var = e * e if not (var == var) else lam * var + (1 - lam) * e * e
        seen += 1
        if seen >= 20:
            mean[i] = a
            sd[i] = math.sqrt(var)
    return mean, sd


@njit(cache=True)
def _sinecorr(d, P):
    n = len(d)
    out = np.full(n, np.nan)
    for i in range(P - 1, n):
        re, im = 0.0, 0.0
        ok = True
        for k in range(P):
            x = d[i - k]
            if not (x == x):
                ok = False
                break
            re += x * math.cos(2 * math.pi * k / P)
            im += x * math.sin(2 * math.pi * k / P)
        if ok and (re != 0 or im != 0):
            out[i] = math.cos(math.atan2(im, re))
    return out


@njit(cache=True)
def _kalman(z, q, r):
    n = len(z)
    out = np.full(n, np.nan)
    x, p = np.nan, 1.0
    for i in range(n):
        if not (z[i] == z[i]):
            out[i] = x
            continue
        if not (x == x):
            x, p = z[i], 1.0
        else:
            pp = p + q
            kk = pp / (pp + r)
            x = x + kk * (z[i] - x)
            p = (1 - kk) * pp
        out[i] = x
    return out


@njit(cache=True)
def _bandpass(c, P, bw):
    n = len(c)
    bp = np.zeros(n)
    beta = math.cos(2 * math.pi / P)
    gam = 1.0 / math.cos(4 * math.pi * bw / P)
    alp = gam - math.sqrt(gam * gam - 1)
    for i in range(2, n):
        bp[i] = 0.5 * (1 - alp) * (c[i] - c[i - 2]) + beta * (1 + alp) * bp[i - 1] - alp * bp[i - 2]
    return bp


@njit(cache=True)
def _hp2(c, P):
    """Ehlers' two-pole high-pass (cutoff P bars)."""
    n = len(c)
    hp = np.zeros(n)
    w = 0.707 * 2 * math.pi / P
    a = (math.cos(w) + math.sin(w) - 1) / math.cos(w)
    for i in range(2, n):
        hp[i] = (1 - a / 2) ** 2 * (c[i] - 2 * c[i - 1] + c[i - 2]) + 2 * (1 - a) * hp[i - 1] - (1 - a) ** 2 * hp[i - 2]
    return hp


@njit(cache=True)
def _supersmooth(x, P):
    n = len(x)
    out = np.zeros(n)
    a1 = math.exp(-1.414 * math.pi / P)
    b1 = 2 * a1 * math.cos(1.414 * math.pi / P)
    c2, c3 = b1, -a1 * a1
    c1 = 1 - c2 - c3
    for i in range(2, n):
        out[i] = c1 * (x[i] + x[i - 1]) / 2 + c2 * out[i - 1] + c3 * out[i - 2]
    return out


@njit(cache=True)
def _ebsw(c, dur, smp):
    n = len(c)
    hp = np.zeros(n)
    a = (1 - math.sin(2 * math.pi / dur)) / math.cos(2 * math.pi / dur)
    for i in range(1, n):
        hp[i] = 0.5 * (1 + a) * (c[i] - c[i - 1]) + a * hp[i - 1]
    f = _supersmooth(hp, smp)
    wave = np.full(n, np.nan)
    for i in range(2, n):
        w = (f[i] + f[i - 1] + f[i - 2]) / 3
        pw = (f[i] ** 2 + f[i - 1] ** 2 + f[i - 2] ** 2) / 3
        if pw > 0:
            wave[i] = w / math.sqrt(pw)
    return wave


@njit(cache=True)
def _hilbert(h, l, minp, maxp):
    """Ehlers' Hilbert-transform sinewave (Rocket Science for Traders): sine, lead (45 degrees ahead) and SNR in dB."""
    n = len(h)
    pr = (h + l) / 2
    sm = np.zeros(n)
    det = np.zeros(n)
    I1 = np.zeros(n)
    Q1 = np.zeros(n)
    I2 = np.zeros(n)
    Q2 = np.zeros(n)
    Re = np.zeros(n)
    Im = np.zeros(n)
    per = np.zeros(n)
    sper = np.zeros(n)
    sine = np.full(n, np.nan)
    lead = np.full(n, np.nan)
    snr = np.full(n, np.nan)
    rng, amp = 0.0, 0.0
    for i in range(6, n):
        sm[i] = (4 * pr[i] + 3 * pr[i - 1] + 2 * pr[i - 2] + pr[i - 3]) / 10
        adj = 0.075 * per[i - 1] + 0.54
        det[i] = (0.0962 * sm[i] + 0.5769 * sm[i - 2] - 0.5769 * sm[i - 4] - 0.0962 * sm[i - 6]) * adj
        Q1[i] = (0.0962 * det[i] + 0.5769 * det[i - 2] - 0.5769 * det[i - 4] - 0.0962 * det[i - 6]) * adj
        I1[i] = det[i - 3]
        jI = (0.0962 * I1[i] + 0.5769 * I1[i - 2] - 0.5769 * I1[i - 4] - 0.0962 * I1[i - 6]) * adj
        jQ = (0.0962 * Q1[i] + 0.5769 * Q1[i - 2] - 0.5769 * Q1[i - 4] - 0.0962 * Q1[i - 6]) * adj
        i2 = I1[i] - jQ
        q2 = Q1[i] + jI
        I2[i] = 0.2 * i2 + 0.8 * I2[i - 1]
        Q2[i] = 0.2 * q2 + 0.8 * Q2[i - 1]
        re = I2[i] * I2[i - 1] + Q2[i] * Q2[i - 1]
        im = I2[i] * Q2[i - 1] - Q2[i] * I2[i - 1]
        Re[i] = 0.2 * re + 0.8 * Re[i - 1]
        Im[i] = 0.2 * im + 0.8 * Im[i - 1]
        p = per[i - 1]
        if Im[i] != 0 and Re[i] != 0:
            p = 2 * math.pi / math.atan(Im[i] / Re[i])
        if per[i - 1] > 0:
            p = min(p, 1.5 * per[i - 1])
            p = max(p, 0.67 * per[i - 1])
        p = min(max(p, minp), maxp)
        per[i] = 0.2 * p + 0.8 * per[i - 1]
        sper[i] = 0.33 * per[i] + 0.67 * sper[i - 1]
        rng = 0.1 * (h[i] - l[i]) + 0.9 * rng
        if rng > 0 and (I1[i] != 0 or Q1[i] != 0):
            amp = 0.25 * (10 * math.log10((I1[i] ** 2 + Q1[i] ** 2) / rng ** 2) + 6) + 0.75 * amp
        snr[i] = amp
        dc = int(sper[i] + 0.5)
        if dc < 1 or dc > i:
            continue
        rp, ip = 0.0, 0.0
        for k in range(dc):
            rp += math.sin(2 * math.pi * k / dc) * sm[i - k]
            ip += math.cos(2 * math.pi * k / dc) * sm[i - k]
        if abs(ip) > 0:
            ph = math.degrees(math.atan(rp / ip))
        else:
            ph = 90.0 if rp >= 0 else -90.0
        ph += 90
        if sper[i] > 0:
            ph += 360 / sper[i]
        if ip < 0:
            ph += 180
        if ph > 315:
            ph -= 360
        sine[i] = math.sin(math.radians(ph))
        lead[i] = math.sin(math.radians(ph + 45))
    return sine, lead, snr


@njit(cache=True)
def _nw(c, bw, W):
    """Nadaraya-Watson endpoint (causal) estimate: Gaussian weights on the current and past W-1 values."""
    n = len(c)
    out = np.full(n, np.nan)
    w = np.empty(W)
    for k in range(W):
        w[k] = math.exp(-(k * k) / (2 * bw * bw))
    for i in range(n):
        s, sw = 0.0, 0.0
        for k in range(min(W, i + 1)):
            x = c[i - k]
            if x == x:
                s += x * w[k]
                sw += w[k]
        if sw > 0:
            out[i] = s / sw
    return out


@njit(cache=True)
def _kmeans_chan(c, W, K, iters):
    """Rolling 1-D k-means on the last W closes (centroids start at evenly spaced ranks): the lowest and highest
    centroids."""
    n = len(c)
    up = np.full(n, np.nan)
    dn = np.full(n, np.nan)
    cen = np.empty(K)
    for i in range(W - 1, n):
        x = np.sort(c[i - W + 1:i + 1])
        if not (x[-1] == x[-1]):
            continue
        for k in range(K):
            cen[k] = x[int((k + 0.5) * W / K)]
        for _ in range(iters):
            s = np.zeros(K)
            m = np.zeros(K)
            for j in range(W):
                best, bd = 0, 1e18
                for k in range(K):
                    d = abs(x[j] - cen[k])
                    if d < bd:
                        bd, best = d, k
                s[best] += x[j]
                m[best] += 1
            ch = False
            for k in range(K):
                if m[k] > 0:
                    nv = s[k] / m[k]
                    if nv != cen[k]:
                        ch = True
                    cen[k] = nv
            if not ch:
                break
        up[i] = cen.max()
        dn[i] = cen.min()
    return up, dn


@njit(cache=True)
def _wickless(o, h, l, c, maxlv):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    sv = np.full(maxlv, np.nan)
    sb = np.zeros(maxlv, np.int64)
    rv = np.full(maxlv, np.nan)
    rb = np.zeros(maxlv, np.int64)
    for i in range(n):
        for k in range(maxlv):
            v = sv[k]
            if v == v and i > sb[k] and l[i] <= v:
                if c[i] > v and not L[i]:
                    L[i] = True
                    st[i] = v
                sv[k] = np.nan
            v = rv[k]
            if v == v and i > rb[k] and h[i] >= v:
                if c[i] < v and not S[i] and not L[i]:
                    S[i] = True
                    st[i] = v
                rv[k] = np.nan
        if c[i] > o[i] and o[i] == l[i]:
            k = int(np.argmin(sb))
            for q in range(maxlv):
                if not (sv[q] == sv[q]):
                    k = q
                    break
            sv[k], sb[k] = o[i], i
        if c[i] < o[i] and o[i] == h[i]:
            k = int(np.argmin(rb))
            for q in range(maxlv):
                if not (rv[q] == rv[q]):
                    k = q
                    break
            rv[k], rb[k] = o[i], i
    both = L & S
    S &= ~both
    return L, S, st


# ================================================================================================ Support / Resistance & Levels
@lux("L0644")
def l0644(ctx, p):
    """Support and Resistance Levels with Breaks: resistance = the last swing high confirmed `lr` bars each side, support =
    the last swing low (each known lr bars after it). CE: a tf close crossing above the resistance, the bar's lower wick
    not longer than its body (open - low <= close - open), and the volume oscillator 100 x (EMA5 - EMA10) / EMA10 of the
    bar's ATM option volume (the index-volume proxy) above `vol_thr`; PE: a close crossing below the support with
    open - close >= high - open and the same volume test. A bar with no ATM volume never passes. No index exit."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    sh, _, _, _, sl, _, _, _ = I.swings(h, l, p["lr"])
    v = _barsum(ctx, B, ctx.atmvol)
    vf = pd.Series(v).ffill().to_numpy()
    with np.errstate(all="ignore"):
        e10 = I.ema(vf, 10)
        osc = 100 * (I.ema(vf, 5) - e10) / e10
    osc[~np.isfinite(v)] = np.nan
    L = _up(c, sh) & ~((o - l) > (c - o)) & (osc > p["vol_thr"])
    S = _dn(c, sl) & ~((o - c) < (h - o)) & (osc > p["vol_thr"])
    return _ent(B, L, S)


@lux("L0645")
def l0645(ctx, p):
    """Support and Resistance Signals MTF, the retest signal: a tf close crossing above the last confirmed swing high
    (swings of `length` bars each side) is a breakout; the first later bar within `win` bars whose low comes back to that
    level and closes above it -> CE (a close back below it first cancels). Mirror below the last swing low -> PE.
    No index exit."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh, _, _, _, sl, _, _, _ = I.swings(h, l, p["length"])
    L, S = _retest(h, l, c, sh, sl, int(p["win"]))
    return _ent(B, L, S)


@lux("L0647")
def l0647(ctx, p):
    """DTFX Algo Zones: a bullish structure shift is a tf close crossing above the last confirmed swing high (swings of
    `struct` bars each side, each swing used once); its zone runs from the lowest low since that swing high (0) to the
    swing high (1). CE on the first later bar whose low reaches the zone's `lev` level and closes above it; the zone
    dies on a close below its 0. Bearish mirror (close below the last swing low, zone from the highest high since it) ->
    PE. Index stop: a close beyond the zone's 0 (the leg's origin)."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh, shb, _, _, sl, slb, _, _ = I.swings(h, l, p["struct"])
    L, S, st = _dtfx(h, l, c, sh, shb, sl, slb, float(p["lev"]))
    return _stop(ctx, _ent(B, L, S, extra=dict(st=st)))


@lux("L0649")
def l0649(ctx, p):
    """Previous Highs & Lows (Frequency Day): the break of the previous day's high / low, R220's S025 with no buffer and
    no retest: a tf close crossing above the previous day's high -> CE, below its low -> PE, first per side a day,
    09:20-14:30; index stop at the break bar's low (CE) / high (PE)."""
    return SG220.STRATS["S025"](ctx, {"tf": p["tf"], "buffer_pct": 0.0, "need_retest": False})


@lux("L0650")
def l0650(ctx, p):
    """Rally Base Drop Signals: on tf bars, a run of 2 same-colour candles (bars b-4, b-3), one Base candle (bar b-2,
    body at most half its range), then a new run of 2 same-colour candles (b-1, b). Detected on bar b (the run's second
    candle): a bullish new run (DBR or RBR) -> CE, a bearish one (RBD or DBD) -> PE. All four sequences on. No index
    exit."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    bull = c > o
    bear = c < o
    base = np.abs(c - o) <= 0.5 * (h - l)
    s = I.shift
    run1 = (s(bull.astype(float), 4) * s(bull.astype(float), 3) > 0.5) | (s(bear.astype(float), 4) * s(bear.astype(float), 3) > 0.5)
    b2 = s(base.astype(float), 2) > 0.5
    L = run1 & b2 & (s(bull.astype(float), 1) > 0.5) & bull
    S = run1 & b2 & (s(bear.astype(float), 1) > 0.5) & bear
    return _ent(B, L, S)


@lux("L0653")
def l0653(ctx, p):
    """Candle Body Support/Resistance (Trailing mode): a bullish tf candle whose body exceeds `mult` x ATR(`atr`) sets the
    support at its open + `pct` % of its body (the newest such candle replaces the line); a bearish one sets the
    resistance at its open - pct % of its body. A level lives `maxlen` bars and dies on a close beyond it. CE on a later
    bar whose low pierces the support and closes above it (a test dot), first test per level; PE mirror at the
    resistance. Index stop: a close beyond the tested level."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    a = _atr(B, p["atr"])
    vb = (c > o) & ((c - o) > p["mult"] * a)
    vs = (c < o) & ((o - c) > p["mult"] * a)
    sup = np.where(vb, o + p["pct"] / 100 * (c - o), np.nan)
    res = np.where(vs, o - p["pct"] / 100 * (o - c), np.nan)
    L, S, st = _bodylv(h, l, c, sup, res, int(p["maxlen"]))
    return _stop(ctx, _ent(B, L, S, extra=dict(st=st)))


@njit(cache=True)
def _bodylv(h, l, c, sup, res, maxlen):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st = np.full(n, np.nan)
    sv, sb, rv, rb = np.nan, -1, np.nan, -1
    for i in range(n):
        if sv == sv and i > sb:
            if i - sb > maxlen or c[i] < sv:
                sv = np.nan
            elif l[i] < sv:
                L[i] = True
                st[i] = sv
                sv = np.nan
        if rv == rv and i > rb:
            if i - rb > maxlen or c[i] > rv:
                rv = np.nan
            elif h[i] > rv:
                if L[i]:
                    L[i] = False
                    st[i] = np.nan
                else:
                    S[i] = True
                    st[i] = rv
                rv = np.nan
        if sup[i] == sup[i]:
            sv, sb = sup[i], i
        if res[i] == res[i]:
            rv, rb = res[i], i
    return L, S, st


@lux("L0654")
def l0654(ctx, p):
    """Golden Pocket: swings confirmed `swing` bars each side. A new swing high after a swing low makes a bullish pocket
    between the leg's 0.618 and 0.65 retracements; CE on the first later bar whose low pierces the pocket's top (0.618)
    and closes back above it (a rejection), while no close below the pocket's 0.65 edge came first. Mirror for a new swing
    low after a swing high -> PE. One entry per pocket (the newest pocket per side). Index stop: a close beyond the 0.786
    retracement (the invalidation line)."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh, shb, _, _, sl, slb, _, _ = I.swings(h, l, p["swing"])
    L, S, st = _golden(h, l, c, sh, shb, sl, slb, 0.618, 0.65, 0.786)
    return _stop(ctx, _ent(B, L, S, extra=dict(st=st)))


@lux("L0658")
def l0658(ctx, p):
    """Fibonacci Ranges (Real-Time): when no channel is live, a newly confirmed swing (`lr` bars each side) starts one over
    the latest swing low and high; its break levels are the 0.000 and 1.000 retracements. More than `count` consecutive
    tf closes above the upper break level (3 at count 2) -> Break Up -> CE and the channel ends; below the lower ->
    Break Down -> PE; a close back inside resets the count. No index exit."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh, shb, _, _, sl, slb, _, _ = I.swings(h, l, p["lr"])
    L, S = _fibrange(c, sh, shb, sl, slb, 0.0, 1.0, int(p["count"]))
    return _ent(B, L, S)


@lux("L0661")
def l0661(ctx, p):
    """Fibonacci Pivots (Daily): P = (H + L + C) / 3 of the previous day, R1 = P + 0.382 x its range, S1 = P - 0.382 x
    range. A tf close crossing above R1 (leaving the R1-S1 rotation zone upward) -> CE; below S1 -> PE. Crosses only
    within the day (the first bar's jump is ignored). No index exit."""
    B = ctx.bars(p["tf"])
    P = (ctx.pH + ctx.pL + ctx.pC) / 3
    rg = ctx.pH - ctx.pL
    R1 = (P + 0.382 * rg)[:, None]
    S1 = (P - 0.382 * rg)[:, None]
    pc = B.prev(B.c)
    same = np.arange(B.nb)[None, :] >= 1
    L = (B.c > R1) & (pc <= R1) & same
    S = (B.c < S1) & (pc >= S1) & same
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])


@lux("L0662")
def l0662(ctx, p):
    """Murrey Math Levels: a frame of the previous `frame` tf bars' high and low, snapped with the common public Murrey
    script (fractal, octave by powers of two, x / y refinement); it re-anchors every `frame` bars and right after a close
    beyond the +2/8 or -2/8 line. A tf close crossing above the 4/8 line -> CE, below -> PE (not on a re-anchoring bar).
    Index exit: the opposite 4/8 cross."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    mid, fresh = _murrey(h, l, c, int(p["frame"]))
    ok = ~fresh
    L = _up(c, mid) & ok
    S = _dn(c, mid) & ok
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0665")
def l0665(ctx, p):
    """Round Numbers, the break of a big figure: R220's S030 (a 5-minute close crossing a multiple of `step_nifty` points;
    SENSEX 500 for 100, 2,000 for 500) up -> CE, down -> PE, 09:30-14:30; index exit: a close back across that figure."""
    return SG220.STRATS["S030"](ctx, {"step_nifty": p["step_nifty"], "use_oi_wall": False})


@lux("L0669")
def l0669(ctx, p):
    """Rolling Liquidity Clusters Channel: over the last `window` tf bars, the upper level is the lowest high that is at or
    above every candle body's top, the lower level the highest low at or below every body's bottom. A decisive close
    above the previous bar's upper level (newly) -> CE; below the previous bar's lower level -> PE. No index exit."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    up, dn = _liqchan(o, h, l, c, int(p["window"]))
    pu, pd_ = I.shift(up), I.shift(dn)
    L = I.turn_on(B.grid(c > pu), B)
    S = I.turn_on(B.grid(c < pd_), B)
    return _ent(B, L, S)


@lux("L0670")
def l0670(ctx, p):
    """Central Pivot Range, acceptance beyond the band: R220's S019 on any day (no narrow filter): CPR from yesterday's
    H L C (P, BC = (H + L) / 2, TC = 2P - BC); the first 5-minute close above the top -> CE, below the bottom -> PE, first
    per side, 09:20-14:30; index stop at the CPR's other side."""
    return SG220.STRATS["S019"](ctx, {"cpr_width_max_pct": p.get("cpr_width_max_pct")})


@lux("L0671")
def l0671(ctx, p):
    """Monday Range: the week's first session (Monday, or the first trading day of a week without one) sets the high and
    low. On the week's later days a tf close crossing above Monday's high -> CE, below its low -> PE. Index exit: a
    failed break, a 1-minute close back inside (below the high for CE, above the low for PE)."""
    B = ctx.bars(p["tf"])
    wk = ctx.days - ctx.wd
    first = np.r_[True, wk[1:] != wk[:-1]]
    mh = np.full(ctx.nd, np.nan)
    ml = np.full(ctx.nd, np.nan)
    ch, cl = np.nan, np.nan
    for d in range(ctx.nd):
        if first[d]:
            ch, cl = np.nan, np.nan
        else:
            mh[d], ml[d] = ch, cl
        if first[d]:
            ch, cl = ctx._dH[d], ctx._dL[d]            # read only from the next session on
    pc = B.prev(B.c)
    L = (B.c > mh[:, None]) & (pc <= mh[:, None])
    S = (B.c < ml[:, None]) & (pc >= ml[:, None])
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], extra=dict(mh=np.repeat(mh[:, None], B.nb, 1),
                                                                ml=np.repeat(ml[:, None], B.nb, 1)))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, e["mh"] - 1e-6, e["ml"] + 1e-6))


@lux("L0672")
def l0672(ctx, p):
    """Camarilla, the H3 / L3 fade (the page's classic play while the session opens inside the band): R220's S021 -
    open between L3 and H3; a tf bar whose high reaches H3 and closes below it -> PE, low reaches L3 and closes above ->
    CE; first per side, 09:30-14:30; index stop beyond H4 (PE) / L4 (CE)."""
    return SG220.STRATS["S021"](ctx, {"tf": p["tf"], "stop_ref": "H4L4"})


@lux("L0673")
def l0673(ctx, p):
    """Floor Pivots (Daily): P = (H + L + C) / 3 of the previous day. A tf close crossing above P -> CE (the long lean),
    below -> PE; crosses within the day only. Index exit: the opposite P cross."""
    B = ctx.bars(p["tf"])
    P = ((ctx.pH + ctx.pL + ctx.pC) / 3)[:, None]
    return _pcross(ctx, B, P)


@lux("L0674")
def l0674(ctx, p):
    """Woodie Pivots (Daily, Close-Weighted): P = (H + L + 2C) / 4 of the previous day. A tf close crossing above P ->
    CE, below -> PE; crosses on the day's first bar (the roll) ignored. Index exit: the opposite P cross."""
    B = ctx.bars(p["tf"])
    P = ((ctx.pH + ctx.pL + 2 * ctx.pC) / 4)[:, None]
    return _pcross(ctx, B, P)


def _pcross(ctx, B, P):
    pc = B.prev(B.c)
    same = np.arange(B.nb)[None, :] >= 1
    L = (B.c > P) & (pc <= P) & same
    S = (B.c < P) & (pc >= P) & same
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(S, L), B=B)


@lux("L0677")
def l0677(ctx, p):
    """Pivot Points Standard (Traditional, Daily), acceptance beyond R1 / S1: R220's S023 - `n_closes` 5-minute closes in a
    row above R1 = 2P - L (the n-th after one not above) -> CE, below S1 = 2P - H -> PE, first per side, 09:20-14:30;
    index exit: a close back at the pivot P."""
    return SG220.STRATS["S023"](ctx, {"n_closes": p["n_closes"], "level": "R1S1"})


@lux("L0680")
def l0680(ctx, p):
    """Fibonacci Progression with Breaks (Method Atr): a central level starts at a close; each tf close farther than
    `size` x ATR(200) x the next Fibonacci number (1, 1, 2, 3, 5, ...) from it is a significant deviation and raises the
    next threshold; the deviation that takes the count past `seq` re-bases the level at that close: a B label (the level
    moved up) -> CE, an S label (moved down) -> PE; the multiplier and count reset. No index exit."""
    B = ctx.bars(p["tf"])
    a = _atr(B, 200)
    L, S = _fibprog(B.fc, a, float(p["size"]), int(p["seq"]))
    return _ent(B, L, S)


@lux("L0681")
def l0681(ctx, p):
    """Tirone Levels (Midpoint method, Rolling `length`): Center = (highest high + lowest low) / 2 of the last `length` tf
    bars. A close crossing above the previous bar's Center -> CE, below -> PE (the page's centre-cross events). No index
    exit."""
    B = ctx.bars(p["tf"])
    n = int(p["length"])
    cen = (I.rmax(B.fh, n) + I.rmin(B.fl, n)) / 2
    pc = I.shift(cen)
    c = B.fc
    L = (c > pc) & (I.shift(c) <= I.shift(pc))
    S = (c < pc) & (I.shift(c) >= I.shift(pc))
    return _ent(B, L, S)


@lux("L0682")
def l0682(ctx, p):
    """Level Freshness & Decay: each swing confirmed `swing` tf bars each side births a level (lows: support, highs:
    resistance; at most 6 per side, oldest dropped), a zone of +/- 0.25 x ATR(200). CE on the FIRST test of a fresh
    support (a low into its zone, at least 5 bars after any earlier touch) on a bar that does not close below the zone;
    PE mirror at a fresh resistance. 2 closes beyond a zone delete the level. Index stop: a close beyond the zone's far
    edge."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh, shb, _, _, sl, slb, _, _ = I.swings(h, l, p["swing"])
    shn = np.where(np.r_[False, shb[1:] != shb[:-1]] & (shb >= 0), sh, np.nan)
    sln = np.where(np.r_[False, slb[1:] != slb[:-1]] & (slb >= 0), sl, np.nan)
    a = _atr(B, 200)
    L, S, st = _fresh(h, l, c, shn, sln, a, 0.25, 6, 5, 2)
    return _stop(ctx, _ent(B, L, S, extra=dict(st=st)))


@lux("L0684")
def l0684(ctx, p):
    """52 Week High/Low: the 52-week high at a bar = the highest high of the previous 249 sessions and today up to that
    bar. New 52 Week High: a tf close above the previous bar's level -> CE; New 52 Week Low (a close below the previous
    bar's 52-week low) -> PE. No index exit."""
    B = ctx.bars(p["tf"])
    ph = pd.Series(ctx._dH).shift(1).rolling(249, min_periods=200).max().to_numpy()
    pl = pd.Series(ctx._dL).shift(1).rolling(249, min_periods=200).min().to_numpy()
    rh = ctx.runH[:, B.end]
    rl = ctx.runL[:, B.end]
    hi = np.fmax(ph[:, None], rh)
    lo = np.fmin(pl[:, None], rl)
    hi[~np.isfinite(ph)] = np.nan
    lo[~np.isfinite(pl)] = np.nan
    phi = np.full_like(hi, np.nan)
    plo = np.full_like(lo, np.nan)
    phi[:, 1:], plo[:, 1:] = hi[:, :-1], lo[:, :-1]
    L = B.c > phi
    S = B.c < plo
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])


@lux("L0686")
def l0686(ctx, p):
    """Malaysian SnR: A-levels at close-chart peaks and V-levels at valleys (turns of `turn` bars each side on tf closes,
    known `turn` bars later); V = support, A = resistance; a level is fresh until a wick touches it, and a close through
    it flips its role and makes it fresh again; levels live 500 bars, at most 10. Storyline: up after a close above the
    last larger-degree peak (turn `story`), down after a close below the last larger-degree valley. CE: the first wick
    touch of a fresh support that closes back above it, storyline up; PE mirror, storyline down (gap levels off).
    Index stop: beyond the level by 0.5 x ATR(14); index target: the next fresh level in the trade's direction."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    ah, ahb, _, _, vl, vlb, _, _ = I.swings(c, c, p["turn"])
    an = np.where(np.r_[False, ahb[1:] != ahb[:-1]] & (ahb >= 0), ah, np.nan)
    vn = np.where(np.r_[False, vlb[1:] != vlb[:-1]] & (vlb >= 0), vl, np.nan)
    sa, _, _, _, sv, _, _, _ = I.swings(c, c, p["story"])
    L, S, st, tg = _malay(h, l, c, an, vn, sa, sv, _atr(B, 14), 0.5, 500, 10)
    e = _ent(B, L, S, extra=dict(st=st, tg=tg))
    return _stop(ctx, e, "st", "tg")


@lux("L0687")
def l0687(ctx, p):
    """Period Opens (Auto signal period = Daily on these bars): a tf close crossing above today's open + `buf` x ATR(14)
    (a Reclaim) -> CE; below the open - buf x ATR (a Loss) -> PE. Not on the day's first bar. No index exit."""
    B = ctx.bars(p["tf"])
    a = B.grid(_atr(B, 14))
    up = ctx.dO[:, None] + p["buf"] * a
    dn = ctx.dO[:, None] - p["buf"] * a
    pc = B.prev(B.c)
    same = np.arange(B.nb)[None, :] >= 1
    L = (B.c > up) & (pc <= B.prev(up)) & same
    S = (B.c < dn) & (pc >= B.prev(dn)) & same
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])


@lux("L0688")
def l0688(ctx, p):
    """Role Reversal: swing highs and lows (`swing` bars each side) within 0.5 x ATR(14) of each other form one level
    (at most 5); a level with 2+ touches is broken by a full-bodied close (open on one side, close beyond it by 0.1 ATR);
    after price travels 1 ATR beyond, the first return to the level (within 20 bars of the break) decides: a close on the
    break side = Flip Held -> trade with the break (up -> CE), else Failed Flip -> against it. Index stop: 0.25 ATR beyond
    the level (Flip Held) or the break's extreme (Failed Flip); index target 2R."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    sh, shb, _, _, sl, slb, _, _ = I.swings(h, l, p["swing"])
    shn = np.where(np.r_[False, shb[1:] != shb[:-1]] & (shb >= 0), sh, np.nan)
    sln = np.where(np.r_[False, slb[1:] != slb[:-1]] & (slb >= 0), sl, np.nan)
    newp = np.where(np.isfinite(shn), shn, sln)
    L, S, st, tg = _rolerev(o, h, l, c, newp, _atr(B, 14), 0.5, 2.0, 0.1, 1.0, 20, 0.25, 2.0, 5)
    e = _ent(B, L, S, extra=dict(st=st, tg=tg))
    return _stop(ctx, e, "st", "tg")


@lux("C0779")
def c0779(ctx, p):
    """Wickless Candle Levels: a bullish tf candle whose open is its low (no lower wick, strict) leaves a support at its
    open; a bearish candle whose open is its high leaves a resistance (at most 10 untested per side). The first return
    to a level spends it: CE if that bar's low reaches the support and it closes above it (a retest entry); PE if the high
    reaches a resistance and it closes below. Index stop: a close beyond the level."""
    B = ctx.bars(p["tf"])
    L, S, st = _wickless(B.fo, B.fh, B.fl, B.fc, 10)
    return _stop(ctx, _ent(B, L, S, extra=dict(st=st)))


# ================================================================================================ Statistics
@lux("L0694")
def l0694(ctx, p):
    """Change-Point Detection (CUSUM): log returns of tf closes standardised by their rolling `lookback` mean and standard
    deviation; sPos = max(0, sPos + z - k), sNeg = max(0, sNeg - z - k); sPos above h sets the bullish regime, sNeg above h
    the bearish one (both reset). A flip into the bullish regime -> CE, into the bearish -> PE. Index exit: the opposite
    regime flip."""
    B = ctx.bars(p["tf"])
    c = B.fc
    r = np.log(c / I.shift(c))
    n = int(p["lookback"])
    sd = I.rstd(r, n)
    with np.errstate(all="ignore"):
        z = np.where(sd > 0, (r - I.sma(r, n)) / sd, np.nan)
    reg = _cusum(z, float(p["k"]), float(p["h"]))
    L = (reg > 0) & (I.shift(reg) <= 0)
    S = (reg < 0) & (I.shift(reg) >= 0)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0695")
def l0695(ctx, p):
    """Recursive Least Squares Forecast: a level-and-slope line fitted to tf closes by recursive least squares with
    forgetting factor `lam`; bands = mean +/- `mult` x the exponentially weighted (lam) one-step residual. BUY: a close
    crossing back above the lower band -> CE; SELL: back below the upper band -> PE. Index exit: a close at or beyond the
    RLS mean (the page's profit objective)."""
    B = ctx.bars(p["tf"])
    c = B.fc
    m, sd = _rls(c, float(p["lam"]))
    up, lo = m + p["mult"] * sd, m - p["mult"] * sd
    L = _up(c, lo)
    S = _dn(c, up)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, c >= m, c <= m)


@lux("L0697")
def l0697(ctx, p):
    """Correlated Sine Oscillator: price detrended by SMA(`period`); its phase at the cycle period from the projections on
    cosine and sine over the last `period` bars; oscillator = cos(phase) in -1..+1. A cross above zero -> CE, below ->
    PE. Index exit: the opposite zero cross."""
    B = ctx.bars(p["tf"])
    P = int(p["period"])
    d = B.fc - I.sma(B.fc, P)
    osc = _sinecorr(d, P)
    z = np.zeros_like(osc)
    L, S = _up(osc, z), _dn(osc, z)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0699")
def l0699(ctx, p):
    """Kalman Filter (Q `q`, R `r`) on tf closes: a close crossing above the filter -> CE, below -> PE. Index exit: the
    opposite cross."""
    B = ctx.bars(p["tf"])
    k = _kalman(B.fc, float(p["q"]), float(p["r"]))
    L, S = _up(B.fc, k), _dn(B.fc, k)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0717")
def l0717(ctx, p):
    """Roofing Filter (Ehlers): two-pole high-pass at `hp` bars, then a SuperSmoother at `lp` bars, on tf closes. A cross
    of the roofed output above zero -> CE, below -> PE. Index exit: the opposite zero cross."""
    B = ctx.bars(p["tf"])
    f = _run(lambda x: _supersmooth(_hp2(x, float(p["hp"])), float(p["lp"])), B.fc)
    f[: _first(B.fc) + 3 * int(p["hp"])] = np.nan                 # warm-up
    z = np.zeros_like(f)
    L, S = _up(f, z), _dn(f, z)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0718")
def l0718(ctx, p):
    """Even-better Sinewave (Ehlers): one-pole high-pass at `duration`, SuperSmoother 10, wave = 3-bar mean / root of its
    3-bar power. A cross above zero -> CE, below -> PE. Index exit: the opposite zero cross."""
    B = ctx.bars(p["tf"])
    w = _run(_ebsw, B.fc, float(p["duration"]), 10.0)
    w[: _first(B.fc) + 3 * int(p["duration"])] = np.nan
    z = np.zeros_like(w)
    L, S = _up(w, z), _dn(w, z)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0732")
def l0732(ctx, p):
    """Decycler oscillator (Ehlers): decycler = close - its two-pole high-pass; the fast (30) decycler crossing above the
    slow (`slow`) one (the oscillator's zero cross) -> CE, below -> PE. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    c = B.fc
    osc = 100 * (_run(_hp2, c, float(p["slow"])) - _run(_hp2, c, 30.0)) / c
    osc[: _first(c) + 3 * int(p["slow"])] = np.nan
    z = np.zeros_like(osc)
    L, S = _up(osc, z), _dn(osc, z)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0728")
def l0728(ctx, p):
    """Hilbert Transform (Ehlers' sinewave on the bar midpoint, period clamped 6-50): the lead line (45 degrees ahead)
    crossing above the sinewave (Cycle Turn Up) -> CE, below (Cycle Turn Down) -> PE, only while the smoothed SNR is at
    least `snr` dB (the page's gate). Index exit: the opposite lead / sine cross."""
    B = ctx.bars(p["tf"])
    s, ld, snr = _run(lambda h: _hilbert(h, B.fl[len(B.fl) - len(h):].copy(), 6.0, 50.0), B.fh)
    s[: _first(B.fh) + 60] = np.nan
    ok = snr >= p["snr"]
    L, S = _up(ld, s), _dn(ld, s)
    e = _ent(B, L & ok, S & ok)
    return _flip(ctx, e, B, S, L)


@lux("L0707")
def l0707(ctx, p):
    """Normalized Resonator: Ehlers' bandpass at `period` bars (bandwidth 0.3) on tf closes, divided by its highest
    absolute value over 2 x period bars; signal = EMA5 of it. Bullish label: the oscillator crossing above its signal
    while below -0.5 -> CE; bearish: crossing below the signal while above +0.5 -> PE. No index exit."""
    B = ctx.bars(p["tf"])
    P = int(p["period"])
    bp = _run(_bandpass, B.fc, float(P), 0.3)
    pk = I.rmax(np.abs(bp), 2 * P)
    with np.errstate(all="ignore"):
        x = np.where(pk > 0, bp / pk, np.nan)
    x[: _first(B.fc) + 3 * P] = np.nan
    sig = I.ema(x, 5)
    L = _up(x, sig) & (x < -0.5)
    S = _dn(x, sig) & (x > 0.5)
    return _ent(B, L, S)


# ================================================================================================ Machine Learning
@lux("L0735")
def l0735(ctx, p):
    """Nadaraya-Watson Envelope, non-repainting endpoint mode: a Gaussian-kernel (bandwidth `bw`) endpoint estimate over the
    last 500 tf closes; bands = estimate +/- 3 x the 499-bar mean absolute deviation of close from it. A close crossing
    below the lower band -> CE (stretched decline, contrarian); above the upper -> PE. Index exit: a close back at the
    estimate (the centre)."""
    B = ctx.bars(p["tf"])
    c = B.fc
    m = _nw(c, float(p["bw"]), 500)
    mae = I.sma(np.abs(c - m), 499) * 3.0
    L = _dn(c, m - mae)
    S = _up(c, m + mae)
    e = _ent(B, L, S)
    return _flip(ctx, e, B, c >= m, c <= m)


@lux("L0738")
def l0738(ctx, p):
    """Nadaraya-Watson Smoothers, causal endpoint mode (bandwidth `bw`, 500 bars) on tf closes: the estimate turning up
    (rising after not rising) -> CE, turning down -> PE. Index exit: the opposite turn."""
    B = ctx.bars(p["tf"])
    m = _nw(B.fc, float(p["bw"]), 500)
    d = m - I.shift(m)
    up = d > 0
    dn = d < 0
    L = up & ~(I.shift(up.astype(float)) > 0.5)
    S = dn & ~(I.shift(dn.astype(float)) > 0.5)
    L[:50] = False
    S[:50] = False
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0743")
def l0743(ctx, p):
    """AI Channels (Clustering): rolling k-means (`k` clusters, up to 10 passes) on the last `window` tf closes; the upper
    extremity is the highest centroid, the lower the lowest (exact centroids, no denoise). A close crossing above the
    previous bar's upper extremity -> CE (uptrend), below the lower -> PE. No index exit."""
    B = ctx.bars(p["tf"])
    up, dn = _kmeans_chan(B.fc, int(p["window"]), int(p["k"]), 10)
    pu, pd_ = I.shift(up), I.shift(dn)
    c = B.fc
    L = (c > pu) & (I.shift(c) <= I.shift(pu))
    S = (c < pd_) & (I.shift(c) >= I.shift(pd_))
    return _ent(B, L, S)


@lux("L0750")
def l0750(ctx, p):
    """Ensemble Voting of Signals, the seven price voters (OBV and MFI need volume: left out): EMA20 vs EMA50, close vs
    SMA200, MACD 12/26/9 vs its signal (each +1 / -1), and RSI14, Stochastic %K 14/3, Bollinger %B 20/2 (x 100) and the
    Donchian-20 position (%), each +1 above 55, -1 below 45, else 0; score = 100 x the vote sum / 7, EMA3. A cross above
    +`thr` (Buy) -> CE, below -`thr` (Sell) -> PE. Index exit: the opposite rating."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sg = np.sign
    v = [sg(I.ema(c, 20) - I.ema(c, 50)), sg(c - I.sma(c, 200))]
    m, s = I.macd(c, 12, 26, 9)
    v.append(sg(m - s))
    k, _ = I.stoch(h, l, c, 14, 3, 3)
    lo, mid, hi = I.boll(c, 20, 2)
    with np.errstate(all="ignore"):
        pb = 100 * (c - lo) / (hi - lo)
        hh, ll = I.rmax(h, 20), I.rmin(l, 20)
        dpos = 100 * (c - ll) / (hh - ll)
    for x in (I.rsi(c, 14), k, pb, dpos):
        v.append(np.where(x > 55, 1.0, np.where(x < 45, -1.0, np.where(np.isfinite(x), 0.0, np.nan))))
    tot = np.sum(np.vstack(v), 0)
    sc = I.ema(100 * tot / 7, 3)
    t = float(p["thr"])
    L = _up(sc, np.full_like(sc, t))
    S = _dn(sc, np.full_like(sc, -t))
    e = _ent(B, L, S)
    return _flip(ctx, e, B, S, L)

