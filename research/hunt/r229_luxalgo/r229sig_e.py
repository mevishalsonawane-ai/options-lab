"""R229 slice e (PREREG.md): Market Structure, Smart Money Concepts / ICT and Wyckoff items of the LuxAlgo Library, each read
on the index (NIFTY / SENSEX), then the option is bought (CE for an up signal, PE for a down signal).

Shared rules for this slice (plain English, 14 Dec 2026):
- Every rule runs on tf-minute bars as one continuous series (R220's Bars, `fo fh fl fc`), so yesterday's swings and zones
  still count today, as on a chart. Swing points (pivots) are known only after their right-hand bars have closed.
- Most engines are written for the bullish side only and run a second time on the mirrored series (o, h, l, c) ->
  (-o, -l, -h, -c), which turns every bearish pattern into a bullish one; levels are mirrored back.
- Where a page names a setting without a default, the value used is stated in the docstring ("page gives no default").
- Volume conditions (Wyckoff breakout volume, profile volume) are dropped or replaced as each docstring says; the index
  has no volume.
- Index exits only where the page has one (its invalidation level, stop, target or opposite signal).
"""
from __future__ import annotations

import numpy as np
from numba import njit

import r220ind as I
from r220ind import LAST, N  # noqa: F401
from r229sig import WIN, lux

NAN = np.nan


# ================================================================================================ helpers
def _ser(B, s):
    """The bar series, mirrored for the bearish side (s = -1)."""
    if s > 0:
        return B.fo, B.fh, B.fl, B.fc
    return -B.fo, -B.fl, -B.fh, -B.fc


def _atr(B, n=14):
    return I.atr(B.fh, B.fl, B.fc, n)


def _g(B, x):
    return B.grid(np.asarray(x, float))


def _gb(B, x):
    return B.grid(np.asarray(x, bool))


def _pick(e, a, b):
    """Per-entry value: a for CE entries, b for PE entries (both per-entry arrays)."""
    return np.where(e["side"] > 0, a, b)


def _ev(B, L, S, extra=None, lo=None, first="all"):
    return I.from_bars(B, _gb(B, L), _gb(B, S), lo=WIN[0] if lo is None else lo, hi=WIN[1], first=first,
                       extra={k: _g(B, v) for k, v in (extra or {}).items()})


def _both(B, eng, *args):
    """Run a bull-only engine on the series and on its mirror; returns (out_long, out_short) tuples."""
    res = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        res.append(eng(o, h, l, c, *args))
    return res


def _stop_exit(ctx, e, stop=None, tgt=None):
    st = None if stop is None else _pick(e, e[stop[0]], e[stop[1]])
    tg = None if tgt is None else _pick(e, e[tgt[0]], e[tgt[1]])
    return I.exits(ctx, e, stop=st, tgt=tg)


def _touch(ctx, B, L, S, lvlL, lvlS, nbars, extra=None):
    """Entry when, within nbars bars after a setup bar, a 1-minute low comes back to lvlL (CE) / a high up to lvlS (PE)."""
    return I.breakout_next(ctx, B, _gb(B, L), _gb(B, S), _g(B, lvlL), _g(B, lvlS), nbars, lo=WIN[0], hi=WIN[1],
                           mode="touch", extra={k: _g(B, v) for k, v in (extra or {}).items()})


def _htf_ids(B, HB):
    """For each tf bar (flat): the flat index of the last HTF bar completed by its close (-1 if none), and of the HTF
    bar that contains it."""
    nd, nb = B.shape
    cnt = np.searchsorted(HB.end, B.end, side="right") - 1           # completed HTF bars of the day, minus one
    cur = np.searchsorted(HB.end, B.end, side="left")                # the HTF bar holding this bar's last minute
    d = np.repeat(np.arange(nd), nb)
    done = d * HB.nb + np.tile(cnt, nd)
    cont = d * HB.nb + np.tile(cur, nd)
    return done.astype(np.int64), cont.astype(np.int64)


def _take(a, idx):
    a = np.asarray(a, float)
    out = np.full(len(idx), np.nan)
    ok = idx >= 0
    out[ok] = a[idx[ok]]
    return out


@njit(cache=True)
def _piv(h, l, left, right):
    """Confirmed pivots: at bar i, a pivot high at p = i - right (h[p] >= the left bars, > the right bars), known from
    bar i on. Returns per-bar value / bar of a pivot confirmed AT that bar (NaN / -1 otherwise)."""
    n = len(h)
    ph = np.full(n, np.nan)
    phb = np.full(n, -1, np.int64)
    pl = np.full(n, np.nan)
    plb = np.full(n, -1, np.int64)
    for i in range(left + right, n):
        p = i - right
        v = h[p]
        w = l[p]
        okh = v == v
        okl = w == w
        for q in range(p - left, i + 1):
            if q == p:
                continue
            x = h[q]
            y = l[q]
            if not (x == x) or (q < p and x > v) or (q > p and x >= v):
                okh = False
            if not (y == y) or (q < p and y < w) or (q > p and y <= w):
                okl = False
        if okh:
            ph[i] = v
            phb[i] = p
        if okl:
            pl[i] = w
            plb[i] = p
    return ph, phb, pl, plb


@njit(cache=True)
def _struct(c, ph, phb, pl, plb):
    """LuxAlgo-style market structure on confirmed pivots: a close above the last unbroken swing high is a bullish break
    (CHoCH if the trend was down: ev +2, else BOS: +1); below the last unbroken swing low, -1 / -2. Returns ev, the
    broken level, its bar, the swing on the other side at that moment (value, bar) and the trend after each bar."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    lvl = np.full(n, np.nan)
    lvb = np.full(n, -1, np.int64)
    opp = np.full(n, np.nan)
    opb = np.full(n, -1, np.int64)
    tr = np.zeros(n, np.int64)
    top, topb, btm, btmb = np.nan, -1, np.nan, -1
    tused, bused = True, True
    os = 0
    for i in range(n):
        if ph[i] == ph[i]:
            top, topb, tused = ph[i], phb[i], False
        if pl[i] == pl[i]:
            btm, btmb, bused = pl[i], plb[i], False
        x = c[i]
        if x == x:
            if not tused and x > top:
                ev[i] = 2 if os == -1 else 1
                lvl[i], lvb[i], opp[i], opb[i] = top, topb, btm, btmb
                os = 1
                tused = True
            elif not bused and x < btm:
                ev[i] = -2 if os == 1 else -1
                lvl[i], lvb[i], opp[i], opb[i] = btm, btmb, top, topb
                os = -1
                bused = True
        tr[i] = os
    return ev, lvl, lvb, opp, opb, tr


# ================================================================================================ Market Structure
@njit(cache=True)
def _invalid(c, ph, pl):
    n = len(c)
    ev = np.zeros(n, np.int64)
    lv = np.full(n, np.nan)
    bias = 0
    hi, lo = np.nan, np.nan
    for i in range(n):
        if ph[i] == ph[i]:
            hi = ph[i]
        if pl[i] == pl[i]:
            lo = pl[i]
        x = c[i]
        if not (x == x):
            continue
        if bias >= 0 and lo == lo and x < lo:
            bias = -1
            ev[i] = -1
            lv[i] = lo
        elif bias <= 0 and hi == hi and x > hi:
            bias = 1
            ev[i] = 1
            lv[i] = hi
    return ev, lv


@lux("L0430")
def l0430(ctx, p):
    """Structure Invalidation (LuxAlgo): swings of `swing` bars each side on tf bars; under a bullish thesis the newest
    confirmed swing low is protected, under a bearish thesis the newest swing high. A close beyond the protected swing
    (the page's default 'close beyond level' rule) invalidates the thesis and opens the opposite one: a close below the
    protected low -> PE, above the protected high -> CE (the first break sets the first thesis). Index exit: the next
    invalidation (the opposite flip)."""
    B = ctx.bars(p["tf"])
    ph, _, pl, _ = _piv(B.fh, B.fl, p["swing"], p["swing"])
    ev, lv = _invalid(B.fc, ph, pl)
    e = _ev(B, ev > 0, ev < 0)
    return I.exits(ctx, e, flip=(_gb(B, ev < 0), _gb(B, ev > 0)), B=B)


@njit(cache=True)
def _magzz(h, l, thr):
    n = len(h)
    ev = np.zeros(n, np.int64)
    d = 0
    hi, lo = np.nan, np.nan
    for i in range(n):
        if not (h[i] == h[i]) or not (thr[i] == thr[i]):
            continue
        if not (hi == hi):
            hi, lo = h[i], l[i]
            continue
        if d >= 0:
            hi = max(hi, h[i])
        if d <= 0:
            lo = min(lo, l[i])
        if d >= 0 and l[i] <= hi - thr[i]:
            d = -1
            lo = l[i]
            ev[i] = -1
        elif d <= 0 and h[i] >= lo + thr[i]:
            d = 1
            hi = h[i]
            ev[i] = 1
    return ev


@lux("L0434")
def l0434(ctx, p):
    """Swing Magnitude Filters (LuxAlgo): a swing is confirmed only when price reverses `mult` x ATR(14) (page default
    3.0, wicks) from the running extreme of the current leg. The bar whose low comes `mult` ATR under the leg's high
    confirms a swing high (the filtered structure turns down) -> PE; a high `mult` ATR above the leg's low -> CE.
    Index exit: the next confirmed swing the other way."""
    B = ctx.bars(p["tf"])
    ev = _magzz(B.fh, B.fl, p["mult"] * _atr(B, 14))
    e = _ev(B, ev > 0, ev < 0)
    return I.exits(ctx, e, flip=(_gb(B, ev < 0), _gb(B, ev > 0)), B=B)


@njit(cache=True)
def _reacc(o, h, l, c, a, D, hold, alb, ak):
    """Bull side: a range of D bars after an advance of >= ak ATR over alb bars; the hold-th close in a row above the
    range high (the first of them the first close above it)."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    top = np.full(n, np.nan)
    bot = np.full(n, np.nan)
    for i in range(n):
        j = i - hold + 1
        s0 = j - D
        if s0 - alb < 0 or j < 1:
            continue
        T, Bt = -1e18, 1e18
        for q in range(s0, j):
            T = max(T, h[q])
            Bt = min(Bt, l[q])
        if not (c[j - 1] <= T):
            continue
        ok = True
        for q in range(j, i + 1):
            if not (c[q] > T):
                ok = False
        if not ok:
            continue
        org = 1e18
        for q in range(s0 - alb, s0):
            org = min(org, l[q])
        if a[s0] == a[s0] and c[s0] - org >= ak * a[s0] and Bt > org:
            sig[i] = True
            top[i] = T
            bot[i] = Bt
    return sig, top, bot


def _wyk_range(ctx, p, s):
    B = ctx.bars(p["tf"])
    o, h, l, c = _ser(B, s)
    sig, top, bot = _reacc(o, h, l, c, _atr(B, 14), p["range_bars"], p["hold"], p["trend_lb"], p["min_move_atr"])
    return B, sig, s * top, s * bot


@lux("L0439")
def l0439(ctx, p):
    """Re-accumulation (LuxAlgo, Wyckoff; CE only): a pause of `range_bars` bars (page default minimum 15) after an
    advance of at least `min_move_atr` x ATR14 (default 2.0) over the `trend_lb` bars before it (default 50; measured from
    their lowest low to the close where the range starts), the range low staying above that origin; confirmed when
    `hold` closes in a row (default 3) hold above the range high, the first of them the first close above it -> CE.
    The page's breakout-volume multiple (1.5x) is dropped (no index volume). Index stop: a close below the range low
    (support lost)."""
    B, sig, top, bot = _wyk_range(ctx, p, 1)
    e = _ev(B, sig, np.zeros_like(sig), extra=dict(rlo=bot))
    return I.exits(ctx, e, stop=e["rlo"])


@lux("L0436")
def l0436(ctx, p):
    """Re-distribution (LuxAlgo, Wyckoff; PE only), the mirror of L0439: a pause of `range_bars` bars (default 15) after a
    decline of at least `min_move_atr` x ATR14 (default 2.0) over the `trend_lb` bars before it (default 50), the range
    high staying under the decline's origin; confirmed when `hold` closes in a row (default 3) hold below the range low,
    the first of them the first close below it -> PE. Breakdown volume dropped (no index volume). Index stop: a close
    above the range high (acceptance above)."""
    B, sig, top, bot = _wyk_range(ctx, p, -1)
    e = _ev(B, np.zeros_like(sig), sig, extra=dict(rhi=bot))
    return I.exits(ctx, e, stop=e["rhi"])


@njit(cache=True)
def _fractals(h, l, c, k):
    """Williams fractals of period k (the extreme strictly beyond k bars each side), known k bars later. Returns, as of
    each bar, the latest up-fractal and down-fractal levels."""
    n = len(h)
    up = np.full(n, np.nan)
    dn = np.full(n, np.nan)
    u, d = np.nan, np.nan
    for i in range(2 * k, n):
        p = i - k
        oku, okd = h[p] == h[p], l[p] == l[p]
        for q in range(p - k, i + 1):
            if q != p:
                if not (h[q] < h[p]):
                    oku = False
                if not (l[q] > l[p]):
                    okd = False
        if oku:
            u = h[p]
        if okd:
            d = l[p]
        up[i] = u
        dn[i] = d
    return up, dn


@lux("L0438")
def l0438(ctx, p):
    """Williams Fractal (LuxAlgo; period `k`, default 2: the high strictly above the k bars on each side, confirmed k bars
    later): a tf close crossing above the most recent up fractal (known at the previous bar) -> CE, below the most
    recent down fractal -> PE (the classic Trading Chaos break; the page's separate trend filter is not part of the
    indicator and is not added). Index exit: a close beyond the latest opposite fractal (the trailing anchor)."""
    B = ctx.bars(p["tf"])
    up, dn = _fractals(B.fh, B.fl, B.fc, p["k"])
    u1, d1 = I.shift(up), I.shift(dn)
    c, c1 = B.fc, I.shift(B.fc)
    L = (c > u1) & (c1 <= u1)
    S = (c < d1) & (c1 >= d1)
    e = _ev(B, L, S)
    return I.exits(ctx, e, flip=(_gb(B, c < d1), _gb(B, c > u1)), B=B)


@njit(cache=True)
def _nesting(h, l):
    """Three recursive degrees of swing structure from raw pivots of length 1. Returns the leg direction of each degree
    after each bar (+1 the last confirmed pivot was a low, -1 a high, 0 none)."""
    n = len(h)
    dirs = np.zeros((3, n), np.int64)
    hv = np.full((3, 2), np.nan)          # last two pivot highs per degree (older, newer)
    lv = np.full((3, 2), np.nan)
    dd = np.zeros(3, np.int64)
    for i in range(2, n):
        p = i - 1
        newh = h[p] == h[p] and h[p] > h[p - 1] and h[p] > h[i]
        newl = l[p] == l[p] and l[p] < l[p - 1] and l[p] < l[i]
        vh, vl = h[p], l[p]
        vh2, vl2 = vh, vl
        for g in range(3):
            nh, nl = False, False
            if newh:
                # a degree-g pivot high: push; the middle one of three becomes a degree-(g+1) high
                old, mid = hv[g, 0], hv[g, 1]
                hv[g, 0], hv[g, 1] = mid, vh
                dd[g] = -1
                if old == old and mid == mid and mid > old and mid > vh:
                    nh = True
                    vh2 = mid
            if newl:
                old, mid = lv[g, 0], lv[g, 1]
                lv[g, 0], lv[g, 1] = mid, vl
                dd[g] = 1
                if old == old and mid == mid and mid < old and mid < vl:
                    nl = True
                    vl2 = mid
            if newh and newl:
                dd[g] = 1 if l[i] > l[p] and h[i] < h[p] else dd[g]
            newh, newl = nh, nl
            if nh:
                vh = vh2
            if nl:
                vl = vl2
        for g in range(3):
            dirs[g, i] = dd[g]
    return dirs


@lux("L0441")
def l0441(ctx, p):
    """Fractal Nesting (LuxAlgo; base pivot length 1): short-term pivots are bars whose high (low) is strictly above
    (below) both neighbours, known one bar later; an intermediate pivot high is a short-term high above the short-term
    highs either side of it (known when the next one confirms), and long-term pivots are built the same way from
    intermediate ones. Each degree's leg is up after its last confirmed pivot low, down after a high. All three degrees
    turning up together (the page's full-alignment alert) -> CE; all down -> PE. Index exit: the alignment breaks
    (any degree no longer pointing the trade's way)."""
    B = ctx.bars(p["tf"])
    d = _nesting(B.fh, B.fl)
    up = (d[0] > 0) & (d[1] > 0) & (d[2] > 0)
    dn = (d[0] < 0) & (d[1] < 0) & (d[2] < 0)
    L = I.turn_on(_gb(B, up), B)
    S = I.turn_on(_gb(B, dn), B)
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(_gb(B, ~up), _gb(B, ~dn)), B=B)


