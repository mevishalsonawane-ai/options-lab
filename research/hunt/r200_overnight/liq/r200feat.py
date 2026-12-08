"""R200 Liquidity 15+5 new features (PREREG.md "Features": new causal ones built tonight), each known at the signal bar's
close (row t = the signal bar's last 1-minute row of the day; minute of day = 09:15 + t; `done` = the bar's close).

- From the signal row itself (the signal bar, its level, target and the book's ATR, all known at the close):
  sweep_atr (how far past the level the bar's extreme went, in the book's ATR), target_atr (the room to the next level
  ahead, in ATR; NaN with no level ahead), no_target.
- From the lake (h4's pool code re-run on the book's bars closed by `done`, today rows 0..t only):
  level_age (book bars since the pool's first candle), level_known_age (bars since it was confirmed), level_tests
  (bars after confirmation that touched it without closing through), zone_width_atr, pool_found.
- Cross-index / cross-arm (only signals whose bar closed by `done`, same day): liq_prior_same / liq_prior_opp (other
  indices' Liquidity rows earlier or at the same close), r72_same30 / r72_opp30 (R72 raw breaks, any index, whose bar closed
  in the last 30 minutes).
- VIX regime: vix_regime = India VIX at the signal / the median close of the previous 20 sessions.

Signal source: the index for all of them. Missing is NaN. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
for _p in (ROOT, ROOT / "research", ROOT / "research" / "hunt" / "h4"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
import comps as H4  # noqa: E402  (h4's fold and pool zones, imported unchanged)
import r200load as LD  # noqa: E402

NAN = float("nan")
OPEN_M = 9 * 60 + 15
HIST_DAYS = 10
NEW_ROW = ("sweep_atr", "target_atr", "no_target")
NEW_LAKE = ("level_age", "level_known_age", "level_tests", "zone_width_atr", "pool_found")
NEW_CROSS = ("liq_prior_same", "liq_prior_opp", "r72_same30", "r72_opp30", "vix_regime")
NEW_ALL = NEW_ROW + NEW_LAKE + NEW_CROSS
NEW_OI = ("oi_lvl_own15", "oi_lvl_opp15", "oi_lvl_own30", "oi_lvl_opp30")


def oi_level_change(arr, t: int, k: int) -> float:
    """% change of OI from row t - k to row t (each the last print within 3 rows at or before it), rows 0..t only."""
    a = np.asarray(arr, float)[:t + 1]
    def last(i):
        for j in range(i, max(i - 3, -1) - 1, -1):
            if 0 <= j < len(a) and np.isfinite(a[j]):
                return a[j]
        return NAN
    if t - k < 0:
        return NAN
    x1, x0 = last(t), last(t - k)
    return float((x1 - x0) / x0 * 100.0) if np.isfinite(x1) and np.isfinite(x0) and x0 > 0 else NAN


def oi_features(df: pd.DataFrame, opt_loader=LD.load_opt_oi) -> pd.DataFrame:
    """OI build-up at the LEVEL's strike (the listed strike nearest the taken pool's edge; step = |ATM - 1-ITM|): the
    bought type (own) and the other type (opp), % change over the last 15 / 30 minutes up to row t."""
    out = pd.DataFrame(np.nan, index=df.index, columns=list(NEW_OI))
    day = pd.to_datetime(df["day"])
    for (und, yr), g in df.groupby([df["und"], day.dt.year]):
        o = opt_loader(und, int(yr), set(day[g.index]))
        if not len(o):
            continue
        by = {k: v for k, v in o.groupby(["day", "s", "strike"])}
        for i, r in g.iterrows():
            step = abs(float(r["strike"]) - float(r["strike_itm1"]))
            if not np.isfinite(step) or step <= 0:
                continue
            k0 = round(float(r["level"]) / step) * step
            own, opp = ("C", "P") if int(r["side"]) > 0 else ("P", "C")
            for nm, s_ in (("own", own), ("opp", opp)):
                gg = by.get((day[i], s_, float(k0)))
                if gg is None:
                    continue
                a = np.full(375, np.nan)
                mm = gg["m"].values
                ok = (mm >= 0) & (mm < 375)
                a[mm[ok]] = gg["oi"].values[ok]
                for k in (15, 30):
                    out.at[i, f"oi_lvl_{nm}{k}"] = oi_level_change(a, int(r["t"]), k)
    return out


DELAYS = (0, 1, 3, 5)


def delay_labels(df: pd.DataFrame, opt_loader=LD.load_opt_oi, hold: int = 30) -> pd.DataFrame:
    """LABELS (not features) for the entry-delay use: the bought ATM option's close-to-close move x qty from the entry
    row + d to + d + hold (rows of the day; NaN past 15:29 or with no print within 2 rows). Charges are not taken off:
    they are nearly the same for every d, so they cancel in 'delayed minus immediate'."""
    out = pd.DataFrame(np.nan, index=df.index, columns=[f"raw_d{d}" for d in DELAYS])
    day = pd.to_datetime(df["day"])
    for (und, yr), g in df.groupby([df["und"], day.dt.year]):
        o = opt_loader(und, int(yr), set(day[g.index]))
        if not len(o):
            continue
        by = {k: v for k, v in o.groupby(["day", "s", "strike"])}
        for i, r in g.iterrows():
            gg = by.get((day[i], "C" if int(r["side"]) > 0 else "P", float(r["strike"])))
            if gg is None:
                continue
            a = np.full(375, np.nan)
            mm = gg["m"].values
            ok = (mm >= 0) & (mm < 375)
            a[mm[ok]] = gg["close"].values[ok]
            def px(j):
                for q in (j, j - 1, j - 2):
                    if 0 <= q < 375 and np.isfinite(a[q]):
                        return a[q]
                return NAN
            e = int(r["entry_row"])
            for d in DELAYS:
                j0, j1 = e + d, e + d + hold
                if j1 > 374:
                    continue
                p0, p1 = px(j0), px(j1)
                if np.isfinite(p0) and np.isfinite(p1):
                    out.at[i, f"raw_d{d}"] = (p1 - p0) * float(r["qty"])
    return out


def build_delay(cache: bool = True) -> pd.DataFrame:
    p = LD.CACHE / "liq_delay.parquet"
    df = LD.load_liq()
    if cache and p.exists():
        nf = pd.read_parquet(p)
        if len(nf) == len(df):
            return nf.set_index(df.index)
    nf = delay_labels(df)
    nf.to_parquet(p)
    return nf


def build_oi(cache: bool = True) -> pd.DataFrame:
    p = LD.CACHE / "liq_oifeat.parquet"
    df = LD.load_liq()
    if cache and p.exists():
        nf = pd.read_parquet(p)
        if len(nf) == len(df):
            return nf.set_index(df.index)
    nf = oi_features(df)
    nf.to_parquet(p)
    return nf


# ------------------------------------------------------------------------------------------------ from the row
def row_features(df: pd.DataFrame) -> pd.DataFrame:
    """Reads only the signal bar (sig_o/h/l/c), level, target, side and book_atr_pct: all known at the bar's close."""
    side = df["side"].astype(float).values
    c = df["sig_c"].astype(float).values
    atr = df["book_atr_pct"].astype(float).values * c
    ext = np.where(side > 0, df["sig_h"].astype(float).values, df["sig_l"].astype(float).values)
    lev = df["level"].astype(float).values
    tgt = df["target"].astype(float).values
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = np.isfinite(atr) & (atr > 0)
        sweep = np.where(ok, side * (ext - lev) / atr, NAN)
        room = np.where(ok & np.isfinite(tgt), side * (tgt - c) / atr, NAN)
    return pd.DataFrame({"sweep_atr": sweep, "target_atr": room, "no_target": (~np.isfinite(tgt)).astype(float)},
                        index=df.index)


