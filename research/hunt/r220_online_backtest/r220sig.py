"""R220 signals (PREREG.md): the 109 testable R219 strategies, each read on the index (NIFTY / SENSEX), then the option is
bought (CE for up, PE for down). Lake context (India VIX, the chain's OI, ATM option volume) is a filter around an index
signal only, as the catalogue states for the proxies.

    STRATS[sid](ctx, p) -> Ev     p: one signal setting (the trimmed grid; a parameter missing from it at the first value
                                  of the full grid, as R219 says)

Each function's docstring is its operational rule (copied into PREREG.md). Common rules (PREREG): decisions at bar
closes (bars from 09:15), fills from the next minute; no decision after 14:30 (S009 / S010 / S104 excepted); "first"
means the day's first such entry. Index exits are 1-minute index closes at or beyond a level, or an indicator flip at a
later bar close; the option is sold at the next minute's open. Points quoted for NIFTY are x 3.3 on SENSEX.
Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import numpy as np

import r220ind as I
from r220ind import LAST, N, Ev, dec, row

STRATS: dict = {}
NOT_TESTABLE = ("S017", "S018", "S097", "S100")


def strat(sid):
    def deco(f):
        STRATS[sid] = f
        return f
    return deco


def _nan(shape):
    return np.full(shape, np.nan)


def _col(a, nb):
    return np.repeat(np.asarray(a, float)[:, None], nb, 1)


def _lvl_exit(e, long_stop, short_stop, long_tgt=None, short_tgt=None):
    """Per-entry stop / target levels picked by side from per-entry arrays."""
    s = np.where(e["side"] > 0, long_stop, short_stop)
    if long_tgt is None:
        return s, None
    return s, np.where(e["side"] > 0, long_tgt, short_tgt)


def _range_break(ctx, r0, r1, tf, lo, hi, first="day", day_ok=None, long_ok=None, short_ok=None):
    """Bars of tf closing above the high / below the low of minute rows r0..r1, decided after r1."""
    hh, ll = ctx.range_hl(r0, r1)
    B = ctx.bars(tf)
    L = B.c > hh[:, None]
    S = B.c < ll[:, None]
    if long_ok is not None:
        L &= long_ok
    if short_ok is not None:
        S &= short_ok
    e = I.from_bars(B, L, S, lo=max(lo, r1 + 1), hi=hi, first=first, day_ok=day_ok,
                    extra=dict(rh=_col(hh, B.nb), rl=_col(ll, B.nb)))
    return e, B


# ================================================================================================ opening range
@strat("S001")
def s001(ctx, p):
    """Opening range of or_min minutes (09:15 on); the day's first 5-minute close above its high (CE) or below its low (PE),
    decided up to 11:30. index_exit or_opposite: a 1-minute close beyond the range's other side."""
    n = p["or_min"]
    ok = None
    if p.get("max_or_pct"):
        hh, ll = ctx.range_hl(0, n - 1)
        ok = (hh - ll) / ctx.dO * 100 <= p["max_or_pct"]
    e, B = _range_break(ctx, 0, n - 1, p["confirm_tf"], 0, dec(p["last_entry"]), day_ok=ok)
    if p["index_exit"] == "or_opposite":
        I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])
    elif p["index_exit"] == "or_mid":
        I.exits(ctx, e, stop=(e["rl"] + e["rh"]) / 2)
    return e


@strat("S002")
def s002(ctx, p):
    """First 5-minute candle's high / low; the first 5-minute close beyond it from 09:20 to last_entry (one trade a day).
    Index stop: the candle's other side; rr 1: index target one risk (entry close to that side) beyond the entry."""
    e, B = _range_break(ctx, 0, 4, 5, 0, dec(p["last_entry"]))
    st = _lvl_exit(e, e["rl"], e["rh"])[0]
    c = ctx.C[e["i"], e["t"]]
    tg = c + p["rr"] * (c - st) if p.get("rr") else None
    return I.exits(ctx, e, stop=st, tgt=tg)


@strat("S003")
def s003(ctx, p):
    """The 09:15-09:19 high / low marked at 09:20; the first 1-minute touch beyond it (break_on 'touch': the minute's
    high above / low below) up to entry_deadline_min after 09:20. skip_gap_pts_nifty: no trade when the open gaps more
    than that from the previous close. Index stop: the range's other side."""
    hh, ll = ctx.range_hl(0, 4)
    ok = np.ones(ctx.nd, bool)
    if p.get("skip_gap_pts_nifty"):
        ok = ~(np.abs(ctx.dO - ctx.pC) > p["skip_gap_pts_nifty"] * ctx.pts)
    hi = row("09:20") + p["entry_deadline_min"] - 1
    if p["break_on"] == "touch":
        L, S = ctx.H > hh[:, None], ctx.L < ll[:, None]
    else:
        L, S = ctx.C > hh[:, None], ctx.C < ll[:, None]
    e = I.from_minutes(ctx, L, S, lo=5, hi=hi, first="day", day_ok=ok,
                       extra=dict(rh=_col(hh, N), rl=_col(ll, N)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


@strat("S004")
def s004(ctx, p):
    """First-hour (09:15-10:14) high / low; the first 5-minute close beyond it after 10:15 that passes the filters:
    ema_filter: EMA20 > EMA50 (5-min) for CE, < for PE; rsi_guard: RSI14 (5-min) <= 70 for CE, >= 30 for PE. Index stop:
    the first hour's other side."""
    B = ctx.bars(5)
    lo_ok, sh_ok = np.ones(B.shape, bool), np.ones(B.shape, bool)
    if p["ema_filter"]:
        e20, e50 = B.grid(I.ema(B.fc, 20)), B.grid(I.ema(B.fc, 50))
        lo_ok &= e20 > e50
        sh_ok &= e20 < e50
    if p["rsi_guard"]:
        r = B.grid(I.rsi(B.fc, 14))
        lo_ok &= r <= 70
        sh_ok &= r >= 30
    e, _ = _range_break(ctx, 0, p["or_min"] - 1, 5, 0, LAST, long_ok=lo_ok, short_ok=sh_ok)
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


@strat("S005")
def s005(ctx, p):
    """Failed opening-range break: after the or_min range, once a 1-minute high has gone above the range high, the first
    5-minute close back inside (below the high) buys PE; mirror for the low (CE). First a day. Index stop: a close
    beyond the failed break's extreme so far; time stop time_stop_min after the fill."""
    n = p["or_min"]
    hh, ll = ctx.range_hl(0, n - 1)
    B = ctx.bars(5)
    after = np.zeros(N, bool)
    after[n:] = True
    pokeH = np.where(after[None, :], ctx.runH, np.nan)          # the running high from 09:15 (includes the range)
    pokeL = np.where(after[None, :], ctx.runL, np.nan)
    ph = pokeH[:, B.end]
    pl = pokeL[:, B.end]
    upped = ph > hh[:, None]
    downed = pl < ll[:, None]
    ok_min = None
    if p.get("min_or_pct"):
        ok_min = (hh - ll) / ctx.dO * 100 >= p["min_or_pct"]
    S = upped & (B.c < hh[:, None])
    L = downed & (B.c > ll[:, None])
    e = I.from_bars(B, L, S, lo=n + 4, hi=LAST, first="day", day_ok=ok_min, extra=dict(ph=ph, pl=pl))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["pl"], e["ph"])[0], tstop=p["time_stop_min"])


@strat("S006")
def s006(ctx, p):
    """First candle of first_tf minutes: green -> CE when a later 1-minute low reaches its 50% level (retrace), red -> PE
    when a high reaches it. First a day, to 14:30. Index stop: the candle's far end (its low for CE, high for PE)."""
    n = p["first_tf"]
    hh, ll = ctx.range_hl(0, n - 1)
    op = ctx.dO
    cl = ctx.C[:, n - 1]
    mid = ll + p["retrace"] * (hh - ll)
    green, red = cl > op, cl < op
    L = green[:, None] & (ctx.L <= mid[:, None])
    S = red[:, None] & (ctx.H >= mid[:, None])
    e = I.from_minutes(ctx, L, S, lo=n, hi=LAST, first="day", extra=dict(rh=_col(hh, N), rl=_col(ll, N)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


@strat("S007")
def s007(ctx, p):
    """Open = low (CE) / open = high (PE) at check_time, within tol_pct % of the open. Index stop / target
    index_sl_tp_pct (0.25% / 0.5% from the decision close)."""
    t = dec(p["check_time"])
    op = ctx.dO
    tol = op * p["tol_pct"] / 100
    lo_ = ctx.runL[:, t]
    hi_ = ctx.runH[:, t]
    L = np.zeros((ctx.nd, N), bool)
    S = np.zeros((ctx.nd, N), bool)
    L[:, t] = (op - lo_) <= tol
    S[:, t] = (hi_ - op) <= tol
    e = I.from_minutes(ctx, L, S, lo=t, hi=t, first="day")
    sl = p.get("index_sl_tp_pct")
    if sl:
        c = ctx.C[e["i"], e["t"]]
        I.exits(ctx, e, stop=c * (1 - e["side"] * sl[0] / 100), tgt=c * (1 + e["side"] * sl[1] / 100))
    return e


@strat("S008")
def s008(ctx, p):
    """Gap-confirmed ORB (GIFT gap proxy: the index's own open gap): the open is >= gap_min_pct % above the previous
    close AND above the previous day's high (CE side only), or the mirror (PE). Then the first 5-minute close beyond the
    or_min range on that side, 09:30-13:30. Index stop: the range's other side; clock exit 13:30."""
    g = (ctx.dO / ctx.pC - 1) * 100
    up = (g >= p["gap_min_pct"]) & (ctx.dO > ctx.pH)
    dn = (g <= -p["gap_min_pct"]) & (ctx.dO < ctx.pL)
    B = ctx.bars(5)
    e, _ = _range_break(ctx, 0, p["or_min"] - 1, 5, 0, dec("13:30"), long_ok=_col(up, B.nb) > 0,
                        short_ok=_col(dn, B.nb) > 0)
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0], xtime=row("13:30"))


# ================================================================================================ time of day
@strat("S009")
def s009(ctx, p):
    """Last-hour breakout (entries allowed after 14:30, PREREG exception): from `start` to 15:05, two 5-minute closes in a
    row above the TWAP proxy and above the 09:15-09:29 range high, with RSI14 (5-min) >= 60 -> CE; mirror (below, RSI <=
    40) -> PE. First a day. Index exit: a 5-minute close back across the TWAP. Square-off 15:15."""
    B = ctx.bars(5)
    hh, ll = ctx.range_hl(0, 14)
    vw = ctx.twap[:, B.end]
    r = B.grid(I.rsi(B.fc, 14))
    hi_lv, lo_lv = p["rsi_lv"]
    a = (B.c > vw) & (B.c > hh[:, None])
    b = (B.c < vw) & (B.c < ll[:, None])
    L = a & (B.prev(a.astype(float)) > 0.5) & (r >= hi_lv)
    S = b & (B.prev(b.astype(float)) > 0.5) & (r <= lo_lv)
    e = I.from_bars(B, L, S, lo=dec(p["start"]), hi=dec("15:05"), first="day")
    e.late = True
    return I.exits(ctx, e, flip=(B.c < vw, B.c > vw), B=B)


@strat("S010")
def s010(ctx, p):
    """3 PM breakout (entries after 14:30 allowed, PREREG exception): range = 1-minute high / low from range_from to the
    start time; the first strong 5-minute close (body >= 50% of the bar's range) beyond it from start to 15:10. Index
    stop: the range's other side. Square-off 15:15."""
    r0, r1 = row(p["range_from"]), dec(p["start"])
    e, B = _range_break(ctx, r0, r1, 5, 0, dec("15:10"),
                        long_ok=(ctx.bars(5).c - ctx.bars(5).o) >= 0.5 * (ctx.bars(5).h - ctx.bars(5).l),
                        short_ok=(ctx.bars(5).o - ctx.bars(5).c) >= 0.5 * (ctx.bars(5).h - ctx.bars(5).l))
    e.late = True
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


@strat("S011")
def s011(ctx, p):
    """Lunch range (range_win, 11:30-12:29 1-minute high / low); morning trend = the 12:30 close against the day's open;
    the first 5-minute close beyond the range in the trend's direction, 12:30-14:30. Index stop: the range's other side."""
    a, b = p["range_win"]
    r0, r1 = row(a), dec(b)
    up = ctx.C[:, r1] > ctx.dO
    dn = ctx.C[:, r1] < ctx.dO
    B = ctx.bars(5)
    e, _ = _range_break(ctx, r0, r1, 5, 0, LAST, long_ok=_col(up, B.nb) > 0, short_ok=_col(dn, B.nb) > 0)
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


# ================================================================================================ gaps and calendar
@strat("S012")
def s012(ctx, p):
    """Gap and go: open gap >= gap_pct % (up: CE side). The gap holds: every 1-minute low from 09:20 to hold_min after
    09:15 stays above the first 5-minute candle's low (mirror: highs below its high). Then the first 5-minute close
    beyond the first 15 minutes' extreme, to 11:00. Index stop: the first candle's other side."""
    g = (ctx.dO / ctx.pC - 1) * 100
    h5, l5 = ctx.range_hl(0, 4)
    hm = p["hold_min"]
    hl_, ll_ = ctx.range_hl(5, hm - 1)
    up = (g >= p["gap_pct"]) & (ll_ > l5)
    dn = (g <= -p["gap_pct"]) & (hl_ < h5)
    h15, l15 = ctx.range_hl(0, 14)
    B = ctx.bars(5)
    L = up[:, None] & (B.c > h15[:, None])
    S = dn[:, None] & (B.c < l15[:, None])
    e = I.from_bars(B, L, S, lo=max(hm - 1, 14), hi=dec("11:00"), first="day",
                    extra=dict(h5=_col(h5, B.nb), l5=_col(l5, B.nb)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["l5"], e["h5"])[0])


