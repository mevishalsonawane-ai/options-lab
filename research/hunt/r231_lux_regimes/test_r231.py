"""R231 tests: the conditions read only the past (hand-made sessions and a scramble on synthetic sessions), the filter's
rules keep and drop the right entries (NaN dropped), and the learning step respects the 25% floor and the every-period
rule on hand-made trades.

    python3 -m pytest research/hunt/r231_lux_regimes/test_r231.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (str(HERE), str(HUNT / "r229_luxalgo"), str(HUNT / "r220_online_backtest"), str(HUNT / "r218_small_account"),
          str(HUNT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r231ctx as X  # noqa: E402
import r231study as S  # noqa: E402
from test_r220 import _ctx, _days, _extras  # noqa: E402


def _dc(idx, ex=None):
    c = _ctx(idx, extras=ex)
    c.exp[:] = False
    c.exp[5] = True
    return X.DayCtx(c), c


def test_conditions_hand_made():
    idx = _days(np.random.default_rng(1), nd=25)
    rng = np.random.default_rng(2)
    ex, _ = _extras(rng, 25, idx)
    dc, c = _dc(idx, ex)
    i, t = np.array([22]), np.array([100])
    a = X.conditions(dc, i, t, np.array([1]))
    b = X.conditions(dc, i, t, np.array([-1]))
    close = c.C[22, 100]
    assert np.isclose(a["move_al"][0], close / c.dO[22] - 1) and np.isclose(b["move_al"][0], -a["move_al"][0])
    assert np.isclose(a["gap_al"][0], c.dO[22] / c.dC[21] - 1)
    assert np.isclose(a["trend_al"][0], close / np.mean(c.dC[2:22]) - 1)
    assert np.isclose(a["vix"][0], ex["vix"][22, 100])
    assert X.conditions(dc, np.array([3]), np.array([50]), np.array([1]))["dte"][0] == 2     # expiry on day 5
    assert np.isnan(X.conditions(dc, np.array([10]), np.array([50]), np.array([1]))["trend_al"][0])   # < 20 days of history


def test_conditions_scramble():
    rng = np.random.default_rng(4)
    idx = _days(rng, nd=30)
    ex, _ = _extras(rng, 30, idx)
    k, r = 26, 140
    z = idx.copy()
    nz = _days(np.random.default_rng(9), nd=30, start=float(idx[k, 3, r]))
    z[k, :, r + 1:] = nz[k, :, r + 1:]
    z[k + 1:] = nz[k + 1:]
    ez = {a: np.array(b, float) for a, b in ex.items()}
    ez["vix"][k, r + 1:] += 5
    ez["vix"][k + 1:] += 5
    A, _ = _dc(idx, ex)
    B, _ = _dc(z, ez)
    ii, tt = np.meshgrid(np.arange(k + 1), np.arange(375), indexing="ij")
    keep = (ii < k) | (tt <= r)
    for sd in (1, -1):
        ca = X.conditions(A, ii[keep], tt[keep], np.full(keep.sum(), sd))
        cb = X.conditions(B, ii[keep], tt[keep], np.full(keep.sum(), sd))
        for f in X.NUMERIC:
            assert np.allclose(ca[f], cb[f], equal_nan=True), f


def test_keep_mask():
    c = dict(vix=np.array([10.0, 15.0, np.nan, 20.0]), tod=np.array([10.0, 200.0, 50.0, 300.0]))
    assert X.keep_mask(c, [("vix", ">=", 15)]).tolist() == [False, True, False, True]
    assert X.keep_mask(c, [("vix", ">=", 15), ("tod", "<=", 250)]).tolist() == [False, True, False, False]
    assert X.keep_mask(c, []).all()


def test_learn_floor_and_every_period():
    """vix high is better in every design year and keeps 60%: chosen; tod late is better only in one year: refused."""
    rng = np.random.default_rng(5)
    rows = []
    for y in (2021, 2022, 2023, 2024):
        for k in range(400):
            vix = rng.uniform(10, 30)
            tod = rng.uniform(15, 300)
            ret = 0.05 * (vix > 18) - 0.02 + (0.3 * (tod > 250) if y == 2021 else -0.01 * (tod > 250)) + rng.normal(0, 0.01)
            rows.append(dict(day=date(y, 9, 1 + k % 28).toordinal(), vix=vix, tod=tod, ret=ret, net2=ret * 1000))
    a = pd.DataFrame(rows)
    for f in X.NUMERIC:
        if f not in a:
            a[f] = rng.normal(size=len(a))
    a["win"] = a.net2 > 0
    L = S.learn(a, "S1")
    assert L["rules"] and L["rules"][0][0] == "vix" and L["rules"][0][1] == ">="
    assert all(r[0] != "tod" for r in L["rules"])
