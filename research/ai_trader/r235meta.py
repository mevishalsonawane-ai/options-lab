"""R235 (PREREG_META.md): the AI as a selector over 12 strategy proposers.

    python3 -I research/ai_trader/r235meta.py pool     # proposals + prices -> ~/.cache/iraalgo/ai/meta_pool.parquet
    python3 -I research/ai_trader/r235meta.py run      # learner + agent + tests -> results/meta.json

Every proposer reads the index's 5-minute bars up to the decision bar only (prefix test in test_r230.py); the learner's
inputs are R230 / R234 features at the latest grid minute at or before the decision. Signal source: the index; the option
is bought by the strike rule. Paper research only. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r231scalp as SC  # noqa: E402

DA, AG, SIM, S6, RB = SC.DA, SC.AG, SC.SIM, SC.S6, SC.RB
RES = HERE / "results"
NB = 75
STRATS = ("DON20", "BREADTH", "ORB15", "PDHL", "EMA", "ST", "RSI", "BB", "SWEEP", "PIVOT", "BIGBAR", "ENGULF")
YEARS = (2023, 2024, 2025, 2026)
TOPS = ("0.8", "0.9", "0.95")
STOP_F, TGT_F, HOLD = 0.15, 0.30, 30
FIRST_E, LAST_E = 5, 330
MAX_DAY = 3
SIGNED = ("r5", "r15", "r60", "r_open", "c_ema20", "ema20_60", "d_pdc_atr", "of_delta15", "of_cvd_day", "skew")
SIGNED_C = (("pos_day", 0.5), ("br_up15", 0.5), ("pcr_oi", 1.0), ("fut_net_fii", 0.0))


# ------------------------------------------------------------------------------------------------ bars and proposers
def bars(G: dict) -> pd.DataFrame:
    nd = len(G["days"])
    o, h, l, c = (G[k].reshape(nd, NB, 5) for k in ("open", "high", "low", "close"))
    hh = np.max(np.where(np.isfinite(h), h, -np.inf), 2)
    ll = np.min(np.where(np.isfinite(l), l, np.inf), 2)
    cc = np.full(hh.shape, np.nan)
    oo = np.full(hh.shape, np.nan)
    for j in range(5):
        cc = np.where(np.isfinite(c[:, :, j]), c[:, :, j], cc)
        oo = np.where(np.isfinite(oo), oo, o[:, :, j])
    ok = np.isfinite(cc)
    d = np.repeat(G["days"][:, None], NB, 1)
    b = np.repeat(np.arange(NB)[None, :], nd, 0)
    x = pd.DataFrame(dict(day=d[ok], b=b[ok], o=oo[ok], h=hh[ok], l=ll[ok], c=cc[ok]))
    x["o"] = x.o.fillna(x.c)
    return x.reset_index(drop=True)


def _first_per_day(day: np.ndarray, cond: np.ndarray) -> np.ndarray:
    """True only at the first True of each day."""
    s = pd.Series(cond.astype(int))
    return (cond & (s.groupby(day).cumsum().to_numpy() == 1))


def _prev_day(x: pd.DataFrame):
    g = x.groupby("day").agg(H=("h", "max"), L=("l", "min"), C=("c", "last"))
    p = g.shift(1)
    return (x.day.map(p.H).to_numpy(), x.day.map(p.L).to_numpy(), x.day.map(p.C).to_numpy())


def _rma(v: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(v).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()


def supertrend_dir(h, l, c, n=10, mult=3.0) -> np.ndarray:
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = _rma(tr, n)
    mid = (h + l) / 2.0
    ub, lb = mid + mult * atr, mid - mult * atr
    fu, fl = ub.copy(), lb.copy()
    d = np.ones(len(c), int)
    for i in range(1, len(c)):
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        d[i] = 1 if c[i] > fu[i - 1] else (-1 if c[i] < fl[i - 1] else d[i - 1])
    return d


def proposers(x: pd.DataFrame) -> dict:
    """{name: side array (+1 CE, -1 PE, 0 none)} for one index's continuous 5-minute bars. Bar i reads bars <= i only."""
    o, h, l, c = (x[k].to_numpy(float) for k in ("o", "h", "l", "c"))
    day, b = x.day.to_numpy(), x.b.to_numpy()
    H, L, C = pd.Series(h), pd.Series(l), pd.Series(c)
    out = {}
    ph, pl = H.rolling(20).max().shift(1).to_numpy(), L.rolling(20).min().shift(1).to_numpy()
    out["DON20"] = np.where(c > ph, 1, np.where(c < pl, -1, 0))
    # opening range: the day's bars 0..2
    orh = x.h.where(x.b <= 2).groupby(x.day).transform("max").to_numpy()
    orl = x.l.where(x.b <= 2).groupby(x.day).transform("min").to_numpy()
    out["ORB15"] = np.where(_first_per_day(day, (b >= 3) & (c > orh)), 1, 0) + np.where(_first_per_day(day, (b >= 3) & (c < orl)), -1, 0)
    pdh, pdl, pdc = _prev_day(x)
    out["PDHL"] = np.where(_first_per_day(day, c > pdh), 1, 0) + np.where(_first_per_day(day, c < pdl), -1, 0)
    d = (C.ewm(span=9, adjust=False).mean() - C.ewm(span=21, adjust=False).mean()).to_numpy()
    dp = np.r_[np.nan, d[:-1]]
    out["EMA"] = np.where((d > 0) & (dp <= 0), 1, np.where((d < 0) & (dp >= 0), -1, 0))
    st = supertrend_dir(h, l, c)
    sp = np.r_[st[0], st[:-1]]
    out["ST"] = np.where((st == 1) & (sp == -1), 1, np.where((st == -1) & (sp == 1), -1, 0))
    ch = np.r_[0.0, np.diff(c)]
    rs = _rma(np.maximum(ch, 0), 14) / np.maximum(_rma(np.maximum(-ch, 0), 14), 1e-12)
    rsi = 100 - 100 / (1 + rs)
    rp = np.r_[np.nan, rsi[:-1]]
    out["RSI"] = np.where((rp < 30) & (rsi >= 30), 1, np.where((rp > 70) & (rsi <= 70), -1, 0))
    mid, sd = C.rolling(20).mean().to_numpy(), C.rolling(20).std(ddof=0).to_numpy()
    up, lo = mid + 2 * sd, mid - 2 * sd
    cp, upp, lop = np.r_[np.nan, c[:-1]], np.r_[np.nan, up[:-1]], np.r_[np.nan, lo[:-1]]
    out["BB"] = np.where((c > up) & (cp <= upp), 1, np.where((c < lo) & (cp >= lop), -1, 0))
    out["SWEEP"] = np.where((l < pdl) & (c > pdl), 1, np.where((h > pdh) & (c < pdh), -1, 0))
    P = (pdh + pdl + pdc) / 3.0
    r1, s1 = 2 * P - pdl, 2 * P - pdh
    out["PIVOT"] = np.where(_first_per_day(day, c > r1), 1, 0) + np.where(_first_per_day(day, c < s1), -1, 0)
    rng = h - l
    mr = pd.Series(rng).rolling(20).mean().shift(1).to_numpy()
    pos = (c - l) / np.where(rng > 0, rng, np.nan)
    big = rng > 2 * mr
    out["BIGBAR"] = np.where(big & (pos >= 0.75), 1, np.where(big & (pos <= 0.25), -1, 0))
    c1, c2, c3, c4 = (np.r_[[np.nan] * k, c[:-k]] for k in (1, 2, 3, 4))
    o1 = np.r_[np.nan, o[:-1]]
    dn3 = (c1 < c2) & (c2 < c3) & (c3 < c4)
    up3 = (c1 > c2) & (c2 > c3) & (c3 > c4)
    out["ENGULF"] = np.where(dn3 & (c1 < o1) & (c > o) & (o <= c1) & (c >= o1), 1,
                             np.where(up3 & (c1 > o1) & (c < o) & (o >= c1) & (c <= o1), -1, 0))
    return {k: np.nan_to_num(v).astype(int) for k, v in out.items()}


