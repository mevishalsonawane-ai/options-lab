"""R217 R52 pricing (PREREG.md): R52 step lock (R207 "Step lock Tnone M90", R212 final4's R52) on R207's 1,036 rows, 1-ITM,
by R207's own engine (Amendment C), in one process per cost level with its own numba cache (R214's method: r206sim's
FB / FS / FST are set before r207sim is imported and before anything compiles).

    OMP_NUM_THREADS=1 python3 research/hunt/r217_loss_3min_exit/r217r52.py r207    # R207's 2x: 2 x ticks, SLIP1 (parity)
    OMP_NUM_THREADS=1 python3 research/hunt/r217_loss_3min_exit/r217r52.py slip2   # the primary 2x: R186 SLIP2, 2 x ticks
    OMP_NUM_THREADS=1 python3 research/hunt/r217_loss_3min_exit/r217r52.py std     # 1x: SLIP1, 1 x ticks
    -> ~/.cache/iraalgo/r217/r52_<cost>.npz (outside git)

Parity (asserted): the r207 run gives R207's reported T1 - T3 total (859 trades, +Rs 2,36,984). Signal source: the index
(R52's value area and 09:20 open); only the option is bought. Plain-English notes, 4 Dec 2026.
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
OUT = Path("~/.cache/iraalgo/r217").expanduser()
SLIP1 = (1.0005, 0.9995, 0.999)
SLIP2 = (1.001, 0.999, 0.998)
COSTS = {"r207": (SLIP1, 2.0), "slip2": (SLIP2, 2.0), "std": (SLIP1, 1.0)}
GEO = dict(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=90)
E_MIN, SQ = 5, 355
EXPECT = dict(trades=859, net=236984)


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
    assert (S6.FB, S6.FS, S6.FST) == SLIP1
    S6.FB, S6.FS, S6.FST = fb, fs, fst
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (fb, fs, fst)
    import r207data as D
    df, P = D.load(with_paths=True)
    P1 = np.ascontiguousarray(P[1], dtype=np.float64)
    qty = df.qty.values.astype(float)
    g = S7.geo(**GEO)
    r = S7.price(P1, qty, df.day.values, df.bse.values, g, tk)
    ent = S7._entries(P1, E_MIN, SQ, qty, tk, 1.0)
    ok = np.isfinite(ent[:, 1])
    be = np.where(ok, S6.breakeven(np.where(ok, ent[:, 1], 1.0), qty, S6.dn_of(df.day.values), df.bse.values), 0.0)
    n = len(df)
    o = S7._sim_all(P1, E_MIN, SQ, g["stop_f"], np.full(n, -1.0), -1.0, np.full(n, -1.0), S7.LADDERS[g["steps"]], be,
                    g["rs_arm"], g["rs_step"], g["tr_arm"], g["tr_gap"], int(g["tmax"]), int(g["np_m"]), g["np_g"], qty, tk,
                    g["be_rs"], 1.0, 1.0)
    assert np.allclose(o[:, 1], r["real_e"], equal_nan=True) and np.allclose(o[:, 2], r["real_x"], equal_nan=True)
    # the real fill by hand on the filled rows: the open x FB + tk x ticks x 0.05 (checks the cost level reached numba)
    f = np.flatnonzero(ok)[:50]
    for i in f:
        ef = int(o[i, 3])
        hand = np.round(P1[i, 0, ef] * fb * 100.0) / 100.0 + tk * ent[i, 3] * 0.05
        assert abs(hand - o[i, 1]) < 1e-9, (i, hand, o[i, 1])
    net = r["net"]
    blk = np.array([str(x) for x in df.block.values])
    k = (blk != "") & np.isfinite(net)
    got = dict(trades=int(k.sum()), net=int(round(float(net[k].sum()))))
    if cost == "r207":
        assert got == EXPECT, got
    np.savez_compressed(OUT / f"r52_{cost}.npz", day=np.array([str(d) for d in df.day.values]), und=np.array([str(x) for x in df.und.values]),
                        qty=qty, bse=df.bse.values.astype(bool), block=blk, ef=np.nan_to_num(o[:, 3], nan=-1).astype(int),
                        xr=np.nan_to_num(o[:, 4], nan=-1).astype(int), why=r["why"], real_e=r["real_e"], real_x=r["real_x"],
                        net=net, raw_e=o[:, 0])
    info = dict(cost=cost, fb_fs_fst=[fb, fs, fst], tk=tk, rows=n, filled=int(ok.sum()), t1t3=got,
                parity_r207=(got == EXPECT) if cost == "r207" else None)
    (OUT / f"r52_{cost}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 1 and a[0] in COSTS:
        main(a[0])
    else:
        sys.exit(__doc__)
