"""R229 slice d (PREREG.md): Volume & Order Flow and Market Structure (LuxAlgo Library). Plain-English notes, 14 Dec 2026.

Every rule reads the INDEX (NIFTY / SENSEX) only; up -> CE, down -> PE. Swing points are known only after their
right-hand bars (the confirmation lag), so nothing here repaints. The index has no volume: items whose page reads
volume use the ATM option volume proxy (ctx.atmvol, CE + PE contracts per minute, summed per bar; a missing minute
counts 0) and say so; VWAP lines use the time-weighted (TWAP) proxy. Page settings that the Library page does not
state were fixed by us before any result and are named "fixed by us" in each catalogue row.
"""
from __future__ import annotations

import numpy as np
from numba import njit

import r220ind as I
from r220ind import LAST, N, dec
from r229sig import WIN, lux

NAN = np.nan


# ================================================================================================ shared helpers
def _bars(ctx, p):
    return ctx.bars(int(p["tf"]))


def _grid(B, a):
    return B.grid(np.asarray(a))


def _vol(ctx, B):
    """ATM option volume proxy summed over each bar (flat series); a missing minute counts 0."""
    nd = ctx.nd
    v = np.zeros((nd, N)) if ctx.atmvol is None else np.nan_to_num(np.asarray(ctx.atmvol, float), nan=0.0)
    pad = B.nb * B.tf - N
    v = np.concatenate([v, np.zeros((nd, pad))], 1).reshape(nd, B.nb, B.tf).sum(2)
    return v.reshape(-1)


def _entries(B, L, S, first="all", extra=None, lo=None, hi=None):
    L = np.asarray(L)
    S = np.asarray(S)
    L = B.grid(L) if L.ndim == 1 else L
    S = B.grid(S) if S.ndim == 1 else S
    ex = None if extra is None else {k: (B.grid(v) if np.asarray(v).ndim == 1 else v) for k, v in extra.items()}
    return I.from_bars(B, L, S, lo=WIN[0] if lo is None else lo, hi=WIN[1] if hi is None else hi, first=first, extra=ex)


def _flip(ctx, e, B, xl, xs):
    """Index exit on a later bar flag (xl for CE trades, xs for PE trades), same day."""
    xl = np.asarray(xl, bool)
    xs = np.asarray(xs, bool)
    return I.exits(ctx, e, flip=(B.grid(xl) if xl.ndim == 1 else xl, B.grid(xs) if xs.ndim == 1 else xs), B=B)


def _side(e, a_long, a_short):
    return np.where(e["side"] > 0, a_long, a_short)


def _xup(a, lvl):
    """Flat cross above (a > lvl now, a <= lvl on the previous bar)."""
    a = np.asarray(a, float)
    lvl = np.broadcast_to(np.asarray(lvl, float), a.shape)
    return (a > lvl) & (I.shift(a) <= I.shift(lvl))


def _xdn(a, lvl):
    a = np.asarray(a, float)
    lvl = np.broadcast_to(np.asarray(lvl, float), a.shape)
    return (a < lvl) & (I.shift(a) >= I.shift(lvl))


# ------------------------------------------------------------------------------------------------ swing points
@njit(cache=True)
def _piv(h, l, left, right):
    """Pine-style pivots: a high at bar j above the `left` bars before it and not exceeded by the `right` bars after it;
    known at bar j + right. Returns (value at the confirming bar, pivot bar) for highs and lows, NaN / -1 elsewhere."""
    n = len(h)
    ph = np.full(n, np.nan)
    phb = np.full(n, -1)
    pl = np.full(n, np.nan)
    plb = np.full(n, -1)
    for i in range(left + right, n):
        j = i - right
        x = h[j]
        okh = x == x
        if okh:
            for q in range(j - left, j + right + 1):
                if q == j:
                    continue
                v = h[q]
                if not (v == v) or (q < j and v >= x) or (q > j and v > x):
                    okh = False
                    break
        if okh:
            ph[i] = x
            phb[i] = j
        y = l[j]
        okl = y == y
        if okl:
            for q in range(j - left, j + right + 1):
                if q == j:
                    continue
                v = l[q]
                if not (v == v) or (q < j and v <= y) or (q > j and v < y):
                    okl = False
                    break
        if okl:
            pl[i] = y
            plb[i] = j
    return ph, phb, pl, plb


@njit(cache=True)
def _fractal(h, l, length):
    """LuxAlgo's fractal (Market Structure CHoCH/BOS (Fractal)): p = length // 2; an up fractal is p strictly rising
    highs then p strictly falling highs, the middle high the highest of the `length` bars; known at its last bar."""
    n = len(h)
    p = length // 2
    ph = np.full(n, np.nan)
    phb = np.full(n, -1)
    pl = np.full(n, np.nan)
    plb = np.full(n, -1)
    for i in range(2 * p, n):
        j = i - p
        okh = True
        okl = True
        for q in range(j - p + 1, j + 1):
            if not (h[q] > h[q - 1]):
                okh = False
            if not (l[q] < l[q - 1]):
                okl = False
        for q in range(j + 1, i + 1):
            if not (h[q] < h[q - 1]):
                okh = False
            if not (l[q] > l[q - 1]):
                okl = False
        if okh:
            ph[i] = h[j]
            phb[i] = j
        if okl:
            pl[i] = l[j]
            plb[i] = j
    return ph, phb, pl, plb


@njit(cache=True)
def _legpiv(h, l, size):
    """LuxAlgo SMC swing legs: at bar i, h[i-size] above every high after it -> a bearish leg starts and h[i-size] is a
    swing high (known at i); the low mirror. A swing is recorded only when the leg changes."""
    n = len(h)
    ph = np.full(n, np.nan)
    phb = np.full(n, -1)
    pl = np.full(n, np.nan)
    plb = np.full(n, -1)
    leg = -1
    for i in range(size, n):
        j = i - size
        hh = -1e18
        ll = 1e18
        for q in range(j + 1, i + 1):
            hh = max(hh, h[q])
            ll = min(ll, l[q])
        nl = leg
        if h[j] > hh:
            nl = 0
        elif l[j] < ll:
            nl = 1
        if nl != leg:
            if nl == 0 and leg != -1:
                ph[i] = h[j]
                phb[i] = j
            elif nl == 1 and leg != -1:
                pl[i] = l[j]
                plb[i] = j
            if leg == -1:
                if nl == 0:
                    ph[i] = h[j]
                    phb[i] = j
                else:
                    pl[i] = l[j]
                    plb[i] = j
            leg = nl
    return ph, phb, pl, plb


@njit(cache=True)
def _rank(pv, pvb, hi):
    """The next swing rank up: a swing high whose neighbouring swing highs (same rank) are both lower, known when the
    later neighbour is known (lows mirrored with hi=False)."""
    n = len(pv)
    out = np.full(n, np.nan)
    ob = np.full(n, -1)
    v1, v2 = np.nan, np.nan
    b2 = -1
    for i in range(n):
        x = pv[i]
        if x == x:
            if v1 == v1 and v2 == v2:
                if (hi and v2 > v1 and v2 > x) or ((not hi) and v2 < v1 and v2 < x):
                    out[i] = v2
                    ob[i] = b2
            v1, v2, b2 = v2, x, pvb[i]
    return out, ob


def _ranked(h, l, term):
    """Short-term swings (a high above both neighbours, Williams' rule) and the intermediate / long-term ranks built
    from them (LuxAlgo's no-input swing ranks)."""
    ph, phb, pl, plb = _piv(h, l, 1, 1)
    for _ in range({"short": 0, "intermediate": 1, "long": 2}[term]):
        ph, phb = _rank(ph, phb, True)
        pl, plb = _rank(pl, plb, False)
    return ph, phb, pl, plb


@njit(cache=True)
def _struct(c, l, h, ph, phb, pl, plb):
    """Structure breaks (LuxAlgo): a close crossing above the latest not-yet-broken swing high is bullish - CHoCH if the
    structure was bearish, BOS otherwise; the mirror below the latest swing low. Returns the event (+1 / -1), kind
    (1 CHoCH, 2 BOS), the broken level and the extreme between the swing and the break (lowest low for a bullish
    break, highest high for a bearish one)."""
    n = len(c)
    ev = np.zeros(n)
    kind = np.zeros(n)
    lvl = np.full(n, np.nan)
    ext = np.full(n, np.nan)
    top, bot = np.nan, np.nan
    tb, bb = -1, -1
    tx, bx = True, True
    os_ = 0
    for i in range(n):
        if ph[i] == ph[i]:
            top, tb, tx = ph[i], phb[i], False
        if pl[i] == pl[i]:
            bot, bb, bx = pl[i], plb[i], False
        x = c[i]
        if not (x == x):
            continue
        if (not tx) and x > top:
            ev[i] = 1.0
            kind[i] = 1.0 if os_ == -1 else 2.0
            lvl[i] = top
            m = 1e18
            for q in range(max(tb, i - 3000), i + 1):
                m = min(m, l[q])
            ext[i] = m
            os_ = 1
            tx = True
        elif (not bx) and x < bot:
            ev[i] = -1.0
            kind[i] = 1.0 if os_ == 1 else 2.0
            lvl[i] = bot
            m = -1e18
            for q in range(max(bb, i - 3000), i + 1):
                m = max(m, h[q])
            ext[i] = m
            os_ = -1
            bx = True
    return ev, kind, lvl, ext


def _struct_entries(ctx, B, piv, flip=True, extra=None):
    ph, phb, pl, plb = piv
    ev, kind, lvl, ext = _struct(B.fc, B.fl, B.fh, ph, phb, pl, plb)
    L, S = ev > 0, ev < 0
    ex = dict(lv=lvl, ext=ext, kind=kind)
    if extra:
        ex.update(extra)
    e = _entries(B, L, S, extra=ex)
    if flip:
        e = _flip(ctx, e, B, S, L)
    return e, (ev, kind, lvl, ext)


# ================================================================================================ market structure
@lux("L0398")
def l0398(ctx, p):
    """Market Structure CHoCH/BOS (Fractal), LuxAlgo: on tf-minute bars, fractals of `length` bars (p = length // 2
    strictly rising highs then p strictly falling, the middle the highest; known at the fractal's last bar). A close
    crossing above the latest unbroken up-fractal high is a bullish CHoCH (structure was bearish) or BOS -> CE; below
    the latest down-fractal low -> PE. Both labels are entries. Decisions 09:30-14:30. Index exit: the next opposite
    structure break (bar close)."""
    B = _bars(ctx, p)
    e, _ = _struct_entries(ctx, B, _fractal(B.fh, B.fl, int(p["length"])))
    return e


@lux("L0405")
def l0405(ctx, p):
    """Pure Price Action Structures, LuxAlgo: swings ranked with no inputs - a short-term high is a bar whose high beats
    both neighbours (known one bar later); an intermediate high is a short-term high whose neighbouring short-term highs
    are both lower (known when the next short-term high is known); long-term the same one rank up (lows mirrored).
    At the `term` rank, a close crossing above the latest unbroken swing high (MSS/CHoCH or BOS) -> CE; below the latest
    swing low -> PE. Decisions 09:30-14:30. Index exit: the next opposite break."""
    B = _bars(ctx, p)
    e, _ = _struct_entries(ctx, B, _ranked(B.fh, B.fl, p["term"]))
    return e


