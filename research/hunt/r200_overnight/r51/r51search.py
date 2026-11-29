"""R200 R51 Donchian 20 search (PREREG.md; Amendment D for the data): walk-forward 2023 / 2024 / 2025 only, every variant a
row of registry.csv. Rows dated 1 Jan 2026 or later are never read here (`load` drops them; test_r51.py guards it).

    OMP_NUM_THREADS=2 python3 -I research/hunt/r200_overnight/r51/r51search.py run <group> [<group> ...]
    python3 -I research/hunt/r200_overnight/r51/r51search.py final      # BH q over all rows, finalists.json, summary.md

Folds, inner validation slice, grids, Prep, tercile cut-offs and the money statistics are R199's (models/r199models.py,
imported unchanged). The baseline of a variant is every candidate of the same test year under the same exit at the system's
average lots over the same rows (R199 Amendment C); for the exit / strike choice uses it is the fixed exit / strike named
in the row at 1 lot. Signal source: the index; the option is bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HUNT / "r199_ml_signals" / "models"))
import r199models as M  # noqa: E402

CACHE = Path(os.environ.get("R200_OUT", "~/.cache/iraalgo/r200")).expanduser()
DATASET = CACHE / "r51_dataset.parquet"
WORK = CACHE / "r51"
REGISTRY = HERE / "registry.csv"
HOLDOUT_FROM = date(2026, 1, 1)
TEST_YEARS = (2023, 2024, 2025)
INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
BASE_NUM = M.R72_NUMERIC
NEW = ("n_same_today", "n_opp_today", "since_same", "first_same", "ch_atr", "twap_dist", "open_dist", "lead_others",
       "rel_ret15", "nifty_ret15")
EXITS = {"own": "ref_own_2x", "app": "ref_app_2x", "x4": "ref_x4_2x", "x1": "ref_x1_2x", "h30": "ret30",
         "own_i": "ref_own_2x_itm1", "app_i": "ref_app_2x_itm1"}      # _i: the same exit on the 1-ITM (the app's strike)
EXITS_ITM = {"own": "ref_own_2x_itm1", "app": "ref_app_2x_itm1", "x4": "ref_x4_2x_itm1", "x1": "ref_x1_2x_itm1",
             "h30": "ret30_itm1"}
CHOICE = ("own", "x4", "x1", "h15", "h30", "h60")        # "which exit wins": exits on every row (the app's only from Nov 2024)
CHOICE_COL = {"own": "ref_own_2x", "x4": "ref_x4_2x", "x1": "ref_x1_2x", "h15": "ret15", "h30": "ret30", "h60": "ret60"}


# ------------------------------------------------------------------------------------------------ data
def load(path: Path = DATASET) -> pd.DataFrame:
    """The R51 dataset with every row dated 1 Jan 2026 or later dropped (the locked holdout), plus the new features."""
    df = pd.read_parquet(path)
    df["day"] = pd.to_datetime(df.day).dt.date
    df = df[df.day < HOLDOUT_FROM].reset_index(drop=True)
    assert (df.day < HOLDOUT_FROM).all()
    nf = WORK / "newfeat.parquet"
    if nf.exists():
        f = pd.read_parquet(nf)
        f["day"] = pd.to_datetime(f.day).dt.date
        f = f[f.day < HOLDOUT_FROM]
        df = df.merge(f, on=["und", "day", "er", "side"], how="left")
    df["year"] = [d.year for d in df.day]
    return df


def design(df: pd.DataFrame, feats: str) -> tuple[np.ndarray, list]:
    cols = {c: df[c].astype(float).values for c in BASE_NUM}
    for u in INDICES:
        cols[f"idx_{u}"] = (df["und"].astype(str).values == u).astype(float)
    cols["side_call"] = (df["side"].astype(str).values == "C").astype(float)
    if feats in ("new", "new_only"):
        for c in NEW:
            cols[c] = df[c].astype(float).values
    if feats == "new_only":
        keep = list(NEW) + [f"idx_{u}" for u in INDICES] + ["side_call", "f_minute", "f_dte", "f_era", "f_brk_atr",
                                                            "f_breadth5", "f_breadth15"]
        cols = {k: v for k, v in cols.items() if k in keep}
    names = list(cols)
    return np.column_stack([cols[n] for n in names]), names


def make_label(df: pd.DataFrame, lab: str) -> np.ndarray:
    if lab == "y":                                   # the plan's primary: ret30 > 0
        return (df.ret30 > 0).astype(float).values
    if lab == "cost":                                # ret30 clears one more 2% of the premium (a cost-aware bar)
        return (df.ret30_pct > 0.02).astype(float).values
    if lab == "tb":                                  # triple barrier = R51's own -15% / +30% / 30 min on R29, net > 0
        return (df.ref_own_2x > 0).astype(float).values
    if lab == "y60":
        return (df.ret60 > 0).astype(float).values
    if lab == "tbi":                                 # triple barrier on the app's strike: R51's own exit on the 1-ITM, net > 0
        return (df.ref_own_2x_itm1 > 0).astype(float).values
    if lab == "tbx1":                                # triple barrier = R29's X1 (-30%, Rs 1,000 lock, 60 min), net > 0
        return (df.ref_x1_2x > 0).astype(float).values
    if lab == "tbx4":                                # triple barrier = R29's X4 (-40% / 30 min), net > 0
        return (df.ref_x4_2x > 0).astype(float).values
    if lab == "tb200":                               # R51's own exit nets more than Rs 200 (a cost-aware barrier label)
        return (df.ref_own_2x > 200).astype(float).values
    if lab == "r_own":                               # regression target: R51's own-exit net as % of the premium paid
        return (df.ref_own_2x / (df.entry_2x * df.qty)).astype(float).values
    if lab == "r_mfe":                               # regression target: (MFE60 + MAE60) / premium (a path-shape score)
        return ((df.mfe60 + df.mae60) / (df.entry_2x * df.qty)).astype(float).values
    if lab == "itm":                                 # the 1-ITM strike beat the ATM over 30 minutes (per rupee? no: net)
        return (df.ret30_itm1 > df.ret30).astype(float).values
    raise ValueError(lab)


def label_ok(df: pd.DataFrame, lab: str) -> np.ndarray:
    col = {"y": "ret30", "cost": "ret30_pct", "tb": "ref_own_2x", "y60": "ret60", "tbx4": "ref_x4_2x",
           "tb200": "ref_own_2x", "tbi": "ref_own_2x_itm1", "tbx1": "ref_x1_2x", "r_own": "ref_own_2x", "r_mfe": "mae60"}.get(lab)
    if lab == "itm":
        return (df.ret30.notna() & df.ret30_itm1.notna()).values
    return df[col].notna().values


# ------------------------------------------------------------------------------------------------ fitting
def folds(df: pd.DataFrame) -> list:
    cal = M.calendar(df.day)
    out = []
    for f in M.folds(df.day, cal, with_nov=False):
        if f.name in {str(y) for y in TEST_YEARS}:
            out.append(f)
    return out


def fit_scores(df, X, y, ok, model: str) -> dict:
    """Out-of-sample scores of every test row of 2023 / 2024 / 2025 and each fold's tercile cut-off."""
    sc = np.full(len(df), np.nan)
    cuts, params = {}, {}
    for f in folds(df):
        tr = f.train & ok
        d = np.asarray(pd.to_datetime(df.day).values)
        if model == "ENS":
            parts, parts_tr = [], []
            for m in ("M0", "M1", "M2"):
                ft = M.FITTERS[m](X[tr], y[tr], d[tr])
                parts.append(ft.predict(X[f.test]))
                parts_tr.append(ft.predict(X[tr]))
            # rank-average against the training scores (each model's scores become training-quantiles)
            def q(tr_s, s):
                srt = np.sort(tr_s)
                return np.searchsorted(srt, s, side="right") / len(srt)
            s_te = np.mean([q(a, b) for a, b in zip(parts_tr, parts)], axis=0)
            s_tr = np.mean([q(a, a) for a in parts_tr], axis=0)
            params[f.name] = "rank mean of M0, M1, M2"
        elif model == "R1":                          # HGB regressor, fixed grid point, iterations chosen on the inner slice
            from sklearn.ensemble import HistGradientBoostingRegressor
            it, iv = M.inner_split(d[tr])
            Xt, yt = X[tr], y[tr]

            def hgr(n):
                return HistGradientBoostingRegressor(learning_rate=0.05, max_iter=n, max_leaf_nodes=15,
                                                     min_samples_leaf=80, early_stopping=False, random_state=199)
            m = hgr(300).fit(Xt[it], yt[it])
            losses = [float(np.mean((p_ - yt[iv]) ** 2)) for p_ in m.staged_predict(Xt[iv])]
            n = int(np.argmin(losses)) + 1
            m = hgr(n).fit(Xt, yt)
            s_te, s_tr = m.predict(X[f.test]), m.predict(Xt)
            params[f.name] = dict(n_iter=n)
        elif model.startswith("F:"):                 # one feature as the score, its sign chosen by the training AUC
            v = df[model[2:]].astype(float).values
            med = float(np.nanmedian(v[tr]))
            v = np.where(np.isfinite(v), v, med)
            sg = 1.0 if M.fast_auc(y[tr], v[tr]) >= 0.5 else -1.0
            s_te, s_tr = sg * v[f.test], sg * v[tr]
            params[f.name] = dict(sign=sg, fill=med)
        elif model.endswith("_side") or model.endswith("_idx"):   # one model per side / per index, same fitter
            base_m = model.rsplit("_", 1)[0]
            if model.endswith("_side"):
                call = df.side.astype(str).values == "C"
                groups = (("C", call), ("P", ~call))
            else:
                groups = tuple((u, df.und.astype(str).values == u) for u in INDICES)
            s_te = np.full(int(f.test.sum()), np.nan)
            s_tr = np.full(int(tr.sum()), np.nan)
            params[f.name] = {}
            pooled_ft = None
            for sd, msk in groups:
                if not (f.test & msk).any():
                    continue
                if (tr & msk).sum() < 1000:              # too few training rows (e.g. SENSEX before 2023): the pooled model
                    if pooled_ft is None:
                        pooled_ft = M.FITTERS[base_m](X[tr], y[tr], d[tr])
                    s_te[msk[f.test]] = pooled_ft.predict(X[f.test & msk])
                    if (tr & msk).any():
                        s_tr[msk[tr]] = pooled_ft.predict(X[tr & msk])
                    params[f.name][sd] = "pooled (fewer than 1,000 training rows)"
                    continue
                Xg = X.copy()                            # a column with no value in this group's training rows: 0
                Xg[:, np.isnan(X[tr & msk]).all(axis=0)] = 0.0
                ft = M.FITTERS[base_m](Xg[tr & msk], y[tr & msk], d[tr & msk])
                s_te[msk[f.test]] = ft.predict(Xg[f.test & msk])
                s_tr[msk[tr]] = ft.predict(Xg[tr & msk])
                params[f.name][sd] = ft.params
        else:
            ft = M.FITTERS[model](X[tr], y[tr], d[tr])
            s_te, s_tr = ft.predict(X[f.test]), ft.predict(X[tr])
            params[f.name] = ft.params
        sc[f.test] = s_te
        cuts[f.name] = M.tercile_cut(s_tr)
    return dict(scores=sc, cuts=cuts, params=params)