@strat("S013")
def s013(ctx, p):
    """Gap fade: |open - previous close| >= gap_pts_nifty points; after 09:30, the first 15-minute close below the first
    15 minutes' low (gap up -> PE) or above their high (gap down -> CE), to 11:30. Index target: the previous close;
    index stop: 20 points beyond the open."""
    gp = ctx.dO - ctx.pC
    thr = p["gap_pts_nifty"] * ctx.pts
    h15, l15 = ctx.range_hl(0, 14)
    B = ctx.bars(15)
    S = (gp >= thr)[:, None] & (B.c < l15[:, None])
    L = (gp <= -thr)[:, None] & (B.c > h15[:, None])
    e = I.from_bars(B, L, S, lo=29, hi=dec("11:30"), first="day")
    op, pc = ctx.dO[e["i"]], ctx.pC[e["i"]]
    st = op - e["side"] * 20 * ctx.pts
    return I.exits(ctx, e, stop=st, tgt=pc)


@strat("S014")
def s014(ctx, p):
    """Gap-up short: open >= gap_pct % above the previous close; the first 15-minute close below the first 15 minutes'
    low, 09:30-11:00 -> PE only. Index stop: the day's high so far."""
    g = (ctx.dO / ctx.pC - 1) * 100
    _, l15 = ctx.range_hl(0, 14)
    B = ctx.bars(15)
    S = (g >= p["gap_pct"])[:, None] & (B.c < l15[:, None])
    e = I.from_bars(B, np.zeros(B.shape, bool), S, lo=29, hi=dec("11:00"), first="day")
    return I.exits(ctx, e, stop=ctx.runH[e["i"], e["t"]])


@strat("S015")
def s015(ctx, p):
    """Gap-down buy: open >= gap_pct % below the previous close; the first 15-minute close above the first 15 minutes'
    high, 09:30-11:00 -> CE only. Index stop: the day's low so far."""
    g = (ctx.dO / ctx.pC - 1) * 100
    h15, _ = ctx.range_hl(0, 14)
    B = ctx.bars(15)
    L = (g <= -p["gap_pct"])[:, None] & (B.c > h15[:, None])
    e = I.from_bars(B, L, np.zeros(B.shape, bool), lo=29, hi=dec("11:00"), first="day")
    return I.exits(ctx, e, stop=ctx.runL[e["i"], e["t"]])


@strat("S016")
def s016(ctx, p):
    """Monday reversal: today Monday, the previous session a Friday that moved >= fri_move_pct % (close to close).
    need_gap_against: Monday's open gaps against Friday's move. Friday up -> PE on the first 15-minute close below the
    09:15-09:29 low with RSI14 (15-min) falling; Friday down -> CE mirror. 09:30-12:30. Index stop: the range's other
    side."""
    prev_move = np.full(ctx.nd, np.nan)
    prev_move[1:] = (ctx.dC[1:] / ctx.dC[:-1] - 1) * 100
    pm = I._shift1(prev_move)          # the previous session's move (its close vs the one before)
    mon = (ctx.wd == 0) & (ctx.pwd == 4)
    up = mon & (pm >= p["fri_move_pct"])
    dn = mon & (pm <= -p["fri_move_pct"])
    if p["need_gap_against"]:
        up &= ctx.dO < ctx.pC
        dn &= ctx.dO > ctx.pC
    B = ctx.bars(15)
    r = B.grid(I.rsi(B.fc, 14))
    rp = B.prev(r)
    h15, l15 = ctx.range_hl(0, 14)
    S = up[:, None] & (B.c < l15[:, None]) & (r < rp)
    L = dn[:, None] & (B.c > h15[:, None]) & (r > rp)
    e = I.from_bars(B, L, S, lo=29, hi=dec("12:30"), first="day",
                    extra=dict(rh=_col(h15, B.nb), rl=_col(l15, B.nb)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["rl"], e["rh"])[0])


# ================================================================================================ pivots and levels
def _cpr(ctx):
    P = (ctx.pH + ctx.pL + ctx.pC) / 3
    BC = (ctx.pH + ctx.pL) / 2
    TC = 2 * P - BC
    return P, np.fmax(TC, BC), np.fmin(TC, BC)


@strat("S019")
def s019(ctx, p):
    """CPR from yesterday's H L C (P, BC = (H+L)/2, TC = 2P - BC). Narrow day: (top - bottom) / P <= cpr_width_max_pct %
    (null: any day). The first 5-minute close above the top (CE) or below the bottom (PE), first per side, 09:20-14:30.
    Index stop: the CPR's other side."""
    P, top, bot = _cpr(ctx)
    ok = np.ones(ctx.nd, bool)
    if p.get("cpr_width_max_pct"):
        ok = (top - bot) / P * 100 <= p["cpr_width_max_pct"]
    B = ctx.bars(5)
    e = I.from_bars(B, B.c > top[:, None], B.c < bot[:, None], lo=4, hi=LAST, first="side", day_ok=ok)
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, bot[e["i"]], top[e["i"]]))


@strat("S020")
def s020(ctx, p):
    """CPR pullback: open above the CPR top -> CE on a 5-minute bar whose low touches the top and closes above it; open
    below the bottom -> PE mirror. need_pivot_rising: today's P above yesterday's (CE) / below (PE). First a day,
    09:20-13:00. Index stop: a close beyond the CPR's other side."""
    P, top, bot = _cpr(ctx)
    pP = I._shift1(P)
    upd = ctx.dO > top
    dnd = ctx.dO < bot
    if p["need_pivot_rising"]:
        upd &= P > pP
        dnd &= P < pP
    B = ctx.bars(p["tf"])
    L = upd[:, None] & (B.l <= top[:, None]) & (B.c > top[:, None])
    S = dnd[:, None] & (B.h >= bot[:, None]) & (B.c < bot[:, None])
    e = I.from_bars(B, L, S, lo=4, hi=dec("13:00"), first="day")
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, bot[e["i"]], top[e["i"]]))


def _cam(ctx):
    R = ctx.pH - ctx.pL
    c = ctx.pC
    return c + R * 1.1 / 4, c - R * 1.1 / 4, c + R * 1.1 / 2, c - R * 1.1 / 2


@strat("S021")
def s021(ctx, p):
    """Camarilla H3 / L3 reversal (yesterday's H L C): open between L3 and H3; a tf bar whose high reaches H3 and closes
    below it -> PE; low reaches L3 and closes above -> CE. First per side, 09:30-14:30. Index stop: a close beyond H4
    (PE) / L4 (CE)."""
    H3, L3, H4, L4 = _cam(ctx)
    ok = (ctx.dO > L3) & (ctx.dO < H3)
    B = ctx.bars(p["tf"])
    S = (B.h >= H3[:, None]) & (B.c < H3[:, None])
    L = (B.l <= L3[:, None]) & (B.c > L3[:, None])
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, first="side", day_ok=ok)
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, L4[e["i"]], H4[e["i"]]))


@strat("S022")
def s022(ctx, p):
    """Camarilla H4 / L4 breakout: a tf close crossing above H4 -> CE, below L4 -> PE, first per side, 09:20-14:30. Index
    exit: back inside H3 / L3 (a close below H3 for CE, above L3 for PE)."""
    H3, L3, H4, L4 = _cam(ctx)
    B = ctx.bars(p["tf"])
    L = (B.c > H4[:, None]) & (B.prev(B.c) <= H4[:, None])
    S = (B.c < L4[:, None]) & (B.prev(B.c) >= L4[:, None])
    e = I.from_bars(B, L, S, lo=4, hi=LAST, first="side")
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, H3[e["i"]], L3[e["i"]]))


def _piv(ctx):
    P = (ctx.pH + ctx.pL + ctx.pC) / 3
    return P, 2 * P - ctx.pL, 2 * P - ctx.pH


@strat("S023")
def s023(ctx, p):
    """Standard pivot R1 / S1 break: n_closes 5-minute closes in a row above R1 (the n-th, after a close not above) ->
    CE; below S1 -> PE. First per side, 09:20-14:30. Index exit: a close back at the pivot P."""
    P, R1, S1 = _piv(ctx)
    B = ctx.bars(5)
    k = p["n_closes"]
    a = B.c > R1[:, None]
    b = B.c < S1[:, None]
    L, S = a.copy(), b.copy()
    for j in range(1, k):
        L &= B.prev(a.astype(float), j) > 0.5
        S &= B.prev(b.astype(float), j) > 0.5
    L &= ~(B.prev(a.astype(float), k) > 0.5)
    S &= ~(B.prev(b.astype(float), k) > 0.5)
    e = I.from_bars(B, L, S, lo=4, hi=LAST, first="side")
    return I.exits(ctx, e, stop=P[e["i"]])


@strat("S024")
def s024(ctx, p):
    """Pivot bounce: a 5-minute bar that opens above P or S1, dips to within touch_tol_pct % of it and closes above ->
    CE; opens below P or R1, reaches within tol and closes below -> PE. 09:30-14:30. Index stop: a close beyond the level
    by the tolerance."""
    P, R1, S1 = _piv(ctx)
    B = ctx.bars(5)
    tol = p["touch_tol_pct"] / 100
    Ls, Ss, lvL, lvS = [], [], _nan(B.shape), _nan(B.shape)
    L = np.zeros(B.shape, bool)
    S = np.zeros(B.shape, bool)
    for lv in (P, S1):
        x = lv[:, None]
        m = (B.o > x) & (B.l <= x * (1 + tol)) & (B.c > x) & ~L
        lvL = np.where(m, x * (1 - tol), lvL)
        L |= m
    for lv in (P, R1):
        x = lv[:, None]
        m = (B.o < x) & (B.h >= x * (1 - tol)) & (B.c < x) & ~S
        lvS = np.where(m, x * (1 + tol), lvS)
        S |= m
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(sl=lvL, ss=lvS))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["sl"], e["ss"])[0])


@strat("S025")
def s025(ctx, p):
    """Previous-day high / low break: a tf close crossing above PDH (1 + buffer) -> CE, below PDL -> PE (first per side,
    09:20-14:30). need_retest: instead, after that break, the first later bar whose low comes back to PDH and closes
    above it (mirror). Index stop: the breakout (or retest) bar's low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    up = ctx.pH * (1 + p["buffer_pct"] / 100)
    dn = ctx.pL * (1 - p["buffer_pct"] / 100)
    brk_u = (B.c > up[:, None]) & (B.prev(B.c) <= up[:, None])
    brk_d = (B.c < dn[:, None]) & (B.prev(B.c) >= dn[:, None])
    if p["need_retest"]:
        seen_u = np.cumsum(brk_u, 1) > 0
        seen_d = np.cumsum(brk_d, 1) > 0
        pu = np.zeros_like(seen_u)
        pu[:, 1:] = seen_u[:, :-1]
        pd_ = np.zeros_like(seen_d)
        pd_[:, 1:] = seen_d[:, :-1]
        L = pu & (B.l <= up[:, None]) & (B.c > up[:, None])
        S = pd_ & (B.h >= dn[:, None]) & (B.c < dn[:, None])
    else:
        L, S = brk_u, brk_d
    e = I.from_bars(B, L, S, lo=4, hi=LAST, first="side", extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S026")
def s026(ctx, p):
    """Previous close cross: a tf close above the previous close after a close below it -> CE (mirror PE); first a day,
    09:30-13:30. Index stop: the day's low so far (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    pc = ctx.pC[:, None]
    L = (B.c > pc) & (B.prev(B.c) < pc)
    S = (B.c < pc) & (B.prev(B.c) > pc)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=dec("13:30"), first="day" if p["first_only"] else "all")
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, ctx.runL[e["i"], e["t"]], ctx.runH[e["i"], e["t"]]))


@strat("S027")
def s027(ctx, p):
    """Fibonacci retracement on tf bars: over the previous swing_lookback_bars bars, an up swing (its high after its low,
    size >= 0.25% of price); the current bar's low reaches the `level` retracement and it closes green above it -> CE;
    a down swing mirrored -> PE. 09:30-14:30. Index stop: beyond the 78.6% retracement."""
    B = ctx.bars(p["tf"])
    n = p["swing_lookback_bars"]
    from numpy.lib.stride_tricks import sliding_window_view as sw
    fh, fl = B.fh, B.fl
    hh = I.shift(I.rmax(fh, n))
    ll = I.shift(I.rmin(fl, n))
    pad_h = np.r_[np.full(n, np.nan), fh]
    pad_l = np.r_[np.full(n, np.nan), fl]
    wh = sw(pad_h, n)[:len(fh)]          # bars i-n .. i-1
    wl = sw(pad_l, n)[:len(fl)]
    ah = np.argmax(np.nan_to_num(wh, nan=-1e18), 1)
    al = np.argmin(np.nan_to_num(wl, nan=1e18), 1)
    upsw = (ah > al) & ((hh - ll) / ll >= 0.0025)
    dnsw = (al > ah) & ((hh - ll) / ll >= 0.0025)
    lv = p["level"]
    lvu = hh - lv * (hh - ll)
    lvd = ll + lv * (hh - ll)
    c, o, h, l = B.fc, B.fo, B.fh, B.fl
    L = upsw & (l <= lvu) & (c > lvu) & (c > o)
    S = dnsw & (h >= lvd) & (c < lvd) & (c < o)
    stL = hh - 0.786 * (hh - ll)
    stS = ll + 0.786 * (hh - ll)
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=dec("09:30"), hi=LAST, extra=dict(a=B.grid(stL), lb=B.grid(stS)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["a"], e["lb"])[0])


@strat("S028")
def s028(ctx, p):
    """Fibonacci of the first hour (09:15-10:14): first hour up (10:14 close above the open) -> CE on the first 5-minute
    bar after 10:15 whose low reaches the `level` retracement and closes above it; down -> PE mirror. First a day.
    Index stop: the next Fibonacci level (61.8% for 38.2%, 78.6% for 61.8%)."""
    hh, ll = ctx.range_hl(0, 59)
    up = ctx.C[:, 59] > ctx.dO
    dn = ctx.C[:, 59] < ctx.dO
    lv = p["level"]
    nxt = 0.618 if lv < 0.5 else 0.786
    B = ctx.bars(5)
    a = (hh - lv * (hh - ll))[:, None]
    b = (ll + lv * (hh - ll))[:, None]
    L = up[:, None] & (B.l <= a) & (B.c > a)
    S = dn[:, None] & (B.h >= b) & (B.c < b)
    e = I.from_bars(B, L, S, lo=64, hi=LAST, first="day")
    i = e["i"]
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, hh[i] - nxt * (hh[i] - ll[i]), ll[i] + nxt * (hh[i] - ll[i])))


