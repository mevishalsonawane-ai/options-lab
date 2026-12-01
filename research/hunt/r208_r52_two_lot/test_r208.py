"""Tests for R208 (PREREG.md, Amendment A): the 2-lot linked simulator by hand-worked cases (lot 1's target then lot 2 locked
at breakeven and stopped; lot 1 never fills and both stop at S0; lot 2's trail; the step lock; the time stop; a gap through
the lock; the lock acting only from the minute after lot 1's fill), a scramble guard (nothing read past the exit minute),
parity with r207sim's A4 partial pricing when the link is off (random paths, and R207's own rows where they are built), the
216-variant grid, the joint BH and the registry where it exists.

    python3 -m pytest research/hunt/r208_r52_two_lot/test_r208.py -q

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r208sim as S  # noqa: E402
import r208run as RR  # noqa: E402
import r207sim as S7  # noqa: E402
import r206sim as S6  # noqa: E402
import r207data as D  # noqa: E402
from research.validation import robust as RB  # noqa: E402

N = 375
LP = 100.5          # a breakeven premium for the hand cases


def _path(o, h=None, l=None, c=None, v=1e6):
    C = np.full((5, N), np.nan)
    for r, x in o.items():
        C[0, r] = x
        C[1, r] = (h or {}).get(r, x)
        C[2, r] = (l or {}).get(r, x)
        C[3, r] = (c or {}).get(r, x)
        C[4, r] = v
    return C


def flat(px=100.0, rows=range(0, N)):
    return {r: px for r in rows}


def _sim(C, tgt=110.0, lprem=LP, link=1, tr_gap=0.20, step_rs=0.0, stop_f=-1.0, tmax=0, qty=50.0, tk=1.0, arm2=-1.0,
         gap2=0.0):
    return S.simulate2(C, 5, 355, stop_f, tgt, lprem, link, tr_gap, step_rs, arm2, gap2, tmax, qty, tk, 2.0)


def _stop_px(lvl, ticks=1.0, tk=1.0):
    return float(S6._r2(lvl * 0.999)) - 2 * tk * ticks * 0.05


def _tgt_px(t, ticks=1.0, tk=1.0):
    return float(S6._r2(t * 0.9995)) - tk * ticks * 0.05


# ------------------------------------------------------------------------------------------------ by hand
def test_lot1_target_then_lot2_locked_at_breakeven_and_stopped():
    o = flat()
    o[9] = 101.0
    C = _path(o, h={8: 110.10}, l={8: 99.0, 9: 100.0})        # minute 8: high through 110 by a tick, low under the lock
    E, re_, x1, x2, ef, r1, r2, w1, w2, f1 = _sim(C)
    assert (E, ef) == (100.0, 5)
    assert re_ == pytest.approx(100.05 + 0.05)                 # 2-lot order: 100 lots of 50 a minute -> 1 tick
    assert (r1, w1, f1) == (8, S6.R_TARGET, 8)
    assert x1 == pytest.approx(_tgt_px(110.0))
    # 20% trail: 110.1 x 0.8 = 88.08 < 100.5, so the lock is breakeven; minute 8's own low (99) does not trigger it
    assert (r2, w2) == (9, S6.R_LOCK)
    assert x2 == pytest.approx(_stop_px(LP))


def test_lock_acts_only_from_the_next_minute():
    o = flat()
    for r in range(9, N):
        o[r] = 101.0
    C = _path(o, h={8: 110.10}, l={8: 90.0})                   # never below 100.5 again after minute 8
    r = _sim(C)
    assert r[6] == 355 and r[8] == S6.R_SQ                     # held to the 15:10 square-off
    C = _path(flat(), h={8: 110.04}, l={9: 99.0})              # a touch is not a fill: no link, no lock
    r = _sim(C)
    assert r[9] == -1 and r[8] == S6.R_SQ and r[7] == S6.R_SQ


def test_lot1_never_fills_both_stopped_at_s0():
    o = flat()
    o[7] = 75.0
    C = _path(o, l={7: 69.0})
    E, re_, x1, x2, ef, r1, r2, w1, w2, f1 = _sim(C, stop_f=0.30)
    assert (r1, r2, w1, w2, f1) == (7, 7, S6.R_STOP, S6.R_STOP, -1)
    assert x1 == x2 == pytest.approx(_stop_px(70.0))


def _rising():
    o = flat()
    for r in range(7, 12):
        o[r] = 100.0 + 6.0 * (r - 6)                           # 106 .. 130
    for r in range(12, N):
        o[r] = 118.0
    return o


def test_lot2_trail_10pct():
    C = _path(_rising(), h={7: 111.0, 11: 130.0}, l={12: 116.0})
    E, re_, x1, x2, ef, r1, r2, w1, w2, f1 = _sim(C, tr_gap=0.10)
    assert (r1, f1, w1) == (7, 7, S6.R_TARGET)
    assert (r2, w2) == (12, S6.R_LOCK)
    assert x2 == pytest.approx(_stop_px(117.0))                # 130 x 0.9
    E, re_, x1, x2, ef, r1, r2, w1, w2, f1 = _sim(C, tr_gap=0.20)   # 130 x 0.8 = 104: not hit, held to 15:10
    assert w2 == S6.R_SQ


def test_step_lock_and_a_gap_through_the_lock():
    # qty 50, target 110, best 130: k = floor(20 x 50 / 500) = 2 -> lock 100.5 + 2 x 500 / 50 = 120.5; minute 12 opens at
    # 118, under the lock: sold at the open
    C = _path(_rising(), h={7: 111.0, 11: 130.0}, l={12: 116.0})
    r = _sim(C, step_rs=500.0)
    assert (r[6], r[8]) == (12, S6.R_LOCK)
    assert r[3] == pytest.approx(_stop_px(118.0))
    o = _rising()
    o[12] = 115.0                                              # 10% trail at 117; a gap open at 115 sells at 115
    C = _path(o, h={7: 111.0, 11: 130.0}, l={12: 114.0})
    r = _sim(C, tr_gap=0.10)
    assert (r[6], r[8]) == (12, S6.R_LOCK)
    assert r[3] == pytest.approx(_stop_px(115.0))
    # the step lock: k = 1 needs +500 a lot above the target premium (10 points at qty 50)
    o = flat(106.0)                                            # opens above both locks; fill 106
    C = _path(o, h={8: 115.0, 9: 119.9}, l={10: 105.5})
    r = _sim(C, step_rs=500.0)                                 # best 119.9: k = 0 -> lock 100.5, low 105.5 holds
    assert r[8] == S6.R_SQ
    C = _path(o, h={8: 115.0, 9: 120.0}, l={10: 105.5})
    r = _sim(C, step_rs=500.0)                                 # best 120: k = 1 -> lock 110.5 from minute 10
    assert (r[6], r[8]) == (10, S6.R_LOCK) and r[3] == pytest.approx(_stop_px(106.0))   # minute 10 opens 106, under it



def test_time_stop():
    C = _path(flat(), c={9: 104.0})
    r = _sim(C, tmax=5)
    assert (r[5], r[6], r[7], r[8]) == (9, 9, S6.R_TIME, S6.R_TIME)  # fill minute 5 counted: 5 .. 9
    assert r[2] == r[3] == pytest.approx(float(S6._r2(104.0 * 0.9995)) - 0.05)
    o = flat()
    for k in range(8, N):
        o[k] = 101.0                                           # above the 100.5 lock
    C = _path(o, h={7: 111.0}, c={9: 104.0})
    r = _sim(C, tmax=5)                                        # lot 1 sold at 7; lot 2 keeps the time stop
    assert (r[5], r[7]) == (7, S6.R_TARGET) and (r[6], r[8]) == (9, S6.R_TIME)


def test_target_and_time_stop_in_the_same_minute():
    C = _path(flat(), h={9: 111.0}, c={9: 104.0})
    r = _sim(C, tmax=5)
    assert (r[5], r[7]) == (9, S6.R_TARGET) and (r[6], r[8]) == (9, S6.R_TIME)


def test_l_premiums_net_l():
    dn, b = S6.dn_of([date(2025, 6, 2)] * 3), np.zeros(3, bool)
    re_, q = np.array([100.1, 100.1, 100.1]), np.array([50.0, 50.0, 50.0])
    for L in (250.0, 500.0):
        lp = S6.target_prices(re_, q, L, dn, b)
        assert (S6.net(re_, lp, q, dn, b) >= L - 1e-6).all() and (S6.net(re_, lp - 0.05, q, dn, b) < L).all()
    be = S6.breakeven(re_, q, dn, b)
    assert np.allclose(S6.net(re_, be, q, dn, b), 0.0, atol=0.5)


# ------------------------------------------------------------------------------------------------ look-ahead
def _rand_paths(rng, k, vol=0.02):
    out = []
    for t in range(k):
        C = np.full((5, N), np.nan)
        p = 50 * np.exp(np.cumsum(rng.normal(0, vol, N)))
        C[0] = p
        C[3] = p * np.exp(rng.normal(0, 0.005, N))
        C[1] = np.maximum(C[0], C[3]) * 1.02
        C[2] = np.minimum(C[0], C[3]) * 0.98
        C[4] = rng.integers(0, 5000, N)
        if t % 3 == 0:
            C[:, rng.integers(5, N, 30)] = np.nan
        out.append(C)
    return out


def test_simulator_reads_nothing_after_its_exit():
    rng = np.random.default_rng(1)
    kw = [dict(tgt=55.0, lprem=50.3, tr_gap=0.1, stop_f=0.3, tmax=90), dict(tgt=52.0, lprem=50.5, step_rs=500.0, tmax=60),
          dict(tgt=53.0, lprem=50.2, tr_gap=0.2, stop_f=-1.0, tmax=0)]
    n = 0
    for C in _rand_paths(rng, 30):
        for k in kw:
            r = _sim(C, **k)
            xr = max(int(r[5]), int(r[6]))
            if xr < 0:
                continue
            n += 1
            assert RB.scramble_guard(lambda d, t_: tuple(np.round(np.array(_sim(d.T.copy(), **k), float), 9)), C.T.copy(), xr)
    assert n > 50


def test_lot2_level_before_lot1_fill_reads_nothing_after_it():
    """Until lot 1's fill minute, lot 2 behaves exactly as lot 1 (S0 only): scrambling the minutes after lot 1's fill never
    changes lot 1's exit or the fill minute."""
    rng = np.random.default_rng(2)
    seen = 0
    for C in _rand_paths(rng, 40, vol=0.01):
        r = _sim(C, tgt=52.0, lprem=50.4, tr_gap=0.1, stop_f=0.3, tmax=120)
        if r[9] < 0:
            continue
        seen += 1
        assert RB.scramble_guard(lambda d, t_: tuple(np.round(np.array(_sim(d.T.copy(), tgt=52.0, lprem=50.4, tr_gap=0.1,
                                                                             stop_f=0.3, tmax=120), float)[[1, 2, 5, 7, 9]], 9)),
                                 C.T.copy(), int(r[9]))
    assert seen > 5


