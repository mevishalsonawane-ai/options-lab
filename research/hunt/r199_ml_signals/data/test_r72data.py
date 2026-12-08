"""Tests for R199's R72 dataset (PREREG.md): the feature helpers, the look-ahead guard (scramble every minute after the
signal: every feature is unchanged), labels that read only minutes after the entry, and R196 parity on the built data.

    python3 -m pytest research/hunt/r199_ml_signals/data/test_r72data.py -q

The parity / schema tests read the built dataset in ~/.cache/iraalgo/r199 and are skipped only where it does not exist
(machines without the data lake). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import features as F  # noqa: E402
import r72data as RD  # noqa: E402

NAN = float("nan")


def same(a, b) -> bool:
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    if a is None or b is None:
        return a is b
    a, b = float(a), float(b)
    return (math.isnan(a) and math.isnan(b)) or a == b


# ------------------------------------------------------------------------------------------------ feature helpers
def test_last_valid_reads_only_back_to_t():
    a = np.array([1.0, np.nan, 3.0, np.nan, np.nan, 9.0])
    assert F.last_valid(a, 4, 4) == 3.0
    assert math.isnan(F.last_valid(a, 4, 1))
    assert F.last_valid(a, 5, 0) == 9.0
    assert math.isnan(F.last_valid(a, -1, 3))
    assert math.isnan(F.last_valid(np.array([0.0, -1.0]), 1, 1, positive=True))


def test_ret_dir_sign_and_missing():
    c = np.full(375, np.nan)
    c[10], c[25] = 100.0, 101.0
    assert F.ret_dir(c, 25, 15, 1) == pytest.approx(0.01)
    assert F.ret_dir(c, 25, 15, -1) == pytest.approx(-0.01)
    assert math.isnan(F.ret_dir(c, 25, 60, 1))          # before the open: not known today
    assert math.isnan(F.ret_dir(c, 25, 5, 1))           # no close within 4 rows of row 20


def test_body_share_and_flat_bar():
    assert F.body_share(10, 12, 9, 11.5, 1) == pytest.approx(0.5)
    assert F.body_share(10, 12, 9, 11.5, -1) == pytest.approx(-0.5)
    assert math.isnan(F.body_share(10, 10, 10, 10, 1))
    assert math.isnan(F.body_share(10, np.nan, 9, 10, 1))


def test_day_range_distances_gap_prev_range():
    h = np.array([101.0, 103.0, 102.0, 200.0])
    l = np.array([99.0, 100.0, 98.0, 1.0])
    c = np.array([100.0, 102.0, 100.0, 150.0])
    assert F.day_range(h, l, c, 2) == pytest.approx(5 / 100)
    assert F.dist_to_high(h, l, c, 2) == pytest.approx(0.03)
    assert F.dist_to_low(h, l, c, 2) == pytest.approx(0.02)
    assert F.gap_dir(101.0, 100.0, -1) == pytest.approx(-0.01)
    assert math.isnan(F.gap_dir(101.0, NAN, 1))
    assert F.prev_range(110, 100, 105) == pytest.approx(10 / 105)


def test_oi_change_needs_every_strike_and_pcr():
    a = np.full(375, np.nan)
    b = np.full(375, np.nan)
    a[[0, 15]], b[[0, 15]] = (100.0, 110.0), (50.0, 60.0)
    assert F.oi_change([a, b], 15, 15) == pytest.approx(170 / 150 - 1)
    b2 = b.copy()
    b2[0] = np.nan
    assert math.isnan(F.oi_change([a, b2], 15, 15))     # one strike unknown at the start: missing, not a smaller sum
    assert math.isnan(F.oi_change([a, b], 10, 15))      # t - k < 0
    assert F.pcr([b], [a], 15) == pytest.approx(60 / 110)
    assert math.isnan(F.oi_sum([], 5))


def test_vol_sum_missing_is_nan():
    v = np.full(375, np.nan)
    assert math.isnan(F.vol_sum(v, 10))
    v[8] = 4.0
    v[11] = 100.0                                         # after t: never read
    assert F.vol_sum(v, 10) == 4.0


def test_dte_and_monthly_expiry():
    d0 = date(2025, 1, 6).toordinal()                    # Monday
    sessions = [d0 + k for k in range(0, 40) if date.fromordinal(d0 + k).weekday() < 5]
    exps = [date(2025, 1, 9).toordinal(), date(2025, 1, 30).toordinal(), date(2025, 2, 6).toordinal()]
    assert F.dte_trading(d0, exps, sessions) == 3.0
    assert F.dte_trading(exps[0], exps, sessions) == 0.0
    assert math.isnan(F.dte_trading(exps[-1] + 1, exps, sessions))
    assert F.is_monthly_expiry(exps[0], exps) == 0.0
    assert F.is_monthly_expiry(exps[1], exps) == 1.0
    assert math.isnan(F.is_monthly_expiry(None, exps))


def test_breadth_count_stays_inside_the_day():
    flags = np.zeros((6, 3), bool)
    flags[0, 0] = flags[2, 1] = flags[3, 2] = True
    rs = np.array([0, 0, 0, 3, 3, 3])
    assert F.breadth_count(flags, rs, 2, 3) == 2.0
    assert F.breadth_count(flags, rs, 2, 1) == 1.0
    assert F.breadth_count(flags, rs, 4, 3) == 1.0       # row 2 belongs to the previous day


def test_era_boundary():
    assert F.era_of(date(2024, 11, 19)) == 0 and F.era_of(date(2024, 11, 20)) == 1


# ------------------------------------------------------------------------------------------------ synthetic market
def _days(n=6):
    d, out = date(2025, 1, 6), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.toordinal())
        d += timedelta(days=1)
    return out


def _market(seed=7, n_days=6):
    """Five indices of 1-minute bars driven by a shared random walk (so breadth breaks happen), plus a VIX."""
    rng = np.random.default_rng(seed)
    days = _days(n_days)
    T = len(days) * 375
    common = np.cumsum(rng.normal(0, 1.0, T) + 0.03 * np.sin(np.arange(T) / 150.0))
    out = {}
    for k, u in enumerate(RD.UNDS + ("INDIAVIX",)):
        x = 1000 * (k + 1) + common * (k + 1) + np.cumsum(rng.normal(0, 0.3, T))
        o = np.r_[x[0], x[:-1]]
        h = np.maximum(o, x) + rng.uniform(0, 0.5, T)
        l = np.minimum(o, x) - rng.uniform(0, 0.5, T)
        dd = np.repeat(days, 375).astype(np.int64)
        mm = np.tile(np.arange(375), len(days)).astype(np.int64)
        out[u] = (dd, mm, o, h, l, x.copy())
    return out


def _scramble_after(mins: dict, day: int, t: int, seed=99) -> dict:
    """Every minute after (day, t), in every index, replaced by a shuffled copy of the later minutes' bars."""
    rng = np.random.default_rng(seed)
    out = {}
    for u, (d, m, o, h, l, c) in mins.items():
        after = (d > day) | ((d == day) & (m > t))
        idx = np.flatnonzero(after)
        perm = rng.permutation(idx)
        o2, h2, l2, c2 = (a.copy() for a in (o, h, l, c))
        for a, a2 in ((o, o2), (h, h2), (l, l2), (c, c2)):
            a2[idx] = a[perm] * rng.uniform(0.9, 1.1)
        out[u] = (d, m, o2, h2, l2, c2)
    return out


