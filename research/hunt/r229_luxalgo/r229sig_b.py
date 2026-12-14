"""R229 slice b (PREREG.md): LuxAlgo Library, Trend and Momentum & Oscillators families. Plain-English notes, 14 Dec 2026.

Each function reads the INDEX only (NIFTY / SENSEX minutes built into tf-minute bars from 09:15, one continuous series
per index) and returns entries: an up signal buys the ATM CE, a down signal the ATM PE (the lead's simulator prices
them later; nothing here reads an option price). Common rules (PREREG): decisions at bar closes 09:30 - 14:30 (WIN);
an event fires on the bar it turns on; every bar-level series is causal (pivots are known only `s` bars after the
pivot bar; recursive filters read the past only).

Index exits: where the page states one (its exit average, a return to zero, an invalidation level, a price target)
that is used; otherwise, for a page that gives both a buy and a sell signal, the OPPOSITE signal is the item's own
exit (PREREG: "the opposite signal"). Defaults are the page's; where a page gives no number, the docstring says which
number was fixed and why.
"""
from __future__ import annotations

import numpy as np
from numba import njit

import r220ind as I
from r220ind import LAST, N, dec  # noqa: F401
from r229sig import WIN, lux


# ================================================================================================ small helpers
def _B(ctx, p):
    return ctx.bars(int(p["tf"]))


def _lv(B, v):
    return np.full(B.shape, float(v))


def _go(ctx, B, L, S, exitL=None, exitS=None, stop=None, tgt=None, extra=None):
    """Entries at bar closes in WIN where L / S hold; the index exit is (exitL, exitS) on bars (default: the opposite
    signal), plus optional per-entry index stop / target levels taken from `extra` names."""
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], extra=extra)
    if exitL is None:
        exitL, exitS = S, L
    kw = {}
    if stop is not None:
        kw["stop"] = np.where(e["side"] > 0, e[stop[0]], e[stop[1]]) if len(e) else np.zeros(0)
    if tgt is not None:
        kw["tgt"] = np.where(e["side"] > 0, e[tgt[0]], e[tgt[1]]) if len(e) else np.zeros(0)
    return I.exits(ctx, e, flip=(np.asarray(exitL, bool), np.asarray(exitS, bool)), B=B, **kw)


def _rsum(x, n):
    return I._s(x).rolling(n).sum().to_numpy()


def _tr(h, l, c):
    return I.true_range(h, l, c)


def _stoch_raw(x, hh, ll):
    with np.errstate(all="ignore"):
        rng = hh - ll
        return np.where(rng > 0, 100.0 * (x - ll) / rng, np.nan)


@njit(cache=True)
def _pivots(h, l, s):
    """Pivot lows / highs on the flat series: pl[i] = j when bar j = i - s is a pivot low (its low <= the lows of
    j-s..j+s), known at bar i; ppl[i] = the previous pivot low's bar (-1 none). Same for highs."""
    n = len(h)
    pl = np.full(n, -1, np.int64)
    ppl = np.full(n, -1, np.int64)
    ph = np.full(n, -1, np.int64)
    pph = np.full(n, -1, np.int64)
    lastL, lastH = -1, -1
    for i in range(n):
        j = i - s
        if j - s < 0:
            continue
        okL = l[j] == l[j]
        okH = h[j] == h[j]
        for q in range(j - s, j + s + 1):
            if not (l[q] >= l[j]):
                okL = False
            if not (h[q] <= h[j]):
                okH = False
        if okL:
            pl[i] = j
            ppl[i] = lastL
            lastL = j
        if okH:
            ph[i] = j
            pph[i] = lastH
            lastH = j
    return pl, ppl, ph, pph


@njit(cache=True)
def _between(x, j1, j2, want_max):
    """max (or min) of x[j1..j2] for each pair (j1 < 0: NaN)."""
    out = np.full(len(j1), np.nan)
    for k in range(len(j1)):
        if j1[k] < 0 or j2[k] < j1[k]:
            continue
        v = x[j1[k]]
        for q in range(j1[k], j2[k] + 1):
            if want_max:
                if x[q] > v:
                    v = x[q]
            else:
                if x[q] < v:
                    v = x[q]
        out[k] = v
    return out


def _pairs(fh, fl, s, maxgap):
    """The two latest pivots per side at each confirmation bar, with their gap check."""
    pl, ppl, ph, pph = _pivots(fh, fl, s)
    okL = (pl >= 0) & (ppl >= 0) & (pl - ppl <= maxgap)
    okH = (ph >= 0) & (pph >= 0) & (ph - pph <= maxgap)
    return pl, ppl, ph, pph, okL, okH


def _at(x, j):
    """x[j] where j >= 0, else NaN."""
    out = np.full(len(j), np.nan)
    m = j >= 0
    out[m] = np.asarray(x, float)[j[m]]
    return out


@njit(cache=True)
def _pending(det, lvl, inv, trig, chk, sign, win):
    """A detection at bar i arms a trigger level lvl[i] and an invalidation level inv[i] for `win` bars (bar i
    included). sign +1: fires at the first bar with trig > lvl; cancelled when chk < inv. sign -1: mirrored. A newer
    detection replaces the armed one. Returns the fire bars (bool)."""
    n = len(det)
    out = np.zeros(n, np.bool_)
    armed = False
    L, V, end = 0.0, 0.0, -1
    for i in range(n):
        if det[i]:
            armed = True
            L, V, end = lvl[i], inv[i], i + win
        if not armed:
            continue
        if i > end:
            armed = False
            continue
        if sign > 0:
            if chk[i] < V:
                armed = False
                continue
            if trig[i] > L:
                out[i] = True
                armed = False
        else:
            if chk[i] > V:
                armed = False
                continue
            if trig[i] < L:
                out[i] = True
                armed = False
    return out


@njit(cache=True)
def _ssf(x, period):
    """Ehlers' 2-pole SuperSmoother."""
    n = len(x)
    out = np.full(n, np.nan)
    a1 = np.exp(-1.414 * np.pi / period)
    b1 = 2.0 * a1 * np.cos(1.414 * np.pi / period)
    c2, c3 = b1, -a1 * a1
    c1 = 1.0 - c2 - c3
    f1, f2, p1 = np.nan, np.nan, np.nan
    for i in range(n):
        v = x[i]
        if not (v == v):
            continue
        if not (p1 == p1) or not (f2 == f2):
            f = v
        else:
            f = c1 * (v + p1) / 2.0 + c2 * f1 + c3 * f2
        out[i] = f
        f2 = f1 if f1 == f1 else f
        f1 = f
        p1 = v
    return out


# ================================================================================================ trend family
@lux("L0110")
def l0110(ctx, p):
    """Vortex Indicator (len 14) on tf bars: VI+ = sum |high - previous low| / sum true range, VI- = sum |low -
    previous high| / sum true range over `len` bars. VI+ crossing above VI- -> CE, below -> PE. Index exit: the
    opposite cross."""
    B = _B(ctx, p)
    n = int(p["len"])
    tr = _rsum(_tr(B.fh, B.fl, B.fc), n)
    with np.errstate(all="ignore"):
        vp = B.grid(_rsum(np.abs(B.fh - I.shift(B.fl)), n) / tr)
        vm = B.grid(_rsum(np.abs(B.fl - I.shift(B.fh)), n) / tr)
    return _go(ctx, B, I.cross_up(vp, vm, B), I.cross_dn(vp, vm, B))


