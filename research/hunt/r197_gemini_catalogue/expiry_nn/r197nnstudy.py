"""R197 Suite B study (PREREG.md): a 3-seed NumPy ResMLP and a logistic baseline as trade filters on R196's R72 lists.

    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197nnstudy.py feats     # features -> cache
    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197nnstudy.py fit       # train / validation only -> cache + results/r197_nn_fit.json
    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197nnstudy.py holdout   # ONE read of Jan - Oct 2026 and 1 - 13 Nov -> results/r197_nn.json

`fit` never loads a holdout row (the feature table is cut to <= 31 Dec 2025 before anything is fitted); `holdout` refuses
to run twice (results/NN_HOLDOUT_READ). Signal source: the traded index's minutes and India VIX. Plain-English notes,
29 Nov 2026.
"""
from __future__ import annotations

import json
import pickle
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r197cfg as K  # noqa: E402
import r197data as DA  # noqa: E402
import r197feat as F  # noqa: E402
import r197nn as NN  # noqa: E402
import r196rules as R  # noqa: E402

FEAT = K.CACHE / "nn_feats"
MODELS = K.CACHE / "nn_models"


def day_dict(und: str):
    M = pd.read_parquet(K.OUT_NEW / f"idx_{und}.parquet")
    M = M[M.flag == "ok"]
    M["d"] = pd.to_datetime(M.day).dt.date
    out = {}
    for d, g in M.groupby("d"):
        a = np.full((F.N, 4), np.nan)
        a[g.minute.values] = g[["open", "high", "low", "close"]].values
        out[d] = a
    return out, sorted(out)


def feats():
    FEAT.mkdir(parents=True, exist_ok=True)
    dd = {u: day_dict(u) for u in F.UNDS4}
    cal = {u: DA.dte_table(K.OUT_NEW, u) for u in F.UNDS4}
    vx = DA.vix_minutes()
    vxd = {}
    for d, g in vx.groupby("day"):
        a = np.full(F.N, np.nan)
        a[g.m.values] = g.close.values
        vxd[d] = a
    for v in K.NN_POOLS:
        df = DA.load_list(v)
        X = []
        for r in df.itertuples(index=False):
            u = r.index
            t = int(r.time[:2]) * 60 + int(r.time[3:]) - 555 - 1
            days, order = dd[u]
            z = cal[u].get(r.day)
            X.append(F.features(days, order, r.day, t, r.side, r.brk, None if z is None else z[0], u, vxd.get(r.day)))
        out = pd.DataFrame(np.array(X), columns=F.NAMES)
        out["day"], out["net"], out["net_2x"], out["index"] = df.day.values, df.net.values, df.net_2x.values, df["index"].values
        out.to_parquet(FEAT / f"{v}.parquet", index=False)
        print(v, len(out), flush=True)


def _split(df, name):
    a, b = K.B_SPLITS[name]
    return df[(df.day >= a) & (df.day <= b)]


