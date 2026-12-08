"""R222 study (PREREG.md): 461 hedged option-selling variants (iron condor / fly, directional credit spreads, hedged
straddle / strangle, context filters) on NIFTY / SENSEX weekly options, 1 lot, 2 Aug 2021 - 13 Nov 2026; one BH pass;
each family's best gets the eight standard tests.

    python3 research/hunt/r222_hedged_selling/r222study.py coverage   # strike coverage per year (no outcome)
    python3 research/hunt/r222_hedged_selling/r222study.py run        # -> results/*.json, all_variants.csv.gz

Signal source: the index (entry times, strikes from the index close, the direction rules, R220's S105 / S106 / S022 on
the index); India VIX and the gap as context filters only. Exits on the structure's own premium (r222sim).
Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R220 = HERE.parent / "r220_online_backtest"
for p in (str(HERE), str(R220), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220data as DA  # noqa: E402
import r220ind as I  # noqa: E402
import r220sig as SG  # noqa: E402
import r220study as R20  # noqa: E402
import r222sim as SM  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
EVENTS = HERE.parent / "r98" / "events.csv"
N = 375
LAST = 314                       # 14:30: no decision later
CAP0, FLOOR = 50_000.0, 25_000.0
YEARS = {"NIFTY": tuple(range(2021, 2027)), "SENSEX": tuple(range(2023, 2027))}
WF_BLOCKS = (2022, 2023, 2024, 2025, 2026)
EMBARGO, MIN_TRAIN = 5, 30
N_TWINS, TWIN_SEED = 200, 222
ENTRY = {"09:20": 5, "10:00": 45, "11:00": 105, "13:00": 225}     # fill rows; the decision is the row before
E6 = (("T30", "S1"), ("T30", "S2"), ("T50", "S1"), ("T50", "S1.5"), ("T50", "S2"), ("T50", "Smax"))
TGT = {"T30": 0.3, "T50": 0.5}
STOP = {"S1": 1.0, "S1.5": 1.5, "S2": 2.0, "Smax": -1.0}
TGT_AX, STOP_AX = ("T30", "T50"), ("S1", "S1.5", "S2", "Smax")
DIRS = ("D1first15", "D2first30", "D3ema", "D4prevday", "D5S105", "D6S106", "D7S022", "D8neutral_put", "D9neutral_call")
LEGSTOPS = ("L25", "L40", "L50", "COMB")
FILTERS = ("X1vix_ge12", "X2vix_le20", "X3vix_falling", "X4gap_le05", "X5gap_le10", "X6no_event", "X7combo")


# ================================================================================================ the variants
def variants() -> list[dict]:
    V = []

    def add(**v):
        v.setdefault("filt", None)
        v["id"] = "|".join(f"{k}={v[k]}" for k in ("fam", "und", "days", "entry", "dir", "s", "w", "exit", "filt")
                           if v.get(k) is not None)
        V.append(v)

    E = list(ENTRY)
    for a, en in enumerate(E):                       # 1a NIFTY expiry day
        for b, s in enumerate((0, 100, 200)):
            for c, w in enumerate((100, 200, 300)):
                for t, st in E6:
                    add(fam="1a", und="NIFTY", days="exp", entry=en, dir="both", s=s, w=w, exit=f"{t}/{st}",
                        cell=(a, b, c, TGT_AX.index(t), STOP_AX.index(st)))
    for fam, days in (("1b", "dte1"), ("1c", "dte24")):
        for a, en in enumerate(E):
            for b, s in enumerate((0, 100, 200)):
                for c, w in enumerate((100, 200, 300)):
                    add(fam=fam, und="NIFTY", days=days, entry=en, dir="both", s=s, w=w, exit="T50/S1.5", cell=(a, b, c))
    for a, en in enumerate(E):                       # 1d SENSEX expiry day
        for b, s in enumerate((0, 300)):
            for c, w in enumerate((300, 600)):
                add(fam="1d", und="SENSEX", days="exp", entry=en, dir="both", s=s, w=w, exit="T50/S1.5", cell=(a, b, c))
    for a, d in enumerate(DIRS):                     # 2 directional spreads
        for b, s in enumerate((0, 100)):
            for c, w in enumerate((100, 200)):
                for e, x in enumerate(("T50/S1", "T50/S2")):
                    add(fam="2", und="NIFTY", days="non", entry=None, dir=d, s=s, w=w, exit=x, cell=(a, b, c, e))
    for a, en in enumerate(("09:20", "10:00")):      # 3 hedged straddle / strangle
        for b, s in enumerate((0, 100)):
            for c, w in enumerate((200, 300)):
                for e, x in enumerate(LEGSTOPS):
                    for f, days in enumerate(("exp", "non")):
                        add(fam="3", und="NIFTY", days=days, entry=en, dir="both", s=s, w=w, exit=x, cell=(a, b, c, e, f))
    bases = (dict(base="B1", und="NIFTY", days="exp", entry="10:00", dir="both", s=100, w=200, exit="T50/S1.5"),
             dict(base="B2", und="NIFTY", days="non", entry=None, dir="D3ema", s=100, w=200, exit="T50/S1"),
             dict(base="B3", und="NIFTY", days="non", entry="09:20", dir="both", s=0, w=200, exit="L25"))
    for bb in bases:                                 # 4 filters
        for a, f in enumerate(FILTERS):
            add(fam="4", filt=f, cell=(a,), **bb)
    return V


def family(v) -> str:
    return v["fam"][0]


def exit_params(v) -> tuple:
    """(tgt_f, stop_k, leg_f, comb_f) for simulate."""
    x = v["exit"]
    if x.startswith("L"):
        return -1.0, -1.0, int(x[1:]) / 100.0, -1.0
    if x == "COMB":
        return -1.0, -1.0, -1.0, 1.25
    t, s = x.split("/")
    return TGT[t], STOP[s], -1.0, -1.0


def n_short_widths(v):
    if v["fam"] == "2" or v.get("base") == "B2":
        return 1, (v["w"],)
    return 2, (v["w"], v["w"])


def on_expiry(v) -> bool:
    return v["days"] in ("exp", "dte1", "dte24")


# ================================================================================================ market helpers
@lru_cache(maxsize=None)
def market(und):
    return DA.market(und)


@lru_cache(maxsize=None)
def cycle(und):
    """Per day: the index of the next expiry-flagged day (>= it) and DTE in sessions (-1 when none)."""
    m = market(und)
    nd = len(m.days)
    nxt = np.full(nd, -1)
    j = -1
    for i in range(nd - 1, -1, -1):
        if m.exp[i]:
            j = i
        nxt[i] = j
    dte = np.where(nxt >= 0, nxt - np.arange(nd), -1)
    return nxt, dte


@lru_cache(maxsize=None)
def events() -> frozenset:
    e = pd.read_csv(EVENTS)
    e = e[e.category.isin(["RBI", "BUDGET", "ELECTION"])]
    return frozenset(date.fromisoformat(s).toordinal() for s in e.session)


def _last_valid(a):
    k = np.flatnonzero(np.isfinite(a))
    return float(a[k[-1]]) if len(k) else np.nan


def _first_valid(a):
    k = np.flatnonzero(np.isfinite(a))
    return float(a[k[0]]) if len(k) else np.nan


# ================================================================================================ decisions (index only)
def ema_dirs(idx: np.ndarray) -> np.ndarray:
    """D3: per day, sign(EMA20 - EMA50) of 5-minute closes (a continuous series across sessions) at the bar closing at
    09:59 (rows 40 - 44). Reads only rows <= 44 of the day and earlier days."""
    nd = idx.shape[0]
    C = idx[:, 3]
    a20, a50 = 2 / 21, 2 / 51
    e20 = e50 = np.nan
    out = np.zeros(nd, int)
    for i in range(nd):
        for b in range(75):
            c = C[i, 5 * b + 4]
            if np.isfinite(c):
                e20 = c if e20 != e20 else e20 + a20 * (c - e20)
                e50 = c if e50 != e50 else e50 + a50 * (c - e50)
            if b == 8:
                out[i] = int(np.sign(e20 - e50)) if np.isfinite(c) and e20 == e20 else 0
    return out


def sig_first(sid: str, und: str, ctx=None) -> dict:
    """R220 strategy sid at setting 0 on the index: the day's first entry (decision row <= 14:30) -> {day: (t, side)}."""
    if ctx is None:
        ev = R20.signals(sid, 0)[und]
    else:
        with np.errstate(all="ignore"):
            ev = SG.STRATS[sid](ctx, R20.settings(next(x for x in R20.catalog()["strategies"] if x["id"] == sid))[0])
    out = {}
    for i, t, sd in zip(ev["i"].tolist(), ev["t"].tolist(), ev["side"].tolist()):
        if t > LAST:
            continue
        if i not in out or t < out[i][0]:
            out[i] = (t, sd)
    return out