class Chain:
    """A synthetic option chain: IV, straddle and OI grids and one option path per (day, side, strike)."""

    def __init__(self, days, seed=3):
        rng = np.random.default_rng(seed)
        self.iv = {d: 12 + rng.uniform(0, 3, 375) for d in days}
        self.strad = {d: 1 + rng.uniform(0, 0.2, 375) for d in days}
        self.rng = rng
        self.oi, self.path = {}, {}

    def oi_get(self, d, s, k):
        key = (d, s, float(k))
        if key not in self.oi:
            self.oi[key] = self.rng.uniform(1e5, 2e5, 375)
        return self.oi[key]

    def P(self, d, s, k):
        key = (d, s, float(k))
        if key not in self.path:
            c = 100 + np.cumsum(self.rng.normal(0, 1, 375))
            o = np.r_[c[0], c[:-1]]
            self.path[key] = np.stack([o, np.maximum(o, c) + 0.5, np.minimum(o, c) - 0.5, c,
                                       self.rng.integers(0, 3000, 375).astype(float)])
        return self.path[key]

    def scrambled(self, day, t, seed=5):
        rng = np.random.default_rng(seed)
        ch = Chain.__new__(Chain)
        ch.rng = self.rng

        def sc(a, d):
            a = a.copy()
            lo = 0 if d > day else t + 1
            if d >= day:
                a[..., lo:] = rng.permutation(a[..., lo:].T).T * 1.3
            return a
        ch.iv = {d: sc(a, d) for d, a in self.iv.items()}
        ch.strad = {d: sc(a, d) for d, a in self.strad.items()}
        ch.oi = {k: sc(a, k[0]) for k, a in self.oi.items()}
        ch.path = {k: sc(a, k[0]) for k, a in self.path.items()}
        return ch


