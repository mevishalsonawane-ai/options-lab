"""R198 tests: the simulator's options (X1 trail, next-open time stop, stop on the real fill), its equality with R186's
simulator when they are off, the exit-set table, the PR 19 / FK keep rules, the stats, the attribution split, the shadow
pick and BH. No data needed (R186's simulator is compared when it can be imported). Look-ahead guard: the trail and the
breakeven act only from the minute after the close / high that set them, and the gates read the signal row t = er - 1."""
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r198gates as G8  # noqa: E402
import r198lib as L  # noqa: E402
import r198sim as SM  # noqa: E402

SL1 = (1.0005, 0.9995, 0.999, 1.0)
TICK = 0.05


def _C(o, h=None, l=None, c=None, v=None, n=40):
    def pad(x):
        x = np.asarray(x, float)
        return np.r_[x, np.full(n - len(x), x[-1])] if len(x) < n else x
    o = pad(o)
    h, l, c = (None if a is None else pad(a) for a in (h, l, c))
    k = len(o)
    C = np.full((5, n), np.nan)
    C[0, :k] = o
    C[1, :k] = o if h is None else h
    C[2, :k] = o if l is None else l
    C[3, :k] = o if c is None else c
    C[4, :k] = 10_000.0 if v is None else v
    return C


def _sim(C, e=1, sq=39, fx=-1, stop_f=-1.0, lk=(-1.0, 0.0, 0.0), steps=SM.NOSTEPS, tmax=-1, need=-1.0, cstop=-1.0,
         qty=50.0, be=0.0, tgt=-1.0, rl=(SM.NONE, SM.NONE), slip=SL1, tr=(-1.0, 500.0), tnext=False, stop_real=False):
    return SM.simulate(C, e, sq, fx, stop_f, lk[0], lk[1], lk[2], steps, tmax, need, cstop, TICK, qty, be, tgt, rl[0],
                       rl[1], *slip, tr[0], tr[1], tnext, stop_real)


def test_no_fill_and_fill_window():
    C = _C([np.nan] * 10)
    assert _sim(C)[6] == 0
    C = _C([np.nan, np.nan, np.nan, 100.0] + [100.0] * 10)
    r = _sim(C, e=1)
    assert r[4] == 3                       # fills within e .. e + 2
    C = _C([np.nan] * 4 + [100.0] * 10)
    assert _sim(C, e=1)[6] == 0            # nothing in e .. e + 2


def test_stop_on_raw_vs_real():
    o = [100.0] * 5 + [70.5] * 5
    C = _C(o)
    r_raw = _sim(C, stop_f=0.30)              # raw stop 70.0: 70.5 does not touch it
    assert r_raw[6] == SM.R_SQ
    r_real = _sim(C, stop_f=0.30, stop_real=True)   # real fill ~100.10 -> stop ~70.07: still not touched
    assert r_real[6] == SM.R_SQ
    o2 = [100.0] * 5 + [70.06] * 5
    assert _sim(_C(o2), stop_f=0.30, stop_real=True)[6] == SM.R_STOP
    assert _sim(_C(o2), stop_f=0.30)[6] == SM.R_SQ


def test_x1_trail_arms_on_close_and_acts_next_minute():
    qty = 50.0
    # fill at 100 (real ~100.10); close 125 at row 3 -> +Rs 1,245 >= 1,000: trail = 125 - 10 = 115 from row 4
    c = [100, 100, 110, 125, 116, 114, 114, 114]
    lo = [100, 100, 109, 110, 114, 113.9, 113, 113]          # row 3's low 110 is below 115 but the trail is not on yet
    C = _C(c, h=[x + 1 for x in c], l=lo, c=c)
    r = _sim(C, qty=qty, tr=(1000.0, 500.0))
    assert r[6] == SM.R_TRAIL and r[5] == 4                  # row 4's low 114 <= 115
    # the trail never comes down
    r2 = _sim(C, qty=qty, tr=(1000.0, 500.0), tmax=60, tnext=True, stop_f=0.30, stop_real=True)
    assert r2[6] == SM.R_TRAIL