@njit(cache=True)
def _hcount(o, h, l, c, e, lb, maxc):
    """Bull side of Al Brooks' bar counting: armed[s] when bar s is a pullback bar (high under the previous bar's) in a
    bull leg after exactly one earlier attempt (H1), so a break of its high is the H2."""
    n = len(c)
    armed = np.zeros(n, np.bool_)
    bull = False
    cnt = 0
    inpb = False
    for i in range(lb + 1, n):
        if not (e[i] == e[i]) or not (e[i - 1] == e[i - 1]):
            continue
        hh = -1e18
        for q in range(i - lb, i):
            hh = max(hh, h[q])
        if h[i] >= hh and c[i] > e[i] and e[i] > e[i - 1]:
            bull, cnt, inpb = True, 0, False
            continue
        if not bull:
            continue
        if h[i] < h[i - 1]:
            inpb = True
        elif inpb and h[i] > h[i - 1]:
            cnt += 1
            inpb = False
            if cnt > maxc:
                bull = False
                continue
        if inpb and cnt == 1 and h[i] < h[i - 1] and e[i] > e[i - 1]:
            armed[i] = True
    return armed


@lux("L0444")
def l0444(ctx, p):
    """Bar Counting H1/H2 (LuxAlgo, Al Brooks; trade 'second entries'): EMA(`ema`) on tf closes (page gives no default:
    20, the classic). A bull leg starts (count reset) on a bar making a new `lb`-bar high (page gives no default: 20) that
    closes above a rising EMA; inside it, a pullback is a bar with a lower high and each later bar trading above the
    previous bar's high is an attempt (H1, H2, ...; at most 4, then the count stops). After H1, every pullback bar is a
    signal bar: a 1-minute high above it within the next bar (the buy stop one tick beyond it) is the H2 -> CE, while the
    EMA is still rising. L2 mirrored -> PE. Index stop: the signal bar's low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    em = I.ema(B.fc, p["ema"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        out.append(_hcount(o, h, l, c, s * em, p["lb"], 4))
    e = I.breakout_next(ctx, B, _gb(B, out[0]), _gb(B, out[1]), _g(B, B.fh), _g(B, B.fl), 1, lo=WIN[0], hi=WIN[1],
                        extra=dict(slo=_g(B, B.fl), shi=_g(B, B.fh)))
    return _stop_exit(ctx, e, stop=("slo", "shi"))


@njit(cache=True)
def _bos_pb(o, h, l, c, ph, phb, look, minsep, maxage):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ref = np.full(n, np.nan)
    top, topb, used = np.nan, -1, True
    act, rt = False, False
    r, ext, st = np.nan, np.nan, -1
    for i in range(n):
        if ph[i] == ph[i]:
            top, topb, used = ph[i], phb[i], False
        x = c[i]
        if not (x == x):
            continue
        if act:
            if x < r or i - st > maxage:
                act = False
            elif not rt:
                if l[i] <= r and i - st >= minsep:
                    rt = True
                else:
                    ext = max(ext, h[i])
            elif x > ext:
                sig[i] = True
                ref[i] = r
                act = False
        if not act and not used and x > top and i - topb <= look:
            act, rt, r, ext, st = True, False, top, h[i], i
            used = True
    return sig, ref


@lux("L0446")
def l0446(ctx, p):
    """Valid BOS Pullback (LuxAlgo): swings of `swing` bars left and right (page gives no defaults: 5 / 5) no older than
    `look` bars (100). A close above the last swing high starts a setup (minimum initial break 0 ticks); the highest high
    since then is the developing extreme. The retest: a later bar (at least `minsep` = 1 bar after the break) whose low
    comes back to the broken level. After the retest, a close above that extreme confirms the BOS -> CE. A close back
    below the level (tolerance 0) or `maxage` bars (50) without confirmation voids the setup. Mirror -> PE. Index stop:
    a close back through the broken level."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, _, _ = _piv(h, l, p["swing"], p["swing"])
        sig, ref = _bos_pb(o, h, l, c, ph, phb, 100, 1, 50)
        out.append((sig, s * ref))
    e = _ev(B, out[0][0], out[1][0], extra=dict(rl=out[0][1], rs=out[1][1]))
    return _stop_exit(ctx, e, stop=("rl", "rs"))


@njit(cache=True)
def _ob_rej(o, h, l, c, ph, phb, pl, plb, back, win, body):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    zb = np.full(n, np.nan)
    top, tused, btm, bused = np.nan, True, np.nan, True
    os = 0
    act, zt, zbot, st = False, np.nan, np.nan, -1
    for i in range(n):
        if ph[i] == ph[i]:
            top, tused = ph[i], False
        if pl[i] == pl[i]:
            btm, bused = pl[i], False
        x = c[i]
        if not (x == x):
            continue
        if act and i > st:
            if os != 1 or i - st > win or x < zbot:
                act = False
            elif l[i] <= zt and x > zt and x > o[i] and (x - o[i]) >= body * (h[i] - l[i]):
                sig[i] = True
                zb[i] = zbot
                act = False
        if not tused and x > top:
            if os == -1:
                k = i
                for q in range(max(i - back, 0), i + 1):
                    if l[q] < l[k]:
                        k = q
                if h[k] <= top:
                    act, zt, zbot, st = True, h[k], l[k], i
            os = 1
            tused = True
        elif not bused and x < btm:
            os = -1
            bused = True
            act = False
    return sig, zb


