"""R221 tests: vote counting on hand-made signals, the families' rules, the look-ahead scramble on every family's signal
(all 104 pool strategies on synthetic sessions, combined by every A / B / C-vote rule, and family D's features), a leaky
control that must be caught, the walk-forward selection (C, E) never reading the test block, the walk's tie rule and the
variant count (538).

    python3 -m pytest research/hunt/r221_combinations/test_r221.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R220 = HERE.parent / "r220_online_backtest"
for p in (str(HERE), str(R220), str(ROOT), str(HERE.parent / "r218_small_account")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r221comb as CB  # noqa: E402
import r221study as RS  # noqa: E402
import r220sig as SG  # noqa: E402
import r220study as ST  # noqa: E402
import test_r220 as T0  # noqa: E402

N = CB.N


# ------------------------------------------------------------------------------------------------ votes
def test_votes_most_recent_in_window_same_day():
    g = CB.event_grid(2, [0, 0, 0, 1], [10, 12, 30, 2], [1, -1, 1, 1])
    v = CB.votes(g, 5)
    assert v[0, 9] == 0 and v[0, 10] == 1 and v[0, 11] == 1
    assert v[0, 12] == -1 and v[0, 16] == -1 and v[0, 17] == 0       # 12 + 5 - 1 = 16 is the last minute it counts
    assert v[0, 30] == 1 and v[0, 34] == 1 and v[0, 35] == 0
    assert v[1, 2] == 1 and v[1, 6] == 1 and v[1, 7] == 0
    assert v[1, 0] == 0 and v[1, 1] == 0                              # nothing carries over from the day before
    assert (CB.votes(g, 1) == g).all()                                # w 1: only the minute itself


def test_both_sides_in_one_minute_is_no_vote():
    g = CB.event_grid(1, [0, 0], [20, 20], [1, -1])
    assert g[0, 20] == 0 and (CB.votes(g, 15) == 0).all()


def _three(rows_sides, nd=1):
    return np.stack([CB.votes(CB.event_grid(nd, [0] * len(rs), [r for r, _ in rs], [s for _, s in rs]), 5)
                     for rs in rows_sides])


def test_raw_entries_count_disagreement_and_rising_edge():
    V = _three([[(50, 1)], [(52, 1)], [(53, 1)], [(54, -1)], [(200, -1)], [(201, -1)], [(202, -1)]])
    up, dn = CB.counts(V)
    assert up[0, 53] == 3 and dn[0, 54] == 1
    i, t, s = CB.raw_entries(up, dn, 3, 0)
    assert list(zip(t.tolist(), s.tolist())) == [(53, 1), (202, -1)]      # 54: one against (m 0) -> no new entry
    i, t, s = CB.raw_entries(up, dn, 3, 1)
    assert list(zip(t.tolist(), s.tolist())) == [(53, 1), (202, -1)]      # still true at 54: no second edge
    i, t, s = CB.raw_entries(up, dn, 4, 2)
    assert len(t) == 0


def test_entries_only_in_the_decision_window_and_on_ok_days():
    V = _three([[(1, 1)], [(2, 1)], [(3, 1)], [(320, 1)], [(321, 1)], [(322, 1)]])
    up, dn = CB.counts(V)
    i, t, s = CB.raw_entries(up, dn, 3, 0)
    assert t.tolist() == [CB.LO]                    # 3 agree from row 3, but the window opens at 09:20 (row 4)
    i, t, s = CB.raw_entries(up, dn, 3, 0, day_ok=np.array([False]))
    assert len(t) == 0


def test_balanced_and_group_votes():
    V = _three([[(100, 1)], [(100, 1)], [(100, -1)], [(100, 1)], [(100, 1)]])
    cats = ["a", "a", "b", "c", "d"]
    CV = CB.cat_votes(V, cats, ["a", "b", "c", "d"])
    assert CV[:, 0, 100].tolist() == [1, -1, 1, 1]
    i, t, s = CB.balanced_entries(CV, 2)
    assert len(t) == 0                               # a category against -> no entry
    CV2 = CB.cat_votes(V[[0, 1, 3, 4]], ["a", "a", "c", "d"], ["a", "c", "d"])
    i, t, s = CB.balanced_entries(CV2, 3)
    assert t.tolist() == [100] and s.tolist() == [1]
    cats = ["trend-indicator", "trend-indicator", "oscillator", "pivot-level", "pivot-level"]
    V = _three([[(100, 1)], [(100, 1)], [(100, 1)], [(100, 1)], [(100, -1)]])
    GV = CB.group_votes(V, cats, 1)
    assert GV[:, 0, 100].tolist() == [1, 1, 0]       # L: one up and one down -> no group vote
    assert CB.group_entries(GV, "2of3")[1].tolist() == [100]
    assert len(CB.group_entries(GV, "3of3")[1]) == 0
    assert CB.group_votes(V, cats, 2)[:, 0, 100].tolist() == [1, 0, 0]


def test_vote_k():
    assert [CB.vote_k(n) for n in (3, 5, 10, 20)] == [2, 2, 3, 5]


def test_variant_count_is_538():
    assert RS.variant_count() == RS.N_TOTAL == 538


def test_pool_is_104_and_groups_cover_known_categories():
    P = RS.pool()
    assert len(P) == 104 and not {s["id"] for s in P} & set(CB.EXCLUDED)
    cats = {s["category"] for s in P}
    assert len(cats) == 15 and "expiry" not in cats
    for g in CB.GROUPS.values():
        assert set(g) <= cats
    n = {k: sum(s["category"] in g for s in P) for k, g in CB.GROUPS.items()}
    assert n == {"T": 20, "O": 12, "L": 47}


# ------------------------------------------------------------------------------------------------ look-ahead
def _synthetic(seed, nd=10):
    rng = np.random.default_rng(seed)
    idx = T0._days(rng, nd)
    ex, av = T0._extras(rng, nd, idx)
    return rng, idx, ex, av


def _grids(idx, ex, av, members):
    nd = idx.shape[0]
    c = T0._ctx(idx, None, ex, av)
    G = np.zeros((len(members), nd, N), np.int8)
    for j, (sid, si) in enumerate(members):
        s = next(x for x in ST.catalog()["strategies"] if x["id"] == sid)
        with np.errstate(all="ignore"):
            e = SG.STRATS[sid](c, ST.settings(s)[si])
        G[j] = CB.event_grid(nd, e["i"], e["t"], e["side"])
    return G, c


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_lookahead_scramble_every_family_signal(seed):
    """All 104 pool strategies on synthetic sessions; every A / B / C-vote rule's entries and D's features at or before a
    random cut must not change when every later minute (and the lake context) is noise."""
    members = RS.pool_members()
    cats = RS.pool_cats()
    rng, idx, ex, av = _synthetic(seed)
    nd = idx.shape[0]
    G0, c0 = _grids(idx, ex, av, members)
    all0 = RS._combined(G0, cats, nd, "pool")
    cv0 = RS._combined(G0, cats, nd, "cvote", 3)
    F0 = RS._slice_features(G0, idx, c0.pC, cats)
    assert len(all0) > 50                                         # the rules do fire on these sessions
    for _ in range(2):
        k, r = int(rng.integers(2, nd)), int(rng.integers(0, N))
        i2, e2, a2 = T0._scrambled(idx, ex, av, k, r, int(rng.integers(0, 10 ** 9)))
        G1, c1 = _grids(i2, e2, a2, members)
        for kind, base, kv in (("pool", all0, 2), ("cvote", cv0, 3)):
            got = RS._combined(G1, cats, nd, kind, kv)
            assert [x for x in base if (x[-3], x[-2]) <= (k, r)] == [x for x in got if (x[-3], x[-2]) <= (k, r)]
        F1 = RS._slice_features(G1, i2, c1.pC, cats)
        for d in range(nd):
            for j, rr in enumerate(CB.D_ROWS):
                if (d, rr) <= (k, r):
                    for s in range(3):
                        assert np.array_equal(F0[s][d, j], F1[s][d, j], equal_nan=True), (d, rr, s)


def test_lookahead_catches_a_leaky_vote():
    """Control: votes that look w minutes AHEAD must be caught by the same check."""
    rng = np.random.default_rng(9)
    g = np.zeros((3, N), np.int8)
    g[1, 200] = 1

    def leaky(grid, w=5):
        return CB.votes(grid[:, ::-1], w)[:, ::-1]

    base = leaky(g)
    g2 = g.copy()
    g2[1, 200] = -1                                   # a change after the cut (day 1, row 199)
    assert not np.array_equal(base[1, :200], leaky(g2)[1, :200])
    assert np.array_equal(CB.votes(g, 5)[1, :200], CB.votes(g2, 5)[1, :200])


# ------------------------------------------------------------------------------------------------ walk-forward selection
def _records(rng, n=40, days=range(1000, 1400)):
    rec, sid_of = {}, {}
    days = np.array(list(days))
    for k in range(n):
        d = np.sort(rng.choice(days, 80))
        rec[f"v{k}"] = (d, rng.normal(10, 300, len(d)))
        sid_of[f"v{k}"] = f"S{k // 2}"
    return rec, sid_of


def test_selection_never_sees_the_test_block():
    rng = np.random.default_rng(5)
    rec, sid_of = _records(rng)
    cut = 1250
    cal = list(range(1000, 1400))
    a = CB.select_top(rec, sid_of, cut, 5)
    e = CB.select_uncorrelated(rec, sid_of, cut, 5, 0.3, cal)
    planted = {}
    for k, (d, x) in rec.items():
        x = x.copy()
        x[d >= cut] = 1e9 if k in ("v0", "v39") else -1e9     # a huge profit / loss on and after the cut
        planted[k] = (d, x)
    assert CB.select_top(planted, sid_of, cut, 5) == a
    assert CB.select_uncorrelated(planted, sid_of, cut, 5, 0.3, cal) == e
    assert len({sid_of[v] for v in a}) == len(a)               # one per strategy


def test_selection_rules():
    rec = {"a": (np.array([1, 2, 3]), np.array([5.0, 5, 5])), "b": (np.array([1, 2, 3]), np.array([1.0, 1, 1])),
           "c": (np.array([1, 2, 3]), np.array([-9.0, 1, 1])), "d": (np.array([1, 2, 3]), np.array([9.0, 9, 9]))}
    sid = {"a": "S1", "b": "S2", "c": "S3", "d": "S1"}
    assert CB.select_top(rec, sid, 10, 3, min_trades=3) == ["d", "b"]       # one per strategy; losers left out
    assert CB.select_top(rec, sid, 3, 3, min_trades=3) == []                # too few training trades
    rec2 = {"x": (np.array([1, 2, 3, 4]), np.array([4.0, 0, 4, 0])), "y": (np.array([1, 2, 3, 4]), np.array([2.0, 0, 2, 0])),
            "z": (np.array([1, 2, 3, 4]), np.array([1.0, 1, 0, 0]))}
    sid2 = {"x": "S1", "y": "S2", "z": "S3"}
    assert CB.select_uncorrelated(rec2, sid2, 10, 3, 0.3, [1, 2, 3, 4], min_trades=2) == ["x", "z"]   # y moves with x


# ------------------------------------------------------------------------------------------------ the walk
def test_walk_tie_goes_to_the_better_rank_and_account_rules_hold():
    df = pd.DataFrame(dict(day=[1, 1, 1, 1, 2, 2, 2], t=[10, 10, 50, 90, 10, 20, 30], uo=[0, 0, 0, 0, 0, 0, 0],
                           ef=[11, 11, 51, 91, 11, 21, 31], xr=[40, 30, 60, 100, 15, 25, 35],
                           net2=[100.0, 50, -10, 7, -1500, -600, 9], rank=[0, 1, 0, 0, 0, 0, 0]))
    tr = RS.walk_frame(df)
    assert tr.net2.tolist() == [100.0, -10, -1500, -600]        # rank 0 first; 2 a day; day 2 stops at the cap
