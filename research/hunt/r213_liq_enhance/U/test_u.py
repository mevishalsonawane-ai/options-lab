"""R213 family U tests (PREREG_U.md): pure parts, the read-once ledger, and look-ahead / scramble guards. No data needed.

    python3 -m pytest research/hunt/r213_liq_enhance/U/test_u.py -q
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
    assert UR.listed_itm(keys, "C", 17100.0, 50.0) == 17000.0
    assert UR.listed_itm(keys, "P", 17100.0, 50.0) == 17200.0
    assert UR.listed_itm([("C", 17200.0)], "C", 17100.0, 50.0) is None
    assert UR.listed_itm([], "P", 17100.0, 50.0) is None


class _D:
    def __init__(self, d, con):
        self.d, self.con = d, con


def test_fix_strikes_only_before_seen_and_only_unlisted():
    con = {("C", 17000.0): 1, ("C", 17100.0): 1, ("P", 17200.0): 1, ("P", 17150.0): 1}
    old, new = date(2022, 3, 1), date(2025, 1, 2)
    days = {old: _D(old, con), new: _D(new, con)}
    units = [(("FINNIFTY", old, 30), [dict(er=10, side="C", strike=17050.0),     # ATM 17100: unlisted -> 17000
                                      dict(er=12, side="P", strike=17150.0),     # listed: untouched
                                      dict(er=14, side="P", strike=17250.0)], None, "book"),  # ATM 17200: no listed >= 17250
             (("FINNIFTY", new, 30), [dict(er=10, side="C", strike=17050.0)], None, "book")]
    log = UR.fix_strikes(units, lambda u: days, {"FINNIFTY": 50.0}, date(2024, 11, 20))
    c = units[0][1]
    assert c[0]["strike"] == 17000.0 and c[0]["strike_named"] == 17050.0
    assert c[1]["strike"] == 17150.0 and "strike_named" not in c[1]
    assert c[2]["strike"] == 17250.0                                  # nothing listed: left (it will not fill)
    assert units[1][1][0]["strike"] == 17050.0                        # never on the seen window
    assert log == {("FINNIFTY", old, 10, "C")}


def test_fallback_reads_no_minutes():
    """Scramble guard: the fallback depends only on the day's listed keys and the ATM, never on any price minute."""
    keys = [("C", float(k)) for k in range(16000, 18001, 100)]
    a = UR.listed_itm(keys, "C", 17100.0, 50.0)
    rng = np.random.default_rng(0)
    for _ in range(5):
        shuffled = [keys[i] for i in rng.permutation(len(keys))]
        assert UR.listed_itm(shuffled, "C", 17100.0, 50.0) == a


# ------------------------------------------------------------------------------------------------ wick (look-ahead)
class _I:
    def __init__(self, idx):
        self.idx = idx


def test_liq_bar_reads_only_minutes_before_entry():
    import r195study as R195
    rng = np.random.default_rng(3)
    o = 100 + np.cumsum(rng.normal(0, 1, 375))
    c = o + rng.normal(0, 0.3, 375)
    a = np.vstack([o, np.maximum(o, c) + 0.5, np.minimum(o, c) - 0.5, c])
    er, book = 120, 15
    bar = R195.liq_bar(_I(a), er, book)
    assert bar[0] == a[0, er - book] and bar[3] == a[3, er - 1]
    a2 = a.copy()
    for k in range(4):
        a2[k, er:] = rng.permutation(a2[k, er:])                     # scramble the entry minute and later
    assert R195.liq_bar(_I(a2), er, book) == bar
    assert np.isclose(RR.opposing_wick(100, 110, 99, 104, +1), 6 / 11)
    assert np.isclose(RR.opposing_wick(100, 110, 99, 104, -1), 1 / 11)


def test_gate_keep_nan_and_ops():
    v = [0.1, 0.35, 0.5, np.nan]
    assert UP.gate_keep(v, "<", 0.35, "take").tolist() == [True, False, False, True]
    assert UP.gate_keep(v, "<", 0.35, "skip").tolist() == [True, False, False, False]
    assert UP.gate_keep(v, ">=", 0.35).tolist() == [False, True, True, True]


def test_keep_mask_file_absent_rows_taken(tmp_path):
    d = date(2022, 3, 1)
    fr = pd.DataFrame(dict(und=["BANKNIFTY"] * 3, day=[d] * 3, er=[10, 20, 30], side=["C", "P", "C"], book=[15, 5, 15]))
    kf = pd.DataFrame(dict(und=["BANKNIFTY"], day=[d], er=[20], side=["P"], book=[5], keep=[False]))
    kf.to_parquet(tmp_path / "k.parquet")
    m = UP.keep_mask(fr, {"file": str(tmp_path / "k.parquet"), "column": "keep"}, UP.CKEY)
    assert m.tolist() == [True, False, True]
    assert UP.keep_mask(fr, None, UP.CKEY).all()


