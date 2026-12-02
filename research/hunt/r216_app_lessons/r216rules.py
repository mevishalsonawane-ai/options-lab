"""R216 rules (PREREG.md "The rules"): the phone's lessons as gates and one exit on Boss's three final strategies.

Gates (decided once per signal, from inputs known at the signal minute er_sig, minutes from 09:15):
  G1 morning only      er_sig < 75 (before 10:30)          neighbours < 60, < 90
  G2 midday only       75 <= er_sig < 255 (10:30 - 13:30)  neighbours [60, 240), [90, 270)
  G3 no afternoon      er_sig < 255 (before 13:30)         neighbours < 240, < 270
  G4 premium floor     the 1-ITM option's lot premium at the last closed minute before er_sig >= Rs 3,000 (2,000 / 4,000)
  G5 move floor        skip when the index's mean |bar return| over the 12 closed bars before the signal bar is in the
                       lowest 20% of its own last 120 values (X 10 / 30)
Exit:
  X1 no-progress       r207sim's own no-progress block (np_m = N, np_g = g) as an overlay on the engine's output: N 15,
                       g 5% (N 10 / 20, g 3% / 10%)

Signal source: the index (each arm's own break / sweep, unchanged). G4 reads the option's price before the signal as
context; X1 is set on the option premium. Missing inputs mean the signal is taken, as before. Plain-English notes,
2 Dec 2026.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
if str(HUNT / "r215_bb_squeeze") not in sys.path:
    sys.path.insert(0, str(HUNT / "r215_bb_squeeze"))
import r215squeeze as SQ  # noqa: E402  (bars folded from 09:15 across days, the strict trailing rank)

NMIN = 375
TICK = 0.05
R_NP = 6                                   # r206sim's reason code for the no-progress exit
COSTS = {"s2": (0.999, 2.0), "1x": (0.9995, 1.0)}   # (market-sale multiplier FS, half-spread ticks) per cost, every engine
MOVE_BARS, MOVE_WIN = 12, 120


@dataclass(frozen=True)
class Rule:
    """One R216 variant. kind G1 - G5 (entry gates) or X1 (exit). Fields not used by a kind are ignored."""
    kind: str
    lo: int = 0                 # G1 - G3: keep lo <= er_sig < hi
    hi: int = 75
    floor: float = 3000.0       # G4: rupees a lot
    X: float = 20.0             # G5: the lowest X% skipped
    N: int = 15                 # X1: minutes from the fill minute
    g: float = 0.05             # X1: the gain over the raw fill the best high must reach

    @property
    def is_exit(self) -> bool:
        return self.kind == "X1"

    @property
    def name(self) -> str:
        p = PRIMARY[self.kind]
        if self == p:
            return self.kind
        if self.kind in ("G1", "G2", "G3"):
            return f"{self.kind}_{self.lo}-{self.hi}"
        if self.kind == "G4":
            return f"G4_{self.floor:g}"
        if self.kind == "G5":
            return f"G5_X{self.X:g}"
        diff = [f"{k}{getattr(self, k):g}" for k in ("N", "g") if getattr(self, k) != getattr(p, k)]
        return "X1_" + "_".join(diff)


PRIMARY = {"G1": Rule("G1", 0, 75), "G2": Rule("G2", 75, 255), "G3": Rule("G3", 0, 255), "G4": Rule("G4", floor=3000.0),
           "G5": Rule("G5", X=20.0), "X1": Rule("X1", N=15, g=0.05)}
NEIGHBOURS = {
    "G1": (Rule("G1", 0, 60), Rule("G1", 0, 90)),
    "G2": (Rule("G2", 60, 240), Rule("G2", 90, 270)),
    "G3": (Rule("G3", 0, 240), Rule("G3", 0, 270)),
    "G4": (Rule("G4", floor=2000.0), Rule("G4", floor=4000.0)),
    "G5": (Rule("G5", X=10.0), Rule("G5", X=30.0)),
    "X1": (Rule("X1", N=10), Rule("X1", N=20), Rule("X1", g=0.03), Rule("X1", g=0.10)),
}
PRIMARIES = tuple(PRIMARY)


def variants() -> list[Rule]:
    """The 20 variants per strategy (PREREG): each primary, then its neighbours."""
    out = []
    for k in PRIMARIES:
        out.append(PRIMARY[k])
        out.extend(NEIGHBOURS[k])
    return out


def neighbours_of(kind: str) -> list[str]:
    return [r.name for r in NEIGHBOURS[kind]]


# ================================================================================================ G1 - G3: time of day
def time_keep(rule: Rule, er_sig) -> np.ndarray:
    """keep lo <= er_sig < hi (minutes from 09:15)."""
    e = np.asarray(er_sig, np.int64)
    return (e >= rule.lo) & (e < rule.hi)


# ================================================================================================ G4: premium floor
def lot_premium(close_row: np.ndarray, er_sig: int, qty: float) -> float:
    """The option's last finite close in minutes er_sig - 5 .. er_sig - 1 (closed before the signal minute) x qty; NaN when
    none. close_row is the trade's own 1-ITM contract's minute closes (375)."""
    for m in range(int(er_sig) - 1, max(int(er_sig) - 6, -1), -1):
        if 0 <= m < len(close_row):
            c = close_row[m]
            if np.isfinite(c) and c > 0:
                return float(c) * float(qty)
    return float("nan")


def premium_keep(rule: Rule, prem: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(keep, status) for lot premiums: 'pass' / 'below' / 'missing' (NaN: taken)."""
    p = np.asarray(prem, float)
    miss = ~np.isfinite(p)
    keep = miss | (np.nan_to_num(p, nan=0.0) >= rule.floor)
    st = np.where(miss, "missing", np.where(keep, "pass", "below")).astype(object)
    return keep, st


