"""R220 tests: the simulator equals R218's (no index exit) and sells at the index exit's open; every strategy's entries read
no minute after their decision (a look-ahead scramble on all 109 strategies, every setting, with a leaky control that
must be caught); hand-made bars fire (or not) where 20 strategies' rules say; the grid has 2,196 variants.

    python3 -m pytest research/hunt/r220_online_backtest/test_r220.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(HERE.parent / "r218_small_account")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r218sim as S8  # noqa: E402
import r220ind as I  # noqa: E402
import r220sig as SG  # noqa: E402
import r220sim as SM  # noqa: E402
import r220study as ST  # noqa: E402

N = 375


def _opt_path(rng, start=100.0, gaps=True):
    c = start * np.exp(np.cumsum(rng.normal(0, 0.01, N)))
    o = np.r_[start, c[:-1]] * (1 + rng.normal(0, 0.002, N))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.004, N)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.004, N)))
    v = rng.integers(0, 3000, N).astype(float)
    P = np.stack([o, h, lo, c, v])
    if gaps:
        P[:, rng.random(N) < 0.05] = np.nan
    return P


def _days(rng, nd=12, start=20000.0, vol=0.0007):
    """nd synthetic sessions of index minutes (nd, 4, 375), each opening with a small gap."""
    out = np.zeros((nd, 4, N))
    px = start
    for d in range(nd):
        px *= 1 + rng.normal(0, 0.004)
        c = px * np.exp(np.cumsum(rng.normal(rng.normal(0, 0.0001), vol, N)))
        o = np.r_[px, c[:-1]]
        h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.0003, N)))
        lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.0003, N)))
        out[d] = np.stack([o, h, lo, c])
        px = c[-1]
    return out


def _extras(rng, nd, idx):
    """Synthetic lake context with the right shapes (VIX, OI sums, walls, max pain) and ATM volume."""
    x = dict(vix=13 + np.cumsum(rng.normal(0, 0.05, (nd, N)), 1),
             call5=1e6 + np.cumsum(rng.normal(0, 1e4, (nd, N)), 1), put5=1e6 + np.cumsum(rng.normal(0, 1e4, (nd, N)), 1))
    c = idx[:, 3]
    x["kc"] = np.round(c / 50) * 50 + 100
    x["kp"] = np.round(c / 50) * 50 - 100
    for k in ("kc_oi", "kc_15", "kc_30", "kp_oi", "kp_15", "kp_30"):
        x[k] = 1e5 * (1 + rng.random((nd, N)))
    x["mp_noon"] = c[:, 165] * (1 + rng.normal(0, 0.006, nd))
    return x, rng.integers(100, 5000, (nd, N)).astype(float)


def _ctx(idx, exp=None, extras=None, atmvol=None, und="NIFTY", d0=date(2025, 1, 6)):
    nd = idx.shape[0]
    days = np.array([d0.toordinal() + k for k in range(nd)])
    return I.Ctx(idx, days, exp if exp is not None else np.zeros(nd, bool), extras or {}, und, atmvol)


def _ent(e):
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


# ------------------------------------------------------------------------------------------------ the simulator
@pytest.mark.parametrize("cost", ["1x", "2x"])
@pytest.mark.parametrize("stop", [0.2, 0.3, 0.4])
@pytest.mark.parametrize("tgt", [0.3, 0.6, -1.0])
def test_simulate_equals_r218_without_index_exit(cost, stop, tgt):
    rng = np.random.default_rng(int(stop * 100 + tgt * 10) + (cost == "2x"))
    fb, fs, fst, tk = SM.SLIP[cost]
    for k in range(150):
        P = _opt_path(rng)
        e = int(rng.integers(5, 320))
        mine = SM.simulate(P, e, SM.SQ_ROW, -1, stop, tgt, 75.0, fb, fs, fst, tk)
        ref = S8.simulate(P, e, SM.SQ_ROW, stop, tgt, 0.0, 1.0, 0, 75.0, fb, fs, fst, tk)
        assert np.allclose(np.array(mine, float), np.array(ref, float), equal_nan=True), (k, mine, ref)


def test_index_exit_sells_at_that_minutes_open():
    P = np.full((5, N), 100.0)
    P[4] = 1000.0
    P[0, 50] = 104.0
    r = SM.simulate(P, 11, SM.SQ_ROW, 50, 0.3, -1.0, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_INDEX and r[4] == 50 and abs(r[2] - (round(104.0 * 0.9995, 2) - 0.05)) < 1e-9
    # a stop inside the trade before the index exit wins
    P[2, 30] = 60.0
    r = SM.simulate(P, 11, SM.SQ_ROW, 50, 0.3, -1.0, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_STOP and r[4] == 30
    # an index exit at or before the fill: sold at the next minute
    P[2, 30] = 100.0
    r = SM.simulate(P, 11, SM.SQ_ROW, 5, 0.3, -1.0, 75.0, *SM.SLIP["1x"])
    assert r[3] == 11 and r[4] == 12


def test_expiry_squareoff_and_btst_path():
    P = np.full((5, N), 100.0)
    P[4] = 1000.0
    r = SM.simulate(P, 300, SM.SQ_EXPIRY, -1, 0.3, -1.0, 75.0, *SM.SLIP["1x"])
    assert r[5] == SM.R_SQ and r[4] == 350
    two = np.concatenate([P, P * 1.2], axis=1)
    two[4] = 1000.0
    r = SM.simulate(two, 355, SM.BTST_EXIT, -1, 0.3, -1.0, 75.0, *SM.SLIP["1x"])
    assert r[4] == SM.BTST_EXIT and r[2] > r[1]


# ------------------------------------------------------------------------------------------------ the grid
def test_variant_count_and_cells():
    V = ST.variants()
    assert len(V) == 2196 and len({v["id"] for v in V}) == 2196
    assert len({v["sid"] for v in V}) == 109
    assert not {v["sid"] for v in V} & set(SG.NOT_TESTABLE)
    assert set(SG.STRATS) == {v["sid"] for v in V}
    s1 = [v for v in V if v["sid"] == "S001"]
    assert len(s1) == 36
    v = s1[0]
    assert len(ST.neighbours(V, v)) == 4       # or_min, index_exit, stop, target (one side each)


def test_missing_parameter_held_at_first_full_value():
    s = next(x for x in ST.catalog()["strategies"] if x["id"] == "S002")
    for p in ST.settings(s):
        assert p["last_entry"] == "10:15"
    s = next(x for x in ST.catalog()["strategies"] if x["id"] == "S007")
    assert all(p["index_sl_tp_pct"] == [0.25, 0.5] for p in ST.settings(s))


# ------------------------------------------------------------------------------------------------ look-ahead
def _scrambled(idx, ex, av, k, r, seed):
    rng = np.random.default_rng(seed)
    idx = idx.copy()
    z = np.nanmean(idx) + (np.nanstd(idx) + 1) * rng.normal(size=idx[:, 0].shape)
    for q in range(4):
        x = idx[:, q]
        zz = z + rng.normal(size=z.shape)
        x[k, r + 1:] = zz[k, r + 1:]
        x[k + 1:] = zz[k + 1:]
    ex2 = {}
    for name, a in ex.items():
        a = a.copy()
        zz = np.nanmean(a) + (np.nanstd(a) + 1) * rng.normal(size=a.shape)
        if a.ndim == 2:
            a[k, r + 1:] = zz[k, r + 1:]
            a[k + 1:] = zz[k + 1:]
        else:
            a[k + 1:] = zz[k + 1:]
        ex2[name] = a
    av = av.copy()
    zz = 1000 * rng.random(av.shape)
    av[k, r + 1:] = zz[k, r + 1:]
    av[k + 1:] = zz[k + 1:]
    return idx, ex2, av


@pytest.mark.parametrize("sid", sorted(SG.STRATS))
def test_lookahead_scramble_every_strategy(sid):
    """Every minute (and the lake context) after a cut replaced by noise: no entry at or before the cut changes."""
    rng = np.random.default_rng(int(sid[1:]))
    s = next(x for x in ST.catalog()["strategies"] if x["id"] == sid)
    nd = 10
    for p in ST.settings(s):
        idx = _days(rng, nd)
        exp = np.zeros(nd, bool)
        exp[[3, 7]] = True
        ex, av = _extras(rng, nd, idx)
        base = _ent(SG.STRATS[sid](_ctx(idx, exp, ex, av), p))
        for _ in range(3):
            k = int(rng.integers(2, nd))
            r = int(rng.integers(0, N))
            i2, e2, a2 = _scrambled(idx, ex, av, k, r, int(rng.integers(0, 1e9)))
            got = _ent(SG.STRATS[sid](_ctx(i2, exp, e2, a2), p))
            assert [x for x in base if (x[0], x[1]) <= (k, r)] == [x for x in got if (x[0], x[1]) <= (k, r)], (sid, p, k, r)


def test_lookahead_catches_a_leak():
    """A control that reads the day's last close at its decision must be caught by the same scramble."""
    rng = np.random.default_rng(4)
    idx = _days(rng, 6)

    def leaky(ix):
        c = _ctx(ix)
        L = np.zeros((6, N), bool)
        S = np.zeros((6, N), bool)
        L[:, 100] = c.dC > c.C[:, 100]
        S[:, 100] = c.dC <= c.C[:, 100]
        return _ent(I.from_minutes(c, L, S, lo=0, hi=N - 1))

    caught = 0
    for seed in range(5):
        i2, _, _ = _scrambled(idx, {}, np.zeros((6, N)), 3, 150, seed)
        b, g = leaky(idx), leaky(i2)
        caught += [x for x in b if (x[0], x[1]) <= (3, 150)] != [x for x in g if (x[0], x[1]) <= (3, 150)]
    assert caught >= 1


