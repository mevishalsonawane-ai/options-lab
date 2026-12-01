"""R213 family C engine (../PREREG_C.md sections 1, 4 and 6): family E's exit shapes priced on every Liquidity candidate's
contract paths (`r213cwalk.py cands`) through E's own code (`r213esim.Pricer`, R207's simulate with Amendment C, the padded
breakeven, the fill multipliers as arguments), at 1x, ticks-only 2x and the primary 2x (SLIP2, two half-spread ticks) at
1 lot, and at 1x and the primary 2x at 2 whole lots (qty x 2, rupee knobs x 2, R211 W); plus the random-entry twins of the
eight tests. Nothing in E is edited.

    python3 research/hunt/r213_liq_enhance/C/r213ceng.py price       # reads shapes.json -> cnets.npz
    python3 research/hunt/r213_liq_enhance/C/r213ceng.py twins IN.json OUT.json   (called by r213csearch)

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CACHE = Path("~/.cache/iraalgo/r213/C").expanduser()
BSE = ("SENSEX", "BANKEX")
RUNS = (("n1", "1x", 1), ("ntk", "tk", 1), ("ns2", "s2", 1), ("n1k2", "1x", 2), ("ns2k2", "s2", 2))


def setup():
    os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE / "numba"))
    p = str(HERE.parent / "E")
    if p not in sys.path:
        sys.path.insert(0, p)
    import r213esim as S
    return S


def load_cands():
    z = np.load(CACHE / "cands.npz")
    cols = {k: z[k] for k in z.files if k != "P"}
    cols["bse"] = np.isin(cols["und"], BSE)
    return cols, z["P"].astype(np.float64)


def shape_of(S, vid: str) -> dict:
    if vid == "APPX":
        return S.APPX
    return {g[0]: g[5] for g in S.grid()}[vid]


def pricer(S, c, P, idx=None, e=None):
    sub = (lambda a: np.asarray(a)) if idx is None else (lambda a: np.asarray(a)[idx])
    return S.Pricer(P if idx is None else P[idx], sub(c["er"]) if e is None else e, sub(c["sq"]), sub(c["fx"]),
                    sub(c["qty"]), sub(c["dn"]), sub(c["bse"]))


def price():
    S = setup()
    c, P = load_cands()
    vids = json.loads((CACHE / "shapes.json").read_text())
    pr = pricer(S, c, P)
    n = len(c["er"])
    out = {k: np.full((len(vids), n), np.nan) for k, _, _ in RUNS}
    out["xr1"] = np.full((len(vids), n), -1, np.int64)
    out["xr2"] = np.full((len(vids), n), -1, np.int64)
    for j, vid in enumerate(vids):
        g = shape_of(S, vid)
        for key, cost, k in RUNS:
            r = pr.price(g, cost, k)
            out[key][j] = r["net"]
            if (key, k) in (("n1", 1), ("ns2", 1)):
                out["xr1" if key == "n1" else "xr2"][j] = np.where(np.isfinite(r["net"]), r["xr"], -1)
    np.savez_compressed(CACHE / "cnets.npz", vids=np.array(vids), **out)
    print("shapes", len(vids), flush=True)


def twins(inp: str, outp: str):
    """IN: {"rows": [{"name", "shape" (an E vid, or "APPX" for the app's exit), "take" (candidate indices), "lots",
    "seed"}], "n": 200}. Per row: the real net and wins of its taken trades priced by E's engine at the primary 2x at their
    own fill rows and lots, and n twins (each taken trade's own contract on its day, entry row uniform in [5, sq - 31])."""
    S = setup()
    spec = json.loads(Path(inp).read_text())
    c, P = load_cands()
    sq = c["sq"].astype(np.int64)
    res = {}
    for row in spec["rows"]:
        take = np.asarray(row["take"], int)
        w = np.asarray(row.get("lots") or [1] * len(take), int)
        g = shape_of(S, row["shape"])
        if not len(take):
            res[row["name"]] = dict(trades=0, filled=0, real_net=0.0, real_wins=0, twin_net=[0.0] * int(spec.get("n", 200)),
                                    twin_wins_filled=[[0, 0]] * int(spec.get("n", 200)))
            continue

        def mk(e):
            tot = np.full(len(take), np.nan)
            for k in (1, 2):
                m = w == k
                if m.any():
                    tot[m] = pricer(S, c, P, take[m], np.asarray(e)[m]).price(g, "s2", k)["net"]
            return tot

        real = mk(c["er"][take])
        rng = np.random.default_rng(int(row.get("seed", 213)))
        hi = np.maximum(sq[take] - 31, 6)
        tn, tw = [], []
        for _ in range(int(spec.get("n", 200))):
            x = mk(rng.integers(5, hi).astype(np.int64))
            f = np.isfinite(x)
            tn.append(float(x[f].sum()))
            tw.append([int((x[f] > 0).sum()), int(f.sum())])
        f = np.isfinite(real)
        res[row["name"]] = dict(trades=int(len(take)), filled=int(f.sum()), real_net=float(real[f].sum()),
                                real_wins=int((real[f] > 0).sum()), twin_net=tn, twin_wins_filled=tw)
    Path(outp).write_text(json.dumps(res))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["price"]:
        price()
    elif a[:1] == ["twins"]:
        twins(a[1], a[2])
    else:
        sys.exit(__doc__)
