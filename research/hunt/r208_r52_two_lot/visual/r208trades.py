"""R208 visual, step 1: per-trade 2x nets of three R52 versions over Boss's window (20 Nov 2024 - 13 Nov 2026), priced by
R207's and R208's own engines (Amendment C fills), so they equal the registries. Writes ~/.cache/iraalgo/r208/visual.json
(outside git). Plain-English notes, 1 Dec 2026.

- BASE: R52 today at 2 lots (the app's exit, 1-ITM, both lots; the same prices as R207's A5_BASE_1ITM, charges on 2q)
- A4  : R207's closest 2-lot version, A4_ATM_T1500_TR10_10_Snone_M60 (lot 2 never reacts to lot 1)
- LINK: the best R208 linked version (Amendment A: the first finalist; with none, results/r208.json's best_id)

All three are fixed shapes, priced on every row of the window, including 20 Nov 2024 - Mar 2025 (T1's training span).
Each trade keeps its lots' own nets (l1, l2) so the page can show each lot's win rate.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import r208run as RR  # noqa: E402  (sets R207's paths)
import r208sim as S  # noqa: E402
import r207data as D  # noqa: E402
import r207search as R7  # noqa: E402

A4_ID = "A4_ATM_T1500_TR10_10_Snone_M60"
OUT = RR.CACHE / "visual.json"


def main():
    df, P = D.load(with_paths=True)
    bk = R7.Book(df, P)
    base = R7.baseline_nets(df, bk)
    r207 = pd.read_csv(RR.R207_REGISTRY)
    out_j = json.loads((RR.RESULTS / "r208.json").read_text())
    link_id = (out_j["finalists"] or [out_j["best_id"]])[0]
    reg = pd.read_csv(RR.REGISTRY)
    g8 = json.loads(reg.loc[reg.id == link_id, "recipe"].iloc[0])
    N = {"BASE": dict(n2=base[2], l1=base[2] / 2, l2=base[2] / 2, lots=np.full(len(df), 2)),
         "A4": bk.nets(json.loads(r207.loc[r207.id == A4_ID, "recipe"].iloc[0])["geo"]),
         "LINK": RR.nets(df, {m: np.ascontiguousarray(P[m], dtype=np.float64) for m in (0, 1)}, g8)}
    out = dict(ids={"BASE": "R52 today at 2 lots (A5_BASE_1ITM's prices)", "A4": A4_ID, "LINK": link_id})
    for k, n in N.items():
        t = np.isfinite(n["n2"])
        out[k] = [dict(day=str(d), und=u, net=float(x), l1=float(a), l2=float(b), lots=2, block=bb)
                  for d, u, x, a, b, bb, tt in zip(df.day, df.und, n["n2"], n["l1"], n["l2"], df.block, t) if tt]
        blk = [x for x in out[k] if x["block"]]
        print(k, len(out[k]), round(sum(x["net"] for x in out[k])), "| blocks",
              len(blk), round(sum(x["net"] for x in blk)), "lot 1", round(np.mean([x["l1"] > 0 for x in blk]), 4),
              "lot 2", round(np.mean([x["l2"] > 0 for x in blk]), 4))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
