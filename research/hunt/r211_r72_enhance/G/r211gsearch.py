"""R211 family G (PREREG_G.md): entry gates as rules on the app's own R72 trades. Mirrors R209 G (r209gsearch.py).

    python3 research/hunt/r211_r72_enhance/G/r211gdata.py join        # first (walk and feats before it, see that file)
    python3 research/hunt/r211_r72_enhance/G/r211gsearch.py            # G/registry.csv, G/results.json, G/recipes.json

A gate keeps or skips one of the app's R72 trades from features read at its signal minute (R72's breadth Donchian-20
break on the index's 5-minute bars; only the option is bought). A skipped trade is removed; nothing is re-walked. A trade whose feature is
missing is taken. Quantile thresholds are read per block from that block's training rows only (expanding from 20 Nov 2024,
5-trading-day embargo); pairs come from each block's own best 8 singles on its training rows. Win = 2x net > 0 (1 lot).
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from research.validation import robust as RB  # noqa: E402

TRADES = Path("~/.cache/iraalgo/r211/G/trades.parquet").expanduser()
START = date(2024, 11, 20)
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
EMBARGO = 5
QS = (0.20, 1 / 3, 0.50, 2 / 3, 0.80)
QN = ("q20", "q33", "q50", "q67", "q80")
MIN_KEEP = 0.30
WIN_FLOOR = 0.60
TOP = 8
QFEATS = ("f_brk_atr", "f_wick", "f_body", "f_ret5", "f_ret15", "f_ret60", "f_day_range", "f_gap", "f_prev_range",
          "f_dist_high", "f_dist_low", "f_vix", "f_vix_chg", "f_atm_iv", "f_iv_chg_0920", "f_str_0920", "f_fk_park",
          "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30", "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5",
          "f_minute", "f_dte", "n_same_today", "n_opp_today", "since_same", "ch_atr", "twap_dist", "open_dist",
          "lead_others", "rel_ret15", "nifty_ret15", "pick", "nf_er_day", "nf_trend_share", "nf_rv30", "nf_lead_bn5",
          "nf_lead_nf5", "nf_lag_bn", "nf_xret5", "nf_nbrk_idx", "nf_nbrk_opp", "nf_nbrk_all", "nf_since_last",
          "nf_iv_pct20", "nf_vix_pct20", "nf_prem_proxy", "nf_brk_breadth", "n72_same_today", "n72_all_today")
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
# fixed gates: (group, column, op, thresholds); op 'lt' keeps < v, 'le' keeps <= v, 'ge' keeps >= v
FIXED = (("vix_lt", "f_vix", "lt", (12, 13, 14, 15, 16, 18, 20)), ("vix_ge", "f_vix", "ge", (11, 12, 13, 14, 15, 16)),
         ("tod_le", "er_sig", "le", (5, 15, 30, 60, 120, 240)), ("tod_ge", "er_sig", "ge", (10, 30, 60, 120, 180)),
         ("dte_le", "f_dte", "le", (1, 2, 3, 5, 7)), ("dte_ge", "f_dte", "ge", (2, 3, 5, 7)),
         ("wick_lt", "f_wick", "lt", (0.2, 0.35, 0.5, 0.65)), ("brk_ge", "f_brk_atr", "ge", (0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.2)),
         ("chatr_ge", "ch_atr", "ge", (2.5, 3, 3.5, 4, 4.5)), ("chatr_le", "ch_atr", "le", (3.5, 4, 4.5, 5, 6)),
         ("n72same_le", "n72_same_today", "le", (0, 1, 2)), ("n72all_le", "n72_all_today", "le", (0, 2, 4, 6, 8)),
         ("nsame_le", "n_same_today", "le", (0, 1, 2, 3)),
         ("gap_ge", "f_gap", "ge", (-0.002, 0, 0.002)), ("gap_le", "f_gap", "le", (0, 0.002, 0.005)),
         ("prev_ge", "f_prev_range", "ge", (0.008, 0.01, 0.012)), ("prev_le", "f_prev_range", "le", (0.01, 0.012, 0.015)))
# breadth takes only 4 or 5 on R72 trades: no neighbours
BREADTH = (("B:b5_eq5", "f_breadth5", "ge", 5.0), ("B:b5_eq4", "f_breadth5", "le", 4.0),
           ("B:b15_eq5", "f_breadth15", "ge", 5.0), ("B:b15_eq4", "f_breadth15", "le", 4.0),
           ("B:both_eq5", "b_both", "ge", 5.0))


# ================================================================================================ gates
def singles() -> list[dict]:
    """Every single gate (fixed identity). axis/pos: its neighbour axis (None: no neighbours)."""
    out = []
    for f in QFEATS:
        for d in ("ge", "le"):
            for i, q in enumerate(QS):
                out.append(dict(id=f"Q:{f}:{d}:{QN[i]}", kind="q", col=f, op=d, q=q, axis=f"Q:{f}:{d}", pos=i))
    for g, col, op, vals in FIXED:
        for i, v in enumerate(vals):
            out.append(dict(id=f"F:{g}:{v}", kind="fix", col=col, op=op, v=float(v), axis=f"F:{g}", pos=i))
    for u in UNDS:
        out.append(dict(id=f"I:only:{u}", kind="und_in", v=u, col="und", axis=None, pos=0))
        out.append(dict(id=f"I:drop:{u}", kind="und_out", v=u, col="und", axis=None, pos=0))
    for gid, col, op, v in BREADTH:
        out.append(dict(id=gid, kind="fix", col=col, op=op, v=v, axis=None, pos=0))
    out.append(dict(id="S:calls", kind="side", v="C", col="side", axis=None, pos=0))
    out.append(dict(id="S:puts", kind="side", v="P", col="side", axis=None, pos=0))
    out.append(dict(id="M:monthly", kind="fix", col="f_monthly", op="ge", v=1.0, axis=None, pos=0))
    out.append(dict(id="M:weekly", kind="fix", col="f_monthly", op="le", v=0.0, axis=None, pos=0))
    return out


def feature_of(g: dict) -> str:
    """The feature a gate reads (pairs never take two gates on one feature)."""
    c = g["col"]
    return {"er_sig": "f_minute", "b_both": "f_breadth5"}.get(c, c)


def threshold(g: dict, train: pd.DataFrame) -> float | str:
    """The gate's threshold, from the training rows only (quantile gates); fixed gates return their own value."""
    if g["kind"] != "q":
        return g["v"]
    x = pd.to_numeric(train[g["col"]], errors="coerce").dropna()
    return float(np.quantile(x.to_numpy(float), g["q"])) if len(x) else np.nan


