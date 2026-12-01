"""Tests for R213 family L (../PREREG_L.md item 15; adapted from R211 L's): the fold-leak guard, label permutation of a
test block, the threshold read from training rows only, the join, whole-lot pricing and the random same-lots baseline,
and R200's named rows' training mask. Synthetic data; the real-data checks run only where the cached files exist.
Plain-English notes, 1 Dec 2026."""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r213lstudy as S  # noqa: E402

FAST = dict(seeds=(0,), nn_epochs=3)
LABEL_COLS = ("app2x", "ret15_itm1", "ret30_itm1", "ret15", "ret30", "x1_net_2x", "app29_net_2x")


def _days(lo=date(2024, 11, 20), hi=date(2026, 11, 13)):
    d, out = lo, []
    while d <= hi:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synth(seed=0, per_day=2, every=3):
    """A raw frame (every `every`-th weekday, `per_day` signals a day), its trades (every raw row is an app trade, plus
    one trade that joins nothing) and labels."""
    rng = np.random.default_rng(seed)
    days = _days()[::every]
    rows = []
    for d in days:
        for k in range(per_day):
            und = S.INDICES[k % 5]
            rows.append(dict(und=und, day=d, er=10 + 30 * k, side="C" if k % 2 == 0 else "P", book=5 if k < 2 else 15))
    raw = pd.DataFrame(rows)
    n = len(raw)
    for c in S.FEATS:
        raw[c] = rng.normal(size=n)
    sig = raw["break_atr"].values
    for c in LABEL_COLS:
        raw[c] = sig * 100 + rng.normal(size=n) * 150
    raw = raw.sort_values(S.KEY, kind="mergesort").reset_index(drop=True)
    tr = raw[S.KEY].copy()
    tr["net2"] = raw["app2x"].values
    tr["n2_1"] = tr["net2"]
    tr["n2_2"] = 2 * tr["net2"] - 30
    tr["n1_1"] = tr["net2"] + 50
    tr["n1_2"] = 2 * tr["n1_1"] - 20
    extra = pd.DataFrame([dict(und="NIFTY", day=days[-5], er=999, side="C", book=5, net2=10.0, n2_1=10.0, n2_2=5.0,
                               n1_1=60.0, n1_2=100.0)])
    tr = pd.concat([tr, extra], ignore_index=True)
    tr["i"] = np.arange(len(tr))
    tr = S.join(tr, raw)
    return raw, tr


# ------------------------------------------------------------------------------------------------ join
def test_join_marks_unmatched_and_keeps_order():
    raw, tr = synth()
    assert (tr.ri.values[:-1] == np.arange(len(raw))).all()
    assert tr.ri.values[-1] == -1


def test_join_rejects_duplicate_raw_keys():
    raw, tr = synth()
    with pytest.raises(AssertionError):
        S.join(tr.drop(columns=["ri"]), pd.concat([raw, raw.iloc[:1]], ignore_index=True))


def test_join_on_real_data_if_cached():
    if not (S.CACHE / "liq_full.parquet").exists() or not (S.CACHE / "base_lots.parquet").exists():
        pytest.skip("cache not here")
    raw = S.load_raw()
    tr = S.load_trades(raw)
    j = tr[tr.ri >= 0]
    assert len(j) / len(tr) > 0.95
    r = raw.iloc[j.ri.values]
    for k in S.KEY:
        assert (r[k].values == j[k].values).all()
    assert (r.strike_itm1.values == j.strike.values).mean() > 0.98      # the app buys the 1-ITM
    assert np.allclose(r.app2x.values, j.n2_1.values)                     # the raw app label = the trade's own 2x net
    assert round(tr.n2_1.sum()) == 143311 and round(tr.n2_2.sum()) == 334096   # R212's Liquidity 2x, levels at SLIP2


# ------------------------------------------------------------------------------------------------ folds
def test_cutoff_is_fifth_trading_day_before():
    cal = _days()
    start = date(2025, 4, 1)
    cut = S.cutoff(cal, start)
    before = [d for d in cal if d < start]
    assert cut == before[-5]


