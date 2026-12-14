"""R229 slice h tests: hand-made index sessions where each rule must fire (and must not) where its page says.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_h.py -q
Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r229sig as SG  # noqa: E402
import r229sig_h as M  # noqa: E402,F401
from test_r220 import _ctx  # noqa: E402

N = 375


def _day(closes, prev=None):
    """One session (4, 375) from 1-minute closes: open = previous close, high / low half a point outside."""
    c = np.asarray(closes, float)
    o = np.r_[c[0] if prev is None else prev, c[:-1]]
    return np.stack([o, np.maximum(o, c) + 0.5, np.minimum(o, c) - 0.5, c])


def _days(paths):
    out, prev = [], None
    for c in paths:
        out.append(_day(c, prev))
        prev = c[-1]
    return np.stack(out)


def _wavy(base=20000.0, amp=50.0):
    """A quiet session oscillating +/- amp around base (daily range ~ 2 amp)."""
    return base + amp * np.sin(np.linspace(0, 6 * np.pi, N))


def _ent(e):
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


def _run(lid, idx, p, **kw):
    f = SG.STRATS[lid] if lid in SG.STRATS else getattr(M, lid.lower())      # L0767: merged into L0306, kept as code
    with np.errstate(all="ignore"):
        return f(_ctx(idx, **kw), p)


# ------------------------------------------------------------------------------------------------ opening ranges
def test_l0760_orb_close_break_and_mid_stop():
    d1 = np.full(N, 20000.0)
    d1[:30] = 20000 + np.tile([-5, 5], 15)
    d1[40:] = 20050.0
    d1[200:] = 19997.0                                   # back through the range mean (20000): the index stop
    e = _run("L0760", _days([np.full(N, 20000.0), d1]), dict(tf=5, or_min=30))
    assert _ent(e) == [(1, 44, 1)]                        # the 5-minute bar 09:55-09:59 closes above the range
    assert e["xrow"][0] == 201
    flat = _run("L0760", _days([np.full(N, 20000.0), np.full(N, 20000.0)]), dict(tf=5, or_min=30))
    assert len(flat) == 0


def test_l0767_dr_break_down_and_opposite_edge_stop():
    d1 = np.full(N, 20000.0)
    d1[:60] = 20000 + np.tile([-5, 5], 30)
    d1[70:] = 19900.0
    d1[120:] = 20100.0                                   # a close beyond the DR high ends the PE
    e = _run("L0767", _days([np.full(N, 20000.0), d1]), dict(tf=5, dr_min=60))
    assert _ent(e) == [(1, 74, -1)]
    assert e["xrow"][0] == 121


def test_l0756_graded_once_at_the_0930_bar():
    d1 = np.full(N, 20000.0)
    d1[15:] = 20020.0
    e = _run("L0756", _days([np.full(N, 20000.0), d1]), dict(tf=5, or_min=15))
    assert _ent(e) == [(1, 19, 1)]
    d2 = np.full(N, 20000.0)
    d2[20:] = 20020.0                                    # inside at the grading bar: a later break is not a signal
    assert len(_run("L0756", _days([np.full(N, 20000.0), d2]), dict(tf=5, or_min=15))) == 0


def test_l0789_acd_a_level_needs_the_time_rule():
    hist = [_wavy() for _ in range(10)]                  # ADR ~ 101 -> A ~ 10.1
    d = np.full(N, 20005.0)
    d[:15] = 20000 + np.tile([0, 10], 8)[:15]            # OR 19999.5 .. 20010.5
    d[15:22] = 20030.0                                   # held 7 minutes above A up (~20020.6)
    d[22:] = 20015.0
    e = _run("L0789", _days(hist + [d]), dict(tf=5, or_min=15, adr=10, a=0.1, c=0.2))
    assert _ent(e) == [(10, 21, 1)]
    d2 = d.copy()
    d2[21] = 20015.0                                     # only 6 minutes: no A
    assert len(_run("L0789", _days(hist + [d2]), dict(tf=5, or_min=15, adr=10, a=0.1, c=0.2))) == 0


def test_l0789_acd_failed_a_then_c_reversal():
    hist = [_wavy() for _ in range(10)]
    d = np.full(N, 20005.0)
    d[:15] = 20000 + np.tile([0, 10], 8)[:15]
    d[15:18] = 20030.0                                   # A up reached (3 minutes, not held)
    d[18:30] = 20005.0                                   # back inside: A up failed
    d[30:] = 19970.0                                     # C down ~ 19979.3, held -> PE at the 7th minute
    e = _run("L0789", _days(hist + [d]), dict(tf=5, or_min=15, adr=10, a=0.1, c=0.2))
    assert _ent(e) == [(10, 36, -1)]
    assert e["xrow"][0] == -1                            # C trades carry no index exit


def test_l0768_previous_last_hour_range_break():
    d0 = np.full(N, 20000.0)
    d0[315:] = 20000 + np.tile([-10, 10], 30)            # last hour 19989.5 .. 20010.5
    d1 = np.full(N, 20000.0)
    d1[100:] = 20030.0
    e = _run("L0768", _days([d0, d1]), dict(tf=5))
    assert _ent(e) == [(1, 104, 1)]


def test_l0774_gap_and_go_and_its_stop():
    hist = [_wavy() for _ in range(10)]                  # previous high ~ 20050.5, close ~ 20000, ADR ~ 101
    d = np.full(N, 20110.0)
    d[:30] = 20100 + np.tile([0, 15], 15)                # OR 20099.5 .. 20115.5, all above the previous high
    d[29] = 20112.0                                      # the lock close in the upper half
    d[150:] = 20040.0                                    # back through the gapped-over level
    idx = _days(hist + [d])
    idx[10, 0, 0] = 20100.0                              # gap open
    idx[10, 2, 0] = 20099.5
    e = _run("L0774", idx, dict(tf=5, or_min=30, adr=10, negl=0.1))
    assert _ent(e) == [(10, 29, 1)]
    assert e["xrow"][0] == 151
    d2 = np.full(N, 20030.0)                             # an open inside the previous range: no play
    assert len(_run("L0774", _days(hist + [d2]), dict(tf=5, or_min=30, adr=10, negl=0.1))) == 0


# ------------------------------------------------------------------------------------------------ chart types / stops
def test_l0832_three_line_break_turnaround():
    d0 = 19000 + 2.0 * np.arange(N)
    d1 = d0[-1] + 2.0 * np.arange(1, N + 1)
    d1[100:] = d1[99] - 150.0                            # one bar erases the last three lines
    e = _run("L0832", _days([d0, d1]), dict(tf=5, lines=3))
    assert _ent(e) == [(1, 104, -1)]


def test_l0825_sar_flips_down_after_a_top():
    d0 = 19000 + 2.0 * np.arange(N)
    d1 = d0[-1] + np.r_[2.0 * np.arange(1, 121), 240 - 2.0 * np.arange(1, N - 119)]
    e = _run("L0825", _days([d0, d1]), dict(tf=5, af0=0.02, afmax=0.2))
    t = _ent(e)
    assert len(t) == 1 and t[0][0] == 1 and t[0][2] == -1 and 120 <= t[0][1] <= 160
    flat_up = _run("L0825", _days([d0, d0[-1] + 2.0 * np.arange(1, N + 1)]), dict(tf=5, af0=0.02, afmax=0.2))
    assert len(flat_up) == 0                             # a steady rise never touches the SAR


def test_l0850_kagi_yang_flip():
    rng = np.random.default_rng(0)
    d0 = 20000 + rng.normal(0, 3, N)
    d1 = 20000 + rng.normal(0, 3, N)
    d1[150:] = 20000 + 3.0 * np.arange(N - 150)         # a rally far past every prior shoulder
    e = _run("L0850", _days([d0, d1]), dict(tf=5, atr_len=14, mult=1.0))
    assert (1, 1) in [(i, s) for i, t, s in _ent(e) if t >= 150]


def test_l0818_safezone_flip_short_on_a_collapse():
    d0 = 20000 + 2.0 * np.arange(N)
    d1 = d0[-1] + 2.0 * np.arange(1, N + 1)
    d1[200:] = d1[199] - 300.0
    e = _run("L0818", _days([d0, d1]), dict(tf=5, n=20, k=2.5))
    assert _ent(e) == [(1, 204, -1)]


def test_c0509_pre_holiday_session_only():
    idx = _days([np.full(N, 20000.0)] * 4)
    days = [date(2025, 1, 6), date(2025, 1, 7), date(2025, 1, 9), date(2025, 1, 10)]   # Wed 8 Jan a holiday
    c = I.Ctx(idx, np.array([d.toordinal() for d in days]), None, {}, "NIFTY", None)
    e = SG.STRATS["C0509"](c, dict(tf=5))
    assert _ent(e) == [(1, 14, 1)]                       # Tuesday only (Friday -> Monday is a weekend)


def test_l0757_orb_atr_trail_exit():
    rng = np.random.default_rng(1)
    d1 = np.full(N, 20000.0) + rng.normal(0, 1, N)
    d1[40:] = 20060.0 + np.arange(N - 40) * 0.5
    d1[150:] = 20010.0                                   # 2 x ATR under the best close: the trail, still inside the OR
    e = _run("L0757", _days([np.full(N, 20000.0), d1]), dict(tf=5, or_min=30, atr_mult=2.0))
    assert _ent(e) == [(1, 44, 1)]
    assert e["xrow"][0] == 151
