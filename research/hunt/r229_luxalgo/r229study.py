"""R229 study (PREREG.md): every testable LuxAlgo Library item at its page defaults x 9 premium exits, on NIFTY + SENSEX
index options, 1 lot, under R218's account rules, 2 Aug 2021 - 13 Nov 2026; one BH pass; the top 10 by the
pre-registered rank get the eight standard tests, their parameter neighbours (priced then, counted in a second BH pass).

    python3 research/hunt/r229_luxalgo/r229study.py parity    # R220's top variant re-priced on the rebuilt stores
    python3 research/hunt/r229_luxalgo/r229study.py signals   # entry counts per item (index only, no option price)
    python3 research/hunt/r229_luxalgo/r229study.py run       # -> results/*.json, all_variants.csv.gz

Everything that prices, walks and scores is R220's code (r220study: pack, run_variant, summarise, walk_forward, twins,
_entries_on), imported, with R229's registry in place of R220's. Signal source: the index; the option is bought ATM.
Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import types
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
import r220data as DA  # noqa: E402
import r220study as ST  # noqa: E402
import r229sig as SG  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CAT = HERE / "catalog.json"
CACHE = DA.C / "r229"
UNDS = DA.UNDS
STOPS, TGTS, YEARS = ST.STOPS, ST.TGTS, ST.YEARS
CAP0, FLOOR = ST.CAP0, ST.FLOOR
MAX_VARIANTS = 3000
TOP = 10


# ================================================================================================ the grid
@lru_cache(maxsize=None)
def catalog() -> dict:
    return json.loads(CAT.read_text())


def items() -> list:
    """The tested items: testable yes / proxy, not merged into another row, in id order."""
    return sorted((s for s in catalog()["items"] if s.get("testable") in ("yes", "proxy") and not s.get("merged_into")
                   and s.get("priced", True)), key=lambda s: s["id"])


def item(lid: str) -> dict:
    return next(s for s in catalog()["items"] if s["id"] == lid)


SETS: dict = {}          # (lid, si) -> p ; si 0 = the defaults, si >= 1 = one-step parameter neighbours


def base_setting(s: dict) -> dict:
    return dict(s["params"])


def param_neighbours(s: dict) -> list:
    """One step on one parameter axis of the item's grid (values ordered, the default inside): (axis, step, p)."""
    out = []
    p0 = base_setting(s)
    for k, vals in (s.get("grid") or {}).items():
        if k not in p0 or p0[k] not in vals:
            continue
        j = vals.index(p0[k])
        for d in (-1, 1):
            if 0 <= j + d < len(vals):
                p = dict(p0)
                p[k] = vals[j + d]
                out.append((k, d, p))
    return out


def ptxt(p: dict) -> str:
    return ST.ptxt(p)


def _variant(sid, si, p, st, tg, pcell, kind):
    v = dict(sid=sid, si=si, p=p, stop=st, tgt=tg, cell=pcell + (STOPS.index(st), TGTS.index(tg)), kind=kind)
    v["id"] = f"{sid}|{ptxt(p)}|stop{int(st * 100)}|tgt{'none' if tg is None else int(tg * 100)}"
    return v


def variants() -> list:
    """Base variants: each item's defaults x 3 stops x 3 targets."""
    out = []
    for s in items():
        p = base_setting(s)
        SETS[(s["id"], 0)] = p
        axes = list((s.get("grid") or {}).keys())
        pcell = tuple((s["grid"][k].index(p[k]) if k in p and p[k] in s["grid"][k] else 0) for k in axes)
        for st in STOPS:
            for tg in TGTS:
                out.append(_variant(s["id"], 0, p, st, tg, pcell, "base"))
    return out


def neighbour_variants(v: dict) -> list:
    """The parameter neighbours of a base variant (same exit), registered as new settings si >= 1."""
    s = item(v["sid"])
    axes = list((s.get("grid") or {}).keys())
    out = []
    for k, d, p in param_neighbours(s):
        si = next((q for (lid, q), pp in SETS.items() if lid == v["sid"] and pp == p), None)
        if si is None:
            si = 1 + max(q for (lid, q) in SETS if lid == v["sid"])
            SETS[(v["sid"], si)] = p
        pcell = list(v["cell"][:-2])
        pcell[axes.index(k)] += d
        out.append(_variant(v["sid"], si, p, v["stop"], v["tgt"], tuple(pcell), "neighbour"))
    return out


