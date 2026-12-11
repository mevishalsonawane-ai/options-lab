"""R228 tests: the pause-candle pattern on hand-made candles (2 / 3 / 4 runs, a 5-run, two opposite candles, a close back
inside, the size filter, the mirror, each reversal definition), the natural stop's sale row, the exit rows, the grid
count, and a look-ahead scramble (with a leaky control that must be caught). No market data is read.

    python3 -m pytest research/hunt/r228_pause_candle/test_r228.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r228sig as SG  # noqa: E402
from research.validation import robust as RB  # noqa: E402

G = "G"
R = "R"
D = "D"


def candles(spec, start=100.0, body=2.0, wick=0.5):
    """Hand-made 1-minute candles from a spec string list: G (green: open -> open + body), R (red), D (doji). Each candle
    opens at the previous close. Returns a list of (o, h, l, c)."""
    out, px = [], start
    for s in spec:
        if s == G:
            o, c = px, px + body
        elif s == R:
            o, c = px, px - body
        else:
            o, c = px, px
        up = wick * (0.5 if s == R else 1.0)            # no tied highs / lows where the colour turns
        dn = wick * (0.5 if s == G else 1.0)
        out.append((o, max(o, c) + up, min(o, c) - dn, c))
        px = c
    return out


def day(cs, nd=1):
    idx = np.full((nd, 4, I.N), np.nan)
    for r, (o, h, l, c) in enumerate(cs):
        idx[-1, :, r] = (o, h, l, c)
    if nd > 1:
        idx[:-1] = idx[-1]
    return idx


def ents(cs, rev="none", run="234", k=None, tf=1):
    cx = I.Ctx(day(cs), np.array([738000]), None, None, "NIFTY")
    e = SG.scan(cx, tf, rev, run, k)
    return list(zip(e["t"].tolist(), e["side"].tolist(), e["level"].tolist()))


def brk_up(cs, close_above=1.0, size=None):
    """Append a green breakout candle closing close_above over the last candle's high (the pause)."""
    o, h, l, c = cs[-1]
    top = h + close_above
    lo = c - 0.1 if size is None else top - size
    cs.append((c, top + 0.1, min(lo, c), top))
    return cs


def brk_dn(cs, close_below=1.0):
    o, h, l, c = cs[-1]
    bot = l - close_below
    cs.append((c, c + 0.1, bot - 0.1, bot))
    return cs


# ------------------------------------------------------------------------------------------------ the pattern
@pytest.mark.parametrize("n", [2, 3, 4])
def test_run_2_3_4_then_pause_then_close_above_buys_ce(n):
    cs = brk_up(candles([D] + [G] * n + [R]))
    got = ents(cs)
    pause = cs[-2]
    assert got == [(len(cs) - 1, 1, pause[2])]          # decision at the breakout bar, CE, natural stop = pause low


def test_run_of_five_is_not_the_pattern():
    assert ents(brk_up(candles([D] + [G] * 5 + [R]))) == []


def test_run_sets_as_neighbours():
    cs2 = brk_up(candles([D, G, G, R]))
    cs3 = brk_up(candles([D, G, G, G, R]))
    cs4 = brk_up(candles([D, G, G, G, G, R]))
    assert len(ents(cs2, run="23")) == 1 and len(ents(cs2, run="3")) == 0
    assert len(ents(cs3, run="23")) == 1 and len(ents(cs3, run="3")) == 1
    assert len(ents(cs4, run="23")) == 0 and len(ents(cs4, run="3")) == 0 and len(ents(cs4, run="234")) == 1


def test_two_opposite_candles_invalidate():
    # G G R R then a green close above the second red's high: the 'pause' would be R2 with no green run before it
    cs = brk_up(candles([D, G, G, R, R]))
    assert ents(cs) == []
    # G G R then a RED bar closing above the pause high (a gap-up red): a second opposite candle, invalid
    cs = candles([D, G, G, R])
    o, h, l, c = cs[-1]
    cs.append((h + 3.0, h + 3.2, h + 0.8, h + 1.0))
    assert ents(cs) == []


def test_close_back_inside_is_skipped():
    cs = candles([D, G, G, R])
    o, h, l, c = cs[-1]
    cs.append((c, h + 2.0, c - 0.1, h - 0.1))           # broke above the pause high but closed back inside
    assert ents(cs) == []
    cs[-1] = (c, h + 2.0, c - 0.1, h)                    # a close exactly at the high is not above it
    assert ents(cs) == []


