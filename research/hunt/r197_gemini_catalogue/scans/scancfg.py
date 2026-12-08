"""R197 scans settings (PREREG.md): Gemini's suites 5 (Bollinger 6-kill test), 6 (ORB / Dual Thrust scans) and 7 (regime and
order-flow audit), re-tested on R29's simulator. 29 Nov 2026.

    lake     IRAALGO_LAKE (default ~/.cache/iraalgo/r186ext_nov/lake_joined; ends 13 Nov 2026)
    tables   R29_OUT (default ~/.cache/iraalgo/r196/r29): R196's R29 index / option tables (reused, not rebuilt)
    caches   ~/.cache/iraalgo/r197_scans (flow grids, candidate caches; outside git)
    results  research/hunt/r197_gemini_catalogue/scans/results (aggregates only)

Signal source: the index's own bars; only options are bought (suite 7's flow-only arm is the labelled exception).
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
R196 = ROOT / "research" / "hunt" / "r196_pr19_reproduce" / "r72"
for p in (R196, HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import r196cfg as K196  # noqa: E402  (sets the lake / R29 paths, LAST_DAY = 13 Nov 2026)

K29 = K196.K29
CACHE = Path(os.environ.get("R197_CACHE", "~/.cache/iraalgo/r197_scans")).expanduser()
R196_CACHE = K196.CACHE
LAKE = K29.LAKE
RESULTS = HERE / "results"
HOLDOUT_FLAG = RESULTS / "HOLDOUT_READS"
LAST = K196.LAST
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
STEP = K29.STEP
SEED = 197

# suites 5 / 6
P56 = {
    "design": (date(2024, 7, 1), date(2025, 12, 31)),
    "holdout": (date(2026, 1, 1), date(2026, 10, 31)),
    "full": (date(2024, 7, 1), date(2026, 10, 31)),
    "oos_nov": (date(2026, 11, 1), LAST),
}
# suite 7
P7 = {
    "design": (date(2024, 11, 1), date(2025, 12, 31)),
    "holdout": (date(2026, 1, 1), date(2026, 10, 31)),
    "full": (date(2024, 11, 1), date(2026, 10, 31)),
    "oos_nov": (date(2026, 11, 1), LAST),
}
FIRST_ENTRY_ROW, LAST_ENTRY_ROW = 5, 355
MAX_PER_INDEX_DAY = 3
EXITS = {k: K196.EXITS[k] for k in ("X1", "X4")}

# suite 5
BB_LEN, BB_MULT = 25, 2.25
BB_LENS = (10, 15, 20, 25, 30, 35, 40)
BB_MULTS = (1.50, 1.75, 2.00, 2.25, 2.50, 2.75, 3.00)
COST_KS = (1, 2, 3)
N_TWINS = 100

# suite 6 screen
SCREEN_PF, SCREEN_T, SCREEN_DD = 1.30, 2.0, 40_000.0
BH_Q = 0.10
ORB_POINTS = {u: 40.0 * STEP[u] / 100.0 for u in UNDS}       # BANKNIFTY / SENSEX 40, NIFTY / FINNIFTY 20, MIDCPNIFTY 10
ORB_LAST_BAR = 56                                            # bar labelled 13:55 (bar b starts 09:15 + 5b)
ORB_SQ_ROW = 355                                             # 15:10 square-off
ORB_RANGES = (15, 30, 50)                                    # minutes: 09:15 .. 09:30 / 09:45 / 10:05 (the app's 10:00 bar)
DT_NS = (2, 4)
DT_KS = (0.3, 0.5, 0.7)
DT_FIRST_SIG, DT_LAST_SIG = 5, 315                           # signal minutes 09:20 .. 14:30

# suite 7
FLOW_OFFSETS = 2
FLOW_WIN = 15
FLOW_THETAS = (0.10, 0.20, 0.30)
FLOW_FIRST_SIG, FLOW_LAST_SIG = 15, 315                      # 09:30 .. 14:30
SO_FAR_ROW = 105                                             # 11:00: the so-far thresholds' minute
R72_VARIANTS = ("A0", "D", "B2x", "F1", "F1s", "FD")
LIQ_VARIANTS = ("A", "FK")
