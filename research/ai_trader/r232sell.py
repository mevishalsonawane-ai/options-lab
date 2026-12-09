"""R232 AI-timed iron fly sale (PREREG_SELL.md): sell the ATM straddle with wings 4 strikes out when R230's p_big60 is low.

    python3 -I research/ai_trader/r232sell.py      # 8 cells x 2023-2026 x 1x / 2x -> results/sell.json

Exits are checked on minute CLOSES and all four legs are closed at the next minute's open (no look-ahead). Signal source:
the index state (R230's model); strikes by rule. Paper research only. Plain-English notes, 9 Dec 2026.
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
import r231scalp as SC  # noqa: E402  (paths, helpers)

DA, AG, SIM, S6, RB = SC.DA, SC.AG, SC.SIM, SC.S6, SC.RB
RES = HERE / "results"
QS = ("0.1", "0.2")
KS = (0.3, 0.5)
LS = (0.5, 1.0)
WING = 4
LAST_ENTRY = 255           # 13:30
SQ = 360                   # 15:15
MAX_DAY = 3
CELLS = [f"q{q}_k{k}_l{l}" for q in QS for k in KS for l in LS]


def _px(L, j, side_buy, fb, fs, tk, qty):
    """Fill price of one leg at row j's open (first open within 3 rows); None if none."""
    for r in range(j, min(j + 3, L.shape[1])):
        if np.isfinite(L[0, r]) and L[0, r] > 0:
            t = tk * SIM._ticks(SIM._vol5(L[4], r - 1, qty)) * SIM.TICK
            return (round(L[0, r] * fb, 2) + t) if side_buy else max(round(L[0, r] * fs, 2) - t, 0.0)
    return None


def fly_trade(sC, sP, lC, lP, e, k, L, qty, cost):
    """Returns (net per-leg entry/exit arrays as (short_e, short_x, long_e, long_x), exit row, reason) or None.
    Reasons: 3 target, 1 stop, 5 square-off."""
    fb, fs, fst, tk = SIM.SLIP[cost]
    se = [_px(x, e, False, fb, fs, tk, qty) for x in (sC, sP)]
    le = [_px(x, e, True, fb, fs, tk, qty) for x in (lC, lP)]
    if None in se or None in le:
        return None
    credit = sum(se) - sum(le)
    if credit <= 0:
        return None
    cl = [SC._ffill(x[3]) for x in (sC, sP, lC, lP)]
    xr, why = SQ, 5
    for j in range(e, SQ):
        cost_close = cl[0][j] + cl[1][j] - cl[2][j] - cl[3][j]
        if not np.isfinite(cost_close):
            continue
        pnl = credit - cost_close
        if pnl >= k * credit:
            xr, why = j + 1, 3
            break
        if pnl <= -L * credit:
            xr, why = j + 1, 1
            break
    sx, lx = [], []
    for x, buy, out in ((sC, True, sx), (sP, True, sx), (lC, False, lx), (lP, False, lx)):
        p = _px(x, xr, buy, fb, fs, tk, qty)
        if p is None:                                   # no open left: the last close, priced the same way
            c = SC._ffill(x[3])[min(xr, x.shape[1] - 1)]
            p = round(c * (fb if buy else fs), 2)
        out.append(p)
    return (se, sx, le, lx), xr, why


def run_cell(pred, rows, thr, k, L, paths, cost):
    x = pred.merge(rows[["und", "day", "m", "is_expiry"]], on=["und", "day", "m"], how="left")
    x = x[(x.p_big60_lgb <= thr) & (x.is_expiry != 1) & (x.m <= LAST_ENTRY)].sort_values(["day", "m", "und"])
    out = []
    for day, g in x.groupby("day", sort=True):
        done, n = set(), 0
        dd = date.fromordinal(int(day))
        for r in g.itertuples():
            if n >= MAX_DAY or r.und in done:
                continue
            k0 = paths.atm(r.und, int(day), int(r.m))
            P = DA.option_paths(r.und, int(day))
            ks = sorted({kk for (s, kk) in P if s == "C"})
            if k0 != k0 or len(ks) < 3:
                continue
            step = float(np.min(np.diff(ks)))
            legs = [P.get(("C", k0)), P.get(("P", k0)), P.get(("C", k0 + WING * step)), P.get(("P", k0 - WING * step))]
            if any(v is None for v in legs):
                continue
            qty = DA.lot(r.und, dd)
            t = fly_trade(*legs, int(r.m) + 1, k, L, qty, cost)
            if t is None:
                continue
            (se, sx, le, lx), xr, why = t
            n += 1
            done.add(r.und)
            bse = r.und in DA.BSE
            dn = S6.dn_of([dd] * 4)
            # a short leg: bought back at sx (the "entry" of the round trip), sold at se
            net = float(np.nansum(S6.net(list(sx) + list(le), list(se) + list(lx), [qty] * 4, dn, [bse] * 4)))
            out.append(dict(day=int(day), year=dd.year, und=r.und, m=int(r.m), strike=k0, credit=sum(se) - sum(le),
                            net=net, why=why, xr=xr))
    return pd.DataFrame(out, columns=["day", "year", "und", "m", "strike", "credit", "net", "why", "xr"])


