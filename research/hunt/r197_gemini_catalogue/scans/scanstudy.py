"""R197 scans study (PREREG.md): Gemini's suites 5, 6 and 7 re-tested on R29's simulator, Jul 2024 - 13 Nov 2026.

    python3 -I research/hunt/r197_gemini_catalogue/scans/scanstudy.py flow   # flow grids -> ~/.cache/iraalgo/r197_scans
    python3 -I research/hunt/r197_gemini_catalogue/scans/scanstudy.py all    # -> results/r197_scans.json + summary.md

Reuses R196's R29 tables (~/.cache/iraalgo/r196/r29), R29's simulator and charges, R196's bars5 / stats / BH. Signal source:
the index's own bars; the ATM option is bought (suite 7's flow-only arm reads the option chain: labelled, not default).
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scancfg as K  # noqa: E402  (sets the lake / R29 paths first)
import scanrules as SR  # noqa: E402
import r196rules as R  # noqa: E402
import r29data as D29  # noqa: E402
import sim as S29  # noqa: E402

K29 = K.K29
INF = 1e18


# ------------------------------------------------------------------------------------------------ inputs
def load_und(u: str) -> dict:
    M = D29.load_index(u)
    M = M[(M.flag == "ok") & (pd.to_datetime(M.day).dt.date <= K.LAST)]
    d = pd.to_datetime(M.day).dt.date.map(date.toordinal).values.astype(np.int64)
    m = M.minute.values.astype(np.int64)
    o, h, l, c = (M[x].values.astype(float) for x in ("open", "high", "low", "close"))
    starts = np.r_[0, np.flatnonzero(np.diff(d)) + 1]
    ends = np.r_[starts[1:], len(d)]
    days = {int(d[s]): (int(s), int(e)) for s, e in zip(starts, ends)}
    bars = R.bars5(d, m, o, h, l, c)
    bD = bars[0]
    bs = np.r_[0, np.flatnonzero(np.diff(bD)) + 1]
    be = np.r_[bs[1:], len(bD)]
    bdays = {int(bD[s]): (int(s), int(e)) for s, e in zip(bs, be)}
    return dict(u=u, d=d, m=m, o=o, h=h, l=l, c=c, days=days, bars=bars, bdays=bdays, op=D29.load_options(u),
                bse=u in K29.BSE)


_U: dict = {}


def U(u: str) -> dict:
    if u not in _U:
        _U[u] = load_und(u)
    return _U[u]


def in_window(d: int, first: date = date(2024, 7, 1)) -> bool:
    return first.toordinal() <= d <= K.LAST.toordinal()


# ------------------------------------------------------------------------------------------------ pricing
_PRICE: dict = {}


def price_one(c: dict, exit_spec, mult: float = 1.0) -> dict:
    """R29's simulator on one candidate (und, day, t, side, optional held strike). exit_spec: "X1" / "X4" or ("PTS", points,
    square-off row). Net = (exit - entry) x qty - charges x mult (mult also scales the half-spread). Cached."""
    key = (c["und"], c["day"], c["t"], c["side"], c.get("strike"), exit_spec, mult)
    if key in _PRICE:
        return _PRICE[key]
    u = U(c["und"])
    op = u["op"]
    d, t, sd = c["day"], c["t"], c["side"]
    k = c.get("strike")
    if k is None:
        k = S29.strike_for(op, d, t, sd, 0, K29.STEP[c["und"]])
    P = None if k is None else op.path(d, sd, k)
    res = dict(filled=False)
    if P is not None:
        qty = float(K29.lot(c["und"], date.fromordinal(d)))
        sq = S29.sq_row(op, d)
        if isinstance(exit_spec, tuple):
            _, pts, sq_app = exit_spec
            sq = min(sq, sq_app)
            e = t + 1
            if e < sq and np.isfinite(P[0, e]) and P[0, e] > 0:
                tk = S29._ticks(S29._v5(P[4], t, qty)) * mult
                ent = float(S29._r2(P[0, e] * 1.0005) + tk * S29.TICK)
                fr = pts / ent
                a = (fr, INF, 0.0, INF, 0.0, fr, 10 ** 6)
            else:
                a = (0.3, INF, 0.0, INF, 0.0, INF, 60)        # no fill either way
        else:
            a = K.EXITS[exit_spec]
        en, ex, xr, why, _ = S29.simulate(P, t, sq, a[0], a[1], a[2], a[3], a[4], a[5], a[6], qty, mult)
        if np.isfinite(en):
            ch = float(S29.charges(np.array([en]), np.array([ex]), qty, c["und"] in K29.BSE)[0])
            res = dict(filled=True, entry=float(en), exit=float(ex), exit_row=int(xr), reason=int(why), qty=qty,
                       strike=float(k), charges=ch, net=SR.cost_net(en, ex, qty, ch, mult))
    _PRICE[key] = res
    return res


def run_ms(cands: list, exit_spec, mult: float = 1.0, cap: int = K.MAX_PER_INDEX_DAY, cooldown: bool = False) -> list:
    by = {}
    for c in cands:
        by.setdefault(c["und"], []).append(c)
    out = []
    for u, cs in by.items():
        out += SR.lazy_walk(cs, lambda c: price_one(c, exit_spec, mult), cap=cap, cooldown=cooldown)
    return sorted(out, key=lambda z: (z["day"], z["er"], z["und"]))


def pstats(trades: list, periods: dict) -> dict:
    out = {}
    for p, (a, b) in periods.items():
        s = [t for t in trades if a.toordinal() <= t["day"] <= b.toordinal()]
        st = R.stats([t["net"] for t in s], [date.fromordinal(t["day"]).isoformat() for t in s])
        st.pop("net_2x", None)
        out[p] = st
    return out


# ------------------------------------------------------------------------------------------------ suite 5
def bb_cands(n: int, k: float, tf: str = "5m") -> list:
    out = []
    for u in K.UNDS:
        x = U(u)
        if tf == "5m":
            D, B, O, H, L, C = x["bars"]
            _, up, lo = SR.bollinger(C, n, k)
            s = SR.bb_breaks(C, up, lo)
            for i in np.flatnonzero(s):
                d, er = int(D[i]), 5 * (int(B[i]) + 1)
                if in_window(d) and K.FIRST_ENTRY_ROW <= er <= K.LAST_ENTRY_ROW:
                    out.append(dict(und=u, day=d, t=er - 1, er=er, side="C" if s[i] > 0 else "P"))
        else:
            _, up, lo = SR.bollinger(x["c"], n, k)
            s = SR.bb_breaks(x["c"], up, lo)
            for i in np.flatnonzero(s):
                d, er = int(x["d"][i]), int(x["m"][i]) + 1
                if in_window(d) and K.FIRST_ENTRY_ROW <= er <= K.LAST_ENTRY_ROW:
                    out.append(dict(und=u, day=d, t=er - 1, er=er, side="C" if s[i] > 0 else "P"))
    return out


def twins(real: list, n_twins: int, seed: int) -> list:
    """Each twin: every real trade's index and day, a random 5-minute entry bar in the window and a random side (redrawn
    up to 20 times when the option has no fill), X1 at 1x. Returns each twin's net."""
    rng = np.random.default_rng(seed)
    ers = np.arange(K.FIRST_ENTRY_ROW, K.LAST_ENTRY_ROW + 1, 5)
    nets = []
    for _ in range(n_twins):
        tot = 0.0
        for tr in real:
            for _try in range(20):
                er = int(rng.choice(ers))
                sd = "C" if rng.random() < 0.5 else "P"
                r = price_one(dict(und=tr["und"], day=tr["day"], t=er - 1, er=er, side=sd), "X1", 1.0)
                if r.get("filled"):
                    tot += r["net"]
                    break
        nets.append(round(tot, 2))
    return nets


