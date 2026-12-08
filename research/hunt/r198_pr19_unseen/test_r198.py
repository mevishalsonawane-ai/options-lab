"""Tests for R198 (PREREG.md): the dated net, the pass bar, PR 19's sizing on a trade list, the config's 2021-2023 window,
and the look-ahead guard (the R72 break and its filters use only closed bars; the 09:20 straddle, the FK inputs and the
fill are known before the entry). Synthetic data only: no lake needed. 29 Nov 2026."""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198study as ST  # noqa: E402  (imports r198cfg first: paths, then R196's modules)
import r198cfg as C  # noqa: E402

import r196rules as R  # noqa: E402
import r195rules as RR  # noqa: E402
import r72rules as P72  # noqa: E402
import liq196data as RD  # noqa: E402
import sim as S29  # noqa: E402


# ------------------------------------------------------------------------------------------------ config
_ATTRS = ("LAST_DAY", "FIRST_SIGNAL", "FIRST_TRADE", "HIST_FROM", "LAST", "RESULTS", "PERIODS")


@pytest.fixture
def r198_window(monkeypatch):
    """init() on R196's shared modules, with every setting and variable it touches put back afterwards (other tests in
    the same session import R196's modules too)."""
    import liq196cfg
    import r196cfg
    import r29cfg
    for m in (r196cfg, liq196cfg, r29cfg):
        for a in _ATTRS:
            if hasattr(m, a):
                monkeypatch.setattr(m, a, getattr(m, a))
    for k in C.ENV:                                # recorded, so point_env()'s values are undone after the test
        if k in os.environ:
            monkeypatch.setenv(k, os.environ[k])
        else:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(ST, "K72", None)
    monkeypatch.setattr(ST, "KL", None)
    return r196cfg, liq196cfg


def test_window_is_2021_2023_and_results_are_ours(r198_window):
    r196cfg, liq196cfg = r198_window
    ours = Path(r196cfg.CACHE) == C.OUT and Path(r196cfg.K29.LAKE) == C.LAKE and Path(liq196cfg.OUT) == C.OUT
    if not ours:                                   # R196 imported first in this session, with its own paths: refused
        with pytest.raises(RuntimeError):
            ST.init()
        return
    K72, KL = ST.init()
    assert K72.FIRST_SIGNAL == date(2021, 1, 1) and K72.LAST == date(2023, 12, 31)
    assert KL.FIRST_TRADE == date(2021, 1, 1) and KL.LAST == date(2023, 12, 31) and K72.K29.LAST_DAY == date(2023, 12, 31)
    assert K72.RESULTS == C.RESULTS and KL.RESULTS == C.RESULTS            # never R196's results folder


def test_paths_are_r198s_and_import_changes_no_environment():
    assert "r198" in str(C.LAKE) and "r198" in str(C.OUT)
    assert set(C.ENV) >= {"IRAALGO_LAKE", "R29_OUT", "R196_CACHE", "R196_OUT", "R196_LAKE"}
    assert all("r198" in v for v in C.ENV.values())


def test_frozen_rules_are_r196s():
    import r196cfg
    assert RR.MAX_OPPOSING_WICK == pytest.approx(0.35) and RR.MIN_BREAK_STRENGTH == pytest.approx(0.50)
    assert R.FK_MIN_RATIO == pytest.approx(0.70) and RD.FK_MIN_RATIO == pytest.approx(0.60)
    assert r196cfg.VARIANTS["B2x"] == (("str", "brk", "wick"), "X1", "MS", False)
    assert r196cfg.VARIANTS["FD"] == (("str", "brk", "wick", "fk"), "X1", "B2", False)
    assert r196cfg.EXITS["X1"][:3] == (0.30, 1000.0, 500.0)


# ------------------------------------------------------------------------------------------------ dated charges
def _manual(entry, exit_px, qty, stt, exch, bse=False):
    tot = 0.0
    for buy, p in ((True, entry), (False, exit_px)):
        v = p * qty
        b, s = (v, 0.0) if buy else (0.0, v)
        txn = v * exch
        sebi = v * 10 / 1e7
        tot += round(20 + s * stt + txn + sebi + b * 0.00003 + (20 + txn + sebi) * 0.18, 2)
    return (exit_px - entry) * qty - tot


def test_dated_net_2022_and_2023_rates():
    assert ST.dated_net(100.0, 110.0, 50, date(2022, 6, 1), False) == pytest.approx(
        _manual(100.0, 110.0, 50, 0.0005, 0.00053 + 0.000005), abs=0.02)
    assert ST.dated_net(100.0, 110.0, 50, date(2023, 6, 1), False) == pytest.approx(
        _manual(100.0, 110.0, 50, 0.000625, 0.000495 + 0.000005), abs=0.02)
    assert ST.dated_net(100.0, 90.0, 10, date(2023, 6, 1), True) == pytest.approx(
        _manual(100.0, 90.0, 10, 0.000625, 0.0005), abs=0.02)


