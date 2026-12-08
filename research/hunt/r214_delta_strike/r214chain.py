"""R214 chain (PREREG.md): the pure parts of the strike rules - Black-76 IV and delta (the phone's method), the expiry
lookup, the causal inputs at the minute before the fill, and the rules S0 / S1 / S1v / S1w3 / S1w7 / S2 / S3_60 / S3_70.

Positions: J = -7 .. 7 around ATM on the trade's side (index 0 .. 14; ATM is index 7). 1-ITM is the trade's own strike:
position -1 for a call, +1 for a put. A position is "in the money" when j < 0 for a call and j > 0 for a put.

Every input is read at or before er - 1 (the engine fills at er's open): OI and close at the last minute in [er-3, er-1]
that has them, the forward (index close) at the close's minute, volume summed over er-5 .. er-1. Nothing here reads a
minute >= er (tests/test_r214.py and the scramble guard check it).

Signal source: the index (each arm's own break); the option chain only picks the contract. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import numpy as np

OPEN_M = 9 * 60 + 15
J = np.arange(-7, 8)                      # positions around ATM
NJ = len(J)
ATM_I = 7
LOOK = 3                                  # OI / close: the last print in [er-3, er-1]
VOLN = 5                                  # volume over er-5 .. er-1
RULES = ("S0", "S1", "S1v", "S1w3", "S1w7", "S2", "S3_60", "S3_70")
TOPN = 3


# ------------------------------------------------------------------------------------------------ Black-76 (r = 0)
def _ncdf(x):
    from scipy.special import erfc
    return 0.5 * erfc(-np.asarray(x, float) / math.sqrt(2.0))


def b76(f, k, t, s, call):
    """Black-76 price with r = 0 (arrays broadcast). call: bool or bool array."""
    f, k, t, s = (np.asarray(a, float) for a in (f, k, t, s))
    v = s * np.sqrt(t)
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = (np.log(f / k) + 0.5 * v * v) / v
    d2 = d1 - v
    c = f * _ncdf(d1) - k * _ncdf(d2)
    p = k * _ncdf(-d2) - f * _ncdf(-d1)
    return np.where(np.asarray(call, bool), c, p)


def delta(f, k, t, s, call):
    """Black-76 delta (r = 0): N(d1) for a call, N(d1) - 1 for a put."""
    f, k, t, s = (np.asarray(a, float) for a in (f, k, t, s))
    v = s * np.sqrt(t)
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = (np.log(f / k) + 0.5 * v * v) / v
    n = _ncdf(d1)
    return np.where(np.asarray(call, bool), n, n - 1.0)


def iv(px, f, k, t, call, iters: int = 200):
    """Black-76 IV (a fraction, not %) by bisection on [1e-4, 5], vectorised. NaN with no time value (px <= intrinsic),
    no time, no price or a price above the 5.0-vol price. Same method and bracket as R213 Y's iv_pct (the phone's)."""
    px, f, k, t = (np.atleast_1d(np.asarray(a, float)) for a in (px, f, k, t))
    call = np.broadcast_to(np.atleast_1d(np.asarray(call, bool)), px.shape)
    ok = np.isfinite(px) & np.isfinite(f) & np.isfinite(k) & np.isfinite(t) & (px > 0) & (f > 0) & (k > 0) & (t > 0)
    intr = np.where(call, np.maximum(f - k, 0.0), np.maximum(k - f, 0.0))
    ok &= px > intr + 1e-9
    ff, kk, tt = np.where(ok, f, 1.0), np.where(ok, k, 1.0), np.where(ok, t, 1.0)
    ok &= b76(ff, kk, tt, 5.0, call) >= px
    lo, hi = np.full(px.shape, 1e-4), np.full(px.shape, 5.0)
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        below = b76(ff, kk, tt, mid, call) < px
        lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
        if np.all(hi - lo < 1e-12):
            break
    return np.where(ok, 0.5 * (lo + hi), np.nan)


def years_to(day: date, row: int, expiry: date) -> float:
    """Calendar years from the close of minute `row` (09:15 + row) to 15:30 on the expiry day (R213 Y's years_to)."""
    now = datetime.combine(day, datetime.min.time()) + timedelta(minutes=OPEN_M + row + 1)
    end = datetime.combine(expiry, datetime.min.time()) + timedelta(hours=15, minutes=30)
    return (end - now).total_seconds() / (365.0 * 86400.0)


# ------------------------------------------------------------------------------------------------ expiry
def last_tuesday(y: int, m: int) -> date:
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    while d.weekday() != 1:
        d -= timedelta(days=1)
    return d


def expiry_for(day: date, flagged: list, weekly: bool) -> date | None:
    """The next flagged expiry session on or after `day` (flagged sorted ascending). After the last flag: +7 days per week
    for a weekly series, the month's last Tuesday for a monthly one (the store has no later flag). None before the first."""
    for d in flagged:
        if d >= day:
            return d
    if not flagged or day < flagged[0]:
        return None
    if weekly:
        e = flagged[-1]
        while e < day:
            e += timedelta(days=7)
        return e
    e = last_tuesday(day.year, day.month)
    return e if e >= day else last_tuesday(day.year + (day.month == 12), day.month % 12 + 1)


# ------------------------------------------------------------------------------------------------ causal inputs
def _last(a: np.ndarray, er: int, look: int = LOOK) -> tuple:
    """(value, minute) of the last finite, positive value of a (375,) row in [er-look, er-1]; (nan, -1) if none."""
    for m in range(er - 1, max(er - look, 0) - 1, -1):
        v = a[m]
        if v == v and v > 0:
            return float(v), m
    return float("nan"), -1


def inputs_at(oi: np.ndarray, close: np.ndarray, vol: np.ndarray, fwd: np.ndarray, er: int) -> dict:
    """Per position: OI, close, its minute, forward at that minute, 5-minute volume - all from minutes < er.
    oi / close / vol: (NJ, 375); fwd: (375,) index close."""
    out = dict(oi=np.full(NJ, np.nan), close=np.full(NJ, np.nan), cm=np.full(NJ, -1), fwd=np.full(NJ, np.nan),
               vol5=np.zeros(NJ))
    for i in range(NJ):
        out["oi"][i] = _last(oi[i], er)[0]
        c, m = _last(close[i], er)
        if m >= 0 and fwd[m] == fwd[m] and fwd[m] > 0:
            out["close"][i], out["cm"][i], out["fwd"][i] = c, m, float(fwd[m])
        lo = max(er - VOLN, 0)
        v = vol[i, lo:er]
        out["vol5"][i] = float(np.nansum(v)) if len(v) else 0.0
    return out


def greeks(inp: dict, strikes: np.ndarray, call: bool, day: date, expiry: date | None) -> dict:
    """IV and |delta| per position from inputs_at's close / forward / minute. No time value (close <= intrinsic, in the
    money): |delta| = 1, counted as notv. No close, forward or expiry: NaN."""
    n = len(strikes)
    t = np.full(n, np.nan)
    if expiry is not None:
        for i in range(n):
            if inp["cm"][i] >= 0:
                t[i] = years_to(day, int(inp["cm"][i]), expiry)
    s = iv(inp["close"], inp["fwd"], strikes, t, call)
    d = np.abs(delta(inp["fwd"], strikes, t, np.where(np.isfinite(s), s, 1.0), call))
    d = np.where(np.isfinite(s), d, np.nan)
    have = np.isfinite(inp["close"]) & np.isfinite(inp["fwd"]) & np.isfinite(t) & (t > 0)
    intr = np.where(call, np.maximum(inp["fwd"] - strikes, 0.0), np.maximum(strikes - inp["fwd"], 0.0))
    notv = have & ~np.isfinite(s) & (inp["close"] <= intr + 1e-9) & (intr > 0)
    d = np.where(notv, 1.0, d)
    return dict(iv=s, adelta=d, notv=notv, t=t)


# ------------------------------------------------------------------------------------------------ the rules
def itm_pos(side: str, depth: int) -> int:
    """Index (0 .. 14) of the depth-ITM position: depth 0 = ATM, 1 = 1-ITM, 2 = 2-ITM."""
    return ATM_I - depth if side == "C" else ATM_I + depth


S0_I = {"C": itm_pos("C", 1), "P": itm_pos("P", 1)}


def rank_top(oi: np.ndarray, vol5: np.ndarray, width: int, by: str = "oi", top: int = TOPN) -> list:
    """Indices of the top `top` positions in j = -width .. width with an OI print, ranked by OI desc then volume desc
    (by='oi'), or volume desc then OI desc (by='vol'); a remaining tie goes to the lower index (deterministic).
    Fewer than `top` strikes with OI: [] (the chain's OI is missing)."""
    cand = [i for i in range(ATM_I - width, ATM_I + width + 1) if np.isfinite(oi[i]) and oi[i] > 0]
    if len(cand) < top:
        return []
    key = (lambda i: (-oi[i], -vol5[i], i)) if by == "oi" else (lambda i: (-vol5[i], -oi[i], i))
    return sorted(cand, key=key)[:top]


def choose(rule: str, side: str, inp: dict, gr: dict) -> tuple:
    """(position index, reason) for one row. reason '' = the rule's own pick; 'oi' / 'iv' / 'nodelta' = fell back to
    1-ITM. ('nofill' is decided by the pricer, not here.)"""
    s0 = S0_I[side]
    ad = gr["adelta"]
    if rule == "S0":
        return s0, ""
    if rule in ("S1", "S1v", "S1w3", "S1w7"):
        width = {"S1": 5, "S1v": 5, "S1w3": 3, "S1w7": 7}[rule]
        top = rank_top(inp["oi"], inp["vol5"], width, "vol" if rule == "S1v" else "oi")
        if not top:
            return s0, "oi"
        if not all(np.isfinite(ad[i]) for i in top):
            return s0, "iv"
        return max(top, key=lambda i: (ad[i], -abs(i - ATM_I), i)), ""
    if rule == "S2":
        three = [itm_pos(side, d) for d in (0, 1, 2)]
        if not all(np.isfinite(ad[i]) for i in three):
            return s0, "iv"
        return max(three, key=lambda i: (ad[i], abs(i - ATM_I))), ""
    if rule in ("S3_60", "S3_70"):
        tgt = 0.60 if rule == "S3_60" else 0.70
        c = [i for i in range(ATM_I - 5, ATM_I + 6) if np.isfinite(ad[i])]
        if not c:
            return s0, "nodelta"
        return min(c, key=lambda i: (abs(ad[i] - tgt), abs(i - s0))), ""
    raise KeyError(rule)


def top3(inp: dict, gr: dict) -> list:
    """S1's top 3 (the random-strike twins draw from it); [] when S1 falls back."""
    t = rank_top(inp["oi"], inp["vol5"], 5, "oi")
    if not t or not all(np.isfinite(gr["adelta"][i]) for i in t):
        return []
    return t
