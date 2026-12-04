"""R221 study (PREREG.md): combinations of R220's strategies - A votes, B category consensus, C walk-forward-selected
ensembles (portfolio and vote), D learned combination (logistic regression and gradient boosting, walk-forward), E a
portfolio of uncorrelated variants. 538 variants, one BH pass, R218's account rules, R220's signal code and simulator.

    python3 research/hunt/r221_combinations/r221rebuild.py   # first: R220's per-trade records (checked equal to R220)
    python3 research/hunt/r221_combinations/r221study.py run   # -> results/*.json, all_variants.csv.gz

Signal source: the index (r220sig, setting 0 or the selected settings); the option is bought ATM (r220study.pack) and
priced by r220sim; the account walk is r218sim.walk. Plain-English notes, 4 Dec 2026.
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
for p in (str(HERE), str(R220), str(ROOT), str(HERE.parent / "r218_small_account")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220data as DA  # noqa: E402
import r220ind as I  # noqa: E402
import r220sig as SG  # noqa: E402
import r220sim as SM  # noqa: E402
import r220study as ST  # noqa: E402
import r221comb as CB  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CACHE = ST.CACHE.parent / "r221"
UNDS = ST.UNDS
STOPS, TGTS = ST.STOPS, ST.TGTS
EXITS = [(s, t) for s in STOPS for t in TGTS]
YEARS = ST.YEARS
BLOCKS = ST.WF_BLOCKS
A_K, A_W, A_M = (3, 5, 8, 12, 20), (1, 5, 15), (0, 2)
AB_K, AB_W = (2, 3, 4, 6), (1, 5, 15)
B_RULE, B_W, B_G = ("2of3", "3of3"), (5, 15, 30), (1, 2)
C_N = (3, 5, 10, 20)
C_W = 15
D_MODELS = ("logit", "gbm")
D_EXITS = ((0.3, 0.6), (0.3, None), (0.2, 0.3))
D_Q = (0.90, 0.95, 0.98, 0.99, 0.995)
D_MIN_VAL = 20
E_N, E_CAP = (3, 5, 10), (0.1, 0.3)
N_TOTAL = 538
SEED = 221


# ================================================================================================ the pool and votes
def pool() -> list[dict]:
    out = []
    for s in ST.catalog()["strategies"]:
        if s["testable_with_our_data"] == "no" or s["id"] in CB.EXCLUDED:
            continue
        out.append(s)
    return out


def tname(t):
    return "none" if t is None else str(int(t * 100))


def day_ok(u: str) -> np.ndarray:
    m = DA.market(u)
    return np.asarray(m.hasopt, bool) & ~np.asarray(m.exp, bool)


@lru_cache(maxsize=None)
def grids(u: str, members: tuple) -> np.ndarray:
    """(S, nd, N) int8 entry grids of the (sid, si) members on index u."""
    nd = len(DA.market(u).days)
    out = np.zeros((len(members), nd, CB.N), np.int8)
    for j, (sid, si) in enumerate(members):
        e = ST.signals(sid, si)[u]
        out[j] = CB.event_grid(nd, e["i"], e["t"], e["side"])
    return out


def pool_members() -> tuple:
    return tuple((s["id"], 0) for s in pool())


def pool_cats() -> list:
    return [s["category"] for s in pool()]


@lru_cache(maxsize=None)
def pool_votes(u: str, w: int) -> np.ndarray:
    G = grids(u, pool_members())
    return np.stack([CB.votes(G[j], w) for j in range(G.shape[0])])


# ================================================================================================ candidates and the walk
def cands(name: str, ents: dict) -> dict:
    """ents: u -> (i, t, side). Packed by R220's own pack (ATM, non-expiry days, decision <= 14:30)."""
    ev = {}
    for u in UNDS:
        i, t, s = ents[u]
        ev[u] = I.Ev(i, t, s, win=(CB.LO, CB.LAST))
    ST._SIG[(name, 0)] = ev
    try:
        c = ST.pack(name, 0)
    finally:
        ST._SIG.pop((name, 0), None)
    return c


def priced(c: dict, stop, tgt) -> pd.DataFrame:
    """Every candidate priced at 2x and 1x (no walk yet)."""
    r2 = ST.price_cands(c, stop, tgt, "2x")
    r1 = ST.price_cands(c, stop, tgt, "1x")
    assert (r1["xr"] == r2["xr"]).all()
    return pd.DataFrame(dict(day=c["day"], i=c["i"], t=c["t"], uo=c["uo"], side=c["side"], qty=c["qty"],
                             ef=r2["ef"], xr=r2["xr"], net2=r2["net"], net1=r1["net"], why=r2["why"],
                             real_e=r2["real_e"], stop=float(stop), tgt=np.nan if tgt is None else float(tgt)))


