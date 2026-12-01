"""R208 run (PREREG.md, Amendment A): R52's 2-lot partial + trail with a "free trade" link, the 216-variant grid on R207's
rows and blocks (20 Nov 2024 - 13 Nov 2026; T1 Apr - Dec 2025, T2 Jan - Jun 2026, T3 Jul - 13 Nov 2026).

    OMP_NUM_THREADS=4 python3 -I research/hunt/r208_r52_two_lot/r208run.py pool   # twin pool -> ~/.cache/iraalgo/r208
    OMP_NUM_THREADS=4 python3 -I research/hunt/r208_r52_two_lot/r208run.py run    # registry.csv, results/r208.json, finalists.json

Every variant is one registry row. The goal (per block, at 2x): the lower of the two lots' own win rates >= 65% and the
2-lot net > 0 (r207search.summarize). Ranked by net per lot. q: the paired one-sided day test against R52 today at 2 lots,
BH over these 216 rows plus R207's 2,273 (its registry's `p`, the same paired test at each row's own lots). Finalists by the
PREREG; robustness (Monte Carlo, sign-flip against the baseline, 200 random-entry twins with the same shape) for the
finalists or, with none, the row with the highest weakest-block lower-lot win rate and net > 0 in every block.
Signal source: the index (R52's value area and 09:20 open); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import json
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
R207 = HERE.parent / "r207_r52_winrate65"
for _p in (str(HERE), str(R207)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import r207data as D  # noqa: E402
import r207search as R7  # noqa: E402
import r207sim as S7  # noqa: E402
import r206sim as S6  # noqa: E402
import r208sim as S  # noqa: E402
from research.validation import robust as RB  # noqa: E402

GOAL_WIN = R7.GOAL_WIN
Q_MAX = R7.Q_MAX
REGISTRY = HERE / "registry.csv"
FINALISTS = HERE / "finalists.json"
RESULTS = HERE / "results"
R207_REGISTRY = R207 / "registry.csv"
CACHE = D.K6.CACHE / "r208"
POOL = CACHE / "r208_twin_pool.npz"
BASE_ID = "R52_TODAY_2LOT"

# ------------------------------------------------------------------------------------------------ the grid (PREREG)
G_MONEY = (0, 1)                                   # ATM, 1-ITM
G_T = (1000, 1500, 2000)
G_S0 = (-1.0, 0.30)                                # none, -30%
G_L = (0, 250, 500)                                # breakeven, +250, +500 a lot
G_X = S.X_NAMES                                    # TR10, TR20, STEP500 (ordered, Amendment A)
G_M = (60, 90)


def _s(x):
    return "none" if x < 0 else f"{int(round(x * 100))}"


def grid() -> list:
    """(id, grid, cell, desc, shape) for the 216 variants."""
    V = []
    for m in G_MONEY:
        mn = D.MONEY_NAME[m]
        for (i, T), (j, s0), (k, L), (x, X), (t, M) in itertools.product(enumerate(G_T), enumerate(G_S0), enumerate(G_L),
                                                                         enumerate(G_X), enumerate(G_M)):
            g = S.shape(m, T, s0, L, X, M)
            xd = {"TR10": "trails 10% under the best", "TR20": "trails 20% under the best",
                  "STEP500": "steps up Rs 500 per Rs 500 above T"}[X]
            V.append((f"R208_{mn}_T{T}_S{_s(s0)}_L{L}_{X}_M{M}", f"R208_{mn}", (i, j, k, x, t),
                      f"{mn}, 2 lots: lot 1 target +{T}; then lot 2 locked at +{L} and {xd}; stop {_s(s0)}%; time {M} min", g))
    return V


# ------------------------------------------------------------------------------------------------ pricing
def nets(df, P, g: dict) -> dict:
    """r207search's net keys for a 2-lot shape: n2 / n1 = both lots at 2x / 1x, l1 / l2 = each lot's own net at 2x,
    lots = 2; plus lot 1's fill share (targets) for the registry."""
    Pm = P[g["money"]]
    r2 = S.price2(Pm, df.qty.values, df.day.values, df.bse.values, g, 2.0)
    r1 = S.price2(Pm, df.qty.values, df.day.values, df.bse.values, g, 1.0)
    return dict(n2=r2["net"], n1=r1["net"], l1=r2["lot_nets"][0], l2=r2["lot_nets"][1], lots=np.full(len(df), 2, int),
                why1=r2["why1"], why2=r2["why2"])


