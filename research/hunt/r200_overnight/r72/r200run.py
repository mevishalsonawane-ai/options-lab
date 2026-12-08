"""R200 R72 overnight search runner (PREREG.md): walk-forward scores for 2023, 2024 and 2025 (each trained only on rows
before the test year less R199's 5-trading-day embargo), their uses (sizing, skip, exit choice, 1-ITM choice) under
named exits, and one registry row per variant in registry.csv. Rows come only from r200data.load() (no 2026 row).

    python3 r200run.py run GROUP [GROUP ...]     # score (cached) and evaluate the specs of the named groups
    python3 r200run.py bh                        # BH q over every registry row, finalists.json, the tables for summary
    python3 r200run.py final --spec ID --score-rows PATH --out PATH --allow-holdout
                                                 # for the holdout agent only: retrain on all rows < 2026 less the
                                                 # embargo and score the rows in PATH (never run during the search)

Money: candidates overlap within a day (raw signals, no one-position walk), so the money is the SUM over candidates, as in
R199: a ranking test, not an account. Sized = 1-lot net at 2x cost x lots; baseline = every candidate at the sized
system's average lots, under the same exit. Day-level t on the per-day (sized - baseline) sums, one-sided p.

Exits: app = R198's app exit (priced only from 21 Nov 2024, so 2023 has no row and 2024 only its last six weeks),
x4 / x1 = R29's, h15 / h30 / h60 = sold at market after 15 / 30 / 60 minutes (ret15 / ret30 / ret60).
Signal source: the index. Only the option is bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import argparse  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from dataclasses import dataclass, asdict  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "r199_ml_signals" / "models"))
import r200data as D  # noqa: E402
import r199models as M  # noqa: E402

NN = M.NN
YEARS = (2023, 2024, 2025)
SCORES = D.OUT / "scores"
REGISTRY = HERE / "registry.csv"
EXITS = {"app": "ref_app_2x", "x4": "ref_x4_2x", "x1": "ref_x1_2x", "h15": "ret15", "h30": "ret30", "h60": "ret60"}
EXITS_ITM = {"app": "ref_app_2x_itm1", "x4": "ref_x4_2x_itm1", "x1": "ref_x1_2x_itm1", "h15": "ret15_itm1",
             "h30": "ret30_itm1", "h60": "ret60_itm1"}
COLS = ["variant_id", "description", "model", "label", "features", "use", "exit", "eligible",
        "d2023", "d2024", "d2025", "rows2023", "rows2024", "rows2025", "years_beaten",
        "sys_net", "base_net", "sys_pf", "base_pf", "sys_dd", "base_dd", "day_t", "p_one_sided", "days",
        "auc", "auc_lo", "auc_hi", "auc_label", "auc_years", "runtime_s", "note"]


# ------------------------------------------------------------------------------------------------ folds
@dataclass
class WFold:
    year: int
    train: np.ndarray
    test: np.ndarray
    cutoff: np.datetime64


def wf_folds(days, years=YEARS) -> list:
    """Test year y = rows dated in y; train = rows strictly before R199's cutoff (5 trading days before 1 Jan y)."""
    d = pd.to_datetime(pd.Series(days)).values.astype("datetime64[D]")
    cal = np.unique(d)
    out = []
    for y in years:
        cut = M.train_cutoff(cal, pd.Timestamp(f"{y}-01-01"))
        yy = pd.to_datetime(pd.Series(days)).dt.year.values
        out.append(WFold(y, d < cut, yy == y, cut))
    return out


# ------------------------------------------------------------------------------------------------ inputs and labels
FEATSETS = {
    "base": (),
    "new": D.NEW_FEATURES,
    "lake": D.LAKE_FEATURES,
    "counts": ("nf_nbrk_idx", "nf_nbrk_opp", "nf_nbrk_all", "nf_since_last"),
    "hist": ("nf_iv_pct20", "nf_vix_pct20", "nf_prem_proxy", "nf_brk_breadth"),
}


def design(df: pd.DataFrame, feats: str):
    X, names = M.design(df, "r72")
    extra = FEATSETS[feats]
    if extra:
        X = np.column_stack([X] + [df[c].astype(float).values for c in extra])
        names = names + list(extra)
    return X, names


