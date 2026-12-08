"""R211 W (whole lots, Boss 1 Dec 2026: "indian market dont support only whole number of lots"; "re-run the comparison
properly with whole lots only"): every trade of the lot comparison re-priced by its own engine at k = 1 and k = 2 whole lots.

At k lots the engine is given the k-lot quantity (k x the lot size), so
- every charge is computed on the k-lot quantity, with Zerodha's brokerage once per order (Rs 20 a side + 18% GST, one
  buy order and one sale order of k lots; obuy.costs.Costs.charge);
- the slippage bucket reads the k-lot order's size (the 5-minute volume in units of the k-lot order: a bigger order can
  pay more half-spread ticks), for the buy and for the sale (R207 Amendment C fix 7, here for both sides);
- the rupee levels stay per lot (x k in rupees, so the same premium levels).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r211_r72_enhance/W/r211wprice.py base    # R72 today (R186's engine) -> base_lots.npz
    python3 research/hunt/r211_r72_enhance/W/r211wprice.py combo slip2      # the lock 1500/1000 exit (E's engine) at 2x
    python3 research/hunt/r211_r72_enhance/W/r211wprice.py combo std        # ... at 1x  -> combo_lots_<cost>.npz

`base` re-runs C's chain (R202's R72 walk, r211cwalk.chain) and prices every unit again with R186's own lots argument
(r186engine.price(lots=k): qty = lot x k, charges on qty, lock levels x k) at R186's SLIP2 (levels at SLIP2, as G) and at
SLIP1. The app's 1-lot walk keeps its entries (no re-walk at 2 lots, the convention of G / C). Parity: k = 1 must equal
G's net2 (2x) and net (1x) exactly.
`combo` prices the combination's exit (E3 lock 1500/1000, no stop, 90 min, 1-ITM) on the app's 2,315 trades with E's
Pricer (R207's simulate) given qty x k and the shape's rupee levels x k. Parity: k = 1 must equal C's cnets.

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
CCACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
WCACHE = Path("~/.cache/iraalgo/r211/W").expanduser()
L1590 = "E3|lock 1500/1000 tgt none stop none time 90|1ITM"
KS = (1, 2)


def scale_shape(g: dict, k: int) -> dict:
    """An E shape for a k-lot position priced on the k-lot quantity: rupee amounts (per lot) times k, so the premium
    levels are the 1-lot shape's. Fractions (stop, % target, trail) and times are unchanged."""
    out = dict(g)
    for key in ("tgt_rs", "rs_arm", "rs_step", "be_rs"):
        out[key] = float(g.get(key, 0.0)) * k
    return out


def cmd_base():
    sys.path.insert(0, str(STUDY / "C"))
    import r211cwalk as CW
    Z, M, S6, usA, P, sc, thr, pr = CW.chain()
    import engine as E                                   # hunt/r51/engine.py (the SLIP tuples)
    z = np.load(CCACHE / "cands.npz")
    meta = json.loads((CCACHE / "cands_meta.json").read_text())
    bi = np.asarray(meta["base_idx"], int)
    g, j = z["g"][bi], z["j"][bi]
    import pandas as pd
    G = pd.read_parquet(Path("~/.cache/iraalgo/r211/G/trades.parquet").expanduser())
    out = {}
    for cost, slip in (("s2", E.SLIP2), ("1x", E.SLIP1)):
        for k in KS:
            E.SLIP = tuple(slip)
            try:
                prk = Z.priced("R72", usA, k, lock="L500")
            finally:
                E.SLIP = tuple(E.SLIP1)
            rows = [prk[a][b] for a, b in zip(g, j)]
            assert all(r is not None for r in rows), "a base trade lost its fill at k lots"
            assert all(int(r["lots"]) == k for r in rows)
            out[f"net_{cost}_{k}"] = np.array([r["net"] for r in rows], float)
            out[f"rE_{cost}_{k}"] = np.array([r["rE"] for r in rows], float)
            out[f"er_{cost}_{k}"] = np.array([r["er"] for r in rows], int)
            out[f"xr_{cost}_{k}"] = np.array([r["xr"] for r in rows], int)
            out[f"qty_{cost}_{k}"] = np.array([r["qty"] for r in rows], float)
            print(cost, k, round(float(out[f"net_{cost}_{k}"].sum())), flush=True)
    par = dict(s2=float(np.max(np.abs(out["net_s2_1"] - G.net2.to_numpy(float)))),
               x1=float(np.max(np.abs(out["net_1x_1"] - G.net.to_numpy(float)))),
               xr_1x=int((out["xr_1x_1"] != G.xr.to_numpy(int)).sum()),
               qty2=bool(np.allclose(out["qty_s2_2"], 2 * out["qty_s2_1"])),
               xr_moved_at_2_s2=int((out["xr_s2_2"] != out["xr_s2_1"]).sum()),
               er_moved_at_2_s2=int((out["er_s2_2"] != out["er_s2_1"]).sum()))
    print("parity", par, flush=True)
    assert par["s2"] < 1e-6 and par["x1"] < 1e-6 and par["qty2"], par
    WCACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(WCACHE / "base_lots.npz", base_idx=bi, **out)
    (WCACHE / "base_parity.json").write_text(json.dumps(par))


def cmd_combo(cost: str):
    sys.path.insert(0, str(STUDY / "C"))
    import r211ceng as CE
    S = CE.setup(cost)
    c, P = CE.load_cands()
    meta = json.loads((CCACHE / "cands_meta.json").read_text())
    bi = np.asarray(meta["base_idx"], int)
    tk, key = {"slip2": (2.0, "ns2"), "std": (1.0, "n1")}[cost]
    g = CE.shape_of(S, L1590)
    ref = np.load(CCACHE / f"cnets_{cost}.npz")
    vids = [str(v) for v in ref["vids"]]
    refn = np.asarray(ref[key][vids.index(L1590)], float)[bi]
    out = {}
    for k in KS:
        pr = S.Pricer(P[bi], c["er"][bi], c["sq"][bi], c["qty"][bi] * k, c["dn"][bi], c["bse"][bi])
        r = pr.price(scale_shape(g, k), tk)
        out[f"net_{k}"], out[f"rE_{k}"], out[f"xr_{k}"], out[f"ef_{k}"] = r["net"], r["real_e"], r["xr"], r["ef"]
        print(cost, k, round(float(np.nansum(r["net"]))), flush=True)
    d = np.abs(np.nan_to_num(out["net_1"], nan=1e9) - np.nan_to_num(refn, nan=1e9))
    par = dict(max_abs_k1=float(d.max()), nan_same=bool((np.isnan(out["net_1"]) == np.isnan(refn)).all()),
               nan_same_k2=bool((np.isnan(out["net_1"]) == np.isnan(out["net_2"])).all()),
               xr_moved_at_2=int((out["xr_2"] != out["xr_1"]).sum()))
    print("parity", par, flush=True)
    assert par["max_abs_k1"] < 1e-6 and par["nan_same"] and par["nan_same_k2"], par
    WCACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(WCACHE / f"combo_lots_{cost}.npz", base_idx=bi, qty1=c["qty"][bi], **out)
    (WCACHE / f"combo_parity_{cost}.json").write_text(json.dumps(par))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["base"]:
        cmd_base()
    elif a[:1] == ["combo"] and a[1:2] and a[1] in ("std", "slip2"):
        cmd_combo(a[1])
    else:
        sys.exit(__doc__)
