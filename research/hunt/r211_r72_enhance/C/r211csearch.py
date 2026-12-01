"""R211 family C and the joint selection (PREREG_C.md sections 1 - 6).

    X="IRAALGO_LAKE=... IRAALGO_CACHE=... R51_CLEAN=1 R176_POST=1"          (as r211cwalk.py)
    env $X python3 research/hunt/r211_r72_enhance/C/r211cwalk.py cands       # every candidate and its paths
    python3 research/hunt/r211_r72_enhance/C/r211csearch.py shapes           # the exit shapes C prices -> shapes.json
    python3 research/hunt/r211_r72_enhance/C/r211ceng.py price std ; ... price slip2
    env $X python3 research/hunt/r211_r72_enhance/C/r211cwalk.py rewalk      # the app's walk under each exit
    OMP_NUM_THREADS=1 python3 research/hunt/r211_r72_enhance/C/r211cl.py     # L refits (primary app|app; r15 scores)
    OMP_NUM_THREADS=1 python3 research/hunt/r211_r72_enhance/C/r211csearch.py run
    # -> C/registry.csv, C/results.json, C/frozen_rules.json (trade lists stay in ~/.cache/iraalgo/r211/C)

Family C combines E's lock-and-hold exits, G's f_ret5 gate and L's r15 sizing, scored per block (T1 / T2 / T3) at the
primary 2x (R186's SLIP2, levels at that SLIP) against the app's R72 trades at the same lots, not re-walked and re-walked
(the app's own walk under the longer hold). Then one BH across every row of E, G, L (re-scored at the primary) and C, the
finalist rule and the eight tests for the top 3 rows. Signal source: the index (R72's breadth Donchian break); only the
option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r211cfam as C  # noqa: E402
from r211cfam import BN, RB  # noqa: E402

STUDY = HERE.parent
CACHE = C.CACHE
START, FLOOR = 50_000.0, 25_000.0
SIZE_Q, SIZE_NB = 1.0 / 3.0, (0.25, 5.0 / 12.0)
EXIT_KEYS = ("V3", "L90", "L1590", "EWF")


# ================================================================================================ inputs
class World:
    def __init__(self):
        self.u = u = C.Universe()
        self.E = C.ENets()
        a, s = np.load(CACHE / "cnets_std.npz"), np.load(CACHE / "cnets_slip2.npz")
        self.vids = [str(v) for v in a["vids"]]
        assert self.vids == [str(v) for v in s["vids"]] == json.loads((CACHE / "shapes.json").read_text())
        self.xn = {v: {"1x": a["n1"][j], "tk": a["ntk"][j], "s2": s["ns2"][j]} for j, v in enumerate(self.vids)}
        self.xr2 = {v: s["xr"][j] for j, v in enumerate(self.vids)}
        rw = json.loads((CACHE / "rewalk.json").read_text())
        self.rw = {k: np.asarray(v, int) for k, v in rw.items()}
        assert list(self.rw["__app__"]) == list(u.base_idx)
        _, self.wf = C.needed_shapes(self.E, u)
        self.wfp = {b: self.wf[b][0] for b in BN}
        self.wfp2 = {b: self.wf[b][1] for b in BN}
        # L: the sizing recipe's per-block cut (L's out-of-fold 1/3 quantile) and every candidate's score
        import r211lstudy as LS
        self.LS = LS
        self.lfits = pd.read_pickle(LS.CACHE / "fits.pkl")
        self.lc = pd.read_pickle(CACHE / "lfits.pkl")
        self.base_day = np.asarray(list(u.g.day))

    # ---- components
    def exit_per_block(self, ek: str | None, nb: str | None = None) -> dict:
        """{block: vid or None}. ek: None (app), 'V3' / 'L90' / 'L1590' (fixed; nb = a neighbour vid), 'EWF' (nb 'r2')."""
        if ek is None:
            return {b: None for b in BN}
        if ek == "EWF":
            return dict(self.wfp2 if nb == "r2" else self.wfp)
        return {b: nb or C.EXITS[ek] for b in BN}

    def nets(self, ex: dict) -> dict:
        u = self.u
        out = {k: np.full(u.n, np.nan) for k in C.COSTS}
        for b in BN:
            te = u.blk == b
            src = u.base if ex[b] is None else self.xn[ex[b]]
            for k in C.COSTS:
                out[k][te] = np.asarray(src[k], float)[te]
        return out

    def xr(self, ex: dict) -> np.ndarray | None:
        u = self.u
        if all(v is None for v in ex.values()):
            return None
        out = np.full(u.n, -1)
        for b in BN:
            te = u.blk == b
            out[te] = (u.c.xr1.values if ex[b] is None else self.xr2[ex[b]])[te]
        return out

    def take(self, ex: dict, rw: bool) -> np.ndarray:
        """1 / 0 per universe row in T1 - T3: the app's trades (nr), or the walk under the block's exit (rw)."""
        u = self.u
        out = np.zeros(u.n)
        for b in BN:
            te = u.blk == b
            idx = u.base_idx if (not rw or ex[b] is None) else self.rw[ex[b]]
            m = np.zeros(u.n, bool)
            m[idx] = True
            out[te & m] = 1.0
        return out

    def size_cut(self, model: str, b: str, q: float) -> float:
        return float(np.quantile(self.lfits[f"raw|r15|{b}"]["oof"][model], q))

    def size_lots(self, sk: str, q: float = SIZE_Q) -> np.ndarray:
        """L's sizing on every universe row in T1 - T3: 2 lots, 1 below the block's out-of-fold cut, unscored 2."""
        model = C.SIZES[sk][2]
        u = self.u
        out = np.zeros(u.n)
        for b in BN:
            te = u.blk == b
            s = self.lc["r15_new"][b][model]
            cut = self.size_cut(model, b, q)
            out[te] = np.where(np.isnan(s) | (s >= cut), 2.0, 1.0)[te]
        return out

    def row(self, ek, gid, sk, rw, exit_nb=None, gate_nb=None, size_q=SIZE_Q) -> tuple:
        ex = self.exit_per_block(ek, exit_nb)
        lots = self.take(ex, rw)
        g = gate_nb or (C.GATES[gid] if gid else None)
        if g:
            lots = lots * C.gate_lots(self.u, g)
        if sk:
            lots = lots * self.size_lots(sk, size_q)
        return lots, self.nets(ex), bool(sk), self.xr(ex), ex


# ================================================================================================ family C rows
def name_of(ek, gid, sk, rw) -> str:
    return "C-" + "-".join([ek or "app", gid or "nogate", sk or "1lot"]) + ("-rw" if rw else "-nr")


def combos() -> list:
    out = []
    for ek, gid in itertools.product(EXIT_KEYS, C.GATES):
        out.append((ek, gid, None))
    for ek, sk in itertools.product(EXIT_KEYS, C.SIZES):
        out.append((ek, None, sk))
    for gid, sk in itertools.product(C.GATES, C.SIZES):
        out.append((None, gid, sk))
    for ek, gid, sk in itertools.product(EXIT_KEYS, C.GATES, C.SIZES):
        out.append((ek, gid, sk))
    return out


def c_rows(W: World) -> tuple[list, dict, dict]:
    rows, data, recipes = [], {}, {}

    def add(rid, kind, parent, ek, gid, sk, rw, **kw):
        lots, nets, size, xr, ex = W.row(ek, gid, sk, rw, **kw)
        r = dict(id=rid, family="C", kind=kind, parent=parent, exit=ek or "app", gate=gid or "", size=sk or "1 lot",
                 rewalked=rw, in_sample_pick=kind != "wf",
                 recipe=f"exit {ek or 'app'} (" + " / ".join(f"{b}: {ex[b] or 'app exit'}" for b in BN) + ")"
                        f"; gate {kw.get('gate_nb') or C.GATES.get(gid, 'none')}; size {sk or '1 lot'}"
                        + (f" cut q{kw['size_q']:.3f}" if 'size_q' in kw else "") + ("; re-walked" if rw else ""))
        r.update(C.score(W.u, lots, nets, size, xr=xr))
        rows.append(r)
        data[rid] = (lots, nets, size, ex)
        recipes[rid] = dict(exit={b: ex[b] for b in BN}, gate=kw.get("gate_nb") or C.GATES.get(gid),
                            gate_thr=C.gate_thresholds(W.u, kw.get("gate_nb") or C.GATES[gid]) if (gid or kw.get("gate_nb")) else None,
                            size=None if not sk else dict(recipe="L_size_%s_r15_raw" % C.SIZES[sk][2],
                                                          q=kw.get("size_q", SIZE_Q),
                                                          cut={b: W.size_cut(C.SIZES[sk][2], b, kw.get("size_q", SIZE_Q))
                                                               for b in BN}),
                            rewalked=rw)

    parents = []
    for rw in (False, True):
        for ek in EXIT_KEYS:                                     # the exits alone, re-walked (nr = E's own rows)
            if rw:
                parents.append((name_of(ek, None, None, rw), ek, None, None, rw))
        for ek, gid, sk in combos():
            if rw and ek is None:
                continue
            parents.append((name_of(ek, gid, sk, rw), ek, gid, sk, rw))
    for rid, ek, gid, sk, rw in parents:
        add(rid, "fixed", None, ek, gid, sk, rw)
        nbs = []
        if ek == "EWF":
            nbs.append(("exit:EWF-rank2", dict(exit_nb="r2")))
        elif ek:
            nbs += [(f"exit:{v}", dict(exit_nb=v)) for v in W.E.neighbours(C.EXITS[ek])]
        if gid:
            nbs += [(f"gate:{g}", dict(gate_nb=g)) for g in C.GATE_NB[C.GATES[gid]]]
        if sk:
            nbs += [(f"size:q{q:.3f}", dict(size_q=q)) for q in SIZE_NB]
        for tag, kw in nbs:
            add(f"{rid}~nb:{tag}", "fixed_nb", rid, ek, gid, sk, rw, **kw)
    return rows, data, recipes


# ---- C-WF: per block, the recipe ranked first on the block's training rows
def wf_candidates() -> list:
    out = [(None, None, None)] + [(ek, None, None) for ek in EXIT_KEYS] + [(None, g, None) for g in C.GATES] \
        + [(None, None, s) for s in C.SIZES] + combos()
    return out


def train_lots_nets(W: World, b: str, ek, gid, sk) -> tuple:
    """Training-span lots and primary nets of a recipe for block b (the app's training trades; its exit's nets; the
    block's gate threshold; the sizing recipe's out-of-fold scores of the training trades, unscored 2 lots)."""
    u = W.u
    tr = u.F[b][0] & u.is_base
    ex = W.exit_per_block(ek)[b]
    x2 = u.base["s2"] if ex is None else W.xn[ex]["s2"]
    lots = tr.astype(float)
    if gid:
        lots = lots * C.gate_train_lots(u, C.GATES[gid], b)
    if sk:
        model = C.SIZES[sk][2]
        r = W.lfits[f"raw|r15|{b}"]
        s = np.full(u.n, np.nan)
        s[u.base_idx[np.asarray(r["train_i"], int)]] = np.asarray(r["oof"][model], float)
        cut = W.size_cut(model, b, SIZE_Q)
        lots = lots * np.where(np.isnan(s) | (s >= cut), 2.0, 1.0)
    return lots, x2, tr


def wf_rank(W: World) -> dict:
    out = {}
    for b in BN:
        keys = []
        for k, (ek, gid, sk) in enumerate(wf_candidates()):
            lots, x2, tr = train_lots_nets(W, b, ek, gid, sk)
            keys.append((C.train_key(W.u, lots, x2, tr, bool(sk)), -k, (ek, gid, sk)))
        keys.sort(key=lambda z: (z[0][0], z[0][1], z[1]), reverse=True)
        out[b] = [dict(recipe=list(z[2]), train_goal=z[0][0], train_net_per_lot=round(z[0][1])) for z in keys]
    return out


def wf_rows(W: World, rank: dict) -> tuple[list, dict, dict]:
    rows, data, recipes = [], {}, {}
    u = W.u
    for rid, pos, rw in (("C-WF-nr", 0, False), ("C-WF-rw", 0, True), ("C-WF-nr~nb:rank2", 1, False),
                         ("C-WF-rw~nb:rank2", 1, True)):
        lots = np.zeros(u.n)
        nets = {k: np.full(u.n, np.nan) for k in C.COSTS}
        xr = np.full(u.n, -1)
        size = False
        ex_all = {}
        for b in BN:
            ek, gid, sk = rank[b][pos]["recipe"]
            lb, nb_, sz, xb, ex = W.row(ek, gid, sk, rw)
            te = u.blk == b
            lots[te] = lb[te]
            for k in C.COSTS:
                nets[k][te] = nb_[k][te]
            xr[te] = (xb if xb is not None else u.c.xr1.values)[te]
            size |= sz
            ex_all[b] = ex[b]
        r = dict(id=rid, family="C", kind="wf" if "~" not in rid else "wf_nb",
                 parent=None if "~" not in rid else rid.split("~")[0], exit="per block", gate="per block",
                 size="per block", rewalked=rw, in_sample_pick=False,
                 recipe=" / ".join(f"{b}: {rank[b][pos]['recipe']}" for b in BN) + ("; re-walked" if rw else ""))
        r.update(C.score(u, lots, nets, size, xr=xr))
        rows.append(r)
        data[rid] = (lots, nets, size, ex_all)
        recipes[rid] = {b: dict(recipe=rank[b][pos]["recipe"], exit=ex_all[b]) for b in BN}
    return rows, data, recipes


# ================================================================================================ E, G, L at the primary
def e_rows() -> list:
    reg = pd.read_csv(STUDY / "E" / "registry.csv")
    reg = reg[reg.vid != "BASE"]
    out = []
    for _, r in reg.iterrows():
        out.append(dict(id=r.vid, family="E", kind="wf" if r.vid == "E-WF" else "shape", goal=bool(r.goal),
                        goal_tk=bool(r.tk_goal), net_s2=r.net, net_tk=r.net_tk, net_1x=r.net1x, net_per_lot=r.net,
                        trades=r.trades, win=r.win, pf=r.pf, max_dd=r.max_dd, base_max_dd=None, dd_ok=bool(r.dd_ok),
                        payoff=r.payoff, be_win=r.be_win, p=r.p, overlaps=r.overlaps,
                        neighbours_ok=bool(r.neighbours_ok) if r.vid != "E-WF" else False,
                        **{f"{b}_{k}_s2": r[f"{b}_{k}"] for b in BN for k in ("trades", "win", "net", "goal")},
                        recipe=r.desc))
    return out


def g_rows() -> list:
    reg = pd.read_csv(STUDY / "G" / "registry.csv")
    reg = reg[reg.id != "BASE"]                      # G's registry carries the baseline as a row: not a variant
    out = []
    for _, r in reg.iterrows():
        out.append(dict(id=r.id, family="G", kind=r.family, goal=bool(r.goal), goal_tk=bool(r.goal_tk), net_s2=r.net2,
                        net_tk=r.net2t, net_1x=r.net1, net_per_lot=r.net2, trades=r.n, win=r.win, pf=r.pf,
                        max_dd=r.max_dd, base_max_dd=None, dd_ok=bool(r.dd_ok), payoff=r.payoff, be_win=r.be_win,
                        p=r.p, neighbours_ok=bool(r.neighbours_ok) if pd.notna(r.neighbours_ok) else False,
                        **{f"{b}_{k}_s2": r[f"{b}_{kk}"] for b in BN for k, kk in (("trades", "n"), ("win", "win"),
                                                                                    ("net", "net"))},
                        recipe=r.spec))
    return out


def l_rows(W: World) -> tuple[list, dict]:
    """L's 82 rows with L's own code at the primary (and L's own 2x for parity)."""
    LS = W.LS
    raw = LS.load_raw()
    tr = LS.load_trades(raw)
    g = W.u.g
    assert (np.abs(g.net.values - tr.net1.values) < 1e-6).all()
    trp = tr.copy()
    trp["net2"] = g.net2.to_numpy(float)
    fits_p = dict(W.lfits)
    for b in LS.BLOCKS:
        fits_p[f"app|app|{b}"] = W.lc["app_app_primary"][b]
    reg = pd.read_csv(STUDY / "L" / "registry.csv").set_index("variant")
    r2 = pd.read_pickle(LS.CACHE / "r200.pkl")
    out, bad = [], []
    for ts in LS.TRAINSETS:
        for lab in LS.LABELS:
            for model in LS.MODELS:
                for use in LS.USES:
                    name = f"L_{use}_{model}_{lab}_{ts}"
                    sh = (-0.05, 0.05) if use == "skip" else SIZE_NB
                    meta = dict(model=model, label=lab, trainset=ts)
                    own = LS.make_row(tr, name, LS.variant(tr, W.lfits, ts, lab, model, use),
                                      [LS.variant(tr, W.lfits, ts, lab, model, use, shift=x) for x in sh], use, meta)
                    pr = LS.make_row(trp, name, LS.variant(trp, fits_p, ts, lab, model, use),
                                     [LS.variant(trp, fits_p, ts, lab, model, use, shift=x) for x in sh], use, meta)
                    out.append((own, pr, use))
    name = "L_R200_E_rank_tb10_tb20_y15_size3"
    meta = dict(model="R200_rank_M2", label="tb10+tb20+y15", trainset="raw")
    own = LS.make_row(tr, name, LS.r200_variant(tr, r2, LS.R200_CUTS[0]),
                      [LS.r200_variant(tr, r2, c) for c in LS.R200_CUTS[1:]], "size", meta)
    pr = LS.make_row(trp, name, LS.r200_variant(trp, r2, LS.R200_CUTS[0]),
                     [LS.r200_variant(trp, r2, c) for c in LS.R200_CUTS[1:]], "size", meta)
    out.append((own, pr, "size"))
    rows = []
    for own, pr, use in out:
        v = own["variant"]
        if v in reg.index:
            e = reg.loc[v]
            if not (bool(e.goal) == own["goal"] and abs(float(e.p_paired) - own["p_paired"]) < 1e-4
                    and all(abs(float(e[f"{b}_net"]) - own[f"{b}_net"]) <= 1 and abs(float(e[f"{b}_win"]) - own[f"{b}_win"]) < 1e-4
                            for b in BN)):
                bad.append(v)
        else:
            bad.append(v + " (not in L's registry)")
        nf = bool(pr["no_filtering_any"]) and use == "skip"
        rows.append(dict(id=v, family="L", kind=use, goal=bool(pr["goal"]) and not nf, goal_tk=None,
                         net_s2=pr["net"], net_tk=None, net_1x=pr["net_1x"], net_per_lot=round(pr["net"] / max(
                             np.mean([pr[f"{b}_avg_lots"] for b in BN]), 1e-9)),
                         trades=sum(pr[f"{b}_trades"] for b in BN), win=None, pf=pr["pf"], max_dd=pr["max_dd"],
                         base_max_dd=pr["base_max_dd"], dd_ok=bool(pr["max_dd"] <= pr["base_max_dd"]),
                         payoff=pr["payoff"], be_win=pr["be_win"], p=pr["p_paired"],
                         neighbours_ok=bool(pr["neighbours_ok"]), no_filtering_any=nf,
                         **{f"{b}_{k}_s2": pr[f"{b}_{k}"] for b in BN for k in ("trades", "win", "net", "goal")},
                         **{f"{b}_base_net_s2": pr[f"{b}_base_net"] for b in BN},
                         L_r198_goal=own["goal"], L_r198_net=own["net"], L_r198_p=own["p_paired"],
                         **{f"L_r198_{b}_win": own[f"{b}_win"] for b in BN},
                         recipe=v + "; q " + ", ".join(f"{b}: {pr[f'{b}_q']}" for b in BN)))
    return rows, dict(rows=len(out), mismatch_vs_L_registry=len(bad), first=bad[:5])


def parity_eg(W: World) -> dict:
    """C's scorer on a sample of E and G rows (the app's trades, not re-walked) against their registries."""
    u = W.u
    ereg = pd.read_csv(STUDY / "E" / "registry.csv").set_index("vid")
    greg = pd.read_csv(STUDY / "G" / "registry.csv").set_index("id")
    out = {}
    for ek, v in C.EXITS.items():
        lots, nets, size, xr, ex = W.row(ek, None, None, False)
        r = C.score(u, lots, nets, size, xr=xr)
        e = ereg.loc[v]
        out[f"E:{v}"] = dict(net=(r["net_s2"], int(e.net)), goal=(r["goal"], bool(e.goal)), p=(round(r["p"], 4), round(float(e.p), 4)),
                            overlaps=(r["overlaps"], int(e.overlaps)),
                            blocks_ok=all(r[f"{b}_net_s2"] == int(e[f"{b}_net"]) for b in BN))
    lots, nets, size, xr, ex = W.row("EWF", None, None, False)
    r = C.score(u, lots, nets, size, xr=xr)
    e = ereg.loc["E-WF"]
    out["E:E-WF"] = dict(net=(r["net_s2"], int(e.net)), goal=(r["goal"], bool(e.goal)), p=(round(r["p"], 4), round(float(e.p), 4)))
    for gid in C.GATES.values():
        lots = u.base_lots() * C.gate_lots(u, gid)
        r = C.score(u, lots, u.base, False)
        e = greg.loc[gid]
        out[f"G:{gid}"] = dict(net=(r["net_s2"], int(e.net2)), goal=(r["goal"], bool(e.goal)),
                               p=(round(r["p"], 4), round(float(e.p), 4)), trades=(r["trades"], int(e.n)))
    rb = C.score(u, u.base_lots(), u.base, False)
    out["BASE"] = dict(net=rb["net_s2"], win=rb["win"], max_dd=rb["max_dd"])
    return out


# ================================================================================================ the eight tests
def p_losing_year(day_series, n_year: int, n: int = 10000, seed: int = 7) -> float:
    x = np.asarray(day_series, float)
    rng = np.random.default_rng(seed)
    s = x[rng.integers(0, len(x), size=(n, n_year))].sum(axis=1)
    return round(float((s <= 0).mean()), 4)


def eight_tests(W: World, sel: list, data: dict, J: pd.DataFrame) -> dict:
    u = W.u
    spec, out = [], {}
    for rid in sel:
        lots, nets, size, ex = data[rid]
        for k, b in enumerate(BN):
            take = np.flatnonzero((u.blk == b) & (lots > 0) & np.isfinite(np.asarray(nets["s2"], float)))
            spec.append(dict(name=f"{rid}|{b}", shape=ex[b] or "APPX", take=take.tolist(), lots=lots[take].tolist(),
                             seed=211 + k))
    inp, outp = CACHE / "twins_in.json", CACHE / "twins_out.json"
    inp.write_text(json.dumps(dict(rows=spec, n=200)))
    subprocess.run([sys.executable, str(HERE / "r211ceng.py"), "twins", str(inp), str(outp)], check=True)
    tw = json.loads(outp.read_text())
    span = len(set(u.days[u.blk != ""]))
    jr = J.set_index("id")
    for rid in sel:
        lots, nets, size, ex = data[rid]
        sc = u.blk != ""
        costs = {}
        for k in C.COSTS:
            x = np.asarray(nets[k], float)
            t = sc & (lots > 0) & np.isfinite(x)
            costs[k] = RB.stats(x[t] * lots[t], u.days[t])
        x2 = np.asarray(nets["s2"], float)
        t = sc & (lots > 0) & np.isfinite(x2)
        dp = RB.day_pnl(x2[t] * lots[t], u.days[t])
        n_year = int(round(len(dp) * 252 / span))
        mc = RB.mc_days(dp.values, start_capital=START, floor=FLOOR)
        mc0 = RB.mc_days(dp.values, start_capital=START, floor=0.0)
        mc.update(p_ruin_floor0=mc0["p_hit_floor"], p_losing_year=p_losing_year(dp.values, n_year), days_per_year=n_year,
                  start=START, floor=FLOOR)
        tn, tw_w, tw_f = np.zeros(200), np.zeros(200), np.zeros(200)
        real_net = real_w = real_f = 0.0
        for b in BN:
            z = tw[f"{rid}|{b}"]
            tn += np.asarray(z["twin_net"])
            wf = np.asarray(z["twin_wins_filled"], float)
            tw_w += wf[:, 0]
            tw_f += wf[:, 1]
            real_net += z["real_net"]
            real_w += z["real_wins"]
            real_f += z["filled"]
        twin_win = tw_w / np.maximum(tw_f, 1)
        rw_ = real_w / max(real_f, 1)
        r = jr.loc[rid] if rid in jr.index else None
        out[rid] = dict(
            costs=costs,
            walk_forward={b: dict(trades=r[f"{b}_trades_s2"], win=r[f"{b}_win_s2"], net=r[f"{b}_net_s2"],
                                  base_win=r.get(f"{b}_base_win_s2"), base_net=r.get(f"{b}_base_net_s2"),
                                  goal=r[f"{b}_goal_s2"]) for b in BN} if r is not None else None,
            monte_carlo=mc, sign_flip_vs_base_p=None if r is None else r["p"],
            sign_flip_own_p=RB.sign_flip_p(dp.values),
            twins=dict(n=200, engine="E's (R207 Amendment C) at SLIP2; the app's exit as APPX",
                       real_net_same_engine=round(real_net), real_win_same_engine=round(rw_, 4),
                       twin_net_mean=round(float(tn.mean())), twin_net_p95=round(float(np.percentile(tn, 95))),
                       p_net=RB.twin_p(real_net, tn), twin_win_mean=round(float(twin_win.mean()), 4),
                       p_win=RB.twin_p(rw_, twin_win)),
            overfitting=None if r is None else dict(q_joint=r.get("q_joint"), neighbours_ok=r.get("neighbours_ok"),
                                                    rows_in_bh=int(len(J))),
            lookahead="C/test_r211c.py (per-block choices and thresholds read training rows only; the re-walk decides a "
                      "candidate from earlier exits only) and E / G / L's scramble guards",
            survivorship="n/a (indices)", paper_forward="shadow only (no locked data is left)")
    return out


# ================================================================================================ the run
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def cmd_shapes():
    u, E = C.Universe(), C.ENets()
    v, wf = C.needed_shapes(E, u)
    (CACHE / "shapes.json").write_text(json.dumps(v))
    print(len(v), json.dumps(wf))


def run():
    t0 = time.time()
    W = World()
    u = W.u
    par = dict(eg=parity_eg(W), lfits=json.loads((CACHE / "lfits_parity.json").read_text()),
               cands=json.loads((CACHE / "cands_meta.json").read_text()) | {"base_idx": "(omitted)"})
    print("parity", json.dumps(_clean(par["eg"])), round(time.time() - t0), flush=True)
    crows, cdata, crec = c_rows(W)
    rank = wf_rank(W)
    wrows, wdata, wrec = wf_rows(W, rank)
    crows += wrows
    cdata.update(wdata)
    crec.update(wrec)
    print("C rows", len(crows), round(time.time() - t0), flush=True)
    lrows, lpar = l_rows(W)
    par["L_own_2x"] = lpar
    erows, grows = e_rows(), g_rows()
    base = dict(id="BASE", family="BASE", kind="base", recipe="R72 today: the app's exit, R202's trades, 1 lot")
    base.update(C.score(u, u.base_lots(), u.base, False))

    # ---- neighbours of C rows
    cg = {r["id"]: r["goal"] for r in crows}
    for r in crows:
        if r["kind"] in ("fixed", "wf"):
            kids = [k for k in cg if k.startswith(r["id"] + "~nb")]
            r["neighbours_ok"] = bool(r["goal"] and kids and all(cg[k] for k in kids))
            r["nb_rule"] = f"its {len(kids)} neighbour rows meet the goal"
            r["nb_failing"] = [k.split("~nb:")[1] for k in kids if not cg[k]]
        else:
            r["neighbours_ok"] = False
            r["nb_rule"] = "a neighbour row"

    # ---- the joint selection
    J = pd.DataFrame(erows + grows + lrows + crows)
    J["p"] = J["p"].astype(float)
    J["q_joint"] = RB.bh(J["p"].to_numpy(float))
    J["neighbours_ok"] = J.neighbours_ok.fillna(False).astype(bool)
    J["checks"] = (J.q_joint <= 0.10).astype(int) + J.dd_ok.astype(int) + J.neighbours_ok.astype(int)
    J["finalist"] = J.goal & (J.q_joint <= 0.10) & J.dd_ok & J.neighbours_ok & (J.id != "E-WF")
    fin = J[J.finalist].sort_values("net_per_lot", ascending=False).head(3)
    top = []
    if not len(fin):
        g = J[J.goal].sort_values(["checks", "q_joint", "net_per_lot"], ascending=[False, True, False])
        seen = set()
        for _, r in g.iterrows():
            if r.family in seen:
                continue
            seen.add(r.family)
            top.append(r.id)
            if len(top) == 3:
                break
        for _, r in J.sort_values("q_joint").iterrows():
            if len(top) >= 3:
                break
            if r.id not in top:
                top.append(r.id)
    sel = list(fin.id) if len(fin) else top
    print("joint", len(J), "goal", int(J.goal.sum()), "finalists", list(fin.id), "top", top, round(time.time() - t0),
          flush=True)

    # ---- the eight tests (rows that C can rebuild: C rows; E / G / L rows are rebuilt here as C-style rows)
    data = dict(cdata)
    data["BASE"] = (u.base_lots(), u.base, False, {b: None for b in BN})
    for rid in sel:
        if rid in data:
            continue
        fam = J.set_index("id").loc[rid, "family"]
        if fam == "E" and rid in W.xn:
            n = W.nets({b: rid for b in BN})
            data[rid] = (u.base_lots(), n, False, {b: rid for b in BN})
        elif fam == "G":
            data[rid] = (u.base_lots() * C.gate_lots(u, rid), u.base, False, {b: None for b in BN})
        elif fam == "L" and rid in ("L_size_lr_r15_raw", "L_size_ens_r15_raw"):
            sk = "SLR" if "_lr_" in rid else "SEN"          # L's lots (stored scores = the refit's, parity 0)
            data[rid] = (u.base_lots() * W.size_lots(sk), u.base, True, {b: None for b in BN})
    extra = [i.replace("-nr", "-rw") for i in sel if i.startswith("C-") and i.endswith("-nr")
             and i.replace("-nr", "-rw") in data]          # the re-walked twin of a C row, for reference
    tests_ids = ["BASE"] + [i for i in sel if i in data] + extra
    Jt = pd.concat([J, pd.DataFrame([base])], ignore_index=True)
    tests = eight_tests(W, tests_ids, data, Jt)
    print("tests", round(time.time() - t0), flush=True)

    # ---- outputs
    Cr = J[J.family == "C"].copy()
    keep = [c for c in Cr.columns if not c.startswith("L_r198") and c != "no_filtering_any"]
    Cr[keep].to_csv(HERE / "registry.csv", index=False)
    J[["id", "family", "kind", "goal", "net_s2", "net_per_lot", "trades", "win", "max_dd", "dd_ok", "p", "q_joint",
       "neighbours_ok", "finalist"]].to_csv(CACHE / "joint.csv", index=False)
    jr = J.set_index("id")

    def brief(rid):
        r = jr.loc[rid] if rid != "BASE" else pd.Series(base)
        d = dict(id=rid, family=r.get("family"), recipe=r.get("recipe"), goal=r.get("goal"), goal_tk=r.get("goal_tk"),
                 net_s2=r.get("net_s2"), net_tk=r.get("net_tk"), net_1x=r.get("net_1x"), net_per_lot=r.get("net_per_lot"),
                 trades=r.get("trades"), lots=r.get("lots"), win=r.get("win"), pf=r.get("pf"), max_dd=r.get("max_dd"),
                 base_max_dd=r.get("base_max_dd"), dd_ok=r.get("dd_ok"), payoff=r.get("payoff"), be_win=r.get("be_win"),
                 p=r.get("p"), q_joint=r.get("q_joint"), neighbours_ok=r.get("neighbours_ok"),
                 nb_failing=r.get("nb_failing"), overlaps=r.get("overlaps"), new_trades=r.get("new_trades"),
                 dropped_base=r.get("dropped_base"), rewalked=r.get("rewalked"), in_sample_pick=r.get("in_sample_pick"))
        d["blocks"] = {b: dict(trades=r.get(f"{b}_trades_s2"), win=r.get(f"{b}_win_s2"), net=r.get(f"{b}_net_s2"),
                               base_net=r.get(f"{b}_base_net_s2"), base_win=r.get(f"{b}_base_win_s2"),
                               avg_lots=r.get(f"{b}_avg_lots"), goal=r.get(f"{b}_goal_s2")) for b in BN}
        return _clean(d)

    counts = {f: dict(rows=int((J.family == f).sum()), goal=int(J[J.family == f].goal.sum()),
                      goal_nb=int((J[J.family == f].goal & J[J.family == f].neighbours_ok).sum()),
                      goal_nb_dd=int((J[J.family == f].goal & J[J.family == f].neighbours_ok & J[J.family == f].dd_ok).sum()),
                      min_p=float(J[J.family == f].p.min()), min_q_joint=float(J[J.family == f].q_joint.min()),
                      q_le_010=int((J[J.family == f].q_joint <= 0.10).sum())) for f in ("E", "G", "L", "C")}
    cpar = Cr[Cr.kind.isin(["fixed", "wf"])]
    res = dict(
        study="R211 family C (combinations) and the joint selection", written="1 Dec 2026",
        primary_2x="R186's engine at SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks), levels at that SLIP (E / G's net2)",
        reconciliation=_clean(dict(
            cause="L's r211lbase priced 2x with R198's Engine.price(slip=SLIP2): SLIP2 reaches the fills only; the V4 "
                  "breakeven and V5 L500 lock levels read the engine's module E.SLIP (still SLIP1)",
            flipped_win_to_loss=int(((u.g.net2 > 0) & (pd.read_parquet(C.ECACHE.parent / "L" / "base2x.parquet").e2x <= 0)).sum()),
            L_rows_rescored=len(lrows), parity=par)),
        baseline=brief("BASE"),
        counts=dict(total_rows=int(len(J)), by_family=counts, goal=int(J.goal.sum()), q_le_010=int((J.q_joint <= 0.10).sum()),
                    min_q_joint=float(J.q_joint.min()), finalists=int(len(fin))),
        finalists=[brief(i) for i in fin.id], top_rows_for_information=[brief(i) for i in top],
        c_parent_rows=[{k: v for k, v in brief(i).items() if k in ("id", "goal", "net_s2", "net_per_lot", "win", "max_dd",
                                                                     "base_max_dd", "p", "q_joint", "neighbours_ok",
                                                                     "nb_failing", "new_trades", "dropped_base")}
                       for i in cpar.sort_values("net_per_lot", ascending=False).id],
        c_goal_rows_top20=[brief(i) for i in Cr[Cr.goal].sort_values("net_per_lot", ascending=False).head(20).id],
        c_goal_row_ids=list(Cr[Cr.goal].sort_values("net_per_lot", ascending=False).id),
        leads_rescored_at_primary={i: dict(brief(i), **({k: jr.loc[i, k] for k in jr.columns if k.startswith("L_r198")}
                                                         if jr.loc[i, "family"] == "L" else {}))
                                   for i in list(C.EXITS.values()) + ["E-WF", "Q:f_ret5:ge:q20", "Q:f_ret5:ge:q33",
                                                                       "L_size_lr_r15_raw", "L_size_ens_r15_raw"]},
        lowest_q_joint=[brief(i) for i in J.sort_values("q_joint").head(10).id],
        wf_rank_top5={b: rank[b][:5] for b in BN}, wf_shapes_E=W.wf,
        l_primary_goal_rows=[r["id"] for r in lrows if r["goal"]],
        eight_tests=_clean(tests), recipes=_clean({k: v for k, v in crec.items() if "~" not in k}),
        notes=["p = one-sided paired sign-flip (robust.sign_flip_p, 10,000 flips, seed 2) of day P&L (row - baseline at the "
               "same lots), T1 - T3 days; q_joint = BH across every row of E, G, L (primary) and C",
               "fixed C rows are in-sample picks (their components chosen after reading E / G / L over the whole window); "
               "C-WF is chosen per block on training rows only",
               "-rw rows re-run the app's walk (one open trade per index and side, 2 fresh fills a side a day, the R151 "
               "picker after the walk) under the row's exit; -nr rows keep the app's entries",
               "no locked data is left: a pass leads at most to a logged-only shadow switch"],
        seconds=round(time.time() - t0))
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1, default=str))
    frozen(W, sel, crec, jr)
    print(json.dumps(_clean(res["counts"]), indent=1))
    return res


