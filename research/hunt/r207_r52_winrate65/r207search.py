"""R207 search (PREREG.md, Amendments A and B): can R52 "Open outside value" win >= 65% of its trades in each block and
still make money? Rows of 20 Nov 2024 - 13 Nov 2026 only (r207data.load). Test blocks T1 (Apr - Dec 2025), T2 (Jan - Jun
2026), T3 (Jul - 13 Nov 2026); learned parts fitted only on rows before each block (5-trading-day embargo).

    OMP_NUM_THREADS=2 python3 -I research/hunt/r207_r52_winrate65/r207search.py run

Families: A geometry (target x stop x time x strike, breakeven, step locks, partial exits, references), B rules (single,
then the best pairs) on four geometries, C learned "this geometry wins" scores with a threshold chosen on the training rows
(out-of-fold) for >= 65% / 70% wins there, D combinations. Every variant is a registry row; BH over all; the PREREG's
finalist rule; Monte Carlo, sign-flip and random-entry twins; the frontier. Signal source: the index; only the option is
bought. Plain-English notes, 1 Dec 2026.

Amendment C (1 Dec 2026, the code review's seven fixes; the first run is registry_v1.csv, superseded):
1. targets fill only when traded through by a tick, less a market sale's slippage (r207sim);
2. 2-lot rows: each lot's own win rate; the goal reads the lower one per block; the whole position's rate is {block}_win_comb;
3. ranked by net per lot; p = the paired one-sided day test of (row - the R52 baseline at the same lots), BH over all rows;
4. B's rules and pairs, the C model and the geometries carried into B / C / D are chosen per block on that block's training
   rows only (choose_geometries, train_key), then the block is scored; the per-block choices are in the registry's `choices`;
5. every B / C / D row inherits neighbours_ok from its base A cells (all blocks') and must pass it;
6. the learned threshold starts at the OOF 10% quantile; a learned row keeping > 95% of a block's rows is no_filtering and
   cannot be a finalist;
7. a 2-lot buy's entry slippage reads 2 x qty (r207sim).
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
NET_KEYS = ("n2", "n1", "l1", "l2", "lots")


class Book:
    """Every geometry's nets on every row, priced once: n2 / n1 = the trade's net at 2x / 1x (both lots of a partial);
    l1 / l2 = each lot's own net at 2x (Amendment C fix 2; l2 is NaN for a 1-lot trade); lots = 1 or 2 on every row."""

    def __init__(self, df, P):
        self.df = df
        self.P = {m: np.ascontiguousarray(P[m], dtype=np.float64) for m in P}
        self.cache = {}

    def nets(self, g: dict) -> dict:
        key = json.dumps(g, sort_keys=True)
        if key not in self.cache:
            df = self.df
            r2 = S.price(self.P[g["money"]], df.qty.values, df.day.values, df.bse.values, g, 2.0)
            r1 = S.price(self.P[g["money"]], df.qty.values, df.day.values, df.bse.values, g, 1.0)
            ln = r2["lot_nets"]
            self.cache[key] = dict(n2=r2["net"], n1=r1["net"], l1=ln[0],
                                   l2=ln[1] if len(ln) > 1 else np.full(len(df), np.nan),
                                   lots=np.full(len(df), lots_of(g), int))
        return self.cache[key]


def lots_of(g) -> int:
    return 2 if g.get("partial") else 1


def compose(bk: Book, folds, gb: dict) -> dict:
    """The nets of a row whose geometry is chosen per block (Amendment C fix 4): each block's rows priced with that block's
    geometry gb[block]; rows outside the blocks are NaN."""
    n = len(bk.df)
    out = {k: np.full(n, np.nan) for k in NET_KEYS[:4]}
    out["lots"] = np.ones(n, int)
    for b, _, te in folds:
        N = bk.nets(gb[b])
        for k in NET_KEYS:
            out[k][te] = N[k][te]
    return out


def baseline_nets(df, bk: Book) -> dict:
    """R52 as the app runs it (1-ITM) at 1 lot and at 2 lots (S6.net(..., lots=2): the same prices, charges on 2q), at 2x."""
    pr = S.price(bk.P[1], df.qty.values, df.day.values, df.bse.values, S.baseline(1), 2.0)
    dn = S6.dn_of(df.day.values)
    return {1: pr["net"], 2: S6.net(pr["real_e"], pr["real_x"], df.qty.values, dn, df.bse.values, lots=2)}


def lot_win(N, m) -> tuple:
    """(lower per-lot win rate, lot 1's, lot 2's or None) of the rows m. A 1-lot row's lot 1 is the trade."""
    w1 = float((N["l1"][m] > 0).mean())
    two = m & (N["lots"] == 2)
    w2 = float((N["l2"][two] > 0).mean()) if two.any() else None
    return (min(w1, w2) if w2 is not None else w1), w1, w2


