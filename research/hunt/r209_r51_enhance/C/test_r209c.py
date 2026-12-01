"""Tests for R209 family C and the joint selection (PREREG Amendment C): the one scorer (goal per block, lots, the paired
test), SLIP2 reaching E's compiled engine, the families' rows rebuilt from their own code (parity with E's, G's and L's
registries), the 2x reconciliation, the per-block choices unchanged when a test block's labels are scrambled (exit, gate
and skip; independent and sequential), the twins' entry window, and the outputs' row counts.

    python3 -m pytest research/hunt/r209_r51_enhance/C/test_r209c.py -q

Tests on the real trades skip when the caches (~/.cache/iraalgo/r209) are missing. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r209cfam as C  # noqa: E402

STUDY = HERE.parent
HAVE = all(p.exists() for p in (C.GTRADES, C.LBASE, C.CACHE / "enets_std.npz", C.CACHE / "enets_slip2.npz",
                                 Path("~/.cache/iraalgo/r209/L/fits.pkl").expanduser(),
                                 Path("~/.cache/iraalgo/r209/E/r51_paths.npz").expanduser()))
real = pytest.mark.skipif(not HAVE, reason="R209 caches not built")


# ------------------------------------------------------------------------------------------------ synthetic scorer
def toy(n_per_block=40, seed=0):
    rng = np.random.default_rng(seed)
    days, blocks = [], []
    for b, a, _ in C.BLOCKS:
        for k in range(n_per_block):
            days.append(a + timedelta(days=k // 2))
            blocks.append(b)
    n = len(days)
    net = rng.normal(50, 500, n)
    return pd.DataFrame(dict(day=days, block=blocks, net2=net, net2t=net + 20, net1=net + 40, und="NIFTY"))


def test_baseline_against_itself_is_not_a_goal_and_p_is_one():
    df = toy()
    r = C.score(df, C.ones(df), C.base_nets(df))
    assert r["goal"] is False and r["p"] == 1.0 and r["dd_ok"]
    for b in C.BN:
        assert r[f"{b}_net_s2"] == r[f"{b}_base_net_s2"]


def test_goal_needs_win_and_net_in_every_block_and_60pct():
    df = toy()
    good = np.where(df.net2 > 0, df.net2 + 100, 50.0)        # every trade a win, more net
    nets = {"s2": good, "tk": good, "1x": good}
    r = C.score(df, C.ones(df), nets)
    assert r["goal"] and r["p"] < 0.01
    bad = good.copy()
    bad[df.block.values == "T2"] = -10.0                     # T2 fails
    r = C.score(df, C.ones(df), {"s2": bad, "tk": good, "1x": good})
    assert not r["goal"] and r["goal_tk"] and not r["T2_goal_s2"] and r["T1_goal_s2"]
    # a win rate under 60% fails even with more net
    lo = np.where(np.arange(len(df)) % 2 == 0, 5000.0, -100.0)
    r = C.score(df, C.ones(df), {"s2": lo, "tk": lo, "1x": lo})
    assert not r["goal"] and r["T1_win_s2"] == 0.5


def test_skip_and_no_fill_are_not_trades_and_size_reads_the_lower_lot():
    df = toy()
    lots = C.ones(df)
    lots[::4] = 0
    n2 = df.net2.to_numpy(float).copy()
    n2[1::4] = np.nan
    r = C.score(df, lots, {"s2": n2, "tk": n2, "1x": n2})
    assert r["T1_trades_s2"] == 20
    size = np.where(np.arange(len(df)) % 2 == 0, 2.0, 1.0)
    x = np.where(np.arange(len(df)) % 2 == 0, -10.0, 10.0)      # the 2-lot trades all lose
    r = C.score(df, size, {"s2": x, "tk": x, "1x": x}, size=True)
    assert r["T1_win_s2"] == 0.0 and r["T1_avg_lots"] == 1.5
    assert r["T1_base_net_s2"] == round(df.net2[df.block == "T1"].sum() * 1.5)


# ------------------------------------------------------------------------------------------------ SLIP2 through E's code
def test_slip2_constants_reach_es_compiled_engine(tmp_path):
    code = ("import sys; sys.path.insert(0, %r); import r209ceng as G; D, S, S6 = G.setup('slip2'); import numpy as np; "
            "P = np.full((5, 375), np.nan); P[0, 5:40] = 100; P[1, 5:40] = 101; P[2, 5:40] = 99; P[3, 5:40] = 100; "
            "P[4] = 1e6; print(S6.entry_fill(P, 5, 355, 75.0, 2.0)[1])" % str(HERE))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()[-1]
    assert abs(float(out) - (100.1 + 2 * 0.05)) < 1e-9          # r2(100 x 1.001) + 2 x 1 tick


def test_setup_refuses_slip2_after_numba_is_loaded():
    code = ("import sys, numba; sys.path.insert(0, %r); import r209ceng as G\n"
            "try:\n    G.setup('slip2')\nexcept RuntimeError:\n    print('refused')" % str(HERE))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert "refused" in out


# ------------------------------------------------------------------------------------------------ real data
@pytest.fixture(scope="module")
def world():
    if not HAVE:
        pytest.skip("caches")
    df = C.frame()
    F = C.folds(df)
    E = C.ENets()
    return df, F, E


@real
def test_trade_table_order_and_the_2x_reconciliation(world):
    df, F, E = world
    o = C.check_e_order(df)
    assert o["same_key"] == len(df) == 3014 and o["e_base2_eq_net2t"] == len(df) and o["e_base1_eq_net1"] == len(df)
    # E's cache carried und / side grouped by index (Amendment C, correction 2: 846 wrong BSE flags); fixed in E's build
    # on 1 Dec 2026 (PREREG fix 4), so every row's index is now in line. C still reprices with R202's own index.
    assert o["e_bse_flag_wrong"] == 0 and o["e_und_in_line"] == len(df)
    sp = E.ns2[E.ix[C.LOCK]]
    assert np.isfinite(sp).sum() > 3000
    flip = (df.net2 > 0) & (df.net2L <= 0)
    assert flip.sum() > 0 and not ((df.net2 <= 0) & (df.net2L > 0)).any()
    # every flipped trade is a breakeven / lock exit (at 1x), L's 2x below G's, typically by about Rs 15
    assert set(df.why[flip]) <= {"lock", "step_lock"}
    d = df.net2[flip] - df.net2L[flip]
    assert (d > 0).all() and 5 < d.median() < 30


@real
def test_e_rank_first_is_es_own_train_pick(world):
    import r209esearch as ESR
    df, F, E = world
    base2 = df.net2.to_numpy(float)
    d2 = {v: E.ns2[j] for j, v in enumerate(E.vids)}
    for b, (tr, _) in F.items():
        assert C.e_rank(E, df, tr, base2)[0] == ESR.train_pick(E.vids, d2, base2, tr)


@real
def test_e_and_g_rows_match_their_registries(world):
    df, F, E = world
    Ereg = pd.read_csv(STUDY / "E" / "registry.csv").set_index("vid")
    rng = np.random.default_rng(1)
    for vid in list(rng.choice(E.vids, 25, replace=False)) + [C.LOCK]:
        r = C.score(df, C.ones(df), E.nets_asE(vid), with_p=False)       # E's own BSE flags
        e = Ereg.loc[vid]
        assert r["net_tk"] == e.net and r["goal_tk"] == bool(e.goal)
        for b in C.BN:
            assert r[f"{b}_net_tk"] == e[f"{b}_net"] and r[f"{b}_trades_tk"] == e[f"{b}_trades"]
    Greg = pd.read_csv(STUDY / "G" / "registry.csv").set_index("id")
    gates, G = C.g_gates()
    for gid in ("F:b15_ge:4", "Q:nifty_ret15:ge:q50", "Q:f_brk_atr:ge:q20", "I:drop:SENSEX"):
        lots = C.gate_mask(df, F, {b: [G[gid]] for b in F})
        r = C.score(df, lots, C.base_nets(df))
        g = Greg.loc[gid]
        assert abs(r["net_s2"] - g.net2) <= 1 and r["trades"] == g.n and r["goal"] == bool(g.goal) and abs(r["p"] - g.p) < 1e-4
        assert r["max_dd"] == g.max_dd


@real
def test_l_rows_with_ls_own_nets_match_its_registry(world):
    df, F, E = world
    W = C.LWorld(df, primary=False)
    Lreg = pd.read_csv(STUDY / "L" / "registry.csv").set_index("variant")
    nets = dict(C.base_nets(df), s2=df.net2L.to_numpy(float))
    for rec in (("raw", "r30", "lr", "skip"), ("app", "app", "ens", "size"), ("raw", "tb", "hgb", "skip")):
        name = W.name(*rec)
        lots, _ = W.lots(*rec)
        r = C.score(df, lots, nets, rec[3] == "size", base_cols={"s2": "net2L"})
        x = Lreg.loc[name]
        assert r["goal"] == bool(x.goal) and abs(r["p"] - x.p_paired) < 1e-4
        for b in C.BN:
            assert r[f"{b}_net_s2"] == x[f"{b}_net"] and r[f"{b}_win_s2"] == x[f"{b}_win"]


def _scrambled(df, E, blk, seed=5):
    """A copy of the trade table and of E's nets with every outcome of block `blk`'s rows shuffled among themselves."""
    rng = np.random.default_rng(seed)
    m = np.flatnonzero(df.block.values == blk)
    p = rng.permutation(m)
    d = df.copy()
    for c in ("net1", "net2", "net2t", "net2L"):
        v = d[c].to_numpy(float).copy()
        v[m] = v[p]
        d[c] = v
    E2 = object.__new__(C.ENets)
    E2.__dict__.update(E.__dict__)
    for k in ("n1", "ntk", "ns2"):
        a = getattr(E, k).copy()
        a[:, m] = a[:, p]
        setattr(E2, k, a)
    return d, E2


@real
@pytest.mark.parametrize("blk", ["T2", "T3"])
def test_per_block_choices_unchanged_when_a_test_blocks_labels_are_scrambled(world, blk):
    import r209csearch as CS
    df, F, E = world
    W = C.LWorld(df, primary=False)
    W.tr = W.tr.copy()
    W.tr["net2"] = df.net2.to_numpy(float)
    gates, G = C.g_gates()
    import r209gsearch as GS
    ch = GS.choose(df, F, gates)
    a = CS.CBuilder(df, F, E, ch, W)
    d2, E2 = _scrambled(df, E, blk)
    W2 = C.LWorld.__new__(C.LWorld)
    W2.__dict__.update(W.__dict__)
    W2.tr = W.tr.copy()
    W2.tr["net2"] = d2.net2.to_numpy(float)
    ch2 = GS.choose(d2, F, gates)
    b2 = CS.CBuilder(d2, F, E2, ch2, W2)
    upto = [b for b in C.BN if b <= blk]
    for b in upto:
        assert a.erank[b][:3] == b2.erank[b][:3]
        assert a.g_list(b, None) == b2.g_list(b, None)
        ex = a.erank[b][0]
        assert a.g_list(b, ex)[:3] == b2.g_list(b, ex)[:3]
        assert a.l_list(b, None, None)[:2] == b2.l_list(b, None, None)[:2]
        gid = a.g_list(b, ex)[0]
        assert a.l_list(b, ex, gid)[:2] == b2.l_list(b, ex, gid)[:2]
        for combo in CS.COMBOS:
            pa, pb = a.wf(combo, "seq"), b2.wf(combo, "seq")
            assert pa[b] == pb[b]
    # and the scramble does change the scrambled block's own numbers (the test is not vacuous)
    assert not np.allclose(df.net2.values, d2.net2.values)


@real
def test_twin_entries_stay_in_the_window(tmp_path, world):
    df, F, E = world
    take = list(range(0, 3014, 300))
    spec = dict(rows=[dict(name="x", shape=None, take=take, seed=1)], n=3)
    i, o = tmp_path / "i.json", tmp_path / "o.json"
    i.write_text(json.dumps(spec))
    subprocess.run([sys.executable, str(HERE / "r209ceng.py"), "twins", str(i), str(o)], check=True)
    z = json.loads(o.read_text())["x"]
    assert z["trades"] == len(take) and len(z["twin_net"]) == 3
    assert all(0 <= w <= f <= len(take) for w, f in z["twin_wins_filled"])


# ------------------------------------------------------------------------------------------------ outputs
@pytest.mark.skipif(not (STUDY / "results" / "summary.json").exists(), reason="run not done")
def test_outputs_count_every_row_and_parity_holds():
    s = json.loads((STUDY / "results" / "summary.json").read_text())
    fam = s["counts"]["by_family"]
    assert fam["E"]["rows"] == 1747 and fam["G"]["rows"] == 502 and fam["L"]["rows"] == 80 and fam["C"]["rows"] == 65
    assert s["counts"]["total_rows"] == 1747 + 502 + 80 + 65
    p = s["parity"]
    assert p["E"]["ticks_only_mismatch"] == 0 and p["G"]["mismatch"] == 0 and p["L_own_2x"]["mismatch"] == 0
    reg = pd.read_csv(HERE / "registry.csv")
    assert len(reg) == 65 and reg.id.is_unique
    assert (reg.kind == "wf").sum() == 8 and (reg.kind == "wf_nb").sum() == 18 and (reg.kind == "fixed").sum() == 5
    assert (reg.kind == "fixed_nb").sum() == 34
    assert reg[reg.kind.isin(["fixed", "fixed_nb"])].in_sample_pick.all()
    j = pd.read_csv(STUDY / "results" / "joint.csv")
    assert len(j) == s["counts"]["total_rows"] and j.id.is_unique
    fin = j[j.finalist]
    assert ((fin.q_joint <= 0.10) & fin.goal & fin.dd_ok & fin.neighbours_ok).all() and len(fin) == s["counts"]["finalists"]
