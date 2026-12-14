"""R229 slice f (PREREG.md): Wyckoff / Elliott & Harmonics / Chart & Candlestick Patterns / Support-Resistance & Levels.
Every rule is read on the index (NIFTY / SENSEX minutes, tf-minute bars from 09:15 on one continuous series); an up
signal buys the ATM CE, a down signal the ATM PE. Plain-English notes, 14 Dec 2026.

How the vague words were fixed (all items):
- "Average body / average range" = the simple mean over the stated length of the bars BEFORE the pattern (never the
  pattern's own bars). "Trend average" = SMA of closes; "below / above the trend" = the pattern's first close vs it.
- Swing points are confirmed pivots: a high that beats the `s` bars before it and is not beaten by the `s` bars after it,
  known only `s` bars later (no repaint). The zigzag keeps them alternating (a more extreme same-side pivot replaces the
  last one). Pattern points are the latest pivots as known at each bar.
- "Trade above / below a level" (stop-order entries) is read on 1-minute highs / lows inside the same session, the
  decision row being that minute; "a close beyond" is a tf-bar close.
- Where the page has a pattern stop / target / invalidation, it is the item's own index exit (a 1-minute close at or
  beyond the level); otherwise there is none and only the premium exits and 15:15 apply.
- Bearish-only and bullish-only pages trade one side only; two-sided pages are coded once (the bullish form) and run on
  the mirrored series (prices negated) for the bearish form, so both sides follow the same rule exactly.
"""
from __future__ import annotations

import numpy as np
from numba import njit

import r220ind as I
from r220ind import LAST, N, dec  # noqa: F401
from r229sig import WIN, lux

NAN = np.nan


# ================================================================================================ small helpers
def _sh(x, k=1):
    x = np.asarray(x, float)
    return x.copy() if k == 0 else I.shift(x, k)


def _cndl(o, h, l, c):
    """body, range, body top, body bottom, upper shadow, lower shadow."""
    body = np.abs(c - o)
    rng = h - l
    top = np.maximum(o, c)
    bot = np.minimum(o, c)
    return body, rng, top, bot, h - top, bot - l


def _avg_before(x, n, k=1):
    """Mean of x over the n bars ending k bars before (the bars preceding a pattern whose first bar is k-1 back)."""
    return _sh(I.sma(x, n), k)


def _frames(B, ctx, flip):
    """Bar series (o, h, l, c) and minute series (H, L, C) in the bullish frame: as they are, or mirrored (negated)."""
    if not flip:
        return (B.fo, B.fh, B.fl, B.fc), (ctx.H, ctx.L, ctx.C)
    return (-B.fo, -B.fl, -B.fh, -B.fc), (-ctx.L, -ctx.H, -ctx.C)


def _nanv(n):
    return np.full(n, NAN)


@njit(cache=True)
def _scan_bars(fh, fl, fc, p, w, trig, void, tmode, vmode, out):
    """Bullish-frame confirmation scan over the w bars after each signal bar p: void first (vmode 1: a close below void,
    2: a low below void, 3: a HIGH above void - the hanging man's new-high rule), then the trigger (tmode 1: a close above
    trig, 2: a high above trig). out = the confirming bar or -1."""
    n = len(fc)
    for k in range(len(p)):
        out[k] = -1
        for q in range(p[k] + 1, min(p[k] + w, n - 1) + 1):
            v = void[k]
            if v == v:
                if vmode == 1 and fc[q] < v:
                    break
                if vmode == 2 and fl[q] < v:
                    break
                if vmode == 3 and fh[q] > v:
                    break
            t = trig[k]
            if (tmode == 1 and fc[q] > t) or (tmode == 2 and fh[q] > t):
                out[k] = q
                break


@njit(cache=True)
def _scan_min(H, L, di, r0, r1, trig, void, out):
    """Bullish-frame stop-order scan on 1-minute rows r0..r1 of day di: void first (a low below void), then the trigger
    (a high above trig). out = the minute row or -1."""
    for k in range(len(di)):
        out[k] = -1
        i = di[k]
        for r in range(max(r0[k], 0), min(r1[k], H.shape[1] - 1) + 1):
            lo, hi = L[i, r], H[i, r]
            if not (lo == lo) or not (hi == hi):
                continue
            if void[k] == void[k] and lo < void[k]:
                break
            if hi > trig[k]:
                out[k] = r
                break


@njit(cache=True)
def _zz(h, l, s, K):
    """Alternating confirmed pivots. A pivot high at j: h[j] above each of the s highs before it and not below any of the
    s highs after it; known at bar j + s. A same-side pivot more extreme than the last one replaces it, a less extreme
    one is ignored. Returns, per bar, the last K pivots (prices P, bars Bx, oldest first), the type of the last pivot
    (+1 high, -1 low) and whether the list changed at that bar."""
    n = len(h)
    P = np.full((n, K), np.nan)
    Bx = np.full((n, K), -1.0)
    T = np.zeros(n)
    chg = np.zeros(n, np.bool_)
    pv = np.full(K, np.nan)
    pb = np.full(K, -1.0)
    last = 0
    for i in range(n):
        j = i - s
        if j - s >= 0:
            ph = h[j] == h[j]
            pl = l[j] == l[j]
            for q in range(j - s, j):
                if not (h[q] < h[j]):
                    ph = False
                if not (l[q] > l[j]):
                    pl = False
            for q in range(j + 1, j + s + 1):
                if not (h[q] <= h[j]):
                    ph = False
                if not (l[q] >= l[j]):
                    pl = False
            if ph:
                if last == 1:
                    if h[j] > pv[K - 1]:
                        pv[K - 1], pb[K - 1] = h[j], j
                        chg[i] = True
                else:
                    for q in range(K - 1):
                        pv[q], pb[q] = pv[q + 1], pb[q + 1]
                    pv[K - 1], pb[K - 1] = h[j], j
                    last = 1
                    chg[i] = True
            if pl:
                if last == -1:
                    if l[j] < pv[K - 1]:
                        pv[K - 1], pb[K - 1] = l[j], j
                        chg[i] = True
                else:
                    for q in range(K - 1):
                        pv[q], pb[q] = pv[q + 1], pb[q + 1]
                    pv[K - 1], pb[K - 1] = l[j], j
                    last = -1
                    chg[i] = True
        for q in range(K):
            P[i, q] = pv[q]
            Bx[i, q] = pb[q]
        T[i] = last
    return P, Bx, T, chg


def _zz_events(h, l, s, K, last_type):
    """The bars where the pivot list changed and its last pivot is of `last_type`, with the K pivots then known."""
    P, Bx, T, chg = _zz(np.asarray(h, float), np.asarray(l, float), int(s), int(K))
    ev = np.nonzero(chg & (T == last_type) & np.isfinite(P[:, 0]))[0]
    return ev, P[ev], Bx[ev]


@njit(cache=True)
def _zone_scan(fh, fl, fc, start, near, far, stale, M, out):
    """Bullish-frame reversal-zone scan from start+1 for up to M bars: before the zone is touched, a high above `stale`
    retires it; a low at or below `near` touches it; once touched, a close below `far` voids it and a close above `near`
    (the reaction close back through the near edge, the touching bar included) is the entry."""
    n = len(fc)
    for k in range(len(start)):
        out[k] = -1
        touched = False
        for q in range(start[k] + 1, min(start[k] + M, n - 1) + 1):
            if not touched and fh[q] > stale[k]:
                break
            if fl[q] <= near[k]:
                touched = True
            if touched:
                if fc[q] < far[k]:
                    break
                if fc[q] > near[k]:
                    out[k] = q
                    break


@njit(cache=True)
def _break_scan(fh, fl, fc, start, M, trig, void, vmode, out):
    """Bullish-frame breakout scan from start+1 for up to M bars: void first (vmode 1: a close below void, 2: a low below
    void), then a close above trig is the entry."""
    n = len(fc)
    for k in range(len(start)):
        out[k] = -1
        for q in range(start[k] + 1, min(start[k] + M, n - 1) + 1):
            v = void[k]
            if v == v and ((vmode == 1 and fc[q] < v) or (vmode == 2 and fl[q] < v)):
                break
            if fc[q] > trig[k]:
                out[k] = q
                break


@njit(cache=True)
def _line_scan(fl, fc, start, M, b1, p1, b2, p2, void, out):
    """Bullish-frame trendline break: from start+1 for up to M bars, a close above the line through (b1, p1), (b2, p2)
    extended to that bar; a close below `void` first voids."""
    n = len(fc)
    for k in range(len(start)):
        out[k] = -1
        sl = (p2[k] - p1[k]) / (b2[k] - b1[k]) if b2[k] != b1[k] else 0.0
        for q in range(start[k] + 1, min(start[k] + M, n - 1) + 1):
            if void[k] == void[k] and fc[q] < void[k]:
                break
            if fc[q] > p1[k] + sl * (q - b1[k]):
                out[k] = q
                break


# ================================================================================================ emitting entries
class _Acc:
    """Collects bullish-frame signals of each side into masks and per-entry index levels (flat bars or minute cells)."""

    def __init__(self, ctx, B):
        self.ctx, self.B = ctx, B
        nf = B.shape[0] * B.shape[1]
        self.bL = np.zeros(nf, bool)
        self.bS = np.zeros(nf, bool)
        self.bst = _nanv(nf)
        self.btg = _nanv(nf)
        self.mL = np.zeros((ctx.nd, N), bool)
        self.mS = np.zeros((ctx.nd, N), bool)
        self.mst = np.full((ctx.nd, N), NAN)
        self.mtg = np.full((ctx.nd, N), NAN)
        self.valid = B.valid.reshape(-1)

    def bars(self, sd, flip, q, stop=None, tgt=None):
        """Bar entries at flat bars q (all >= 0) with their per-entry index stop / target in the frame given."""
        q = np.asarray(q, np.int64)
        if len(q) == 0:
            return
        sgn = -1.0 if flip else 1.0
        (self.bL if sd > 0 else self.bS)[q] = True
        if stop is not None:
            self.bst[q] = sgn * np.asarray(stop, float)
        if tgt is not None:
            self.btg[q] = sgn * np.asarray(tgt, float)

    def minutes(self, sd, flip, di, rows, stop=None, tgt=None):
        di, rows = np.asarray(di, np.int64), np.asarray(rows, np.int64)
        ok = rows >= 0
        if not ok.any():
            return
        sgn = -1.0 if flip else 1.0
        m = self.mL if sd > 0 else self.mS
        m[di[ok], rows[ok]] = True
        if stop is not None:
            self.mst[di[ok], rows[ok]] = sgn * np.asarray(stop, float)[ok]
        if tgt is not None:
            self.mtg[di[ok], rows[ok]] = sgn * np.asarray(tgt, float)[ok]

    def ev(self, flip_exit=None, first="all"):
        """Bar entries and minute entries merged (a cell both long and short is skipped), with their index exits."""
        ctx, B = self.ctx, self.B
        G = B.grid
        both = self.bL & self.bS
        bL, bS = self.bL & ~both, self.bS & ~both
        e1 = I.from_bars(B, G(bL), G(bS), lo=WIN[0], hi=WIN[1], first=first,
                         extra=dict(lv_st=G(self.bst), lv_tg=G(self.btg)))
        if flip_exit is not None:
            I.exits(ctx, e1, flip=(G(flip_exit[0]), G(flip_exit[1])), B=B)
        evs = [e1]
        if self.mL.any() or self.mS.any():
            e2 = I.from_minutes(ctx, self.mL, self.mS, lo=WIN[0], hi=WIN[1], first=first,
                                extra=dict(lv_st=self.mst, lv_tg=self.mtg))
            evs.append(e2)
        e = I.concat(evs, win=WIN) if len(evs) > 1 else e1
        if len(e):
            I.exits(ctx, e, stop=e["lv_st"], tgt=e["lv_tg"])
        return e


