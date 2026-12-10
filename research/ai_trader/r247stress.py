"""R247 (PREREG_ENH2.md): stress tests of R246 and seven exit / size / risk candidates on its picks.

    python3 -I research/ai_trader/r247stress.py seeds    # S4: walk-forward with seeds 4-6 -> results/enh_seeds.json (slow)
    python3 -I research/ai_trader/r247stress.py run      # S1-S3, S5, E1-E7 -> results/enh_stress.json

R246's model, inputs and rule are untouched: its scored proposals are read from ~/.cache/iraalgo/ai/enh_scored_*.parquet.
Signal source: the index; the option is bought by the strike rule. Paper research only. Plain-English, 10 Dec 2026.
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
import r235meta as ME  # noqa: E402
import r246enh as EN  # noqa: E402

DA, AG, SIM, S6, RB = ME.DA, ME.AG, ME.SIM, ME.S6, ME.RB
RES = HERE / "results"
SLIP3 = (1.0015, 0.9985, 0.997, 3.0)
BASE = (0.15, 0.30, 30)
WF, LO = (2023, 2024, 2025, 2026), (2021, 2022, 2023, 2024, 2025, 2026)
_r2, _ticks, _vol5, TICK = SIM._r2, SIM._ticks, SIM._vol5, SIM.TICK


@njit(cache=True)
def be_sim(C, e, sq, stop_f, tgt_f, arm, qty, fb, fs, fst, tk):
    """r220sim.simulate with a breakeven rule: once a minute's high reaches the fill x (1 + arm), the stop is the fill
    from the NEXT minute. arm < 0 switches it off (then it equals simulate). Returns real entry, real exit, fill row,
    exit row, reason."""
    o, h, l, c, v = C[0], C[1], C[2], C[3], C[4]
    n = o.shape[0]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if o[j] == o[j] and o[j] > 0:
            ef = j
            break
    if ef < 0:
        return np.nan, np.nan, -1, -1, 0
    E = o[ef]
    re_ = _r2(E * fb) + tk * _ticks(_vol5(v, ef - 1, qty)) * TICK
    stop = E * (1.0 - stop_f)
    tgt = E * (1.0 + tgt_f) if tgt_f >= 0 else 1e18
    last = E
    for m in range(ef, sq):
        if not (l[m] == l[m]):
            continue
        if stop > 0 and l[m] <= stop:
            px = o[m] if (o[m] == o[m] and o[m] < stop) else stop
            return re_, max(_r2(px * fst) - 2.0 * tk * _ticks(_vol5(v, m - 1, qty)) * TICK, 0.0), ef, m, 1
        if h[m] >= tgt:
            return re_, tgt, ef, m, 3
        if arm >= 0 and h[m] >= E * (1.0 + arm) and E > stop:
            stop = E
        last = c[m]
    px = o[sq] if (sq < n and o[sq] == o[sq]) else np.nan
    why = 5
    if not (px == px):
        for j in range(sq + 1, min(sq + 4, n)):
            if o[j] == o[j]:
                px = o[j]
                break
    if not (px == px):
        px, why = last, 7
    return re_, max(_r2(px * fs) - tk * _ticks(_vol5(v, sq - 1, qty)) * TICK, 0.0), ef, sq, why


def attach(picks: dict, paths, exp) -> dict:
    """Each pick's option path, lot and square-off row, read once (year by year, so the option cache is not thrashed)."""
    out = {}
    for k in sorted(picks, key=lambda kk: (kk[1], kk[0])):
        rows = []
        for r in picks[k].itertuples():
            d = int(r.day)
            Cp, _ = paths.contract(r.und, d, int(r.dm), "C" if r.side > 0 else "P")
            rows.append((None if Cp is None else np.asarray(Cp, np.float64), DA.lot(r.und, date.fromordinal(d)),
                         AG.SQ_EXP if exp.get((r.und, d), 0) == 1 else AG.SQ))
        out[k] = rows
    return out


