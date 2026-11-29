"""R200 R72 guards: the loader never lets a 2026 row out, the new features never read past the signal minute (scramble
tests), and the walk-forward folds never train on a test row or inside the embargo. Plain-English notes, 30 Nov 2026."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200data as D  # noqa: E402
import r200run as R  # noqa: E402

HAVE_DATA = D.DATASET.exists()


# ------------------------------------------------------------------------------------------------ holdout guard
def test_drop_holdout_synthetic():
    df = pd.DataFrame({"day": ["2025-12-31", "2026-01-01", "2026-11-13", "2024-05-02"], "x": [1, 2, 3, 4]})
    out = D.drop_holdout(df)
    assert list(out["x"]) == [1, 4]
    assert (out["day"] < pd.Timestamp("2026-01-01")).all()
    from datetime import date
    df2 = pd.DataFrame({"day": [date(2026, 1, 2), date(2025, 1, 2)], "x": [1, 2]})
    assert list(D.drop_holdout(df2)["x"]) == [2]


def test_load_file_with_2026_rows(tmp_path):
    p = tmp_path / "d.parquet"
    pd.DataFrame({"day": pd.to_datetime(["2025-06-01", "2026-01-01", "2026-03-04", "2027-01-01"]),
                  "x": [1, 2, 3, 4]}).to_parquet(p)
    out = D.load(p, with_new=False)
    assert list(out["x"]) == [1] and out["day"].max() < pd.Timestamp("2026-01-01")


@pytest.mark.skipif(not HAVE_DATA, reason="R199 dataset not on this machine")
def test_load_real_has_no_2026():
    df = D.load()
    assert df["day"].max() < pd.Timestamp("2026-01-01")
    assert len(df) > 10000
    assert df[list(D.NEW_FEATURES)].notna().any().all()


# ------------------------------------------------------------------------------------------------ look-ahead scrambles
def _day(rng):
    c = 20000 * np.exp(np.cumsum(rng.normal(0, 4e-4, D.N)))
    o = np.r_[c[0], c[:-1]]
    h, l_ = np.maximum(o, c) * 1.0002, np.minimum(o, c) * 0.9998
    a = np.vstack([o, h, l_, c])
    a[:, rng.integers(0, D.N, 8)] = np.nan
    return a


@pytest.mark.parametrize("t", [4, 10, 37, 200, 354])
@pytest.mark.parametrize("und", ["NIFTY", "FINNIFTY", "SENSEX"])
def test_lake_row_scramble(t, und):
    rng = np.random.default_rng(t)
    own = _day(rng)
    others = {u: _day(rng) for u in D.UNDS if u != und}
    base = D.lake_row(own, others, t, 1, und)
    own2 = own.copy()
    own2[:, t + 1:] = rng.normal(1e5, 1e4, own2[:, t + 1:].shape)
    others2 = {}
    for u, a in others.items():
        b = a.copy()
        b[:, t + 1:] = rng.normal(1e5, 1e4, b[:, t + 1:].shape)
        others2[u] = b
    after = D.lake_row(own2, others2, t, 1, und)
    for k in D.LAKE_FEATURES:
        assert (np.isnan(base[k]) and np.isnan(after[k])) or base[k] == after[k], k
    # and the features do move when the past moves (the test can fail)
    own3 = own.copy()
    own3[3, :t + 1] *= np.linspace(1.0, 1.01, t + 1)
    moved = D.lake_row(own3, others, t, 1, und)
    assert any(np.isfinite(base[k]) and base[k] != moved[k] for k in D.LAKE_FEATURES)


def _rows(rng, n_days=40):
    days = pd.bdate_range("2024-01-01", periods=n_days)
    rows = []
    for d in days:
        for u in ("NIFTY", "FINNIFTY"):
            for er in sorted(rng.choice(np.arange(5, 356, 5), 4, replace=False)):
                rows.append(dict(day=d, und=u, side=rng.choice(["C", "P"]), er=int(er), t=int(er) - 1,
                                 f_atm_iv=float(rng.uniform(10, 20)), f_vix=float(rng.uniform(10, 20)),
                                 f_dte=float(rng.integers(0, 5)), f_brk_atr=float(rng.uniform(0, 1)),
                                 f_breadth5=float(rng.integers(4, 6))))
    return pd.DataFrame(rows)


def test_candidate_features_scramble():
    rng = np.random.default_rng(1)
    rows = _rows(rng)
    i = 77
    r = rows.iloc[[i]]
    base = D.candidate_features(r, rows)
    later = rows[(rows.day > r.day.iloc[0]) | ((rows.day == r.day.iloc[0]) & (rows.er >= r.er.iloc[0]))]
    extra = later.copy()
    extra["er"] = np.minimum(extra["er"] + 5, 355)
    raw2 = pd.concat([rows.drop(later.index), extra, extra], ignore_index=True)
    raw2 = pd.concat([raw2, r], ignore_index=True)
    after = D.candidate_features(r, raw2)
    pd.testing.assert_frame_equal(base.reset_index(drop=True), after.reset_index(drop=True))


def test_history_features_scramble():
    rng = np.random.default_rng(2)
    rows = _rows(rng)
    d0 = rows.day.unique()[30]
    base = D.history_features(rows)
    rows2 = rows.copy()
    late = rows2.day > d0
    rows2.loc[late, "f_atm_iv"] = rng.uniform(50, 90, late.sum())
    rows2.loc[late, "f_vix"] = rng.uniform(50, 90, late.sum())
    after = D.history_features(rows2)
    keep = (rows.day <= d0).values
    np.testing.assert_array_equal(base.values[keep], after.values[keep])
    # and same-day other rows do not move a row's IV percentile (only earlier days count)
    rows3 = rows.copy()
    same = (rows3.day == d0) & (rows3.und == "NIFTY")
    j = np.flatnonzero(same.values)
    rows3.loc[rows3.index[j[1:]], "f_atm_iv"] = 99.0
    after3 = D.history_features(rows3)
    assert base["nf_iv_pct20"].values[j[0]] == after3["nf_iv_pct20"].values[j[0]]


# ------------------------------------------------------------------------------------------------ folds
def test_folds_embargo_and_no_overlap():
    days = pd.Series(pd.bdate_range("2021-08-02", "2025-12-31"))
    days = pd.concat([days, days]).sort_values().reset_index(drop=True)
    cal = np.unique(days.values.astype("datetime64[D]"))
    for f in R.wf_folds(days.values):
        d = days.values.astype("datetime64[D]")
        assert not (f.train & f.test).any()
        assert (pd.to_datetime(days[f.test]).dt.year == f.year).all()
        last_train = d[f.train].max()
        ts = np.datetime64(f"{f.year}-01-01")
        gap = ((cal > last_train) & (cal < ts)).sum()
        assert gap >= R.M.EMBARGO - 1 and gap <= R.M.EMBARGO + 1
        assert last_train < ts


@pytest.mark.skipif(not HAVE_DATA, reason="R199 dataset not on this machine")
def test_cached_scores_never_train_on_test():
    df = D.load(with_new=False)
    days = pd.to_datetime(df["day"]).values
    found = 0
    for p in sorted(R.SCORES.glob("*.npz"))[:12]:
        z = np.load(p)
        for y in R.YEARS:
            tri, tei = z[f"{y}_tri"], z[f"{y}_tei"]
            assert not np.intersect1d(tri, tei).size
            assert days[tri].max() < np.datetime64(f"{y}-01-01")
            assert (pd.to_datetime(days[tei]).year == y).all()
            assert len(np.unique(pd.to_datetime(days[tri]).normalize())) > 0
            found += 1
    assert found or not list(R.SCORES.glob("*.npz"))


def test_labels_keep_unknown():
    df = pd.DataFrame({"y": [1.0, 0.0, np.nan], "ret30": [10.0, -5.0, np.nan], "ret30_pct": [0.02, -0.1, np.nan],
                       "entry_2x": [10.0, 10.0, 10.0], "qty": [50, 50, 50], "mfe60": [200.0, 10.0, np.nan],
                       "mae60": [-10.0, -300.0, np.nan]})
    assert np.isnan(R.label(df, "cost1")[2]) and list(R.label(df, "cost1")[:2]) == [1.0, 0.0]
    tb = R.label(df, "tb20")
    assert list(tb[:2]) == [1.0, 0.0] and np.isnan(tb[2])


def test_lots_and_baseline_same_average():
    pct = np.linspace(0, 0.999, 300)
    for use in ("size3", "size4", "skip3", "size123"):
        lots = R.lots_for(use, pct)
        assert set(np.unique(lots)) <= {0.0, 1.0, 2.0, 3.0}
    l3 = R.lots_for("size3", pct)
    assert abs((l3 == 1).mean() - 1 / 3) < 0.01
    df = pd.DataFrame({"day": pd.to_datetime(["2023-01-02"] * 3 + ["2024-01-02"] * 3 + ["2025-01-02"] * 3)})
    per = {2023: (df.day.values[:3], np.array([1.0, 2, 3]), np.array([2.0, 2, 2]))}
    out = R.evaluate_parts(df, per)
    assert out["d2023"] == 0 and out["years_beaten"] == 0 and out["rows2024"] == 0


def test_rank_pct_is_train_relative():
    tr = np.arange(100.0)
    assert R._rank_pct(tr, np.array([-1.0]))[0] == 0.0
    assert R._rank_pct(tr, np.array([1000.0]))[0] == 1.0
    assert abs(R._rank_pct(tr, np.array([49.5]))[0] - 0.5) < 1e-9


@pytest.mark.skipif(not HAVE_DATA, reason="R199 dataset not on this machine")
def test_final_recipe_matches_walk_forward_fold():
    """The holdout recipe, pointed at 2025 with 2025 removed from its history, gives the 2025 fold's scores exactly."""
    import r200final as FIN
    df = D.load()
    spec = R.SPECS["A_M0_y_base"]
    wf = R.score_spec(df, spec)[2025]
    hist = df[df["day"] < pd.Timestamp("2025-01-01")]
    rows = df[pd.to_datetime(df["day"]).dt.year == 2025]
    sc = FIN.score(hist, rows, "A_M0_y_base|size3|x4", test_start="2025-01-01")
    np.testing.assert_allclose(sc["score"].values, wf["te_score"], rtol=1e-9, atol=1e-12)