# ================================================================================================ RSI family
@njit(cache=True)
def _failswing(r, pl, ph, ob, os_, strict):
    """Wilder's failure swing as a state machine on RSI pivots (pl / ph: the pivot bar confirmed at each bar, -1 none).
    Bull: a pivot low under os_ (state 1), then a pivot high - the fail point (state 2), then a higher pivot low at or
    above os_ (state 3, armed); RSI above the fail point fires. strict: RSI back under os_ from state 2 on restarts.
    Bear mirrored."""
    n = len(r)
    bull = np.zeros(n, np.bool_)
    bear = np.zeros(n, np.bool_)
    sb, fb, lb = 0, 0.0, 0.0
    ss, fs, hs = 0, 0.0, 0.0
    for i in range(n):
        x = r[i]
        if not (x == x):
            continue
        # ---- bull
        if ph[i] >= 0 and (sb == 1 or sb == 2):
            sb, fb = 2, r[ph[i]]
        if pl[i] >= 0:
            v = r[pl[i]]
            if v < os_:
                sb, lb = 1, v
            elif sb == 2 and v > lb:
                sb = 3
        if strict and sb >= 2 and x < os_:
            sb = 0
        if sb == 3 and x > fb:
            bull[i] = True
            sb = 0
        # ---- bear
        if pl[i] >= 0 and (ss == 1 or ss == 2):
            ss, fs = 2, r[pl[i]]
        if ph[i] >= 0:
            v = r[ph[i]]
            if v > ob:
                ss, hs = 1, v
            elif ss == 2 and v < hs:
                ss = 3
        if strict and ss >= 2 and x > ob:
            ss = 0
        if ss == 3 and x < fs:
            bear[i] = True
            ss = 0
    return bull, bear


@lux("L0129")
def l0129(ctx, p):
    """RSI Failure Swing (RSI 14, 70 / 30, swing strength 3, strict pullback rule) on tf bars, read on confirmed RSI
    swings (a swing is known 3 bars after it): Bull FS = an RSI swing low under 30, a swing high (the fail point), a
    higher swing low that stays at or above 30, then RSI breaking above the fail point -> CE. Bear FS mirrored -> PE.
    Strict: RSI back inside the extreme zone after the first leg voids the setup. Index exit: the opposite signal.
    (L0177 Oscillator Swing Failure, RSI default, is merged here.)"""
    B = _B(ctx, p)
    r = I.rsi(B.fc, int(p["len"]))
    pl, _, ph, _ = _pivots(r, r, int(p["swing"]))
    bu, be = _failswing(r, pl, ph, float(p["ob"]), float(p["os"]), True)
    return _go(ctx, B, B.grid(bu), B.grid(be))


def _div_core(B, osc, s, maxgap):
    """Price pivots (s each side) with the oscillator read at the pivot bars."""
    pl, ppl, ph, pph, okL, okH = _pairs(B.fh, B.fl, s, maxgap)
    l2, l1 = _at(B.fl, pl), _at(B.fl, ppl)
    h2, h1 = _at(B.fh, ph), _at(B.fh, pph)
    oL2, oL1 = _at(osc, pl), _at(osc, ppl)
    oH2, oH1 = _at(osc, ph), _at(osc, pph)
    return dict(pl=pl, ppl=ppl, ph=ph, pph=pph, okL=okL, okH=okH, l2=l2, l1=l1, h2=h2, h1=h1, oL2=oL2, oL1=oL1,
                oH2=oH2, oH1=oH1)


@lux("L0130")
def l0130(ctx, p):
    """Divergence Variants & Confirmation (RSI 14; pivots 5 / 5; max 60 bars between swings; equal-extreme tolerance
    0.25 x ATR14; Regular, Hidden and Exaggerated on; Structure Break confirmation within 30 bars) on tf bars. At a
    confirmed price swing low (known 5 bars later) compared with the previous one: regular bull = a lower low (by more
    than the tolerance) with a higher RSI; exaggerated = an equal low (within the tolerance) with a higher RSI; hidden =
    a higher low with a lower RSI. The divergence is confirmed when a close goes above the highest high between the two
    swing lows within 30 bars (that bar -> CE); it fails on a close below the second swing low. Bear mirrored -> PE.
    Index exit: the opposite confirmed signal."""
    B = _B(ctx, p)
    s, mg = int(p["pivot"]), int(p["maxgap"])
    r = I.rsi(B.fc, int(p["len"]))
    D = _div_core(B, r, s, mg)
    tol = float(p["tol"]) * _at(I.atr(B.fh, B.fl, B.fc, 14), np.where(D["pl"] >= 0, D["pl"], -1))
    tolH = float(p["tol"]) * _at(I.atr(B.fh, B.fl, B.fc, 14), np.where(D["ph"] >= 0, D["ph"], -1))
    with np.errstate(invalid="ignore"):
        dl = D["l2"] - D["l1"]
        bull = D["okL"] & (((dl < -tol) & (D["oL2"] > D["oL1"])) | ((np.abs(dl) <= tol) & (D["oL2"] > D["oL1"]))
                           | ((dl > tol) & (D["oL2"] < D["oL1"])))
        dh = D["h2"] - D["h1"]
        bear = D["okH"] & (((dh > tolH) & (D["oH2"] < D["oH1"])) | ((np.abs(dh) <= tolH) & (D["oH2"] < D["oH1"]))
                           | ((dh < -tolH) & (D["oH2"] > D["oH1"])))
    midH = _between(B.fh, D["ppl"], D["pl"], True)
    midL = _between(B.fl, D["pph"], D["ph"], False)
    w = int(p["confirm"])
    L = _pending(bull, midH, D["l2"], B.fc, B.fc, 1, w)
    S = _pending(bear, midL, D["h2"], B.fc, B.fc, -1, w)
    return _go(ctx, B, B.grid(L), B.grid(S))


@lux("L0131")
def l0131(ctx, p):
    """Hidden Divergence (RSI 14; pivots 5 / 5; max 60 bars; Structure trend filter) on tf bars. At a confirmed price
    swing low (known 5 bars later): a higher low than the previous swing low while RSI at it is lower, with the last two
    confirmed swing highs making a higher high -> CE (Hidden Bull). Mirror (a lower high with a higher RSI, after a
    lower low) -> PE. Index exit: the invalidation level - a 1-minute close below the anchoring (second) swing low (CE)
    / above the swing high (PE)."""
    B = _B(ctx, p)
    s = int(p["pivot"])
    r = I.rsi(B.fc, int(p["len"]))
    D = _div_core(B, r, s, int(p["maxgap"]))
    sh1, _, sh2, _, sl1, _, sl2, _ = I.swings(B.fh, B.fl, s)
    with np.errstate(invalid="ignore"):
        L = D["okL"] & (D["l2"] > D["l1"]) & (D["oL2"] < D["oL1"]) & (sh1 > sh2)
        S = D["okH"] & (D["h2"] < D["h1"]) & (D["oH2"] > D["oH1"]) & (sl1 < sl2)
    return _go(ctx, B, B.grid(L), B.grid(S), exitL=np.zeros(B.shape, bool), exitS=np.zeros(B.shape, bool),
               stop=("inv_l", "inv_h"), extra=dict(inv_l=B.grid(D["l2"]), inv_h=B.grid(D["h2"])))


