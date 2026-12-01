"""R207 search (PREREG.md, Amendments A and B): can R52 "Open outside value" win >= 65% of its trades in each block and
still make money? Rows of 20 Nov 2024 - 13 Nov 2026 only (r207data.load). Test blocks T1 (Apr - Dec 2025), T2 (Jan - Jun
2026), T3 (Jul - 13 Nov 2026); learned parts fitted only on rows before each block (5-trading-day embargo).

    OMP_NUM_THREADS=2 python3 -I research/hunt/r207_r52_winrate65/r207search.py run

Families: A geometry (target x stop x time x strike, breakeven, step locks, partial exits, references), B rules (single,
then the best pairs) on four geometries, C learned "this geometry wins" scores with a threshold chosen on the training rows
(out-of-fold) for >= 65% / 70% wins there, D combinations. Every variant is a registry row; BH over all; the PREREG's
finalist rule; Monte Carlo, sign-flip and random-entry twins; the frontier. Signal source: the index; only the option is
bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r207data as D  # noqa: E402
import r207sim as S  # noqa: E402
import r206sim as S6  # noqa: E402  (path set by r207data)
import r206search as R6  # noqa: E402
from research.validation import robust as RB  # noqa: E402

GOAL_WIN = 0.65
Q_MAX = 0.10
REGISTRY = HERE / "registry.csv"
FINALISTS = HERE / "finalists.json"
RESULTS = HERE / "results"
MLP_SEEDS = (0, 1, 2)
MODELS = ("logit", "hgb", "resmlp", "rank")
TARGETS = (0.65, 0.70)
INNER = 4

# ------------------------------------------------------------------------------------------------ family A grids
A_T = (300, 500, 750, 1000, 1500, 2000, 3000, 0)          # 0 = no target
A_S = (0.15, 0.20, 0.30, 0.40, 0.50, 0.60, -1.0)          # -1 = no premium stop
A_M = (5, 10, 15, 30, 60, 120)
A2_T = (500, 1000, 1500, 2000, 3000)
A_S3 = (0.30, 0.50, -1.0)
A_M3 = (30, 60, 120)
A2_ARM = (250, 500, 1000)
A3_LOCK = ((500, 250), (1000, 500), (1500, 500))
A3_T = (1000, 1500, 2000, 3000, 0)
A4_T = (300, 500, 750, 1000, 1500)
A4_TR = ((0.10, 0.10), (0.20, 0.15))


def _s(x):
    return "none" if x < 0 else f"{int(round(x * 100))}"


def _t(x):
    return "none" if not x else str(int(x))


def family_a() -> list:
    """(id, sub, grid, cell, desc, geo)."""
    V = []
    for m in D.MONEY:
        mn = D.MONEY_NAME[m]
        for (i, T), (j, s), (k, tm) in itertools.product(enumerate(A_T), enumerate(A_S), enumerate(A_M)):
            g = S.geo(money=m, tgt_rs=float(T), stop_f=s, tmax=tm)
            V.append((f"A1_{mn}_T{_t(T)}_S{_s(s)}_M{tm}", "A1", f"A1_{mn}", (i, j, k),
                      f"{mn}: target {_t(T)} / stop {_s(s)}% / time {tm} min", g))
        for (i, T), (j, s), (k, tm), (a, arm) in itertools.product(enumerate(A2_T), enumerate(A_S3), enumerate(A_M3),
                                                                   enumerate(A2_ARM)):
            if arm >= T:
                continue
            g = S.geo(money=m, tgt_rs=float(T), stop_f=s, tmax=tm, be_rs=float(arm))
            V.append((f"A2_{mn}_T{T}_S{_s(s)}_M{tm}_BE{arm}", "A2", f"A2_{mn}", (i, j, k, a),
                      f"{mn}: target {T} / stop {_s(s)}% / time {tm} min / breakeven once +{arm}", g))
        for (li, (arm, st)), (i, T), (j, s), (k, tm) in itertools.product(enumerate(A3_LOCK), enumerate(A3_T),
                                                                          enumerate(A_S3), enumerate(A_M3)):
            if T and arm >= T:
                continue
            g = S.geo(money=m, tgt_rs=float(T), stop_f=s, tmax=tm, rs_arm=float(arm), rs_step=float(st))
            V.append((f"A3_{mn}_L{arm}_{st}_T{_t(T)}_S{_s(s)}_M{tm}", "A3", f"A3_{mn}", (li, i, j, k),
                      f"{mn}: step lock +{arm - st} at +{arm} (steps {st}) / target {_t(T)} / stop {_s(s)}% / time {tm} min", g))
        for (ti, (ta, tg)), (i, T), (j, s), (k, tm) in itertools.product(enumerate(A4_TR), enumerate(A4_T), enumerate(A_S3),
                                                                         enumerate(A_M3)):
            g = S.geo(money=m, tgt_rs=float(T), stop_f=s, tmax=tm, partial=dict(tr_arm=ta, tr_gap=tg))
            V.append((f"A4_{mn}_T{T}_TR{int(ta * 100)}_{int(tg * 100)}_S{_s(s)}_M{tm}", "A4", f"A4_{mn}", (ti, i, j, k),
                      f"{mn}, 2 lots: lot 1 target {T}, lot 2 trail {int(tg * 100)}% once +{int(ta * 100)}% / stop {_s(s)}% / "
                      f"time {tm} min", g))
        V.append((f"A5_BASE_{mn}", "A5", "", None, f"the app's exit (R52 baseline) at {mn}", S.baseline(m)))
    return V


# ------------------------------------------------------------------------------------------------ pricing and stats
class Book:
    def __init__(self, df, P):
        self.df = df
        self.P = {m: np.ascontiguousarray(P[m], dtype=np.float64) for m in P}
        self.cache = {}

    def nets(self, g: dict):
        key = json.dumps(g, sort_keys=True)
        if key not in self.cache:
            df = self.df
            out = []
            for tk in (2.0, 1.0):
                out.append(S.price(self.P[g["money"]], df.qty.values, df.day.values, df.bse.values, g, tk)["net"])
            self.cache[key] = tuple(out)
        return self.cache[key]


def lots_of(g) -> int:
    return 2 if g.get("partial") else 1


def summarize(df, net2, net1, take) -> dict:
    """Per block and pooled numbers at 2x of the taken rows (in a block, with a fill)."""
    from scipy.stats import t as T
    blk = df.block.values
    t = take & np.isfinite(net2) & (blk != "")
    out = {}
    n_ok = 0
    goal = True
    for b in D.BLOCK_NAMES:
        m = t & (blk == b)
        n = int(m.sum())
        w = float((net2[m] > 0).mean()) if n else float("nan")
        s = float(net2[m].sum()) if n else 0.0
        out[f"{b}_trades"], out[f"{b}_win"], out[f"{b}_net"] = n, round(w, 4) if n else None, round(s)
        ok = n > 0 and w >= GOAL_WIN - 1e-12 and s > 0
        n_ok += ok
        goal &= ok
    x = net2[t]
    out["trades"] = int(len(x))
    if len(x) == 0:
        out.update(net=0, pf=None, max_dd=0, avg_win=None, avg_loss=None, payoff=None, be_win=None, win=None, day_t=0.0,
                   p=1.0, days=0, net1x=0, win1x=None, goal=False, n_ok=n_ok, min_win=None, min_net=None)
        return out
    dp = RB.day_pnl(x, df.day.values[t])
    wins, losses = x[x > 0], x[x <= 0]
    aw = float(wins.mean()) if len(wins) else float("nan")
    al = float(-losses.mean()) if len(losses) else float("nan")
    tt = RB.day_t(dp.values)
    nd = len(dp)
    out.update(net=round(float(x.sum())), win=round(float((x > 0).mean()), 4),
               pf=round(float(wins.sum() / -losses.sum()), 3) if len(losses) and losses.sum() < 0 else None,
               max_dd=round(RB.max_drawdown(dp)), avg_win=round(aw, 1) if np.isfinite(aw) else None,
               avg_loss=round(al, 1) if np.isfinite(al) else None,
               payoff=round(aw / al, 3) if np.isfinite(aw) and np.isfinite(al) and al > 0 else None,
               be_win=round(al / (aw + al), 4) if np.isfinite(aw) and np.isfinite(al) and aw + al > 0 else None,
               day_t=round(tt, 3), p=float(T.sf(tt, nd - 1)) if nd > 1 and dp.std() > 0 else 1.0, days=nd,
               net1x=round(float(np.nansum(net1[t]))), win1x=round(float((net1[t] > 0).mean()), 4), goal=bool(goal),
               n_ok=n_ok)
    ws = [out[f"{b}_win"] for b in D.BLOCK_NAMES]
    out["min_win"] = min(w if w is not None else 0.0 for w in ws)
    out["min_net"] = min(out[f"{b}_net"] for b in D.BLOCK_NAMES)
    return out


def key_k(r) -> tuple:
    """Amendment A's ranking key: goal met, blocks meeting both parts, pooled net."""
    return (bool(r["goal"]), int(r["n_ok"]), float(r["net"]))


