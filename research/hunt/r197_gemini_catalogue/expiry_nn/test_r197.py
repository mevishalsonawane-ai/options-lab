"""R197 (expiry + NN) tests: the look-ahead guard on the NN features, the DTE calendar, AUC / bootstrap / keep rule, the
ResMLP's gradients, the holdout cut in `fit`, and D6's trade loop. Plain-English notes, 29 Nov 2026."""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r197cfg as K  # noqa: E402
import r197cal as CAL  # noqa: E402
import r197feat as F  # noqa: E402
import r197nn as NN  # noqa: E402


# ------------------------------------------------------------------------------------------------ features: look-ahead guard
def _days(n=4, seed=0):
    rng = np.random.default_rng(seed)
    out, d0 = {}, date(2025, 3, 3)
    order = []
    px = 22000.0
    for i in range(n):
        d = d0 + timedelta(days=i)
        c = px * np.exp(np.cumsum(rng.normal(0, 4e-4, F.N)))
        o = np.r_[px, c[:-1]]
        h = np.maximum(o, c) * (1 + rng.uniform(0, 3e-4, F.N))
        l = np.minimum(o, c) * (1 - rng.uniform(0, 3e-4, F.N))
        a = np.stack([o, h, l, c], 1)
        a[rng.choice(F.N, 5, replace=False)] = np.nan          # gaps
        out[d] = a
        order.append(d)
        px = c[-1]
    return out, order


@pytest.mark.parametrize("t", [4, 9, 64, 200, 354])
@pytest.mark.parametrize("side", ["C", "P"])
def test_features_never_read_after_t(t, side):
    days, order = _days()
    d = order[2]
    vix = np.linspace(13, 15, F.N)
    base = F.features(days, order, d, t, side, 0.8, 1, "NIFTY", vix)
    rng = np.random.default_rng(1)
    fut = {k: v.copy() for k, v in days.items()}
    fut[d][t + 1:] = rng.uniform(1, 1e5, fut[d][t + 1:].shape)    # every later minute of the day changed
    fut[order[3]][:] = rng.uniform(1, 1e5, fut[order[3]].shape)   # and every later day
    v2 = vix.copy()
    v2[t + 1:] = 99.0
    after = F.features(fut, order, d, t, side, 0.8, 1, "NIFTY", v2)
    np.testing.assert_array_equal(np.nan_to_num(base, nan=-7), np.nan_to_num(after, nan=-7))


def test_features_do_read_up_to_t():
    days, order = _days()
    d = order[1]
    a = F.features(days, order, d, 100, "C", 0.8, 0, "SENSEX", None)
    days[d][100, 3] *= 1.01                                       # the signal minute itself is known
    b = F.features(days, order, d, 100, "C", 0.8, 0, "SENSEX", None)
    assert a[F.NAMES.index("ret1")] != b[F.NAMES.index("ret1")]
    assert a[F.NAMES.index("dte0")] == 1.0 and a[F.NAMES.index("is_SENSEX")] == 1.0
    assert np.isnan(a[F.NAMES.index("vix")])                     # no VIX: unknown, not 0


def test_features_first_session_and_side_sign():
    days, order = _days()
    f = F.features(days, order, order[0], 50, "C", None, None, "NIFTY", None)
    assert np.isnan(f[F.NAMES.index("gap")]) and np.isnan(f[F.NAMES.index("brk")])
    assert f[F.NAMES.index("dte")] == F.DTE_CAP
    c = F.features(days, order, order[2], 120, "C", 1.0, 2, "NIFTY", None)
    p = F.features(days, order, order[2], 120, "P", 1.0, 2, "NIFTY", None)
    assert c[F.NAMES.index("ret3")] == pytest.approx(-p[F.NAMES.index("ret3")])


