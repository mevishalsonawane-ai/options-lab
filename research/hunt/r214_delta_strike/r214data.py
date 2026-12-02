"""R214 data (PREREG.md): for every row of each universe, the option chain at positions J = -7 .. 7 around the trade's ATM
on its side - each contract's (5, 375) O H L C V minutes from the same day stores the strategies were priced on, the raw
lake's OI minutes, the index close (the forward) - and the expiry day.

    python3 research/hunt/r214_delta_strike/r214data.py build main      # R51, R72, LIQ (20 Nov 2024 - 13 Nov 2026)
    python3 research/hunt/r214_delta_strike/r214data.py build unseen    # R51u, R72u, LIQu (2021 - 2024; only after UNSEEN_READ)
    -> ~/.cache/iraalgo/r214/chain_<U>.npz (outside git)

Universes (rows in their source order):
  R51   R202's R51 trades (R209 E's r51_paths.npz, und / side from R209 G's trades.parquet), 3,014
  R72   R202's R72 trades (R211 C's cands.npz at base_idx), 2,315
  LIQ   every Liquidity candidate the app's pricing fills (R213 C's cands.npz), 1,303 (re-walked per rule later)
  R51u  R210's walked unseen R51 trades kept by breadth15 >= 4 (keep_B15), 1-ITM = strike_used, square-off 15:15
  R72u  R211 U's unseen R72 app trades, 2,934        LIQu  R213 U's unseen Liquidity app trades, 1,228
No outcome is computed here. Signal source: the index; only the option is bought. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import json
import pickle
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HUNT / "r51"))
sys.path.insert(0, str(HERE))
import r51data  # noqa: E402,F401  (the Day class, for the pickles)
import r214chain as CH  # noqa: E402

C = Path("~/.cache/iraalgo").expanduser()
OUT = C / "r214"
STORES = {"main": C / "r186ext_nov/cache/r51/clean_post", "unseen": C / "r211/U/cache_unseen/r51/clean_post"}
LAKES = {"main": C / "r186ext_nov/lake_joined", "unseen": C / "r211/U/lake"}
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0}
BSE = ("SENSEX", "BANKEX")
EPOCH = date(1970, 1, 1).toordinal()
UNIVERSES = {"main": ("R51", "R72", "LIQ"), "unseen": ("R51u", "R72u", "LIQu")}
FLAG = HERE / "results" / "UNSEEN_READ"
# lots in force (r51cfg.LOTS) - only the unseen R51 rows need it (R210's rows carry no quantity)
LOTS = {
    "NIFTY": [("2000-01-01", 75), ("2021-07-23", 50), ("2024-04-26", 25), ("2024-11-28", 75), ("2025-12-31", 65)],
    "BANKNIFTY": [("2000-01-01", 25), ("2023-07-21", 15), ("2024-11-28", 30), ("2025-06-27", 35), ("2025-12-31", 30)],
    "FINNIFTY": [("2000-01-01", 40), ("2024-07-24", 25), ("2024-11-28", 65), ("2025-12-31", 60)],
    "SENSEX": [("2000-01-01", 10), ("2024-11-28", 20)],
    "MIDCPNIFTY": [("2000-01-01", 75), ("2024-11-28", 120), ("2025-06-27", 140), ("2025-12-31", 120)],
}


def lot(und: str, d: date) -> float:
    q = None
    for s, v in LOTS[und]:
        if d >= date.fromisoformat(s):
            q = v
    return float(q)


def dn_day(dn) -> date:
    return date.fromordinal(int(dn) + EPOCH)


# ------------------------------------------------------------------------------------------------ the rows
def rows_of(u: str) -> pd.DataFrame:
    """und, side, strike1 (the trade's own 1-ITM), er, sq, qty, dn, fx, src (index in its source table)."""
    if u == "R51":
        z = np.load(C / "r209/E/r51_paths.npz")
        g = pd.read_parquet(C / "r209/G/trades.parquet")
        assert (g.strike.values == z["strike"]).all() and (g.er.values == z["er"]).all()
        df = pd.DataFrame(dict(und=g.und.values, side=g.side.values, strike1=z["strike"], er=z["er"], sq=z["sq"],
                               qty=z["qty"], dn=z["dn"], fx=-1))
    elif u == "R72":
        z = np.load(C / "r211/C/cands.npz")
        bi = np.asarray(json.loads((C / "r211/C/cands_meta.json").read_text())["base_idx"], int)
        df = pd.DataFrame(dict(und=z["und"][bi], side=z["side"][bi], strike1=z["strike"][bi], er=z["er"][bi],
                               sq=z["sq"][bi], qty=z["qty"][bi], dn=z["dn"][bi], fx=-1))
    elif u == "LIQ":
        z = np.load(C / "r213/C/cands.npz")
        df = pd.DataFrame(dict(und=z["und"], side=z["side"], strike1=z["strike"], er=z["er"], sq=z["sq"], qty=z["qty"],
                               dn=z["dn"], fx=z["fx"]))
    elif u == "R51u":
        w = pd.read_parquet(C / "r210/walked_trades.parquet")
        w = w[w.keep_B15.values].reset_index(drop=True)
        days = [pd.Timestamp(d).date() for d in w.day]
        df = pd.DataFrame(dict(und=w.und.values, side=w.side.values, strike1=w.strike_used.values.astype(float),
                               er=w.er.values.astype(int), sq=360, qty=[lot(a, d) for a, d in zip(w.und, days)],
                               dn=[d.toordinal() - EPOCH for d in days], fx=-1))
        df["src"] = np.flatnonzero(pd.read_parquet(C / "r210/walked_trades.parquet").keep_B15.values)
        return df
    elif u in ("R72u", "LIQu"):
        t = pd.read_parquet(C / ("r211" if u == "R72u" else "r213") / "U/unseen/trades.parquet")
        df = pd.DataFrame(dict(und=t.und.values, side=t.side.values, strike1=t.strike.values.astype(float),
                               er=t.er.values.astype(int), sq=t.sq.values.astype(int), qty=t.qty.values.astype(float),
                               dn=t.dn.values.astype(int), fx=-1))
    else:
        raise KeyError(u)
    df["src"] = np.arange(len(df))
    return df


# ------------------------------------------------------------------------------------------------ the lake (raw OI)
def lake_oi(lake: Path, und: str, need: pd.DataFrame) -> dict:
    """{(day, side, strike): (oi (375,), vendor iv (375,))} for the (day, side, strike) in `need`, from the raw WEEK files."""
    out = {}
    days = set(need.day)
    keys = set(zip(need.day, need.side, need.strike))
    for y in sorted({d.year for d in days}):
        p = lake / f"opt_{und}_WEEK_{y}.parquet"
        if not p.exists():
            continue
        o = pd.read_parquet(p, columns=["ts", "side", "strike", "oi", "iv"])
        ts = pd.to_datetime(o.ts)
        if ts.dt.tz is not None:
            ts = ts.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        o["day"] = ts.dt.date
        o["r"] = (ts.dt.hour * 60 + ts.dt.minute - CH.OPEN_M).astype(np.int32)
        o = o[(o.r >= 0) & (o.r < 375) & o.day.isin(days)]
        o["s"] = o.side.astype(str).str[0].str.upper()
        o = o.drop_duplicates(["day", "s", "strike", "r"], keep="first")
        for (d, s, k), h in o.groupby(["day", "s", "strike"], sort=False):
            if (d, s, float(k)) not in keys:
                continue
            a = np.full((2, 375), np.nan, np.float32)
            a[0, h.r.values] = h.oi.values
            a[1, h.r.values] = h.iv.values
            out[(d, s, float(k))] = a
    return out


def lake_step(lake: Path, und: str, df: pd.DataFrame) -> np.ndarray:
    """The strike gap the lake lists on each row's day and side at minutes [er-3, er-1]: the most common difference of
    the sorted strikes printed then (NaN when fewer than 3 strikes)."""
    out = np.full(len(df), np.nan)
    days = set(df.day)
    for y in sorted({d.year for d in days}):
        p = lake / f"opt_{und}_WEEK_{y}.parquet"
        if not p.exists():
            continue
        o = pd.read_parquet(p, columns=["ts", "side", "strike"])
        ts = pd.to_datetime(o.ts)
        if ts.dt.tz is not None:
            ts = ts.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        o["day"] = ts.dt.date
        o["r"] = (ts.dt.hour * 60 + ts.dt.minute - CH.OPEN_M).astype(np.int32)
        o = o[o.day.isin(days)]
        o["s"] = o.side.astype(str).str[0].str.upper()
        g = {k: v for k, v in o.groupby(["day", "s"])}
        for i, r in df[[d.year == y for d in df.day]].iterrows():
            h = g.get((r.day, r.side))
            if h is None:
                continue
            ks = np.unique(h.strike.values[(h.r.values >= r.er - 3) & (h.r.values <= r.er - 1)])
            if len(ks) >= 3:
                dd = np.round(np.diff(ks), 4)
                v, c = np.unique(dd, return_counts=True)
                out[df.index.get_loc(i)] = float(v[c.argmax()])
    return out


# ------------------------------------------------------------------------------------------------ the build
def build_one(u: str, window: str):
    df = rows_of(u)
    df["day"] = [dn_day(x) for x in df.dn]
    n = len(df)
    strikes = np.full((n, CH.NJ), np.nan)
    P = np.full((n, CH.NJ, 5, 375), np.nan, np.float32)
    OI = np.full((n, CH.NJ, 375), np.nan, np.float32)
    VIV = np.full((n, CH.NJ), np.nan, np.float32)            # the vendor's IV at the OI lookup (a check only)
    FWD = np.full((n, 375), np.nan, np.float32)
    exp_dn = np.full(n, -1, np.int64)
    step_used = np.zeros(n)
    step_lake = np.full(n, np.nan)
    s0_same = np.zeros(n, bool)
    for und, idx in df.groupby("und").groups.items():
        idx = np.asarray(sorted(idx))
        sub = df.loc[idx]
        with open(STORES[window] / f"day_{und}.pkl", "rb") as f:
            days = pickle.load(f)
        flagged = sorted(d for d, D in days.items() if D.expiry)
        step_lake[idx] = lake_step(LAKES[window], und, sub)
        for i in idx:
            r = df.loc[i]
            stp = STEP[und] if window == "main" or not np.isfinite(step_lake[i]) else step_lake[i]
            step_used[i] = stp
            sgn = 1.0 if r.side == "C" else -1.0
            atm = float(r.strike1) + sgn * stp                     # 1-ITM moved one step out of the money
            strikes[i] = atm + CH.J * stp
            D = days.get(r.day)
            if D is None:
                continue
            FWD[i] = D.idx[3]
            for jj in range(CH.NJ):
                c = D.contract(r.side, float(strikes[i, jj]))
                if c is not None:
                    P[i, jj] = c
            # the weekly / monthly series: the gap of the flags around the day
            near = [d for d in flagged if abs((d - r.day).days) <= 45]
            gaps = np.diff([d.toordinal() for d in near]) if len(near) >= 2 else np.array([30])
            e = CH.expiry_for(r.day, flagged, weekly=bool(np.median(gaps) < 10))
            exp_dn[i] = -1 if e is None else e.toordinal() - EPOCH
            s0_same[i] = np.isclose(strikes[i, CH.S0_I[r.side]], r.strike1)
        need = pd.DataFrame([(df.day[i], df.side[i], float(k)) for i in idx for k in strikes[i]],
                            columns=["day", "side", "strike"])
        lk = lake_oi(LAKES[window], und, need)
        for i in idx:
            for jj in range(CH.NJ):
                a = lk.get((df.day[i], df.side[i], float(strikes[i, jj])))
                if a is not None:
                    OI[i, jj] = a[0]
                    v, m = CH._last(a[1], int(df.er[i]))
                    VIV[i, jj] = v
        del days
        print(u, und, len(idx), flush=True)
    assert s0_same.all(), "position S0 is not the trade's own strike"
    has = np.isfinite(P[:, :, 0]).any(axis=2)
    meta = dict(universe=u, rows=n, step_lake_agrees=int(np.sum(np.isclose(step_lake, step_used))),
                step_lake_known=int(np.isfinite(step_lake).sum()), expiry_missing=int((exp_dn < 0).sum()),
                has_path_by_pos={int(j): int(has[:, k].sum()) for k, j in enumerate(CH.J)},
                s0_path=int(has[np.arange(n), [CH.S0_I[s] for s in df.side]].sum()), built="2 Dec 2026")
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez(OUT / f"chain_{u}.npz", P=P, OI=OI, VIV=VIV, FWD=FWD, strikes=strikes, exp_dn=exp_dn, step=step_used,
             step_lake=step_lake, und=df.und.values.astype("U12"), side=df.side.values.astype("U1"),
             strike1=df.strike1.values.astype(float), er=df.er.values.astype(np.int64), sq=df.sq.values.astype(np.int64),
             qty=df.qty.values.astype(float), dn=df.dn.values.astype(np.int64), fx=df.fx.values.astype(np.int64),
             src=df.src.values.astype(np.int64))
    (OUT / f"chain_{u}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta), flush=True)


def load(u: str) -> dict:
    z = np.load(OUT / f"chain_{u}.npz")
    d = {k: z[k] for k in z.files}
    d["bse"] = np.isin(d["und"], BSE)
    d["day"] = np.array([dn_day(x) for x in d["dn"]])
    return d


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["build"] and a[1:2] and a[1] in UNIVERSES:
        if a[1] == "unseen" and not FLAG.exists():
            sys.exit("write results/UNSEEN_READ first (r214study.py flag), after the main results")
        for u in (a[2:] or UNIVERSES[a[1]]):
            build_one(u, a[1])
    else:
        sys.exit(__doc__)