@lux("L0447")
def l0447(ctx, p):
    """Short-Term Order Block Rejections (LuxAlgo): structure pivots of `swing` bars (page gives no default: 5); a bullish
    CHoCH (a close above the last swing high while structure was bearish) anchors the order block at the lowest-low candle
    of the last `back` bars (10) up to the CHoCH, kept only when its high is not above the broken swing high. Within
    `win` bars (20) a bar that trades into the block (low at or under its high), closes above it, green, with a body of at
    least `body` (50%) of its range, while structure is still bullish, is the 'OB' rejection -> CE. A close below the block
    voids it. Mirror -> PE. Index stop: a close beyond the block's far side."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, pl, plb = _piv(h, l, p["swing"], p["swing"])
        sig, zb = _ob_rej(o, h, l, c, ph, phb, pl, plb, 10, 20, 0.5)
        out.append((sig, s * zb))
    e = _ev(B, out[0][0], out[1][0], extra=dict(zl=out[0][1], zs=out[1][1]))
    return _stop_exit(ctx, e, stop=("zl", "zs"))


# ================================================================================================ Smart Money: AMD
@njit(cache=True)
def _amd(o, h, l, c, a, acc, maxpct, win, mode, k1, k2, k3):
    """Accumulation range of `acc` bars no taller than maxpct % of price; then, within `win` bars, a sweep of one side
    and the reversal: mode 0 (POC): a close beyond the range's time-at-price POC by k1 ATR on a body >= k2 ATR closing in
    the outer (1 - k3) of its bar; mode 1 (FVG): a close back inside the range with a 3-bar gap of >= k1 ATR in the
    reversal's direction. Returns ev (+1 / -1), stop and target levels."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    act = False
    top, bot, poc, s0 = 0.0, 0.0, 0.0, -1
    swl, swh = False, False
    lowx, highx = 0.0, 0.0
    rows = 20
    for i in range(n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if act and i - s0 > win:
            act = False
        if act:
            if l[i] < bot:
                swl = True
                lowx = min(lowx, l[i])
            if h[i] > top:
                swh = True
                highx = max(highx, h[i])
            rng = h[i] - l[i]
            if mode == 0:
                if swl and x > poc + k1 * a[i] and (x - o[i]) >= k2 * a[i] and rng > 0 and (x - l[i]) >= k3 * rng:
                    ev[i], st[i], tg[i] = 1, bot, top
                    act = False
                elif swh and x < poc - k1 * a[i] and (o[i] - x) >= k2 * a[i] and rng > 0 and (h[i] - x) >= k3 * rng:
                    ev[i], st[i], tg[i] = -1, top, bot
                    act = False
            else:
                if i >= 2 and swl and x > bot and l[i] - h[i - 2] >= k1 * a[i] and l[i] > h[i - 2]:
                    ev[i], st[i], tg[i] = 1, x - k2 * a[i], x + k3 * k2 * a[i]
                    act = False
                elif i >= 2 and swh and x < top and l[i - 2] - h[i] >= k1 * a[i] and h[i] < l[i - 2]:
                    ev[i], st[i], tg[i] = -1, x + k2 * a[i], x - k3 * k2 * a[i]
                    act = False
            continue
        if i < acc:
            continue
        T, Bm = -1e18, 1e18
        for q in range(i - acc + 1, i + 1):
            T = max(T, h[q])
            Bm = min(Bm, l[q])
        if T - Bm <= maxpct / 100.0 * x:
            act, top, bot, s0 = True, T, Bm, i
            swl, swh = False, False
            lowx, highx = Bm, T
            if mode == 0:
                cnt = np.zeros(rows)
                step = (T - Bm) / rows
                for q in range(i - acc + 1, i + 1):
                    for r in range(rows):
                        lo_r = Bm + r * step
                        if l[q] <= lo_r + step and h[q] >= lo_r:
                            cnt[r] += 1
                best = 0
                for r in range(rows):
                    if cnt[r] > cnt[best]:
                        best = r
                poc = Bm + (best + 0.5) * step
    return ev, st, tg


@lux("L0448")
def l0448(ctx, p):
    """AMD POC Trade Setup (LuxAlgo): accumulation = `acc` tf bars (page gives no default: 20) whose whole range is at
    most `max_pct` % of price (0.4 on 5-minute bars, scaled by sqrt(tf / 5) as the page's 'normalize range' option);
    its point of control is a time-at-price proxy (20 rows; each bar counts in every row its range touches; the index has
    no volume). Within `win` bars (20) after it: price trades below the range low (manipulation), then a bar closes above
    the POC by >= 0.1 ATR14 with a body >= 0.5 ATR14 closing in the top 30% of its range -> CE; the mirror after a sweep of
    the high -> PE. One setup per range. Index stop: the sweep-side range boundary; index target: the opposite
    boundary (the page's levels)."""
    B = ctx.bars(p["tf"])
    mp = p["max_pct"] * np.sqrt(p["tf"] / 5.0)
    ev, st, tg = _amd(B.fo, B.fh, B.fl, B.fc, _atr(B), p["acc"], mp, 20, 0, 0.1, 0.5, 0.7)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st, tg=tg))
    return I.exits(ctx, e, stop=e["st"], tgt=e["tg"])


@lux("L0453")
def l0453(ctx, p):
    """AMD FVG Trade Setup (LuxAlgo): accumulation = `acc` tf bars (page gives no default: 20) inside `max_pct` % of price
    (0.4); within `win` bars (20) after it, price breaks below the range low (manipulation, sell-side taken) and a later
    bar closes back above the range low leaving a bullish fair value gap (its low above the high two bars back) of at
    least 0.2 ATR14 -> CE; mirror after a push above the high -> PE (the page's session filter is not applied: one NSE
    session). Index stop: 1.5 ATR14 from the signal close; index target: 2R (page gives no defaults for its ATR stop
    multiple and reward-to-risk)."""
    B = ctx.bars(p["tf"])
    ev, st, tg = _amd(B.fo, B.fh, B.fl, B.fc, _atr(B), p["acc"], p["max_pct"], 20, 1, 0.2, 1.5, 2.0)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st, tg=tg))
    return I.exits(ctx, e, stop=e["st"], tgt=e["tg"])