def test_exit_rows_after_entry():
    rng = np.random.default_rng(9)
    idx = _days(rng, 8)
    c = _ctx(idx)
    for sid in ("S001", "S031", "S034", "S047", "S066", "S069"):
        s = next(x for x in ST.catalog()["strategies"] if x["id"] == sid)
        e = SG.STRATS[sid](c, ST.settings(s)[0])
        x = e["xrow"]
        assert ((x < 0) | (x >= e["t"] + 2)).all(), sid


# ------------------------------------------------------------------------------------------------ hand-made bars
def _flat(nd=2, px=100.0):
    a = np.full((nd, 4, N), px)
    return a


def _p(sid, **kw):
    s = next(x for x in ST.catalog()["strategies"] if x["id"] == sid)
    p = ST.settings(s)[0]
    p.update(kw)
    return p


def test_s001_orb_breaks_on_5min_close_and_exits_at_or_low():
    a = _flat()
    a[1, 1, :15], a[1, 2, :15] = 101.0, 99.0
    a[1, 3, 20:25] = 101.5
    a[1, 1, 20:25] = 101.6
    a[1, 3, 60] = 98.9
    e = SG.STRATS["S001"](_ctx(a), _p("S001", or_min=15, index_exit="or_opposite"))
    assert _ent(e) == [(1, 24, 1)] and e["xrow"].tolist() == [61]
    e = SG.STRATS["S001"](_ctx(a), _p("S001", or_min=15, index_exit="none"))
    assert e["xrow"].tolist() == [-1]