# ------------------------------------------------------------------------------------------------ parity with R207's A4
A4 = [(T, s, M, tr) for T in (500, 1000, 1500) for s in (0.30, -1.0) for M in (30, 60, 120)
      for tr in ((0.10, 0.10), (0.20, 0.15))]          # R207's A4 trails (r207search.A4_TR)


def _parity(P, qty, days, bse, money=1):
    for T, s, M, (ta, tg) in A4:
        g7 = S7.geo(money=money, tgt_rs=float(T), stop_f=s, tmax=M, partial=dict(tr_arm=ta, tr_gap=tg))
        g8 = S.shape(money, T, s, None, None, M, tr_arm2=ta, tr_gap2=tg)
        for tk in (1.0, 2.0):
            a = S7.price(P, qty, days, bse, g7, tk)
            b = S.price2(P, qty, days, bse, g8, tk)
            assert np.allclose(a["net"], b["net"], equal_nan=True, rtol=0, atol=1e-9)
            assert np.allclose(a["real_x"], b["x1"], equal_nan=True) and np.allclose(a["real_x2"], b["x2"], equal_nan=True)
            for k in (0, 1):
                assert np.allclose(a["lot_nets"][k], b["lot_nets"][k], equal_nan=True, rtol=0, atol=1e-9)