def _min_trigger(acc, sd, flip, q, trig, void, w, stop=None, tgt=None):
    """Signal bars q (flat) of the bullish frame -> stop-order entries: the first minute of the same session, within the w
    bars after the signal bar, whose high trades above trig (a low below void first cancels)."""
    ctx, B = acc.ctx, acc.B
    q = np.asarray(q, np.int64)
    ok = acc.valid[q] if len(q) else np.zeros(0, bool)
    q = q[ok]
    if len(q) == 0:
        return
    trig, void = np.asarray(trig, float)[ok], np.asarray(void, float)[ok]
    stop = None if stop is None else np.asarray(stop, float)[ok]
    tgt = None if tgt is None else np.asarray(tgt, float)[ok]
    nb = B.shape[1]
    di, b = q // nb, q % nb
    r0 = B.end[b] + 1
    r1 = np.minimum(B.end[b] + w * B.tf, N - 1)
    _, (H, L, C) = _frames(B, ctx, flip)
    out = np.full(len(q), -1, np.int64)
    _scan_min(H, L, di, r0.astype(np.int64), r1.astype(np.int64), trig, void, out)
    acc.minutes(sd, flip, di, out, stop, tgt)


def _sides(two_sided=True, natural=1):
    """(side, mirrored) runs: a two-sided rule runs as written (CE) and mirrored (PE); a one-sided rule written in its
    natural direction runs once."""
    return ((1, False), (-1, True)) if two_sided else ((natural, False),)


def _sma_trend(c, n):
    return I.sma(c, n)


# ================================================================================================ Wyckoff
@njit(cache=True)
def _upthrust(fh, fl, fc, atr, sh1, sh1b, sh2, sh2b, tol, mature, look, acc_w, out, lvl):
    n = len(fc)
    for q in range(1, n):
        out[q] = 0
        if not (sh1[q] == sh1[q]) or not (sh2[q] == sh2[q]) or not (atr[q] == atr[q]):
            continue
        b1, b2 = int(sh1b[q]), int(sh2b[q])
        if abs(sh1[q] - sh2[q]) > tol * atr[q]:
            continue
        R = max(sh1[q], sh2[q])
        if q - b2 < mature or b2 - look < 0:
            continue
        lo = 1e18
        for j in range(b2, b1 + 1):
            lo = min(lo, fl[j])
        if not (fc[b2 - look] < lo):          # the range was entered from below (a prior advance)
            continue
        if fc[q] > R:
            continue
        j0 = max(q - acc_w + 1, b1 + 1)
        if j0 > q:
            continue
        poke = False
        hi = -1e18
        for j in range(j0, q + 1):
            if fh[j] > R:
                poke = True
            hi = max(hi, fh[j])
        if not poke:
            continue
        if not (fh[q] > R or fc[q - 1] > R):  # the first close back inside after the excursion
            continue
        if q - acc_w >= 0 and fc[q - acc_w] > R:
            continue
        out[q] = 1
        lvl[q] = hi


@lux("L0543")
def l0543(ctx, p):
    """Upthrust (LuxAlgo, bearish only): resistance = the last two confirmed swing highs (swing `swing` bars each side)
    within `tol_atr` x ATR(`atr_len`) of each other, R = the higher; the range must be at least `mature` bars old (from
    the older swing high) and entered from below (the close `uptrend` bars before the older high is under the range's
    lowest low between the two highs: Require Prior Uptrend). An upthrust is the first close back at or below R after a
    high above R within the last `accept` bars (the acceptance window; the close `accept` bars back was inside) -> PE.
    Index stop: the upthrust high (price accepting back above it). No volume grade (the index has none)."""
    B = ctx.bars(p["tf"])
    fh, fl, fc = B.fh, B.fl, B.fc
    atr = I.atr(fh, fl, fc, p["atr_len"])
    sh1, sh1b, sh2, sh2b, *_ = I.swings(fh, fl, int(p["swing"]))
    out = np.zeros(len(fc), np.int64)
    lvl = _nanv(len(fc))
    _upthrust(fh, fl, fc, atr, sh1, sh1b, sh2, sh2b, p["tol_atr"], int(p["mature"]), int(p["uptrend"]),
              int(p["accept"]), out, lvl)
    q = np.nonzero(out)[0]
    acc = _Acc(ctx, B)
    acc.bars(-1, False, q, stop=lvl[q])
    return acc.ev()


@lux("L0544")
def l0544(ctx, p):
    """Shortening of the Thrust (LuxAlgo): on the alternating zigzag (swing `swing`), seven pivots P0, R1, P1, R2, P2, R3,
    P3 ending on a push extreme: three pushes to new extremes (P1 beyond P0, P2 beyond P1, P3 beyond P2) whose gains each
    shrink below `shrink` x the gain before, with the reactions R1..R3 stepping the same way (intact structure). The
    change of character, a close back through R3 (the reaction before the final push) within `choch_win` bars of P3's
    confirmation, enters against the pushes (falling pushes -> CE, rising -> PE); a new extreme beyond P3 first voids.
    Index exits: stop P3 (the final push extreme), target R1 (the reaction where the sequence began). The page gives no
    numbers; the values used are stated in params. Expanding-volume confirmation is off (no index volume)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 7, -1)      # bullish frame: falling pushes, last pivot a low
        if len(ev) == 0:
            continue
        P0, R1, P1, R2, P2, R3, P3 = (P[:, k] for k in range(7))
        g1, g2, g3 = P0 - P1, P1 - P2, P2 - P3
        ok = (g1 > 0) & (g2 > 0) & (g3 > 0) & (g2 < p["shrink"] * g1) & (g3 < p["shrink"] * g2) & (R2 < R1) & (R3 < R2)
        ev, P3, R3, R1 = ev[ok], P3[ok], R3[ok], R1[ok]
        out = np.full(len(ev), -1, np.int64)
        _break_scan(fh, fl, fc, ev.astype(np.int64), int(p["choch_win"]), R3, P3, 2, out)
        m = out >= 0
        acc.bars(sd, flip, out[m], stop=P3[m], tgt=R1[m])
    return acc.ev()


# ================================================================================================ Elliott & harmonics
@lux("L0546")
def l0546(ctx, p):
    """Truncation (LuxAlgo): six alternating pivots (swing `swing`) 0-1-2-3-4-5 form a five-wave impulse under the hard
    rules (wave 2 holds the origin, wave 4 stays out of wave-1 territory, wave 3 not the shortest of 1 / 3 / 5) whose
    fifth wave stops short of the wave-3 extreme (the truncated fifth). Confirmed by a close through the wave-4 extreme
    within `watch` bars of wave 5's confirmation -> against the impulse (a truncated up impulse -> PE, down -> CE);
    any trade beyond the wave-3 extreme first refutes it. Index stop: the wave-3 extreme. The five-wave subdivision
    filter inside wave 5 is not applied (simplified: geometry only)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 6, -1)       # bullish frame: a DOWN impulse ending on wave-5 low
        if len(ev) == 0:
            continue
        w0, w1, w2, w3, w4, w5 = (P[:, k] for k in range(6))
        l1, l3, l5 = w0 - w1, w2 - w3, w4 - w5
        ok = (w2 < w0) & (w3 < w1) & (w4 < w1) & (l3 >= np.minimum(l1, l5)) & (w5 > w3) & (w5 < w4) & (l1 > 0)
        ev, w3, w4 = ev[ok], w3[ok], w4[ok]
        out = np.full(len(ev), -1, np.int64)
        _break_scan(fh, fl, fc, ev.astype(np.int64), int(p["watch"]), w4, w3, 2, out)
        m = out >= 0
        acc.bars(sd, flip, out[m], stop=w3[m])
    return acc.ev()


