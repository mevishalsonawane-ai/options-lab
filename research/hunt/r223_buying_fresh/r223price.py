"""R223 pricing (PREREG.md section 3): Black-Scholes for the proxy layer, the real minutes for the real layer, the same
trade walk for both. Plain-English notes, 4 Dec 2026.

A trade: legs [(right 0 call / 1 put, strike)], entered at session t's open, valued at 15:20 each session, out on the first
of: the hold's last session, the session before the contract's expiry (F2: the expiry session itself), the stop, the target.
"""
from __future__ import annotations

import sys
from datetime import date
from math import erf, exp, log, sqrt
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT / "research") not in sys.path:
    sys.path.append(str(ROOT / "research"))
from obuy.costs import Costs  # noqa: E402

TICK = 0.05
STEP = 50.0
SLIP = {"1x": (1.0005, 0.9995, 0.999, 1.0), "2x": (1.001, 0.999, 0.998, 2.0)}   # FB, FS, FST, tick multiple
COSTS = Costs("dated")
EPOCH = date(1970, 1, 1)
R_ENTRY, R_EXIT = 2, 365        # 09:17 and 15:20 minute rows
MIN_OPEN, MIN_EXIT = 9 * 60 + 17, 15 * 60 + 20


# ------------------------------------------------------------------------------------------------ Black-Scholes
def _ncdf(x):
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def bs(S, K, T, sig, right):
    """Black-Scholes (r = 0). T in years. right 0 call / 1 put."""
    if T <= 0 or sig <= 0:
        return max(S - K, 0.0) if right == 0 else max(K - S, 0.0)
    v = sig * sqrt(T)
    d1 = (log(S / K) + 0.5 * v * v) / v
    d2 = d1 - v
    if right == 0:
        return S * _ncdf(d1) - K * _ncdf(d2)
    return K * _ncdf(-d2) - S * _ncdf(-d1)


def implied(price, S, K, T, right):
    """Implied volatility by bisection; NaN if the price is outside the no-arbitrage band."""
    intr = max(S - K, 0.0) if right == 0 else max(K - S, 0.0)
    if not (price > intr + 1e-6) or T <= 0:
        return np.nan
    lo, hi = 1e-4, 5.0
    if bs(S, K, T, hi, right) < price:
        return np.nan
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if bs(S, K, T, m, right) > price:
            hi = m
        else:
            lo = m
    return 0.5 * (lo + hi)


CLOCK = None     # None: calendar time (the first run); else TradingClock (Amendment A)


class TradingClock:
    """Amendment A: variance time = f (1 - g) + m sessions, / 252. f: share of today's session left to 15:30; m: sessions
    after today up to and including the expiry session; g: overnight share of a session's variance."""

    def __init__(self, sessions, g: float):
        import bisect
        self._b = bisect
        s = sorted(set(sessions))
        d = s[-1]
        while len(s) < len(sessions) + 60:                 # weekdays beyond the data, for contracts near its end
            d = date.fromordinal(d.toordinal() + 1)
            if d.weekday() < 5:
                s.append(d)
        self.ords = [x.toordinal() for x in s]
        self.g = float(g)

    def years(self, day: date, exp_day: date, minute: int) -> float:
        f = max(min((15 * 60 + 30 - minute) / 375.0, 1.0), 0.0)
        a = self._b.bisect_right(self.ords, day.toordinal())
        b = self._b.bisect_right(self.ords, exp_day.toordinal())
        m = max(b - a, 0)
        return max((f * (1.0 - self.g) + m) / 252.0, 1e-6)


def set_clock(clock):
    global CLOCK
    CLOCK = clock


def t_years(day: date, exp_day: date, minute: int) -> float:
    """Time to 15:30 on the expiry day, in years: calendar time (first run) or the trading clock (Amendment A)."""
    if CLOCK is not None:
        return CLOCK.years(day, exp_day, minute)
    return max(((exp_day - day).days + (15 * 60 + 30 - minute) / 1440.0) / 365.0, 1e-6)


