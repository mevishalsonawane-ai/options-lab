"""R201 tests: hand-worked prices of each structure, charges, margins, the square-off, the account walk and the read guard.

    python3 -m pytest research/hunt/r201_writing/test_r201.py -q
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r201price as RP  # noqa: E402
import r201study as ST  # noqa: E402

from obuy.costs import Costs  # noqa: E402  (r201price put research/ on the path)

QTY = 50.0
DAY = date(2025, 6, 2)          # NSE, STT 0.1%, exchange 0.03503% + IPFT
BIGV = 50.0 * QTY               # 50 lots a minute: 1 tick of half-spread


def leg(o_val, c_val=None, v=BIGV):
    """(5, 375) flat minutes: open o_val, close c_val (default the open), high / low the same, volume v."""
    c_val = o_val if c_val is None else c_val
    P = np.full((5, RP.N), np.nan)
    P[0], P[1], P[2], P[3], P[4] = o_val, max(o_val, c_val), min(o_val, c_val), c_val, v
    return P


def ch(buy, px):
    return float(Costs("dated").charge(buy, np.array([px]), np.array([QTY]),
                                       np.array([(DAY - date(1970, 1, 1)).days]), False)[0])


# ------------------------------------------------------------------------------------------------ hand-worked prices
def test_long_call_e30():
    P = leg(100.0)
    t = 10
    P[0, t + 1 + 30] = 120.0                     # the E30 exit open (row 41)
    o = RP.price([(P, 1)], t, 360, "long", QTY, DAY, False, 1.0, struct="S0", spot=20000.0, exits={"E30": 30})["E30"]
    assert o["entry"] == [pytest.approx(100.10)]           # 100 x 1.0005 = 100.05, + 1 tick
    assert o["exit"] == [pytest.approx(119.89)]            # 120 x 0.9995 = 119.94, - 1 tick
    assert o["exit_row"] == 41 and o["reason"] == "time"
    assert o["gross"] == pytest.approx((119.89 - 100.10) * QTY)          # Rs 989.50
    assert o["charges"] == pytest.approx(ch(True, 100.10) + ch(False, 119.89))
    assert o["net"] == pytest.approx(o["gross"] - o["charges"])
    assert o["margin"] == pytest.approx(100.10 * QTY)


def test_long_stop_on_close_fills_next_open():
    P = leg(100.0)
    t = 10
    P[3, 20] = 69.0                               # close <= 70% of 100.10 = 70.07 at row 20
    P[0, 21] = 65.0                               # next open
    o = RP.price([(P, 1)], t, 360, "long", QTY, DAY, False, 1.0, struct="S0", exits={"EOD": None})["EOD"]
    assert o["reason"] == "stop" and o["exit_row"] == 21
    assert o["exit"] == [pytest.approx(round(65.0 * 0.999, 2) - 2 * 0.05)]          # stop rule: 10 bps, 2 ticks
    assert o["beyond"] and not o["gap"]           # loss 35.10 < 1.5 x 30.03


def test_short_put_stop_through_gap():
    P = leg(100.0)
    t = 10
    e = t + 1
    P[3, e + 5] = 160.0                            # close above 1.5 x 99.90 = 149.85
    P[0, e + 6] = 200.0                            # gaps up at the next open
    o = RP.price([(P, -1)], t, 360, "short", QTY, DAY, False, 1.0, struct="S1", spot=20000.0,
                 exits={"EOD": None})["EOD"]
    assert o["entry"] == [pytest.approx(99.90)]   # 100 x 0.9995 = 99.95, - 1 tick
    assert o["reason"] == "stop" and o["exit_row"] == e + 6
    assert o["exit"] == [pytest.approx(200.30)]   # 200 x 1.001 = 200.20, + 2 ticks
    assert o["gross"] == pytest.approx((99.90 - 200.30) * QTY)          # -Rs 5,020
    assert o["beyond"] and o["gap"]               # bought back at 2x the credit: loss 100.10 > 1.5 x 49.95
    assert o["charges"] == pytest.approx(ch(False, 99.90) + ch(True, 200.30))
    assert o["margin"] == pytest.approx(0.12 * 20000.0 * QTY)


def test_credit_spread_at_max_loss():
    short, wing = leg(50.0), leg(20.0)
    t = 10
    e = t + 1
    short[3, e + 3], wing[3, e + 3] = 300.0, 200.0           # spread = width: loss = max loss >= 50% of it
    short[0, e + 4], wing[0, e + 4] = 400.0, 300.0           # next open, still at the full width
    o = RP.price([(short, -1), (wing, 1)], t, 360, "credit", QTY, DAY, False, 1.0, struct="S2", width=100.0,
                 spot=20000.0, exits={"EOD": None})["EOD"]
    credit = 49.93 - 20.06                                     # 50 x 0.9995 = 49.975 -> 49.98 - 1 tick; 20.01 + 1 tick
    assert o["entry"] == [pytest.approx(49.93), pytest.approx(20.06)]
    assert o["reason"] == "stop" and o["exit_row"] == e + 4
    assert o["exit"] == [pytest.approx(400.50), pytest.approx(299.60)]
    gross_u = -(400.50 - 49.93) + (299.60 - 20.06)             # -71.03 = -(width - credit) - 0.90 slippage
    assert gross_u == pytest.approx(-(100.0 - credit) - 0.90)
    assert o["gross"] == pytest.approx(gross_u * QTY)
    assert o["gap"]
    assert o["margin"] == pytest.approx(100.0 * QTY - credit * QTY + 0.005 * 20000.0 * QTY)


def test_debit_spread_at_max_gain():
    lng, sht = leg(40.0), leg(20.0)
    t = 10
    lng[0, 360], sht[0, 360] = 600.0, 500.0                    # deep in the money at the square-off: worth the width
    o = RP.price([(lng, 1), (sht, -1)], t, 360, "long", QTY, DAY, False, 1.0, struct="S3", width=100.0,
                 exits={"EOD": None})["EOD"]
    debit = 40.07 - 19.94
    assert o["entry"] == [pytest.approx(40.07), pytest.approx(19.94)]
    assert o["reason"] == "eod" and o["exit_row"] == 360
    assert o["exit"] == [pytest.approx(599.65), pytest.approx(500.30)]
    gross_u = (599.65 - 40.07) - (500.30 - 19.94)
    assert gross_u == pytest.approx(100.0 - debit - 0.65)       # max gain less the exit slippage
    assert o["gross"] == pytest.approx(gross_u * QTY)
    assert o["margin"] == pytest.approx(debit * QTY)


def test_path_is_signed_closes():
    a, b = leg(40.0, 41.0), leg(20.0, 19.0)
    o = RP.price([(a, 1), (b, -1)], 10, 360, "long", QTY, DAY, False, 2.0, struct="S3", width=100.0, path=True)
    assert len(o["path"]) == 360 - 11 and np.allclose(o["path"], 22.0)


def test_missing_print_fallback_and_unpriceable():
    P = leg(100.0)
    t = 10
    P[0, 11] = np.nan                              # no open at entry: the last close within 3 minutes (row 10)
    P[3, 10] = 101.0
    o = RP.price([(P, 1)], t, 360, "long", QTY, DAY, False, 1.0, exits={"E30": 30})
    assert o["E30"]["entry"] == [pytest.approx(round(101.0 * 1.0005, 2) + 0.05)]
    Q = leg(100.0)
    Q[:4, 7:12] = np.nan                           # nothing from row 7: no print within 3 minutes of the entry
    assert RP.price([(Q, 1)], t, 360, "long", QTY, DAY, False, 1.0) is None
    R = leg(100.0)
    R[:4, 36:42] = np.nan                          # the E30 exit (row 41) has no print within 3 minutes
    assert RP.price([(R, 1)], t, 360, "long", QTY, DAY, False, 1.0, exits={"E30": 30}) is None


# ------------------------------------------------------------------------------------------------ charges, margin, square-off
def test_sell_side_charges_include_stt_on_a_short_entry():
    for d, bse in ((date(2022, 3, 1), False), (date(2023, 6, 1), False), (date(2025, 1, 6), False),
                   (date(2026, 5, 4), False), (date(2023, 6, 1), True), (date(2025, 1, 6), True)):
        for px in (3.25, 99.90, 412.4):
            for buy in (True, False):
                ref = float(Costs("dated").charge(buy, np.array([px]), np.array([QTY]),
                                                  np.array([(d - date(1970, 1, 1)).days]), bse)[0])
                assert RP.charge1(buy, px, QTY, d, bse) == pytest.approx(ref, abs=1e-9)
    v = 99.90 * QTY
    sell, buy = RP.charge1(False, 99.90, QTY, DAY, False), RP.charge1(True, 99.90, QTY, DAY, False)
    assert sell - buy == pytest.approx(v * 0.001 - v * 0.00003, abs=0.011)     # STT on the sell, stamp on the buy
    assert RP.charge1(False, 0.0, QTY, DAY, False) == 0.0


def test_margin_formulas():
    sp = 24000.0
    assert RP.margin("S1", QTY, sp, date(2024, 11, 19), True) == pytest.approx(0.12 * sp * QTY)
    assert RP.margin("S1", QTY, sp, date(2024, 11, 20), True) == pytest.approx(0.14 * sp * QTY)
    assert RP.margin("S1", QTY, sp, date(2025, 3, 4), False) == pytest.approx(0.12 * sp * QTY)
    assert RP.margin("S2", QTY, sp, DAY, False, credit=30.0, width=100.0) == pytest.approx(
        100 * QTY - 30 * QTY + 0.005 * sp * QTY)
    assert RP.margin("S0", QTY, sp, DAY, False, debit=120.5) == pytest.approx(120.5 * QTY)
    assert RP.margin("S3", QTY, sp, DAY, False, debit=20.13) == pytest.approx(20.13 * QTY)


def test_expiry_day_square_off_at_1505():
    assert RP.sq_row(True) == 350 and RP.sq_row(False) == 360
    P = leg(100.0)
    o = RP.price([(P, 1)], 300, RP.sq_row(True), "long", QTY, DAY, False, 2.0)
    assert o["EOD"]["exit_row"] == 350 and o["EOD"]["reason"] == "eod"
    assert o["E60"]["exit_row"] == 350 and o["E60"]["reason"] == "sq"      # 301 + 60 > 350: capped
    assert o["E30"]["exit_row"] == 331 and o["E30"]["reason"] == "time"
    assert RP.price([(P, 1)], 349, 350, "long", QTY, DAY, False, 2.0) is None   # no minute left to enter


def test_further_strike_uses_the_listing():
    ks = np.array([900.0, 950.0, 1000.0, 1050.0, 1100.0])
    assert ST.further(ks, 1000.0, "C") == 1100.0 and ST.further(ks, 1000.0, "P") == 900.0
    assert ST.further(ks, 1050.0, "C") is None
    assert ST.further(np.array([975.0, 1000.0, 1025.0, 1050.0, 1100.0]), 1000.0, "C") == 1050.0


# ------------------------------------------------------------------------------------------------ account walk
def test_account_walk_skips_overlapping_signals():
    d1, d2 = date(2023, 1, 2), date(2023, 1, 3)
    rows = [  # (day, e, und, book, exit_row)
        (d1, 20, "NIFTY", "NIFTY", 50),
        (d1, 20, "SENSEX", "SENSEX", 30),       # same minute, later in index order: skipped
        (d1, 30, "NIFTY", "NIFTY", 60),         # while holding: skipped
        (d1, 50, "FINNIFTY", "FINNIFTY", 80),   # at the exit row: still holding, skipped
        (d1, 51, "FINNIFTY", "FINNIFTY", 80),   # after it: taken
        (d1, 316, "NIFTY", "NIFTY", 330),       # after 14:30: skipped
        (d2, 10, "NIFTY", "NIFTY", 40),         # next day: taken
    ]
    c = pd.DataFrame([dict(day=a, e=b, und=u, book=k, exit_row=x, net2=0.0) for a, b, u, k, x in rows])
    w = ST.walk(c)
    assert list(zip(w.day, w.e, w.und)) == [(d1, 20, "NIFTY"), (d1, 51, "FINNIFTY"), (d2, 10, "NIFTY")]


def test_stats_drawdown_and_margin_shares():
    d = [date(2023, 1, 2), date(2023, 1, 2), date(2023, 1, 3), date(2023, 2, 1)]
    tr = pd.DataFrame(dict(day=d, net2=[100.0, -300.0, -200.0, 500.0], net1=[0.0] * 4, gross2=[0.0] * 4,
                           charges2=[0.0] * 4, margin=[1000.0, 2000.0, 1000.0, 1000.0],
                           reason=["time", "stop", "stop", "eod"], beyond=[False, True, True, False],
                           gap=[False, True, False, False]))
    s = ST.stats(tr)
    assert s["net"] == 100 and s["max_dd"] == 400 and s["max_dd_pct"] == 20.0
    assert s["peak_margin"] == 2000 and s["avg_margin"] == 1250 and s["net_over_peak"] == 0.05
    assert s["largest_loss"] == -300 and s["largest_loss_pct"] == -15.0
    assert s["worst_day"][1] == -200 and s["gap_day_share"] == round(1 / 3, 4)


# ------------------------------------------------------------------------------------------------ read guard
@pytest.mark.parametrize("seed", range(6))
def test_guard_reads_only_from_entry_to_exit(seed):
    rng = np.random.default_rng(seed)
    t = int(rng.integers(20, 200))

    def walkp(p0):
        x = p0 * np.exp(np.cumsum(rng.normal(0, 0.03, RP.N)))
        P = np.vstack([x, x * 1.01, x * 0.99, x * 1.002, rng.integers(0, 5000, RP.N).astype(float)])
        P[:, rng.random(RP.N) < 0.05] = np.nan
        return P

    legs = [(walkp(100.0), 1), (walkp(60.0), -1)]
    kind = "long"
    for name, hold in RP.EXITS.items():
        base = RP.price(legs, t, 360, kind, QTY, DAY, False, 2.0, struct="S3", width=100.0, exits={name: hold})
        if base is None:
            continue
        r = base[name]["exit_row"]
        bad = []
        for P, s in legs:
            Q = P.copy()
            Q[:, :t - 4] = 9999.0                 # before the entry's volume window
            Q[:4, r + 1:] = 0.01                  # after the exit row
            Q[4, r:] = 1e9
            Q[1:4, r] = 0.01                      # the exit row's high / low / close
            bad.append((Q, s))
        got = RP.price(bad, t, 360, kind, QTY, DAY, False, 2.0, struct="S3", width=100.0, exits={name: hold})
        assert got is not None and got[name]["net"] == pytest.approx(base[name]["net"])
        assert got[name]["exit_row"] == r


def test_study_never_loads_2026_in_the_read():
    sig = ST.load_signals(ST.FIRST, ST.READ_LAST) if all(p.exists() for p in ST.DATASETS.values()) else None
    if sig is None:
        pytest.skip("datasets not on this machine")
    assert pd.to_datetime(sig.day).dt.year.max() <= 2025
    assert set(sig.arm) == {"R72", "R51", "LIQ"}
