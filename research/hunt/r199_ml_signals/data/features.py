"""R199 shared feature helpers (PREREG.md "Features"): small causal pieces both arms' data builders can use.

Every function reads only what it is given, and the builders give it rows 0..t of the signal minute t (row m = 09:15 + m)
or values known before the session. Nothing here reads files. Missing is NaN, never 0. Pure: numpy / pandas only.
Plain-English notes, 30 Nov 2026.

    last_valid        the latest finite (optionally > 0) value in rows t-back..t
    ret_dir           the return over the last k minutes, in the trade's direction (side +1 call / -1 put)
    body_share        the bar's body in the trade's direction / its range
    day_range / dist_to_high / dist_to_low     today's range so far and the close's distance to its high / low (% of close)
    gap_dir / prev_range                       the gap from the previous close (trade's direction) and the previous day's range
    pct_change        a / b - 1 when both are known and b > 0
    oi_change / pcr   OI change of a strike set over the last k minutes and put / call OI of that set
    vol_sum           volume of the last n minutes (NaN if none of them printed)
    dte_trading / is_monthly_expiry           trading days to the next expiry, and whether it is the month's last
    breadth_count     how many indices flagged the same way in the last `span` panel rows of the same day
    era_of            0 before the SEBI change (20 Nov 2024), 1 from it
"""
from __future__ import annotations

from datetime import date

import numpy as np

SEBI_CHANGE = date(2024, 11, 20)
NAN = float("nan")


def _f(x) -> float:
    return float(x) if x is not None and np.isfinite(x) else NAN


def last_valid(a, t: int, back: int = 0, positive: bool = False) -> float:
    """a[j] for the largest j in [t - back, t] with a finite value (and > 0 if `positive`); NaN if none or t < 0."""
    if a is None or t < 0:
        return NAN
    a = np.asarray(a, float)
    hi = min(t, len(a) - 1)
    for j in range(hi, max(t - back, 0) - 1, -1):
        v = a[j]
        if np.isfinite(v) and (not positive or v > 0):
            return float(v)
    return NAN


def ret_dir(c, t: int, k: int, side: int) -> float:
    """side x (close at t / close at t - k) from one day's closes; each read as the latest printed close at or before
    its row (up to 4 rows back). NaN when t - k < 0 (not known inside today) or a close is missing."""
    if t - k < 0 or side == 0:
        return NAN
    a, b = last_valid(c, t, 4, True), last_valid(c, t - k, 4, True)
    if not (np.isfinite(a) and np.isfinite(b)):
        return NAN
    return float(side * (a / b - 1.0))


def body_share(o, h, l, c, side: int) -> float:
    """(close - open) / range for a call, (open - close) / range for a put; NaN on a flat or unknown bar."""
    if side == 0 or not all(np.isfinite(x) for x in (o, h, l, c)):
        return NAN
    rng = h - l
    if not rng > 0:
        return NAN
    return float(((c - o) if side > 0 else (o - c)) / rng)


def _hl(h, l, t: int):
    hh, ll = np.asarray(h[:t + 1], float), np.asarray(l[:t + 1], float)
    if not (np.isfinite(hh).any() and np.isfinite(ll).any()):
        return NAN, NAN
    return float(np.nanmax(hh)), float(np.nanmin(ll))


def day_range(h, l, c, t: int) -> float:
    """(today's high - low over rows 0..t) / the close at t."""
    hi, lo = _hl(h, l, t)
    x = last_valid(c, t, 4, True)
    if not (np.isfinite(hi) and np.isfinite(x)):
        return NAN
    return float((hi - lo) / x)


def dist_to_high(h, l, c, t: int) -> float:
    """(today's high so far - close at t) / close (>= 0)."""
    hi, _ = _hl(h, l, t)
    x = last_valid(c, t, 4, True)
    return float((hi - x) / x) if np.isfinite(hi) and np.isfinite(x) else NAN


def dist_to_low(h, l, c, t: int) -> float:
    """(close at t - today's low so far) / close (>= 0)."""
    _, lo = _hl(h, l, t)
    x = last_valid(c, t, 4, True)
    return float((x - lo) / x) if np.isfinite(lo) and np.isfinite(x) else NAN