class Calib:
    """k(DTE) = ATM implied / VIX by calendar days to expiry (1 - 8) and skew(x, side) = IV / ATM IV by moneyness x =
    ln(K / S) / (ATM IV sqrt(T)). Measured once on the real layer, 1 Apr - 31 Dec 2024 (PREREG section 2)."""

    def __init__(self, k: dict, skew_x: list, skew_put: list, skew_call: list):
        self.k = {int(a): float(b) for a, b in k.items()}
        self.sx, self.sp, self.sc = np.asarray(skew_x), np.asarray(skew_put), np.asarray(skew_call)

    def kf(self, dte_days: int, monthly: bool = False) -> float:
        if monthly and dte_days >= 9:                      # Amendment B: monthly buckets 9-15, 16-25, 26-35+
            b = 15 if dte_days <= 15 else (25 if dte_days <= 25 else 35)
            if b in self.k:
                return self.k[b]
        d = int(min(max(dte_days, 1), 8))
        while d not in self.k and d < 8:
            d += 1
        return self.k.get(d, float(np.median(list(self.k.values()))))

    def sigma(self, vix, S, K, T, dte_days, right, monthly=False):
        atm = vix / 100.0 * self.kf(dte_days, monthly)
        x = log(K / S) / (atm * sqrt(T))
        tab = self.sp if K < S else self.sc
        f = float(np.interp(x, self.sx, tab))
        return atm * f

    def to_json(self):
        return dict(k=self.k, skew_x=self.sx.tolist(), skew_put=self.sp.tolist(), skew_call=self.sc.tolist())


def calibrate(R, D_days_vix: dict, until=date(2024, 12, 31)) -> tuple[Calib, dict]:
    """Measure k and skew on the real layer up to `until`. VIX: the minute series where present, else the daily close of
    the previous session (D_days_vix: date -> previous close)."""
    ratios = {d: [] for d in range(0, 9)}
    pts = []    # (x, side, iv/atm)
    for i, day in enumerate(R.days):
        if day > until:
            break
        e = R.series(i)
        if e is None:
            continue
        ed = date.fromordinal(e)
        dte = (ed - day).days
        for row, minute in ((R_ENTRY, MIN_OPEN), (364, 15 * 60 + 19)):
            S = R.idx[i, 3, row]
            vx = R.vix[i, row] if np.isfinite(R.vix[i, row]) else D_days_vix.get(day, np.nan)
            if not (np.isfinite(S) and np.isfinite(vx)):
                continue
            T = t_years(day, ed, minute + 1)
            K0 = round(S / STEP) * STEP
            ivs = []
            for rt in (0, 1):
                p = R.path(i, e, rt, K0)
                if p is not None and np.isfinite(p[3, row]):
                    ivs.append(implied(p[3, row], S, K0, T, rt))
            ivs = [x for x in ivs if np.isfinite(x)]
            if len(ivs) < 2:
                continue
            atm = float(np.mean(ivs))
            ratios[min(dte, 8)].append(atm / (vx / 100.0))
            for j in range(-10, 11):
                K = K0 + j * STEP
                if j == 0:
                    continue
                rt = 1 if K < S else 0
                p = R.path(i, e, rt, K)
                if p is None or not np.isfinite(p[3, row]) or p[3, row] < 0.5:
                    continue
                iv = implied(p[3, row], S, K, T, rt)
                if np.isfinite(iv):
                    pts.append((log(K / S) / (atm * sqrt(T)), rt, iv / atm))
    k = {d: float(np.median(v)) for d, v in ratios.items() if len(v) >= 10}
    pts = np.array(pts)
    sx = np.arange(-4.0, 4.01, 0.5)
    sp, sc = [], []
    for x in sx:
        for side, out in ((1, sp), (0, sc)):
            m = (pts[:, 1] == side) & (np.abs(pts[:, 0] - x) <= 0.25)
            out.append(float(np.median(pts[m, 2])) if m.sum() >= 20 else np.nan)
    sp, sc = _fill(np.array(sp), sx, put=True), _fill(np.array(sc), sx, put=False)
    info = dict(n_ratio={d: len(v) for d, v in ratios.items()}, n_skew=int(len(pts)))
    return Calib(k, sx, sp, sc), info


def _fill(a, sx, put):
    """Fill missing skew bins: 1.0 at and across the money, else the nearest measured bin of the wing."""
    a = a.copy()
    if put:
        a[sx >= 0] = 1.0
    else:
        a[sx <= 0] = 1.0
    ok = np.isfinite(a)
    return np.interp(sx, sx[ok], a[ok])


