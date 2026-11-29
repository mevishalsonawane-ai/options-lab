"""R197 Suite 4: FK robustness (PREREG.md) - grids, tie-breakers, the 6-quarter anchored walk-forward and Gemini's 167.

    python3 -I research/hunt/r197_gemini_catalogue/fk_liq/r197fk.py      # needs r197build.py r72 liq first

Writes results/r197_fk.json (aggregates only). Signal source: the index; only the ATM option is bought. Plain-English
notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import r197cfg as K
import r197rules as R

GEMINI = dict(trades=167, win=0.760, net=72790, pf=1.80, max_dd=12789, day_t=2.86, net_2x=70670)
EPS = 1e-12


def load():
    r72 = pd.read_parquet(K.OUT / "r72_cands.parquet")
    liq = pd.read_parquet(K.OUT / "liq_cands.parquet")
    for d in (r72, liq):
        d["day"] = pd.to_datetime(d.day).dt.date
    return r72, liq


def gated(c: pd.DataFrame, w: int | None, thr: float | None) -> pd.DataFrame:
    """The arm's candidates passing the FK gate at window w and threshold thr (None: no FK gate). fkn = ratio / thr."""
    if w is None:
        x = c.copy()
        x["fkn"] = np.nan
        return x
    r = c[f"fk{w}"].astype(float)
    x = c[np.isfinite(r) & (r >= thr - EPS)].copy()
    x["fkn"] = x[f"fk{w}"] / thr
    return x


def p1(c: pd.DataFrame) -> pd.DataFrame:
    return R.first_per_day(c, K.DAY_LAST_ROW)


def alone(c: pd.DataFrame) -> pd.DataFrame:
    return R.shared_walk(c, "liq", K.CAP_R72, K.MAX_PER_INDEX_DAY)


def short(s: dict) -> dict:
    return {k: s[k] for k in ("trades", "days", "win", "net", "net_2x", "pf", "max_dd", "day_t")}


def periods(tr: pd.DataFrame) -> dict:
    return {p: short(R.both(R.in_period(tr, a, b))) for p, (a, b) in K.PERIODS.items()}


CONFIGS = [(w, t) for w in K.WINDOWS for t in K.THRESHOLDS]


def records(c: pd.DataFrame, how) -> dict:
    return {cfg: how(gated(c, *cfg)) for cfg in CONFIGS}


def quarter_table(st: pd.DataFrame, quarters) -> dict:
    out = {}
    for lab, a, b in quarters:
        out[lab] = short(R.both(R.in_period(st, a, b)))
    a, b = quarters[0][1], quarters[-1][2]
    out["total"] = R.both(R.in_period(st, a, b))
    return out


def wf_p1(r72, liq):
    out, stitched = {}, []
    for arm, c in (("R72", r72), ("LIQ", liq)):
        rec = records(c, p1)
        st, picks = R.walk_forward(rec, K.QUARTERS, K.FIXED[arm], K.MIN_TRAIN_TRADES)
        nst, npk = R.walk_forward(rec, [K.NOV_STEP], K.FIXED[arm], K.MIN_TRAIN_TRADES)
        out[arm] = dict(picks=picks, nov_pick=npk[0], quarters=quarter_table(st, K.QUARTERS),
                        nov=short(R.both(nst)))
        stitched.append((st, nst))
    comb = pd.concat([s for s, _ in stitched], ignore_index=True)
    ncomb = pd.concat([n for _, n in stitched], ignore_index=True)
    out["combined"] = dict(quarters=quarter_table(comb, K.QUARTERS), nov=short(R.both(ncomb)))
    return out


def fixed_p1(r72, liq, cfg72=None, cfgl=None):
    a = p1(gated(r72, *(cfg72 or K.FIXED["R72"])) if cfg72 != "none" else gated(r72, None, None))
    b = p1(gated(liq, *(cfgl or K.FIXED["LIQ"])) if cfgl != "none" else gated(liq, None, None))
    return a, b, pd.concat([a, b], ignore_index=True)