@njit(cache=True)
def _validated(c, a, ph, pl):
    """ICT Anchored validation: after a close beyond the latest unbroken swing level, the break is confirmed by a close
    beyond level + ATR (bull) / level - ATR (bear); a close back beyond level -/+ ATR first is a sweep (no signal)."""
    n = len(c)
    ev = np.zeros(n)
    top, bot = np.nan, np.nan
    tx, bx = True, True
    pu, pd = np.nan, np.nan
    for i in range(n):
        if ph[i] == ph[i]:
            top, tx = ph[i], False
        if pl[i] == pl[i]:
            bot, bx = pl[i], False
        x = c[i]
        if not (x == x) or not (a[i] == a[i]):
            continue
        if (not tx) and x > top:
            pu = top
            tx = True
        if (not bx) and x < bot:
            pd = bot
            bx = True
        if pu == pu:
            if x > pu + a[i]:
                ev[i] = 1.0
                pu = np.nan
            elif x < pu - a[i]:
                pu = np.nan
        if pd == pd:
            if x < pd - a[i]:
                ev[i] = -1.0
                pd = np.nan
            elif x > pd + a[i]:
                pd = np.nan
    return ev


@lux("L0415")
def l0415(ctx, p):
    """ICT Anchored Market Structures with Validation, LuxAlgo: swings ranked with no inputs as in L0405 (at the `term`
    rank). A close beyond the latest unbroken swing high starts a break; it is confirmed (CHoCH or BOS) by a later or
    same-bar close above that level + ATR(17) -> CE; a close below level - ATR(17) first is a sweep and is dropped.
    Mirror for lows -> PE. Decisions 09:30-14:30. Index exit: the next opposite confirmed break."""
    B = _bars(ctx, p)
    ph, phb, pl, plb = _ranked(B.fh, B.fl, p["term"])
    a = I.atr(B.fh, B.fl, B.fc, int(p["atr"]))
    ev = _validated(B.fc, a, ph, pl)
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, ev < 0, ev > 0)


@lux("L0386")
def l0386(ctx, p):
    """Smart Money Concepts (SMC), LuxAlgo, swing structure: swing points from LuxAlgo's legs of `size` bars (h[i-size]
    above every later high to bar i starts a bearish leg and makes a swing high, known at i; lows mirrored). A close
    crossing above the latest unbroken swing high (BOS with the trend, CHoCH against it) -> CE; below the latest swing low
    -> PE. Both labels are entries (order blocks, FVGs, EQH/EQL are context only). Decisions 09:30-14:30. Index exit: the
    next opposite swing-structure break."""
    B = _bars(ctx, p)
    e, _ = _struct_entries(ctx, B, _legpiv(B.fh, B.fl, int(p["size"])))
    return e


@lux("L0408")
def l0408(ctx, p):
    """Market Structure Targets Model, LuxAlgo: pivots of `swings` bars each side; an MSS (CHoCH) or MSB (BOS) is a close
    crossing the latest unbroken pivot high (-> CE) or low (-> PE). Index target: the broken level plus `pct` % of the
    distance from the extreme between the pivot and the break (lowest low / highest high) to the level; also the next
    opposite structure break. Decisions 09:30-14:30."""
    B = _bars(ctx, p)
    n = int(p["swings"])
    e, _ = _struct_entries(ctx, B, _piv(B.fh, B.fl, n, n))
    if len(e) == 0:
        return e
    tgt = e["lv"] + np.where(e["side"] > 0, 1, -1) * p["pct"] / 100.0 * np.abs(e["lv"] - e["ext"])
    return I.exits(ctx, e, tgt=tgt)


@lux("L0389")
def l0389(ctx, p):
    """HTF Swing Structure Signals, LuxAlgo: pivots of `piv` bars each side mark BOS / CHoCH (close crossing the latest
    unbroken pivot). After a bullish CHoCH while the close is above the EMA(`ema`) of `htf`-minute closes (the last
    completed HTF bar), the 50% level of the leg from the lowest low since the broken pivot to the breakout bar's high is
    armed; the first later 1-minute low touching it within `maxbars` bars (same day) -> CE. Bearish mirror -> PE. Index
    exit: none of its own."""
    B = _bars(ctx, p)
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, kind, lvl, ext = _struct(B.fc, B.fl, B.fh, ph, phb, pl, plb)
    H = ctx.bars(int(p["htf"]))
    hema = H.to_minutes(I.ema(H.fc, int(p["ema"])))[:, B.end]
    c = B.c
    choch = B.grid(kind) == 1
    L = choch & (B.grid(ev) > 0) & (c > hema)
    S = choch & (B.grid(ev) < 0) & (c < hema)
    mid = (B.grid(ext) + np.where(B.grid(ev) > 0, B.h, B.l)) / 2.0
    return I.breakout_next(ctx, B, L, S, mid, mid, int(p["maxbars"]), lo=WIN[0], hi=WIN[1], mode="touch")


@njit(cache=True)
def _mss_sweep(o, h, l, c, ema, ph, pl, k, use_f):
    """MSS Sweep Fib Retrace state machine (per side): a sweep (wick beyond the latest pivot low, close back above it;
    with the macro filter the close below the EMA) arms; a close below the sweep low disarms; a close above the latest
    pivot high with the last k candles all bullish is the MSS: the 50% of sweep low .. MSS high is returned."""
    n = len(c)
    out = np.zeros(n)
    mid = np.full(n, np.nan)
    plv, phv = np.nan, np.nan
    armL, armS = False, False
    swl, swh = np.nan, np.nan
    for i in range(n):
        if ph[i] == ph[i]:
            phv = ph[i]
        if pl[i] == pl[i]:
            plv = pl[i]
        if not (c[i] == c[i]):
            continue
        if plv == plv and l[i] < plv and c[i] > plv and ((not use_f) or c[i] < ema[i]):
            if not armL or l[i] < swl:
                swl = l[i]
            armL = True
        if phv == phv and h[i] > phv and c[i] < phv and ((not use_f) or c[i] > ema[i]):
            if not armS or h[i] > swh:
                swh = h[i]
            armS = True
        if armL and c[i] < swl:
            armL = False
        if armS and c[i] > swh:
            armS = False
        if armL and phv == phv and c[i] > phv and i >= k - 1:
            ok = True
            for q in range(i - k + 1, i + 1):
                if not (c[q] > o[q]):
                    ok = False
            if ok:
                out[i] = 1.0
                mid[i] = (swl + h[i]) / 2.0
                armL = False
        elif armS and plv == plv and c[i] < plv and i >= k - 1:
            ok = True
            for q in range(i - k + 1, i + 1):
                if not (c[q] < o[q]):
                    ok = False
            if ok:
                out[i] = -1.0
                mid[i] = (swh + l[i]) / 2.0
                armS = False
    return out, mid


@lux("L0390")
def l0390(ctx, p):
    """MSS Sweep Fib Retrace, LuxAlgo: pivots of `piv` bars each side. Bullish: a sweep (a low under the latest pivot low,
    the close back above it; macro filter on: that close under the EMA(`ema`)), then an MSS (a close above the latest
    pivot high with the last `mom` candles all bullish) before any close under the sweep low; entry when a later 1-minute
    low taps the 50% of the sweep low .. MSS bar high, within 20 bars (same day) -> CE. Bearish mirror -> PE. Index exits:
    stop `sl` x ATR(14) and target `tp` x ATR(14) from the 50% level (ATR at the MSS bar)."""
    B = _bars(ctx, p)
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ema = I.ema(B.fc, int(p["ema"]))
    ev, mid = _mss_sweep(B.fo, B.fh, B.fl, B.fc, np.nan_to_num(ema, nan=0.0), ph, pl, int(p["mom"]), True)
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    m = B.grid(mid)
    e = I.breakout_next(ctx, B, B.grid(ev) > 0, B.grid(ev) < 0, m, m, 20, lo=WIN[0], hi=WIN[1], mode="touch",
                        extra=dict(atr=a))
    if len(e) == 0:
        return e
    sgn = e["side"].astype(float)
    return I.exits(ctx, e, stop=e["lvl"] - sgn * p["sl"] * e["atr"], tgt=e["lvl"] + sgn * p["tp"] * e["atr"])


@njit(cache=True)
def _fibzone(o, h, l, c, ph, pl, rr):
    """Market Structure & Fibonacci Zones + RR: a trend flip (close above the latest pivot high while not bullish, or below
    the latest pivot low while not bearish) arms a zone 38.2% - 50% of the leg from the origin (lowest low since the last
    bearish flip / pivot) to the highest high since the flip; entry on a bar that dips into the zone (low at or under the
    38.2% level), closes in the trend direction and at or above the 50% level. Stop: the origin; target rr x risk."""
    n = len(c)
    ev = np.zeros(n)
    stp = np.full(n, np.nan)
    tgt = np.full(n, np.nan)
    trend = 0
    phv, plv = np.nan, np.nan
    org, ext = np.nan, np.nan
    armed = False
    lo_run, hi_run = 1e18, -1e18
    for i in range(n):
        if ph[i] == ph[i]:
            phv = ph[i]
        if pl[i] == pl[i]:
            plv = pl[i]
        x = c[i]
        if not (x == x):
            continue
        lo_run = min(lo_run, l[i])
        hi_run = max(hi_run, h[i])
        if trend != 1 and phv == phv and x > phv:
            trend = 1
            org, ext, armed = lo_run, h[i], True
            lo_run, hi_run = l[i], h[i]
            continue
        if trend != -1 and plv == plv and x < plv:
            trend = -1
            org, ext, armed = hi_run, l[i], True
            lo_run, hi_run = l[i], h[i]
            continue
        if not armed:
            continue
        if trend == 1:
            if x < org:
                armed = False
                continue
            z38 = ext - 0.382 * (ext - org)
            z50 = ext - 0.5 * (ext - org)
            if l[i] <= z38 and x > o[i] and x >= z50:
                ev[i] = 1.0
                stp[i] = org
                tgt[i] = x + rr * (x - org)
                armed = False
            elif h[i] > ext and l[i] > z38:
                ext = h[i]
        else:
            if x > org:
                armed = False
                continue
            z38 = ext + 0.382 * (org - ext)
            z50 = ext + 0.5 * (org - ext)
            if h[i] >= z38 and x < o[i] and x <= z50:
                ev[i] = -1.0
                stp[i] = org
                tgt[i] = x - rr * (org - x)
                armed = False
            elif l[i] < ext and h[i] < z38:
                ext = l[i]
    return ev, stp, tgt


