"""R226 tests (PREREG "Tests in code"). Pure parts run anywhere; the parts that read the local caches (the plan, the run
and scramble files, R218's cubes) skip when those are absent.

    python3 -m pytest research/hunt/r226_pynecore/test_r226.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226data as DA  # noqa: E402
import r226run as RN  # noqa: E402
import r226scramble as SC  # noqa: E402

FIX = HERE / "tests_fixture" / "pyne_synth.json"


# ================================================================================================ PyneCore vs numpy
def _fixture():
    d = json.loads(FIX.read_text())
    b = d["bars"]
    df = pd.DataFrame(dict(ts=pd.to_datetime(b["ts"]), open=b["open"], high=b["high"], low=b["low"], close=b["close"]))
    return df, d["trades"]


def _rma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    out[n - 1] = np.mean(x[:n])
    for k in range(n, len(x)):
        out[k] = out[k - 1] + (x[k] - out[k - 1]) / n
    return out


def supertrend_entries(df, period=10, mult=3.0):
    """Independent re-implementation of 'SuperTrend STRATEGY' (P5Gu6F8k) at its defaults: ATR = RMA(TR, 10), source hl2,
    the ratcheting bands, a flip enters (long on up, short on down) at the next bar's open."""
    h, l, c = df.high.values, df.low.values, df.close.values
    tr = np.r_[h[0] - l[0], np.maximum.reduce([h[1:] - l[1:], abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])])]
    atr = _rma(tr, period)
    src = (h + l) / 2
    n = len(c)
    up, dn, trend = np.full(n, np.nan), np.full(n, np.nan), np.ones(n, int)
    out = []
    for k in range(n):
        u = src[k] - mult * atr[k]
        d = src[k] + mult * atr[k]
        u1 = up[k - 1] if k > 0 and np.isfinite(up[k - 1]) else u
        d1 = dn[k - 1] if k > 0 and np.isfinite(dn[k - 1]) else d
        if k > 0 and np.isfinite(u1) and c[k - 1] > u1:
            u = max(u, u1)
        if k > 0 and np.isfinite(d1) and c[k - 1] < d1:
            d = min(d, d1)
        up[k], dn[k] = u, d
        tp = trend[k - 1] if k > 0 else 1
        t = tp
        if tp == -1 and np.isfinite(d1) and c[k] > d1:
            t = 1
        elif tp == 1 and np.isfinite(u1) and c[k] < u1:
            t = -1
        trend[k] = t
        if k > 0 and k + 1 < n:
            if t == 1 and trend[k - 1] == -1:
                out.append((df.ts.iloc[k + 1], 1))
            elif t == -1 and trend[k - 1] == 1:
                out.append((df.ts.iloc[k + 1], -1))
    return out


def donchian_entries(df, length=20):
    """Independent re-implementation of 'Donchain BO' (fF9nC8iP) at its defaults: long when the close crosses over the
    previous bar's 20-bar highest high; closed when the close crosses under the previous 20-bar lowest low; long only,
    one position, market orders at the next bar's open."""
    h, l, c = df.high.values, df.low.values, df.close.values
    n = len(c)
    up = pd.Series(h).rolling(length).max().values
    lo = pd.Series(l).rolling(length).min().values
    out, pos, pend = [], False, None
    for k in range(n):
        if pend is not None:                       # the order placed on the last bar fills at this bar's open
            pos = pend
            pend = None
        if k < 2:
            continue
        x_over = c[k] > up[k - 1] and c[k - 1] <= up[k - 2]
        x_under = c[k] < lo[k - 1] and c[k - 1] >= lo[k - 2]
        if x_over and not pos and k + 1 < n:
            out.append((df.ts.iloc[k + 1], 1))
            pend = True
        elif x_under and pos:
            pend = False
    return out


@pytest.mark.parametrize("stem,fn", [("strategy_supertrend_strategy_P5Gu6F8k", supertrend_entries),
                                     ("strategy_donchain_breakout_fF9nC8iP", donchian_entries)])
def test_signals_match_pynecore(stem, fn):
    df, trades = _fixture()
    t = trades[stem]
    pyne = [(pd.Timestamp(e), int(s)) for e, s in zip(t["et"], t["side"])]
    mine = [(pd.Timestamp(e).tz_convert("Asia/Kolkata") if pd.Timestamp(e).tzinfo else pd.Timestamp(e), s)
            for e, s in fn(df)]
    assert len(pyne) >= 10
    assert [(str(a), b) for a, b in pyne] == [(str(a), b) for a, b in mine]