def walk_frame(df: pd.DataFrame) -> pd.DataFrame:
    """The account walk (r218sim.walk) over candidates in the frame's order (stable: ties go to the earlier row)."""
    if not len(df):
        return df.iloc[:0].copy()
    take = SM.walk(df.day.values, df.t.values, df.uo.values, df.ef.values, df.xr.values, df.net2.values)
    return df[take].reset_index(drop=True)


def year_of(days) -> np.ndarray:
    return np.array([date.fromordinal(int(d)).year for d in days], int)


@lru_cache(maxsize=None)
def cal_all() -> tuple:
    return tuple(ST.calendar())


def cut_for(Y: int) -> int:
    start = date(Y, 1, 1).toordinal()
    before = [d for d in cal_all() if d < start]
    return before[-ST.EMBARGO]


# ================================================================================================ families A and B
def fam_A_B():
    """-> list of (v, priced-candidates frame) for A-raw, A-bal, B (the walk is applied later)."""
    out = []
    cats = pool_cats()
    catnames = sorted(set(cats))
    for w in A_W:
        V = {u: pool_votes(u, w) for u in UNDS}
        UD = {u: CB.counts(V[u]) for u in UNDS}
        CV = {u: CB.cat_votes(V[u], cats, catnames) for u in UNDS}
        for k in A_K:
            for m in A_M:
                ents = {u: CB.raw_entries(UD[u][0], UD[u][1], k, m, day_ok(u)) for u in UNDS}
                c = cands(f"A-raw|k{k}|w{w}|m{m}", ents)
                cell = (A_K.index(k), A_W.index(w), A_M.index(m))
                for st, tg in EXITS:
                    v = dict(fam="A-raw", id=f"A-raw|k{k}|w{w}|m{m}|stop{int(st * 100)}|tgt{tname(tg)}",
                             stop=st, tgt=tg, cell=cell + (STOPS.index(st), TGTS.index(tg)), setting=dict(k=k, w=w, m=m))
                    out.append((v, priced(c, st, tg)))
        for k in AB_K:
            ents = {u: CB.balanced_entries(CV[u], k, day_ok(u)) for u in UNDS}
            c = cands(f"A-bal|k{k}|w{w}", ents)
            cell = (AB_K.index(k), AB_W.index(w))
            for st, tg in EXITS:
                v = dict(fam="A-bal", id=f"A-bal|k{k}|w{w}|stop{int(st * 100)}|tgt{tname(tg)}", stop=st, tgt=tg,
                         cell=cell + (STOPS.index(st), TGTS.index(tg)), setting=dict(k=k, w=w))
                out.append((v, priced(c, st, tg)))
    for w in B_W:
        V = {u: pool_votes(u, w) for u in UNDS}
        for g in B_G:
            GV = {u: CB.group_votes(V[u], cats, g) for u in UNDS}
            for rule in B_RULE:
                ents = {u: CB.group_entries(GV[u], rule, day_ok(u)) for u in UNDS}
                c = cands(f"B|{rule}|w{w}|g{g}", ents)
                cell = (B_RULE.index(rule), B_W.index(w), B_G.index(g))
                for st, tg in EXITS:
                    v = dict(fam="B", id=f"B|{rule}|w{w}|g{g}|stop{int(st * 100)}|tgt{tname(tg)}", stop=st, tgt=tg,
                             cell=cell + (STOPS.index(st), TGTS.index(tg)), setting=dict(rule=rule, w=w, g=g))
                    out.append((v, priced(c, st, tg)))
    return out


# ================================================================================================ families C and E
@lru_cache(maxsize=None)
def r220_records():
    tr = pd.read_pickle(CACHE / "r220_trades.pkl")
    keep = {s["id"] for s in pool()}
    V = {v["id"]: v for v in ST.variants() if v["sid"] in keep}
    rec = {vid: (tr[vid].day.values.astype(np.int64), tr[vid].net2.values) for vid in V}
    return rec, V


_PACK = {}


def member_frame(v: dict) -> pd.DataFrame:
    """One R220 variant's candidates (its own entries and exits), priced."""
    key = (v["sid"], v["si"])
    if key not in _PACK:
        _PACK[key] = ST.pack(v["sid"], v["si"])
    return priced(_PACK[key], v["stop"], v["tgt"]).assign(vid=v["id"])


