"""R229 slice e tests: hand-made 5-minute index sessions on which a slice-e rule must fire (and must not fire) where its
LuxAlgo page says. Every minute of a hand-made bar carries the bar's own open, high, low and close, so the 5-minute bar
is exactly the one written here.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_e.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r229sig as SG  # noqa: E402
import r229sig_e  # noqa: E402,F401  (registers slice e)
from test_r220 import _ctx  # noqa: E402

N = 375
NB = 75
FLAT = (100.0, 100.5, 99.5, 100.0)


def _sessions(nd, edits):
    """nd sessions of flat 5-minute bars; edits {(day, bar): (o, h, l, c)} replace single bars."""
    idx = np.zeros((nd, 4, N))
    for d in range(nd):
        for b in range(NB):
            o, h, lo, c = edits.get((d, b), FLAT)
            idx[d, :, b * 5:(b + 1) * 5] = np.array([o, h, lo, c])[:, None]
    return idx


def _run(lid, idx, p=None):
    p = p or _params(lid)
    e = SG.STRATS[lid](_ctx(idx), p)
    return e, sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


def _params(lid):
    rows = json.loads((HERE / "parts" / "catalog_e.json").read_text())
    return next(r["params"] for r in rows if r["id"] == lid)


def _row(b):
    return b * 5 + 4          # a 5-minute bar's decision row (its last minute)


def test_catalogue_rows_and_registry():
    rows = json.loads((HERE / "parts" / "catalog_e.json").read_text())
    priced = {r["id"] for r in rows if r.get("priced")}
    mine = {k for k, f in SG.STRATS.items() if f.__module__ == "r229sig_e"}
    assert priced == mine
    assert len(priced) <= 41
    for r in rows:
        if r.get("priced"):
            assert r["rule_as_coded"] == " ".join(SG.STRATS[r["id"]].__doc__.split())
            assert r["grid"]["tf"] == [3, 5, 15] and r["params"]["tf"] == 5
            for k, v in r["grid"].items():
                assert r["params"][k] in v
            assert r["index_entries"]["NIFTY"] > 0 and r["index_entries"]["SENSEX"] > 0


def test_l0438_fractal_break_fires_and_not():
    ed = {(1, 20): (100.0, 103.0, 99.5, 100.0), (1, 35): (100.0, 104.2, 99.8, 104.0)}
    e, got = _run("L0438", _sessions(2, ed))
    assert (1, _row(35), 1) in got
    ed2 = {(1, 20): (100.0, 103.0, 99.5, 100.0), (1, 35): (100.0, 102.9, 99.8, 102.8)}   # closes under the fractal
    _, got2 = _run("L0438", _sessions(2, ed2))
    assert not [g for g in got2 if g[0] == 1 and g[2] == 1]


def test_l0477_three_step_trap():
    base = {(1, 30): (100.0, 100.2, 98.0, 99.0),       # step 1: sweep below the 20-bar low (99.5), closes below it
            (1, 31): (99.0, 100.2, 99.0, 99.8),         # step 2: close back above 99.5, trigger = 100.2
            (1, 32): (99.8, 100.15, 99.6, 100.1)}
    ed = dict(base)
    ed[(1, 33)] = (100.1, 100.8, 100.0, 100.6)        # step 3: close above the trigger
    e, got = _run("L0477", _sessions(2, ed))
    assert (1, _row(33), 1) in got
    k = got.index((1, _row(33), 1))
    assert e["xrow"][k] == -1 or e["xrow"][k] > _row(33)
    ed[(1, 33)] = (100.1, 100.18, 100.0, 100.15)      # no close above the trigger: no trade
    for b in range(34, NB):
        ed[(1, b)] = (100.1, 100.15, 99.9, 100.0)
    _, got2 = _run("L0477", _sessions(2, ed))
    assert not [g for g in got2 if g[0] == 1 and g[2] == 1]


def test_l0495_instant_mitigation_and_levels():
    ed = {(1, 28): (100.0, 102.1, 99.9, 102.0),        # displacement
          (1, 29): (102.0, 103.0, 101.0, 102.8),       # bullish FVG: low 101 above the high of bar 27 (100.5)
          (1, 30): (102.8, 102.9, 100.0, 100.2)}       # closes back below 100.5 at once -> PE
    e, got = _run("L0495", _sessions(2, ed))
    assert (1, _row(30), -1) in got
    ed[(1, 30)] = (102.8, 102.9, 101.2, 101.5)         # the gap holds: no signal
    _, got2 = _run("L0495", _sessions(2, ed))
    assert (1, _row(30), -1) not in got2


def test_l0459_wick_sweep_vs_close_through():
    ed = {(1, 20): (100.0, 103.0, 99.5, 100.0),        # swing high 103 (5 bars each side lower)
          (1, 40): (100.0, 104.0, 99.5, 100.2)}        # wick above 103, close back under -> PE
    _, got = _run("L0459", _sessions(2, ed))
    assert (1, _row(40), -1) in got
    ed[(1, 40)] = (100.0, 104.0, 99.5, 103.8)           # closes through: the level is spent, no fade
    _, got2 = _run("L0459", _sessions(2, ed))
    assert not [g for g in got2 if g[0] == 1 and g[2] == -1]


def test_l0530_cause_breakout():
    ed = {(4, 30): (100.0, 102.2, 99.9, 102.0)}        # after flat days, a close above the 20-bar range
    _, got = _run("L0530", _sessions(5, ed))
    assert (4, _row(30), 1) in got
    assert not [g for g in got if g[0] < 4]


def test_l0462_htf_sweep():
    # first hour (09:15-10:14, bars 0-11) flat, close 100; in the second hour a bar dips under 99.5 and closes above 100
    ed = {(1, 14): (100.0, 100.3, 99.0, 100.2)}
    _, got = _run("L0462", _sessions(2, ed))
    assert (1, _row(14), 1) in got
    ed = {(1, 14): (100.0, 100.3, 99.0, 99.9)}         # closes under the previous HTF close: no signal
    _, got2 = _run("L0462", _sessions(2, ed))
    assert (1, _row(14), 1) not in got2


def test_l0533_spring_needs_established_support():
    ed = {}
    for d in range(3):
        for b in range(NB):
            ed[(d, b)] = (100.0, 100.5, 99.8, 100.0)
    ed[(1, 10)] = (100.0, 100.5, 99.0, 100.0)          # test 1 of support (swing low 99.0)
    ed[(1, 40)] = (100.0, 100.5, 99.05, 100.0)         # test 2, 30 bars later, within 0.5 ATR
    ed[(1, 60)] = (100.0, 100.2, 98.5, 98.8)           # undercut, closes below support (99.0)
    ed[(1, 61)] = (98.8, 100.3, 98.7, 100.1)           # reclaim within 5 bars -> spring
    _, got = _run("L0533", _sessions(3, ed))
    assert (1, _row(61), 1) in got
    ed2 = {k: v for k, v in ed.items() if k not in ((1, 40), (1, 60), (1, 61))}
    ed2[(1, 22)] = (100.0, 100.5, 99.05, 100.0)        # second test only 12 bars after the first
    ed2[(1, 28)] = (100.0, 100.2, 98.5, 98.8)          # undercut before 20 bars of range: disarms
    ed2[(1, 29)] = (98.8, 100.3, 98.7, 100.1)
    _, got2 = _run("L0533", _sessions(3, ed2))
    assert not [g for g in got2 if g[0] == 1]


def test_l0455_equal_lows_breakdown():
    ed = {(1, 20): (100.0, 100.5, 98.0, 100.0), (1, 32): (100.0, 100.5, 98.05, 100.0),   # equal lows (within 0.1%)
          (1, 44): (100.0, 100.1, 98.6, 98.7),
          (1, 45): (98.7, 99.0, 97.0, 97.2)}            # close below the zone on a big body, bearish FVG (99.0 < 99.5)
    _, got = _run("L0455", _sessions(2, ed))
    assert (1, _row(45), -1) in got
    ed[(1, 45)] = (98.7, 99.0, 97.0, 98.3)              # only a sweep (closes back above 98.0): no breakout
    _, got2 = _run("L0455", _sessions(2, ed))
    assert not [g for g in got2 if g[0] == 1]
