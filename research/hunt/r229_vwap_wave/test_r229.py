"""R229 tests: bands, bars, each setup's trigger on a hand-built session, exits, and the look-ahead guard (scrambling every
minute after a cut changes no decision before it). Synthetic minutes, no cache needed.

    python -m pytest research/hunt/r229_vwap_wave -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r229sig as G  # noqa: E402


def session(path: np.ndarray, wick: float = 1.0) -> np.ndarray:
    """4 x 375 minutes from a close path: open = previous close, high / low = max / min +- wick."""
    c = np.asarray(path, float)
    o = np.r_[c[0], c[:-1]]
    return np.stack([o, np.maximum(o, c) + wick, np.minimum(o, c) - wick, c])


def test_bands_match_running_mean_and_sd():
    rng = np.random.default_rng(1)
    idx = session(20000 + np.cumsum(rng.normal(0, 3, G.N)))
    idx[:, 7] = np.nan
    v, s = G.bands(idx)
    tp = (idx[1] + idx[2] + idx[3]) / 3
    r = 100
    x = tp[: r + 1][np.isfinite(tp[: r + 1])]
    assert abs(v[r] - x.mean()) < 1e-9 and abs(s[r] - x.std()) < 1e-6


def test_bars_skip_missing_and_use_last_close():
    idx = session(np.arange(G.N, dtype=float) + 100)
    idx[:, 5:10] = np.nan
    bl = G.bars(idx, 5)
    assert bl[0][:2] == (0, 4) and bl[1][0] == 10 and bl[0][5] == idx[3, 4]


def trend_then_pullback():
    """Flat 09:15 - 10:00, a strong rise to 10:40, a pullback to the upper band, then a new push."""
    p = np.full(G.N, 20000.0)
    p[45:85] = 20000 + np.linspace(0, 120, 40)
    p[85:] = 20120
    p[100:112] = 20120 - np.linspace(0, 45, 12)
    p[112:] = 20075 + np.linspace(0, 60, G.N - 112)
    return session(p, 0.5)


def test_s1_continuation_long_after_backtest():
    idx = trend_then_pullback()
    sig = G.signals(idx, 5, 1.0, "S1_continuation")
    longs = [x for x in sig if x[1] == 1]
    assert longs, "a continuation long after the pullback"
    t, side, stop, tgt, inval = longs[0]
    assert t > 100 and stop < idx[3, t] and np.isnan(tgt)           # not on the breakout bar itself


def test_s2_fade_needs_time_inside():
    found = 0
    for seed in range(30):                                          # mean-reverting sessions: balance days
        rng = np.random.default_rng(seed)
        p = np.empty(G.N)
        p[0] = 20000.0
        for r in range(1, G.N):
            p[r] = p[r - 1] + 0.15 * (20000 - p[r - 1]) + rng.normal(0, 3)
        idx = session(p, 0.5)
        for t, side, stop, tgt, inval in G.signals(idx, 5, 1.0, "S2_fade"):
            found += 1
            assert np.isfinite(tgt) and inval                        # every fade targets VWAP and can be invalidated
            assert (side > 0 and stop < idx[3, t] < tgt) or (side < 0 and stop > idx[3, t] > tgt)
    assert found > 0


def test_exit_row_stop_target_and_square_off():
    idx = session(np.r_[np.full(100, 100.0), np.full(G.N - 100, 90.0)], 0.1)
    assert G.exit_row(idx, 50, 1, 95.0, np.nan, 5) == 101            # low through the stop at row 100 -> sold at 101
    assert G.exit_row(idx, 50, -1, 120.0, 95.0, 5) == 101            # a short's target
    flat = session(np.full(G.N, 100.0), 0.1)
    assert G.exit_row(flat, 50, 1, 90.0, 110.0, 5) == -1             # nothing hit: square-off


def test_lookahead_scramble_changes_nothing_before_the_cut():
    rng = np.random.default_rng(11)
    for setup in G.SETUPS:
        for _ in range(15):
            a = session(20000 + np.cumsum(rng.normal(0, 4, G.N)))
            cut = int(rng.integers(80, 300))
            b = a.copy()
            b[:, cut + 1:] = session(20000 + np.cumsum(rng.normal(0, 9, G.N)))[:, cut + 1:]
            sa = [x[:2] for x in G.signals(a, 5, 1.0, setup) if x[0] <= cut]
            sb = [x[:2] for x in G.signals(b, 5, 1.0, setup) if x[0] <= cut]
            assert sa == sb, (setup, cut)


def test_no_decision_outside_hours():
    rng = np.random.default_rng(5)
    for setup in G.SETUPS:
        for _ in range(10):
            idx = session(20000 + np.cumsum(rng.normal(0, 6, G.N)))
            for t, *_ in G.signals(idx, 1, 0.75, setup):
                assert G.FIRST_DECISION <= t <= G.LAST_DECISION