def label(df: pd.DataFrame, name: str) -> np.ndarray:
    """Binary labels are 0 / 1 (NaN where unknown); reg_* are continuous."""
    prem = df["entry_2x"].astype(float).values * df["qty"].astype(float).values
    f = lambda c: df[c].astype(float).values  # noqa: E731
    out = {
        "y": lambda: f("y"),
        "y15": lambda: (f("ret15") > 0).astype(float),
        "y60": lambda: (f("ret60") > 0).astype(float),
        "cost1": lambda: (f("ret30_pct") > 0.01).astype(float),
        "cost3": lambda: (f("ret30_pct") > 0.03).astype(float),
        "tb20": lambda: ((f("mfe60") >= 0.20 * prem) & (f("mae60") > -0.20 * prem)).astype(float),
        "tb30_15": lambda: ((f("mfe60") >= 0.30 * prem) & (f("mae60") > -0.15 * prem)).astype(float),
        "tb10": lambda: ((f("mfe60") >= 0.10 * prem) & (f("mae60") > -0.10 * prem)).astype(float),
        "tb15_25": lambda: ((f("mfe60") >= 0.15 * prem) & (f("mae60") > -0.25 * prem)).astype(float),
        "yx4": lambda: (f("ref_x4_2x") > 0).astype(float),
        "yx1": lambda: (f("ref_x1_2x") > 0).astype(float),
        "reg30": lambda: f("ret30"),
        "reg60": lambda: f("ret60"),
        "regx1": lambda: f("ref_x1_2x"),
        "regmfe": lambda: f("mfe60") + f("mae60"),
    }[name]()
    src = {"y": ["ret30"], "y15": ["ret15"], "y60": ["ret60"], "cost1": ["ret30_pct"], "cost3": ["ret30_pct"],
           "tb20": ["mfe60", "mae60"], "tb30_15": ["mfe60", "mae60"],
           "tb10": ["mfe60", "mae60"], "tb15_25": ["mfe60", "mae60"], "yx4": ["ref_x4_2x"], "yx1": ["ref_x1_2x"]}
    out = np.asarray(out, float)
    for c in src.get(name, []):
        out = np.where(np.isfinite(f(c)), out, np.nan)      # unknown stays unknown, never 0
    return out


def is_reg(lab: str) -> bool:
    return lab.startswith("reg")


# ------------------------------------------------------------------------------------------------ models
@contextmanager
def mlp_shape(h: int, seeds):
    old_h, old_s = NN.H, M.SEEDS
    NN.H, M.SEEDS = h, tuple(seeds)
    try:
        yield
    finally:
        NN.H, M.SEEDS = old_h, old_s


def _hgb_early(X, y, days, reg: bool, **kw):
    """HGB with R199's inner validation slice choosing the number of trees (logloss / squared error), then refit."""
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    it, iv = M.inner_split(days)
    cls = HistGradientBoostingRegressor if reg else HistGradientBoostingClassifier
    base = dict(learning_rate=0.03, max_iter=400, early_stopping=False, random_state=200)
    base.update(kw)
    m = cls(**base).fit(X[it], y[it])
    if reg:
        losses = [float(np.mean((y[iv] - p) ** 2)) for p in m.staged_predict(X[iv])]
    else:
        losses = [M.logloss(y[iv], p[:, 1]) for p in m.staged_predict_proba(X[iv])]
    k = int(np.argmin(losses)) + 1
    base["max_iter"] = k
    m = cls(**base).fit(X, y)
    return (lambda Z: m.predict(Z)) if reg else (lambda Z: m.predict_proba(Z)[:, 1])


def _ridge(X, y, days):
    from sklearn.linear_model import Ridge
    it, iv = M.inner_split(days)
    best = None
    for a in (1.0, 10.0, 100.0, 1000.0):
        pr = M.Prep().fit(X[it])
        r = Ridge(alpha=a).fit(pr.transform(X[it]), y[it])
        s = M.fast_auc((y[iv] > 0).astype(float), r.predict(pr.transform(X[iv])))
        if best is None or s > best[0]:
            best = (s, a)
    pr = M.Prep().fit(X)
    r = Ridge(alpha=best[1]).fit(pr.transform(X), y)
    return lambda Z: r.predict(pr.transform(Z))


def mono_cst(names):
    up = {"f_breadth5", "f_breadth15", "f_brk_atr", "f_body"}
    return [1 if n in up else 0 for n in names]


def fit_model(model: str, X, y, days, names):
    """A score function X -> score, fitted on (X, y) only."""
    if model in ("M0", "M1", "M2"):
        return M.FITTERS[model](X, y, days).predict
    if model == "M2s5":
        with mlp_shape(48, range(5)):
            return M.fit_m2(X, y, days).predict
    if model == "M2w64":
        with mlp_shape(64, range(5)):
            return M.fit_m2(X, y, days).predict
    if model == "M2w128":
        with mlp_shape(128, range(5)):
            return M.fit_m2(X, y, days).predict
    if model == "HGBc":
        return _hgb_early(X, y, days, False, max_depth=3, max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=1.0)
    if model == "HGBmono":
        return _hgb_early(X, y, days, False, max_depth=3, max_leaf_nodes=8, min_samples_leaf=100,
                          l2_regularization=1.0, monotonic_cst=mono_cst(names))
    if model == "HGBR":
        return _hgb_early(X, y, days, True, max_depth=3, max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=1.0,
                          loss="absolute_error")
    if model == "HGBRsq":
        return _hgb_early(X, y, days, True, max_depth=3, max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=1.0)
    if model == "RIDGE":
        return _ridge(X, y, days)
    if model == "RANDOM":         # placebo: a score that knows nothing (checks the money test is not biased)
        return lambda Z: np.random.default_rng(len(Z) * 7919 + 200).random(len(Z))
    raise ValueError(model)


