"""R209 follow-up (1 Dec 2026): the live candidate versions of R51's highest win-rate row, measured before the app is built.

    python3 research/hunt/r209_r51_enhance/live_variants.py run     # -> results/live_variants.json
    (it calls `live_variants.py xr` in its own process for the exit rows at SLIP2, see below)

Boss wants R51's highest win-rate version live as an owner's exception. R209 C's row "C-FX5-nb:E3|lock 1000/500 tgt none
stop none time 45|1ITM" (lock + breadth15 >= 4 + LR ret30 skip, lock held 45 minutes) is that version. Here six exact
candidates are priced with R209 C's machinery (imported, nothing edited) on the app's own R51 trades (R202, 3,014 trades,
20 Nov 2024 - 13 Nov 2026), 1-ITM, 1 lot, at the primary 2x (R186's SLIP2) and at 1x:

- V1: the tested row exactly: R207's rupee step lock 1000 / 500 gross, no target, no stop, 45 minutes + breadth15 >= 4 +
  L's skip (LR, label ret30, raw training set) with R209's per-block q and cut. Only T1 - T3 (the skip has no model before).
- V2: V1 without the skip: lock 45 + breadth15 >= 4.
- V3: V2 with a -30% stop.     V4: V2 with a -15% stop (R51's own).     V5: V3 at 30 minutes.
- V6: lock 45 + -30% stop, no gate (an exit change only).
V2 - V6 use the fixed gate (breadth15 >= 4, a missing value is taken, as G's `keep`), so they cover the whole window.

Spans: pre-T1 (20 Nov 2024 - 31 Mar 2025), T1 (Apr - Dec 2025), T2 (Jan - Jun 2026), T3 (Jul - 13 Nov 2026), whole.
Each row: trades, win and net at 1x and 2x per span; at 2x max drawdown, worst day, worst trade, PF; the paired one-sided
sign-flip p against R51 today (the baseline, R186's engine at SLIP2) on the day P&L over every day with a baseline trade;
Monte Carlo of the day P&L (Rs 50,000 start, 1 lot, chance of touching Rs 25,000); and `overlaps` (taken trades that enter
while the same index's previous taken trade of the variant is still held: the app holds one R51 trade per index, the
entries are not re-walked, R209 Amendment E).

In-sample: all six were picked after reading R209's whole window; they are 6 more rows on this window (no BH pass is
claimed for any). Signal source: the index (each index's own 5-minute Donchian-20 break); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "C"))
OUT = HERE / "results" / "live_variants.json"
XR_CACHE = Path("~/.cache/iraalgo/r209/C/live_variants_xr.npz").expanduser()

LOCK = "E3|lock 1000/500 tgt none stop {stop} time {t}|1ITM"
GATE = "F:b15_ge:4"
SKIP = ("raw", "r30", "lr", "skip")              # L_skip_lr_r30_raw (R209 C's FX_SKIP)
VARIANTS = {
    "V1": dict(exit=LOCK.format(stop="none", t=45), gate=True, skip=True,
               desc="lock 1000/500 gross, no target, no stop, 45 min + breadth15 >= 4 + LR ret30 skip (per-block q)"),
    "V2": dict(exit=LOCK.format(stop="none", t=45), gate=True, skip=False, desc="lock 45 min, no stop + breadth15 >= 4"),
    "V3": dict(exit=LOCK.format(stop="30%", t=45), gate=True, skip=False, desc="lock 45 min, -30% stop + breadth15 >= 4"),
    "V4": dict(exit=LOCK.format(stop="15%", t=45), gate=True, skip=False, desc="lock 45 min, -15% stop + breadth15 >= 4"),
    "V5": dict(exit=LOCK.format(stop="30%", t=30), gate=True, skip=False, desc="lock 30 min, -30% stop + breadth15 >= 4"),
    "V6": dict(exit=LOCK.format(stop="30%", t=45), gate=False, skip=False, desc="lock 45 min, -30% stop, no gate"),
}
SPANS = (("pre", date(2024, 11, 20), date(2025, 3, 31)), ("T1", date(2025, 4, 1), date(2025, 12, 31)),
         ("T2", date(2026, 1, 1), date(2026, 6, 30)), ("T3", date(2026, 7, 1), date(2026, 11, 13)),
         ("whole", date(2024, 11, 20), date(2026, 11, 13)))
START, FLOOR = 50_000.0, 25_000.0


# ------------------------------------------------------------------------------------------------ exit rows (own process)
def cmd_xr():
    """Each variant exit's exit row (xr) and net at SLIP2 through E's engine (R209 C's r209ceng setup: SLIP2 constants
    set before numba compiles). Used only for the overlap count; the nets are checked against R209 C's cache."""
    import r209ceng as CE
    D, S, _ = CE.setup("slip2")
    df, P = CE.load_rows(D)
    pr = S.Pricer(P, df.er.values, df.sq.values, df.qty.values, df.dn.values, df.bse.values)
    shape = {g[0]: g[5] for g in S.grid()}
    out = {}
    for vid in sorted({v["exit"] for v in VARIANTS.values()}):
        r = pr.price(shape[vid], 2.0)
        out[vid + "|xr"] = r["xr"]
        out[vid + "|net"] = r["net"]
    np.savez_compressed(XR_CACHE, **out)