# ================================================================================================ R220's machinery, R229's registry
_SIG: dict = {}


def signals(sid: str, si: int) -> dict:
    key = (sid, si)
    if key not in _SIG:
        f = SG.STRATS[sid]
        with np.errstate(all="ignore"):
            _SIG[key] = {u: f(ST.ctx(u), SETS[key]) for u in UNDS}
    return _SIG[key]


def _install():
    """Point r220study's pack / twins / _entries_on at R229's registry (they read module globals at call time)."""
    SG.load_all()
    ST.signals = signals
    ST.SG = types.SimpleNamespace(STRATS=SG.STRATS, NOT_TESTABLE=())
    ST.EXPIRY_FAM = ()
    ST.LATE_FAM = ()


def lookahead(sid: str, ps: list, per=2, seed=7, span=30) -> dict:
    """R220's scramble guard on real data (30-session slices, everything after a random cut replaced by noise; no entry
    at or before the cut may change), on the given settings."""
    rng = np.random.default_rng(seed)
    checked = changed = 0
    for p in ps:
        for _ in range(per):
            u = UNDS[int(rng.integers(0, 2))]
            m = DA.market(u)
            cx = ST.ctx(u)
            a = int(rng.integers(0, len(m.days) - span))
            sl = slice(a, a + span)
            k = int(rng.integers(5, span))
            r = int(rng.integers(0, DA.N))
            base = ST._entries_on(sid, p, m, cx, sl, None)
            for _t in range(2):
                got = ST._entries_on(sid, p, m, cx, sl, (k, r, int(rng.integers(0, 10 ** 9))))
                checked += 1
                changed += [x for x in base if (x[0], x[1]) <= (k, r)] != [x for x in got if (x[0], x[1]) <= (k, r)]
    return dict(checked=checked, changed=changed)


def rank_key(r):
    return ST.rank_key(r)


# ================================================================================================ the commands
def cmd_parity():
    """R220's own top variant (S022 Camarilla, stop -20%, no target) and one more, re-priced on the stores rebuilt in
    this container; they must equal R220's committed all_variants.csv.gz."""
    # r220study untouched here: R220's own registry, catalogue and signals
    ref = pd.read_csv(HERE.parent / "r220_online_backtest/results/all_variants.csv.gz")
    cal = ST.calendar()
    out = {}
    for vid in ('S022|tf=5,confirm="close"|stop20|tgtnone', ref.sort_values("trades").iloc[-1]["id"],
                ref[ref.sid == "S031"].iloc[0]["id"]):
        v = next(x for x in ST.variants() if x["id"] == vid)
        c = ST.pack(v["sid"], v["si"])
        tr = ST.run_variant(c, v["stop"], v["tgt"])
        r = ST.summarise(v, tr, cal, mc_n=200)
        row = ref[ref.id == vid].iloc[0]
        out[vid] = dict(trades=(r["trades"], int(row.trades)), net2=(r["net2"], int(row.net2)), net1=(r["net1"], int(row.net1)),
                        same=bool(r["trades"] == row.trades and r["net2"] == row.net2 and r["net1"] == row.net1))
        print(vid, out[vid], flush=True)
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "parity_r220.json").write_text(json.dumps(dict(calendar_days=len(cal), rows=out), indent=1))
    return out


def cmd_signals():
    """Entry counts per item at its defaults (index only: no option price is read)."""
    _install()
    V = variants()
    out = {}
    t0 = time.time()
    for s in items():
        t1 = time.time()
        ev = signals(s["id"], 0)
        out[s["id"]] = dict({u: len(ev[u]) for u in UNDS}, sec=round(time.time() - t1, 1))
        _SIG.pop((s["id"], 0), None)
        print(s["id"], out[s["id"]], round(time.time() - t0), flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "signal_counts.json").write_text(json.dumps(dict(variants=len(V), counts=out), indent=0))


