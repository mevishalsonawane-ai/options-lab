"""R229 slice c tests: hand-made index sessions where a page's rule must fire (and must not), R220 equalities that the
catalogue claims, and a prefix (truncation) look-ahead check for the items whose synthetic scramble sees few entries.
No option price is read.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_c.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r220sig as S2  # noqa: E402
import r229sig as SG  # noqa: E402
import r229sig_c  # noqa: E402,F401
from test_r220 import _ctx, _days, _extras  # noqa: E402

N = 375
FLAT = (20000.0, 20005.0, 19995.0, 20000.0)


def _day(bars):
    """One session (4, 375) from 75 five-minute bars (o, h, l, c): minute 1 goes o -> h, minute 2 h -> l, minutes 3-5
    l -> c, so each bar's open / high / low / close are exactly as given."""
    assert len(bars) == 75
    out = np.zeros((4, N))
    for b, (o, h, lo, c) in enumerate(bars):
        path = [(o, h), (h, lo), (lo, lo + (c - lo) / 3), (lo + (c - lo) / 3, lo + 2 * (c - lo) / 3), (lo + 2 * (c - lo) / 3, c)]
        for k, (a, z) in enumerate(path):
            r = b * 5 + k
            out[:, r] = (a, max(a, z), min(a, z), z)
    return out


def _sess(days):
    return np.stack(days)


def _ent(lid, idx, p, **kw):
    with np.errstate(all="ignore"):
        e = SG.STRATS[lid](_ctx(idx, **kw), p)
    return e


def _flat_days(n, bar=FLAT):
    return [_day([bar] * 75) for _ in range(n)]


def test_registered_ids():
    mine = {k for k in SG.STRATS if getattr(SG.STRATS[k], "__module__", "") == "r229sig_c"}
    assert len(mine) == 38 and len(mine) <= 41


# ------------------------------------------------------------------------------------------------ L0216 ROC
def test_roc_zero_cross_fires_once_on_the_turn():
    up = [FLAT] * 30 + [(20000 + 10 * k, 20000 + 10 * (k + 1), 20000 + 10 * k, 20000 + 10 * (k + 1)) for k in range(45)]
    flat = [(20000.0, 20000.0, 20000.0, 20000.0)] * 75
    idx = _sess([_day(flat), _day(flat[:30] + up[30:])])
    e = _ent("L0216", idx, {"tf": 5, "len": 9})
    assert e.as_tuples() == [(1, 30 * 5 + 4, 1)]        # the first rising bar's close (10:45 bar), CE
    idx2 = _sess([_day(flat), _day(flat)])
    assert len(_ent("L0216", idx2, {"tf": 5, "len": 9})) == 0


# ------------------------------------------------------------------------------------------------ L0225 NR4 breakout
def test_nr4_box_break():
    wide = (20000.0, 20010.0, 19990.0, 20000.0)
    narrow = (20000.0, 20002.0, 19998.0, 20000.0)
    brk = (20000.0, 20016.0, 19999.0, 20015.0)
    bars = [wide] * 30 + [narrow] + [wide] * 4 + [brk] + [wide] * 39
    idx = _sess([_day([wide] * 75), _day(bars)])
    e = _ent("L0225", idx, {"tf": 5, "pattern": "both"})
    assert e.as_tuples()[0] == (1, 35 * 5 + 4, 1)
    # no narrow bar: nothing (equal ranges are never 'narrower')
    assert len(_ent("L0225", _sess([_day([wide] * 75)] * 2), {"tf": 5, "pattern": "both"})) == 0


# ------------------------------------------------------------------------------------------------ L0254 Acceleration Bands
def test_acceleration_bands_second_close_only():
    base = (20000.0, 20010.0, 19990.0, 20000.0)
    b1 = (20000.0, 20100.0, 20000.0, 20100.0)
    b2 = (20100.0, 20130.0, 20100.0, 20130.0)
    bars = [base] * 40 + [b1, b2] + [b2] * 0 + [(20130.0, 20135.0, 20125.0, 20130.0)] * 33
    idx = _sess([_day([base] * 75), _day(bars)])
    e = _ent("L0254", idx, {"tf": 5, "len": 20, "factor": 4.0})
    t = e.as_tuples()
    assert t[0] == (1, 41 * 5 + 4, 1)                     # the 2nd close above the upper band, not the 1st
    assert all(x[1] != 40 * 5 + 4 for x in t)