@lux("L0133")
def l0133(ctx, p):
    """RSI-2 (RSI 2; 90 / 10; 1 reading; trend filter SMA 200; exit average SMA 5) on tf bars: RSI2 closes below 10
    with the close above the 200-bar SMA -> CE (long setup); above 90 with the close below the SMA -> PE. A new setup
    is marked only once the previous one has resolved (this rule is kept on the continuous series). Index exit: the
    first close back above the 5-bar SMA (CE) / below it (PE)."""
    B = _B(ctx, p)
    r = I.rsi(B.fc, int(p["len"]))
    ma = I.sma(B.fc, int(p["trend"]))
    ex = I.sma(B.fc, int(p["exit"]))
    with np.errstate(invalid="ignore"):
        Lc = (r < p["os"]) & (B.fc > ma)
        Sc = (r > p["ob"]) & (B.fc < ma)
        L, S = _setups(Lc, Sc, B.fc > ex, B.fc < ex)
    with np.errstate(invalid="ignore"):
        xl, xs = B.grid(B.fc > ex), B.grid(B.fc < ex)
    return _go(ctx, B, B.grid(L), B.grid(S), exitL=xl, exitS=xs)


@njit(cache=True)
def _setups(Lc, Sc, xL, xS):
    """Setups that need the previous one resolved: a long setup marks only while flat; it resolves on xL."""
    n = len(Lc)
    L = np.zeros(n, np.bool_)
    S = np.zeros(n, np.bool_)
    pos = 0
    for i in range(n):
        if pos > 0 and xL[i]:
            pos = 0
            continue
        if pos < 0 and xS[i]:
            pos = 0
            continue
        if pos == 0:
            if Lc[i]:
                L[i] = True
                pos = 1
            elif Sc[i]:
                S[i] = True
                pos = -1
    return L, S


@lux("L0139")
def l0139(ctx, p):
    """Traders Dynamic Index (RSI 13; price line SMA 2; signal line SMA 7) on tf bars: the price line crossing above
    the signal line -> CE, below -> PE (the classic cue; filtered = 1 demands both lines above 50 for CE / below 50 for
    PE). Index exit: the opposite cross."""
    B = _B(ctx, p)
    r = I.rsi(B.fc, int(p["len"]))
    pl_ = B.grid(I.sma(r, int(p["price"])))
    sg = B.grid(I.sma(r, int(p["signal"])))
    L, S = I.cross_up(pl_, sg, B), I.cross_dn(pl_, sg, B)
    xL, xS = S.copy(), L.copy()
    if p.get("filtered"):
        L &= (pl_ > 50) & (sg > 50)
        S &= (pl_ < 50) & (sg < 50)
    return _go(ctx, B, L, S, exitL=xL, exitS=xS)


@lux("L0158")
def l0158(ctx, p):
    """Relative Momentum Index (momentum 5; Wilder smoothing 14; 80 / 20) on tf bars: RMI = 100 x RMA(up moves) /
    (RMA(up) + RMA(down)), a move being close - close 5 bars back. The zone exits are the signals: RMI crossing back
    above 20 -> CE, back below 80 -> PE. Index exit: the opposite zone exit."""
    B = _B(ctx, p)
    m = B.fc - I.shift(B.fc, int(p["mom"]))
    n = int(p["len"])
    up, dn = I.rma(np.where(m > 0, m, 0.0), n), I.rma(np.where(m < 0, -m, 0.0), n)
    with np.errstate(all="ignore"):
        rmi = B.grid(np.where(np.isfinite(m), 100.0 * up / (up + dn), np.nan))
    return _go(ctx, B, I.cross_up(rmi, _lv(B, p["os"]), B), I.cross_dn(rmi, _lv(B, p["ob"]), B))


@lux("L0163")
def l0163(ctx, p):
    """Intraday Momentum Index (14; 70 / 30) on tf bars: IMI = 100 x the sum of up bodies (close - open) / the sum of
    all bodies over 14 bars. The curl back through a band is the signal: IMI crossing back above 30 -> CE, back below
    70 -> PE. Index exit: the opposite curl."""
    B = _B(ctx, p)
    n = int(p["len"])
    b = B.fc - B.fo
    g, ls = _rsum(np.where(b > 0, b, 0.0), n), _rsum(np.where(b < 0, -b, 0.0), n)
    with np.errstate(all="ignore"):
        imi = B.grid(100.0 * g / (g + ls))
    return _go(ctx, B, I.cross_up(imi, _lv(B, p["os"]), B), I.cross_dn(imi, _lv(B, p["ob"]), B))


@lux("L0164")
def l0164(ctx, p):
    """Cardwell Positive / Negative Reversals (RSI 14; swing pivots 5; max 60 bars; mid-range swings only, 70 / 30;
    trend filter SMA 200) on tf bars, at a confirmed price swing (known 5 bars after it): Positive Reversal = a higher
    low in price with a lower RSI low, both RSI lows between 30 and 70, and the second swing's close above the 200-bar
    SMA -> CE. Negative Reversal mirrored -> PE. Index target (Cardwell's minimum objective): CE: second low + (the
    highest high between the lows - the first low); PE mirrored. Index exit: that target only."""
    B = _B(ctx, p)
    s = int(p["pivot"])
    r = I.rsi(B.fc, int(p["len"]))
    D = _div_core(B, r, s, int(p["maxgap"]))
    sma = I.sma(B.fc, int(p["trend"]))
    cL2, cH2 = _at(B.fc, D["pl"]), _at(B.fc, D["ph"])
    sL2, sH2 = _at(sma, D["pl"]), _at(sma, D["ph"])
    ob, os_ = float(p["ob"]), float(p["os"])
    with np.errstate(invalid="ignore"):
        L = (D["okL"] & (D["l2"] > D["l1"]) & (D["oL2"] < D["oL1"]) & (D["oL1"] > os_) & (D["oL1"] < ob)
             & (D["oL2"] > os_) & (D["oL2"] < ob) & (cL2 > sL2))
        S = (D["okH"] & (D["h2"] < D["h1"]) & (D["oH2"] > D["oH1"]) & (D["oH1"] > os_) & (D["oH1"] < ob)
             & (D["oH2"] > os_) & (D["oH2"] < ob) & (cH2 < sH2))
    X = _between(B.fh, D["ppl"], D["pl"], True)
    Y = _between(B.fl, D["pph"], D["ph"], False)
    tl = D["l2"] + (X - D["l1"])
    ts = D["h2"] - (D["h1"] - Y)
    z = np.zeros(B.shape, bool)
    return _go(ctx, B, B.grid(L), B.grid(S), exitL=z, exitS=z, tgt=("tg_l", "tg_s"),
               extra=dict(tg_l=B.grid(tl), tg_s=B.grid(ts)))


@lux("L0178")
def l0178(ctx, p):
    """Relative Strength Index (14; 70 / 30) on tf bars: the cross back inside the band is the classic trigger - RSI
    crossing back above 30 -> CE, back below 70 -> PE. Index exit: the opposite trigger. (R220's S052 has the same entry
    with a 10-bar index stop; this is the page's version without it. L0160 RSI Bands is merged here.)"""
    B = _B(ctx, p)
    r = B.grid(I.rsi(B.fc, int(p["len"])))
    return _go(ctx, B, I.cross_up(r, _lv(B, p["os"]), B), I.cross_dn(r, _lv(B, p["ob"]), B))


@njit(cache=True)
def _laguerre(x, g):
    n = len(x)
    out = np.full(n, np.nan)
    l0 = l1 = l2 = l3 = np.nan
    for i in range(n):
        v = x[i]
        if not (v == v):
            continue
        if not (l0 == l0):
            l0 = l1 = l2 = l3 = v
        a0 = (1 - g) * v + g * l0
        a1 = -g * a0 + l0 + g * l1
        a2 = -g * a1 + l1 + g * l2
        a3 = -g * a2 + l2 + g * l3
        cu = max(a0 - a1, 0.0) + max(a1 - a2, 0.0) + max(a2 - a3, 0.0)
        cd = max(a1 - a0, 0.0) + max(a2 - a1, 0.0) + max(a3 - a2, 0.0)
        out[i] = cu / (cu + cd) if cu + cd > 0 else (out[i - 1] if i > 0 else 0.5)
        l0, l1, l2, l3 = a0, a1, a2, a3
    return out