def test_fixture_entries_fill_at_next_bar_open():
    df, trades = _fixture()
    op = dict(zip(df.ts.astype(str), df.open))
    t = trades["strategy_supertrend_strategy_P5Gu6F8k"]
    for e, p in zip(t["et"], t["ep"]):
        assert abs(op[str(pd.Timestamp(e))] - p) < 0.06          # market orders: the next bar's open


# ================================================================================================ mapping
class FakeMarket:
    def __init__(self, day="2025-03-04"):
        self.days = np.array([pd.Timestamp(day).toordinal()])
        rng = np.random.default_rng(1)
        c = 22000 + np.cumsum(rng.normal(0, 3, 375))
        o = np.r_[22000, c[:-1]]
        self.idx = np.stack([o, np.maximum(o, c) + 1, np.minimum(o, c) - 1, c])[None]
        self.step = 50.0

    def day_index(self, o):
        return 0 if o == self.days[0] else -1


def _tr(et, ep, xt="", xp=np.nan, side=1):
    return dict(n=1, side=[side], et=[et], ep=[ep], xt=[xt], xp=[xp])


def test_map_open_fill_previous_minute():
    import r226study as ST
    m = FakeMarket()
    b = 30                                                   # 09:45 bar
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]))
    assert ST.map_trades(tr, m, 15) == [(0, b - 1, 1, -1, "ok")]


def test_map_first_bar_decides_at_0915_close():
    import r226study as ST
    m = FakeMarket()
    tr = _tr("2025-03-04T09:15:00+0530", float(m.idx[0, 0, 0]))
    assert ST.map_trades(tr, m, 15)[0][1] == 0              # bought at 09:16's open, never at 09:15's


def test_map_intrabar_fill_first_touching_minute():
    import r226study as ST
    m = FakeMarket()
    b = 60
    r = b + 7
    px = float((m.idx[0, 1, r] + m.idx[0, 2, r]) / 2)
    lo, hi = m.idx[0, 2, b:r], m.idx[0, 1, b:r]
    if ((lo - 0.06 <= px) & (px <= hi + 0.06)).any():           # an earlier minute touched it: that one decides
        r = b + int(np.argmax((lo - 0.06 <= px) & (px <= hi + 0.06)))
    tr = _tr("2025-03-04T10:15:00+0530", px)
    got = ST.map_trades(tr, m, 15)[0]
    assert got[1] == r and got[1] >= b


def test_map_no_touch_is_dropped():
    import r226study as ST
    m = FakeMarket()
    tr = _tr("2025-03-04T10:15:00+0530", 99999.0)
    assert ST.map_trades(tr, m, 15)[0][4] == "no_touch"


def test_map_exits_same_day_only():
    import r226study as ST
    m = FakeMarket()
    b, xb = 30, 90
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]), "2025-03-04T10:45:00+0530", float(m.idx[0, 0, xb]))
    assert ST.map_trades(tr, m, 15)[0][3] == xb             # sold at that minute's open
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]), "2025-03-05T10:45:00+0530", 22000.0)
    assert ST.map_trades(tr, m, 15)[0][3] == -1             # a later session: the square-off comes first
    xp = float(m.idx[0, 1, xb + 3])                          # a stop inside the bar: next minute after the first touch
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]), "2025-03-04T10:45:00+0530", xp)
    x = ST.map_trades(tr, m, 15)[0][3]
    assert xb + 1 <= x <= xb + 4


def test_unknown_day_skipped():
    import r226study as ST
    m = FakeMarket()
    assert ST.map_trades(_tr("2025-03-05T09:45:00+0530", 1.0), m, 15) == []


def test_strike_rule():
    import r226study as ST
    assert ST.strike(22012.0, 1, 50, "ATM") == 22000 and ST.strike(22012.0, -1, 50, "ATM") == 22000
    assert ST.strike(22012.0, 1, 50, "ITM1") == 21950       # CE one step below
    assert ST.strike(22012.0, -1, 50, "ITM1") == 22050      # PE one step above
    assert np.isnan(ST.strike(np.nan, 1, 50, "ATM"))


