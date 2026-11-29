"""R199 models (PREREG.md, Amendment C): the inputs per arm, the walk-forward folds with the 5-trading-day embargo, the
inner validation slice, M0 logistic / M1 HistGradientBoosting / M2 R197's 3-seed ResMLP with their fixed grids, the
tercile lots, and the money and test statistics. Pure pieces, no file I/O; r199study.py runs them.

Signal source: the index (every feature that drives an entry); option-chain columns are context only. The label is `y`
(+30-minute net > 0) and nothing else is fitted on. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "r197_gemini_catalogue" / "expiry_nn"))
sys.path.insert(0, str(HERE.parent / "data"))
import r197nn as NN  # noqa: E402  (R197's ResMLP and Scaler, imported unchanged)

EMBARGO = 5
VAL_SHARE = 0.20
TEST_YEARS = (2023, 2024, 2025, 2026)
END_2026 = pd.Timestamp("2026-10-31")
NOV = (pd.Timestamp("2026-11-01"), pd.Timestamp("2026-11-13"))
SEEDS = (0, 1, 2)
GRID_M0 = (0.01, 0.1, 1.0)
GRID_M1 = tuple((leaves, msl) for leaves in (7, 15, 31) for msl in (20, 80))
GRID_M2 = (1e-4, 1e-3, 1e-2)
HGB_MAX_ITER = 500
MLP_EPOCHS, MLP_PATIENCE, MLP_BATCH = 300, 30, 64
R72_INDICES = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
LIQ_INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")

R72_NUMERIC = ("f_brk_atr", "f_wick", "f_body", "f_ret5", "f_ret15", "f_ret60", "f_day_range", "f_gap", "f_prev_range",
               "f_dist_high", "f_dist_low", "f_breadth5", "f_breadth15", "f_vix", "f_vix_chg", "f_atm_iv",
               "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
               "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "f_minute", "f_dte", "f_monthly",
               "f_weekday", "f_era")
LIQ_FEATURES = ("book_atr_pct", "break_atr", "opp_wick", "body_share", "ret5_dir", "ret15_dir", "ret60_dir", "day_range",
                "gap_dir", "prev_range", "dist_high", "dist_low", "breadth5", "breadth15", "vix", "vix_chg", "atm_iv",
                "atm_iv_chg", "strad_vs_0920", "fk_park30", "fk_semi30", "oi_chg15_own", "oi_chg15_opp", "oi_chg30_own",
                "oi_chg30_opp", "pcr3", "opt_vol5_lots", "minute_of_day", "dte", "monthly_expiry", "weekday", "era_post",
                "book_minutes", "subbar_against_first", "subbar_gap", "htf_agree", "other_book_same_side")

# Exits per arm: (name, column, in the pass bar). The app's and X4 are judged; X1 (and Liquidity's app29) are references.
EXITS = {
    "r72": (("app", "ref_app_2x", True), ("x4", "ref_x4_2x", True), ("x1", "ref_x1_2x", False)),
    "liq": (("app", "app_net_2x", True), ("x4", "x4_net_2x", True), ("x1", "x1_net_2x", False),
            ("app29", "app29_net_2x", False)),
}


# ------------------------------------------------------------------------------------------------ inputs
def design(df: pd.DataFrame, arm: str) -> tuple[np.ndarray, list[str]]:
    """The input matrix of an arm (float, NaN kept) and its column names. Identity columns become numbers / one-hots."""
    if arm == "r72":
        cols = {c: df[c].astype(float).values for c in R72_NUMERIC}
        for u in R72_INDICES:
            cols[f"idx_{u}"] = (df["f_index"].astype(str).values == u).astype(float)
        cols["side_call"] = (df["f_side"].astype(str).values == "C").astype(float)
    elif arm == "liq":
        cols = {c: df[c].astype(float).values for c in LIQ_FEATURES}
        for u in LIQ_INDICES:
            cols[f"idx_{u}"] = (df["und"].astype(str).values == u).astype(float)
        cols["side"] = df["side"].astype(float).values
    else:
        raise ValueError(arm)
    names = list(cols)
    return np.column_stack([cols[n] for n in names]), names


def label(df: pd.DataFrame) -> np.ndarray:
    return df["y"].astype(float).values


# ------------------------------------------------------------------------------------------------ folds
def calendar(*day_series) -> np.ndarray:
    """Sorted union of the days with a row in any of the given series (as datetime64[D])."""
    alld = np.concatenate([pd.to_datetime(pd.Series(s)).values.astype("datetime64[D]") for s in day_series])
    return np.unique(alld)


def train_cutoff(cal: np.ndarray, test_start) -> np.datetime64:
    """Training rows must be strictly before this day: the 5th-last calendar day before the test start, so the last
    EMBARGO trading days before the test are dropped."""
    ts = np.datetime64(pd.Timestamp(test_start).date(), "D")
    before = cal[cal < ts]
    if len(before) <= EMBARGO:
        return before[0] if len(before) else ts
    return before[-EMBARGO]


@dataclass
class Fold:
    name: str
    train: np.ndarray            # boolean masks over the arm's rows
    test: np.ndarray
    cutoff: np.datetime64
    test_start: pd.Timestamp
    test_end: pd.Timestamp


def folds(days, cal: np.ndarray, with_nov: bool = True) -> list[Fold]:
    d = pd.to_datetime(pd.Series(days)).values.astype("datetime64[D]")
    out = []
    spans = [(str(y), pd.Timestamp(f"{y}-01-01"), END_2026 if y == 2026 else pd.Timestamp(f"{y}-12-31"))
             for y in TEST_YEARS]
    if with_nov:
        spans.append(("nov2026", NOV[0], NOV[1]))
    for name, a, b in spans:
        cut = train_cutoff(cal, a)
        aa, bb = np.datetime64(a.date(), "D"), np.datetime64(b.date(), "D")
        out.append(Fold(name, d < cut, (d >= aa) & (d <= bb), cut, a, b))
    return out


def inner_split(days) -> tuple[np.ndarray, np.ndarray]:
    """(inner training mask, inner validation mask) over a training fold's rows: validation = the last 20% of its
    distinct days, by date; no day is split."""
    d = pd.to_datetime(pd.Series(days)).values.astype("datetime64[D]")
    ud = np.unique(d)
    k = max(1, int(round(len(ud) * VAL_SHARE)))
    first_val = ud[len(ud) - k]
    return d < first_val, d >= first_val


# ------------------------------------------------------------------------------------------------ preprocessing
class Prep:
    """M0 / M2 preprocessing, fitted on training rows only: a 0/1 missing flag for every column with a NaN in the
    training rows, then R197's Scaler (training median fill, training mean / sd, clip +-6)."""

    def fit(self, X: np.ndarray):
        self.flag_cols = np.flatnonzero(np.isnan(X).any(axis=0))
        self.scaler = NN.Scaler().fit(self._flags(X))
        return self

    def _flags(self, X):
        return np.column_stack([X, np.isnan(X[:, self.flag_cols]).astype(float)]) if len(self.flag_cols) else X

    def transform(self, X: np.ndarray) -> np.ndarray:
        return self.scaler.transform(self._flags(X))


