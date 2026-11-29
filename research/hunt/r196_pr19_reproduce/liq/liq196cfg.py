"""R196 (Liquidity) settings (PREREG.md): rebuilding PR 19's UP-3 Liquidity 15+5 claim, 29 Nov 2026.

Reuses R29's lake readers, option tables and trade simulator (research/hunt/r29), pointed at the joined lake that ends on
13 Nov 2026, and h4's port of LiquidityRules.kt (research/hunt/h4/comps.py). Built tables and trade lists live in
R196_OUT (default ~/.cache/iraalgo/r196), never in git. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = Path(os.environ.get("R196_OUT", "~/.cache/iraalgo/r196")).expanduser()
LAKE = Path(os.environ.get("R196_LAKE", "~/.cache/iraalgo/r186ext_nov/lake_joined")).expanduser()
# R29's modules read these at import: point them at the joined lake and at our own cache
os.environ.setdefault("IRAALGO_LAKE", str(LAKE))
os.environ.setdefault("R29_OUT", str(OUT / "r29"))
for p in (ROOT, ROOT / "research", ROOT / "research" / "hunt" / "r29", ROOT / "research" / "hunt" / "h4", HERE):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import r29cfg as K29  # noqa: E402

K29.LAST_DAY = date(2026, 11, 13)        # the lake's last day (R29 stopped at 12 Oct 2026)
RESULTS = HERE / "results"

FIRST_TRADE = date(2024, 7, 1)
HIST_FROM = date(2024, 6, 20)            # candles before the first trade day feed the levels
LAST = date(2026, 11, 13)
PERIODS = {                              # PREREG "Periods"
    "design": (date(2024, 7, 1), date(2025, 12, 31)),
    "holdout": (date(2026, 1, 1), date(2026, 10, 31)),
    "post": (date(2026, 11, 1), date(2026, 11, 13)),
    "claim": (date(2024, 7, 1), date(2026, 10, 31)),      # PR 19's whole window (design + holdout)
    "all": (date(2024, 7, 1), date(2026, 11, 13)),
}

UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0}   # strikeStepEx
IDX_STOP = {"NIFTY": 15.0, "FINNIFTY": 15.0, "MIDCPNIFTY": 8.0, "SENSEX": 50.0, "BANKNIFTY": 30.0}  # indexStopPointsEx
BSE = {"SENSEX"}
lot = K29.lot

# books: name -> (index, minutes); EX_BN_BOOKS order is the PR's (equal-timeframe ties keep it)
BOOKS = {
    "FIN30": ("FINNIFTY", 30), "MID15": ("MIDCPNIFTY", 15), "NIFTY15": ("NIFTY", 15), "SENSEX15": ("SENSEX", 15),
    "FIN5": ("FINNIFTY", 5), "MID5": ("MIDCPNIFTY", 5), "NIFTY5": ("NIFTY", 5), "SENSEX5": ("SENSEX", 5),
    "BN15": ("BANKNIFTY", 15), "BN5": ("BANKNIFTY", 5),
}
EX_BN_BOOKS = ("FIN30", "MID15", "NIFTY15", "SENSEX15", "FIN5", "MID5", "NIFTY5", "SENSEX5")
EX_BN_HTF_BOOKS = ("FIN30", "MID15", "NIFTY15", "SENSEX15")
BN_BOOKS = ("BN15", "BN5")

OPEN_M = 9 * 60 + 15
WIN_FROM, WIN_TO = 9 * 60 + 20, 14 * 60   # signal bar closes (LiquidityRules FIRST_ENTRY / LAST_ENTRY)
HIST_DAYS = 10                            # h4: candles of the 10 calendar days before the session
MIN_MINUTES = 300                         # a session with fewer index minutes is not traded
MAX_WICK = 0.35
ANCHOR_ROW = 5                            # the 09:20 minute (R30's straddle_vs_0920 anchor)
ACCOUNT = 56_000.0
N = 375
SQ_APP, SQ_APP_EXPIRY = 355, 350          # the app's 15:10 square-off (15:05 on expiry days)
