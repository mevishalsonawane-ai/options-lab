"""R229 slice h (PREREG.md): Machine Learning / Time, Sessions & Seasonality / Breadth, Sentiment & External Data / Risk &
Exits / Meta & Composition. Every rule is read on the index (NIFTY / SENSEX minutes); up -> CE, down -> PE.

US-session items are mapped to the NSE clock and say so in their docstring (NSE has no pre-market or overnight trade:
a New York window becomes the matching NSE window counted from 09:15). Where a page gives no number for a setting, the
value used is stated in the docstring and the catalogue notes. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

import r220ind as I
from r220ind import LAST, N, dec, row
from r229sig import WIN, lux


# ================================================================================================ small helpers
def _col(a, nb):
    return np.repeat(np.asarray(a, float)[:, None], nb, 1)


def _bar_sum(ctx, a, tf):
    """Per tf-bar sum of a minute series (nd, 375); NaN where the bar has no finite minute."""
    nd = ctx.nd
    nb = -(-N // tf)
    pad = nb * tf - N
    x = np.concatenate([np.asarray(a, float), np.full((nd, pad), np.nan)], 1).reshape(nd, nb, tf)
    ok = np.isfinite(x).any(2)
    return np.where(ok, np.nansum(np.where(np.isfinite(x), x, 0.0), 2), np.nan)


def _flip_entries(B, d, lo=WIN[0], hi=WIN[1]):
    """Always-in state d (+1 / -1, 0 = undefined) on B's grid: entries where it turns up / down, exit on the opposite
    state."""
    d = np.asarray(d, float)
    pd_ = B.prev(d)
    L = (d > 0) & (pd_ < 0)
    S = (d < 0) & (pd_ > 0)
    e = I.from_bars(B, L, S, lo=lo, hi=hi)
    return e, (d < 0, d > 0)


def _adr(ctx, n):
    """Average daily high-low range over the n PREVIOUS sessions (today never included)."""
    rng = pd.Series(ctx._dH - ctx._dL).rolling(n, min_periods=n).mean().to_numpy()
    return I._shift1(rng)


# ================================================================================================ numba kernels
@njit(cache=True)
def _safezone(h, l, c, n, k):
    """Elder SafeZone stop & flip on closes: long stop = previous bar's low - k x mean downside penetration (over the
    penetrating bars of the last n), ratcheting up; short stop mirror; a close through the stop in force flips."""
    m = len(c)
    d = np.zeros(m)
    cur = 0.0
    lvl = np.nan
    for i in range(m):
        if i < n + 1 or not (c[i] == c[i]):
            d[i] = cur
            continue
        sdn, ndn, sup, nup = 0.0, 0, 0.0, 0
        for j in range(i - n + 1, i + 1):
            pdn = l[j - 1] - l[j]
            pup = h[j] - h[j - 1]
            if pdn > 0:
                sdn += pdn
                ndn += 1
            if pup > 0:
                sup += pup
                nup += 1
        adn = sdn / ndn if ndn > 0 else 0.0
        aup = sup / nup if nup > 0 else 0.0
        if cur == 0.0:
            cur = 1.0 if c[i] >= c[i - 1] else -1.0
            lvl = l[i] - k * adn if cur > 0 else h[i] + k * aup
        elif cur > 0:
            if c[i] < lvl:
                cur = -1.0
                lvl = h[i] + k * aup
            else:
                lvl = max(lvl, l[i] - k * adn)
        else:
            if c[i] > lvl:
                cur = 1.0
                lvl = l[i] - k * adn
            else:
                lvl = min(lvl, h[i] + k * aup)
        d[i] = cur
    return d


@njit(cache=True)
def _trail_flip(c, dist):
    """Close-based trailing stop & flip: long stop = max(stop, close - dist), a close under the stop in force flips to
    short with stop = close + dist (ratcheting down), and back."""
    m = len(c)
    d = np.zeros(m)
    cur = 0.0
    lvl = np.nan
    for i in range(m):
        x = c[i]
        if not (x == x) or not (dist[i] == dist[i]):
            d[i] = cur
            continue
        if cur == 0.0:
            cur = 1.0
            lvl = x - dist[i]
        elif cur > 0:
            if x < lvl:
                cur = -1.0
                lvl = x + dist[i]
            else:
                lvl = max(lvl, x - dist[i])
        else:
            if x > lvl:
                cur = 1.0
                lvl = x - dist[i]
            else:
                lvl = min(lvl, x + dist[i])
        d[i] = cur
    return d


@njit(cache=True)
def _ms_trail(h, l, c, sh1, sl1, incr):
    """Market-structure trailing stop: a close above the last confirmed swing high while structure is bearish is a
    bullish CHoCH (state +1); the stop resets to the lowest low of the bearish leg and then rises by incr x each new
    high made since the CHoCH. Mirror for bearish. Returns state, CHoCH flags (+1 / -1) and 'stop broken' flags."""
    m = len(c)
    os_ = np.zeros(m)
    ch = np.zeros(m)
    brk = np.zeros(m)
    cur = 0.0
    ts = np.nan
    mx, mn = np.nan, np.nan
    leg_lo, leg_hi = np.inf, -np.inf
    used_h, used_l = np.nan, np.nan
    for i in range(m):
        x = c[i]
        if not (x == x):
            os_[i] = cur
            continue
        leg_lo = min(leg_lo, l[i])
        leg_hi = max(leg_hi, h[i])
        if sh1[i] == sh1[i] and x > sh1[i] and sh1[i] != used_h:
            used_h = sh1[i]
            if cur <= 0:
                cur = 1.0
                ch[i] = 1.0
                ts = leg_lo
                mx = h[i]
                leg_hi = h[i]
        if sl1[i] == sl1[i] and x < sl1[i] and sl1[i] != used_l:
            used_l = sl1[i]
            if cur >= 0 and ch[i] == 0.0:
                cur = -1.0
                ch[i] = -1.0
                ts = leg_hi
                mn = l[i]
                leg_lo = l[i]
        if ch[i] == 0.0:
            if cur > 0:
                if h[i] > mx:
                    ts += (h[i] - mx) * incr
                    mx = h[i]
                if x < ts:
                    brk[i] = 1.0
            elif cur < 0:
                if l[i] < mn:
                    ts -= (mn - l[i]) * incr
                    mn = l[i]
                if x > ts:
                    brk[i] = 1.0
        os_[i] = cur
    return os_, ch, brk


@njit(cache=True)
def _fib_trail(c, sh1, sl1, f):
    """Fibonacci trailing stop: swing range R = last confirmed swing high H - low L. Up: stop = max(stop, L + f x R);
    a close under it flips down with stop = H - f x R, ratcheting down; a close above it flips up."""
    m = len(c)
    d = np.zeros(m)
    cur = 0.0
    lvl = np.nan
    for i in range(m):
        x, H, L = c[i], sh1[i], sl1[i]
        if not (x == x) or not (H == H) or not (L == L):
            d[i] = cur
            continue
        R = abs(H - L)
        up_c = min(H, L) + f * R
        dn_c = max(H, L) - f * R
        if cur == 0.0:
            cur = 1.0 if x > up_c else -1.0
            lvl = up_c if cur > 0 else dn_c
        elif cur > 0:
            if x < lvl:
                cur = -1.0
                lvl = dn_c
            else:
                lvl = max(lvl, up_c)
        else:
            if x > lvl:
                cur = 1.0
                lvl = up_c
            else:
                lvl = min(lvl, dn_c)
        d[i] = cur
    return d


@njit(cache=True)
def _line_break(c, nl):
    """n-line break on closes: continuation = a close beyond the last line; reversal (turnaround) = a close beyond the
    extreme of the last nl lines. Returns the direction after each close (+1 / -1, 0 before the first line)."""
    m = len(c)
    d = np.zeros(m)
    tops = np.full(nl, np.nan)
    bots = np.full(nl, np.nan)
    cnt = 0
    cur = 0.0
    ref = np.nan
    for i in range(m):
        x = c[i]
        if not (x == x):
            d[i] = cur
            continue
        if not (ref == ref):
            ref = x
            d[i] = cur
            continue
        if cnt == 0:
            if x != ref:
                cur = 1.0 if x > ref else -1.0
                tops[0], bots[0] = max(x, ref), min(x, ref)
                cnt = 1
            d[i] = cur
            continue
        k = min(cnt, nl)
        hi_ = -1e18
        lo_ = 1e18
        for j in range(k):
            hi_ = max(hi_, tops[j])
            lo_ = min(lo_, bots[j])
        lt, lb = tops[0], bots[0]
        new = False
        if cur > 0:
            if x > lt:
                nt, nb_ = x, lt
                new = True
            elif x < lo_:
                nt, nb_ = lb, x
                cur = -1.0
                new = True
        else:
            if x < lb:
                nt, nb_ = lb, x
                new = True
            elif x > hi_:
                nt, nb_ = x, lt
                cur = 1.0
                new = True
        if new:
            for j in range(nl - 1, 0, -1):
                tops[j], bots[j] = tops[j - 1], bots[j - 1]
            tops[0], bots[0] = nt, nb_
            cnt += 1
        d[i] = cur
    return d


@njit(cache=True)
def _kagi(c, rev):
    """Kagi on closes with a reversal amount rev (per close): the line turns after a full reversal; yang (+1) once a
    close exceeds the prior shoulder (the last turning high), yin (-1) once it breaks the prior waist (the last turning
    low). Returns the yang / yin state."""
    m = len(c)
    st = np.zeros(m)
    dirn = 0.0
    ext = np.nan
    sh, wa = np.nan, np.nan
    s = 0.0
    for i in range(m):
        x = c[i]
        r = rev[i]
        if not (x == x) or not (r == r):
            st[i] = s
            continue
        if not (ext == ext):
            ext = x
            dirn = 1.0
            st[i] = s
            continue
        if sh == sh and x > sh:
            s = 1.0
        if wa == wa and x < wa:
            s = -1.0
        if dirn > 0:
            if x > ext:
                ext = x
            elif x <= ext - r:
                sh = ext
                dirn = -1.0
                ext = x
        else:
            if x < ext:
                ext = x
            elif x >= ext + r:
                wa = ext
                dirn = 1.0
                ext = x
        st[i] = s
    return st


@njit(cache=True)
def _pnf(h, l, box, nrev):
    """Point & Figure from highs / lows, box per bar, nrev-box reversal. Returns +1 on the bar an X column first rises
    one box past the previous X column's top (double-top buy), -1 when an O column first falls past the previous O
    column's bottom (double-bottom sell), else 0."""
    m = len(h)
    sig = np.zeros(m)
    col = 0.0
    top, bot = np.nan, np.nan
    pxt, pob = np.nan, np.nan
    fired = False
    for i in range(m):
        b = box[i]
        if not (h[i] == h[i]) or not (l[i] == l[i]) or not (b == b) or b <= 0:
            continue
        if col == 0.0:
            if not (top == top):
                top, bot = h[i], l[i]
                continue
            if h[i] >= top + b:
                col = 1.0
                top = top + np.floor((h[i] - top) / b) * b
                fired = False
            elif l[i] <= bot - b:
                col = -1.0
                bot = bot - np.floor((bot - l[i]) / b) * b
                fired = False
            continue
        if col > 0:
            if h[i] >= top + b:
                top = top + np.floor((h[i] - top) / b) * b
            elif l[i] <= top - nrev * b:
                pxt = top
                col = -1.0
                bot = top - np.floor((top - l[i]) / b) * b
                fired = False
        else:
            if l[i] <= bot - b:
                bot = bot - np.floor((bot - l[i]) / b) * b
            elif h[i] >= bot + nrev * b:
                pob = bot
                col = 1.0
                top = bot + np.floor((h[i] - bot) / b) * b
                fired = False
        if not fired:
            if col > 0 and pxt == pxt and top > pxt:
                sig[i] = 1.0
                fired = True
            elif col < 0 and pob == pob and bot < pob:
                sig[i] = -1.0
                fired = True
    return sig