def selections():
    """Per block: C's top-N lists and E's uncorrelated lists, from training rows only."""
    rec, V = r220_records()
    sid_of = {k: v["sid"] for k, v in V.items()}
    cal = list(cal_all())
    out = {}
    for Y in BLOCKS:
        cut = cut_for(Y)
        r = {f"C{n}": CB.select_top(rec, sid_of, cut, n) for n in C_N}
        for n in E_N:
            for cap in E_CAP:
                r[f"E{n}|{cap}"] = CB.select_uncorrelated(rec, sid_of, cut, n, cap, cal)
        r["cut"] = cut
        out[Y] = r
    return out


def portfolio(sel: dict, key: str) -> pd.DataFrame:
    """C-port / E: each block's selected variants traded together under one walk (better rank first in a tie)."""
    _, V = r220_records()
    parts = []
    for Y in BLOCKS:
        for rank, vid in enumerate(sel[Y][key]):
            f = member_frame(V[vid])
            f = f[year_of(f.day.values) == Y] if len(f) else f
            parts.append(f.assign(rank=rank))
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True).sort_values(["rank"], kind="stable").reset_index(drop=True)
    return walk_frame(df)


def cvote_cands(sel: dict, n: int) -> dict:
    """C-vote: per block, the selected variants' settings vote (w 15); CE when >= vote_k(N) agree and none against."""
    _, V = r220_records()
    ents = {u: ([], [], []) for u in UNDS}
    for Y in BLOCKS:
        members = tuple(sorted({(V[vid]["sid"], V[vid]["si"]) for vid in sel[Y][f"C{n}"]}))
        if not members:
            continue
        k = CB.vote_k(n)
        for u in UNDS:
            G = grids(u, members)
            VV = np.stack([CB.votes(G[j], C_W) for j in range(G.shape[0])])
            up, dn = CB.counts(VV)
            ok = day_ok(u) & (year_of(DA.market(u).days) == Y)
            i, t, s = CB.raw_entries(up, dn, k, 0, ok)
            for a, b in zip(ents[u], (i, t, s)):
                a.append(b)
    return {u: tuple(np.concatenate(x) if x else np.zeros(0, np.int64) for x in ents[u]) for u in UNDS}


def fam_C_E(sel):
    out = []
    for n in C_N:
        v = dict(fam="C-port", id=f"C-port|N{n}", stop=None, tgt=None, cell=(C_N.index(n),), setting=dict(N=n))
        out.append((v, portfolio(sel, f"C{n}")))
    for n in C_N:
        c = cands(f"C-vote|N{n}", cvote_cands(sel, n))
        for st, tg in EXITS:
            v = dict(fam="C-vote", id=f"C-vote|N{n}|stop{int(st * 100)}|tgt{tname(tg)}", stop=st, tgt=tg,
                     cell=(C_N.index(n), STOPS.index(st), TGTS.index(tg)), setting=dict(N=n, k=CB.vote_k(n), w=C_W))
            out.append((v, walk_frame(priced(c, st, tg))))
    for n in E_N:
        for cap in E_CAP:
            v = dict(fam="E", id=f"E|N{n}|cap{cap}", stop=None, tgt=None, cell=(E_N.index(n), E_CAP.index(cap)),
                     setting=dict(N=n, cap=cap))
            out.append((v, portfolio(sel, f"E{n}|{cap}")))
    return out


# ================================================================================================ family D
def d_tables():
    """Per index: features (signed per side) for every (day, D row, side) on tradable days, and the candidates."""
    cats = pool_cats()
    catnames = sorted(set(cats))
    T = {}
    for u in UNDS:
        m = DA.market(u)
        ok = day_ok(u)
        V15 = pool_votes(u, 15)
        Vw = {w: CB.counts(pool_votes(u, w)) for w in (1, 5, 15)}
        CV15 = CB.cat_votes(V15, cats, catnames)
        vt, cnt, num = CB.features(m.idx, ST.ctx(u).pC, V15, Vw, CV15)
        T[u] = dict(X={s: CB.signed_matrix(vt, cnt, num, s, u == "SENSEX") for s in (1, -1)}, R=len(CB.D_ROWS))
        ii = np.flatnonzero(ok)
        I_, J_ = np.meshgrid(ii, np.arange(len(CB.D_ROWS)), indexing="ij")
        I_, J_ = I_.ravel(), J_.ravel()
        T[u]["ents"] = (np.r_[I_, I_], np.r_[CB.D_ROWS[J_], CB.D_ROWS[J_]], np.r_[np.ones(len(I_), int), -np.ones(len(I_), int)])
    return T


