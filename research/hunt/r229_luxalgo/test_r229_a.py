"""R229 slice a signal tests (PREREG.md): hand-made index sessions where a rule must fire (and must not), plus the
slice's catalogue / registry consistency. Index minutes only; no option price anywhere.

    python3 -m pytest research/hunt/r229_luxalgo/test_r229_a.py -q
"""
from __future__ import annotations

import inspect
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
import r229sig_a as M  # noqa: E402,F401
from test_r220 import _ctx, _days  # noqa: E402

CAT = HERE / "parts" / "catalog_a.json"
N = I.N


def _idx(closes, wick=0.01):
    """Index minutes (nd, 4, 375) from minute closes (nd, 375): open = the previous close, high / low = the larger /
    smaller of open and close +/- wick."""
    closes = np.asarray(closes, float)
    flat = closes.reshape(-1)
    o = np.r_[flat[0], flat[:-1]].reshape(closes.shape)
    h = np.maximum(o, closes) + wick
    lo = np.minimum(o, closes) - wick
    return np.stack([o, h, lo, closes], 1)


def _bars_to_minutes(bar_closes, tf=5):
    """Minute closes holding each tf bar's close for all its minutes (nd, nb) -> (nd, 375)."""
    b = np.asarray(bar_closes, float)
    return np.repeat(b, tf, axis=1)[:, :N]


def _ent(e):
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


def _run(lid, idx, **over):
    rows = {r["id"]: r for r in json.loads(CAT.read_text())}
    p = dict(rows[lid]["params"])
    p.update(over)
    with np.errstate(all="ignore"):
        return SG.STRATS[lid](_ctx(idx), p)


# ------------------------------------------------------------------------------------------------ hand-made signals
def test_l0021_close_above_previous_hour_high():
    c = np.full((2, N), 100.0)
    c[1, 75:80] = np.linspace(100.2, 101.0, 5)        # the 10:30-10:34 bar closes at 101, above the 09:15-10:14 high
    c[1, 80:] = 101.0
    e = _run("L0021", _idx(c))
    ent = _ent(e)
    assert ent[0] == (1, 79, 1)
    assert all(s == 1 for _, _, s in ent)
    assert all((d, t) >= (1, 79) for d, t, _ in ent)    # nothing fires on the flat stretch before


def test_l0016_gann_hilo_flips_up_on_a_close_above_the_high_average():
    c = np.r_[np.linspace(110, 100, 2 * N), np.full(N, 100.0)].reshape(3, N)
    c[2, 100:105] = np.linspace(101, 103, 5)
    c[2, 105:] = 103.0
    ent = _ent(_run("L0016", _idx(c)))
    day2 = [x for x in ent if x[0] == 2]
    assert day2[0] == (2, 104, 1)
    assert not any(x[2] == 1 and x[0] == 1 for x in ent)   # a steady fall never turns it up


def test_l0006_momentum_phase_then_price_flip():
    bars = np.full((2, 75), 100.0)
    bars[1, 10:22] = 100 - 0.5 * np.arange(1, 13)          # 12 falling closes: the 9-count completes
    bars[1, 22:] = 97.0                                     # the flip: above the close 4 bars back
    ent = _ent(_run("L0006", _idx(_bars_to_minutes(bars), wick=0.0)))
    assert (1, 22 * 5 + 4, 1) in ent
    assert [x for x in ent if x[2] == 1][0] == (1, 114, 1)
    # a run of only 5 falling closes completes nothing: no long
    b2 = np.full((2, 75), 100.0)
    b2[1, 10:15] = 100 - 0.5 * np.arange(1, 6)
    b2[1, 15:] = 99.0
    assert not [x for x in _ent(_run("L0006", _idx(_bars_to_minutes(b2), wick=0.0))) if x[2] == 1]


def test_l0080_break_of_a_ranging_candle_high():
    ramp = np.linspace(95, 99.9, N + 40)
    c = np.empty((2, N))
    c[0] = ramp[:N]
    c[1, :40] = ramp[N:]
    c[1, 40:45] = [100.0, 100.5, 99.8, 100.4, 100.0]          # bar 8: ranging (r2 < 0.5), high ~100.5
    c[1, 45:50] = np.linspace(99.9, 100.3, 5)                # bar 9: trending, closes under that high
    c[1, 50:55] = np.linspace(100.45, 101.0, 5)              # bar 10: closes above it -> CE
    c[1, 55:] = 101.0
    ent = _ent(_run("L0080", _idx(c)))
    assert ent[0] == (1, 54, 1)
    assert not [x for x in ent if x[2] == -1 and x[1] <= 54]