def fit_choice(df, X, model: str = "M1") -> np.ndarray:
    """'Which exit wins': a multi-class HGB (R199's M1 grid point 15 leaves / 80 per leaf, 200 iterations, fixed) on the
    best exit among CHOICE per training row; returns the chosen exit index per test row (-1 elsewhere)."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    nets = np.column_stack([df[CHOICE_COL[e]].astype(float).values for e in CHOICE])
    ok = np.isfinite(nets).all(axis=1)
    best = np.where(ok, np.nanargmax(np.where(np.isfinite(nets), nets, -1e18), axis=1), -1)
    pick = np.full(len(df), -1)
    for f in folds(df):
        tr = f.train & ok
        clf = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=200, max_leaf_nodes=15, min_samples_leaf=80,
                                             early_stopping=False, random_state=199).fit(X[tr], best[tr])
        pick[f.test] = clf.classes_[np.argmax(clf.predict_proba(X[f.test]), axis=1)]
    return pick


# ------------------------------------------------------------------------------------------------ money
def evaluate(df, years_mask: dict, sys_net, base_net, scores=None, y=None, ok=None) -> dict:
    """Per year system - baseline, pooled stats, day-level t, AUC with its day-cluster CI (when a classifier)."""
    out = {}
    per = []
    for yr in TEST_YEARS:
        m = years_mask[yr] & np.isfinite(sys_net) & np.isfinite(base_net)
        out[f"d{yr}"] = round(float(sys_net[m].sum() - base_net[m].sum()), 2) if m.any() else None
        out[f"rows{yr}"] = int(m.sum())
        per.append(m)
    pm = np.logical_or.reduce(per)
    day = df.day.values[pm]
    s, b = M.money_stats(day, sys_net[pm]), M.money_stats(day, base_net[pm])
    t = M.day_t(day, sys_net[pm] - base_net[pm])
    out.update(sys_net=s["net"], sys_pf=s["pf"], sys_dd=s["max_dd"], base_net=b["net"], base_pf=b["pf"], base_dd=b["max_dd"],
               t=t["t"], p=t["p"], days=t["days"], rows=int(pm.sum()))
    out["beats_all3"] = all(out[f"d{yr}"] is not None and out[f"d{yr}"] > 0 for yr in TEST_YEARS)
    out["dd_ok"] = bool(s["max_dd"] <= b["max_dd"])
    return out


def auc_ci(df, scores, y, ok) -> dict:
    m = np.isfinite(scores) & ok
    if not m.any():
        return dict(auc=None, auc_lo=None, auc_hi=None)
    b = M.boot_auc(y[m], scores[m], df.day.values[m], n=1000)
    return dict(auc=b["auc"], auc_lo=b["lo"], auc_hi=b["hi"])


def use_money(df, scores, cuts, use: str, exit_: str) -> tuple:
    """(system net, baseline net) per row for a score use under one exit (NaN outside the test years)."""
    yrs = df.year.values
    sys_n = np.full(len(df), np.nan)
    base_n = np.full(len(df), np.nan)
    col = EXITS[exit_]
    net = df[col].astype(float).values
    for yr in TEST_YEARS:
        m = (yrs == yr) & np.isfinite(scores) & np.isfinite(net)
        if not m.any():
            continue
        cut = cuts[str(yr)]
        if use == "size":
            lots = M.lots_sized(scores[m], cut)
        elif use == "skip":
            lots = M.lots_skip(scores[m], cut)
        elif use == "skip_half":                     # drop the bottom half (cut = training median), the rest 2 lots
            lots = np.where(scores[m] < cuts[f"{yr}_med"], 0.0, 2.0)
        else:
            raise ValueError(use)
        avg = float(lots.mean())
        sys_n[m] = net[m] * lots
        base_n[m] = net[m] * avg
    return sys_n, base_n


# ------------------------------------------------------------------------------------------------ registry
COLS = ["variant_id", "description", "model", "label", "features", "use", "exit", "d2023", "d2024", "d2025", "rows2023",
        "rows2024", "rows2025", "sys_net", "sys_pf", "sys_dd", "base_net", "base_pf", "base_dd", "t", "p", "days", "rows",
        "beats_all3", "dd_ok", "auc", "auc_lo", "auc_hi", "runtime_s"]


def append(rows: list):
    df = pd.DataFrame(rows)
    for c in COLS:
        if c not in df:
            df[c] = None
    df = df[COLS]
    if REGISTRY.exists():
        old = pd.read_csv(REGISTRY)
        df = pd.concat([old, df], ignore_index=True)
    df.to_csv(REGISTRY, index=False)


def done_ids() -> set:
    if not REGISTRY.exists():
        return set()
    return set(pd.read_csv(REGISTRY).variant_id)


def years_mask(df) -> dict:
    return {yr: (df.year.values == yr) for yr in TEST_YEARS}


def run_score_group(df, model: str, lab: str, feats: str, uses=("size", "skip"), exits=("own", "app", "x4", "h30"),
                    tag: str = ""):
    """One fitted score (model, label, features), evaluated under every (use, exit): one registry row each."""
    key = f"{model}_{lab}_{feats}{tag}"
    ids = {f"{key}:{u}:{e}" for u in uses for e in exits}
    if ids <= done_ids():
        return
    t0 = time.time()
    X, names = design(df, feats)
    y = make_label(df, lab)
    ok = label_ok(df, lab)
    pc = WORK / f"pred_{key}.parquet"
    if pc.exists():
        z = pd.read_parquet(pc)
        assert (z.und.values == df.und.values).all() and (z.er.values == df.er.values).all() \
            and (pd.to_datetime(z.day).dt.date.values == df.day.values).all(), "prediction cache rows differ"
        res = dict(scores=z.score.values, cuts=json.loads((WORK / f"cuts_{key}.json").read_text()))
    else:
        res = fit_scores(df, X, y, ok, model)
        pd.DataFrame(dict(und=df.und, day=df.day, er=df.er, side=df.side, score=res["scores"])).to_parquet(pc)
        (WORK / f"cuts_{key}.json").write_text(json.dumps(res["cuts"]))
        (WORK / f"params_{key}.json").write_text(json.dumps(res["params"], default=str))
    sc = res["scores"]
    y_auc = make_label(df, "y")
    reg_ = lab.startswith("r_") or lab == "itm"      # regressions (and the ITM label): AUC is reported against y
    a = auc_ci(df, sc, y_auc if reg_ else y, label_ok(df, "y") if reg_ else ok)
    rt = round(time.time() - t0, 1)
    rows = []
    ym = years_mask(df)
    for u in uses:
        for e in exits:
            s, b = use_money(df, sc, res["cuts"], u, e)
            ev = evaluate(df, ym, s, b)
            rows.append(dict(variant_id=f"{key}:{u}:{e}", description=f"{model} on {lab}, features {feats}{tag}; {u} under {e}",
                             model=model, label=lab, features=feats, use=u, exit=e, runtime_s=rt, **a, **ev))
    append(rows)
    print(key, rt, "s", [(r["use"], r["exit"], r["t"], r["d2023"], r["d2024"], r["d2025"]) for r in rows], flush=True)


def run_choice(df, feats: str, base_exit: str = "own"):
    key = f"CHOICE_M1_{feats}"
    if f"{key}:exit:{base_exit}" in done_ids():
        return
    t0 = time.time()
    X, _ = design(df, feats)
    pick = fit_choice(df, X)
    nets = np.column_stack([df[CHOICE_COL[e]].astype(float).values for e in CHOICE])
    sys_n = np.where(pick >= 0, nets[np.arange(len(df)), np.clip(pick, 0, None)], np.nan)
    base_n = np.where(pick >= 0, df[CHOICE_COL[base_exit]].astype(float).values, np.nan)
    ev = evaluate(df, years_mask(df), sys_n, base_n)
    mix = {CHOICE[k]: int((pick == k).sum()) for k in range(len(CHOICE))}
    append([dict(variant_id=f"{key}:exit:{base_exit}", description=f"which exit wins (multi-class HGB, fixed grid point) "
                 f"over {CHOICE}, features {feats}; baseline every row under {base_exit}; picks {mix}", model="M1-multiclass",
                 label="best_exit", features=feats, use="exit_choice", exit=f"chosen vs {base_exit}",
                 runtime_s=round(time.time() - t0, 1), **ev)])
    print(key, ev, mix, flush=True)


def run_itm(df, model: str, feats: str, exit_: str = "own"):
    """ITM vs ATM per row: the score of 'the 1-ITM beat the ATM over 30 minutes'; above 0.5 buys the 1-ITM. Baseline: the
    app's strike (1-ITM) on every row, 1 lot, same exit."""
    key = f"ITM_{model}_{feats}"
    if f"{key}:strike:{exit_}" in done_ids():
        return
    t0 = time.time()
    X, _ = design(df, feats)
    y = make_label(df, "itm")
    ok = label_ok(df, "itm")
    res = fit_scores(df, X, y, ok, model)
    sc = res["scores"]
    atm = df[EXITS[exit_]].astype(float).values
    itm = df[EXITS_ITM[exit_]].astype(float).values
    test = np.isfinite(sc) & np.isfinite(atm) & np.isfinite(itm)
    sys_n = np.where(test, np.where(sc > 0.5, itm, atm), np.nan)
    base_n = np.where(test, itm, np.nan)
    ev = evaluate(df, years_mask(df), sys_n, base_n)
    a = auc_ci(df, sc, y, ok)
    append([dict(variant_id=f"{key}:strike:{exit_}", description=f"{model} score of 1-ITM beats ATM (30 min); > 0.5 buys "
                 f"1-ITM else ATM; baseline 1-ITM (the app's strike) every row; exit {exit_}; AUC is of the ITM label",
                 model=model, label="itm", features=feats, use="strike_choice", exit=exit_,
                 runtime_s=round(time.time() - t0, 1), **a, **ev)])
    print(key, exit_, ev, flush=True)


