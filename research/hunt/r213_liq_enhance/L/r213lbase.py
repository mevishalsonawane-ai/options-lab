"""R213 family L, step 1 (PREREG_L.md items 1 and 4): Liquidity 15+5 as the app runs it (R202's walk, R186's engine,
Boss's exit rule V4 / V5 = breakeven at +10% or +Rs 1,000 a lot, lock "LBE"), priced at whole lots k = 1 and 2 by R186's
own engine (r186engine.price(lots=k): qty = lot x k, charges on that quantity, brokerage once per order, the k-lot order's
slippage bucket, rupee levels x k), at the primary 2x = R186's SLIP2 WITH THE LEVELS AT SLIP2 (engine.SLIP set before
pricing, as R212 / R211 W; R211 C step 0's 1x-level bug is not repeated) and at 1x (SLIP1).

Also every app candidate of the window (all units, not only the walked ones) at 1 lot, primary 2x: the "app" label of
the raw training rows (the app exit's 2x net > 0 with the levels at SLIP2).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/L/r213lbase.py   # -> ~/.cache/iraalgo/r213/L/base_lots.parquet, cands2x.parquet

Parity (asserted): k = 1 at SLIP1 equals R202's nets; k = 1 and 2 at SLIP2 equal R212's today_lots.npz (LIQ).
Signal source: the index (Liquidity's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
SRC = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R212 = Path("~/.cache/iraalgo/r212/today_lots.npz").expanduser()
OUT = Path("~/.cache/iraalgo/r213/L").expanduser()


def main():
    sys.path.insert(0, str(HUNT / "r186_fixed_profit"))
    sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E                                   # hunt/r51/engine.py (the SLIP tuples)
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    rf = json.loads(SRC.read_text())["LIQ"]
    u0 = S6.units("LIQ", LO, HI)
    uA, _ = R7.apply_rule("LIQ", u0, None)
    pr = Z.priced("LIQ", uA, 1, lock="LBE")
    tr = S6.walk("LIQ", uA, pr)
    look = {}
    for g, row in enumerate(pr):
        for j, r in enumerate(row):
            if r is not None:
                look.setdefault((r["und"], str(r["day"]), int(r["er"]), r["side"], float(r["strike"]),
                                 round(float(r["net"]), 6)), []).append((g, j))
    gj = []
    for t in tr:
        c = look[(t["und"], str(t["day"]), int(t["er"]), t["side"], float(t["strike"]), round(float(t["net"]), 6))]
        assert len({(pr[g][j]["xr"], pr[g][j]["rE"]) for g, j in c}) == 1, "ambiguous candidate"
        gj.append(c[0])
    assert len(gj) == len(rf)
    for t, r in zip(tr, rf):
        assert (t["und"], str(S6._d(t["day"])), int(t["er"]), t["side"]) == (r["und"], r["day"], r["er"], r["side"])
    nets = {}
    for cost, slip in (("s2", E.SLIP2), ("1x", E.SLIP1)):
        for k in (1, 2):
            E.SLIP = tuple(slip)
            try:
                prk = Z.priced("LIQ", uA, k, lock="LBE")
            finally:
                E.SLIP = tuple(E.SLIP1)
            rows = [prk[g][j] for g, j in gj]
            assert all(r is not None and int(r["lots"]) == k for r in rows)
            nets[f"net_{cost}_{k}"] = np.array([r["net"] for r in rows], float)
            nets[f"xr_{cost}_{k}"] = np.array([r["xr"] for r in rows], int)
            nets[f"qty_{cost}_{k}"] = np.array([r["qty"] for r in rows], float)
            if (cost, k) == ("s2", 1):
                cand = [dict(und=key[0], day=str(key[1]), book=int(key[2]), er=int(c["er"]), side=c["side"],
                             strike=float(c["strike"]), net2=float(r["net"]) if r is not None else np.nan)
                        for (key, cands, _, _), row in zip(uA, prk) for c, r in zip(cands, row)]
    book = [int(uA[g][0][2]) for g, j in gj]
    df = pd.DataFrame(dict(i=np.arange(len(rf)), und=[r["und"] for r in rf], day=[r["day"] for r in rf],
                           er=[int(r["er"]) for r in rf], side=[r["side"] for r in rf],
                           strike=[float(r["strike"]) for r in rf], book=book, net_r202=[float(r["net"]) for r in rf],
                           **nets))
    z = np.load(R212)
    par = dict(trades=len(df),
               x1_k1_vs_r202=float(np.abs(df.net_1x_1 - df.net_r202).max()),
               s2_k1_vs_r212=float(np.abs(df.net_s2_1 - z["LIQ_net_s2_1"]).max()),
               s2_k2_vs_r212=float(np.abs(df.net_s2_2 - z["LIQ_net_s2_2"]).max()),
               sums={c: round(float(df[c].sum())) for c in ("net_1x_1", "net_1x_2", "net_s2_1", "net_s2_2")},
               qty2_double=bool(np.allclose(df.qty_s2_2, 2 * df.qty_s2_1)),
               candidates=len(cand), cand_priced=int(np.isfinite([c["net2"] for c in cand]).sum()))
    print(json.dumps(par, indent=1), flush=True)
    assert par["x1_k1_vs_r202"] < 1e-6 and par["s2_k1_vs_r212"] < 1e-6 and par["s2_k2_vs_r212"] < 1e-6, par
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "base_lots.parquet", index=False)
    pd.DataFrame(cand).to_parquet(OUT / "cands2x.parquet", index=False)
    (OUT / "base_parity.json").write_text(json.dumps(par, indent=1))


if __name__ == "__main__":
    main()
