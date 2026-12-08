"""R225 tests (synthetic data, no cache needed): delivery costs at Rs 5,000, the ported market-lab exit, the signal and the
universe read only the past (scramble guard, a planted leak caught), and the corporate-action back-adjustment.

    python -m pytest research/hunt/r225_vcp -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(ROOT / "research")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r225study as S  # noqa: E402
from validation import robust  # noqa: E402


def test_costs_at_5000_include_dp_charge():
    flat = S.trade_net(100.0, 0.0, 5000.0, 0.0)
    # 50 shares, Rs 5,000: STT 0.2% + stamp 0.015% + tiny txn, plus Rs 15.93 DP = ~0.53%
    assert -0.56 < flat < -0.52
    big = S.trade_net(100.0, 0.0, 100_000.0, 0.0)
    assert -0.25 < big < -0.21                       # the DP charge is ~0.016% at Rs 1 lakh
    assert np.isnan(S.trade_net(6000.0, 0.1, 5000.0, 0.001))      # not one share fits


def test_slippage_costs_more():
    assert S.trade_net(250.0, 0.05, 5000.0, 0.001) < S.trade_net(250.0, 0.05, 5000.0, 0.0005)


def _f(o, h, l, c):
    n = len(c)
    return dict(o=np.array(o, float), h=np.array(h, float), l=np.array(l, float), c=np.array(c, float),
                atr=np.full(n, 2.0), n=n)


def test_follow_gap_through_stop_fills_at_open_and_stop_before_target():
    f = _f([100, 101, 95], [101, 102, 96], [99, 100, 94], [100, 101, 95])
    assert S.follow(f, 0, 97.0, "rr3_40") == (2, 95.0)                 # opened under the stop
    f = _f([100, 100], [130, 101], [96, 99], [101, 100])
    assert S.follow(f, 0, 97.0, "rr3_40") == (0, 97.0)                 # both in one bar: the stop
    f = _f([100, 105], [100.5, 120], [99.5, 104], [100, 118])
    assert S.follow(f, 0, 97.0, "rr3_40") == (1, 109.0)                # target 3R = 109


def _stock(n=700, seed=0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0008, 0.015, n)))
    o = c * np.exp(rng.normal(0, 0.004, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, n)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, n)))
    v = rng.integers(1000, 5000, n).astype(float)
    return np.column_stack([o, h, l, c, v])


@pytest.mark.parametrize("seed,t", [(1, 400), (2, 520), (3, 650)])
def test_vcp_signal_scramble_guard(seed, t):
    data = _stock(seed=seed)

    def fn(d, tt):
        f = S.features(*(np.abs(d[:, k]) + 1.0 for k in range(5)))
        s, st = S.vcp(f, 4.2, 0.90, 1.2)
        return np.array([float(s[tt]), float(st[tt]), float(f["uptrend"][tt]), float(f["hh252"][tt])])

    assert robust.scramble_guard(fn, data, t, tries=2)


def test_scramble_catches_a_leak():
    data = _stock(seed=4)
    assert not robust.scramble_guard(lambda d, t: float(d[t + 1, 3]), data, 300, tries=2)


def test_universe_reads_only_earlier_value():
    rng = np.random.default_rng(5)
    T, N = 400, 30
    P = dict(val=rng.uniform(1, 100, (T, N)).astype(np.float32), c=np.ones((T, N)), eq=np.ones((T, N), bool))
    S.TOPN, S.MIN_HIST = 10, 50
    U1 = S.universe(P)
    P2 = dict(P, val=P["val"].copy())
    P2["val"][300:] = rng.uniform(1, 100, (T - 300, N))
    U2 = S.universe(P2)
    assert (U1[:301] == U2[:301]).all()                 # day 300's universe uses value up to day 299 only
    S.TOPN, S.MIN_HIST = 500, 260


def test_split_read_from_the_open_gap():
    import r225data as RD
    # NSE's PREVCLOSE is not adjusted on the ex-date: a 1:10 split shows as the open at ~1/10 of the previous close
    assert RD.action_factor(959.4, 959.4, 98.1 / 959.4, [100.35, 101, 99, 102, 100]) == (pytest.approx(0.1), "gap")
    assert RD.action_factor(500.0, 500.0, 333.0 / 500.0, [335, 330, 338]) == (pytest.approx(2 / 3), "gap")   # 1:2 bonus
    # where NSE did adjust PREVCLOSE, that ratio is used
    f, how = RD.action_factor(52.0, 104.0, 0.5, [52, 53])
    assert how == "prevclose" and f == pytest.approx(0.5)


def test_not_a_split():
    import r225data as RD
    assert RD.action_factor(0.05, 0.05, 2.0, [0.1, 0.05, 0.05]) == (None, None)           # penny tick jump
    assert RD.action_factor(100.0, 100.0, 0.5, [50, 95, 98, 99, 100]) == (None, None)     # a bad print that reverts
    assert RD.action_factor(100.0, 100.0, 0.55, [55, 54, 53]) == (None, None)             # a 45% crash, no standard ratio
    assert RD.action_factor(100.0, 100.0, 0.9, [90, 91]) == (None, None)                  # an ordinary gap


def test_yahoo_event_maps_to_its_session():
    import r225data as RD
    from datetime import date
    days = np.array([date(2019, 3, d).toordinal() for d in (4, 5, 6, 7, 8)])
    rows = np.arange(5)
    ts = 1551843900                       # WIPRO's 4:3 bonus, 6 Mar 2019 09:15 IST
    k = RD.yahoo_session(rows, days, ts)
    assert rows[k + 1] == 2                # the 6 Mar session is the ex-date
    assert RD.yahoo_session(rows, days, 1500000000) is None      # before its history
