"""Guards for R213 Y's pure pieces (the phone's IV and time to expiry, the RV / IV ratio). No data is read.

    python3 -m pytest -q Y/test_r213y.py
"""
import math
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r213y as Y  # noqa: E402


def test_iv_round_trip():
    for s in (0.08, 0.15, 0.4, 1.2):
        for k in (95.0, 100.0, 105.0):
            for call in (True, False):
                px = Y.b76(100.0, k, 0.05, s, call)
                assert abs(Y.iv_pct(px, 100.0, k, 0.05, call) - s * 100.0) < 1e-6


def test_iv_missing_cases():
    assert math.isnan(Y.iv_pct(0.0, 100.0, 100.0, 0.05, True))
    assert math.isnan(Y.iv_pct(5.0, 100.0, 90.0, 0.05, True))        # under intrinsic
    assert math.isnan(Y.iv_pct(5.0, 100.0, 100.0, 0.0, True))        # no time
    assert math.isnan(Y.iv_pct(float("nan"), 100.0, 100.0, 0.05, True))


def test_years_to_expiry_close():
    # the close of 15:29 on the expiry day is 15:30: no time left
    assert abs(Y.years_to(date(2026, 1, 27), 374, date(2026, 1, 27))) < 1e-12
    assert abs(Y.years_to(date(2026, 1, 26), 374, date(2026, 1, 27)) - 1.0 / 365.0) < 1e-12


def test_vol_ratio():
    assert Y.vol_ratio(10.0, 0.5) == 10.0
    assert math.isnan(Y.vol_ratio(10.0, 0.0))
    assert math.isnan(Y.vol_ratio(-1.0, 10.0))
    assert Y.vol_ratio(20.0, 40.0) == 0.5
