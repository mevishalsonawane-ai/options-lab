"""R230 paper agent (PREREG.md): buys the 1-ITM option when the models say direction AND a move beyond the implied one.

    python3 -I research/ai_trader/r230agent.py wf        # all 9 cells on 2023-2025 (walk-forward predictions)
    python3 -I research/ai_trader/r230agent.py holdout   # the walk-forward-chosen cell on 2026 (after models holdout)

Entry: p_dir30 >= 0.5 + d and p_big30 >= m -> 1-ITM CE; p_dir30 <= 0.5 - d and p_big30 >= m -> 1-ITM PE. One open trade
per index, at most 3 entries a day, entries 09:30-14:45 (none after 13:30 on the index's expiry day). Fill: the next
minute's open (r220sim.simulate: x FB plus half-spread ticks), -30% stop, out at the open of the 31st minute after the
fill, square-off 15:15 (15:05 on expiry day); dated charges (r206sim.net), 1 lot of the dated lot size, 1x and 2x.
Signal source: the index state; the option is bought by the strike rule. Paper research only. Plain-English, 9 Dec 2026.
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
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HUNT / "r220_online_backtest"))
sys.path.insert(0, str(HUNT / "r206_r52_enhance"))
sys.path.insert(0, str(HERE.parent))
import r230data as DA  # noqa: E402
import r220sim as SIM  # noqa: E402
import r206sim as S6  # noqa: E402

RES = HERE / "results"
DS = (0.04, 0.07, 0.10)
QS = ("0.7", "0.8", "0.9")
STOP_F = 0.30
HOLD = 30
SQ, SQ_EXP = 360, 350
LAST_EXPIRY_ENTRY = 255            # 13:30
MAX_DAY = 3


class Paths:
    """Option paths and ATM strike per index and session (lazy, one year in memory)."""

    def __init__(self):
        self.G = {u: dict(np.load(DA.GRID / f"{u}.npz")) for u in DA.UNDS}
        self.pos = {u: {int(d): i for i, d in enumerate(self.G[u]["days"])} for u in DA.UNDS}

    def atm(self, u, d, m) -> float:
        a = self.G[u]["atm_strike"][self.pos[u][d]]
        v = a[: m + 1][np.isfinite(a[: m + 1])]
        return float(v[-1]) if len(v) else np.nan

    def contract(self, u, d, m, side):
        k0 = self.atm(u, d, m)
        if k0 != k0:
            return None, np.nan
        P = DA.option_paths(u, d)
        ks = sorted({k for (s, k) in P if s == side})
        if len(ks) < 3:
            return None, np.nan
        step = float(np.min(np.diff(ks)))
        k = k0 - step if side == "C" else k0 + step
        return P.get((side, k)), k


def decide(pred: pd.DataFrame, d_: float, mthr: float, rows: pd.DataFrame) -> pd.DataFrame:
    """Candidate entries (before the open-trade and day limits)."""
    x = pred.merge(rows[["und", "day", "m", "is_expiry"]], on=["und", "day", "m"], how="left")
    up = (x.p_dir30_lgb >= 0.5 + d_) & (x.p_big30_lgb >= mthr)
    dn = (x.p_dir30_lgb <= 0.5 - d_) & (x.p_big30_lgb >= mthr)
    x = x[up | dn].copy()
    x["side"] = np.where(up[up | dn], "C", "P")
    x = x[~((x.is_expiry == 1) & (x.m > LAST_EXPIRY_ENTRY))]
    return x.sort_values(["day", "m", "und"])


def simulate_cands(cands: pd.DataFrame, paths: Paths, cost: str) -> pd.DataFrame:
    fb, fs, fst, tk = SIM.SLIP[cost]
    out = []
    for day, g in cands.groupby("day", sort=True):
        busy = {}
        n = 0
        for r in g.itertuples():
            if n >= MAX_DAY:
                break
            if busy.get(r.und, -1) >= r.m:
                continue
            Cp, k = paths.contract(r.und, int(day), int(r.m), r.side)
            if Cp is None:
                continue
            dd = date.fromordinal(int(day))
            qty = DA.lot(r.und, dd)
            sq_day = SQ_EXP if r.is_expiry == 1 else SQ
            e = int(r.m) + 1
            sq = min(e + HOLD, sq_day)
            E, re_, rx, ef, xr, why = SIM.simulate(np.asarray(Cp, np.float64), e, sq, -1, STOP_F, -1.0, qty, fb, fs, fst, tk)
            if ef < 0:
                continue
            n += 1
            busy[r.und] = int(xr)
            net = float(S6.net([re_], [rx], [qty], S6.dn_of([dd]), [r.und in DA.BSE])[0])
            out.append(dict(day=int(day), date=str(dd), year=dd.year, und=r.und, m=int(r.m), side=r.side, strike=k,
                            qty=qty, E=E, real_e=re_, real_x=rx, ef=int(ef), xr=int(xr), why=int(why), net=net))
    return pd.DataFrame(out)


def day_series(t: pd.DataFrame, all_days) -> pd.Series:
    s = t.groupby("day").net.sum() if len(t) else pd.Series(dtype=float)
    return s.reindex(sorted(all_days), fill_value=0.0)


def twins(t: pd.DataFrame, rows: pd.DataFrame, paths: Paths, cost: str, n: int = 200, seed: int = 7) -> list[float]:
    """Random-entry twins: each day, the same number of entries at random grid minutes, random index and side."""
    rng = np.random.default_rng(seed)
    per_day = t.groupby("day").size()
    grid = rows[rows.day.isin(per_day.index)][["und", "day", "m", "is_expiry"]]
    by_day = {d: g for d, g in grid.groupby("day")}
    tot = []
    for i in range(n):
        picks = []
        for d, k in per_day.items():
            g = by_day[d]
            s = g.iloc[rng.choice(len(g), min(len(g), 3 * k), replace=False)].copy()
            s["side"] = rng.choice(["C", "P"], len(s))
            s = s[~((s.is_expiry == 1) & (s.m > LAST_EXPIRY_ENTRY))]
            picks.append(s.head(k).assign(day=d))
        c = pd.concat(picks).sort_values(["day", "m"])
        tt = simulate_cands(c, paths, cost)
        tot.append(float(tt.net.sum()) if len(tt) else 0.0)
        if i % 20 == 0:
            print(f"  twin {i}: {tot[-1]:.0f}", flush=True)
    return tot


def main(mode: str):
    import r230models as MO
    RES.mkdir(exist_ok=True)
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    meta = json.load(open(RES / "models_wf.json"))["results"]
    paths = Paths()
    if mode == "wf":
        pred = pd.read_parquet(DA.C / "preds_wf.parquet")
        cells = {}
        for Y in MO.WF_YEARS:
            qd = meta[str(Y)]["y_big30"]["train_quantiles_lgb"]
            py = pred[pred.year == Y]
            days_y = rows[rows.year == Y].day.unique()
            for d_ in DS:
                for q in QS:
                    c = decide(py, d_, qd[q], rows)
                    for cost in ("1x", "2x"):
                        t = simulate_cands(c, paths, cost)
                        key = f"d{d_}_q{q}"
                        t.assign(cell=key, cost=cost).to_parquet(DA.C / f"agent_{Y}_{key}_{cost}.parquet") if len(t) else None
                        s = day_series(t, days_y)
                        cells.setdefault(key, {}).setdefault(str(Y), {})[cost] = dict(
                            trades=int(len(t)), net=round(float(t.net.sum()) if len(t) else 0.0),
                            win=round(float((t.net > 0).mean()), 4) if len(t) else None, days=int(len(s)))
                    print(Y, key, cells[key][str(Y)], flush=True)
        json.dump(cells, open(RES / "agent_cells_wf.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
