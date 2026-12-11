"""R228 study (PREREG.md): the "Pause Candle" video strategy on NIFTY + SENSEX index options, 1 lot, under R218's account
rules, 2 Aug 2021 - 13 Nov 2026; 270 variants in one BH pass; the finalists get the eight tests.

    python3 research/hunt/r228_pause_candle/r228study.py run    # -> results/*.json, results/all_variants.csv.gz

Signal source: the index (r228sig). The option is bought by the strike rule (ATM / 1-ITM, r218study.strike_for); exits
on the premium plus the natural stop (an index level) and a time exit, priced by R220's r220sim through
r220study.price_cands; the account walk is R218's. Statistics are r220study's (summarise, walk_forward, signflip_p) and
research/validation/robust.py. Imported, not copied. Plain-English notes, 11 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r218study as S18  # noqa: E402  (strike_for)
import r220data as DA  # noqa: E402
import r220ind as I  # noqa: E402
import r220sim as SM  # noqa: E402
import r220study as S20  # noqa: E402  (price_cands, summarise, walk_forward, signflip_p, calendar, day_series)
import r228sig as SG  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
UNDS = DA.UNDS
TFS = (3, 5, 15)
REVS = SG.REVS
RUN_AX = ("234", "23", "3")
K_AX = (1.5, 2.0, 3.0, None)
STOP_AX = ("nat", 0.2, 0.3, 0.4)
TGT_AX = (0.3, 0.6, None)
TIME_AX = (60, None)
STRIKE_AX = ("ATM", "ITM1")
BASE = dict(strike="ATM", stop="nat", tgt=None, time=None)
PUB = dict(run="234", k=2.0)
YEARS = S20.YEARS
CAP0, FLOOR = S20.CAP0, S20.FLOOR
N_TWINS, TWIN_SEED = 200, 228
TOP = 10
SENSEX_X = I.SENSEX_X


# ================================================================================================ the grid
def vid(v) -> str:
    k = "none" if v["k"] is None else f"{v['k']:g}"
    st = v["stop"] if v["stop"] == "nat" else f"{int(round(v['stop'] * 100))}"
    tg = "none" if v["tgt"] is None else f"{int(round(v['tgt'] * 100))}"
    tm = "sq" if v["time"] is None else f"{v['time']}"
    return f"tf{v['tf']}|{v['rev']}|run{v['run']}|k{k}|{v['strike']}|stop{st}|tgt{tg}|time{tm}"


def make(tf, rev, run, k, strike, stop, tgt, time, block) -> dict:
    v = dict(tf=tf, rev=rev, run=run, k=k, strike=strike, stop=stop, tgt=tgt, time=time, block=block)
    v["id"] = vid(v)
    v["sid"] = f"tf{tf}"                 # r220study.walk_forward groups by sid: the walk-forward is per timeframe
    v["si"] = 0
    return v


def variants() -> list[dict]:
    """PREREG.md "The variants": 9 cells x (6 entry + 23 exit + 1 strike) = 270."""
    out, seen = [], set()

    def add(v):
        if v["id"] not in seen:
            seen.add(v["id"])
            out.append(v)

    for tf in TFS:
        for rev in REVS:
            for k in K_AX:
                add(make(tf, rev, "234", k, **BASE, block="entry"))
            for run in ("23", "3"):
                add(make(tf, rev, run, 2.0, **BASE, block="entry"))
            for st in STOP_AX:
                for tg in TGT_AX:
                    for tm in TIME_AX:
                        add(make(tf, rev, "234", 2.0, "ATM", st, tg, tm, block="exit"))
            add(make(tf, rev, "234", 2.0, "ITM1", "nat", None, None, block="strike"))
    return out


AXES = (("tf", TFS), ("run", RUN_AX), ("k", K_AX), ("stop", STOP_AX), ("tgt", TGT_AX), ("time", TIME_AX),
        ("strike", STRIKE_AX))


def cell(v) -> tuple:
    """Grid position: the reversal is a category (kept apart on a far axis), every other axis ordinal."""
    return (REVS.index(v["rev"]) * 100,) + tuple(vals.index(v[a]) for a, vals in AXES)


def neighbour_specs(v) -> list[dict]:
    """Every variant one step away on one ordinal axis (in the grid or not)."""
    out = []
    for a, vals in AXES:
        j = vals.index(v[a])
        for s in (-1, 1):
            if 0 <= j + s < len(vals):
                w = {kk: v[kk] for kk in ("tf", "rev", "run", "k", "strike", "stop", "tgt", "time")}
                w[a] = vals[j + s]
                out.append(make(**w, block="neighbour"))
    return out


# ================================================================================================ signals and candidates
@lru_cache(maxsize=None)
def ctx(u: str) -> I.Ctx:
    m = DA.market(u)
    return I.Ctx(m.idx, m.days, m.exp, None, u)


@lru_cache(maxsize=None)
def feats(u: str, tf: int) -> SG.Feats:
    return SG.Feats(ctx(u), tf)


@lru_cache(maxsize=None)
def signals(u: str, tf: int, rev: str, run: str, k) -> dict:
    return SG.scan_feats(feats(u, tf), rev, run, k)


@lru_cache(maxsize=None)
def pack(tf: int, rev: str, run: str, k, strike: str) -> dict:
    """Tradable candidates of one entry setting over both indices: options listed, not the index's expiry day, decided
    by 14:30; the strike; the option row; fill-from row t + 1; the fill row ef (the first traded open in t+1 .. t+3, as
    the simulator finds it); the natural stop's sale row."""
    recs = []
    for uo, u in enumerate(UNDS):
        m = DA.market(u)
        e = signals(u, tf, rev, run, k)
        for i, t, sd, lv, cl, ds in zip(e["i"], e["t"], e["side"], e["level"], e["close"], e["dist"]):
            i, t, sd = int(i), int(t), int(sd)
            if not m.hasopt[i] or m.exp[i] or t > SG.LAST:
                continue
            K = S18.strike_for(m.idx[i, 3, t], sd, m.step, strike)
            if not np.isfinite(K):
                continue
            r = m.row(i, 0 if sd > 0 else 1, K)
            if r < 0:
                continue
            o = m.P[r, 0, t + 1:min(t + 4, SM.SQ_ROW)]
            okf = np.flatnonzero(np.isfinite(o) & (o > 0))
            ef = t + 1 + int(okf[0]) if len(okf) else -1
            recs.append((uo, int(m.days[i]), t, sd, K, r, t + 1, SM.SQ_ROW, float(m.qty[i]), u == "SENSEX", i, float(lv),
                         float(cl), float(ds), ef))
    cols = ["uo", "day", "t", "side", "strike", "rows", "e", "sq", "qty", "bse", "i", "level", "close", "dist", "ef"]
    a = list(zip(*recs)) if recs else [[] for _ in cols]
    c = {kk: np.asarray(vv) for kk, vv in zip(cols, a)}
    for kk in ("uo", "day", "t", "side", "rows", "e", "sq", "i", "ef"):
        c[kk] = np.asarray(c[kk], np.int64)
    for kk in ("strike", "qty", "level", "close", "dist"):
        c[kk] = np.asarray(c[kk], float)
    c["bse"] = np.asarray(c["bse"], bool)
    c["nat"] = np.full(len(c["e"]), -1, np.int64)
    for uo, u in enumerate(UNDS):
        mm = c["uo"] == uo
        if mm.any():
            cx = ctx(u)
            out = np.full(int(mm.sum()), -1, np.int64)
            SG.nat_rows(cx.L, cx.H, c["i"][mm], c["e"][mm], c["side"][mm], c["level"][mm], out)
            c["nat"][mm] = out
    c["paths"], c["P"] = None, None
    return c


