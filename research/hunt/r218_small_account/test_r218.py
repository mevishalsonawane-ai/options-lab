"""R218 tests: the simulator equals R206's at SLIP1, the signal scans read no minute after their decision (look-ahead
guard), the scans fire where they should, the account walk keeps its rules, the strike rule, and the loaders keep the
holdout and the unseen years closed until results/UNSEEN_READ.

    python3 -m pytest research/hunt/r218_small_account/test_r218.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(HERE.parent / "r206_r52_enhance")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r206sim as S6  # noqa: E402
import r218data as DA  # noqa: E402
import r218sig as SG  # noqa: E402
import r218sim as SM  # noqa: E402
import r218study as ST  # noqa: E402
from research.validation import robust as RB  # noqa: E402


def _path(rng, n=375, start=100.0, gaps=True):
    c = start * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.r_[start, c[:-1]] * (1 + rng.normal(0, 0.002, n))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.004, n)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.004, n)))
    v = rng.integers(0, 3000, n).astype(float)
    P = np.stack([o, h, l, c, v])
    if gaps:
        P[:, rng.random(n) < 0.05] = np.nan
    return P


def _index_day(rng, start=24000.0, drift=0.0):
    c = start * np.exp(np.cumsum(rng.normal(drift, 0.0006, 375)))
    o = np.r_[start, c[:-1]]
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.0002, 375)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.0002, 375)))
    return np.stack([o, h, l, c])


# ------------------------------------------------------------------------------------------------ the simulator
@pytest.mark.parametrize("profit", ["lock", "target"])
@pytest.mark.parametrize("stop", [0.2, 0.3])
def test_simulate_equals_r206_at_slip1(profit, stop):
    rng = np.random.default_rng(11)
    fb, fs, fst, tk = SM.SLIP["1x"]
    assert (fb, fs, fst) == (S6.FB, S6.FS, S6.FST)
    for k in range(300):
        P = _path(rng)
        e = int(rng.integers(5, 300))
        tm = int(rng.choice([60, 120]))
        a = SM.exit_args(dict(stop=stop, profit=profit, time=tm))
        mine = SM.simulate(P, e, SM.SQ_ROW, a[0], a[1], a[2], a[3], a[4], 75.0, fb, fs, fst, tk)
        ref = S6.simulate(P, e, SM.SQ_ROW, a[0], -1.0, a[1], -1.0, S6.NOSTEPS, 0.0, a[2], a[3], -1.0, 0.0, a[4], 0, 0.0,
                          75.0, tk)
        assert np.allclose(np.array(mine, float), np.array(ref, float), equal_nan=True), (k, mine, ref)


def test_slip2_costs_more_and_same_exit_rows():
    rng = np.random.default_rng(5)
    P = np.stack([_path(rng, gaps=False) for _ in range(50)])
    e = np.full(50, 10)
    ex = dict(stop=0.3, profit="lock", time=120)
    d = np.full(50, date(2025, 6, 2).toordinal())
    r1 = SM.price(P, e, np.full(50, 75.0), d, np.zeros(50, bool), ex, "1x")
    r2 = SM.price(P, e, np.full(50, 75.0), d, np.zeros(50, bool), ex, "2x")
    assert (r1["xr"] == r2["xr"]).all()
    assert (r2["net"] < r1["net"]).all()


def test_fill_never_at_signal_close():
    """The candidate's fill window starts at t + 1: the simulator's fill row is after the decision row."""
    rng = np.random.default_rng(3)
    P = _path(rng, gaps=False)
    r = SM.simulate(P, 51, SM.SQ_ROW, 0.3, -1.0, 1000.0, 500.0, 60, 75.0, *SM.SLIP["2x"])
    assert r[3] == 51 and r[1] > P[0, 51]          # filled at the next minute's open, above it (slippage)


def test_stop_and_lock_and_squareoff():
    P = np.full((5, 375), np.nan)
    P[:, :] = 100.0
    P[4] = 1000.0
    P[2, 30] = 69.0                                 # a -31% low: the -30% stop
    r = SM.simulate(P, 10, SM.SQ_ROW, 0.3, -1.0, 0.0, 1.0, 0, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_STOP and r[4] == 30
    P = np.full((5, 375), 100.0)
    P[4] = 1000.0
    P[1, 20] = 120.0                                # +Rs 1,500 gross on 75: lock Rs 1,000 -> premium 113.33
    P[0:4, 21:] = 115.0                             # held above the lock until row 25
    P[2, 25] = 110.0
    r = SM.simulate(P, 10, SM.SQ_ROW, 0.3, -1.0, 1000.0, 500.0, 0, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_LOCK and r[4] == 25 and abs(r[2] - 113.12) < 1e-9   # 113.33 x 0.999 less 2 x 1 tick (66 lots traded)
    P = np.full((5, 375), 100.0)
    P[4] = 1000.0
    r = SM.simulate(P, 300, SM.SQ_ROW, 0.3, 0.4, 0.0, 1.0, 120, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_SQ and r[4] == SM.SQ_ROW


# ------------------------------------------------------------------------------------------------ the signals
@pytest.mark.parametrize("fam", ["ORB", "MOM", "VWAP", "PDH"])
def test_scans_lookahead_guard(fam):
    rng = np.random.default_rng(17)
    bad = 0
    for k in range(150):
        a = _index_day(rng, drift=rng.normal(0, 0.0002))
        p = SG.ENTRIES[fam][k % 4]
        pdh, pdl = a[1].max() * (1 + rng.normal(0, 0.003)), a[2].min() * (1 + rng.normal(0, 0.003))
        t = int(rng.integers(5, 330))

        def fn(data, tt):
            ev = SG.scan(fam, np.ascontiguousarray(np.asarray(data, float).T), p, pdh, pdl)
            return tuple(map(tuple, ev[ev[:, 0] <= tt])) if len(ev) else ()

        bad += not RB.scramble_guard(fn, a.T.copy(), t)
    assert bad == 0


def test_lookahead_guard_catches_a_leak():
    """A control scan that peeks at the day's last close must be caught."""
    rng = np.random.default_rng(2)
    a = _index_day(rng)

    def leaky(data, tt):
        d = np.asarray(data, float)
        return 1 if d[-1, 3] > d[tt, 3] else -1

    assert not all(RB.scramble_guard(leaky, a.T.copy(), t, seed=s) for t in (50, 100, 200) for s in (1, 2, 3))


