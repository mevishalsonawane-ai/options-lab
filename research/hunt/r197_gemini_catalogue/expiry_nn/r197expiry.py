"""R197 Suite A (PREREG.md): R72 by trading DTE / expiry type / VIX regime / strike offset, on R196's lists (Jul 2024 -
13 Nov 2026) and a NIFTY extension on 1 Mar 2022 - 29 Dec 2023 (R196's rule and R29's simulator, unchanged).

    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197expiry.py ext     # extension + strike scans -> cache
    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197expiry.py split   # -> results/r197_expiry.json

Signal source: the five indices' 5-minute bars; only options are bought. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r197cfg as K  # noqa: E402
import r197data as DA  # noqa: E402
import r197cal as CAL  # noqa: E402
import r196study as S196  # noqa: E402
import r196rules as R  # noqa: E402

LIST_VARIANTS = {"B0": ((), "X1"), "A0": ((), "X4"), "B2x": (("str", "brk", "wick"), "X1"),
                 "F1": (("str", "brk", "wick", "fk"), "X1")}


def to_frame(tr: list) -> pd.DataFrame:
    return pd.DataFrame(dict(day=[date.fromordinal(t["day"]) for t in tr],
                             time=[f"{(555 + t['er']) // 60:02d}:{(555 + t['er']) % 60:02d}" for t in tr],
                             index=[t["und"] for t in tr], side=[t["side"] for t in tr], lots=1,
                             qty=[t["qty"] for t in tr], strike=[t["strike"] for t in tr],
                             entry=[t["entry"] for t in tr], exit=[t["exit"] for t in tr],
                             net=[round(t["net"], 2) for t in tr],
                             net_2x=[round(t["net2"] if t["net2"] is not None else t["net"], 2) for t in tr],
                             exit_reason=[S196.REASON.get(t["reason"], str(t["reason"])) for t in tr],
                             hold_min=[t["exit_row"] - t["er"] for t in tr], brk=[t["brk"] for t in tr],
                             expiry_day=[t["expiry"] for t in tr], itm=[t["itm"] for t in tr]))


def build_lists(cands: list, tag: str) -> dict:
    """R196's variants B0 / A0 / B2x / F1 at itm 0, and B0 at every itm, walked with multi-slot (cap 3 per index-day)."""
    priced = {}
    for ex in ("X1", "X4"):
        priced[ex] = (S196.price(cands, ex, 1.0), S196.price(cands, ex, 2.0))
    out = {}
    jobs = [(v, f, ex, 0) for v, (f, ex) in LIST_VARIANTS.items()] + \
           [(f"B0_itm{i:+d}", (), "X1", i) for i in K.STRIKE_ITM if i != 0]
    for name, filters, ex, itm in jobs:
        r1, r2 = priced[ex]
        pool = [dict(c, **r1[j], net2=r2[j].get("net")) for j, c in enumerate(cands)
                if c["itm"] == itm and S196.keep(c, filters)]
        tr = R.walk(pool, "MS", max_per_index_day=K196_MAX())
        df = to_frame(tr)
        df.to_parquet(K.CACHE / f"r72_{tag}_{name}.parquet", index=False)
        out[name] = len(df)
    return out


def K196_MAX():
    import r196cfg
    return r196cfg.MAX_PER_INDEX_DAY


def ext():
    K.CACHE.mkdir(parents=True, exist_ok=True)
    g = DA.chain_grids(K.LAKE_OLD, "NIFTY", K.EXT_FIRST, K.EXT_LAST)
    c_old = DA.candidates(K.OUT_OLD, ("NIFTY",), K.EXT_FIRST, K.EXT_LAST, {"NIFTY": g}, itms=K.STRIKE_ITM)
    print("old candidates", len(c_old), flush=True)
    print("old", build_lists(c_old, "old"), flush=True)
    del c_old
    gn = (DA.r196_grid("strad", "NIFTY"), DA.r196_grid("r72_iv", "NIFTY"))
    c_new = DA.candidates(K.OUT_NEW, ("NIFTY",), date(2024, 7, 1), K.LAST, {"NIFTY": gn}, itms=K.STRIKE_ITM)
    print("new candidates", len(c_new), flush=True)
    print("new", build_lists(c_new, "new"), flush=True)


# ------------------------------------------------------------------------------------------------ split
def _p(st: dict):
    t, n = st.get("day_t"), st.get("days", 0)
    if t is None or n < 3:
        return None
    from scipy.stats import t as T
    return float(1.0 - T.cdf(t, n - 1))


def cell(df: pd.DataFrame) -> dict:
    s = R.stats(df.net.values, [str(x) for x in df.day], df.net_2x.values)
    s["net_per_trade"] = None if not len(df) else round(float(df.net.mean()), 1)
    s["p_one_sided"] = _p(s)
    return s


def annotate(df: pd.DataFrame, cal: dict, vreg: dict, vx_by_day: dict) -> pd.DataFrame:
    """Adds dte, kind (weekly / monthly), bucket, vix_high (VIX at the signal minute > its prior-250-session median)."""
    df = df.copy()
    dte, kind, vh = [], [], []
    for d, u, tm in zip(df.day, df["index"], df.time):
        z = cal.get(u, {}).get(d)
        dte.append(None if z is None else z[0])
        kind.append(None if z is None else z[1])
        t = int(tm[:2]) * 60 + int(tm[3:]) - 555 - 1
        v = vx_by_day.get(d)
        med = vreg.get(d)
        x = None
        if v is not None and med is not None:
            ok = v[: t + 1]
            ok = ok[np.isfinite(ok)]
            if len(ok):
                x = bool(ok[-1] > med)
        vh.append(x)
    df["dte"], df["kind"], df["vix_high"] = dte, kind, vh
    df["bucket"] = [None if pd.isna(x) else CAL.bucket(int(x)) for x in df.dte]
    return df


