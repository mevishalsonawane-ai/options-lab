"""R201 multi-leg option pricer (PREREG.md and its Amendment A). Pure numpy: no file, no network.

    price(legs, t, sq, kind, qty, day, bse, sm, ...)   one structure from one signal, every exit at once

A leg is a FIXED strike: its (5, 375) O H L C V minutes (R29's Opt.path layout, row m = 09:15 + m) and +1 (long) / -1
(short). Entry at the open of row e = t + 1. The position value each minute = the legs' signed closes. Stops are checked
on the closes of rows e .. exit row - 1 and fill at the next minute's open on every leg (so a gap fills at the gap price).

Fills are R29's (obuy Fills("liq"), research/hunt/r29/sim.py) applied per leg with that leg's own volume: a market order
+-5 bps rounded to the paisa, +- 1 / 2 / 4 half-spread ticks (by the leg's 5-minute volume in lots) x the spread multiple;
a stop exit 10 bps and twice the ticks. Charges are obuy Costs("dated") per order and leg (`charge1` is the same formula,
scalar; test_r201 checks it equals Costs.charge): STT on every sell, a short's entry included.

Reads: the volume of rows t-4..t (the entry spread), prints from row e-3 on for price fallbacks, and nothing at or after
the exit row except the exit row's open (test_r201's guard). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import math
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for _p in (ROOT, ROOT / "research"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))

from obuy import costs as OC  # noqa: E402  (R29's charge model; its dated rate tables are reused below)

N = 375
TICK = 0.05
SQ_NORMAL, SQ_EXPIRY = 360, 350            # 15:15 / 15:05 (the plan's square-off), at that row's open
LAST_ENTRY_ROW = 315                       # 14:30 (account walk)
BACK = 3                                   # a missing print may use the last one within 3 minutes
EXITS = {"E30": 30, "E60": 60, "EOD": None}
LONG_STOP = 0.30                           # S0 / S3: value <= 70% of the debit
SHORT_STOP = 1.5                           # S1: short's price >= 1.5 x the credit
CREDIT_STOP = 0.5                          # S2: loss >= 50% of the maximum loss
GAP_X = 1.5                                # a gap loss: raw loss > 1.5 x the planned stop loss
SEBI_EXPIRY_FROM = date(2024, 11, 20)
EPOCH = date(1970, 1, 1)


# ------------------------------------------------------------------------------------------------ fills and charges
def _r2(x: float) -> float:
    return float(np.round(x * 100.0) / 100.0)


def ticks(v, row: int, qty: float) -> float:
    """R29 sim._ticks(_v5): 1 / 2 / 4 ticks by the volume of rows row-4..row (finite ones) in lots."""
    w = np.asarray(v, float)[max(0, row - 4):row + 1]
    lots = float(np.nansum(w) / qty) if len(w) else 0.0
    return 1.0 if lots >= 20.0 else (2.0 if lots > 0.0 else 4.0)


def fill(px: float, buy: bool, tk: float, sm: float, stop: bool = False) -> float:
    """One leg's fill at a raw price: R29's market rule (5 bps, tk x sm ticks) or its stop rule (10 bps, 2 x tk x sm)."""
    bps = 0.0010 if stop else 0.0005
    n = tk * sm * (2.0 if stop else 1.0)
    if buy:
        return _r2(px * (1.0 + bps)) + n * TICK
    return max(_r2(px * (1.0 - bps)) - n * TICK, 0.0)


_RATES: dict = {}


def rates(day: date, bse: bool) -> tuple:
    """(STT on sells, exchange rate) in force on `day` (obuy Costs("dated")'s own tables)."""
    k = (day, bse)
    if k not in _RATES:
        dn = np.array([(day - EPOCH).days])
        stt = float(OC._rate(OC._STT, dn)[0])
        ex = float(OC._rate(OC._BSE, dn)[0]) if bse else float(OC._rate(OC._NSE, dn)[0]) + 0.000005
        _RATES[k] = (stt, ex)
    return _RATES[k]


def charge1(buy: bool, price: float, qty: float, day: date, bse: bool) -> float:
    """Costs("dated").charge for one order, scalar: brokerage 20 + STT on a sell + exchange + SEBI + stamp on a buy + GST."""
    v = price * abs(qty)
    if not v > 0:
        return 0.0
    stt, ex = rates(day, bse)
    b, s = (v, 0.0) if buy else (0.0, v)
    txn = (b + s) * ex
    sebi = (b + s) * (10.0 / 1_00_00_000)
    tot = 20.0 + s * stt + txn + sebi + b * 0.00003 + (20.0 + txn + sebi) * 0.18
    return float(np.round(tot, 2))


# ------------------------------------------------------------------------------------------------ margin
def margin(struct: str, qty: float, spot: float, day: date, expiry: bool, debit: float = 0.0, credit: float = 0.0,
           width: float = 0.0) -> float:
    """The plan's fixed approximations, rupees. debit / credit per unit at the fills; width in index points."""
    if struct in ("S0", "S3"):
        return debit * qty
    if struct == "S2":
        return width * qty - credit * qty + 0.005 * spot * qty
    if struct == "S1":
        r = 0.12 + (0.02 if (expiry and day >= SEBI_EXPIRY_FROM) else 0.0)
        return r * spot * qty
    raise ValueError(struct)


# ------------------------------------------------------------------------------------------------ prices with fallback
def _last_close(c, r: int, lo: int) -> float:
    """The last finite, positive close in rows lo..r (inclusive), else NaN."""
    for j in range(r, max(lo, 0) - 1, -1):
        x = c[j]
        if x == x and x > 0:
            return float(x)
    return float("nan")


def open_px(P, r: int) -> float:
    """A leg's price for an order at the open of row r: the open, else the last close in rows r-3..r-1."""
    if r < 0 or r >= P.shape[1]:
        return float("nan")
    x = P[0, r]
    if x == x and x > 0:
        return float(x)
    return _last_close(P[3], r - 1, r - BACK)


def close_path(P, a: int, b: int) -> np.ndarray:
    """Closes of rows a..b-1, each the row's close else the last close within the 3 rows before (NaN if none)."""
    c = np.asarray(P[3], float)
    idx = np.arange(len(c))
    ok = np.isfinite(c) & (c > 0)
    last = np.maximum.accumulate(np.where(ok, idx, -1))
    rows = idx[a:b]
    li = last[a:b]
    good = (li >= 0) & (rows - li <= BACK)
    out = np.full(len(rows), np.nan)
    out[good] = c[li[good]]
    return out


# ------------------------------------------------------------------------------------------------ the pricer
def price(legs, t: int, sq: int, kind: str, qty: float, day: date, bse: bool, sm: float, *, struct: str = "",
          width: float = 0.0, spot: float = float("nan"), expiry: bool = False, exits=EXITS, path: bool = False):
    """One structure entered at the open of row t + 1, priced under every exit in `exits`.

    legs: [(P, sign)], P (5, 375) O H L C V of a fixed strike, sign +1 long / -1 short.
    kind: "long" (S0 / S3: stop at value <= 70% of the debit), "short" (S1: one short leg, stop at its close >= 1.5 x
          the credit), "credit" (S2: short + long wing, stop at a loss >= 50% of (width - credit)).
    Returns None when unpriceable (a leg with no entry or exit price, or a non-positive debit / credit), else
    {exit: dict(net, gross, charges, margin, reason, exit_row, beyond, gap, entry=[fills], exit=[fills])} and, with
    path=True, "path": the per-minute position value (signed closes, per unit) of rows e .. sq-1."""
    e = t + 1
    if e >= sq:
        return None
    # entry fills
    fe, tk_e = [], []
    for P, s in legs:
        px = open_px(P, e)
        if not np.isfinite(px):
            return None
        tk = ticks(P[4], t, qty)
        tk_e.append(tk)
        fe.append(fill(px, s > 0, tk, sm))
    signs = np.array([s for _, s in legs], float)
    fe_a = np.array(fe)
    net_prem = float(np.dot(signs, fe_a))            # > 0: a debit paid; < 0: a credit received
    debit = net_prem if kind == "long" else 0.0
    credit = -net_prem if kind in ("short", "credit") else 0.0
    if kind == "long" and not debit > 0:
        return None
    if kind in ("short", "credit") and not credit > 0:
        return None
    if kind == "credit" and not width > credit:
        return None
    # the value path and the stop test on closes, rows e .. sq-1
    C = np.vstack([close_path(P, e, sq) for P, _ in legs])
    known = np.isfinite(C).all(axis=0)
    V = np.where(known, signs @ np.where(np.isfinite(C), C, 0.0), np.nan)
    if kind == "long":
        level = (1.0 - LONG_STOP) * debit
        trig = known & (V <= level + 1e-12)
        planned = LONG_STOP * debit
    elif kind == "short":
        k = int(np.flatnonzero(signs < 0)[0])
        level = SHORT_STOP * fe_a[k]
        trig = known & (C[k] >= level - 1e-12)
        planned = (SHORT_STOP - 1.0) * fe_a[k]
    elif kind == "credit":
        maxloss = width - credit
        level = credit + CREDIT_STOP * maxloss        # the cost to close (-V) at the stop
        trig = known & (-V - credit >= CREDIT_STOP * maxloss - 1e-12)
        planned = CREDIT_STOP * maxloss
    else:
        raise ValueError(kind)
    hits = np.flatnonzero(trig)                        # offsets from e
    out = {}
    for name, hold in exits.items():
        X = sq if hold is None else min(e + hold, sq)
        h = hits[hits < X - e]
        if len(h):
            r, why = e + int(h[0]) + 1, "stop"
        else:
            r, why = X, ("eod" if hold is None else ("time" if e + hold < sq else "sq"))
        stop = why == "stop"
        fx, raw = [], []
        for (P, s) in legs:
            px = open_px(P, r)
            if not np.isfinite(px):
                return None
            raw.append(px)
            fx.append(fill(px, s < 0, ticks(P[4], r - 1, qty), sm, stop=stop))
        fx_a, raw_a = np.array(fx), np.array(raw)
        gross = float(np.dot(signs, fx_a - fe_a) * qty)
        ch = 0.0
        for (P, s), a, b in zip(legs, fe, fx):
            ch += charge1(s > 0, a, qty, day, bse) + charge1(s < 0, b, qty, day, bse)
        v_raw = float(np.dot(signs, raw_a))
        beyond = gap = False
        if stop:
            if kind == "long":
                loss = debit - v_raw
                beyond = v_raw < level - 1e-12
            elif kind == "short":
                kk = int(np.flatnonzero(signs < 0)[0])
                loss = raw_a[kk] - fe_a[kk]
                beyond = raw_a[kk] > level + 1e-12
            else:
                loss = -v_raw - credit
                beyond = -v_raw > level + 1e-12
            gap = loss > GAP_X * planned + 1e-12
        mg = margin(struct or {"long": "S0", "short": "S1", "credit": "S2"}[kind], qty, spot, day, expiry,
                    debit=debit, credit=credit, width=width)
        out[name] = dict(net=gross - ch, gross=gross, charges=ch, margin=mg, reason=why, exit_row=r, beyond=bool(beyond),
                         gap=bool(gap), entry=fe, exit=fx)
    if path:
        out["path"] = V
    return out


def sq_row(expiry: bool) -> int:
    return SQ_EXPIRY if expiry else SQ_NORMAL


def t_one_sided_p(t: float, df: int) -> float:
    """P(T >= t) for Student's t with df degrees of freedom."""
    from scipy import stats
    if t is None or not math.isfinite(t) or df < 1:
        return float("nan")
    return float(stats.t.sf(t, df))