# ------------------------------------------------------------------------------------------------ specs
@dataclass
class Spec:
    id: str
    model: str
    label: str = "y"
    feats: str = "base"
    split: str = ""            # "" pooled, "und" per index, "side" per side
    desc: str = ""
    uses: tuple = ()


DEFAULT_USES = (("size3", "app"), ("size3", "x4"), ("size3", "x1"), ("size3", "h15"), ("size3", "h30"),
                ("size3", "h60"), ("skip3", "app"), ("skip3", "x4"), ("size4", "app"), ("size4", "x4"))


def _key(spec: Spec) -> str:
    k = json.dumps(dict(m=spec.model, l=spec.label, f=spec.feats, s=spec.split, v=3), sort_keys=True)
    return f"{spec.id}_{hashlib.sha1(k.encode()).hexdigest()[:8]}"


def _rank_pct(train_scores, x):
    s = np.sort(np.asarray(train_scores, float))
    return (np.searchsorted(s, x, side="left") + np.searchsorted(s, x, side="right")) / (2.0 * len(s))


def rank_combine(parts):
    """Average of each component's percentile within its own training scores (train and test alike)."""
    trs = np.mean([_rank_pct(a, a) for a, _ in parts], axis=0)
    tes = np.mean([_rank_pct(a, b) for a, b in parts], axis=0)
    return trs, tes


def fold_scores(df: pd.DataFrame, spec: Spec, tr_all: np.ndarray, te: np.ndarray):
    """Fit `spec` on rows tr_all (those with a known label) and score tr_all and te. Test labels are never read."""
    X, names = design(df, spec.feats)
    yv = label(df, spec.label)
    days = df["day"].values
    tr = tr_all[np.isfinite(yv[tr_all])]
    trs = np.full(len(tr_all), np.nan)
    tes = np.full(len(te), np.nan)
    groups = [("all", np.ones(len(df), bool))]
    if spec.split == "und":
        groups = [(u, (df["und"] == u).values) for u in M.R72_INDICES]
    elif spec.split == "side":
        groups = [(s, (df["side"] == s).values) for s in ("C", "P")]
    pooled = None
    for g, gm in groups:
        gtr = tr[gm[tr]]
        if len(gtr) < 400:        # too few training rows in the group: use the pooled model's scores
            if pooled is None:
                pooled = fit_model(spec.model, X[tr], yv[tr], days[tr], names)
            fn = pooled
        else:
            fn = fit_model(spec.model, X[gtr], yv[gtr], days[gtr], names)
        a = gm[tr_all]
        if a.any():
            trs[a] = fn(X[tr_all[a]])
        b = gm[te]
        if b.any():
            tes[b] = fn(X[te[b]])
    if spec.split:
        # per-group scores are put on one scale: each group's percentile within its own training scores
        trs2, tes2 = np.full_like(trs, np.nan), np.full_like(tes, np.nan)
        for g, gm in groups:
            a, b = gm[tr_all], gm[te]
            if not a.any():
                continue
            trs2[a] = _rank_pct(trs[a], trs[a])
            if b.any():
                tes2[b] = _rank_pct(trs[a], tes[b])
        trs, tes = trs2, tes2
    return trs, tes


def score_spec(df: pd.DataFrame, spec: Spec) -> dict:
    """{year: dict(tr_idx, tr_score, te_idx, te_score)} (row positions of the loaded frame); cached."""
    SCORES.mkdir(parents=True, exist_ok=True)
    p = SCORES / f"{_key(spec)}.npz"
    if p.exists():
        z = np.load(p)
        return {y: dict(tr_idx=z[f"{y}_tri"], tr_score=z[f"{y}_trs"], te_idx=z[f"{y}_tei"], te_score=z[f"{y}_tes"])
                for y in YEARS}
    days = df["day"].values
    out = {}
    for f in wf_folds(days):
        tr_all, te = np.flatnonzero(f.train), np.flatnonzero(f.test)
        if spec.model.startswith("RANK:"):
            parts = [score_spec(df, SPECS[c])[f.year] for c in spec.model[5:].split("+")]
            for q in parts:
                assert np.array_equal(q["tr_idx"], tr_all) and np.array_equal(q["te_idx"], te)
            trs, tes = rank_combine([(q["tr_score"], q["te_score"]) for q in parts])
        else:
            trs, tes = fold_scores(df, spec, tr_all, te)
        out[f.year] = dict(tr_idx=tr_all, tr_score=trs, te_idx=te, te_score=tes)
    np.savez(p, **{f"{y}_{k}": v for y in YEARS for k, v in
                   (("tri", out[y]["tr_idx"]), ("trs", out[y]["tr_score"]), ("tei", out[y]["te_idx"]),
                    ("tes", out[y]["te_score"]))})
    return out