def test_dated_net_cheaper_than_app_rates_then_and_nan_safe():
    app = float(S29.net(np.array([100.0]), np.array([110.0]), np.array([50.0]))[0])
    assert ST.dated_net(100.0, 110.0, 50, date(2022, 6, 1), False) > app          # STT 0.05% then, 0.15% now
    assert np.isnan(ST.dated_net(np.nan, 110.0, 50, date(2022, 6, 1), False))
    assert np.isnan(ST.dated_net(100.0, np.nan, 50, date(2022, 6, 1), False))


# ------------------------------------------------------------------------------------------------ stats and pass bar
def test_stats_adds_2x_t_and_handles_empty():
    s = ST.stats([], [], [])
    assert s["trades"] == 0 and s["day_t_2x"] is None and s["p_2x"] is None
    days = [date(2022, 1, 3), date(2022, 1, 3), date(2022, 1, 4), date(2022, 2, 1)]
    s = ST.stats([100, -50, 200, 30], days, [90, -60, 190, 20])
    assert s["trades"] == 4 and s["net"] == 280 and s["net_2x"] == 240 and s["days"] == 3
    assert s["win"] == 0.75 and s["day_t_2x"] is not None and 0 < s["p_2x"] < 0.5


def test_verdict_bar():
    ok = dict(trades=100, net_2x=5000, day_t_2x=2.1, win=0.60)
    assert ST.verdict(ok, 0.65)["passes"]
    assert not ST.verdict(dict(ok, net_2x=-1), 0.65)["passes"]
    assert not ST.verdict(dict(ok, day_t_2x=1.99), 0.65)["passes"]
    assert not ST.verdict(dict(ok, day_t_2x=None), 0.65)["passes"]
    assert ST.verdict(dict(ok, win=0.55), 0.65)["win_ok"]                     # exactly 10 points: inside
    assert not ST.verdict(dict(ok, win=0.549), 0.65)["win_ok"]
    assert not ST.verdict(dict(ok, win=0.80), 0.65)["win_ok"]                 # too high also fails ("within")
    assert not ST.verdict(dict(trades=0), 0.65)["passes"] and not ST.verdict({}, 0.65)["passes"]


# ------------------------------------------------------------------------------------------------ PR 19 sizing
def test_sized_first_trade_by_1330_and_budget_lots():
    df = pd.DataFrame(dict(day=[date(2022, 1, 3)] * 3 + [date(2022, 1, 4)], time=["13:35", "10:00", "11:00", "13:31"],
                           index="NIFTY", entry=[100.0, 150.0, 50.0, 10.0], qty=50, net=[1.0, 2.0, 3.0, 4.0],
                           net_2x=[0.5, 1.5, 2.5, 3.5]))
    s = ST.sized(df, "R72", "time")
    assert list(s.net) == [2.0]                                             # 10:00 trade; 13:35 / 13:31 too late
    assert list(s.sized_lots) == [2]                                        # Rs 7,500 a lot, Rs 40k: max 2
    assert list(ST.sized(df.assign(entry=1000.0), "LIQ", "time").sized_lots) == [1]    # Rs 50,000 a lot = budget
    assert list(ST.sized(df.assign(entry=1000.2), "LIQ", "time").sized_lots) == [0]    # over the budget: skipped
    assert ST.sized(df.iloc[:0], "LIQ", "time").empty


# ------------------------------------------------------------------------------------------------ look-ahead guard
def _minutes(n_days, seed, jump_day=None, jump_row=None):
    rng = np.random.default_rng(seed)
    d, m, c = [], [], []
    px = 100.0
    for k in range(n_days):
        for r in range(375):
            px += rng.normal(0, 0.05)
            if k == jump_day and r == jump_row:
                px += 5.0
            d.append(738000 + k)
            m.append(r)
            c.append(px)
    c = np.array(c)
    return np.array(d), np.array(m), c - 0.01, c + 0.03, c - 0.03, c


def _breaks(mins):
    bars = {u: R.bars5(*mins[u]) for u in mins}
    P = P72.Panel({u: b for u, b in bars.items()})
    return bars, P72.breadth_breakout(P, 4)


