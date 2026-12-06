"""R224 tests: where the point stop is placed (only tighter than the arm's own stop, never under two ticks) and the
look-ahead guard (the stop reads only minutes from the fill to the exit: scrambling every later minute changes nothing;
a planted leak is caught). Synthetic paths, no cache needed.

    python -m pytest research/hunt/r224_stop10 -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (str(HERE), str(HUNT / "r206_r52_enhance"), str(HUNT / "r207_r52_winrate65"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r224r52 as R52  # noqa: E402
from research.validation import robust  # noqa: E402


def test_pts_stop_only_when_tighter_than_own():
    import r224study as ST
    f = ST.pts_stop(10.0)
    assert f(200.0, 200.5, 65, 1, 1.0, 0.15, None, 1) == 190.5          # 10 under the real fill, tighter than 170
    assert f(50.0, 50.2, 65, 1, 1.0, 0.15, None, 1) == -1.0             # 40.2 is looser than 42.5: own stop stays
    assert f(10.0, 10.1, 65, 1, 1.0, 0.15, None, 1) == -1.0             # 0.1 < two ticks... and looser anyway
    assert ST.pts_stop(5.0)(100.0, 100.0, 65, 1, 1.0, -1.0, None, 1) == 95.0   # no own stop: the point stop acts


def test_point_stops_vectorised_matches_rule():
    raw = np.array([200.0, 50.0, 30.0, np.nan])
    real = np.array([200.3, 50.1, 30.0, np.nan])
    s = R52.point_stops(raw, real, 10.0, stop_f=0.30)
    assert s[0] == pytest.approx(190.3) and s[1] == pytest.approx(40.1)  # 40.1 > 35 (-30%): tighter, used
    assert s[2] == -1.0 and s[3] == -1.0                                 # 20 < 21 (-30% of 30): own stop stays


def _path(seed=1, n=375, start=150.0):
    rng = np.random.default_rng(seed)
    c = start + np.cumsum(rng.normal(0, 1.2, n))
    o = np.r_[start, c[:-1]]
    h = np.maximum(o, c) + 0.3
    l_ = np.minimum(o, c) - 0.3
    v = np.full(n, 500.0)
    return np.vstack([o, h, l_, c, v]).astype(float)


def _sim(C, stop_abs):
    import r206sim as S6
    import r207sim as S7
    g = S7.geo(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=90)
    a, b, c, d, f, w = S7.simulate(C, 5, 355, g["stop_f"], stop_abs, -1.0, -1.0, S7.LADDERS[g["steps"]], 0.0,
                                   g["rs_arm"], g["rs_step"], g["tr_arm"], g["tr_gap"], int(g["tmax"]), int(g["np_m"]),
                                   g["np_g"], 65.0, 1.0, g["be_rs"], 1.0, 1.0)
    return np.array([b, c, d, f, w])


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_stop_lookahead_scramble(seed):
    C = _path(seed)
    E = C[0, 5]
    out = _sim(C, E - 10.0)
    xr = int(out[3])

    def fn(data, t):
        return _sim(np.ascontiguousarray(data.T), E - 10.0)

    # every minute after the exit replaced by noise: the trade is unchanged
    assert robust.scramble_guard(fn, C.T.copy(), xr, tries=2)


def test_scramble_catches_a_leak():
    C = _path(5)

    def leaky(data, t):
        return float(data[t + 1, 3])

    assert not robust.scramble_guard(leaky, C.T.copy(), 100, tries=2)


def test_point_stop_exits_no_later_than_base():
    for seed in range(1, 12):
        C = _path(seed)
        E = C[0, 5]
        base = _sim(C, -1.0)
        st = _sim(C, E - 10.0)
        assert st[3] <= base[3]
