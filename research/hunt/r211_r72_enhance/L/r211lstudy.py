"""R211 family L (PREREG_L.md): learned scores (logistic, boosted trees, R197's ResMLP, a rank ensemble) on R200's R72
features, used to skip the weakest app trades or to size 2 lots / 1 lot, judged on the app's own R72 trades in three
blocks (T1 Apr - Dec 2025, T2 Jan - Jun 2026, T3 Jul - 13 Nov 2026) at 2x. Mirrors R209's family L (R51). Also R200's R72
finalist #1 (rank average of R199's M2 on tb10 / tb20 / y15, sized 2 / 1 lots) as two named rows, re-checked per block.

    env $X python3 research/hunt/r211_r72_enhance/L/r211lbase.py            # first: the baseline's 2x nets (own process)
    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/L/r211lstudy.py newfeat  # R200's nf_* on every row
    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/L/r211lstudy.py fit      # scores -> ~/.cache/iraalgo/r211/L
    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/L/r211lstudy.py r200     # R200's recipe per block
    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/L/r211lstudy.py report   # registry.csv, results.json

Every block's models and thresholds are fixed on rows dated before its cut-off (the 5th trading day before its first
day). Trade lists and scores stay in ~/.cache (outside git). Signal source: the index (R72's breadth Donchian break on
the index's 5-minute bars); the option is bought; option-chain columns are context only. Plain-English notes, 1 Dec 2026.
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
from scipy.stats import rankdata

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HUNT = ROOT / "research" / "hunt"
sys.path.insert(0, str(HUNT / "r197_gemini_catalogue" / "expiry_nn"))
sys.path.insert(0, str(ROOT / "research" / "validation"))
sys.path.insert(0, str(HUNT / "r200_overnight" / "r72"))
import r197nn as NN  # noqa: E402  (R197's ResMLP and Scaler, unchanged)
import robust as RB  # noqa: E402
import r200data as D200  # noqa: E402  (R200's R72 loader pieces: NEW_FEATURES, build_new_features)
import r200run as R200  # noqa: E402  (R200's R72 design, labels, M2 and rank average, unchanged)

CACHE = Path(os.environ.get("R211L_OUT", "~/.cache/iraalgo/r211/L")).expanduser()
R199DS = Path("~/.cache/iraalgo/r199/r72_dataset.parquet").expanduser()
R199DROP = Path("~/.cache/iraalgo/r199/r72_dropped.parquet").expanduser()
R200NF = Path("~/.cache/iraalgo/r200/r72/new_features_pre2026.parquet").expanduser()
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
KEY = ["und", "day", "er", "side"]
EMBARGO = 5
BLOCKS = {"T1": (date(2025, 4, 1), date(2025, 12, 31)), "T2": (date(2026, 1, 1), date(2026, 6, 30)),
          "T3": (date(2026, 7, 1), date(2026, 11, 13))}
INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")     # the app trades R72 on all five
NEW = tuple(D200.NEW_FEATURES)                     # R200's 15 causal R72 features (r200data.py)
NUMERIC = tuple(R200.M.R72_NUMERIC)                # R199's 31 R72 numeric features (r199models.py)
LABELS = ("app", "r15", "r30", "bx1", "tb")
TRAINSETS = ("raw", "app")
MODELS = ("lr", "hgb", "nn", "ens")
USES = ("skip", "size")
SEEDS = (0, 1, 2)
QS = tuple(round(0.10 + 0.05 * k, 2) for k in range(11))     # 0.10 ... 0.60
SIZE_Q = 1.0 / 3.0
SIZE_NB = (0.25, 5.0 / 12.0)
N_OOF = 3


# ================================================================================================ data
def design(df: pd.DataFrame) -> np.ndarray:
    """R200's R72 "new" design (r200run.design(df, "new")): R199's 31 R72 numeric features, the four index one-hots,
    side, R200's 15 causal nf_* features."""
    return R200.design(df, "new")[0]


def _pick(df, a, b):
    """Column a, falling back to b where a is missing (the 1-ITM label, ATM where the 1-ITM is missing)."""
    x = df[a].astype(float)
    return x.where(x.notna(), df[b].astype(float))


def raw_labels(df: pd.DataFrame) -> dict:
    """{label: float array with NaN where unknown} on R200's raw rows."""
    out = {"app": df["ref_app_2x_itm1"].astype(float), "r15": _pick(df, "ret15_itm1", "ret15"),
           "r30": _pick(df, "ret30_itm1", "ret30"), "bx1": _pick(df, "ref_x1_2x_itm1", "ref_x1_2x"),
           "tb": _pick(df, "ref_x4_2x_itm1", "ref_x4_2x")}        # R72's own exit: R29's X4 (R196's A0)
    return {k: np.where(v.notna(), (v > 0).astype(float), np.nan) for k, v in out.items()}