def test_link_off_equals_r207_a4_on_random_paths():
    rng = np.random.default_rng(4)
    P = np.stack(_rand_paths(rng, 24, vol=0.015))
    n = len(P)
    _parity(P, np.full(n, 75.0), np.array([date(2025, 6, 2)] * n), np.arange(n) % 4 == 0)


HAVE = D.PATHS.exists() and D.K6.DATASET.exists()


@pytest.mark.skipif(not HAVE, reason="R207 paths not built")
def test_link_off_equals_r207_a4_on_r207_rows():
    df, P = D.load(with_paths=True)
    for m in (0, 1):
        _parity(np.ascontiguousarray(P[m], dtype=np.float64), df.qty.values, df.day.values, df.bse.values, money=m)


def test_link_on_differs_only_after_lot1_fills():
    """With the link on, lot 1 is priced exactly as with the link off (lot 2 never changes lot 1), and on rows where lot 1's
    target never filled, lot 2 = lot 1 (shared S0 / time stop / square-off)."""
    rng = np.random.default_rng(6)
    P = np.stack(_rand_paths(rng, 40, vol=0.015))
    n = len(P)
    q, d, b = np.full(n, 75.0), np.array([date(2025, 6, 2)] * n), np.zeros(n, bool)
    off = S.price2(P, q, d, b, S.shape(1, 1000, 0.3, None, None, 60), 2.0)
    on = S.price2(P, q, d, b, S.shape(1, 1000, 0.3, 250, "TR10", 60), 2.0)
    assert np.allclose(off["x1"], on["x1"], equal_nan=True)
    nf = (on["f1"] < 0) & np.isfinite(on["x1"])
    assert nf.any() and np.allclose(on["x1"][nf], on["x2"][nf])
    assert ((on["f1"] >= 0) == (on["why1"] == S6.R_TARGET)).all()