def summarize(df, N: dict, take, base: dict) -> dict:
    """Per block and pooled numbers at 2x of the taken rows (in a block, with a fill). Amendment C: {block}_win is the
    LOWER of the lots' own win rates (fix 2; the goal reads it), {block}_win_comb the whole position's; ranking by net per
    lot; p = the paired one-sided day test of (this row - the R52 baseline at the same lots) over the blocks' days (fix 3);
    p_abs = the row's own day test of net > 0 (for information); base_dd = the baseline's drawdown at the same lots."""
    from scipy.stats import t as T
    blk = df.block.values
    n2, lots = N["n2"], N["lots"]
    t = take & np.isfinite(n2) & (blk != "")
    out = {}
    n_ok = 0
    goal = True
    lots_by = {}
    for b in D.BLOCK_NAMES:
        m = t & (blk == b)
        n = int(m.sum())
        lb = sorted(set(lots[(blk == b)].tolist()))
        lots_by[b] = int(max(lb)) if lb else 1
        if n:
            w, w1, w2 = lot_win(N, m)
            wc = float((n2[m] > 0).mean())
        else:
            w = w1 = w2 = wc = None
        s = float(n2[m].sum()) if n else 0.0
        out[f"{b}_trades"], out[f"{b}_win"], out[f"{b}_net"] = n, round(w, 4) if n else None, round(s)
        out[f"{b}_win_l1"] = round(w1, 4) if w1 is not None else None
        out[f"{b}_win_l2"] = round(w2, 4) if w2 is not None else None
        out[f"{b}_win_comb"] = round(wc, 4) if wc is not None else None
        ok = n > 0 and w >= GOAL_WIN - 1e-12 and s > 0
        n_ok += ok
        goal &= ok
    out["lots_by_block"] = json.dumps(lots_by)
    out["lots"] = max(lots_by.values())
    # the baseline at the same lots, block by block (fix 3)
    brow = np.where(lots == 2, base[2], base[1])
    bm = np.isfinite(brow) & (blk != "")
    bdp = RB.day_pnl(brow[bm], df.day.values[bm])
    out["base_dd"] = round(RB.max_drawdown(bdp))
    x = n2[t]
    out["trades"] = int(len(x))
    if len(x) == 0:
        out.update(net=0, net_per_lot=0, pf=None, max_dd=0, avg_win=None, avg_loss=None, payoff=None, be_win=None, win=None,
                   win_comb=None, day_t=0.0, p_abs=1.0, t_vs_base=0.0, p=1.0, days=0, net1x=0, win1x=None, goal=False,
                   n_ok=n_ok, min_win=None, min_net=None)
        return out
    dp = RB.day_pnl(x, df.day.values[t])
    wins, losses = x[x > 0], x[x <= 0]
    aw = float(wins.mean()) if len(wins) else float("nan")
    al = float(-losses.mean()) if len(losses) else float("nan")
    tt = RB.day_t(dp.values)
    nd = len(dp)
    days_u = dp.index.union(bdp.index)
    diff = dp.reindex(days_u, fill_value=0.0) - bdp.reindex(days_u, fill_value=0.0)
    td = RB.day_t(diff.values)
    pw, _, _ = lot_win(N, t)
    out.update(net=round(float(x.sum())), net_per_lot=round(float((x / lots[t]).sum())), win=round(pw, 4),
               win_comb=round(float((x > 0).mean()), 4),
               pf=round(float(wins.sum() / -losses.sum()), 3) if len(losses) and losses.sum() < 0 else None,
               max_dd=round(RB.max_drawdown(dp)), avg_win=round(aw, 1) if np.isfinite(aw) else None,
               avg_loss=round(al, 1) if np.isfinite(al) else None,
               payoff=round(aw / al, 3) if np.isfinite(aw) and np.isfinite(al) and al > 0 else None,
               be_win=round(al / (aw + al), 4) if np.isfinite(aw) and np.isfinite(al) and aw + al > 0 else None,
               day_t=round(tt, 3), p_abs=float(T.sf(tt, nd - 1)) if nd > 1 and dp.std() > 0 else 1.0, days=nd,
               t_vs_base=round(td, 3), p=float(T.sf(td, len(diff) - 1)) if len(diff) > 1 and diff.std() > 0 else 1.0,
               net1x=round(float(np.nansum(N["n1"][t]))), win1x=round(float((N["n1"][t] > 0).mean()), 4), goal=bool(goal),
               n_ok=n_ok)
    ws = [out[f"{b}_win"] for b in D.BLOCK_NAMES]
    out["min_win"] = min(w if w is not None else 0.0 for w in ws)
    out["min_net"] = min(out[f"{b}_net"] for b in D.BLOCK_NAMES)
    return out


def key_k(r) -> tuple:
    """Amendment A's ranking key with Amendment C's net per lot: goal met, blocks meeting both parts, pooled net per lot."""
    return (bool(r["goal"]), int(r["n_ok"]), float(r["net_per_lot"]))


def train_key(N: dict, mask) -> tuple:
    """key_k on a training span (Amendment C fix 4): the span is one block, so (goal met on it, 1 if met else 0, its net per
    lot). The goal on the span = the lower per-lot win rate >= 65% and net > 0."""
    m = mask & np.isfinite(N["n2"])
    if not m.any():
        return (False, 0, -1e18)
    w, _, _ = lot_win(N, m)
    s = float(N["n2"][m].sum())
    g = bool(w >= GOAL_WIN - 1e-12 and s > 0)
    return (g, int(g), float((N["n2"][m] / N["lots"][m]).sum()))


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


