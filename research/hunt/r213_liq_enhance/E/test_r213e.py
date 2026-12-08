"""Tests for R213 family E (PREREG_E.md): the loader (strikes, blocks and embargo; the built cache against R202's trades and
R212's 2x), the simulator's parity with R207's (index exits and need off, unpadded breakeven), hand-worked exits (index
exit row, time stop unless +5 %, target traded through, padded breakeven), the look-ahead guard (an exit reads no minute
after its exit row; no exit before the fill), and the scoring (goal and Goal 65 per block, sign flip = robust, overlaps,
one per book, walk-forward picks read their training span only). Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("NUMBA_CACHE_DIR", str(Path("~/.cache/iraalgo/r213/E/numba_test").expanduser()))
import r213edata as D  # noqa: E402
import r213esim as S  # noqa: E402
import r213esearch as R  # noqa: E402

ROOT = HERE.parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from research.validation import robust as RB  # noqa: E402

HAVE = D.PATHS.exists()


def path(n=60, start=100.0, seed=0, vol=200.0):
    rng = np.random.default_rng(seed)
    C = np.full((5, 375), np.nan)
    p = start
    for j in range(n):
        o = p
        c = max(o * (1 + rng.normal(0, 0.03)), 1.0)
        C[0, j], C[3, j] = o, c
        C[1, j], C[2, j] = max(o, c) * 1.01, min(o, c) * 0.99
        C[4, j] = vol
        p = c
    return C


def sim(C, e=0, sq=50, fx=-1, stop_f=-1.0, tgt_f=-1.0, tabs=-1.0, steps="NONE", be=0.0, rs_arm=0.0, rs_step=1.0,
        tr_arm=-1.0, tr_gap=0.0, tmax=-1, need=-1.0, qty=15.0, cost="1x", be_rs=0.0):
    fb, fs, fst, tk = S.COST[cost]
    return S.simulate(C, e, sq, fx, stop_f, tgt_f, tabs, S.LADDERS[steps], be, rs_arm, rs_step, tr_arm, tr_gap, tmax,
                      need, qty, tk, be_rs, fb, fs, fst)


# ------------------------------------------------------------------------------------------------ loader
def test_strikes_atm_1itm_2itm():
    assert D.strike_of(50000, "C", 1, 100) == 50000
    assert D.strike_of(50000, "C", 0, 100) == 50100 and D.strike_of(50000, "C", 2, 100) == 49900
    assert D.strike_of(50000, "P", 0, 100) == 49900 and D.strike_of(50000, "P", 2, 100) == 50100


def test_blocks_and_embargo():
    assert D.block_of(date(2025, 3, 31)) == "" and D.block_of(date(2025, 4, 1)) == "T1"
    assert D.block_of(date(2026, 6, 30)) == "T2" and D.block_of(date(2026, 11, 13)) == "T3"
    days = [date(2025, 3, d) for d in range(20, 32)] + [date(2025, 4, 2)]
    f = dict((n, (tr, te)) for n, tr, te in D.folds(days))
    tr, te = f["T1"]
    cal = sorted(set(days))
    cut = [x for x in cal if x < date(2025, 4, 1)][-5]
    assert all((d < cut) == bool(t) for d, t in zip(days, tr))
    assert te.sum() == 1 and not (tr & te).any()


@pytest.mark.skipif(not HAVE, reason="cache not built")
def test_cache_matches_r202_and_r212():
    df, P = D.load()
    ref = json.loads(D.TRADES.read_text())[D.ARM]
    D.check_against_r202(df, ref)
    z = np.load(D.R212)
    assert np.abs(df.net2.values - z["LIQ_net_s2_1"]).max() < 1e-6
    assert np.abs(df.net2_k2.values - z["LIQ_net_s2_2"]).max() < 1e-6
    assert round(df.net2.sum()) == 143311
    assert P.shape == (len(df), 3, 5, 375)


@pytest.mark.skipif(not HAVE, reason="cache not built")
def test_columns_follow_rows_not_groups():
    df, _ = D.load()
    ref = json.loads(D.TRADES.read_text())[D.ARM]
    for i in (0, 1, len(df) // 2, len(df) - 1):
        assert df.und.iloc[i] == ref[i]["und"] and df.side.iloc[i] == ref[i]["side"]
    assert set(df.book.unique()) <= {5, 15, 30}
    assert ((df.fx < 0) | (df.fx > df.er_sig)).all()


# ------------------------------------------------------------------------------------------------ engine
def test_parity_with_r207_when_additions_off():
    sys.path.insert(0, str(HERE.parents[1] / "r207_r52_winrate65"))
    import r207sim as S7
    for seed in range(25):
        C = path(seed=seed)
        for kw in (dict(stop_f=0.15, tmax=20), dict(stop_f=0.3, rs_arm=1000.0, rs_step=500.0, tmax=45),
                   dict(tr_arm=0.1, tr_gap=0.1, tmax=60), dict(tgt_f=0.2, stop_f=0.2), dict(be=101.0, be_rs=250.0)):
            a = sim(C, **kw)
            b = S7.simulate(C, 0, 50, kw.get("stop_f", -1.0), -1.0, kw.get("tgt_f", -1.0), -1.0, S.LADDERS["NONE"],
                            kw.get("be", 0.0), kw.get("rs_arm", 0.0), kw.get("rs_step", 1.0), kw.get("tr_arm", -1.0),
                            kw.get("tr_gap", 0.0), kw.get("tmax", -1), 0, 0.0, 15.0, 1.0, kw.get("be_rs", 0.0), 1.0, 1.0)
            assert np.allclose(np.nan_to_num(np.array(a, float)), np.nan_to_num(np.array(b, float))), (seed, kw)


def test_index_exit_sells_at_the_open_of_fx():
    C = path(seed=1)
    r = sim(C, fx=10)
    assert r[4] == 10 and r[5] == S.R_IX
    assert abs(r[2] - max(round(C[0, 10] * S.COST["1x"][1], 2) - 1.0 * 1.0 * S.TICK, 0.0)) < 1e-9
    r2 = sim(C, fx=-1)
    assert r2[4] == 50 and r2[5] == S.R_SQ


def test_time_stop_unless_up_need():
    C = path(seed=2)
    C[3, :] = C[0, 0]                          # flat closes: the time stop acts
    C[1, :20] = C[0, 0] * 1.01
    C[2, :20] = C[0, 0] * 0.99
    r = sim(C, tmax=10, need=0.05)
    assert r[4] == 9 and r[5] == S.R_TIME
    C2 = C.copy()
    C2[3, 9] = C[0, 0] * 1.10                  # up 10% at the 10th minute: no time stop
    r2 = sim(C2, tmax=10, need=0.05)
    assert r2[4] != 9


def test_target_fills_only_when_traded_through():
    C = path(seed=3)
    E = C[0, 0]
    C[1, 5] = E * 1.2                          # touches exactly
    C[1, :5] = E
    r = sim(C, tgt_f=0.2)
    assert not (r[4] == 5 and r[5] == S.R_TARGET)
    C[1, 5] = E * 1.2 + 0.05
    r = sim(C, tgt_f=0.2)
    assert r[4] == 5 and r[5] == S.R_TARGET


def test_padded_breakeven_equals_r106_stop_price():
    sys.path.insert(0, str(HERE.parents[1] / "r206_r52_enhance"))
    import r206sim as S6
    re_ = np.array([100.0, 250.35, 41.2])
    q = np.array([15.0, 30.0, 75.0])
    dn = np.array([20300, 20400, 20500])
    bse = np.zeros(3, bool)
    ticks = np.array([1.0, 2.0, 4.0])
    got = S.be_padded(re_, q, dn, bse, ticks, 2.0, 0.998)
    for i in range(3):
        rx = re_[i]
        for _ in range(6):
            rx = re_[i] + S6.round_trip(np.array([re_[i]]), np.array([max(rx, 0.0)]), q[i:i + 1], dn[i:i + 1],
                                        bse[i:i + 1])[0] / q[i]
        want = np.ceil(np.round((rx + 2 * 2.0 * ticks[i] * S.TICK) / 0.998 / S.TICK, 6)) * S.TICK
        assert abs(got[i] - want) < 1e-9
    assert (got > S6.breakeven(re_, q, dn, bse)).all()          # padded sits above the plain breakeven


def test_two_x_costs_more_and_k2_scales():
    C = path(seed=4)
    a = sim(C, stop_f=0.15, tmax=20)
    b = sim(C, stop_f=0.15, tmax=20, cost="s2")
    assert b[1] > a[1] and b[2] <= a[2] + 1e-9
    g = S.scale_shape(dict(S.SHAPE, rs_arm=1000.0, rs_step=500.0, tgt_rs=250.0, be_rs=150.0), 2)
    assert (g["rs_arm"], g["rs_step"], g["tgt_rs"], g["be_rs"]) == (2000.0, 1000.0, 500.0, 300.0)


@pytest.mark.parametrize("kw", [dict(stop_f=0.15, tmax=20, need=0.05, fx=30), dict(rs_arm=300.0, rs_step=150.0, tmax=60),
                                dict(tr_arm=0.1, tr_gap=0.1, stop_f=0.3), dict(tgt_f=0.05, tmax=10)])
def test_exit_reads_no_minute_after_its_exit_row(kw):
    for seed in range(10):
        C = path(seed=seed)
        r = sim(C, **kw)
        xr = int(r[4])
        assert xr >= int(r[3]) >= 0
        rng = np.random.default_rng(seed)
        for _ in range(3):
            C2 = C.copy()
            if xr + 1 < 375:
                C2[:4, xr + 1:] = np.abs(rng.normal(100, 30, size=C2[:4, xr + 1:].shape))
            r2 = sim(C2, **kw)
            if r[5] in (S.R_SQ, S.R_IX):         # sold at the open of the exit row: that row is read, no later one
                C3 = C.copy()
                C3[:4, xr + 1:] = 1.0
                r2 = sim(C3, **kw)
            assert np.allclose(np.nan_to_num(np.array(r, float)), np.nan_to_num(np.array(r2, float)))


# ------------------------------------------------------------------------------------------------ scoring
def _blk(n):
    return np.array(["T1"] * n + ["T2"] * n + ["T3"] * n)


def test_goal_and_goal65_need_every_block():
    blk = _blk(4)
    base = np.array([10, -5, -5, 3] * 3, float)
    v = np.array([10, 10, 10, -1] * 3, float)
    r = R.block_stats(v, None, blk, base)
    assert r["goal"] and R.g65(r)
    v2 = v.copy()
    v2[8:] = [-10, -10, 10, -1]
    r2 = R.block_stats(v2, None, blk, base)
    assert not r2["goal"] and not R.g65(r2)


def test_sign_flip_equals_robust():
    rng = np.random.default_rng(5)
    for _ in range(5):
        x = rng.normal(0.2, 1, 120)
        assert R.sign_p(x, R.flip_signs(len(x))) == RB.sign_flip_p(x, R.NFLIP, R.SEED)


def test_overlaps_and_one_per_group():
    er = np.array([10, 20, 40, 10])
    xr = np.array([50, 30, 60, 15])
    g = np.array(["a", "a", "a", "b"])
    dn = np.zeros(4, int)
    order = R.group_order([g], dn, er)
    f = np.ones(4, bool)
    assert R.overlaps(order, g, er, xr, f) == 1            # 20 < 50 (held); 40 >= 30 (the previous trade's exit)
    keep = R.one_per_group(order, g, er, xr, f)
    assert keep.tolist() == [True, False, False, True]     # 40 < 50: the first trade is still held


def test_walk_forward_picks_read_training_rows_only():
    rng = np.random.default_rng(7)
    n = 300
    base = rng.normal(0, 100, n)
    nets = {f"v{i}": rng.normal(10 * i, 100, n) for i in range(5)}
    tr = np.zeros(n, bool)
    tr[:100] = True
    picks = [R.train_pick(list(nets), nets, base, tr, by) for by in ("net", "win")] + [R.g65_pick(list(nets), nets, tr)]
    nets2 = {k: np.where(tr, v, rng.normal(-1e4, 1, n)) for k, v in nets.items()}
    base2 = np.where(tr, base, 1e6)
    picks2 = [R.train_pick(list(nets2), nets2, base2, tr, by) for by in ("net", "win")] + [R.g65_pick(list(nets2), nets2, tr)]
    assert picks == picks2


def test_grid_size_and_named_rows():
    G = S.grid()
    assert len(G) == 14160 and len({x[0] for x in G}) == len(G)
    vids = {x[0] for x in G}
    assert all(v in vids for v in S.NAMED.values()) and S.APPX_VID in vids
    by = {x[0]: x[5] for x in G}
    v3 = by[S.NAMED["R209-V3 (R51 V3)"]]
    assert (v3["rs_arm"], v3["rs_step"], v3["stop_f"], v3["tmax"], v3["ix"], v3["money"]) == (1000, 500, 0.30, 45, 0, 1)
    c = by[S.NAMED["R72-combo +ix"]]
    assert (c["rs_arm"], c["rs_step"], c["stop_f"], c["tmax"], c["ix"]) == (1500, 1000, -1.0, 90, 1)


@pytest.mark.skipif(not (HERE / "registry.csv").exists(), reason="search not run")
def test_registry_has_every_row():
    import pandas as pd
    reg = pd.read_csv(HERE / "registry.csv")
    assert len(reg) == 14160 + 1 + 3
    assert {"BASE", "E-WF", "E-WF-W", "E-WF-65"} <= set(reg.vid)