# ------------------------------------------------------------------------------------------------ grid, BH, registry
def test_grid_is_the_prereg_216():
    V = RR.grid()
    assert len(V) == 216 and len({v[0] for v in V}) == 216
    assert {v[4]["X"] for v in V} == {"TR10", "TR20", "STEP500"} and {v[4]["L"] for v in V} == {0.0, 250.0, 500.0}
    assert {v[4]["T"] for v in V} == {1000.0, 1500.0, 2000.0} and {v[4]["M"] for v in V} == {60, 90}
    assert {v[4]["S0"] for v in V} == {-1.0, 0.30} and {v[4]["money"] for v in V} == {0, 1}


def test_joint_bh_counts_both_sets():
    p8, p7 = np.array([0.001, 0.5]), np.r_[np.full(98, 0.9)]
    q, n = RB.bh(np.r_[p8, p7])[:2], 100
    got, cnt = RR.joint_q(p8, p7)
    assert cnt == n and np.allclose(got, q) and got[0] == pytest.approx(0.001 * 100)


@pytest.mark.skipif(not RR.REGISTRY.exists(), reason="registry not written yet")
def test_registry_consistent():
    reg = pd.read_csv(RR.REGISTRY)
    assert len(reg) == 216 and reg.id.is_unique
    assert (reg.q >= reg.p - 1e-12).all()
    for _, r in reg.iterrows():
        g = all(r[f"{b}_trades"] > 0 and r[f"{b}_win"] >= 0.65 - 1e-12 and r[f"{b}_net"] > 0 for b in D.BLOCK_NAMES)
        assert bool(r.goal) == g, r.id
        for b in D.BLOCK_NAMES:
            assert abs(r[f"{b}_win"] - min(r[f"{b}_win_l1"], r[f"{b}_win_l2"])) < 1e-4, r.id
    assert not (reg.finalist_ok & ~(reg.goal & reg.neighbours_ok & reg.dd_ok & (reg.q <= 0.10))).any()
    fin = json.loads(RR.FINALISTS.read_text())
    assert len(fin["finalists"]) <= 3 and all(c["reproduces_T3"] for c in fin["checks"])
