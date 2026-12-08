import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r196combine as C  # noqa: E402


def test_lots_for():
    assert C.lots_for(200.0, 75, 40_000, 2) == 2          # 15,000 a lot -> 2 (capped)
    assert C.lots_for(400.0, 75, 40_000, 2) == 1          # 30,000 a lot -> 1
    assert C.lots_for(600.0, 75, 40_000, 2) == 0          # 45,000 > budget -> skipped
    assert C.lots_for(100.0, 75, 50_000, 5) == 5          # 7,500 a lot -> 6, capped at 5
    assert C.lots_for(float("nan"), 75, 40_000, 2) == 0
    assert C.lots_for(100.0, 0, 40_000, 2) == 0


def test_day_cap_first_trade_until_1330():
    d = pd.DataFrame(dict(day=[date(2026, 1, 1)] * 3 + [date(2026, 1, 2)], time=["13:45", "10:05", "11:00", "13:31"]))
    out = C.day_cap(d, "time")
    assert list(out.time) == ["10:05"]                      # 2 Jan's only trade is after 13:30


def test_stats():
    d = pd.Series([date(2026, 1, 1), date(2026, 1, 1), date(2026, 2, 3)])
    s = C.stats(pd.Series([100.0, -300.0, 50.0]), d)
    assert s["trades"] == 3 and s["net"] == -150 and s["max_dd"] == 200 and s["pf"] == 0.5
    assert s["worst_month"] == ["2026-01", -200]
    assert C.stats(pd.Series([], dtype=float), pd.Series([], dtype=object))["trades"] == 0
