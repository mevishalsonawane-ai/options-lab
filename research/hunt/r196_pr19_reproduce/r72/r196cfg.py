"""R196 (R72 part) settings (PREREG.md): reproduce PR 19's R72 Breadth Donchian claim on R29's simulator, 29 Nov 2026.

    lake     IRAALGO_LAKE (default ~/.cache/iraalgo/r186ext_nov/lake_joined, R195's join; ends 13 Nov 2026)
    tables   R29_OUT (default ~/.cache/iraalgo/r196/r29): R29's index / option tables, shared with the Liquidity part
    trades   ~/.cache/iraalgo/r196/r72_trades_<variant>.parquet (outside git)
    results  research/hunt/r196_pr19_reproduce/r72/results (aggregates only)

Signal source: the five indices' own 5-minute bars; only options are bought. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
CACHE = Path(os.environ.get("R196_CACHE", "~/.cache/iraalgo/r196")).expanduser()
os.environ.setdefault("IRAALGO_LAKE", str(Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser()))
os.environ.setdefault("R29_OUT", str(CACHE / "r29"))
for p in (ROOT, ROOT / "research", ROOT / "research" / "hunt" / "r29", ROOT / "research" / "hunt" / "r72",
          ROOT / "research" / "hunt" / "r195_pr19_forward", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import r29cfg as K29  # noqa: E402

LAST = date(2026, 11, 13)
K29.LAST_DAY = LAST                     # R29's loader stops at its own last day; the lake now runs to 13 Nov 2026
FIRST_SIGNAL = date(2024, 7, 1)
RESULTS = HERE / "results"

UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
EXEC = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
PERIODS = {
    "design_2024-07..2025-12": (date(2024, 7, 1), date(2025, 12, 31)),
    "2026-01..2026-10": (date(2026, 1, 1), date(2026, 10, 31)),
    "2026-11-01..13": (date(2026, 11, 1), LAST),
    "pr_window_2024-07..2026-10": (date(2024, 7, 1), date(2026, 10, 31)),
}
FIRST_ENTRY_ROW, LAST_ENTRY_ROW = 5, 355      # entry minutes 09:20 .. 15:10 (row m = 09:15 + m)
B2_LAST_ENTRY_ROW = 255                       # 13:30
MAX_PER_INDEX_DAY = 3
CAP_S1, CAP_B2 = 56_000.0, 50_000.0

INF = 1e18
# name: (stop_frac, lock_arm_rs, lock_gap_rs, trail_arm_frac, trail_gap_frac, target_frac, time_max_min) - R29 sim.simulate
EXITS = {
    "X1": (0.30, 1000.0, 500.0, INF, 0.0, INF, 60),
    "X4": (0.40, INF, 0.0, INF, 0.0, INF, 30),
    "H1": (0.30, INF, 0.0, INF, 0.0, 0.10, 30),
    "H2": (0.40, INF, 0.0, INF, 0.0, 0.10, 60),
    "H3": (0.30, INF, 0.0, INF, 0.0, 0.15, 30),
    "H4": (0.40, INF, 0.0, INF, 0.0, 0.15, 60),
    "H5": (0.30, INF, 0.0, INF, 0.0, 0.20, 45),
    "H6": (0.30, 500.0, 250.0, INF, 0.0, INF, 60),
    "H7": (0.20, INF, 0.0, INF, 0.0, 0.40, 30),       # R29 X3
    "H8": (0.25, INF, 0.0, 0.20, 0.15, INF, 90),      # R29 X2
}
# variant: (filters, exit, slot, no_expiry). filters: subset of {"str", "brk", "wick", "fk"}
F3 = ("str", "brk", "wick")
VARIANTS = {
    "A0": ((), "X4", "MS", False),
    "A1": (("str", "brk"), "X4", "MS", False),
    "A2": (F3, "X4", "MS", False),
    "A2n": (F3, "X4", "MS", True),
    "B0": ((), "X1", "MS", False),
    "B1": (("str", "brk"), "X1", "MS", False),
    "B2x": (F3, "X1", "MS", False),
    "C4": (F3, "X4", "S1", False),
    "C1": (F3, "X1", "S1", False),
    "D": (F3, "X1", "B2", False),
    "F4": (F3 + ("fk",), "X4", "MS", False),
    "FD": (F3 + ("fk",), "X1", "B2", False),
    **{f"H{i}": (F3, f"H{i}", "MS", False) for i in range(1, 9)},
    # Amendment A (post hoc): multi-slot with no per-index day cap
    "B1u": (("str", "brk"), "X1", "MSu", False),
    "B2xu": (F3, "X1", "MSu", False),
    # Amendment B (post hoc): the third-party report's FK variants
    "F1": (F3 + ("fk",), "X1", "MS", False),
    "F1s": (F3 + ("fk",), "X1", "S1", False),
}
