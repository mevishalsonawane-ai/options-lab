"""R213 family C tests (../PREREG_C.md): the re-walk, the look-ahead and fold-leak guards, whole lots, the scorer's parity
with E / G / L and the unseen spec conversion. Uses the caches in ~/.cache/iraalgo/r213 (built by the family scripts).

    python3 -m pytest research/hunt/r213_liq_enhance/C/test_r213c.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r213cwalk as CW  # noqa: E402

HAVE = (Path("~/.cache/iraalgo/r213/C/cnets.npz").expanduser().exists()
        and Path("~/.cache/iraalgo/r213/C/lfits.pkl").expanduser().exists())
need = pytest.mark.skipif(not HAVE, reason="family C caches not built")


# ------------------------------------------------------------------------------------------------ the walk (pure)
def test_walk_one_position_a_unit():
    unit = np.array([0, 0, 0, 1, 1])
    er = np.array([10, 20, 40, 5, 6])
    xr = np.array([30, 25, 50, 7, 9])
    t = CW.walk_units(unit, er, xr, np.ones(5, bool))
    assert t.tolist() == [0, 2, 3]                      # 20 <= 30 blocked; 6 <= 7 blocked


def test_walk_no_fill_holds_nothing():
    unit = np.zeros(3, int)
    er = np.array([10, 20, 30])
    xr = np.array([100, 25, 40])
    t = CW.walk_units(unit, er, xr, np.array([False, True, True]))
    assert t.tolist() == [1, 2]


def test_walk_decides_from_earlier_exits_only():
    rng = np.random.default_rng(0)
    unit = np.repeat(np.arange(30), 4)
    er = np.tile([5, 30, 60, 90], 30)
    xr = er + rng.integers(1, 60, len(er))
    f = rng.random(len(er)) > 0.1
    t0 = CW.walk_units(unit, er, xr, f)
    for k in range(0, len(er), 7):                      # change every LATER candidate's exit: decisions up to k unchanged
        xr2 = xr.copy()
        xr2[k + 1:] = er[k + 1:] + rng.integers(1, 200, len(er) - k - 1)
        t1 = CW.walk_units(unit, er, xr2, f)
        assert [i for i in t0 if i <= k] == [i for i in t1 if i <= k]


def test_walk_equal_signal_row_is_blocked():
    t = CW.walk_units(np.zeros(2, int), np.array([10, 30]), np.array([30, 40]), np.ones(2, bool))
    assert t.tolist() == [0]                             # the app's walk: er <= busy is skipped


# ------------------------------------------------------------------------------------------------ with the caches
@pytest.fixture(scope="module")
def W():
    import r213csearch as S
    return S.World()


@need
def test_rewalk_parity_with_the_app(W):
    u = W.u
    t = u.walk(u.xr1_app, np.ones(u.n, bool), np.ones(u.n, bool))
    assert sorted(np.flatnonzero(t).tolist()) == sorted(u.base_idx.tolist())


@need
def test_baseline_equals_r212_and_families(W):
    import r213cfam as C
    lots, nets, size, xr, ex = W.row(None, None, None, None, False)
    r = C.score(W.u, lots, nets, size)
    assert r["net"] == 124347 and r["trades"] == 1072 and abs(r["win"] - 0.4748) < 1e-4
    assert round(float(np.nansum(W.u.app[("s2", 1)][W.u.base_idx]))) == 143311
    assert round(float(np.nansum(W.u.app[("s2", 2)][W.u.base_idx]))) == 334096


@need
def test_exit_nets_equal_e(W):
    E = np.load(Path("~/.cache/iraalgo/r213/E/enets.npz").expanduser())
    ev = [str(v) for v in E["vids"]]
    for v in list(W.xn)[:12]:
        if v == "APPX":
            continue
        a = W.xn[v][("s2", 1)][W.u.base_idx]
        b = E["ns2"][ev.index(v)]
        assert np.array_equal(np.isnan(a), np.isnan(b)) and np.nanmax(np.abs(a - b)) < 1e-6


@need
def test_whole_lots_only():
    import r213cfam as C
    with pytest.raises(ValueError):
        C.pick(np.ones(3), np.ones(3), np.array([1.0, 1.5, 2.0]))
    x = C.pick(np.array([1.0, 2.0, 3.0]), np.array([10.0, 20.0, 30.0]), np.array([0, 1, 2]))
    assert x.tolist() == [0.0, 2.0, 30.0]


@need
def test_gate_thresholds_read_training_rows_only(W):
    """Each block's threshold is unchanged when every feature dated on or after its cut-off is scrambled."""
    import r213cfam as C
    u = W.u
    g0 = u.g.copy()
    rng = np.random.default_rng(1)
    for b in C.BN:
        tr = u.Fb[b][0]
        later = np.array([d >= min(np.asarray(list(u.g.day))[~tr & (np.asarray(list(u.g.day)) >= C.START)])
                          for d in u.g.day])
        before = {gid: C.gate_thr(u, gid, b) for gid in C.GATES.values()}
        try:
            for col in C.GATE_COLS:
                u.g.loc[later, col] = rng.normal(0, 3, int(later.sum()))
            for gid, v in before.items():
                after = C.gate_thr(u, gid, b)
                assert after == v or (np.isnan(after) and np.isnan(v)), (gid, b)
        finally:
            u.g = g0.copy()