def test_final_refuses_without_flag():
    import argparse
    import r200final as FIN
    with pytest.raises(SystemExit):
        FIN.main(argparse.Namespace(spec="A_M0_y_base|size3|x4", score_rows="x", out="y", allow_holdout=False))


def test_delayed_row_reads_nothing_before_entry_or_after_its_trade():
    import r200delay as DL
    rng = np.random.default_rng(5)

    class _S:
        EXITS = {"X4": (0.40, 1e18, 0.0, 1e18, 0.0, 1e18, 30), "X1": (0.30, 1000.0, 500.0, 1e18, 0.0, 1e18, 60)}

        @staticmethod
        def simulate(P, t, sq, *a):
            return float(P[0][t + 1]), float(P[3][min(t + 30, sq - 1)]), 0, 0, 0

    class _R:
        @staticmethod
        def dated_net(en, ex, qty, d, bse):
            return (ex - en) * qty

    P = np.abs(rng.normal(100, 5, (5, D.N)))
    a = DL.delayed_row(P, 100, 360, 50, None, False, _R, _S)
    P2 = P.copy()
    P2[:, :101] = 1.0          # before the original entry minute: never read
    P2[0, 101] = P[0, 101]
    b = DL.delayed_row(P2, 100, 360, 50, None, False, _R, _S)
    assert a == b


@pytest.mark.skipif(not HAVE_DATA, reason="R199 dataset not on this machine")
def test_final_recipe_rank_ensemble_matches_walk_forward():
    """The same parity for a rank-average ensemble (cheap members), so the ensemble recipe leaves no choice open."""
    import r200final as FIN
    df = D.load()
    R.all_specs()
    R._s("T_rank_M0_HGBc", "RANK:A_M0_y_base+A_HGBc_y_base", desc="test only")
    wf = R.score_spec(df, R.SPECS["T_rank_M0_HGBc"])[2025]
    hist = df[df["day"] < pd.Timestamp("2025-01-01")]
    rows = df[pd.to_datetime(df["day"]).dt.year == 2025]
    sc = FIN.score(hist, rows, "T_rank_M0_HGBc|size3|h15", test_start="2025-01-01")
    np.testing.assert_allclose(sc["score"].values, wf["te_score"], rtol=1e-9, atol=1e-12)
    pct = R._rank_pct(wf["tr_score"], wf["te_score"])
    np.testing.assert_array_equal(sc["lots"].values, R.lots_for("size3", pct))
