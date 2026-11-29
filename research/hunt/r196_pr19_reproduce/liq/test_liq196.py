"""R196 (Liquidity) tests: every new pure function, the simulators' parity with R29, and the look-ahead guard on the
straddle gate. python -m pytest research/hunt/r196_pr19_reproduce/liq -q"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import pytest

import liq196cfg as K
import liq196data as RD
import liq196signals as SG
import liq196sim as SM
import liq196study as ST
import sim as S29

NAN = np.nan


# ------------------------------------------------------------------------------------------------ wick, room
def test_opposing_wick_call_and_put():
    # o 100 h 110 l 95 c 104: range 15, upper wick 6, lower wick 5
    assert SG.opposing_wick(100, 110, 95, 104, 1) == pytest.approx(6 / 15)
    assert SG.opposing_wick(100, 110, 95, 104, -1) == pytest.approx(5 / 15)


def test_opposing_wick_flat_and_nan():
    assert SG.opposing_wick(100, 100, 100, 100, 1) == 0.0
    assert SG.opposing_wick(NAN, 110, 95, 104, 1) == 0.0


def test_passes_wick_is_strict_and_needs_a_side():
    # upper wick exactly 0.35 of the range: refused
    assert not SG.passes_wick(100, 120, 100, 113, 1, 0.35)
    assert SG.passes_wick(100, 120, 100, 114, 1, 0.35)
    assert not SG.passes_wick(100, 120, 100, 114, 0, 0.35)


def test_has_room():
    assert SG.has_room(1, NAN, 100.0, 15.0)
    assert SG.has_room(1, None, 100.0, 15.0)
    assert SG.has_room(1, 115.0, 100.0, 15.0)
    assert not SG.has_room(1, 114.0, 100.0, 15.0)
    assert SG.has_room(-1, 85.0, 100.0, 15.0)
    assert not SG.has_room(-1, 90.0, 100.0, 15.0)


def test_book_signals_too_little_history_is_empty():
    ones = [(date(2025, 1, 2), 555 + i, 100.0, 101.0, 99.0, 100.0) for i in range(30)]
    assert SG.book_signals(ones, date(2025, 1, 2), 15, 15.0) == []


# ------------------------------------------------------------------------------------------------ straddle
def test_straddle_vs_0920_causal_and_missing():
    s = np.full(K.N, NAN)
    s[5], s[20] = 2.0, 2.2
    assert RD.straddle_vs_0920(s, 20) == pytest.approx(0.1)
    assert np.isnan(RD.straddle_vs_0920(s, 4))          # before 09:20 is known: never the future value
    assert np.isnan(RD.straddle_vs_0920(s, 21))         # no value at t
    assert np.isnan(RD.straddle_vs_0920(None, 20))
    s2 = s.copy()
    s2[5] = NAN
    assert np.isnan(RD.straddle_vs_0920(s2, 20))


def test_straddle_vs_0920_reads_nothing_after_t():
    rng = np.random.default_rng(1)
    s = rng.uniform(1, 3, K.N)
    a = RD.straddle_vs_0920(s, 40)
    s[41:] = 999.0
    assert RD.straddle_vs_0920(s, 40) == a


def test_straddle_grid():
    rows = pd.DataFrame(dict(d=[1, 1, 1, 1, 1], m=[5, 5, 6, 6, 6], side=["C", "P", "C", "P", "C"],
                             offset=[0, 0, 0, 1, 0], close=[60.0, 40.0, 70.0, 30.0, 99.0],
                             spot=[1000.0] * 5))
    g = RD.straddle_grid(rows)
    assert g[1][5] == pytest.approx(10.0)               # (60 + 40) / 1000 x 100
    assert np.isnan(g[1][6])                            # no ATM PE at row 6
    assert np.isnan(g[1][7])


# ------------------------------------------------------------------------------------------------ simulators
def _path(rng, n=K.N, start=100.0):
    c = start * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.r_[start, c[:-1]]
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.005, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 0.005, n))
    v = rng.integers(0, 5000, n).astype(float)
    P = np.stack([o, h, l, c, v])
    P[:, rng.integers(0, n, 10)] = NAN                  # gaps
    return P


def test_x1_equals_r29_with_options_off():
    rng = np.random.default_rng(7)
    for _ in range(200):
        P = _path(rng)
        t = int(rng.integers(0, 300))
        qty = float(rng.choice([25, 65, 75, 120]))
        a = S29.simulate(P, t, 365, 0.30, 1000.0, 500.0, S29.INF, 0.0, S29.INF, 60, qty, 1.0)
        b = SM.x1(P, t, 365, 0.30, 1000.0, 500.0, 60, qty, 1.0, SM.INF, SM.INF, 50.0)
        assert a[3] == b[3] and a[2] == b[2]
        np.testing.assert_allclose([a[0], a[1]], [b[0], b[1]], equal_nan=True)


def test_x1_no_fill():
    P = np.full((5, K.N), NAN)
    assert SM.x1(P, 10, 365, 0.3, 1000.0, 500.0, 60, 75.0, 1.0, SM.INF, SM.INF, 50.0)[3] == SM.R_NOFILL


def _flat(px=100.0):
    P = np.full((5, K.N), px)
    P[4] = 10000.0
    return P


def test_x1_net_target():
    P = _flat()
    P[1, 30] = 130.0                                    # one high far above
    e, x, r, why = SM.x1(P, 10, 365, 0.3, 1e18, 0.0, 400, 50.0, 1.0, SM.INF, 1000.0, 60.0)
    assert why == SM.R_TARGET and r == 30
    assert x == pytest.approx(e + 1000.0 / 50.0)


def test_x1_breakeven():
    P = _flat()
    P[:4, 20:25] = 115.0                                # closes +15%: breakeven armed from row 21
    P[2, 25] = 90.0                                     # then a low under the entry (opened above the stop)
    e, x, r, why = SM.x1(P, 10, 365, 0.3, 1e18, 0.0, 400, 50.0, 1.0, 0.10, SM.INF, 60.0)
    assert why == SM.R_BE and r == 25
    assert x < e + 60.0 / 50.0 + 0.2 and x > e - 0.5


def test_be_price_nets_zero():
    e, q, cost, tk = 100.0, 75.0, 55.0, 1.0
    p = SM.be_price(e, q, cost, tk)
    sale = p * 0.999 - 2 * tk * SM.TICK
    assert (sale - e) * q - cost == pytest.approx(0.0, abs=1e-6)


def _ix(v=1000.0):
    return np.full(K.N, v + 1.0), np.full(K.N, v - 1.0)


def test_app_premium_stop():
    P = _flat()
    P[2, 15] = 80.0
    IH, IL = _ix()
    e, x, r, why = SM.app(P, IH, IL, 10, 1, 1000.0, NAN, 15.0, -1, 355, 50.0, 1.0, 50.0)
    assert why == SM.R_STOP and r == 15


def test_app_index_stop_sells_next_open():
    P = _flat()
    IH, IL = _ix()
    IL[14] = 1000.0 - 16.0                              # 16 points under the level, stop 15
    e, x, r, why = SM.app(P, IH, IL, 10, 1, 1000.0, NAN, 15.0, -1, 355, 50.0, 1.0, 50.0)
    assert why == SM.R_IDX and r == 15


def test_app_time_stop_and_square_off():
    P = _flat()
    IH, IL = _ix()
    e, x, r, why = SM.app(P, IH, IL, 10, 1, 1000.0, NAN, 15.0, -1, 355, 50.0, 1.0, 50.0)
    assert why == SM.R_TSTOP and r == 11 + 20            # decided at row 30's close, sold at row 31
    P = _flat()
    P[:4, 12:] = 200.0                                  # far up: time stop passes, then square-off
    e, x, r, why = SM.app(P, IH, IL, 10, 1, 1000.0, NAN, 15.0, -1, 355, 50.0, 1.0, 50.0)
    assert why == SM.R_SQ and r == 355


def test_app_next_level_and_failed_break():
    P = _flat()
    P[:4, 12:] = 200.0
    IH, IL = _ix()
    IH[40] = 1030.0
    assert SM.app(P, IH, IL, 10, 1, 1000.0, 1025.0, 15.0, -1, 355, 50.0, 1.0, 50.0)[2:] == (41, SM.R_NEXT)
    assert SM.app(P, IH, IL, 10, 1, 1000.0, NAN, 15.0, 30, 355, 50.0, 1.0, 50.0)[2:] == (30, SM.R_FB)


def test_app_put_side_index_stop():
    P = _flat()
    IH, IL = _ix()
    IH[13] = 1000.0 + 16.0
    assert SM.app(P, IH, IL, 10, -1, 1000.0, NAN, 15.0, -1, 355, 50.0, 1.0, 50.0)[2:] == (14, SM.R_IDX)


# ------------------------------------------------------------------------------------------------ gates, walk, stats
def test_rank_key_htf_first():
    c = [(5, 4), (15, 1), (30, 0), (15, 2)]
    assert sorted(c, key=lambda x: ST.rank_key(*x)) == [(30, 0), (15, 1), (15, 2), (5, 4)]
    assert sorted(c, key=lambda x: ST.rank_key(*x, order="ltf"))[0] == (5, 4)


def _row(**kw):
    r = dict(short_day=False, room_ok=True, o=100.0, h=110.0, l=99.0, c=109.0, side=1)
    r.update(kw)
    return r


def test_gate_reasons():
    v = ST.VARIANTS["A"]
    assert ST.gate(_row(), v, 0.01, False) is None
    assert ST.gate(_row(short_day=True), v, 0.01, False) == "short_day"
    assert ST.gate(_row(room_ok=False), v, 0.01, False) == "room"
    assert ST.gate(_row(), v, 0.01, True) == "expiry_day"
    assert ST.gate(_row(), ST.VARIANTS["E"], 0.01, True) is None
    assert ST.gate(_row(h=120.0), v, 0.01, False) == "wick"
    assert ST.gate(_row(), v, 0.0, False) == "straddle"
    assert ST.gate(_row(), v, NAN, False) == "straddle"
    assert ST.gate(_row(), ST.VARIANTS["C"], NAN, False) is None


def test_walk_one_position():
    d1, d2 = date(2025, 1, 2), date(2025, 1, 3)
    cands = [dict(day=d1, e=10, k="a"), dict(day=d1, e=10, k="b"), dict(day=d1, e=20, k="c"),
             dict(day=d1, e=31, k="d"), dict(day=d2, e=5, k="e")]

    def sim(c):
        if c["k"] == "a":
            return "no_fill"                            # lost: leaves the book free for b on the same bar
        return dict(k=c["k"], exit_row=c["e"] + 20)
    out, cnt = ST.walk(cands, sim)
    assert [t["k"] for t in out] == ["b", "d", "e"]
    assert cnt == {"busy": 1, "no_fill": 1, "account": 0, "taken": 3}


def test_walk_exit_minute_blocks_same_minute_entry():
    d = date(2025, 1, 2)
    out, cnt = ST.walk([dict(day=d, e=10), dict(day=d, e=30)], lambda c: dict(e=c["e"], exit_row=30))
    assert len(out) == 1 and cnt["busy"] == 1


def test_stats():
    tr = pd.DataFrame(dict(day=[date(2025, 1, 2), date(2025, 1, 2), date(2025, 1, 3), date(2025, 2, 3)],
                           net=[100.0, -50.0, -200.0, 300.0]))
    s = ST.stats(tr)
    assert s["trades"] == 4 and s["days"] == 3 and s["win"] == 0.5 and s["net"] == 150
    assert s["pf"] == pytest.approx(400 / 250, abs=0.01)
    assert s["max_dd"] == 200 and s["worst_day"] == ["2025-01-03", -200] and s["worst_month"] == ["2025-01", -150]
    assert ST.stats(pd.DataFrame(dict(day=[], net=[])))["trades"] == 0


def test_variants_are_the_preregistered_twenty_plus_fk():
    assert len(ST.VARIANTS) == 21 and ST.VARIANTS["FK"]["fk"] == 0.60
    assert ST.VARIANTS["A"]["books"] == K.EX_BN_BOOKS and ST.VARIANTS["A"]["exit"] == "X1"
    assert ST.VARIANTS["B"]["books"] == ("FIN30", "MID15", "NIFTY15", "SENSEX15") and ST.VARIANTS["B"]["straddle"] is None
    assert "BN15" not in ST.VARIANTS["A"]["books"]


def test_periods():
    assert ST.period_of(date(2025, 12, 31), "design") and not ST.period_of(date(2026, 1, 1), "design")
    assert ST.period_of(date(2026, 11, 13), "post") and not ST.period_of(date(2026, 11, 13), "claim")


# ------------------------------------------------------------------------------------------------ report rules
import liq196report as RP  # noqa: E402


def test_verdict_tolerances():
    assert RP.verdict(dict(trades=292, win=0.688, net=120233))[0]
    assert RP.verdict(dict(trades=335, win=0.648, net=90175))[0]          # edges of +-15% / +-4 pts / +-25%
    assert not RP.verdict(dict(trades=336, win=0.688, net=120233))[0]
    assert not RP.verdict(dict(trades=292, win=0.64, net=120233))[0]
    assert not RP.verdict(dict(trades=292, win=0.688, net=90000))[0]
    assert not RP.verdict(dict(trades=0, win=None, net=0))[0]


def test_pick_rule():
    d = lambda w, n: {"design": {"win": w, "net": n}}
    res = {"A": d(0.70, 100.0), "WR1": d(0.80, 80.0), "WR2": d(0.69, 200.0), "WR3": d(0.75, 74.0), "WR4": d(0.71, 90.0)}
    assert RP.pick(res) == "WR4"
    assert RP.pick({"A": d(0.7, 100.0), "WR1": d(0.6, 500.0)}) is None


# ------------------------------------------------------------------------------------------------ FK Parkinson (Amendment A)
def test_parkinson_rv_pct_formula_and_window():
    h, l = np.full(K.N, NAN), np.full(K.N, NAN)
    h[:40], l[:40] = 101.0, 100.0
    r = np.log(1.01)
    want = np.sqrt(r * r / (4 * np.log(2))) * np.sqrt(252 * 375) * 100
    assert RD.parkinson_rv_pct(h, l, 39) == pytest.approx(want)
    h[:10] = 200.0                                       # outside the last 30 bars: no effect
    assert RD.parkinson_rv_pct(h, l, 39) == pytest.approx(want)


def test_parkinson_needs_15_bars_and_reads_nothing_after_t():
    h, l = np.full(K.N, 101.0), np.full(K.N, 100.0)
    assert np.isnan(RD.parkinson_rv_pct(h, l, 13))       # 14 bars
    assert np.isfinite(RD.parkinson_rv_pct(h, l, 14))
    a = RD.parkinson_rv_pct(h, l, 50)
    h[51:] = 500.0
    assert RD.parkinson_rv_pct(h, l, 50) == a
    l[45] = 0.0                                          # invalid bars skipped
    assert np.isfinite(RD.parkinson_rv_pct(h, l, 50))


def test_fk_ratio():
    assert RD.fk_ratio(12.0, 20.0) == pytest.approx(0.6)
    assert RD.fk_ratio(0.6, 0.5) == pytest.approx(0.6)   # IV floored at 1
    assert np.isnan(RD.fk_ratio(NAN, 20.0)) and np.isnan(RD.fk_ratio(10.0, 0.0)) and np.isnan(RD.fk_ratio(-1.0, 10.0))


def test_gate_fk():
    v = ST.VARIANTS["FK"]
    assert ST.gate(_row(), v, 0.01, False, 0.60) is None
    assert ST.gate(_row(), v, 0.01, False, 0.59) == "fk"
    assert ST.gate(_row(), v, 0.01, False, NAN) == "fk"
    assert ST.gate(_row(), ST.VARIANTS["A"], 0.01, False, NAN) is None
