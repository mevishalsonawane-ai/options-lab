"""R197 (fk_liq) tests: every new pure function, the shared walk's parity with R196's walks, and the look-ahead guards
(the walk-forward never sees its test quarter; the FK ratios and the ablation facts never read past the signal minute).

    python -m pytest research/hunt/r197_gemini_catalogue/fk_liq -q
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import pytest

import r197cfg as K
import r197rules as R
import liq196data as RD
import liq196study as ST
import r196rules as R72R

NAN = np.nan


# ------------------------------------------------------------------------------------------------ small rules
def test_min_bars_for():
    assert R.min_bars_for(30) == 15
    assert R.min_bars_for(45) == 23
    assert R.min_bars_for(20) == 10


def test_subhl_call_and_put():
    h = [10, 11, 12, 13]
    l = [9, 8, 10, 11]          # low at minute 1, high at minute 3
    assert R.subhl_pass(h, l, 1)
    assert not R.subhl_pass(h, l, -1)
    h2 = [13, 12, 11, 10]
    l2 = [12, 11, 10, 9]        # high first, low last: a put's order
    assert R.subhl_pass(h2, l2, -1)
    assert not R.subhl_pass(h2, l2, 1)


def test_subhl_same_minute_empty_nan_side0():
    assert not R.subhl_pass([10, 12, 10], [9, 8, 9.5], 1)       # high and low both at minute 1
    assert not R.subhl_pass([], [], 1)
    assert not R.subhl_pass([NAN, NAN], [NAN, NAN], 1)
    assert not R.subhl_pass([10, 11], [9, 8], 0)
    assert R.subhl_pass([NAN, 10, 12], [NAN, 9, 11], 1)         # NaN minutes ignored


def test_body_pass():
    assert R.body_pass(100, 110, 99, 108, 1)        # body 8 of 11
    assert not R.body_pass(100, 110, 99, 108, -1)   # body against a put
    assert R.body_pass(108, 110, 99, 100, -1)
    assert R.body_pass(100, 110, 100, 105, 1)       # exactly 0.50 passes
    assert not R.body_pass(100, 100, 100, 100, 1)   # flat
    assert not R.body_pass(NAN, 110, 99, 108, 1)


def test_ema_and_pass():
    e = R.ema([10, 10, 10])
    assert np.allclose(e, 10)
    e = R.ema([0.0, 21.0], 20)                      # alpha 2/21: 0 + 2/21 * 21 = 2
    assert e[1] == pytest.approx(2.0)
    e = R.ema([NAN, 5.0, NAN, 7.0], 1)              # alpha 1: follows the closes, NaN carries
    assert np.isnan(e[0]) and e[1] == 5 and e[2] == 5 and e[3] == 7
    assert R.ema_pass(11, 10, 1) and not R.ema_pass(11, 10, -1)
    assert R.ema_pass(9, 10, -1) and not R.ema_pass(NAN, 10, 1) and not R.ema_pass(10, 10, 1)


def test_ema_is_causal():
    x = np.arange(50, dtype=float)
    a = R.ema(x)
    y = x.copy()
    y[30:] = 1e6
    b = R.ema(y)
    assert np.allclose(a[:30], b[:30])


def test_oi_unwind():
    oi = np.full(375, NAN)
    oi[10], oi[40] = 1000, 900
    assert R.oi_unwind(oi, 40, 30)
    oi[40] = 1100
    assert not R.oi_unwind(oi, 40, 30)
    assert not R.oi_unwind(oi, 20, 30)               # t < lookback
    assert not R.oi_unwind(None, 40, 30)
    oi[40] = NAN
    assert not R.oi_unwind(oi, 40, 30)


def test_dte_days():
    e = [100, 107, 114]
    assert R.dte_days(101, e) == 6
    assert R.dte_days(107, e) == 0
    assert np.isnan(R.dte_days(115, e))
    assert np.isnan(R.dte_days(1, []))


# ------------------------------------------------------------------------------------------------ systems
D1, D2 = date(2026, 1, 5), date(2026, 1, 6)


def _c(arm, day, er, exit_row, ok=True, cost=10_000.0, und="NIFTY", order=0.0, fkn=1.0, net=100.0):
    return dict(arm=arm, day=day, er=er, exit_row=exit_row, ok=ok, cost=cost, und=und, order=order, fkn=fkn, net=net,
                net_2x=net - 5)


def test_first_per_day_skips_unusable_and_late():
    c = pd.DataFrame([_c("LIQ", D1, 10, 20, ok=False), _c("LIQ", D1, 30, 40, net=7), _c("LIQ", D1, 20, 25, net=5, order=1),
                      _c("LIQ", D2, 260, 270), _c("LIQ", D2, 300, 310)])
    x = R.first_per_day(c, 255)
    assert list(x.net) == [5]                       # D1: the unusable 10 skipped, 20 first; D2: all after 13:30


def test_first_per_day_ties_by_order():
    c = pd.DataFrame([_c("R72", D1, 10, 20, order=-0.6, net=1), _c("R72", D1, 10, 20, order=-0.9, net=2)])
    assert list(R.first_per_day(c).net) == [2]      # higher break strength first


def test_shared_walk_busy_and_tiebreaks():
    c = pd.DataFrame([_c("R72", D1, 10, 30, net=1, fkn=1.1), _c("LIQ", D1, 10, 15, net=2, fkn=1.5),
                      _c("LIQ", D1, 30, 40, net=3), _c("R72", D1, 31, 50, net=4)])
    a = R.shared_walk(c, "liq")
    assert list(a.net) == [2, 3]                    # LIQ first at 10 (exit 15), then 30 (exit 40); 31 busy
    b = R.shared_walk(c, "r72")
    assert list(b.net) == [1, 4]                    # R72 at 10 (exit 30): 30 busy (er <= exit), 31 free
    f = R.shared_walk(c, "fk")
    assert list(f.net) == [2, 3]                    # higher fkn first
    with pytest.raises(ValueError):
        R.shared_walk(c, "x")


def test_shared_walk_caps_and_day_reset():
    c = pd.DataFrame([_c("R72", D1, 10, 11, cost=60_000, net=1), _c("R72", D1, 12, 13, net=2),
                      _c("R72", D1, 14, 15, net=3), _c("R72", D1, 16, 17, net=4), _c("R72", D1, 18, 19, net=5),
                      _c("R72", D1, 20, 21, und="SENSEX", net=6), _c("R72", D2, 5, 400, net=7)])
    a = R.shared_walk(c, "liq", cap_r72=56_000, max_per_index_day=3)
    assert list(a.net) == [2, 3, 4, 6, 7]           # cost cap, 3 a day per index, new day frees the slot
    b = R.shared_walk(c, "liq", max_per_day=1)
    assert list(b.net) == [2, 7]


def test_shared_walk_equals_r196_s1_walk():
    rng = np.random.default_rng(1)
    rows = []
    for k in range(400):
        er = int(rng.integers(5, 300))
        rows.append(dict(arm="R72", day=date(2025, 1, 1) + timedelta(days=int(rng.integers(0, 20))), er=er,
                         exit_row=er + int(rng.integers(0, 60)), ok=bool(rng.random() > 0.1),
                         cost=float(rng.uniform(5_000, 70_000)), und=str(rng.choice(["NIFTY", "SENSEX", "FINNIFTY"])),
                         brk=float(rng.uniform(0.5, 3)), fkn=1.0, net=float(k)))
    df = pd.DataFrame(rows)
    df["order"] = -df.brk
    mine = R.shared_walk(df, "liq", 56_000, 3)
    recs = [dict(r, filled=r["ok"]) for r in df.to_dict("records")]
    ref = R72R.walk(recs, "S1", cap=56_000, max_per_index_day=3)
    assert sorted(mine.net) == sorted(t["net"] for t in ref)


def test_shared_walk_equals_r196_liq_walk():
    rng = np.random.default_rng(2)
    rows = []
    for k in range(300):
        e = int(rng.integers(5, 300))
        rows.append(dict(arm="LIQ", day=date(2025, 2, 1) + timedelta(days=int(rng.integers(0, 15))), er=e, e=e,
                         exit_row=e + int(rng.integers(0, 60)), ok=bool(rng.random() > 0.15), cost=1.0, und="NIFTY",
                         order=float(rng.integers(-30, 0) * 100 + rng.integers(0, 8)), fkn=1.0, net=float(k)))
    df = pd.DataFrame(rows)
    mine = R.shared_walk(df, "liq")
    cands = sorted(df.to_dict("records"), key=lambda c: (c["day"], c["e"], c["order"]))
    ref, _ = ST.walk(cands, lambda c: dict(c) if c["ok"] else "no_fill")
    assert sorted(mine.net) == sorted(t["net"] for t in ref)


# ------------------------------------------------------------------------------------------------ statistics
def test_summary_and_day_t():
    tr = pd.DataFrame(dict(day=[D1, D1, D2, date(2026, 2, 2)], net=[100.0, -50.0, 200.0, -300.0]))
    s = R.summary(tr)
    assert s["trades"] == 4 and s["days"] == 3 and s["net"] == -50 and s["win"] == 0.5
    assert s["pf"] == round(300 / 350, 2)
    assert s["max_dd"] == 300                       # equity 0, 50, 250, -50
    assert s["worst_month"] == ["2026-02", -300]
    assert R.summary(None)["trades"] == 0
    assert R.day_t([1.0, 1.0, 1.0]) is None
    assert R.day_t([1.0, 2.0]) is None


def test_paired_day_test_and_bh():
    raw = pd.DataFrame(dict(day=[D1, D2, date(2026, 1, 7), date(2026, 1, 8)], net=[0.0, 0, 0, 0]))
    f = pd.DataFrame(dict(day=[D1, D2, date(2026, 1, 7), date(2026, 1, 8)], net=[10.0, 12, 9, 11]))
    p = R.paired_day_test(f, raw)
    assert p["days"] == 4 and p["t"] > 5 and p["p"] < 0.01
    q = R.bh({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert q["a"] == pytest.approx(0.03) and q["b"] == pytest.approx(0.04) and q["c"] == pytest.approx(0.04)
    assert q["d"] is None


# ------------------------------------------------------------------------------------------------ look-ahead guards
def _records(seed=0):
    rng = np.random.default_rng(seed)
    days = [date(2024, 7, 1) + timedelta(days=i) for i in range(0, 840)]
    rec = {}
    for w in (20, 30):
        for t in (0.5, 0.6, 0.7):
            pick = rng.random(len(days)) < 0.3
            rec[(w, t)] = pd.DataFrame(dict(day=[d for d, p in zip(days, pick) if p],
                                            net=rng.normal(50 * t + w, 400, int(pick.sum()))))
    return rec


def test_walk_forward_never_sees_its_quarter():
    rec = _records()
    st, picks = R.walk_forward(rec, K.QUARTERS, (30, 0.6), 30)
    for (lab, a, b), pk in zip(K.QUARTERS, picks):
        noisy = {}
        for cfg, df in rec.items():
            x = df.copy()
            fut = x.day >= a
            x.loc[fut, "net"] = np.random.default_rng(9).normal(0, 1e6, int(fut.sum()))   # the test quarter and later
            noisy[cfg] = x
        cfg2, _, _ = R.select_config(noisy, a, 30, (30, 0.6))
        assert list(cfg2) == pk["config"], lab
    for lab, a, b in K.QUARTERS:
        assert (st[st.quarter == lab].day >= a).all() and (st[st.quarter == lab].day <= b).all()


def test_select_config_uses_only_days_before(monkeypatch):
    seen = []
    real = R.day_t

    def spy(d):
        seen.append(len(d))
        return real(d)
    rec = _records(3)
    cut = date(2025, 10, 1)
    monkeypatch.setattr(R, "day_t", spy)
    R.select_config(rec, cut, 30, None)
    n_before = [int((df.day < cut).sum()) for df in rec.values()]
    assert seen and all(s <= max(n_before) for s in seen)


def test_select_config_min_trades_fallback_and_ties():
    rec = {(30, 0.6): pd.DataFrame(dict(day=[date(2024, 7, 1)], net=[1.0]))}
    assert R.select_config(rec, date(2025, 1, 1), 30, (30, 0.6))[0] == (30, 0.6)
    days = [date(2024, 7, 1) + timedelta(days=i) for i in range(40)]
    df = pd.DataFrame(dict(day=days, net=np.r_[np.full(20, 100.0), np.full(20, 50.0)]))
    rec = {(30, 0.6): df, (20, 0.7): df.copy(), (45, 0.7): df.copy()}
    assert R.select_config(rec, date(2025, 1, 1), 30, None)[0] == (20, 0.7)   # equal t: higher thr, shorter window


def test_fk_ratios_do_not_read_past_t():
    rng = np.random.default_rng(4)
    h = 100 + rng.random(375)
    l = h - rng.random(375)
    for w in K.WINDOWS:
        a = RD.parkinson_rv_pct(h, l, 120, w, R.min_bars_for(w))
        h2, l2 = h.copy(), l.copy()
        h2[121:], l2[121:] = 1e6, 1.0
        assert RD.parkinson_rv_pct(h2, l2, 120, w, R.min_bars_for(w)) == pytest.approx(a)
    c = 100 + np.cumsum(rng.normal(0, 0.1, 200))
    for w in K.WINDOWS:
        a = R72R.semi_vol_pct(c[:121], 1, window=w, min_bars=R.min_bars_for(w))
        assert a is not None and a > 0


def test_early_signal_unknown_with_long_window():
    h = np.full(375, 101.0)
    l = np.full(375, 100.0)
    assert np.isnan(RD.parkinson_rv_pct(h, l, 15, 45, R.min_bars_for(45)))   # 16 bars < 23
    assert np.isfinite(RD.parkinson_rv_pct(h, l, 15, 30, R.min_bars_for(30)))


# ------------------------------------------------------------------------------------------------ results (if built)
RES = K.RESULTS


@pytest.mark.skipif(not (RES / "r197_fk.json").exists(), reason="results not built")
def test_results_parity_with_r196():
    r = json.loads((RES / "r197_fk.json").read_text())["checks"]
    assert r["r72_alone_vs_F1s"]["r197"] == r["r72_alone_vs_F1s"]["r196"]
    assert r["r72_alone_vs_F1s"]["net_r197"] == r["r72_alone_vs_F1s"]["net_r196"]
    assert r["liq_alone_vs_FK"]["r197"] == r["liq_alone_vs_FK"]["r196"]
    assert r["combine_jan_oct_2026"]["trades"] == 113 and r["combine_jan_oct_2026"]["net"] == 65230
    q = json.loads((RES / "r197_liqbooks.json").read_text())["checks"]
    for v in q.values():
        assert v["r197"] == v["r196"] and v["net_r197"] == v["net_r196"]