def test_trail_off_below_arm():
    c = [100, 100, 110, 119, 105, 100, 100]
    C = _C(c, h=c, l=c, c=c)
    r = _sim(C, qty=50.0, tr=(1000.0, 500.0))                # best close 119: +Rs 945 < 1,000
    assert r[6] == SM.R_SQ


def test_time_stop_next_open_vs_close():
    o = [100.0, 100, 101, 102, 103, 104, 105, 106, 107]
    c = [100.5, 100.5, 101.5, 102.5, 103.5, 104.5, 105.5, 106.5, 107.5]
    C = _C(o, h=c, l=o, c=c)
    r_next = _sim(C, tmax=3, tnext=True)                     # rows 1, 2, 3 held; sold at row 4's open
    assert r_next[6] == SM.R_TIME and r_next[5] == 4 and math.isclose(r_next[1], 103.0)
    r_close = _sim(C, tmax=3)                                # R186: sold at row 3's close
    assert r_close[6] == SM.R_TIME and r_close[5] == 3 and math.isclose(r_close[1], 102.5)


def test_breakeven_at_10pct_on_high():
    # BE: lock trig = 0.10 x raw x qty, keep = (s0 - raw) x qty: lock at s0 = 101 once the high is >= 110
    qty = 50.0
    o = [100.0, 100, 105, 108, 100.5, 100]
    h = [100.0, 100, 110.5, 109, 101, 100]
    l = [100.0, 100, 104, 100.8, 100.5, 99]
    C = _C(o, h=h, l=l, c=o)
    r = _sim(C, qty=qty, lk=(0.10 * 100 * qty * (1 - 1e-12), 1.0 * qty, 0.0))
    assert r[6] == SM.R_LOCK and r[5] == 3                   # row 3's low 100.8 <= 101


def test_exit_spec_table():
    own = dict(stop=0.15, steps=np.array([[0.3, np.nan]]), tmax=30, need=-1.0, cstop=-1.0, lock="L500")
    app = SM.exit_spec("APP", own)
    assert app["lock"] == "L500" and app["be_x"] == 0.10 and app["fx"] and not app["tr"] and app["stop"] == 0.15
    hyb = SM.exit_spec("HYB", own)
    assert hyb["lock"] == "" and hyb["tr"] and hyb["be_x"] == 0.10 and hyb["fx"] and hyb["tmax"] == 30
    x1 = SM.exit_spec("X1", own)
    assert (x1["stop"], x1["tmax"], x1["tr"], x1["fx"], x1["be_x"], x1["tnext"]) == (0.30, 60, True, False, 0.0, True)
    assert SM.exit_spec("X1BE", own)["be_x"] == 0.10
    x4 = SM.exit_spec("X4", own)
    assert (x4["stop"], x4["tmax"], x4["tr"]) == (0.40, 30, False)
    with pytest.raises(ValueError):
        SM.exit_spec("NOPE", own)


def _random_paths(rng, n=60, k=300):
    out = []
    for _ in range(k):
        base = 100 + np.cumsum(rng.normal(0, 1.5, n))
        base = np.maximum(base, 5.0)
        o = base + rng.normal(0, 0.3, n)
        c = base + rng.normal(0, 0.3, n)
        h = np.maximum(o, c) + np.abs(rng.normal(0, 0.8, n))
        lo = np.maximum(np.minimum(o, c) - np.abs(rng.normal(0, 0.8, n)), 0.5)
        v = rng.integers(0, 3000, n).astype(float)
        gaps = rng.random(n) < 0.05
        for a in (o, h, lo, c):
            a[gaps] = np.nan
        out.append(np.stack([o, h, lo, c, v]))
    return out


