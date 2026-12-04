"""R218 comparison: Boss's four current strategies as built (R217's baselines: R51 V3, R72 combo, Liquidity K75, R52 step
lock), per calendar year at 2x and 1x, with the same measures as R218's finalists and the Rs 50,000 ruin chance.

    python3 research/hunt/r218_small_account/r218compare.py     # -> results/compare.json

Rows and prices are R217's (R214 S0 arrays and R207's engine; 2x = R186 SLIP2, 1x = SLIP1, dated charges, whole lots):
the main window 20 Nov 2024 - 13 Nov 2026 as built (all five indices, their own lots and gates), and the unseen years
2021 - 24 as R214 / R217's exit-only versions at 1 lot (R52 has none). Nothing is re-tuned. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R217 = HERE.parent / "r217_loss_3min_exit"
for p in (str(R217), str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r217study as S17  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CAP0, FLOOR = 50_000.0, 25_000.0
NAMES = {"R51V3": "R51 V3", "R72C": "R72 combo", "LIQK75": "Liquidity K75", "R52": "R52 step lock"}


def _d(x) -> date:
    return x if isinstance(x, date) else pd.Timestamp(x).date()


def trades_main(S) -> pd.DataFrame:
    B = S.book()
    t = B.lots > 0
    return pd.DataFrame(dict(day=[_d(x) for x in np.asarray(B.days)[t]], net2=np.asarray(B.net_s2, float)[t],
                             net1=np.nan_to_num(np.asarray(B.net_1x, float)[t])))


def trades_unseen(sid) -> pd.DataFrame:
    u, key = S17.UNSEEN[sid]
    U = S17.S14.Uni(u)
    d = S17.D14.load(u)
    pos0, _ = U.picks("S0", key)
    n2, n1 = U.get(key, "s2", 1, "net", pos0), U.get(key, "1x", 1, "net", pos0)
    t0 = np.isfinite(n2) & ~(d["dn"] == d["exp_dn"])
    return pd.DataFrame(dict(day=[_d(x) for x in np.asarray(U.days)[t0]], net2=n2[t0], net1=np.nan_to_num(n1[t0])))


def measure(tr: pd.DataFrame, cal_lo: date, cal_hi: date, cal: list) -> dict:
    yrs = np.array([d.year for d in tr.day])
    out = dict(years={})
    for y in range(2021, 2027):
        m = yrs == y
        if not m.any():
            continue
        s2, s1 = RB.stats(tr.net2.values[m], list(tr.day[m])), RB.stats(tr.net1.values[m], list(tr.day[m]))
        out["years"][str(y)] = dict(trades=s2["trades"], win=s2["win"], net=s2["net"], worst_trade=round(float(tr.net2[m].min())),
                                    worst_month=s2["worst_month"], max_dd=s2["max_dd"], net_1x=s1["net"], win_1x=s1["win"])
    s2, s1 = RB.stats(tr.net2.values, list(tr.day)), RB.stats(tr.net1.values, list(tr.day))
    out["all"] = dict(trades=s2["trades"], win=s2["win"], net=s2["net"], worst_trade=round(float(tr.net2.min())),
                      worst_month=s2["worst_month"], max_dd=s2["max_dd"], net_1x=s1["net"], win_1x=s1["win"],
                      max_dd_1x=s1["max_dd"])
    days = [d for d in cal if cal_lo <= d <= cal_hi]
    g2, g1 = tr.groupby("day").net2.sum(), tr.groupby("day").net1.sum()
    out["mc"] = RB.mc_days(np.array([float(g2.get(d, 0.0)) for d in days]), start_capital=CAP0, floor=FLOOR)
    out["mc_1x"] = RB.mc_days(np.array([float(g1.get(d, 0.0)) for d in days]), start_capital=CAP0, floor=FLOOR)
    out["span"] = [str(cal_lo), str(cal_hi)]
    return out


def main():
    C = Path("~/.cache/iraalgo").expanduser() / "r218"
    cal = sorted(set(date.fromordinal(int(x)) for w in ("main", "unseen")
                     for x, h in zip(np.load(C / f"{w}_NIFTY_days.npy"), np.load(C / f"{w}_NIFTY_hasopt.npy")) if h))
    out = dict(note=("as built on the main window (R217 baselines: every index, their own gates and lots), unseen 2021-24 as "
                     "R214 / R217's exit-only versions at 1 lot; R52 has no unseen rows"), rows={})
    strat = S17.strategies()
    for sid in S17.SIDS:
        tm = trades_main(strat[sid])
        parts = [tm]
        lo = date(2024, 11, 20)
        if sid in S17.UNSEEN:
            parts.insert(0, trades_unseen(sid))
            lo = date(2021, 8, 2)
        tr = pd.concat(parts, ignore_index=True)
        r = measure(tr, lo, date(2026, 11, 13), cal)
        r["main_only"] = measure(tm, date(2024, 11, 20), date(2026, 11, 13), cal)["all"]
        r["name"] = NAMES[sid]
        out["rows"][sid] = r
        print(sid, r["all"], r["mc"]["p_hit_floor"], {y: v["net"] for y, v in r["years"].items()}, flush=True)
    RES.mkdir(exist_ok=True)
    (RES / "compare.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