def d_rows(T, c):
    """The feature row of each packed candidate."""
    X = np.zeros((len(c["e"]), T[UNDS[0]]["X"][1].shape[1]))
    for uo, u in enumerate(UNDS):
        m = c["uo"] == uo
        j = (c["t"][m] - CB.D_ROWS[0]) // 5
        r = c["i"][m] * T[u]["R"] + j
        for s in (1, -1):
            ms = c["side"][m] == s
            X[np.flatnonzero(m)[ms]] = T[u]["X"][s][r[ms]]
    return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)


def _model(kind):
    if kind == "logit":
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000))
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05, random_state=SEED)


def _pick(df: pd.DataFrame, p: np.ndarray, thr: float) -> pd.DataFrame:
    """Per (index, day, minute) the better side; kept when its probability is above thr; then the walk."""
    d = df.assign(p=p)
    d = d[d.p > thr]
    if not len(d):
        return d
    d = d.sort_values(["day", "t", "uo", "p"], ascending=[True, True, True, False], kind="stable")
    d = d.drop_duplicates(["day", "t", "uo"], keep="first")
    return walk_frame(d.reset_index(drop=True))


def fam_D(T, c, X):
    out, log = [], {}
    y_all = year_of(c["day"])
    for ei, (st, tg) in enumerate(D_EXITS):
        df = priced(c, st, tg)
        lab = (df.net2.values > 0).astype(int)
        valid = np.isfinite(df.net2.values) & (df.ef.values >= 0)
        for kind in D_MODELS:
            parts = []
            vid = f"D|{kind}|stop{int(st * 100)}|tgt{tname(tg)}"
            log[vid] = {}
            for Y in BLOCKS:
                cut = cut_for(Y)
                tr_m = (c["day"] < cut) & valid
                tdays = np.unique(c["day"][tr_m])
                split = tdays[int(len(tdays) * 0.8)]
                fit_m = tr_m & (c["day"] < split)
                val_m = tr_m & (c["day"] >= split)
                assert (c["day"][fit_m] < cut).all() and (c["day"][val_m] < cut).all()
                mdl = _model(kind).fit(X[fit_m], lab[fit_m])
                pv = mdl.predict_proba(X[val_m])[:, 1]
                best = None
                for q in D_Q:
                    thr = float(np.quantile(pv, q))
                    tv = _pick(df[val_m].reset_index(drop=True), pv, thr)
                    net = float(tv.net2.sum()) if len(tv) else 0.0
                    if len(tv) >= D_MIN_VAL and net > 0 and (best is None or net > best[1]):
                        best = (thr, net, len(tv), q)
                rec = dict(cut=int(cut), split=int(split), fit_rows=int(fit_m.sum()), val_rows=int(val_m.sum()),
                           base_rate=round(float(lab[fit_m].mean()), 4))
                if best is None:
                    rec.update(threshold=None, note="no validation threshold made money with >= 20 trades: no trade")
                    log[vid][str(Y)] = rec
                    continue
                te_m = (y_all == Y)
                pt = mdl.predict_proba(X[te_m])[:, 1]
                tt = _pick(df[te_m].reset_index(drop=True), pt, best[0])
                rec.update(threshold=round(best[0], 5), quantile=best[3], val_net=round(best[1]), val_trades=best[2],
                           test_trades=int(len(tt)), test_net=round(float(tt.net2.sum())) if len(tt) else 0)
                log[vid][str(Y)] = rec
                parts.append(tt)
                print(vid, Y, rec, flush=True)
            v = dict(fam="D", id=vid, stop=st, tgt=tg, cell=(D_MODELS.index(kind), ei), setting=dict(model=kind))
            tr = pd.concat(parts, ignore_index=True) if parts else df.iloc[:0]
            out.append((v, tr))
    return out, log


# ================================================================================================ statistics
def calendar_for(fam) -> list:
    cal = list(cal_all())
    if fam in ("C-port", "C-vote", "D", "E"):
        return [d for d in cal if d >= date(2022, 1, 1).toordinal()]
    return cal


def elig_years(fam):
    return YEARS[1:] if fam in ("C-port", "C-vote", "D", "E") else YEARS


def stats_row(v, tr, mc_n=1000):
    vv = dict(id=v["id"], sid=v["fam"], si=0, stop=v["stop"], tgt=v["tgt"])
    tr = tr if len(tr) else pd.DataFrame(dict(day=[], uo=[], net2=[], net1=[]))
    r = ST.summarise(vv, tr, calendar_for(v["fam"]), mc_n=mc_n)
    r["fam"] = v["fam"]
    ey = elig_years(v["fam"])
    r["years_elig"] = len(ey)
    r["years_profit"] = int(sum(r[f"y_{y}"] > 0 for y in ey))
    r["years_share"] = r["years_profit"] / len(ey)
    r["blocks"] = {str(Y): r[f"y_{Y}"] for Y in BLOCKS}
    r["setting"] = v["setting"]
    return r