@lux("L0392")
def l0392(ctx, p):
    """Market Structure & Fibonacci Zones + RR, LuxAlgo: pivots of `piv` bars each side (the page's Mid term, fixed by
    us). A BOS flips the trend: a close above the latest pivot high while the trend is not bullish (mirror below the
    pivot low). The leg runs from its origin (the lowest low since the previous flip) to the highest high since the break
    (extended until price first reaches the zone); its 38.2% - 50% retracement is the zone. Entry: a bar whose low reaches
    the 38.2% level and that closes bullish (close > open) at or above the 50% level -> CE; mirror -> PE; once per
    break, voided by a close beyond the origin or the next flip. Index exits: stop at the origin, target `rr` x risk."""
    B = _bars(ctx, p)
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, stp, tgt = _fibzone(B.fo, B.fh, B.fl, B.fc, ph, pl, float(p["rr"]))
    e = _entries(B, ev > 0, ev < 0, extra=dict(stp=stp, tg=tgt))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e["stp"], tgt=e["tg"])


@njit(cache=True)
def _retest(h, l, c, ph, pl, K, P, Nb):
    """Retest & Break: a close above the latest pivot high breaks it; then K retests (a bar whose low reaches the level
    and closes at or above it), each within P bars of the previous event; a close under the level voids it. After the
    K-th retest, a close above the highest high since the break within Nb bars completes the setup (+1). Lows mirror."""
    n = len(c)
    ev = np.zeros(n)
    lvU, lvD = np.nan, np.nan
    stU, stD = 0, 0          # 0 idle, 1 broken (counting retests), 2 waiting for the break
    cntU, cntD = 0, 0
    lastU, lastD = 0, 0
    hiU, loD = -1e18, 1e18
    phv, plv = np.nan, np.nan
    usedH, usedL = True, True
    for i in range(n):
        if ph[i] == ph[i]:
            phv, usedH = ph[i], False
        if pl[i] == pl[i]:
            plv, usedL = pl[i], False
        x = c[i]
        if not (x == x):
            continue
        # ---- bullish
        if stU > 0:
            hiU = max(hiU, h[i]) if stU == 1 else hiU
            if x < lvU:
                stU = 0
            elif stU == 1:
                if l[i] <= lvU:
                    cntU += 1
                    lastU = i
                    if cntU >= K:
                        stU = 2
                elif i - lastU > P:
                    stU = 0
            elif stU == 2:
                if x > hiU:
                    ev[i] = 1.0
                    stU = 0
                elif i - lastU > Nb:
                    stU = 0
        if stU == 0 and (not usedH) and phv == phv and x > phv:
            stU, lvU, cntU, lastU, hiU, usedH = 1, phv, 0, i, h[i], True
        # ---- bearish
        if stD > 0:
            loD = min(loD, l[i]) if stD == 1 else loD
            if x > lvD:
                stD = 0
            elif stD == 1:
                if h[i] >= lvD:
                    cntD += 1
                    lastD = i
                    if cntD >= K:
                        stD = 2
                elif i - lastD > P:
                    stD = 0
            elif stD == 2:
                if x < loD:
                    ev[i] = -1.0
                    stD = 0
                elif i - lastD > Nb:
                    stD = 0
        if stD == 0 and (not usedL) and plv == plv and x < plv:
            stD, lvD, cntD, lastD, loD, usedL = 1, plv, 0, i, l[i], True
    return ev


@lux("L0393")
def l0393(ctx, p):
    """Retest & Break Setup, LuxAlgo: pivots of `length` bars each side. A close above a pivot high breaks it; the level
    must then hold `K` retests (a bar whose low reaches the level and closes at or above it), each within `P` bars of the
    previous event (a close under the level voids it); after the K-th retest, a close above the highest high of the
    retest phase within `Nb` bars completes it -> CE. Pivot-low mirror -> PE. Decisions 09:30-14:30. No index exit."""
    B = _bars(ctx, p)
    n = int(p["length"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev = _retest(B.fh, B.fl, B.fc, ph, pl, int(p["K"]), int(p["P"]), int(p["Nb"]))
    return _entries(B, ev > 0, ev < 0)


@njit(cache=True)
def _last_opp(o, c, frm, to, bull):
    """Index of the last down-close (bull) / up-close (bear) bar in [frm, to], -1 if none."""
    for q in range(to, frm - 1, -1):
        if bull and c[q] < o[q]:
            return q
        if (not bull) and c[q] > o[q]:
            return q
    return -1


@lux("L0394")
def l0394(ctx, p):
    """Market Structure Break & OB Probability Toolkit, LuxAlgo: pivots of `piv` bars each side; an MSB is a close
    crossing the latest unbroken pivot whose bar return is at least `z` standard deviations above (bull) / below (bear)
    the mean of the previous 20 bar returns (momentum Z-score). Its order block is the last down-close bar (bull) between
    the pivot and the break; entry when a later 1-minute low comes back to the block's high within 20 bars (same day)
    -> CE; mirror -> PE. Index stop: a 1-minute close beyond the block's far side."""
    B = _bars(ctx, p)
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, kind, lvl, ext = _struct(B.fc, B.fl, B.fh, ph, phb, pl, plb)
    r = np.diff(B.fc, prepend=np.nan)
    mu = I.shift(I.sma(r, 20))
    sd = I.shift(I.rstd(r, 20))
    with np.errstate(all="ignore"):
        zz = (r - mu) / sd
    obt = np.full(len(r), np.nan)
    obb = np.full(len(r), np.nan)
    pivb = _pivbar(ev, ph, phb, pl, plb)
    for i in np.nonzero(ev != 0)[0]:
        bull = ev[i] > 0
        q = _last_opp(B.fo, B.fc, int(max(pivb[i], 0)), int(i - 1), bull)
        if q >= 0:
            obt[i], obb[i] = B.fh[q], B.fl[q]
    L = (ev > 0) & (zz >= p["z"]) & np.isfinite(obt)
    S = (ev < 0) & (zz <= -p["z"]) & np.isfinite(obt)
    top, bot = B.grid(obt), B.grid(obb)
    e = I.breakout_next(ctx, B, B.grid(L), B.grid(S), top, bot, 20, lo=WIN[0], hi=WIN[1], mode="touch",
                        extra=dict(top=top, bot=bot))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=_side(e, e["bot"], e["top"]))


@njit(cache=True)
def _pivbar(ev, ph, phb, pl, plb):
    """For each structure break, the bar of the pivot it broke (the latest pivot of that side known at the break)."""
    n = len(ev)
    out = np.full(n, -1.0)
    th, tl = -1, -1
    for i in range(n):
        if ph[i] == ph[i]:
            th = phb[i]
        if pl[i] == pl[i]:
            tl = plb[i]
        if ev[i] > 0:
            out[i] = th
        elif ev[i] < 0:
            out[i] = tl
    return out


@njit(cache=True)
def _idm(h, l, c, Ph, Pl, ih, il):
    """Market Structure with Inducements: a close above the latest major swing high while not bullish is a CHoCH (+1);
    then the trailing maximum (highest high since) is the BOS level, which counts only after an inducement - a low
    under the latest minor swing low known after the last structure event; a close above the trailing maximum after
    the inducement is a BOS (+1). Bearish mirror."""
    n = len(c)
    ev = np.zeros(n)
    os_ = 0
    PH, PL = np.nan, np.nan
    mh, ml = np.nan, np.nan
    tmax, tmin = -1e18, 1e18
    idm_lvl = np.nan
    idm_ok = False
    for i in range(n):
        if Ph[i] == Ph[i]:
            PH = Ph[i]
        if Pl[i] == Pl[i]:
            PL = Pl[i]
        newmin = ih[i] == ih[i] or il[i] == il[i]
        if ih[i] == ih[i]:
            mh = ih[i]
        if il[i] == il[i]:
            ml = il[i]
        x = c[i]
        if not (x == x):
            continue
        if os_ != 1 and PH == PH and x > PH:
            ev[i] = 1.0
            os_, tmax, idm_ok, idm_lvl = 1, h[i], False, np.nan
            PH = np.nan
            continue
        if os_ != -1 and PL == PL and x < PL:
            ev[i] = -1.0
            os_, tmin, idm_ok, idm_lvl = -1, l[i], False, np.nan
            PL = np.nan
            continue
        if os_ == 1:
            if newmin and il[i] == il[i] and not idm_ok:
                idm_lvl = il[i]
            if (not idm_ok) and idm_lvl == idm_lvl and l[i] < idm_lvl:
                idm_ok = True
            if idm_ok and x > tmax:
                ev[i] = 1.0
                idm_ok, idm_lvl = False, np.nan
            tmax = max(tmax, h[i])
        elif os_ == -1:
            if newmin and ih[i] == ih[i] and not idm_ok:
                idm_lvl = ih[i]
            if (not idm_ok) and idm_lvl == idm_lvl and h[i] > idm_lvl:
                idm_ok = True
            if idm_ok and x < tmin:
                ev[i] = -1.0
                idm_ok, idm_lvl = False, np.nan
            tmin = min(tmin, l[i])
    return ev


@lux("L0397")
def l0397(ctx, p):
    """Market Structure with Inducements & Sweeps, LuxAlgo: CHoCH from major pivots of `choch` bars each side (a close
    above the latest major pivot high while the structure is not bullish -> CE); BOS from the trailing maximum since the
    CHoCH, counted only after an inducement (IDM: a low under a minor pivot low of `idm` bars each side, known after the
    last structure event) -> CE. Bearish mirror -> PE. Sweeps are context only. Decisions 09:30-14:30. Index exit: the
    next opposite CHoCH or BOS."""
    B = _bars(ctx, p)
    n, m = int(p["choch"]), int(p["idm"])
    Ph, _, Pl, _ = _piv(B.fh, B.fl, n, n)
    ih, _, il, _ = _piv(B.fh, B.fl, m, m)
    ev = _idm(B.fh, B.fl, B.fc, Ph, Pl, ih, il)
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, ev < 0, ev > 0)


@njit(cache=True)
def _range_det(c, ma, a, length):
    """LuxAlgo Range Detector: when none of the last `length` closes is farther than ATR x mult from their SMA, a range
    [ma - atr, ma + atr] is set (merged with the active one when they overlap); the first close above its top (+1) and
    the first close below its bottom (-1) are breaks, each once per range."""
    n = len(c)
    ev = np.zeros(n)
    top, bot = np.nan, np.nan
    upd, dnd = True, True
    for i in range(n):
        x = c[i]
        if not (x == x) or not (a[i] == a[i]) or not (ma[i] == ma[i]) or i < length - 1:
            continue
        cnt = 0
        for q in range(i - length + 1, i + 1):
            if abs(c[q] - ma[i]) > a[i]:
                cnt += 1
        if cnt == 0:
            t, b = ma[i] + a[i], ma[i] - a[i]
            if top == top and t >= bot and b <= top:
                if upd or dnd:
                    top, bot = t, b
                    upd, dnd = False, False
                else:
                    top, bot = max(top, t), min(bot, b)
            else:
                top, bot = t, b
                upd, dnd = False, False
        if top == top:
            if (not upd) and x > top:
                ev[i] = 1.0
                upd = True
            elif (not dnd) and x < bot:
                ev[i] = -1.0
                dnd = True
    return ev