@lux("L0180")
def l0180(ctx, p):
    """Laguerre RSI (gamma 0.5; 0.8 / 0.2) on tf bars (Ehlers' four-stage Laguerre cascade): the threshold exits carry
    the signals - LRSI recovering up through 0.2 -> CE (the Oversold Recovery), dropping back below 0.8 -> PE (the
    advance-exhaustion cue). Index exit: the opposite signal."""
    B = _B(ctx, p)
    lr = B.grid(_laguerre(B.fc, float(p["gamma"])))
    return _go(ctx, B, I.cross_up(lr, _lv(B, p["os"]), B), I.cross_dn(lr, _lv(B, p["ob"]), B))


@njit(cache=True)
def _pctrank(x, n):
    """TradingView percentrank: % of the previous n values <= the current one."""
    m = len(x)
    out = np.full(m, np.nan)
    for i in range(n, m):
        v = x[i]
        if not (v == v):
            continue
        k, ok = 0, True
        for q in range(i - n, i):
            if not (x[q] == x[q]):
                ok = False
                break
            if x[q] <= v:
                k += 1
        if ok:
            out[i] = 100.0 * k / n
    return out


@njit(cache=True)
def _streak(c):
    m = len(c)
    out = np.zeros(m)
    s = 0.0
    for i in range(1, m):
        if c[i] > c[i - 1]:
            s = s + 1 if s > 0 else 1.0
        elif c[i] < c[i - 1]:
            s = s - 1 if s < 0 else -1.0
        else:
            s = 0.0
        out[i] = s
    return out


@lux("L0196")
def l0196(ctx, p):
    """Connors RSI (RSI 3; streak RSI 2; percent rank 100; 90 / 10) on tf bars: CRSI = mean of RSI3(close), RSI2(the
    up / down close streak) and the percent rank of the one-bar change over 100 bars. CRSI dropping below 10 -> CE
    (the mean-reversion long), rising above 90 -> PE. Index exit: the crossing back out of the extreme band (CE: CRSI
    back above 10; PE: back below 90), the snap-back the trade was for."""
    B = _B(ctx, p)
    c = B.fc
    r1 = I.rsi(c, int(p["rsi"]))
    r2 = I.rsi(_streak(c), int(p["streak"]))
    roc = 100.0 * (c / I.shift(c) - 1.0)
    pr = _pctrank(np.nan_to_num(roc, nan=np.nan), int(p["rank"]))
    cr = B.grid((r1 + r2 + pr) / 3.0)
    os_, ob = _lv(B, p["os"]), _lv(B, p["ob"])
    return _go(ctx, B, I.cross_dn(cr, os_, B), I.cross_up(cr, ob, B), exitL=I.cross_up(cr, os_, B),
               exitS=I.cross_dn(cr, ob, B))


# ================================================================================================ stochastic family
def _dss(B, n1, s1, n2, s2):
    """Bressert two-pass double stochastic: EMA(s1) of the raw stochastic of close in the high / low range (n1), then
    the stochastic of that line within its own n2-bar range, EMA(s2)."""
    k1 = I.ema(_stoch_raw(B.fc, I.rmax(B.fh, n1), I.rmin(B.fl, n1)), s1)
    k2 = _stoch_raw(k1, I.rmax(k1, n2), I.rmin(k1, n2))
    return I.ema(k2, s2)


def _hooks(B, d, os_, ob, strict):
    d1, d2 = B.prev(d), B.prev(d, 2)
    with np.errstate(invalid="ignore"):
        lo = (d1 < os_) if strict else (d1 <= os_)
        hi = (d1 > ob) if strict else (d1 >= ob)
        L = (d > d1) & (d1 < d2) & lo
        S = (d < d1) & (d1 > d2) & hi
    return L, S


@lux("L0181")
def l0181(ctx, p):
    """Double Stochastic (Bressert two-pass; first length 10, EMA 3; second length 10, EMA 3; 80 / 20) on tf bars: a
    trough at or below 20 (the line turns up after falling) -> CE; a crest at or above 80 (turns down after rising)
    -> PE. Index exit: the opposite turn."""
    B = _B(ctx, p)
    d = B.grid(_dss(B, int(p["n1"]), int(p["s1"]), int(p["n2"]), int(p["s2"])))
    L, S = _hooks(B, d, p["os"], p["ob"], False)
    return _go(ctx, B, L, S)


@lux("L0194")
def l0194(ctx, p):
    """DSS Bressert (stochastic 13, second pass 13, EMA smoothing 8; 80 / 20) on tf bars: the bullish hook - DSS turns
    back up from below 20 (the previous bar was a trough under 20) -> CE; the bearish hook from above 80 -> PE. Index
    exit: the opposite hook."""
    B = _B(ctx, p)
    d = B.grid(_dss(B, int(p["n1"]), int(p["sm"]), int(p["n2"]), int(p["sm"])))
    L, S = _hooks(B, d, p["os"], p["ob"], True)
    return _go(ctx, B, L, S)


def _weekly_ema(ctx, n):
    """EMA(n) of weekly closes, as of each day using COMPLETED weeks only (the developing week is left out)."""
    from datetime import date
    wk = np.array([date.fromordinal(int(d)).isocalendar()[:2] for d in ctx.days])
    key = wk[:, 0] * 100 + wk[:, 1]
    out = np.full(ctx.nd, np.nan)
    closes, cur, last = [], None, np.nan
    e = np.nan
    a = 2.0 / (n + 1)
    for i in range(ctx.nd):
        if cur is not None and key[i] != cur:
            if np.isfinite(last):
                closes.append(last)
                e = last if not np.isfinite(e) else a * last + (1 - a) * e
        cur = key[i]
        out[i] = e if len(closes) >= n else np.nan
        if np.isfinite(ctx.dC[i]):
            last = ctx.dC[i]
    return out


@lux("L0182")
def l0182(ctx, p):
    """Stochastic Pop (%K 14, smoothing 1; 80 / 20; ADX 14 under 20; higher-timeframe EMA 20 on weekly closes) on tf
    bars: %K crossing above 80 while ADX < 20 and the close is above the weekly EMA -> CE (Bullish Pop); %K crossing
    below 20 with ADX < 20 and the close below the weekly EMA -> PE (Bearish Drop). The weekly EMA uses completed weeks
    only (htf 0 switches the filter off). Index exit: %K hooking back through its threshold (CE: back below 80; PE:
    back above 20)."""
    B = _B(ctx, p)
    n = int(p["klen"])
    k = _stoch_raw(B.fc, I.rmax(B.fh, n), I.rmin(B.fl, n))
    if int(p["ksm"]) > 1:
        k = I.sma(k, int(p["ksm"]))
    k = B.grid(k)
    ax = B.grid(I.adx(B.fh, B.fl, B.fc, int(p["adx_len"]))[2])
    ub, lb = _lv(B, p["ub"]), _lv(B, p["lb"])
    with np.errstate(invalid="ignore"):
        L = I.cross_up(k, ub, B) & (ax < p["adx_max"])
        S = I.cross_dn(k, lb, B) & (ax < p["adx_max"])
        if int(p["htf"]):
            w = _weekly_ema(ctx, int(p["htf"]))[:, None]
            L &= B.c > w
            S &= B.c < w
    return _go(ctx, B, L, S, exitL=I.cross_dn(k, ub, B), exitS=I.cross_up(k, lb, B))


