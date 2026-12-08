"""R199 Liquidity: the app's exit reference label on R198's app engine (R186's, from 20 Nov 2024), PREREG "Labels" 3.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r199_ml_signals/data/liqapp.py      # after liqdata.py seg a b c; then liqdata.py combine

Each dataset row from 20 Nov 2024 is priced as R198 r198_app_exits Part 2 priced R196's trade lists: fixed entry (index,
day, entry row, side, the row's ATM strike), the APP exit set (the app's Liquidity exits today: its own stop and exits,
breakeven at +10% / +Rs 1,000 (LBE), 15:10 square-off), its index exits taken from the R186 candidate with the same
(index, day, entry row, side, book minutes) - a row with none gets no index exits (flagged `app_fx_matched` = False). 1x =
R186's SLIP1, 2x = SLIP2, dated Zerodha charges. Own process: R186's engine module names clash with R29's. Reference only,
never fitted on. Writes ~/.cache/iraalgo/r199/liq/app186.parquet. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
sys.path.insert(0, str(HUNT / "r198_app_exits"))
CACHE = Path("~/.cache/iraalgo/r199").expanduser()
LO = date(2024, 11, 20)


def main():
    import r198study as RS
    df = pd.read_parquet(CACHE / "liq" / "seg_c.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    df = df[df.day >= LO]
    eng = RS.Engine()
    _, uLA = eng.units("LIQ")
    fxl = {}
    for key, cands, _, _ in uLA:
        for c in cands:
            fxl[(key[0], key[1], int(c["er"]), c["side"], int(c["book"]))] = c.get("fx", -1)
    rows = []
    for r in df.itertuples():
        side = "C" if r.side > 0 else "P"
        k = (r.und, r.day, int(r.entry_row), side, int(r.minutes))
        fx = fxl.get(k)
        c = dict(er=int(r.entry_row), side=side, strike=float(r.strike), fx=-1 if fx is None else fx)
        D = eng.days(r.und).get(r.day)
        a = b = None
        if D is not None:
            a = eng.price("LIQ", r.und, D, [c], "APP")[0]
            b = eng.price("LIQ", r.und, D, [c], "APP", RS.SLIP2)[0]
        rows.append(dict(und=r.und, day=r.day, book=r.book, t=int(r.t), side=int(r.side),
                         app_net_1x=a["net"] if a else np.nan, app_net_2x=b["net"] if b else np.nan,
                         app_reason=a["why"] if a else None, app_fx_matched=fx is not None))
    out = pd.DataFrame(rows)
    out.to_parquet(CACHE / "liq" / "app186.parquet", index=False)
    print("rows", len(out), "priced", int(np.isfinite(out.app_net_1x).sum()), "fx matched", int(out.app_fx_matched.sum()))


if __name__ == "__main__":
    main()
