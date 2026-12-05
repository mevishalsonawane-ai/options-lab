"""R223 signals (PREREG.md sections 3 - 4). Every feature for a decision before session t reads daily bars 0..t-1 only.

Signal source: the NIFTY index's daily bars, India VIX daily closes as context, and the event calendar. No option price is
read here. `decide(fam, params, D)` returns, for every session t, whether to enter at t's open and (F3) the side.
Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EVENTS = HERE.parent / "r98" / "events.csv"


# ------------------------------------------------------------------------------------------------ rolling helpers (past only)
def logret(c):
    r = np.full(len(c), np.nan)
    r[1:] = np.log(c[1:] / c[:-1])
    return r


def rv(c, n):
    """Annualised close-to-close volatility of the n returns ending at bar i (inclusive)."""
    r2 = pd.Series(logret(c) ** 2)
    return np.sqrt(252.0 * r2.rolling(n, min_periods=n).mean().to_numpy())


def pct_rank(x, n):
    """Share of the last n values (ending at i, inclusive) that are <= x[i]."""
    s = pd.Series(x)
    return s.rolling(n, min_periods=n).apply(lambda w: np.mean(w <= w[-1]), raw=True).to_numpy()


def roll_max(x, n):
    return pd.Series(x).rolling(n, min_periods=n).max().to_numpy()


def roll_min(x, n):
    return pd.Series(x).rolling(n, min_periods=n).min().to_numpy()


def har_forecast(c, years):
    """HAR forecast (annualised volatility) of the next 5 sessions' variance, made at bar i. Refitted each January Y on all
    bars whose 5-session target ends before Y (first fit for 2011 on 2008 - 2010); NaN before 2011."""
    r = logret(c)
    r2 = r ** 2
    s = pd.Series(r2)
    x1, x5, x22 = r2, s.rolling(5, min_periods=5).mean().to_numpy(), s.rolling(22, min_periods=22).mean().to_numpy()
    tgt = np.full(len(c), np.nan)
    fwd = s[::-1].rolling(5, min_periods=5).mean().to_numpy()[::-1]   # mean of r2[i..i+4]
    tgt[:-1] = fwd[1:]                                                 # mean of r2[i+1..i+5]
    out = np.full(len(c), np.nan)
    X = np.column_stack([np.ones(len(c)), x1, x5, x22])
    for Y in range(2011, int(years.max()) + 1):
        cut = np.nonzero(years >= Y)[0]
        if len(cut) == 0:
            break
        first = cut[0]
        train = np.arange(first - 5)                                   # targets r2[i+1..i+5] all before the first bar of Y
        ok = train[np.isfinite(X[train]).all(1) & np.isfinite(tgt[train])]
        beta, *_ = np.linalg.lstsq(X[ok], tgt[ok], rcond=None)
        rows = np.nonzero(years == Y)[0]
        out[rows] = np.sqrt(252.0 * np.maximum(X[rows] @ beta, 1e-12))
    return out


# ------------------------------------------------------------------------------------------------ calendar
def weekly_expiries(days):
    """Synthetic weekly expiry sessions (PREREG section 3): Thursday to 31 Aug 2025, Tuesday from 1 Sep 2025, moved to the
    previous session when the day is not a session. Returns a sorted array of session indices."""
    ds = set(days)
    pos = {d: i for i, d in enumerate(days)}
    out = set()
    d = days[0] - timedelta(days=days[0].weekday())
    end = days[-1] + timedelta(days=14)
    while d <= end:
        wd = 3 if d + timedelta(days=3) <= date(2025, 8, 31) else 1
        x = d + timedelta(days=wd)
        if x > days[-1]:
            break                                # beyond the data: not a session we can name
        while x not in ds and x >= days[0]:
            x -= timedelta(days=1)
        if x in ds:
            out.add(pos[x])
        d += timedelta(days=7)
    return np.array(sorted(out))


def expiry_dates(days):
    """Synthetic weekly expiry DATES including ones past the data's end (for contracts entered near the end)."""
    ds = set(days)
    out = []
    d = days[0] - timedelta(days=days[0].weekday())
    end = days[-1] + timedelta(days=21)
    while d <= end:
        wd = 3 if d + timedelta(days=3) <= date(2025, 8, 31) else 1
        x = d + timedelta(days=wd)
        if x <= days[-1]:
            while x not in ds and x >= days[0]:
                x -= timedelta(days=1)
        out.append(x)
        d += timedelta(days=7)
    return sorted(set(out))


def events(days):
    """{category: set of session indices} for RBI, FOMC, BUDGET+ELECTION (one set 'BE') from r98/events.csv."""
    ev = pd.read_csv(EVENTS)
    pos = {d: i for i, d in enumerate(days)}
    out = {"RBI": set(), "FOMC": set(), "BE": set()}
    for cat, s in zip(ev.category, ev.session):
        d = date.fromisoformat(str(s))
        k = "BE" if cat in ("BUDGET", "ELECTION") else cat
        if k in out and d in pos:
            out[k].add(pos[d])
    out["ALL"] = out["RBI"] | out["FOMC"] | out["BE"]
    return out


