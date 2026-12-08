"""R223 data (PREREG.md section 2). Raw files stay outside git, in ~/.cache/iraalgo/r223.

    python3 -I research/hunt/r223_buying_fresh/r223data.py pack     # real NIFTY option minutes -> real.npz
    python3 -I research/hunt/r223_buying_fresh/r223data.py check    # shapes and dates only (no outcome)

Daily(): NIFTY and India VIX daily bars (Yahoo's public chart API, fetched once into daily/*.csv). Days after LOCK_FROM
(the locked slice, 14 Nov 2026 on) are cut off unless results/LOCKED_READ exists or locked=True is asked by the one reader.
Real(): the release's NIFTY weekly option minutes (1 Apr 2024 - 13 Apr 2026), packed to flat arrays. No outcome is computed
here. Signal source: the index. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
C = Path("~/.cache/iraalgo/r223").expanduser()
REL = C / "rel"
DAILY = C / "daily"
LOCK_FROM = date(2026, 11, 14)
DESIGN_END = date(2026, 11, 13)
FLAG = HERE / "results" / "LOCKED_READ"
N = 375
STEP = 50.0
QTY = 65.0                  # today's NIFTY lot (PREREG section 3)
NOTIONAL_REF = 25_000.0     # proxy: qty = 65 x 25,000 / index
DATED_LOTS = [("2000-01-01", 75), ("2021-07-23", 50), ("2024-04-26", 25), ("2024-11-28", 75), ("2025-12-31", 65)]


def dated_lot(d: date) -> float:
    q = None
    for s, v in DATED_LOTS:
        if d >= date.fromisoformat(s):
            q = v
    return float(q)


# ------------------------------------------------------------------------------------------------ daily history
class Daily:
    """Aligned NIFTY / VIX daily bars: days (date list), o h l c (NIFTY), vix (close; NaN where missing or <= 1)."""

    def __init__(self, locked: bool = False):
        if locked and not FLAG.exists():
            raise RuntimeError("the locked slice opens only after results/LOCKED_READ is written")
        n = pd.read_csv(DAILY / "NSEI.csv", parse_dates=["t"])
        v = pd.read_csv(DAILY / "INDIAVIX.csv", parse_dates=["t"])
        n["t"] = n.t.dt.date
        v["t"] = v.t.dt.date
        n = n[(n.close > 0) & (n.high >= n.low)].drop_duplicates("t", keep="last")
        # Yahoo carries a few non-trading weekend rows (special sessions): keep them only if both series agree
        d = n.merge(v[["t", "close"]].rename(columns={"close": "vix"}), on="t", how="left").sort_values("t")
        d.loc[~(d.vix > 1), "vix"] = np.nan
        hi = None if locked else DESIGN_END
        if hi is not None:
            d = d[d.t <= hi]
        self.df = d.reset_index(drop=True)
        self.days = list(d.t)
        self.o, self.h, self.l, self.c = (d[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        self.vix = d.vix.ffill().to_numpy(float)    # a missing VIX day carries the last close (decided on t-1 anyway)

    def year(self) -> np.ndarray:
        return np.array([d.year for d in self.days])


# ------------------------------------------------------------------------------------------------ real minutes
def _load_raw():
    a = pd.read_parquet(REL / "nifty_prev.parquet")
    b = pd.read_parquet(REL / "nifty_year.parquet")
    x = pd.read_parquet(REL / "expiry_days.parquet")
    x = x[x.underlying == "NIFTY"].drop(columns=["underlying"])
    return pd.concat([a, b], ignore_index=True), x


def pack():
    """real.npz: days (ordinal), idx (nd, 4, 375), vix (nd, 375; NaN where none), keys (n, 4: day i, expiry ordinal,
    right 0 call / 1 put, strike), P (n, 5, 375: O H L C V). Expiring contracts on expiry days come from expiry_days."""
    m, x = _load_raw()
    m["day"] = pd.to_datetime(m["day"]).dt.date
    x["day"] = pd.to_datetime(x["day"]).dt.date
    days = sorted(m.day.unique())
    di = {d: i for i, d in enumerate(days)}
    nd = len(days)

    def row(ts):
        t = pd.to_datetime(ts)
        return ((t.dt.hour * 60 + t.dt.minute) - (9 * 60 + 15)).to_numpy()

    idx = np.full((nd, 4, N), np.nan)
    ix = m[m.right == "IX"]
    r = row(ix.ts)
    ok = (r >= 0) & (r < N)
    ii = ix.day.map(di).to_numpy()[ok]
    for k, col in enumerate(("open", "high", "low", "close")):
        idx[ii, k, r[ok]] = ix[col].to_numpy(float)[ok]
    vix = np.full((nd, N), np.nan)
    e = pd.read_parquet(REL / "extra_series.parquet")
    e = e[e.series == "INDIAVIX"].copy()
    e["day"] = pd.to_datetime(e.ts).dt.date
    e = e[e.day.isin(di)]
    r = row(e.ts)
    ok = (r >= 0) & (r < N)
    vix[e.day.map(di).to_numpy()[ok], r[ok]] = e.close.to_numpy(float)[ok]

    opt = pd.concat([m[m.right != "IX"], x[(x.right != "IX") & x.day.isin(di)]], ignore_index=True)
    opt["exp"] = pd.to_datetime(opt.expiry).dt.date
    opt["r"] = row(opt.ts)
    opt = opt[(opt.r >= 0) & (opt.r < N)]
    g = opt.groupby(["day", "exp", "right", "strike"], sort=True)
    keys = np.zeros((g.ngroups, 4))
    P = np.full((g.ngroups, 5, N), np.nan, np.float32)
    for j, ((d, ex, rt, k), s) in enumerate(g):
        keys[j] = (di[d], ex.toordinal(), 0 if rt == "CE" else 1, k)
        rr = s.r.to_numpy()
        for c, col in enumerate(("open", "high", "low", "close", "volume")):
            P[j, c, rr] = s[col].to_numpy(float)
    np.savez_compressed(C / "real.npz", days=np.array([d.toordinal() for d in days]), idx=idx, vix=vix, keys=keys, P=P)
    print("packed", nd, "days", len(keys), "contracts", days[0], days[-1], flush=True)


class Real:
    """The packed real layer. path(day_i, expiry_ord, right, strike) -> (5, 375) array or None."""

    def __init__(self):
        z = np.load(C / "real.npz")
        self.days = [date.fromordinal(int(o)) for o in z["days"]]
        self.idx, self.vix, self.keys, self.P = z["idx"], z["vix"], z["keys"], z["P"]
        self.lut = {(int(a), int(b), int(c), float(d)): j for j, (a, b, c, d) in enumerate(self.keys)}
        # the series of each day (the nearest expiry that is not today) and the expiring one where present
        ex = {}
        for a, b in self.keys[:, :2]:
            ex.setdefault(int(a), set()).add(int(b))
        self.expiries = {i: sorted(v) for i, v in ex.items()}

    def series(self, i: int):
        """The day's main expiry ordinal: the nearest that is after the day itself."""
        t = self.days[i].toordinal()
        later = [e for e in self.expiries.get(i, []) if e > t]
        return min(later) if later else None

    def path(self, i, exp, right, strike):
        j = self.lut.get((int(i), int(exp), int(right), float(strike)))
        return None if j is None else self.P[j].astype(np.float64)


