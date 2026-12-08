"""R210 study (PREREG.md + Amendment A): R209's four R51 leads, frozen, on the unseen years 2 Aug 2021 - 31 Oct 2024.

    python3 research/hunt/r210_r51_unseen/r210study.py flag     # writes results/UNSEEN_READ (UTC) - before any pricing
    (then r210price.py app unseen; lock std unseen; lock slip2 unseen)
    python3 research/hunt/r210_r51_unseen/r210study.py run      # the walk, the leads, the tests -> results/r210.json

The walk is R106's walk_day ('side2', imported) on the Supertrend-kept breaks with the baseline's 1x exit rows; every
lead prices the same walked trades (no re-walk; a gated-out trade's place is not re-filled). Pure parts (gates, the pass
bar, the twins, the losing-year draw) are tested in test_r210.py. Signal source: the index; only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (str(HERE), str(ROOT), str(HUNT / "r106_small_targets")):
    if p not in sys.path:
        sys.path.insert(0, p)
import r210data as RD  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RESULTS = HERE / "results"
FLAG = RESULTS / "UNSEEN_READ"
OUT_JSON = RESULTS / "r210.json"
R209 = HUNT / "r209_r51_enhance"
YEARS = ((2021, date(2021, 8, 2), date(2021, 12, 31)), (2022, date(2022, 1, 1), date(2022, 12, 31)),
         (2023, date(2023, 1, 1), date(2023, 12, 31)), (2024, date(2024, 1, 1), date(2024, 10, 31)))
FULL_YEARS = (2022, 2023, 2024)
START, FLOOR = 50_000.0, 25_000.0
N_TWINS, TWIN_SEED = 200, 210

# ------------------------------------------------------------------------------------------------ the leads (A7)
# R209's thresholds, per block (G/recipes.json); the fixed value is T3's (Amendment A7). Checked against the file in tests.
NQ = {"q20": {"T1": 0.000897, "T2": 0.000706, "T3": 0.000726}, "q33": {"T1": 0.001335, "T2": 0.001011, "T3": 0.001073}}
B15_MIN = 4.0
LEADS = {
    "LOCK+NQ33": dict(exit="lock", gate=("nifty_ret15", "q33"), r209_id="C-FX2-nb:Q:nifty_ret15:ge:q33"),
    "NQ20": dict(exit="app", gate=("nifty_ret15", "q20"), r209_id="Q:nifty_ret15:ge:q20"),
    "B15": dict(exit="app", gate=("f_breadth15", "b15"), r209_id="F:b15_ge:4"),
    "LOCK30": dict(exit="lock", gate=None, r209_id="E3|lock 1000/500 tgt none stop none time 30|1ITM"),
}


def threshold(gate, block: str = "T3") -> float:
    col, q = gate
    return B15_MIN if q == "b15" else NQ[q][block]


def gate_keep(values, thr: float) -> np.ndarray:
    """R209 G's keep rule for a '>=' gate: kept when the feature is >= thr; a missing feature (NaN) is taken."""
    v = np.asarray(values, float)
    return np.isnan(v) | (v >= thr - 1e-15)


def year_of(d: date) -> int:
    for y, a, b in YEARS:
        if a <= d <= b:
            return y
    return 0


# ------------------------------------------------------------------------------------------------ the walk (A4)
def walk(rows: pd.DataFrame, net1, xr1) -> np.ndarray:
    """R106's walk_day ('side2') day by day over every index-day's Supertrend-kept breaks with a fill. Returns the walked
    row indices (into rows). net1 / xr1: the baseline's 1x net and exit row per row (NaN = no fill: not taken)."""
    import r106walk as W
    ok = rows.st_ok.values & np.isfinite(np.asarray(net1, float))
    taken = []
    for d, g in rows[rows.st_ok.values].groupby("day", sort=True):
        units, priced = [], []
        for u, gg in g.groupby("und", sort=True):
            gg = gg.sort_values(["er", "side"], kind="mergesort")
            cands = [dict(er=int(r.er), side=r.side, i=int(i)) for i, r in gg.iterrows()]
            pr = [dict(net=float(net1[c["i"]]), xr=int(xr1[c["i"]])) if ok[c["i"]] else None for c in cands]
            units.append(((u, d, None), cands, "side2"))
            priced.append(pr)
        taken += [t["i"] for t in W.walk_day(units, priced, max_per_side=2)]
    return np.array(sorted(taken), int)