Q_FLOOR = 0.10          # Amendment C fix 6: the threshold search starts at the OOF scores' 10% quantile
NO_FILTER = 0.95        # a learned row keeping more than 95% of a block's rows is "no_filtering"


def choose_threshold(oof, y, target) -> float:
    """The smallest x among the OOF scores' 10, 15, ..., 90% quantiles (Amendment C fix 6: never below 10%, so a learned
    row always filters on its training rows) whose rows scoring >= x win >= target and number >= max(30, 10% of the rows);
    inf (take nothing) when none does."""
    oof, y = np.asarray(oof, float), np.asarray(y, float)
    if len(y) == 0:
        return float("inf")
    minn = max(30, int(math.ceil(0.10 * len(y))))
    for x in np.quantile(oof, np.arange(Q_FLOOR, 0.901, 0.05)):
        m = oof >= x
        if m.sum() >= minn and y[m].mean() >= target - 1e-12:
            return float(x)
    return float("inf")


def learned_fold(Xtr, ytr, dtr, Xte, targets=TARGETS, models=MODELS) -> dict:
    """{(model, target): (threshold, test scores, OOF training scores)}: thresholds from out-of-fold training scores,
    scores from models refitted on every training row."""
    oof = oof_scores(Xtr, ytr, dtr)
    fs = fit_models(Xtr, ytr, dtr)
    out = {}
    for m in models:
        s = fs[m](Xte) if len(Xte) else np.zeros(0)
        for tg in targets:
            out[(m, tg)] = (choose_threshold(oof[m], ytr, tg), s, oof[m])
    return out


def learned_take(df, X, net2, base_take, model_specs, folds) -> dict:
    """For each (model, target): the test rows taken (score >= the fold's threshold), the test scores and thresholds, the
    share of the block's eligible rows kept, and the training rows the OOF scores take (train_take[k][block], used only to
    choose on the training span). Training rows: the fold's training rows with a fill and passing base_take; label =
    net2 > 0."""
    fin = np.isfinite(net2)
    take = {k: np.zeros(len(df), bool) for k in model_specs}
    score = {k: np.full(len(df), np.nan) for k in model_specs}
    thr = {k: {} for k in model_specs}
    keep = {k: {} for k in model_specs}
    train_take = {k: {} for k in model_specs}
    models = tuple(sorted({k[0] for k in model_specs}, key=MODELS.index))
    targets = tuple(sorted({k[1] for k in model_specs}))
    for b, tr, te in folds:
        trm = tr & fin & base_take
        tem = te & fin & base_take
        res = learned_fold(X[trm], (net2[trm] > 0).astype(float), df.day.values[trm], X[tem], targets, models)
        for k in model_specs:
            x, s, oof = res[k]
            idx = np.flatnonzero(tem)
            score[k][idx] = s
            take[k][idx] = s >= x
            thr[k][b] = x if np.isfinite(x) else None
            keep[k][b] = round(float((s >= x).mean()), 4) if len(s) else 0.0
            tt = np.zeros(len(df), bool)
            tt[np.flatnonzero(trm)] = oof >= x
            train_take[k][b] = tt
    return dict(take=take, score=score, thr=thr, keep=keep, train_take=train_take)


# ------------------------------------------------------------------------------------------------ a recipe, end to end
def apply_recipe(recipe: dict, train_df, train_P, test_df, test_P) -> dict:
    """A variant's whole rule for one block, fitted on the training rows only (r207data.load() rows; P = {money: paths}),
    applied to the test rows: the rows taken and their nets at 2x / 1x (the trade's lots). A per-block recipe
    ({"per_block": {block: recipe}}) is applied with its latest block's (T3's) choice."""
    if "per_block" in recipe:
        recipe = recipe["per_block"][D.BLOCK_NAMES[-1]]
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
        x, s, _ = res[(md["model"], md["target"])]
        idx = np.flatnonzero(take)
        take[idx] = s >= x
    return dict(take=take, net2x=np.where(take, n2, np.nan), net1x=np.where(take, n1, np.nan))


# ------------------------------------------------------------------------------------------------ the search
SLOTS = ("BASE", "G1", "G2", "G3")
BASE_ID = "A5_BASE_1ITM"


def one_or_per_block(recs: dict) -> dict:
    """A recipe that is the same in every block is written once; otherwise {"per_block": {block: recipe}}."""
    v = [json.dumps(recs[b], sort_keys=True) for b in D.BLOCK_NAMES]
    return recs[D.BLOCK_NAMES[0]] if len(set(v)) == 1 else dict(per_block=recs)


def choose_geometries(VA, bk, folds) -> dict:
    """Amendment C fix 4: per block, the geometries carried into B / C / D = BASE (the app's exit) and the top 3 family-A
    rows by key_k on that block's training rows only. {block: {slot: A row id}}."""
    out = {}
    for b, tr, _ in folds:
        ks = sorted(((train_key(bk.nets(g), tr), vid) for vid, _, _, _, _, g in VA if vid != BASE_ID), reverse=True)
        out[b] = {"BASE": BASE_ID, **{f"G{k + 1}": ks[k][1] for k in range(3)}}
    return out