def decide(v: dict, idx, exp, vix, hasopt, dte, nxt, days, sig=None) -> list:
    """Every (day i, decision row t, side, last day of the hold) of variant v from index arrays only. side 0 = both
    sides (condor / fly / straddle), +1 = bull put spread, -1 = bear call spread. sig: {i: (t, side)} for D5 - D7."""
    nd = idx.shape[0]
    out = []
    d3 = ema_dirs(idx) if v["dir"] == "D3ema" else None
    ev = events() if v.get("filt") in ("X6no_event", "X7combo") else None
    for i in range(nd):
        if not hasopt[i]:
            continue
        if v["days"] == "exp" and not exp[i]:
            continue
        if v["days"] == "non" and exp[i]:
            continue
        end_i = i
        if v["days"] == "dte1":
            if dte[i] != 1:
                continue
            end_i = nxt[i]
        elif v["days"] == "dte24":
            if not 2 <= dte[i] <= 4:
                continue
            if i > 0 and 2 <= dte[i - 1] <= 4 and nxt[i - 1] == nxt[i]:
                continue                                     # not the cycle's first such session
            end_i = nxt[i]
        if not all(hasopt[i:end_i + 1]):
            continue
        d = v["dir"]
        side = 0
        if v.get("entry"):
            t = ENTRY[v["entry"]] - 1
        elif d in ("D1first15", "D2first30"):
            t = 14 if d == "D1first15" else 29
            o, c = _first_valid(idx[i, 0, :t + 1]), idx[i, 3, t]
            side = int(np.sign(c - o)) if np.isfinite(c) and np.isfinite(o) else 0
            if side == 0:
                continue
        elif d == "D3ema":
            t, side = 44, int(d3[i])
            if side == 0:
                continue
        elif d == "D4prevday":
            t = 4
            if i == 0:
                continue
            po, pc = _first_valid(idx[i - 1, 0]), _last_valid(idx[i - 1, 3])
            side = int(np.sign(pc - po)) if np.isfinite(po) and np.isfinite(pc) else 0
            if side == 0:
                continue
        elif d in ("D5S105", "D6S106", "D7S022"):
            if sig is None or i not in sig:
                continue
            t, side = sig[i]
        elif d == "D8neutral_put":
            t, side = 44, 1
        elif d == "D9neutral_call":
            t, side = 44, -1
        else:
            raise ValueError(d)
        if not np.isfinite(idx[i, 3, t]):
            continue
        f = v.get("filt")
        if f is not None and not filter_ok(f, i, t, idx, vix, days, end_i, ev):
            continue
        out.append((i, t, side, end_i))
    return out