def suite5() -> dict:
    P = K.P56
    base = bb_cands(K.BB_LEN, K.BB_MULT)
    print("s5 candidates", len(base), flush=True)
    res = {"candidates": len(base)}
    # 1 cost stress
    cost = {}
    for k in K.COST_KS:
        tr = run_ms(base, "X1", float(k))
        cost[f"{k}x"] = pstats(tr, P)
        if k == 1:
            base_tr = tr
    res["cost"] = cost
    t1 = cost["2x"]["full"]["net"] > 0 and cost["3x"]["full"]["net"] > 0
    # 2 X1 vs X4
    x4 = run_ms(base, "X4", 1.0)
    res["x4"] = pstats(x4, P)
    res["x1"] = cost["1x"]
    t2 = res["x1"]["full"]["net"] > 0 and res["x4"]["full"]["net"] > 0
    # by index (base, X1)
    res["x1_by_index"] = {u: pstats([t for t in base_tr if t["und"] == u], P) for u in K.UNDS}
    print("s5 cost / exit done", flush=True)
    # 3 surface
    surf = {}
    for n in K.BB_LENS:
        for mu in K.BB_MULTS:
            tr = run_ms(bb_cands(n, mu), "X1", 1.0)
            st = pstats(tr, P)
            surf[f"{n}x{mu:.2f}"] = dict(full=st["full"], design=st["design"], holdout=st["holdout"],
                                         oos_nov=st["oos_nov"])
        print("s5 surface", n, flush=True)
    res["surface"] = surf
    nets = {k: v["full"]["net"] for k, v in surf.items()}
    pos = sum(1 for v in nets.values() if v > 0)
    li, mi = K.BB_LENS.index(K.BB_LEN), K.BB_MULTS.index(K.BB_MULT)
    nb = []
    for a in (-1, 0, 1):
        for b in (-1, 0, 1):
            if (a or b) and 0 <= li + a < 7 and 0 <= mi + b < 7:
                nb.append(nets[f"{K.BB_LENS[li + a]}x{K.BB_MULTS[mi + b]:.2f}"])
    t3 = pos / 49 >= 0.60 and float(np.median(nb)) > 0
    res["surface_check"] = dict(cells_positive=pos, share=round(pos / 49, 3), neighbour_median=float(np.median(nb)))
    # 4 design vs holdout
    t4 = res["x1"]["design"]["net"] > 0 and res["x1"]["holdout"]["net"] > 0
    # 5 twins (on the full window's trades)
    real = [t for t in base_tr if P["full"][0].toordinal() <= t["day"] <= P["full"][1].toordinal()]
    tw = twins(real, K.N_TWINS, K.SEED)
    rn = float(sum(t["net"] for t in real))
    pct = SR.percentile(rn, tw)
    res["twins"] = dict(n_trades=len(real), real_net=round(rn), twins_median=float(np.median(tw)),
                        twins_p5=float(np.percentile(tw, 5)), twins_p95=float(np.percentile(tw, 95)), percentile=pct)
    t5 = pct >= 95.0
    print("s5 twins done", flush=True)
    # secondary: raw 1-minute bars
    res["one_minute_x1"] = pstats(run_ms(bb_cands(K.BB_LEN, K.BB_MULT, "1m"), "X1", 1.0), P)
    res["kill_tests"] = {"1_cost_stress": t1, "2_x1_vs_x4": t2, "3_surface": t3, "4_design_vs_holdout": t4,
                         "5_random_twins": t5, "6_survives_all": bool(t1 and t2 and t3 and t4 and t5)}
    return res