def load_raw() -> pd.DataFrame:
    """R199's R72 dataset (every raw break, Aug 2021 - 13 Nov 2026) with R200's nf_* features (built by `newfeat`)."""
    df = pd.read_parquet(R199DS)
    df["day"] = pd.to_datetime(df.day).dt.date
    nf = pd.read_parquet(CACHE / "newfeat_all.parquet")
    nf["day"] = pd.to_datetime(nf.day).dt.date
    df = df.merge(nf[KEY + list(NEW)], on=KEY, how="left", validate="one_to_one")
    return df.sort_values(KEY, kind="mergesort").reset_index(drop=True)


def cmd_newfeat():
    """R200's own pure function over every row (dataset + dropped candidates, lake minutes to the end); parity vs R200's
    cached pre-2026 file."""
    from datetime import date as _d
    CACHE.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(R199DS)
    raw = pd.concat([df[["day", "und", "side", "er"]], pd.read_parquet(R199DROP)[["day", "und", "side", "er"]]],
                    ignore_index=True)
    nf = D200.build_new_features(df, raw, D200.lake_minutes(before=_d(2100, 1, 1)))
    nf.to_parquet(CACHE / "newfeat_all.parquet", index=False)
    old = pd.read_parquet(R200NF)
    old["day"] = pd.to_datetime(old.day)
    m = nf.merge(old, on=["day", "und", "side", "er"], suffixes=("", "_r200"))
    par = {c: dict(rows=int(len(m)), equal=int(np.isclose(m[c], m[c + "_r200"], equal_nan=True).sum())) for c in NEW}
    (CACHE / "newfeat_parity.json").write_text(json.dumps(par, indent=1))
    print(json.dumps(par), flush=True)


def join(trades: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    """The app trades with `ri` = their row in `raw` on (und, day, er, side), -1 if none."""
    r = raw[KEY].copy()
    r["ri"] = np.arange(len(raw))
    assert not r.duplicated(KEY).any()
    out = trades.merge(r, on=KEY, how="left")
    assert len(out) == len(trades)
    out["ri"] = out["ri"].fillna(-1).astype(int)
    return out


def load_trades(raw: pd.DataFrame) -> pd.DataFrame:
    t = pd.DataFrame(json.loads(TRADES.read_text())["R72"])
    t["day"] = pd.to_datetime(t.day).dt.date
    t["i"] = np.arange(len(t))
    b = pd.read_parquet(CACHE / "base2x.parquet")
    assert len(b) == len(t) and (b["i"].values == t["i"].values).all()
    t["net1"] = t["net"].astype(float)
    t["net2"] = b["e2x"].astype(float).values
    miss = t.net2.isna()
    if miss.any():                                     # Amendment L item 1: 1x less the index's median 1x-2x gap
        gap = (t.net1 - t.net2).groupby(t.und).median()
        t.loc[miss, "net2"] = t.loc[miss, "net1"] - t.loc[miss, "und"].map(gap)
    t["imputed2x"] = miss
    return join(t, raw)


def calendar(days) -> list:
    return sorted(set(days))


def cutoff(cal: list, start: date, embargo: int = EMBARGO) -> date:
    """The 5th trading day before `start`: training rows are dated strictly before it (robust.walk_forward_folds)."""
    before = [d for d in cal if d < start]
    return before[-embargo] if len(before) >= embargo else start


# ================================================================================================ models
class Fitted:
    """lr, hgb and nn fitted on one training set; `predict(X)` gives all four models' scores (ens = mean of the three
    ranks, each rank against that model's own training scores, so a row's score never depends on other test rows)."""

    def __init__(self, X, y, days, small: bool, seeds=SEEDS, nn_epochs=60):
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.linear_model import LogisticRegression
        self.sc = NN.Scaler().fit(X)
        Z = self.sc.transform(X)
        self.lr = LogisticRegression(C=0.05, max_iter=1000).fit(Z, y)
        self.hgb = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=15,
                                                  min_samples_leaf=20 if small else 80, l2_regularization=1.0,
                                                  early_stopping=False, random_state=0).fit(X, y)
        cal = calendar(days)
        vs = cal[int(len(cal) * 0.85)]
        gap = cal[max(0, cal.index(vs) - EMBARGO)]
        dd = np.asarray(days)
        fit_m = np.array([d < gap for d in dd])
        val_m = np.array([d >= vs for d in dd])
        if fit_m.sum() < 30 or val_m.sum() < 10 or len(np.unique(y[val_m])) < 2:
            fit_m, val_m = np.ones(len(y), bool), np.ones(len(y), bool)
        nets = []
        for s in seeds:
            m = NN.ResMLP(Z.shape[1], seed=s, l2=1e-2, lr=1e-3)
            m.fit(Z[fit_m], y[fit_m], Z[val_m], y[val_m], epochs=nn_epochs, batch=256, patience=10)
            nets.append(m)
        self.nn = NN.Ensemble(nets)
        self.ref = {k: np.sort(v) for k, v in self._raw(X).items()}

    def _raw(self, X) -> dict:
        Z = self.sc.transform(X)
        return {"lr": self.lr.predict_proba(Z)[:, 1], "hgb": self.hgb.predict_proba(X)[:, 1], "nn": self.nn.predict(Z)}

    def predict(self, X) -> dict:
        out = self._raw(X)
        rk = [np.searchsorted(self.ref[k], out[k], side="right") / len(self.ref[k]) for k in ("lr", "hgb", "nn")]
        out["ens"] = np.mean(rk, axis=0)
        return out