def wf_fixed(rows, trades) -> dict:
    """A, B: per sub-family, each block traded by the variant best before its cut (>= 30 trades)."""
    out = {}
    for fam in ("A-raw", "A-bal", "B"):
        ids = [r["id"] for r in rows if r["fam"] == fam]
        res = {}
        for Y in BLOCKS:
            cut = cut_for(Y)
            best, key = None, None
            for vid in ids:
                tr = trades[vid]
                if not len(tr):
                    continue
                m = tr.day.values < cut
                if m.sum() < ST.MIN_TRAIN:
                    continue
                kk = (round(float(tr.net2.values[m].sum()), 2), -int(m.sum()))
                if key is None or kk > key:
                    best, key = vid, kk
            if best is None:
                res[str(Y)] = dict(pick=None, net=None, trades=0)
                continue
            tr = trades[best]
            yy = year_of(tr.day.values) == Y
            res[str(Y)] = dict(pick=best, train_net=key[0], net=round(float(tr.net2.values[yy].sum())),
                               trades=int(yy.sum()))
        res["all_blocks_profit"] = all((res[str(Y)]["net"] or 0) > 0 for Y in BLOCKS)
        out[fam] = res
    return out


def twins(tr: pd.DataFrame, n=ST.N_TWINS, seed=ST.TWIN_SEED) -> dict:
    """Random-entry twins: each real trade replaced by one on the same day and index, a random decision minute in
    09:20 - 14:30, a random side, ATM, the trade's own premium stop / target, the square-off (no index exit), 2x."""
    rng = np.random.default_rng(seed)
    sums = []
    for _ in range(n):
        rows = []
        for d, uo, st, tg in zip(tr.day.values, tr.uo.values, tr.stop.values, tr.tgt.values):
            u = UNDS[int(uo)]
            m = DA.market(u)
            i = m.day_index(int(d))
            for _try in range(6):
                t = int(rng.integers(CB.LO, CB.LAST + 1))
                sd = 1 if rng.random() < 0.5 else -1
                K = ST.strike_for(m.idx[i, 3, t], sd, m.step)
                if not np.isfinite(K):
                    continue
                r = m.row(i, 0 if sd > 0 else 1, K)
                if r < 0 or not np.isfinite(m.P[r, 0, t + 1:t + 4]).any():
                    continue
                rows.append((int(uo), int(d), t, r, float(m.qty[i]), u == "SENSEX", float(st), float(tg)))
                break
        tot = 0.0
        if rows:
            a = pd.DataFrame(rows, columns=["uo", "day", "t", "r", "q", "b", "st", "tg"])
            for (st, tg), g in a.groupby(["st", "tg"], dropna=False):
                c = dict(uo=g.uo.values, day=g.day.values.astype(np.int64), e=g.t.values.astype(np.int64) + 1,
                         sq=np.full(len(g), SM.SQ_ROW, np.int64), xrow=np.full(len(g), -1, np.int64), qty=g.q.values,
                         bse=g.b.values.astype(bool), rows=g.r.values.astype(np.int64), paths=None, P=None)
                res = ST.price_cands(c, st, None if not np.isfinite(tg) else tg, "2x")
                tot += float(np.nansum(res["net"]))
        sums.append(tot)
    real = float(tr.net2.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))), trades=int(len(tr)))


# ================================================================================================ look-ahead on real data
def _slice_world(u, sl, cut, seed):
    """R220's scramble (test_r220._scrambled) on a slice: every index minute and the lake context after (k, r) replaced."""
    import test_r220 as T0
    m = DA.market(u)
    cx = ST.ctx(u)
    idx = np.array(m.idx[sl], float)
    ex = {k: np.array(v[sl], float) for k, v in cx.x.items()}
    av = np.array(cx.atmvol[sl], float) if cx.atmvol is not None else np.full(idx[:, 0].shape, np.nan)
    if cut is not None:
        idx, ex, av = T0._scrambled(idx, ex, av, cut[0], cut[1], seed)
    return I.Ctx(idx, m.days[sl], m.exp[sl], ex, u, av), idx


def _slice_entries(world, members, nd):
    G = np.zeros((len(members), nd, CB.N), np.int8)
    for j, (sid, si) in enumerate(members):
        s = next(x for x in ST.catalog()["strategies"] if x["id"] == sid)
        with np.errstate(all="ignore"):
            e = SG.STRATS[sid](world, ST.settings(s)[si])
        G[j] = CB.event_grid(nd, e["i"], e["t"], e["side"])
    return G