def _harm_zone(ctx, B, acc, sd, flip, ev, near, far, stale, M, stop, tgt):
    (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
    out = np.full(len(ev), -1, np.int64)
    _zone_scan(fh, fl, fc, ev.astype(np.int64), near, far, stale, int(M), out)
    m = out >= 0
    acc.bars(sd, flip, out[m], stop=stop[m], tgt=None if tgt is None else tgt[m])


@lux("L0547")
def l0547(ctx, p):
    """Cypher (LuxAlgo): pivots X, A, B, C (swing `swing`) with B retracing `b_min`-`b_max` of XA and C extending
    `c_min`-`c_max` of XA beyond A (measured from X); D = C - `d_xc` x (C - X), the 0.786 retracement of the whole XC
    swing. Entry: price trades into D, then a close back beyond D toward C (the touching bar may do both) -> toward C
    (D below C -> CE, above -> PE). Before the touch a run beyond C retires the projection; after it a close beyond X
    voids it. Index exits: stop X (decisive close beyond X), target T1 = the 0.382 retracement of CD. Scan cap
    `max_bars` bars."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, 1)        # X low, A high, B low, C high
        if len(ev) == 0:
            continue
        X, A, Bp, C = (P[:, k] for k in range(4))
        xa = A - X
        rb, rc = (A - Bp) / xa, (C - X) / xa
        ok = (xa > 0) & (rb >= p["b_min"]) & (rb <= p["b_max"]) & (rc >= p["c_min"]) & (rc <= p["c_max"])
        ev, X, C = ev[ok], X[ok], C[ok]
        D = C - p["d_xc"] * (C - X)
        _harm_zone(ctx, B, acc, sd, flip, ev, D, X, C, p["max_bars"], X, D + 0.382 * (C - D))
    return acc.ev()


@lux("L0549")
def l0549(ctx, p):
    """5-0 / Half-Retracement Reversal Detector (LuxAlgo): pivots 0, X, A, B, C (swing `swing`): AB extends `ab_min`-
    `ab_max` of XA beyond X, BC extends `bc_min`-`bc_max` of AB; D = the 0.50 retracement of BC; the reciprocal check
    keeps patterns whose CD (= BC / 2) is within `recip_tol` of AB. Entry: price trades into D, then a close back in the BC
    direction (BC up -> CE, down -> PE); before the touch a run beyond C retires it; a close through the `inval`
    retracement of BC voids it. Index exits: stop = that invalidation level, target = C. Scan cap `max_bars` bars."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 5, 1)        # 0 high, X low, A high, B low (< X), C high
        if len(ev) == 0:
            continue
        O, X, A, Bp, C = (P[:, k] for k in range(5))
        xa, ab, bc = A - X, A - Bp, C - Bp
        rab, rbc = ab / xa, bc / ab
        ok = (xa > 0) & (Bp < X) & (rab >= p["ab_min"]) & (rab <= p["ab_max"]) & (rbc >= p["bc_min"]) & (rbc <= p["bc_max"])
        ok &= np.abs(0.5 * bc - ab) <= p["recip_tol"] * ab
        ev, Bp, C = ev[ok], Bp[ok], C[ok]
        D = C - 0.5 * (C - Bp)
        inv = C - p["inval"] * (C - Bp)
        _harm_zone(ctx, B, acc, sd, flip, ev, D, inv, C, p["max_bars"], inv, C)
    return acc.ev()


@lux("L0550")
def l0550(ctx, p):
    """AB=CD / Measured Move Detector (LuxAlgo): four alternating pivots A, B, C, D (swing `swing`) with C retracing
    `c_min`-`c_max` of AB (C never beyond A) and the confirmed D swing completing CD at 1.000 x AB within `tol` (or the
    1.272 / 1.618 extended variants within `tol`). Completion is declared when D's swing confirms: enter against the CD
    leg at that bar (D a low -> CE, a high -> PE). No index exit on the page."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, -1)       # A high, B low, C high, D low
        if len(ev) == 0:
            continue
        A, Bp, C, D = (P[:, k] for k in range(4))
        ab = A - Bp
        rc, rd = (C - Bp) / ab, (C - D) / ab
        ok = (ab > 0) & (C < A) & (rc >= p["c_min"]) & (rc <= p["c_max"])
        okd = np.abs(rd - 1.0) <= p["tol"]
        okd |= (np.abs(rd - 1.272) <= p["tol"]) | (np.abs(rd - 1.618) <= p["tol"])
        acc.bars(sd, flip, ev[ok & okd])
    return acc.ev()


@lux("L0553")
def l0553(ctx, p):
    """Elliott Triangle (LuxAlgo): six alternating pivots (swing `swing`) are the start of A and the ends of A-E; A-C line
    through the ends of A and C, B-D line through the ends of B and D. Contracting (legs C < A, D < B, E < C, lines
    converging; a barrier qualifies) or expanding (legs growing, lines diverging); wave E may not close beyond the A-C
    line by more than `e_tol` x the widest leg. The thrust: a close through the B-D line (extended) after E's swing
    confirms, within `watch` bars -> in the thrust direction (E a low -> CE, a high -> PE); a close beyond E first voids.
    Index exits: target = break close + `proj` x the widest leg, stop = break close - `inval` x it (the invalidation
    depth). Sub-wave validation is not applied (geometry only)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 6, -1)       # p0 high, p1 low (A), p2 high (B), p3 low, p4 high, p5 low (E)
        if len(ev) == 0:
            continue
        p0, p1, p2, p3, p4, p5 = (P[:, k] for k in range(6))
        b1, b2, b3, b4, b5 = (Bx[:, k] for k in range(1, 6))
        a, bb, c, d, e = p0 - p1, p2 - p1, p2 - p3, p4 - p3, p4 - p5
        s_ac = (p3 - p1) / np.maximum(b3 - b1, 1)
        s_bd = (p4 - p2) / np.maximum(b4 - b2, 1)
        contr = (c < a) & (d < bb) & (e < c) & (s_bd < s_ac)
        expd = (c > a) & (d > bb) & (e > c) & (s_bd > s_ac)
        wid = np.maximum.reduce([a, bb, c, d, e])
        ac5 = p1 + s_ac * (b5 - b1)
        ok = (contr | expd) & (a > 0) & (p5 >= ac5 - p["e_tol"] * wid)
        ev = ev[ok]
        if len(ev) == 0:
            continue
        out = np.full(len(ev), -1, np.int64)
        _line_scan(fl, fc, ev.astype(np.int64), int(p["watch"]), b2[ok], p2[ok], b4[ok], p4[ok], p5[ok], out)
        m = out >= 0
        cq = fc[out[m]]
        w = wid[ok][m]
        acc.bars(sd, flip, out[m], stop=cq - p["inval"] * w, tgt=cq + p["proj"] * w)
    return acc.ev()


@lux("L0555")
def l0555(ctx, p):
    """Diagonals (LuxAlgo): six alternating pivots 0-5 (pivot length `swing`) form a five-wave wedge: motive order, wave 4
    overlapping wave-1 territory, every wave at least `min_bars` bars, wedge width at wave 4 at most `conv` x the width
    at wave 2 (contracting only), and wave 5 travelling at least `w5_pct` % of the way from the 2-4 line to the 1-3 line.
    The reversal trigger: a close back through the 2-4 line (extended) within `expiry` bars of wave 5's confirmation ->
    against the wedge (a falling wedge -> CE, rising -> PE); a close beyond the wave-5 extreme first voids. Index exits:
    stop = the wave-5 extreme, target = the origin (point 0)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 6, -1)       # falling wedge: 0 high, 1 low, 2 high, 3 low, 4 high, 5 low
        if len(ev) == 0:
            continue
        p0, p1, p2, p3, p4, p5 = (P[:, k] for k in range(6))
        b0, b1, b2, b3, b4, b5 = (Bx[:, k] for k in range(6))
        s13 = (p3 - p1) / np.maximum(b3 - b1, 1)
        s24 = (p4 - p2) / np.maximum(b4 - b2, 1)
        l13 = lambda b: p1 + s13 * (b - b1)  # noqa: E731
        l24 = lambda b: p2 + s24 * (b - b2)  # noqa: E731
        w2, w4 = p2 - l13(b2), p4 - l13(b4)
        span5 = l24(b5) - l13(b5)
        mb = np.min(np.diff(Bx, axis=1), axis=1)
        ok = (p2 < p0) & (p3 < p1) & (p4 < p2) & (p5 < p3) & (p4 > p1) & (mb >= p["min_bars"])
        ok &= (w2 > 0) & (w4 > 0) & (w4 <= p["conv"] * w2) & (span5 > 0)
        ok &= (l24(b5) - p5) >= p["w5_pct"] / 100.0 * span5
        ev = ev[ok]
        if len(ev) == 0:
            continue
        out = np.full(len(ev), -1, np.int64)
        _line_scan(fl, fc, ev.astype(np.int64), int(p["expiry"]), b2[ok], p2[ok], b4[ok], p4[ok], p5[ok], out)
        m = out >= 0
        acc.bars(sd, flip, out[m], stop=p5[ok][m], tgt=p0[ok][m])
    return acc.ev()


_TPL_B = np.array([0.5, 0.618, 0.786, 0.886])          # Bat (0.382-0.50), Gartley, Butterfly, Deep Crab: the B ideals
_TPL_XA = np.array([0.886, 0.786, 1.272, 1.618])       # their D / XA ratios
_TPL_CD = np.array([1.0, 1.0, 1.272, 1.618])           # their AB=CD ratios
_RC = np.array([0.382, 0.5, 0.618, 0.707, 0.786, 0.886])
_RBC = np.array([2.618, 2.0, 1.618, 1.414, 1.272, 1.13])


@lux("L0558")
def l0558(ctx, p):
    """Potential Reversal Zone (LuxAlgo): the last four pivots X, A, B, C (swing `swing`). Template by best fit of the B
    retracement of XA (within `tol`): Bat 0.382-0.50 (D at 0.886 XA, CD = 1.0 AB), Gartley 0.618 (0.786, 1.0), Butterfly
    0.786 (1.272, 1.272), Deep Crab 0.886 (1.618, 1.618); C must retrace 0.382-0.886 of AB. Three D measurements: the XA
    ratio, the BC projection (the reciprocal of C's retracement snapped to the harmonic set: 0.382->2.618, 0.5->2.0,
    0.618->1.618, 0.707->1.414, 0.786->1.272, 0.886->1.13) and AB=CD; confluence score = pairs within `tol` x XA, at
    least `min_score`. Zone = the span of the three. Entry: a test of the near edge, then a close back through it ->
    reversal (zone below C -> CE, above -> PE); before the test a run beyond C retires it; a close through the far edge
    voids it. Index exits: stop = far edge, target = the 0.382 AD retracement (from the near edge). Scan cap `max_bars`."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    tol = p["tol"]
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, 1)        # X low, A high, B low, C high
        if len(ev) == 0:
            continue
        X, A, Bp, C = (P[:, k] for k in range(4))
        xa, ab = A - X, A - Bp
        mb, mc = ab / xa, (C - Bp) / ab
        okb = ((mb >= 0.382 - tol) & (mb <= 0.5 + tol)) | (np.abs(mb - 0.618) <= tol) | (np.abs(mb - 0.786) <= tol) | (
            np.abs(mb - 0.886) <= tol)
        ok = (xa > 0) & okb & (mc >= 0.382 - tol) & (mc <= 0.886 + tol)
        ev, X, A, Bp, C, mb, mc, xa, ab = ev[ok], X[ok], A[ok], Bp[ok], C[ok], mb[ok], mc[ok], xa[ok], ab[ok]
        if len(ev) == 0:
            continue
        t = np.argmin(np.abs(np.clip(mb, 0.0, None)[:, None] - _TPL_B[None, :]), axis=1)
        t = np.where((mb >= 0.382 - tol) & (mb <= 0.5 + tol), 0, t)
        rbc = _RBC[np.argmin(np.abs(mc[:, None] - _RC[None, :]), axis=1)]
        D1 = A - _TPL_XA[t] * xa
        D2 = C - rbc * (C - Bp)
        D3 = C - _TPL_CD[t] * ab
        tl = tol * xa
        score = (np.abs(D1 - D2) <= tl).astype(int) + (np.abs(D1 - D3) <= tl) + (np.abs(D2 - D3) <= tl)
        near = np.maximum.reduce([D1, D2, D3])
        far = np.minimum.reduce([D1, D2, D3])
        ok = (score >= p["min_score"]) & (near < C)
        ev, near, far, A, C = ev[ok], near[ok], far[ok], A[ok], C[ok]
        _harm_zone(ctx, B, acc, sd, flip, ev, near, far, C, p["max_bars"], far, near + 0.382 * (A - near))
    return acc.ev()


