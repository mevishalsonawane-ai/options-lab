"""R209 family C and the joint selection (PREREG Amendment C, items 3 - 6).

    python3 research/hunt/r209_r51_enhance/C/r209ceng.py grid std
    python3 research/hunt/r209_r51_enhance/C/r209ceng.py grid slip2
    python3 research/hunt/r209_r51_enhance/C/r209csearch.py run
    # -> C/registry.csv, C/results.json, results/summary.json, results/joint.csv (trade lists stay in ~/.cache/iraalgo/r209)

Family C combines the best exit shape (E), gate (G) and learned skip (L), each chosen per block on that block's training
rows only (expanding from 20 Nov 2024, 5-trading-day embargo), and scores five fixed combinations (in-sample picks) with
their one-step neighbours. Then one BH across every row of E, G, L and C at the primary 2x (R186's SLIP2), the finalists
(or the best leads, for information) and the eight tests. Signal source: the index (each index's own 5-minute Donchian-20
break); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r209cfam as C  # noqa: E402
from r209cfam import BN, RB  # noqa: E402

STUDY = HERE.parent
CACHE = C.CACHE
FX_GATES = {"b15": "F:b15_ge:4", "nifty": "Q:nifty_ret15:ge:q50"}
FX_GATE_NB = {"F:b15_ge:4": ("F:b15_ge:3", "F:b15_ge:5"), "Q:nifty_ret15:ge:q50": ("Q:nifty_ret15:ge:q33",
                                                                                  "Q:nifty_ret15:ge:q67")}
FX_SKIP = ("raw", "r30", "lr", "skip")                      # L_skip_lr_r30_raw
COMBOS = ("EG", "EL", "GL", "EGL")
MODES = ("ind", "seq")
START, FLOOR = 50_000.0, 25_000.0


# ================================================================================================ family C
class CBuilder:
    def __init__(self, df, F, E: C.ENets, ch: dict, Lp: C.LWorld):
        import r209gsearch as GS
        self.GS = GS
        self.df, self.F, self.E, self.ch, self.Lp = df, F, E, ch, Lp
        self.gates, self.G = C.g_gates()
        self.base2 = df.net2.to_numpy(float)
        self.erank = {b: C.e_rank(E, df, tr, self.base2) for b, (tr, _) in F.items()}
        self._seq_g, self._lr = {}, {}

    # ---- component rankings (training rows only)
    def g_list(self, b, ex):
        """The block's best-8 singles: G's own (ex None) or ranked on training rows priced with the exit ex."""
        if ex is None:
            return [x["id"] for x in self.ch[b]["best8"]]
        k = (b, ex)
        if k not in self._seq_g:
            tr, _ = self.F[b]
            n2 = self.E.nets(ex)["s2"]
            d = self.df.copy()
            d["net2"] = n2
            tr2 = tr & np.isfinite(n2)
            self._seq_g[k] = self.GS.best8(self.GS.train_rank(d, tr2, self.gates), self.G)
        return self._seq_g[k]

    def gate_train_keep(self, b, gid, ex):
        """The gate's pass over every trade with the block's threshold (training rows of the block; under a carried exit
        its no-fill rows are left out of the threshold, as in g_list)."""
        tr, _ = self.F[b]
        if ex is not None:
            tr = tr & np.isfinite(self.E.nets(ex)["s2"])
        g = self.G[gid]
        return self.GS.keep(g, self.df, self.GS.threshold(g, self.df[tr]))

    def l_list(self, b, ex, gid):
        k = (b, ex, gid)
        if k not in self._lr:
            nets = self.base2 if ex is None else self.E.nets(ex)["s2"]
            keep = None if gid is None else self.gate_train_keep(b, gid, ex)
            self._lr[k] = self.Lp.train_rank(b, nets, keep)
        return self._lr[k]

    # ---- a row from per-block components
    def build(self, per: dict) -> tuple[np.ndarray, dict]:
        """per: {block: dict(exit=vid|None, gate=gid|None, gate_train_exit=vid|None, skip=(recipe, cut)|None)}."""
        df = self.df
        lots = np.zeros(len(df))
        nets = {k: np.full(len(df), np.nan) for k in ("s2", "tk", "1x")}
        bn = C.base_nets(df)
        for b, (tr, te) in self.F.items():
            p = per[b]
            src = bn if p.get("exit") is None else self.E.nets(p["exit"])
            for k in nets:
                nets[k][te] = np.asarray(src[k], float)[te]
            m = te.astype(float)
            if p.get("gate"):
                tro = None
                if p.get("gate_train_exit"):
                    tro = np.isfinite(self.E.nets(p["gate_train_exit"])["s2"])
                m = m * C.gate_mask(df, {b: self.F[b]}, {b: [self.G[p["gate"]]]}, train_ok=tro)
            if p.get("skip"):
                rec, cut = p["skip"]
                m = m * self.Lp.skip_mask(rec, b, cut)
            lots[te] = m[te]
        return lots, nets

    # ---- walk-forward rows
    def wf(self, combo: str, mode: str, alt: str | None = None) -> dict:
        per = {}
        for b in self.F:
            ex = self.erank[b][1 if alt == "E" else 0] if "E" in combo else None
            gid = None
            if "G" in combo:
                gl = self.g_list(b, ex if mode == "seq" else None)
                gid = gl[1 if alt == "G" else 0]
            skip = None
            if "L" in combo:
                ll = self.l_list(b, ex, gid) if mode == "seq" else self.l_list(b, None, None)
                r, q, cut = ll[1 if alt == "L" else 0]
                skip = (r, cut)
            per[b] = dict(exit=ex, gate=gid, gate_train_exit=ex if (mode == "seq" and gid) else None, skip=skip,
                          skip_q=None if skip is None else q)
        return per

    # ---- fixed rows
    def fixed(self, exit_vid, gate, skip_shift):
        """skip_shift: None = no skip; else the fixed L skip with each block's q moved by skip_shift (0 = its own)."""
        per = {}
        if skip_shift is not None:
            _, lp = self.Lp.lots(*FX_SKIP, shift=skip_shift)
        for b in self.F:
            per[b] = dict(exit=exit_vid, gate=gate,
                          skip=None if skip_shift is None else (FX_SKIP, lp[b]["cut"]),
                          skip_q=None if skip_shift is None else lp[b]["q"])
        return per