# ------------------------------------------------------------------------------------------------ calendar
def _sess(a, b):
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_dte_weekly_monthly():
    s = _sess(date(2025, 1, 1), date(2025, 2, 28))
    e = [d for d in s if d.weekday() == 3]                           # Thursdays
    t = CAL.dte_table(s, e)
    assert t[date(2025, 1, 9)] == (0, "weekly")
    assert t[date(2025, 1, 6)] == (3, "weekly")                      # Mon -> Thu
    assert t[date(2025, 1, 30)] == (0, "monthly")                    # last Thursday of January
    assert t[date(2025, 1, 24)] == (4, "monthly")                    # Fri -> next Thu (monthly)
    assert date(2025, 1, 1) not in t                                 # before the first expiry: unknown
    assert date(2025, 2, 28) not in t                                # no expiry after it: unknown
    assert CAL.bucket(0) == "0" and CAL.bucket(3) == "3" and CAL.bucket(7) == "4+"


def test_dte_holiday_shift_and_missed_expiry():
    s = _sess(date(2025, 1, 1), date(2025, 3, 31))
    s.remove(date(2025, 1, 16))                                       # a Thursday holiday: expiry moves to Wednesday
    e = [d for d in s if d.weekday() == 3] + [date(2025, 1, 15)]
    e.remove(date(2025, 2, 13))                                       # one weekly expiry missed by the detector
    t = CAL.dte_table(s, e)
    assert t[date(2025, 1, 15)] == (0, "weekly")
    assert t[date(2025, 1, 13)] == (2, "weekly")
    assert date(2025, 2, 10) not in t and date(2025, 2, 19) not in t  # inside the 14-day interval: unknown
    assert t[date(2025, 2, 20)] == (0, "weekly")                      # the interval's own expiry day is known
    assert t[date(2025, 2, 21)][0] == 4
    m = _sess(date(2025, 1, 1), date(2025, 12, 31))
    me = [max(d for d in m if d.month == k and d.weekday() == 1) for k in range(1, 13)]
    me.remove(me[5])                                                  # a missed monthly: > 36 days
    tm = CAL.dte_table(m, me)
    assert tm[me[0]] == (0, "monthly")
    assert all(d not in tm for d in m if me[4] < d < me[5])
    assert tm[me[5]] == (0, "monthly")


# ------------------------------------------------------------------------------------------------ AUC, bootstrap, keep rule
def test_auc_matches_sklearn_with_ties():
    from sklearn.metrics import roc_auc_score
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 300)
    s = np.round(rng.normal(size=300) + 0.3 * y, 1)
    assert NN.auc(y, s) == pytest.approx(roc_auc_score(y, s))
    assert np.isnan(NN.auc(np.ones(5), np.arange(5)))


def test_boot_auc_ci_and_p():
    rng = np.random.default_rng(4)
    days = np.repeat(np.arange(60), 5)
    y = rng.integers(0, 2, 300)
    b = NN.boot_auc(y, y + rng.normal(0, 0.5, 300), days, n=300)
    assert b["lo"] <= b["auc"] <= b["hi"] and b["p_le_half"] == 0.0
    r = NN.boot_auc(y, rng.normal(size=300), days, n=300)
    assert r["lo"] < 0.5 < r["hi"]


def test_choose_keep():
    s = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    net = np.array([-5, -5, -5, -5, -5, 1, 1, 1, 1, 1], float)
    q, cut = NN.choose_keep(s, net, (0.0, 0.2, 0.5, 0.8))
    assert q == 0.5 and np.sum(net[s >= cut]) == 5
    q0, cut0 = NN.choose_keep(s, np.ones(10), (0.0, 0.5))
    assert q0 == 0.0 and cut0 == -np.inf                              # everything positive: keep all


# ------------------------------------------------------------------------------------------------ ResMLP
def test_resmlp_gradients_match_finite_differences():
    rng = np.random.default_rng(5)
    X, y = rng.normal(size=(20, 6)), rng.integers(0, 2, 20).astype(float)
    m = NN.ResMLP(6, seed=1, l2=1e-3)

    def loss():
        p = np.clip(m.predict(X), 1e-12, 1 - 1e-12)
        reg = 0.5 * m.l2 * sum((m.p[k] ** 2).sum() for k in ("W1", "W2", "w3"))
        return -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)) + reg

    G = m.grads(X, y)
    for k in ("W1", "W2", "w3", "b1", "b2", "b3"):
        a = m.p[k]
        idx = tuple(rng.integers(0, s) for s in a.shape)
        old = a[idx]
        a[idx] = old + 1e-6
        up = loss()
        a[idx] = old - 1e-6
        dn = loss()
        a[idx] = old
        assert (up - dn) / 2e-6 == pytest.approx(G[k][idx], rel=1e-3, abs=1e-7)


