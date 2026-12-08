"""R213 family C and the joint selection (../PREREG_C.md sections 1 - 7).

    X="IRAALGO_LAKE=... IRAALGO_CACHE=... R51_CLEAN=1 R176_POST=1"            (as r213cwalk.py)
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213cwalk.py cands      # candidates and paths
    python3 research/hunt/r213_liq_enhance/C/r213csearch.py shapes             # the exit shapes C prices -> shapes.json
    python3 research/hunt/r213_liq_enhance/C/r213ceng.py price                 # -> cnets.npz
    OMP_NUM_THREADS=1 python3 -I research/hunt/r213_liq_enhance/C/r213cl.py   # L refits -> lfits.pkl
    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213csearch.py run
    # -> C/registry.csv, C/results.json, C/frozen_rules.json (trade lists and nets stay in ~/.cache/iraalgo/r213/C)

Family C combines E's exits, G's gates and L's skips and sizes on Liquidity 15+5, at whole lots, scored per block (T1 / T2
/ T3) at the primary 2x (R186's SLIP2, levels at that SLIP) against the app's Liquidity trades at the same whole lots, not
re-walked and re-walked (Liquidity's own walk, one trade a book, gates and skips before the walk), for the original goal
and for Boss's Goal 65; then one BH across every row of E, G, L and C, the finalist rule, the walk-forward version and the
eight tests for the top 3 rows. Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought.
Plain-English notes, 1 Dec 2026.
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
import r213cfam as C  # noqa: E402
from r213cfam import BN, RB  # noqa: E402

STUDY = HERE.parent
CACHE = C.CACHE
START, FLOOR = 50_000.0, 25_000.0
COSTK = (("s2", 1), ("s2", 2), ("1x", 1), ("1x", 2), ("tk", 1), ("tk", 2))
NETKEY = {("s2", 1): "ns2", ("s2", 2): "ns2k2", ("1x", 1): "n1", ("1x", 2): "n1k2", ("tk", 1): "ntk"}


# ================================================================================================ shapes
def e_picks() -> dict:
    reg = pd.read_csv(STUDY / "E" / "registry.csv", usecols=["vid", "desc"])
    d = reg.set_index("vid").desc
    return json.loads(d["E-WF"].split(": ", 1)[1])


def wf_shapes(E: C.ENets, u: C.Universe) -> dict:
    """E-WF re-picked per block on the block's training rows (E's key, by net): {block: [rank 1, rank 2]}."""
    base2 = u.g.net2.to_numpy(float)
    return {b: E.rank(base2, tr) for b, (tr, _) in u.Fb.items()}


def cmd_shapes():
    u, E = C.Universe(), C.ENets()
    wf = wf_shapes(E, u)
    own = e_picks()
    assert {b: wf[b][0] for b in BN} == own, (wf, own)
    v = list(C.EXITS.values())
    for x in C.EXITS.values():
        v += E.neighbours(x)
    for b in BN:
        v += wf[b]
    v = list(dict.fromkeys(v)) + ["APPX"]
    (CACHE / "shapes.json").write_text(json.dumps(v))
    (CACHE / "wf_shapes.json").write_text(json.dumps(wf))
    print(len(v), json.dumps(wf), "E-WF parity ok")


# ================================================================================================ the world
class World:
    def __init__(self):
        self.u = u = C.Universe()
        self.E = C.ENets()
        z = np.load(CACHE / "cnets.npz")
        self.vids = [str(v) for v in z["vids"]]
        assert self.vids == json.loads((CACHE / "shapes.json").read_text())
        self.xn = {v: {ck: z[k][j] for ck, k in NETKEY.items()} for j, v in enumerate(self.vids)}
        for v in self.vids:
            self.xn[v][("tk", 2)] = np.full(u.n, np.nan)
        self.xr1v = {v: z["xr1"][j] for j, v in enumerate(self.vids)}
        self.wf = json.loads((CACHE / "wf_shapes.json").read_text())
        self.L = C.LParts(u)
        self._gate, self._skip, self._size, self._walk = {}, {}, {}, {}

    # ---- components
    def exit_per_block(self, ek, nb=None) -> dict:
        if ek is None:
            return {b: None for b in BN}
        if ek == "EWF":
            return {b: self.wf[b][1 if nb == "r2" else 0] for b in BN}
        return {b: nb or C.EXITS[ek] for b in BN}

    def nets(self, ex: dict) -> dict:
        u = self.u
        out = {ck: np.full(u.n, np.nan) for ck in COSTK}
        for b in BN:
            te = u.blk == b
            src = u.app if ex[b] is None else self.xn[ex[b]]
            for ck in COSTK:
                out[ck][te] = np.asarray(src[ck], float)[te]
        return out

    def xr1(self, ex: dict) -> np.ndarray:
        u = self.u
        out = u.xr1_app.copy()
        for b in BN:
            if ex[b] is not None:
                te = u.blk == b
                out[te] = self.xr1v[ex[b]][te]
        if ex["T1"] is not None:                              # pre-T1 candidates take T1's exit (never scored)
            pre = (u.blk == "")
            out[pre] = self.xr1v[ex["T1"]][pre]
        return out

    def filled(self, ex: dict) -> np.ndarray:
        u = self.u
        out = np.ones(u.n, bool)
        for b in BN:
            if ex[b] is not None:
                te = u.blk == b
                out[te] = np.isfinite(self.xn[ex[b]][("1x", 1)][te])
        return out

    def gate(self, gid: str) -> np.ndarray:
        if gid not in self._gate:
            u = self.u
            out = np.ones(u.n, bool)
            for b in BN:
                te = u.blk == b
                out[te] = C.gate_keep(u, gid, b)[te]
            self._gate[gid] = out
        return self._gate[gid]

    def skip(self, sk: str, shift=None) -> np.ndarray:
        k = (sk, shift)
        if k not in self._skip:
            self._skip[k] = self.L.lots(sk, shift) > 0
        return self._skip[k]

    def size(self, zk: str, q=None) -> np.ndarray:
        k = (zk, q)
        if k not in self._size:
            self._size[k] = self.L.lots(zk, q)
        return self._size[k]

    def take(self, ex: dict, rw: bool, elig: np.ndarray) -> np.ndarray:
        u = self.u
        if not rw:
            return u.is_base & elig & u.sc
        key = (tuple(ex[b] for b in BN), elig.tobytes())
        if key not in self._walk:
            self._walk[key] = u.walk(self.xr1(ex), self.filled(ex), elig) & u.sc
        return self._walk[key]

    def row(self, ek, gk, sk, zk, rw, exit_nb=None, gate_nb=None, skip_shift=None, size_q=None):
        ex = self.exit_per_block(ek, exit_nb)
        elig = np.ones(self.u.n, bool)
        g = gate_nb or (C.GATES[gk] if gk else None)
        if g:
            elig &= self.gate(g)
        if sk:
            elig &= self.skip(sk, skip_shift)
        t = self.take(ex, rw, elig)
        lots = t.astype(float)
        if zk:
            lots = lots * self.size(zk, size_q)
        xr = None if (rw or all(v is None for v in ex.values())) else self.xr1(ex)
        return lots, self.nets(ex), bool(zk), xr, ex


# ================================================================================================ family C rows
def name_of(ek, gk, sk, zk, rw) -> str:
    return "C-" + "-".join([ek or "app", gk or "nogate", sk or "noskip", zk or "1lot"]) + ("-rw" if rw else "-nr")


def combos() -> list:
    """(exit, gate, skip, size) of the fixed combinations (PREREG_C section 3): 106 without sizing, x2 sizes, and sizing on
    one component."""
    G, S, Z, X = tuple(C.GATES), tuple(C.SKIPS), tuple(C.SIZES), C.EXIT_KEYS
    base = [(e, g, None) for e, g in itertools.product(X, G)] + [(e, None, s) for e, s in itertools.product(X, S)] \
        + [(None, g, s) for g, s in itertools.product(G, S)] + [(e, g, s) for e, g, s in itertools.product(X, G, S)]
    out = [b + (None,) for b in base] + [b + (z,) for b in base for z in Z]
    out += [(e, None, None, z) for e, z in itertools.product(X, Z)] + [(None, g, None, z) for g, z in itertools.product(G, Z)] \
        + [(None, None, s, z) for s, z in itertools.product(S, Z)]
    return out


def alone() -> list:
    return [(e, None, None, None) for e in C.EXIT_KEYS] + [(None, g, None, None) for g in C.GATES] \
        + [(None, None, s, None) for s in C.SKIPS]


def recipe_text(ex, gate, sk, sshift, zk, zq, rw) -> str:
    return (f"exit " + " / ".join(f"{b}: {ex[b] or 'app exit'}" for b in BN) + f"; gate {gate or 'none'}"
            + f"; skip {C.L_NAME[sk] + ('' if sshift is None else f' q{sshift:+.2f}') if sk else 'none'}"
            + f"; size {C.L_NAME[zk] + ('' if zq is None else f' cut q{zq:.3f}') if zk else '1 lot'}"
            + ("; re-walked (gates / skips before the walk)" if rw else "; the app's entries"))


def c_rows(W: World) -> tuple:
    rows, data = [], {}

    def add(rid, kind, parent, ek, gk, sk, zk, rw, **kw):
        lots, nets, size, xr, ex = W.row(ek, gk, sk, zk, rw, **kw)
        r = dict(id=rid, family="C", kind=kind, parent=parent, exit=ek or "app", gate=gk or "", skip=sk or "",
                 size=zk or "1 lot", rewalked=rw, in_sample_pick=True,
                 recipe=recipe_text(ex, kw.get("gate_nb") or C.GATES.get(gk), sk, kw.get("skip_shift"), zk,
                                    kw.get("size_q"), rw))
        r.update(C.score(W.u, lots, nets, size, xr1=xr, random_pct=size and kind == "fixed"))
        rows.append(r)
        data[rid] = (lots, nets, size, ex)

    parents = []
    for rw in (False, True):
        for ek, gk, sk, zk in (alone() if rw else []) + combos():
            parents.append((name_of(ek, gk, sk, zk, rw), ek, gk, sk, zk, rw))
    t0 = time.time()
    for k, (rid, ek, gk, sk, zk, rw) in enumerate(parents):
        add(rid, "fixed", None, ek, gk, sk, zk, rw)
        nbs = []
        if ek == "EWF":
            nbs.append(("exit:EWF-rank2", dict(exit_nb="r2")))
        elif ek:
            nbs += [(f"exit:{v}", dict(exit_nb=v)) for v in W.E.neighbours(C.EXITS[ek])]
        if gk:
            nbs += [(f"gate:{g}", dict(gate_nb=g)) for g in C.GATE_NB[C.GATES[gk]]]
        if sk:
            nbs += [(f"skip:q{x:+.2f}", dict(skip_shift=x)) for x in C.SKIP_NB]
        if zk:
            nbs += [(f"size:q{q:.3f}", dict(size_q=q)) for q in C.SIZE_NB]
        for tag, kw in nbs:
            add(f"{rid}~nb:{tag}", "fixed_nb", rid, ek, gk, sk, zk, rw, **kw)
        if k % 100 == 0:
            print("C rows", k, len(parents), len(rows), round(time.time() - t0), flush=True)
    return rows, data


# ---- C-WF: per block, the recipe ranked first on the block's training rows
def wf_candidates() -> list:
    out = [(None, None, None, None)] + alone() + [(None, None, None, z) for z in C.SIZES if z != "Z200"]
    out += [c for c in combos() if c[3] != "Z200"]
    return out


def train_key(W: World, b: str, rec: tuple) -> tuple:
    """The recipe on block b's training app trades (nr): (goal met, net per lot) and the Goal-65 key."""
    u, L = W.u, W.L
    ek, gk, sk, zk = rec
    tr = u.F[b][0] & u.is_base
    ex = W.exit_per_block(ek)[b]
    n1 = u.app[("s2", 1)] if ex is None else W.xn[ex][("s2", 1)]
    n2 = u.app[("s2", 2)] if ex is None else W.xn[ex][("s2", 2)]
    m = tr.copy()
    if gk:
        m &= C.gate_keep(u, C.GATES[gk], b)
    if sk:
        m &= L.train_lots(sk, b) > 0
    lots = m.astype(float)
    if zk:
        lots = lots * np.where(L.train_lots(zk, b) > 0, L.train_lots(zk, b), 1.0)
    x = C.pick(n1, n2, lots)
    t = (lots > 0) & np.isfinite(x)
    if not t.any():
        return (False, -1e18), (False, False, -1e18, -1e18)
    size = zk is not None
    w = C._win(x, lots, t, size)
    s = float(x[t].sum())
    avg = float(lots[t].sum() / t.sum())
    bw = float((u.app[("s2", 1)][tr] > 0).mean())
    pi = min(1.0, int((t & (lots == 2)).sum()) / max(int(tr.sum()), 1)) if size else 0.0
    bs = float(((1 - pi) * u.app[("s2", 1)][tr] + pi * u.app[("s2", 2)][tr]).sum())
    ok = w >= max(bw, C.WIN_FLOOR) - 1e-12 and s > bs
    ok65 = w >= C.G65 - 1e-12 and s > 0
    return (bool(ok), s / avg), (bool(ok65), s > 0, s / avg if ok65 else w, s / avg)


