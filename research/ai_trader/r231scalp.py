"""R231 AI straddle scalp (PREREG_SCALP.md): buy the ATM straddle when R230's p_big15 is high, take a small profit fast.

    python3 -I research/ai_trader/r231scalp.py run     # 12 cells x 2023-2026 x 1x / 2x -> results/scalp.json

Signal source: the index state (R230's model); the straddle (CE + PE at the decision minute's ATM strike) is bought by
the strike rule. Exits are checked on minute CLOSES and sold at the next minute's open (no look-ahead). Paper research
only. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent / "hunt"
for p in (HERE, HUNT / "r220_online_backtest", HUNT / "r206_r52_enhance", HERE.parent, HERE.parent / "validation"):
    sys.path.insert(0, str(p))
import r230data as DA  # noqa: E402
import r230agent as AG  # noqa: E402
import r220sim as SIM  # noqa: E402
import r206sim as S6  # noqa: E402
import robust as RB  # noqa: E402

RES = HERE / "results"
QS = ("0.8", "0.9")
TGTS = (0.03, 0.05, 0.08)
STOPS = (0.10, 0.20)
HOLD = 15
MAX_DAY = 5
CELLS = [f"q{q}_t{t}_s{s}" for q in QS for t in TGTS for s in STOPS]


def _ffill(x):
    out = x.copy()
    for i in range(1, len(out)):
        if out[i] != out[i]:
            out[i] = out[i - 1]
    return out


def straddle_trade(Cc, Pc, e, sq, tgt, stop, qty, cost):
    """Both legs (5, N) arrays. Fill at the first minute >= e (within 3) where both legs open; returns
    (real_e per leg, real_x per leg, fill row, exit row, reason) or None. Reasons: 1 stop, 3 target, 5 time / square-off."""
    fb, fs, fst, tk = SIM.SLIP[cost]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if np.isfinite(Cc[0, j]) and np.isfinite(Pc[0, j]) and Cc[0, j] > 0 and Pc[0, j] > 0:
            ef = j
            break
    if ef < 0:
        return None
    E = Cc[0, ef] + Pc[0, ef]
    re_ = [round(L[0, ef] * fb, 2) + tk * SIM._ticks(SIM._vol5(L[4], ef - 1, qty)) * SIM.TICK for L in (Cc, Pc)]
    cC, cP = _ffill(Cc[3]), _ffill(Pc[3])
    end = min(ef + HOLD, sq)
    xr, why = end, 5
    for j in range(ef, end):
        v = cC[j] + cP[j]
        if not np.isfinite(v):
            continue
        if v >= E * (1 + tgt):
            xr, why = j + 1, 3
            break
        if v <= E * (1 - stop):
            xr, why = j + 1, 1
            break
    rx = []
    for L in (Cc, Pc):
        px = np.nan
        for j in range(xr, min(xr + 4, L.shape[1])):
            if np.isfinite(L[0, j]):
                px = L[0, j]
                break
        if not np.isfinite(px):
            px = _ffill(L[3])[min(xr, L.shape[1] - 1)]
        rx.append(max(round(px * fs, 2) - tk * SIM._ticks(SIM._vol5(L[4], xr - 1, qty)) * SIM.TICK, 0.0))
    return re_, rx, ef, xr, why


def run_cell(pred, rows, thr, tgt, stop, paths, cost, pcol="p_big15_lgb"):
    x = pred.merge(rows[["und", "day", "m", "is_expiry"]], on=["und", "day", "m"], how="left")
    x = x[(x[pcol] >= thr) & ~((x.is_expiry == 1) & (x.m > AG.LAST_EXPIRY_ENTRY))].sort_values(["day", "m", "und"])
    out = []
    for day, g in x.groupby("day", sort=True):
        busy, n = {}, 0
        dd = date.fromordinal(int(day))
        for r in g.itertuples():
            if n >= MAX_DAY:
                break
            if busy.get(r.und, -1) >= r.m:
                continue
            k = paths.atm(r.und, int(day), int(r.m))
            P = DA.option_paths(r.und, int(day))
            Cc, Pc = P.get(("C", k)), P.get(("P", k))
            if Cc is None or Pc is None:
                continue
            qty = DA.lot(r.und, dd)
            sq = AG.SQ_EXP if r.is_expiry == 1 else AG.SQ
            t = straddle_trade(Cc, Pc, int(r.m) + 1, sq, tgt, stop, qty, cost)
            if t is None:
                continue
            re_, rx, ef, xr, why = t
            n += 1
            busy[r.und] = xr
            bse = r.und in DA.BSE
            net = float(np.nansum(S6.net(re_, rx, [qty, qty], S6.dn_of([dd, dd]), [bse, bse])))
            out.append(dict(day=int(day), year=dd.year, und=r.und, m=int(r.m), strike=k, net=net, why=why, hold=xr - ef))
    return pd.DataFrame(out, columns=["day", "year", "und", "m", "strike", "net", "why", "hold"])


def holdout_threshold(q: str) -> float:
    import r230models as MO
    R = MO.load()
    cols = MO.features(R) + ["und_id"]
    tr = R[(R.day <= MO.HOLD_TRAIN_TO.toordinal()) & R.y_big15.notna()]
    _, p_in, _ = MO.fit_predict(tr, tr.iloc[:5], "y_big15", cols, "lgb")
    return float(np.quantile(p_in, float(q)))


def run():
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    meta = json.load(open(RES / "models_wf.json"))["results"]
    pw = pd.read_parquet(DA.C / "preds_wf.parquet")
    ph = pd.read_parquet(DA.C / "preds_holdout.parquet")
    hthr = {q: holdout_threshold(q) for q in QS}
    paths = AG.Paths()
    trades = {}
    for Y in (2023, 2024, 2025, 2026):
        pred = ph if Y == 2026 else pw[pw.year == Y]
        for c in CELLS:
            q, t, s = c[1:].split("_t")[0], float(c.split("_t")[1].split("_s")[0]), float(c.split("_s")[1])
            thr = hthr[q] if Y == 2026 else meta[str(Y)]["y_big15"]["train_quantiles_lgb"][q]
            for cost in ("1x", "2x"):
                trades[(Y, c, cost)] = run_cell(pred, rows, thr, t, s, paths, cost)
            tt = trades[(Y, c, "2x")]
            print(Y, c, len(tt), round(tt.net.sum()), round((tt.net > 0).mean(), 3) if len(tt) else None, flush=True)
    pd.concat([v.assign(Y=k[0], cell=k[1], cost=k[2]) for k, v in trades.items()]).to_parquet(DA.C / "scalp_trades.parquet")
    # walk-forward choice and tests
    yn = lambda Y, c, k="2x": float(trades[(Y, c, k)].net.sum())
    chosen = {Y: max(CELLS, key=lambda c: sum(yn(y, c) for y in range(2023, Y))) for Y in (2024, 2025, 2026)}
    out = {"chosen": {str(k): v for k, v in chosen.items()},
           "cells": {c: {str(Y): {k: dict(trades=len(trades[(Y, c, k)]), net=round(yn(Y, c, k)),
                                         win=round(float((trades[(Y, c, k)].net > 0).mean()), 4) if len(trades[(Y, c, k)]) else None)
                                  for k in ("1x", "2x")} for Y in (2023, 2024, 2025, 2026)} for c in CELLS}}
    days = {Y: np.sort(rows[rows.year == Y].day.unique()) for Y in (2024, 2025, 2026)}
    for k in ("1x", "2x"):
        parts = [trades[(Y, chosen[Y], k)] for Y in (2024, 2025, 2026)]
        t = pd.concat(parts)
        s = pd.concat([p.groupby("day").net.sum().reindex(days[Y], fill_value=0.0) for Y, p in zip((2024, 2025, 2026), parts)])
        out[k] = dict(by_year={str(Y): dict(trades=len(p), net=round(float(p.net.sum())),
                                            win=round(float((p.net > 0).mean()), 4) if len(p) else None)
                               for Y, p in zip((2024, 2025, 2026), parts)},
                      stats=RB.stats(t.net.to_numpy(), t.day.to_numpy()), sign_flip_p=RB.sign_flip_p(s.to_numpy()),
                      mc=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0))
    alld = np.concatenate([days[Y] for Y in (2024, 2025)])
    ps = [RB.sign_flip_p(pd.concat([trades[(Y, c, "2x")] for Y in (2024, 2025)]).groupby("day").net.sum()
                         .reindex(alld, fill_value=0.0).to_numpy()) for c in CELLS]
    out["bh_2x_2024_25"] = {c: dict(p=round(p, 4), q=round(float(q), 4)) for c, p, q in zip(CELLS, ps, RB.bh(ps))}
    json.dump(out, open(RES / "scalp.json", "w"), indent=1, default=float)
    print(json.dumps({k: out[k] for k in ("chosen", "2x", "bh_2x_2024_25")}, indent=1, default=float))


if __name__ == "__main__":
    run()
