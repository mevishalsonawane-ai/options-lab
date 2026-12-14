"""R230 tests: the decayed item feature reads only entries at or before its decision row (hand-made entries and a
scramble on synthetic sessions over every R229 item), the labels look exactly h minutes ahead and stop at 15:14, the
training cut leaves a 5-trading-day embargo before each test year, the entry rule trades only |edge| >= the training
threshold with a time exit at h, and the grid is 216 variants.

    python3 -m pytest research/hunt/r230_lux_nn/test_r230.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (str(HERE), str(HUNT / "r229_luxalgo"), str(HUNT / "r220_online_backtest"), str(HUNT / "r218_small_account"),
          str(HUNT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r229sig as SG  # noqa: E402
import r230feat as F  # noqa: E402
import r230study as S  # noqa: E402
from test_r220 import _ctx, _days, _extras  # noqa: E402

SG.load_all()


def _ev(i, t, s):
    return I.Ev(np.array(i), np.array(t), np.array(s))


def test_decay_feature_hand_made():
    e = _ev([0, 0, 1], [20, 100, 300], [1, -1, 1])
    f = F.decay_feature(e, 3, dec_rows=np.array([14, 19, 24, 99, 100, 314]))
    assert f[0, 0] == 0                                    # nothing yet at row 14
    assert f[0, 1] == 0                                    # the entry at 20 is after 19
    assert np.isclose(f[0, 2], np.exp(-4 / 15))           # row 24: 4 minutes after +1 at 20
    assert np.isclose(f[0, 3], np.exp(-79 / 15))
    assert np.isclose(f[0, 4], -1.0)                       # the -1 at 100 replaces it, age 0
    assert np.isclose(f[0, 5], -np.exp(-214 / 15))
    assert (f[1, :5] == 0).all() and np.isclose(f[1, 5], np.exp(-14 / 15))   # day 1's entry at 300: seen at 314 only
    assert (f[2] == 0).all()                               # no entry on day 2: never carried from day 1


def test_decay_feature_day_1_carry():
    e = _ev([1], [300], [-1])
    f = F.decay_feature(e, 3, dec_rows=np.array([299, 300, 314]))
    assert f[1, 0] == 0 and f[1, 1] == -1 and np.isclose(f[1, 2], -np.exp(-14 / 15)) and (f[2] == 0).all()


def test_labels_horizon_and_cap():
    C = np.tile(np.arange(375, dtype=float) + 1000.0, (2, 1))
    C[1, 200:] = np.nan                                     # a gap: the last close at or before the horizon is used
    y, r = F.labels(C, 30, 0.001, dec_rows=np.array([14, 190, 340]))
    assert np.isclose(r[0, 0], (1000 + 44) / (1000 + 14) - 1)
    assert np.isclose(r[0, 2], (1000 + 359) / (1000 + 340) - 1)          # capped at 359
    assert np.isclose(r[1, 1], (1000 + 199) / (1000 + 190) - 1)
    assert y[0, 0] == 1


def test_train_cut_embargo():
    days = np.array([date(2021, 12, d).toordinal() for d in range(1, 32) if date(2021, 12, d).weekday() < 5] +
                    [date(2022, 1, 3).toordinal()])
    D = {u: dict(days=days) for u in S.UNDS}
    cut = S.train_cut(D, 2022)
    before = [d for d in days if d < date(2022, 1, 1).toordinal()]
    assert cut == before[-6] and sum(d > cut for d in before) == 5


def test_entries_threshold_and_time_exit(monkeypatch):
    rng = np.random.default_rng(3)
    idx = _days(rng, nd=4)
    cx = _ctx(idx)
    monkeypatch.setattr(S.ST, "ctx", lambda u: cx)
    nd, nr = 4, len(F.DEC_ROWS)
    D = {u: dict(X=np.zeros((nd, nr, 2)), year=np.array([2022, 2022, 2023, 2023])) for u in S.UNDS}
    edge = np.zeros(nd * nr, np.float32)
    edge[3] = 0.6                                           # day 0, 4th decision row: above 0.5
    edge[nr + 5] = -0.55                                    # day 1: below -0.5 -> PE
    edge[2 * nr + 7] = 0.45                                 # day 2: under 2023's threshold 0.5
    blob = {f"edge_{u}": edge for u in S.UNDS}
    for Y in S.TEST_YEARS:
        blob[f"thr_{Y}_95"] = np.float32(0.5)
    ev = S.entries(D, F.DEC_ROWS, blob, 0.95, 30)["NIFTY"]
    assert ev.as_tuples() == [(0, int(F.DEC_ROWS[3]), 1), (1, int(F.DEC_ROWS[5]), -1)]
    assert (ev["xrow"] == ev["t"] + 1 + 30).all()


def test_grid_is_216():
    S.SETS.clear()
    V = S.variants()
    assert len(V) == 216 and len({v["id"] for v in V}) == 216


@pytest.mark.parametrize("seed", [1, 2])
def test_feature_scramble_every_item(seed):
    """Every R229 item's decayed feature at rows at or before a cut is unchanged when everything after it is noise."""
    ids, params = F.items(), F.item_params()
    rng = np.random.default_rng(seed)
    nd = 12
    idx = _days(rng, nd=nd)
    ex, av = _extras(rng, nd, idx)
    k, r = 7, 150
    z = idx.copy()
    noise = _days(np.random.default_rng(99 + seed), nd=nd, start=float(idx[k, 3, r]))
    z[k, :, r + 1:] = noise[k, :, r + 1:]
    z[k + 1:] = noise[k + 1:]
    A = F.build_index(_ctx(idx, extras=ex, atmvol=av), ids, params)
    B = F.build_index(_ctx(z, extras=ex, atmvol=av), ids, params)
    keep = np.zeros(A.shape[:2], bool)
    keep[:k] = True
    keep[k, F.DEC_ROWS <= r] = True
    bad = [ids[q] for q in np.flatnonzero(np.abs(A[keep] - B[keep]).max(0) > 1e-6)]
    assert not bad, bad
