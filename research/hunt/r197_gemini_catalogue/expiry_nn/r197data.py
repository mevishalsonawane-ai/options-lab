"""R197 inputs: R72 candidates on either era's R29 tables (R196's candidate rule, generalised to any traded index list,
date range and strike offset), the expiry / DTE calendar, India VIX minutes and R196's trade lists.

The candidate rule is R196's `r196study.candidates` line for line (five-index breadth M = 4, entry 09:20 - 15:10, break
strength, wick, straddle_vs_0920, FK); only the inputs' folders, the date range, the traded indices and `itm` are
parameters. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

import r197cfg as K  # noqa: F401  (paths first)
import r196cfg as K196  # noqa: E402
import r196rules as R  # noqa: E402
import r195rules as RR  # noqa: E402
import r29data as D29  # noqa: E402
import r72rules as P72  # noqa: E402
import sim as S29  # noqa: E402
import r197cal as CAL  # noqa: E402

K29 = K196.K29
UNDS = K196.UNDS


class use_tables:
    """Point R29's loader at one era's tables / lake for a block of code."""

    def __init__(self, out: Path, lake: Path):
        self.out, self.lake = out, lake

    def __enter__(self):
        self._o, self._l = K29.OUT, K29.LAKE
        K29.OUT, K29.LAKE = self.out, self.lake

    def __exit__(self, *a):
        K29.OUT, K29.LAKE = self._o, self._l


def index_minutes(out: Path, und: str):
    M = pd.read_parquet(out / f"idx_{und}.parquet")
    M = M[M.flag == "ok"]
    d = pd.to_datetime(M.day).dt.date.map(date.toordinal).values.astype(np.int64)
    return d, M.minute.values.astype(np.int64), M.open.values, M.high.values, M.low.values, M.close.values


def sessions(out: Path, und: str) -> list:
    M = pd.read_parquet(out / f"idx_{und}.parquet", columns=["day", "flag"])
    return sorted(set(pd.to_datetime(M.day[M.flag == "ok"]).dt.date))


def expiries(out: Path, und: str) -> list:
    p = out / f"opt_{und}.npz"
    if not p.exists():
        return []
    z = np.load(p)
    return sorted(date.fromordinal(int(x)) for x in z["expiry"])


def dte_table(out: Path, und: str) -> dict:
    return CAL.dte_table(sessions(out, und), expiries(out, und))


# ------------------------------------------------------------------------------------------------ grids from a lake
def chain_grids(lake: Path, und: str, first: date, last: date):
    """({day: (375,) (ATM CE + ATM PE close) / spot x 100}, {day: (375,) mean ATM CE / PE IV > 0}) from the lake's
    nearest-expiry option files (R196's straddle / IV grids, the same formulas)."""
    strad, ivg = {}, {}
    for p in sorted(lake.glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "offset", "side", "close", "spot", "iv"])
        o = o[(o.offset == 0) & (o.ts.dt.date >= first) & (o.ts.dt.date <= last)]
        if not len(o):
            continue
        o["side"] = o.side.astype(str).str[0].str.upper()
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        c = o[o.side == "C"].drop_duplicates(["d", "m"]).set_index(["d", "m"])
        q = o[o.side == "P"].drop_duplicates(["d", "m"]).set_index(["d", "m"])
        j = c[["close", "spot"]].join(q[["close"]], rsuffix="_p", how="inner")
        j = j[(j.spot > 0) & np.isfinite(j.close) & np.isfinite(j.close_p)]
        s = (j.close + j.close_p) / j.spot * 100.0
        for d, g in s.groupby(level=0):
            a = strad.setdefault(int(d), np.full(R.N, np.nan))
            a[g.index.get_level_values(1).values] = g.values
        v = o[o.iv > 0].groupby(["d", "m"]).iv.mean()
        for d, g in v.groupby(level=0):
            a = ivg.setdefault(int(d), np.full(R.N, np.nan))
            a[g.index.get_level_values(1).values] = g.values
    return strad, ivg


def r196_grid(name: str, und: str) -> dict:
    z = np.load(K.R196_CACHE / f"{name}_{und}.npz")
    return {int(d): a for d, a in zip(z["days"], z["s"])}