# ------------------------------------------------------------------------------------------------ family B rules
def rule_mask(df, rule) -> np.ndarray:
    """[feature, op, value]; a missing numeric feature passes (R206's convention)."""
    f, op, v = rule
    x = df[f].values
    if f == "f_index":
        return (x == v) if op == "==" else (x != v)
    x = x.astype(float)
    miss = ~np.isfinite(x)
    if op == "between":
        ok = (x >= v[0] - 1e-12) & (x <= v[1] + 1e-12)
    else:
        ok = {">=": x >= v - 1e-12, "<=": x <= v + 1e-12, ">": x > v, "<": x < v, "==": np.abs(x - v) < 1e-9,
              "!=": np.abs(x - v) >= 1e-9}[op]
    return ok | miss


def family_b_rules(df) -> list:
    """(name, rule). Quantiles from T1's training rows only (features only)."""
    span = D.thresholds_span(df)

    def q(f, p):
        x = df[f].values[span].astype(float)
        return round(float(np.nanquantile(x, p)), 6)
    R = []
    for f, tag in (("f_gap_atr", "GAP"), ("f_va_width", "VAW")):
        q33, q67 = q(f, 1 / 3), q(f, 2 / 3)
        R += [(f"{tag}>=q33", [f, ">=", q33]), (f"{tag}>=q67", [f, ">=", q67]), (f"{tag}<=q33", [f, "<=", q33]),
              (f"{tag}<=q67", [f, "<=", q67])]
    v33, v67 = q("f_vix", 1 / 3), q("f_vix", 2 / 3)
    R += [("VIX<=q33", ["f_vix", "<=", v33]), ("VIXmid", ["f_vix", "between", [v33, v67]]), ("VIX>=q67", ["f_vix", ">=", v67]),
          ("VIX<=14", ["f_vix", "<=", 14.0]), ("VIX<=16", ["f_vix", "<=", 16.0]), ("VIX>=13", ["f_vix", ">=", 13.0]),
          ("VIX>=15", ["f_vix", ">=", 15.0])]
    R += [("BR>=2", ["f_breadth", ">=", 2.0]), ("BR>=3", ["f_breadth", ">=", 3.0]), ("BROPP0", ["f_breadth_opp", "==", 0.0]),
          ("F5RET>=0", ["f_f5_ret", ">=", 0.0]), ("F5BODY>0", ["f_f5_body", ">", 0.0]),
          ("F5BEY>=q50", ["f_f5_beyond_atr", ">=", q("f_f5_beyond_atr", 0.5)]), ("WICK<0.35", ["f_f5_wick", "<", 0.35])]
    for k, wd in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri")):
        R += [(f"WD=={wd}", ["f_weekday", "==", float(k)]), (f"WD!={wd}", ["f_weekday", "!=", float(k)])]
    R += [("DTE<=1", ["f_dte", "<=", 1.0]), ("DTE<=2", ["f_dte", "<=", 2.0]), ("DTE>=3", ["f_dte", ">=", 3.0]),
          ("WEEKLY", ["f_monthly", "==", 0.0])]
    for u in D.K6.UNDS:
        R += [(f"IDX=={u}", ["f_index", "==", u]), (f"IDX!={u}", ["f_index", "!=", u])]
    return R