def _engulf(B):
    o, c = B.o, B.c
    po, pc = B.prev(o), B.prev(c)
    bull = (c > o) & (pc < po) & (c >= po) & (o <= pc)
    bear = (c < o) & (pc > po) & (c <= po) & (o >= pc)
    return bull, bear


@strat("S029")
def s029(ctx, p):
    """Support / resistance flip (5-min): R = highest high of bars b-lookback .. b-6; some close in b-5 .. b-1 above R
    (broken); bar b's low comes back to within 0.05% of R, it is a bullish engulfing and closes above R -> CE. Mirror
    with the lowest low (PE). 09:30-14:30. Index stop: the reversal candle's low (CE) / high (PE)."""
    B = ctx.bars(5)
    n = p["lookback_bars"]
    R = I.shift(I.rmax(B.fh, n - 5), 6)
    S_ = I.shift(I.rmin(B.fl, n - 5), 6)
    mc = I.shift(I.rmax(B.fc, 5))
    nc = I.shift(I.rmin(B.fc, 5))
    bull, bear = _engulf(B)
    L = B.grid((mc > R) & (B.fl <= R * 1.0005) & (B.fc > R)) & bull
    S = B.grid((nc < S_) & (B.fh >= S_ * 0.9995) & (B.fc < S_)) & bear
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S030")
def s030(ctx, p):
    """Round number: a 5-minute close crossing a multiple of step (NIFTY step_nifty; SENSEX 500 for 100 and 2,000 for
    500) upward -> CE, downward -> PE. 09:30-14:30. Index exit: a close back across that level."""
    st = p["step_nifty"] if ctx.und == "NIFTY" else {100: 500, 500: 2000}[p["step_nifty"]]
    B = ctx.bars(5)
    c, pc = B.c, B.prev(B.c)
    ku = np.floor(c / st) * st
    kd = np.ceil(c / st) * st
    L = (pc < ku) & (c >= ku)
    S = (pc > kd) & (c <= kd)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(ku=ku, kd=kd))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["ku"] - 1e-6, e["kd"] + 1e-6)[0])


# ================================================================================================ trend indicators
def _st(B, n, mult, src=None):
    if src is None:
        h, l, c = B.fh, B.fl, B.fc
    else:
        h, l, c = src
    d, line = I.supertrend(h, l, c, I.atr(h, l, c, n), float(mult))
    return B.grid(d), B.grid(line)


@strat("S031")
def s031(ctx, p):
    """Supertrend(atr_len, mult) on tf bars: every direction change at a bar close after wait_bars bars of the day ->
    CE (green) / PE (red), to 14:30. Index exit: the opposite flip."""
    B = ctx.bars(p["tf"])
    d, _ = _st(B, p["atr_len"], p["mult"])
    pd_ = B.prev(d)
    L = (d > 0) & (pd_ < 0)
    S = (d < 0) & (pd_ > 0)
    e = I.from_bars(B, L, S, lo=(p["wait_bars"] + 1) * B.tf - 1, hi=LAST)
    return I.exits(ctx, e, flip=(S, L), B=B)


@strat("S032")
def s032(ctx, p):
    """Dual Supertrend: the fast one (fast) flips while the slow one (slow) already points the same way -> CE / PE,
    09:20-14:30. Index exit: the slow Supertrend turns against the trade."""
    B = ctx.bars(p["tf"])
    f, _ = _st(B, p["fast"][0], p["fast"][1])
    s, _ = _st(B, p["slow"][0], p["slow"][1])
    pf = B.prev(f)
    L = (f > 0) & (pf < 0) & (s > 0)
    S = (f < 0) & (pf > 0) & (s < 0)
    e = I.from_bars(B, L, S, lo=4, hi=LAST)
    return I.exits(ctx, e, flip=(s < 0, s > 0), B=B)


@strat("S033")
def s033(ctx, p):
    """Multi-timeframe Supertrend: the 5-minute Supertrend(10, ltf_mult) flips in the direction of the htf-minute
    Supertrend(7, htf_mult) as of the last completed htf bar -> CE / PE, 09:30-14:30. Index exit: the 5-minute flip back."""
    B = ctx.bars(p["ltf"])
    Hb = ctx.bars(p["htf"])
    d5, _ = _st(B, 10, p["ltf_mult"])
    dh, _ = _st(Hb, 7, p["htf_mult"])
    dhm = Hb.to_minutes(dh)[:, B.end]
    pd_ = B.prev(d5)
    L = (d5 > 0) & (pd_ < 0) & (dhm > 0)
    S = (d5 < 0) & (pd_ > 0) & (dhm < 0)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=((d5 < 0) & (pd_ > 0), (d5 > 0) & (pd_ < 0)), B=B)


@strat("S034")
def s034(ctx, p):
    """EMA fast / slow cross on tf closes -> CE (up) / PE (down), 09:20-14:30. Index stop: the crossover candle's low
    (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    a, b = B.grid(I.ema(B.fc, p["fast"])), B.grid(I.ema(B.fc, p["slow"]))
    e = I.from_bars(B, I.cross_up(a, b, B), I.cross_dn(a, b, B), lo=4, hi=LAST, extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S035")
def s035(ctx, p):
    """EMA 20 / 50 cross on tf closes -> CE / PE, 09:20-14:30. No index exit (premium stop / target, square-off)."""
    B = ctx.bars(p["tf"])
    a, b = B.grid(I.ema(B.fc, p["pair"][0])), B.grid(I.ema(B.fc, p["pair"][1]))
    return I.from_bars(B, I.cross_up(a, b, B), I.cross_dn(a, b, B), lo=4, hi=LAST)


@strat("S036")
def s036(ctx, p):
    """Triple EMA alignment (emas, 5-min): e1 > e2 > e3 with all three rising, newly true -> CE; mirror -> PE.
    09:20-14:30. Index exit: a close beyond the slowest EMA."""
    B = ctx.bars(p["tf"])
    e1, e2, e3 = (B.grid(I.ema(B.fc, n)) for n in p["emas"])
    r = (e1 > B.prev(e1)) & (e2 > B.prev(e2)) & (e3 > B.prev(e3))
    f = (e1 < B.prev(e1)) & (e2 < B.prev(e2)) & (e3 < B.prev(e3))
    L = I.turn_on((e1 > e2) & (e2 > e3) & r, B)
    S = I.turn_on((e1 < e2) & (e2 < e3) & f, B)
    e = I.from_bars(B, L, S, lo=4, hi=LAST)
    return I.exits(ctx, e, flip=(B.c < e3, B.c > e3), B=B)


@strat("S037")
def s037(ctx, p):
    """5 EMA alert candle (tf): a candle wholly below EMA5 (its high under it) is the buy alert; the next candle's
    1-minute high above the alert's high -> CE. Wholly above -> PE on a low break. 09:30-14:30. Index stop: the alert's
    low (CE) / high (PE); index target rr x that risk from the alert's high / low."""
    B = ctx.bars(p["tf"])
    e5 = B.grid(I.ema(B.fc, p["ema"]))
    al = B.h < e5
    ash = B.l > e5
    e = I.breakout_next(ctx, B, al, ash, B.h, B.l, 1, lo=dec("09:30"), hi=LAST, extra=dict(ah=B.h, alo=B.l))
    st = _lvl_exit(e, e["alo"], e["ah"])[0]
    ent = np.where(e["side"] > 0, e["ah"], e["alo"])
    return I.exits(ctx, e, stop=st, tgt=ent + p["rr"] * (ent - st))


@strat("S038")
def s038(ctx, p):
    """20 EMA pullback (tf): close above a rising EMA20, the bar's low within touch_tol_pct % of the EMA and a green
    close -> CE; mirror -> PE (newly true). 09:30-14:30. Index exit: a close through the EMA."""
    B = ctx.bars(p["tf"])
    e20 = B.grid(I.ema(B.fc, p["ema"]))
    tol = p["touch_tol_pct"] / 100
    L = (B.c > e20) & (e20 > B.prev(e20)) & (B.l <= e20 * (1 + tol)) & (B.c > B.o)
    S = (B.c < e20) & (e20 < B.prev(e20)) & (B.h >= e20 * (1 - tol)) & (B.c < B.o)
    e = I.from_bars(B, I.turn_on(L, B), I.turn_on(S, B), lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < e20, B.c > e20), B=B)


@strat("S039")
def s039(ctx, p):
    """EMA ribbon (5-min; 6 EMAs 5, 8, 13, 21, 34, 55): strictly fanned up with fastest - slowest >= spread_min_atr x
    ATR14, newly (after a bar that was not) -> CE; mirror -> PE. 09:30-14:30. Index exit: a close beyond the ribbon's
    middle (mean of the 13 and 21 EMAs)."""
    B = ctx.bars(5)
    ns = (5, 8, 13, 21, 34, 55)[:p["n_emas"]]
    E = [B.grid(I.ema(B.fc, n)) for n in ns]
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    up = np.ones(B.shape, bool)
    dn = np.ones(B.shape, bool)
    for x, y in zip(E[:-1], E[1:]):
        up &= x > y
        dn &= x < y
    k = p["spread_min_atr"]
    up &= (E[0] - E[-1]) >= k * a
    dn &= (E[-1] - E[0]) >= k * a
    mid = (E[2] + E[3]) / 2
    e = I.from_bars(B, I.turn_on(up, B), I.turn_on(dn, B), lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < mid, B.c > mid), B=B)


def _ha(B):
    ho, hh, hl, hc = I.heikin(B.fo, B.fh, B.fl, B.fc)
    return B.grid(ho), B.grid(hh), B.grid(hl), B.grid(hc)


def _ha_strong(B, wick):
    ho, hh, hl, hc = _ha(B)
    rng = hh - hl
    body = np.abs(hc - ho)
    g = (hc > ho) & (body >= 0.5 * rng) & ((np.fmin(ho, hc) - hl) <= wick * body)
    r = (hc < ho) & (body >= 0.5 * rng) & ((hh - np.fmax(ho, hc)) <= wick * body)
    return g, r, hc > ho, hc < ho, (ho, hh, hl, hc)


@strat("S040")
def s040(ctx, p):
    """Heikin-Ashi (5-min): the n_strong-th strong green HA candle in a row (body >= 50% of its range, lower wick <=
    wick_max_body x body) -> CE; red mirror -> PE. 09:20-14:30. Index exit: the first opposite-colour HA candle."""
    B = ctx.bars(p["tf"])
    g, r, green, red, _ = _ha_strong(B, p["wick_max_body"])
    k = p["n_strong"]
    L, S = g.copy(), r.copy()
    for j in range(1, k):
        L &= B.prev(g.astype(float), j) > 0.5
        S &= B.prev(r.astype(float), j) > 0.5
    L &= ~(B.prev(g.astype(float), k) > 0.5)
    S &= ~(B.prev(r.astype(float), k) > 0.5)
    e = I.from_bars(B, L, S, lo=4, hi=LAST)
    return I.exits(ctx, e, flip=(red, green), B=B)


@strat("S041")
def s041(ctx, p):
    """Heikin-Ashi + WMA + RSI + ADX (5-min): a strong HA candle (as S040, wick <= 0.15 body), close above WMA(wma), RSI14
    > 50 and ADX14 > adx_min, newly all true -> CE; mirror -> PE. 09:30-14:30. Index stop: 2 x ATR14 from the entry close."""
    B = ctx.bars(5)
    g, r, _, _, _ = _ha_strong(B, 0.15)
    w = B.grid(I.wma(B.fc, p["wma"]))
    rs = B.grid(I.rsi(B.fc, 14))
    _, _, ax = I.adx(B.fh, B.fl, B.fc, 14)
    ax = B.grid(ax)
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    L = I.turn_on(g & (B.c > w) & (rs > 50) & (ax > p["adx_min"]), B)
    S = I.turn_on(r & (B.c < w) & (rs < 50) & (ax > p["adx_min"]), B)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(a=a, c=B.c))
    return I.exits(ctx, e, stop=e["c"] - e["side"] * 2 * e["a"])


@strat("S042")
def s042(ctx, p):
    """Parabolic SAR (sar) on 5-minute bars: price above SAR with +DI > -DI (and ADX14 > adx_min when set), newly true ->
    CE; mirror -> PE. 09:20-14:30. Index exit: the SAR reverses."""
    B = ctx.bars(5)
    _, d = I.psar(B.fh, B.fl, *map(float, p["sar"]))
    d = B.grid(d)
    pdi, mdi, ax = (B.grid(x) for x in I.adx(B.fh, B.fl, B.fc, 14))
    lo_ok = (d > 0) & (pdi > mdi)
    sh_ok = (d < 0) & (mdi > pdi)
    if p.get("adx_min"):
        lo_ok &= ax > p["adx_min"]
        sh_ok &= ax > p["adx_min"]
    e = I.from_bars(B, I.turn_on(lo_ok, B), I.turn_on(sh_ok, B), lo=4, hi=LAST)
    return I.exits(ctx, e, flip=(d < 0, d > 0), B=B)


@strat("S043")
def s043(ctx, p):
    """DMI cross (len, tf): +DI crosses above -DI while ADX > adx_min -> CE; -DI over +DI -> PE. 09:30-14:30."""
    B = ctx.bars(p["tf"])
    pdi, mdi, ax = (B.grid(x) for x in I.adx(B.fh, B.fl, B.fc, p["len"]))
    L = I.cross_up(pdi, mdi, B) & (ax > p["adx_min"])
    S = I.cross_dn(pdi, mdi, B) & (ax > p["adx_min"])
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S044")
def s044(ctx, p):
    """Ichimoku (9, 26, 52) on tf bars: a close crossing above the Kijun with the close above the cloud (spans as of 26
    bars back) and Tenkan > Kijun -> CE; mirror -> PE. 09:30-14:30. Index exit: a close back through the Kijun."""
    B = ctx.bars(p["tf"])
    a, b, c = p["settings"]
    ten = (I.rmax(B.fh, a) + I.rmin(B.fl, a)) / 2
    kij = (I.rmax(B.fh, b) + I.rmin(B.fl, b)) / 2
    sa = I.shift((ten + kij) / 2, b)
    sb = I.shift((I.rmax(B.fh, c) + I.rmin(B.fl, c)) / 2, b)
    ten, kij, sa, sb = (B.grid(x) for x in (ten, kij, sa, sb))
    top, bot = np.fmax(sa, sb), np.fmin(sa, sb)
    L = I.cross_up(B.c, kij, B) & (ten > kij)
    S = I.cross_dn(B.c, kij, B) & (ten < kij)
    if p["need_cloud"]:
        L &= B.c > top
        S &= B.c < bot
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < kij, B.c > kij), B=B)


