"""R246 (PREREG_ENH.md): the enhanced selector - one fixed rule (top 5%), win + expected-value blend, bagging, R52 added.

    python3 -I research/ai_trader/r246enh.py pool     # R52 proposals priced -> r52_pool.parquet
    python3 -I research/ai_trader/r246enh.py run      # walk-forward + leave-one-year-out -> results/enh.json

Signal source: the index; the option is bought by the strike rule. Paper research only. Plain-English, 10 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402
import r236ind as IN  # noqa: E402
import r237lib as LB  # noqa: E402
import r242arms as AR  # noqa: E402
import r245gex as GX  # noqa: E402

DA, AG, RB = ME.DA, ME.AG, ME.RB
RES = HERE / "results"
STRATS16 = IN.ALL_STRATS + ("R52",)
SEEDS = (1, 2, 3)
TOP = 0.95
CLIP = 5000.0
ALL_YEARS = (2021, 2022, 2023, 2024, 2025, 2026)
WF_YEARS = (2023, 2024, 2025, 2026)
EMB = 5
DAILY = ("gap", "prev_rng_atr", "atr_pct", "weekday", "dte", "is_expiry", "call_net_client", "call_net_fii", "fut_net_client", "fut_net_fii",
         "put_net_client", "put_net_fii", "ev_budget", "ev_rbi", "ev_fomc_overnight")


def cmd_pool():
    paths = AG.Paths()
    exp = ME.expiry_map()
    s = AR.r52_signals(paths.G, years=ALL_YEARS)
    s = s[[exp.get((u, int(d)), 0) != 1 for u, d in zip(s.und, s.day)]]
    p = pd.DataFrame(dict(strat="R52", und=s.und, day=s.day.astype(int), b=0, side=np.where(s.side == "C", 1, -1), dm=4, e=5, year=s.year))
    p = ME.price_pool(ME.tradable(p.sort_values(["day", "und"]), paths), paths, exp)
    p.to_parquet(DA.C / "r52_pool.parquet")
    print(p.groupby("year").net2.agg(["size", "sum"]).round(0).to_string())


def build():
    X, _, c237 = LB.build_X(pd.read_parquet(DA.C / "r52_pool.parquet"), STRATS16)
    X = X.merge(pd.read_parquet(DA.C / "gex_feats.parquet"), on=["und", "day", "b"], how="left")
    new = list(GX.CHAIN_COLS + GX.TL_COLS)
    for c in GX.SIGNED:
        X[f"s_{c}"] = X.side * X[c]
        new.append(f"s_{c}")
    X["s_tl"] = X.side * (X.tl_res_dist.fillna(0) - X.tl_sup_dist.fillna(0))
    new.append("s_tl")
    # a proposal before 09:30 has no grid row: give it the day's constants (known at the open), nothing intraday
    F = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m"] + list(DAILY))
    F = F[F.m == 15].drop(columns="m").rename(columns={c: f"_d_{c}" for c in DAILY})
    X = X.merge(F, on=["und", "day"], how="left")
    early = (X.dm < 15).to_numpy()
    for c in DAILY:
        X[c] = np.where(early, X[f"_d_{c}"], X[c])
    X = X.drop(columns=[f"_d_{c}" for c in DAILY])
    return X, c237 + new


def pct_of(train_scores: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Where x falls among the training scores (0..1)."""
    return np.searchsorted(np.sort(train_scores), x, side="right") / len(train_scores)


def blend(tr: pd.DataFrame, te: pd.DataFrame, cols: list) -> tuple[np.ndarray, np.ndarray]:
    import lightgbm as lgb
    import r230models as MO
    A, B = tr[cols].to_numpy(float), te[cols].to_numpy(float)
    y, r = (tr.net2 > 0).astype(float).to_numpy(), np.clip(tr.net2.to_numpy(), -CLIP, CLIP)
    pa = pb = ea = eb = 0.0
    for s in SEEDS:
        kw = {**MO.LGB, "random_state": s}
        c = lgb.LGBMClassifier(**kw).fit(A, y)
        g = lgb.LGBMRegressor(objective="huber", alpha=1000.0, **kw).fit(A, r)
        pa, pb = pa + c.predict_proba(A)[:, 1] / len(SEEDS), pb + c.predict_proba(B)[:, 1] / len(SEEDS)
        ea, eb = ea + g.predict(A) / len(SEEDS), eb + g.predict(B) / len(SEEDS)
    return (pct_of(pa, pa) + pct_of(ea, ea)) / 2, (pct_of(pa, pb) + pct_of(ea, eb)) / 2


def loyo_mask(X: pd.DataFrame, Y: int, days_all: np.ndarray) -> np.ndarray:
    """Training rows for test year Y: every other session, less EMB sessions on each side of the year."""
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    inside = days_all[dy == Y]
    i0, i1 = np.searchsorted(days_all, inside.min()), np.searchsorted(days_all, inside.max())
    lo, hi = days_all[max(i0 - EMB, 0)], days_all[min(i1 + EMB, len(days_all) - 1)]
    return ((X.day < lo) | (X.day > hi)).to_numpy()