def _desc(per: dict) -> str:
    out = []
    for b in BN:
        p = per[b]
        parts = [p["exit"] or "app exit"]
        if p.get("gate"):
            parts.append(p["gate"])
        if p.get("skip"):
            parts.append(C.LWorld.name(*p["skip"][0]) + f" q{p['skip_q']}")
        out.append(f"{b}: " + " + ".join(parts))
    return " / ".join(out)


def c_rows(cb: CBuilder) -> tuple[list, dict, dict]:
    df = cb.df
    rows, data, recipes = [], {}, {}

    def add(rid, kind, per, in_sample, parent=None):
        lots, nets = cb.build(per)
        r = dict(id=rid, family="C", kind=kind, recipe=_desc(per), in_sample_pick=in_sample, parent=parent)
        r.update(C.score(df, lots, nets))
        rows.append(r)
        data[rid] = (lots, nets, False)
        recipes[rid] = {b: dict(exit=per[b]["exit"], gate=per[b].get("gate"),
                                skip=None if not per[b].get("skip") else C.LWorld.name(*per[b]["skip"][0]),
                                skip_q=per[b].get("skip_q"), skip_cut=None if not per[b].get("skip") else per[b]["skip"][1])
                        for b in BN}

    for combo in COMBOS:
        for mode in MODES:
            rid = f"C-WF-{combo}-{mode}"
            add(rid, "wf", cb.wf(combo, mode), False)
            for alt in combo:
                add(f"{rid}-nb{alt}", "wf_nb", cb.wf(combo, mode, alt), False, rid)
    lock_nb = cb.E.neighbours(C.LOCK)
    fx = {"C-FX1": (C.LOCK, FX_GATES["b15"], None), "C-FX2": (C.LOCK, FX_GATES["nifty"], None),
          "C-FX3": (C.LOCK, None, 0.0), "C-FX4": (None, FX_GATES["b15"], 0.0), "C-FX5": (C.LOCK, FX_GATES["b15"], 0.0)}
    for rid, (ex, gate, sk) in fx.items():
        add(rid, "fixed", cb.fixed(ex, gate, sk), True)
        if ex is not None:
            for nb in lock_nb:
                add(f"{rid}-nb:{nb}", "fixed_nb", cb.fixed(nb, gate, sk), True, rid)
        if gate is not None:
            for gnb in FX_GATE_NB[gate]:
                add(f"{rid}-nb:{gnb}", "fixed_nb", cb.fixed(ex, gnb, sk), True, rid)
        if sk is not None:
            for s in (-0.05, 0.05):
                add(f"{rid}-nb:skip_q{s:+.2f}", "fixed_nb", cb.fixed(ex, gate, s), True, rid)
    return rows, data, recipes


