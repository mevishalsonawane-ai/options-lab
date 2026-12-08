"""R216 tests (PREREG.md): every gate reads only inputs known at the signal minute; the no-progress overlay equals
r207sim's own no-progress exit; the variant list; and, when the R214 caches exist, parity with R214's S0.

    python -m pytest research/hunt/r216_app_lessons/test_r216.py -q

Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r216rules as R  # noqa: E402
from research.validation import robust as RB  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()


# ================================================================================================ the variant list
def test_variants_twenty_unique_names():
    v = R.variants()
    assert len(v) == 20
    names = [r.name for r in v]
    assert len(set(names)) == 20
    assert [r.name for r in v if r == R.PRIMARY[r.kind]] == list(R.PRIMARIES)
    assert R.neighbours_of("G1") == ["G1_0-60", "G1_0-90"]
    assert R.neighbours_of("X1") == ["X1_N10", "X1_N20", "X1_g0.03", "X1_g0.1"]


# ================================================================================================ G1 - G3
def test_time_gates_edges():
    e = np.array([0, 59, 60, 74, 75, 89, 90, 239, 240, 254, 255, 269, 270, 360])
    assert list(e[R.time_keep(R.PRIMARY["G1"], e)]) == [0, 59, 60, 74]
    assert list(e[R.time_keep(R.PRIMARY["G2"], e)]) == [75, 89, 90, 239, 240, 254]
    assert list(e[R.time_keep(R.PRIMARY["G3"], e)]) == [0, 59, 60, 74, 75, 89, 90, 239, 240, 254]
    assert list(e[R.time_keep(R.Rule("G2", 90, 270), e)]) == [90, 239, 240, 254, 255, 269]


def test_time_gate_empty():
    assert R.time_keep(R.PRIMARY["G1"], np.array([], int)).shape == (0,)


# ================================================================================================ G4
def test_lot_premium_last_closed_minute_before_signal():
    c = np.full(375, np.nan)
    c[40], c[42], c[45] = 100.0, 102.0, 999.0           # 45 is the signal minute itself: never read
    assert R.lot_premium(c, 45, 30) == 102.0 * 30
    c[44] = 101.0
    assert R.lot_premium(c, 45, 30) == 101.0 * 30


def test_lot_premium_missing_and_window():
    c = np.full(375, np.nan)
    c[30] = 100.0                                        # older than er_sig - 5: not read
    assert np.isnan(R.lot_premium(c, 40, 75))
    assert np.isnan(R.lot_premium(c, 0, 75))             # nothing before the open
    keep, st = R.premium_keep(R.PRIMARY["G4"], np.array([np.nan, 2999.0, 3000.0, 5000.0]))
    assert list(keep) == [True, False, True, True]
    assert list(st) == ["missing", "below", "pass", "pass"]


def test_lot_premium_scramble():
    rng = np.random.default_rng(1)
    for _ in range(50):
        c = 100 + rng.normal(0, 3, 375).cumsum()
        es = int(rng.integers(6, 370))

        def fn(block, t, es=es):
            return R.lot_premium(block, es, 50.0) >= 5000.0
        assert RB.scramble_guard(fn, c, es - 1)


# ================================================================================================ G5
def test_move_series_by_hand():
    cl = np.array([100, 101, 100, 102, 102, 103.02], float)
    a = R.move_series(cl, n=3)
    r = [np.nan, 0.01, 1 / 101, 0.02, 0.0, 0.01]
    assert np.isnan(a[:3]).all()
    assert a[3] == pytest.approx(np.mean(r[1:4]))
    assert a[5] == pytest.approx(np.mean(r[3:6]))
    b = cl.copy()
    b[1] = np.nan
    assert np.isnan(R.move_series(b, n=3)[1:5]).all() and np.isfinite(R.move_series(b, n=3)[5])


def _days(nd=4, seed=0, quiet_last=False):
    rng = np.random.default_rng(seed)
    cl = 20000 * np.exp(rng.normal(0, 4e-4, nd * 375).cumsum()).reshape(nd, 375)
    if quiet_last:
        cl[-1, 100:200] = cl[-1, 100]                    # a flat stretch: the lowest movement there is
    dn = np.arange(nd, dtype=np.int64) + 739000
    return dn, cl


def test_move_decide_reads_bar_before_signal_only():
    dn, cl = _days(quiet_last=True)
    M = R.MoveBars(dn, cl, 5)
    k, st = R.move_decide(M, R.PRIMARY["G5"], int(dn[-1]), 200)          # flat 100 .. 199: lowest
    assert (k, st) == (False, "low")
    k2, st2 = R.move_decide(M, R.PRIMARY["G5"], int(dn[0]), 30)          # day 1 bar 6: history short
    assert (k2, st2) == (True, "missing")


def test_move_decide_scramble_and_leaky_control():
    dn, cl = _days(nd=3, seed=3)
    flat = cl.reshape(-1)
    rule = R.PRIMARY["G5"]
    rng = np.random.default_rng(4)
    for es in rng.choice(np.arange(60, 370, 5), 15, replace=False):
        t = 2 * 375 + int(es) - 1

        def fn(block, t, es=int(es)):
            return R.move_decide_from_minutes(block, t, dn, rule, 5, int(dn[2]), es)
        assert RB.scramble_guard(fn, flat, t)

    def leaky(block, t):                                   # reads the signal bar's own move: must be caught
        return float(block[t + 5] / block[t] - 1.0) > 0
    assert not RB.scramble_guard(leaky, flat, 2 * 375 + 99)


# ================================================================================================ X1
def _paths(n=300, seed=7):
    rng = np.random.default_rng(seed)
    P = np.full((n, 5, 375), np.nan)
    for i in range(n):
        px = np.maximum(5.0, 120 * np.exp(rng.normal(0, rng.uniform(0.003, 0.02), 375).cumsum()))
        o = np.r_[px[0], px[:-1]]
        h = np.maximum(o, px) * (1 + rng.uniform(0, 0.01, 375))
        l_ = np.minimum(o, px) * (1 - rng.uniform(0, 0.01, 375))
        v = rng.integers(0, 3000, 375).astype(float)
        P[i] = np.stack([np.round(o, 2), np.round(h, 2), np.round(l_, 2), np.round(px, 2), v])
        for m in rng.choice(375, rng.integers(0, 6), replace=False):   # a few untraded minutes
            P[i, :, m] = np.nan
    e = rng.integers(10, 300, n)
    return P, e


def test_np_overlay_equals_r207_no_progress():
    pytest.importorskip("numba")
    for p in (HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
        sys.path.insert(0, str(p))
    import r206cfg  # noqa: F401
    import r206sim as S6
    import r207sim as S7
    assert S6.FS == R.COSTS["1x"][0] and S6.R_NP == R.R_NP
    P, e = _paths()
    qty = 75.0
    acted = 0
    for rule in [R.PRIMARY["X1"], *R.NEIGHBOURS["X1"]]:
        for tmax, stop in ((45, 0.30), (30, -1.0), (rule.N, -1.0), (90, -1.0)):
            for i in range(len(e)):
                args = (P[i], int(e[i]), 360, stop, -1.0, -1.0, -1.0, S6.NOSTEPS, 0.0, 1000.0, 500.0, -1.0, 0.0, tmax)
                base = S7.simulate(*args, 0, 0.0, qty, 1.0, 0.0, 1.0, 1.0)
                want = S7.simulate(*args, rule.N, rule.g, qty, 1.0, 0.0, 1.0, 1.0)
                a, xr, px = R.np_exit(P[i], int(base[3]), int(base[4]), rule.N, rule.g, qty, "1x")
                got_xr = xr if a else int(base[4])
                got_px = px if a else base[2]
                assert got_xr == int(want[4]), (rule, tmax, i, base, want)
                if np.isfinite(want[2]):
                    assert got_px == pytest.approx(want[2], abs=1e-9), (rule, tmax, i)
                if a:
                    acted += 1
                    assert int(want[5]) in (S6.R_NP, S6.R_TIME)      # a time stop at the same row sells the same
    assert acted > 50


def test_np_exit_never_before_fill_and_scramble():
    P, e = _paths(n=120, seed=9)
    rule = R.PRIMARY["X1"]
    for i in range(len(e)):
        ef = int(e[i])
        while ef < 375 and not np.isfinite(P[i, 0, ef]):
            ef += 1
        if ef + rule.N >= 370:
            continue
        a, xr, px = R.np_exit(P[i], ef, 360, rule.N, rule.g, 50.0, "s2")
        if a:
            assert xr == ef + rule.N - 1 and xr >= ef
        npend = ef + rule.N - 1

        def fn(block, t, ef=ef):
            C = block.reshape(375, 5).T
            return R.np_exit(C, ef, 360, rule.N, rule.g, 50.0, "s2")
        flat = np.ascontiguousarray(P[i].T).reshape(-1)          # minute-major, so "after t" = later minutes
        assert RB.scramble_guard(fn, flat, npend * 5 + 4)


def test_np_exit_engine_exit_first_stands():
    P, e = _paths(n=40, seed=11)
    for i in range(40):
        ef = int(e[i])
        a, xr, _ = R.np_exit(P[i], ef, ef + 14, 15, 0.05, 50.0, "s2")      # the engine already sold at ef + 14
        assert not a and xr == ef + 14
        a2, _, _ = R.np_exit(P[i], -1, -1, 15, 0.05, 50.0, "s2")           # no fill
        assert not a2


def test_np_exit_progress_means_no_cut():
    C = np.full((5, 375), np.nan)
    C[:, 50:100] = 100.0
    C[4, 50:100] = 500.0
    C[1, 55] = 106.0                       # best high +6% within 15 minutes: progress made
    assert not R.np_exit(C, 50, 99, 15, 0.05, 50.0, "s2")[0]
    a, xr, px = R.np_exit(C, 50, 99, 15, 0.10, 50.0, "s2")   # +10% needed: no progress, cut at 64
    assert a and xr == 64 and px == pytest.approx(np.round(100 * 0.999 * 100) / 100 - 2 * 1.0 * 0.05)
    C[2, 60] = np.nan                      # an untraded minute in the window: r207sim does not act
    assert not R.np_exit(C, 50, 99, 15, 0.10, 50.0, "s2")[0]


def test_np_force_for_twins():
    C = np.full((5, 375), np.nan)
    C[:, 50:100] = 100.0
    C[4, 50:100] = 500.0
    C[1, 55] = 130.0
    assert not R.np_exit(C, 50, 99, 15, 0.05, 50.0, "1x")[0]
    assert R.np_exit(C, 50, 99, 15, 0.05, 50.0, "1x", force=True)[0]


# ================================================================================================ R214 S0 parity
@pytest.mark.skipif(not (CACHE / "r214" / "chain_R51.npz").exists(), reason="R214 caches not in this container")
def test_parity_with_r214_s0():
    import r216study as ST
    out = ST.parity_only()
    ref = json.loads((HUNT / "r214_delta_strike/results/results.json").read_text())["results"]
    for sid, x in out.items():
        for k in ("pre", "T1", "T2", "T3", "T1T3", "whole"):
            assert (x[k]["trades"], x[k]["net"], x[k]["net_1x"]) == (ref[sid]["S0"][k]["trades"], ref[sid]["S0"][k]["net"],
                                                                     ref[sid]["S0"][k]["net_1x"])
