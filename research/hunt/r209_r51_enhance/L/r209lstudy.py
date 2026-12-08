"""R209 family L (PREREG.md, Amendment L): learned scores (logistic, boosted trees, R197's ResMLP, a rank ensemble) on
R200's R51 features, used to skip the weakest app trades or to size 2 lots / 1 lot, judged on the app's own R51 trades in
three blocks (T1 Apr - Dec 2025, T2 Jan - Jun 2026, T3 Jul - 13 Nov 2026) at 2x.

    env $X python3 research/hunt/r209_r51_enhance/L/r209lbase.py          # first: the baseline's 2x nets (own process)
    OMP_NUM_THREADS=1 python3 -I research/hunt/r209_r51_enhance/L/r209lstudy.py fit      # scores -> ~/.cache/iraalgo/r209/L
    OMP_NUM_THREADS=1 python3 -I research/hunt/r209_r51_enhance/L/r209lstudy.py report   # registry.csv, results.json, recipes.json

Every block's models and thresholds are fixed on rows dated before its cut-off (the 5th trading day before its first
day). Trade lists and scores stay in ~/.cache (outside git). Signal source: the index (R51's own 5-minute Donchian-20
break); the option is bought; option-chain columns are context only. Plain-English notes, 1 Dec 2026.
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
import r197nn as NN  # noqa: E402  (R197's ResMLP and Scaler, unchanged)
import robust as RB  # noqa: E402

CACHE = Path(os.environ.get("R209L_OUT", "~/.cache/iraalgo/r209/L")).expanduser()
R200 = Path("~/.cache/iraalgo/r200").expanduser()
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
KEY = ["und", "day", "er", "side"]
EMBARGO = 5
BLOCKS = {"T1": (date(2025, 4, 1), date(2025, 12, 31)), "T2": (date(2026, 1, 1), date(2026, 6, 30)),
          "T3": (date(2026, 7, 1), date(2026, 11, 13))}
INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
NUMERIC = ("f_brk_atr", "f_wick", "f_body", "f_ret5", "f_ret15", "f_ret60", "f_day_range", "f_gap", "f_prev_range",
           "f_dist_high", "f_dist_low", "f_breadth5", "f_breadth15", "f_vix", "f_vix_chg", "f_atm_iv",
           "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
           "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "f_minute", "f_dte", "f_monthly",
           "f_weekday", "f_era")                       # R199's R72_NUMERIC (R200's BASE_NUM)
NEW = ("n_same_today", "n_opp_today", "since_same", "first_same", "ch_atr", "twap_dist", "open_dist", "lead_others",
       "rel_ret15", "nifty_ret15")                     # R200's causal features (r51feat.py)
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
    """R200's "new" design: R199's 31 numeric features, five index flags, side, R200's ten causal features."""
    cols = [df[c].astype(float).values for c in NUMERIC]
    cols += [(df["und"].astype(str).values == u).astype(float) for u in INDICES]
    cols.append((df["side"].astype(str).values == "C").astype(float))
    cols += [df[c].astype(float).values for c in NEW]
    return np.column_stack(cols)


def _pick(df, a, b):
    """Column a, falling back to b where a is missing (the 1-ITM label, ATM where the 1-ITM is missing)."""
    x = df[a].astype(float)
    return x.where(x.notna(), df[b].astype(float))


def raw_labels(df: pd.DataFrame) -> dict:
    """{label: float array with NaN where unknown} on R200's raw rows."""
    out = {"app": df["ref_app_2x_itm1"].astype(float), "r15": _pick(df, "ret15_itm1", "ret15"),
           "r30": _pick(df, "ret30_itm1", "ret30"), "bx1": _pick(df, "ref_x1_2x_itm1", "ref_x1_2x"),
           "tb": df["ref_own_2x"].astype(float)}
    return {k: np.where(v.notna(), (v > 0).astype(float), np.nan) for k, v in out.items()}


