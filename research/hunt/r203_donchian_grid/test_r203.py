"""Tests for R203 (PREREG.md + Amendment A): R200 parity, a hand-worked bar example, the look-ahead scramble, the SCALED
exit, the taking walk, the holdout guard, the HTF filter and the stability rule.

    python3 -m pytest research/hunt/r203_donchian_grid/test_r203.py -q

Parity tests read ~/.cache/iraalgo (R200's dataset and the lake) and are skipped only where it does not exist.
Plain-English notes, 30 Nov 2026.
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
import r203bars as B  # noqa: E402
import r203run as X  # noqa: E402

R200 = B.R51.OUT
HAVE = (R200 / "r51_dataset.parquet").exists() and (B.R.LAKE_NEW).exists()
INF = 1e18


def _mins(n_days=4, seed=1):
    rng = np.random.default_rng(seed)
    days = [date(2024, 3, 4).toordinal() + k for k in range(n_days)]
    T = n_days * 375
    x = 1000 + np.cumsum(rng.normal(0, 1, T))
    o = np.r_[x[0], x[:-1]]
    h = np.maximum(o, x) + rng.uniform(0, .5, T)
    l = np.minimum(o, x) - rng.uniform(0, .5, T)
    d = np.repeat(days, 375).astype(np.int64)
    m = np.tile(np.arange(375), n_days).astype(np.int64)
    return d, m, o, h, l, x.copy()


# ------------------------------------------------------------------------------------------------ bars and breaks
def test_hand_worked_three_bars():
    """Nine minutes, TF 3: three bars. Bar 2 closes above the previous 2 bars' high (N 2): a call break, entry row 9."""
    d = np.full(9, 739000, np.int64)
    m = np.arange(9)
    o = np.array([10, 11, 12, 11, 10, 11, 12, 13, 14], float)
    h = np.array([11, 12, 12.5, 11.5, 11, 11.5, 13, 14, 15], float)
    lo = np.array([9.5, 10.5, 11, 10, 9, 10.5, 11.5, 12.5, 13.5], float)
    c = np.array([11, 12, 11.5, 10.5, 10.8, 11.2, 12.8, 13.9, 14.6], float)
    D, Bb, O, H, L, C = B.bars_tf(d, m, o, h, lo, c, 3)
    assert list(Bb) == [0, 1, 2]
    assert list(O) == [10, 11, 12] and list(H) == [12.5, 11.5, 15] and list(L) == [9.5, 9, 11.5]
    assert list(C) == [11.5, 11.2, 14.6]
    br = B.breaks((D, Bb, O, H, L, C), 3, 2)
    assert list(br["bar_i"]) == [2] and list(br["s"]) == [1] and list(br["er"]) == [9] and list(br["t"]) == [8]
    # a missing minute: bar 1 keeps its other minutes; a NaN high is ignored in the bar's high
    c2, h2 = c.copy(), h.copy()
    c2[5] = np.nan
    h2[4] = np.nan
    _, _, _, H2, _, C2 = B.bars_tf(d, m, o, h2, lo, c2, 3)
    assert C2[1] == 10.8 and H2[1] == 11.5


def test_tf5_equals_r196_bars5_and_channel_matches_panel():
    B.R._paths()
    import r196rules as RB
    import r72rules as P72
    mins = _mins()
    a, b = RB.bars5(*mins), B.bars_tf(*mins, 5)
    for x, y in zip(a, b):
        assert np.array_equal(x, y, equal_nan=True)
    panel = P72.Panel({"NIFTY": a})
    up, dn = B.flags(b, 20)
    assert np.array_equal(up, panel.f["NIFTY"]["up"]) and np.array_equal(dn, panel.f["NIFTY"]["dn"])


