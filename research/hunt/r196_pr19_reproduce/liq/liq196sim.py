"""R196 (Liquidity) trade simulators (PREREG.md).

  x1      R29's sim.simulate (research/hunt/r29/sim.py) line for line, trail removed (R196 never uses it), plus two
          options that are off by default: be_arm (WR6: once a minute CLOSE is >= entry x (1 + be_arm), the stop rises to
          the breakeven premium, from the next minute) and tgt_rs (WR7: a resting limit sell at entry + tgt_rs / qty, filled
          a tick through as R29's target). With both off it equals R29's simulate (test_liq196.py).
  app     the app's current Liquidity exits (LiquidityRules.exitNow + Boss's exit rule V5 for Liquidity): resting -15%
          stop, breakeven at +10% or +Rs 1,000 net a lot, index stop, 20-minute +5% time stop, next-level target, failed
          break / new liquidity at the chart bar close, 15:10 square-off. R29's fills and charges.

Fills as R29: buy = open + 5 bps + 1/2/4 ticks by 5-minute volume (x spread_mult); market sells the mirror; stop sells
10 bps and 2x the ticks. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import numpy as np
from numba import njit

import liq196cfg as K  # noqa: F401  (paths for R29's modules)
import sim as S29

TICK = S29.TICK
_ticks, _v5, _r2 = S29._ticks, S29._v5, S29._r2
INF = 1e18
R_STOP, R_LOCK, R_TARGET, R_TIME, R_SQ, R_NOFILL, R_MISSING = (S29.R_STOP, S29.R_LOCK, S29.R_TARGET, S29.R_TIME,
                                                              S29.R_SQ, S29.R_NOFILL, S29.R_MISSING)
R_BE, R_IDX, R_NEXT, R_FB, R_TSTOP = 7, 8, 9, 10, 11
REASONS = {R_STOP: "stop", R_LOCK: "lock", R_TARGET: "target", R_TIME: "time_stop", R_SQ: "square_off",
           R_NOFILL: "no_fill", R_MISSING: "missing_price", R_BE: "breakeven", R_IDX: "index_stop",
           R_NEXT: "next_liquidity", R_FB: "failed_break_or_new_liquidity", R_TSTOP: "time_stop_5pct"}


def rt_cost(price: float, qty: float, bse: bool) -> float:
    """The round trip's charges (buy and sell at `price`, Costs('app')): used for the breakeven and the net target."""
    return float(S29.charges(np.array([price]), np.array([price]), np.array([qty]), bse)[0])


def be_price(entry: float, qty: float, cost: float, ticks: float) -> float:
    """The premium whose stop sale (0.999 x it less 2 x `ticks` ticks) nets Rs 0 after the round trip's `cost`. Pure."""
    return (entry + cost / qty + 2.0 * ticks * TICK) / 0.999


@njit(cache=True)
def x1(P, t_sig, sq, stop_frac, lock_arm, lock_gap, tmax, qty, spread_mult, be_arm, tgt_rs, cost):
    """Returns (entry, exit, exit_row, reason). R29 simulate minus the trail, plus be_arm / tgt_rs (INF: off)."""
    o, h, l, c, v = P[0], P[1], P[2], P[3], P[4]
    e = t_sig + 1
    nan = np.nan
    if e >= sq or not (o[e] == o[e]) or o[e] <= 0:
        return nan, nan, -1, R_NOFILL
    tk = _ticks(_v5(v, t_sig, qty)) * spread_mult
    entry = _r2(o[e] * 1.0005) + tk * TICK
    stop0 = entry * (1.0 - stop_frac)
    stop = stop0
    tgt = entry + tgt_rs / qty if tgt_rs < 1e17 else 1e18
    be_on = False
    bep = -1.0
    peak = entry
    last = o[e]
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
            tk2 = _ticks(_v5(v, m - 1, qty)) * spread_mult * 2.0
            exit_px = max(_r2(px * 0.999) - tk2 * TICK, 0.0)
            exit_row = m
            if stop > stop0 + 1e-9:
                reason = R_BE if (be_on and abs(stop - bep) < 1e-9) else R_LOCK
            else:
                reason = R_STOP
            break
        if h[m] >= tgt + TICK - 1e-9:
            exit_px = tgt
            exit_row = m
            reason = R_TARGET
            break
        last = c[m]
        if c[m] > peak:
            peak = c[m]
        if (peak - entry) * qty >= lock_arm - 1e-9:
            lv = peak - lock_gap / qty
            if lv > stop:
                stop = lv
        if be_arm < 1e17 and not be_on and c[m] >= entry * (1.0 + be_arm) - 1e-9:
            be_on = True
            bep = (entry + cost / qty + 2.0 * _ticks(_v5(v, m, qty)) * spread_mult * TICK) / 0.999
            if bep > stop:
                stop = bep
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
        tk2 = _ticks(_v5(v, r - 1, qty)) * spread_mult
        exit_px = max(_r2(px * 0.9995) - tk2 * TICK, 0.0)
        exit_row = r
    return entry, exit_px, exit_row, reason