# ------------------------------------------------------------------------------------------------ features
class Features:
    """Every series is indexed by bar i and uses bars <= i. A decision for session t reads index t-1."""

    def __init__(self, D):
        self.D = D
        c, h, l, v = D.c, D.h, D.l, D.vix
        self.n = len(c)
        self.years = np.array([d.year for d in D.days])
        self.rv10 = rv(c, 10)
        self.rv20 = rv(c, 20)
        self.ratio10 = self.rv10 / (v / 100.0)
        self.vixpct = pct_rank(v, 252)
        self.vixmed = pd.Series(v).rolling(252, min_periods=252).median().to_numpy()
        self.har = har_forecast(c, self.years)
        self.har_ratio = self.har / (v / 100.0)
        rng = h - l
        self.nr7 = rng <= roll_min(rng, 7)
        inside = np.zeros(self.n, bool)
        inside[1:] = (h[1:] <= h[:-1]) & (l[1:] >= l[:-1])
        self.inside = inside
        self.rv20pct = pct_rank(self.rv20, 120)
        self.hi252 = roll_max(c, 252)
        self.sma200 = pd.Series(c).rolling(200, min_periods=200).mean().to_numpy()
        self.prev_max = {n: np.concatenate([[np.nan], roll_max(c, n)[:-1]]) for n in (10, 20, 55)}  # max of i-n..i-1
        self.prev_min = {n: np.concatenate([[np.nan], roll_min(c, n)[:-1]]) for n in (10, 20, 55)}
        self.exp_idx = weekly_expiries(D.days)
        is_exp = np.zeros(self.n, bool)
        is_exp[self.exp_idx] = True
        self.is_exp = is_exp
        self.ev = events(D.days)


def decide(fam: str, p: dict, F: Features) -> tuple[np.ndarray, np.ndarray]:
    """(enter[t], side[t]): enter at session t's open, side +1 call / -1 put / 0 both legs. Reads features at t-1."""
    n = F.n
    enter = np.zeros(n, bool)
    side = np.zeros(n, int)
    D = F.D
    c = D.c
    prev = np.arange(n) - 1
    ok = prev >= 0
    pi = np.where(ok, prev, 0)
    with np.errstate(invalid="ignore"):
        if fam == "F1":
            k, th = p["trigger"]
            x = {"rv": F.ratio10, "har": F.har_ratio, "pct": F.vixpct}[k][pi]
            enter = ok & ((x <= th) if k == "pct" else (x >= th))
        elif fam == "F2":
            evs = F.ev[p["events"]]
            for e in evs:
                if e - 1 >= 1:
                    enter[e - 1] = True          # entry at the open of the session before the event session
        elif fam == "F3":
            n_ = p["n"]
            up = c[pi] > F.prev_max[n_][pi]
            dn = c[pi] < F.prev_min[n_][pi]
            if p["vixf"]:
                calm = D.vix[pi] <= F.vixmed[pi]
                up, dn = up & calm, dn & calm
            enter = ok & (up | dn)
            side = np.where(up, 1, np.where(dn, -1, 0))
        elif fam == "F4":
            t = p["trigger"]
            x = {"nr7": F.nr7, "nr7in": F.nr7 & F.inside, "rvlow": F.rv20pct <= 0.10}[t][pi]
            enter = ok & x
        elif fam == "F7":                                  # Amendment B: monthly options, positional
            k = p["kind"]
            if k == "trend":
                n_ = p["n"]
                up = c[pi] > F.prev_max[n_][pi]
                dn = c[pi] < F.prev_min[n_][pi]
                enter = ok & (up | dn)
                side = np.where(up, 1, np.where(dn, -1, 0))
            elif k == "vol":
                kk, th = p["trigger"]
                x = {"rv": F.ratio10, "pct": F.vixpct}[kk][pi]
                enter = ok & ((x <= th) if kk == "pct" else (x >= th))
            elif k == "drift":
                enter = ok & ((c[pi] > F.sma200[pi]) if p["sma"] else np.ones(n, bool))
                side = np.ones(n, int)
        elif fam == "F6":
            after_exp = F.is_exp[pi]                       # session t is the first after an expiry session
            if p["trigger"] == "calm":
                after_exp = after_exp & (F.vixpct[pi] <= 0.20) & (c[pi] >= 0.98 * F.hi252[pi])
            enter = ok & after_exp
        else:
            raise KeyError(fam)
    enter = np.asarray(enter, bool) & np.isfinite(D.vix[pi]) & ok
    return enter, side


def monthly_expiry_dates(days):
    """Synthetic monthly expiry dates (Amendment B, proxy only): the last Thursday of the month (last Tuesday from Sep
    2025), moved to the previous session when it is not one; months past the data keep the plain weekday."""
    ds = set(days)
    out = []
    y, m = days[0].year, days[0].month
    end = days[-1] + timedelta(days=40)
    while date(y, m, 1) <= end:
        wd = 1 if date(y, m, 1) >= date(2025, 9, 1) else 3
        nxt = date(y + (m == 12), m % 12 + 1, 1)
        x = nxt - timedelta(days=1)
        while x.weekday() != wd:
            x -= timedelta(days=1)
        if x <= days[-1]:
            while x not in ds and x >= days[0]:
                x -= timedelta(days=1)
        out.append(x)
        y, m = nxt.year, nxt.month
    return sorted(set(out))
