"""R211 family U tests (PREREG_U.md): pure parts, the read-once ledger, and look-ahead / scramble guards. No data needed.

    python3 -m pytest research/hunt/r211_r72_enhance/U/test_u.py -q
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
HUNT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
import r195rules as RR  # noqa: E402
import u_env as UE  # noqa: E402
import u_price as UP  # noqa: E402
import u_run as UR  # noqa: E402
import u_study as US  # noqa: E402


# ------------------------------------------------------------------------------------------------ strike gap fallback
def test_listed_itm_call_and_put():
    keys = [("C", 17000.0), ("C", 17100.0), ("C", 17200.0), ("P", 17000.0), ("P", 17200.0)]
    # ATM 17100, step 50: 1-ITM 17050 is not listed; the nearest listed one step or more in the money
    assert UR.listed_itm(keys, "C", 17100.0, 50.0) == 17000.0
    assert UR.listed_itm(keys, "P", 17100.0, 50.0) == 17200.0
    assert UR.listed_itm([("C", 17200.0)], "C", 17100.0, 50.0) is None
    assert UR.listed_itm([], "P", 17100.0, 50.0) is None


class _D:
    def __init__(self, d, con, atm):
        self.d, self.con, self.atm = d, con, atm


def test_patch_strike_only_before_seen_and_only_1itm():
    class E:
        @staticmethod
        def strike_for(D, und, side, row, money=0):
            k = D.atm
            return float(k - money * 50) if side == "C" else float(k + money * 50)

    log = set()
    UR.patch_strike(E, {"FINNIFTY": 50.0}, date(2024, 11, 20), log)
    con = {("C", 17000.0): 1, ("C", 17100.0): 1, ("P", 17200.0): 1}
    old = _D(date(2022, 3, 1), con, 17100.0)
    assert E.strike_for(old, "FINNIFTY", "C", 10, 1) == 17000.0          # fallback
    assert E.strike_for(old, "FINNIFTY", "P", 10, 1) == 17200.0
    assert E.strike_for(old, "FINNIFTY", "C", 10, 0) == 17100.0          # ATM untouched
    new = _D(date(2025, 1, 2), con, 17100.0)
    assert E.strike_for(new, "FINNIFTY", "C", 10, 1) == 17050.0          # never on the seen window
    assert len(log) == 2 and (("FINNIFTY", date(2022, 3, 1), 11, "C") in log)


def test_fallback_reads_no_minutes():
    """Scramble guard: the fallback depends only on the day's listed keys and the ATM, never on any price minute."""
    keys = [("C", float(k)) for k in range(16000, 18001, 100)]
    a = UR.listed_itm(keys, "C", 17100.0, 50.0)
    rng = np.random.default_rng(0)
    for _ in range(5):
        shuffled = list(np.array(keys, dtype=object)[rng.permutation(len(keys))])
        assert UR.listed_itm([tuple(x) for x in shuffled], "C", 17100.0, 50.0) == a


# ------------------------------------------------------------------------------------------------ wick (look-ahead)
def test_opposing_wick_reads_only_the_signal_bar():
    assert np.isclose(RR.opposing_wick(100, 110, 99, 104, +1), 6 / 11)
    assert np.isclose(RR.opposing_wick(100, 110, 99, 104, -1), 1 / 11)
    # the wick of bar i is a function of bar i's o/h/l/c only: scrambling later bars cannot change it
    rng = np.random.default_rng(3)
    o, h, l_, c = (rng.normal(100, 1, 50) for _ in range(4))
    h, l_ = np.maximum.reduce([o, h, c]) + 1, np.minimum.reduce([o, l_, c]) - 1
    i = 20
    w = RR.opposing_wick(o[i], h[i], l_[i], c[i], +1)
    o2, h2, l2, c2 = o.copy(), h.copy(), l_.copy(), c.copy()
    for a in (o2, h2, l2, c2):
        a[i + 1:] = rng.permutation(a[i + 1:])
    assert RR.opposing_wick(o2[i], h2[i], l2[i], c2[i], +1) == w


def test_gate_keep_nan_and_ops():
    v = [0.1, 0.35, 0.5, np.nan]
    assert UP.gate_keep(v, "<", 0.35, "take").tolist() == [True, False, False, True]
    assert UP.gate_keep(v, "<", 0.35, "skip").tolist() == [True, False, False, False]
    assert UP.gate_keep(v, ">=", 0.35).tolist() == [False, True, True, True]


# ------------------------------------------------------------------------------------------------ the read ledger
def test_ledger_refuses_second_read(tmp_path, monkeypatch):
    monkeypatch.setattr(UP, "READS", tmp_path / "reads.json")
    monkeypatch.setattr(UP, "RESULTS", tmp_path)
    spec = {"id": "X", "exit": "app", "keep": None}
    UP.ledger_check(spec, "unseen")
    UP.ledger_write(spec, "unseen", {"kept": 1})
    with pytest.raises(PermissionError):
        UP.ledger_check(spec, "unseen")
    UP.ledger_check(spec, "parity")                  # the seen window is never ledgered
    assert json.loads((tmp_path / "reads.json").read_text())["X"]["hash"] == UP.spec_hash(spec)


