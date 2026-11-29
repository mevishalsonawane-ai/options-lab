"""R200 Liquidity 15+5 search engine (PREREG.md, frozen). Walk-forward test years 2023 / 2024 / 2025, each trained only on
rows before it with R199's 5-trading-day embargo (r199models.train_cutoff); no row dated 2026 or later is ever loaded
(r200load). Every variant run appends one row per exit to registry.csv (append only).

Money: R199's convention. Every candidate is a row, 1-lot net at 2x cost x its lots; the baseline is every candidate of
that test year at the system's average lots under the same exit (so a score only moves lots between candidates). For an
exit choice the system takes the chosen exit's net (1 lot) and the baseline is the app29 exit (1 lot); for ITM / ATM
the baseline is ATM under the same hold.

Entry point: `python r200run.py <group>` (see GROUPS) or `python r200run.py one <variant id>`; finalists.json names
the variant id. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "research" / "hunt" / "r199_ml_signals" / "models"))
import r199models as M  # noqa: E402  (folds, prep, AUC, money; imported unchanged)
import r200feat as FT  # noqa: E402
import r200load as LD  # noqa: E402

NN = M.NN
TEST_YEARS = (2023, 2024, 2025)
REGISTRY = HERE / "registry.csv"
OOS_DIR = LD.CACHE / "oos"
COLS = ["variant_id", "description", "model", "label", "features", "use", "exit",
        "d2023", "d2024", "d2025", "rows",
        "sys_net", "sys_pf", "sys_dd", "base_net", "base_pf", "base_dd", "diff", "day_t", "p_one_sided", "days",
        "auc", "auc_lo", "auc_hi", "runtime_s", "run_utc"]
EXIT_COLS = {"app29": "app29_net_2x", "app": "app_net_2x", "x4": "x4_net_2x", "x1": "x1_net_2x",
             "hold15": "ret15", "hold30": "ret30", "hold60": "ret60"}
CHOICE_EXITS = ("app29", "x4", "x1", "hold15", "hold30", "hold60")

# ------------------------------------------------------------------------------------------------ feature sets
BASE = list(M.LIQ_FEATURES)
IDS = ["idx_NIFTY", "idx_BANKNIFTY", "idx_FINNIFTY", "idx_MIDCPNIFTY", "idx_SENSEX", "side"]
FSETS = {
    "F0": BASE + IDS,                                   # R199's inputs
    "F1": BASE + list(FT.NEW_ALL) + IDS,                # R199's + tonight's
    "F2": ["opp_wick", "strad_vs_0920", "break_atr", "sweep_atr", "target_atr", "no_target", "level_age",
           "level_tests", "vix_regime", "minute_of_day", "book_minutes", "dte", "fk_park30", "breadth15"] + IDS,
    "F3": list(FT.NEW_ALL) + ["book_minutes"] + IDS,    # tonight's only
    "FW": ["opp_wick", "strad_vs_0920"],                # R197's two leads
}
CHAIN = {"oi_chg15_own", "oi_chg15_opp", "oi_chg30_own", "oi_chg30_opp", "pcr3", "opt_vol5_lots"}
FSETS["F5"] = [f for f in FSETS["F0"] if f not in CHAIN]                     # R199's inputs without the option chain
FSETS["F6"] = [f for f in FSETS["F1"] if f not in CHAIN]                     # + tonight's, without the option chain
FSETS["F7"] = FSETS["F1"] + list(FT.NEW_OI)                                    # + OI build-up at the level's strike
FSETS["FO"] = list(FT.NEW_OI) + ["book_minutes"] + IDS                         # the level-strike OI alone


def matrix(df: pd.DataFrame, feats: list) -> np.ndarray:
    cols = []
    for f in feats:
        if f.startswith("idx_"):
            cols.append((df["und"].astype(str).values == f[4:]).astype(float))
        else:
            cols.append(df[f].astype(float).values)
    return np.column_stack(cols)


# ------------------------------------------------------------------------------------------------ labels
def make_label(df: pd.DataFrame, name: str) -> tuple[np.ndarray, bool]:
    """(label, is_binary). Rows with an unknown label are NaN (dropped from fitting only)."""
    r30, prem = df["ret30"].astype(float).values, (df["entry_2x"] * df["qty"]).astype(float).values
    app = df["app29_net_2x"].astype(float).values
    if name == "y":
        return df["y"].astype(float).values, True
    if name in ("x4_pos", "x1_pos"):
        x = df[f"{name[:2]}_net_2x"].astype(float).values
        return np.where(np.isfinite(x), (x > 0).astype(float), np.nan), True
    if name == "app29_pos":
        return np.where(np.isfinite(app), (app > 0).astype(float), np.nan), True
    if name == "ret30_cost10":                               # beats 10% of the premium paid, net
        return np.where(np.isfinite(r30), (r30 > 0.10 * prem).astype(float), np.nan), True
    if name == "app29_cost":                                 # app exit beats Rs 250 a lot net (a cost-aware margin)
        return np.where(np.isfinite(app), (app > 250).astype(float), np.nan), True
    if name == "tb20":
        # Triple barrier on the option, 60 minutes, +20% / -20% (order inside the hour unknown in the data:
        # touched +20 and never -20 -> 1; touched -20 and never +20 -> 0; both or neither -> the 60-minute sign).
        mfe, mae, r60 = (df[c].astype(float).values for c in ("mfe60", "mae60", "ret60"))
        up, dn = mfe >= 0.20, mae <= -0.20
        lab = np.where(up & ~dn, 1.0, np.where(dn & ~up, 0.0, (r60 > 0).astype(float)))
        return np.where(np.isfinite(mfe) & np.isfinite(mae), lab, np.nan), True
    if name == "mfe60":
        return df["mfe60"].astype(float).values, False
    if name == "app29_reg":
        q = np.nanquantile(app, [0.02, 0.98])
        return np.clip(app, q[0], q[1]), False
    if name == "mfe_mae":                                    # reward / risk of the hour
        return (df["mfe60"] + df["mae60"]).astype(float).values, False
    raise ValueError(name)


# ------------------------------------------------------------------------------------------------ models
def _pct(train_scores, s):
    a = np.sort(np.asarray(train_scores, float))
    return np.searchsorted(a, s, side="right") / max(len(a), 1)


def fit_lr(X, y, days, binary=True, grid=(0.003, 0.01, 0.03)):
    from sklearn.linear_model import LogisticRegression, Ridge
    it, iv = M.inner_split(days)
    best = None
    for C in grid:
        pr = M.Prep().fit(X[it])
        if binary:
            m = LogisticRegression(C=C, max_iter=3000).fit(pr.transform(X[it]), y[it])
            sc = M.fast_auc(y[iv], m.predict_proba(pr.transform(X[iv]))[:, 1])
        else:
            m = Ridge(alpha=1.0 / C).fit(pr.transform(X[it]), y[it])
            sc = -np.mean((m.predict(pr.transform(X[iv])) - y[iv]) ** 2)
        if best is None or sc > best[0]:
            best = (sc, C)
    pr = M.Prep().fit(X)
    C = best[1]
    if binary:
        m = LogisticRegression(C=C, max_iter=3000).fit(pr.transform(X), y)
        return lambda Z: m.predict_proba(pr.transform(Z))[:, 1]
    m = Ridge(alpha=1.0 / C).fit(pr.transform(X), y)
    return lambda Z: m.predict(pr.transform(Z))


def fit_hgb(X, y, days, binary=True, grid=(2, 3)):
    from sklearn.ensemble import HistGradientBoostingClassifier as HC, HistGradientBoostingRegressor as HR
    it, iv = M.inner_split(days)
    mk = lambda depth, n: (HC if binary else HR)(learning_rate=0.05, max_iter=n, max_depth=depth, max_leaf_nodes=7,
                                                 min_samples_leaf=60, l2_regularization=1.0, early_stopping=False,
                                                 random_state=200)
    best = None
    for depth in grid:
        m = mk(depth, 300).fit(X[it], y[it])
        stage = m.staged_predict_proba(X[iv]) if binary else m.staged_predict(X[iv])
        for k, p in enumerate(stage):
            loss = M.logloss(y[iv], p[:, 1]) if binary else float(np.mean((p - y[iv]) ** 2))
            if best is None or loss < best[0]:
                best = (loss, depth, k + 1)
    m = mk(best[1], best[2]).fit(X, y)
    return (lambda Z: m.predict_proba(Z)[:, 1]) if binary else (lambda Z: m.predict(Z))


def fit_mlp(X, y, days, binary=True, hidden=24, seeds=(0, 1, 2, 3, 4), grid=(1e-3, 1e-2)):
    """R197's ResMLP at `hidden` units (its module width set before each net is built), strong L2, 5 seeds averaged.
    Early stopping on the inner validation slice, then each seed retrained on the whole fold for its best epochs."""
    if not binary:
        raise ValueError("the ResMLP is a classifier (BCE)")
    old = NN.H
    NN.H = hidden
    try:
        it, iv = M.inner_split(days)
        pr = M.Prep().fit(X[it])
        Zt, Zv = pr.transform(X[it]), pr.transform(X[iv])
        best = None
        for l2 in grid:
            nets = [NN.ResMLP(Zt.shape[1], seed=s, l2=l2).fit(Zt, y[it], Zv, y[iv], epochs=200, batch=64, patience=20)
                    for s in seeds]
            a = M.fast_auc(y[iv], NN.Ensemble(nets).predict(Zv))
            if best is None or a > best[0]:
                best = (a, l2, [int(getattr(n, "best_epoch", 0)) + 1 for n in nets])
        prf = M.Prep().fit(X)
        Z = prf.transform(X)
        nets = [M._mlp_fixed(Z, y, Z.shape[1], s, best[1], e) for s, e in zip(seeds, best[2])]
    finally:
        NN.H = old
    ens = NN.Ensemble(nets)
    return lambda Q: ens.predict(prf.transform(Q))


def fit_ens(X, y, days, binary=True):
    """Rank-average of LR, HGB and the ResMLP (each score turned into its percentile among its own training scores)."""
    fs = [fit_lr(X, y, days, binary), fit_hgb(X, y, days, binary)] + ([fit_mlp(X, y, days, binary)] if binary else [])
    trs = [f(X) for f in fs]
    return lambda Z: np.mean([_pct(tr, f(Z)) for f, tr in zip(fs, trs)], axis=0)


def fit_lrsel(X, y, days, binary=True, min_dev=0.03):
    """Walk-forward feature selection then LR: keep the columns whose training-fold univariate AUC is >= 0.5 + min_dev
    or <= 0.5 - min_dev (binary labels; missing rows ignored), then fit_lr on those. Uses training rows only."""
    keep = []
    yb = y if binary else (y > np.nanmedian(y)).astype(float)
    for j in range(X.shape[1]):
        ok = np.isfinite(X[:, j])
        if ok.sum() < 100 or np.nanstd(X[ok, j]) == 0:
            continue
        a = M.fast_auc(yb[ok], X[ok, j])
        if np.isfinite(a) and abs(a - 0.5) >= min_dev:
            keep.append(j)
    if not keep:
        return lambda Z: np.zeros(len(Z))
    f = fit_lr(X[:, keep], y, days, binary)
    return lambda Z: f(Z[:, keep])


def fit_lr_decay(X, y, days, binary=True, half_life_days=365.0):
    """LR (C fixed at 0.01) with sample weights halving every `half_life_days` back from the fold's last training day."""
    from sklearn.linear_model import LogisticRegression
    d = pd.to_datetime(pd.Series(days)).values
    age = (d.max() - d) / np.timedelta64(1, "D")
    w = 0.5 ** (age / half_life_days)
    pr = M.Prep().fit(X)
    m = LogisticRegression(C=0.01, max_iter=3000).fit(pr.transform(X), y, sample_weight=w / w.mean())
    return lambda Z: m.predict_proba(pr.transform(Z))[:, 1]