@lux("L0183")
def l0183(ctx, p):
    """Stochastic RSI (RSI 14; stochastic 14; %K 3; %D 3; 80 / 20) on tf bars: %K crossing above %D with %D under 20
    (the standard long trigger, from oversold) -> CE; %K crossing below %D with %D above 80 -> PE. Index exit: the
    opposite signal. (L0195 Oscillator of Oscillator, RSI 14 / 14 / 3 / 3 by default, is merged here.)"""
    B = _B(ctx, p)
    r = I.rsi(B.fc, int(p["rsi"]))
    n = int(p["stoch"])
    raw = _stoch_raw(r, I.rmax(r, n), I.rmin(r, n))
    K = I.sma(raw, int(p["k"]))
    D = I.sma(K, int(p["d"]))
    K, D = B.grid(K), B.grid(D)
    with np.errstate(invalid="ignore"):
        L = I.cross_up(K, D, B) & (D < p["os"])
        S = I.cross_dn(K, D, B) & (D > p["ob"])
    return _go(ctx, B, L, S)


# ================================================================================================ MACD family
@lux("L0143")
def l0143(ctx, p):
    """Impulse MACD (length 34, signal 9; hlc3) on tf bars: hi / lo = Wilder averages of the high / low, mi = a
    zero-lag EMA (EMA + (EMA - EMA of EMA)) of hlc3; the impulse line is mi - hi above the band, mi - lo below it, 0
    inside. Ignition - the first print off zero - is the signal: the line turning positive -> CE, negative -> PE. Index
    exit: the return to zero (price back inside its smoothed range: stand aside)."""
    B = _B(ctx, p)
    n = int(p["len"])
    hlc3 = (B.fh + B.fl + B.fc) / 3.0
    hi, lo = I.rma(B.fh, n), I.rma(B.fl, n)
    e1 = I.ema(hlc3, n)
    mi = e1 + (e1 - I.ema(e1, n))
    with np.errstate(invalid="ignore"):
        md = np.where(mi > hi, mi - hi, np.where(mi < lo, mi - lo, 0.0))
        md = np.where(np.isfinite(mi) & np.isfinite(hi), md, np.nan)
        md = B.grid(md)
        L, S = I.turn_on(md > 0, B), I.turn_on(md < 0, B)
        return _go(ctx, B, L, S, exitL=md <= 0, exitS=md >= 0)


@lux("L0144")
def l0144(ctx, p):
    """MACD-V (12 / 26; ATR 26; signal 9; neutral zone +/-50) on tf bars: MACD-V = 100 x (EMA12 - EMA26) / ATR26,
    signal = its EMA 9. A signal-line cross OUTSIDE the neutral zone is the higher-conviction event: MACD-V crossing
    above its signal with |MACD-V| > 50 -> CE, crossing below with |MACD-V| > 50 -> PE. Index exit: the opposite
    signal."""
    B = _B(ctx, p)
    with np.errstate(all="ignore"):
        m = 100.0 * (I.ema(B.fc, int(p["fast"])) - I.ema(B.fc, int(p["slow"]))) / I.atr(B.fh, B.fl, B.fc, int(p["atr"]))
    s = I.ema(m, int(p["signal"]))
    m, s = B.grid(m), B.grid(s)
    with np.errstate(invalid="ignore"):
        out = np.abs(m) > p["neutral"]
        return _go(ctx, B, I.cross_up(m, s, B) & out, I.cross_dn(m, s, B) & out)


# ================================================================================================ other oscillators
@lux("L0132")
def l0132(ctx, p):
    """Pretty Good Oscillator (89; EMA of true range; +3 / -3) on tf bars: PGO = (close - SMA89) / EMA89(true range).
    Crossing above +3 -> CE (the bullish breakout), below -3 -> PE. Index exit: the zero cross back (CE: PGO under 0;
    PE: over 0)."""
    B = _B(ctx, p)
    n = int(p["len"])
    with np.errstate(all="ignore"):
        g = B.grid((B.fc - I.sma(B.fc, n)) / I.ema(_tr(B.fh, B.fl, B.fc), n))
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(g, _lv(B, p["up"]), B), I.cross_dn(g, _lv(B, p["dn"]), B),
                   exitL=g < 0, exitS=g > 0)


@lux("L0138")
def l0138(ctx, p):
    """Wave Trend Oscillator (hlc3; channel 10; average 21; signal 4; +/-53) on tf bars: esa = EMA10(hlc3), d =
    EMA10(|hlc3 - esa|), ci = (hlc3 - esa) / (0.015 d), WT1 = EMA21(ci), WT2 = SMA4(WT1). WT1 crossing above WT2 with
    both below -53 -> CE; crossing below with both above +53 -> PE (the extreme crosses). Index exit: the opposite
    extreme cross."""
    B = _B(ctx, p)
    ap = (B.fh + B.fl + B.fc) / 3.0
    n = int(p["chan"])
    esa = I.ema(ap, n)
    d = I.ema(np.abs(ap - esa), n)
    with np.errstate(all="ignore"):
        ci = (ap - esa) / (0.015 * d)
    w1 = I.ema(ci, int(p["avg"]))
    w2 = I.sma(w1, int(p["sig"]))
    w1, w2 = B.grid(w1), B.grid(w2)
    with np.errstate(invalid="ignore"):
        L = I.cross_up(w1, w2, B) & (w1 < -p["lvl"]) & (w2 < -p["lvl"])
        S = I.cross_dn(w1, w2, B) & (w1 > p["lvl"]) & (w2 > p["lvl"])
    return _go(ctx, B, L, S)


@lux("L0149")
def l0149(ctx, p):
    """Center of Gravity (length 10; hl2; centred on zero) on tf bars: CG = -sum((i+1) x p[t-i]) / sum(p[t-i]) +
    (N+1)/2 over i = 0..N-1; the trigger is CG one bar back. CG crossing above the trigger -> CE (cycle trough cue),
    below -> PE. Index exit: the opposite cross."""
    B = _B(ctx, p)
    n = int(p["len"])
    hl2 = (B.fh + B.fl) / 2.0
    num = np.zeros(len(hl2))
    for i in range(n):
        num += (i + 1) * I.shift(hl2, i) if i else hl2
    den = _rsum(hl2, n)
    with np.errstate(all="ignore"):
        cg = -num / den + (n + 1) / 2.0
    cg = np.where(np.isfinite(den), cg, np.nan)
    g, t = B.grid(cg), B.grid(I.shift(cg))
    return _go(ctx, B, I.cross_up(g, t, B), I.cross_dn(g, t, B))


@lux("L0152")
def l0152(ctx, p):
    """Inverse Fisher Transform (RSI 5; scale 0.1; WMA 9; thresholds +/-0.5) on tf bars: IFT = tanh(WMA9(0.1 x (RSI5 -
    50))). Crossing up through -0.5 -> CE (the conventional buy trigger), down through +0.5 -> PE. Index exit: the
    opposite trigger."""
    B = _B(ctx, p)
    v = I.wma(float(p["scale"]) * (I.rsi(B.fc, int(p["len"])) - 50.0), int(p["smooth"]))
    f = B.grid(np.tanh(v))
    return _go(ctx, B, I.cross_up(f, _lv(B, -p["thr"]), B), I.cross_dn(f, _lv(B, p["thr"]), B))