def test_only_the_very_next_candle_counts():
    cs = candles([D, G, G, R, D])                        # a doji after the pause, then a breakout: no entry
    cs = brk_up(cs, close_above=3.0)
    assert ents(cs) == []


def test_mirror_buys_pe_with_pause_high_as_stop():
    cs = brk_dn(candles([D, R, R, R, G]))
    got = ents(cs)
    assert got == [(len(cs) - 1, -1, cs[-2][1])]


def test_size_filter():
    base = candles([D] * 20, wick=2.0) + candles([G, G, R], body=2.0, wick=0.5)   # ranges 4 (doji) / 3 before q
    rng_before = np.mean([h - l for (o, h, l, c) in base[-20:]])
    big = brk_up(list(base), close_above=1.0, size=13.0)        # breakout range ~13.1
    rq = big[-1][1] - big[-1][2]
    assert rq > 3 * rng_before
    assert len(ents(big, k=None)) == 1
    assert ents(big, k=1.5) == [] and ents(big, k=2.0) == [] and ents(big, k=3.0) == []
    small = brk_up(list(base), close_above=0.5)
    assert (small[-1][1] - small[-1][2]) < 1.5 * rng_before
    assert len(ents(small, k=1.5)) == 1
    # too little history for the average: no trade when the filter is on
    short = brk_up(candles([D, G, G, R]))
    assert ents(short, k=2.0) == [] and len(ents(short, k=None)) == 1


def test_flip_needs_a_run_the_other_way_first_and_only_the_first_flip():
    assert ents(brk_up(candles([D, G, G, R])), rev="flip") == []
    cs = brk_up(candles([R, R, D, G, G, R]))
    assert len(ents(cs, rev="flip")) == 1
    # a second up-flip later the same day does not count
    cs2 = brk_up(candles([R, R, G, G, D, R, R, D, G, G, R]))
    got = ents(cs2, rev="flip")
    assert got == []


def test_ema_reversal():
    down = candles([R] * 30, start=200.0, body=1.0)
    cs = down + candles([G, G, G], start=down[-1][3], body=6.0)
    cs = cs + candles([R], start=cs[-1][3], body=1.0)
    cs = brk_up(cs)
    assert len(ents(cs, rev="ema")) == 1
    up = candles([G] * 30, start=100.0, body=1.0)                 # no reversal: always above the EMA
    cs = up + candles([G, G, G], start=up[-1][3], body=1.0)        # (a 33-green run is no pattern anyway)
    cs = candles([G] * 30, start=100.0, body=1.0) + candles([D, G, G, R], start=130.0, body=1.0)
    assert ents(brk_up(cs), rev="ema") == []


def test_swing_reversal():
    # lower highs (two swing highs, the second lower), then a close above the last one
    seq = [G, G, G, R, R, R, R, G, G, R, R, R, R, R]
    cs = candles(seq, start=100.0, body=2.0)
    cs = cs + candles([G, G, G], start=cs[-1][3], body=4.0) + candles([R], start=cs[-1][3] + 12.0, body=1.0)
    cs = brk_up(cs)
    assert len(ents(cs, rev="swing")) == 1
    assert len(ents(cs, rev="none")) == 1


def test_no_entry_after_1430():
    cs = candles([D] * 312 + [G, G, R])
    cs = brk_up(cs)                                      # breakout at row 315 > 314
    assert ents(cs) == []


def test_timeframe_bars_decide_at_the_bar_end():
    # 5-minute bars built from minutes: each 5-minute block one hand-made candle spread over its minutes
    cs5 = brk_up(candles([D, G, G, R]))
    mins = []
    for (o, h, l, c) in cs5:
        mins += [(o, h, l, o), (o, h, l, o), (o, o, l, o), (o, h, o, o), (o, o, o, c)]
    got = ents(mins, tf=5)
    assert got == [(4 * 5 + 4, 1, cs5[-2][2])]


