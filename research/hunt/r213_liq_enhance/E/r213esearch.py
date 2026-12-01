"""R213 family E search (PREREG_E.md): exits on the app's own Liquidity 15+5 trades, priced by r213eprice at 1x, ticks-only
2x, the primary 2x (SLIP2) and the primary 2x at 2 whole lots, scored per block (T1 / T2 / T3) against the app's own exit
(R186's engine at SLIP2 with the levels at SLIP2, R202's trades; = R212's Liquidity 2x), with the paired one-sided day test
(sign flip, 10,000 flips), neighbours, the parity row, the two walk-forward picks (E-WF by net, E-WF-W by win rate), the
highest-win-rate rows that still beat the baseline's net in every block and the one-per-book diagnostic.

    python3 research/hunt/r213_liq_enhance/E/r213esearch.py run
    # -> E/registry.csv, E/results.json, E/recipes.json (small; the paths and nets stay in ~/.cache/iraalgo/r213/E)

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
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
import r213edata as D  # noqa: E402
from research.validation import robust as RB  # noqa: E402

CACHE = D.CACHE
REGISTRY = HERE / "registry.csv"
RESULTS = HERE / "results.json"
RECIPES = HERE / "recipes.json"
GOAL_WIN = 0.50
G65 = 0.65                                # Addendum 2 (Boss's Goal 65): win >= 65% and net > 0 in every block
FRONTIER = (0.50, 0.55, 0.60, 0.65)
NFLIP, SEED = 10_000, 2


# ------------------------------------------------------------------------------------------------ pure scoring
def block_stats(net2, net1, blk, base2, pre="") -> dict:
    """Per block: trades (filled), win (net > 0), net and 1x net; the goal per block against the baseline (win >=
    max(baseline's, 50%) and net > baseline's)."""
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


def g65(r: dict, pre: str = "") -> bool:
    """Goal 65 on a scored row's block columns: every block's win >= 65% and net > 0."""
    return all((r[f"{pre}{b}_win"] or 0.0) >= G65 - 1e-12 and r[f"{pre}{b}_net"] > 0 for b in D.BLOCK_NAMES)


def g65_pick(vids: list, nets2: dict, tr) -> str:
    """E-WF-65 (Addendum 2), training rows only: among rows with training win >= 65% and training net > 0, the highest
    training net; none: the highest training win with training net > 0 (none at all: the highest training net)."""
    best, best_q = None, None
    for vid in vids:
        x = nets2[vid][tr]
        x = x[np.isfinite(x)]
        if not len(x):
            continue
        s, w = float(x.sum()), float((x > 0).mean())
        q = (int(s > 0) + int(s > 0 and w >= G65 - 1e-12), s if w >= G65 - 1e-12 else w, s)
        if best_q is None or q > best_q:
            best, best_q = vid, q
    return best


def flip_signs(n_days: int, n: int = NFLIP, seed: int = SEED) -> np.ndarray:
    """The sign matrix robust.sign_flip_p draws for a series of n_days (same seed, same call), drawn once."""
    return np.random.default_rng(seed).choice((-1.0, 1.0), size=(n, n_days))


def sign_p(x, signs) -> float:
    """robust.sign_flip_p(x) with the signs drawn once (identical result; checked in the tests)."""
    x = np.asarray(x, float)
    null = (signs @ np.abs(x)) / len(x)
    return float((1 + (null >= x.mean() - 1e-9 * max(1.0, abs(x.mean()))).sum()) / (signs.shape[0] + 1))


def paired(net2, base2, days, scored, signs=None) -> tuple:
    """One-sided paired day test of (variant - baseline) over the scored rows: (t, p_t, p_flip, days). No fill = 0."""
    from scipy.stats import t as T
    v = np.where(np.isfinite(net2), net2, 0.0)[scored]
    b = np.where(np.isfinite(base2), base2, 0.0)[scored]
    dp = RB.day_pnl(v - b, np.asarray(days)[scored])
    td = RB.day_t(dp.values)
    pt = float(T.sf(td, len(dp) - 1)) if len(dp) > 1 and dp.std() > 0 else 1.0
    pf = sign_p(dp.values, signs) if signs is not None else RB.sign_flip_p(dp.values, NFLIP, SEED)
    return round(td, 3), pt, pf, int(len(dp))


def pooled(net2, days, scored) -> dict:
    """Pooled over the scored rows: net (1 lot = net per lot), per trade, win, PF, max DD, payoff, breakeven win."""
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


def group_order(keys: list, dn, er) -> np.ndarray:
    """Rows sorted by group key (tuple of arrays), day, entry row."""
    return np.lexsort((er, dn) + tuple(reversed(keys)))


def overlaps(order, gkey, er, xr, filled) -> int:
    """Entries made while the variant still held the previous filled trade of the same group (book or index) that day
    (entry row before its exit row). `order` sorts by group, day, entry row; gkey is the group-and-day id per row."""
    idx = order[filled[order]]
    if len(idx) < 2:
        return 0
    same = gkey[idx[1:]] == gkey[idx[:-1]]
    return int((same & (er[idx[1:]] < xr[idx[:-1]])).sum())


def one_per_group(order, gkey, er, xr, filled) -> np.ndarray:
    """The diagnostic (PREREG_E): keep an entry only if it fills at or after the last KEPT trade's exit row in its group
    (book and day), in entry order. Not a re-walk (a dropped entry's place is not given to anyone)."""
    keep = np.zeros(len(er), bool)
    last_g, last_x = None, -1
    for i in order:
        if not filled[i]:
            continue
        if gkey[i] != last_g:
            last_g, last_x = gkey[i], -1
        if er[i] >= last_x:
            keep[i] = True
            last_x = xr[i]
    return keep


def train_pick(vids: list, nets2: dict, base2, tr, by: str = "net") -> str:
    """The walk-forward pick on a training span (reads rows in `tr` only). by='net' (E-WF): among variants whose training
    win >= max(the baseline's, 50%) and training net > the baseline's, the highest training net; by='win' (E-WF-W): among
    variants whose training net > the baseline's, the highest training win (then net). None qualifying: the highest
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
        if by == "net":
            q = (w >= max(bw, GOAL_WIN) - 1e-12 and s > bs, s)
        else:
            q = (s > bs, w if s > bs else s, s)
        if best_q is None or q > best_q:
            best, best_q = vid, q
    return best


def parity(appx, base, blk) -> dict:
    out = {}
    for tag, a in appx.items():
        b = base[tag]
        ok = np.isfinite(a) & np.isfinite(b)
        d = a[ok] - b[ok]
        out[tag] = dict(rows=int(len(b)), filled=int(ok.sum()), r213_net=round(float(a[ok].sum())),
                        baseline_net=round(float(b[ok].sum())), total_gap=round(float(d.sum())),
                        mean_abs_gap=round(float(np.abs(d).mean()), 1), within_50=round(float((np.abs(d) <= 50).mean()), 4),
                        r213_win=round(float((a[ok] > 0).mean()), 4), baseline_win=round(float((b[ok] > 0).mean()), 4),
                        by_block={k: dict(r213=round(float(np.nansum(a[blk == k]))), base=round(float(np.nansum(b[blk == k]))))
                                  for k in D.BLOCK_NAMES})
    return out


# ------------------------------------------------------------------------------------------------ the run
def run():
    t0 = time.time()
    os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE / "numba"))
    import r213esim as S
    df, _ = D.load()
    days = np.array(list(df.day))
    blk = df.block.values
    scored = blk != ""
    base1, base2, base2t, base2k = (df[k].values.astype(float) for k in ("net1", "net2", "net2t", "net2_k2"))
    assert np.isfinite(base2).all() and np.isfinite(base2t).all() and np.isfinite(base2k).all()
    z = np.load(CACHE / "enets.npz")
    G = S.grid()
    vids = [x[0] for x in G]
    assert list(z["vids"]) == vids
    N1, NT, N2, N2K = (z[k] for k in ("n1", "ntk", "ns2", "ns2k2"))
    X2 = z["xr_ns2"]
    nets2 = {v: N2[j] for j, v in enumerate(vids)}
    vix = {v: j for j, v in enumerate(vids)}
    und, dn, er, book = df.und.values, df.dn.values, df.er.values, df.book.values
    order_b = group_order([und, book], dn, er)
    order_i = group_order([und], dn, er)
    gk_b = np.array([f"{a}|{b}|{c}" for a, b, c in zip(und, book, dn)])
    gk_i = np.array([f"{a}|{c}" for a, c in zip(und, dn)])
    n_days = len(RB.day_pnl(np.zeros(int(scored.sum())), days[scored]))
    signs = flip_signs(n_days)
    base_row = dict(vid="BASE", fam="BASE", desc="the app's exit (R186 engine at SLIP2, levels at SLIP2, R202's trades): "
                    "stop 15%, 20 min unless +5%, index exits, BE at +10%, LBE (+Rs 1,000 net -> BE), 1-ITM", money="1ITM")
    base_row.update(block_stats(base2, base1, blk, base2))
    base_row.update(block_stats(base2t, None, blk, base2t, pre="tk_"))
    base_row.update(block_stats(base2k, None, blk, base2k, pre="k2_"))
    base_row.update(pooled(base2, days, scored))
    base_row["net1x"] = round(float(base1[scored].sum()))
    base_row["net_tk"] = round(float(base2t[scored].sum()))
    base_row["net_k2"] = round(float(base2k[scored].sum()))
    filled_b = np.isfinite(base2)
    base_row["overlaps_book"] = overlaps(order_b, gk_b, er, df.xr2.values, filled_b)
    base_row["overlaps_index"] = overlaps(order_i, gk_i, er, df.xr2.values, filled_b)
    base_dd = base_row["max_dd"]
    named = {v: k for k, v in S.NAMED.items()}

    def score(n1, n2, nt, n2k, xr):
        r = {}
        r.update(block_stats(n2, n1, blk, base2))
        r.update(block_stats(nt, None, blk, base2t, pre="tk_"))
        r.update(block_stats(n2k, None, blk, base2k, pre="k2_"))
        r.update(pooled(n2, days, scored))
        r["net1x"] = round(float(np.nansum(n1[scored])))
        r["net_tk"] = round(float(np.nansum(nt[scored])))
        r["net_k2"] = round(float(np.nansum(n2k[scored])))
        r["nofill"] = int((~np.isfinite(n2[scored])).sum())
        r["t_vs_base"], r["p_t"], r["p"], r["days"] = paired(n2, base2, days, scored, signs)
        r["p_k2"] = paired(n2k, base2k, days, scored, signs)[2]
        r["dd_ok"] = bool(r["max_dd"] <= base_dd)
        f = np.isfinite(n2)
        r["overlaps_book"] = overlaps(order_b, gk_b, er, xr, f)
        r["overlaps_index"] = overlaps(order_i, gk_i, er, xr, f)
        ws = [r[f"{b}_win"] for b in D.BLOCK_NAMES]
        r["min_win"] = min(w if w is not None else 0.0 for w in ws)
        r["min_win_gain"] = round(min((r[f"{b}_win"] or 0.0) - base_row[f"{b}_win"] for b in D.BLOCK_NAMES), 4)
        r["min_net_gain"] = min(r[f"{b}_net"] - base_row[f"{b}_net"] for b in D.BLOCK_NAMES)
        r["beats_net_all"] = all(r[f"{b}_beats_net"] for b in D.BLOCK_NAMES)
        r["g65"], r["tk_g65"], r["k2_g65"] = g65(r), g65(r, "tk_"), g65(r, "k2_")
        r["pos_all"] = all(r[f"{b}_net"] > 0 for b in D.BLOCK_NAMES)
        return r

    reg = [base_row]
    goal_grid: dict = {}
    g65_grid: dict = {}
    for j, (vid, fam, axes, cell, desc, g) in enumerate(G):
        r = dict(vid=vid, fam=fam, desc=desc, money=D.MONEY_NAME[g["money"]], ix=S.IXN[g["ix"]], axes="/".join(axes),
                 cell=json.dumps(cell), named=named.get(vid, ""))
        r.update(score(N1[j].astype(float), N2[j], NT[j].astype(float), N2K[j].astype(float), X2[j].astype(int)))
        goal_grid.setdefault((fam, g["money"], g["ix"]), {})[cell] = 1.0 if r["goal"] else 0.0
        g65_grid.setdefault((fam, g["money"], g["ix"]), {})[cell] = 1.0 if r["g65"] else 0.0
        reg.append(r)
        if j % 2000 == 0:
            print(j, round(time.time() - t0), flush=True)
    for r, (vid, fam, axes, cell, desc, g) in zip(reg[1:], G):
        r["neighbours_ok"] = bool(RB.neighbours_ok(goal_grid[(fam, g["money"], g["ix"])], cell))
        r["g65_neighbours_ok"] = bool(RB.neighbours_ok(g65_grid[(fam, g["money"], g["ix"])], cell))
    # the walk-forward picks: each block scored with the variant chosen on its training span only (primary 2x, 1 lot)
    picks = {}
    for tag, by in (("E-WF", "net"), ("E-WF-W", "win"), ("E-WF-65", "g65")):
        pick = {}
        a1, a2, at, ak = (np.full(len(df), np.nan) for _ in range(4))
        ax = np.full(len(df), -1)
        for name, tr, te in D.folds(days):
            v = g65_pick(vids, nets2, tr) if by == "g65" else train_pick(vids, nets2, base2, tr, by)
            pick[name] = v
            j = vix[v]
            a1[te], a2[te], at[te], ak[te], ax[te] = N1[j][te], N2[j][te], NT[j][te], N2K[j][te], X2[j][te]
        w = dict(vid=tag, fam=tag, desc=f"walk-forward pick per block (by {by}): " + json.dumps(pick), money="per block",
                 ix="", axes="", cell="", named="")
        w.update(score(a1, a2, at, ak, ax))
        w["neighbours_ok"] = None
        w["g65_neighbours_ok"] = None
        reg.append(w)
        picks[tag] = pick
    R = pd.DataFrame(reg)
    tested = R.vid != "BASE"
    R["q_within_E"] = np.nan
    R.loc[tested, "q_within_E"] = RB.bh(R.loc[tested, "p"].values)
    cols = (["vid", "fam", "money", "ix", "named", "desc", "goal", "tk_goal", "k2_goal", "neighbours_ok", "dd_ok",
             "g65", "tk_g65", "k2_g65", "g65_neighbours_ok", "pos_all",
             "beats_net_all", "net", "net_per_trade", "trades", "win", "pf", "max_dd", "payoff", "be_win", "avg_win",
             "avg_loss", "t_vs_base", "p", "p_t", "p_k2", "q_within_E", "days", "net1x", "net_tk", "net_k2", "nofill",
             "overlaps_book", "overlaps_index", "min_win", "min_win_gain", "min_net_gain"]
            + [f"{b}_{k}" for b in D.BLOCK_NAMES for k in ("trades", "win", "net", "net1x", "goal", "beats_net")]
            + [f"tk_{b}_{k}" for b in D.BLOCK_NAMES for k in ("win", "net")]
            + [f"k2_{b}_{k}" for b in D.BLOCK_NAMES for k in ("win", "net")]
            + ["axes", "cell"])
    R = R[cols]
    R.to_csv(REGISTRY, index=False)
    appx = {k: z[k + "_appx"].astype(float) for k in ("n1", "ntk", "ns2", "ns2k2")}
    par = parity(appx, {"n1": base1, "ntk": base2t, "ns2": base2, "ns2k2": base2k}, blk)
    var = R[tested & ~R.fam.isin(["E-WF", "E-WF-W", "E-WF-65"])]
    meet = var[var.goal].sort_values("net", ascending=False)

    def brief(r):
        keep = ["vid", "named", "net", "net_per_trade", "trades", "win", "pf", "max_dd", "payoff", "be_win", "p", "p_t",
                "p_k2", "q_within_E", "goal", "tk_goal", "k2_goal", "neighbours_ok", "dd_ok", "net1x", "net_tk", "net_k2",
                "overlaps_book", "overlaps_index", "nofill", "g65", "tk_g65", "k2_g65", "g65_neighbours_ok", "min_win"]
        out = {k: (None if pd.isna(r[k]) else (r[k].item() if hasattr(r[k], "item") else r[k])) for k in keep}
        out["vs_base"] = int(r["net"] - base_row["net"])
        out["blocks"] = {b: dict(trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                                 vs_base=int(r[f"{b}_net"] - base_row[f"{b}_net"]), net1x=int(r[f"{b}_net1x"]),
                                 k2_win=r[f"k2_{b}_win"], k2_net=int(r[f"k2_{b}_net"]))
                         for b in D.BLOCK_NAMES}
        return out

    front = {}
    for lv in FRONTIER:
        ok = var[np.all([var[f"{b}_win"].fillna(0) >= lv - 1e-12 for b in D.BLOCK_NAMES], axis=0)]
        front[f"win_{int(lv * 100)}"] = brief(ok.sort_values("net", ascending=False).iloc[0]) if len(ok) else None
    m65 = var[var.g65].sort_values("net", ascending=False)
    posw = var[var.pos_all].sort_values(["min_win", "net"], ascending=False)
    beat = var[var.beats_net_all].sort_values(["min_win", "net"], ascending=False)
    lift = var[(var.min_win_gain >= 0.10 - 1e-12) & (var.net >= base_row["net"])].sort_values(["min_win", "net"],
                                                                                                ascending=False)
    top_block = {}
    for b in D.BLOCK_NAMES:
        top_block[b] = [dict(vid=r.vid, trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                             vs_base=int(r[f"{b}_net"] - base_row[f"{b}_net"]), goal_block=bool(r[f"{b}_goal"]))
                        for _, r in var.sort_values(f"{b}_net", ascending=False).head(5).iterrows()]
        top_block[b + "_by_win_beating_net"] = [
            dict(vid=r.vid, trades=int(r[f"{b}_trades"]), win=r[f"{b}_win"], net=int(r[f"{b}_net"]),
                 vs_base=int(r[f"{b}_net"] - base_row[f"{b}_net"]))
            for _, r in var[var[f"{b}_beats_net"]].sort_values([f"{b}_win", f"{b}_net"], ascending=False).head(5).iterrows()]
    base_blocks = {b: dict(trades=int(base_row[f"{b}_trades"]), win=base_row[f"{b}_win"], net2x=int(base_row[f"{b}_net"]),
                           net1x=int(base_row[f"{b}_net1x"]), win_tk=base_row[f"tk_{b}_win"], net_tk=int(base_row[f"tk_{b}_net"]),
                           win_k2=base_row[f"k2_{b}_win"], net_k2=int(base_row[f"k2_{b}_net"]))
                   for b in D.BLOCK_NAMES}
    # the one-per-book diagnostic on the goal rows and the top win rows (PREREG_E)
    diag_vids = list(dict.fromkeys(list(meet.vid) + list(m65.head(15).vid) + list(posw.head(10).vid) + list(beat.head(15).vid) + list(lift.head(15).vid)
                                   + list(S.NAMED.values())))
    diag = {}
    for v in diag_vids:
        j = vix[v]
        f = np.isfinite(N2[j])
        keep = one_per_group(order_b, gk_b, er, X2[j].astype(int), f)
        n2 = np.where(keep, N2[j], np.nan)
        n2k = np.where(keep, N2K[j].astype(float), np.nan)
        s = block_stats(n2, None, blk, base2)
        p = pooled(n2, days, scored)
        diag[v] = dict(goal=s["goal"], kept=int(keep[scored].sum()), dropped=int((f & ~keep)[scored].sum()),
                       net=p["net"], win=p["win"], max_dd=p["max_dd"],
                       p=paired(n2, base2, days, scored, signs)[2], net_k2=round(float(np.nansum(n2k[scored]))),
                       blocks={b: dict(win=s[f"{b}_win"], net=s[f"{b}_net"],
                                       vs_base=int(s[f"{b}_net"] - base_row[f"{b}_net"])) for b in D.BLOCK_NAMES})
    (HERE / "diag.json").write_text(json.dumps(diag, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    res = dict(
        study="R213 family E (exits on the app's own Liquidity 15+5 trades)", written="1 Dec 2026",
        rows=len(df), scored_rows=int(scored.sum()), variants=int(len(var)), variants_plus_wf=int(tested.sum()),
        meeting_goal=int(len(meet)), meeting_goal_tk=int(var.tk_goal.sum()), meeting_goal_k2=int(var.k2_goal.sum()),
        meeting_goal_with_neighbours=int(meet.neighbours_ok.sum()),
        meeting_goal_neighbours_dd=int((meet.neighbours_ok & meet.dd_ok).sum()),
        meeting_goal_one_per_book=int(sum(diag[v]["goal"] for v in meet.vid)),
        beat_net_every_block=int(len(beat)),
        goal65=dict(rows=int(len(m65)), rows_tk=int(var.tk_g65.sum()), rows_k2=int(var.k2_g65.sum()),
                    with_neighbours=int(m65.g65_neighbours_ok.sum()) if len(m65) else 0,
                    top=[brief(r) for _, r in m65.head(15).iterrows()],
                    highest_min_win_positive_every_block=[brief(r) for _, r in posw.head(15).iterrows()],
                    by_family={f: int(var[var.fam == f].g65.sum()) for f in sorted(var.fam.unique())}), lift_10pt_keep_net=int(len(lift)),
        min_p=float(var.p.min()), min_q_within_E=float(R.loc[tested, "q_within_E"].min()),
        baseline=dict(blocks=base_blocks, pooled={k: base_row[k] for k in ("trades", "net", "net_per_trade", "win", "pf",
                                                                             "max_dd", "payoff", "be_win")},
                      net1x_scored=base_row["net1x"], net_tk_scored=base_row["net_tk"], net_k2_scored=base_row["net_k2"],
                      overlaps_book=base_row["overlaps_book"], overlaps_index=base_row["overlaps_index"],
                      all_rows=dict(net1x=round(float(base1.sum())), net2x=round(float(base2.sum())),
                                    net2x_k2=round(float(base2k.sum())), r212_liq_2x=143311)),
        parity=par, top20_goal=[brief(r) for _, r in meet.head(20).iterrows()], frontier=front,
        highest_win_beating_base_every_block=[brief(r) for _, r in beat.head(15).iterrows()],
        win_lift_10pt_keeping_net=[brief(r) for _, r in lift.head(10).iterrows()],
        top10_by_net_all=[brief(r) for _, r in var.sort_values("net", ascending=False).head(10).iterrows()],
        top5_per_block=top_block,
        named={k: brief(R[R.vid == v].iloc[0]) for k, v in S.NAMED.items()} | {"APPX (parity row)": brief(
            R[R.vid == S.APPX_VID].iloc[0])},
        wf={t: brief(R[R.vid == t].iloc[0]) | dict(picks=picks[t]) for t in picks},
        by_family={f: dict(rows=int((var.fam == f).sum()), goal=int(var[var.fam == f].goal.sum()),
                           beat_net_all=int(var[var.fam == f].beats_net_all.sum())) for f in sorted(var.fam.unique())},
        by_ix={x: dict(rows=int((var.ix == x).sum()), goal=int(var[var.ix == x].goal.sum()),
                       beat_net_all=int(var[var.ix == x].beats_net_all.sum())) for x in ("ix", "noix")},
        notes=["primary 2x = R186's engine at SLIP2 with the levels at SLIP2 for the baseline (= R212's Liquidity 2x) and "
               "r213esim at SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks, padded breakeven) for the variants; "
               "tk_* = ticks-only 2x; k2_* = 2 whole lots at the primary 2x against the baseline at 2 lots",
               "net = pooled T1-T3 at the primary 2x, 1 lot (= net per lot)",
               "p = one-sided sign-flip paired day test (10,000 flips, seed 2) of (variant - baseline) at 2x over T1-T3 "
               "days with a baseline trade; p_t = Student t; p_k2 = the same at 2 lots; q_within_E = BH within family E "
               "only (the cross-family BH is done at the end)",
               "overlaps_book / overlaps_index = entries made while the variant still held the previous trade of that "
               "book / index that day (not re-walked); diag.json = the one-per-book diagnostic"],
        seconds=round(time.time() - t0))
    RESULTS.write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    rec = {vid: dict(fam=fam, desc=desc, axes=list(axes), cell=list(cell), recipe=g,
                     engine="r213esim.Pricer.price -> r213esim.simulate (R207 Amendment C, fx, need, padded BE), entry = "
                            "the trade's fill row, square-off = the trade's own row")
           for vid, fam, axes, cell, desc, g in G}
    for t in picks:
        rec[t] = dict(fam=t, picks=picks[t])
    RECIPES.write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_with_neighbours",
                                          "beat_net_every_block", "lift_10pt_keep_net", "seconds")}))
    return res


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
