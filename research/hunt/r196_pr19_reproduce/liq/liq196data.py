"""R196 (Liquidity) data: index minutes, option tables (R29's format) and the ATM straddle per minute, 20 Jun 2024 -
13 Nov 2026, from the joined lake.

    python3 -I research/hunt/r196_pr19_reproduce/liq/liq196data.py [UND ...]

Writes <OUT>/r29/idx_<UND>.parquet and opt_<UND>.npz (R29's own files, read back with r29data.load_index / load_options)
and <OUT>/strad_<UND>.npz (day ordinals x 375 rows of straddle_pct = (ATM CE close + ATM PE close) / spot x 100, R30's
chain feature). The option build is R29's `build_options` rule for rule (mislabelled rows dropped, first print of a minute
kept, ATM = offset 0, expiry days by R25's time-value rule), read one year at a time with compact types to keep memory
moderate. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import liq196cfg as K
import r29data as D29

COLS = ["ts", "offset", "side", "strike", "spot", "open", "high", "low", "close", "volume"]


def straddle_grid(rows: pd.DataFrame) -> dict:
    """{day ordinal: (375,) straddle_pct} from option rows with d, m, side ('C' / 'P'), offset, close, spot.
    NaN where the minute has no ATM CE, ATM PE or spot. Pure."""
    a = rows[rows.offset == 0]
    out = {}
    if not len(a):
        return out
    c = a[a.side == "C"].drop_duplicates(["d", "m"]).set_index(["d", "m"])
    p = a[a.side == "P"].drop_duplicates(["d", "m"]).set_index(["d", "m"])
    j = c[["close", "spot"]].join(p[["close"]], rsuffix="_p", how="inner")
    j = j[(j.spot > 0) & np.isfinite(j.close) & np.isfinite(j.close_p)]
    s = (j.close + j.close_p) / j.spot * 100.0
    for d, g in s.groupby(level=0):
        arr = np.full(K.N, np.nan)
        arr[g.index.get_level_values(1).values] = g.values
        out[int(d)] = arr
    return out


def straddle_vs_0920(strad: np.ndarray, t: int, anchor: int = K.ANCHOR_ROW) -> float:
    """R30's straddle_vs_0920 at row t: strad[t] / strad[anchor] - 1. NaN when t < anchor (not known yet) or either value
    is missing or not positive. Pure."""
    if strad is None or t < anchor or t >= len(strad):
        return float("nan")
    a, b = strad[t], strad[anchor]
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0:
        return float("nan")
    return float(a / b - 1.0)


# ------------------------------------------------------------------------------------------------ FK Parkinson gate
FK_WINDOW, FK_MIN_BARS, FK_MIN_RATIO = 30, 15, 0.60
ANNUALIZE_1M_PCT = float(np.sqrt(252.0 * 375.0) * 100.0)


def parkinson_rv_pct(h: np.ndarray, l: np.ndarray, t: int, window: int = FK_WINDOW, min_bars: int = FK_MIN_BARS) -> float:
    """LiquidityRules.parkinsonRvPct (PR 19, 2d597bf8) on today's 1-minute index rows 0..t: the last `window` valid bars
    (finite, low > 0, high >= low); NaN with fewer than `min_bars`. Annualised %, sqrt(252 x 375). Pure."""
    if t < 0:
        return float("nan")
    hh, ll = np.asarray(h[:t + 1], float), np.asarray(l[:t + 1], float)
    ok = np.isfinite(hh) & np.isfinite(ll) & (ll > 0) & (hh >= ll)
    hh, ll = hh[ok][-window:], ll[ok][-window:]
    if len(hh) < min_bars:
        return float("nan")
    r = np.log(hh / ll)
    return float(np.sqrt(np.mean(r * r) / (4.0 * np.log(2.0))) * ANNUALIZE_1M_PCT)


def fk_ratio(rv_pct: float, iv_pct: float) -> float:
    """LiquidityRules.feynmanKacParkinsonRatio: RV / max(1, IV); NaN when either is unknown, RV < 0 or IV <= 0. Pure."""
    if not (np.isfinite(rv_pct) and np.isfinite(iv_pct)) or rv_pct < 0 or iv_pct <= 0:
        return float("nan")
    return float(rv_pct / max(1.0, iv_pct))


def iv_grid(und: str) -> dict:
    """{day ordinal: (375,) mean ATM (offset 0) CE / PE IV > 0 per minute} - the R72 agent's rule (r72/r196study.iv_grid)."""
    out = {}
    for p in sorted(K.LAKE.glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "offset", "side", "iv"])
        o = o[(o.offset == 0) & (o.iv > 0) & (o.ts.dt.date >= K.HIST_FROM) & (o.ts.dt.date <= K.LAST)]
        if not len(o):
            continue
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        g = o.groupby(["d", "m"]).iv.mean()
        for d, x in g.groupby(level=0):
            a = out.setdefault(int(d), np.full(K.N, np.nan))
            a[x.index.get_level_values(1).values] = x.values
        del o
    return out


