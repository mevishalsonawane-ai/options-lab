"""R208 follow-up (Boss, 1 Dec 2026: "provide me the results ... for each stoploss, like 5,10,15,20,25,30"): the chosen
2-lot linked version (1-ITM, lot 1 +Rs 1,000, lot 2 locked +Rs 500 then step lock Rs 500, 90 min) with an initial stop S0
of none / 5 / 10 / 15 / 20 / 25 / 30% on both lots until lot 1's target fills. R208's engine (Amendment C fills), 2x cost,
20 Nov 2024 - 13 Nov 2026. These 6 extra variants count in the window's tally (R206-R208). Writes results/stoploss.json.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r208run as RR  # noqa: E402
import r208sim as S  # noqa: E402
sys.path.insert(0, str(HERE.parents[1] / "validation"))
import robust as RB  # noqa: E402

STOPS = (-1.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30)


def main():
    df, P = RR.D.load(with_paths=True)
    P = {m: np.ascontiguousarray(P[m], dtype=np.float64) for m in RR.G_MONEY}
    blk = df.block.values
    out = {}
    for s0 in STOPS:
        g = S.shape(1, 1000, s0, 500, "STEP500", 90)
        N = RR.nets(df, P, g)
        ok = np.isfinite(N["n2"])
        row = {}
        for name, m in (("T1", blk == "T1"), ("T2", blk == "T2"), ("T3", blk == "T3"), ("blocks", blk != ""), ("window", np.ones(len(df), bool))):
            k = m & ok
            x, l1, l2, d = N["n2"][k], N["l1"][k], N["l2"][k], df.day.values[k]
            st = RB.stats(x, d)
            row[name] = dict(trades=int(k.sum()), win_both=st["win"], win_lot1=round(float((l1 > 0).mean()), 4),
                             win_lot2=round(float((l2 > 0).mean()), 4), net=st["net"], max_dd=st["max_dd"],
                             worst_day=st["worst_day"], worst_trade=round(float(x.min())),
                             avg_win=round(float(x[x > 0].mean())), avg_loss=round(float(-x[x <= 0].mean())),
                             stopped_before_target=round(float((N["why1"][k] == RR.S6.R_STOP).mean()), 4))
        out["none" if s0 < 0 else f"{int(s0 * 100)}%"] = row
    (HERE / "results" / "stoploss.json").write_text(json.dumps(out, indent=1))
    print(f"{'stop':>5} | {'blocks: trades':>14} {'lot1':>6} {'lot2':>6} {'net':>9} {'maxDD':>8} {'worstday':>9} {'worsttrade':>10} {'stopped':>7} | T1 / T2 / T3 lot2 win, net | window net / DD")
    for k, r in out.items():
        b = r["blocks"]
        t = " ".join(f"{r[x]['win_lot2']*100:.0f}%/{r[x]['net']/1000:+.0f}k" for x in ("T1", "T2", "T3"))
        print(f"{k:>5} | {b['trades']:14} {b['win_lot1']*100:5.1f}% {b['win_lot2']*100:5.1f}% {b['net']:9,} {b['max_dd']:8,} {b['worst_day']:9,} {b['worst_trade']:10,} {b['stopped_before_target']*100:6.1f}% | {t} | {r['window']['net']:,} / {r['window']['max_dd']:,}")


if __name__ == "__main__":
    main()