def test_r72_break_and_filters_use_only_closed_bars():
    unds = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
    mins = {u: _minutes(3, i, jump_day=2, jump_row=152) for i, u in enumerate(unds)}
    bars, brk = _breaks(mins)
    D, B = bars["NIFTY"][0], bars["NIFTY"][1]
    hits = [(i, s) for i, s, _ in brk["NIFTY"] if D[i] == 738002 and B[i] == 30]
    assert hits and hits[0][1] == 1                                         # the jump bar (rows 150-154) breaks up
    i = hits[0][0]
    t = 5 * (int(B[i]) + 1) - 1                                             # the signal row: the bar's last minute
    feats = (RR.break_strength(bars["NIFTY"][3], bars["NIFTY"][4], bars["NIFTY"][5], i, 1),
             RR.opposing_wick(*(bars["NIFTY"][k][i] for k in (2, 3, 4, 5)), 1))
    # scramble every minute after the signal row, on every index: the break and its filters must not change
    later = {}
    for j, u in enumerate(unds):
        d, m, o, h, l, c = (x.copy() for x in mins[u])
        after = (d > 738002) | ((d == 738002) & (m > t))
        rng = np.random.default_rng(99 + j)
        c[after] = 50 + rng.random(after.sum()) * 100
        o[after], h[after], l[after] = c[after], c[after] + 1, c[after] - 1
        later[u] = (d, m, o, h, l, c)
    bars2, brk2 = _breaks(later)
    hits2 = [(k, s) for k, s, _ in brk2["NIFTY"] if bars2["NIFTY"][0][k] == 738002 and bars2["NIFTY"][1][k] == 30]
    assert hits2 == hits
    feats2 = (RR.break_strength(bars2["NIFTY"][3], bars2["NIFTY"][4], bars2["NIFTY"][5], i, 1),
              RR.opposing_wick(*(bars2["NIFTY"][k][i] for k in (2, 3, 4, 5)), 1))
    assert feats2 == feats
    # and the entry is the next minute: after the bar has closed
    assert 5 * (int(B[i]) + 1) == t + 1


def test_straddle_0920_known_before_entry():
    s = np.full(375, np.nan)
    s[5], s[30] = 2.0, 2.2
    for t in (0, 4):
        assert np.isnan(R.straddle_vs_0920(s, t)) and np.isnan(RD.straddle_vs_0920(s, t))   # before 09:20: unknown
    v = R.straddle_vs_0920(s, 30)
    s2 = s.copy()
    s2[31:] = 99.0                                                          # later minutes never matter
    assert R.straddle_vs_0920(s2, 30) == v == RD.straddle_vs_0920(s2, 30) == pytest.approx(0.1)
    assert not R.straddle_expanding(R.straddle_vs_0920(s, 6))              # unknown fails
    # a signal whose last minute is before the 09:20 anchor fails the gate (NaN above), so every passing signal has
    # t >= 5 and its entry (t + 1) comes after the anchor; R72 / Liquidity's earliest signal rows are 4 (09:19)
    import liq196cfg
    import r196cfg
    assert r196cfg.FIRST_ENTRY_ROW - 1 == 4 and liq196cfg.WIN_FROM - liq196cfg.OPEN_M - 1 == 4
    assert not R.straddle_expanding(R.straddle_vs_0920(np.r_[np.full(4, 9.0), np.full(371, 1.0)], 4))


def test_fk_inputs_stop_at_the_signal_row():
    rng = np.random.default_rng(3)
    c = 100 + np.cumsum(rng.normal(0, 0.05, 375))
    h, l = c + 0.04, c - 0.04
    t = 120
    a = RD.parkinson_rv_pct(h, l, t)
    h2, l2 = h.copy(), l.copy()
    h2[t + 1:] *= 1.5
    l2[t + 1:] *= 0.5
    assert RD.parkinson_rv_pct(h2, l2, t) == a
    # R72's semi-vol is fed the day's closes at rows <= t (r196study.candidates' `mm <= t`); a longer series differs
    assert R.semi_vol_pct(c[:t + 1], 1) != R.semi_vol_pct(c[:t + 40], 1)


def test_fill_is_the_next_minute_open_and_ignores_earlier_prices():
    P = np.full((5, 375), np.nan)
    P[0, 40:], P[1, 40:], P[2, 40:], P[3, 40:], P[4, 40:] = 100.0, 101.0, 99.0, 100.0, 5000.0
    a = S29.simulate(P, 59, 365, 0.30, 1000.0, 500.0, 1e18, 0.0, 1e18, 60, 50.0, 1.0)
    P2 = P.copy()
    P2[:4, 40:60] = 500.0                                                  # prices up to the signal row: not the fill
    b = S29.simulate(P2, 59, 365, 0.30, 1000.0, 500.0, 1e18, 0.0, 1e18, 60, 50.0, 1.0)
    assert a[0] == b[0] == pytest.approx(round(100.0 * 1.0005, 2) + 0.05)


def test_init_in_a_fresh_process_points_r196_at_2021_2023():
    """The scripts' path: R198 imported first, so R196's modules take R198's lake, cache and window (no data read)."""
    import subprocess
    code = ("import sys; sys.path.insert(0, %r); import r198study as ST; K72, KL = ST.init(); import r198cfg as C; "
            "from datetime import date; from pathlib import Path; "
            "assert Path(K72.CACHE) == C.OUT and Path(KL.OUT) == C.OUT and Path(K72.K29.LAKE) == C.LAKE; "
            "assert Path(K72.K29.OUT) == C.OUT / 'r29'; "
            "assert K72.FIRST_SIGNAL == date(2021, 1, 1) and KL.LAST == date(2023, 12, 31); "
            "assert K72.RESULTS == C.RESULTS and KL.RESULTS == C.RESULTS; print('ok')") % str(Path(__file__).resolve().parent)
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), r.stderr[-2000:]
