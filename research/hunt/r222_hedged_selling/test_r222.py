"""R222 tests: leg pricing, the charges of a four-leg structure, the margin model, wings first in / last out, the exits
(target, stop, daily cap, per-leg stop, time), fills never at the decision bar, and the look-ahead guard on every decision
rule. Synthetic data only (no store needed).

    python3 -m pytest research/hunt/r222_hedged_selling/test_r222.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r222sim as SM  # noqa: E402

N = 375


def _paths(prices, L=4, R=N, vol=100.0):
    """Flat O H L C V paths; prices[k] a scalar or an (R,) array per leg."""
    P = np.zeros((L, 5, R))
    for k in range(L):
        p = np.broadcast_to(np.asarray(prices[k], float), (R,))
        P[k, 0] = P[k, 1] = P[k, 2] = P[k, 3] = p
        P[k, 4] = vol
    return P


def _condor():
    # order as r222study.legs: call wing, put wing, call short, put short
    sgn = np.array([1, 1, -1, -1], np.int64)
    grp = np.array([0, 1, 0, 1], np.int64)
    isC = np.array([True, False, True, False])
    K = np.array([25300.0, 24700.0, 25100.0, 24900.0])
    return sgn, grp, isC, K


def _sim(Pl, e=6, end=360, qty=75.0, tg=0.5, sk=1.5, lf=-1.0, cf=-1.0, S=None):
    sgn, grp, isC, K = _condor()
    S = np.full(Pl.shape[2], 25000.0) if S is None else S
    return SM.simulate(Pl, sgn, grp, isC, K, S, e, end, qty, tg, sk, lf, cf, SM.CAP)


# ------------------------------------------------------------------------------------------------ order of the legs
def test_wings_first_in_last_out():
    sgn, grp, _, _ = _condor()
    entry, exit_ = SM.orders(sgn)
    assert [sgn[k] for k in entry] == [1, 1, -1, -1]
    assert [sgn[k] for k in exit_] == [-1, -1, 1, 1]
    assert not SM.naked_ever(sgn, grp, entry, exit_)
    # the wrong order (shorts first) is caught
    assert SM.naked_ever(sgn, grp, list(reversed(entry)), exit_)
    assert SM.naked_ever(sgn, grp, entry, list(reversed(exit_)))
    s2 = np.array([1, -1]); g2 = np.array([1, 1])
    e2, x2 = SM.orders(s2)
    assert e2 == [0, 1] and x2 == [1, 0] and not SM.naked_ever(s2, g2, e2, x2)


# ------------------------------------------------------------------------------------------------ exits
def test_time_exit_and_credit():
    Pl = _paths([20, 20, 60, 60])
    rs, ef, E, xr, X, xs, st = _sim(Pl)
    assert rs == SM.R_TIME and ef == 6 and (xr == 360).all() and (xs == 0).all()
    assert -(np.array([1, 1, -1, -1]) * E).sum() == pytest.approx(80.0)


def test_fill_is_next_minute_open_not_decision_close():
    Pl = _paths([20, 20, 60, 60])
    Pl[:, 3, 5] = 999.0               # the decision bar's close is never a fill
    Pl[:, 0, 6] = [21, 21, 61, 61]
    rs, ef, E, *_ = _sim(Pl, e=6)
    assert ef == 6 and list(E) == [21, 21, 61, 61]


def test_no_fill_when_a_leg_is_missing():
    Pl = _paths([20, 20, 60, 60])
    Pl[0, 0, 6:9] = np.nan
    rs, ef, *_ = _sim(Pl, e=6)
    assert rs == SM.R_NOFILL
    Pl = _paths([20, 20, 60, 60])
    Pl[0, 0, 6:8] = np.nan            # back on the third minute
    rs, ef, *_ = _sim(Pl, e=6)
    assert ef == 8


def test_no_credit_no_trade():
    rs, *_ = _sim(_paths([60, 60, 20, 20]))
    assert rs == SM.R_NOCREDIT


def test_target_fires_next_open():
    sh = np.full(N, 60.0)
    sh[100:] = 30.0                   # credit 80 -> MTM +60 at row 100's close >= 50% of 80
    Pl = _paths([20, 20, sh, sh])
    rs, ef, E, xr, X, xs, st = _sim(Pl, qty=1.0)
    assert rs == SM.R_TARGET and (xr == 101).all() and (xs == 0).all()


def test_stop_fires_and_uses_stop_slippage():
    sh = np.full(N, 60.0)
    sh[50:] = 130.0                   # MTM -140 <= -1.5 x 80
    Pl = _paths([20, 20, sh, sh])
    rs, ef, E, xr, X, xs, st = _sim(Pl, qty=1.0)
    assert rs == SM.R_STOP and (xr == 51).all() and (xs == 1).all()


def test_daily_cap():
    sh = np.full(N, 60.0)
    sh[30:] = 75.0                    # MTM -30 / unit x 75 = -2,250 (cap 2,000)
    Pl = _paths([20, 20, sh, sh])
    rs, ef, E, xr, *_ = _sim(Pl, qty=75.0, sk=-1.0, tg=-1.0)
    assert rs == SM.R_CAP and (xr == 31).all()


def test_cap_resets_each_session_on_a_multi_day_hold():
    R = 2 * N
    sh = np.full(R, 60.0)
    sh[100:N] = 70.0                  # day 1: -20 x 75 = -1,500 (under the cap)
    sh[N + 10:] = 80.0                # day 2: two shorts +10 = -20 x 75 from the day's start = -1,500: no cap
    Pl = _paths([20, 20, sh, sh], R=R)
    rs, ef, E, xr, *_ = _sim(Pl, qty=75.0, sk=-1.0, tg=-1.0, end=N + 360)
    assert rs == SM.R_TIME and (xr == N + 360).all()


def test_per_leg_stop_closes_one_side_then_the_rest_at_time():
    cs = np.full(N, 60.0)
    cs[40:] = 80.0                    # call short +33% >= 25%
    Pl = _paths([20, 20, cs, 60.0])
    rs, ef, E, xr, X, xs, st = _sim(Pl, qty=1.0, tg=-1.0, sk=-1.0, lf=0.25)
    assert xr[0] == 41 and xr[2] == 41 and xs[0] == 1 and xs[2] == 1        # call side (short, then its wing)
    assert xr[1] == 360 and xr[3] == 360 and xs[1] == 0                      # put side runs to the time exit


def test_stale_leg_exit_is_against_us():
    Pl = _paths([20, 20, 60, 60])
    Pl[2, :4, 300:] = np.nan          # call short drifted out of the chain
    S = np.full(N, 25000.0)
    S[300:] = 25200.0                 # 100 in the money
    rs, ef, E, xr, X, xs, st = _sim(Pl, S=S)
    assert st[2] == 1 and X[2] == pytest.approx(100.0)   # max(last 60, intrinsic 100)
    Pl[0, :4, 300:] = np.nan          # call wing too: sold at intrinsic (0)
    S[300:] = 24900.0
    rs, ef, E, xr, X, xs, st = _sim(Pl, S=S)
    assert st[0] == 1 and X[0] == 0.0 and X[2] == pytest.approx(60.0)


# ------------------------------------------------------------------------------------------------ fills and charges
def test_leg_fills_2x_and_1x():
    sgn, grp, isC, K = _condor()
    Pl = _paths([20, 20, 60, 60], vol=0.0)               # no volume: 4 ticks
    E = np.array([20.0, 20, 60, 60])
    xr = np.full(4, 360)
    re, rx = SM.fills(Pl, sgn, 6, E, xr, E, np.zeros(4, int), 75.0, "2x")
    assert re[0] == pytest.approx(round(20 * 1.001, 2) + 2 * 4 * 0.05)            # wing bought
    assert re[2] == pytest.approx(round(60 * 0.999, 2) - 2 * 4 * 0.05)            # short sold
    assert rx[2] == pytest.approx(round(60 * 1.001, 2) + 2 * 4 * 0.05)            # short bought back
    assert rx[0] == pytest.approx(round(20 * 0.999, 2) - 2 * 4 * 0.05)            # wing sold
    re1, _ = SM.fills(Pl, sgn, 6, E, xr, E, np.zeros(4, int), 75.0, "1x")
    assert re1[2] > re[2] and re1[0] < re[0]
    _, rs = SM.fills(Pl, sgn, 6, E, xr, E, np.ones(4, int), 75.0, "2x")
    _, rt = SM.fills(Pl, sgn, 6, E, xr, E, np.ones(4, int), 75.0, "2x", tail=True)
    assert rs[2] == pytest.approx(round(60 * 1.002, 2) + 2 * 2 * 4 * 0.05)        # stop buy-back: 2 - FST, 2 x ticks
    assert rt[2] > rs[2] and rt[0] < rs[0]                                         # tail stress is worse


def test_charges_four_legs_every_order():
    sgn, *_ = _condor()
    re = np.array([20.0, 20.0, 60.0, 60.0])
    rx = np.array([10.0, 10.0, 30.0, 30.0])
    q, d = 75.0, SM.dn(date(2025, 6, 5).toordinal())
    tot = SM.charges(sgn, re, rx, q, d, d, False)
    # by hand: 8 orders; STT 0.1% (Oct 2024 - Mar 2026) on the sales: shorts' opening 60 x 2, wings' closing 10 x 2
    turnover = (20 + 20 + 60 + 60 + 10 + 10 + 30 + 30) * q
    sells = (60 + 60 + 10 + 10) * q
    buys = (20 + 20 + 30 + 30) * q
    exch = turnover * (0.0003503 + 0.000005)
    sebi = turnover * 1e-7
    want = 8 * 20 + sells * 0.001 + exch + sebi + buys * 0.00003 + (8 * 20 + exch + sebi) * 0.18
    assert tot == pytest.approx(want, abs=0.05)
    n = SM.net(sgn, re, rx, q, d, d, False)
    assert n == pytest.approx((80 - 40) * q - tot)
    # SENSEX on BSE rates is different
    assert SM.charges(sgn, re, rx, 20.0, d, d, True) != SM.charges(sgn, re, rx, 20.0, d, d, False)


def test_stt_only_on_sales():
    s = np.array([-1])
    d = SM.dn(date(2025, 6, 5).toordinal())
    a = SM.charges(s, np.array([100.0]), np.array([1.0]), 75.0, d, d, False)   # short sold at 100, bought back at 1
    b = SM.charges(np.array([1]), np.array([1.0]), np.array([100.0]), 75.0, d, d, False)   # long bought 1, sold 100
    assert a == pytest.approx(b, abs=0.02)            # same orders, the sale at 100 carries the STT either way


# ------------------------------------------------------------------------------------------------ margin
def test_margin_model():
    # Zerodha's 2020 comment: NIFTY 9600 / 9700 call spread, lot 75: SPAN 7,437 + exposure 14,370
    assert SM.margin(9600, 75, 1, (100,), False, date(2020, 6, 1)) == pytest.approx(7500 + 14400)
    # today's screen
    assert SM.margin_today("NIFTY", 1, (100,), False) == pytest.approx(6500 + 0.02 * 25144.3 * 65)
    assert SM.margin_today("NIFTY", 1, (200,), False) <= SM.LIMIT < SM.margin_today("NIFTY", 1, (300,), False)
    assert SM.margin_today("NIFTY", 1, (100,), True) > SM.LIMIT                    # expiry-day add-on
    assert SM.margin_today("NIFTY", 2, (100, 100), False) > SM.LIMIT               # any condor / fly
    assert SM.margin_today("SENSEX", 1, (300,), False) <= SM.LIMIT
    # the expiry add-on only from 20 Nov 2024
    a = SM.margin(20000, 50, 2, (100, 100), True, date(2024, 11, 19))
    b = SM.margin(20000, 50, 2, (100, 100), True, date(2024, 11, 21))
    assert b - a == pytest.approx(0.02 * 20000 * 50 * 2)
    # the wider side only (both sides cannot lose)
    assert SM.margin(20000, 50, 2, (100, 300), False, date(2023, 1, 2)) == pytest.approx(300 * 50 + 2 * 0.02 * 20000 * 50)


# ------------------------------------------------------------------------------------------------ the study's rules
def _study():
    pytest.importorskip("numba")
    try:
        import r222study as ST
    except Exception as ex:      # the R220 modules are in the repo; the stores are not needed for these tests
        pytest.skip(f"study import: {ex}")
    return ST


def test_variant_count_and_ids():
    ST = _study()
    V = ST.variants()
    assert len(V) == 461
    assert len({v["id"] for v in V}) == 461
    c = {}
    for v in V:
        c[v["fam"]] = c.get(v["fam"], 0) + 1
    assert c == {"1a": 216, "1b": 36, "1c": 36, "1d": 16, "2": 72, "3": 64, "4": 21}


def test_legs_geometry():
    ST = _study()
    L = ST.legs(25000.0, 0, 100, 200)
    assert [(c, k, s) for c, k, s, g in L] == [(True, 25300, 1), (False, 24700, 1), (True, 25100, -1), (False, 24900, -1)]
    assert [(c, k, s) for c, k, s, g in ST.legs(25000.0, 1, 0, 100)] == [(False, 24900, 1), (False, 25000, -1)]
    assert [(c, k, s) for c, k, s, g in ST.legs(25000.0, -1, 100, 200)] == [(True, 25300, 1), (True, 25100, -1)]


def _synthetic(nd=40, seed=1):
    rng = np.random.default_rng(seed)
    C = 20000 + np.cumsum(rng.normal(0, 3, size=nd * N)).reshape(nd, N)
    idx = np.stack([C - 1, C + 2, C - 2, C], axis=1)
    vix = 14 + np.cumsum(rng.normal(0, 0.01, size=nd * N)).reshape(nd, N)
    exp = np.zeros(nd, bool)
    exp[4::5] = True
    nxt = np.full(nd, -1)
    j = -1
    for i in range(nd - 1, -1, -1):
        if exp[i]:
            j = i
        nxt[i] = j
    dte = np.where(nxt >= 0, nxt - np.arange(nd), -1)
    days = np.arange(nd) + date(2025, 1, 6).toordinal()
    return idx, vix, exp, nxt, dte, days


@pytest.mark.parametrize("which", ["1a", "1b", "1c", "2", "3", "4"])
def test_lookahead_guard_on_every_decision_rule(which):
    """Every index minute and VIX value after a cut replaced by noise: no decision at or before the cut changes."""
    ST = _study()
    V = [v for v in ST.variants() if v["fam"] == which and v["dir"] not in ("D5S105", "D6S106", "D7S022")]
    rng = np.random.default_rng(3)
    idx, vix, exp, nxt, dte, days = _synthetic()
    hasopt = np.ones(len(days), bool)
    seen = set()
    for v in V:
        key = (v["days"], v.get("entry"), v["dir"], v.get("filt"))
        if key in seen:
            continue
        seen.add(key)
        base = ST.decide(v, idx, exp, vix, hasopt, dte, nxt, days)
        for _ in range(4):
            k, r = int(rng.integers(2, len(days))), int(rng.integers(0, 315))
            i2, v2 = idx.copy(), vix.copy()
            z = rng.normal(20000, 500, size=i2[:, 0].shape)
            for q in range(4):
                i2[k, q, r + 1:] = z[k, r + 1:]
                i2[k + 1:, q] = z[k + 1:]
            v2[k, r + 1:] = 99.0
            v2[k + 1:] = 99.0
            got = ST.decide(v, i2, exp, v2, hasopt, dte, nxt, days)
            b0 = [(i, t, s) for i, t, s, _ in base if (i, t) <= (k, r)]
            g0 = [(i, t, s) for i, t, s, _ in got if (i, t) <= (k, r)]
            assert b0 == g0, (v["id"], k, r)


def test_lookahead_guard_catches_a_leak():
    """A planted leak (direction from the day's 15:00 close) is caught by the same scramble."""
    ST = _study()
    idx, vix, exp, nxt, dte, days = _synthetic()

    def leaky(ix):
        return [(i, 14, int(np.sign(ix[i, 3, 345] - ix[i, 0, 0]))) for i in range(len(ix))]

    base = leaky(idx)
    i2 = idx.copy()
    i2[10, :, 20:] = idx[10, 0, 0] - 1000.0 * (base[10][2] or 1)      # rows after the decision row 14 only
    assert [x for x in base if x[0] <= 10] != [x for x in leaky(i2) if x[0] <= 10]


def test_ema_dirs_is_causal():
    ST = _study()
    idx = _synthetic()[0]
    a = ST.ema_dirs(idx)
    i2 = idx.copy()
    i2[7, :, 45:] = 0.0              # after the 09:59 bar of day 7 (affects later days only)
    b = ST.ema_dirs(i2)
    assert (a[:8] == b[:8]).all()