# ================================================================================================ the eight tests
def p_losing_year(day_series, n_year: int, n: int = 10000, seed: int = 7) -> float:
    """R207's: share of draws of n_year days (with replacement) whose sum is <= 0."""
    x = np.asarray(day_series, float)
    if not len(x):
        return 1.0
    rng = np.random.default_rng(seed)
    s = x[rng.integers(0, len(x), size=(n, n_year))].sum(axis=1)
    return round(float((s <= 0).mean()), 4)


def shapes_of(rid: str, recipes: dict, E: C.ENets) -> dict:
    """{block: E shape dict or None (the app's exit)} of a row."""
    if rid in E.shape:
        return {b: E.shape[rid] for b in BN}
    if rid in recipes:
        return {b: (None if recipes[rid][b]["exit"] is None else E.shape[recipes[rid][b]["exit"]]) for b in BN}
    return {b: None for b in BN}


def eight_tests(df, rows_sel: list, data: dict, recipes: dict, E: C.ENets, span: int) -> dict:
    """Costs, walk-forward, Monte Carlo (Rs 50k start, Rs 25k floor, losing year), sign flips and 200 twins per row."""
    out = {}
    blk = df.block.values
    days = np.asarray(list(df.day))
    spec = []
    for r in rows_sel:
        lots, nets, size = data[r["id"]]
        sh = shapes_of(r["id"], recipes, E)
        for k, b in enumerate(BN):
            take = np.flatnonzero((blk == b) & (lots > 0) & np.isfinite(np.asarray(nets["s2"], float)))
            spec.append(dict(name=f"{r['id']}|{b}", shape=sh[b], take=take.tolist(), lots=lots[take].tolist(),
                             seed=209 + k))
    inp, outp = CACHE / "twins_in.json", CACHE / "twins_out.json"
    inp.write_text(json.dumps(dict(rows=spec, n=200)))
    subprocess.run([sys.executable, str(HERE / "r209ceng.py"), "twins", str(inp), str(outp)], check=True)
    tw = json.loads(outp.read_text())
    for r in rows_sel:
        lots, nets, size = data[r["id"]]
        sc = blk != ""
        costs = {}
        for k in ("1x", "tk", "s2"):
            x = np.asarray(nets[k], float)
            t = sc & (lots > 0) & np.isfinite(x)
            costs[k] = RB.stats(x[t] * lots[t], days[t])
        x2 = np.asarray(nets["s2"], float)
        t = sc & (lots > 0) & np.isfinite(x2)
        dp = RB.day_pnl(x2[t] * lots[t], days[t])
        n_year = int(round(len(dp) * 252 / span))
        mc = RB.mc_days(dp.values, start_capital=START, floor=FLOOR)
        mc["p_losing_year"] = p_losing_year(dp.values, n_year)
        mc["days_per_year"] = n_year
        tn = np.zeros(200)
        tw_w = np.zeros(200)
        tw_f = np.zeros(200)
        real_net = real_w = real_f = 0.0
        for b in BN:
            z = tw[f"{r['id']}|{b}"]
            tn += np.asarray(z["twin_net"])
            wf = np.asarray(z["twin_wins_filled"], float)
            tw_w += wf[:, 0]
            tw_f += wf[:, 1]
            real_net += z["real_net"]
            real_w += z["real_wins"]
            real_f += z["filled"]
        twin_win = tw_w / np.maximum(tw_f, 1)
        sel = selection_twins(df, lots, x2)
        rw = real_w / max(real_f, 1)
        out[r["id"]] = dict(
            costs=costs, walk_forward={b: dict(trades=r[f"{b}_trades_s2"], win=r[f"{b}_win_s2"], net=r[f"{b}_net_s2"],
                                                base_win=r[f"{b}_base_win_s2"], base_net=r[f"{b}_base_net_s2"],
                                                goal=r[f"{b}_goal_s2"]) for b in BN},
            monte_carlo=mc, sign_flip_vs_base_p=r["p"], sign_flip_own_p=RB.sign_flip_p(dp.values),
            twins=dict(n=200, engine="E's (R207 Amendment C) at SLIP2; the app's exit as APPX",
                       real_net_same_engine=round(real_net), real_win_same_engine=round(rw, 4),
                       twin_net_mean=round(float(tn.mean())), twin_net_p95=round(float(np.percentile(tn, 95))),
                       p_net=RB.twin_p(real_net, tn), twin_win_mean=round(float(twin_win.mean()), 4),
                       p_win=RB.twin_p(rw, twin_win)),
            selection_twins_info=sel)
    return out