def exit_rows(c: dict, stop, tm) -> np.ndarray:
    """The index-level / time sale row of each candidate: the natural stop's (stop 'nat'), the time exit's (fill row +
    60), the earlier of the two; -1 none."""
    n = len(c["e"])
    x = np.full(n, -1, np.int64)
    if stop == "nat":
        x = c["nat"].copy()
    if tm is not None:
        tr = np.where(c["ef"] >= 0, c["ef"] + int(tm), -1)
        x = np.where(x < 0, tr, np.where(tr < 0, x, np.minimum(x, tr)))
    return x


def run_variant(v: dict) -> pd.DataFrame:
    c = dict(pack(v["tf"], v["rev"], v["run"], v["k"], v["strike"]))
    c["xrow"] = exit_rows(c, v["stop"], v["time"])
    sf = -1.0 if v["stop"] == "nat" else float(v["stop"])
    r2 = S20.price_cands(c, sf, v["tgt"], "2x")
    r1 = S20.price_cands(c, sf, v["tgt"], "1x")
    assert (r1["xr"] == r2["xr"]).all()
    take = SM.walk(c["day"], c["t"], c["uo"], r2["ef"], r2["xr"], r2["net"])
    return pd.DataFrame(dict(day=c["day"][take], uo=c["uo"][take], side=c["side"][take], t=c["t"][take],
                             net2=r2["net"][take], net1=r1["net"][take], why=r2["why"][take], real_e=r2["real_e"][take],
                             qty=c["qty"][take], dist=c["dist"][take], i=c["i"][take]))


