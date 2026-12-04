"""R220 data (PREREG.md): R218's NIFTY and SENSEX cubes (index minutes, option minutes) joined into one series per index
over 2 Aug 2021 - 13 Nov 2026, plus the context the proxies need from the Dhan lake (India VIX minutes; the weekly
option chain's OI at ATM +/- 10 strikes), packed once outside git.

    python3 -I research/hunt/r220_online_backtest/r220data.py extras    # -> ~/.cache/iraalgo/r220/extras_<UND>.npz

`market(und)` is the one loader. No option outcome is computed here. Signal source: the index; the lake's VIX and OI are
context around the index signal only (CLAUDE.md, 14 Oct). Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import glob
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r218_small_account"))
import r218data as DA  # noqa: E402

C = DA.C
OUT = C / "r220"
UNDS = DA.UNDS
N = 375
SPAN = (date(2021, 8, 2), date(2026, 11, 13))
UNSEEN_LAST = date(2024, 11, 19)
LAKES = (C / "r198_lake", C / "r186ext_nov/lake")


class Market:
    """One index over the whole span: days (ordinals), idx (nd, 4, 375) O H L C, exp, hasopt, qty, step, and the option
    paths P (n, 5, 375) float32 with lookup (day i, side 0 = CE / 1 = PE, strike) -> row of P. Days 2 Sep - 19 Nov 2024
    come from the unseen store (it has their options); the main store adds 21 Nov 2024 on (20 Nov 2024 was a holiday)."""

    def __init__(self, und: str, lo: date = SPAN[0], hi: date = SPAN[1]):
        self.und, self.step = und, DA.STEP[und]
        parts = []
        if lo <= UNSEEN_LAST:
            parts.append(DA.Cube("unseen", und, lo, min(hi, UNSEEN_LAST)))
        if hi > UNSEEN_LAST:
            parts.append(DA.Cube("main", und, max(lo, date(2024, 11, 20)), hi))
        self.days = np.concatenate([p.days for p in parts])
        self.idx = np.concatenate([p.idx for p in parts])
        self.exp = np.concatenate([p.exp for p in parts])
        self.hasopt = np.concatenate([p.hasopt for p in parts])
        self.qty = np.concatenate([p.qty for p in parts])
        assert (np.diff(self.days) > 0).all()
        Ps, self.lookup, off, base = [], {}, 0, 0
        for p in parts:
            rows = sorted(set(p.lookup.values()))
            remap = {r: j for j, r in enumerate(rows)}
            Ps.append(np.asarray(p._P[rows], np.float32))
            for (i, s, k), r in p.lookup.items():
                self.lookup[(i + base, s, k)] = remap[r] + off
            off += len(rows)
            base += len(p.days)
        self.P = np.concatenate(Ps) if Ps else np.zeros((0, 5, N), np.float32)
        self.extras = extras(und, self.days)

    def row(self, i: int, side: int, strike: float) -> int:
        return self.lookup.get((i, side, float(strike)), -1)

    def day_index(self, ordinal: int) -> int:
        k = np.searchsorted(self.days, ordinal)
        return int(k) if k < len(self.days) and self.days[k] == ordinal else -1


@lru_cache(maxsize=None)
def market(und: str) -> Market:
    return Market(und)


# ------------------------------------------------------------------------------------------------ lake extras
def _minute_row(ts: pd.Series) -> np.ndarray:
    t = ts.dt.tz_convert("Asia/Kolkata") if ts.dt.tz is not None else ts
    return (t.dt.hour * 60 + t.dt.minute - 555).to_numpy()


def _ordinal(ts: pd.Series) -> np.ndarray:
    t = ts.dt.tz_convert("Asia/Kolkata") if ts.dt.tz is not None else ts
    return np.array([d.toordinal() for d in t.dt.date], np.int64)


def build_extras(und: str):
    """Per day x minute: India VIX close; the chain's call / put OI summed over ATM +/- 5 (PCR and total OI); the call
    wall (the strike above spot with the most call OI) and the put wall (below spot, most put OI) with each wall
    strike's own OI 15 and 30 minutes earlier; and max pain at 12:00 over the strikes held (ATM +/- 10). NaN where the
    lake has no row or the OI is zero (SENSEX OI is zero in the lake before 2024)."""
    OUT.mkdir(parents=True, exist_ok=True)
    vix = {}
    for f in sorted(sum((glob.glob(str(L / "index_1m_INDIAVIX_*.parquet")) for L in LAKES), [])):
        d = pd.read_parquet(f, columns=["close", "ts"])
        for o, r, c in zip(_ordinal(d.ts), _minute_row(d.ts), d.close.to_numpy()):
            if 0 <= r < N:
                vix.setdefault(int(o), np.full(N, np.nan))[r] = c
    keys = ("call5", "put5", "kc", "kc_oi", "kp", "kp_oi")
    day = {}
    files = sorted(sum((glob.glob(str(L / f"opt_{und}_WEEK_*.parquet")) for L in LAKES), []))
    for f in files:
        d = pd.read_parquet(f, columns=["offset", "side", "strike", "oi", "spot", "ts"])
        d = d[d.oi > 0]
        if not len(d):
            continue
        d["o"], d["r"] = _ordinal(d.ts), _minute_row(d.ts)
        d = d[(d.r >= 0) & (d.r < N)]
        print(f, len(d), flush=True)
        for o, g in d.groupby("o", sort=True):
            A = {k: np.full(N, np.nan) for k in keys}
            A["mp_noon"] = np.nan
            near = g[g.offset.abs() <= 5]
            cs = near[near.side == "C"].groupby("r").oi.sum()
            ps = near[near.side == "P"].groupby("r").oi.sum()
            A["call5"][cs.index.to_numpy()] = cs.to_numpy()
            A["put5"][ps.index.to_numpy()] = ps.to_numpy()
            # per-strike OI matrices (strike x minute) for the walls
            for side, kk, ko, above in (("C", "kc", "kc_oi", True), ("P", "kp", "kp_oi", False)):
                s = g[g.side == side]
                if not len(s):
                    continue
                M = s.pivot_table(index="strike", columns="r", values="oi", aggfunc="last")
                M = M.reindex(columns=range(N))
                strikes = M.index.to_numpy(float)
                X = M.to_numpy(float)
                spot = s.groupby("r").spot.last().reindex(range(N)).to_numpy(float)
                ok = (strikes[:, None] > spot[None, :]) if above else (strikes[:, None] < spot[None, :])
                Y = np.where(ok & np.isfinite(X), X, -1.0)
                j = np.argmax(Y, axis=0)
                has = Y[j, np.arange(N)] > 0
                A[kk][has] = strikes[j[has]]
                A[ko][has] = Y[j[has], np.arange(N)[has]]
                A[kk + "_15"] = np.full(N, np.nan)
                A[kk + "_30"] = np.full(N, np.nan)
                for lag in (15, 30):
                    for r in np.flatnonzero(has):
                        if r - lag >= 0 and np.isfinite(X[j[r], r - lag]):
                            A[kk + f"_{lag}"][r] = X[j[r], r - lag]
            # max pain at 12:00 (row 165) over the strikes held then
            m = g[(g.r == 165)]
            if len(m):
                c = m[m.side == "C"].groupby("strike").oi.last()
                p = m[m.side == "P"].groupby("strike").oi.last()
                ks = np.union1d(c.index.to_numpy(float), p.index.to_numpy(float))
                if len(ks) >= 5:
                    ck, cv = c.index.to_numpy(float), c.to_numpy(float)
                    pk, pv = p.index.to_numpy(float), p.to_numpy(float)
                    pain = [(cv * np.maximum(K - ck, 0)).sum() + (pv * np.maximum(pk - K, 0)).sum() for K in ks]
                    A["mp_noon"] = float(ks[int(np.argmin(pain))])
            day[int(o)] = A
    ords = np.array(sorted(set(day) | set(vix)), np.int64)
    out = dict(ords=ords, vix=np.stack([vix.get(int(o), np.full(N, np.nan)) for o in ords]))
    for k in keys + ("kc_15", "kc_30", "kp_15", "kp_30"):
        out[k] = np.stack([day[int(o)].get(k, np.full(N, np.nan)) if int(o) in day else np.full(N, np.nan) for o in ords])
    out["mp_noon"] = np.array([day[int(o)]["mp_noon"] if int(o) in day else np.nan for o in ords])
    np.savez_compressed(OUT / f"extras_{und}.npz", **out)
    print(und, "extras", len(ords), "days;", int(np.isfinite(out["call5"]).any(1).sum()), "with OI", flush=True)


def extras(und: str, days: np.ndarray) -> dict:
    """The extras aligned to `days` (NaN where missing). Empty arrays of NaN if the file was never built."""
    f = OUT / f"extras_{und}.npz"
    nd = len(days)
    if not f.exists():
        return {}
    z = np.load(f)
    pos = {int(o): j for j, o in enumerate(z["ords"])}
    take = np.array([pos.get(int(d), -1) for d in days])
    out = {}
    for k in z.files:
        if k == "ords":
            continue
        a = z[k]
        shp = (nd,) + a.shape[1:]
        b = np.full(shp, np.nan)
        m = take >= 0
        b[m] = a[take[m]]
        out[k] = b
    return out


if __name__ == "__main__":
    if sys.argv[1:2] == ["extras"]:
        for u in UNDS:
            build_extras(u)
    else:
        sys.exit(__doc__)