# ------------------------------------------------------------------------------------------------ suite 6
def orb_cands(u: str, n_range: int, held: bool, first_only: bool) -> list:
    x = U(u)
    D, B, O, H, L, C = x["bars"]
    out = []
    for d, (s, e) in x["bdays"].items():
        if not in_window(d):
            continue
        b, hh, ll, cc = B[s:e], H[s:e], L[s:e], C[s:e]
        brk = SR.orb_breaks(b, hh, ll, cc, n_range, K.ORB_LAST_BAR)
        if not brk:
            continue
        k = None
        if held:
            j = np.flatnonzero(b >= 1)
            if not len(j):
                continue
            k = SR.app_strike(float(cc[j[0]]), K.STEP[u])     # the first completed bar at or after 09:20 (closes by 09:25+)
            brk = [(i, sd) for i, sd in brk if b[i] > b[j[0]]]  # an entry only after the strike bar has closed
        for i, side in (brk[:1] if first_only else brk):
            er = 5 * (int(b[i]) + 1)
            c = dict(und=u, day=d, t=er - 1, er=er, side="C" if side > 0 else "P")
            if held:
                c["strike"] = k
            out.append(c)
    return out


def dt_cands(u: str, n: int, kk: float) -> list:
    x = U(u)
    ds = sorted(x["days"])
    hi, lo, cl, op = {}, {}, {}, {}
    for d in ds:
        s, e = x["days"][d]
        hi[d], lo[d], cl[d] = float(np.nanmax(x["h"][s:e])), float(np.nanmin(x["l"][s:e])), float(x["c"][e - 1])
        op[d] = float(x["o"][s]) if x["m"][s] == 0 else float("nan")
    out = []
    for j, d in enumerate(ds):
        if j < n or not in_window(d):
            continue
        prev = ds[j - n:j]
        rg = SR.dt_range([hi[p] for p in prev], [lo[p] for p in prev], [cl[p] for p in prev])
        s, e = x["days"][d]
        for r, side in SR.dt_breaks(x["c"][s:e], x["m"][s:e], op[d], rg, kk, K.DT_FIRST_SIG, K.DT_LAST_SIG):
            out.append(dict(und=u, day=d, t=r, er=r + 1, side="C" if side > 0 else "P"))
    return out