def choose_rules(Nb: dict, tr, names: list, rmask: dict) -> dict:
    """Amendment C fix 4: on the training rows tr only, the 8 best single rules by train_key, the best of their pairs, and
    the best single. {"best8": [...], "single": [name], "pair": [name, name]}."""
    sk = sorted(((train_key(Nb, tr & rmask[rn]), rn) for rn in names), reverse=True)
    best8 = [rn for _, rn in sk[:8]]
    pk = sorted(((train_key(Nb, tr & rmask[best8[i]] & rmask[best8[j]]), (i, j))
                 for i, j in itertools.combinations(range(len(best8)), 2)), reverse=True)
    return dict(best8=best8, single=[best8[0]], pair=[best8[pk[0][1][0]], best8[pk[0][1][1]]])


def run():
    t0 = time.time()
    df, P = D.load(with_paths=True)
    bk = Book(df, P)
    folds = D.folds(df)
    inblk = df.block.values != ""
    X = R6.design(df)
    rows = []
    every = np.ones(len(df), bool)
    base = baseline_nets(df, bk)

    def add(vid, fam, sub, grid, cell, desc, recipe, N, take, extra=None):
        s = summarize(df, N, take, base)
        r = dict(id=vid, family=fam, sub=sub, grid=grid or "", cell=json.dumps(cell) if cell is not None else "",
                 desc=desc, superseded=False, **s, **(extra or {}), recipe=json.dumps(recipe))
        rows.append(r)
        return r

    # A: fixed geometries, scored on every block (Amendment B)
    VA = family_a()
    geo_of = {}
    for vid, sub, grid, cell, desc, g in VA:
        add(vid, "A", sub, grid, cell, desc, dict(geo=g), bk.nets(g), every)
        geo_of[vid] = g
    print("A", len(rows), round(time.time() - t0), flush=True)
    choice = choose_geometries(VA, bk, folds)
    print("B/C/D geometries per block", json.dumps(choice), flush=True)
    gb_of = {s: {b: geo_of[choice[b][s]] for b in D.BLOCK_NAMES} for s in SLOTS}
    N_of = {s: compose(bk, folds, gb_of[s]) for s in SLOTS}

    def chosen(s, extra_by_block=None):
        return {b: dict(geo=choice[b][s], **((extra_by_block or {}).get(b, {}))) for b in D.BLOCK_NAMES}

    # B: single rules (fixed), then per block the 8 best on the training rows, their pairs by rank, and the training-best
    rules = family_b_rules(df)
    rdef = dict(rules)
    rmask = {rn: rule_mask(df, rule) for rn, rule in rules}
    bsel = {s: {} for s in SLOTS}
    for s in SLOTS:
        gb, N = gb_of[s], N_of[s]
        for rn, rule in rules:
            add(f"B1_{s}_{rn}", "B", "B1", None, None, f"{s} (geometry chosen per block on training rows) + {rn}",
                one_or_per_block({b: dict(geo=gb[b], rules=[rule]) for b in D.BLOCK_NAMES}), N, rmask[rn],
                extra=dict(choices=json.dumps(chosen(s, {b: dict(rules=[rn]) for b in D.BLOCK_NAMES}))))
        for b, tr, _ in folds:
            bsel[s][b] = choose_rules(bk.nets(gb[b]), tr, [rn for rn, _ in rules], rmask)

        def rows_by_block(pick):
            take = np.zeros(len(df), bool)
            recs, ch = {}, {}
            for b, _, te in folds:
                names = pick(b)
                m = np.ones(len(df), bool)
                for rn in names:
                    m &= rmask[rn]
                take |= te & m
                recs[b] = dict(geo=gb[b], rules=[rdef[rn] for rn in names])
                ch[b] = dict(rules=names)
            return take, one_or_per_block(recs), chosen(s, ch)
        for i, j in itertools.combinations(range(8), 2):
            take, rec, ch = rows_by_block(lambda b: [bsel[s][b]["best8"][i], bsel[s][b]["best8"][j]])
            add(f"B2_{s}_r{i + 1}&r{j + 1}", "B", "B2", None, None,
                f"{s} + the training rows' #{i + 1} and #{j + 1} single rules (chosen per block)", rec, N, take,
                extra=dict(choices=json.dumps(ch)))
        for kind, sub in (("single", "B1"), ("pair", "B2")):
            take, rec, ch = rows_by_block(lambda b: bsel[s][b][kind])
            add(f"{sub}_{s}_TOP", "B", sub, None, None, f"{s} + the training rows' best {kind} rule(s) (chosen per block)",
                rec, N, take, extra=dict(choices=json.dumps(ch)))
    print("B", len(rows), round(time.time() - t0), flush=True)

    # C: learned, per block on that block's geometry; the training-best model per block (OOF-taken training rows)
    specs = [(m, tg) for m in MODELS for tg in TARGETS]
    csel = {s: {} for s in SLOTS}
    for s in SLOTS:
        gb, N = gb_of[s], N_of[s]
        take = {k: np.zeros(len(df), bool) for k in specs}
        score = {k: np.full(len(df), np.nan) for k in specs}
        thr = {k: {} for k in specs}
        keep = {k: {} for k in specs}
        for fold in folds:
            b, _, te = fold
            Nb = bk.nets(gb[b])
            L = learned_take(df, X, Nb["n2"], every, specs, [fold])
            for k in specs:
                take[k] |= L["take"][k]
                score[k][te] = L["score"][k][te]
                thr[k][b] = L["thr"][k][b]
                keep[k][b] = L["keep"][k][b]
            csel[s][b] = max(specs, key=lambda k: (train_key(Nb, L["train_take"][k][b]), k))
        y = (N["n2"] > 0).astype(float)
        for k in specs:
            m, tg = k
            te = inblk & np.isfinite(N["n2"]) & np.isfinite(score[k])
            a = R6.boot_auc(y[te], score[k][te], df.day.values[te])
            add(f"C_{s}_{m}_{int(tg * 100)}", "C", "C", None, None,
                f"{s}: {m} 'this geometry wins', threshold for >= {int(tg * 100)}% wins on the training rows",
                one_or_per_block({b: dict(geo=gb[b], model=dict(model=m, target=tg)) for b in D.BLOCK_NAMES}), N, take[k],
                extra=dict(auc=a["auc"], auc_lo=a["lo"], auc_hi=a["hi"], thresholds=json.dumps(thr[k]),
                           keep=json.dumps(keep[k]), no_filtering=bool(max(keep[k].values()) > NO_FILTER),
                           choices=json.dumps(chosen(s, {b: dict(model=f"{m}_{int(tg * 100)}") for b in D.BLOCK_NAMES}))))
        print("C", s, round(time.time() - t0), flush=True)

    # D: per block, the training-best single (or pair) + the training-best C model, its threshold re-chosen on the
    # training rows passing the rule
    ncombo = 0
    for s in SLOTS:
        gb, N = gb_of[s], N_of[s]
        for kind in ("single", "pair"):
            take = np.zeros(len(df), bool)
            thr, keep, recs, ch = {}, {}, {}, {}
            for fold in folds:
                b, _, te = fold
                names = bsel[s][b][kind]
                k = csel[s][b]
                bt = np.ones(len(df), bool)
                for rn in names:
                    bt &= rmask[rn]
                L = learned_take(df, X, bk.nets(gb[b])["n2"], bt, [k], [fold])
                take |= L["take"][k]
                thr[b], keep[b] = L["thr"][k][b], L["keep"][k][b]
                recs[b] = dict(geo=gb[b], rules=[rdef[rn] for rn in names], model=dict(model=k[0], target=k[1]))
                ch[b] = dict(rules=names, model=f"{k[0]}_{int(k[1] * 100)}")
            add(f"D_{s}_{kind}+C", "D", "D", None, None,
                f"{s} + the training rows' best {kind} rule(s) + their best learned model (all chosen per block)",
                one_or_per_block(recs), N, take,
                extra=dict(thresholds=json.dumps(thr), keep=json.dumps(keep),
                           no_filtering=bool(max(keep.values()) > NO_FILTER), choices=json.dumps(chosen(s, ch))))
            ncombo += 1
    print("D", ncombo, round(time.time() - t0), flush=True)
    R = pd.DataFrame(rows)
    finish(df, P, bk, R, folds, choice, t0, ncombo)


