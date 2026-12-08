"""R213 family G (PREREG_G.md): entry gates as rules on the app's own Liquidity 15+5 trades. Mirrors R211 G (r211gsearch.py).

    python3 research/hunt/r213_liq_enhance/G/r213gdata.py join        # first (walk and feats before it, see that file)
    python3 research/hunt/r213_liq_enhance/G/r213gsearch.py            # G/registry.csv, G/results.json, G/recipes.json

A gate keeps or skips one of the app's Liquidity trades from features read at its signal bar's close (Liquidity's sweep /
reclaim on the index's 15- and 5-minute bars; only the option is bought). A skipped trade is removed; nothing is re-walked.
A trade whose feature is missing is taken. Quantile thresholds are read per block from that block's training rows only
(expanding from 20 Nov 2024, 5-trading-day embargo); pairs come from each block's own best 8 singles on its training rows.
Win = 2x net > 0 at the row's lots (1 lot primary; 2 whole lots reported). Plain-English notes, 1 Dec 2026.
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

TRADES = Path("~/.cache/iraalgo/r213/G/trades.parquet").expanduser()
START = date(2024, 11, 20)
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
EMBARGO = 5
QS = (0.20, 1 / 3, 0.50, 2 / 3, 0.80)
QN = ("q20", "q33", "q50", "q67", "q80")
MIN_KEEP = 0.30
WIN_FLOOR = 0.50
WIN_UP = 0.05          # "raises win rate a lot": pooled win >= baseline + 5 points, pooled 2x net >= baseline
TOP = 8
QFEATS = ("break_atr", "sweep_atr", "opp_wick", "body_share", "ret5_dir", "ret15_dir", "ret60_dir", "day_range", "gap_dir",
          "prev_range", "dist_high", "dist_low", "vix", "vix_chg", "vix_regime", "atm_iv", "atm_iv_chg", "strad_vs_0920",
          "fk_park30", "fk_semi30", "oi_chg15_own", "oi_chg15_opp", "oi_chg30_own", "oi_chg30_opp", "pcr3", "opt_vol5_lots",
          "minute_of_day", "dte", "book_atr_pct", "subbar_gap", "level_age", "level_known_age", "level_tests",
          "zone_width_atr", "target_atr", "liq_prior_same", "liq_prior_opp", "liq_same30", "liq_opp30", "r72_same30",
          "r72_opp30", "other_book_same_side", "breadth15", "nliq_same_today", "nliq_all_today")
UNDS = ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
BOOKS = (("BANKNIFTY", 5), ("BANKNIFTY", 15), ("FINNIFTY", 5), ("FINNIFTY", 30), ("MIDCPNIFTY", 5), ("MIDCPNIFTY", 15))
# fixed gates: (group, column, op, thresholds); op 'lt' keeps < v, 'le' keeps <= v, 'ge' keeps >= v
FIXED = (("vix_lt", "vix", "lt", (12, 13, 14, 15, 16, 18, 20)), ("vix_ge", "vix", "ge", (11, 12, 13, 14, 15, 16)),
         ("vixchg_le", "vix_chg", "le", (-0.02, 0, 0.02, 0.05)), ("vixchg_ge", "vix_chg", "ge", (-0.05, -0.02, 0, 0.02)),
         ("tod_le", "er", "le", (5, 15, 30, 60, 120, 240)), ("tod_ge", "er", "ge", (10, 30, 60, 120, 180)),
         ("dte_le", "dte", "le", (2, 3, 5, 7, 10)), ("dte_ge", "dte", "ge", (2, 3, 5, 7, 10)),
         ("b5_ge", "breadth5", "ge", (2, 3, 4)), ("b5_le", "breadth5", "le", (1, 2)),
         ("b15_ge", "breadth15", "ge", (2, 3, 4)), ("b15_le", "breadth15", "le", (1, 2)),
         ("wick_lt", "opp_wick", "lt", (0.2, 0.35, 0.5, 0.65)),
         ("brk_ge", "break_atr", "ge", (0.1, 0.2, 0.3, 0.5, 0.8, 1.0)), ("brk_le", "break_atr", "le", (0.5, 1.0, 1.5, 2.0)),
         ("swp_ge", "sweep_atr", "ge", (0.2, 0.4, 0.6, 1.0)), ("swp_le", "sweep_atr", "le", (0.5, 1.0, 1.5, 2.0, 3.0)),
         ("r5_ge", "ret5_dir", "ge", (0, 0.0005, 0.001)), ("r15_ge", "ret15_dir", "ge", (0, 0.001, 0.002)),
         ("r60_ge", "ret60_dir", "ge", (0.001, 0.002, 0.004)),
         ("nsame_le", "nliq_same_today", "le", (0, 1, 2)), ("nall_le", "nliq_all_today", "le", (0, 1, 2, 4, 6)),
         ("prior_le", "liq_prior_same", "le", (0, 1, 2, 4)),
         ("gap_ge", "gap_dir", "ge", (-0.002, 0, 0.002)), ("gap_le", "gap_dir", "le", (0, 0.002, 0.005)),
         ("prev_ge", "prev_range", "ge", (0.008, 0.01, 0.012)), ("prev_le", "prev_range", "le", (0.01, 0.012, 0.015)))
# no neighbours
LONE = (("H:htf_agree", "htf_agree", "ge", 1.0), ("H:htf_not_against", "htf_agree", "ge", 0.0),
        ("H:subbar_against_first", "subbar_against_first", "ge", 1.0),
        ("K:book5_only", "book", "le", 5.0), ("K:book15_30_only", "book", "ge", 15.0))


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
    for u, m in BOOKS:
        out.append(dict(id=f"B:only:{u}{m}", kind="book_in", v=(u, m), col="book", axis=None, pos=0))
        out.append(dict(id=f"B:drop:{u}{m}", kind="book_out", v=(u, m), col="book", axis=None, pos=0))
    for gid, col, op, v in LONE:
        out.append(dict(id=gid, kind="fix", col=col, op=op, v=v, axis=None, pos=0))
    out.append(dict(id="S:calls", kind="side", v="C", col="side", axis=None, pos=0))
    out.append(dict(id="S:puts", kind="side", v="P", col="side", axis=None, pos=0))
    return out


def feature_of(g: dict) -> str:
    """The feature a gate reads (pairs never take two gates on one feature)."""
    c = g["col"]
    if g["kind"] in ("book_in", "book_out"):
        return "und_book"
    if g["kind"] in ("und_in", "und_out"):
        return "und_book"
    return {"er": "minute_of_day"}.get(c, c)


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
    if k == "book_in":
        return ((df["und"] == thr[0]) & (df["book"] == thr[1])).to_numpy()
    if k == "book_out":
        return ~((df["und"] == thr[0]) & (df["book"] == thr[1])).to_numpy()
    x = pd.to_numeric(df[g["col"]], errors="coerce").to_numpy(float)
    if not np.isfinite(float(thr)):
        return np.ones(len(df), bool)
    op = g["op"]
    with np.errstate(invalid="ignore"):
        m = x >= thr if op == "ge" else x <= thr if op == "le" else x < thr
    return m | ~np.isfinite(x)


# ================================================================================================ folds and scores
def load() -> pd.DataFrame:
    df = pd.read_parquet(TRADES)
    df["day"] = pd.to_datetime(df["day"]).dt.date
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


MIN_KEEP65 = 0.10
GOAL65 = 0.65


def best8_win(rank: list[dict], gates: dict) -> list[str]:
    """Goal 65 (Addendum): keep >= MIN_KEEP65 and training net > 0, ranked by training win rate then net; one per feature."""
    ok = [r for r in rank if r["keep"] >= MIN_KEEP65 and r["n"] > 0 and r["net"] > 0]
    ok.sort(key=lambda r: (-r["win"], -r["net"], r["id"]))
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


def pair_rank_win(df: pd.DataFrame, tr: np.ndarray, ids: list[str], gates: dict) -> list[dict]:
    T = df[tr]
    net = T["net2"].to_numpy(float)
    ms = {i: keep(gates[i], T, threshold(gates[i], T)) for i in ids}
    out = []
    for a, b in itertools.combinations(ids, 2):
        m = ms[a] & ms[b]
        s = summ(net[m])
        out.append(dict(pair=[a, b], keep=float(m.mean()), **s))
    out.sort(key=lambda r: (r["keep"] < MIN_KEEP65 or not r["net"] > 0, -np.nan_to_num(r["win"]), -r["net"], r["pair"]))
    return out


def choose65(df: pd.DataFrame, F: dict, gates: list[dict]) -> dict:
    G = {g["id"]: g for g in gates}
    out = {}
    for b, (tr, _) in F.items():
        rk = train_rank(df, tr, gates)
        b8 = best8_win(rk, G)
        rkd = {r["id"]: r for r in rk}
        out[b] = dict(best8=[dict(id=i, train=_r(rkd[i])) for i in b8],
                      pairs=[dict(pair=p["pair"], train=_r(p)) for p in pair_rank_win(df, tr, b8, G)])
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
def evaluate(df: pd.DataFrame, F: dict, per_block: dict, base_days: pd.Series, base_days2: pd.Series | None = None) -> dict:
    """per_block: {block: [gate dicts]} (all must pass; [] = the baseline). Returns the row's numbers and thresholds."""
    row, kept_idx, thr_out = {}, [], {}
    ok_all = ok_tk = ok_2l = ok_nf = True
    for b, (tr, te) in F.items():
        T, X = df[tr], df[te]
        m = np.ones(len(X), bool)
        ths = []
        for g in per_block[b]:
            th = threshold(g, T)
            ths.append(dict(id=g["id"], thr=th if isinstance(th, (str, tuple)) else round(float(th), 6)))
            m &= keep(g, X, th)
        thr_out[b] = ths
        for col, tag in (("net2", ""), ("net2t", "_tk"), ("net", "_1x"), ("net2_2", "_2l")):
            v, bs = summ(X[col].to_numpy(float)[m]), summ(X[col].to_numpy(float))
            row[f"{b}_n{tag}"], row[f"{b}_win{tag}"], row[f"{b}_net{tag}"] = v["n"], round(v["win"], 4), round(v["net"])
            if col == "net2":
                ok_all &= meets(v, bs)
                ok_nf &= meets(v, bs, floor=0.0)
            if col == "net2t":
                ok_tk &= meets(v, bs)
            if col == "net2_2":
                ok_2l &= meets(v, bs)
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
    p2 = np.nan
    if base_days2 is not None:
        d2 = (RB.day_pnl(K["net2_2"].to_numpy(float), K["day"]).reindex(base_days2.index, fill_value=0.0)
              - base_days2).to_numpy(float)
        p2 = RB.sign_flip_p(d2) if np.any(d2 != 0) else 1.0
    n22 = K["net2_2"].to_numpy(float)
    row.update(goal=bool(ok_all), goal_nofloor=bool(ok_nf), goal_tk=bool(ok_tk), goal_2l=bool(ok_2l), n=st["trades"], win=st["win"], net2=st["net"],
               win_2l=round(float((n22 > 0).mean()), 4) if len(n22) else np.nan, net2_2l=round(float(n22.sum())), p_2l=p2,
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
    base_days2 = RB.day_pnl(B["net2_2"], B["day"])
    gates = singles()
    G = {g["id"]: g for g in gates}
    rows, recipes, kept = [], {}, {}

    def add(rid, fam, spec, per_block, axis=None, pos=None):
        e = evaluate(df, F, per_block, base_days, base_days2)
        rows.append(dict(id=rid, family=fam, spec=spec, axis=axis, pos=pos, **e["row"]))
        recipes[rid] = dict(spec=spec, per_block=e["thr"])
        kept[rid] = e["kept"]

    add("BASE", "base", "the app's Liquidity 15+5 trades", {b: [] for b in F})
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
    ch65 = choose65(df, F, gates)
    for k in range(TOP):
        per = {b: [G[ch65[b]["best8"][k]["id"]]] if k < len(ch65[b]["best8"]) else [] for b in F}
        add(f"S65-WF-{k + 1}", "wf65_single", " / ".join(f"{b}:{'+'.join(g['id'] for g in per[b])}" for b in F), per,
            "S65-WF", k)
    for k in range(max(len(ch65[b]["pairs"]) for b in F)):
        per = {b: [G[i] for i in ch65[b]["pairs"][k]["pair"]] if k < len(ch65[b]["pairs"]) else [] for b in F}
        add(f"P65-WF-{k + 1}", "wf65_pair", " / ".join(f"{b}:{'+'.join(g['id'] for g in per[b])}" for b in F), per,
            "P65-WF", k)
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
    # POST-HOC (added after the search found no goal row; reported only, never a pass): the goal without the 50% floor
    # (win >= baseline's and net > baseline's in every block), with its own neighbour check on the same axes
    grid_nf = {}
    for r in reg.itertuples():
        if isinstance(r.axis, str):
            grid_nf.setdefault(r.axis, {})[(int(r.pos),)] = 1.0 if r.goal_nofloor else 0.0
    reg["neighbours_ok_nofloor"] = [RB.neighbours_ok(grid_nf[r.axis], (int(r.pos),), ok=lambda x: x > 0.5)
                                    if isinstance(r.axis, str) and r.family != "fix_pair" else bool(r.goal_nofloor)
                                    for r in reg.itertuples()]
    bdd = float(reg.loc[reg.family == "base", "max_dd"].iloc[0])
    reg["dd_ok"] = reg["max_dd"] <= bdd + 1e-9
    b0 = reg[reg.family == "base"].iloc[0]
    reg["win_up"] = (reg["win"] >= b0["win"] + WIN_UP - 1e-12) & (reg["net2"] >= b0["net2"])
    reg["q_family_2l"] = np.nan
    reg.loc[v, "q_family_2l"] = RB.bh(reg.loc[v, "p_2l"].to_numpy(float))
    # Goal 65 (Addendum): win >= 65% and net > 0 in every block (2x, 1 lot)
    wins = reg[["T1_win", "T2_win", "T3_win"]].astype(float)
    nets = reg[["T1_net", "T2_net", "T3_net"]].astype(float)
    reg["min_block_win"] = wins.min(axis=1)
    reg["all_blocks_pos"] = (nets > 0).all(axis=1)
    reg["goal65"] = reg["all_blocks_pos"] & (reg["min_block_win"] >= GOAL65 - 1e-12)
    g65 = {}
    for r in reg.itertuples():
        if isinstance(r.axis, str):
            g65.setdefault(r.axis, {})[(int(r.pos),)] = 1.0 if r.goal65 else 0.0
    reg["neighbours_ok65"] = [RB.neighbours_ok(g65[r.axis], (int(r.pos),), ok=lambda x: x > 0.5)
                              if isinstance(r.axis, str) and r.family != "fix_pair" else bool(r.goal65)
                              for r in reg.itertuples()]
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
               meeting_goal_2l=int(((reg.family != "base") & reg.goal_2l).sum()),
               posthoc_goal_nofloor=int(((reg.family != "base") & reg.goal_nofloor).sum()),
               posthoc_goal_nofloor_neighbours=int(((reg.family != "base") & reg.goal_nofloor & reg.neighbours_ok_nofloor).sum()),
               posthoc_nofloor_top10=clean(reg[(reg.family != "base") & reg.goal_nofloor].sort_values("net2", ascending=False)
                                           .head(10)).to_dict(orient="records"),
               goal65_rows=int(((reg.family != "base") & reg.goal65).sum()),
               goal65_top=clean(reg[(reg.family != "base") & reg.goal65].sort_values("net2", ascending=False).head(20))
               .to_dict(orient="records"),
               best_min_block_win_all_pos=clean(reg[(reg.family != "base") & reg.all_blocks_pos]
                                                .sort_values(["min_block_win", "net2"], ascending=False).head(15))
               .to_dict(orient="records"),
               win_up_rows=int(((reg.family != "base") & reg.win_up).sum()),
               win_up_top10=clean(reg[(reg.family != "base") & reg.win_up].sort_values("win", ascending=False).head(10))
               .to_dict(orient="records"),
               top10_by_net2=clean(reg[reg.family != "base"].sort_values("net2", ascending=False).head(10))
               .to_dict(orient="records"),
               features_in_goal_rows=dict(sorted(feat_count.items(), key=lambda kv: -kv[1])),
               top20=top)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=_js))
    (HERE / "recipes.json").write_text(json.dumps(dict(per_block_choice=ch, per_block_choice65=ch65, rows=recipes,
                                                       folds={b: dict(train_rows=int(tr.sum()), test_rows=int(te.sum()))
                                                              for b, (tr, te) in F.items()}), indent=1, default=_js))
    print(json.dumps({k: res[k] for k in ("variants", "meeting_goal", "meeting_goal_tk", "meeting_goal_and_neighbours",
                                          "q_le_010_and_goal", "meeting_goal_2l", "win_up_rows", "goal65_rows")}))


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
