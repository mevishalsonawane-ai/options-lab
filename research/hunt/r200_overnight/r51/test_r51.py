"""Tests for R200's R51 dataset and search (PREREG.md Amendment D): R51's break rule, the look-ahead guard (scramble every
minute after the signal: every R199 feature and every new feature is unchanged), labels that read only minutes after the
entry, the search loader's 2026 guard, and parity / schema on the built data.

    python3 -m pytest research/hunt/r200_overnight/r51/test_r51.py -q

Tests on the built dataset (~/.cache/iraalgo/r200) are skipped only where it does not exist. Plain-English notes, 30 Nov 2026.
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
import r51data as D  # noqa: E402
import r51feat as NF  # noqa: E402
import r51search as S  # noqa: E402
import test_r72data as T72  # noqa: E402  (R199's synthetic market, chain and scramble helpers)

same = T72.same


def _span(mins):
    days = sorted({int(x) for x in mins["NIFTY"][0]})
    return days, date.fromordinal(days[0]), date.fromordinal(days[-1])


def test_r51_break_is_the_apps_donchian_rule():
    """Every candidate's bar closes beyond the previous 20 bars' extreme (DonchianArm.sideAt), every such bar inside
    09:20 - 15:10 is a candidate (no walk, no caps), on all five indices."""
    mins = T72._market(n_days=6)
    days, first, last = _span(mins)
    cands = D.breaks(mins, first, last)
    assert len(cands) > 20
    import r196rules as RB
    found = {(c["und"], c["day"], c["er"], c["side"]) for c in cands}
    want = set()
    for u in D.UNDS:
        d, b, o, h, l, c = RB.bars5(*mins[u])
        for i in range(20, len(c)):
            s = 1 if c[i] > h[i - 20:i].max() else (-1 if c[i] < l[i - 20:i].min() else 0)
            er = 5 * (int(b[i]) + 1)
            if s and 5 <= er <= 355:
                want.add((u, int(d[i]), er, "C" if s > 0 else "P"))
    assert found == want
    assert {c["und"] for c in cands} == set(D.UNDS)


def test_lookahead_guard_r199_and_new_features():
    """Scramble every index / VIX minute and chain row after the signal minute: the break is still found and every R199
    feature and every new feature (r51feat.NEW) is unchanged."""
    mins = T72._market(n_days=6)
    days, first, last = _span(mins)
    cands = D.breaks(mins, first, last)
    panel, U = NF.build_panel(mins)
    expiries = np.array([days[2], days[-1]], dtype=np.int64)
    chain = T72.Chain(days)
    rng = np.random.default_rng(2)
    picks = [cands[i] for i in sorted(rng.choice(len(cands), size=10, replace=False))]
    new0 = NF.features_for(panel, U, picks)
    for c, n0 in zip(picks, new0):
        f0 = T72._features(c, mins, chain, expiries)
        m2 = T72._scramble_after(mins, c["day"], c["t"])
        ch2 = chain.scrambled(c["day"], c["t"])
        c2s = [x for x in D.breaks(m2, first, last)
               if (x["und"], x["day"], x["er"], x["side"]) == (c["und"], c["day"], c["er"], c["side"])]
        assert len(c2s) == 1
        f1 = T72._features(c2s[0], m2, ch2, expiries)
        bad = {k: (f0[k], f1[k]) for k in D.FEATURES if not same(f0[k], f1[k])}
        assert not bad, bad
        p2, U2 = NF.build_panel(m2)
        n1 = NF.features_for(p2, U2, c2s)[0]
        bad = {k: (n0[k], n1[k]) for k in NF.NEW if not same(n0[k], n1[k])}
        assert not bad, bad
        assert same(c["ch_width"], c2s[0]["ch_width"])


def test_new_features_values():
    mins = T72._market(n_days=4)
    days, first, last = _span(mins)
    cands = D.breaks(mins, first, last)
    panel, U = NF.build_panel(mins)
    feats = NF.features_for(panel, U, cands)
    by = {}
    for c, f in zip(cands, feats):
        by.setdefault((c["und"], c["day"], c["side"]), []).append((c["er"], f))
    for (_u, _d, _s), xs in by.items():
        xs.sort(key=lambda z: z[0])
        assert xs[0][1]["first_same"] == 1.0 and np.isnan(xs[0][1]["since_same"])
        for k, (er, f) in enumerate(xs):
            assert f["n_same_today"] == k                       # earlier same-side breaks of the day
            if k:
                assert f["since_same"] == er - xs[k - 1][0]
    assert all(0 <= f["lead_others"] <= 4 for f in feats)
    assert all(np.isnan(f["ch_atr"]) or f["ch_atr"] > 0 for f in feats)


def test_labels_read_only_minutes_after_entry():
    """R199's labels, as this dataset calls them: prices at or before the signal minute never move a label."""
    T72.test_labels_read_only_minutes_after_entry()


def test_own_exit_tuple():
    assert D.OWN[0] == 0.15 and D.OWN[5] == 0.30 and D.OWN[6] == 30


