"""R250: the model's inputs exactly as the PHONE can compute them - the reference the Kotlin port is held to.

    python3 -I research/ai_trader/r250ref.py selftest     # with the whole history it must reproduce the research inputs

One function, `day_frame`, builds every proposal of one session (all 16 proposers, five indices) with the model's
inputs from: the five indices' minute bars of today and the K sessions before it, India VIX of today and the session
before, the calendar's days-to-expiry, the scheduled events and NSE's participant file published before today.
Nothing from the option chain (those inputs stay blank) and no VIX one-year percentile. It calls the research's own
functions (r235meta, r236ind, r237lib, r245gex, r230features), only on a short history - so the difference from the
research inputs is the warm-up alone. Signal source: the index. Plain-English notes, 11 Dec 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r230features as FE  # noqa: E402
import r235meta as ME  # noqa: E402
import r236ind as IN  # noqa: E402
import r237lib as LB  # noqa: E402
import r242arms as AR  # noqa: E402
import r245gex as GX  # noqa: E402
import r246enh as EN  # noqa: E402

DA = ME.DA
N = DA.N
K_PHONE = 20                                # sessions of minute history the phone keeps for this arm
CHAIN_ARRAYS = ("atm_iv", "straddle", "skew", "oi_c", "oi_p", "atm_vol", "atm_rng", "atm_traded")


class World:
    """Everything read once: the grids, VIX, participants, events, and the research's days-to-expiry."""

    def __init__(self):
        self.G = {u: dict(np.load(DA.GRID / f"{u}.npz")) for u in DA.UNDS}
        self.pos = {u: {int(d): i for i, d in enumerate(self.G[u]["days"])} for u in DA.UNDS}
        vz = np.load(DA.GRID / "INDIAVIX.npz")
        self.vix = {int(d): r for d, r in zip(vz["days"], vz["close"])}
        self.vdays = np.array(sorted(self.vix))
        self.part = pd.read_parquet(DA.GRID / "participants.parquet")
        self.pdates = np.array([pd.Timestamp(d).toordinal() for d in self.part.index])
        self.ev = FE.events()
        r = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "dte"])
        self.dte = {(u, int(d)): v for u, d, v in r.groupby(["und", "day"]).dte.first().reset_index().itertuples(index=False)}


def mini(g: dict, i: int, k: int | None, upto: int | None = None) -> dict:
    """Sessions i-k .. i of one index (k None: from the first); today's minutes after `upto` blanked."""
    a = 0 if k is None else max(i - k, 0)
    out = {"days": g["days"][a:i + 1]}
    for c in ("open", "high", "low", "close"):
        v = g[c][a:i + 1].copy()
        if upto is not None:
            v[-1, upto + 1:] = np.nan
        out[c] = v
    return out


def _ctx(W: World, u: str, d: int, vix_today: np.ndarray) -> dict | None:
    """The day's constants, as r230features.build makes them, from the 14 sessions before (no chain, no VIX year)."""
    g, i = W.G[u], W.pos[u][d]
    if i < 15:
        return None
    dd = date.fromordinal(d)
    hi, lo = np.nanmax(g["high"][i - 14:i], 1), np.nanmin(g["low"][i - 14:i], 1)
    pcl = g["close"][i - 1]
    k = np.searchsorted(W.vdays, d) - 1
    pk = np.searchsorted(W.pdates, d) - 1
    pr = W.part.iloc[pk] if pk >= 0 and d - W.pdates[pk] <= 7 else None
    todays = W.ev[W.ev.und.isin(["ALL", u])]
    prevd = date.fromordinal(int(g["days"][i - 1]))
    return dict(pc=pcl[np.isfinite(pcl)][-1] if np.isfinite(pcl).any() else np.nan, ph=hi[-1], pl=lo[-1], atr=np.nanmean(hi - lo), weekday=dd.weekday(),
                pvix=np.nanmean(W.vix[int(W.vdays[k])][-30:]) if k >= 0 else np.nan, vix_hist=np.zeros(0), lot=DA.lot(u, dd),
                dte=W.dte.get((u, d), np.nan), part={c: (float(pr[c]) if pr is not None else np.nan) for c in W.part.columns},
                ev={"ev_budget": int(((todays.kind == "budget") & (todays.date == dd)).any()),
                    "ev_rbi": int(((todays.kind == "rbi_policy") & (todays.date == dd)).any()),
                    "ev_fomc_overnight": int(((todays.kind == "fomc") & (todays.date >= prevd) & (todays.date < dd)).any())})