def wf_p2(r72, liq):
    rec72, recl = records(r72, alone), records(liq, alone)
    parts, nparts, picks = [], [], []
    for q in K.QUARTERS + [K.NOV_STEP]:
        lab, a, b = q
        c72, t72, n72 = R.select_config(rec72, a, K.MIN_TRAIN_TRADES, K.FIXED["R72"])
        cl, tl, nl = R.select_config(recl, a, K.MIN_TRAIN_TRADES, K.FIXED["LIQ"])
        both = pd.concat([gated(r72, *c72), gated(liq, *cl)], ignore_index=True)
        train = both[both.day < a]
        best, bkey = None, None
        for tb in K.TIEBREAKS:
            w = R.shared_walk(train, tb, K.CAP_R72, K.MAX_PER_INDEX_DAY)
            assert not len(w) or w.day.max() < a
            t = R.day_t(w.groupby("day").net.sum().values) if len(w) else None
            k = -1e9 if t is None else t
            if bkey is None or k > bkey + 1e-12:
                best, bkey = tb, k
        test = both[(both.day >= a) & (both.day <= b)]
        st = R.shared_walk(test, best, K.CAP_R72, K.MAX_PER_INDEX_DAY).copy()
        st["quarter"] = lab
        (nparts if q is K.NOV_STEP else parts).append(st)
        picks.append(dict(quarter=lab, r72=list(c72), r72_train_t=t72, liq=list(cl), liq_train_t=tl, tiebreak=best,
                          combined_train_t=bkey))
    st = pd.concat(parts, ignore_index=True)
    return dict(picks=picks, quarters=quarter_table(st, K.QUARTERS), nov=short(R.both(pd.concat(nparts))))


def fixed_p2(r72, liq, tb="liq", cfg72=None, cfgl=None, max_per_day=None):
    a = gated(r72, *(cfg72 or K.FIXED["R72"])) if cfg72 != "none" else gated(r72, None, None)
    b = gated(liq, *(cfgl or K.FIXED["LIQ"])) if cfgl != "none" else gated(liq, None, None)
    return R.shared_walk(pd.concat([a, b], ignore_index=True), tb, K.CAP_R72, K.MAX_PER_INDEX_DAY, max_per_day)


def gap(fixed: dict, wf: dict) -> dict:
    return dict(net=fixed["net"] - wf["net"], net_2x=fixed["net_2x"] - wf["net_2x"],
                win=None if fixed["win"] is None or wf["win"] is None else round(fixed["win"] - wf["win"], 4),
                day_t=None if fixed["day_t"] is None or wf["day_t"] is None else round(fixed["day_t"] - wf["day_t"], 3),
                share_of_fixed_net=None if not fixed["net"] else round((fixed["net"] - wf["net"]) / fixed["net"], 3))


def checks(r72, liq) -> dict:
    """R196 parity: the fixed configs must give back R196's trade lists (F1s, FK, combine's 113)."""
    src = K.KL.OUT
    out = {}
    f1s = pd.read_parquet(src / "r72_trades_F1s.parquet")
    fk = pd.read_parquet(src / "liq_trades_FK.parquet")
    a = alone(gated(r72, *K.FIXED["R72"]))
    b = alone(gated(liq, *K.FIXED["LIQ"]))
    out["r72_alone_vs_F1s"] = dict(r197=int(len(a)), r196=int(len(f1s)), net_r197=round(float(a.net.sum())),
                                   net_r196=round(float(f1s.net.sum())))
    out["liq_alone_vs_FK"] = dict(r197=int(len(b)), r196=int(len(fk)), net_r197=round(float(b.net.sum())),
                                  net_r196=round(float(fk.net.sum())))
    _, _, comb = fixed_p1(r72, liq)
    j = R.both(R.in_period(comb, *K.PERIODS["jan_oct_2026"]))
    out["combine_jan_oct_2026"] = dict(trades=j["trades"], win=j["win"], net=j["net"], r196=[113, 0.788, 65230])
    return out