# ------------------------------------------------------------------------------------------------ family C learned
def _const(v):
    return lambda X: np.full(len(X), v)


def fit_models(Xtr, ytr, days_tr) -> dict:
    """{model: scorer} fitted on the training rows only: logistic, HGB, ResMLP (3 seeds) and their rank ensemble."""
    if len(set(ytr.tolist())) < 2 or len(ytr) < 20:
        c = float(np.mean(ytr)) if len(ytr) else 0.0
        return {m: _const(c) for m in MODELS}
    R6.MLP_SEEDS = MLP_SEEDS
    out = {m: R6.fit_score(m, Xtr, ytr, days_tr) for m in ("logit", "hgb", "resmlp")}
    refs = {m: np.sort(out[m](Xtr)) for m in ("logit", "hgb", "resmlp")}

    def rank(X):
        return np.mean([np.searchsorted(refs[m], out[m](X), side="right") / len(refs[m]) for m in refs], axis=0)
    out["rank"] = rank
    return out


def oof_scores(Xtr, ytr, days_tr) -> dict:
    """Out-of-fold scores of the training rows: 4 time-ordered blocks of training days, each scored by models fitted on
    the other three."""
    ud = np.array(sorted(set(days_tr)))
    parts = np.array_split(ud, INNER)
    out = {m: np.full(len(ytr), np.nan) for m in MODELS}
    for p in parts:
        k = np.isin(days_tr, p)
        fs = fit_models(Xtr[~k], ytr[~k], days_tr[~k])
        for m in MODELS:
            out[m][k] = fs[m](Xtr[k])
    return out


