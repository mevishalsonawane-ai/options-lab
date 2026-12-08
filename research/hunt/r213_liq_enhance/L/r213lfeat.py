"""R213 family L, step 0 (PREREG_L.md item 3): R199's Liquidity dataset (every raw signal of the 10 books, Aug 2021 -
13 Nov 2026) with R200's causal new features (r200feat: row, lake and cross features) built once on every row by R200's
own holdout path (r200holdout.holdout_frame, imported unchanged). Data preparation only: no label, model or number of a
variant is read here.

    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/L/r213lfeat.py   # -> ~/.cache/iraalgo/r213/L/liq_full.parquet

Parity: on every pre-2026 row the new features must equal R200's cached search features (liq_newfeat.parquet).
Signal source: the index (Liquidity 15+5's sweep / reclaim on the index bars); only the option is bought. 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
R200LIQ = HERE.parents[1] / "r200_overnight" / "liq"
OUT = Path("~/.cache/iraalgo/r213/L").expanduser()


def main():
    sys.path.insert(0, str(R200LIQ))
    import r200feat as FT
    import r200holdout as H
    full = H.holdout_frame()
    OUT.mkdir(parents=True, exist_ok=True)
    full.to_parquet(OUT / "liq_full.parquet", index=False)
    old = pd.read_parquet(Path("~/.cache/iraalgo/r200/liq/liq_newfeat.parquet").expanduser())
    par = {"rows": int(len(full)), "r200_rows": int(len(old)), "cols": list(old.columns)[:8]}
    pre = full[full["day"] < pd.Timestamp("2026-01-01")].reset_index(drop=True)   # R200's cache: load_liq()'s order
    par["pre2026_rows"] = int(len(pre))
    if len(pre) == len(old):
        for c in FT.NEW_ALL:
            par[c] = int(np.isclose(pre[c].astype(float), old[c].astype(float), equal_nan=True).sum())
    (OUT / "liq_full_parity.json").write_text(json.dumps(par, indent=1))
    print(json.dumps(par, indent=1), flush=True)


if __name__ == "__main__":
    main()