@njit(cache=True)
def _bagging(f1, f2, f3, c, cnt, n, hz, kk):
    """Bagged k-NN: at bar t the training set is the n samples s = t-hz-n+1 .. t-hz (label +1 if c[s+hz] > c[s] else -1,
    known at t), features z-scored on that window; each member m draws its bootstrap multiset cnt[m] (fixed, seed 1) and
    averages the labels of its kk nearest drawn samples (Euclidean); the prediction is the members' mean (-1 .. +1)."""
    m = len(c)
    out = np.full(m, np.nan)
    B = cnt.shape[0]
    X = np.empty((n, 3))
    y = np.empty(n)
    dist = np.empty(n)
    for t in range(hz + n - 1, m):
        s0 = t - hz - n + 1
        ok = True
        for j in range(n):
            s = s0 + j
            a, b_, c3 = f1[s], f2[s], f3[s]
            if not (a == a) or not (b_ == b_) or not (c3 == c3) or not (c[s] == c[s]) or not (c[s + hz] == c[s + hz]):
                ok = False
                break
            X[j, 0], X[j, 1], X[j, 2] = a, b_, c3
            y[j] = 1.0 if c[s + hz] > c[s] else -1.0
        q0, q1, q2 = f1[t], f2[t], f3[t]
        if not ok or not (q0 == q0) or not (q1 == q1) or not (q2 == q2):
            continue
        q = np.array([q0, q1, q2])
        for f in range(3):
            mu = 0.0
            for j in range(n):
                mu += X[j, f]
            mu /= n
            sd = 0.0
            for j in range(n):
                sd += (X[j, f] - mu) ** 2
            sd = np.sqrt(sd / n)
            if sd <= 0:
                sd = 1.0
            q[f] = (q[f] - mu) / sd
            for j in range(n):
                X[j, f] = (X[j, f] - mu) / sd
        for j in range(n):
            dist[j] = (X[j, 0] - q[0]) ** 2 + (X[j, 1] - q[1]) ** 2 + (X[j, 2] - q[2]) ** 2
        order = np.argsort(dist, kind="mergesort")
        tot = 0.0
        for mm in range(B):
            need = kk
            acc = 0.0
            for oo in range(n):
                j = order[oo]
                w = cnt[mm, j]
                if w <= 0:
                    continue
                take = w if w < need else need
                acc += take * y[j]
                need -= take
                if need == 0:
                    break
            tot += acc / (kk - need)
        out[t] = tot / B
    return out