def fit_by_side(X, y, days, binary=True, side_col=-1):
    """Separate fit_lr per side (the last column of the matrix is side, +1 / -1)."""
    fs = {}
    for sd in (-1.0, 1.0):
        k = X[:, side_col] == sd
        fs[sd] = fit_lr(X[k], y[k], days[k], binary)
    def f(Z):
        out = np.full(len(Z), np.nan)
        for sd, g in fs.items():
            k = Z[:, side_col] == sd
            if k.any():
                out[k] = g(Z[k])
        return out
    return f


def fit_ens2(X, y, days, binary=True):
    fs = [fit_lr(X, y, days, binary), fit_hgb(X, y, days, binary)]
    trs = [f(X) for f in fs]
    return lambda Z: np.mean([_pct(tr, f(Z)) for f, tr in zip(fs, trs)], axis=0)


FIT = {"lr_c001": lambda *a, **k: fit_lr(*a, grid=(0.001,), **k), "lr_c1": lambda *a, **k: fit_lr(*a, grid=(0.1, 0.3, 1.0), **k),
       "lr_decay": fit_lr_decay, "lr_side": fit_by_side, "hgb1": lambda *a, **k: fit_hgb(*a, grid=(1,), **k),
       "ens2": fit_ens2, "lrsel": fit_lrsel, "lr": fit_lr, "hgb": fit_hgb, "mlp": fit_mlp, "mlp16": lambda *a, **k: fit_mlp(*a, hidden=16, **k),
       "mlp32": lambda *a, **k: fit_mlp(*a, hidden=32, **k), "ens": fit_ens}