def filter_ok(f, i, t, idx, vix, days, end_i, ev) -> bool:
    vx = _last_valid(vix[i, :t + 1]) if vix is not None else np.nan
    pv = _last_valid(vix[i - 1]) if (vix is not None and i > 0) else np.nan
    o = _first_valid(idx[i, 0, :t + 1])
    pc = _last_valid(idx[i - 1, 3]) if i > 0 else np.nan
    gap = abs(o / pc - 1) * 100 if np.isfinite(o) and np.isfinite(pc) else np.nan
    no_event = not any(int(days[j]) in ev for j in range(i, end_i + 1)) if ev is not None else True
    if f == "X1vix_ge12":
        return bool(np.isfinite(vx) and vx >= 12)
    if f == "X2vix_le20":
        return bool(np.isfinite(vx) and vx <= 20)
    if f == "X3vix_falling":
        return bool(np.isfinite(vx) and np.isfinite(pv) and vx <= pv)
    if f == "X4gap_le05":
        return bool(np.isfinite(gap) and gap <= 0.5)
    if f == "X5gap_le10":
        return bool(np.isfinite(gap) and gap <= 1.0)
    if f == "X6no_event":
        return no_event
    if f == "X7combo":
        return bool(np.isfinite(vx) and vx <= 20 and np.isfinite(gap) and gap <= 1.0 and no_event)
    raise ValueError(f)


def sig_for(v):
    return {"D5S105": "S105", "D6S106": "S106", "D7S022": "S022"}.get(v["dir"])


def decisions(v) -> list:
    m = market(v["und"])
    nxt, dte = cycle(v["und"])
    sid = sig_for(v)
    sig = sig_first(sid, v["und"]) if sid else None
    vix = m.extras.get("vix") if m.extras else None
    return decide(v, m.idx, m.exp, vix, m.hasopt, dte, nxt, m.days, sig)


# ================================================================================================ legs and packing
def legs(atm: float, side: int, s: float, w: float):
    """(isC, K, sgn, grp) in the order wings first: side 0 = condor / fly / straddle-with-wings, +1 bull put, -1 bear call."""
    L = []
    if side in (0, -1):
        L.append((True, atm + s + w, 1, 0))
    if side in (0, 1):
        L.append((False, atm - s - w, 1, 1))
    if side in (0, -1):
        L.append((True, atm + s, -1, 0))
    if side in (0, 1):
        L.append((False, atm - s, -1, 1))
    return L