# ------------------------------------------------------------------------------------------------ the search's guard
def test_loader_drops_2026(tmp_path, monkeypatch):
    df = pd.DataFrame(dict(day=[date(2025, 12, 31), date(2026, 1, 1), date(2026, 6, 1)], und="NIFTY", er=10, side="C",
                           ret30=[1.0, 2.0, 3.0]))
    p = tmp_path / "d.parquet"
    df.to_parquet(p)
    monkeypatch.setattr(S, "WORK", tmp_path / "none")
    out = S.load(p)
    assert len(out) == 1 and out.day.max() < date(2026, 1, 1)


def test_folds_are_2023_2025_with_embargo():
    days = pd.bdate_range("2021-08-02", "2025-12-31").date
    df = pd.DataFrame(dict(day=days))
    fs = S.folds(df)
    assert [f.name for f in fs] == ["2023", "2024", "2025"]
    d = pd.to_datetime(df.day).values.astype("datetime64[D]")
    for f in fs:
        y = int(f.name)
        assert d[f.test].min() >= np.datetime64(f"{y}-01-01") and d[f.test].max() <= np.datetime64(f"{y}-12-31")
        before = np.unique(d[d < np.datetime64(f"{y}-01-01")])
        assert d[f.train].max() < before[-5]                 # the last 5 trading days before the test year dropped


def test_use_money_baseline_has_same_total_lots():
    df = pd.DataFrame(dict(day=[date(2023, 1, 2)] * 6, year=2023, ref_own_2x=[100.0, -50, 30, -20, 10, 5]))
    sc = np.array([0.1, 0.9, 0.5, 0.2, 0.8, 0.7])
    s, b = S.use_money(df, sc, {"2023": 0.3}, "size", "own")
    lots = np.where(sc < 0.3, 1, 2)
    assert np.allclose(s, df.ref_own_2x * lots)
    assert np.isclose(b.sum() / df.ref_own_2x.sum(), lots.mean())


# ------------------------------------------------------------------------------------------------ built data
BUILT = D.OUT / "r51_dataset.parquet"


@pytest.mark.skipif(not BUILT.exists(), reason="dataset not built on this machine")
def test_dataset_schema_and_search_never_sees_2026():
    df = pd.read_parquet(BUILT)
    for c in ("ret15", "ret30", "ret60", "mfe60", "mae60", "y", "ref_x1_2x", "ref_x4_2x", "ref_own_2x", "ref_app_2x",
              "ret30_itm1") + tuple(D.FEATURES):
        assert c in df, c
    assert set(df.und) == set(D.UNDS)
    assert (df.y == (df.ret30 > 0)).all()
    s = S.load(BUILT)
    assert s.day.max() < date(2026, 1, 1)
    assert pd.to_datetime(df.day).dt.date.max() >= date(2026, 1, 1)   # the holdout rows exist, only the loader hides them


@pytest.mark.skipif(not (D.OUT / "r51_parity.json").exists(), reason="parity not computed on this machine")
def test_parity_recorded():
    p = json.loads((D.OUT / "r51_parity.json").read_text())
    assert p["r72_shared_rows"]["matched"] > 0
    assert p["r72_shared_rows"]["max_abs_ret30_diff"] == 0.0


def _synthetic_rows(seed=0):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2022-01-03", "2026-03-31").date
    n = len(days) * 3
    df = pd.DataFrame({c: rng.normal(size=n) for c in S.BASE_NUM + S.NEW})
    df["day"] = np.repeat(days, 3)
    df["und"] = rng.choice(S.INDICES, n)
    df["side"] = rng.choice(["C", "P"], n)
    df["er"] = rng.integers(5, 355, n)
    df["ret30"] = df.f_brk_atr * 50 + rng.normal(0, 100, n)
    df["ref_own_2x"] = df.ret30 + rng.normal(0, 10, n)
    df["year"] = [d.year for d in df.day]
    return df


def test_holdout_score_never_reads_scored_labels_and_matches_walk_forward():
    df = _synthetic_rows()
    a = S.holdout_score(df, "M0", "tb", "new")
    df2 = df.copy()
    late = pd.to_datetime(df2.day).dt.date >= date(2026, 1, 1)
    df2.loc[late, ["ret30", "ref_own_2x"]] = -df2.loc[late, "ref_own_2x"] * 7      # scramble the holdout's labels
    b = S.holdout_score(df2, "M0", "tb", "new")
    assert np.allclose(a["scores"], b["scores"], equal_nan=True) and a["cut"] == b["cut"]
    assert a["test_rows"] == int(late.sum()) and np.isnan(a["scores"][~late.values]).all()
    # the same recipe at test_from = 1 Jan 2025 gives the walk-forward's 2025 scores
    wf = df[pd.to_datetime(df.day).dt.date < date(2026, 1, 1)].reset_index(drop=True)
    X, _ = S.design(wf, "new")
    r = S.fit_scores(wf, X, S.make_label(wf, "tb"), S.label_ok(wf, "tb"), "M0")
    c = S.holdout_score(wf, "M0", "tb", "new", test_from=date(2025, 1, 1))
    m = (wf.year == 2025).values
    assert np.allclose(r["scores"][m], c["scores"][m]) and np.isclose(r["cuts"]["2025"], c["cut"])
