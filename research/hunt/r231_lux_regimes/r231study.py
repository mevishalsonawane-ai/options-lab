"""R231 study (PREREG.md): when do the LuxAlgo items win or lose, and does a 2-condition filter learned on earlier data
make them strategies on later data?

    python3 research/hunt/r231_lux_regimes/r231study.py table     # R229 trades + conditions -> ~/.cache/iraalgo/r231
    python3 research/hunt/r231_lux_regimes/r231study.py all       # pattern, filters, post-hoc, re-walk, top 10 -> results/

Pricing, walking and scoring are R220's (r220study) on R229's items; the conditions are r231ctx's. Signal source: the
index. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import types
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (str(HERE), str(HUNT / "r229_luxalgo"), str(HUNT / "r220_online_backtest"), str(HUNT / "r218_small_account"),
          str(HUNT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220study as ST  # noqa: E402
import r229sig as SG  # noqa: E402
import r231ctx as X  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CACHE = Path("~/.cache/iraalgo/r231").expanduser()
R229 = HUNT / "r229_luxalgo"
UNDS = ("NIFTY", "SENSEX")
EXIT = "stop30|tgtnone"
STOP, TGT = 0.3, None
D = date.fromisoformat
SPLITS = {
    "S1": dict(design=(D("2021-08-02"), D("2024-12-31")), test=(D("2025-01-01"), D("2026-11-13")),
               dper=[(D(f"{y}-01-01"), D(f"{y}-12-31")) for y in (2021, 2022, 2023, 2024)],
               tper=[(D("2025-01-01"), D("2025-12-31")), (D("2026-01-01"), D("2026-11-13"))]),
    "S2": dict(design=(D("2024-11-21"), D("2025-12-31")), test=(D("2026-01-01"), D("2026-11-13")),
               dper=[(D("2024-11-21"), D("2025-06-30")), (D("2025-07-01"), D("2025-12-31"))],
               tper=[(D("2026-01-01"), D("2026-06-30")), (D("2026-07-01"), D("2026-11-13"))]),
}
OPS = (("<=", 0.4), ("<=", 0.6), (">=", 0.4), (">=", 0.6))
MIN_KEEP = 0.25
CAP0, FLOOR = 50_000.0, 25_000.0


def _ord(d):
    return d.toordinal()


# ================================================================================================ the trade table
def cmd_table():
    import r229data as DD
    CACHE.mkdir(parents=True, exist_ok=True)
    t = pd.read_pickle(Path("~/.cache/iraalgo/r229/trades.pkl").expanduser())
    keys = [k for k in t if k.endswith(EXIT)]
    dcs = {u: X.DayCtx(DD.index_ctx(u)) for u in UNDS}
    days = {u: DD.index_ctx(u).days for u in UNDS}
    parts = []
    for k in keys:
        df = t[k]
        if not len(df):
            continue
        df = df.copy()
        df["item"] = k.split("|")[0]
        for uo, u in enumerate(UNDS):
            m = df.uo.values == uo
            if not m.any():
                continue
            i = np.searchsorted(days[u], df.day.values[m])
            assert (days[u][i] == df.day.values[m]).all()
            c = X.conditions(dcs[u], i, df.t.values[m], df.side.values[m])
            for name, v in c.items():
                if name not in df:
                    df[name] = np.nan
                df.loc[m, name] = v
        parts.append(df)
    a = pd.concat(parts, ignore_index=True)
    a["ret"] = a.net2 / (a.real_e * a.qty)
    a["win"] = a.net2 > 0
    a["year"] = [date.fromordinal(int(d)).year for d in a.day]
    a.to_parquet(CACHE / "trades_ctx.parquet", index=False)
    print(len(a), "trades", a.item.nunique(), "items", flush=True)


def table() -> pd.DataFrame:
    return pd.read_parquet(CACHE / "trades_ctx.parquet")


def _win(a, lo, hi):
    return (a.day >= _ord(lo)) & (a.day <= _ord(hi))


def _agg(g):
    return dict(n=int(len(g)), win=round(float(g.win.mean()), 4) if len(g) else None,
                ret=round(float(g.ret.mean()), 4) if len(g) else None, net=round(float(g.net2.sum())),
                net_per_trade=round(float(g.net2.mean()), 1) if len(g) else None)


# ================================================================================================ 1. the pattern
def pattern(a: pd.DataFrame) -> dict:
    """Per condition, quintile buckets (thresholds from S1's design trades): trades, win %, mean return, rupee net, per
    year; plus the categorical conditions."""
    d = a[_win(a, *SPLITS["S1"]["design"])]
    out = dict(all_years={str(y): _agg(g) for y, g in a.groupby("year")}, numeric={}, categorical={})
    for f in X.NUMERIC:
        qs = np.nanquantile(d[f], [0.2, 0.4, 0.6, 0.8])
        b = np.digitize(a[f], qs)
        b[~np.isfinite(a[f].values)] = -1
        rows = {}
        for k in range(-1, 5):
            g = a[b == k]
            if not len(g):
                continue
            rows[str(k)] = dict(_agg(g), lo=None if k <= 0 else float(qs[k - 1]), hi=None if k in (-1, 4) else float(qs[k]),
                                years={str(y): _agg(gy) for y, gy in g.groupby("year")})
        out["numeric"][f] = dict(thresholds=[float(x) for x in qs], buckets=rows)
    for f, lab in (("side", {1: "CE", -1: "PE"}), ("uo", {0: "NIFTY", 1: "SENSEX"}), ("dow", None)):
        out["categorical"][f] = {str(lab[k] if lab else int(k)): dict(_agg(g), years={str(y): _agg(gy) for y, gy in g.groupby("year")})
                                 for k, g in a.groupby(f)}
    return out


# ================================================================================================ 2. the filter
def _period_uplift(d, m, pers, base=None):
    """Per period: the mean return of the kept trades minus that of the trades before this rule (base; all at first)."""
    base = np.ones(len(d), bool) if base is None else base
    ups = []
    for lo, hi in pers:
        w = _win(d, lo, hi).values & base
        if not (w & m).any():
            return -np.inf, []
        u = float(d.ret[w & m].mean() - d.ret[w].mean())
        ups.append(u)
    return min(ups), ups


def learn(a: pd.DataFrame, split: str) -> dict:
    S = SPLITS[split]
    d = a[_win(a, *S["design"])].reset_index(drop=True)
    cand = []
    for f in X.NUMERIC:
        for op, q in OPS:
            thr = float(np.nanquantile(d[f], q))
            cand.append((f, op, thr, q))
    chosen, m_cur, log = [], np.ones(len(d), bool), []
    for step in range(2):
        best = None
        for f, op, thr, q in cand:
            if any(c[0] == f for c in chosen):
                continue
            m = m_cur & X.keep_mask({f: d[f].values}, [(f, op, thr)])
            if m.mean() < MIN_KEEP:
                continue
            mn, ups = _period_uplift(d, m, S["dper"], m_cur)
            if mn <= 0:
                continue
            score = float(d.ret[m].mean())
            if best is None or score > best[0]:
                best = (score, (f, op, thr, q), m, ups)
        base = float(d.ret[m_cur].mean())
        if best is None or best[0] <= base:
            break
        chosen.append(best[1])
        m_cur = best[2]
        log.append(dict(rule=f"{best[1][0]} {best[1][1]} {best[1][2]:.6g} (q{int(best[1][3] * 100)})", design_ret=round(best[0], 4),
                        before=round(base, 4), keep=round(float(m_cur.mean()), 3), period_uplift=[round(u, 4) for u in best[3]]))
    return dict(split=split, rules=[(f, op, thr) for f, op, thr, q in chosen], log=log,
                design=dict(all=_agg(d), kept=_agg(d[m_cur])))


def posthoc(a, split, rules) -> dict:
    S = SPLITS[split]
    t = a[_win(a, *S["test"])].reset_index(drop=True)
    m = X.keep_mask({f: t[f].values for f in X.NUMERIC}, rules) if rules else np.ones(len(t), bool)
    per_item = t.assign(k=m).groupby("item").apply(lambda g: pd.Series(dict(all=g.net2.sum(), kept=g.net2[g.k].sum())),
                                                   include_groups=False)
    return dict(all=_agg(t), kept=_agg(t[m]), dropped=_agg(t[~m]),
                periods={f"{lo}..{hi}": dict(all=_agg(t[_win(t, lo, hi)]), kept=_agg(t[_win(t, lo, hi) & m])) for lo, hi in S["tper"]},
                items_profitable=dict(all=int((per_item["all"] > 0).sum()), kept=int((per_item["kept"] > 0).sum()),
                                      of=int(len(per_item))))


# ================================================================================================ 3. the re-walk
_EV: dict = {}
_DC: dict = {}


def _catalog():
    return {r["id"]: r for r in json.loads((R229 / "catalog.json").read_text())["items"] if r.get("priced")}


def filtered(lid, split, rules):
    """R229's entries for the item, filtered by the rules and restricted to the split's test window."""
    key = (lid, split)
    if key not in _EV:
        cat = _catalog()
        lo, hi = SPLITS[split]["test"]
        out = {}
        for u in UNDS:
            cx = ST.ctx(u)
            if u not in _DC:
                _DC[u] = X.DayCtx(cx)
            with np.errstate(all="ignore"):
                e = SG.STRATS[lid](cx, cat[lid]["params"])
            dd = cx.days[e["i"]]
            m = (dd >= _ord(lo)) & (dd <= _ord(hi))
            if rules and len(e):
                c = X.conditions(_DC[u], e["i"], e["t"], e["side"])
                m &= X.keep_mask(c, rules)
            out[u] = e.take(m)
        _EV[key] = out
    return _EV[key]


def _install(filters):
    SG.load_all()

    def signals(sid, si):
        lid, split = sid.split("@")
        return filtered(lid, split, filters[split])
    ST.signals = signals
    ST.SG = types.SimpleNamespace(STRATS=SG.STRATS, NOT_TESTABLE=())
    ST.EXPIRY_FAM, ST.LATE_FAM = (), ()


def window_stats(tr, cal, S, mc_n=1000) -> dict:
    r = dict(trades=int(len(tr)))
    if not len(tr):
        return dict(r, win=None, net2=0, net1=0, periods=[0 for _ in S["tper"]], periods_profit=0, ruin=1.0, p=1.0)
    st = RB.stats(tr.net2.values, [date.fromordinal(int(d)) for d in tr.day])
    w, l = tr.net2[tr.net2 > 0], tr.net2[tr.net2 <= 0]
    per = [round(float(tr.net2[(tr.day >= _ord(lo)) & (tr.day <= _ord(hi))].sum())) for lo, hi in S["tper"]]
    ds = ST.day_series(tr, cal)
    p = ST.signflip_p(ds)
    if p < 0.002:
        p = ST.signflip_p(ds, n=200_000)
    return dict(r, win=round(float((tr.net2 > 0).mean()), 4), net2=round(float(tr.net2.sum())), net1=round(float(tr.net1.sum())),
                avg_win=round(float(w.mean())) if len(w) else 0, avg_loss=round(float(l.mean())) if len(l) else 0,
                worst_trade=round(float(tr.net2.min())), worst_month=st["worst_month"], max_dd=st["max_dd"], periods=per,
                periods_profit=int(sum(x > 0 for x in per)), ruin=RB.mc_days(ds, n=mc_n, start_capital=CAP0, floor=FLOOR)["p_hit_floor"],
                p=p)


def rewalk(filters) -> tuple:
    _install(filters)
    cal_all = ST.calendar()
    rows, trades = [], {}
    t0 = time.time()
    for split in SPLITS:
        S = SPLITS[split]
        cal = [d for d in cal_all if _ord(S["test"][0]) <= d <= _ord(S["test"][1])]
        for n, lid in enumerate(sorted(_catalog())):
            sid = f"{lid}@{split}"
            c = ST.pack(sid, 0)
            tr = ST.run_variant(c, STOP, TGT)
            trades[sid] = tr
            rows.append(dict(id=sid, item=lid, split=split, **window_stats(tr, cal, S)))
            if n % 50 == 0:
                print(split, n, lid, rows[-1]["trades"], rows[-1]["net2"], round(time.time() - t0), flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    return rows, trades


def cond_lookahead(n=6, span=30, seed=231) -> dict:
    """The conditions on real 30-session slices: everything after a random cut (index minutes, VIX) replaced by noise;
    no condition at an entry at or before the cut may change."""
    import r220data as DA
    import r220ind as I
    rng = np.random.default_rng(seed)
    checked = changed = 0
    for _ in range(n):
        u = UNDS[int(rng.integers(0, 2))]
        m = DA.market(u)
        cx = ST.ctx(u)
        a = int(rng.integers(25, len(m.days) - span))
        sl = slice(a - 25, a + span)          # 25 sessions of history for the 20-day mean
        k, r = int(rng.integers(30, 25 + span)), int(rng.integers(20, 330))
        idx = np.array(m.idx[sl], float)
        ex = {kk: np.array(v[sl], float) for kk, v in cx.x.items()}
        z, ez = idx.copy(), {kk: v.copy() for kk, v in ex.items()}
        nz = np.random.default_rng(int(rng.integers(0, 10 ** 9)))
        noise = np.nanmean(idx[:, 3]) + (np.nanstd(idx[:, 3]) + 1) * nz.normal(size=idx[:, 3].shape)
        for qq in range(4):
            z[k, qq, r + 1:] = noise[k, r + 1:]
            z[k + 1:, qq] = noise[k + 1:]
        for v in ez.values():
            vn = np.nanmean(v) + (np.nanstd(v) + 1) * nz.normal(size=v.shape)
            if v.ndim == 2:
                v[k, r + 1:] = vn[k, r + 1:]
            v[k + 1:] = vn[k + 1:]
        c0 = X.DayCtx(I.Ctx(idx, m.days[sl], m.exp[sl], ex, u, None))
        c1 = X.DayCtx(I.Ctx(z, m.days[sl], m.exp[sl], ez, u, None))
        ii, tt = np.meshgrid(np.arange(k + 1), np.arange(375), indexing="ij")
        keep = (ii < k) | (tt <= r)
        ii, tt = ii[keep], tt[keep]
        for sd in (1, -1):
            A = X.conditions(c0, ii, tt, np.full(len(ii), sd))
            B = X.conditions(c1, ii, tt, np.full(len(ii), sd))
            for f in X.NUMERIC:
                checked += 1
                changed += not np.allclose(A[f], B[f], equal_nan=True)
    return dict(checked=checked, changed=changed)


def top10(rows, trades, filters) -> list:
    cal_all = ST.calendar()
    by = {r["id"]: r for r in rows}
    top = sorted(rows, key=lambda r: (-r["periods_profit"], r["q"], -r["net2"]))[:10]
    look = cond_lookahead()
    out = []
    for k, r in enumerate(top):
        S = SPLITS[r["split"]]
        cal = [d for d in cal_all if _ord(S["test"][0]) <= d <= _ord(S["test"][1])]
        tr = trades[r["id"]]
        ds = ST.day_series(tr, cal)
        mc = RB.mc_days(ds, start_capital=CAP0, floor=FLOOR)
        v = dict(sid=r["id"], si=0, stop=STOP, tgt=TGT, id=r["id"])
        tw = ST.twins(v, tr)
        c = ST.pack(r["id"], 0)
        nb = {}
        for st, tg in ((0.2, None), (0.4, None), (0.3, 0.6)):
            t2 = ST.run_variant(c, st, tg)
            nb[f"stop{int(st * 100)}|tgt{'none' if tg is None else int(tg * 100)}"] = round(float(t2.net2.sum()))
        conds = dict(every_test_period_profit_2x=r["periods_profit"] == len(S["tper"]),
                     costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
                     ruin_under_10pct=bool(mc["p_hit_floor"] < 0.10), signflip_p_lt_005=bool(r["p"] < 0.05),
                     twin_p_lt_005=bool(tw["p"] < 0.05), bh_q_lt_010=bool(r["q"] < 0.10),
                     neighbours_profit=bool(all(x > 0 for x in nb.values())),
                     lookahead_clean=bool(look["changed"] == 0), walk_forward_filter_frozen=True)
        out.append(dict(rank=k + 1, **r, mc=mc, twins=tw, neighbours=nb, conds=conds, passed=bool(all(conds.values())),
                        rules=filters[r["split"]], title=_catalog()[r["item"]]["title"]))
        print("top", k + 1, r["id"], r["periods"], r["net2"], r["win"], r["q"], tw["p"], mc["p_hit_floor"],
              [a for a, b in conds.items() if not b], flush=True)
    return out, look


def baseline(a) -> dict:
    """The same items unfiltered over each test window (R229's walked trades at the same exit; for comparison)."""
    out = {}
    for split, S in SPLITS.items():
        t = a[_win(a, *S["test"])]
        g = t.groupby("item").net2.sum()
        out[split] = dict(pooled=_agg(t), items_profitable=int((g > 0).sum()), of=int(a.item.nunique()))
    return out


def cmd_all():
    RES.mkdir(parents=True, exist_ok=True)
    a = table()
    pat = pattern(a)
    (RES / "pattern.json").write_text(json.dumps(pat, indent=1, default=str))
    filters, fl = {}, {}
    for s in SPLITS:
        L = learn(a, s)
        filters[s] = L["rules"]
        fl[s] = dict(L, posthoc=posthoc(a, s, L["rules"]))
        print(s, json.dumps(fl[s]["log"]), json.dumps(fl[s]["posthoc"]["all"]), json.dumps(fl[s]["posthoc"]["kept"]), flush=True)
    (RES / "filters.json").write_text(json.dumps(fl, indent=1, default=str))
    rows, trades = rewalk(filters)
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: f"{w[0]}:{w[1]}" if isinstance(w, (list, tuple)) else "")
    df["title"] = df.item.map({k: v["title"] for k, v in _catalog().items()})
    with gzip.open(RES / "items_filtered.csv.gz", "wt") as f:
        df.to_csv(f, index=False)
    top, look = top10(rows, trades, filters)
    base = baseline(a)
    summ = dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), trades=int(len(a)), items=int(a.item.nunique()),
                filters={s: fl[s]["log"] for s in SPLITS}, baseline=base,
                rewalk={s: dict(items_profitable=int(((df.split == s) & (df.net2 > 0)).sum()),
                                every_period=int(((df.split == s) & (df.periods_profit == len(SPLITS[s]["tper"]))).sum()),
                                win_ge_55=int(((df.split == s) & (df.win >= 0.55) & (df.net2 > 0)).sum()),
                                ruin_lt_010_profitable=int(((df.split == s) & (df.ruin < 0.10) & (df.net2 > 0)).sum()))
                        for s in SPLITS},
                bh_m=len(rows), q_lt_010=int((df.q < 0.10).sum()), min_q=float(df.q.min()), min_p=float(df.p.min()),
                any_passed=any(t["passed"] for t in top), passed=[t["id"] for t in top if t["passed"]], lookahead=look)
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "top10.json").write_text(json.dumps(dict(top=top), indent=1, default=str))
    print(json.dumps(summ, indent=1, default=str))