# ------------------------------------------------------------------------------------------------ folds
def year_folds(df: pd.DataFrame) -> list:
    """[(year, train mask, test mask)] with R199's embargo; the calendar is the loaded (pre-2026) days."""
    days = pd.to_datetime(df["day"]).values.astype("datetime64[D]")
    cal = np.unique(days)
    out = []
    for y in TEST_YEARS:
        cut = M.train_cutoff(cal, pd.Timestamp(f"{y}-01-01"))
        a, b = np.datetime64(f"{y}-01-01"), np.datetime64(f"{y}-12-31")
        out.append((y, days < cut, (days >= a) & (days <= b)))
    return out


# ------------------------------------------------------------------------------------------------ evaluation
def evaluate(df, lots_by_year: dict, exit_name: str, sys_net=None, base_net=None) -> dict:
    """Per-year and pooled system vs baseline. lots_by_year: {year: (test mask, lots)} for a sizing / skip use. For a
    choice use, sys_net / base_net give per-row 1-lot nets (and lots are 1)."""
    parts, per = [], {}
    day = pd.to_datetime(df["day"]).values
    for y, (mask, lots) in lots_by_year.items():
        if sys_net is None:
            net = df[EXIT_COLS[exit_name]].astype(float).values[mask]
            r = M.sized_vs_base(day[mask], net, lots)
        else:
            s, b = sys_net[mask], base_net[mask]
            ok = np.isfinite(s) & np.isfinite(b)
            dd = day[mask][ok]
            r = dict(rows=int(ok.sum()), _day=dd, _sized=s[ok], _base=b[ok]) if ok.any() else dict(rows=0)
            if ok.any():
                r["diff"] = float(s[ok].sum() - b[ok].sum())
        per[y] = r.get("diff", np.nan) if r.get("rows") else np.nan
        parts.append(r)
    pool = M.pooled(parts)
    return dict(per=per, pool=pool)