def _features(c, mins, chain, expiries):
    ix, prev, sessions = RD.day_arrays(mins[c["und"]])
    vix, vprev, _ = RD.day_arrays(mins["INDIAVIX"])
    k0 = 1000.0
    P0 = chain.P(c["day"], c["side"], k0)
    f = RD.row_features(c, ix.get(c["day"]), prev.get(c["day"]), vix.get(c["day"]), vprev[c["day"]][0],
                        chain.iv[c["day"]], chain.strad[c["day"]], P0, chain.oi_get, k0, expiries, sessions, 25)
    f.update({k: c[k] for k in ("f_brk_atr", "f_wick", "f_body", "f_breadth5", "f_breadth15")})
    return f


def test_lookahead_guard_scramble_after_signal_changes_no_feature():
    """PREREG guard: for each of several candidates, scramble every index / VIX minute and every chain row after its
    signal minute; the candidate is still found and every feature is unchanged."""
    mins = _market()
    days = sorted({int(x) for x in mins["NIFTY"][0]})
    first, last = date.fromordinal(days[0]), date.fromordinal(days[-1])
    cands = RD.breaks(mins, first, last)
    assert len(cands) >= 5, "the synthetic market must give some breaks"
    expiries = np.array([days[2], days[-1]], dtype=np.int64)
    chain = Chain(days)
    rng = np.random.default_rng(1)
    picks = [cands[i] for i in sorted(rng.choice(len(cands), size=min(8, len(cands)), replace=False))]
    for c in picks:
        f0 = _features(c, mins, chain, expiries)
        assert set(RD.FEATURES) <= set(f0)
        assert sum(np.isfinite(v) for k, v in f0.items() if not isinstance(v, str)) >= 20
        m2 = _scramble_after(mins, c["day"], c["t"])
        ch2 = chain.scrambled(c["day"], c["t"])
        c2s = [x for x in RD.breaks(m2, first, last)
               if (x["und"], x["day"], x["er"], x["side"]) == (c["und"], c["day"], c["er"], c["side"])]
        assert len(c2s) == 1, "a break must not depend on later minutes"
        f1 = _features(c2s[0], m2, ch2, expiries)
        bad = {k: (f0[k], f1[k]) for k in RD.FEATURES if not same(f0[k], f1[k])}
        assert not bad, bad


def test_guard_bites_when_a_feature_reads_the_future():
    """The scramble really moves the data a leaky feature would read (so the guard above is not vacuous)."""
    mins = _market()
    days = sorted({int(x) for x in mins["NIFTY"][0]})
    c = RD.breaks(mins, date.fromordinal(days[0]), date.fromordinal(days[-1]))[0]
    m2 = _scramble_after(mins, c["day"], c["t"])
    ix0, _, _ = RD.day_arrays(mins[c["und"]])
    ix1, _, _ = RD.day_arrays(m2[c["und"]])
    t = c["t"]
    assert np.array_equal(ix0[c["day"]][:, :t + 1], ix1[c["day"]][:, :t + 1])
    if t < 370:
        assert not np.allclose(ix0[c["day"]][3, t + 1:], ix1[c["day"]][3, t + 1:])


# ------------------------------------------------------------------------------------------------ labels
def _path(seed=11):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 1.5, 375))
    c = np.maximum(c, 5)
    o = np.r_[c[0], c[:-1]]
    return np.stack([o, np.maximum(o, c) + 0.4, np.minimum(o, c) - 0.4, c, rng.integers(0, 5000, 375).astype(float)])