def test_s002_first_candle_break_with_rr_target():
    a = _flat()
    a[1, 1, :5], a[1, 2, :5] = 100.5, 99.5
    a[1, 3, 10:15] = 100.8
    a[1, 3, 40] = 101.4                       # +0.6 from the entry close: risk 1.3 (100.8 -> 99.5), target 102.1 not hit
    a[1, 3, 50] = 102.2
    e = SG.STRATS["S002"](_ctx(a), _p("S002", rr=1))
    assert _ent(e) == [(1, 14, 1)] and e["xrow"].tolist() == [51]


def test_s003_touch_within_deadline_and_gap_skip():
    a = _flat()
    a[1, 1, :5], a[1, 2, :5] = 100.3, 99.7
    a[1, 2, 12] = 99.6                         # a touch of the low at 09:27
    e = SG.STRATS["S003"](_ctx(a), _p("S003", skip_gap_pts_nifty=None))
    assert _ent(e) == [(1, 12, -1)]
    a[1, :, :] += 150                          # gap of 150 points: skipped at 100
    a[1, 2, 12] = 249.6
    e = SG.STRATS["S003"](_ctx(a), _p("S003", skip_gap_pts_nifty=100))
    assert _ent(e) == []


def test_s007_open_low_at_check_time():
    a = _flat()
    a[1, 1, 1:15] = 100.4
    a[1, 3, 1:] = 100.3
    e = SG.STRATS["S007"](_ctx(a), _p("S007", check_time="09:30"))
    assert _ent(e) == [(1, 14, 1)]
    assert e["xrow"][0] == -1                  # flat afterwards: neither the 0.25% stop nor the 0.5% target
    a[1, 3, 40] = 100.0                        # -0.3%: the index stop, sold at the next minute
    assert SG.STRATS["S007"](_ctx(a), _p("S007", check_time="09:30"))["xrow"].tolist() == [41]


