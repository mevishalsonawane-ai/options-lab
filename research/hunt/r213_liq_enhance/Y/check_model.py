"""Where C's T3 skip scores (cand_scores: L's stored scores on the app's trades, the refit elsewhere) differ from the T3 model on each
candidate's own raw row, and how close Y's fk recomputation is to R199's (share within 1e-6)."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.argv = [sys.argv[0], "/home/user/options-lab"]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import r213y as Y  # noqa: E402,F401
import r213csearch as CS  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402

W = CS.World()
L = W.L
LS = L.LS
raw = LS.load_raw()
X = LS.design(raw)
st = L.fits["app|r15|T3"]
ylab = LS.raw_labels(raw)
idx = LS.train_rows(raw, L.tr, ylab, "app", "r15", st["cut"])
y = LS.label_for(raw, L.tr, ylab, "app", "r15", idx)
sc = LS.NN.Scaler().fit(X[idx])
lr = LogisticRegression(C=0.05, max_iter=2000).fit(sc.transform(X[idx]), y)
ri = L.lc["cand_ri"]
s3 = L.cand_scores("SLR", "T3")
own = np.full(len(ri), np.nan)
ok = ri >= 0
own[ok] = lr.predict_proba(sc.transform(X[ri[ok]]))[:, 1]
d = np.abs(own - s3)
bad = np.isfinite(d) & (d > 1e-9)
u = W.u
same = np.zeros(len(ri), bool)
same[u.base_idx] = ri[u.base_idx] == L.tr.ri.values
print("differ", int(bad.sum()), "of", int(np.isfinite(d).sum()), "| of them app trades joined to another raw row by C/L:",
      int((bad & np.isin(np.arange(len(ri)), u.base_idx) & ~same).sum()), "| C scored, candidate unscored:", int((np.isfinite(s3) & ~np.isfinite(own)).sum()),
      "| candidate scored, C unscored:", int((~np.isfinite(s3) & np.isfinite(own)).sum()))
print("max diff elsewhere", float(np.nanmax(np.where(bad & ~(np.isin(np.arange(len(ri)), u.base_idx) & ~same), d, 0))))
ph = pd.read_parquet(Path(__file__).resolve().parent / "phone_iv.parquet")
fk = raw.loc[ph.index, "fk_semi30"].to_numpy(float)
mine = np.array([Y.vol_ratio(a, b) for a, b in zip(ph.semi, ph.ivv)])
both = np.isfinite(fk) & np.isfinite(mine)
dd = np.abs(fk[both] - mine[both])
print("fk recompute: within 1e-6", int((dd < 1e-6).sum()), "of", int(both.sum()), "median", float(np.median(dd)), "p95", float(np.quantile(dd, 0.95)))