# ------------------------------------------------------------------------------------------------ statistics
def stats_by_year(net, days) -> dict:
    net, days = np.asarray(net, float), list(days)
    out = {}
    for y, a, b in YEARS:
        m = np.array([a <= d <= b for d in days], bool)
        out[str(y)] = RB.stats(net[m], [d for d, k in zip(days, m) if k])
    out["pooled"] = RB.stats(net, days)
    return out


def paired(lead_net, lead_days, base_net, base_days, n: int = 10_000, seed: int = 2) -> dict:
    """The paired one-sided day test (A8): day P&L of (lead - baseline) over every day with a baseline trade."""
    b = RB.day_pnl(base_net, base_days)
    a = RB.day_pnl(lead_net, lead_days).reindex(b.index).fillna(0.0) if len(lead_net) else b * 0.0
    d = (a - b).values
    from scipy import stats as SS
    t = RB.day_t(d)
    return dict(days=int(len(d)), mean_diff=round(float(d.mean()), 2), p=RB.sign_flip_p(d, n=n, seed=seed),
                p_t_info=float(1 - SS.t.cdf(t, len(d) - 1)) if len(d) > 1 else 1.0, day_t=round(t, 3))


def p_losing_year(day_series, n_year: int, n: int = 10_000, seed: int = 7) -> float:
    """R207 / R209's: share of draws of n_year days (with replacement) whose sum is <= 0."""
    x = np.asarray(day_series, float)
    if not len(x):
        return 1.0
    rng = np.random.default_rng(seed)
    s = x[rng.integers(0, len(x), size=(n, n_year))].sum(axis=1)
    return round(float((s <= 0).mean()), 4)


def selection_twins(year_of_trade, keep_mask, nets, n: int = N_TWINS, seed: int = TWIN_SEED) -> tuple:
    """Random-selection twins (A8): per year, as many trades as the lead kept, drawn without replacement from the
    baseline's walked trades of that year; each twin's net and win rate under the lead's own exit nets `nets` (aligned
    with the walked trades). Returns (twin nets (n,), twin win rates (n,))."""
    yrs = np.asarray(year_of_trade)
    keep = np.asarray(keep_mask, bool)
    nets = np.asarray(nets, float)
    rng = np.random.default_rng(seed)
    tn, tw = np.zeros(n), np.zeros(n)
    for k in range(n):
        pick = []
        for y in np.unique(yrs):
            pool = np.flatnonzero(yrs == y)
            m = int(keep[pool].sum())
            pick.append(rng.choice(pool, size=m, replace=False))
        p = np.concatenate(pick) if pick else np.zeros(0, int)
        x = nets[p]
        tn[k] = x.sum()
        tw[k] = (x > 0).mean() if len(x) else 0.0
    return tn, tw


def pass_bar(lead: dict, base: dict, p: float, q: float) -> dict:
    """PREREG pass bar (2x, pooled and by year)."""
    pl, bl = lead["s2"]["pooled"], base["s2"]["pooled"]
    yrs_better = [y for y in FULL_YEARS if lead["s2"][str(y)]["net"] > base["s2"][str(y)]["net"]]
    checks = {"p_le_0.05": p <= 0.05, "bh_q_le_0.10": q <= 0.10,
              "win_ge_baseline": (pl["win"] or 0) >= (bl["win"] or 0),
              "dd_le_baseline": pl["max_dd"] <= bl["max_dd"],
              "beats_2_of_3_full_years": len(yrs_better) >= 2}
    return dict(passed=all(checks.values()), checks=checks, full_years_better=yrs_better,
                fails=[k for k, v in checks.items() if not v])


# ------------------------------------------------------------------------------------------------ commands
def cmd_flag():
    RESULTS.mkdir(parents=True, exist_ok=True)
    if FLAG.exists():
        sys.exit(f"already read at {FLAG.read_text().strip()}: the unseen years are read once")
    FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
    print(FLAG.read_text().strip())