def check():
    d = Daily()
    print("daily", len(d.days), d.days[0], d.days[-1], "VIX missing", int(np.isnan(d.df.vix).sum()))
    if (C / "real.npz").exists():
        r = Real()
        print("real", len(r.days), r.days[0], r.days[-1], "contracts", len(r.keys))




# ------------------------------------------------------------------------------------------------ the Drive lake (Amendment B)
LAKE = C / "lake"


def _lake_opt_files(kind):
    fs = sorted((LAKE / "options_rolling_1m").glob(f"opt_NIFTY_{kind}_20*.parquet"))
    return fs


def lake_index():
    """NIFTY and VIX 1-minute bars from the lake (2021 - 13 Nov 2026; the 2026 part file and the gap file joined)."""
    def read(pat):
        fs = sorted((LAKE / "index_1m").glob(pat)) + sorted((LAKE / "dhan" / "NIFTY").glob("index_1m_NIFTY_2026_gap*"))
        return fs

    out = {}
    for nm, pat in (("NIFTY", "index_1m_NIFTY_202*.parquet"), ("INDIAVIX", "index_1m_INDIAVIX_202*.parquet")):
        fs = sorted((LAKE / "index_1m").glob(pat))
        if nm == "NIFTY":
            fs += sorted((LAKE / "dhan" / "NIFTY").glob("index_1m_NIFTY_2026_gap*"))
        d = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
        d["ts"] = pd.to_datetime(d.ts).dt.tz_localize(None) if getattr(d.ts.dt, "tz", None) is not None else d.ts
        d = d.drop_duplicates("ts", keep="last").sort_values("ts")
        out[nm] = d
    return out


