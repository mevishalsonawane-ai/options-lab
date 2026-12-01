"""Tests for R211 W (whole lots): lot pricing, the per-order brokerage, the random control's 2-lot counts, the account rule
and the look-ahead guard of the control. Pure: no caches needed except the marked engine test (skipped without them).

    python -m pytest research/hunt/r211_r72_enhance/W/test_r211w.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import r211w as W  # noqa: E402
import r211wprice as WP  # noqa: E402


# ---------------------------------------------------------------------------------------------------- lot pricing
def test_pick_uses_the_engine_net_of_each_whole_lot_count():
    n1, n2 = np.array([100.0, -50.0, 30.0]), np.array([240.0, -110.0, 55.0])
    assert W.pick(n1, n2, np.array([1, 2, 0])).tolist() == [100.0, -110.0, 0.0]


def test_pick_refuses_fractional_lots():
    with pytest.raises(ValueError):
        W.pick(np.ones(2), np.ones(2), np.array([1.83, 1.0]))


def test_scale_shape_keeps_premium_levels_per_lot():
    g = dict(money=1, stop_f=-1.0, tgt_rs=0.0, tgt_f=-1.0, steps="NONE", rs_arm=1500.0, rs_step=1000.0, tr_arm=-1.0,
             tr_gap=0.0, tmax=90, be_rs=250.0)
    s = WP.scale_shape(g, 2)
    assert (s["rs_arm"], s["rs_step"], s["be_rs"], s["tgt_rs"]) == (3000.0, 2000.0, 500.0, 0.0)
    assert (s["stop_f"], s["tmax"], s["tr_arm"], s["money"]) == (-1.0, 90, -1.0, 1)
    # the lock premium E + (arm - step + j step) / qty is the same at k lots on the k-lot quantity
    E, q = 100.0, 75.0
    for k in (1, 2):
        sk = WP.scale_shape(g, k)
        assert abs(E + (sk["rs_arm"] - sk["rs_step"]) / (q * k) - (E + (1500.0 - 1000.0) / q)) < 1e-12
    assert WP.scale_shape(g, 1) == {**g, "tgt_rs": 0.0}


# ---------------------------------------------------------------------------------------------------- brokerage
def test_linear_formula_charges_brokerage_once_per_order():
    # 2 lots: 2 x (net1 + B) - B = 2 net1 + B (one order's brokerage saved against two 1-lot orders)
    assert W.net_linear(np.array([100.0]), np.array([2]))[0] == pytest.approx(2 * 100.0 + W.BROKERAGE_RT)
    assert W.net_linear(np.array([100.0]), np.array([1]))[0] == pytest.approx(100.0)
    assert W.net_linear(np.array([100.0]), np.array([0]))[0] == 0.0
    assert W.BROKERAGE_RT == pytest.approx(2 * 20.0 * 1.18)


def test_costs_charge_brokerage_once_per_order_on_the_whole_quantity():
    hunt = HERE.parents[1]
    sys.path.insert(0, str(hunt / "r206_r52_enhance"))
    pytest.importorskip("numba")
    import r206cfg  # noqa: F401  (puts research/ on the path for obuy.costs)
    import r206sim as S6
    C = S6.costs()
    dn = np.array([(date(2026, 3, 2) - date(1970, 1, 1)).days])
    one = C.charge(True, np.array([100.0]), np.array([75.0]), dn, False) + C.charge(False, np.array([110.0]), np.array([75.0]), dn, False)
    two = C.charge(True, np.array([100.0]), np.array([150.0]), dn, False) + C.charge(False, np.array([110.0]), np.array([150.0]), dn, False)
    # two separate 1-lot round trips pay brokerage (with GST) twice; one 2-lot round trip once
    assert float(2 * one[0] - two[0]) == pytest.approx(W.BROKERAGE_RT, abs=0.02)


# ---------------------------------------------------------------------------------------------------- the control
def test_random_control_has_the_same_two_lot_count_per_block():
    blk = np.array(["pre"] * 5 + ["T1"] * 20 + ["T2"] * 15 + ["T3"] * 10)
    n2 = {"T1": 12, "T2": 0, "T3": 10}
    rng = np.random.default_rng(1)
    seen = set()
    for _ in range(50):
        L = W.random_two_lots(blk, n2, rng)
        for b, n in n2.items():
            assert int(((blk == b) & (L == 2)).sum()) == n
            assert int(((blk == b) & (L == 1)).sum()) == int((blk == b).sum()) - n
        assert (L[blk == "pre"] == 0).all()
        seen.add(tuple(np.flatnonzero(L == 2)))
    assert len(seen) > 1                          # the draws differ


def test_random_control_refuses_more_two_lot_trades_than_trades():
    with pytest.raises(ValueError):
        W.random_two_lots(np.array(["T1"] * 3), {"T1": 4}, np.random.default_rng(0))


def test_random_control_does_not_read_outcomes():
    """Look-ahead guard: the draw depends on the blocks and counts only, never on the nets."""
    blk = np.array(["T1"] * 30)
    a = W.random_two_lots(blk, {"T1": 9}, np.random.default_rng(5))
    b = W.random_two_lots(blk, {"T1": 9}, np.random.default_rng(5))
    assert np.array_equal(a, b)


# ---------------------------------------------------------------------------------------------------- stats and p
def test_row_stats_counts_whole_lots_and_worst_day():
    net = np.array([500.0, -200.0, 300.0, -400.0, 0.0])
    lots = np.array([2, 1, 1, 2, 0])
    days = np.array(["2026-01-02", "2026-01-02", "2026-02-03", "2026-02-04", "2026-02-05"])
    s = W.row_stats(net, lots, days)
    assert (s["trades"], s["lots_1"], s["lots_2"], s["lots_total"]) == (4, 2, 2, 6)
    assert s["net"] == 200 and s["win"] == 0.5
    assert s["worst_day"] == ["2026-02-04", -400] and s["worst_month"] == ["2026-02", -100]
    assert s["max_dd"] == 400 and s["pf"] == pytest.approx(800 / 600, abs=1e-3)


def test_row_stats_empty_row():
    assert W.row_stats(np.zeros(3), np.zeros(3), np.array(["a", "b", "c"])) == dict(trades=0)


def test_day_diff_uses_the_union_of_days():
    a = np.array([10.0, 0.0, 5.0])
    b = np.array([0.0, 7.0, 5.0])
    d = W.day_diff(a, b, np.array(["d1", "d2", "d2"]), np.array([True, True, True]))
    assert d.tolist() == [10.0, -7.0]


# ---------------------------------------------------------------------------------------------------- the account
def _t(seq, day, er, xr, c1, c2, n1, n2, want=2):
    return dict(seq=seq, day=day, er=er, xr=xr, cost1=c1, cost2=c2, net1=n1, net2=n2, want=want)


def test_lots_whole_rule():
    assert W.lots_whole(50_000, 20_000, 40_100, 2) == 2
    assert W.lots_whole(30_000, 20_000, 40_100, 2) == 1
    assert W.lots_whole(19_999, 20_000, 40_100, 2) == 0
    assert W.lots_whole(50_000, 20_000, 40_100, 1) == 1        # the sizing wants 1: never 2
    assert W.lots_whole(50_000, float("nan"), float("nan"), 2) == 0


def test_account_ties_cash_in_open_trades_and_books_exits_first():
    tr = [_t(0, "2026-01-02", 10, 40, 30_000, 60_100, 1000, 2100),    # 1 lot (2 lots cost 60.1k)
          _t(1, "2026-01-02", 20, 50, 15_000, 30_100, -500, -1050),   # 20k free: 1 lot
          _t(2, "2026-01-02", 40, 60, 40_000, 80_100, 200, 450)]      # trade 0 booked at 40 (<= 40): 36k free -> skip
    r = W.simulate(tr, start=50_000)
    assert [t["lots_k"] for t in r["trades"]] == [1, 1]
    assert r["skipped"] == 1 and r["final"] == 50_000 + 1000 - 500


def test_account_fixed_sets_profit_aside():
    tr = [_t(0, "2026-01-02", 10, 20, 30_000, 60_000, 30_000, 60_000),
          _t(1, "2026-01-03", 10, 20, 40_000, 80_000, 100, 200)]
    comp = W.simulate(tr, start=50_000, compound=True)
    fix = W.simulate(tr, start=50_000, compound=False)
    assert [t["lots_k"] for t in comp["trades"]] == [1, 2]
    assert [t["lots_k"] for t in fix["trades"]] == [1, 1]


def test_account_summary_drawdown_pct_and_mc():
    from research.validation import robust as RB
    tr = [_t(0, "2026-01-02", 10, 20, 1000, 2000, 5000, 10000), _t(1, "2026-01-03", 10, 20, 1000, 2000, -11000, -22000)]
    s = W.account_summary(W.simulate(tr, start=50_000), mc=RB.mc_days)
    assert s["final"] == 50_000 + 10000 - 22000 and s["max_dd"] == 22000
    assert s["max_dd_pct"] == pytest.approx(100 * 22000 / 60000, abs=0.1)
    assert 0.0 <= s["mc_p_hit_25k"] <= 1.0