def selection_twins(df, lots, x2, n: int = 200, seed: int = 2090) -> dict:
    """For information (beside the pre-registered entry twins): does the row's choice of trades (and of 2-lot trades) beat
    a random choice of the same size from the same block's trades under the same exit? Each twin keeps, in every block, the
    row's count of taken trades and its multiset of lots, assigned to random trades of that block that filled."""
    rng = np.random.default_rng(seed)
    blk = df.block.values
    real = float(np.nansum(np.where(lots > 0, x2 * lots, 0.0)[blk != ""]))
    tot = np.zeros(n)
    wins = np.zeros(n)
    cnt = np.zeros(n)
    real_w = real_n = 0
    for b in BN:
        pool = np.flatnonzero((blk == b) & np.isfinite(x2))
        t = pool[lots[pool] > 0]
        L = lots[t]
        real_w += int((x2[t] > 0).sum())
        real_n += len(t)
        for k in range(n):
            pick = rng.choice(pool, size=len(t), replace=False)
            tot[k] += float((x2[pick] * rng.permutation(L)).sum())
            wins[k] += int((x2[pick] > 0).sum())
            cnt[k] += len(t)
    tw = wins / np.maximum(cnt, 1)
    rw = real_w / max(real_n, 1)
    # a row taking every trade at one lot equals its twins: p 1 (ties count against the row, robust.twin_p)
    return dict(n=n, real_net=round(real), twin_net_mean=round(float(tot.mean())),
                twin_net_p95=round(float(np.percentile(tot, 95))), p_net=RB.twin_p(real - 1e-6, tot),
                real_win=round(rw, 4), twin_win_mean=round(float(tw.mean()), 4), p_win=RB.twin_p(rw - 1e-12, tw))


