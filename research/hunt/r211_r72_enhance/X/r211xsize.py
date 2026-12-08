"""R211 X (1 Dec 2026, for the app's R72 combo): what the app's sizing can and cannot reproduce.

The app sizes with ONE fit, L's T3 model (trained on raw R72 rows dated before 23 Jun 2026; r211xfit.py), and its out-of-fold cut
0.41279848049750145 - where the research used a fresh model per block (T1, T2, T3). The phone also cannot compute 14 of the model's
51 inputs at the break (the option-chain ones: ATM IV and its 09:20 change, the straddle, the two realised-vs-implied ratios, the
OI changes and PCR of the 3 strikes a side, the ATM option's 5-minute volume, and R200's IV percentile, VIX percentile and premium
proxy): they are left missing, and the model fills a missing input with its training median, exactly as r197nn.Scaler does for a
missing cell in the research. This measures, on the app's 2,315 R72 trades (W's order), how often each sizing agrees with the
research's per-block sizing, and the combination's whole-lot nets at 2x with each (W's gate and engine nets, unchanged).

    OMP_NUM_THREADS=1 python3 -I research/hunt/r211_r72_enhance/X/r211xsize.py   # -> X/size_results.json

T1 and T2 are INSIDE the T3 fit's training window (in-sample for that fit); only T3 is out of sample for it. Signal source: the
index (R72's breadth Donchian break); the model only sizes. Research only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r211xfit as XF  # noqa: E402

WCACHE = Path("~/.cache/iraalgo/r211/X").expanduser().parent / "W"
APP_MISSING = ("f_atm_iv", "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
               "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "nf_iv_pct20", "nf_vix_pct20", "nf_prem_proxy")
BN = ("T1", "T2", "T3")


def stats(net, lots, days) -> dict:
    t = lots > 0
    x = net[t]
    d = pd.Series(x, index=pd.Index(days[t])).groupby(level=0).sum().sort_index()
    eq = d.cumsum()
    return dict(trades=int(t.sum()), win=round(float((x > 0).mean()), 4), net=round(float(x.sum())),
                max_dd=round(float((eq.cummax().clip(lower=0) - eq).max())), lots_2=int((lots == 2).sum()),
                lots_1=int((lots == 1).sum()))


def main():
    raw, X, names, tr, st, idx, sc, lr = XF.fit_t3()
    w = pd.read_parquet(WCACHE / "trades.parquet")
    assert len(w) == len(tr) and (w.und.values == tr.und.values).all() and (w.day.values == tr.day.astype(str).values).all()
    ri = tr.ri.to_numpy(int)
    ok = ri >= 0
    full = np.full(len(tr), np.nan)
    app = np.full(len(tr), np.nan)
    full[ok] = XF.score(sc, lr, X[ri[ok]])
    Xa = X[ri[ok]].copy()
    miss = [names.index(n) for n in APP_MISSING]
    Xa[:, miss] = np.nan
    app[ok] = XF.score(sc, lr, Xa)
    cut = XF.CUT_T3
    lots_of = lambda s: np.where(np.isnan(s) | (s >= cut), 2.0, 1.0)  # noqa: E731
    blk = w.blk.to_numpy()
    inb = blk != "pre"
    gate = w.gate.to_numpy(float)
    research = w["size"].to_numpy(float)
    sizes = {"research (per-block fits)": research, "T3 fit, all 51 inputs": lots_of(full) * inb,
             "T3 fit, the app's 37 inputs (14 median-filled)": lots_of(app) * inb}
    days = w.day.to_numpy()
    n1, n2 = w.cmb_s2_1.to_numpy(float), w.cmb_s2_2.to_numpy(float)
    res = dict(study="R211 X: the app's sizing (one T3 fit; 14 option-chain inputs median-filled)", written="1 Dec 2026",
               cut=cut, app_missing=list(APP_MISSING), rows={}, agreement={})
    for name, s in sizes.items():
        lots = gate * s * inb
        net = np.where(lots == 2, n2, np.where(lots == 1, n1, 0.0))
        r = {b: stats(net[blk == b], lots[blk == b], days[blk == b]) for b in BN}
        r["pooled"] = stats(net[inb], lots[inb], days[inb])
        res["rows"][name] = r
        print(name, r["pooled"], {b: r[b]["net"] for b in BN}, flush=True)
    taken = inb & (gate > 0)
    ref = sizes["research (per-block fits)"]
    for name, s in sizes.items():
        res["agreement"][name] = {b: round(float((s[taken & (blk == b)] == ref[taken & (blk == b)]).mean()), 4) for b in BN}
    both = taken & ok
    res["agreement"]["app vs all-51 (scored trades)"] = {b: round(float((lots_of(app)[both & (blk == b)] == lots_of(full)[both & (blk == b)]).mean()), 4) for b in BN}
    res["score_diff_app_vs_full"] = dict(mean_abs=float(np.nanmean(np.abs(app - full))), max_abs=float(np.nanmax(np.abs(app - full))))
    res["unscored_taken"] = int((taken & ~ok).sum())
    print(json.dumps(res["agreement"]), res["score_diff_app_vs_full"], flush=True)
    (HERE / "size_results.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