# ------------------------------------------------------------------------------------------------ uses and money
def lots_for(use: str, pct: np.ndarray) -> np.ndarray:
    if use == "size3":
        return np.where(pct < 1 / 3, 1.0, 2.0)
    if use == "size4":
        return np.where(pct < 1 / 4, 1.0, 2.0)
    if use == "sizeh":
        return np.where(pct < 1 / 2, 1.0, 2.0)
    if use == "skip3":
        return np.where(pct < 1 / 3, 0.0, 2.0)
    if use == "skip4":
        return np.where(pct < 1 / 4, 0.0, 2.0)
    if use == "size123":
        return np.where(pct < 1 / 3, 1.0, np.where(pct >= 2 / 3, 3.0, 2.0))
    raise ValueError(use)


def evaluate_parts(df, per_year: dict) -> dict:
    """per_year: {year: (day, sized, base)} -> the registry money columns."""
    out, days, sz, bs = {}, [], [], []
    beaten = 0
    for y in YEARS:
        if y not in per_year or not len(per_year[y][1]):
            out[f"d{y}"], out[f"rows{y}"] = None, 0
            continue
        d, s, b = per_year[y]
        out[f"d{y}"] = round(float(s.sum() - b.sum()), 2)
        out[f"rows{y}"] = int(len(s))
        beaten += int(s.sum() > b.sum())
        days.append(d), sz.append(s), bs.append(b)
    out["years_beaten"] = beaten
    if not days:
        return out
    day, s, b = np.concatenate(days), np.concatenate(sz), np.concatenate(bs)
    ms, mb = M.money_stats(day, s), M.money_stats(day, b)
    t = M.day_t(day, s - b)
    out.update(sys_net=ms["net"], base_net=mb["net"], sys_pf=ms["pf"], base_pf=mb["pf"], sys_dd=ms["max_dd"],
               base_dd=mb["max_dd"], day_t=t["t"], p_one_sided=t["p"], days=t["days"])
    return out


def money_lots(df, sc: dict, use: str, exit_: str) -> dict:
    net_all = df[EXITS[exit_]].astype(float).values
    per = {}
    for y in YEARS:
        te, pct = sc[y]["te_idx"], _rank_pct(sc[y]["tr_score"], sc[y]["te_score"])
        lots = lots_for(use, pct)
        net = net_all[te]
        ok = np.isfinite(net)
        if not ok.any():
            continue
        avg = lots[ok].mean()
        per[y] = (df["day"].values[te][ok], net[ok] * lots[ok], net[ok] * avg)
    return evaluate_parts(df, per)


def auc_cols(df, sc: dict, lab: str) -> dict:
    te = np.concatenate([sc[y]["te_idx"] for y in YEARS])
    s = np.concatenate([sc[y]["te_score"] for y in YEARS])
    yl = label(df, lab)[te]
    if is_reg(lab):
        yl, lab = df["y"].astype(float).values[te], "y"
    ok = np.isfinite(yl) & np.isfinite(s)
    b = M.boot_auc(yl[ok], s[ok], df["day"].values[te][ok], n=1000)
    yl_all = label(df, lab)
    yrs = []
    for y in YEARS:
        t, v = sc[y]["te_idx"], sc[y]["te_score"]
        k = np.isfinite(yl_all[t]) & np.isfinite(v)
        yrs.append(f"{y}:{M.fast_auc(yl_all[t][k], v[k]):.4f}")
    return dict(auc=b["auc"], auc_lo=b["lo"], auc_hi=b["hi"], auc_label=lab, auc_years=" ".join(yrs))


# ------------------------------------------------------------------------------------------------ registry
def registry_ids() -> set:
    if not REGISTRY.exists():
        return set()
    with open(REGISTRY) as fh:
        return {r["variant_id"] for r in csv.DictReader(fh)}


def append_row(row: dict):
    new = not REGISTRY.exists()
    with open(REGISTRY, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in COLS})


def run_spec(df, spec: Spec):
    done = registry_ids()
    uses = spec.uses or DEFAULT_USES
    todo = [(u, e) for u, e in uses if f"{spec.id}|{u}|{e}" not in done]
    if not todo:
        print("skip (in registry)", spec.id, flush=True)
        return
    t0 = time.time()
    sc = score_spec(df, spec)
    fit_s = time.time() - t0
    ac = auc_cols(df, sc, spec.label)
    print(f"{spec.id}: AUC {ac['auc']} [{ac['auc_lo']}, {ac['auc_hi']}] fit {fit_s:.0f}s", flush=True)
    for u, e in todo:
        t1 = time.time()
        row = dict(variant_id=f"{spec.id}|{u}|{e}", description=spec.desc, model=spec.model, label=spec.label,
                   features=spec.feats + (f" split={spec.split}" if spec.split else ""), use=u, exit=e,
                   eligible=(u != "size123"), note="app exit priced from 21 Nov 2024 only" if e == "app" else "")
        row.update(ac)
        row.update(money_lots(df, sc, u, e))
        row["runtime_s"] = round(fit_s + time.time() - t1, 1)
        append_row(row)
        print("  ", u, e, {k: row.get(k) for k in ("d2023", "d2024", "d2025", "day_t", "sys_dd", "base_dd")}, flush=True)


# ------------------------------------------------------------------------------------------------ exit choice / ITM
CHOICE_EXITS = ("x4", "x1", "h15", "h30", "h60")