def _combined(G, cats, nd, members_kind="pool", k_vote=2, ok=None):
    """Every family A / B / C-vote rule's entries on the slice, as one sorted list of (rule, day, row, side). ok: the
    tradable days (options, not expiry), as the real run's day_ok; None = every day."""
    out = []
    catnames = sorted(set(cats)) if cats else []
    ok = np.ones(nd, bool) if ok is None else ok
    for w in sorted(set(A_W) | set(B_W) | {C_W}):
        V = np.stack([CB.votes(G[j], w) for j in range(G.shape[0])])
        up, dn = CB.counts(V)
        if members_kind == "pool":
            if w in A_W:
                for k in A_K:
                    for m in A_M:
                        out += [("raw", k, w, m) + x for x in zip(*[a.tolist() for a in CB.raw_entries(up, dn, k, m, ok)])]
                CV = CB.cat_votes(V, cats, catnames)
                for k in AB_K:
                    out += [("bal", k, w) + x for x in zip(*[a.tolist() for a in CB.balanced_entries(CV, k, ok)])]
            if w in B_W:
                for g in B_G:
                    GV = CB.group_votes(V, cats, g)
                    for rule in B_RULE:
                        out += [("B", rule, w, g) + x for x in zip(*[a.tolist() for a in CB.group_entries(GV, rule, ok)])]
        elif w == C_W:
            out += [("cvote", k_vote) + x for x in zip(*[a.tolist() for a in CB.raw_entries(up, dn, k_vote, 0, ok)])]
    return sorted(out, key=str)


def lookahead(members, cats, kind, per=12, span=30, seed=7, k_vote=2, with_features=False, tradable_only=True) -> dict:
    """Scramble guard on real data. tradable_only: rules and features compared on the days the run can trade (options,
    not expiry), as the run's day_ok; False compares every day (the raw check, reported too)."""
    rng = np.random.default_rng(seed)
    checked = changed = fchecked = fchanged = 0
    diffs = []
    for _ in range(per):
        u = UNDS[int(rng.integers(0, 2))]
        m = DA.market(u)
        a = int(rng.integers(1, len(m.days) - span))
        sl = slice(a, a + span)
        k = int(rng.integers(5, span))
        r = int(rng.integers(0, CB.N))
        w0, idx0 = _slice_world(u, sl, None, 0)
        ok = day_ok(u)[sl] if tradable_only else np.ones(span, bool)
        G0 = _slice_entries(w0, members, span)
        base = [x for x in _combined(G0, cats, span, kind, k_vote, ok) if (x[-3], x[-2]) <= (k, r)]
        if with_features:
            F0 = _slice_features(G0, idx0, w0.pC, cats)
        for _t in range(2):
            w1, idx1 = _slice_world(u, sl, (k, r), int(rng.integers(0, 10 ** 9)))
            G1 = _slice_entries(w1, members, span)
            got = [x for x in _combined(G1, cats, span, kind, k_vote, ok) if (x[-3], x[-2]) <= (k, r)]
            checked += 1
            changed += int(got != base)
            if got != base:
                bad = [members[j][0] for j in range(len(members))
                       if [(d, t) for d, t in zip(*np.nonzero(G0[j])) if (d, t) <= (k, r)] !=
                       [(d, t) for d, t in zip(*np.nonzero(G1[j])) if (d, t) <= (k, r)]]
                diffs.append(dict(und=u, first_day=int(m.days[a]), cut_day=int(k), cut_row=int(r),
                                  day_has_options=bool(m.hasopt[a + k]), strategies_changed=bad))
            if with_features:
                F1 = _slice_features(G1, idx1, w1.pC, cats)
                keep = [(d, j) for d in range(span) for j, rr in enumerate(CB.D_ROWS) if (d, rr) <= (k, r) and ok[d]]
                fchecked += 1
                if not all(np.array_equal(F0[s][d, j], F1[s][d, j], equal_nan=True) for d, j in keep for s in range(3)):
                    fchanged += 1
    out = dict(checked=checked, changed=changed, tradable_only=tradable_only, diffs=diffs)
    if with_features:
        out.update(features_checked=fchecked, features_changed=fchanged)
    return out


def _slice_features(G, idx, pC, cats):
    catnames = sorted(set(cats))
    V15 = np.stack([CB.votes(G[j], 15) for j in range(G.shape[0])])
    Vw = {w: CB.counts(np.stack([CB.votes(G[j], w) for j in range(G.shape[0])])) for w in (1, 5, 15)}
    return CB.features(idx, pC, V15, Vw, CB.cat_votes(V15, cats, catnames))