@njit(cache=True)
def _stc(m, n, fac):
    """Schaff Trend Cycle: two stochastic passes of the MACD line over n bars, each smoothed recursively by fac."""
    k = len(m)
    out = np.full(k, np.nan)
    f1, pf, f2, pff = np.nan, np.nan, np.nan, np.nan
    pfs = np.full(k, np.nan)
    for i in range(k):
        if i < n - 1 or not (m[i] == m[i]):
            continue
        lo, hi, ok = 1e300, -1e300, True
        for q in range(i - n + 1, i + 1):
            if not (m[q] == m[q]):
                ok = False
                break
            lo, hi = min(lo, m[q]), max(hi, m[q])
        if not ok:
            continue
        if hi - lo > 0:
            f1 = (m[i] - lo) / (hi - lo) * 100.0
        elif not (f1 == f1):
            f1 = 50.0
        pf = f1 if not (pf == pf) else pf + fac * (f1 - pf)
        pfs[i] = pf
        lo2, hi2, ok2 = 1e300, -1e300, True
        for q in range(i - n + 1, i + 1):
            if not (pfs[q] == pfs[q]):
                ok2 = False
                break
            lo2, hi2 = min(lo2, pfs[q]), max(hi2, pfs[q])
        if not ok2:
            continue
        if hi2 - lo2 > 0:
            f2 = (pf - lo2) / (hi2 - lo2) * 100.0
        elif not (f2 == f2):
            f2 = 50.0
        pff = f2 if not (pff == pff) else pff + fac * (f2 - pff)
        out[i] = pff
    return out


@lux("L0153")
def l0153(ctx, p):
    """Schaff Trend Cycle (MACD 23 / 50; cycle 10; factor 0.5; 75 / 25) on tf bars: STC crossing up through 25 -> CE
    (emerging uptrend), down through 75 -> PE. Index exit: the opposite trigger."""
    B = _B(ctx, p)
    m = I.ema(B.fc, int(p["fast"])) - I.ema(B.fc, int(p["slow"]))
    s = B.grid(_stc(m, int(p["cycle"]), float(p["fac"])))
    return _go(ctx, B, I.cross_up(s, _lv(B, p["lo"]), B), I.cross_dn(s, _lv(B, p["hi"]), B))


def _reflex_trendflex(x, n):
    f = _ssf(x, n / 2.0)
    return _rt_kernel(f, n)


@njit(cache=True)
def _rt_kernel(f, n):
    m = len(f)
    rx = np.full(m, np.nan)
    tf = np.full(m, np.nan)
    ms1, ms2 = 0.0, 0.0
    for i in range(n, m):
        ok = True
        for q in range(i - n, i + 1):
            if not (f[q] == f[q]):
                ok = False
                break
        if not ok:
            continue
        slope = (f[i - n] - f[i]) / n
        s1, s2 = 0.0, 0.0
        for k in range(1, n + 1):
            s1 += f[i] + k * slope - f[i - k]
            s2 += f[i] - f[i - k]
        s1 /= n
        s2 /= n
        ms1 = 0.04 * s1 * s1 + 0.96 * ms1
        ms2 = 0.04 * s2 * s2 + 0.96 * ms2
        rx[i] = s1 / np.sqrt(ms1) if ms1 > 0 else 0.0
        tf[i] = s2 / np.sqrt(ms2) if ms2 > 0 else 0.0
    return rx, tf


@lux("L0159")
def l0159(ctx, p):
    """Reflex / Trendflex (Ehlers; length 20, SuperSmoother at 10) on tf bars: the trend-aligned combination - Reflex
    crossing above zero while Trendflex is positive -> CE; Reflex crossing below zero while Trendflex is negative -> PE.
    Index exit: the opposite combination signal."""
    B = _B(ctx, p)
    rx, tf = _reflex_trendflex(B.fc, int(p["len"]))
    rx, tf = B.grid(rx), B.grid(tf)
    z = _lv(B, 0.0)
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(rx, z, B) & (tf > 0), I.cross_dn(rx, z, B) & (tf < 0))


def _rmo_lines(c, n_sma, rng, st, rmo):
    ma, acc = c, np.zeros(len(c))
    for _ in range(10):
        ma = I.sma(ma, n_sma)
        acc = acc + ma
    avg = acc / 10.0
    with np.errstate(all="ignore"):
        s1 = 100.0 * (c - avg) / (I.rmax(c, rng) - I.rmin(c, rng))
    s2 = I.ema(s1, st)
    s3 = I.ema(s2, st)
    return s2, s3, I.ema(s1, rmo)


@lux("L0169")
def l0169(ctx, p):
    """Rahul Mohindar Oscillator (ten chained SMA 2s; range 10; SwingTrd EMA 30; RMO EMA 81) on tf bars: SwingTrd1 =
    100 x (close - the mean of the ten chained averages) / (10-bar highest - lowest close); SwingTrd2 = EMA30 of it,
    SwingTrd3 = EMA30 of SwingTrd2, RMO = EMA81 of SwingTrd1. SwingTrd2 crossing above SwingTrd3 with RMO > 0 -> CE;
    crossing below with RMO < 0 -> PE (crosses against the RMO bias are ignored). Index exit: SwingTrd2 crossing back
    the other way (any cross)."""
    B = _B(ctx, p)
    s2, s3, r = (B.grid(x) for x in _rmo_lines(B.fc, int(p["sma"]), int(p["rng"]), int(p["st"]), int(p["rmo"])))
    up, dn = I.cross_up(s2, s3, B), I.cross_dn(s2, s3, B)
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, up & (r > 0), dn & (r < 0), exitL=dn, exitS=up)


@njit(cache=True)
def _cyber(x, a):
    n = len(x)
    out = np.full(n, np.nan)
    sm = np.full(n, np.nan)
    k = 0
    for i in range(n):
        if not (x[i] == x[i]):
            continue
        if i >= 3 and x[i - 1] == x[i - 1] and x[i - 2] == x[i - 2] and x[i - 3] == x[i - 3]:
            sm[i] = (x[i] + 2 * x[i - 1] + 2 * x[i - 2] + x[i - 3]) / 6.0
        k += 1
        if k < 7 or i < 2:
            if i >= 2 and x[i - 1] == x[i - 1] and x[i - 2] == x[i - 2]:
                out[i] = (x[i] - 2 * x[i - 1] + x[i - 2]) / 4.0
            continue
        c1 = out[i - 1] if out[i - 1] == out[i - 1] else 0.0
        c2 = out[i - 2] if out[i - 2] == out[i - 2] else 0.0
        s0, s1, s2 = sm[i], sm[i - 1], sm[i - 2]
        if not (s0 == s0 and s1 == s1 and s2 == s2):
            out[i] = c1
            continue
        out[i] = (1 - 0.5 * a) ** 2 * (s0 - 2 * s1 + s2) + 2 * (1 - a) * c1 - (1 - a) ** 2 * c2
    return out


@lux("L0173")
def l0173(ctx, p):
    """Cyber Cycle (Ehlers; hl2; alpha 0.07; raw display) on tf bars: the cycle crossing above its trigger (the cycle
    one bar back) -> CE (potential trough), below -> PE. Index exit: the opposite cross."""
    B = _B(ctx, p)
    cy = _cyber((B.fh + B.fl) / 2.0, float(p["alpha"]))
    g, t = B.grid(cy), B.grid(I.shift(cy))
    return _go(ctx, B, I.cross_up(g, t, B), I.cross_dn(g, t, B))