GROUPS = {
    "base": [("M0", "y", "base"), ("M1", "y", "base"), ("M2", "y", "base")],
    "new": [("M0", "y", "new"), ("M1", "y", "new"), ("M2", "y", "new")],
    "labels": [("M1", "cost", "new"), ("M1", "tb", "new"), ("M1", "y60", "new"), ("M0", "tb", "new"),
               ("M0", "cost", "new")],
    "ens": [("ENS", "y", "new"), ("ENS", "tb", "new")],
    "tb2": [("M2", "tb", "new"), ("M1", "tb", "base"), ("M1_side", "tb", "new"), ("M1", "tb", "new_only")],
    "tb3": [("M1", "tbx4", "new"), ("M1", "tb200", "new"), ("R1", "r_own", "new"), ("R1", "r_mfe", "new"),
            ("ENS", "tb200", "new")],
    "tb4": [("M1", "tbi", "new"), ("M0", "tbi", "new"), ("M0", "tb", "base"), ("ENS", "tbi", "new")],
    "newonly": [("M1", "y", "new_only"), ("M0", "y", "new_only")],
}


def cmd_run(groups):
    WORK.mkdir(parents=True, exist_ok=True)
    df = load()
    print("rows", len(df), "max day", df.day.max(), flush=True)
    for g in groups:
        if g in GROUPS:
            for model, lab, feats in GROUPS[g]:
                run_score_group(df, model, lab, feats)
        elif g == "m2s5":
            M.SEEDS = (0, 1, 2, 3, 4)
            run_score_group(df, "M2", "y", "new", tag="_s5")
            M.SEEDS = (0, 1, 2)
        elif g == "m2wide":                          # ResMLP 96 wide (R197's class, its width constant set for this run)
            NN = M.NN
            h0 = NN.H
            NN.H = 96
            run_score_group(df, "M2", "y", "new", tag="_w96")
            NN.H = h0
        elif g == "itmexits":                        # cached scores, money on the app's own strike (1-ITM)
            for k in sorted(WORK.glob("pred_*.parquet")):
                key = k.stem[5:]
                if key.startswith("F:"):
                    continue
                hit = None
                for model in ("M0_side", "M1_side", "M0", "M1", "M2", "ENS", "R1"):
                    for lab in ("y60", "y", "cost", "tbx4", "tb200", "tbi", "tb", "r_own", "r_mfe"):
                        for feats in ("new_only", "new", "base"):
                            for tag in ("", "_s5", "_w96"):
                                if key == f"{model}_{lab}_{feats}{tag}":
                                    hit = (model, lab, feats, tag)
                if hit is None:
                    print("skip", key)
                    continue
                run_score_group(df, hit[0], hit[1], hit[2], exits=("own_i", "app_i"), tag=hit[3])
        elif g == "single":                          # simple one-feature scores (is a model needed at all?)
            for c in ("n_same_today", "first_same", "since_same", "ch_atr", "twap_dist", "lead_others", "f_breadth15"):
                run_score_group(df, f"F:{c}", "y", "new")
        elif g == "tb5":
            M.SEEDS = (0, 1, 2, 3, 4)
            run_score_group(df, "M2", "tb", "new", tag="_s5")
            M.SEEDS = (0, 1, 2)
            run_score_group(df, "ENS", "tb", "base")
            run_choice(df, "base", "own")
        elif g == "last":
            NN = M.NN
            h0 = NN.H
            NN.H = 96
            run_score_group(df, "M2", "tb", "new", tag="_w96")
            NN.H = h0
            run_score_group(df, "M1_idx", "tb", "new")
            run_score_group(df, "M1", "tbx1", "new")
        elif g == "split":
            run_score_group(df, "M0_side", "y", "new")
            run_score_group(df, "M1_side", "y", "new")
        elif g == "choice":
            run_choice(df, "new", "own")
            run_choice(df, "new", "h30")
        elif g == "itm":
            run_itm(df, "M1", "new", "own")
            run_itm(df, "M1", "new", "app")
        else:
            print("unknown group", g)