# ================================================================================================ settings
TOML = """[script]
#overlay = true

# Input Settings

[inputs.FromYear]
# input_type: "int"
#     defval: 2018
#      title: "From Year"
#value =

[inputs.showsignals]
# input_type: "bool"
#     defval: false
#value =

[inputs.Periods]
# input_type: "int"
#     defval: 10
#      title: "ATR Period"
#     minval: 1
#value =

[inputs.Multiplier]
# input_type: "float"
#     defval: 3.0
#      title: "ATR Multiplier"
#value =
"""


def test_main_input_rule():
    ins = RN.toml_inputs(TOML)
    assert [i["name"] for i in ins] == ["FromYear", "showsignals", "Periods", "Multiplier"]
    mi = RN.main_input(ins)
    assert mi["name"] == "Periods"                          # a length, not the date field
    assert RN.neighbours(mi) == (5, 20)
    assert RN.main_input([dict(name="FromYear", type="int", defval="2018", title="From Year", minval=None,
                               maxval=None)]) is None


def test_neighbours_clipped_and_float():
    i = dict(name="len", type="int", defval="3", title="Length", minval="2", maxval="5")
    assert RN.neighbours(i) == (2, 5)
    f = dict(name="mult", type="float", defval="3.0", title="Band", minval=None, maxval=None)
    assert RN.neighbours(f) == (1.5, 6.0)


def test_setting_script_overrides_one_input(tmp_path, monkeypatch):
    monkeypatch.setattr(RN, "SCR", tmp_path)
    (tmp_path / "strategy_x.py").write_text("# script\n")
    (tmp_path / "strategy_x.toml").write_text(TOML)
    assert RN.setting_script("strategy_x", "s0", {}) == "strategy_x"
    name = RN.setting_script("strategy_x", "s1", {"Periods": 5})
    assert name == "strategy_x__s1"
    assert (tmp_path / "strategy_x__s1.py").read_text() == "# script\n"          # byte-for-byte copy
    t = (tmp_path / "strategy_x__s1.toml").read_text()
    blk = t[t.index("[inputs.Periods]"):t.index("[inputs.Multiplier]")]
    assert "value = 5" in blk and "#value =" not in blk
    assert t.count("value = ") == 1                                              # nothing else changed


def test_slice_partition():
    items = list(range(10))
    parts = [RN._slice(items, f"{k}/4") for k in range(1, 5)]
    assert sorted(sum(parts, [])) == items and parts[0] == [0, 4, 8]


