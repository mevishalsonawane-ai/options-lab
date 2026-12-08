"""R198 simulator and charges (PREREG.md): R29's X1 trade (as R196 runs it) with the assumptions PR 19 left unstated as
options, so each can be switched alone. With the defaults it equals R29's sim.simulate (R72) and R196's liq196sim.x1
(Liquidity) to the paisa (test_r198.py).

    fill_close   0: buy at the option's open of the minute after the signal (row t+1, R29); 1: at the signal minute's close
    m_buy / m_sell / m_stop   price multipliers of a market buy, a market sell and a stop sale (R29: 1.0005 / 0.9995 / 0.999)
    tick_mode    0: R29's half-spread, 1 / 2 / 4 ticks by the 5-minute volume, stops 2x; 1: one tick a side, stops one;
                 2: no half-spread
    tmax         the time stop in minutes (a huge number: none)

Charges: obuy.costs.Costs('app') (today's rates, R29 / R196), Costs('dated') (the rates on the day), or none. Plain-English
notes, 29 Nov 2026.
"""
from __future__ import annotations

from datetime import date

import numpy as np
from numba import njit

import r198cfg  # noqa: F401  (paths for R29 / R196 modules)
import sim as S29
from obuy.costs import Costs

TICK = S29.TICK
_ticks, _v5, _r2 = S29._ticks, S29._v5, S29._r2
R_STOP, R_LOCK, R_TIME, R_SQ, R_NOFILL, R_MISSING = S29.R_STOP, S29.R_LOCK, S29.R_TIME, S29.R_SQ, S29.R_NOFILL, S29.R_MISSING
NO_TSTOP = 10 ** 9
EPOCH = date(1970, 1, 1).toordinal()
_COSTS = {"app": Costs("app"), "dated": Costs("dated")}


@njit(cache=True)
def _tk(mode, v, row, qty, spread_mult, stop):
    if mode == 2:
        return 0.0
    if mode == 1:
        return 1.0 * spread_mult
    t = _ticks(_v5(v, row, qty)) * spread_mult
    return t * 2.0 if stop else t


@njit(cache=True)
def x1(P, t_sig, sq, stop_frac, lock_arm, lock_gap, tmax, qty, spread_mult, fill_close, m_buy, m_sell, m_stop, tick_mode):
    """One option bought after a signal at row t_sig and held under X1 (resting stop, lock on minute closes, time stop,
    square-off at the open of row sq). Returns (entry, exit, exit_row, reason); entry NaN = no fill."""
    o, h, l, c, v = P[0], P[1], P[2], P[3], P[4]
    e = t_sig + 1
    nan = np.nan
    if e >= sq:
        return nan, nan, -1, R_NOFILL
    if fill_close == 1:
        px0 = c[t_sig]
    else:
        px0 = o[e]
    if not (px0 == px0) or px0 <= 0:
        return nan, nan, -1, R_NOFILL
    entry = _r2(px0 * m_buy) + _tk(tick_mode, v, t_sig, qty, spread_mult, False) * TICK
    stop0 = entry * (1.0 - stop_frac)
    stop = stop0
    peak = entry
    last = o[e] if o[e] == o[e] else px0
    exit_px = nan
    exit_row = -1
    reason = R_SQ
    m = e
    while m < sq:
        if not (l[m] == l[m]):
            m += 1
            continue
        if l[m] <= stop:
            px = o[m] if o[m] <= stop else stop
            exit_px = max(_r2(px * m_stop) - _tk(tick_mode, v, m - 1, qty, spread_mult, True) * TICK, 0.0)
            exit_row = m
            reason = R_LOCK if stop > stop0 + 1e-9 else R_STOP
            break
        last = c[m]
        if c[m] > peak:
            peak = c[m]
        if (peak - entry) * qty >= lock_arm - 1e-9:
            lv = peak - lock_gap / qty
            if lv > stop:
                stop = lv
        if m - e + 1 >= tmax:
            reason = R_TIME
            m += 1
            break
        m += 1
    if exit_row < 0:
        r = min(m, sq)
        px = o[r] if (r < len(o) and o[r] == o[r]) else nan
        if not (px == px):
            px = last
            reason = R_MISSING
        exit_px = max(_r2(px * m_sell) - _tk(tick_mode, v, r - 1, qty, spread_mult, False) * TICK, 0.0)
        exit_row = r
    return entry, exit_px, exit_row, reason


def charge(buy: bool, price: float, qty: float, d_ord: int, bse: bool, mode: str) -> float:
    """One order's charges (Rs) under `mode` ('app' | 'dated' | 'none')."""
    if mode == "none":
        return 0.0
    return float(_COSTS[mode].charge(buy, np.array([price]), np.array([qty]), np.array([d_ord - EPOCH]), bse=bse)[0])


def net(entry: float, exit_px: float, qty: float, d_ord: int, bse: bool, mode: str) -> float:
    """The round trip's rupees after charges."""
    return (exit_px - entry) * qty - charge(True, entry, qty, d_ord, bse, mode) - charge(False, exit_px, qty, d_ord, bse, mode)


# ------------------------------------------------------------------------------------------------ assumption sets
BASE = dict(fill="next_open", charges="app", slip="r29", lots="dated", tstop=60, strike_itm=0, start=date(2024, 7, 1))
SLIP = {  # name -> (m_buy, m_sell, m_stop, tick_mode)
    "r29": (1.0005, 0.9995, 0.999, 0),
    "1tick": (1.0, 1.0, 1.0, 1),
    "zero": (1.0, 1.0, 1.0, 2),
}


def run_x1(P, t: int, sq: int, qty: float, cfg: dict, spread_mult: float = 1.0):
    """X1 (-30% stop, lock after +Rs 1,000 at best close - Rs 500, cfg's time stop) under cfg's fill and slippage."""
    mb, ms, mst, tm = SLIP[cfg["slip"]]
    tmax = NO_TSTOP if cfg["tstop"] is None else int(cfg["tstop"])
    return x1(P, int(t), int(sq), 0.30, 1000.0, 500.0, tmax, float(qty), float(spread_mult),
              1 if cfg["fill"] == "signal_close" else 0, mb, ms, mst, tm)


def lot_for(und: str, d: date, mode: str) -> int:
    """The lot in force on the day ('dated', R29's schedule) or today's lot on every day ('current')."""
    K29 = r198cfg.K29
    return int(K29.LOTS[und][-1][1]) if mode == "current" else int(K29.lot(und, d))
