"""R249: the expiry calendar for FORWARD sessions (after 13 Nov 2026), from what is known before the day.

The studies to R248 read a session's expiry off the data (the ATM straddle near the close), which needs the expiry day
to have traded already - and misses some late-2026 expiries (R249's note). A forward session takes it from the
exchange's rules and its published holiday list instead, exactly what a trader knows that morning:

  NIFTY weekly Tuesday; SENSEX weekly Thursday; BANKNIFTY, FINNIFTY, MIDCPNIFTY the month's last Tuesday;
  a holiday moves the expiry to the trading day before; days to expiry = trading days after today up to it.

holidays_fwd.csv holds the exchange holidays after 13 Nov 2026 with the day each was published (listed_on): a holiday
counts for a session only if it was published by then. LISTS_ENTERED names the years whose list is in the file; a
session whose expiry falls in a year not named cannot be scored (r249forward stops). A rule change by the exchange is
entered here before it takes effect. Plain-English notes, 10 Dec 2026.
"""
from __future__ import annotations

import calendar as _cal
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RULES = {"NIFTY": (1, "weekly"), "SENSEX": (3, "weekly"), "BANKNIFTY": (1, "last"), "FINNIFTY": (1, "last"), "MIDCPNIFTY": (1, "last")}
LISTS_ENTERED = (2026,)


def holidays(asof: date | None = None, path: Path | None = None) -> set:
    """Exchange holidays published on or before asof (all of them when asof is None)."""
    h = pd.read_csv(path or HERE / "holidays_fwd.csv")
    if asof is not None:
        h = h[pd.to_datetime(h.listed_on).dt.date <= asof]
    return set(pd.to_datetime(h.date).dt.date)


def trading(d: date, hol: set) -> bool:
    return d.weekday() < 5 and d not in hol


def _back(d: date, hol: set) -> date:
    while not trading(d, hol):
        d -= timedelta(days=1)
    return d


def next_expiry(und: str, d: date, hol: set) -> date:
    """The first expiry on or after d (d a trading day)."""
    wd, kind = RULES[und]
    if kind == "weekly":
        n = d + timedelta(days=(wd - d.weekday()) % 7)
        while True:
            a = _back(n, hol)
            if a >= d:
                return a
            n += timedelta(days=7)
    y, m = d.year, d.month
    while True:
        last = date(y, m, _cal.monthrange(y, m)[1])
        a = _back(last - timedelta(days=(last.weekday() - wd) % 7), hol)
        if a >= d:
            return a
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def dte(und: str, d: date, hol: set) -> int:
    """Trading days after d up to the expiry (0 on the expiry day)."""
    e, n, t = next_expiry(und, d, hol), 0, d
    while t < e:
        t += timedelta(days=1)
        n += trading(t, hol)
    return n


def problems(sessions: list, unds_by_day: dict | None = None) -> list:
    """What stops a forward run: a closed weekday the file does not list, a session on a listed holiday or a weekend,
    or a session whose expiry falls in a year whose holiday list is not entered. sessions: the lake's dates after 13 Nov."""
    out, hol, s = [], holidays(), set(sessions)
    if not sessions:
        return out
    d = min(sessions)
    while d <= max(sessions):
        if d.weekday() < 5 and d not in s and d not in hol:
            out.append(f"{d} is a weekday with no session and is not in holidays_fwd.csv")
        if d in s and not trading(d, hol):
            out.append(f"{d} has a session but is a weekend or a listed holiday")
        d += timedelta(days=1)
    for d in sorted(s):
        if not trading(d, hol):
            continue
        for u in RULES:
            if next_expiry(u, d, holidays(d)).year not in LISTS_ENTERED:
                out.append(f"{d} {u}: its expiry is in a year whose holiday list is not entered (LISTS_ENTERED)")
                break
    return out
