"""R206 settings (PREREG.md and its Amendment A): enhancing R52 "Open outside value".

    dataset   ~/.cache/iraalgo/r206/r52_dataset.parquet (+ r52_paths.npz, twin_pool.parquet): outside git
    results   research/hunt/r206_r52_enhance/results (small JSON only), registry.csv, finalists.json

`load()` is the one loader of the search: it drops every row dated 2026 or later (the locked holdout), so no search step can
read 2026. Pure: paths, constants and the loader. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HUNT = ROOT / "research" / "hunt"
CACHE = Path("~/.cache/iraalgo").expanduser()
OUT = Path(os.environ.get("R206_OUT", str(CACHE / "r206"))).expanduser()
DATASET = OUT / "r52_dataset.parquet"
PATHS = OUT / "r52_paths.npz"              # option paths of the rows before 2026 only
PATHS_HOLDOUT = OUT / "r52_paths_2026.npz"  # 2026 rows' paths, apart (never opened by the search)
POOL = OUT / "twin_pool.parquet"
RESULTS = HERE / "results"
REGISTRY = HERE / "registry.csv"
FINALISTS = HERE / "finalists.json"

for p in (ROOT, ROOT / "research", HERE, HUNT / "r199_ml_signals" / "data", HUNT / "h37", HUNT / "r29",
          HUNT / "r197_gemini_catalogue" / "expiry_nn", HUNT / "r195_pr19_forward"):
    if str(p) not in sys.path:
        sys.path.append(str(p))

FIRST, LAST = date(2021, 8, 1), date(2026, 11, 13)
HOLDOUT_FROM = date(2026, 1, 1)
TEST_YEARS = (2023, 2024, 2025)
EMBARGO = 5

UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0}
BSE = {"SENSEX"}
N = 375
SIG_ROW = 4              # the first 5-minute bar's last minute (09:19); decided on its close
ENTRY_ROW = 5            # 09:20: the first fill minute (fills up to 09:22, OovArm.LAST_FILL)
FILL_ROWS = 3
SQ_ROW = 355             # 15:10
ROW_1515 = 360
TICK = 0.05

# The eras' R29 option tables (Amendment A)
ERA_DIRS = {"a": CACHE / "r199" / "liq" / "seg_a", "b": CACHE / "r199" / "liq" / "seg_b", "c": CACHE / "r196"}
ERA_B_FROM, ERA_C_FROM = date(2024, 1, 1), date(2024, 7, 1)


def era_of(d: date) -> str:
    return "a" if d < ERA_B_FROM else ("b" if d < ERA_C_FROM else "c")


# ------------------------------------------------------------------------------------------------ the loader
def drop_holdout(df: pd.DataFrame) -> pd.DataFrame:
    """Every row dated 2026 or later dropped (the locked holdout is never read by the search)."""
    d = pd.to_datetime(df["day"]).dt.date
    return df.loc[d < HOLDOUT_FROM].reset_index(drop=True)


def load(path: Path | None = None, with_paths: bool = False):
    """The search's dataset: rows before 2026 only (and their option paths if asked: (n, 5, 375) float32 aligned)."""
    df = pd.read_parquet(path or DATASET, filters=[("day", "<", HOLDOUT_FROM)])
    df["day"] = pd.to_datetime(df.day).dt.date
    keep = np.array([d < HOLDOUT_FROM for d in df.day])
    out = df.loc[keep].reset_index(drop=True)
    assert all(d < HOLDOUT_FROM for d in out.day)
    if not with_paths:
        return out
    z = np.load(PATHS)
    ids = z["row_id"]
    assert not set(out.row_id) - set(int(x) for x in ids)
    pos = {int(r): i for i, r in enumerate(ids)}
    P = z["P"][[pos[int(r)] for r in out.row_id]]
    return out, P
