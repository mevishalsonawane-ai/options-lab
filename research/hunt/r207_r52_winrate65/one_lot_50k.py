"""R207 follow-up (Boss, 1 Dec 2026: "make it only 1 lot, and capital as 50k"): the 1-lot form of the chosen R208 rule.
One lot cannot be split, so the rule becomes R207's step lock: -30% stop; once the best price is worth +Rs 1,000 a lot
gross, the stop locks +Rs 500, then rises Rs 500 for each further Rs 500; no target; time stop 90 minutes (the R208 rule's
time). Neighbours at 60 / 120 minutes and with targets Rs 3,000 are shown beside it. R207's engine (Amendment C), 2x,
20 Nov 2024 - 13 Nov 2026. These variants count in the window's tally. Then a Rs 50,000 account running R52 alone at 1
lot (a trade is skipped when its premium x qty exceeds the cash; profit stays in the account). Writes
results/one_lot_50k.json. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "validation"))
import r207data as D  # noqa: E402
import r207search as S7  # noqa: E402
import r207sim as S  # noqa: E402
import robust as RB  # noqa: E402

START = 50_000.0
V = {"R52 today": S.baseline(1)}
for t, tag in ((0.0, "Tnone"), (3000.0, "T3000")):
    for m in (60, 90, 120):
        V[f"Step lock {tag} M{m}"] = S.geo(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=t, tmax=m)


def account(df, net, cost):
    """R52 alone, 1 lot, one position at a time (R52 trades at 09:20 on several indices at once: each needs its premium in
    cash). Trades of a day enter together in index order; a trade whose premium does not fit the cash left is skipped."""
    cash, eq, peak, dd, low, skipped, taken = START, [], START, 0.0, START, 0, np.zeros(len(df), bool)
    for d in sorted(set(df.day)):
        idx = np.flatnonzero((df.day.values == d) & np.isfinite(net))
        free = cash
        for i in idx:
            if cost[i] <= free:
                free -= cost[i]
                taken[i] = True
            else:
                skipped += 1
        cash += float(np.nansum(net[idx][taken[idx]]))
        peak = max(peak, cash)
        dd = max(dd, peak - cash)
        low = min(low, cash)
        eq.append((str(d), round(cash)))
    return dict(final=round(cash), max_dd=round(dd), low=round(low), skipped=skipped, trades=int(taken.sum()),
                win=round(float((net[taken] > 0).mean()), 4)), taken


def main():
    df, P = D.load(with_paths=True)
    P1 = np.ascontiguousarray(P[1], dtype=np.float64)
    blk = df.block.values
    out = {}
    for name, g in V.items():
        r = S.price(P1, df.qty.values, df.day.values, df.bse.values, g, 2.0)
        n2 = r["net"]
        cost = np.where(np.isfinite(r["real_e"]), r["real_e"] * df.qty.values, np.inf)
        row = {}
        for b in ("T1", "T2", "T3"):
            k = (blk == b) & np.isfinite(n2)
            row[b] = dict(trades=int(k.sum()), win=round(float((n2[k] > 0).mean()), 4), net=round(float(n2[k].sum())))
        k = (blk != "") & np.isfinite(n2)
        st = RB.stats(n2[k], df.day.values[k])
        row["blocks"] = st
        acct, taken = account(df, n2, cost)
        row["account_50k_whole_window"] = acct
        d = RB.day_pnl(n2[taken], df.day.values[taken])
        mc = RB.mc_days(d, n=10_000, start_capital=START, floor=25_000)
        row["account_mc"] = mc
        row["max_premium_cost"] = round(float(np.nanmax(cost[np.isfinite(cost)])))
        out[name] = row
        a = acct
        print(f"{name:24} blocks: {row['T1']['win']*100:.1f}/{row['T2']['win']*100:.1f}/{row['T3']['win']*100:.1f}% "
              f"net {st['net']:>8,} DD {st['max_dd']:>7,} worst day {st['worst_day']:>7,} | 50k acct: end {a['final']:>9,} "
              f"low {a['low']:>7,} DD {a['max_dd']:>7,} trades {a['trades']} skipped {a['skipped']} win {a['win']*100:.1f}% "
              f"| MC p(<=25k) {mc['p_hit_floor']}")
    (HERE / "results" / "one_lot_50k.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
