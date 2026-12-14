"""R229 slice f tests: hand-made index sessions where a pattern must fire (and must not), the zigzag's confirmation lag,
and the bull / bear mirror symmetry of the two-sided rules. Index data only (no option price).

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_f.py -q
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
import r229sig_f as M  # noqa: E402
from r229sig import STRATS  # noqa: E402
from test_r220 import _ctx, _days, _extras  # noqa: E402

CAT = {r["id"]: r for r in json.loads((HERE / "parts" / "catalog_f.json").read_text())}


def _p(lid, **kw):
    p = dict(CAT[lid]["params"])
    p.update(kw)
    return p


FLAT = (100.0, 100.2, 99.8, 100.0)          # a quiet filler bar: no colour, no inside / outside relation to its twin


def _day(bars):
    """One session (4, 375) from 75 five-minute bars (o, h, l, c): each bar's minutes walk o -> high -> low -> c for a
    falling bar and o -> low -> high -> c otherwise, so the 5-minute bar has exactly that OHLC."""
    bars = list(bars) + [FLAT] * (75 - len(bars))
    out = np.zeros((4, I.N))
    for b, (o, h, lo, c) in enumerate(bars):
        path = [o, h, lo, c, c] if c < o else [o, lo, h, c, c]
        for k in range(5):
            r = b * 5 + k
            a, z = path[k], path[min(k + 1, 4)]
            out[:, r] = (a, max(a, z), min(a, z), z)
    return out


def _ents(lid, days, **kw):
    c = _ctx(np.stack(days))
    e = STRATS[lid](c, _p(lid, **kw))
    return e, sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


# ------------------------------------------------------------------------------------------------ engulfing bar (L0582)
def _engulf_day(trigger_high):
    bars = [FLAT] * 20
    bars.append((100.0, 101.2, 99.0, 101.0))                  # sweeps the prior low, closes above the prior high
    bars.append((101.0, trigger_high, 100.8, 101.0))            # the next bar: does it trade above 101.2?
    bars += [(101.0, 101.1, 100.9, 101.0)] * 12
    return _day(bars)


def test_engulfing_bar_enters_on_the_trigger_break():
    e, got = _ents("L0582", [_engulf_day(101.5)])
    assert got == [(0, 21 * 5 + 1, 1)]                          # the minute of bar 21 that trades to 101.5
    assert e["lv_st"][0] == pytest.approx(99.0)                 # its stop: the signal bar's low


def test_engulfing_bar_without_a_trigger_break_does_not_enter():
    _, got = _ents("L0582", [_engulf_day(101.15)])
    assert got == []


def test_engulfing_bar_void_before_trigger():
    bars = [FLAT] * 20 + [(100.0, 101.2, 99.0, 101.0), (100.5, 100.6, 98.8, 99.2), (99.2, 101.6, 99.1, 101.5)]
    _, got = _ents("L0582", [_day(bars)])
    assert all(t > 22 * 5 + 4 or s < 0 for _, t, s in got) and (0, 22 * 5 + 1, 1) not in got


# ------------------------------------------------------------------------------------------------ three-bar reversal (L0590)
def test_three_bar_reversal_fires_and_not():
    base = [FLAT] * 10
    pat = [(101.0, 101.2, 99.8, 100.0), (100.0, 100.4, 99.0, 99.2)]
    _, got = _ents("L0590", [_day(base + pat + [(99.2, 101.5, 99.1, 101.3)])])
    assert got == [(0, 12 * 5 + 4, 1)]
    _, got = _ents("L0590", [_day(base + pat + [(99.2, 101.1, 99.1, 101.0)])])
    assert got == []


# ------------------------------------------------------------------------------------------------ CBC flip (L0588)
def test_cbc_flip_and_its_opposite_flip_exit():
    bars = [FLAT] * 5 + [(100, 100.1, 99.5, 99.6), (99.6, 99.7, 99.1, 99.2), (99.2, 100.2, 99.1, 100.0)]
    bars += [FLAT] * 4 + [(100.0, 100.1, 99.0, 99.1)]             # bar 12 closes below bar 11's low
    e, got = _ents("L0588", [_day(bars)])
    longs = [x for x in got if x[2] > 0]
    assert (0, 7 * 5 + 4, 1) in longs
    k = [j for j in range(len(e)) if e["t"][j] == 7 * 5 + 4][0]
    assert e["xrow"][k] == 12 * 5 + 4 + 1                       # sold at the open after bar 12's close


# ------------------------------------------------------------------------------------------------ hikkake (L0613)
def _hik(delay):
    bars = [FLAT] * 10
    bars += [(100.0, 101.0, 99.0, 100.0), (100.0, 100.5, 99.5, 100.0), (100.0, 100.3, 99.2, 99.9)]
    bars += [FLAT] * delay + [(100.0, 100.0, 99.9, 99.95), (99.95, 100.7, 99.9, 100.6)]
    return _day(bars)


def test_hikkake_snap_back_inside_the_window():
    _, got = _ents("L0613", [_hik(0)])
    assert (0, 14 * 5 + 1, 1) in got                            # bar 14's 2nd minute trades above the inside high 100.5


def test_hikkake_late_trigger_is_void():
    _, got = _ents("L0613", [_hik(3)])
    assert not [x for x in got if x[2] > 0]


# ------------------------------------------------------------------------------------------------ the zigzag never repaints
def test_zigzag_pivot_known_only_after_its_right_bars():
    h = np.r_[np.linspace(100, 110, 30), np.linspace(109, 100, 30)]
    lo = h - 0.5
    s = 5
    P, Bx, T, chg = M._zz(h, lo, s, 3)
    j = int(np.argmax(h))
    assert chg[j + s] and Bx[j + s, -1] == j and T[j + s] == 1
    assert not (Bx[: j + s] == j).any()


# ------------------------------------------------------------------------------------------------ mirror symmetry
MIRROR = ["L0544", "L0546", "L0547", "L0549", "L0550", "L0553", "L0555", "L0558", "L0562", "L0564", "L0571", "L0572",
          "L0573", "L0576", "L0582", "L0584", "L0586", "L0587", "L0588", "L0589", "L0590", "L0599", "L0613", "L0616",
          "L0618", "L0623", "L0625"]


@pytest.mark.parametrize("lid", MIRROR)
def test_two_sided_rules_are_mirror_images(lid):
    """The same sessions mirrored (prices reflected about a constant, highs and lows swapped) give the same entries
    with the sides swapped: the bearish form is exactly the bullish rule."""
    rng = np.random.default_rng(11)
    idx = _days(rng, nd=12)
    k = 40000.0
    mir = np.stack([k - idx[:, 0], k - idx[:, 2], k - idx[:, 1], k - idx[:, 3]], 1)
    p = _p(lid)
    a = STRATS[lid](_ctx(idx), p)
    b = STRATS[lid](_ctx(mir), p)
    ta = sorted(zip(a["i"].tolist(), a["t"].tolist(), a["side"].tolist()))
    tb = sorted(zip(b["i"].tolist(), b["t"].tolist(), (-b["side"]).tolist()))
    assert ta == tb


def test_one_sided_items_trade_one_side_only():
    rng = np.random.default_rng(4)
    idx = _days(rng, nd=20, vol=0.0012)
    ex, av = _extras(rng, 20, idx)
    c = _ctx(idx, extras=ex, atmvol=av)
    for lid, side in (("L0543", -1), ("L0570", -1), ("L0578", -1), ("L0579", -1), ("L0596", -1), ("L0609", -1),
                      ("L0601", 1), ("L0605", 1), ("L0619", 1), ("L0620", 1)):
        e = STRATS[lid](c, _p(lid))
        assert set(e["side"].tolist()) <= {side}, lid


def test_catalogue_rows_match_the_registry():
    priced = {k for k, r in CAT.items() if r["priced"]}
    mine = {k for k in STRATS if k in CAT}
    assert priced == mine and len(priced) <= 41
    for k in priced:
        r = CAT[k]
        assert r["rule_as_coded"] and r["params"]["tf"] in r["grid"]["tf"] and len(r["grid"]) <= 2
        assert all(r["params"][g] in v for g, v in r["grid"].items())
        assert r["index_entries"]["NIFTY"] > 0 and r["index_entries"]["SENSEX"] > 0