def test_fold_leak_guard():
    raw, tr = synth()
    ylab = S.raw_labels(raw)
    cal = S.calendar(raw.day)
    for blk, (start, _) in S.BLOCKS.items():
        cut = S.cutoff(cal, start)
        for ts in S.TRAINSETS:
            for lab in S.LABELS:
                idx = S.train_rows(raw, tr, ylab, ts, lab, cut)
                assert len(idx) and (raw.day.values[idx] < cut).all()
                lo, hi = cal[10], cal[20]
                dd = raw.day.values[S.train_rows(raw, tr, ylab, ts, lab, cut, exclude=(lo, hi))]
                assert not ((dd >= lo) & (dd <= hi)).any()


def test_out_of_fold_groups_never_train_on_their_own_days():
    raw, tr = synth()
    X = S.design(raw)
    ylab = S.raw_labels(raw)
    cal = S.calendar(raw.day)
    seen = []
    orig = S.fit_on

    def spy(raw_, X_, tr_, ylab_, ts, lab, before, exclude=None, **kw):
        seen.append((before, exclude, S.train_rows(raw_, tr_, ylab_, ts, lab, before, exclude)))
        return orig(raw_, X_, tr_, ylab_, ts, lab, before, exclude, **kw)

    S.fit_on = spy
    try:
        r = S.block_fit(raw, X, tr, ylab, cal, "raw", "r30", "T2", **FAST)
    finally:
        S.fit_on = orig
    assert len(seen) == 1 + len(r["groups"])
    for (before, exclude, idx), (lo, hi) in zip(seen[1:], r["groups"]):
        dd = raw.day.values[idx]
        assert (dd < before).all() and not ((dd >= lo) & (dd <= hi)).any()
        assert exclude[0] <= lo and exclude[1] >= hi


@pytest.mark.parametrize("ts,lab", [("raw", "own"), ("app", "app"), ("raw", "app")])
def test_block_predictions_unchanged_when_block_labels_permuted(ts, lab):
    raw, tr = synth()
    X = S.design(raw)
    cal = S.calendar(raw.day)
    blk = "T2"
    a = S.block_fit(raw, X, tr, S.raw_labels(raw), cal, ts, lab, blk, **FAST)
    cut = S.cutoff(cal, S.BLOCKS[blk][0])
    raw2, tr2 = raw.copy(), tr.copy()
    late = (raw2.day >= cut).values
    rng = np.random.default_rng(5)
    for c in LABEL_COLS:
        raw2.loc[late, c] = rng.permutation(raw2.loc[late, c].values)
    lt = (tr2.day >= cut).values
    tr2.loc[lt, "net2"] = rng.permutation(tr2.loc[lt, "net2"].values)
    b = S.block_fit(raw2, X, tr2, S.raw_labels(raw2), cal, ts, lab, blk, **FAST)
    for m in S.MODELS:
        assert np.allclose(a["test_scores"][m], b["test_scores"][m])
        assert np.allclose(a["oof"][m], b["oof"][m])


def test_ensemble_score_of_a_row_does_not_depend_on_other_rows():
    raw, _ = synth()
    X = S.design(raw)
    f = S.Fitted(X[:200], (raw.break_atr.values[:200] > 0).astype(float), raw.day.values[:200], small=True, **FAST)
    full = f.predict(X[200:260])["ens"]
    one = np.array([f.predict(X[200 + k:201 + k])["ens"][0] for k in range(60)])
    assert np.allclose(full, one)


def test_fitted_handles_missing_inputs():
    raw, _ = synth()
    X = S.design(raw)
    X[::7, 3] = np.nan
    f = S.Fitted(X[:200], (raw.break_atr.values[:200] > 0).astype(float), raw.day.values[:200], small=True, **FAST)
    p = f.predict(X[200:])
    assert all(np.isfinite(p[m]).all() for m in S.MODELS)