# ================================================================================================ twins
def twins(v: dict, tr: pd.DataFrame, n=N_TWINS, seed=TWIN_SEED) -> dict:
    """PREREG.md item 4: each real trade replaced by one on the same day and index, a decision minute uniform in the
    timeframe's window, a random side, the same strike rule, premium stop / target / time and square-off; a `nat`
    variant gets an index stop at the real trade's natural distance from the index close at the twin's minute."""
    rng = np.random.default_rng(seed)
    lo, hi = SG.window(v["tf"])
    sf = -1.0 if v["stop"] == "nat" else float(v["stop"])
    sums = []
    for _ in range(n):
        rec = []
        for d, uo, ds in zip(tr.day.values, tr.uo.values, tr.dist.values):
            u = UNDS[int(uo)]
            m = DA.market(u)
            cx = ctx(u)
            i = m.day_index(int(d))
            for _try in range(6):
                t = int(rng.integers(lo, hi + 1))
                sd = 1 if rng.random() < 0.5 else -1
                close = m.idx[i, 3, t]
                K = S18.strike_for(close, sd, m.step, v["strike"])
                if not np.isfinite(K):
                    continue
                r = m.row(i, 0 if sd > 0 else 1, K)
                if r < 0:
                    continue
                o = m.P[r, 0, t + 1:t + 4]
                okf = np.flatnonzero(np.isfinite(o) & (o > 0))
                if not len(okf):
                    continue
                ef = t + 1 + int(okf[0])
                x = -1
                if v["stop"] == "nat":
                    out = np.full(1, -1, np.int64)
                    SG.nat_rows(cx.L, cx.H, np.array([i]), np.array([t + 1]), np.array([sd]),
                                np.array([close - sd * ds]), out)
                    x = int(out[0])
                if v["time"] is not None:
                    tt = ef + int(v["time"])
                    x = tt if x < 0 else min(x, tt)
                rec.append((int(uo), int(d), t, r, float(m.qty[i]), u == "SENSEX", x))
                break
        if not rec:
            sums.append(0.0)
            continue
        uo, d, t, r, q, b, x = zip(*rec)
        c = dict(uo=np.array(uo), day=np.array(d, np.int64), e=np.array(t, np.int64) + 1,
                 sq=np.full(len(t), SM.SQ_ROW, np.int64), xrow=np.array(x, np.int64), qty=np.array(q),
                 bse=np.array(b, bool), rows=np.array(r, np.int64), paths=None, P=None)
        res = S20.price_cands(c, sf, v["tgt"], "2x")
        sums.append(float(np.nansum(res["net"])))
    real = float(tr.net2.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))), trades=int(len(tr)))


