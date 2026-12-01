"""R211 family C, the L parts (PREREG_C.md sections 1 and 4), with L's own code (r211lstudy, imported, not edited):

1. the three `app|app` fits refitted on the primary 2x labels (the trade's own primary 2x net > 0), L's `block_fit`;
2. the sizing recipe's block models (`raw|r15`, every model) refitted with L's `fit_on` on the same training rows, to score
   the candidates a re-walk adds (trades not in the app's list); parity: their scores of the app's own trades against the
   stored `fits.pkl` test scores.

    OMP_NUM_THREADS=1 python3 research/hunt/r211_r72_enhance/C/r211cl.py   # -> ~/.cache/iraalgo/r211/C/lfits.pkl

Signal source: the index; only the option is bought; option-chain columns are context only. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "L"))
sys.path.insert(0, str(HERE))
import r211lstudy as LS  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
EPOCH = date(1970, 1, 1).toordinal()


def main():
    t0 = time.time()
    raw = LS.load_raw()
    X = LS.design(raw)
    ylab = LS.raw_labels(raw)
    cal = LS.calendar(raw.day)
    tr = LS.load_trades(raw)
    g = pd.read_parquet(Path("~/.cache/iraalgo/r211/G/trades.parquet").expanduser())
    assert len(g) == len(tr) and (g.und.values == tr.und.values).all()
    assert (np.abs(g.net.values - tr.net1.values) < 1e-6).all()
    trp = tr.copy()
    trp["net2"] = g.net2.to_numpy(float)
    out = {"app_app_primary": {}, "r15_new": {}, "parity": {}}
    for blk in LS.BLOCKS:
        out["app_app_primary"][blk] = LS.block_fit(raw, X, trp, ylab, cal, "app", "app", blk)
        print("app|app", blk, round(time.time() - t0), flush=True)
    # the universe's candidates joined to R199's rows on L's key (und, day, er = fill row, side)
    z = np.load(CACHE / "cands.npz")
    c = pd.DataFrame(dict(und=z["und"], side=z["side"], er=z["er"].astype(int),
                          day=[date.fromordinal(int(x) + EPOCH) for x in z["dn"]]))
    r = raw[LS.KEY].copy()
    r["ri"] = np.arange(len(raw))
    cj = c.merge(r, on=LS.KEY, how="left")
    assert len(cj) == len(c)
    ri = cj.ri.fillna(-1).astype(int).values
    fits = pd.read_pickle(LS.CACHE / "fits.pkl")
    meta = json.loads((CACHE / "cands_meta.json").read_text())
    base_idx = np.asarray(meta["base_idx"], int)
    for blk in LS.BLOCKS:
        st = fits[f"raw|r15|{blk}"]
        f = LS.fit_on(raw, X, tr, ylab, "raw", "r15", st["cut"])
        sc = {m: np.full(len(c), np.nan) for m in LS.MODELS}
        ok = ri >= 0
        p = f.predict(X[ri[ok]])
        for m in LS.MODELS:
            sc[m][ok] = p[m]
        out["r15_new"][blk] = sc
        # parity on the app's trades: stored test scores (by trade index i) vs the refit's
        ti = np.asarray(st["test_i"], int)
        par = {}
        for m in LS.MODELS:
            mine = sc[m][base_idx[ti]]
            ref = np.asarray(st["test_scores"][m], float)
            par[m] = dict(n=int(len(ti)), max_abs=float(np.nanmax(np.abs(mine - ref))),
                          nan_mismatch=int((np.isnan(mine) != np.isnan(ref)).sum()))
        out["parity"][blk] = par
        print("r15", blk, json.dumps(par), round(time.time() - t0), flush=True)
    out["cand_ri"] = ri
    pd.to_pickle(out, CACHE / "lfits.pkl")
    (CACHE / "lfits_parity.json").write_text(json.dumps(out["parity"], indent=1))


if __name__ == "__main__":
    main()