def proposals(G_all: dict) -> pd.DataFrame:
    rows, don = [], {}
    for u in DA.UNDS:
        x = bars(G_all[u])
        S = proposers(x)
        don[u] = x[["day", "b"]].assign(f=S["DON20"], i=np.arange(len(x)))
        for name, s in S.items():
            k = s != 0
            rows.append(pd.DataFrame(dict(strat=name, und=u, day=x.day[k], b=x.b[k], side=s[k])))
    j = None
    for u in DA.UNDS:
        t = don[u].rename(columns={"f": u, "i": f"i_{u}"})
        j = t if j is None else j.merge(t, on=["day", "b"], how="outer")
    for s in (1, -1):
        cnt = sum((j[u] == s).astype(int) for u in DA.UNDS)
        for u in DA.UNDS:
            if u == "BANKNIFTY":
                continue
            k = (cnt >= 4) & (j[u] == s) & (j[f"i_{u}"] >= 100)
            rows.append(pd.DataFrame(dict(strat="BREADTH", und=u, day=j.day[k], b=j.b[k], side=s)))
    p = pd.concat(rows, ignore_index=True)
    p["dm"] = 5 * p.b + 4
    p["e"] = p.dm + 1
    p = p[(p.e >= FIRST_E) & (p.e <= LAST_E)]
    p["year"] = [date.fromordinal(int(v)).year for v in p.day]
    return p.sort_values(["day", "dm", "und", "strat"]).reset_index(drop=True)


