"""R229 slice g tests: hand-made index sessions on which the pages' rules must fire (and must not), plus a look-ahead
scramble on longer / tick-rounded synthetic data for the items the shared test sees no entries for on 14 days.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_g.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r229sig as SG  # noqa: E402
import r229sig_g  # noqa: E402,F401
from test_r220 import _ctx, _days, _extras  # noqa: E402

N = 375
CAT = json.loads((HERE / "parts" / "catalog_g.json").read_text())
PAR = {r["id"]: r["params"] for r in CAT if r["priced"]}


def _row(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 60 + m - 555


def _day(path, pad=0.2):
    """One session from 375 minute closes: open = previous close, high / low = the body +/- pad."""
    c = np.asarray(path, float)
    o = np.r_[c[0], c[:-1]]
    return np.stack([o, np.maximum(o, c) + pad, np.minimum(o, c) - pad, c])


def _ramp(points):
    """Piecewise-linear minute closes through (row, price) points, flat after the last."""
    r = [p[0] for p in points]
    v = [p[1] for p in points]
    return np.interp(np.arange(N), r, v)


def _ents(lid, idx, p=None, atmvol=None):
    c = _ctx(np.asarray(idx, float), atmvol=atmvol)
    e = SG.STRATS[lid](c, p or PAR[lid])
    return e, sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


def test_catalogue_matches_registry():
    mine = {k for k, f in SG.STRATS.items() if f.__module__ == "r229sig_g"}
    assert mine == set(PAR)
    assert len(PAR) <= 41
    for r in CAT:
        if r["priced"]:
            assert r["rule_as_coded"] == " ".join(SG.STRATS[r["id"]].__doc__.split())
            assert r["params"]["tf"] in r["grid"]["tf"]
            assert set(r["index_entries"]) == {"NIFTY", "SENSEX"}
        if r["class"] == "duplicate":
            assert r["merged_into"]


def test_floor_pivot_cross_fires_up_then_exits_on_the_cross_down():
    d0 = _day(_ramp([(0, 100), (100, 110), (250, 90), (374, 100)]))           # P = (110.2 + 89.8 + 100) / 3 = 100
    d1 = _day(_ramp([(0, 95), (60, 95), (80, 105), (180, 105), (200, 95), (374, 95)]))
    e, got = _ents("L0673", [d0, d1])
    assert [g[2] for g in got] == [1, -1]
    assert all(g[0] == 1 for g in got)
    assert _row("10:15") <= got[0][1] <= _row("10:40")
    assert e["xrow"][0] == got[1][1] + 1                                       # sold after the cross back down


def test_floor_pivot_no_entry_while_price_stays_above_P():
    d0 = _day(_ramp([(0, 100), (100, 110), (250, 90), (374, 100)]))
    d1 = _day(_ramp([(0, 103), (200, 107), (374, 104)]))
    assert _ents("L0673", [d0, d1])[1] == []


def test_monday_range_break_on_tuesday_not_on_monday():
    mon = _day(_ramp([(0, 100), (100, 101), (200, 99), (374, 100)]))          # 6 Jan 2025 is a Monday
    tue = _day(_ramp([(0, 100), (100, 100.5), (120, 103), (374, 103)]))
    e, got = _ents("L0671", [mon, tue])
    assert len(got) == 1 and got[0][0] == 1 and got[0][2] == 1
    assert _row("10:55") <= got[0][1] <= _row("11:20")
    mon2 = _day(_ramp([(0, 100), (60, 100), (100, 104), (374, 104)]))        # a Monday breaking out of nothing
    assert all(g[0] == 1 for g in _ents("L0671", [mon2, tue])[1])                 # never on the Monday itself


def _bars5(spec, start=100.0):
    """Minute closes from a list of 5-minute candles (open, high, low, close); the session is flat before and after."""
    path = np.full(N, start)
    lo_hi = []
    for k, (o, h, l, c) in enumerate(spec):
        b = _row("10:00") // 5 + k
        r0 = b * 5
        seg = [o, h, l, (h + l) / 2, c] if c >= o else [o, l, h, (h + l) / 2, c]
        path[r0:r0 + 5] = seg
        lo_hi.append((r0, o, h, l))
    path[r0 + 5:] = path[r0 + 4]
    idx = _day(path, pad=0.0)
    for r0, o, h, l in lo_hi:                                                    # exact bar highs / lows
        idx[0, r0] = o
    return idx


def test_rally_base_drop_dbr_fires_on_the_second_rally_candle():
    spec = [(100, 100.2, 98.8, 99), (99, 99.1, 97.9, 98), (98, 99, 97, 98.1), (98.1, 99.2, 98, 99), (99, 100.1, 98.9, 100)]
    flat = _day(np.full(N, 100.0))
    e, got = _ents("L0650", [flat, _bars5(spec)])
    sec = (_row("10:00") // 5 + 4) * 5 + 4
    assert (1, sec, 1) in got
    assert all(g[2] == 1 for g in got if g[0] == 1 and g[1] >= _row("10:00"))


def test_rally_base_drop_no_signal_without_a_base_candle():
    spec = [(100, 100.2, 98.8, 99), (99, 99.1, 97.9, 98), (98, 99.1, 97.9, 99), (99, 100.1, 98.9, 100)]   # D D R R
    flat = _day(np.full(N, 100.0))
    got = _ents("L0650", [flat, _bars5(spec)])[1]
    assert not [g for g in got if g[0] == 1 and _row("10:00") <= g[1] <= _row("10:25")]


def test_wickless_open_retest_buys_and_a_break_through_does_not():
    flat = _day(np.full(N, 100.0), pad=0.0)
    d = flat.copy()
    path = np.full(N, 100.0)
    b0 = _row("10:00")
    path[b0:b0 + 5] = [100.5, 101, 101.5, 102, 102.5]                          # a bull bar opening at its low (100)
    path[b0 + 5:b0 + 40] = 102.5
    path[b0 + 40:b0 + 45] = [101.5, 100.5, 99.98, 100.4, 100.8]                  # back to 100, closes above
    path[b0 + 45:] = 100.8
    d = _day(path, pad=0.0)
    d[0, b0] = 100.0                                                             # the bar's open = its low
    d[2, b0] = 100.0
    d[2, b0 + 42] = 99.95
    e, got = _ents("C0779", [flat, d])
    assert (1, b0 + 44, 1) in got
    path2 = path.copy()
    path2[b0 + 40:b0 + 45] = [101.5, 100.5, 99.5, 99.2, 99.0]                    # the return breaks through: no CE
    path2[b0 + 45:] = 99.0
    d2 = _day(path2, pad=0.0)
    d2[0, b0], d2[2, b0] = 100.0, 100.0
    got2 = _ents("C0779", [flat, d2])[1]
    assert (1, b0 + 44, 1) not in got2


def test_52_week_high_break_fires_once():
    rng = np.random.default_rng(3)
    days = [_day(100 + rng.uniform(-0.5, 0.5, N)) for _ in range(255)]
    last = _day(_ramp([(0, 100), (120, 100), (140, 103), (374, 103)]))
    e, got = _ents("L0684", days + [last])
    assert [g for g in got if g[0] == 255] and all(g[2] == 1 for g in got if g[0] == 255)
    assert not [g for g in got if g[0] < 255]                                    # no level before 200 sessions, then flat


def test_kalman_cross_follows_a_jump_and_not_flat():
    flat = [_day(np.full(N, 100.0), pad=0.0) for _ in range(3)]
    assert _ents("L0699", flat)[1] == []
    up = _day(_ramp([(0, 100), (100, 100), (110, 104), (374, 104)]), pad=0.0)
    got = _ents("L0699", flat + [up])[1]
    assert got and got[0][0] == 3 and got[0][2] == 1


def test_sr_break_needs_the_volume_proxy():
    rng = np.random.default_rng(7)
    base = [_day(100 + 0.3 * np.sin(np.arange(N) / 9.0) + rng.normal(0, 0.01, N)) for _ in range(3)]
    brk = _day(np.r_[100 + 0.3 * np.sin(np.arange(200) / 9.0), np.linspace(100.3, 103, 20), np.full(155, 103)])
    idx = base + [brk]
    quiet = np.full((4, N), 1000.0)
    loud = quiet.copy()
    loud[3, 195:225] = 6000.0
    got_q = [g for g in _ents("L0644", idx, atmvol=quiet)[1] if g[0] == 3]
    got_l = [g for g in _ents("L0644", idx, atmvol=loud)[1] if g[0] == 3]
    assert got_q == []
    assert got_l and got_l[0][2] == 1


def test_fib_pivot_r1_cross():
    d0 = _day(_ramp([(0, 100), (100, 110), (250, 90), (374, 100)]))          # R1 = 100 + 0.382 x 20.4 = 107.8
    d1 = _day(_ramp([(0, 101), (100, 104), (130, 109), (374, 109)]))
    got = _ents("L0661", [d0, d1])[1]
    assert len(got) == 1 and got[0][2] == 1 and _row("10:55") <= got[0][1] <= _row("11:25")


# ------------------------------------------------------------------------------------------------ extra look-ahead
def _scramble(lid, nd=40, seeds=(1, 2), tick=None, p=None):
    p = p or PAR[lid]
    bad, seen = 0, 0
    for sd in seeds:
        rng = np.random.default_rng(sd)
        idx = _days(rng, nd=nd, vol=0.0012)
        if tick:
            idx = np.round(idx / tick) * tick
            idx[:, 1] = np.maximum(idx[:, 1], np.maximum(idx[:, 0], idx[:, 3]))
            idx[:, 2] = np.minimum(idx[:, 2], np.minimum(idx[:, 0], idx[:, 3]))
        _, av = _extras(rng, nd, idx)
        av = av * (1 + 3 * (rng.random(av.shape) < 0.05))
        base = _ents(lid, idx, p, av)[1]
        seen += len(base)
        for _ in range(3):
            k = int(rng.integers(nd // 2, nd - 1))
            r = int(rng.integers(30, 370))
            z = idx.copy()
            nz = _days(np.random.default_rng(sd * 100 + k + r), nd=nd, start=float(idx[k, 3, r]), vol=0.0012)
            if tick:
                nz = np.round(nz / tick) * tick
            z[k, :, r + 1:] = nz[k, :, r + 1:]
            z[k + 1:] = nz[k + 1:]
            z[:, 1] = np.maximum(z[:, 1], np.maximum(z[:, 0], z[:, 3]))
            z[:, 2] = np.minimum(z[:, 2], np.minimum(z[:, 0], z[:, 3]))
            avz = av.copy()
            avz[k, r + 1:] = rng.integers(100, 5000, avz[k, r + 1:].shape)
            avz[k + 1:] = rng.integers(100, 5000, avz[k + 1:].shape)
            got = _ents(lid, z, p, avz)[1]
            bad += [x for x in base if (x[0], x[1]) <= (k, r)] != [x for x in got if (x[0], x[1]) <= (k, r)]
    return bad, seen


@pytest.mark.parametrize("lid,nd,tick,p", [("C0779", 30, 1.0, None), ("L0735", 40, None, None),
                                           ("L0644", 40, None, {"tf": 5, "lr": 5, "vol_thr": 0}),
                                           ("L0684", 230, None, None), ("L0694", 40, None, None), ("L0654", 40, None, None)])
def test_lookahead_on_longer_data(lid, nd, tick, p):
    bad, seen = _scramble(lid, nd=nd, tick=tick, p=p)
    assert bad == 0
    assert seen > 0, f"{lid}: no entries to check"