def pack(m, i, end_i, t, side, s, w):
    """The legs' paths over sessions i..end_i, or None when a leg is not listed on the entry day."""
    atm = float(np.round(m.idx[i, 3, t] / m.step) * m.step)
    lg = legs(atm, side, s, w)
    nday = end_i - i + 1
    R = nday * N
    Pl = np.full((len(lg), 5, R), np.nan)
    for k, (isc, K, sg, g) in enumerate(lg):
        for dd in range(nday):
            r = m.row(i + dd, 0 if isc else 1, K)
            if r < 0:
                if dd == 0:
                    return None
                continue
            Pl[k, :, dd * N:(dd + 1) * N] = m.P[r]
    S = np.concatenate([m.idx[j, 3] for j in range(i, end_i + 1)]).astype(np.float64)
    arr = dict(Pl=Pl, sgn=np.array([x[2] for x in lg], np.int64), grp=np.array([x[3] for x in lg], np.int64),
               isC=np.array([x[0] for x in lg], np.bool_), K=np.array([x[1] for x in lg], np.float64), S=S,
               e=t + 1, end=(nday - 1) * N + SM.SQ, atm=atm)
    return arr


def price_one(m, und, i, end_i, t, side, v, costs=("2x", "1x", "tail")):
    """Simulate one structure and price it; None when the legs are not listed."""
    s, w = v["s"], v["w"]
    a = pack(m, i, end_i, t, side, s, w)
    if a is None:
        return None
    tg, sk, lf, cf = exit_params(v)
    qty = float(m.qty[i])
    rs, ef, Eraw, xrow, Xraw, xstop, stale = SM.simulate(a["Pl"], a["sgn"], a["grp"], a["isC"], a["K"], a["S"], a["e"],
                                                          a["end"], qty, tg, sk, lf, cf, SM.CAP)
    out = dict(i=i, t=t, side=side, end_i=end_i, why=int(rs), ef=int(ef), atm=a["atm"], qty=qty, day=int(m.days[i]))
    if rs in (SM.R_NOFILL, SM.R_NOCREDIT):
        return out
    xr = int(xrow.max())
    out["xday"] = int(m.days[i + xr // N])
    out["xrow"] = xr
    out["stale"] = int(stale.sum())
    out["credit_raw"] = float(-(a["sgn"] * Eraw).sum())
    bse = und == "SENSEX"
    dn_e = SM.dn(out["day"])
    dn_x = SM.dn(out["xday"])
    for c in costs:
        re, rx = SM.fills(a["Pl"], a["sgn"], ef, Eraw, xrow, Xraw, xstop, qty, "2x" if c == "tail" else c, tail=(c == "tail"))
        out["net_" + c] = SM.net(a["sgn"], re, rx, qty, dn_e, dn_x, bse)
    return out


# ================================================================================================ one variant
def run_variant(v) -> tuple[pd.DataFrame, dict]:
    m = market(v["und"])
    D = decisions(v)
    rows, nofill, nolist = [], 0, 0
    busy_until = -1
    for (i, t, side, end_i) in D:
        if i <= busy_until:
            continue
        r = price_one(m, v["und"], i, end_i, t, side, v)
        if r is None:
            nolist += 1
            continue
        if r["why"] in (SM.R_NOFILL, SM.R_NOCREDIT):
            nofill += 1
            continue
        busy_until = i + r["xrow"] // N
        spot = float(m.idx[i, 3, t])
        ns, wd = n_short_widths(v)
        r["margin"] = SM.margin(spot, r["qty"], ns, wd, on_expiry(v), date.fromordinal(r["day"]))
        rows.append(r)
    tr = pd.DataFrame(rows)
    return tr, dict(decisions=len(D), not_listed=nolist, no_fill=nofill)


@lru_cache(maxsize=None)
def calendar(und) -> np.ndarray:
    m = market(und)
    return np.array([int(d) for d, h in zip(m.days, m.hasopt) if h], np.int64)


def day_series(tr, und, col="net_2x") -> np.ndarray:
    cal = calendar(und)
    out = np.zeros(len(cal))
    if len(tr):
        s = tr.groupby("xday")[col].sum()
        pos = {int(d): k for k, d in enumerate(cal)}
        for d, x in s.items():
            out[pos[int(d)]] += x
    return out


@lru_cache(maxsize=None)
def gap_days(und, k=5) -> list:
    """The k largest |open / previous close - 1| sessions of the index (ordinals)."""
    m = market(und)
    g = []
    for i in range(1, len(m.days)):
        o, pc = _first_valid(m.idx[i, 0]), _last_valid(m.idx[i - 1, 3])
        if np.isfinite(o) and np.isfinite(pc):
            g.append((abs(o / pc - 1), int(m.days[i]), round((o / pc - 1) * 100, 2)))
    g.sort(reverse=True)
    return [(d, p) for _, d, p in g[:k]]


def mc_tail(ds_tail: np.ndarray, inject: np.ndarray, n=10_000, seed=5) -> float:
    """Ruin on the tail stress: resampled days (tail-priced), each path also replaying `inject` (the variant's worst days
    and its largest-gap days) once each at random places. P(equity from Rs 50,000 ever <= Rs 25,000)."""
    x = np.asarray(ds_tail, float)
    if not len(x) or not np.any(x):
        return 0.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    P = x[idx]
    k = len(inject)
    if k:
        for r in range(n):
            pos = rng.choice(len(x), size=min(k, len(x)), replace=False)
            P[r, pos] = inject[:len(pos)]
    eq = CAP0 + np.cumsum(P, axis=1)
    return float((eq.min(axis=1) <= FLOOR).mean())


def summarise(v, tr, info, mc_n=1000) -> dict:
    und = v["und"]
    ns, wd = n_short_widths(v)
    r = dict(id=v["id"], fam=v["fam"], und=und, days=v["days"], entry=v.get("entry"), dir=v["dir"], s=v["s"], w=v["w"],
             exit=v["exit"], filt=v.get("filt"), trades=int(len(tr)), **info)
    r["margin_today"] = round(SM.margin_today(und, ns, wd, on_expiry(v)))
    r["eligible"] = bool(r["margin_today"] <= SM.LIMIT)
    yrs = YEARS[und]
    if len(tr):
        n2 = tr.net_2x.values
        r.update(win=round(float((n2 > 0).mean()), 4), avg_win=round(float(n2[n2 > 0].mean())) if (n2 > 0).any() else 0,
                 avg_loss=round(float(n2[n2 <= 0].mean())) if (n2 <= 0).any() else 0,
                 net2=round(float(n2.sum())), net1=round(float(tr.net_1x.sum())), net_tail=round(float(tr.net_tail.sum())),
                 margin_max=round(float(tr.margin.max())), over50k=round(float((tr.margin > SM.LIMIT).mean()), 4),
                 stale_exits=int((tr.stale > 0).sum()), credit_med=round(float(tr.credit_raw.median()), 2))
        st = RB.stats(n2, [date.fromordinal(int(d)) for d in tr.xday])
        r.update(worst_day=st["worst_day"], worst_month=st["worst_month"], max_dd=st["max_dd"])
        why = tr.why.map(SM.REASONS).value_counts()
        r["exits"] = {k: int(x) for k, x in why.items()}
    else:
        r.update(win=None, avg_win=None, avg_loss=None, net2=0, net1=0, net_tail=0, margin_max=None, over50k=None,
                 stale_exits=0, credit_med=None, worst_day=None, worst_month=None, max_dd=0, exits={})
    xy = np.array([date.fromordinal(int(d)).year for d in tr.xday]) if len(tr) else np.zeros(0, int)
    for y in range(2021, 2027):
        mm = xy == y
        r[f"y_{y}"] = round(float(tr.net_2x.values[mm].sum())) if mm.any() else 0
        r[f"n_{y}"] = int(mm.sum())
    r["years_profit"] = int(sum(r[f"y_{y}"] > 0 for y in yrs))
    r["years_n"] = len(yrs)
    ds = day_series(tr, und)
    r["ruin"] = RB.mc_days(ds, n=mc_n, start_capital=CAP0, floor=FLOOR)["p_hit_floor"] if len(tr) else 0.0
    r["p"] = R20.signflip_p(ds) if len(tr) else 1.0
    return r


# ================================================================================================ walk-forward
def walk_forward(V, rows, trades) -> dict:
    """Per family (1 - 4), per block year Y: the family's variant with the best 2x net before the cut (5 trading days'
    embargo before 1 Jan Y; >= 30 trades) is scored on Y."""
    cal = sorted(set(calendar("NIFTY")) | set(calendar("SENSEX")))
    out = {}
    for fam in ("1", "2", "3", "4"):
        fv = [v for v in V if family(v) == fam]
        res = {}
        for Y in WF_BLOCKS:
            before = [d for d in cal if d < date(Y, 1, 1).toordinal()]
            cut = before[-EMBARGO]
            best, key = None, None
            for v in fv:
                tr = trades[v["id"]]
                if not len(tr):
                    continue
                mm = tr.xday.values < cut
                if mm.sum() < MIN_TRAIN:
                    continue
                kk = (round(float(tr.net_2x.values[mm].sum()), 2), -int(mm.sum()))
                if key is None or kk > key:
                    best, key = v, kk
            if best is None:
                res[str(Y)] = dict(pick=None, net=None, trades=0)
                continue
            tr = trades[best["id"]]
            yy = np.array([date.fromordinal(int(d)).year for d in tr.xday])
            mm = yy == Y
            res[str(Y)] = dict(pick=best["id"], train_net=key[0], net=round(float(tr.net_2x.values[mm].sum())),
                               net_1x=round(float(tr.net_1x.values[mm].sum())), trades=int(mm.sum()))
        res["all_blocks_profit"] = all((res[str(Y)]["net"] or 0) > 0 for Y in WF_BLOCKS)
        res["total"] = int(sum((res[str(Y)]["net"] or 0) for Y in WF_BLOCKS))
        out[fam] = res
    return out


# ================================================================================================ twins and look-ahead
def twins(v, tr, n=N_TWINS, seed=TWIN_SEED) -> dict:
    """Random-entry twins: each real trade's day (and hold) kept, the decision minute uniform in 09:19 - 14:30 (rows 4 -
    314), family 2 also a random side; the same structure, exits and costs (2x), summed. p = robust.twin_p."""
    rng = np.random.default_rng(seed)
    m = market(v["und"])
    sums = []
    for _ in range(n):
        tot = 0.0
        for i, end_i, side in zip(tr.i.values, tr.end_i.values, tr.side.values):
            for _try in range(4):
                t = int(rng.integers(4, LAST + 1))
                sd = int(side) if side == 0 else (1 if rng.random() < 0.5 else -1)
                if not np.isfinite(m.idx[i, 3, t]):
                    continue
                r = price_one(m, v["und"], int(i), int(end_i), t, sd, v, costs=("2x",))
                if r is None or r["why"] in (SM.R_NOFILL, SM.R_NOCREDIT):
                    continue
                tot += r["net_2x"]
                break
        sums.append(tot)
    real = float(tr.net_2x.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))))