def test_orb_breaks_up_first():
    a = np.full((4, 375), 100.0)
    a[1, :15], a[2, :15] = 101.0, 99.0
    a[3, 40] = 101.5
    a[1, 40] = 101.6
    a[3, 60] = 98.0
    ev = SG.scan_orb(a, 15, 0)
    assert ev.tolist() == [[40, 1]]
    assert SG.scan_orb(a, 15, 1).tolist() == []    # 5-minute confirm: row 40 is not a bar close (44 is 100)


def test_mom_needs_move_and_position():
    a = np.full((4, 375), 100.0)
    a[0, 0] = 100.0
    a[3, 59], a[1, 59], a[1, :59], a[2, :59] = 100.6, 100.6, 100.2, 99.9
    assert SG.scan_mom(a, 59, 0.005).tolist() == [[59, 1]]
    assert SG.scan_mom(a, 59, 0.007).tolist() == []
    a[1, 10] = 101.5                                # the close is now low in the range: no trend day
    assert SG.scan_mom(a, 59, 0.005).tolist() == []


def test_vwap_reclaim_and_reject():
    a = np.full((4, 375), 100.0)
    a[1:, :39] = 99.0                               # at the proxy for 39 minutes (at or below counts)
    a[1, 39], a[2, 39], a[3, 39] = 101.0, 100.5, 101.0
    ev = SG.scan_vwap(a, 15, 164)
    assert ev[0].tolist() == [39, 1]
    b = np.full((4, 375), 100.0)
    b[1:, 39] = 98.0                                # a reject from at / above
    assert SG.scan_vwap(b, 15, 164)[0].tolist() == [39, -1]
    assert SG.scan_vwap(a, 15, 30).tolist() == []   # the window ended