# ================================================================================================ sweep -> shift -> FVG
@njit(cache=True)
def _ssf(o, h, l, c, a, pool1, pool2, sh, cb, shw, body, fk):
    """Bull side: a sweep of a pool (a low under pool1 or pool2; a pool is consumed once swept, a changed value is a new
    pool), optionally closed back above within cb bars (cb 0: not required); within shw bars of the sweep a close above
    the last confirmed structure high `sh` (as of that bar) on a body >= body ATR, with a bullish FVG (>= fk ATR)
    printed since the sweep. Returns the setup flag, the FVG's top and middle, and the sweep extreme."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ftop = np.full(n, np.nan)
    fmid = np.full(n, np.nan)
    sx = np.full(n, np.nan)
    p1, u1, p2, u2 = np.nan, True, np.nan, True
    act, s0, ext, back, lvl0 = False, -1, 0.0, False, 0.0
    gt, gb = np.nan, np.nan
    for i in range(n):
        if pool1[i] == pool1[i] and pool1[i] != p1:
            p1, u1 = pool1[i], False
        if pool2[i] == pool2[i] and pool2[i] != p2:
            p2, u2 = pool2[i], False
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        hit = False
        if not u1 and l[i] < p1:
            hit, lvl0, u1 = True, p1, True
        if not u2 and l[i] < p2:
            if not hit or p2 > lvl0:
                lvl0 = p2
            hit, u2 = True, True
        if hit:
            act, s0, ext, back = True, i, l[i], cb == 0
            gt, gb = np.nan, np.nan
        if not act:
            continue
        if i - s0 > shw:
            act = False
            continue
        ext = min(ext, l[i])
        if not back:
            if x > lvl0:
                back = True
            elif i - s0 >= cb:
                act = False
                continue
        if i >= s0 + 2 and l[i] > h[i - 2] and l[i] - h[i - 2] >= fk * a[i]:
            gt, gb = l[i], h[i - 2]
        if back and gt == gt and sh[i] == sh[i] and x > sh[i] and (x - o[i]) >= body * a[i]:
            sig[i] = True
            ftop[i] = gt
            fmid[i] = (gt + gb) / 2.0
            sx[i] = ext
            act = False
    return sig, ftop, fmid, sx


def _ffill(x):
    import pandas as pd
    return pd.Series(np.asarray(x, float)).ffill().to_numpy()


def _ssf_run(ctx, B, pool_len, cb, shw, struct_len, body, fk, pdl=False):
    """Both sides of _ssf: pools = the last confirmed pool_len swing (and, with pdl, the previous day's low / high)."""
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        _, _, pl, _ = _piv(h, l, pool_len, pool_len)
        pool2 = np.full(len(c), np.nan)
        if pdl:
            pool2 = np.repeat(ctx.pL if s > 0 else -ctx.pH, B.nb)
        ph2, _, _, _ = _piv(h, l, struct_len, struct_len)
        sig, ft, fm, sx = _ssf(o, h, l, c, a, _ffill(pl), pool2, _ffill(ph2), cb, shw, body, fk)
        out.append((sig, s * ft, s * sx))
    return out


def _ssf_entries(ctx, B, out, win):
    (sL, lL, xL), (sS, lS, xS) = out
    e = _touch(ctx, B, sL, sS, lL, lS, win, extra=dict(xl=xL, xs=xS))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


@lux("L0449")
def l0449(ctx, p):
    """Displacement Sweep Reversal (LuxAlgo): swing pivots of `swing` bars (page gives no default: 5). A bar trading below
    the last confirmed swing low is the sweep; within 10 bars (max bars to structure break) a bar closes above the last
    confirmed swing high (the opposing structure) with a body of at least 1.0 ATR14 (significant body), and a bullish FVG
    (>= 0.1 ATR14) has printed since the sweep -> the entry window opens: CE when a 1-minute low comes back to the FVG's
    top within 10 bars. Mirror -> PE. Index stop: the sweep's extreme."""
    B = ctx.bars(p["tf"])
    out = _ssf_run(ctx, B, p["swing"], 0, 10, p["swing"], 1.0, 0.1)
    return _ssf_entries(ctx, B, out, 10)


@lux("L0523")
def l0523(ctx, p):
    """ICT Model 2022 (LuxAlgo): pools = the previous day's low (each new day) and the last confirmed `pool_len`-bar swing
    low (old lows; page gives no default: 20) (Asia / London ranges do not exist on NSE; killzone filter off). A raid: a
    bar trades below the pool. Within 10 bars (shift window) a close above the last confirmed 3-bar structure swing high
    (market structure shift), with a bullish FVG (minimum gap 0.1 ATR14) printed since the raid; entry at the gap edge:
    a 1-minute low back to the FVG's top within 10 bars -> CE. Mirror (previous day's high, swing highs) -> PE. Index
    stop: beyond the raided extreme."""
    B = ctx.bars(p["tf"])
    out = _ssf_run(ctx, B, p["pool_len"], 0, 10, 3, 0.0, 0.1, pdl=True)
    return _ssf_entries(ctx, B, out, 10)


@lux("L0528")
def l0528(ctx, p):
    """Smart Money Reversal (LuxAlgo): pools = the last confirmed `pool_len`-bar swing low (page gives no default: 10). The
    sweep: a bar trades below it and a close comes back above it within 3 bars (sweep close-back). Within 10 bars of
    the sweep (sequence window) a displacement close above the last confirmed 3-bar structure high (the change of
    character) on a body of at least 1.0 ATR14, with a bullish FVG printed in the leg; the retrace entry: a 1-minute low
    back to the FVG's top within 10 bars -> CE. Mirror -> PE. Index stop: the sweep extreme (stop buffer 0)."""
    B = ctx.bars(p["tf"])
    out = _ssf_run(ctx, B, p["pool_len"], 3, 10, 3, 1.0, 0.0)
    return _ssf_entries(ctx, B, out, 10)


# ================================================================================================ breakouts with FVG
@njit(cache=True)
def _sig_break(o, h, l, c, a, ph, maxlv, maxage, body):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    lv = np.full(maxlv, np.nan)
    lb = np.full(maxlv, -1, np.int64)
    for i in range(n):
        if ph[i] == ph[i]:
            j = 0
            for k in range(maxlv):
                if lb[k] < lb[j]:
                    j = k
            lv[j], lb[j] = ph[i], i
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        hit, aged = False, False
        for k in range(maxlv):
            if lb[k] >= 0 and lv[k] == lv[k] and x > lv[k]:
                if i - lb[k] <= maxage:
                    hit = True
                else:
                    aged = True
                lv[k], lb[k] = np.nan, -1
        if hit:
            fvg = (i >= 2 and l[i] > h[i - 2]) or (i >= 3 and l[i - 1] > h[i - 3])
            if (x - o[i]) >= body * a[i] and fvg:
                sig[i] = True
    return sig


@lux("L0452")
def l0452(ctx, p):
    """Significant Breakout Levels (FVG) (LuxAlgo): pivot highs of `swing` bars left and right (page gives no defaults:
    5 / 5) are resistance levels (at most 5 live, each live for 200 bars, the max level age); a tf close above a live
    level whose candle body is at least `body` x ATR14 (page gives no default: 1.0) with a bullish fair value gap at this
    bar or the one before (low above the high two bars earlier) -> CE (green box); a close through a level without both
    tests deletes it. Pivot lows mirrored -> PE."""
    B = ctx.bars(p["tf"])
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, _, _, _ = _piv(h, l, p["swing"], p["swing"])
        out.append(_sig_break(o, h, l, c, a, ph, 5, 200, p["body"]))
    return _ev(B, out[0], out[1])


@njit(cache=True)
def _eqh_break(o, h, l, c, a, ph, phb, tol, maxd, maxage, body):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    pv, pb = np.nan, -1
    zl, zb = np.nan, -1
    for i in range(n):
        if ph[i] == ph[i]:
            if pv == pv and abs(ph[i] - pv) <= tol * pv and phb[i] - pb <= maxd:
                zl, zb = max(ph[i], pv), i
            pv, pb = ph[i], phb[i]
        x = c[i]
        if not (x == x) or not (a[i] == a[i]) or not (zl == zl):
            continue
        if i - zb > maxage:
            zl = np.nan
            continue
        if h[i] > zl:
            fvg = (i >= 2 and l[i] > h[i - 2]) or (i >= 3 and l[i - 1] > h[i - 3])
            if x > zl and (x - o[i]) >= body * a[i] and fvg:
                sig[i] = True
            zl = np.nan
    return sig


@lux("L0455")
def l0455(ctx, p):
    """EQH/EQL FVG Breakouts (LuxAlgo): two consecutive confirmed pivot highs (`swing` bars each side; page gives no
    defaults: 5) within `tol_pct` % (0.1) of each other and at most 50 bars apart form an equal-highs zone (its level the
    higher of the two), live for 200 bars. The first bar trading above it resolves the zone: a close above it with a
    body of at least 0.5 ATR14 and a bullish FVG at this bar or the one before -> CE (breakout); otherwise it was a sweep
    and no trade. Equal lows mirrored -> PE."""
    B = ctx.bars(p["tf"])
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, _, _ = _piv(h, l, p["swing"], p["swing"])
        out.append(_eqh_break(o, h, l, c, a, ph, phb, p["tol_pct"] / 100.0, 50, 200, 0.5))
    return _ev(B, out[0], out[1])


# ================================================================================================ HTF sweeps (CRT)
@njit(cache=True)
def _crt(o, h, l, c, cur, pH, pL):
    """Bear side read on the plain series: within one HTF period, a bar trading above the previous HTF high and closing
    back under it is the sweep; a later (or the same) bar of that period printing a bearish FVG while closing under the
    previous high -> PE. Bull mirrored. ev +1 / -1, stop (sweep extreme), target (the other side)."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    per = -1
    sh, sl, xh, xl, doneh, donel = False, False, 0.0, 0.0, False, False
    for i in range(n):
        if cur[i] != per:
            per = cur[i]
            sh, sl, doneh, donel = False, False, False, False
        x = c[i]
        if not (x == x) or not (pH[i] == pH[i]):
            continue
        if not sh and h[i] > pH[i] and x < pH[i]:
            sh, xh = True, h[i]
        elif sh:
            xh = max(xh, h[i])
        if not sl and l[i] < pL[i] and x > pL[i]:
            sl, xl = True, l[i]
        elif sl:
            xl = min(xl, l[i])
        if i >= 2:
            if sh and not doneh and h[i] < l[i - 2] and x < pH[i]:
                ev[i], st[i], tg[i] = -1, xh, pL[i]
                doneh = True
            elif sl and not donel and l[i] > h[i - 2] and x > pL[i]:
                ev[i], st[i], tg[i] = 1, xl, pH[i]
                donel = True
    return ev, st, tg


@lux("L0456")
def l0456(ctx, p):
    """CRT Sweep & Setup Highlighter (LuxAlgo, candle range theory): the previous `htf`-minute candle's high and low (the
    page's example 60 minutes; bars from 09:15, the last one of the day shorter). Within the current HTF candle, a tf bar
    trading above the previous high (minimum break 0) and closing back inside is the sweep; the setup confirms (setup type
    FVG) when a bar of the same HTF candle prints a bearish fair value gap while still under the previous high -> PE; the
    low-side mirror -> CE. Once per side per HTF candle. Index stop: the sweep's extreme; index target: the previous HTF
    candle's other side."""
    B = ctx.bars(p["tf"])
    HB = ctx.bars(p["htf"])
    done, cont = _htf_ids(B, HB)
    prev = cont - 1
    pH, pL = _take(HB.fh, prev), _take(HB.fl, prev)
    ev, st, tg = _crt(B.fo, B.fh, B.fl, B.fc, cont, pH, pL)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st, tg=tg))
    return I.exits(ctx, e, stop=e["st"], tgt=e["tg"])


@njit(cache=True)
def _htf_sweep(c, l, h, cur, pL, pH, pC):
    n = len(c)
    ev = np.zeros(n, np.int64)
    per = -1
    lo, hi, dl, ds = 0.0, 0.0, False, False
    for i in range(n):
        if cur[i] != per:
            per = cur[i]
            lo, hi, dl, ds = l[i], h[i], False, False
        else:
            lo, hi = min(lo, l[i]), max(hi, h[i])
        x = c[i]
        if not (x == x) or not (pC[i] == pC[i]):
            continue
        if not dl and lo < pL[i] and x > pC[i]:
            ev[i] = 1
            dl = True
        elif not ds and hi > pH[i] and x < pC[i]:
            ev[i] = -1
            ds = True
    return ev


@lux("L0462")
def l0462(ctx, p):
    """HTF Sweep Signals (LuxAlgo): the previous `htf`-minute candle (page gives no default: 60; bars from 09:15). On tf
    bars, as soon as the developing HTF candle has traded below the previous HTF low and the tf close is above the previous
    HTF close -> CE (bullish sweep, triangle below); above the previous high and closing under the previous close -> PE.
    Once per side per HTF candle; trend filter off (optional on the page)."""
    B = ctx.bars(p["tf"])
    HB = ctx.bars(p["htf"])
    done, cont = _htf_ids(B, HB)
    prev = cont - 1
    ev = _htf_sweep(B.fc, B.fl, B.fh, cont, _take(HB.fl, prev), _take(HB.fh, prev), _take(HB.fc, prev))
    return _ev(B, ev > 0, ev < 0)


