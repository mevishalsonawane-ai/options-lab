"""Tests for R197 scans' pure functions (scanrules.py), with a look-ahead guard on every signal (a later bar or minute
never changes an earlier value) and the slot model checked against R196's walk. 29 Nov 2026."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "r196_pr19_reproduce" / "r72"))
import scanrules as SR  # noqa: E402
import r196rules as R  # noqa: E402

RNG = np.random.default_rng(7)


def _walk(n=300, seed=1):
    r = np.random.default_rng(seed)
    return 100 + np.cumsum(r.normal(0, 1, n))


# ------------------------------------------------------------------------------------------------ Bollinger
def test_bollinger_matches_population_sd():
    c = _walk(60)
    mid, up, lo = SR.bollinger(c, 25, 2.25)
    assert np.isnan(mid[23]) and np.isfinite(mid[24])
    w = c[35:60]
    assert mid[59] == pytest.approx(w.mean())
    assert up[59] == pytest.approx(w.mean() + 2.25 * w.std(ddof=0))
    assert lo[59] == pytest.approx(w.mean() - 2.25 * w.std(ddof=0))


def test_bollinger_short_empty_and_nan():
    mid, up, lo = SR.bollinger([1.0, 2.0], 25, 2.0)
    assert np.isnan(mid).all()
    mid, *_ = SR.bollinger([], 25, 2.0)
    assert len(mid) == 0
    c = _walk(40); c[30] = np.nan
    mid, *_ = SR.bollinger(c, 5, 2.0)
    assert np.isnan(mid[30:35]).all() and np.isfinite(mid[35])


def test_bb_breaks_fresh_only_and_both_sides():
    c = np.array([10, 10, 10, 12, 13, 10, 7, 6], float)
    up = np.full(8, 11.0); lo = np.full(8, 8.0)
    s = SR.bb_breaks(c, up, lo)
    assert list(s) == [0, 0, 0, 1, 0, 0, -1, 0]                 # 13 stays above: not fresh; 6 stays below: not fresh
    assert list(SR.bb_breaks(c, np.full(8, np.nan), lo)) == [0, 0, 0, 0, 0, 0, -1, 0]
    assert len(SR.bb_breaks([], [], [])) == 0


def test_bb_no_lookahead():
    c = _walk(400, 3)
    _, u, l = SR.bollinger(c, 25, 2.25)
    full = SR.bb_breaks(c, u, l)
    for cut in (50, 177, 399):
        c2 = c.copy(); c2[cut + 1:] = c2[cut + 1:] * 3 + 50          # change every later bar
        _, u2, l2 = SR.bollinger(c2, 25, 2.25)
        s2 = SR.bb_breaks(c2, u2, l2)
        assert np.array_equal(full[:cut + 1], s2[:cut + 1])
        assert np.allclose(u[:cut + 1], u2[:cut + 1], equal_nan=True)


# ------------------------------------------------------------------------------------------------ ORB
def _orb_day():
    B = np.arange(0, 75)
    C = np.full(75, 100.0); H = C + 1; L = C - 1
    C[12] = 105; H[12] = 106                                     # bar 12 (10:15) closes above the 09:15-10:05 range
    C[30] = 90; L[30] = 89
    return B, H, L, C


def test_orb_breaks_app_range_and_window():
    B, H, L, C = _orb_day()
    out = SR.orb_breaks(B, H, L, C, 10, 56)
    assert out == [(12, 1), (30, -1)]
    C2 = C.copy(); C2[60] = 120                                  # after 13:55: never an entry
    assert (60, 1) not in SR.orb_breaks(B, H, L, C2, 10, 56)
    C3 = C.copy(); C3[5] = 150                                   # inside the range window: sets the range, no entry
    assert all(i >= 10 for i, _ in SR.orb_breaks(B, H, L, C3, 10, 56))


def test_orb_missing_range_end_and_empty():
    B, H, L, C = _orb_day()
    keep = B != 9                                                # the 10:00 bar missing: no range, no trade (the app)
    assert SR.orb_breaks(B[keep], H[keep], L[keep], C[keep], 10, 56) == []
    assert SR.orb_breaks(np.array([]), [], [], [], 10, 56) == []


def test_orb_no_lookahead():
    B, H, L, C = _orb_day()
    full = SR.orb_breaks(B, H, L, C, 10, 56)
    for cut in (12, 20, 40):
        H2, L2, C2 = H.copy(), L.copy(), C.copy()
        C2[cut + 1:] = 200; H2[cut + 1:] = 201; L2[cut + 1:] = 0
        part = [x for x in SR.orb_breaks(B, H2, L2, C2, 10, 56) if x[0] <= cut]
        assert part == [x for x in full if x[0] <= cut]


def test_app_strike_half_up():
    assert SR.app_strike(52050.0, 100) == 52100.0
    assert SR.app_strike(52049.9, 100) == 52000.0
    assert SR.app_strike(24012.5, 25) == 24025.0


# ------------------------------------------------------------------------------------------------ Dual Thrust
def test_dt_range():
    assert SR.dt_range([110, 105], [95, 98], [100, 102]) == pytest.approx(max(110 - 100, 102 - 95))
    assert np.isnan(SR.dt_range([], [], []))


def test_dt_breaks_first_per_side_and_window():
    rows = np.arange(375)
    c = np.full(375, 100.0)
    c[3] = 130                                                   # before 09:20: ignored
    c[50] = 106; c[51] = 107; c[200] = 94; c[330] = 80           # 330 after 14:30: ignored
    out = SR.dt_breaks(c, rows, 100.0, 10.0, 0.5, 5, 315)
    assert out == [(50, 1), (200, -1)]
    assert SR.dt_breaks(c, rows, 100.0, float("nan"), 0.5, 5, 315) == []
    assert SR.dt_breaks(c, rows, float("nan"), 10.0, 0.5, 5, 315) == []
    c2 = c.copy(); c2[50:52] = np.nan                            # a gap: the next break counts
    assert SR.dt_breaks(c2, rows, 100.0, 10.0, 0.5, 5, 315)[0] == (200, -1)


def test_dt_no_lookahead():
    rows = np.arange(375)
    c = _walk(375, 11)
    full = SR.dt_breaks(c, rows, c[0], 4.0, 0.3, 5, 315)
    for cut in (60, 150, 300):
        c2 = c.copy(); c2[cut + 1:] = 1e6
        part = [x for x in SR.dt_breaks(c2, rows, c[0], 4.0, 0.3, 5, 315) if x[0] <= cut]
        assert part == [x for x in full if x[0] <= cut]


# ------------------------------------------------------------------------------------------------ regimes
def test_path_measures_trend_and_chop():
    m = np.arange(375)
    c = 100 + 0.01 * m                                           # straight up: ER 1
    cash, rng, er = SR.path_measures(m, c, c + 0.005, c - 0.005, c)
    assert er == pytest.approx(1.0) and cash == pytest.approx(3.74, abs=0.01)
    c2 = 100 + np.where((m // 5) % 2 == 0, 0.5, -0.5)            # zig-zag: ER near 0
    _, _, er2 = SR.path_measures(m, c2, c2, c2, c2)
    assert er2 < 0.05


def test_path_measures_short_gap_and_upto():
    m = np.arange(375); c = 100 + 0.01 * m
    assert np.isnan(SR.path_measures(m[:1], c[:1], c[:1], c[:1], c[:1])[2])
    c3 = c.copy(); c3[100:200] = np.nan                          # a gap: measured on what printed
    assert np.isfinite(SR.path_measures(m, c3, c3, c3, c3)[2])


def test_path_measures_upto_no_lookahead():
    m = np.arange(375); c = _walk(375, 5)
    a = SR.path_measures(m, c, c + 1, c - 1, c, upto=120)
    c2 = c.copy(); c2[121:] = 1e5
    b = SR.path_measures(m, c2, c2 + 1, c2 - 1, c2, upto=120)
    assert a == b


def test_label_rules():
    thr = dict(er_hi=0.5, er_lo=0.2, cash_med=0.6, range_med=1.0)
    assert SR.label(1.0, 1.5, 0.6, thr) == "trending"
    assert SR.label(0.1, 0.8, 0.1, thr) == "sideways"
    assert SR.label(0.1, 1.5, 0.1, thr) == "mixed"
    assert SR.label(1.0, 1.5, 0.3, thr) == "mixed"
    assert SR.label(float("nan"), 1, 1, thr) == "unknown"
    t = SR.thresholds([1, 2, 3], [1, 2, 3], [0.1, 0.5, 0.9])
    assert t["cash_med"] == 2 and t["er_lo"] < t["er_hi"]


# ------------------------------------------------------------------------------------------------ flow
def test_flow_grid_and_score():
    # one day: minute 10 a CE trades up (buyer 100), a PE trades down (seller 50); minute 11 a CE trades down (seller 30)
    di = np.array([0, 0, 0, 0])
    m = np.array([10, 10, 11, 12])
    side = np.array(["C", "P", "C", "C"])
    dp = np.array([1.0, -1.0, -2.0, 1.0])
    doi = np.array([10.0, 5.0, 0.0, 99.0])
    vol = np.array([100.0, 50.0, 30.0, 1000.0])
    valid = np.array([True, True, True, False])                  # the last row is outside ATM +- 2: not counted
    F = SR.flow_grid(di, m, side, dp, doi, vol, valid, 1)[0]
    assert F[10].tolist() == [100, 0, 0, 50, 10 - (-5), 150]
    assert F[11].tolist() == [0, 30, 0, 0, 0, 30] and F[12].sum() == 0
    sc, oi = SR.flow_score(F, 15)
    assert np.isnan(sc[5])                                       # no volume yet
    assert sc[10] == pytest.approx((100 - (0 - 50)) / 150)
    assert sc[11] == pytest.approx((100 - 30 + 50) / 180) and oi[11] == pytest.approx(15)
    assert sc[24] == pytest.approx((100 - 30 + 50) / 180)        # the window 10..24 still holds minutes 10 and 11
    assert sc[25] == pytest.approx(-1.0)                         # 11..25: only the CE seller
    assert np.isnan(sc[40])                                      # window 26..40: nothing traded


def test_flow_score_no_lookahead():
    F = RNG.uniform(0, 100, (375, 6))
    a, ao = SR.flow_score(F, 15)
    F2 = F.copy(); F2[201:] = 1e6
    b, bo = SR.flow_score(F2, 15)
    assert np.allclose(a[:201], b[:201]) and np.allclose(ao[:201], bo[:201])


def test_flow_side():
    assert SR.flow_side(0.3, 10, 0.2) == 1
    assert SR.flow_side(0.3, -10, 0.2) == 0                      # OI disagrees
    assert SR.flow_side(-0.3, -1, 0.2) == -1
    assert SR.flow_side(0.1, 10, 0.2) == 0
    assert SR.flow_side(float("nan"), 1, 0.2) == 0


# ------------------------------------------------------------------------------------------------ slot model
def _cands(seed=3, n=200):
    r = np.random.default_rng(seed)
    out = []
    for j in range(n):
        d = 700000 + int(r.integers(0, 10))
        er = int(r.integers(5, 356))
        out.append(dict(und="NIFTY", day=d, er=er, brk=0.0, _x=int(r.integers(1, 60)), _f=bool(r.random() > 0.1), id=j))
    return out


def test_lazy_walk_equals_r196_ms():
    cs = _cands()
    pr = lambda c: dict(filled=c["_f"], exit_row=c["er"] + c["_x"], cost=1.0)
    a = SR.lazy_walk(cs, pr, cap=3)
    pool = [dict(c, filled=c["_f"], exit_row=c["er"] + c["_x"], cost=1.0) for c in cs]
    b = R.walk(pool, "MS", max_per_index_day=3)
    assert [c["id"] for c in a] == [c["id"] for c in b]


def test_lazy_walk_cooldown_and_cap_and_unfilled():
    cs = [dict(day=1, er=e) for e in (60, 65, 70, 75, 80, 90, 100)]
    pr = lambda c: dict(filled=c["er"] != 80, exit_row=c["er"] + 7)
    out = SR.lazy_walk(cs, pr, cap=10, cooldown=True)
    # 60 exits at 67 (its bar starts 65): 65's signal bar starts 60 -> skip; 70's starts 65 -> skip (not after the exit's
    # bar); 75's starts 70 -> taken, exits 82; 80 open anyway; 90 taken (bar 85 > 80), exits 97; 100 skipped (bar 95 is the exit bar)
    assert [c["er"] for c in out] == [60, 75, 90]
    ms = SR.lazy_walk(cs, pr, cap=10, cooldown=False)            # plain MS: a new entry once er > the exit row
    assert [c["er"] for c in ms] == [60, 70, 90, 100]
    assert len(SR.lazy_walk(cs, pr, cap=2, cooldown=True)) == 2
    assert SR.lazy_walk([], pr) == []


# ------------------------------------------------------------------------------------------------ verdict helpers
def test_screen():
    s = dict(trades=100, pf=1.31, day_t=2.0, max_dd=40_000)
    assert SR.screen(s)["all"]
    assert not SR.screen(dict(s, pf=1.30))["all"]
    assert not SR.screen(dict(s, day_t=1.99))["all"]
    assert not SR.screen(dict(s, max_dd=40_001))["all"]
    assert not SR.screen(dict(trades=0, pf=None, day_t=None, max_dd=0))["all"]


def test_percentile_and_cost():
    assert SR.percentile(10, [1, 2, 3, 20]) == 75.0
    assert SR.percentile(0, [1, 2]) == 0.0
    assert np.isnan(SR.percentile(1, []))
    assert SR.cost_net(100, 110, 75, 60, 1) == pytest.approx(750 - 60)
    assert SR.cost_net(100, 110, 75, 60, 3) == pytest.approx(750 - 180)


def test_p_one_sided():
    assert SR.p_one_sided(None, 10) is None
    assert SR.p_one_sided(2.0, 2) is None
    assert 0.02 < SR.p_one_sided(2.0, 100) < 0.03