@lux("L0399")
def l0399(ctx, p):
    """Range Detector, LuxAlgo: ATR(`atr_len`) x `mult` is the width; when none of the last `length` closes is farther
    than that from their SMA(`length`), a range SMA +/- width is detected (an overlapping new detection widens the
    active range). The first close above the range top -> CE, the first close below its bottom -> PE (each once per
    range). Decisions 09:30-14:30. Index exit: none of its own."""
    B = _bars(ctx, p)
    n = int(p["length"])
    a = I.atr(B.fh, B.fl, B.fc, int(p["atr_len"])) * p["mult"]
    ma = I.sma(B.fc, n)
    ev = _range_det(B.fc, ma, a, n)
    return _entries(B, ev > 0, ev < 0)


@njit(cache=True)
def _breakers(h, l, c, ph, pl, dur):
    """Market Structure (Breakers): a close above the latest unbroken swing high makes it a bullish breaker (support);
    its first later test (a low at or under it with the close above) -> +1; a close under it retires it (Maximum Breaks
    1), as does `dur` bars without a test. Returns entries and the breaker-broken flags (exit flags)."""
    n = len(c)
    ev = np.zeros(n)
    xl = np.zeros(n)
    xs = np.zeros(n)
    phv, plv = np.nan, np.nan
    hx, lx = True, True
    bU, bD = np.nan, np.nan
    tU, tD = 0, 0
    for i in range(n):
        if ph[i] == ph[i]:
            phv, hx = ph[i], False
        if pl[i] == pl[i]:
            plv, lx = pl[i], False
        x = c[i]
        if not (x == x):
            continue
        if bU == bU:
            if x < bU:
                xl[i] = 1.0
                bU = np.nan
            elif l[i] <= bU and i > tU:
                ev[i] = 1.0
                bU = np.nan
            elif i - tU > dur:
                bU = np.nan
        if bD == bD:
            if x > bD:
                xs[i] = 1.0
                bD = np.nan
            elif h[i] >= bD and i > tD:
                ev[i] = -1.0
                bD = np.nan
            elif i - tD > dur:
                bD = np.nan
        if (not hx) and x > phv:
            bU, tU, hx = phv, i, True
        if (not lx) and x < plv:
            bD, tD, lx = plv, i, True
    return ev, xl, xs


@lux("L0400")
def l0400(ctx, p):
    """Market Structure (Breakers), LuxAlgo: pivots of `swings` bars each side; a close through the latest swing high
    makes that level a bullish breaker. Trade the return: the first later bar whose low comes back to the breaker and
    that closes above it (a support event) -> CE; bearish breaker mirror -> PE. Maximum Breaks 1 (a close through the
    breaker retires it), Maximum Duration `dur` bars. Index exit: a close through the most recent breaker against the
    trade (the page's "breakouts as exits")."""
    B = _bars(ctx, p)
    n = int(p["swings"])
    ph, _, pl, _ = _piv(B.fh, B.fl, n, n)
    ev, xl, xs = _breakers(B.fh, B.fl, B.fc, ph, pl, int(p["dur"]))
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, xl > 0, xs > 0)


@njit(cache=True)
def _sfp(h, l, c, ph, phb, pl, plb):
    """SFP: a wick above the latest unswept swing high with the close back below it (-1); the confirmation level is the
    lowest low between the swing and the SFP bar. Lows mirror (+1, the highest high between). A close beyond the swing
    retires it as a level."""
    n = len(c)
    ev = np.zeros(n)
    conf = np.full(n, np.nan)
    phv, plv = np.nan, np.nan
    pb, lb = -1, -1
    for i in range(n):
        if ph[i] == ph[i]:
            phv, pb = ph[i], phb[i]
        if pl[i] == pl[i]:
            plv, lb = pl[i], plb[i]
        x = c[i]
        if not (x == x):
            continue
        if phv == phv and h[i] > phv:
            if x < phv:
                ev[i] = -1.0
                m = 1e18
                for q in range(max(pb, i - 3000), i + 1):
                    m = min(m, l[q])
                conf[i] = m
            phv = np.nan
        if plv == plv and l[i] < plv:
            if x > plv:
                if ev[i] == 0:
                    ev[i] = 1.0
                    m = -1e18
                    for q in range(max(lb, i - 3000), i + 1):
                        m = max(m, h[q])
                    conf[i] = m
                else:
                    ev[i] = 0.0
            plv = np.nan
    return ev, conf