# ------------------------------------------------------------------------------------------------ the end
def bh_all(reg: pd.DataFrame) -> pd.DataFrame:
    p = [None if (isinstance(x, float) and not np.isfinite(x)) or x is None else float(x) for x in reg.p]
    q = M.bh(p)
    reg = reg.copy()
    reg["q"] = q
    return reg


def finalists(reg: pd.DataFrame) -> pd.DataFrame:
    """The plan's rule: q <= 0.10, beats the baseline in all three years, drawdown no worse, ranked by pooled day t."""
    f = reg[(reg.q.astype(float) <= 0.10) & (reg.beats_all3.astype(str) == "True") & (reg.dd_ok.astype(str) == "True")]
    # exact ties in t (skip's difference is 2x size's for the same score, so their t is equal) go to the plan's primary
    # use (sizing) first, then the variant id: deterministic, decided before the cut-off read
    f = f.assign(_u=(f.use != "size").astype(int))
    return f.sort_values(["t", "_u", "variant_id"], ascending=[False, True, True]).drop(columns="_u").head(3)


def load_full_for_holdout(path: Path = DATASET) -> pd.DataFrame:
    """FOR THE HOLDOUT AGENT ONLY (never called by the search): every dataset row, 2026 included, with the new features."""
    df = pd.read_parquet(path)
    df["day"] = pd.to_datetime(df.day).dt.date
    f = pd.read_parquet(WORK / "newfeat.parquet")
    f["day"] = pd.to_datetime(f.day).dt.date
    df = df.merge(f, on=["und", "day", "er", "side"], how="left")
    df["year"] = [d.year for d in df.day]
    return df


