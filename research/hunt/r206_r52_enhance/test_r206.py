"""Tests for R206 (PREREG.md, Amendment A): the 2026 guard of the loader, the signal and levels against the app's OovArm
cases, the look-ahead scramble on every feature, labels that read only the minutes from the fill on, the simulator's exit
order (stop first, locks from the next minute, the no-progress exit, the rupee levels) and its match with R64's engine, and
the built data's parity and registry where they exist.

    python3 -m pytest research/hunt/r206_r52_enhance/test_r206.py -q

The data tests read ~/.cache/iraalgo/r206 and are skipped only where it does not exist. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r206cfg as K  # noqa: E402
import r206data as D  # noqa: E402
import r206sim as S  # noqa: E402
from research.validation import robust as RB  # noqa: E402

NAN = float("nan")
HAVE_DATA = K.DATASET.exists() and K.PATHS.exists()


def session(px, rows=range(375)):
    a = np.full((4, 375), np.nan)
    for r in rows:
        p = px(r)
        a[:, r] = (p, p + 1, p - 1, p)
    return a


def same(a, b) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    a, b = float(a), float(b)
    return (math.isnan(a) and math.isnan(b)) or a == b


# ------------------------------------------------------------------------------------------------ the 2026 guard
def test_loader_drops_2026(tmp_path):
    df = pd.DataFrame(dict(row_id=[1, 2, 3, 4], day=[date(2025, 12, 31), date(2026, 1, 1), date(2024, 5, 2), date(2026, 11, 13)],
                           x=[1.0, 2.0, 3.0, 4.0]))
    p = tmp_path / "d.parquet"
    df.to_parquet(p, index=False)
    got = K.load(p)
    assert list(got.row_id) == [1, 3]
    assert all(d < date(2026, 1, 1) for d in got.day)
    assert list(K.drop_holdout(df).row_id) == [1, 3]


def test_search_reads_only_through_the_loader():
    src = (HERE / "r206search.py").read_text()
    assert "read_parquet(K.DATASET" not in src and "PATHS_HOLDOUT" not in src
    assert "K.load(" in src


@pytest.mark.skipif(not HAVE_DATA, reason="no built dataset")
def test_real_loader_has_no_2026_and_paths_split():
    df, P = K.load(with_paths=True)
    assert len(df) and max(df.day) < date(2026, 1, 1)
    assert P.shape == (len(df), 5, 375)
    z = np.load(K.PATHS)
    ids = set(int(x) for x in z["row_id"])
    full = pd.read_parquet(K.DATASET, columns=["row_id", "day"])
    full["day"] = pd.to_datetime(full.day).dt.date
    assert ids == set(full.row_id[full.day < date(2026, 1, 1)])


# ------------------------------------------------------------------------------------------------ the app's cases (OovArmTest)
def test_signal_edges_as_the_app():
    lev = (25_000.0, 25_100.0, 24_900.0)
    assert D.signal(session(lambda r: 25_150.0, range(5)), lev) == 1
    assert D.signal(session(lambda r: 25_050.0 if r == 4 else 25_150.0, range(5)), lev) == 0
    assert D.signal(session(lambda r: 24_800.0, range(5)), lev) == -1
    assert D.signal(session(lambda r: 25_000.0, range(5)), lev) == 0
    assert D.signal(session(lambda r: 25_150.0, range(5)), (NAN, NAN, NAN)) == 0
    assert D.signal(session(lambda r: 25_150.0, range(5, 10)), lev) == 0
    assert D.signal(session(lambda r: 25_150.0, []), lev) == 0


def test_levels_need_200_minutes_and_flat_day():
    assert all(math.isnan(x) for x in D.levels(session(lambda r: 25_000.0, range(199))))
    assert all(np.isfinite(D.levels(session(lambda r: 25_000.0 + r, range(200)))))
    poc, vah, val = D.levels(session(lambda r: 25_000.0))
    assert val < 25_000.0 < vah and val <= poc <= vah


def test_strike_as_the_app():
    assert D.itm_strike(25_150.0, "NIFTY", 1) == 25_100.0
    assert D.itm_strike(25_150.0, "NIFTY", -1) == 25_200.0
    assert D.itm_strike(25_124.9, "NIFTY", 1) == 25_050.0
    assert D.itm_strike(51_049.0, "MIDCPNIFTY", 1) == 51_025.0
    assert D.spot_0919(session(lambda r: 100.0 + r, range(10))) == 104.0


# ------------------------------------------------------------------------------------------------ look-ahead
def _today(seed=0):
    rng = np.random.default_rng(seed)
    c = 25_000 + np.cumsum(rng.normal(0, 5, 375))
    a = np.stack([c - 1, c + 3, c - 3, c])
    return a


def _feat(today, vix, iv, ac, ap, P1):
    return D.row_features(today, (24_900.0, 25_050.0, 24_850.0, 25_000.0), 120.0, (24_950.0, 24_990.0, 24_900.0), 1,
                          vix, 14.0, iv, ac, ap, P1, 75, 3, 0, 2.0, 0.0, date(2025, 3, 4))


def test_every_feature_unchanged_when_minutes_after_0920_are_scrambled():
    today = _today()
    rng = np.random.default_rng(7)
    vix = 14 + rng.normal(0, 0.2, 375)
    iv = 13 + rng.normal(0, 0.3, 375)
    ac, ap, P1 = (np.abs(rng.normal(100, 10, (5, 375))) for _ in range(3))
    base = _feat(today, vix, iv, ac, ap, P1)
    for k in range(5):
        r = np.random.default_rng(100 + k)

        def scr(a, axis_rows=1):
            b = np.array(a, float, copy=True)
            b[..., 5:] = r.normal(0, 1e4, b[..., 5:].shape)
            return b
        got = _feat(scr(today), scr(vix), scr(iv), scr(ac), scr(ap), scr(P1))
        assert set(got) == set(base)
        for name in base:
            assert same(got[name], base[name]), name
    # and a change at or before 09:19 does move them (the test can fail)
    t2 = today.copy()
    t2[3, 4] += 50
    assert not same(_feat(t2, vix, iv, ac, ap, P1)["f_f5_ret"], base["f_f5_ret"])


def test_signal_scramble_guard():
    today = _today(3)
    lev = (24_990.0, 24_995.0, 24_900.0)

    def fn(data, t):
        return D.signal(data.T, lev)
    assert RB.scramble_guard(fn, today.T, 4)


@pytest.mark.skipif(not HAVE_DATA, reason="no built dataset")
def test_scramble_on_real_rows():
    """Re-derive the signal and the index-only features of real rows with every index minute after 09:19 scrambled."""
    df = K.load()
    sub = df[df.und == "NIFTY"].head(25)
    arr, days = D.index_days("NIFTY")
    pos = {d: k for k, d in enumerate(days)}
    rng = np.random.default_rng(11)
    for r in sub.itertuples():
        d = r.day.toordinal()
        lev = (r.poc, r.vah, r.val)
        a = arr[d].copy()
        a[:, 5:] = rng.normal(25_000, 3_000, a[:, 5:].shape)
        assert D.signal(a, lev) == r.s
        prev = D.prev_ohlc(arr[days[pos[d] - 1]])
        f = D.row_features(a, prev, 1.0, lev, r.s, None, NAN, None, None, None, None, 1,
                           0, 0, NAN, NAN, r.day)
        g = D.row_features(arr[d], prev, 1.0, lev, r.s, None, NAN, None, None, None, None, 1, 0, 0, NAN, NAN, r.day)
        for k in f:
            assert same(f[k], g[k]), k


# ------------------------------------------------------------------------------------------------ labels after the fill
def _path(seed=1, start=100.0):
    rng = np.random.default_rng(seed)
    c = np.maximum(start + np.cumsum(rng.normal(0, 1.5, 375)), 1.0)
    o = np.r_[start, c[:-1]]
    h = np.maximum(o, c) + 0.5
    l = np.maximum(np.minimum(o, c) - 0.5, 0.05)
    v = rng.integers(0, 5000, 375).astype(float)
    return np.stack([o, h, l, c, v])


def test_labels_read_only_from_the_fill_minute_on():
    P = _path()
    base = D.labels(P, 75, date(2025, 3, 4), False)
    ef = base["fill_row"]
    assert ef == 5
    Q = P.copy()
    Q[:4, :ef] = 999.0          # prices before the fill
    Q[4, :ef - 5] = 1e6         # volume older than the entry's 5-minute spread window
    got = D.labels(Q, 75, date(2025, 3, 4), False)
    for k in base:
        assert same(got[k], base[k]), k
    R = P.copy()
    R[1, ef + 3] += 40.0
    assert not same(D.labels(R, 75, date(2025, 3, 4), False)["mfe60"], base["mfe60"])


def test_labels_fill_window_0920_0922():
    P = _path()
    P[0, 5:7] = np.nan
    assert D.labels(P, 75, date(2025, 3, 4), False)["fill_row"] == 7
    P[0, 7] = np.nan
    assert D.labels(P, 75, date(2025, 3, 4), False) == dict(filled=False)


# ------------------------------------------------------------------------------------------------ the simulator
def _flat(n=375, px=100.0):
    P = np.full((5, n), px)
    P[1] += 0.5
    P[2] -= 0.5
    P[4] = 10_000.0
    return P


def sim(P, **kw):
    spec = S.exit_spec(**kw)
    r = S.price(P[None], [75], [date(2025, 3, 4)], [False], spec, 1.0)
    return {k: v[0] for k, v in r.items()}


def test_stop_first_then_target_same_minute():
    P = _flat()
    P[1, 8], P[2, 8] = 200.0, 60.0
    r = sim(P, tgt_f=0.5)
    assert r["why"] == S.R_STOP and r["xr"] == 8


def test_no_progress_exit_and_its_missing_minute():
    P = _flat()
    r = sim(P)
    assert r["why"] == S.R_NP and r["xr"] == 9
    assert r["real_x"] == pytest.approx(S._r2(100.0 * S.FS) - 1 * S.TICK)
    Q = P.copy()
    Q[:, 7] = np.nan                     # an unseen minute never sells
    assert sim(Q)["why"] == S.R_TIME
    R = P.copy()
    R[1, 6] = 105.5                      # reached +5%: kept
    assert sim(R)["why"] == S.R_TIME and sim(R)["xr"] == 64
    assert sim(P, np_m=0)["why"] == S.R_TIME


def test_l25_lock_acts_from_the_next_minute():
    P = _flat()
    P[1, 6] = 126.0                      # +26% high: lock +5% from minute 7
    P[2, 6] = 104.0                      # the same minute's low is under the lock: not sold there
    P[0, 7], P[1, 7], P[2, 7] = 106.0, 106.5, 104.0     # opened above the lock: sold at the level
    r = sim(P)
    assert r["why"] == S.R_LOCK and r["xr"] == 7
    assert r["real_x"] == pytest.approx(max(S._r2(105.0 * S.FST) - 2 * S.TICK, 0))


def test_breakeven_step_and_rupee_step_lock():
    P = _flat()
    P[1, 6] = 131.0
    P[:3, 7] = (106.0, 106.5, 105.5)
    P[0, 8], P[1, 8], P[2, 8] = 106.0, 106.5, 100.5
    r = sim(P)
    be = float(S.breakeven(np.array([S._r2(100 * S.FB) + S.TICK]), np.array([75.0]), S.dn_of([date(2025, 3, 4)]),
                           np.array([False]))[0])
    assert r["why"] == S.R_LOCK and r["xr"] == 8
    assert r["real_x"] == pytest.approx(max(S._r2(max(be, 105.0) * S.FST) - 2 * S.TICK, 0))
    # rupee lock (1000, 500): best +Rs 1,500 (qty 75: +20) locks +Rs 1,000 (+13.33)
    Q = _flat()
    Q[1, 6] = 120.0
    Q[0, 7], Q[1, 7], Q[2, 7] = 118.0, 118.5, 110.0
    r = sim(Q, steps="NONE", rs_arm=1000.0, rs_step=500.0)
    assert r["why"] == S.R_LOCK
    assert r["real_x"] == pytest.approx(max(S._r2((100 + 1000 / 75) * S.FST) - 2 * S.TICK, 0))


def test_rupee_target_and_stop_net_as_planned():
    re_ = np.array([100.05])
    q, dn, b = np.array([75.0]), S.dn_of([date(2025, 3, 4)]), np.array([False])
    X = S.target_prices(re_, q, 1000.0, dn, b)
    assert S.net(re_, X, q, dn, b)[0] >= 1000.0 - 1e-6
    assert S.net(re_, X - S.TICK, q, dn, b)[0] < 1000.0
    St = S.stop_prices(re_, q, 1000.0, dn, b, np.array([1.0]), 1.0)
    sale = S._r2(St[0] * S.FST) - 2 * S.TICK
    assert S.net(re_, [sale], q, dn, b)[0] >= -1000.0 - 1e-6
    assert S.stop_prices(np.array([5.0]), q, 1000.0, dn, b, np.array([1.0]), 1.0)[0] == -1.0


def test_two_lots_pay_charges_once_per_order():
    q, dn, b = np.array([75.0]), S.dn_of([date(2025, 3, 4)]), np.array([False])
    one = S.net([100.0], [110.0], q, dn, b, 1.0)[0]
    two = S.net([100.0], [110.0], q, dn, b, 2.0)[0]
    assert 2 * one < two < 2 * 750


def test_matches_r64_engine_on_random_paths():
    try:
        sys.path.insert(0, str(K.HUNT / "r101_arms_enhance"))
        sys.path.insert(0, str(K.HUNT / "r64"))
        import r101cfg  # noqa: F401
        import r64engine as G
    except Exception as e:                # pragma: no cover
        pytest.skip(f"R64 engine not importable: {e}")
    rng = np.random.default_rng(5)
    for k in range(200):
        P = _path(seed=k, start=float(rng.uniform(30, 300)))
        if k % 7 == 0:
            P[:, rng.integers(5, 60, 5)] = np.nan
        qty = float(rng.choice([25, 75, 15]))
        tk = float(rng.choice([1.0, 2.0]))
        be = 104.0
        tmax = int(rng.choice([0, 15, 60]))
        a = S.simulate(P, 5, 355, 0.30, -1.0, -1.0, -1.0, S.L25, be, 0.0, 1.0, -1.0, 0.0, tmax, 0, 0.0, qty, tk)
        b = G.simulate(P, 5, 355, -1, 0.30, -1.0, -1.0, 0.0, -1.0, S.L25, tmax, -1.0, -1.0, 0.05, qty, be, 1.0005, 0.9995,
                       0.999, tk)
        assert a[0] == pytest.approx(b[0], nan_ok=True)
        assert a[1] == pytest.approx(b[2], nan_ok=True)
        assert a[2] == pytest.approx(b[3], nan_ok=True)
        assert a[3] == b[4] and a[4] == b[5]


# ------------------------------------------------------------------------------------------------ built data and search
@pytest.mark.skipif(not (K.RESULTS / "parity.json").exists(), reason="no parity run")
def test_signal_parity_with_h37():
    p = json.loads((K.RESULTS / "parity.json").read_text())["signals_20nov2024_2025"]
    assert p["both"] == p["mine"] and p["h37"] - p["both"] <= 2


@pytest.mark.skipif(not HAVE_DATA, reason="no built dataset")
def test_dataset_schema():
    df = K.load()
    for c in D.FEATURES + ("ret15", "ret30", "ret60", "ret_1515", "mfe60", "mae60", "y_bar", "ref_app_1x", "ref_app_2x",
                           "ref_t500_2x", "ref_x1_2x", "ref_x4_1x"):
        assert c in df, c
    assert df.ref_app_2x.notna().all()
    assert (df.ref_app_2x <= df.ref_app_1x + 1e-6).all()


@pytest.mark.skipif(not K.REGISTRY.exists(), reason="no search run")
def test_registry_and_finalists():
    R = pd.read_csv(K.REGISTRY)
    assert R.id.is_unique and len(R) >= 100
    assert np.allclose(R.q, RB.bh(R.p), atol=1e-6)
    for c in ("d2023", "d2024", "d2025", "sys_net", "sys_pf", "sys_max_dd", "sys_win", "base_net", "base_win", "day_t",
              "p", "family"):
        assert c in R
    F = json.loads(K.FINALISTS.read_text())
    assert len(F["finalists"]) <= 3
    fin = set(R.id[R.finalist])
    assert {f["id"] for f in F["finalists"]} == fin
    for f in F["finalists"]:
        r = R[R.id == f["id"]].iloc[0]
        assert r.q <= 0.10 and r.d2023 > 0 and r.d2024 > 0 and r.d2025 > 0 and r.win_ok and r.dd_ok
    assert all(c["reproduces_2025"] for c in F["checks"])
