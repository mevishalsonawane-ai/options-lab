"""R211 family E engine and grid (PREREG_E.md): R207's held-contract simulator (r207sim.simulate, Amendment C on: a target
fills only when traded through by a tick, less a market sale's slippage) called per row, with each trade's own fill row as
its entry row and its own square-off row. R209 E's engine (r209esim) plus a % target (tgt_f).

The cost level is set by the process before this module is imported (r211eprice.setup): r206sim's FB / FS / FST are
module constants numba reads when it compiles, so the primary 2x (SLIP2) runs in its own process and numba cache.

Knobs of a shape (`recipe` in recipes.json): money (0 ATM / 1 1-ITM / 2 2-ITM), stop_f (premium stop as a fraction under
the raw fill, -1 none), tgt_rs (net-per-lot rupee target, R106's premium, 0 none), tgt_f (% target over the raw fill,
-1 none), steps ("NONE" / "BE10" / "APP" = R72's ladder + BE10), rs_arm / rs_step (R207's rupee step lock, gross over the
raw fill), tr_arm / tr_gap (% trail, -1 off), tmax (time stop, minutes from the fill minute), be_rs (breakeven once the
best is +Rs be_rs gross over the real fill, 0 off). No no-progress exit; 1 lot.

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent.parent
for p in (HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r206cfg  # noqa: E402,F401  (puts research/ on the path for obuy.costs)
import r206sim as S6  # noqa: E402
import r207sim as S7  # noqa: E402

NAN = np.nan
# R72's own ladder (R186 S6.exits("R72").steps, the same as R51's): +25% keep +5%, +30% breakeven, +60% keep 30%,
# +100% keep 60%; BE10 = breakeven at +10% as a ladder step (keep NaN = the breakeven premium).
BE10 = np.array([[0.10, NAN]])
R72_STEPS = np.array([[0.30, NAN], [0.60, 0.30], [1.00, 0.60], [0.25, 0.05]])
LADDERS = {"NONE": np.zeros((0, 2)), "BE10": BE10, "APP": np.vstack([R72_STEPS, BE10])}
SHAPE = dict(money=1, stop_f=-1.0, tgt_rs=0.0, tgt_f=-1.0, steps="NONE", rs_arm=0.0, rs_step=0.0, tr_arm=-1.0,
             tr_gap=0.0, tmax=30, be_rs=0.0)
APPX = dict(SHAPE, stop_f=0.15, steps="APP", rs_arm=1000.0, rs_step=500.0, tmax=30)


def shape(**kw) -> dict:
    bad = set(kw) - set(SHAPE)
    if bad:
        raise KeyError(bad)
    return {**SHAPE, **kw}


# ------------------------------------------------------------------------------------------------ the per-row engine
@njit(cache=True)
def _entries(P, e, sq, qty, tk):
    n = P.shape[0]
    out = np.full((n, 4), np.nan)
    for i in range(n):
        a, b, c, d = S6.entry_fill(P[i], e[i], sq[i], qty[i], tk)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3] = a, b, c, d
    return out


@njit(cache=True)
def _sim_rows(P, e, sq, stop_f, tgt_f, tabs, steps, be, rs_arm, rs_step, tr_arm, tr_gap, tmax, qty, tk, be_rs):
    """r207sim.simulate on every row with its own entry row e[i] and square-off row sq[i]; target traded through, one lot,
    no no-progress exit. Returns (n, 6): E, real entry, real exit, fill row, exit row, why."""
    n = P.shape[0]
    out = np.full((n, 6), np.nan)
    for i in range(n):
        a, b, c, d, f, g = S7.simulate(P[i], e[i], sq[i], stop_f, -1.0, tgt_f, tabs[i], steps, be[i], rs_arm, rs_step,
                                       tr_arm, tr_gap, tmax, 0, 0.0, qty[i], tk, be_rs, 1.0, 1.0)
        out[i, 0], out[i, 1], out[i, 2], out[i, 3], out[i, 4], out[i, 5] = a, b, c, d, f, g
    return out


class Pricer:
    """Prices shapes on a set of rows: P (n, 3, 5, 375) float64, e / sq int64 rows, qty, dn (days since 1970), bse."""

    def __init__(self, P, e, sq, qty, dn, bse):
        self.P = [np.ascontiguousarray(P[:, m]) for m in range(P.shape[1])]
        self.e, self.sq = np.asarray(e, np.int64), np.asarray(sq, np.int64)
        self.qty, self.dn, self.bse = np.asarray(qty, float), np.asarray(dn, np.int64), np.asarray(bse, bool)
        self._ent, self._tabs = {}, {}

    def entries(self, m: int, tk: float):
        k = (m, tk)
        if k not in self._ent:
            ent = _entries(self.P[m], self.e, self.sq, self.qty, tk)
            ok = np.isfinite(ent[:, 1])
            re_ = np.where(ok, ent[:, 1], 1.0)
            be = np.where(ok, S6.breakeven(re_, self.qty, self.dn, self.bse), 0.0)
            self._ent[k] = (ok, re_, be)
        return self._ent[k]

    def tabs(self, m: int, tk: float, T: float):
        k = (m, tk, T)
        if k not in self._tabs:
            ok, re_, _ = self.entries(m, tk)
            self._tabs[k] = (np.where(ok, S6.target_prices(re_, self.qty, float(T), self.dn, self.bse), -1.0) if T > 0
                             else np.full(len(ok), -1.0))
        return self._tabs[k]

    def price(self, g: dict, tk: float) -> dict:
        """net (NaN = no fill), real_e, real_x, ef, xr, why of every row under the shape g at tk x the half-spread."""
        g = {**SHAPE, **g}
        m = int(g["money"])
        _, _, be = self.entries(m, tk)
        out = _sim_rows(self.P[m], self.e, self.sq, float(g["stop_f"]), float(g["tgt_f"]),
                        self.tabs(m, tk, float(g["tgt_rs"])), LADDERS[g["steps"]], be, float(g["rs_arm"]),
                        float(g["rs_step"]) or 1.0, float(g["tr_arm"]), float(g["tr_gap"]), int(g["tmax"]), self.qty,
                        float(tk), float(g["be_rs"]))
        r = dict(real_e=out[:, 1], real_x=out[:, 2], ef=np.nan_to_num(out[:, 3], nan=-1).astype(int),
                 xr=np.nan_to_num(out[:, 4], nan=-1).astype(int), why=np.nan_to_num(out[:, 5], nan=0).astype(int))
        r["net"] = S6.net(r["real_e"], r["real_x"], self.qty, self.dn, self.bse)
        return r


# ------------------------------------------------------------------------------------------------ the grid (PREREG_E)
STOPS = (0.10, 0.15, 0.20, 0.25, 0.30, 0.40, -1.0)
RTGTS = (500.0, 1000.0, 1500.0, 2000.0, 3000.0, 0.0)
PTGTS = (0.20, 0.30, 0.50, 0.75, 1.00)
TIMES = (15, 30, 45, 60, 90)
LOCK_PAIRS = ((500.0, 250.0), (500.0, 500.0), (750.0, 250.0), (750.0, 500.0), (1000.0, 250.0), (1000.0, 500.0),
              (1000.0, 1000.0), (1500.0, 250.0), (1500.0, 500.0), (1500.0, 1000.0), (2000.0, 250.0), (2000.0, 500.0),
              (2000.0, 1000.0))
NAMED = {"R209-V3": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM",
         "R52": "E3|lock 1000/500 tgt none stop 30% time 90|1ITM"}
APPX_VID = "E5|app ladder+BE10+lock 1000/500 stop 15% time 30|1ITM"


def _s(x):
    return "none" if x < 0 else f"{int(round(x * 100))}%"


def _t(x):
    return "none" if x <= 0 else f"Rs{int(x)}"


def grid() -> list:
    """[(vid, fam, axes, cell, desc, shape)] for E1R, E1P, E2-E5, every strike (a separate grid for neighbours)."""
    rows = []

    def add(fam, axes, cell, desc, g):
        rows.append((f"{fam}|{desc}|{['ATM', '1ITM', '2ITM'][g['money']]}", fam, axes, tuple(cell), desc, g))

    for m in (0, 1, 2):
        for (i, s), (j, T), (k, tm) in itertools.product(enumerate(STOPS), enumerate(RTGTS), enumerate(TIMES)):
            add("E1R", ("stop", "tgt", "time"), (i, j, k), f"stop {_s(s)} tgt {_t(T)} time {tm}",
                shape(money=m, stop_f=s, tgt_rs=T, tmax=tm))
        for (i, s), (j, T), (k, tm) in itertools.product(enumerate(STOPS), enumerate(PTGTS), enumerate(TIMES)):
            add("E1P", ("stop", "tgt", "time"), (i, j, k), f"stop {_s(s)} tgt {int(T * 100)}% time {tm}",
                shape(money=m, stop_f=s, tgt_f=T, tmax=tm))
        for (a, ar), (b, gp), (i, s), (k, tm), (j, T) in itertools.product(
                enumerate((0.10, 0.20, 0.30, 0.50)), enumerate((0.10, 0.20, 0.30)), enumerate((0.15, 0.30, -1.0)),
                enumerate((30, 60, 90)), enumerate((0.0, 2000.0))):
            add("E2", ("arm", "gap", "stop", "time", "tgt"), (a, b, i, k, j),
                f"trail {int(ar * 100)}/{int(gp * 100)} stop {_s(s)} time {tm} tgt {_t(T)}",
                shape(money=m, tr_arm=ar, tr_gap=gp, stop_f=s, tmax=tm, tgt_rs=T))
        for (a, (ar, st)), (j, T), (i, s), (k, tm) in itertools.product(
                enumerate(LOCK_PAIRS), enumerate((0.0, 3000.0)), enumerate((0.15, 0.20, 0.30, 0.40, -1.0)),
                enumerate(TIMES)):
            add("E3", ("lock", "tgt", "stop", "time"), (a, j, i, k),
                f"lock {int(ar)}/{int(st)} tgt {_t(T)} stop {_s(s)} time {tm}",
                shape(money=m, rs_arm=ar, rs_step=st, tgt_rs=T, stop_f=s, tmax=tm))
        for (a, kind), (j, T), (i, s), (k, tm) in itertools.product(
                enumerate(("10%", 250.0, 500.0, 1000.0)), enumerate((1000.0, 1500.0, 2000.0, 3000.0, 0.0)),
                enumerate((0.15, 0.30, -1.0)), enumerate((30, 60, 90))):
            if kind != "10%" and T > 0 and not kind < T:
                continue
            kw = dict(steps="BE10") if kind == "10%" else dict(be_rs=kind)
            add("E4", ("be", "tgt", "stop", "time"), (a, j, i, k),
                f"be {kind if kind == '10%' else 'Rs' + str(int(kind))} tgt {_t(T)} stop {_s(s)} time {tm}",
                shape(money=m, tgt_rs=T, stop_f=s, tmax=tm, **kw))
        for (i, s), (k, tm) in itertools.product(enumerate(STOPS), enumerate(TIMES)):
            add("E5", ("stop", "time"), (i, k), f"app ladder+BE10+lock 1000/500 stop {_s(s)} time {tm}",
                dict(APPX, money=m, stop_f=s, tmax=tm))
    return rows