def test_parse_trades(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text("Trade #,Bar Index,Type,Signal,Date/Time,Price INR,Contracts,Profit INR\n"
                 "1,26,Entry short,SELL,2021-06-02T09:30:00+0530,15502.1,1,-55.7\n"
                 "1,48,Exit short,BUY,2021-06-02T15:00:00+0530,15557.8,1,-55.7\n"
                 "2,48,Entry long,BUY,2021-06-02T15:00:00+0530,15557.8,1,95.6\n")
    t = RN.parse_trades(f)
    assert t["n"] == 2 and t["side"] == [-1, 1] and t["xt"] == ["2021-06-02T15:00:00+0530", ""]


# ================================================================================================ scramble
def test_scrambled_changes_only_after_cut():
    x = pd.DataFrame(dict(ts=pd.date_range("2025-03-03 09:15", periods=600, freq="min", tz="Asia/Kolkata"),
                          open=22000.0, high=22001.0, low=21999.0, close=22000.0))
    cut = x.ts.iloc[300]
    y = SC.scrambled(x, cut, np.random.default_rng(0))
    pd.testing.assert_frame_equal(x.iloc[:301], y.iloc[:301])
    assert (y.close.iloc[301:] != x.close.iloc[301:]).any()
    assert (y.high >= y[["open", "close"]].max(axis=1) - 1e-9).all()


def test_entries_before_cut():
    cut = pd.Timestamp("2025-03-04T10:00:00+0530")
    tr = dict(n=3, et=["2025-03-04T09:30:00+0530", "2025-03-04T09:45:00+0530", "2025-03-04T10:00:00+0530"],
              side=[1, -1, 1], ep=[1.0, 2.0, 3.0])
    got = SC.entries_before(tr, cut, 15)
    assert [g[1] for g in got] == [1, -1]                   # the 09:45 bar ends at 10:00: still before the cut


# ================================================================================================ account rules and rank
def test_walk_limits():
    sys.path.insert(0, str(HERE.parent / "r218_small_account"))
    import r218sim as SM
    day = np.array([1, 1, 1, 1]); t = np.array([10, 20, 100, 200]); uo = np.zeros(4, int)
    ef = np.array([11, 21, 101, 201]); xr = np.array([50, 60, 150, 250]); net = np.array([100.0, 50.0, 10.0, 5.0])
    take = SM.walk(day, t, uo, ef, xr, net)
    assert take.tolist() == [True, False, True, False]     # one at a time, at most 2 a day
    take = SM.walk(day, t, uo, ef, xr, np.array([-2500.0, 50.0, 10.0, 5.0]))
    assert take.tolist() == [True, False, False, False]    # the day's -Rs 2,000 cap


def test_rank_key():
    import r226study as ST
    a = dict(years_profit=6, q=0.5, net2=10)
    b = dict(years_profit=5, q=0.01, net2=99)
    c = dict(years_profit=6, q=0.2, net2=1)
    assert sorted([a, b, c], key=ST.rank_key) == [c, a, b]


# ================================================================================================ caches (skip if absent)
needs_plan = pytest.mark.skipif(not RN.PLAN.exists(), reason="no local plan (outside git)")


@needs_plan
def test_variant_count():
    import r226study as ST
    V = ST.variants()
    assert len(V) == 45_144
    assert len({v["id"] for v in V}) == len(V)


@needs_plan
def test_lookahead_scramble_every_strategy():
    """The scramble ran for every strategy; a strategy is look-ahead clean only when both cuts ran and no entry before the
    cut changed; per_strategy.csv carries exactly that verdict."""
    scr = RN.CACHE / "scramble"
    if not scr.exists() or len(list(scr.glob("strategy_*.json"))) < 449:
        pytest.skip("scramble not finished")
    per = HERE / "results" / "per_strategy.csv"
    d = pd.read_csv(per) if per.exists() else None
    for s in RN.stems():
        r = json.loads((scr / f"{s}.json").read_text())
        oks = [c for c in r["cuts"].values() if c["status"] == "ok"]
        assert r["clean"] == (bool(oks) and all(c["changed"] == 0 for c in oks))
        if d is not None:
            v = d.loc[d.stem == s, "lookahead_clean"].iloc[0]
            assert (v is True or v == True) == r["clean"]   # noqa: E712


# ================================================================================================ 7 Dec fixes
def test_first_diff_names_the_extra_entry_when_one_list_is_a_prefix():
    a = [("t1", 1, 10.0)]
    b = [("t1", 1, 10.0), ("t2", -1, 11.0)]
    assert SC._first_diff(a, a) is None
    assert SC._first_diff(a, b) == [None, ("t2", -1, 11.0)]
    assert SC._first_diff(b, a) == [("t2", -1, 11.0), None]
    assert SC._first_diff([], b) == [None, ("t1", 1, 10.0)]
    assert SC._first_diff([("t1", 1, 10.0)], [("t1", 1, 9.0)]) == [("t1", 1, 10.0), ("t1", 1, 9.0)]


def test_security_args_map_pine_daily_weekly_monthly_spellings(monkeypatch, tmp_path):
    """Pine asks for "D" / "W" / "M"; PyneCore matches the timeframe text literally, so both spellings are passed."""
    monkeypatch.setattr(RN.DA, "WORK", tmp_path)
    (tmp_path / "data").mkdir()
    for t in ("5", "1D", "1W", "1M"):
        (tmp_path / "data" / f"{RN.DA.data_name('NIFTY', t)}.ohlcv").write_bytes(b"")
    args = RN._sec_args("NIFTY")
    pairs = [args[i + 1] for i in range(0, len(args), 2)]
    assert all(args[i] == "--security" for i in range(0, len(args), 2))
    for alias, t in (("D", "1D"), ("W", "1W"), ("M", "1M"), ("1D", "1D"), ("5", "5")):
        assert f"{alias}={RN.DA.data_name('NIFTY', t)}" in pairs
    assert not any(p.startswith("3M=") or p.startswith("12M=") for p in pairs)   # absent files are not passed


def test_map_close_fill_with_process_orders_on_close_is_decided_at_bar_close():
    """Amendment C: with process_orders_on_close a fill at the bar's close never maps to an earlier minute that touched it."""
    import r226study as ST
    m = FakeMarket()
    b = 60
    close = float(m.idx[0, 3, b + 14])
    m.idx[0, 1, b + 2] = max(m.idx[0, 1, b + 2], close + 1)     # an earlier minute in the bar touches the close price
    m.idx[0, 2, b + 2] = min(m.idx[0, 2, b + 2], close - 1)
    tr = _tr("2025-03-04T10:15:00+0530", close)
    assert ST.map_trades(tr, m, 15, poc=True)[0][1] == b + 14   # decided on the bar's last minute, bought the minute after
    assert ST.map_trades(tr, m, 15)[0][1] <= b + 2               # without the flag: the old first-touch rule


def test_map_close_exit_with_poc_sells_after_bar_close():
    import r226study as ST
    m = FakeMarket()
    b, xb = 30, 90
    xp = float(m.idx[0, 3, xb + 14])
    m.idx[0, 1, xb] = max(m.idx[0, 1, xb], xp + 1)
    m.idx[0, 2, xb] = min(m.idx[0, 2, xb], xp - 1)
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]), "2025-03-04T10:45:00+0530", xp)
    assert ST.map_trades(tr, m, 15, poc=True)[0][3] == xb + 15


