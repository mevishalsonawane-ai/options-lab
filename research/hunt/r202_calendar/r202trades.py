"""R202: day-by-day calendar of R51 Donchian 20, R72 Breadth Donchian and Liquidity 15+5 as the app runs them today
(R186's engine, the app's exits: R51 / R72 with the R151 picker, breakeven at +10% and the Rs 500 step lock; Liquidity with
breakeven at +10% or +Rs 1,000), 1 lot, 20 Nov 2024 - 13 Nov 2026 (R195's window). Reads R195's cached trades for R72 and
Liquidity and walks R51 the same way R195 walked R72. Writes per-trade rows to ~/.cache/iraalgo/r202/trades.json (outside git).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r202_calendar/r202trades.py

Signal source: the index. Only options are bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r186_fixed_profit"))
sys.path.insert(0, str(HERE.parent / "r195_pr19_forward"))
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
OUT = Path("~/.cache/iraalgo/r202/trades.json").expanduser()


def main():
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    us0 = S6.units("R51", LO, HI)
    usA, _ = R7.apply_rule("R51", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R51", us0)
    r51 = [t for t in S6.walk("R51", usA, Z.priced("R51", usA, 1, lock="L500")) if P.kept(t, sc, thr)]
    cache = Path(Z.os.environ["IRAALGO_CACHE"]) / "r195_trades.json"
    old = json.loads(cache.read_text())
    out = {"R51": [dict(und=t["und"], day=str(t["day"]), net=float(t["net"])) for t in r51],
           "R72": [dict(und=t["und"], day=t["day"], net=t["net"]) for t in old["R72:APP"]],
           "LIQ": [dict(und=t["und"], day=t["day"], net=t["net"]) for t in old["LIQ:APP"]]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out))
    print({k: (len(v), round(sum(t["net"] for t in v))) for k, v in out.items()})


if __name__ == "__main__":
    main()
