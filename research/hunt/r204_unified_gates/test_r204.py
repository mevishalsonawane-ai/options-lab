"""R204 tests: the gates match R196's definitions, look-ahead scrambles, the one-position walk, the sizing rule and the
2021-2023 read-once guard. Synthetic data unless a cached table is named (those skip when it is absent).

    python3 -m pytest research/hunt/r204_unified_gates/test_r204.py -q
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
sys.path.insert(0, str(HERE))
import r204cfg as K  # noqa: E402
import r204rules as RU  # noqa: E402

R196 = K.HUNT / "r196_pr19_reproduce"
for p in (K.ROOT / "research", K.ROOT, K.HUNT / "r29", K.HUNT / "r72", K.HUNT / "r195_pr19_forward", K.HUNT / "h4",
          R196 / "r72", R196 / "liq"):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import r195rules as RR  # noqa: E402
import r196rules as R  # noqa: E402
import liq196data as RD  # noqa: E402
import liq196signals as SG  # noqa: E402

D0 = date(2025, 1, 6)


# ------------------------------------------------------------------------------------------------ gates = R196's
def test_thresholds_are_r196s():
    assert K.MIN_BRK == RR.MIN_BREAK_STRENGTH
    assert K.MAX_WICK == RR.MAX_OPPOSING_WICK == SG.K.MAX_WICK
    assert K.FK_R72 == R.FK_MIN_RATIO
    assert K.FK_LIQ == RD.FK_MIN_RATIO


def _r196_keep(c, filters):
    """r196study.keep, restated from R196's own pieces (importing r196study needs the lake)."""
    if "str" in filters and not R.straddle_expanding(c["str"]):
        return False
    if "brk" in filters and (c["brk"] is None or c["brk"] < RR.MIN_BREAK_STRENGTH - RR.EPS):
        return False
    if "wick" in filters and not (c["wick"] < RR.MAX_OPPOSING_WICK - RR.EPS):
        return False
    if "fk" in filters and not R.fk_pass(c["fk"]):
        return False
    return True


def test_r72_gates_match_r196_on_a_grid():
    rng = np.random.default_rng(1)
    vals = [None, float("nan"), 0.0, 0.4999999, 0.5, 0.69999, 0.7, 0.35, 0.34999, -0.01, 1.2]
    for _ in range(3000):
        c = dict(brk=rng.choice(vals[2:] + [None]), wick=float(rng.choice([0.0, 0.2, 0.34999, 0.35, 0.36, 0.9])),
                 str=rng.choice(vals), fk=rng.choice(vals))
        for gates in (("wick",), ("brk", "fk"), ("str", "brk", "wick"), ("str", "brk", "wick", "fk")):
            assert RU.r72_keep(c["brk"], c["wick"], c["str"], c["fk"], gates) == _r196_keep(c, gates), (c, gates)


def test_liq_gates_match_r196():
    rng = np.random.default_rng(2)
    for _ in range(3000):
        o, c = rng.uniform(99, 101, 2)
        h = max(o, c) + rng.choice([0.0, rng.uniform(0, 2)])
        lo = min(o, c) - rng.choice([0.0, rng.uniform(0, 2)])
        side = int(rng.choice([1, -1]))
        w = SG.opposing_wick(o, h, lo, c, side)
        assert RU.liq_keep(w, 0.01, 0.7, ("wick",)) == SG.passes_wick(o, h, lo, c, side)
        st = rng.choice([float("nan"), -0.01, 0.0, 1e-9, 0.2])
        fk = rng.choice([float("nan"), 0.59999, 0.6, 0.61])
        want_st = bool(np.isfinite(st) and st > 0)          # liq196study.gate: straddle > 0, unknown fails
        want_fk = bool(np.isfinite(fk) and fk >= RD.FK_MIN_RATIO - 1e-12)
        assert RU.liq_keep(0.0, st, fk, ("str",)) == want_st
        assert RU.liq_keep(0.0, st, fk, ("fk",)) == want_fk