# ------------------------------------------------------------------------------------------------ thresholds and lots
def test_choose_skip_q_targets_fifty_percent_or_baseline():
    rng = np.random.default_rng(1)
    oof = rng.normal(size=400)
    net = np.where(oof + rng.normal(size=400) * 0.8 > 0.2, 100.0, -100.0)        # base win < 50%
    q, cut, met = S.choose_skip_q(oof, net, np.array([]))
    tgt = max((net > 0).mean(), 0.5)
    assert met and (net[oof >= cut] > 0).mean() >= tgt
    assert q == min(x for x in S.QS if (net[oof >= np.quantile(oof, x)] > 0).mean() >= tgt)
    q2, _, met2 = S.choose_skip_q(oof, -np.abs(net), np.array([]))
    assert not met2 and q2 == S.QS[0]


def _fake_fits(tr, cal, seed=0):
    rng = np.random.default_rng(seed)
    fits = {}
    for ts in S.TRAINSETS:
        for lab in S.LABELS:
            for blk, (lo, _) in S.BLOCKS.items():
                cut = S.cutoff(cal, lo)
                j = tr[tr.ri >= 0]
                trn = j[j.day < cut]
                fits[f"{ts}|{lab}|{blk}"] = dict(cut=cut, groups=S.oof_groups(list(trn.day)), test_i=j.i.values,
                                                 n_train=len(trn), train_i=trn.i.values,
                                                 test_scores={m: rng.normal(size=len(j)) for m in S.MODELS},
                                                 oof={m: rng.normal(size=len(trn)) for m in S.MODELS})
    return fits


def test_threshold_unchanged_when_block_outcomes_change():
    raw, tr = synth()
    cal = S.calendar(raw.day)
    fits = _fake_fits(tr, cal)
    for use in S.USES:
        a = S.variant(tr, fits, "raw", "r30", "lr", use)
        tr2 = tr.copy()
        late = (tr2.day >= S.cutoff(cal, S.BLOCKS["T1"][0])).values
        tr2.loc[late, "net2"] = -tr2.loc[late, "net2"] * 7
        b = S.variant(tr2, fits, "raw", "r30", "lr", use)
        assert a["T1"]["cut"] == b["T1"]["cut"] and a["T1"]["q"] == b["T1"]["q"]
        assert (a["T1"]["lots"] == b["T1"]["lots"]).all()


def test_whole_lots_priced_at_k_lot_quantity():
    n1, n2 = np.array([100.0, -50.0, 10.0]), np.array([190.0, -110.0, 15.0])
    assert list(S.whole_lot_net(n1, n2, np.array([2, 1, 0]))) == [190.0, -50.0, 0.0]
    with pytest.raises(AssertionError):
        S.whole_lot_net(n1, n2, np.array([1.5, 1, 1]))
    s = np.array([np.nan, 0.1, 0.9])
    assert list(S.lots_for("skip", s, 0.4)) == [1, 0, 1]
    assert list(S.lots_for("size", s, 0.4)) == [2, 1, 2]
    e = S.block_eval(n1, n2, np.array([2, 1, 2]), "size")
    assert e["net"] == 190 - 50 + 15 and e["n_two"] == 2
    assert e["win"] == min(2 / 3, 1.0)


def test_random_same_lots_baseline_is_its_draws_mean():
    rng = np.random.default_rng(4)
    n1 = rng.normal(size=60) * 300
    n2 = 2 * n1 - np.abs(rng.normal(size=60)) * 40
    lots = np.r_[np.full(20, 1), np.full(40, 2)]
    exp = S.same_lots_base(n1, n2, lots).sum()
    draws = S.random_draws(n1, n2, 40, n=4000)
    assert abs(draws.mean() - exp) < 3 * draws.std() / np.sqrt(4000) + 1e-6
    assert S.same_lots_base(n1, n2, np.full(60, 2)).sum() == pytest.approx(n2.sum())
    assert S.same_lots_base(n1, n2, np.full(60, 1)).sum() == pytest.approx(n1.sum())


def test_labels():
    raw, _ = synth()
    raw.loc[:5, "ret15_itm1"] = np.nan
    raw.loc[6:8, "app2x"] = np.nan
    y = S.raw_labels(raw)
    assert np.array_equal(y["r15"], np.where(raw.ret15_itm1.notna(), raw.ret15_itm1 > 0, raw.ret15 > 0).astype(float))
    assert np.isnan(y["app"][6:9]).all()
    assert np.array_equal(y["own"], (raw.app29_net_2x > 0).astype(float))
    assert np.array_equal(y["barrier"], (raw.x1_net_2x > 0).astype(float))