@njit(cache=True)
def _asi_si(o, h, l, c, T):
    n = len(c)
    si = np.zeros(n)
    for i in range(1, n):
        cp, op = c[i - 1], o[i - 1]
        if not (cp == cp and op == op and T[i] == T[i] and T[i] > 0 and c[i] == c[i]):
            continue
        a, b, d = abs(h[i] - cp), abs(l[i] - cp), h[i] - l[i]
        e = abs(cp - op)
        if a >= b and a >= d:
            r = a - 0.5 * b + 0.25 * e
        elif b >= a and b >= d:
            r = b - 0.5 * a + 0.25 * e
        else:
            r = d + 0.25 * e
        if r <= 0:
            continue
        nn = (c[i] - cp) + 0.5 * (c[i] - o[i]) + 0.25 * (cp - op)
        si[i] = 50.0 * nn / r * max(a, b) / T[i]
    return si


@lux("L0175")
def l0175(ctx, p):
    """Accumulative Swing Index (Wilder's swing index with the limit move T = ATR14; swing length 10) on tf bars: the
    Confirmed Bullish Breakout - the close crossing above the last confirmed price swing high (10 bars each side) while
    the ASI is above its own last confirmed swing high -> CE; the Confirmed Bearish Breakdown mirrored -> PE (price
    breaking alone, 'suspect', is not taken). Index exit: the opposite confirmed signal."""
    B = _B(ctx, p)
    s = int(p["swing"])
    T = I.atr(B.fh, B.fl, B.fc, int(p["atr"]))
    asi = np.cumsum(_asi_si(B.fo, B.fh, B.fl, B.fc, T))
    sh, _, _, _, sl, _, _, _ = I.swings(B.fh, B.fl, s)
    ah, _, _, _, al, _, _, _ = I.swings(asi, asi, s)
    sh, sl, ah, al, a = B.grid(sh), B.grid(sl), B.grid(ah), B.grid(al), B.grid(asi)
    with np.errstate(invalid="ignore"):
        L = I.cross_up(B.c, sh, B) & (a > ah)
        S = I.cross_dn(B.c, sl, B) & (a < al)
    return _go(ctx, B, L, S)


@njit(cache=True)
def _fisher(x, hh, ll):
    n = len(x)
    f = np.full(n, np.nan)
    v, fp = 0.0, 0.0
    for i in range(n):
        if not (x[i] == x[i] and hh[i] == hh[i] and ll[i] == ll[i]):
            continue
        r = hh[i] - ll[i]
        z = (x[i] - ll[i]) / r - 0.5 if r > 0 else 0.0
        v = 0.66 * z + 0.67 * v
        if v > 0.999:
            v = 0.999
        elif v < -0.999:
            v = -0.999
        fp = 0.5 * np.log((1 + v) / (1 - v)) + 0.5 * fp
        f[i] = fp
    return f


@lux("L0184")
def l0184(ctx, p):
    """Fisher Transform (Ehlers; length 9 on hl2) on tf bars; the trigger is Fisher one bar back. Fisher crossing above
    the trigger with the trigger below -1.5 -> CE (a sharp turn out of a stretched low); crossing below with the trigger
    above +1.5 -> PE. Index exit: the opposite signal."""
    B = _B(ctx, p)
    n = int(p["len"])
    hl2 = (B.fh + B.fl) / 2.0
    f = _fisher(hl2, I.rmax(hl2, n), I.rmin(hl2, n))
    g, t = B.grid(f), B.grid(I.shift(f))
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(g, t, B) & (t < -p["lvl"]), I.cross_dn(g, t, B) & (t > p["lvl"]))


def _ao(B):
    hl2 = (B.fh + B.fl) / 2.0
    return I.sma(hl2, 5) - I.sma(hl2, 34)


@lux("L0187")
def l0187(ctx, p):
    """Accelerator Oscillator (Bill Williams; AC = AO(5/34 on hl2) - SMA5(AO), fixed) on tf bars: Williams' buy -
    two consecutive rising columns with AC above zero, or three with AC below zero -> CE (when it first holds); the
    sell mirrors both rules -> PE. Index exit: the opposite signal."""
    B = _B(ctx, p)
    ao = _ao(B)
    ac = B.grid(ao - I.sma(ao, 5))
    a1, a2, a3 = B.prev(ac), B.prev(ac, 2), B.prev(ac, 3)
    with np.errstate(invalid="ignore"):
        up2, dn2 = (ac > a1) & (a1 > a2), (ac < a1) & (a1 < a2)
        L = ((ac > 0) & up2) | ((ac < 0) & up2 & (a2 > a3))
        S = ((ac < 0) & dn2) | ((ac > 0) & dn2 & (a2 < a3))
    L, S = I.turn_on(L, B), I.turn_on(S, B)
    return _go(ctx, B, L, S)


@lux("L0189")
def l0189(ctx, p):
    """True Strength Index (long 25, short 13, signal 13) on tf bars: TSI = 100 x EMA13(EMA25(change)) /
    EMA13(EMA25(|change|)). TSI crossing above its signal while above zero -> CE; crossing below while below zero -> PE
    (the crosses that agree with the zero-line side). Index exit: the opposite signal."""
    B = _B(ctx, p)
    t, s = _tsi(B.fc, int(p["long"]), int(p["short"]), int(p["signal"]))
    t, s = B.grid(t), B.grid(s)
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(t, s, B) & (t > 0), I.cross_dn(t, s, B) & (t < 0))


def _tsi(c, lg, sh, sg):
    d = c - I.shift(c)
    with np.errstate(all="ignore"):
        t = 100.0 * I.ema(I.ema(d, lg), sh) / I.ema(I.ema(np.abs(d), lg), sh)
    return t, I.ema(t, sg)


@lux("L0190")
def l0190(ctx, p):
    """SMI Ergodic (long 20, short 5, signal 5) on tf bars: SMI = the double-smoothed momentum index (TSI 20 / 5),
    signal = EMA5 of it. SMI crossing above its signal -> CE, below -> PE. Index exit: the opposite cross. (L0170
    Ergodic Oscillator, the same 20 / 5 / 5 construction, is merged here.)"""
    B = _B(ctx, p)
    t, s = _tsi(B.fc, int(p["long"]), int(p["short"]), int(p["signal"]))
    t, s = B.grid(t), B.grid(s)
    return _go(ctx, B, I.cross_up(t, s, B), I.cross_dn(t, s, B))


@lux("L0198")
def l0198(ctx, p):
    """TRIX (length 18; signal 9) on tf bars: TRIX = 100 x the one-bar change of a triple EMA18 of the close, signal =
    EMA9 of TRIX. TRIX crossing above its signal while above zero -> CE; below its signal while below zero -> PE (the
    crosses that agree with the zero-line side). Index exit: the opposite signal."""
    B = _B(ctx, p)
    n = int(p["len"])
    e3 = I.ema(I.ema(I.ema(B.fc, n), n), n)
    with np.errstate(all="ignore"):
        tr = 100.0 * (e3 / I.shift(e3) - 1.0)
    sg = I.ema(tr, int(p["signal"]))
    tr, sg = B.grid(tr), B.grid(sg)
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(tr, sg, B) & (tr > 0), I.cross_dn(tr, sg, B) & (tr < 0))


@lux("L0202")
def l0202(ctx, p):
    """Elder Ray (EMA 13) on tf bars, trend-gated as Elder meant: with the EMA rising (above its previous value), Bear
    Power (low - EMA) negative but rising -> CE (the classic buy setup, when it first holds); with the EMA falling,
    Bull Power (high - EMA) positive but falling -> PE. Index exit: the opposite signal."""
    B = _B(ctx, p)
    e = I.ema(B.fc, int(p["len"]))
    eg = B.grid(e)
    bull, bear = B.grid(B.fh - e), B.grid(B.fl - e)
    with np.errstate(invalid="ignore"):
        up, dn = eg > B.prev(eg), eg < B.prev(eg)
        L = I.turn_on(up & (bear < 0) & (bear > B.prev(bear)), B)
        S = I.turn_on(dn & (bull > 0) & (bull < B.prev(bull)), B)
    return _go(ctx, B, L, S)


