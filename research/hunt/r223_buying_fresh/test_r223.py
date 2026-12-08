"""R223 tests: pricing, the trade walk, the calendar, and the look-ahead guard on every signal (synthetic data, no cache
needed). Run: python -m pytest research/hunt/r223_buying_fresh -q"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT / "research"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r223price as RP  # noqa: E402
import r223sig as RS  # noqa: E402
import r223study as ST  # noqa: E402
from validation import robust  # noqa: E402


# ------------------------------------------------------------------------------------------------ synthetic market
def sessions(n, start=date(2019, 1, 1)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


class Fake:
    def __init__(self, n=900, seed=0):
        rng = np.random.default_rng(seed)
        self.days = sessions(n)
        c = 10000 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
        self.c = c
        self.o = c * np.exp(rng.normal(0, 0.003, n))
        self.h = np.maximum(self.o, c) * (1 + np.abs(rng.normal(0, 0.004, n)))
        self.l = np.minimum(self.o, c) * (1 - np.abs(rng.normal(0, 0.004, n)))
        self.vix = 15 + 3 * np.abs(rng.normal(0, 1, n))


CAL = RP.Calib({1: 1.0, 2: 1.0, 3: 1.0, 6: 1.0, 7: 1.0}, list(np.arange(-4, 4.01, 0.5)), [1.0] * 17, [1.0] * 17)


# ------------------------------------------------------------------------------------------------ Black-Scholes
def test_bs_parity_and_implied_roundtrip():
    S, K, T, s = 25000.0, 25100.0, 5 / 365, 0.14
    c, p = RP.bs(S, K, T, s, 0), RP.bs(S, K, T, s, 1)
    assert abs((c - p) - (S - K)) < 1e-6                 # put-call parity at r = 0
    assert abs(RP.implied(c, S, K, T, 0) - s) < 1e-4
    assert abs(RP.implied(p, S, K, T, 1) - s) < 1e-4
    assert np.isnan(RP.implied(0.0, S, K, T, 0))          # below intrinsic / zero: no volatility


def test_bs_expired_is_intrinsic():
    assert RP.bs(100, 90, 0.0, 0.2, 0) == 10
    assert RP.bs(100, 90, 0.0, 0.2, 1) == 0


def test_t_years_counts_to_1530_on_expiry():
    d = date(2025, 1, 2)
    assert abs(RP.t_years(d, d, 15 * 60 + 20) * 365 - 10 / 1440) < 1e-9
    assert abs(RP.t_years(d, d + timedelta(days=7), 15 * 60 + 30) * 365 - 7) < 1e-9


def test_calib_skew_interpolates_and_k_falls_back():
    cal = RP.Calib({1: 1.2, 6: 0.9}, [-1, 0, 1], [1.5, 1.0, 1.0], [1.0, 1.0, 1.3])
    assert cal.kf(1) == 1.2 and cal.kf(4) == 0.9 and cal.kf(0) == 1.2
    s_put = cal.sigma(20.0, 25000, 24500, 5 / 365, 6, 1)
    assert s_put > 0.18                                   # put wing richer than ATM


# ------------------------------------------------------------------------------------------------ calendar
def test_weekly_expiries_thursday_then_tuesday_and_holiday_shift():
    days = [d for d in sessions(400, date(2025, 6, 2)) if d != date(2025, 7, 3)]   # a Thursday holiday
    ex = [days[i] for i in RS.weekly_expiries(days)]
    assert date(2025, 7, 2) in ex                         # moved to the Wednesday before
    assert all(d.weekday() == 3 for d in ex if date(2025, 6, 2) <= d <= date(2025, 8, 28) and d != date(2025, 7, 2))
    assert all(d.weekday() == 1 for d in ex if d >= date(2025, 9, 2))


# ------------------------------------------------------------------------------------------------ trade walk
def market(seed=0):
    D = Fake(seed=seed)
    return D, RP.ProxyMarket(D, CAL, RS.expiry_dates(D.days))


def test_trade_never_holds_into_expiry_and_one_session_is_same_day():
    D, M = market()
    for t in range(300, 340):
        r = RP.trade(M, D, t, [(0, 0), (1, 0)], 3, None, None)
        ed = r["exp"]
        assert D.days[r["x"]] < ed                         # out by the session before expiry
        r1 = RP.trade(M, D, t, [(0, 0), (1, 0)], 1, None, None)
        assert r1["x"] == t


def test_stop_and_target_and_costs_order():
    D, M = market(1)
    seen = set()
    for t in range(300, 600):
        r = RP.trade(M, D, t, [(0, 0)], 3, 0.30, 0.40)
        if r is None:
            continue
        seen.add(r["reason"])
        assert r["net2x"] <= r["net1x"] + 1e-9             # 2x always costs more
        if r["reason"] == "stop":
            assert r["val"] <= r["prem"] * 0.70 + 1e-6
        if r["reason"] == "target":
            assert r["val"] >= r["prem"] * 1.40 - 1e-6
    assert {"stop", "target"} <= seen


def test_event_rule_may_exit_on_expiry_session():
    D, M = market(2)
    ex = RS.weekly_expiries(D.days)
    e = int(ex[20])
    r = RP.trade(M, D, e - 1, [(0, 0), (1, 0)], 1, None, None, ("event", e))
    assert r["x"] == e and r["exp"] == D.days[e]


def test_walk_one_position_at_a_time():
    T = {"S": {1: dict(x=3, net2x=1.0), 2: dict(x=2, net2x=1.0), 4: dict(x=6, net2x=1.0), 7: dict(x=7, net2x=1.0)}}
    enter = np.zeros(10, bool)
    enter[[1, 2, 4, 7]] = True
    got = ST.walk(enter, np.zeros(10, int), "S", T, {1, 2, 4, 7})
    assert [r["x"] for r in got] == [3, 6, 7]


def test_mc_ruin_extremes():
    assert ST.mc_ruin(np.full(100, -1000.0), 50)["p_ruin"] == 1.0
    assert ST.mc_ruin(np.full(100, 100.0), 50)["p_ruin"] == 0.0


def test_grid_is_93_and_names_unique():
    V = ST.variants()
    assert len(V) == 93
    assert len({v["name"] for v in V}) == 93
    assert {f: sum(v["fam"] == f for v in V) for f in ("F1", "F2", "F3", "F4", "F6")} == dict(F1=36, F2=8, F3=24, F4=9, F6=16)


# ------------------------------------------------------------------------------------------------ the look-ahead guard
@pytest.mark.parametrize("fam,p", [("F1", dict(trigger=("rv", 1.0))), ("F1", dict(trigger=("pct", 0.2))),
                                   ("F1", dict(trigger=("har", 1.0))), ("F3", dict(n=20, vixf=True)),
                                   ("F4", dict(trigger="nr7in")), ("F4", dict(trigger="rvlow")),
                                   ("F6", dict(trigger="calm"))])
def test_signals_scramble_guard(fam, p):
    D = Fake(n=1300, seed=5)
    base = np.column_stack([D.o, D.h, D.l, D.c, D.vix])

    class DD:
        pass

    def fn(data, t):
        d = DD()
        d.days = D.days
        d.o, d.h, d.l, d.c, d.vix = (np.abs(data[:, k]) + 1.0 for k in range(5))
        e, s = RS.decide(fam, p, RS.Features(d))
        return np.array([float(e[t + 1]), float(s[t + 1])])

    for t in (700, 900, 1100):
        assert robust.scramble_guard(fn, base, t, tries=2)


def test_scramble_guard_catches_a_leak():
    D = Fake(n=600, seed=6)
    base = np.column_stack([D.o, D.h, D.l, D.c, D.vix])

    def leaky(data, t):
        return float(data[t + 1, 3] > data[t, 3])          # peeks at the next close

    assert not robust.scramble_guard(leaky, base, 300, tries=2)


def test_har_uses_only_earlier_years():
    D = Fake(n=1400, seed=8)
    yrs = np.array([d.year for d in D.days])
    a = RS.har_forecast(D.c, yrs)
    c2 = D.c.copy()
    y = 2022
    first = int(np.nonzero(yrs == y)[0][0])
    c2[first + 10:] = c2[first + 10:] * np.exp(np.random.default_rng(1).normal(0, 0.05, len(c2) - first - 10)).cumprod()
    b = RS.har_forecast(c2, yrs)
    assert np.allclose(a[first:first + 10], b[first:first + 10], equal_nan=True)


# ------------------------------------------------------------------------------------------------ Amendment B
def test_f7_grid_and_names():
    V = ST.variants_all()
    assert len(V) == 103 and len({v["name"] for v in V}) == 103
    assert [v["id"] for v in V] == list(range(103))


def test_monthly_calendar_last_thursday_then_tuesday():
    days = sessions(500, date(2025, 1, 1))
    ex = RS.monthly_expiry_dates(days)
    assert date(2025, 1, 30) in ex and date(2025, 9, 30) in ex and date(2025, 12, 30) in ex


def test_month_rule_needs_room_before_expiry():
    D = Fake(seed=3)
    M = RP.ProxyMarket(D, CAL, RS.monthly_expiry_dates(D.days), monthly=True)
    ex = RS.monthly_expiry_dates(D.days)
    pos = {d: i for i, d in enumerate(D.days)}
    e = [x for x in ex if x in pos][10]
    t_close = pos[e] - 5                                  # 5 sessions before expiry: a 5-session hold has no room
    assert RP.trade(M, D, t_close, [(0, 0)], 5, None, None, ("month", 5)) is None
    t_far = pos[e] - 12
    r = RP.trade(M, D, t_far, [(0, 0)], 5, None, None, ("month", 5))
    assert r is not None and r["x"] == t_far + 4 and r["exp"] == e


@pytest.mark.parametrize("p", [dict(kind="trend", n=20), dict(kind="vol", trigger=("rv", 1.0)), dict(kind="drift", sma=True)])
def test_f7_scramble_guard(p):
    D = Fake(n=1300, seed=9)
    base = np.column_stack([D.o, D.h, D.l, D.c, D.vix])

    class DD:
        pass

    def fn(data, t):
        d = DD()
        d.days = D.days
        d.o, d.h, d.l, d.c, d.vix = (np.abs(data[:, k]) + 1.0 for k in range(5))
        e, s = RS.decide("F7", p, RS.Features(d))
        return np.array([float(e[t + 1]), float(s[t + 1])])

    for t in (700, 1100):
        assert robust.scramble_guard(fn, base, t, tries=2)


def test_real_missing_leg_is_intrinsic_not_zero():
    """Amendment C: a leg with no 15:20 print is valued at intrinsic on the 15:20 index."""
    class R:
        days = sessions(3)
        idx = np.full((3, 4, 375), 25000.0)
        def path(self, i, e, rt, K):
            return None
    D = Fake(n=3)
    D.days = R.days
    M = RP.RealMarket(D, R())
    assert M.leg_mark(1, D.days[2], 0, 24400.0)[0] == 600.0      # call 600 in the money
    assert M.leg_mark(1, D.days[2], 1, 24400.0)[0] == 0.0