def holdout_threshold(q: str) -> float:
    import r230models as MO
    R = MO.load()
    cols = MO.features(R) + ["und_id"]
    tr = R[(R.day <= MO.HOLD_TRAIN_TO.toordinal()) & R.y_big60.notna()]
    _, p_in, _ = MO.fit_predict(tr, tr.iloc[:5], "y_big60", cols, "lgb")
    return float(np.quantile(p_in, float(q)))


def train_q(Y: int, q: str) -> float:
    """The q-th percentile of p_big60 on the walk-forward model's own training rows for test year Y."""
    import r230models as MO
    R = MO.load()
    cols = MO.features(R) + ["und_id"]
    test = (R.year == Y).to_numpy()
    tr = R[MO._train_mask(R, int(R.day[test].min())) & R.y_big60.notna().to_numpy()]
    _, p_in, _ = MO.fit_predict(tr, tr.iloc[:5], "y_big60", cols, "lgb")
    return float(np.quantile(p_in, float(q)))


def run():
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    pw = pd.read_parquet(DA.C / "preds_wf.parquet")
    ph = pd.read_parquet(DA.C / "preds_holdout.parquet")
    thr = {(Y, q): (holdout_threshold(q) if Y == 2026 else train_q(Y, q)) for Y in (2023, 2024, 2025, 2026) for q in QS}
    paths = AG.Paths()
    trades = {}
    for Y in (2023, 2024, 2025, 2026):
        pred = ph if Y == 2026 else pw[pw.year == Y]
        for c in CELLS:
            q = c[1:].split("_k")[0]
            k = float(c.split("_k")[1].split("_l")[0])
            L = float(c.split("_l")[1])
            for cost in ("1x", "2x"):
                trades[(Y, c, cost)] = run_cell(pred, rows, thr[(Y, q)], k, L, paths, cost)
            tt = trades[(Y, c, "2x")]
            print(Y, c, len(tt), round(tt.net.sum()), round((tt.net > 0).mean(), 3) if len(tt) else None, flush=True)
    pd.concat([v.assign(Y=k[0], cell=k[1], cost=k[2]) for k, v in trades.items()]).to_parquet(DA.C / "sell_trades.parquet")
    yn = lambda Y, c, k="2x": float(trades[(Y, c, k)].net.sum())
    chosen = {Y: max(CELLS, key=lambda c: sum(yn(y, c) for y in range(2023, Y))) for Y in (2024, 2025, 2026)}
    days = {Y: np.sort(rows[rows.year == Y].day.unique()) for Y in (2024, 2025, 2026)}
    out = {"thresholds": {f"{Y}_{q}": v for (Y, q), v in thr.items()}, "chosen": {str(k): v for k, v in chosen.items()},
           "cells": {c: {str(Y): {k: dict(trades=len(trades[(Y, c, k)]), net=round(yn(Y, c, k)),
                                         win=round(float((trades[(Y, c, k)].net > 0).mean()), 4) if len(trades[(Y, c, k)]) else None)
                                  for k in ("1x", "2x")} for Y in (2023, 2024, 2025, 2026)} for c in CELLS}}
    for k in ("1x", "2x"):
        parts = [trades[(Y, chosen[Y], k)] for Y in (2024, 2025, 2026)]
        t = pd.concat(parts)
        s = pd.concat([p.groupby("day").net.sum().reindex(days[Y], fill_value=0.0) for Y, p in zip((2024, 2025, 2026), parts)])
        out[k] = dict(by_year={str(Y): dict(trades=len(p), net=round(float(p.net.sum())),
                                            win=round(float((p.net > 0).mean()), 4) if len(p) else None)
                               for Y, p in zip((2024, 2025, 2026), parts)},
                      stats=RB.stats(t.net.to_numpy(), t.day.to_numpy()) if len(t) else None,
                      sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                      mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    alld = np.concatenate([days[Y] for Y in (2024, 2025)])
    ps = [RB.sign_flip_p(pd.concat([trades[(Y, c, "2x")] for Y in (2024, 2025)]).groupby("day").net.sum()
                         .reindex(alld, fill_value=0.0).to_numpy()) for c in CELLS]
    out["bh_2x_2024_25"] = {c: dict(p=round(p, 4), q=round(float(q), 4)) for c, p, q in zip(CELLS, ps, RB.bh(ps))}
    json.dump(out, open(RES / "sell.json", "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("chosen", "1x", "2x", "bh_2x_2024_25")}, indent=1, default=float))


if __name__ == "__main__":
    run()