# ================================================================================================ G5: move floor
def move_series(cl: np.ndarray, n: int = MOVE_BARS) -> np.ndarray:
    """a_j = mean of |close_k / close_{k-1} - 1| over bars k = j-n+1 .. j (bar j included); NaN where any is missing."""
    c = np.asarray(cl, float)
    r = np.full(len(c), np.nan)
    if len(c) > 1:
        with np.errstate(invalid="ignore", divide="ignore"):
            r[1:] = np.abs(c[1:] / c[:-1] - 1.0)
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        W = np.lib.stride_tricks.sliding_window_view(r, n)
        ok = np.isfinite(W).all(axis=1)
        m = W.mean(axis=1)
        m[~ok] = np.nan
        out[n - 1:] = m
    return out


class MoveBars:
    """One index's bars at one timeframe (R215's fold) with the move-floor flags per X (cached). flag 1.0 = in the lowest
    X% of its own trailing 120 values (skip), 0.0 not, NaN missing."""

    def __init__(self, dn: np.ndarray, close: np.ndarray, tf: int):
        self.B = SQ.Bars(dn, close, tf)
        self.a = move_series(self.B.cl)
        self._f = {}

    def flags(self, X: float) -> np.ndarray:
        if X not in self._f:
            self._f[X] = SQ.squeeze_flags(self.a, X, MOVE_WIN)
        return self._f[X]


def move_decide(M: MoveBars, rule: Rule, day_ord: int, er_sig: int) -> tuple[bool, str]:
    """(keep, status): read at bar s-1, the last closed bar before the signal bar s. 'low' (skipped), 'pass', 'missing'."""
    s = M.B.signal_bar(day_ord, er_sig)
    if s < 1:
        return True, "missing"
    f = M.flags(rule.X)[s - 1]
    if not np.isfinite(f):
        return True, "missing"
    return (False, "low") if f == 1.0 else (True, "pass")


def move_decide_from_minutes(minutes: np.ndarray, t: int, dn: np.ndarray, rule: Rule, tf: int, day_ord: int,
                             er_sig: int) -> tuple:
    """The same decision rebuilt from a flat minute-close array (for robust.scramble_guard)."""
    M = MoveBars(dn, np.asarray(minutes, float).reshape(len(dn), NMIN), tf)
    k, s = move_decide(M, rule, day_ord, er_sig)
    return (int(k), s)


# ================================================================================================ X1: no-progress exit
def _r2(x):
    return np.round(x * 100.0) / 100.0


def _ticks(v_lots):
    if v_lots >= 20.0:
        return 1.0
    if v_lots > 0.0:
        return 2.0
    return 4.0


def _vol5(v, r, qty):
    s = 0.0
    for j in range(max(r - 4, 0), r + 1):
        if j >= 0 and v[j] == v[j]:
            s += v[j]
    return s / qty


def np_exit(C: np.ndarray, ef: int, xr: int, N: int, g: float, qty: float, cost: str, force: bool = False):
    """r207sim's no-progress block as an overlay. C (5, 375) the held contract's O H L C V; ef / xr the engine's own fill
    and exit rows. Returns (acts, exit row, real exit price). It acts only where the engine's exit row is after
    ef + N - 1 (an exit at or before that row stands). force=True (the random twins) skips the progress condition but
    still needs every minute ef .. ef + N - 1 traded and a close at ef + N - 1."""
    if ef < 0 or xr < 0:
        return False, xr, np.nan
    npend = ef + N - 1
    if xr <= npend or npend >= C.shape[1]:
        return False, xr, np.nan
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    E_ = float(o[ef])
    seen, hi = 0, -1.0
    for m in range(ef, npend + 1):
        if l[m] == l[m]:
            seen += 1
            if h[m] > hi:
                hi = h[m]
    if seen != N or not (c[npend] == c[npend]):
        return False, xr, np.nan
    if not force and not (hi < E_ * (1.0 + g) - 1e-9):
        return False, xr, np.nan
    fs, tk = COSTS[cost]
    return True, npend, max(_r2(c[npend] * fs) - tk * _ticks(_vol5(v, npend, qty)) * TICK, 0.0)


def np_rows(P0: np.ndarray, ef: np.ndarray, xr: np.ndarray, rule: Rule, qty: np.ndarray, cost: str, rows=None,
            force: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """np_exit over rows. P0 (n, 5, 375): each row's held contract. Returns (acts (bool), new xr, new real exit (NaN where
    it does not act))."""
    n = len(ef)
    acts = np.zeros(n, bool)
    nx = np.asarray(xr, np.int64).copy()
    px = np.full(n, np.nan)
    for i in (range(n) if rows is None else rows):
        a, x, p = np_exit(P0[i], int(ef[i]), int(xr[i]), rule.N, rule.g, float(qty[i]), cost, force)
        if a:
            acts[i], nx[i], px[i] = True, x, p
    return acts, nx, px