def choose_threshold(oof, y, target) -> float:
    """The smallest x among the OOF scores' 0, 5, ..., 90% quantiles whose rows scoring >= x win >= target and number >=
    max(30, 10% of the rows); inf (take nothing) when none does."""
    oof, y = np.asarray(oof, float), np.asarray(y, float)
    if len(y) == 0:
        return float("inf")
    minn = max(30, int(math.ceil(0.10 * len(y))))
    for x in np.quantile(oof, np.arange(0.0, 0.901, 0.05)):
        m = oof >= x
        if m.sum() >= minn and y[m].mean() >= target - 1e-12:
            return float(x)
    return float("inf")


def learned_fold(Xtr, ytr, dtr, Xte, targets=TARGETS, models=MODELS) -> dict:
    """{(model, target): (threshold, test scores)}: thresholds from out-of-fold training scores, scores from models
    refitted on every training row."""
    oof = oof_scores(Xtr, ytr, dtr)
    fs = fit_models(Xtr, ytr, dtr)
    out = {}
    for m in models:
        s = fs[m](Xte) if len(Xte) else np.zeros(0)
        for tg in targets:
            out[(m, tg)] = (choose_threshold(oof[m], ytr, tg), s)
    return out


def learned_take(df, X, net2, base_take, model_specs, folds) -> dict:
    """For each (model, target): the test rows taken (score >= the fold's threshold), the test scores and thresholds.
    Training rows: the fold's training rows with a fill and passing base_take; label = net2 > 0."""
    fin = np.isfinite(net2)
    take = {k: np.zeros(len(df), bool) for k in model_specs}
    score = {k: np.full(len(df), np.nan) for k in model_specs}
    thr = {k: {} for k in model_specs}
    models = tuple(sorted({k[0] for k in model_specs}, key=MODELS.index))
    targets = tuple(sorted({k[1] for k in model_specs}))
    for b, tr, te in folds:
        trm = tr & fin & base_take
        tem = te & fin & base_take
        res = learned_fold(X[trm], (net2[trm] > 0).astype(float), df.day.values[trm], X[tem], targets, models)
        for k in model_specs:
            x, s = res[k]
            idx = np.flatnonzero(tem)
            score[k][idx] = s
            take[k][idx] = s >= x
            thr[k][b] = x if np.isfinite(x) else None
    return dict(take=take, score=score, thr=thr)


# ------------------------------------------------------------------------------------------------ a recipe, end to end
def apply_recipe(recipe: dict, train_df, train_P, test_df, test_P) -> dict:
    """A variant's whole rule, fitted on the training rows only (r207data.load() rows; P = {money: paths}), applied to the
    test rows: the rows taken and their nets at 2x / 1x (the trade's lots)."""
    g = recipe["geo"]
    m = g["money"]
    tP = np.ascontiguousarray(test_P[m], dtype=np.float64)
    n2 = S.price(tP, test_df.qty.values, test_df.day.values, test_df.bse.values, g, 2.0)["net"]
    n1 = S.price(tP, test_df.qty.values, test_df.day.values, test_df.bse.values, g, 1.0)["net"]
    take = np.isfinite(n2)
    for r in recipe.get("rules") or []:
        take &= rule_mask(test_df, r)
    if recipe.get("model"):
        md = recipe["model"]
        trP = np.ascontiguousarray(train_P[m], dtype=np.float64)
        tr2 = S.price(trP, train_df.qty.values, train_df.day.values, train_df.bse.values, g, 2.0)["net"]
        trm = np.isfinite(tr2)
        for r in recipe.get("rules") or []:
            trm &= rule_mask(train_df, r)
        Xtr, Xte = R6.design(train_df), R6.design(test_df)
        res = learned_fold(Xtr[trm], (tr2[trm] > 0).astype(float), train_df.day.values[trm], Xte[take],
                           (md["target"],), (md["model"],))
        x, s = res[(md["model"], md["target"])]
        idx = np.flatnonzero(take)
        take[idx] = s >= x
    return dict(take=take, net2x=np.where(take, n2, np.nan), net1x=np.where(take, n1, np.nan))


