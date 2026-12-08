"""R225 study (PREREG.md): market-lab's VCP tightening-break rule on a survivorship-free NSE universe, at Boss's size.

    python3 -I research/hunt/r225_vcp/r225study.py run     # -> results/results.json (trades cached in ~/.cache/iraalgo/r225)

The rule is ported from github.com/heysanjeevv/market-lab (MIT; commit ba3f771): lab/swing.py `features`, `s_vcp`, `follow`
and lab/swing_live.py `CAND`. Only the universe, the corporate-action adjustment, the costs and the portfolio's sizing
day differ (PREREG section 2). Signal source: the stock's own daily bars; NIFTY 50 for the market filter.
Plain-English notes, 6 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT), str(ROOT / "research")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r225data as RD  # noqa: E402

RES = HERE / "results"
C = RD.C
U_LO, U_HI = date(2017, 1, 1), date(2021, 10, 31)
M_LO, M_HI = date(2021, 11, 1), date(2026, 11, 3)
N_LO = date(2026, 11, 4)
TOPN, VAL_WIN, MIN_HIST = 500, 60, 260
TIGHT, NEAR, VOLM = (3.0, 3.6, 4.2), (0.90, 0.92, 0.94), (1.2, 1.3, 1.5)
EXITS = ("rr3_40", "rr2_20", "trail3")
PRIMARY = (3.6, 0.92, 1.3, "rr3_40")
SLIP = {"1x": 0.0005, "2x": 0.0010}
CAP0, FLOOR = 50_000.0, 25_000.0


# ------------------------------------------------------------------------------------------------ market-lab's maths
def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().values


def rma(x, n):
    return pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().values


def shift(x, k=1, fill=np.nan):
    out = np.empty_like(x, dtype=float)
    out[:k] = fill
    out[k:] = x[:-k]
    return out


def features(o, h, l, c, v):
    """market-lab lab/swing.py features(), the parts the VCP rule and its exits use (one stock's own traded days)."""
    n = len(c)
    tr = np.maximum(h - l, np.maximum(abs(h - shift(c, 1, c[0])), abs(l - shift(c, 1, c[0]))))
    s = pd.Series(c)
    f = dict(o=o, h=h, l=l, c=c, v=v, n=n, atr=rma(tr, 14))
    for k in (5, 50, 200):
        f[f"sma{k}"] = s.rolling(k).mean().values
    f["ema20"] = ema(c, 20)
    f["hh252"] = shift(pd.Series(h).rolling(252).max().values)
    f["vavg"] = shift(pd.Series(v).rolling(50).mean().values)
    f["roc63"] = s.pct_change(63).values * 100
    f["chg"] = (c / shift(c) - 1) * 100
    f["uptrend"] = (c > f["sma200"]) & (f["sma50"] > f["sma200"]) & (f["ema20"] > f["sma50"])
    f["hh10"] = shift(pd.Series(h).rolling(10).max().values)
    f["ll10p"] = shift(pd.Series(l).rolling(10).min().values)
    f["r10"] = f["hh10"] - f["ll10p"]
    return f


def X(a):
    return np.nan_to_num(np.asarray(a, float)) > 0


def vcp(f, tight=3.6, near=0.92, volm=1.3):
    """market-lab s_vcp with its three thresholds as arguments (its values: 1.8 * 2 = 3.6, 0.92, 1.3)."""
    sig = X(f["r10"] < tight * f["atr"]) & X(f["c"] >= near * f["hh252"]) & X(f["c"] > f["hh10"]) & f["uptrend"] \
        & X(f["v"] > volm * f["vavg"])
    return sig, f["ll10p"] - 0.3 * f["atr"]


def follow(f, ie, stop, mode):
    """market-lab lab/swing.py follow(): long from day ie's open -> (exit day, exit price)."""
    o, h, l, c, atr = f["o"], f["h"], f["l"], f["c"], f["atr"]
    e = o[ie]
    r = e - stop
    n = f["n"]
    tgt = {"rr2_20": e + 2 * r, "rr3_40": e + 3 * r}.get(mode)
    maxd = {"rr2_20": 20, "rr3_40": 40, "trail3": 120}[mode]
    st, peak = stop, e
    for j in range(ie, min(n, ie + maxd)):
        if j > ie and o[j] <= st:
            return j, o[j]
        if l[j] <= st:
            return j, st
        if tgt is not None and h[j] >= tgt:
            return j, max(tgt, o[j]) if j > ie else tgt
        if mode == "trail3":
            peak = max(peak, c[j])
            if peak >= e + r:
                st = max(st, e)
            st = max(st, peak - 3 * atr[j])
    j = min(n - 1, ie + maxd - 1)
    return j, c[j]


# ------------------------------------------------------------------------------------------------ costs (PREREG 2.3)
def trade_net(raw_e, g, pos, slip):
    """Net % of one delivery round trip of floor(pos / buy price) shares; NaN if not even one share fits."""
    buy = raw_e * (1 + slip)
    sh = np.floor(pos / buy)
    if sh < 1:
        return np.nan
    sell = raw_e * (1 + g) * (1 - slip)
    inv, pro = sh * buy, sh * sell
    txn, sebi = 0.0000297, 0.000001
    ch_b = inv * (0.001 + 0.00015 + txn + sebi) + 0.18 * inv * (txn + sebi)
    ch_s = pro * (0.001 + txn + sebi) + 0.18 * pro * (txn + sebi) + 15.93
    return (pro - inv - ch_b - ch_s) / inv * 100


# ------------------------------------------------------------------------------------------------ universe
def universe(P):
    """Each session: the TOPN EQ stocks by average traded value over the previous VAL_WIN sessions, with >= MIN_HIST
    sessions of own history up to the day before. Uses rows before the day only (value) and the day's series flag."""
    val = pd.DataFrame(np.nan_to_num(P["val"].astype(np.float64)))
    avg = val.rolling(VAL_WIN, min_periods=VAL_WIN).mean().shift(1).values
    hist = np.cumsum(np.isfinite(P["c"]), axis=0)
    hist = np.vstack([np.zeros((1, hist.shape[1])), hist[:-1]])
    ok = P["eq"] & (hist >= MIN_HIST) & np.isfinite(avg)
    sc = np.where(ok, avg, -1.0)
    U = np.zeros_like(ok)
    for t in range(sc.shape[0]):
        k = np.flatnonzero(sc[t] > 0)
        if len(k) == 0:
            continue
        top = k[np.argsort(-sc[t, k])[:TOPN]]
        U[t, top] = True
    return U


def nifty_frame(P):
    s = pd.Series(P["nifty_full"], index=[date.fromordinal(int(x)) for x in P["nifty_full_days"]])
    s = s[~s.index.duplicated(keep="last")]
    up = (s > s.rolling(200).mean())
    roc = s.pct_change(63) * 100
    return up.reindex(P["dates"]).ffill().fillna(False).astype(bool).values, roc.reindex(P["dates"]).ffill().values, \
        s.reindex(P["dates"]).ffill().values


# ------------------------------------------------------------------------------------------------ trades
def stock_frames(P, U):
    """Per ISIN ever in the universe: its own traded days (calendar indices) and market-lab's features."""
    out = {}
    cols = np.flatnonzero(U.any(axis=0))
    for j in cols:
        rows = np.flatnonzero(np.isfinite(P["c"][:, j]) & (np.nan_to_num(P["v"][:, j]) > 0))
        if len(rows) < 400:
            continue
        o, h, l, c, v = (P[k][rows, j].astype(np.float64) for k in ("o", "h", "l", "c", "v"))
        f = features(o, h, l, c, v)
        f["rows"], f["j"] = rows, j
        f["inU"] = U[rows, j]
        f["raw"] = P["raw"][rows, j].astype(np.float64)
        out[j] = f
    return out


def trades_for(frames, mkt_up, n_roc, dates, tight, near, volm, mode, universe_mask=None, start=260):
    rows = []
    for j, f in frames.items():
        sig, stop = vcp(f, tight, near, volm)
        sig = np.asarray(sig, bool).copy()
        sig[:start] = False
        inU = f["inU"] if universe_mask is None else universe_mask[f["rows"], j]
        sig &= inU
        cal = f["rows"]
        sig &= mkt_up[cal]
        bad = np.abs(np.nan_to_num(f["chg"])) > 35
        busy = -1
        for i in np.flatnonzero(sig):
            ie = i + 1
            if ie >= f["n"] - 1 or ie <= busy or not np.isfinite(stop[i]):
                continue
            e = f["o"][ie]
            r = e - stop[i]
            if r <= 0 or r / e > 0.25 or bad[max(0, i - 5):ie + 1].any():
                continue
            jx, px = follow(f, ie, stop[i], mode)
            if bad[ie:jx + 1].any():
                continue
            busy = jx
            rs63 = f["roc63"][i] - n_roc[cal[i]]
            rows.append((int(j), int(cal[i]), int(cal[ie]), int(cal[jx]), float(e), float(px), float(stop[i]),
                         float(e / f["raw"][ie]), float(rs63) if np.isfinite(rs63) else -999.0, jx - ie + 1))
    t = pd.DataFrame(rows, columns=["j", "i_sig", "i_in", "i_out", "e", "px", "stop", "raw_e", "rs63", "days"])
    t["g"] = t.px / t.e - 1
    t["d_in"] = [dates[k] for k in t.i_in]
    return t


def price_trades(t, pos=5000.0):
    for cost, s in SLIP.items():
        t[f"net{cost}"] = [trade_net(a, b, pos, s) for a, b in zip(t.raw_e, t.g)]
    return t


# ------------------------------------------------------------------------------------------------ portfolio
def portfolio(t, P, lo, hi, k=10, slip=SLIP["2x"], cap=CAP0):
    """Rs cap, at most k equal slots sized from the PREVIOUS close's equity; a day's signals in order of rs63; whole
    shares; exits at the trade's own price; marked to market on closes. Returns the daily equity Series."""
    dates = P["dates"]
    C_ = P["c"]
    lo_i = next(i for i, d in enumerate(dates) if d >= lo)
    hi_i = max(i for i, d in enumerate(dates) if d <= hi)
    tt = t[(t.i_in >= lo_i) & (t.i_in <= hi_i)].sort_values(["i_in", "rs63"], ascending=[True, False])
    by_in = {k_: g for k_, g in tt.groupby("i_in")}
    cash, pos, eq = cap, {}, []
    last_px = {}
    prev_eq = cap
    txn, sebi = 0.0000297, 0.000001
    for d in range(lo_i, hi_i + 1):
        for j in [j for j, p in pos.items() if p["i_out"] <= d]:
            p = pos.pop(j)
            sell = p["raw_e"] * (1 + p["g"]) * (1 - slip)
            pro = p["sh"] * sell
            cash += pro - (pro * (0.001 + txn + sebi) + 0.18 * pro * (txn + sebi) + 15.93)
        if d in by_in:
            for _, r in by_in[d].iterrows():
                if len(pos) >= k or r.j in pos:
                    continue
                buy = r.raw_e * (1 + slip)
                slot = min(prev_eq / k, cash)
                sh = np.floor(slot / buy)
                if sh < 1:
                    continue
                inv = sh * buy
                cash -= inv + inv * (0.001 + 0.00015 + txn + sebi) + 0.18 * inv * (txn + sebi)
                pos[r.j] = dict(sh=sh, raw_e=r.raw_e, e=r.e, g=r.g, i_out=r.i_out)
        val = cash
        for j, p in pos.items():
            cl = C_[d, j]
            if np.isfinite(cl):
                last_px[j] = cl
            cl = last_px.get(j, p["e"])
            val += p["sh"] * p["raw_e"] * (cl / p["e"])
        eq.append(val)
        prev_eq = val
    return pd.Series(eq, index=dates[lo_i:hi_i + 1])


def curve_stats(e, bench):
    e = pd.Series(e.values, index=pd.to_datetime(e.index))
    b = pd.Series(bench, index=e.index)
    yrs = (e.index[-1] - e.index[0]).days / 365.25
    dd = float((e / e.cummax() - 1).min() * 100)
    mon = e.resample("ME").last()
    mret = mon.pct_change()
    mret.iloc[0] = mon.iloc[0] / e.iloc[0] - 1
    by_y = e.groupby(e.index.year).agg(["first", "last"])
    bb = b.groupby(b.index.year).agg(["first", "last"])
    return dict(start=float(e.iloc[0]), end=round(float(e.iloc[-1])), cagr=round(((e.iloc[-1] / e.iloc[0]) ** (1 / yrs) - 1) * 100, 1),
                nifty_end=round(float(CAP0 * b.iloc[-1] / b.iloc[0])), nifty_cagr=round(((b.iloc[-1] / b.iloc[0]) ** (1 / yrs) - 1) * 100, 1),
                max_dd=round(dd, 1), worst_month=round(float(mret.min() * 100), 1), worst_month_at=str(mret.idxmin().date())[:7],
                years={int(y): round(float(r["last"] / r["first"] - 1) * 100, 1) for y, r in by_y.iterrows()},
                nifty_years={int(y): round(float(r["last"] / r["first"] - 1) * 100, 1) for y, r in bb.iterrows()})


def ruin(e, n=10_000, block=20, seed=225):
    r = np.asarray(pd.Series(e.values).pct_change().dropna(), float)
    rng = np.random.default_rng(seed)
    L = len(r)
    nb = int(np.ceil(L / block))
    hit = 0
    for _ in range(n // 1000):
        st = rng.integers(0, L - block, size=(1000, nb))
        idx = (st[:, :, None] + np.arange(block)).reshape(1000, -1)[:, :L]
        path = CAP0 * np.cumprod(1 + r[idx], axis=1)
        hit += int((path.min(axis=1) <= FLOOR).sum())
    return round(hit / n, 4)


# ------------------------------------------------------------------------------------------------ the run
def per_trade(t, col="net2x"):
    x = t[col].dropna()
    yr = pd.Series(x.values, index=[d.year for d in t.loc[x.index, "d_in"]])
    w, l_ = x[x > 0], x[x <= 0]
    return dict(n=int(len(x)), win=round(float((x > 0).mean() * 100), 1) if len(x) else None,
                avg=round(float(x.mean()), 3) if len(x) else None, avg_win=round(float(w.mean()), 2) if len(w) else None,
                avg_loss=round(float(l_.mean()), 2) if len(l_) else None,
                years={int(k): dict(n=int(len(g)), avg=round(float(g.mean()), 3)) for k, g in yr.groupby(level=0)})


def span(t, lo, hi):
    return t[[(lo <= d <= hi) for d in t.d_in]]


def run():
    from scipy import stats as SS
    from validation import robust as RB
    t0 = datetime.now(timezone.utc)
    P = RD.load()
    dates = P["dates"]
    U = universe(P)
    mkt_up, n_roc, nifty = nifty_frame(P)
    frames = stock_frames(P, U)
    last = dates[-1]
    lastday = {j: dates[f["rows"][-1]] for j, f in frames.items()}
    stopped = sum(1 for j in frames if (last - lastday[j]).days > 30)
    res = {"_meta": dict(written=t0.isoformat(timespec="seconds"), sessions=len(dates), first=str(dates[0]), last=str(last),
                         isins=int(len(P["isins"])), ever_in_universe=len(frames), stopped_trading=stopped,
                         universe_per_day=float(U[[i for i, d in enumerate(dates) if d >= U_LO]].sum(axis=1).mean()))}
    lo_all, hi_all = U_LO, last
    variants, pv = {}, []
    for tight in TIGHT:
        for near in NEAR:
            for volm in VOLM:
                for mode in EXITS:
                    t = price_trades(trades_for(frames, mkt_up, n_roc, dates, tight, near, volm, mode))
                    t = t[[d >= U_LO for d in t.d_in]]
                    key = f"T{tight}_N{near}_V{volm}_{mode}"
                    x = t.net2x.dropna()
                    p = float(SS.ttest_1samp(x, 0.0, alternative="greater").pvalue) if len(x) > 2 else 1.0
                    variants[key] = dict(all=per_trade(t), U=per_trade(span(t, U_LO, U_HI)), M=per_trade(span(t, M_LO, M_HI)),
                                         N=per_trade(span(t, N_LO, last)), all_1x=per_trade(t, "net1x"), p=round(p, 6))
                    pv.append((key, p))
                    if (tight, near, volm, mode) == PRIMARY:
                        prim = t
                    print(key, variants[key]["all"]["n"], variants[key]["all"]["avg"], flush=True)
    # the primary: Rs 1 lakh positions too, portfolios, ruin, twins
    big = price_trades(prim.copy(), pos=100_000.0)
    res["primary_lakh"] = dict(all=per_trade(big), U=per_trade(span(big, U_LO, U_HI)), M=per_trade(span(big, M_LO, M_HI)))
    nifty_s = pd.Series(nifty, index=dates)
    pf = {}
    for name, (lo, hi) in {"U": (U_LO, U_HI), "M": (M_LO, M_HI), "all": (lo_all, hi_all)}.items():
        e = portfolio(prim, P, lo, hi)
        pf[name] = curve_stats(e, nifty_s.loc[e.index].values)
        if name == "all":
            pf[name]["ruin"] = ruin(e)
            e_all = e
    e5 = portfolio(prim, P, lo_all, hi_all, k=5)
    pf["all_k5"] = curve_stats(e5, nifty_s.loc[e5.index].values)
    pf["all_k5"]["ruin"] = ruin(e5)
    e1x = portfolio(prim, P, lo_all, hi_all, slip=SLIP["1x"])
    pf["all_1x"] = curve_stats(e1x, nifty_s.loc[e1x.index].values)
    exc = (pd.Series(e5.values).pct_change() - pd.Series(nifty_s.loc[e5.index].values).pct_change()).dropna()
    p5 = float(SS.ttest_1samp(exc, 0.0, alternative="greater").pvalue)
    pv.append(("primary_portfolio_k5_vs_nifty", p5))
    res["portfolio"] = pf
    # Amendment A sensitivity: no trade on a stock with a gap-read action not on an ISIN-link day in [signal - 260, exit]
    ev = pd.read_csv(C / "events.csv")
    ln = pd.read_csv(C / "isin_links.csv")
    linked = set(zip(ln.sym, ln.day))
    ev = ev[(ev.how == "gap").values & np.array([(s_, d_) not in linked for s_, d_ in zip(ev.sym, ev.day)], bool)]
    ii = {s_: k_ for k_, s_ in enumerate(P["isins"])}
    di = {str(d_): k_ for k_, d_ in enumerate(dates)}
    unl = {}
    for s_, d_ in zip(ev["isin"], ev["day"]):
        unl.setdefault(ii[s_], []).append(di[d_])
    hit = np.array([any(r.i_sig - 260 <= x <= r.i_out for x in unl.get(int(r.j), [])) for r in prim.itertuples()], bool)
    clean = prim[~hit]
    ec = portfolio(clean, P, lo_all, hi_all)
    res["sensitivity_unlinked_events"] = dict(removed=int(hit.sum()), all=per_trade(clean), U=per_trade(span(clean, U_LO, U_HI)),
                                              M=per_trade(span(clean, M_LO, M_HI)),
                                              portfolio=curve_stats(ec, nifty_s.loc[ec.index].values))
    (C / "equity_all.json").write_text(json.dumps({str(k): float(v) for k, v in e_all.items()}))
    # twins (PREREG 5.4)
    res["twins"] = twins(frames, mkt_up, n_roc, dates, prim, n=200)
    # BH and neighbours
    q = RB.bh([p for _, p in pv])
    res["bh"] = {k: round(float(qq), 4) for (k, _), qq in zip(pv, q)}
    pk = "T3.6_N0.92_V1.3_rr3_40"
    nb = []
    for a, vals in ((0, TIGHT), (1, NEAR), (2, VOLM)):
        base = list(PRIMARY[:3])
        k = vals.index(base[a])
        for s in (-1, 1):
            if 0 <= k + s < len(vals):
                b = list(base)
                b[a] = vals[k + s]
                kk = f"T{b[0]}_N{b[1]}_V{b[2]}_rr3_40"
                nb.append((kk, variants[kk]["all"]["avg"]))
    res["neighbours"] = nb
    # market-lab's own universe (today's Nifty 500 list, no point-in-time ranking) for the survivorship effect
    res["marketlab_universe"] = marketlab_universe(P, frames, mkt_up, n_roc, dates, nifty_s)
    res["scramble"] = scramble(P, frames)
    res["variants"] = variants
    pr = variants[pk]
    yrs = pr["all"]["years"]
    res["checks"] = dict(
        trades=bool(pr["U"]["avg"] and pr["U"]["avg"] > 0 and pr["M"]["avg"] and pr["M"]["avg"] > 0
                    and sum(1 for y in range(2017, 2027) if yrs.get(y, {}).get("avg", -1) > 0) >= 7),
        portfolio=bool(all(pf[s]["end"] > pf[s]["nifty_end"] for s in ("U", "M", "all"))),
        ruin=bool(pf["all"]["ruin"] < 0.10),
        luck=bool(res["twins"]["p"] < 0.05 and res["bh"][pk] < 0.10),
        neighbours=bool(all((v or -1) > 0 for _, v in nb)),
        lookahead=bool(res["scramble"]["changed"] == 0),
        survivorship=True)
    res["passed"] = all(res["checks"].values())
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("checks", "passed")}, default=str))
    print(json.dumps(res["portfolio"], default=str)[:2000])


