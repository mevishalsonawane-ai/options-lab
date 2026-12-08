"""R206 Part 2: the walk-forward search (PREREG.md and Amendment A). 2026 is never read: every row comes through
r206cfg.load(), which drops 2026 and later.

    python3 -I research/hunt/r206_r52_enhance/r206search.py run        # registry.csv, results/search.json, finalists.json

Families, in order: 1 exits, 2 rule gates, 3 learned scores (size / skip), 4 combinations of the best of 1-3. Each variant
is one registry row against the baseline (the app's exit, 1 lot; 2 lots for sizing rows) on the test years 2023 / 2024 /
2025 at 2x. BH over every row, the PREREG's finalist rule, then Monte Carlo, the sign-flip test and random-entry twins.

A finalist's recipe is `apply_recipe(recipe, train_df, train_P, test_df, test_P)`: it fits on the training rows only and
returns the test rows' nets, so a separate step can train on every row up to 31 Dec 2025 and score 2026 with nothing left
to choose. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r206cfg as K  # noqa: E402
import r206sim as S  # noqa: E402
from r206data import NUMERIC  # noqa: E402
from research.validation import robust as RB  # noqa: E402

N_JOBS = 2
Q_MAX = 0.10


# ------------------------------------------------------------------------------------------------ data
def eligible(df: pd.DataFrame) -> np.ndarray:
    """Baseline-eligible rows: not on the index's own expiry day (the fill is in the dataset already)."""
    return ~df.expiry_day.values.astype(bool)


def wf_data():
    df, P = K.load(with_paths=True)
    e = eligible(df)
    df, P = df[e].reset_index(drop=True), P[e]
    df["bse"] = df.und.isin(list(K.BSE)).values
    df["year"] = [d.year for d in df.day]
    return df, P


# ------------------------------------------------------------------------------------------------ pricing
class Pricer:
    """Exit prices of every row under an exit spec, cached by spec. Nets at any lot count from the fills."""

    def __init__(self, df, P):
        self.df, self.P, self.cache = df, P, {}
        self.dn = S.dn_of(df.day)

    def fills(self, spec: dict, tk: float, sq: int = K.SQ_ROW):
        key = (json.dumps(spec, sort_keys=True, default=str), tk, sq)
        if key not in self.cache:
            r = S.price(self.P, self.df.qty.values, self.df.day.values, self.df.bse.values, spec, tk, sq=sq)
            self.cache[key] = (r["real_e"], r["real_x"], r["why"])
        return self.cache[key]

    def net(self, spec: dict, tk: float, lots=1.0, sq: int = K.SQ_ROW) -> np.ndarray:
        e, x, _ = self.fills(spec, tk, sq)
        return S.net(e, x, self.df.qty.values, self.dn, self.df.bse.values, lots)


# ------------------------------------------------------------------------------------------------ one row's numbers
def _st(net, days) -> dict:
    return RB.stats(net, days)


def day_diff(sys_net, sys_take, base_net, base_take, days) -> pd.Series:
    a = RB.day_pnl(sys_net[sys_take], days[sys_take])
    b = RB.day_pnl(base_net[base_take], days[base_take])
    idx = a.index.union(b.index)
    return a.reindex(idx, fill_value=0.0) - b.reindex(idx, fill_value=0.0)