@strat("S045")
def s045(ctx, p):
    """MACD (set) signal-line cross on tf closes; zero_filter: a CE cross only with MACD above zero, a PE cross only
    below. 09:30-14:30."""
    B = ctx.bars(p["tf"])
    m, s = (B.grid(x) for x in I.macd(B.fc, *p["set"]))
    L = I.cross_up(m, s, B)
    S = I.cross_dn(m, s, B)
    if p["zero_filter"]:
        L &= m > 0
        S &= m < 0
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S046")
def s046(ctx, p):
    """MACD(12, 26, 9) rising (above the previous bar's) and close above EMA(ema), newly true -> CE; mirror -> PE (5-min).
    09:20-14:30. Index exit: the MACD crosses its signal line against the trade."""
    B = ctx.bars(p["tf"])
    m, s = (B.grid(x) for x in I.macd(B.fc, 12, 26, 9))
    e18 = B.grid(I.ema(B.fc, p["ema"]))
    L = I.turn_on((m > B.prev(m)) & (B.c > e18), B)
    S = I.turn_on((m < B.prev(m)) & (B.c < e18), B)
    e = I.from_bars(B, L, S, lo=4, hi=LAST)
    return I.exits(ctx, e, flip=(I.cross_dn(m, s, B), I.cross_up(m, s, B)), B=B)


@strat("S047")
def s047(ctx, p):
    """Donchian (tf): a close above the previous n bars' high -> CE, below their low -> PE (newly). 09:30-14:30. Index
    exit: a close beyond the previous m bars' opposite extreme."""
    B = ctx.bars(p["tf"])
    hh = B.grid(I.shift(I.rmax(B.fh, p["n"])))
    ll = B.grid(I.shift(I.rmin(B.fl, p["n"])))
    xh = B.grid(I.shift(I.rmax(B.fh, p["m"])))
    xl = B.grid(I.shift(I.rmin(B.fl, p["m"])))
    e = I.from_bars(B, I.turn_on(B.c > hh, B), I.turn_on(B.c < ll, B), lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < xl, B.c > xh), B=B)


@strat("S048")
def s048(ctx, p):
    """Chandelier flip (5-min, 22-bar extremes, ATR atr_len x k): the trail direction turns up (a close above the lowest
    low + k ATR while short) -> CE; turns down -> PE. 09:30-14:30. Index exit: the opposite flip."""
    B = ctx.bars(5)
    a = I.atr(B.fh, B.fl, B.fc, p["atr_len"])
    d = B.grid(I.chandelier(B.fh, B.fl, B.fc, a, 22, float(p["k"])))
    pd_ = B.prev(d)
    L = (d > 0) & (pd_ <= 0)
    S = (d < 0) & (pd_ >= 0)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(S, L), B=B)


@strat("S049")
def s049(ctx, p):
    """EMA9 + daily pivot (5-min): the close above EMA(ema) and above the day's pivot P, newly true -> CE; both below ->
    PE. 09:20-14:30. Index stop: the previous candle's low (CE) / high (PE); target_pts_nifty: index target that many
    points."""
    B = ctx.bars(5)
    e9 = B.grid(I.ema(B.fc, p["ema"]))
    P, _, _ = _piv(ctx)
    L = I.turn_on((B.c > e9) & (B.c > P[:, None]), B)
    S = I.turn_on((B.c < e9) & (B.c < P[:, None]), B)
    e = I.from_bars(B, L, S, lo=4, hi=LAST, extra=dict(pl=B.prev(B.l), ph=B.prev(B.h), c=B.c))
    tg = e["c"] + e["side"] * p["target_pts_nifty"] * ctx.pts if p.get("target_pts_nifty") else None
    return I.exits(ctx, e, stop=_lvl_exit(e, e["pl"], e["ph"])[0], tgt=tg)


@strat("S050")
def s050(ctx, p):
    """Renko on 1-minute index closes (box box_pts_nifty points; a reversal needs two boxes): the n_bricks-th brick in a
    new direction -> CE (up) / PE (down), at that minute. 09:30-14:30. Index exit: the first brick the other way."""
    c = ctx.C.reshape(-1)
    fc = I.pd.Series(c).ffill().to_numpy() if hasattr(I, "pd") else c
    d, k = I.renko(fc, np.full(len(fc), p["box_pts_nifty"] * ctx.pts))
    d, k = d.reshape(ctx.nd, N), k.reshape(ctx.nd, N)
    pk = np.zeros_like(k)
    pk.reshape(-1)[1:] = k.reshape(-1)[:-1]
    pdd = np.zeros_like(d)
    pdd.reshape(-1)[1:] = d.reshape(-1)[:-1]
    n = p["n_bricks"]
    L = (d > 0) & (k >= n) & ((pk < n) | (pdd <= 0))
    S = (d < 0) & (k >= n) & ((pk < n) | (pdd >= 0))
    e = I.from_minutes(ctx, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip_min=(d < 0, d > 0))


# ================================================================================================ oscillators
@strat("S051")
def s051(ctx, p):
    """RSI(len) on tf closes crossing above the upper level -> CE, below the lower -> PE. 09:30-14:30."""
    B = ctx.bars(p["tf"])
    r = B.grid(I.rsi(B.fc, p["len"]))
    hi_, lo_ = p["levels"]
    return I.from_bars(B, I.cross_up(r, np.full(B.shape, hi_), B), I.cross_dn(r, np.full(B.shape, lo_), B),
                       lo=dec("09:30"), hi=LAST)


@strat("S052")
def s052(ctx, p):
    """RSI(len) on tf closes crossing back above 30 -> CE, back below 70 -> PE. 09:30-14:30. Index stop: the lowest low
    (CE) / highest high (PE) of the last 10 bars."""
    B = ctx.bars(p["tf"])
    r = B.grid(I.rsi(B.fc, p["len"]))
    lo_, hi_ = p["levels"]
    L = I.cross_up(r, np.full(B.shape, lo_), B)
    S = I.cross_dn(r, np.full(B.shape, hi_), B)
    ll = B.grid(I.rmin(B.fl, 10))
    hh = B.grid(I.rmax(B.fh, 10))
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(ll=ll, hh=hh))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["ll"], e["hh"])[0])


@strat("S053")
def s053(ctx, p):
    """RSI divergence (tf, RSI len): over the last s bars against the s before them, a higher high with a lower RSI high
    (bearish), then a close below the last s bars' low -> PE; a lower low with a higher RSI low, then a close above the
    last s bars' high -> CE. 10:00-14:30. Index stop: the last s bars' high (PE) / low (CE)."""
    B = ctx.bars(p["tf"])
    s = p["swing_bars"]
    r = I.rsi(B.fc, p["len"])
    h2, h1 = I.shift(I.rmax(B.fh, s)), I.shift(I.rmax(B.fh, s), s + 1)
    l2, l1 = I.shift(I.rmin(B.fl, s)), I.shift(I.rmin(B.fl, s), s + 1)
    r2h, r1h = I.shift(I.rmax(r, s)), I.shift(I.rmax(r, s), s + 1)
    r2l, r1l = I.shift(I.rmin(r, s)), I.shift(I.rmin(r, s), s + 1)
    bear = (h2 > h1) & (r2h < r1h)
    bull = (l2 < l1) & (r2l > r1l)
    S = B.grid(bear & (B.fc < l2))
    L = B.grid(bull & (B.fc > h2))
    e = I.from_bars(B, I.turn_on(L, B), I.turn_on(S, B), lo=dec("10:00"), hi=LAST,
                    extra=dict(h2=B.grid(h2), l2=B.grid(l2)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["l2"], e["h2"])[0])


@strat("S054")
def s054(ctx, p):
    """Connors RSI(2) (5-min): RSI2 falls below the low level while the close is above EMA(trend_ema) -> CE; rises above
    the high level below the EMA -> PE. 09:30-14:30."""
    B = ctx.bars(5)
    r = B.grid(I.rsi(B.fc, 2))
    em = B.grid(I.ema(B.fc, p["trend_ema"]))
    lo_, hi_ = p["lv"]
    L = I.cross_dn(r, np.full(B.shape, lo_), B) & (B.c > em)
    S = I.cross_up(r, np.full(B.shape, hi_), B) & (B.c < em)
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S055")
def s055(ctx, p):
    """Stochastic RSI (rsi 9, stoch 9, K 3, D 3) on tf closes: %K crosses above 0.2 -> CE, below 0.8 -> PE. 09:30-14:30."""
    B = ctx.bars(p["tf"])
    a, b, k, d = p["set"]
    r = I.rsi(B.fc, a)
    lo, hi = I.rmin(r, b), I.rmax(r, b)
    with np.errstate(all="ignore"):
        raw = (r - lo) / (hi - lo)
    K = B.grid(I.sma(raw, k))
    l_, h_ = p["lv"]
    return I.from_bars(B, I.cross_up(K, np.full(B.shape, l_), B), I.cross_dn(K, np.full(B.shape, h_), B),
                       lo=dec("09:30"), hi=LAST)


@strat("S056")
def s056(ctx, p):
    """Stochastic (14, 3, 3) on 5-minute bars: %K crosses above %D below 20 -> CE (with trend_ema: close above
    EMA50); crosses below above 80 -> PE (close below). 09:30-14:30."""
    B = ctx.bars(5)
    k, s, d = p["set"]
    K, D = (B.grid(x) for x in I.stoch(B.fh, B.fl, B.fc, k, s, d))
    L = I.cross_up(K, D, B) & (K < 20)
    S = I.cross_dn(K, D, B) & (K > 80)
    if p.get("trend_ema"):
        em = B.grid(I.ema(B.fc, p["trend_ema"]))
        L &= B.c > em
        S &= B.c < em
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S057")
def s057(ctx, p):
    """Williams %R(len) on 5-minute bars: crosses up through -80 -> CE, down through -20 -> PE; adx_max: only while
    ADX14 < 25. 09:30-14:30."""
    B = ctx.bars(5)
    hh, ll = I.rmax(B.fh, p["len"]), I.rmin(B.fl, p["len"])
    with np.errstate(all="ignore"):
        w = B.grid(-100 * (hh - B.fc) / (hh - ll))
    L = I.cross_up(w, np.full(B.shape, -80.0), B)
    S = I.cross_dn(w, np.full(B.shape, -20.0), B)
    if p.get("adx_max"):
        ax = B.grid(I.adx(B.fh, B.fl, B.fc, 14)[2])
        L &= ax < p["adx_max"]
        S &= ax < p["adx_max"]
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S058")
def s058(ctx, p):
    """CCI(len) on 5-minute bars crossing above +lv -> CE, below -lv -> PE. 09:30-14:30."""
    B = ctx.bars(5)
    c = B.grid(I.cci(B.fh, B.fl, B.fc, p["len"]))
    lv = p["lv"]
    return I.from_bars(B, I.cross_up(c, np.full(B.shape, lv), B), I.cross_dn(c, np.full(B.shape, -lv), B),
                       lo=dec("09:30"), hi=LAST)


# ================================================================================================ volatility
@strat("S059")
def s059(ctx, p):
    """Bollinger squeeze (len, sd, tf): the previous bar's band width is the lowest of the last squeeze_lookback bars;
    this close above the upper band -> CE, below the lower -> PE. 09:15-11:30. Index exit: a close back beyond the
    squeeze bar's low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    lo_, m, up = I.boll(B.fc, p["len"], p["sd"])
    w = (up - lo_) / m
    sq = I.shift(w) <= I.shift(I.rmin(w, p["squeeze_lookback"]))
    L = B.grid(sq & (B.fc > up))
    S = B.grid(sq & (B.fc < lo_))
    e = I.from_bars(B, L, S, lo=4, hi=dec("11:30"), extra=dict(pl=B.prev(B.l), ph=B.prev(B.h)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["pl"], e["ph"])[0])


@strat("S060")
def s060(ctx, p):
    """Bollinger(20, sd) 5-minute close breakout: a close above the upper band (newly) -> CE, below the lower -> PE,
    09:15 to last_entry. Index stop: half the band width from the entry close."""
    B = ctx.bars(5)
    lo_, m, up = (B.grid(x) for x in I.boll(B.fc, 20, p["sd"]))
    e = I.from_bars(B, I.turn_on(B.c > up, B), I.turn_on(B.c < lo_, B), lo=4, hi=dec(p["last_entry"]),
                    extra=dict(w=up - lo_, c=B.c))
    return I.exits(ctx, e, stop=e["c"] - e["side"] * 0.5 * e["w"])


@strat("S061")
def s061(ctx, p):
    """Bollinger(20, 2) + RSI14 (tf): a close below the lower band with RSI < 30 -> CE; above the upper with RSI > 70 ->
    PE (newly). 09:30-14:30. Index stop: the last 5 bars' low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    lo_, m, up = (B.grid(x) for x in I.boll(B.fc, 20, 2.0))
    r = B.grid(I.rsi(B.fc, 14))
    a, b = p["rsi_lv"]
    L = I.turn_on((B.c < lo_) & (r < a), B)
    S = I.turn_on((B.c > up) & (r > b), B)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST,
                    extra=dict(ll=B.grid(I.rmin(B.fl, 5)), hh=B.grid(I.rmax(B.fh, 5))))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["ll"], e["hh"])[0])