# ================================================================================================ CISD
@njit(cache=True)
def _cisd(o, h, l, c, nmin, rflt):
    """Bull CISD: the latest completed run of >= nmin consecutive bearish candles (the manipulation leg); the first later
    close above the open of the run's first candle. rflt > 0: the run's low must be the lowest low of the last rflt bars
    (as of the run's end). Returns the flag, the run's low and its first open."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    rlo = np.full(n, np.nan)
    rop = np.full(n, np.nan)
    run = 0
    cur_open, cur_low = 0.0, 0.0
    act, op, lw = False, 0.0, 0.0
    for i in range(n):
        x = c[i]
        if not (x == x):
            continue
        if x < o[i]:
            if run == 0:
                cur_open, cur_low = o[i], l[i]
            else:
                cur_low = min(cur_low, l[i])
            run += 1
            act = False
            continue
        if run >= nmin:
            ok = True
            if rflt > 0:
                for q in range(max(i - rflt, 0), i):
                    if l[q] < cur_low:
                        ok = False
            if ok:
                act, op, lw = True, cur_open, cur_low
        run = 0
        if act and x > op:
            sig[i] = True
            rlo[i] = lw
            rop[i] = op
            act = False
    return sig, rlo, rop


def _cisd_both(B, nmin, rflt):
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        sig, rlo, rop = _cisd(o, h, l, c, nmin, rflt)
        out.append((sig, s * rlo, s * rop))
    return out


@lux("L0478")
def l0478(ctx, p):
    """CISD Projections (LuxAlgo): the manipulation leg = a run of at least `nmin` consecutive bearish tf candles (page
    gives no default for the bars threshold: 2) whose low is the lowest low of the last 20 bars (the CISD filter's default
    20); the change in state of delivery = the first later close above the open of the leg's first candle -> CE (a new
    bearish run replaces the leg). Mirror -> PE. Index stop: a close back beyond the leg's extreme (the page's CHoCH
    invalidation); index target: the 2x projection of the leg from the CISD level (the page's '2 - 2.5 workhorse')."""
    B = ctx.bars(p["tf"])
    (sL, loL, opL), (sS, loS, opS) = _cisd_both(B, p["nmin"], 20)
    e = _ev(B, sL, sS, extra=dict(xl=loL, xs=loS, tl=opL + 2 * (opL - loL), ts=opS - 2 * (loS - opS)))
    return _stop_exit(ctx, e, stop=("xl", "xs"), tgt=("tl", "ts"))


@lux("L0460")
def l0460(ctx, p):
    """HTF CISD Projections (LuxAlgo): the same CISD as L0478 (a run of at least `nmin` = 2 bearish tf candles, then a close
    above its first open -> CE; mirror -> PE; CISD range filter off) taken only with the HTF trend filter: CE only while
    the close is above both the EMA(`ema`) of 60-minute closes and of 240-minute closes (page gives no default length:
    50; the last completed HTF bars), PE only below both. Index stop: a close back through the setup's range (the
    'invalidate on CHoCH' option)."""
    B = ctx.bars(p["tf"])
    (sL, loL, _), (sS, loS, _) = _cisd_both(B, p["nmin"], 0)
    c = B.fc
    up, dn = np.ones(len(c), bool), np.ones(len(c), bool)
    for m in (60, 240):
        HB = ctx.bars(m)
        done, _ = _htf_ids(B, HB)
        em = _take(I.ema(HB.fc, p["ema"]), done)
        up &= c > em
        dn &= c < em
    e = _ev(B, sL & up, sS & dn, extra=dict(xl=loL, xs=loS))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


# ================================================================================================ FVG family
def _fvg_flat(B):
    h2, l2 = I.shift(B.fh, 2), I.shift(B.fl, 2)
    bull = B.fl > h2
    bear = B.fh < l2
    return bull, bear, h2, l2


@lux("L0480")
def l0480(ctx, p):
    """Fair Value Gap (LuxAlgo): a bullish gap prints when the tf bar's low is above the high two bars back, by more than
    the Auto threshold (the 200-bar rolling mean of (high - low) / low: the page's 'Auto' from average volatility, made
    rolling); the gap is a zone where price may return before continuing: a 1-minute low back down to the gap's top
    within `win` bars (20) -> CE; bearish gaps mirrored -> PE. Index stop: a close through the gap's far edge (the page's
    mitigation, the box deleted)."""
    B = ctx.bars(p["tf"])
    bull, bear, h2, l2 = _fvg_flat(B)
    thr = I.sma((B.fh - B.fl) / B.fl, 200)
    L = bull & ((B.fl - h2) / h2 > thr)
    S = bear & ((l2 - B.fh) / B.fh > thr)
    e = _touch(ctx, B, L, S, B.fl, B.fh, p["win"], extra=dict(gb=h2, gt=l2))
    return _stop_exit(ctx, e, stop=("gb", "gt"))


@njit(cache=True)
def _ifvg(o, h, l, c, a, k, K):
    """Bear signal on the plain series: a bullish FVG (>= k ATR) closed through downward becomes a bearish IFVG; a later
    bar whose high comes into it and closes back below it -> -1 (once per zone); a close above its top retires it. The
    mirror for bearish gaps -> +1. Up to K live zones per list."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    fb = np.full((K, 2), np.nan)     # live bullish FVGs (bot, top)
    fs = np.full((K, 2), np.nan)     # live bearish FVGs
    ib = np.full((K, 3), np.nan)     # bearish IFVG (from bullish gaps): bot, top, formed bar
    iu = np.full((K, 3), np.nan)     # bullish IFVG
    pb, ps, pib, piu = 0, 0, 0, 0
    for i in range(2, n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        # retests of existing inversions first (formed on earlier bars)
        for z in range(K):
            if ib[z, 0] == ib[z, 0] and ib[z, 2] < i:
                if x > ib[z, 1]:
                    ib[z, 0] = np.nan
                elif h[i] >= ib[z, 0] and x < ib[z, 0] and ev[i] == 0:
                    ev[i], st[i] = -1, ib[z, 1]
                    ib[z, 0] = np.nan
            if iu[z, 0] == iu[z, 0] and iu[z, 2] < i:
                if x < iu[z, 0]:
                    iu[z, 0] = np.nan
                elif l[i] <= iu[z, 1] and x > iu[z, 1] and ev[i] == 0:
                    ev[i], st[i] = 1, iu[z, 0]
                    iu[z, 0] = np.nan
        # inversions
        for z in range(K):
            if fb[z, 0] == fb[z, 0] and x < fb[z, 0]:
                ib[pib, 0], ib[pib, 1], ib[pib, 2] = fb[z, 0], fb[z, 1], i
                pib = (pib + 1) % K
                fb[z, 0] = np.nan
            if fs[z, 0] == fs[z, 0] and x > fs[z, 1]:
                iu[piu, 0], iu[piu, 1], iu[piu, 2] = fs[z, 0], fs[z, 1], i
                piu = (piu + 1) % K
                fs[z, 0] = np.nan
        # new gaps
        if l[i] > h[i - 2] and l[i] - h[i - 2] >= k * a[i]:
            fb[pb, 0], fb[pb, 1] = h[i - 2], l[i]
            pb = (pb + 1) % K
        if h[i] < l[i - 2] and l[i - 2] - h[i] >= k * a[i]:
            fs[ps, 0], fs[ps, 1] = h[i], l[i - 2]
            ps = (ps + 1) % K
    return ev, st


@lux("L0466")
def l0466(ctx, p):
    """Inversion Fair Value Gaps (LuxAlgo): fair value gaps at least `k` x ATR14 wide (page gives no default: 0.25); a
    bullish gap that a tf close goes below becomes a bearish inversion zone; signal preference close: a later bar whose
    high comes up into the zone and closes back below its bottom -> PE (resistance confirmed); a broken bearish gap
    becomes a bullish inversion, a later bar trading down into it and closing above its top -> CE. One signal per zone;
    a close through the zone's far side retires it (up to 8 live zones a side). Index stop: a close beyond the zone's far
    side."""
    B = ctx.bars(p["tf"])
    ev, st = _ifvg(B.fo, B.fh, B.fl, B.fc, _atr(B), p["k"], 8)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st))
    return I.exits(ctx, e, stop=e["st"])


@njit(cache=True)
def _instant(h, l, c, a, w, k):
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    for i in range(3, n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if l[i - 1] > h[i - 3] and l[i - 1] - h[i - 3] >= w * a[i - 1] and x < h[i - 3]:
            m = (l[i - 1] + h[i - 3]) / 2.0
            ev[i], st[i], tg[i] = -1, m + k * a[i], m - k * a[i]
        elif h[i - 1] < l[i - 3] and l[i - 3] - h[i - 1] >= w * a[i - 1] and x > l[i - 3]:
            m = (h[i - 1] + l[i - 3]) / 2.0
            ev[i], st[i], tg[i] = 1, m - k * a[i], m + k * a[i]
    return ev, st, tg


@lux("L0495")
def l0495(ctx, p):
    """FVG Instantaneous Mitigation Signals (LuxAlgo): a bullish fair value gap printed on the previous tf bar (width
    filter 0) that this bar closes back below (filled one bar after forming) -> PE; a bearish gap closed back above at
    once -> CE. Index stop and target: `k` x ATR14 (page gives no default: 2) beyond / short of the mitigated gap's average
    level (the page's SL / TP areas)."""
    B = ctx.bars(p["tf"])
    ev, st, tg = _instant(B.fh, B.fl, B.fc, _atr(B), 0.0, p["k"])
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st, tg=tg))
    return I.exits(ctx, e, stop=e["st"], tgt=e["tg"])


@lux("L0498")
def l0498(ctx, p):
    """ICT Implied Fair Value Gap (LuxAlgo): three tf candles where the middle one is bullish with a body larger than both
    neighbours', the first candle's high reaches the third's low (no plain gap), and both flanking shadows (the first's
    upper, the third's lower) are at least `shadow` % (page default 30) of the third candle's range; the implied gap runs
    from the middle of the first's upper shadow to the middle of the third's lower shadow (when that is higher). A
    1-minute low back to the gap's top within 20 bars -> CE (support on the return); the bearish mirror -> PE. Index
    stop: a close beyond the gap's far side."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        oa, ha, ca = I.shift(o, 2), I.shift(h, 2), I.shift(c, 2)
        ob, cb = I.shift(o), I.shift(c)
        rng = h - l
        bodyb = np.abs(cb - ob)
        us_a = ha - np.fmax(oa, ca)
        ls_c = np.fmin(o, c) - l
        top = (l + np.fmin(o, c)) / 2
        bot = (ha + np.fmax(oa, ca)) / 2
        ok = ((cb > ob) & (bodyb > np.abs(ca - oa)) & (bodyb > np.abs(c - o)) & (ha >= l)
              & (us_a >= p["shadow"] / 100 * rng) & (ls_c >= p["shadow"] / 100 * rng) & (top > bot) & (rng > 0))
        out.append((ok, s * top, s * bot))
    (L, tL, bL), (S, tS, bS) = out
    e = _touch(ctx, B, L, S, tL, tS, 20, extra=dict(bl=bL, bs=bS))
    return _stop_exit(ctx, e, stop=("bl", "bs"))


@njit(cache=True)
def _bpr(h, l, win):
    """Bull BPR at bar i: a bullish FVG at i overlapping a bearish FVG printed within the previous `win` bars (the most
    recent one that overlaps); returns the overlap's top and bottom."""
    n = len(h)
    top = np.full(n, np.nan)
    bot = np.full(n, np.nan)
    for i in range(2, n):
        if not (l[i] > h[i - 2]):
            continue
        for j in range(i - 1, max(i - win, 2) - 1, -1):
            if h[j] < l[j - 2]:
                lo = max(h[j], h[i - 2])
                hi = min(l[j - 2], l[i])
                if hi > lo:
                    top[i], bot[i] = hi, lo
                    break
    return top, bot