def reprice(P: pd.DataFrame, att: list, stop, tgt, hold, slip, delay=0, arm=-1.0, lots=None) -> np.ndarray:
    """Nets of the picks P (with their attached paths) under one exit / cost setting (NaN where there is no fill)."""
    fb, fs, fst, tk = slip
    re_, rx = np.full(len(P), np.nan), np.full(len(P), np.nan)
    qty = np.zeros(len(P))
    for i, (r, (Cp, q, sq_day)) in enumerate(zip(P.itertuples(), att)):
        e = int(r.dm) + 1 + delay
        if Cp is None or e >= sq_day:
            continue
        qty[i] = q
        a = be_sim(Cp, e, min(e + hold, sq_day), stop, tgt, arm, q, fb, fs, fst, tk)
        if a[2] >= 0:
            re_[i], rx[i] = a[0], a[1]
    ok = np.isfinite(re_) & np.isfinite(rx)
    net = np.full(len(P), np.nan)
    dn = S6.dn_of([date.fromordinal(int(d)) for d in P.day])
    bse = P.und.isin(DA.BSE).to_numpy()
    ll = np.ones(len(P)) if lots is None else np.asarray(lots, float)
    net[ok] = S6.net(re_[ok], rx[ok], qty[ok], dn[ok], bse[ok], lots=ll[ok])
    return net


def agent(t: pd.DataFrame, thr: float, max_day: int = 3, day_stop: float | None = None) -> pd.DataFrame:
    """R235's agent with two options: the day cap, and no new trade once today's CLOSED trades have lost day_stop."""
    take = []
    for _, g in t.groupby("day", sort=True):
        busy, n, done = {}, 0, []
        for r in g.itertuples():
            if n >= max_day:
                break
            if r.score < thr or busy.get(r.und, -1) >= r.dm:
                continue
            if day_stop is not None and sum(x for xr, x in done if xr <= r.dm) <= -day_stop:
                continue
            busy[r.und] = r.xr
            done.append((r.xr, r.net2))
            n += 1
            take.append(r.Index)
    return t.loc[take]


def load(kind: str, Y: int) -> pd.DataFrame:
    t = pd.read_parquet(DA.C / f"enh_scored_{kind}_{Y}.parquet")
    return t.sort_values(["day", "dm", "score"], ascending=[True, True, False]).reset_index(drop=True)


def cmd_seeds():
    EN.SEEDS = (4, 5, 6)
    X, cols = EN.build()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    out = {}
    for Y in WF:
        tr, te = ME.train_split(X, Y, days_all)
        s_tr, s_te = EN.blend(tr, te, cols)
        ts = te.assign(score=s_te).sort_values(["day", "dm", "score"], ascending=[True, True, False])
        a = ME.agent(ts, float(np.quantile(s_tr, EN.TOP)))
        out[str(Y)] = EN.summarise(a, days_all[dy == Y])
        print("seeds 4-6", Y, out[str(Y)], flush=True)
    json.dump(out, open(RES / "enh_seeds.json", "w"), indent=1)