def base_nets2(df, base: dict) -> dict:
    """R52 today at 2 lots (both lots on the app's exit; the same prices, charges on 2q): each lot = half."""
    n2 = base[2]
    return dict(n2=n2, n1=None, l1=n2 / 2.0, l2=n2 / 2.0, lots=np.full(len(df), 2, int))


# ------------------------------------------------------------------------------------------------ flags
def flag_rows(R: pd.DataFrame) -> pd.DataFrame:
    """neighbours_ok (one step on each axis within the strike's grid), dd_ok and finalist_ok (goal, q <= 0.10, drawdown <=
    R52 today's at 2 lots, neighbours)."""
    R = R.copy()
    R["neighbours_ok"] = False
    for _, sub in R.groupby("grid"):
        cells = {tuple(json.loads(c)): bool(gl) for c, gl in zip(sub.cell, sub.goal)}
        for i, r in sub.iterrows():
            R.loc[i, "neighbours_ok"] = RB.neighbours_ok(cells, tuple(json.loads(r.cell)), ok=lambda v: bool(v))
    R["neighbours_ok"] = R["neighbours_ok"].astype(bool)
    R["dd_ok"] = R.max_dd <= R.base_dd
    R["finalist_ok"] = R.goal & (R.q <= Q_MAX) & R.dd_ok & R.neighbours_ok
    return R


def joint_q(p208, p207) -> tuple:
    """BH over R208's p-values and R207's together; returns (R208's q in input order, the count)."""
    allp = np.r_[np.asarray(p208, float), np.asarray(p207, float)]
    q = RB.bh(allp)
    return q[:len(p208)], len(allp)


# ------------------------------------------------------------------------------------------------ the twin pool
def cmd_pool():
    """R207's twin pool rule (r207data.cmd_build's pool part), ATM and 1-ITM only: every index x side at 09:20 on the
    signal days (not its own expiry day), into ~/.cache/iraalgo/r208 (R207's pool file is not in the cache)."""
    import r206data as D6
    full = pd.read_parquet(D.K6.DATASET, filters=[("day", ">=", D.FROM), ("day", "<=", D.TO)])
    full["day"] = pd.to_datetime(full.day).dt.date
    full = full[D.in_period(full.day)].reset_index(drop=True)
    sig_days = sorted(set(full.day[~full.expiry_day.values.astype(bool)]))
    meta, Ps = [], []
    for u in D.K6.UNDS:
        tabs = D6.load_tables(u)
        import r29cfg as K29
        arr, days = D6.index_days(u)
        dset = set(days)
        for dd in sig_days:
            d = dd.toordinal()
            op = tabs[D.K6.era_of(dd)]
            if op is None or d in op.expiry or d not in dset:
                continue
            k = days.index(d)
            if k == 0:
                continue
            spot = D6.spot_0919(arr[d])
            if not np.isfinite(spot):
                continue
            qty = int(K29.lot(u, dd))
            atm = D6.atm_strike(spot, u)
            for s in (1, -1):
                typ = "C" if s > 0 else "P"
                for m in G_MONEY:
                    p = op.path(d, typ, atm - s * m * D.K6.STEP[u])
                    if p is None:
                        continue
                    meta.append((d, u, s, m, qty))
                    Ps.append(p.astype(np.float32))
        print(u, "pool", len(Ps), flush=True)
        del tabs
    CACHE.mkdir(parents=True, exist_ok=True)
    pm = pd.DataFrame(meta, columns=["day", "und", "s", "money", "qty"])
    np.savez_compressed(POOL, day=pm.day.values.astype(np.int64), und=pm.und.values.astype("U16"), s=pm.s.values,
                        money=pm.money.values, qty=pm.qty.values, P=np.stack(Ps))
    print(json.dumps(dict(pool=len(Ps), by_money=pm.money.value_counts().to_dict(), signal_days=len(sig_days))))


def load_pool():
    z = np.load(POOL)
    meta = pd.DataFrame(dict(day=[date.fromordinal(int(x)) for x in z["day"]], und=z["und"], s=z["s"], money=z["money"],
                             qty=z["qty"]))
    keep = D.in_period(meta.day)
    return meta[keep].reset_index(drop=True), np.ascontiguousarray(z["P"][keep], dtype=np.float64)