@njit(cache=True)
def _rsi_bamm(fh, fl, fc, r, ob, mid, lag, ret, ext, tout, out):
    """Bearish M on a price / RSI pair (run on the mirrored series for the W). States: 0 idle, 1 first test (RSI >= ob),
    2 pullback (RSI back under ob; a cross under mid voids), 3 second test (price beyond the first test's high)."""
    n = len(fc)
    st = 0
    H1, r1, PL, H2, r2 = 0.0, 0.0, 0.0, 0.0, 0.0
    t0, s3 = 0, 0
    for q in range(n):
        out[q] = 0
        rq = r[q]
        if not (rq == rq):
            continue
        if st > 0 and q - t0 > tout:
            st = 0
        if st == 0:
            if rq >= ob:
                st, H1, r1, t0 = 1, fh[q], rq, q
            continue
        if st == 1:
            H1 = max(H1, fh[q])
            r1 = max(r1, rq)
            if rq < ob:
                st, PL = 2, fl[q]
            continue
        if st == 2:
            if rq < mid:
                st = 0
                continue
            PL = min(PL, fl[q])
            if fh[q] > H1:
                st, H2, r2, s3 = 3, fh[q], rq, q
            continue
        # st == 3: second test
        H2 = max(H2, fh[q])
        r2 = max(r2, rq)
        if r2 >= r1:                                   # momentum bettered the first test: a new first test
            st, H1, r1, t0 = 1, H2, r2, q
            continue
        zlo, zhi = PL + ret * (H1 - PL), PL + ext * (H1 - PL)
        if fc[q] > zhi:
            st = 0
            continue
        j = q - lag
        if j >= s3 and j - lag >= 0:
            pk = True
            for k in range(j - lag, j + lag + 1):
                if k != j and not (r[k] < r[j]):
                    pk = False
            if pk and H2 >= zlo and H2 <= zhi:
                out[q] = 1
                st = 0


@lux("L0561")
def l0561(ctx, p):
    """RSI BAMM (LuxAlgo): RSI(`rsi_len`) on closes. Bearish M: a first test with RSI at or above `ob` (its price high H1
    and RSI peak r1), a pullback while RSI stays above `mid` (a cross below voids; its low PL), then a second price
    extreme above H1 whose RSI peak stays under r1; the zone is PL + `ret`..`ext` x (H1 - PL). The signal: an RSI swing
    high confirmed `lag` bars each side inside the second test while the second extreme sits in the zone -> PE; a close
    beyond the outer `ext` level voids; `timeout` bars abandon a stale sequence. Bullish W mirrored at `os` (= 100 - ob)
    -> CE. Index exit (the page's exit cue): RSI crossing back through `mid` (below it for a PE, above for a CE)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    rsi = I.rsi(B.fc, p["rsi_len"])
    for sd, flip in ((-1, False), (1, True)):
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        r = (100.0 - rsi) if flip else rsi
        out = np.zeros(len(fc), np.int64)
        _rsi_bamm(fh, fl, fc, r, p["ob"], p["mid"], int(p["lag"]), p["ret"], p["ext"], int(p["timeout"]), out)
        acc.bars(sd, flip, np.nonzero(out)[0])
    rg = B.grid(rsi)
    xl = I.cross_up(rg, np.full(rg.shape, p["mid"]), B)          # a CE leaves when RSI crosses up through mid
    xs = I.cross_dn(rg, np.full(rg.shape, p["mid"]), B)
    return acc.ev(flip_exit=(xl.reshape(-1), xs.reshape(-1)))


@lux("L0562")
def l0562(ctx, p):
    """Shark / Overextension Reversal Detector (LuxAlgo): pivots 0, X, A, B (swing `swing`) with AB overrunning X at
    `ab_min`-`ab_max` of XA; the completion band is the `c_near` retracement to the `c_far` extension of the whole 0X leg
    (from X). Entry: price trades into the band, then a close back through the near edge -> reversal (band below B ->
    CE, above -> PE); before the touch a run beyond B retires it; a close past the far edge voids it. Index exits: stop
    = far edge, target T1 = the 0.382 retracement of the BC leg (C taken at the near edge). Scan cap `max_bars`."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, 1)        # 0 low, X high, A low, B high (beyond X)
        if len(ev) == 0:
            continue
        O, X, A, Bp = (P[:, k] for k in range(4))
        xa, ox = X - A, X - O
        rab = (Bp - A) / xa
        ok = (xa > 0) & (ox > 0) & (rab >= p["ab_min"]) & (rab <= p["ab_max"])
        ev, X, ox, Bp = ev[ok], X[ok], ox[ok], Bp[ok]
        near = X - p["c_near"] * ox
        far = X - p["c_far"] * ox
        _harm_zone(ctx, B, acc, sd, flip, ev, near, far, Bp, p["max_bars"], far, near + 0.382 * (Bp - near))
    return acc.ev()


@lux("L0564")
def l0564(ctx, p):
    """BAMM, the Bat Action Magnet Move (LuxAlgo): pivots X, A, B, C (swing `swing`) form a Bat front half (B retracing
    `b_min`-`b_max` of XA, C inside the AB range); the B level is armed as the trigger. A close through B toward D (the
    `d_ratio` retracement of XA) is the entry, in the magnet direction (D above B -> CE, below -> PE); any trade beyond
    the A extreme before it voids the setup, and a setup that already sits beyond B when C confirms is skipped. Index
    exits: stop = B (a close back through the trigger, the reclaim), target = D (arrival at 0.886). Scan cap `max_bars`."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, -1)       # X high, A low, B high, C low: magnet leg up toward D
        if len(ev) == 0:
            continue
        X, A, Bp, C = (P[:, k] for k in range(4))
        xa = X - A
        rb = (Bp - A) / xa
        ok = (xa > 0) & (rb >= p["b_min"]) & (rb <= p["b_max"]) & (C > A) & (C < Bp)
        ev, X, A, Bp = ev[ok], X[ok], A[ok], Bp[ok]
        out = np.full(len(ev), -1, np.int64)
        _break_scan(fh, fl, fc, ev.astype(np.int64), int(p["max_bars"]), Bp, A, 2, out)
        st_ok = fc[ev] <= Bp if len(ev) else np.zeros(0, bool)
        m = (out >= 0) & st_ok
        D = A + p["d_ratio"] * (X - A)
        acc.bars(sd, flip, out[m], stop=Bp[m], tgt=D[m])
    return acc.ev()


# ================================================================================================ chart patterns
@njit(cache=True)
def _channel_scan(fh, fl, fc, start, M, bu, pu, su, bl, pl, sl, buf, out, wid):
    """Bullish frame: from start+1 for up to M bars, closes must stay inside the parallels (upper: pu + su x (q - bu),
    lower: pl + sl x (q - bl)); a close below the lower line ends it; a close above upper + buf x width is the entry."""
    n = len(fc)
    for k in range(len(start)):
        out[k] = -1
        for q in range(start[k] + 1, min(start[k] + M[k], n - 1) + 1):
            up = pu[k] + su[k] * (q - bu[k])
            lo = pl[k] + sl[k] * (q - bl[k])
            w = up - lo
            if w <= 0:
                break
            if fc[q] < lo:
                break
            if fc[q] > up + buf * w:
                out[k] = q
                wid[k] = w
                break


@lux("L0573")
def l0573(ctx, p):
    """Channel Continuation (LuxAlgo): the last four alternating pivots (pivot `swing`) give two touches per side; the
    upper parallel runs through the two highs, the lower through the two lows; parallel within `par_tol` % of the
    steeper slope; slope against the prior impulse (Require Countertrend Slope) with a drift of at least `drift_atr` x
    ATR over the channel; the impulse: a net move of at least `impulse_atr` x ATR(`atr_len`) over the `impulse_lb` bars
    before the first touch. Entry: a close beyond the with-trend boundary by `buf_pct` % of the width (closes inside
    until then; a close beyond the other side ends it), within `max_len` bars of the first touch -> with the prior
    trend. Index exits: stop = the broken boundary at the break (a close back inside, the false break), target = break
    close + the channel width (the width target). Not applied: the touch-tolerance fit (lines run through the pivots),
    the 80 % retracement and 2.5 x impulse duration caps, the volume filter (off by default)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        atr = I.atr(fh, fl, fc, p["atr_len"])
        for lt in (1, -1):
            ev, P, Bx = _zz_events(fh, fl, p["swing"], 4, lt)
            if len(ev) == 0:
                continue
            if lt == 1:     # L, H, L, H
                l1, h1, l2, h2 = P[:, 0], P[:, 1], P[:, 2], P[:, 3]
                lb1, hb1, lb2, hb2 = Bx[:, 0], Bx[:, 1], Bx[:, 2], Bx[:, 3]
            else:           # H, L, H, L
                h1, l1, h2, l2 = P[:, 0], P[:, 1], P[:, 2], P[:, 3]
                hb1, lb1, hb2, lb2 = Bx[:, 0], Bx[:, 1], Bx[:, 2], Bx[:, 3]
            su = (h2 - h1) / np.maximum(hb2 - hb1, 1)
            sl = (l2 - l1) / np.maximum(lb2 - lb1, 1)
            first = np.minimum(hb1, lb1).astype(np.int64)
            fb = np.maximum(first - int(p["impulse_lb"]), 0)
            imp = fc[first] - fc[fb]
            a0 = atr[first]
            span = ev - first
            steep = np.maximum(np.abs(su), np.abs(sl))
            ok = (su < 0) & (sl < 0) & (np.abs(su - sl) <= p["par_tol"] / 100.0 * steep)
            ok &= (first - int(p["impulse_lb"]) >= 0) & (imp >= p["impulse_atr"] * a0)
            ok &= np.abs(0.5 * (su + sl)) * np.maximum(span, 1) >= p["drift_atr"] * a0
            ok &= (h1 > l1) & (h2 > l2) & (span <= p["max_len"])
            if not ok.any():
                continue
            ev2 = ev[ok].astype(np.int64)
            M = np.maximum(p["max_len"] - span[ok], 0).astype(np.int64)
            out = np.full(len(ev2), -1, np.int64)
            wid = _nanv(len(ev2))
            _channel_scan(fh, fl, fc, ev2, M, hb1[ok], h1[ok], su[ok], lb1[ok], l1[ok], sl[ok], p["buf_pct"] / 100.0, out, wid)
            m = out >= 0
            q = out[m]
            upq = h1[ok][m] + su[ok][m] * (q - hb1[ok][m])
            acc.bars(sd, flip, q, stop=upq, tgt=fc[q] + wid[m])
    return acc.ev()


@njit(cache=True)
def _flag(fo, fh, fl, fc, atr, pmax, pole_atr, strong, fmin, fmax, depth, tilt, contr, out, stp, tgt):
    """Bullish flag at bar q: for flag lengths fmin..fmax (shortest first): tip t = q - f - 1 is the highest high of the
    flag and tip; pole origin = the lowest low of the pmax bars up to t; pole >= pole_atr x ATR(t); strong closes (upper
    half of the bar) >= strong of the pole bars; the flag holds within depth of the pole, drifts up by at most tilt of
    the pole, and its bars average a smaller range than the pole's (contraction); q closes above the flag's high while
    q-1 did not."""
    n = len(fc)
    for q in range(1, n):
        out[q] = 0
        for f in range(fmin, fmax + 1):
            t = q - f - 1
            if t - pmax < 0:
                break
            fhi, flo, fr = -1e18, 1e18, 0.0
            for j in range(t + 1, q):
                fhi = max(fhi, fh[j])
                flo = min(flo, fl[j])
                fr += fh[j] - fl[j]
            if fh[t] < fhi:
                continue
            o = t
            for j in range(t - pmax + 1, t + 1):
                if fl[j] < fl[o]:
                    o = j
            ht = fh[t] - fl[o]
            if not (atr[t] == atr[t]) or ht < pole_atr * atr[t] or o >= t:
                continue
            ns, pr = 0, 0.0
            for j in range(o, t + 1):
                if fc[j] >= 0.5 * (fh[j] + fl[j]):
                    ns += 1
                pr += fh[j] - fl[j]
            if ns < strong * (t - o + 1):
                continue
            if flo < fh[t] - depth * ht:
                continue
            if fc[q - 1] - fc[t + 1] > tilt * ht:
                continue
            if contr and fr / f >= pr / (t - o + 1):
                continue
            if fc[q] > fhi and fc[q - 1] <= fhi:
                out[q] = 1
                stp[q] = flo
                tgt[q] = fc[q] + ht
                break