def cmd_run():
    paths = AG.Paths()
    exp = ME.expiry_map()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in LO}
    S = {("wf", Y): load("walk_forward", Y) for Y in WF}
    S.update({("lo", Y): load("leave_one_year_out", Y) for Y in LO})
    picks = {k: agent(t, float(t.thr.iloc[0])) for k, t in S.items()}
    slip2 = SIM.SLIP["2x"]
    att = attach(picks, paths, exp)
    print("paths attached", flush=True)
    par = {k: reprice(p, att[k], *BASE, slip2) for k, p in picks.items()}
    worst = max(float(np.nanmax(np.abs(par[k] - picks[k].net2.to_numpy()))) for k in picks)
    assert worst < 0.01, f"re-pricing does not reproduce R246's nets (max diff {worst})"
    print("parity with R246's nets: max difference Rs", round(worst, 4), flush=True)

    def table(nets: dict) -> dict:
        return {"walk_forward": {str(Y): round(float(np.nansum(nets[("wf", Y)]))) for Y in WF},
                "leave_one_year_out": {str(Y): round(float(np.nansum(nets[("lo", Y)]))) for Y in LO}}

    def series(nets_wf: dict, pk: dict) -> pd.Series:
        alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
        d = np.concatenate([pk[("wf", Y)].day.to_numpy() for Y in (2024, 2025, 2026)])
        v = np.concatenate([np.nan_to_num(nets_wf[("wf", Y)]) for Y in (2024, 2025, 2026)])
        return pd.Series(v, index=d).groupby(level=0).sum().reindex(alld, fill_value=0.0)

    base = {k: p.net2.to_numpy() for k, p in picks.items()}
    bs = series(base, picks)
    out = {"R246": {**table(base), "max_dd_2024_26": round(RB.max_drawdown(bs.to_numpy())), "net_2024_26": round(float(bs.sum()))}, "stress": {}, "enhance": {}}
    # ---- A. stress
    for nm, kw in (("S1_costs_x3", dict(slip=SLIP3)), ("S2_late_fill", dict(slip=slip2, delay=1)), ("S3_both", dict(slip=SLIP3, delay=1))):
        nets = {k: reprice(p, att[k], *BASE, kw["slip"], delay=kw.get("delay", 0)) for k, p in picks.items()}
        t = table(nets)
        s = series(nets, picks)
        t.update(net_2024_26=round(float(s.sum())), max_dd_2024_26=round(RB.max_drawdown(s.to_numpy())), sign_flip_p=round(RB.sign_flip_p(s.to_numpy()), 4),
                 survives=bool(all(t["walk_forward"][str(Y)] > 0 for Y in (2024, 2025, 2026)) and t["leave_one_year_out"]["2021"] > 0 and t["leave_one_year_out"]["2022"] > 0))
        out["stress"][nm] = t
        print(nm, t, flush=True)
    nobb = {k: np.where(p.strat.to_numpy() == "BB", 0.0, p.net2.to_numpy()) for k, p in picks.items()}
    t = table(nobb)
    t.update(trades_2024_26=int(sum((picks[("wf", Y)].strat != "BB").sum() for Y in (2024, 2025, 2026))),
             survives=bool(all(t["walk_forward"][str(Y)] > 0 for Y in (2024, 2025, 2026))))
    out["stress"]["S5_without_BB"] = t
    print("S5_without_BB", t, flush=True)
    # ---- B. enhancement candidates
    cand = {}
    for nm, (st, tg, hd, arm) in (("E1_20_40_60", (0.20, 0.40, 60, -1.0)), ("E2_15_none_60", (0.15, -1.0, 60, -1.0)), ("E3_15_30_60", (0.15, 0.30, 60, -1.0)),
                                 ("E4_breakeven_at_15", (0.15, 0.30, 30, 0.15))):
        cand[nm] = ({k: reprice(p, att[k], st, tg, hd, slip2, arm=arm) for k, p in picks.items()}, picks)
    lots = {k: np.where(p.score.to_numpy() >= p.q975.to_numpy(), 2.0, 1.0) for k, p in picks.items()}
    cand["E5_two_lots_top_2.5pct"] = ({k: reprice(p, att[k], *BASE, slip2, lots=lots[k]) for k, p in picks.items()}, picks)
    for nm, kw in (("E6_max_5_a_day", dict(max_day=5)), ("E7_day_stop_3000", dict(day_stop=3000.0))):
        pk = {k: agent(t, float(t.thr.iloc[0]), **kw) for k, t in S.items()}
        cand[nm] = ({k: p.net2.to_numpy() for k, p in pk.items()}, pk)
    ps, names = [], []
    for nm, (nets, pk) in cand.items():
        t = table(nets)
        s = series(nets, pk)
        diff = (s - bs).to_numpy()
        t.update(trades_2024_26=int(sum(len(pk[("wf", Y)]) for Y in (2024, 2025, 2026))), net_2024_26=round(float(s.sum())),
                 max_dd_2024_26=round(RB.max_drawdown(s.to_numpy())), p_better_than_R246=round(RB.sign_flip_p(diff), 4),
                 wf_years_better=int(sum(t["walk_forward"][str(Y)] > out["R246"]["walk_forward"][str(Y)] for Y in (2024, 2025, 2026))),
                 lo_years_better=int(sum(t["leave_one_year_out"][str(Y)] > out["R246"]["leave_one_year_out"][str(Y)] for Y in LO)))
        out["enhance"][nm] = t
        ps.append(t["p_better_than_R246"])
        names.append(nm)
    for nm, q in zip(names, RB.bh(ps)):
        t = out["enhance"][nm]
        t["bh_q"] = round(float(q), 4)
        t["is_enhancement"] = bool(t["wf_years_better"] == 3 and t["lo_years_better"] >= 5 and t["max_dd_2024_26"] <= 1.25 * out["R246"]["max_dd_2024_26"] and q < 0.10)
        print(nm, t, flush=True)
    json.dump(out, open(RES / "enh_stress.json", "w"), indent=1, default=float)
    print("R246", out["R246"])


if __name__ == "__main__":
    {"seeds": cmd_seeds, "run": cmd_run}[sys.argv[1]]()