def wf_rank(W: World) -> dict:
    out = {}
    cands = wf_candidates()
    for b in BN:
        ks = [(train_key(W, b, rec), -k, rec) for k, rec in enumerate(cands)]
        out[b] = {
            "goal": [dict(recipe=list(z[2]), train_goal=z[0][0][0], train_net_per_lot=round(z[0][0][1]))
                     for z in sorted(ks, key=lambda z: (z[0][0][0], z[0][0][1], z[1]), reverse=True)[:5]],
            "g65": [dict(recipe=list(z[2]), train_g65=z[0][1][0], train_pos=bool(z[0][1][1]), train_key=round(z[0][1][2], 4),
                         train_net_per_lot=round(z[0][1][3]))
                    for z in sorted(ks, key=lambda z: (z[0][1][0], z[0][1][1], z[0][1][2], z[0][1][3], z[1]),
                                    reverse=True)[:5]]}
    return out


def wf_rows(W: World, rank: dict) -> tuple:
    rows, data = [], {}
    u = W.u
    for tag, key in (("C-WF", "goal"), ("C-WF-65", "g65")):
        for pos, rw in ((0, False), (0, True), (1, False), (1, True)):
            rid = f"{tag}-{'rw' if rw else 'nr'}" + ("~nb:rank2" if pos else "")
            lots = np.zeros(u.n)
            nets = {ck: np.full(u.n, np.nan) for ck in COSTK}
            xr = np.full(u.n, -1)
            size, ex_all = False, {}
            for b in BN:
                ek, gk, sk, zk = rank[b][key][pos]["recipe"]
                lb, nb_, sz, xb, ex = W.row(ek, gk, sk, zk, rw)
                te = u.blk == b
                lots[te] = lb[te]
                for ck in COSTK:
                    nets[ck][te] = nb_[ck][te]
                xr[te] = (xb if xb is not None else u.xr1_app)[te]
                size |= sz
                ex_all[b] = ex[b]
            r = dict(id=rid, family="C", kind="wf" if not pos else "wf_nb", parent=None if not pos else rid.split("~")[0],
                     exit="per block", gate="per block", skip="per block", size="per block", rewalked=rw,
                     in_sample_pick=False,
                     recipe=" / ".join(f"{b}: {rank[b][key][pos]['recipe']}" for b in BN) + ("; re-walked" if rw else ""))
            r.update(C.score(u, lots, nets, size, xr1=None if rw else xr))
            rows.append(r)
            data[rid] = (lots, nets, size, ex_all)
    return rows, data