def summarise(t: pd.DataFrame, days: np.ndarray) -> dict:
    return dict(trades=int(len(t)), per_day=round(len(t) / max(len(days), 1), 2), win=round(float((t.net2 > 0).mean()), 4) if len(t) else None,
                net2=round(float(t.net2.sum())), net1=round(float(t.net1.sum())))


def cmd_run():
    X, cols = build()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in ALL_YEARS}
    out = {"design": dict(proposers=len(STRATS16), inputs=len(cols), proposals=int(len(X)), seeds=len(SEEDS), top=TOP), "walk_forward": {}, "leave_one_year_out": {}}
    picks = {}
    for kind, years in (("walk_forward", WF_YEARS), ("leave_one_year_out", ALL_YEARS)):
        for Y in years:
            te = X[X.year == Y]
            if kind == "walk_forward":
                tr, _ = ME.train_split(X, Y, days_all)
            else:
                tr = X[loyo_mask(X, Y, days_all)]
            s_tr, s_te = blend(tr, te, cols)
            thr = float(np.quantile(s_tr, TOP))
            ts = te.assign(score=s_te).sort_values(["day", "dm", "score"], ascending=[True, True, False])
            a = ME.agent(ts, thr)
            picks[(kind, Y)] = a
            keep = ["strat", "und", "day", "dm", "b", "side", "year", "net1", "net2", "xr", "score"]
            ts[keep].assign(kind=kind, thr=thr, q90=float(np.quantile(s_tr, 0.90)), q925=float(np.quantile(s_tr, 0.925)),
                            q975=float(np.quantile(s_tr, 0.975)), q99=float(np.quantile(s_tr, 0.99))).to_parquet(DA.C / f"enh_scored_{kind}_{Y}.parquet")
            out[kind][str(Y)] = {**summarise(a, yd[Y]), "train": int(len(tr)), "test": int(len(te))}
            print(kind, Y, out[kind][str(Y)], flush=True)
    t = pd.concat([picks[("walk_forward", Y)] for Y in (2024, 2025, 2026)])
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    res = {}
    for cost, col in (("1x", "net1"), ("2x", "net2")):
        s = t.groupby("day")[col].sum().reindex(alld, fill_value=0.0)
        res[cost] = dict(stats=RB.stats(t[col].to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                         mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    rng = np.random.default_rng(246)
    pool = {d: g.net2.to_numpy() for d, g in X[X.year.isin([2024, 2025, 2026])].groupby("day")}
    tw = np.zeros(1000)
    for d, k in t.groupby("day").size().items():
        tw += pool[d][rng.integers(0, len(pool[d]), size=(1000, k))].sum(1)
    real = float(t.net2.sum())
    res["twins"] = dict(real=round(real), median=round(float(np.median(tw))), p95=round(float(np.percentile(tw, 95))), p=round(RB.twin_p(real, tw), 4))
    res["by_proposer"] = t.groupby("strat").net2.agg(["size", "sum"]).round(0).to_dict("index")
    res["by_index"] = t.groupby("und").net2.agg(["size", "sum"]).round(0).to_dict("index")
    # BH with the 18 earlier cells (their p on the 2024-25 day series)
    d45 = np.concatenate([yd[2024], yd[2025]])
    p_new = RB.sign_flip_p(pd.concat([picks[("walk_forward", Y)] for Y in (2024, 2025)]).groupby("day").net2.sum().reindex(d45, fill_value=0.0).to_numpy())
    ps = []
    for nm in ("meta", "meta_ind", "meta_lib", "meta_nn", "meta_ens", "meta_gex"):
        x = json.load(open(RES / f"{nm}.json"))
        ps += list(x["bh_p_2x_2024_25"].values()) if "bh_p_2x_2024_25" in x else [v["p"] for v in x["bh_2x_2024_25"].values()]
    q = RB.bh(ps + [p_new])
    res["p_2024_25"], res["bh_q_19_cells"] = round(float(p_new), 4), round(float(q[-1]), 4)
    wf = out["walk_forward"]
    lo = out["leave_one_year_out"]
    res["passes"] = bool(all(wf[str(Y)]["net2"] > 0 for Y in (2024, 2025, 2026)) and res["2x"]["sign_flip_p"] < 0.05 and res["twins"]["p"] < 0.05
                         and res["2x"]["mc"]["p_hit_floor"] < 0.10 and q[-1] < 0.10 and lo["2021"]["net2"] > 0 and lo["2022"]["net2"] > 0)
    out["walk_forward_2024_26"] = res
    json.dump(out, open(RES / "enh.json", "w"), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    {"pool": cmd_pool, "run": cmd_run}[sys.argv[1]]()