def train_rows(raw: pd.DataFrame, tr: pd.DataFrame, ylab: dict, trainset: str, lab: str, before: date,
               exclude: tuple | None = None) -> np.ndarray:
    """Indices into `raw` of the training rows: dated before `before` (and outside `exclude` = (lo, hi) inclusive),
    label known. `app`: only the app's joined trades (label `app` = the trade's own 2x net > 0)."""
    days = raw["day"].values
    if trainset == "raw":
        idx = np.flatnonzero((days < before) & np.isfinite(ylab[lab]))
    else:
        j = tr[(tr.ri >= 0) & (tr.day < before)]
        idx = j.ri.values
        if lab != "app":
            idx = idx[np.isfinite(ylab[lab][idx])]
    if exclude is not None:
        lo, hi = exclude
        dd = days[idx]
        idx = idx[(dd < lo) | (dd > hi)]
    return np.asarray(idx, int)


def label_for(raw: pd.DataFrame, tr: pd.DataFrame, ylab: dict, trainset: str, lab: str, idx: np.ndarray) -> np.ndarray:
    if trainset == "app" and lab == "app":
        m = dict(zip(tr.ri.values, (tr.net2.values > 0).astype(float)))
        return np.array([m[i] for i in idx])
    return ylab[lab][idx]


def fit_on(raw, X, tr, ylab, trainset, lab, before, exclude=None, **kw) -> Fitted:
    idx = train_rows(raw, tr, ylab, trainset, lab, before, exclude)
    assert len(idx) and (raw["day"].values[idx] < before).all(), "fold leak"
    y = label_for(raw, tr, ylab, trainset, lab, idx)
    return Fitted(X[idx], y, raw["day"].values[idx], small=(trainset == "app"), **kw)


def oof_groups(days_tr: list, k: int = N_OOF) -> list:
    """k consecutive day groups (lo, hi) of the training app trades' days."""
    u = sorted(set(days_tr))
    parts = np.array_split(np.arange(len(u)), k)
    return [(u[p[0]], u[p[-1]]) for p in parts if len(p)]


def block_fit(raw, X, tr, ylab, cal, trainset, lab, blk, **kw) -> dict:
    """One recipe for one block: the final model's scores on every joined trade, and the out-of-fold scores of the
    training app trades (each group scored by a model trained outside it +/- 5 trading days)."""
    start, end = BLOCKS[blk]
    cut = cutoff(cal, start)
    final = fit_on(raw, X, tr, ylab, trainset, lab, cut, **kw)
    j = tr[tr.ri >= 0]
    sc = final.predict(X[j.ri.values])
    trn = j[j.day < cut]
    groups = oof_groups(list(trn.day))
    oof = {m: np.full(len(trn), np.nan) for m in MODELS}
    for lo, hi in groups:
        lo_x = cal[max(0, cal.index(lo) - EMBARGO)]
        hi_x = cal[min(len(cal) - 1, cal.index(hi) + EMBARGO)]
        f = fit_on(raw, X, tr, ylab, trainset, lab, cut, exclude=(lo_x, hi_x), **kw)
        g = (trn.day >= lo).values & (trn.day <= hi).values
        p = f.predict(X[trn.ri.values[g]])
        for m in MODELS:
            oof[m][g] = p[m]
    return dict(cut=cut, groups=groups, test_i=j.i.values, test_scores=sc, train_i=trn.i.values, oof=oof,
                n_train=int(len(train_rows(raw, tr, ylab, trainset, lab, cut))))


