"""R204 Test 3 (PREREG.md, Amendment A): the trades each configuration took under X1, as fixed entries, priced under the
app's exits on R198's app engine (R186's engine, R198 r198_app_exits Part 2's method). No re-walk.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r204_unified_gates/r204app.py      # after r204study.py run; -> <OUT>/app_priced.parquet

Own process: R186's module names clash with R29's. Each unique entry (arm, index, day, entry row, side, our ATM strike, book
minutes) is priced once under APP (R72: its own exits + breakeven at +10% + L500; Liquidity: its own exits + LBE, index exits
from the R186 candidate with the same index, day, entry row, side and book minutes, else none) and under X1 on the same
engine (parity), at SLIP1 (1x) and SLIP2 (2x), dated charges, nets at 1, 2 and 3 lots. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r204cfg as K  # noqa: E402

sys.path.insert(0, str(K.HUNT / "r198_app_exits"))
LO = date(2024, 11, 20)


def main():
    import r198study as A
    tr = pd.read_parquet(K.OUT / "trades_insample.parquet")
    tr["day"] = pd.to_datetime(tr.day).dt.date
    tr = tr[tr.day >= LO]
    keys = tr[["arm", "und", "day", "e", "side", "strike", "minutes"]].drop_duplicates().reset_index(drop=True)
    eng = A.Engine()
    _, uLA = eng.units("LIQ")
    fxl = {}
    for key, cands, _, _ in uLA:
        for c in cands:
            fxl[(key[0], key[1], int(c["er"]), c["side"], int(c["book"]))] = c.get("fx", -1)
    rows = []
    for r in keys.itertuples(index=False):
        side = "C" if r.side > 0 else "P"
        fx = fxl.get((r.und, r.day, int(r.e), side, int(r.minutes))) if r.arm == "LIQ" else None
        c = dict(er=int(r.e), side=side, strike=float(r.strike), fx=-1 if fx is None else fx)
        D = eng.days(r.und).get(r.day)
        row = dict(arm=r.arm, und=r.und, day=r.day, e=int(r.e), side=int(r.side), strike=float(r.strike),
                   minutes=int(r.minutes), fx_matched=fx is not None, in_store=D is not None)
        for x in ("APP", "X1"):
            p1 = eng.price(r.arm, r.und, D, [c], x, A.SLIP1)[0] if D is not None else None
            p2 = eng.price(r.arm, r.und, D, [c], x, A.SLIP2)[0] if D is not None else None
            pre = x.lower()
            row[f"{pre}_ok"] = p1 is not None
            row[f"{pre}_why"] = p1["why"] if p1 else None
            for L in (1, 2, 3):
                for sfx, p in (("", p1), ("_2x", p2 if p2 is not None else p1)):
                    if p is None:
                        row[f"{pre}_net{L}{sfx}"] = np.nan
                        continue
                    ch = eng.Z86._charges_fn(r.und, p["qty"] * L, D.d)
                    row[f"{pre}_net{L}{sfx}"] = float((p["rX"] - p["rE"]) * p["qty"] * L - ch(p["rE"], p["rX"]))
        rows.append(row)
    out = pd.DataFrame(rows)
    out.to_parquet(K.OUT / "app_priced.parquet", index=False)
    print("entries", len(out), "app priced", int(out.app_ok.sum()), "liq fx matched",
          int(out[out.arm == "LIQ"].fx_matched.sum()), "of", int((out.arm == "LIQ").sum()), flush=True)


if __name__ == "__main__":
    main()