# ------------------------------------------------------------------------------------------------ from the lake
def pool_facts(ones: list, d: date, tf: int, done: int, side: int, level: float) -> dict:
    """ones: 1-minute rows [(day, minute, o, h, l, c)] of the history and today up to the signal's last row ONLY. The
    book's bars closed by `done`; the last is the signal bar. Finds the pool whose edge is `level` on `side`."""
    out = {k: NAN for k in NEW_LAKE}
    out["pool_found"] = 0.0
    bars = H4.fold(ones, tf)
    bars = [b for b in bars if not (b[0] == d and b[1] + tf > done)]
    if len(bars) < 2 * H4.L + 2 or not (bars[-1][0] == d and bars[-1][1] + tf == done):
        return out
    O = np.array([b[2] for b in bars]); Hh = np.array([b[3] for b in bars])
    Lo = np.array([b[4] for b in bars]); Cl = np.array([b[5] for b in bars])
    i = len(bars) - 1
    po = H4.pool_zones(O, Hh, Lo, Cl)
    tol = max(1e-6 * abs(level), 1e-6)
    match = [p for p in po if p.side == side and p.known <= i and abs(p.edge - level) <= tol]
    if not match:
        return out
    p = max(match, key=lambda z: z.known)
    tr = [max(Hh[k], Cl[k - 1]) - min(Lo[k], Cl[k - 1]) for k in range(max(1, i - 13), i + 1)]
    atr = float(np.mean(tr)) if tr else NAN
    if side > 0:
        tests = sum(1 for k in range(p.known + 1, i) if Hh[k] >= p.bottom and Cl[k] <= p.top)
    else:
        tests = sum(1 for k in range(p.known + 1, i) if Lo[k] <= p.top and Cl[k] >= p.bottom)
    out.update(level_age=float(i - p.origin), level_known_age=float(i - p.known), level_tests=float(tests),
               zone_width_atr=float((p.top - p.bottom) / atr) if atr and atr > 0 else NAN, pool_found=1.0)
    return out


