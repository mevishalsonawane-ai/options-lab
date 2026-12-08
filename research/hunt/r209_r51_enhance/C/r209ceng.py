"""R209 family C, step 1 (PREREG Amendment C, items 1 and 5): every family-E exit shape priced through E's own code at
1x, ticks-only 2x (E's own 2x) and the primary 2x (R186's SLIP2: 1.001 / 0.999 / 0.998 and two half-spread ticks), plus
the random-entry twins of the eight tests. Nothing in E is edited.

    python3 research/hunt/r209_r51_enhance/C/r209ceng.py grid std      # 1x and ticks-only 2x (E's own constants)
    python3 research/hunt/r209_r51_enhance/C/r209ceng.py grid slip2    # the primary 2x
    python3 research/hunt/r209_r51_enhance/C/r209ceng.py grid std_asE  # 1x / ticks-only with E's own BSE flags (parity)
    python3 research/hunt/r209_r51_enhance/C/r209ceng.py twins IN.json OUT.json    # SLIP2 twins (called by r209csearch)

How SLIP2 is reached through E's code: r206sim's fill multipliers FB / FS / FST are module constants that numba reads when
a function compiles, and r207sim imports them from r206sim. With `slip2` this process points numba at an empty cache
directory of its own, sets r206sim's FB / FS / FST to SLIP2's before r207sim and r209esim are imported (so before anything
compiles), and prices with tk = 2. `std` uses E's own constants and numba cache directory of its own too.
Output: ~/.cache/iraalgo/r209/C/enets_<cost>.npz (rows in R202's order; outside git). Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path("~/.cache/iraalgo/r209/C").expanduser()
SLIP2 = (1.001, 0.999, 0.998)
SLIP1 = (1.0005, 0.9995, 0.999)


def setup(cost: str):
    """Import E's modules for `cost` ('std' or 'slip2'). Must run before numba compiles anything in this process."""
    if "numba" in sys.modules and cost.startswith("slip2"):
        raise RuntimeError("numba already imported: SLIP2 constants would not reach compiled functions")
    os.environ["NUMBA_CACHE_DIR"] = str(CACHE / ("numba_slip2" if cost.startswith("slip2") else "numba_std"))
    hunt = HERE.parents[1]
    for p in (HERE.parent / "E", hunt / "r207_r52_winrate65", hunt / "r206_r52_enhance"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r206cfg  # noqa: F401
    import r206sim as S6
    if cost.startswith("slip2"):
        S6.FB, S6.FS, S6.FST = SLIP2
    else:
        assert (S6.FB, S6.FS, S6.FST) == SLIP1
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (S6.FB, S6.FS, S6.FST)
    import r209edata as D
    import r209esim as S
    return D, S, S6


def load_rows(D, as_e: bool = False):
    """E's loader with the index and side taken from R202's trades (G's trades.parquet, R202's order). E's build appended
    `und` and `side` per index (grouped), not per row, so in r51_paths.npz those two columns are out of line with the rest
    (846 of 3,014 rows carry another row's BSE flag, which sets their charges). The paths, strikes, rows, days and nets are
    in line (checked). as_e=True keeps E's own columns (to reproduce E's registry)."""
    import numpy as np
    import pandas as pd
    df, P = D.load()
    if as_e:
        return df, P
    g = pd.read_parquet(Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser())
    assert len(g) == len(df) and (g.strike.values == df.strike.values).all() and (g.er.values == df.er.values).all()
    assert (np.abs(g.net.values - df.net1.values) < 1e-6).all()
    df["und"] = g.und.values
    df["side"] = g.side.values
    df["bse"] = df.und.isin(D.BSE).values
    return df, P


def grid(cost: str):
    import numpy as np
    D, S, _ = setup(cost)
    as_e = cost == "std_asE"
    df, P = load_rows(D, as_e)
    pr = S.Pricer(P, df.er.values, df.sq.values, df.qty.values, df.dn.values, df.bse.values)
    G = S.grid()
    tks = {"std": (("n1", 1.0), ("ntk", 2.0)), "std_asE": (("n1", 1.0), ("ntk", 2.0)), "slip2": (("ns2", 2.0),)}[cost]
    out = {k: np.full((len(G), len(df)), np.nan) for k, _ in tks}
    xr = {}
    for j, (vid, *_r, g) in enumerate(G):
        for k, tk in tks:
            r = pr.price(g, tk)
            out[k][j] = r["net"]
    # the parity row APPX (the app's exit as R207's engine can express it): used for the twins of the app's-exit rows
    for k, tk in tks:
        out[k + "_appx"] = pr.price(S.APPX, tk)["net"]
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE / f"enets_{cost}.npz", vids=np.array([x[0] for x in G]), **out)
    print(cost, {k: round(float(np.nansum(v))) for k, v in out.items() if v.ndim == 1})


def twins(inp: str, outp: str):
    """IN: {"rows": [{"name", "shape" (E recipe dict; None = APPX), "take" (row indices), "lots", "seed"}], "n": 200}. Per row:
    the real net and wins of its taken trades priced by E's engine at SLIP2 at their own fill rows, and n twins (each taken
    trade's own contract on its day, entry row uniform in [5, sq - 31]): their nets and (wins, filled)."""
    import numpy as np
    D, S, _ = setup("slip2")
    spec = json.loads(Path(inp).read_text())
    df, P = load_rows(D)
    e0, sq = df.er.values.astype(np.int64), df.sq.values.astype(np.int64)
    res = {}
    for row in spec["rows"]:
        take = np.asarray(row["take"], int)
        w = np.asarray(row.get("lots") or [1.0] * len(take), float)        # lots per taken trade (a sizing row)
        g = S.APPX if row["shape"] is None else row["shape"]       # None: the app's exit as E's parity row APPX
        sub = lambda a: np.asarray(a)[take]  # noqa: E731
        Ps = P[take]
        real = S.Pricer(Ps, sub(e0), sub(sq), sub(df.qty.values), sub(df.dn.values), sub(df.bse.values)).price(g, 2.0)["net"]
        rng = np.random.default_rng(int(row.get("seed", spec.get("seed", 209))))
        hi = np.maximum(sub(sq) - 31, 6)
        tn, tw = [], []
        for _ in range(int(spec.get("n", 200))):
            e = rng.integers(5, hi)
            x = S.Pricer(Ps, e, sub(sq), sub(df.qty.values), sub(df.dn.values), sub(df.bse.values)).price(g, 2.0)["net"]
            f = np.isfinite(x)
            tn.append(float((x[f] * w[f]).sum()))
            tw.append([int((x[f] > 0).sum()), int(f.sum())])
        f = np.isfinite(real)
        res[row["name"]] = dict(trades=int(len(take)), filled=int(f.sum()), real_net=float((real[f] * w[f]).sum()),
                                real_wins=int((real[f] > 0).sum()), twin_net=tn, twin_wins_filled=tw)
    Path(outp).write_text(json.dumps(res))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["grid"]:
        grid(a[1])
    elif a[:1] == ["twins"]:
        twins(a[1], a[2])
    else:
        sys.exit(__doc__)