@njit(cache=True)
def _acd(C, orh, orl, a_up, a_dn, c_up, c_dn, r0, hold, hi):
    """ACD on 1-minute closes per day: A up / down = a close held beyond A for `hold` minutes; a failed A (A touched by
    a close, then a close back inside the opening range) arms the opposite C, taken when held beyond C for `hold`
    minutes; after a failed A the opposite A is not taken (its C replaces it). Each signal at most once a day. Returns L, S masks and the per-minute stop level of A trades (the OR edge;
    NaN for C trades)."""
    nd = C.shape[0]
    L = np.zeros(C.shape, np.bool_)
    S = np.zeros(C.shape, np.bool_)
    stop = np.full(C.shape, np.nan)
    for i in range(nd):
        if not (orh[i] == orh[i]) or not (a_up[i] == a_up[i]):
            continue
        nu = nd_ = ncu = ncd = 0
        au_t = ad_t = False
        fail_u = fail_d = False
        done_au = done_ad = done_cu = done_cd = False
        for r in range(r0, hi + 1):
            x = C[i, r]
            if not (x == x):
                continue
            nu = nu + 1 if x > a_up[i] else 0
            nd_ = nd_ + 1 if x < a_dn[i] else 0
            if x > a_up[i]:
                au_t = True
            if x < a_dn[i]:
                ad_t = True
            if au_t and x < orh[i]:
                fail_u = True
            if ad_t and x > orl[i]:
                fail_d = True
            ncd = ncd + 1 if (fail_u and x < c_dn[i]) else 0
            ncu = ncu + 1 if (fail_d and x > c_up[i]) else 0
            if nu >= hold and not done_au and not fail_d:
                L[i, r] = True
                stop[i, r] = orh[i]
                done_au = True
            elif nd_ >= hold and not done_ad and not fail_u:
                S[i, r] = True
                stop[i, r] = orl[i]
                done_ad = True
            elif ncd >= hold and not done_cd:
                S[i, r] = True
                done_cd = True
            elif ncu >= hold and not done_cu:
                L[i, r] = True
                done_cu = True
    return L, S, stop


@njit(cache=True)
def _atr_trail_rows(C, i, t, side, dist, out):
    """For each entry: the first later minute (same day) whose close is beyond the trail = best close since the
    decision -/+ dist (fixed at entry); out = that row + 1 (the next minute's open), -1 if none."""
    for k in range(len(i)):
        out[k] = -1
        best = C[i[k], t[k]]
        if not (best == best) or not (dist[k] == dist[k]):
            continue
        for r in range(t[k] + 1, C.shape[1]):
            x = C[i[k], r]
            if not (x == x):
                continue
            if side[k] > 0:
                if x < best - dist[k]:
                    out[k] = r + 1
                    break
                best = max(best, x)
            else:
                if x > best + dist[k]:
                    out[k] = r + 1
                    break
                best = min(best, x)