def pack_lake(kind: str):
    """lake_<kind>.npz in the same layout as real.npz (keys: day i, expiry ordinal 0 = not yet assigned, right, strike).
    The rolling rows are regrouped by (day, side, strike); the expiry is assigned afterwards (assign_expiry)."""
    ix = lake_index()
    n = ix["NIFTY"]
    n = n[n.ts >= "2021-08-02"]
    n["day"] = n.ts.dt.date
    days = sorted(n.day.unique())
    di = {d: i for i, d in enumerate(days)}
    nd = len(days)

    def row(ts):
        return ((ts.dt.hour * 60 + ts.dt.minute) - (9 * 60 + 15)).to_numpy()

    idx = np.full((nd, 4, N), np.nan)
    r = row(n.ts)
    ok = (r >= 0) & (r < N)
    ii = n.day.map(di).to_numpy()[ok]
    for k, col in enumerate(("open", "high", "low", "close")):
        idx[ii, k, r[ok]] = n[col].to_numpy(float)[ok]
    v = ix["INDIAVIX"]
    v = v.assign(day=v.ts.dt.date)
    v = v[v.day.isin(di)]
    vix = np.full((nd, N), np.nan)
    r = row(v.ts)
    ok = (r >= 0) & (r < N)
    vix[v.day.map(di).to_numpy()[ok], r[ok]] = v.close.to_numpy(float)[ok]
    fs = _lake_opt_files(kind)
    if kind == "WEEK":
        fs += sorted((LAKE / "dhan" / "NIFTY").glob("opt_NIFTY_WEEK_2026_gap*"))
    keys, P = [], []
    for f in fs:
        o = pd.read_parquet(f, columns=["side", "open", "high", "low", "close", "volume", "strike", "ts"])
        o["ts"] = pd.to_datetime(o.ts).dt.tz_localize(None)
        o["day"] = o.ts.dt.date
        o = o[o.day.isin(di)]
        o["r"] = row(o.ts)
        o = o[(o.r >= 0) & (o.r < N)].drop_duplicates(["day", "side", "strike", "r"])
        for (d, s, k), g in o.groupby(["day", "side", "strike"], sort=True, observed=True):
            a = np.full((5, N), np.nan, np.float32)
            rr = g.r.to_numpy()
            for c, col in enumerate(("open", "high", "low", "close", "volume")):
                a[c, rr] = g[col].to_numpy(float)
            keys.append((di[d], 0, 0 if s == "C" else 1, float(k)))
            P.append(a)
        print(kind, f.name, len(keys), flush=True)
    keys = np.array(keys)
    order = np.lexsort((keys[:, 3], keys[:, 2], keys[:, 0]))
    np.savez_compressed(C / f"lake_{kind}.npz", days=np.array([d.toordinal() for d in days]), idx=idx, vix=vix,
                        keys=keys[order], P=np.stack(P)[order])
    print("packed lake", kind, nd, "days", len(keys), "contracts", days[0], days[-1], flush=True)


class LakeReal(Real):
    """A lake series packed by pack_lake, with each day's expiry assigned from a calendar: exp_of_day[i] (date)."""

    def __init__(self, kind: str, exp_of_day: dict):
        z = np.load(C / f"lake_{kind}.npz")
        self.days = [date.fromordinal(int(o)) for o in z["days"]]
        self.idx, self.vix, self.P = z["idx"], z["vix"], z["P"]
        keys = z["keys"].copy()
        for j in range(len(keys)):
            keys[j, 1] = exp_of_day[self.days[int(keys[j, 0])]].toordinal()
        self.keys = keys
        self.lut = {(int(a), int(b), int(c), float(d)): j for j, (a, b, c, d) in enumerate(self.keys)}
        self.expiries = {}
        for a, b in self.keys[:, :2]:
            self.expiries.setdefault(int(a), set()).add(int(b))
        self.expiries = {i: sorted(v) for i, v in self.expiries.items()}

    def series(self, i: int):
        """The day's series (as assigned); None when it expires today (nothing in this layer can be held past today)."""
        e = self.expiries.get(i)
        if not e:
            return None
        t = self.days[i].toordinal()
        return e[0] if e[0] > t else None


if __name__ == "__main__":
    {"pack": pack, "check": check, "lake_week": lambda: pack_lake("WEEK"), "lake_month": lambda: pack_lake("MONTH")}[sys.argv[1]]()
