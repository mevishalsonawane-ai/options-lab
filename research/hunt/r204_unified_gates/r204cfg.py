"""R204 settings (PREREG.md + Amendment A): the pasted "unified R72 5m + Liquidity 15/30m with three zero-ML gates" claim,
tested. Paths, periods, thresholds, the claim's table and the configurations. No data is read here. Plain-English notes,
30 Nov 2026.

    cache    R204_OUT (default ~/.cache/iraalgo/r204): candidate tables and trade lists (outside git)
    results  research/hunt/r204_unified_gates/results (aggregates only)
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HUNT = ROOT / "research" / "hunt"
OUT = Path(os.environ.get("R204_OUT", "~/.cache/iraalgo/r204")).expanduser()
RESULTS = HERE / "results"
UNSEEN_FLAG = RESULTS / "UNSEEN_READ"

# era a (2021-2023): R199's tables (R198's four indices + BANKNIFTY's options), read through R196's code
ERA_A_LAKE = Path("~/.cache/iraalgo/r199/liq/lake_a").expanduser()
ERA_A_OUT = Path("~/.cache/iraalgo/r199/liq/seg_a").expanduser()
R199_SIGNALS_A = ERA_A_OUT / "signals10.parquet"         # R199's era-a signals of R196's 10 books (parity only)
R196_OUT = Path("~/.cache/iraalgo/r196").expanduser()
R197_OUT = Path("~/.cache/iraalgo/r197").expanduser()

UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
EX_BN = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")

# ------------------------------------------------------------------------------------------------ periods
IN_FIRST = date(2024, 11, 21)
PERIODS = {
    "claim": (date(2024, 11, 21), date(2026, 10, 31)),       # Test 1: the claim's window
    "design": (date(2024, 11, 21), date(2025, 12, 31)),
    "jan_oct_2026": (date(2026, 1, 1), date(2026, 10, 31)),
    "nov_2026": (date(2026, 11, 1), date(2026, 11, 13)),      # Test 4
}
IN_LAST = date(2026, 11, 13)
UNSEEN_FIRST, UNSEEN_LAST = date(2021, 8, 1), date(2023, 12, 31)
UNSEEN_PERIODS = {
    "2021": (date(2021, 8, 1), date(2021, 12, 31)),
    "2022": (date(2022, 1, 1), date(2022, 12, 31)),
    "2023": (date(2023, 1, 1), date(2023, 12, 31)),
    "total": (UNSEEN_FIRST, UNSEEN_LAST),
}

# ------------------------------------------------------------------------------------------------ rules (frozen)
MIN_BRK = 0.50            # R72 break strength (close past the channel / ATR14)
FK_R72 = 0.70             # R72 directional semi-vol 30 / ATM IV
FK_LIQ = 0.60             # Liquidity Parkinson 30 / ATM IV
MAX_WICK = 0.35           # opposing wick share
LAST_ENTRY_ROW = 255      # entry minute 13:30 (row m = 09:15 + m)
CAP = 50_000.0            # fill x qty x lots
MAX_LOTS = 3
MAX_PER_INDEX_DAY = 3     # R72 (R196 S1)
EPS = 1e-12

# Liquidity's 10 books: 15 and 30 minutes on every index; same-minute order 30 before 15, then this order
LIQ_BOOKS = {
    "FIN30": ("FINNIFTY", 30), "MID30": ("MIDCPNIFTY", 30), "NIFTY30": ("NIFTY", 30), "SENSEX30": ("SENSEX", 30),
    "BN30": ("BANKNIFTY", 30),
    "FIN15": ("FINNIFTY", 15), "MID15": ("MIDCPNIFTY", 15), "NIFTY15": ("NIFTY", 15), "SENSEX15": ("SENSEX", 15),
    "BN15": ("BANKNIFTY", 15),
}
BOOK_POS = {b: i for i, b in enumerate(LIQ_BOOKS)}

# ------------------------------------------------------------------------------------------------ configurations
# name: dict(arms, r72 gates, liq gates, unds, late cut, sizing). Gates are names checked in r204rules.
CONFIGS = {
    "baseline": dict(r72=("wick",), liq=None, unds=UNDS, cut=False, sized=False),
    "enh_r72": dict(r72=("brk", "fk"), liq=None, unds=EX_BN, cut=True, sized=False),
    "enh_liq": dict(r72=None, liq=("str", "wick", "fk"), unds=UNDS, cut=True, sized=False),
    "uni_all5": dict(r72=("brk", "fk"), liq=("str", "wick", "fk"), unds=UNDS, cut=True, sized=False),
    "uni_exbn": dict(r72=("brk", "fk"), liq=("str", "wick", "fk"), unds=EX_BN, cut=True, sized=False),
    "uni_all5_3lots": dict(r72=("brk", "fk"), liq=("str", "wick", "fk"), unds=UNDS, cut=True, sized=True),
    "uni_exbn_3lots": dict(r72=("brk", "fk"), liq=("str", "wick", "fk"), unds=EX_BN, cut=True, sized=True),
    # labelled extra (Amendment A): Enhanced R72 on all five indices
    "extra_enh_r72_all5": dict(r72=("brk", "fk"), liq=None, unds=UNDS, cut=True, sized=False),
}
CLAIM = {   # the pasted table (21 Nov 2024 - 31 Oct 2026); None = not stated
    "baseline": dict(trades=531, win=0.640, net=91_449, net_2x=87_084, max_dd=None),
    "enh_r72": dict(trades=229, win=0.729, net=93_233, net_2x=None, max_dd=None),
    "enh_liq": dict(trades=146, win=0.712, net=75_056, net_2x=None, max_dd=None),
    "uni_all5": dict(trades=359, win=0.716, net=132_894, net_2x=None, max_dd=14_520),
    "uni_exbn": dict(trades=311, win=0.730, net=128_465, net_2x=None, max_dd=None),
    "uni_all5_3lots": dict(trades=359, win=0.716, net=277_227, net_2x=None, max_dd=30_912),
    "uni_exbn_3lots": dict(trades=311, win=0.730, net=269_177, net_2x=None, max_dd=None),
}
TOL = dict(trades=0.15, win=0.04, net=0.25)      # R196's "reproduces" tolerance (descriptive)
PASS = dict(t_min=2.0, win_tol=0.10)             # unseen pass bar (2x net > 0, 2x day-t >= 2, win within 10 points)
LIMITS = dict(max_dd=40_000.0, worst_month=-13_000.0)

# ------------------------------------------------------------------------------------------------ pricing settings
# R198 (r198_gap_overlap) waterfall switches; "base" is the plan's engine. Cumulative wf1 -> wf3; s_* one at a time.
PRICING = {
    "base": dict(fill="next_open", slip="r29", lots="dated", tstop=60, charges="dated"),
    "wf1_fill_close": dict(fill="signal_close", slip="r29", lots="dated", tstop=60, charges="dated"),
    "wf2_slip_1tick": dict(fill="signal_close", slip="1tick", lots="dated", tstop=60, charges="dated"),
    "wf3_today_lots": dict(fill="signal_close", slip="1tick", lots="current", tstop=60, charges="dated"),
    "s_app_charges": dict(fill="next_open", slip="r29", lots="dated", tstop=60, charges="app"),
    "s_zero_slip": dict(fill="next_open", slip="zero", lots="dated", tstop=60, charges="dated"),
    "s_no_time_stop": dict(fill="next_open", slip="r29", lots="dated", tstop=None, charges="dated"),
    # Amendment B (post hoc): R198's two remaining cumulative steps
    "wf4_no_time_stop": dict(fill="signal_close", slip="1tick", lots="current", tstop=None, charges="dated"),
    "wf5_itm1": dict(fill="signal_close", slip="1tick", lots="current", tstop=None, charges="dated", itm=1),
}
WATERFALL = ("base", "wf1_fill_close", "wf2_slip_1tick", "wf3_today_lots")
POST_HOC_STEPS = ("wf4_no_time_stop", "wf5_itm1")      # Amendment B
POST_HOC_DAY_CAP = ("base", "wf5_itm1")                 # Amendment B: one trade a day per arm on these pricings
