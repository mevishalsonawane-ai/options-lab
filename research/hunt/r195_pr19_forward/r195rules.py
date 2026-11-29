"""R195 rules: PR 19's R72 and Liquidity entry filters, written line for line from its Kotlin
(android/engine/.../BreadthDonchianArm.kt and LiquidityRules.kt on branch feat/r72-absorption-and-nifty-d6), so the
backtest tests exactly what the PR would run. Signal source: the index (5-minute bars of each index). Pure: numpy only.
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import numpy as np

MAX_OPPOSING_WICK = 0.35        # BreadthDonchianArm.MAX_OPPOSING_WICK / LiquidityRules.MAX_OPPOSING_WICK
MIN_BREAK_STRENGTH = 0.50       # BreadthDonchianArm.MIN_BREAK_STRENGTH
BREAK_ATR_LEN = 14
LOOKBACK = 20                   # DonchianArm.LOOKBACK
EXEC_UNDERLYINGS = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")   # Ex-BANKNIFTY
EPS = 1e-12


def opposing_wick(o: float, h: float, l: float, c: float, side: int) -> float:
    """Share of the bar's range taken by the wick against the trade (call: upper wick; put: lower wick); 0 when flat."""
    if not all(np.isfinite(x) for x in (o, h, l, c)):
        return 0.0
    rng = h - l
    if not rng > 0.0:
        return 0.0
    wick = h - max(o, c) if side > 0 else min(o, c) - l
    return float(min(max(wick / rng, 0.0), 1.0))


def passes_absorption(o, h, l, c, side: int, max_wick: float = MAX_OPPOSING_WICK) -> bool:
    return side != 0 and opposing_wick(o, h, l, c, side) < max_wick - EPS


def break_strength(h: np.ndarray, l: np.ndarray, c: np.ndarray, i: int, side: int,
                   lookback: int = LOOKBACK, atr_len: int = BREAK_ATR_LEN):
    """(close - previous 20-bar high) / ATR for a call, (previous 20-bar low - close) / ATR for a put; ATR = the mean
    true range of bars i-13..i (bar i included, as the Kotlin does). None with too little history or ATR <= 0."""
    if side == 0 or i < lookback or i >= len(c):
        return None
    wh, wl = h[i - lookback:i], l[i - lookback:i]
    if not (np.all(np.isfinite(wh)) and np.all(np.isfinite(wl))) or not np.isfinite(c[i]):
        return None
    tr_sum, n = 0.0, 0
    for k in range(max(0, i - atr_len + 1), i + 1):
        if not (np.isfinite(h[k]) and np.isfinite(l[k])):
            continue
        if k > 0 and np.isfinite(c[k - 1]):
            pc = c[k - 1]
            tr = max(h[k] - l[k], abs(h[k] - pc), abs(l[k] - pc))
        else:
            tr = h[k] - l[k]
        tr_sum += tr
        n += 1
    if n < min(5, atr_len):
        return None
    atr = tr_sum / n
    if not atr > 0.0:
        return None
    return float((c[i] - wh.max()) / atr if side > 0 else (wl.min() - c[i]) / atr)


def r72_keep(und: str, side: int, bar: tuple, brk, *, exbn: bool, wick: bool, strength: bool) -> bool:
    """One R72 break under the chosen PR 19 filters (filteredSignals with its defaults when all three are on)."""
    if exbn and und not in EXEC_UNDERLYINGS:
        return False
    if wick and not passes_absorption(*bar, side):
        return False
    if strength and (brk is None or brk < MIN_BREAK_STRENGTH - EPS):
        return False
    return True


def stats(trades: list) -> dict:
    """trades, win rate, net, worst day, max drawdown (on the day-by-day total), worst month. Rupees, as given."""
    if not trades:
        return dict(trades=0, win=None, net=0, worst_day=None, max_dd=0, worst_month=None, days=0)
    by_day, by_mon = {}, {}
    for t in trades:
        by_day[t["day"]] = by_day.get(t["day"], 0.0) + t["net"]
        m = str(t["day"])[:7]
        by_mon[m] = by_mon.get(m, 0.0) + t["net"]
    eq = np.cumsum([by_day[d] for d in sorted(by_day)])
    dd = float(np.max(np.maximum.accumulate(np.r_[0.0, eq]) - np.r_[0.0, eq]))
    wd = min(by_day.items(), key=lambda x: x[1])
    wm = min(by_mon.items(), key=lambda x: x[1])
    return dict(trades=len(trades), win=round(sum(t["net"] > 0 for t in trades) / len(trades), 4),
                net=round(sum(t["net"] for t in trades)), worst_day=[str(wd[0]), round(wd[1])], max_dd=round(dd),
                worst_month=[wm[0], round(wm[1])], days=len(by_day))


def drop_absorbed(trades: list, absorbed) -> tuple:
    """Amendment A, R72 with the app's switch on: the walked trades (their places in the caps already taken) minus those whose
    break bar is absorbed. absorbed(trade) -> True / False / None (bar unknown: kept, as the app never skips on an unknown).
    Returns (kept, held_back). Nothing is re-filled."""
    kept, held = [], []
    for t in trades:
        (held if absorbed(t) is True else kept).append(t)
    return kept, held