# ------------------------------------------------------------------------------------------------ measuring
def span_mask(df, lo, hi):
    return np.array([lo <= d <= hi for d in df.day])


def overlaps(df, take, xr) -> int:
    """Taken trades entering while the variant still holds the same index's previous taken trade that day."""
    c, prev = 0, {}
    for i in np.lexsort((df.er.values, np.array([d.toordinal() for d in df.day]), df.und.values)):
        if not take[i]:
            continue
        k = (df.und.values[i], df.day.values[i])
        if k in prev and df.er.values[i] < prev[k]:
            c += 1
        else:
            prev[k] = xr[i]
    return c


def measure(df, lots, nets, base2, xr=None) -> dict:
    """lots: 1 / 0 per trade (only rows the variant can score are 1); nets: {'s2', '1x'} per-lot nets (NaN = no fill)."""
    from research.validation import robust as RB
    days = np.asarray(list(df.day))
    out = {}
    for name, lo, hi in SPANS:
        m = span_mask(df, lo, hi)
        r = {}
        for k in ("1x", "s2"):
            x = np.asarray(nets[k], float)
            t = m & (lots > 0) & np.isfinite(x)
            r[f"trades_{k}"] = int(t.sum())
            r[f"win_{k}"] = round(float((x[t] > 0).mean()), 4) if t.any() else None
            r[f"net_{k}"] = round(float(x[t].sum()))
        r["nofill"] = int((m & (lots > 0) & ~np.isfinite(np.asarray(nets["s2"], float))).sum())
        out[name] = r
    # the 2x risk numbers, the paired p and Monte Carlo, on two spans: the whole window and T1 - T3 (R209's scored span)
    for tag, lo, hi in (("whole", SPANS[-1][1], SPANS[-1][2]), ("T1T3", SPANS[1][1], SPANS[3][2])):
        m = span_mask(df, lo, hi)
        x = np.asarray(nets["s2"], float)
        t = m & (lots > 0) & np.isfinite(x)
        if not t.any():
            out[f"risk_{tag}"] = None
            continue
        st = RB.stats(x[t], days[t])
        vd = RB.day_pnl(np.where(t, x, 0.0)[m], days[m])                      # every baseline day, 0 where none taken
        bd = RB.day_pnl(base2[m], days[m])
        diff = (vd - bd).to_numpy(float)
        dp = RB.day_pnl(x[t], days[t])
        mc = RB.mc_days(dp.values, start_capital=START, floor=FLOOR)
        out[f"risk_{tag}"] = dict(
            trades=st["trades"], win=st["win"], net=st["net"], pf=st["pf"], max_dd=st["max_dd"], worst_day=st["worst_day"],
            worst_month=st["worst_month"], worst_trade=round(float(x[t].min())),
            p_vs_base=1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5),
            diff_days=int(len(diff)), mc_p_hit_25k=mc["p_hit_floor"], mc_dd_p95=mc["dd_p95"], mc_p_loss=mc["p_loss"],
            mc_days=int(len(dp)), overlaps=None if xr is None else overlaps(df, t, xr))
    return out


