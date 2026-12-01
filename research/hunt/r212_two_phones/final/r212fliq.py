"""R212 final (Boss, 1 Dec 2026: "provide me final results of 3 strategies with 2 phones"): Liquidity K75's trades.

Liquidity K75 = R213 C's row C-K75-FK-SLR-1lot-rw: the exit `E3|lock 750/250 tgt none stop none time 30|1ITM|noix` (lock
+Rs 250 a lot at +Rs 750, then Rs 250 under each further step; no rupee stop; 30-minute time stop; the 1-ITM option; the
app's index exits dropped), the gate fk_semi30 >= its block's training median (G's Q:fk_semi30:ge:q50), the learned skip
L_skip_lr_r15_app, re-walked (gate and skip act before Liquidity's walk, so a skipped signal frees its book), always 1 lot.

The gate threshold and the skip's model / cut are R213 C's own per-block frozen choices: block T1 (Apr - Dec 2025) uses
what was fitted on 20 Nov 2024 - late Mar 2025, T2 (Jan - Jun 2026) on 20 Nov 2024 - late Dec 2025, T3 (Jul - 13 Nov 2026)
on 20 Nov 2024 - late Jun 2026 (each up to the 5th-last trading day before the block). The exit itself was chosen after
R213 E read the whole window (in-sample pick).

This script rebuilds the row through R213 C's own World (r213csearch.World.row), checks it against C's registry (591
trades, Rs 1,96,136 at the primary 2x, 1 lot), then re-prices the taken trades through R213 E's engine (r213esim.Pricer,
the same call C used) at the primary 2x to get each trade's fill price (the premium the cash rule must pay), its fill and
exit minutes at that cost. Net per trade asserted equal to C's.

    OMP_NUM_THREADS=1 python3 research/hunt/r212_two_phones/final/r212fliq.py   # -> ~/.cache/iraalgo/r212/final/liq_k75.npz

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
C_DIR = HERE.parents[1] / "r213_liq_enhance" / "C"
OUT = Path("~/.cache/iraalgo/r212/final/liq_k75.npz").expanduser()
ROW = "C-K75-FK-SLR-1lot-rw"
EXPECT = dict(trades=591, net=196136)


def main():
    sys.path.insert(0, str(C_DIR))
    import r213csearch as CS
    import r213ceng as CE
    import r213cfam as CF
    W = CS.World()
    u = W.u
    lots, nets, size, _xr, ex = W.row("K75", "FK", "SLR", None, True)
    assert not size and set(np.unique(lots)) <= {0.0, 1.0}
    x2 = nets[("s2", 1)]
    taken = (lots > 0) & np.isfinite(x2) & u.sc
    idx = np.flatnonzero(taken)
    got = dict(trades=int(len(idx)), net=int(round(float(x2[idx].sum()))))
    assert got == EXPECT, (got, EXPECT)
    S = CE.setup()
    c, P = CE.load_cands()
    vid = CF.EXITS["K75"]
    assert all(ex[b] == vid for b in CF.BN)
    r = CE.pricer(S, c, P, idx).price(CE.shape_of(S, vid), "s2", 1)
    assert np.allclose(r["net"], x2[idx], atol=1e-6), "re-price != C's net"
    days = [str(d) for d in u.days[idx]]
    np.savez_compressed(OUT, idx=idx, day=np.array(days), und=c["und"][idx], side=c["side"][idx],
                        strike=c["strike"][idx], qty=c["qty"][idx], er=r["ef"], xr=r["xr"], real_e=r["real_e"],
                        net=r["net"], net1x=nets[("1x", 1)][idx], block=u.blk[idx])
    info = dict(row=ROW, **got, first=min(days), last=max(days), fill_rows_equal_cand_er=int((r["ef"] == c["er"][idx]).sum()),
                exit_row_s2_vs_walk_1x_differs=int((r["xr"] != W.xr1(ex)[idx]).sum()),
                by_block={b: dict(trades=int((u.blk[idx] == b).sum()), net=round(float(x2[idx][u.blk[idx] == b].sum())))
                          for b in CF.BN})
    (OUT.parent / "liq_k75.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
