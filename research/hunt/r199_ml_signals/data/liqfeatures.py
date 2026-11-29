"""R199 Liquidity 15+5 features (PREREG.md "Features", Amendment B): the causal facts of one raw signal, known at the
signal bar's close (row t = its last 1-minute row; row m = 09:15 + m).

The shared pieces (returns, body share, today's range, gap, OI change, PCR, volume, days to expiry, era) come from the R72
agent's `features.py` (imported, never edited). This file adds what only Liquidity has (the book's own bars, the sub-bar
order, the higher-timeframe agreement, Liquidity's breadth) and `features()`, which builds the whole row from a `DayCtx`.

Every function here slices its inputs to rows 0..t (or to signals whose bar closed by then) before reading them, so a
minute after the signal can never reach a feature; test_liqdata.py scrambles every later minute to prove it. Missing is
NaN, never 0. Pure: numpy / pandas only, no file is read. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
for p in (HERE, ROOT, ROOT / "research", ROOT / "research" / "hunt" / "h4", ROOT / "research" / "hunt" / "r196_pr19_reproduce" / "liq",
          ROOT / "research" / "hunt" / "r196_pr19_reproduce" / "r72",
          ROOT / "research" / "hunt" / "r197_gemini_catalogue" / "fk_liq"):
    if str(p) not in sys.path:
        sys.path.append(str(p))

import features as F          # noqa: E402  (the R72 agent's shared helpers)
import comps as H4            # noqa: E402  (h4's fold: the book's bars)

NAN = float("nan")
N = 375
OPEN_M = 9 * 60 + 15
ATR_N = 14
FK_W, FK_MIN = 30, 15
ANNUALIZE_1M_PCT = float(np.sqrt(252.0 * 375.0) * 100.0)
HTF_OF = {"NIFTY": 15, "BANKNIFTY": 15, "FINNIFTY": 30, "MIDCPNIFTY": 15, "SENSEX": 15}   # each index's HTF book


# ------------------------------------------------------------------------------------------------ pure pieces
def opposing_wick(o, h, l, c, side: int) -> float:
    """LiquidityRules.opposingWick (R196 liq196signals.opposing_wick): the wick against the trade / the bar's range
    (call: the upper wick; put: the lower). NaN (not R196's 0) on a flat or unknown bar: missing stays missing."""
    if side == 0 or not all(np.isfinite(x) for x in (o, h, l, c)):
        return NAN
    rng = h - l
    if not rng > 0:
        return NAN
    w = h - max(o, c) if side > 0 else min(o, c) - l
    return float(min(max(w / rng, 0.0), 1.0))


def book_atr(bars, n: int = ATR_N) -> float:
    """The mean true range of the last n bars of `bars` [(day, start, o, h, l, c), oldest first; the last one is the
    signal bar]; the first bar's true range needs the bar before it. NaN with fewer than n + 1 bars."""
    if len(bars) < n + 1:
        return NAN
    tr = []
    for k in range(len(bars) - n, len(bars)):
        h, l, pc = bars[k][3], bars[k][4], bars[k - 1][5]
        tr.append(max(h, pc) - min(l, pc))
    a = float(np.mean(tr))
    return a if a > 0 else NAN


def break_atr(close: float, level: float, side: int, atr: float) -> float:
    """Break strength: how far the signal bar closed past the taken pool's edge, in the book's ATR (side-signed)."""
    if side == 0 or not all(np.isfinite(x) for x in (close, level, atr)) or atr <= 0:
        return NAN
    return float(side * (close - level) / atr)


def subbar_order(h_rows, l_rows, side: int) -> tuple[float, float]:
    """Inside the signal bar's 1-minute candles (oldest first): (1.0 if the extreme against the trade came first, as
    R197's `subhl_pass`, else 0.0; the gap from the against-extreme's minute to the with-extreme's minute / the bar's
    minutes, in -1..1). NaN, NaN when either extreme is unknown or side 0."""
    h, l = np.asarray(h_rows, float), np.asarray(l_rows, float)
    if side == 0 or not len(h) or not np.isfinite(h).any() or not np.isfinite(l).any():
        return NAN, NAN
    ih, il = int(np.nanargmax(h)), int(np.nanargmin(l))
    against, with_ = (il, ih) if side > 0 else (ih, il)
    first = 1.0 if against < with_ else 0.0
    return first, float((with_ - against) / max(len(h), 1))


def htf_agree(o, c, t: int, tf: int, side: int) -> float:
    """The direction of the last COMPLETED bar of `tf` minutes today (bars from 09:15; bar k covers rows k*tf ..
    (k+1)*tf - 1 and is complete once row (k+1)*tf - 1 <= t), times side: +1 agrees, -1 disagrees, 0 flat. NaN before
    the first bar completes or when its open / close is unknown."""
    if side == 0 or tf <= 0:
        return NAN
    k = (t + 1) // tf - 1
    if k < 0:
        return NAN
    oo = np.asarray(o, float)[k * tf:(k + 1) * tf]
    cc = np.asarray(c, float)[k * tf:(k + 1) * tf]
    oo, cc = oo[np.isfinite(oo)], cc[np.isfinite(cc)]
    if not len(oo) or not len(cc):
        return NAN
    return float(side * np.sign(cc[-1] - oo[0]))


def parkinson_rv_pct(h, l, t: int, window: int = FK_W, min_bars: int = FK_MIN) -> float:
    """R196 liq196data.parkinson_rv_pct (PR 19's parkinsonRvPct), restated so this file reads no data module."""
    if t < 0:
        return NAN
    hh, ll = np.asarray(h[:t + 1], float), np.asarray(l[:t + 1], float)
    ok = np.isfinite(hh) & np.isfinite(ll) & (ll > 0) & (hh >= ll)
    hh, ll = hh[ok][-window:], ll[ok][-window:]
    if len(hh) < min_bars:
        return NAN
    r = np.log(hh / ll)
    return float(np.sqrt(np.mean(r * r) / (4.0 * np.log(2.0))) * ANNUALIZE_1M_PCT)


def semi_vol_pct(closes, side: int, window: int = FK_W, min_bars: int = FK_MIN) -> float:
    """R196 r196rules.semi_vol_pct (PR 19's directionalSemiVolPct) on closes up to the signal; NaN instead of None."""
    if side == 0:
        return NAN
    c = np.asarray(closes, float)
    c = c[np.isfinite(c) & (c > 0)]
    if len(c) < 2:
        return NAN
    r = np.diff(np.log(c))[-window:]
    if len(r) < min_bars:
        return NAN
    sq = np.where(r > 0, r * r, 0.0) if side > 0 else np.where(r < 0, r * r, 0.0)
    return float(math.sqrt(sq.sum() / len(r) * 2.0) * ANNUALIZE_1M_PCT)


def vol_ratio(rv: float, iv: float) -> float:
    """PR 19's FK ratios: RV / max(1, IV %); NaN when either is unknown, RV < 0 or IV <= 0."""
    if not (np.isfinite(rv) and np.isfinite(iv)) or rv < 0 or iv <= 0:
        return NAN
    return float(rv / max(1.0, iv))


def breadth(sigs, done: int, side: int, span: int) -> float:
    """How many distinct indices had a Liquidity signal (any of the 10 books, before any gate) on the same side whose bar
    closed in (done - span, done]. `sigs`: [(und, done, side)] of the same day. The signal itself counts."""
    return float(len({u for u, d, s in sigs if s == side and done - span < d <= done}))


def other_book_same_side(sigs_book, done: int, side: int) -> float:
    """Signals of the same index's other book, same side, whose bar closed at or before `done` today."""
    return float(sum(1 for d, s in sigs_book if s == side and d <= done))


# ------------------------------------------------------------------------------------------------ the row
@dataclass
class DayCtx:
    """What is known about one index on one day. Arrays are (375,) rows of today (NaN where no print); the builder fills
    them with the whole day and `features()` slices them to rows 0..t."""
    und: str
    d_ord: int
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    hist: list                       # 1-minute rows [(day, minute of day, o, h, l, c)] of the 10 calendar days before
    prev_close: float = NAN
    prev_high: float = NAN
    prev_low: float = NAN
    vix: np.ndarray | None = None
    vix_prev_close: float = NAN
    iv: np.ndarray | None = None
    strad: np.ndarray | None = None
    expiries: tuple = ()
    sessions: tuple = ()
    sigs: list = field(default_factory=list)      # [(und, done, side)] of every index's 10 books, that day
    book_sigs: dict = field(default_factory=dict)  # {book: [(done, side)]} of this index's books, that day
    oi: dict = field(default_factory=dict)          # {(side 'C'/'P', strike): (375,) OI}


def today_ones(ctx: DayCtx, t: int) -> list:
    """Today's 1-minute rows up to t as h4's tuples (only finite rows)."""
    d = date.fromordinal(ctx.d_ord)
    return [(d, OPEN_M + m, float(ctx.o[m]), float(ctx.h[m]), float(ctx.l[m]), float(ctx.c[m]))
            for m in range(0, t + 1) if np.isfinite(ctx.c[m]) and np.isfinite(ctx.h[m]) and np.isfinite(ctx.l[m])
            and np.isfinite(ctx.o[m])]


def features(ctx: DayCtx, cand: dict) -> dict:
    """The PREREG features of one candidate. cand: t, done (bar close, minute of day), side (+1 / -1), minutes (book),
    book, level, o h l c (the signal bar), strike (ATM at t; NaN if none), step, v (the bought option's (375,) volume or
    None), qty, strad (R196's straddle_vs_0920 at t, which reads rows 5 and t only)."""
    t, side, tf, done = int(cand["t"]), int(cand["side"]), int(cand["minutes"]), int(cand["done"])
    cut = lambda a: None if a is None else np.asarray(a, float)[:t + 1]          # rows 0..t only
    o, h, l, c = cut(ctx.o), cut(ctx.h), cut(ctx.l), cut(ctx.c)
    out = {}
    # ---- index
    bars = H4.fold(ctx.hist + today_ones(ctx, t), tf)
    bars = [b for b in bars if not (b[0] == date.fromordinal(ctx.d_ord) and b[1] + tf > done)]  # bars closed by done
    atr = book_atr(bars)
    out["book_atr_pct"] = atr / cand["c"] if np.isfinite(atr) and cand["c"] > 0 else NAN
    out["break_atr"] = break_atr(cand["c"], cand["level"], side, atr)
    out["opp_wick"] = opposing_wick(cand["o"], cand["h"], cand["l"], cand["c"], side)
    out["body_share"] = F.body_share(cand["o"], cand["h"], cand["l"], cand["c"], side)
    for k in (5, 15, 60):
        out[f"ret{k}_dir"] = F.ret_dir(c, t, k, side)
    out["day_range"] = F.day_range(h, l, c, t)
    out["gap_dir"] = F.gap_dir(F.last_valid(o, 0, 0, True) if len(o) else NAN, ctx.prev_close, side)
    out["prev_range"] = F.prev_range(ctx.prev_high, ctx.prev_low, ctx.prev_close)
    out["dist_high"] = F.dist_to_high(h, l, c, t)
    out["dist_low"] = F.dist_to_low(h, l, c, t)
    # ---- breadth (Liquidity's own signals of the five indices; bars closed by done)
    out["breadth5"] = breadth(ctx.sigs, done, side, 5)
    out["breadth15"] = breadth(ctx.sigs, done, side, 15)
    # ---- volatility
    vix = cut(ctx.vix)
    vt = F.last_valid(vix, t, 4, True) if vix is not None else NAN
    out["vix"] = vt
    out["vix_chg"] = F.pct_change(vt, ctx.vix_prev_close)
    iv = cut(ctx.iv)
    ivt = F.last_valid(iv, t, 3, True) if iv is not None else NAN
    iv0 = F.last_valid(iv, 5, 0, True) if iv is not None and t >= 5 else NAN
    out["atm_iv"] = ivt
    out["atm_iv_chg"] = ivt - iv0 if np.isfinite(ivt) and np.isfinite(iv0) else NAN
    out["strad_vs_0920"] = float(cand["strad"]) if np.isfinite(cand.get("strad", NAN)) else NAN
    iv_exact = float(iv[t]) if iv is not None and np.isfinite(iv[t]) else NAN      # R196's gates read IV at t itself
    out["fk_park30"] = vol_ratio(parkinson_rv_pct(h, l, t), iv_exact)
    out["fk_semi30"] = vol_ratio(semi_vol_pct(c, side), iv_exact)
    # ---- option chain (ATM at t and one strike each side; own = the bought type)
    k0, step = cand.get("strike", NAN), float(cand["step"])
    if np.isfinite(k0):
        ks = (k0 - step, k0, k0 + step)
        ce = [cut(ctx.oi[("C", k)]) for k in ks if ("C", k) in ctx.oi]
        pe = [cut(ctx.oi[("P", k)]) for k in ks if ("P", k) in ctx.oi]
        ce = ce if len(ce) == 3 else []
        pe = pe if len(pe) == 3 else []
    else:
        ce = pe = []
    own, opp = (ce, pe) if side > 0 else (pe, ce)
    for k in (15, 30):
        out[f"oi_chg{k}_own"] = F.oi_change(own, t, k) if own else NAN
        out[f"oi_chg{k}_opp"] = F.oi_change(opp, t, k) if opp else NAN
    out["pcr3"] = F.pcr(pe, ce, t) if (pe and ce) else NAN
    v = cut(cand.get("v"))
    vs = F.vol_sum(v, t, 5) if v is not None else NAN
    out["opt_vol5_lots"] = vs / cand["qty"] if np.isfinite(vs) and cand.get("qty", 0) > 0 else NAN
    # ---- calendar
    d = date.fromordinal(ctx.d_ord)
    out["minute_of_day"] = float(done - OPEN_M)           # minutes after 09:15 at the bar's close
    out["dte"] = F.dte_trading(ctx.d_ord, ctx.expiries, ctx.sessions)
    out["monthly_expiry"] = F.is_monthly_expiry(F.next_expiry(ctx.d_ord, ctx.expiries), ctx.expiries)
    out["weekday"] = float(d.weekday())
    out["era_post"] = float(F.era_of(d))
    # ---- Liquidity's own
    out["book_minutes"] = float(tf)
    a0 = max(0, t - tf + 1)
    first, gap = subbar_order(h[a0:t + 1], l[a0:t + 1], side)
    out["subbar_against_first"] = first
    out["subbar_gap"] = gap
    htf = HTF_OF[ctx.und] * (1 if tf == 5 else 2)
    out["htf_agree"] = htf_agree(o, c, t, htf, side)
    other = [b for b in ctx.book_sigs if b != cand["book"]]
    out["other_book_same_side"] = float(sum(other_book_same_side(ctx.book_sigs[b], done, side) for b in other)) \
        if other else NAN
    return out


FEATURES = ("book_atr_pct", "break_atr", "opp_wick", "body_share", "ret5_dir", "ret15_dir", "ret60_dir", "day_range",
            "gap_dir", "prev_range", "dist_high", "dist_low", "breadth5", "breadth15", "vix", "vix_chg", "atm_iv",
            "atm_iv_chg", "strad_vs_0920", "fk_park30", "fk_semi30", "oi_chg15_own", "oi_chg15_opp", "oi_chg30_own",
            "oi_chg30_opp", "pcr3", "opt_vol5_lots", "minute_of_day", "dte", "monthly_expiry", "weekday", "era_post",
            "book_minutes", "subbar_against_first", "subbar_gap", "htf_agree", "other_book_same_side")