def gap_dir(day_open, prev_close, side: int) -> float:
    """side x (today's first open / the previous session's last close - 1)."""
    if side == 0 or not (np.isfinite(day_open) and np.isfinite(prev_close)) or prev_close <= 0:
        return NAN
    return float(side * (day_open / prev_close - 1.0))


def prev_range(prev_high, prev_low, prev_close) -> float:
    """(previous session's high - low) / its close."""
    if not all(np.isfinite(x) for x in (prev_high, prev_low, prev_close)) or prev_close <= 0:
        return NAN
    return float((prev_high - prev_low) / prev_close)


def pct_change(a, b) -> float:
    a, b = _f(a), _f(b)
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0:
        return NAN
    return float(a / b - 1.0)


def oi_sum(arrs, t: int, back: int = 3) -> float:
    """Sum over a strike set of each strike's OI at row t (latest positive value within `back` rows); NaN if any strike
    of the set is unknown there (so the sum always covers the same strikes)."""
    if not arrs or t < 0:
        return NAN
    s = 0.0
    for a in arrs:
        v = last_valid(a, t, back, True)
        if not np.isfinite(v):
            return NAN
        s += v
    return s


def oi_change(arrs, t: int, k: int, back: int = 3) -> float:
    """OI of the strike set at t / at t - k; NaN when t - k < 0 or either end is unknown."""
    if t - k < 0:
        return NAN
    return pct_change(oi_sum(arrs, t, back), oi_sum(arrs, t - k, back))


def pcr(put_arrs, call_arrs, t: int, back: int = 3) -> float:
    p, c = oi_sum(put_arrs, t, back), oi_sum(call_arrs, t, back)
    if not (np.isfinite(p) and np.isfinite(c)) or c <= 0:
        return NAN
    return float(p / c)


def vol_sum(v, t: int, n: int = 5) -> float:
    """Volume of rows t-n+1..t (finite rows only); NaN when none of them printed."""
    if v is None or t < 0:
        return NAN
    w = np.asarray(v, float)[max(0, t - n + 1):t + 1]
    w = w[np.isfinite(w)]
    return float(w.sum()) if len(w) else NAN


def dte_trading(d_ord: int, expiries_sorted, sessions_sorted) -> float:
    """Trading sessions after day d up to and including the first expiry >= d (0 on an expiry day). NaN if none known."""
    e = np.asarray(expiries_sorted, np.int64)
    i = int(np.searchsorted(e, d_ord, side="left"))
    if i >= len(e):
        return NAN
    s = np.asarray(sessions_sorted, np.int64)
    return float(np.searchsorted(s, e[i], side="right") - np.searchsorted(s, d_ord, side="right"))


def next_expiry(d_ord: int, expiries_sorted):
    e = np.asarray(expiries_sorted, np.int64)
    i = int(np.searchsorted(e, d_ord, side="left"))
    return int(e[i]) if i < len(e) else None


def is_monthly_expiry(exp_ord, expiries_sorted) -> float:
    """1.0 if expiry `exp_ord` is the last known expiry of its calendar month, 0.0 if a later one exists, NaN if None.
    (Read from the expiry calendar, which is fixed in advance; it does not use prices after the signal.)"""
    if exp_ord is None:
        return NAN
    e = np.asarray(expiries_sorted, np.int64)
    x = date.fromordinal(int(exp_ord))
    later = [date.fromordinal(int(y)) for y in e[e > exp_ord][:6]]
    return 0.0 if any(y.year == x.year and y.month == x.month for y in later) else 1.0


def breadth_count(flags, rs, r: int, span: int) -> float:
    """flags: (rows, indices) bool panel; rs: each row's first row of its day. How many indices are flagged in at least
    one of rows max(rs[r], r - span + 1)..r."""
    lo = max(int(rs[r]), r - span + 1)
    return float(np.asarray(flags)[lo:r + 1].any(axis=0).sum())


def era_of(d: date) -> int:
    return int(d >= SEBI_CHANGE)
