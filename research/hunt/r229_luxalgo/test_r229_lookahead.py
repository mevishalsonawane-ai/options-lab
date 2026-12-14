"""R229 look-ahead tests for EVERY registered strategy (PREREG.md item 7): on synthetic sessions, every index minute after
a random cut is replaced by noise; no entry decided at or before the cut may change (side, day and minute). A leaky
control (a rule that reads the next bar) must be caught, so the test can fail. Each testable catalogue row must have a
registered function and vice versa.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_lookahead.py -q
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
from test_r220 import _ctx, _days, _extras  # noqa: E402

STRATS = SG.load_all()
CAT = HERE / "catalog.json"


def _rows():
    if CAT.exists():
        return json.loads(CAT.read_text())["items"]
    out = []
    for f in sorted((HERE / "parts").glob("catalog_*.json")):       # before the merge: the slices' own rows
        out += json.loads(f.read_text())
    return out


def _testable():
    return {s["id"]: s for s in _rows() if s.get("testable") in ("yes", "proxy") and not s.get("merged_into")
            and s.get("priced", True)}


def _params(lid):
    s = _testable().get(lid)
    return [s["params"]] if s else []


def _entries(f, idx, p, extras=None, atmvol=None, und="NIFTY"):
    c = _ctx(idx, extras=extras, atmvol=atmvol, und=und)
    with np.errstate(all="ignore"):
        e = f(c, p)
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


def scramble_changes(f, p, seeds=(1, 2, 3), nd=14):
    """How many (seed, cut) checks saw an entry at or before the cut change when everything after it became noise."""
    bad = 0
    for sd in seeds:
        rng = np.random.default_rng(sd)
        idx = _days(rng, nd=nd)
        ex, av = _extras(rng, nd, idx)
        base = _entries(f, idx, p, ex, av)
        for _ in range(3):
            k = int(rng.integers(3, nd))
            r = int(rng.integers(30, 370))
            z = idx.copy()
            ez = {a: np.array(b, float) for a, b in ex.items()}
            avz = av.copy()
            noise = _days(np.random.default_rng(sd * 1000 + k + r), nd=nd, start=float(idx[k, 3, r]))
            z[k, :, r + 1:] = noise[k, :, r + 1:]
            z[k + 1:] = noise[k + 1:]
            for a, b in ez.items():
                if b.ndim == 2:
                    b[k, r + 1:] = b[k, r + 1:] * (1 + rng.normal(0, 0.05, b[k, r + 1:].shape))
                    b[k + 1:] = b[k + 1:] * (1 + rng.normal(0, 0.05, b[k + 1:].shape))
                else:
                    b[k + 1:] = b[k + 1:] * (1 + rng.normal(0, 0.05, b[k + 1:].shape))
            avz[k, r + 1:] = rng.integers(100, 5000, avz[k, r + 1:].shape)
            avz[k + 1:] = rng.integers(100, 5000, avz[k + 1:].shape)
            got = _entries(f, z, p, ez, avz)
            b0 = [x for x in base if (x[0], x[1]) <= (k, r)]
            g0 = [x for x in got if (x[0], x[1]) <= (k, r)]
            bad += b0 != g0
    return bad


def _leaky(ctx, p):
    """Control: buys when the NEXT 5-minute bar closes higher (reads the future)."""
    B = ctx.bars(5)
    nxt = np.roll(B.c, -1, axis=1)
    L = nxt > B.c
    S = nxt < B.c
    return I.from_bars(B, L, S, lo=SG.WIN[0], hi=SG.WIN[1])


def test_leaky_control_is_caught():
    assert scramble_changes(_leaky, {"tf": 5}) > 0


def test_registry_matches_catalogue():
    t = _testable()
    if not t:
        pytest.skip("catalog.json not merged yet")
    assert set(t) == set(STRATS), (sorted(set(t) - set(STRATS))[:20], sorted(set(STRATS) - set(t))[:20])


@pytest.mark.parametrize("lid", sorted(STRATS))
def test_no_lookahead(lid):
    ps = _params(lid) or [{"tf": 5}]
    for p in ps:
        assert scramble_changes(STRATS[lid], p) == 0, lid


@pytest.mark.parametrize("lid", sorted(STRATS))
def test_entries_well_formed(lid):
    """Entries are inside the decision window's rows, sides are +1 / -1, and exits come after the decision."""
    rng = np.random.default_rng(5)
    idx = _days(rng, nd=10)
    ex, av = _extras(rng, 10, idx)
    for p in (_params(lid) or [{"tf": 5}]):
        c = _ctx(idx, extras=ex, atmvol=av)
        with np.errstate(all="ignore"):
            e = STRATS[lid](c, p)
        assert set(np.unique(e["side"]).tolist()) <= {-1, 1}
        assert ((e["t"] >= 0) & (e["t"] <= I.LAST)).all(), lid
        x = e["xrow"]
        assert ((x < 0) | (x > e["t"])).all(), lid
