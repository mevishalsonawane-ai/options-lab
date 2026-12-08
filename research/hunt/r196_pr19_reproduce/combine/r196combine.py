"""R196 combine: PR 19's two arms under its final sizing (HybridBudgetSizing "B2-50k Asym", commit 6abd822d): one trade a
day per arm, entries until 13:30, R72 Rs 40k budget up to 2 lots, Liquidity Rs 50k up to 5 lots, a lot costing more than
its budget skipped. Reads the agents' trade lists (~/.cache/iraalgo/r196, outside git); writes aggregates only.

    python3 -I research/hunt/r196_pr19_reproduce/combine/r196combine.py

Net at more than 1 lot = the 1-lot net times the lots (charges scale with quantity except the flat Rs 20 brokerage,
which this overstates - slightly conservative). Each arm keeps its own one-position rule; the two arms are not barred
from overlapping (PR 19's sizing caps each arm's trades a day, not the account). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SRC = Path(os.environ.get("R196_TRADES", "~/.cache/iraalgo/r196")).expanduser()
PERIODS = {"Jul 2024 - Dec 2025": (date(2024, 7, 1), date(2025, 12, 31)),
           "Jan - Oct 2026": (date(2026, 1, 1), date(2026, 10, 31)),
           "1 - 13 Nov 2026": (date(2026, 11, 1), date(2026, 11, 13))}
BUDGET = {"R72": (40_000.0, 2), "LIQ": (50_000.0, 5)}
LAST = "13:30"
COMBOS = {"PR19 (R72 wick X1 + Liq UP-3)": ("r72_trades_B2x", "liq_trades_A"),
          "PR19 + FK (R72 F1 + Liq FK)": ("r72_trades_F1", "liq_trades_FK")}


def lots_for(entry: float, qty: float, budget: float, max_lots: int) -> int:
    """floor(budget / one lot's cost) in [1, max_lots]; 0 when one lot costs more than the budget or inputs are bad."""
    if not (np.isfinite(entry) and np.isfinite(qty)) or entry <= 0 or qty <= 0:
        return 0
    one = entry * qty
    if one > budget:
        return 0
    return int(min(max_lots, max(1, math.floor(budget / one))))


def day_cap(df: pd.DataFrame, time_col: str, last: str = LAST, per_day: int = 1) -> pd.DataFrame:
    """The first `per_day` trades of each day by entry time, at or before `last` (HH:MM)."""
    d = df[df[time_col].astype(str).str.slice(0, 5) <= last]
    return d.sort_values(["day", time_col]).groupby("day", sort=False).head(per_day)


def stats(net: pd.Series, days: pd.Series) -> dict:
    if len(net) == 0:
        return dict(trades=0, win=None, net=0, pf=None, max_dd=0, worst_day=None, worst_month=None)
    by_day = net.groupby(days).sum().sort_index()
    eq = np.r_[0.0, by_day.cumsum().to_numpy()]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    mon = net.groupby(days.astype(str).str.slice(0, 7)).sum()
    gains, losses = net[net > 0].sum(), -net[net < 0].sum()
    return dict(trades=int(len(net)), win=round(float((net > 0).mean()), 4), net=round(float(net.sum())),
                pf=round(float(gains / losses), 2) if losses > 0 else None, max_dd=round(dd),
                worst_day=round(float(by_day.min())), worst_month=[mon.idxmin(), round(float(mon.min()))])


def load(name: str, arm: str) -> pd.DataFrame:
    d = pd.read_parquet(SRC / f"{name}.parquet")
    d["day"] = pd.to_datetime(d["day"]).dt.date
    tc = "time" if "time" in d.columns else "entry_time"
    d = day_cap(d, tc)
    b, m = BUDGET[arm]
    d["arm"] = arm
    d["sized_lots"] = [lots_for(e, q, b, m) for e, q in zip(d["entry"], d["qty"])]
    return d[["day", "arm", "net", "sized_lots"]]


def run() -> dict:
    out = {}
    for label, (r72, liq) in COMBOS.items():
        t = pd.concat([load(r72, "R72"), load(liq, "LIQ")], ignore_index=True)
        out[label] = {}
        for p, (a, b) in PERIODS.items():
            s = t[(t.day >= a) & (t.day <= b)]
            sized = s[s.sized_lots > 0]
            out[label][p] = {"1 lot": stats(s.net, s.day), "PR sizing": stats(sized.net * sized.sized_lots, sized.day),
                             "by arm (1 lot)": {arm: stats(g.net, g.day) for arm, g in s.groupby("arm")}}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r196_combine.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    for k, v in run().items():
        print(k)
        for p, s in v.items():
            print(" ", p, "| 1 lot:", s["1 lot"], "| sized:", s["PR sizing"])