# ================================================================================================ thresholds and uses
def choose_skip_q(oof: np.ndarray, net2_scored: np.ndarray, net2_unscored: np.ndarray, qs=QS) -> tuple:
    """(q, cut, met) from training rows only: the first q whose kept trades (scored >= the cut, plus every unscored trade)
    win >= max(the training baseline's win rate, 60%) at 2x; else the q with the best training win rate (ties: smaller q)."""
    allnet = np.r_[net2_scored, net2_unscored]
    target = max(float((allnet > 0).mean()), 0.60)
    best = None
    for q in qs:
        cut = float(np.quantile(oof, q))
        kept = np.r_[net2_scored[oof >= cut], net2_unscored]
        wr = float((kept > 0).mean()) if len(kept) else 0.0
        if wr >= target:
            return q, cut, True
        if best is None or wr > best[2] + 1e-12:
            best = (q, cut, wr)
    return best[0], best[1], False


def lots_for(use: str, scores: np.ndarray, cut: float) -> np.ndarray:
    """Lots per trade (NaN score = unscored: taken at the normal size)."""
    s = np.asarray(scores, float)
    if use == "skip":
        return np.where(np.isnan(s) | (s >= cut), 1.0, 0.0)
    return np.where(np.isnan(s) | (s >= cut), 2.0, 1.0)


def block_eval(net: np.ndarray, lots: np.ndarray, use: str) -> dict:
    """Trades, per-lot win rate (the lower lot's for sizing), net at the given lots, average lots."""
    n = len(net)
    taken = lots > 0
    if use == "skip":
        win = float((net[taken] > 0).mean()) if taken.any() else 0.0
    else:
        w1 = float((net > 0).mean()) if n else 0.0
        two = lots >= 2
        w2 = float((net[two] > 0).mean()) if two.any() else w1
        win = min(w1, w2)
    return dict(trades=int(taken.sum()), win=win, net=float((net * lots).sum()), lots=float(lots.sum()),
                avg_lots=float(lots.sum() / n) if n else 0.0)


# ================================================================================================ AUC
def fast_auc(y, s) -> float:
    y, s = np.asarray(y, float), np.asarray(s, float)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(s)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def boot_auc(y, s, days, n=2000, seed=197) -> dict:
    """r197nn.boot_auc with a vectorised AUC: AUC, 95% day-cluster CI, share of draws <= 0.5."""
    y, s, days = np.asarray(y, float), np.asarray(s, float), np.asarray(days)
    ud = np.unique(days)
    idx = [np.flatnonzero(days == d) for d in ud]
    rng = np.random.default_rng(seed)
    v = []
    for _ in range(n):
        pick = rng.integers(0, len(ud), len(ud))
        j = np.concatenate([idx[k] for k in pick])
        a = fast_auc(y[j], s[j])
        if np.isfinite(a):
            v.append(a)
    v = np.array(v)
    return dict(auc=round(fast_auc(y, s), 4), lo=round(float(np.quantile(v, 0.025)), 4),
                hi=round(float(np.quantile(v, 0.975)), 4), p_le_half=round(float((v <= 0.5).mean()), 4), n=int(len(y)))


# ================================================================================================ commands
def cmd_fit():
    CACHE.mkdir(parents=True, exist_ok=True)
    raw = load_raw()
    X = design(raw)
    tr = load_trades(raw)
    ylab = raw_labels(raw)
    cal = calendar(raw.day)
    out = {}
    t0 = time.time()
    for trainset in TRAINSETS:
        for lab in LABELS:
            for blk in BLOCKS:
                key = f"{trainset}|{lab}|{blk}"
                r = block_fit(raw, X, tr, ylab, cal, trainset, lab, blk)
                out[key] = r
                print(key, "train rows", r["n_train"], f"{time.time() - t0:.0f}s", flush=True)
    pd.to_pickle(out, CACHE / "fits.pkl")


def _block_mask(tr, blk):
    lo, hi = BLOCKS[blk]
    return ((tr.day >= lo) & (tr.day <= hi)).values


def variant(tr, fits, trainset, lab, model, use, shift=0.0) -> dict:
    """Per block: lots per block trade, the cut, the chosen q (shift moves each block's q / size quantile: neighbours)."""
    per = {}
    for blk in BLOCKS:
        r = fits[f"{trainset}|{lab}|{blk}"]
        cut_day = r["cut"]
        trn = tr[tr.day < cut_day]
        oof = r["oof"][model]
        net_sc = trn.set_index("i").loc[r["train_i"], "net2"].values
        net_un = trn[trn.ri < 0].net2.values
        if use == "skip":
            q, cut, met = choose_skip_q(oof, net_sc, net_un)
            q = round(q + shift, 2)
            cut = float(np.quantile(oof, q)) if shift else cut
        else:
            q, met = (SIZE_Q if not shift else shift), None
            cut = float(np.quantile(oof, q))
        m = _block_mask(tr, blk)
        s = np.full(len(tr), np.nan)
        s[r["test_i"]] = r["test_scores"][model]
        per[blk] = dict(q=q, cut=cut, met_on_train=met, lots=lots_for(use, s[m], cut), cut_day=str(cut_day))
    return per


