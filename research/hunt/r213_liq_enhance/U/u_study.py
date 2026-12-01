"""R213 family U study (PREREG_U.md): Liquidity 15+5 as the app runs it on the unseen years (2 Aug 2021 - 19 Nov 2024),
and the frozen rules U-a (R51-V3 exit), U-b (R72 combo exit), U-c (R195 opposing wick, the app's live skip = re-walk),
each read once. U-d (R200's finalist) is not priced (PREREG_U).

    python3 research/hunt/r213_liq_enhance/U/u_study.py check   # parity window: the re-walk path reproduces the baseline
    python3 research/hunt/r213_liq_enhance/U/u_study.py flag    # results/UNSEEN_READ (UTC), before any pricing
    python3 research/hunt/r213_liq_enhance/U/u_run.py unseen    # the baseline walk, 2x, paths, candidates
    python3 research/hunt/r213_liq_enhance/U/u_study.py run     # the rules, tests -> results/results.json, registry.csv

`report(rule_trades, base, ...)` is the per-rule report any later frozen rule gets (see summary.md). Signal source: the
index; only the option is bought. Plain-English notes, 1 Dec 2026.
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
YEARS = ((2021, date(2021, 8, 2), date(2021, 12, 31)), (2022, date(2022, 1, 1), date(2022, 12, 31)),
         (2023, date(2023, 1, 1), date(2023, 12, 31)), (2024, date(2024, 1, 1), date(2024, 11, 19)))
FULL_YEARS = (2022, 2023, 2024)
START, FLOOR = 50_000.0, 25_000.0
GOAL_WIN = 0.50
N_TWINS, TWIN_SEED = 200, 213
U_B_RECIPE = {"money": 1, "stop_f": -1.0, "tgt_rs": 0.0, "steps": "NONE", "rs_arm": 1500.0, "rs_step": 1000.0,
              "tr_arm": -1.0, "tr_gap": 0.0, "tmax": 90, "be_rs": 0.0}      # R211 C frozen_rules.json, exit part
RULES = {
    "U-a R51-V3 exit": dict(id="R213U U-a R51-V3 exit",
                            exit={"recipe_id": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"}, keep=None),
    "U-b R72 combo exit": dict(id="R213U U-b R72 combo exit", exit={"recipe": U_B_RECIPE}, keep=None),
    "U-c R195 wick<0.35": dict(id="R213U U-c R195 wick<0.35 rewalk", exit="app",
                               keep={"column": "wick", "op": "<", "thr": 0.35, "nan": "take"}, rewalk=True),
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
    ok = np.isfinite(net)
    net, days = net[ok], [d for d, k in zip(days, ok) if k]
    out = {}
    for y, a, b in YEARS:
        m = np.array([a <= d <= b for d in days], bool)
        out[str(y)] = full_stats(net[m], [d for d, k in zip(days, m) if k])
    out["pooled"] = full_stats(net, days)
    return out


def paired(rule_net, rule_days, base_net, base_days, n: int = 10_000, seed: int = 2) -> dict:
    """One-sided day test of (rule - baseline) over the union of days (a missing day = 0)."""
    rn = np.asarray(rule_net, float)
    ok = np.isfinite(rn)
    b = RB.day_pnl(base_net, base_days)
    a = RB.day_pnl(rn[ok], [d for d, k in zip(rule_days, ok) if k]) if ok.any() else pd.Series(dtype=float)
    idx = b.index.union(a.index)
    d = (a.reindex(idx).fillna(0.0) - b.reindex(idx).fillna(0.0)).values
    return dict(days=int(len(d)), mean_diff=round(float(d.mean()), 2), p=RB.sign_flip_p(d, n=n, seed=seed),
                day_t=round(RB.day_t(d), 3))


def goal(rule_y: dict, base_y: dict) -> dict:
    """PREREG goal per full year at 2x: win >= max(baseline's, 50%) and net > baseline's."""
    ok = {}
    for y in FULL_YEARS:
        r, b = rule_y[str(y)], base_y[str(y)]
        ok[str(y)] = bool(r["trades"] and (r["win"] or 0) >= max(b["win"] or 0, GOAL_WIN) and r["net"] > b["net"])
    return dict(every_full_year=all(ok.values()), by_year=ok)


def by_index(tr: pd.DataFrame, col: str) -> dict:
    return {u: full_stats(tr[col][tr.und == u].values, list(tr.day[tr.und == u])) for u in sorted(tr.und.unique())}


def report(tr: pd.DataFrame, base: pd.DataFrame) -> dict:
    """One rule's report (2x primary) from its trades frame (und, day, net1, net2, why1) vs the baseline's trades."""
    out = {"1x": by_year(tr.net1.values, list(tr.day)), "2x": by_year(tr.net2.values, list(tr.day))}
    out["trades"], out["nofill_2x"] = int(len(tr)), int((~np.isfinite(tr.net2.values)).sum())
    out["paired_vs_baseline_2x"] = paired(tr.net2.values, list(tr.day), base.net2.values, list(base.day))
    out["paired_vs_baseline_1x"] = paired(tr.net1.values, list(tr.day), base.net1.values, list(base.day))
    bb = {"2x": by_year(base.net2.values, list(base.day))}
    out["goal"] = goal(out["2x"], bb["2x"])
    m = np.isfinite(tr.net2.values)
    dp = RB.day_pnl(tr.net2.values[m], list(tr.day[m]))
    out["monte_carlo_2x"] = RB.mc_days(dp.values, start_capital=START, floor=FLOOR) if len(dp) else None
    out["by_index_2x"] = by_index(tr[m], "net2")
    out["exits_1x"] = {str(k): int(v) for k, v in tr.why1.value_counts().items()}
    return out


def drop_twins(cz: dict, n_drop: int, window: str, n: int = N_TWINS, seed: int = TWIN_SEED) -> tuple:
    """Random-skip twins for a re-walk gate: drop n_drop candidates at random from all candidates, re-walk (1x prices,
    2x nets of the same candidates). Returns (2x nets, 2x win rates)."""
    cf = cz["cands"]
    allgj = [(c["g"], c["j"]) for c in cf]
    rng = np.random.default_rng(seed)
    tn, tw = np.zeros(n), np.zeros(n)
    for k in range(n):
        drop = set(map(tuple, np.array(allgj)[rng.choice(len(allgj), size=n_drop, replace=False)].tolist()))
        u2, a, b = UP.filter_units(cz["units"], cz["pr1"], cz["pr2"], set(allgj) - drop)
        f = UP.walk_frame(window, u2, a, b)
        x = f.net2.values[np.isfinite(f.net2.values)]
        tn[k], tw[k] = x.sum(), (x > 0).mean() if len(x) else 0.0
    return tn, tw


# ------------------------------------------------------------------------------------------------ commands
def cmd_check():
    """Parity window (seen, R202's): the re-walk path with no gate gives the baseline walk exactly."""
    df = UP.trades("parity")
    r = UP.price_rule(dict(id="check none", exit="app", keep=None, rewalk=True), "parity")["trades"]
    ok = (len(r) == len(df) and abs(r.net1.sum() - df.net1.sum()) < 1e-6 and abs(r.net2.sum() - df.net2.sum()) < 1e-6)
    out = dict(trades_base=len(df), trades_rewalk=len(r), net1=[round(df.net1.sum(), 2), round(r.net1.sum(), 2)],
               net2=[round(df.net2.sum(), 2), round(r.net2.sum(), 2)], same=bool(ok))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "rewalk_check.json").write_text(json.dumps(out, indent=1))
    print(out)
    assert ok


def cmd_flag():
    RESULTS.mkdir(parents=True, exist_ok=True)
    if FLAG.exists():
        sys.exit(f"already read at {FLAG.read_text().strip()}")
    FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
    print(FLAG.read_text().strip())


def coverage(info: dict, df: pd.DataFrame) -> dict:
    return dict(days_by_index_year=info["days_by_index_year"], candidates_by_index_year=info["candidates_by_index_year"],
                nofill_by_index_year=info["nofill_by_index_year"],
                trades_by_index_year={f"{u} {y}": int(n) for (u, y), n in
                                      df.assign(y=[d.year for d in df.day]).groupby(["und", "y"]).size().items()},
                itm_fallback_candidates=info["itm_fallback_candidates"], itm_fallback_trades=int(df.itm_fallback.sum()),
                wick_missing=int(df.wick.isna().sum()), expiry_day_trades=int(df.expiry.sum()))


def base_report(df: pd.DataFrame) -> dict:
    out = {"1x": by_year(df.net1.values, list(df.day)), "2x": by_year(df.net2.values, list(df.day))}
    out["by_index_2x"] = by_index(df, "net2")
    out["by_index_year_2x"] = {f"{u} {y}": full_stats(g.net2.values, list(g.day)) for (u, y), g in
                               df.assign(y=[d.year for d in df.day]).groupby(["und", "y"])}
    out["by_book_2x"] = {f"{u} {b}": full_stats(g.net2.values, list(g.day)) for (u, b), g in df.groupby(["und", "book"])}
    out["exits_1x"] = {str(k): int(v) for k, v in df.why.value_counts().items()}
    dp = RB.day_pnl(df.net2.values, list(df.day))
    out["monte_carlo_2x"] = RB.mc_days(dp.values, start_capital=START, floor=FLOOR)
    return out


def cmd_run():
    assert FLAG.exists()
    df = UP.trades("unseen")
    info = json.loads((UE.UC / "unseen" / "info.json").read_text())
    base = base_report(df)
    out = dict(study="R213 family U: Liquidity 15+5 as the app runs it, and frozen rules, on unseen 2 Aug 2021 - 19 Nov 2024",
               written=datetime.now(timezone.utc).isoformat(), unseen_read=FLAG.read_text().strip(),
               walk={k: v for k, v in info.items() if "by_index" not in k}, coverage=coverage(info, df),
               parity=dict(app=json.loads((UE.UC / "parity" / "info.json").read_text())["parity"],
                           lock=json.loads((RESULTS / "lock_parity.json").read_text()),
                           rewalk=json.loads((RESULTS / "rewalk_check.json").read_text())),
               baseline=dict(name="Liquidity 15+5 app: R186 engine, own exits + V4 BE10 + V5 BE at +Rs 1,000 (LBE), "
                                  "BANKNIFTY 15+5 / FINNIFTY 30+5 / MIDCPNIFTY 15+5, 1-ITM, 1 lot", **base))
    print("BASELINE 2x", json.dumps(base["2x"]), flush=True)
    rules, ps = {}, []
    for name, spec in RULES.items():
        r = UP.price_rule(spec, "unseen")
        rep = report(r["trades"], df)
        rep["dropped"] = r["n_dropped"]
        if spec.get("rewalk"):
            cz = UP.cands("unseen")
            tn, tw = drop_twins(cz, r["n_dropped"], "unseen")
            t2 = r["trades"].net2.values
            t2 = t2[np.isfinite(t2)]
            rn, rw = float(t2.sum()), float((t2 > 0).mean())
            rep["random_skip_twins_2x"] = dict(n=N_TWINS, seed=TWIN_SEED, dropped=r["n_dropped"], real_net=round(rn),
                                               twin_net_mean=round(float(tn.mean())), p_net=RB.twin_p(rn, tn),
                                               real_win=round(rw, 4), twin_win_mean=round(float(tw.mean()), 4),
                                               p_win=RB.twin_p(rw, tw))
            # information only: the walked trades with the wicked ones removed (no re-walk)
            keep = UP.keep_mask(df, spec["keep"], UP.TKEY)
            k2 = df[keep]
            rep["info_no_rewalk"] = dict(removed=int((~keep).sum()), **{"2x": by_year(k2.net2.values, list(k2.day))},
                                         paired_vs_baseline_2x=paired(k2.net2.values, list(k2.day), df.net2.values,
                                                                      list(df.day)))
        else:
            rep["random_skip_twins_2x"] = "keeps every trade: its twin is itself (p = 1 by construction)"
        rules[name] = dict(spec=spec, **rep)
        ps.append(rep["paired_vs_baseline_2x"]["p"])
        print(name, json.dumps(rep["2x"]), flush=True)
    for (name, _), q in zip(RULES.items(), RB.bh(ps)):
        rules[name]["bh_q"] = round(float(q), 4)
        rules[name]["holds"] = bool(rules[name]["goal"]["every_full_year"] and q <= 0.10)
    out["rules"] = rules
    out["rule_d_r200_nn"] = ("not priced: R200's Liquidity finalist trained on R199's 2021 - 2025 rows and was selected on "
                             "its 2023 / 2024 / 2025 walk-forward folds (research/hunt/r200_overnight/liq/summary.md), so "
                             "2021 - 2024 are not unseen for it; no honest unseen read exists")
    out["verdict"] = {n: ("HOLDS" if v["holds"] else "FAILS") for n, v in rules.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "results.json").write_text(json.dumps(out, indent=1, default=str))
    reg = []
    for name, v in [("BASELINE", dict(**base, paired_vs_baseline_2x={}, goal={}))] + list(rules.items()):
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
    {"flag": cmd_flag, "run": cmd_run, "check": cmd_check}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
