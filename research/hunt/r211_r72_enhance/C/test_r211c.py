"""R211 family C guards (PREREG_C.md section 6): folds and thresholds read training rows only, the walk-forward choice is
unchanged when the test blocks' nets are scrambled, the re-walk decides a candidate from earlier exits only, the scorer's
rules (same-lots baseline, per-lot win of a sizing row, the paired test), the reconciliation, and the parities that the run
relies on. Plain-English notes, 1 Dec 2026.

    python3 -m pytest research/hunt/r211_r72_enhance/C/test_r211c.py -q
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "r106_small_targets"))
import r211cfam as C  # noqa: E402

HAVE = (C.CACHE / "cands.npz").exists() and (C.CACHE / "rewalk.json").exists() and (C.CACHE / "lfits.pkl").exists()
need = pytest.mark.skipif(not HAVE, reason="C caches not built (~/.cache/iraalgo/r211/C)")


# ------------------------------------------------------------------------------------------------ pure parts
def test_folds_embargo_and_no_leak():
    days = [date(2024, 11, 20) + timedelta(days=i) for i in range(800) if (date(2024, 11, 20) + timedelta(days=i)).weekday() < 5]
    F = C.cal_folds(days, days)
    cal = sorted(set(days))
    for b, lo, hi in C.BLOCKS:
        tr, te = F[b]
        last_train = max(d for d, t in zip(days, tr) if t)
        assert last_train < lo
        gap = [d for d in cal if last_train < d < lo]
        assert len(gap) == C.EMBARGO - 1 + 1 - 1 or len(gap) >= C.EMBARGO - 1    # the 5th-last day before is the cut
        assert not (tr & te).any()
        assert all(lo <= d <= hi for d, t in zip(days, te) if t)


def test_walk_decides_from_earlier_exits_only():
    """The app's walk (R106's walk_day, side2): changing a LATER candidate's exit row never changes whether an earlier
    candidate is taken (look-ahead guard of the re-walk)."""
    import r106walk as W
    rng = np.random.default_rng(5)
    for _ in range(50):
        ers = np.sort(rng.integers(5, 300, 8))
        cands = [dict(er=int(e), side="C" if rng.random() < 0.5 else "P") for e in ers]
        xr = [int(e + rng.integers(1, 90)) for e in ers]
        units = [(("NIFTY", date(2025, 5, 2)), cands, "side2")]

        def walk(xs):
            pr = [[dict(er=c["er"], xr=x, net=1.0, side=c["side"]) for c, x in zip(cands, xs)]]
            return [t["er_sig"] for t in W.walk_day(units, pr)]

        base = walk(xr)
        k = int(rng.integers(1, 8))
        xr2 = list(xr)
        for j in range(k, 8):
            xr2[j] = int(ers[j] + rng.integers(1, 200))
        new = walk(xr2)
        early = set(int(e) for e in ers[:k])
        assert [e for e in base if e in early] == [e for e in new if e in early]


def _toy_universe(n_days=60, per_day=3, seed=1):
    """A tiny stand-in for C.Universe (the scorer reads n, blk, is_base, base, days, c)."""
    rng = np.random.default_rng(seed)
    days = []
    for i in range(n_days):
        d = date(2025, 4, 1) + timedelta(days=i * 7)
        days += [d] * per_day
    n = len(days)

    class U:
        pass
    u = U()
    u.n = n
    u.days = np.asarray(days)
    u.blk = np.array([C.block_of(d) for d in days])
    u.is_base = np.ones(n, bool)
    x = rng.normal(100, 800, n)
    u.base = {k: x.copy() for k in C.COSTS}
    u.c = pd.DataFrame(dict(er=np.tile(np.arange(per_day) * 30 + 10, n_days), dn=[d.toordinal() for d in days],
                            und=["NIFTY"] * n))
    return u


def test_scorer_baseline_equal_row_has_p1_and_no_goal():
    u = _toy_universe()
    r = C.score(u, np.ones(u.n), u.base)
    assert r["p"] == 1.0 and r["goal"] is False
    assert r["net_s2"] == round(float(u.base["s2"].sum()))


def test_scorer_sizing_same_lots_baseline_and_per_lot_win():
    u = _toy_universe()
    lots = np.where(np.arange(u.n) % 2 == 0, 2.0, 1.0)
    r = C.score(u, lots, u.base, size=True)
    for b in C.BN:
        m = u.blk == b
        if not m.any():
            continue
        avg = lots[m].mean()
        assert abs(r[f"{b}_base_net_s2"] - round(u.base["s2"][m].sum() * avg)) <= 1
        w_all = (u.base["s2"][m] > 0).mean()
        w_two = (u.base["s2"][m & (lots == 2)] > 0).mean()
        assert abs(r[f"{b}_win_s2"] - round(min(w_all, w_two), 4)) < 1e-9
    # a sizing row cannot raise the per-lot win above the all-trade win
    assert all(r[f"{b}_win_s2"] <= r[f"{b}_base_win_s2"] + 1e-9 for b in C.BN if (u.blk == b).any())


def test_train_key_reads_training_rows_only():
    u = _toy_universe()
    tr = np.zeros(u.n, bool)
    tr[: u.n // 3] = True
    x = u.base["s2"].copy()
    k1 = C.train_key(u, np.ones(u.n), x, tr, False)
    x2 = x.copy()
    x2[~tr] = np.random.default_rng(9).normal(0, 5000, (~tr).sum())
    u.base = {k: np.where(tr, v, x2) for k, v in u.base.items()}
    k2 = C.train_key(u, np.ones(u.n), x2, tr, False)
    assert k1 == k2


# ------------------------------------------------------------------------------------------------ on the caches
@pytest.fixture(scope="module")
def world():
    import r211csearch as S
    return S.World()


@need
def test_universe_holds_the_app_trades_and_baseline(world):
    u = world.u
    assert u.n == 8568 and len(u.base_idx) == 2315 and len(set(u.base_idx)) == 2315
    assert (np.abs(u.c.net1.values[u.base_idx] - u.g.net.values) < 1e-6).all()


@need
def test_reconciliation_l_vs_primary(world):
    """L's 2x differs only by the level padding: same trades, 1x equal, wins flip mostly from small wins at breakeven."""
    b = pd.read_parquet(C.ECACHE.parent / "L" / "base2x.parquet")
    g = world.u.g
    assert (np.abs(b.net1.values - g.net.values) < 1e-6).all()
    flip = (g.net2.values > 0) & (b.e2x.values <= 0)
    assert flip.sum() == 65
    assert set(g.why[flip]) <= {"lock", "step_lock"}
    assert np.median(g.net2.values[flip]) < 5 and np.median(b.e2x.values[flip]) < -5