@need
def test_ewf_pick_ignores_test_blocks(W):
    u, E = W.u, W.E
    base2 = u.g.net2.to_numpy(float)
    ns2 = E.ns2.copy()
    picks = {b: E.rank(base2, tr) for b, (tr, _) in u.Fb.items()}
    rng = np.random.default_rng(2)
    try:
        for b, (tr, te) in u.Fb.items():
            E.ns2 = ns2.copy()
            E.ns2[:, te] = rng.normal(0, 5000, (ns2.shape[0], int(te.sum())))
            b2 = base2.copy()
            b2[te] = rng.normal(0, 5000, int(te.sum()))
            assert E.rank(b2, tr) == picks[b]
    finally:
        E.ns2 = ns2


@need
def test_wf_train_key_ignores_test_blocks(W):
    """C-WF's training key of a block is unchanged when every net dated on or after the block's cut-off is scrambled."""
    import r213csearch as S
    u = W.u
    rec = ("X1", "FK", "SLR", "ZNN")
    saved = {v: dict(d) for v, d in W.xn.items()}
    app = dict(u.app)
    rng = np.random.default_rng(3)
    for b in S.BN:
        key = S.train_key(W, b, rec)
        later = ~u.F[b][0] & (u.days >= S.C.START)
        try:
            for v, d in W.xn.items():
                W.xn[v] = {k: np.where(later, rng.normal(0, 5000, u.n), a) for k, a in d.items()}
            for k, a in app.items():
                u.app[k] = np.where(later, rng.normal(0, 5000, u.n), a)
            assert S.train_key(W, b, rec) == key, b
        finally:
            for v, d in saved.items():
                W.xn[v] = dict(d)
            u.app.update(app)


@need
def test_l_cut_reads_training_rows_only(W):
    """L's per-block cut (and the SLR skip's q, chosen on training nets) is unchanged when every net dated on or after the
    block's cut-off is scrambled."""
    L = W.L
    tr0 = L.tr.copy()
    rng = np.random.default_rng(4)
    for b in L.LS.BLOCKS:
        L._cache.clear()
        ref = L.per("SLR")[b]
        cut_day = L.fits[f"app|r15|{b}"]["cut"]
        try:
            m = (L.tr.day >= cut_day).values
            L.tr.loc[m, "net2"] = rng.normal(0, 5000, int(m.sum()))
            L._cache.clear()
            new = L.per("SLR")[b]
            assert new["cut"] == ref["cut"] and new["q"] == ref["q"], b
        finally:
            L.tr = tr0.copy()
            L._cache.clear()


@need
def test_refit_rows_end_before_the_cutoff(W):
    for key, st in W.L.fits.items():
        if key.split("|")[0] in ("raw", "app") and key.split("|")[1] in ("own", "r15"):
            start = W.L.LS.BLOCKS[key.split("|")[2]][0]
            assert st["cut"] < start


@need
def test_refit_parity_on_same_rows(W):
    assert W.L.parity["max_abs_on_same_row"] < 1e-6
    assert W.L.parity["same_raw_row"] >= 1260


@need
def test_scorer_parity_with_families(W):
    import r213csearch as S
    par = S.parity_e(W)
    for k, v in par.items():
        if k == "BASE":
            continue
        assert v["net"][0] == v["net"][1], (k, v)
        assert abs(v["p"][0] - v["p"][1]) < 1e-3, (k, v)


@need
def test_rw_trade_lists_are_one_a_unit(W):
    lots, nets, size, xr, ex = W.row("K10L", "FK", "SLR", None, True)
    idx = np.flatnonzero(lots > 0)
    u = W.u
    xr1 = W.xr1(ex)
    for a, b in zip(idx[:-1], idx[1:]):
        if u.unit[a] == u.unit[b]:
            assert u.er_sig[b] > xr1[a]


def test_unseen_shape_conversion_refuses_index_exits():
    import r213cunseen as UN
    with pytest.raises(AssertionError):
        UN.to_r209(dict(money=1, ix=1, need=-1.0, tgt_f=-1.0, stop_f=-1.0, tgt_rs=0.0, steps="NONE", rs_arm=0.0,
                        rs_step=0.0, tr_arm=-1.0, tr_gap=0.0, tmax=30, be_rs=0.0))
    g = UN.to_r209(dict(money=1, ix=0, need=-1.0, tgt_f=-1.0, stop_f=-1.0, tgt_rs=0.0, steps="NONE", rs_arm=2000.0,
                        rs_step=1000.0, tr_arm=-1.0, tr_gap=0.0, tmax=30, be_rs=0.0))
    assert "ix" not in g and g["rs_arm"] == 2000.0


def test_unseen_parse():
    import r213cunseen as UN
    assert UN.parse("C-X1-FK-SLR-Z200-nr") == ("X1", "FK", "SLR", "Z200")
    assert UN.parse("C-app-nogate-K30-1lot-rw") == (None, None, "K30", None)
