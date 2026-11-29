"""R196 (R72 part) study (PREREG.md): PR 19's R72 Breadth Donchian recipe on R29's simulator, Jul 2024 - 13 Nov 2026.

    python3 -I research/hunt/r196_pr19_reproduce/r72/r196study.py iv        # ATM IV grids -> ~/.cache/iraalgo/r196/r72_iv_<UND>.npz
    python3 -I research/hunt/r196_pr19_reproduce/r72/r196study.py run       # -> results/r196_r72.json, trade lists in the cache

Needs R29's option tables and the straddle grids in ~/.cache/iraalgo/r196 (built by the Liquidity part's r196data.py, the
same R29 rule). Signal source: the five indices' own 5-minute bars; only the ATM option is bought. Plain-English notes,
29 Nov 2026.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r196cfg as K  # noqa: E402  (sets the lake / R29 paths first)
import r196rules as R  # noqa: E402
import r195rules as RR  # noqa: E402
import r29data as D29  # noqa: E402
import r72rules as P72  # noqa: E402
import sim as S29  # noqa: E402

K29 = K.K29


# ------------------------------------------------------------------------------------------------ inputs
def index_minutes(und: str):
    """(day ordinal, m, o, h, l, c) of every good minute of the lake, oldest first."""
    M = D29.index_minutes(und)
    M = M[M.flag == "ok"]
    d = pd.to_datetime(M.day).dt.date.map(date.toordinal).values.astype(np.int64)
    return d, M.minute.values.astype(np.int64), M.open.values, M.high.values, M.low.values, M.close.values


def iv_grid(und: str) -> dict:
    """{day ordinal: (375,) mean of the ATM (offset 0) CE / PE IV > 0 at each minute}, one lake year at a time."""
    out = {}
    for p in sorted(K29.LAKE.glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "offset", "side", "iv"])
        o = o[(o.offset == 0) & (o.iv > 0) & (o.ts.dt.date >= date(2024, 6, 1)) & (o.ts.dt.date <= K.LAST)]
        if not len(o):
            continue
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        g = o.groupby(["d", "m"]).iv.mean()
        for d, s in g.groupby(level=0):
            a = out.setdefault(int(d), np.full(R.N, np.nan))
            a[s.index.get_level_values(1).values] = s.values
        del o
    return out


def build_iv():
    for u in K.EXEC:
        g = iv_grid(u)
        ds = np.array(sorted(g), dtype=np.int64)
        np.savez(K.CACHE / f"r72_iv_{u}.npz", days=ds, s=np.stack([g[d] for d in ds]))
        print(u, len(ds), flush=True)


def _grid(name: str, und: str) -> dict:
    z = np.load(K.CACHE / f"{name}_{und}.npz")
    return {int(d): a for d, a in zip(z["days"], z["s"])}


# ------------------------------------------------------------------------------------------------ candidates
def candidates() -> list:
    """Every Ex-BN R72 break (M = 4 of the five) from 1 Jul 2024 with entry minute 09:20 - 15:10, with its bar, break
    strength, wick, straddle_vs_0920, FK ratio and the option it buys."""
    bars, mins = {}, {}
    for u in K.UNDS:
        d, m, o, h, l, c = index_minutes(u)
        bars[u] = R.bars5(d, m, o, h, l, c)
        if u in K.EXEC:
            mins[u] = (d, m, c)
    panel = P72.Panel({u: (b[0], b[1], b[2], b[3], b[4], b[5]) for u, b in bars.items()})
    brk4 = P72.breadth_breakout(panel, 4)
    first = K.FIRST_SIGNAL.toordinal()
    out = []
    for u in K.EXEC:
        D, B, O, H, L, C = bars[u]
        op = D29.load_options(u)
        strad, ivg = _grid("strad", u), _grid("r72_iv", u)
        md, mm, mc = mins[u]
        day_rows = {}
        starts = np.r_[0, np.flatnonzero(np.diff(md)) + 1]
        for s, e in zip(starts, np.r_[starts[1:], len(md)]):
            day_rows[int(md[s])] = (s, e)
        for i, side, _inval in brk4[u]:
            d = int(D[i])
            er = 5 * (int(B[i]) + 1)
            if d < first or d > K.LAST.toordinal() or not (K.FIRST_ENTRY_ROW <= er <= K.LAST_ENTRY_ROW):
                continue
            t = er - 1
            sd = "C" if side > 0 else "P"
            brk = RR.break_strength(H, L, C, i, side)
            wick = RR.opposing_wick(O[i], H[i], L[i], C[i], side)
            stv = R.straddle_vs_0920(strad.get(d), t)
            se = day_rows.get(d)
            semi = None
            if se is not None:
                s_, e_ = se
                sel = mm[s_:e_] <= t
                semi = R.semi_vol_pct(mc[s_:e_][sel], side)
            iv = ivg.get(d)
            ivt = float(iv[t]) if iv is not None and np.isfinite(iv[t]) else None
            k = S29.strike_for(op, d, t, sd, 0, K29.STEP[u])
            out.append(dict(und=u, day=d, er=er, t=t, side=sd, brk=brk, wick=wick, str=stv, fk=R.fk_ratio(semi, ivt),
                            strike=k, expiry=d in op.expiry, sq=S29.sq_row(op, d), qty=K29.lot(u, date.fromordinal(d)),
                            bse=u in K29.BSE, _op=op))
    return out


def price(cands: list, exit_name: str, mult: float) -> list:
    """R29's simulator on each candidate: dict(filled, entry, exit, exit_row, reason, net, cost)."""
    a = K.EXITS[exit_name]
    res = []
    for c in cands:
        P = None if c["strike"] is None else c["_op"].path(c["day"], c["side"], c["strike"])
        if P is None:
            res.append(dict(filled=False))
            continue
        en, ex, xr, why, _ = S29.simulate(P, c["t"], c["sq"], a[0], a[1], a[2], a[3], a[4], a[5], a[6], float(c["qty"]), mult)
        if not np.isfinite(en):
            res.append(dict(filled=False))
            continue
        net = float(S29.net(np.array([en]), np.array([ex]), c["qty"], c["bse"])[0])
        res.append(dict(filled=True, entry=float(en), exit=float(ex), exit_row=int(xr), reason=int(why), net=net,
                        cost=float(en) * c["qty"]))
    return res