# ================================================================================================ E, G, L rows for the joint BH
def e_rows() -> list:
    reg = pd.read_csv(STUDY / "E" / "registry.csv", low_memory=False)
    reg = reg[reg.vid != "BASE"]
    tb = lambda s: s.astype(str).str.lower().eq("true")  # noqa: E731
    out = pd.DataFrame(dict(id=reg.vid, family="E", kind=reg.fam, goal=tb(reg.goal), g65=tb(reg.g65),
                            neighbours_ok=tb(reg.neighbours_ok), g65_neighbours_ok=tb(reg.g65_neighbours_ok),
                            dd_ok=tb(reg.dd_ok), net=reg.net, net_per_lot=reg.net, trades=reg.trades, win=reg.win,
                            max_dd=reg.max_dd, payoff=reg.payoff, be_win=reg.be_win, p=reg.p, min_win=reg.min_win,
                            pos_all=tb(reg.pos_all), recipe=reg.desc,
                            **{f"{b}_{k}": reg[f"{b}_{k}"] for b in BN for k in ("trades", "win", "net")}))
    return out.to_dict(orient="records")


def g_rows() -> list:
    reg = pd.read_csv(STUDY / "G" / "registry.csv")
    reg = reg[reg.id != "BASE"]
    tb = lambda s: s.astype(str).str.lower().eq("true")  # noqa: E731
    out = pd.DataFrame(dict(id=reg.id, family="G", kind=reg.family, goal=tb(reg.goal), g65=tb(reg.goal65),
                            neighbours_ok=tb(reg.neighbours_ok), g65_neighbours_ok=tb(reg.neighbours_ok65),
                            dd_ok=tb(reg.dd_ok), net=reg.net2, net_per_lot=reg.net2, trades=reg.n, win=reg.win,
                            max_dd=reg.max_dd, payoff=reg.payoff, be_win=reg.be_win, p=reg.p,
                            min_win=reg.min_block_win, pos_all=tb(reg.all_blocks_pos), recipe=reg.spec,
                            **{f"{b}_{k}": reg[f"{b}_{kk}"] for b in BN for k, kk in (("trades", "n"), ("win", "win"),
                                                                                    ("net", "net"))}))
    return out.to_dict(orient="records")