# ------------------------------------------------------------------------------------------------ pricing the pool
def price_pool(p: pd.DataFrame, paths, exp: dict) -> pd.DataFrame:
    """Price every proposal (unique entries once) at 1x and 2x: adds net1, net2, xr; drops the unpriceable."""
    uniq = p.drop_duplicates(["und", "day", "dm", "side"])[["und", "day", "dm", "side"]]
    print(len(p), "proposals,", len(uniq), "unique entries", flush=True)
    res = {}
    for n, r in enumerate(uniq.itertuples(index=False)):
        sd = "C" if r.side > 0 else "P"
        Cp, _ = paths.contract(r.und, int(r.day), int(r.dm), sd)
        if Cp is None:
            continue
        dd = date.fromordinal(int(r.day))
        qty = DA.lot(r.und, dd)
        sq_day = AG.SQ_EXP if exp.get((r.und, int(r.day)), 0) == 1 else AG.SQ
        e = int(r.dm) + 1
        if e >= sq_day:
            continue
        sq = min(e + HOLD, sq_day)
        rec = {}
        for cost in ("1x", "2x"):
            fb, fs, fst, tk = SIM.SLIP[cost]
            E, re_, rx, ef, xr, why = SIM.simulate(np.asarray(Cp, np.float64), e, sq, -1, STOP_F, TGT_F, qty, fb, fs, fst, tk)
            if ef < 0:
                rec = None
                break
            rec[cost] = float(S6.net([re_], [rx], [qty], S6.dn_of([dd]), [r.und in DA.BSE])[0])
            rec["xr"] = int(xr)
        if rec:
            res[(r.und, int(r.day), int(r.dm), int(r.side))] = rec
        if n % 20000 == 0:
            print(" priced", n, flush=True)
    p = p.copy()
    key = list(zip(p.und, p.day.astype(int), p.dm.astype(int), p.side.astype(int)))
    p["net1"] = [res.get(k, {}).get("1x", np.nan) for k in key]
    p["net2"] = [res.get(k, {}).get("2x", np.nan) for k in key]
    p["xr"] = [res.get(k, {}).get("xr", -1) for k in key]
    return p[np.isfinite(p.net2)].reset_index(drop=True)


def expiry_map() -> dict:
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "is_expiry"])
    return {(u, int(d)): int(e) for u, d, e in rows.groupby(["und", "day"]).is_expiry.max().reset_index().itertuples(index=False)}


def tradable(p: pd.DataFrame, paths) -> pd.DataFrame:
    p = p[[int(d) in paths.pos[u] and bool(paths.G[u]["hasopt"][paths.pos[u][int(d)]]) for u, d in zip(p.und, p.day)]]
    return p[p.year >= 2021].reset_index(drop=True)


def cmd_pool():
    paths = AG.Paths()
    p = price_pool(tradable(proposals(paths.G), paths), paths, expiry_map())
    p.to_parquet(DA.C / "meta_pool.parquet")
    print(p.groupby(["strat", "year"]).net2.agg(["size", "sum"]).round(0).unstack(0).to_string())


