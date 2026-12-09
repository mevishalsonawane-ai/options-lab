"""R236 (PREREG_IND.md): three public indicators re-implemented and fed to the R235 selector.

    python3 -I research/ai_trader/r236ind.py build    # indicator inputs + 3 new proposers priced -> ~/.cache/iraalgo/ai/ind_*.parquet
    python3 -I research/ai_trader/r236ind.py run      # R235's learner / agent / tests with them -> results/meta_ind.json

The ideas are from github.com/razorbladekisses/Tradingview-Indicators (Institutional Supply & Demand Zones, Reversal Pivot
Points, Abnormal Volume Scanner; CC BY-NC 4.0, razorbladekisses / Alerio). The logic is written here from their inputs and
descriptions; no Pine code is copied. Every value at a 5-minute bar uses bars up to it only (prefix test in test_r230.py).
Signal source: the index (the volume inputs use the option chain's volume as a proxy: the index has none).
Paper research only. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402

DA, AG = ME.DA, ME.AG
SCALE = 1.8                 # Zone Difference Scale
PIV_L, PIV_R = 3, 2         # Left / Right Bars Limit
AV_N, AV_MULT = 3, 0.4      # Tracked Candles, Abnormal Volume Multiplier
ZONE_AGE = 750              # 10 sessions of 5-minute bars
NEW_STRATS = ("SDZ", "PIVBRK", "PIVREJ")
IND_COLS = ("sd_dem_dist", "sd_sup_dist", "sd_in_dem", "sd_in_sup", "pv_res_dist", "pv_sup_dist",
            "av_ratio", "av_spike", "av_loss", "av_inc_run", "av_dec_run")
ALL_STRATS = ME.STRATS + NEW_STRATS


def indicators(x: pd.DataFrame, v5: np.ndarray | None = None) -> tuple[dict, dict]:
    """x: continuous 5-minute bars (day, b, o, h, l, c); v5: a volume per bar (or None).
    Returns ({input: array}, {proposer: side array}). Bar i reads bars <= i only."""
    o, h, l, c = (x[k].to_numpy(float) for k in ("o", "h", "l", "c"))
    day, b = x.day.to_numpy(), x.b.to_numpy()
    n = len(x)
    atr = pd.Series(h - l).rolling(75).mean().shift(1).to_numpy()
    F = {k: np.full(n, np.nan) for k in IND_COLS}
    for k in ("sd_in_dem", "sd_in_sup"):
        F[k] = np.zeros(n)
    S = {k: np.zeros(n, int) for k in NEW_STRATS}
    dem, sup = [], []           # demand (top, bottom, born), supply (bottom, top, born)
    res, spt = [], []           # unbroken pivot highs / lows
    c30, c15 = [], []           # finished 30 / 15-minute candles
    cur30 = cur15 = None        # [key, o, h, l, c]
    for i in range(n):
        k30, k15 = (day[i], b[i] // 6), (day[i], b[i] // 3)
        # 1. a candle that ended with the previous bar is now known
        if cur30 is not None and cur30[0] != k30:
            c30.append(tuple(cur30[1:]))
            cur30 = None
            if len(c30) >= 2:
                (po, ph, pl, pc), (qo, qh, ql, qc) = c30[-2], c30[-1]
                pb, qb = abs(pc - po), abs(qc - qo)
                bigger = qb > 0 and (pb == 0 or qb / pb >= SCALE)
                if bigger and qc < qo and pc >= po:                 # red after green / neutral: supply
                    sup.append((po, max(ph, qh), i))
                if bigger and qc > qo and pc <= po:                 # green after red / neutral: demand
                    dem.append((po, min(pl, ql), i))
        if cur15 is not None and cur15[0] != k15:
            c15.append((cur15[2], cur15[3]))
            cur15 = None
            j = len(c15) - 1 - PIV_R
            if j - PIV_L >= 0:
                hs = [v[0] for v in c15[j - PIV_L:j + PIV_R + 1]]
                ls = [v[1] for v in c15[j - PIV_L:j + PIV_R + 1]]
                hj, lj = c15[j][0], c15[j][1]
                if hj >= max(hs[:PIV_L]) and hj > max(hs[PIV_L + 1:]) and hj not in res:
                    res.append(hj)
                if lj <= min(ls[:PIV_L]) and lj < min(ls[PIV_L + 1:]) and lj not in spt:
                    spt.append(lj)
        # 2. inputs and proposals at this bar's close, from what was known before the bar
        a = atr[i]
        pcl = c[i - 1] if i > 0 else np.nan
        d_ok = [z for z in dem if z[1] <= c[i]]
        s_ok = [z for z in sup if z[1] >= c[i]]
        if d_ok and a == a and a > 0:
            top = max(z[0] for z in d_ok)
            F["sd_dem_dist"][i] = (c[i] - top) / a
            F["sd_in_dem"][i] = float(any(z[1] <= c[i] <= z[0] for z in d_ok))
        if s_ok and a == a and a > 0:
            bot = min(z[0] for z in s_ok)
            F["sd_sup_dist"][i] = (bot - c[i]) / a
            F["sd_in_sup"][i] = float(any(z[0] <= c[i] <= z[1] for z in s_ok))
        if any(l[i] <= z[0] and c[i] > z[0] and pcl > z[0] for z in dem):
            S["SDZ"][i] = 1
        elif any(h[i] >= z[0] and c[i] < z[0] and pcl < z[0] for z in sup):
            S["SDZ"][i] = -1
        up = [v for v in res if v > c[i]]
        dn = [v for v in spt if v < c[i]]
        if up and a == a and a > 0:
            F["pv_res_dist"][i] = (min(up) - c[i]) / a
        if dn and a == a and a > 0:
            F["pv_sup_dist"][i] = (c[i] - max(dn)) / a
        if pcl == pcl:
            ra = [v for v in res if v > pcl]
            sa = [v for v in spt if v < pcl]
            R = min(ra) if ra else None
            Sx = max(sa) if sa else None
            if R is not None and c[i] > R:
                S["PIVBRK"][i] = 1
            elif Sx is not None and c[i] < Sx:
                S["PIVBRK"][i] = -1
            if R is not None and h[i] > R and c[i] < R:
                S["PIVREJ"][i] = -1
            elif Sx is not None and l[i] < Sx and c[i] > Sx:
                S["PIVREJ"][i] = 1
        # 3. what this bar traded through is gone
        sup = [z for z in sup if h[i] <= z[1] and i - z[2] <= ZONE_AGE]
        dem = [z for z in dem if l[i] >= z[1] and i - z[2] <= ZONE_AGE]
        res = [v for v in res if h[i] <= v][-200:]
        spt = [v for v in spt if l[i] >= v][-200:]
        # 4. the bar joins its candles
        for cur, key, name in ((cur30, k30, "30"), (cur15, k15, "15")):
            if cur is None:
                cur = [key, o[i], h[i], l[i], c[i]]
            else:
                cur[2], cur[3], cur[4] = max(cur[2], h[i]), min(cur[3], l[i]), c[i]
            if name == "30":
                cur30 = cur
            else:
                cur15 = cur
    if v5 is not None:
        v = pd.Series(v5, dtype=float)
        sma = v.rolling(AV_N).mean()
        F["av_ratio"] = (v / sma.where(sma > 0)).to_numpy()
        F["av_spike"] = (v > sma * (1 + AV_MULT)).astype(float).to_numpy()
        F["av_loss"] = (v < sma * (1 - AV_MULT)).astype(float).to_numpy()
        inc = (v > v.shift(1)).to_numpy()
        dec = (v < v.shift(1)).to_numpy()
        ir, dr = np.zeros(n), np.zeros(n)
        for i in range(1, n):
            ir[i] = ir[i - 1] + 1 if inc[i] else 0
            dr[i] = dr[i - 1] + 1 if dec[i] else 0
        F["av_inc_run"], F["av_dec_run"] = ir, dr
    return F, S


def vol5_for(u: str, x: pd.DataFrame) -> np.ndarray:
    z = np.load(DA.GRID / f"flow_{u}.npz")
    pos = {int(d): i for i, d in enumerate(z["days"])}
    v = np.nan_to_num(z["vol"]).reshape(len(z["days"]), ME.NB, 5).sum(2)
    return np.array([v[pos[int(d)], int(bb)] if int(d) in pos else np.nan for d, bb in zip(x.day, x.b)])


def cmd_build():
    paths = AG.Paths()
    feats, props = [], []
    for u in DA.UNDS:
        x = ME.bars(paths.G[u])
        F, S = indicators(x, vol5_for(u, x))
        feats.append(pd.DataFrame({"und": u, "day": x.day, "b": x.b, **F}))
        for name, s in S.items():
            k = s != 0
            props.append(pd.DataFrame(dict(strat=name, und=u, day=x.day[k], b=x.b[k], side=s[k])))
        print(u, {k: int((v != 0).sum()) for k, v in S.items()}, flush=True)
    pd.concat(feats, ignore_index=True).to_parquet(DA.C / "ind_feats.parquet")
    p = pd.concat(props, ignore_index=True)
    p["dm"] = 5 * p.b + 4
    p["e"] = p.dm + 1
    p = p[(p.e >= ME.FIRST_E) & (p.e <= ME.LAST_E)]
    p["year"] = [date.fromordinal(int(v)).year for v in p.day]
    p = ME.price_pool(ME.tradable(p.sort_values(["day", "dm", "und", "strat"]), paths), paths, ME.expiry_map())
    p.to_parquet(DA.C / "ind_pool.parquet")
    print(p.groupby(["strat", "year"]).net2.agg(["size", "sum", lambda v: (v > 0).mean()]).round(3).unstack(0).to_string())


def cmd_run():
    p = pd.concat([pd.read_parquet(DA.C / "meta_pool.parquet"), pd.read_parquet(DA.C / "ind_pool.parquet")], ignore_index=True)
    p = p.sort_values(["day", "dm", "und", "strat"]).reset_index(drop=True)
    X, cols = ME.design(p, strats=ALL_STRATS)
    X = X.merge(pd.read_parquet(DA.C / "ind_feats.parquet"), on=["und", "day", "b"], how="left")
    ME.evaluate(X, cols + list(IND_COLS), "meta_ind", "meta_ind_scored", strats=ALL_STRATS)


if __name__ == "__main__":
    {"build": cmd_build, "run": cmd_run}[sys.argv[1]]()