# ================================================================================================ the run
def variant_count() -> int:
    a = len(A_K) * len(A_W) * len(A_M) + len(AB_K) * len(AB_W)
    b = len(B_RULE) * len(B_W) * len(B_G)
    return (a + b) * len(EXITS) + len(C_N) * (1 + len(EXITS)) + len(D_MODELS) * len(D_EXITS) + len(E_N) * len(E_CAP)


def neighbours_grid(rows, fam):
    return {tuple(r["cell"]): r["net2"] for r in rows if r["fam"] == fam}


def rank_key(r):
    return (-r["years_share"], r["q"], -r["net2"])


def cmd_run():
    RES.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    allv = []
    for v, f in fam_A_B():
        allv.append((v, walk_frame(f)))
    print("A/B", len(allv), round(time.time() - t0), flush=True)
    sel = selections()
    allv += fam_C_E(sel)
    print("C/E", len(allv), round(time.time() - t0), flush=True)
    T = d_tables()
    ents = {u: T[u]["ents"] for u in UNDS}
    c = cands("D", ents)
    X = d_rows(T, c)
    dv, dlog = fam_D(T, c, X)
    allv += dv
    print("D", len(allv), round(time.time() - t0), flush=True)
    assert len(allv) == N_TOTAL, len(allv)
    assert len({v["id"] for v, _ in allv}) == N_TOTAL
    rows, trades, V = [], {}, {}
    for v, tr in allv:
        r = stats_row(v, tr)
        r["cell"] = list(v["cell"])
        rows.append(r)
        trades[v["id"]] = tr
        V[v["id"]] = v
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    pd.to_pickle(dict(rows=rows, trades=trades, sel=sel, dlog=dlog), CACHE / "r221_run.pkl")
    finish(rows, trades, V, sel, dlog)


def finish(rows, trades, V, sel, dlog):
    _, RV = r220_records()
    wf = wf_fixed(rows, trades)
    ranked = sorted(rows, key=rank_key)
    for k, r in enumerate(ranked):
        r["rank"] = k + 1
    fams = ("A-raw", "A-bal", "B", "C-port", "C-vote", "D", "E")
    best = {f: next(r for r in ranked if r["fam"] == f) for f in fams}
    tested_ids = [r["id"] for r in ranked[:10]] + [best[f]["id"] for f in fams if best[f]["id"] not in
                                                   [x["id"] for x in ranked[:10]]]
    by_id = {r["id"]: r for r in rows}
    cats = pool_cats()
    look = {}
    look["pool"] = lookahead(pool_members(), cats, "pool", with_features=True)
    look["pool_every_day"] = lookahead(pool_members(), cats, "pool", with_features=True, tradable_only=False)
    print("lookahead pool", look["pool"], look["pool_every_day"], flush=True)
    tests = {}
    for vid in tested_ids:
        r = by_id[vid]
        v = V[vid]
        tr = trades[vid]
        cal = calendar_for(r["fam"])
        mc = RB.mc_days(ST.day_series(tr, cal), start_capital=ST.CAP0, floor=ST.FLOOR) if len(tr) else None
        mc1 = RB.mc_days(ST.day_series(tr, cal, "net1"), start_capital=ST.CAP0, floor=ST.FLOOR) if len(tr) else None
        tw = twins(tr) if len(tr) else dict(p=1.0, n=0)
        grid = neighbours_grid(rows, r["fam"])
        if r["fam"] == "C-vote":
            lk_key = f"cvote{v['setting']['N']}"
            if lk_key not in look:
                mem = tuple(sorted({(RV[x]["sid"], RV[x]["si"]) for Y in BLOCKS for x in sel[Y][f"C{v['setting']['N']}"]}))
                look[lk_key] = lookahead(mem, [], "cvote", k_vote=v["setting"]["k"])
            lk = look[lk_key]
        elif r["fam"] in ("C-port", "E"):
            lk = dict(selection="asserted: every training row is before the cut (r221comb.select_top); test_r221 plants a "
                                "test-block profit and the picks do not change", changed=0,
                      members_r220_scramble="R220: 0 of 596 entry sets changed")
        else:
            lk = look["pool"]
        if r["fam"] in ("A-raw", "A-bal", "B"):
            wf_ok = bool(wf[r["fam"]]["all_blocks_profit"])
        else:
            wf_ok = all(r[f"y_{Y}"] > 0 for Y in BLOCKS)
        lk_clean = lk.get("changed", 0) == 0 and lk.get("features_changed", 0) == 0
        conds = dict(
            every_year_profit_2x=r["years_profit"] == r["years_elig"],
            costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
            walk_forward_every_block=wf_ok,
            ruin_under_10pct=bool(mc is not None and mc["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(r["p"] < 0.05),
            twin_p_lt_005=bool(tw["p"] < 0.05),
            bh_q_lt_010=bool(r["q"] < 0.10),
            neighbours_profit=bool(RB.neighbours_ok(grid, tuple(r["cell"]))),
            lookahead_clean=bool(lk_clean),
        )
        nb = {}
        for x in rows:
            if x["fam"] != r["fam"]:
                continue
            d = [j for j in range(len(r["cell"])) if x["cell"][j] != r["cell"][j]]
            if len(d) == 1 and abs(x["cell"][d[0]] - r["cell"][d[0]]) == 1:
                nb[x["id"]] = x["net2"]
        exits = {str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))} if len(tr) else {}
        tests[vid] = dict(mc=mc, mc_1x=mc1, twins=tw, lookahead=lk, conds=conds, passed=bool(all(conds.values())),
                          neighbours=nb, exits=exits,
                          walk_forward=wf.get(r["fam"]) if r["fam"] in wf else {str(Y): r[f"y_{Y}"] for Y in BLOCKS})
        print("tested", r["rank"], vid, r["years_profit"], r["years_elig"], r["net2"], r["q"], tw["p"],
              None if mc is None else mc["p_hit_floor"], flush=True)
    write_outputs(rows, ranked, best, tests, wf, sel, dlog, look)


