"""Tests for R250: which inputs the phone leaves blank, the phone's walk, the pass bar, and the reference's history cut."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r250phone as PH  # noqa: E402
import r250ref as RF  # noqa: E402


def test_blank_inputs_are_the_chain_ones_and_their_signed_twins():
    cols = ["r5", "s_r5", "skew", "s_skew", "pcr_oi", "s_pcr_oi", "gex_net", "s_gex_net", "of_delta15", "s_of_delta15", "av_ratio", "vix", "vix_pct1y",
            "fut_net_fii", "s_fut_net_fii", "ma_hull14", "s_ma_hull14", "tl_sup_dist", "s_tl", "confluence", "dte"]
    miss = PH.missing_cols(cols)
    assert miss == ["skew", "s_skew", "pcr_oi", "s_pcr_oi", "gex_net", "s_gex_net", "of_delta15", "s_of_delta15", "av_ratio", "vix_pct1y"]
    keep = [c for c in cols if c not in miss]
    assert keep == ["r5", "s_r5", "vix", "fut_net_fii", "s_fut_net_fii", "ma_hull14", "s_ma_hull14", "tl_sup_dist", "s_tl", "confluence", "dte"]


def test_blank_only_touches_the_named_columns_and_not_the_original():
    te = pd.DataFrame(dict(a=[1.0, 2.0], skew=[3.0, 4.0], s_skew=[5.0, 6.0]))
    b = PH.blank(te, ["skew", "s_skew"])
    assert b.a.tolist() == [1.0, 2.0] and b["skew"].isna().all() and b["s_skew"].isna().all()
    assert te["skew"].tolist() == [3.0, 4.0]


class _Paths:
    """Every contract: flat at 100 from the entry, then the path given per (und, dm)."""
    def __init__(self, shapes):
        self.shapes = shapes

    def contract(self, und, day, dm, side):
        if (und, dm) not in self.shapes:
            return None, np.nan
        c = np.full((5, 375), 100.0)
        c[4] = 1000.0
        for m, (lo, hi) in self.shapes[(und, dm)].items():
            c[1, m], c[2, m] = hi, lo
        return c, 100.0


def _props(rows):
    return pd.DataFrame(rows, columns=["day", "dm", "und", "strat", "side", "score"])


def test_the_phone_walk_frees_an_index_at_the_trades_own_exit():
    day = 739_000                                    # a weekday ordinal far from any lot-size edge is not needed: lot() takes any date
    t = _props([
        (day, 19, "NIFTY", "BB", 1, 0.97),           # taken: fills at 20, hits +10% at minute 24 -> NIFTY free from 25
        (day, 19, "NIFTY", "DON20", 1, 0.99),        # Donchian: never
        (day, 24, "NIFTY", "RSI", 1, 0.99),          # exit row 24 >= dm 24: still busy
        (day, 29, "NIFTY", "EMA", 1, 0.96),          # free again: taken (R248's walk would still hold NIFTY to minute 50)
        (day, 29, "SENSEX", "EMA", 1, 0.90),         # under the threshold
        (day, 34, "SENSEX", "ST", -1, 0.98),         # no option path: skipped, does not count
        (day, 39, "BANKNIFTY", "PIVOT", 1, 0.95),    # the day's third
        (day, 44, "FINNIFTY", "BB", 1, 0.99),        # a fourth: no
    ])
    paths = _Paths({("NIFTY", 19): {24: (100.0, 111.0)}, ("NIFTY", 24): {}, ("NIFTY", 29): {}, ("SENSEX", 29): {}, ("BANKNIFTY", 39): {}, ("FINNIFTY", 44): {}})
    p = PH.walk_own(t, 0.95, paths, {})
    assert list(zip(p.dm, p.und, p.strat)) == [(19, "NIFTY", "BB"), (29, "NIFTY", "EMA"), (39, "BANKNIFTY", "PIVOT")]


def test_the_phone_walk_holds_an_index_for_the_whole_trade():
    day = 739_000
    t = _props([(day, 19, "NIFTY", "BB", 1, 0.97), (day, 34, "NIFTY", "EMA", 1, 0.99), (day, 49, "NIFTY", "RSI", 1, 0.99), (day, 54, "NIFTY", "ST", 1, 0.99)])
    p = PH.walk_own(t, 0.95, _Paths({("NIFTY", 19): {}, ("NIFTY", 34): {}, ("NIFTY", 49): {}, ("NIFTY", 54): {}}), {})
    assert list(p.dm) == [19, 54]                    # no target, no stop: out at minute 20 + 30 = 50; 49 is still busy, 54 is free


def _cell(net24=1.0, net25=1.0, net26=1.0, lo21=1.0, lo22=1.0, win=0.60, dd=20_000):
    return dict(walk_forward={"2024": {"net": net24}, "2025": {"net": net25}, "2026": {"net": net26}},
                leave_one_year_out={"2021": {"net": lo21}, "2022": {"net": lo22}}, y2024_26=dict(win=win, max_dd=dd))


def test_the_bar_is_r248s():
    assert PH.passes(_cell(), 0.01)
    assert not PH.passes(_cell(net24=-1.0), 0.01)
    assert not PH.passes(_cell(net26=0.0), 0.01)
    assert not PH.passes(_cell(lo21=-5.0), 0.01)
    assert not PH.passes(_cell(lo22=0.0), 0.01)
    assert not PH.passes(_cell(win=0.549), 0.01)
    assert PH.passes(_cell(win=0.55, dd=26_689), 0.0999)
    assert not PH.passes(_cell(dd=26_690), 0.01)
    assert not PH.passes(_cell(), 0.10)
    assert (PH.WIN_BAR, PH.DD_BAR) == (0.55, 26_689)


def test_the_reference_history_cut():
    g = {"days": np.arange(100, 130), **{c: np.arange(30 * 375, dtype=float).reshape(30, 375) for c in ("open", "high", "low", "close")}}
    m = RF.mini(g, 25, 20)
    assert list(m["days"]) == list(range(105, 126)) and m["close"].shape == (21, 375)
    assert RF.mini(g, 5, 20)["close"].shape == (6, 375)                      # fewer sessions exist: all of them
    assert RF.mini(g, 25, None)["close"].shape == (26, 375)                  # None: the whole history
    cut = RF.mini(g, 25, 20, upto=19)
    assert np.isnan(cut["close"][-1, 20:]).all() and np.isfinite(cut["close"][-1, :20]).all() and np.isfinite(cut["close"][:-1]).all()
    assert np.isfinite(g["close"]).all()                                     # the grid itself is untouched
    assert RF.K_PHONE == 20