def flag_rows(R: pd.DataFrame) -> pd.DataFrame:
    """neighbours_ok (grid rows; inherited by B / C / D from every block's base A cell, fix 5), no_filtering, dd_ok and
    finalist_ok (goal, q <= 0.10, drawdown <= the baseline's at the same lots, neighbours, a learned row that filters)."""
    R = R.copy()
    R["neighbours_ok"] = True
    for gname, sub in R[R.grid != ""].groupby("grid"):
        cells = {tuple(json.loads(c)): bool(gl) for c, gl in zip(sub.cell, sub.goal)}
        for i, r in sub.iterrows():
            R.loc[i, "neighbours_ok"] = RB.neighbours_ok(cells, tuple(json.loads(r.cell)), ok=lambda v: bool(v))
    nb = dict(zip(R.id, R.neighbours_ok))
    if "choices" not in R:
        R["choices"] = ""
    R["choices"] = R["choices"].fillna("")
    R["base_cells"] = ""
    for i, r in R[R.family != "A"].iterrows():
        cells = sorted({c["geo"] for c in json.loads(r.choices).values()})
        R.loc[i, "base_cells"] = json.dumps(cells)
        R.loc[i, "neighbours_ok"] = all(bool(nb[c]) for c in cells)
    if "no_filtering" not in R:
        R["no_filtering"] = False
    R["no_filtering"] = R["no_filtering"].fillna(False).astype(bool)
    R["dd_ok"] = R.max_dd <= R.base_dd
    R["finalist_ok"] = R.goal & (R.q <= Q_MAX) & R.dd_ok & R.neighbours_ok & ~R.no_filtering
    return R


