"""R230 agent evaluation (PREREG.md): walk-forward cell choice, the eight tests' numbers, at 1x and 2x.

    python3 -I research/ai_trader/r230eval.py wf            # 2024 / 2025 with walk-forward-chosen cells -> results/agent_wf.json
    python3 -I research/ai_trader/r230eval.py twins         # 200 random-entry twins of the chosen 2024-25 series (slow)
    python3 -I research/ai_trader/r230eval.py holdout       # the cell chosen on 2023-25, on the 2026 holdout (after models holdout)

Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "validation"))
import r230data as DA  # noqa: E402
import r230agent as AG  # noqa: E402
import robust as RB  # noqa: E402

RES = HERE / "results"
CELLS = [f"d{d}_q{q}" for d in AG.DS for q in AG.QS]


def trades(year, cell, cost) -> pd.DataFrame:
    f = DA.C / f"agent_{year}_{cell}_{cost}.parquet"
    return pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["day", "net"])


def year_net(year, cell, cost="2x") -> float:
    return float(trades(year, cell, cost).net.sum())


def choose(test_year: int) -> str:
    """The best 2x net over every earlier walk-forward year (2023 .. test_year - 1)."""
    prior = [y for y in (2023, 2024, 2025) if y < test_year]
    return max(CELLS, key=lambda c: sum(year_net(y, c) for y in prior))


def neighbours(cell: str) -> list[str]:
    d, q = cell[1:].split("_q")
    di, qi = [str(x) for x in AG.DS].index(d), list(AG.QS).index(q)
    out = []
    for a, b in ((di - 1, qi), (di + 1, qi), (di, qi - 1), (di, qi + 1)):
        if 0 <= a < 3 and 0 <= b < 3:
            out.append(f"d{AG.DS[a]}_q{AG.QS[b]}")
    return out


def all_days(years) -> np.ndarray:
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["day", "year"])
    return np.sort(rows[rows.year.isin(years)].day.unique())


def series(parts: list[pd.DataFrame], days) -> pd.Series:
    t = pd.concat(parts) if parts else pd.DataFrame(columns=["day", "net"])
    return t.groupby("day").net.sum().reindex(days, fill_value=0.0)


def wf():
    out = {"chosen": {}, "cells": {}}
    for y in (2024, 2025):
        out["chosen"][str(y)] = choose(y)
    for c in CELLS:
        out["cells"][c] = {str(y): {k: dict(net=round(year_net(y, c, k)), trades=len(trades(y, c, k)))
                                    for k in ("1x", "2x")} for y in (2023, 2024, 2025)}
    days = all_days([2024, 2025])
    for cost in ("1x", "2x"):
        parts = [trades(y, out["chosen"][str(y)], cost) for y in (2024, 2025)]
        t = pd.concat(parts)
        s = series(parts, days)
        st = RB.stats(t.net.to_numpy(), t.day.to_numpy())
        out[cost] = dict(stats=st, by_year={str(y): round(float(p.net.sum())) for y, p in zip((2024, 2025), parts)},
                         win=round(float((t.net > 0).mean()), 4), trades=int(len(t)), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                         mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    # BH over the 9 cells on 2024-25 (each cell's own day series, 2x)
    ps = []
    for c in CELLS:
        s = series([trades(y, c, "2x") for y in (2024, 2025)], days)
        ps.append(RB.sign_flip_p(s.to_numpy()))
    q = RB.bh(ps)
    out["bh_2x_2024_25"] = {c: dict(p=round(float(p), 4), q=round(float(qq), 4)) for c, p, qq in zip(CELLS, ps, q)}
    out["neighbours_2x_2024_25"] = {y: {n: round(year_net(2024, n) + year_net(2025, n)) for n in neighbours(c)}
                                    for y, c in out["chosen"].items()}
    json.dump(out, open(RES / "agent_wf.json", "w"), indent=1, default=float)
    print(json.dumps({k: v for k, v in out.items() if k != "cells"}, indent=1, default=float))


def twins_run(n=200):
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    ch = json.load(open(RES / "agent_wf.json"))["chosen"]
    paths = AG.Paths()
    real, tw = 0.0, np.zeros(n)
    for y in (2024, 2025):
        t = trades(y, ch[str(y)], "2x")
        real += float(t.net.sum())
        tw += np.array(AG.twins(t, rows[rows.year == y], paths, "2x", n=n, seed=7 + y))
    p = RB.twin_p(real, tw)
    res = dict(real=round(real), twins_median=round(float(np.median(tw))), twins_p95=round(float(np.percentile(tw, 95))),
               twin_p=round(float(p), 4), n=n)
    json.dump(res, open(RES / "agent_twins.json", "w"), indent=1)
    print(res)


def holdout():
    """The walk-forward-chosen cell on 2026 (run once on 9 Dec 2026 -> results/agent_holdout.json). Its p_big30 cut is
    the same quantile of the holdout model's own training predictions (the same fixed LightGBM settings and seed)."""
    import r230models as MO
    cell = choose(2026)
    d_, q = cell[1:].split("_q")
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    pred = pd.read_parquet(DA.C / "preds_holdout.parquet")
    R = MO.load()
    cols = MO.features(R) + ["und_id"]
    tr = R[(R.day <= MO.HOLD_TRAIN_TO.toordinal()) & R.y_big30.notna()]
    _, p_in, _ = MO.fit_predict(tr, tr.iloc[:5], "y_big30", cols, "lgb")
    thr = float(np.quantile(p_in, float(q)))
    paths, out = AG.Paths(), {"cell": cell, "threshold": thr}
    days = np.sort(rows[rows.year == 2026].day.unique())
    for cost in ("1x", "2x"):
        t = AG.simulate_cands(AG.decide(pred, float(d_), thr, rows), paths, cost)
        t.to_parquet(DA.C / f"agent_2026_{cell}_{cost}.parquet")
        s = t.groupby("day").net.sum().reindex(days, fill_value=0.0)
        out[cost] = dict(stats=RB.stats(t.net.to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                         mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    json.dump(out, open(RES / "agent_holdout.json", "w"), indent=1, default=float)
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    {"wf": wf, "twins": twins_run, "holdout": holdout}[sys.argv[1]]()
