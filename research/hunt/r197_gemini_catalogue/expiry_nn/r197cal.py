"""R197 expiry calendar (PREREG.md "Expiry calendar and DTE"): trading DTE and weekly / monthly type from a list of expiry
days (R29's rule) and the index's sessions. Pure. Plain-English notes, 29 Nov 2026.

A day's DTE = the number of sessions from it to its next expiry day (0 on the expiry day). Monthly = the last expiry day of
its calendar month; a day takes its next expiry's type. A day is unknown (None) when no expiry follows it, or when (unless it is itself an expiry day) the
interval it sits in looks like a missed expiry: longer than 36 calendar days, or longer than 8 while both neighbouring
intervals are weekly (<= 8).
"""
from __future__ import annotations

import bisect
from datetime import date


def monthly_set(expiries) -> set:
    """The expiry days that are the last of their calendar month."""
    last = {}
    for e in sorted(expiries):
        last[(e.year, e.month)] = e
    return set(last.values())


def bad_intervals(expiries) -> set:
    """Indices i of intervals (e[i-1], e[i]] that look like a missed expiry (see the module note); i = 0 is the open
    interval before the first expiry, always bad."""
    e = sorted(expiries)
    gaps = [(e[i] - e[i - 1]).days for i in range(1, len(e))]
    bad = {0}
    for i in range(1, len(e)):
        g = gaps[i - 1]
        prev_g = gaps[i - 2] if i >= 2 else None
        next_g = gaps[i] if i < len(gaps) else None
        if g > 36:
            bad.add(i)
        elif g > 8 and (prev_g is not None and prev_g <= 8) and (next_g is not None and next_g <= 8):
            bad.add(i)
    return bad


def dte_table(sessions, expiries) -> dict:
    """{session day: (dte, 'monthly' | 'weekly')} for every session with a known next expiry. sessions / expiries: dates."""
    s = sorted(set(sessions))
    e = sorted(set(expiries))
    if not e:
        return {}
    mon = monthly_set(e)
    bad = bad_intervals(e)
    pos = {d: i for i, d in enumerate(s)}
    out = {}
    for d in s:
        i = bisect.bisect_left(e, d)
        if i >= len(e) or (i in bad and e[i] != d):        # an expiry day itself is always DTE 0
            continue
        nxt = e[i]
        if nxt not in pos:                      # an expiry that is not a session of this index: skip
            continue
        out[d] = (pos[nxt] - pos[d], "monthly" if nxt in mon else "weekly")
    return out


def bucket(dte: int) -> str:
    return str(dte) if dte <= 3 else "4+"
