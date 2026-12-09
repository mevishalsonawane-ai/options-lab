"""R239 (PREREG_PTS.md): R238's picks (NN, ENS) traded as a 5-10 premium-point scalp with a 15-minute cap.

    python3 -I research/ai_trader/r239pts.py price    # every 2023-26 proposal under the 4 point exits -> pts_pool.parquet
    python3 -I research/ai_trader/r239pts.py run      # agent + tests -> results/pts.json

No model is re-trained: the scores are R238's (nn_scores_<Y>.npz). Signal source: the index state; the option is bought by
the strike rule; the target and stop are premium points on the fill. Paper research only. Plain-English, 9 Dec 2026.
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
import r237lib as LB  # noqa: E402

DA, AG, SIM, S6, RB = ME.DA, ME.AG, ME.SIM, ME.S6, ME.RB
RES = HERE / "results"
EXITS = ((5, 5), (5, 10), (10, 5), (10, 10))         # (target points, stop points)
HOLD = 15
TOP = 0.9
SCORERS = ("nn", "ens")
YEARS = ME.YEARS
MAX_DAY = ME.MAX_DAY


def pts_trade(Cp: np.ndarray, e: int, sq_day: int, T: float, S: float, qty: float, cost: str):
    """(real entry, real exit, fill row, exit row, reason) for a T-point target / S-point stop on the raw fill, or None."""
    fb, fs, fst, tk = SIM.SLIP[cost]
    sq = min(e + HOLD, sq_day)
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if Cp[0, j] == Cp[0, j] and Cp[0, j] > 0:
            ef = j
            break
    if ef < 0:
        return None
    E0 = float(Cp[0, ef])
    E, re_, rx, ef2, xr, why = SIM.simulate(Cp, e, sq, -1, S / E0, T / E0, qty, fb, fs, fst, tk)
    if ef2 < 0:
        return None
    return float(re_), float(rx), int(ef2), int(xr), int(why)


def cmd_price():
    X, _, _ = LB.build_X()
    X = X[X.year >= 2023]
    exp = ME.expiry_map()
    paths = AG.Paths()
    uniq = X.drop_duplicates(["und", "day", "dm", "side"])[["und", "day", "dm", "side"]].sort_values(["day", "und"])
    print(len(X), "proposals,", len(uniq), "unique", flush=True)
    res = {}
    for n, r in enumerate(uniq.itertuples(index=False)):
        Cp, _ = paths.contract(r.und, int(r.day), int(r.dm), "C" if r.side > 0 else "P")
        if Cp is None:
            continue
        Cp = np.asarray(Cp, np.float64)
        dd = date.fromordinal(int(r.day))
        qty = DA.lot(r.und, dd)
        sq_day = AG.SQ_EXP if exp.get((r.und, int(r.day)), 0) == 1 else AG.SQ
        e = int(r.dm) + 1
        if e >= sq_day:
            continue
        rec = {}
        for T, S in EXITS:
            for cost in ("1x", "2x"):
                t = pts_trade(Cp, e, sq_day, T, S, qty, cost)
                if t is None:
                    rec = None
                    break
                rec[f"n{cost[0]}_{T}_{S}"] = float(S6.net([t[0]], [t[1]], [qty], S6.dn_of([dd]), [r.und in DA.BSE])[0])
                rec[f"xr_{T}_{S}"] = t[3]
                rec[f"why_{T}_{S}"] = t[4]
            if rec is None:
                break
        if rec:
            res[(r.und, int(r.day), int(r.dm), int(r.side))] = rec
        if n % 20000 == 0:
            print(" priced", n, flush=True)
    key = list(zip(X.und, X.day.astype(int), X.dm.astype(int), X.side.astype(int)))
    cols = sorted(next(iter(res.values())))
    P = pd.DataFrame([res.get(k, {}) for k in key], index=X.index, columns=cols)
    out = pd.concat([X[["strat", "und", "day", "dm", "side", "year"]], P], axis=1).dropna()
    out.to_parquet(DA.C / "pts_pool.parquet")
    print(out.shape)


def agent(t: pd.DataFrame, thr: float, xr_col: str) -> pd.DataFrame:
    take = []
    for day, g in t.groupby("day", sort=True):
        busy, n = {}, 0
        for r in g.itertuples():
            if n >= MAX_DAY:
                break
            if r.score < thr or busy.get(r.und, -1) >= r.dm:
                continue
            busy[r.und] = getattr(r, xr_col)
            n += 1
            take.append(r.Index)
    return t.loc[take]


def cmd_run():
    P = pd.read_parquet(DA.C / "pts_pool.parquet")
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    yd = {Y: days_all[(days_all >= date(Y, 1, 1).toordinal()) & (days_all <= date(Y, 12, 31).toordinal())] for Y in YEARS}
    thr, sc = {}, {s: pd.Series(np.nan, index=P.index) for s in SCORERS}
    for Y in YEARS:
        z = np.load(DA.C / f"nn_scores_{Y}.npz")
        tr = {"nn": z["nn_tr"], "ens": (z["nn_tr"] + z["lgb_tr"]) / 2}
        te = {"nn": z["nn_te"], "ens": (z["nn_te"] + z["lgb_te"]) / 2}
        for s in SCORERS:
            thr[(Y, s)] = float(np.quantile(tr[s], TOP))
            v = pd.Series(te[s], index=z["idx_te"])
            sc[s].loc[sc[s].index.intersection(v.index)] = v.reindex(sc[s].index.intersection(v.index))
    out = {"baseline_all_proposals": {}, "cells": {}, "scorers": {}}
    for T, S in EXITS:
        k2 = f"n2_{T}_{S}"
        out["baseline_all_proposals"][f"T{T}_S{S}"] = {str(Y): dict(n=int((P.year == Y).sum()), win=round(float((P[k2][P.year == Y] > 0).mean()), 4),
                                                                     net_per_trade=round(float(P[k2][P.year == Y].mean()), 1)) for Y in YEARS}
    picks = {}
    for s in SCORERS:
        Ps = P.assign(score=sc[s]).dropna(subset=["score"]).sort_values(["day", "dm", "score"], ascending=[True, True, False])
        for T, S in EXITS:
            cell = f"{s}_T{T}_S{S}"
            out["cells"][cell] = {}
            for Y in YEARS:
                a = agent(Ps[Ps.year == Y], thr[(Y, s)], f"xr_{T}_{S}")
                picks[(s, T, S, Y)] = a
                n2 = a[f"n2_{T}_{S}"]
                out["cells"][cell][str(Y)] = dict(trades=int(len(a)), per_day=round(len(a) / len(yd[Y]), 2), win2=round(float((n2 > 0).mean()), 4),
                                                  net2=round(float(n2.sum())), net1=round(float(a[f"n1_{T}_{S}"].sum())),
                                                  target_hit=round(float((a[f"why_{T}_{S}"] == 3).mean()), 4),
                                                  stop_hit=round(float((a[f"why_{T}_{S}"] == 1).mean()), 4))
            print(cell, out["cells"][cell], flush=True)
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    d45 = np.concatenate([yd[2024], yd[2025]])
    ps, keys = [], []
    for s in SCORERS:
        for T, S in EXITS:
            t = pd.concat([picks[(s, T, S, Y)] for Y in (2024, 2025)])
            ps.append(RB.sign_flip_p(t.groupby("day")[f"n2_{T}_{S}"].sum().reindex(d45, fill_value=0.0).to_numpy()))
            keys.append(f"{s}_T{T}_S{S}")
    out["bh_2x_2024_25"] = {k: dict(p=round(p, 4), q=round(float(q), 4)) for k, p, q in zip(keys, ps, RB.bh(ps))}
    rng = np.random.default_rng(239)
    for s in SCORERS:
        yn = lambda Y, ex: float(picks[(s, ex[0], ex[1], Y)][f"n2_{ex[0]}_{ex[1]}"].sum())
        chosen = {Y: max(EXITS, key=lambda ex: sum(yn(y, ex) for y in range(2023, Y))) for Y in (2024, 2025, 2026)}
        parts = []
        for Y in (2024, 2025, 2026):
            T, S = chosen[Y]
            a = picks[(s, T, S, Y)]
            parts.append(a.assign(net2=a[f"n2_{T}_{S}"], net1=a[f"n1_{T}_{S}"], exit=f"T{T}_S{S}"))
        t = pd.concat(parts)
        res = {"chosen": {str(Y): f"T{chosen[Y][0]}_S{chosen[Y][1]}" for Y in chosen}}
        for cost, col in (("1x", "net1"), ("2x", "net2")):
            sday = t.groupby("day")[col].sum().reindex(alld, fill_value=0.0)
            res[cost] = dict(by_year={str(Y): dict(trades=int((t.year == Y).sum()), net=round(float(t[col][t.year == Y].sum())),
                                                   win=round(float((t[col][t.year == Y] > 0).mean()), 4)) for Y in (2024, 2025, 2026)},
                             stats=RB.stats(t[col].to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(sday.to_numpy()),
                             mc=RB.mc_days(sday.to_numpy(), start_capital=50_000.0, floor=25_000.0))
        res["by_index_2x"] = t.groupby("und").net2.agg(["size", "sum", lambda v: (v > 0).mean()]).round(3).values.tolist()
        res["by_index_names"] = sorted(t.und.unique())
        tw = np.zeros(1000)
        for Y in (2024, 2025, 2026):
            T, S = chosen[Y]
            pool = {d: g[f"n2_{T}_{S}"].to_numpy() for d, g in P[P.year == Y].groupby("day")}
            for d, k in t[t.year == Y].groupby("day").size().items():
                tw += pool[d][rng.integers(0, len(pool[d]), size=(1000, k))].sum(1)
        real = float(t.net2.sum())
        res["twins"] = dict(real=round(real), median=round(float(np.median(tw))), p95=round(float(np.percentile(tw, 95))), p=round(RB.twin_p(real, tw), 4))
        out["scorers"][s] = res
        print(s, json.dumps(res, default=float), flush=True)
    json.dump(out, open(RES / "pts.json", "w"), indent=1, default=float)
    print(json.dumps(out["baseline_all_proposals"]), json.dumps(out["bh_2x_2024_25"]))


if __name__ == "__main__":
    {"price": cmd_price, "run": cmd_run}[sys.argv[1]]()