# ------------------------------------------------------------------------------------------------ robustness
def twin_book(pool_meta, pool_P, g) -> dict:
    """{day: array of (net, lot 1, lot 2)} of every pool contract at the shape's strike, priced at 2x. g None: R52 today
    at 2 lots (1-ITM, the app's exit; charges on 2q)."""
    money = 1 if g is None else g["money"]
    pm = pool_meta.money.values == money
    sub, sP = pool_meta[pm].reset_index(drop=True), pool_P[pm]
    bse = sub.und.isin(list(D.K6.BSE)).values
    if g is None:
        pr = S7.price(sP, sub.qty.values, sub.day.values, bse, S7.baseline(1), 2.0)
        n2 = S6.net(pr["real_e"], pr["real_x"], sub.qty.values, S6.dn_of(sub.day.values), bse, lots=2)
        l1 = l2 = n2 / 2.0
    else:
        pr = S.price2(sP, sub.qty.values, sub.day.values, bse, g, 2.0)
        n2, (l1, l2) = pr["net"], pr["lot_nets"]
    by = {}
    for j, d in enumerate(sub.day):
        if np.isfinite(n2[j]):
            by.setdefault(d, []).append((n2[j], l1[j], l2[j]))
    return {d: np.array(v) for d, v in by.items()}


def robustness(df, N: dict, base2: np.ndarray, g, pool, seed: int = 208) -> dict:
    """Monte Carlo, sign-flip (against R52 today at 2 lots, and the row's own) and 200 random-entry twins with the same
    shape, on the blocks' trades at 2x."""
    blk = df.block.values
    n2 = N["n2"]
    take = np.isfinite(n2) & (blk != "")
    dp = RB.day_pnl(n2[take], df.day.values[take])
    bm = np.isfinite(base2) & (blk != "")
    bdp = RB.day_pnl(base2[bm], df.day.values[bm])
    u = dp.index.union(bdp.index)
    diff = dp.reindex(u, fill_value=0.0) - bdp.reindex(u, fill_value=0.0)
    span = R7.trading_days_in_blocks()
    n_year = int(round(len(dp) * 252 / span))
    mc = RB.mc_days(dp.values, start_capital=200000.0, floor=160000.0)
    mc["p_losing_year"] = R7.p_losing_year(dp.values, n_year)
    mc["days_per_year"] = n_year
    by = twin_book(*pool, g)
    days_ = df.day.values[take]
    have = np.array([d in by for d in days_])
    idx = np.flatnonzero(take)[have]
    rng = np.random.default_rng(seed)
    tw, tww = np.zeros(200), np.zeros(200)
    for k in range(200):
        pk = np.array([by[d][rng.integers(0, len(by[d]))] for d in df.day.values[idx]]).reshape(-1, 3)
        tw[k] = float(pk[:, 0].sum())
        tww[k] = min(float((pk[:, 1] > 0).mean()), float((pk[:, 2] > 0).mean()))
    real = float(n2[idx].sum())
    realw = min(float((N["l1"][idx] > 0).mean()), float((N["l2"][idx] > 0).mean()))
    return dict(trades=int(take.sum()), days=int(len(dp)), net_2x=round(float(n2[take].sum())), mc=mc,
                sign_flip_p_vs_base=RB.sign_flip_p(diff.values), sign_flip_p_own=RB.sign_flip_p(dp.values),
                twins=dict(n=200, trades_matched=int(len(idx)), real_net_2x=round(real), twin_mean=round(float(tw.mean())),
                           twin_p95=round(float(np.percentile(tw, 95))), p_net=RB.twin_p(real, tw),
                           real_win_lower_lot=round(realw, 4), twin_win_mean=round(float(tww.mean()), 4),
                           p_win=RB.twin_p(realw, tww)))


# ------------------------------------------------------------------------------------------------ the run
COLS = ["id", "grid", "cell", "desc", "lots", "goal", "n_ok"]
for _b in D.BLOCK_NAMES:
    COLS += [f"{_b}_trades", f"{_b}_win", f"{_b}_win_l1", f"{_b}_win_l2", f"{_b}_win_comb", f"{_b}_net"]
COLS += ["trades", "win", "win_comb", "net", "net_per_lot", "pf", "max_dd", "base_dd", "avg_win", "avg_loss", "payoff",
         "be_win", "day_t", "p_abs", "t_vs_base", "p", "q", "days", "net1x", "win1x", "min_win", "min_net", "lot1_target",
         "lot2_lock", "dd_ok", "neighbours_ok", "finalist_ok", "finalist", "recipe"]


