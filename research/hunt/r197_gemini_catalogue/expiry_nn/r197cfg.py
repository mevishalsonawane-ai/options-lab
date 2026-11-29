"""R197 (expiry + NN part) settings (PREREG.md): re-test Gemini's NIFTY expiry / lifecycle suite and its NN filter, 29 Nov 2026.

    R196 lists   ~/.cache/iraalgo/r196/r72_trades_<V>.parquet and R196's R29 tables ~/.cache/iraalgo/r196/r29 (2024-2026)
    2021-2023    ~/.cache/iraalgo/r197/lake (Drive copies) and R29 tables ~/.cache/iraalgo/r197/r29 (r29data.build)
    results      research/hunt/r197_gemini_catalogue/expiry_nn/results (aggregates only)

Signal source: the index (R72's five-index 5-minute breadth break; D6's NIFTY round-100 cross); only options are bought.
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
R196_DIR = ROOT / "research" / "hunt" / "r196_pr19_reproduce" / "r72"
for p in (ROOT, ROOT / "research", ROOT / "research" / "hunt" / "r29", ROOT / "research" / "hunt" / "r72",
          ROOT / "research" / "hunt" / "r195_pr19_forward", R196_DIR, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

R196_CACHE = Path(os.environ.get("R196_CACHE", "~/.cache/iraalgo/r196")).expanduser()
CACHE = Path(os.environ.get("R197_CACHE", "~/.cache/iraalgo/r197")).expanduser()
LAKE_NEW = Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser()   # Jul 2024 - 13 Nov 2026 (R195's join)
LAKE_OLD = CACHE / "lake"                                                   # Aug 2021 - Dec 2023 (Drive copies)
OUT_NEW, OUT_OLD = R196_CACHE / "r29", CACHE / "r29"
RESULTS = HERE / "results"
HOLDOUT_FLAG = RESULTS / "NN_HOLDOUT_READ"

LAST = date(2026, 11, 13)
EXT_FIRST, EXT_LAST = date(2022, 3, 1), date(2023, 12, 29)    # R72 extension (needs MIDCPNIFTY, from 31 Jan 2022)
D6_OLD = (date(2021, 8, 2), date(2023, 12, 29))
D6_NEW = (date(2024, 11, 21), LAST)

# Suite A periods
A_PERIODS = {
    "2022-03..2023-12": (EXT_FIRST, EXT_LAST),
    "2024-07..2026-10": (date(2024, 7, 1), date(2026, 10, 31)),
    "2026-11-01..13": (date(2026, 11, 1), LAST),
}
# Suite B splits
B_SPLITS = {
    "train": (date(2024, 7, 1), date(2025, 6, 30)),
    "val": (date(2025, 7, 1), date(2025, 12, 31)),
    "holdout": (date(2026, 1, 1), date(2026, 10, 31)),
    "nov": (date(2026, 11, 1), LAST),
}
NN_POOLS = ("A0", "B2x", "D", "F1", "FD", "B0")
A_LISTS = ("B0", "A0", "B2x", "F1")
DTE_BUCKETS = ("0", "1", "2", "3", "4+")
KEEP_QS = (0.0, 0.2, 0.4, 0.5, 0.6, 0.8)
SEEDS = (0, 1, 2)
BOOT = 2000
STRIKE_ITM = (2, 1, 0, -1, -2)