def test_resmlp_learns_and_seeds_differ():
    rng = np.random.default_rng(6)
    X = rng.normal(size=(400, 5))
    y = (X[:, 0] + 0.5 * X[:, 1] > 0).astype(float)
    a = NN.ResMLP(5, seed=0).fit(X[:300], y[:300], X[300:], y[300:], epochs=40)
    b = NN.ResMLP(5, seed=1)
    assert NN.auc(y[300:], a.predict(X[300:])) > 0.9
    assert not np.allclose(a.p["W1"], b.p["W1"])


def test_scaler_uses_train_only_and_fills_nan():
    X = np.array([[1.0, np.nan], [3.0, 2.0], [5.0, 4.0]])
    s = NN.Scaler().fit(X)
    Z = s.transform(np.array([[np.nan, 100.0]]))
    assert np.isfinite(Z).all() and Z[0, 1] == 6                      # clipped
    assert Z[0, 0] == pytest.approx(0.0)                              # NaN -> train median (3) -> 0


# ------------------------------------------------------------------------------------------------ holdout cut
def test_fit_loader_never_sees_the_holdout(tmp_path, monkeypatch):
    import r197nnstudy as ST
    df = pd.DataFrame({k: [0.0] * 4 for k in F.NAMES})
    df["day"] = [date(2025, 6, 1), date(2025, 12, 31), date(2026, 1, 1), date(2026, 11, 2)]
    df["net"] = [1.0, -1.0, 1.0, 1.0]
    df["net_2x"] = df.net
    df["index"] = "NIFTY"
    monkeypatch.setattr(ST, "FEAT", tmp_path)
    df.to_parquet(tmp_path / "X.parquet")
    assert ST._load("X", False).day.max() == date(2025, 12, 31)
    assert len(ST._load("X", True)) == 4


def test_holdout_refuses_a_second_read(tmp_path, monkeypatch):
    import r197nnstudy as ST
    flag = tmp_path / "flag"
    flag.write_text("read")
    monkeypatch.setattr(K, "HOLDOUT_FLAG", flag)
    with pytest.raises(SystemExit):
        ST.holdout()


def test_splits_are_ordered_and_disjoint():
    s = [K.B_SPLITS[k] for k in ("train", "val", "holdout", "nov")]
    for (a, b), (c, d) in zip(s, s[1:]):
        assert a <= b < c <= d


# ------------------------------------------------------------------------------------------------ D6 trade loop
def test_d6_one_position_and_strike_shift():
    import r197d6 as X
    grid = list(X.GRID)

    def frame(base):
        return pd.DataFrame({("C", 22000.0): base, ("C", 21950.0): base + 30, ("P", 22050.0): base},
                            index=grid)
    base = np.full(375, 100.0)
    bs = {f: frame(base) for f in ("open", "low", "close", "oi")}
    d = date(2025, 5, 29)
    sig = [(600, 1, 22000.0), (700, 1, 22000.0)]
    t0 = X.day_trades(d, sig, bs, stop=False, itm=0)
    assert len(t0) == 1 and t0[0]["why"] == "sq1505" and t0[0]["strike"] == 22000.0   # held to 15:05: one trade
    t1 = X.day_trades(d, sig, bs, stop=False, itm=1)
    assert t1[0]["strike"] == 21950.0                                  # 1 in the money for a call: lower strike
    assert X.day_trades(d, [(600, -1, 22000.0)], bs, stop=False, itm=1)[0]["strike"] == 22050.0   # put ITM: higher
    assert X.day_trades(d, sig, bs, stop=False, itm=-1) == []                                      # call OTM 22050: none
    assert X.day_trades(d, [(600, -1, 22000.0)], bs, stop=False, itm=0) == []          # no such contract: no trade
    assert all(t["net"] < 0 for t in t0)                               # flat price: costs only