def fast_auc(y, s) -> float:
    """Rank AUC with averaged ties (same as R197's auc, vectorised)."""
    y, s = np.asarray(y, float), np.asarray(s, float)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = stats.rankdata(s)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def logloss(y, p) -> float:
    p = np.clip(p, 1e-12, 1 - 1e-12)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


# ------------------------------------------------------------------------------------------------ models
@dataclass
class Fitted:
    model: str
    params: dict
    predict: object = field(repr=False)          # X (raw, NaN kept) -> score
    val_auc: float = float("nan")
    grid: list = field(default_factory=list)


def _m0(Xt, yt, C):
    from sklearn.linear_model import LogisticRegression
    pr = Prep().fit(Xt)
    lr = LogisticRegression(C=C, max_iter=5000).fit(pr.transform(Xt), yt)
    return lambda X: lr.predict_proba(pr.transform(X))[:, 1], (pr, lr)


def fit_m0(X, y, days) -> Fitted:
    it, iv = inner_split(days)
    grid = []
    for C in GRID_M0:
        f, _ = _m0(X[it], y[it], C)
        grid.append(dict(C=C, val_auc=fast_auc(y[iv], f(X[iv]))))
    best = max(grid, key=lambda g: (g["val_auc"], -g["C"]))
    f, obj = _m0(X, y, best["C"])
    out = Fitted("M0", dict(C=best["C"]), f, best["val_auc"], grid)
    out.obj = obj
    return out


def _hgb(leaves, msl, n_iter):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(learning_rate=0.05, max_iter=n_iter, max_leaf_nodes=leaves,
                                          min_samples_leaf=msl, early_stopping=False, random_state=199)