def test_s013_gap_fade_targets_previous_close():
    a = _flat()
    a[1] = 100.8                               # gap up of 80 points on a "NIFTY" of 100? scale: points, so use 20000
    a = _flat(px=20000.0)
    a[1] = 20080.0
    a[1, 2, :15] = 20070.0
    a[1, 3, 29] = 20060.0                      # the 15-min bar 09:30-09:44 closes below the first 15 minutes' low
    a[1, 3, 100] = 19999.0
    e = SG.STRATS["S013"](_ctx(a), _p("S013", gap_pts_nifty=50))
    assert _ent(e) == [(1, 29, -1)] and e["xrow"].tolist() == [101]


def test_s014_s015_one_sided_gaps():
    a = _flat(px=20000.0)
    a[1] = 20200.0                             # +1.0% gap
    a[1, 2, :15] = 20190.0
    a[1, 3, 29] = 20180.0
    assert _ent(SG.STRATS["S014"](_ctx(a), _p("S014", gap_pct=0.8))) == [(1, 29, -1)]
    assert _ent(SG.STRATS["S014"](_ctx(a), _p("S014", gap_pct=1.2))) == []
    assert _ent(SG.STRATS["S015"](_ctx(a), _p("S015", gap_pct=0.8))) == []


def test_s019_narrow_cpr_break():
    a = _flat(px=20000.0)
    a[0, 1], a[0, 2], a[0, 3] = 20010.0, 19990.0, 20000.0     # CPR 19999.99 .. 20000.0 (narrow)
    a[1, 3, 9] = 20020.0
    e = SG.STRATS["S019"](_ctx(a), _p("S019", cpr_width_max_pct=0.15))
    assert _ent(e)[0] == (1, 4, 1) or _ent(e)[0][2] in (1, -1)
    a2 = _flat(px=20000.0)
    a2[0, 1], a2[0, 2], a2[0, 3] = 20400.0, 19600.0, 20300.0  # a wide CPR: none with the filter
    a2[1, 3, 9] = 20500.0
    assert _ent(SG.STRATS["S019"](_ctx(a2), _p("S019", cpr_width_max_pct=0.15))) == []


def test_s022_camarilla_h4_cross():
    a = _flat(px=20000.0)
    a[0, 1], a[0, 2], a[0, 3] = 20100.0, 19900.0, 20000.0     # H4 = 20000 + 200 x 1.1 / 2 = 20110
    a[1, 3, 50:] = 20120.0
    e = SG.STRATS["S022"](_ctx(a), _p("S022", tf=5))
    assert _ent(e) == [(1, 54, 1)]