def test_map_slippage_tolerance_matches_open():
    import r226study as ST
    m = FakeMarket()
    b = 30
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, b]) + 0.10)   # slippage=2 ticks on a market fill at the open
    assert ST.map_trades(tr, m, 15, tol=ST.TOL + 0.10)[0][1] == b - 1


def test_unique_entries_merge_partial_exits_keep_last_exit():
    import r226study as ST
    tr = dict(n=4, side=[1, 1, 1, -1],
              et=["2025-03-04T09:45:00+0530"] * 2 + ["2025-03-04T10:00:00+0530", "2025-03-04T11:00:00+0530"],
              ep=[22000.0, 22000.0, 22010.0, 22050.0],
              xt=["2025-03-04T10:30:00+0530", "2025-03-04T11:15:00+0530", "2025-03-04T11:15:00+0530", ""],
              xp=[22040.0, 22060.0, 22060.0, None])
    u = ST._unique_entries(tr)
    assert len(u) == 3                                           # the partial take-profit row merges; the pyramided add stays
    assert u[0][3] == "2025-03-04T11:15:00+0530" and u[0][4] == 22060.0
    assert u[2][3] == ""                                         # an open trade keeps no exit


def test_fill_tol_reads_declared_slippage(monkeypatch, tmp_path):
    import r226study as ST
    monkeypatch.setattr(ST.RN, "SCR", tmp_path)
    (tmp_path / "a.py").write_text("strategy('x', slippage=2, process_orders_on_close=true)")
    (tmp_path / "b.py").write_text("strategy('y')")
    ST.fill_tol.cache_clear()
    assert abs(ST.fill_tol("a") - (ST.TOL + 0.10)) < 1e-9
    assert ST.fill_tol("b") == ST.TOL and ST.fill_tol("missing") == ST.TOL
    ST.fill_tol.cache_clear()


def test_triage_reasons_are_plain():
    import r226triage as TR
    assert TR.reason("ValueError: No OHLCV data found for security context (symbol='AUDUSD', timeframe='D'). Provide") \
        == "asks for data we do not have: AUDUSD at timeframe D"
    assert TR.reason("NotImplementedError: request.earnings() is not yet implemented in PyneCore") \
        == "PyneCore cannot run request.earnings()"
    assert TR.reason("over 900 s").startswith("PyneCore run took over 900 s")
    assert TR.reason("") == "PyneCore error with no message"
    assert TR.reason("Traceback\n  x\nKeyError: 'foo'\n") == "PyneCore error: KeyError: 'foo'"
    e = ("RuntimeError: security context 'x': the child's chart bar stream diverged from \nthe bar loop's\n"
         "/usr/lib/resource_tracker.py:479: UserWarning: leaked\n  warnings.warn(\n")
    assert TR.reason(e) == ("PyneCore error: RuntimeError: security context 'x': the child's chart bar stream diverged from "
                            "the bar loop's")


def test_entries_before_ignores_close_order_and_split_rows():
    """PyneCore lists trades by close time and splits partial exits into rows; neither may count as a look-ahead change."""
    cut = pd.Timestamp("2025-03-04T12:00:00+0530")
    a = dict(n=3, et=["2025-03-04T10:00:00+0530", "2025-03-04T09:30:00+0530", "2025-03-04T10:00:00+0530"],
             side=[1, -1, 1], ep=[2.0, 1.0, 2.0])
    b = dict(n=2, et=["2025-03-04T09:30:00+0530", "2025-03-04T10:00:00+0530"], side=[-1, 1], ep=[1.0, 2.0])
    assert SC.entries_before(a, cut, 15) == SC.entries_before(b, cut, 15)
    assert len(SC.entries_before(a, cut, 15)) == 2