def suite6() -> dict:
    P = K.P56
    res = {}
    # app ORB on BANKNIFTY, and the same on all five
    for name, unds in (("ORB_APP", ("BANKNIFTY",)), ("ORB_APP5", K.UNDS)):
        tr = []
        for u in unds:
            cs = orb_cands(u, 10, held=True, first_only=False)
            tr += SR.lazy_walk(cs, lambda c, u=u: price_one(c, ("PTS", K.ORB_POINTS[u], K.ORB_SQ_ROW), 1.0),
                               cap=K.MAX_PER_INDEX_DAY, cooldown=True)
        res[name] = dict(rule="app ORB: 09:15-10:05 range, 5-min close, 10:05-13:55 bars, held 09:20 strike, +-points, "
                              "15:10, cool-down", **pstats(tr, P))
        print(name, res[name]["full"]["trades"], res[name]["full"]["net"], flush=True)
    for rmin in K.ORB_RANGES:
        nr = rmin // 5                                     # 15 -> 3 bars, 30 -> 6, 50 -> 10 (09:15 .. 10:00 bars)
        for mode in ("F", "R"):
            cs = []
            for u in K.UNDS:
                cs += orb_cands(u, nr, held=False, first_only=(mode == "F"))
            for ex in ("PTS", "X1", "X4"):
                name = f"ORB{rmin}_{ex}_{mode}"
                tr = []
                for u in K.UNDS:
                    spec = ("PTS", K.ORB_POINTS[u], K.ORB_SQ_ROW) if ex == "PTS" else ex
                    tr += SR.lazy_walk([c for c in cs if c["und"] == u], lambda c, s=spec: price_one(c, s, 1.0),
                                       cap=1 if mode == "F" else K.MAX_PER_INDEX_DAY)
                res[name] = pstats(tr, P)
                print(name, res[name]["full"]["trades"], res[name]["full"]["net"], flush=True)
    for n in K.DT_NS:
        for kk in K.DT_KS:
            cs = []
            for u in K.UNDS:
                cs += dt_cands(u, n, kk)
            for ex in ("X1", "X4"):
                name = f"DT_N{n}_k{kk}_{ex}"
                res[name] = pstats(run_ms(cs, ex, 1.0), P)
                print(name, res[name]["full"]["trades"], res[name]["full"]["net"], flush=True)
    res["S10"] = dict(skipped=True, why="no definition of 'own-expiry DTE=0 vs non-expiry DTE>=1' in research/ or TODO.md "
                                        "(S10 there = R65 step trail, h40 rollover, R131 OTE, R139 BOS, TODO manual-trade learning)")
    return res


