"""R233 (PREREG_FILTER.md): R230's big-move forecast as a skip filter on R72 breadth Donchian and R51 Donchian 20, both
rebuilt from their written rules on the R230 grids (not the app's exact walk - stated).

    python3 -I research/ai_trader/r233filter.py      # -> results/filter.json

A skipped trade holds its place (the arm's next signal on that index waits as if the trade were taken), as the app's
picker skips do, so the filtered trades are a subset of the unfiltered ones. Signal source: the index; the option is
bought by the strike rule. Paper research only. Plain-English notes, 9 Dec 2026.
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
import r231scalp as SC  # noqa: E402

DA, AG, SIM, S6, RB = SC.DA, SC.AG, SC.SIM, SC.S6, SC.RB
RES = HERE / "results"
YEARS = (2023, 2024, 2025, 2026)
QS = ("0.3", "0.5")
R72_TRADED = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
NB = 75
LOOK = 20
WARM = 100
FIRST_E, LAST_E = 5, 355          # 09:20 .. 15:10 entry minutes
STOP_F, TGT_F, HOLD = 0.15, 0.30, 30


def bars5(G: dict):
    """Continuous 5-minute bars per index: arrays over (day, bar) flattened, with day ordinal, bar index, h, l, c."""
    o, h, l, c = (G[k].reshape(len(G["days"]), NB, 5) for k in ("open", "high", "low", "close"))
    hh = np.nanmax(np.where(np.isfinite(h), h, -np.inf), 2)
    ll = np.nanmin(np.where(np.isfinite(l), l, np.inf), 2)
    cc = np.full(hh.shape, np.nan)
    for j in range(5):                                  # the last printed close of the bar
        cc = np.where(np.isfinite(c[:, :, j]), c[:, :, j], cc)
    ok = np.isfinite(cc)
    d = np.repeat(G["days"][:, None], NB, 1)
    b = np.repeat(np.arange(NB)[None, :], len(G["days"]), 0)
    return d[ok], b[ok], hh[ok], ll[ok], cc[ok]


def donchian_breaks(h, l, c):
    """+1 / -1 where the close is beyond the previous LOOK bars' high / low (continuous series), 0 else; -2 in warm-up."""
    n = len(c)
    out = np.zeros(n, int)
    for i in range(n):
        if i < LOOK:
            out[i] = -2
            continue
        if c[i] > h[i - LOOK:i].max():
            out[i] = 1
        elif c[i] < l[i - LOOK:i].min():
            out[i] = -1
    return out


def signals(G_all: dict) -> pd.DataFrame:
    rows = []
    br = {}
    for u in DA.UNDS:
        d, b, h, l, c = bars5(G_all[u])
        f = donchian_breaks(h, l, c)
        idx = np.arange(len(c))
        br[u] = pd.DataFrame(dict(day=d, b=b, f=f, i=idx))
    # R51: every index's own break
    for u in DA.UNDS:
        x = br[u][br[u].f.isin([1, -1])]
        rows.append(pd.DataFrame(dict(arm="R51", und=u, day=x.day, b=x.b, side=np.where(x.f > 0, "C", "P"))))
    # R72: breadth >= 4 of 5 the same way on the same (day, bar), after WARM bars
    j = None
    for u in DA.UNDS:
        t = br[u][["day", "b", "f", "i"]].rename(columns={"f": u, "i": f"i_{u}"})
        j = t if j is None else j.merge(t, on=["day", "b"], how="outer")
    for s, sd in ((1, "C"), (-1, "P")):
        cnt = sum((j[u] == s).astype(int) for u in DA.UNDS)
        for u in R72_TRADED:
            k = (cnt >= 4) & (j[u] == s) & (j[f"i_{u}"] >= WARM)
            x = j[k]
            rows.append(pd.DataFrame(dict(arm="R72", und=u, day=x.day, b=x.b, side=sd)))
    s = pd.concat(rows, ignore_index=True)
    s["dm"] = 5 * s.b + 4                                # decision minute (the bar's last minute)
    s["e"] = s.dm + 1
    s = s[(s.e >= FIRST_E) & (s.e <= LAST_E)]
    s["year"] = [date.fromordinal(int(v)).year for v in s.day]
    return s[s.year.isin(YEARS)].sort_values(["day", "e", "arm", "und"]).reset_index(drop=True)


def price_all(sig: pd.DataFrame, exp: dict, paths, cost: str) -> pd.DataFrame:
    fb, fs, fst, tk = SIM.SLIP[cost]
    out, busy = [], {}
    for r in sig.itertuples():
        key = (r.arm, r.und)
        if busy.get(key, (-1, -1)) >= (r.day, r.dm):
            continue
        if int(r.day) not in paths.pos[r.und]:
            continue
        Cp, k = paths.contract(r.und, int(r.day), int(r.dm), r.side)
        if Cp is None:
            continue
        dd = date.fromordinal(int(r.day))
        qty = DA.lot(r.und, dd)
        sq_day = AG.SQ_EXP if exp.get((r.und, int(r.day)), 0) == 1 else AG.SQ
        if r.e >= sq_day:
            continue
        sq = min(int(r.e) + HOLD, sq_day)
        E, re_, rx, ef, xr, why = SIM.simulate(np.asarray(Cp, np.float64), int(r.e), sq, -1, STOP_F, TGT_F, qty, fb, fs, fst, tk)
        if ef < 0:
            continue
        busy[key] = (r.day, int(xr))
        net = float(S6.net([re_], [rx], [qty], S6.dn_of([dd]), [r.und in DA.BSE])[0])
        out.append(dict(arm=r.arm, und=r.und, day=int(r.day), year=dd.year, dm=int(r.dm), side=r.side, net=net, why=int(why)))
    return pd.DataFrame(out)