def test_pool_cut_and_indices():
    c = pd.DataFrame(dict(arm=["R72", "R72", "LIQ", "LIQ", "R72"], und=["NIFTY", "BANKNIFTY", "NIFTY", "NIFTY", "NIFTY"],
                          e=[255, 100, 255, 256, 256], brk=[0.6, 0.6, None, None, 0.6], wick=[0.1, 0.1, 0.1, 0.1, 0.1],
                          strad=[0.1, 0.1, 0.1, 0.1, 0.1], fk=[0.8, 0.8, 0.8, 0.8, 0.8]))
    p = RU.pool(c, K.CONFIGS["uni_exbn"])
    assert list(p.index) == [0, 2]                  # BANKNIFTY out (Ex-BN), entries after 13:30 out
    assert list(RU.pool(c, K.CONFIGS["uni_all5"]).index) == [0, 1, 2]
    assert list(RU.pool(c, K.CONFIGS["baseline"]).index) == [0, 1, 4]   # R72 only, no cut


# ------------------------------------------------------------------------------------------------ look-ahead
def test_gate_values_ignore_rows_after_the_signal():
    rng = np.random.default_rng(3)
    t = 120
    h = 100 + rng.random(375)
    lo = h - rng.random(375)
    strad = 1 + rng.random(375)
    cl = 100 + np.cumsum(rng.normal(0, 0.1, 375))
    a = (RD.parkinson_rv_pct(h, lo, t), R.straddle_vs_0920(strad, t), R.semi_vol_pct(cl[:t + 1], 1))
    h2, lo2, s2 = h.copy(), lo.copy(), strad.copy()
    h2[t + 1:], lo2[t + 1:], s2[t + 1:] = rng.permutation(h2[t + 1:]) * 3, 0.5, rng.random(375 - t - 1)
    b = (RD.parkinson_rv_pct(h2, lo2, t), R.straddle_vs_0920(s2, t), R.semi_vol_pct(cl[:t + 1], 1))
    assert a == b


def _cand(day, e, arm="R72", rank=0.0, und="NIFTY", ok=True, entry=100.0, qty=75.0, xr=None, net=10.0):
    return dict(day=day, e=e, arm=arm, rank=rank, und=und, base_ok=ok, base_entry=entry, base_qty=qty,
                base_xr=e + 10 if xr is None else xr, base_net1=net, base_net2=2 * net, base_net3=3 * net,
                base_net1_2x=net, base_net2_2x=2 * net, base_net3_2x=3 * net)


def test_walk_scramble_future_outcomes_keeps_past_decisions():
    rng = np.random.default_rng(4)
    rows = []
    for d in range(30):
        for _ in range(8):
            e = int(rng.integers(5, 300))
            rows.append(_cand(date.fromordinal(D0.toordinal() + d), e, arm=str(rng.choice(["R72", "LIQ"])),
                              rank=float(rng.random()), und=str(rng.choice(K.UNDS)), xr=e + int(rng.integers(1, 60)),
                              net=float(rng.normal(0, 500)), entry=float(rng.uniform(50, 300))))
    c = pd.DataFrame(rows)
    cut = date.fromordinal(D0.toordinal() + 15)
    a = RU.walk(c, "base", sized=True)
    c2 = c.copy()
    fut = c2.day >= cut
    for col in ("base_net1", "base_net2", "base_net3", "base_xr", "base_entry", "base_ok"):
        c2.loc[fut, col] = rng.permutation(c2.loc[fut, col].values)
    b = RU.walk(c2, "base", sized=True)
    pa, pb = a[a.day < cut], b[b.day < cut]
    assert pa[["day", "e", "arm", "und", "lots"]].values.tolist() == pb[["day", "e", "arm", "und", "lots"]].values.tolist()


def test_walk_decision_uses_no_later_candidate_on_the_same_day():
    c = pd.DataFrame([_cand(D0, 10, xr=20), _cand(D0, 30, xr=40)])
    a = RU.walk(c, "base", False)
    c2 = pd.concat([c, pd.DataFrame([_cand(D0, 35, arm="LIQ", xr=200, net=-9e9)])], ignore_index=True)
    b = RU.walk(c2, "base", False)
    assert a[["e"]].values.tolist() == b[b.e <= 30][["e"]].values.tolist()