def finish(df, P, bk, R, folds, choice, t0, ncombo):
    R["q"] = RB.bh(R.p.values)
    # neighbours: a grid row passes when every existing cell one step away on each axis also meets the goal; a reference
    # (A5) has no grid and passes; a B / C / D row inherits its base A cells' result (every block's) and must pass it (fix 5)
    R = flag_rows(R)
    fin = R[R.finalist_ok].sort_values(["net_per_lot", "max_dd"], ascending=[False, True]).head(3)
    R["finalist"] = R.id.isin(fin.id)
    first = ["id", "family", "sub", "desc", "lots", "lots_by_block", "superseded", "goal", "n_ok"]
    for b in D.BLOCK_NAMES:
        first += [f"{b}_trades", f"{b}_win", f"{b}_win_l1", f"{b}_win_l2", f"{b}_win_comb", f"{b}_net"]
    first += ["trades", "win", "win_comb", "net", "net_per_lot", "pf", "max_dd", "avg_win", "avg_loss", "payoff", "be_win",
              "day_t", "p_abs", "t_vs_base", "p", "q", "days", "net1x", "win1x", "min_win", "min_net", "auc", "auc_lo",
              "auc_hi", "thresholds", "keep", "no_filtering", "base_dd", "dd_ok", "neighbours_ok", "base_cells",
              "finalist_ok", "finalist", "grid", "cell", "choices", "recipe"]
    for c in first:
        if c not in R:
            R[c] = np.nan
    R = R[first]
    R.to_csv(REGISTRY, index=False, float_format="%.6g")
    reach65 = R[R.min_win.fillna(0) >= GOAL_WIN - 1e-12]
    out = dict(written=time.strftime("%Y-%m-%d %H:%M"), period=f"{D.FROM} - {D.TO}", amendment="C",
               rows=int(len(df)), rows_by_block={k: int(v) for k, v in df.block.value_counts().items()},
               variants=int(len(R)), by_family=R.family.value_counts().to_dict(), by_sub=R["sub"].value_counts().to_dict(),
               combinations=ncombo, geometries_per_block=choice,
               reach_65_each_block=int(len(reach65)), reach_65_and_net_pos_each_block=int(R.goal.sum()),
               goal_1lot=int((R.goal & (R.lots == 1)).sum()), goal_2lot=int((R.goal & (R.lots == 2)).sum()),
               reach_65_pooled=int((R.win.fillna(0) >= GOAL_WIN).sum()),
               reach_65_pooled_losing=int(((R.win.fillna(0) >= GOAL_WIN) & (R.net <= 0)).sum()),
               q_le_010=int((R.q <= Q_MAX).sum()), goal_and_q=int((R.goal & (R.q <= Q_MAX)).sum()),
               goal_q_dd=int((R.goal & (R.q <= Q_MAX) & R.dd_ok).sum()),
               goal_q_dd_nb=int((R.goal & (R.q <= Q_MAX) & R.dd_ok & R.neighbours_ok).sum()),
               no_filtering=int(R.no_filtering.sum()),
               finalist_ok=int(R.finalist_ok.sum()), finalists=list(fin.id),
               baseline=json.loads(R[R.id == BASE_ID].drop(columns=["recipe"]).to_json(orient="records"))[0])
    cols = ["id", "lots", "goal", "T1_trades", "T1_win", "T1_win_comb", "T1_net", "T2_trades", "T2_win", "T2_win_comb",
            "T2_net", "T3_trades", "T3_win", "T3_win_comb", "T3_net", "net", "net_per_lot", "max_dd", "base_dd", "payoff",
            "be_win", "t_vs_base", "p", "q", "dd_ok", "neighbours_ok", "no_filtering"]
    srt = ["net_per_lot", "max_dd"]
    out["top10_goal"] = json.loads(R[R.goal].sort_values(srt, ascending=[False, True]).head(10)[cols].to_json(orient="records"))
    for L in (1, 2):
        out[f"best_goal_{L}lot"] = json.loads(R[R.goal & (R.lots == L)].sort_values(srt, ascending=[False, True]).head(5)[cols]
                                              .to_json(orient="records"))
    out["frontier"] = frontier(R)
    out["by_family_goal"] = R.groupby("family").goal.sum().astype(int).to_dict()
    out["by_family_reach65"] = reach65.groupby("family").size().astype(int).to_dict()
    for L in (1, 2):    # per lot count: the highest lower-per-lot win rate (weakest block) with net > 0 in every block
        s_ = R[(R.lots == L) & (R.min_net > 0) & (R.trades > 0)].sort_values(["min_win", "net_per_lot"], ascending=[False, False])
        out[f"best_min_win_positive_{L}lot"] = (json.loads(s_.head(5)[cols + ["min_win"]].to_json(orient="records"))
                                                if len(s_) else [])
    rob_ids = list(fin.id)
    label = "finalists"
    if not rob_ids:
        why = []
        for L in (1, 2):
            g = out[f"best_goal_{L}lot"] or out[f"best_min_win_positive_{L}lot"]
            if g:
                rob_ids.append(g[0]["id"])
                why.append(f"{L} lot: " + ("the best row meeting the goal (by net per lot)" if out[f"best_goal_{L}lot"] else
                                           "none meets the goal; the highest lower-per-lot win with net > 0 in every block"))
        label = "no finalist, for information only: " + "; ".join(why)
    out["robustness"] = robustness(df, bk, R, rob_ids, label)
    out["finalists_check"] = write_finalists(df, P, R, fin, folds)
    out["secs"] = round(time.time() - t0)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "search.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k] for k in ("variants", "by_family", "reach_65_each_block", "reach_65_and_net_pos_each_block",
                                          "goal_1lot", "goal_2lot", "q_le_010", "goal_and_q", "goal_q_dd", "goal_q_dd_nb",
                                          "finalist_ok", "finalists", "frontier")}, indent=1, default=str))