# ------------------------------------------------------------------------------------------------ suite 7: flow grids
def build_flow():
    K.CACHE.mkdir(parents=True, exist_ok=True)
    for u in K.UNDS:
        frames = []
        for p in sorted(K.LAKE.glob(f"opt_{u}_WEEK_*.parquet")):
            o = D29._read(p, ["ts", "offset", "side", "strike", "close", "volume", "oi"])
            o = o[(o.ts.dt.date >= date(2024, 10, 1)) & (o.ts.dt.date <= K.LAST) & (o.offset.abs() <= K.FLOW_OFFSETS + 2)]
            o["side"] = o.side.astype(str).str[0].str.upper()
            o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
            frames.append(o[["d", "m", "side", "strike", "offset", "close", "volume", "oi"]])
        x = pd.concat(frames, ignore_index=True).drop_duplicates(["d", "m", "side", "strike"])
        x = x.sort_values(["d", "side", "strike", "m"]).reset_index(drop=True)
        same = (x.d.values[1:] == x.d.values[:-1]) & (x.side.values[1:] == x.side.values[:-1]) & \
               (x.strike.values[1:] == x.strike.values[:-1])
        dp = np.r_[np.nan, np.diff(x.close.values.astype(float))]
        doi = np.r_[np.nan, np.diff(x.oi.values.astype(float))]
        valid = np.r_[False, same] & (x.offset.abs().values <= K.FLOW_OFFSETS) & np.isfinite(dp)
        days = np.array(sorted(x.d.unique()), dtype=np.int64)
        di = np.searchsorted(days, x.d.values)
        F = SR.flow_grid(di, x.m.values, x.side.values, dp, doi, x.volume.values, valid, len(days))
        np.savez_compressed(K.CACHE / f"flow_{u}.npz", days=days, F=F.astype(np.float32))
        print("flow", u, len(days), flush=True)


_FLOW: dict = {}


def flow(u: str) -> dict:
    if u not in _FLOW:
        z = np.load(K.CACHE / f"flow_{u}.npz")
        out = {}
        for d, F in zip(z["days"], z["F"]):
            out[int(d)] = SR.flow_score(F.astype(float), K.FLOW_WIN)
        _FLOW[u] = out
    return _FLOW[u]


# ------------------------------------------------------------------------------------------------ suite 7
def trade_lists() -> dict:
    out = {}
    for v in K.R72_VARIANTS:
        df = pd.read_parquet(K.R196_CACHE / f"r72_trades_{v}.parquet")
        er = df.time.map(lambda s: int(s[:2]) * 60 + int(s[3:]) - 555)
        out[f"R72_{v}"] = [dict(und=u, day=pd.Timestamp(d).date().toordinal(), er=int(e), t=int(e) - 1, side=s, net=float(n))
                           for u, d, e, s, n in zip(df["index"], df.day, er, df.side, df.net)]
    for v in K.LIQ_VARIANTS:
        df = pd.read_parquet(K.R196_CACHE / f"liq_trades_{v}.parquet")
        er = df.entry_time.map(lambda s: int(s[:2]) * 60 + int(s[3:]) - 555)
        out[f"LIQ_{v}"] = [dict(und=u, day=pd.Timestamp(d).date().toordinal(), er=int(e), t=int(e) - 1,
                                side="C" if int(s) > 0 else "P", net=float(n))
                           for u, d, e, s, n in zip(df.und, df.day, er, df.side, df.net)]
    out["PR19_FK"] = sorted(out["R72_F1"] + out["LIQ_FK"], key=lambda z: (z["day"], z["er"]))
    return out