def twins(frames, mkt_up, n_roc, dates, prim, n=200, seed=2250):
    """Random entries with the same count per year, from universe stock-days passing only the trend and market filters,
    with the VCP stop rule and the rr3_40 exit, priced at 2x / Rs 5,000."""
    rng = np.random.default_rng(seed)
    pool = []
    for j, f in frames.items():
        stop = f["ll10p"] - 0.3 * f["atr"]
        ok = f["uptrend"] & f["inU"] & mkt_up[f["rows"]]
        ok[:260] = False
        ok[-2:] = False
        for i in np.flatnonzero(ok):
            e = f["o"][i + 1]
            r = e - stop[i]
            if np.isfinite(r) and 0 < r and r / e <= 0.25:
                pool.append((j, i, dates[f["rows"][i + 1]].year))
    pool = np.array(pool)
    want = prim.dropna(subset=["net2x"]).groupby([d.year for d in prim.dropna(subset=["net2x"]).d_in]).size().to_dict()
    real = float(prim.net2x.dropna().mean())
    got = []
    for _ in range(n):
        nets = []
        for y, k in want.items():
            cand = pool[pool[:, 2] == y]
            if not len(cand):
                continue
            pick = cand[rng.integers(0, len(cand), size=k)]
            for j, i, _y in pick:
                f = frames[int(j)]
                i = int(i)
                stop = f["ll10p"][i] - 0.3 * f["atr"][i]
                jx, px = follow(f, i + 1, stop, "rr3_40")
                e = f["o"][i + 1]
                nets.append(trade_net(e / f["raw"][i + 1], px / e - 1, 5000.0, SLIP["2x"]))
        got.append(float(np.nanmean(nets)))
    got = np.array(got)
    return dict(real=round(real, 3), twin_median=round(float(np.median(got)), 3), twin_p95=round(float(np.percentile(got, 95)), 3),
                p=round(float((1 + (got >= real).sum()) / (n + 1)), 4), n=n)