def l_rows() -> list:
    reg = pd.read_csv(STUDY / "L" / "registry.csv")
    tb = lambda s: s.astype(str).str.lower().eq("true")  # noqa: E731
    avg = reg.lots / reg.trades.clip(lower=1)
    out = pd.DataFrame(dict(id=reg.variant, family="L", kind=reg.use, goal=tb(reg.goal) & ~tb(reg.no_filtering_any),
                            g65=tb(reg.goal65), neighbours_ok=tb(reg.neighbours_ok),
                            g65_neighbours_ok=tb(reg.neighbours_goal65), dd_ok=reg.max_dd <= reg.base_max_dd,
                            net=reg.net, net_per_lot=(reg.net / avg).round(), trades=reg.trades, win=None,
                            max_dd=reg.max_dd, payoff=reg.payoff, be_win=reg.be_win, p=reg.p_paired,
                            min_win=reg.min_block_win, pos_all=tb(reg.net_pos_every_block), recipe=reg.variant,
                            **{f"{b}_{k}": reg[f"{b}_{k}"] for b in BN for k in ("trades", "win", "net")}))
    return out.to_dict(orient="records")


def parity_e(W: World) -> dict:
    """C's scorer on the fixed exits alone (the app's entries) against E's registry, and the base."""
    ereg = pd.read_csv(STUDY / "E" / "registry.csv", low_memory=False).set_index("vid")
    out = {}
    for ek, v in C.EXITS.items():
        lots, nets, size, xr, ex = W.row(ek, None, None, None, False)
        r = C.score(W.u, lots, nets, size, xr1=xr)
        e = ereg.loc[v]
        out[f"E:{v}"] = dict(net=(r["net"], int(e.net)), win=(r["win"], float(e.win)), p=(round(r["p"], 4), round(float(e.p), 4)),
                            blocks_equal=all(r[f"{b}_net"] == int(e[f"{b}_net"]) for b in BN))
    lots, nets, size, xr, ex = W.row(None, None, None, None, False)
    rb = C.score(W.u, lots, nets, size)
    out["BASE"] = dict(net=rb["net"], win=rb["win"], max_dd=rb["max_dd"], trades=rb["trades"],
                       blocks={b: (rb[f"{b}_trades"], rb[f"{b}_win"], rb[f"{b}_net"]) for b in BN})
    for gk, gid in C.GATES.items():
        lots, nets, size, xr, ex = W.row(None, gk, None, None, False)
        r = C.score(W.u, lots, nets, size)
        greg = pd.read_csv(STUDY / "G" / "registry.csv").set_index("id").loc[gid]
        out[f"G:{gid}"] = dict(net=(r["net"], int(greg.net2)), trades=(r["trades"], int(greg.n)),
                               p=(round(r["p"], 4), round(float(greg.p), 4)))
    lreg = pd.read_csv(STUDY / "L" / "registry.csv").set_index("variant")
    for sk in ("K30", "SLR"):
        lots, nets, size, xr, ex = W.row(None, None, sk, None, False)
        r = C.score(W.u, lots, nets, size)
        e = lreg.loc[C.L_NAME[sk]]
        out[f"L:{C.L_NAME[sk]}"] = dict(net=(r["net"], int(e.net)), trades=(r["trades"], int(e.trades)),
                                        p=(round(r["p"], 4), round(float(e.p_paired), 4)))
    for zk in ("ZNN", "Z200"):
        lots, nets, size, xr, ex = W.row(None, None, None, zk, False)
        r = C.score(W.u, lots, nets, size)
        e = lreg.loc[C.L_NAME[zk]]
        out[f"L:{C.L_NAME[zk]}"] = dict(net=(r["net"], int(e.net)), base_same=(r["base_net"], int(e.base_net)),
                                        p=(round(r["p"], 4), round(float(e.p_paired), 4)))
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
        x2 = C.pick(nets[("s2", 1)], nets[("s2", 2)], lots)
        for k, b in enumerate(BN):
            take = np.flatnonzero((u.blk == b) & (lots > 0) & np.isfinite(x2))
            spec.append(dict(name=f"{rid}|{b}", shape=ex[b] or "APPX", take=take.tolist(),
                             lots=lots[take].astype(int).tolist(), seed=213 + k))
    inp, outp = CACHE / "twins_in.json", CACHE / "twins_out.json"
    inp.write_text(json.dumps(dict(rows=spec, n=200)))
    subprocess.run([sys.executable, str(HERE / "r213ceng.py"), "twins", str(inp), str(outp)], check=True)
    tw = json.loads(outp.read_text())
    span = len(u.dlist)
    jr = J.set_index("id")
    for rid in sel:
        lots, nets, size, ex = data[rid]
        costs = {}
        for cost in ("s2", "1x", "tk"):
            x = C.pick(nets[(cost, 1)], nets[(cost, 2)], lots)
            t = u.sc & (lots > 0) & np.isfinite(x)
            two = bool((u.sc & (lots == 2)).any())
            costs[cost] = RB.stats(x[t], u.days[t]) if (cost != "tk" or not two) else "not priced at 2 lots"
        x2 = C.pick(nets[("s2", 1)], nets[("s2", 2)], lots)
        t = u.sc & (lots > 0) & np.isfinite(x2)
        dp = RB.day_pnl(x2[t], u.days[t])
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
            walk_forward=None if r is None else {b: dict(trades=r.get(f"{b}_trades"), win=r.get(f"{b}_win"),
                                                         net=r.get(f"{b}_net"), base_win=r.get(f"{b}_base_win"),
                                                         base_net=r.get(f"{b}_base_net"), goal=r.get(f"{b}_goal"),
                                                         g65=r.get(f"{b}_g65")) for b in BN},
            monte_carlo=mc, sign_flip_vs_base_p=None if r is None else r.get("p"),
            sign_flip_own_p=RB.sign_flip_p(dp.values),
            twins=dict(n=200, engine="E's r213esim (R207 Amendment C) at the primary 2x; the app's exit as APPX",
                       real_net_same_engine=round(real_net), real_win_same_engine=round(rw_, 4),
                       twin_net_mean=round(float(tn.mean())), twin_net_p95=round(float(np.percentile(tn, 95))),
                       p_net=RB.twin_p(real_net, tn), twin_win_mean=round(float(twin_win.mean()), 4),
                       p_win=RB.twin_p(rw_, twin_win)),
            overfitting=None if r is None else dict(q_joint=r.get("q_joint"), neighbours_ok=r.get("neighbours_ok"),
                                                    g65_neighbours_ok=r.get("g65_neighbours_ok"), rows_in_bh=int(len(J))),
            lookahead="C/test_r213c.py (per-block choices, thresholds and cuts read training rows only; the re-walk decides "
                      "a candidate from earlier exits only; the refit's rows end before the cut-off) and E / G / L's guards",
            survivorship="n/a (indices)", paper_forward="shadow only (no locked data is left)")
    return out