def test_equals_r186_simulator_when_options_off():
    """With trail / tnext / stop_real off, the copy returns what r186engine.simulate returns (skipped when R186's
    modules cannot be imported here)."""
    sys.path.insert(0, str(HERE.parent / "r186_fixed_profit"))
    try:
        T = __import__("r186study")
        T.R7.mods()                                     # resolves the R176 / R106 / R51 paths (as test_r186.py)
        import r186engine as Z
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"r186engine not importable: {exc}")
    rng = np.random.default_rng(198)
    steps = np.array([[0.3, np.nan], [0.6, 0.3], [1.0, 0.6], [0.25, 0.05]])
    for P in _random_paths(rng):
        for kw in (dict(stop_f=0.15, steps=steps, tmax=30, be=101.0, lk=(500.0, 50.0, 0.0)),
                   dict(stop_f=0.15, tmax=20, need=0.05, fx=25, rl=(np.array([115.0, 125.0]), np.array([102.0, 110.0]))),
                   dict(stop_f=0.40, tmax=30, cstop=0.3, tgt=130.0)):
            a = _sim(P, e=2, sq=55, qty=50.0, **kw)
            lk = kw.get("lk", (-1.0, 0.0, 0.0))
            rl = kw.get("rl", (SM.NONE, SM.NONE))
            b = Z.simulate(P, 2, 55, kw.get("fx", -1), kw["stop_f"], lk[0], lk[1], lk[2], kw.get("steps", SM.NOSTEPS),
                           kw["tmax"], kw.get("need", -1.0), kw.get("cstop", -1.0), TICK, 50.0, kw.get("be", 0.0),
                           kw.get("tgt", -1.0), rl[0], rl[1], np.zeros(0), np.nan, -1.0, 1.0, *SL1, -1.0)
            assert a[6] == b[6] and a[5] == b[5] and a[4] == b[4]
            for x, y in zip(a[:4], b[:4]):
                assert (math.isnan(x) and math.isnan(y)) or math.isclose(x, y, abs_tol=1e-9)


def test_r72_keep_rules():
    k = G8.r72_keep
    assert k("BANKNIFTY", 0.9, -1.0, None, None, False, False)          # APP keeps everything
    assert not k("BANKNIFTY", 0.1, 0.9, 0.05, 1.0, True, False)        # Ex-BN
    assert k("NIFTY", 0.1, 0.9, 0.05, None, True, False)
    assert not k("NIFTY", 0.35, 0.9, 0.05, None, True, False)          # wick exactly 0.35 fails
    assert not k("NIFTY", None, 0.9, 0.05, None, True, False)          # bar unknown fails
    assert not k("NIFTY", 0.1, 0.49, 0.05, None, True, False)
    assert k("NIFTY", 0.1, 0.50, 0.05, None, True, False)
    assert not k("NIFTY", 0.1, 0.9, 0.0, None, True, False)            # straddle must be > 0
    assert not k("NIFTY", 0.1, 0.9, None, None, True, False)           # unknown straddle fails
    assert not k("NIFTY", 0.1, 0.9, float("nan"), None, True, False)
    assert not k("NIFTY", 0.1, 0.9, 0.05, None, True, True)            # unknown FK fails
    assert not k("NIFTY", 0.1, 0.9, 0.05, 0.69, True, True)
    assert k("NIFTY", 0.1, 0.9, 0.05, 0.70, True, True)


def test_liq_keep_rules():
    k = G8.liq_keep
    assert k("BANKNIFTY", None, None, None, False, False, "APP")       # the app's own books
    assert not k("NIFTY", True, 0.1, 1.0, False, False, "APP")         # no NIFTY / SENSEX book in the app today
    assert k("NIFTY", None, None, None, False, False, "EXBN8")         # PR 19's eight books, no gate
    assert not k("BANKNIFTY", True, 0.1, 1.0, False, False, "EXBN8")
    assert not k("BANKNIFTY", True, 0.1, 1.0, True, False)
    assert k("SENSEX", True, 0.1, None, True, False)
    assert not k("SENSEX", False, 0.1, None, True, False)
    assert not k("SENSEX", None, 0.1, None, True, False)
    assert not k("SENSEX", True, -0.01, None, True, False)
    assert not k("SENSEX", True, 0.1, 0.59, True, True)
    assert k("SENSEX", True, 0.1, 0.60, True, True)
    assert G8.ckey("LIQ", "NIFTY", 739000, 30, "C") == "LIQ|NIFTY|739000|30|C"