# ================================================================================================ Machine Learning
@lux("L0751")
def l0751(ctx, p):
    """Logistic Signal Calibration (LuxAlgo) on tf-minute bars: three features z-scored over the last `norm` bars -
    momentum = close - close[mom] (14), trend = close - SMA(trend) (50), volume flow = sum over `vol` (20) bars of
    sign(close change) x bar volume, with the ATM CE+PE option volume of the bar as the index-volume proxy - summed with
    coefficients 1 and intercept 0 into log-odds and mapped through the sigmoid. The score crossing above `bull` (0.7)
    -> CE; crossing below `bear` (0.3) -> PE. Decisions 09:30-14:30. No index exit (the page's 10-bar horizon only
    grades the score)."""
    B = ctx.bars(p["tf"])
    c = B.fc
    av = ctx.atmvol if ctx.atmvol is not None else np.full((ctx.nd, N), np.nan)
    vol = _bar_sum(ctx, av, p["tf"]).reshape(-1)
    mom = c - I.shift(c, p["mom"])
    trd = c - I.sma(c, p["trend"])
    ch = np.sign(c - I.shift(c, 1))
    vf = pd.Series(ch * vol).rolling(p["vol"], min_periods=p["vol"]).sum().to_numpy()

    def z(x):
        s = pd.Series(x)
        m = s.rolling(p["norm"], min_periods=p["norm"]).mean()
        sd = s.rolling(p["norm"], min_periods=p["norm"]).std(ddof=0)
        return ((s - m) / sd.replace(0, np.nan)).to_numpy()

    with np.errstate(all="ignore"):
        lo_ = z(mom) + z(trd) + z(vf)
        sc = B.grid(1.0 / (1.0 + np.exp(-lo_)))
    L = I.cross_up(sc, np.full(sc.shape, p["bull"]), B)
    S = I.cross_dn(sc, np.full(sc.shape, p["bear"]), B)
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])


_BAG_CNT = {}


def _bag_counts(B_, n, seed=1):
    key = (B_, n, seed)
    if key not in _BAG_CNT:
        draw = np.random.default_rng(seed).integers(0, n, (B_, n))
        _BAG_CNT[key] = np.stack([np.bincount(r, minlength=n) for r in draw]).astype(np.int64)
    return _BAG_CNT[key]


@lux("L0753")
def l0753(ctx, p):
    """Bagging (LuxAlgo) on tf-minute bars: `reps` (50) k-NN members (k = `k`, 5), each on its own bootstrap resample
    (IID, seed 1, the same draw pattern every bar) of the last `n` (100) labelled bars; features momentum (close -
    close[10]), RSI(14) and the mean-reversion z-score (close - SMA20) / SD20, z-scored on the training window; label =
    the close `hz` (5) bars later above the bar's close (+1) or not (-1), so a sample is used only once its label is
    known. Average aggregation. The bagged prediction crossing above 0 -> CE, below 0 -> PE. 09:30-14:30. Index exit:
    the opposite zero cross."""
    B = ctx.bars(p["tf"])
    c = B.fc
    with np.errstate(all="ignore"):
        f1 = c - I.shift(c, p["mom"])
        f2 = I.rsi(c, p["rsi"])
        f3 = (c - I.sma(c, p["mr"])) / I.rstd(c, p["mr"])
    cnt = _bag_counts(p["reps"], p["n"])
    pr = B.grid(_bagging(f1, f2, f3, c, cnt, p["n"], p["hz"], p["k"]))
    zero = np.zeros(pr.shape)
    L = I.cross_up(pr, zero, B)
    S = I.cross_dn(pr, zero, B)
    e = I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(pr < 0, pr > 0), B=B)


# ================================================================================================ sessions (NSE clock)
@lux("L0754")
def l0754(ctx, p):
    """Asia Sweep Reversals (LuxAlgo), NSE proxy: NSE has no Asia session, so the range formed before today's session
    is the PREVIOUS session's high / low. On tf-minute bars: the day's first bar trading above the previous high is the
    sweep; within `win` (20) bars after it, a close below the last confirmed internal swing low (swings of `swing`
    (5) bars each side, known `swing` bars late) with the close under EMA(`ema`) (200, the trend filter) -> PE. Mirror
    (a sweep of the previous low, then a close above the last swing high, close over the EMA) -> CE. First per side a
    day, 09:30-14:30. No index exit (the page's risk boxes have no stated rule)."""
    B = ctx.bars(p["tf"])
    sh1, _, _, _, sl1, _, _, _ = I.swings(B.fh, B.fl, p["swing"])
    sh1, sl1 = B.grid(sh1), B.grid(sl1)
    em = B.grid(I.ema(B.fc, p["ema"]))
    pH, pL = ctx.pH[:, None], ctx.pL[:, None]
    nb = B.nb
    idx = np.arange(nb)[None, :]
    swh = (B.h > pH) & B.valid
    swl = (B.l < pL) & B.valid
    fh = np.where(swh.any(1), swh.argmax(1), nb + 10)[:, None]
    fl = np.where(swl.any(1), swl.argmax(1), nb + 10)[:, None]
    pc = B.prev(B.c)
    S = (idx > fh) & (idx <= fh + p["win"]) & (B.c < sl1) & (pc >= B.prev(sl1)) & (B.c < em)
    L = (idx > fl) & (idx <= fl + p["win"]) & (B.c > sh1) & (pc <= B.prev(sh1)) & (B.c > em)
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], first="side")


@lux("L0755")
def l0755(ctx, p):
    """8AM 1H Range & Breaks (LuxAlgo), NSE clock: the session's first hour (09:15-10:14 minutes) is the range; the
    first tf-minute bar after it whose high trades above the range high -> CE, whose low trades below the range low ->
    PE (first per side a day), decided at that bar's close, 10:15-14:30. The page's order blocks / inversion FVGs are
    only zones to watch on a failed break: not coded; no index exit."""
    B = ctx.bars(p["tf"])
    r1 = p["range_min"] - 1
    hh, ll = ctx.range_hl(0, r1)
    L = B.h > hh[:, None]
    S = B.l < ll[:, None]
    after = (B.start > r1)[None, :]
    return I.from_bars(B, L & after, S & after, lo=max(WIN[0], r1 + 1), hi=WIN[1], first="side")