# ================================================================================================ look-ahead
def _entries(idx, days, exp, u, tf, rev, run, k):
    cx = I.Ctx(idx, days, exp, None, u)
    with np.errstate(all="ignore"):
        e = SG.scan(cx, tf, rev, run, k)
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist(), np.round(e["level"], 6).tolist()))


def lookahead(per=4, seed=7, span=30) -> dict:
    """PREREG.md item 7 (R220's method): on 30-session slices of real data, every index minute after a random cut (day
    k, row r) is replaced by noise; no entry at or before the cut may change. Every cell x every entry setting."""
    rng = np.random.default_rng(seed)
    settings = [("234", k) for k in K_AX] + [("23", 2.0), ("3", 2.0)]
    checked = changed = 0
    by = {}
    for tf in TFS:
        for rev in REVS:
            bad = 0
            for run, k in settings:
                for _ in range(per):
                    u = UNDS[int(rng.integers(0, 2))]
                    m = DA.market(u)
                    a = int(rng.integers(0, len(m.days) - span))
                    sl = slice(a, a + span)
                    kd = int(rng.integers(5, span))
                    r = int(rng.integers(0, DA.N))
                    idx = np.array(m.idx[sl], float)
                    base = _entries(idx, m.days[sl], m.exp[sl], u, tf, rev, run, k)
                    for _t in range(2):
                        z = np.array(idx, copy=True)
                        g = np.random.default_rng(int(rng.integers(0, 10 ** 9)))
                        mu, sg = np.nanmean(idx[:, 3]), np.nanstd(idx[:, 3]) + 1.0
                        nz = mu + sg * g.normal(size=idx[:, 3].shape)
                        for q in range(4):
                            w = nz + g.normal(size=nz.shape) * 0.1
                            z[kd, q, r + 1:] = w[kd, r + 1:]
                            z[kd + 1:, q] = w[kd + 1:]
                        got = _entries(z, m.days[sl], m.exp[sl], u, tf, rev, run, k)
                        b0 = [x for x in base if (x[0], x[1]) <= (kd, r)]
                        g0 = [x for x in got if (x[0], x[1]) <= (kd, r)]
                        checked += 1
                        if b0 != g0:
                            changed += 1
                            bad += 1
            by[f"tf{tf}|{rev}"] = bad
    return dict(checked=checked, changed=changed, by_cell=by)


# ================================================================================================ index points (context)
def points(tf: int, rev: str) -> dict:
    """PREREG.md "The index-points view": the published entry, every signal on a tradable day, no account rules, no
    costs: index points from the breakout close to the natural stop (if touched; a gap beyond exits at that minute's
    open) or the 15:15 open."""
    out = {}
    for u in UNDS:
        m = DA.market(u)
        cx = ctx(u)
        e = signals(u, tf, rev, PUB["run"], PUB["k"])
        pts, yrs = [], []
        for i, t, sd, lv, cl in zip(e["i"], e["t"], e["side"], e["level"], e["close"]):
            i, t, sd = int(i), int(t), int(sd)
            if not m.hasopt[i] or m.exp[i]:
                continue
            x = np.nan
            for r in range(t + 1, SM.SQ_ROW):
                lo, hi, op = cx.L[i, r], cx.H[i, r], cx.O[i, r]
                if sd > 0 and lo == lo and lo <= lv:
                    x = op if (op == op and op < lv) else lv
                    break
                if sd < 0 and hi == hi and hi >= lv:
                    x = op if (op == op and op > lv) else lv
                    break
            if not np.isfinite(x):
                x = cx.O[i, SM.SQ_ROW]
                if not np.isfinite(x):
                    x = cx.C[i, SM.SQ_ROW - 1]
            if not np.isfinite(x):
                continue
            pts.append(sd * (x - cl))
            yrs.append(date.fromordinal(int(m.days[i])).year)
        p = np.array(pts)
        out[u] = dict(signals=len(p), pts_per_trade=round(float(p.mean()), 2) if len(p) else None,
                      win=round(float((p > 0).mean()), 4) if len(p) else None, total=round(float(p.sum()), 1),
                      median=round(float(np.median(p)), 2) if len(p) else None,
                      by_year={str(y): round(float(p[np.array(yrs) == y].mean()), 2) for y in sorted(set(yrs))})
        if u == "SENSEX" and len(p):
            out[u]["pts_per_trade_nifty_eq"] = round(float(p.mean() / SENSEX_X), 2)
    return out