def compare(df, sys2, sys1, take, base2, base1, test: np.ndarray) -> dict:
    """Variant vs baseline on the test rows: per-year differences at 2x, pooled stats of both at 2x (and net at 1x), the
    day test."""
    from scipy.stats import t as T
    days = df.day.values
    st = take & test
    bt = test & np.isfinite(base2)
    st = st & np.isfinite(sys2)
    out = {}
    for y in K.TEST_YEARS:
        my = df.year.values == y
        out[f"d{y}"] = round(float(np.nansum(sys2[st & my]) - np.nansum(base2[bt & my])))
        out[f"sys{y}"] = round(float(np.nansum(sys2[st & my])))
        out[f"base{y}"] = round(float(np.nansum(base2[bt & my])))
    s, b = _st(sys2[st], days[st]), _st(base2[bt], days[bt])
    for k in ("trades", "net", "pf", "max_dd", "win"):
        out[f"sys_{k}"], out[f"base_{k}"] = s[k], b[k]
    out["sys_net1x"] = round(float(np.nansum(sys1[st])))
    out["base_net1x"] = round(float(np.nansum(base1[bt])))
    dd = day_diff(sys2, st, base2, bt, days)
    n = len(dd)
    tt = RB.day_t(dd.values)
    out["diff"] = round(float(dd.sum()))
    out["days"] = n
    out["day_t"] = round(tt, 3)
    out["p"] = float(T.sf(tt, n - 1)) if n > 1 and dd.std() > 0 else 1.0
    out["all_years"] = all(out[f"d{y}"] > 0 for y in K.TEST_YEARS)
    out["win_ok"] = (s["win"] is not None and b["win"] is not None and s["win"] >= b["win"] - 1e-12)
    out["dd_ok"] = s["max_dd"] <= b["max_dd"]
    return out


# ------------------------------------------------------------------------------------------------ family 1: exits
def exit_variants() -> list:
    """(id, grid, cell, spec or reference, description). Amendment A's grids, the baseline cell left out."""
    V = []
    T5 = (500.0, 1000.0, 1500.0, 2000.0, 3000.0)
    for i, t in enumerate(T5):
        V.append((f"E_T{int(t)}", "E_T", (i,), dict(spec=S.exit_spec(tgt_rs=t)), f"rupee target +Rs {int(t)} a lot (R106)"))
    for i, t in enumerate(T5):
        V.append((f"E_RS{int(t)}", "E_RS", (i,), dict(spec=S.exit_spec(stop_rs=t)), f"rupee stop -Rs {int(t)} a lot in place of -30%"))
    for i, t in enumerate((500.0, 1000.0, 1500.0, 2000.0)):
        V.append((f"E_RTS{int(t)}", "E_RTS", (i,), dict(spec=S.exit_spec(tgt_rs=t, stop_rs=t)), f"1:1 rupee target and stop Rs {int(t)}"))
    for i, f in enumerate((0.10, 0.15, 0.20, 0.25, 0.35, 0.40, 0.50, -1.0)):
        V.append((f"E_PS{'none' if f < 0 else int(f * 100)}", "E_PS", (i,), dict(spec=S.exit_spec(stop_f=f)),
                  "no premium stop" if f < 0 else f"-{int(f * 100)}% stop"))
    for i, a in enumerate((0.10, 0.20, 0.30)):
        for j, g in enumerate((0.10, 0.15, 0.20)):
            V.append((f"E_TR{int(a * 100)}_{int(g * 100)}", "E_TR", (i, j), dict(spec=S.exit_spec(tr_arm=a, tr_gap=g)),
                      f"trail {int(g * 100)}% under the best once +{int(a * 100)}%"))
    for i, (a, s) in enumerate(((500.0, 250.0), (1000.0, 500.0), (1500.0, 500.0), (2000.0, 1000.0))):
        V.append((f"E_SL{int(a)}_{int(s)}", "E_SL", (i,), dict(spec=S.exit_spec(rs_arm=a, rs_step=s)),
                  f"rupee step lock +{int(a - s)} at +{int(a)}, then +{int(s)} steps"))
    for lad, why in (("NONE", "no lock ladder"), ("SOLO", "Solo's +10% once +40% (no R64 / L25)"), ("L306100", "R64 30-60-100 without L25")):
        V.append((f"E_LAD_{lad}", "E_LAD", None, dict(spec=S.exit_spec(steps=lad)), why))
    for i, m in enumerate((15, 30, 45, 90, 120, 180, 0)):
        V.append((f"E_TM{m or 'none'}", "E_TM", (i,), dict(spec=S.exit_spec(tmax=m)),
                  "no time stop (to 15:10)" if m == 0 else f"time stop {m} minutes"))
    V.append(("E_NPoff", "E_NPoff", None, dict(spec=S.exit_spec(np_m=0)), "no 09:25 no-progress exit"))
    for i, m in enumerate((3, 5, 10)):
        for j, g in enumerate((0.03, 0.05, 0.08)):
            if (m, g) == (5, 0.05):
                continue
            V.append((f"E_NP{m}_{int(g * 100)}", "E_NP", (i, j), dict(spec=S.exit_spec(np_m=m, np_g=g)),
                      f"no-progress: out after {m} minutes unless up {int(g * 100)}%"))
    V.append(("E_X1", "E_REF", None, dict(ref="x1"), "R29 X1 (-30%, Rs 500 lock after +Rs 1,000, 60 minutes)"))
    V.append(("E_X4", "E_REF", None, dict(ref="x4"), "R29 X4 (-40%, 30 minutes)"))
    for i, h in enumerate((15, 30, 60)):
        V.append((f"E_H{h}", "E_H", (i,), dict(spec=S.exit_spec(stop_f=-1.0, steps="NONE", np_m=0, tmax=h)),
                  f"fixed hold {h} minutes, no stop"))
    V.append(("E_H1515", "E_H", (3,), dict(spec=S.exit_spec(stop_f=-1.0, steps="NONE", np_m=0, tmax=0), sq=K.ROW_1515),
              "fixed hold to 15:15, no stop"))
    return V