@strat("S062")
def s062(ctx, p):
    """Bollinger band walk (tf): >= n_walk closes at / above the upper band in the previous 10 bars, the middle band
    above its value 5 bars back, and this bar's low touches the middle band and closes above it -> CE; mirror -> PE.
    09:30-14:30. Index exit: a later close beyond the middle band."""
    B = ctx.bars(p["tf"])
    lo_, m, up = I.boll(B.fc, 20, 2.0)
    nu = I.shift(_s_sum(B.fc >= up, 10))
    nl = I.shift(_s_sum(B.fc <= lo_, 10))
    rise = m > I.shift(m, 5)
    fall = m < I.shift(m, 5)
    L = B.grid((nu >= p["n_walk"]) & rise & (B.fl <= m) & (B.fc > m))
    S = B.grid((nl >= p["n_walk"]) & fall & (B.fh >= m) & (B.fc < m))
    mg = B.grid(m)
    e = I.from_bars(B, I.turn_on(L, B), I.turn_on(S, B), lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < mg, B.c > mg), B=B)


def _s_sum(m, n):
    return I._s(np.asarray(m, float)).rolling(n).sum().to_numpy()


@strat("S063")
def s063(ctx, p):
    """Bollinger(20, 2) + MACD(12, 26, 9) on 15-minute bars: a close above the upper band with MACD above its signal,
    newly -> CE; mirror -> PE. weekday_only false (any non-expiry day). 09:30-14:30. target_pts_nifty: index target."""
    B = ctx.bars(15)
    lo_, m, up = (B.grid(x) for x in I.boll(B.fc, 20, 2.0))
    mc, sg = (B.grid(x) for x in I.macd(B.fc, 12, 26, 9))
    L = I.turn_on((B.c > up) & (mc > sg), B)
    S = I.turn_on((B.c < lo_) & (mc < sg), B)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(c=B.c))
    if p.get("target_pts_nifty"):
        I.exits(ctx, e, tgt=e["c"] + e["side"] * p["target_pts_nifty"] * ctx.pts)
    return e


@strat("S064")
def s064(ctx, p):
    """Keltner (EMA ema, mult x ATR10) on tf bars: a close crossing above the upper band -> CE, below the lower -> PE.
    09:30-14:30. Index exit: a close back inside the channel (below the upper band / above the lower)."""
    B = ctx.bars(p["tf"])
    m = I.ema(B.fc, p["ema"])
    a = I.atr(B.fh, B.fl, B.fc, 10)
    up, lo_ = B.grid(m + p["mult"] * a), B.grid(m - p["mult"] * a)
    e = I.from_bars(B, I.cross_up(B.c, up, B), I.cross_dn(B.c, lo_, B), lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < up, B.c > lo_), B=B)


@strat("S065")
def s065(ctx, p):
    """TTM squeeze (tf): Bollinger(20, 2) inside Keltner(20, kc_mult x ATR20) for >= min_squeeze_bars bars, then the
    first bar out; momentum = close - mean(midpoint of the 20-bar range, SMA20): up -> CE, down -> PE. 09:30-14:30.
    Index exit: a close beyond the opposite Keltner band."""
    B = ctx.bars(p["tf"])
    bl, bm, bu = I.boll(B.fc, 20, 2.0)
    km = I.ema(B.fc, 20)
    a = I.atr(B.fh, B.fl, B.fc, 20)
    ku, kl = km + p["kc_mult"] * a, km - p["kc_mult"] * a
    inside = (bu < ku) & (bl > kl)
    run = _s_sum(inside, p["min_squeeze_bars"])
    fired = (~inside) & (I.shift(run) >= p["min_squeeze_bars"])
    mom = B.fc - ((I.rmax(B.fh, 20) + I.rmin(B.fl, 20)) / 2 + bm) / 2
    L = B.grid(fired & (mom > 0))
    S = B.grid(fired & (mom < 0))
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < B.grid(kl), B.c > B.grid(ku)), B=B)


@strat("S066")
def s066(ctx, p):
    """Volatility breakout: a 1-minute close at least k x the previous day's range above today's open -> CE (below ->
    PE), the day's first, 09:20-14:30. Index exit: a close back through the open."""
    rg = ctx.pH - ctx.pL
    op = ctx.dO
    L = ctx.C >= (op + p["k"] * rg)[:, None]
    S = ctx.C <= (op - p["k"] * rg)[:, None]
    e = I.from_minutes(ctx, L, S, lo=4, hi=LAST, first="day")
    return I.exits(ctx, e, stop=op[e["i"]])


@strat("S067")
def s067(ctx, p):
    """NR4 / NR7: yesterday's range the narrowest of the last n sessions; today the first 5-minute close above
    yesterday's high -> CE, below its low -> PE. 09:20-14:30. Index stop: yesterday's other side."""
    rg = ctx._dH - ctx._dL
    nr = I._s(rg).rolling(p["n"]).min().to_numpy() == rg
    ok = I._shift1(nr.astype(float)) > 0.5
    B = ctx.bars(5)
    e = I.from_bars(B, B.c > ctx.pH[:, None], B.c < ctx.pL[:, None], lo=4, hi=LAST, first="day", day_ok=ok)
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, ctx.pL[e["i"]], ctx.pH[e["i"]]))


@strat("S068")
def s068(ctx, p):
    """Inside bar (tf): bar b-1 inside bar b-2 (the mother); bar b closes above the mother's high -> CE (ma_filter: and
    above SMA(20)); below its low -> PE. 09:45-14:30. Index stop: the mother's other side; target target_x x the
    mother's range from the break level."""
    B = ctx.bars(p["tf"])
    mh, ml = B.prev(B.h, 2), B.prev(B.l, 2)
    ins = (B.prev(B.h) <= mh) & (B.prev(B.l) >= ml)
    L = ins & (B.c > mh)
    S = ins & (B.c < ml)
    if p.get("ma_filter"):
        ma = B.grid(I.sma(B.fc, p["ma_filter"]))
        L &= B.c > ma
        S &= B.c < ma
    e = I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST, extra=dict(mh=mh, ml=ml))
    rg = e["mh"] - e["ml"]
    st = _lvl_exit(e, e["ml"], e["mh"])[0]
    tg = np.where(e["side"] > 0, e["mh"] + p["target_x"] * rg, e["ml"] - p["target_x"] * rg)
    return I.exits(ctx, e, stop=st, tgt=tg)


# ================================================================================================ VWAP (TWAP proxy)
@strat("S069")
def s069(ctx, p):
    """VWAP side (TWAP proxy of the typical price from 09:15): the confirm_closes-th 5-minute close in a row above the
    TWAP (after one below) -> CE; mirror -> PE. 09:30-14:30. Index exit: a close back across the TWAP."""
    B = ctx.bars(5)
    vw = ctx.twap[:, B.end]
    a, b = B.c > vw, B.c < vw
    k = p["confirm_closes"]
    L, S = a.copy(), b.copy()
    for j in range(1, k):
        L &= B.prev(a.astype(float), j) > 0.5
        S &= B.prev(b.astype(float), j) > 0.5
    pa, pb = B.prev(a.astype(float), k) > 0.5, B.prev(b.astype(float), k) > 0.5
    L &= ~pa
    S &= ~pb
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < vw, B.c > vw), B=B)


@strat("S070")
def s070(ctx, p):
    """VWAP (TWAP proxy) bounce in trend (5-min): close above the TWAP, the last 6 bars' high above the 6 before (higher
    highs), the bar's low within touch_tol_pct % of the TWAP, and a bullish engulfing or a rejection (lower wick >= 50%
    of the range) -> CE; mirror -> PE. 09:45-14:30. Index stop: the pullback bar's low (CE) / high (PE)."""
    B = ctx.bars(5)
    vw = ctx.twap[:, B.end]
    tol = p["touch_tol_pct"] / 100
    hh6, hh12 = B.grid(I.rmax(B.fh, 6)), B.grid(I.shift(I.rmax(B.fh, 6), 6))
    ll6, ll12 = B.grid(I.rmin(B.fl, 6)), B.grid(I.shift(I.rmin(B.fl, 6), 6))
    bull, bear = _engulf(B)
    rg = B.h - B.l
    rejL = (np.fmin(B.o, B.c) - B.l) >= 0.5 * rg
    rejS = (B.h - np.fmax(B.o, B.c)) >= 0.5 * rg
    L = (B.c > vw) & (hh6 > hh12) & (B.l <= vw * (1 + tol)) & (bull | rejL)
    S = (B.c < vw) & (ll6 < ll12) & (B.h >= vw * (1 - tol)) & (bear | rejS)
    e = I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST, extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S071")
def s071(ctx, p):
    """VWAP (TWAP) reclaim / rejection (5-min): a close above the TWAP after a close below it, held for hold_bars closes
    above (the entry at the last) -> CE; the mirror rejection -> PE. 09:45-14:30. Index exit: a close back across."""
    B = ctx.bars(5)
    vw = ctx.twap[:, B.end]
    a = (B.c > vw).astype(float)
    b = (B.c < vw).astype(float)
    k = p["hold_bars"]
    L = (a > 0.5) & (B.prev(b, k) > 0.5)
    S = (b > 0.5) & (B.prev(a, k) > 0.5)
    for j in range(1, k):
        L &= B.prev(a, j) > 0.5
        S &= B.prev(b, j) > 0.5
    e = I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST)
    return I.exits(ctx, e, flip=(B.c < vw, B.c > vw), B=B)


@strat("S072")
def s072(ctx, p):
    """EMA(ema) of 5-minute closes crossing the TWAP proxy upward -> CE, downward -> PE. 09:30-14:30. Index stop: 1.5 x
    ATR14 from the entry close."""
    B = ctx.bars(5)
    vw = ctx.twap[:, B.end]
    e9 = B.grid(I.ema(B.fc, p["ema"]))
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    e = I.from_bars(B, I.cross_up(e9, vw, B), I.cross_dn(e9, vw, B), lo=dec("09:30"), hi=LAST, extra=dict(a=a, c=B.c))
    return I.exits(ctx, e, stop=e["c"] - e["side"] * 1.5 * e["a"])


@strat("S073")
def s073(ctx, p):
    """VWAP (TWAP) stretch (5-min): the close more than k x ATR14 above the TWAP and a red candle -> PE; below and green
    -> CE. 10:00-14:30. Index target: the TWAP at entry; index stop: beyond the last 3 bars' extreme."""
    B = ctx.bars(5)
    vw = ctx.twap[:, B.end]
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    S = (B.c > vw + p["k"] * a) & (B.c < B.o)
    L = (B.c < vw - p["k"] * a) & (B.c > B.o)
    e = I.from_bars(B, I.turn_on(L, B), I.turn_on(S, B), lo=dec("10:00"), hi=LAST,
                    extra=dict(vw=vw, ll=B.grid(I.rmin(B.fl, 3)), hh=B.grid(I.rmax(B.fh, 3))))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["ll"], e["hh"])[0], tgt=e["vw"])


# ================================================================================================ price action
def _zone(ctx, B, kind):
    """Support / resistance for a bar: the previous day's low / high, or the intraday swing (the lowest low / highest high
    of the previous 20 bars)."""
    if kind == "prev_day_low":
        return _col(ctx.pL, B.nb), _col(ctx.pH, B.nb)
    return B.grid(I.shift(I.rmin(B.fl, 20))), B.grid(I.shift(I.rmax(B.fh, 20)))