def cmd_run():
    import r209cfam as C
    df = C.frame()
    F = C.folds(df)
    E = C.ENets()
    gates, G = C.g_gates()
    import r209gsearch as GS
    g = G[GATE]
    gate = GS.keep(g, df, g["v"]).astype(float)                   # fixed threshold 4; a missing breadth15 is taken
    # L's skip at the primary: L's trade table with R209's primary 2x nets. The raw|r30 fits do not read the app's nets,
    # so L's own fits are used (as R209 C's LWorld(primary=True) does for them); the q is re-chosen on the primary nets.
    W = C.LWorld(df, primary=False)
    W.tr = W.tr.copy()
    W.tr["net2"] = df["net2"].to_numpy(float)
    W.primary = True
    _, lp = W.lots(*SKIP)
    skip = np.zeros(len(df))
    for b in C.BN:
        skip += W.skip_mask(SKIP, b, lp[b]["cut"])
    in_blocks = (df.block.values != "").astype(float)
    if not XR_CACHE.exists():
        subprocess.run([sys.executable, __file__, "xr"], check=True)
    z = np.load(XR_CACHE)
    base2 = df.net2.to_numpy(float)
    rows = {"BASE": dict(desc="R51 today: the app's exit (-15% / +30% / 30 min, V4 / V5 breakeven + Rs 500 step lock), "
                              "R202's trades, 1-ITM, 1 lot",
                         **measure(df, np.ones(len(df)), {"s2": base2, "1x": df.net1.to_numpy(float)}, base2,
                                   xr=df.xr.to_numpy(float)))}
    checks = {}
    for vid, v in VARIANTS.items():
        nets = E.nets(v["exit"])
        lots = np.ones(len(df))
        if v["gate"]:
            lots *= gate
        if v["skip"]:
            lots *= skip * in_blocks                               # the skip has a model only in T1 - T3
        a, b = z[v["exit"] + "|net"], nets["s2"]
        checks[vid] = dict(xr_run_nets_match_cache=bool(np.array_equal(np.isfinite(a), np.isfinite(b))
                                                        and np.nanmax(np.abs(a - b)) < 1e-6))
        rows[vid] = dict(desc=v["desc"], exit=v["exit"], gate=GATE if v["gate"] else None,
                         skip=("L_skip_lr_r30_raw", {b2: dict(q=lp[b2]["q"], cut=lp[b2]["cut"]) for b2 in C.BN})
                         if v["skip"] else None, **measure(df, lots, nets, base2, xr=z[v["exit"] + "|xr"]))
    # V1's skip has no model before T1: its "whole" is T1 - T3 only, and its whole-window paired p would count the
    # pre-T1 baseline losses as V1's gain, so it is not reported (risk_T1T3 is V1's).
    rows["V1"]["whole"]["note"] = "T1 - T3 only (no skip model before T1)"
    rows["V1"]["risk_whole"] = "n/a: see risk_T1T3"
    # parity: V1 must reproduce R209 C's registry row (T1 - T3 at the primary and 1x)
    reg = pd.read_csv(HERE / "C" / "registry.csv").set_index("id")
    rr = reg.loc["C-FX5-nb:" + VARIANTS["V1"]["exit"]]
    checks["V1_vs_registry"] = {b: dict(ours=(rows["V1"][b]["trades_s2"], rows["V1"][b]["win_s2"], rows["V1"][b]["net_s2"],
                                              rows["V1"][b]["net_1x"]),
                                        registry=(int(rr[f"{b}_trades_s2"]), float(rr[f"{b}_win_s2"]),
                                                  int(rr[f"{b}_net_s2"]), int(rr[f"{b}_net_1x"])))
                                for b in C.BN}
    checks["V1_matches"] = all(c["ours"] == c["registry"] for c in checks["V1_vs_registry"].values())
    checks["base_T1T3_max_dd_vs_registry"] = (rows["BASE"]["risk_T1T3"]["max_dd"], int(rr["base_max_dd"]))
    res = dict(study="R209 follow-up: R51 live candidates (1 Dec 2026)", written="1 Dec 2026",
               trades="R202's R51 trades (R186's engine, R151 picker, the app's walk, 1-ITM, 1 lot), 3,014, "
                      "20 Nov 2024 - 13 Nov 2026; every variant prices the same entries (no re-walk)",
               costs="s2 = R186's SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks; the primary 2x); 1x = SLIP1",
               engine="variants: R207's simulate through E's Pricer (targets only when traded through); baseline: R186's",
               spans={n: f"{a} - {b}" for n, a, b in SPANS},
               tally="6 more rows on the R209 window (in-sample picks after reading it; no BH pass claimed)",
               breadth15=("R200 r51data.breaks: F.breadth_count(flags[side], panel.rs, r, 3) = the number of the five "
                          "indices (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX; the breaking index included) whose "
                          "5-minute bar made a same-way Donchian-20 break (close beyond the previous 20 bars' high / low, "
                          "bars continuous across days) in any of the panel rows max(day start, r - 2) .. r"),
               checks=checks, rows=rows)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    ROOT = HERE.parents[2]
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    cmd = (sys.argv[1:] or [""])[0]
    if cmd == "xr":
        cmd_xr()
    elif cmd == "run":
        r = cmd_run()
        print(json.dumps(r["checks"], indent=1, default=str))
    else:
        sys.exit(__doc__)
