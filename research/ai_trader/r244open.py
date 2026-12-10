"""R244 (PREREG_OPEN.md): R52 (open outside value) traded less and cheaper - breadth, gap, hold, debit spread, monthly expiry.

    python3 -I research/ai_trader/r244open.py      # -> results/open.json

R52 is R242's rebuild (not the app's walk). Signal source: the index (the previous session's value area and the first
5-minute close); options by the strike rule. Paper research only. Plain-English notes, 10 Dec 2026.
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
import r242arms as AR  # noqa: E402

DA, AG, SIM, S6, RB = AR.DA, AR.AG, AR.SIM, AR.S6, AR.RB
RES = HERE / "results"
ALL_YEARS = (2021, 2022, 2023, 2024, 2025, 2026)
JUDGED = (2023, 2024, 2025, 2026)
STOP, HOLD, E, DM = 0.30, 90, 5, 4
SPREAD_STOP, WING = 0.70, 3
_r2, _ticks, _vol5, TICK = SIM._r2, SIM._ticks, SIM._vol5, SIM.TICK


@njit(cache=True)
def spread_sim(L, S, e, sq, keep, qty, fb, fs, fst, tk, out):
    """A debit spread: long L, short S (each (5, N)). Fill at the first row in e..e+2 where both open. Out when the
    spread's value on a minute close is <= keep x the debit (sold at the next minute's open), else at row sq.
    out = long entry, long exit, short entry (sold), short exit (bought back), exit row, reason (1 stop, 5 time)."""
    n = L.shape[1]
    ef = -1
    for j in range(e, min(e + 3, sq)):
        if L[0, j] == L[0, j] and S[0, j] == S[0, j] and L[0, j] > 0 and S[0, j] > 0:
            ef = j
            break
    if ef < 0:
        return False
    d0 = L[0, ef] - S[0, ef]
    if d0 <= 0:
        return False
    le = _r2(L[0, ef] * fb) + tk * _ticks(_vol5(L[4], ef - 1, qty)) * TICK
    se = max(_r2(S[0, ef] * fs) - tk * _ticks(_vol5(S[4], ef - 1, qty)) * TICK, 0.0)
    cl, cs = L[0, ef], S[0, ef]
    xr, why = sq, 5.0
    for m in range(ef, sq):
        if L[3, m] == L[3, m]:
            cl = L[3, m]
        if S[3, m] == S[3, m]:
            cs = S[3, m]
        if cl - cs <= keep * d0 and m + 1 < n:
            xr, why = m + 1, 1.0
            break
    xl, xs = np.nan, np.nan
    for j in range(xr, min(xr + 4, n)):
        if xl != xl and L[0, j] == L[0, j]:
            xl = L[0, j]
        if xs != xs and S[0, j] == S[0, j]:
            xs = S[0, j]
    if xl != xl:
        xl = cl
    if xs != xs:
        xs = cs
    mult = 2.0 if why == 1.0 else 1.0
    f_sell = fst if why == 1.0 else fs
    lx = max(_r2(xl * f_sell) - mult * tk * _ticks(_vol5(L[4], xr - 1, qty)) * TICK, 0.0)
    sx = _r2(xs * fb) + mult * tk * _ticks(_vol5(S[4], xr - 1, qty)) * TICK
    out[0], out[1], out[2], out[3], out[4], out[5] = le, lx, se, sx, xr, why
    return True


def build(paths, exp) -> pd.DataFrame:
    sig = AR.r52_signals(paths.G, years=ALL_YEARS)
    cnt = sig.groupby(["day", "side"]).size().to_dict()
    rows, buf = [], np.empty(6)
    for r in sig.sort_values(["day", "und"]).itertuples():
        u, d = r.und, int(r.day)
        if d not in paths.pos[u] or not paths.G[u]["hasopt"][paths.pos[u][d]] or exp.get((u, d), 0) == 1:
            continue
        i = paths.pos[u][d]
        g = paths.G[u]
        Cp, k_itm = paths.contract(u, d, DM, r.side)
        if Cp is None:
            continue
        Cp = np.asarray(Cp, np.float64)
        dd = date.fromordinal(d)
        qty = DA.lot(u, dd)
        o_ok = np.isfinite(g["open"][i])
        pc = g["close"][i - 1][np.isfinite(g["close"][i - 1])]
        op = g["open"][i][o_ok][0]
        gapdir = bool(len(pc)) and ((op > pc[-1]) if r.side == "C" else (op < pc[-1]))
        k0 = paths.atm(u, d, DM)
        Pd = DA.option_paths(u, d)
        ks = sorted({k for (s_, k) in Pd if s_ == r.side})
        step = float(np.min(np.diff(ks))) if len(ks) >= 3 else np.nan
        short = Pd.get((r.side, k0 + WING * step if r.side == "C" else k0 - WING * step)) if step == step else None
        mon = None
        if u in ("NIFTY", "SENSEX"):
            Pm = DA.option_paths(u, d, "MONTH")
            km = sorted({k for (s_, k) in Pm if s_ == r.side})
            cand = [k for k in km if k < k0] if r.side == "C" else [k for k in km if k > k0]
            if cand:
                mon = Pm.get((r.side, max(cand) if r.side == "C" else min(cand)))
        rec = dict(und=u, day=d, year=dd.year, side=r.side, breadth3=cnt[(d, r.side)] >= 3, gapdir=gapdir, qty=qty, bse=u in DA.BSE)
        for cost in ("1x", "2x"):
            fb, fs, fst, tk = SIM.SLIP[cost]
            c = cost[0]
            a = SIM.simulate(Cp, E, min(E + HOLD, AG.SQ), -1, STOP, -1.0, qty, fb, fs, fst, tk)
            b = SIM.simulate(Cp, E, AG.SQ, -1, STOP, -1.0, qty, fb, fs, fst, tk)
            rec[f"base_re{c}"], rec[f"base_rx{c}"] = (a[1], a[2]) if a[3] >= 0 else (np.nan, np.nan)
            rec[f"hold_re{c}"], rec[f"hold_rx{c}"] = (b[1], b[2]) if b[3] >= 0 else (np.nan, np.nan)
            rec[f"sp_le{c}"] = rec[f"sp_lx{c}"] = rec[f"sp_se{c}"] = rec[f"sp_sx{c}"] = np.nan
            if short is not None and spread_sim(Cp, np.asarray(short, np.float64), E, min(E + HOLD, AG.SQ), SPREAD_STOP, qty, fb, fs, fst, tk, buf):
                rec[f"sp_le{c}"], rec[f"sp_lx{c}"], rec[f"sp_se{c}"], rec[f"sp_sx{c}"] = buf[0], buf[1], buf[2], buf[3]
            rec[f"mon_re{c}"] = rec[f"mon_rx{c}"] = np.nan
            if mon is not None:
                m_ = SIM.simulate(np.asarray(mon, np.float64), E, min(E + HOLD, AG.SQ), -1, STOP, -1.0, qty, fb, fs, fst, tk)
                if m_[3] >= 0:
                    rec[f"mon_re{c}"], rec[f"mon_rx{c}"] = m_[1], m_[2]
        rows.append(rec)
    T = pd.DataFrame(rows)
    dn = S6.dn_of([date.fromordinal(int(d)) for d in T.day])
    q, bse = T.qty.to_numpy(), T.bse.to_numpy()

    def net(e_, x_):
        ok = np.isfinite(e_) & np.isfinite(x_)
        out = np.full(len(T), np.nan)
        out[ok] = S6.net(e_[ok], x_[ok], q[ok], dn[ok], bse[ok])
        return out

    for c in ("1", "2"):
        T[f"BASE|{c}"] = net(T[f"base_re{c}"].to_numpy(), T[f"base_rx{c}"].to_numpy())
        T[f"HOLD|{c}"] = net(T[f"hold_re{c}"].to_numpy(), T[f"hold_rx{c}"].to_numpy())
        T[f"SPREAD|{c}"] = net(T[f"sp_le{c}"].to_numpy(), T[f"sp_lx{c}"].to_numpy()) + net(T[f"sp_sx{c}"].to_numpy(), T[f"sp_se{c}"].to_numpy())
        T[f"MONTH|{c}"] = net(T[f"mon_re{c}"].to_numpy(), T[f"mon_rx{c}"].to_numpy())
        T[f"BREADTH3|{c}"] = np.where(T.breadth3, T[f"BASE|{c}"], np.nan)
        T[f"GAPDIR|{c}"] = np.where(T.gapdir, T[f"BASE|{c}"], np.nan)
        T[f"BASE_NS|{c}"] = np.where(np.isfinite(T[f"MONTH|{c}"]), T[f"BASE|{c}"], np.nan)      # BASE on MONTH's own signals
    return T


def run():
    paths = AG.Paths()
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "year", "is_expiry"])
    exp = {(u, int(d)): int(e) for u, d, e in rows.groupby(["und", "day"]).is_expiry.max().reset_index().itertuples(index=False)}
    T = build(paths, exp)
    T.to_parquet(DA.C / "open_trades.parquet")
    alld = np.sort(np.unique(np.concatenate([g["days"][g["hasopt"]] for g in paths.G.values()])))
    dy = np.array([date.fromordinal(int(d)).year for d in alld])
    jd = alld[np.isin(dy, JUDGED)]
    names = ("BASE", "BREADTH3", "GAPDIR", "HOLD", "SPREAD", "MONTH", "BASE_NS")
    out, ps, keys = {}, [], []
    for nm in names:
        n2, n1 = T[f"{nm}|2"], T[f"{nm}|1"]
        ok = n2.notna()
        cell = {"by_year": {str(Y): dict(trades=int((ok & (T.year == Y)).sum()), win=round(float((n2[T.year == Y] > 0).sum() / max((ok & (T.year == Y)).sum(), 1)), 4),
                                         net2=round(float(n2[T.year == Y].sum())), net1=round(float(n1[T.year == Y].sum()))) for Y in ALL_YEARS}}
        j = ok & T.year.isin(JUDGED)
        s = pd.Series(n2[j].to_numpy(), index=T.day[j].to_numpy()).groupby(level=0).sum().reindex(jd, fill_value=0.0)
        st = RB.stats(n2[j].to_numpy(), T.day[j].to_numpy())
        cell["judged_2023_26"] = dict(trades=int(j.sum()), win=round(float((n2[j] > 0).mean()), 4), net2=round(float(n2[j].sum())), net1=round(float(n1[j].sum())),
                                      net_per_trade=round(float(n2[j].mean()), 1), max_dd=st["max_dd"], worst_day=st["worst_day"], pf=st["pf"])
        cell["sign_flip_p"] = RB.sign_flip_p(s.to_numpy())
        cell["mc"] = RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0)
        allj = ok
        cell["all_years"] = dict(trades=int(allj.sum()), net2=round(float(n2[allj].sum())), net1=round(float(n1[allj].sum())), win=round(float((n2[allj] > 0).mean()), 4))
        out[nm] = cell
        if nm not in ("BASE", "BASE_NS"):
            ps.append(cell["sign_flip_p"])
            keys.append(nm)
    for nm, q in zip(keys, RB.bh(ps)):
        c = out[nm]
        b = out["BASE_NS" if nm == "MONTH" else "BASE"]
        c["bh_q"] = round(float(q), 4)
        c["positive_each_judged_year"] = bool(all(c["by_year"][str(Y)]["net2"] > 0 for Y in JUDGED))
        above = {str(Y): bool(c["by_year"][str(Y)]["net2"] > b["by_year"][str(Y)]["net2"]) for Y in JUDGED}
        c["above_base"] = above
        c["improvement"] = bool(c["positive_each_judged_year"] and above["2024"] and sum(above[str(Y)] for Y in (2023, 2025, 2026)) >= 2 and q < 0.10)
    out["by_index_BASE_2x"] = {u: {str(Y): round(float(T["BASE|2"][(T.und == u) & (T.year == Y)].sum())) for Y in ALL_YEARS} for u in DA.UNDS}
    json.dump(out, open(RES / "open.json", "w"), indent=1, default=float)
    for nm in names:
        c = out[nm]
        print(nm, {y: (v["trades"], v["win"], v["net2"]) for y, v in c["by_year"].items()}, "| 23-26", c["judged_2023_26"], "p", round(c["sign_flip_p"], 4),
              "q", c.get("bh_q"), "ruin", c["mc"]["p_hit_floor"], "IMPROVES" if c.get("improvement") else "", flush=True)
    print(out["by_index_BASE_2x"])


if __name__ == "__main__":
    run()
