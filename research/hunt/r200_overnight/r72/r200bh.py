"""R200 R72 end of night (PREREG.md "Finalists"): Benjamini-Hochberg q over EVERY registry row (one-sided p of the
day-level t of sized - baseline; a row with no p counts as p = 1), then the finalists by the fixed rule:
  1. BH q <= 0.10;  2. beats its baseline in all three walk-forward years (2023, 2024, 2025: a year with no priced row,
  such as 2023 under the app's exit, is not beaten);  3. max drawdown no worse than the baseline's;  4. ranked by the
  pooled day-level t (ties: sizing before skip, then the smaller drawdown ratio). At most 3. Only `eligible` rows (not
  the 3-lot sizing, which needs Boss's lots setting at 3 or more).
Writes registry_bh.csv (the registry plus q; the registry itself is never rewritten) and finalists.json.
Plain-English notes, 30 Nov 2026.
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
import r200run as R  # noqa: E402

USE_ORDER = {"size3": 0, "size4": 1, "sizeh": 2, "skip3": 3, "skip4": 4}


def table() -> pd.DataFrame:
    r = pd.read_csv(R.REGISTRY)
    p = [float(x) if np.isfinite(x) else 1.0 for x in r["p_one_sided"].astype(float)]
    r["bh_q"] = R.M.bh(p)
    r["c1_q"] = r["bh_q"] <= 0.10
    yrs = np.column_stack([(r[f"d{y}"].astype(float) > 0) & (r[f"rows{y}"].astype(float) > 0) for y in R.YEARS])
    r["c2_all_years"] = yrs.all(axis=1)
    r["c3_dd"] = r["sys_dd"].astype(float) <= r["base_dd"].astype(float)
    r["eligible_b"] = r["eligible"].astype(str).str.lower() == "true"
    r["finalist_ok"] = r["c1_q"] & r["c2_all_years"] & r["c3_dd"] & r["eligible_b"]
    return r


def finalists(r: pd.DataFrame) -> pd.DataFrame:
    ok = r[r["finalist_ok"]].copy()
    ok["_u"] = ok["use"].map(USE_ORDER).fillna(9)
    ok["_ddr"] = ok["sys_dd"].astype(float) / ok["base_dd"].astype(float)
    return ok.sort_values(["day_t", "_u", "_ddr"], ascending=[False, True, True]).head(3)


def recipe(row) -> dict:
    sid = row["variant_id"].split("|")[0]
    R.all_specs()
    spec = R.SPECS.get(sid)
    rec = dict(variant_id=row["variant_id"], description=row["description"],
               entry_point="python3 research/hunt/r200_overnight/r72/r200final.py",
               args=["--spec", row["variant_id"], "--score-rows", "<parquet of R199 R72 dataset rows dated 2026>",
                     "--out", "<out>.json", "--allow-holdout"],
               python_api="r200final.score(hist=r200data.load(), rows=<2026 rows with new features>, "
                          f"variant='{row['variant_id']}', test_start='2026-01-01')",
               train="every row of r200data.load() (pre-2026) dated before R199's cutoff for 1 Jan 2026 "
                     "(5 trading days embargo); the inner validation slice = the last 20% of the training days",
               exit=row["exit"], exit_column=R.EXITS.get(row["exit"]),
               baseline="every 2026 row at the variant's average lots, same exit")
    if spec is not None:
        rec["spec"] = dict(model=spec.model, label=spec.label, features=spec.feats, split=spec.split)
        if spec.model.startswith("RANK:"):
            rec["spec"] = dict(model="rank average of the members' percentiles within their own training scores",
                               members=[dict(id=c, model=R.SPECS[c].model, label=R.SPECS[c].label,
                                             features=R.SPECS[c].feats, split=R.SPECS[c].split)
                                        for c in spec.model[5:].split("+")])
    rec["new_features"] = ("built by r200final.py when the rows lack them (r200data.build_new_features over the full "
                           "dataset + dropped candidates and the lake minutes, so early-2026 rows see their 20 prior days)")
    rec["lots"] = {"size3": "1 lot below the training scores' lower third, else 2",
                   "size4": "1 lot below the lower quarter, else 2", "sizeh": "1 lot below the median, else 2",
                   "skip3": "0 below the lower third, else 2"}.get(row["use"], row["use"])
    rec["verified"] = "verify.json: the recipe pointed at 2025 reproduces the 2025 fold's scores and lots exactly"
    rec["walk_forward"] = {k: row[k] for k in ("d2023", "d2024", "d2025", "sys_net", "base_net", "sys_pf", "base_pf",
                                               "sys_dd", "base_dd", "day_t", "p_one_sided", "bh_q", "auc", "auc_lo",
                                               "auc_hi")}
    return rec


def main():
    r = table()
    r.drop(columns=["eligible_b"]).to_csv(HERE / "registry_bh.csv", index=False)
    f = finalists(r)
    out = dict(written=datetime.now(timezone.utc).isoformat(), arm="r72", registry_rows=int(len(r)),
               rule="PREREG.md: q <= 0.10, all three years beaten, DD no worse, ranked by day t (at most 3)",
               rows_meeting_1_to_3=int(r["finalist_ok"].sum()),
               finalists=[recipe(x) for _, x in f.iterrows()])
    if not len(f):
        out["result"] = "none: no registry row met rules 1 - 3"
    (HERE / "finalists.json").write_text(json.dumps(out, indent=1, default=lambda x: None if x != x else str(x)))
    print(len(r), "rows;", int(r["c1_q"].sum()), "with q <= 0.10;", int(r["finalist_ok"].sum()), "meet 1-3")
    cols = ["variant_id", "d2023", "d2024", "d2025", "day_t", "bh_q", "sys_dd", "base_dd", "auc", "finalist_ok"]
    print(r.sort_values("day_t", ascending=False)[cols].head(15).to_string())
    print("finalists:", [x["variant_id"] for x in out["finalists"]])
    (HERE / "top_by_t.md").write_text(markdown(r))


def _m(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return ""
    return "" if x != x else f"{x:,.0f}"


def markdown(r: pd.DataFrame, n: int = 15) -> str:
    """The top rows by pooled day t, as a markdown table (pasted into summary.md)."""
    lines = ["| # | variant | 2023 | 2024 | 2025 | pooled sys / base | PF s / b | DD s / b | day t | q | AUC [95%] | meets 1-3 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    top = r.sort_values("day_t", ascending=False).head(n)
    for k, (_, x) in enumerate(top.iterrows(), 1):
        auc = f"{x['auc']:.3f} [{x['auc_lo']:.3f}, {x['auc_hi']:.3f}]" if x["auc"] == x["auc"] else ""
        vid = str(x["variant_id"]).replace("|", " / ")
        lines.append(f"| {k} | {vid} | {_m(x['d2023'])} | {_m(x['d2024'])} | {_m(x['d2025'])} | "
                     f"{_m(x['sys_net'])} / {_m(x['base_net'])} | {x['sys_pf']} / {x['base_pf']} | "
                     f"{_m(x['sys_dd'])} / {_m(x['base_dd'])} | {x['day_t']:.2f} | {x['bh_q']:.3f} | {auc} | "
                     f"{'yes' if x['finalist_ok'] else 'no'} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
