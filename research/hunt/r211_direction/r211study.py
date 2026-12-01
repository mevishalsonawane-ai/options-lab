"""R211 study (PREREG.md sections 4 - 9).

    python3 -I r211study.py wf lin       # M1 - M3 walk-forward, y15, the M3 ablation   -> preds/wf_*.parquet
    python3 -I r211study.py wf deep      # M4-DEEP walk-forward (half-year refits)
    python3 -I r211study.py wf seq       # M5-SEQ walk-forward
    python3 -I r211study.py wf summary   # metrics, model choice, T2's X, the rules' design side -> results/wf.json
    python3 -I r211study.py holdout      # writes results/HOLDOUT_READ first; final models; A + B -> results/holdout.json
    python3 -I r211study.py decide       # gates and BH -> results/decision.json

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import pickle
import shutil
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r211cfg as K  # noqa: E402
import r211lib as L  # noqa: E402

PREDS = K.OUT / "preds"
FOLD_MODELS = K.OUT / "models"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ================================================================================================ the table
def load(with_seq: bool = False):
    D = pd.read_parquet(K.OUT / "L3" / "L3_decisions.parquet")
    D["day"] = pd.to_datetime(D.day).dt.date
    cov = json.loads((K.RESULTS / "coverage.json").read_text())
    # the other indices in a fixed order (all six minus the target): x_<u>_rk -> x<j>_rk
    parts = []
    for und, g in D.groupby("und", sort=False):
        others = [u for u in K.ALL_IDX if u != und]
        ren = {f"x_{u}_{k}": f"x{j + 1}_{k}" for j, u in enumerate(others) for k in ("r5", "r15", "r60")}
        g = g.rename(columns=ren)
        parts.append(g.drop(columns=[c for c in g.columns if c.startswith("x_") and c not in ("x_up5", "x_up15")]))
    D = pd.concat(parts, ignore_index=True)
    for u in K.TARGETS:
        D[f"is_{u}"] = (D.und == u).astype(np.float32)
    g0 = cov["groups"]["NIFTY"]
    xr = [f"x{j}_{k}" for j in range(1, 6) for k in ("r5", "r15", "r60")]
    groups = {"B": [c for c in g0["B"] if not c.startswith("x_")] + xr + ["x_up5", "x_up15"] + [f"is_{u}" for u in K.TARGETS],
              "C": g0["C"], "D": g0["D"], "M": g0["M"], "N": g0["N"]}
    D["q"] = [L.quarter_of(d) for d in D.day]
    S = None
    if with_seq:
        S = np.zeros((len(D), K.SEQ_LEN, len(g0["_seq"])), dtype=np.float16)
        key = {(u, str(d), int(e)): i for i, (u, d, e) in enumerate(zip(D.und, D.day, D.e))}
        for f in sorted((K.OUT / "L4").glob("L4_seq_*.npz")):
            und = f.stem.split("_")[2]
            z = np.load(f)
            ix = np.array([key[(und, d, int(e))] for d, e in zip(z["day"], z["e"])])
            S[ix] = z["X"]
    return D, groups, S


def cols(groups, names) -> list[str]:
    out = []
    for g in names:
        out += groups[g]
    return out


ALLG = ("B", "C", "D", "M", "N")
SPEC = {"M1-LOG-B": ("LOG", ("B",)), "M2-LOG": ("LOG", ALLG), "M3-GBM": ("GBM", ALLG), "M4-DEEP": ("DEEP", ALLG),
        "M5-SEQ": ("SEQ", ALLG)}


def fit_lin(kind: str, Xtr, ytr, preds: list):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    import r211nets as NN
    if kind == "LOG":
        pp = NN.Prep().fit(Xtr)
        m = LogisticRegression(C=K.LOG_C, max_iter=2000)
        m.fit(pp.transform(Xtr), ytr)
        return [m.predict_proba(pp.transform(x))[:, 1] for x in preds], (m, pp)
    m = HistGradientBoostingClassifier(**K.GBM)
    m.fit(Xtr, ytr)
    return [m.predict_proba(x)[:, 1] for x in preds], (m, None)


def conf_thresholds(p_train: np.ndarray) -> dict:
    c = np.abs(np.asarray(p_train) - 0.5)
    return {str(x): float(np.quantile(c, 1 - x)) for x in K.X_GRID}


def usable(D):
    return np.isfinite(D.y30.to_numpy()) & (D.day >= K.TRAIN_FROM).to_numpy()


# ================================================================================================ walk-forward
def wf_fold_rows(D, ok, q, half):
    end = L.wf_train_end(q, half)
    tr = ok & (D.day < end).to_numpy()
    qn = date(q.year + (q.month == 10), (q.month % 12) + 3 if q.month != 10 else 1, 1)
    te = (D.period == "design").to_numpy() & (D.day >= q).to_numpy() & (D.day < qn).to_numpy()
    return tr, te


def wf_lin():
    D, groups, _ = load()
    ok = usable(D)
    PREDS.mkdir(parents=True, exist_ok=True)
    jobs = [("M1-LOG-B", "y30", ("B",)), ("M2-LOG", "y30", ALLG), ("M3-GBM", "y30", ALLG),
            ("M2-LOG", "y15", ALLG), ("M3-GBM", "y15", ALLG)]
    jobs += [(f"ABL-GBM-{'+'.join(g)}", "y30", g) for g in K.ABLATION if g != ALLG]
    for name, ycol, gs in jobs:
        kind = "LOG" if "LOG" in name else "GBM"
        X = D[cols(groups, gs)].to_numpy(np.float64)
        y = D[ycol].to_numpy()
        okk = ok & np.isfinite(y)
        out = np.full(len(D), np.nan)
        thr = {}
        for q in K.QUARTERS:
            tr, te = wf_fold_rows(D, okk, q, False)
            te &= np.isfinite(y)
            (pt, ptr), _ = fit_lin(kind, X[tr], y[tr], [X[te], X[tr]])
            out[te] = pt
            thr[str(q)] = conf_thresholds(ptr)
            log(name, ycol, q, "train", int(tr.sum()), "test", int(te.sum()))
        pd.DataFrame({"p": out}).to_parquet(PREDS / f"wf_{name}_{ycol}.parquet")
        (PREDS / f"thr_{name}_{ycol}.json").write_text(json.dumps(thr))


def wf_net(kind: str):
    import r211nets as NN
    D, groups, S = load(with_seq=(kind == "SEQ"))
    ok = usable(D)
    name = "M4-DEEP" if kind == "DEEP" else "M5-SEQ"
    X = D[cols(groups, ALLG)].to_numpy(np.float64)
    y = D.y30.to_numpy()
    out = np.full(len(D), np.nan)
    thr, metas = {}, {}
    FOLD_MODELS.mkdir(parents=True, exist_ok=True)
    for r in K.HALF_REFITS:
        qs = [q for q in K.QUARTERS if L.wf_train_end(q, True) == r]
        tr = ok & (D.day < r).to_numpy()
        te = np.zeros(len(D), dtype=bool)
        for q in qs:
            te |= wf_fold_rows(D, ok, q, True)[1]
        te &= np.isfinite(y)
        pp = NN.Prep().fit(X[tr])
        Xtr, Xte = pp.transform(X[tr]), pp.transform(X[te])
        Str = S[tr] if S is not None else None
        Ste = S[te] if S is not None else None
        log(name, "refit", r, "train", int(tr.sum()), "test", int(te.sum()))
        dtr = np.array([d.toordinal() for d in D.day[tr]])
        (pt, ptr), models, mm = NN.fit_predict(kind, Xtr, y[tr], dtr, Str, [Xte, Xtr], [Ste, Str], log)
        out[te] = pt
        for q in qs:
            thr[str(q)] = conf_thresholds(ptr)
        metas[str(r)] = mm
        for s, m in zip(K.DEEP["seeds"], models):
            (FOLD_MODELS / f"{name}_wf_{r}_seed{s}.pt").write_bytes(NN.state_bytes(m))
        (FOLD_MODELS / f"{name}_wf_{r}_prep.json").write_text(json.dumps(pp.state()))
        pd.DataFrame({"p": out}).to_parquet(PREDS / f"wf_{name}_y30.parquet")
    (PREDS / f"thr_{name}_y30.json").write_text(json.dumps(thr))
    (PREDS / f"meta_{name}.json").write_text(json.dumps(metas))


# ================================================================================================ metrics
def metrics(D, p, mask, ycol="y30", boot=True) -> dict:
    y = D[ycol].to_numpy()
    m = mask & np.isfinite(p) & np.isfinite(y)
    yy, pp, dd = y[m], p[m], D.day.to_numpy()[m]
    out = {"n": int(m.sum()), "auc": L.auc(yy, pp), "right": float(((pp >= 0.5) == (yy == 1)).mean()) if m.any() else None,
           "up_share": float(yy.mean()) if m.any() else None}
    out["top20"], out["top20_n"], _ = L.top_acc(yy, pp)
    if boot and m.any():
        b = L.boot_auc(yy, pp, dd)
        out["auc_p"] = b["p"]
    out["by_index"] = {u: L.auc(yy[(D.und.to_numpy()[m] == u)], pp[(D.und.to_numpy()[m] == u)]) for u in K.TARGETS}
    return out


def coverage_curve(D, p, mask) -> list:
    y = D.y30.to_numpy()
    m = mask & np.isfinite(p) & np.isfinite(y)
    out = []
    for f in (1.0, 0.5, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01):
        a, n, _ = L.top_acc(y[m], p[m], frac=f)
        out.append({"keep": f, "n": n, "right": a})
    return out


def quarter_top(D, p, mask) -> dict:
    out = {}
    for q in K.QUARTERS:
        m = mask & (D.q == q).to_numpy()
        a, n, _ = L.top_acc(D.y30.to_numpy()[m], p[m])
        out[str(q)] = {"top20": a, "n": n, "auc": L.auc(D.y30.to_numpy()[m], p[m])}
    return out


# ================================================================================================ the money test
def model_trades(D, p, thr_of_row: np.ndarray, mask) -> pd.DataFrame:
    """Trades where |p - 0.5| >= the row's threshold; the side's net / exit from L3; one at a time per index."""
    c = np.abs(p - 0.5)
    k = mask & np.isfinite(p) & (c >= thr_of_row)
    side_ce = p >= 0.5
    net = np.where(side_ce, D.net_ce.to_numpy(), D.net_pe.to_numpy())
    oth = np.where(side_ce, D.net_pe.to_numpy(), D.net_ce.to_numpy())
    ext = np.where(side_ce, D.ext_ce.to_numpy(), D.ext_pe.to_numpy())
    k &= np.isfinite(net)
    t = pd.DataFrame({"und": D.und.to_numpy()[k], "day": D.day.to_numpy()[k], "e": D.e.to_numpy()[k], "ext": ext[k],
                      "net": net[k], "other": oth[k], "right": ((p[k] >= 0.5) == (D.y30.to_numpy()[k] == 1)),
                      "period": D.period.to_numpy()[k], "q": D.q.to_numpy()[k]})
    return L.one_at_a_time(t) if len(t) else t


def thr_rows(D, thr: dict, x: float, mask) -> np.ndarray:
    out = np.full(len(D), np.inf)
    for q, t in thr.items():
        m = mask & (D.q == date.fromisoformat(q)).to_numpy()
        out[m] = t[str(x)]
    return out


def money_summary(t: pd.DataFrame) -> dict:
    if not len(t):
        return {"n": 0, "net": 0.0}
    return {"n": int(len(t)), "net": float(t.net.sum()), "per_trade": float(t.net.mean()), "win": float((t.net > 0).mean()),
            "right": float(t.right.mean()),
            "by_index": {u: float(t.net[t.und == u].sum()) for u in K.TARGETS},
            "worst_day": float(t.groupby("day").net.sum().min())}


# ================================================================================================ the rules
def rule_calls(D, R, which: str, thr: dict | None = None) -> pd.DataFrame:
    """One row per call: und, day, side (+1 up / -1 down), right (vs its window's label), net (its side's option trade),
    other (the other side's), period."""
    out = []
    if which in ("H1a", "H1b"):
        g = D[D.e == 325]
        s = np.sign(g.rod.to_numpy())
        if which == "H1b":
            gx = g.gex.to_numpy()
            s = np.where(gx < 0, s, np.where(gx > 0, -s, 0.0))
        y, nce, npe = g.y30.to_numpy(), g.net_ce.to_numpy(), g.net_pe.to_numpy()
        base = g
    elif which == "H2":
        g = R[R.expiry_day]
        s = -np.sign(g.h2_morning.to_numpy())
        y, nce, npe = g.h2_y.to_numpy(), g.h2_net_ce.to_numpy(), g.h2_net_pe.to_numpy()
        base = g
    elif which == "H5":
        a = D[D.e == 5][["und", "day", "gap", "fii_fut_ls_d1"]]
        g = R.merge(a, on=["und", "day"], how="inner")
        fs, gs = np.sign(g.fii_fut_ls_d1.to_numpy()), np.sign(g.gap.to_numpy())
        s = np.where((fs != 0) & (gs != 0) & (fs != gs), fs, 0.0)
        y, nce, npe = g.h5_y.to_numpy(), g.h5_net_ce.to_numpy(), g.h5_net_pe.to_numpy()
        base = g
    elif which in ("H3", "H4"):
        col = "c_imb15" if which == "H3" else "c_lead5"
        g = D
        v = g[col].to_numpy()
        t = thr["value"]
        s = np.where(np.abs(v) >= t, np.sign(v), 0.0)
        y, nce, npe = g.y30.to_numpy(), g.net_ce.to_numpy(), g.net_pe.to_numpy()
        base = g
    elif which in ("H6a", "H6b"):
        tag = "es" if which == "H6a" else "hsi"
        g = D
        if f"g_{tag}_ret" not in g:
            return pd.DataFrame(columns=["und", "day", "e", "side", "right", "net", "other", "period", "ext"])
        v = g[f"g_{tag}_ret"].to_numpy()
        s = np.where(g[f"g_{tag}_new"].fillna(False).to_numpy().astype(bool) & np.isfinite(v), np.sign(v), 0.0)
        y, nce, npe = g.y30.to_numpy(), g.net_ce.to_numpy(), g.net_pe.to_numpy()
        base = g
    s = np.nan_to_num(s)
    k = s != 0
    yk = y[k]
    right = np.where(np.isfinite(yk), ((s[k] > 0) == (yk == 1)).astype(float), np.nan)
    net = np.where(s[k] > 0, nce[k], npe[k])
    oth = np.where(s[k] > 0, npe[k], nce[k])
    out = pd.DataFrame({"und": base.und.to_numpy()[k], "day": base.day.to_numpy()[k],
                        "e": base.e.to_numpy()[k] if "e" in base else np.zeros(k.sum()),
                        "side": s[k], "right": right, "net": net, "other": oth, "period": base.period.to_numpy()[k]})
    if which in ("H3", "H4", "H6a", "H6b"):
        ext = np.where(s[k] > 0, base.ext_ce.to_numpy()[k], base.ext_pe.to_numpy()[k])
        out["ext"] = ext
        t = out[np.isfinite(out.net)].copy()
        t = L.one_at_a_time(t) if len(t) else t
        noext = out[~np.isfinite(out.net)]
        out = pd.concat([t, noext]).sort_index()
    return out


def rule_side(c: pd.DataFrame, mask_period) -> dict:
    g = c[mask_period(c)]
    h = L.hit_test(g.right.to_numpy(), g.day.to_numpy())
    tr = g[np.isfinite(g.net)]
    return {**h, "trades": int(len(tr)), "net": float(tr.net.sum()), "per_trade": float(tr.net.mean()) if len(tr) else None}


def h34_threshold(D, col: str, upto: date, frm: date | None = None) -> float:
    m = (D.day < upto).to_numpy() & (D.day >= (frm or K.TRAIN_FROM)).to_numpy()
    return float(np.nanquantile(np.abs(D[col].to_numpy()[m]), 1 - K.H_TOP))


# ================================================================================================ summary (design only)
def wf_summary():
    D, groups, _ = load()
    R = pd.read_parquet(K.OUT / "L3" / "L3_rule_windows.parquet")
    R["day"] = pd.to_datetime(R.day).dt.date
    des = ((D.period == "design") & (D.day >= K.QUARTERS[0])).to_numpy()
    res = {"n_design_points": int(des.sum()), "models": {}, "ablation": {}, "y15": {}}
    P = {}
    for name in K.MODELS_ALL:
        f = PREDS / f"wf_{name}_y30.parquet"
        if not f.exists():
            log("missing", f)
            continue
        p = pd.read_parquet(f).p.to_numpy()
        P[name] = p
        res["models"][name] = {**metrics(D, p, des), "quarters": quarter_top(D, p, des), "coverage": coverage_curve(D, p, des)}
        qok = sum(1 for v in res["models"][name]["quarters"].values() if v["top20"] is not None and v["top20"] >= K.TOP_ACC)
        res["models"][name]["quarters_top20_ok"] = qok
        log(name, "AUC", round(res["models"][name]["auc"], 4), "top20", round(res["models"][name]["top20"], 4), "q ok", qok)
    for f in sorted(PREDS.glob("wf_ABL-*_y30.parquet")):
        p = pd.read_parquet(f).p.to_numpy()
        res["ablation"][f.stem[3:-4]] = metrics(D, p, des, boot=False)
    res["ablation"]["ABL-GBM-B+C+D+M+N"] = {k: res["models"]["M3-GBM"][k] for k in ("n", "auc", "right", "top20")}
    for name in ("M2-LOG", "M3-GBM"):
        f = PREDS / f"wf_{name}_y15.parquet"
        if f.exists():
            res["y15"][name] = metrics(D, pd.read_parquet(f).p.to_numpy(), des, "y15", boot=False)
    res["chosen"] = max(K.CANDIDATES, key=lambda m: res["models"][m]["auc"] if m in res["models"] else -1)
    ch = res["chosen"]
    thr = json.loads((PREDS / f"thr_{ch}_y30.json").read_text())
    money = {}
    for x in K.X_GRID:
        t = model_trades(D, P[ch], thr_rows(D, thr, x, des), des)
        money[str(x)] = {**money_summary(t), "quarters": {str(q): float(t.net[t.q == q].sum()) for q in K.QUARTERS}}
    best = max(K.X_GRID, key=lambda x: (money[str(x)]["net"], -x))
    res["money"] = {"by_x": money, "x": best}
    # base: every decision point, the side the chosen model gives (no selection), for scale
    # rules, design side
    rules = {}
    thr34 = {"H3": h34_threshold(D, "c_imb15", date(2023, 1, 1)), "H4": h34_threshold(D, "c_lead5", date(2023, 1, 1))}
    for r in K.RULES:
        c = rule_calls(D, R, r, {"value": thr34.get(r, 0.0)})
        if r in ("H3", "H4"):
            pm = lambda z: ((z.period == "design") & (z.day >= date(2023, 1, 1))).to_numpy()  # noqa: E731
        else:
            pm = lambda z: (z.period == "design").to_numpy()  # noqa: E731
        rules[r] = rule_side(c, pm)
        if r in ("H3", "H4"):
            rules[r]["threshold"] = thr34[r]
        if r == "H2":
            g = c[pm(c)]
            for lab, lo, hi in (("before 20 Nov 2024", date(2000, 1, 1), date(2024, 11, 20)),
                                ("20 Nov 2024 - 3 Jul 2025", date(2024, 11, 20), date(2025, 7, 4)),
                                ("after 3 Jul 2025", date(2025, 7, 4), date(2099, 1, 1))):
                z = g[(g.day >= lo) & (g.day < hi)]
                rules[r][lab] = {"n": int(len(z)), "share": float(np.nanmean(z.right)) if len(z) else None,
                                 "net": float(np.nansum(z.net))}
        log(r, rules[r])
    res["rules"] = rules
    (K.RESULTS / "wf.json").write_text(json.dumps(res, indent=1, default=str))
    log("chosen", ch, "X", best)


# ================================================================================================ the holdout (read once)
def holdout():
    import r211nets as NN
    if K.HOLDOUT_FLAG.exists():
        sys.exit("the holdout has been read already (results/HOLDOUT_READ)")
    wf = json.loads((K.RESULTS / "wf.json").read_text())
    K.HOLDOUT_FLAG.write_text(f"holdout read once, {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    D, groups, S = load(with_seq=True)
    ok = usable(D)
    tr = ok & (D.day <= K.DESIGN_END).to_numpy()
    hA = ok & (D.period == "A").to_numpy()
    hB = ok & (D.period == "B").to_numpy()
    hh = hA | hB
    allh = (D.period.isin(["A", "B"])).to_numpy()
    out = {"models": {}, "final_fits": {}}
    P = {}
    K.MODELS.mkdir(parents=True, exist_ok=True)
    y = D.y30.to_numpy()
    dtr = np.array([d.toordinal() for d in D.day[tr]])
    for name, (kind, gs) in SPEC.items():
        X = D[cols(groups, gs)].to_numpy(np.float64)
        log("final", name, "train", int(tr.sum()))
        if kind in ("LOG", "GBM"):
            (ph, ptr), (m, pp) = fit_lin(kind, X[tr], y[tr], [X[allh], X[tr]])
            if kind == "LOG":
                (K.MODELS / f"{name}_final.json").write_text(json.dumps(
                    {"inputs": cols(groups, gs), "coef": m.coef_.tolist(), "intercept": m.intercept_.tolist(),
                     "prep": pp.state()}))
            else:
                FOLD_MODELS.mkdir(parents=True, exist_ok=True)
                with open(FOLD_MODELS / f"{name}_final.pkl", "wb") as fh:
                    pickle.dump(m, fh)
        else:
            pp = NN.Prep().fit(X[tr])
            (ph, ptr), models, metas = NN.fit_predict(kind, pp.transform(X[tr]), y[tr], dtr,
                                                       S[tr] if kind == "SEQ" else None,
                                                       [pp.transform(X[allh]), pp.transform(X[tr])],
                                                       [S[allh] if kind == "SEQ" else None, S[tr] if kind == "SEQ" else None], log)
            for s, m in zip(K.DEEP["seeds"], models):
                (K.MODELS / f"{name}_final_seed{s}.pt").write_bytes(NN.state_bytes(m))
            (K.MODELS / f"{name}_final_prep.json").write_text(json.dumps(
                {"inputs": cols(groups, gs), "prep": pp.state(), "seq_channels": json.loads(
                    (K.RESULTS / "coverage.json").read_text())["groups"]["NIFTY"]["_seq"] if kind == "SEQ" else None,
                 "fits": metas}))
            out["final_fits"][name] = [{k: v for k, v in mm.items() if k not in ("seq_mu", "seq_sd")} for mm in metas]
        p = np.full(len(D), np.nan)
        p[allh] = ph
        P[name] = p
        out["models"][name] = {"A+B": metrics(D, p, hh), "A": metrics(D, p, hA), "B": metrics(D, p, hB),
                               "coverage": coverage_curve(D, p, hh), "thr": conf_thresholds(ptr)}
        log(name, "holdout AUC", out["models"][name]["A+B"]["auc"])
    pd.DataFrame({k: v for k, v in P.items()}).to_parquet(PREDS / "holdout_preds.parquet")
    for name in K.CANDIDATES:
        out["models"][name]["vs_base"] = L.boot_auc(y[hh], P[name][hh], D.day.to_numpy()[hh], p_ref=P["M1-LOG-B"][hh])
        out["models"][name]["boot"] = L.boot_auc(y[hh], P[name][hh], D.day.to_numpy()[hh])
    ch, x = wf["chosen"], wf["money"]["x"]
    thr = np.full(len(D), out["models"][ch]["thr"][str(x)])
    t = model_trades(D, P[ch], thr, allh)
    out["money"] = {"chosen": ch, "x": x, "A+B": money_summary(t), "A": money_summary(t[t.period == "A"]),
                    "B": money_summary(t[t.period == "B"]),
                    "twin_p": L.twin_p(t.net.to_numpy(), t.other.to_numpy()) if len(t) else 1.0}
    R = pd.read_parquet(K.OUT / "L3" / "L3_rule_windows.parquet")
    R["day"] = pd.to_datetime(R.day).dt.date
    rules = {}
    thr34 = {"H3": h34_threshold(D, "c_imb15", date(2026, 4, 1)), "H4": h34_threshold(D, "c_lead5", date(2026, 4, 1))}
    for r in K.RULES:
        c = rule_calls(D, R, r, {"value": thr34.get(r, 0.0)})
        rules[r] = {"A+B": rule_side(c, lambda z: z.period.isin(["A", "B"]).to_numpy()),
                    "A": rule_side(c, lambda z: (z.period == "A").to_numpy()),
                    "B": rule_side(c, lambda z: (z.period == "B").to_numpy())}
        if r in thr34:
            rules[r]["threshold"] = thr34[r]
        log(r, rules[r]["A+B"])
    out["rules"] = rules
    (K.RESULTS / "holdout.json").write_text(json.dumps(out, indent=1, default=str))


# ================================================================================================ the gates
def decide():
    wf = json.loads((K.RESULTS / "wf.json").read_text())
    ho = json.loads((K.RESULTS / "holdout.json").read_text())
    tests, pv = {}, {}
    for t, m in (("T1-LOG", "M2-LOG"), ("T1-GBM", "M3-GBM"), ("T1-DEEP", "M4-DEEP"), ("T1-SEQ", "M5-SEQ")):
        h = ho["models"][m]
        b = h["boot"]
        why = L.gate_t1(b, h["A+B"]["top20"], h["B"]["top20"], h["vs_base"], wf["models"][m]["quarters_top20_ok"])
        tests[t] = {"model": m, "why": why}
        pv[t] = b["p"]
    mo = ho["money"]
    wm = wf["money"]["by_x"][str(wf["money"]["x"])]
    qpos = sum(1 for v in wm["quarters"].values() if v > 0)
    why = L.gate_money(wm["net"], mo["A"]["net"], mo["B"]["net"], mo["twin_p"], qpos, wm["n"], mo["A+B"]["n"])
    tests["T2-MONEY"] = {"model": mo["chosen"], "x": mo["x"], "why": why}
    pv["T2-MONEY"] = mo["twin_p"]
    for r in K.RULES:
        d, h = wf["rules"][r], ho["rules"][r]["A+B"]
        why = L.gate_rule(d, h, d["net"], h["net"])
        tests[f"T3-{r}"] = {"why": why}
        pv[f"T3-{r}"] = h["p"]
    q = L.bh(pv, K.M_TOTAL)
    for k in tests:
        tests[k]["p"] = pv[k]
        tests[k]["q"] = q[k]
        if q[k] > K.GATE_Q:
            tests[k]["why"].append(f"BH q {q[k]:.3g} > {K.GATE_Q}")
        tests[k]["pass"] = not tests[k]["why"]
    out = {"m_total": K.M_TOTAL, "tests": tests, "passed": [k for k, v in tests.items() if v["pass"]]}
    (K.RESULTS / "decision.json").write_text(json.dumps(out, indent=1, default=str))
    log("passed", out["passed"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["wf"]:
        {"lin": wf_lin, "deep": lambda: wf_net("DEEP"), "seq": lambda: wf_net("SEQ"), "summary": wf_summary}[a[1]]()
    elif a[:1] == ["holdout"]:
        holdout()
    elif a[:1] == ["decide"]:
        decide()
    else:
        sys.exit(__doc__)
