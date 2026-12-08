"""R200 Liquidity: the end-of-night step (PREREG.md "Finalists"). Reads registry.csv (never edits it), computes
Benjamini-Hochberg q across ALL its rows (a row with no p, e.g. a variant identical to its baseline, counts as p = 1),
writes registry_bh.csv beside it, and picks at most 3 finalists by the frozen rule:
  1. BH q <= 0.10; 2. system beats baseline in 2023, 2024 and 2025 (a year with no rows is not beaten);
  3. system max DD <= baseline max DD; 4. ranked by the pooled day-level t. One row per variant id.
Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "r199_ml_signals" / "models"))
import r199models as M  # noqa: E402


def with_q(reg: pd.DataFrame) -> pd.DataFrame:
    out = reg.copy()
    p = out["p_one_sided"].astype(float).fillna(1.0).tolist()
    out["bh_q"] = M.bh(p)
    return out


def finalists(reg: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    r = with_q(reg)
    yrs = r[["d2023", "d2024", "d2025"]].astype(float)
    ok = (r["bh_q"] <= 0.10) & (yrs > 0).all(axis=1) & (r["sys_dd"].astype(float) <= r["base_dd"].astype(float))
    # Exact ties in t (a skip use has the same day t as its sizing twin by construction) go to the sizing use, listed
    # first in PREREG.md's uses, then to the variant id.
    c = r[ok].assign(_size=(r["use"] != "size").astype(int)).sort_values(["day_t", "_size", "variant_id"],
                                                                          ascending=[False, True, True], kind="stable")
    return c.drop_duplicates("variant_id").head(k).drop(columns="_size")


if __name__ == "__main__":
    reg = pd.read_csv(HERE / "registry.csv")
    r = with_q(reg)
    r.to_csv(HERE / "registry_bh.csv", index=False)
    print("rows", len(r), "variants", r["variant_id"].nunique())
    cols = ["variant_id", "exit", "d2023", "d2024", "d2025", "sys_net", "base_net", "sys_dd", "base_dd", "day_t", "bh_q",
            "auc", "auc_lo"]
    print(r.sort_values("day_t", ascending=False)[cols].head(25).to_string())
    f = finalists(reg)
    print("finalists:")
    print(f[cols].to_string() if len(f) else "none")