# ================================================================================================ the run
def rank_key(r):
    return (-r["years_profit"], r["q"], -r["net2"])


def finalist(v, tr, cal, row, rows_by_id, extra_rows, wf) -> dict:
    ds = S20.day_series(tr, cal)
    mc = RB.mc_days(ds, start_capital=CAP0, floor=FLOOR)
    mc1 = RB.mc_days(S20.day_series(tr, cal, "net1"), start_capital=CAP0, floor=FLOOR)
    tw = twins(v, tr)
    nbs = {}
    for w in neighbour_specs(v):
        rr = rows_by_id.get(w["id"]) or extra_rows.get(w["id"])
        nbs[w["id"]] = rr["net2"]
    st = RB.stats(tr.net2.values, [date.fromordinal(int(d)) for d in tr.day]) if len(tr) else {}
    out = dict(row=row, mc=mc, mc_1x=mc1, twins=tw, neighbours=nbs, walk_forward_tf=wf["tf"][v["sid"]],
               pf=st.get("pf"), worst_day=st.get("worst_day"),
               exits={str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))},
               by_side={("CE" if s > 0 else "PE"): round(float(tr.net2[tr.side == s].sum())) for s in (1, -1)})
    return out


def cmd_run():
    RES.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    V = variants()
    assert len(V) == 270, len(V)
    cal = S20.calendar()
    rows, trades = [], {}
    for n, v in enumerate(V):
        tr = run_variant(v)
        trades[v["id"]] = tr
        r = S20.summarise(v, tr, cal)
        r.update({kk: v[kk] for kk in ("tf", "rev", "run", "k", "strike", "stop", "tgt", "time", "block")})
        r["k"] = "none" if v["k"] is None else v["k"]
        r["tgt"] = "none" if v["tgt"] is None else v["tgt"]
        r["time"] = "sq" if v["time"] is None else v["time"]
        rows.append(r)
        if n % 30 == 29:
            print(n + 1, v["id"], r["trades"], round(time.time() - t0), "s", flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = round(float(qq), 4)
    by_id = {r["id"]: r for r in rows}
    Vd = {v["id"]: v for v in V}
    # walk-forward: per timeframe (sid) and over all 270
    wf = dict(tf=S20.walk_forward(V, trades, cal))
    Vall = [dict(v, sid="ALL") for v in V]
    wf["all"] = S20.walk_forward(Vall, trades, cal)["ALL"]
    # finalists: top 10 by the rank plus the best per timeframe
    ranked = sorted(rows, key=rank_key)
    fin_ids = [r["id"] for r in ranked[:TOP]]
    for tf in TFS:
        best = next(r for r in ranked if r["tf"] == tf)
        if best["id"] not in fin_ids:
            fin_ids.append(best["id"])
    # neighbours missing from the grid: priced, and counted in a second BH pass
    extra = {}
    for fid in fin_ids:
        for w in neighbour_specs(Vd[fid]):
            if w["id"] in by_id or w["id"] in extra:
                continue
            tr = run_variant(w)
            rr = S20.summarise(w, tr, cal)
            extra[w["id"]] = rr
    q2 = RB.bh([r["p"] for r in rows] + [r["p"] for r in extra.values()])
    for r, qq in zip(rows, q2[:len(rows)]):
        r["q_all"] = round(float(qq), 4)
    for r, qq in zip(extra.values(), q2[len(rows):]):
        r["q_all"] = round(float(qq), 4)
    look = lookahead()
    fins = []
    for fid in fin_ids:
        v = Vd[fid]
        row = by_id[fid]
        f = finalist(v, trades[fid], cal, row, by_id, extra, wf)
        conds = dict(
            every_year_profit_2x=bool(all(row[f"y_{y}"] > 0 for y in YEARS)),
            costs_1x_2x_positive=bool(row["net1"] > 0 and row["net2"] > 0),
            walk_forward_every_block=bool(f["walk_forward_tf"]["all_blocks_profit"]),
            ruin_under_10pct=bool(f["mc"]["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(row["p"] < 0.05),
            twin_p_lt_005=bool(f["twins"]["p"] < 0.05),
            bh_q_lt_010=bool(row["q_all"] < 0.10),
            neighbours_profit=bool(all(x > 0 for x in f["neighbours"].values())),
            lookahead_clean=bool(look["changed"] == 0),
        )
        f.update(id=fid, rank=[r["id"] for r in ranked].index(fid) + 1, conds=conds, passed=bool(all(conds.values())))
        fins.append(f)
        print("finalist", fid, row["trades"], row["net2"], row["years_profit"], f["twins"]["p"], f["mc"]["p_hit_floor"],
              f["passed"], flush=True)
    pts = {f"tf{tf}|{rev}": points(tf, rev) for tf in TFS for rev in REVS}
    # outputs (no raw market data)
    df = pd.DataFrame(rows).sort_values(["years_profit", "q", "net2"], ascending=[False, True, False])
    with gzip.open(RES / "all_variants.csv.gz", "wt") as fh:
        df.to_csv(fh, index=False)
    sig_counts = {f"tf{tf}|{rev}|run{run}|k{k}": {u: int(len(signals(u, tf, rev, run, k)["i"])) for u in UNDS}
                  for tf in TFS for rev in REVS for run, k in [("234", kk) for kk in K_AX] + [("23", 2.0), ("3", 2.0)]}
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"), variants=len(rows), extra_neighbours=len(extra),
        bh_m_second_pass=len(rows) + len(extra), calendar_days=len(cal),
        profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
        years_profit_hist={str(k): int((df.years_profit == k).sum()) for k in range(7)},
        profitable_by_year={y: int((df[f"y_{y}"] > 0).sum()) for y in YEARS},
        q_lt_010=int((df.q < 0.10).sum()), min_p=float(df.p.min()), min_q=float(df.q.min()),
        ruin_lt_10=int((df.ruin < 0.10).sum()), ruin_lt_10_profitable=int(((df.ruin < 0.10) & (df.net2 > 0)).sum()),
        any_passed=any(f["passed"] for f in fins), passed=[f["id"] for f in fins if f["passed"]],
        best_per_tf={f"tf{tf}": next(r["id"] for r in ranked if r["tf"] == tf) for tf in TFS},
        lookahead=look, signal_counts=sig_counts, seconds=round(time.time() - t0))
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "finalists.json").write_text(json.dumps(dict(rank_rule="years profitable at 2x (desc), BH q (asc), 2x net (desc)",
                                                        finalists=fins, extra_neighbours=extra), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    (RES / "points.json").write_text(json.dumps(pts, indent=1))
    (RES / "lookahead.json").write_text(json.dumps(look, indent=1))
    print(json.dumps({kk: summ[kk] for kk in ("profitable_2x", "years_profit_hist", "q_lt_010", "min_q", "any_passed")}),
          flush=True)


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"run": cmd_run}.get(a, lambda: sys.exit(__doc__))()