# ------------------------------------------------------------------------------------------------ fills and charges
def ticks_proxy(day: date, k_off_steps: float) -> float:
    t = 1.0 if abs(k_off_steps) <= 3 else 2.0
    return t * (2.0 if day.year < 2016 else 1.0)


def ticks_real(v5_lots: float) -> float:
    return 1.0 if v5_lots >= 20 else (2.0 if v5_lots > 0 else 4.0)


def charges(buy: bool, px: float, qty: float, day: date) -> float:
    dn = np.array([(day - EPOCH).days])
    return float(COSTS.charge(buy, np.array([px]), np.array([qty]), dn, False)[0])


# ------------------------------------------------------------------------------------------------ the two layers
class ProxyMarket:
    """Prices from Black-Scholes on the daily bars. leg price at entry: index open, VIX(t-1); at 15:20: close, VIX(t)."""

    def __init__(self, D, calib: Calib, exp_dates, monthly=False):
        self.D, self.cal = D, calib
        self.exp_dates = exp_dates
        self.monthly = monthly

    def expiry_for(self, t: int, min_session_date: date | None = None, strictly_after=True):
        d = self.D.days[t]
        lo = d if min_session_date is None else min_session_date
        for e in self.exp_dates:
            if (e > d if strictly_after else e >= d) and e >= lo:
                return e
        return None

    def spot_entry(self, t):
        return self.D.o[t]

    def leg_entry(self, t, exp_d, rt, K):
        day = self.D.days[t]
        S = self.D.o[t]
        T = t_years(day, exp_d, MIN_OPEN)
        sig = self.cal.sigma(self.D.vix[t - 1], S, K, T, (exp_d - day).days, rt, self.monthly)
        return bs(S, K, T, sig, rt), 1.0

    def leg_mark(self, s, exp_d, rt, K):
        day = self.D.days[s]
        S = self.D.c[s]
        T = t_years(day, exp_d, MIN_EXIT)
        sig = self.cal.sigma(self.D.vix[s], S, K, T, (exp_d - day).days, rt, self.monthly)
        return bs(S, K, T, sig, rt), 1.0


class RealMarket:
    """Prices from the real minutes. Sessions are the daily calendar's indices; real day i maps through `pos`."""

    def __init__(self, D, R):
        self.D, self.R = D, R
        self.pos = {d: i for i, d in enumerate(R.days)}
        self.missing_exit = 0

    def ri(self, t):
        return self.pos.get(self.D.days[t])

    def expiry_for(self, t, min_session_date=None, strictly_after=True):
        i = self.ri(t)
        if i is None:
            return None
        e = self.R.series(i)
        if e is None:
            return None
        ed = date.fromordinal(e)
        if min_session_date is not None and ed < min_session_date:
            return None          # the next-week series is not in the data
        return ed

    def spot_entry(self, t):
        i = self.ri(t)
        if i is None:
            return np.nan
        x = self.R.idx[i, 0, R_ENTRY]
        return x if np.isfinite(x) else self.R.idx[i, 3, R_ENTRY - 1]

    def _px(self, i, exp_d, rt, K, row, qty):
        p = self.R.path(i, exp_d.toordinal(), rt, K)
        if p is None:
            return np.nan, 4.0, None
        for j in range(row, min(row + 3, p.shape[1])):
            if np.isfinite(p[0, j]) and p[0, j] > 0:
                v5 = np.nansum(p[4, max(j - 5, 0):j]) / qty
                return float(p[0, j]), ticks_real(v5), p
        return np.nan, 4.0, p

    def leg_entry(self, t, exp_d, rt, K):
        i = self.ri(t)
        if i is None:
            return np.nan, 4.0
        px, tk, _ = self._px(i, exp_d, rt, K, R_ENTRY, 65.0)
        return px, tk

    def leg_mark(self, s, exp_d, rt, K):
        i = self.ri(s)
        if i is not None:
            px, tk, p = self._px(i, exp_d, rt, K, R_EXIT, 65.0)
            if np.isfinite(px):
                return px, tk
        # missing (Amendment C): intrinsic value on the 15:20 index - no time value, priced against the buyer
        self.missing_exit += 1
        S = np.nan
        if i is not None:
            S = self.R.idx[i, 0, R_EXIT]
            if not np.isfinite(S):
                c = self.R.idx[i, 3, :R_EXIT]
                ok = np.nonzero(np.isfinite(c))[0]
                S = c[ok[-1]] if len(ok) else np.nan
        if not np.isfinite(S):
            S = self.D.c[s]
        return float(max(S - K, 0.0) if rt == 0 else max(K - S, 0.0)), 4.0


