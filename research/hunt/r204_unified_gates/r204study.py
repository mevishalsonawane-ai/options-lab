"""R204 study (PREREG.md, Amendment A): the configurations walked on the candidate tables, Tests 1 - 5.

    python3 -I research/hunt/r204_unified_gates/r204study.py run     # after r204build.py insample / unseen; writes the
                                                                     # trade lists, then results/r204.json (aggregates only)
    (then r204app.py in its own process, then `run` again to add Test 3)

Pure pandas on the saved tables (no lake read here). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r204cfg as K  # noqa: E402
import r204rules as RU  # noqa: E402

sys.path.insert(1, str(K.HUNT / "r198_app_exits"))
import r198lib as L  # noqa: E402  (stats: trades, win, net, 2x, PF, max DD, worst month / day, day-t)


def load(era: str) -> pd.DataFrame | None:
    p = K.OUT / f"cands_{era}.parquet"
    if not p.exists():
        return None
    c = pd.read_parquet(p)
    c["day"] = pd.to_datetime(c.day).dt.date
    return c


def walk_cfg(c: pd.DataFrame, name: str, price: str = "base", per_arm_day: int | None = None) -> pd.DataFrame:
    cfg = K.CONFIGS[name]
    return RU.walk(RU.pool(c, cfg), price, cfg["sized"], per_arm_day)


def stats_of(t: pd.DataFrame, price: str, a, b) -> dict:
    x = t[(t.day >= a) & (t.day <= b)] if len(t) else t
    n1, n2 = RU.trade_nets(x, price)
    s = L.stats(n1, list(x.day), n2)
    s["by_arm"] = {k: int(v) for k, v in x.arm.value_counts().items()} if len(x) else {}
    s["by_index"] = {k: int(v) for k, v in x.und.value_counts().items()} if len(x) else {}
    s["lots"] = {int(k): int(v) for k, v in x.lots.value_counts().items()} if len(x) else {}
    s["limits_1x"] = RU.limits_fit(s)
    s2 = L.stats(n2, list(x.day))
    s["max_dd_2x"], s["worst_month_2x"] = s2["max_dd"], s2["worst_month"]
    s["limits_2x"] = RU.limits_fit(s2)
    return s


def short(s: dict) -> dict:
    return {k: s.get(k) for k in ("trades", "win", "net", "net_2x", "pf", "max_dd", "worst_month", "day_t", "day_t_2x")}


# ------------------------------------------------------------------------------------------------ tests
def test1_and_4(c: pd.DataFrame) -> tuple[dict, dict]:
    """Every configuration under the base pricing on each in-sample period; the claim table; the trade lists."""
    res, trades = {}, {}
    for name in K.CONFIGS:
        t = walk_cfg(c, name)
        trades[name] = t
        res[name] = {p: stats_of(t, "base", a, b) for p, (a, b) in K.PERIODS.items()}
    claim = {}
    for name, cl in K.CLAIM.items():
        o = res[name]["claim"]
        claim[name] = dict(claim=cl, ours=short(o), match=RU.claim_match(o, cl))
    return res, dict(claim=claim, trades=trades)


def waterfall(c: pd.DataFrame) -> dict:
    """Each configuration re-walked under each pricing setting on the claim window (R198's method). The cumulative chain is
    base -> wf1 -> wf2 -> wf3 (pre-registered) -> wf4 -> wf5 (Amendment B, post hoc); s_* are one at a time from base.
    Amendment B also re-walks base and wf5 with one trade a day per arm (post hoc)."""
    a, b = K.PERIODS["claim"]
    chain = K.WATERFALL + K.POST_HOC_STEPS
    out = {}
    for name in K.CLAIM:
        rows, prev = {}, None
        for p in K.PRICING:
            if f"{p}_ok" not in c.columns:
                continue
            s = short(stats_of(walk_cfg(c, name, p), p, a, b))
            s["post_hoc"] = p in K.POST_HOC_STEPS
            if p in chain:
                s["step_delta"] = None if prev is None else s["net"] - prev
                prev = s["net"]
            else:
                s["delta_vs_base"] = s["net"] - rows["base"]["net"]
            rows[p] = s
        for p in K.POST_HOC_DAY_CAP:
            if f"{p}_ok" in c.columns:
                rows[f"post_hoc_one_a_day_per_arm_{p}"] = dict(short(stats_of(walk_cfg(c, name, p, 1), p, a, b)),
                                                               post_hoc=True)
        rows["gap_to_claim_base"] = K.CLAIM[name]["net"] - rows["base"]["net"]
        rows["gap_to_claim_after_wf3"] = K.CLAIM[name]["net"] - rows["wf3_today_lots"]["net"]
        if "wf5_itm1" in rows:
            rows["gap_to_claim_after_wf5_post_hoc"] = K.CLAIM[name]["net"] - rows["wf5_itm1"]["net"]
        out[name] = rows
    return out


def test2(c: pd.DataFrame, insample: dict) -> dict:
    out = {}
    for name in K.CONFIGS:
        t = walk_cfg(c, name)
        r = {p: stats_of(t, "base", a, b) for p, (a, b) in K.UNSEEN_PERIODS.items()}
        r["pass"] = RU.unseen_pass(r["total"], insample[name]["claim"]["win"])
        r["in_sample_win"] = insample[name]["claim"]["win"]
        out[name] = r
    return out


def test3(trades: dict) -> dict | None:
    """The X1 trades as fixed entries under the app's exits (r204app.py's prices), and X1 on the same engine."""
    p = K.OUT / "app_priced.parquet"
    if not p.exists():
        return None
    ap = pd.read_parquet(p)
    ap["day"] = pd.to_datetime(ap.day).dt.date
    key = ["arm", "und", "day", "e", "side", "strike", "minutes"]
    out = {}
    for name, t in trades.items():
        j = t.merge(ap, on=key, how="left")
        ok = j.app_ok.fillna(False).astype(bool) & j.x1_ok.fillna(False).astype(bool)
        jj = j[ok]
        r = dict(entries=int(len(j)), priced=int(ok.sum()),
                 liq_entries=int((j.arm == "LIQ").sum()),
                 liq_index_exits_found=int(((j.arm == "LIQ") & j.fx_matched.fillna(False).astype(bool)).sum()))
        for p_, (a, b) in (("claim", K.PERIODS["claim"]), ("design", K.PERIODS["design"]),
                           ("jan_oct_2026", K.PERIODS["jan_oct_2026"]), ("nov_2026", K.PERIODS["nov_2026"])):
            x = jj[(jj.day >= a) & (jj.day <= b)]
            cell = {}
            for lab, pre in (("app_exits", "app"), ("x1_on_app_engine", "x1"), ("x1_r29_same_trades", "base")):
                n1 = np.array([getattr(z, f"{pre}_net{int(z.lots)}") for z in x.itertuples()], float)
                n2 = np.array([getattr(z, f"{pre}_net{int(z.lots)}_2x") for z in x.itertuples()], float)
                cell[lab] = L.stats(n1, list(x.day), n2)
            cell["app_exit_reasons"] = {k: int(v) for k, v in x.app_why.value_counts().items()}
            r[p_] = cell
        out[name] = r
    return out


def funnel(c: pd.DataFrame) -> dict:
    out = {}
    for arm, g in c.groupby("arm"):
        d = dict(candidates=int(len(g)), filled=int(g.base_ok.sum()))
        if arm == "R72":
            d["brk"] = int(sum(RU.r72_keep(x, None, None, None, ("brk",)) for x in g.brk))
            d["fk"] = int(sum(RU.r72_keep(None, None, None, x, ("fk",)) for x in g.fk))
            d["wick"] = int(sum(RU.r72_keep(None, x, None, None, ("wick",)) for x in g.wick))
            d["fk_known"] = int(g.fk.notna().sum())
        else:
            d["str"] = int(sum(RU.liq_keep(None, x, None, ("str",)) for x in g.strad))
            d["wick"] = int(sum(RU.liq_keep(x, None, None, ("wick",)) for x in g.wick))
            d["fk"] = int(sum(RU.liq_keep(None, None, x, ("fk",)) for x in g.fk))
        d["by_index"] = {k: int(v) for k, v in g.und.value_counts().items()}
        out[arm] = d
    return out


def run():
    ci = load("insample")
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), periods={k: [str(a), str(b)] for k, (a, b) in
                                                                                  K.PERIODS.items()},
                         unseen_periods={k: [str(a), str(b)] for k, (a, b) in K.UNSEEN_PERIODS.items()},
                         configs={k: {kk: (list(vv) if isinstance(vv, tuple) else vv) for kk, vv in v.items()}
                                  for k, v in K.CONFIGS.items()})}
    for era in ("insample", "unseen"):
        p = K.OUT / f"build_{era}.json"
        if p.exists():
            out["_meta"][f"build_{era}"] = json.loads(p.read_text())
    res, t1 = test1_and_4(ci)
    out["funnel_insample"] = funnel(ci[(ci.day >= K.PERIODS["claim"][0]) & (ci.day <= K.PERIODS["claim"][1])])
    out["test1_claim_vs_ours"] = t1["claim"]
    out["insample_by_period"] = res
    out["test1_waterfall"] = waterfall(ci)
    allt = []
    for name, t in t1["trades"].items():
        keep = ["arm", "und", "book", "minutes", "day", "e", "side", "strike", "lots", "base_entry", "base_exit", "base_qty",
                "base_xr"] + [f"base_net{n}{s}" for n in (1, 2, 3) for s in ("", "_2x")]
        allt.append(t[keep].assign(cfg=name))
    pd.concat(allt, ignore_index=True).to_parquet(K.OUT / "trades_insample.parquet", index=False)
    t3 = test3(t1["trades"])
    out["test3_app_exits"] = t3 if t3 is not None else "not run yet (r204app.py)"
    cu = load("unseen")
    xa = K.OUT / "signals_extra_a.parquet"
    if xa.exists() and K.R199_SIGNALS_A.exists():         # era a signal parity, re-checked NaN-aware on the saved files
        X, A = pd.read_parquet(xa), pd.read_parquet(K.R199_SIGNALS_A)
        out["_meta"]["era_a_fin30_signals_equal_r199"] = RU.signals_equal(X[X.book == "FIN30"], A[A.book == "FIN30"])
    if cu is not None:
        out["funnel_unseen"] = funnel(cu)
        out["test2_unseen"] = test2(cu, res)
    out["test5_limits"] = {name: {p: dict(limits_1x=v["limits_1x"], limits_2x=v["limits_2x"]) for p, v in
                                  {**res[name], **({k: v for k, v in out.get("test2_unseen", {}).get(name, {}).items()
                                                    if k in K.UNSEEN_PERIODS})}.items()}
                           for name in K.CONFIGS}
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r204.json").write_text(json.dumps(out, indent=1, default=str))
    for name, v in t1["claim"].items():
        print(name, v["claim"], v["ours"], v["match"], flush=True)
    return out


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