@lux("L0756")
def l0756(ctx, p):
    """8am Road Map Zone (LuxAlgo), NSE proxy: NSE has no pre-market trade, so the session's first `or_min` (15)
    minutes stand for the 08:00-08:15 window; the session is graded ONCE at the close of the first tf-minute bar that
    starts at or after 09:30: a close above the range high -> CE, below its low -> PE, inside -> nothing. No index
    exit."""
    B = ctx.bars(p["tf"])
    n = p["or_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    b0 = -(-row("09:30") // p["tf"])
    m = np.zeros(B.nb, bool)
    m[b0] = True
    L = (B.c > hh[:, None]) & m[None, :]
    S = (B.c < ll[:, None]) & m[None, :]
    return I.from_bars(B, L, S, lo=row("09:30"), hi=WIN[1], first="day")


@lux("L0757")
def l0757(ctx, p):
    """Ultimate Opening Range Breakout (LuxAlgo), NSE clock: the first `or_min` (30) minutes' high / low (the page's
    0930-1000 window = the first half hour). The first tf-minute close above the high -> CE (BULL BREAK), below the low
    -> PE (BEAR BREAK), first per side a day, 09:45-14:30. Index exit: the ATR trailing stop - a 1-minute close more
    than `atr_mult` (2) x ATR(14) of the tf bars (at the break) away from the best close since the break."""
    B = ctx.bars(p["tf"])
    n = p["or_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    after = (B.start >= n)[None, :]
    L = (B.c > hh[:, None]) & after
    S = (B.c < ll[:, None]) & after
    e = I.from_bars(B, L, S, lo=max(WIN[0], n), hi=WIN[1], first="side", extra=dict(atr_b=a))
    if len(e):
        out = np.full(len(e), -1, np.int64)
        _atr_trail_rows(ctx.C, e["i"], e["t"], e["side"], p["atr_mult"] * e["atr_b"], out)
        e["xrow"] = out
    return e


@lux("L0759")
def l0759(ctx, p):
    """9:30 AM 15m Fib Breakout (LuxAlgo), NSE clock: the session's first 15-minute candle (09:15-09:29) qualifies when
    its high-low range >= `atr_mult` (1.0) x ATR(`atr_len`, 14) of 15-minute bars (that candle included). A bullish
    candle (close > open) projects the levels up from its low: the first tf-minute bar, 09:30-12:00, whose low reaches
    the `level` (0.5) retracement and closes back above it -> CE (pullback continuation); bearish mirror -> PE. Once a
    day. Index stop: a 1-minute close beyond the candle's far end (its low for CE, high for PE)."""
    B15 = ctx.bars(15)
    a15 = B15.grid(I.atr(B15.fh, B15.fl, B15.fc, p["atr_len"]))[:, 0]
    hh, ll = B15.h[:, 0], B15.l[:, 0]
    op, cl = B15.o[:, 0], B15.c[:, 0]
    q = (hh - ll) >= p["atr_mult"] * a15
    bull, bear = q & (cl > op), q & (cl < op)
    lvl_b = hh - p["level"] * (hh - ll)
    lvl_s = ll + p["level"] * (hh - ll)
    B = ctx.bars(p["tf"])
    after = (B.start >= 15)[None, :]
    L = bull[:, None] & (B.l <= lvl_b[:, None]) & (B.c > lvl_b[:, None]) & after
    S = bear[:, None] & (B.h >= lvl_s[:, None]) & (B.c < lvl_s[:, None]) & after
    e = I.from_bars(B, L, S, lo=row("09:30"), hi=min(dec("12:00"), WIN[1]), first="day",
                    extra=dict(c_hi=_col(hh, B.nb), c_lo=_col(ll, B.nb)))
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, e["c_lo"], e["c_hi"]))


@lux("L0760")
def l0760(ctx, p):
    """Opening Range with Breakouts & Targets (LuxAlgo): the first `or_min` (30) minutes' range; the first tf-minute
    close above its high -> CE, below its low -> PE (first per side a day; No Bias, the default), 09:45-14:30. Index
    stop: the range mean (the page's natural stop) - a 1-minute close back through the midpoint."""
    B = ctx.bars(p["tf"])
    n = p["or_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    after = (B.start >= n)[None, :]
    L = (B.c > hh[:, None]) & after
    S = (B.c < ll[:, None]) & after
    e = I.from_bars(B, L, S, lo=max(WIN[0], n), hi=WIN[1], first="side", extra=dict(mid=_col((hh + ll) / 2, B.nb)))
    return I.exits(ctx, e, stop=e["mid"])


# L0767 is not registered: its entries equal L0306 (slice c) on real data; merged into L0306 by the lead, 14 Dec 2026
def l0767(ctx, p):
    """DR/IDR Candles (LuxAlgo), NSE clock: the defining range is the first `dr_min` (60) minutes (the page's regular
    09:30-10:30 window = the first hour). The day's first tf-minute close above the DR high -> CE (the DR low is expected
    to hold), or below the DR low -> PE; once a day, 10:15-14:30. Index stop: a 1-minute close beyond the opposite DR
    extreme."""
    B = ctx.bars(p["tf"])
    n = p["dr_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    after = (B.start >= n)[None, :]
    L = (B.c > hh[:, None]) & after
    S = (B.c < ll[:, None]) & after
    e = I.from_bars(B, L, S, lo=max(WIN[0], n), hi=WIN[1], first="day",
                    extra=dict(dr_h=_col(hh, B.nb), dr_l=_col(ll, B.nb)))
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, e["dr_l"], e["dr_h"]))