def holdout_score(df_full: pd.DataFrame, model: str, label: str, features: str, seeds=(0, 1, 2),
                  test_from: date = HOLDOUT_FROM) -> dict:
    """The finalist recipe, end to end: train on every row before r199models.train_cutoff(calendar, test_from) (the last
    5 trading days before it dropped) with a finite label, score every row dated test_from or later. Labels of the scored
    rows are never read (test_r51 guards it). Returns the scores (NaN on training rows), the tercile cut and the lots."""
    cal = M.calendar(df_full.day)
    cut_day = M.train_cutoff(cal, pd.Timestamp(test_from))
    d = pd.to_datetime(df_full.day).values.astype("datetime64[D]")
    tr = (d < cut_day) & label_ok(df_full, label)
    te = d >= np.datetime64(test_from, "D")
    X, _ = design(df_full, features)
    y = np.where(tr, make_label(df_full, label), np.nan)
    days = np.asarray(pd.to_datetime(df_full.day).values)
    s0 = M.SEEDS
    M.SEEDS = tuple(seeds)
    try:
        if model == "ENS":
            parts_te, parts_tr = [], []
            for m in ("M0", "M1", "M2"):
                ft = M.FITTERS[m](X[tr], y[tr], days[tr])
                parts_te.append(ft.predict(X[te]))
                parts_tr.append(ft.predict(X[tr]))

            def q(tr_s, s_):
                srt = np.sort(tr_s)
                return np.searchsorted(srt, s_, side="right") / len(srt)
            s_te = np.mean([q(a, b) for a, b in zip(parts_tr, parts_te)], axis=0)
            s_tr = np.mean([q(a, a) for a in parts_tr], axis=0)
        else:
            ft = M.FITTERS[model](X[tr], y[tr], days[tr])
            s_te, s_tr = ft.predict(X[te]), ft.predict(X[tr])
    finally:
        M.SEEDS = s0
    cut = M.tercile_cut(s_tr)
    sc = np.full(len(df_full), np.nan)
    sc[te] = s_te
    return dict(scores=sc, cut=cut, train_rows=int(tr.sum()), test_rows=int(te.sum()), cutoff=str(cut_day),
                lots_size=np.where(te, M.lots_sized(np.nan_to_num(sc, nan=np.inf), cut), np.nan),
                lots_skip=np.where(te, M.lots_skip(np.nan_to_num(sc, nan=np.inf), cut), np.nan))