def frontier(R) -> dict:
    """By net per lot: the best row with each block's (lower per-lot) win rate >= 55 / 60 / 65 / 70 %; and the highest
    minimum block win rate with net > 0 in every block."""
    out = {}
    keys = ("trades", "win", "win_l1", "win_l2", "win_comb", "net")
    for L in (0.55, 0.60, 0.65, 0.70):
        s = R[R.min_win.fillna(0) >= L - 1e-12]
        if len(s):
            r = s.sort_values(["net_per_lot", "max_dd"], ascending=[False, True]).iloc[0]
            out[f"win>={int(L * 100)}"] = dict(id=r.id, rows=int(len(s)), lots=r.lots, net=r.net, net_per_lot=r.net_per_lot,
                                               max_dd=r.max_dd, payoff=r.payoff,
                                               **{f"{b}_{k}": r[f"{b}_{k}"] for b in D.BLOCK_NAMES for k in keys}, q=r.q)
        else:
            out[f"win>={int(L * 100)}"] = None
    s = R[(R.min_net > 0) & (R.trades > 0)]
    if len(s):
        r = s.sort_values(["min_win", "net_per_lot"], ascending=[False, False]).iloc[0]
        out["best_min_win_all_blocks_positive"] = dict(id=r.id, lots=r.lots, min_win=r.min_win, net=r.net,
                                                       net_per_lot=r.net_per_lot, max_dd=r.max_dd, payoff=r.payoff, q=r.q,
                                                       **{f"{b}_{k}": r[f"{b}_{k}"] for b in D.BLOCK_NAMES for k in keys})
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


def block_recipes(rec: dict) -> dict:
    return rec["per_block"] if "per_block" in rec else {b: rec for b in D.BLOCK_NAMES}


def system_take(df, bk, R, vid):
    """A registry row as the search scored it: ({block: recipe}, its nets (compose()'s keys), the rows taken in the blocks).
    Learned parts are re-run fold by fold on each block's own geometry and rules."""
    rec = json.loads(R.loc[R.id == vid, "recipe"].iloc[0])
    recs = block_recipes(rec)
    folds = D.folds(df)
    N = compose(bk, folds, {b: recs[b]["geo"] for b in D.BLOCK_NAMES})
    take = np.zeros(len(df), bool)
    X = None
    for fold in folds:
        b, _, te = fold
        rb = recs[b]
        n2 = bk.nets(rb["geo"])["n2"]
        bt = np.ones(len(df), bool)
        for r in rb.get("rules") or []:
            bt &= rule_mask(df, r)
        t = te & np.isfinite(n2) & bt
        if rb.get("model"):
            md = rb["model"]
            X = R6.design(df) if X is None else X
            k = (md["model"], md["target"])
            t &= learned_take(df, X, n2, bt, [k], [fold])["take"][k]
        take |= t
    return recs, N, take