def marketlab_universe(P, frames, mkt_up, n_roc, dates, nifty_s):
    import urllib.request
    try:
        req = urllib.request.Request("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
                                     headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"})
        b = urllib.request.urlopen(req, timeout=30).read().decode()
    except Exception as e:
        return dict(error=str(e)[:100])
    lst = pd.read_csv(pd.io.common.StringIO(b))
    isin = set(lst["ISIN Code"].astype(str))
    syms = set(lst["Symbol"].astype(str))      # a stock whose ISIN changed is filed under its first ISIN: match the symbol too
    cols = [k for k, (s, y) in enumerate(zip(P["isins"], P["syms"])) if s in isin or str(y) in syms]
    mask = np.zeros_like(P["eq"])
    hist = np.cumsum(np.isfinite(P["c"]), axis=0)
    for k in cols:
        mask[:, k] = hist[:, k] >= MIN_HIST
    fr = {j: f for j, f in frames.items() if j in set(cols)}
    # names in today's list that were never in the point-in-time universe still need frames
    for k in cols:
        if k in fr:
            continue
        rows = np.flatnonzero(np.isfinite(P["c"][:, k]) & (np.nan_to_num(P["v"][:, k]) > 0))
        if len(rows) < 400:
            continue
        o, h, l, c, v = (P[x][rows, k].astype(np.float64) for x in ("o", "h", "l", "c", "v"))
        f = features(o, h, l, c, v)
        f["rows"], f["j"], f["raw"] = rows, k, P["raw"][rows, k].astype(np.float64)
        f["inU"] = mask[rows, k]
        fr[k] = f
    t = price_trades(trades_for(fr, mkt_up, n_roc, dates, *PRIMARY, universe_mask=mask))
    t = t[[d >= U_LO for d in t.d_in]]
    e = portfolio(t, P, U_LO, dates[-1])
    return dict(names=len(cols), all=per_trade(t), U=per_trade(span(t, U_LO, U_HI)), M=per_trade(span(t, M_LO, M_HI)),
                portfolio=curve_stats(e, nifty_s.loc[e.index].values))


def scramble(P, frames, n=40, seed=7):
    """robust.scramble_guard on the signal of random (stock, day) pairs: bars after the decision day replaced by noise."""
    from validation import robust as RB
    rng = np.random.default_rng(seed)
    js = list(frames)
    changed = 0
    for _ in range(n):
        f = frames[js[rng.integers(0, len(js))]]
        t = int(rng.integers(300, f["n"] - 5))
        data = np.column_stack([f["o"], f["h"], f["l"], f["c"], f["v"]])

        def fn(d, tt):
            g = features(*(np.abs(d[:, k]) + 1.0 for k in range(5)))
            s, st = vcp(g)
            return np.array([float(s[tt]), float(st[tt])])
        changed += 0 if RB.scramble_guard(fn, data, t, tries=2) else 1
    return dict(checked=n, changed=changed)


if __name__ == "__main__":
    {"run": run}[sys.argv[1]]()