def _decide_slice(v, sl, cut=None, seed=0):
    """decide() on a slice of sessions, optionally with every index minute and VIX value after the cut (k, r) replaced
    by noise; R220 signals rebuilt on the same (scrambled) slice."""
    m = market(v["und"])
    nxt, dte = cycle(v["und"])
    idx = np.array(m.idx[sl], float)
    vix = np.array(m.extras["vix"][sl], float) if m.extras else None
    if cut is not None:
        k, r = cut
        rng = np.random.default_rng(seed)
        z = np.nanmean(idx[:, 3]) + (np.nanstd(idx[:, 3]) + 1) * rng.normal(size=idx[:, 3].shape)
        for q in range(4):
            x = idx[:, q]
            zz = z + rng.normal(size=z.shape) * 0.1
            x[k, r + 1:] = zz[k, r + 1:]
            x[k + 1:] = zz[k + 1:]
        if vix is not None:
            zv = np.nanmean(vix) + (np.nanstd(vix) + 1) * rng.normal(size=vix.shape)
            vix[k, r + 1:] = zv[k, r + 1:]
            vix[k + 1:] = zv[k + 1:]
    base = sl.start
    nx = np.where(nxt[sl] >= 0, nxt[sl] - base, -1)
    sid = sig_for(v)
    sig = None
    if sid:
        ex = {kk: np.array(a[sl], float) for kk, a in m.extras.items()}
        if vix is not None:
            ex["vix"] = vix
        av = np.array(R20.ctx(v["und"]).atmvol[sl], float)
        if cut is not None:
            k, r = cut
            rng = np.random.default_rng(seed + 1)
            za = np.nanmean(av) + (np.nanstd(av) + 1) * rng.normal(size=av.shape)
            av[k, r + 1:] = za[k, r + 1:]
            av[k + 1:] = za[k + 1:]
            for kk, a in ex.items():
                if kk == "vix":
                    continue
                za = np.nanmean(a) + (np.nanstd(a) + 1) * rng.normal(size=a.shape)
                if a.ndim == 2:
                    a[k, r + 1:] = za[k, r + 1:]
                    a[k + 1:] = za[k + 1:]
                else:
                    a[k + 1:] = za[k + 1:]
        c = I.Ctx(idx, m.days[sl], m.exp[sl], ex, v["und"], av)
        sig = sig_first(sid, v["und"], c)
    D = decide(v, idx, m.exp[sl], vix, m.hasopt[sl], dte[sl], nx, m.days[sl], sig)
    out = []
    for (i, t, side, end_i) in D:
        atm = float(np.round(idx[i, 3, t] / market(v["und"]).step) * market(v["und"]).step)
        out.append((i, t, side, int(min(end_i, len(idx) - 1)), atm))
    return out