def exit_nets(pr: Pricer, df, how: dict, lots=1.0):
    """(2x nets, 1x nets) of every row under an exit (a spec, or an R29 reference column)."""
    if "ref" in how:
        r = how["ref"]
        n2, n1 = df[f"ref_{r}_2x"].values.astype(float), df[f"ref_{r}_1x"].values.astype(float)
        return n2 * lots, n1 * lots     # (references are 1-lot only; never sized)
    sq = how.get("sq", K.SQ_ROW)
    return pr.net(how["spec"], 2.0, lots, sq), pr.net(how["spec"], 1.0, lots, sq)


# ------------------------------------------------------------------------------------------------ family 2: gates
def gate_variants() -> list:
    """(id, grid, cell, (feature, op, threshold), description). A missing feature passes."""
    G = []
    for i, v in enumerate((0.05, 0.1, 0.2, 0.3, 0.5)):
        G.append((f"G_GAP{v}", "G_GAP", (i,), ("f_gap_atr", ">=", v), f"gap beyond the value area >= {v} ATR"))
    for i, v in enumerate((0.5, 1.0, 1.5)):
        G.append((f"G_GAPMAX{v}", "G_GAPMAX", (i,), ("f_gap_atr", "<=", v), f"gap beyond the value area <= {v} ATR"))
    for i, v in enumerate((11.0, 13.0, 15.0)):
        G.append((f"G_VIXMIN{int(v)}", "G_VIXMIN", (i,), ("f_vix", ">=", v), f"VIX >= {int(v)}"))
    for i, v in enumerate((14.0, 16.0, 18.0, 20.0, 25.0)):
        G.append((f"G_VIXMAX{int(v)}", "G_VIXMAX", (i,), ("f_vix", "<=", v), f"VIX <= {int(v)}"))
    for i, v in enumerate((2.0, 3.0, 4.0)):
        G.append((f"G_BR{int(v)}", "G_BR", (i,), ("f_breadth", ">=", v), f">= {int(v)} indices signal the same way"))
    G.append(("G_BROPP0", "G_BROPP", None, ("f_breadth_opp", "<=", 0.0), "no index signals the other way"))
    for i, v in enumerate((0.0, 0.0005, 0.001, 0.002)):
        G.append((f"G_F5RET{v}", "G_F5RET", (i,), ("f_f5_ret", ">=", v), f"first 5 minutes move >= {v * 100:.2f}% the trade's way"))
    G.append(("G_F5BODY", "G_F5BODY", None, ("f_f5_body", ">", 0.0), "first 5-minute bar's body the trade's way"))
    for i, v in enumerate((0.05, 0.1, 0.2)):
        G.append((f"G_F5BEY{v}", "G_F5BEY", (i,), ("f_f5_beyond_atr", ">=", v), f"09:20 close beyond the value area >= {v} ATR"))
    for i, v in enumerate((0.35, 0.5)):
        G.append((f"G_WICK{v}", "G_WICK", (i,), ("f_f5_wick", "<", v), f"first bar's opposing wick < {int(v * 100)}%"))
    G.append(("G_PREVTR", "G_PREVTR", None, ("f_prev_trend", ">", 0.0), "previous session closed the trade's way"))
    return G