def run_exit_choice(df, vid: str, model: str, feats: str, exits=CHOICE_EXITS, desc=""):
    """Per trade, the exit with the highest predicted net (one regressor per exit, fitted on training rows); baseline =
    the single exit with the highest training total. 2 lots both."""
    if vid in registry_ids():
        print("skip", vid)
        return
    t0 = time.time()
    X, names = design(df, feats)
    days = df["day"].values
    per = {}
    note = []
    for f in wf_folds(days):
        tr, te = np.flatnonzero(f.train), np.flatnonzero(f.test)
        nets = {e: df[EXITS[e]].astype(float).values for e in exits}
        ok_tr = tr[np.all([np.isfinite(nets[e][tr]) for e in exits], axis=0)]
        ok_te = te[np.all([np.isfinite(nets[e][te]) for e in exits], axis=0)]
        if not len(ok_tr) or not len(ok_te):
            continue
        if model == "HGBmc":          # "which exit wins": one multi-class classifier over the exits
            from sklearn.ensemble import HistGradientBoostingClassifier
            win = np.column_stack([nets[e][ok_tr] for e in exits]).argmax(axis=1)
            it, iv = M.inner_split(days[ok_tr])
            kw = dict(learning_rate=0.03, max_depth=3, max_leaf_nodes=8, min_samples_leaf=100, l2_regularization=1.0,
                      early_stopping=False, random_state=200)
            m = HistGradientBoostingClassifier(max_iter=300, **kw).fit(X[ok_tr][it], win[it])
            ll = []
            for p in m.staged_predict_proba(X[ok_tr][iv]):
                q = np.clip(p[np.arange(iv.sum()), np.searchsorted(m.classes_, win[iv])], 1e-12, 1)
                ll.append(-np.mean(np.log(q)))
            m = HistGradientBoostingClassifier(max_iter=int(np.argmin(ll)) + 1, **kw).fit(X[ok_tr], win)
            pr = m.predict_proba(X[ok_te])
            preds = np.full((len(ok_te), len(exits)), -np.inf)
            preds[:, m.classes_] = pr
        else:
            preds = np.column_stack([fit_model(model, X[ok_tr], nets[e][ok_tr], days[ok_tr], names)(X[ok_te])
                                     for e in exits])
        base_e = max(exits, key=lambda e: nets[e][ok_tr].sum())
        pick = preds.argmax(axis=1)
        chosen = np.array([nets[exits[k]][i] for k, i in zip(pick, ok_te)])
        per[f.year] = (days[ok_te], 2 * chosen, 2 * nets[base_e][ok_te])
        note.append(f"{f.year}: base {base_e}, picks " + ",".join(f"{e}={(pick == k).mean():.2f}"
                                                                for k, e in enumerate(exits)))
    row = dict(variant_id=vid, description=desc or f"exit choice among {'/'.join(exits)} by {model} regressors",
               model=model, label="net per exit (regression)", features=feats, use="exit-choice",
               exit="chosen vs best-training single exit", eligible=True, note="; ".join(note))
    row.update(evaluate_parts(df, per))
    row["runtime_s"] = round(time.time() - t0, 1)
    append_row(row)
    print(vid, {k: row.get(k) for k in ("d2023", "d2024", "d2025", "day_t")}, row["note"], flush=True)


def run_fixed_exit(df, vid: str, exit_: str = "h15", exits=CHOICE_EXITS):
    """Control: always `exit_` against the best-training single exit (no model), 2 lots both."""
    if vid in registry_ids():
        print("skip", vid)
        return
    t0, days, per, note = time.time(), df["day"].values, {}, []
    nets = {e: df[EXITS[e]].astype(float).values for e in exits}
    for f in wf_folds(days):
        tr, te = np.flatnonzero(f.train), np.flatnonzero(f.test)
        base_e = max(exits, key=lambda e: nets[e][tr].sum())
        per[f.year] = (days[te], 2 * nets[exit_][te], 2 * nets[base_e][te])
        note.append(f"{f.year}: base {base_e}")
    row = dict(variant_id=vid, description=f"control: always hold {exit_[1:]} min vs the best-training single exit "
               "(no model)", model="rule (no fit)", label="", features="", use="exit-choice",
               exit=f"{exit_} vs best-training single exit", eligible=True, note="; ".join(note))
    row.update(evaluate_parts(df, per))
    row["runtime_s"] = round(time.time() - t0, 1)
    append_row(row)