def cmd_costs():
    """Descriptive, after the run: how much of the average loss is slippage. 1x - 2x net = one unit of R186's extra
    slippage, so net2 + 2 x (net1 - net2) is the trade with no slippage (charges only). Also each item's 2026 result
    with and without the S2 filter (post hoc, R229's walked trades) to see whether the filter made the 2026 profit."""
    a = table()
    slip = a.net1 - a.net2
    z = a.net2 + 2 * slip
    out = dict(trades=int(len(a)), avg_premium_paid=round(float((a.real_e * a.qty).mean())),
               net2_per_trade=round(float(a.net2.mean()), 1), net1_per_trade=round(float(a.net1.mean()), 1),
               no_slippage_per_trade=round(float(z.mean()), 1), win2=round(float((a.net2 > 0).mean()), 4),
               win_no_slippage=round(float((z > 0).mean()), 4),
               by_year={str(y): dict(net2=round(float(g.net2.mean()), 1), no_slip=round(float((g.net2 + 2 * (g.net1 - g.net2)).mean()), 1),
                                     premium=round(float((g.real_e * g.qty).mean()))) for y, g in a.groupby("year")},
               note="Zerodha charges on one NIFTY / SENSEX ATM lot round trip at this premium are roughly Rs 55 - 60 "
                    "(Rs 40 brokerage, STT, exchange fees, GST, stamp); so before all costs the average signal is about "
                    "-Rs 30 a trade, close to break-even")
    (RES / "costs_posthoc.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"table": cmd_table, "all": cmd_all, "costs": cmd_costs}.get(a, lambda: sys.exit(__doc__))()
