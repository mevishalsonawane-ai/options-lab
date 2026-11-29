"""R200 R72 finalist checks before the hand-back (no new variant, nothing chosen here):
  1. recipe parity: r200final.score() pointed at 2025 (history = rows before 2025) reproduces the 2025 walk-forward fold's
     scores and lots of each finalist exactly, so the holdout recipe leaves nothing open;
  2. the finalist's score under every exit and its money split by index and side (2023 - 2025).
Writes verify.json. Rows only from r200data.load() (no 2026 row). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200final as FIN  # noqa: E402
import r200run as R  # noqa: E402

D = R.D


def main():
    fin = json.loads((HERE / "finalists.json").read_text())["finalists"]
    df = D.load()
    R.all_specs()
    out = []
    for f in fin:
        vid = f["variant_id"]
        sid, use, ex = vid.split("|")
        sc = R.score_spec(df, R.SPECS[sid])
        wf = sc[2025]
        hist = df[df["day"] < pd.Timestamp("2025-01-01")]
        rows = df[pd.to_datetime(df["day"]).dt.year == 2025]
        s = FIN.score(hist, rows, vid, test_start="2025-01-01")
        maxdiff = float(np.nanmax(np.abs(s["score"].values - wf["te_score"])))
        lots_same = bool(np.array_equal(s["lots"].values, R.lots_for(use, R._rank_pct(wf["tr_score"], wf["te_score"]))))
        res = dict(variant_id=vid, parity_2025_max_abs_score_diff=maxdiff, parity_2025_lots_equal=lots_same,
                   exits={}, by_index={}, by_side={})
        for e in R.EXITS:
            m = R.money_lots(df, sc, use, e)
            res["exits"][e] = {k: m.get(k) for k in ("d2023", "d2024", "d2025", "day_t", "sys_dd", "base_dd")}
        net_all = df[R.EXITS[ex]].astype(float).values
        parts = []
        for y in R.YEARS:
            te = sc[y]["te_idx"]
            lots = R.lots_for(use, R._rank_pct(sc[y]["tr_score"], sc[y]["te_score"]))
            parts.append(pd.DataFrame(dict(und=df["und"].values[te], side=df["side"].values[te], year=y,
                                           diff=net_all[te] * (lots - lots.mean()), one=(lots < 2))))
        p = pd.concat(parts)
        res["by_index"] = p.groupby("und")["diff"].sum().round(0).to_dict()
        res["by_side"] = p.groupby("side")["diff"].sum().round(0).to_dict()
        res["one_lot_share_by_year"] = p.groupby("year")["one"].mean().round(3).to_dict()
        out.append(res)
        print(json.dumps(res, default=str), flush=True)
    (HERE / "verify.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
