"""R213 family C, the L parts (../PREREG_C.md section 2), with L's own code (r213lstudy, imported, not edited): each block's
final model of the three L recipes C uses (raw|own for L_keep30_ens_own_raw; app|r15 for L_skip_lr_r15_app and
L_size_nn_r15_app) refitted with L's `fit_on` on the same training rows (before the block's cut-off), to score every
Liquidity candidate a re-walk can take (the candidates joined to R199's raw rows on L's key). Parity: the refit's scores of
the app's own trades against L's stored `fits.pkl` test scores. R200's lr_c001 scores are R200's own per raw row (r200.pkl).

    OMP_NUM_THREADS=1 python3 -I research/hunt/r213_liq_enhance/C/r213cl.py    # -> ~/.cache/iraalgo/r213/C/lfits.pkl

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
import r213lstudy as LS  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r213/C").expanduser()
EPOCH = date(1970, 1, 1).toordinal()
RECIPES = (("raw", "own"), ("app", "r15"))
R200 = "SC_lr_c001_app29_pos_F0_size"


def cand_ri(raw: pd.DataFrame) -> np.ndarray:
    """Each candidate's raw row (L's key: und, day, er = the fill row, side, book = the unit's minutes); -1 = none."""
    z = np.load(CACHE / "cands.npz")
    c = pd.DataFrame(dict(und=z["und"], side=z["side"], er=z["er"].astype(int), book=z["book_unit"].astype(int),
                          day=[date.fromordinal(int(x) + EPOCH) for x in z["dn"]]))
    r = raw[LS.KEY].copy()
    r["ri"] = np.arange(len(raw))
    cj = c.merge(r, on=LS.KEY, how="left")
    assert len(cj) == len(c)
    return cj.ri.fillna(-1).astype(int).values


def main():
    t0 = time.time()
    raw = LS.load_raw()
    X = LS.design(raw)
    ylab = LS.raw_labels(raw)
    tr = LS.load_trades(raw)
    fits = pd.read_pickle(LS.CACHE / "fits.pkl")
    ri = cand_ri(raw)
    base_idx = np.asarray(json.loads((CACHE / "cands_meta.json").read_text())["base_idx"], int)
    # the app trades' own raw rows (L's join) against the candidates' (C's join)
    join_par = dict(cands=int(len(ri)), cands_joined=int((ri >= 0).sum()),
                    base_same_ri=int((ri[base_idx] == tr.ri.values).sum()), base_trades=int(len(tr)))
    out = {"scores": {}, "parity": {}, "cand_ri": ri, "join": join_par}
    for ts, lab in RECIPES:
        for blk in LS.BLOCKS:
            st = fits[f"{ts}|{lab}|{blk}"]
            f = LS.fit_on(raw, X, tr, ylab, ts, lab, st["cut"])
            sc = {m: np.full(len(ri), np.nan) for m in LS.MODELS}
            ok = ri >= 0
            p = f.predict(X[ri[ok]])
            for m in LS.MODELS:
                sc[m][ok] = p[m]
            out["scores"][f"{ts}|{lab}|{blk}"] = sc
            ti = np.asarray(st["test_i"], int)
            par = {}
            for m in LS.MODELS:
                mine = sc[m][base_idx[ti]]
                ref = np.asarray(st["test_scores"][m], float)
                par[m] = dict(n=int(len(ti)), max_abs=float(np.nanmax(np.abs(mine - ref))),
                              nan_mismatch=int((np.isnan(mine) != np.isnan(ref)).sum()))
            out["parity"][f"{ts}|{lab}|{blk}"] = par
            print(ts, lab, blk, json.dumps(par), round(time.time() - t0), flush=True)
    r2 = pd.read_pickle(LS.CACHE / "r200.pkl")
    for blk in LS.BLOCKS:
        s = r2[f"{R200}|{blk}"]["scores"]
        out["scores"][f"R200|{blk}"] = np.where(ri >= 0, s[np.maximum(ri, 0)], np.nan)
    pd.to_pickle(out, CACHE / "lfits.pkl")
    (CACHE / "lfits_parity.json").write_text(json.dumps(dict(parity=out["parity"], join=join_par), indent=1))
    print(json.dumps(join_par))


if __name__ == "__main__":
    main()