# ------------------------------------------------------------------------------------------------ learner inputs
def design(p: pd.DataFrame, strats=STRATS) -> tuple[pd.DataFrame, list[str]]:
    F = pd.read_parquet(DA.C / "rows_flow.parquet")
    fcols = [c for c in F.columns if not c.startswith("y_") and c not in ("und", "day", "m", "year")]
    num = F[fcols].select_dtypes("number").columns
    F[num] = F[num].replace([np.inf, -np.inf], np.nan)
    p = p.copy()
    p["m"] = (p.dm // 5) * 5
    X = p.merge(F[["und", "day", "m"] + fcols], on=["und", "day", "m"], how="left")
    X["strat_id"] = X.strat.map({s: i for i, s in enumerate(strats)}).astype(float)
    X["und_id"] = X.und.map({u: i for i, u in enumerate(DA.UNDS)}).astype(float)
    X["side_f"] = X.side.astype(float)
    sg = []
    for c in SIGNED:
        X[f"s_{c}"] = X.side * X[c]
        sg.append(f"s_{c}")
    for c, mid in SIGNED_C:
        X[f"s_{c}"] = X.side * (X[c] - mid)
        sg.append(f"s_{c}")
    # confluence: other proposers on the same index and side within the last 15 minutes (this bar included)
    conf = np.zeros(len(X), int)
    for _, g in X.groupby(["und", "day", "side"], sort=False):
        dm, st, ix = g.dm.to_numpy(), g.strat.to_numpy(), g.index.to_numpy()
        for a in range(len(g)):
            w = (dm <= dm[a]) & (dm >= dm[a] - 15) & (st != st[a])
            conf[ix[a]] = len(set(st[w]))
    X["confluence"] = conf.astype(float)
    cols = fcols + ["strat_id", "und_id", "side_f", "confluence"] + sg
    return X, cols


def agent(t: pd.DataFrame, thr: float) -> pd.DataFrame:
    """Walk each day in time: score >= thr, the index free, at most MAX_DAY a day. t sorted by day, dm, -score."""
    take = []
    for day, g in t.groupby("day", sort=True):
        busy, n = {}, 0
        for r in g.itertuples():
            if n >= MAX_DAY:
                break
            if r.score < thr or busy.get(r.und, -1) >= r.dm:
                continue
            busy[r.und] = r.xr
            n += 1
            take.append(r.Index)
    return t.loc[take]


def cmd_run():
    p = pd.read_parquet(DA.C / "meta_pool.parquet")
    X, cols = design(p)
    evaluate(X, cols, "meta", "meta_scored")


def train_split(X: pd.DataFrame, Y: int, days_all: np.ndarray) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(train, test) for test year Y: every session before the year, less a 5-session embargo."""
    te = X[X.year == Y]
    k = np.searchsorted(days_all, te.day.min())
    return X[X.day < days_all[max(k - 5, 0)]], te


def evaluate(X: pd.DataFrame, cols: list, name: str, scored_name: str, strats=STRATS, scorer=None) -> dict:
    """Walk-forward learner, agent, tests -> results/<name>.json (R235; R236 calls it with more proposers and inputs).
    scorer(tr, te, cols, Y) -> (training scores, test scores) replaces the LightGBM fit (R238's network)."""
    import lightgbm as lgb
    import r230models as MO
    X["y"] = (X.net2 > 0).astype(float)
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    out = {"pool": {}, "cells": {c: {} for c in TOPS}, "model": {}}
    for s in strats:
        g = X[X.strat == s]
        out["pool"][s] = {str(Y): dict(n=int((g.year == Y).sum()), win=round(float((g.net2[g.year == Y] > 0).mean()), 4),
                                       net2=round(float(g.net2[g.year == Y].sum()))) for Y in YEARS}
    picks = {}
    scored = []
    for Y in YEARS:
        tr, te = train_split(X, Y, days_all)
        if scorer is None:
            m = lgb.LGBMClassifier(**MO.LGB).fit(tr[cols].to_numpy(float), tr.y.to_numpy())
            ptr = m.predict_proba(tr[cols].to_numpy(float))[:, 1]
            te = te.assign(score=m.predict_proba(te[cols].to_numpy(float))[:, 1])
        else:
            ptr, pte = scorer(tr, te, cols, Y)
            te = te.assign(score=pte)
        scored.append(te)
        out["model"][str(Y)] = dict(train=int(len(tr)), test=int(len(te)), auc=round(MO.auc(te.y.to_numpy(), te.score.to_numpy()), 4),
                                    base_win=round(float(te.y.mean()), 4))
        ts = te.sort_values(["day", "dm", "score"], ascending=[True, True, False])
        for q in TOPS:
            a = agent(ts, float(np.quantile(ptr, float(q))))
            picks[(Y, q)] = a
            nd = len(days_all[(days_all >= date(Y, 1, 1).toordinal()) & (days_all <= date(Y, 12, 31).toordinal())])
            out["cells"][q][str(Y)] = dict(trades=int(len(a)), per_day=round(len(a) / nd, 2), win2=round(float((a.net2 > 0).mean()), 4) if len(a) else None,
                                           net2=round(float(a.net2.sum())), net1=round(float(a.net1.sum())))
        print(Y, out["model"][str(Y)], {q: out["cells"][q][str(Y)] for q in TOPS}, flush=True)
    pd.concat(scored).to_parquet(DA.C / f"{scored_name}.parquet")
    yn = lambda Y, q: float(picks[(Y, q)].net2.sum())
    chosen = {Y: max(TOPS, key=lambda q: sum(yn(y, q) for y in range(2023, Y))) for Y in (2024, 2025, 2026)}
    out["chosen"] = {str(k): v for k, v in chosen.items()}
    yd = {Y: days_all[(days_all >= date(Y, 1, 1).toordinal()) & (days_all <= date(Y, 12, 31).toordinal())] for Y in YEARS}
    t = pd.concat([picks[(Y, chosen[Y])] for Y in (2024, 2025, 2026)])
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    for cost, col in (("1x", "net1"), ("2x", "net2")):
        s = t.groupby("day")[col].sum().reindex(alld, fill_value=0.0)
        out[cost] = dict(by_year={str(Y): dict(trades=int((t.year == Y).sum()), net=round(float(t[col][t.year == Y].sum())),
                                               win=round(float((t[col][t.year == Y] > 0).mean()), 4)) for Y in (2024, 2025, 2026)},
                         stats=RB.stats(t[col].to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                         mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    out["by_strategy_taken"] = t.groupby("strat").net2.agg(["size", "sum"]).round(0).to_dict("index")
    # twins: the same number of trades each day, drawn at random from that day's proposals
    rng = np.random.default_rng(235)
    pool_by_day = {d: g.net2.to_numpy() for d, g in X[X.year.isin([2024, 2025, 2026])].groupby("day")}
    cnt = t.groupby("day").size()
    tw = np.zeros(1000)
    for d, k in cnt.items():
        a = pool_by_day[d]
        tw += a[rng.integers(0, len(a), size=(1000, k))].sum(1)
    real = float(t.net2.sum())
    out["twins"] = dict(real=round(real), median=round(float(np.median(tw))), p95=round(float(np.percentile(tw, 95))),
                        p=round(RB.twin_p(real, tw), 4))
    d45 = np.concatenate([yd[2024], yd[2025]])
    ps = [RB.sign_flip_p(pd.concat([picks[(Y, q)] for Y in (2024, 2025)]).groupby("day").net2.sum().reindex(d45, fill_value=0.0).to_numpy())
          for q in TOPS]
    out["bh_2x_2024_25"] = {q: dict(p=round(p_, 4), q=round(float(qq), 4)) for q, p_, qq in zip(TOPS, ps, RB.bh(ps))}
    out["bh_p_2x_2024_25"] = dict(zip(TOPS, ps))
    json.dump(out, open(RES / f"{name}.json", "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("chosen", "2x", "twins", "bh_2x_2024_25", "by_strategy_taken")}, indent=1, default=float))
    return out


if __name__ == "__main__":
    {"pool": cmd_pool, "run": cmd_run}[sys.argv[1]]()