def reg_row(v: dict, ev: dict, exit_name: str, auc: dict | None, runtime: float) -> dict:
    p = ev["pool"]
    row = dict(variant_id=v["id"], description=v["desc"], model=v.get("model", "-"), label=v.get("label", "-"),
               features=v.get("feats", "-"), use=v["use"], exit=exit_name,
               d2023=ev["per"].get(2023), d2024=ev["per"].get(2024), d2025=ev["per"].get(2025), rows=p.get("rows", 0))
    if p.get("rows"):
        row.update(sys_net=p["sized"]["net"], sys_pf=p["sized"]["pf"], sys_dd=p["sized"]["max_dd"],
                   base_net=p["base"]["net"], base_pf=p["base"]["pf"], base_dd=p["base"]["max_dd"], diff=p["diff"],
                   day_t=p["t"]["t"], p_one_sided=p["t"]["p"], days=p["t"]["days"])
    if auc:
        row.update(auc=auc["auc"], auc_lo=auc["lo"], auc_hi=auc["hi"])
    row.update(runtime_s=round(runtime, 1), run_utc=pd.Timestamp.now("UTC").strftime("%Y-%m-%d %H:%M"))
    return row


def append(rows: list):
    new = not REGISTRY.exists()
    with open(REGISTRY, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None or (isinstance(r.get(k), float) and not np.isfinite(r.get(k)))
                            else (round(r[k], 4) if isinstance(r[k], float) else r[k])) for k in COLS})


def done_ids() -> set:
    if not REGISTRY.exists():
        return set()
    return set(pd.read_csv(REGISTRY)["variant_id"].astype(str))


# ------------------------------------------------------------------------------------------------ variant kinds
def run_score(df, v) -> list:
    """A learned score used to size (1 lot on the weakest training-fold third, else 2) or to skip that third."""
    t0 = time.time()
    feats = FSETS[v["feats"]] if isinstance(v["feats"], str) else v["feats"]
    X = matrix(df, feats)
    lab, binary = make_label(df, v["label"])
    days = pd.to_datetime(df["day"]).values
    oos = np.full(len(df), np.nan)
    lots = {}
    for y, tr, te in year_folds(df):
        trl = tr & np.isfinite(lab)
        f = FIT[v["model"]](X[trl], lab[trl], days[trl], binary=binary)
        s_tr, s_te = f(X[trl]), f(X[te])
        cut = float(np.quantile(s_tr, 1.0 / 3.0))
        oos[te] = s_te
        lots[y] = (te, (np.where(s_te < cut, 0.0, 2.0) if v["use"] == "skip" else np.where(s_te < cut, 1.0, 2.0)))
    OOS_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"score": oos}).to_parquet(OOS_DIR / f"{v['id']}.parquet")
    test_any = np.isfinite(oos)
    ylab = lab if binary else (df["app29_net_2x"].astype(float).values > 0).astype(float)
    ok = test_any & np.isfinite(ylab)
    auc = M.boot_auc(ylab[ok], oos[ok], days[ok], n=1000)
    rt = time.time() - t0
    return [reg_row(v, evaluate(df, lots, e), e, auc, rt) for e in v.get("exits", ("app29", "app"))]


