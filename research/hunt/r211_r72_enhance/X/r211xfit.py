"""R211 X (1 Dec 2026, for the app's R72 combo): L's sizing model L_size_lr_r15_raw refitted exactly as L fitted the one that
scored T3 (raw R72 rows dated before T3's cut-off, label ret15 > 0 on the 1-ITM, r197nn.Scaler then LogisticRegression(C=0.05)),
checked against L's stored T3 test scores, and exported for the app (median, mean, scale, coef, intercept, cut).

    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/X/r211xfit.py   # -> ~/.cache/iraalgo/r211/X/

R211's own folders (L, E, W, ...) are read from R211_DIR (default: this folder's parent; set it to a checkout of branch
research/r196-pr19-reproduce when X sits elsewhere). Signal source: the index (R72's breadth Donchian break); the model only
sizes; option-chain columns are context. Research only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
R211 = Path(os.environ.get("R211_DIR", str(HERE.parent))).resolve()
sys.path.insert(0, str(R211 / "L"))
import r211lstudy as LS  # noqa: E402
import r200run as R200  # noqa: E402
import r197nn as NN  # noqa: E402

OUT = Path("~/.cache/iraalgo/r211/X").expanduser()
CUT_T3 = 0.41279848049750145


def fit_t3():
    """The T3 fit: (raw, X, names, trades, L's stored T3 record, training rows, scaler, logistic regression)."""
    from sklearn.linear_model import LogisticRegression
    raw = LS.load_raw()
    X, names = R200.design(raw, "new")
    ylab = LS.raw_labels(raw)
    tr = LS.load_trades(raw)
    st = pd.read_pickle(LS.CACHE / "fits.pkl")["raw|r15|T3"]
    idx = LS.train_rows(raw, tr, ylab, "raw", "r15", st["cut"])
    assert (raw["day"].values[idx] < st["cut"]).all()
    y = ylab["r15"][idx]
    sc = NN.Scaler().fit(X[idx])
    lr = LogisticRegression(C=0.05, max_iter=1000).fit(sc.transform(X[idx]), y)
    return raw, X, names, tr, st, idx, sc, lr


def score(sc, lr, X):
    """The app's formula: median-fill, standardise, clip +/-6, logistic."""
    z = sc.transform(X)
    return 1.0 / (1.0 + np.exp(-(z @ lr.coef_[0] + lr.intercept_[0])))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    raw, X, names, tr, st, idx, sc, lr = fit_t3()
    j = tr[tr.ri >= 0]
    mine = score(sc, lr, X[j.ri.values])
    ref = np.asarray(st["test_scores"]["lr"], float)
    par = dict(n=int(len(ref)), max_abs=float(np.max(np.abs(mine - ref))), n_train=int(len(idx)), cut_day=str(st["cut"]),
               oof_q33=float(np.quantile(st["oof"]["lr"], 1 / 3)))
    print(json.dumps(par), flush=True)
    assert par["max_abs"] < 1e-9 and abs(par["oof_q33"] - CUT_T3) < 1e-15
    model = dict(written="1 Dec 2026", recipe="L_size_lr_r15_raw", block="T3", cut_day=str(st["cut"]), n_train=int(len(idx)),
                 cut=CUT_T3, features=list(names), median=[float(x) for x in sc.med], mean=[float(x) for x in sc.mu],
                 scale=[float(x) for x in sc.sd], clip=6.0, coef=[float(x) for x in lr.coef_[0]], intercept=float(lr.intercept_[0]),
                 parity=par)
    (OUT / "model.json").write_text(json.dumps(model, indent=1))
    pd.to_pickle(dict(sc=sc, lr=lr, names=names), OUT / "model.pkl")
    for n, c in sorted(zip(names, lr.coef_[0]), key=lambda t: -abs(t[1])):
        print(f"{n:16s} {c:+.4f}")


if __name__ == "__main__":
    main()