def test_filter_units_keeps_order_and_pairs():
    units = [(("B", date(2022, 1, 3), 15), [dict(er=1), dict(er=5)], None, "book"),
             (("B", date(2022, 1, 3), 5), [dict(er=2)], None, "book")]
    pr1 = [["a0", "a1"], ["b0"]]
    pr2 = [["A0", "A1"], ["B0"]]
    u2, a, b = UP.filter_units(units, pr1, pr2, {(0, 1), (1, 0)})
    assert [len(u[1]) for u in u2] == [1, 1] and a == [["a1"], ["b0"]] and b == [["A1"], ["B0"]]
    u2, a, b = UP.filter_units(units, pr1, pr2, {(1, 0)})
    assert len(u2) == 1 and a == [["b0"]]


# ------------------------------------------------------------------------------------------------ the read ledger
def test_ledger_refuses_second_read(tmp_path, monkeypatch):
    monkeypatch.setattr(UP, "READS", tmp_path / "reads.json")
    monkeypatch.setattr(UP, "RESULTS", tmp_path)
    spec = {"id": "X", "exit": "app", "keep": None}
    UP.ledger_check(spec, "unseen")
    UP.ledger_write(spec, "unseen", {"kept": 1})
    with pytest.raises(PermissionError):
        UP.ledger_check(spec, "unseen")
    with pytest.raises(PermissionError):
        UP.ledger_check(dict(spec, keep={"column": "wick"}), "unseen")   # the id, whatever the spec
    UP.ledger_check(spec, "parity")
    assert json.loads((tmp_path / "reads.json").read_text())["X"]["hash"] == UP.spec_hash(spec)


def test_price_rule_needs_the_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(UP, "RESULTS", tmp_path)
    with pytest.raises(PermissionError):
        UP.price_rule({"id": "Y", "exit": "app", "keep": None}, "unseen")


def test_rewalk_needs_app_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(UP, "RESULTS", tmp_path)
    with pytest.raises(ValueError):
        UP.price_rule({"id": "Z", "exit": {"recipe": dict(US.U_B_RECIPE)}, "keep": None, "rewalk": True}, "parity")


def test_frozen_recipes():
    s = UP.resolve_shape({"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"})
    assert s["money"] == 0 and s["stop_f"] == 0.3 and s["tmax"] == 45 and s["rs_arm"] == 1000 and s["rs_step"] == 500
    fr = json.loads((HUNT / "r211_r72_enhance" / "C" / "frozen_rules.json").read_text())
    rec = [r for r in fr["rules"] if r["id"] == "R211C:C-L1590-R33-SLR-nr"][0]["exit"]["recipe"]
    assert {k: v for k, v in rec.items() if k != "tgt_f"} == US.U_B_RECIPE
    with pytest.raises(ValueError):
        UP.resolve_shape({"recipe": {"money": 0, "tmax": 30}})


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
    args = (e, np.full(n, 355), np.full(n, 15.0), np.full(n, 19000), np.zeros(n, bool))
    for shape in (UP.resolve_shape({"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"}),
                  UP.resolve_shape({"recipe": dict(US.U_B_RECIPE)})):
        a = S.Pricer(P, *args).price(shape, 1.0)["net"]
        P2 = P.copy()
        for i in range(n):
            cut = e[i] - 6
            P2[i, 0, :4, :cut] = P2[i, 0, :4, :cut][:, rng.permutation(cut)]
        b = S.Pricer(P2, *args).price(shape, 1.0)["net"]
        assert np.allclose(a, b, equal_nan=True)


# ------------------------------------------------------------------------------------------------ study pure parts
def test_years_and_goal():
    assert US.year_of(date(2021, 8, 1)) == 0 and US.year_of(date(2021, 8, 2)) == 2021
    assert US.year_of(date(2024, 11, 19)) == 2024 and US.year_of(date(2024, 11, 20)) == 0
    b = {str(y): dict(trades=10, win=0.42, net=100) for y in US.FULL_YEARS}
    r = {str(y): dict(trades=10, win=0.51, net=101) for y in US.FULL_YEARS}
    assert US.goal(r, b)["every_full_year"]
    r["2023"] = dict(trades=10, win=0.49, net=500)            # under 50% fails even above the baseline's win
    assert not US.goal(r, b)["every_full_year"]


def test_full_stats_payoff_breakeven():
    s = US.full_stats([100, -50, 100, -50], [date(2022, 1, 3)] * 2 + [date(2022, 1, 4)] * 2)
    assert s["payoff"] == 2.0 and s["breakeven_win"] == round(1 / 3, 4) and s["win"] == 0.5


def test_paired_union_of_days():
    d1, d2, d3 = date(2022, 1, 3), date(2022, 1, 4), date(2022, 1, 5)
    r = US.paired([10.0, 7.0], [d1, d3], [5.0, -20.0], [d1, d2], n=200)      # a re-walk can add a day
    assert r["days"] == 3 and r["mean_diff"] == round((5 + 20 + 7) / 3, 2)
    r = US.paired([np.nan], [d1], [5.0], [d1], n=200)                        # no fill counts 0
    assert r["mean_diff"] == -5.0


def test_windows_never_overlap():
    assert UE.WINDOWS["unseen"][4] < UE.WINDOWS["parity"][3] == UE.SEEN_FROM