def unit_key(df, unit: str) -> np.ndarray:
    if unit == "book":
        return df["book"].astype(str).values
    if unit == "und":
        return df["und"].astype(str).values
    if unit == "book_side":
        return (df["book"].astype(str) + "_" + df["side"].astype(str)).values
    if unit == "book_half":
        return (df["book"].astype(str) + "_" + np.where(df["minute_of_day"] < 180, "am", "pm")).values
    if unit == "side":
        return df["side"].astype(str).values
    raise ValueError(unit)


def run_books(df, v) -> list:
    """Book selection learned walk-forward: keep a unit (book, index, ...) when its earlier-years mean app29 net at 2x
    is > 0 (rule 'mean') or its t > 1 ('t1'); units with fewer than `min_n` training rows are kept. Skip or size."""
    t0 = time.time()
    key = unit_key(df, v["unit"])
    net_fit = df[EXIT_COLS[v.get("fit_exit", "app29")]].astype(float).values
    lots = {}
    for y, tr, te in year_folds(df):
        keep = {}
        for k in np.unique(key):
            x = net_fit[tr & (key == k) & np.isfinite(net_fit)]
            if len(x) < v.get("min_n", 30):
                keep[k] = True
            elif v["rule"] == "mean":
                keep[k] = x.mean() > 0
            else:
                keep[k] = x.mean() / (x.std(ddof=1) / np.sqrt(len(x))) > 1.0
        good = np.array([keep[k] for k in key[te]])
        lots[y] = (te, np.where(good, 2.0, 0.0 if v["use"] == "skip" else 1.0))
    rt = time.time() - t0
    return [reg_row(v, evaluate(df, lots, e), e, None, rt) for e in v.get("exits", ("app29", "app"))]


def run_exit_choice(df, v) -> list:
    """Per-trade exit choice over CHOICE_EXITS. 'fixed': the one exit with the best training mean; 'book': the best per
    book on training rows; 'reg': per exit a regression of (its net - app29's) on the features, take the best predicted
    (app29 unless one is predicted above it); 'clf': multinomial logistic on the winning exit. Baseline: app29."""
    t0 = time.time()
    nets = np.column_stack([df[EXIT_COLS[e]].astype(float).values for e in CHOICE_EXITS])
    base = nets[:, 0]
    sysn = np.full(len(df), np.nan)
    feats = FSETS.get(v.get("feats", "F0"), FSETS["F0"])
    X = matrix(df, feats)
    days = pd.to_datetime(df["day"]).values
    ok_all = np.isfinite(nets).all(axis=1)
    folds_lots = {}
    for y, tr, te in year_folds(df):
        trk = tr & ok_all
        if v["how"] == "fixed":
            j = np.full(te.sum(), int(np.argmax(nets[trk].mean(axis=0))))
        elif v["how"] == "book":
            bk = df["book"].astype(str).values
            best = {b: int(np.argmax(nets[trk & (bk == b)].mean(axis=0))) if (trk & (bk == b)).sum() >= 30 else 0
                    for b in np.unique(bk)}
            j = np.array([best[b] for b in bk[te]])
        elif v["how"] == "reg":
            preds = [np.zeros(te.sum())]
            for k in range(1, nets.shape[1]):
                f = FIT[v["model"]](X[trk], nets[trk, k] - base[trk], days[trk], binary=False)
                preds.append(f(X[te]))
            P = np.column_stack(preds)
            j = np.argmax(P, axis=1)
        elif v["how"] == "clf":
            from sklearn.linear_model import LogisticRegression
            win = np.argmax(nets[trk], axis=1)
            pr = M.Prep().fit(X[trk])
            m = LogisticRegression(C=0.01, max_iter=3000).fit(pr.transform(X[trk]), win)
            proba = m.predict_proba(pr.transform(X[te]))
            j = np.asarray(m.classes_)[np.argmax(proba, axis=1)]
        else:
            raise ValueError(v["how"])
        sysn[te] = nets[te][np.arange(te.sum()), j]
        folds_lots[y] = (te, None)
    rt = time.time() - t0
    ev = evaluate(df, folds_lots, "choice", sys_net=sysn, base_net=base)
    return [reg_row(v, ev, "choice{" + ",".join(CHOICE_EXITS) + "} vs app29", None, rt)]


