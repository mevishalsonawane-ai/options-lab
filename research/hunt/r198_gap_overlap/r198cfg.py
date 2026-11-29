"""R198 settings (PREREG.md): paths to R196's two parts (imported unchanged), R29's engine and our own cache.

    trade lists  R198_GAP_OUT (default ~/.cache/iraalgo/r198_gap): Liquidity lists with the exit minute (outside git)
    results      research/hunt/r198_gap_overlap/results (aggregates only)

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R196 = ROOT / "research" / "hunt" / "r196_pr19_reproduce"
for p in (R196 / "liq", R196 / "r72", R196 / "combine", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import liq196cfg as LK  # noqa: E402  (sets the lake / R29 paths, h4 and R29 on sys.path)
import r196cfg as RK  # noqa: E402  (R72 part: r72 / r195 on sys.path)

K29 = RK.K29
OUT = Path(os.environ.get("R198_GAP_OUT", "~/.cache/iraalgo/r198_gap")).expanduser()
R196_TRADES = RK.CACHE
RESULTS = HERE / "results"

CLAIM = (date(2024, 7, 1), date(2026, 10, 31))            # PR 19's window
NOV24 = date(2024, 11, 28)                                 # the period-start sensitivity (new lot regime)
PERIODS = {"Jul 2024 - Dec 2025": (date(2024, 7, 1), date(2025, 12, 31)),
           "Jan - Oct 2026": (date(2026, 1, 1), date(2026, 10, 31)),
           "1 - 13 Nov 2026": (date(2026, 11, 1), date(2026, 11, 13))}
PR19 = {   # PR 19's claims (code comments), Jul 2024 - Oct 2026, 1x
    "R72": dict(trades=None, win=None, net=211_404, pf=1.48),
    "LIQ": dict(trades=292, win=0.688, net=120_233, pf=1.90),
}
LAST_ENTRY_ROW = 255                                       # 13:30 (PR 19's B2-50k sizing)
BUDGET = {"R72": (40_000.0, 2), "LIQ": (50_000.0, 5)}