@lux("L0401")
def l0401(ctx, p):
    """Swing Failure Pattern (SFP), LuxAlgo: pivots of `swings` bars each side. A bar whose high trades above the latest
    swing high but closes back below it is a bearish SFP -> PE (the page's contrarian entry on the SFP itself); the
    low mirror -> CE. Each swing level is used once (a sweep or a close beyond retires it). Intrabar volume validation
    off (needs index volume). Index target: the confirmation level (lowest low between the swing and the SFP for a
    bearish SFP, highest high for a bullish one)."""
    B = _bars(ctx, p)
    n = int(p["swings"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, conf = _sfp(B.fh, B.fl, B.fc, ph, phb, pl, plb)
    e = _entries(B, ev > 0, ev < 0, extra=dict(conf=conf))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, tgt=e["conf"])


@njit(cache=True)
def _onetwothree(c, h, l, ph, phb, pl, plb):
    """1-2-3: on a new swing low P3 (known), P1 = the previous swing low, P2 = the latest swing high between them; a
    bullish candidate needs P3 > P1 and P1 below the swing low before it (a decline). Trigger: a close above P2 (+1);
    invalidation: a low under P1. One candidate per side; bearish mirror. Returns entries and P1 (the stop)."""
    n = len(c)
    ev = np.zeros(n)
    stp = np.full(n, np.nan)
    L0, L1 = np.nan, np.nan
    L1b = -1
    H0, H1 = np.nan, np.nan
    H1b = -1
    lastH, lastHb = np.nan, -1
    lastL, lastLb = np.nan, -1
    trU, ivU = np.nan, np.nan
    trD, ivD = np.nan, np.nan
    for i in range(n):
        if ph[i] == ph[i]:
            v, b = ph[i], phb[i]
            # bearish candidate: P3 = this high, P1 = previous high, P2 = latest low between
            if H1 == H1 and H0 == H0 and v < H1 and H1 > H0 and lastLb > H1b and lastLb < b:
                trD, ivD = lastL, H1
            H0, H1, H1b = H1, v, b
            lastH, lastHb = v, b
        if pl[i] == pl[i]:
            v, b = pl[i], plb[i]
            if L1 == L1 and L0 == L0 and v > L1 and L1 < L0 and lastHb > L1b and lastHb < b:
                trU, ivU = lastH, L1
            L0, L1, L1b = L1, v, b
            lastL, lastLb = v, b
        x = c[i]
        if not (x == x):
            continue
        if trU == trU:
            if l[i] < ivU:
                trU = np.nan
            elif x > trU:
                ev[i] = 1.0
                stp[i] = ivU
                trU = np.nan
        if trD == trD:
            if h[i] > ivD:
                trD = np.nan
            elif x < trD:
                if ev[i] == 0:
                    ev[i] = -1.0
                    stp[i] = ivD
                trD = np.nan
    return ev, stp


@lux("L0402")
def l0402(ctx, p):
    """1-2-3 Reversal, LuxAlgo: pivots of `swing` bars each side. After a decline (point 1 a swing low under the swing low
    before it), point 2 the swing high after it and point 3 a higher swing low: a close above point 2 completes the
    pattern -> CE (break rule Close); a low under point 1 kills the candidate. Bearish mirror after an advance -> PE.
    Index stop: point 1 (a 1-minute close beyond it)."""
    B = _bars(ctx, p)
    n = int(p["swing"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, stp = _onetwothree(B.fc, B.fh, B.fl, ph, phb, pl, plb)
    e = _entries(B, ev > 0, ev < 0, extra=dict(p1=stp))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e["p1"])


@njit(cache=True)
def _measured(c, ph, phb, pl, plb, rmin, rmax):
    """Measured move: on a new swing low C (known), B = the latest swing high before it, A = the latest swing low before
    B; with B > A and (B - C) / (B - A) in [rmin, rmax], entry (+1) at C's confirmation if the close is between C and the
    target C + (B - A). Bearish mirror. Returns entries, stop A and target."""
    n = len(c)
    ev = np.zeros(n)
    stp = np.full(n, np.nan)
    tgt = np.full(n, np.nan)
    Hv, Hb, Hp, Hpb = np.nan, -1, np.nan, -1     # latest swing high and the one before
    Lv, Lb, Lp, Lpb = np.nan, -1, np.nan, -1
    for i in range(n):
        newL = pl[i] == pl[i]
        newH = ph[i] == ph[i]
        if newL:
            Cv, Cb = pl[i], plb[i]
            if Hv == Hv and Hb < Cb:
                # A: latest swing low before B
                Av = Lv if Lb < Hb else Lp
                Ab = Lb if Lb < Hb else Lpb
                if Av == Av and Ab >= 0 and Hv > Av:
                    r = (Hv - Cv) / (Hv - Av)
                    t = Cv + (Hv - Av)
                    if r >= rmin and r <= rmax and c[i] > Cv and c[i] < t:
                        ev[i] = 1.0
                        stp[i] = Av
                        tgt[i] = t
            Lp, Lpb, Lv, Lb = Lv, Lb, Cv, Cb
        if newH:
            Cv, Cb = ph[i], phb[i]
            if Lv == Lv and Lb < Cb:
                Av = Hv if Hb < Lb else Hp
                Ab = Hb if Hb < Lb else Hpb
                if Av == Av and Ab >= 0 and Av > Lv:
                    r = (Cv - Lv) / (Av - Lv)
                    t = Cv - (Av - Lv)
                    if r >= rmin and r <= rmax and c[i] < Cv and c[i] > t and ev[i] == 0:
                        ev[i] = -1.0
                        stp[i] = Av
                        tgt[i] = t
            Hp, Hpb, Hv, Hb = Hv, Hb, Cv, Cb
    return ev, stp, tgt


@lux("L0407")
def l0407(ctx, p):
    """Measured Move, LuxAlgo: pivots of `swing` bars each side. A-B up leg then a correction to swing low C retracing
    33.3% - 66.7% of A-B: when C is confirmed (its right-hand bars done) and the close is still between C and the
    projection, enter -> CE (the page's "entering at C"). Bearish mirror -> PE. Index exits: stop at A (the page's RR
    stop), target C + (B - A) (Points method, multiple 1.0)."""
    B = _bars(ctx, p)
    n = int(p["swing"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev, stp, tgt = _measured(B.fc, ph, phb, pl, plb, p["rmin"] / 100.0, p["rmax"] / 100.0)
    e = _entries(B, ev > 0, ev < 0, extra=dict(stp=stp, tg=tgt))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e["stp"], tgt=e["tg"])


@njit(cache=True)
def _protected(o, h, l, c, ph, pl, maxw):
    """Protected swings (CISD): after a low trades under the latest swing low (a sweep), track the lowest low since; the
    down-close run ending at that low (or just before it) has its first candle's open as the confirmation level; a close
    above it within maxw bars of the sweep -> +1 (PSL). Highs mirror (PSH, -1)."""
    n = len(c)
    ev = np.zeros(n)
    lvl = np.full(n, np.nan)
    phv, plv = np.nan, np.nan
    aL, aH = -1, -1
    mL, mH = -1, -1
    for i in range(n):
        if ph[i] == ph[i]:
            phv = ph[i]
        if pl[i] == pl[i]:
            plv = pl[i]
        x = c[i]
        if not (x == x):
            continue
        if plv == plv and l[i] < plv:
            aL, mL, plv = i, i, np.nan
        if phv == phv and h[i] > phv:
            aH, mH, phv = i, i, np.nan
        if aL >= 0:
            if l[i] < l[mL]:
                mL = i
            q = mL if c[mL] < o[mL] else mL - 1
            k = q
            while k - 1 >= 0 and c[k - 1] < o[k - 1]:
                k -= 1
            if q >= 0 and c[q] < o[q] and i > mL - 1 and x > o[k] and i != mL:
                ev[i] = 1.0
                lvl[i] = o[k]
                aL = -1
            elif i - aL > maxw:
                aL = -1
        if aH >= 0:
            if h[i] > h[mH]:
                mH = i
            q = mH if c[mH] > o[mH] else mH - 1
            k = q
            while k - 1 >= 0 and c[k - 1] > o[k - 1]:
                k -= 1
            if q >= 0 and c[q] > o[q] and x < o[k] and i != mH and ev[i] == 0:
                ev[i] = -1.0
                lvl[i] = o[k]
                aH = -1
            elif i - aH > maxw:
                aH = -1
    return ev, lvl


@lux("L0410")
def l0410(ctx, p):
    """Protected Swings, LuxAlgo: pivots of `sens` bars each side. A sweep (a low under the latest swing low), then a
    bar body closing above the open of the down-close candle run that built the new low (the CISD) within 20 bars ->
    a protected swing low -> CE; the high mirror (PSH) -> PE. FVG mitigations off. Index stop: a 1-minute close back
    beyond the confirmation level (the page's invalidation line)."""
    B = _bars(ctx, p)
    n = int(p["sens"])
    ph, _, pl, _ = _piv(B.fh, B.fl, n, n)
    ev, lv = _protected(B.fo, B.fh, B.fl, B.fc, ph, pl, 20)
    e = _entries(B, ev > 0, ev < 0, extra=dict(cl=lv))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e["cl"])


@njit(cache=True)
def _master(c, ph, pl):
    """Master pattern: on each new swing, if the last two swing highs fall and the last two swing lows rise
    (contraction), the range is [latest swing low, latest swing high]; the first close above its top (+1) and the
    first close below its bottom (-1), each once per contraction."""
    n = len(c)
    ev = np.zeros(n)
    h1, h2, l1, l2 = np.nan, np.nan, np.nan, np.nan
    top, bot = np.nan, np.nan
    ud, dd = True, True
    for i in range(n):
        new = False
        if ph[i] == ph[i]:
            h2, h1 = h1, ph[i]
            new = True
        if pl[i] == pl[i]:
            l2, l1 = l1, pl[i]
            new = True
        if new and h1 == h1 and h2 == h2 and l1 == l1 and l2 == l2 and h1 < h2 and l1 > l2 and h1 > l1:
            top, bot, ud, dd = h1, l1, False, False
        x = c[i]
        if not (x == x) or not (top == top):
            continue
        if (not ud) and x > top:
            ev[i] = 1.0
            ud = True
        elif (not dd) and x < bot:
            ev[i] = -1.0
            dd = True
    return ev


@lux("L0412")
def l0412(ctx, p):
    """Master Pattern, LuxAlgo: swings of `look` bars each side; a contraction is a lower swing high with a higher swing
    low (the last two of each); its range is the latest swing low .. swing high. A close above the range -> bullish
    master pattern -> CE; below -> PE (each side once per contraction; the second side's break is the major pattern).
    Decisions 09:30-14:30. No index exit (liquidity-level targets not coded)."""
    B = _bars(ctx, p)
    n = int(p["look"])
    ph, _, pl, _ = _piv(B.fh, B.fl, n, n)
    ev = _master(B.fc, ph, pl)
    return _entries(B, ev > 0, ev < 0)


@njit(cache=True)
def _falsebreak(h, l, c, ph, pl, win):
    """False breakout: a close above the latest swing high starts a failure watch (the level retired); a close back under
    it within `win` bars -> bull trap (-1), stop = the highest high of the excursion; holding `win` closes beyond is a
    genuine break. Lows mirror (+1)."""
    n = len(c)
    ev = np.zeros(n)
    stp = np.full(n, np.nan)
    phv, plv = np.nan, np.nan
    wU, wD = -1, -1
    lvU, lvD = np.nan, np.nan
    exU, exD = -1e18, 1e18
    for i in range(n):
        if ph[i] == ph[i]:
            phv = ph[i]
        if pl[i] == pl[i]:
            plv = pl[i]
        x = c[i]
        if not (x == x):
            continue
        if wU >= 0:
            exU = max(exU, h[i])
            if x <= lvU:
                ev[i] = -1.0
                stp[i] = exU
                wU = -1
            elif i - wU >= win:
                wU = -1
        if wD >= 0:
            exD = min(exD, l[i])
            if x >= lvD:
                if ev[i] == 0:
                    ev[i] = 1.0
                    stp[i] = exD
                wD = -1
            elif i - wD >= win:
                wD = -1
        if phv == phv and x > phv:
            wU, lvU, exU, phv = i, phv, h[i], np.nan
        if plv == plv and x < plv:
            wD, lvD, exD, plv = i, plv, l[i], np.nan
    return ev, stp


@lux("L0413")
def l0413(ctx, p):
    """False Breakout, LuxAlgo: swing levels from pivots of `swing` bars each side; Break Trigger Close: a close above a
    swing high opens a failure window of `win` bars; a close back at or under the level inside it is a Bull Trap -> PE;
    the low mirror is a Bear Trap -> CE. Heavy re-entry volume filter off (default). Index stop: a 1-minute close
    beyond the false-break extreme (the page's stop)."""
    B = _bars(ctx, p)
    n = int(p["swing"])
    ph, _, pl, _ = _piv(B.fh, B.fl, n, n)
    ev, stp = _falsebreak(B.fh, B.fl, B.fc, ph, pl, int(p["win"]))
    e = _entries(B, ev > 0, ev < 0, extra=dict(stp=stp))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=e["stp"])


@njit(cache=True)
def _dow(c, ph, pl):
    """Dow trend: up when the last two swing highs and lows both rise, down when both fall; in an uptrend a failure swing
    (a lower swing high) then a close under the latest swing low reverses it down; downtrend mirror. Events on every
    change of the trend state."""
    n = len(c)
    ev = np.zeros(n)
    h1, h2, l1, l2 = np.nan, np.nan, np.nan, np.nan
    st = 0
    for i in range(n):
        if ph[i] == ph[i]:
            h2, h1 = h1, ph[i]
        if pl[i] == pl[i]:
            l2, l1 = l1, pl[i]
        x = c[i]
        if not (x == x):
            continue
        ns = st
        if h2 == h2 and l2 == l2:
            if st == 0:
                if h1 > h2 and l1 > l2:
                    ns = 1
                elif h1 < h2 and l1 < l2:
                    ns = -1
            elif st == 1:
                if h1 < h2 and x < l1:
                    ns = -1
            else:
                if l1 > l2 and x > h1:
                    ns = 1
        if ns != st:
            ev[i] = ns
            st = ns
    return ev


@lux("L0418")
def l0418(ctx, p):
    """Dow Theory, LuxAlgo (primary degree): swings of `primary` bars each side on CLOSES (Price Basis Close). The
    primary trend is up when the last two swing highs and lows both rise (down when both fall); a failure swing (a lower
    swing high in an uptrend) followed by a close under the latest swing low is the reversal down (mirror up). Every
    change of the primary trend is an entry in its direction (up -> CE, down -> PE). Index exit: the next trend change."""
    B = _bars(ctx, p)
    n = int(p["primary"])
    ph, _, pl, _ = _piv(B.fc, B.fc, n, n)
    ev = _dow(B.fc, ph, pl)
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, ev < 0, ev > 0)


@njit(cache=True)
def _rar(c, ph, phb, pl, plb):
    """Range Average Retest: the area between the latest swing low and the next swing high (bullish area, average = mid)
    gives a long when a close falls below the average after a close above it; a swing high then swing low (bearish area)
    gives a short when a close rises above its average after a close below. One setup per area."""
    n = len(c)
    ev = np.zeros(n)
    lh, lhb, ll, llb = np.nan, -1, np.nan, -1
    avg = np.nan
    sd = 0
    for i in range(n):
        if ph[i] == ph[i]:
            lh, lhb = ph[i], phb[i]
            if ll == ll and llb < lhb:
                avg, sd = (lh + ll) / 2.0, 1
        if pl[i] == pl[i]:
            ll, llb = pl[i], plb[i]
            if lh == lh and lhb < llb:
                avg, sd = (lh + ll) / 2.0, -1
        if i == 0 or not (c[i] == c[i]) or sd == 0:
            continue
        if sd == 1 and c[i] < avg and c[i - 1] > avg:
            ev[i] = 1.0
            sd = 0
        elif sd == -1 and c[i] > avg and c[i - 1] < avg:
            ev[i] = -1.0
            sd = 0
    return ev


@lux("L0427")
def l0427(ctx, p):
    """Range Average Retest Model, LuxAlgo: pivots of `piv` bars each side; a swing low followed by a swing high makes a
    bullish swing area whose average is their midpoint: a bar closing below the average after the previous bar closed
    above it -> CE (the page's long setup). A swing high then swing low (bearish area): a close above its average after
    a close below -> PE. One setup per area (the latest area only). Index exits: target `tp` x ATR(200) and stop `sl` x
    ATR(200) from the entry close."""
    B = _bars(ctx, p)
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev = _rar(B.fc, ph, phb, pl, plb)
    a = I.atr(B.fh, B.fl, B.fc, 200)
    e = _entries(B, ev > 0, ev < 0, extra=dict(atr=a, cl=B.fc))
    if len(e) == 0:
        return e
    sg = e["side"].astype(float)
    return I.exits(ctx, e, stop=e["cl"] - sg * p["sl"] * e["atr"], tgt=e["cl"] + sg * p["tp"] * e["atr"])