def recipe(r) -> dict:
    """Everything a holdout agent needs to retrain on rows up to 31 Dec 2025 (less the embargo) and score 2026."""
    X, names = None, None
    return dict(
        how=("df = r51search.load_full_for_holdout(); res = r51search.holdout_score(df, model, label, features"
             + (", seeds=(0, 1, 2, 3, 4)" if str(r.variant_id).split(":")[0].endswith("_s5") else "") + "); lots = "
             "res['lots_size'] (use size) or res['lots_skip'] (use skip); system net = df[exit_column] x lots; baseline = "
             "df[exit_column] x the mean of lots over the 2026 rows with a finite exit_column; day-level t, max DD and the "
             "pass bar as PREREG.md (r199models.money_stats / day_t)"),
        variant_id=r.variant_id, model=r.model, label=r.label, features=r.features, use=r.use, exit=r.exit,
        exit_column=EXITS.get(str(r.exit)), feature_columns="r51search.design(df, features) (names listed below)",
        label_rule="r51search.make_label(df, label)",
        train="every dataset row with day < r199models.train_cutoff(calendar of the R51 rows' days, 2026-01-01) "
              "(the last 5 trading days of 2025 dropped) and a finite label; r199models.FITTERS[model] (its fixed grid "
              "and inner validation slice = last 20% of the training days) on those rows; ENS = the mean of M0, M1, M2 "
              "scores, each mapped to its own training-score quantile",
        cut="r199models.tercile_cut(scores of the fitted model on its own training rows)",
        lots={"size": "score < cut: 1 lot, else 2", "skip": "score < cut: 0 lots, else 2"}.get(str(r.use), str(r.use)),
        baseline="every 2026 row with a net under the exit, at the system's average lots over those rows",
        score_rows="every dataset row dated 1 Jan - 13 Nov 2026 (the holdout), the label never read before scoring",
        seeds="M2: seeds (0, 1, 2) unless the id ends in _s5 (0..4)",
        walk_forward=dict(d2023=r.d2023, d2024=r.d2024, d2025=r.d2025, t=r.t, q=r.q, sys_net=r.sys_net,
                          base_net=r.base_net, sys_dd=r.sys_dd, base_dd=r.base_dd))