def run_itm_choice(df, vid: str, model: str, feats: str, exit_: str, desc=""):
    """Per trade, the 1-ITM strike when a regressor of (ITM net - ATM net) under `exit_` predicts > 0, else ATM;
    baseline = always ATM. model == "always" is the fixed rule "always 1-ITM" (no fit). 2 lots both."""
    if vid in registry_ids():
        print("skip", vid)
        return
    t0 = time.time()
    X, names = design(df, feats)
    days = df["day"].values
    a = df[EXITS[exit_]].astype(float).values
    b = df[EXITS_ITM[exit_]].astype(float).values
    diff = b - a
    per, note = {}, []
    for f in wf_folds(days):
        tr, te = np.flatnonzero(f.train), np.flatnonzero(f.test)
        tr = tr[np.isfinite(diff[tr])]
        te_ok = te[np.isfinite(a[te])]
        if not len(te_ok):
            continue
        if model == "always":
            pick = np.isfinite(b[te_ok])
        else:
            if len(tr) < 300:
                continue
            pr = fit_model(model, X[tr], diff[tr], days[tr], names)(X[te_ok])
            pick = (pr > 0) & np.isfinite(b[te_ok])
        net = np.where(pick, b[te_ok], a[te_ok])
        per[f.year] = (days[te_ok], 2 * net, 2 * a[te_ok])
        note.append(f"{f.year}: ITM share {pick.mean():.2f}")
    row = dict(variant_id=vid, description=desc or f"1-ITM vs ATM per trade by {model} under {exit_}", model=model,
               label=f"ITM net - ATM net ({exit_})", features=feats, use="itm-choice", exit=exit_, eligible=True,
               note="; ".join(note) + ("; app exit priced from 21 Nov 2024 only" if exit_ == "app" else ""))
    row.update(evaluate_parts(df, per))
    row["runtime_s"] = round(time.time() - t0, 1)
    append_row(row)
    print(vid, {k: row.get(k) for k in ("d2023", "d2024", "d2025", "day_t")}, row["note"], flush=True)


# ------------------------------------------------------------------------------------------------ the groups
def _s(*a, **k):
    s = Spec(*a, **k)
    SPECS[s.id] = s
    return s