def run_itm(df, v) -> list:
    """ITM vs ATM per trade under a fixed hold: 'always' buys 1-ITM; 'lr' buys 1-ITM when a logistic on the features
    predicts ITM's net beats ATM's. Baseline: ATM under the same hold, 1 lot."""
    t0 = time.time()
    h = v["hold"]
    atm, itm = df[f"ret{h}"].astype(float).values, df[f"ret{h}_itm1"].astype(float).values
    sysn = np.full(len(df), np.nan)
    X = matrix(df, FSETS.get(v.get("feats", "F0"), FSETS["F0"]))
    days = pd.to_datetime(df["day"]).values
    lab = np.where(np.isfinite(atm) & np.isfinite(itm), (itm > atm).astype(float), np.nan)
    fl = {}
    for y, tr, te in year_folds(df):
        if v["how"] == "always":
            pick = np.ones(te.sum(), bool)
        else:
            trl = tr & np.isfinite(lab)
            f = FIT[v["model"]](X[trl], lab[trl], days[trl], binary=True)
            pick = f(X[te]) > 0.5
        sysn[te] = np.where(pick, itm[te], atm[te])
        fl[y] = (te, None)
    rt = time.time() - t0
    return [reg_row(v, evaluate(df, fl, "x", sys_net=sysn, base_net=atm), f"hold{h} itm-vs-atm", None, rt)]


def run_delay(df, v) -> list:
    """Entry delay: wait d minutes after the entry row, then hold 30 (close-to-close on the lake's option prices, x qty;
    charges cancel to first order). 'fixed': always delay d; 'lr': delay when an LR predicts the delayed move beats the
    immediate one. Baseline: the immediate entry on the same prices."""
    t0 = time.time()
    d = v["delay"]
    imm, dl = df["raw_d0"].astype(float).values, df[f"raw_d{d}"].astype(float).values
    sysn = np.full(len(df), np.nan)
    X = matrix(df, FSETS.get(v.get("feats", "F0"), FSETS["F0"]))
    days = pd.to_datetime(df["day"]).values
    lab = np.where(np.isfinite(imm) & np.isfinite(dl), (dl > imm).astype(float), np.nan)
    fl = {}
    for y, tr, te in year_folds(df):
        if v["how"] == "fixed":
            pick = np.ones(te.sum(), bool)
        else:
            trl = tr & np.isfinite(lab)
            f = FIT[v["model"]](X[trl], lab[trl], days[trl], binary=True)
            pick = f(X[te]) > 0.5
        sysn[te] = np.where(pick, dl[te], imm[te])
        fl[y] = (te, None)
    rt = time.time() - t0
    return [reg_row(v, evaluate(df, fl, "x", sys_net=sysn, base_net=imm), f"hold30 c2c delay{d} vs immediate", None, rt)]


KINDS = {"delay": run_delay, "score": run_score, "books": run_books, "exit": run_exit_choice, "itm": run_itm}