@lux("C0707")
def c0707(ctx, p):
    """Turtle Soup (Connors & Raschke), concept page: on tf-minute bars, a bar whose low makes a new `n`-bar low while the
    previous `n`-bar low was made at least `age` bars earlier is the signal; entry when, within the next bar, a 1-minute
    high trades back above that previous `n`-bar low (the buy stop) -> CE. The `n`-bar high mirror -> PE. Index stop: a
    1-minute close beyond the signal bar's new extreme."""
    B = _bars(ctx, p)
    n, age = int(p["n"]), int(p["age"])
    ll = I.shift(I.rmin(B.fl, n))
    hh = I.shift(I.rmax(B.fh, n))
    lage = _argage(B.fl, n, True)
    hage = _argage(B.fh, n, False)
    L = (B.fl < ll) & (lage >= age)
    S = (B.fh > hh) & (hage >= age)
    e = I.breakout_next(ctx, B, B.grid(L), B.grid(S), B.grid(ll), B.grid(hh), 1, lo=WIN[0], hi=WIN[1], mode="break",
                        extra=dict(xl=B.l, xh=B.h))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=_side(e, e["xl"], e["xh"]))


@njit(cache=True)
def _argage(x, n, low):
    """Bars since the extreme of the previous n bars (excluding the current bar); -1 before enough bars."""
    m = len(x)
    out = np.full(m, -1.0)
    for i in range(n, m):
        best = 1e18 if low else -1e18
        bi = -1
        for q in range(i - n, i):
            v = x[q]
            if (low and v <= best) or ((not low) and v >= best):
                best, bi = v, q
        out[i] = i - bi
    return out


# ================================================================================================ session / auction tools
@njit(cache=True)
def _probe(h, l, c, ru, rd, hold, daily):
    """Auction failure on one reference pair (upper ru, lower rd, per bar; NaN none): a probe starts on a bar whose high
    trades above ru (the level frozen); `hold` closes beyond is acceptance (no trade); a close back at or inside it
    first is a failure -> -1 (above) / +1 (below). A new probe needs a bar fully back inside; a new reference value
    (a new day's level, daily references only) resets the state; a rolling reference is frozen at the probe's start."""
    n = len(c)
    ev = np.zeros(n)
    aU, aD = False, False
    rdyU, rdyD = True, True
    lu, ld = np.nan, np.nan
    hu, hd = 0, 0
    pu, pd = np.nan, np.nan
    for i in range(n):
        x = c[i]
        if not (x == x):
            continue
        if daily and ru[i] != pu:
            aU, rdyU, pu = False, True, ru[i]
        if daily and rd[i] != pd:
            aD, rdyD, pd = False, True, rd[i]
        if ru[i] == ru[i]:
            if not aU and rdyU and h[i] > ru[i]:
                aU, lu, hu = True, ru[i], 0
            if aU:
                if x > lu:
                    hu += 1
                    if hu >= hold:
                        aU, rdyU = False, False
                else:
                    ev[i] = -1.0
                    aU, rdyU = False, False
            elif (not rdyU) and h[i] <= ru[i]:
                rdyU = True
        if rd[i] == rd[i]:
            if not aD and rdyD and l[i] < rd[i]:
                aD, ld, hd = True, rd[i], 0
            if aD:
                if x < ld:
                    hd += 1
                    if hd >= hold:
                        aD, rdyD = False, False
                else:
                    ev[i] = 0.0 if ev[i] != 0 else 1.0
                    aD, rdyD = False, False
            elif (not rdyD) and l[i] >= rd[i]:
                rdyD = True
    return ev


@lux("L0334")
def l0334(ctx, p):
    """Auction Failure, LuxAlgo: references (defaults on) - the prior session high / low, the initial balance high / low
    (first `ib` minutes, read only after it ends) and the rolling range of the previous `rng` bars. A probe beyond a
    reference that closes back inside before `hold` closes beyond (acceptance) is a failure: above -> PE, below -> CE
    (Closes Back Inside 1, minimum penetration 0). Prior value-area edges off (default). Index target: the reference
    range's midpoint (the page's rotation target)."""
    B = _bars(ctx, p)
    nd, nb = B.shape
    hold = int(p["hold"])
    ibr = int(p["ib"]) - 1
    ibh, ibl = ctx.range_hl(0, ibr)
    after = (B.end > ibr)[None, :]
    refs = [
        (np.broadcast_to(ctx.pH[:, None], (nd, nb)), np.broadcast_to(ctx.pL[:, None], (nd, nb))),
        (np.where(after, ibh[:, None], np.nan), np.where(after, ibl[:, None], np.nan)),
        (B.grid(I.shift(I.rmax(B.fh, int(p["rng"])))), B.grid(I.shift(I.rmin(B.fl, int(p["rng"]))))),
    ]
    ev = np.zeros(nd * nb)
    mid = np.full(nd * nb, np.nan)
    for j, (ru, rd) in enumerate(refs):
        ru = np.ascontiguousarray(ru, float).reshape(-1)
        rd = np.ascontiguousarray(rd, float).reshape(-1)
        k = _probe(B.fh, B.fl, B.fc, ru, rd, hold, j < 2)
        new = (k != 0) & (ev == 0)
        clash = (k != 0) & (ev != 0) & (k != ev)
        ev = np.where(new, k, ev)
        ev[clash] = 0
        mid = np.where(new, (ru + rd) / 2.0, mid)
    e = _entries(B, ev > 0, ev < 0, extra=dict(mid=mid))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, tgt=e["mid"])


@njit(cache=True)
def _onetf(h, l, minseq):
    """One-timeframing: an up sequence starts on a bar with a higher high that holds the prior low and continues while
    each bar holds the prior bar's low (equal holds); active from `minseq` bars. Returns +1 / -1 / 0 state per bar
    (when both are active, the newer side) and the up / down counters."""
    n = len(h)
    st = np.zeros(n)
    cu = np.zeros(n)
    cd = np.zeros(n)
    u, d = 0, 0
    for i in range(1, n):
        if not (h[i] == h[i]) or not (h[i - 1] == h[i - 1]):
            u, d = 0, 0
            continue
        if l[i] >= l[i - 1] and (u > 0 or h[i] > h[i - 1]):
            u += 1
        else:
            u = 0
        if h[i] <= h[i - 1] and (d > 0 or l[i] < l[i - 1]):
            d += 1
        else:
            d = 0
        cu[i], cd[i] = u, d
        if u >= minseq and d >= minseq:
            st[i] = 1.0 if u < d else -1.0
        elif u >= minseq:
            st[i] = 1.0
        elif d >= minseq:
            st[i] = -1.0
    return st, cu, cd


@lux("L0344")
def l0344(ctx, p):
    """One-timeframing, LuxAlgo: on tf-minute bars, One-TF Up = consecutive bars each holding the prior bar's low (equal
    holds, started by a higher high), active after `minseq` bars; One-TF Down mirrored. Trade with it: the bar the up
    audit turns active -> CE, down -> PE, unless the 30-minute bracket audit (the last completed bracket) is active the
    other way. Index exit: the sequence ends (a bar trades through the prior bar's opposite extreme)."""
    B = _bars(ctx, p)
    ms = int(p["minseq"])
    st, cu, cd = _onetf(B.fh, B.fl, ms)
    H = ctx.bars(30)
    hs, _, _ = _onetf(H.fh, H.fl, ms)
    hst = H.to_minutes(hs)[:, B.end]
    sg = B.grid(st)
    L = I.turn_on(sg > 0, B) & (hst >= 0)
    S = I.turn_on(sg < 0, B) & (hst <= 0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, cu == 0, cd == 0)


@lux("L0349")
def l0349(ctx, p):
    """Day-type Taxonomy, LuxAlgo: initial balance = the first `ib` minutes. Trend Day Developing (up): after the IB,
    the day's high extends at least 1.0 x IB width above the IB high, the low has not extended 15% of the IB width under
    the IB low, and the bar closes in the top 25% of the day's range so far -> join it, CE (the first such bar a day per
    side); down mirror -> PE. No index exit."""
    B = _bars(ctx, p)
    ibr = int(p["ib"]) - 1
    ibh, ibl = ctx.range_hl(0, ibr)
    w = (ibh - ibl)[:, None]
    rh = ctx.runH[:, B.end]
    rl = ctx.runL[:, B.end]
    after = (B.end > ibr)[None, :]
    rng = rh - rl
    with np.errstate(all="ignore"):
        L = after & (rh - ibh[:, None] >= 1.0 * w) & (ibl[:, None] - rl < 0.15 * w) & (B.c >= rh - 0.25 * rng)
        S = after & (ibl[:, None] - rl >= 1.0 * w) & (rh - ibh[:, None] < 0.15 * w) & (B.c <= rl + 0.25 * rng)
    return _entries(B, L, S, first="side")


@lux("L0364")
def l0364(ctx, p):
    """Rotation Factor, LuxAlgo: TPO brackets of tf minutes from 09:15 (default 30); each completed bracket scores +1 for
    a higher high, -1 for a lower high, +1 for a higher low, -1 for a lower low against the previous bracket; the sum
    resets each session. Strong rotation: |RF| at least 50% of the possible range (2 x scored brackets). The bracket
    close where strong-up begins -> CE, strong-down -> PE. Decisions at bracket closes 09:30-14:30. No index exit."""
    B = _bars(ctx, p)
    h, l = B.h, B.l
    sc = np.zeros(B.shape)
    sc[:, 1:] = np.sign(h[:, 1:] - h[:, :-1]) + np.sign(l[:, 1:] - l[:, :-1])
    sc = np.nan_to_num(sc)
    rf = np.cumsum(sc, 1)
    k = np.arange(B.nb)[None, :]
    poss = 2.0 * k
    up = (k >= 1) & (rf >= p["strong"] / 100.0 * poss)
    dn = (k >= 1) & (rf <= -p["strong"] / 100.0 * poss)
    pu = np.zeros_like(up)
    pdn = np.zeros_like(dn)
    pu[:, 1:] = up[:, :-1]
    pdn[:, 1:] = dn[:, :-1]
    return _entries(B, up & ~pu, dn & ~pdn)


@njit(cache=True)
def _halfback(c, mid, acc):
    """Session half-back control per day (nd, nb): `acc` consecutive closes above the developing mid give buyers
    control (+1), below give sellers (-1); events on each change of control."""
    nd, nb = c.shape
    ev = np.zeros((nd, nb))
    for d in range(nd):
        ctl = 0
        ka, kb = 0, 0
        for b in range(nb):
            x = c[d, b]
            m = mid[d, b]
            if not (x == x) or not (m == m):
                continue
            if x > m:
                ka += 1
                kb = 0
            elif x < m:
                kb += 1
                ka = 0
            else:
                ka, kb = 0, 0
            if ka >= acc and ctl != 1:
                ctl = 1
                ev[d, b] = 1.0
            elif kb >= acc and ctl != -1:
                ctl = -1
                ev[d, b] = -1.0
    return ev