@lux("L0576")
def l0576(ctx, p):
    """Bull / Bear Flag (LuxAlgo): a pole of at most `pole_max` bars at least `pole_atr` x ATR(`atr_len`) tall with at
    least `strong` of its bars closing in the impulsive half, then a `flag_min`-`flag_max` bar pause that gives back at
    most `depth` of the pole, drifts with the pole by at most `tilt` of it and averages a smaller bar range than the pole
    (contraction); the first close beyond the flag's extreme on the pole side -> with the pole (bull -> CE, bear -> PE).
    Index exits: stop = the far flag edge (a close beyond it invalidates), target = break close + pole height. The flag
    channel is its high / low (not a least-squares fit)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        atr = I.atr(fh, fl, fc, p["atr_len"])
        n = len(fc)
        out, stp, tgt = np.zeros(n, np.int64), _nanv(n), _nanv(n)
        _flag(fo, fh, fl, fc, atr, int(p["pole_max"]), p["pole_atr"], p["strong"], int(p["flag_min"]), int(p["flag_max"]),
              p["depth"], p["tilt"], True, out, stp, tgt)
        q = np.nonzero(out)[0]
        acc.bars(sd, flip, q, stop=stp[q], tgt=tgt[q])
    return acc.ev()


@njit(cache=True)
def _pennant(fh, fl, fc, atr, vol, pscan, pole_atr, onesided, fmin, fmax, retr, conv, tiltmax, vmult, out, stp, tgt):
    """Bullish pennant at bar q: coil = the f bars before q (fmin..fmax); the pole = the pscan bars before the coil (net
    rise >= pole_atr x ATR, one-sidedness = net / sum |close changes| >= onesided); the coil's least-squares high and low
    lines converge by >= conv (end width <= (1 - conv) x start width), its mid-line tilt <= tiltmax x ATR per bar, its low
    keeps above pole top - retr x pole; q closes above the high line extended to q (q-1 did not) with bar volume >= vmult
    x the coil's mean (skipped where the volume proxy is missing)."""
    n = len(fc)
    for q in range(1, n):
        out[q] = 0
        for f in range(fmin, fmax + 1):
            s0 = q - f
            p0 = s0 - pscan
            if p0 - 1 < 0:
                break
            a = atr[s0 - 1]
            if not (a == a) or a <= 0:
                continue
            net = fc[s0 - 1] - fc[p0 - 1]
            tot = 0.0
            for j in range(p0, s0):
                tot += abs(fc[j] - fc[j - 1])
            if net < pole_atr * a or tot <= 0 or net / tot < onesided:
                continue
            ptop = -1e18
            for j in range(p0, s0):
                ptop = max(ptop, fh[j])
            mx = (f - 1) / 2.0
            sxx, shy, sly, sh, sl, lo = 0.0, 0.0, 0.0, 0.0, 0.0, 1e18
            for j in range(f):
                x = j - mx
                sxx += x * x
                shy += x * fh[s0 + j]
                sly += x * fl[s0 + j]
                sh += fh[s0 + j]
                sl += fl[s0 + j]
                lo = min(lo, fl[s0 + j])
            bh, bl = shy / sxx, sly / sxx
            ah, al = sh / f, sl / f
            w0 = (ah - bh * mx) - (al - bl * mx)
            w1 = (ah + bh * mx) - (al + bl * mx)
            if w0 <= 0 or w1 > (1.0 - conv) * w0 or w1 < 0:
                continue
            if abs(0.5 * (bh + bl)) > tiltmax * a:
                continue
            if lo < ptop - retr * net:
                continue
            up_q = ah + bh * (f - mx)
            up_p = ah + bh * (f - 1 - mx)
            if not (fc[q] > up_q and fc[q - 1] <= up_p):
                continue
            vs, vn = 0.0, 0
            for j in range(s0, q):
                if vol[j] == vol[j]:
                    vs += vol[j]
                    vn += 1
            if vol[q] == vol[q] and vn > 0 and vol[q] < vmult * vs / vn:
                continue
            out[q] = 1
            stp[q] = al + bl * (f - mx)
            tgt[q] = fc[q] + net
            break


def _bar_vol(ctx, B):
    """ATM option volume proxy summed per bar (flat); NaN where missing (the filter is then skipped)."""
    if ctx.atmvol is None:
        return _nanv(B.shape[0] * B.shape[1])
    nd, nb, tf = ctx.nd, B.shape[1], B.tf
    pad = nb * tf - N
    x = np.concatenate([np.asarray(ctx.atmvol, float), np.full((nd, pad), NAN)], 1).reshape(nd, nb, tf)
    ok = np.isfinite(x).any(2)
    return np.where(ok, np.nansum(np.where(np.isfinite(x), x, 0.0), 2), NAN).reshape(-1)


@lux("L0597")
def l0597(ctx, p):
    """Pennant (LuxAlgo): a pole over the `pole_scan` bars before the coil, at least `pole_atr` x ATR(`atr_len`) tall with
    one-sidedness (net / path of closes) at least `onesided`; a coil of `min_bars`-`max_bars` bars whose least-squares
    high and low lines converge by at least `conv_pct` %, tilt at most `tilt_atr` x ATR per bar and give back at most
    `retr_pct` % of the pole; the first close through the coil's pole-side line (extended) -> with the pole (bull -> CE,
    bear -> PE), with breakout volume >= `vol_mult` x the coil's mean on the ATM option volume proxy (missing -> the
    filter is skipped). Index exits: stop = the opposite coil line at the break (a close through the wrong boundary),
    target = break close + pole height (the flagpole measure)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    vol = _bar_vol(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        atr = I.atr(fh, fl, fc, p["atr_len"])
        n = len(fc)
        out, stp, tgt = np.zeros(n, np.int64), _nanv(n), _nanv(n)
        _pennant(fh, fl, fc, atr, vol, int(p["pole_scan"]), p["pole_atr"], p["onesided"], int(p["min_bars"]),
                 int(p["max_bars"]), p["retr_pct"] / 100.0, p["conv_pct"] / 100.0, p["tilt_atr"], p["vol_mult"], out, stp,
                 tgt)
        q = np.nonzero(out)[0]
        acc.bars(sd, flip, q, stop=stp[q], tgt=tgt[q])
    return acc.ev()


@lux("L0584")
def l0584(ctx, p):
    """Head & Shoulders (LuxAlgo, tops and inverse bottoms): five alternating pivots (swing `swing`) LS, T1, H, T2, RS
    with the head the extreme; the neckline through T1 and T2 tilting by at most `tilt_pct` % of the pattern height; both
    shoulders on the pattern side of the neckline, their heights and leg durations within `sym_pct` % of each other; a
    prior trend into the pattern (the close one pattern-width before LS on the far side of the neckline). Completion: a
    close through the neckline (extended) within `window` bars of RS's confirmation -> reversal (top -> PE, inverse ->
    CE); a close beyond RS first voids. Index exits: stop = RS (a close beyond the right shoulder ends the premise),
    target = break close + head-to-neckline height (the measured objective)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 5, -1)       # inverse: LS low, T1 high, H low, T2 high, RS low
        if len(ev) == 0:
            continue
        LS, T1, H, T2, RS = (P[:, k] for k in range(5))
        b0, b1, b2, b3, b4 = (Bx[:, k] for k in range(5))
        sn = (T2 - T1) / np.maximum(b3 - b1, 1)
        nl = lambda b: T1 + sn * (b - b1)  # noqa: E731
        ht = nl(b2) - H
        hl, hr = nl(b0) - LS, nl(b4) - RS
        dl, dr = b2 - b0, b4 - b2
        sym = p["sym_pct"] / 100.0
        pre = (b0 - (b4 - b0)).astype(np.int64)
        ok = (H < LS) & (H < RS) & (hl > 0) & (hr > 0) & (ht > 0)
        ok &= np.abs(hl - hr) <= sym * np.maximum(hl, hr)
        ok &= np.abs(dl - dr) <= sym * np.maximum(dl, dr)
        ok &= np.abs(T2 - T1) <= p["tilt_pct"] / 100.0 * ht
        ok &= pre >= 0
        pre_c = fc[np.maximum(pre, 0)]
        ok &= pre_c > nl(pre)
        ev = ev[ok]
        if len(ev) == 0:
            continue
        out = np.full(len(ev), -1, np.int64)
        _line_scan(fl, fc, ev.astype(np.int64), int(p["window"]), b1[ok], T1[ok], b3[ok], T2[ok], RS[ok], out)
        m = out >= 0
        q = out[m]
        acc.bars(sd, flip, q, stop=RS[ok][m], tgt=fc[q] + ht[ok][m])
    return acc.ev()


@njit(cache=True)
def _rect(fh, fl, fc, atr, sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b, tol, maxlen, out, stp, tgt):
    """Bullish-frame rectangle break at bar q: the last two swing highs and the last two swing lows each within tol x ATR;
    ceiling = the higher high, floor = the lower low; first to last touch within maxlen bars; every close from the first
    touch to q-1 inside [floor, ceiling]; q closes above the ceiling."""
    n = len(fc)
    for q in range(1, n):
        out[q] = 0
        if not (sh2[q] == sh2[q]) or not (sl2[q] == sl2[q]) or not (atr[q] == atr[q]):
            continue
        if abs(sh1[q] - sh2[q]) > tol * atr[q] or abs(sl1[q] - sl2[q]) > tol * atr[q]:
            continue
        ce, fl0 = max(sh1[q], sh2[q]), min(sl1[q], sl2[q])
        if ce <= fl0:
            continue
        f0 = int(min(sh2b[q], sl2b[q]))
        f1 = int(max(sh1b[q], sl1b[q]))
        if f1 - f0 > maxlen or f0 < 0:
            continue
        if not (fc[q] > ce):
            continue
        inside = True
        for j in range(f0, q):
            if fc[j] > ce or fc[j] < fl0:
                inside = False
                break
        if inside:
            out[q] = 1
            stp[q] = ce
            tgt[q] = ce + (ce - fl0)


