"""R200 R72 honesty checks on the registry's top rows (no new variant, nothing chosen from them):
  1. a placebo null: 200 random scores per (use, exit), the same money test -> the share of random draws whose day t
     reaches each top row's t (an empirical p that keeps the real nets, days and lot shares);
  2. a Newey-West (HAC, 10 trading days) day-level t for the top rows, since scores drift slowly from day to day and the
     plain t treats days as independent.
Writes checks.json. Rows only from r200data.load() (no 2026 row). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200run as R  # noqa: E402

D = R.D


def hac_t(day, diff, lag=10) -> float:
    s = pd.Series(np.asarray(diff, float), index=pd.to_datetime(pd.Series(day)).values).groupby(level=0).sum()
    x = s.values - s.values.mean()
    n = len(x)
    v = (x @ x) / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * (x[k:] @ x[:-k]) / n
    return float(s.values.mean() / np.sqrt(v / n))


def per_year_diff(df, sc, use, exit_):
    net_all = df[R.EXITS[exit_]].astype(float).values
    days, diffs = [], []
    for y in R.YEARS:
        te, pct = sc[y]["te_idx"], R._rank_pct(sc[y]["tr_score"], sc[y]["te_score"])
        lots = R.lots_for(use, pct)
        net = net_all[te]
        ok = np.isfinite(net)
        if not ok.any():
            continue
        days.append(df["day"].values[te][ok])
        diffs.append(net[ok] * (lots[ok] - lots[ok].mean()))
    return np.concatenate(days), np.concatenate(diffs)


def main(top_n=12, draws=200):
    df = D.load()
    R.all_specs()
    reg = pd.read_csv(HERE / "registry_bh.csv")
    lot_uses = ["size3", "skip3", "size4", "sizeh", "skip4", "size123"]
    lots_rows = reg[reg["use"].isin(lot_uses)].sort_values("day_t", ascending=False).head(top_n)
    out = {"placebo": {}, "rows": []}
    rng = np.random.default_rng(200)
    null = {}
    for (use, ex) in sorted({(u, e) for u, e in zip(lots_rows["use"], lots_rows["exit"])}):
        ts = []
        net_all = df[R.EXITS[ex]].astype(float).values
        yrs = pd.to_datetime(df["day"]).dt.year.values
        for _ in range(draws):
            dd, ff = [], []
            for y in R.YEARS:
                m = np.flatnonzero((yrs == y) & np.isfinite(net_all))
                if not len(m):
                    continue
                lots = R.lots_for(use, rng.random(len(m)))
                dd.append(df["day"].values[m])
                ff.append(net_all[m] * (lots - lots.mean()))
            ts.append(R.M.day_t(np.concatenate(dd), np.concatenate(ff))["t"])
        null[(use, ex)] = np.array(ts, float)
        out["placebo"][f"{use}|{ex}"] = dict(draws=draws, mean_t=round(float(np.mean(ts)), 3),
                                             sd_t=round(float(np.std(ts)), 3),
                                             q95=round(float(np.quantile(ts, 0.95)), 3),
                                             max=round(float(np.max(ts)), 3))
    for _, r in lots_rows.iterrows():
        sid = r["variant_id"].split("|")[0]
        sc = R.score_spec(df, R.SPECS[sid])
        d, f = per_year_diff(df, sc, r["use"], r["exit"])
        nl = null[(r["use"], r["exit"])]
        out["rows"].append(dict(variant_id=r["variant_id"], day_t=r["day_t"], hac10_t=round(hac_t(d, f, 10), 3),
                                hac20_t=round(hac_t(d, f, 20), 3),
                                placebo_share_ge=round(float((nl >= r["day_t"]).mean()), 4)))
        print(out["rows"][-1], flush=True)
    (HERE / "checks.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out["placebo"], indent=1))


if __name__ == "__main__":
    main()