@lux("L0370")
def l0370(ctx, p):
    """Midpoint / half-back of Session, LuxAlgo (one NSE session 09:15-15:30): the developing half-back is (session high
    + session low) / 2 up to each bar; `acc` consecutive tf-minute closes above it give buyers control -> CE when
    control passes to them (including the day's first acceptance), below -> PE. Index exit: control passing to the other
    side."""
    B = _bars(ctx, p)
    mid = (ctx.runH[:, B.end] + ctx.runL[:, B.end]) / 2.0
    ev = _halfback(np.ascontiguousarray(B.c), np.ascontiguousarray(mid), int(p["acc"]))
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, ev < 0, ev > 0)


@lux("L0383")
def l0383(ctx, p):
    """Open Types, LuxAlgo (Dalton): over the first `win` minutes, with ADR = the mean high-low range of the previous 10
    sessions: Open Drive / Open Test Drive up = the window's close at least 0.25 x ADR above the open; Open Rejection
    Reverse up = a probe at least 0.10 x ADR below the open, rejected, the close above the open but short of a drive;
    the mirrors are down; anything else is Open Auction (no trade). Up -> CE, down -> PE, decided at the window's last
    minute. Index exit (conviction opens only): the void - a tf-minute bar close back through the open by 0.05 x ADR."""
    B = _bars(ctx, p)
    r = int(p["win"]) - 1
    adr = I.shift(I.sma(ctx._dH - ctx._dL, 10))
    o = ctx.dO
    hh, ll = ctx.range_hl(0, r)
    c = ctx.C[:, r]
    mv = c - o
    up_ext, dn_ext = hh - o, o - ll
    drive, probe, tol = 0.25 * adr, 0.10 * adr, 0.05 * adr
    with np.errstate(all="ignore"):
        dU = mv >= drive
        dD = -mv >= drive
        rU = (dn_ext >= probe) & (mv > 0) & ~dU
        rD = (up_ext >= probe) & (mv < 0) & ~dD
    Lm = np.zeros((ctx.nd, N), bool)
    Sm = np.zeros((ctx.nd, N), bool)
    Lm[:, r] = dU | rU
    Sm[:, r] = dD | rD
    conv = np.where(dU | dD, 1.0, 0.0)
    e = I.from_minutes(ctx, Lm, Sm, lo=WIN[0], hi=WIN[1], extra=dict(conv=conv, vl=o - tol, vs=o + tol))
    if len(e) == 0:
        return e
    vl = np.where(e["conv"] > 0, e["vl"], np.nan)
    vs = np.where(e["conv"] > 0, e["vs"], np.nan)
    xl = B.c < (o - tol)[:, None]
    xs = B.c > (o + tol)[:, None]
    e["b"] = np.searchsorted(B.end, e["t"]).astype(np.int64)
    e = I.exits(ctx, e, flip=(xl, xs), B=B)
    e["xrow"] = np.where(np.isfinite(_side(e, vl, vs)), e["xrow"], -1)
    e["b"] = np.full(len(e), -1, np.int64)
    return e


@lux("L0384")
def l0384(ctx, p):
    """Spike Rules, LuxAlgo (Dalton): yesterday's spike = its last 30 minutes (15:00-15:29) trading above the session's
    earlier high (the base) by at least 0.10 x the 10-session average range, closing in the upper half of the spike
    (down spike mirrored). Today, read on tf-minute period closes (default 30): opened above the spike's extreme
    (acceptance) -> CE at the first period close at or above the base; opened inside the spike -> PE at the first
    period close under the base (rejection); opened under the base (rejected) -> PE at the first period close under the
    base. Mirrors for a down spike. One entry a day. Index stop: the base for an accepted spike, the spike extreme for a
    rejection."""
    B = _bars(ctx, p)
    nd = ctx.nd
    w0 = N - 30
    pre_h, pre_l = ctx.range_hl(0, w0 - 1)
    sp_h, sp_l = ctx.range_hl(w0, N - 1)
    avg = I.shift(I.sma(ctx._dH - ctx._dL, 10))
    with np.errstate(all="ignore"):
        upk = (sp_h > pre_h) & (sp_h - pre_h >= 0.10 * avg) & ((ctx.dC - pre_h) >= 0.5 * (sp_h - pre_h))
        dnk = (sp_l < pre_l) & (pre_l - sp_l >= 0.10 * avg) & ((pre_l - ctx.dC) >= 0.5 * (pre_l - sp_l))
    upk &= ~dnk
    dnk &= ~upk
    # yesterday's spike, read today
    U = np.r_[False, upk[:-1]]
    D = np.r_[False, dnk[:-1]]
    ub, ux = np.r_[np.nan, pre_h[:-1]], np.r_[np.nan, sp_h[:-1]]
    db, dx = np.r_[np.nan, pre_l[:-1]], np.r_[np.nan, sp_l[:-1]]
    o = ctx.dO
    c = B.c
    with np.errstate(all="ignore"):
        acc_u = U & (o > ux)
        rej_u = U & (o <= ux)
        acc_d = D & (o < dx)
        rej_d = D & (o >= dx)
        L = (acc_u[:, None] & (c >= ub[:, None])) | (rej_d[:, None] & (c > db[:, None]))
        S = (acc_d[:, None] & (c <= db[:, None])) | (rej_u[:, None] & (c < ub[:, None]))
    stp_l = np.where(acc_u, ub, dx)
    stp_s = np.where(acc_d, db, ux)
    e = _entries(B, L, S, first="day", extra=dict(sl=np.repeat(stp_l[:, None], B.nb, 1),
                                                   ss=np.repeat(stp_s[:, None], B.nb, 1)))
    if len(e) == 0:
        return e
    return I.exits(ctx, e, stop=_side(e, e["sl"], e["ss"]))


# ================================================================================================ price-only flow line
@njit(cache=True)
def _divs(x, ind, ph, phb, pl, plb, maxb):
    """Regular divergences at confirmed pivots: a pivot low under the previous pivot low (within maxb bars) while the
    indicator at the newer pivot bar is higher -> +1 at the confirming bar; pivot highs mirror -> -1."""
    n = len(x)
    ev = np.zeros(n)
    pv, pb = np.nan, -1
    qv, qb = np.nan, -1
    for i in range(n):
        if pl[i] == pl[i]:
            b = plb[i]
            if pv == pv and b - pb <= maxb and pl[i] < pv and ind[b] > ind[pb]:
                ev[i] = 1.0
            pv, pb = pl[i], b
        if ph[i] == ph[i]:
            b = phb[i]
            if qv == qv and b - qb <= maxb and ph[i] > qv and ind[b] < ind[qb]:
                ev[i] = -1.0 if ev[i] == 0 else 0.0
            qv, qb = ph[i], b
    return ev