def test_gate_reads_signal_row_only():
    """Look-ahead guard: the straddle / FK gates are read at t = er - 1 with R196's functions, which use rows <= t."""
    sys.path.insert(0, str(HERE.parent / "r196_pr19_reproduce" / "r72"))
    import r196rules as R
    strad = np.full(375, np.nan)
    strad[5], strad[29] = 1.0, 1.1
    assert math.isclose(R.straddle_vs_0920(strad, 29), 0.1)
    strad2 = strad.copy()
    strad2[30:] = 99.0                                             # the future changes nothing
    assert R.straddle_vs_0920(strad2, 29) == R.straddle_vs_0920(strad, 29)
    closes = 100 + np.cumsum(np.random.default_rng(1).normal(0, 0.1, 60))
    a = R.semi_vol_pct(closes[:30], +1)
    assert a == R.semi_vol_pct(closes[:30].copy(), +1)


def test_stats_and_periods():
    d1, d2, d3 = date(2025, 1, 2), date(2025, 1, 3), date(2025, 2, 3)
    s = L.stats([100.0, -50.0, 200.0, -300.0], [d1, d1, d2, d3], [90.0, -60.0, 190.0, -310.0])
    assert s["trades"] == 4 and s["win"] == 0.5 and s["net"] == -50 and s["net_2x"] == -90
    assert s["pf"] == round(300 / 350, 3) and s["max_dd"] == 300 and s["worst_month"] == ["2025-02", -300]
    assert s["days"] == 3 and s["day_t"] is not None and s["day_t_2x"] is not None
    assert L.stats([], [])["trades"] == 0
    assert L.day_t([1.0], [d1]) is None
    tr = [dict(day=date(2025, 1, 2), net=10.0, net2=9.0), dict(day=date(2026, 3, 1), net=-5.0, net2=-6.0),
          dict(day=date(2026, 11, 5), net=1.0, net2=0.5)]
    bp = L.by_period(tr)
    assert bp["P1"]["trades"] == 1 and bp["P2"]["trades"] == 1 and bp["P3"]["trades"] == 1 and bp["all"]["trades"] == 3
    assert bp["P2"]["net_2x"] == -6


def test_shapley_and_driver():
    s = L.shapley2(0.50, 0.70, 0.55, 0.75)
    assert math.isclose(s["exit"], 0.20) and math.isclose(s["entry"], 0.05) and math.isclose(s["total"], 0.25)
    assert math.isclose(s["exit"] + s["entry"], s["total"])
    assert L.driver({"a": s, "b": s}) == "X1"
    e = L.shapley2(0.5, 0.52, 0.7, 0.72)
    assert L.driver({"a": e}) == "entries"
    assert L.driver({"a": s, "b": e}) == "mixed"
    assert L.driver({}) == "mixed"


def _cell(net2, dd):
    return {p: dict(net_2x=net2, max_dd=dd) for p in ("P1", "P2")}


def test_shadow_pick():
    ents = {"app": ["A1", "A2"], "fk": ["F1", "F2"]}
    cells = {}
    for e in ("A1", "A2", "F1", "F2"):
        cells[(e, "APP")] = _cell(100, 1000)
        cells[(e, "X1")] = _cell(150, 1100)
        cells[(e, "HYB")] = _cell(120, 1000)
        cells[(e, "X4")] = _cell(90, 900)
        cells[(e, "X1BE")] = _cell(200, 2000)           # more money but the drawdown is > 1.25 x
    r = L.shadow_pick(cells, ents)
    assert r["eligible"] == ["X1", "HYB"] and r["pick"] == "X1"
    assert r["why"]["X4"] and r["why"]["X1BE"]
    for e in ("A1", "A2", "F1", "F2"):
        cells[(e, "X1")] = _cell(100, 1000)              # a tie is not a beat
        cells[(e, "HYB")] = _cell(50, 1000)
    assert L.shadow_pick(cells, ents)["pick"] is None


def test_bh():
    q = L.bh({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert q["d"] is None and q["a"] == 0.03 and q["b"] == 0.04 and q["c"] == 0.04
    assert L.p_one_sided(None, 10) is None
    assert 0.0 < L.p_one_sided(2.0, 30) < 0.05