def ones_for(idx: pd.DataFrame, by_day: dict, d: pd.Timestamp, t: int) -> list:
    """History (the HIST_DAYS calendar days before) + today's rows with minute <= 09:15 + t."""
    rows = []
    for k in range(HIST_DAYS, 0, -1):
        dd = d - pd.Timedelta(days=k)
        if dd in by_day:
            rows.append(by_day[dd])
    if d in by_day:
        td = by_day[d]
        rows.append(td[td["minute"] <= OPEN_M + t])
    if not rows:
        return []
    z = pd.concat(rows)
    return [(r[0].date(), int(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]))
            for r in z[["day", "minute", "o", "h", "l", "c"]].itertuples(index=False)]


def lake_features(df: pd.DataFrame, index_loader=LD.load_index) -> pd.DataFrame:
    res = {}
    for und, g in df.groupby("und"):
        idx = index_loader(und)
        by_day = {k: v for k, v in idx.groupby("day")}
        for i, r in g.iterrows():
            ones = ones_for(idx, by_day, pd.Timestamp(r["day"]), int(r["t"]))
            res[i] = pool_facts(ones, pd.Timestamp(r["day"]).date(), int(r["minutes"]), int(r["signal_minute"]),
                                int(r["side"]), float(r["level"]))
    return pd.DataFrame.from_dict(res, orient="index").reindex(df.index)[list(NEW_LAKE)]


# ------------------------------------------------------------------------------------------------ cross
def cross_features(df: pd.DataFrame, r72: pd.DataFrame, vix_daily: pd.Series) -> pd.DataFrame:
    """liq_prior_*: other indices' rows of this dataset today whose bar closed by `done`; r72_*30: R72 raw breaks of
    any index today with close minute in (done - 30, done]; vix_regime: vix / median of the previous 20 sessions'
    closes (vix_daily: day -> close, days < 2026)."""
    out = pd.DataFrame(index=df.index, columns=list(NEW_CROSS), dtype=float)
    day = pd.to_datetime(df["day"])
    r72 = r72.copy()
    r72["done"] = OPEN_M + r72["t"].astype(int) + 1          # bar close of R72's signal bar (its last row t)
    r72["sd"] = np.where(r72["f_side"].astype(str) == "C", 1, -1)
    r72_by = {k: v for k, v in r72.groupby(pd.to_datetime(r72["day"]))}
    liq_by = {k: v for k, v in df.assign(_d=day).groupby("_d")}
    vd = vix_daily.sort_index()
    for i, r in df.iterrows():
        d, done, side = day[i], int(r["signal_minute"]), int(r["side"])
        g = liq_by[d]
        prior = g[(g["und"] != r["und"]) & (g["signal_minute"] <= done)]
        out.at[i, "liq_prior_same"] = float((prior["side"] == side).sum())
        out.at[i, "liq_prior_opp"] = float((prior["side"] == -side).sum())
        rr = r72_by.get(d)
        if rr is not None:
            w = rr[(rr["done"] <= done) & (rr["done"] > done - 30)]
            out.at[i, "r72_same30"] = float((w["sd"] == side).sum())
            out.at[i, "r72_opp30"] = float((w["sd"] == -side).sum())
        else:
            out.at[i, "r72_same30"] = 0.0
            out.at[i, "r72_opp30"] = 0.0
        prev = vd[vd.index < d].tail(20)
        v = float(r["vix"])
        out.at[i, "vix_regime"] = v / float(prev.median()) if len(prev) >= 10 and np.isfinite(v) else NAN
    return out.astype(float)


def vix_daily() -> pd.Series:
    v = LD.load_index("INDIAVIX")
    return v.groupby("day")["c"].last()


def build(cache: bool = True) -> pd.DataFrame:
    """The dataset (<= 2025) with every new feature; cached."""
    p = LD.CACHE / "liq_newfeat.parquet"
    df = LD.load_liq()
    if cache and p.exists():
        nf = pd.read_parquet(p)
        if len(nf) == len(df):
            return pd.concat([df, nf.set_index(df.index)], axis=1)
    nf = pd.concat([row_features(df), lake_features(df), cross_features(df, LD.load_r72(), vix_daily())], axis=1)
    LD.CACHE.mkdir(parents=True, exist_ok=True)
    nf.to_parquet(p)
    return pd.concat([df, nf], axis=1)


if __name__ == "__main__":
    import time
    t0 = time.time()
    if sys.argv[1:] == ["delay"]:
        o = build_delay(cache=False)
        df = LD.load_liq()
        print(round(time.time() - t0, 1), "s"); print(o.describe().T.to_string())
        ok = o["raw_d0"].notna() & df["ret30"].notna()
        print("corr raw_d0 vs ret30", np.corrcoef(o["raw_d0"][ok], df["ret30"][ok])[0, 1], int(ok.sum()))
        raise SystemExit
    if sys.argv[1:] == ["oi"]:
        o = build_oi(cache=False)
        print(round(time.time() - t0, 1), "s"); print(o.describe().T.to_string()); raise SystemExit
    out = build(cache=False)
    print(len(out), round(time.time() - t0, 1), "s")
    print(out[list(NEW_ALL)].describe().T.to_string())