def cmd_final():
    reg = pd.read_csv(REGISTRY)
    reg = bh_all(reg)
    reg.to_csv(REGISTRY, index=False)
    fin = finalists(reg)
    df = load()
    out = []
    for r in fin.itertuples(index=False):
        x = recipe(r)
        x["feature_names"] = design(df.head(50), r.features)[1]
        out.append(x)
    (HERE / "finalists.json").write_text(json.dumps(dict(
        arm="R51 Donchian 20", rule="PREREG.md Finalists: BH q <= 0.10 over all registry rows, beats the baseline in "
        "2023, 2024 and 2025, pooled max DD no worse than the baseline, ranked by pooled day-level t; at most 3",
        registry_rows=int(len(reg)), finalists=out,
        note="none passed the rule" if not out else ""), indent=1, default=str))
    print("rows", len(reg), "finalists", len(out))
    write_summary(reg, fin, df)
    return reg, fin


def _md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join("" if (isinstance(v, float) and not np.isfinite(v)) else str(v) for v in r) + " |")
    return "\n".join(lines)


def breakdowns(reg: pd.DataFrame, df: pd.DataFrame, n: int = 3) -> str:
    """Per index / side split of the system-minus-baseline of the top n score rows by t (from the cached scores)."""
    out = []
    rows = reg[reg.use.isin(["size"])].sort_values("t", ascending=False).head(n)
    for r in rows.itertuples(index=False):
        key = r.variant_id.split(":size:")[0]
        pc = WORK / f"pred_{key}.parquet"
        if not pc.exists():
            continue
        sc = pd.read_parquet(pc).score.values
        cuts = json.loads((WORK / f"cuts_{key}.json").read_text())
        s, b = use_money(df, sc, cuts, "size", r.exit)
        d = pd.DataFrame(dict(und=df.und, side=df.side, year=df.year, diff=s - b)).dropna()
        tab = d.pivot_table(index="und", columns="year", values="diff", aggfunc="sum").round(0)
        tab["side C"] = d[d.side == "C"].groupby("und")["diff"].sum().round(0)
        tab["side P"] = d[d.side == "P"].groupby("und")["diff"].sum().round(0)
        tab = tab.reset_index()
        out.append(f"### {r.variant_id} (t {r.t})\n\n" + _md(tab))
    return "\n\n".join(out)