def evaluate(tr, per, use, col="net2") -> dict:
    out, var_days, base_days, var_net, var_lots = {}, [], [], [], []
    for blk in BLOCKS:
        m = _block_mask(tr, blk)
        net = tr[col].values[m]
        lots = per[blk]["lots"]
        e = block_eval(net, lots, use)
        b_lots = 1.0 if use == "skip" else e["avg_lots"]
        base = block_eval(net, np.ones(len(net)), "skip")
        e.update(base_win=base["win"], base_net=base["net"] * b_lots, kept_share=float((lots > 0).mean()),
                 no_filtering=bool(use == "skip" and (lots > 0).mean() > 0.95))
        e["goal"] = bool(e["win"] >= max(base["win"], 0.60) and e["net"] > e["base_net"])
        out[blk] = e
        d = tr.day.values[m]
        var_days.append(pd.Series(net * lots).groupby(d).sum())
        base_days.append(pd.Series(net * b_lots).groupby(d).sum())
        var_net.append(net * lots)
        var_lots.append(lots)
    vd, bd = pd.concat(var_days), pd.concat(base_days)
    vn, vl = np.concatenate(var_net), np.concatenate(var_lots)
    per_lot = np.where(vl > 0, vn / np.where(vl > 0, vl, 1), np.nan)
    pl = per_lot[vl > 0]
    w, lz = pl[pl > 0], pl[pl < 0]
    payoff = float(w.mean() / -lz.mean()) if len(w) and len(lz) else None
    loss = -vn[vn < 0].sum()
    out["pooled"] = dict(net=float(vn.sum()), lots=float(vl.sum()), net_per_lot=float(vn.sum() / vl.sum()),
                         pf=float(vn[vn > 0].sum() / loss) if loss > 0 else None, max_dd=RB.max_drawdown(vd.sort_index()),
                         base_max_dd=RB.max_drawdown(bd.sort_index()), payoff=payoff,
                         be_win=(1.0 / (1.0 + payoff)) if payoff else None,
                         p_paired=RB.sign_flip_p((vd - bd).sort_index().values),
                         _vd=vd.sort_index(), _bd=bd.sort_index())
    out["goal"] = all(out[b]["goal"] for b in BLOCKS)
    return out


# ================================================================================================ R200's R72 finalist #1
R200_MEMBERS = ("K_M2_tb10_new", "H_M2_tb20_new", "G_M2_y15_new")      # E_rank_tb10_tb20_y15_new (R200 finalists.json)
R200_CUTS = (1.0 / 3.0, 0.25, 5.0 / 12.0)                               # size3 (the recipe), then its two neighbours


def r200_block(raw: pd.DataFrame, cal: list, blk: str) -> dict:
    """R200's recipe for one block, unchanged: each member (R199's M2 on R200's label and "new" inputs) fitted on every raw
    row before the block's cut-off (label known), the rank average of the members' percentiles within their own training
    scores; returns every row's training percentile from the block's cut-off on (rows before it: NaN)."""
    R200.all_specs()
    start, _ = BLOCKS[blk]
    cut = cutoff(cal, start)
    df = raw.assign(day=pd.to_datetime(raw["day"]))
    days = raw["day"].values
    tr_all = np.flatnonzero(days < cut)
    te = np.flatnonzero(days >= cut)
    assert (days[tr_all] < cut).all(), "fold leak"
    parts = [R200.fold_scores(df, R200.SPECS[sid], tr_all, te) for sid in R200_MEMBERS]
    trs, tes = R200.rank_combine(parts)
    pct = np.full(len(raw), np.nan)
    pct[te] = R200._rank_pct(trs, tes)
    return dict(cut=cut, pct=pct, n_train=int(len(tr_all)))


def cmd_r200():
    raw = load_raw()
    cal = calendar(raw.day)
    out = {}
    t0 = time.time()
    for blk in BLOCKS:
        out[blk] = r200_block(raw, cal, blk)
        print("r200", blk, out[blk]["n_train"], f"{time.time() - t0:.0f}s", flush=True)
    pd.to_pickle(out, CACHE / "r200.pkl")


