"""R198 tests: the simulator equals R29's / R196's with the base settings, each switch does what it says, and the strict
one-position walk. Synthetic data only (no lake needed). Plain-English notes, 29 Nov 2026."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as K  # noqa: E402
import r198sim as SM  # noqa: E402
import r198gap as G  # noqa: E402
import r198overlap as O  # noqa: E402
import liq196sim as LSM  # noqa: E402
import sim as S29  # noqa: E402


def _path(seed, n=375, p0=100.0, gaps=True):
    rng = np.random.default_rng(seed)
    c = p0 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.r_[p0, c[:-1]] * (1 + rng.normal(0, 0.002, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.004, n)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.004, n)))
    v = rng.choice([0.0, 50.0, 5000.0], n)
    P = np.vstack([o, h, l, c, v])
    if gaps:
        P[:, rng.choice(n, 10, replace=False)] = np.nan
    return P


BASE = G.cfg_of()


@pytest.mark.parametrize("seed", range(40))
def test_base_equals_r29_and_r196(seed):
    P = _path(seed)
    t, sq, qty = 30 + seed, 365 if seed % 2 else 350, [25.0, 65.0, 120.0, 20.0][seed % 4]
    a = SM.run_x1(P, t, sq, qty, BASE)
    b = S29.run(P, t, sq, "X1", qty)
    c = LSM.x1(P, t, sq, 0.30, 1000.0, 500.0, 60, qty, 1.0, LSM.INF, LSM.INF, 0.0)
    for x in (b[:4], c):
        assert np.allclose([a[0], a[1]], [x[0], x[1]], equal_nan=True) and a[2] == x[2] and a[3] == x[3]
    a2 = SM.run_x1(P, t, sq, qty, BASE, 2.0)                       # 2x slippage too
    b2 = S29.run(P, t, sq, "X1", qty, 2.0)
    assert np.allclose([a2[0], a2[1]], [b2[0], b2[1]], equal_nan=True) and a2[2] == b2[2]


def test_fill_at_signal_close():
    P = _path(1, gaps=False)
    P[3, 50], P[0, 51] = 100.0, 110.0
    P[4, 46:51] = 0.0                                                 # nothing traded: 4 ticks
    e0 = SM.run_x1(P, 50, 365, 65.0, BASE)[0]
    e1 = SM.run_x1(P, 50, 365, 65.0, G.cfg_of(fill="signal_close"))[0]
    assert e0 == pytest.approx(S29._r2(110.0 * 1.0005) + 4 * 0.05)
    assert e1 == pytest.approx(S29._r2(100.0 * 1.0005) + 4 * 0.05)
    P[3, 50] = np.nan                                                 # no close at the signal minute: no fill
    assert np.isnan(SM.run_x1(P, 50, 365, 65.0, G.cfg_of(fill="signal_close"))[0])


def test_slippage_modes():
    P = _path(2, gaps=False)
    P[0, 51] = 100.0
    P[4, 46:51] = 0.0
    assert SM.run_x1(P, 50, 365, 65.0, G.cfg_of(slip="1tick"))[0] == pytest.approx(100.05)
    assert SM.run_x1(P, 50, 365, 65.0, G.cfg_of(slip="zero"))[0] == pytest.approx(100.0)


def test_time_stop_none_holds_to_square_off():
    P = np.full((5, 375), 100.0)
    P[4] = 1000.0
    a = SM.run_x1(P, 20, 365, 65.0, BASE)
    b = SM.run_x1(P, 20, 365, 65.0, G.cfg_of(tstop=None))
    assert a[3] == SM.R_TIME and a[2] == 21 + 60
    assert b[3] == SM.R_SQ and b[2] == 365
    assert SM.run_x1(P, 20, 365, 65.0, G.cfg_of(tstop=30))[2] == 21 + 30


def test_square_off_row_means_no_fill():
    P = _path(3, gaps=False)
    assert np.isnan(SM.run_x1(P, 364, 365, 65.0, BASE)[0])


def test_charges():
    d = date(2025, 3, 3).toordinal()
    app, dated = SM.charge(False, 100.0, 75, d, False, "app"), SM.charge(False, 100.0, 75, d, False, "dated")
    assert dated < app                                               # STT 0.1% then vs today's 0.15%
    assert SM.charge(True, 100.0, 75, d, False, "none") == 0.0
    assert SM.net(100.0, 110.0, 75, d, False, "none") == pytest.approx(750.0)
    n_app = SM.net(100.0, 110.0, 75, d, False, "app")
    assert n_app == pytest.approx(750.0 - float(S29.charges(np.array([100.0]), np.array([110.0]), np.array([75.0]))[0]))


def test_lot_for():
    assert SM.lot_for("NIFTY", date(2024, 8, 1), "dated") == 25
    assert SM.lot_for("NIFTY", date(2024, 8, 1), "current") == 65
    assert SM.lot_for("MIDCPNIFTY", date(2026, 5, 1), "current") == 120


def test_waterfall_is_cumulative():
    w = G.waterfall_cfgs()
    assert [lab for lab, _ in w] == list(G.ONE_AT_A_TIME)
    assert w[0][1]["fill"] == "signal_close" and w[0][1]["charges"] == "app"
    last = w[-1][1]
    assert (last["fill"], last["charges"], last["slip"], last["lots"], last["tstop"], last["strike_itm"]) == \
        ("signal_close", "dated", "1tick", "current", None, 1)
    assert last["start"] == date(2024, 7, 1)                         # period start never in the waterfall


# ------------------------------------------------------------------------------------------------ strict walk
D = date(2026, 1, 5)


def ev(arm, e, x, net=100.0, entry=100.0, qty=65.0, day=D, rank=(0,)):
    return dict(day=day, arm=arm, e=e, exit_row=x, rank=rank, entry=entry, qty=qty, net=net)


def test_liquidity_first_on_the_same_minute():
    out, cnt = O.strict_walk([ev("R72", 30, 60), ev("LIQ", 30, 50)], sized=False)
    assert [x["arm"] for x in out] == ["LIQ"] and cnt["busy"] == 1


def test_first_come_first_served_and_busy_until_exit():
    out, _ = O.strict_walk([ev("R72", 30, 60), ev("LIQ", 45, 70), ev("LIQ", 60, 80), ev("LIQ", 61, 90)], sized=False)
    assert [(x["arm"], x["e"]) for x in out] == [("R72", 30), ("LIQ", 61)]   # entry on the exit row is still busy


def test_one_a_day_per_arm_and_late_cut():
    out, cnt = O.strict_walk([ev("R72", 30, 40), ev("R72", 50, 60), ev("LIQ", 256, 300),
                              ev("R72", 30, 40, day=date(2026, 1, 6))], sized=False)
    assert len(out) == 2 and cnt["arm_done"] == 1 and cnt["late"] == 1


def test_budget_skip_frees_the_next_and_sizes():
    big = ev("R72", 30, 40, entry=700.0)                              # 700 x 65 = Rs 45,500 > Rs 40k
    small = ev("R72", 50, 60, entry=200.0)                            # Rs 13,000 -> 2 lots (cap)
    out, cnt = O.strict_walk([big, small], sized=True)
    assert [(x["e"], x["lots"]) for x in out] == [(50, 2)] and cnt["budget"] == 1
    out1, _ = O.strict_walk([big, small], sized=False)
    assert [(x["e"], x["lots"]) for x in out1] == [(30, 1)]
    liq = ev("LIQ", 70, 80, entry=100.0, qty=75.0)                   # Rs 7,500 -> 6, capped at 5
    assert O.strict_walk([liq], sized=True)[0][0]["lots"] == 5


def test_without_the_account_rule_arms_overlap():
    out, _ = O.strict_walk([ev("R72", 30, 60), ev("LIQ", 40, 70)], sized=False, account=False)
    assert len(out) == 2


def test_empty():
    out, cnt = O.strict_walk([], sized=True)
    assert out == [] and cnt["taken"] == 0
    s = O.period_stats([])
    assert all(v["stats"]["trades"] == 0 for v in s.values())


def test_period_stats_scales_by_lots():
    s = O.period_stats([dict(ev("R72", 30, 40, net=100.0, day=date(2026, 2, 2)), lots=2),
                        dict(ev("LIQ", 50, 60, net=-50.0, day=date(2025, 3, 3)), lots=3)])
    assert s["Jan - Oct 2026"]["stats"]["net"] == 200 and s["Jul 2024 - Dec 2025"]["stats"]["net"] == -150