def gate_mask(df, rule) -> np.ndarray:
    f, op, v = rule
    x = df[f].values.astype(float)
    ok = {">=": x >= v - 1e-12, "<=": x <= v + 1e-12, ">": x > v, "<": x < v}[op]
    return ok | ~np.isfinite(x)


# ------------------------------------------------------------------------------------------------ family 3: learned scores
MODELS = ("logit", "hgb", "resmlp", "rank")
LABELS = ("app", "r30", "bar")
USES = ("size", "skip")
MLP_SEEDS = (0, 1, 2, 3, 4)
MLP_H = 16
MLP_L2 = 1e-2


def design(df) -> np.ndarray:
    X = df[list(NUMERIC)].values.astype(float)
    oh = np.stack([(df.und.values == u).astype(float) for u in K.UNDS], axis=1)
    side = np.where(df.side.values == "C", 1.0, -1.0)[:, None]
    return np.concatenate([X, oh, side], axis=1)


def label(df, name: str) -> np.ndarray:
    if name == "app":
        return (df.ref_app_2x.values > 0).astype(float)
    if name == "r30":
        return (df.ret30.values > 0).astype(float)
    if name == "bar":
        return df.y_bar.values.astype(float)
    raise KeyError(name)


def _fit_logit(Xtr, ytr):
    import r197nn as NN
    from sklearn.linear_model import LogisticRegression
    sc = NN.Scaler().fit(Xtr)
    m = LogisticRegression(C=0.1, max_iter=5000).fit(sc.transform(Xtr), ytr)
    return lambda X: m.predict_proba(sc.transform(X))[:, 1]


def _fit_hgb(Xtr, ytr):
    from sklearn.ensemble import HistGradientBoostingClassifier
    m = HistGradientBoostingClassifier(max_depth=3, max_iter=100, learning_rate=0.05, l2_regularization=1.0,
                                       min_samples_leaf=40, random_state=0).fit(Xtr, ytr)
    return lambda X: m.predict_proba(X)[:, 1]


def _fit_mlp(Xtr, ytr, days_tr):
    import r197nn as NN
    NN.H = MLP_H
    ud = np.array(sorted(set(days_tr)))
    cut = ud[int(len(ud) * 0.8)]
    va = np.array([d >= cut for d in days_tr])
    sc = NN.Scaler().fit(Xtr[~va])
    A, Av = sc.transform(Xtr[~va]), sc.transform(Xtr[va])
    ms = [NN.ResMLP(A.shape[1], seed=s, l2=MLP_L2).fit(A, ytr[~va], Av, ytr[va], epochs=300, batch=64, patience=30)
          for s in MLP_SEEDS]
    ens = NN.Ensemble(ms)
    return lambda X: ens.predict(sc.transform(X))


def fit_score(model: str, Xtr, ytr, days_tr):
    """A scorer fitted on the training rows only: X -> score (higher = better)."""
    if model == "logit":
        return _fit_logit(Xtr, ytr)
    if model == "hgb":
        return _fit_hgb(Xtr, ytr)
    if model == "resmlp":
        return _fit_mlp(Xtr, ytr, days_tr)
    if model == "rank":
        fs = [fit_score(m, Xtr, ytr, days_tr) for m in ("logit", "hgb", "resmlp")]
        refs = [np.sort(f(Xtr)) for f in fs]

        def rank(X):
            return np.mean([np.searchsorted(r, f(X), side="right") / len(r) for f, r in zip(fs, refs)], axis=0)
        return rank
    raise KeyError(model)