def main():
    r72, liq = load()
    res = {"checks": checks(r72, liq)}
    print(res["checks"], flush=True)
    # grids, each arm alone (P1)
    res["grid_arm_p1"] = {arm: {f"w{w}_t{t:.2f}": periods(p1(gated(c, w, t))) for (w, t) in CONFIGS}
                          for arm, c in (("R72", r72), ("LIQ", liq))}
    res["no_fk_arm_p1"] = {arm: periods(p1(gated(c, None, None))) for arm, c in (("R72", r72), ("LIQ", liq))}
    # combined grid (P1): window pairs at the fixed thresholds; threshold pairs at w = 30
    res["grid_comb_windows"] = {f"r72w{w1}_liqw{w2}": periods(fixed_p1(r72, liq, (w1, 0.70), (w2, 0.60))[2])
                                for w1 in K.WINDOWS for w2 in K.WINDOWS}
    res["grid_comb_thresholds_w30"] = {f"r72t{t1:.2f}_liqt{t2:.2f}": {p: periods(fixed_p1(r72, liq, (30, t1), (30, t2))[2])[p]
                                                                      for p in ("design", "jan_oct_2026")}
                                       for t1 in K.THRESHOLDS for t2 in K.THRESHOLDS}
    # tie-breakers in P2 at the fixed config, and Gemini's 167 readings (Jan - Oct 2026)
    res["p2_tiebreak_fixed"] = {tb: periods(fixed_p2(r72, liq, tb)) for tb in K.TIEBREAKS}
    jo = K.PERIODS["jan_oct_2026"]
    readings = {"P1 one a day per arm (R196 combine)": fixed_p1(r72, liq)[2]}
    for tb in K.TIEBREAKS:
        readings[f"P2 shared one position, tie {tb}"] = fixed_p2(r72, liq, tb)
        readings[f"P2 shared, one trade a day in total, tie {tb}"] = fixed_p2(r72, liq, tb, max_per_day=1)
    readings["arms alone summed (R72 S1 + Liq one position)"] = pd.concat(
        [alone(gated(r72, *K.FIXED["R72"])), alone(gated(liq, *K.FIXED["LIQ"]))], ignore_index=True)
    readings["arms summed (R72 multi-slot F1 + Liq one position)"] = pd.concat(
        [_ms(gated(r72, *K.FIXED["R72"])), alone(gated(liq, *K.FIXED["LIQ"]))], ignore_index=True)
    res["gemini_readings_jan_oct_2026"] = {k: short(R.both(R.in_period(v, *jo))) for k, v in readings.items()}
    res["gemini_claim"] = GEMINI
    # walk-forward
    wf1 = wf_p1(r72, liq)
    a72, al, comb = fixed_p1(r72, liq)
    n72, nl, ncomb = fixed_p1(r72, liq, "none", "none")
    fx = quarter_table(comb, K.QUARTERS)
    nofk = quarter_table(ncomb, K.QUARTERS)
    nov = K.NOV_STEP
    wf1["fixed"] = dict(quarters=fx, nov=short(R.both(R.in_period(comb, nov[1], nov[2]))),
                        R72=quarter_table(a72, K.QUARTERS), LIQ=quarter_table(al, K.QUARTERS))
    wf1["no_fk"] = dict(quarters=nofk, nov=short(R.both(R.in_period(ncomb, nov[1], nov[2]))))
    wf1["overfit_gap_total"] = gap(fx["total"], wf1["combined"]["quarters"]["total"])
    wf1["overfit_gap_per_arm"] = {arm: gap(wf1["fixed"][arm]["total"], wf1[arm]["quarters"]["total"]) for arm in ("R72", "LIQ")}
    res["wf_p1"] = wf1
    wf2 = wf_p2(r72, liq)
    fx2 = {tb: quarter_table(fixed_p2(r72, liq, tb), K.QUARTERS) for tb in K.TIEBREAKS}
    wf2["fixed"] = fx2
    wf2["no_fk"] = quarter_table(fixed_p2(r72, liq, "liq", "none", "none"), K.QUARTERS)
    wf2["fixed_nov"] = {tb: short(R.both(R.in_period(fixed_p2(r72, liq, tb), nov[1], nov[2]))) for tb in K.TIEBREAKS}
    wf2["overfit_gap_total"] = {tb: gap(fx2[tb]["total"], wf2["quarters"]["total"]) for tb in K.TIEBREAKS}
    res["wf_p2"] = wf2
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_fk.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({"wf_p1_total": wf1["combined"]["quarters"]["total"], "fixed_total": fx["total"],
                      "gap": wf1["overfit_gap_total"], "picks72": wf1["R72"]["picks"], "picksL": wf1["LIQ"]["picks"]},
                     indent=1, default=str))
    return res


def _ms(c: pd.DataFrame) -> pd.DataFrame:
    """R72 multi-slot (R196 MS: one open trade per index, 3 a day per index), via R196's own walk."""
    import r196rules as R72R
    recs = [dict(r, filled=bool(r["ok"]), er=int(r["er"]), exit_row=int(r["exit_row"])) for r in c.to_dict("records")]
    tr = R72R.walk(recs, "MS", max_per_index_day=K.MAX_PER_INDEX_DAY)
    return pd.DataFrame(tr) if tr else c.iloc[0:0]


if __name__ == "__main__":
    main()
