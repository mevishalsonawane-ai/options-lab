"""R228 footprint tests: trades from cumulative volume, the tick and quote rules, the footprint grid, POC, diagonal and stacked
imbalances, and agreement. Synthetic packets, no data needed.

    python -m pytest research/hunt/r228_footprint -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import footprint as F  # noqa: E402


def packets():
    t = pd.date_range("2026-11-16 09:30", periods=6, freq="20s", tz="Asia/Kolkata")
    return pd.DataFrame(dict(recv=t, ltp=[100.0, 101.0, 101.0, 100.0, 100.5, 102.0],
                             volume=[1000, 1065, 1065, 1195, 1260, 1390],
                             bid_px1=[99.5, 100.5, 100.5, 99.5, 100.0, 101.5],
                             ask_px1=[101.0, 101.5, 101.5, 100.5, 101.0, 102.5]))


def test_trades_use_volume_steps_and_the_previous_quote():
    tr = F.trades_from_feed(packets())
    assert tr.qty.tolist() == [65, 130, 65, 130]                 # the unchanged-volume packet is no trade
    assert tr.price.tolist() == [101.0, 100.0, 100.5, 102.0]
    assert tr.ask.tolist()[0] == 101.0 and tr.bid.tolist()[1] == 100.5   # quotes from the packet before
    assert str(tr.ts.dt.tz) == "Asia/Kolkata" and tr.ts.iloc[0].hour == 9      # IST kept, not shifted to UTC


def test_tick_and_quote_rules():
    p = np.array([100.0, 101.0, 101.0, 100.5, 100.5])
    assert F.tick_rule(p).tolist() == [0, 1, 1, -1, -1]
    q = F.quote_rule(p, np.array([99.5, 100.0, 100.0, 100.5, np.nan]), np.array([100.5, 101.0, 101.5, 101.5, np.nan]))
    assert q.tolist() == [0, 1, 1, -1, -1]                      # at the ask buy; inside the spread -> tick; at the bid sell
    q2 = F.quote_rule(np.array([100.0, 99.0]), np.array([98.0, 98.0]), np.array([99.0, 99.0]))
    assert q2.tolist() == [1, 1]                                 # a down-tick that lifts the ask is a BUY by quotes


def test_footprint_grid_poc_and_delta():
    tr = pd.DataFrame(dict(ts=pd.to_datetime(["2026-11-16 09:30:10", "2026-11-16 09:31:00", "2026-11-16 09:33:00",
                                              "2026-11-16 09:36:00"]).tz_localize("Asia/Kolkata"),
                           price=[25001.0, 25003.0, 25007.0, 25012.0], qty=[65.0, 130.0, 65.0, 65.0]))
    fp = F.footprint(tr, np.array([1, -1, 1, 1]), "5min", 5.0)
    first = fp[fp.bar == fp.bar.min()].set_index("px")
    assert first.loc[25000.0, "buy"] == 65 and first.loc[25000.0, "sell"] == 130 and first.loc[25005.0, "buy"] == 65
    s = F.bar_summary(fp)
    assert s.poc.tolist()[0] == 25000.0 and s.delta.tolist() == [0.0, 65.0] and s.cum_delta.tolist() == [0.0, 65.0]


def test_diagonal_and_stacked_imbalances():
    x = pd.DataFrame(dict(px=[100.0, 105, 110, 115], buy=[10.0, 90, 120, 150], sell=[20.0, 25, 10, 5]))
    buys, sells = F.diagonal_imbalances(x, 5.0, 3.0)
    assert buys == [105.0, 110.0, 115.0]                         # 90 >= 3x20, 120 >= 3x25, 150 >= 3x10; 100 has nothing below
    assert sells == [] and F.stacked(buys, 5.0, 3) == [(105.0, 115.0)]
    assert F.stacked([100.0, 110.0, 115.0], 5.0, 3) == []


def test_agreement_weights():
    a, b = np.array([1, 1, -1, 0]), np.array([1, -1, -1, 1])
    assert abs(F.agreement(a, b) - 2 / 3) < 1e-12
    assert abs(F.agreement(a, b, [1, 3, 1, 9]) - 0.4) < 1e-12