# ------------------------------------------------------------------------------------------------ the search
def run():
    t0 = time.time()
    df, P = D.load(with_paths=True)
    bk = Book(df, P)
    folds = D.folds(df)
    inblk = df.block.values != ""
    X = R6.design(df)
    rows = []
    every = np.ones(len(df), bool)

    def add(vid, fam, sub, grid, cell, desc, recipe, n2, n1, take, extra=None):
        s = summarize(df, n2, n1, take)
        r = dict(id=vid, family=fam, sub=sub, grid=grid or "", cell=json.dumps(cell) if cell is not None else "",
                 desc=desc, lots=lots_of(recipe["geo"]), superseded=False, **s, **(extra or {}),
                 recipe=json.dumps(recipe))
        rows.append(r)
        return r

    # A
    VA = family_a()
    for vid, sub, grid, cell, desc, g in VA:
        n2, n1 = bk.nets(g)
        add(vid, "A", sub, grid, cell, desc, dict(geo=g), n2, n1, every)
    print("A", len(rows), round(time.time() - t0), flush=True)
    RA = pd.DataFrame(rows)
    base_g = S.baseline(1)
    pick = [r for r in sorted(rows, key=key_k, reverse=True) if r["id"] != "A5_BASE_1ITM"][:3]
    geos = [("BASE", base_g)] + [(r["id"], json.loads(r["recipe"])["geo"]) for r in pick]
    print("B/C geometries", [g[0] for g in geos], flush=True)
    # B
    rules = family_b_rules(df)
    brows = {}
    for gname, g in geos:
        n2, n1 = bk.nets(g)
        single = []
        for rn, rule in rules:
            r = add(f"B1_{gname}_{rn}", "B", "B1", None, None, f"{gname} + {rn}", dict(geo=g, rules=[rule]), n2, n1,
                    rule_mask(df, rule))
            single.append((r, rn, rule))
        best8 = sorted(single, key=lambda z: key_k(z[0]), reverse=True)[:8]
        pairs = []
        for (ra, na, ua), (rb, nb, ub) in itertools.combinations(best8, 2):
            r = add(f"B2_{gname}_{na}&{nb}", "B", "B2", None, None, f"{gname} + {na} & {nb}", dict(geo=g, rules=[ua, ub]),
                    n2, n1, rule_mask(df, ua) & rule_mask(df, ub))
            pairs.append((r, [ua, ub], f"{na}&{nb}"))
        brows[gname] = dict(single=max(single, key=lambda z: key_k(z[0])), pair=max(pairs, key=lambda z: key_k(z[0])))
    print("B", len(rows), round(time.time() - t0), flush=True)
    # C
    specs = [(m, tg) for m in MODELS for tg in TARGETS]
    crows = {}
    for gname, g in geos:
        n2, n1 = bk.nets(g)
        L = learned_take(df, X, n2, every, specs, folds)
        y = (n2 > 0).astype(float)
        cand = []
        for (m, tg) in specs:
            te = inblk & np.isfinite(n2) & np.isfinite(L["score"][(m, tg)])
            a = R6.boot_auc(y[te], L["score"][(m, tg)][te], df.day.values[te])
            r = add(f"C_{gname}_{m}_{int(tg * 100)}", "C", "C", None, None,
                    f"{gname}: {m} 'this geometry wins', threshold for >= {int(tg * 100)}% wins on the training rows",
                    dict(geo=g, model=dict(model=m, target=tg)), n2, n1, L["take"][(m, tg)],
                    extra=dict(auc=a["auc"], auc_lo=a["lo"], auc_hi=a["hi"], thresholds=json.dumps(L["thr"][(m, tg)])))
            cand.append((r, m, tg))
        crows[gname] = max(cand, key=lambda z: key_k(z[0]))
        print("C", gname, round(time.time() - t0), flush=True)
    # D
    ncombo = 0
    for gname, g in geos:
        n2, n1 = bk.nets(g)
        _, m, tg = crows[gname]
        for kind in ("single", "pair"):
            z = brows[gname][kind]
            rl = [z[2]] if kind == "single" else z[1]
            nm = z[1] if kind == "single" else z[2]
            bt = np.ones(len(df), bool)
            for r_ in rl:
                bt &= rule_mask(df, r_)
            L = learned_take(df, X, n2, bt, [(m, tg)], folds)
            add(f"D_{gname}_{nm}+{m}_{int(tg * 100)}", "D", "D", None, None,
                f"{gname} + {nm} + {m} (>= {int(tg * 100)}% on the training rows passing the rule)",
                dict(geo=g, rules=rl, model=dict(model=m, target=tg)), n2, n1, L["take"][(m, tg)],
                extra=dict(thresholds=json.dumps(L["thr"][(m, tg)])))
            ncombo += 1
    print("D", ncombo, round(time.time() - t0), flush=True)
    R = pd.DataFrame(rows)
    finish(df, P, bk, R, folds, geos, t0, ncombo)