# ------------------------------------------------------------------------------------------------ the one-position walk
def test_walk_one_position_and_busy_rule():
    c = pd.DataFrame([_cand(D0, 10, xr=20), _cand(D0, 15, xr=25), _cand(D0, 20, xr=30), _cand(D0, 21, xr=50)])
    t = RU.walk(c, "base", False)
    assert t.e.tolist() == [10, 21]                  # 15 and 20 while open (entry row must be after the exit row)


def test_walk_liquidity_first_on_tie_then_rank():
    c = pd.DataFrame([_cand(D0, 10, arm="R72", rank=-5.0, xr=30), _cand(D0, 10, arm="LIQ", rank=-3000 + 3, xr=30),
                      _cand(D0, 10, arm="LIQ", rank=-1500 + 0, xr=30)])
    t = RU.walk(c, "base", False)
    assert len(t) == 1 and t.arm.iloc[0] == "LIQ" and t["rank"].iloc[0] == -2997   # 30-minute book first
    c = pd.DataFrame([_cand(D0, 10, arm="R72", rank=-0.6, und="SENSEX"), _cand(D0, 10, arm="R72", rank=-0.9, und="NIFTY")])
    assert RU.walk(c, "base", False).und.tolist() == ["NIFTY"]                         # highest break strength first


def test_walk_unusable_never_takes_the_slot_and_caps():
    c = pd.DataFrame([_cand(D0, 10, ok=False, xr=100), _cand(D0, 11, entry=800.0, qty=75.0, xr=100),
                      _cand(D0, 12, xr=13)])
    t = RU.walk(c, "base", False)
    assert t.e.tolist() == [12]                      # no fill and a lot over Rs 50,000 skipped, slot stays free
    rows = [_cand(D0, 10 * k, und="NIFTY", xr=10 * k + 1) for k in range(1, 6)] + [_cand(D0, 60, arm="LIQ", xr=61)]
    t = RU.walk(pd.DataFrame(rows), "base", False)
    assert t.arm.tolist() == ["R72"] * 3 + ["LIQ"]  # at most 3 R72 entries per index a day; Liquidity has no cap
    t = RU.walk(pd.DataFrame(rows), "base", False, per_arm_day=1)
    assert t.arm.tolist() == ["R72", "LIQ"]


def test_walk_new_day_frees_the_slot():
    d1 = date.fromordinal(D0.toordinal() + 1)
    c = pd.DataFrame([_cand(D0, 300, xr=365), _cand(d1, 5, xr=20)])
    assert len(RU.walk(c, "base", False)) == 2


# ------------------------------------------------------------------------------------------------ sizing
def test_lots_for():
    assert RU.lots_for(200.0, 75.0, False) == 1        # 15,000
    assert RU.lots_for(200.0, 75.0, True) == 3         # 45,000
    assert RU.lots_for(300.0, 75.0, True) == 2         # 22,500 x 2 = 45,000; x 3 = 67,500
    assert RU.lots_for(500.0, 75.0, True) == 1         # 37,500
    assert RU.lots_for(700.0, 75.0, True) == 0         # 52,500: skipped
    assert RU.lots_for(700.0, 75.0, False) == 0
    assert RU.lots_for(50_000 / 75.0, 75.0, False) == 1   # exactly the cap
    assert RU.lots_for(float("nan"), 75.0, True) == 0


def test_net_lots_charges_on_the_whole_quantity():
    seen = []

    def ch(buy, px, q):
        seen.append((buy, px, q))
        return 20.0 + 0.001 * px * q                      # a flat part, so L lots is not L x one lot
    n3 = RU.net_lots(100.0, 110.0, 75.0, 3, ch)
    assert seen == [(True, 100.0, 225.0), (False, 110.0, 225.0)]
    assert n3 == pytest.approx(10 * 225 - 40 - 0.001 * 225 * 210)
    assert n3 > 3 * RU.net_lots(100.0, 110.0, 75.0, 1, ch)


def test_sized_walk_uses_the_lots_net():
    c = pd.DataFrame([_cand(D0, 10, entry=200.0, qty=75.0, net=7.0)])
    t = RU.walk(c, "base", True)
    n1, n2 = RU.trade_nets(t, "base")
    assert t.lots.tolist() == [3] and n1.tolist() == [21.0] and n2.tolist() == [21.0]