def train_q(Y: int, q: str) -> float:
    import r230models as MO
    R = MO.load()
    cols = MO.features(R) + ["und_id"]
    if Y == 2026:
        m = (R.day <= MO.HOLD_TRAIN_TO.toordinal()).to_numpy()
    else:
        test = (R.year == Y).to_numpy()
        m = MO._train_mask(R, int(R.day[test].min()))
    tr = R[m & R.y_big30.notna().to_numpy()]
    _, p_in, _ = MO.fit_predict(tr, tr.iloc[:5], "y_big30", cols, "lgb")
    return float(np.quantile(p_in, float(q)))


def run():
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "m", "year", "is_expiry"])
    exp = {(u, int(d)): int(e) for u, d, e in rows.groupby(["und", "day"]).is_expiry.max().reset_index().itertuples(index=False)}
    paths = AG.Paths()
    sig = signals(paths.G)
    sig = sig[[int(d) in paths.pos[u] and paths.G[u]["hasopt"][paths.pos[u][int(d)]] for u, d in zip(sig.und, sig.day)]]
    T = {c: price_all(sig, exp, paths, c) for c in ("1x", "2x")}
    pw = pd.read_parquet(DA.C / "preds_wf.parquet")
    ph = pd.read_parquet(DA.C / "preds_holdout.parquet")
    P = pd.concat([pw[["und", "day", "m", "p_big30_lgb"]], ph[["und", "day", "m", "p_big30_lgb"]]])
    pmap = {(u, int(d), int(m)): p for u, d, m, p in P.itertuples(index=False)}
    thr = {(Y, q): train_q(Y, q) for Y in YEARS for q in QS}
    days = {Y: np.sort(rows[rows.year == Y].day.unique()) for Y in YEARS}
    out = {"thresholds": {f"{Y}_{q}": v for (Y, q), v in thr.items()}, "tests": {}}
    ps, keys = [], []
    for c in ("1x", "2x"):
        t = T[c]
        m = (t.dm // 5) * 5
        t["p"] = [pmap.get((u, d, mm), np.nan) if mm >= 15 else np.nan for u, d, mm in zip(t.und, t.day, m)]
        T[c] = t
    for arm in ("R72", "R51"):
        for q in QS:
            key = f"{arm}_q{q}"
            res = {}
            for c in ("1x", "2x"):
                t = T[c][T[c].arm == arm]
                keep = np.array([(not np.isfinite(p)) or p >= thr[(y, q)] for p, y in zip(t.p, t.year)])
                res[c] = {str(Y): dict(base_trades=int((t.year == Y).sum()), base_net=round(float(t.net[t.year == Y].sum())),
                                       base_win=round(float((t.net[t.year == Y] > 0).mean()), 4),
                                       kept=int(((t.year == Y) & keep).sum()), kept_net=round(float(t.net[(t.year == Y) & keep].sum())),
                                       kept_win=round(float((t.net[(t.year == Y) & keep] > 0).mean()), 4),
                                       trades_per_day=round(float(((t.year == Y) & keep).sum()) / len(days[Y]), 2))
                          for Y in YEARS}
                if c == "2x":
                    sel = t.year.isin([2024, 2025, 2026]).to_numpy()
                    alld = np.concatenate([days[Y] for Y in (2024, 2025, 2026)])
                    diff = (pd.Series(np.where(keep, t.net, 0.0)[sel], index=t.day[sel]).groupby(level=0).sum()
                            - pd.Series(t.net.to_numpy()[sel], index=t.day[sel]).groupby(level=0).sum()).reindex(alld, fill_value=0.0)
                    res["sign_flip_p_diff"] = RB.sign_flip_p(diff.to_numpy())
                    rng = np.random.default_rng(233)
                    real = float(t.net[sel & keep].sum())
                    tw = []
                    for _ in range(1000):
                        tot = 0.0
                        for Y in (2024, 2025, 2026):
                            yy = (t.year == Y).to_numpy()
                            nets = t.net.to_numpy()[yy]
                            nk = int(keep[yy].sum())
                            tot += float(nets[rng.choice(len(nets), nk, replace=False)].sum()) if nk else 0.0
                        tw.append(tot)
                    res["twin_p"] = RB.twin_p(real, tw)
                    res["kept_2024_26"] = round(real)
                    res["base_2024_26"] = round(float(t.net[sel].sum()))
                    ps.append(res["sign_flip_p_diff"])
                    keys.append(key)
            out["tests"][key] = res
            print(key, json.dumps({k: v for k, v in res["2x"].items()}), res["sign_flip_p_diff"], res["twin_p"], flush=True)
    for k, q in zip(keys, RB.bh(ps)):
        out["tests"][k]["bh_q"] = round(float(q), 4)
    both = T["2x"]
    out["base_trades_per_day_both_arms"] = {str(Y): round(float((both.year == Y).sum()) / len(days[Y]), 2) for Y in YEARS}
    json.dump(out, open(RES / "filter.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    run()