def regimes() -> dict:
    """EOD and 11:00 so-far measures per (und, day), thresholds from the design part (Nov 2024 - Dec 2025)."""
    a, b = K.P7["design"]
    eod, sofar11 = {}, {}
    for u in K.UNDS:
        x = U(u)
        for d, (s, e) in x["days"].items():
            args = (x["m"][s:e], x["o"][s:e], x["h"][s:e], x["l"][s:e], x["c"][s:e])
            eod[(u, d)] = SR.path_measures(*args)
            if a.toordinal() <= d <= b.toordinal():
                sofar11[(u, d)] = SR.path_measures(*args, upto=K.SO_FAR_ROW)
    des = [v for (u, d), v in eod.items() if a.toordinal() <= d <= b.toordinal()]
    thr = SR.thresholds(*zip(*des))
    thr11 = SR.thresholds(*zip(*sofar11.values()))
    return dict(eod=eod, thr=thr, thr11=thr11)


def so_far(u: str, d: int, t: int):
    x = U(u)
    se = x["days"].get(d)
    if se is None:
        return float("nan"), float("nan"), float("nan")
    s, e = se
    return SR.path_measures(x["m"][s:e], x["o"][s:e], x["h"][s:e], x["l"][s:e], x["c"][s:e], upto=t)


def flow_at(u: str, d: int, t: int):
    g = flow(u).get(d)
    if g is None or not (0 <= t < SR.N):
        return float("nan"), float("nan")
    return float(g[0][t]), float(g[1][t])


def flow_agreement(tr: list) -> dict:
    """Diagnostic, no P&L: of the trades in Nov 2024 - 13 Nov 2026, how many have no flow score at their signal minute,
    and the share whose score agrees with the side (tick-rule flow restates the price move, so agreement is high)."""
    a, b = K.P7["full"][0].toordinal(), K.LAST.toordinal()
    w = [t for t in tr if a <= t["day"] <= b]
    f = [t for t in w if np.isfinite(t["flow"])]
    ag = [t for t in f if (t["flow"] > 0 if t["side"] == "C" else t["flow"] < 0)]
    return dict(in_window=len(w), no_flow=len(w) - len(f), agree_share=round(len(ag) / len(f), 4) if f else None)


def suite7() -> dict:
    P = K.P7
    rg = regimes()
    lists = trade_lists()
    res = {"thresholds_eod": rg["thr"], "thresholds_so_far_1100": rg["thr11"], "arms": {}, "flow_filter": {}}
    labels_all = ("trending", "mixed", "sideways", "unknown")
    day_counts = {}
    for (u, d), v in rg["eod"].items():
        if P["full"][0].toordinal() <= d <= P["full"][1].toordinal():
            lb = SR.label(*v, rg["thr"])
            day_counts[lb] = day_counts.get(lb, 0) + 1
    res["index_day_counts_eod"] = day_counts
    for name, tr in lists.items():
        for t in tr:                       # labels and flow are read at the signal minute (entry row - 1)
            t["eod"] = SR.label(*rg["eod"].get((t["und"], t["day"]), (np.nan,) * 3), rg["thr"])
            t["sofar"] = SR.label(*so_far(t["und"], t["day"], t["t"]), rg["thr11"])
            t["flow"], t["oi"] = flow_at(t["und"], t["day"], t["t"])
        arm = {"all": pstats(tr, P)}
        for kind in ("eod", "sofar"):
            arm[kind] = {lb: pstats([t for t in tr if t[kind] == lb], {"full": P["full"], "oos_nov": P["oos_nov"]})
                         for lb in labels_all}
        res["arms"][name] = arm
        agree = [t for t in tr if np.isfinite(t["flow"]) and ((t["flow"] > 0) if t["side"] == "C" else (t["flow"] < 0))]
        res["flow_filter"][name] = dict(kept=pstats(agree, P), unfiltered=arm["all"], **flow_agreement(tr))
        print("s7", name, arm["all"]["full"]["trades"], arm["all"]["full"]["net"], flush=True)
    fo = {}
    for th in K.FLOW_THETAS:
        cs = []
        for u in K.UNDS:
            for d, (sc, oi) in flow(u).items():
                if not (P["full"][0].toordinal() <= d <= K.LAST.toordinal()):
                    continue
                for t in range(K.FLOW_FIRST_SIG, K.FLOW_LAST_SIG + 1):
                    s = SR.flow_side(sc[t], oi[t], th)
                    if s:
                        cs.append(dict(und=u, day=d, t=t, er=t + 1, side="C" if s > 0 else "P"))
        tr = run_ms(cs, "X1", 1.0)
        st = pstats(tr, P)
        st["screen_full"] = SR.screen(st["full"])
        st["stands_in"] = bool(st["screen_full"]["all"] and st["design"]["net"] > 0 and st["holdout"]["net"] > 0)
        fo[f"FLOW_t{th:.2f}"] = st
        print("flow", th, st["full"]["trades"], st["full"]["net"], flush=True)
    res["flow_only"] = fo
    return res