def keep(g: dict, df: pd.DataFrame, thr) -> np.ndarray:
    """True = the trade is taken. A missing feature is taken."""
    k = g["kind"]
    if k == "und_in":
        return (df["und"] == thr).to_numpy()
    if k == "und_out":
        return (df["und"] != thr).to_numpy()
    if k == "side":
        return (df["side"] == thr).to_numpy()
    x = pd.to_numeric(df[g["col"]], errors="coerce").to_numpy(float)
    if not np.isfinite(thr):
        return np.ones(len(df), bool)
    op = g["op"]
    with np.errstate(invalid="ignore"):
        m = x >= thr if op == "ge" else x <= thr if op == "le" else x < thr
    return m | ~np.isfinite(x)


# ================================================================================================ folds and scores
def load() -> pd.DataFrame:
    df = pd.read_parquet(TRADES)
    df["day"] = pd.to_datetime(df["day"]).dt.date
    df["b_both"] = np.minimum(df["f_breadth5"], df["f_breadth15"])
    return df.sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)


def folds(days) -> dict:
    """{block: (train mask, test mask)} on the trade days: train = from START, before the EMBARGO-th last trading day
    before the block's first day."""
    d = np.asarray(list(days))
    cal = sorted(set(d))
    out = {}
    for b, lo, hi in BLOCKS:
        before = [x for x in cal if x < lo]
        cut = before[-EMBARGO]
        out[b] = (np.array([START <= x < cut for x in d]), np.array([lo <= x <= hi for x in d]))
    return out