def frozen(W: World, sel: list, crec: dict, jr) -> None:
    """The top rows as specs for family U's `price_rule(spec)` (U/u_price.py): exit {"recipe": r209esim shape, money 1}
    (U caches the 1-ITM path only), keep {"column", "op", "thr", "nan"} on R199's f_* columns; what U cannot express is
    stated per rule (re-walk, sizing, per-block choices)."""
    out = []
    for rid in sel:
        r = jr.loc[rid]
        rec = crec.get(rid)
        spec = dict(id=f"R211C:{rid}", note="")
        lim = []
        if r.family == "C" and rec and "exit" in rec and isinstance(rec["exit"], dict) and "T1" in rec["exit"]:
            exs = {rec["exit"][b] for b in BN}
            ex = rec["exit"]["T3"]
            gate, gthr, size = rec.get("gate"), rec.get("gate_thr"), rec.get("size")
        elif r.family == "E":
            exs, ex, gate, gthr, size = {rid}, rid, None, None, None
        elif r.family == "G":
            exs, ex, gate, gthr, size = {None}, None, rid, C.gate_thresholds(W.u, rid), None
        else:
            exs, ex, gate, gthr, size = {None}, None, None, None, None
            lim.append("an L row: a learned model trained on raw rows from Aug 2021, so 2021 - 2024 are not unseen for it")
        if len(exs) > 1:
            lim.append("per-block exit choices; frozen at the last block's (T3) choice")
        if ex is None:
            spec["exit"] = "app"
        else:
            sh = dict(W.E.shape[ex])
            if sh.get("money", 1) != 1:
                lim.append(f"exit at money {sh['money']} (U caches the 1-ITM path only): not priceable by U as is")
            spec["exit"] = {"recipe": sh, "e_vid": ex}
        if gate:
            g = gate.split(":")
            spec["keep"] = {"column": g[1], "op": ">=" if g[2] == "ge" else "<=", "thr": gthr["T3"], "nan": "take"}
            lim.append(f"gate threshold frozen at T3's training value ({gthr['T3']:.6g}; T1 {gthr['T1']:.6g}, T2 "
                       f"{gthr['T2']:.6g}); U's f_ret5 comes from R199's dataset, which has no BANKNIFTY rows, so U takes "
                       "every BANKNIFTY trade while G / C gated them")
        else:
            spec["keep"] = None
        if size:
            spec["lots"] = dict(size)
            lim.append("sizing by L's r15 model: trained on raw rows from Aug 2021, so it cannot be scored on unseen "
                       "2021 - 2024 (as U-d); U prices it at 1 lot only")
        if r.get("rewalked") is True:
            lim.append("re-walked: U prices the baseline's walked trades without a re-walk (its convention); the -nr twin "
                       "of this row is what U measures")
        spec["note"] = "; ".join(lim) if lim else "fully expressible"
        spec["c_row"] = dict(family=r.family, goal=bool(r.goal), net_s2=r.net_s2, p=r.p, q_joint=r.q_joint)
        out.append(spec)
    # the part of each top C row U can price as it is: its exit and gate at 1 lot, not re-walked (and the exit alone)
    cores = []
    for rid in sel:
        rec = crec.get(rid)
        if not (rid.startswith("C-") and rec and isinstance(rec.get("exit"), dict)):
            continue
        ex = rec["exit"]["T3"]
        for tag, gate in (("exit+gate", rec.get("gate")), ("exit", None)):
            sid = f"R211C:core:{ex}" + (f"+{gate}" if gate else "")
            if ex is None or any(c["id"] == sid for c in cores):
                continue
            g = gate.split(":") if gate else None
            thr = C.gate_thresholds(W.u, gate) if gate else None
            cores.append(dict(id=sid, of=rid, part=tag, exit={"recipe": dict(W.E.shape[ex]), "e_vid": ex},
                              keep=None if not g else {"column": g[1], "op": ">=" if g[2] == "ge" else "<=",
                                                       "thr": thr["T3"], "nan": "take"},
                              note="1 lot, not re-walked; gate threshold frozen at T3's training value"
                                   + ("" if not g else f" (T1 {thr['T1']:.6g}, T2 {thr['T2']:.6g}, T3 {thr['T3']:.6g})")))
    (HERE / "frozen_rules.json").write_text(json.dumps(_clean(dict(
        written="1 Dec 2026", format="family U's price_rule(spec) (research/hunt/r211_r72_enhance/U/u_price.py): id, "
        "exit ('app' or {'recipe': r209esim / r211esim shape, money 1 = the trade's own 1-ITM path}), keep (None or "
        "{column, op, thr, nan}); 'lots' and 'note' are extra keys U ignores (U prices 1 lot, no re-walk); the shapes "
        "carry r211esim's tgt_f = -1 (no % target), a key r209esim's Pricer does not read",
        status="candidates only: no finalist (joint BH q >= 0.148); each id is read on the unseen years once by U",
        rules=out, u_priceable_cores=cores)), indent=1, default=str))


if __name__ == "__main__":
    {"run": run, "shapes": cmd_shapes}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