@pytest.mark.parametrize("tf,n", [(1, 10), (3, 15), (5, 20), (15, 10), (30, 10)])
def test_lookahead_scramble(tf, n):
    """Scramble every minute after a break bar's last minute: every break up to it, and the HTF filter at it, unchanged."""
    mins = _mins()
    br = B.breaks(B.bars_tf(*mins, tf), tf, n)
    assert len(br["day"]) > 3
    rng = np.random.default_rng(5)
    for j in rng.choice(len(br["day"]), size=3, replace=False):
        day, t = int(br["day"][j]), int(br["t"][j])
        d, m, o, h, lo, c = mins
        after = (d > day) | ((d == day) & (m > t))
        idx = np.flatnonzero(after)
        perm = rng.permutation(idx)
        o2, h2, l2, c2 = (a.copy() for a in (o, h, lo, c))
        for a, a2 in ((o, o2), (h, h2), (lo, l2), (c, c2)):
            a2[idx] = a[perm] * rng.uniform(0.95, 1.05)
        m2 = (d, m, o2, h2, l2, c2)
        br2 = B.breaks(B.bars_tf(*m2, tf), tf, n)
        k1 = {(a, b, s) for a, b, s in zip(br["day"], br["er"], br["s"]) if (a, b) <= (day, t + 1)}
        k2 = {(a, b, s) for a, b, s in zip(br2["day"], br2["er"], br2["s"]) if (a, b) <= (day, t + 1)}
        assert k1 == k2
        for htf in (15, 30, 60):
            a1 = B.htf_agree(B.bars_tf(*mins, htf), htf, 10, [day], [t + 1], [br["s"][j]])
            a2 = B.htf_agree(B.bars_tf(*m2, htf), htf, 10, [day], [t + 1], [br["s"][j]])
            assert a1[0] == a2[0]


def test_htf_filter_hand_example():
    """HTF 15, N_H 2: at entry row 45 the last closed bar is bar 2 (rows 30 - 44); mid of bars 0 - 1."""
    hb = (np.full(4, 739000, np.int64), np.arange(4), np.zeros(4), np.array([10., 12, 20, 30]), np.array([8., 6, 15, 25]),
          np.array([9., 11, 19, 29]))
    # bars 0-1: high 12, low 6 -> mid 9; bar 2 closes 19 > 9: a call agrees, a put does not
    assert list(B.htf_agree(hb, 15, 2, [739000, 739000], [45, 45], [1, -1])) == [True, False]
    # at entry row 44 bar 2 is not closed: last closed is bar 1, with only 1 bar before it -> unknown -> False
    assert list(B.htf_agree(hb, 15, 2, [739000], [44], [1])) == [False]
    # at row 59 still bar 2; at row 60 bar 3 (mid of bars 1-2 = (20 + 6) / 2 = 13, close 29 > 13)
    assert list(B.htf_agree(hb, 15, 2, [739000, 739000], [59, 60], [-1, -1])) == [False, False]
    assert list(B.htf_agree(hb, 15, 2, [739000], [60], [1])) == [True]


# ------------------------------------------------------------------------------------------------ exits
def _flat_path(px=100.0, vol=1e6):
    P = np.full((5, 375), px)
    P[4] = vol
    return P


def test_scaled_exit_time_stop_and_cap():
    B.R._paths()
    import sim as S29
    P = _flat_path()
    for tf in (1, 3, 5, 10):
        en, ex, xr, why, _ = X.scaled(P, 100, 365, tf, 50.0, 2.0)
        assert why == S29.R_TIME and xr == 101 + 6 * tf          # held 6 x TF minutes, sold at the next open
    en, ex, xr, why, _ = X.scaled(P, 340, 365, 30, 50.0, 1.0)     # 180 minutes from 341: capped at 15:15 (row 360)
    assert xr == 360 and why == S29.R_SQ
    # TF 5 SCALED is OWN with R29's square-off moved from 15:20 to 15:15
    a = X.exit_params("OWN", 5)
    own = S29.simulate(P, 340, 365, *a[:6], int(a[6]), 50.0, 1.0)
    assert own[2] == 365 and X.scaled(P, 340, 365, 5, 50.0, 1.0)[2] == 360
    # the stop and the target still act
    P2 = _flat_path()
    P2[2, 105] = 80.0
    assert X.scaled(P2, 100, 365, 5, 50.0, 1.0)[3] == S29.R_STOP
    P3 = _flat_path()
    P3[1, 105] = 140.0
    assert X.scaled(P3, 100, 365, 5, 50.0, 1.0)[3] == S29.R_TARGET