REASON = {S29.R_STOP: "stop", S29.R_LOCK: "lock", S29.R_TARGET: "target", S29.R_TIME: "time", S29.R_SQ: "squareoff",
          S29.R_MISSING: "missing_price"}


def keep(c: dict, filters) -> bool:
    if "str" in filters and not R.straddle_expanding(c["str"]):
        return False
    if "brk" in filters and (c["brk"] is None or c["brk"] < RR.MIN_BREAK_STRENGTH - RR.EPS):
        return False
    if "wick" in filters and not (c["wick"] < RR.MAX_OPPOSING_WICK - RR.EPS):
        return False
    if "fk" in filters and not R.fk_pass(c["fk"]):
        return False
    return True


def run() -> dict:
    cands = candidates()
    print("candidates", len(cands), flush=True)
    priced = {}
    for ex in sorted({v[1] for v in K.VARIANTS.values()}):
        priced[ex] = (price(cands, ex, 1.0), price(cands, ex, 2.0))
        print("priced", ex, flush=True)
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), candidates=len(cands),
                         candidates_with_option=sum(c["strike"] is not None for c in cands),
                         periods={k: [str(a), str(b)] for k, (a, b) in K.PERIODS.items()})}
    pvals = {}
    for name, (filters, ex, slot, noexp) in K.VARIANTS.items():
        r1, r2 = priced[ex]
        pool = []
        for j, c in enumerate(cands):
            if noexp and c["expiry"]:
                continue
            if not keep(c, filters):
                continue
            pool.append(dict(c, **r1[j], net2=r2[j].get("net"), j=j))
        if slot == "MS":
            tr = R.walk(pool, "MS", max_per_index_day=K.MAX_PER_INDEX_DAY)
        elif slot == "MSu":
            tr = R.walk(pool, "MS", max_per_index_day=10**9)
        elif slot == "S1":
            tr = R.walk(pool, "S1", cap=K.CAP_S1, max_per_index_day=K.MAX_PER_INDEX_DAY)
        else:
            tr = R.walk(pool, "B2", cap=K.CAP_B2, max_per_index_day=K.MAX_PER_INDEX_DAY,
                        last_entry_row=K.B2_LAST_ENTRY_ROW, max_per_day=1)
        for t in tr:                       # a 2x run can, rarely, not fill where 1x did: count it at 1x's exit as 0 extra
            if t["net2"] is None:
                t["net2"] = t["net"]
        df = pd.DataFrame(dict(day=[date.fromordinal(t["day"]) for t in tr],
                               time=[f"{(555 + t['er']) // 60:02d}:{(555 + t['er']) % 60:02d}" for t in tr],
                               index=[t["und"] for t in tr], side=[t["side"] for t in tr], lots=1,
                               qty=[t["qty"] for t in tr], strike=[t["strike"] for t in tr],
                               entry=[t["entry"] for t in tr], exit=[t["exit"] for t in tr],
                               net=[round(t["net"], 2) for t in tr], net_2x=[round(t["net2"], 2) for t in tr],
                               exit_reason=[REASON.get(t["reason"], str(t["reason"])) for t in tr],
                               hold_min=[t["exit_row"] - t["er"] for t in tr], brk=[t["brk"] for t in tr],
                               expiry_day=[t["expiry"] for t in tr]))
        df.to_parquet(K.CACHE / f"r72_trades_{name}.parquet", index=False)
        v = {"filters": list(filters), "exit": ex, "slot": slot, "no_expiry": noexp, "pool": len(pool)}
        for p, (a, b) in K.PERIODS.items():
            s = df[(df.day >= a) & (df.day <= b)]
            v[p] = R.stats(s.net.values, [str(x) for x in s.day], s.net_2x.values)
            if p == "pr_window_2024-07..2026-10":
                v[p]["by_index"] = {u: R.stats(g.net.values, [str(x) for x in g.day], g.net_2x.values)
                                    for u, g in s.groupby("index")}
                v[p]["exit_reasons"] = s.exit_reason.value_counts().to_dict()
                tt, nd = v[p]["day_t"], v[p]["days"]
                pvals[name] = None if tt is None else float(1.0 - _tcdf(tt, nd - 1))
        out[name] = v
        w = v["pr_window_2024-07..2026-10"]
        print(name, w["trades"], w["win"], w["net"], w["net_2x"], w["pf"], w["day_t"], flush=True)
    q = R.bh(pvals)
    for name in K.VARIANTS:
        out[name]["pr_window_p_one_sided"] = None if pvals[name] is None else round(pvals[name], 5)
        out[name]["pr_window_bh_q"] = q[name]
    out["_hunt"] = hunt_pick(out)
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r196_r72.json").write_text(json.dumps(out, indent=1, default=str))
    return out


def _tcdf(t: float, df: int) -> float:
    from scipy.stats import t as T
    return float(T.cdf(t, df))


def hunt_pick(out: dict) -> dict:
    """PREREG's selection rule on design only: H with win >= 70% and the highest net; else the highest win with net > 0."""
    des = "design_2024-07..2025-12"
    hs = {k: out[k][des] for k in out if k.startswith("H") and out[k][des]["trades"]}
    ok = {k: s for k, s in hs.items() if s["win"] >= 0.70}
    if ok:
        pick, why = max(ok, key=lambda k: ok[k]["net"]), "win >= 70%, highest net"
    else:
        pos = {k: s for k, s in hs.items() if s["net"] > 0}
        pick, why = (max(pos, key=lambda k: pos[k]["win"]), "none at 70%: highest win with net > 0") if pos else (None, "none")
    return dict(pick=pick, why=why, design=hs)


if __name__ == "__main__":
    {"iv": build_iv, "run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