def test_price_rule_needs_the_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(UP, "RESULTS", tmp_path)
    with pytest.raises(PermissionError):
        UP.price_rule({"id": "Y", "exit": "app", "keep": None}, "unseen")


def test_resolve_shape_1itm_only():
    assert UP.resolve_shape("app") is None
    s = UP.resolve_shape({"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"})
    assert s["money"] == 0 and s["stop_f"] == 0.3 and s["tmax"] == 45 and s["rs_arm"] == 1000 and s["rs_step"] == 500
    assert s["tgt_rs"] == 0
    s = UP.resolve_shape({"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 90|1ITM"})
    assert s["tmax"] == 90
    with pytest.raises(ValueError):
        UP.resolve_shape({"recipe": {"money": 0, "tmax": 30}})


# ------------------------------------------------------------------------------------------------ the pricer ignores pre-fill minutes
def test_lock_engine_ignores_minutes_before_the_fill():
    sys.path.insert(0, str(HUNT / "r209_r51_enhance" / "E"))
    pytest.importorskip("numba")
    import r209esim as S
    rng = np.random.default_rng(5)
    n = 4
    P = np.full((n, 1, 5, 375), np.nan)
    for i in range(n):
        px = 100 + np.cumsum(rng.normal(0, 1, 375))
        P[i, 0, 0], P[i, 0, 3] = px, px + rng.normal(0, 0.2, 375)
        P[i, 0, 1], P[i, 0, 2] = np.maximum(P[i, 0, 0], P[i, 0, 3]) + 0.5, np.minimum(P[i, 0, 0], P[i, 0, 3]) - 0.5
        P[i, 0, 4] = 1e6
    e = np.array([60, 90, 120, 150])
    args = (e, np.full(n, 360), np.full(n, 50.0), np.full(n, 19000), np.zeros(n, bool))
    shape = UP.resolve_shape({"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"})
    a = S.Pricer(P, *args).price(shape, 1.0)["net"]
    P2 = P.copy()
    for i in range(n):
        cut = e[i] - 6                                   # before the fill and the 5-minute volume window it reads
        P2[i, 0, :4, :cut] = P2[i, 0, :4, :cut][:, rng.permutation(cut)]
    b = S.Pricer(P2, *args).price(shape, 1.0)["net"]
    assert np.allclose(a, b, equal_nan=True)


# ------------------------------------------------------------------------------------------------ study pure parts
def test_years_and_goal():
    assert US.year_of(date(2021, 8, 30)) == 0 and US.year_of(date(2021, 9, 1)) == 2021
    assert US.year_of(date(2024, 11, 19)) == 2024 and US.year_of(date(2024, 11, 20)) == 0
    b = {str(y): dict(trades=10, win=0.5, net=100) for y in US.FULL_YEARS}
    r = {str(y): dict(trades=10, win=0.61, net=101) for y in US.FULL_YEARS}
    assert US.goal(r, b)["every_full_year"]
    r["2023"] = dict(trades=10, win=0.59, net=500)          # under 60% fails even above the baseline's win
    assert not US.goal(r, b)["every_full_year"]


def test_full_stats_payoff_breakeven():
    s = US.full_stats([100, -50, 100, -50], [date(2022, 1, 3)] * 2 + [date(2022, 1, 4)] * 2)
    assert s["payoff"] == 2.0 and s["breakeven_win"] == round(1 / 3, 4) and s["win"] == 0.5


def test_paired_skipped_trade_counts_zero():
    d1, d2 = date(2022, 1, 3), date(2022, 1, 4)
    r = US.paired([10.0], [d1], [5.0, -20.0], [d1, d2], n=200)
    assert r["days"] == 2 and r["mean_diff"] == round((5 + 20) / 2, 2)


def test_twins_keep_counts_per_year():
    yrs = np.array([2022] * 10 + [2023] * 10)
    keep = np.array([True] * 4 + [False] * 6 + [True] * 7 + [False] * 3)
    nets = np.arange(20, dtype=float) - 10
    tn, tw = US.selection_twins(yrs, keep, nets, n=5, seed=1)
    assert tn.shape == (5,) and np.all((tw >= 0) & (tw <= 1))


def test_lake_plan_never_mixes_eras():
    plan = UE.lake_plan()
    for name, src in plan.items():
        if name.endswith(("_2021.parquet", "_2022.parquet", "_2023.parquet")):
            assert "lake_joined" not in str(src), name
        if name.endswith(("_2024.parquet", "_2025.parquet")):
            assert "lake_joined" in str(src), name
        assert "_MONTH_" not in name