def finish(df, P, bk, R, folds, geos, t0, ncombo):
    R["q"] = RB.bh(R.p.values)
    # neighbours (grid rows: every existing cell one step away on each axis also meets the goal)
    R["neighbours_ok"] = True
    for gname, sub in R[R.grid != ""].groupby("grid"):
        cells = {tuple(json.loads(c)): bool(gl) for c, gl in zip(sub.cell, sub.goal)}
        for i, r in sub.iterrows():
            R.loc[i, "neighbours_ok"] = RB.neighbours_ok(cells, tuple(json.loads(r.cell)), ok=lambda v: bool(v))
    # baseline drawdown at 1 and 2 lots
    base = R[R.id == "A5_BASE_1ITM"].iloc[0]
    pr = S.price(bk.P[1], df.qty.values, df.day.values, df.bse.values, S.baseline(1), 2.0)
    b2l2 = S6.net(pr["real_e"], pr["real_x"], df.qty.values, S6.dn_of(df.day.values), df.bse.values, 2.0)
    base2 = summarize(df, b2l2, b2l2, np.ones(len(df), bool))
    R["base_dd"] = np.where(R.lots == 2, base2["max_dd"], base.max_dd)
    R["dd_ok"] = R.max_dd <= R.base_dd
    R["finalist_ok"] = R.goal & (R.q <= Q_MAX) & R.dd_ok & R.neighbours_ok
    fin = R[R.finalist_ok].sort_values(["net", "max_dd"], ascending=[False, True]).head(3)
    R["finalist"] = R.id.isin(fin.id)
    first = ["id", "family", "sub", "desc", "lots", "superseded", "goal", "n_ok"]
    for b in D.BLOCK_NAMES:
        first += [f"{b}_trades", f"{b}_win", f"{b}_net"]
    first += ["trades", "win", "net", "pf", "max_dd", "avg_win", "avg_loss", "payoff", "be_win", "day_t", "p", "q", "days",
              "net1x", "win1x", "min_win", "min_net", "auc", "auc_lo", "auc_hi", "thresholds", "base_dd", "dd_ok",
              "neighbours_ok", "finalist_ok", "finalist", "grid", "cell", "recipe"]
    for c in first:
        if c not in R:
            R[c] = np.nan
    R = R[first]
    R.to_csv(REGISTRY, index=False, float_format="%.6g")
    # counts
    reach65 = R[R.min_win.fillna(0) >= GOAL_WIN - 1e-12]
    out = dict(written=time.strftime("%Y-%m-%d %H:%M"), period=f"{D.FROM} - {D.TO}",
               rows=int(len(df)), rows_by_block={k: int(v) for k, v in df.block.value_counts().items()},
               variants=int(len(R)), by_family=R.family.value_counts().to_dict(), by_sub=R["sub"].value_counts().to_dict(),
               combinations=ncombo, geometries_for_b_c=[g[0] for g in geos],
               reach_65_each_block=int(len(reach65)), reach_65_and_net_pos_each_block=int(R.goal.sum()),
               reach_65_pooled=int((R.win.fillna(0) >= GOAL_WIN).sum()),
               reach_65_pooled_losing=int(((R.win.fillna(0) >= GOAL_WIN) & (R.net <= 0)).sum()),
               q_le_010=int((R.q <= Q_MAX).sum()), goal_and_q=int((R.goal & (R.q <= Q_MAX)).sum()),
               finalist_ok=int(R.finalist_ok.sum()), finalists=list(fin.id),
               baseline=json.loads(R[R.id == "A5_BASE_1ITM"].drop(columns=["recipe"]).to_json(orient="records"))[0],
               baseline_2lots=base2)
    cols = ["id", "goal", "T1_trades", "T1_win", "T1_net", "T2_trades", "T2_win", "T2_net", "T3_trades", "T3_win", "T3_net",
            "net", "max_dd", "payoff", "be_win", "day_t", "q", "dd_ok", "neighbours_ok"]
    out["top10_goal"] = json.loads(R[R.goal].sort_values(["net", "max_dd"], ascending=[False, True]).head(10)[cols]
                                   .to_json(orient="records"))
    out["frontier"] = frontier(R)
    out["by_family_goal"] = R.groupby("family").goal.sum().astype(int).to_dict()
    out["by_family_reach65"] = reach65.groupby("family").size().astype(int).to_dict()
    # robustness
    rob_ids = list(fin.id)
    label = "finalists"
    if not rob_ids:
        best = out["frontier"].get("best_min_win_all_blocks_positive")
        rob_ids = [best["id"]] if best else []
        label = "no finalist: the frontier's highest-win row with net > 0 in every block, for information only"
    out["robustness"] = robustness(df, bk, R, rob_ids, label)
    out["finalists_check"] = write_finalists(df, P, R, fin, folds)
    out["secs"] = round(time.time() - t0)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "search.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k] for k in ("variants", "by_family", "reach_65_each_block", "reach_65_and_net_pos_each_block",
                                          "q_le_010", "finalist_ok", "finalists", "frontier")}, indent=1, default=str))