def day_frame(W: World, d: int, cols: list, k: int | None = K_PHONE, upto: int | None = None) -> pd.DataFrame:
    """Every proposal of session d with the phone's inputs. `upto`: only minutes <= upto of today are known (a live
    decision at that minute); None: the whole day (each bar still reads bars up to itself only)."""
    unds = [u for u in DA.UNDS if d in W.pos[u]]
    M = {u: mini(W.G[u], W.pos[u][d], k, upto) for u in unds}
    vix_today = W.vix.get(d, np.full(N, np.nan)).copy()
    if upto is not None:
        vix_today[upto + 1:] = np.nan
    props, bars_f, don = [], {}, {}
    for u in unds:
        x = ME.bars(M[u])
        S = ME.proposers(x)
        F2, S2 = IN.indicators(x, None)
        today = (x.day == d).to_numpy()
        don[u] = x[["day", "b"]].assign(f=S["DON20"], i=np.arange(len(x)))[today]
        for name, s in {**S, **S2}.items():
            kk = today & (s != 0)
            props.append(pd.DataFrame(dict(strat=name, und=u, day=d, b=x.b[kk].to_numpy(), side=s[kk])))
        bars_f[u] = pd.DataFrame({"b": x.b[today].to_numpy(), **{c: v[today] for c, v in F2.items()}, **{c: v[today] for c, v in LB.library(x).items()},
                                  **{c: v[today] for c, v in GX.tl_feats(x).items()}})
    # breadth Donchian, as r235meta.proposals: 4 of 5 the same way, never BANKNIFTY, the index's 100th bar or later
    j = None
    for u in unds:
        t = don[u].rename(columns={"f": u, "i": f"i_{u}"})
        j = t if j is None else j.merge(t, on=["day", "b"], how="outer")
    for s in (1, -1):
        cnt = sum((j[u] == s).astype(int) for u in unds)
        for u in unds:
            if u != "BANKNIFTY":
                kk = (cnt >= 4) & (j[u] == s) & (j[f"i_{u}"] >= 100)
                props.append(pd.DataFrame(dict(strat="BREADTH", und=u, day=d, b=j.b[kk].to_numpy(), side=s)))
    p = pd.concat(props, ignore_index=True)
    p["b"] = p.b.astype(int)
    p["dm"] = 5 * p.b + 4
    p = p[(p.dm + 1 >= ME.FIRST_E) & (p.dm + 1 <= ME.LAST_E)]
    # R52: the open outside yesterday's value area, confirmed by the first bar's close; never on its index's expiry day
    r52 = []
    for u in unds:                                         # r242arms.r52_signals' rule, one index at a time
        g = M[u]
        if len(g["days"]) < 2 or W.dte.get((u, d), np.nan) == 0 or (upto is not None and upto < 4):
            continue
        poc, vah, val = AR.H37.profile_levels(g["high"][-2:-1], g["low"][-2:-1], g["close"][-2:-1])[0]
        o, c = g["open"][-1], g["close"][-1]
        c5 = c[:5][np.isfinite(c[:5])]
        if not (poc == poc) or not np.isfinite(o).any() or not len(c5):
            continue
        op, cl = o[np.isfinite(o)][0], c5[-1]
        side = 1 if (op > vah and cl > vah) else (-1 if (op < val and cl < val) else 0)
        if side:
            r52.append(dict(strat="R52", und=u, day=d, b=0, side=side, dm=4))
    if r52:
        p = pd.concat([p, pd.DataFrame(r52)], ignore_index=True)
    if upto is not None:
        p = p[p.dm <= upto]
    p = p.sort_values(["day", "dm", "und", "strat"]).reset_index(drop=True)
    # the minute inputs (r230features.day_features) at minute 5b, and the day's constants for a proposal before 09:30
    feats = {}
    for u in unds:
        ctx = _ctx(W, u, d, vix_today)
        if ctx is None or not bool(W.G[u]["hasopt"][W.pos[u][d]]):
            continue
        arr = {c: M[u][c][-1] for c in ("open", "high", "low", "close")}
        arr.update({c: np.full(N, np.nan) for c in CHAIN_ARRAYS})
        arr["vix"] = vix_today
        feats[u] = (FE.day_features(arr, ctx, {o: M[o]["close"][-1] for o in unds if o != u}), arr["close"])
    rows = []
    for r in p.itertuples(index=False):
        rec = dict(strat=r.strat, und=r.und, day=d, b=r.b, dm=r.dm, side=r.side)
        if r.und in feats:
            F, close = feats[r.und]
            m = (r.dm // 5) * 5
            if r.dm >= 15 and np.isfinite(close[m]):
                rec.update({c: float(v[m]) for c, v in F.items()})
            elif r.dm < 15 and np.isfinite(close[15]) and (upto is None or upto >= 15):
                rec.update({c: float(F[c][15]) for c in EN.DAILY})
            elif r.dm < 15:                                # live, before 09:30: the day's constants are known at the open
                rec.update({c: float(F[c][0]) for c in EN.DAILY})
        bf = bars_f[r.und]
        hit = bf[bf.b == r.b]
        if len(hit):
            rec.update({c: float(hit[c].iloc[0]) for c in bf.columns if c != "b"})
        rows.append(rec)
    X = pd.DataFrame(rows)
    if not len(X):
        return X
    for c in cols:
        if c not in X.columns and not c.startswith("s_") and c not in ("strat_id", "und_id", "side_f", "confluence"):
            X[c] = np.nan
    X["strat_id"] = X.strat.map({s: i for i, s in enumerate(EN.STRATS16)}).astype(float)
    X["und_id"] = X.und.map({u: i for i, u in enumerate(DA.UNDS)}).astype(float)
    X["side_f"] = X.side.astype(float)
    for c in ME.SIGNED:
        X[f"s_{c}"] = X.side * X[c]
    for c, mid in ME.SIGNED_C:
        X[f"s_{c}"] = X.side * (X[c] - mid)
    # as the research built it: a proposal before 09:30 got its day constants AFTER the signed inputs were made, so its
    # signed participant input is blank (the model was trained that way)
    X.loc[X.dm < 15, "s_fut_net_fii"] = np.nan
    conf = np.zeros(len(X), int)
    for _, g in X.groupby(["und", "day", "side"], sort=False):
        dm, st, ix = g.dm.to_numpy(), g.strat.to_numpy(), g.index.to_numpy()
        for a in range(len(g)):
            w = (dm <= dm[a]) & (dm >= dm[a] - 15) & (st != st[a])
            conf[ix[a]] = len(set(st[w]))
    X["confluence"] = conf.astype(float)
    lib = [c for c in cols if c.startswith(("ma_", "os_", "ch_", "mv_", "tr_", "vo_", "mo_"))]
    for c in lib:
        if c not in LB.UNSIGNED:
            X[f"s_{c}"] = X.side * (X[c] - LB.CENTER.get(c, 0.0))
    for c in GX.SIGNED:
        X[f"s_{c}"] = X.side * X[c]
    X["s_tl"] = X.side * (X.tl_res_dist.fillna(0) - X.tl_sup_dist.fillna(0))
    X["year"] = date.fromordinal(d).year
    return X[["strat", "und", "day", "b", "dm", "side", "year"] + list(cols)]


def cmd_selftest(days=(738, 900, 1100, 1290)):
    """With the WHOLE history (k None) the reference must give the research's inputs on every phone input, for the
    proposals the research priced. Session numbers index NIFTY's grid."""
    import r250phone as PH
    X, cols = EN.build()
    miss = set(PH.missing_cols(cols))
    keep = [c for c in cols if c not in miss]
    W = World()
    worst = {}
    for n in days:
        d = int(W.G["NIFTY"]["days"][n])
        R = day_frame(W, d, cols, k=None)
        m = X[X.day == d].merge(R, on=["strat", "und", "day", "dm", "side"], how="left", suffixes=("", "_ref"))
        lost = int(m[f"{keep[0]}_ref"].isna().sum() if m[keep[0]].notna().all() else m.b_ref.isna().sum())
        bad = {}
        for c in keep:
            a, b = m[c].to_numpy(float), m[f"{c}_ref"].to_numpy(float)
            diff = np.where(np.isnan(a) & np.isnan(b), 0.0, np.abs(a - b) / np.maximum(1.0, np.abs(a)))
            diff = np.where(np.isnan(diff), np.inf, diff)
            if diff.max() > 1e-9:
                bad[c] = (float(diff.max()), int((diff > 1e-9).sum()))
        print(date.fromordinal(d), "research proposals", len(m), "reference proposals", len(R), "not found", lost, "inputs off", len(bad), dict(list(bad.items())[:8]), flush=True)
        worst[d] = bad
    return worst


_W = None


def _one(d: int):
    import warnings
    warnings.simplefilter("ignore")
    return day_frame(_W, d, _COLS)


def cmd_build(procs: int = 3):
    """Every session's phone frame (K_PHONE sessions of history), priced as the research pool was (-15% / +30% / 30
    minutes at 1x and 2x, for the walk's busy rule) -> ref_k20.parquet. Sessions from the 16th with options, 2021 on."""
    import json
    from multiprocessing import Pool
    global _W, _COLS
    _COLS = json.load(open(Path("~/.cache/iraalgo/ai/frozen_r249/meta.json").expanduser()))["cols"]
    _W = World()
    days = sorted({int(d) for u in DA.UNDS for d, h in zip(_W.G[u]["days"], _W.G[u]["hasopt"]) if h and date.fromordinal(int(d)).year >= 2021})
    with Pool(procs) as pool:
        parts = []
        for n, f in enumerate(pool.imap(_one, days, chunksize=8)):
            parts.append(f)
            if n % 100 == 0:
                print("built", n, "of", len(days), flush=True)
    X = pd.concat([f for f in parts if len(f)], ignore_index=True)
    X["e"] = X.dm + 1
    paths = ME.AG.Paths()
    X = ME.price_pool(ME.tradable(X, paths), paths, ME.expiry_map())
    X.to_parquet(DA.C / f"ref_k{K_PHONE}.parquet")
    print(X.shape, X.groupby("year").size().to_dict())


if __name__ == "__main__":
    {"selftest": cmd_selftest, "build": cmd_build}[sys.argv[1]]()
