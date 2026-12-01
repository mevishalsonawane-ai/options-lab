"""R211 family C engine (PREREG_C.md sections 4 and 6): family E's exit shapes priced on every R72 candidate's contract paths
(`r211cwalk.py cands`) through E's own code (`r211esim.Pricer`, R207's simulate with Amendment C), at 1x and ticks-only 2x
("std", the engine's own fill constants) or at the primary 2x ("slip2": R186's SLIP2 1.001 / 0.999 / 0.998 and two
half-spread ticks), plus the random-entry twins of the eight tests. R209 C's method: each cost in its own process with its
own numba cache directory; r206sim's FB / FS / FST are set before anything compiles. Nothing in E is edited.

    python3 research/hunt/r211_r72_enhance/C/r211ceng.py price std    # reads shapes.json -> cnets_std.npz
    python3 research/hunt/r211_r72_enhance/C/r211ceng.py price slip2  # -> cnets_slip2.npz
    python3 research/hunt/r211_r72_enhance/C/r211ceng.py twins IN.json OUT.json   (called by r211csearch)

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
SLIP2 = (1.001, 0.999, 0.998)
SLIP1 = (1.0005, 0.9995, 0.999)
BSE = ("SENSEX", "BANKEX")


def setup(cost: str):
    """Import E's engine for `cost` ('std' or 'slip2'). Must run before numba compiles anything in this process."""
    if "numba" in sys.modules and cost == "slip2":
        raise RuntimeError("numba already imported: SLIP2 constants would not reach compiled functions")
    os.environ["NUMBA_CACHE_DIR"] = str(CACHE / f"numba_{cost}")
    hunt = HERE.parents[1]
    for p in (HERE.parent / "E", hunt / "r207_r52_winrate65", hunt / "r206_r52_enhance"):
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
    import r211esim as S
    return S


def load_cands():
    import numpy as np
    z = np.load(CACHE / "cands.npz")
    cols = {k: z[k] for k in z.files if k != "P"}
    cols["bse"] = np.isin(cols["und"], BSE)
    return cols, z["P"].astype(np.float64)


def shape_of(S, vid: str) -> dict:
    if vid == "APPX":
        return S.APPX
    return {g[0]: g[5] for g in S.grid()}[vid]


def price(cost: str):
    import numpy as np
    S = setup(cost)
    c, P = load_cands()
    vids = json.loads((CACHE / "shapes.json").read_text())
    pr = S.Pricer(P, c["er"], c["sq"], c["qty"], c["dn"], c["bse"])
    tks = {"std": (("n1", 1.0), ("ntk", 2.0)), "slip2": (("ns2", 2.0),)}[cost]
    out = {k: np.full((len(vids), len(c["er"])), np.nan) for k, _ in tks}
    xr = np.full((len(vids), len(c["er"])), -1, np.int64)
    for j, vid in enumerate(vids):
        g = shape_of(S, vid)
        for k, tk in tks:
            r = pr.price(g, tk)
            out[k][j] = r["net"]
            if k in ("n1", "ns2") and k == tks[0][0]:
                xr[j] = np.where(np.isfinite(r["net"]), r["xr"], -1)
    np.savez_compressed(CACHE / f"cnets_{cost}.npz", vids=np.array(vids), xr=xr, **out)
    print(cost, "shapes", len(vids), flush=True)


def twins(inp: str, outp: str):
    """IN: {"rows": [{"name", "shape" (an E vid, or "APPX" for the app's exit), "take" (candidate indices), "lots",
    "seed"}], "n": 200}. Per row: the real net and wins of its taken trades priced by E's engine at SLIP2 at their own fill
    rows, and n twins (each taken trade's own contract on its day, entry row uniform in [5, sq - 31])."""
    import numpy as np
    S = setup("slip2")
    spec = json.loads(Path(inp).read_text())
    c, P = load_cands()
    e0, sq = c["er"].astype(np.int64), c["sq"].astype(np.int64)
    res = {}
    for row in spec["rows"]:
        take = np.asarray(row["take"], int)
        w = np.asarray(row.get("lots") or [1.0] * len(take), float)
        g = shape_of(S, row["shape"])
        sub = lambda a: np.asarray(a)[take]  # noqa: E731
        Ps = P[take]
        mk = lambda e: S.Pricer(Ps, e, sub(sq), sub(c["qty"]), sub(c["dn"]), sub(c["bse"])).price(g, 2.0)["net"]  # noqa: E731
        real = mk(sub(e0))
        rng = np.random.default_rng(int(row.get("seed", 211)))
        hi = np.maximum(sub(sq) - 31, 6)
        tn, tw = [], []
        for _ in range(int(spec.get("n", 200))):
            x = mk(rng.integers(5, hi))
            f = np.isfinite(x)
            tn.append(float((x[f] * w[f]).sum()))
            tw.append([int((x[f] > 0).sum()), int(f.sum())])
        f = np.isfinite(real)
        res[row["name"]] = dict(trades=int(len(take)), filled=int(f.sum()), real_net=float((real[f] * w[f]).sum()),
                                real_wins=int((real[f] > 0).sum()), twin_net=tn, twin_wins_filled=tw)
    Path(outp).write_text(json.dumps(res))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["price"] and a[1:2] and a[1] in ("std", "slip2"):
        price(a[1])
    elif a[:1] == ["twins"]:
        twins(a[1], a[2])
    else:
        sys.exit(__doc__)