# ------------------------------------------------------------------------------------------------ verdict rules
def test_claim_match_limits_pass():
    m = RU.claim_match(dict(trades=330, win=0.70, net=100_000), dict(trades=359, win=0.716, net=132_894))
    assert m == dict(trades=True, win=True, net=True, reproduces=True)
    assert not RU.claim_match(dict(trades=597, win=0.63, net=35_831), dict(trades=359, win=0.716, net=132_894))["reproduces"]
    assert RU.limits_fit(dict(max_dd=40_000, worst_month=["2025-01", -13_000]))["fits"]
    assert not RU.limits_fit(dict(max_dd=40_001, worst_month=["2025-01", -1]))["fits"]
    assert not RU.limits_fit(dict(max_dd=1, worst_month=["2025-01", -13_001]))["fits"]
    ok = dict(net_2x=1, day_t_2x=2.0, win=0.62)
    assert RU.unseen_pass(ok, 0.72)["passes"]
    assert not RU.unseen_pass(dict(ok, win=0.6199), 0.72)["passes"]
    assert not RU.unseen_pass(dict(ok, day_t_2x=1.99), 0.72)["passes"]
    assert not RU.unseen_pass(dict(ok, net_2x=0), 0.72)["passes"]
    assert not RU.unseen_pass(dict(ok, day_t_2x=None), 0.72)["passes"]


def test_signals_equal_nan_aware():
    a = pd.DataFrame(dict(day=[D0, D0], short_day=[True, False], room_ok=[None, True], done=[np.nan, 705.0],
                          side=[np.nan, 1.0], level=[np.nan, 1.0], target=[np.nan, np.nan], o=[np.nan, 1.0],
                          h=[np.nan, 1.0], l=[np.nan, 1.0], c=[np.nan, 1.0], exit_at=[np.nan, 825.0]))
    assert RU.signals_equal(a, a.copy())
    b = a.copy()
    b.loc[1, "level"] = 1.5
    assert not RU.signals_equal(a, b)


# ------------------------------------------------------------------------------------------------ read-once guard
def test_guard_unseen(tmp_path):
    f = tmp_path / "results" / "UNSEEN_READ"
    ts = RU.guard_unseen(f)
    assert f.read_text().startswith(ts) and "T" in ts and ts.endswith("+00:00")
    with pytest.raises(RuntimeError):
        RU.guard_unseen(f)
    assert f.read_text().startswith(ts)                 # the first time stays


def test_real_unseen_flag_refuses_a_second_read():
    if not K.UNSEEN_FLAG.exists():
        pytest.skip("2021-2023 not read yet")
    with pytest.raises(RuntimeError):
        RU.guard_unseen()


def test_unseen_build_was_after_the_flag():
    b = K.OUT / "build_unseen.json"
    if not (K.UNSEEN_FLAG.exists() and b.exists()):
        pytest.skip("no unseen build")
    t_flag = pd.Timestamp(K.UNSEEN_FLAG.read_text().strip())
    t_build = pd.Timestamp(b.stat().st_mtime, unit="s", tz="UTC")
    assert t_build >= t_flag


# ------------------------------------------------------------------------------------------------ data parity (cache)
def test_insample_parity_with_r196_r197():
    p = K.OUT / "build_insample.json"
    if not p.exists():
        pytest.skip("in-sample tables not built")
    par = json.loads(p.read_text())["parity"]
    r, q = par["r72"], par["liq"]
    assert r["ours"] == r["r197"] == r["matched"] == r["strike_same"] == r["fk_known_same"]
    assert r["brk_max_diff"] == 0.0 and r["fk_max_diff"] == 0.0 and r["net_app_max_diff"] < 1e-6
    assert q["ours"] == q["r197_audit"] == q["matched"] == q["fk_known_same"]
    assert q["strad_max_diff"] == 0.0 and q["fk_max_diff"] == 0.0 and q["net_app_max_diff"] < 1e-6


def test_saved_tables_use_only_their_era():
    for era, (a, b) in (("insample", (K.IN_FIRST, K.IN_LAST)), ("unseen", (K.UNSEEN_FIRST, K.UNSEEN_LAST))):
        p = K.OUT / f"cands_{era}.parquet"
        if not p.exists():
            continue
        d = pd.to_datetime(pd.read_parquet(p, columns=["day"]).day).dt.date
        assert d.min() >= a and d.max() <= b