def r200_variant(tr, r2, c: float) -> dict:
    """Lots per block trade: 1 below the training-percentile cut c, else 2; unjoined trades 2 (normal size)."""
    per = {}
    for blk in BLOCKS:
        m = _block_mask(tr, blk)
        ri = tr.ri.values[m]
        s = np.where(ri >= 0, r2[blk]["pct"][np.maximum(ri, 0)], np.nan)
        per[blk] = dict(q=round(c, 4), cut=c, met_on_train=None, lots=lots_for("size", s, c), cut_day=str(r2[blk]["cut"]))
    return per


def r200_raw_h15(raw, r2, c: float = 1.0 / 3.0) -> dict:
    """R200's own test per block: every raw break with a known ATM ret15 (2x, 15-minute hold) sized 2 / 1 against all of
    them at the same average lots (sum over overlapping breaks: a ranking test, not an account)."""
    out, dd_all = {}, []
    for blk, (lo, hi) in BLOCKS.items():
        d = raw["day"].values
        m = (d >= lo) & (d <= hi) & np.isfinite(raw["ret15"].astype(float).values)
        net = raw["ret15"].astype(float).values[m]
        pct = r2[blk]["pct"][m]
        lots = np.where(pct < c, 1.0, 2.0)
        avg = float(lots.mean())
        diff = net * lots - net * avg
        dser = pd.Series(diff).groupby(d[m]).sum().sort_index()
        dd_all.append(dser)
        e = block_eval(net, lots, "size")
        out[blk] = dict(rows=int(m.sum()), avg_lots=round(avg, 3), sized=round(float((net * lots).sum())),
                        base=round(float((net * avg).sum())), diff=round(float(diff.sum())),
                        per_lot_win=round(e["win"], 4), base_win=round(float((net > 0).mean()), 4),
                        day_t=R200.M.day_t(d[m], diff)["t"], p_sign_flip=round(RB.sign_flip_p(dser.values), 5),
                        beaten=bool(diff.sum() > 0))
    allv = pd.concat(dd_all)
    out["pooled"] = dict(diff=round(float(allv.sum())), days=int(len(allv)), p_sign_flip=round(RB.sign_flip_p(allv.values), 5),
                         blocks_beaten=int(sum(out[b]["beaten"] for b in BLOCKS)))
    return out


def make_row(tr, name, per, nb, use, meta) -> dict:
    """One registry row: per-block 2x / 1x results beside the baseline at the same lots, pooled stats, neighbours."""
    ev2, ev1 = evaluate(tr, per, use, "net2"), evaluate(tr, per, use, "net1")
    nbe = [evaluate(tr, p, use, "net2") for p in nb]
    nb_ok = all(e["goal"] for e in nbe)
    net_all = all(ev2[b]["net"] > ev2[b]["base_net"] for b in BLOCKS)          # secondary: the net half of the goal only
    nb_net = all(e[b]["net"] > e[b]["base_net"] for e in nbe for b in BLOCKS)
    row = dict(variant=name, family="L", use=use, **meta, goal=ev2["goal"], neighbours_ok=nb_ok,
               net_beats_base_every_block=net_all, neighbours_net_ok=nb_net)
    for blk in BLOCKS:
        e, e1 = ev2[blk], ev1[blk]
        row.update({f"{blk}_trades": e["trades"], f"{blk}_win": round(e["win"], 4),
                    f"{blk}_net": round(e["net"]), f"{blk}_base_win": round(e["base_win"], 4),
                    f"{blk}_base_net": round(e["base_net"]), f"{blk}_avg_lots": round(e["avg_lots"], 3),
                    f"{blk}_q": per[blk]["q"], f"{blk}_met_on_train": per[blk]["met_on_train"],
                    f"{blk}_no_filtering": e["no_filtering"], f"{blk}_goal": e["goal"],
                    f"{blk}_win_1x": round(e1["win"], 4), f"{blk}_net_1x": round(e1["net"]),
                    f"{blk}_base_net_1x": round(e1["base_net"])})
    p2, p1 = ev2["pooled"], ev1["pooled"]
    row.update(net=round(p2["net"]), base_net=round(sum(ev2[b]["base_net"] for b in BLOCKS)), lots=p2["lots"],
               net_per_lot=round(p2["net_per_lot"], 1),
               pf=None if p2["pf"] is None else round(p2["pf"], 3), max_dd=round(p2["max_dd"]),
               base_max_dd=round(p2["base_max_dd"]),
               payoff=None if p2["payoff"] is None else round(p2["payoff"], 3),
               be_win=None if p2["be_win"] is None else round(p2["be_win"], 4),
               p_paired=round(p2["p_paired"], 5), net_1x=round(p1["net"]),
               base_net_1x=round(sum(ev1[b]["base_net"] for b in BLOCKS)),
               net_per_lot_1x=round(p1["net_per_lot"], 1),
               no_filtering_any=any(ev2[b]["no_filtering"] for b in BLOCKS))
    if ev2["goal"] or net_all:                         # the Monte Carlo of drawdown (robust.mc_days), goal or net-all rows
        mv, mb = RB.mc_days(p2["_vd"].values, n=2000), RB.mc_days(p2["_bd"].values, n=2000)
        row.update(mc_dd_p95=mv["dd_p95"], base_mc_dd_p95=mb["dd_p95"], mc_p_loss=mv["p_loss"])
    return row


