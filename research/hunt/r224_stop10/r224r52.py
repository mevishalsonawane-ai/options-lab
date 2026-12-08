"""R224 R52 pricing (PREREG.md): R52 step lock (R207 "Step lock Tnone M90", the R52 that R217 tested) on R207's 1,036 rows,
1-ITM, by R207's own engine, with the P-point premium stop added through the engine's own `stop_abs` (real fill - P, only
where tighter than R52's -30% stop, at least two ticks). One process per cost level with its own numba cache (R217's method).

    OMP_NUM_THREADS=1 python3 research/hunt/r224_stop10/r224r52.py slip2|std    # -> ~/.cache/iraalgo/r224/r52_<cost>.npz

Parity (asserted): P = none equals R217's r52_<cost>.npz nets row by row. Signal source: the index (R52's value area and the
09:20 open); only the option is bought. Plain-English notes, 6 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
R207 = HUNT / "r207_r52_winrate65"
OUT = Path("~/.cache/iraalgo/r224").expanduser()
SLIP1 = (1.0005, 0.9995, 0.999)
SLIP2 = (1.001, 0.999, 0.998)
COSTS = {"slip2": (SLIP2, 2.0), "std": (SLIP1, 1.0)}
GEO = dict(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=90)
E_MIN, SQ = 5, 355
VARIANTS = (0.0, 5.0, 10.0, 15.0, 20.0)       # 0 = none (the strategy as built)
TICK = 0.05


def point_stops(raw, real, P, stop_f=0.30):
    """Per row: real - P where tighter than raw x (1 - stop_f) and at least two ticks, else -1 (own stop)."""
    s = np.floor((real - P) / TICK + 1e-9) * TICK
    own = raw * (1.0 - stop_f)
    ok = np.isfinite(real) & (s >= 2 * TICK) & (s > own + 1e-9)
    return np.where(ok, np.round(s, 2), -1.0)


def main(cost: str):
    if "numba" in sys.modules:
        raise RuntimeError("numba already imported")
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ["NUMBA_CACHE_DIR"] = str(OUT / f"numba_r52_{cost}")
    for p in (str(R207), str(HUNT / "r206_r52_enhance")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import r206cfg  # noqa: F401
    import r206sim as S6
    (fb, fs, fst), tk = COSTS[cost]
    S6.FB, S6.FS, S6.FST = fb, fs, fst
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (fb, fs, fst)
    import r207data as D
    df, P = D.load(with_paths=True)
    P1 = np.ascontiguousarray(P[1], dtype=np.float64)
    qty = df.qty.values.astype(float)
    dn = S6.dn_of(df.day.values)
    bse = df.bse.values.astype(bool)
    g = S7.geo(**GEO)
    n = len(df)
    ent = S7._entries(P1, E_MIN, SQ, qty, tk, 1.0)
    ok = np.isfinite(ent[:, 1])
    be = np.where(ok, S6.breakeven(np.where(ok, ent[:, 1], 1.0), qty, dn, bse), 0.0)
    ref = np.load(Path("~/.cache/iraalgo/r217").expanduser() / f"r52_{cost}.npz")
    res = {}
    for v in VARIANTS:
        sabs = point_stops(ent[:, 0], ent[:, 1], v) if v > 0 else np.full(n, -1.0)
        o = S7._sim_all(P1, E_MIN, SQ, g["stop_f"], sabs, -1.0, np.full(n, -1.0), S7.LADDERS[g["steps"]], be,
                        g["rs_arm"], g["rs_step"], g["tr_arm"], g["tr_gap"], int(g["tmax"]), int(g["np_m"]), g["np_g"],
                        qty, tk, g["be_rs"], 1.0, 1.0)
        net = S6.net(o[:, 1], o[:, 2], qty, dn, bse)
        if v == 0:
            assert np.allclose(net, ref["net"], equal_nan=True), "R52 parity with R217"
        tag = "base" if v == 0 else f"S{int(v)}"
        res[tag] = dict(net=net, why=np.nan_to_num(o[:, 5], nan=0).astype(int), sabs=sabs,
                        xr=np.nan_to_num(o[:, 4], nan=-1).astype(int))
        k = np.isfinite(net)
        print(cost, tag, int(k.sum()), round(float(net[k].sum())), int((sabs > 0).sum()), flush=True)
    np.savez_compressed(OUT / f"r52_{cost}.npz", day=np.array([str(d) for d in df.day.values]),
                        und=np.array([str(x) for x in df.und.values]), block=np.array([str(x) for x in df.block.values]),
                        **{f"{t}|{k}": a for t, d in res.items() for k, a in d.items()})


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 1 and a[0] in COSTS:
        main(a[0])
    else:
        sys.exit(__doc__)