def summ(net: np.ndarray) -> dict:
    return dict(n=int(len(net)), win=float((net > 0).mean()) if len(net) else np.nan, net=float(net.sum()))


def meets(v: dict, b: dict, floor: float = WIN_FLOOR) -> bool:
    return v["n"] > 0 and v["win"] >= max(b["win"], floor) - 1e-12 and v["net"] > b["net"] + 1e-9


def train_rank(df: pd.DataFrame, tr: np.ndarray, gates: list[dict]) -> list[dict]:
    """Every gate scored on the training rows with training thresholds: [{id, thr, keep, n, win, net, goal}]."""
    T = df[tr]
    base = summ(T["net2"].to_numpy(float))
    out = []
    for g in gates:
        th = threshold(g, T)
        m = keep(g, T, th)
        s = summ(T["net2"].to_numpy(float)[m])
        out.append(dict(id=g["id"], thr=th, keep=float(m.mean()) if len(m) else 0.0, goal=meets(s, base), **s))
    return out


def best8(rank: list[dict], gates: dict) -> list[str]:
    """The block's best 8 singles: keep >= MIN_KEEP; training-goal ones first, then the rest, each by training net;
    one per feature."""
    ok = [r for r in rank if r["keep"] >= MIN_KEEP and r["n"] > 0]
    ok.sort(key=lambda r: (not r["goal"], -r["net"], r["id"]))
    out, seen = [], set()
    for r in ok:
        f = feature_of(gates[r["id"]])
        if f in seen:
            continue
        seen.add(f)
        out.append(r["id"])
        if len(out) == TOP:
            break
    return out


def pair_rank(df: pd.DataFrame, tr: np.ndarray, ids: list[str], gates: dict) -> list[dict]:
    T = df[tr]
    net = T["net2"].to_numpy(float)
    ms = {i: keep(gates[i], T, threshold(gates[i], T)) for i in ids}
    out = []
    for a, b in itertools.combinations(ids, 2):
        m = ms[a] & ms[b]
        s = summ(net[m])
        out.append(dict(pair=[a, b], keep=float(m.mean()), **s))
    out.sort(key=lambda r: (r["keep"] < MIN_KEEP, -r["net"], r["pair"]))
    return out


def choose(df: pd.DataFrame, F: dict, gates: list[dict]) -> dict:
    """Per block: the training ranking's best 8 and their 28 pairs (training rows only)."""
    G = {g["id"]: g for g in gates}
    out = {}
    for b, (tr, _) in F.items():
        rk = train_rank(df, tr, gates)
        b8 = best8(rk, G)
        pr = pair_rank(df, tr, b8, G)
        rkd = {r["id"]: r for r in rk}
        out[b] = dict(best8=[dict(id=i, train=_r(rkd[i])) for i in b8], pairs=[dict(pair=p["pair"], train=_r(p)) for p in pr])
    return out


def _r(d: dict) -> dict:
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in d.items() if k not in ("id", "pair")}