def write_outputs(rows, ranked, best, tests, wf, sel, dlog, look):
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if w is None or (isinstance(w, float) and np.isnan(w))
                                             else f"{w[0]}:{w[1]}")
    df["setting"] = df.setting.apply(lambda s: json.dumps(s, separators=(",", ":")))
    cols = ["rank", "id", "fam", "setting", "stop", "tgt", "trades", "win", "net1", "net2"] + [f"y_{y}" for y in YEARS] + \
        [f"n_{y}" for y in YEARS] + ["years_profit", "years_elig", "worst_trade", "worst_month", "max_dd", "ruin", "p",
                                     "q", "net2_NIFTY", "n_NIFTY", "net2_SENSEX", "n_SENSEX"]
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df[cols].sort_values("rank").to_csv(f, index=False)
    fams = list(best)
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        variants=len(rows), by_family={f: int((df.fam == f).sum()) for f in fams},
        profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
        every_year_2x=int((df.years_profit == df.years_elig).sum()),
        every_year_2x_by_family={f: int(((df.years_profit == df.years_elig) & (df.fam == f)).sum()) for f in fams},
        profitable_2x_by_family={f: int(((df.net2 > 0) & (df.fam == f)).sum()) for f in fams},
        q_lt_010=int((df.q < 0.10).sum()), min_q=float(df.q.min()), min_p=float(df.p.min()),
        ruin_lt_010=int((df.ruin < 0.10).sum()), zero_trade_variants=int((df.trades == 0).sum()),
        years_profit_hist={str(k): int(v) for k, v in df.groupby(["years_elig", "years_profit"]).size().items()},
        wf_fixed_all_blocks={f: w["all_blocks_profit"] for f, w in wf.items()},
        any_passed=any(t["passed"] for t in tests.values()),
        lookahead=look,
    )
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    by_id = {r["id"]: r for r in rows}
    top = [dict(**by_id[i], tests=tests[i]) for i in tests]
    (RES / "tested.json").write_text(json.dumps(dict(
        rank_rule="share of eligible years profitable at 2x (desc), BH q (asc), 2x net (desc)",
        top10=[r["id"] for r in ranked[:10]], best_per_family={f: best[f]["id"] for f in fams}, rows=top),
        indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(dict(fixed_families=wf, selections={str(Y): {k: v for k, v in s.items()}
                                                                                           for Y, s in sel.items()},
                                                           d_blocks=dlog), indent=1, default=str))
    print(json.dumps({k: v for k, v in summ.items() if k != "lookahead"}, indent=1, default=str))


def cmd_finish():
    """Re-run the tests and outputs from the saved run (the variants are not re-priced)."""
    d = pd.read_pickle(CACHE / "r221_run.pkl")
    V = {}
    for r in d["rows"]:
        V[r["id"]] = dict(id=r["id"], fam=r["fam"], stop=r["stop"], tgt=r["tgt"], cell=tuple(r["cell"]),
                          setting=r["setting"])
    finish(d["rows"], d["trades"], V, d["sel"], d["dlog"])


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"run": cmd_run, "finish": cmd_finish}.get(a, lambda: sys.exit(__doc__))()
