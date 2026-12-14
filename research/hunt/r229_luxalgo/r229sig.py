"""R229 signals (PREREG.md): every testable LuxAlgo Library item, each read on the index (NIFTY / SENSEX), then the option
is bought (CE for an up signal, PE for a down signal). One registry for all slices:

    STRATS[lid](ctx, p) -> Ev     p: one signal setting (the item's page defaults, plus `tf`, the bar minutes)

Each function's docstring is its operational rule as coded (PREREG.md and CATALOG.md quote it). The slices
(r229sig_a.py ... r229sig_h.py) each register their own items with @lux("L0001"); this module imports them all.

Common rules (PREREG.md):
- Bars of tf minutes from 09:15 (R220's Bars); every indicator runs on one continuous series per index (causal).
- An entry is decided at a bar close (or a 1-minute close where the rule is minute-based); the trade fills at the next
  minute's open; decisions 09:30 - 14:30 (WIN), unless the item's own rule is session-anchored (then its own window,
  still ending 14:30).
- "Up" signal -> CE, "down" signal -> PE, ATM at the decision minute. An event fires once (the bar it turns on).
- The item's own index exit, where its rule has one (the opposite signal, a flip of its line or state, its own stop or
  target level on the index), sells the option at the next minute's open; otherwise only the premium exits and 15:15.
- Items already in R220 call R220's own functions (r220sig.STRATS) where the rule is the same.
Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account")):
    if p not in sys.path:
        sys.path.insert(0, p)

import r220ind as I  # noqa: E402,F401  (re-exported for the slices)
from r220ind import LAST, N, Ev, dec, row  # noqa: E402,F401

STRATS: dict = {}
WIN = (dec("09:30"), LAST)          # the default decision window: 09:29 bar close .. 14:29 (R220's LAST)
SLICES = tuple("abcdefgh")


def lux(lid: str):
    """Register a strategy under its catalogue id (L####). A second registration of one id is an error."""
    def deco(f):
        assert lid not in STRATS, f"{lid} registered twice"
        STRATS[lid] = f
        f.lid = lid
        return f
    return deco


def load_all():
    """Import every slice module that exists (a missing slice is simply not loaded)."""
    for s in SLICES:
        name = f"r229sig_{s}"
        if (HERE / f"{name}.py").exists() and name not in sys.modules:
            importlib.import_module(name)
    return STRATS