SPECS: dict = {}
GROUPS = {
    "g1": [  # R199 reproductions on R199 inputs (anchors), then the new features
        _s("A_M0_y_base", "M0", desc="R199 M0 logistic, y, R199 inputs (anchor)"),
        _s("A_M2_y_base", "M2", desc="R199 M2 3-seed ResMLP, y, R199 inputs (anchor)"),
        _s("A_M2_y_new", "M2", feats="new", desc="R199 M2, y, R199 inputs + tonight's 15 new features"),
        _s("A_M0_y_new", "M0", feats="new", desc="M0, y, + new features"),
        _s("A_HGBc_y_base", "HGBc", desc="constrained HGB (depth 3, 100 min leaf, L2 1), y"),
        _s("A_HGBc_y_new", "HGBc", feats="new", desc="constrained HGB, y, + new features"),
    ],
    "g2": [  # labels
        _s("L_M2_cost1_base", "M2", label="cost1", desc="M2, ret30 > 1% of premium"),
        _s("L_M2_cost3_base", "M2", label="cost3", desc="M2, ret30 > 3% of premium"),
        _s("L_M2_y60_base", "M2", label="y60", desc="M2, ret60 > 0"),
        _s("L_M2_y15_base", "M2", label="y15", desc="M2, ret15 > 0"),
        _s("L_M2_tb20_base", "M2", label="tb20", desc="M2, barrier: MFE60 >= +20% of premium and MAE60 above -20%"),
        _s("L_M2_tb3015_base", "M2", label="tb30_15", desc="M2, barrier: MFE60 >= +30%, MAE60 above -15%"),
        _s("L_M2_yx1_base", "M2", label="yx1", desc="M2, X1 2x net > 0"),
        _s("L_HGBR_reg30_base", "HGBR", label="reg30", desc="HGB regression (absolute error) of ret30, ranked"),
        _s("L_RIDGE_reg30_base", "RIDGE", label="reg30", desc="ridge regression of ret30, ranked"),
        _s("L_HGBR_regx1_base", "HGBR", label="regx1", desc="HGB regression (abs. error) of X1 2x net"),
        _s("L_HGBR_regmfe_base", "HGBR", label="regmfe", desc="HGB regression of MFE60 + MAE60"),
    ],
    "g3": [  # model shapes
        _s("S_M2s5_y_base", "M2s5", desc="ResMLP 48 units, 5 seeds"),
        _s("S_M2w64_y_base", "M2w64", desc="ResMLP 64 units, 5 seeds"),
        _s("S_M2w128_y_base", "M2w128", desc="ResMLP 128 units, 5 seeds"),
        _s("S_HGBmono_y_base", "HGBmono", desc="HGB, monotone up in breadth5/15, break strength, body"),
        _s("S_M2_y_und", "M2", split="und", desc="M2 per index (pooled model where < 400 training rows)"),
        _s("S_M2_y_side", "M2", split="side", desc="M2 per side"),
        _s("S_M0_y_und", "M0", split="und", desc="M0 per index"),
    ],
    "g4": [  # feature subsets
        _s("F_M2_y_lake", "M2", feats="lake", desc="M2, R199 inputs + lake features (regime, lead/lag)"),
        _s("F_M2_y_counts", "M2", feats="counts", desc="M2, R199 inputs + break counts / time since last"),
        _s("F_M2_y_hist", "M2", feats="hist", desc="M2, R199 inputs + IV/VIX percentiles, premium proxy, interaction"),
        _s("F_M2s5_y_new", "M2s5", feats="new", desc="ResMLP 5 seeds, + new features"),
        _s("F_M2_cost1_new", "M2", label="cost1", feats="new", desc="M2, cost1 label, + new features"),
    ],
    "g5": [  # follow-ups after the first pass (logged like every other row)
        _s("G_M2_y15_new", "M2", label="y15", feats="new", desc="M2, ret15 > 0, + new features"),
        _s("G_M2_y60_new", "M2", label="y60", feats="new", desc="M2, ret60 > 0, + new features"),
        _s("G_M2s5_y15_new", "M2s5", label="y15", feats="new", desc="ResMLP 5 seeds, ret15 > 0, + new features"),
        _s("G_M2w64_y15_base", "M2w64", label="y15", desc="ResMLP 64 units 5 seeds, ret15 > 0"),
        _s("G_M0_y15_new", "M0", label="y15", feats="new", desc="M0 logistic, ret15 > 0, + new features"),
        _s("G_HGBc_y15_new", "HGBc", label="y15", feats="new", desc="constrained HGB, ret15 > 0, + new features"),
        _s("G_M2_yx4_new", "M2", label="yx4", feats="new", desc="M2, X4 2x net > 0, + new features"),
        _s("G_M2_y15_side", "M2", label="y15", split="side", desc="M2 per side, ret15 > 0"),
    ],
    "g6": [  # second follow-ups: the ret15 label with the new features, other shapes and the sizing grid
        _s("P_random", "RANDOM", desc="placebo: random scores (no model)"),
        _s("H_M2w64_y15_new", "M2w64", label="y15", feats="new", desc="ResMLP 64 units 5 seeds, ret15 > 0, + new"),
        _s("H_M1_y15_new", "M1", label="y15", feats="new", desc="R199 M1 HGB grid, ret15 > 0, + new features"),
        _s("H_M2_y15_und", "M2", label="y15", feats="new", split="und", desc="M2 per index, ret15 > 0, + new"),
        _s("H_M2_y15_lake", "M2", label="y15", feats="lake", desc="M2, ret15 > 0, + lake features only"),
        _s("H_M2_y15_counts", "M2", label="y15", feats="counts", desc="M2, ret15 > 0, + break counts only"),
        _s("H_M2_y15_hist", "M2", label="y15", feats="hist", desc="M2, ret15 > 0, + IV/VIX pct, premium, interaction"),
        _s("H_M2_tb20_new", "M2", label="tb20", feats="new", desc="M2, barrier +20% / -20% in 60 min, + new"),
        _s("H_M2_y15_new_uses", "M2", label="y15", feats="new", desc="M2 y15 + new (refit, same seeds), other uses",
           uses=(("sizeh", "h15"), ("sizeh", "x4"), ("sizeh", "app"), ("skip4", "h15"), ("skip4", "x4"),
                 ("skip4", "app"), ("size123", "h15"), ("size123", "x4"), ("size123", "app"), ("size4", "h15"),
                 ("size4", "h30"), ("skip3", "h15"), ("skip3", "h30"))),
    ],
    "g7": [  # third follow-ups: the barrier labels
        _s("K_M2_tb10_new", "M2", label="tb10", feats="new", desc="M2, barrier +10% / -10% in 60 min, + new"),
        _s("K_M2_tb1525_new", "M2", label="tb15_25", feats="new", desc="M2, barrier +15% / -25% in 60 min, + new"),
        _s("K_M2s5_tb20_new", "M2s5", label="tb20", feats="new", desc="ResMLP 5 seeds, barrier +20% / -20%, + new"),
        _s("K_M2_tb20_counts", "M2", label="tb20", feats="counts", desc="M2, barrier +20% / -20%, + break counts"),
        _s("K_M0_tb20_new", "M0", label="tb20", feats="new", desc="M0 logistic, barrier +20% / -20%, + new"),
        _s("K_HGBc_tb20_new", "HGBc", label="tb20", feats="new", desc="constrained HGB, barrier +20% / -20%, + new"),
    ],
    "g8": [  # last follow-ups: is the +10% / -10% barrier a one-off? (base inputs, 5 seeds)
        _s("N_M2_tb10_base", "M2", label="tb10", desc="M2, barrier +10% / -10% in 60 min, R199 inputs only"),
        _s("N_M2s5_tb10_new", "M2s5", label="tb10", feats="new", desc="ResMLP 5 seeds, barrier +10% / -10%, + new"),
    ],
}


def ensembles():
    return [
        _s("E_rank_M0M2HGBc", "RANK:A_M0_y_base+A_M2_y_base+A_HGBc_y_base", desc="rank average M0 + M2 + HGBc"),
        _s("E_rank_M2labels", "RANK:A_M2_y_base+L_M2_y60_base+L_M2_cost1_base+L_M2_tb20_base",
           desc="rank average of M2 on y, y60, cost1, tb20"),
        _s("E_rank_M2shapes", "RANK:A_M2_y_base+S_M2s5_y_base+S_M2w64_y_base+S_M2w128_y_base",
           desc="rank average of four ResMLP shapes"),
        _s("E_rank_all_new", "RANK:A_M2_y_new+A_M0_y_new+A_HGBc_y_new", desc="rank average M2/M0/HGBc with new features"),
    ]