# ------------------------------------------------------------------------------------------------ the variants
def variants() -> list:
    V = []
    # A: book selection (cheap)
    for unit in ("book", "und", "book_side", "book_half", "side"):
        for rule in ("mean", "t1"):
            for use in ("skip", "size"):
                V.append(dict(id=f"BK_{unit}_{rule}_{use}", kind="books", unit=unit, rule=rule, use=use,
                              desc=f"keep {unit}s with earlier-years app29 {rule} > {'0' if rule == 'mean' else 't 1'}",
                              model="rule", label="app29_net_2x", feats=unit))
    # B: exit choice
    V.append(dict(id="EX_fixed", kind="exit", how="fixed", use="exit", desc="one exit, best training mean", model="rule"))
    V.append(dict(id="EX_book", kind="exit", how="book", use="exit", desc="best exit per book on training rows",
                  model="rule", feats="book"))
    for m in ("lr", "hgb"):
        for fs in ("F0", "F2"):
            V.append(dict(id=f"EX_reg_{m}_{fs}", kind="exit", how="reg", model=m, feats=fs, use="exit",
                          label="net_k - app29", desc=f"per-exit {m} regression of the gain over app29, pick the best"))
    V.append(dict(id="EX_clf_lr_F2", kind="exit", how="clf", model="lr_multi", feats="F2", use="exit",
                  label="winning exit", desc="multinomial logistic on the winning exit"))
    # C: ITM vs ATM
    for h in (30, 60):
        V.append(dict(id=f"ITM_always_{h}", kind="itm", how="always", hold=h, use="itm", model="rule",
                      desc=f"always 1-ITM, hold {h}"))
        V.append(dict(id=f"ITM_lr_F2_{h}", kind="itm", how="lr", hold=h, model="lr", feats="F2", use="itm",
                      label="itm beats atm", desc=f"1-ITM when LR says it beats ATM, hold {h}"))
    # D: scores (size; one skip per family)
    for label in ("app29_pos", "y", "ret30_cost10", "app29_cost", "tb20", "mfe60", "app29_reg", "mfe_mae"):
        for fs in ("F0", "F1", "F2", "F3", "FW"):
            for m in ("lr", "hgb"):
                V.append(dict(id=f"SC_{m}_{label}_{fs}_size", kind="score", model=m, label=label, feats=fs,
                              use="size", desc=f"{m} on {label}, features {fs}, 1 lot on weakest third"))
    for label in ("app29_pos", "y", "tb20"):
        for fs in ("F1", "F2"):
            for m in ("mlp16", "mlp", "mlp32", "ens"):
                V.append(dict(id=f"SC_{m}_{label}_{fs}_size", kind="score", model=m, label=label, feats=fs,
                              use="size", desc=f"{m} on {label}, features {fs}, 1 lot on weakest third"))
    for label in ("app29_pos", "y"):
        for fs in ("F2", "FW"):
            V.append(dict(id=f"SC_lr_{label}_{fs}_skip", kind="score", model="lr", label=label, feats=fs, use="skip",
                          desc=f"lr on {label}, features {fs}, skip weakest third"))
    # single new features as a 1-feature LR (each new feature on its own, sign learned on training years)
    for f in FT.NEW_ALL:
        if f == "pool_found":
            continue
        V.append(dict(id=f"SC_lr_app29_pos_{f}_size", kind="score", model="lr", label="app29_pos", feats=[f],
                      use="size", desc=f"single new feature {f}, LR sign, 1 lot on weakest third"))
    # E: added at 22:20 UTC after the first score rows (registered before they ran): walk-forward feature selection,
    # the ResMLP / ensemble on R199's inputs, single R199 features with a learned sign, and the skip use of the leads.
    for label in ("app29_pos", "y", "tb20", "ret30_cost10"):
        for fs in ("F0", "F1"):
            V.append(dict(id=f"SC_lrsel_{label}_{fs}_size", kind="score", model="lrsel", label=label, feats=fs,
                          use="size", desc=f"train-fold univariate selection (|AUC-0.5|>=0.03) then LR on {label}, {fs}"))
    for m in ("mlp16", "mlp", "ens"):
        V.append(dict(id=f"SC_{m}_app29_pos_F0_size", kind="score", model=m, label="app29_pos", feats="F0",
                      use="size", desc=f"{m} on app29_pos, R199's inputs, 1 lot on weakest third"))
    for f in ("break_atr", "ret5_dir", "ret15_dir", "ret60_dir", "opp_wick", "strad_vs_0920", "fk_semi30", "fk_park30",
              "breadth5", "oi_chg15_opp", "opt_vol5_lots", "minute_of_day"):
        V.append(dict(id=f"SC_lr_app29_pos_{f}_size", kind="score", model="lr", label="app29_pos", feats=[f],
                      use="size", desc=f"single R199 feature {f}, LR sign learned on training years, 1 lot on weakest third"))
    for fs in ("F0", "F1"):
        for m in ("lr", "hgb"):
            V.append(dict(id=f"SC_{m}_app29_pos_{fs}_skip", kind="score", model=m, label="app29_pos", feats=fs,
                          use="skip", desc=f"{m} on app29_pos, {fs}, skip weakest third"))
    for m in ("lr", "hgb"):
        V.append(dict(id=f"SC_{m}_app29_pos_F0_x4", kind="score", model=m, label="app29_pos", feats="F0", use="size",
                      exits=("x4", "x1"), desc=f"{m} on app29_pos, F0, sized, judged under X4 and X1"))
    # F: added 22:18 UTC (registered before running): regularisation / weighting / per-side variants of the LR, stumps,
    # LR + HGB rank ensemble, index-only inputs, and labels on the X4 / X1 exits judged under their own exit.
    for m in ("lr_c001", "lr_c1", "lr_decay", "lr_side", "hgb1", "ens2"):
        for fs in ("F0", "F2", "F5", "F6"):
            V.append(dict(id=f"SC_{m}_app29_pos_{fs}_size", kind="score", model=m, label="app29_pos", feats=fs,
                          use="size", desc=f"{m} on app29_pos, {fs}, 1 lot on weakest third"))
    for m in ("lr", "hgb"):
        for fs in ("F5", "F6"):
            V.append(dict(id=f"SC_{m}_app29_pos_{fs}_size", kind="score", model=m, label="app29_pos", feats=fs,
                          use="size", desc=f"{m} on app29_pos, {fs}, 1 lot on weakest third"))
        for lab, ex in (("x4_pos", "x4"), ("x1_pos", "x1")):
            for fs in ("F0", "F2"):
                V.append(dict(id=f"SC_{m}_{lab}_{fs}_size", kind="score", model=m, label=lab, feats=fs, use="size",
                              exits=(ex, "app29"), desc=f"{m} on {lab}, {fs}, sized, judged under {ex} (and app29)"))
    # G: added 22:19 UTC: more exit-choice and ITM learners (registered before running).
    for m in ("lr", "hgb"):
        for fs in ("F1", "F5"):
            V.append(dict(id=f"EX_reg_{m}_{fs}", kind="exit", how="reg", model=m, feats=fs, use="exit",
                          label="net_k - app29", desc=f"per-exit {m} regression of the gain over app29, pick the best"))
    for fs in ("F0", "F1"):
        V.append(dict(id=f"EX_clf_lr_{fs}", kind="exit", how="clf", model="lr_multi", feats=fs, use="exit",
                      label="winning exit", desc="multinomial logistic on the winning exit"))
    for h in (30, 60):
        V.append(dict(id=f"ITM_hgb_F2_{h}", kind="itm", how="lr", hold=h, model="hgb", feats="F2", use="itm",
                      label="itm beats atm", desc=f"1-ITM when HGB says it beats ATM, hold {h}"))
        V.append(dict(id=f"ITM_lr_F0_{h}", kind="itm", how="lr", hold=h, model="lr", feats="F0", use="itm",
                      label="itm beats atm", desc=f"1-ITM when LR says it beats ATM, hold {h}"))
    # H: added 22:22 UTC: the level-strike OI build-up (registered before running).
    for m in ("lr", "lr_c001", "hgb", "ens2"):
        for fs in ("F7", "FO"):
            V.append(dict(id=f"SC_{m}_app29_pos_{fs}_size", kind="score", model=m, label="app29_pos", feats=fs,
                          use="size", desc=f"{m} on app29_pos, {fs}, 1 lot on weakest third"))
    for m in ("lr", "hgb"):
        V.append(dict(id=f"SC_{m}_y_F7_size", kind="score", model=m, label="y", feats="F7", use="size",
                      desc=f"{m} on y, F7, 1 lot on weakest third"))
    for f in FT.NEW_OI:
        V.append(dict(id=f"SC_lr_app29_pos_{f}_size", kind="score", model="lr", label="app29_pos", feats=[f],
                      use="size", desc=f"single level-strike OI feature {f}, LR sign, 1 lot on weakest third"))
    # I: added 22:24 UTC: entry delay (registered before running).
    for d in (1, 3, 5):
        V.append(dict(id=f"DL_fixed_{d}", kind="delay", how="fixed", delay=d, use="delay", model="rule",
                      desc=f"always enter {d} min later, hold 30"))
        for m, fs in (("lr", "F0"), ("lr", "F2"), ("hgb", "F2")):
            V.append(dict(id=f"DL_{m}_{fs}_{d}", kind="delay", how="lr", delay=d, use="delay", model=m, feats=fs,
                          label=f"delay {d} beats immediate", desc=f"delay {d} min when {m} says it beats the immediate entry"))
    for v in V:
        v["feats"] = v.get("feats", "-") if not isinstance(v.get("feats"), list) else v["feats"]
    return V


