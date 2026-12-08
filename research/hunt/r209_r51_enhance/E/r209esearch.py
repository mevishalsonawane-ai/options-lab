"""R209 family E search (PREREG.md, Amendment E): exits on the app's own R51 trades, priced with R207's engine at 1x and
2x, scored per block (T1 / T2 / T3) against the app's own exit (R186's engine, R202's trades), with the paired one-sided day
test, neighbours, the parity row and the walk-forward pick.

    python3 research/hunt/r209_r51_enhance/E/r209esearch.py run
    # -> E/registry.csv, E/results.json, E/recipes.json (small; the paths stay in ~/.cache/iraalgo/r209/E)

Signal source: the index (each index's own 5-minute Donchian-20 break); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import r209edata as D  # noqa: E402
import r209esim as S  # noqa: E402
from research.validation import robust as RB  # noqa: E402

REGISTRY = HERE / "registry.csv"
RESULTS = HERE / "results.json"
RECIPES = HERE / "recipes.json"
GOAL_WIN = 0.60
FRONTIER = (0.60, 0.65, 0.70, 0.75)


# ------------------------------------------------------------------------------------------------ pure scoring
def block_stats(net2, net1, blk, base2) -> dict:
    """Per block: trades (filled), win (net at 2x > 0), net at 2x and 1x; the goal per block against the baseline."""
    out = {}
    goal = True
    for b in D.BLOCK_NAMES:
        m = (blk == b) & np.isfinite(net2)
        bm = (blk == b) & np.isfinite(base2)
        n = int(m.sum())
        w = float((net2[m] > 0).mean()) if n else None
        s = float(net2[m].sum()) if n else 0.0
        bw = float((base2[bm] > 0).mean()) if bm.any() else 0.0
        bs = float(base2[bm].sum())
        ok = n > 0 and w >= max(bw, GOAL_WIN) - 1e-12 and s > bs
        out[f"{b}_trades"], out[f"{b}_win"], out[f"{b}_net"] = n, round(w, 4) if w is not None else None, round(s)
        out[f"{b}_net1x"] = round(float(np.nansum(net1[m])))
        out[f"{b}_goal"] = bool(ok)
        goal &= ok
    out["goal"] = bool(goal)
    return out


def paired_p(net2, base2, days, scored) -> tuple:
    """One-sided paired day test of (variant - baseline) at 2x over the scored rows: (t, p, days). A no-fill is 0."""
    from scipy.stats import t as T
    v = np.where(np.isfinite(net2), net2, 0.0)[scored]
    b = np.where(np.isfinite(base2), base2, 0.0)[scored]
    dp = RB.day_pnl(v - b, np.asarray(days)[scored])
    td = RB.day_t(dp.values)
    p = float(T.sf(td, len(dp) - 1)) if len(dp) > 1 and dp.std() > 0 else 1.0
    return round(td, 3), p, int(len(dp))


def pooled(net2, days, scored) -> dict:
    """Pooled over the scored rows at 2x: net (1 lot = net per lot), per trade, win, PF, max DD, payoff, breakeven win."""
    m = scored & np.isfinite(net2)
    x = net2[m]
    if len(x) == 0:
        return dict(trades=0, net=0, net_per_trade=None, win=None, pf=None, max_dd=0, avg_win=None, avg_loss=None,
                    payoff=None, be_win=None)
    dp = RB.day_pnl(x, np.asarray(days)[m])
    wins, losses = x[x > 0], x[x <= 0]
    aw = float(wins.mean()) if len(wins) else float("nan")
    al = float(-losses.mean()) if len(losses) else float("nan")
    ok = np.isfinite(aw) and np.isfinite(al) and al > 0
    return dict(trades=int(len(x)), net=round(float(x.sum())), net_per_trade=round(float(x.mean()), 1),
                win=round(float((x > 0).mean()), 4),
                pf=round(float(wins.sum() / -losses.sum()), 3) if len(losses) and losses.sum() < 0 else None,
                max_dd=round(RB.max_drawdown(dp)), avg_win=round(aw, 1) if np.isfinite(aw) else None,
                avg_loss=round(al, 1) if np.isfinite(al) else None, payoff=round(aw / al, 3) if ok else None,
                be_win=round(al / (aw + al), 4) if ok else None)


def overlaps(und, dn, er, xr, filled) -> int:
    """Trades entered while the variant still held the previous trade of the same index that day (entry row before its
    exit row). The app holds one R51 trade at a time per index; the entries are not re-walked (Amendment E)."""
    o = np.lexsort((er, dn, und))
    c = 0
    prev = None
    for i in o:
        if not filled[i]:
            continue
        if prev is not None and und[i] == und[prev] and dn[i] == dn[prev] and er[i] < xr[prev]:
            c += 1
        prev = i
    return c


def train_pick(rows: list, nets2: dict, base2, tr) -> str:
    """The walk-forward pick on a training span: among variants whose training win (2x) >= max(the baseline's, 60%) and
    training net > the baseline's, the highest training net; none qualifying: the highest training net."""
    bw = float((base2[tr & np.isfinite(base2)] > 0).mean())
    bs = float(np.nansum(base2[tr]))
    best, best_q = None, None
    for vid in rows:
        x = nets2[vid][tr]
        x = x[np.isfinite(x)]
        if not len(x):
            continue
        s, w = float(x.sum()), float((x > 0).mean())
        q = (w >= max(bw, GOAL_WIN) - 1e-12 and s > bs, s)
        if best_q is None or q > best_q:
            best, best_q = vid, q
    return best


def parity(appx1, appx2, net1, net2, blk) -> dict:
    out = {}
    for tag, a, b in (("1x", appx1, net1), ("2x", appx2, net2)):
        ok = np.isfinite(a)
        d = a[ok] - b[ok]
        out[tag] = dict(rows=int(len(b)), filled=int(ok.sum()), r207_net=round(float(a[ok].sum())),
                        baseline_net=round(float(b.sum())), total_gap=round(float(a[ok].sum() - b.sum())),
                        mean_abs_gap=round(float(np.abs(d).mean()), 1), within_50=round(float((np.abs(d) <= 50).mean()), 4),
                        within_1=round(float((np.abs(d) <= 1).mean()), 4),
                        r207_win=round(float((a[ok] > 0).mean()), 4), baseline_win=round(float((b > 0).mean()), 4),
                        by_block={k: dict(r207=round(float(np.nansum(a[blk == k]))), base=round(float(b[blk == k].sum())))
                                  for k in D.BLOCK_NAMES})
    return out


# ------------------------------------------------------------------------------------------------ the run
def run():
    t0 = time.time()
    df, P = D.load()
    days = np.array(list(df.day))
    blk = df.block.values
    scored = blk != ""
    base1, base2 = df.net1.values.astype(float), df.net2.values.astype(float)
    pr = S.Pricer(P, df.er.values, df.sq.values, df.qty.values, df.dn.values, df.bse.values)
    G = S.grid()
    nets1, nets2, xr2 = {}, {}, {}
    for k, (vid, fam, axes, cell, desc, g) in enumerate(G):
        r1, r2 = pr.price(g, 1.0), pr.price(g, 2.0)
        nets1[vid], nets2[vid], xr2[vid] = r1["net"], r2["net"], r2["xr"]
        if k % 200 == 0:
            print(k, vid, round(time.time() - t0), flush=True)
    folds = D.folds(days)
    base_row = dict(vid="BASE", fam="BASE", desc="the app's exit (R186 engine, R202's trades): stop 15%, R51 ladder, "
                    "BE at +10%, L500, 30 min, 1-ITM", money="1ITM")
    base_row.update(block_stats(base2, base1, blk, base2))
    base_row.update(pooled(base2, days, scored))
    base_dd = base_row["max_dd"]
    base_row["overlaps"] = overlaps(df.und.values, df.dn.values, df.er.values, df.xr2.values, np.isfinite(base2))
    reg = [base_row]
    goal_grid: dict = {}
    for vid, fam, axes, cell, desc, g in G:
        n1, n2 = nets1[vid], nets2[vid]
        r = dict(vid=vid, fam=fam, desc=desc, money=D.MONEY_NAME[g["money"]], axes="/".join(axes), cell=json.dumps(cell))
        r.update(block_stats(n2, n1, blk, base2))
        r.update(pooled(n2, days, scored))
        r["net1x"] = round(float(np.nansum(n1[scored])))
        r["nofill"] = int((~np.isfinite(n2)).sum())
        r["t_vs_base"], r["p"], r["days"] = paired_p(n2, base2, days, scored)
        r["dd_ok"] = bool(r["max_dd"] <= base_dd)
        r["overlaps"] = overlaps(df.und.values, df.dn.values, df.er.values, xr2[vid], np.isfinite(n2))
        ws = [r[f"{b}_win"] for b in D.BLOCK_NAMES]
        r["min_win"] = min(w if w is not None else 0.0 for w in ws)
        r["min_net"] = min(r[f"{b}_net"] for b in D.BLOCK_NAMES)
        r["superseded"] = False
        goal_grid.setdefault((fam, g["money"]), {})[cell] = 1.0 if r["goal"] else 0.0
        reg.append(r)
    for r, (vid, fam, axes, cell, desc, g) in zip(reg[1:], G):
        r["neighbours_ok"] = bool(RB.neighbours_ok(goal_grid[(fam, g["money"])], cell))
    # E-WF: the walk-forward pick, each block scored with the variant chosen on its training span
    vids = [x[0] for x in G]
    pick = {}
    n2w = np.full(len(df), np.nan)
    n1w = np.full(len(df), np.nan)
    for name, tr, te in folds:
        v = train_pick(vids, nets2, base2, tr)
        pick[name] = v
        n2w[te], n1w[te] = nets2[v][te], nets1[v][te]
    w = dict(vid="E-WF", fam="E-WF", desc="walk-forward pick per block: " + json.dumps(pick), money="per block",
             axes="", cell="")
    w.update(block_stats(n2w, n1w, blk, base2))
    w.update(pooled(n2w, days, scored))
    w["net1x"] = round(float(np.nansum(n1w[scored])))
    w["nofill"] = int((~np.isfinite(n2w[scored])).sum())
    w["t_vs_base"], w["p"], w["days"] = paired_p(n2w, base2, days, scored)
    w["dd_ok"] = bool(w["max_dd"] <= base_dd)
    ws = [w[f"{b}_win"] for b in D.BLOCK_NAMES]
    w["min_win"] = min(x if x is not None else 0.0 for x in ws)
    w["min_net"] = min(w[f"{b}_net"] for b in D.BLOCK_NAMES)
    w["neighbours_ok"] = None
    w["superseded"] = False
    reg.append(w)
    R = pd.DataFrame(reg)
    tested = R.vid != "BASE"
    R["q_within_E"] = np.nan
    R.loc[tested, "q_within_E"] = RB.bh(R.loc[tested, "p"].values)
    cols = (["vid", "fam", "money", "desc", "goal", "neighbours_ok", "dd_ok", "net", "net_per_trade", "trades", "win", "pf",
             "max_dd", "payoff", "be_win", "avg_win", "avg_loss", "t_vs_base", "p", "q_within_E", "days", "net1x", "nofill",
             "overlaps", "min_win", "min_net"]
            + [f"{b}_{k}" for b in D.BLOCK_NAMES for k in ("trades", "win", "net", "net1x", "goal")]
            + ["axes", "cell", "superseded"])
    R = R[cols]
    R.to_csv(REGISTRY, index=False)
    # parity: the app's exit as R207's engine can express it, against R202's nets (1x) and R186's 2x
    par = parity(nets1[S.APPX_VID], nets2[S.APPX_VID], base1, base2, blk)
    # diagnostic written after the first result (not a registry row): where the gap comes from. R207's rupee lock is gross
    # over the raw fill; R186's L500 is net after charges, so a gross arm of about Rs 1,100 sits nearer the app's levels.
    diag = {}
    for name, g in (("APPX without the rupee lock", dict(S.APPX, rs_arm=0.0)),
                    ("APPX with a gross arm of Rs 1,100", dict(S.APPX, rs_arm=1100.0))):
        a = pr.price(g, 1.0)["net"]
        diag[name] = dict(net_1x=round(float(np.nansum(a))), mean_abs_gap=round(float(np.nanmean(np.abs(a - base1))), 1))
    a = pr.price(S.APPX, 1.0)
    diag["APPX same exit row as the baseline"] = round(float((a["xr"] == df.xr1.values).mean()), 4)
    diag["APPX gap on its lock exits"] = round(float(np.nansum((a["net"] - base1)[a["why"] == S.S6.R_LOCK])))
    par["diagnostic_after_result"] = diag
    var = R[tested & (R.fam != "E-WF")]
    meet = var[var.goal].sort_values("net", ascending=False)

    def brief(r):
        keep = ["vid", "net", "net_per_trade", "trades", "win", "pf", "max_dd", "payoff", "be_win", "p", "q_within_E",
                "neighbours_ok", "dd_ok", "net1x", "overlaps", "nofill"]
        out = {k: (None if pd.isna(r[k]) else (r[k].item() if hasattr(r[k], "item") else r[k])) for k in keep}
        out["blocks"] = {b: dict(trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                                 net1x=int(r[f"{b}_net1x"])) for b in D.BLOCK_NAMES}
        return out

    front = {}
    for lv in FRONTIER:
        ok = var[np.all([var[f"{b}_win"].fillna(0) >= lv - 1e-12 for b in D.BLOCK_NAMES], axis=0)]
        front[f"win_{int(lv * 100)}"] = brief(ok.sort_values("net", ascending=False).iloc[0]) if len(ok) else None
    base_blocks = {b: dict(trades=int(base_row[f"{b}_trades"]), win=base_row[f"{b}_win"], net2x=int(base_row[f"{b}_net"]),
                           net1x=int(base_row[f"{b}_net1x"])) for b in D.BLOCK_NAMES}
    res = dict(
        study="R209 family E (exits on the app's own R51 trades)", written="1 Dec 2026",
        rows=len(df), scored_rows=int(scored.sum()), variants=int(len(var)), variants_plus_wf=int(tested.sum()),
        meeting_goal=int(len(meet)), meeting_goal_with_neighbours=int((meet.neighbours_ok).sum()),
        meeting_goal_neighbours_dd=int((meet.neighbours_ok & meet.dd_ok).sum()),
        min_q_within_E=float(R.loc[tested, "q_within_E"].min()),
        baseline=dict(blocks=base_blocks, pooled={k: base_row[k] for k in ("trades", "net", "net_per_trade", "win", "pf",
                                                                             "max_dd", "payoff", "be_win")},
                      net1x_scored=round(float(base1[scored].sum()))),
        parity=par, top20=[brief(r) for _, r in meet.head(20).iterrows()], frontier=front,
        top10_by_net_all=[brief(r) | dict(goal=bool(r["goal"])) for _, r in
                          var.sort_values("net", ascending=False).head(10).iterrows()],
        baseline_overlaps=int(base_row["overlaps"]),
        wf=brief(R[R.vid == "E-WF"].iloc[0]) | dict(picks=pick),
        by_family={f: dict(rows=int((var.fam == f).sum()), goal=int(var[var.fam == f].goal.sum())) for f in
                   sorted(var.fam.unique())},
        notes=["2x = half-spread ticks doubled (R206 / R207); the baseline 2x is R186's engine at that SLIP on the same "
               "candidates", "net = pooled T1-T3 at 2x, 1 lot (= net per lot)",
               "p = one-sided paired day t of (variant - baseline) at 2x over T1-T3; q_within_E = BH within family E only",
               "overlaps = entries made while the variant still held the previous trade of that index (not re-walked); "
               "Amendment E assumed the app holds one R51 trade per index at a time, but the baseline's own trades overlap "
               "the same way (baseline_overlaps), so the column is for information only"],
        seconds=round(time.time() - t0))
    RESULTS.write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    rec = {vid: dict(fam=fam, desc=desc, axes=list(axes), cell=list(cell), recipe=g,
                     engine="r209esim.Pricer.price -> r207sim.simulate (Amendment C on), entry = the trade's fill row, "
                            "square-off = the trade's own row")
           for vid, fam, axes, cell, desc, g in G}
    rec["E-WF"] = dict(fam="E-WF", picks=pick)
    RECIPES.write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_with_neighbours", "seconds")}))
    return res


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