def fit_m1(X, y, days) -> Fitted:
    it, iv = inner_split(days)
    grid = []
    for leaves, msl in GRID_M1:
        m = _hgb(leaves, msl, HGB_MAX_ITER).fit(X[it], y[it])
        losses, aucs = [], []
        for p in m.staged_predict_proba(X[iv]):
            losses.append(logloss(y[iv], p[:, 1]))
            aucs.append(p[:, 1])
        k = int(np.argmin(losses))
        grid.append(dict(max_leaf_nodes=leaves, min_samples_leaf=msl, n_iter=k + 1, val_logloss=losses[k],
                         val_auc=fast_auc(y[iv], aucs[k])))
    best = max(grid, key=lambda g: (g["val_auc"], -g["max_leaf_nodes"], g["min_samples_leaf"]))
    m = _hgb(best["max_leaf_nodes"], best["min_samples_leaf"], best["n_iter"]).fit(X, y)
    out = Fitted("M1", {k: best[k] for k in ("max_leaf_nodes", "min_samples_leaf", "n_iter")},
                 lambda Z: m.predict_proba(Z)[:, 1], best["val_auc"], grid)
    out.obj = m
    return out


def _mlp_fixed(Z, y, d, seed, l2, epochs):
    """Retrain one ResMLP seed for a fixed number of epochs with the class's own step / grads (same order of draws as
    its fit)."""
    m = NN.ResMLP(d, seed=seed, l2=l2)
    for _ in range(epochs):
        perm = m.rng.permutation(len(y))
        for s in range(0, len(y), MLP_BATCH):
            j = perm[s:s + MLP_BATCH]
            m.step(m.grads(Z[j], y[j]))
    return m


def fit_m2(X, y, days, epochs=MLP_EPOCHS, patience=MLP_PATIENCE) -> Fitted:
    it, iv = inner_split(days)
    pr = Prep().fit(X[it])
    Zt, Zv = pr.transform(X[it]), pr.transform(X[iv])
    grid = []
    for l2 in GRID_M2:
        nets = [NN.ResMLP(Zt.shape[1], seed=s, l2=l2).fit(Zt, y[it], Zv, y[iv], epochs=epochs, batch=MLP_BATCH,
                                                           patience=patience) for s in SEEDS]
        grid.append(dict(l2=l2, val_auc=fast_auc(y[iv], NN.Ensemble(nets).predict(Zv)),
                         best_epochs=[int(getattr(n, "best_epoch", 0)) for n in nets]))
    best = max(grid, key=lambda g: (g["val_auc"], g["l2"]))
    prf = Prep().fit(X)
    Z = prf.transform(X)
    nets = [_mlp_fixed(Z, y, Z.shape[1], s, best["l2"], e + 1) for s, e in zip(SEEDS, best["best_epochs"])]
    ens = NN.Ensemble(nets)
    out = Fitted("M2", dict(l2=best["l2"], epochs=[e + 1 for e in best["best_epochs"]]),
                 lambda Q: ens.predict(prf.transform(Q)), best["val_auc"], grid)
    out.obj = (prf, [n.p for n in nets])
    return out


FITTERS = {"M0": fit_m0, "M1": fit_m1, "M2": fit_m2}


# ------------------------------------------------------------------------------------------------ lots and money
def tercile_cut(train_scores) -> float:
    return float(np.quantile(np.asarray(train_scores, float), 1.0 / 3.0))


def lots_sized(scores, cut) -> np.ndarray:
    return np.where(np.asarray(scores) < cut, 1.0, 2.0)


def lots_skip(scores, cut) -> np.ndarray:
    return np.where(np.asarray(scores) < cut, 0.0, 2.0)


def money_stats(day, net) -> dict:
    """Net, PF (row level), max drawdown and worst month on the daily totals in date order, rows."""
    net = np.asarray(net, float)
    s = pd.Series(net, index=pd.to_datetime(pd.Series(day)).values)
    daily = s.groupby(level=0).sum().sort_index()
    eq = daily.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max()) if len(eq) else 0.0
    monthly = daily.groupby(daily.index.to_period("M")).sum()
    pos, neg = net[net > 0].sum(), -net[net < 0].sum()
    return dict(rows=int(len(net)), net=round(float(net.sum()), 2), pf=round(float(pos / neg), 3) if neg > 0 else None,
                max_dd=round(dd, 2), worst_month=round(float(monthly.min()), 2) if len(monthly) else None,
                worst_month_at=str(monthly.idxmin()) if len(monthly) else None)


