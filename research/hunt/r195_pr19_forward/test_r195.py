"""R195 tests: the PR 19 filters as ported from its Kotlin, the D6 pieces, the stats, and the fetch wrapper (no network,
no data, no token). Look-ahead guard: break_strength and the wick read bar i and earlier only."""
import datetime as dt
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r195d6 as D  # noqa: E402
import r195fetch as F  # noqa: E402
import r195rules as R  # noqa: E402


def test_opposing_wick_matches_kotlin_cases():
    # bull bar o=100 h=110 l=99 c=104: upper wick 6 of 11
    assert math.isclose(R.opposing_wick(100, 110, 99, 104, +1), 6 / 11)
    assert math.isclose(R.opposing_wick(100, 110, 99, 104, -1), 1 / 11)
    assert R.opposing_wick(100, 100, 100, 100, +1) == 0.0          # flat bar
    assert R.opposing_wick(float("nan"), 1, 0, 1, +1) == 0.0       # non-finite
    assert R.passes_absorption(100, 110, 99, 104, -1)
    assert not R.passes_absorption(100, 110, 99, 104, +1)
    assert not R.passes_absorption(100, 110, 99, 104, 0)
    # exactly 0.35 is skipped (strictly below passes)
    assert not R.passes_absorption(0, 100, 0, 65, +1)


def _series(n=30):
    h = np.arange(n, dtype=float) + 1.0
    l = h - 1.0
    c = h - 0.5
    return h, l, c


def test_break_strength_needs_history_and_is_causal():
    h, l, c = _series()
    assert R.break_strength(h, l, c, 19, +1) is None              # fewer than 20 bars before
    v = R.break_strength(h, l, c, 25, +1)
    h2, l2, c2 = h.copy(), l.copy(), c.copy()
    h2[26:] += 1000; l2[26:] -= 1000; c2[26:] += 500               # later bars changed
    assert v == R.break_strength(h2, l2, c2, 25, +1)
    # call: (close - prior 20-bar high) / ATR; TR here is 1.5 (gap from the previous close), so (25.5 - 25) / 1.5
    assert math.isclose(v, (25.5 - 25.0) / 1.5)
    assert R.break_strength(h, l, c, 25, 0) is None
    flat = np.ones(30)
    assert R.break_strength(flat, flat, flat, 25, +1) is None       # ATR 0


def test_r72_keep_combinations():
    bar = (100, 110, 99, 109, )                                     # bull, upper wick 1/11
    assert R.r72_keep("BANKNIFTY", 1, bar, 1.0, exbn=False, wick=True, strength=True)
    assert not R.r72_keep("BANKNIFTY", 1, bar, 1.0, exbn=True, wick=False, strength=False)
    assert not R.r72_keep("NIFTY", 1, bar, 0.49, exbn=True, wick=True, strength=True)
    assert R.r72_keep("NIFTY", 1, bar, 0.50, exbn=True, wick=True, strength=True)
    assert not R.r72_keep("NIFTY", 1, bar, None, exbn=False, wick=False, strength=True)


def test_stats_empty_and_basic():
    assert R.stats([])["trades"] == 0
    d1, d2 = dt.date(2025, 1, 1), dt.date(2025, 2, 3)
    s = R.stats([dict(day=d1, net=100.0), dict(day=d1, net=-300.0), dict(day=d2, net=50.0)])
    assert s["trades"] == 3 and s["net"] == -150 and s["worst_day"] == ["2025-01-01", -200]
    assert s["max_dd"] == 200 and s["worst_month"] == ["2025-01", -200] and math.isclose(s["win"], 2 / 3, abs_tol=1e-4)


def test_d6_round100_and_delta():
    assert D.round100_break(24990, 25010) == 1
    assert D.round100_break(25010, 24990) == -1
    assert D.round100_break(25010, 25020) == 0
    assert D.round100_break(float("nan"), 25020) == 0
    assert D.round100_break(24990, 25000) == 0                     # touching the level is not a break (as the Kotlin)
    d = D.live_call_delta(25000, 100, 100, 15, 300)
    assert 0.49 < d < 0.52
    assert D.live_call_delta(25000, 200, 50, 15, 300) > d
    assert math.isnan(D.live_call_delta(float("nan"), 1, 1, 15, 0))
    assert abs(D.norm_cdf(0.0) - 0.5) < 1e-9 and D.norm_cdf(9) == 1.0 and D.norm_cdf(-9) == 0.0


def test_d6_side_at():
    ch = dict(call_dist=0.1, put_dist=-0.1, vol=1.2, vol_mean=1.0, oi_ce=-1.0, oi_pe=1.0, pcr_chg=0.0)
    assert D.side_at(1, 0.05, ch) == 1
    assert D.side_at(1, 0.02, ch) == 0                             # delta surge too small
    assert D.side_at(-1, -0.05, ch) == 0                           # call volume dominant, no put signal
    ch2 = dict(ch, vol=0.8, oi_pe=-2.0)
    assert D.side_at(-1, -0.05, ch2) == -1
    assert D.side_at(1, 0.05, dict(ch, call_dist=0.5)) == 0        # call wall too far
    assert D.side_at(1, 0.05, dict(ch, vol_mean=float("nan"))) == 0
    assert D.side_at(0, 0.05, ch) == 0


def test_d6_exit_stop_and_square_off():
    o = np.array([100.0, 99, 98, 80, 90, 95])
    lo = np.array([99.0, 97, 96, 70, 85, 94])
    c = o.copy()
    px, k, why = D.exit_px(c, o, lo, 100.0, 0, 5, stop=True)
    assert why == "stop" and k == 3 and math.isclose(px, 80 * D.FST)    # gap below the stop: sold at the open
    px, k, why = D.exit_px(c, o, lo, 100.0, 0, 5, stop=False)
    assert why == "sq1505" and k == 5 and math.isclose(px, 95 * D.FS)
    o2 = o.copy(); o2[5] = np.nan
    px, k, why = D.exit_px(c, o2, lo, 100.0, 0, 5, stop=False)
    assert why == "last" and k == 4


def test_fetch_uses_own_window_and_cache(monkeypatch):
    seen = {}
    monkeypatch.setattr(F.F, "default_post", lambda: "post")
    monkeypatch.setattr(F.F, "run", lambda post, und, a, b, t, root: seen.update(und=und, a=a, b=b, root=root) or {})
    F.main(["--und", "NIFTY"])
    assert seen == dict(und="NIFTY", a=dt.date(2026, 11, 14), b=dt.date(2026, 11, 28), root=F.RAW)
    assert F.RAW != F.F.CACHE


def test_fetch_build_writes_new_tag(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(F, "LAKE", tmp_path)
    monkeypatch.setattr(F.F, "build", lambda und, root, out: seen.update(tag=F.F.TAG, out=out) or {"und": und})
    F.main(["--und", "SENSEX", "--build"])
    assert seen == dict(tag="gap1128", out=tmp_path)


def test_drop_absorbed_keeps_unknown_and_never_refills():
    trades = [dict(id=1), dict(id=2), dict(id=3)]
    flags = {1: True, 2: False, 3: None}
    kept, held = R.drop_absorbed(trades, lambda t: flags[t["id"]])
    assert [t["id"] for t in kept] == [2, 3] and [t["id"] for t in held] == [1]
    assert R.drop_absorbed([], lambda t: True) == ([], [])