@lux("L0506")
def l0506(ctx, p):
    """Balanced Price Range (LuxAlgo): a bullish fair value gap on a tf bar that overruns a bearish gap printed within the
    previous `pair` bars (page default pairing window 10) marks the overlap of the two as a bullish zone; its first retest
    (a 1-minute low back to the zone's top, within 20 bars) -> CE, continuation toward the newer gap's side; the bearish
    mirror -> PE. Index stop: a close beyond the zone's far side (violation trigger: close, the page's default)."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        top, bot = _bpr(h, l, p["pair"])
        out.append((np.isfinite(top), s * top, s * bot))
    (L, tL, bL), (S, tS, bS) = out
    e = _touch(ctx, B, L, S, tL, tS, 20, extra=dict(bl=bL, bs=bS))
    return _stop_exit(ctx, e, stop=("bl", "bs"))


@njit(cache=True)
def _fvg_avgs(h, l, c, k):
    """The average of the last k unmitigated bullish gaps' bottoms and bearish gaps' tops (carried while none)."""
    n = len(c)
    ub = np.full(n, np.nan)
    ut = np.full(n, np.nan)
    BB = np.full(64, np.nan)
    TT = np.full(64, np.nan)
    nb, nt = 0, 0
    lb, lt = np.nan, np.nan
    for i in range(2, n):
        x = c[i]
        if l[i] > h[i - 2]:
            if nb == 64:
                for q in range(63):
                    BB[q] = BB[q + 1]
                nb = 63
            BB[nb] = h[i - 2]
            nb += 1
        if h[i] < l[i - 2]:
            if nt == 64:
                for q in range(63):
                    TT[q] = TT[q + 1]
                nt = 63
            TT[nt] = l[i - 2]
            nt += 1
        if x == x:
            m = 0
            for q in range(nb):
                if not (x < BB[q]):
                    BB[m] = BB[q]
                    m += 1
            nb = m
            m = 0
            for q in range(nt):
                if not (x > TT[q]):
                    TT[m] = TT[q]
                    m += 1
            nt = m
        if nb > 0:
            s, cnt = 0.0, 0
            for q in range(max(nb - k, 0), nb):
                s += BB[q]
                cnt += 1
            lb = s / cnt
        if nt > 0:
            s, cnt = 0.0, 0
            for q in range(max(nt - k, 0), nt):
                s += TT[q]
                cnt += 1
            lt = s / cnt
        ub[i], ut[i] = lb, lt
    return ub, ut


@njit(cache=True)
def _os_flip(c, bull, bear):
    n = len(c)
    os = np.zeros(n, np.int64)
    s = 0
    for i in range(n):
        x = c[i]
        if x == x:
            if s <= 0 and bear[i] == bear[i] and x > bear[i]:
                s = 1
            elif s >= 0 and bull[i] == bull[i] and x < bull[i]:
                s = -1
        os[i] = s
    return os


@lux("L0513")
def l0513(ctx, p):
    """FVG Trailing Stop (LuxAlgo): the bottoms of the last `k` unmitigated bullish fair value gaps (page gives no
    default: 3; a gap is mitigated by a close below its bottom) are averaged, as are the tops of the last k unmitigated
    bearish gaps, each smoothed by an SMA(`smooth`) (page gives no default: 9). The trend turns up on a close above the
    smoothed bearish average and down on a close below the smoothed bullish average; the turn up -> CE, the turn down ->
    PE (reset on cross off). Index exit: the opposite turn."""
    B = ctx.bars(p["tf"])
    ub, ut = _fvg_avgs(B.fh, B.fl, B.fc, p["k"])
    sb, st = I.sma(ub, p["smooth"]), I.sma(ut, p["smooth"])
    os = _os_flip(B.fc, sb, st)
    g = _g(B, os)
    L = (g > 0) & (B.prev(g) <= 0)
    S = (g < 0) & (B.prev(g) >= 0)
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(S, L), B=B)


# ================================================================================================ order / breaker blocks
@njit(cache=True)
def _obbb(o, h, l, c, ph, phb, K):
    """Bull blocks on the plain series: a close above the last unbroken swing high marks the lowest-low candle between
    that swing and the break as a bullish order block. A later bar trading into a live block (low at or under its top) and
    closing above it -> +1 (once per block). A close below a block's bottom turns it into a breaker; a later bar trading
    up into the breaker (high at or above its bottom) and closing below it -> -1 (once); a close above the breaker's top
    retires it."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    ob = np.full((K, 4), np.nan)     # bot, top, formed bar, signalled (0/1)
    br = np.full((K, 3), np.nan)     # breaker: bot, top, formed bar
    po, pb = 0, 0
    top, topb, used = np.nan, -1, True
    for i in range(n):
        if ph[i] == ph[i]:
            top, topb, used = ph[i], phb[i], False
        x = c[i]
        if not (x == x):
            continue
        for z in range(K):
            if br[z, 0] == br[z, 0] and br[z, 2] < i:
                if x > br[z, 1]:
                    br[z, 0] = np.nan
                elif h[i] >= br[z, 0] and x < br[z, 0] and ev[i] == 0:
                    ev[i], st[i] = -1, br[z, 1]
                    br[z, 0] = np.nan
        for z in range(K):
            if ob[z, 0] == ob[z, 0] and ob[z, 2] < i:
                if x < ob[z, 0]:
                    br[pb, 0], br[pb, 1], br[pb, 2] = ob[z, 0], ob[z, 1], i
                    pb = (pb + 1) % K
                    ob[z, 0] = np.nan
                elif ob[z, 3] == 0 and l[i] <= ob[z, 1] and x > ob[z, 1] and ev[i] == 0:
                    ev[i], st[i] = 1, ob[z, 0]
                    ob[z, 3] = 1
        if not used and x > top:
            k = topb + 1 if topb + 1 < i else i
            for q in range(topb + 1, i + 1):
                if l[q] < l[k]:
                    k = q
            ob[po, 0], ob[po, 1], ob[po, 2], ob[po, 3] = l[k], h[k], i, 0
            po = (po + 1) % K
            used = True
    return ev, st


@lux("L0467")
def l0467(ctx, p):
    """Order Blocks & Breaker Blocks (LuxAlgo): swing highs of `swing` bars each side (page gives no default: 10); a close
    above the last unbroken swing high makes the lowest-low candle since that swing a bullish order block (full range).
    A later bar dipping into a live block and closing above it -> CE (the block holds, once per block). A close below a
    block flips it into a breaker; a later bar rising into the breaker and closing below it -> PE (sold on the retest, once).
    The same mirrored (bearish blocks from swing lows: retest -> PE, their breakers -> CE). Up to 5 live blocks per list.
    Index stop: a close beyond the zone's far side."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, _, _ = _piv(h, l, p["swing"], p["swing"])
        ev, st = _obbb(o, h, l, c, ph, phb, 5)
        out.append((ev * s, st * s))
    (e1, s1), (e2, s2) = out
    ev = np.where(e1 != 0, e1, e2)
    st = np.where(e1 != 0, s1, s2)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st))
    return I.exits(ctx, e, stop=e["st"])


@njit(cache=True)
def _breaker(o, h, l, c, ph, phb, pl, plb, win, need_fvg):
    """Bull breaker: a swing high H, then a lower low (the newest swing low under the one before it, after H), then a
    close above H (market structure shift). The breaker = the last bullish candle from H up to the lower low (H's own
    candle if none). Unicorn (need_fvg): a bullish FVG printed after the lower low must overlap it. Within win bars:
    a close under the breaker's middle voids it; otherwise the first bar whose low comes into it -> signal (unicorn: also
    closing above its top)."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    zbo = np.full(n, np.nan)
    zmi = np.full(n, np.nan)
    H, Hb, Hused = np.nan, -1, True
    L1, L1b, L0 = np.nan, -1, np.nan
    act, zt, zb, zm, st = False, 0.0, 0.0, 0.0, -1
    for i in range(n):
        if ph[i] == ph[i]:
            H, Hb, Hused = ph[i], phb[i], False
        if pl[i] == pl[i]:
            L0 = L1
            L1, L1b = pl[i], plb[i]
        x = c[i]
        if not (x == x):
            continue
        if act and i > st:
            if i - st > win or x < zm:
                act = False
            elif l[i] <= zt and (need_fvg == 0 or x > zt):
                sig[i] = True
                zbo[i], zmi[i] = zb, zm
                act = False
        if not Hused and x > H:
            Hused = True
            if L1 == L1 and L0 == L0 and L1 < L0 and L1b > Hb:
                k = Hb
                for q in range(Hb, L1b):
                    if c[q] > o[q]:
                        k = q
                t, b = h[k], l[k]
                ok = True
                if need_fvg == 1:
                    ok = False
                    for m in range(L1b + 2, i + 1):
                        if l[m] > h[m - 2] and min(l[m], t) > max(h[m - 2], b):
                            ok = True
                if ok:
                    act, zt, zb, zm, st = True, t, b, (t + b) / 2.0, i
    return sig, zbo, zmi


def _breaker_run(ctx, p, need_fvg, stop_key):
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, pl, plb = _piv(h, l, p["swing"], p["swing"])
        sig, zb, zm = _breaker(o, h, l, c, ph, phb, pl, plb, 20, need_fvg)
        out.append((sig, s * zb, s * zm))
    (L, bL, mL), (S, bS, mS) = out
    e = _ev(B, L, S, extra=dict(bl=bL, bs=bS, ml=mL, ms=mS))
    return _stop_exit(ctx, e, stop=stop_key)


@lux("L0484")
def l0484(ctx, p):
    """Breaker Blocks with Signals (LuxAlgo): swings of `swing` bars each side (page gives no default: 5). After a swing
    high and a lower low, a close above that swing high is the market structure shift; the last bullish candle of the
    decline from the swing high to the lower low becomes the +BB breaker. Within 20 bars (the page's freshness), the
    first bar whose low comes back into the breaker -> CE, unless a close below the breaker's 50% line voided it first
    ('stop at first break of center line' on). Mirror (-BB) -> PE. Index stop: a close beyond the breaker's 50% line."""
    return _breaker_run(ctx, p, 0, ("ml", "ms"))


@lux("L0490")
def l0490(ctx, p):
    """ICT Unicorn Model (LuxAlgo): the L0484 breaker (swings of `swing` bars; page gives no default: 10): a lower low then
    a higher high (the close above the swing high), the breaker being the decline's last bullish candle, AND a bullish
    fair value gap printed in the rally from the lower low overlapping the breaker. Confirmed when, within 20 bars, price
    re-tests the breaker (a bar's low into it) and closes back above its top -> CE; mirror -> PE. A close below the
    breaker's middle voids it. Index stop: a close below the breaker's bottom (the page's stop area)."""
    return _breaker_run(ctx, p, 1, ("bl", "bs"))


@njit(cache=True)
def _mitig(o, h, l, c, a, ph, phb, pl, plb, body, maxret, rr):
    """Bear mitigation block on the plain series: swing high H1, then a lower swing high H2 (failed swing), then a close
    below the swing low between them (or the last swing low) on a body >= body ATR. The block = the bullish candles (up
    to 3) leading into H2. First return within maxret bars (high into the block) -> -1, stop the block's top, target rr x
    risk from the near edge."""
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    tg = np.full(n, np.nan)
    H1, H2, H2b = np.nan, np.nan, -1
    Lw, Lused = np.nan, True
    act, zt, zb, s0 = False, 0.0, 0.0, -1
    for i in range(n):
        if ph[i] == ph[i]:
            H1, H2, H2b = H2, ph[i], phb[i]
        if pl[i] == pl[i]:
            Lw, Lused = pl[i], False
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if act and i > s0:
            if i - s0 > maxret or x > zt:
                act = False
            elif h[i] >= zb:
                ev[i], st[i], tg[i] = -1, zt, zb - rr * (zt - zb)
                act = False
        if not Lused and x < Lw:
            Lused = True
            if H1 == H1 and H2 < H1 and (o[i] - x) >= body * a[i]:
                t, b, k, m = -1e18, 1e18, H2b, 0
                while k >= 0 and m < 3 and c[k] > o[k]:
                    t = max(t, h[k])
                    b = min(b, l[k])
                    k -= 1
                    m += 1
                if m == 0:
                    t, b = h[H2b], min(o[H2b], c[H2b])
                if t > b:
                    act, zt, zb, s0 = True, t, b, i
    return ev, st, tg


@lux("L0525")
def l0525(ctx, p):
    """Mitigation Blocks (LuxAlgo): swings of `swing` bars each side (page gives no default: 5). A swing high, then a lower
    swing high (the failed swing), then a close below the last swing low on a bearish body of at least 0.5 ATR14 (break
    displacement; page gives no default) marks the block: the up to 3 consecutive bullish candles leading into the failed
    swing (full range). The first return within 30 bars (a high back into the block) -> PE at its near edge; the
    bullish mirror (higher low, close above the last swing high) -> CE. A close beyond the block's far side before the
    return voids it. Index stop: the block's far side; index target 2R from the near edge (the page's 2R)."""
    B = ctx.bars(p["tf"])
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, -s)               # the engine is written for the bear side: s = 1 runs it mirrored (CE)
        ph, phb, pl, plb = _piv(h, l, p["swing"], p["swing"])
        ev, st, tg = _mitig(o, h, l, c, a, ph, phb, pl, plb, 0.5, 30, 2.0)
        out.append((ev != 0, -s * st, -s * tg))
    (L, sL, tL), (S, sS, tS) = out
    e = _ev(B, L, S, extra=dict(sl=sL, ss=sS, tl=tL, ts=tS))
    return _stop_exit(ctx, e, stop=("sl", "ss"), tgt=("tl", "ts"))