# ------------------------------------------------------------------------------------------------ the natural stop
def test_nat_rows_touch_then_next_open():
    L = np.full((1, I.N), 100.0)
    H = np.full((1, I.N), 101.0)
    L[0, 50] = 94.0
    H[0, 60] = 110.0
    out = np.full(2, -1, np.int64)
    SG.nat_rows(L, H, np.array([0, 0]), np.array([10, 10]), np.array([1, -1]), np.array([95.0, 105.0]), out)
    assert out.tolist() == [51, 61]
    SG.nat_rows(L, H, np.array([0]), np.array([10]), np.array([1]), np.array([90.0]), out[:1])
    assert out[0] == -1


# ------------------------------------------------------------------------------------------------ the grid and exits
def test_grid_is_270_and_unique():
    import r228study as ST
    V = ST.variants()
    assert len(V) == 270 and len({v["id"] for v in V}) == 270
    assert sum(v["block"] == "entry" for v in V) == 54
    assert sum(v["block"] == "exit" for v in V) == 207
    assert sum(v["block"] == "strike" for v in V) == 9
    nb = ST.neighbour_specs(V[0])
    assert all(n["rev"] == V[0]["rev"] for n in nb)


def test_exit_rows_combine_nat_and_time():
    import r228study as ST
    c = dict(e=np.array([11, 11, 11]), ef=np.array([11, 12, -1]), nat=np.array([40, 200, -1]))
    assert ST.exit_rows(c, "nat", None).tolist() == [40, 200, -1]
    assert ST.exit_rows(c, "nat", 60).tolist() == [40, 72, -1]
    assert ST.exit_rows(c, 0.3, 60).tolist() == [71, 72, -1]
    assert ST.exit_rows(c, 0.3, None).tolist() == [-1, -1, -1]


# ------------------------------------------------------------------------------------------------ look-ahead
def _walk_days(nd=12, seed=0):
    rng = np.random.default_rng(seed)
    idx = np.full((nd, 4, I.N), np.nan)
    px = 20000.0
    for d in range(nd):
        for r in range(I.N):
            o = px
            c = o + rng.normal() * 6
            idx[d, :, r] = (o, max(o, c) + abs(rng.normal()) * 3, min(o, c) - abs(rng.normal()) * 3, c)
            px = c
    return idx


@pytest.mark.parametrize("tf", [3, 5, 15])
@pytest.mark.parametrize("rev", ["ema", "swing", "flip"])
def test_scramble_guard_on_every_cell(tf, rev):
    idx = _walk_days()
    nd = idx.shape[0]
    rng = np.random.default_rng(tf * 7 + len(rev))
    for _ in range(4):
        cut_day, cut_row = int(rng.integers(2, nd)), int(rng.integers(0, I.N))

        def fn(data, tt, cut_day=cut_day):
            a = np.asarray(data, float).reshape(nd, I.N, 4).transpose(0, 2, 1)
            cx = I.Ctx(np.ascontiguousarray(a), np.arange(nd) + 738000, None, None, "NIFTY")
            with np.errstate(all="ignore"):
                e = SG.scan(cx, tf, rev, "234", 2.0)
            flat = e["i"] * I.N + e["t"]
            keep = flat <= tt
            return tuple(zip(e["i"][keep].tolist(), e["t"][keep].tolist(), e["side"][keep].tolist()))

        flat = idx.transpose(0, 2, 1).reshape(nd * I.N, 4).copy()
        t = cut_day * I.N + cut_row
        assert RB.scramble_guard(fn, flat, t)


def test_scramble_catches_a_leaky_control():
    idx = _walk_days(nd=4, seed=3)
    nd = idx.shape[0]

    def leaky(data, tt):
        a = np.asarray(data, float).reshape(nd, I.N, 4).transpose(0, 2, 1).copy()
        a[:, 3, :-1] = a[:, 3, 1:]                       # peeks at the next minute's close
        cx = I.Ctx(np.ascontiguousarray(a), np.arange(nd) + 738000, None, None, "NIFTY")
        with np.errstate(all="ignore"):
            e = SG.scan(cx, 3, "none", "234", None)
        keep = e["i"] * I.N + e["t"] <= tt
        return tuple(zip(e["i"][keep].tolist(), e["t"][keep].tolist()))

    flat = idx.transpose(0, 2, 1).reshape(nd * I.N, 4).copy()
    caught = 0
    for d in range(1, nd):
        for r in (29, 89, 149, 209):                      # cuts at a 3-minute bar's last minute
            if not RB.scramble_guard(leaky, flat, d * I.N + r):
                caught += 1
    assert caught > 0