def fold_scores(df, model: str, lab: str, cache: dict) -> tuple:
    """Out-of-sample scores of every test-year row and its fold's cut (the 1/3 quantile of the training scores)."""
    key = (model, lab)
    if key in cache:
        return cache[key]
    X, y = design(df), label(df, lab)
    score = np.full(len(df), np.nan)
    cut = np.full(len(df), np.nan)
    for yr, tr, te in RB.walk_forward_folds(df.day, K.TEST_YEARS, K.EMBARGO):
        f = fit_score(model, X[tr], y[tr], df.day.values[tr])
        s_tr = f(X[tr])
        score[te] = f(X[te])
        cut[te] = float(np.quantile(s_tr, 1.0 / 3.0))
    cache[key] = (score, cut)
    return cache[key]


def apply_recipe(recipe: dict, train_df, train_P, test_df, test_P) -> dict:
    """A finalist's whole rule, fitted on the training rows only, applied to the test rows (both baseline-eligible,
    with 'bse'). Returns the test rows' lots (0 = skipped) and nets at 1x and 2x."""
    lots = np.ones(len(test_df))
    if recipe.get("gate"):
        lots[~gate_mask(test_df, tuple(recipe["gate"]))] = 0.0
    if recipe.get("score"):
        sc = recipe["score"]
        f = fit_score(sc["model"], design(train_df), label(train_df, sc["label"]), train_df.day.values)
        cut = float(np.quantile(f(design(train_df)), 1.0 / 3.0))
        s = f(design(test_df))
        weak = s < cut
        if sc["use"] == "size":
            lots = np.where(lots > 0, np.where(weak, 1.0, 2.0), 0.0)
        else:
            lots[weak] = 0.0
    how = recipe["exit"]
    pr = Pricer(test_df, test_P)
    take = lots > 0
    l = np.where(take, lots, 1.0)
    n2, n1 = exit_nets(pr, test_df, how, l)
    return dict(lots=lots, net2x=np.where(take, n2, np.nan), net1x=np.where(take, n1, np.nan))


