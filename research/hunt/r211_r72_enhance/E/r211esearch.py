"""R211 family E search (PREREG_E.md): exits on the app's own R72 trades, priced by r211eprice at 1x, ticks-only 2x and the
primary 2x (SLIP2), scored per block (T1 / T2 / T3) against the app's own exit (R186's engine, R202's trades at SLIP2),
with the paired one-sided day test (sign flip, 10,000 flips), neighbours, the parity row, the walk-forward pick and the
highest-win-rate rows that still beat the baseline's net in every block.

    python3 research/hunt/r211_r72_enhance/E/r211esearch.py run
    # -> E/registry.csv, E/results.json, E/recipes.json (small; the paths and nets stay in ~/.cache/iraalgo/r211/E)

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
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
import r211edata as D  # noqa: E402
from research.validation import robust as RB  # noqa: E402

CACHE = D.CACHE
REGISTRY = HERE / "registry.csv"
RESULTS = HERE / "results.json"
RECIPES = HERE / "recipes.json"
GOAL_WIN = 0.60
FRONTIER = (0.60, 0.65, 0.70, 0.75)
NFLIP, SEED = 10_000, 2


# ------------------------------------------------------------------------------------------------ pure scoring
def block_stats(net2, net1, blk, base2, pre="") -> dict:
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
        out[f"{pre}{b}_trades"], out[f"{pre}{b}_win"], out[f"{pre}{b}_net"] = n, (round(w, 4) if w is not None else None), round(s)
        if net1 is not None:
            out[f"{b}_net1x"] = round(float(np.nansum(net1[m])))
        out[f"{pre}{b}_goal"] = bool(ok)
        out[f"{pre}{b}_beats_net"] = bool(n > 0 and s > bs)
        goal &= ok
    out[f"{pre}goal"] = bool(goal)
    return out


def flip_signs(n_days: int, n: int = NFLIP, seed: int = SEED) -> np.ndarray:
    """The sign matrix robust.sign_flip_p draws for a series of n_days (same seed, same call), drawn once."""
    return np.random.default_rng(seed).choice((-1.0, 1.0), size=(n, n_days))


def sign_p(x, signs) -> float:
    """robust.sign_flip_p(x) with the signs drawn once (identical result; checked in the tests)."""
    x = np.asarray(x, float)
    null = (signs * np.abs(x)).mean(axis=1)
    return float((1 + (null >= x.mean()).sum()) / (signs.shape[0] + 1))


def paired(net2, base2, days, scored, signs=None) -> tuple:
    """One-sided paired day test of (variant - baseline) at 2x over the scored rows: (t, p_t, p_flip, days). No fill = 0."""
    from scipy.stats import t as T
    v = np.where(np.isfinite(net2), net2, 0.0)[scored]
    b = np.where(np.isfinite(base2), base2, 0.0)[scored]
    dp = RB.day_pnl(v - b, np.asarray(days)[scored])
    td = RB.day_t(dp.values)
    pt = float(T.sf(td, len(dp) - 1)) if len(dp) > 1 and dp.std() > 0 else 1.0
    pf = sign_p(dp.values, signs) if signs is not None else RB.sign_flip_p(dp.values, NFLIP, SEED)
    return round(td, 3), pt, pf, int(len(dp))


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
    exit row). Entries are not re-walked (PREREG_E)."""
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


def train_pick(vids: list, nets2: dict, base2, tr) -> str:
    """The walk-forward pick on a training span (reads rows in `tr` only): among variants whose training win (2x) >=
    max(the baseline's, 60%) and training net > the baseline's, the highest training net; none qualifying: the highest
    training net."""
    bw = float((base2[tr & np.isfinite(base2)] > 0).mean())
    bs = float(np.nansum(base2[tr]))
    best, best_q = None, None
    for vid in vids:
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
    for tag, a, b in (("1x", appx1, net1), ("2x_slip2", appx2, net2)):
        ok = np.isfinite(a) & np.isfinite(b)
        d = a[ok] - b[ok]
        out[tag] = dict(rows=int(len(b)), filled=int(ok.sum()), r207_net=round(float(a[ok].sum())),
                        baseline_net=round(float(b[ok].sum())), total_gap=round(float(d.sum())),
                        mean_abs_gap=round(float(np.abs(d).mean()), 1), within_50=round(float((np.abs(d) <= 50).mean()), 4),
                        r207_win=round(float((a[ok] > 0).mean()), 4), baseline_win=round(float((b[ok] > 0).mean()), 4),
                        by_block={k: dict(r207=round(float(np.nansum(a[blk == k]))), base=round(float(np.nansum(b[blk == k]))))
                                  for k in D.BLOCK_NAMES})
    return out


