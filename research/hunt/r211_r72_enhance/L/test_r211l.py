"""Tests for R211 family L (PREREG_L.md, item 14; adapted from R209's): the fold-leak guard, label permutation of a test block, the
threshold read from training rows only, and the join. Synthetic data; the real-data join check runs only where the
cached files exist. Plain-English notes, 1 Dec 2026. Also R200's named rows: their training mask and lots."""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r211lstudy as S  # noqa: E402

FAST = dict(seeds=(0,), nn_epochs=3)
LABEL_COLS = ("ref_app_2x_itm1", "ret15_itm1", "ret30_itm1", "ref_x1_2x_itm1", "ref_x4_2x_itm1", "ret15", "ret30",
              "ref_x1_2x", "ref_x4_2x")


def _days(lo=date(2024, 11, 20), hi=date(2026, 11, 13)):
    d, out = lo, []
    while d <= hi:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synth(seed=0, per_day=2, every=3):
    """A raw frame (every `every`-th weekday, `per_day` breaks a day), its trades (every raw row is an app trade but the
    last one of each 10th day, plus one trade that joins nothing) and labels."""
    rng = np.random.default_rng(seed)
    days = _days()[::every]
    rows = []
    for d in days:
        for k in range(per_day):
            und = S.INDICES[k % 5]
            side = "C" if k % 2 == 0 else "P"
            rows.append(dict(und=und, day=d, er=10 + 30 * k, side=side, f_index=und, f_side=side))
    raw = pd.DataFrame(rows)
    n = len(raw)
    for c in S.NUMERIC + S.NEW:
        raw[c] = rng.normal(size=n)
    sig = raw["f_brk_atr"].values
    raw["entry_2x"], raw["qty"] = 100.0, 75.0
    raw["mfe60"], raw["mae60"] = np.abs(rng.normal(size=n)) * 2000, -np.abs(rng.normal(size=n)) * 2000
    for c in LABEL_COLS:
        raw[c] = sig * 100 + rng.normal(size=n) * 150
    raw = raw.sort_values(S.KEY, kind="mergesort").reset_index(drop=True)
    tr = raw[S.KEY].copy()
    tr["net2"] = raw["ref_app_2x_itm1"].values
    tr["net1"] = tr["net2"] + 50
    extra = pd.DataFrame([dict(und="NIFTY", day=days[-5], er=999, side="C", net2=10.0, net1=60.0)])
    tr = pd.concat([tr, extra], ignore_index=True)
    tr["i"] = np.arange(len(tr))
    tr = S.join(tr, raw)
    return raw, tr


# ------------------------------------------------------------------------------------------------ join
def test_join_marks_unmatched_and_keeps_order():
    raw, tr = synth()
    assert (tr.ri.values[:-1] == np.arange(len(raw))).all()
    assert tr.ri.values[-1] == -1
    j = tr[tr.ri >= 0]
    assert (raw.loc[j.ri.values, "day"].values == j.day.values).all()
    assert (raw.loc[j.ri.values, "er"].values == j.er.values).all()


def test_join_rejects_duplicate_raw_keys():
    raw, tr = synth()
    with pytest.raises(AssertionError):
        S.join(tr.drop(columns=["ri"]), pd.concat([raw, raw.iloc[:1]], ignore_index=True))


def test_join_on_real_data_if_cached():
    if not S.R199DS.exists() or not (S.CACHE / "base2x.parquet").exists() or not (S.CACHE / "newfeat_all.parquet").exists():
        pytest.skip("cache not here")
    raw = S.load_raw()
    tr = S.load_trades(raw)
    j = tr[tr.ri >= 0]
    assert len(j) / len(tr) > 0.75                                     # BANKNIFTY is not in R72's raw dataset
    assert (tr[tr.und == "BANKNIFTY"].ri < 0).all()
    r = raw.iloc[j.ri.values]
    for k in S.KEY:
        assert (r[k].values == j[k].values).all()
    assert (r.strike_itm1.values == j.strike.values).mean() > 0.99      # the app's 1-ITM strike


# ------------------------------------------------------------------------------------------------ folds
def test_cutoff_is_fifth_trading_day_before():
    cal = _days()
    start = date(2025, 4, 1)
    cut = S.cutoff(cal, start)
    before = [d for d in cal if d < start]
    assert cut == before[-5] and sum(1 for d in cal if cut <= d < start) == 5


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
                idx2 = S.train_rows(raw, tr, ylab, ts, lab, cut, exclude=(lo, hi))
                dd = raw.day.values[idx2]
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
        assert exclude[0] <= lo and exclude[1] >= hi                # +/- 5 trading days around the group (clipped at the ends)
        assert exclude[0] < lo or lo == min(raw.day)
    for m in S.MODELS:
        assert np.isfinite(r["oof"][m]).all()