# ------------------------------------------------------------------------------------------------ run
def bump_holdout_reads() -> int:
    K.RESULTS.mkdir(exist_ok=True)
    n = int(K.HOLDOUT_FLAG.read_text().strip() or 0) if K.HOLDOUT_FLAG.exists() else 0
    K.HOLDOUT_FLAG.write_text(f"{n + 1}\n")
    return n + 1


def run_all() -> dict:
    reads = bump_holdout_reads()
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), holdout_reads=reads,
                         periods_56={k: [str(a), str(b)] for k, (a, b) in K.P56.items()},
                         periods_7={k: [str(a), str(b)] for k, (a, b) in K.P7.items()})}
    out["suite5"] = suite5()
    out["suite6"] = suite6()
    out["suite7"] = suite7()
    # screen + BH across every variant tried (one family)
    tests = {}
    s5 = out["suite5"]
    tests["S5_BB25x2.25_X4"] = s5["x4"]
    tests["S5_BB25x2.25_1m_X1"] = s5["one_minute_x1"]
    for k, v in s5["surface"].items():
        tests[f"S5_BB{k}_X1"] = v
    for k, v in out["suite6"].items():
        if k != "S10":
            tests[f"S6_{k}"] = v
    for k, v in out["suite7"]["flow_only"].items():
        tests[f"S7_{k}"] = v
    for k, v in out["suite7"]["flow_filter"].items():
        tests[f"S7_filter_{k}"] = v["kept"]
    pv = {k: SR.p_one_sided(v["full"]["day_t"], v["full"]["days"]) for k, v in tests.items()}
    q = R.bh(pv)
    tab = {}
    for k, v in tests.items():
        sc = SR.screen(v["full"])
        tab[k] = dict(trades=v["full"]["trades"], net=v["full"]["net"], pf=v["full"]["pf"], day_t=v["full"]["day_t"],
                      max_dd=v["full"]["max_dd"], design_net=v["design"]["net"], holdout_net=v["holdout"]["net"],
                      oos_nov_net=v["oos_nov"]["net"], oos_nov_trades=v["oos_nov"]["trades"], screen=sc,
                      p=None if pv[k] is None else round(pv[k], 5), bh_q=q[k],
                      passes=bool(sc["all"] and v["design"]["net"] > 0 and v["holdout"]["net"] > 0
                                  and q[k] is not None and q[k] <= K.BH_Q))
    out["screen_bh"] = dict(m=len(tests), table=tab)
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_scans.json").write_text(json.dumps(out, indent=1, default=str))
    return out


def refresh_flow_agreement():
    """Adds the no-P&L flow-agreement diagnostic to an existing results file (amendment 1): no holdout P&L is read."""
    J = json.loads((K.RESULTS / "r197_scans.json").read_text())
    for name, tr in trade_lists().items():
        for t in tr:
            t["flow"], t["oi"] = flow_at(t["und"], t["day"], t["t"])
        J["suite7"]["flow_filter"][name].update(flow_agreement(tr))
    (K.RESULTS / "r197_scans.json").write_text(json.dumps(J, indent=1, default=str))


if __name__ == "__main__":
    {"flow": build_flow, "all": run_all, "agree": refresh_flow_agreement}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()