@lux("L0358")
def l0358(ctx, p):
    """Williams A/D, LuxAlgo (price-only form, no volume): each bar adds close - true low (min of low and previous close)
    on an up close and close - true high on a down close, cumulated. Regular divergence (the primary application) at
    pivots of `piv` bars each side, at most 60 bars apart: a lower price pivot low with a higher A/D at it -> CE when the
    newer pivot is confirmed; a higher pivot high with a lower A/D -> PE. No index exit."""
    B = _bars(ctx, p)
    pc = I.shift(B.fc)
    d = np.where(B.fc > pc, B.fc - np.fmin(B.fl, pc), np.where(B.fc < pc, B.fc - np.fmax(B.fh, pc), 0.0))
    ad = np.cumsum(np.nan_to_num(d))
    n = int(p["piv"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    ev = _divs(B.fc, ad, ph, phb, pl, plb, 60)
    return _entries(B, ev > 0, ev < 0)


# ================================================================================================ volume (ATM option volume proxy)
@njit(cache=True)
def _klinger(h, l, c, v):
    n = len(c)
    vf = np.zeros(n)
    trend, cm, dm_p = 0.0, 0.0, 0.0
    for i in range(1, n):
        s, sp = h[i] + l[i] + c[i], h[i - 1] + l[i - 1] + c[i - 1]
        t = trend
        if s > sp:
            t = 1.0
        elif s < sp:
            t = -1.0
        dm = h[i] - l[i]
        cm = cm + dm if t == trend else dm_p + dm
        r = 0.0 if cm == 0 else abs(2.0 * (dm / cm - 1.0))
        vf[i] = v[i] * r * t * 100.0
        trend, dm_p = t, dm
    return vf


@lux("L0376")
def l0376(ctx, p):
    """Klinger Oscillator (proxy volume = ATM option volume per bar): volume force = V x |2 (dm / cm - 1)| x trend x 100
    (trend from the sum of high, low, close against the previous bar; cm the cumulative range of the current trend);
    KVO = EMA(`fast`) - EMA(`slow`) of it, signal EMA(13). KVO crossing above its signal -> CE, below -> PE (the page's
    conventional trigger). Index exit: the opposite signal cross."""
    B = _bars(ctx, p)
    vf = _klinger(B.fh, B.fl, B.fc, _vol(ctx, B))
    kvo = I.ema(vf, int(p["fast"])) - I.ema(vf, int(p["slow"]))
    sig = I.ema(kvo, 13)
    L, S = _xup(kvo, sig), _xdn(kvo, sig)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0380")
def l0380(ctx, p):
    """Chaikin Oscillator (proxy volume = ATM option volume per bar): A/D line = cumulative ((close - low) - (high -
    close)) / (high - low) x V; oscillator = EMA(`fast`) - EMA(10) of it. A cross above zero -> CE, below -> PE. Index
    exit: the opposite zero cross."""
    B = _bars(ctx, p)
    rng = B.fh - B.fl
    with np.errstate(all="ignore"):
        mfm = np.where(rng > 0, ((B.fc - B.fl) - (B.fh - B.fc)) / rng, 0.0)
    adl = np.cumsum(mfm * _vol(ctx, B))
    osc = I.ema(adl, int(p["fast"])) - I.ema(adl, 10)
    L, S = _xup(osc, 0.0), _xdn(osc, 0.0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0347")
def l0347(ctx, p):
    """Volume Flow Indicator (Katsanos; proxy volume = ATM option volume per bar): typical price change counts V (capped
    at 2.5 x the previous `length`-bar average volume) when it exceeds 0.2 x the 30-bar stdev of log typical-price
    changes x close (signed), else 0; VFI = their `length`-bar sum / average volume, smoothed SMA(3). A cross above
    zero -> CE, below -> PE. Index exit: the opposite zero cross."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    tp = (B.fh + B.fl + B.fc) / 3.0
    with np.errstate(all="ignore"):
        inter = np.log(tp) - np.log(I.shift(tp))
    cut = 0.2 * I.rstd(inter, 30) * B.fc
    vave = I.shift(I.sma(v, n))
    vc = np.fmin(v, 2.5 * vave)
    mf = tp - I.shift(tp)
    vcp = np.where(mf > cut, vc, np.where(mf < -cut, -vc, 0.0))
    with np.errstate(all="ignore"):
        vfi = I.sma(I.sma(vcp, n) * n / vave, 3)
    vfi = np.where(np.isfinite(vfi), vfi, np.nan)
    L, S = _xup(vfi, 0.0), _xdn(vfi, 0.0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0359")
def l0359(ctx, p):
    """Money Flow Index (proxy volume = ATM option volume per bar): typical price x V summed over `length` bars on rising
    vs falling typical price; MFI = 100 - 100 / (1 + pos / neg). Cross back up through 20 (leaving oversold) -> CE, back
    down through 80 (leaving overbought) -> PE (the page's conventional timing read). No index exit."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    tp = (B.fh + B.fl + B.fc) / 3.0
    d = tp - I.shift(tp)
    pos = I.sma(np.where(d > 0, tp * v, 0.0), n) * n
    neg = I.sma(np.where(d < 0, tp * v, 0.0), n) * n
    with np.errstate(all="ignore"):
        mfi = np.where(neg > 0, 100.0 - 100.0 / (1.0 + pos / neg), np.where(pos > 0, 100.0, 50.0))
    mfi = np.where(np.isfinite(pos) & np.isfinite(neg), mfi, np.nan)
    return _entries(B, _xup(mfi, 20.0), _xdn(mfi, 80.0))


def _vwma(x, v, n):
    with np.errstate(all="ignore"):
        return I.sma(x * v, n) / I.sma(v, n)


@lux("L0385")
def l0385(ctx, p):
    """VPCI (Dormeier; proxy volume = ATM option volume per bar): VPC = VWMA(close, `long`) - SMA(close, long); VPR =
    VWMA(close, `short`) / SMA(close, short); VM = SMA(V, short) / SMA(V, long); VPCI = VPC x VPR x VM; signal = VWMA of
    VPCI over `smooth`. Long: VPCI crosses above its signal while the close is above SMA(close, long) and VPCI > 0 ->
    CE; short mirror -> PE (signals Both). Index exit: VPCI crossing back through its signal."""
    B = _bars(ctx, p)
    v = _vol(ctx, B)
    lg, sh, sm = int(p["long"]), int(p["short"]), int(p["smooth"])
    with np.errstate(all="ignore"):
        vpc = _vwma(B.fc, v, lg) - I.sma(B.fc, lg)
        vpr = _vwma(B.fc, v, sh) / I.sma(B.fc, sh)
        vm = I.sma(v, sh) / I.sma(v, lg)
        vpci = vpc * vpr * vm
    vpci = np.where(np.isfinite(vpci), vpci, np.nan)
    sig = _vwma(vpci, v, sm)
    sig = np.where(np.isfinite(sig), sig, np.nan)
    ma = I.sma(B.fc, lg)
    xu, xd = _xup(vpci, sig), _xdn(vpci, sig)
    L = xu & (B.fc > ma) & (vpci > 0)
    S = xd & (B.fc < ma) & (vpci < 0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, xd, xu)


@lux("L0363")
def l0363(ctx, p):
    """Volume Zone Oscillator (Khalil & Steckler; proxy volume = ATM option volume per bar): VZO = 100 x EMA(sign(close
    change) x V, `length`) / EMA(V, length). Bullish regime start (a cross above +5) -> CE, bearish regime start (a
    cross below -5) -> PE. Index exit: the opposite regime start."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    sv = np.sign(np.nan_to_num(B.fc - I.shift(B.fc))) * v
    with np.errstate(all="ignore"):
        vzo = 100.0 * I.ema(sv, n) / I.ema(v, n)
    vzo = np.where(np.isfinite(vzo), vzo, np.nan)
    L, S = _xup(vzo, 5.0), _xdn(vzo, -5.0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0368")
def l0368(ctx, p):
    """Twiggs Money Flow (proxy volume = ATM option volume per bar): true range high / low fold in the previous close;
    AD = V x ((close - TRL) - (TRH - close)) / (TRH - TRL); TMF = Wilder average(AD, `length`) / Wilder average(V,
    length). A cross above +0.05 -> CE, below -0.05 -> PE (the page's threshold entries). Index exit: the opposite
    threshold cross."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    pc = I.shift(B.fc)
    trh, trl = np.fmax(B.fh, pc), np.fmin(B.fl, pc)
    with np.errstate(all="ignore"):
        ad = np.where(trh > trl, v * ((B.fc - trl) - (trh - B.fc)) / (trh - trl), 0.0)
        tmf = I.rma(ad, n) / I.rma(v, n)
    tmf = np.where(np.isfinite(tmf), tmf, np.nan)
    th = p["thr"]
    L, S = _xup(tmf, th), _xdn(tmf, -th)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0365")
def l0365(ctx, p):
    """Intraday Intensity II% (Bostian; proxy volume = ATM option volume per bar): II = V x (2 close - high - low) / (high
    - low); II% = 100 x sum(II, `length`) / sum(V, length). A zero cross up -> CE, down -> PE. Index exit: the opposite
    zero cross."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    rng = B.fh - B.fl
    with np.errstate(all="ignore"):
        ii = np.where(rng > 0, v * (2 * B.fc - B.fh - B.fl) / rng, 0.0)
        iip = 100.0 * I.sma(ii, n) / I.sma(v, n)
    iip = np.where(np.isfinite(iip), iip, np.nan)
    L, S = _xup(iip, 0.0), _xdn(iip, 0.0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0366")
def l0366(ctx, p):
    """Up/down Volume Ratio (proxy volume = ATM option volume per bar): rolling `length`-bar sum of V on bars closing
    above the previous close over the sum on bars closing below (unchanged bars excluded). A cross above 1.0 -> CE,
    below 1.0 -> PE (the balance crossings). Index exit: the opposite balance cross."""
    B = _bars(ctx, p)
    n = int(p["length"])
    v = _vol(ctx, B)
    d = B.fc - I.shift(B.fc)
    up = I.sma(np.where(d > 0, v, 0.0), n)
    dn = I.sma(np.where(d < 0, v, 0.0), n)
    with np.errstate(all="ignore"):
        r = np.where(dn > 0, up / dn, np.nan)
    L, S = _xup(r, 1.0), _xdn(r, 1.0)
    e = _entries(B, L, S)
    return _flip(ctx, e, B, S, L)


@lux("L0335")
def l0335(ctx, p):
    """No-demand / No-supply Bars (VSA; proxy volume = ATM option volume per bar): a no-supply bar closes below the
    previous close on a spread under 1.0 x the `spread`-bar average spread with volume under both prior bars; qualified
    when it closes above the EMA(50) context average. The next bar closing up confirms it -> CE (the confirmation
    triangle). No-demand mirror (up close, narrow, low volume, under the EMA(50)), confirmed by a down close -> PE. No
    index exit."""
    B = _bars(ctx, p)
    v = _vol(ctx, B)
    sp = B.fh - B.fl
    avg = I.sma(sp, int(p["spread"]))
    ema = I.ema(B.fc, 50)
    pc = I.shift(B.fc)
    low_v = (v < I.shift(v)) & (v < I.shift(v, 2))
    narrow = sp < 1.0 * avg
    ns = (B.fc < pc) & narrow & low_v & (B.fc > ema)
    nd_ = (B.fc > pc) & narrow & low_v & (B.fc < ema)
    L = (I.shift(ns.astype(float)) > 0.5) & (B.fc > pc)
    S = (I.shift(nd_.astype(float)) > 0.5) & (B.fc < pc)
    return _entries(B, L, S)


@njit(cache=True)
def _anchored(tp, ph, phb, pl, plb):
    """Time-weighted average of typical price anchored at the latest confirmed swing high and swing low (back-filled
    from the swing bar at its confirmation, then running)."""
    n = len(tp)
    aH = np.full(n, np.nan)
    aL = np.full(n, np.nan)
    sH, kH, sL, kL = 0.0, 0, 0.0, 0
    for i in range(n):
        if ph[i] == ph[i]:
            sH, kH = 0.0, 0
            for q in range(phb[i], i):
                if tp[q] == tp[q]:
                    sH += tp[q]
                    kH += 1
        if pl[i] == pl[i]:
            sL, kL = 0.0, 0
            for q in range(plb[i], i):
                if tp[q] == tp[q]:
                    sL += tp[q]
                    kL += 1
        if tp[i] == tp[i]:
            if kH > 0 or ph[i] == ph[i]:
                sH += tp[i]
                kH += 1
            if kL > 0 or pl[i] == pl[i]:
                sL += tp[i]
                kL += 1
        if kH > 0:
            aH[i] = sH / kH
        if kL > 0:
            aL[i] = sL / kL
    return aH, aL


@njit(cache=True)
def _pinch(c, up, lo, w, a, wlag, thr, acc):
    """VWAP pinch: armed when the two anchored lines are within thr x ATR, the close between them and the width narrower
    than `wlag` bars ago; once armed, `acc` consecutive closes above both lines -> +1 (below both -> -1), which resolves
    it. After an escape up, `acc` closes back under the lower line end the handoff (exit flags)."""
    n = len(c)
    ev = np.zeros(n)
    xl = np.zeros(n)
    xs = np.zeros(n)
    armed = False
    ku, kd = 0, 0
    side = 0
    kx = 0
    for i in range(wlag, n):
        x = c[i]
        if not (x == x) or not (up[i] == up[i]) or not (a[i] == a[i]) or not (w[i - wlag] == w[i - wlag]):
            continue
        if side == 1:
            kx = kx + 1 if x < lo[i] else 0
            if kx >= acc:
                xl[i] = 1.0
                side, kx = 0, 0
        elif side == -1:
            kx = kx + 1 if x > up[i] else 0
            if kx >= acc:
                xs[i] = 1.0
                side, kx = 0, 0
        if w[i] < thr * a[i] and x > lo[i] and x < up[i] and w[i] < w[i - wlag]:
            armed = True
            ku, kd = 0, 0
            continue
        if not armed:
            continue
        ku = ku + 1 if x > up[i] else 0
        kd = kd + 1 if x < lo[i] else 0
        if ku >= acc:
            ev[i] = 1.0
            armed, side, kx = False, 1, 0
        elif kd >= acc:
            ev[i] = -1.0
            armed, side, kx = False, -1, 0
    return ev, xl, xs


@lux("L0337")
def l0337(ctx, p):
    """VWAP Pinch (TWAP proxy for VWAP): two lines anchored at the latest confirmed swing high and swing low (pivots of
    `swing` bars each side; the hlc3 average since each swing bar, time-weighted). Pinch: the lines within 1.0 x ATR(14),
    the close between them and the width narrower than 5 bars ago. After a pinch, 2 consecutive closes above both lines
    -> escape up -> CE; below both -> PE. Index exit: 2 consecutive closes back through the pair (the failed handoff)."""
    B = _bars(ctx, p)
    n = int(p["swing"])
    ph, phb, pl, plb = _piv(B.fh, B.fl, n, n)
    tp = (B.fh + B.fl + B.fc) / 3.0
    aH, aL = _anchored(tp, ph, phb, pl, plb)
    up, lo = np.fmax(aH, aL), np.fmin(aH, aL)
    w = up - lo
    a = I.atr(B.fh, B.fl, B.fc, 14)
    ev, xl, xs = _pinch(B.fc, up, lo, w, a, 5, 1.0, 2)
    e = _entries(B, ev > 0, ev < 0)
    return _flip(ctx, e, B, xl > 0, xs > 0)
