"""R229 slice c (PREREG.md): Momentum & Oscillators / Volatility / Volume & Order Flow (LuxAlgo Library L0216 - L0322,
plus their concept pages). Each function reads the INDEX only (NIFTY / SENSEX minutes, the TWAP proxy for VWAP, the ATM
option VOLUME proxy where a page's rule needs volume) and returns entries: up -> CE, down -> PE. No option price is read.

Where a page gives no number for a setting, the value chosen here is stated in the docstring and in the catalogue row's
notes; it was fixed from the page text only, before any result. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import numpy as np
from numba import njit

import r220ind as I
import r220sig as SG220
from r220ind import LAST, N, dec
from r229sig import WIN, lux

LO, HI = WIN


# ================================================================================================ helpers
def _ent(B, L, S, extra=None, first="all"):
    return I.from_bars(B, L, S, lo=LO, hi=HI, first=first, extra=extra)


def _barvol(ctx, B):
    """ATM option volume (CE + PE) summed over each tf bar, (nd, nb); NaN where the bar has no volume minute."""
    nd, nb, tf = B.shape[0], B.shape[1], B.tf
    av = ctx.atmvol
    if av is None:
        return np.full(B.shape, np.nan)
    a = np.concatenate([np.asarray(av, float), np.full((nd, nb * tf - N), np.nan)], 1).reshape(nd, nb, tf)
    ok = np.isfinite(a).any(2)
    s = np.where(np.isfinite(a), a, 0.0).sum(2)
    return np.where(ok, s, np.nan)


def _tp_bar(ctx, B):
    """Each tf bar's time-weighted mean of its 1-minute typical prices (the candle's 'POC' proxy), (nd, nb)."""
    nd, nb, tf = B.shape[0], B.shape[1], B.tf
    tp = (ctx.H + ctx.L + ctx.C) / 3.0
    a = np.concatenate([tp, np.full((nd, nb * tf - N), np.nan)], 1).reshape(nd, nb, tf)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmean(a, axis=2)


@njit(cache=True)
def _linreg_end(y, n):
    """Rolling least-squares line over the last n values: its value at the newest point and its slope per bar."""
    m = len(y)
    val = np.full(m, np.nan)
    slp = np.full(m, np.nan)
    xm = (n - 1) / 2.0
    sxx = 0.0
    for k in range(n):
        sxx += (k - xm) ** 2
    for t in range(n - 1, m):
        ok = True
        s = 0.0
        for k in range(n):
            v = y[t - n + 1 + k]
            if not (v == v):
                ok = False
                break
            s += v
        if not ok:
            continue
        ym = s / n
        sxy = 0.0
        for k in range(n):
            sxy += (k - xm) * (y[t - n + 1 + k] - ym)
        b = sxy / sxx
        slp[t] = b
        val[t] = ym + b * (n - 1 - xm)
    return val, slp


@njit(cache=True)
def _profile(h, l, rows, va):
    """Time-at-price profile of bars (h, l): each bar adds one count to every row its range touches. Returns POC
    (row centre), VAH, VAL (the value area grown from the POC, the heavier neighbouring row first, to va of the
    counts). NaN when no finite bar."""
    lo, hi = 1e18, -1e18
    for k in range(len(h)):
        if h[k] == h[k] and l[k] == l[k]:
            lo = min(lo, l[k])
            hi = max(hi, h[k])
    if hi < lo:
        return np.nan, np.nan, np.nan
    if hi - lo <= 0:
        return lo, hi, lo
    rh = (hi - lo) / rows
    cnt = np.zeros(rows)
    for k in range(len(h)):
        if h[k] == h[k] and l[k] == l[k]:
            a = int((l[k] - lo) / rh)
            b = int((h[k] - lo) / rh)
            a = min(max(a, 0), rows - 1)
            b = min(max(b, 0), rows - 1)
            for q in range(a, b + 1):
                cnt[q] += 1.0
    poc = 0
    for q in range(rows):
        if cnt[q] > cnt[poc]:
            poc = q
    tot = cnt.sum()
    inc = cnt[poc]
    up, dn = poc, poc
    while inc < va * tot and (up < rows - 1 or dn > 0):
        cu = cnt[up + 1] if up < rows - 1 else -1.0
        cd = cnt[dn - 1] if dn > 0 else -1.0
        if cu >= cd:
            up += 1
            inc += cu
        else:
            dn -= 1
            inc += cd
    return lo + (poc + 0.5) * rh, lo + (up + 1) * rh, lo + dn * rh


@njit(cache=True)
def _day_profiles(H, L, rows, va):
    nd = H.shape[0]
    poc, vah, val = np.full(nd, np.nan), np.full(nd, np.nan), np.full(nd, np.nan)
    for d in range(nd):
        poc[d], vah[d], val[d] = _profile(H[d], L[d], rows, va)
    return poc, vah, val


def _prev_day_va(ctx, rows, va):
    """The previous session's time-at-price (TPO) POC / VAH / VAL from its 1-minute bars (index has no volume)."""
    poc, vah, val = _day_profiles(np.ascontiguousarray(ctx.H), np.ascontiguousarray(ctx.L), rows, va)
    sh = lambda a: np.r_[np.nan, a[:-1]]
    return sh(poc), sh(vah), sh(val)


def _col(a, nb):
    return np.repeat(np.asarray(a, float)[:, None], nb, 1)


def _side_levels(e, a_long, a_short):
    return np.where(e["side"] > 0, a_long, a_short)


# ================================================================================================ momentum & oscillators
@lux("L0216")
def l0216(ctx, p):
    """Rate of Change (LuxAlgo): ROC% = 100 x (close / close `len` bars ago - 1) on tf bars; a cross above zero -> CE,
    below zero -> PE (the page's zero-cross alerts). Index exit: ROC back on the other side of zero."""
    B = ctx.bars(p["tf"])
    c = B.fc
    r = B.grid(100.0 * (c / I.shift(c, p["len"]) - 1.0))
    z = np.zeros(B.shape)
    e = _ent(B, I.cross_up(r, z, B), I.cross_dn(r, z, B))
    return I.exits(ctx, e, flip=(r < 0, r > 0), B=B)


@njit(cache=True)
def _profitunity(h, l, c, jaw, teeth, lips, ao, ac, a, ang, dwin):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    fu, fd = np.nan, np.nan            # last valid, not yet broken fractal levels
    dbh, dbl = np.nan, np.nan          # divergent bar trigger levels
    dbh_t, dbl_t = -10 ** 9, -10 ** 9
    for t in range(4, n):
        j = t - 2                       # a 5-bar fractal at j is known at bar j + 2
        if h[j] > h[j - 1] and h[j] > h[j - 2] and h[j] > h[j + 1] and h[j] > h[j + 2] and h[j] > teeth[j]:
            fu = h[j]
        if l[j] < l[j - 1] and l[j] < l[j - 2] and l[j] < l[j + 1] and l[j] < l[j + 2] and l[j] < teeth[j]:
            fd = l[j]
        red = ao[t] < ao[t - 1] and ac[t] < ac[t - 1]
        green = ao[t] > ao[t - 1] and ac[t] > ac[t - 1]
        lo3 = min(jaw[t], min(teeth[t], lips[t]))
        hi3 = max(jaw[t], max(teeth[t], lips[t]))
        # third wise man: a close through the last valid fractal
        if fu == fu and c[t] > fu:
            if not red:
                L[t] = True
            fu = np.nan
        if fd == fd and c[t] < fd:
            if not green:
                S[t] = True
            fd = np.nan
        # first wise man: a later close beyond the divergent bar's extreme within dwin bars
        if dbh == dbh and t - dbh_t <= dwin and t > dbh_t and c[t] > dbh:
            if not red:
                L[t] = True
            dbh = np.nan
        if dbl == dbl and t - dbl_t <= dwin and t > dbl_t and c[t] < dbl:
            if not green:
                S[t] = True
            dbl = np.nan
        if a[t] == a[t] and lo3 == lo3:
            if l[t] < l[t - 1] and c[t] > (h[t] + l[t]) / 2.0 and h[t] < lo3 - ang * a[t]:
                dbh, dbh_t = h[t], t
            if h[t] > h[t - 1] and c[t] < (h[t] + l[t]) / 2.0 and l[t] > hi3 + ang * a[t]:
                dbl, dbl_t = l[t], t
    return L, S


