"""R215 squeeze (PREREG.md "The filter"): the index's own bars, Bollinger bandwidth, the causal squeeze, and the keep / skip
decision of each variant for each signal.

    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build main      # -> ~/.cache/iraalgo/r215/idx_main_<UND>.npz
    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build unseen    # (only after results/UNSEEN_READ)

Signal source: the index. Bars are folded from the index minutes of the same day stores the strategies were priced on,
from 09:15 in steps of the signal timeframe (h4 comps.fold), and run on across days. Only closed bars before the signal
bar are read for the squeeze; F3 also reads the signal bar itself, which closed at the signal minute, before the fill.
Missing history means the signal is taken, as before. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import pickle
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
C = Path("~/.cache/iraalgo").expanduser()
OUT = C / "r215"
STORES = {"main": C / "r186ext_nov/cache/r51/clean_post", "unseen": C / "r211/U/cache_unseen/r51/clean_post"}
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
FLAG = HERE / "results" / "UNSEEN_READ"
NMIN = 375
WIN = 120                       # the squeeze's own trailing window of bandwidths (bars)


@dataclass(frozen=True)
class Spec:
    """One filter variant. kind: F1 take only after a squeeze; F2 skip after a squeeze; F3 F1 + a band breakout."""
    kind: str
    L: int = 20
    m: float = 2.0
    X: float = 20.0
    K: int = 6

    @property
    def name(self) -> str:
        base = Spec(self.kind)
        diff = [f"{k}{getattr(self, k):g}" for k in ("X", "K", "L", "m") if getattr(self, k) != getattr(base, k)]
        return self.kind + ("" if not diff else "_" + "_".join(diff))


NEIGHBOURS = (("X", 10.0), ("X", 30.0), ("K", 3), ("K", 12), ("L", 15), ("L", 30), ("m", 1.5), ("m", 2.5))
PRIMARIES = ("F1", "F2", "F3")


def variants() -> list[Spec]:
    """The 27 variants per strategy (PREREG): each primary, then its 8 one-at-a-time neighbours."""
    out = []
    for k in PRIMARIES:
        out.append(Spec(k))
        for f, v in NEIGHBOURS:
            out.append(Spec(k, **{f: v}))
    return out


def neighbours_of(kind: str) -> list[str]:
    return [Spec(kind, **{f: v}).name for f, v in NEIGHBOURS]


# ================================================================================================ the index minutes
def build(window: str):
    """The index minute closes of every day in the window's day stores -> idx_<window>_<und>.npz (dn ordinals, (n, 375))."""
    sys.path.insert(0, str(HUNT / "r51"))
    import r51data  # noqa: F401  (the Day class, for the pickles)
    OUT.mkdir(parents=True, exist_ok=True)
    for und in UNDS:
        with open(STORES[window] / f"day_{und}.pkl", "rb") as f:
            days = pickle.load(f)
        ks = sorted(days)
        cl = np.stack([np.asarray(days[d].idx[3], float) for d in ks])
        np.savez(OUT / f"idx_{window}_{und}.npz", dn=np.array([d.toordinal() for d in ks], np.int64), close=cl)
        print(window, und, len(ks), ks[0], ks[-1], flush=True)
        del days


def load_minutes(window: str, und: str) -> tuple[np.ndarray, np.ndarray]:
    z = np.load(OUT / f"idx_{window}_{und}.npz")
    return z["dn"], z["close"]


