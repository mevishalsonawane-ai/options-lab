"""R230 features and labels (PREREG.md), one row per index x session x decision minute (every 5 minutes, 09:30-14:45).

    python3 -I research/ai_trader/r230features.py build    # -> ~/.cache/iraalgo/ai/rows.parquet

Features at decision minute m (minutes after 09:15; bar m has closed) read only minutes <= m of today, earlier sessions'
daily facts, participant OI published before today, and the scheduled-event calendar (known in advance). `day_features`
is the one function; `test_r230.py` scrambles every minute after m and checks no feature at m changes. Labels read the
future (m+1 ..) and are kept in columns starting `y_`. Signal source: the index state (chain, VIX, participants are
context). Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r230data as DA  # noqa: E402
import r249cal as FC  # noqa: E402

N = DA.N
GRID_M = np.arange(15, 331, 5)             # 09:30 .. 14:45
HS = (15, 30, 60)
MIN_YEAR = 252 * 375
EXPIRY_TV = 0.0025                         # straddle / spot at 15:15 under this: the contract expires today
TREND_ER = 0.35
REPO = HERE.parents[1]
# R249 (10 Dec 2026): sessions after this date (unset: none, as before) take days-to-expiry from r249cal, not from the data.
CAL_FROM = date.fromisoformat(os.environ["IRAALGO_AI_EXPIRY_CALENDAR_FROM"]) if os.environ.get("IRAALGO_AI_EXPIRY_CALENDAR_FROM") else None


def events() -> pd.DataFrame:
    a = pd.read_csv(REPO / "research/brain/calendar_data/events.csv")
    b = pd.read_csv(HERE / "events_extra.csv")
    e = pd.concat([a, b], ignore_index=True)
    e["date"] = pd.to_datetime(e.date).dt.date
    return e


def _ema(x: np.ndarray, span: int) -> np.ndarray:
    """Causal EMA over one session, NaN-tolerant (a missing minute keeps the last value)."""
    a = 2.0 / (span + 1.0)
    out = np.full_like(x, np.nan)
    v = np.nan
    for i, xi in enumerate(x):
        if xi == xi:
            v = xi if v != v else v + a * (xi - v)
        out[i] = v
    return out


def _ffill(x: np.ndarray) -> np.ndarray:
    out = x.copy()
    for i in range(1, len(out)):
        if out[i] != out[i]:
            out[i] = out[i - 1]
    return out


def _lag(x: np.ndarray, k: int) -> np.ndarray:
    out = np.full_like(x, np.nan)
    out[k:] = x[:-k]
    return out


def _rsum(x: np.ndarray, k: int) -> np.ndarray:
    """Trailing sum over the last k minutes (this one included), NaN treated as 0."""
    c = np.concatenate([[0.0], np.cumsum(np.nan_to_num(x))])
    i = np.arange(len(x))
    return c[i + 1] - c[np.maximum(i + 1 - k, 0)]


def _rstd(r: np.ndarray, k: int) -> np.ndarray:
    ok = np.isfinite(r).astype(float)
    s1, s2, n = _rsum(np.where(ok > 0, r, 0), k), _rsum(np.where(ok > 0, r * r, 0), k), _rsum(ok, k)
    v = s2 / np.maximum(n, 1) - (s1 / np.maximum(n, 1)) ** 2
    return np.where(n >= max(5, k // 3), np.sqrt(np.maximum(v, 0)), np.nan)


def day_features(g: dict, ctx: dict, others: dict) -> dict:
    """g: today's arrays (N,) open high low close atm_iv straddle skew oi_c oi_p atm_vol atm_rng atm_traded vix;
    ctx: scalars from earlier sessions; others: {und: today's close (N,)} of the other indices.
    Returns {name: (N,)} where entry m uses only minutes <= m."""
    o, h, l, c = g["open"], g["high"], g["low"], g["close"]
    cf = _ffill(c)
    lc = np.log(cf)
    f = {}
    for k in (1, 5, 15, 30, 60):
        f[f"r{k}"] = lc - _lag(lc, k)
    first = np.nanmin(np.where(np.isfinite(o), np.arange(N), N))
    o0 = o[first] if first < N else np.nan
    f["r_open"] = lc - np.log(o0)
    f["gap"] = np.full(N, np.log(o0 / ctx["pc"]) if ctx["pc"] == ctx["pc"] else np.nan)
    hi = np.fmax.accumulate(np.where(np.isfinite(h), h, -np.inf))
    lo = np.fmin.accumulate(np.where(np.isfinite(l), l, np.inf))
    hi, lo = np.where(np.isfinite(hi), hi, np.nan), np.where(np.isfinite(lo), lo, np.nan)
    atr = ctx["atr"]
    f["pos_day"] = (cf - lo) / np.where(hi > lo, hi - lo, np.nan)
    f["rng_so_far_atr"] = (hi - lo) / atr
    f["d_pdh_atr"] = (cf - ctx["ph"]) / atr
    f["d_pdl_atr"] = (cf - ctx["pl"]) / atr
    f["d_pdc_atr"] = (cf - ctx["pc"]) / atr
    f["prev_rng_atr"] = np.full(N, (ctx["ph"] - ctx["pl"]) / atr)
    f["atr_pct"] = np.full(N, atr / ctx["pc"])
    e20, e60 = _ema(cf, 20), _ema(cf, 60)
    f["c_ema20"] = np.log(cf / e20)
    f["ema20_60"] = np.log(e20 / e60)
    r1 = f["r1"]
    for k in (15, 60):
        f[f"rv{k}"] = _rstd(r1, k)
        f[f"er{k}"] = np.abs(lc - _lag(lc, k)) / np.where(_rsum(np.abs(r1), k) > 0, _rsum(np.abs(r1), k), np.nan)
    f["minute"] = np.arange(N, dtype=float)
    f["weekday"] = np.full(N, float(ctx["weekday"]))
    # India VIX
    v = _ffill(g["vix"])
    vf = np.nanmin(np.where(np.isfinite(g["vix"]), np.arange(N), N))
    f["vix"] = v
    f["vix_chg_day"] = np.log(v / g["vix"][vf]) if vf < N else np.full(N, np.nan)
    f["vix_chg15"] = np.log(v / _lag(v, 15))
    f["vix_vs_prev"] = np.log(v / ctx["pvix"])
    f["vix_pct1y"] = np.array([(ctx["vix_hist"] < x).mean() if (x == x and len(ctx["vix_hist"]) > 50) else np.nan for x in v])
    # option chain (nearest expiry)
    iv = _ffill(g["atm_iv"])
    f["atm_iv"] = iv
    f["iv_chg"] = iv - iv[5] if iv[5] == iv[5] else np.full(N, np.nan)
    f["iv_chg"][:5] = np.nan
    f["straddle_pct"] = _ffill(g["straddle"]) / cf
    f["skew"] = _ffill(g["skew"])
    oc, op = _ffill(g["oi_c"]), _ffill(g["oi_p"])
    f["pcr_oi"] = op / oc
    f["oi_c_chg"] = np.log(oc / oc[0]) if oc[0] == oc[0] and oc[0] > 0 else np.full(N, np.nan)
    f["oi_p_chg"] = np.log(op / op[0]) if op[0] == op[0] and op[0] > 0 else np.full(N, np.nan)
    f["atm_vol5_lots"] = _rsum(g["atm_vol"], 5) / ctx["lot"]
    f["liq_rng5"] = _rsum(g["atm_rng"], 5) / np.maximum(_rsum(np.isfinite(g["atm_rng"]).astype(float), 5), 1)
    f["liq_zero15"] = 15 - _rsum(g["atm_traded"], 15)
    f["implied_vs_real"] = (iv / 100.0) / np.sqrt(MIN_YEAR) / f["rv60"]
    f["dte"] = np.full(N, float(ctx["dte"]))
    f["is_expiry"] = np.full(N, float(ctx["dte"] == 0))
    # breadth across the five indices (this one included)
    rs15, rs60, rso = [], [], []
    for und, oc_ in list(others.items()) + [("self", c)]:
        x = np.log(_ffill(oc_))
        rs15.append(x - _lag(x, 15))
        rs60.append(x - _lag(x, 60))
        fo = np.nanmin(np.where(np.isfinite(oc_), np.arange(N), N))
        rso.append(x - x[fo] if fo < N else np.full(N, np.nan))
    R15, R60, RO = np.array(rs15), np.array(rs60), np.array(rso)
    with np.errstate(invalid="ignore"):
        f["br_up15"] = np.nansum(R15 > 0, 0) / np.maximum(np.isfinite(R15).sum(0), 1)
        f["br_up60"] = np.nansum(R60 > 0, 0) / np.maximum(np.isfinite(R60).sum(0), 1)
        f["br_upopen"] = np.nansum(RO > 0, 0) / np.maximum(np.isfinite(RO).sum(0), 1)
        f["br_mean15"] = np.nanmean(np.where(np.isfinite(R15), R15, np.nan), 0) if np.isfinite(R15).any() else np.full(N, np.nan)
    for k, val in ctx["part"].items():
        f[k] = np.full(N, val)
    for k, val in ctx["ev"].items():
        f[k] = np.full(N, float(val))
    return f


def labels(c: np.ndarray, iv: np.ndarray) -> dict:
    """Future-reading labels (y_*) for every minute m; NaN where m+H passes the session's last minute."""
    cf = _ffill(c)
    lc = np.log(cf)
    y = {}
    ivf = _ffill(iv)
    for H in HS:
        fut = np.full(N, np.nan)
        fut[:-H] = lc[H:]
        fut[:-H][~np.isfinite(c[H:])] = np.nan
        r = fut - lc
        y[f"y_ret{H}"] = r
        y[f"y_dir{H}"] = np.where(np.isfinite(r), (r > 0).astype(float), np.nan)
        imp = (ivf / 100.0) * np.sqrt(H / MIN_YEAR)
        y[f"y_big{H}"] = np.where(np.isfinite(r) & np.isfinite(imp), (np.abs(r) > imp).astype(float), np.nan)
    d = np.abs(np.diff(lc, prepend=np.nan))
    er = np.full(N, np.nan)
    for m in range(N - 60):
        s = np.nansum(d[m + 1:m + 61])
        er[m] = abs(lc[m + 60] - lc[m]) / s if s > 0 else np.nan
    y["y_trend60"] = np.where(np.isfinite(er), (er >= TREND_ER).astype(float), np.nan)
    return y


def _expiry_flags(G: dict) -> np.ndarray:
    st, cl = G["straddle"], G["close"]
    with np.errstate(invalid="ignore", divide="ignore"):
        tv = np.nanmean(st[:, 355:362], 1) / np.nanmean(cl[:, 355:362], 1)
    return tv < EXPIRY_TV


def build(out: Path | None = None):
    out = out or DA.C / "rows.parquet"
    vz = np.load(DA.GRID / "INDIAVIX.npz")
    vix = {int(d): r for d, r in zip(vz["days"], vz["close"])}
    vdays = np.array(sorted(vix))
    vclose = np.array([np.nanmean(vix[d][-30:]) for d in vdays])
    part = pd.read_parquet(DA.GRID / "participants.parquet")
    pdates = np.array([pd.Timestamp(d).toordinal() for d in part.index])
    ev = events()
    G = {u: dict(np.load(DA.GRID / f"{u}.npz")) for u in DA.UNDS}
    pos = {u: {int(d): i for i, d in enumerate(G[u]["days"])} for u in DA.UNDS}
    rows = []
    for u in DA.UNDS:
        g = G[u]
        days = g["days"]
        exp = _expiry_flags(g)
        exp_days = days[exp & g["hasopt"]]
        dh = np.nanmax(g["high"], 1)
        dl = np.nanmin(g["low"], 1)
        dc = np.array([r[np.isfinite(r)][-1] if np.isfinite(r).any() else np.nan for r in g["close"]])
        rng = dh - dl
        for i, d in enumerate(days):
            if not g["hasopt"][i] or i < 15:
                continue
            dd = date.fromordinal(int(d))
            prev = i - 1
            atr = np.nanmean(rng[i - 14:i])
            k = np.searchsorted(vdays, d) - 1
            pvix = vclose[k] if k >= 0 else np.nan
            vh = vclose[max(0, k - 251):k + 1]
            pk = np.searchsorted(pdates, d) - 1            # strictly before today
            pr = part.iloc[pk] if pk >= 0 and d - pdates[pk] <= 7 else None
            nxt = exp_days[exp_days >= d]
            dte = int(np.searchsorted(days, nxt[0]) - i) if len(nxt) else np.nan
            if CAL_FROM and dd > CAL_FROM:                 # R249: a forward session's expiry is the exchange calendar's
                dte = FC.dte(u, dd, FC.holidays(dd))
            todays = ev[ev.und.isin(["ALL", u])]
            prevd = date.fromordinal(int(days[prev]))
            evf = {
                "ev_budget": int(((todays.kind == "budget") & (todays.date == dd)).any()),
                "ev_rbi": int(((todays.kind == "rbi_policy") & (todays.date == dd)).any()),
                "ev_fomc_overnight": int(((todays.kind == "fomc") & (todays.date >= prevd) & (todays.date < dd)).any()),
            }
            ctx = dict(pc=dc[prev], ph=dh[prev], pl=dl[prev], atr=atr, weekday=dd.weekday(), pvix=pvix, vix_hist=vh,
                       lot=DA.lot(u, dd), dte=dte,
                       part={c: (float(pr[c]) if pr is not None else np.nan) for c in part.columns}, ev=evf)
            arr = {k2: g[k2][i] for k2 in ("open", "high", "low", "close", "atm_iv", "straddle", "skew", "oi_c", "oi_p",
                                            "atm_vol", "atm_rng", "atm_traded")}
            arr["vix"] = vix.get(int(d), np.full(N, np.nan))
            others = {o: G[o]["close"][pos[o][int(d)]] for o in DA.UNDS if o != u and int(d) in pos[o]}
            F = day_features(arr, ctx, others)
            Y = labels(arr["close"], arr["atm_iv"])
            sel = GRID_M[np.isfinite(arr["close"][GRID_M])]
            blk = {k2: v[sel] for k2, v in F.items()}
            blk.update({k2: v[sel] for k2, v in Y.items()})
            blk["und"] = np.full(len(sel), u)
            blk["day"] = np.full(len(sel), int(d))
            blk["m"] = sel
            blk["year"] = np.full(len(sel), dd.year)
            rows.append(pd.DataFrame(blk))
        print(f"{u}: {sum(len(r) for r in rows if r.und.iloc[0] == u)} rows, expiry days {int((exp & g['hasopt']).sum())}",
              flush=True)
    R = pd.concat(rows, ignore_index=True)
    R.to_parquet(out)
    print(R.shape, out)
    return R


FEATURES_EXCLUDE = ("und", "day", "m", "year")


def feature_cols(R: pd.DataFrame) -> list[str]:
    return [c for c in R.columns if not c.startswith("y_") and c not in FEATURES_EXCLUDE]


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