@lux("L0217")
def l0217(ctx, p):
    """Bill Williams Profitunity (LuxAlgo) on tf bars: Alligator = SMMA of the median price, jaw 13 shifted 8, teeth 8
    shifted 5, lips 5 shifted 3 (a shifted value is the older SMMA, so causal); AO = SMA5 - SMA34 of the median price,
    AC = AO - SMA5(AO). Third Wise Man: a close above the last confirmed 5-bar up fractal that sits above the teeth -> CE
    (below a down fractal under the teeth -> PE), each fractal once. First Wise Man: a bullish divergent bar (a lower
    low, closing in its upper half, its high below all three lines by `ang` x ATR14 - the page gives no number; 0 chosen)
    then a close above its high within 3 bars -> CE (mirror -> PE). Zone filter: no CE while AO and AC both fall, no PE
    while both rise. Super AO add-ons are not traded (no pyramiding). Index exit: a close beyond the teeth."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    md = (h + l) / 2.0
    jaw = I.shift(I.rma(md, 13), 8)
    teeth = I.shift(I.rma(md, p["teeth"]), 5)
    lips = I.shift(I.rma(md, 5), 3)
    ao = I.sma(md, 5) - I.sma(md, 34)
    ac = ao - I.sma(ao, 5)
    a = I.atr(h, l, c, 14)
    L, S = _profitunity(h, l, c, jaw, teeth, lips, ao, ac, a, float(p["ang"]), 3)
    e = _ent(B, B.grid(L), B.grid(S))
    tg = B.grid(teeth)
    return I.exits(ctx, e, flip=(B.c < tg, B.c > tg), B=B)


@njit(cache=True)
def _regime(osc, mid, w, k):
    n = len(osc)
    reg = np.zeros(n)
    cur = 0.0
    up, dn = 0, 0
    for t in range(n):
        x = osc[t]
        if x == x:
            up = up + 1 if x > mid + w else 0
            dn = dn + 1 if x < mid - w else 0
            if up >= k:
                cur = 1.0
            elif dn >= k:
                cur = -1.0
        reg[t] = cur
    return reg


@lux("L0218")
def l0218(ctx, p):
    """Centerline Regime (LuxAlgo), RSI form: RSI(len) on tf closes; a bull regime is confirmed when `confirm` closes in a
    row hold above 50 + band, bear below 50 - band (the page gives no numbers: a fixed band of 5 RSI points and 2
    closes chosen; the adaptive band is not used). The flip into bull -> CE, into bear -> PE. Midline holds (add-ons)
    are not traded. Index exit: the opposite regime flip."""
    B = ctx.bars(p["tf"])
    reg = B.grid(_regime(I.rsi(B.fc, p["len"]), 50.0, float(p["band"]), int(p["confirm"])))
    e = _ent(B, I.turn_on(reg > 0, B), I.turn_on(reg < 0, B))
    return I.exits(ctx, e, flip=(reg < 0, reg > 0), B=B)


@lux("L0219")
def l0219(ctx, p):
    """Momentum Thrust (LuxAlgo) on tf bars (the page gives no numbers; chosen): a quiet base of `base` bars ending just
    before a 3-bar ignition window (base span <= 2 x ATR50 and its mean bar range <= 0.8 x ATR50, ATR read at the base's
    end); then a close above the base high (below its low) with net close travel over the window >= 1.5 x ATR, the
    widest window bar >= 1.5 x ATR, the close in the top (bottom) quarter of its bar, RSI14 crossing 50 within the
    window, and bar volume >= 1.5 x its 20-bar mean (volume = the ATM option volume proxy; a bar with none passes)
    -> CE (PE). Late-thrust tagging is not used. Index exits: a 1-minute close through the base's other side
    (invalidation) or the holding clock (10 bars)."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    nb_, w = p["base"], 3
    a = I.shift(I.atr(h, l, c, 50), w)
    bh = I.shift(I.rmax(h, nb_), w)
    bl = I.shift(I.rmin(l, nb_), w)
    quiet = ((bh - bl) <= 2.0 * a) & (I.shift(I.sma(h - l, nb_), w) <= 0.8 * a)
    thr = c - I.shift(c, w)
    wide = I.rmax(h - l, w) >= 1.5 * a
    rng = np.where(h > l, h - l, np.nan)
    cl = (c - l) / rng
    r = I.rsi(c, 14)
    r0 = I.shift(r, w)
    v = _barvol(ctx, B).reshape(-1)
    v = np.where(np.isfinite(v), v, np.nan)
    vm = I._s(v).rolling(20, min_periods=10).mean().to_numpy()
    vok = ~(v < 1.5 * vm)                      # NaN (no volume) passes
    Lf = quiet & wide & vok & (c > bh) & (thr >= 1.5 * a) & (cl >= 0.75) & (r > 50) & (r0 < 50)
    Sf = quiet & wide & vok & (c < bl) & (-thr >= 1.5 * a) & (cl <= 0.25) & (r < 50) & (r0 > 50)
    e = _ent(B, I.turn_on(B.grid(Lf), B), I.turn_on(B.grid(Sf), B), extra=dict(bh=B.grid(bh), bl=B.grid(bl)))
    return I.exits(ctx, e, stop=_side_levels(e, e["bl"], e["bh"]), tstop=10 * p["tf"])


@lux("L0220")
def l0220(ctx, p):
    """Special K (Pring, LuxAlgo) on tf closes: SK = sum of w x SMA(ROC) for (ROC, SMA, w) = (10,10,1) (15,10,2) (20,10,3)
    (30,15,4) (40,50,1) (65,65,2) (75,75,3) (100,100,4) (195,130,1) (265,130,2) (390,130,3) (530,195,4), counted in tf
    bars; signal = SMA100(SMA100(SK)). Pro-trend tactical entry: SK crossing above its SMA(`st`) while SK is above the
    signal -> CE; crossing below while under the signal -> PE. Primary-reversal labels (trendline / peak-trough
    confirmations) are not traded. No index exit."""
    B = ctx.bars(p["tf"])
    c = B.fc
    sk = np.zeros(len(c))
    for n, m, w in ((10, 10, 1), (15, 10, 2), (20, 10, 3), (30, 15, 4), (40, 50, 1), (65, 65, 2), (75, 75, 3),
                    (100, 100, 4), (195, 130, 1), (265, 130, 2), (390, 130, 3), (530, 195, 4)):
        sk = sk + w * I.sma(100.0 * (c / I.shift(c, n) - 1.0), m)
    sig = B.grid(I.sma(I.sma(sk, 100), 100))
    st = B.grid(I.sma(sk, p["st"]))
    skg = B.grid(sk)
    return _ent(B, I.cross_up(skg, st, B) & (skg > sig), I.cross_dn(skg, st, B) & (skg < sig))


