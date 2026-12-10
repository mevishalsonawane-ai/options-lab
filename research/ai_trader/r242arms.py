"""R242 (PREREG_ARMS.md): Boss's stop / target pairs, one-sided and as a CE + PE pair, at R51 / R52 / R72 signals.

    python3 -I research/ai_trader/r242arms.py      # -> results/arms_pairs.json

The arms are rebuilt from their written rules (R51 / R72 as R233; R52 from h37's value-area code), not the app's walk.
Signal source: the index; options by the strike rule (1-ITM one-sided; ATM for the pair). Paper research only.
Plain-English notes, 10 Dec 2026.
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
sys.path.insert(0, str(HERE.parent / "hunt" / "h37"))
import r233filter as FL  # noqa: E402
import r241grid as GR  # noqa: E402
import sigs as H37  # noqa: E402

DA, AG, SIM, S6, RB = FL.DA, FL.AG, FL.SIM, FL.S6, FL.RB
RES = HERE / "results"
YEARS = (2023, 2024, 2025, 2026)
PAIRS = ((0.05, 0.10), (0.10, 0.15), (0.05, 0.15), (0.10, 0.20))
BASE = {"R51": (0.15, 0.30, 30), "R72": (0.15, 0.30, 30), "R52": (0.30, -1.0, 90)}
CAP = 30


def r52_signals(G_all: dict, years=YEARS) -> pd.DataFrame:
    """Open outside the previous session's TPO value area, confirmed by the first 5-minute bar's close; decision 09:19."""
    rows = []
    for u in DA.UNDS:
        g = G_all[u]
        lev = H37.profile_levels(g["high"], g["low"], g["close"])
        for d in range(1, len(g["days"])):
            poc, vah, val = lev[d - 1]
            if not (poc == poc):
                continue
            o, c = g["open"][d], g["close"][d]
            ok = np.isfinite(o)
            c5 = c[:5][np.isfinite(c[:5])]
            if not ok.any() or not len(c5):
                continue
            op, cl = o[ok][0], c5[-1]
            side = "C" if (op > vah and cl > vah) else ("P" if (op < val and cl < val) else "")
            if side:
                rows.append(dict(arm="R52", und=u, day=int(g["days"][d]), b=0, side=side, dm=4, e=5))
    s = pd.DataFrame(rows)
    s["year"] = [date.fromordinal(int(v)).year for v in s.day]
    return s[s.year.isin(years)]


def base_walk(sig: pd.DataFrame, exp: dict, paths) -> list[dict]:
    """The arm's BASE trades at 2x occupancy (one open trade per arm and index); each keeps what the variants need."""
    fb, fs, fst, tk = SIM.SLIP["2x"]
    out, busy = [], {}
    for r in sig.sort_values(["day", "e", "arm", "und"]).itertuples():
        key = (r.arm, r.und)
        d = int(r.day)
        if busy.get(key, (-1, -1)) >= (d, r.dm) or d not in paths.pos[r.und]:
            continue
        is_exp = exp.get((r.und, d), 0) == 1
        if r.arm == "R52" and is_exp:
            continue
        Cp, _ = paths.contract(r.und, d, int(r.dm), r.side)
        if Cp is None:
            continue
        sq_day = AG.SQ_EXP if is_exp else AG.SQ
        if r.e >= sq_day:
            continue
        s, t, hold = BASE[r.arm]
        Cp = np.asarray(Cp, np.float64)
        dd = date.fromordinal(d)
        qty = DA.lot(r.und, dd)
        a = SIM.simulate(Cp, int(r.e), min(int(r.e) + hold, sq_day), -1, s, t, qty, fb, fs, fst, tk)
        if a[3] < 0:
            continue
        busy[key] = (d, int(a[4]))
        k0 = paths.atm(r.und, d, int(r.dm))
        Pd = DA.option_paths(r.und, d)
        out.append(dict(arm=r.arm, und=r.und, day=d, year=dd.year, e=int(r.e), sq_day=sq_day, qty=qty, one=Cp,
                        cc=Pd.get(("C", k0)), pp=Pd.get(("P", k0))))
    return out