def cmd_run():
    assert FLAG.exists(), "no UNSEEN_READ"
    rows = RD.load("unseen")
    app = pd.read_parquet(RD.OUT / "app_unseen.parquet")
    assert (app.i.values == np.arange(len(rows))).all()
    lk = {c: np.load(RD.OUT / f"lock_{c}_unseen.npz") for c in ("std", "slip2")}
    nets = {"app": {"1x": app.app1.values, "s2": app.app2.values}, "lit": {"1x": app.lit1.values, "s2": app.lit2.values},
            "lock": {"1x": lk["std"]["net"], "s2": lk["slip2"]["net"]}}
    W = walk(rows, app.app1.values, app.app1_xr.values)
    wr = rows.iloc[W].reset_index(drop=True)
    days = list(wr.day)
    yrs = np.array([year_of(d) for d in days])
    for ex in nets:                                      # the same walked trades fill under every exit and cost
        for c in ("1x", "s2"):
            assert np.isfinite(nets[ex][c][W]).all(), (ex, c)
    base = {c: stats_by_year(nets["app"][c][W], days) for c in ("1x", "s2")}
    out = dict(study="R210: R209's R51 leads, frozen, on the unseen years (2 Aug 2021 - 31 Oct 2024)",
               written=datetime.now(timezone.utc).isoformat(), unseen_read=FLAG.read_text().strip(),
               data=json.loads((RD.OUT / "data_meta.json").read_text()),
               parity=dict(app=json.loads((RD.OUT / "parity.json").read_text()),
                           lock=json.loads((RD.OUT / "parity_lock.json").read_text())))
    rows_st = rows[rows.st_ok.values]
    out["walk"] = dict(raw_breaks=int(len(rows)), supertrend_kept=int(rows.st_ok.sum()),
                       kept_with_path=int((rows.st_ok & rows.has_path).sum()),
                       filled=int(np.isfinite(app.app1.values[rows.st_ok.values]).sum()), walked=int(len(W)),
                       walked_itm_fallback=int(wr.itm_fallback.sum()),
                       walked_by_index=wr.und.value_counts().to_dict(),
                       walked_by_year={str(y): int((yrs == y).sum()) for y, _, _ in YEARS},
                       no_fill_rows=int((rows_st.has_path & ~np.isfinite(app.app1.values[rows.st_ok.values])).sum()),
                       trading_days=int(rows.day.nunique()))
    out["baseline"] = dict(name="app exit (R186 XL + V4 BE10 + V5 L500)", **base,
                           exits=wr.assign(w=app.app1_why.values[W]).w.value_counts().to_dict())
    lit = {c: stats_by_year(nets["lit"][c][W], days) for c in ("1x", "s2")}
    out["baseline_literal_info"] = dict(name="PREREG-literal: -15% / +30% / 30 min + BE10 + L500 (no ladder)", **lit,
                                        paired_vs_baseline=paired(nets["lit"]["s2"][W], days, nets["app"]["s2"][W], days))
    span = out["walk"]["trading_days"]
    lead_out, ps = {}, []
    keep_of = {}
    for name, L in LEADS.items():
        keep = np.ones(len(W), bool) if L["gate"] is None else gate_keep(wr[L["gate"][0]].values, threshold(L["gate"]))
        keep_of[name] = keep
        ln = {c: nets[L["exit"]][c][W] for c in ("1x", "s2")}
        r = {c: stats_by_year(ln[c][keep], [d for d, k in zip(days, keep) if k]) for c in ("1x", "s2")}
        kd = [d for d, k in zip(days, keep) if k]
        pr = paired(ln["s2"][keep], kd, nets["app"]["s2"][W], days)
        pr_lit = paired(ln["s2"][keep], kd, nets["lit"]["s2"][W], days)
        dp = RB.day_pnl(ln["s2"][keep], kd)
        mc = RB.mc_days(dp.values, start_capital=START, floor=FLOOR)
        n_year = int(round(len(dp) * 252 / span))
        mc.update(p_losing_year=p_losing_year(dp.values, n_year), days_per_year=n_year)
        tn, tw = selection_twins(yrs, keep, ln["s2"])
        real_net, real_win = float(ln["s2"][keep].sum()), float((ln["s2"][keep] > 0).mean())
        tw_out = dict(n=N_TWINS, seed=TWIN_SEED, real_net=round(real_net), twin_net_mean=round(float(tn.mean())),
                      twin_net_p95=round(float(np.percentile(tn, 95))), p_net=RB.twin_p(real_net, tn),
                      real_win=round(real_win, 4), twin_win_mean=round(float(tw.mean()), 4),
                      twin_win_p95=round(float(np.percentile(tw, 95)), 4), p_win=RB.twin_p(real_win, tw),
                      note="itself by construction (keeps every trade): p = 1" if L["gate"] is None else "")
        thr = None if L["gate"] is None else threshold(L["gate"])
        lead_out[name] = dict(r209_id=L["r209_id"], exit=L["exit"], gate=None if L["gate"] is None else
                              dict(feature=L["gate"][0], op=">=", threshold=thr, nan="taken"),
                              kept=int(keep.sum()), kept_share=round(float(keep.mean()), 4),
                              gate_nan_taken=0 if L["gate"] is None else int(np.isnan(wr[L["gate"][0]].values.astype(float)).sum()),
                              **r, paired_vs_baseline=pr, paired_vs_literal_info=pr_lit, monte_carlo=mc, selection_twins=tw_out,
                              by_index_s2={u: round(float(ln["s2"][keep & (wr.und.values == u)].sum()))
                                           for u in sorted(wr.und.unique())})
        if L["exit"] == "lock":
            lead_out[name]["exits"] = pd.Series(lk["std"]["why"][W][keep]).map(
                {0: "nofill", 1: "stop", 2: "lock", 3: "target", 4: "time", 5: "squareoff", 6: "no_progress",
                 7: "missing"}).value_counts().to_dict()
        ps.append(pr["p"])
    qs = RB.bh(ps)
    for (name, L), q in zip(LEADS.items(), qs):
        lead_out[name]["bh_q"] = round(float(q), 4)
        lead_out[name]["pass_bar"] = pass_bar(lead_out[name], out["baseline"], lead_out[name]["paired_vs_baseline"]["p"],
                                              float(q))
    out["leads"] = lead_out
    # the baseline's own Monte Carlo (reference)
    dpb = RB.day_pnl(nets["app"]["s2"][W], days)
    mcb = RB.mc_days(dpb.values, start_capital=START, floor=FLOOR)
    mcb.update(p_losing_year=p_losing_year(dpb.values, int(round(len(dpb) * 252 / span))),
               sign_flip_own_p=RB.sign_flip_p(dpb.values))
    out["baseline"]["monte_carlo"] = mcb
    out["baseline"]["by_index_s2"] = {u: round(float(nets["app"]["s2"][W][wr.und.values == u].sum()))
                                      for u in sorted(wr.und.unique())}
    # information only: T1 / T2 thresholds (not in BH, not in the pass bar)
    info = {}
    for name in ("LOCK+NQ33", "NQ20"):
        L = LEADS[name]
        for blk in ("T1", "T2"):
            keep = gate_keep(wr[L["gate"][0]].values, threshold(L["gate"], blk))
            ln = nets[L["exit"]]["s2"][W]
            kd = [d for d, k in zip(days, keep) if k]
            info[f"{name}@{blk}"] = dict(threshold=threshold(L["gate"], blk), s2=RB.stats(ln[keep], kd),
                                         paired=paired(ln[keep], kd, nets["app"]["s2"][W], days))
    out["threshold_info"] = info
    out["verdict"] = {n: ("PASS" if v["pass_bar"]["passed"] else "FAIL") for n, v in lead_out.items()}
    RESULTS.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, indent=1, default=str))
    # trade list outside git
    t = wr[["und", "day", "er", "side", "strike_used", "itm_fallback", "nifty_ret15", "f_breadth15"]].copy()
    for ex in nets:
        for c in ("1x", "s2"):
            t[f"{ex}_{c}"] = nets[ex][c][W]
    for name, k in keep_of.items():
        t[f"keep_{name}"] = k
    t.to_parquet(RD.OUT / "walked_trades.parquet", index=False)
    print(json.dumps(out["verdict"]), flush=True)


if __name__ == "__main__":
    {"flag": cmd_flag, "run": cmd_run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
