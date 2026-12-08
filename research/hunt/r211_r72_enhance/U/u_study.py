"""R211 family U study (PREREG_U.md): R72 as the app runs it on the unseen years (1 Sep 2021 - 19 Nov 2024), and the frozen
rules U-a (R51-V3 exit), U-b (R52 exit), U-c (R195 opposing wick), each read once.

    python3 research/hunt/r211_r72_enhance/U/u_study.py flag    # results/UNSEEN_READ (UTC), before any pricing
    python3 research/hunt/r211_r72_enhance/U/u_run.py unseen    # the baseline walk, 2x, paths
    python3 research/hunt/r211_r72_enhance/U/u_study.py run     # the rules, tests -> results/results.json, registry.csv

`report(rule, base)` is the per-rule report any later frozen rule gets (see summary.md). Signal source: the index; only
the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import u_env as UE  # noqa: E402
import u_price as UP  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RESULTS = HERE / "results"
FLAG = RESULTS / "UNSEEN_READ"
YEARS = ((2021, date(2021, 9, 1), date(2021, 12, 31)), (2022, date(2022, 1, 1), date(2022, 12, 31)),
         (2023, date(2023, 1, 1), date(2023, 12, 31)), (2024, date(2024, 1, 1), date(2024, 11, 19)))
FULL_YEARS = (2022, 2023, 2024)
START, FLOOR = 50_000.0, 25_000.0
GOAL_WIN = 0.60
N_TWINS, TWIN_SEED = 200, 211
RULES = {
    "U-a R51-V3 exit": dict(id="U-a R51-V3 exit", exit={"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"},
                            keep=None),
    "U-b R52 exit": dict(id="U-b R52 exit", exit={"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 90|1ITM"},
                         keep=None),
    "U-c R195 wick<0.35": dict(id="U-c R195 wick<0.35", exit="app",
                               keep={"column": "wick", "op": "<", "thr": 0.35, "nan": "take"}),
}


# ------------------------------------------------------------------------------------------------ pure parts
def year_of(d: date) -> int:
    for y, a, b in YEARS:
        if a <= d <= b:
            return y
    return 0


def full_stats(net, days) -> dict:
    """robust.stats plus payoff ratio and breakeven win (1 / (1 + payoff)); win = net > 0 (1 lot = per lot)."""
    net = np.asarray(net, float)
    s = RB.stats(net, days)
    w, l_ = net[net > 0], net[net <= 0]
    payoff = float(w.mean() / -l_.mean()) if len(w) and len(l_) and l_.mean() < 0 else None
    s.update(payoff=round(payoff, 3) if payoff else None, breakeven_win=round(1 / (1 + payoff), 4) if payoff else None,
             per_trade=round(float(net.mean()), 1) if len(net) else None)
    return s


def by_year(net, days) -> dict:
    net, days = np.asarray(net, float), list(days)
    out = {}
    for y, a, b in YEARS:
        m = np.array([a <= d <= b for d in days], bool)
        out[str(y)] = full_stats(net[m], [d for d, k in zip(days, m) if k])
    out["pooled"] = full_stats(net, days)
    return out


def paired(rule_net, rule_days, base_net, base_days, n: int = 10_000, seed: int = 2) -> dict:
    """One-sided day test of (rule - baseline) at 2x over every day with a baseline trade (a skipped / unfilled trade = 0)."""
    b = RB.day_pnl(base_net, base_days)
    a = RB.day_pnl(rule_net, rule_days).reindex(b.index).fillna(0.0) if len(rule_net) else b * 0.0
    d = (a - b).values
    return dict(days=int(len(d)), mean_diff=round(float(d.mean()), 2), p=RB.sign_flip_p(d, n=n, seed=seed),
                day_t=round(RB.day_t(d), 3))


def goal(rule_y: dict, base_y: dict) -> dict:
    """PREREG goal per full year at 2x: win >= max(baseline's, 60%) and net > baseline's."""
    ok = {}
    for y in FULL_YEARS:
        r, b = rule_y[str(y)], base_y[str(y)]
        ok[str(y)] = bool(r["trades"] and (r["win"] or 0) >= max(b["win"] or 0, GOAL_WIN) and r["net"] > b["net"])
    return dict(every_full_year=all(ok.values()), by_year=ok)


def selection_twins(years, keep, nets, n: int = N_TWINS, seed: int = TWIN_SEED):
    """Per year, as many trades as the rule kept, drawn without replacement from the walked trades of that year (the
    rule's own exit nets). Returns (twin nets, twin win rates)."""
    years, keep, nets = np.asarray(years), np.asarray(keep, bool), np.asarray(nets, float)
    rng = np.random.default_rng(seed)
    tn, tw = np.zeros(n), np.zeros(n)
    for k in range(n):
        pick = np.concatenate([rng.choice(np.flatnonzero(years == y), size=int(keep[years == y].sum()), replace=False)
                               for y in np.unique(years)])
        x = nets[pick]
        x = x[np.isfinite(x)]
        tn[k], tw[k] = x.sum(), (x > 0).mean() if len(x) else 0.0
    return tn, tw


# ------------------------------------------------------------------------------------------------ report
def base_block(df: pd.DataFrame) -> dict:
    days = list(df.day)
    return {"1x": by_year(df.net1.values, days), "2x": by_year(df.net2.values, days)}


def report(r: dict, base: dict, df: pd.DataFrame, twins: bool) -> dict:
    """One rule's full report (2x primary) from price_rule's output."""
    keep = r["keep"]
    out = {}
    for lab, net in (("1x", r["net1"]), ("2x", r["net2"])):
        m = keep & np.isfinite(net)
        out[lab] = by_year(net[m], [d for d, k in zip(r["days"], m) if k])
    m2 = keep & np.isfinite(r["net2"])
    kd = [d for d, k in zip(r["days"], m2) if k]
    out["kept"], out["nofill"] = int(keep.sum()), int((keep & ~np.isfinite(r["net2"])).sum())
    out["paired_vs_baseline_2x"] = paired(r["net2"][m2], kd, df.net2.values, list(df.day))
    out["paired_vs_baseline_1x"] = paired(r["net1"][keep & np.isfinite(r["net1"])],
                                          [d for d, k in zip(r["days"], keep & np.isfinite(r["net1"])) if k],
                                          df.net1.values, list(df.day))
    out["goal"] = goal(out["2x"], base["2x"])
    dp = RB.day_pnl(r["net2"][m2], kd)
    out["monte_carlo_2x"] = RB.mc_days(dp.values, start_capital=START, floor=FLOOR) if len(dp) else None
    out["by_index_2x"] = {u: round(float(np.nansum(r["net2"][m2 & (df.und.values == u)]))) for u in sorted(df.und.unique())}
    if r["why1"] is not None:
        w = pd.Series(np.asarray(r["why1"])[keep])
        out["exits_1x"] = {str(k): int(v) for k, v in w.value_counts().items()}
    if twins:
        yrs = np.array([year_of(d) for d in df.day])
        tn, tw = selection_twins(yrs, keep, r["net2"])
        rn, rw = float(np.nansum(r["net2"][m2])), float((r["net2"][m2] > 0).mean())
        out["selection_twins_2x"] = dict(n=N_TWINS, seed=TWIN_SEED, real_net=round(rn), twin_net_mean=round(float(tn.mean())),
                                         p_net=RB.twin_p(rn, tn), real_win=round(rw, 4),
                                         twin_win_mean=round(float(tw.mean()), 4), p_win=RB.twin_p(rw, tw))
    else:
        out["selection_twins_2x"] = "keeps every trade: its twin is itself (p = 1 by construction)"
    return out


def cmd_flag():
    RESULTS.mkdir(parents=True, exist_ok=True)
    if FLAG.exists():
        sys.exit(f"already read at {FLAG.read_text().strip()}")
    FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
    print(FLAG.read_text().strip())


def coverage(info: dict, df: pd.DataFrame) -> dict:
    return dict(candidates_by_index_year=info["candidates_by_index_year"], nofill_by_index_year=info["nofill_by_index_year"],
                trades_by_index_year={f"{u} {y}": int(n) for (u, y), n in
                                      df.assign(y=[d.year for d in df.day]).groupby(["und", "y"]).size().items()},
                itm_fallback_trades=int(df.itm_fallback.sum()), picker_unscored_trades=int(df.score.isna().sum()),
                wick_missing=int(df.wick.isna().sum()), expiry_day_trades=int(df.expiry.sum()))


def cmd_run():
    assert FLAG.exists()
    df = UP.trades("unseen")
    info = json.loads((UE.UC / "unseen" / "info.json").read_text())
    base = base_block(df)
    out = dict(study="R211 family U: R72 as the app runs it, and frozen rules, on unseen 1 Sep 2021 - 19 Nov 2024",
               written=datetime.now(timezone.utc).isoformat(), unseen_read=FLAG.read_text().strip(),
               walk={k: v for k, v in info.items() if "by_index" not in k}, coverage=coverage(info, df),
               parity=dict(app=json.loads((UE.UC / "parity" / "info.json").read_text())["parity_r202"],
                           lock=json.loads((RESULTS / "lock_parity.json").read_text())),
               baseline=dict(name="R72 app: R186 XL + V4 BE10 + V5 L500, R151 picker, side2 walk, 1-ITM, 1 lot", **base,
                             exits_1x={str(k): int(v) for k, v in df.why.value_counts().items()},
                             by_index_2x={u: round(float(df.net2[df.und == u].sum())) for u in sorted(df.und.unique())}))
    dpb = RB.day_pnl(df.net2.values, list(df.day))
    out["baseline"]["monte_carlo_2x"] = RB.mc_days(dpb.values, start_capital=START, floor=FLOOR)
    rules, ps = {}, []
    for name, spec in RULES.items():
        r = UP.price_rule(spec, "unseen")
        rules[name] = dict(spec=spec, **report(r, base, df, twins=spec["keep"] is not None))
        ps.append(rules[name]["paired_vs_baseline_2x"]["p"])
        print(name, rules[name]["2x"]["pooled"], flush=True)
    for (name, _), q in zip(RULES.items(), RB.bh(ps)):
        rules[name]["bh_q"] = round(float(q), 4)
        rules[name]["holds"] = bool(rules[name]["goal"]["every_full_year"] and q <= 0.10)
    # information only: R195's own wick form (re-walked, places re-filled), not in BH
    rw = pd.read_parquet(UE.UC / "unseen" / "wick_rewalk.parquet")
    rw["day"] = pd.to_datetime(rw.day).dt.date
    rules["U-c R195 wick<0.35"]["info_r195_rewalk"] = {
        "1x": by_year(rw.net1.values, list(rw.day)), "2x": by_year(rw.net2.values, list(rw.day)),
        "paired_vs_baseline_2x": paired(rw.net2.values, list(rw.day), df.net2.values, list(df.day))}
    out["rules"] = rules
    out["rule_d_r200_nn"] = ("not priced: 2021 - 2024 are R200's training years and its own 2023 / 2024 walk-forward folds "
                             "(published in research/hunt/r200_overnight/r72/summary.md), so no unseen read exists")
    out["verdict"] = {n: ("HOLDS" if v["holds"] else "FAILS") for n, v in rules.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "results.json").write_text(json.dumps(out, indent=1, default=str))
    reg = []
    for name, v in [("BASELINE", dict(**base, bh_q=None, paired_vs_baseline_2x={}, goal={}))] + list(rules.items()):
        for y in [str(y) for y, _, _ in YEARS] + ["pooled"]:
            s1, s2 = v["1x"][y], v["2x"][y]
            reg.append(dict(rule=name, year=y, trades_2x=s2["trades"], win_2x=s2["win"], net_2x=s2["net"], pf_2x=s2["pf"],
                            max_dd_2x=s2["max_dd"], worst_month_2x=s2["worst_month"], payoff_2x=s2["payoff"],
                            breakeven_win_2x=s2["breakeven_win"], trades_1x=s1["trades"], win_1x=s1["win"],
                            net_1x=s1["net"], max_dd_1x=s1["max_dd"], pf_1x=s1["pf"],
                            p_2x=v["paired_vs_baseline_2x"].get("p"), bh_q=v.get("bh_q"),
                            goal_every_full_year=v["goal"].get("every_full_year")))
    pd.DataFrame(reg).to_csv(RESULTS / "registry.csv", index=False)
    print(json.dumps(out["verdict"]), flush=True)


if __name__ == "__main__":
    {"flag": cmd_flag, "run": cmd_run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
