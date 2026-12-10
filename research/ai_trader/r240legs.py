"""R240 (PREREG_LEGS.md): buy the ATM CE and PE together; each leg has its own stop and target.

    python3 -I research/ai_trader/r240legs.py price    # every 2023-26 decision point under the 6 cells -> legs_pool.parquet
    python3 -I research/ai_trader/r240legs.py run      # AI timing, ANY timing, tests -> results/legs.json

Signal source: the index state (R230's p_big30 for the AI timing); both legs are bought by the strike rule (ATM). Each
leg is priced by r220sim.simulate on its own path (fill at the next minute's open, stop before target inside a minute).
Paper research only. Plain-English notes, 10 Dec 2026.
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
import r231scalp as SC  # noqa: E402

DA, AG, SIM, S6, RB = SC.DA, SC.AG, SC.SIM, SC.S6, SC.RB
RES = HERE / "results"
EXITS = ((0.10, 0.20), (0.10, 0.30), (0.15, 0.30))      # (stop, target) per leg
CAPS = (30, 0)                                          # minutes after the fill; 0 = hold to the square-off
CELLS = [(s, t, c) for s, t in EXITS for c in CAPS]
YEARS = (2023, 2024, 2025, 2026)
LAST_M, LAST_EXP_M, MAX_DAY = 330, 255, 3


def cell_name(c) -> str:
    return f"s{int(c[0] * 100)}_t{int(c[1] * 100)}_{'30m' if c[2] else 'sq'}"


def pair_trade(Cc, Pc, e: int, sq_day: int, s: float, t: float, cap: int, qty: float, cost: str):
    """Both legs from row e: (re_c, rx_c, re_p, rx_p, last exit row, why_c, why_p) or None if either leg has no fill."""
    fb, fs, fst, tk = SIM.SLIP[cost]
    sq = min(e + cap, sq_day) if cap else sq_day
    a = SIM.simulate(Cc, e, sq, -1, s, t, qty, fb, fs, fst, tk)
    b = SIM.simulate(Pc, e, sq, -1, s, t, qty, fb, fs, fst, tk)
    if a[3] < 0 or b[3] < 0:
        return None
    return float(a[1]), float(a[2]), float(b[1]), float(b[2]), int(max(a[4], b[4])), int(a[5]), int(b[5])


def cmd_price():
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    rows = rows[(rows.year >= 2023) & (rows.m <= LAST_M) & ~((rows.is_expiry == 1) & (rows.m > LAST_EXP_M))]
    rows = rows.sort_values(["day", "und", "m"]).reset_index(drop=True)
    paths = AG.Paths()
    n = len(rows)
    P = {(cell_name(c), k): np.full((n, 4), np.nan) for c in CELLS for k in ("1x", "2x")}
    XR = {cell_name(c): np.full(n, -1, int) for c in CELLS}
    WC = {cell_name(c): np.zeros(n, int) for c in CELLS}
    WP = {cell_name(c): np.zeros(n, int) for c in CELLS}
    qty = np.zeros(n)
    for i, r in enumerate(rows.itertuples(index=False)):
        d = int(r.day)
        k0 = paths.atm(r.und, d, int(r.m))
        Pd = DA.option_paths(r.und, d)
        Cc, Pc = Pd.get(("C", k0)), Pd.get(("P", k0))
        if Cc is None or Pc is None:
            continue
        Cc, Pc = np.asarray(Cc, np.float64), np.asarray(Pc, np.float64)
        q = DA.lot(r.und, date.fromordinal(d))
        qty[i] = q
        sq_day = AG.SQ_EXP if r.is_expiry == 1 else AG.SQ
        for c in CELLS:
            nm = cell_name(c)
            for k in ("1x", "2x"):
                t = pair_trade(Cc, Pc, int(r.m) + 1, sq_day, c[0], c[1], c[2], q, k)
                if t is None:
                    break
                P[(nm, k)][i] = t[:4]
                XR[nm][i], WC[nm][i], WP[nm][i] = t[4], t[5], t[6]
        if i % 50000 == 0:
            print(" priced", i, "of", n, flush=True)
    dn = S6.dn_of([date.fromordinal(int(d)) for d in rows.day])
    bse = rows.und.isin(DA.BSE).to_numpy()
    out = rows.copy()
    for c in CELLS:
        nm = cell_name(c)
        for k in ("1x", "2x"):
            a = P[(nm, k)]
            ok = np.isfinite(a).all(1) & (qty > 0)
            net = np.full(n, np.nan)
            net[ok] = (S6.net(a[ok, 0], a[ok, 1], qty[ok], dn[ok], bse[ok]) + S6.net(a[ok, 2], a[ok, 3], qty[ok], dn[ok], bse[ok]))
            out[f"n{k[0]}_{nm}"] = net
        out[f"xr_{nm}"], out[f"wc_{nm}"], out[f"wp_{nm}"] = XR[nm], WC[nm], WP[nm]
    out = out.dropna().reset_index(drop=True)
    out.to_parquet(DA.C / "legs_pool.parquet")
    print(out.shape)


def outcomes(wc: np.ndarray, wp: np.ndarray) -> dict:
    st, tg = (wc == 1).astype(int) + (wp == 1), (wc == 3).astype(int) + (wp == 3)
    n = max(len(wc), 1)
    return dict(both_stopped=round(float(((st == 2)).sum() / n), 4), one_stop_one_target=round(float(((st == 1) & (tg == 1)).sum() / n), 4),
                one_stop_other_timed=round(float(((st == 1) & (tg == 0)).sum() / n), 4),
                target_no_stop=round(float(((st == 0) & (tg >= 1)).sum() / n), 4), both_timed=round(float(((st == 0) & (tg == 0)).sum() / n), 4))


def agent(t: pd.DataFrame, thr: float, xr_col: str) -> pd.DataFrame:
    take = []
    for day, g in t.groupby("day", sort=True):
        busy, k = {}, 0
        for r in g.itertuples():
            if k >= MAX_DAY:
                break
            if r.p < thr or busy.get(r.und, -1) >= r.m:
                continue
            busy[r.und] = getattr(r, xr_col)
            k += 1
            take.append(r.Index)
    return t.loc[take]


def cmd_run():
    import r233filter as FL
    P = pd.read_parquet(DA.C / "legs_pool.parquet")
    pw = pd.read_parquet(DA.C / "preds_wf.parquet")[["und", "day", "m", "p_big30_lgb"]]
    ph = pd.read_parquet(DA.C / "preds_holdout.parquet")[["und", "day", "m", "p_big30_lgb"]]
    P = P.merge(pd.concat([pw, ph]).rename(columns={"p_big30_lgb": "p"}), on=["und", "day", "m"], how="left")
    meta = json.load(open(RES / "models_wf.json"))["results"]
    thr = {Y: meta[str(Y)]["y_big30"]["train_quantiles_lgb"]["0.9"] for Y in (2023, 2024, 2025)}
    thr[2026] = FL.train_q(2026, "0.9")
    yd = {Y: np.sort(P.day[P.year == Y].unique()) for Y in YEARS}
    out = {"thresholds": thr, "any": {}, "ai_cells": {}}
    picks = {}
    Ps = P.dropna(subset=["p"]).sort_values(["day", "m", "und"])
    for c in CELLS:
        nm = cell_name(c)
        out["any"][nm] = {str(Y): dict(pairs=int((P.year == Y).sum()), net_per_pair_2x=round(float(P[f"n2_{nm}"][P.year == Y].mean()), 1),
                                       net_per_pair_1x=round(float(P[f"n1_{nm}"][P.year == Y].mean()), 1),
                                       win=round(float((P[f"n2_{nm}"][P.year == Y] > 0).mean()), 4),
                                       **outcomes(P[f"wc_{nm}"][P.year == Y].to_numpy(), P[f"wp_{nm}"][P.year == Y].to_numpy())) for Y in YEARS}
        out["ai_cells"][nm] = {}
        for Y in YEARS:
            a = agent(Ps[Ps.year == Y], thr[Y], f"xr_{nm}")
            picks[(nm, Y)] = a
            out["ai_cells"][nm][str(Y)] = dict(pairs=int(len(a)), per_day=round(len(a) / len(yd[Y]), 2), win=round(float((a[f"n2_{nm}"] > 0).mean()), 4),
                                               net2=round(float(a[f"n2_{nm}"].sum())), net1=round(float(a[f"n1_{nm}"].sum())),
                                               **outcomes(a[f"wc_{nm}"].to_numpy(), a[f"wp_{nm}"].to_numpy()))
        print(nm, "ANY", {y: (v["net_per_pair_2x"], v["win"]) for y, v in out["any"][nm].items()},
              "AI", {y: (v["pairs"], v["net2"], v["win"]) for y, v in out["ai_cells"][nm].items()}, flush=True)
    names = [cell_name(c) for c in CELLS]
    yn = lambda Y, nm: float(picks[(nm, Y)][f"n2_{nm}"].sum())
    chosen = {Y: max(names, key=lambda nm: sum(yn(y, nm) for y in range(2023, Y))) for Y in (2024, 2025, 2026)}
    out["chosen"] = {str(k): v for k, v in chosen.items()}
    parts = [picks[(chosen[Y], Y)].assign(net2=lambda d, Y=Y: d[f"n2_{chosen[Y]}"], net1=lambda d, Y=Y: d[f"n1_{chosen[Y]}"]) for Y in (2024, 2025, 2026)]
    t = pd.concat(parts)
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    for cost, col in (("1x", "net1"), ("2x", "net2")):
        s = t.groupby("day")[col].sum().reindex(alld, fill_value=0.0)
        out[cost] = dict(by_year={str(Y): dict(pairs=int((t.year == Y).sum()), net=round(float(t[col][t.year == Y].sum())),
                                               win=round(float((t[col][t.year == Y] > 0).mean()), 4)) for Y in (2024, 2025, 2026)},
                         stats=RB.stats(t[col].to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                         mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    out["by_index_2x"] = {u: dict(pairs=int(len(g)), net=round(float(g.net2.sum())), win=round(float((g.net2 > 0).mean()), 4)) for u, g in t.groupby("und")}
    rng = np.random.default_rng(240)
    tw = np.zeros(1000)
    for Y in (2024, 2025, 2026):
        pool = {d: g[f"n2_{chosen[Y]}"].to_numpy() for d, g in P[P.year == Y].groupby("day")}
        for d, k in t[t.year == Y].groupby("day").size().items():
            tw += pool[d][rng.integers(0, len(pool[d]), size=(1000, k))].sum(1)
    real = float(t.net2.sum())
    out["twins"] = dict(real=round(real), median=round(float(np.median(tw))), p95=round(float(np.percentile(tw, 95))), p=round(RB.twin_p(real, tw), 4))
    d45 = np.concatenate([yd[2024], yd[2025]])
    ps = [RB.sign_flip_p(pd.concat([picks[(nm, Y)] for Y in (2024, 2025)]).groupby("day")[f"n2_{nm}"].sum().reindex(d45, fill_value=0.0).to_numpy())
          for nm in names]
    out["bh_2x_2024_25"] = {nm: dict(p=round(p_, 4), q=round(float(q), 4)) for nm, p_, q in zip(names, ps, RB.bh(ps))}
    json.dump(out, open(RES / "legs.json", "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("chosen", "1x", "2x", "twins", "by_index_2x", "bh_2x_2024_25")}, indent=1, default=float))


if __name__ == "__main__":
    {"price": cmd_price, "run": cmd_run}[sys.argv[1]]()
