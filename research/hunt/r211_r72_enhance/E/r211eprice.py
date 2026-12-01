"""R211 family E pricing (PREREG_E.md): every grid shape priced through r211esim at 1x and ticks-only 2x ("std", the
engine's own fill constants) or at the primary 2x ("slip2": R186's SLIP2 1.001 / 0.999 / 0.998 and two half-spread ticks).
R209 C's method (research/hunt/r209_r51_enhance/C/r209ceng.py): each cost runs in its own process with its own numba
cache directory, and r206sim's FB / FS / FST are set before r207sim and r211esim are imported (before anything compiles).

    python3 research/hunt/r211_r72_enhance/E/r211eprice.py std
    python3 research/hunt/r211_r72_enhance/E/r211eprice.py slip2
    # -> ~/.cache/iraalgo/r211/E/enets_<cost>.npz (rows in R202's order; outside git)

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("~/.cache/iraalgo/r211/E").expanduser()
SLIP2 = (1.001, 0.999, 0.998)
SLIP1 = (1.0005, 0.9995, 0.999)


def setup(cost: str):
    """Import the engine for `cost` ('std' or 'slip2'). Must run before numba compiles anything in this process."""
    if "numba" in sys.modules and cost == "slip2":
        raise RuntimeError("numba already imported: SLIP2 constants would not reach compiled functions")
    os.environ["NUMBA_CACHE_DIR"] = str(CACHE / f"numba_{cost}")
    hunt = HERE.parents[1]
    for p in (HERE, hunt / "r207_r52_winrate65", hunt / "r206_r52_enhance"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r206cfg  # noqa: F401
    import r206sim as S6
    if cost == "slip2":
        S6.FB, S6.FS, S6.FST = SLIP2
    else:
        assert (S6.FB, S6.FS, S6.FST) == SLIP1
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (S6.FB, S6.FS, S6.FST)
    import r211edata as D
    import r211esim as S
    return D, S


def run(cost: str):
    import numpy as np
    D, S = setup(cost)
    df, P = D.load()
    pr = S.Pricer(P, df.er.values, df.sq.values, df.qty.values, df.dn.values, df.bse.values)
    G = S.grid()
    tks = {"std": (("n1", 1.0), ("ntk", 2.0)), "slip2": (("ns2", 2.0),)}[cost]
    out = {k: np.full((len(G), len(df)), np.nan) for k, _ in tks}
    out.update({"xr_" + k: np.full((len(G), len(df)), -1, np.int16) for k, _ in tks})
    for j, (vid, *_r, g) in enumerate(G):
        for k, tk in tks:
            r = pr.price(g, tk)
            out[k][j] = r["net"]
            out["xr_" + k][j] = r["xr"]
        if j % 500 == 0:
            print(cost, j, flush=True)
    for k, tk in tks:
        out[k + "_appx"] = pr.price(S.APPX, tk)["net"]
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE / f"enets_{cost}.npz", vids=np.array([x[0] for x in G]), **out)
    print(cost, "rows", len(G), "done", flush=True)


if __name__ == "__main__":
    c = (sys.argv[1:] or [""])[0]
    if c not in ("std", "slip2"):
        sys.exit(__doc__)
    run(c)
