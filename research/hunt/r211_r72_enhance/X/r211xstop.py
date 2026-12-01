"""R211 X (1 Dec 2026, for the app's R72 combo): the effect of a resting disaster stop on C-L1590-R33-SLR-nr.

The research priced the combination with NO stop (E3 lock 1500/1000, stop none, 90 min, 1-ITM). The app must rest a protective
stop at Zerodha (a dead phone must not leave a naked position), so its live copy rests the app's existing DISASTER stop for live
copies (LiveMirror.DISASTER_PCT: -80% of the fill), and its paper trade carries the same -80% so paper and live match. This
re-prices the combination's exit with stop_f = 0.80 (and, for reference only, 0.50 and 0.30: the app's SAFETY stop is -30%)
through the very same engine and paths as W (E's Pricer, R207's simulate with Amendment C, at the k-lot quantity, rupee levels
per lot), at the primary 2x (SLIP2, two half-spread ticks), and applies W's gate x size lots per block.

    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/X/r211xstop.py   # -> X/stop_results.json

Parity: stop none must reproduce W's cached combination nets (combo_lots_slip2.npz) exactly, and W's pooled row
(1,298 trades, 73.0%, Rs 13,58,343). R211's folders are read from R211_DIR (default: this folder's parent). Signal source: the
index (R72's breadth Donchian break); only the option is bought; the stop is on the option's premium. Research only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R211 = Path(os.environ.get("R211_DIR", str(HERE.parent))).resolve()
sys.path.insert(0, str(R211 / "C"))
sys.path.insert(0, str(R211 / "W"))
import r211ceng as CE  # noqa: E402

S = CE.setup("slip2")          # before numba compiles anything in this process

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import r211wprice as WP  # noqa: E402

WCACHE = Path("~/.cache/iraalgo/r211/W").expanduser()
STOPS = {"none": -1.0, "disaster -80%": 0.80, "-50%": 0.50, "-30% (the app's safety stop)": 0.30}
BN = ("T1", "T2", "T3")


def stats(net, lots, days) -> dict:
    t = lots > 0
    x = net[t]
    d = pd.Series(x, index=pd.Index(days[t])).groupby(level=0).sum().sort_index()
    eq = d.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    return dict(trades=int(t.sum()), win=round(float((x > 0).mean()), 4), net=round(float(x.sum())), max_dd=round(dd),
                worst_trade=round(float(x.min())), lots_2=int((lots == 2).sum()), lots_1=int((lots == 1).sum()))


def main():
    c, P = CE.load_cands()
    z = np.load(WCACHE / "combo_lots_slip2.npz")
    bi = z["base_idx"]
    df = pd.read_parquet(WCACHE / "trades.parquet")
    assert len(df) == len(bi)
    g0 = CE.shape_of(S, WP.L1590)
    days = df.day.to_numpy()
    blk = df.blk.to_numpy()
    lots = (df.gate.to_numpy(float) * df["size"].to_numpy(float)) * (blk != "pre")
    res = dict(study="R211 X: the combination with a resting disaster stop", written="1 Dec 2026", cost="2x (SLIP2, tk 2)",
               lots="W's: gate (f_ret5 >= the block's training q33) x L's 2/1 sizing, T1 - T3 only", rows={})
    nets = {}
    for name, sf in STOPS.items():
        g = dict(g0, stop_f=sf)
        nk = {}
        why = {}
        for k in (1, 2):
            pr = S.Pricer(P[bi], c["er"][bi], c["sq"][bi], c["qty"][bi] * k, c["dn"][bi], c["bse"][bi])
            r = pr.price(WP.scale_shape(g, k), 2.0)
            nk[k], why[k] = r["net"], r["why"]
        if name == "none":
            d1 = float(np.nanmax(np.abs(nk[1] - z["net_1"])))
            d2 = float(np.nanmax(np.abs(nk[2] - z["net_2"])))
            assert d1 < 1e-6 and d2 < 1e-6, (d1, d2)
            res["parity"] = dict(max_abs_k1=d1, max_abs_k2=d2)
        net = np.where(lots == 2, nk[2], np.where(lots == 1, nk[1], 0.0))
        nets[name] = net
        row = {b: stats(net[blk == b], lots[blk == b], days[blk == b]) for b in BN}
        m = blk != "pre"
        row["pooled"] = stats(net[m], lots[m], days[m])
        # trades whose exit the stop changed (taken trades only)
        if name != "none":
            ch = m & (lots > 0) & (np.abs(net - nets["none"]) > 1e-6)
            row["pooled"]["trades_changed"] = int(ch.sum())
            row["pooled"]["net_change"] = round(float((net - nets["none"])[m].sum()))
        res["rows"][name] = row
        p = row["pooled"]
        print(name, p, {b: (row[b]["net"], row[b]["win"]) for b in BN}, flush=True)
    p0 = res["rows"]["none"]["pooled"]
    assert p0["trades"] == 1298 and p0["net"] == 1358343, p0
    (HERE / "stop_results.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