def test_fast_auc_matches_r197():
    rng = np.random.default_rng(3)
    y = (rng.random(300) > 0.5).astype(float)
    s = np.round(rng.normal(size=300) + y * 0.3, 1)
    assert S.fast_auc(y, s) == pytest.approx(S.NN.auc(y, s))


# ------------------------------------------------------------------------------------------------ R200's named rows
def test_r200_block_trains_only_before_cutoff_and_ignores_block_labels(monkeypatch):
    raw, _ = synth()
    raw["app29_net_2x"] = raw["break_atr"] * 100 + np.random.default_rng(2).normal(size=len(raw)) * 50
    for c in ("ret30", "entry_2x", "qty"):
        raw[c] = 1.0
    df = S.r200_frame(raw)
    seen = []

    def fake_fit(X, y, days, binary=True):
        seen.append(np.asarray(days))
        return lambda Z: Z[:, 0]

    monkeypatch.setitem(S.R200.FIT, "lr_c001", fake_fit)
    vid = "SC_lr_c001_app29_pos_F0_size"
    for c in S.R200.FSETS["F0"]:
        if not c.startswith("idx_") and c not in df:
            df[c] = 0.0
    r = S.r200_block(df, vid, "T2")
    cut = np.datetime64(r["cut_day"])
    assert (seen[0].astype("datetime64[D]") < cut).all()
    late = df["day"].values.astype("datetime64[D]") >= cut
    assert np.isnan(r["scores"][~late]).all() and np.isfinite(r["scores"][late]).all()
    df2 = df.copy()
    df2.loc[late, "app29_net_2x"] = np.random.default_rng(9).permutation(df2.loc[late, "app29_net_2x"].values)
    r2 = S.r200_block(df2, vid, "T2")
    assert np.allclose(r["scores"], r2["scores"], equal_nan=True) and r["q"] == r2["q"]


def test_r200_variant_lots():
    raw, tr = synth()
    sc = np.linspace(0, 1, len(raw))
    r2 = {f"v|{b}": dict(scores=sc, q={S.SIZE_Q: 1 / 3, 0.25: 0.25, 5 / 12: 5 / 12}, cut_day="x") for b in S.BLOCKS}
    per = S.r200_variant(tr, r2, "v", S.SIZE_Q)
    for blk, (lo, hi) in S.BLOCKS.items():
        ri = tr.ri.values[S._mask(tr, lo, hi)]
        exp = np.where(ri < 0, 2, np.where(sc[np.maximum(ri, 0)] < 1 / 3, 1, 2))
        assert np.array_equal(per[blk]["lots"], exp)


# ------------------------------------------------------------------------------------------------ Addendum B (Goal 65)
def test_choose_skip65_q_reads_training_only_and_needs_positive_net():
    rng = np.random.default_rng(7)
    oof = rng.normal(size=500)
    net = np.where(oof + rng.normal(size=500) * 0.6 > 0.3, 100.0, -100.0)
    q, cut, met = S.choose_skip65_q(oof, net, np.array([]))
    kept = net[oof >= cut]
    if met:
        assert (kept > 0).mean() >= 0.65 and kept.sum() > 0
        assert q == min(x for x in S.QS65 if (lambda k: (k > 0).mean() >= 0.65 and k.sum() > 0)(net[oof >= np.quantile(oof, x)]))
    q2, _, met2 = S.choose_skip65_q(oof, -np.abs(net), np.array([]))
    assert not met2 and q2 == S.QS65[0]


def test_keep_rows_use_fixed_quantile_and_skip_lots():
    raw, tr = synth()
    cal = S.calendar(raw.day)
    fits = _fake_fits(tr, cal)
    for use, q in S.KEEP_Q.items():
        per = S.variant(tr, fits, "raw", "r30", "lr", use)
        for blk in S.BLOCKS:
            assert per[blk]["q"] == q and set(np.unique(per[blk]["lots"])) <= {0, 1}
            assert per[blk]["cut"] == float(np.quantile(fits[f"raw|r30|{blk}"]["oof"]["lr"], q))