# ================================================================================================ the run
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def run():
    t0 = time.time()
    df = C.frame()
    order = C.check_e_order(df)
    assert order["same_key"] == len(df) and order["e_base2_eq_net2t"] == len(df) == order["e_base1_eq_net1"], order
    F = C.folds(df)
    E = C.ENets()
    print("E rows", round(time.time() - t0), flush=True)
    erows, edata, epicks = C.e_rows(E, df, F)
    print("G rows", round(time.time() - t0), flush=True)
    grows, gdata, ginfo = C.g_rows(df, F)
    print("L rows", round(time.time() - t0), flush=True)
    Lp = C.LWorld(df, primary=True)
    lrows, ldata = C.l_rows(df, Lp)
    Lo = C.LWorld(df, primary=False)
    lrows_o, _ = C.l_rows(df, Lo)
    print("C rows", round(time.time() - t0), flush=True)
    cb = CBuilder(df, F, E, ginfo["choice"], Lp)
    crows, cdata, crecipes = c_rows(cb)
    base = dict(id="BASE", family="BASE", kind="base", recipe="R51 today: the app's exit, R202's trades, 1 lot")
    base.update(C.score(df, C.ones(df), C.base_nets(df)))

    # ---- parity with the families' own registries
    Ereg = pd.read_csv(STUDY / "E" / "registry.csv").set_index("vid")
    Greg = pd.read_csv(STUDY / "G" / "registry.csv").set_index("id")
    Lreg = pd.read_csv(STUDY / "L" / "registry.csv").set_index("variant")
    par = dict(order=order)
    bad = []
    # E's own pricing (its BSE flags) reproduces E's registry. 1 Dec 2026 (E's cache fix): a block net within Rs 1, as the
    # 1x net already was - C sums with zeros in place of no-fills, E only the filled rows, so a sum at exactly x.5 can
    # round either way (two rows do on the rebuilt cache: T2 Rs 1,99,536.5 and Rs 22,824.5).
    for vid in E.vids:
        r = C.score(df, C.ones(df), E.nets_asE(vid), with_p=False)
        e = Ereg.loc[vid]
        if not (r["net_tk"] == e.net and r["goal_tk"] == bool(e.goal) and abs(r["net_1x"] - e.net1x) <= 1
                and all(abs(r[f"{b}_net_tk"] - e[f"{b}_net"]) <= 1 and r[f"{b}_trades_tk"] == e[f"{b}_trades"]
                        for b in BN)):
            bad.append(vid)
    ecorr = pd.DataFrame(erows).set_index("id")
    shift = (ecorr.loc[E.vids, "net_tk"].to_numpy(float) - Ereg.loc[E.vids, "net"].to_numpy(float))
    par["E"] = dict(rows=len(E.vids), ticks_only_mismatch=len(bad), first=bad[:5],
                    bse_fix_net_tk_change=dict(mean=round(float(shift.mean()), 1), min=round(float(shift.min())),
                                               max=round(float(shift.max()))),
                    goal_tk_after_fix=[v for v in E.vids if ecorr.loc[v, "goal_tk"]],
                    goal_tk_in_E=[v for v in E.vids if bool(Ereg.loc[v, "goal"])])
    bad = [r["id"] for r in grows if not (abs(r["net_s2"] - Greg.loc[r["id"], "net2"]) <= 1
                                          and r["trades"] == Greg.loc[r["id"], "n"]
                                          and r["goal"] == bool(Greg.loc[r["id"], "goal"])
                                          and r["goal_tk"] == bool(Greg.loc[r["id"], "goal_tk"])
                                          and abs(r["p"] - Greg.loc[r["id"], "p"]) < 1e-4)]
    par["G"] = dict(rows=len(grows), mismatch=len(bad), first=bad[:5])
    bad = [r["id"] for r in lrows_o if not (r["goal"] == bool(Lreg.loc[r["id"], "goal"])
                                            and all(r[f"{b}_net_s2"] == Lreg.loc[r["id"], f"{b}_net"]
                                                    and r[f"{b}_win_s2"] == Lreg.loc[r["id"], f"{b}_win"] for b in BN)
                                            and abs(r["p"] - Lreg.loc[r["id"], "p_paired"]) < 1e-4)]
    par["L_own_2x"] = dict(rows=len(lrows_o), mismatch=len(bad), first=bad[:5])
    print("parity", json.dumps(par), round(time.time() - t0), flush=True)

    # ---- neighbours at the primary
    egoal = {r["id"]: r["goal"] for r in erows}
    enb = C.e_neighbours_ok(E, egoal)
    lnb = C.l_neighbours_ok(df, Lp)
    for r in erows:
        r["neighbours_ok"] = enb.get(r["id"], False)
        r["nb_rule"] = "E grid at the same strike" if r["id"] != "E-WF" else "none (E-WF has no neighbours)"
    for r in grows:
        r["neighbours_ok"] = bool(Greg.loc[r["id"], "neighbours_ok"])
        r["nb_rule"] = "G's own (axis / judged alone / P-FIX singles' steps), goal unchanged at the primary"
    for r in lrows:
        r["neighbours_ok"] = lnb[r["id"]]
        r["nb_rule"] = "q -/+0.05 (skip) or cut 1/4, 5/12 (size)"
    cgoal = {r["id"]: r["goal"] for r in crows}
    for r in crows:
        if r["kind"] in ("wf", "fixed"):
            kids = [k for k in cgoal if k.startswith(r["id"] + "-nb")]
            r["neighbours_ok"] = bool(r["goal"] and kids and all(cgoal[k] for k in kids))
            r["nb_rule"] = f"its {len(kids)} neighbour rows meet the goal"
        else:
            r["neighbours_ok"] = False
            r["nb_rule"] = "a neighbour row (its own neighbours not evaluated)"
    lo = {r["id"]: r for r in lrows_o}
    for r in lrows:
        o = lo[r["id"]]
        r.update(L_r198_goal=o["goal"], L_r198_net=o["net_s2"], L_r198_p=o["p"],
                 **{f"L_r198_{b}_win": o[f"{b}_win_s2"] for b in BN})

    # ---- the joint selection
    allr = erows + grows + lrows + crows
    J = pd.DataFrame(allr)
    J["q_joint"] = RB.bh(J["p"].to_numpy(float))
    J["q_t_info"] = RB.bh(J["p_t"].to_numpy(float))      # for information only: the same BH on E's Student-t p
    J["finalist_checks"] = (J.q_joint <= 0.10).astype(int) + J.dd_ok.astype(int) + J.neighbours_ok.fillna(False).astype(int)
    J["finalist"] = J.goal & (J.q_joint <= 0.10) & J.dd_ok & J.neighbours_ok.fillna(False)
    fin = J[J.finalist].sort_values("net_per_lot", ascending=False).head(3)
    goalrows = J[J.goal].copy()
    leads = []
    if not len(fin):
        g = goalrows.sort_values(["finalist_checks", "q_joint", "net_per_lot"], ascending=[False, True, False])
        seen = set()
        for _, r in g.iterrows():
            if r.family in seen:
                continue
            seen.add(r.family)
            leads.append(r.id)
            if len(leads) == 3:
                break
    sel_ids = list(fin.id) if len(fin) else leads
    # visual's third version: the highest pooled win rate with net > 0 in every block (primary)
    pos = J[np.all([J[f"{b}_net_s2"] > 0 for b in BN], axis=0)]
    hiwin = pos.sort_values(["win", "net_per_lot"], ascending=False).iloc[0].id
    print("joint", len(J), "goal", int(J.goal.sum()), "finalists", list(fin.id), "leads", leads, "hiwin", hiwin,
          round(time.time() - t0), flush=True)

    # ---- the eight tests
    data = {**edata, **gdata, **ldata, **cdata, "BASE": (C.ones(df), C.base_nets(df), False)}
    recipes = dict(crecipes)
    recipes["E-WF"] = {b: dict(exit=epicks["slip2"][b]) for b in BN}
    span = len(set(d for d, b in zip(df.day, df.block) if b))
    jr = {r["id"]: r for r in J.to_dict(orient="records")}
    jr["BASE"] = base
    tests = eight_tests(df, [jr[i] for i in ["BASE"] + sel_ids + ([hiwin] if hiwin not in sel_ids else [])], data,
                        recipes, E, span)
    print("tests", round(time.time() - t0), flush=True)

    # ---- outputs
    keep_cols = ["id", "family", "kind", "goal", "goal_tk", "goal_1x", "net_s2", "net_tk", "net_1x", "net_per_lot",
                 "net_per_lot_trade", "trades", "lots", "win", "pf", "max_dd", "base_max_dd", "dd_ok", "payoff", "be_win", "p", "q_joint", "p_t", "q_t_info",
                 "neighbours_ok",
                 "finalist"] + [f"{b}_{k}_{c}" for b in BN for c in ("s2", "tk") for k in ("trades", "win", "net", "goal")]
    J.sort_values(["family", "net_per_lot"], ascending=[True, False])[keep_cols + ["recipe"]].to_csv(
        STUDY / "results" / "joint.csv", index=False)
    Cr = J[J.family == "C"].copy()
    Cr.to_csv(HERE / "registry.csv", index=False)

    def brief(rid):
        r = jr[rid]
        return _clean(dict(id=rid, family=r["family"], recipe=r["recipe"], goal=r["goal"], goal_tk=r["goal_tk"],
                           net_s2=r["net_s2"], net_tk=r["net_tk"], net_1x=r["net_1x"], net_per_lot=r["net_per_lot"],
                           net_per_lot_trade=r["net_per_lot_trade"], trades=r["trades"], win=r["win"], pf=r["pf"],
                           max_dd=r["max_dd"], base_max_dd=r["base_max_dd"],
                           payoff=r["payoff"], be_win=r["be_win"], p=r["p"], q_joint=r.get("q_joint"),
                           p_t=r.get("p_t"), q_t_info=r.get("q_t_info"),
                           neighbours_ok=r.get("neighbours_ok"), dd_ok=r["dd_ok"],
                           blocks={b: {c: dict(trades=r[f"{b}_trades_{c}"], win=r[f"{b}_win_{c}"], net=r[f"{b}_net_{c}"],
                                               base_win=r[f"{b}_base_win_{c}"], base_net=r[f"{b}_base_net_{c}"],
                                               goal=r[f"{b}_goal_{c}"]) for c in ("s2", "tk")} for b in BN}))

    counts = {f: dict(rows=int((J.family == f).sum()), goal=int(J[J.family == f].goal.sum()),
                      goal_tk=int(J[J.family == f].goal_tk.sum()),
                      goal_and_neighbours=int((J[J.family == f].goal & J[J.family == f].neighbours_ok.fillna(False)).sum()),
                      goal_nb_dd=int((J[J.family == f].goal & J[J.family == f].neighbours_ok.fillna(False)
                                      & J[J.family == f].dd_ok).sum()),
                      min_p=float(J[J.family == f].p.min()), min_q_joint=float(J[J.family == f].q_joint.min()),
                      q_le_010=int((J[J.family == f].q_joint <= 0.10).sum()))
              for f in ("E", "G", "L", "C")}
    e_goal_tk = [r["id"] for r in erows if r["goal_tk"]]
    e_top = list(pd.DataFrame(erows).sort_values("net_tk", ascending=False).head(10).id)
    summary = dict(
        study="R209: enhancing R51 Donchian 20 for profit and win rate (families E, G, L, C; joint selection)",
        written="1 Dec 2026", window="20 Nov 2024 - 13 Nov 2026; blocks T1 Apr - Dec 2025, T2 Jan - Jun 2026, T3 Jul - 13 Nov 2026",
        primary_2x="R186 engine at the R51 SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks), levels at that SLIP (G's net2)",
        secondary_2x="ticks doubled, bps unchanged (E's own 2x; G's net2t)",
        reconciliation=_clean(dict(
            cause="L's r209lbase priced 2x with R198's Engine.price(slip=SLIP2): SLIP2 reaches the fills only; the V4 "
                  "breakeven and V5 L500 lock levels read the engine's module E.SLIP (still SLIP1), so L's 2x stop rests at "
                  "a 1x-padded level and nets about -Rs 15 instead of about +Rs 1",
            same_trades=True, trades=len(df),
            flipped_win_to_loss=int(((df.net2 > 0) & (df.net2L <= 0)).sum()),
            flipped_loss_to_win=int(((df.net2 <= 0) & (df.net2L > 0)).sum()),
            by_block={b: dict(trades=int((df.block == b).sum()),
                              G_win=round(float((df.net2[df.block == b] > 0).mean()), 4),
                              G_net=round(float(df.net2[df.block == b].sum())),
                              L_win=round(float((df.net2L[df.block == b] > 0).mean()), 4),
                              L_net=round(float(df.net2L[df.block == b].sum())),
                              E_ticks_win=round(float((df.net2t[df.block == b] > 0).mean()), 4),
                              E_ticks_net=round(float(df.net2t[df.block == b].sum()))) for b in BN},
            whole_window=dict(G=round(float(df.net2.sum())), L=round(float(df.net2L.sum())), ticks=round(float(df.net2t.sum())),
                              x1=round(float(df.net1.sum()))),
            L_rescored="L's 80 rows rebuilt with L's code on the primary nets (training choices re-made; app|app refitted)",
            E_repriced="every E shape priced through E's code with r206sim's FB / FS / FST at SLIP2 (own numba cache)",
            E_goal_rows_ticks_only=[brief(i) for i in e_goal_tk], E_top10_ticks_only=[brief(i) for i in e_top],
            E_wf_picks=epicks)),
        parity=par, baseline=brief("BASE"),
        counts=dict(total_rows=int(len(J)), by_family=counts, goal=int(J.goal.sum()), goal_tk=int(J.goal_tk.sum()),
                    q_le_010=int((J.q_joint <= 0.10).sum()), min_q_joint=float(J.q_joint.min()),
                    min_p=float(J.p.min()), rows_at_min_p=int((J.p <= J.p.min() + 1e-12).sum()),
                    info_t_test=dict(min_q=float(J.q_t_info.min()), q_le_010=int((J.q_t_info <= 0.10).sum()),
                                     goal_q_le_010=int((J.goal & (J.q_t_info <= 0.10)).sum()),
                                     would_be_finalists=list(J[J.goal & (J.q_t_info <= 0.10) & J.dd_ok
                                                               & J.neighbours_ok.fillna(False)].id)),
                    finalists=int(len(fin))),
        finalists=[brief(i) for i in fin.id], leads_for_information=[brief(i) for i in leads],
        top_goal_rows=[brief(i) for i in goalrows.sort_values("net_per_lot", ascending=False).head(15).id],
        lowest_q=[brief(i) for i in J.sort_values("q_joint").head(10).id],
        highest_win_net_pos_every_block=brief(hiwin),
        eight_tests=_clean(tests),
        visual=dict(BASE="BASE", BEST=(sel_ids[0] if sel_ids else None), HIWIN=hiwin),
        notes=["p = one-sided paired sign-flip (robust.sign_flip_p, 10,000 flips) of day P&L (row - baseline at the same "
               "lots), every T1 - T3 day with a baseline trade; q_joint = BH across every row of E, G, L and C",
               "fixed C rows are in-sample picks (chosen after reading E / G / L over the whole window)",
               "no locked data is left: a pass leads at most to a logged-only shadow switch"],
        seconds=round(time.time() - t0))
    (STUDY / "results" / "summary.json").write_text(json.dumps(_clean(summary), indent=1, default=str))
    cres = dict(study="R209 family C (combinations)", written="1 Dec 2026", rows=int(len(Cr)),
                by_kind=Cr.kind.value_counts().to_dict(), goal=int(Cr.goal.sum()), goal_tk=int(Cr.goal_tk.sum()),
                rows_detail=[brief(i) for i in Cr.sort_values("net_per_lot", ascending=False).id],
                per_block_choices=crecipes, e_rank_top3={b: cb.erank[b][:3] for b in BN},
                g_best8={b: [x["id"] for x in ginfo["choice"][b]["best8"]] for b in BN},
                l_rank_top3={b: [(C.LWorld.name(*r), q, c) for r, q, c in cb.l_list(b, None, None)[:3]] for b in BN},
                parity=par)
    (HERE / "results.json").write_text(json.dumps(_clean(cres), indent=1, default=str))
    # the visual's trade lists (outside git)
    vis = {}
    for key, rid in (("BASE", "BASE"), ("BEST", sel_ids[0] if sel_ids else hiwin), ("HIWIN", hiwin)):
        vis[key] = dict(id=rid, trades=visual_trades(df, rid, data, E, cb))
    (CACHE.parent / "visual.json").write_text(json.dumps(_clean(vis)))
    print(json.dumps(summary["counts"], indent=1, default=str))
    return summary


