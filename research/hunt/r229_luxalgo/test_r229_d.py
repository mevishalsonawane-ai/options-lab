"""R229 slice d: hand-made index sessions where a rule must fire (and must not). Index data only, no option prices.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_d.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r229sig_d as M  # noqa: E402
from r220ind import N  # noqa: E402
from test_r220 import _ctx  # noqa: E402

EPS = 0.01


def _from_bars(levels):
    """Sessions from 5-minute levels (nd lists of 75): every minute of a bar sits at its level (tiny wicks)."""
    lv = np.asarray(levels, float)
    m = np.repeat(lv, 5, axis=1)[:, :N]
    return np.stack([m, m + EPS, m - EPS, m], axis=1)


def _flat(nd, v=100.0):
    return [[v] * 75 for _ in range(nd)]


def _ent(e):
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


# ------------------------------------------------------------------------------------------------ market structure
def test_l0398_fractal_break_fires_ce_and_flat_is_silent():
    d = _flat(2)
    day = [100.0] * 75
    day[6:12] = [101, 102, 103, 102, 101, 100.5]      # an up fractal at bar 8 (2 rising, 2 falling), known at bar 10
    day[12:20] = [100.5] * 8
    day[20:] = [104.0] * 55                            # bar 20 closes above 103: bullish structure break
    d[1] = day
    e = M.l0398(_ctx(_from_bars(d)), {"tf": 5, "length": 5})
    assert _ent(e) == [(1, 5 * 20 + 4, 1)]
    assert len(M.l0398(_ctx(_from_bars(_flat(2))), {"tf": 5, "length": 5})) == 0


def test_l0398_break_before_the_fractal_is_known_does_not_fire():
    """The peak is known only 2 bars later: a close above it before then is no signal (no look-ahead)."""
    d = _flat(2)
    day = [100.0] * 75
    day[6:10] = [101, 102, 103, 104]                   # no falling side yet: the peak never becomes a fractal
    day[10:] = [104.0] * 65
    d[1] = day
    assert len(M.l0398(_ctx(_from_bars(d)), {"tf": 5, "length": 5})) == 0


def test_l0413_bull_trap_fires_pe_and_genuine_break_does_not():
    p = {"tf": 5, "swing": 3, "win": 5}
    d = _flat(2)
    day = [100.0] * 75
    day[10] = 105.0                                     # swing high at bar 10 (3 bars each side lower), known at bar 13
    day[11:16] = [102.0] * 5
    day[16] = 106.0                                     # close above the level: the failure watch starts
    day[17:] = [104.0] * 58                             # back under 105 inside the window: bull trap
    d[1] = day
    e = M.l0413(_ctx(_from_bars(d)), p)
    assert _ent(e) == [(1, 5 * 17 + 4, -1)]
    assert e["xrow"][0] == -1                           # its stop (106.01) is never reached afterwards
    day2 = list(day)
    day2[17:] = [107.0] * 58                            # held beyond: a genuine breakout, no trap
    d[1] = day2
    assert len(M.l0413(_ctx(_from_bars(d)), p)) == 0


def test_c0707_turtle_soup_buys_the_reclaim_of_the_old_low():
    p = {"tf": 5, "n": 20, "age": 4}
    d = _flat(1)
    day = [100.0] * 75
    day[12] = 99.5                                      # the previous 20-bar low, 18 bars before the signal
    day[30] = 99.0                                      # a new 20-bar low (the turtles' breakdown)
    day[31:] = [100.0] * 44                             # next bar trades back above 99.5: the buy stop fills
    d[0] = day
    e = M.c0707(_ctx(_from_bars(d)), p)
    assert _ent(e) == [(0, 5 * 31, 1)]
    day[31:] = [99.0] * 44                              # never reclaims: no entry
    assert len(M.c0707(_ctx(_from_bars([day])), p)) == 0


# ------------------------------------------------------------------------------------------------ session tools
def _minutes(paths):
    m = np.asarray(paths, float)
    return np.stack([m, m + EPS, m - EPS, m], axis=1)


def test_l0383_open_drive_up_buys_ce_at_the_window_close_and_flat_open_does_not():
    nd = 12
    base = np.r_[np.linspace(100, 101, 188), np.linspace(101, 100, 187)]     # every earlier day ranges 1.0 point
    paths = [base.copy() for _ in range(nd)]
    drive = np.full(N, 100.6)
    drive[:30] = np.linspace(100, 100.6, 30)                                  # never under the open, +0.6 by 09:44
    paths[-1] = drive
    e = M.l0383(_ctx(_minutes(paths)), {"tf": 5, "win": 30})
    assert [x for x in _ent(e) if x[0] == nd - 1] == [(nd - 1, 29, 1)]
    paths[-1] = np.full(N, 100.0)                                             # an open auction: nothing
    e = M.l0383(_ctx(_minutes(paths)), {"tf": 5, "win": 30})
    assert [x for x in _ent(e) if x[0] == nd - 1] == []


def test_l0334_failed_probe_above_prior_session_high_is_a_pe():
    d0 = np.r_[np.linspace(100, 101, 188), np.linspace(101, 100.5, 187)]     # prior session high 101
    d1 = np.full(N, 100.5)
    idx = _minutes([d0, d1])
    idx[1, 1, 42] = 101.5                                                     # one minute pokes above 101 ...
    e = M.l0334(_ctx(idx), {"tf": 5, "hold": 6, "ib": 60, "rng": 50})      # ... and the bar closes back inside
    assert _ent(e) == [(1, 44, -1)]
    assert len(M.l0334(_ctx(_minutes([d0, d1])), {"tf": 5, "hold": 6, "ib": 60, "rng": 50})) == 0


def test_l0370_acceptance_above_the_half_back_is_a_ce():
    d = [np.r_[np.full(60, 100.0), np.linspace(100, 98, 60), np.linspace(98, 101, 255)]]
    e = M.l0370(_ctx(_minutes(d)), {"tf": 5, "acc": 2})
    sides = [x[2] for x in _ent(e)]
    assert sides and sides[-1] == 1                     # the late rally above the session mid hands control to buyers
    assert len(M.l0370(_ctx(_minutes([np.full(N, 100.0)])), {"tf": 5, "acc": 2})) == 0


# ------------------------------------------------------------------------------------------------ volume proxy
def test_volume_proxy_items_are_silent_without_volume():
    rng = np.random.default_rng(3)
    lv = 100 + np.cumsum(rng.normal(0, 0.2, (4, 75)), 1)
    c = _ctx(_from_bars(lv))                            # atmvol None: the proxy volume is 0 everywhere
    for f, p in ((M.l0363, {"tf": 5, "length": 14}), (M.l0368, {"tf": 5, "length": 21, "thr": 0.05}),
                 (M.l0366, {"tf": 5, "length": 50}), (M.l0365, {"tf": 5, "length": 21})):
        assert len(f(c, p)) == 0, f.__name__