def test_magnifier_source_adds_flag_only():
    import r226magnifier as MG
    src = "x = 1\n@script.strategy('T (a)', overlay=True,\n    note=\"it's )\")\ndef main():\n    pass\n"
    out = MG.magnifier_source(src)
    assert out == "x = 1\n@script.strategy('T (a)', overlay=True,\n    note=\"it's )\", use_bar_magnifier=True)\ndef main():\n    pass\n"
    compile(out.replace("@script.strategy", "f = dict"), "t", "exec")   # still valid Python
    src2 = "@script.strategy('T', use_bar_magnifier=false)\n"
    assert MG.magnifier_source(src2) == "@script.strategy('T', use_bar_magnifier=True)\n"


def test_stems_skip_setting_and_magnifier_copies(monkeypatch, tmp_path):
    for n in ("strategy_a_X", "strategy_a_X__s1", "strategy_a_X__mags1", "strategy_b_Y", "other"):
        (tmp_path / f"{n}.py").write_text("")
    monkeypatch.setattr(RN, "SCR", tmp_path)
    assert RN.stems() == ["strategy_a_X", "strategy_b_Y"]


def test_toml_opens_every_day_for_special_weekend_sessions():
    t = DA.toml_text("NIFTY", 15)
    for d in range(7):
        assert f"[[opening_hours]]\nday = {d}\n" in t and f"[[session_starts]]\nday = {d}\n" in t


def test_map_poc_close_fill_near_the_open_is_never_decided_a_bar_early():
    """8 Dec review: with poc, a close fill whose price is also within tolerance of the bar's open is decided at the
    bar's close, not on the minute before the bar (that would buy before the signal existed). Exits likewise."""
    import r226study as ST
    m = FakeMarket()
    b = 60
    close = float(m.idx[0, 3, b + 14])
    m.idx[0, 0, b] = close + 0.05                              # the bar opens within tolerance of its close
    tr = _tr("2025-03-04T10:15:00+0530", close)
    assert ST.map_trades(tr, m, 15, poc=True)[0][1] == b + 14
    xb = 90
    xp = float(m.idx[0, 3, xb + 14])
    m.idx[0, 0, xb] = xp - 0.05
    tr = _tr("2025-03-04T09:45:00+0530", float(m.idx[0, 0, 30]), "2025-03-04T10:45:00+0530", xp)
    assert ST.map_trades(tr, m, 15, poc=True)[0][3] == xb + 15


def test_lookahead_gate_needs_entries_checked():
    import r226study as ST
    ok = dict(clean=True, entries_checked=5)
    assert ST.lookahead_ok(ok, ok)
    assert not ST.lookahead_ok(ok, dict(clean=True, entries_checked=0))     # nothing compared is not clean
    assert not ST.lookahead_ok(ok, dict(clean=False, entries_checked=5))
    assert not ST.lookahead_ok(ok, dict(clean=None))
    assert not ST.lookahead_ok()


def test_direction_score_hit_expected_and_day_edge():
    import r226direction as DR
    C = np.array([[100.0, 101, 99, np.nan, 100]])
    assert DR.score(C, 0, 0, 1, 1, (0.6, 0.4)) == (1.0, 0.6)     # long, went up
    assert DR.score(C, 0, 1, -1, 1, (0.6, 0.4)) == (1.0, 0.4)    # short, went down
    assert DR.score(C, 0, 0, -1, 4, (0.6, 0.4)) == (0.0, 0.4)    # unchanged close is a miss
    assert DR.score(C, 0, 2, 1, 1, (0.6, 0.4)) is None           # missing close
    assert DR.score(C, 0, 1, 1, 4, (0.6, 0.4)) is None           # leaves the day


def test_direction_base_rates_remove_drift():
    import r226direction as DR
    C = np.array([[1.0, 2, 3, 4], [4.0, 3, 2, 1]])
    r = DR.base_rates(C, np.array([2025, 2026]), 1)
    assert r[2025] == (1.0, 0.0) and r[2026] == (0.0, 1.0)
