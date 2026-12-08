"""R200 Liquidity guards: the holdout loader (no 2026 row can come out), the look-ahead scramble of every new feature,
and the fold leak guards (training strictly before the test year less the 5-day embargo). 30 Nov 2026."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200feat as FT  # noqa: E402
import r200load as LD  # noqa: E402
import r200run as R  # noqa: E402

HAVE_DATA = LD.LIQ_DS.exists()


# ------------------------------------------------------------------------------------------------ holdout loader
def test_drop_holdout_synthetic(tmp_path):
    days = pd.date_range("2025-12-20", "2026-03-01", freq="D")
    df = pd.DataFrame({"day": [d.date() for d in days], "x": np.arange(len(days))})
    p = tmp_path / "d.parquet"
    df.assign(signal_minute=600, book="B").to_parquet(p)
    out = LD.load_liq(p)
    assert len(out) == 12 and out["day"].max() == pd.Timestamp("2025-12-31")
    assert (out["day"] < pd.Timestamp("2026-01-01")).all()
    # tz-aware timestamps too
    tz = pd.DataFrame({"day": pd.date_range("2025-12-31 09:15", periods=4, freq="12h", tz="Asia/Kolkata")})
    assert len(LD.drop_holdout(tz)) == 2


def test_load_index_refuses_2026():
    with pytest.raises(ValueError):
        LD.load_index("NIFTY", years=(2025, 2026))


@pytest.mark.skipif(not HAVE_DATA, reason="dataset not in cache")
def test_real_loaders_have_no_2026():
    d = LD.load_liq()
    assert len(d) > 0 and d["day"].max() < pd.Timestamp("2026-01-01")
    raw = pd.read_parquet(LD.LIQ_DS, columns=["day"])
    assert (pd.to_datetime(raw["day"]) >= "2026-01-01").any()          # the raw file has 2026; the loader drops it
    r = LD.load_r72()
    assert r["day"].max() < pd.Timestamp("2026-01-01")
    v = LD.load_index("INDIAVIX")
    assert v["day"].max() < pd.Timestamp("2026-01-01")
    f = FT.build()
    assert pd.to_datetime(f["day"]).max() < pd.Timestamp("2026-01-01")


# ------------------------------------------------------------------------------------------------ look-ahead guards
def _day(seed=0, n_hist_days=4, tf=5):
    rng = np.random.default_rng(seed)
    rows = []
    base = date(2025, 3, 3)
    px = 22000.0
    for k in range(n_hist_days + 1):
        d = date.fromordinal(base.toordinal() + k)
        for m in range(375):
            o = px
            px = px + rng.normal(0, 6)
            h, l = max(o, px) + abs(rng.normal(0, 3)), min(o, px) - abs(rng.normal(0, 3))
            rows.append((d, 555 + m, o, h, l, px))
    return rows, base.toordinal() + n_hist_days


def test_pool_facts_ignore_later_minutes():
    """pool_facts gets only rows up to t; scrambling every later row of the day (as the caller would pass) changes nothing,
    and ones_for itself never passes a row after the signal's last minute."""
    rows, dord = _day()
    d = date.fromordinal(dord)
    tf = 5
    hits = 0
    for t in (124, 189, 249, 299):
        done = 555 + t + 1
        upto = [r for r in rows if r[0] < d or (r[0] == d and r[1] <= 555 + t)]
        # pick a real pool level from the truncated bars so the match is exercised
        bars = FT.H4.fold(upto, tf)
        O = np.array([b[2] for b in bars]); Hh = np.array([b[3] for b in bars])
        Lo = np.array([b[4] for b in bars]); Cl = np.array([b[5] for b in bars])
        po = [p for p in FT.H4.pool_zones(O, Hh, Lo, Cl) if p.known <= len(bars) - 1]
        if not po:
            continue
        p = po[-1]
        a = FT.pool_facts(upto, d, tf, done, p.side, p.edge)
        rng = np.random.default_rng(t)
        later = [r for r in rows if r[0] == d and r[1] > 555 + t]
        scr = [(r[0], r[1], *(rng.permutation(np.array(r[2:])) * rng.uniform(0.9, 1.1))) for r in later]
        b = FT.pool_facts(upto + scr, d, tf, done, p.side, p.edge)       # later bars are cut by `done` inside
        assert a == b
        hits += a["pool_found"] == 1.0
    assert hits >= 1


def test_ones_for_stops_at_t():
    rows, dord = _day()
    df = pd.DataFrame(rows, columns=["day", "minute", "o", "h", "l", "c"])
    df["day"] = pd.to_datetime(df["day"])
    by = {k: v for k, v in df.groupby("day")}
    d = pd.Timestamp(date.fromordinal(dord))
    ones = FT.ones_for(df, by, d, 100)
    assert max(m for dd, m, *_ in ones if dd == d.date()) == 555 + 100


def _toy_rows():
    return pd.DataFrame({
        "day": pd.to_datetime(["2025-02-03"] * 4), "und": ["NIFTY", "BANKNIFTY", "SENSEX", "NIFTY"],
        "signal_minute": [600, 610, 700, 720], "side": [1, 1, -1, 1], "vix": [14.0] * 4,
        "sig_o": [100.0] * 4, "sig_h": [103.0] * 4, "sig_l": [99.0] * 4, "sig_c": [102.0] * 4, "level": [101.0] * 4,
        "target": [105.0, np.nan, 95.0, 104.0], "book_atr_pct": [0.01] * 4,
        "ret30": [1.0, -2.0, 3.0, 4.0], "y": [1, 0, 1, 1], "app29_net_2x": [5.0, -1, 2, 3]})


