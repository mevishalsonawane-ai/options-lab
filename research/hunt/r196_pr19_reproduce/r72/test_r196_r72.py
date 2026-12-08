"""Tests for R196's R72 pure functions (r196rules.py): bars, straddle, FK gate, slot models, stats, BH; plus a look-ahead
guard on bars5 and the straddle (a later minute never changes an earlier value). 29 Nov 2026."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r196rules as R  # noqa: E402


# ------------------------------------------------------------------------------------------------ bars5
def _mins(n_days=2, rows=range(0, 375)):
    d, m = [], []
    for k in range(n_days):
        for r in rows:
            d.append(700000 + k)
            m.append(r)
    d, m = np.array(d), np.array(m)
    c = 100 + np.arange(len(d), dtype=float)
    return d, m, c - 0.5, c + 1, c - 1, c


def test_bars5_basic():
    d, m, o, h, l, c = _mins(1)
    D, B, O, H, L, C = R.bars5(d, m, o, h, l, c)
    assert len(D) == 75 and B[0] == 0 and B[-1] == 74
    assert O[0] == o[0] and C[0] == c[4] and H[0] == h[4] and L[0] == l[0]


def test_bars5_gap_and_empty():
    d, m, o, h, l, c = _mins(1, rows=[0, 1, 2, 10, 11])          # bar 1 (rows 5-9) missing: absent, not filled
    D, B, *_ = R.bars5(d, m, o, h, l, c)
    assert list(B) == [0, 2]
    c2 = c.copy(); c2[:] = np.nan
    D, B, *_ = R.bars5(d, m, o, h, l, c2)
    assert len(D) == 0
    D, B, *_ = R.bars5(np.array([]), np.array([]), [], [], [], [])
    assert len(D) == 0


def test_bars5_first_printed_open_and_days_split():
    d, m, o, h, l, c = _mins(2)
    c = c.copy(); c[0] = np.nan                                  # first minute without a close: not used
    D, B, O, H, L, C = R.bars5(d, m, o, h, l, c)
    assert O[0] == o[1]
    assert len(D) == 150 and D[75] == 700001 and B[75] == 0


def test_bars5_no_lookahead():
    d, m, o, h, l, c = _mins(1)
    full = R.bars5(d, m, o, h, l, c)
    cut = 203                                                    # mid bar 40
    part = R.bars5(d[:cut], m[:cut], o[:cut], h[:cut], l[:cut], c[:cut])
    n = len(part[0]) - 1                                         # the open bar may differ; all closed bars equal
    for a, b in zip(full, part):
        assert np.array_equal(a[:n], b[:n])


# ------------------------------------------------------------------------------------------------ straddle
def test_straddle_vs_0920():
    s = np.full(375, np.nan)
    s[5], s[19] = 2.0, 2.2
    assert R.straddle_vs_0920(s, 19) == pytest.approx(0.1)
    assert math.isnan(R.straddle_vs_0920(s, 4))                 # before the anchor: unknown
    assert math.isnan(R.straddle_vs_0920(s, 24))                # missing value
    assert math.isnan(R.straddle_vs_0920(None, 19))
    s[5] = 0.0
    assert math.isnan(R.straddle_vs_0920(s, 19))


def test_straddle_no_lookahead():
    s = np.full(375, 1.0)
    s[5] = 2.0
    a = R.straddle_vs_0920(s, 30)
    s[31:] = 99.0
    assert R.straddle_vs_0920(s, 30) == a


def test_straddle_expanding():
    assert R.straddle_expanding(0.01)
    assert not R.straddle_expanding(0.0)
    assert not R.straddle_expanding(float("nan"))
    assert not R.straddle_expanding(None)


# ------------------------------------------------------------------------------------------------ FK
def test_semi_vol_direction_and_minimums():
    c = 100 * np.exp(np.cumsum(np.r_[0.0, [0.001, -0.002] * 10]))
    up = R.semi_vol_pct(c, 1)
    dn = R.semi_vol_pct(c, -1)
    assert up == pytest.approx(math.sqrt(10 * 0.001 ** 2 / 20 * 2) * R.ANNUALIZE_1M_PCT)
    assert dn == pytest.approx(math.sqrt(10 * 0.002 ** 2 / 20 * 2) * R.ANNUALIZE_1M_PCT)
    assert R.semi_vol_pct(c[:10], 1) is None                    # 9 returns < 15
    assert R.semi_vol_pct(c, 0) is None
    assert R.semi_vol_pct([], 1) is None


def test_semi_vol_window_and_bad_prices():
    r = np.r_[[0.01] * 40, [0.0] * 30]
    c = 100 * np.exp(np.cumsum(np.r_[0.0, r]))
    assert R.semi_vol_pct(c, 1) == 0.0                           # only the last 30 returns count
    c2 = np.r_[c[:5], np.nan, -1.0, c[5:]]
    assert R.semi_vol_pct(c2, 1) == R.semi_vol_pct(c, 1)


def test_fk_ratio_and_pass():
    assert R.fk_ratio(14.0, 20.0) == pytest.approx(0.7)
    assert R.fk_ratio(0.5, 0.5) == pytest.approx(0.5)           # IV floored at 1
    assert R.fk_ratio(None, 20) is None and R.fk_ratio(10, None) is None
    assert R.fk_ratio(10, 0) is None and R.fk_ratio(-1, 10) is None
    assert R.fk_pass(0.70) and not R.fk_pass(0.69) and not R.fk_pass(None)


# ------------------------------------------------------------------------------------------------ walk
def _c(und, day, er, xr, brk=1.0, cost=10_000, filled=True):
    return dict(und=und, day=day, er=er, exit_row=xr, brk=brk, cost=cost, filled=filled)


def test_walk_ms_one_per_index():
    cs = [_c("NIFTY", 1, 20, 50), _c("NIFTY", 1, 30, 60), _c("SENSEX", 1, 30, 60), _c("NIFTY", 1, 51, 80)]
    out = R.walk(cs, "MS")
    assert [(c["und"], c["er"]) for c in out] == [("NIFTY", 20), ("SENSEX", 30), ("NIFTY", 51)]


def test_walk_ms_new_day_frees_and_day_cap():
    cs = [_c("NIFTY", 1, 20, 400), _c("NIFTY", 2, 10, 15)] + [_c("NIFTY", 3, 10 * k, 10 * k + 1) for k in range(1, 6)]
    out = R.walk(cs, "MS", max_per_index_day=3)
    assert sum(c["day"] == 2 for c in out) == 1 and sum(c["day"] == 3 for c in out) == 3


def test_walk_unfilled_takes_no_place():
    cs = [_c("NIFTY", 1, 20, 50, filled=False), _c("NIFTY", 1, 25, 50)]
    assert [c["er"] for c in R.walk(cs, "MS")] == [25]


def test_walk_s1_tiebreak_cap_and_busy():
    cs = [_c("NIFTY", 1, 20, 50, brk=0.6), _c("SENSEX", 1, 20, 40, brk=0.9, cost=60_000),
          _c("FINNIFTY", 1, 20, 45, brk=0.8), _c("MIDCPNIFTY", 1, 45, 70, brk=2.0), _c("NIFTY", 1, 46, 70)]
    out = R.walk(cs, "S1", cap=56_000)
    assert [c["und"] for c in out] == ["FINNIFTY", "NIFTY"]     # SENSEX over the cap; MIDCP at 45 still busy (exit 45)


def test_walk_b2_one_a_day_and_cutoff():
    cs = [_c("NIFTY", 1, 260, 270), _c("NIFTY", 1, 100, 110), _c("SENSEX", 1, 200, 210), _c("NIFTY", 2, 255, 260)]
    out = R.walk(cs, "B2", cap=50_000, last_entry_row=255, max_per_day=1)
    assert [(c["day"], c["er"]) for c in out] == [(1, 100), (2, 255)]


def test_walk_none_brk_and_bad_slot():
    cs = [_c("NIFTY", 1, 20, 30, brk=None), _c("SENSEX", 1, 20, 30, brk=0.1)]
    assert R.walk(cs, "S1")[0]["und"] == "SENSEX"
    with pytest.raises(ValueError):
        R.walk(cs, "XX")
    assert R.walk([], "MS") == []


# ------------------------------------------------------------------------------------------------ stats / bh
def test_stats():
    s = R.stats([100, -50, 200, -300], ["2025-01-02", "2025-01-02", "2025-02-03", "2025-02-04"], [90, -60, 190, -310])
    assert s["trades"] == 4 and s["win"] == 0.5 and s["net"] == -50 and s["net_2x"] == -90
    assert s["pf"] == pytest.approx(300 / 350, abs=1e-3)
    assert s["max_dd"] == 300 and s["worst_day"] == ["2025-02-04", -300] and s["worst_month"] == ["2025-02", -100]
    assert s["days"] == 3 and s["day_t"] is not None


def test_stats_empty_and_no_losses():
    assert R.stats([], [])["trades"] == 0
    s = R.stats([10, 20], ["2025-01-01", "2025-01-02"])
    assert s["pf"] is None and s["max_dd"] == 0 and s["net_2x"] is None


def test_bh():
    q = R.bh({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert q["d"] is None
    assert q["a"] == pytest.approx(0.03) and q["c"] == pytest.approx(0.04) and q["b"] == pytest.approx(0.04)
    assert R.bh({}) == {}
