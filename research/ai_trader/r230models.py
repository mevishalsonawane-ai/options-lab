"""R230 market-understanding models (PREREG.md): direction, move beyond the option market's implied move, trending hour.

    python3 -I research/ai_trader/r230models.py wf         # walk-forward test years 2023, 2024, 2025 -> results/models_wf.json
    python3 -I research/ai_trader/r230models.py holdout    # ONCE: train to 23 Dec 2025, score 1 Jan - 13 Nov 2026

Fixed settings from PREREG (no tuning on test years). Every test-row prediction is kept outside git
(~/.cache/iraalgo/ai/preds_<split>.parquet) for the paper agent. Plain-English notes, 9 Dec 2026.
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
import r230data as DA  # noqa: E402
import r230features as FE  # noqa: E402

RES = HERE / "results"
LABELS = ("y_dir15", "y_dir30", "y_dir60", "y_big15", "y_big30", "y_big60", "y_trend60")
WF_YEARS = (2023, 2024, 2025)
HOLD_FROM, HOLD_TRAIN_TO = date(2026, 1, 1), date(2025, 12, 23)
FLAG = RES / "HOLDOUT_READ"
LGB = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=800, colsample_bytree=0.7,
           subsample=0.7, subsample_freq=1, random_state=1, verbose=-1)
EMBARGO = 5


def load() -> pd.DataFrame:
    R = pd.read_parquet(DA.C / "rows.parquet")
    num = R.select_dtypes("number").columns
    R[num] = R[num].replace([np.inf, -np.inf], np.nan)
    R["und_id"] = R.und.map({u: i for i, u in enumerate(DA.UNDS)}).astype(float)
    R["bucket"] = (R.m // 30).astype(int)
    return R


def features(R) -> list[str]:
    return [c for c in FE.feature_cols(R) if c not in ("bucket",)]


def _train_mask(R, test_first_day: int) -> np.ndarray:
    days = np.sort(R.day.unique())
    k = np.searchsorted(days, test_first_day)
    cut = days[max(k - EMBARGO, 0)]
    return (R.day < cut).to_numpy()


# ------------------------------------------------------------------------------------------------ baselines
def b0(tr: pd.DataFrame, te: pd.DataFrame, y: str) -> np.ndarray:
    rate = tr.groupby(["und", "bucket"])[y].mean()
    p = te.set_index(["und", "bucket"]).index.map(rate.to_dict()).to_numpy(float)
    return np.where(np.isfinite(p), p, tr[y].mean())


def b1(tr: pd.DataFrame, te: pd.DataFrame, y: str) -> np.ndarray:
    if y.startswith("y_dir"):
        H = int(y[5:])
        col = f"r{H}"
        key_tr, key_te = np.sign(tr[col]).fillna(0), np.sign(te[col]).fillna(0)
    else:
        q = np.nanquantile(tr.rv60, np.linspace(0.1, 0.9, 9))
        key_tr, key_te = np.searchsorted(q, tr.rv60.fillna(np.nanmedian(tr.rv60))), np.searchsorted(q, te.rv60.fillna(np.nanmedian(tr.rv60)))
    t = pd.DataFrame({"u": tr.und.to_numpy(), "k": np.asarray(key_tr), "y": tr[y].to_numpy()})
    rate = t.groupby(["u", "k"]).y.mean().to_dict()
    p = np.array([rate.get((u, k), np.nan) for u, k in zip(te.und.to_numpy(), np.asarray(key_te))])
    return np.where(np.isfinite(p), p, tr[y].mean())


# ------------------------------------------------------------------------------------------------ models
def fit_predict(tr, te, y, cols, kind: str):
    X, Xt = tr[cols].to_numpy(float), te[cols].to_numpy(float)
    yy = tr[y].to_numpy()
    if kind == "lgb":
        import lightgbm as lgb
        m = lgb.LGBMClassifier(**LGB)
        m.fit(X, yy)
        return m.predict_proba(Xt)[:, 1], m.predict_proba(X)[:, 1], m
    from sklearn.linear_model import LogisticRegression
    med = np.nanmedian(X, 0)
    med = np.where(np.isfinite(med), med, 0)
    X, Xt = np.where(np.isfinite(X), X, med), np.where(np.isfinite(Xt), Xt, med)
    lo, hi = np.percentile(X, 1, 0), np.percentile(X, 99, 0)
    X, Xt = np.clip(X, lo, hi), np.clip(Xt, lo, hi)
    mu, sd = X.mean(0), X.std(0) + 1e-12
    m = LogisticRegression(C=0.1, max_iter=2000)
    m.fit((X - mu) / sd, yy)
    return m.predict_proba((Xt - mu) / sd)[:, 1], m.predict_proba((X - mu) / sd)[:, 1], m


# ------------------------------------------------------------------------------------------------ metrics
def auc(y, p) -> float:
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, p)) if 0 < y.mean() < 1 else float("nan")


def brier(y, p) -> float:
    return float(np.mean((p - y) ** 2))


def logloss(y, p) -> float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def reliability(y, p, bins: int = 10) -> tuple[float, list]:
    q = np.unique(np.quantile(p, np.linspace(0, 1, bins + 1)))
    k = np.clip(np.searchsorted(q, p, side="right") - 1, 0, len(q) - 2)
    rows, ece = [], 0.0
    for b in range(len(q) - 1):
        s = k == b
        if s.sum() == 0:
            continue
        rows.append([round(float(p[s].mean()), 4), round(float(y[s].mean()), 4), int(s.sum())])
        ece += s.mean() * abs(p[s].mean() - y[s].mean())
    return float(ece), rows


def auc_ci(y, p, day, n=300, seed=4) -> list:
    rng = np.random.default_rng(seed)
    ud = np.unique(day)
    idx = {d: np.where(day == d)[0] for d in ud}
    out = []
    for _ in range(n):
        s = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))])
        out.append(auc(y[s], p[s]))
    return [round(float(np.nanpercentile(out, 2.5)), 4), round(float(np.nanpercentile(out, 97.5)), 4)]


def score(y, p, pb0, pb1, day, ci=False) -> dict:
    ece, rel = reliability(y, p)
    d = dict(n=int(len(y)), days=int(len(np.unique(day))), base=round(float(y.mean()), 4), auc=round(auc(y, p), 4),
             auc_b0=round(auc(y, pb0), 4), auc_b1=round(auc(y, pb1), 4), brier=round(brier(y, p), 6),
             bss_b0=round(1 - brier(y, p) / brier(y, pb0), 5), bss_b1=round(1 - brier(y, p) / brier(y, pb1), 5),
             logloss=round(logloss(y, p), 5), logloss_b0=round(logloss(y, pb0), 5), ece=round(ece, 4), reliability=rel)
    if ci:
        d["auc_ci95"] = auc_ci(y, p, day)
    return d


def run_split(R, cols, test_mask, train_mask, name: str, ci: bool) -> tuple[dict, pd.DataFrame]:
    out, pred = {}, R.loc[test_mask, ["und", "day", "m", "year"]].copy()
    for y in LABELS:
        tr = R[train_mask & R[y].notna().to_numpy()]
        te_m = test_mask & R[y].notna().to_numpy()
        te = R[te_m]
        yt = te[y].to_numpy()
        pb0, pb1 = b0(tr, te, y), b1(tr, te, y)
        res = {}
        for kind in ("lgb", "logit"):
            p, p_in, _ = fit_predict(tr, te, y, cols, kind)
            res[kind] = score(yt, p, pb0, pb1, te.day.to_numpy(), ci=ci and kind == "lgb")
            col = pd.Series(np.nan, index=R.index[test_mask])
            col.loc[te.index] = p
            pred[f"p_{y[2:]}_{kind}"] = col
            if kind == "lgb":
                res["train_quantiles_lgb"] = {str(q): float(np.quantile(p_in, q)) for q in (0.7, 0.8, 0.9)}
                if y == "y_big30":
                    pass
        out[y] = res
        print(f"{name} {y}: lgb auc {res['lgb']['auc']} bss_b0 {res['lgb']['bss_b0']} bss_b1 {res['lgb']['bss_b1']} | "
              f"logit auc {res['logit']['auc']} | b0 {res['lgb']['auc_b0']} b1 {res['lgb']['auc_b1']}", flush=True)
    return out, pred


def importance(R, cols, train_mask, y="y_big30") -> dict:
    import lightgbm as lgb
    tr = R[train_mask & R[y].notna().to_numpy()]
    m = lgb.LGBMClassifier(**LGB, importance_type="gain").fit(tr[cols].to_numpy(float), tr[y].to_numpy())
    g = m.booster_.feature_importance("gain")
    return {c: round(float(v / g.sum()), 4) for c, v in sorted(zip(cols, g), key=lambda t: -t[1])[:15]}


def main(mode: str):
    RES.mkdir(exist_ok=True)
    R = load()
    cols = features(R) + ["und_id"]
    if mode == "wf":
        allres, preds, imp = {}, [], {}
        for Y in WF_YEARS:
            test = (R.year == Y).to_numpy()
            train = _train_mask(R, int(R.day[test].min()))
            res, pr = run_split(R, cols, test, train, str(Y), ci=False)
            allres[str(Y)] = res
            preds.append(pr)
        for y in ("y_dir30", "y_big30", "y_trend60"):
            imp[y] = importance(R, cols, (R.year <= 2025).to_numpy() & (R.year >= 2021).to_numpy() & (R.year < 2026).to_numpy(), y)
        pd.concat(preds).to_parquet(DA.C / "preds_wf.parquet")
        json.dump(dict(results=allres, importance_2021_25=imp, features=cols), open(RES / "models_wf.json", "w"), indent=1)
    elif mode == "holdout":
        if FLAG.exists():
            sys.exit("the holdout was already read (results/HOLDOUT_READ); a second look needs a new entry and holdout")
        FLAG.write_text(f"read {date.today()}\n")
        test = (R.day >= HOLD_FROM.toordinal()).to_numpy()
        train = (R.day <= HOLD_TRAIN_TO.toordinal()).to_numpy()
        res, pr = run_split(R, cols, test, train, "holdout", ci=True)
        pr.to_parquet(DA.C / "preds_holdout.parquet")
        json.dump(dict(results=res, train_to=str(HOLD_TRAIN_TO)), open(RES / "models_holdout.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