def whole_window(rid: str) -> bool:
    """Fixed identities (no per-block choice, no learned part) are shown over the whole window, as R207."""
    if rid == "BASE" or "|" in rid and rid.split("|")[0] in ("E1", "E2", "E3", "E4", "E5"):
        return True
    return rid.split(":")[0] in ("F", "I", "S", "M") or rid == "C-FX1"


def visual_trades(df, rid, data, E, cb) -> list:
    if whole_window(rid):
        if rid == "BASE":
            n = df.net2.to_numpy(float)
            take = np.ones(len(df), bool)
        elif rid in E.ix:
            n = E.nets(rid)["s2"]
            take = np.isfinite(n)
        else:
            gid = FX_GATES["b15"] if rid == "C-FX1" else rid
            g = cb.G[gid]
            n = E.nets(C.LOCK)["s2"] if rid == "C-FX1" else df.net2.to_numpy(float)
            take = cb.GS.keep(g, df, g["v"]) & np.isfinite(n)
    else:
        lots, nets, _ = data[rid]
        n = np.asarray(nets["s2"], float) * lots
        take = (lots > 0) & np.isfinite(np.asarray(nets["s2"], float)) & (df.block.values != "")
    return [dict(day=str(d), und=u, net=round(float(x), 2), block=b) for d, u, x, b, t in
            zip(df.day, df.und, n, df.block, take) if t]


if __name__ == "__main__":
    {"run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