# ================================================================================================ bars and bands
def fold(dn: np.ndarray, close: np.ndarray, tf: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Bars of tf minutes from 09:15, continuous across days (in day order): (bar day ordinal, bar index in the day,
    close = the last finite minute close in the bar). A bar with no minute is not formed (h4 comps.fold)."""
    nd = len(dn)
    r = np.tile(np.arange(NMIN), nd)
    d = np.repeat(np.arange(nd), NMIN)
    c = np.asarray(close, float).reshape(-1)
    ok = np.isfinite(c)
    r, d, c = r[ok], d[ok], c[ok]
    key = d.astype(np.int64) * 1000 + r // tf
    last = np.r_[key[1:] != key[:-1], True] if len(key) else np.zeros(0, bool)
    return dn[d[last]], (r[last] // tf).astype(np.int64), c[last]


def bands(close: np.ndarray, L: int, m: float) -> dict:
    """Bollinger(L, m) on closes, each bar from itself and the L - 1 bars before it (population sd)."""
    s = pd.Series(close, dtype=float)
    mid = s.rolling(L, min_periods=L).mean().to_numpy()
    sd = s.rolling(L, min_periods=L).std(ddof=0).to_numpy()
    up, lo = mid + m * sd, mid - m * sd
    with np.errstate(invalid="ignore", divide="ignore"):
        bw = (up - lo) / mid
    return dict(mid=mid, up=up, lo=lo, bw=bw)


def squeeze_flags(bw: np.ndarray, X: float, win: int = WIN) -> np.ndarray:
    """1.0 where bandwidth_j is in the lowest X% of bandwidths j-win+1 .. j (the share strictly below it < X / 100), 0.0
    where not, NaN where any of those win values is missing."""
    bw = np.asarray(bw, float)
    out = np.full(len(bw), np.nan)
    if len(bw) < win:
        return out
    W = np.lib.stride_tricks.sliding_window_view(bw, win)          # row i = bars i .. i + win - 1
    full = np.isfinite(W).all(axis=1)
    below = (W < W[:, -1:]).sum(axis=1) / win
    f = np.where(below < X / 100.0, 1.0, 0.0)
    f[~full] = np.nan
    out[win - 1:] = f
    return out


# ================================================================================================ the decision
class Bars:
    """One index's bars at one timeframe, with the bands and squeeze flags of each (L, m, X) asked for (cached)."""

    def __init__(self, dn: np.ndarray, close: np.ndarray, tf: int):
        self.tf = tf
        self.bday, self.bk, self.cl = fold(dn, close, tf)
        self.pos = {(int(a), int(b)): i for i, (a, b) in enumerate(zip(self.bday, self.bk))}
        self._b, self._f = {}, {}

    def band(self, L, m):
        k = (L, m)
        if k not in self._b:
            self._b[k] = bands(self.cl, L, m)
        return self._b[k]

    def flags(self, L, m, X):
        k = (L, m, X)
        if k not in self._f:
            self._f[k] = squeeze_flags(self.band(L, m)["bw"], X)
        return self._f[k]

    def signal_bar(self, day_ord: int, er_sig: int) -> int:
        """The global index of the bar that ends at the signal minute (-1 when it is not formed)."""
        k = er_sig // self.tf - 1
        if k < 0:
            return -1
        return self.pos.get((int(day_ord), int(k)), -1)


def decide(B: Bars, spec: Spec, day_ord: int, er_sig: int, side: str) -> tuple[bool, str]:
    """(keep, status) for one signal. status: 'squeeze' (a squeeze within K, and for F3 the close beyond the band),
    'none' (no squeeze / no breakout) or 'missing' (history short: taken)."""
    s = B.signal_bar(day_ord, er_sig)
    if s < 0 or s - spec.K < 0:
        return True, "missing"
    f = B.flags(spec.L, spec.m, spec.X)[s - spec.K:s]               # bars s-K .. s-1 only
    if np.any(f == 1.0):
        sq = True
    elif np.isnan(f).any():
        return True, "missing"
    else:
        sq = False
    if spec.kind == "F3" and sq:
        b = B.band(spec.L, spec.m)
        up, lo = b["up"][s], b["lo"][s]
        if not (np.isfinite(up) and np.isfinite(lo)):
            return True, "missing"
        c = B.cl[s]
        sq = bool(c > up) if side == "C" else bool(c < lo)
    if spec.kind == "F2":
        return (not sq), ("squeeze" if sq else "none")
    return sq, ("squeeze" if sq else "none")


def decide_rows(bars_of, spec: Spec, und, dn_ord, er_sig, tf, side) -> tuple[np.ndarray, np.ndarray]:
    """keep (bool) and status (str) for arrays of rows. bars_of(und, tf) -> Bars."""
    n = len(und)
    keep = np.ones(n, bool)
    st = np.empty(n, dtype=object)
    for i in range(n):
        keep[i], st[i] = decide(bars_of(str(und[i]), int(tf[i])), spec, int(dn_ord[i]), int(er_sig[i]), str(side[i]))
    return keep, st


def decide_from_minutes(minutes: np.ndarray, t: int, dn: np.ndarray, spec: Spec, tf: int, day_ord: int, er_sig: int,
                        side: str) -> tuple:
    """The same decision rebuilt from a flat minute-close array (the days dn, 375 a day) - for the scramble guard, which
    replaces every minute after flat index t with noise."""
    B = Bars(dn, np.asarray(minutes, float).reshape(len(dn), NMIN), tf)
    k, s = decide(B, spec, day_ord, er_sig, side)
    return (int(k), s)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"] and a[1:2] and a[1] in STORES:
        if a[1] == "unseen" and not FLAG.exists():
            sys.exit("write results/UNSEEN_READ first (r215study.py flag), after the main results")
        build(a[1])
    else:
        sys.exit(__doc__)