def cmd_report():
    raw = load_raw()
    tr = load_trades(raw)
    fits = pd.read_pickle(CACHE / "fits.pkl")
    ylab = raw_labels(raw)
    rows, recipes, auc_rows, scores = [], {}, [], {}
    for trainset in TRAINSETS:
        for lab in LABELS:
            for model in MODELS:
                for use in USES:
                    name = f"L_{use}_{model}_{lab}_{trainset}"
                    per = variant(tr, fits, trainset, lab, model, use)
                    nb = [variant(tr, fits, trainset, lab, model, use, shift=x)
                          for x in ((-0.05, 0.05) if use == "skip" else SIZE_NB)]
                    rows.append(make_row(tr, name, per, nb, use, dict(model=model, label=lab, trainset=trainset)))
                    recipes[name] = dict(
                        use=use, model=model, label=lab, trainset=trainset, features="R200 'new' design (r211lstudy.design = r200run.design new)",
                        hyper=dict(lr="Scaler + LogisticRegression(C=0.05)", hgb="HGB(150, lr 0.05, 15 leaves, min leaf "
                                   + ("20" if trainset == "app" else "80") + ", l2 1.0, no early stop, seed 0)",
                                   nn="r197nn.ResMLP x seeds (0,1,2), l2 1e-2, lr 1e-3, batch 256, <=60 epochs, patience 10 "
                                   "on the last 15% training days after a 5-day gap",
                                   ens="mean of lr / hgb / nn ranks vs each model's own training scores"),
                        blocks={b: dict(train_before=per[b]["cut_day"], q=per[b]["q"], cut=per[b]["cut"],
                                        met_on_train=per[b]["met_on_train"],
                                        oof_groups=[[str(a), str(z)] for a, z in fits[f"{trainset}|{lab}|{b}"]["groups"]],
                                        n_train_rows=fits[f"{trainset}|{lab}|{b}"]["n_train"]) for b in BLOCKS},
                        rule=("skip a trade scoring below cut (unscored: taken)" if use == "skip"
                              else "2 lots; 1 lot below cut (unscored: 2 lots)"))
            for model in MODELS:
                ts, ys, ya, dd = [], [], [], []
                for blk in BLOCKS:
                    r = fits[f"{trainset}|{lab}|{blk}"]
                    m = _block_mask(tr, blk)
                    j = tr[m & (tr.ri >= 0).values]
                    s = pd.Series(r["test_scores"][model], index=r["test_i"]).loc[j.i.values].values
                    scores[f"{model}|{lab}|{trainset}|{blk}"] = pd.Series(s, index=j.i.values)
                    ts.append(s)
                    yl = ylab[lab][j.ri.values] if lab != "app" else (j.net2.values > 0).astype(float)
                    ys.append(yl)
                    ya.append((j.net2.values > 0).astype(float))
                    dd.append(j.day.values)
                s, yl, ap, d = map(np.concatenate, (ts, ys, ya, dd))
                ok = np.isfinite(yl)
                a_own = boot_auc(yl[ok], s[ok], d[ok])
                a_app = boot_auc(ap, s, d)
                auc_rows.append(dict(model=model, label=lab, trainset=trainset, auc_own=a_own["auc"], own_lo=a_own["lo"],
                                     own_hi=a_own["hi"], n_own=a_own["n"], auc_app2x=a_app["auc"], app_lo=a_app["lo"],
                                     app_hi=a_app["hi"], n_app=a_app["n"]))
    # R200's R72 finalist #1 (PREREG_L item 11): (a) the app's trades under the app exit (registry row), (b) R200's own
    # raw-break 15-minute-hold test per block (reported beside the registry).
    r2 = pd.read_pickle(CACHE / "r200.pkl")
    name = "L_R200_E_rank_tb10_tb20_y15_size3"
    per = r200_variant(tr, r2, R200_CUTS[0])
    nb = [r200_variant(tr, r2, c) for c in R200_CUTS[1:]]
    rows.append(make_row(tr, name, per, nb, "size", dict(model="R200_rank_M2", label="tb10+tb20+y15", trainset="raw")))
    recipes[name] = dict(use="size", model="R200 E_rank_tb10_tb20_y15_new (r200run SPECS, unchanged)",
                         members=list(R200_MEMBERS), rule="2 lots; 1 lot below 1/3 of the training percentiles "
                         "(unjoined: 2 lots)", blocks={b: dict(train_before=str(r2[b]["cut"]), n_train_rows=r2[b]["n_train"])
                                                     for b in BLOCKS})
    r200_h15 = {f"cut_{c:.4f}": r200_raw_h15(raw, r2, c) for c in R200_CUTS}
    d_raw = raw["day"].values
    inb = np.zeros(len(raw), bool)
    for lo, hi in BLOCKS.values():
        inb |= (d_raw >= lo) & (d_raw <= hi)
    pr = np.full(len(raw), np.nan)
    for blk, (lo, hi) in BLOCKS.items():
        mm = (d_raw >= lo) & (d_raw <= hi)
        pr[mm] = r2[blk]["pct"][mm]
    r200_auc = {}
    for lab in ("y15", "tb10", "tb20"):
        yv = R200.label(raw, lab)
        ok = inb & np.isfinite(yv)
        r200_auc[f"raw_{lab}"] = boot_auc(yv[ok], pr[ok], d_raw[ok])
    jj = tr[(tr.ri >= 0).values & np.isin(tr.day.values, list(set(d_raw[inb])))]
    jj = jj[np.isfinite(pr[jj.ri.values])]
    r200_auc["app_trades_app2x"] = boot_auc((jj.net2.values > 0).astype(float), pr[jj.ri.values], jj.day.values)
    reg = pd.DataFrame(rows)
    reg["q_family"] = RB.bh(reg.p_paired.values)
    reg = reg.sort_values("net_per_lot", ascending=False, kind="mergesort")
    reg.to_csv(HERE / "registry.csv", index=False)
    sc = pd.DataFrame(scores)
    sc.index.name = "trade_i"
    sc.to_parquet(CACHE / "scores.parquet")
    goal = reg[reg.goal & ~reg.no_filtering_any]
    base = {b: evaluate(tr, {k: dict(lots=np.ones(int(_block_mask(tr, k).sum()))) for k in BLOCKS}, "skip")[b]
            for b in BLOCKS}
    pooled_base = evaluate(tr, {k: dict(lots=np.ones(int(_block_mask(tr, k).sum()))) for k in BLOCKS}, "skip")["pooled"]
    pooled_base = {k: v for k, v in pooled_base.items() if not k.startswith("_")}
    res = dict(variants=len(reg), meeting_goal=int(reg.goal.sum()), meeting_goal_with_filtering=int(len(goal)),
               baseline=dict(blocks={b: dict(trades=v["trades"], win=round(v["win"], 4), net=round(v["net"])) for b, v in
                                     base.items()}, pooled=pooled_base),
               join=dict(trades=int(len(tr)), joined=int((tr.ri >= 0).sum()),
                         rate=round(float((tr.ri >= 0).mean()), 4), imputed_2x=int(tr.imputed2x.sum())),
               top20=json.loads(goal.head(20).to_json(orient="records")),
               near_misses=json.loads(reg.assign(nb=reg[[f"{b}_goal" for b in BLOCKS]].sum(axis=1))
                                      .query("nb >= 2 and not no_filtering_any").head(20).to_json(orient="records")),
               blocks_met=reg[[f"{b}_goal" for b in BLOCKS]].sum().to_dict(),
               r200_named=dict(registry_row=name, raw_h15_recheck=r200_h15, auc=r200_auc,
                               note="raw_h15_recheck is R200's own ranking test (sum over overlapping raw breaks, ATM ret15, "
                                    "2x); not the app's trade list, not goal-eligible"),
               auc=auc_rows,
               auc_by_model={k: dict(mean_auc_app2x=round(float(v.auc_app2x.mean()), 4),
                                     mean_auc_own=round(float(v.auc_own.mean()), 4))
                             for k, v in pd.DataFrame(auc_rows).groupby(["trainset", "model"])
                             for k in [f"{k[0]}|{k[1]}"]},
               note="BH across all families is done at the end (PREREG); q_family is this family's own BH, for reference.")
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str))
    (HERE / "recipes.json").write_text(json.dumps(recipes, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_with_filtering", "join", "baseline")},
                     default=str, indent=1))


if __name__ == "__main__":
    {"fit": cmd_fit, "report": cmd_report, "newfeat": cmd_newfeat, "r200": cmd_r200}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