def test_labels_read_only_minutes_after_entry():
    P = _path()
    t, sq, qty, d = 100, 365, 75, date(2025, 3, 4)
    a = RD.labels(P, t, sq, qty, d, False)
    Q = P.copy()
    rng = np.random.default_rng(0)
    Q[:4, :t + 1] = rng.uniform(1, 500, (4, t + 1))       # every price at or before the signal minute
    Q[4, :t - 4] = rng.uniform(0, 1e5, t - 4)             # volume before the entry-spread window
    b = RD.labels(Q, t, sq, qty, d, False)
    assert a.keys() == b.keys()
    assert all(same(a[k], b[k]) for k in a), {k: (a[k], b[k]) for k in a if not same(a[k], b[k])}
    R = P.copy()
    R[:, t + 1 + 61:] = rng.uniform(1, 500, (5, 375 - (t + 62)))   # after the longest horizon (60 min + its exit open)
    c = RD.labels(R, t, sq, qty, d, False)
    assert all(same(a[k], c[k]) for k in a)


def test_label_values_and_y():
    P = _path()
    t, sq, qty, d = 50, 365, 75, date(2025, 3, 4)
    a = RD.labels(P, t, sq, qty, d, False)
    e = t + 1
    assert a["filled"] and a["y"] == (a["ret30"] > 0)
    assert a["entry_2x"] > P[0, e]                        # bought above the open (bps + 2x spread)
    gross = None
    import sim as S29
    en, ex, xr, _, _ = S29.simulate(P, t, sq, 2.0, 1e18, 0.0, 1e18, 0.0, 1e18, 30, float(qty), 2.0)
    assert xr == e + 30                                  # sold at the open of entry + 30
    gross = (ex - en) * qty
    assert a["ret30"] < gross                            # charges taken
    assert a["mfe60"] == pytest.approx((np.nanmax(P[1, e:e + 60]) - en) * qty)
    assert a["mae60"] == pytest.approx((np.nanmin(P[2, e:e + 60]) - en) * qty)
    assert not a["ret60_trunc"]
    late = RD.labels(P, 330, sq, qty, d, False)
    assert late["ret60_trunc"] and not late["ret15_trunc"]


def test_labels_no_fill_and_none():
    P = _path()
    P[0, 101] = np.nan
    assert RD.labels(P, 100, 365, 75, date(2025, 3, 4), False) == {"filled": False}
    assert RD.labels(None, 100, 365, 75, date(2025, 3, 4), False, "_itm1") == {"filled_itm1": False}


# ------------------------------------------------------------------------------------------------ built data
DS = RD.OUT / "r72_dataset.parquet"
need_data = pytest.mark.skipif(not DS.exists(), reason="the built R199 dataset is not on this machine")


@need_data
def test_r196_parity_counts_and_x1_nets():
    df = pd.read_parquet(DS)
    df["day"] = pd.to_datetime(df.day).dt.date
    dr = pd.read_parquet(RD.OUT / "r72_dropped.parquet")
    dr["day"] = pd.to_datetime(dr.day).dt.date
    p = RD.parity(df, dr)
    assert p["r196_candidates"]["mine"] == p["r196_candidates"]["r196"] == 8843
    assert p["r196_with_option"]["mine"] == p["r196_with_option"]["r196"]
    b = p["r196_b0_x1"]
    assert b["matched"] == b["trades"] == b["strike_equal"]
    assert b["max_abs_net_diff"] <= 0.011
    assert abs(b["sum_net_mine"] - b["sum_net_r196"]) <= 0.011 * b["trades"]


@need_data
def test_dataset_schema_and_labels():
    df = pd.read_parquet(DS)
    for c in ("day", "t", "er", "und", "side", "era", "strike", "lots", "qty", *RD.FEATURES, "ret15", "ret30", "ret60",
              "mfe60", "mae60", "y", "ref_x1_1x", "ref_x1_2x", "ref_x4_1x", "ref_x4_2x", "ret30_itm1", "y_itm1"):
        assert c in df.columns, c
    assert df.strike.notna().all() and np.isfinite(df.ret30).all()
    assert (df.y == (df.ret30 > 0)).all()
    assert set(df.und) <= set(RD.EXEC)
    d = pd.to_datetime(df.day).dt.date
    assert d.min() >= RD.FIRST and d.max() <= RD.LAST
    assert not df.duplicated(["day", "und", "er", "side"]).any()
    app = df[df.ref_app_1x.notna()]
    assert (pd.to_datetime(app.day).dt.date >= RD.APP_FROM).all()