def load_raw() -> pd.DataFrame:
    df = pd.read_parquet(R200 / "r51_dataset.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    nf = pd.read_parquet(R200 / "r51" / "newfeat.parquet")
    nf["day"] = pd.to_datetime(nf.day).dt.date
    df = df.merge(nf, on=KEY, how="left")
    return df.sort_values(KEY, kind="mergesort").reset_index(drop=True)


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
    t = pd.DataFrame(json.loads(TRADES.read_text())["R51"])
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
                         p_paired=RB.sign_flip_p((vd - bd).sort_index().values))
    out["goal"] = all(out[b]["goal"] for b in BLOCKS)
    return out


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
                    ev2, ev1 = evaluate(tr, per, use, "net2"), evaluate(tr, per, use, "net1")
                    nb = [variant(tr, fits, trainset, lab, model, use, shift=s)
                          for s in ((-0.05, 0.05) if use == "skip" else SIZE_NB)]
                    nb_ok = all(evaluate(tr, p, use, "net2")["goal"] for p in nb)
                    row = dict(variant=name, family="L", use=use, model=model, label=lab, trainset=trainset,
                               goal=ev2["goal"], neighbours_ok=nb_ok)
                    for blk in BLOCKS:
                        e, e1 = ev2[blk], ev1[blk]
                        row.update({f"{blk}_trades": e["trades"], f"{blk}_win": round(e["win"], 4),
                                    f"{blk}_net": round(e["net"]), f"{blk}_base_win": round(e["base_win"], 4),
                                    f"{blk}_base_net": round(e["base_net"]), f"{blk}_avg_lots": round(e["avg_lots"], 3),
                                    f"{blk}_q": per[blk]["q"], f"{blk}_met_on_train": per[blk]["met_on_train"],
                                    f"{blk}_no_filtering": e["no_filtering"], f"{blk}_goal": e["goal"],
                                    f"{blk}_win_1x": round(e1["win"], 4), f"{blk}_net_1x": round(e1["net"])})
                    p2, p1 = ev2["pooled"], ev1["pooled"]
                    row.update(net=round(p2["net"]), lots=p2["lots"], net_per_lot=round(p2["net_per_lot"], 1),
                               pf=None if p2["pf"] is None else round(p2["pf"], 3), max_dd=round(p2["max_dd"]),
                               base_max_dd=round(p2["base_max_dd"]),
                               payoff=None if p2["payoff"] is None else round(p2["payoff"], 3),
                               be_win=None if p2["be_win"] is None else round(p2["be_win"], 4),
                               p_paired=round(p2["p_paired"], 5), net_1x=round(p1["net"]),
                               net_per_lot_1x=round(p1["net_per_lot"], 1),
                               no_filtering_any=any(ev2[b]["no_filtering"] for b in BLOCKS))
                    rows.append(row)
                    recipes[name] = dict(
                        use=use, model=model, label=lab, trainset=trainset, features="R200 'new' design (r209lstudy.design)",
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
    res = dict(variants=len(reg), meeting_goal=int(reg.goal.sum()), meeting_goal_with_filtering=int(len(goal)),
               baseline=dict(blocks={b: dict(trades=v["trades"], win=round(v["win"], 4), net=round(v["net"])) for b, v in
                                     base.items()}, pooled=pooled_base),
               join=dict(trades=int(len(tr)), joined=int((tr.ri >= 0).sum()),
                         rate=round(float((tr.ri >= 0).mean()), 4), imputed_2x=int(tr.imputed2x.sum())),
               top20=json.loads(goal.head(20).to_json(orient="records")),
               near_misses=json.loads(reg.assign(nb=reg[[f"{b}_goal" for b in BLOCKS]].sum(axis=1))
                                      .query("nb >= 2 and not no_filtering_any").head(20).to_json(orient="records")),
               blocks_met=reg[[f"{b}_goal" for b in BLOCKS]].sum().to_dict(),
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
    {"fit": cmd_fit, "report": cmd_report}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