# ------------------------------------------------------------------------------------------------ one trade
def trade(M, D, t, legs_off, hold, stop, target, exp_rule="before", qty=65.0, proxy=True):
    """Simulate one trade on market M (ProxyMarket / RealMarket) and price it at 1x and 2x. legs_off: [(right, strike
    offset in steps)]. exp_rule 'before': contract = nearest expiry after t, exit by the session before its expiry session.
    exp_rule ('event', exit_session): contract = nearest expiry whose session is on / after exit_session; exit there.
    Stops and targets are judged on the raw 15:20 marks, so 1x and 2x price the same trade.
    Returns dict (net1x, net2x, ...) or None (no trade: no contract / no price)."""
    days = D.days
    S0 = M.spot_entry(t)
    if not np.isfinite(S0):
        return None
    atm = round(S0 / STEP) * STEP
    if exp_rule == "before":
        ed = M.expiry_for(t)
        if ed is None:
            return None
        cap = t
        while cap + 1 < len(days) and days[cap + 1] < ed:
            cap += 1
        last = min(t + hold - 1, cap)
    elif exp_rule[0] == "month":
        # Amendment B (F7): the near-month series, only when its expiry session is >= hold + 3 sessions after entry
        ed = M.expiry_for(t)
        if ed is None:
            return None
        import bisect
        n_after = bisect.bisect_right(days, ed) - (t + 1) if ed <= days[-1] else 10 ** 6
        if n_after < hold + 3:
            return None
        last = t + hold - 1
    else:
        xs = exp_rule[1]
        if xs >= len(days):
            return None
        ed = M.expiry_for(t, min_session_date=days[xs], strictly_after=True)
        if ed is None:
            return None
        last = xs
    if last >= len(days):
        return None
    legs = [(rt, atm + off * STEP) for rt, off in legs_off]
    q = qty * 25_000.0 / S0 if proxy else qty
    e_raw, e_tk = [], []
    for rt, K in legs:
        px, tk = M.leg_entry(t, ed, rt, K)
        if not (np.isfinite(px) and px > 0):
            return None
        if proxy:
            tk = ticks_proxy(days[t], (K - atm) / STEP)
            px = max(round(px / TICK) * TICK, TICK)
        e_raw.append(px)
        e_tk.append(tk)
    prem = sum(e_raw)
    miss0 = getattr(M, "missing_exit", 0)
    s = t
    while True:
        marks = []
        for rt, K in legs:
            px, tk = M.leg_mark(s, ed, rt, K)
            if proxy:
                tk = ticks_proxy(days[s], (K - atm) / STEP)
                px = max(round(px / TICK) * TICK, 0.0)
            marks.append((px, tk))
        val = sum(m[0] for m in marks)
        if stop is not None and val <= prem * (1 - stop):
            reason = "stop"
            break
        if target is not None and val >= prem * (1 + target):
            reason = "target"
            break
        if s >= last:
            reason = "time" if (exp_rule != "before" or s == t + hold - 1) else "expiry_cut"
            break
        s += 1
    out = dict(t=t, x=s, prem=prem * q, reason=reason, atm=atm, exp=ed, qty=q, val=val * q,
               raw_pnl=(val - prem) * q, miss=getattr(M, "missing_exit", 0) - miss0)
    for cost, (fb, fs, fst, tm) in SLIP.items():
        e_real = [round(px * fb, 2) + tm * tk * TICK for px, tk in zip(e_raw, e_tk)]
        if reason == "stop":
            x_real = [max(round(px * fst, 2) - 2 * tm * tk * TICK, 0.0) for px, tk in marks]
        else:
            x_real = [max(round(px * fs, 2) - tm * tk * TICK, 0.0) for px, tk in marks]
        gross = (sum(x_real) - sum(e_real)) * q
        ch = sum(charges(True, e, q, days[t]) for e in e_real) + \
            sum(charges(False, x, q, days[s]) for x in x_real if x > 0)
        out["net" + cost] = gross - ch
        out["ch" + cost] = ch
    return out
