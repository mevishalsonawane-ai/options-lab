"""R199 model tests (PREREG.md, Amendment C): the fold-leak guard (no test-year row and no embargoed day in training; the
preprocessing and the tercile cut-off fitted on training rows only), the label-permutation guard (permuting a test
year's labels leaves its predictions unchanged), and the pure pieces (inputs, inner slice, lots, money, t, BH, AUC).

    python3 -m pytest research/hunt/r199_ml_signals/models/test_r199models.py -q

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r199models as M  # noqa: E402

CACHE = Path.home() / ".cache" / "iraalgo" / "r199"


def _synthetic(n_days=900, per_day=3, seed=0):
    """Business days Jan 2022 - , a few rows a day, 6 features (two with NaN), y from a weak signal."""
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2022-01-03", periods=n_days)
    d = np.repeat(days.values, per_day)
    n = len(d)
    X = rng.normal(size=(n, 6))
    X[rng.random(n) < 0.2, 1] = np.nan
    X[rng.random(n) < 0.1, 4] = np.nan
    z = 0.8 * X[:, 0] - 0.5 * np.nan_to_num(X[:, 1]) + rng.normal(size=n)
    y = (z > 0.3).astype(float)
    return X, y, d, days


def _folds(d, days):
    cal = np.unique(np.asarray(days.values).astype("datetime64[D]"))
    return M.folds(d, cal), cal


# ------------------------------------------------------------------------------------------------ fold-leak guard
def test_folds_have_no_test_row_and_no_embargoed_day_in_training():
    X, y, d, days = _synthetic(n_days=1300, per_day=1)  # Jan 2022 - Dec 2026
    fs, cal = _folds(d, days)
    dd = pd.to_datetime(pd.Series(d)).values.astype("datetime64[D]")
    assert [f.name for f in fs] == ["2023", "2024", "2025", "2026", "nov2026"]
    for f in fs:
        start = np.datetime64(f.test_start.date(), "D")
        before = cal[cal < start]
        embargoed = set(before[-M.EMBARGO:].tolist())
        tr_days = set(dd[f.train].tolist())
        assert not (tr_days & set(dd[f.test].tolist())), f.name
        assert not (tr_days & embargoed), f.name
        assert max(tr_days) < before[-M.EMBARGO], f.name
        # exactly the 5 embargoed days are lost between training and test
        assert max(tr_days) == before[-M.EMBARGO - 1]
        assert not (f.train & f.test).any()
    f26 = [f for f in fs if f.name == "2026"][0]
    assert dd[f26.test].max() <= np.datetime64("2026-10-31")
    nov = fs[-1]
    assert dd[nov.test].min() >= np.datetime64("2026-11-01") and dd[nov.test].max() <= np.datetime64("2026-11-13")


def test_embargo_counts_trading_days_not_calendar_days():
    cal = np.array(["2022-12-23", "2022-12-26", "2022-12-27", "2022-12-28", "2022-12-29", "2022-12-30", "2023-01-02"],
                   dtype="datetime64[D]")
    # the last 5 trading days before 2023 are 26 - 30 Dec, so training ends on 23 Dec
    assert M.train_cutoff(cal, "2023-01-01") == np.datetime64("2022-12-26")


def test_inner_validation_is_the_last_fifth_of_days_and_splits_no_day():
    X, y, d, days = _synthetic(n_days=100)
    it, iv = M.inner_split(d)
    dd = pd.to_datetime(pd.Series(d)).values
    assert dd[it].max() < dd[iv].min()
    assert len(np.unique(dd[iv])) == 20
    assert not (set(dd[it].tolist()) & set(dd[iv].tolist()))


def test_prep_is_fitted_on_training_rows_only():
    X, y, d, days = _synthetic()
    f = _folds(d, days)[0][1]
    Xtr = X[f.train]
    p = M.Prep().fit(Xtr)
    assert list(p.flag_cols) == [1, 4]
    np.testing.assert_allclose(p.scaler.med[:6], np.nanmedian(Xtr, axis=0))
    # changing every non-training row changes nothing in the fitted preprocessing
    X2 = X.copy()
    X2[~f.train] = 1e6
    p2 = M.Prep().fit(X2[f.train])
    np.testing.assert_array_equal(p.scaler.mu, p2.scaler.mu)
    np.testing.assert_array_equal(p.scaler.sd, p2.scaler.sd)
    # a missing value in a test row is filled with the training median, never a test statistic
    row = np.full((1, 6), np.nan)
    z = p.transform(row)
    np.testing.assert_allclose(z[0, :6], np.clip((p.scaler.med[:6] - p.scaler.mu[:6]) / p.scaler.sd[:6], -6, 6))
    assert (z[0, 6:] == np.clip((1 - p.scaler.mu[6:]) / p.scaler.sd[6:], -6, 6)).all()


@pytest.mark.parametrize("model", ["M0", "M1"])
def test_model_and_cutoff_depend_only_on_training_rows(model):
    X, y, d, days = _synthetic()
    f = _folds(d, days)[0][1]
    a = M.run_fold(X, y, d, f, model)
    X2, y2 = X.copy(), y.copy()
    X2[~f.train] = np.random.default_rng(5).normal(size=X2[~f.train].shape) * 50
    y2[~f.train] = 1 - y2[~f.train]
    b = M.run_fold(X2, y2, d, f, model)
    assert a["cut"] == b["cut"]
    np.testing.assert_array_equal(a["train_scores"], b["train_scores"])
    assert a["cut"] == M.tercile_cut(a["train_scores"])


# ------------------------------------------------------------------------------------------------ permutation guard
@pytest.mark.parametrize("model", ["M0", "M1", "M2"])
def test_permuting_a_test_years_labels_leaves_its_predictions_unchanged(model):
    X, y, d, days = _synthetic(n_days=700, per_day=2)
    fs, _ = _folds(d, days)
    f = [x for x in fs if x.name == "2023"][0]
    kw = dict(epochs=8, patience=3) if model == "M2" else {}
    a = M.run_fold(X, y, d, f, model, **kw)
    yp = y.copy()
    idx = np.flatnonzero(f.test)
    yp[idx] = np.random.default_rng(1).permutation(y[idx])
    yp[idx[:50]] = 1 - yp[idx[:50]]
    assert (yp[idx] != y[idx]).any()
    b = M.run_fold(X, yp, d, f, model, **kw)
    np.testing.assert_array_equal(a["test_scores"], b["test_scores"])
    assert a["cut"] == b["cut"]


def test_m2_uses_r197s_resmlp_and_three_seeds():
    X, y, d, days = _synthetic(n_days=300, per_day=2)
    f = M.fit_m2(X, y, d, epochs=4, patience=2)
    assert len(f.params["epochs"]) == 3
    prep, params = f.obj
    assert len(params) == 3 and params[0]["W1"].shape[1] == M.NN.H
    assert {g["l2"] for g in f.grid} == set(M.GRID_M2)


def test_grids_are_the_amendments():
    assert M.GRID_M0 == (0.01, 0.1, 1.0)
    assert set(M.GRID_M1) == {(a, b) for a in (7, 15, 31) for b in (20, 80)}
    assert M.GRID_M2 == (1e-4, 1e-3, 1e-2)
    assert M.SEEDS == (0, 1, 2) and M.EMBARGO == 5 and M.VAL_SHARE == 0.2


# ------------------------------------------------------------------------------------------------ inputs
def test_inputs_never_include_labels_or_references():
    banned = ("y", "ref_", "x1_", "x4_", "app", "mfe", "mae", "entry_", "buy_cost", "filled_")
    labels = {"ret15", "ret30", "ret60", "ret15_pct", "ret30_pct", "ret60_pct"}
    r72 = pd.DataFrame({c: [0.1, 0.2] for c in M.R72_NUMERIC})
    r72["f_index"], r72["f_side"] = ["NIFTY", "SENSEX"], ["C", "P"]
    X, names = M.design(r72, "r72")
    assert X.shape == (2, len(M.R72_NUMERIC) + 5)
    assert X[0, names.index("idx_NIFTY")] == 1 and X[1, names.index("idx_SENSEX")] == 1
    assert list(X[:, names.index("side_call")]) == [1, 0]
    liq = pd.DataFrame({c: [0.1, np.nan] for c in M.LIQ_FEATURES})
    liq["und"], liq["side"] = ["BANKNIFTY", "NIFTY"], [1, -1]
    X2, n2 = M.design(liq, "liq")
    assert X2.shape == (2, 37 + 6) and np.isnan(X2[1, 0])
    for n in names + n2:
        assert not any(n.startswith(b) for b in banned) and n not in labels and "itm1" not in n, n


def test_liq_feature_list_matches_the_dataset_module():
    sys.path.insert(0, str(HERE.parent / "data"))
    import liqfeatures as LF
    assert tuple(M.LIQ_FEATURES) == tuple(LF.FEATURES)


def test_r72_feature_list_matches_the_dataset_module():
    import r72data as RD
    assert set(M.R72_NUMERIC) | {"f_index", "f_side"} == set(RD.FEATURES)


# ------------------------------------------------------------------------------------------------ lots and money
def test_lots_and_baseline_use_the_same_total_lots():
    s = np.array([0.1, 0.5, 0.9, 0.2])
    assert list(M.lots_sized(s, 0.3)) == [1, 2, 2, 1]
    assert list(M.lots_skip(s, 0.3)) == [0, 2, 2, 0]
    net = np.array([100.0, -50.0, 30.0, np.nan])
    day = pd.to_datetime(["2025-01-01", "2025-01-01", "2025-01-02", "2025-01-03"])
    r = M.sized_vs_base(day, net, M.lots_sized(s, 0.3))
    assert r["rows"] == 3 and r["avg_lots"] == pytest.approx(5 / 3, abs=1e-4)
    assert r["sized"]["net"] == pytest.approx(100 - 100 + 60)
    assert r["base"]["net"] == pytest.approx(80 * 5 / 3, abs=0.01)
    assert r["_sized"].sum() - r["_base"].sum() == pytest.approx(r["diff"], abs=0.01)
    # same total lots: sized lots on the priced rows = average lots x rows
    assert np.isclose(r["_base"].sum() / np.nansum(net[:3]), 5 / 3)


def test_money_stats_drawdown_pf_and_worst_month():
    day = pd.to_datetime(["2025-01-02", "2025-01-03", "2025-02-03", "2025-02-04"])
    m = M.money_stats(day, [100, -300, 50, -20])
    assert m["net"] == -170 and m["max_dd"] == 300 and m["worst_month"] == -200 and m["worst_month_at"] == "2025-01"
    assert m["pf"] == pytest.approx(150 / 320, abs=1e-3)
    assert M.money_stats(day, [1, 2, 3, 4])["pf"] is None


def test_day_t_and_bh():
    day = pd.to_datetime(["2025-01-02"] * 2 + ["2025-01-03", "2025-01-06", "2025-01-07"])
    r = M.day_t(day, [1, 1, 3, 1, 2])
    assert r["days"] == 4 and r["t"] == pytest.approx(2 / (np.std([2, 3, 1, 2], ddof=1) / 2), abs=1e-3)
    q = M.bh([0.01, 0.04, 0.03, None, 0.5])
    assert q[3] is None and q[0] == pytest.approx(0.04) and q[1] == q[2] == pytest.approx(0.16 / 3) and q[4] == pytest.approx(0.5)


def test_fast_auc_equals_r197s_auc_with_ties():
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 300)
    s = np.round(rng.normal(size=300), 1)
    assert M.fast_auc(y, s) == pytest.approx(M.NN.auc(y, s))
    b = M.boot_auc(y, s, np.repeat(np.arange(100), 3), n=200)
    assert b["lo"] <= b["auc"] <= b["hi"] and b["days"] == 100


# ------------------------------------------------------------------------------------------------ the real datasets
@pytest.mark.skipif(not (CACHE / "r72_dataset.parquet").exists(), reason="dataset not built")
@pytest.mark.parametrize("arm,fname", [("r72", "r72_dataset.parquet"), ("liq", "liq_dataset.parquet")])
def test_real_folds_are_clean(arm, fname):
    df = pd.read_parquet(CACHE / fname, columns=["day"])
    other = pd.read_parquet(CACHE / ("liq_dataset.parquet" if arm == "r72" else "r72_dataset.parquet"), columns=["day"])
    cal = M.calendar(df.day, other.day)
    dd = pd.to_datetime(df.day).values.astype("datetime64[D]")
    for f in M.folds(df.day, cal):
        start = np.datetime64(f.test_start.date(), "D")
        emb = cal[cal < start][-M.EMBARGO:]
        assert dd[f.train].max() < emb[0]
        assert not np.isin(dd[f.train], emb).any()
        assert dd[f.test].min() >= start and dd[f.test].max() <= np.datetime64(f.test_end.date(), "D")