def app(P, IH, IL, t_sig, side, level, target, istop, fx_row, sq, qty, spread_mult, cost, bse=False):
    """The app's exits. P: (5, 375) option O H L C V; IH / IL: (375,) index highs / lows; level: the broken pool's edge;
    target: the next level ahead (NaN: none); fx_row: the row whose open sells for a failed break / new liquidity (-1:
    none); sq: the square-off row. Returns (entry, exit, exit_row, reason)."""
    o, h, l, c, v = P
    e = t_sig + 1
    if e >= sq or not np.isfinite(o[e]) or o[e] <= 0:
        return np.nan, np.nan, -1, R_NOFILL
    tk = _ticks(_v5(v, t_sig, qty)) * spread_mult
    entry = _r2(o[e] * 1.0005) + tk * TICK
    stop = np.floor(entry * 0.85 / TICK + 1e-9) * TICK
    be = None
    pend = 0
    timed = False
    last = o[e]
    end = sq if fx_row < 0 else min(sq, fx_row)

    def market(m, why):
        tk2 = _ticks(_v5(v, m - 1, qty)) * spread_mult
        return entry, max(_r2(o[m] * 0.9995) - tk2 * TICK, 0.0), m, why

    m = e
    while m < end:
        if pend and np.isfinite(o[m]):
            return market(m, pend)
        if not np.isfinite(l[m]):
            if np.isfinite(IL[m]) and np.isfinite(IH[m]):          # index exits still count; sold at the next print
                if (side > 0 and IL[m] < level - istop) or (side < 0 and IH[m] > level + istop):
                    pend = pend or R_IDX
                elif np.isfinite(target) and ((side > 0 and IH[m] >= target) or (side < 0 and IL[m] <= target)):
                    pend = pend or R_NEXT
            m += 1
            continue
        if l[m] <= stop:
            px = o[m] if o[m] <= stop else stop
            tk2 = _ticks(_v5(v, m - 1, qty)) * spread_mult * 2.0
            return entry, max(_r2(px * 0.999) - tk2 * TICK, 0.0), m, (R_BE if be is not None and stop >= be - 1e-9 else R_STOP)
        last = c[m]
        if be is None:
            tks = _ticks(_v5(v, m, qty)) * spread_mult
            sale = max(_r2(h[m] * 0.9995) - tks * TICK, 0.0)
            net_hi = (sale - entry) * qty - cost
            if h[m] >= entry * 1.10 - 1e-9 or net_hi >= 1000.0 - 1e-9:
                be = be_price(entry, qty, cost, tks)
                if be > stop:
                    stop = be
        if np.isfinite(IL[m]) and np.isfinite(IH[m]):
            if (side > 0 and IL[m] < level - istop) or (side < 0 and IH[m] > level + istop):
                pend = R_IDX
            elif np.isfinite(target) and ((side > 0 and IH[m] >= target) or (side < 0 and IL[m] <= target)):
                pend = R_NEXT
        if not pend and not timed and m - e + 1 >= 20:
            timed = True
            if c[m] < entry * 1.05 - 1e-9:
                pend = R_TSTOP
        m += 1
    r = end
    why = pend or (R_FB if (fx_row >= 0 and fx_row < sq) else R_SQ)
    for j in range(r, min(r + 4, len(o))):
        if np.isfinite(o[j]):
            return market(j, why)
    tk2 = _ticks(_v5(v, r - 1, qty)) * spread_mult
    return entry, max(_r2(last * 0.9995) - tk2 * TICK, 0.0), r, R_MISSING