# ================================================================================================ the run
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return [_clean(v) for v in o.tolist()]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def neighbours(rows: list) -> None:
    """A parent row's neighbours pass when every one of its neighbour rows meets the goal (and Goal 65 separately)."""
    by_parent: dict = {}
    for r in rows:
        if r.get("parent"):
            by_parent.setdefault(r["parent"], []).append(r)
    for r in rows:
        if r["kind"] in ("fixed", "wf"):
            kids = by_parent.get(r["id"], [])
            r["n_neighbours"] = len(kids)
            r["neighbours_ok"] = bool(r["goal"] and kids and all(k["goal"] for k in kids))
            r["g65_neighbours_ok"] = bool(r["g65"] and kids and all(k["g65"] for k in kids))
            r["nb_failing"] = [k["id"].split("~nb:")[1] for k in kids if not k["goal"]][:12]
            r["nb65_failing"] = [k["id"].split("~nb:")[1] for k in kids if not k["g65"]][:12]
        else:
            r["neighbours_ok"] = r["g65_neighbours_ok"] = False


def run():
    t0 = time.time()
    W = World()
    u = W.u
    par = dict(e_g_l=parity_e(W), lfits=W.L.parity, feat=u.feat_parity,
               cands={k: v for k, v in json.loads((CACHE / "cands_meta.json").read_text()).items() if k != "base_idx"})
    print("parity", json.dumps(_clean(par["e_g_l"])), round(time.time() - t0), flush=True)
    crows, cdata = c_rows(W)
    rank = wf_rank(W)
    wrows, wdata = wf_rows(W, rank)
    crows += wrows
    cdata.update(wdata)
    neighbours(crows)
    print("C rows", len(crows), round(time.time() - t0), flush=True)
    base = dict(id="BASE", family="BASE", kind="base", recipe="Liquidity 15+5 today: the app's exit, R202's trades, 1 lot")
    lb, nb_, _, _, _ = W.row(None, None, None, None, False)
    base.update(C.score(u, lb, nb_, False))
    base2 = dict(id="BASE_2LOT", family="BASE", kind="base", recipe="Liquidity 15+5 today at 2 lots every trade")
    base2.update(C.score(u, lb * 2, nb_, True))
    cdata["BASE"] = (lb, nb_, False, {b: None for b in BN})
    # ---- the joint selection
    J = pd.DataFrame(e_rows() + g_rows() + l_rows() + crows)
    J["p"] = J["p"].astype(float)
    J["q_joint"] = RB.bh(J["p"].to_numpy(float))
    for c in ("neighbours_ok", "g65_neighbours_ok", "dd_ok", "goal", "g65", "pos_all"):
        J[c] = J[c].fillna(False).astype(bool)
    wf_ok = {"E": bool(J[(J.family == "E") & J.id.isin(["E-WF", "E-WF-W", "E-WF-65"])].goal.any()),
             "G": bool(J[(J.family == "G") & J.kind.astype(str).str.startswith("wf")].goal.any()),
             "L": False, "C": bool(J[J.id.isin(["C-WF-nr", "C-WF-rw"])].goal.any())}
    J["wf_ok"] = J.family.map(wf_ok)
    J["checks"] = (J.q_joint <= 0.10).astype(int) + J.dd_ok.astype(int) + J.neighbours_ok.astype(int) + J.wf_ok.astype(int)
    J["checks65"] = (J.q_joint <= 0.10).astype(int) + J.dd_ok.astype(int) + J.g65_neighbours_ok.astype(int)
    J["finalist"] = J.goal & (J.q_joint <= 0.10) & J.dd_ok & J.neighbours_ok & J.wf_ok
    fin = J[J.finalist].sort_values("net_per_lot", ascending=False).head(3)
    nonwf = ~J.kind.astype(str).str.contains("nb") & ~J.id.astype(str).str.contains("~")
    goal_rows = J[J.goal & nonwf].sort_values(["checks", "net_per_lot"], ascending=False)
    g65_rows = J[J.g65 & nonwf].sort_values(["checks65", "net_per_lot"], ascending=False)
    poswin = J[J.pos_all & nonwf].sort_values(["min_win", "net_per_lot"], ascending=False)
    sel = list(fin.id)
    if not sel:
        picks = []
        if len(goal_rows):
            picks.append(goal_rows.id.iloc[0])
        if len(g65_rows):
            picks.append(g65_rows.id.iloc[0])
        elif len(poswin):
            picks.append(poswin.id.iloc[0])
        cg = J[(J.family == "C") & J.goal & nonwf].sort_values(["q_joint", "net_per_lot"], ascending=[True, False])
        for rid in cg.id:
            if rid not in picks:
                picks.append(rid)
                break
        for rid in J[nonwf].sort_values("q_joint").id:
            if len(picks) >= 3:
                break
            if rid not in picks:
                picks.append(rid)
        sel = picks[:3]
    print("joint", len(J), "goal", int(J.goal.sum()), "g65", int(J.g65.sum()), "finalists", list(fin.id), "top", sel,
          round(time.time() - t0), flush=True)
    # ---- the eight tests (C rows and the baseline; an E / G / L row is rebuilt as a C-style row where C can)
    data = dict(cdata)
    for rid in sel:
        if rid in data:
            continue
        fam = J.set_index("id").loc[rid, "family"]
        if fam == "E" and rid in W.xn:
            lots, nets, size, xr, ex = W.row(None, None, None, None, False)
            data[rid] = (lots, W.nets({b: rid for b in BN}), False, {b: rid for b in BN})
        elif fam == "G" and rid in C.GATES.values():
            gk = [k for k, v in C.GATES.items() if v == rid][0]
            lots, nets, size, xr, ex = W.row(None, gk, None, None, False)
            data[rid] = (lots, nets, False, ex)
        elif fam == "L" and rid in C.L_NAME.values():
            k = [k for k, v in C.L_NAME.items() if v == rid][0]
            lots, nets, size, xr, ex = (W.row(None, None, k, None, False) if k in C.SKIPS
                                        else W.row(None, None, None, k, False))
            data[rid] = (lots, nets, size, ex)
    extra = []
    for i in sel:
        if i.startswith("C-") and "~" not in i:
            tw_ = i[:-3] + ("-rw" if i.endswith("-nr") else "-nr")
            if tw_ in data and tw_ not in sel:
                extra.append(tw_)
    tests_ids = ["BASE"] + [i for i in sel if i in data] + extra + ["C-WF-nr", "C-WF-65-nr"]
    Jt = pd.concat([J, pd.DataFrame([base])], ignore_index=True)
    tests = eight_tests(W, tests_ids, data, Jt)
    print("tests", round(time.time() - t0), flush=True)
    # ---- outputs
    Cr = J[J.family == "C"].copy()
    Cr.to_csv(HERE / "registry.csv", index=False)
    J[["id", "family", "kind", "goal", "g65", "net", "net_per_lot", "trades", "win", "min_win", "max_dd", "dd_ok", "p",
       "q_joint", "neighbours_ok", "g65_neighbours_ok", "wf_ok", "finalist"]].to_csv(CACHE / "joint.csv", index=False)
    store = {rid: dict(lots=v[0], net2=C.pick(v[1][("s2", 1)], v[1][("s2", 2)], v[0]),
                       net1=C.pick(v[1][("1x", 1)], v[1][("1x", 2)], v[0]), ex=v[3])
             for rid, v in cdata.items() if "~" not in rid}
    pd.to_pickle(dict(rows=store, days=u.days, blk=u.blk, base_idx=u.base_idx, und=u.c.und.values), CACHE / "rows.pkl")
    jr = J.set_index("id")
    allr = pd.concat([J, pd.DataFrame([base, base2])], ignore_index=True).set_index("id")

    def brief(rid):
        r = allr.loc[rid]
        keys = ("family", "kind", "recipe", "goal", "g65", "net", "net_per_lot", "base_net", "trades", "lots", "win",
                "min_win", "pf", "max_dd", "base_max_dd", "dd_ok", "payoff", "be_win", "p", "p_vs_2lot", "p_vs_1lot",
                "random_pct", "random_mean", "base2_net", "q_joint", "neighbours_ok", "g65_neighbours_ok", "nb_failing",
                "nb65_failing", "wf_ok", "overlaps", "new_trades", "dropped_base", "rewalked", "in_sample_pick", "net_1x",
                "net_tk", "nofill", "pos_all")
        d = dict(id=rid, **{k: r.get(k) for k in keys})
        d["blocks"] = {b: {k: r.get(f"{b}_{k}") for k in ("trades", "two_lot", "win", "net", "base_win", "base_net",
                                                            "goal", "g65", "net_1x")} for b in BN}
        return _clean(d)

    counts = {f: dict(rows=int((J.family == f).sum()), goal=int(J[J.family == f].goal.sum()),
                      g65=int(J[J.family == f].g65.sum()),
                      goal_nb=int((J[J.family == f].goal & J[J.family == f].neighbours_ok).sum()),
                      g65_nb=int((J[J.family == f].g65 & J[J.family == f].g65_neighbours_ok).sum()),
                      min_p=float(J[J.family == f].p.min()), min_q_joint=float(J[J.family == f].q_joint.min()),
                      q_le_010=int((J[J.family == f].q_joint <= 0.10).sum())) for f in ("E", "G", "L", "C")}
    cpar = Cr[Cr.kind.isin(["fixed", "wf"])]
    cg = cpar[cpar.goal].sort_values("net_per_lot", ascending=False)
    c65 = cpar[cpar.g65].sort_values("net_per_lot", ascending=False)
    cpos = cpar[cpar.pos_all].sort_values(["min_win", "net_per_lot"], ascending=False)
    beat = J[J.g65 & (J.net_per_lot > base["net"])]
    res = dict(
        study="R213 family C (combinations on Liquidity 15+5) and the joint selection", written="1 Dec 2026",
        primary_2x="R186's engine at SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks), levels at that SLIP; variant "
                   "exits through r213esim at the same costs; whole lots priced at the k-lot quantity",
        parity=_clean(par), baseline=brief("BASE"), baseline_2lot=brief("BASE_2LOT"),
        counts=dict(total_rows=int(len(J)), by_family=counts, goal=int(J.goal.sum()), g65=int(J.g65.sum()),
                    q_le_010=int((J.q_joint <= 0.10).sum()), min_q_joint=float(J.q_joint.min()), finalists=int(len(fin)),
                    c_parents=int(len(cpar)), c_neighbour_rows=int((Cr.kind == "fixed_nb").sum()), wf_ok=wf_ok,
                    g65_rows_beating_base_net=int(len(beat))),
        finalists=[brief(i) for i in fin.id], top3=[brief(i) for i in sel],
        original_goal=dict(best_all=[brief(i) for i in goal_rows.id.head(10)],
                           best_c=[brief(i) for i in cg.id.head(15)], c_goal_parents=int(len(cg)),
                           c_goal_parents_nb=int(cg.neighbours_ok.sum())),
        goal65=dict(rows_all=int(J.g65.sum()), best_all=[brief(i) for i in g65_rows.id.head(10)],
                    best_c=[brief(i) for i in c65.id.head(15)], c_g65_parents=int(len(c65)),
                    beats_base_net=[brief(i) for i in beat.sort_values("net_per_lot", ascending=False).id.head(10)],
                    highest_net=brief(g65_rows.sort_values("net_per_lot", ascending=False).id.iloc[0]) if len(g65_rows) else None,
                    highest_win_pos_all=[brief(i) for i in poswin.id.head(10)],
                    highest_win_pos_all_c=[brief(i) for i in cpos.id.head(10)]),
        c_top_by_net=[brief(i) for i in cpar.sort_values("net_per_lot", ascending=False).id.head(15)],
        c_wf=[brief(i) for i in Cr[Cr.kind.isin(["wf", "wf_nb"])].id], wf_rank=rank,
        lowest_q_joint=[brief(i) for i in J.sort_values("q_joint").id.head(10)],
        eight_tests=_clean(tests),
        notes=["p = one-sided paired day sign flip (10,000 flips, seed 2) of (row - the baseline at the same whole lots) at "
               "the primary 2x over T1 - T3 days; q_joint = BH across every row of E, G, L and C",
               "fixed C rows are in-sample picks (their components chosen after E / G / L read the whole window); C-WF and "
               "C-WF-65 are chosen per block on training rows only",
               "-rw rows re-run Liquidity's walk (one trade a book) under the row's exit, gates and skips acting on the "
               "candidates before the walk; -nr rows keep the app's entries (a removed trade is not re-filled)",
               "no locked data is left: a pass leads at most to a logged-only shadow switch"],
        seconds=round(time.time() - t0))
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1, default=str))
    print(json.dumps(_clean(res["counts"]), indent=1))
    return res


if __name__ == "__main__":
    {"shapes": cmd_shapes, "run": run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