# ================================================================================================ volatility
@njit(cache=True)
def _predictive(c, a):
    n = len(c)
    avg = np.full(n, np.nan)
    cur = np.nan
    for t in range(n):
        if not (c[t] == c[t]):
            avg[t] = cur
            continue
        if not (cur == cur):
            cur = c[t]
        elif a[t] == a[t]:
            if c[t] - cur > a[t]:
                cur = cur + a[t]
            elif cur - c[t] > a[t]:
                cur = cur - a[t]
        avg[t] = cur
    return avg


@lux("L0222")
def l0222(ctx, p):
    """Predictive Ranges (LuxAlgo, its published code): avg starts at the close; each tf bar, if the close is more than
    ATR(len) x factor above avg, avg rises by that amount (below: falls); the range (avg +/- half that ATR, x2) is
    redrawn when avg moves. A range break upward (avg steps up) -> CE, downward -> PE. Defaults len 200, factor 6.
    Index exit: the opposite step."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["len"]) * p["factor"]
    avg = _predictive(B.fc, a)
    up = B.grid(avg > I.shift(avg))
    dn = B.grid(avg < I.shift(avg))
    e = _ent(B, up, dn)
    return I.exits(ctx, e, flip=(dn, up), B=B)


@njit(cache=True)
def _nr_break(h, l, c, look):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    rh, rl, rm = np.nan, np.nan, np.nan
    armed = False
    for t in range(look, n):
        if rh == rh:
            if not armed and l[t] <= rm and h[t] >= rm:
                armed = True
            elif armed and c[t] > rh:
                L[t] = True
                armed = False
            elif armed and c[t] < rl:
                S[t] = True
                armed = False
        r = h[t] - l[t]
        nr = True
        for k in range(1, look):
            if not (r < h[t - k] - l[t - k]):
                nr = False
                break
        if nr and r == r:
            rh, rl, rm = h[t], l[t], (h[t] + l[t]) / 2.0
            armed = True
    return L, S


@lux("L0225")
def l0225(ctx, p):
    """NR4 & NR7 with Breakouts (LuxAlgo) on tf bars: a bar whose range is narrower than each of the previous 3 bars'
    (NR4; pattern 'both' = NR4, since every NR7 is an NR4) or previous 6 (NR7) boxes its high / low; a later close
    above the box -> CE, below -> PE; after a signal the box pauses until a bar trades through its mean; a new
    pattern replaces the box. The pattern is read on the same tf bars (not a higher timeframe). No index exit."""
    B = ctx.bars(p["tf"])
    look = 7 if p["pattern"] == "nr7" else 4
    L, S = _nr_break(B.fh, B.fl, B.fc, look)
    return _ent(B, B.grid(L), B.grid(S))


@lux("L0228")
def l0228(ctx, p):
    """Waddah Attar Explosion (LuxAlgo) on tf bars: trend = (MACD(20, 40) - its previous value) x sensitivity (150);
    explosion = Bollinger(20, 2) upper - lower; dead zone = RMA100(true range) x 3.7. An up column turning above both
    the explosion line and the dead zone -> CE; a down column doing so -> PE. Index exit: the column (that side) back
    under the explosion line or the dead zone."""
    B = ctx.bars(p["tf"])
    c = B.fc
    m = I.ema(c, 20) - I.ema(c, 40)
    t1 = (m - I.shift(m)) * p["sens"]
    lo, _, up = I.boll(c, 20, 2.0)
    e1 = up - lo
    dz = I.rma(I.true_range(B.fh, B.fl, c), 100) * 3.7
    gl = B.grid((t1 > e1) & (t1 > dz))
    gs = B.grid((-t1 > e1) & (-t1 > dz))
    e = _ent(B, I.turn_on(gl, B), I.turn_on(gs, B))
    return I.exits(ctx, e, flip=(~gl, ~gs), B=B)


def _sqz(B, n, kmult):
    c = B.fc
    bl, bm, bu = I.boll(c, n, 2.0)
    km = I.sma(c, n)
    a = I.atr(B.fh, B.fl, c, n)
    on = (bu < km + kmult * a) & (bl > km - kmult * a)
    return on, bm


@lux("L0229")
def l0229(ctx, p):
    """TTM Squeeze (LuxAlgo) on tf bars: squeeze on while Bollinger(len, 2) sits inside Keltner(SMA len, 1.5 x ATR len);
    the fire is the first bar out; its side = the sign of the momentum histogram, the linear-regression value (len)
    of close - mean(midpoint of the len-bar high/low, SMA len): > 0 -> CE, < 0 -> PE. Index exit: the histogram fading
    (momentum turning back toward zero: lower than the bar before for a CE, higher for a PE)."""
    B = ctx.bars(p["tf"])
    n = p["len"]
    on, bm = _sqz(B, n, 1.5)
    fire = B.grid((~on) & (I.shift(on.astype(float)) > 0.5))
    x = B.fc - ((I.rmax(B.fh, n) + I.rmin(B.fl, n)) / 2.0 + bm) / 2.0
    mom, _ = _linreg_end(x, n)
    mg = B.grid(mom)
    pm = B.prev(mg)
    e = _ent(B, fire & (mg > 0), fire & (mg < 0))
    return I.exits(ctx, e, flip=(mg < pm, mg > pm), B=B)


@lux("L0231")
def l0231(ctx, p):
    """Fibonacci Bollinger Bands (LuxAlgo): the basis as the regime axis - a tf close crossing above the basis -> CE,
    below -> PE. Basis = SMA(len) (the page's VWMA default needs volume; SMA is one of its listed alternatives).
    Index exit: a close back across the basis."""
    B = ctx.bars(p["tf"])
    bs = B.grid(I.sma(B.fc, p["len"]))
    e = _ent(B, I.cross_up(B.c, bs, B), I.cross_dn(B.c, bs, B))
    return I.exits(ctx, e, flip=(B.c < bs, B.c > bs), B=B)


@lux("L0232")
def l0232(ctx, p):
    """Double Bollinger Zones (LuxAlgo) on tf bars: basis SMA(len), inner bands +/- 1 SD; an uptrend qualifies on the 2nd
    consecutive close above the upper 1-SD band (closes beyond 2 SD included) -> CE; a downtrend on the 2nd below the
    lower -> PE. Pullback-hold add-ons are not traded. Index exit: zone lost (a close back inside the inner band)."""
    B = ctx.bars(p["tf"])
    lo, _, up = I.boll(B.fc, p["len"], 1.0)
    a = B.grid(B.fc > up)
    b = B.grid(B.fc < lo)
    qa = a & (B.prev(a.astype(float)) > 0.5)
    qb = b & (B.prev(b.astype(float)) > 0.5)
    e = _ent(B, I.turn_on(qa, B), I.turn_on(qb, B))
    return I.exits(ctx, e, flip=(~a, ~b), B=B)


@njit(cache=True)
def _prf(c, thr, mu):
    n = len(c)
    tr = np.zeros(n)
    s = np.nan
    cur = 0.0
    for t in range(n):
        if not (c[t] == c[t]):
            tr[t] = cur
            continue
        if not (s == s):
            s = c[t]
        elif thr[t] == thr[t]:
            g = mu * (c[t] - s)
            if g > thr[t]:
                s += g - thr[t]
                cur = 1.0
            elif g < -thr[t]:
                s += g + thr[t]
                cur = -1.0
        tr[t] = cur
    return tr


@lux("L0233")
def l0233(ctx, p):
    """Proximal Range Filter (LuxAlgo) on tf closes: the state moves by the soft-thresholded gap
    sign(g) x max(|g| - k x ATR200, 0), g = mu x (close - state) (L1 proximal step); a step up makes the regime green,
    a step down red. The page gives no numbers: ATR multiplier k = 2 and adaptation mu = 1 chosen. A flip to green ->
    CE, to red -> PE. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    thr = I.atr(B.fh, B.fl, B.fc, 200) * p["mult"]
    tr = B.grid(_prf(B.fc, thr, float(p["mu"])))
    e = _ent(B, I.turn_on(tr > 0, B), I.turn_on(tr < 0, B))
    return I.exits(ctx, e, flip=(tr < 0, tr > 0), B=B)


@njit(cache=True)
def _sqz_release(h, l, c, sq, bw):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    rh, rl = np.nan, np.nan
    for t in range(1, n):
        if sq[t]:
            if rh == rh:
                rh, rl = max(rh, h[t]), min(rl, l[t])
            else:
                rh, rl = h[t], l[t]
            continue
        if rh == rh:
            if c[t] > rh:
                if bw[t] > bw[t - 1]:
                    L[t] = True
                rh, rl = np.nan, np.nan      # resolved (released, or faded without expansion)
            elif c[t] < rl:
                if bw[t] > bw[t - 1]:
                    S[t] = True
                rh, rl = np.nan, np.nan
    return L, S


@lux("L0235")
def l0235(ctx, p):
    """Bollinger Squeeze (LuxAlgo) on tf bars, Lowest-BandWidth test: squeeze while BandWidth (20, 2) is the lowest of the
    last `look` (125) bars; the box spans the squeeze bars' high / low (later squeeze bars extend an unresolved box).
    Release: after the squeeze, the first close outside the box - above with BandWidth rising -> CE, below with it rising
    -> PE; a close outside without expansion fades the box (no trade). No index exit."""
    B = ctx.bars(p["tf"])
    lo, m, up = I.boll(B.fc, 20, 2.0)
    bw = (up - lo) / m
    sq = bw <= I.rmin(bw, p["look"])
    L, S = _sqz_release(B.fh, B.fl, B.fc, sq, bw)
    return _ent(B, B.grid(L), B.grid(S))


@njit(cache=True)
def _bbbo(c, up, lo, n):
    m = len(c)
    bull = np.full(m, np.nan)
    bear = np.full(m, np.nan)
    for t in range(n - 1, m):
        if not (up[t] == up[t]):
            continue
        a, b, ad, bd = 0.0, 0.0, 0.0, 0.0
        for k in range(n):
            x = c[t - k]
            a += max(x - up[t], 0.0)
            b += max(lo[t] - x, 0.0)
            ad += abs(x - up[t])
            bd += abs(lo[t] - x)
        bull[t] = 100.0 * a / ad if ad > 0 else 0.0
        bear[t] = 100.0 * b / bd if bd > 0 else 0.0
    return bull, bear


@lux("L0238")
def l0238(ctx, p):
    """Bollinger Bands Breakout Oscillator (LuxAlgo, its published code): with Bollinger(len, mult = 1) on tf closes,
    bull = 100 x sum of max(close[i] - upper, 0) / sum of |close[i] - upper| over the last len closes (the current band),
    bear the mirror at the lower band. Bull crossing above bear -> CE, bear above bull -> PE. Defaults len 14, mult 1.
    Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    lo, _, up = I.boll(B.fc, p["len"], 1.0)
    bu, be = _bbbo(B.fc, up, lo, p["len"])
    bu, be = B.grid(bu), B.grid(be)
    e = _ent(B, I.cross_up(bu, be, B), I.cross_dn(bu, be, B))
    return I.exits(ctx, e, flip=(be > bu, bu > be), B=B)


@njit(cache=True)
def _dots(c, u, d):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    last = 0
    for t in range(n):
        if u[t] == u[t]:
            if c[t] > u[t] and last != 1:
                L[t] = True
                last = 1
            elif c[t] < d[t] and last != -1:
                S[t] = True
                last = -1
    return L, S


@lux("L0240")
def l0240(ctx, p):
    """Donchian MA Bands (LuxAlgo), Bands mode: MA = SMA(len) of the close (the VWMA default needs volume); the Donchian
    pass is run twice on the MA (highest / lowest of the highest / lowest MA over len); a breakout dot prints on the
    first close beyond the outermost band on the side opposite the last breakout: above -> CE, below -> PE. Index exit:
    the opposite dot."""
    B = ctx.bars(p["tf"])
    n = p["len"]
    m = I.sma(B.fc, n)
    u = I.rmax(I.rmax(m, n), n)
    d = I.rmin(I.rmin(m, n), n)
    L, S = _dots(B.fc, u, d)
    L, S = B.grid(L), B.grid(S)
    e = _ent(B, L, S)
    return I.exits(ctx, e, flip=(S, L), B=B)


@njit(cache=True)
def _sqz_box(h, l, on):
    n = len(h)
    bh, bl = np.full(n, np.nan), np.full(n, np.nan)
    rh, rl = np.nan, np.nan
    for t in range(n):
        if on[t]:
            if t > 0 and on[t - 1] and rh == rh:
                rh, rl = max(rh, h[t]), min(rl, l[t])
            else:
                rh, rl = h[t], l[t]
        bh[t], bl[t] = rh, rl
    return bh, bl


@lux("L0243")
def l0243(ctx, p):
    """Squeeze Release Direction (LuxAlgo) on tf bars: squeeze while Bollinger(len, 2) is inside Keltner(len, 1.5 x
    ATR); on the fire bar (first bar out) five votes: momentum sign (close - close 20 bars back), band tilt (basis vs 3
    bars back), breakout side (close above / below the squeeze box), volume expansion (bar ATM option volume >= 1.5 x
    its 20-bar mean, voting the bar's colour; else 0) and the daily trend (close vs the EMA50 of previous days'
    closes). Net >= +2 (Moderate / Strong) -> CE, <= -2 -> PE; Weak / Ambiguous fires are not traded. No index exit."""
    B = ctx.bars(p["tf"])
    n = p["len"]
    on, bm = _sqz(B, n, 1.5)
    fire = (~on) & (I.shift(on.astype(float)) > 0.5)
    bh, bl = _sqz_box(B.fh, B.fl, on)
    pbh, pbl = I.shift(bh), I.shift(bl)
    c = B.fc
    v1 = np.sign(c - I.shift(c, 20))
    v2 = np.sign(bm - I.shift(bm, 3))
    v3 = np.where(c > pbh, 1.0, np.where(c < pbl, -1.0, 0.0))
    v = _barvol(ctx, B).reshape(-1)
    vm = I._s(v).rolling(20, min_periods=10).mean().to_numpy()
    v4 = np.where(v >= 1.5 * vm, np.sign(c - B.fo), 0.0)
    de = I.ema(ctx.dC, 50)
    de = np.r_[np.nan, de[:-1]]
    v5 = np.sign(B.c - de[:, None]).reshape(-1)
    net = np.nan_to_num(v1) + np.nan_to_num(v2) + v3 + v4 + np.nan_to_num(v5)
    return _ent(B, B.grid(fire & (net >= 2)), B.grid(fire & (net <= -2)))


@lux("L0244")
def l0244(ctx, p):
    """%B (LuxAlgo) on tf closes, Bollinger(len, 2): the threshold exits the page calls the more actionable event -
    %B crossing back above 0 (from outside the lower band) -> CE, back below 1 (from outside the upper) -> PE.
    No index exit."""
    B = ctx.bars(p["tf"])
    lo, _, up = I.boll(B.fc, p["len"], 2.0)
    with np.errstate(all="ignore"):
        pb = B.grid((B.fc - lo) / (up - lo))
    return _ent(B, I.cross_up(pb, np.zeros(B.shape), B), I.cross_dn(pb, np.ones(B.shape), B))


@lux("L0248")
def l0248(ctx, p):
    """Kase Peak Oscillator (LuxAlgo Kase Studies) on tf bars: for n = 8 .. lmax, up(n) = ln(H / L[n]) / (sd_n x sqrt n),
    dn(n) = ln(H[n] / L) / (sd_n x sqrt n), sd_n = standard deviation of the 1-bar log returns over n bars; KPO =
    max_n up - max_n dn. A zero-line cross up -> CE, down -> PE. Index exit: the opposite zero cross. (Peak-outs and
    DevStops are exits / exhaustion flags, not entries.)"""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    lr = np.log(c / I.shift(c))
    mu, md = np.full(len(c), -np.inf), np.full(len(c), -np.inf)
    lh, ll = np.log(h), np.log(l)
    for n in range(8, p["lmax"] + 1):
        sd = I.rstd(lr, n) * np.sqrt(n)
        with np.errstate(all="ignore"):
            mu = np.fmax(mu, (lh - I.shift(ll, n)) / sd)
            md = np.fmax(md, (I.shift(lh, n) - ll) / sd)
    k = mu - md
    k[~np.isfinite(k)] = np.nan
    kg = B.grid(k)
    z = np.zeros(B.shape)
    e = _ent(B, I.cross_up(kg, z, B), I.cross_dn(kg, z, B))
    return I.exits(ctx, e, flip=(kg < 0, kg > 0), B=B)


@njit(cache=True)
def _tag_rev(h, l, c, up, lo, rot, veto, win):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    xl, xs = np.full(n, np.nan), np.full(n, np.nan)
    al, as_ = -1, -1                    # bar of the arming tag, -1 none
    el, es = np.nan, np.nan             # tag extremes
    rl, rs = False, False               # refused (band walk) until a close back inside
    for t in range(n):
        if not (up[t] == up[t]):
            continue
        # long side (lower band)
        if rl:
            if c[t] > lo[t]:
                rl = False
        else:
            if l[t] <= lo[t]:
                if al < 0:
                    al, el = t, l[t]
                else:
                    el = min(el, l[t])
            if al >= 0:
                if c[t] > lo[t]:
                    if rot[t] and not veto[t]:
                        L[t] = True
                        xl[t] = el
                    al = -1
                elif t - al + 1 >= win:
                    al = -1
                    rl = True
        # short side (upper band)
        if rs:
            if c[t] < up[t]:
                rs = False
        else:
            if h[t] >= up[t]:
                if as_ < 0:
                    as_, es = t, h[t]
                else:
                    es = max(es, h[t])
            if as_ >= 0:
                if c[t] < up[t]:
                    if rot[t] and not veto[t]:
                        S[t] = True
                        xs[t] = es
                    as_ = -1
                elif t - as_ + 1 >= win:
                    as_ = -1
                    rs = True
    return L, S, xl, xs


@lux("L0250")
def l0250(ctx, p):
    """Bollinger Band Tag Reversion (LuxAlgo) on tf bars, Bollinger(len, 2): a touch or pierce of the lower band arms a
    watch; the first close back inside within 5 bars is a long setup -> CE (upper band mirror -> PE) when the range
    filter passes (>= 3 closes crossing the basis in the last 20 bars) and the expansion veto does not (BandWidth's
    10-bar low is its 125-bar low and BandWidth is rising). Closes outside through the whole window are a band walk:
    refused until a close back inside. Index exits: target the basis at the setup; stop the tag extreme -/+ 0.5 x ATR14."""
    B = ctx.bars(p["tf"])
    c = B.fc
    lo, m, up = I.boll(c, p["len"], 2.0)
    s = np.sign(c - m)
    cross = (s != I.shift(s)) & np.isfinite(I.shift(s))
    rot = I._s(cross.astype(float)).rolling(20).sum().to_numpy() >= 3
    bw = (up - lo) / m
    veto = (I.rmin(bw, 10) <= I.rmin(bw, 125)) & (bw > I.shift(bw))
    L, S, xl, xs = _tag_rev(B.fh, B.fl, c, up, lo, rot, veto, 5)
    a = I.atr(B.fh, B.fl, c, 14)
    e = _ent(B, B.grid(L), B.grid(S), extra=dict(sl=B.grid(xl - 0.5 * a), ss=B.grid(xs + 0.5 * a), mid=B.grid(m)))
    return I.exits(ctx, e, stop=_side_levels(e, e["sl"], e["ss"]), tgt=e["mid"])


@lux("L0254")
def l0254(ctx, p):
    """Acceleration Bands (Headley, LuxAlgo) on tf bars: upper = SMA(len) of H x (1 + 4 (H - L) / (H + L)), lower = SMA(len)
    of L x (1 - 4 (H - L) / (H + L)); the second consecutive close above the upper band -> CE, below the lower -> PE.
    Index exit: the first close back inside the broken band."""
    B = ctx.bars(p["tf"])
    h, l = B.fh, B.fl
    k = p["factor"] * (h - l) / (h + l)
    up = B.grid(I.sma(h * (1 + k), p["len"]))
    lo = B.grid(I.sma(l * (1 - k), p["len"]))
    a, b = B.c > up, B.c < lo
    qa = a & (B.prev(a.astype(float)) > 0.5)
    qb = b & (B.prev(b.astype(float)) > 0.5)
    e = _ent(B, I.turn_on(qa, B), I.turn_on(qb, B))
    return I.exits(ctx, e, flip=(B.c < up, B.c > lo), B=B)


@lux("L0256")
def l0256(ctx, p):
    """Donchian Width (LuxAlgo) Confirmed Expansion: on tf bars, the len-bar Donchian width (highest high - lowest low,
    over the midline) rising from the bar before while the close takes out the previous bar's upper channel -> CE
    (Expansion Up), the lower -> PE (Expansion Down). No index exit."""
    B = ctx.bars(p["tf"])
    n = p["len"]
    hh, ll = I.rmax(B.fh, n), I.rmin(B.fl, n)
    w = (hh - ll) / ((hh + ll) / 2.0)
    wu = w > I.shift(w)
    L = B.grid(wu & (B.fc > I.shift(hh)))
    S = B.grid(wu & (B.fc < I.shift(ll)))
    return _ent(B, I.turn_on(L, B), I.turn_on(S, B))


@njit(cache=True)
def _walk(c, up, lo, mid, need, win, miss):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    XL = np.zeros(n, np.bool_)
    XS = np.zeros(n, np.bool_)
    st = 0
    off = 0
    for t in range(win, n):
        if not (up[t] == up[t]) or not (mid[t - 1] == mid[t - 1]):
            continue
        if st == 1:
            off = off + 1 if c[t] < up[t] else 0
            if c[t] < mid[t] or off >= miss:
                st = 0
                XL[t] = True
            continue
        if st == -1:
            off = off + 1 if c[t] > lo[t] else 0
            if c[t] > mid[t] or off >= miss:
                st = 0
                XS[t] = True
            continue
        ku, kd = 0, 0
        for k in range(win):
            if c[t - k] >= up[t - k]:
                ku += 1
            if c[t - k] <= lo[t - k]:
                kd += 1
        if ku >= need and c[t] >= up[t] and mid[t] > mid[t - 1]:
            st, off = 1, 0
            L[t] = True
        elif kd >= need and c[t] <= lo[t] and mid[t] < mid[t - 1]:
            st, off = -1, 0
            S[t] = True
    return L, S, XL, XS


@lux("L0257")
def l0257(ctx, p):
    """Band Walk (LuxAlgo) on tf bars, Bollinger(len, 2): a walk up confirms when 3 of the last 5 closes are at / above
    the upper band (the confirming close among them) with the midline rising -> CE; the lower-band mirror with a
    falling midline -> PE. Index exit: the walk ends (a close across the midline, or 5 closes in a row off the band)."""
    B = ctx.bars(p["tf"])
    lo, m, up = I.boll(B.fc, p["len"], 2.0)
    L, S, XL, XS = _walk(B.fc, up, lo, m, 3, 5, 5)
    e = _ent(B, B.grid(L), B.grid(S))
    return I.exits(ctx, e, flip=(B.grid(XL), B.grid(XS)), B=B)


@lux("L0259")
def l0259(ctx, p):
    """Donchian Channels (LuxAlgo, len 20): a tf close above the previous len bars' high -> CE, below their low -> PE
    (newly); the far band as the trailing exit (a close beyond the previous len bars' opposite extreme). This is R220's
    S047 with n = m = len."""
    return SG220.STRATS["S047"](ctx, {"tf": p["tf"], "n": p["len"], "m": p["len"]})


@njit(cache=True)
def _proj(h, l, n):
    m = len(h)
    up, lo = np.full(m, np.nan), np.full(m, np.nan)
    _, sh = _linreg_end(h, n)
    _, sl = _linreg_end(l, n)
    for t in range(n - 1, m):
        if not (sh[t] == sh[t]) or not (sl[t] == sl[t]):
            continue
        u, d = -1e18, 1e18
        for i in range(n):
            u = max(u, h[t - i] + i * sh[t])
            d = min(d, l[t - i] + i * sl[t])
        up[t], lo[t] = u, d
    return up, lo


@lux("L0263")
def l0263(ctx, p):
    """Projection Bands (Widner, LuxAlgo) on tf bars: upper = max over i < len of (H[t - i] + i x slope of the len-bar
    regression of highs), lower likewise with the lows; oscillator = 100 x (close - lower) / (upper - lower), signal =
    SMA3. The oscillator crossing above its signal -> CE, below -> PE (the page's signal-cross timing). Index exit:
    the opposite cross."""
    B = ctx.bars(p["tf"])
    up, lo = _proj(B.fh, B.fl, p["len"])
    with np.errstate(all="ignore"):
        po = 100.0 * (B.fc - lo) / (up - lo)
    sg = B.grid(I.sma(po, 3))
    pg = B.grid(po)
    e = _ent(B, I.cross_up(pg, sg, B), I.cross_dn(pg, sg, B))
    return I.exits(ctx, e, flip=(pg < sg, pg > sg), B=B)


@lux("L0264")
def l0264(ctx, p):
    """Relative Volatility Index (Dorsey, LuxAlgo) on tf closes: the 10-bar standard deviation credited to an up stream
    on up closes and a down stream on down closes, each EMA-smoothed over `smooth` (14); RVI = 100 x up / (up + down).
    A cross above 50 -> CE, below 50 -> PE. Index exit: the opposite cross."""
    B = ctx.bars(p["tf"])
    c = B.fc
    sd = I.rstd(c, 10)
    d = c - I.shift(c)
    u = I.ema(np.where(d > 0, sd, 0.0), p["smooth"])
    w = I.ema(np.where(d < 0, sd, 0.0), p["smooth"])
    with np.errstate(all="ignore"):
        r = B.grid(100.0 * u / (u + w))
    f = np.full(B.shape, 50.0)
    e = _ent(B, I.cross_up(r, f, B), I.cross_dn(r, f, B))
    return I.exits(ctx, e, flip=(r < 50, r > 50), B=B)


@lux("L0269")
def l0269(ctx, p):
    """STARC Bands (Stoller, LuxAlgo) on tf bars: centre SMA5, bands +/- mult (2) x ATR15. Single-tag rejection: a bar
    whose high reaches the upper band and closes back inside, the bar before not having closed at / above it -> PE;
    the lower-band mirror -> CE. Index exit: the centreline cross (a close at / beyond the centre)."""
    B = ctx.bars(p["tf"])
    c = B.fc
    ce = I.sma(c, 5)
    a = I.atr(B.fh, B.fl, c, 15) * p["mult"]
    up, lo = B.grid(ce + a), B.grid(ce - a)
    cg = B.grid(ce)
    S = (B.h >= up) & (B.c < up) & ~(B.prev(B.c) >= B.prev(up))
    L = (B.l <= lo) & (B.c > lo) & ~(B.prev(B.c) <= B.prev(lo))
    e = _ent(B, L, S)
    return I.exits(ctx, e, flip=(B.c >= cg, B.c <= cg), B=B)


@lux("L0270")
def l0270(ctx, p):
    """SVE Bands (Vervoort, LuxAlgo) on tf bars: TP = (H + L + C) / 3; R = TP - L[1] on a rising TP, else TP[1] - L;
    dev = 3.55 x EMA8(SMA13(R)); mid = SMA8(EMA8(TP)); upper = mid + dev, lower = mid - 0.9 dev. The reversion trigger:
    a close back inside after a close beyond - back above the lower band -> CE, back below the upper -> PE. Index exit:
    the centreline (a close at / beyond the mid)."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    tp = (h + l + c) / 3.0
    r = np.where(tp >= I.shift(tp), tp - I.shift(l), I.shift(tp) - l)
    dev = p["dev"] * I.ema(I.sma(r, 13), 8)
    mid = I.sma(I.ema(tp, 8), 8)
    up, lo, mg = B.grid(mid + dev), B.grid(mid - 0.9 * dev), B.grid(mid)
    e = _ent(B, I.cross_up(B.c, lo, B), I.cross_dn(B.c, up, B))
    return I.exits(ctx, e, flip=(B.c >= mg, B.c <= mg), B=B)


@lux("L0277")
def l0277(ctx, p):
    """Volatility Breakout (Larry Williams, LuxAlgo), period D, prior-range basis: a 1-minute close at least k x the
    previous day's range above today's open -> CE (below -> PE), the day's first, 09:20 - 14:30; index stop: a close
    back through the open. This is R220's S066 (k = 0.5; the page gives no k)."""
    return SG220.STRATS["S066"](ctx, {"k": p["k"], "range_ref": "prev_range"})


@njit(cache=True)
def _vixfix(h, l, c, wvf, spike, win):
    n = len(c)
    L = np.zeros(n, np.bool_)
    sl = np.full(n, np.nan)
    last = -10 ** 9
    low = np.nan
    for t in range(1, n):
        if spike[t]:
            if t - last > 1 or not (low == low):
                low = l[t]
            else:
                low = min(low, l[t])
            last = t
            continue
        if low == low and t - last <= win:
            if l[t] >= low and c[t] > h[t - 1]:
                L[t] = True
                sl[t] = low
                low = np.nan
        elif t - last > win:
            low = np.nan
    return L, sl


@lux("L0279")
def l0279(ctx, p):
    """Williams VIX Fix (LuxAlgo) on tf bars, long only: WVF = 100 x (highest close of 22 - low) / that close; a spike is
    WVF above its Bollinger(20, 2) upper band or >= 85% of its 50-bar high, AND at / above the 80th percentile of its
    last 252 bars (the page's floor; 80 chosen). Exhaustion: the first non-spike bar within 5 bars of the spike that
    holds the spike low and closes above the prior bar's high -> CE. Index stop: the spike low."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    hc = I.rmax(c, p["pd"])
    wvf = 100.0 * (hc - l) / hc
    _, m, up = I.boll(wvf, 20, 2.0)
    rk = I._s(wvf).rolling(252).rank(pct=True).to_numpy() * 100.0
    spike = ((wvf >= up) | (wvf >= 0.85 * I.rmax(wvf, 50))) & (rk >= 80.0)
    L, sl = _vixfix(h, l, c, wvf, spike, 5)
    e = _ent(B, B.grid(L), np.zeros(B.shape, bool), extra=dict(sl=B.grid(sl)))
    return I.exits(ctx, e, stop=e["sl"])


# ================================================================================================ volume & order flow
@lux("L0280")
def l0280(ctx, p):
    """Value Area Reversion Signals (LuxAlgo), previous-day (PVA) signals, proxied: the previous session's value area from
    a time-at-price profile of its 1-minute bars (24 rows, 70%; the index has no volume). On tf bars today: after a close
    below VAL, within `maxb` (10) bars a bullish engulfing bar (up bar whose body engulfs the prior down bar's) closing
    back above VAL with expanding volume (bar ATM option volume above the bar before; none passes) -> CE; the mirror at
    VAH -> PE. No index exit."""
    B = ctx.bars(p["tf"])
    _, vah, val = _prev_day_va(ctx, 24, 0.70)
    VAH, VAL = _col(vah, B.nb), _col(val, B.nb)
    o, c = B.o, B.c
    po, pc = B.prev(o), B.prev(c)
    bull = (c > o) & (pc < po) & (o <= pc) & (c >= po)
    bear = (c < o) & (pc > po) & (o >= pc) & (c <= po)
    v = _barvol(ctx, B)
    vok = ~(v <= B.prev(v))
    below = (c < VAL).astype(float)
    above = (c > VAH).astype(float)
    n = p["maxb"]
    rb = np.zeros(B.shape, bool)
    ra = np.zeros(B.shape, bool)
    for k in range(1, n + 1):          # a breach within the last n bars of the same day
        rb[:, k:] |= below[:, :-k] > 0.5
        ra[:, k:] |= above[:, :-k] > 0.5
    L = rb & bull & (c > VAL) & vok
    S = ra & bear & (c < VAH) & vok
    return _ent(B, L, S)


@njit(cache=True)
def _svp(h, l, c, sh1, sh1b, sl1, sl1b, a, nbos, rows, va, sm):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    st, tg = np.full(n, np.nan), np.full(n, np.nan)
    trend = 0
    cu, cd = 0, 0
    bh, bl = np.nan, np.nan             # swing levels already broken
    pend, ppoc, pst, ptg = 0, np.nan, np.nan, np.nan
    for t in range(1, n):
        # a pending retracement entry fills on a touch of the POC (decided at this bar's close)
        if pend == 1 and l[t] <= ppoc:
            L[t], st[t], tg[t] = True, pst, ptg
            pend = 0
        elif pend == -1 and h[t] >= ppoc:
            S[t], st[t], tg[t] = True, pst, ptg
            pend = 0
        if sh1[t] == sh1[t] and c[t] > sh1[t] and sh1[t] != bh:
            bh = sh1[t]
            if trend == 1:
                cu += 1
            else:
                if trend == -1 and cd >= nbos and sl1b[t] >= 0 and a[t] == a[t]:
                    s0 = int(sl1b[t])
                    poc, vh, vl = _profile(h[s0:t + 1], l[s0:t + 1], rows, va)
                    pend, ppoc, pst, ptg = 1, poc, poc - sm * a[t], vh
                else:
                    pend = 0                 # a new CHoCH cancels a pending entry
                trend, cu, cd = 1, 0, 0
        elif sl1[t] == sl1[t] and c[t] < sl1[t] and sl1[t] != bl:
            bl = sl1[t]
            if trend == -1:
                cd += 1
            else:
                if trend == 1 and cu >= nbos and sh1b[t] >= 0 and a[t] == a[t]:
                    s0 = int(sh1b[t])
                    poc, vh, vl = _profile(h[s0:t + 1], l[s0:t + 1], rows, va)
                    pend, ppoc, pst, ptg = -1, poc, poc + sm * a[t], vl
                else:
                    pend = 0
                trend, cd, cu = -1, 0, 0
    return L, S, st, tg


@lux("L0281")
def l0281(ctx, p):
    """Structure Volume Profile Setups (LuxAlgo), proxied: confirmed swings (5 bars each side) on tf bars; a close through
    the last swing high is a BOS in an uptrend or a CHoCH out of a downtrend (mirror for lows). A bullish CHoCH after
    >= 2 consecutive bearish BOS builds a time-at-price profile (20 rows, 70%; the index has no volume) of the leg from
    the last swing low to the CHoCH bar; a later bar whose low touches its POC -> CE (pending until filled or a new
    CHoCH). Mirror -> PE. Index exits: target the value-area edge (VAH for CE, VAL for PE), stop POC -/+ 1.5 x ATR14
    (the page gives no ATR numbers; 1.5 chosen). HTF filter and gap skip off."""
    B = ctx.bars(p["tf"])
    h, l, c = B.fh, B.fl, B.fc
    sh1, sh1b, _, _, sl1, sl1b, _, _ = I.swings(h, l, p["swing"])
    a = I.atr(h, l, c, 14)
    L, S, st, tg = _svp(h, l, c, sh1, sh1b, sl1, sl1b, a, 2, 20, 0.70, 1.5)
    e = _ent(B, B.grid(L), B.grid(S), extra=dict(st=B.grid(st), tg=B.grid(tg)))
    return I.exits(ctx, e, stop=e["st"], tgt=e["tg"])


@njit(cache=True)
def _par(h, l, c, v, piv):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    rh, rl, rm = np.nan, np.nan, np.nan
    last = 0
    for t in range(2 * piv, n):
        j = t - piv
        ok = v[j] == v[j]
        if ok:
            for q in range(j - piv, j + piv + 1):
                if q != j and not (v[q] < v[j]):
                    ok = False
                    break
        if ok:
            rh, rl, rm = h[j], l[j], (h[j] + l[j]) / 2.0
            last = 0
        if rh == rh:
            if last != 0 and ((last == 1 and c[t] < rm) or (last == -1 and c[t] > rm)):
                last = 0
            if c[t] > rh and last != 1:
                L[t] = True
                last = 1
            elif c[t] < rl and last != -1:
                S[t] = True
                last = -1
    return L, S


@lux("L0289")
def l0289(ctx, p):
    """Peak Activity Range (LuxAlgo), Breakout mode, proxied: a volume pivot high (bar ATM option volume above the `piv`
    bars each side; known `piv` bars later) makes the spike candle's high / low a range; a tf close above the range high
    -> CE, below the low -> PE; after a signal a cross of the range midpoint resets it before another signal on the same
    side. The page gives no pivot length; 10 chosen. No index exit."""
    B = ctx.bars(p["tf"])
    v = _barvol(ctx, B).reshape(-1)
    L, S = _par(B.fh, B.fl, B.fc, v, p["piv"])
    return _ent(B, B.grid(L), B.grid(S))


@lux("L0294")
def l0294(ctx, p):
    """VWAP (LuxAlgo, session anchor, hlc3), proxied by the session TWAP of the 1-minute typical price: a tf close crossing
    above the line -> CE, below -> PE (the page's two alerts). Index exit: a close back across. At tf 5 this is R220's
    S069 with confirm_closes = 1."""
    B = ctx.bars(p["tf"])
    vw = ctx.twap[:, B.end]
    a, b = B.c > vw, B.c < vw
    L = a & ~(B.prev(a.astype(float)) > 0.5)
    S = b & ~(B.prev(b.astype(float)) > 0.5)
    e = _ent(B, L, S)
    return I.exits(ctx, e, flip=(B.c < vw, B.c > vw), B=B)


@lux("L0298")
def l0298(ctx, p):
    """POC Sweep Reclaim (LuxAlgo), proxied: each tf candle's POC = the time-weighted mean of its 1-minute typical prices
    (no index volume). A buyside sweep (the high above the previous candle's POC, the close not above it) followed by
    the next candle closing above that same POC -> CE (BSR); a sellside sweep then a close below -> PE (SSR).
    No index exit."""
    B = ctx.bars(p["tf"])
    poc = _tp_bar(ctx, B)
    P1 = B.prev(poc)                     # the previous candle's POC
    bsw = (B.h > P1) & (B.c <= P1)
    ssw = (B.l < P1) & (B.c >= P1)
    P2 = B.prev(poc, 2)
    L = (B.prev(bsw.astype(float)) > 0.5) & (B.c > P2)
    S = (B.prev(ssw.astype(float)) > 0.5) & (B.c < P2)
    return _ent(B, L, S)


@njit(cache=True)
def _vdu(c, rg, v, vm, rm, frac, exp_, win):
    n = len(c)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    q = -10 ** 9
    for t in range(1, n):
        if t - q <= win and v[t] == v[t] and vm[t] == vm[t] and v[t] >= exp_ * vm[t]:
            if c[t] > c[t - 1]:
                L[t] = True
                q = -10 ** 9
            elif c[t] < c[t - 1]:
                S[t] = True
                q = -10 ** 9
        if v[t] == v[t] and vm[t] == vm[t] and v[t] <= frac * vm[t] and rg[t] <= rm[t]:
            q = t
    return L, S


@lux("L0305")
def l0305(ctx, p):
    """Volume Dry-up (LuxAlgo), proxied by the bar's ATM option volume: a bar qualifies when its volume is <= 0.5 x the
    50-bar mean and its range <= the 50-bar mean range; within the next 5 bars an up close on >= 1.5 x mean volume ->
    CE (Bullish Expansion), a down close on it -> PE (Bearish Break); the first resolution only. No index exit."""
    B = ctx.bars(p["tf"])
    v = _barvol(ctx, B).reshape(-1)
    vm = I._s(v).rolling(p["base"], min_periods=p["base"] // 2).mean().to_numpy()
    rg = B.fh - B.fl
    L, S = _vdu(B.fc, rg, v, vm, I.sma(rg, p["base"]), 0.5, 1.5, 5)
    return _ent(B, B.grid(L), B.grid(S))


@lux("L0306")
def l0306(ctx, p):
    """Initial Balance Breakout Signals (LuxAlgo, auto = the first hour): the 09:15 - 10:14 high / low; the day's first tf
    close above it after 10:15 -> CE, below it -> PE (break and hold, continuation). Index stop: the IB's other side
    (the page's failed-break traverse). At tf 5 this is R220's S004 with its EMA and RSI filters off."""
    hh, ll = ctx.range_hl(0, p["ib_min"] - 1)
    B = ctx.bars(p["tf"])
    e = I.from_bars(B, B.c > hh[:, None], B.c < ll[:, None], lo=max(0, p["ib_min"]), hi=HI, first="day",
                    extra=dict(rh=_col(hh, B.nb), rl=_col(ll, B.nb)))
    return I.exits(ctx, e, stop=_side_levels(e, e["rl"], e["rh"]))


@njit(cache=True)
def _rule80(C, dO, vah, val, acc, last):
    nd = C.shape[0]
    side = np.zeros(nd, np.int64)
    row = np.full(nd, -1, np.int64)
    for d in range(nd):
        if not (vah[d] == vah[d]) or not (dO[d] == dO[d]):
            continue
        o = dO[d]
        if o > vah[d]:
            s = -1
        elif o < val[d]:
            s = 1
        else:
            continue
        run = 0
        for r in range(C.shape[1]):
            x = C[d, r]
            if not (x == x):
                continue
            if val[d] <= x <= vah[d]:
                run += 1
                if run >= acc:
                    if r <= last:
                        side[d], row[d] = s, r
                    break
            else:
                run = 0
    return side, row


@lux("L0315")
def l0315(ctx, p):
    """80% Rule (LuxAlgo), TPO weighting (the page's option for symbols without volume): the previous session's value
    area from a 25-row time-at-price profile of its 1-minute bars, 70% around the POC. Today opening above VAH (below
    VAL), then 1-minute closes back inside value held for `acc` (60) consecutive minutes -> PE (CE), at the minute that
    completes the acceptance, up to 14:29; one a day. Index exit: the target, the opposite value-area boundary."""
    _, vah, val = _prev_day_va(ctx, 25, 0.70)
    side, r = _rule80(ctx.C, ctx.dO, vah, val, int(p["acc"]), LAST)
    i = np.nonzero(side != 0)[0]
    e = I.Ev(i, r[i], side[i], None, (0, LAST))
    tg = np.where(side[i] > 0, vah[i], val[i])
    return I.exits(ctx, e, tgt=tg)


@lux("L0317")
def l0317(ctx, p):
    """Price Zone Oscillator (Khalil / Steckler, LuxAlgo) on tf closes: PZO = 100 x EMA(len) of (close if it rose, else
    -close) / EMA(len) of close; a cross above the bullish threshold +40 -> CE, below the bearish -40 -> PE.
    No index exit."""
    B = ctx.bars(p["tf"])
    c = B.fc
    sv = np.where(c > I.shift(c), c, -c)
    z = B.grid(100.0 * I.ema(sv, p["len"]) / I.ema(c, p["len"]))
    return _ent(B, I.cross_up(z, np.full(B.shape, 40.0), B), I.cross_dn(z, np.full(B.shape, -40.0), B))