# ================================================================================================ evaluation
def evaluate(df: pd.DataFrame, F: dict, per_block: dict, base_days: pd.Series) -> dict:
    """per_block: {block: [gate dicts]} (all must pass; [] = the baseline). Returns the row's numbers and thresholds."""
    row, kept_idx, thr_out = {}, [], {}
    ok_all = ok_tk = True
    for b, (tr, te) in F.items():
        T, X = df[tr], df[te]
        m = np.ones(len(X), bool)
        ths = []
        for g in per_block[b]:
            th = threshold(g, T)
            ths.append(dict(id=g["id"], thr=th if isinstance(th, str) else round(float(th), 6)))
            m &= keep(g, X, th)
        thr_out[b] = ths
        for col, tag in (("net2", ""), ("net2t", "_tk"), ("net", "_1x")):
            v, bs = summ(X[col].to_numpy(float)[m]), summ(X[col].to_numpy(float))
            row[f"{b}_n{tag}"], row[f"{b}_win{tag}"], row[f"{b}_net{tag}"] = v["n"], round(v["win"], 4), round(v["net"])
            if col == "net2":
                ok_all &= meets(v, bs)
            if col == "net2t":
                ok_tk &= meets(v, bs)
        row[f"{b}_keep"] = round(float(m.mean()), 4)
        kept_idx.extend(np.flatnonzero(te)[m].tolist())
    K = df.loc[sorted(kept_idx)]
    n2 = K["net2"].to_numpy(float)
    st = RB.stats(n2, K["day"])
    w, l = n2[n2 > 0], n2[n2 < 0]
    pay = float(w.mean() / -l.mean()) if len(w) and len(l) else np.nan
    vd = RB.day_pnl(n2, K["day"]).reindex(base_days.index, fill_value=0.0)
    diff = (vd - base_days).to_numpy(float)
    p = RB.sign_flip_p(diff) if np.any(diff != 0) else 1.0
    row.update(goal=bool(ok_all), goal_tk=bool(ok_tk), n=st["trades"], win=st["win"], net2=st["net"],
               net1=round(float(K["net"].sum())), net2t=round(float(K["net2t"].sum())), pf=st["pf"], max_dd=st["max_dd"],
               payoff=round(pay, 3), be_win=round(1 / (1 + pay), 4) if np.isfinite(pay) else np.nan,
               worst_month=st["worst_month"][1], day_t_diff=round(RB.day_t(diff), 3), p=p)
    return dict(row=row, thr=thr_out, kept=sorted(kept_idx))