# ------------------------------------------------------------------------------------------------ permutation
@pytest.mark.parametrize("ts,lab", [("raw", "r15"), ("app", "app"), ("raw", "app")])
def test_block_predictions_unchanged_when_block_labels_permuted(ts, lab):
    raw, tr = synth()
    X = S.design(raw)
    cal = S.calendar(raw.day)
    blk = "T2"
    a = S.block_fit(raw, X, tr, S.raw_labels(raw), cal, ts, lab, blk, **FAST)
    lo, _ = S.BLOCKS[blk]
    cut = S.cutoff(cal, lo)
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
    raw, tr = synth()
    X = S.design(raw)
    f = S.Fitted(X[:200], (raw.f_brk_atr.values[:200] > 0).astype(float), raw.day.values[:200], small=True, **FAST)
    full = f.predict(X[200:260])["ens"]
    one = np.array([f.predict(X[200 + k:201 + k])["ens"][0] for k in range(60)])
    assert np.allclose(full, one)


# ------------------------------------------------------------------------------------------------ thresholds
def test_choose_skip_q_reads_training_rows_only_and_targets_win_rate():
    rng = np.random.default_rng(1)
    oof = rng.normal(size=400)
    net = np.where(oof + rng.normal(size=400) * 0.5 > -0.2, 100.0, -100.0)
    q, cut, met = S.choose_skip_q(oof, net, np.array([]))
    kept = net[oof >= cut]
    assert met and (kept > 0).mean() >= max((net > 0).mean(), 0.60)
    assert q == min(x for x in S.QS if (net[oof >= np.quantile(oof, x)] > 0).mean() >= max((net > 0).mean(), 0.6))
    # a target no q can reach: the best training win rate, flagged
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
                fits[f"{ts}|{lab}|{blk}"] = dict(
                    cut=cut, groups=S.oof_groups(list(trn.day)), test_i=j.i.values, n_train=len(trn),
                    test_scores={m: rng.normal(size=len(j)) for m in S.MODELS}, train_i=trn.i.values,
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


def test_lots_and_block_eval():
    s = np.array([np.nan, 0.1, 0.5, 0.9])
    assert list(S.lots_for("skip", s, 0.4)) == [1, 0, 1, 1]
    assert list(S.lots_for("size", s, 0.4)) == [2, 1, 2, 2]
    net = np.array([100.0, -50.0, -10.0, 30.0])
    e = S.block_eval(net, S.lots_for("size", s, 0.4), "size")
    assert e["win"] == min(0.5, 2 / 3) and e["net"] == 200 - 50 - 20 + 60 and e["avg_lots"] == 7 / 4
    e = S.block_eval(net, S.lots_for("skip", s, 0.4), "skip")
    assert e["trades"] == 3 and e["win"] == pytest.approx(2 / 3) and e["net"] == 120


def test_fast_auc_matches_r197():
    rng = np.random.default_rng(3)
    y = (rng.random(300) > 0.5).astype(float)
    s = np.round(rng.normal(size=300) + y * 0.3, 1)                    # ties included
    assert S.fast_auc(y, s) == pytest.approx(S.NN.auc(y, s))


def test_tb_label_is_r72_own_exit_x4():
    raw, _ = synth()
    raw.loc[:5, "ref_x4_2x_itm1"] = np.nan
    y = S.raw_labels(raw)["tb"]
    exp = np.where(raw.ref_x4_2x_itm1.notna(), raw.ref_x4_2x_itm1 > 0, raw.ref_x4_2x > 0).astype(float)
    assert np.array_equal(y, exp)


# ------------------------------------------------------------------------------------------------ R200's named rows
def test_r200_block_trains_only_before_cutoff_and_ignores_block_labels(monkeypatch):
    raw, tr = synth()
    cal = S.calendar(raw.day)
    seen = []

    def fake(df, spec, tr_all, te):          # a deterministic score from the inputs only, recording the training rows
        seen.append((spec.id, tr_all.copy(), te.copy()))
        x = df["f_brk_atr"].astype(float).values
        return x[tr_all], x[te]

    monkeypatch.setattr(S.R200, "fold_scores", fake)
    r = S.r200_block(raw, cal, "T2")
    cut = S.cutoff(cal, S.BLOCKS["T2"][0])
    assert {s for s, _, _ in seen} == set(S.R200_MEMBERS)
    for _, tra, te in seen:
        assert (raw.day.values[tra] < cut).all() and (raw.day.values[te] >= cut).all()
    assert np.isnan(r["pct"][raw.day.values < cut]).all() and np.isfinite(r["pct"][raw.day.values >= cut]).all()
    raw2 = raw.copy()
    late = (raw2.day >= cut).values
    for c in LABEL_COLS + ("mfe60", "mae60"):
        raw2.loc[late, c] = np.random.default_rng(9).permutation(raw2.loc[late, c].values)
    r2 = S.r200_block(raw2, cal, "T2")
    assert np.allclose(r["pct"], r2["pct"], equal_nan=True)


def test_r200_variant_lots():
    raw, tr = synth()
    pct = np.linspace(0, 1, len(raw))
    r2 = {b: dict(pct=pct, cut=S.cutoff(S.calendar(raw.day), lo)) for b, (lo, _) in S.BLOCKS.items()}
    per = S.r200_variant(tr, r2, 1 / 3)
    for blk in S.BLOCKS:
        m = S._block_mask(tr, blk)
        ri = tr.ri.values[m]
        exp = np.where(ri < 0, 2.0, np.where(pct[np.maximum(ri, 0)] < 1 / 3, 1.0, 2.0))
        assert np.array_equal(per[blk]["lots"], exp)
