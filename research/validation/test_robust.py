import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import robust as R  # noqa: E402


def test_stats_basic():
    s = R.stats([100, -300, 50], [date(2026, 1, 1), date(2026, 1, 1), date(2026, 2, 3)])
    assert s["trades"] == 3 and s["net"] == -150 and s["max_dd"] == 200 and s["pf"] == 0.5
    assert s["worst_month"] == ["2026-01", -200]
    assert R.stats([], [])["trades"] == 0


def test_walk_forward_embargo_and_no_leak():
    days = [date(2022, 12, 1) + timedelta(d) for d in range(0, 70)]
    days = [d for d in days if d.weekday() < 5]
    for y, tr, te in R.walk_forward_folds(days, [2023], embargo_days=5):
        tr_days = [d for d, m in zip(days, tr) if m]
        te_days = [d for d, m in zip(days, te) if m]
        assert max(tr_days) < min(te_days)
        gap = [d for d in days if max(tr_days) < d < date(2023, 1, 1)]
        assert len(gap) == 5          # the last 5 trading days before the test year are embargoed
        assert not (tr & te).any()


def test_mc_days_shapes_and_floor():
    x = np.r_[np.full(50, 100.0), np.full(50, -90.0)]
    m = R.mc_days(x, n=2000, start_capital=1000, floor=0)
    assert m["dd_p95"] >= m["dd_p50"] >= 0
    assert 0 <= m["p_loss"] <= 1 and 0 <= m["p_hit_floor"] <= 1
    assert m["dd_actual"] == 4500   # the 50 losing days come last


def test_sign_flip_p():
    rng = np.random.default_rng(0)
    assert R.sign_flip_p(rng.normal(1.0, 1.0, 300)) < 0.01      # clear edge
    assert R.sign_flip_p(-np.abs(rng.normal(size=100))) > 0.9   # all losses


def test_twin_p():
    assert R.twin_p(10, range(100)) == pytest.approx(91 / 101)
    assert R.twin_p(1000, range(100)) == pytest.approx(1 / 101)


def test_bh():
    q = R.bh([0.01, 0.04, 0.03, 0.5])
    assert q[0] == pytest.approx(0.04) and q[3] == pytest.approx(0.5)
    assert (q >= np.array([0.01, 0.04, 0.03, 0.5])).all()


def test_neighbours_ok():
    g = {(0, 0): 1, (0, 1): 2, (1, 0): -1, (1, 1): 3}
    assert not R.neighbours_ok(g, (0, 0))       # (1, 0) is negative
    assert R.neighbours_ok({(0, 0): 1, (0, 1): 2}, (0, 0))


def test_scramble_guard_catches_lookahead():
    data = np.arange(100.0)
    assert R.scramble_guard(lambda d, t: d[: t + 1].mean(), data, 50)
    assert not R.scramble_guard(lambda d, t: d[: t + 2].mean(), data, 50)   # reads one row ahead


def test_record_needs_every_test():
    ok = {k: "pass: x" for k in R.TESTS}
    assert list(R.record(**ok)) == list(R.TESTS)
    with pytest.raises(ValueError):
        R.record(**{k: v for k, v in ok.items() if k != "monte_carlo"})
    with pytest.raises(ValueError):
        R.record(**dict(ok, costs="looks fine"))


def test_bh_nan_counts_as_one_and_keeps_the_others():
    # 8 Dec review: a single missing p must not wipe out every q
    q = R.bh([0.001, 0.02, float("nan"), 0.5])
    assert np.isfinite(q).all() and q[2] == 1.0
    assert np.allclose(q[[0, 1, 3]], R.bh([0.001, 0.02, 1.0, 0.5])[[0, 1, 3]])