def run():
    t0 = time.time()
    df, P = D.load(with_paths=True)
    P = {m: np.ascontiguousarray(P[m], dtype=np.float64) for m in G_MONEY}
    bk = R7.Book(df, {1: P[1]})
    base = R7.baseline_nets(df, bk)
    inblk = df.block.values != ""
    every = np.ones(len(df), bool)
    rows, Ns = [], {}
    for vid, gname, cell, desc, g in grid():
        N = nets(df, P, g)
        Ns[vid] = N
        s = R7.summarize(df, N, every, base)
        t = inblk & np.isfinite(N["n2"])
        rows.append(dict(id=vid, grid=gname, cell=json.dumps(cell), desc=desc, **s,
                         lot1_target=round(float((N["why1"][t] == S6.R_TARGET).mean()), 4),
                         lot2_lock=round(float((N["why2"][t] == S6.R_LOCK).mean()), 4), recipe=json.dumps(g)))
    print("priced", len(rows), round(time.time() - t0), flush=True)
    R = pd.DataFrame(rows)
    r207 = pd.read_csv(R207_REGISTRY)
    r207 = r207[~r207.superseded.astype(bool)]
    R["q"], n_bh = joint_q(R.p.values, r207.p.values)
    R = flag_rows(R)
    fin = R[R.finalist_ok].sort_values(["net_per_lot", "max_dd"], ascending=[False, True]).head(3)
    R["finalist"] = R.id.isin(fin.id)
    R = R[COLS]
    R.to_csv(REGISTRY, index=False, float_format="%.6g")

    # the baseline at 2 lots, summarized the same way (for the page and the report)
    bN = base_nets2(df, base)
    bN["n1"] = base_1x2(df, bk)
    bsum = R7.summarize(df, bN, every, base)
    r7two = r207[r207.id == "A4_ATM_T1500_TR10_10_Snone_M60"].iloc[0]

    srt = ["net_per_lot", "max_dd"]
    show = ["id", "goal", "T1_win_l1", "T1_win_l2", "T1_win_comb", "T1_net", "T2_win_l1", "T2_win_l2", "T2_win_comb", "T2_net",
            "T3_win_l1", "T3_win_l2", "T3_win_comb", "T3_net", "net", "net_per_lot", "max_dd", "base_dd", "p", "q",
            "neighbours_ok", "dd_ok", "lot1_target", "lot2_lock", "min_win", "net1x"]
    pos = R[(R.min_net > 0) & (R.trades > 0)].sort_values(["min_win", "net_per_lot"], ascending=[False, False])
    out = dict(written=time.strftime("%Y-%m-%d %H:%M"), period=f"{D.FROM} - {D.TO}", amendment="A",
               rows=int(len(df)), rows_by_block={k: int(v) for k, v in df.block.value_counts().items()},
               variants=int(len(R)), bh_count=int(n_bh), r207_rows=int(len(r207)),
               r207_p="r207 registry.csv `p`: Amendment C's paired one-sided day t-test of (row - R52 today at the row's own "
                      "lots) over the blocks' days",
               goal=int(R.goal.sum()), goal_atm=int((R.goal & R.id.str.contains("_ATM_")).sum()),
               goal_1itm=int((R.goal & R.id.str.contains("_1ITM_")).sum()),
               reach65_lower_lot_each_block=int((R.min_win.fillna(0) >= GOAL_WIN - 1e-12).sum()),
               net_pos_each_block=int((R.min_net > 0).sum()),
               q_le_010=int((R.q <= Q_MAX).sum()), min_p=float(R.p.min()), min_q=float(R.q.min()),
               goal_and_q=int((R.goal & (R.q <= Q_MAX)).sum()),
               goal_dd=int((R.goal & R.dd_ok).sum()), goal_nb=int((R.goal & R.neighbours_ok).sum()),
               finalist_ok=int(R.finalist_ok.sum()), finalists=list(fin.id),
               baseline_2lot={k: bsum[k] for k in bsum},
               r207_closest_2lot={k: (r7two[k].item() if hasattr(r7two[k], "item") else r7two[k]) for k in
                                  ["T1_win_l1", "T1_win_l2", "T1_net", "T2_win_l1", "T2_win_l2", "T2_net", "T3_win_l1",
                                   "T3_win_l2", "T3_net", "net", "net_per_lot", "max_dd", "p", "q"]},
               top10=json.loads(R.sort_values(srt, ascending=[False, True]).head(10)[show].to_json(orient="records")),
               top10_goal=json.loads(R[R.goal].sort_values(srt, ascending=[False, True]).head(10)[show]
                                     .to_json(orient="records")),
               best_min_win_positive=json.loads(pos.head(5)[show].to_json(orient="records")))
    # by axis: how the goal and lot 2's win rate move
    R2 = R.assign(**{c: R.id.str.split("_").str[k] for c, k in (("strike", 1), ("T", 2), ("S0", 3), ("L", 4), ("X", 5),
                                                                 ("M", 6))})
    R2["l2min"] = R2[[f"{b}_win_l2" for b in D.BLOCK_NAMES]].min(axis=1)
    R2["l1min"] = R2[[f"{b}_win_l1" for b in D.BLOCK_NAMES]].min(axis=1)
    out["by_axis"] = {a: R2.groupby(a).agg(goal=("goal", "sum"), lot1_min_win=("l1min", "mean"), lot2_min_win=("l2min", "mean"),
                                           net_per_lot=("net_per_lot", "mean")).round(4).reset_index().to_dict(orient="records")
                      for a in ("strike", "T", "S0", "L", "X", "M")}
    # robustness
    if len(fin):
        rob_ids, label = list(fin.id), "finalists"
    else:
        rob_ids = [pos.iloc[0].id] if len(pos) else []
        label = ("no finalist, for information only: the row with the highest lower-lot win rate in its weakest block "
                 "among rows with net > 0 in every block (ties by net per lot)")
    pool = load_pool()
    rob = dict(checked=label)
    rob[BASE_ID] = robustness(df, bN, base[2], None, pool)
    for vid in rob_ids:
        rob[vid] = robustness(df, Ns[vid], base[2], json.loads(R.loc[R.id == vid, "recipe"].iloc[0]), pool)
    out["robustness"] = rob
    out["best_id"] = rob_ids[0] if rob_ids else None
    out["secs"] = round(time.time() - t0)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "r208.json").write_text(json.dumps(out, indent=1, default=str))
    write_finalists(df, P, R, fin)
    print(json.dumps({k: out[k] for k in ("variants", "bh_count", "goal", "reach65_lower_lot_each_block",
                                          "net_pos_each_block", "q_le_010", "min_p", "min_q", "goal_dd", "goal_nb",
                                          "finalist_ok", "finalists", "best_id")}, indent=1, default=str))


