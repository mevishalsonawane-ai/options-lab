"""R229 slice b tests (PREREG.md): hand-made index sessions where a rule must fire - and must not - as its page says,
the state machines on hand-made series, and equality with R220's own functions for the four rules R220 priced.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_b.py -q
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
import r220sig as S220  # noqa: E402
import r229sig as SG  # noqa: E402
import r229sig_b as M  # noqa: E402
from test_r220 import _ctx, _days  # noqa: E402

N = I.N
ROWS = {r["id"]: r for r in json.loads((HERE / "parts" / "catalog_b.json").read_text())}


def P(lid, **kw):
    p = dict(ROWS[lid]["params"])
    p.update(kw)
    return p


def _zig(n, base, amp=10.0, per=20):
    t = np.arange(n)
    return base + amp * (2 * np.abs((t % per) / per - 0.5) - 0.5) * 2


def _session(closes):
    """One session (4, 375) from a close path: open = the previous close, high / low 0.5 point outside the body."""
    c = np.asarray(closes, float)
    o = np.r_[c[0], c[:-1]]
    return np.stack([o, np.maximum(o, c) + 0.5, np.minimum(o, c) - 0.5, c])


def _book(kind):
    """Three zigzag sessions around 20,000, then a fourth: zigzag to 10:30 (row 75), then `kind`:
    'up_dn' - up 3 points a minute to 11:30 (row 135), down 3 a minute to 12:35 (row 200), then zigzag;
    'dn_up' - the mirror."""
    days = [_session(_zig(N, 20000.0)) for _ in range(3)]
    c = _zig(N, 20000.0)
    s = 1.0 if kind == "up_dn" else -1.0
    lvl = c[74]
    for r in range(75, 135):
        lvl += 3 * s
        c[r] = lvl
    for r in range(135, 200):
        lvl -= 3 * s
        c[r] = lvl
    c[200:] = _zig(N - 200, lvl)
    days.append(_session(c))
    return np.stack(days)


def _ent(lid, idx, **kw):
    with np.errstate(all="ignore"):
        e = SG.STRATS[lid](_ctx(idx), P(lid, **kw))
    return list(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


# ------------------------------------------------------------------------------------------------ hand-made sessions
def test_vortex_fires_on_the_turns_only():
    e = _ent("L0110", _book("up_dn"))
    d3 = [x for x in e if x[0] == 3]
    assert any(x[2] == 1 and 75 <= x[1] <= 110 for x in d3), d3          # the rise turns VI+ over VI-
    assert any(x[2] == -1 and 135 <= x[1] <= 175 for x in d3), d3        # the fall turns it back
    assert not any(x[2] == -1 and 95 <= x[1] < 135 for x in d3), d3      # never a PE inside the steady rise
    assert not any(x[2] == 1 and 155 <= x[1] < 200 for x in d3), d3      # never a CE inside the steady fall


def test_rsi_cross_back_above_30_after_a_fall():
    e = _ent("L0178", _book("dn_up"))
    d3 = [x for x in e if x[0] == 3]
    assert any(x[2] == 1 and 135 <= x[1] <= 165 for x in d3), d3         # the recovery from oversold
    assert not any(x[2] == 1 and 80 <= x[1] < 135 for x in d3), d3       # no CE while RSI is still falling


def test_awesome_oscillator_zero_crosses():
    e = _ent("L0206", _book("up_dn"))
    d3 = [x for x in e if x[0] == 3]
    assert [x[2] for x in d3 if 75 <= x[1] < 135] == [1], d3
    assert any(x[2] == -1 and 135 <= x[1] <= 200 for x in d3), d3


def test_impulse_macd_silent_in_range_fires_on_escape():
    e = _ent("L0143", _book("up_dn"))
    assert not [x for x in e if x[0] < 3], e                              # inside the smoothed range: no ignition
    d3 = [x for x in e if x[0] == 3]
    assert d3 and d3[0][2] == 1 and 75 <= d3[0][1] <= 135, d3


def test_impulse_macd_exit_on_return_to_zero():
    with np.errstate(all="ignore"):
        e = SG.STRATS["L0143"](_ctx(_book("up_dn")), P("L0143"))
    k = [j for j in range(len(e)) if e["i"][j] == 3 and e["side"][j] == 1][0]
    assert e["xrow"][k] > e["t"][k]


def test_entries_only_inside_the_window():
    for lid in sorted(ROWS):
        if not ROWS[lid]["priced"]:
            continue
        for x in _ent(lid, _book("up_dn")):
            assert SG.WIN[0] <= x[1] <= SG.WIN[1], (lid, x)


# ------------------------------------------------------------------------------------------------ building blocks
def test_pivots_are_known_only_s_bars_later():
    lo = np.array([5, 4, 3, 2, 3, 4, 5, 6, 5, 4, 3, 4, 5], float)
    hi = lo + 1
    pl, ppl, ph, pph = M._pivots(hi, lo, 2)
    assert pl[5] == 3 and pl[12] == 10 and ppl[12] == 3
    assert (pl[:5] == -1).all()                                            # not before the right bars close
    assert ph[9] == 7


def test_failure_swing_bull_and_strict_reset():
    r = np.array([50, 40, 25, 35, 45, 55, 45, 38, 42, 50, 58, 62], float)
    pl, _, ph, _ = M._pivots(r, r, 1)
    bu, be = M._failswing(r, pl, ph, 70.0, 30.0, True)
    assert np.nonzero(bu)[0].tolist() == [10] and not be.any()
    r2 = r.copy()
    r2[7] = 28.0                                                           # the pullback re-enters oversold: void
    r2[8], r2[9] = 29.5, 31.0
    pl, _, ph, _ = M._pivots(r2, r2, 1)
    bu2, _ = M._failswing(r2, pl, ph, 70.0, 30.0, True)
    assert not bu2[:10].any()


def test_pending_trigger_fires_once_and_cancels():
    det = np.array([0, 1, 0, 0, 0, 0], bool)
    trig = np.array([0, 5, 6, 11, 12, 12], float)
    chk = np.array([5, 5, 5, 5, 5, 5], float)
    lv = np.full(6, 10.0)
    inv = np.full(6, 4.0)
    assert np.nonzero(M._pending(det, lv, inv, trig, chk, 1, 30))[0].tolist() == [3]
    chk2 = chk.copy()
    chk2[2] = 3.0                                                          # a close under the invalidation first
    assert not M._pending(det, lv, inv, trig, chk2, 1, 30).any()
    assert not M._pending(det, lv, inv, trig, chk, 1, 1).any()             # the window ran out


def test_rsi2_setups_wait_for_the_exit():
    Lc = np.array([1, 1, 0, 1, 0, 0], bool)
    Sc = np.zeros(6, bool)
    xL = np.array([0, 0, 1, 0, 0, 0], bool)
    L, S = M._setups(Lc, Sc, xL, np.zeros(6, bool))
    assert np.nonzero(L)[0].tolist() == [0, 3] and not S.any()


def test_laguerre_rsi_bounded():
    rng = np.random.default_rng(3)
    x = 100 + np.cumsum(rng.normal(0, 1, 500))
    v = M._laguerre(x, 0.5)
    assert np.nanmin(v) >= 0 and np.nanmax(v) <= 1


def test_weekly_ema_uses_completed_weeks_only():
    rng = np.random.default_rng(1)
    idx = _days(rng, nd=60)
    c = _ctx(idx)
    w = M._weekly_ema(c, 3)
    idx2 = idx.copy()
    idx2[-1] *= 1.5                                                        # the last day's prices change
    w2 = M._weekly_ema(_ctx(idx2), 3)
    assert np.array_equal(np.nan_to_num(w), np.nan_to_num(w2))


# ------------------------------------------------------------------------------------------------ R220 equality
@pytest.mark.parametrize("lid,sid,p220", [
    ("L0157", "S045", {"tf": 5, "set": (12, 26, 9), "zero_filter": False}),
    ("L0176", "S056", {"set": (14, 3, 3), "trend_ema": None}),
    ("L0200", "S057", {"len": 14, "adx_max": None}),
    ("L0209", "S058", {"len": 20, "lv": 100}),
])
def test_same_entries_as_r220(lid, sid, p220):
    rng = np.random.default_rng(11)
    idx = _days(rng, nd=12)
    c = _ctx(idx)
    with np.errstate(all="ignore"):
        a = SG.STRATS[lid](c, P(lid)).as_tuples()
        b = S220.STRATS[sid](c, p220).as_tuples()
    assert a == b and len(a) > 0


def test_catalogue_matches_registry():
    priced = {k for k, r in ROWS.items() if r["priced"]}
    mine = {k for k in SG.STRATS if getattr(SG.STRATS[k], "__module__", "") == "r229sig_b"}
    assert priced == mine and len(priced) <= 41
    for k in priced:
        r = ROWS[k]
        assert r["rule_as_coded"] and r["grid"]["tf"] == [3, 5, 15]
        for a, v in r["grid"].items():
            assert r["params"][a] in v, (k, a)
