"""R213 family E pricing (PREREG_E.md): every grid shape priced through r213esim at 1x, ticks-only 2x and the primary 2x
(SLIP2) at 1 lot, and at the primary 2x at 2 whole lots (qty x 2, rupee knobs x 2). The fill multipliers are arguments of
r213esim's simulator, so one process prices every cost.

    NUMBA_NUM_THREADS=2 python3 research/hunt/r213_liq_enhance/E/r213eprice.py
    # -> ~/.cache/iraalgo/r213/E/enets.npz (rows in R202's order; outside git)

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CACHE = Path("~/.cache/iraalgo/r213/E").expanduser()
os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE / "numba"))
RUNS = (("n1", "1x", 1), ("ntk", "tk", 1), ("ns2", "s2", 1), ("ns2k2", "s2", 2))


def run():
    import r213edata as D
    import r213esim as S
    t0 = time.time()
    df, P = D.load()
    pr = S.Pricer(P, df.er.values, df.sq.values, df.fx.values, df.qty.values, df.dn.values, df.bse.values)
    G = S.grid()
    out = {k: np.full((len(G), len(df)), np.nan, np.float64 if k == "ns2" else np.float32) for k, _, _ in RUNS}
    out["xr_ns2"] = np.full((len(G), len(df)), -1, np.int16)
    out["xr_ns2k2"] = np.full((len(G), len(df)), -1, np.int16)
    for j, (vid, *_r, g) in enumerate(G):
        for key, cost, k in RUNS:
            r = pr.price(g, cost, k)
            out[key][j] = r["net"]
            if "xr_" + key in out:
                out["xr_" + key][j] = r["xr"]
        if j % 1000 == 0:
            print(j, round(time.time() - t0), flush=True)
    for key, cost, k in RUNS:
        out[key + "_appx"] = pr.price(S.APPX, cost, k)["net"]
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE / "enets.npz", vids=np.array([x[0] for x in G]), **out)
    print("rows", len(G), "done", round(time.time() - t0), flush=True)


if __name__ == "__main__":
    run()