def base_1x2(df, bk) -> np.ndarray:
    """R52 today at 2 lots at 1x."""
    pr = S7.price(bk.P[1], df.qty.values, df.day.values, df.bse.values, S7.baseline(1), 1.0)
    return S6.net(pr["real_e"], pr["real_x"], df.qty.values, S6.dn_of(df.day.values), df.bse.values, lots=2)


def write_finalists(df, P, R, fin):
    """Each finalist's exact shape, checked to reproduce its T3 block from a fresh price2 call on T3's rows alone."""
    out, checks = [], []
    te = df.block.values == "T3"
    for _, r in fin.iterrows():
        g = json.loads(r.recipe)
        sub = df[te].reset_index(drop=True)
        got = S.price2(P[g["money"]][te], sub.qty.values, sub.day.values, sub.bse.values, g, 2.0)["net"]
        same = abs(float(np.nansum(got)) - float(r.T3_net)) <= 1.0
        checks.append(dict(id=r.id, reproduces_T3=bool(same), T3_net_2x=round(float(np.nansum(got)))))
        if same:
            out.append(dict(id=r.id, desc=r.desc, shape=g, lots=2,
                            entry_point="research/hunt/r208_r52_two_lot/r208sim.py:price2(P, qty, days, bse, shape, tk)",
                            walk_forward={k: r[k] for k in ("T1_trades", "T1_win_l1", "T1_win_l2", "T1_net", "T2_trades",
                                                            "T2_win_l1", "T2_win_l2", "T2_net", "T3_trades", "T3_win_l1",
                                                            "T3_win_l2", "T3_net", "net", "net_per_lot", "max_dd", "q")}))
    FINALISTS.write_text(json.dumps(dict(
        finalists=out, checks=checks, amendment="A",
        note=("none met the PREREG's finalist rule (goal on the lower per-lot win in T1, T2, T3; joint-BH q <= 0.10 over "
              "2,489 rows; drawdown <= R52 today at 2 lots; every grid neighbour meeting the goal)"
              if not len(fin) else "at most 3, by pooled net per lot (ties: smaller drawdown)"),
        holdout="none left: the blocks are in-sample; the only real test is a logged-only shadow on new days"),
        indent=1, default=str))


if __name__ == "__main__":
    {"run": run, "pool": cmd_pool}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