def lookahead(v, checks=24, seed=7, span=30) -> dict:
    """Scramble guard: on random 30-session slices, every index minute and VIX value after a random cut is replaced by
    noise (twice); no decision (day, row, side, ATM strike) at or before the cut may change."""
    rng = np.random.default_rng(seed)
    m = market(v["und"])
    done = changed = 0
    while done < checks:
        a = int(rng.integers(1, len(m.days) - span))
        sl = slice(a, a + span)
        k = int(rng.integers(3, span))
        r = int(rng.integers(0, LAST + 1))
        base = [x for x in _decide_slice(v, sl) if (x[0], x[1]) <= (k, r)]
        for tr_ in range(2):
            got = [x for x in _decide_slice(v, sl, (k, r), int(rng.integers(0, 10 ** 9))) if (x[0], x[1]) <= (k, r)]
            done += 1
            if [x[:3] + (x[4],) for x in base] != [x[:3] + (x[4],) for x in got]:
                changed += 1
    return dict(checked=done, changed=changed)


# ================================================================================================ commands
def neighbours(V, v):
    out = []
    for w in V:
        if w["fam"] != v["fam"] or w.get("base") != v.get("base") or len(w["cell"]) != len(v["cell"]):
            continue
        d = [k for k in range(len(v["cell"])) if w["cell"][k] != v["cell"][k]]
        if len(d) == 1 and abs(w["cell"][d[0]] - v["cell"][d[0]]) == 1:
            out.append(w)
    return out