def robustness(df, bk, R, ids, label) -> dict:
    out = dict(checked=label)
    span = trading_days_in_blocks()
    pool_meta, pool_P = D.load_pool()
    pool_P = np.ascontiguousarray(pool_P, dtype=np.float64)
    pbse = pool_meta.und.isin(list(D.K6.BSE)).values
    blk = df.block.values
    twin_cache = {}
    for vid in [BASE_ID] + [i for i in ids if i != BASE_ID]:
        recs, N, take = system_take(df, bk, R, vid)
        n2 = N["n2"]
        dp = RB.day_pnl(n2[take], df.day.values[take])
        n_year = int(round(len(dp) * 252 / span))
        mc = RB.mc_days(dp.values, start_capital=200000.0, floor=160000.0)
        mc["p_losing_year"] = p_losing_year(dp.values, n_year)
        mc["days_per_year"] = n_year
        # twins: each trade -> a random index x side of the pool on its day at its block's geometry's strike, priced with
        # that geometry's exit at 2x; win = the lower per-lot win rate (as the goal reads it)
        rng = np.random.default_rng(207)
        tw, tww = np.zeros(200), [[] for _ in range(200)]
        real_rows = np.zeros(len(df), bool)
        per_block = []
        for b in D.BLOCK_NAMES:
            g = recs[b]["geo"]
            key = json.dumps(g, sort_keys=True)
            if key not in twin_cache:
                pm = pool_meta.money.values == g["money"]
                sub, sP = pool_meta[pm].reset_index(drop=True), pool_P[pm]
                pr = S.price(sP, sub.qty.values, sub.day.values, pbse[pm], g, 2.0)
                ln = pr["lot_nets"]
                by = {}
                for j, d in enumerate(sub.day):
                    if np.isfinite(pr["net"][j]):
                        by.setdefault(d, []).append((pr["net"][j], ln[0][j], ln[1][j] if len(ln) > 1 else np.nan))
                twin_cache[key] = {d: np.array(v) for d, v in by.items()}
            by = twin_cache[key]
            tb = take & (blk == b)
            have = np.array([d in by for d in df.day.values[tb]])
            idx = np.flatnonzero(tb)[have]
            real_rows[idx] = True
            per_block.append((by, df.day.values[idx], lots_of(g)))
        for k in range(200):
            tot = 0.0
            l1s, l2s = [], []
            for by, days_, L in per_block:
                pk = np.array([by[d][rng.integers(0, len(by[d]))] for d in days_]).reshape(-1, 3)
                tot += float(pk[:, 0].sum())
                l1s.append(pk[:, 1])
                if L == 2:
                    l2s.append(pk[:, 2])
            tw[k] = tot
            a = np.concatenate(l1s) if l1s else np.zeros(0)
            w = float((a > 0).mean()) if len(a) else 0.0
            if l2s:
                w = min(w, float((np.concatenate(l2s) > 0).mean()))
            tww[k] = w
        real = float(n2[real_rows].sum())
        realw, _, _ = lot_win(N, real_rows) if real_rows.any() else (0.0, 0, 0)
        out[vid] = dict(trades=int(take.sum()), lots=sorted({lots_of(recs[b]["geo"]) for b in D.BLOCK_NAMES}), mc=mc,
                        sign_flip_p=RB.sign_flip_p(dp.values),
                        twins=dict(n=200, trades_matched=int(real_rows.sum()), real_net_2x=round(real),
                                   twin_mean=round(float(np.mean(tw))), twin_p95=round(float(np.percentile(tw, 95))),
                                   p_net=RB.twin_p(real, tw), real_win_lower_lot=round(realw, 4),
                                   twin_win_mean=round(float(np.mean(tww)), 4), p_win=RB.twin_p(realw, tww)))
    return out


# ------------------------------------------------------------------------------------------------ finalists.json
def write_finalists(df, P, R, fin, folds) -> list:
    """Each finalist's exact recipe (per block where its choices differ); apply_recipe with T3's recipe (trained on the
    rows before its embargo cut) must reproduce the search's T3 rows exactly before it is written."""
    out, checks = [], []
    name, tr, te = folds[-1]
    bk = Book(df, P)
    for _, r in fin.iterrows():
        rec = json.loads(r.recipe)
        got = apply_recipe(rec, df[tr].reset_index(drop=True), {m: P[m][tr] for m in P},
                           df[te].reset_index(drop=True), {m: P[m][te] for m in P})
        _, N, take = system_take(df, bk, R, r.id)
        want = np.where(take, N["n2"], np.nan)[te]
        same = bool(np.array_equal(np.isfinite(got["net2x"]), np.isfinite(want))
                    and np.allclose(got["net2x"], want, equal_nan=True, rtol=0, atol=1e-9))
        checks.append(dict(id=r.id, reproduces_T3=same, T3_net_2x=round(float(np.nansum(got["net2x"]))),
                           T3_trades=int(np.isfinite(got["net2x"]).sum())))
        if not same:
            continue
        out.append(dict(id=r.id, desc=r.desc, recipe=rec, choices=json.loads(r.choices) if r.choices else None,
                        lots=int(r.lots),
                        entry_point="research/hunt/r207_r52_winrate65/r207search.py:apply_recipe(recipe, train_df, train_P, test_df, test_P)",
                        how=("train_df / train_P: r207data.load(with_paths=True) rows (eligible, from 20 Nov 2024) dated before "
                             "the 5th-last trading day before the first new day; test_df / test_P: the new days' rows built "
                             "the same way (R206's dataset columns, bse, paths by strike {0: ATM, 1: 1-ITM, 2: 2-ITM}). "
                             "Fixed rules carry their thresholds; a model is refitted on the training rows by the recipe. "
                             "A per-block recipe is applied with its latest (T3) choice; a forward shadow re-chooses on "
                             "every row before the new day by the same rule (Amendment C fix 4)."),
                        walk_forward={k: r[k] for k in ("T1_trades", "T1_win", "T1_win_l1", "T1_win_l2", "T1_net",
                                                        "T2_trades", "T2_win", "T2_win_l1", "T2_win_l2", "T2_net",
                                                        "T3_trades", "T3_win", "T3_win_l1", "T3_win_l2", "T3_net", "net",
                                                        "net_per_lot", "max_dd", "q")}))
    FINALISTS.write_text(json.dumps(dict(
        finalists=out, checks=checks, amendment="C",
        note=("none met the PREREG's finalist rule with Amendment C (goal on the lower per-lot win in T1, T2, T3; paired q "
              "<= 0.10; drawdown <= baseline at the same lots; neighbours, inherited by B / C / D; learned rows must filter)"
              if not len(fin) else "at most 3, by pooled net per lot (ties: smaller drawdown)"),
        holdout=("none left: the blocks T1-T3 are the test; 2026 was read once before by R206's holdout; the remaining "
                 "evidence is a forward shadow on new days")), indent=1, default=str))
    return checks


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