@strat("S074")
def s074(ctx, p):
    """Hammer at support (5-min): lower wick >= wick_body x body, upper wick <= body, its low within 0.1% of the zone
    (zone: the previous day's low, or the previous 20 bars' low) -> CE when a 1-minute high breaks its high within the
    next bar; the shooting star at resistance mirrored -> PE. 09:30-14:30. Index stop: the hammer's low (CE) / high (PE)."""
    B = ctx.bars(5)
    body = np.abs(B.c - B.o)
    lw = np.fmin(B.o, B.c) - B.l
    uw = B.h - np.fmax(B.o, B.c)
    sup, res = _zone(ctx, B, p["zone"])
    k = p["wick_body"]
    ham = (lw >= k * body) & (uw <= body) & (np.abs(B.l - sup) <= 0.001 * sup) & (body > 0)
    star = (uw >= k * body) & (lw <= body) & (np.abs(B.h - res) <= 0.001 * res) & (body > 0)
    e = I.breakout_next(ctx, B, ham, star, B.h, B.l, 1, lo=dec("09:30"), hi=LAST, extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S075")
def s075(ctx, p):
    """Engulfing near support (5-min): after a fall (the previous close >= min_prior_move_atr x ATR14 under the highest
    close of the 5 bars before), a bullish engulfing whose low is within 0.1% of the previous day's low or the previous
    20 bars' low (need_zone) -> CE on a 1-minute break of its high within the next bar; mirror -> PE. 09:30-14:30. Index
    stop: the pattern's low (CE) / high (PE)."""
    B = ctx.bars(5)
    a = I.atr(B.fh, B.fl, B.fc, 14)
    k = p["min_prior_move_atr"]
    fell = B.grid(I.shift(B.fc) <= I.shift(I.rmax(B.fc, 5), 2) - k * a)
    rose = B.grid(I.shift(B.fc) >= I.shift(I.rmin(B.fc, 5), 2) + k * a)
    bull, bear = _engulf(B)
    L, S = fell & bull, rose & bear
    if p["need_zone"]:
        s1, r1 = _zone(ctx, B, "prev_day_low")
        s2, r2 = _zone(ctx, B, "swing")
        L &= (np.abs(B.l - s1) <= 0.001 * s1) | (np.abs(B.l - s2) <= 0.001 * s2)
        S &= (np.abs(B.h - r1) <= 0.001 * r1) | (np.abs(B.h - r2) <= 0.001 * r2)
    e = I.breakout_next(ctx, B, L, S, B.h, B.l, 1, lo=dec("09:30"), hi=LAST,
                        extra=dict(bl=np.fmin(B.l, B.prev(B.l)), bh=np.fmax(B.h, B.prev(B.h))))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S076")
def s076(ctx, p):
    """Three-bar reversal (tf): bar 1 red, bar 2 a lower low (at_day_extreme: the day's low so far), bar 3 closes above
    bar 1's high -> CE; mirror -> PE. 09:30-14:30. Index stop: bar 2's low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    o1, c1, h1, l1 = B.prev(B.o, 2), B.prev(B.c, 2), B.prev(B.h, 2), B.prev(B.l, 2)
    h2, l2 = B.prev(B.h), B.prev(B.l)
    L = (c1 < o1) & (l2 < l1) & (B.c > h1)
    S = (c1 > o1) & (h2 > h1) & (B.c < l1)
    if p["at_day_extreme"]:
        rl = ctx.runL[:, np.maximum(B.end - B.tf, 0)]
        rh = ctx.runH[:, np.maximum(B.end - B.tf, 0)]
        L &= l2 <= rl
        S &= h2 >= rh
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(l2=l2, h2=h2))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["l2"], e["h2"])[0])


@strat("S077")
def s077(ctx, p):
    """Three white soldiers / black crows (tf): three green bars in a row, each body >= min_body_pct of its range and each
    close above the last, after a decline (the close before them below the close 5 bars earlier) -> CE; mirror -> PE.
    09:30-14:30. Index stop: the first soldier's low (CE) / crow's high (PE)."""
    B = ctx.bars(p["tf"])
    rg = B.h - B.l
    body = B.c - B.o
    gs = (body >= p["min_body_pct"] * rg) & (rg > 0)
    rs = (-body >= p["min_body_pct"] * rg) & (rg > 0)
    L = gs & (B.prev(gs.astype(float)) > 0.5) & (B.prev(gs.astype(float), 2) > 0.5) & (B.c > B.prev(B.c)) & \
        (B.prev(B.c) > B.prev(B.c, 2)) & (B.prev(B.c, 3) < B.prev(B.c, 8))
    S = rs & (B.prev(rs.astype(float)) > 0.5) & (B.prev(rs.astype(float), 2) > 0.5) & (B.c < B.prev(B.c)) & \
        (B.prev(B.c) < B.prev(B.c, 2)) & (B.prev(B.c, 3) > B.prev(B.c, 8))
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(l1=B.prev(B.l, 2), h1=B.prev(B.h, 2)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["l1"], e["h1"])[0])


@strat("S078")
def s078(ctx, p):
    """Marubozu (tf): body >= body_min of the range and the range >= range_atr x ATR14 (previous bar's); green -> CE on a
    1-minute break of its high within the next bar, red -> PE on its low. 09:30-14:30. Index stop: the candle's midpoint."""
    B = ctx.bars(p["tf"])
    rg = B.h - B.l
    a = B.grid(I.shift(I.atr(B.fh, B.fl, B.fc, 14)))
    big = (np.abs(B.c - B.o) >= p["body_min"] * rg) & (rg >= p["range_atr"] * a)
    e = I.breakout_next(ctx, B, big & (B.c > B.o), big & (B.c < B.o), B.h, B.l, 1, lo=dec("09:30"), hi=LAST,
                        extra=dict(mid=(B.h + B.l) / 2))
    return I.exits(ctx, e, stop=e["mid"])


@strat("S079")
def s079(ctx, p):
    """Rejection candle (tf): lower wick >= wick_range of the range with its low the lowest of the last 10 bars (at a
    level) -> CE on a 1-minute break of its high within the next bar; the upper-wick mirror at a 10-bar high -> PE.
    09:30-14:30. Index stop: the rejection's extreme."""
    B = ctx.bars(p["tf"])
    rg = B.h - B.l
    lw = np.fmin(B.o, B.c) - B.l
    uw = B.h - np.fmax(B.o, B.c)
    ll = B.grid(I.rmin(B.fl, 10))
    hh = B.grid(I.rmax(B.fh, 10))
    L = (lw >= p["wick_range"] * rg) & (rg > 0) & (B.l <= ll)
    S = (uw >= p["wick_range"] * rg) & (rg > 0) & (B.h >= hh)
    e = I.breakout_next(ctx, B, L, S, B.h, B.l, 1, lo=dec("09:30"), hi=LAST, extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S080")
def s080(ctx, p):
    """15-minute candle plan: a 15-minute close beyond the level (first_15_hl: the 09:15-09:29 high / low; swing20: the
    previous 20 bars' high / low), then a 1-minute break of that candle's high (CE) / low (PE) within the next candle.
    09:30-14:30. Index stop: the breakout candle's other extreme; target_pts_nifty: index target from the break level."""
    B = ctx.bars(15)
    if p["level"] == "first_15_hl":
        hh, ll = ctx.range_hl(0, 14)
        up, dn = _col(hh, B.nb), _col(ll, B.nb)
    else:
        up, dn = B.grid(I.shift(I.rmax(B.fh, 20))), B.grid(I.shift(I.rmin(B.fl, 20)))
    L = (B.c > up) & (B.prev(B.c) <= B.prev(up))
    S = (B.c < dn) & (B.prev(B.c) >= B.prev(dn))
    e = I.breakout_next(ctx, B, L, S, B.h, B.l, 1, lo=dec("09:30"), hi=LAST, extra=dict(bl=B.l, bh=B.h))
    tg = e["lvl"] + e["side"] * p["target_pts_nifty"] * ctx.pts if p.get("target_pts_nifty") else None
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0], tgt=tg)


def _sw(B, s):
    out = I.swings(B.fh, B.fl, s)
    return [B.grid(x) for x in out]


@strat("S081")
def s081(ctx, p):
    """Double bottom / top (5-min, swings confirmed swing_bars bars later): the last two confirmed swing lows within
    tol_pct % of each other; a close crossing above the highest high between them (the neckline) -> CE; mirror with
    swing highs -> PE. 10:00-14:30. Index stop: the pattern's midpoint (between the neckline and the lows)."""
    B = ctx.bars(5)
    s = p["swing_bars"]
    sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b = (I.swings(B.fh, B.fl, s))
    tol = p["tol_pct"] / 100
    n = len(B.fc)
    neckL, neckS = np.full(n, np.nan), np.full(n, np.nan)
    okL = (np.abs(sl1 - sl2) <= tol * sl2) & (sl2b >= 0)
    okS = (np.abs(sh1 - sh2) <= tol * sh2) & (sh2b >= 0)
    neckL = _between_max(B.fh, sl2b, sl1b, okL, True)
    neckS = _between_max(B.fl, sh2b, sh1b, okS, False)
    L = B.grid(okL & (B.fc > neckL) & (I.shift(B.fc) <= neckL))
    S = B.grid(okS & (B.fc < neckS) & (I.shift(B.fc) >= neckS))
    midL = (neckL + np.fmin(sl1, sl2)) / 2
    midS = (neckS + np.fmax(sh1, sh2)) / 2
    e = I.from_bars(B, L, S, lo=dec("10:00"), hi=LAST, extra=dict(a=B.grid(midL), lb=B.grid(midS)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["a"], e["lb"])[0])


def _between_max(x, b0, b1, ok, is_max):
    out = np.full(len(x), np.nan)
    for k in np.flatnonzero(ok):
        a, b = int(b0[k]), int(b1[k])
        if 0 <= a < b:
            seg = x[a:b + 1]
            out[k] = np.nanmax(seg) if is_max else np.nanmin(seg)
    return out


@strat("S082")
def s082(ctx, p):
    """Trendline break (5-min, swings confirmed swing_bars later): a falling line through the last two confirmed swing
    highs, extended to this bar; a close crossing above it -> CE (need_retest: instead the first later bar whose low
    comes back to the line and closes above it). Rising line through two swing lows, mirror -> PE. 10:00-14:30. Index
    exit: a close back through the line (its value at the entry)."""
    B = ctx.bars(5)
    sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b = I.swings(B.fh, B.fl, p["swing_bars"])
    k = np.arange(len(B.fc), dtype=float)
    with np.errstate(all="ignore"):
        lineH = sh1 + (sh1 - sh2) / (sh1b - sh2b) * (k - sh1b)
        lineL = sl1 + (sl1 - sl2) / (sl1b - sl2b) * (k - sl1b)
    fallH = (sh1 < sh2) & (sh2b >= 0)
    riseL = (sl1 > sl2) & (sl2b >= 0)
    brkL = fallH & (B.fc > lineH) & (I.shift(B.fc) <= I.shift(lineH))
    brkS = riseL & (B.fc < lineL) & (I.shift(B.fc) >= I.shift(lineL))
    if p["need_retest"]:
        seenL = _seen_since(brkL, sh1b)
        seenS = _seen_since(brkS, sl1b)
        L = seenL & (B.fl <= lineH * 1.0005) & (B.fc > lineH)
        S = seenS & (B.fh >= lineL * 0.9995) & (B.fc < lineL)
    else:
        L, S = brkL, brkS
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=dec("10:00"), hi=LAST, first="side",
                    extra=dict(a=B.grid(lineH), lb=B.grid(lineL)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["a"], e["lb"])[0])


def _seen_since(brk, anchor):
    """True at bars after a break that happened on the same line (same anchor swing), not counting the break bar."""
    out = np.zeros(len(brk), bool)
    last = -2.0
    for k in range(len(brk)):
        if k > 0 and brk[k - 1]:
            last = anchor[k - 1]
        out[k] = last == anchor[k] and last >= 0
    return out


@strat("S083")
def s083(ctx, p):
    """Darvas box (5-min): the top = the highest high of the previous 2 x box_bars bars, set at least box_bars bars ago
    (no new high since); the bottom = the lowest low since it; a close above the top -> CE, below the bottom -> PE.
    09:45-14:30. Index stop: the box's other side."""
    B = ctx.bars(p["tf"])
    n = p["box_bars"]
    from numpy.lib.stride_tricks import sliding_window_view as sw
    pad_h = np.r_[np.full(2 * n, np.nan), B.fh]
    wh = sw(pad_h, 2 * n)[:len(B.fh)]
    pos = np.argmax(np.nan_to_num(wh, nan=-1e18), 1)           # 0 .. 2n-1, bar b-2n+pos
    top = np.nanmax(np.where(np.isfinite(wh), wh, -1e18), 1)
    old = pos <= n - 1
    pad_l = np.r_[np.full(2 * n, np.nan), B.fl]
    wl = sw(pad_l, 2 * n)[:len(B.fl)]
    idx = np.arange(2 * n)[None, :]
    bot = np.nanmin(np.where((idx >= pos[:, None]) & np.isfinite(wl), wl, 1e18), 1)
    top = np.where(old & (top > -1e17), top, np.nan)
    bot = np.where(old & (bot < 1e17), bot, np.nan)
    L = B.grid(B.fc > top)
    S = B.grid(B.fc < bot)
    e = I.from_bars(B, I.turn_on(L, B), I.turn_on(S, B), lo=dec("09:45"), hi=LAST,
                    extra=dict(top=B.grid(top), bot=B.grid(bot)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bot"], e["top"])[0])


@strat("S084")
def s084(ctx, p):
    """Flag (5-min): a pole (the close 4 bars ago minus the close 7 bars ago >= pole_atr x ATR14), then flag_bars bars
    drifting against it (the last close at or below the flag's first close) inside half the pole; a close above the
    flag's high -> CE; mirror -> PE. 09:45-14:30. Index stop: the flag's low (CE) / high (PE)."""
    B = ctx.bars(5)
    f = p["flag_bars"]
    a = I.atr(B.fh, B.fl, B.fc, 14)
    pole = I.shift(B.fc, f) - I.shift(B.fc, f + 3)
    fh = I.shift(I.rmax(B.fh, f))
    fl = I.shift(I.rmin(B.fl, f))
    first_c = I.shift(B.fc, f)
    last_c = I.shift(B.fc)
    tight = (fh - fl) <= 0.5 * np.abs(pole)
    L = (pole >= p["pole_atr"] * a) & tight & (last_c <= first_c) & (B.fc > fh)
    S = (-pole >= p["pole_atr"] * a) & tight & (last_c >= first_c) & (B.fc < fl)
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=dec("09:45"), hi=LAST, extra=dict(fl=B.grid(fl), fh=B.grid(fh)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["fl"], e["fh"])[0])


@strat("S085")
def s085(ctx, p):
    """Bull / bear trap (5-min): within the last k_bars bars a high went above the level (day_hl: the day's high before
    those bars; pdh_pdl: the previous day's high) and this bar closes back below it -> PE; the low mirror -> CE. First
    per side, 10:00-14:30. Index stop: the trap's extreme (the highest high of those bars, CE: lowest low)."""
    B = ctx.bars(5)
    k = p["k_bars"]
    if p["level"] == "day_hl":
        prev_end = np.maximum(B.end - k * 5, 0)
        lvH, lvL = ctx.runH[:, prev_end], ctx.runL[:, prev_end]
        first_ok = (B.end - k * 5) >= 0
        lvH = np.where(first_ok[None, :], lvH, np.nan)
        lvL = np.where(first_ok[None, :], lvL, np.nan)
    else:
        lvH, lvL = _col(ctx.pH, B.nb), _col(ctx.pL, B.nb)
    hk = B.grid(I.rmax(B.fh, k))
    lk = B.grid(I.rmin(B.fl, k))
    S = (hk > lvH) & (B.c < lvH)
    L = (lk < lvL) & (B.c > lvL)
    e = I.from_bars(B, L, S, lo=dec("10:00"), hi=LAST, first="side", extra=dict(hk=hk, lk=lk))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["lk"], e["hk"])[0])


def _fvg(B, min_gap):
    h2, l2 = B.prev(B.h, 2), B.prev(B.l, 2)
    bull = (B.l > h2) & ((B.l - h2) >= min_gap * B.c)
    bear = (B.h < l2) & ((l2 - B.h) >= min_gap * B.c)
    return bull, bear, h2, l2


@strat("S086")
def s086(ctx, p):
    """Fair value gap (tf): the day's first 3-candle gap (bullish: this low above the high two bars back, the gap >=
    min_gap_pct % of price); entered when a later 1-minute low comes back to the gap's top (bullish -> CE; bearish ->
    PE on a high back to its bottom), within 12 bars. 09:20-14:30. Index stop: candle 1's far side; target rr x risk."""
    B = ctx.bars(p["tf"])
    bull, bear, h2, l2 = _fvg(B, p["min_gap_pct"] / 100)
    any_ = bull | bear
    first = any_ & (np.cumsum(any_, 1) == 1)
    e = I.breakout_next(ctx, B, first & bull, first & bear, B.l, B.h, 12, lo=4, hi=LAST, mode="touch",
                        extra=dict(h2=h2, l2=l2))
    stop = np.where(e["side"] > 0, e["l2"], e["h2"])
    return I.exits(ctx, e, stop=stop, tgt=e["lvl"] + p["rr"] * (e["lvl"] - stop))