def frontier(R) -> dict:
    out = {}
    for L in (0.55, 0.60, 0.65, 0.70):
        s = R[R.min_win.fillna(0) >= L - 1e-12]
        if len(s):
            r = s.sort_values(["net", "max_dd"], ascending=[False, True]).iloc[0]
            out[f"win>={int(L * 100)}"] = dict(id=r.id, rows=int(len(s)), net=r.net, max_dd=r.max_dd, payoff=r.payoff,
                                               **{f"{b}_{k}": r[f"{b}_{k}"] for b in D.BLOCK_NAMES for k in ("trades", "win", "net")},
                                               q=r.q)
        else:
            out[f"win>={int(L * 100)}"] = None
    s = R[(R.min_net > 0) & (R.trades > 0)]
    if len(s):
        r = s.sort_values(["min_win", "net"], ascending=[False, False]).iloc[0]
        out["best_min_win_all_blocks_positive"] = dict(id=r.id, min_win=r.min_win, net=r.net, max_dd=r.max_dd,
                                                       payoff=r.payoff, q=r.q,
                                                       **{f"{b}_{k}": r[f"{b}_{k}"] for b in D.BLOCK_NAMES
                                                          for k in ("trades", "win", "net")})
    else:
        out["best_min_win_all_blocks_positive"] = None
    return out


# ------------------------------------------------------------------------------------------------ robustness
def trading_days_in_blocks() -> int:
    import r206data as D6
    _, days = D6.index_days("NIFTY")
    from datetime import date
    return sum(1 for d in days if D.BLOCKS[0][1] <= date.fromordinal(d) <= D.BLOCKS[-1][2])


def p_losing_year(day_series, n_year: int, n: int = 10000, seed: int = 7) -> float:
    """Share of draws of n_year days (with replacement) whose sum is <= 0."""
    x = np.asarray(day_series, float)
    if not len(x):
        return 1.0
    rng = np.random.default_rng(seed)
    s = x[rng.integers(0, len(x), size=(n, n_year))].sum(axis=1)
    return round(float((s <= 0).mean()), 4)


def system_take(df, bk, R, vid):
    """A registry row's taken rows and 2x nets as the search scored them (learned rows re-run fold by fold)."""
    rec = json.loads(R.loc[R.id == vid, "recipe"].iloc[0])
    g = rec["geo"]
    n2, _ = bk.nets(g)
    take = np.isfinite(n2) & (df.block.values != "")
    for r in rec.get("rules") or []:
        take &= rule_mask(df, r)
    if rec.get("model"):
        md = rec["model"]
        bt = np.ones(len(df), bool)
        for r in rec.get("rules") or []:
            bt &= rule_mask(df, r)
        L = learned_take(df, R6.design(df), n2, bt, [(md["model"], md["target"])], D.folds(df))
        take &= L["take"][(md["model"], md["target"])]
    return g, n2, take