@lux("L0586")
def l0586(ctx, p):
    """Rectangle (LuxAlgo): the last two confirmed swing highs (swing `swing`) within `tol_atr` x ATR(`atr_len`) form the
    ceiling (the higher one), the last two swing lows the floor (the lower one); first to last touch within `max_len`
    bars and no close beyond either side since the first touch. A decisive close beyond a boundary -> its direction
    (ceiling -> CE, floor -> PE). Index exits: stop = the broken boundary (a close back inside, the failed breakout),
    target = the box height projected from it (the measured target). No volume note (no index volume)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        atr = I.atr(fh, fl, fc, p["atr_len"])
        sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b = I.swings(fh, fl, int(p["swing"]))
        n = len(fc)
        out, stp, tgt = np.zeros(n, np.int64), _nanv(n), _nanv(n)
        _rect(fh, fl, fc, atr, sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b, p["tol_atr"], int(p["max_len"]), out, stp, tgt)
        q = np.nonzero(out)[0]
        acc.bars(sd, flip, q, stop=stp[q], tgt=tgt[q])
    return acc.ev()


@lux("L0618")
def l0618(ctx, p):
    """Measured-move Up / Down (LuxAlgo): three alternating pivots A, B, C (swing `swing`): a first leg A-B, then a
    correction B-C retracing `retr_min`-`retr_max` % of it. Detection when C's swing confirms -> in the first leg's
    direction (up -> CE, down -> PE). Index exits: stop = C (the correction extreme), target = C + the first leg (the
    projection)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (fo, fh, fl, fc), _ = _frames(B, ctx, flip)
        ev, P, Bx = _zz_events(fh, fl, p["swing"], 3, -1)       # A low, B high, C low
        if len(ev) == 0:
            continue
        A, Bp, C = (P[:, k] for k in range(3))
        leg = Bp - A
        r = (Bp - C) / leg * 100.0
        ok = (leg > 0) & (r >= p["retr_min"]) & (r <= p["retr_max"])
        acc.bars(sd, flip, ev[ok], stop=C[ok], tgt=C[ok] + leg[ok])
    return acc.ev()


# ================================================================================================ candlesticks
@lux("L0570")
def l0570(ctx, p):
    """On-neck / In-neck / Thrusting (LuxAlgo, bearish continuation): a long dark candle (body >= `long_mult` x the
    `body_len`-bar average body before it) closing below SMA(`trend_len`), then a white candle opening below its close
    (relaxed open) that closes at the prior low within `tol_pct` % of the first body (on-neck), at or marginally above the
    prior close (in-neck), or into the body short of its midpoint (thrusting). Confirmed when a 1-minute low breaks the
    pattern low within `track` bars (same session) -> PE; a trade above the second candle's high first invalidates.
    Index stop: the second candle's high."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    avg = _avg_before(body, p["body_len"], 2)
    sma = I.sma(c, p["trend_len"])
    o1, h1, l1, c1, b1 = _sh(o), _sh(h), _sh(l), _sh(c), _sh(body)
    tol = p["tol_pct"] / 100.0 * b1
    shape = (np.abs(c - l1) <= tol) | ((c >= c1) & (c < c1 + 0.5 * b1))
    pat = (c1 < o1) & (b1 >= p["long_mult"] * avg) & (c1 < _sh(sma)) & (c > o) & (o < c1) & shape
    q = np.nonzero(pat)[0]
    acc = _Acc(ctx, B)
    # bearish natural direction: mirror the series so the stop-order scan looks for a break of -level
    _min_trigger(acc, -1, True, q, -np.minimum(l1[q], l[q]), -h[q], int(p["track"]), stop=-h[q])
    return acc.ev()


@lux("L0571")
def l0571(ctx, p):
    """Rising / Falling Three Methods (LuxAlgo): a long first candle with the trend (body >= `long_f` x the `body_len`-bar
    average before it; its close beyond SMA(`trend_len`) on the trend side), `min_mid`-`max_mid` small middle candles
    (body <= `small_f` x average) all inside its high-low range, then a long resolution candle of the trend colour
    closing beyond the first candle's close. Entry at the resolution close -> with the trend (R3M -> CE, F3M -> PE).
    Index stop: the first candle's opposite extreme (the invalidation level)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        body = np.abs(c - o)
        sma = I.sma(c, p["trend_len"])
        hit = np.zeros(len(c), bool)
        stp = _nanv(len(c))
        for m in range(int(p["min_mid"]), int(p["max_mid"]) + 1):
            k = m + 1                                       # the first candle is k bars back
            avg = _avg_before(body, p["body_len"], k + 1)
            o1, h1, l1, c1, b1, s1 = _sh(o, k), _sh(h, k), _sh(l, k), _sh(c, k), _sh(body, k), _sh(sma, k)
            ok = (c1 > o1) & (b1 >= p["long_f"] * avg) & (c1 > s1) & (c > o) & (body >= p["long_f"] * avg) & (c > c1)
            for j in range(1, m + 1):
                ok &= (_sh(h, j) <= h1) & (_sh(l, j) >= l1) & (_sh(body, j) <= p["small_f"] * avg)
            new = ok & ~hit
            stp[new] = l1[new]
            hit |= ok
        q = np.nonzero(hit)[0]
        acc.bars(sd, flip, q, stop=stp[q])
    return acc.ev()


@lux("L0572")
def l0572(ctx, p):
    """Candle 2 Closure (LuxAlgo, TTrades fractal): candle 2 trades beyond candle 1's low (high) and closes back inside
    candle 1's range, its extreme the lowest low (highest high) of the last `rev_len` bars (the Reversals Filter); candle
    3 closes beyond candle 2's high (low), the expansion -> entry at candle 3's close in the reversal direction (CE /
    PE). No index exit on the page. The page gives no filter length; `rev_len` is stated."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        h1, l1 = _sh(h, 2), _sh(l, 2)
        h2, l2, c2 = _sh(h, 1), _sh(l, 1), _sh(c, 1)
        ll = _sh(I.rmin(l, p["rev_len"]), 1)
        ok = (l2 < l1) & (c2 > l1) & (c2 < h1) & (l2 <= ll) & (c > h2)
        acc.bars(sd, flip, np.nonzero(ok)[0])
    return acc.ev()


@lux("L0578")
def l0578(ctx, p):
    """Evening Star (LuxAlgo, bearish): a long bullish candle (body >= `long_mult` x the `body_len`-bar average body
    before it) closing above SMA(`trend_len`), a small star (body <= `small_mult` x average) whose body sits at or above
    the first close, then a long bearish candle closing at least `pen_pct` % into the first body. Trigger: a 1-minute
    low below the third candle's low within `ext` bars (same session) -> PE; a trade above the star's high first
    invalidates. Index stop: the star's high."""
    return _star(ctx, p, -1)


@lux("L0605")
def l0605(ctx, p):
    """Morning Star (LuxAlgo, bullish): a long bearish candle (body >= `long_mult` x the `body_len`-bar average body before
    it) closing below SMA(`trend_len`), a small star (body <= `small_mult` x average) whose body sits at or below the
    first close, then a long bullish candle closing at least `pen_pct` % into the first body. Trigger: a 1-minute high
    above the third candle's high within `ext` bars (same session) -> CE; a trade below the star's low first
    invalidates. Index stop: the star's low."""
    return _star(ctx, p, 1)


def _star(ctx, p, sd):
    B = ctx.bars(p["tf"])
    flip = sd < 0
    (o, h, l, c), _ = _frames(B, ctx, flip)
    body = np.abs(c - o)
    avg = _avg_before(body, p["body_len"], 3)
    sma = I.sma(c, p["trend_len"])
    o1, c1, b1 = _sh(o, 2), _sh(c, 2), _sh(body, 2)
    o2, c2, l2, b2 = _sh(o, 1), _sh(c, 1), _sh(l, 1), _sh(body, 1)
    pat = (c1 < o1) & (b1 >= p["long_mult"] * avg) & (c1 < _sh(sma, 2)) & (b2 <= p["small_mult"] * avg)
    pat &= np.maximum(o2, c2) <= c1
    pat &= (c > o) & (body >= p["long_mult"] * avg) & (c >= c1 + p["pen_pct"] / 100.0 * b1)
    q = np.nonzero(pat)[0]
    acc = _Acc(ctx, B)
    _min_trigger(acc, sd, flip, q, h[q], l2[q], int(p["ext"]), stop=l2[q])
    return acc.ev()


@lux("L0579")
def l0579(ctx, p):
    """Hanging Man (LuxAlgo, bearish): lower shadow >= `shadow_body` x body, body <= `max_body` % of the range, upper
    shadow <= `max_upper` % of it, the previous bar closing above SMA(`trend_len`). Confirmation: a close below the body
    bottom within `confirm` bars -> PE at that close; a new high above the pattern high first (checked first on a bar
    that does both) invalidates. Index stop: the pattern high."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    sma = I.sma(c, p["trend_len"])
    pat = (rng > 0) & (lsh >= p["shadow_body"] * body) & (body <= p["max_body"] / 100.0 * rng)
    pat &= (ush <= p["max_upper"] / 100.0 * rng) & (_sh(c) > _sh(sma))
    q = np.nonzero(pat)[0]
    out = np.full(len(q), -1, np.int64)
    # bullish frame (mirrored): trigger = a close above -bot, void = a high (mirrored low) ... use the natural frame:
    _scan_bars(-l, -h, -c, q.astype(np.int64), int(p["confirm"]), -bot[q], -h[q], 1, 2, out)
    m = out >= 0
    acc = _Acc(ctx, B)
    acc.bars(-1, False, out[m], stop=h[q][m])
    return acc.ev()


@lux("L0582")
def l0582(ctx, p):
    """Engulfing Bar (LuxAlgo, full-range form): the signal bar's high is above the prior high and its low below the prior
    low, and it closes beyond the prior extreme in the new direction (above the prior high -> bullish, below the prior
    low -> bearish); Range Filter: its range >= `range_mult` x the `range_len`-bar average range before it. Trigger: a
    1-minute trade beyond the signal bar's extreme within `ext` bars (same session) -> CE / PE; a trade through the
    opposite extreme first negates it. Index stop: the signal bar's opposite extreme."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        rng = h - l
        avg = _avg_before(rng, p["range_len"], 1)
        pat = (h > _sh(h)) & (l < _sh(l)) & (c > _sh(h)) & (rng >= p["range_mult"] * avg)
        q = np.nonzero(pat)[0]
        _min_trigger(acc, sd, flip, q, h[q], l[q], int(p["ext"]), stop=l[q])
    return acc.ev()