# ------------------------------------------------------------------------------------------------ the search
def run():
    t0 = time.time()
    df, P = wf_data()
    pr = Pricer(df, P)
    test = df.year.isin(K.TEST_YEARS).values
    base = dict(spec=S.exit_spec())
    b2, b1 = exit_nets(pr, df, base)
    b2l2, b1l2 = exit_nets(pr, df, base, 2.0)
    rows = []

    def add(vid, fam, grid, cell, desc, recipe, sys2, sys1, take, sized=False, extra=None):
        c = compare(df, sys2, sys1, take, b2l2 if sized else b2, b1l2 if sized else b1, test)
        r = dict(id=vid, family=fam, grid=grid or "", cell=json.dumps(cell) if cell is not None else "", desc=desc,
                 base_lots=2 if sized else 1, **c, **(extra or {}), recipe=json.dumps(recipe))
        rows.append(r)
        return r

    everyone = np.ones(len(df), bool)
    # 1. exits
    for vid, grid, cell, how, desc in exit_variants():
        n2, n1 = exit_nets(pr, df, how)
        add(vid, "1_exit", grid, cell, desc, dict(exit=how), n2, n1, everyone)
    print("exits", len(rows), round(time.time() - t0), flush=True)
    # 2. gates
    for vid, grid, cell, rule, desc in gate_variants():
        add(vid, "2_gate", grid, cell, desc, dict(exit=base, gate=list(rule)), b2, b1, gate_mask(df, rule))
    print("gates", len(rows), round(time.time() - t0), flush=True)
    # 3. learned scores
    cache = {}
    for model in MODELS:
        for lab in LABELS:
            score, cut = fold_scores(df, model, lab, cache)
            y = label(df, lab)
            a = boot_auc(y[test], score[test], df.day.values[test])
            weak = score < cut
            for use in USES:
                vid = f"S_{model}_{lab}_{use}"
                rec = dict(exit=base, score=dict(model=model, label=lab, use=use))
                if use == "size":
                    lots = np.where(weak, 1.0, 2.0)
                    n2, n1 = exit_nets(pr, df, base, lots)
                    add(vid, "3_score", None, None, f"{model} on {lab}: the weakest third 1 lot, the rest 2", rec, n2, n1,
                        everyone, sized=True, extra=dict(auc=a["auc"], auc_lo=a["lo"], auc_hi=a["hi"],
                                                         weak_share=round(float(weak[test].mean()), 3)))
                else:
                    add(vid, "3_score", None, None, f"{model} on {lab}: the weakest third skipped", rec, b2, b1, ~weak,
                        extra=dict(auc=a["auc"], auc_lo=a["lo"], auc_hi=a["hi"], weak_share=round(float(weak[test].mean()), 3)))
            print("score", model, lab, a, round(time.time() - t0), flush=True)
    # 4. combinations of the best of 1-3
    R = pd.DataFrame(rows)
    best, log = {}, {}
    for fam in ("1_exit", "2_gate", "3_score"):
        q = R[(R.family == fam) & (R["diff"] > 0) & R.win_ok]
        if len(q):
            best[fam] = q.sort_values("day_t", ascending=False).iloc[0]
            log[fam] = best[fam]["id"]
        else:
            log[fam] = None
    combos = []
    fams = [f for f in ("1_exit", "2_gate", "3_score") if f in best]
    for pick in (("1_exit", "2_gate"), ("1_exit", "3_score"), ("2_gate", "3_score"), ("1_exit", "2_gate", "3_score")):
        if all(f in best for f in pick):
            combos.append(pick)
    for pick in combos:
        rec = {"exit": base}
        for f in pick:
            rec.update({k: v for k, v in json.loads(best[f]["recipe"]).items() if not (k == "exit" and f != "1_exit")})
        vid = "C_" + "+".join(best[f]["id"] for f in pick)
        how = rec["exit"]
        take = gate_mask(df, tuple(rec["gate"])) if rec.get("gate") else everyone.copy()
        sized = False
        lots = np.ones(len(df))
        if rec.get("score"):
            sc = rec["score"]
            score, cut = fold_scores(df, sc["model"], sc["label"], cache)
            weak = score < cut
            if sc["use"] == "size":
                lots = np.where(weak, 1.0, 2.0)
                sized = True
            else:
                take = take & ~weak
        n2, n1 = exit_nets(pr, df, how, lots if "ref" not in how else 1.0)
        add(vid, "4_combo", None, None, " + ".join(best[f]["desc"] for f in pick), rec, n2, n1, take, sized=sized)
    print("combos", len(combos), log, flush=True)
    R = pd.DataFrame(rows)
    # BH, neighbours, finalists
    R["q"] = RB.bh(R.p.values)
    R["neighbours_ok"] = True
    for g, sub in R[R.grid != ""].groupby("grid"):
        cells = {tuple(json.loads(c)): float(d) for c, d in zip(sub.cell, sub["diff"]) if c}
        if not cells:
            continue
        for i, r in sub.iterrows():
            if r.cell:
                R.loc[i, "neighbours_ok"] = RB.neighbours_ok(cells, tuple(json.loads(r.cell)))
    R["improvement"] = (R["diff"] > 0) & R.win_ok
    R["finalist_ok"] = (R.q <= Q_MAX) & R.all_years & R.win_ok & R.dd_ok & R.neighbours_ok
    fin = R[R.finalist_ok].sort_values("day_t", ascending=False).head(3)
    R["finalist"] = R.id.isin(fin.id)
    cols = ["id", "family", "desc", "grid", "cell", "base_lots", "d2023", "d2024", "d2025", "diff", "day_t", "p", "q",
            "sys_trades", "sys_net", "sys_pf", "sys_max_dd", "sys_win", "sys_net1x", "base_trades", "base_net", "base_pf",
            "base_max_dd", "base_win", "base_net1x", "auc", "auc_lo", "auc_hi", "weak_share", "all_years", "win_ok",
            "dd_ok", "neighbours_ok", "improvement", "finalist_ok", "finalist", "days", "sys2023", "sys2024", "sys2025",
            "base2023", "base2024", "base2025", "recipe"]
    for c in cols:
        if c not in R:
            R[c] = np.nan
    R = R[cols]
    R.to_csv(K.REGISTRY, index=False, float_format="%.6g")
    # baseline per year (1x / 2x)
    bl = {}
    for y in K.TEST_YEARS + (2021, 2022):
        m = df.year.values == y
        s1, s2 = RB.stats(b1[m], df.day.values[m]), RB.stats(b2[m], df.day.values[m])
        bl[str(y)] = dict(trades=s2["trades"], win_2x=s2["win"], win_1x=s1["win"], net_1x=s1["net"], net_2x=s2["net"],
                          max_dd_2x=s2["max_dd"], day_t_2x=s2["day_t"])
    tm = test
    bl["pooled_2023_2025"] = dict(**{f"{k}_2x": v for k, v in RB.stats(b2[tm], df.day.values[tm]).items()},
                                  net_1x=round(float(b1[tm].sum())), win_1x=round(float((b1[tm] > 0).mean()), 4))
    # robustness: Monte Carlo, sign flip, twins
    rob = robustness(df, pr, b2, test, R, fin, cache)
    # finalists' recipes, each checked on its 2025 fold
    recs = finalists(df, P, R, fin, b2)
    top = R.sort_values("day_t", ascending=False).head(10)
    out = dict(written=time.strftime("%Y-%m-%d %H:%M"), rows_walk_forward=int(len(df)),
               rows_by_year={str(k): int(v) for k, v in df.year.value_counts().sort_index().items()},
               variants=int(len(R)), by_family=R.family.value_counts().to_dict(), baseline=bl, combos_from=log,
               improvements=int(R.improvement.sum()), q_le_010=int((R.q <= Q_MAX).sum()),
               all_three_years=int(R.all_years.sum()), finalist_ok=int(R.finalist_ok.sum()),
               finalists=[r for r in fin.id], top10=json.loads(top.drop(columns=["recipe"]).to_json(orient="records")),
               robustness=rob, recipes_checked=recs, secs=round(time.time() - t0))
    K.RESULTS.mkdir(parents=True, exist_ok=True)
    (K.RESULTS / "search.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: out[k] for k in ("variants", "by_family", "baseline", "finalists", "improvements", "q_le_010",
                                          "all_three_years", "finalist_ok")}, indent=1, default=str))
    return out


