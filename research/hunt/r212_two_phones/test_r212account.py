"""R212 tests: the two-phone account simulation (cash rule, whole lots, never above the setting, no negative free cash).
Synthetic trades only (no cache needed). Plain-English notes, 1 Dec 2026.

    python -m pytest research/hunt/r212_two_phones -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r212account as A  # noqa: E402
import r202account as R202  # noqa: E402


def opts_linear(net1: float, cost1: float, setting: int, xr: int) -> dict:
    return {k: dict(net=A.net_linear(net1, k), cost=k * cost1, xr=xr) for k in range(1, setting + 1)}


def row(arm, day, er, xr, net1, cost1, want, opts=None):
    return dict(arm=arm, day=day, er=er, want=want, opts=opts or opts_linear(net1, cost1, want, xr))


def random_rows(rng, n=400, setting=3, days=40):
    out = []
    for _ in range(n):
        d = f"2025-04-{1 + int(rng.integers(0, 28)):02d}" if days else "2025-04-01"
        er = int(rng.integers(0, 360))
        xr = er + int(rng.integers(0, 60))
        cost1 = float(rng.uniform(2_000, 45_000))
        net1 = float(rng.normal(50, 2_500))
        opts = {}
        for k in range(1, setting + 1):     # a k-lot fill a little dearer than k x the 1-lot fill, as the engine's
            opts[k] = dict(net=A.net_linear(net1, k) - 5 * (k - 1), cost=k * cost1 * (1 + 0.002 * (k - 1)), xr=xr)
        out.append(dict(arm=str(rng.choice(A.ARMS)), day=d, er=er, want=setting, opts=opts))
    return out


def test_cash_rule_takes_setting_then_fewer_then_skips():
    # 1-lot premium 20k: 100k pays 3, 50k pays 2, 30k pays 1, 10k pays none
    o = opts_linear(100.0, 20_000.0, 3, 10)
    assert A.choose_lots(100_000, 3, o) == 3
    assert A.choose_lots(50_000, 3, o) == 2
    assert A.choose_lots(30_000, 3, o) == 1
    assert A.choose_lots(10_000, 3, o) == 0
    assert A.choose_lots(1e9, 1, o) == 1                 # never above the setting
    assert A.choose_lots(1e9, 0, o) == 0


def test_dearer_k_lot_fill_steps_down():
    o = {1: dict(net=0, cost=20_000, xr=1), 2: dict(net=0, cost=40_500, xr=1)}
    assert A.choose_lots(40_000, 2, o) == 1              # 2 x 20k fits, the 2-lot fill (40.5k) does not
    assert A.choose_lots(40_500, 2, o) == 2


def test_missing_k_option_never_used():
    o = {1: dict(net=0, cost=1_000, xr=1)}               # e.g. R72 combination priced only at 1 lot for this trade
    assert A.choose_lots(1e6, 2, o) == 1


@pytest.mark.parametrize("setting", [1, 2, 3])
def test_whole_lots_never_above_setting_never_negative_free(setting):
    rng = np.random.default_rng(setting)
    rows = random_rows(rng, setting=setting)
    for start in (50_000.0, 100_000.0):
        res = A.simulate(rows, start)
        for t in res["trades"]:
            assert isinstance(t["lots_k"], int) and 1 <= t["lots_k"] <= setting
            assert t["lots_k"] <= t["want"]
            assert t["cost_k"] <= t["free"] + 1e-9        # the premium is paid out of free cash
        assert res["min_free_after_buy"] >= -1e-9
        assert len(res["trades"]) + sum(res["skipped"].values()) == len(rows)


def test_matches_r202_account_with_the_linear_formula():
    rng = np.random.default_rng(7)
    raw = {a: [] for a in A.ARMS}
    rows = []
    for i in range(300):
        a = A.ARMS[i % 3]
        d = f"2025-05-{1 + int(rng.integers(0, 20)):02d}"
        er = int(rng.integers(0, 360))
        xr = er + int(rng.integers(0, 40))
        qty, rE = 75.0, float(rng.uniform(40, 400))
        net = float(rng.normal(0, 2_000))
        raw[a].append(dict(day=d, er=er, xr=xr, rE=rE, qty=qty, net=net))
        rows.append(row(a, d, er, xr, net, rE * qty, 3))
    for start in (50_000.0, 100_000.0):
        r1 = R202.simulate(raw, start=start, setting=3)
        r2 = A.simulate(rows, start)
        assert abs(r1["final"] - r2["final"]) < 1e-6
        assert r1["skipped"] == r2["skipped"]
        assert sorted(t["lots_k"] for t in r1["trades"]) == sorted(t["lots_k"] for t in r2["trades"])


def test_exits_booked_before_a_later_entry_and_tie_order():
    # LIQ and R51 enter at the same minute with cash for one: LIQ goes first, R51 is skipped
    rows = [row("R51", "2025-04-01", 10, 20, 100, 40_000, 1), row("LIQ", "2025-04-01", 10, 20, 100, 40_000, 1)]
    res = A.simulate(rows, 50_000)
    assert [t["arm"] for t in res["trades"]] == ["LIQ"] and res["skipped"] == {"R51": 1}
    # an exit at the entry minute frees its cash (and its profit) for the next buy
    rows = [row("R72", "2025-04-01", 5, 10, 1_000, 40_000, 1), row("R51", "2025-04-01", 10, 30, 0, 50_500, 1)]
    res = A.simulate(rows, 50_000)
    assert len(res["trades"]) == 2                       # 50k + 1,000 profit pays 50.5k


def test_positions_close_by_day_end_and_compounding():
    rows = [row("R72", "2025-04-01", 5, 300, 10_000, 40_000, 3), row("R51", "2025-04-02", 5, 30, 0, 30_000, 3)]
    res = A.simulate(rows, 50_000)
    assert res["trades"][0]["lots_k"] == 1
    assert res["trades"][1]["lots_k"] == 2               # 50k + 1 lot's profit (10,000) = 60k pays 2 lots of 30k
    fixed = A.simulate(rows, 50_000, compound=False)
    assert fixed["trades"][1]["lots_k"] == 1             # without compounding the profit is set aside


def test_net_linear_brokerage_once_per_order():
    assert A.net_linear(100.0, 1) == pytest.approx(100.0)
    assert A.net_linear(100.0, 3) == pytest.approx(3 * (100 + 47.2) - 47.2)
    assert A.net_linear(100.0, 0) == 0.0


def test_mc_year_bounds():
    assert A.mc_year(np.full(100, 10.0), n=200) == 0.0
    assert A.mc_year(np.full(100, -10.0), n=200) == 1.0
    assert A.mc_year(np.zeros(50), n=200) == 1.0         # a flat year counts as not winning (<= 0)


def test_summary_on_synthetic_account():
    rows = [row("R51", "2025-04-01", 5, 10, 1_000, 10_000, 1), row("R72", "2025-04-02", 5, 10, -3_000, 10_000, 1),
            row("LIQ", "2025-05-02", 5, 10, 500, 10_000, 1)]
    res = A.simulate(rows, 50_000)
    sess = ["2025-04-01", "2025-04-02", "2025-04-03", "2025-05-02"]
    s = A.summary(res, 50_000, sess)
    assert s["final"] == 48_500 and s["profit"] == -1_500
    assert s["max_dd"] == 3_000 and s["lowest"] == dict(balance=48_000, day="2025-04-02")
    assert s["worst_month"]["month"] == "2025-04" and s["worst_month"]["pnl"] == -2_000
    assert s["trades"] == {"R51": 1, "R72": 1, "LIQ": 1} and s["winning_days_pct"] == pytest.approx(66.7)
    assert [m["end"] for m in s["monthly"]] == [48_000, 48_500]