@njit(cache=True)
def _rejblock(o, h, l, c, a, pl, plb, wpct, watr):
    """Bull rejection block: a confirmed swing low whose lower wick is >= wpct of its range and >= watr ATR; zone = the
    candle's low to its body bottom. Armed once a later bar's low is above the zone; the first later bar trading back into
    it (low at or under its top) -> signal unless it closes below the swing low (invalidated)."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    zl = np.full(n, np.nan)
    act, armed, zt, zb, p0 = False, False, 0.0, 0.0, -1
    for i in range(n):
        if pl[i] == pl[i]:
            p = plb[i]
            rng = h[p] - l[p]
            bb = min(o[p], c[p])
            wk = bb - l[p]
            if rng > 0 and a[p] == a[p] and wk >= wpct * rng and wk >= watr * a[p]:
                act, armed, zt, zb, p0 = True, False, bb, l[p], p
                for q in range(p + 1, i + 1):
                    if l[q] > zt:
                        armed = True
                continue
        x = c[i]
        if not act or not (x == x):
            continue
        if not armed:
            if l[i] > zt:
                armed = True
            elif x < zb:
                act = False
            continue
        if l[i] <= zt:
            if x >= zb:
                sig[i] = True
                zl[i] = zb
            act = False
    return sig, zl


@lux("L0496")
def l0496(ctx, p):
    """Rejection Block (LuxAlgo): confirmed swings of `swing` bars each side (page default 10) whose rejecting wick takes at
    least 50% of the candle's range and measures at least 0.5 x ATR14 (page defaults); the bullish zone runs from the swing
    low's candle low to its body bottom. The zone arms once a bar's low is above it; the first return into it (a bar's low
    at or under the zone top) -> CE, unless that bar closes below the swing low (a body close beyond the extreme
    invalidates). Swing highs mirrored -> PE. Index stop: a close beyond the wick's extreme."""
    B = ctx.bars(p["tf"])
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        _, _, pl, plb = _piv(h, l, p["swing"], p["swing"])
        sig, zl = _rejblock(o, h, l, c, a, pl, plb, 0.5, 0.5)
        out.append((sig, s * zl))
    e = _ev(B, out[0][0], out[1][0], extra=dict(zl=out[0][1], zs=out[1][1]))
    return _stop_exit(ctx, e, stop=("zl", "zs"))


# ================================================================================================ liquidity sweeps
@njit(cache=True)
def _wick_sweep(h, c, ph):
    """Bear on the plain series: a bar whose high runs above the last confirmed swing high and closes back under it (the
    level is then spent)."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    lv, used = np.nan, True
    for i in range(n):
        if ph[i] == ph[i]:
            lv, used = ph[i], False
        x = c[i]
        if used or not (x == x):
            continue
        if h[i] > lv:
            used = True
            if x < lv:
                sig[i] = True
    return sig


@lux("L0459")
def l0459(ctx, p):
    """Liquidity Sweeps (LuxAlgo; options 'Only Wicks', the page's first choice): swings of `swing` bars each side (page
    gives no default: 5). A tf bar whose high runs above the last confirmed swing high and closes back below it -> PE
    (stop raid, fade from the sweep area); a low under the last swing low closing back above it -> CE. A close through
    the level spends it without a signal. Index stop: a close beyond the sweeping bar's wick (the sweep area's far side)."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, _, _, _ = _piv(h, l, p["swing"], p["swing"])
        out.append(_wick_sweep(h, c, ph))
    S, L = out
    e = _ev(B, L, S, extra=dict(wl=B.fl, wh=B.fh))
    return _stop_exit(ctx, e, stop=("wl", "wh"))


@njit(cache=True)
def _trap(o, h, l, c, lb, w2, w3):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ex = np.full(n, np.nan)
    state, lvl, s1, ext, trig, r = 0, 0.0, -1, 0.0, 0.0, -1
    for i in range(lb, n):
        x = c[i]
        if not (x == x):
            continue
        if state == 2:
            ext = min(ext, l[i])
            if x > trig:
                sig[i] = True
                ex[i] = ext
                state = 0
                continue
            if i - r >= w3:
                state = 0
        if state == 1:
            ext = min(ext, l[i])
            if x > lvl:
                state, trig, r = 2, h[i], i
            elif i - s1 >= w2:
                state = 0
            continue
        if state == 0:
            m = 1e18
            for q in range(i - lb, i):
                m = min(m, l[q])
            if l[i] < m:
                state, lvl, s1, ext = 1, m, i, l[i]
                if x > lvl:
                    state, trig, r = 2, h[i], i
    return sig, ex


@lux("L0477")
def l0477(ctx, p):
    """3-Step Institutional Trap (LuxAlgo): step 1, a tf bar trades below the lowest low of the previous `lb` bars (page
    gives no default lookback: 20); step 2, a close back above that low within 5 bars (max bars for rejection; the sweep
    bar itself may close back) sets the trigger at that bar's high; step 3, a close above the trigger within 10 bars (max
    bars for shift) -> CE. Mirror -> PE. Index stop: the trap's extreme (the lowest low since step 1)."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        sig, ex = _trap(o, h, l, c, p["lb"], 5, 10)
        out.append((sig, s * ex))
    e = _ev(B, out[0][0], out[1][0], extra=dict(xl=out[0][1], xs=out[1][1]))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


@njit(cache=True)
def _rubber(o, h, l, c, a, tlb, tk, clen, rk, maxdur):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    sx = np.full(n, np.nan)
    act, swept, top, bot, j0, ext = False, False, 0.0, 0.0, -1, 0.0
    for i in range(n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if act:
            if i - j0 > maxdur:
                act = False
            elif not swept:
                if x < bot:
                    act = False
                elif l[i] < bot:
                    swept, ext = True, l[i]
                elif x > top:
                    act = False
                continue
            else:
                ext = min(ext, l[i])
                if x > top:
                    sig[i] = True
                    sx[i] = ext
                    act = False
                elif x < bot and l[i] < ext:
                    act = False
                continue
        s0 = i - clen + 1
        if s0 - tlb < 0:
            continue
        T, Bm = -1e18, 1e18
        for q in range(s0, i + 1):
            T = max(T, h[q])
            Bm = min(Bm, l[q])
        if T - Bm <= rk * a[i] and c[s0] - c[s0 - tlb] >= tk * a[i]:
            act, swept, top, bot, j0 = True, False, T, Bm, i
    return sig, sx


@lux("L0470")
def l0470(ctx, p):
    """Rubber Band Liquidity Signals (LuxAlgo): a trend leg (the close `tlb` bars before the range start to the range start
    rose at least 2.0 ATR14; page gives no defaults: tlb 20, 2.0) followed by a consolidation of `clen` tf bars (10) no
    taller than 2.5 ATR14 opens a bullish box (kept up to 30 bars). A bar poking below the box and closing back inside is
    the sweep (a close below the box voids it; a breakout before any sweep ends it); after the sweep, a close above the
    box top is the 'B' continuation -> CE. Mirror after a downtrend -> PE. Index stop: the sweep's low (high)."""
    B = ctx.bars(p["tf"])
    a = _atr(B)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        sig, sx = _rubber(o, h, l, c, a, p["tlb"], 2.0, p["clen"], 2.5, 30)
        out.append((sig, s * sx))
    e = _ev(B, out[0][0], out[1][0], extra=dict(xl=out[0][1], xs=out[1][1]))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


@njit(cache=True)
def _fvg_sweep_cisd(o, h, l, c, gt, gb, lb, win):
    """Bull: the bar trades inside the HTF bullish gap (gt / gb as of the last completed HTF bar) and its low sweeps the
    lowest low of the previous lb bars (the sweep candle); within win bars a close above the sweep candle's high (CISD)
    with a bullish local FVG printed since the sweep -> signal; the sweep extreme is returned."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ex = np.full(n, np.nan)
    act, sh, s0, ext, fvg = False, 0.0, -1, 0.0, False
    for i in range(lb, n):
        x = c[i]
        if not (x == x):
            continue
        m = 1e18
        for q in range(i - lb, i):
            m = min(m, l[q])
        if gt[i] == gt[i] and l[i] <= gt[i] and h[i] >= gb[i] and l[i] < m:
            act, sh, s0, ext, fvg = True, h[i], i, l[i], False
            continue
        if not act:
            continue
        if i - s0 > win:
            act = False
            continue
        ext = min(ext, l[i])
        if i >= s0 + 2 and l[i] > h[i - 2]:
            fvg = True
        if x > sh and fvg:
            sig[i] = True
            ex[i] = ext
            act = False
    return sig, ex


@njit(cache=True)
def _htf_gap(h, l, c, a, k, maxext):
    """The latest live bullish FVG on the HTF series (>= k ATR; retired by a close below its bottom or after maxext
    bars), as of each HTF bar."""
    n = len(c)
    gt = np.full(n, np.nan)
    gb = np.full(n, np.nan)
    t, b, s = np.nan, np.nan, -1
    for i in range(2, n):
        if l[i] > h[i - 2] and (not (a[i] == a[i]) or l[i] - h[i - 2] >= k * a[i]):
            t, b, s = l[i], h[i - 2], i
        if t == t and (c[i] < b or i - s > maxext):
            t, b = np.nan, np.nan
        gt[i], gb[i] = t, b
    return gt, gb


@lux("L0454")
def l0454(ctx, p):
    """FVG + Liquidity Sweep + CISD (LuxAlgo, the PAC method): anchor gaps on an HTF of 3 x tf minutes (15 on 5-minute
    bars, the page's example; volatility threshold 0; live up to 50 HTF bars, retired by a close through). On tf bars,
    a bar inside the latest live bullish HTF gap that sweeps the lowest low of the previous 10 bars (liquidity lookback;
    page gives no default) is the sweep candle; within 10 bars a close above the sweep candle's high (the change in
    state of delivery) once a bullish local FVG has printed since the sweep -> CE (triangle up). Mirror in a bearish HTF
    gap -> PE. Index stop: the sweep's extreme."""
    B = ctx.bars(p["tf"])
    HB = ctx.bars(3 * p["tf"])
    done, _ = _htf_ids(B, HB)
    ha = I.atr(HB.fh, HB.fl, HB.fc, 14)
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        Ho, Hh, Hl, Hc = _ser(HB, s)
        gt, gb = _htf_gap(Hh, Hl, Hc, ha, 0.0, 50)
        sig, ex = _fvg_sweep_cisd(o, h, l, c, _take(gt, done), _take(gb, done), 10, 10)
        out.append((sig, s * ex))
    e = _ev(B, out[0][0], out[1][0], extra=dict(xl=out[0][1], xs=out[1][1]))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


