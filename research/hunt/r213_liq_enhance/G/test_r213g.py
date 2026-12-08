"""Tests for R213 family G (PREREG_G.md; mirrors R211 G's tests): the join, the app counts, the cross counts, the folds'
embargo, the gates' keep rule (a missing feature is taken), the train-only threshold and best-8 choice (unchanged when a
block's labels, or every row from the cut-off on, are scrambled), the look-ahead scramble of a gate decision, of the app
counts, of the cross counts and of R200's row features, and R199's / R200's own scramble tests of the features used here.

    python3 -m pytest research/hunt/r213_liq_enhance/G/test_r213g.py -q

Tests on the cached trades (~/.cache/iraalgo/r213/G) are skipped only where they do not exist. Plain-English notes, 1 Dec 2026.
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
import r213gdata as GD  # noqa: E402
import r213gsearch as GS  # noqa: E402
from research.validation import robust as RB  # noqa: E402

HUNT = HERE.parents[1]
FIXCOLS = {"vix", "vix_chg", "er", "dte", "breadth5", "breadth15", "opp_wick", "break_atr", "sweep_atr", "ret5_dir",
           "ret15_dir", "ret60_dir", "nliq_same_today", "nliq_all_today", "liq_prior_same", "gap_dir", "prev_range",
           "htf_agree", "subbar_against_first"}


def _synthetic(seed: int = 0) -> pd.DataFrame:
    """Trades on weekdays from 20 Nov 2024 to past 13 Nov 2026, a few a day, with every gate column."""
    rng = np.random.default_rng(seed)
    days, d = [], date(2024, 11, 20)
    while d <= date(2026, 11, 13):
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    rows = []
    for dd in days:
        for k in range(rng.integers(1, 4)):
            u, m = GS.BOOKS[rng.integers(0, len(GS.BOOKS))]
            rows.append(dict(day=dd, er=5 + 25 * k, und=u, book=m, side="C" if rng.random() < 0.5 else "P"))
    df = pd.DataFrame(rows)
    n = len(df)
    for f in set(GS.QFEATS) | (FIXCOLS - {"er"}):
        x = rng.normal(size=n)
        x[rng.random(n) < 0.05] = np.nan
        df[f] = x
    df["vix"] = rng.uniform(10, 25, n)
    df["breadth5"] = rng.integers(1, 6, n).astype(float)
    df["opp_wick"] = rng.uniform(0, 1, n)
    df["net2"] = rng.normal(100, 1500, n) + 400 * np.nan_to_num(df["ret15_dir"].to_numpy())
    df["net"] = df["net2"] + 60
    df["net2t"] = df["net2"] + 30
    df["net2_2"] = 2 * df["net2"] - 20
    return df.sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)


# ------------------------------------------------------------------------------------------------ join and counts
def test_join_frames_keys_book_side_and_missing():
    tr = pd.DataFrame(dict(und=["BANKNIFTY", "BANKNIFTY", "FINNIFTY"], day=["2025-01-02", "2025-01-02", "2025-01-03"],
                           book=[5, 15, 5], er=[30, 30, 5], side=["C", "P", "C"], strike=[1.0, 2.0, 3.0],
                           net=[1.0, 2.0, 3.0]))
    ft = pd.DataFrame(dict(und=["BANKNIFTY"] * 3, day=pd.to_datetime(["2025-01-02"] * 3), book=["BN5", "BN15", "BN15"],
                           minutes=[5, 15, 15], entry_row=[30, 30, 30], side=[1, 1, -1], opp_wick=[0.1, 0.2, 0.3],
                           atm_iv=[1.0, np.nan, 2.0], pool_found=[1.0, 1.0, 1.0], strike=[9.0, 9.0, 9.0]))
    j, rep = GD.join_frames(tr, ft)
    assert len(j) == 3 and rep["joined"] == 2
    assert list(j["opp_wick"].round(3).fillna(-1)) == [0.1, 0.3, -1]     # (BN15, 30, P) takes the put row of the 15 book
    assert list(j["strike"]) == [1.0, 2.0, 3.0] and list(j["net"]) == [1.0, 2.0, 3.0]   # the trade's own fields kept
    assert list(j["nliq_same_today"]) == [0.0, 0.0, 0.0] and list(j["nliq_all_today"]) == [0.0, 0.0, 0.0]


def test_app_counts_only_earlier_entries_and_scramble():
    tr = pd.DataFrame(dict(day=["2025-01-02"] * 5 + ["2025-01-03"],
                           und=["BANKNIFTY", "BANKNIFTY", "FINNIFTY", "BANKNIFTY", "BANKNIFTY", "BANKNIFTY"],
                           er=[5, 30, 30, 100, 200, 5]))
    c = GD.app_counts(tr)
    assert list(c["nliq_same_today"]) == [0, 1, 0, 2, 3, 0] and list(c["nliq_all_today"]) == [0, 1, 1, 3, 4, 0]
    rng = np.random.default_rng(4)
    for k in range(len(tr)):
        later = (tr["day"] > tr["day"][k]) | ((tr["day"] == tr["day"][k]) & (tr["er"] > tr["er"][k]))
        t2 = pd.concat([tr[~later], tr[later].assign(und=rng.choice(GS.UNDS, int(later.sum())))]).sort_index()
        assert GD.app_counts(t2).loc[k].tolist() == c.loc[k].tolist() == GD.app_counts(tr[~later]).loc[k].tolist()


def _sigs(seed=1, n=40):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(dict(day=pd.to_datetime(["2025-02-03"] * n), und=rng.choice(GS.UNDS + ("NIFTY",), n),
                             signal_minute=np.sort(rng.integers(560, 860, n)), side=rng.choice([1, -1], n)))


def test_cross_counts_values_and_ignore_later_signals():
    df = pd.DataFrame(dict(day=pd.to_datetime(["2025-02-03"] * 4), und=["BANKNIFTY", "FINNIFTY", "BANKNIFTY", "MIDCPNIFTY"],
                           signal_minute=[600, 600, 620, 700], side=[1, 1, -1, 1]))
    r72 = pd.DataFrame(dict(day=pd.to_datetime(["2025-02-03"] * 3), t=[40, 60, 160], f_side=["C", "P", "C"]))
    c = GD.cross_counts(df, r72)            # R72 bar closes at 09:15 + t + 1 = 596, 616, 716
    assert c.loc[0].tolist() == [1, 0, 1, 0, 1, 0]       # FINNIFTY same minute counts; itself does not
    assert c.loc[2].tolist() == [0, 1, 0, 2, 1, 1]
    assert c.loc[3].tolist() == [2, 1, 0, 0, 0, 0]       # 600 is not in (670, 700]
    # scramble: every signal closing after row k's close (and every later R72 break) changed or dropped
    s = _sigs()
    r = pd.DataFrame(dict(day=pd.to_datetime(["2025-02-03"] * 30), t=np.sort(np.random.default_rng(2).integers(0, 300, 30)),
                          f_side=np.random.default_rng(3).choice(["C", "P"], 30)))
    base = GD.cross_counts(s, r)
    rng = np.random.default_rng(9)
    for k in range(len(s)):
        done = s["signal_minute"][k]
        later = s["signal_minute"] > done
        s2 = s.copy()
        s2.loc[later, "side"] = rng.choice([1, -1], int(later.sum()))
        s2.loc[later, "und"] = rng.choice(GS.UNDS, int(later.sum()))
        r2 = r[(9 * 60 + 15 + r["t"] + 1) <= done]
        assert GD.cross_counts(s2, r2).loc[k].tolist() == base.loc[k].tolist()
        assert GD.cross_counts(s[~later], r2).loc[k].tolist() == base.loc[k].tolist()


def test_vix_regime_reads_only_earlier_sessions():
    days = pd.date_range("2025-01-01", periods=40, freq="B")
    vc = pd.Series(np.arange(40, dtype=float) + 10, index=days)
    df = pd.DataFrame(dict(day=[days[30]], vix=[20.0]))
    v = GD.vix_regime(df, vc).iloc[0]
    assert v == pytest.approx(20.0 / np.median(np.arange(10, 30) + 10))
    vc2 = vc.copy()
    vc2.iloc[30:] = 999.0                    # today and later closes scrambled
    assert GD.vix_regime(df, vc2).iloc[0] == v


def test_r200_row_features_lookahead_scramble():
    """sweep_atr / target_atr read only the signal bar, its level, target and ATR: outcome columns are never read."""
    sys.path.insert(0, str(HUNT / "r200_overnight" / "liq"))
    import r200feat as RF
    df = pd.DataFrame(dict(side=[1, -1], sig_c=[100.0, 100.0], sig_h=[101.0, 100.5], sig_l=[99.0, 98.0],
                           book_atr_pct=[0.01, 0.01], level=[100.5, 98.5], target=[102.0, np.nan]))
    a = RF.row_features(df)
    assert a["sweep_atr"].round(6).tolist() == [0.5, 0.5] and a["no_target"].tolist() == [0.0, 1.0]
    b = RF.row_features(df.assign(app_net_2x=[1e9, -1e9], ret60=[5.0, -5.0], mfe60=[9.0, 9.0]))
    pd.testing.assert_frame_equal(a, b)


# ------------------------------------------------------------------------------------------------ folds and gates
def test_folds_embargo_and_start():
    df = _synthetic()
    F = GS.folds(df["day"])
    cal = sorted(set(df["day"]))
    for b, lo, hi in GS.BLOCKS:
        tr, te = F[b]
        before = [x for x in cal if x < lo]
        assert df.loc[tr, "day"].max() == before[-GS.EMBARGO - 1]
        assert df.loc[tr, "day"].min() >= GS.START
        assert df.loc[te, "day"].min() >= lo and df.loc[te, "day"].max() <= hi
        assert not (tr & te).any()


def test_keep_rule_missing_is_taken_and_ops():
    df = pd.DataFrame(dict(x=[1.0, 2.0, np.nan, 3.0], und=["BANKNIFTY", "FINNIFTY", "BANKNIFTY", "MIDCPNIFTY"],
                           book=[5, 30, 15, 5], side=list("CPCP")))
    g = dict(kind="fix", col="x", op="ge", v=2.0)
    assert list(GS.keep(g, df, 2.0)) == [False, True, True, True]
    assert list(GS.keep(dict(g, op="lt"), df, 2.0)) == [True, False, True, False]
    assert list(GS.keep(dict(g, op="le"), df, 2.0)) == [True, True, True, False]
    assert list(GS.keep(dict(kind="und_in", col="und"), df, "BANKNIFTY")) == [True, False, True, False]
    assert list(GS.keep(dict(kind="und_out", col="und"), df, "BANKNIFTY")) == [False, True, False, True]
    assert list(GS.keep(dict(kind="book_in", col="book"), df, ("BANKNIFTY", 5))) == [True, False, False, False]
    assert list(GS.keep(dict(kind="book_out", col="book"), df, ("BANKNIFTY", 5))) == [False, True, True, True]
    assert list(GS.keep(dict(kind="side", col="side"), df, "P")) == [False, True, False, True]


def test_singles_ids_unique_and_count():
    s = GS.singles()
    assert len({g["id"] for g in s}) == len(s) == 45 * 2 * 5 + 113 + 20 == 583


def _scrambled_from(df, mask, seed=7):
    rng = np.random.default_rng(seed)
    d = df.copy()
    idx = np.flatnonzero(mask)
    for c in ("net2", "net", "net2t", "net2_2"):
        d.loc[idx, c] = rng.normal(0, 5000, len(idx))
    for f in set(GS.QFEATS) | (FIXCOLS - {"er"}):
        d.loc[idx, f] = rng.normal(size=len(idx)) * 10
    return d


def test_train_only_thresholds_and_choice_unchanged_when_block_labels_scrambled():
    df = _synthetic()
    F = GS.folds(df["day"])
    gates = GS.singles()
    ch0 = GS.choose(df, F, gates)
    for b, (tr, te) in F.items():
        d1 = df.copy()
        d1.loc[te, "net2"] = np.random.default_rng(11).permutation(d1.loc[te, "net2"].to_numpy())
        d2 = _scrambled_from(df, ~tr)
        for d in (d1, d2):
            for g in gates:
                a, c = GS.threshold(g, df[tr]), GS.threshold(g, d[tr])
                assert (a == c) or (isinstance(a, float) and np.isnan(a) and np.isnan(c))
            assert GS.choose(d, {b: F[b]}, gates)[b] == ch0[b]


def test_gate_decision_lookahead_scramble_guard():
    rng = np.random.default_rng(5)
    data = rng.normal(size=(300, 1))
    cut = 120

    def fn(arr, t):
        thr = float(np.quantile(arr[:cut, 0], 0.5))
        return [float(arr[t, 0] >= thr), thr]

    for t in (cut, 150, 299):
        assert RB.scramble_guard(fn, data, t)

    def leaky(arr, t):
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
    bd2 = RB.day_pnl(df.loc[te, "net2_2"], df.loc[te, "day"])
    e = GS.evaluate(df, F, {b: [] for b in F}, bd, bd2)["row"]
    assert e["n"] == int(te.sum()) and not e["goal"] and e["p"] == 1.0 and e["p_2l"] == 1.0
    df2 = df.copy()
    df2["oracle"] = (df2["net2"] > 0).astype(float)
    g = dict(id="o", kind="fix", col="oracle", op="ge", v=1.0)
    e2 = GS.evaluate(df2, F, {b: [g] for b in F}, bd, bd2)["row"]
    assert e2["goal"] and e2["win"] == 1.0 and e2["p"] < 0.01


# ------------------------------------------------------------------------------------------------ upstream scramble tests
def test_r199_liquidity_features_pass_the_lookahead_scramble():
    sys.path.insert(0, str(HUNT / "r199_ml_signals" / "data"))
    try:
        import test_liqdata as T
    except Exception as e:                                  # noqa: BLE001
        pytest.skip(f"R199 test module not importable: {e}")
    for t in (14, 59, 200):
        for tf in (5, 15):
            for side in (1, -1):
                T.test_lookahead_guard_every_feature(t, tf, side)
    T.test_guard_sees_the_past()
    T.test_htf_agree_uses_completed_bars_only()
    T.test_breadth_and_book_atr()


def test_r200_pool_and_cross_features_ignore_later_minutes():
    sys.path.insert(0, str(HUNT / "r200_overnight" / "liq"))
    try:
        import test_r200liq as T
    except Exception as e:                                  # noqa: BLE001
        pytest.skip(f"R200 test module not importable: {e}")
    T.test_pool_facts_ignore_later_minutes()
    T.test_ones_for_stops_at_t()
    T.test_row_features_ignore_labels()
    T.test_cross_features_ignore_later_signals()


# ------------------------------------------------------------------------------------------------ cached outputs
@pytest.mark.skipif(not GD.TRADES.exists() or not GD.R202.exists(), reason="cached trades not built")
def test_cached_trades_match_r202_and_r212():
    j = pd.read_parquet(GD.TRADES)
    old = json.loads(GD.R202.read_text())["LIQ"]
    assert len(j) == len(old) == 1296
    assert np.allclose(j["net"].to_numpy(), [t["net"] for t in old])
    assert list(j["und"]) == [t["und"] for t in old] and list(j["er"]) == [t["er"] for t in old]
    assert abs(j["net2"].sum() - GD.R212_LIQ_2X) <= 1
    assert j["net2"].notna().all() and j["net2_2"].notna().all() and j["net2t"].notna().all()
    assert j["_in_ds"].mean() > 0.98
    assert j["net2"].sum() < j["net2t"].sum() < j["net"].sum()


@pytest.mark.skipif(not (HERE / "registry.csv").exists(), reason="search not run")
def test_registry_outputs_consistent():
    r = pd.read_csv(HERE / "registry.csv")
    res = json.loads((HERE / "results.json").read_text())
    assert res["variants"] == int((r.family != "base").sum())
    assert res["meeting_goal"] == int(((r.family != "base") & r.goal).sum())
    assert all(x["goal"] for x in res["top20"])
    rec = json.loads((HERE / "recipes.json").read_text())
    for b in ("T1", "T2", "T3"):
        assert len(rec["per_block_choice"][b]["best8"]) == GS.TOP
        assert len(rec["per_block_choice"][b]["pairs"]) == 28
    b = r[r.family == "base"].iloc[0]
    assert b["T1_n"] + b["T2_n"] + b["T3_n"] == b["n"]