def test_exit_params():
    assert X.exit_params("OWN", 1)[:7] == (0.15, INF, 0.0, INF, 0.0, 0.30, 30)
    assert X.exit_params("X4", 30)[0] == 0.40 and X.exit_params("X4", 30)[6] == 30
    assert X.exit_params("SCALED", 15)[6] == 90 and X.exit_params("SCALED", 15)[7] == 360


# ------------------------------------------------------------------------------------------------ the walk
def test_walk_one_per_index_two_per_side_failed_fill():
    day = np.array([1, 1, 1, 1, 1, 1, 1, 2])
    er = np.array([10, 12, 20, 30, 40, 50, 60, 10])
    s = np.array([1, -1, 1, 1, -1, 1, -1, 1])
    xr = {0: 15, 1: 17, 2: 25, 3: 35, 4: 45, 5: 55, 6: 65, 7: 20}

    def price(i):
        if i == 3:
            return None                                      # no fill: passed over, not counted
        return (100.0, 101.0, xr[i], 4)

    got = [x[0] for x in X.walk(day, er, s, price)]
    # 0 taken (busy to 15); 1 at 12 <= 15 skipped; 2 taken (2nd call); 3 and 5: 2 calls already; 4 put; 6 put; 7 next day
    assert got == [0, 2, 4, 6, 7]
    # a failed fill is passed over and does not count in the cap: both later calls are taken
    got3 = [x[0] for x in X.walk(np.array([3, 3, 3]), np.array([10, 20, 30]), np.array([1, 1, 1]),
                                 lambda i: None if i == 0 else (1.0, 1.0, 10 * i + 5, 4))]
    assert got3 == [1, 2]
    # the app's one-a-side: the put at 12 is taken while the call is open
    got_side = [x[0] for x in X.walk(day, er, s, price, scope="side")]
    assert got_side[:2] == [0, 1]
    # exit at the entry row: a break at the exit row is passed over (er <= exit row)
    got2 = [x[0] for x in X.walk(np.array([1, 1]), np.array([10, 15]), np.array([1, -1]), lambda i: (1.0, 1.0, 15, 4))]
    assert got2 == [0]


# ------------------------------------------------------------------------------------------------ holdout guard
def test_holdout_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "HOLDOUT_FLAG", tmp_path / "HOLDOUT_READ")
    X.guard(date(2025, 12, 31))
    with pytest.raises(RuntimeError):
        X.guard(date(2026, 1, 1))
    (tmp_path / "HOLDOUT_READ").write_text("2026-11-30T00:00:00Z\n")
    X.guard(date(2026, 11, 13))


def test_main_trades_stop_at_2025():
    fs = sorted(X.TRADES.glob("main_*.parquet"))
    if not fs:
        pytest.skip("main run not built here")
    for f in fs:
        assert pd.read_parquet(f, columns=["day"]).day.max() <= X.MAIN_LAST.toordinal()


# ------------------------------------------------------------------------------------------------ stability and finalists
def test_stability_rule():
    nd = {(tf, n, "OWN"): 1.0 for tf in X.TFS for n in X.NS}
    ok, nb = X.stability(nd, dict(tf=5, n=20, exit="OWN"))
    assert ok and sorted(nb) == sorted([(3, 20, "OWN"), (10, 20, "OWN"), (5, 15, "OWN"), (5, 30, "OWN")])
    ok, nb = X.stability(nd, dict(tf=1, n=10, exit="OWN"))
    assert ok and sorted(nb) == sorted([(3, 10, "OWN"), (1, 15, "OWN")])       # a corner has 2 neighbours
    nd[(5, 15, "OWN")] = -1.0
    assert not X.stability(nd, dict(tf=5, n=20, exit="OWN"))[0]
    nd[(5, 20, "OWN")] = -5.0                                                    # the cell itself is not a neighbour
    assert X.stability(nd, dict(tf=5, n=15, exit="OWN"))[0] is False
    assert X.stability(nd, dict(tf=3, n=10, exit="OWN"))[0] is True
    assert X.stability({}, dict(tf=5, n=20, exit="OWN"))[0] is False             # a neighbour not run does not count