def test_pdh_cross_only_from_below():
    a = np.full((4, 375), 100.0)
    a[3, 20:] = 102.0
    assert SG.scan_pdh(a, 101.0, 90.0, 0.0, 0).tolist() == [[20, 1]]
    a[3, :] = 102.0                                 # opened above: never crossed
    assert SG.scan_pdh(a, 101.0, 90.0, 0.0, 0).tolist() == []
    assert SG.scan_pdh(a, np.nan, 90.0, 0.0, 0).tolist() == []


# ------------------------------------------------------------------------------------------------ the account walk
def test_walk_rules():
    day = np.array([1, 1, 1, 1, 2, 2, 2, 3, 3])
    t = np.array([10, 20, 100, 200, 10, 50, 90, 10, 10])
    uo = np.array([0, 0, 0, 0, 0, 0, 0, 1, 0])
    ef = t + 1
    xr = np.array([60, 30, 150, 250, 40, 80, 120, 50, 50])
    net = np.array([-500., 100., 300., 50., -2100., 500., 400., 10., 20.])
    take = SM.walk(day, t, uo, ef, xr, net)
    # day 1: row 0 taken (busy to 60), row 1 skipped (open), row 2 taken (2 trades), row 3 skipped (cap of 2)
    # day 2: -2,100 hits the Rs 2,000 cap: no more; day 3: NIFTY before SENSEX at the same minute
    assert take.tolist() == [True, False, True, False, True, False, False, False, True]


def test_walk_skips_no_fill_without_taking_a_place():
    take = SM.walk(np.array([1, 1]), np.array([10, 20]), np.array([0, 0]), np.array([-1, 21]), np.array([-1, 50]),
                   np.array([np.nan, 5.0]))
    assert take.tolist() == [False, True]


def test_strike_rule():
    assert ST.strike_for(24012.0, 1, 50.0, "ATM") == 24000.0
    assert ST.strike_for(24012.0, 1, 50.0, "ITM1") == 23950.0
    assert ST.strike_for(24012.0, -1, 50.0, "ITM1") == 24050.0
    assert ST.strike_for(80049.0, -1, 100.0, "ATM") == 80000.0


def test_variant_count_and_neighbours():
    V = ST.variants()
    assert len(V) == 272 and len({v["id"] for v in V}) == 272
    orb = next(v for v in V if v["fam"] == "ORB")
    assert len(ST.neighbours(V, orb)) == 6          # 2 entry axes + strike, stop, profit, time (one side each)
    ex = next(v for v in V if v["fam"] == "EXIST")
    assert len(ST.neighbours(V, ex)) == 3           # stop, profit, time; R51 and R72 are not neighbours


def test_lots():
    assert DA.lot("NIFTY", date(2024, 6, 1)) == 25 and DA.lot("NIFTY", date(2025, 6, 1)) == 75
    assert DA.lot("NIFTY", date(2026, 2, 1)) == 65 and DA.lot("SENSEX", date(2023, 6, 1)) == 10


def test_loaders_keep_holdout_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(DA, "FLAG", tmp_path / "UNSEEN_READ")
    with pytest.raises(PermissionError):
        DA.Cube("unseen", "NIFTY", date(2022, 1, 1), date(2022, 2, 1))
    with pytest.raises(PermissionError):
        DA.Cube("main", "NIFTY", date(2026, 1, 1), date(2026, 6, 1))
    with pytest.raises(PermissionError):
        DA.rows("main", date(2026, 1, 1), date(2026, 8, 1))
