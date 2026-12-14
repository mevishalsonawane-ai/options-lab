"""R229 index-only context (PREREG.md): the NIFTY / SENSEX index minutes, expiry flags, lake extras (VIX, chain OI) and
the ATM option volume proxy, packed once outside git so signal code can be checked on real index data WITHOUT reading
any option price (no premium, no P&L: those exist only in r229study.py run).

    python3 research/hunt/r229_luxalgo/r229data.py build      # -> ~/.cache/iraalgo/r229/index_<UND>.npz

`index_ctx(und)` returns R220's Ctx on the whole span 2 Aug 2021 - 13 Nov 2026. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account"), str(HERE.parents[2])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402

OUT = Path("~/.cache/iraalgo/r229").expanduser()
UNDS = ("NIFTY", "SENSEX")


def build():
    import r220data as DA
    import r220study as ST
    OUT.mkdir(parents=True, exist_ok=True)
    for u in UNDS:
        m = DA.market(u)
        ex = {f"x_{k}": v for k, v in m.extras.items()}
        np.savez_compressed(OUT / f"index_{u}.npz", idx=m.idx, days=m.days, exp=m.exp, hasopt=m.hasopt,
                            atmvol=ST.atmvol(m), **ex)
        print(u, m.idx.shape, flush=True)


@lru_cache(maxsize=None)
def index_ctx(und: str) -> I.Ctx:
    z = np.load(OUT / f"index_{und}.npz")
    ex = {k[2:]: z[k] for k in z.files if k.startswith("x_")}
    return I.Ctx(z["idx"], z["days"], z["exp"], ex, und, z["atmvol"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        build()
    else:
        sys.exit(__doc__)
