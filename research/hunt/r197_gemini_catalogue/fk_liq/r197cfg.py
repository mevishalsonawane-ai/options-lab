"""R197 (fk_liq) settings (PREREG.md): re-testing Gemini's FK robustness suite and Liquidity full book audit, 29 Nov 2026.

Reuses R196's modules (research/hunt/r196_pr19_reproduce/{r72,liq}) and through them R29's simulator, fills and charges.
R196's cfg modules set the lake / R29 paths at import, so this file imports them first. R197's own tables go to
R197_OUT (default ~/.cache/iraalgo/r197), never git. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
R196 = ROOT / "research" / "hunt" / "r196_pr19_reproduce"
for p in (R196 / "r72", R196 / "liq", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import liq196cfg as KL  # noqa: E402  (sets IRAALGO_LAKE / R29_OUT and R29's paths)
import r196cfg as K72  # noqa: E402

OUT = Path(os.environ.get("R197_OUT", "~/.cache/iraalgo/r197")).expanduser()
RESULTS = HERE / "results"

FIRST = date(2024, 7, 1)
LAST = date(2026, 11, 13)
PERIODS = {
    "design": (date(2024, 7, 1), date(2025, 12, 31)),
    "jan_oct_2026": (date(2026, 1, 1), date(2026, 10, 31)),
    "nov_2026": (date(2026, 11, 1), date(2026, 11, 13)),
    "jul24_oct26": (date(2024, 7, 1), date(2026, 10, 31)),
}
# PREREG: six anchored walk-forward quarters (October 2026 folded into Q6), then a 7th step for 1 - 13 Nov 2026
QUARTERS = [
    ("Q1 Apr-Jun 25", date(2025, 4, 1), date(2025, 6, 30)),
    ("Q2 Jul-Sep 25", date(2025, 7, 1), date(2025, 9, 30)),
    ("Q3 Oct-Dec 25", date(2025, 10, 1), date(2025, 12, 31)),
    ("Q4 Jan-Mar 26", date(2026, 1, 1), date(2026, 3, 31)),
    ("Q5 Apr-Jun 26", date(2026, 4, 1), date(2026, 6, 30)),
    ("Q6 Jul-Oct 26", date(2026, 7, 1), date(2026, 10, 31)),
]
NOV_STEP = ("Nov 1-13 26", date(2026, 11, 1), date(2026, 11, 13))

WINDOWS = (20, 30, 45, 60)
THRESHOLDS = tuple(round(0.40 + 0.05 * i, 2) for i in range(13))     # 0.40 .. 1.00
FIXED = {"LIQ": (30, 0.60), "R72": (30, 0.70)}                         # PR 19 / Gemini
MIN_TRAIN_TRADES = 30
TIEBREAKS = ("liq", "r72", "fk")
DAY_LAST_ROW = 255                 # 13:30 (R196 combine: entries until 13:30)
CAP_R72 = 56_000.0                 # R196 S1
MAX_PER_INDEX_DAY = 3

# Suite 3: the 10 charts (R196 BOOKS, PREREG order) and the 5 extension books
BOOKS10 = ("FIN30", "MID15", "NIFTY15", "SENSEX15", "BN15", "FIN5", "MID5", "NIFTY5", "SENSEX5", "BN5")
EXTRA_BOOKS = {"FIN15": ("FINNIFTY", 15), "MID30": ("MIDCPNIFTY", 30), "NIFTY30": ("NIFTY", 30),
               "SENSEX30": ("SENSEX", 30), "BN30": ("BANKNIFTY", 30)}
ALL_BOOKS = {**{b: KL.BOOKS[b] for b in BOOKS10}, **EXTRA_BOOKS}
NOON_ROW = 165                     # 12:00 entry minute
OI_LOOKBACK = 30
DTE_MIN = 3
FILTERS = ("wick", "subhl", "body", "strad_exp", "strad_dec", "ema", "oi", "dte", "morning", "afternoon", "ltf5", "htf")
BH_Q = 0.10