def _load(v: str, allow_holdout: bool) -> pd.DataFrame:
    df = pd.read_parquet(FEAT / f"{v}.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    if not allow_holdout:
        df = df[df.day <= K.B_SPLITS["val"][1]]
    return df


def fit():
    from sklearn.linear_model import LogisticRegression
    MODELS.mkdir(parents=True, exist_ok=True)
    res = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), features=F.NAMES,
                         splits={k: [str(a), str(b)] for k, (a, b) in K.B_SPLITS.items()})}
    for v in K.NN_POOLS:
        df = _load(v, False)
        tr, va = _split(df, "train"), _split(df, "val")
        Xt, Xv = tr[F.NAMES].values, va[F.NAMES].values
        yt, yv = (tr.net.values > 0).astype(float), (va.net.values > 0).astype(float)
        sc = NN.Scaler().fit(Xt)
        Zt, Zv = sc.transform(Xt), sc.transform(Xv)
        nets = [NN.ResMLP(Zt.shape[1], seed=s).fit(Zt, yt, Zv, yv) for s in K.SEEDS]
        ens = NN.Ensemble(nets)
        lr = LogisticRegression(C=1.0, max_iter=2000).fit(Zt, yt)
        r = {"train_n": len(tr), "val_n": len(va), "train_win": round(float(yt.mean()), 4), "val_win": round(float(yv.mean()), 4),
             "val_all_net": round(float(va.net.sum()))}
        frozen = {}
        for name, pred in (("resmlp", ens.predict), ("logit", lambda Z: lr.predict_proba(Z)[:, 1])):
            st, sv = pred(Zt), pred(Zv)
            q, cut = NN.choose_keep(sv, va.net.values, K.KEEP_QS)
            r[name] = dict(train_auc=round(NN.auc(yt, st), 4), val=NN.boot_auc(yv, sv, va.day.values, K.BOOT),
                           keep_q=q, val_kept_net=round(float(va.net.values[sv >= cut].sum())),
                           val_kept_n=int((sv >= cut).sum()))
            frozen[name] = cut
        r["resmlp"]["best_epochs"] = [int(getattr(m, "best_epoch", -1)) for m in nets]
        with open(MODELS / f"{v}.pkl", "wb") as fh:
            pickle.dump(dict(scaler=sc, nets=[m.p for m in nets], logit=lr, cuts=frozen), fh)
        res[v] = r
        print(v, json.dumps(r, default=str), flush=True)
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_nn_fit.json").write_text(json.dumps(res, indent=1, default=str))


def _ens_from(params, d):
    ms = []
    for p in params:
        m = NN.ResMLP(d)
        m.p = p
        ms.append(m)
    return NN.Ensemble(ms)


def holdout():
    if K.HOLDOUT_FLAG.exists():
        sys.exit("the NN holdout has been read already (results/NN_HOLDOUT_READ); it is read once")
    K.HOLDOUT_FLAG.write_text(f"read {datetime.now(timezone.utc).isoformat()}\n")
    res = json.loads((K.RESULTS / "r197_nn_fit.json").read_text())
    pv = {}
    for v in K.NN_POOLS:
        df = _load(v, True)
        with open(MODELS / f"{v}.pkl", "rb") as fh:
            z = pickle.load(fh)
        sc = z["scaler"]
        ens = _ens_from(z["nets"], len(F.NAMES))
        for part in ("holdout", "nov"):
            s = _split(df, part)
            Z = sc.transform(s[F.NAMES].values)
            y = (s.net.values > 0).astype(float)
            out = {"n": len(s), "all": R.stats(s.net.values, [str(x) for x in s.day], s.net_2x.values)}
            for name, pred in (("resmlp", ens.predict), ("logit", lambda Z_: z["logit"].predict_proba(Z_)[:, 1])):
                sc_ = pred(Z) if len(s) else np.zeros(0)
                keep = sc_ >= z["cuts"][name]
                b = NN.boot_auc(y, sc_, s.day.values, K.BOOT) if len(s) else {}
                out[name] = dict(auc=b, kept=R.stats(s.net.values[keep], [str(x) for x in s.day.values[keep]],
                                                     s.net_2x.values[keep]),
                                 dropped_net=round(float(s.net.values[~keep].sum())), dropped_n=int((~keep).sum()),
                                 dropped_win=None if not (~keep).any() else round(float((s.net.values[~keep] > 0).mean()), 4))
                if part == "holdout":
                    pv[f"{v}|{name}"] = b.get("p_le_half")
            res[v][part] = out
        print(v, json.dumps({p: {m: (res[v][p][m]["auc"].get("auc"), res[v][p][m]["kept"]["net"], res[v][p]["all"]["net"])
                                 for m in ("resmlp", "logit")} for p in ("holdout", "nov")}, default=str), flush=True)
    res["_bh_holdout_auc_gt_half"] = R.bh(pv)
    res["_meta"]["holdout_read"] = K.HOLDOUT_FLAG.read_text().strip()
    (K.RESULTS / "r197_nn.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    {"feats": feats, "fit": fit, "holdout": holdout}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
