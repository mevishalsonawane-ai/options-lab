"""R221 combination logic (PREREG.md), pure numpy so the tests can drive it with hand-made signals.

- votes(): each strategy's most recent entry side within the last w minutes of the same day (decision rows t-w+1..t).
- raw_entries / balanced_entries / group_entries: families A and B (and C-vote), rising edges per side, decision rows
  09:20 - 14:30.
- features(): family D's per-minute features, every one read at or before its row.
- select_top / select_uncorrelated: families C and E, reading only training rows (asserted).

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import math

import numpy as np

N = 375
LO = 4            # dec("09:20"): the first decision row (the minute closing at 09:20)
LAST = 314        # dec("14:30"): no entry decided later (R218)
D_ROWS = np.arange(9, LAST + 1, 5)   # family D: 5-minute bar closes 09:24 .. 14:29 (62 rows)

# Family B groups (PREREG)
GROUPS = {
    "T": ("trend-indicator",),
    "O": ("oscillator", "momentum-volume"),
    "L": ("pivot-level", "price-action", "opening-range", "smc-ict", "vwap", "gap"),
}
EXCLUDED = ("S096", "S101", "S102", "S103", "S104")   # expiry-day-only rules and the overnight BTST


# ================================================================================================ votes
def event_grid(nd: int, i, t, side) -> np.ndarray:
    """(nd, N) int8: the side of the entry decided at (day, row); 0 none; both sides in one minute -> 0."""
    up = np.zeros((nd, N), bool)
    dn = np.zeros((nd, N), bool)
    i, t, side = np.asarray(i, int), np.asarray(t, int), np.asarray(side, int)
    ok = (t >= 0) & (t < N)
    up[i[ok & (side > 0)], t[ok & (side > 0)]] = True
    dn[i[ok & (side < 0)], t[ok & (side < 0)]] = True
    g = up.astype(np.int8) - dn.astype(np.int8)
    return g


def votes(grid: np.ndarray, w: int) -> np.ndarray:
    """(nd, N) int8: the side of the most recent entry decided in rows t-w+1..t of the same day (0 if none)."""
    nd = grid.shape[0]
    idx = np.where(grid != 0, np.arange(N)[None, :], -1)
    last = np.maximum.accumulate(idx, axis=1)                  # the row of the latest entry at or before t
    side = np.take_along_axis(grid, np.maximum(last, 0), axis=1)
    age = np.arange(N)[None, :] - last
    out = np.where((last >= 0) & (age < w), side, 0).astype(np.int8)
    assert out.shape == (nd, N)
    return out


def counts(V: np.ndarray):
    """V (S, nd, N) votes -> up, dn (nd, N) counts."""
    return (V > 0).sum(0).astype(np.int16), (V < 0).sum(0).astype(np.int16)


def cat_votes(V: np.ndarray, cats: list, names: list) -> np.ndarray:
    """(C, nd, N): a category votes +1 when at least one member votes +1 and none -1 (mirror)."""
    out = []
    cats = np.asarray(cats)
    for c in names:
        m = cats == c
        u, d = counts(V[m])
        out.append(np.where((u > 0) & (d == 0), 1, np.where((d > 0) & (u == 0), -1, 0)).astype(np.int8))
    return np.stack(out)


def group_votes(V: np.ndarray, cats: list, g: int) -> np.ndarray:
    """(3, nd, N) family B groups T, O, L: +1 when at least g members vote +1 and more +1 than -1 (mirror)."""
    cats = np.asarray(cats)
    out = []
    for gname, members in GROUPS.items():
        m = np.isin(cats, members)
        u, d = counts(V[m])
        out.append(np.where((u >= g) & (u > d), 1, np.where((d >= g) & (d > u), -1, 0)).astype(np.int8))
    return np.stack(out)


def _edges(cond_up, cond_dn, day_ok=None):
    """Rising edges of each side's condition in rows LO..LAST -> (i, t, side) sorted by day, row."""
    w = np.zeros(N, bool)
    w[LO:LAST + 1] = True
    out = []
    for sd, c in ((1, cond_up), (-1, cond_dn)):
        c = np.asarray(c, bool) & w[None, :]
        if day_ok is not None:
            c &= np.asarray(day_ok, bool)[:, None]
        prev = np.zeros_like(c)
        prev[:, 1:] = c[:, :-1]
        e = c & ~prev
        ii, tt = np.nonzero(e)
        out.append((ii, tt, np.full(len(ii), sd)))
    i = np.r_[out[0][0], out[1][0]]
    t = np.r_[out[0][1], out[1][1]]
    s = np.r_[out[0][2], out[1][2]]
    o = np.lexsort((s, t, i))
    return i[o].astype(np.int64), t[o].astype(np.int64), s[o].astype(np.int64)


def raw_entries(up, dn, k, m, day_ok=None):
    """Family A-raw: CE when up >= k and dn <= m; PE mirror."""
    return _edges((up >= k) & (dn <= m), (dn >= k) & (up <= m), day_ok)


def balanced_entries(CV, k, day_ok=None):
    """Family A-bal: CE when at least k categories vote +1 and none -1; PE mirror."""
    u, d = counts(CV)
    return _edges((u >= k) & (d == 0), (d >= k) & (u == 0), day_ok)


def group_entries(GV, rule, day_ok=None):
    """Family B: '2of3' (>= 2 groups +1, none -1) or '3of3' (all three +1); mirror for PE."""
    u, d = counts(GV)
    need = 2 if rule == "2of3" else 3
    return _edges((u >= need) & (d == 0), (d >= need) & (u == 0), day_ok)


def vote_k(n_sel: int) -> int:
    """C-vote's agreement count for N selected variants: max(2, ceil(N / 4))."""
    return max(2, math.ceil(n_sel / 4))