def test_row_features_ignore_labels():
    a = _toy_rows()
    b = a.copy()
    b[["ret30", "y", "app29_net_2x"]] = b[["ret30", "y", "app29_net_2x"]].sample(frac=1, random_state=1).values * 7
    pd.testing.assert_frame_equal(FT.row_features(a), FT.row_features(b))
    rf = FT.row_features(a)
    assert np.isclose(rf.loc[0, "sweep_atr"], (103 - 101) / 1.02) and np.isnan(rf.loc[1, "target_atr"])


def test_cross_features_ignore_later_signals():
    a = _toy_rows()
    r72 = pd.DataFrame({"day": pd.to_datetime(["2025-02-03"] * 3), "und": ["NIFTY"] * 3, "t": [40, 50, 200],
                        "f_side": ["C", "P", "C"]})
    vd = pd.Series(np.linspace(12, 16, 30), index=pd.bdate_range("2024-12-20", periods=30))
    vd = vd[vd.index < "2025-02-03"]
    base = FT.cross_features(a, r72, vd)
    # later signals (Liquidity at 750+, R72 bars closing after 09:15 + t + 1 > done) must not change earlier rows
    a2 = pd.concat([a, a.iloc[[0]].assign(signal_minute=800, und="FINNIFTY")], ignore_index=True)
    r2 = pd.concat([r72, pd.DataFrame({"day": pd.to_datetime(["2025-02-03"]), "und": ["SENSEX"], "t": [300],
                                       "f_side": ["C"]})], ignore_index=True)
    vd2 = pd.concat([vd, pd.Series([99.0], index=[pd.Timestamp("2025-02-03")])])     # today's close: not before d
    got = FT.cross_features(a2, r2, vd2).iloc[:4]
    pd.testing.assert_frame_equal(base, got)
    assert base.loc[0, "r72_same30"] == 1.0 and base.loc[0, "r72_opp30"] == 0.0     # t 40 closes 596 (in), t 50 at 606 (after 600: out)
    assert base.loc[1, "liq_prior_same"] == 1.0


# ------------------------------------------------------------------------------------------------ fold leak guards
def test_year_folds_embargo_and_order():
    days = pd.bdate_range("2021-08-02", "2025-12-31")
    df = pd.DataFrame({"day": days})
    for y, tr, te in R.year_folds(df):
        trd, ted = days[tr], days[te]
        assert ted.min().year == y and ted.max().year == y
        assert trd.max() < pd.Timestamp(f"{y}-01-01")
        gap = ((days > trd.max()) & (days < ted.min())).sum()
        assert gap == R.M.EMBARGO - 1 or gap >= R.M.EMBARGO - 1            # last 5 sessions before the test dropped
        assert not (tr & te).any()


def test_score_never_reads_test_labels(monkeypatch):
    """Fit functions see only training rows: poisoning the test year's labels changes no out-of-sample score."""
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2021-08-02", "2024-12-31")
    n = len(days)
    df = pd.DataFrame({"day": days, "und": "NIFTY", "side": 1, "opp_wick": rng.normal(size=n),
                       "strad_vs_0920": rng.normal(size=n), "app29_net_2x": rng.normal(size=n) * 100,
                       "app_net_2x": np.nan, "y": (rng.random(n) > 0.5).astype(float),
                       "ret30": rng.normal(size=n), "entry_2x": 50.0, "qty": 75.0})
    v = dict(id="test_tmp", kind="score", model="lr", label="app29_pos", feats="FW", use="size", desc="t",
             exits=("app29",))
    monkeypatch.setattr(R, "OOS_DIR", Path(pytest.importorskip("tempfile").mkdtemp()))
    monkeypatch.setattr(R, "TEST_YEARS", (2024,))
    R.run_score(df, v)
    s1 = pd.read_parquet(R.OOS_DIR / "test_tmp.parquet")["score"].values
    df2 = df.copy()
    m = df2["day"] >= "2024-01-01"
    df2.loc[m, "app29_net_2x"] = -df2.loc[m, "app29_net_2x"] * 9
    R.run_score(df2, v)
    s2 = pd.read_parquet(R.OOS_DIR / "test_tmp.parquet")["score"].values
    np.testing.assert_allclose(s1, s2, equal_nan=True)


def test_evaluate_baseline_same_lots():
    df = pd.DataFrame({"day": pd.bdate_range("2023-01-02", periods=6), "app29_net_2x": [1.0, -1, 2, -2, 3, -3]})
    mask = np.ones(6, bool)
    ev = R.evaluate(df, {2023: (mask, np.array([2, 1, 2, 1, 2, 1.0]))}, "app29")
    p = ev["pool"]
    assert np.isclose(p["sized"]["net"], 2 + -1 + 4 - 2 + 6 - 3)
    assert np.isclose(p["base"]["net"], 1.5 * 0.0)


def test_level_oi_ignores_later_minutes_and_2026():
    rng = np.random.default_rng(3)
    a = rng.uniform(1e5, 2e5, 375)
    a[rng.random(375) < 0.1] = np.nan
    for t in (20, 100, 300):
        b = a.copy()
        b[t + 1:] = rng.permutation(b[t + 1:]) * 3
        for k in (15, 30):
            x, y = FT.oi_level_change(a, t, k), FT.oi_level_change(b, t, k)
            assert (np.isnan(x) and np.isnan(y)) or x == y
    assert np.isnan(FT.oi_level_change(a, 10, 15))
    with pytest.raises(ValueError):
        LD.load_opt_oi("NIFTY", 2026)


def test_holdout_module_not_imported_by_search():
    import r200run as RR
    import r200feat as FF
    for mod in (RR, FF, LD):
        assert "r200holdout" not in open(mod.__file__).read()
