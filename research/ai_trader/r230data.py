"""R230 data (PREREG.md): one grid per index and session from Boss's Drive lake, outside git.

    python3 -I research/ai_trader/r230data.py build     # -> ~/.cache/iraalgo/ai/grid/<IDX>.npz (+ chain paths per year)

A session row holds 375 minutes (09:15 .. 15:29 IST) of the index (O H L C), India VIX (close), and per-minute option-
chain summaries from the nearest-expiry rolling chain (ATM-10..+10): ATM IV, ATM straddle, put-call IV skew, OI by side,
ATM volume, the ATM call's 1-minute range / price (a liquidity proxy) and whether it traded. Nothing about the future is
computed here: labels live in r230features.labels. Missing minutes stay NaN (a feed gap is never a zero).
Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import glob
import io
import os
import sys
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

# R249 (10 Dec 2026): the forward test builds in its own folder and past 13 Nov by setting these two (defaults unchanged).
C = Path(os.environ.get("IRAALGO_AI_CACHE", "~/.cache/iraalgo/ai")).expanduser()
LAKE = C / "lake"
GRID = C / "grid"
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
N = 375
OPEN_MIN = 9 * 60 + 15
FIRST, LAST = date(2021, 8, 2), date.fromisoformat(os.environ.get("IRAALGO_AI_LAST", "2026-11-13"))
# dated lot sizes (r214data.LOTS)
LOTS = {
    "NIFTY": [("2000-01-01", 75), ("2021-07-23", 50), ("2024-04-26", 25), ("2024-11-28", 75), ("2025-12-31", 65)],
    "BANKNIFTY": [("2000-01-01", 25), ("2023-07-21", 15), ("2024-11-28", 30), ("2025-06-27", 35), ("2025-12-31", 30)],
    "FINNIFTY": [("2000-01-01", 40), ("2024-07-24", 25), ("2024-11-28", 65), ("2025-12-31", 60)],
    "SENSEX": [("2000-01-01", 10), ("2024-11-28", 20)],
    "MIDCPNIFTY": [("2000-01-01", 75), ("2024-11-28", 120), ("2025-06-27", 140), ("2025-12-31", 120)],
}
BSE = ("SENSEX",)


def lot(und: str, d: date) -> float:
    q = None
    for s, v in LOTS[und]:
        if d >= date.fromisoformat(s):
            q = v
    return float(q)


def _read(pattern: str, cols=None) -> pd.DataFrame:
    fs = sorted(glob.glob(str(LAKE / pattern)))
    if not fs:
        return pd.DataFrame()
    x = pd.concat([pd.read_parquet(f, columns=cols) for f in fs], ignore_index=True)
    x["ts"] = pd.to_datetime(x.ts)
    if x.ts.dt.tz is not None:
        x["ts"] = x.ts.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    return x


def _grid_of(x: pd.DataFrame, cols) -> tuple[np.ndarray, dict]:
    """(days ordinals, {col: (nd, N)}) from a minute frame with ts; minutes outside 09:15-15:29 dropped."""
    m = (x.ts.dt.hour * 60 + x.ts.dt.minute - OPEN_MIN).to_numpy()
    d = x.ts.dt.date.to_numpy()
    ok = (m >= 0) & (m < N)
    x, m, d = x[ok], m[ok], d[ok]
    days = np.array(sorted(set(d)))
    pos = {v: i for i, v in enumerate(days)}
    di = np.array([pos[v] for v in d])
    out = {}
    for c in cols:
        a = np.full((len(days), N), np.nan)
        a[di, m] = x[c].to_numpy(float)
        out[c] = a
    return np.array([v.toordinal() for v in days]), out


def index_grid(und: str):
    x = _read(f"index_1m_{und}_20*.parquet", ["ts", "open", "high", "low", "close"])
    x = x[x.close > 0].drop_duplicates("ts", keep="last")
    return _grid_of(x, ["open", "high", "low", "close"])


def chain_grid(und: str):
    """Per-minute chain summaries, one year file at a time (memory)."""
    days_all, parts = [], []
    for f in sorted(glob.glob(str(LAKE / f"opt_{und}_WEEK_20*.parquet"))):
        o = pd.read_parquet(f, columns=["ts", "offset", "side", "high", "low", "close", "iv", "volume", "strike", "oi", "spot"])
        o["ts"] = pd.to_datetime(o.ts).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        o["side"] = o.side.astype(str)
        o = o.drop_duplicates(["ts", "side", "offset"], keep="last")
        g = {}
        c0 = o[(o.offset == 0) & (o.side == "C")].set_index("ts")
        p0 = o[(o.offset == 0) & (o.side == "P")].set_index("ts")
        p3 = o[(o.offset == -3) & (o.side == "P")].set_index("ts")
        c3 = o[(o.offset == 3) & (o.side == "C")].set_index("ts")
        oi = o.groupby(["ts", "side"]).oi.sum().unstack()
        df = pd.DataFrame(index=sorted(set(o.ts)))
        df["atm_iv"] = (c0.iv + p0.iv) / 2.0
        df["straddle"] = c0.close + p0.close
        df["atm_strike"] = c0.strike
        df["spot"] = c0.spot
        df["skew"] = p3.iv - c3.iv
        df["oi_c"] = oi.get("C")
        df["oi_p"] = oi.get("P")
        df["atm_vol"] = c0.volume.fillna(0) + p0.volume.reindex(c0.index).fillna(0)
        df["atm_rng"] = (c0.high - c0.low) / c0.close.where(c0.close > 0)
        df["atm_traded"] = (c0.volume > 0).astype(float)
        df.index.name = "ts"
        df = df.reset_index()
        days, gr = _grid_of(df, [c for c in df.columns if c != "ts"])
        days_all.append(days)
        parts.append(gr)
        print(f"  {Path(f).name}: {len(days)} sessions", flush=True)
    days = np.concatenate(days_all)
    out = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    # a day split across two files (gap / fill parts): keep the row with more minutes
    keep = {}
    for i, d in enumerate(days):
        n = np.isfinite(out["straddle"][i]).sum()
        if d not in keep or n > keep[d][1]:
            keep[d] = (i, n)
    idx = np.array([keep[d][0] for d in sorted(keep)])
    return days[idx], {k: v[idx] for k, v in out.items()}


def option_paths(und: str, day_ord: int, kind: str = "WEEK") -> dict:
    """{(side, strike): (5, N) O H L C V} for one session (the agent's pricing; read lazily, cached by year).
    kind: "WEEK" the nearest-expiry file (default), "MONTH" the monthly-expiry file (R244)."""
    d = date.fromordinal(int(day_ord))
    fr = _year_frame(und, d.year, kind)
    sl = fr.get(day_ord)
    if sl is None:
        return {}
    return sl


_YEAR_CACHE: dict = {}


def _year_frame(und: str, year: int, kind: str = "WEEK") -> dict:
    key = (und, year, kind)
    if key in _YEAR_CACHE:
        return _YEAR_CACHE[key]
    for k in [k for k in _YEAR_CACHE if k[1] != year]:     # keep every index of one year (the agent walks day by day)
        del _YEAR_CACHE[k]
    o = _read(f"opt_{und}_{kind}_{year}*.parquet", ["ts", "side", "open", "high", "low", "close", "volume", "strike"])
    out: dict = {}
    if len(o):
        o["side"] = o.side.astype(str)
        o = o.drop_duplicates(["ts", "side", "strike"], keep="last")
        m = (o.ts.dt.hour * 60 + o.ts.dt.minute - OPEN_MIN).to_numpy()
        o = o[(m >= 0) & (m < N)]
        m = m[(m >= 0) & (m < N)]
        o = o.assign(m=m, d=[v.toordinal() for v in o.ts.dt.date])
        for (dd, s, k), g in o.groupby(["d", "side", "strike"], sort=False):
            a = np.full((5, N), np.nan)
            mm = g.m.to_numpy()
            for j, c in enumerate(("open", "high", "low", "close", "volume")):
                a[j, mm] = g[c].to_numpy(float)
            out.setdefault(dd, {})[(s, float(k))] = a
    _YEAR_CACHE[key] = out
    return out


def participants() -> pd.DataFrame:
    """NSE participant-wise OI by date (as on the close of that date). Columns per FII / Client."""
    rows = []
    for z in sorted(glob.glob(str(LAKE / "participants/oi/oi_20*.zip"))):
        with zipfile.ZipFile(z) as zf:
            for n in zf.namelist():
                try:
                    d = pd.to_datetime(n.split("_")[-1][:8], format="%d%m%Y").date()
                    raw = zf.read(n).decode("utf-8", "ignore").splitlines()
                    h = next(i for i, ln in enumerate(raw) if "Client Type" in ln)
                    t = pd.read_csv(io.StringIO("\n".join(raw[h:])))
                except Exception:
                    continue
                t.columns = [str(c).strip() for c in t.columns]
                t[t.columns[0]] = t[t.columns[0]].astype(str).str.strip()
                t = t.set_index(t.columns[0])
                for who in ("FII", "Client"):
                    if who not in t.index:
                        continue
                    r = pd.to_numeric(t.loc[who].astype(str).str.replace(",", "").str.strip(), errors="coerce")
                    if isinstance(r, pd.DataFrame):
                        r = r.iloc[0]
                    try:
                        rows.append(dict(date=d, who=who, fl=r["Future Index Long"], fs=r["Future Index Short"],
                                         cl=r["Option Index Call Long"], cs=r["Option Index Call Short"],
                                         pl=r["Option Index Put Long"], ps=r["Option Index Put Short"]))
                    except KeyError:
                        continue                        # an odd file layout: that day has no participant row
    p = pd.DataFrame(rows)
    p["fut_net"] = (p.fl - p.fs) / (p.fl + p.fs)
    p["call_net"] = (p.cl - p.cs) / (p.cl + p.cs)
    p["put_net"] = (p.pl - p.ps) / (p.pl + p.ps)
    w = p.pivot_table(index="date", columns="who", values=["fut_net", "call_net", "put_net"])
    w.columns = [f"{a}_{b.lower()}" for a, b in w.columns]
    return w.sort_index()


def build():
    GRID.mkdir(parents=True, exist_ok=True)
    vd, vg = index_grid("INDIAVIX")
    np.savez_compressed(GRID / "INDIAVIX.npz", days=vd, close=vg["close"])
    participants().to_parquet(GRID / "participants.parquet")
    for und in UNDS:
        print(und, flush=True)
        d, g = index_grid(und)
        cd, cg = chain_grid(und)
        pos = {v: i for i, v in enumerate(cd)}
        keep = np.array([v in pos for v in d]) & (d >= FIRST.toordinal()) & (d <= LAST.toordinal())
        # warm-up sessions (no chain) are kept for daily context: flag hasopt
        has = np.array([v in pos for v in d])
        ch = {}
        for k, a in cg.items():
            b = np.full((len(d), N), np.nan)
            ii = np.where(has)[0]
            b[ii] = a[[pos[v] for v in d[has]]]
            ch[k] = b
        np.savez_compressed(GRID / f"{und}.npz", days=d, hasopt=has & keep, **g, **ch)
        print(f"  {und}: {len(d)} sessions, {int((has & keep).sum())} with chain", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