# ------------------------------------------------------------------------------------------------ L0306 Initial balance
def test_initial_balance_break_and_stop_level():
    bars = [FLAT] * 75
    bars = bars[:20] + [(20000.0, 20031.0, 19999.0, 20030.0)] + [(20030.0, 20035.0, 20025.0, 20030.0)] * 54
    idx = _sess([_day([FLAT] * 75), _day(bars), _day([FLAT] * 75)])
    e = _ent("L0306", idx, {"tf": 5, "ib_min": 60})
    assert e.as_tuples() == [(1, 20 * 5 + 4, 1)]
    assert e["rl"][0] == 19995.0                         # index stop: the IB's other side


# ------------------------------------------------------------------------------------------------ L0315 80% rule
def _min_day(closes):
    c = np.asarray(closes, float)
    o = np.r_[c[0], c[:-1]]
    return np.stack([o, np.maximum(o, c) + 1, np.minimum(o, c) - 1, c])


def test_eighty_percent_rule():
    d0 = np.r_[np.full(38, 20045.0), np.full(38, 19955.0), np.full(N - 76, 20000.0)]
    d1 = np.r_[np.full(10, 20060.0), np.full(N - 10, 20000.0)]          # opens above value, accepted inside
    pat = np.r_[np.full(10, 20060.0), np.tile(np.r_[np.full(30, 20000.0), np.full(10, 20060.0)], 10)][:N]
    idx = _sess([_min_day(d0), _min_day(d1), _min_day(pat)])
    e = _ent("L0315", idx, {"tf": 1, "acc": 60})
    assert e.as_tuples() == [(1, 69, -1)]                 # PE when the 60th minute inside completes
    assert e["xrow"][0] == -1 or e["xrow"][0] > 69


# ------------------------------------------------------------------------------------------------ L0279 Williams VIX Fix
def test_vix_fix_exhaustion_after_spike():
    a = (20000.0, 20000.0, 19800.0, 19800.0)
    b = (19800.0, 19805.0, 19700.0, 19720.0)
    c = (19885.0, 19950.0, 19880.0, 19950.0)
    bars = [FLAT] * 40 + [a, b, c] + [(19950.0, 19955.0, 19945.0, 19950.0)] * 32
    idx = _sess(_flat_days(5) + [_day(bars)])
    e = _ent("L0279", idx, {"tf": 5, "pd": 22})
    assert e.as_tuples() == [(5, 42 * 5 + 4, 1)]
    assert e["sl"][0] == 19700.0
    assert len(_ent("L0279", _sess(_flat_days(6)), {"tf": 5, "pd": 22})) == 0


# ------------------------------------------------------------------------------------------------ L0298 POC sweep reclaim
def test_poc_sweep_then_reclaim():
    x = (20000.0, 20012.0, 19988.0, 19990.0)
    y = (19990.0, 20021.0, 19989.0, 20020.0)
    still = (20000.0, 20000.0, 20000.0, 20000.0)       # no wick: the previous POC is never swept
    bars = [still] * 40 + [x, y] + [(20020.0, 20020.0, 20020.0, 20020.0)] * 33
    idx = _sess(_flat_days(1, still) + [_day(bars)])
    t = _ent("L0298", idx, {"tf": 5}).as_tuples()
    assert t[0] == (1, 41 * 5 + 4, 1)
    assert len(_ent("L0298", _sess(_flat_days(2, still)), {"tf": 5})) == 0
    # a sellside sweep (wick below, close back at the POC) then a close below it -> PE (SSR)
    x2 = (20000.0, 20001.0, 19985.0, 20000.0)
    y2 = (20000.0, 20000.0, 19979.0, 19980.0)
    bars = [still] * 40 + [x2, y2] + [(19980.0, 19980.0, 19980.0, 19980.0)] * 33
    t = _ent("L0298", _sess(_flat_days(1, still) + [_day(bars)]), {"tf": 5}).as_tuples()
    assert t[0] == (1, 41 * 5 + 4, -1)


# ------------------------------------------------------------------------------------------------ L0219 Momentum Thrust
def _thrust_days():
    warm = []
    px = 20000.0
    for d in range(3):
        bars = []
        for k in range(75):
            o = px
            c = px + (4.0 if k % 2 else -5.0)
            bars.append((o, max(o, c) + 3, min(o, c) - 3, c))
            px = c
        warm.append(_day(bars))
    bars = []
    for k in range(40):
        o = px
        c = px + (4.0 if k % 2 else -5.0)
        bars.append((o, max(o, c) + 3, min(o, c) - 3, c))
        px = c
    for k in range(10):                    # the quiet base: small bars drifting down
        o = px
        c = px - 1.0
        bars.append((o, o + 2, c - 2, c))
        px = c
    for k in range(3):                     # ignition
        o = px
        c = px + 15.0
        bars.append((o, c + 1, o - 1, c))
        px = c
    bars += [(px, px + 2, px - 2, px)] * (75 - len(bars))
    return _sess(warm + [_day(bars)])