@lux("L0203")
def l0203(ctx, p):
    """Ultimate Oscillator (7 / 14 / 28, weights 4 / 2 / 1; 70 / 30) on tf bars, Williams' original signal: a confirmed
    price swing low (pivots 5 each side, fixed: the page gives none) below the previous one (within 60 bars) while UO
    at it is higher, the first UO trough under 30 - then UO clearing the highest UO between the two troughs (within 30
    bars of the confirmation; cancelled by a close under the second low) -> CE. Bearish mirrored (first peak above 70,
    UO falling under the lowest UO between the peaks) -> PE. Index exit: the opposite signal."""
    B = _B(ctx, p)
    pc = I.shift(B.fc)
    bp = B.fc - np.fmin(B.fl, pc)
    tr = np.fmax(B.fh, pc) - np.fmin(B.fl, pc)
    with np.errstate(all="ignore"):
        a = [_rsum(bp, int(n)) / _rsum(tr, int(n)) for n in (p["fast"], p["mid"], p["slow"])]
    uo = 100.0 * (4 * a[0] + 2 * a[1] + a[2]) / 7.0
    D = _div_core(B, uo, int(p["pivot"]), int(p["maxgap"]))
    with np.errstate(invalid="ignore"):
        bull = D["okL"] & (D["l2"] < D["l1"]) & (D["oL2"] > D["oL1"]) & (D["oL1"] < p["os"])
        bear = D["okH"] & (D["h2"] > D["h1"]) & (D["oH2"] < D["oH1"]) & (D["oH1"] > p["ob"])
    tL = _between(np.nan_to_num(uo, nan=-1e9), D["ppl"], D["pl"], True)
    tS = _between(np.nan_to_num(uo, nan=1e9), D["pph"], D["ph"], False)
    u = np.nan_to_num(uo, nan=np.nan)
    L = _pending(bull, tL, D["l2"], u, B.fc, 1, int(p["arm"]))
    S = _pending(bear, tS, D["h2"], u, B.fc, -1, int(p["arm"]))
    return _go(ctx, B, B.grid(L), B.grid(S))


@lux("L0204")
def l0204(ctx, p):
    """Psychological Line (12 bars; 75 / 25) on tf bars: PSY = % of the last 12 closes above the previous close. The
    step back is the trigger: PSY recovering up through 25 -> CE, stepping back below 75 -> PE. Index exit: the opposite
    signal."""
    B = _B(ctx, p)
    up = (B.fc > I.shift(B.fc)).astype(float)
    up[~np.isfinite(I.shift(B.fc))] = np.nan
    ps = B.grid(100.0 * _rsum(up, int(p["len"])) / int(p["len"]))
    return _go(ctx, B, I.cross_up(ps, _lv(B, p["os"]), B), I.cross_dn(ps, _lv(B, p["ob"]), B))


@lux("L0206")
def l0206(ctx, p):
    """Awesome Oscillator (SMA5 - SMA34 of hl2, fixed) on tf bars: the zero-line cross (the signal its alerts track):
    AO turning positive -> CE, negative -> PE. Index exit: the opposite cross."""
    B = _B(ctx, p)
    ao = B.grid(_ao(B))
    z = _lv(B, 0.0)
    return _go(ctx, B, I.cross_up(ao, z, B), I.cross_dn(ao, z, B))


@lux("L0210")
def l0210(ctx, p):
    """Know Sure Thing (ROC 10 / 15 / 20 / 30, SMA 10 / 10 / 10 / 15, weights 1-4; signal SMA 9) on tf bars: KST
    crossing above its signal -> CE (the primary bullish trigger), below -> PE. Index exit: the opposite cross."""
    B = _B(ctx, p)
    c = B.fc
    k = 0.0
    for w, (r, s) in enumerate(zip(p["roc"], p["sma"]), 1):
        with np.errstate(all="ignore"):
            k = k + w * I.sma(100.0 * (c / I.shift(c, int(r)) - 1.0), int(s))
    sg = I.sma(k, int(p["signal"]))
    k, sg = B.grid(k), B.grid(sg)
    return _go(ctx, B, I.cross_up(k, sg, B), I.cross_dn(k, sg, B))


# ================================================================================================ rules R220 already priced
# Same entry rules as R220's S045 / S056 / S057 / S058 (test_r229_b checks equality at tf 5); written here with `tf`
# so the tf neighbours work (R220's S056 - S058 are fixed to 5-minute bars), plus each page's own exit.
@lux("L0157")
def l0157(ctx, p):
    """MACD (fast 12, slow 26, signal 9) on tf bars: the MACD line crossing above the signal line -> CE, below -> PE
    (= R220 S045 with zero_filter off). Index exit: the opposite cross (the page: 'often read as a momentum exit').
    (L0179 OsMA and L0201 PPO, the same crosses at 12 / 26 / 9, are merged here.)"""
    B = _B(ctx, p)
    m, s = (B.grid(x) for x in I.macd(B.fc, int(p["fast"]), int(p["slow"]), int(p["signal"])))
    return _go(ctx, B, I.cross_up(m, s, B), I.cross_dn(m, s, B))


@lux("L0176")
def l0176(ctx, p):
    """Stochastic (%K 14, smoothing 3, %D 3; 80 / 20) on tf bars: %K crossing above %D with %K under 20 -> CE (the
    classic trigger, from inside the oversold zone); crossing below with %K above 80 -> PE (= R220 S056 without its
    optional EMA filter). Index exit: the opposite signal."""
    B = _B(ctx, p)
    K, D = (B.grid(x) for x in I.stoch(B.fh, B.fl, B.fc, int(p["k"]), int(p["smooth"]), int(p["d"])))
    with np.errstate(invalid="ignore"):
        return _go(ctx, B, I.cross_up(K, D, B) & (K < p["os"]), I.cross_dn(K, D, B) & (K > p["ob"]))


@lux("L0200")
def l0200(ctx, p):
    """Williams %R (14; -20 / -80) on tf bars: the hook back out of a zone - %R crossing up through -80 -> CE, down
    through -20 -> PE (= R220 S057 without its ADX filter). Index exit: the opposite hook."""
    B = _B(ctx, p)
    n = int(p["len"])
    hh, ll = I.rmax(B.fh, n), I.rmin(B.fl, n)
    with np.errstate(all="ignore"):
        w = B.grid(-100 * (hh - B.fc) / (hh - ll))
    return _go(ctx, B, I.cross_up(w, _lv(B, p["os"]), B), I.cross_dn(w, _lv(B, p["ob"]), B))


@lux("L0209")
def l0209(ctx, p):
    """Commodity Channel Index (20; hlc3; +/-100) on tf bars, Lambert's join-the-strength reading: CCI crossing above
    +100 -> CE, below -100 -> PE (= R220 S058). Index exit (the page's): CCI dropping back below +100 (CE) / rising
    back above -100 (PE)."""
    B = _B(ctx, p)
    c = B.grid(I.cci(B.fh, B.fl, B.fc, int(p["len"])))
    up, dn = _lv(B, p["lv"]), _lv(B, -p["lv"])
    return _go(ctx, B, I.cross_up(c, up, B), I.cross_dn(c, dn, B), exitL=I.cross_dn(c, up, B),
               exitS=I.cross_up(c, dn, B))