# ------------------------------------------------------------------------------------------------ the run
def run():
    t0 = time.time()
    sys.path.insert(0, str(HERE.parents[1] / "r207_r52_winrate65"))
    sys.path.insert(0, str(HERE.parents[1] / "r206_r52_enhance"))
    import os
    os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE / "numba_std"))
    import r211esim as S
    df, _ = D.load()
    days = np.array(list(df.day))
    blk = df.block.values
    scored = blk != ""
    base1, base2, base2t = (df[k].values.astype(float) for k in ("net1", "net2", "net2t"))
    assert np.isfinite(base2).all() and np.isfinite(base2t).all(), "baseline 2x missing on some rows"
    zs, z2 = np.load(CACHE / "enets_std.npz"), np.load(CACHE / "enets_slip2.npz")
    G = S.grid()
    vids = [x[0] for x in G]
    assert list(zs["vids"]) == vids and list(z2["vids"]) == vids
    nets1 = dict(zip(vids, zs["n1"]))
    netst = dict(zip(vids, zs["ntk"]))
    nets2 = dict(zip(vids, z2["ns2"]))
    xr2 = dict(zip(vids, z2["xr_ns2"]))
    und, dn, er = df.und.values, df.dn.values, df.er.values
    n_days = len(RB.day_pnl(np.zeros(int(scored.sum())), days[scored]))
    signs = flip_signs(n_days)
    base_row = dict(vid="BASE", fam="BASE", desc="the app's exit (R186 engine at SLIP2, R202's trades): stop 15%, R72 "
                    "ladder, BE at +10%, L500, 30 min, 1-ITM", money="1ITM")
    base_row.update(block_stats(base2, base1, blk, base2))
    base_row.update(block_stats(base2t, None, blk, base2t, pre="tk_"))
    base_row.update(pooled(base2, days, scored))
    base_row["net1x"] = round(float(base1[scored].sum()))
    base_row["net_tk"] = round(float(base2t[scored].sum()))
    base_row["overlaps"] = overlaps(und, dn, er, df.xr2.values, np.isfinite(base2))
    base_dd = base_row["max_dd"]
    named = {v: k for k, v in S.NAMED.items()}
    reg = [base_row]
    goal_grid: dict = {}
    for vid, fam, axes, cell, desc, g in G:
        n1, n2, nt = nets1[vid], nets2[vid], netst[vid]
        r = dict(vid=vid, fam=fam, desc=desc, money=D.MONEY_NAME[g["money"]], axes="/".join(axes), cell=json.dumps(cell),
                 named=named.get(vid, ""))
        r.update(block_stats(n2, n1, blk, base2))
        r.update(block_stats(nt, None, blk, base2t, pre="tk_"))
        r.update(pooled(n2, days, scored))
        r["net1x"] = round(float(np.nansum(n1[scored])))
        r["net_tk"] = round(float(np.nansum(nt[scored])))
        r["nofill"] = int((~np.isfinite(n2[scored])).sum())
        r["t_vs_base"], r["p_t"], r["p"], r["days"] = paired(n2, base2, days, scored, signs)
        r["dd_ok"] = bool(r["max_dd"] <= base_dd)
        r["overlaps"] = overlaps(und, dn, er, xr2[vid], np.isfinite(n2))
        ws = [r[f"{b}_win"] for b in D.BLOCK_NAMES]
        r["min_win"] = min(w if w is not None else 0.0 for w in ws)
        r["min_net_gain"] = min(r[f"{b}_net"] - base_row[f"{b}_net"] for b in D.BLOCK_NAMES)
        r["beats_net_all"] = all(r[f"{b}_beats_net"] for b in D.BLOCK_NAMES)
        goal_grid.setdefault((fam, g["money"]), {})[cell] = 1.0 if r["goal"] else 0.0
        reg.append(r)
    for r, (vid, fam, axes, cell, desc, g) in zip(reg[1:], G):
        r["neighbours_ok"] = bool(RB.neighbours_ok(goal_grid[(fam, g["money"])], cell))
    # E-WF: each block scored with the variant chosen on its training span only (primary 2x)
    pick = {}
    n2w, n1w, ntw = (np.full(len(df), np.nan) for _ in range(3))
    xrw = np.full(len(df), -1)
    for name, tr, te in D.folds(days):
        v = train_pick(vids, nets2, base2, tr)
        pick[name] = v
        n2w[te], n1w[te], ntw[te], xrw[te] = nets2[v][te], nets1[v][te], netst[v][te], xr2[v][te]
    w = dict(vid="E-WF", fam="E-WF", desc="walk-forward pick per block: " + json.dumps(pick), money="per block", axes="",
             cell="", named="")
    w.update(block_stats(n2w, n1w, blk, base2))
    w.update(block_stats(ntw, None, blk, base2t, pre="tk_"))
    w.update(pooled(n2w, days, scored))
    w["net1x"] = round(float(np.nansum(n1w[scored])))
    w["net_tk"] = round(float(np.nansum(ntw[scored])))
    w["nofill"] = int((~np.isfinite(n2w[scored])).sum())
    w["t_vs_base"], w["p_t"], w["p"], w["days"] = paired(n2w, base2, days, scored, signs)
    w["dd_ok"] = bool(w["max_dd"] <= base_dd)
    w["overlaps"] = overlaps(und, dn, er, xrw, np.isfinite(n2w))
    w["min_win"] = min(w[f"{b}_win"] or 0.0 for b in D.BLOCK_NAMES)
    w["min_net_gain"] = min(w[f"{b}_net"] - base_row[f"{b}_net"] for b in D.BLOCK_NAMES)
    w["beats_net_all"] = all(w[f"{b}_beats_net"] for b in D.BLOCK_NAMES)
    w["neighbours_ok"] = None
    reg.append(w)
    R = pd.DataFrame(reg)
    tested = R.vid != "BASE"
    R["q_within_E"] = np.nan
    R.loc[tested, "q_within_E"] = RB.bh(R.loc[tested, "p"].values)
    cols = (["vid", "fam", "money", "named", "desc", "goal", "tk_goal", "neighbours_ok", "dd_ok",
             "beats_net_all", "net", "net_per_trade", "trades", "win", "pf", "max_dd", "payoff", "be_win", "avg_win",
             "avg_loss", "t_vs_base", "p", "p_t", "q_within_E", "days", "net1x", "net_tk", "nofill", "overlaps", "min_win",
             "min_net_gain"]
            + [f"{b}_{k}" for b in D.BLOCK_NAMES for k in ("trades", "win", "net", "net1x", "goal")]
            + [f"tk_{b}_{k}" for b in D.BLOCK_NAMES for k in ("win", "net")]
            + ["axes", "cell"])
    R = R[cols]
    R.to_csv(REGISTRY, index=False)
    par = parity(zs["n1_appx"], z2["ns2_appx"], base1, base2, blk)
    var = R[tested & (R.fam != "E-WF")]
    meet = var[var.goal].sort_values("net", ascending=False)

    def brief(r):
        keep = ["vid", "named", "net", "net_per_trade", "trades", "win", "pf", "max_dd", "payoff", "be_win", "p", "p_t",
                "q_within_E", "goal", "tk_goal", "neighbours_ok", "dd_ok", "net1x", "net_tk", "overlaps", "nofill"]
        out = {k: (None if pd.isna(r[k]) else (r[k].item() if hasattr(r[k], "item") else r[k])) for k in keep}
        out["blocks"] = {b: dict(trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                                 vs_base=int(r[f"{b}_net"] - base_row[f"{b}_net"]), net1x=int(r[f"{b}_net1x"]))
                         for b in D.BLOCK_NAMES}
        return out

    front = {}
    for lv in FRONTIER:
        ok = var[np.all([var[f"{b}_win"].fillna(0) >= lv - 1e-12 for b in D.BLOCK_NAMES], axis=0)]
        front[f"win_{int(lv * 100)}"] = brief(ok.sort_values("net", ascending=False).iloc[0]) if len(ok) else None
    beat = var[var.beats_net_all].sort_values(["min_win", "net"], ascending=False)
    top_block = {}
    for b in D.BLOCK_NAMES:
        top_block[b] = [dict(vid=r.vid, trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                             vs_base=int(r[f"{b}_net"] - base_row[f"{b}_net"]), goal_block=bool(r[f"{b}_goal"]))
                        for _, r in var.sort_values(f"{b}_net", ascending=False).head(5).iterrows()]
    base_blocks = {b: dict(trades=int(base_row[f"{b}_trades"]), win=base_row[f"{b}_win"], net2x=int(base_row[f"{b}_net"]),
                           net1x=int(base_row[f"{b}_net1x"]), win_tk=base_row[f"tk_{b}_win"], net_tk=int(base_row[f"tk_{b}_net"]))
                   for b in D.BLOCK_NAMES}
    res = dict(
        study="R211 family E (exits on the app's own R72 trades)", written="1 Dec 2026",
        rows=len(df), scored_rows=int(scored.sum()), variants=int(len(var)), variants_plus_wf=int(tested.sum()),
        meeting_goal=int(len(meet)), meeting_goal_tk=int(var.tk_goal.sum()),
        meeting_goal_with_neighbours=int(meet.neighbours_ok.sum()),
        meeting_goal_neighbours_dd=int((meet.neighbours_ok & meet.dd_ok).sum()),
        beat_net_every_block=int(len(beat)),
        min_p=float(var.p.min()), min_q_within_E=float(R.loc[tested, "q_within_E"].min()),
        baseline=dict(blocks=base_blocks, pooled={k: base_row[k] for k in ("trades", "net", "net_per_trade", "win", "pf",
                                                                             "max_dd", "payoff", "be_win")},
                      net1x_scored=base_row["net1x"], net_tk_scored=base_row["net_tk"], overlaps=base_row["overlaps"]),
        parity=par, top20_goal=[brief(r) for _, r in meet.head(20).iterrows()], frontier=front,
        highest_win_beating_base_every_block=[brief(r) for _, r in beat.head(15).iterrows()],
        top10_by_net_all=[brief(r) for _, r in var.sort_values("net", ascending=False).head(10).iterrows()],
        top5_per_block=top_block,
        named={k: brief(R[R.vid == v].iloc[0]) for k, v in S.NAMED.items()} | {"APPX (parity row)": brief(
            R[R.vid == S.APPX_VID].iloc[0])},
        wf=brief(R[R.vid == "E-WF"].iloc[0]) | dict(picks=pick),
        by_family={f: dict(rows=int((var.fam == f).sum()), goal=int(var[var.fam == f].goal.sum()),
                           beat_net_all=int(var[var.fam == f].beats_net_all.sum())) for f in sorted(var.fam.unique())},
        notes=["primary 2x = R186's engine at SLIP2 for the baseline (E.SLIP = SLIP2) and r206sim's FB / FS / FST at SLIP2 "
               "with two half-spread ticks for the variants (R209 C's method); tk_* = ticks-only 2x",
               "net = pooled T1-T3 at the primary 2x, 1 lot (= net per lot)",
               "p = one-sided sign-flip paired day test (10,000 flips, seed 2) of (variant - baseline) at 2x over T1-T3 "
               "days with a baseline trade; p_t = Student t; q_within_E = BH within family E only (the cross-family BH is "
               "done at the end)",
               "overlaps = entries made while the variant still held the previous trade of that index (not re-walked); "
               "the baseline's own overlaps are in baseline.overlaps"],
        seconds=round(time.time() - t0))
    RESULTS.write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    rec = {vid: dict(fam=fam, desc=desc, axes=list(axes), cell=list(cell), recipe=g,
                     engine="r211esim.Pricer.price -> r207sim.simulate (Amendment C on), entry = the trade's fill row, "
                            "square-off = the trade's own row")
           for vid, fam, axes, cell, desc, g in G}
    rec["E-WF"] = dict(fam="E-WF", picks=pick)
    RECIPES.write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_with_neighbours",
                                          "beat_net_every_block", "seconds")}))
    return res


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