@lux("L0587")
def l0587(ctx, p):
    """Belt Hold (LuxAlgo): against the trend (the prior close below / above SMA(`trend_len`)), a long candle (body >=
    `long_mult` x the `body_len`-bar average body before it) opening at its extreme (opening shadow <= `open_tol` % of the
    range), closing shadow <= `close_tol` % of the range, the close reaching at least `pen_pct` % into the prior
    candle's range. Entry at its close (bullish -> CE, bearish -> PE). Index stop: the opening extreme (trade back
    through it invalidates)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
        avg = _avg_before(body, p["body_len"], 1)
        sma = I.sma(c, p["trend_len"])
        h1, l1 = _sh(h), _sh(l)
        pat = (_sh(c) < _sh(sma)) & (c > o) & (body >= p["long_mult"] * avg) & (rng > 0)
        pat &= (o - l <= p["open_tol"] / 100.0 * rng) & (h - c <= p["close_tol"] / 100.0 * rng)
        pat &= c >= l1 + p["pen_pct"] / 100.0 * (h1 - l1)
        q = np.nonzero(pat)[0]
        acc.bars(sd, flip, q, stop=l[q])
    return acc.ev()


@njit(cache=True)
def _cbc(fh, fl, fc, out):
    """Candle-by-candle bias: +1 after a close above the previous high, -1 after a close below the previous low."""
    b = 0
    for q in range(1, len(fc)):
        if fc[q] > fh[q - 1]:
            b = 1
        elif fc[q] < fl[q - 1]:
            b = -1
        out[q] = b


@lux("L0588")
def l0588(ctx, p):
    """CBC Flip (LuxAlgo): the candle-by-candle bias turns bullish on a close above the previous bar's high and bearish
    on a close below its low; a flip (the bias changing) -> CE / PE at that close. VWAP filter: No Filter. Index exit:
    the opposite flip. The page's ATR target / stop multiples have no stated defaults, so they are not used."""
    B = ctx.bars(p["tf"])
    b = np.zeros(len(B.fc), np.int64)
    _cbc(B.fh, B.fl, B.fc, b)
    pb = _sh(b.astype(float))
    L = (b > 0) & (pb < 0)
    S = (b < 0) & (pb > 0)
    acc = _Acc(ctx, B)
    acc.bars(1, False, np.nonzero(L)[0])
    acc.bars(-1, False, np.nonzero(S)[0])
    return acc.ev(flip_exit=(b < 0, b > 0))


@lux("L0589")
def l0589(ctx, p):
    """Exhaustion Bar (LuxAlgo): after a move of at least `move_atr` x ATR(`atr_len`) over the `lookback` bars (the
    highest close of those bars minus the previous close, for a decline), the bar makes a fresh `lookback`-bar extreme
    on a range >= `wide_mult` x the `eff_len`-bar average range before it, and closes within `close_pct` % of its
    opposite extreme, back inside the prior bars' range. Entry at its close, against the move (a selling exhaustion ->
    CE, buying -> PE). Volume spike: skipped (no index volume, as the page does without volume). Index stop: the wick
    tip (a close accepted beyond it)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    n_ = int(p["lookback"])
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        rng = h - l
        atr = I.atr(h, l, c, p["atr_len"])
        prior_hi_c = _sh(I.rmax(c, n_), 1)
        prior_lo = _sh(I.rmin(l, n_), 1)
        pat = (prior_hi_c - _sh(c) >= p["move_atr"] * _sh(atr)) & (l < prior_lo)
        pat &= (rng >= p["wide_mult"] * _avg_before(rng, p["eff_len"], 1)) & (c >= h - p["close_pct"] / 100.0 * rng)
        pat &= c >= prior_lo
        q = np.nonzero(pat)[0]
        acc.bars(sd, flip, q, stop=l[q])
    return acc.ev()


@lux("L0590")
def l0590(ctx, p):
    """Three Bar Reversal Pattern (LuxAlgo, pattern type All): bar 1 bearish, bar 2 bearish with a lower high and a lower
    low than bar 1 (the move extends), bar 3 bullish with its high above bar 1's high (Normal: the high clears it;
    Enhanced: the close does too) -> CE at bar 3's close; mirror -> PE. No trend filter (None). No index exit on the
    page."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        o1, h1, l1, c1 = _sh(o, 2), _sh(h, 2), _sh(l, 2), _sh(c, 2)
        o2, h2, l2, c2 = _sh(o, 1), _sh(h, 1), _sh(l, 1), _sh(c, 1)
        ok = (c1 < o1) & (c2 < o2) & (h2 < h1) & (l2 < l1) & (c > o) & (h > h1)
        acc.bars(sd, flip, np.nonzero(ok)[0])
    return acc.ev()


def _doji_t(ctx, p, sd):
    """Dragonfly (bullish) / gravestone (bearish, mirrored) doji with a close confirmation."""
    B = ctx.bars(p["tf"])
    flip = sd < 0
    (o, h, l, c), _ = _frames(B, ctx, flip)
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    atr = I.atr(h, l, c, p["atr_len"])
    sma = I.sma(c, p["trend_len"])
    pat = (rng > 0) & (body <= p["max_body"] / 100.0 * rng) & (ush <= p["max_shadow"] / 100.0 * rng)
    pat &= (lsh >= p["shadow_body"] * body) & (lsh >= p["shadow_atr"] * atr) & (c < sma)
    q = np.nonzero(pat)[0]
    out = np.full(len(q), -1, np.int64)
    _scan_bars(h, l, c, q.astype(np.int64), int(p["confirm"]), top[q], l[q], 1, 1, out)
    m = out >= 0
    acc = _Acc(ctx, B)
    acc.bars(sd, flip, out[m], stop=l[q][m])
    return acc.ev()


@lux("L0596")
def l0596(ctx, p):
    """Gravestone Doji (LuxAlgo, bearish): body <= `max_body` % of the range, lower shadow <= `max_shadow` % of it, upper
    shadow >= `shadow_body` x body and >= `shadow_atr` x ATR(`atr_len`), closing above SMA(`trend_len`) (Require Prior
    Advance). Confirmation: a close below the body within `confirm` bars -> PE at that close; a close above the shadow
    high first invalidates. Index stop: the shadow high."""
    return _doji_t(ctx, p, -1)


@lux("L0620")
def l0620(ctx, p):
    """Dragonfly Doji (LuxAlgo, bullish): body <= `max_body` % of the range, upper shadow <= `max_shadow` % of it, lower
    shadow >= `shadow_body` x body and >= `shadow_atr` x ATR(`atr_len`), closing below SMA(`trend_len`) (Require Prior
    Decline). Confirmation: a close above the body within `confirm` bars -> CE at that close; a close below the shadow
    low first invalidates. Index stop: the shadow low."""
    return _doji_t(ctx, p, 1)


@lux("L0599")
def l0599(ctx, p):
    """Harami (LuxAlgo): a wide first body (>= `wide_mult` x the `body_len`-bar average body before it) and a second
    real body inside it, at most `max_inner` % of it; bullish (first candle bearish) only when the first close is below
    SMA(`trend_len`), bearish mirrored. Resolution on the first body: a close beyond its far end (the trigger: the
    bearish first candle's open) within `ext` bars confirms -> CE / PE at that close; a close through its near end (the
    void level) first cancels. Index stop: the void level."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
        avg = _avg_before(body, p["body_len"], 2)
        sma = I.sma(c, p["trend_len"])
        o1, c1, b1 = _sh(o), _sh(c), _sh(body)
        pat = (c1 < o1) & (b1 >= p["wide_mult"] * avg) & (top <= o1) & (bot >= c1) & (body <= p["max_inner"] / 100.0 * b1)
        pat &= c1 < _sh(sma)
        q = np.nonzero(pat)[0]
        out = np.full(len(q), -1, np.int64)
        _scan_bars(h, l, c, q.astype(np.int64), int(p["ext"]), o1[q], c1[q], 1, 1, out)
        m = out >= 0
        acc.bars(sd, flip, out[m], stop=c1[q][m])
    return acc.ev()


@njit(cache=True)
def _ih_scan(fo, fh, fl, fc, p, w, top, ph, pl, out):
    """Inverted hammer confirmation: bar p+1 gapping above the body, closing bullish or trading above the pattern high;
    bars p+2..p+w trading above the pattern high; a low below the pattern low first invalidates."""
    n = len(fc)
    for k in range(len(p)):
        out[k] = -1
        for q in range(p[k] + 1, min(p[k] + w, n - 1) + 1):
            if fl[q] < pl[k]:
                break
            if fh[q] > ph[k] or (q == p[k] + 1 and (fo[q] > top[k] or fc[q] > fo[q])):
                out[k] = q
                break


@lux("L0601")
def l0601(ctx, p):
    """Inverted Hammer (LuxAlgo, bullish): upper shadow >= `shadow_body` x body, lower shadow <= `max_lower` % of the
    range, body >= `min_body` % of it, closing below SMA(`trend_len`) (Decline Detection: Price Below SMA). Confirmation
    within `confirm` bars: the next candle gapping above the body or closing bullish, or any bar trading above the
    pattern high -> CE at that bar's close; a low below the pattern low first invalidates. Index stop: the pattern
    low."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    sma = I.sma(c, p["trend_len"])
    pat = (rng > 0) & (ush >= p["shadow_body"] * body) & (lsh <= p["max_lower"] / 100.0 * rng)
    pat &= (body >= p["min_body"] / 100.0 * rng) & (c < sma)
    q = np.nonzero(pat)[0]
    out = np.full(len(q), -1, np.int64)
    _ih_scan(o, h, l, c, q.astype(np.int64), int(p["confirm"]), top[q], h[q], l[q], out)
    m = out >= 0
    acc = _Acc(ctx, B)
    acc.bars(1, False, out[m], stop=l[q][m])
    return acc.ev()