def cmd_run():
    _install()
    RES.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    V = variants()
    assert len(V) == 9 * len(items()) and len(V) <= MAX_VARIANTS, len(V)
    cal = ST.calendar()
    rows, trades = [], {}
    t0 = time.time()
    by_set: dict = {}
    for v in V:
        by_set.setdefault((v["sid"], v["si"]), []).append(v)
    for n, ((sid, si), vs) in enumerate(by_set.items()):
        c = ST.pack(sid, si)
        for v in vs:
            tr = ST.run_variant(c, v["stop"], v["tgt"])
            trades[v["id"]] = tr
            rows.append(dict(ST.summarise(v, tr, cal), kind="base"))
        _SIG.pop((sid, si), None)
        if n % 10 == 0:
            print(n, sid, len(c["e"]), rows[-1]["trades"], rows[-1]["net2"], round(time.time() - t0), flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    pd.to_pickle(trades, CACHE / "trades.pkl")
    pd.to_pickle(rows, CACHE / "rows.pkl")
    finish(V, rows, trades, cal)


def cmd_finish():
    """Re-run the scoring from the saved pricing (no new option price for the base variants)."""
    _install()
    V = variants()
    finish(V, pd.read_pickle(CACHE / "rows.pkl"), pd.read_pickle(CACHE / "trades.pkl"), ST.calendar())


def finish(V, rows, trades, cal):
    by_id = {r["id"]: r for r in rows}
    Vb = {v["id"]: v for v in V}
    wf = ST.walk_forward(V, trades, cal)
    ranked = sorted(rows, key=rank_key)
    top = ranked[:TOP]
    # the top 10's parameter neighbours, priced now (same exit), then one BH pass over base + every extra variant
    extra_rows, extra_by = [], {}
    for r in top:
        v = Vb[r["id"]]
        for w in neighbour_variants(v):
            if w["id"] in by_id or w["id"] in extra_by:
                continue
            c = ST.pack(w["sid"], w["si"])
            tr = ST.run_variant(c, w["stop"], w["tgt"])
            trades[w["id"]] = tr
            rr = dict(ST.summarise(w, tr, cal), kind="neighbour")
            extra_rows.append(rr)
            extra_by[w["id"]] = (w, rr)
            _SIG.pop((w["sid"], w["si"]), None)
    q2 = RB.bh([r["p"] for r in rows] + [r["p"] for r in extra_rows])
    for r, qq in zip(rows + extra_rows, q2):
        r["q2"] = float(qq)
    top_out, look_cache = [], {}
    for k, r in enumerate(top):
        v = Vb[r["id"]]
        tr = trades[v["id"]]
        ds = ST.day_series(tr, cal)
        mc = RB.mc_days(ds, start_capital=CAP0, floor=FLOOR)
        mc1 = RB.mc_days(ST.day_series(tr, cal, "net1"), start_capital=CAP0, floor=FLOOR)
        tw = ST.twins(v, tr)
        nb_exit = [w for w in V if w["sid"] == v["sid"] and _one_step(w["cell"], v["cell"])]
        nb_par = [extra_by[w["id"]][0] if w["id"] in extra_by else Vb.get(w["id"]) for w in neighbour_variants(v)]
        nb_par = [w for w in nb_par if w is not None]
        grid = {w["cell"]: (by_id[w["id"]] if w["id"] in by_id else extra_by[w["id"]][1])["net2"] for w in nb_exit + nb_par}
        grid[v["cell"]] = r["net2"]
        if v["sid"] not in look_cache:
            ps = [SETS[(v["sid"], 0)]] + [w["p"] for w in nb_par]
            look_cache[v["sid"]] = lookahead(v["sid"], ps, per=4)
        lk = look_cache[v["sid"]]
        conds = dict(
            every_year_profit_2x=r["years_profit"] == len(YEARS),
            costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
            walk_forward_every_block=bool(wf[v["sid"]]["all_blocks_profit"]),
            ruin_under_10pct=bool(mc["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(r["p"] < 0.05),
            twin_p_lt_005=bool(tw["p"] < 0.05),
            bh_q_lt_010=bool(max(r["q"], r["q2"]) < 0.10),
            neighbours_profit=bool(RB.neighbours_ok(grid, v["cell"])) and len(grid) > 1,
            lookahead_clean=bool(lk["changed"] == 0 and lk["checked"] > 0),
        )
        nbs = {w["id"]: (by_id[w["id"]] if w["id"] in by_id else extra_by[w["id"]][1])["net2"] for w in nb_exit + nb_par}
        top_out.append(dict(rank=k + 1, **r, title=item(v["sid"])["title"], url=item(v["sid"])["url"], mc=mc, mc_1x=mc1,
                            twins=tw, walk_forward=wf[v["sid"]], neighbours=nbs, lookahead=lk, conds=conds,
                            passed=bool(all(conds.values())),
                            exits={str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))}))
        print("top", k + 1, r["id"], r["years_profit"], r["net2"], r["q"], r["q2"], tw["p"], mc["p_hit_floor"], conds, flush=True)
    look_all = {}
    for s in items():
        look_all[s["id"]] = look_cache.get(s["id"]) or lookahead(s["id"], [SETS[(s["id"], 0)]], per=1, seed=11)
    write_outputs(V, rows, extra_rows, top_out, wf, look_all, cal, trades)


def _one_step(a, b):
    d = [k for k in range(len(a)) if a[k] != b[k]]
    return len(d) == 1 and abs(a[d[0]] - b[d[0]]) == 1


def write_outputs(V, rows, extra_rows, top_out, wf, look_all, cal, trades):
    names = {s["id"]: s["title"] for s in items()}
    df = pd.DataFrame(rows + extra_rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if w is None or (isinstance(w, float) and np.isnan(w))
                                             else f"{w[0]}:{w[1]}")
    df["title"] = df.sid.map(names)
    cols = ["id", "sid", "title", "kind", "stop", "tgt", "trades", "win", "net1", "net2"] + [f"y_{y}" for y in YEARS] + \
        [f"n_{y}" for y in YEARS] + ["years_profit", "worst_trade", "worst_month", "max_dd", "ruin", "p", "q", "q2",
                                     "net2_NIFTY", "n_NIFTY", "net2_SENSEX", "n_SENSEX"]
    df = df[cols].sort_values(["sid", "kind", "stop", "tgt"], key=lambda s: s.fillna(9) if s.name == "tgt" else s)
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df.to_csv(f, index=False)
    base = df[df.kind == "base"]
    best = (base.sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).groupby("sid").head(1)
            .sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]))
    (RES / "best_per_item.json").write_text(best.to_json(orient="records", indent=0))
    # per-year 2x for the top 30 (for the page)
    top30 = base.sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).head(30)
    (RES / "top30.json").write_text(top30.to_json(orient="records", indent=0))
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        variants=int(len(base)), extra_neighbours=int((df.kind == "neighbour").sum()), bh_m_second_pass=int(len(df)),
        items=int(base.sid.nunique()), calendar_days=len(cal),
        profitable_2x=int((base.net2 > 0).sum()), profitable_1x=int((base.net1 > 0).sum()),
        every_year_2x=int((base.years_profit == len(YEARS)).sum()),
        q_lt_010=int((base.q < 0.10).sum()), min_q=float(base.q.min()), min_p=float(base.p.min()),
        ruin_lt_010=int((base.ruin < 0.10).sum()),
        by_year_profitable={y: int((base[f"y_{y}"] > 0).sum()) for y in YEARS},
        by_year_traded={y: int((base[f"n_{y}"] > 0).sum()) for y in YEARS},
        years_profit_hist={str(k): int(v) for k, v in base.years_profit.value_counts().sort_index().items()},
        items_profitable_any_exit=int(base.groupby("sid").net2.max().gt(0).sum()),
        wf_all_blocks=[s for s, w in wf.items() if w["all_blocks_profit"]],
        any_passed=any(t["passed"] for t in top_out), passed=[t["id"] for t in top_out if t["passed"]],
        lookahead_all={"checked": sum(x["checked"] for x in look_all.values()),
                       "changed": sum(x["changed"] for x in look_all.values()),
                       "by_item_changed": {k: x["changed"] for k, x in look_all.items() if x["changed"]}},
        zero_trade_items=sorted(base.groupby("sid").trades.max().loc[lambda s: s == 0].index.tolist()),
    )
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "top10.json").write_text(json.dumps(dict(rank_rule="years profitable at 2x (desc), BH q (asc), 2x net (desc)",
                                                    top=top_out), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    (RES / "lookahead.json").write_text(json.dumps(look_all, indent=0))
    print(json.dumps({k: v for k, v in summ.items() if k != "lookahead_all"}, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"parity": cmd_parity, "signals": cmd_signals, "run": cmd_run, "finish": cmd_finish}.get(a, lambda: sys.exit(__doc__))()