# ================================================================================================ family D features
def features(idx: np.ndarray, pC: np.ndarray, V15: np.ndarray, Vw: dict, CV15: np.ndarray, rows=D_ROWS):
    """Per (day, row in rows): the unsigned feature blocks, all read at or before the row.
    idx (nd, 4, N) index O H L C; pC (nd,) previous close; V15 (S, nd, N) votes w=15; Vw {1, 5, 15: (up, dn)};
    CV15 (C, nd, N) category votes w=15. Returns (votes (nd, R, S), cnt (nd, R, 8), num (nd, R, 5)):
      cnt = up1, dn1, up5, dn5, up15, dn15, cat_up15, cat_dn15
      num = time of day, day move, gap, 30-minute return, ATR(30) / close  (move, gap, ret signed later by the side)."""
    O, H, L, C = idx[:, 0], idx[:, 1], idx[:, 2], idx[:, 3]
    nd = idx.shape[0]
    R = len(rows)
    with np.errstate(all="ignore"):
        fo = np.full(nd, np.nan)
        for d in range(nd):
            f = np.flatnonzero(np.isfinite(O[d, :int(rows[0]) + 1]))      # the day's open, read by the first row
            if len(f):
                fo[d] = O[d, f[0]]
        Cf = _ffill(C)
        rng_ = H - L
        cs = np.nancumsum(np.where(np.isfinite(rng_), rng_, 0.0), axis=1)
        cn = np.cumsum(np.isfinite(rng_), axis=1)
        vt = np.transpose(V15[:, :, rows], (1, 2, 0)).astype(np.int8)
        cu, cd = counts(CV15)
        cnt = np.stack([Vw[1][0][:, rows], Vw[1][1][:, rows], Vw[5][0][:, rows], Vw[5][1][:, rows],
                        Vw[15][0][:, rows], Vw[15][1][:, rows], cu[:, rows], cd[:, rows]], axis=-1).astype(float)
        num = np.zeros((nd, R, 5))
        for j, r in enumerate(rows):
            c = Cf[:, r]
            r0 = max(r - 30, 0)
            c0 = Cf[:, r0]
            a = (cs[:, r] - (cs[:, r0] if r0 > 0 else 0.0))
            n = (cn[:, r] - (cn[:, r0] if r0 > 0 else 0))
            num[:, j, 0] = r / N
            num[:, j, 1] = c / fo - 1.0
            num[:, j, 2] = fo / pC - 1.0
            num[:, j, 3] = c / c0 - 1.0
            num[:, j, 4] = np.where(n > 0, a / np.maximum(n, 1), np.nan) / c
    return vt, cnt, num


def signed_matrix(vt, cnt, num, side: int, sensex: bool):
    """Rows for one side s: votes x s, counts with / against s, numbers (move, gap, ret signed by s), flags."""
    nd, R, S = vt.shape
    if side > 0:
        c = cnt
    else:
        c = cnt[..., [1, 0, 3, 2, 5, 4, 7, 6]]
    n = num.copy()
    n[..., 1:4] *= side
    flags = np.stack([np.full((nd, R), float(sensex)), np.full((nd, R), float(side))], axis=-1)
    X = np.concatenate([vt.astype(float) * side, c, n, flags], axis=-1)
    return X.reshape(nd * R, -1)


def _ffill(a):
    a = np.array(a, float)
    for j in range(1, a.shape[1]):
        m = ~np.isfinite(a[:, j])
        a[m, j] = a[m, j - 1]
    return a


# ================================================================================================ families C and E selection
def _train_view(tr_day, cut):
    """Only rows strictly before the cut are visible to a selection."""
    return np.asarray(tr_day) < cut


def select_top(records: dict, sid_of: dict, cut: int, n: int, min_trades=30) -> list:
    """records: variant id -> (day array, 2x net array). The top n by 2x net on days < cut (>= min_trades, net > 0),
    at most one per strategy; ties: fewer trades first, then id."""
    cand = []
    for vid, (day, net) in records.items():
        m = _train_view(day, cut)
        k = int(m.sum())
        if k < min_trades:
            continue
        s = float(np.asarray(net)[m].sum())
        assert (np.asarray(day)[m] < cut).all()
        if s > 0:
            cand.append((-round(s, 2), k, vid))
    cand.sort()
    out, seen = [], set()
    for _, _, vid in cand:
        if sid_of[vid] in seen:
            continue
        seen.add(sid_of[vid])
        out.append(vid)
        if len(out) == n:
            break
    return out


def select_uncorrelated(records: dict, sid_of: dict, cut: int, n: int, cap: float, cal: list, min_trades=30) -> list:
    """Family E: greedy by training 2x net; add a variant only if |corr| of its training day P&L (calendar days < cut,
    no-trade days 0) with every one taken is <= cap."""
    order = select_top(records, sid_of, cut, 10 ** 9, min_trades)
    tcal = [d for d in cal if d < cut]
    pos = {d: j for j, d in enumerate(tcal)}
    series = {}

    def ser(vid):
        if vid not in series:
            day, net = records[vid]
            x = np.zeros(len(tcal))
            for d, v in zip(np.asarray(day), np.asarray(net)):
                if d < cut:
                    x[pos[int(d)]] += v
            series[vid] = x
        return series[vid]

    out = []
    for vid in order:
        x = ser(vid)
        ok = True
        for w in out:
            y = ser(w)
            if x.std() == 0 or y.std() == 0:
                continue
            if abs(float(np.corrcoef(x, y)[0, 1])) > cap:
                ok = False
                break
        if ok:
            out.append(vid)
        if len(out) == n:
            break
    return out
