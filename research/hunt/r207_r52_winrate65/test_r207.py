"""Tests for R207 (PREREG.md, Amendments A and B): the loader's period guard (nothing before 20 Nov 2024 or after 13 Nov
2026, no expiry-day rows, 2026 paths only after R206's holdout step), the walk-forward blocks and their embargo, thresholds
chosen on the training rows only (test labels scrambled: nothing changes), the family-B quantiles read from T1's training
span only, the geometry simulator by hand-worked cases (target, stop, gap, time stop, breakeven move, partial exit), its
match with R206's engine, the look-ahead scramble of the simulator, and the registry where it exists.

Amendment C (1 Dec 2026): a hand-worked trade-through target, the 2-lot entry slippage on 2 x qty, the per-lot split adding
up to partial_net, the threshold floor (10%) and the no-filtering flag, train-only geometry and rule choices unaffected by
scrambling the test block's labels, neighbour inheritance, the paired test against the baseline, and R206 parity with the
new settings off.

    python3 -m pytest research/hunt/r207_r52_winrate65/test_r207.py -q

Plain-English notes, 1 Dec 2026.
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
import r207data as D  # noqa: E402
import r207sim as S  # noqa: E402
import r206sim as S6  # noqa: E402
import r206data as D6  # noqa: E402
import r207search as R  # noqa: E402
from research.validation import robust as RB  # noqa: E402

N = 375


# ------------------------------------------------------------------------------------------------ the loader
def _frame(days, expiry=None):
    n = len(days)
    return pd.DataFrame(dict(row_id=np.arange(n), day=days, und=["NIFTY"] * n, qty=[75] * n,
                             expiry_day=expiry if expiry is not None else [False] * n, x=np.arange(n, dtype=float)))


def test_loader_keeps_the_period_only(tmp_path):
    days = [date(2024, 11, 19), date(2024, 11, 20), date(2025, 6, 2), date(2026, 3, 3), date(2026, 11, 13),
            date(2026, 11, 16), date(2023, 5, 5), date(2025, 7, 7)]
    df = _frame(days, expiry=[False] * 7 + [True])
    p = tmp_path / "d.parquet"
    df.to_parquet(p, index=False)
    got = D.load(p)
    assert sorted(got.row_id) == [1, 2, 3, 4]
    assert all(D.FROM <= d <= D.TO for d in got.day)
    assert not got.expiry_day.any()
    assert list(got.block) == ["", "T1", "T2", "T3"]


def test_loader_keeps_2026_paths_closed_until_r206_holdout_done(tmp_path, monkeypatch):
    df = _frame([date(2025, 6, 2), date(2026, 3, 3)])
    p = tmp_path / "d.parquet"
    df.to_parquet(p, index=False)
    monkeypatch.setattr(D, "holdout_done", lambda: False)
    with pytest.raises(PermissionError):
        D.load(p, with_paths=True)


def test_search_reads_only_through_the_loader():
    src = (HERE / "r207search.py").read_text()
    for bad in ("read_parquet", "r52_paths", "PATHS_HOLDOUT", "np.load("):
        assert bad not in src, bad
    src = (HERE / "r207data.py").read_text()
    assert src.count("K6.PATHS_HOLDOUT") == 1          # opened in one place, behind holdout_done()


# ------------------------------------------------------------------------------------------------ blocks and embargo
def _days(a, b):
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_folds_embargo_and_blocks():
    days = _days(date(2024, 11, 20), date(2026, 11, 13))
    df = _frame(days)
    cal = sorted(set(days))
    for name, tr, te in D.folds(df):
        a, b = dict((x[0], (x[1], x[2])) for x in D.BLOCKS)[name]
        trd = [d for d, k in zip(days, tr) if k]
        ted = [d for d, k in zip(days, te) if k]
        assert min(trd) >= D.FROM and min(ted) >= a and max(ted) <= b
        before = [d for d in cal if d < a]
        assert max(trd) == before[-D.EMBARGO - 1]           # the last 5 trading days before the block left out
        assert not set(trd) & set(ted)


# ------------------------------------------------------------------------------------------------ learned: train only
def _synthetic(n_days=480, seed=0):
    rng = np.random.default_rng(seed)
    days = _days(date(2024, 11, 20), date(2026, 11, 13))[:n_days]
    rows = []
    for d in days:
        for u in ("NIFTY", "BANKNIFTY"):
            rows.append(dict(day=d, und=u, side="C" if rng.random() < 0.5 else "P"))
    df = pd.DataFrame(rows)
    for f in D6.NUMERIC:
        df[f] = rng.normal(size=len(df))
    df["block"] = [D.block_of(d) for d in df.day]
    net = rng.normal(size=len(df)) + 0.8 * df.f_gap_atr.values
    return df, net


def test_threshold_and_scores_do_not_see_test_labels():
    df, net = _synthetic()
    X = R.R6.design(df)
    folds = D.folds(df)
    spec = [("logit", 0.65)]
    a = R.learned_take(df, X, net, np.ones(len(df), bool), spec, folds)
    rng = np.random.default_rng(5)
    # T1's labels feed T2 / T3 training, so scramble block by block: only the block's own test labels change
    for k, (name, tr, te) in enumerate(folds):
        sc = net.copy()
        idx = np.flatnonzero(te)
        sc[idx] = rng.normal(size=len(idx)) * 10
        b = R.learned_take(df, X, sc, np.ones(len(df), bool), spec, [folds[k]])
        assert b["thr"][spec[0]][name] == a["thr"][spec[0]][name]
        assert np.array_equal(b["take"][spec[0]][te], a["take"][spec[0]][te])


def test_choose_threshold_by_hand():
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1, 1, 1] * 4, float)
    s = np.array([0, 1, 2, 3, 4, 5, 6, 7, 8, 9] * 4, float)
    x = R.choose_threshold(s, y, 0.65)
    m = s >= x
    assert y[m].mean() >= 0.65 and m.sum() >= 30
    # the first quantile (10%, 15%, ...) whose rows win >= 65%: 10% -> score >= 0.9 -> 1..9: 24/36 = 66.7%
    assert x == pytest.approx(np.quantile(s, 0.10))
    assert R.choose_threshold(s, np.zeros(40), 0.65) == float("inf")      # never 65%: take nothing
    assert R.choose_threshold(s[:10], y[:10], 0.65) == float("inf")       # fewer than 30 rows: take nothing


def test_family_b_quantiles_from_t1_training_span_only():
    df, _ = _synthetic()
    df["f_index"] = df.und
    a = R.family_b_rules(df)
    span = D.thresholds_span(df)
    d2 = df.copy()
    rng = np.random.default_rng(9)
    for f in D6.NUMERIC:
        d2.loc[~span, f] = rng.normal(size=(~span).sum()) * 100
    assert R.family_b_rules(d2) == a


# ------------------------------------------------------------------------------------------------ simulator by hand
def _path(o, h=None, l=None, c=None, v=1e6):
    C = np.full((5, N), np.nan)
    for r, x in o.items():
        C[0, r] = x
        C[1, r] = (h or {}).get(r, x)
        C[2, r] = (l or {}).get(r, x)
        C[3, r] = (c or {}).get(r, x)
        C[4, r] = v
    return C


def _sim(C, qty=50.0, stop_f=-1.0, tgt_abs=-1.0, be=0.0, be_rs=0.0, tr_arm=-1.0, tr_gap=0.0, tmax=0, thru=0.0, eqm=1.0,
         tk=1.0):
    return S.simulate(C, 5, 355, stop_f, -1.0, -1.0, tgt_abs, S6.NOSTEPS, be, 0.0, 1.0, tr_arm, tr_gap, tmax, 0, 0.0,
                      qty, tk, be_rs, thru, eqm)


def flat(px=100.0, rows=range(0, 375)):
    return {r: px for r in rows}


def test_stop_30pct_by_hand():
    o = flat()
    o[7] = 75.0
    C = _path(o, l={7: 69.0})
    E, re_, rx, ef, xr, why = _sim(C, stop_f=0.30)
    assert (E, ef) == (100.0, 5)
    assert re_ == pytest.approx(100.05 + 0.05)                 # 100 x 1.0005 + 1 tick
    assert (xr, why) == (7, S6.R_STOP)
    assert rx == pytest.approx(round(70.0 * 0.999, 2) - 0.10)  # the level x 0.999 less 2 ticks


def test_gap_below_stop_sells_at_the_open():
    o = flat()
    o[8] = 60.0
    C = _path(o, l={8: 58.0})
    E, re_, rx, ef, xr, why = _sim(C, stop_f=0.30)
    assert (xr, why) == (8, S6.R_STOP)
    assert rx == pytest.approx(round(60.0 * 0.999, 2) - 0.10)


def test_target_fills_at_its_price():
    C = _path(flat(), h={9: 112.0})
    E, re_, rx, ef, xr, why = _sim(C, tgt_abs=110.0)
    assert (rx, xr, why) == (110.0, 9, S6.R_TARGET)
    # the rupee target: the premium whose sale nets +T after charges (and one tick less does not)
    dn, b = S6.dn_of([date(2025, 6, 2)]), np.array([False])
    tp = S6.target_prices(np.array([re_]), np.array([50.0]), 500.0, dn, b)[0]
    assert S6.net([re_], [tp], [50.0], dn, b)[0] >= 500.0 - 1e-6
    assert S6.net([re_], [tp - 0.05], [50.0], dn, b)[0] < 500.0


def test_stop_checked_before_target_in_the_same_minute():
    o = flat()
    C = _path(o, h={7: 120.0}, l={7: 60.0})
    E, re_, rx, ef, xr, why = _sim(C, stop_f=0.30, tgt_abs=110.0)
    assert (xr, why) == (7, S6.R_STOP)


def test_time_stop_sells_at_the_close_of_the_nth_minute():
    C = _path(flat(), c={9: 104.0})
    E, re_, rx, ef, xr, why = _sim(C, tmax=5)
    assert (xr, why) == (9, S6.R_TIME)                          # fill minute 5 counted: 5, 6, 7, 8, 9
    assert rx == pytest.approx(round(104.0 * 0.9995, 2) - 0.05)


def test_breakeven_move_from_the_next_minute():
    # qty 50: real fill 100.10; a high of 105.2 is worth (105.2 - 100.10) x 50 = 255 >= 250
    be = 100.10 + 0.40
    o = flat()
    o[7] = 101.0                                                # opens above the level, trades through it
    C = _path(o, h={6: 105.2}, l={6: 99.0, 7: 99.5})
    E, re_, rx, ef, xr, why = _sim(C, be=be, be_rs=250.0)
    assert (xr, why) == (7, S6.R_LOCK)                          # minute 6's own low does not trigger it
    assert rx == pytest.approx(round(be * 0.999, 2) - 0.10)
    E, re_, rx, ef, xr, why = _sim(C, be=be, be_rs=300.0)       # 255 < 300: no move, held to 15:10
    assert why == S6.R_SQ


def test_partial_exit_by_hand():
    o = flat()
    for r in range(7, 12):
        o[r] = 100.0 + 6.0 * (r - 6)            # 106 .. 130
    for r in range(12, 375):
        o[r] = 118.0                             # opens above the 117 lock, then trades through it
    C = _path(o, h={7: 111.0, 11: 130.0}, l={12: 116.0})
    qty = 50.0
    leg1 = _sim(C, qty, tgt_abs=110.0)
    leg2 = _sim(C, qty, tr_arm=0.10, tr_gap=0.10)
    assert (leg1[2], leg1[5]) == (110.0, S6.R_TARGET)
    assert leg2[5] == S6.R_LOCK and leg2[4] == 12
    assert leg2[2] == pytest.approx(round(117.0 * 0.999, 2) - 0.10)   # 130 x 0.9 = 117
    dn, b = S6.dn_of([date(2025, 6, 2)]), np.array([False])
    got = S.partial_net([leg1[1]], [leg1[2]], [leg2[2]], [qty], dn, b)[0]
    C_ = S6.costs()
    e = leg1[1]
    ch = (C_.charge(True, np.array([e]), np.array([2 * qty]), dn, False) + C_.charge(False, np.array([110.0]), np.array([qty]), dn, False)
          + C_.charge(False, np.array([leg2[2]]), np.array([qty]), dn, False))[0]
    assert got == pytest.approx((110.0 - e) * qty + (leg2[2] - e) * qty - ch)


def test_matches_r206_engine_with_new_knobs_off():
    rng = np.random.default_rng(0)
    for t in range(200):
        C = np.full((5, N), np.nan)
        p = 50 * np.exp(np.cumsum(rng.normal(0, 0.02, N)))
        C[0] = p
        C[3] = p * np.exp(rng.normal(0, 0.01, N))
        C[1] = np.maximum(C[0], C[3]) * 1.01
        C[2] = np.minimum(C[0], C[3]) * 0.99
        C[4] = rng.integers(0, 5000, N)
        if t % 3 == 0:
            C[:, rng.integers(5, N, 30)] = np.nan
        a = (C, 5, 355, 0.3, -1.0, -1.0, 60.0 if t % 2 else -1.0, S6.L25, 50.5, 500.0 if t % 4 == 0 else 0.0, 250.0,
             0.2 if t % 5 == 0 else -1.0, 0.1, 60 if t % 3 else 0, 5 if t % 2 else 0, 0.05, 75.0, 2.0)
        assert np.allclose(np.array(S6.simulate(*a), float), np.array(S.simulate(*a, 0.0, 0.0, 1.0), float), equal_nan=True)


def test_simulator_reads_nothing_after_its_exit():
    rng = np.random.default_rng(1)
    for t in range(30):
        C = np.full((5, N), np.nan)
        p = 50 * np.exp(np.cumsum(rng.normal(0, 0.02, N)))
        C[0], C[3] = p, p
        C[1], C[2], C[4] = p * 1.01, p * 0.99, 1e6
        r = _sim(C, stop_f=0.2, tgt_abs=60.0, be=50.3, be_rs=100.0, tr_arm=0.1, tr_gap=0.1, tmax=60)
        xr = int(r[4])
        # R29's square-off reads the 15:10 open (row 355); every minute after the exit row is noise
        ok = RB.scramble_guard(lambda d, t_: tuple(np.round(_sim(d.T.copy(), stop_f=0.2, tgt_abs=60.0, be=50.3, be_rs=100.0,
                                                                     tr_arm=0.1, tr_gap=0.1, tmax=60), 9)),
                               C.T.copy(), xr)
        assert ok


def test_baseline_spec_is_r206s():
    g = S.baseline(1)
    e = S6.exit_spec()
    for k in ("stop_f", "steps", "rs_arm", "tr_arm", "tmax", "np_m", "np_g"):
        assert g[k] == e[k]
    assert g["tgt_rs"] == e["tgt_rs"] and g["be_rs"] == 0.0


# ------------------------------------------------------------------------------------------------ data and registry, where built
HAVE = D.PATHS.exists() and D.K6.DATASET.exists()


@pytest.mark.skipif(not HAVE, reason="R207 paths not built")
def test_rebuilt_1itm_paths_equal_r206s():
    df, P = D.load(with_paths=True)
    z = np.load(D.PATHS)
    idx = {int(r): i for i, r in enumerate(z["row_id"])}
    assert np.array_equal(z["P1r"][[idx[int(r)] for r in df.row_id]], P[1], equal_nan=True)
    assert all(D.FROM <= d <= D.TO for d in df.day) and not df.expiry_day.any()


@pytest.mark.skipif(not HAVE, reason="R207 paths not built")
def test_baseline_reproduces_r206_reference_nets():
    df, P = D.load(with_paths=True)
    P1 = np.ascontiguousarray(P[1], dtype=np.float64)
    for tk, tag in ((2.0, "2x"), (1.0, "1x")):
        n = S.price(P1, df.qty.values, df.day.values, df.bse.values, S.baseline(1), tk)["net"]
        assert np.allclose(n, df[f"ref_app_{tag}"].values, atol=1e-6, equal_nan=True)


@pytest.mark.skipif(not R.REGISTRY.exists(), reason="registry not written yet")
def test_registry_consistent():
    reg = pd.read_csv(R.REGISTRY)
    assert reg.id.is_unique
    assert set(reg.family) <= {"A", "B", "C", "D"}
    assert (reg.q >= reg.p - 1e-12).all()
    for _, r in reg.iterrows():
        g = all(r[f"{b}_trades"] > 0 and r[f"{b}_win"] >= 0.65 - 1e-12 and r[f"{b}_net"] > 0 for b in D.BLOCK_NAMES)
        assert bool(r.goal) == g, r.id
        for b in D.BLOCK_NAMES:                     # the goal reads the lower of the lots' own win rates (Amendment C)
            if r[f"{b}_trades"] > 0:
                lw = [r[f"{b}_win_l1"]] + ([r[f"{b}_win_l2"]] if pd.notna(r[f"{b}_win_l2"]) else [])
                assert abs(r[f"{b}_win"] - min(lw)) < 1e-4, r.id
        if r.family != "A":
            assert isinstance(r.choices, str) and r.choices, r.id
    assert not (reg.finalist_ok & (reg.no_filtering | ~reg.neighbours_ok)).any()
    fin = json.loads(R.FINALISTS.read_text()) if R.FINALISTS.exists() else {"finalists": []}
    assert len(fin["finalists"]) <= 3
    assert all(c["reproduces_T3"] for c in fin.get("checks", []))


# ------------------------------------------------------------------------------------------------ Amendment C
def test_target_fills_only_when_traded_through_by_hand():
    # target 120: a touch (high 120.00) or 120.04 does not fill; 120.05 does, at 120 x 0.9995 = 119.94 less 1 tick
    C = _path(flat(), h={8: 120.0, 9: 120.04, 10: 120.05})
    E, re_, rx, ef, xr, why = _sim(C, tgt_abs=120.0, thru=1.0)
    assert (xr, why) == (10, S6.R_TARGET)
    assert rx == pytest.approx(119.94 - 0.05)
    E, re_, rx, ef, xr, why = _sim(C, tgt_abs=120.0, thru=1.0, tk=2.0)          # 2x: two half-spread ticks
    assert rx == pytest.approx(119.94 - 0.10)
    E, re_, rx, ef, xr, why = _sim(C, tgt_abs=120.0, thru=0.0)                  # R206: a touch fills at the target
    assert (rx, xr) == (120.0, 8)
    # thin volume (under 20 lots over the 5 minutes before): 4 ticks, read up to the minute before the fill
    C = _path(flat(), h={10: 121.0}, v=0.0)
    E, re_, rx, ef, xr, why = _sim(C, tgt_abs=120.0, thru=1.0)
    assert rx == pytest.approx(119.94 - 4 * 0.05)


def test_price_amend_c_target_and_r206_parity():
    rng = np.random.default_rng(4)
    P = np.full((6, 5, N), np.nan)
    for i in range(6):
        p = 80 * np.exp(np.cumsum(rng.normal(0, 0.01, N)))
        P[i, 0], P[i, 3] = p, p
        P[i, 1], P[i, 2], P[i, 4] = p * 1.02, p * 0.98, 3000.0
    days = np.array([date(2025, 6, 2)] * 6)
    qty, bse = np.full(6, 75.0), np.zeros(6, bool)
    g = S.geo(tgt_rs=500.0, stop_f=0.3, tmax=60)
    old = S.price(P, qty, days, bse, g, 2.0, amend_c=False)
    ref = S6.price(P, qty, days, bse, S6.exit_spec(stop_f=0.3, tgt_rs=500.0, steps="NONE", np_m=0, np_g=0.0, tmax=60), 2.0)
    assert np.allclose(old["net"], ref["net"], equal_nan=True)                  # settings off: R206 exactly
    new = S.price(P, qty, days, bse, g, 2.0)
    hit = old["why"] == S6.R_TARGET
    assert hit.any()
    assert (new["net"][hit] < old["net"][hit] + 1e-9).all()                     # a target never pays more than before
    b = S.baseline(1)                                                           # no target: the baseline is unchanged
    assert np.array_equal(S.price(P, qty, days, bse, b, 2.0)["net"], S.price(P, qty, days, bse, b, 2.0, amend_c=False)["net"],
                          equal_nan=True)


def test_two_lot_entry_slippage_reads_two_lots():
    # qty 50; volume 210 a minute -> 5 minutes before the fill = 1,050 = 21 lots of 50 (1 tick) but 10.5 orders of 100 (2)
    C = _path(flat(), v=210.0)
    one = _sim(C, qty=50.0, eqm=1.0)
    two = _sim(C, qty=50.0, eqm=2.0)
    assert one[1] == pytest.approx(100.05 + 0.05)
    assert two[1] == pytest.approx(100.05 + 0.10)
    P = C[None].copy()
    d, q, b = np.array([date(2025, 6, 2)]), np.array([50.0]), np.array([False])
    g2 = S.geo(tgt_rs=500.0, tmax=30, partial=dict(tr_arm=0.1, tr_gap=0.1))
    assert S.price(P, q, d, b, g2, 1.0)["real_e"][0] == pytest.approx(100.15)
    assert S.price(P, q, d, b, g2, 1.0, amend_c=False)["real_e"][0] == pytest.approx(100.10)
    g1 = S.geo(tgt_rs=500.0, tmax=30)                                           # 1-lot rows unchanged
    assert S.price(P, q, d, b, g1, 1.0)["real_e"][0] == pytest.approx(100.10)


def test_lot_split_adds_up_to_partial_net():
    rng = np.random.default_rng(3)
    n = 50
    e = rng.uniform(50, 300, n)
    x1, x2 = e * rng.uniform(0.6, 1.5, n), e * rng.uniform(0.6, 1.5, n)
    x2[3] = np.nan
    qty = rng.choice([25.0, 65.0, 75.0], n)
    bse = rng.random(n) < 0.3
    dn = S6.dn_of([date(2025, 6, 2)] * n)
    a, b = S.lot_nets(e, x1, x2, qty, dn, bse)
    tot = S.partial_net(e, x1, x2, qty, dn, bse)
    assert np.allclose(a + b, tot, equal_nan=True) and np.isnan(a[3]) and np.isnan(b[3])
    # by hand: the buy's charges on 2q shared equally, each sale's on its own lot
    C_ = S6.costs()
    k = 0
    buy = C_.charge(True, e[[k]], 2 * qty[[k]], dn[[k]], bool(bse[k]))[0]
    s1 = C_.charge(False, x1[[k]], qty[[k]], dn[[k]], bool(bse[k]))[0]
    assert a[k] == pytest.approx((x1[k] - e[k]) * qty[k] - buy / 2 - s1)


def test_threshold_floor_is_the_10pct_quantile():
    s = np.arange(100, dtype=float)
    x = R.choose_threshold(s, np.ones(100), 0.65)                               # every row wins: still filters
    assert x == pytest.approx(np.quantile(s, 0.10)) and (s >= x).mean() <= 0.90 + 1e-9
    assert R.Q_FLOOR == 0.10 and R.NO_FILTER == 0.95


def _nets(n2, lots=1, l2=None):
    n2 = np.asarray(n2, float)
    return dict(n2=n2, n1=n2, l1=n2 if lots == 1 else n2 / 2, l2=np.full(len(n2), np.nan) if l2 is None else l2,
                lots=np.full(len(n2), lots, int))


def test_rule_and_geometry_choices_use_training_rows_only():
    df, net = _synthetic()
    df["f_index"] = df.und
    folds = D.folds(df)
    rules = R.family_b_rules(df)
    rmask = {rn: R.rule_mask(df, r) for rn, r in rules}
    names = [rn for rn, _ in rules]
    rng = np.random.default_rng(11)
    for b, tr, te in folds:
        a = R.choose_rules(_nets(net), tr, names, rmask)
        sc = net.copy()
        sc[te] = rng.normal(size=te.sum()) * 50                                 # the test block's labels scrambled
        assert R.choose_rules(_nets(sc), tr, names, rmask) == a
        assert len(a["best8"]) == 8 and a["single"] == a["best8"][:1] and set(a["pair"]) <= set(a["best8"])

    class FakeBook:
        def __init__(self, nets):
            self.n = nets

        def nets(self, g):
            return self.n[g["id"]]
    VA = [(f"g{k}", "A1", "", None, "", dict(id=f"g{k}")) for k in range(6)] + [(R.BASE_ID, "A5", "", None, "", dict(id="base"))]
    base_nets = {f"g{k}": _nets(net + rng.normal(size=len(net)) * 0.3) for k in range(6)}
    base_nets["base"] = _nets(net)
    a = R.choose_geometries(VA, FakeBook(base_nets), folds)
    for b, tr, te in folds:
        sc = {k: _nets(np.where(te, rng.normal(size=len(net)) * 99, v["n2"])) for k, v in base_nets.items()}
        assert R.choose_geometries(VA, FakeBook(sc), folds)[b] == a[b]
        assert a[b]["BASE"] == R.BASE_ID and len({a[b][s] for s in ("G1", "G2", "G3")}) == 3


def test_neighbours_inherited_and_no_filtering_never_a_finalist():
    rows = []
    for i in range(3):          # a 3-cell grid: the middle cell's right neighbour misses the goal
        rows.append(dict(id=f"A1_x{i}", family="A", grid="A1_x", cell=json.dumps([i]), goal=i != 2, choices=None))
    rows.append(dict(id="A5_BASE_1ITM", family="A", grid="", cell="", goal=False, choices=None))
    ch = lambda *g: json.dumps({b: dict(geo=x) for b, x in zip(D.BLOCK_NAMES, g)})
    rows += [dict(id="B_ok", family="B", grid="", cell="", goal=True, choices=ch("A1_x0", "A1_x0", "A5_BASE_1ITM")),
             dict(id="B_bad", family="B", grid="", cell="", goal=True, choices=ch("A1_x0", "A1_x1", "A1_x0")),
             dict(id="C_nf", family="C", grid="", cell="", goal=True, choices=ch("A1_x0", "A1_x0", "A1_x0"),
                  no_filtering=True)]
    Rr = pd.DataFrame(rows)
    Rr["q"], Rr["max_dd"], Rr["base_dd"] = 0.01, 1.0, 2.0
    out = R.flag_rows(Rr).set_index("id")
    assert out.loc["A1_x0", "neighbours_ok"] and not out.loc["A1_x1", "neighbours_ok"]
    assert out.loc["B_ok", "neighbours_ok"] and out.loc["B_ok", "finalist_ok"]
    assert not out.loc["B_bad", "neighbours_ok"] and not out.loc["B_bad", "finalist_ok"]      # T2's cell fails
    assert out.loc["C_nf", "neighbours_ok"] and not out.loc["C_nf", "finalist_ok"]


def test_paired_test_against_the_baseline_at_the_same_lots():
    df, net = _synthetic()
    df = df[df.block != ""].reset_index(drop=True)
    base = {1: net[:len(df)].copy(), 2: 2 * net[:len(df)]}
    every = np.ones(len(df), bool)
    s = R.summarize(df, _nets(base[1]), every, base)
    assert s["p"] == 1.0 and s["t_vs_base"] == 0.0                              # the baseline itself: no edge over itself
    s = R.summarize(df, _nets(base[1] + 0.5), every, base)
    assert s["p"] < 0.001 and s["net_per_lot"] == s["net"]
    two = _nets(base[2] + 1.0, lots=2, l2=(base[2] + 1.0) / 2)                 # compared with the baseline at 2 lots
    s2 = R.summarize(df, two, every, base)
    assert s2["p"] < 0.001 and s2["net_per_lot"] == pytest.approx(s2["net"] / 2, abs=1)
    assert s2["base_dd"] == round(RB.max_drawdown(RB.day_pnl(base[2], df.day.values)))