def table(df: pd.DataFrame) -> dict:
    known = df[df.dte.notna()]
    out = {"all": cell(df), "dte_unknown": int(df.dte.isna().sum())}
    for b in K.DTE_BUCKETS:
        out[f"dte_{b}"] = cell(known[known.bucket == b])
    out["dte_3plus"] = cell(known[known.dte >= 3])
    out["dte_0_monthly"] = cell(known[(known.dte == 0) & (known.kind == "monthly")])
    out["dte_0_weekly"] = cell(known[(known.dte == 0) & (known.kind == "weekly")])
    out["weekly_cycle"] = cell(known[known.kind == "weekly"])
    out["monthly_cycle"] = cell(known[known.kind == "monthly"])
    for lab, sel in (("vix_high", known.vix_high == True), ("vix_low", known.vix_high == False)):  # noqa: E712
        sub = known[sel]
        out[lab] = cell(sub)
        out[f"{lab}_dte_0"] = cell(sub[sub.dte == 0])
        out[f"{lab}_dte_3plus"] = cell(sub[sub.dte >= 3])
    return out


def split() -> dict:
    cal = {}
    for u in ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"):
        cal[u] = DA.dte_table(K.OUT_NEW, u)
    cal_old = {"NIFTY": DA.dte_table(K.OUT_OLD, "NIFTY")}
    for u in cal_old:
        cal[u] = {**cal_old[u], **cal[u]}
    vx = DA.vix_minutes()
    vreg = DA.vix_regime_table(vx)
    vx_by_day = {}
    for d, g in vx.groupby("day"):
        a = np.full(375, np.nan)
        a[g.m.values] = g.close.values
        vx_by_day[d] = a
    res = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(),
                         expiry_days={u: len(DA.expiries(K.OUT_NEW, u)) for u in cal} | {"NIFTY_2021_23": len(DA.expiries(K.OUT_OLD, "NIFTY"))},
                         monthly_nifty_expiries_2022_23=sum(1 for e in CAL.monthly_set(DA.expiries(K.OUT_OLD, "NIFTY")) if e >= K.EXT_FIRST),
                         periods={k: [str(a), str(b)] for k, (a, b) in K.A_PERIODS.items()})}
    lists = {}
    for v in K.A_LISTS:
        new = DA.load_list(v)
        old = pd.read_parquet(K.CACHE / f"r72_old_{v}.parquet")
        old["day"] = pd.to_datetime(old.day).dt.date
        lists[v] = pd.concat([old.drop(columns=["itm"]), new], ignore_index=True)
    for v, df in lists.items():
        df = annotate(df, cal, vreg, vx_by_day)
        for scope in ("NIFTY", "ALL4"):
            sub = df if scope == "ALL4" else df[df["index"] == "NIFTY"]
            for p, (a, b) in K.A_PERIODS.items():
                s = sub[(sub.day >= a) & (sub.day <= b)]
                if not len(s):
                    continue
                res[f"{v}|{scope}|{p}"] = table(s)
    # strike scan (NIFTY, B0 signals at each offset), both eras
    scan = {}
    for era, (a, b) in (("old", (K.EXT_FIRST, K.EXT_LAST)), ("new", (date(2024, 7, 1), date(2026, 10, 31))),
                        ("nov", (date(2026, 11, 1), K.LAST))):
        for i in K.STRIKE_ITM:
            name = "B0" if i == 0 else f"B0_itm{i:+d}"
            f = pd.read_parquet(K.CACHE / f"r72_{'old' if era == 'old' else 'new'}_{name}.parquet")
            f["day"] = pd.to_datetime(f.day).dt.date
            f = annotate(f[(f.day >= a) & (f.day <= b)], cal, vreg, vx_by_day)
            scan[f"{era}|itm{i:+d}"] = {"all": cell(f), "dte_0": cell(f[f.dte == 0]), "dte_3plus": cell(f[f.dte >= 3]),
                                        "mean_entry": None if not len(f) else round(float(f.entry.mean()), 2)}
    res["strike_scan"] = scan
    # R196 B0 NIFTY vs this rebuild (same rule): a check that the generalised candidate code is R196's
    r196 = DA.load_list("B0")
    r196 = r196[r196["index"] == "NIFTY"]
    mine = pd.read_parquet(K.CACHE / "r72_new_B0.parquet")
    res["_check_rebuild_vs_r196_B0_nifty"] = dict(r196_trades=len(r196), r196_net=round(float(r196.net.sum())),
                                                  rebuild_trades=len(mine), rebuild_net=round(float(mine.net.sum())))
    # BH across every DTE cell (buckets x periods x lists x scopes), descriptive
    pv = {}
    for k, v in res.items():
        if "|" in k and isinstance(v, dict) and "dte_0" in v:
            for b in ("dte_0", "dte_1", "dte_2", "dte_3", "dte_4+", "dte_0_monthly", "dte_0_weekly", "dte_3plus"):
                pv[f"{k}|{b}"] = v[b]["p_one_sided"]
    q = R.bh(pv)
    res["_bh"] = {"cells": len([x for x in pv.values() if x is not None]),
                  "q_below_0.10": {k: q[k] for k in q if q[k] is not None and q[k] < 0.10}}
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_expiry.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    {"ext": ext, "split": split}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
