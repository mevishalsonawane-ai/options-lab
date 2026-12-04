"""R222 pricing (PREREG.md): a hedged credit structure (2 or 4 legs) walked minute by minute on its legs' own option
minutes, the margin model, the order of the legs (wings first in, last out) and the dated charges per order and leg.

simulate() decides WHEN each leg leaves and why, on raw prices only (raw fills and minute closes), so 1x, 2x and the tail
stress price the very same trades; fills() then turns the raw prices into real fills at a cost level, and net() adds the
dated Zerodha charges of every order (obuy.costs.Costs("dated"), BSE rates for SENSEX). Pure numpy / numba.
Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
from numba import njit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(ROOT / "research"), str(ROOT)):
    if p not in sys.path:
        sys.path.append(p)
from obuy.costs import Costs  # noqa: E402

TICK = 0.05
N = 375
SQ = 360                    # 15:15's open: the time exit
CAP = 2000.0                # the daily loss cap (Rs)
# FB, FS, FST, tk (R218 / R186): 1x = SLIP1, 2x = SLIP2 (the primary)
SLIP = {"1x": (1.0005, 0.9995, 0.999, 1.0), "2x": (1.001, 0.999, 0.998, 2.0)}
TAIL = 1.5                  # tail stress: stop / cap exits' price impact and ticks x 1.5 (on the 2x prices)
R_NOFILL, R_NOCREDIT, R_TARGET, R_STOP, R_CAP, R_LEGSTOP, R_COMB, R_TIME = 0, 1, 2, 3, 4, 5, 6, 7
REASONS = {R_NOFILL: "no fill", R_NOCREDIT: "no credit", R_TARGET: "target", R_STOP: "stop", R_CAP: "daily cap",
           R_LEGSTOP: "leg stop", R_COMB: "combined stop", R_TIME: "time"}
BROKER_GST = 20.0 * 1.18    # the cap's estimate of an entry order's charges (brokerage with GST)
EPOCH = date(1970, 1, 1)
_COSTS = Costs("dated")


# ================================================================================================ the order of the legs
def orders(sgn) -> tuple[list, list]:
    """The legs' order (indices): entry = every long (wing) first, then the shorts; exit = every short bought back first,
    then the longs sold. No naked short at any point."""
    sgn = list(sgn)
    longs = [k for k, s in enumerate(sgn) if s > 0]
    shorts = [k for k, s in enumerate(sgn) if s < 0]
    return longs + shorts, shorts + longs


def naked_ever(sgn, grp, entry, exit_) -> bool:
    """True if, sending the orders in this sequence, a short is ever held on a side without its wing."""
    held = {}
    for seq, opening in ((entry, True), (exit_, False)):
        for k in seq:
            g = grp[k]
            lo, sh = held.get(g, (0, 0))
            if sgn[k] > 0:
                lo += 1 if opening else -1
            else:
                sh += 1 if opening else -1
            held[g] = (lo, sh)
            if sh > lo:
                return True
    return False


# ================================================================================================ the walk of one structure
@njit(cache=True)
def _vol_ticks(v, r, qty):
    s = 0.0
    for j in range(max(r - 4, 0), r + 1):
        if 0 <= j < v.shape[0] and v[j] == v[j]:
            s += v[j]
    lots = s / qty
    if lots >= 20.0:
        return 1.0
    if lots > 0.0:
        return 2.0
    return 4.0


@njit(cache=True)
def simulate(Pl, sgn, grp, isC, K, S, e, end, qty, tgt_f, stop_k, leg_f, comb_f, cap):
    """One structure. Pl (L, 5, R) its legs' O H L C V over the hold (sessions joined, 375 rows each); sgn +1 long / -1
    short; grp the side (0 call, 1 put); isC, K for intrinsic values; S (R,) the index closes; e the first row a fill may
    come from (decision row + 1); end the time-exit row (its open). Triggers (minute closes, raw prices): target MTM >=
    tgt_f x C; stop MTM <= -stop_k x C; per-leg stop (a short's close >= (1 + leg_f) x its raw fill: that side out);
    combined stop (the shorts' closes >= comb_f x their raw fills); daily cap (the day's MTM change x qty, less the entry
    orders' brokerage on the entry day, <= -cap). Each fires at the next minute's open.
    Returns: reason, ef (fill row), Eraw (L,), xrow (L,), Xraw (L,), xstop (L, 1 = stop / cap slippage), stale (L,)."""
    L = Pl.shape[0]
    R = Pl.shape[2]
    Eraw = np.full(L, np.nan)
    Xraw = np.full(L, np.nan)
    xrow = np.full(L, -1, np.int64)
    xstop = np.zeros(L, np.int64)
    stale = np.zeros(L, np.int64)
    ef = -1
    day0_end = min((e // N) * N + N, end)
    for j in range(e, min(e + 3, day0_end)):
        ok = True
        for k in range(L):
            o = Pl[k, 0, j]
            if not (o == o and o > 0):
                ok = False
                break
        if ok:
            ef = j
            break
    if ef < 0:
        return R_NOFILL, -1, Eraw, xrow, Xraw, xstop, stale
    C = 0.0
    short_e = 0.0
    for k in range(L):
        Eraw[k] = Pl[k, 0, ef]
        C -= sgn[k] * Eraw[k]
        if sgn[k] < 0:
            short_e += Eraw[k]
    if C <= 0.0:
        return R_NOCREDIT, ef, Eraw, xrow, Xraw, xstop, stale
    last = Eraw.copy()
    is_open = np.ones(L, np.bool_)
    closed_val = 0.0
    day_ref = 0.0
    entry_chg = L * BROKER_GST
    cur_day = ef // N
    mtm = 0.0
    reason = R_TIME
    pend_all = -1                  # row at which everything still open exits
    pend_stop = 0
    pend_grp = np.full(2, -1, np.int64)
    m = ef
    while m < end:
        # pending exits fill at this row's open
        if pend_all >= 0 and m >= pend_all:
            break
        for g in range(2):
            if pend_grp[g] >= 0 and m >= pend_grp[g]:
                for k in range(L):
                    if grp[k] == g and is_open[k]:
                        xr, px, st = _exit_px(Pl[k], m, R, sgn[k], last[k], isC[k], K[k], S)
                        xrow[k], Xraw[k], stale[k], xstop[k] = xr, px, st, 1
                        is_open[k] = False
                        closed_val += sgn[k] * (px - Eraw[k])
                pend_grp[g] = -1
        any_open = False
        for k in range(L):
            if is_open[k]:
                any_open = True
        if not any_open:
            reason = R_LEGSTOP
            return reason, ef, Eraw, xrow, Xraw, xstop, stale
        if m // N != cur_day:
            cur_day = m // N
            day_ref = mtm
            entry_chg = 0.0
        for k in range(L):
            c = Pl[k, 3, m]
            if c == c and c > 0:
                last[k] = c
        mtm = closed_val
        sh_now = 0.0
        for k in range(L):
            if is_open[k]:
                mtm += sgn[k] * (last[k] - Eraw[k])
                if sgn[k] < 0:
                    sh_now += last[k]
        if m + 1 < end:
            if (mtm - day_ref) * qty - entry_chg <= -cap:
                pend_all, pend_stop, reason = m + 1, 1, R_CAP
            elif tgt_f > 0 and mtm >= tgt_f * C:
                pend_all, pend_stop, reason = m + 1, 0, R_TARGET
            elif stop_k > 0 and mtm <= -stop_k * C:
                pend_all, pend_stop, reason = m + 1, 1, R_STOP
            elif comb_f > 0 and sh_now >= comb_f * short_e:
                pend_all, pend_stop, reason = m + 1, 1, R_COMB
            elif leg_f > 0:
                for k in range(L):
                    if is_open[k] and sgn[k] < 0 and last[k] >= (1.0 + leg_f) * Eraw[k]:
                        pend_grp[grp[k]] = m + 1
        m += 1
    if pend_all < 0:
        pend_all, pend_stop, reason = end, 0, R_TIME
    x = min(pend_all, R - 1)
    for k in range(L):
        if is_open[k]:
            xr, px, st = _exit_px(Pl[k], x, R, sgn[k], last[k], isC[k], K[k], S)
            xrow[k], Xraw[k], stale[k], xstop[k] = xr, px, st, pend_stop
    return reason, ef, Eraw, xrow, Xraw, xstop, stale


@njit(cache=True)
def _exit_px(P, x, R, s, last, isc, K, S):
    """The leg's raw exit price: the first traded open from row x within 4 rows; else (stale) a short at max(last close,
    intrinsic), a long at its intrinsic value, from the last index close at or before x."""
    for j in range(x, min(x + 4, R)):
        o = P[0, j]
        if o == o and o > 0:
            return j, o, 0
    sp = np.nan
    for j in range(min(x, R - 1), -1, -1):
        if S[j] == S[j]:
            sp = S[j]
            break
    intr = 0.0
    if sp == sp:
        intr = max(sp - K, 0.0) if isc else max(K - sp, 0.0)
    px = max(last, intr) if s < 0 else intr
    return x, px, 1


# ================================================================================================ fills and charges
def fills(Pl, sgn, ef, Eraw, xrow, Xraw, xstop, qty, cost: str, tail: bool = False):
    """Real entry and exit prices per leg at a cost level. Entry: a long (wing) buy at o x FB + tk x ticks x 0.05, a short
    sale at o x FS - tk x ticks x 0.05. Exit: a short's buy-back at X x FB (+ ticks), a long's sale at X x FS (- ticks); a
    stop / cap exit uses FST (2 - FST for a buy) and 2 x ticks; with tail, those impacts and ticks x 1.5."""
    fb, fs, fst, tk = SLIP[cost]
    L = len(sgn)
    re = np.zeros(L)
    rx = np.zeros(L)
    for k in range(L):
        v = Pl[k, 4]
        t_e = _vol_ticks(v, ef - 1, qty)
        if sgn[k] > 0:
            re[k] = round(Eraw[k] * fb, 2) + tk * t_e * TICK
        else:
            re[k] = max(round(Eraw[k] * fs, 2) - tk * t_e * TICK, 0.0)
        t_x = _vol_ticks(v, xrow[k] - 1, qty)
        if xstop[k]:
            imp, tt = 1.0 - fst, 2.0 * tk * t_x
            if tail:
                imp, tt = imp * TAIL, tt * TAIL
            bf, sf = 1.0 + imp, 1.0 - imp
        else:
            bf, sf, tt = fb, fs, tk * t_x
        if sgn[k] < 0:
            rx[k] = round(Xraw[k] * bf, 2) + tt * TICK
        else:
            rx[k] = max(round(Xraw[k] * sf, 2) - tt * TICK, 0.0)
    return re, rx


def charges(sgn, re, rx, qty, dn_e, dn_x, bse) -> float:
    """Every order's dated charges: per leg, its opening order (a buy for a wing, a sale for a short) and its closing
    order. STT falls on each sale (the shorts' opening sales, the wings' closing sales); stamp duty on each buy."""
    tot = 0.0
    for k, s in enumerate(sgn):
        buy_px, sell_px = (re[k], rx[k]) if s > 0 else (rx[k], re[k])
        dn_buy, dn_sell = (dn_e, dn_x) if s > 0 else (dn_x, dn_e)
        tot += float(_COSTS.charge(True, np.array([buy_px]), np.array([qty]), np.array([dn_buy]), bse)[0])
        tot += float(_COSTS.charge(False, np.array([sell_px]), np.array([qty]), np.array([dn_sell]), bse)[0])
    return tot


def net(sgn, re, rx, qty, dn_e, dn_x, bse) -> float:
    """Rupees: the credit taken less the cost to close, x quantity, less every order's charges."""
    gross = float(sum(s * (rx[k] - re[k]) for k, s in enumerate(sgn))) * qty     # long: rx - re; short: re - rx
    return gross - charges(sgn, re, rx, qty, dn_e, dn_x, bse)


# ================================================================================================ the margin model
ELM = 0.02                  # extreme loss margin, per short leg, of the index's notional
EXPIRY_ELM = 0.02           # SEBI's expiry-day add-on per short leg (from 20 Nov 2024)
EXPIRY_ADDON_FROM = date(2024, 11, 20)
TODAY = {"NIFTY": (65.0, 25144.3), "SENSEX": (20.0, 81592.45)}   # lot, the stores' last close (13 Nov 2026)
LIMIT = 50_000.0


def margin(spot: float, qty: float, n_short: int, widths, on_expiry: bool, d: date | None = None) -> float:
    """SPAN (the worst side's maximum loss: its wing width x quantity; a hedged side cannot lose more) plus ELM 2% of
    notional per short leg, plus the expiry-day 2% per short leg when the structure is held on its expiry day (from 20 Nov
    2024; `d` None = today's rules)."""
    span = max(widths) * qty if len(widths) else 0.0
    elm = ELM * spot * qty * n_short
    add = 0.0
    if on_expiry and (d is None or d >= EXPIRY_ADDON_FROM):
        add = EXPIRY_ELM * spot * qty * n_short
    return float(span + elm + add)


def margin_today(und: str, n_short: int, widths, on_expiry: bool) -> float:
    lot, spot = TODAY[und]
    return margin(spot, lot, n_short, widths, on_expiry, None)


def dn(ordinal: int) -> int:
    return int(ordinal - EPOCH.toordinal())