@strat("S087")
def s087(ctx, p):
    """Liquidity sweep then FVG (5-min), the course's windows (entries 09:15-10:45 and 13:45-14:30): after a 1-minute low
    below the level (pdh_pdl: the previous day's low; or15: the 09:15-09:29 low, after 09:30), the first bullish 5-minute
    FVG, entered when a later 1-minute low returns to its top (within 12 bars) -> CE; the high-side sweep and bearish FVG
    mirrored -> PE. Index stop: the sweep's extreme (the day's low / high so far)."""
    B = ctx.bars(5)
    if p["swing_src"] == "pdh_pdl":
        lvH, lvL = ctx.pH[:, None], ctx.pL[:, None]
        start = 0
    else:
        hh, ll = ctx.range_hl(0, 14)
        lvH, lvL = hh[:, None], ll[:, None]
        start = 15
    swept_lo = np.cumsum((ctx.L < lvL) & (np.arange(N)[None, :] >= start), 1) > 0
    swept_hi = np.cumsum((ctx.H > lvH) & (np.arange(N)[None, :] >= start), 1) > 0
    bull, bear, h2, l2 = _fvg(B, 0.0003)
    sl_b = swept_lo[:, np.maximum(B.end - 2 * B.tf, 0)]         # swept before the FVG's first candle closed
    sh_b = swept_hi[:, np.maximum(B.end - 2 * B.tf, 0)]
    fb = bull & sl_b
    fs = bear & sh_b
    fb &= np.cumsum(fb, 1) == 1
    fs &= np.cumsum(fs, 1) == 1
    e = I.breakout_next(ctx, B, fb, fs, B.l, B.h, 12, lo=0, hi=LAST, mode="touch")
    t = e["t"]
    w = ((t >= 0) & (t <= dec("10:45"))) | ((t >= dec("13:45")) & (t <= LAST))
    e = e.take(w)
    e.win = (0, LAST)
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, ctx.runL[e["i"], e["t"]], ctx.runH[e["i"], e["t"]]))


@strat("S088")
def s088(ctx, p):
    """Order block (tf): a red bar followed by a green impulse bar (body >= impulse_atr x ATR14) that closes above the
    previous 10 bars' high (a break of structure) marks the block (the red bar's high / low); the first later 1-minute
    low back into the block (at or under its high) within 12 bars -> CE; mirror -> PE. 09:30-14:30. Index stop: a close
    beyond the block's far side."""
    B = ctx.bars(p["tf"])
    a = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    po, pc, ph, pl = B.prev(B.o), B.prev(B.c), B.prev(B.h), B.prev(B.l)
    hh10 = B.grid(I.shift(I.rmax(B.fh, 10), 2))
    ll10 = B.grid(I.shift(I.rmin(B.fl, 10), 2))
    bo = (pc < po) & ((B.c - B.o) >= p["impulse_atr"] * a) & (B.c > hh10)
    be = (pc > po) & ((B.o - B.c) >= p["impulse_atr"] * a) & (B.c < ll10)
    e = I.breakout_next(ctx, B, bo, be, ph, pl, 12, lo=dec("09:30"), hi=LAST, mode="touch", extra=dict(top=ph, bot=pl))
    return I.exits(ctx, e, stop=np.where(e["side"] > 0, e["bot"], e["top"]))


@strat("S089")
def s089(ctx, p):
    """Change of character (5-min, swings of swing_len confirmed later): structure down (the last two confirmed swing
    highs and lows both falling), then a close above the last swing high -> CE; mirror -> PE. 09:30-14:30. Index stop: a
    close beyond the last confirmed swing low (CE) / high (PE)."""
    B = ctx.bars(p["tf"])
    sh1, sh1b, sh2, sh2b, sl1, sl1b, sl2, sl2b = I.swings(B.fh, B.fl, p["swing_len"])
    down = (sh1 < sh2) & (sl1 < sl2)
    up = (sh1 > sh2) & (sl1 > sl2)
    L = down & (B.fc > sh1) & (I.shift(B.fc) <= sh1)
    S = up & (B.fc < sl1) & (I.shift(B.fc) >= sl1)
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=dec("09:30"), hi=LAST, extra=dict(a=B.grid(sl1), lb=B.grid(sh1)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["a"], e["lb"])[0])


@strat("S090")
def s090(ctx, p):
    """CISD (tf): a run of >= min_run red bars ending at the previous bar; this bar closes above the open of the run's
    first bar -> CE; green-run mirror -> PE. 09:20-14:30. Index stop: the run's extreme."""
    B = ctx.bars(p["tf"])
    red = (B.fc < B.fo).astype(float)
    grn = (B.fc > B.fo).astype(float)
    rr = _runlen(red)
    gr = _runlen(grn)
    k = p["min_run"]
    prr, pgr = I.shift(rr), I.shift(gr)
    n = len(B.fc)
    idx = np.arange(n)
    st_r = np.where(prr >= k, idx - prr, -1).astype(int)
    st_g = np.where(pgr >= k, idx - pgr, -1).astype(int)
    oR = np.where(st_r >= 0, B.fo[np.maximum(st_r, 0)], np.nan)
    oG = np.where(st_g >= 0, B.fo[np.maximum(st_g, 0)], np.nan)
    lowR = np.where(st_r >= 0, _seg_min(B.fl, st_r, idx - 1), np.nan)
    highG = np.where(st_g >= 0, _seg_max(B.fh, st_g, idx - 1), np.nan)
    L = (prr >= k) & (B.fc > oR)
    S = (pgr >= k) & (B.fc < oG)
    e = I.from_bars(B, B.grid(L), B.grid(S), lo=4, hi=LAST, extra=dict(a=B.grid(lowR), lb=B.grid(highG)))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["a"], e["lb"])[0])


def _runlen(m):
    out = np.zeros(len(m))
    c = 0.0
    for k in range(len(m)):
        c = c + 1 if m[k] > 0.5 else 0.0
        out[k] = c
    return out


def _seg_min(x, a, b):
    out = np.full(len(x), np.nan)
    for k in np.flatnonzero(a >= 0):
        out[k] = np.nanmin(x[a[k]:b[k] + 1])
    return out


def _seg_max(x, a, b):
    out = np.full(len(x), np.nan)
    for k in np.flatnonzero(a >= 0):
        out[k] = np.nanmax(x[a[k]:b[k] + 1])
    return out


@strat("S091")
def s091(ctx, p):
    """Turtle soup (5-min): a high pokes above PDH by at most max_poke_pct % (the bar's high) and within k_bars bars a
    close comes back below PDH -> PE; the PDL mirror -> CE. First per side, 09:30-14:30. Index stop: a close beyond the
    poke's extreme."""
    B = ctx.bars(5)
    k = p["k_bars"]
    pdh, pdl = ctx.pH[:, None], ctx.pL[:, None]
    mp = p["max_poke_pct"] / 100
    hk = B.grid(I.rmax(B.fh, k))
    lk = B.grid(I.rmin(B.fl, k))
    S = (hk > pdh) & (hk <= pdh * (1 + mp)) & (B.c < pdh)
    L = (lk < pdl) & (lk >= pdl * (1 - mp)) & (B.c > pdl)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, first="side", extra=dict(hk=hk, lk=lk))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["lk"], e["hk"])[0])


# ================================================================================================ option chain (lake OI)
def _x(ctx, k):
    return ctx.x.get(k, np.full((ctx.nd, N), np.nan))


@strat("S092")
def s092(ctx, p):
    """OI build-up quadrant (lake: call + put OI at ATM +/- 5): at 15-minute closes, the index change over window_min
    minutes up (long build-up if OI rose, short covering if it fell) -> CE; down -> PE; an entry when the side changes
    from the previous bar's. Needs the OI at both ends. 09:45-14:30."""
    B = ctx.bars(15)
    w = p["window_min"]
    toi = _x(ctx, "call5") + _x(ctx, "put5")
    e_ = B.end
    s_ = e_ - w
    ok = s_ >= 0
    dp = np.where(ok[None, :], ctx.C[:, e_] - ctx.C[:, np.maximum(s_, 0)], np.nan)
    do = np.where(ok[None, :], toi[:, e_] - toi[:, np.maximum(s_, 0)], np.nan)
    has = np.isfinite(dp) & np.isfinite(do)
    side = np.where(has, np.sign(dp), 0.0)
    ps = B.prev(side)
    L = (side > 0) & (ps <= 0)
    S = (side < 0) & (ps >= 0)
    return I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST)


def _pcr(ctx):
    with np.errstate(all="ignore"):
        return _x(ctx, "put5") / _x(ctx, "call5")


@strat("S093")
def s093(ctx, p):
    """PCR level (lake OI, ATM +/- 5): the PCR at the last 15-minute close above hi (trend mode -> CE bias) or below lo
    (-> PE bias), contrarian mode the other way; the bias is taken on the next 5-minute close above the previous 5-minute
    bar's high (CE) / below its low (PE). First per side, 09:45-14:30."""
    B = ctx.bars(5)
    B15 = ctx.bars(15)
    pcr15 = _pcr(ctx)[:, B15.end]
    pm = B15.to_minutes(pcr15)[:, B.end]
    hi_, lo_ = p["hi_lo"]
    bull, bear = pm > hi_, pm < lo_
    if p["mode"] == "contrarian":
        bull, bear = bear, bull
    L = bull & (B.c > B.prev(B.h))
    S = bear & (B.c < B.prev(B.l))
    return I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST, first="side")


@strat("S094")
def s094(ctx, p):
    """PCR change (lake OI): at 15-minute closes, the PCR up >= d over window_min minutes -> CE (put writing), down >= d
    -> PE (newly). 09:45-14:30."""
    B = ctx.bars(15)
    pcr = _pcr(ctx)
    w = p["window_min"]
    s_ = B.end - w
    ok = s_ >= 0
    dp = np.where(ok[None, :], pcr[:, B.end] - pcr[:, np.maximum(s_, 0)], np.nan)
    return I.from_bars(B, I.turn_on(dp >= p["d"], B), I.turn_on(dp <= -p["d"], B), lo=dec("09:45"), hi=LAST)


@strat("S095")
def s095(ctx, p):
    """Call-wall unwinding (lake OI): the call wall (the strike above spot with the most call OI) at the previous 5-minute
    close has lost >= unwind_pct % of its OI over 15 minutes; this 5-minute close above that strike -> CE. The put wall
    (below spot) unwinding and a close under it -> PE. 09:45-14:30. Index exit: a close back across the strike."""
    B = ctx.bars(5)
    kc, kco, kc15 = _x(ctx, "kc"), _x(ctx, "kc_oi"), _x(ctx, "kc_15")
    kp, kpo, kp15 = _x(ctx, "kp"), _x(ctx, "kp_oi"), _x(ctx, "kp_15")
    pe = np.maximum(B.end - 5, 0)
    u = p["unwind_pct"] / 100
    with np.errstate(all="ignore"):
        dc = 1 - kco[:, pe] / kc15[:, pe]
        dp = 1 - kpo[:, pe] / kp15[:, pe]
    K1, K2 = kc[:, pe], kp[:, pe]
    L = (dc >= u) & (B.c > K1)
    S = (dp >= u) & (B.c < K2)
    e = I.from_bars(B, L, S, lo=dec("09:45"), hi=LAST, extra=dict(k1=K1, k2=K2))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["k1"], e["k2"])[0])


@strat("S096")
def s096(ctx, p):
    """Max-pain drift (expiry days only, PREREG exception; lake OI at 12:00, ATM +/- 10 strikes): the first 5-minute
    close from 12:05 to 14:00 with spot more than dist_pct % above max pain -> PE, below -> CE. Square-off 15:05."""
    B = ctx.bars(5)
    mp = ctx.x.get("mp_noon", np.full(ctx.nd, np.nan))
    d = p["dist_pct"] / 100
    S = B.c > (mp * (1 + d))[:, None]
    L = B.c < (mp * (1 - d))[:, None]
    e = I.from_bars(B, L, S, lo=row("12:01"), hi=dec("14:00"), first="day", day_ok=ctx.exp)
    e.expiry = True
    return e


# ================================================================================================ VIX (lake)
@strat("S098")
def s098(ctx, p):
    """VIX filter: the base strategy's entries (S001: 15-minute OR, 5-minute close, to 11:30, OR-opposite exit; S031:
    Supertrend(10, 2) on 5-minute bars, flip exit) taken only when India VIX at the decision minute >= vix_min and, with
    need_rising, above the previous session's last VIX. Missing VIX: no entry."""
    if p["base"] == "S001":
        e = STRATS["S001"](ctx, dict(or_min=15, confirm_tf=5, last_entry="11:30", max_or_pct=None, index_exit="or_opposite"))
    else:
        e = STRATS["S031"](ctx, dict(atr_len=10, mult=2.0, tf=5, wait_bars=1))
    v = _x(ctx, "vix")
    vlast = np.array([x[np.isfinite(x)][-1] if np.isfinite(x).any() else np.nan for x in v])
    pv = I._shift1(vlast)
    vt = v[e["i"], e["t"]]
    ok = vt >= p["vix_min"]
    if p["need_rising"]:
        ok &= vt > pv[e["i"]]
    return e.take(ok)


@strat("S099")
def s099(ctx, p):
    """VIX spike: India VIX >= vix_jump_pct % above the previous session's last value, the index below its previous
    close, and the first 5-minute higher low (this low above the previous bar's, which was the day's low so far) -> CE
    only. 10:00-14:30. Index stop: a close below the day's low so far."""
    B = ctx.bars(5)
    v = _x(ctx, "vix")
    vlast = np.array([x[np.isfinite(x)][-1] if np.isfinite(x).any() else np.nan for x in v])
    pv = I._shift1(vlast)
    jump = v[:, B.end] >= (pv * (1 + p["vix_jump_pct"] / 100))[:, None]
    down = B.c < ctx.pC[:, None]
    pl = B.prev(B.l)
    rl = ctx.runL[:, np.maximum(B.end - 5, 0)]
    L = jump & down & (B.l > pl) & (pl <= rl)
    e = I.from_bars(B, L, np.zeros(B.shape, bool), lo=dec("10:00"), hi=LAST, first="day")
    return I.exits(ctx, e, stop=ctx.runL[e["i"], e["t"]])