def rank_key(r):
    return (not r["eligible"], -(r["years_profit"] / r["years_n"]), r["q"], -r["net2"])


def cmd_coverage():
    out = {}
    for und in ("NIFTY", "SENSEX"):
        m = market(und)
        yrs = np.array([date.fromordinal(int(d)).year for d in m.days])
        res = {}
        for lab, row in (("09:20", 5), ("10:00", 45), ("13:00", 225)):
            for kk in range(0, 13):
                pts = int(kk * m.step)
                for y in range(2021, 2027):
                    ok = []
                    for i in np.flatnonzero((yrs == y) & m.hasopt):
                        c = m.idx[i, 3, row - 1]
                        if not np.isfinite(c):
                            continue
                        atm = np.round(c / m.step) * m.step
                        good = all(m.row(i, sd, atm + sg * kk * m.step) >= 0 and
                                   np.isfinite(m.P[m.row(i, sd, atm + sg * kk * m.step), 0, row:row + 3]).any()
                                   for sd in (0, 1) for sg in (1, -1))
                        ok.append(good)
                    if ok:
                        res.setdefault(lab, {}).setdefault(str(pts), {})[str(y)] = round(float(np.mean(ok)), 3)
        out[und] = dict(option_days={str(y): int(((yrs == y) & m.hasopt).sum()) for y in range(2021, 2027)},
                        both_legs_at_offset=res, expiry_days=int(m.exp.sum()))
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "coverage.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({u: out[u]["option_days"] for u in out}))