def load_all() -> pd.DataFrame:
    """The search frame: R199's rows <= 2025 with tonight's features and the level-strike OI."""
    df = FT.build()
    return pd.concat([df, FT.build_oi(), FT.build_delay()], axis=1)


def run(ids=None, skip_done=True, deadline_utc: str | None = None):
    df = load_all()
    done = done_ids() if skip_done else set()
    for v in variants():
        if ids is not None and v["id"] not in ids:
            continue
        if v["id"] in done:
            continue
        if deadline_utc and pd.Timestamp.now("UTC").tz_localize(None) >= pd.Timestamp(deadline_utc):
            print("deadline reached; stop starting runs", flush=True)
            break
        rows = KINDS[v["kind"]](df, v)
        vv = dict(v)
        for r in rows:
            if isinstance(vv["feats"], list):
                r["features"] = "+".join(vv["feats"])
        append(rows)
        for r in rows:
            print(r["variant_id"], r["exit"], r.get("d2023"), r.get("d2024"), r.get("d2025"), r.get("day_t"),
                  r.get("auc"), r["runtime_s"], flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "one":
        run(ids=set(a[1:]), skip_done=False)
    else:
        prefix = a[0] if a else ""
        dl = a[1] if len(a) > 1 else None
        run(ids={v["id"] for v in variants() if v["id"].startswith(prefix)}, deadline_utc=dl)
