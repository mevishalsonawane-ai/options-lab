"""R248 (PREREG_SMALL.md): R246's picks without the Donchian proposers, traded with small targets and tight stops.

    python3 -I research/ai_trader/r248small.py      # -> results/small.json

No model is re-trained: R246's scored proposals are read from ~/.cache/iraalgo/ai/enh_scored_*.parquet. Signal source:
the index; the option is bought by the strike rule. Paper research only. Plain-English notes, 10 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r247stress as ST  # noqa: E402

DA, AG, SIM, RB, ME = ST.DA, ST.AG, ST.SIM, ST.RB, ST.ME
RES = HERE / "results"
DONCHIAN = ("DON20", "BREADTH")
PAIRS = ((0.10, 0.10), (0.10, 0.15), (0.15, 0.10), (0.15, 0.15), (0.20, 0.10), (0.20, 0.15))      # (target, stop)
CAPS = (15, 30)
WIN_BAR = 0.55
WF, LO = ST.WF, ST.LO


def cell_name(t, s, cap) -> str:
    return f"T{int(t * 100)}_S{int(s * 100)}_{cap}m"


def run():
    paths = AG.Paths()
    exp = ME.expiry_map()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([__import__("datetime").date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in LO}
    S = {("wf", Y): ST.load("walk_forward", Y) for Y in WF}
    S.update({("lo", Y): ST.load("leave_one_year_out", Y) for Y in LO})
    picks = {k: ST.agent(t[~t.strat.isin(DONCHIAN)], float(t.thr.iloc[0])) for k, t in S.items()}
    att = ST.attach(picks, paths, exp)
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    slip1, slip2 = SIM.SLIP["1x"], SIM.SLIP["2x"]

    def cell(st, tg, hold) -> dict:
        n2 = {k: ST.reprice(p, att[k], st, tg, hold, slip2) for k, p in picks.items()}
        n1 = {k: ST.reprice(p, att[k], st, tg, hold, slip1) for k, p in picks.items()}
        v = np.concatenate([n2[("wf", Y)] for Y in (2024, 2025, 2026)])
        d = np.concatenate([picks[("wf", Y)].day.to_numpy() for Y in (2024, 2025, 2026)])
        ok = np.isfinite(v)
        s = pd.Series(np.nan_to_num(v), index=d).groupby(level=0).sum().reindex(alld, fill_value=0.0)
        w, l = v[ok & (v > 0)], v[ok & (v <= 0)]
        return dict(
            walk_forward={str(Y): dict(trades=int(np.isfinite(n2[("wf", Y)]).sum()), win=round(float((n2[("wf", Y)] > 0).sum() / max(np.isfinite(n2[("wf", Y)]).sum(), 1)), 4),
                                       net2=round(float(np.nansum(n2[("wf", Y)]))), net1=round(float(np.nansum(n1[("wf", Y)])))) for Y in WF},
            leave_one_year_out={str(Y): dict(trades=int(np.isfinite(n2[("lo", Y)]).sum()), win=round(float((n2[("lo", Y)] > 0).sum() / max(np.isfinite(n2[("lo", Y)]).sum(), 1)), 4),
                                             net2=round(float(np.nansum(n2[("lo", Y)])))) for Y in LO},
            y2024_26=dict(trades=int(ok.sum()), per_day=round(ok.sum() / len(alld), 2), win=round(float((v[ok] > 0).mean()), 4), net2=round(float(v[ok].sum())),
                          net1=round(float(sum(np.nansum(n1[("wf", Y)]) for Y in (2024, 2025, 2026)))), avg_win=round(float(w.mean()), 1) if len(w) else None,
                          avg_loss=round(float(l.mean()), 1) if len(l) else None, max_dd=round(RB.max_drawdown(s.to_numpy())), worst_day=round(float(s.min())),
                          sign_flip_p=round(RB.sign_flip_p(s.to_numpy()), 4), mc_floor=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0)["p_hit_floor"]))

    out = {"picks": {"removed": list(DONCHIAN), "by_proposer_2024_26": pd.concat([picks[("wf", Y)] for Y in (2024, 2025, 2026)]).strat.value_counts().to_dict()},
           "reference_R246_exit_on_these_picks": cell(0.15, 0.30, 30), "cells": {}}
    ref = out["reference_R246_exit_on_these_picks"]
    print("REFERENCE", ref["y2024_26"], {y: v["net2"] for y, v in ref["walk_forward"].items()}, {y: v["net2"] for y, v in ref["leave_one_year_out"].items()}, flush=True)
    ps, names = [], []
    for tg, st in PAIRS:
        for cap in CAPS:
            nm = cell_name(tg, st, cap)
            out["cells"][nm] = cell(st, tg, cap)
            ps.append(out["cells"][nm]["y2024_26"]["sign_flip_p"])
            names.append(nm)
    best = None
    for nm, q in zip(names, RB.bh(ps)):
        c = out["cells"][nm]
        y = c["y2024_26"]
        c["bh_q"] = round(float(q), 4)
        c["passes"] = bool(all(c["walk_forward"][str(Y)]["net2"] > 0 for Y in (2024, 2025, 2026)) and c["leave_one_year_out"]["2021"]["net2"] > 0
                           and c["leave_one_year_out"]["2022"]["net2"] > 0 and y["win"] >= WIN_BAR and y["max_dd"] <= ref["y2024_26"]["max_dd"] and q < 0.10)
        if c["passes"] and (best is None or y["net2"] > out["cells"][best]["y2024_26"]["net2"]):
            best = nm
        print(nm, y, {yy: v["net2"] for yy, v in c["walk_forward"].items()}, "LO21/22", c["leave_one_year_out"]["2021"]["net2"], c["leave_one_year_out"]["2022"]["net2"],
              "q", c["bh_q"], "PASS" if c["passes"] else "", flush=True)
    out["named_cell"] = best
    json.dump(out, open(RES / "small.json", "w"), indent=1, default=float)
    print("named cell:", best, "| picks by proposer:", out["picks"]["by_proposer_2024_26"])


if __name__ == "__main__":
    run()