def price_variants(trades: list[dict]) -> pd.DataFrame:
    n = len(trades)
    cols = {}
    buf = np.empty(6)
    for cost in ("1x", "2x"):
        fb, fs, fst, tk = SIM.SLIP[cost]
        names = ["BASE"] + [f"ONE_{int(s * 100)}_{int(t * 100)}" for s, t in PAIRS] + [f"BOTH_{int(s * 100)}_{int(t * 100)}" for s, t in PAIRS]
        A = {nm: np.full((n, 4), np.nan) for nm in names}
        for i, tr in enumerate(trades):
            e, sqd, q = tr["e"], tr["sq_day"], tr["qty"]
            s, t, hold = BASE[tr["arm"]]
            a = SIM.simulate(tr["one"], e, min(e + hold, sqd), -1, s, t, q, fb, fs, fst, tk)
            if a[3] >= 0:
                A["BASE"][i, :2] = a[1], a[2]
            for s, t in PAIRS:
                a = SIM.simulate(tr["one"], e, min(e + CAP, sqd), -1, s, t, q, fb, fs, fst, tk)
                if a[3] >= 0:
                    A[f"ONE_{int(s * 100)}_{int(t * 100)}"][i, :2] = a[1], a[2]
                if tr["cc"] is not None and tr["pp"] is not None:
                    if GR.pair_sim(np.asarray(tr["cc"], np.float64), np.asarray(tr["pp"], np.float64), e, min(e + CAP, sqd), s, t, False, q,
                                   fb, fs, fst, tk, buf):
                        A[f"BOTH_{int(s * 100)}_{int(t * 100)}"][i] = buf[:4]
        qty = np.array([tr["qty"] for tr in trades])
        dn = S6.dn_of([date.fromordinal(tr["day"]) for tr in trades])
        bse = np.array([tr["und"] in DA.BSE for tr in trades])
        for nm in names:
            a = A[nm]
            ok = np.isfinite(a[:, 0]) & np.isfinite(a[:, 1])
            net = np.full(n, np.nan)
            net[ok] = S6.net(a[ok, 0], a[ok, 1], qty[ok], dn[ok], bse[ok])
            if nm.startswith("BOTH"):
                ok2 = ok & np.isfinite(a[:, 2]) & np.isfinite(a[:, 3])
                net2 = np.full(n, np.nan)
                net2[ok2] = net[ok2] + S6.net(a[ok2, 2], a[ok2, 3], qty[ok2], dn[ok2], bse[ok2])
                net = net2
            cols[f"{nm}|{cost}"] = net
    df = pd.DataFrame(cols)
    for k in ("arm", "und", "day", "year"):
        df[k] = [tr[k] for tr in trades]
    return df


def run():
    paths = AG.Paths()
    exp = {}
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "year", "is_expiry"])
    for u, d, e in rows.groupby(["und", "day"]).is_expiry.max().reset_index().itertuples(index=False):
        exp[(u, int(d))] = int(e)
    sig = pd.concat([FL.signals(paths.G), r52_signals(paths.G)], ignore_index=True)
    sig = sig[[int(d) in paths.pos[u] and bool(paths.G[u]["hasopt"][paths.pos[u][int(d)]]) for u, d in zip(sig.und, sig.day)]]
    trades = base_walk(sig, exp, paths)
    print(len(sig), "signals,", len(trades), "base trades", flush=True)
    T = price_variants(trades)
    T.drop(columns=[]).to_parquet(DA.C / "arms_pairs_trades.parquet")
    yd = {Y: np.sort(rows.day[rows.year == Y].unique()) for Y in YEARS}
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    names = [c.split("|")[0] for c in T.columns if c.endswith("|2x")]
    out, ps, keys = {}, [], []
    for arm in ("R51", "R52", "R72"):
        g = T[T.arm == arm]
        out[arm] = {}
        for nm in names:
            n2, n1 = g[f"{nm}|2x"], g[f"{nm}|1x"]
            cell = {str(Y): dict(trades=int(n2[g.year == Y].notna().sum()), win=round(float((n2[g.year == Y] > 0).sum() / max(n2[g.year == Y].notna().sum(), 1)), 4),
                                 net2=round(float(n2[g.year == Y].sum())), net1=round(float(n1[g.year == Y].sum()))) for Y in YEARS}
            sel = g.year.isin([2024, 2025, 2026])
            s = pd.Series(n2[sel].fillna(0.0).to_numpy(), index=g.day[sel].to_numpy()).groupby(level=0).sum().reindex(alld, fill_value=0.0)
            cell["sign_flip_p"] = RB.sign_flip_p(s.to_numpy())
            out[arm][nm] = cell
            if nm != "BASE":
                ps.append(cell["sign_flip_p"])
                keys.append((arm, nm))
    for (arm, nm), q in zip(keys, RB.bh(ps)):
        c, b = out[arm][nm], out[arm]["BASE"]
        c["bh_q"] = round(float(q), 4)
        c["beats_base_each_year"] = bool(all(c[str(Y)]["net2"] > b[str(Y)]["net2"] for Y in (2024, 2025, 2026)))
        c["positive_each_year"] = bool(all(c[str(Y)]["net2"] > 0 for Y in (2024, 2025, 2026)))
        c["passes"] = bool(c["positive_each_year"] and c["beats_base_each_year"] and q < 0.10)
    json.dump(out, open(RES / "arms_pairs.json", "w"), indent=1, default=float)
    for arm in out:
        for nm, c in out[arm].items():
            print(arm, nm, {y: (c[y]["trades"], c[y]["win"], c[y]["net2"]) for y in map(str, YEARS)}, round(c["sign_flip_p"], 3),
                  c.get("bh_q"), c.get("passes"), flush=True)


if __name__ == "__main__":
    run()