def write_summary(reg: pd.DataFrame, fin: pd.DataFrame, df: pd.DataFrame):
    show = ["variant_id", "d2023", "d2024", "d2025", "sys_net", "base_net", "sys_dd", "base_dd", "t", "q", "auc",
            "auc_lo", "auc_hi"]
    top = reg.sort_values("t", ascending=False).head(10)[show]
    n_q = int((reg.q.astype(float) <= 0.10).sum())
    n_all3 = int((reg.beats_all3.astype(str) == "True").sum())
    base = reg[reg.variant_id.str.startswith(("M0_y_base", "M1_y_base", "M2_y_base")) & (reg.use == "size")]
    yrs = df.groupby("year").size().to_dict()
    txt = f"""# R200 R51 Donchian 20: overnight search summary (walk-forward 2023 / 2024 / 2025 only)

Research only; nothing in the app changes. Signal source: the index (R51's single-index Donchian-20 break); only the
option is bought. Data: `~/.cache/iraalgo/r200/r51_dataset.parquet` (PREREG Amendment D; `data_report.md`); the search
read only rows dated up to 31 Dec 2025 ({len(df)} rows; per year {yrs}). Every variant is a row of `registry.csv`
({len(reg)} rows), nothing deleted. Money is a sum over raw, overlapping candidates at 2x cost (a ranking test, not an
account); system minus baseline at the same total lots (R199 Amendment C). Exits: `own` = R51's own -15% / +30% / 30
minutes on R29's engine (every year); `app` = R198's APP engine for R51 (from 20 Nov 2024 only, so it has no 2023 and can
never meet "beats the baseline in all three years"); `x4` = R29's X4; `h30` = sold at +30 minutes.

## The count

- Rows: {len(reg)}. BH q over all of them (one-sided day-level t p values): {n_q} rows with q <= 0.10.
- Rows beating their baseline in all three test years: {n_all3}.
- Finalists by the plan's rule (q <= 0.10, all three years, DD no worse, ranked by t): {len(fin)}.

## Top 10 by pooled day-level t

{_md(top.round(4))}

## The plan's three models on the primary label (y = ret30 > 0), R199 features, sizing use

{_md(base[show].round(4))}

## Finalists

{"None. No row met all of the plan's finalist rules; that is the result." if not len(fin) else _md(fin[show].round(4))}

See `finalists.json` for exact recipes.

## Reading (written at the cut-off, before any 2026 row was read)

- **Everything loses in absolute terms.** Every raw R51 break bought at 2x cost loses money under every exit (the top
  row's baseline: -Rs 40.4 lakh over 25,349 test rows on 742 days, about -Rs 160 a break at its average lots), and so does
  every sized or skipped system. "Beats the baseline" means "loses less at the same total
  lots". Raw breaks overlap heavily (a trend gives a break on bar after bar), so these totals are a ranking test, not an
  account; the app's own walk (one position a side, 2 a side a day, the R151 picker) was not applied.
- **What carried it: the label, not the network.** Training on the arm's own exit outcome (triple barrier `tb` = R51's
  own -15% / +30% / 30 minutes on R29, net > 0) beat training on the plan's primary y (ret30 > 0) for every model: M0
  4.43 - 4.47, M1 5.00, M2 3.80, ENS 4.67, and a regression on the same net (R1) 4.12, against 1.42 - 3.56 on y. AUCs stay
  small (0.513 - 0.528 against y; lower 95% bounds 0.502 - 0.517), so this is a weak ranking that pays mostly through sizing.
- **The new features helped a little and passed the scramble test;** alone (`new_only`, or one feature as the score)
  they do not carry it: every single-feature score has |t| < 2.4, and n_same_today's sign flipped out of sample (t -2.38).
- **Not robust to every knob:** the 5-seed ResMLP on y fell to t 1.0 (3 seeds 2.56); per-side models fell to t 0.9 - 2.0, per-index
  HGB on tb to 2.54, the 96-wide ResMLP on tb to 2.41, and tb on X1's barriers to 1.85;
  the ITM-vs-ATM strike choice lost to always buying the app's 1-ITM (t -2.2); "which exit wins" beat its fixed exit in all
  three years (t 2.87 / 2.62) but ranks below the tb scores.
- **The app's exit cannot be a finalist here:** R198's APP engine starts 20 Nov 2024, so it has no 2023 test year (the
  plan's rule 2). Under it the same tb scores still beat the baseline in Nov - Dec 2024 and 2025 (M1_tb_new t 3.87).
- **Skip and size are one test:** for the same score the skip difference is exactly twice the sizing difference, so their
  t is equal; both are rows (BH counts both), ties broken to the plan's primary use (sizing) first.
- Finalists are therefore leads under R51's own exit on R29's engine (a named exit, close to but not the app's V5), and a
  pass on 2026 would still need the app's exit and the app's walk checked before any shadow switch.

## Where the top rows' gain comes from (system minus baseline, Rs, pooled 2023 - 2025, by index and side)

{breakdowns(reg, df)}
"""
    (HERE / "summary.md").write_text(txt)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "run":
        cmd_run(a[1:])
    elif a and a[0] == "final":
        cmd_final()
    else:
        sys.exit(__doc__)