# ================================================================================================ expiry day
@strat("S101")
def s101(ctx, p):
    """Hero-zero (expiry days only, PREREG exception): from `start` to 14:30 (the source's 15:00 is cut by the account
    rule; only S009 / S010 may enter later), the first 5-minute close above the day's
    high so far (before this bar) -> an OTM CE whose premium at the decision minute is inside price_band (the one nearest
    the band's middle); below the day's low -> OTM PE. Square-off 15:05."""
    B = ctx.bars(5)
    prevH = ctx.runH[:, np.maximum(B.end - 5, 0)]
    prevL = ctx.runL[:, np.maximum(B.end - 5, 0)]
    e = I.from_bars(B, B.c > prevH, B.c < prevL, lo=dec(p["start"]), hi=LAST, first="day", day_ok=ctx.exp)
    e.expiry = True
    e.band = tuple(p["price_band"])
    return e


@strat("S102")
def s102(ctx, p):
    """Gamma blast (expiry days only, PREREG exception): from `start` to 14:30, the first 5-minute close beyond the day's
    high / low so far -> ATM CE / PE. Index stop 50 NIFTY points against the entry close. Square-off 15:05."""
    B = ctx.bars(5)
    prevH = ctx.runH[:, np.maximum(B.end - 5, 0)]
    prevL = ctx.runL[:, np.maximum(B.end - 5, 0)]
    e = I.from_bars(B, B.c > prevH, B.c < prevL, lo=dec(p["start"]), hi=LAST, first="day", day_ok=ctx.exp,
                    extra=dict(c=B.c))
    e.expiry = True
    return I.exits(ctx, e, stop=e["c"] - e["side"] * 50 * ctx.pts)


@strat("S103")
def s103(ctx, p):
    """Expiry ORB (expiry days only, PREREG exception): the first 5-minute close beyond the 09:15-09:29 range, 09:30 -
    12:00 -> ATM CE / PE, with the strategy's own premium target target_pct % (the grid's target also applies; the first
    hit wins). Square-off 15:05."""
    B = ctx.bars(5)
    e, _ = _range_break(ctx, 0, 14, 5, 0, dec("12:00"), day_ok=ctx.exp)
    e.expiry = True
    e["own_tgt"] = np.full(len(e), p["target_pct"] / 100.0)
    return e


# ================================================================================================ overnight, volume, combos
@strat("S104")
def s104(ctx, p):
    """BTST (PREREG exception: an overnight NRML hold): at 15:10 the index in the top close_pos of the day's range and
    up >= day_move_pct % on the day -> CE; bottom (1 - close_pos) and down -> PE. Not on expiry day (the series must
    exist tomorrow). Sold at the next session's 10:00 open unless a premium stop / target hits first."""
    t = dec("15:10")
    c = ctx.C[:, t]
    hh, ll = ctx.runH[:, t], ctx.runL[:, t]
    with np.errstate(all="ignore"):
        pos = (c - ll) / (hh - ll)
    mv = (c / ctx.pC - 1) * 100
    L = np.zeros((ctx.nd, N), bool)
    S = np.zeros((ctx.nd, N), bool)
    L[:, t] = (pos >= p["close_pos"]) & (mv >= p["day_move_pct"])
    S[:, t] = (pos <= 1 - p["close_pos"]) & (mv <= -p["day_move_pct"])
    e = I.from_minutes(ctx, L, S, lo=t, hi=t, first="day", day_ok=~ctx.exp)
    e.kind = "btst"
    e.late = True
    return e


@strat("S105")
def s105(ctx, p):
    """Volume breakout (ATM option volume: CE + PE at the strike nearest the index, each minute): a 5-minute close above
    the previous n bars' high with that bar's ATM volume >= k x the average of the previous n bars -> CE; below their low
    -> PE (newly). 09:30-14:30. Index stop: the range's other side."""
    B = ctx.bars(5)
    av = ctx.atmvol if ctx.atmvol is not None else np.full((ctx.nd, N), np.nan)
    vb = np.nansum(np.concatenate([av, np.full((ctx.nd, B.nb * 5 - N), np.nan)], 1).reshape(ctx.nd, B.nb, 5), 2)
    vb[~np.isfinite(av).any(1)] = np.nan
    vf = vb.reshape(-1)
    avg = I.shift(I.sma(vf, p["n"]))
    spike = B.grid(vf >= p["k"] * avg)
    hh = B.grid(I.shift(I.rmax(B.fh, p["n"])))
    ll = B.grid(I.shift(I.rmin(B.fl, p["n"])))
    e = I.from_bars(B, I.turn_on((B.c > hh) & spike, B), I.turn_on((B.c < ll) & spike, B), lo=dec("09:30"), hi=LAST,
                    extra=dict(hh=hh, ll=ll))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["ll"], e["hh"])[0])


@strat("S106")
def s106(ctx, p):
    """Momentum burst (5-min): a bar with range >= k x ATR14 (previous bars) closing in its top quarter -> CE (bottom
    quarter -> PE); entry next_break: a 1-minute break of its high within the next bar (stop: its midpoint);
    half_pullback: a 1-minute low back to its midpoint within the next 6 bars (stop: its low). 09:30-14:30."""
    B = ctx.bars(5)
    a = B.grid(I.shift(I.atr(B.fh, B.fl, B.fc, 14)))
    rg = B.h - B.l
    big = rg >= p["k"] * a
    up = big & (B.c >= B.h - 0.25 * rg)
    dn = big & (B.c <= B.l + 0.25 * rg)
    mid = (B.h + B.l) / 2
    if p["entry"] == "next_break":
        e = I.breakout_next(ctx, B, up, dn, B.h, B.l, 1, lo=dec("09:30"), hi=LAST, extra=dict(mid=mid))
        return I.exits(ctx, e, stop=e["mid"])
    e = I.breakout_next(ctx, B, up, dn, mid, mid, 6, lo=dec("09:30"), hi=LAST, mode="touch", extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


@strat("S107")
def s107(ctx, p):
    """Opening drive: at `check` the index is >= x_pct % from the open with the close in the top 20% of the day's range
    so far -> CE (bottom 20%, down -> PE). Index exit: a close back through the open; clock exit 13:30."""
    t = dec(p["check"])
    c = ctx.C[:, t]
    hh, ll = ctx.runH[:, t], ctx.runL[:, t]
    with np.errstate(all="ignore"):
        pos = (c - ll) / (hh - ll)
    mv = (c / ctx.dO - 1) * 100
    L = np.zeros((ctx.nd, N), bool)
    S = np.zeros((ctx.nd, N), bool)
    L[:, t] = (mv >= p["x_pct"]) & (pos >= 0.8)
    S[:, t] = (mv <= -p["x_pct"]) & (pos <= 0.2)
    e = I.from_minutes(ctx, L, S, lo=t, hi=t, first="day")
    return I.exits(ctx, e, stop=ctx.dO[e["i"]], xtime=row("13:30"))


@strat("S108")
def s108(ctx, p):
    """1-minute scalp: close above the TWAP proxy, EMA9 > EMA21 (1-min), the minute's low touches EMA9 and closes above
    it, newly -> CE; mirror -> PE. 09:30-14:30. Index stop 10 NIFTY points; index target target_pts_nifty."""
    c = I.pd.Series(ctx.C.reshape(-1)).ffill().to_numpy()
    e9 = I.ema(c, 9).reshape(ctx.nd, N)
    e21 = I.ema(c, 21).reshape(ctx.nd, N)
    vw = ctx.twap
    L = (ctx.C > vw) & (e9 > e21) & (ctx.L <= e9) & (ctx.C > e9)
    S = (ctx.C < vw) & (e9 < e21) & (ctx.H >= e9) & (ctx.C < e9)
    e = I.from_minutes(ctx, I.turn_on_min(L), I.turn_on_min(S), lo=dec("09:30"), hi=LAST)
    c0 = ctx.C[e["i"], e["t"]]
    return I.exits(ctx, e, stop=c0 - e["side"] * 10 * ctx.pts, tgt=c0 + e["side"] * p["target_pts_nifty"] * ctx.pts)


@strat("S109")
def s109(ctx, p):
    """EMA 9 / 21 cross (tf) with RSI14 on the trade's side of 50 and ADX14 > adx_min -> CE / PE. 09:30-14:30."""
    B = ctx.bars(p["tf"])
    a, b = B.grid(I.ema(B.fc, p["emas"][0])), B.grid(I.ema(B.fc, p["emas"][1]))
    r = B.grid(I.rsi(B.fc, 14))
    ax = B.grid(I.adx(B.fh, B.fl, B.fc, 14)[2])
    L = I.cross_up(a, b, B) & (r > 50) & (ax > p["adx_min"])
    S = I.cross_dn(a, b, B) & (r < 50) & (ax > p["adx_min"])
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)


@strat("S110")
def s110(ctx, p):
    """15-minute EMA 9 / 21 cross with ADX14 > adx_min, the last completed hourly close above its EMA21 (CE) / below (PE)
    and the close on the TWAP proxy's side. 09:30-14:30. Index stop: atr_stop x ATR14 (15-min) from the entry close."""
    B = ctx.bars(15)
    Hb = ctx.bars(60)
    a, b = B.grid(I.ema(B.fc, 9)), B.grid(I.ema(B.fc, 21))
    ax = B.grid(I.adx(B.fh, B.fl, B.fc, 14)[2])
    hup = Hb.to_minutes(Hb.grid(Hb.fc > I.ema(Hb.fc, 21)).astype(float))[:, B.end] > 0.5
    hdn = Hb.to_minutes(Hb.grid(Hb.fc < I.ema(Hb.fc, 21)).astype(float))[:, B.end] > 0.5
    vw = ctx.twap[:, B.end]
    at = B.grid(I.atr(B.fh, B.fl, B.fc, 14))
    L = I.cross_up(a, b, B) & (ax > p["adx_min"]) & hup & (B.c > vw)
    S = I.cross_dn(a, b, B) & (ax > p["adx_min"]) & hdn & (B.c < vw)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST, extra=dict(a=at, c=B.c))
    return I.exits(ctx, e, stop=e["c"] - e["side"] * p["atr_stop"] * e["a"])


@strat("S111")
def s111(ctx, p):
    """Heikin-Ashi 5-minute bars: Supertrend(st) on the HA candles green and the HA close above EMA(ema) of HA closes,
    newly -> CE; red and below -> PE. 09:30-14:30. Index exit: the HA Supertrend flips."""
    B = ctx.bars(5)
    ho, hh, hl, hc = I.heikin(B.fo, B.fh, B.fl, B.fc)
    d, _ = I.supertrend(hh, hl, hc, I.atr(hh, hl, hc, p["st"][0]), float(p["st"][1]))
    d = B.grid(d)
    em = B.grid(I.ema(hc, p["ema"]))
    hcg = B.grid(hc)
    L = I.turn_on((d > 0) & (hcg > em), B)
    S = I.turn_on((d < 0) & (hcg < em), B)
    e = I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
    return I.exits(ctx, e, flip=(d < 0, d > 0), B=B)


@strat("S112")
def s112(ctx, p):
    """Breakout + retest + TWAP (5-min): a close above the previous n bars' high (the level) at bar j; within the next k
    bars the first bar whose low comes back to within 0.05% of the level and closes above it, on the TWAP's upper side
    -> CE; mirror -> PE. 09:30-14:30. Index stop: the retest bar's low (CE) / high (PE)."""
    B = ctx.bars(5)
    n, k = p["n"], p["k"]
    hh = I.shift(I.rmax(B.fh, n))
    ll = I.shift(I.rmin(B.fl, n))
    bu = (B.fc > hh) & (I.shift(B.fc) <= I.shift(hh))
    bd = (B.fc < ll) & (I.shift(B.fc) >= I.shift(ll))
    lvu, lvd = _carry(bu, hh, k), _carry(bd, ll, k)
    vw = ctx.twap[:, B.end].reshape(-1)
    L = np.isfinite(lvu) & (B.fl <= lvu * 1.0005) & (B.fc > lvu) & (B.fc > vw) & ~bu
    S = np.isfinite(lvd) & (B.fh >= lvd * 0.9995) & (B.fc < lvd) & (B.fc < vw) & ~bd
    e = I.from_bars(B, B.grid(_first_after(L, bu, k)), B.grid(_first_after(S, bd, k)), lo=dec("09:30"), hi=LAST,
                    extra=dict(bl=B.l, bh=B.h))
    return I.exits(ctx, e, stop=_lvl_exit(e, e["bl"], e["bh"])[0])


def _carry(brk, lvl, k):
    out = np.full(len(brk), np.nan)
    last, age = np.nan, 10 ** 9
    for j in range(len(brk)):
        if j > 0 and brk[j - 1]:
            last, age = lvl[j - 1], 0
        age += 1
        out[j] = last if age <= k else np.nan
    return out


def _first_after(m, brk, k):
    out = np.zeros(len(m), bool)
    used = True
    for j in range(len(m)):
        if j > 0 and brk[j - 1]:
            used = False
        if m[j] and not used:
            out[j] = True
            used = True
    return out


@strat("S113")
def s113(ctx, p):
    """RSI14 crossing above its SMA9 (rsi_sma) on 15-minute bars with ADX14 rising (and > adx_min when set) and the close
    above EMA20 -> CE; mirror -> PE. 09:30-14:30."""
    B = ctx.bars(15)
    a, b = p["rsi_sma"]
    r = I.rsi(B.fc, a)
    rs = B.grid(I.sma(r, b))
    r = B.grid(r)
    ax = B.grid(I.adx(B.fh, B.fl, B.fc, 14)[2])
    em = B.grid(I.ema(B.fc, 20))
    rising = ax > B.prev(ax)
    if p.get("adx_min"):
        rising &= ax > p["adx_min"]
    L = I.cross_up(r, rs, B) & rising & (B.c > em)
    S = I.cross_dn(r, rs, B) & rising & (B.c < em)
    return I.from_bars(B, L, S, lo=dec("09:30"), hi=LAST)
