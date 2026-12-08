"""R217 tests: the loss-exit overlay against a minute-by-minute reference simulator (R52 at 2x and 1x, R72 at 2 lots and
Liquidity at 1x on R214's rows), the trigger's edge cases (gaps, a run broken, the baseline exit first, empty), the sale
rule, the net-zero premium, the look-ahead guard (with a leaky negative control) and the parity of the results.

    OMP_NUM_THREADS=1 python3 -m pytest research/hunt/r217_loss_3min_exit/test_r217.py -q

Needs ~/.cache/iraalgo (r214, r217); skipped without it. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (HERE, HUNT / "r214_delta_strike", ROOT, HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r217exit as X  # noqa: E402
from research.validation import robust as RB  # noqa: E402

C = Path("~/.cache/iraalgo").expanduser()
HAVE = (C / "r217/r52_slip2.npz").exists() and (C / "r214/chain_R72.npz").exists()
need = pytest.mark.skipif(not HAVE, reason="no ~/.cache/iraalgo data")
COST = {"s2": ((1.001, 0.999, 0.998), 2.0), "1x": ((1.0005, 0.9995, 0.999), 1.0)}


# ------------------------------------------------------------------------------------------------ the trigger, pure
def path(closes, opens=None):
    n = 40
    C_ = np.full((5, n), np.nan)
    c = np.array(closes + [np.nan] * (n - len(closes)), float)
    C_[3] = c
    C_[0] = c if opens is None else np.array(opens + [np.nan] * (n - len(opens)), float)
    C_[1], C_[2], C_[4] = C_[3], C_[3], np.where(np.isfinite(c), 1000.0, np.nan)
    return C_


def test_trigger_three_in_a_row():
    c = np.array([99, 99, 99, 101, 101], float)
    assert X.trigger_minute(c, 0, 5, 100.0, 100.0, 3) == 2
    assert X.trigger_minute(c, 0, 5, 100.0, 100.0, 4) == -1


def test_run_broken_resets():
    c = np.array([99, 99, 100, 99, 99, 99], float)          # 100 is not below 100: the run restarts
    assert X.trigger_minute(c, 0, 6, 100.0, 100.0, 3) == 5


def test_gap_carries_last_close():
    c = np.array([99, np.nan, np.nan, 101], float)          # no trade for two minutes: the 99 is still the price
    assert X.trigger_minute(c, 0, 4, 100.0, 100.0, 3) == 2
    c2 = np.array([np.nan, np.nan, np.nan], float)           # never traded after the fill: the raw fill (99) is carried
    assert X.trigger_minute(c2, 0, 3, 99.0, 100.0, 3) == 2


def test_baseline_exit_first_and_empty():
    c = np.array([99, 99, 99], float)
    assert X.trigger_minute(c, 0, 2, 100.0, 100.0, 3) == -1     # the stop / time stop at row 2 comes first (t < xr)
    assert X.trigger_minute(c, 0, 3, 100.0, 100.0, 3) == 2
    assert X.trigger_minute(np.array([], float), 0, 0, 100.0, 100.0, 3) == -1


def test_sale_next_open_and_missing_open():
    P = path([99, 98, 97, 96], opens=[100, 98.5, 97.5, np.nan])
    s = X.sale_at(P, 0, 2, 10.0, 0.999, 2.0)
    assert s == pytest.approx(np.round(97.5 * 0.999 * 100) / 100 - 2.0 * 1 * 0.05)   # 1000 / 10 = 100 lots: 1 tick
    s3 = X.sale_at(P, 0, 3, 10.0, 0.999, 2.0)                        # missing open: the last close before it (97)
    assert s3 == pytest.approx(np.round(97 * 0.999 * 100) / 100 - 2.0 * 0.05)


def test_scramble_guard_and_leaky_control():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(size=60))
    t = X.trigger_minute(c, 0, 60, 100.0, 100.5, 3)
    if t < 0:
        c[:3] = 90.0
        t = X.trigger_minute(c, 0, 60, 100.0, 100.5, 3)
    assert RB.scramble_guard(lambda d, _t: X.trigger_minute(d, 0, 60, 100.0, 100.5, 3), c, t)

    def leaky(d, _t):                                          # peeks at the minute after the decision
        return (X.trigger_minute(d, 0, 60, 100.0, 100.5, 3), round(float(d[_t + 1]), 6))
    assert not RB.scramble_guard(leaky, c, t)


# ------------------------------------------------------------------------------------------------ against the reference
@need
def test_net_zero_premium():
    import r206sim as S6
    e = np.array([100.0, 250.0])
    q = np.array([75.0, 30.0])
    dn = np.array([20300, 20300])
    b = np.array([False, False])
    x = X.net_zero_premium(e, q, dn, b)
    assert np.allclose(S6.net(e, x, q, dn, b), 0.0, atol=0.01)
    assert (x > e).all()


def _r52():
    import r207data as D
    df, P = D.load(with_paths=True)
    import r206sim as S6
    return df, np.ascontiguousarray(P[1], dtype=np.float64), S6


@need
@pytest.mark.parametrize("cost,fname", [("s2", "slip2"), ("1x", "std")])
def test_r52_overlay_equals_reference(cost, fname):
    df, P, S6 = _r52()
    z = np.load(C / f"r217/r52_{fname}.npz")
    (fb, fs, fst), tk = COST[cost]
    qty, dn, bse = df.qty.values.astype(float), S6.dn_of(df.day.values), df.bse.values.astype(bool)
    rows = np.arange(0, len(df), 3)
    for n_min in (0, 3, 10):
        ov = X.overlay(P, z["ef"], z["xr"], z["real_e"], z["net"], qty, dn, bse, cost, f"L{n_min}") if n_min else None
        for i in rows:
            re_, rx, ef, xr, why = X.reference_sim(P[i], 5, 355, 0.30, 1000.0, 500.0, 90, qty[i], tk, fb, fs, fst, n_min=n_min)
            assert re_ == pytest.approx(z["real_e"][i])
            if n_min == 0:
                assert (ef, xr) == (z["ef"][i], z["xr"][i]) and rx == pytest.approx(z["real_x"][i]), i
            else:
                assert xr == ov["xr"][i], (i, n_min)
                net = S6.net(np.array([re_]), np.array([rx]), qty[i:i + 1], dn[i:i + 1], bse[i:i + 1])[0]
                assert net == pytest.approx(ov["net"][i], abs=1e-6), (i, n_min)
                assert (why == "loss") == bool(ov["cut"][i])


@need
@pytest.mark.parametrize("u,key,k,rs,tmax", [("R72", "L1590", 2, (1500.0, 1000.0), 90), ("LIQ", "K75", 1, (750.0, 250.0), 30)])
def test_r214_rows_overlay_equals_reference(u, key, k, rs, tmax):
    import r214study as S14
    import r214data as D14
    import r206sim as S6
    U = S14.Uni(u)
    pos0, _ = U.picks("S0", key)
    d = D14.load(u)
    rows = np.arange(0, U.n, 11)
    P = np.ascontiguousarray(d["P"][rows, pos0[rows]].astype(np.float64))
    (fb, fs, fst), tk = COST["1x"]
    g = lambda f: U.get(key, "1x", k, f, pos0)[rows]  # noqa: E731
    q = U.qty[rows] * k
    bse = np.isin(U.und[rows], D14.BSE)
    ov = X.overlay(P, g("ef"), g("xr"), g("real_e"), g("net"), q, U.dn[rows], bse, "1x", "L3")
    checked = 0
    for j in range(len(rows)):
        if not np.isfinite(g("net")[j]):
            continue
        e, sq = int(U.er[rows[j]]), int(d["sq"][rows[j]])
        for n_min in (0, 3):
            re_, rx, ef, xr, why = X.reference_sim(P[j], e, sq, -1.0, rs[0] * k, rs[1] * k, tmax, q[j], tk, fb, fs, fst,
                                                   n_min=n_min)
            net = S6.net(np.array([re_]), np.array([rx]), q[j:j + 1], U.dn[rows][j:j + 1], bse[j:j + 1])[0]
            if n_min == 0:
                assert (ef, xr) == (g("ef")[j], g("xr")[j]) and net == pytest.approx(g("net")[j], abs=1e-6), j
            else:
                assert xr == ov["xr"][j] and net == pytest.approx(ov["net"][j], abs=1e-6), j
        checked += 1
    assert checked > 50


# ------------------------------------------------------------------------------------------------ the written results
@need
def test_results_parity_and_counts():
    f = HERE / "results/results.json"
    if not f.exists():
        pytest.skip("run first")
    d = json.loads(f.read_text())
    r = d["results"]
    for sid, (n, net) in d["parity"]["r215_none"].items():
        assert (r[sid]["baseline"]["T1T3"]["2x"]["trades"], r[sid]["baseline"]["T1T3"]["2x"]["net"]) == (n, net)
    assert d["parity"]["r52_r207"] == {"trades": 859, "net": 236984}
    assert d["bh_rows"] == 20
    for sid in r:
        for v in X.VARIANTS:
            x = r[sid][v]
            assert x["cut_detail"]["cut"] == x["cut_detail"]["cut_were_winners"] + x["cut_detail"]["cut_were_losers"]
            assert 0.0 <= x["q_bh"] <= 1.0
        assert r[sid]["lookahead_L3"]["changed"] == 0
