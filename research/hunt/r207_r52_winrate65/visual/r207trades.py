"""R207 visual, step 1: per-trade 2x nets of three R52 versions over Boss's window (20 Nov 2024 - 13 Nov 2026), priced by
R207's own engine (r207search.Book / system_take), so they equal the registry. Writes ~/.cache/iraalgo/r207/visual.json
(outside git). Plain-English notes, 1 Dec 2026.

- BASE: R52 today (the app's exit, 1-ITM, 1 lot)  = registry A5_BASE_1ITM
- LOCK: the best sturdy 1-lot version (step lock)  = A3_1ITM_L1000_500_T1500_S30_M30
- TWO : the top 2-lot finalist                       = D_A4_1ITM_T750_TR10_10_Snone_M60_BROPP0+logit_65

Fixed shapes (BASE, LOCK) are priced on every row of the window, including 20 Nov 2024 - Mar 2025 (T1's training span).
TWO has a learned part, so it trades only in the test blocks (Apr 2025 on), as the search scored it.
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

IDS = {"BASE": "A5_BASE_1ITM", "LOCK": "A3_1ITM_L1000_500_T1500_S30_M30",
       "TWO": "D_A4_1ITM_T750_TR10_10_Snone_M60_BROPP0+logit_65"}
OUT = Path("~/.cache/iraalgo/r207/visual.json").expanduser()


def main():
    df, P = D.load(with_paths=True)
    bk = S.Book(df, P)
    R = pd.read_csv(HERE.parent / "registry.csv")
    out = {}
    for k, vid in IDS.items():
        g, n2, take = S.system_take(df, bk, R, vid)
        if k != "TWO":   # fixed shapes: every priced row of the window, not only the blocks
            rec = json.loads(R.loc[R.id == vid, "recipe"].iloc[0])
            take = np.isfinite(n2)
            for r in rec.get("rules") or []:
                take &= S.rule_mask(df, r)
        lots = S.lots_of(g)
        out[k] = [dict(day=str(d), und=u, net=float(x), lots=lots, block=b)
                  for d, u, x, b, t in zip(df.day, df.und, n2, df.block, take) if t]
        blk = [t for t in out[k] if t["block"]]
        print(k, vid, len(out[k]), round(sum(t["net"] for t in out[k])), "| blocks", len(blk),
              round(sum(t["net"] for t in blk)), "win", round(np.mean([t["net"] > 0 for t in blk]), 4))
    OUT.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
