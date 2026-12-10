"""R241 (PREREG_LEGS2.md): a 560-cell grid for "buy CE and PE together, each leg with its own stop and target".

    python3 -I research/ai_trader/r241grid.py price    # every 2023-26 decision point x 560 cells -> legs_grid.npz (sums only)
    python3 -I research/ai_trader/r241grid.py run      # the judging -> results/legs_grid.json

`pair_sim` prices both legs minute by minute with r220sim's fill rules (test_r230.py checks it equals r220sim.simulate
leg by leg when the breakeven rule is off). Signal source: none (every decision point); the AI slice uses R230's p_big30.
Paper research only. Plain-English notes, 10 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r231scalp as SC  # noqa: E402

DA, AG, SIM, S6, RB = SC.DA, SC.AG, SC.SIM, SC.S6, SC.RB
RES = HERE / "results"
STOPS = np.array([0.05, 0.10, 0.15, 0.20, 0.30])
TGTS = np.array([0.10, 0.15, 0.20, 0.30, 0.50, 1.00, -1.0])      # -1: no target
CAPS = np.array([15, 30, 60, 0])                                 # 0: the square-off
STRIKES = ("ATM", "OTM1")
BES = (0, 1)
NPER = len(BES) * len(CAPS) * len(STOPS) * len(TGTS)             # cells per strike: 280
YEARS = (2023, 2024, 2025, 2026)
LAST_M, LAST_EXP_M = 330, 255
_r2, _ticks, _vol5, TICK = SIM._r2, SIM._ticks, SIM._vol5, SIM.TICK


def cells() -> list[dict]:
    out = []
    for k in STRIKES:
        for be in BES:
            for cap in CAPS:
                for s in STOPS:
                    for t in TGTS:
                        out.append(dict(strike=k, be=int(be), cap=int(cap), stop=float(s), tgt=float(t)))
    return out


def cname(c: dict) -> str:
    return (f"{c['strike']}_s{int(round(c['stop'] * 100))}_t{'none' if c['tgt'] < 0 else int(round(c['tgt'] * 100))}_"
            f"{'sq' if c['cap'] == 0 else str(c['cap']) + 'm'}{'_be' if c['be'] else ''}")


@njit(cache=True)
def pair_sim(C, P, e, sq, s, t, be, qty, fb, fs, fst, tk, out):
    """out[0..3] = real entry / exit of the call, of the put; out[4..5] = reasons (1 stop, 3 target, 5 time, 7 missing).
    Returns False (out untouched) when either leg has no fill."""
    n = C.shape[1]
    ef = np.empty(2, np.int64)
    E = np.empty(2)
    re_ = np.empty(2)
    for k in range(2):
        L = C if k == 0 else P
        ef[k] = -1
        for j in range(e, min(e + 3, sq)):
            if L[0, j] == L[0, j] and L[0, j] > 0:
                ef[k] = j
                break
        if ef[k] < 0:
            return False
        E[k] = L[0, ef[k]]
        re_[k] = _r2(E[k] * fb) + tk * _ticks(_vol5(L[4], ef[k] - 1, qty)) * TICK
    stop = E * (1.0 - s)
    tgt = E * (1.0 + t) if t >= 0 else np.full(2, 1e18)
    opn = np.ones(2, np.bool_)
    rx = np.zeros(2)
    why = np.zeros(2)
    last = E.copy()
    for m in range(min(ef[0], ef[1]), sq):
        hit0, hit1 = False, False
        for k in range(2):
            L = C if k == 0 else P
            if (not opn[k]) or m < ef[k]:
                continue
            lo = L[2, m]
            if not (lo == lo):
                continue
            if stop[k] > 0 and lo <= stop[k]:
                px = L[0, m] if (L[0, m] == L[0, m] and L[0, m] < stop[k]) else stop[k]
                rx[k] = max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(L[4], m - 1, qty)) * TICK, 0.0)
                why[k] = 1
                opn[k] = False
                if k == 0:
                    hit0 = True
                else:
                    hit1 = True
                continue
            if L[1, m] >= tgt[k]:
                rx[k] = tgt[k]
                why[k] = 3
                opn[k] = False
                continue
            last[k] = L[3, m]
        if be:
            if hit0 and opn[1] and E[1] > stop[1]:
                stop[1] = E[1]
            if hit1 and opn[0] and E[0] > stop[0]:
                stop[0] = E[0]
    for k in range(2):
        if opn[k]:
            L = C if k == 0 else P
            px = L[0, sq] if (sq < n and L[0, sq] == L[0, sq]) else np.nan
            why[k] = 5
            if not (px == px):
                for j in range(sq + 1, min(sq + 4, n)):
                    if L[0, j] == L[0, j]:
                        px = L[0, j]
                        break
            if not (px == px):
                px = last[k]
                why[k] = 7
            rx[k] = max(_r2(px * fs) - tk * _ticks(_vol5(L[4], sq - 1, qty)) * TICK, 0.0)
    out[0], out[1], out[2], out[3], out[4], out[5] = re_[0], rx[0], re_[1], rx[1], why[0], why[1]
    return True


@njit(cache=True)
def grid_sim(C, P, e, sq_day, stops, tgts, caps, qty, fb, fs, fst, tk, out):
    """Every (breakeven, cap, stop, target) for one pair of paths -> out (NPER, 6); NaN rows where there is no fill."""
    i = 0
    for be in range(2):
        for ci in range(caps.shape[0]):
            sq = min(e + caps[ci], sq_day) if caps[ci] > 0 else sq_day
            for si in range(stops.shape[0]):
                for ti in range(tgts.shape[0]):
                    if not pair_sim(C, P, e, sq, stops[si], tgts[ti], be == 1, qty, fb, fs, fst, tk, out[i]):
                        out[i, :] = np.nan
                    i += 1


def cmd_price(chunk: int = 6000):
    import r233filter as FL
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    rows = rows[(rows.year >= 2023) & (rows.m <= LAST_M) & ~((rows.is_expiry == 1) & (rows.m > LAST_EXP_M))]
    pr = pd.concat([pd.read_parquet(DA.C / "preds_wf.parquet")[["und", "day", "m", "p_big30_lgb"]],
                    pd.read_parquet(DA.C / "preds_holdout.parquet")[["und", "day", "m", "p_big30_lgb"]]])
    rows = rows.merge(pr, on=["und", "day", "m"], how="left").sort_values(["day", "und", "m"]).reset_index(drop=True)
    meta = json.load(open(RES / "models_wf.json"))["results"]
    thr = {Y: meta[str(Y)]["y_big30"]["train_quantiles_lgb"]["0.9"] for Y in (2023, 2024, 2025)}
    thr[2026] = FL.train_q(2026, "0.9")
    ai = (rows.p_big30_lgb >= rows.year.map(thr)).fillna(False).to_numpy().astype(int)
    tod = np.where(rows.m < 75, 0, np.where(rows.m < 225, 1, 2))
    und_id = rows.und.map({u: i for i, u in enumerate(DA.UNDS)}).to_numpy()
    yi = (rows.year - 2023).to_numpy()
    group = (((yi * 3 + tod) * 2 + rows.is_expiry.to_numpy().astype(int)) * 5 + und_id) * 2 + ai        # 4*3*2*5*2 = 240
    days = np.sort(rows.day.unique())
    dpos = {int(d): i for i, d in enumerate(days)}
    di = rows.day.map(dpos).to_numpy()
    NC = NPER * len(STRIKES)
    daysum, daycnt = np.zeros((NC, len(days))), np.zeros((NC, len(days)))
    g2, g1, gc, gw = (np.zeros((NC, 240)) for _ in range(4))
    paths = AG.Paths()
    n = len(rows)
    dn_all = S6.dn_of([date.fromordinal(int(d)) for d in rows.day])
    bse_all = rows.und.isin(DA.BSE).to_numpy()
    buf = np.empty((NPER, 6))
    for a in range(0, n, chunk):
        b = min(a + chunk, n)
        A = {k: np.full((b - a, NC, 4), np.nan) for k in ("1x", "2x")}
        qty = np.zeros(b - a)
        for i, r in enumerate(rows.iloc[a:b].itertuples(index=False)):
            d = int(r.day)
            k0 = paths.atm(r.und, d, int(r.m))
            Pd = DA.option_paths(r.und, d)
            ks = sorted({k for (s, k) in Pd if s == "C"})
            if k0 != k0 or len(ks) < 3:
                continue
            step = float(np.min(np.diff(ks)))
            q = DA.lot(r.und, date.fromordinal(d))
            qty[i] = q
            sq_day = AG.SQ_EXP if r.is_expiry == 1 else AG.SQ
            for si, (kc, kp) in enumerate(((k0, k0), (k0 + step, k0 - step))):
                Cc, Pc = Pd.get(("C", kc)), Pd.get(("P", kp))
                if Cc is None or Pc is None:
                    continue
                Cc, Pc = np.asarray(Cc, np.float64), np.asarray(Pc, np.float64)
                for cost in ("1x", "2x"):
                    fb, fs, fst, tk = SIM.SLIP[cost]
                    grid_sim(Cc, Pc, int(r.m) + 1, sq_day, STOPS, TGTS, CAPS, q, fb, fs, fst, tk, buf)
                    A[cost][i, si * NPER:(si + 1) * NPER] = buf[:, :4]
        dn = np.repeat(dn_all[a:b], NC)
        bse = np.repeat(bse_all[a:b], NC)
        qq = np.repeat(np.where(qty > 0, qty, 1.0), NC)
        nets = {}
        for cost in ("1x", "2x"):
            F = A[cost].reshape(-1, 4)
            ok = np.isfinite(F).all(1) & (np.repeat(qty, NC) > 0)
            net = np.full(len(F), np.nan)
            net[ok] = S6.net(F[ok, 0], F[ok, 1], qq[ok], dn[ok], bse[ok]) + S6.net(F[ok, 2], F[ok, 3], qq[ok], dn[ok], bse[ok])
            nets[cost] = net.reshape(b - a, NC)
        n2, n1 = nets["2x"], nets["1x"]
        fin = np.isfinite(n2)
        z2, z1 = np.where(fin, n2, 0.0), np.where(fin, n1, 0.0)
        for dd in np.unique(di[a:b]):
            mk = di[a:b] == dd
            daysum[:, dd] += z2[mk].sum(0)
            daycnt[:, dd] += fin[mk].sum(0)
        for gg in np.unique(group[a:b]):
            mk = group[a:b] == gg
            g2[:, gg] += z2[mk].sum(0)
            g1[:, gg] += z1[mk].sum(0)
            gc[:, gg] += fin[mk].sum(0)
            gw[:, gg] += ((n2[mk] > 0) & fin[mk]).sum(0)
        print(" priced", b, "of", n, flush=True)
    np.savez_compressed(DA.C / "legs_grid.npz", daysum=daysum, daycnt=daycnt, days=days, g2=g2, g1=g1, gc=gc, gw=gw)


def _groups():
    """Index arrays over the 240 groups: year, tod, expiry, und, ai."""
    g = np.arange(240)
    ai = g % 2
    und = (g // 2) % 5
    ex = (g // 10) % 2
    tod = (g // 20) % 3
    yr = g // 60
    return yr, tod, ex, und, ai


def cmd_run():
    z = np.load(DA.C / "legs_grid.npz")
    C = cells()
    names = [cname(c) for c in C]
    yr, tod, ex, und, ai = _groups()
    g2, g1, gc, gw, daysum, daycnt, days = z["g2"], z["g1"], z["gc"], z["gw"], z["daysum"], z["daycnt"], z["days"]

    def per(mask, arr=g2):
        return arr[:, mask].sum(1) / np.maximum(gc[:, mask].sum(1), 1)

    ymean = np.stack([per(yr == k) for k in range(4)], 1)                    # (cells, 4 years) mean 2x net per pair
    design = per(yr <= 2)
    dyear = np.array([date.fromordinal(int(d)).year for d in days])
    dmean = daysum / np.maximum(daycnt, 1)
    dsel = dyear <= 2025
    ps = np.array([RB.sign_flip_p(dmean[i, dsel & (daycnt[i] > 0)]) for i in range(len(C))])
    qs = RB.bh(ps)
    best = int(np.argmax(design))
    cb = C[best]

    def neighbours(c):
        out = []
        for key, vals in (("stop", list(STOPS)), ("tgt", list(TGTS)), ("cap", list(CAPS))):
            j = [float(v) for v in vals].index(float(c[key]))
            for jj in (j - 1, j + 1):
                if 0 <= jj < len(vals):
                    d2 = dict(c)
                    d2[key] = float(vals[jj]) if key != "cap" else int(vals[jj])
                    out.append(names.index(cname(d2)))
        return out

    nb = neighbours(cb)
    pos_year = (ymean > 0).sum(0)
    out = dict(
        cells=len(C), pairs_per_cell_by_year=[int(gc[0, yr == k].sum()) for k in range(4)],
        cells_positive_by_year={str(Y): int(pos_year[k]) for k, Y in enumerate(YEARS)},
        cells_positive_all_four_years=int((ymean > 0).all(1).sum()), cells_positive_2023_25_each=int((ymean[:, :3] > 0).all(1).sum()),
        cells_bh_q_under_0_10=int((qs < 0.10).sum()), lowest_q=float(qs.min()),
        best_and_worst_design=dict(best=names[best], best_net_per_pair=round(float(design[best]), 1),
                                   worst=names[int(np.argmin(design))], worst_net_per_pair=round(float(design.min()), 1)),
        finalist=dict(name=names[best], net_per_pair_2x={str(Y): round(float(ymean[best, k]), 1) for k, Y in enumerate(YEARS)},
                      net_per_pair_1x={str(Y): round(float(per(yr == k, g1)[best]), 1) for k, Y in enumerate(YEARS)},
                      win={str(Y): round(float(per(yr == k, gw)[best]), 4) for k, Y in enumerate(YEARS)},
                      design_net_per_pair=round(float(design[best]), 1), sign_flip_p=round(float(ps[best]), 4), bh_q=round(float(qs[best]), 4),
                      neighbours={names[j]: round(float(design[j]), 1) for j in nb},
                      slices_2x_all_years=dict(
                          time_of_day={n_: round(float(per(tod == k)[best]), 1) for k, n_ in enumerate(("09:30-10:30", "10:30-13:00", "13:00-14:45"))},
                          expiry={n_: round(float(per(ex == k)[best]), 1) for k, n_ in enumerate(("not expiry", "expiry day"))},
                          index={u: round(float(per(und == k)[best]), 1) for k, u in enumerate(DA.UNDS)},
                          ai={n_: [round(float(per(ai == k)[best]), 1), int(gc[best, ai == k].sum())] for k, n_ in enumerate(("other moments", "AI big-move top 10%"))})),
        top10_design=[dict(name=names[i], design=round(float(design[i]), 1), y2026=round(float(ymean[i, 3]), 1), q=round(float(qs[i]), 3))
                      for i in np.argsort(-design)[:10]],
        boss_pairs={})
    for s, t in ((0.05, 0.10), (0.10, 0.15), (0.05, 0.15), (0.10, 0.20)):
        for i, c in enumerate(C):
            if abs(c["stop"] - s) < 1e-9 and abs(c["tgt"] - t) < 1e-9:
                out["boss_pairs"][names[i]] = dict(net_per_pair_2x=[round(float(v), 1) for v in ymean[i]],
                                                   win=[round(float(per(yr == k, gw)[i]), 3) for k in range(4)])
    # marginal effect of each parameter (mean over cells of the all-years 2x net per pair)
    allm = per(np.ones(240, bool))
    out["by_parameter_all_years"] = {
        key: {str(v): round(float(np.mean([allm[i] for i, c in enumerate(C) if c[key] == v])), 1) for v in sorted({c[key] for c in C}, key=str)}
        for key in ("strike", "be", "cap", "stop", "tgt")}
    json.dump(out, open(RES / "legs_grid.json", "w"), indent=1, default=float)
    print(json.dumps({k: v for k, v in out.items() if k != "boss_pairs"}, indent=1, default=float))


if __name__ == "__main__":
    {"price": cmd_price, "run": cmd_run}[sys.argv[1]]()
