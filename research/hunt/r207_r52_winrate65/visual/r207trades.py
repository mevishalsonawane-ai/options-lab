"""R207 visual, step 1: per-trade 2x nets of three R52 versions over Boss's window (20 Nov 2024 - 13 Nov 2026), priced by
R207's own engine with Amendment C (r207search.Book / system_take), so they equal the registry. Writes
~/.cache/iraalgo/r207/visual.json (outside git). Plain-English notes, 1 Dec 2026 (Amendment C rerun).

- BASE: R52 today (the app's exit, 1-ITM, 1 lot)                    = registry A5_BASE_1ITM
- LOCK: the best 1-lot version meeting the goal (by net per lot)     = A3_1ITM_L1500_500_T3000_S30_M60
- TWO : no 2-lot version meets the goal now (lot 2's own win rate stays under 65%), so this is the 2-lot row with the
        highest lower-per-lot win rate and net > 0 in every block   = A4_ATM_T1500_TR10_10_Snone_M60

Fixed shapes (no per-block choice, no learned part) are priced on every row of the window, including 20 Nov 2024 - Mar 2025
(T1's training span). A row chosen per block or with a learned part trades only in the test blocks, as the search scored it.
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
import r207data as D  # noqa: E402
import r207search as S  # noqa: E402

IDS = {"BASE": "A5_BASE_1ITM", "LOCK": "A3_1ITM_L1500_500_T3000_S30_M60", "TWO": "A4_ATM_T1500_TR10_10_Snone_M60"}
OUT = Path("~/.cache/iraalgo/r207/visual.json").expanduser()


def main():
    df, P = D.load(with_paths=True)
    bk = S.Book(df, P)
    R = pd.read_csv(HERE.parent / "registry.csv")
    out = {}
    for k, vid in IDS.items():
        rec = json.loads(R.loc[R.id == vid, "recipe"].iloc[0])
        if "per_block" in rec or rec.get("model"):
            _, N, take = S.system_take(df, bk, R, vid)
        else:               # a fixed shape: every priced row of the window, not only the blocks
            N = bk.nets(rec["geo"])
            take = np.isfinite(N["n2"])
            for r in rec.get("rules") or []:
                take &= S.rule_mask(df, r)
        out[k] = [dict(day=str(d), und=u, net=float(x), l1=float(a), l2=(float(b) if np.isfinite(b) else None), lots=int(L),
                       block=bb)
                  for d, u, x, a, b, L, bb, t in zip(df.day, df.und, N["n2"], N["l1"], N["l2"], N["lots"], df.block, take) if t]
        blk = [t for t in out[k] if t["block"]]
        print(k, vid, len(out[k]), round(sum(t["net"] for t in out[k])), "| blocks", len(blk),
              round(sum(t["net"] for t in blk)), "win lot 1", round(np.mean([t["l1"] > 0 for t in blk]), 4),
              "lot 2", round(np.mean([t["l2"] > 0 for t in blk if t["l2"] is not None]), 4) if blk[0]["lots"] == 2 else "-")
    OUT.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