# ------------------------------------------------------------------------------------------------ candidates
def candidates(out: Path, exec_unds, first: date, last: date, grids: dict, itms=(0,)) -> list:
    """R196's candidates on the tables in `out`, for the traded indices `exec_unds`, signals first..last. grids[und] =
    (strad, iv). One candidate per (break, itm) with key 'itm'."""
    bars, mins = {}, {}
    for u in UNDS:
        p = out / f"idx_{u}.parquet"
        if not p.exists():
            continue
        d, m, o, h, l, c = index_minutes(out, u)
        bars[u] = R.bars5(d, m, o, h, l, c)
        if u in exec_unds:
            mins[u] = (d, m, c)
    panel = P72.Panel({u: (b[0], b[1], b[2], b[3], b[4], b[5]) for u, b in bars.items()})
    brk4 = P72.breadth_breakout(panel, 4)
    f0, l0 = first.toordinal(), last.toordinal()
    res = []
    with use_tables(out, K29.LAKE):
        for u in exec_unds:
            D, B, O, H, L, C = bars[u]
            op = D29.load_options(u)
            strad, ivg = grids[u]
            md, mm, mc = mins[u]
            day_rows = {}
            starts = np.r_[0, np.flatnonzero(np.diff(md)) + 1]
            for s, e in zip(starts, np.r_[starts[1:], len(md)]):
                day_rows[int(md[s])] = (s, e)
            for i, side, _inval in brk4[u]:
                d = int(D[i])
                er = 5 * (int(B[i]) + 1)
                if d < f0 or d > l0 or not (K196.FIRST_ENTRY_ROW <= er <= K196.LAST_ENTRY_ROW):
                    continue
                t = er - 1
                sd = "C" if side > 0 else "P"
                brk = RR.break_strength(H, L, C, i, side)
                wick = RR.opposing_wick(O[i], H[i], L[i], C[i], side)
                stv = R.straddle_vs_0920(strad.get(d), t)
                semi = None
                se = day_rows.get(d)
                if se is not None:
                    s_, e_ = se
                    sel = mm[s_:e_] <= t
                    semi = R.semi_vol_pct(mc[s_:e_][sel], side)
                iv = ivg.get(d)
                ivt = float(iv[t]) if iv is not None and np.isfinite(iv[t]) else None
                for itm in itms:
                    k = S29.strike_for(op, d, t, sd, itm, K29.STEP[u])
                    res.append(dict(und=u, day=d, er=er, t=t, side=sd, brk=brk, wick=wick, str=stv,
                                    fk=R.fk_ratio(semi, ivt), strike=k, expiry=d in op.expiry, sq=S29.sq_row(op, d),
                                    qty=K29.lot(u, date.fromordinal(d)), bse=u in K29.BSE, _op=op, itm=itm))
    return res


# ------------------------------------------------------------------------------------------------ VIX
def vix_minutes() -> pd.DataFrame:
    """India VIX minutes of both eras: ts (naive IST), day (date), m (row), close."""
    parts = []
    for lake in (K.LAKE_OLD, K.LAKE_NEW):
        for p in sorted(lake.glob("index_1m_INDIAVIX_*.parquet")):
            parts.append(D29._read(p, ["ts", "close"]))
    x = pd.concat(parts, ignore_index=True).drop_duplicates("ts").sort_values("ts")
    x = x[np.isfinite(x.close) & (x.close > 0)]
    x["day"] = x.ts.dt.date
    return x.reset_index(drop=True)


def vix_regime_table(vx: pd.DataFrame, lookback: int = 250) -> dict:
    """{day: median of the previous `lookback` sessions' VIX closes (prior days only)}; needs >= 60 prior sessions."""
    dc = vx.groupby("day").close.last().sort_index()
    out = {}
    vals = dc.values
    for i, d in enumerate(dc.index):
        prev = vals[max(0, i - lookback):i]
        if len(prev) >= 60:
            out[d] = float(np.median(prev))
    return out


def load_list(v: str) -> pd.DataFrame:
    df = pd.read_parquet(K.R196_CACHE / f"r72_trades_{v}.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    return df
