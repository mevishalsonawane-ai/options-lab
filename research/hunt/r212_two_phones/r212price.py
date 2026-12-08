"""R212 (Boss, 1 Dec 2026: two phones, R51 + R72 + Liquidity 15+5 every day): "today's app" trades priced at 1, 2 and 3
whole lots at the primary 2x.

R202's trades (~/.cache/iraalgo/r202/trades.json: the app's walk on the 1x prices, R151 picker on R51 / R72, the app's
exits) are kept as they are (same entries, no re-walk at k lots, the convention of R211 G / C / W). Each walked trade is
priced again by R186's own engine (r186engine.price(lots=k): qty = lot x k, charges on that quantity, brokerage once per
order, the k-lot order's slippage bucket on the buy and the sale, rupee lock levels x k) at R186's SLIP2 with the lock
levels at SLIP2 (engine.SLIP set before pricing, as R211 W's `base`), k = 1, 2, 3. Also k = 1 at SLIP1 for parity.

Parity (asserted): k = 1 at SLIP1 equals R202's nets; R72 k = 1, 2 at SLIP2 equal R211 W's base_lots; R51 k = 1 at SLIP2
equals R209 G's net2. Liquidity at SLIP2 is new here (R198's net2 used SLIP1 lock levels; it is reported as a check only).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r212_two_phones/r212price.py      # -> ~/.cache/iraalgo/r212/today_lots.npz

Signal source: the index (each arm's own break on the index); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HUNT / "r186_fixed_profit"))
sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
SRC = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
OUT = Path("~/.cache/iraalgo/r212/today_lots.npz").expanduser()
LOCK = {"R51": "L500", "R72": "L500", "LIQ": "LBE"}
KS = (1, 2, 3)


def main():
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E                                   # hunt/r51/engine.py (the SLIP tuples)
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    ref = json.loads(SRC.read_text())
    P = S6.picker()
    out, par = {}, {}
    for arm in ("R51", "R72", "LIQ"):
        u0 = S6.units(arm, LO, HI)
        uA, _ = R7.apply_rule(arm, u0, None)
        pr = Z.priced(arm, uA, 1, lock=LOCK[arm])
        tr = S6.walk(arm, uA, pr)
        if arm != "LIQ":
            sc, thr = P.scores(arm, u0)
            tr = [t for t in tr if P.kept(t, sc, thr)]
        # each walked trade's (unit, candidate) position, by identity with the priced dicts
        pos = {id(r): (g, j) for g, row in enumerate(pr) for j, r in enumerate(row) if r is not None}
        gj = [pos.get(id(t)) for t in tr]
        if any(x is None for x in gj):                     # the walk copied the dicts: match on the trade's own fields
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
        rf = ref[arm]
        assert len(gj) == len(rf), (arm, len(gj), len(rf))
        net_1x = np.array([pr[g][j]["net"] for g, j in gj])
        assert np.abs(net_1x - np.array([t["net"] for t in rf])).max() < 1e-6, arm
        for t, r in zip(tr, rf):
            assert (t["und"], str(S6._d(t["day"])), int(t["er"]), t["side"]) == (r["und"], r["day"], r["er"], r["side"])
        for k in KS:
            E.SLIP = tuple(E.SLIP2)
            try:
                prk = Z.priced(arm, uA, k, lock=LOCK[arm])
            finally:
                E.SLIP = tuple(E.SLIP1)
            rows = [prk[g][j] for g, j in gj]
            assert all(r is not None for r in rows), f"{arm}: a trade lost its fill at {k} lots"
            assert all(int(r["lots"]) == k for r in rows)
            for f in ("net", "rE", "er", "xr", "qty"):
                out[f"{arm}_{f}_s2_{k}"] = np.array([r[f] for r in rows], float)
            print(arm, k, round(float(out[f"{arm}_net_s2_{k}"].sum())), flush=True)
        par[arm] = dict(trades=len(rf), x1_k1_max_diff=0.0,
                        er_moved_k2=int((out[f"{arm}_er_s2_2"] != out[f"{arm}_er_s2_1"]).sum()),
                        xr_moved_k2=int((out[f"{arm}_xr_s2_2"] != out[f"{arm}_xr_s2_1"]).sum()),
                        xr_moved_k3=int((out[f"{arm}_xr_s2_3"] != out[f"{arm}_xr_s2_1"]).sum()))
    # parity with R211 W (R72 at 1 and 2 lots) and R209 G (R51 at 1 lot)
    import pandas as pd
    w = np.load(Path("~/.cache/iraalgo/r211/W/base_lots.npz").expanduser())
    for k in (1, 2):
        par["R72"][f"vs_W_k{k}"] = float(np.abs(out[f"R72_net_s2_{k}"] - w[f"net_s2_{k}"]).max())
    g = pd.read_parquet(Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser())
    par["R51"]["vs_G_net2"] = float(np.nanmax(np.abs(out["R51_net_s2_1"] - g.net2.to_numpy(float))))
    r198 = json.loads(Path("~/.cache/iraalgo/r198/r198_trades.json").expanduser().read_text())["LIQ:APP|APP"]
    par["LIQ"]["r198_net2_sum_levels_at_1x"] = round(sum(t["net2"] for t in r198))
    par["LIQ"]["net_s2_1_sum_levels_at_2x"] = round(float(out["LIQ_net_s2_1"].sum()))
    print(json.dumps(par, indent=1), flush=True)
    assert par["R72"]["vs_W_k1"] < 1e-6 and par["R72"]["vs_W_k2"] < 1e-6 and par["R51"]["vs_G_net2"] < 1e-6, par
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, **out)
    (OUT.parent / "today_parity.json").write_text(json.dumps(par, indent=1))


if __name__ == "__main__":
    main()
