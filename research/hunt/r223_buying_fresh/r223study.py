"""R223 study runner (PREREG.md). Research only.

    python3 -I research/hunt/r223_buying_fresh/r223study.py calib     # k(DTE) and skew on Apr - Dec 2024 (real layer)
    python3 -I research/hunt/r223_buying_fresh/r223study.py run       # every variant, both layers, every test
    python3 -I research/hunt/r223_buying_fresh/r223study.py locked    # the locked slice, once, after `run`

Every structure is priced once for every possible entry session ("tables"), then each variant walks its own entries over
the table (one position at a time). Twins draw random sessions from the same table. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import pickle
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT / "research"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r223data as RD  # noqa: E402
import r223price as RP  # noqa: E402
import r223sig as RS  # noqa: E402
from validation import robust  # noqa: E402

OUT = HERE / "results"
CACHE = RD.C
P_START = date(2009, 1, 1)
CAP0, FLOOR = 50_000.0, 25_000.0


# ------------------------------------------------------------------------------------------------ the grid (PREREG section 4)
def structures():
    """key -> (legs_off, hold, stop, target, exp_rule kind)."""
    S = {}
    for h in (1, 2, 3):
        S[f"STR_h{h}_s30"] = ([(0, 0), (1, 0)], h, 0.30, None, "before")
        S[f"STR_h{h}_s30t40"] = ([(0, 0), (1, 0)], h, 0.30, 0.40, "before")
    for h in (2, 4):
        for itm in (0, 1):
            S[f"DIR_c_h{h}_i{itm}"] = ([(0, -itm)], h, 0.35, 0.60, "before")
            S[f"DIR_p_h{h}_i{itm}"] = ([(1, itm)], h, 0.35, 0.60, "before")
    for st in ("put", "strangle"):
        for dist in (8, 10):
            for tg, tv in (("3x", 2.0), ("5x", 4.0)):
                legs = [(1, -dist)] + ([(0, dist)] if st == "strangle" else [])
                S[f"TAIL_{st}_d{dist}_{tg}"] = (legs, 10, 0.60, tv, "before")
    for off in (1, 2):
        S[f"EVT_x{off}"] = ([(0, 0), (1, 0)], None, 0.30, None, ("event", off))
    return S


def variants():
    V = []
    for kind, ths in (("rv", (0.9, 1.0, 1.1)), ("pct", (0.20,)), ("har", (1.0, 1.1))):
        for ti, th in enumerate(ths):
            for h in (1, 2, 3):
                for ex in ("s30", "s30t40"):
                    V.append(dict(fam="F1", p=dict(trigger=(kind, th)), struct=f"STR_h{h}_{ex}",
                                  axes=dict(kind=kind, thr=ti, hold=h - 1, exit=0 if ex == "s30" else 1)))
    for ei, evs in enumerate(("RBI", "FOMC", "BE", "ALL")):
        for off in (1, 2):
            V.append(dict(fam="F2", p=dict(events=evs), struct=f"EVT_x{off}", axes=dict(kind=evs, exit=off - 1)))
    for ni, n in enumerate((10, 20, 55)):
        for hi, h in enumerate((2, 4)):
            for itm in (0, 1):
                for vf in (False, True):
                    V.append(dict(fam="F3", p=dict(n=n, vixf=vf), struct=(f"DIR_c_h{h}_i{itm}", f"DIR_p_h{h}_i{itm}"),
                                  axes=dict(kind="all", n=ni, hold=hi, strike=itm, vixf=int(vf))))
    for t in ("nr7", "nr7in", "rvlow"):
        for h in (1, 2, 3):
            V.append(dict(fam="F4", p=dict(trigger=t), struct=f"STR_h{h}_s30", axes=dict(kind=t, hold=h - 1)))
    for trg in ("weekly", "calm"):
        for st in ("put", "strangle"):
            for dist in (8, 10):
                for tg in ("3x", "5x"):
                    V.append(dict(fam="F6", p=dict(trigger=trg), struct=f"TAIL_{st}_d{dist}_{tg}",
                                  axes=dict(kind=f"{trg}-{st}", dist=(0 if dist == 8 else 1), tgt=(0 if tg == "3x" else 1))))
    for j, v in enumerate(V):
        v["id"] = j
        v["name"] = name(v)
    return V


def name(v):
    f, p = v["fam"], v["p"]
    s = v["struct"] if isinstance(v["struct"], str) else v["struct"][0].replace("DIR_c", "DIR")
    if f == "F1":
        k, th = p["trigger"]
        trig = {"rv": f"RV10/VIX>={th}", "pct": f"VIX pct<={th}", "har": f"HAR/VIX>={th}"}[k]
        return f"F1 straddle {trig} {s.replace('STR_', '')}"
    if f == "F2":
        return f"F2 event straddle {p['events']} {s.replace('EVT_', '')}"
    if f == "F3":
        return f"F3 trend {p['n']}-day {'VIX<=median ' if p['vixf'] else ''}{s.replace('DIR_', '')}"
    if f == "F4":
        return f"F4 compression {p['trigger']} {s.replace('STR_', '')}"
    return f"F6 tail {p['trigger']} {s.replace('TAIL_', '')}"


# ------------------------------------------------------------------------------------------------ calibration
def overnight_share(D):
    """g: mean squared open gap / mean squared close-to-close return, NIFTY daily 2009 - 2023 (index only)."""
    yrs = np.array([d.year for d in D.days])
    m = (yrs >= 2009) & (yrs <= 2023)
    gap = np.log(D.o[1:] / D.c[:-1])[m[1:]]
    cc = np.log(D.c[1:] / D.c[:-1])[m[1:]]
    return float(np.mean(gap ** 2) / np.mean(cc ** 2))


def use_trading_clock(D):
    g = overnight_share(D)
    RP.set_clock(RP.TradingClock(D.days, g))
    return g


def calib():
    D = RD.Daily()
    g = use_trading_clock(D)
    R = RD.Real()
    prev = {D.days[i]: D.vix[i - 1] for i in range(1, len(D.days))}
    cal, info = RP.calibrate(R, prev)
    OUT.mkdir(exist_ok=True)
    js = dict(written=now(), window="2024-04-01..2024-12-31", clock="trading (Amendment A)", overnight_share_g=g,
              **cal.to_json(), **info)
    (OUT / "calib.json").write_text(json.dumps(js, indent=1))
    print(json.dumps(js, indent=1)[:1500])
    return cal


def load_calib():
    js = json.loads((OUT / "calib.json").read_text())
    return RP.Calib(js["k"], js["skew_x"], js["skew_put"], js["skew_call"])


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------------------------------ tables
def build_tables(D, M, ts, proxy, qty_fn=None):
    """For every structure and every candidate entry session t in ts: the trade (or None)."""
    T = {}
    for k, (legs, hold, stop, tgt, rule) in structures().items():
        rows = {}
        for t in ts:
            if t < 1:
                continue
            er = rule if rule == "before" else ("event", t + rule[1])
            q = 65.0 if qty_fn is None else qty_fn(t)
            r = RP.trade(M, D, t, legs, hold if hold else 1, stop, tgt, er, qty=q, proxy=proxy)
            if r is not None:
                rows[t] = r
        T[k] = rows
        print("table", k, "proxy" if proxy else "real", len(rows), flush=True)
    return T


def walk(enter, side, struct, T, ts_set):
    """Entries in time order, one position at a time. Returns the list of trades."""
    out = []
    free = -1
    for t in np.nonzero(enter)[0]:
        if t not in ts_set or t <= free:
            continue
        key = struct if isinstance(struct, str) else (struct[0] if side[t] > 0 else struct[1])
        r = T[key].get(t)
        if r is None:
            continue
        out.append(r)
        free = r["x"]
    return out


# ------------------------------------------------------------------------------------------------ statistics
def day_series(trades, days, lo, hi, cost="net2x"):
    """P&L by session (booked on the exit session) for every session in [lo, hi] (no-trade sessions 0)."""
    idx = [i for i, d in enumerate(days) if lo <= d <= hi]
    s = pd.Series(0.0, index=idx)
    for r in trades:
        if r["x"] in s.index:
            s[r["x"]] += r[cost]
    return s


def mc_ruin(series, horizon, n=10_000, seed=1):
    x = np.asarray(series, float)
    rng = np.random.default_rng(seed)
    hit = 0
    finals = []
    dds = []
    for b in range(0, n, 1000):
        idx = rng.integers(0, len(x), size=(min(1000, n - b), horizon))
        paths = np.cumsum(x[idx], axis=1)
        hit += int(((CAP0 + paths).min(axis=1) <= FLOOR).sum())
        finals.append(paths[:, -1])
        rm = np.maximum.accumulate(np.concatenate([np.zeros((paths.shape[0], 1)), paths], 1), 1)[:, 1:]
        dds.append((rm - paths).max(1))
    f, d = np.concatenate(finals), np.concatenate(dds)
    return dict(p_ruin=round(hit / n, 4), final_p5=round(float(np.percentile(f, 5))), final_p50=round(float(np.median(f))),
                dd_p50=round(float(np.median(d))), dd_p95=round(float(np.percentile(d, 95))), horizon=horizon)


def summarise(trades, days, lo, hi, horizon=None, cost="net2x"):
    if not trades:
        return dict(n=0, net=0.0)
    net = np.array([r[cost] for r in trades])
    ex_days = [days[r["x"]] for r in trades]
    yrs = pd.Series(net, index=[d.year for d in ex_days]).groupby(level=0).sum()
    mon = pd.Series(net, index=[f"{d.year}-{d.month:02d}" for d in ex_days]).groupby(level=0).sum()
    ds = day_series(trades, days, lo, hi, cost)
    eq = ds.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max()) if len(eq) else 0.0
    w, l_ = net[net > 0], net[net <= 0]
    out = dict(n=len(net), net=round(float(net.sum())), win=round(float((net > 0).mean()), 4),
               avg_win=round(float(w.mean())) if len(w) else 0, avg_loss=round(float(l_.mean())) if len(l_) else 0,
               worst_trade=round(float(net.min())), worst_month=round(float(mon.min())), worst_month_at=str(mon.idxmin()),
               max_dd=round(dd), years={int(k): round(float(v)) for k, v in yrs.items()},
               reasons=pd.Series([r["reason"] for r in trades]).value_counts().to_dict(),
               avg_prem=round(float(np.mean([r["prem"] for r in trades]))))
    if cost == "net2x":
        tr_days = ds[ds != 0]
        out["signflip_p"] = round(robust.sign_flip_p(tr_days.values), 4) if len(tr_days) else 1.0
        if horizon:
            out["mc"] = mc_ruin(ds.values, horizon)
    return out


def twins_p(v, T, ts_list, n_trades, real_net, D, n=200, seed=7):
    rng = np.random.default_rng(seed + v["id"])
    tsa = np.array(ts_list)
    ts_set = set(ts_list)
    got = []
    for _ in range(n):
        enter = np.zeros(len(D.days), bool)
        pick = rng.choice(tsa, size=min(n_trades, len(tsa)), replace=False)
        enter[pick] = True
        side = rng.choice([1, -1], size=len(D.days))
        tr = walk(enter, side, v["struct"], T, ts_set)
        got.append(sum(r["net2x"] for r in tr))
    return round(robust.twin_p(real_net, got), 4), round(float(np.median(got)))


def neighbours(V, res):
    """Every one-step neighbour (same family and kind, one ordinal axis +/- 1) profitable at 2x on the proxy."""
    by = {}
    for v in V:
        ax = v["axes"]
        by[(v["fam"], ax["kind"], tuple((k, a) for k, a in ax.items() if k != "kind"))] = res[v["id"]]["proxy2x"]["net"]
    out = {}
    for v in V:
        ax = v["axes"]
        keys = [k for k in ax if k != "kind"]
        ok = res[v["id"]]["proxy2x"]["net"] > 0
        nb = []
        for k in keys:
            for st in (-1, 1):
                a2 = dict(ax)
                a2[k] = ax[k] + st
                kk = (v["fam"], ax["kind"], tuple((x, a2[x]) for x in keys))
                if kk in by:
                    nb.append(by[kk])
        out[v["id"]] = dict(ok=bool(ok and all(x > 0 for x in nb)), neighbours=nb)
    return out


def walk_forward(V, trades_by, D, fam, years):
    """Each test year Y traded by the family's variant with the best 2x proxy net on trades exiting before Y (5-session
    embargo)."""
    days = D.days
    vs = [v for v in V if v["fam"] == fam]
    first = {}
    for i, d in enumerate(days):
        first.setdefault(d.year, i)
    rows = []
    for Y in years:
        cut = first[Y] - 5
        best, bv = None, -1e18
        for v in vs:
            s = sum(r["net2x"] for r in trades_by[v["id"]] if r["x"] < cut)
            if s > bv:
                best, bv = v, s
        got = sum(r["net2x"] for r in trades_by[best["id"]] if days[r["t"]].year == Y)
        n = sum(1 for r in trades_by[best["id"]] if days[r["t"]].year == Y)
        rows.append(dict(year=Y, pick=best["name"], pick_train_net=round(bv), test_net=round(got), test_n=n))
    tot = sum(r["test_net"] for r in rows)
    pos = sum(1 for r in rows if r["test_net"] > 0)
    return dict(rows=rows, total=round(tot), positive_years=pos, years=len(rows),
                passed=bool(tot > 0 and pos >= 2 * len(rows) / 3))


def proxy_vs_real(TP, TR):
    """The same entry sessions priced on both layers: per structure, n, correlation of net2x, mean proxy - real."""
    out = {}
    for k in TR:
        common = sorted(set(TP[k]) & set(TR[k]))
        if len(common) < 10:
            out[k] = dict(n=len(common))
            continue
        a = np.array([TP[k][t]["net2x"] for t in common])
        b = np.array([TR[k][t]["net2x"] for t in common])
        out[k] = dict(n=len(common), corr=round(float(np.corrcoef(a, b)[0, 1]), 3), proxy_mean=round(float(a.mean())),
                      real_mean=round(float(b.mean())), mean_diff=round(float((a - b).mean())))
    return out


# ------------------------------------------------------------------------------------------------ look-ahead
def scramble(D, V, n_cuts=12, seed=11):
    """robust.scramble_guard: the decision for session t+1 from bars <= t is unchanged when bars after t are noise."""
    rng = np.random.default_rng(seed)
    base = np.column_stack([D.o, D.h, D.l, D.c, D.vix])
    fams = {}
    for v in V:
        fams.setdefault((v["fam"], json.dumps(v["p"], sort_keys=True, default=str)), v)
    cuts = rng.integers(400, len(D.days) - 30, size=n_cuts)
    checked = changed = 0

    class DD:
        pass

    for (fam, _), v in fams.items():
        for t in cuts:
            def fn(data, tt, v=v):
                d = DD()
                d.days = D.days
                d.o, d.h, d.l, d.c, d.vix = (np.abs(data[:, k]) + 1.0 for k in range(5))
                F = RS.Features(d)
                e, s = RS.decide(v["fam"], v["p"], F)
                return np.array([float(e[tt + 1]), float(s[tt + 1])])
            ok = robust.scramble_guard(fn, base, int(t), tries=1)
            checked += 1
            changed += 0 if ok else 1
    return dict(checked=checked, changed=changed)


# ------------------------------------------------------------------------------------------------ M0
def m0(D, F, R, cal):
    """The variance gap: VIX vs the next 5 sessions' realised volatility (proxy, by year and state); real weekly ATM IV at
    15:19 vs realised to the session before expiry."""
    c = D.c
    r = RS.logret(c)
    fwd = np.full(len(c), np.nan)
    for i in range(len(c) - 5):
        fwd[i] = np.sqrt(252 * np.mean(r[i + 1:i + 6] ** 2))
    v = D.vix / 100
    df = pd.DataFrame(dict(y=F.years, gap=fwd - v, ratio=fwd / v, rv10=F.ratio10, pct=F.vixpct, har=F.har_ratio,
                           nr7=F.nr7, rvlow=F.rv20pct <= 0.1))
    df = df[(df.y >= 2009) & np.isfinite(df.gap)]
    out = dict(by_year={int(k): dict(n=int(len(g)), mean_gap_volpts=round(100 * g.gap.mean(), 2),
                                     share_rv_above=round(float((g.gap > 0).mean()), 3)) for k, g in df.groupby("y")})
    st = {}
    for nm, m in (("all", np.ones(len(df), bool)), ("rv10/vix>=0.9", df.rv10 >= 0.9), ("rv10/vix>=1.1", df.rv10 >= 1.1),
                  ("vix pct<=0.2", df.pct <= 0.2), ("har/vix>=1.0", df.har >= 1.0), ("nr7", df.nr7), ("rv20 low", df.rvlow)):
        g = df[m.values if hasattr(m, "values") else m]
        st[nm] = dict(n=int(len(g)), mean_gap_volpts=round(100 * g.gap.mean(), 2), share_rv_above=round(float((g.gap > 0).mean()), 3))
    out["by_state"] = st
    # real: ATM IV at 15:19 vs realised to the session before expiry
    rows = []
    pos = {d: i for i, d in enumerate(D.days)}
    for i, day in enumerate(R.days):
        e = R.series(i)
        S = R.idx[i, 3, 364]
        if e is None or not np.isfinite(S) or day not in pos:
            continue
        ed = date.fromordinal(e)
        K = round(S / 50) * 50
        ivs = []
        T = RP.t_years(day, ed, 15 * 60 + 20)
        for rt in (0, 1):
            p = R.path(i, e, rt, K)
            if p is not None and np.isfinite(p[3, 364]):
                ivs.append(RP.implied(p[3, 364], S, K, T, rt))
        ivs = [x for x in ivs if np.isfinite(x)]
        t = pos[day]
        j = t
        while j + 1 < len(D.days) and D.days[j + 1] < ed:
            j += 1
        if len(ivs) < 2 or j <= t:
            continue
        rr = r[t + 1:j + 1]
        rows.append((day.year, float(np.mean(ivs)), float(np.sqrt(252 * np.mean(rr ** 2))), j - t))
    rd = pd.DataFrame(rows, columns=["y", "iv", "rv", "n"])
    out["real_weekly"] = {int(k): dict(n=int(len(g)), iv=round(100 * g.iv.mean(), 2), rv=round(100 * g.rv.mean(), 2),
                                       share_rv_above=round(float((g.rv > g.iv).mean()), 3)) for k, g in rd.groupby("y")}
    return out


# ------------------------------------------------------------------------------------------------ the run
def run():
    t0 = datetime.now()
    D = RD.Daily()
    g = use_trading_clock(D)
    F = RS.Features(D)
    R = RD.Real()
    cal = load_calib()
    V = variants()
    days = D.days
    exp_dates = RS.expiry_dates(days)
    PM = RP.ProxyMarket(D, cal, exp_dates)
    RM = RP.RealMarket(D, R)
    # expiry calendar check
    rexp = {d: date.fromordinal(R.series(i)) for i, d in enumerate(R.days) if R.series(i)}
    mism = [(str(d), str(e), str(PM.expiry_for(days.index(d)))) for d, e in rexp.items()
            if d in days and PM.expiry_for(days.index(d)) != e]
    missing_days = [str(d) for d in R.days if d not in set(days)]
    p_ts = [i for i, d in enumerate(days) if d >= P_START and np.isfinite(D.vix[i - 1])]
    r_ts = [i for i, d in enumerate(days) if R.days[0] <= d <= R.days[-1] and d in RM.pos]
    TP = build_tables(D, PM, p_ts, True)
    TR = build_tables(D, RM, r_ts, False)
    TRd = build_tables(D, RM, r_ts, False, qty_fn=lambda t: RD.dated_lot(days[t]))
    diag = proxy_vs_real(TP, TR)
    clock = RP.CLOCK
    RP.set_clock(None)                              # the first run's calendar clock, on the overlap only
    cal0 = json.loads((OUT / "original_calendar_clock" / "calib.json").read_text())
    PM0 = RP.ProxyMarket(D, RP.Calib(cal0["k"], cal0["skew_x"], cal0["skew_put"], cal0["skew_call"]), exp_dates)
    TP0 = build_tables(D, PM0, [t for t in r_ts if t in set(p_ts)], True)
    diag0 = proxy_vs_real(TP0, TR)
    RP.set_clock(clock)
    miss = {k: dict(trades=len(v), with_missing_mark=sum(1 for r in v.values() if r["miss"] > 0)) for k, v in TR.items()}
    with open(CACHE / "tables.pkl", "wb") as f:
        pickle.dump(dict(TP=TP, TR=TR, TRd=TRd), f)
    p_set, r_set = set(p_ts), set(r_ts)
    res, trades_p = {}, {}
    p_lo, p_hi = P_START, RD.DESIGN_END
    r_lo, r_hi = R.days[0], R.days[-1]
    for v in V:
        enter, side = RS.decide(v["fam"], v["p"], F)
        tp = walk(enter, side, v["struct"], TP, p_set)
        tr = walk(enter, side, v["struct"], TR, r_set)
        trd = walk(enter, side, v["struct"], TRd, r_set)
        trades_p[v["id"]] = tp
        lo = date(2021, 8, 1) if v["fam"] == "F2" else p_lo
        res[v["id"]] = dict(
            id=v["id"], fam=v["fam"], name=v["name"],
            proxy2x=summarise(tp, days, lo, p_hi, horizon=1250), proxy1x=summarise(tp, days, lo, p_hi, cost="net1x"),
            real2x=summarise(tr, days, r_lo, r_hi, horizon=len([d for d in days if r_lo <= d <= r_hi])),
            real1x=summarise(tr, days, r_lo, r_hi, cost="net1x"),
            real2x_dated=summarise(trd, days, r_lo, r_hi, cost="net2x"),
            real_missing_exit_legs=None)
        print(v["id"], v["name"], res[v["id"]]["proxy2x"].get("net"), res[v["id"]]["real2x"].get("net"), flush=True)
    # twins (proxy)
    for v in V:
        r2 = res[v["id"]]["proxy2x"]
        if r2["n"] == 0:
            r2["twin_p"], r2["twin_median"] = 1.0, 0
            continue
        ts = p_ts if v["fam"] != "F2" else [t for t in p_ts if days[t] >= date(2021, 8, 1)]
        r2["twin_p"], r2["twin_median"] = twins_p(v, TP, ts, r2["n"], r2["net"], D)
    # BH
    ids = [v["id"] for v in V]
    qp = robust.bh([res[i]["proxy2x"].get("signflip_p", 1.0) for i in ids])
    qr = robust.bh([res[i]["real2x"].get("signflip_p", 1.0) for i in ids])
    for i, a, b in zip(ids, qp, qr):
        res[i]["q_proxy"], res[i]["q_real"] = round(float(a), 4), round(float(b), 4)
    nb = neighbours(V, res)
    wf = {}
    for fam in ("F1", "F2", "F3", "F4", "F6"):
        yrs = range(2023, 2027) if fam == "F2" else range(2013, 2027)
        wf[fam] = walk_forward(V, trades_p, D, fam, yrs)
    sc = scramble(D, V)
    # the bar
    for v in V:
        r = res[v["id"]]
        p2, r2 = r["proxy2x"], r["real2x"]
        ry = r2.get("years", {})
        py = p2.get("years", {})
        checks = dict(
            real_years=bool(r2["n"] >= 30 and all(ry.get(y, 0) > 0 for y in (2024, 2025, 2026))),
            proxy_years=bool(p2["n"] > 0 and all(x > 0 for x in py.values())),
            walk_forward=wf[v["fam"]]["passed"],
            ruin=bool(p2.get("mc", {}).get("p_ruin", 1) < 0.10 and r2.get("mc", {}).get("p_ruin", 1) < 0.10),
            luck=bool(p2.get("signflip_p", 1) < 0.05 and p2.get("twin_p", 1) < 0.05 and r["q_proxy"] < 0.10),
            neighbours=nb[v["id"]]["ok"],
            lookahead=sc["changed"] == 0)
        r["checks"] = checks
        r["neighbours"] = nb[v["id"]]["neighbours"]
        r["passed"] = all(checks.values())
        r["proxy_years_pos"] = sum(1 for x in py.values() if x > 0)
        r["proxy_years_n"] = len(py)
    meta = dict(written=now(), variants=len(V), runtime_s=round((datetime.now() - t0).total_seconds()),
                proxy_span=[str(p_lo), str(p_hi)], real_span=[str(r_lo), str(r_hi)],
                expiry_mismatch=mism[:50], expiry_mismatch_n=len(mism), real_days_not_in_daily=missing_days,
                real_missing_exit_marks=RM.missing_exit, scramble=sc, walk_forward=wf, overnight_share_g=g,
                clock="trading (Amendment A)", proxy_vs_real=diag,
                proxy_vs_real_calendar_clock=diag0, real_missing_marks_by_structure=miss,
                passed=[res[i]["name"] for i in ids if res[i]["passed"]])
    OUT.mkdir(exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(meta, indent=1, default=str))
    with gzip.open(OUT / "all_variants.json.gz", "wt") as f:
        json.dump([res[i] for i in ids], f, default=str)
    (OUT / "m0_variance_gap.json").write_text(json.dumps(m0(D, F, R, cal), indent=1))
    rows = []
    for i in ids:
        r = res[i]
        rows.append(dict(id=i, fam=r["fam"], name=r["name"], p_n=r["proxy2x"]["n"], p_net2x=r["proxy2x"]["net"],
                         p_net1x=r["proxy1x"]["net"], p_years_pos=r["proxy_years_pos"], p_years=r["proxy_years_n"],
                         p_win=r["proxy2x"].get("win"), p_ruin=r["proxy2x"].get("mc", {}).get("p_ruin"),
                         p_signflip=r["proxy2x"].get("signflip_p"), twin_p=r["proxy2x"].get("twin_p"), q=r["q_proxy"],
                         r_n=r["real2x"]["n"], r_net2x=r["real2x"]["net"], r_net1x=r["real1x"]["net"],
                         r_dated2x=r["real2x_dated"]["net"], r_win=r["real2x"].get("win"),
                         r_ruin=r["real2x"].get("mc", {}).get("p_ruin"), q_real=r["q_real"], passed=r["passed"]))
    pd.DataFrame(rows).to_csv(OUT / "all_variants.csv.gz", index=False)
    print(json.dumps(meta, indent=1, default=str)[:3000])


def locked():
    """The locked slice (14 Nov - 3 Dec 2026), proxy layer, read once."""
    if (OUT / "LOCKED_READ").exists():
        raise SystemExit("the locked slice was already read")
    if not (OUT / "summary.json").exists():
        raise SystemExit("run first")
    (OUT / "LOCKED_READ").write_text(now() + "\n")
    D = RD.Daily(locked=True)
    use_trading_clock(RD.Daily())            # g from 2009 - 2023 as in the run; the sessions list extends past the end
    RP.set_clock(RP.TradingClock(D.days, RP.CLOCK.g))
    F = RS.Features(D)
    cal = load_calib()
    PM = RP.ProxyMarket(D, cal, RS.expiry_dates(D.days))
    V = variants()
    ts = [i for i, d in enumerate(D.days) if d >= RD.LOCK_FROM]
    TP = build_tables(D, PM, ts, True)
    out = dict(read=now(), sessions=[str(D.days[t]) for t in ts], variants={})
    for v in V:
        e, s = RS.decide(v["fam"], v["p"], F)
        tr = walk(e, s, v["struct"], TP, set(ts))
        out["variants"][v["name"]] = dict(n=len(tr), net2x=round(sum(r["net2x"] for r in tr)),
                                         net1x=round(sum(r["net1x"] for r in tr)))
    (OUT / "locked.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1)[:2000])


if __name__ == "__main__":
    {"calib": calib, "run": run, "locked": locked}[sys.argv[1]]()