def boot_auc(y, s, days):
    import r197nn as NN
    return NN.boot_auc(y, s, days, n=1000)


def robustness(df, pr, b2, test, R, fin, cache) -> dict:
    days = df.day.values
    out = {}
    bd = RB.day_pnl(b2[test], days[test])
    out["mc_baseline"] = RB.mc_days(bd.values, start_capital=200000.0, floor=160000.0)
    # random-entry twins: each baseline trade replaced by a random index x side of the pool on its day (app exit, 2x)
    pool = pd.read_parquet(K.POOL)
    pool["day"] = pd.to_datetime(pool.day).dt.date
    pool = pool[[d < K.HOLDOUT_FROM for d in pool.day]]
    by = {d: g.net_2x.values for d, g in pool.groupby("day")}
    by1 = {d: g.net_1x.values for d, g in pool.groupby("day")}
    rng = np.random.default_rng(206)
    tdays = days[test]
    tw2, tw1 = [], []
    for _ in range(200):
        s2 = s1 = 0.0
        for d in tdays:
            a = by[d]
            j = rng.integers(0, len(a))
            s2 += a[j]
            s1 += by1[d][j]
        tw2.append(s2)
        tw1.append(s1)
    real = float(np.nansum(b2[test]))
    out["twins_baseline"] = dict(n=200, trades=int(test.sum()), real_2x=round(real), twin_mean_2x=round(float(np.mean(tw2))),
                                 twin_p95_2x=round(float(np.percentile(tw2, 95))), p_2x=RB.twin_p(real, tw2),
                                 real_1x=round(float(np.nansum(pr.net(S.exit_spec(), 1.0)[test]))),
                                 twin_mean_1x=round(float(np.mean(tw1))))
    out["twins_baseline"]["p_1x"] = RB.twin_p(out["twins_baseline"]["real_1x"], tw1)
    out["sign_flip_baseline"] = RB.sign_flip_p(bd.values)
    # finalists (or, with none, the top row by day t, for information)
    pick = list(fin.id) or [R.sort_values("day_t", ascending=False).iloc[0].id]
    out["checked"] = "finalists" if len(fin) else "no finalist: the top row by pooled day t, for information only"
    for vid in pick:
        rec = json.loads(R.loc[R.id == vid, "recipe"].iloc[0])
        n2, take, sized = system_nets(df, pr, rec, cache)
        base = pr.net(S.exit_spec(), 2.0, 2.0 if sized else 1.0)
        st = take & test & np.isfinite(n2)
        sd = RB.day_pnl(n2[st], days[st])
        dd = day_diff(n2, st, base, test, days)
        out[vid] = dict(mc=RB.mc_days(sd.values, start_capital=200000.0, floor=160000.0),
                        sign_flip_diff_p=RB.sign_flip_p(dd.values), sign_flip_own_p=RB.sign_flip_p(sd.values),
                        mc_baseline_same_lots=RB.mc_days(RB.day_pnl(base[test], days[test]).values, start_capital=200000.0,
                                                         floor=160000.0))
    return out


