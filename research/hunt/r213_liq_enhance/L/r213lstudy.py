"""R213 family L (../PREREG_L.md): learned scores (logistic, boosted trees, R197's ResMLP, a rank ensemble) on R200's
Liquidity F1 features, used to skip the weakest app trades or to size 2 lots / 1 lot, judged on the app's own Liquidity
15+5 trades in three blocks (T1 Apr - Dec 2025, T2 Jan - Jun 2026, T3 Jul - 13 Nov 2026) at the primary 2x (R186 SLIP2,
levels at SLIP2) with whole lots priced at the k-lot quantity. Mirrors R211's family L (R72) with R211 C's 2x-level fix and
R211 W's whole lots. Also R200's three Liquidity finalists as named rows, re-checked per block.

    python3 research/hunt/r213_liq_enhance/L/r213lfeat.py                 # features (R200's holdout path)
    env $X python3 research/hunt/r213_liq_enhance/L/r213lbase.py          # whole-lot 2x / 1x nets (own process)
    OMP_NUM_THREADS=1 python3 -I research/hunt/r213_liq_enhance/L/r213lstudy.py fit      # -> ~/.cache/iraalgo/r213/L/fits.pkl
    OMP_NUM_THREADS=1 python3 -I research/hunt/r213_liq_enhance/L/r213lstudy.py r200     # R200's finalists per block
    OMP_NUM_THREADS=1 python3 -I research/hunt/r213_liq_enhance/L/r213lstudy.py report   # registry.csv, results.json

Every block's models and thresholds are fixed on rows dated before its cut-off (the 5th trading day before its first
day). Signal source: the index (Liquidity's sweep / reclaim on the index bars); the option is bought; option-chain
columns are context only. Plain-English notes, 1 Dec 2026.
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
sys.path.insert(0, str(HUNT / "r200_overnight" / "liq"))
import r197nn as NN  # noqa: E402  (R197's ResMLP and Scaler, unchanged)
import robust as RB  # noqa: E402
import r200feat as FT  # noqa: E402  (R200's Liquidity new-feature names)
import r200run as R200  # noqa: E402  (R200's Liquidity FIT / FSETS / matrix / labels, unchanged)

M199 = R200.M
CACHE = Path(os.environ.get("R213L_OUT", "~/.cache/iraalgo/r213/L")).expanduser()
KEY = ["und", "day", "er", "side", "book"]
EMBARGO = 5
PRE = (date(2024, 11, 20), date(2025, 3, 31))
BLOCKS = {"T1": (date(2025, 4, 1), date(2025, 12, 31)), "T2": (date(2026, 1, 1), date(2026, 6, 30)),
          "T3": (date(2026, 7, 1), date(2026, 11, 13))}
INDICES = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
FEATS = list(M199.LIQ_FEATURES) + list(FT.NEW_ALL)          # R200's F1 numeric part (37 + 13)
LABELS = ("app", "r15", "r30", "barrier", "own")
TRAINSETS = ("raw", "app")
MODELS = ("lr", "hgb", "nn", "ens")
USES = ("skip", "size")
SEEDS = (0, 1, 2)
QS = tuple(round(0.10 + 0.05 * k, 2) for k in range(11))     # 0.10 ... 0.60
WIN_BAR = 0.50
SIZE_Q = 1.0 / 3.0
SIZE_NB = (0.25, 5.0 / 12.0)
N_OOF = 3
N_RANDOM = 1000
QS65 = tuple(round(0.10 + 0.05 * k, 2) for k in range(13))   # 0.10 ... 0.70 (Addendum B)
KEEP_Q = {"keep50": 0.50, "keep40": 0.60, "keep30": 0.70}
USES65 = ("skip65",) + tuple(KEEP_Q)
WIN65 = 0.65
R200_ROWS = ("SC_lr_c001_app29_pos_F0_size", "SC_hgb_app29_pos_F2_size", "SC_lr_app29_pos_F0_size")


# ================================================================================================ data
def design(df: pd.DataFrame) -> np.ndarray:
    """R200's F1: R199's 37 Liquidity features, R200's 13 new ones, five index one-hots, side (+1 call / -1 put)."""
    cols = [df[f].astype(float).values for f in FEATS]
    cols += [(df["und"].astype(str).values == u).astype(float) for u in INDICES]
    cols.append(np.where(df["side"].values == "C", 1.0, -1.0))
    return np.column_stack(cols)