@need
def test_candidate_prices_equal_E_on_the_app_trades(world):
    E, u = world.E, world.u
    for v in C.EXITS.values():
        k = E.ix[v]
        a = world.xn[v]["s2"][u.base_idx]
        assert np.allclose(a, E.ns2[k], equal_nan=True)
        assert np.allclose(world.xn[v]["1x"][u.base_idx], E.n1[k], equal_nan=True)


@need
def test_rewalk_parity_and_app_walk(world):
    assert list(world.rw["__app__"]) == list(world.u.base_idx)


@need
def test_gate_threshold_reads_training_rows_only(world):
    """Scrambling f_ret5 on every row not in a block's training span leaves that block's threshold unchanged."""
    import r211gsearch as GS
    u = world.u
    g = {x["id"]: x for x in GS.singles()}["Q:f_ret5:ge:q20"]
    rng = np.random.default_rng(3)
    for b, (trb, _) in u.Fb.items():
        t1 = GS.threshold(g, u.g[trb])
        gg = u.g.copy()
        gg.loc[~trb, "f_ret5"] = rng.normal(0, 1, (~trb).sum())
        assert GS.threshold(g, gg[trb]) == t1


@need
def test_wf_choice_unchanged_when_test_nets_scrambled(world):
    """C-WF's ranking for a block reads its training rows only: scramble every net dated on or after the block's first day
    (that block and the later ones) and the block's ranking does not move."""
    import r211csearch as S
    r0 = S.wf_rank(world)
    rng = np.random.default_rng(11)
    u = world.u
    for b, lo, _ in C.BLOCKS:
        later = np.array([d >= lo for d in u.days])
        saved_b = {k: v.copy() for k, v in u.base.items()}
        saved_x = {v: {k: a.copy() for k, a in d.items()} for v, d in world.xn.items()}
        try:
            for k in u.base:
                u.base[k][later & u.is_base] = rng.normal(0, 3000, int((later & u.is_base).sum()))
            for v in world.xn:
                for k in world.xn[v]:
                    world.xn[v][k][later] = rng.normal(0, 3000, int(later.sum()))
            r1 = S.wf_rank(world)
        finally:
            for k in saved_b:
                u.base[k] = saved_b[k]
            world.xn.update(saved_x)
        assert [x["recipe"] for x in r0[b]] == [x["recipe"] for x in r1[b]]


@need
def test_size_cut_is_oof_quantile(world):
    for sk, rec in C.SIZES.items():
        for b in C.BN:
            oof = world.lfits[f"raw|r15|{b}"]["oof"][rec[2]]
            assert world.size_cut(rec[2], b, 1 / 3) == float(np.quantile(oof, 1 / 3))


@need
def test_refit_scores_equal_stored():
    par = json.loads((C.CACHE / "lfits_parity.json").read_text())
    for b, d in par.items():
        for m, x in d.items():
            assert x["max_abs"] == 0.0 and x["nan_mismatch"] == 0


@need
def test_frozen_rules_format():
    p = HERE / "frozen_rules.json"
    if not p.exists():
        pytest.skip("run first")
    z = json.loads(p.read_text())
    for r in z["rules"] + z["u_priceable_cores"]:
        assert {"id", "exit", "keep"} <= set(r)
        assert r["exit"] == "app" or r["exit"]["recipe"]["money"] in (0, 1, 2)
        if r["keep"]:
            assert r["keep"]["op"] in ("<", "<=", ">", ">=") and np.isfinite(r["keep"]["thr"])
    for r in z["u_priceable_cores"]:
        assert r["exit"]["recipe"]["money"] == 1