@njit(cache=True)
def _choch_sweep(o, h, l, c, ph, phb, pl, plb, win):
    """Bull: after a bullish CHoCH (close above the last swing high while structure was bearish), the swing low that was
    in place (the shift's origin) is watched; within win bars a low under it (the sweep) and then a close back above it
    -> signal (returns the sweep extreme)."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ex = np.full(n, np.nan)
    top, tused, btm, bused = np.nan, True, np.nan, True
    os = 0
    act, lv, s0, sw, ext = False, 0.0, -1, False, 0.0
    for i in range(n):
        if ph[i] == ph[i]:
            top, tused = ph[i], False
        if pl[i] == pl[i]:
            btm, bused = pl[i], False
        x = c[i]
        if not (x == x):
            continue
        if act and i > s0:
            if i - s0 > win:
                act = False
            elif not sw:
                if l[i] < lv:
                    sw, ext = True, l[i]
                    if x > lv:
                        sig[i] = True
                        ex[i] = ext
                        act = False
            else:
                ext = min(ext, l[i])
                if x > lv:
                    sig[i] = True
                    ex[i] = ext
                    act = False
        if not tused and x > top:
            if os == -1 and btm == btm:
                act, lv, s0, sw = True, btm, i, False
            os = 1
            tused = True
        elif not bused and x < btm:
            os = -1
            bused = True
            act = False
    return sig, ex


@lux("L0522")
def l0522(ctx, p):
    """CHoCH Sweep (LuxAlgo): structure swings of `swing` bars each side (page gives no default: 5). A bullish change of
    character (a close above the last swing high while structure was bearish) arms the swing low in place at that moment
    (the swing that initiated the shift); within `win` bars (setup expiry; page gives no default: 20) price sweeps under
    that low and a close comes back above it, inside the CHoCH range -> CE; a bearish break of structure first cancels.
    Mirror -> PE. Index stop: the sweep wick (exit mode 'beyond the sweep wick', buffer 0)."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, pl, plb = _piv(h, l, p["swing"], p["swing"])
        sig, ex = _choch_sweep(o, h, l, c, ph, phb, pl, plb, p["win"])
        out.append((sig, s * ex))
    e = _ev(B, out[0][0], out[1][0], extra=dict(xl=out[0][1], xs=out[1][1]))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


@njit(cache=True)
def _pd_range(o, h, l, c, ph, phb, pl, plb):
    """Bull dealing range: each bullish break of structure (BOS or CHoCH) anchors a range from the last confirmed swing
    low to the high (extending with new highs); the first later bar trading at or under its equilibrium (50%) -> signal,
    once per range. A bearish break ends it; a close below the range low ends it."""
    n = len(c)
    sig = np.zeros(n, np.bool_)
    rl = np.full(n, np.nan)
    top, tused, btm, bused = np.nan, True, np.nan, True
    act, lo, hi, s0 = False, 0.0, 0.0, -1
    for i in range(n):
        if ph[i] == ph[i]:
            top, tused = ph[i], False
        if pl[i] == pl[i]:
            btm, bused = pl[i], False
        x = c[i]
        if not (x == x):
            continue
        if act and i > s0:
            if x < lo:
                act = False
            elif l[i] <= (hi + lo) / 2.0:
                sig[i] = True
                rl[i] = lo
                act = False
            else:
                hi = max(hi, h[i])
        if not tused and x > top:
            tused = True
            if btm == btm and btm < h[i]:
                act, lo, hi, s0 = True, btm, h[i], i
        elif not bused and x < btm:
            bused = True
            act = False
    return sig, rl


@lux("L0527")
def l0527(ctx, p):
    """Premium & Discount Dealing Range (LuxAlgo): swings of `swing` bars each side (page gives no default: 5); break
    confirmation by close. Each bullish break of structure re-anchors a bullish dealing range from the last confirmed
    swing low to the leg's high (ratcheting up with new highs); the first trade into discount (a bar's low at or under
    the 50% equilibrium) is the page's zone-entry mark -> CE, once per range. A bearish break flips the range (bearish
    ranges mirrored: first trade into premium -> PE). Index stop: a close below the range low (above the range high)."""
    B = ctx.bars(p["tf"])
    out = []
    for s in (1, -1):
        o, h, l, c = _ser(B, s)
        ph, phb, pl, plb = _piv(h, l, p["swing"], p["swing"])
        sig, rl = _pd_range(o, h, l, c, ph, phb, pl, plb)
        out.append((sig, s * rl))
    e = _ev(B, out[0][0], out[1][0], extra=dict(xl=out[0][1], xs=out[1][1]))
    return _stop_exit(ctx, e, stop=("xl", "xs"))


# ================================================================================================ Wyckoff ranges
@lux("L0530")
def l0530(ctx, p):
    """Cause & Effect (LuxAlgo, Wyckoff): the cause = the `dur` tf bars before this one (page default minimum cause duration
    20) whose whole range is at most 3.5 x ATR(200) (page defaults, the ATR as of the previous bar); a close above that
    range's high, newly -> CE (markup), below its low -> PE (markdown). The page's projected objective (the chart's own
    effect / cause ratios) is not used. Index stop: a close back across the range's other side (the dashboard's stop
    across the range)."""
    B = ctx.bars(p["tf"])
    n = p["dur"]
    T = I.shift(I.rmax(B.fh, n))
    Bm = I.shift(I.rmin(B.fl, n))
    a = I.shift(_atr(B, 200))
    ok = (T - Bm) <= 3.5 * a
    L = I.turn_on(_gb(B, ok & (B.fc > T)), B)
    S = I.turn_on(_gb(B, ok & (B.fc < Bm)), B)
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], extra=dict(rt=_g(B, T), rb=_g(B, Bm)))
    return _stop_exit(ctx, e, stop=("rb", "rt"))


@njit(cache=True)
def _tr_pos(h, l, c, a, flen, mh, hold, sub):
    n = len(c)
    ev = np.zeros(n, np.int64)
    st = np.full(n, np.nan)
    act, top, bot, beyond_up, beyond_dn = False, 0.0, 0.0, 0, 0
    for i in range(n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if act:
            beyond_up = beyond_up + 1 if x > top else 0
            beyond_dn = beyond_dn + 1 if x < bot else 0
            if beyond_up >= hold or beyond_dn >= hold:
                act = False
            else:
                hgt = top - bot
                lo3, hi3 = bot + hgt / sub, top - hgt / sub
                px = c[i - 1]
                if x <= lo3 and px > lo3 and x >= bot:
                    ev[i], st[i] = 1, bot
                elif x >= hi3 and px < hi3 and x <= top:
                    ev[i], st[i] = -1, top
                continue
        if i < flen:
            continue
        T, Bm = -1e18, 1e18
        for q in range(i - flen + 1, i + 1):
            T = max(T, h[q])
            Bm = min(Bm, l[q])
        if T - Bm <= mh * a[i]:
            act, top, bot, beyond_up, beyond_dn = True, T, Bm, 0, 0
    return ev, st


@lux("L0531")
def l0531(ctx, p):
    """Trading-range Position (LuxAlgo, Wyckoff): a range is confirmed when the last `flen` tf bars (page default
    formation length 20) span at most 3 x ATR(200) (page defaults); it is split into thirds (default subdivision). While
    it lives, a close entering the lower third from above (and still inside the range) -> CE (buy territory), a close
    entering the upper third -> PE (sell territory). Two consecutive closes beyond an edge resolve the range (page default
    breakout confirmation 2); a new range can form after that. Edge resets are not modelled. Index stop: a close beyond
    the range's near edge (the range low for CE)."""
    B = ctx.bars(p["tf"])
    ev, st = _tr_pos(B.fh, B.fl, B.fc, _atr(B, 200), p["flen"], 3.0, 2, 3.0)
    e = _ev(B, ev > 0, ev < 0, extra=dict(st=st))
    return I.exits(ctx, e, stop=e["st"])


@njit(cache=True)
def _spring(o, h, l, c, a, pl, plb, zw, mindur, maxbelow):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ex = np.full(n, np.nan)
    v1, b1, v2, b2 = np.nan, -1, np.nan, -1
    sup, sb, armed, probe, p0, ext = np.nan, -1, False, False, -1, 0.0
    for i in range(n):
        if pl[i] == pl[i]:
            v2, b2 = v1, b1
            v1, b1 = pl[i], plb[i]
            if v2 == v2 and a[i] == a[i] and abs(v1 - v2) <= zw * a[i] and not probe:
                sup, sb, armed = min(v1, v2), b2, True
        x = c[i]
        if not armed or not (x == x):
            continue
        if probe:
            ext = min(ext, l[i])
            if x > sup:
                sig[i] = True
                ex[i] = ext
                armed, probe = False, False
            elif i - p0 >= maxbelow:
                armed, probe = False, False
            continue
        if l[i] < sup and i - sb >= mindur:
            probe, p0, ext = True, i, l[i]
            if x > sup:
                sig[i] = True
                ex[i] = ext
                armed, probe = False, False
        elif l[i] < sup:
            armed = False
    return sig, ex


@lux("L0533")
def l0533(ctx, p):
    """Spring (LuxAlgo, Wyckoff; CE only): support = the lower of the last two confirmed swing lows (`swing` = 5 bars each
    side, page default) when they lie within 0.5 x ATR14 of each other (two tests, the page's defaults); established once
    at least 20 bars have passed since the first test (minimum range duration 20). An undercut (a low under support) that
    closes back above it within 5 bars (maximum bars below support) is the spring -> CE; a longer stay below is a
    breakdown (disarmed), and an undercut before 20 bars disarms too. The grading (volume, depth) is not used. Index stop:
    a close below the spring low."""
    B = ctx.bars(p["tf"])
    _, _, pl, plb = _piv(B.fh, B.fl, p["swing"], p["swing"])
    sig, ex = _spring(B.fo, B.fh, B.fl, B.fc, _atr(B), pl, plb, 0.5, 20, 5)
    e = _ev(B, sig, np.zeros_like(sig), extra=dict(xl=ex))
    return I.exits(ctx, e, stop=e["xl"])


@njit(cache=True)
def _utad(o, h, l, c, a, W, alb, ak, fw):
    n = len(c)
    sig = np.zeros(n, np.bool_)
    ex = np.full(n, np.nan)
    act, R, p0, ext = False, 0.0, -1, 0.0
    for i in range(n):
        x = c[i]
        if not (x == x):
            continue
        if act:
            ext = max(ext, h[i])
            if x < R:
                sig[i] = True
                ex[i] = ext
                act = False
            elif i - p0 >= fw:
                act = False
            continue
        s0 = i - W
        if s0 - alb < 0 or not (a[s0] == a[s0]):
            continue
        T, Bm = -1e18, 1e18
        for q in range(s0, i):
            T = max(T, h[q])
            Bm = min(Bm, l[q])
        org = 1e18
        for q in range(s0 - alb, s0):
            org = min(org, l[q])
        if h[i] > T and c[s0] - org >= ak * a[s0] and Bm > org:
            act, R, p0, ext = True, T, i, h[i]
            if x < R:
                sig[i] = True
                ex[i] = ext
                act = False
    return sig, ex


@lux("L0535")
def l0535(ctx, p):
    """Upthrust After Distribution (LuxAlgo, Wyckoff; PE only): after an advance of at least 2.0 x ATR14 over the
    `alb` bars (page default 50, measured from their lowest low to the close where the range starts), a range of `mature`
    tf bars (page default terminal maturity 40) whose low stays above the advance's origin; a bar trading above that
    range's high is the late break, and a close back below the range high within 5 bars (page default failure window,
    the poke bar itself included) is the UTAD -> PE. The breakout-volume test (1.2x) is dropped (no index volume). Index
    stop: a close above the UTAD high."""
    B = ctx.bars(p["tf"])
    sig, ex = _utad(B.fo, B.fh, B.fl, B.fc, _atr(B), p["mature"], p["alb"], 2.0, 5)
    e = _ev(B, np.zeros_like(sig), sig, extra=dict(xs=ex))
    return I.exits(ctx, e, stop=e["xs"])