def run():
    df = load()
    F = folds(df["day"])
    test_any = np.zeros(len(df), bool)
    for _, te in F.values():
        test_any |= te
    B = df[test_any]
    base_days = RB.day_pnl(B["net2"], B["day"])
    gates = singles()
    G = {g["id"]: g for g in gates}
    rows, recipes, kept = [], {}, {}

    def add(rid, fam, spec, per_block, axis=None, pos=None):
        e = evaluate(df, F, per_block, base_days)
        rows.append(dict(id=rid, family=fam, spec=spec, axis=axis, pos=pos, **e["row"]))
        recipes[rid] = dict(spec=spec, per_block=e["thr"])
        kept[rid] = e["kept"]

    add("BASE", "base", "the app's R72 trades", {b: [] for b in F})
    for g in gates:
        add(g["id"], "single", g["id"], {b: [g] for b in F}, g["axis"], g["pos"])
    ch = choose(df, F, gates)
    for k in range(TOP):
        per = {b: [G[ch[b]["best8"][k]["id"]]] if k < len(ch[b]["best8"]) else [] for b in F}
        add(f"S-WF-{k + 1}", "wf_single", " / ".join(f"{b}:{'+'.join(g['id'] for g in per[b])}" for b in F), per, "S-WF", k)
    npair = max(len(ch[b]["pairs"]) for b in F)
    for k in range(npair):
        per = {b: [G[i] for i in ch[b]["pairs"][k]["pair"]] if k < len(ch[b]["pairs"]) else [] for b in F}
        add(f"P-WF-{k + 1}", "wf_pair", " / ".join(f"{b}:{'+'.join(g['id'] for g in per[b])}" for b in F), per, "P-WF", k)
    common = [i for i in ch["T1"]["best8"] if all(i["id"] in {x["id"] for x in ch[b]["best8"]} for b in F)]
    common = [c["id"] for c in common]
    fix_pairs = []
    for a, b2 in itertools.combinations(common, 2):
        rid = f"P-FIX:{a}+{b2}"
        add(rid, "fix_pair", f"{a} + {b2}", {b: [G[a], G[b2]] for b in F})
        fix_pairs.append((rid, a, b2))
    # neighbours of the fixed pairs: each single moved one step on its own axis
    by_axis = {}
    for g in gates:
        if g["axis"]:
            by_axis.setdefault(g["axis"], {})[g["pos"]] = g["id"]
    fix_nb = {}
    for rid, a, b2 in fix_pairs:
        oks = []
        for mv, other in ((a, b2), (b2, a)):
            g = G[mv]
            if not g["axis"]:
                continue
            for st in (-1, 1):
                nb = by_axis[g["axis"]].get(g["pos"] + st)
                if nb is None or nb == other:
                    continue
                e = evaluate(df, F, {b: [G[nb], G[other]] for b in F}, base_days)
                oks.append(e["row"]["goal"])
        fix_nb[rid] = all(oks)

    reg = pd.DataFrame(rows)
    reg["q_family"] = np.nan
    v = reg["family"] != "base"
    reg.loc[v, "q_family"] = RB.bh(reg.loc[v, "p"].to_numpy(float))
    # neighbours
    grid = {}
    for r in reg.itertuples():
        if isinstance(r.axis, str):
            grid.setdefault(r.axis, {})[(int(r.pos),)] = 1.0 if r.goal else 0.0
    nb = []
    for r in reg.itertuples():
        if r.family == "fix_pair":
            nb.append(bool(r.goal) and fix_nb[r.id])
        elif isinstance(r.axis, str):
            nb.append(RB.neighbours_ok(grid[r.axis], (int(r.pos),), ok=lambda x: x > 0.5))
        else:
            nb.append(bool(r.goal))       # no neighbour axis: judged alone (Amendment G)
    reg["neighbours_ok"] = nb
    bdd = float(reg.loc[reg.family == "base", "max_dd"].iloc[0])
    reg["dd_ok"] = reg["max_dd"] <= bdd + 1e-9
    reg["p"] = reg["p"].round(5)
    reg["q_family"] = reg["q_family"].round(5)
    reg.to_csv(HERE / "registry.csv", index=False)

    good = reg[(reg.family != "base") & reg.goal].sort_values("net2", ascending=False)
    clean = lambda d: d.astype(object).where(pd.notna(d), None)  # noqa: E731
    base = clean(reg[reg.family == "base"]).iloc[0].to_dict()
    top = clean(good.head(20)).to_dict(orient="records")
    mc = {}
    for rid in ["BASE"] + [r["id"] for r in top]:
        K = df.loc[kept[rid]]
        mc[rid] = RB.mc_days(RB.day_pnl(K["net2"].to_numpy(float), K["day"]).to_numpy(float))
    pre = df[(df["day"] >= START) & (df["day"] < BLOCKS[0][1])]
    pre_t1 = dict(n=int(len(pre)), win=round(float((pre["net2"] > 0).mean()), 4), net2=round(float(pre["net2"].sum())))
    feat_count = {}
    for r in good.itertuples():
        for part in str(r.spec).replace(" / ", "+").replace(" + ", "+").split("+"):
            part = part.split(":", 1)[1] if part[:3] in ("T1:", "T2:", "T3:") else part
            f = feature_of(G[part]) if part in G else part
            feat_count[f] = feat_count.get(f, 0) + 1
    res = dict(baseline=base, baseline_pre_t1=pre_t1, monte_carlo_2x=mc, variants=int(v.sum()), meeting_goal=int(len(good)),
               meeting_goal_tk=int(((reg.family != "base") & reg.goal_tk).sum()),
               meeting_goal_and_neighbours=int((good["neighbours_ok"]).sum()),
               q_le_010_and_goal=int((good["q_family"] <= 0.10).sum()),
               goal_neighbours_q010_dd=int((good["neighbours_ok"] & (good["q_family"] <= 0.10) & good["dd_ok"]).sum()),
               features_in_goal_rows=dict(sorted(feat_count.items(), key=lambda kv: -kv[1])),
               top20=top)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=_js))
    (HERE / "recipes.json").write_text(json.dumps(dict(per_block_choice=ch, rows=recipes,
                                                       folds={b: dict(train_rows=int(tr.sum()), test_rows=int(te.sum()))
                                                              for b, (tr, te) in F.items()}), indent=1, default=_js))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_tk", "meeting_goal_and_neighbours",
                                          "q_le_010_and_goal")}))


def _js(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return str(o)


if __name__ == "__main__":
    run()