def test_momentum_thrust_fires_after_a_quiet_base():
    idx = _thrust_days()
    e = _ent("L0219", idx, {"tf": 5, "base": 10})
    t = [x for x in e.as_tuples() if x[0] == 3]
    assert t and t[0][2] == 1 and 50 * 5 + 4 <= t[0][1] <= 52 * 5 + 4
    k = [j for j, x in enumerate(e.as_tuples()) if x[0] == 3][0]
    assert e["bl"][k] < e["bh"][k]                        # invalidation = the base's low


# ------------------------------------------------------------------------------------------------ equalities claimed
def test_l0294_equals_r220_s069_and_l0306_equals_s004():
    rng = np.random.default_rng(7)
    idx = _days(rng, nd=12)
    c = _ctx(idx)
    a = SG.STRATS["L0294"](c, {"tf": 5})
    b = S2.STRATS["S069"](c, {"vwap_src": "twap_index", "confirm_closes": 1})
    assert a.as_tuples() == b.as_tuples() and (a["xrow"] == b["xrow"]).all()
    a = SG.STRATS["L0306"](c, {"tf": 5, "ib_min": 60})
    b = S2.STRATS["S004"](c, {"or_min": 60, "ema_filter": False, "rsi_guard": False})
    assert a.as_tuples() == b.as_tuples() and (a["xrow"] == b["xrow"]).all()


# ------------------------------------------------------------------------------------------------ prefix look-ahead
def _prefix_ok(lid, p, idx, extras=None, atmvol=None):
    """Entries decided on day k are the same whether or not the days after k exist (and with the rest of day k removed
    after each entry's decision row, for the first entry of the day)."""
    full = _ent(lid, idx, p, extras=extras, atmvol=atmvol).as_tuples()
    nd = idx.shape[0]
    for k in range(1, nd):
        cut = idx[:k + 1].copy()
        ex = {a: b[:k + 1] for a, b in (extras or {}).items()}
        av = None if atmvol is None else atmvol[:k + 1]
        part = _ent(lid, cut, p, extras=ex or None, atmvol=av).as_tuples()
        assert part == [x for x in full if x[0] <= k], (lid, k)
        day = [x for x in full if x[0] == k]
        if day:
            r = day[0][1]
            z = cut.copy()
            z[k, :, r + 1:] = np.nan
            got = [x for x in _ent(lid, z, p, extras=ex or None, atmvol=av).as_tuples() if x[0] == k]
            assert got[:1] == day[:1], (lid, k)
    return True


def test_prefix_lookahead_low_entry_items():
    assert _prefix_ok("L0219", {"tf": 5, "base": 10}, _thrust_days())
    rng = np.random.default_rng(11)
    idx = _days(rng, nd=20, vol=0.0012)
    ex, av = _extras(rng, 20, idx)
    for lid, p in (("L0220", {"tf": 5, "st": 10}), ("L0305", {"tf": 5, "base": 50}), ("L0315", {"tf": 1, "acc": 60}),
                   ("L0281", {"tf": 5, "swing": 5}), ("L0279", {"tf": 5, "pd": 22}), ("L0280", {"tf": 5, "maxb": 10})):
        assert _prefix_ok(lid, p, idx, extras=ex, atmvol=av)


def test_entries_inside_window_on_real_shapes():
    rng = np.random.default_rng(3)
    idx = _days(rng, nd=8)
    ex, av = _extras(rng, 8, idx)
    for lid in [k for k in SG.STRATS if SG.STRATS[k].__module__ == "r229sig_c"]:
        e = _ent(lid, idx, {"tf": 5, **_defaults(lid)}, extras=ex, atmvol=av)
        assert ((e["t"] >= 0) & (e["t"] <= I.LAST)).all(), lid
        assert set(np.unique(e["side"]).tolist()) <= {-1, 1}


def _defaults(lid):
    import json
    rows = json.loads((HERE / "parts" / "catalog_c.json").read_text())
    return {r["id"]: r["params"] for r in rows if r["priced"]}[lid]
