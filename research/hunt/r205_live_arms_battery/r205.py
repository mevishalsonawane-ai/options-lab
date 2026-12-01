"""R205: the live arms (R51 Donchian 20, R72 Breadth Donchian, Liquidity 15+5, as the app runs them today) through the
standard test kit (research/validation/robust.py), on R202's trades: R186's engine, the app's exits, 1 lot, 20 Nov 2024 -
13 Nov 2026. It also runs the Rs 50,000 / 3-lot compounding account (r202account) through Monte Carlo.

    python3 research/hunt/r205_live_arms_battery/r205.py        # -> results/r205.json

Signal source: the index. Only options are bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "validation"))
sys.path.insert(0, str(HERE.parent / "r202_calendar"))
import robust as R  # noqa: E402

SRC = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
HALVES = {"20 Nov 2024 - Dec 2025": ("2024-11-20", "2025-12-31"), "Jan - 13 Nov 2026": ("2026-01-01", "2026-11-13")}


def run() -> dict:
    tr = json.loads(SRC.read_text())
    tr["ALL"] = [t for a in ("R51", "R72", "LIQ") for t in tr[a]]
    out = {}
    for arm, rows in tr.items():
        net, days = [t["net"] for t in rows], [t["day"] for t in rows]
        d = R.day_pnl(net, days)
        o = {"all": R.stats(net, days)}
        for h, (a, b) in HALVES.items():
            sub = [t for t in rows if a <= t["day"] <= b]
            o[h] = R.stats([t["net"] for t in sub], [t["day"] for t in sub])
        by_year = defaultdict(list)
        for t in rows:
            by_year[t["day"][:4]].append(t)
        o["by_year"] = {y: R.stats([t["net"] for t in v], [t["day"] for t in v]) for y, v in sorted(by_year.items())}
        o["monte_carlo"] = R.mc_days(d, n=10_000)
        o["sign_flip_p"] = round(R.sign_flip_p(d, n=20_000), 5)
        out[arm] = o
    # the Rs 50,000 / 3-lot compounding account (r202account), Monte Carlo on its day P&L
    import r202account as A
    sim = A.simulate(tr if "ALL" not in tr else {k: tr[k] for k in ("R51", "R72", "LIQ")})
    d50 = R.day_pnl([t["net_k"] for t in sim["trades"]], [t["day"] for t in sim["trades"]])
    out["ACCOUNT_50K_3LOTS"] = dict(final=round(sim["final"]), monte_carlo=R.mc_days(d50, n=10_000, start_capital=50_000,
                                    floor=15_000), sign_flip_p=round(R.sign_flip_p(d50, n=20_000), 5),
                                    note="day resampling of the compounded account's day P&L; floor Rs 15,000 = about one "
                                         "lot of a typical entry, below which the account mostly stops trading")
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r205.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    o = run()
    for k, v in o.items():
        print(k, json.dumps({x: v[x] for x in v if x in ("all", "monte_carlo", "sign_flip_p", "final")}))
        for h in HALVES:
            if h in v:
                print("   ", h, v[h])