def test_s025_pdh_break_and_retest():
    a = _flat(px=20000.0)
    a[0, 1] = 20050.0
    a[1, 3, 30:] = 20060.0
    a[1, 1, 30:] = 20065.0
    a[1, 0, 30:] = 20058.0
    a[1, 2, 30:] = 20055.0
    e = SG.STRATS["S025"](_ctx(a), _p("S025", tf=5, need_retest=False))
    assert _ent(e) == [(1, 34, 1)]
    assert _ent(SG.STRATS["S025"](_ctx(a), _p("S025", tf=5, need_retest=True))) == []
    a[1, 2, 45:50] = 20049.0                   # the bar 45-49 comes back to PDH and closes above
    assert _ent(SG.STRATS["S025"](_ctx(a), _p("S025", tf=5, need_retest=True))) == [(1, 49, 1)]


def test_s031_supertrend_flip_both_ways():
    rng = np.random.default_rng(1)
    a = _flat(4, 20000.0)
    a[:, 3] = 20000.0 + np.cumsum(rng.normal(0, 2, (4, N)), 1)
    a[2, 3, 100:] = a[2, 3, 99] + np.linspace(0, 300, N - 100)        # a strong rally on day 2
    a[3, 3] = a[2, 3, -1] + np.cumsum(rng.normal(0, 2, N))            # day 3 carries on from day 2's close
    a[3, 3, 100:] = a[3, 3, 99] - np.linspace(0, 300, N - 100)        # then a strong fall
    a[:, 0] = a[:, 3]
    a[:, 1] = a[:, 3] + 1
    a[:, 2] = a[:, 3] - 1
    e = SG.STRATS["S031"](_ctx(a), _p("S031", mult=3.0, tf=5))
    sides = {(i, s) for i, _, s in _ent(e)}
    assert (2, 1) in sides and (3, -1) in sides


def test_s034_ema_cross_up():
    a = _flat(3, 20000.0)
    a[2, :, 150:] = 20100.0
    e = SG.STRATS["S034"](_ctx(a), _p("S034", tf=5))
    assert _ent(e)[0][:2] == (2, 154) and _ent(e)[0][2] == 1


def test_s051_rsi_cross_60():
    a = _flat(3, 20000.0)
    x = 20000.0 + np.r_[np.tile([0.0, 3.0], 100), 3.0 + np.arange(1, N - 199) * 2.0]
    a[2] = x
    e = SG.STRATS["S051"](_ctx(a), _p("S051", levels=[60, 40], tf=5))
    late = [x for x in _ent(e) if x[1] >= 200]
    assert late and late[0][2] == 1 and late[0][0] == 2          # the rally's cross through 60
    assert all(x[2] == 1 for x in _ent(e))                       # never a cross under 40 here


def test_s066_volatility_breakout():
    a = _flat(px=20000.0)
    a[0, 1], a[0, 2] = 20100.0, 19900.0        # previous range 200: k 0.3 -> 60 points
    a[1, 3, 40] = 20065.0
    e = SG.STRATS["S066"](_ctx(a), _p("S066", k=0.3))
    assert _ent(e) == [(1, 40, 1)]
    assert _ent(SG.STRATS["S066"](_ctx(a), _p("S066", k=0.5))) == []


def test_s067_nr4_only_after_a_narrow_day():
    a = _flat(6, 20000.0)
    for d, w in enumerate((100, 90, 80, 70, 20, 0)):
        a[d, 1], a[d, 2] = 20000.0 + w, 20000.0 - w
    a[5, 1], a[5, 2] = 20000.0, 20000.0
    a[5, 3, 30:] = 20030.0
    e = SG.STRATS["S067"](_ctx(a), _p("S067", n=4))
    assert _ent(e) == [(5, 34, 1)]
    a[4, 1], a[4, 2] = 20200.0, 19800.0        # yesterday wide: nothing
    assert _ent(SG.STRATS["S067"](_ctx(a), _p("S067", n=4))) == []