@lux("L0768")
def l0768(ctx, p):
    """Power Hour Breakout Signals (LuxAlgo), NSE clock: the power hour is the previous session's last hour (14:30-15:29
    minutes); today, the first tf-minute close above its high -> CE, below its low -> PE (first per side a day),
    09:30-14:30. No index exit (the extensions are profit references only)."""
    r0 = row("14:30")
    ph, pl = ctx.range_hl(r0, N - 1)
    ph, pl = I._shift1(ph), I._shift1(pl)
    B = ctx.bars(p["tf"])
    L = B.c > ph[:, None]
    S = B.c < pl[:, None]
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1], first="side")


@lux("L0774")
def l0774(ctx, p):
    """Gap Rules Interaction (LuxAlgo): gap = today's open - previous close, playable when |gap| >= `negl` (0.1) x the
    average daily range of the last `adr` (10) sessions and the open is beyond the previous range (above the previous
    high / below the previous low). At the opening range's lock (the close of minute `or_min` - 1, 30 minutes):
    continuation - the OR built entirely beyond the gapped-over level (OR low > previous high) and the close in the OR's
    gap-side half -> CE (mirror -> PE); fade (rejection) - the OR formed back through the gapped-over level and the
    close back inside the previous range -> PE for a gap up, CE for a gap down. Once a day. Index exits: continuation -
    a 1-minute close back through the gapped-over level; fade - the previous close touched (the full fill) as target.
    tf only sets the lock bar (the lock is the first tf-bar close at or after the OR's end)."""
    n = p["or_min"]
    adr = _adr(ctx, p["adr"])
    gap = ctx.dO - ctx.pC
    play = np.abs(gap) >= p["negl"] * adr
    up = play & (ctx.dO > ctx.pH)
    dn = play & (ctx.dO < ctx.pL)
    hh, ll = ctx.range_hl(0, n - 1)
    B = ctx.bars(p["tf"])
    b0 = -(-n // p["tf"]) - 1
    lock = np.zeros(B.nb, bool)
    lock[b0] = True
    c = B.c
    mid = ((hh + ll) / 2)[:, None]
    contL = (up & (ll > ctx.pH))[:, None] & (c >= mid)
    contS = (dn & (hh < ctx.pL))[:, None] & (c <= mid)
    fadeS = (up & (ll <= ctx.pH))[:, None] & (c < ctx.pH[:, None])
    fadeL = (dn & (hh >= ctx.pL))[:, None] & (c > ctx.pL[:, None])
    L = (contL | fadeL) & lock[None, :]
    S = (contS | fadeS) & lock[None, :]
    kind = np.where(contL | contS, 1.0, 0.0)
    e = I.from_bars(B, L, S, lo=0, hi=WIN[1], first="day",
                    extra=dict(cont=kind, ph_=_col(ctx.pH, B.nb), pl_=_col(ctx.pL, B.nb), pc_=_col(ctx.pC, B.nb)))
    if len(e):
        cont = e["cont"] > 0.5
        stop = np.where(cont, np.where(e["side"] > 0, e["ph_"], e["pl_"]), np.nan)
        tgt = np.where(cont, np.nan, e["pc_"])
        I.exits(ctx, e, stop=stop, tgt=tgt)
    return e


@lux("L0789")
def l0789(ctx, p):
    """ACD Method (LuxAlgo, Mark Fisher): opening range = the first `or_min` (15) minutes; A = `a` (0.10) x and C = `c`
    (0.20) x the average daily range of the last `adr` (10) sessions; A up = OR high + A, A down = OR low - A, C up = OR
    high + C, C down = OR low - C. On 1-minute closes (the time rule: held for or_min // 2 minutes): a close held above A
    up -> CE, below A down -> PE; a failed A up (A up reached by a close, then a close back under the OR high) arms C
    down: a close held below it -> PE (after a failed A up the A down is not taken: the C replaces it); mirror for C up ->
    CE. Each signal at most once a day, decided up to 14:30. Index
    exit: an A trade ends on a 1-minute close back inside the opening range (the A failing); C trades have none. tf is
    not used (minute rule)."""
    n = p["or_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    adr = _adr(ctx, p["adr"])
    A, Cv = p["a"] * adr, p["c"] * adr
    L, S, stop = _acd(ctx.C, hh, ll, hh + A, ll - A, hh + Cv, ll - Cv, n, max(n // 2, 1), WIN[1])
    e = I.from_minutes(ctx, L, S, lo=n, hi=WIN[1], extra=dict(acd_stop=stop))
    return I.exits(ctx, e, stop=e["acd_stop"])


# ================================================================================================ breadth / sentiment (proxies)
@lux("L0809")
def l0809(ctx, p):
    """Up/down Volume (LuxAlgo), volume proxy: each tf-minute bar's volume is the ATM CE+PE option volume traded in it
    (index volume does not exist); it counts as up volume when the bar's index close is above the previous close, down
    volume when below. Net volume = up - down, smoothed by SMA(`avg`, 20). The smoothed net crossing above 0 -> CE,
    below 0 -> PE. 09:30-14:30. Index exit: the opposite zero cross."""
    B = ctx.bars(p["tf"])
    av = ctx.atmvol if ctx.atmvol is not None else np.full((ctx.nd, N), np.nan)
    vol = _bar_sum(ctx, av, p["tf"]).reshape(-1)
    ch = np.sign(B.fc - I.shift(B.fc, 1))
    net = B.grid(I.sma(ch * vol, p["avg"]))
    zero = np.zeros(net.shape)
    e = I.from_bars(B, I.cross_up(net, zero, B), I.cross_dn(net, zero, B), lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(net < 0, net > 0), B=B)


@lux("L0812")
def l0812(ctx, p):
    """Put/call Ratio (LuxAlgo), proxy: the NIFTY / SENSEX chain's open-interest PCR (puts / calls, ATM +/- 5 strikes,
    the lake) at each tf-minute close stands for Cboe's volume PCR; smoothed by SMA(`smooth`, 10) and ranked against its
    own last `window` (252) values. Contrarian: the smoothed PCR leaving the fear band (its rank falling back below
    `hi_pct`, 90, after being at or above it) -> CE; leaving the complacency band (rank back above `lo_pct`, 10) -> PE.
    09:30-14:30. No index exit."""
    B = ctx.bars(p["tf"])
    put5 = ctx.x.get("put5")
    call5 = ctx.x.get("call5")
    if put5 is None or call5 is None:
        return I.from_bars(B, np.zeros(B.shape, bool), np.zeros(B.shape, bool), lo=WIN[0], hi=WIN[1])
    with np.errstate(all="ignore"):
        pcr = (np.asarray(put5, float) / np.asarray(call5, float))[:, B.end]
    pcr = pd.Series(pcr.reshape(-1)).ffill().to_numpy()
    sm = I.sma(pcr, p["smooth"])
    w = p["window"]
    rk = pd.Series(sm).rolling(w, min_periods=w).apply(lambda a: 100.0 * (a < a[-1]).sum() / (len(a) - 1), raw=True)
    rk = B.grid(rk.to_numpy())
    prk = B.prev(rk)
    L = (rk < p["hi_pct"]) & (prk >= p["hi_pct"])
    S = (rk > p["lo_pct"]) & (prk <= p["lo_pct"])
    return I.from_bars(B, L, S, lo=WIN[0], hi=WIN[1])


# ================================================================================================ risk & exits (always-in flips)
@lux("L0818")
def l0818(ctx, p):
    """Elder SafeZone Stop (LuxAlgo), Auto (stop & flip), on tf-minute bars: long stop = previous bar's low - `k` (2.5)
    x the mean downside penetration (low below the prior low) over the penetrating bars of the last `n` (20), ratcheting
    up; short stop = previous bar's high + k x mean upside penetration, ratcheting down; a close through the stop in force
    flips the side. Flip to long -> CE, to short -> PE. 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    d = B.grid(_safezone(B.fh, B.fl, B.fc, p["n"], float(p["k"])))
    e, fl = _flip_entries(B, d)
    return I.exits(ctx, e, flip=fl, B=B)


@lux("L0823")
def l0823(ctx, p):
    """Market Structure Trailing Stop (LuxAlgo) on tf-minute bars: swings of `length` (14) bars each side (known
    `length` bars late); a close above the last swing high while structure is bearish = bullish CHoCH -> CE; a close below
    the last swing low while bullish = bearish CHoCH -> PE. Index exit: the trailing stop - reset at the CHoCH to the
    prior leg's extreme and moved by `incr` (100) % of each new extreme - broken by a close, or the opposite CHoCH.
    09:30-14:30."""
    B = ctx.bars(p["tf"])
    sh1, _, _, _, sl1, _, _, _ = I.swings(B.fh, B.fl, p["length"])
    os_, ch, brk = _ms_trail(B.fh, B.fl, B.fc, sh1, sl1, p["incr"] / 100.0)
    ch, brk, os_ = B.grid(ch), B.grid(brk), B.grid(os_)
    e = I.from_bars(B, ch > 0, ch < 0, lo=WIN[0], hi=WIN[1])
    exL = ((brk > 0) & (os_ > 0)) | (ch < 0)
    exS = ((brk > 0) & (os_ < 0)) | (ch > 0)
    return I.exits(ctx, e, flip=(exL, exS), B=B)


@lux("L0825")
def l0825(ctx, p):
    """Stop-and-reverse (LuxAlgo) on tf-minute bars: the parabolic level (start `af0` 0.02, step 0.02, max `afmax` 0.2,
    on highs / lows); each touch flips the side: flip to long -> CE, to short -> PE. 09:30-14:30. Index exit: the next
    flip."""
    B = ctx.bars(p["tf"])
    ok = np.isfinite(B.fh) & np.isfinite(B.fl)
    d = np.zeros(len(B.fh))
    if ok.any():
        k0 = int(np.argmax(ok))                    # start the recursion on the first finite bar (a leading gap)
        _, d[k0:] = I.psar(B.fh[k0:], B.fl[k0:], float(p["af0"]), float(p["afmax"]))
    e, fl = _flip_entries(B, B.grid(d))
    return I.exits(ctx, e, flip=fl, B=B)


@lux("L0827")
def l0827(ctx, p):
    """Fibonacci Trailing Stop (LuxAlgo) on tf-minute bars: swings of `swing` (10) bars each side (known `swing` bars
    late), range R = last swing high H - last swing low L; uptrend stop = L + `level` (0.382) x R, only rising; a close
    below it flips the trend down with stop = H - level x R, only falling; a close above flips up. Flip up -> CE, down
    -> PE. 09:30-14:30. Index exit: the opposite flip. (The page lists level presets -0.5 .. 0.618 without a default:
    0.382 used.)"""
    B = ctx.bars(p["tf"])
    sh1, _, _, _, sl1, _, _, _ = I.swings(B.fh, B.fl, p["swing"])
    d = B.grid(_fib_trail(B.fc, sh1, sl1, float(p["level"])))
    e, fl = _flip_entries(B, d)
    return I.exits(ctx, e, flip=fl, B=B)


@lux("L0829")
def l0829(ctx, p):
    """Statistical Trailing Stop (LuxAlgo) on tf-minute bars: the 10-bar range (highest high - lowest low) is measured
    every bar; over its last `dist` (100) readings log-range is treated as normal, and level k = exp(mean + k x SD) of
    log-range; the base level `level` (1; the page names no default) is the stop distance. Long stop = max(stop, close -
    distance); a close below flips short with stop = close + distance (ratcheting down). Flip up -> CE, down -> PE.
    09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    rg = I.rmax(B.fh, 10) - I.rmin(B.fl, 10)
    with np.errstate(all="ignore"):
        lg = np.log(np.where(rg > 0, rg, np.nan))
    s = pd.Series(lg)
    mu = s.rolling(p["dist"], min_periods=p["dist"]).mean().to_numpy()
    sd = s.rolling(p["dist"], min_periods=p["dist"]).std(ddof=0).to_numpy()
    dist = np.exp(mu + p["level"] * sd)
    d = B.grid(_trail_flip(B.fc, dist))
    e, fl = _flip_entries(B, d)
    return I.exits(ctx, e, flip=fl, B=B)


# ================================================================================================ meta & composition (chart types)
@lux("L0832")
def l0832(ctx, p):
    """Line Break (LuxAlgo) on tf-minute closes: `lines` (3)-line break - a turnaround (a close beyond the extreme of the
    last 3 lines) up -> CE, down -> PE. 09:30-14:30. Index exit: the next turnaround."""
    B = ctx.bars(p["tf"])
    d = B.grid(_line_break(B.fc, p["lines"]))
    e, fl = _flip_entries(B, d)
    return I.exits(ctx, e, flip=fl, B=B)


@lux("L0838")
def l0838(ctx, p):
    """Renko Boxes (LuxAlgo) on tf-minute closes: brick = `mult` (1) x ATR(`atr_len`, 14) of the tf bars at each close;
    a flip needs more than one full brick against the trend (a two-brick reversal). Reversal up -> CE, down -> PE.
    09:30-14:30. Index exit: the next reversal. (The page gives no numeric defaults: ATR 14 x 1 used.)"""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"]) * p["mult"]
    d, _ = I.renko(B.fc, a)
    e, fl = _flip_entries(B, B.grid(d))
    return I.exits(ctx, e, flip=fl, B=B)


@lux("L0847")
def l0847(ctx, p):
    """Point & Figure (LuxAlgo) on tf-minute bars, High/Low construction: box = ATR(`atr_len`, 14) of the tf bars at
    each bar, `rev` (3)-box reversal. A double-top breakout (an X column one box past the previous X column's top) ->
    CE; a double-bottom breakdown -> PE. 09:30-14:30. Index exit: the opposite breakout."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    sig = B.grid(_pnf(B.fh, B.fl, a, float(p["rev"])))
    e = I.from_bars(B, sig > 0, sig < 0, lo=WIN[0], hi=WIN[1])
    return I.exits(ctx, e, flip=(sig < 0, sig > 0), B=B)


@lux("L0850")
def l0850(ctx, p):
    """Kagi (LuxAlgo) on tf-minute closes: reversal amount = `mult` (1) x ATR(`atr_len`, 14); a yang flip (a close above
    the prior shoulder) -> CE, a yin flip (a close below the prior waist) -> PE. 09:30-14:30. Index exit: the opposite
    flip."""
    B = ctx.bars(p["tf"])
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"]) * p["mult"]
    st = B.grid(_kagi(B.fc, a))
    e, fl = _flip_entries(B, st)
    return I.exits(ctx, e, flip=fl, B=B)


def _xmas_score(x):
    s = np.zeros(np.shape(x))
    s = np.where(x < 20, 2, np.where(x < 30, 1, np.where(x < 45, -1, np.where(x <= 55, 0,
                 np.where(x < 70, 1, np.where(x <= 80, -1, -2))))))
    return np.where(np.isfinite(x), s, np.nan)


@lux("L0854")
def l0854(ctx, p):
    """Christmas Toolkit (LuxAlgo) on tf-minute bars: seven ornaments - RSI(14) and Stochastic %K(14) each score +2
    under 20, +1 20-30, -1 30-45, 0 45-55, +1 55-70, -1 70-80, -2 over 80; close vs EMA20 +1 / -1; the slopes (vs the
    previous bar) of EMA 20, 50, 100, 200 +1 / -1 each. The star: total >= 6 bullish camp, <= -6 bearish camp, else
    neutral. 'Last Switch': the camp changing from bearish to bullish (neutral phases ignored) -> CE, bullish to
    bearish -> PE. 09:30-14:30. Index exit: the opposite switch."""
    B = ctx.bars(p["tf"])
    c = B.fc
    r = _xmas_score(I.rsi(c, 14))
    k, _ = I.stoch(B.fh, B.fl, c, 14, 1, 3)
    st = _xmas_score(k)
    e20 = I.ema(c, 20)
    tot = r + st + np.sign(c - e20)
    for n in (20, 50, 100, 200):
        em = I.ema(c, n)
        tot = tot + np.where(em > I.shift(em), 1.0, -1.0) * np.where(np.isfinite(I.shift(em)), 1.0, np.nan)
    camp = np.where(tot >= p["thr"], 1.0, np.where(tot <= -p["thr"], -1.0, np.nan))
    last = pd.Series(camp).ffill().fillna(0.0).to_numpy()
    e, fl = _flip_entries(B, B.grid(last))
    return I.exits(ctx, e, flip=fl, B=B)


# ================================================================================================ concepts with their own rule
@lux("C0509")
def c0509(ctx, p):
    """Pre-holiday Drift (concept), intraday form: on a session whose next weekday is an exchange holiday (the next
    session in the data is more than one weekday later; the NSE holiday list is published a year ahead), buy CE at the
    close of the first tf-minute bar ending at or after 09:30 (the drift is up). Once a day. No index exit (held to the
    square-off)."""
    from datetime import date as _d
    B = ctx.bars(p["tf"])
    nd = ctx.nd
    pre = np.zeros(nd, bool)
    for i in range(nd - 1):
        a, b = int(ctx.days[i]), int(ctx.days[i + 1])
        wk = [k for k in range(a + 1, b) if _d.fromordinal(k).weekday() < 5]
        pre[i] = len(wk) > 0
    b0 = int(np.argmax(B.end >= WIN[0]))
    m = np.zeros(B.nb, bool)
    m[b0] = True
    L = pre[:, None] & m[None, :]
    return I.from_bars(B, L, np.zeros(B.shape, bool), lo=WIN[0], hi=WIN[1], first="day")