def _pick(df, a, b):
    x = df[a].astype(float)
    return x.where(x.notna(), df[b].astype(float))


def raw_labels(df: pd.DataFrame) -> dict:
    """{label: float array, NaN where unknown}. `app` = the app exit's primary 2x net (levels at SLIP2) from
    r213lbase's candidates; r15 / r30 = the 1-ITM's 2x-cost return (ATM fallback); barrier = R29's X1 at 2x;
    own = R196's port of Liquidity's own exits at 2x."""
    out = {"app": df["app2x"].astype(float), "r15": _pick(df, "ret15_itm1", "ret15"),
           "r30": _pick(df, "ret30_itm1", "ret30"), "barrier": df["x1_net_2x"].astype(float),
           "own": df["app29_net_2x"].astype(float)}
    return {k: np.where(v.notna(), (v > 0).astype(float), np.nan) for k, v in out.items()}


def load_raw() -> pd.DataFrame:
    """R199's Liquidity dataset to 13 Nov 2026 with R200's new features (r213lfeat) and the app label (r213lbase)."""
    df = pd.read_parquet(CACHE / "liq_full.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    df["side"] = np.where(df["side"].astype(int) > 0, "C", "P")
    df["er"] = df["entry_row"].astype(int)
    df["book"] = df["minutes"].astype(int)
    c = pd.read_parquet(CACHE / "cands2x.parquet")
    c["day"] = pd.to_datetime(c.day).dt.date
    c = c.drop_duplicates(KEY)
    df = df.merge(c[KEY + ["net2"]].rename(columns={"net2": "app2x"}), on=KEY, how="left", validate="many_to_one")
    df = df.sort_values(["day", "signal_minute", "und", "book", "side"], kind="mergesort").reset_index(drop=True)
    return df


def join(trades: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    r = raw[KEY].copy()
    r["ri"] = np.arange(len(raw))
    assert not r.duplicated(KEY).any(), "raw key not unique"
    out = trades.merge(r, on=KEY, how="left")
    assert len(out) == len(trades)
    out["ri"] = out["ri"].fillna(-1).astype(int)
    return out


def load_trades(raw: pd.DataFrame) -> pd.DataFrame:
    t = pd.read_parquet(CACHE / "base_lots.parquet")
    t["day"] = pd.to_datetime(t.day).dt.date
    t = t.rename(columns={"net_s2_1": "n2_1", "net_s2_2": "n2_2", "net_1x_1": "n1_1", "net_1x_2": "n1_2"})
    t["net2"] = t["n2_1"]
    return join(t, raw)


def calendar(days) -> list:
    return sorted(set(days))


def cutoff(cal: list, start: date, embargo: int = EMBARGO) -> date:
    before = [d for d in cal if d < start]
    return before[-embargo] if len(before) >= embargo else start


# ================================================================================================ models
class Fitted:
    """lr, hgb and nn fitted on one training set; `predict(X)` gives all four models' scores (ens = mean of the three
    ranks against each model's own training scores). Missing inputs: training medians (r197nn.Scaler) for lr / nn; hgb
    takes NaN natively."""

    def __init__(self, X, y, days, small: bool, seeds=SEEDS, nn_epochs=60):
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.linear_model import LogisticRegression
        self.sc = NN.Scaler().fit(X)
        Z = self.sc.transform(X)
        self.lr = LogisticRegression(C=0.05, max_iter=2000).fit(Z, y)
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


def train_rows(raw, tr, ylab, trainset, lab, before, exclude=None) -> np.ndarray:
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


def label_for(raw, tr, ylab, trainset, lab, idx) -> np.ndarray:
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
    u = sorted(set(days_tr))
    parts = np.array_split(np.arange(len(u)), k)
    return [(u[p[0]], u[p[-1]]) for p in parts if len(p)]


def block_fit(raw, X, tr, ylab, cal, trainset, lab, blk, **kw) -> dict:
    start, _ = BLOCKS[blk]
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
def choose_skip_q(oof, net2_scored, net2_unscored, qs=QS, bar=WIN_BAR) -> tuple:
    """(q, cut, met) from training rows only: the first q whose kept trades (scored >= cut, plus every unscored trade) win
    >= max(the training baseline's win, 50%) at 2x; else the q with the best training win (ties: smaller q)."""
    allnet = np.r_[net2_scored, net2_unscored]
    target = max(float((allnet > 0).mean()), bar)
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


def choose_skip65_q(oof, net2_scored, net2_unscored, qs=QS65, bar=WIN65) -> tuple:
    """Addendum B: (q, cut, met) from training rows only: the first q whose kept training trades win >= 65% with net > 0;
    else the q with the best training win among those with training net > 0 (else the best win of all; ties: smaller q)."""
    best, best_any = None, None
    for q in qs:
        cut = float(np.quantile(oof, q))
        kept = np.r_[net2_scored[oof >= cut], net2_unscored]
        wr = float((kept > 0).mean()) if len(kept) else 0.0
        pos = bool(kept.sum() > 0)
        if wr >= bar and pos:
            return q, cut, True
        if pos and (best is None or wr > best[2] + 1e-12):
            best = (q, cut, wr)
        if best_any is None or wr > best_any[2] + 1e-12:
            best_any = (q, cut, wr)
    b = best or best_any
    return b[0], b[1], False


def kind(use: str) -> str:
    """Every skip flavour takes 1 lot and skips below its cut."""
    return "size" if use == "size" else "skip"


def lots_for(use: str, scores, cut: float) -> np.ndarray:
    use = kind(use)
    s = np.asarray(scores, float)
    if use == "skip":
        return np.where(np.isnan(s) | (s >= cut), 1, 0)
    return np.where(np.isnan(s) | (s >= cut), 2, 1)


def whole_lot_net(n_1, n_2, lots) -> np.ndarray:
    """Each trade's net at its own whole lots: the k = 2 price for 2 lots, the k = 1 price for 1, 0 when skipped."""
    lots = np.asarray(lots)
    assert np.isin(lots, (0, 1, 2)).all(), "whole lots only"
    return np.where(lots == 2, n_2, np.where(lots == 1, n_1, 0.0))


def same_lots_base(n_1, n_2, lots) -> np.ndarray:
    """The baseline with the same count of 2-lot trades placed at random, as its exact expectation per trade."""
    pi = float((np.asarray(lots) == 2).mean()) if len(lots) else 0.0
    return (1.0 - pi) * np.asarray(n_1) + pi * np.asarray(n_2)


def random_draws(n_1, n_2, n_two: int, n=N_RANDOM, seed=213) -> np.ndarray:
    """Totals of n random placements of n_two 2-lot trades among the block's trades (the rest at 1 lot)."""
    rng = np.random.default_rng(seed)
    d = np.asarray(n_2) - np.asarray(n_1)
    base = float(np.sum(n_1))
    return np.array([base + d[rng.permutation(len(d))[:n_two]].sum() for _ in range(n)])


def block_eval(n_1, n_2, lots, use) -> dict:
    lots = np.asarray(lots)
    net = whole_lot_net(n_1, n_2, lots)
    taken = lots > 0
    if use == "skip":
        win = float((net[taken] > 0).mean()) if taken.any() else 0.0
    else:
        w_all = float((net > 0).mean()) if len(net) else 0.0
        two = lots == 2
        w2 = float((net[two] > 0).mean()) if two.any() else w_all
        win = min(w_all, w2)
    return dict(trades=int(taken.sum()), win=win, net=float(net.sum()), lots=float(lots.sum()),
                n_two=int((lots == 2).sum()), avg_lots=float(lots.sum() / len(lots)) if len(lots) else 0.0)


def _mask(tr, lo, hi):
    return ((tr.day >= lo) & (tr.day <= hi)).values


def evaluate(tr, per, use, cost="2", draws=False) -> dict:
    """Per block and pooled at `cost` ("2" = primary 2x, "1" = 1x). Same-lots baseline: 1 lot (skip) or the random
    placement's expectation (size)."""
    use = kind(use)
    out, vd_l, bd_l, vn_l, vl_l, b2_l = {}, [], [], [], [], []
    rnd_tot = np.zeros(N_RANDOM) if draws else None
    for blk, (lo, hi) in BLOCKS.items():
        m = _mask(tr, lo, hi)
        n_1, n_2 = tr[f"n{cost}_1"].values[m], tr[f"n{cost}_2"].values[m]
        lots = np.asarray(per[blk]["lots"])
        e = block_eval(n_1, n_2, lots, use)
        base_same = n_1 if use == "skip" else same_lots_base(n_1, n_2, lots)
        e.update(base_win=float((n_1 > 0).mean()), base_net=float(base_same.sum()), base1_net=float(n_1.sum()),
                 base2_net=float(n_2.sum()), base2_win=float((n_2 > 0).mean()), kept_share=float((lots > 0).mean()),
                 no_filtering=bool(use == "skip" and (lots > 0).mean() > 0.95))
        e["goal"] = bool(e["win"] >= max(e["base_win"], WIN_BAR) and e["net"] > e["base_net"])
        e["goal65"] = bool(e["win"] >= WIN65 and e["net"] > 0)
        e["win_up_net_kept"] = bool(e["win"] >= e["base_win"] + 0.03 and e["net"] >= 0.95 * e["base_net"])
        if draws and use == "size":
            r = random_draws(n_1, n_2, e["n_two"], seed=213 + list(BLOCKS).index(blk))
            rnd_tot += r
            e["random_pct"] = float((r < e["net"]).mean())
        out[blk] = e
        d = tr.day.values[m]
        net = whole_lot_net(n_1, n_2, lots)
        vd_l.append(pd.Series(net).groupby(d).sum())
        bd_l.append(pd.Series(base_same).groupby(d).sum())
        b2_l.append(pd.Series(n_2).groupby(d).sum())
        vn_l.append(net)
        vl_l.append(lots)
    vd, bd = pd.concat(vd_l).sort_index(), pd.concat(bd_l).sort_index()
    vn, vl = np.concatenate(vn_l), np.concatenate(vl_l)
    pl = (vn / np.where(vl > 0, vl, 1))[vl > 0]
    w, lz = pl[pl > 0], pl[pl < 0]
    payoff = float(w.mean() / -lz.mean()) if len(w) and len(lz) else None
    loss = -vn[vn < 0].sum()
    out["pooled"] = dict(net=float(vn.sum()), lots=float(vl.sum()), trades=int((vl > 0).sum()),
                         net_per_lot=float(vn.sum() / vl.sum()), pf=float(vn[vn > 0].sum() / loss) if loss > 0 else None,
                         max_dd=RB.max_drawdown(vd), base_max_dd=RB.max_drawdown(bd), payoff=payoff,
                         be_win=(1.0 / (1.0 + payoff)) if payoff else None,
                         p_paired=RB.sign_flip_p((vd - bd).values), _vd=vd, _bd=bd,
                         p_vs_2lot=RB.sign_flip_p((vd - pd.concat(b2_l).sort_index()).values))
    if draws and use == "size":
        out["pooled"]["random_pct"] = float((rnd_tot < vn.sum()).mean())
        out["pooled"]["random_mean"] = float(rnd_tot.mean())
    out["goal"] = all(out[b]["goal"] for b in BLOCKS)
    out["goal65"] = all(out[b]["goal65"] for b in BLOCKS)
    out["net_pos_all"] = all(out[b]["net"] > 0 for b in BLOCKS)
    out["min_win"] = min(out[b]["win"] for b in BLOCKS)
    out["win_up_net_kept"] = all(out[b]["win_up_net_kept"] for b in BLOCKS)
    return out


def variant(tr, fits, trainset, lab, model, use, shift=0.0) -> dict:
    per = {}
    for blk, (lo, hi) in BLOCKS.items():
        r = fits[f"{trainset}|{lab}|{blk}"]
        trn = tr[tr.day < r["cut"]]
        oof = r["oof"][model]
        net_sc = trn.set_index("i").loc[r["train_i"], "net2"].values
        net_un = trn[trn.ri < 0].net2.values
        if use in KEEP_Q:
            q, met = round(KEEP_Q[use] + shift, 2), None
            cut = float(np.quantile(oof, q))
        elif use in ("skip", "skip65"):
            q, cut, met = (choose_skip_q if use == "skip" else choose_skip65_q)(oof, net_sc, net_un)
            if shift:
                q = round(q + shift, 2)
                cut = float(np.quantile(oof, q))
        else:
            q, met = (SIZE_Q if not shift else shift), None
            cut = float(np.quantile(oof, q))
        m = _mask(tr, lo, hi)
        s = np.full(len(tr), np.nan)
        s[r["test_i"]] = r["test_scores"][model]
        per[blk] = dict(q=q, cut=cut, met_on_train=met, lots=lots_for(use, s[m], cut), cut_day=str(r["cut"]))
    return per


# ================================================================================================ AUC
def fast_auc(y, s) -> float:
    y, s = np.asarray(y, float), np.asarray(s, float)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(s)
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def boot_auc(y, s, days, n=2000, seed=197) -> dict:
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
                out[key] = block_fit(raw, X, tr, ylab, cal, trainset, lab, blk)
                print(key, "train rows", out[key]["n_train"], f"{time.time() - t0:.0f}s", flush=True)
    pd.to_pickle(out, CACHE / "fits.pkl")


def r200_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """The raw frame as R200's code expects it (day Timestamp, side +1 / -1)."""
    df = raw.copy()
    df["day"] = pd.to_datetime(df["day"])
    df["side"] = np.where(raw["side"].values == "C", 1, -1)
    return df


def r200_block(df: pd.DataFrame, vid: str, blk: str) -> dict:
    """R200's recipe unchanged (r200holdout.apply's steps): train on every raw row before R199's cut-off for the block
    (label app29_pos known), FIT[model] with its own grids, cut = the 1/3 quantile of the training scores; returns every
    row's score from the cut-off on and the training scores' quantiles."""
    v = next(x for x in R200.variants() if x["id"] == vid)
    days = df["day"].values.astype("datetime64[D]")
    cut_day = M199.train_cutoff(np.unique(days), pd.Timestamp(BLOCKS[blk][0]))
    tr = days < cut_day
    feats = R200.FSETS[v["feats"]] if isinstance(v["feats"], str) else v["feats"]
    X = R200.matrix(df, feats)
    lab, binary = R200.make_label(df, v["label"])
    trl = tr & np.isfinite(lab)
    assert (days[trl] < cut_day).all(), "fold leak"
    f = R200.FIT[v["model"]](X[trl], lab[trl], df["day"].values[trl], binary=binary)
    trs = f(X[trl])
    sc = np.full(len(df), np.nan)
    te = ~tr
    sc[te] = f(X[te])
    return dict(cut_day=str(pd.Timestamp(cut_day).date()), scores=sc, q={c: float(np.quantile(trs, c)) for c in
                                                                          (SIZE_Q,) + SIZE_NB}, n_train=int(trl.sum()))


def cmd_r200():
    raw = load_raw()
    df = r200_frame(raw)
    out = {}
    t0 = time.time()
    for vid in R200_ROWS:
        for blk in BLOCKS:
            out[f"{vid}|{blk}"] = r200_block(df, vid, blk)
            print(vid, blk, out[f"{vid}|{blk}"]["n_train"], f"{time.time() - t0:.0f}s", flush=True)
    pd.to_pickle(out, CACHE / "r200.pkl")


def r200_variant(tr, r2, vid, c) -> dict:
    per = {}
    for blk, (lo, hi) in BLOCKS.items():
        m = _mask(tr, lo, hi)
        ri = tr.ri.values[m]
        sc = r2[f"{vid}|{blk}"]["scores"]
        s = np.where(ri >= 0, sc[np.maximum(ri, 0)], np.nan)
        cut = r2[f"{vid}|{blk}"]["q"][c]
        per[blk] = dict(q=round(c, 4), cut=cut, met_on_train=None, lots=lots_for("size", s, cut),
                        cut_day=r2[f"{vid}|{blk}"]["cut_day"])
    return per


def r200_raw_test(raw, r2, vid) -> dict:
    """R200's own ranking test per block: every raw row with app29 2x known, sized 2 / 1 against all rows at the same
    average lots (sum over overlapping signals: not an account)."""
    out, allv = {}, []
    d = raw["day"].values
    x = raw["app29_net_2x"].astype(float).values
    for blk, (lo, hi) in BLOCKS.items():
        m = (d >= lo) & (d <= hi) & np.isfinite(x)
        sc = r2[f"{vid}|{blk}"]["scores"][m]
        lots = np.where(sc < r2[f"{vid}|{blk}"]["q"][SIZE_Q], 1.0, 2.0)
        avg = float(lots.mean())
        diff = x[m] * lots - x[m] * avg
        ds = pd.Series(diff).groupby(d[m]).sum().sort_index()
        allv.append(ds)
        out[blk] = dict(rows=int(m.sum()), avg_lots=round(avg, 3), sized=round(float((x[m] * lots).sum())),
                        base=round(float((x[m] * avg).sum())), diff=round(float(diff.sum())),
                        p=round(RB.sign_flip_p(ds.values), 5))
    a = pd.concat(allv)
    out["pooled"] = dict(diff=round(float(a.sum())), days=int(len(a)), p=round(RB.sign_flip_p(a.values), 5),
                         blocks_beaten=int(sum(out[b]["diff"] > 0 for b in BLOCKS)))
    return out


def make_row(tr, name, per, nb, use, meta) -> dict:
    ev2, ev1 = evaluate(tr, per, use, "2", draws=True), evaluate(tr, per, use, "1")
    nbe = [evaluate(tr, p, use, "2") for p in nb]
    nb_ok = all(e["goal"] for e in nbe)
    net_all = all(ev2[b]["net"] > ev2[b]["base_net"] for b in BLOCKS)
    row = dict(variant=name, family="L", use=use, **meta, goal=ev2["goal"], neighbours_ok=nb_ok,
               win_up_net_kept=ev2["win_up_net_kept"], net_beats_base_every_block=net_all,
               neighbours_net_ok=all(e[b]["net"] > e[b]["base_net"] for e in nbe for b in BLOCKS),
               goal65=ev2["goal65"], net_pos_every_block=ev2["net_pos_all"], min_block_win=round(ev2["min_win"], 4),
               neighbours_goal65=all(e["goal65"] for e in nbe))
    for blk in BLOCKS:
        e, e1 = ev2[blk], ev1[blk]
        row.update({f"{blk}_trades": e["trades"], f"{blk}_two_lot": e["n_two"], f"{blk}_win": round(e["win"], 4),
                    f"{blk}_net": round(e["net"]), f"{blk}_base_win": round(e["base_win"], 4),
                    f"{blk}_base_net": round(e["base_net"]), f"{blk}_base1_net": round(e["base1_net"]),
                    f"{blk}_base2_net": round(e["base2_net"]), f"{blk}_random_pct": e.get("random_pct"),
                    f"{blk}_q": per[blk]["q"], f"{blk}_met_on_train": per[blk]["met_on_train"],
                    f"{blk}_no_filtering": e["no_filtering"], f"{blk}_goal": e["goal"],
                    f"{blk}_win_1x": round(e1["win"], 4), f"{blk}_net_1x": round(e1["net"]),
                    f"{blk}_base_net_1x": round(e1["base_net"])})
    p2, p1 = ev2["pooled"], ev1["pooled"]
    row.update(trades=p2["trades"], net=round(p2["net"]), base_net=round(sum(ev2[b]["base_net"] for b in BLOCKS)),
               base1_net=round(sum(ev2[b]["base1_net"] for b in BLOCKS)),
               base2_net=round(sum(ev2[b]["base2_net"] for b in BLOCKS)), lots=p2["lots"],
               net_per_lot=round(p2["net_per_lot"], 1), pf=None if p2["pf"] is None else round(p2["pf"], 3),
               max_dd=round(p2["max_dd"]), base_max_dd=round(p2["base_max_dd"]),
               payoff=None if p2["payoff"] is None else round(p2["payoff"], 3),
               be_win=None if p2["be_win"] is None else round(p2["be_win"], 4), p_paired=round(p2["p_paired"], 5),
               p_vs_2lot=round(p2["p_vs_2lot"], 5) if use == "size" else None,
               random_pct=p2.get("random_pct"), random_mean=None if p2.get("random_mean") is None else round(p2["random_mean"]),
               net_1x=round(p1["net"]), base_net_1x=round(sum(ev1[b]["base_net"] for b in BLOCKS)),
               net_per_lot_1x=round(p1["net_per_lot"], 1),
               no_filtering_any=any(ev2[b]["no_filtering"] for b in BLOCKS))
    if ev2["goal"] or net_all:
        mv, mb = RB.mc_days(p2["_vd"].values, n=2000), RB.mc_days(p2["_bd"].values, n=2000)
        row.update(mc_dd_p95=mv["dd_p95"], base_mc_dd_p95=mb["dd_p95"], mc_p_loss=mv["p_loss"])
    return row


def baseline_report(tr) -> dict:
    out = {}
    for name, (lo, hi) in dict(pre_T1=PRE, **BLOCKS).items():
        m = _mask(tr, lo, hi)
        r = {}
        for c in ("2", "1"):
            for k in (1, 2):
                n = tr[f"n{c}_{k}"].values[m]
                r[f"{'2x' if c == '2' else '1x'}_{k}lot"] = dict(trades=int(m.sum()), win=round(float((n > 0).mean()), 4),
                                                                 net=round(float(n.sum())))
        out[name] = r
    m = np.zeros(len(tr), bool)
    for lo, hi in BLOCKS.values():
        m |= _mask(tr, lo, hi)
    n = tr["n2_1"].values[m]
    ds = pd.Series(n).groupby(tr.day.values[m]).sum().sort_index()
    w, lz = n[n > 0], n[n < 0]
    out["T1_T3_2x_1lot"] = dict(trades=int(m.sum()), win=round(float((n > 0).mean()), 4), net=round(float(n.sum())),
                                max_dd=round(RB.max_drawdown(ds)), payoff=round(float(w.mean() / -lz.mean()), 3),
                                be_win=round(float(1 / (1 + w.mean() / -lz.mean())), 4),
                                pf=round(float(w.sum() / -lz.sum()), 3))
    out["all_2x_1lot_total"] = round(float(tr.n2_1.sum()))
    out["all_2x_2lot_total"] = round(float(tr.n2_2.sum()))
    out["r212_check"] = "equal to R212's Liquidity 2x (Rs 1,43,311 / 3,34,096): asserted in r213lbase"
    return out


def cmd_report():
    raw = load_raw()
    tr = load_trades(raw)
    fits = pd.read_pickle(CACHE / "fits.pkl")
    ylab = raw_labels(raw)
    rows, recipes, auc_rows = [], {}, []
    for trainset in TRAINSETS:
        for lab in LABELS:
            for model in MODELS:
                for use in USES + USES65:
                    name = f"L_{use}_{model}_{lab}_{trainset}"
                    per = variant(tr, fits, trainset, lab, model, use)
                    nb = [variant(tr, fits, trainset, lab, model, use, shift=x)
                          for x in ((-0.05, 0.05) if use != "size" else SIZE_NB)]
                    rows.append(make_row(tr, name, per, nb, use, dict(model=model, label=lab, trainset=trainset)))
                    recipes[name] = dict(use=use, model=model, label=lab, trainset=trainset, features="R200 F1",
                                         blocks={b: dict(train_before=per[b]["cut_day"], q=per[b]["q"], cut=per[b]["cut"],
                                                         met_on_train=per[b]["met_on_train"],
                                                         n_train_rows=fits[f"{trainset}|{lab}|{b}"]["n_train"])
                                                 for b in BLOCKS})
            for model in MODELS:
                ts, ys, ya, dd = [], [], [], []
                for blk, (lo, hi) in BLOCKS.items():
                    r = fits[f"{trainset}|{lab}|{blk}"]
                    j = tr[_mask(tr, lo, hi) & (tr.ri >= 0).values]
                    s = pd.Series(r["test_scores"][model], index=r["test_i"]).loc[j.i.values].values
                    ts.append(s)
                    ys.append(ylab[lab][j.ri.values] if lab != "app" else (j.net2.values > 0).astype(float))
                    ya.append((j.net2.values > 0).astype(float))
                    dd.append(j.day.values)
                s, yl, ap, d = map(np.concatenate, (ts, ys, ya, dd))
                ok = np.isfinite(yl)
                a_own, a_app = boot_auc(yl[ok], s[ok], d[ok]), boot_auc(ap, s, d)
                auc_rows.append(dict(model=model, label=lab, trainset=trainset, auc_own=a_own["auc"], own_lo=a_own["lo"],
                                     own_hi=a_own["hi"], n_own=a_own["n"], auc_app2x=a_app["auc"], app_lo=a_app["lo"],
                                     app_hi=a_app["hi"], n_app=a_app["n"]))
    r2 = pd.read_pickle(CACHE / "r200.pkl")
    r200_raw, r200_auc = {}, {}
    for vid in R200_ROWS:
        name = f"L_R200_{vid}"
        per = r200_variant(tr, r2, vid, SIZE_Q)
        nb = [r200_variant(tr, r2, vid, c) for c in SIZE_NB]
        rows.append(make_row(tr, name, per, nb, "size", dict(model=vid, label="app29_pos", trainset="raw")))
        recipes[name] = dict(use="size", model=f"R200 {vid} (r200run FIT / FSETS, unchanged)",
                             rule="2 lots; 1 lot below the 1/3 quantile of the training scores (unjoined: 2)",
                             blocks={b: dict(train_before=r2[f"{vid}|{b}"]["cut_day"], n_train_rows=r2[f"{vid}|{b}"]["n_train"])
                                     for b in BLOCKS})
        r200_raw[vid] = r200_raw_test(raw, r2, vid)
        ts, ap, d = [], [], []
        for blk, (lo, hi) in BLOCKS.items():
            j = tr[_mask(tr, lo, hi) & (tr.ri >= 0).values]
            ts.append(r2[f"{vid}|{blk}"]["scores"][j.ri.values])
            ap.append((j.net2.values > 0).astype(float))
            d.append(j.day.values)
        r200_auc[vid] = boot_auc(np.concatenate(ap), np.concatenate(ts), np.concatenate(d))
    reg = pd.DataFrame(rows)
    reg["q_family"] = RB.bh(reg.p_paired.values)
    reg = reg.sort_values("net_per_lot", ascending=False, kind="mergesort")
    reg.to_csv(HERE / "registry.csv", index=False)
    goal = reg[reg.goal & ~reg.no_filtering_any]
    auc_df = pd.DataFrame(auc_rows)
    res = dict(variants=len(reg), meeting_goal=int(reg.goal.sum()), meeting_goal_with_filtering=int(len(goal)),
               baseline=baseline_report(tr),
               join=dict(trades=int(len(tr)), joined=int((tr.ri >= 0).sum()), rate=round(float((tr.ri >= 0).mean()), 4),
                         by_und=tr.assign(j=tr.ri >= 0).groupby("und").j.mean().round(4).to_dict()),
               label_known_raw={k: int(np.isfinite(v).sum()) for k, v in ylab.items()},
               goal_rows=json.loads(goal.to_json(orient="records")),
               blocks_met=reg[[f"{b}_goal" for b in BLOCKS]].sum().to_dict(),
               goal65=dict(rows=json.loads(reg[reg.goal65].sort_values("net_per_lot", ascending=False)
                                           .to_json(orient="records")),
                           best_win_net_pos=json.loads(reg[reg.net_pos_every_block].sort_values(
                               "min_block_win", ascending=False).head(10).to_json(orient="records")),
                           variants_by_use=reg.use.value_counts().to_dict()),
               win_up_net_kept=reg[reg.win_up_net_kept & ~reg.no_filtering_any].variant.tolist(),
               r200_named=dict(raw_test=r200_raw, auc_app2x=r200_auc),
               auc=auc_rows,
               auc_by_model={f"{k[0]}|{k[1]}": dict(mean_auc_app2x=round(float(v.auc_app2x.mean()), 4),
                                                    mean_auc_own=round(float(v.auc_own.mean()), 4))
                             for k, v in auc_df.groupby(["trainset", "model"])},
               note="BH across all families is done at the end (PREREG); q_family is this family's own BH.")
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str))
    (HERE / "recipes.json").write_text(json.dumps(recipes, indent=1, default=str))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_with_filtering", "join",
                                          "baseline", "blocks_met")}, default=str, indent=1))


if __name__ == "__main__":
    {"fit": cmd_fit, "report": cmd_report, "r200": cmd_r200}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