def load_iv(und: str) -> dict:
    p = K.OUT / f"liq_iv_{und}.npz"
    if not p.exists():
        g = iv_grid(und)
        ds = np.array(sorted(g), dtype=np.int64)
        np.savez(p, days=ds, s=np.stack([g[d] for d in ds]) if len(ds) else np.zeros((0, K.N)))
    z = np.load(p)
    return {int(d): a for d, a in zip(z["days"], z["s"])}


def build_options(und: str):
    files = sorted(K.LAKE.glob(f"opt_{und}_WEEK_*.parquet"))
    step = K.STEP[und]
    frames, tvs, strad = [], [], {}
    for p in files:
        o = D29._read(p, COLS)
        o = o[(o.ts.dt.date >= K.HIST_FROM) & (o.ts.dt.date <= K.LAST)]
        if not len(o):
            continue
        o["side"] = o.side.astype(str).str[0].str.upper()
        o = o[(o.strike - o.spot).abs() <= 12 * step]
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int32)
        o = o.drop(columns=["ts"]).drop_duplicates(["d", "m", "side", "strike"], keep="first")
        a = o[(o.offset == 0) & (o.m == 360)]
        if len(a):
            pv = a.pivot_table(index="d", columns="side", values="close", aggfunc="first")
            s = a.groupby("d").agg(spot=("spot", "first"), k=("strike", "first"))
            j = pv.join(s)
            if "C" in j and "P" in j:
                tvs.append((j.C + j.P - (j.spot - j.k).abs()) / j.spot * 100)
        strad.update(straddle_grid(o))
        for c in ("open", "high", "low", "close", "volume", "strike"):
            o[c] = o[c].astype(np.float32 if c != "strike" else np.float64)
        o["m"] = o.m.astype(np.int16)
        o["offset"] = o.offset.astype(np.int8)
        frames.append(o[["d", "m", "side", "strike", "offset", "open", "high", "low", "close", "volume"]])
        del o
    x = pd.concat(frames, ignore_index=True)
    del frames
    x = x.drop_duplicates(["d", "m", "side", "strike"], keep="first")
    atm_rows = x[x.offset == 0].drop_duplicates(["d", "m"])
    atm = {}
    for d, g in atm_rows.groupby("d"):
        a = np.full(K.N, np.nan)
        a[g.m.values] = g.strike.values
        atm[int(d)] = a
    x = x.sort_values(["d", "side", "strike", "m"]).reset_index(drop=True)
    g = x.groupby(["d", "side", "strike"], sort=False).size()
    ends = np.cumsum(g.values)
    starts = ends - g.values
    key = {(int(d), s, float(k)): (int(a), int(b)) for (d, s, k), a, b in zip(g.index, starts, ends)}
    tv = pd.concat(tvs).sort_index() if tvs else pd.Series(dtype=float)
    tv = tv[~tv.index.duplicated()]
    f32 = lambda c: x[c].values.astype(np.float32)
    op = D29.Opt(x.m.values.astype(np.int16), f32("open"), f32("high"), f32("low"), f32("close"), f32("volume"),
                 key, atm, {int(d) for d in D29.expiry_days(tv)})
    return op, strad


def save_strad(und: str, strad: dict):
    ds = np.array(sorted(strad), dtype=np.int64)
    np.savez(K.OUT / f"strad_{und}.npz", days=ds, s=np.stack([strad[d] for d in ds]) if len(ds) else np.zeros((0, K.N)))


def load_strad(und: str) -> dict:
    z = np.load(K.OUT / f"strad_{und}.npz")
    return {int(d): a for d, a in zip(z["days"], z["s"])}


def build(und: str) -> dict:
    (K.OUT / "r29").mkdir(parents=True, exist_ok=True)
    M = D29.index_minutes(und)
    M = M[(pd.to_datetime(M.day).dt.date >= K.HIST_FROM)].reset_index(drop=True)
    M.to_parquet(K.K29.OUT / f"idx_{und}.parquet")
    op, strad = build_options(und)
    D29.save_options(und, op)
    save_strad(und, strad)
    od = sorted(op.atm)
    return dict(und=und, index_days=int(M.day.nunique()), index_last=str(M.ts.max()), option_days=len(od),
                option_first=str(date.fromordinal(od[0])), option_last=str(date.fromordinal(od[-1])),
                expiry_days=len(op.expiry), strad_days=len(strad))


if __name__ == "__main__":
    for u in sys.argv[1:] or K.UNDS:
        print(build(u), flush=True)