def system_nets(df, pr, rec: dict, cache: dict):
    """2x nets of a recipe on the walk-forward rows (out-of-sample scores by fold), the taken mask, and whether sized."""
    take = np.ones(len(df), bool)
    lots = np.ones(len(df))
    sized = False
    if rec.get("gate"):
        take &= gate_mask(df, tuple(rec["gate"]))
    if rec.get("score"):
        sc = rec["score"]
        score, cut = fold_scores(df, sc["model"], sc["label"], cache)
        weak = score < cut
        if sc["use"] == "size":
            lots, sized = np.where(weak, 1.0, 2.0), True
        else:
            take &= ~weak
    n2, _ = exit_nets(pr, df, rec["exit"], lots if "ref" not in rec["exit"] else 1.0)
    return n2, take, sized


def finalists(df, P, R, fin, b2) -> list:
    """finalists.json: each finalist's exact recipe; before it is written, apply_recipe on the 2025 fold (trained on the rows
    before the 5-day embargo) must reproduce the search's 2025 numbers exactly."""
    out, checks = [], []
    folds = {y: (tr, te) for y, tr, te in RB.walk_forward_folds(df.day, K.TEST_YEARS, K.EMBARGO)}
    tr, te = folds[2025]
    pr = Pricer(df, P)
    cache = {}
    for _, r in fin.iterrows():
        rec = json.loads(r.recipe)
        got = apply_recipe(rec, df[tr].reset_index(drop=True), P[tr], df[te].reset_index(drop=True), P[te])
        n2, take, _ = system_nets(df, pr, rec, cache)
        want = np.where(take, n2, np.nan)[te]
        same = bool(np.allclose(got["net2x"], want, equal_nan=True, rtol=0, atol=1e-9))
        checks.append(dict(id=r.id, reproduces_2025=same, net_2025_2x=round(float(np.nansum(got["net2x"])))))
        if not same:
            continue
        out.append(dict(id=r.id, desc=r.desc, recipe=rec,
                        entry_point="research/hunt/r206_r52_enhance/r206search.py:apply_recipe(recipe, train_df, train_P, test_df, test_P)",
                        how=("train_df / train_P: every baseline-eligible row (not on its index's expiry day) dated up to "
                             "31 Dec 2025, from r206cfg's dataset and r52_paths.npz, with columns bse = und == SENSEX; "
                             "test_df / test_P: the 2026 rows (r52_paths_2026.npz), the same columns. Compare "
                             "net2x with the baseline recipe {'exit': {'spec': r206sim.exit_spec()}} at the same lots "
                             f"({int(r.base_lots)} lot(s) on every trade)."),
                        baseline_lots=int(r.base_lots), walk_forward=dict(d2023=r.d2023, d2024=r.d2024, d2025=r.d2025,
                                                                          day_t=r.day_t, q=r.q, sys_win=r.sys_win,
                                                                          base_win=r.base_win)))
    K.FINALISTS.write_text(json.dumps(dict(finalists=out, note=("none passed the PREREG's finalist rule" if not len(fin)
                                                                else "at most 3, ranked by pooled day t"),
                                           checks=checks), indent=1, default=str))
    return checks


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
