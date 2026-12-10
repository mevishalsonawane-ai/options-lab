"""R243 (PREREG_SRFLOW.md): trend lines + support / resistance + absorption / exhaustion + order-flow and footprint proxies.

    python3 -I research/ai_trader/r243srflow.py pool    # every 5-minute bar, both sides, both exits -> srflow_pool.parquet
    python3 -I research/ai_trader/r243srflow.py run     # the nine setups, walks, tests -> results/srflow.json

The flow terms use the option chain's 1-minute volume signed by the tick rule (a proxy: no tick data exists for
2021-26). Every setup at a bar reads bars up to it only (prefix test in test_r230.py). Signal source: the index; the
option is bought by the strike rule. Paper research only. Plain-English notes, 10 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402

DA, AG, SIM, S6, RB = ME.DA, ME.AG, ME.SIM, ME.S6, ME.RB
RES = HERE / "results"
SETUPS = ("SR_ABSORB", "SR_REJECT", "EXHAUST", "SR_BREAK_FLOW", "SR_BREAK", "TL_BREAK_FLOW", "TL_BREAK", "TL_BOUNCE", "FP_STACK")
EXITS = {"A": (0.15, 0.30, 30), "B": (0.20, 0.40, 60)}
JUDGED = (2023, 2024, 2025, 2026)
PIV_L, PIV_R, SW = 3, 2, 5
FIRST_E, LAST_E = 5, 330


def bar_flow(u: str, x: pd.DataFrame) -> dict:
    """Per 5-minute bar: delta (-1..1), volume, minutes imbalanced up / down (of 5). NaN / 0 where the day has no flow."""
    z = np.load(DA.GRID / f"flow_{u}.npz")
    pos = {int(d): i for i, d in enumerate(z["days"])}
    net = (np.nan_to_num(z["dC"]) - np.nan_to_num(z["dP"])).reshape(len(z["days"]), ME.NB, 5)
    vol = np.nan_to_num(z["vol"]).reshape(len(z["days"]), ME.NB, 5)
    with np.errstate(invalid="ignore", divide="ignore"):
        imb = np.where(vol > 0, net / np.where(vol > 0, vol, 1), 0.0)
    di = np.array([pos.get(int(d), -1) for d in x.day])
    b = x.b.to_numpy()
    ok = di >= 0
    v = np.where(ok, vol.sum(2)[np.maximum(di, 0), b], np.nan)
    n_ = np.where(ok, net.sum(2)[np.maximum(di, 0), b], np.nan)
    return dict(delta=np.where(v > 0, n_ / np.where(v > 0, v, 1), np.nan), vol=v,
                up=np.where(ok, (imb > 0.2).sum(2)[np.maximum(di, 0), b], 0), dn=np.where(ok, (imb < -0.2).sum(2)[np.maximum(di, 0), b], 0))


def setups(x: pd.DataFrame, fl: dict) -> dict:
    """{setup: side array (+1 CE, -1 PE, 0)} for one index's continuous 5-minute bars. Bar i reads bars <= i only."""
    o, h, l, c = (x[k].to_numpy(float) for k in ("o", "h", "l", "c"))
    day, b = x.day.to_numpy(), x.b.to_numpy()
    n = len(x)
    atr = pd.Series(h - l).rolling(75).mean().shift(1).to_numpy()
    lo30 = pd.Series(l).rolling(30).min().shift(1).to_numpy()
    hi30 = pd.Series(h).rolling(30).max().shift(1).to_numpy()
    hi20 = pd.Series(h).rolling(20).max().shift(1).to_numpy()
    lo20 = pd.Series(l).rolling(20).min().shift(1).to_numpy()
    delta, vol, upm, dnm = fl["delta"], fl["vol"], fl["up"], fl["dn"]
    volr = vol / pd.Series(vol).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    S = {k: np.zeros(n, int) for k in SETUPS}
    res, spt = [], []
    c15, cur15 = [], None
    sl, sh = [], []                         # confirmed swing lows / highs: (bar index, price)
    dhi = dlo = np.nan
    for i in range(n):
        # ---- what became known with the previous bar
        if i > 0 and day[i] != day[i - 1]:
            if dhi == dhi:
                res.append(dhi)
                spt.append(dlo)
            dhi = dlo = np.nan
        k15 = (day[i], b[i] // 3)
        if cur15 is not None and cur15[0] != k15:
            c15.append((cur15[1], cur15[2]))
            cur15 = None
            j = len(c15) - 1 - PIV_R
            if j - PIV_L >= 0:
                hs = [v[0] for v in c15[j - PIV_L:j + PIV_R + 1]]
                ls = [v[1] for v in c15[j - PIV_L:j + PIV_R + 1]]
                if c15[j][0] >= max(hs[:PIV_L]) and c15[j][0] > max(hs[PIV_L + 1:]) and c15[j][0] not in res:
                    res.append(c15[j][0])
                if c15[j][1] <= min(ls[:PIV_L]) and c15[j][1] < min(ls[PIV_L + 1:]) and c15[j][1] not in spt:
                    spt.append(c15[j][1])
        j = i - 1 - SW                      # a 5-minute swing at j is confirmed by bars j+1 .. j+SW = i-1
        if j - SW >= 0:
            if l[j] < l[j - SW:j].min() and l[j] <= l[j + 1:j + SW + 1].min():
                sl.append((j, l[j]))
                sl = sl[-2:]
            if h[j] > h[j - SW:j].max() and h[j] >= h[j + 1:j + SW + 1].max():
                sh.append((j, h[j]))
                sh = sh[-2:]
        # ---- signals at this bar's close
        a = atr[i]
        if i > 0 and a == a and a > 0:
            pc = c[i - 1]
            dlt, vr = delta[i], volr[i]
            dprev = delta[i - 1]
            sup = [v for v in spt if v < pc]
            rst = [v for v in res if v > pc]
            Sx = max(sup) if sup else np.nan
            Rx = min(rst) if rst else np.nan
            mid = (h[i] + l[i]) / 2.0
            if Sx == Sx and l[i] <= Sx + 0.1 * a and c[i] > Sx:
                S["SR_REJECT"][i] = 1
                if vr >= 1.5 and dlt <= -0.1:
                    S["SR_ABSORB"][i] = 1
            elif Rx == Rx and h[i] >= Rx - 0.1 * a and c[i] < Rx:
                S["SR_REJECT"][i] = -1
                if vr >= 1.5 and dlt >= 0.1:
                    S["SR_ABSORB"][i] = -1
            if Rx == Rx and c[i] > Rx:
                S["SR_BREAK"][i] = 1
                if dlt >= 0.2 and vr >= 1.2:
                    S["SR_BREAK_FLOW"][i] = 1
            elif Sx == Sx and c[i] < Sx:
                S["SR_BREAK"][i] = -1
                if dlt <= -0.2 and vr >= 1.2:
                    S["SR_BREAK_FLOW"][i] = -1
            if l[i] < lo30[i] and vr < 1.0 and dlt >= dprev + 0.1 and c[i] >= mid:
                S["EXHAUST"][i] = 1
            elif h[i] > hi30[i] and vr < 1.0 and dlt <= dprev - 0.1 and c[i] <= mid:
                S["EXHAUST"][i] = -1
            if upm[i] >= 4 and dlt >= 0.3 and c[i] > hi20[i]:
                S["FP_STACK"][i] = 1
            elif dnm[i] >= 4 and dlt <= -0.3 and c[i] < lo20[i]:
                S["FP_STACK"][i] = -1
            if len(sh) == 2 and sh[1][1] < sh[0][1]:                    # a falling resistance line
                sl_ = (sh[1][1] - sh[0][1]) / (sh[1][0] - sh[0][0])
                ln, lp = sh[1][1] + sl_ * (i - sh[1][0]), sh[1][1] + sl_ * (i - 1 - sh[1][0])
                if pc <= lp and c[i] > ln + 0.1 * a:
                    S["TL_BREAK"][i] = 1
                    if dlt >= 0.2:
                        S["TL_BREAK_FLOW"][i] = 1
                if h[i] >= ln - 0.1 * a and c[i] < ln and pc < lp and dlt <= 0:
                    S["TL_BOUNCE"][i] = -1
            if len(sl) == 2 and sl[1][1] > sl[0][1]:                    # a rising support line
                sl_ = (sl[1][1] - sl[0][1]) / (sl[1][0] - sl[0][0])
                ln, lp = sl[1][1] + sl_ * (i - sl[1][0]), sl[1][1] + sl_ * (i - 1 - sl[1][0])
                if pc >= lp and c[i] < ln - 0.1 * a and S["TL_BREAK"][i] == 0:
                    S["TL_BREAK"][i] = -1
                    if dlt <= -0.2:
                        S["TL_BREAK_FLOW"][i] = -1
                if l[i] <= ln + 0.1 * a and c[i] > ln and pc > lp and dlt >= 0 and S["TL_BOUNCE"][i] == 0:
                    S["TL_BOUNCE"][i] = 1
        # ---- the bar's own effects
        res = [v for v in res if h[i] <= v][-200:]
        spt = [v for v in spt if l[i] >= v][-200:]
        dhi = h[i] if not (dhi == dhi) else max(dhi, h[i])
        dlo = l[i] if not (dlo == dlo) else min(dlo, l[i])
        if cur15 is None:
            cur15 = [k15, h[i], l[i]]
        else:
            cur15[1], cur15[2] = max(cur15[1], h[i]), min(cur15[2], l[i])
    return S


def cmd_pool():
    """Every 5-minute bar of every option session, CE and PE, both exits, 1x and 2x (the twins' pool and the price list)."""
    paths = AG.Paths()
    exp = ME.expiry_map()
    rec = []
    for u in DA.UNDS:
        g = paths.G[u]
        for i, d in enumerate(g["days"]):
            if not g["hasopt"][i]:
                continue
            d = int(d)
            dd = date.fromordinal(d)
            qty = DA.lot(u, dd)
            sq_day = AG.SQ_EXP if exp.get((u, d), 0) == 1 else AG.SQ
            Pd = DA.option_paths(u, d)
            for bb in range(0, (LAST_E - 5) // 5 + 1):
                dm = 5 * bb + 4
                e = dm + 1
                if e < FIRST_E or e > LAST_E or e >= sq_day or not np.isfinite(g["close"][i, dm - 4:dm + 1]).any():
                    continue
                for side, sd in ((1, "C"), (-1, "P")):
                    Cp, _ = paths.contract(u, d, dm, sd)
                    if Cp is None:
                        continue
                    Cp = np.asarray(Cp, np.float64)
                    row = [u, d, bb, side, qty, u in DA.BSE]
                    ok = True
                    for ex, (s, t, hold) in EXITS.items():
                        for cost in ("1x", "2x"):
                            fb, fs, fst, tk = SIM.SLIP[cost]
                            a = SIM.simulate(Cp, e, min(e + hold, sq_day), -1, s, t, qty, fb, fs, fst, tk)
                            if a[3] < 0:
                                ok = False
                                break
                            row += [a[1], a[2], a[4]]
                        if not ok:
                            break
                    if ok:
                        rec.append(row)
        print(u, len(rec), flush=True)
    cols = ["und", "day", "b", "side", "qty", "bse"] + [f"{k}_{ex}{c}" for ex in EXITS for c in ("1", "2") for k in ("re", "rx", "xr")]
    P = pd.DataFrame(rec, columns=cols)
    dn = S6.dn_of([date.fromordinal(int(d)) for d in P.day])
    for ex in EXITS:
        for c in ("1", "2"):
            P[f"n{c}_{ex}"] = S6.net(P[f"re_{ex}{c}"].to_numpy(), P[f"rx_{ex}{c}"].to_numpy(), P.qty.to_numpy(), dn, P.bse.to_numpy())
        P[f"xr_{ex}"] = P[f"xr_{ex}2"].astype(int)
    P["year"] = [date.fromordinal(int(d)).year for d in P.day]
    P[["und", "day", "b", "side", "year"] + [f"n{c}_{ex}" for ex in EXITS for c in ("1", "2")] + [f"xr_{ex}" for ex in EXITS]].to_parquet(DA.C / "srflow_pool.parquet")
    print(P.shape, P.groupby("year")[["n2_A", "n2_B"]].mean().round(1).to_dict())


def cmd_run():
    P = pd.read_parquet(DA.C / "srflow_pool.parquet")
    paths = AG.Paths()
    sig = []
    for u in DA.UNDS:
        x = ME.bars(paths.G[u])
        S = setups(x, bar_flow(u, x))
        for name, s in S.items():
            k = s != 0
            sig.append(pd.DataFrame(dict(setup=name, und=u, day=x.day[k], b=x.b[k], side=s[k])))
        print(u, {k: int((v != 0).sum()) for k, v in S.items()}, flush=True)
    sig = pd.concat(sig, ignore_index=True).merge(P, on=["und", "day", "b", "side"], how="inner").sort_values(["day", "b", "und"])
    years = sorted(P.year.unique())
    yd = {Y: np.sort(P.day[P.year == Y].unique()) for Y in years}
    jd = np.concatenate([yd[Y] for Y in JUDGED])
    pool = {ex: {(d, s): g[f"n2_{ex}"].to_numpy() for (d, s), g in P[P.year.isin(JUDGED)].groupby(["day", "side"])} for ex in EXITS}
    rng = np.random.default_rng(243)
    out, ps, keys = {"random_entry_net_per_trade_2x": {ex: {str(Y): round(float(P[f"n2_{ex}"][P.year == Y].mean()), 1) for Y in years} for ex in EXITS},
                     "cells": {}}, [], []
    for name in SETUPS:
        g0 = sig[sig.setup == name]
        for ex in EXITS:
            take, busy = [], {}
            for r in g0.itertuples():
                if busy.get(r.und, (-1, -1)) >= (r.day, 5 * r.b + 4):
                    continue
                busy[r.und] = (r.day, getattr(r, f"xr_{ex}"))
                take.append(r.Index)
            t = g0.loc[take]
            n2, n1 = t[f"n2_{ex}"], t[f"n1_{ex}"]
            cell = {"by_year": {str(Y): dict(trades=int((t.year == Y).sum()), win=round(float((n2[t.year == Y] > 0).mean()), 4) if (t.year == Y).any() else None,
                                             net2=round(float(n2[t.year == Y].sum())), net1=round(float(n1[t.year == Y].sum()))) for Y in years}}
            tj = t[t.year.isin(JUDGED)]
            s = tj.groupby("day")[f"n2_{ex}"].sum().reindex(jd, fill_value=0.0)
            cell["judged"] = dict(trades=int(len(tj)), per_day=round(len(tj) / len(jd), 2), win=round(float((tj[f"n2_{ex}"] > 0).mean()), 4) if len(tj) else None,
                                  net2=round(float(tj[f"n2_{ex}"].sum())), net1=round(float(tj[f"n1_{ex}"].sum())),
                                  net_per_trade=round(float(tj[f"n2_{ex}"].mean()), 1) if len(tj) else None)
            cell["sign_flip_p"] = RB.sign_flip_p(s.to_numpy())
            cell["mc"] = RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0)
            tw = np.zeros(1000)
            for (d, sd), k in tj.groupby(["day", "side"]).size().items():
                a = pool[ex].get((d, sd))
                if a is not None and len(a):
                    tw += a[rng.integers(0, len(a), size=(1000, k))].sum(1)
            real = float(tj[f"n2_{ex}"].sum())
            cell["twins"] = dict(real=round(real), median=round(float(np.median(tw))), p=round(RB.twin_p(real, tw), 4))
            cell["positive_each_judged_year"] = bool(all(cell["by_year"][str(Y)]["net2"] > 0 for Y in JUDGED))
            out["cells"][f"{name}|{ex}"] = cell
            ps.append(cell["sign_flip_p"])
            keys.append(f"{name}|{ex}")
    for k, q in zip(keys, RB.bh(ps)):
        c = out["cells"][k]
        c["bh_q"] = round(float(q), 4)
        c["passes"] = bool(c["positive_each_judged_year"] and q < 0.10 and c["twins"]["p"] < 0.05 and c["mc"]["p_hit_floor"] < 0.10)
        print(k, {y: (v["trades"], v["net2"]) for y, v in c["by_year"].items()}, "win", c["judged"]["win"], "p", round(c["sign_flip_p"], 3),
              "q", c["bh_q"], "twin", c["twins"]["p"], "ruin", c["mc"]["p_hit_floor"], "PASS" if c["passes"] else "", flush=True)
    json.dump(out, open(RES / "srflow.json", "w"), indent=1, default=float)
    print(out["random_entry_net_per_trade_2x"])


if __name__ == "__main__":
    {"pool": cmd_pool, "run": cmd_run}[sys.argv[1]]()
