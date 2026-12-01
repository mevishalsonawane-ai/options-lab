"""R211 family L, step 1 (PREREG_L.md, item 1): the app's own R72 trades (R202's trades.json, 1 lot, R186's engine)
repriced at 2x on the same engine: R198's Engine.price (APP exit, V5 lock L500) with SLIP2, exactly as R198's `walked`
makes `net2`. Runs in its own process (R186's modules share names with R29's).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r211_r72_enhance/L/r211lbase.py     # -> ~/.cache/iraalgo/r211/L/base2x.parquet

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
OUT = Path("~/.cache/iraalgo/r211/L").expanduser()


def main():
    sys.path.insert(0, str(HUNT / "r198_app_exits"))
    import r198study as A
    assert A.V5_LOCK["R72"] == "L500"                  # the app's V5 for R72 (step lock)
    eng = A.Engine()
    tr = json.loads(TRADES.read_text())["R72"]
    cache, rows = {}, []
    for i, t in enumerate(tr):
        d = date.fromisoformat(t["day"])
        if t["und"] not in cache:
            cache[t["und"]] = eng.days(t["und"])
        D = cache[t["und"]].get(d)
        x = dict(i=i, und=t["und"], day=d, er=int(t["er"]), side=t["side"], strike=float(t["strike"]), net1=float(t["net"]))
        if D is None:
            x.update(why="no_store_day")
            rows.append(x)
            continue
        c = dict(er=int(t["er"]), side=t["side"], strike=float(t["strike"]), fx=-1)
        p1 = eng.price("R72", t["und"], D, [c], "APP", A.SLIP1)[0]
        p2 = eng.price("R72", t["und"], D, [c], "APP", A.SLIP2)[0]
        x["e1x"] = float(p1["net"]) if p1 is not None else float("nan")
        x["e2x"] = float(p2["net"]) if p2 is not None else float("nan")
        x["why"] = "ok" if p2 is not None else "no_fill"
        rows.append(x)
    OUT.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_parquet(OUT / "base2x.parquet", index=False)
    ok = df.e1x.notna()
    par = dict(trades=len(df), repriced=int(df.e2x.notna().sum()),
               parity_1x_within_1rs=int(((df.e1x - df.net1).abs() < 1.0)[ok].sum()),
               parity_1x_max_abs=float((df.e1x - df.net1).abs()[ok].max()))
    (OUT / "base2x_parity.json").write_text(json.dumps(par, indent=1))
    print(par, flush=True)


if __name__ == "__main__":
    main()
