"""R198 settings (PREREG.md): R196's PR 19 code pointed at 2021-2023, the years never used to choose PR 19's rules. 29 Nov 2026.

    lake     R198_LAKE (default ~/.cache/iraalgo/r198_lake): index_1m_<IDX>_2021..2023, opt_<IDX>_WEEK_2021..2023
    cache    R198_OUT (default ~/.cache/iraalgo/r198): R29 tables, straddle / IV grids, signals, trade lists (outside git)
    results  research/hunt/r198_pr19_unseen/results (aggregates only)

R196's modules read their paths from environment variables at import and their date window from module settings at call
time. `setup_r72` / `setup_liq` set the variables BEFORE importing them, then move the window to 2021-2023. Nothing here edits
R196's files (another study imports them). Call them before any R196 / R29 module is imported (the scripts do); they refuse
if R196 was already imported with other paths. Plain-English notes.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R196 = ROOT / "research" / "hunt" / "r196_pr19_reproduce"
LAKE = Path(os.environ.get("R198_LAKE", "~/.cache/iraalgo/r198_lake")).expanduser()
OUT = Path(os.environ.get("R198_OUT", "~/.cache/iraalgo/r198")).expanduser()
RESULTS = HERE / "results"

ENV = {"IRAALGO_LAKE": str(LAKE), "R29_OUT": str(OUT / "r29"), "R196_CACHE": str(OUT), "R196_OUT": str(OUT),
       "R196_LAKE": str(LAKE), "R196_TRADES": str(OUT)}


def point_env():
    """R196 / R29 read these at import (setdefault there), so ours must be set before any of them is imported. Called by
    setup_r72 / setup_liq (the study's scripts), never at import, so importing this module (tests) changes nothing."""
    for k, v in ENV.items():
        os.environ[k] = v


for p in (ROOT, ROOT / "research", ROOT / "research" / "hunt" / "r29", ROOT / "research" / "hunt" / "r72",
          ROOT / "research" / "hunt" / "r195_pr19_forward", ROOT / "research" / "hunt" / "h4", R196 / "r72", R196 / "liq",
          R196 / "combine", HERE):
    if str(p) not in sys.path:
        sys.path.append(str(p))

FIRST = date(2021, 1, 1)
LAST = date(2023, 12, 31)
HIST_FROM = date(2020, 12, 1)              # Liquidity: candles before the first trade day feed the levels (none exist)
YEARS = {"2021": (date(2021, 1, 1), date(2021, 12, 31)), "2022": (date(2022, 1, 1), date(2022, 12, 31)),
         "2023": (date(2023, 1, 1), date(2023, 12, 31)), "total": (FIRST, LAST)}

UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
EXEC = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
R72_VARIANTS = ("B2x", "D", "F1", "F1s", "FD")
LIQ_VARIANTS = ("A", "FK")
COMBOS = {"PR19": ("r72_B2x", "liq_A"), "PR19+FK": ("r72_F1", "liq_FK")}

# R196's in-sample (Jul 2024 - Oct 2026) trades and win rates, PREREG "Pass bar" (combos: as sized)
IN_SAMPLE = {"R72 B2x": (895, 0.6201), "R72 D": (232, 0.6164), "R72 F1": (607, 0.6573), "R72 F1s": (362, 0.6768),
             "R72 FD": (179, 0.6872), "Liq A": (303, 0.6964), "Liq FK": (190, 0.7474),
             "PR19 combo": (432, 0.6620), "PR19+FK combo": (326, 0.7270)}
WIN_TOL = 0.10
T_MIN = 2.0


def _check(cache, lake):
    if Path(cache) != OUT or Path(lake) != LAKE:
        raise RuntimeError(f"R196 / R29 were imported before R198 set its paths ({cache}, {lake}); run R198 on its own")


def setup_r72():
    """Import R196's R72 config and move its window to 2021-2023. Returns the module."""
    point_env()
    import r196cfg as K
    _check(K.CACHE, K.K29.LAKE)
    K.K29.LAST_DAY = LAST
    K.FIRST_SIGNAL = FIRST
    K.LAST = LAST
    K.RESULTS = RESULTS
    K.PERIODS = {k: v for k, v in YEARS.items()}
    return K


def setup_liq():
    """Import R196's Liquidity config and move its window to 2021-2023. Returns the module."""
    point_env()
    import liq196cfg as K
    _check(K.OUT, K.K29.LAKE)
    K.K29.LAST_DAY = LAST
    K.FIRST_TRADE = FIRST
    K.HIST_FROM = HIST_FROM
    K.LAST = LAST
    K.RESULTS = RESULTS
    K.PERIODS = {k: v for k, v in YEARS.items()}
    return K