def cmd_run():
    RES.mkdir(parents=True, exist_ok=True)
    V = variants()
    assert len(V) == 461, len(V)
    rows, trades = [], {}
    t0 = time.time()
    for n, v in enumerate(V):
        tr, info = run_variant(v)
        trades[v["id"]] = tr
        rows.append(summarise(v, tr, info))
        if n % 20 == 0:
            print(n, v["id"], rows[-1]["trades"], rows[-1]["net2"], round(time.time() - t0), flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    el = [k for k, r in enumerate(rows) if r["eligible"]]
    qe = RB.bh([rows[k]["p"] for k in el])
    for k, qq in zip(el, qe):
        rows[k]["q_eligible_only"] = float(qq)
    cache = Path("~/.cache/iraalgo/r222").expanduser()
    cache.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(trades, cache / "trades.pkl")
    pd.to_pickle(rows, cache / "rows.pkl")
    finish(V, rows, trades)


def cmd_finish():
    cache = Path("~/.cache/iraalgo/r222").expanduser()
    finish(variants(), pd.read_pickle(cache / "rows.pkl"), pd.read_pickle(cache / "trades.pkl"))


def finish(V, rows, trades):
    by_id = {r["id"]: r for r in rows}
    Vb = {v["id"]: v for v in V}
    wf = walk_forward(V, rows, trades)
    best = {}
    for fam in ("1", "2", "3", "4"):
        fr = sorted([r for r in rows if r["fam"][0] == fam], key=rank_key)
        r = fr[0]
        v = Vb[r["id"]]
        tr = trades[v["id"]]
        und = v["und"]
        ds2, ds1, dst = (day_series(tr, und, c) for c in ("net_2x", "net_1x", "net_tail"))
        mc = RB.mc_days(ds2, start_capital=CAP0, floor=FLOOR)
        cal = calendar(und)
        worst = np.argsort(dst)[:5]
        gd = gap_days(und)
        pos = {int(d): k for k, d in enumerate(cal)}
        gap_pnl = [dict(day=str(date.fromordinal(d)), gap_pct=g, pnl_2x=round(float(ds2[pos[d]])) if d in pos else None)
                   for d, g in gd]
        inject = np.concatenate([dst[worst], [dst[pos[d]] for d, _ in gd if d in pos and dst[pos[d]] != 0]])
        ruin_tail = mc_tail(dst, inject)
        tw = twins(v, tr)
        lk = lookahead(v)
        nb = neighbours(V, v)
        grid = {Vb[x["id"]]["cell"]: x["net2"] for x in rows if x["fam"] == v["fam"] and Vb[x["id"]].get("base") == v.get("base")}
        w5 = np.argsort(ds2)[:5]
        conds = dict(
            margin_fits_50k=r["eligible"],
            every_year_profit_2x=r["years_profit"] == r["years_n"],
            costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
            walk_forward_every_block=bool(wf[fam]["all_blocks_profit"]),
            ruin_tail_under_10pct=bool(ruin_tail < 0.10),
            signflip_p_lt_005=bool(r["p"] < 0.05),
            twin_p_lt_005=bool(tw["p"] < 0.05),
            bh_q_lt_010=bool(r["q"] < 0.10),
            neighbours_profit=bool(RB.neighbours_ok(grid, v["cell"])),
            lookahead_clean=bool(lk["changed"] == 0),
        )
        best[fam] = dict(**r, mc=mc, mc_1x=RB.mc_days(ds1, start_capital=CAP0, floor=FLOOR), ruin_tail=round(ruin_tail, 4),
                         twins=tw, lookahead=lk, walk_forward=wf[fam], conds=conds, passed=all(conds.values()),
                         neighbours={x["id"]: by_id[x["id"]]["net2"] for x in nb},
                         worst5=[dict(day=str(date.fromordinal(int(cal[k]))), pnl_2x=round(float(ds2[k]))) for k in w5],
                         gap_days=gap_pnl)
        print("best", fam, r["id"], r["years_profit"], r["net2"], r["q"], tw["p"], ruin_tail, conds, flush=True)
    # look-ahead on every sub-family's first variant and every direction / filter (one pass each, for the record)
    look_all = {}
    seen = set()
    for v in V:
        key = (v["fam"], v["dir"], v.get("filt"), v["days"])
        if key in seen:
            continue
        seen.add(key)
        look_all["|".join(str(x) for x in key)] = lookahead(v, checks=6, seed=11)
    write_outputs(rows, best, wf, look_all)


def write_outputs(rows, best, wf, look_all):
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if w is None or w != w else f"{w[0]}:{w[1]}")
    df["exits"] = df.exits.apply(json.dumps)
    cols = ["id", "fam", "und", "days", "entry", "dir", "s", "w", "exit", "filt", "eligible", "margin_today",
            "margin_max", "over50k", "trades", "decisions", "not_listed", "no_fill", "stale_exits", "credit_med", "win",
            "avg_win", "avg_loss", "net1", "net2", "net_tail"] + [f"y_{y}" for y in range(2021, 2027)] + \
        [f"n_{y}" for y in range(2021, 2027)] + ["years_profit", "years_n", "worst_day", "worst_month", "max_dd", "ruin",
                                                 "p", "q", "q_eligible_only", "exits"]
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df[cols].to_csv(f, index=False)
    fam_counts = df.groupby(df.fam.str[0]).size().to_dict()
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        variants=len(df), by_family={k: int(x) for k, x in fam_counts.items()},
        by_subfamily={k: int(x) for k, x in df.groupby("fam").size().items()},
        eligible=int(df.eligible.sum()),
        traded=int((df.trades > 0).sum()),
        profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
        profitable_2x_eligible=int(((df.net2 > 0) & df.eligible).sum()),
        every_year_2x=int((df.years_profit == df.years_n).sum()),
        every_year_2x_eligible=int(((df.years_profit == df.years_n) & df.eligible).sum()),
        q_lt_010=int((df.q < 0.10).sum()), min_q=float(df.q.min()), min_p=float(df.p.min()),
        min_q_eligible_only=float(df.q_eligible_only.min()),
        ruin_lt_010=int((df.ruin < 0.10).sum()),
        by_year_profitable={str(y): int((df[f"y_{y}"] > 0).sum()) for y in range(2021, 2027)},
        years_profit_hist={str(k): int(v) for k, v in df.years_profit.value_counts().sort_index().items()},
        wf_all_blocks=[f for f, w in wf.items() if w["all_blocks_profit"]],
        any_passed=any(b["passed"] for b in best.values()),
        lookahead_all={"checked": sum(x["checked"] for x in look_all.values()),
                       "changed": sum(x["changed"] for x in look_all.values()),
                       "by_key_changed": {k: x["changed"] for k, x in look_all.items() if x["changed"]}},
        gap_days={u: [(str(date.fromordinal(d)), g) for d, g in gap_days(u)] for u in ("NIFTY", "SENSEX")},
    )
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "best.json").write_text(json.dumps(dict(rank_rule="eligible first, then share of years profitable at 2x, BH q,"
                                                   " 2x net", best=best), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    print(json.dumps({k: v for k, v in summ.items() if k not in ("lookahead_all",)}, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"coverage": cmd_coverage, "run": cmd_run, "finish": cmd_finish}.get(a, lambda: sys.exit(__doc__))()