def ensembles2():
    return [
        _s("E_rank_M2_h15h30h60_new", "RANK:G_M2_y15_new+A_M2_y_new+G_M2_y60_new",
           desc="rank average of M2 (+ new features) on ret15 / ret30 / ret60 > 0"),
        _s("E_rank_M2_y15y_base_new", "RANK:L_M2_y15_base+G_M2_y15_new+A_M2_y_new",
           desc="rank average of M2 y15 (base, new) and M2 y (new)"),
    ]


def ensembles3():
    return [_s("E_rank_y15_new_shapes", "RANK:G_M2_y15_new+G_M2s5_y15_new+H_M2w64_y15_new",
               desc="rank average of three ResMLP shapes on ret15 > 0 + new features"),
            _s("E_rank_y15_M2_M0_HGB", "RANK:G_M2_y15_new+G_M0_y15_new+G_HGBc_y15_new",
               desc="rank average of M2 / M0 / HGBc on ret15 > 0 + new features")]


def ensembles4():
    return [_s("E_rank_tb20_y15_new", "RANK:H_M2_tb20_new+G_M2_y15_new",
               desc="rank average of M2 barrier +20/-20 and M2 ret15 > 0, + new features"),
            _s("E_rank_tb20_y15_counts", "RANK:H_M2_tb20_new+G_M2_y15_new+H_M2_y15_counts",
               desc="rank average of M2 tb20 (new), y15 (new), y15 (counts)"),
            _s("E_rank_tb10_tb20_y15_new", "RANK:K_M2_tb10_new+H_M2_tb20_new+G_M2_y15_new",
               desc="rank average of M2 tb10, tb20 and y15, + new features")]


def all_specs() -> dict:
    """Register every spec of the night (the groups' specs are registered at import; the ensembles here)."""
    ensembles(), ensembles2(), ensembles3(), ensembles4()
    return SPECS


def run_group(df, g: str):
    if g in GROUPS:
        for s in GROUPS[g]:
            run_spec(df, s)
    elif g == "ens":
        for s in ensembles():
            run_spec(df, s)
    elif g == "ens3":
        for s in ensembles3():
            run_spec(df, s)
    elif g == "ens4":
        for s in ensembles4():
            run_spec(df, s)
    elif g == "ens2":
        for s in ensembles2():
            run_spec(df, s)
    elif g == "exitc":
        run_exit_choice(df, "X_HGBR_base|exit-choice", "HGBR", "base")
        run_exit_choice(df, "X_HGBRsq_base|exit-choice", "HGBRsq", "base")
        run_exit_choice(df, "X_RIDGE_base|exit-choice", "RIDGE", "base")
        run_exit_choice(df, "X_HGBR_new|exit-choice", "HGBR", "new")
        run_exit_choice(df, "X_HGBR_x4x1|exit-choice", "HGBR", "base", exits=("x4", "x1"), desc="X4 or X1 per trade")
    elif g == "exitc2":
        run_fixed_exit(df, "X_fixed_h15|exit-choice", "h15")
        run_exit_choice(df, "X_HGBmc_base|exit-choice", "HGBmc", "base",
                        desc="which exit wins (multi-class HGB over x4/x1/h15/h30/h60), the most likely winner")
        run_exit_choice(df, "X_HGBmc_new|exit-choice", "HGBmc", "new", desc="which exit wins, + new features")
        run_exit_choice(df, "X_RIDGE_new|exit-choice", "RIDGE", "new", desc="exit choice by ridge regressors, + new")
        run_exit_choice(df, "X_HGBR_h15h60_new|exit-choice", "HGBR", "new", exits=("h15", "h60"),
                        desc="hold 15 or hold 60 per trade by HGB regressors, + new")
    elif g == "itm":
        for e in ("x4", "x1", "h30", "app"):
            run_itm_choice(df, f"I_always|itm-choice|{e}", "always", "base", e, desc=f"always 1-ITM (fixed rule), {e}")
            run_itm_choice(df, f"I_HGBR|itm-choice|{e}", "HGBR", "base", e)
    else:
        raise ValueError(g)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("groups", nargs="+")
    sub.add_parser("bh")
    f = sub.add_parser("final")
    f.add_argument("--spec", required=True)
    f.add_argument("--score-rows", required=True)
    f.add_argument("--out", required=True)
    f.add_argument("--allow-holdout", action="store_true")
    a = ap.parse_args()
    if a.cmd == "run":
        df = D.load()
        all_specs()
        for g in a.groups:
            run_group(df, g)
    elif a.cmd == "bh":
        import r200bh
        r200bh.main()
    elif a.cmd == "final":
        import r200final
        r200final.main(a)


if __name__ == "__main__":
    main()
