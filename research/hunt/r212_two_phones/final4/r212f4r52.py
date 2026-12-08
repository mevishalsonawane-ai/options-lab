"""R212 final4 (Boss, 1 Dec 2026: "also R52"): R52 Open outside value's trades as the app runs it with its step-lock switch on.

The rule (CLAUDE.md's R52 exception, PR #21, android/engine/.../orb/R52StepLock.kt): 1 lot, R52's own 1-ITM strike, a -30%
stop on the fill; once the best price is worth +Rs 1,000 a lot gross the stop locks +Rs 500, then Rs 500 more for each
further Rs 500; no target; out 90 minutes after the fill. Its trade nets are R207's follow-up row "Step lock Tnone M90"
(research/hunt/r207_r52_winrate65/one_lot_50k.py: r207sim.geo(money=1, stop_f=0.30, rs_arm=1000, rs_step=500, tgt_rs=0,
tmax=90), R207's engine with Amendment C fills, 2x = tk 2.0, dated charges incl. brokerage on each order). This script prices
the same rows through the same call, also reads each trade's fill and exit minute (rows from 09:15, R212's minute numbers),
and checks the window's total against R207's reported number for that row (results/one_lot_50k.json "blocks": 859 trades,
+Rs 2,36,984, blocks T1 + T2 + T3 = 1 Apr 2025 - 13 Nov 2026).

    OMP_NUM_THREADS=1 python3 research/hunt/r212_two_phones/final4/r212f4r52.py   # -> ~/.cache/iraalgo/r212/final4/r52_steplock.npz

The app measures the lock from its own fill (incl. entry slippage), so it arms slightly later there (CLAUDE.md); the
research prices are R207's. Signal source: the index (R52's value area and 09:20 open); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R207 = HERE.parents[1] / "r207_r52_winrate65"
OUT = Path("~/.cache/iraalgo/r212/final4/r52_steplock.npz").expanduser()
ROW = "Step lock Tnone M90"
EXPECT = dict(trades=859, net=236984)          # R207 one_lot_50k.json, row ROW, "blocks"
GEO = dict(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=90)
TK, E_MIN, SQ = 2.0, 5, 355                     # 2x; entry from 09:20 (row 5); R207's square-off row


def reported() -> dict:
    """R207's own reported numbers for the row (written by one_lot_50k.py)."""
    d = json.loads((R207 / "results" / "one_lot_50k.json").read_text())[ROW]
    return dict(trades=int(d["blocks"]["trades"]), net=int(d["blocks"]["net"]), win=d["blocks"]["win"],
                blocks={b: d[b] for b in ("T1", "T2", "T3")})


def main():
    for p in (str(R207), str(R207.parents[1] / "validation")):
        sys.path.insert(0, p)
    import r207data as D
    import r207sim as S
    import r206sim as S6
    df, P = D.load(with_paths=True)
    P1 = np.ascontiguousarray(P[1], dtype=np.float64)
    g = S.geo(**GEO)
    r = S.price(P1, df.qty.values, df.day.values, df.bse.values, g, TK)       # exactly one_lot_50k.py's call
    # The same engine call again for the fill / exit rows (price() keeps only prices): price()'s own inputs, 1 lot.
    qty = df.qty.values.astype(float)
    ent = S._entries(P1, E_MIN, SQ, qty, TK, 1.0)
    ok = np.isfinite(ent[:, 1])
    be = np.where(ok, S6.breakeven(np.where(ok, ent[:, 1], 1.0), qty, S6.dn_of(df.day.values), df.bse.values), 0.0)
    steps = S.LADDERS[g["steps"]]
    n = len(df)
    o = S._sim_all(P1, E_MIN, SQ, g["stop_f"], np.full(n, -1.0), -1.0, np.full(n, -1.0), steps, be, g["rs_arm"], g["rs_step"],
                   g["tr_arm"], g["tr_gap"], int(g["tmax"]), int(g["np_m"]), g["np_g"], qty, TK, g["be_rs"], 1.0, 1.0)
    assert np.allclose(o[:, 1], r["real_e"], equal_nan=True) and np.allclose(o[:, 2], r["real_x"], equal_nan=True)
    net = r["net"]
    k = (df.block.values != "") & np.isfinite(net)
    idx = np.flatnonzero(k)
    got = dict(trades=int(len(idx)), net=int(round(float(net[idx].sum()))))
    rep = reported()
    assert got == dict(trades=rep["trades"], net=rep["net"]), (got, rep)
    ef, xr = o[idx, 3].astype(int), o[idx, 4].astype(int)
    assert (ef >= E_MIN).all() and (xr > ef).all() and (xr - ef <= 90).all()
    days = np.array([str(d) for d in df.day.values[idx]])
    np.savez_compressed(OUT, day=days, und=df.und.values[idx].astype(str), qty=qty[idx], er=ef, xr=xr,
                        real_e=r["real_e"][idx], real_x=r["real_x"][idx], why=r["why"][idx], net=net[idx],
                        block=df.block.values[idx].astype(str))
    info = dict(row=ROW, geo=GEO, **got, win=round(float((net[idx] > 0).mean()), 4), first=min(days.tolist()), last=max(days.tolist()),
                reported=rep, match=True,
                by_block={b: dict(trades=int((df.block.values[idx] == b).sum()),
                                  net=round(float(net[idx][df.block.values[idx] == b].sum()))) for b in ("T1", "T2", "T3")},
                minutes_held=dict(p50=float(np.median(xr - ef)), max=int((xr - ef).max())),
                premium_cost=dict(p50=round(float(np.median(r["real_e"][idx] * qty[idx]))),
                                  max=round(float((r["real_e"][idx] * qty[idx]).max()))))
    (OUT.parent / "r52_steplock.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