def day_t(day, diff) -> dict:
    """Day-level t of a per-row difference (summed per day) and its one-sided p (Student t, n - 1 df)."""
    s = pd.Series(np.asarray(diff, float), index=pd.to_datetime(pd.Series(day)).values).groupby(level=0).sum()
    n = len(s)
    if n < 3 or s.std(ddof=1) == 0:
        return dict(days=n, t=None, p=None, mean=float(s.mean()) if n else None)
    t = float(s.mean() / (s.std(ddof=1) / np.sqrt(n)))
    return dict(days=n, t=round(t, 3), p=float(stats.t.sf(t, n - 1)), mean=round(float(s.mean()), 2))


def bh(pvals) -> list:
    """Benjamini-Hochberg q values (None stays None)."""
    idx = [i for i, p in enumerate(pvals) if p is not None]
    p = np.array([pvals[i] for i in idx], float)
    q = [None] * len(pvals)
    if not len(p):
        return q
    order = np.argsort(p)
    m = len(p)
    qq = np.empty(m)
    run = 1.0
    for rank in range(m - 1, -1, -1):
        j = order[rank]
        run = min(run, p[j] * m / (rank + 1))
        qq[j] = run
    for k, i in enumerate(idx):
        q[i] = float(qq[k])
    return q


def boot_auc(y, s, days, n=2000, seed=199) -> dict:
    """Pooled AUC with a day-cluster bootstrap (R197's method, vectorised AUC): 95% CI."""
    y, s = np.asarray(y, float), np.asarray(s, float)
    d = pd.to_datetime(pd.Series(days)).values
    ud, inv = np.unique(d, return_inverse=True)
    groups = [np.flatnonzero(inv == k) for k in range(len(ud))]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.integers(0, len(ud), len(ud))
        j = np.concatenate([groups[k] for k in pick])
        a = fast_auc(y[j], s[j])
        if np.isfinite(a):
            vals.append(a)
    v = np.array(vals)
    return dict(auc=round(fast_auc(y, s), 4), lo=round(float(np.quantile(v, 0.025)), 4),
                hi=round(float(np.quantile(v, 0.975)), 4), n=int(len(y)), days=int(len(ud)), draws=int(len(v)))


def pooled(parts: list) -> dict:
    """Pool per-year sized_vs_base results (each year keeps its own baseline lots)."""
    parts = [p for p in parts if p.get("rows")]
    if not parts:
        return dict(rows=0)
    day = np.concatenate([p["_day"] for p in parts])
    sized = np.concatenate([p["_sized"] for p in parts])
    base = np.concatenate([p["_base"] for p in parts])
    return dict(rows=int(len(day)), sized=money_stats(day, sized), base=money_stats(day, base),
                diff=round(float(sized.sum() - base.sum()), 2), t=day_t(day, sized - base))


def sized_vs_base(day, net, lots) -> dict:
    """Sized (net x lots) against every row at the same average lots, over rows with a net."""
    net, lots = np.asarray(net, float), np.asarray(lots, float)
    ok = np.isfinite(net)
    day = np.asarray(pd.to_datetime(pd.Series(day)).values)[ok]
    net, lots = net[ok], lots[ok]
    if not len(net):
        return dict(rows=0)
    avg = float(lots.mean())
    sized, base = net * lots, net * avg
    return dict(rows=int(len(net)), avg_lots=round(avg, 4), sized=money_stats(day, sized), base=money_stats(day, base),
                diff=round(float(sized.sum() - base.sum()), 2), beats=bool(sized.sum() > base.sum()),
                _day=day, _diff=sized - base, _sized=sized, _base=base)


# ------------------------------------------------------------------------------------------------ one fold
def run_fold(X, y, days, fold: Fold, model: str, **kw) -> dict:
    """Fit `model` on the fold's training rows only and score its test rows. The test rows' labels are never read."""
    tr = fold.train
    dtr = np.asarray(pd.to_datetime(pd.Series(days)).values)[tr]
    f = FITTERS[model](X[tr], y[tr], dtr, **kw)
    s_tr = f.predict(X[tr])
    cut = tercile_cut(s_tr)
    s_te = f.predict(X[fold.test]) if fold.test.any() else np.array([])
    return dict(fitted=f, cut=cut, train_scores=s_tr, test_scores=s_te)
