"""Tests for R211 family G (PREREG_G.md; mirrors R209 G's tests): the join, the folds' embargo, the gates' keep rule (a missing feature is
taken), the train-only threshold and best-8 choice (unchanged when a block's labels, or every row from the cut-off on, are
scrambled), the look-ahead scramble of a gate decision, and R200's own scramble test of the new causal features used here.

    python3 -m pytest research/hunt/r211_r72_enhance/G/test_r211g.py -q

Tests on the cached trades (~/.cache/iraalgo/r211/G) are skipped only where they do not exist. Plain-English notes, 1 Dec 2026.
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
import r211gdata as GD  # noqa: E402
import r211gsearch as GS  # noqa: E402
from research.validation import robust as RB  # noqa: E402

R200T = HERE.parents[1] / "r200_overnight" / "r51"
R200T72 = HERE.parents[1] / "r200_overnight" / "r72"


def _synthetic(n_days: int = 520, seed: int = 0) -> pd.DataFrame:
    """Trades on weekdays from 20 Nov 2024 to past 13 Nov 2026, a few a day, with every gate column."""
    rng = np.random.default_rng(seed)
    days, d = [], date(2024, 11, 20)
    while d <= date(2026, 11, 13):
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    rows = []
    for dd in days:
        for k in range(rng.integers(1, 5)):
            rows.append(dict(day=dd, er=5 + 25 * k, er_sig=5 + 25 * k, und=GS.UNDS[rng.integers(0, 5)],
                             side="C" if rng.random() < 0.5 else "P"))
    df = pd.DataFrame(rows)
    n = len(df)
    for f in GS.QFEATS:
        x = rng.normal(size=n)
        x[rng.random(n) < 0.05] = np.nan
        df[f] = x
    df["f_breadth5"] = rng.integers(4, 6, n).astype(float)
    df["f_breadth15"] = rng.integers(4, 6, n).astype(float)
    df["b_both"] = np.minimum(df["f_breadth5"], df["f_breadth15"])
    df["ch_atr"] = rng.uniform(1, 8, n)
    df["n72_same_today"] = rng.integers(0, 3, n).astype(float)
    df["n72_all_today"] = rng.integers(0, 9, n).astype(float)
    df["f_gap"] = rng.normal(0, 0.004, n)
    df["f_prev_range"] = rng.uniform(0.004, 0.02, n)
    df["f_vix"] = rng.uniform(10, 25, n)
    df["f_wick"] = rng.uniform(0, 1, n)
    df["f_brk_atr"] = rng.exponential(1.0, n)
    df["f_dte"] = rng.integers(1, 20, n).astype(float)
    df["f_monthly"] = (rng.random(n) < 0.3).astype(float)
    df["n_same_today"] = rng.integers(0, 4, n).astype(float)
    df["net2"] = rng.normal(100, 1500, n) + 400 * np.nan_to_num(df["f_ret15"].to_numpy())
    df["net"] = df["net2"] + 60
    df["net2t"] = df["net2"] + 30
    return df.sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)


# ------------------------------------------------------------------------------------------------ the join
def test_join_frames_keys_rate_and_missing():
    tr = pd.DataFrame(dict(und=["NIFTY", "NIFTY", "SENSEX"], day=["2025-01-02", "2025-01-02", "2025-01-03"],
                           er=[5, 30, 5], er_sig=[5, 30, 5], side=["C", "P", "C"], strike=[100.0, 200.0, 300.0],
                           net=[1.0, 2.0, 3.0]))
    nf = pd.DataFrame(dict(und=["NIFTY", "NIFTY", "NIFTY"], day=pd.to_datetime(["2025-01-02"] * 3), er=[5, 30, 30],
                           side=["C", "C", "P"], f_wick=[0.1, 0.2, 0.3], f_atm_iv=[1.0, np.nan, 2.0], ch_atr=[1.0, 2.0, 3.0]))
    j, rep = GD.join_frames(tr, nf)
    assert len(j) == 3 and rep["joined"] == 2 and rep["join_rate"] == round(2 / 3, 4)
    assert list(j["f_wick"].round(3).fillna(-1)) == [0.1, 0.3, -1]      # (NIFTY, 30, P) takes the P row, not the C row
    assert rep["chain_joined"] == 2 and rep["bar_feats"] == 2
    assert list(j["net"]) == [1.0, 2.0, 3.0]                            # order and rows kept
    assert list(j["n72_same_today"]) == [0.0, 1.0, 0.0] and list(j["n72_all_today"]) == [0.0, 1.0, 0.0]


def test_app_counts_only_earlier_entries_and_scramble():
    """A row's counts read only the app's trades of the same day with an earlier entry row: rows after it (later the same
    day, or later days) can be changed or dropped without moving it; a same-minute trade does not count."""
    tr = pd.DataFrame(dict(day=["2025-01-02"] * 5 + ["2025-01-03"], und=["NIFTY", "NIFTY", "SENSEX", "NIFTY", "NIFTY", "NIFTY"],
                           er=[5, 30, 30, 100, 200, 5]))
    c = GD.app_counts(tr)
    assert list(c["n72_same_today"]) == [0, 1, 0, 2, 3, 0] and list(c["n72_all_today"]) == [0, 1, 1, 3, 4, 0]
    rng = np.random.default_rng(4)
    for k in range(len(tr)):
        later = (tr["day"] > tr["day"][k]) | ((tr["day"] == tr["day"][k]) & (tr["er"] > tr["er"][k]))
        t2 = pd.concat([tr[~later], tr[later].assign(und=rng.choice(GS.UNDS, int(later.sum())))]).sort_index()
        t3 = tr[~later]
        assert GD.app_counts(t2).loc[k].tolist() == c.loc[k].tolist() == GD.app_counts(t3).loc[k].tolist()


def test_bar_of_day_is_the_bar_that_closed_before_the_fill():
    # bar k spans minutes 5k..5k+4 after 09:15; the fill (er_sig) is the next row, 5(k + 1)
    assert GD.bar_of_day(5) == 0 and GD.bar_of_day(270) == 53 and GD.bar_of_day(355) == 70
    for k in range(75):
        er = 5 * (k + 1)
        assert GD.bar_of_day(er) == k and 5 * GD.bar_of_day(er) + 4 == er - 1     # its close minute = the signal minute


@pytest.mark.skipif(not GD.TRADES.exists() or not GD.R202.exists(), reason="cached trades not built")
def test_join_on_cached_trades_matches_r202():
    j = pd.read_parquet(GD.TRADES)
    old = json.loads(GD.R202.read_text())["R72"]
    assert len(j) == len(old)
    assert np.allclose(j["net"].to_numpy(), [t["net"] for t in old])
    assert list(j["und"]) == [t["und"] for t in old]
    assert j["_in_ds"].all()
    assert j["f_brk_atr"].notna().all() and j["ch_atr"].notna().all()
    assert set(j["f_breadth5"].unique()) <= {4.0, 5.0}                 # R72 needs 4 of the 5 indices
    hit = j[j["f_atm_iv"].notna()]
    assert (hit["und"] != "BANKNIFTY").all()                            # no BANKNIFTY option table: chain gates take it
    par = json.loads((GD.CACHE / "feats_parity.json").read_text())
    assert par["matched_r199"] > 5000 and all(v == 0.0 for v in par["max_abs_diff"].values())
    assert j["net2"].notna().all() and j["net2t"].notna().all()
    # SLIP2 costs more than the ticks-only 2x in total (not trade by trade: its wider lock padding can change the exit)
    assert j["net2"].sum() < j["net2t"].sum() < j["net"].sum()


# ------------------------------------------------------------------------------------------------ folds and gates
def test_folds_embargo_and_start():
    df = _synthetic()
    F = GS.folds(df["day"])
    cal = sorted(set(df["day"]))
    for b, lo, hi in GS.BLOCKS:
        tr, te = F[b]
        before = [x for x in cal if x < lo]
        assert df.loc[tr, "day"].max() < before[-GS.EMBARGO]
        assert df.loc[tr, "day"].max() == before[-GS.EMBARGO - 1]
        assert df.loc[tr, "day"].min() >= GS.START
        assert df.loc[te, "day"].min() >= lo and df.loc[te, "day"].max() <= hi
        assert not (tr & te).any()


def test_keep_rule_missing_is_taken_and_ops():
    df = pd.DataFrame(dict(x=[1.0, 2.0, np.nan, 3.0], und=["NIFTY", "SENSEX", "NIFTY", "BANKNIFTY"], side=list("CPCP")))
    g = dict(kind="fix", col="x", op="ge", v=2.0)
    assert list(GS.keep(g, df, 2.0)) == [False, True, True, True]
    assert list(GS.keep(dict(g, op="lt"), df, 2.0)) == [True, False, True, False]
    assert list(GS.keep(dict(g, op="le"), df, 2.0)) == [True, True, True, False]
    assert list(GS.keep(dict(kind="und_in", col="und"), df, "NIFTY")) == [True, False, True, False]
    assert list(GS.keep(dict(kind="und_out", col="und"), df, "NIFTY")) == [False, True, False, True]
    assert list(GS.keep(dict(kind="side", col="side"), df, "P")) == [False, True, False, True]


def test_singles_ids_unique_and_count():
    s = GS.singles()
    assert len({g["id"] for g in s}) == len(s) == 53 * 2 * 5 + 97


def _scrambled_from(df, mask, seed=7):
    """Rows in `mask`: nets shuffled and every feature replaced by noise."""
    rng = np.random.default_rng(seed)
    d = df.copy()
    idx = np.flatnonzero(mask)
    for c in ("net2", "net", "net2t"):
        d.loc[idx, c] = rng.normal(0, 5000, len(idx))
    for f in set(GS.QFEATS) | {"f_vix", "f_wick", "f_brk_atr", "f_dte", "n_same_today", "f_monthly", "f_breadth5",
                               "f_breadth15", "b_both", "ch_atr", "n72_same_today", "n72_all_today", "f_gap", "f_prev_range"}:
        d.loc[idx, f] = rng.normal(size=len(idx)) * 10
    return d


def test_train_only_thresholds_and_choice_unchanged_when_block_labels_scrambled():
    df = _synthetic()
    F = GS.folds(df["day"])
    gates = GS.singles()
    ch0 = GS.choose(df, F, gates)
    for b, (tr, te) in F.items():
        # (a) the block's labels scrambled (permuted within the block)
        d1 = df.copy()
        rng = np.random.default_rng(11)
        d1.loc[te, "net2"] = rng.permutation(d1.loc[te, "net2"].to_numpy())
        # (b) every row from the training cut-off on scrambled (labels and features)
        d2 = _scrambled_from(df, ~tr)
        for d in (d1, d2):
            for g in gates:
                a, c = GS.threshold(g, df[tr]), GS.threshold(g, d[tr])
                assert (a == c) or (isinstance(a, float) and np.isnan(a) and np.isnan(c))
            ch = GS.choose(d, {b: F[b]}, gates)
            assert ch[b] == ch0[b]


def test_gate_decision_lookahead_scramble_guard():
    """A gate's decision for row t reads only row t's feature and thresholds from rows before the cut (<= t): scrambling
    every row after t leaves it unchanged."""
    rng = np.random.default_rng(5)
    data = rng.normal(size=(300, 1))
    cut = 120

    def fn(arr, t):
        thr = float(np.quantile(arr[:cut, 0], 0.5))
        return [float(arr[t, 0] >= thr), thr]

    for t in (cut, 150, 299):
        assert RB.scramble_guard(fn, data, t)

    def leaky(arr, t):                                    # reads the whole column: the guard must catch it
        thr = float(np.quantile(arr[:, 0], 0.5))
        return [float(arr[t, 0] >= thr), thr]
    assert not RB.scramble_guard(leaky, data, 150)


def test_evaluate_baseline_and_goal_logic():
    df = _synthetic()
    F = GS.folds(df["day"])
    te = np.zeros(len(df), bool)
    for _, t in F.values():
        te |= t
    bd = RB.day_pnl(df.loc[te, "net2"], df.loc[te, "day"])
    e = GS.evaluate(df, F, {b: [] for b in F}, bd)["row"]
    assert e["n"] == int(te.sum()) and not e["goal"] and e["p"] == 1.0
    # a gate that keeps only the winning trades of every block meets the goal when win >= 60%
    df2 = df.copy()
    df2["oracle"] = (df2["net2"] > 0).astype(float)
    g = dict(id="o", kind="fix", col="oracle", op="ge", v=1.0)
    e2 = GS.evaluate(df2, F, {b: [g] for b in F}, bd)["row"]
    assert e2["goal"] and e2["win"] == 1.0 and e2["p"] < 0.01


def test_r200_new_features_pass_the_lookahead_scramble():
    """R200's own scramble test of every new causal feature (n_same_today, since_same, ch_atr, twap_dist, ...) and every
    R199 feature used as a gate here."""
    sys.path.insert(0, str(R200T))
    sys.path.insert(0, str(HERE.parents[1] / "r199_ml_signals" / "data"))
    try:
        import test_r51 as T51
    except Exception as e:                                  # noqa: BLE001
        pytest.skip(f"R200 test module not importable: {e}")
    T51.test_lookahead_guard_r199_and_new_features()
    T51.test_new_features_values()


def test_r200_r72_features_pass_the_lookahead_scramble():
    """R200's R72 scramble tests of the nf_* features (lake minutes, candidate counts, history percentiles)."""
    sys.path.insert(0, str(R200T72))
    try:
        import test_r200 as T72
    except Exception as e:                                  # noqa: BLE001
        pytest.skip(f"R200 R72 test module not importable: {e}")
    for t in (4, 10, 37, 200, 354):
        for u in ("NIFTY", "BANKNIFTY", "SENSEX"):
            T72.test_lake_row_scramble(t, u)
    T72.test_candidate_features_scramble()
    T72.test_history_features_scramble()


@pytest.mark.skipif(not (HERE / "registry.csv").exists(), reason="search not run")
def test_registry_outputs_consistent():
    r = pd.read_csv(HERE / "registry.csv")
    res = json.loads((HERE / "results.json").read_text())
    assert res["variants"] == int((r.family != "base").sum())
    assert res["meeting_goal"] == int(((r.family != "base") & r.goal).sum())
    nets = [x["net2"] for x in res["top20"]]
    assert nets == sorted(nets, reverse=True) and all(x["goal"] for x in res["top20"])
    rec = json.loads((HERE / "recipes.json").read_text())
    for b in ("T1", "T2", "T3"):
        assert len(rec["per_block_choice"][b]["best8"]) == GS.TOP
        assert len(rec["per_block_choice"][b]["pairs"]) == 28