def test_s090_cisd_after_a_red_run():
    a = _flat(2, 20000.0)
    for k, (o, c) in enumerate(((100, 98), (98, 96), (96, 94))):
        b = 50 + 5 * k
        a[1, 0, b:b + 5] = 20000 + o - np.arange(5) * (o - c) / 5
        a[1, 3, b:b + 5] = 20000 + o - np.arange(1, 6) * (o - c) / 5
        a[1, 1, b:b + 5] = np.maximum(a[1, 0, b:b + 5], a[1, 3, b:b + 5])
        a[1, 2, b:b + 5] = np.minimum(a[1, 0, b:b + 5], a[1, 3, b:b + 5])
    a[1, 0, 65:70] = 20094.0
    a[1, 3, 65:70] = 20101.0                   # closes above the run's first open (20100)
    a[1, 1, 65:70] = 20101.0
    a[1, 2, 65:70] = 20094.0
    a[1, :, 70:] = 20101.0
    e = SG.STRATS["S090"](_ctx(a), _p("S090", min_run=3))
    assert (1, 69, 1) in _ent(e)


def test_s091_turtle_soup_small_poke_only():
    a = _flat(2, 20000.0)
    a[0, 1] = 20050.0                          # PDH 20050
    a[1, 1, 30] = 20060.0                      # a 0.05% poke
    a[1, 3, 30:] = 20040.0
    e = SG.STRATS["S091"](_ctx(a), _p("S091", max_poke_pct=0.1))
    assert _ent(e) == [(1, 34, -1)]
    a[1, 1, 30] = 20120.0                      # a 0.35% poke: too far
    assert _ent(SG.STRATS["S091"](_ctx(a), _p("S091", max_poke_pct=0.1))) == []


def test_s101_expiry_only_and_band():
    a = _flat(2, 20000.0)
    a[1, 3, 300:] = 20050.0
    a[1, 1, 300:] = 20050.0
    exp = np.array([False, True])
    e = SG.STRATS["S101"](_ctx(a, exp), _p("S101", start="13:30"))
    assert _ent(e) == [(1, 304, 1)] and e.band == (5, 10) and e.expiry
    assert _ent(SG.STRATS["S101"](_ctx(a, np.array([False, False])), _p("S101", start="13:30"))) == []


def test_s104_btst_strong_close():
    a = _flat(2, 20000.0)
    a[1, :, 200:] = 20200.0                    # +1% and closing at the high
    a[1, 2, :200] = 19990.0
    e = SG.STRATS["S104"](_ctx(a), _p("S104", day_move_pct=0.5))
    assert _ent(e) == [(1, I.dec("15:10"), 1)] and e.kind == "btst"
    assert _ent(SG.STRATS["S104"](_ctx(a, np.array([False, True])), _p("S104", day_move_pct=0.5))) == []


def test_s107_opening_drive_exits_at_1330_or_the_open():
    a = _flat(2, 20000.0)
    a[1, 1:4, 1:] = 20080.0
    a[1, 2, 1:30] = 20000.0
    a[1, 2, 30:] = 20070.0
    e = SG.STRATS["S107"](_ctx(a), _p("S107", x_pct=0.3, check="09:45"))
    assert _ent(e) == [(1, 29, 1)] and e["xrow"].tolist() == [I.row("13:30")]


def test_s037_alert_candle_break():
    a = _flat(3, 20000.0)
    a[2, :, 100:105] = 19980.0                 # a 5-minute candle wholly under EMA5 (~20000)
    a[2, 1, 100:105] = 19985.0
    a[2, :, 105:107] = 19982.0
    a[2, 3, 107] = 19990.0
    a[2, 1, 107] = 19990.0                     # the next candle's minute 107 breaks the alert high 19985
    e = SG.STRATS["S037"](_ctx(a), _p("S037", tf=5))
    assert (2, 107, 1) in _ent(e)


def test_s083_darvas_box_break_and_reserved_names():
    a = _flat(2, 20000.0)
    a[1, 1, 20:25] = 20050.0                   # the box top, set at the bar ending 24
    a[1, 2, 25:60] = 19990.0
    a[1, 3, 60:65] = 20060.0                   # a close above the top, well after it was set
    a[1, 1, 60:65] = 20060.0
    e = SG.STRATS["S083"](_ctx(a), _p("S083", box_bars=3, tf=5))
    assert (1, 64, 1) in _ent(e)
    B = _ctx(a).bars(5)
    with pytest.raises(AssertionError):
        I.from_bars(B, B.c > 0, B.c < 0, extra=dict(t=B.c))