@lux("L0607")
def l0607(ctx, p):
    """Classic Bar Setups (LuxAlgo): three working stop orders, decided on 1-minute rows. Oops (Larry Williams): the
    session opens below the previous session's low -> CE when a minute trades back above that low (above the previous
    high -> PE below it). 80-20: the previous session opened in its top `zone_pct` % and closed in its bottom `zone_pct` %
    -> once today trades below its low, CE when a later minute trades back above it (mirror -> PE). Gimmee bar (tf bars,
    only while ADX(`adx_len`) < `adx_thr`): a bar whose low reaches the lower Bollinger(`bb_len`, `bb_mult`) band and
    closes up -> CE when a minute of the next bar trades above its high (the upper band mirrored -> PE). Index stop: the
    session low / high so far (Oops, 80-20) or the gimmee bar's far extreme."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    nd = ctx.nd
    pO = I._shift1(ctx.dO)
    rows = np.arange(N)[None, :]
    lo_, hi_ = WIN
    for sd, flip in _sides():
        (o, h, l, c), (H, L, C) = _frames(B, ctx, flip)
        if not flip:
            dO, pHl, pLl, pCl, pOl = ctx.dO, ctx.pH, ctx.pL, ctx.pC, pO
        else:
            dO, pHl, pLl, pCl, pOl = -ctx.dO, -ctx.pL, -ctx.pH, -ctx.pC, -pO
        runL = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=1)
        # Oops: open below the previous low, then a trade back above it
        oops = (dO < pLl)[:, None] & (H > pLl[:, None])
        # 80-20: yesterday opened at its top and closed at its bottom; today: a trade below its low arms, then back above
        rg = pHl - pLl
        e8020 = (pOl - pLl >= (1 - p["zone_pct"] / 100.0) * rg) & (pCl - pLl <= p["zone_pct"] / 100.0 * rg) & (rg > 0)
        armed = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=1) < pLl[:, None]
        armed_prev = np.zeros_like(armed)
        armed_prev[:, 1:] = armed[:, :-1]
        s8020 = e8020[:, None] & armed_prev & (H > pLl[:, None])
        for m in (oops, s8020):
            m = m & np.isfinite(C)
            first = m & (np.cumsum(m, axis=1) == 1) & (rows >= lo_) & (rows <= hi_)
            di, rr = np.nonzero(first)
            acc.minutes(sd, flip, di, rr, stop=runL[di, rr])
        # gimmee bar on tf bars
        _, adxv = None, I.adx(B.fh, B.fl, B.fc, p["adx_len"])[2]
        lb, mid, ub = I.boll(c, p["bb_len"], p["bb_mult"])
        pat = (adxv < p["adx_thr"]) & (l <= lb) & (c > o)
        q = np.nonzero(pat)[0]
        _min_trigger(acc, sd, flip, q, h[q], np.full(len(q), NAN), 1, stop=l[q])
    return acc.ev()


@lux("L0608")
def l0608(ctx, p):
    """Spinning Top (LuxAlgo, Context Any): body between `min_body` % and `max_body` % of the range, each shadow longer
    than `shadow_body` x the body, body midpoint inside the central `center_pct` % of the range. Resolution within one bar
    (`res_win` = 1): the next close above the pattern high -> CE, below its low -> PE, at that close. No index exit."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    mb, mr = 0.5 * (top + bot), 0.5 * (h + l)
    pat = (rng > 0) & (body <= p["max_body"] / 100.0 * rng) & (body > p["min_body"] / 100.0 * rng)
    pat &= (ush > p["shadow_body"] * body) & (lsh > p["shadow_body"] * body)
    pat &= np.abs(mb - mr) <= 0.5 * p["center_pct"] / 100.0 * rng
    pp = _sh(pat.astype(float)) > 0.5
    acc = _Acc(ctx, B)
    acc.bars(1, False, np.nonzero(pp & (c > _sh(h)))[0])
    acc.bars(-1, False, np.nonzero(pp & (c < _sh(l)))[0])
    return acc.ev()


@lux("L0609")
def l0609(ctx, p):
    """Three Black Crows (LuxAlgo, bearish): after an advance (Context Either: the close before the pattern above
    SMA(`ctx_len`) or above the close `ctx_len` bars earlier), three long dark candles (body >= `long_mult` x the
    `body_len`-bar average body before the pattern), each lower shadow <= `low_tol` % of its body, each opening inside the
    prior body and closing lower, bodies similar (smallest >= `sim_pct` % of the largest); overlapping prints suppressed
    (not one bar after another). Entry at the third crow's close -> PE. No index exit on the page."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    avg = _avg_before(body, p["body_len"], 3)
    sma = I.sma(c, p["ctx_len"])
    ok = np.ones(len(c), bool)
    bs = []
    for k in range(3):
        ok &= (_sh(c, k) < _sh(o, k)) & (_sh(body, k) >= p["long_mult"] * avg) & (_sh(lsh, k) <= p["low_tol"] / 100.0 * _sh(body, k))
        bs.append(_sh(body, k))
        if k < 2:
            ok &= (_sh(o, k) <= _sh(o, k + 1)) & (_sh(o, k) >= _sh(c, k + 1)) & (_sh(c, k) < _sh(c, k + 1))
    bmin, bmax = np.minimum.reduce(bs), np.maximum.reduce(bs)
    ok &= bmin >= p["sim_pct"] / 100.0 * bmax
    c0 = _sh(c, 3)
    ok &= (c0 > _sh(sma, 3)) | (c0 > _sh(c, 3 + int(p["ctx_len"])))
    ok &= ~(_sh(ok.astype(float)) > 0.5)
    acc = _Acc(ctx, B)
    acc.bars(-1, False, np.nonzero(ok)[0])
    return acc.ev()


@lux("L0613")
def l0613(ctx, p):
    """Hikkake (LuxAlgo): an inside bar (high below and low above the mother bar's); the next bar breaks exactly one of
    its sides (the false break); a 1-minute trade back through the inside bar's opposite extreme within `trig_win` bars
    after the false break (Trigger Condition: Wick, same session) -> the snap-back direction (a false break down -> CE,
    up -> PE). Index stop: the false break's extreme."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        hi_, li_ = _sh(h), _sh(l)                      # the inside bar (one bar back)
        inside = (hi_ < _sh(h, 2)) & (li_ > _sh(l, 2))
        fb = inside & (l < li_) & (h <= hi_)            # this bar breaks only the low
        q = np.nonzero(fb)[0]
        _min_trigger(acc, sd, flip, q, hi_[q], np.full(len(q), NAN), int(p["trig_win"]), stop=l[q])
    return acc.ev()


@lux("L0616")
def l0616(ctx, p):
    """Three Inside Up / Down (LuxAlgo, strict): a long first candle against the reversal (body >= `long_mult` x the
    `body_len`-bar average body before it; its close below / above SMA(`trend_len`)), an opposite-coloured second body
    inside the first body, then a third candle closing beyond the first candle's extreme (high for up, low for down)
    with a decisive body (>= `min_body` % of its range). Entry at the third close (up -> CE, down -> PE). Index stop:
    the pattern's far extreme (a close back through it)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
        avg = _avg_before(body, p["body_len"], 3)
        sma = I.sma(c, p["trend_len"])
        o1, h1, l1, c1, b1 = _sh(o, 2), _sh(h, 2), _sh(l, 2), _sh(c, 2), _sh(body, 2)
        o2, c2, l2 = _sh(o, 1), _sh(c, 1), _sh(l, 1)
        ok = (c1 < o1) & (b1 >= p["long_mult"] * avg) & (c1 < _sh(sma, 2)) & (c2 > o2) & (c2 <= o1) & (o2 >= c1)
        ok &= (c > h1) & (rng > 0) & (body >= p["min_body"] / 100.0 * rng)
        q = np.nonzero(ok)[0]
        lo3 = np.minimum.reduce([l1, l2, l])
        acc.bars(sd, flip, q, stop=lo3[q])
    return acc.ev()


@lux("L0619")
def l0619(ctx, p):
    """Piercing Line (LuxAlgo, bullish): a long bearish candle (body >= `long_mult` x the `body_len`-bar average body
    before it) closing below SMA(`trend_len`), then a candle opening below its close (Classic open) and closing more than
    `pen_pct` % up its body but below its open. Trigger: a 1-minute high above the pattern high within `ext` bars (same
    session) -> CE; a trade below the second candle's low first invalidates. Index stop: the second candle's low."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body = np.abs(c - o)
    avg = _avg_before(body, p["body_len"], 2)
    sma = I.sma(c, p["trend_len"])
    o1, h1, c1, b1 = _sh(o), _sh(h), _sh(c), _sh(body)
    pat = (c1 < o1) & (b1 >= p["long_mult"] * avg) & (c1 < _sh(sma)) & (o < c1)
    pat &= (c > c1 + p["pen_pct"] / 100.0 * b1) & (c < o1)
    q = np.nonzero(pat)[0]
    acc = _Acc(ctx, B)
    _min_trigger(acc, 1, False, q, np.maximum(h1, h)[q], l[q], int(p["ext"]), stop=l[q])
    return acc.ev()


@njit(cache=True)
def _bracket(fh, fl, fc, p, w, out, side):
    """High-wave bracket: the first later close above the candle's high (+1) or below its low (-1) within w bars."""
    n = len(fc)
    for k in range(len(p)):
        out[k] = -1
        side[k] = 0
        for q in range(p[k] + 1, min(p[k] + w, n - 1) + 1):
            if fc[q] > fh[p[k]]:
                out[k], side[k] = q, 1
                break
            if fc[q] < fl[p[k]]:
                out[k], side[k] = q, -1
                break


@lux("L0623")
def l0623(ctx, p):
    """High-wave Candle (LuxAlgo, Context Any): both shadows >= `shadow_body` x the body and >= `shadow_avg` x the
    `avg_len`-bar average range before it, body between `min_body` % and `max_body` % of the range with its midpoint
    within `center_pct` % of the range from the bar's middle. The bracket resolves on the first later close beyond the
    candle's high (-> CE) or low (-> PE), tracked up to `max_bars` bars (the page sets no limit; stated). Index stop:
    the opposite end of the bracket."""
    B = ctx.bars(p["tf"])
    o, h, l, c = B.fo, B.fh, B.fl, B.fc
    body, rng, top, bot, ush, lsh = _cndl(o, h, l, c)
    avr = _avg_before(rng, p["avg_len"], 1)
    mb, mr = 0.5 * (top + bot), 0.5 * (h + l)
    pat = (rng > 0) & (ush >= p["shadow_body"] * body) & (lsh >= p["shadow_body"] * body)
    pat &= (ush >= p["shadow_avg"] * avr) & (lsh >= p["shadow_avg"] * avr)
    pat &= (body <= p["max_body"] / 100.0 * rng) & (body >= p["min_body"] / 100.0 * rng)
    pat &= np.abs(mb - mr) <= p["center_pct"] / 100.0 * rng
    q = np.nonzero(pat)[0]
    out, side = np.full(len(q), -1, np.int64), np.zeros(len(q), np.int64)
    _bracket(h, l, c, q.astype(np.int64), int(p["max_bars"]), out, side)
    acc = _Acc(ctx, B)
    mu, md = side > 0, side < 0
    acc.bars(1, False, out[mu], stop=l[q][mu])
    acc.bars(-1, False, out[md], stop=h[q][md])
    return acc.ev()


@lux("L0625")
def l0625(ctx, p):
    """Matching Low / High (LuxAlgo): two adjacent bearish closes (matching low) agreeing within `tol_atr` % of
    ATR(`vol_len`), after a decline (the first close below SMA(`trend_len`)), the second candle pulling away below the
    tolerance band (the failed intrabar attempt); level = the two closes' midpoint. Resolution within `res_win` bars:
    the first close above the band (held, the reversal side) -> CE at that close; a close below the band first retires
    it (continuation, no trade). Matching high mirrored -> PE. Index stop: the band's far edge (just past the matched
    closes)."""
    B = ctx.bars(p["tf"])
    acc = _Acc(ctx, B)
    for sd, flip in _sides():
        (o, h, l, c), _ = _frames(B, ctx, flip)
        atr = I.atr(h, l, c, p["vol_len"])
        sma = I.sma(c, p["trend_len"])
        tol = p["tol_atr"] / 100.0 * atr
        o1, c1 = _sh(o), _sh(c)
        lvl = 0.5 * (c + c1)
        pat = (c1 < o1) & (c < o) & (np.abs(c - c1) <= tol) & (c1 < _sh(sma)) & (l < lvl - tol)
        q = np.nonzero(pat)[0]
        out = np.full(len(q), -1, np.int64)
        _scan_bars(h, l, c, q.astype(np.int64), int(p["res_win"]), (lvl + tol)[q], (lvl - tol)[q], 1, 1, out)
        m = out >= 0
        acc.bars(sd, flip, out[m], stop=(lvl - tol)[q][m])
    return acc.ev()