def test_l0001_tap_of_a_no_wick_level_in_an_uptrend():
    c = np.linspace(100, 100 + 0.05 * 2 * N, 2 * N).reshape(2, N)
    idx = _idx(c, wick=0.0)                                  # every 5-minute bar opens at its low: no lower wick
    k = 30                                                    # day 1, bar 30 (rows 150-154): one minute dips to bar 27's low
    lvl = idx[1, 2, 27 * 5:27 * 5 + 5].min()
    idx[1, 2, k * 5 + 2] = lvl - 0.01
    e = _run("L0001", idx)
    ent = _ent(e)
    assert (1, k * 5 + 4, 1) in ent
    assert all(s == 1 for _, _, s in ent)
    j = ent.index((1, k * 5 + 4, 1))
    assert e["xrow"][j] > k * 5 + 4                           # the ATR target is reached later in the rise


def test_l0050_and_l0072_are_one_sided():
    c = np.r_[np.linspace(120, 100, 3 * N), np.linspace(100, 120, 3 * N)].reshape(6, N)
    g = _run("L0050", _idx(c), fast=5, slow=20)
    c2 = np.r_[np.linspace(100, 120, 3 * N), np.linspace(120, 100, 3 * N)].reshape(6, N)
    d = _run("L0072", _idx(c2), fast=5, slow=20)
    assert len(g) >= 1 and set(g["side"].tolist()) == {1}
    assert len(d) >= 1 and set(d["side"].tolist()) == {-1}


def test_l0026_matches_r220_s031_inside_the_window():
    rng = np.random.default_rng(7)
    idx = _days(rng, nd=8)
    e = _run("L0026", idx)
    import r220sig as S2
    ref = S2.STRATS["S031"](_ctx(idx), {"atr_len": 10, "mult": 3.0, "tf": 5, "wait_bars": 1})
    keep = ref["t"] >= SG.WIN[0]
    assert _ent(e) == sorted(zip(ref["i"][keep].tolist(), ref["t"][keep].tolist(), ref["side"][keep].tolist()))
    assert (e["t"] >= SG.WIN[0]).all()


def test_c0538_range_filter_turns_long_in_a_rally():
    c = np.r_[np.linspace(110, 100, 3 * N), np.linspace(100, 115, 3 * N)].reshape(6, N)
    ent = _ent(_run("C0538", _idx(c), per=10))
    longs = [x for x in ent if x[2] == 1]
    assert longs and longs[0][0] >= 3                        # the first long comes in the rally, not the fall


def test_l0099_starts_after_leading_gaps():
    """A leading run of missing minutes must not freeze the SAR (it did with R220's raw psar call on SENSEX)."""
    rng = np.random.default_rng(3)
    idx = _days(rng, nd=6)
    idx[0, :, :200] = np.nan
    assert len(_run("L0099", idx)) > 0


# ------------------------------------------------------------------------------------------------ catalogue consistency
def test_catalogue_matches_registry():
    rows = json.loads(CAT.read_text())
    priced = {r["id"] for r in rows if r["priced"]}
    mine = {k for k, f in SG.STRATS.items() if f.__module__ == "r229sig_a"}
    assert priced == mine
    assert len(priced) <= 41
    for r in rows:
        if r["priced"]:
            assert r["testable"] in ("yes", "proxy") and not r["merged_into"]
            assert r["rule_as_coded"] == " ".join(inspect.getdoc(SG.STRATS[r["id"]]).split())
            assert set(r["grid"]["tf"]) == {3, 5, 15} and len(r["grid"]) <= 2
            for k, v in r["grid"].items():
                assert r["params"][k] in v
            assert r["index_entries"]["NIFTY"] > 0 and r["index_entries"]["SENSEX"] > 0
        if r["merged_into"]:
            assert not r["priced"]


@pytest.mark.parametrize("tf", [3, 15])
def test_every_item_runs_on_other_bar_sizes(tf):
    rng = np.random.default_rng(11)
    idx = _days(rng, nd=6)
    for k, f in SG.STRATS.items():
        if f.__module__ != "r229sig_a":
            continue
        e = _run(k, idx, tf=tf)
        assert set(np.unique(e["side"]).tolist()) <= {-1, 1}
        assert ((e["t"] >= SG.WIN[0]) & (e["t"] <= SG.WIN[1])).all(), k