def test_finalist_rule():
    reg = pd.DataFrame(dict(vid=["a", "b", "c", "d", "e"], design_net_2x=[1, 1, 1, -1, 1], confirm_net_2x=[1, 1, 1, 1, 1],
                            pooled_t_2x=[2.5, 3.0, 2.1, 4.0, 2.2], q=[0.05, 0.05, 0.2, 0.01, 0.05],
                            stable=[True, True, True, True, False], pooled_dd_2x=[10, 9, 5, 5, 5]))
    _, f = X.finalist_rule(reg, app_dd=10.0)
    assert list(f.vid) == ["b", "a"]                     # c fails q, d fails design, e fails stability
    _, f = X.finalist_rule(reg, app_dd=9.5)
    assert list(f.vid) == ["b"]                          # a's drawdown is worse than the app cell's


def test_variants_count_and_order():
    v = X.variants()
    assert len(v) == 324 and len({x["vid"] for x in v}) == 324
    assert [x["group"] for x in v[:108]] == ["G1"] * 108
    assert [x["htf"] for x in v[108:]] == [15] * 72 + [30] * 72 + [60] * 72
    assert X.APP_VID in {x["vid"] for x in v}


# ------------------------------------------------------------------------------------------------ parity with R200
@pytest.mark.skipif(not HAVE, reason="R200 dataset / lake not on this machine")
def test_parity_rows_and_nets_nifty():
    """TF 5 / N 20 = R200's raw breaks (NIFTY, every row) and its OWN / X4 nets (a sample of rows to 2025)."""
    D = X.IndexData("NIFTY")
    br = B.breaks(D.bars(5), 5, 20, B.R.FIRST, B.R.LAST)
    mine = {(date.fromordinal(int(d)), int(e), "C" if s > 0 else "P") for d, e, s in zip(br["day"], br["er"], br["s"])}
    b = pd.concat([pd.read_parquet(R200 / f, columns=["und", "day", "er", "side"]) for f in ("r51_base.parquet",
                                                                                          "r51_dropped.parquet")])
    b = b[b.und == "NIFTY"]
    want = {(pd.Timestamp(d).date(), int(e), s) for d, e, s in zip(b.day, b.er, b.side)}
    assert mine == want
    ds = pd.read_parquet(R200 / "r51_dataset.parquet")
    ds["day"] = pd.to_datetime(ds.day).dt.date
    ds = ds[(ds.und == "NIFTY") & (ds.day <= X.MAIN_LAST)].sample(300, random_state=3)
    import sim as S29
    for r in ds.itertuples():
        d = r.day.toordinal()
        for col, k, ex, mult in (("ref_own_2x_itm1", r.strike_itm1, "OWN", 2.0), ("ref_x4_1x", r.strike, "X4", 1.0)):
            P = D.path(d, r.side, float(k)) if np.isfinite(k) else None
            if P is None:
                assert not np.isfinite(getattr(r, col))
                continue
            a = X.exit_params(ex, 5)
            en, exx, *_ = S29.simulate(P, int(r.t), B.R._sq_row(D.op(d), d), *a[:6], int(a[6]), D.lot(d), mult)
            got = X.dated_nets([en], [exx], [D.lot(d)], [d], False)[0]
            assert abs(got - getattr(r, col)) < 1e-6


def test_parity_report_if_built():
    f = HERE / "results" / "parity.json"
    if not f.exists():
        pytest.skip("parity not run here")
    p = json.loads(f.read_text())
    assert p["missing"] == 0 and p["extra"] == 0 and p["found"] == p["nets_rows_to_2025"]
    for v in p["nets"].values():
        assert v["max_abs_diff"] <= 1e-6 and v["nan_mismatch"] == 0
