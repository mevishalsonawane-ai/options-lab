"""R199 Liquidity dataset tests (PREREG.md, Amendment B): the look-ahead guard, labels from after the entry only, the pure
pieces, and parity with R197 fk_liq / R196 H / R198 Liq A when the built dataset is present.

    python3 -m pytest research/hunt/r199_ml_signals/data/test_liqdata.py -q

Plain-English notes, 30 Nov 2026.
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

import liqfeatures as LF  # noqa: E402
import liqdata as LD  # noqa: E402

NAN = np.nan


# ------------------------------------------------------------------------------------------------ synthetic day
def _day(seed=0, d=date(2025, 3, 4)):
    rng = np.random.default_rng(seed)
    c = 22000 + np.cumsum(rng.normal(0, 6, 375))
    o = np.r_[c[0] - 3, c[:-1]]
    h = np.maximum(o, c) + rng.uniform(0, 5, 375)
    l = np.minimum(o, c) - rng.uniform(0, 5, 375)
    hist = []
    for k, dd in enumerate((date(2025, 2, 28), date(2025, 3, 3))):
        cc = 21900 + 20 * k + np.cumsum(rng.normal(0, 6, 375))
        oo = np.r_[cc[0], cc[:-1]]
        hist += [(dd, 555 + m, float(oo[m]), float(max(oo[m], cc[m]) + 2), float(min(oo[m], cc[m]) - 2), float(cc[m]))
                 for m in range(375)]
    vix = 13 + np.cumsum(rng.normal(0, 0.02, 375))
    iv = 12 + np.cumsum(rng.normal(0, 0.03, 375))
    strad = 1 + np.cumsum(rng.normal(0, 0.001, 375))
    oi = {(s, k): 1e5 + np.cumsum(rng.normal(0, 500, 375)) for s in ("C", "P") for k in (21950.0, 22000.0, 22050.0)}
    d_ord = d.toordinal()
    ctx = LF.DayCtx(und="NIFTY", d_ord=d_ord, o=o, h=h, l=l, c=c, hist=hist, prev_close=float(hist[-1][5]),
                    prev_high=max(x[3] for x in hist[-375:]), prev_low=min(x[4] for x in hist[-375:]), vix=vix,
                    vix_prev_close=12.9, iv=iv, strad=strad, expiries=(d_ord + 2, d_ord + 9, d_ord + 30),
                    sessions=tuple(range(d_ord - 5, d_ord + 40)),
                    sigs=[("NIFTY", 600, 1, "NIFTY5"), ("SENSEX", 605, 1, "SENSEX5"), ("FINNIFTY", 650, 1, "FIN5"),
                          ("MIDCPNIFTY", 700, -1, "MID5")],
                    book_sigs={"NIFTY5": [(600, 1), (690, 1)], "NIFTY15": [(615, 1), (720, -1)]}, oi=oi)
    ctx.sigs = [(u, dn, s) for u, dn, s, _ in ctx.sigs]
    return ctx


def _cand(ctx, t=89, tf=5, side=1):
    a0 = t - tf + 1
    return dict(t=t, done=555 + t + 1, side=side, minutes=tf, book="NIFTY5", level=float(ctx.c[a0] - 2),
                o=float(ctx.o[a0]), h=float(np.max(ctx.h[a0:t + 1])), l=float(np.min(ctx.l[a0:t + 1])),
                c=float(ctx.c[t]), strike=22000.0, step=50.0, v=np.random.default_rng(3).integers(0, 900, 375).astype(float),
                qty=75.0, strad=0.01)


def _scramble_after(ctx, cand, t, seed=9):
    """A copy of ctx / cand with every row after t (index, VIX, IV, straddle, OI, option volume) replaced by noise and
    every signal of a later bar replaced by made-up ones."""
    rng = np.random.default_rng(seed)
    import copy
    x = copy.deepcopy(ctx)
    for name in ("o", "h", "l", "c", "vix", "iv", "strad"):
        a = getattr(x, name).copy()
        a[t + 1:] = rng.uniform(1, 1e5, len(a) - t - 1)
        a[t + 1::7] = np.nan
        setattr(x, name, a)
    for k in x.oi:
        a = x.oi[k].copy()
        a[t + 1:] = rng.uniform(1, 1e7, len(a) - t - 1)
        x.oi[k] = a
    done = 555 + t + 1
    x.sigs = [s for s in x.sigs if s[1] <= done] + [(u, done + j, sd, ) for j, (u, sd) in
                                                     enumerate((("BANKNIFTY", 1), ("SENSEX", 1), ("NIFTY", -1)), 1)]
    x.book_sigs = {b: [s for s in v if s[0] <= done] + [(done + 5, 1), (done + 10, -1)] for b, v in x.book_sigs.items()}
    c2 = dict(cand)
    v = c2["v"].copy()
    v[t + 1:] = rng.uniform(0, 1e6, len(v) - t - 1)
    c2["v"] = v
    return x, c2


def _same(a: dict, b: dict):
    assert a.keys() == b.keys()
    for k in a:
        x, y = a[k], b[k]
        assert (np.isnan(x) and np.isnan(y)) or x == y, (k, x, y)


@pytest.mark.parametrize("t,tf,side", [(89, 5, 1), (89, 5, -1), (104, 15, 1), (14, 5, -1), (269, 30, 1), (4, 5, 1)])
def test_lookahead_guard_every_feature(t, tf, side):
    ctx = _day()
    cand = _cand(ctx, t, tf, side)
    f0 = LF.features(ctx, cand)
    assert set(f0) == set(LF.FEATURES)
    for seed in (1, 2, 3):
        x, c2 = _scramble_after(ctx, cand, t, seed)
        _same(f0, LF.features(x, c2))


def test_guard_sees_the_past():
    """The guard is not vacuous: changing a minute at or before t changes some feature."""
    ctx = _day()
    cand = _cand(ctx, 89)
    f0 = LF.features(ctx, cand)
    ctx.c = ctx.c.copy()
    ctx.c[70] *= 1.01
    f1 = LF.features(ctx, cand)
    assert any(not (np.isnan(f0[k]) and np.isnan(f1[k])) and f0[k] != f1[k] for k in f0)


def test_missing_is_nan_not_zero():
    ctx = _day()
    ctx.vix = None
    ctx.iv = None
    ctx.oi = {}
    cand = _cand(ctx, 89)
    cand["v"] = None
    f = LF.features(ctx, cand)
    for k in ("vix", "vix_chg", "atm_iv", "atm_iv_chg", "fk_park30", "fk_semi30", "oi_chg15_own", "pcr3",
              "opt_vol5_lots"):
        assert np.isnan(f[k]), k
    assert np.isnan(LF.features(ctx, dict(cand, t=10, done=566))["ret15_dir"])     # not known inside today yet


# ------------------------------------------------------------------------------------------------ pieces
def test_opposing_wick_and_body():
    assert LF.opposing_wick(100, 110, 95, 105, 1) == pytest.approx(5 / 15)
    assert LF.opposing_wick(100, 110, 95, 105, -1) == pytest.approx(5 / 15)
    assert np.isnan(LF.opposing_wick(100, 100, 100, 100, 1))
    assert LF.F.body_share(100, 110, 95, 105, -1) == pytest.approx(-5 / 15)


def test_subbar_order():
    h = [10, 11, 15, 12]
    l = [5, 4, 8, 9]
    assert LF.subbar_order(h, l, 1) == (1.0, pytest.approx(1 / 4))      # low (row 1) before high (row 2)
    assert LF.subbar_order(h, l, -1) == (0.0, pytest.approx(-1 / 4))
    assert np.isnan(LF.subbar_order([np.nan], [np.nan], 1)[0])


def test_htf_agree_uses_completed_bars_only():
    o = np.arange(375, dtype=float)
    c = o + 0.5                       # every bar rises
    assert np.isnan(LF.htf_agree(o, c, 13, 15, 1))          # first 15-minute bar ends at row 14
    assert LF.htf_agree(o, c, 14, 15, 1) == 1.0
    assert LF.htf_agree(o, c, 14, 15, -1) == -1.0
    c2 = c.copy()
    c2[15:] = 0.0                     # a later falling bar is not complete at t = 20
    assert LF.htf_agree(o, c2, 20, 15, 1) == 1.0


def test_breadth_and_book_atr():
    s = [("NIFTY", 600, 1), ("SENSEX", 597, 1), ("FINNIFTY", 590, 1), ("NIFTY", 599, 1), ("BANKNIFTY", 601, 1)]
    assert LF.breadth(s, 600, 1, 5) == 2.0          # NIFTY, SENSEX; FINNIFTY too old, BANKNIFTY in the future
    assert LF.breadth(s, 600, 1, 15) == 3.0
    assert LF.breadth(s, 600, -1, 15) == 0.0
    bars = [(None, i, 10.0, 12.0, 9.0, 11.0) for i in range(15)]
    assert LF.book_atr(bars) == pytest.approx(3.0)
    assert np.isnan(LF.book_atr(bars[:14]))
    assert LF.break_atr(105.0, 100.0, 1, 2.5) == pytest.approx(2.0)
    assert LF.break_atr(95.0, 100.0, -1, 2.5) == pytest.approx(2.0)


# ------------------------------------------------------------------------------------------------ labels
def _path(seed=0):
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 1, 375))
    c = np.maximum(c, 5)
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + 0.5
    l = np.minimum(o, c) - 0.5
    v = rng.integers(0, 3000, 375).astype(float)
    return np.vstack([o, h, l, c, v])


def _net(e, x):
    return (x - e) * 75.0


def test_labels_read_only_after_entry():
    P = _path()
    t, sq = 100, 365
    base = LD.fwd_labels(P, t, sq, 75.0, _net)
    Q = P.copy()
    Q[:4, :t + 1] = np.random.default_rng(5).uniform(1, 500, (4, t + 1))     # prices up to the signal minute
    Q[4, :t - 4] = 0.0                                                        # volume before the spread's window
    _same_lab(base, LD.fwd_labels(Q, t, sq, 75.0, _net))
    R = P.copy()
    R[:, t + 1 + 61:] = np.random.default_rng(6).uniform(1, 500, (5, 375 - t - 62))   # after the 60-minute window
    _same_lab(base, LD.fwd_labels(R, t, sq, 75.0, _net))
    S_ = P.copy()
    S_[:, t + 1 + 16:] = 1.0                                                   # after +15: ret15 unchanged
    assert LD.fwd_labels(S_, t, sq, 75.0, _net)["ret15"] == base["ret15"]


def _same_lab(a, b):
    for k in a:
        x, y = a[k], b[k]
        assert (isinstance(x, float) and np.isnan(x) and np.isnan(y)) or x == y, (k, x, y)


def test_label_values_by_hand():
    P = np.full((5, 375), np.nan)
    P[4] = 0.0
    P[:4, 101:] = 100.0
    P[0, 131] = 110.0                       # the +30 exit's open
    P[1, 120] = 130.0                       # best high in 60 minutes
    P[2, 140] = 80.0                        # worst low
    lab = LD.fwd_labels(P, 100, 365, 75.0, _net, sm=2.0)
    entry = 100.05 + 4 * 2 * 0.05           # no volume -> 4 ticks, x2
    assert lab["entry"] == pytest.approx(entry)
    assert lab["ret30"] == pytest.approx((LD._r2(110.0 * 0.9995) - 4 * 2 * 0.05 - entry) * 75.0)
    assert lab["mfe"] == pytest.approx(130.0 / entry - 1)
    assert lab["mae"] == pytest.approx(80.0 / entry - 1)


def test_labels_square_off_and_missing():
    P = _path()
    lab = LD.fwd_labels(P, 330, 350, 75.0, _net)
    assert lab["cut30"] and lab["cut60"] and not lab["cut15"]
    Q = P.copy()
    Q[0, 101] = np.nan
    lab = LD.fwd_labels(Q, 100, 365, 75.0, _net)
    assert np.isnan(lab["entry"]) and np.isnan(lab["ret30"])
    R = P.copy()
    R[0, 131] = np.nan                     # no open at the exit minute: the last close before it
    a = LD.fwd_labels(R, 100, 365, 75.0, _net)
    assert a["ret30"] == pytest.approx(_net(a["entry"], LD.sell_fill(float(R[3, 130]), R, 131, 75.0, 2.0)))


def test_fills_match_r29():
    import os
    sys.path.insert(0, str(LD.ROOT / "research" / "hunt" / "r29"))
    sys.path.insert(0, str(LD.ROOT))
    sys.path.insert(0, str(LD.ROOT / "research"))
    os.environ.setdefault("IRAALGO_LAKE", "/nonexistent")
    import sim as S29
    P = _path(2)
    for t in (20, 100, 200):
        e, x, xr, why, _ = S29.run(P, t, 365, "X4", 75.0, 2.0)
        assert LD.entry_fill(P, t, 75.0, 2.0) == pytest.approx(e)
        if why == S29.R_TIME:
            assert LD.sell_fill(float(P[0, xr]), P, xr, 75.0, 2.0) == pytest.approx(x)


def test_dated_net():
    from obuy.costs import Costs
    f = LD.dated_net_fn(Costs("dated"), date(2022, 5, 5), 50, False)
    n = f(100.0, 110.0)
    assert 400 < n < 500                     # Rs 500 gross less about Rs 50 of charges
    assert np.isnan(f(np.nan, 110.0))


# ------------------------------------------------------------------------------------------------ the built dataset
DS = LD.DATASET
need = pytest.mark.skipif(not DS.exists(), reason="dataset not built")


@need
def test_dataset_schema_and_span():
    df = pd.read_parquet(DS)
    for c in ("day", "signal_minute", "und", "book", "side", "era", "strike", "lots", "qty", "ret15", "ret30", "ret60",
              "mfe60", "mae60", "y", "x1_net_1x", "x1_net_2x", "x4_net_1x", "x4_net_2x", "app29_net_1x", "app29_net_2x"):
        assert c in df.columns, c
    for f in LF.FEATURES:
        assert f in df.columns, f
    d = pd.to_datetime(df.day).dt.date
    assert d.min() >= date(2021, 8, 1) and d.max() <= date(2026, 11, 13)
    assert set(df.book) <= set(LD.BOOKS10)
    assert not df.duplicated(["day", "und", "book", "t", "side"]).any()
    assert ((df.y == 1) == (df.ret30 > 0)).all()
    assert np.isfinite(df.entry_2x).all()                  # no row without a tradable option minute
    post = d >= date(2024, 11, 20)
    assert df.loc[~post, "app_net_1x"].isna().all()        # the app engine's label only where its stores cover
    assert np.isfinite(df.loc[post, "app_net_1x"]).mean() > 0.95
    assert (df.era == np.where(post, "post", "pre")).all()


@need
def test_parity_with_r197_r196_r198():
    p = json.loads((LD.LIQ / "parity.json").read_text())
    assert p["only_ours"] == 0
    assert p["ours_rows_c"] == p["audit_filled"]          # every audit row with an option minute, nothing more
    assert set(p["only_audit_why"]) <= {"no_fill"}
    assert p["x1_net_max_abs_diff"] < 0.01
    for per, v in p["raw10_walk"].items():
        assert tuple(v["ours"]) == tuple(v["r197"]), per
    assert tuple(p["r196_H"]["ours"]) == tuple(p["r196_H"]["r196"])