def robustness(df, bk, R, ids, label) -> dict:
    out = dict(checked=label)
    span = trading_days_in_blocks()
    pool_meta, pool_P = D.load_pool()
    pool_P = np.ascontiguousarray(pool_P, dtype=np.float64)
    pbse = pool_meta.und.isin(list(D.K6.BSE)).values
    for vid in ["A5_BASE_1ITM"] + [i for i in ids if i != "A5_BASE_1ITM"]:
        g, n2, take = system_take(df, bk, R, vid)
        dp = RB.day_pnl(n2[take], df.day.values[take])
        n_year = int(round(len(dp) * 252 / span))
        mc = RB.mc_days(dp.values, start_capital=200000.0, floor=160000.0)
        mc["p_losing_year"] = p_losing_year(dp.values, n_year)
        mc["days_per_year"] = n_year
        # twins: each trade -> a random index x side of the pool on its day at the geometry's strike, priced with its exit
        pm = pool_meta.money.values == g["money"]
        sub, sP = pool_meta[pm].reset_index(drop=True), pool_P[pm]
        tn = S.price(sP, sub.qty.values, sub.day.values, pbse[pm], g, 2.0)["net"]
        by = {}
        for j, d in enumerate(sub.day):
            if np.isfinite(tn[j]):
                by.setdefault(d, []).append(tn[j])
        by = {d: np.array(v) for d, v in by.items()}
        tdays = df.day.values[take]
        have = np.array([d in by for d in tdays])
        rng = np.random.default_rng(207)
        tw, tww = [], []
        for _ in range(200):
            picks = np.array([by[d][rng.integers(0, len(by[d]))] for d in tdays[have]])
            tw.append(float(picks.sum()))
            tww.append(float((picks > 0).mean()))
        real = float(n2[take][have].sum())
        realw = float((n2[take][have] > 0).mean())
        out[vid] = dict(trades=int(take.sum()), mc=mc, sign_flip_p=RB.sign_flip_p(dp.values),
                        twins=dict(n=200, trades_matched=int(have.sum()), real_net_2x=round(real),
                                   twin_mean=round(float(np.mean(tw))), twin_p95=round(float(np.percentile(tw, 95))),
                                   p_net=RB.twin_p(real, tw), real_win=round(realw, 4),
                                   twin_win_mean=round(float(np.mean(tww)), 4), p_win=RB.twin_p(realw, tww)))
    return out


# ------------------------------------------------------------------------------------------------ finalists.json
def write_finalists(df, P, R, fin, folds) -> list:
    """Each finalist's exact recipe; apply_recipe on T3 (trained on the rows before its embargo cut) must reproduce the
    search's T3 rows exactly before it is written."""
    out, checks = [], []
    name, tr, te = folds[-1]
    bk = Book(df, P)
    for _, r in fin.iterrows():
        rec = json.loads(r.recipe)
        got = apply_recipe(rec, df[tr].reset_index(drop=True), {m: P[m][tr] for m in P},
                           df[te].reset_index(drop=True), {m: P[m][te] for m in P})
        g, n2, take = system_take(df, bk, R, r.id)
        want = np.where(take, n2, np.nan)[te]
        same = bool(np.array_equal(np.isfinite(got["net2x"]), np.isfinite(want))
                    and np.allclose(got["net2x"], want, equal_nan=True, rtol=0, atol=1e-9))
        checks.append(dict(id=r.id, reproduces_T3=same, T3_net_2x=round(float(np.nansum(got["net2x"]))),
                           T3_trades=int(np.isfinite(got["net2x"]).sum())))
        if not same:
            continue
        out.append(dict(id=r.id, desc=r.desc, recipe=rec, lots=int(r.lots),
                        entry_point="research/hunt/r207_r52_winrate65/r207search.py:apply_recipe(recipe, train_df, train_P, test_df, test_P)",
                        how=("train_df / train_P: r207data.load(with_paths=True) rows (eligible, from 20 Nov 2024) dated before "
                             "the 5th-last trading day before the first new day; test_df / test_P: the new days' rows built "
                             "the same way (R206's dataset columns, bse, paths by strike {0: ATM, 1: 1-ITM, 2: 2-ITM}). "
                             "Fixed rules carry their thresholds; a model is refitted on the training rows by the recipe."),
                        walk_forward={k: r[k] for k in ("T1_trades", "T1_win", "T1_net", "T2_trades", "T2_win", "T2_net",
                                                        "T3_trades", "T3_win", "T3_net", "net", "max_dd", "q")}))
    FINALISTS.write_text(json.dumps(dict(
        finalists=out, checks=checks,
        note=("none met the PREREG's finalist rule (goal in T1, T2, T3; q <= 0.10; drawdown <= baseline; neighbours)"
              if not len(fin) else "at most 3, by pooled net (ties: smaller drawdown)"),
        holdout=("none left: the blocks T1-T3 are the test; 2026 was read once before by R206's holdout; the remaining "
                 "evidence is a forward shadow on new days")), indent=1, default=str))
    return checks


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
