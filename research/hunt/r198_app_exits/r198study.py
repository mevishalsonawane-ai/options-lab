"""R198 (PREREG.md): PR 19's entries (R72 B2x-equivalent, Liquidity UP-3, each with and without the FK gates) under the
app's exits on R186's engine, an entries x exits matrix (APP / X1 / X4 / HYB / X1BE), and R196's own entries priced on the
same engine.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r198_app_exits/r198study.py cands      # R195's candidates -> ~/.cache/iraalgo/r198/cands.json
    python3 research/hunt/r198_app_exits/r198gates.py build             # R196's gates at them (own process) -> gates.json
    env $X python3 research/hunt/r198_app_exits/r198study.py run        # -> results/r198.json (aggregates only)
    python3 research/hunt/r198_app_exits/r198report.py                  # -> results/summary.md

Signal source: the index (R72: the five indices' 5-minute breadth break; Liquidity: the index's own candles). Only the
option is traded. Trade lists stay in ~/.cache (never in git). R195 and R196 files are imported, never changed.
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
sys.path.insert(0, str(HUNT / "r186_fixed_profit"))
import r198gates as G8  # noqa: E402
import r198lib as L  # noqa: E402
import r198sim as SM  # noqa: E402

CACHE = G8.CACHE
R196_TRADES = Path(os.environ.get("R196_TRADES", "~/.cache/iraalgo/r196")).expanduser()
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
V5_LOCK = {"R72": "L500", "LIQ": "LBE"}
SLIP1 = (1.0005, 0.9995, 0.999, 1.0)       # engine.SLIP1 / SLIP2 (checked against the engine at run time)
SLIP2 = (1.001, 0.999, 0.998, 2.0)
PART2 = {"R72:B2x": ("R72", "r72_trades_B2x"), "R72:F1": ("R72", "r72_trades_F1"),
         "LIQ:A_UP3": ("LIQ", "liq_trades_A"), "LIQ:FK": ("LIQ", "liq_trades_FK")}


def _side(c) -> int:
    return 1 if c["side"] == "C" else -1


def _filtered(us: list, keep) -> list:
    """R195's _filtered (a candidate dropped before the walk frees its place)."""
    out = []
    for key, cands, res, how in us:
        idx = [j for j, c in enumerate(cands) if keep(key, c)]
        if idx:
            out.append((key, [cands[j] for j in idx], [res[j] for j in idx], how))
    return out


# ------------------------------------------------------------------------------------------------ engine
class Engine:
    def __init__(self):
        import r186study as Z
        Z._extend()
        Z.GAP_HI = HI
        self.Z = Z
        self.M = Z.R7.mods()
        self.M["C"].open_final()
        self.S6, self.R7 = Z.S6, Z.R7
        import r186engine as Z86
        import r106engine as X
        import r51cfg as K51
        self.Z86, self.X, self.K51 = Z86, X, K51
        self.E = self.M["E"]
        self.G = self.Z86.G
        assert tuple(self.E.SLIP1) == SLIP1 and tuple(self.E.SLIP2) == SLIP2 and tuple(self.E.SLIP) == SLIP1

    def days(self, und):
        return self.M["r51data"].load(und)

    def units(self, arm):
        us0 = self.S6.units(arm, LO, HI)
        if arm == "LIQ":
            us0 = us0 + self.extra_liq_units()
        usA, _ = self.R7.apply_rule(arm, us0, None)
        return us0, usA

    def extra_liq_units(self) -> list:
        """PREREG Amendment A: the NIFTY / SENSEX 15 / 5 books with the app's rules (r101arms.liq_units' recipe, no
        features: nothing here reads them)."""
        import r101arms as A
        M = A.mods()
        C, E, fam_liq, r51data = M["C"], M["E"], M["fam_liq"], M["r51data"]
        for u, v in G8.EXTRA_IDX_STOP.items():
            fam_liq.IDX_STOP.setdefault(u, v)
        out = []
        for und, books in G8.EXTRA_LIQ.items():
            days = r51data.load(und)
            for tf in books:
                sig = fam_liq.signals(und, tf, 1.0)
                for d in C.days_in(und, LO, HI):
                    if d not in sig or not sig[d]:
                        continue
                    D = days[d]
                    cands = [dict(s, fx=fam_liq.forced_row(D, s), book=tf, und=und) for s in sig[d]]
                    res = E.run_day(und, D, [c["side"] for c in cands], [c["strike"] for c in cands],
                                    [c["er"] for c in cands], fam_liq.EX, [c["fx"] for c in cands])
                    out.append(((und, d, tf), cands, res, "book"))
        return out

    def own(self, arm):
        ex = self.S6.exits(arm)
        return ex, dict(stop=ex.stop, steps=ex.steps_arr(), tmax=ex.tmax, need=ex.need, cstop=ex.close_stop,
                        lock=V5_LOCK[arm])

    def price(self, arm: str, und: str, D, cands: list, exit_name: str, slip=SLIP1) -> list:
        """Trade dicts (as r186engine.price) for one day's candidates under one exit set; None = no fill / no contract."""
        E, X, Z86, K51 = self.E, self.X, self.Z86, self.K51
        ex, own = self.own(arm)
        sp = SM.exit_spec(exit_name, own)
        st = E.stack(und, D)
        qty = float(K51.lot(und, D.d))
        sq = E.sq_row(D, ex)
        ch = Z86._charges_fn(und, qty, D.d)
        armlike = exit_name in ("APP", "HYB")
        out = []
        for c in cands:
            fx = c.get("fx", -1)
            fx = int(fx if fx is not None else -1) if sp["fx"] else -1
            ci = st.idx(c["side"], c["strike"])
            if ci < 0:
                out.append(None)
                continue
            C = st.S[ci]
            raw, real, ef, tks = X.entry_info(C, c["er"], sq, qty)
            if ef < 0:
                out.append(None)
                continue
            hseg = C[1][ef:sq]
            hmax = float(np.nanmax(hseg)) if np.isfinite(hseg).any() else 0.0
            be_ = real + ch(real, real) / qty if self.G.needs_be(ex) else 0.0
            lkt, lkk, lktr = (ex.lock_trig, ex.lock_keep, ex.lock_trail) if armlike else (-1.0, 0.0, 0.0)
            if sp["be_x"] > 0:
                s0 = X.stop_price(real, qty, 0.0, ch, tks, E.SLIP[2], E.SLIP[3])
                lkt, lkk = sp["be_x"] * raw * qty * (1 - 1e-12), (s0 - raw) * qty
            rt, rl = Z86.lock_levels(sp["lock"], real, qty, 1, ch, tks, hmax) if sp["lock"] else (SM.NONE, SM.NONE)
            tr_arm = SM.X1_ARM if sp["tr"] else -1.0
            a, b, rE, rX, r0, r1, r, pk = SM.simulate(
                C, int(c["er"]), int(sq), fx, float(sp["stop"]), float(lkt), float(lkk), float(lktr), sp["steps"],
                int(sp["tmax"]), float(sp["need"]), float(sp["cstop"]), K51.TICK, qty, float(be_), -1.0, rt, rl,
                *slip, tr_arm, SM.X1_GAP, bool(sp["tnext"]), bool(sp["stop_real"]))
            if r == 0:
                out.append(None)
                continue
            net = (rX - rE) * qty - ch(rE, rX)
            out.append(dict(und=und, day=D.d, side=c["side"], strike=float(c["strike"]), er=int(r0), xr=int(r1),
                            E=float(a), X=float(b), rE=float(rE), rX=float(rX), qty=qty, lots=1, why=SM.REASONS[int(r)],
                            net=float(net), gross=float(net + ch(rE, rX)), peak=float(pk), stop_px=-1.0,
                            stop_kind="own", best=self.Z86.best_net(pk, rE, qty, ch), tgt_px=-1.0))
        return out

    def priced(self, arm, us, exit_name, slip=SLIP1):
        return [self.price(arm, key[0], self.days(key[0])[key[1]], cands, exit_name, slip) for key, cands, _, _ in us]

    def parity(self, arm, us) -> dict:
        """APP on this simulator vs r186engine.price (R195's pricing), every candidate."""
        ref = self.Z.priced(arm, us, 1, lock=V5_LOCK[arm])
        mine = self.priced(arm, us, "APP")
        n = diff = miss = 0
        for a, b in zip(ref, mine):
            for x, y in zip(a, b):
                if (x is None) != (y is None):
                    miss += 1
                    continue
                if x is None:
                    continue
                n += 1
                diff = max(diff, abs(x["net"] - y["net"]), abs(x["xr"] - y["xr"]))
        return dict(compared=n, mismatched_fill=miss, max_abs_diff=round(float(diff), 9))


def _key2(t: dict) -> tuple:
    return (t["und"], str(t["day"]), t.get("book"), int(t["er_sig"]), t["side"])


def walked(eng: Engine, arm: str, us: list, exit_name: str, picker=None) -> list:
    """The app's walk on the 1x prices, the picker after it (R72), and each trade's 2x net (same trade, SLIP2)."""
    pr = eng.priced(arm, us, exit_name)
    tr = eng.S6.walk(arm, us, pr)
    if picker is not None:
        P, sc, thr = picker
        tr = [t for t in tr if P.kept(t, sc, thr)]
    pr2 = eng.priced(arm, us, exit_name, SLIP2)
    look = {}
    for (key, cands, _, _), row in zip(us, pr2):
        for c, r2 in zip(cands, row):
            look[(key[0], str(key[1]), c.get("book"), int(c["er"]), c["side"])] = r2
    for t in tr:
        t["day"] = t["day"] if isinstance(t["day"], date) else date.fromisoformat(str(t["day"]))
        r2 = look.get(_key2(t))
        t["net2"] = float(r2["net"]) if r2 is not None else float(t["net"])
    return tr


# ------------------------------------------------------------------------------------------------ commands
def cmd_cands():
    eng = Engine()
    out = []
    for arm in ("R72", "LIQ"):
        _, usA = eng.units(arm)
        for key, cands, _, _ in usA:
            for c in cands:
                out.append(dict(arm=arm, und=key[0], day=key[1].toordinal(), er=int(c["er"]), side=c["side"],
                                book=c.get("book")))
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "cands.json").write_text(json.dumps(out, default=int))
    print("candidates", len(out))


def cell(trades: list) -> dict:
    out = L.by_period(trades)
    out["all"]["exit_reasons"] = L.reason_mix(trades)
    out["all"]["by_index"] = {u: L.stats([t["net"] for t in trades if t["und"] == u],
                                         [t["day"] for t in trades if t["und"] == u])
                              for u in sorted({t["und"] for t in trades})}
    return out


def part1(eng: Engine, gates: dict) -> tuple:
    import r195study as RS
    cells, trades = {}, {}
    # ---------------- R72
    us0, usA = eng.units("R72")
    P = eng.S6.picker()
    sc, thr = P.scores("R72", us0)
    get = RS.r72_bar_lookup()
    info = {}
    for key, cands, _, _ in usA:
        for c in cands:
            bar, brk = get(key[0], key[1], int(c["er"]), _side(c))
            wick = None if bar is None else RS.RR.opposing_wick(*bar, _side(c))
            g = gates.get(G8.ckey("R72", key[0], key[1].toordinal(), int(c["er"]), c["side"]), {})
            info[(key[0], key[1], int(c["er"]), c["side"])] = (wick, brk, g.get("str"), g.get("fk"))
    eng.parity_r72 = eng.parity("R72", usA)
    print("parity R72", eng.parity_r72, flush=True)
    for name, (pr19, fk, pick) in G8.R72_SETS.items():
        def keep(key, c, pr19=pr19, fk=fk):
            w, b, s, f = info[(key[0], key[1], int(c["er"]), c["side"])]
            return G8.r72_keep(key[0], w, b, s, f, pr19, fk)
        us = _filtered(usA, keep)
        for x in SM.EXIT_IDS:
            tr = walked(eng, "R72", us, x, (P, sc, thr) if pick else None)
            cells[(f"R72:{name}", x)] = cell(tr)
            trades[(f"R72:{name}", x)] = tr
            a = cells[(f"R72:{name}", x)]["all"]
            print("R72", name, x, a["trades"], a["win"], a["net"], a["net_2x"], flush=True)
    # ---------------- Liquidity
    _, uLA = eng.units("LIQ")
    days = {u: eng.days(u) for u in {k[0] for k, *_ in uLA}}
    eng.parity_liq = eng.parity("LIQ", uLA)
    print("parity LIQ", eng.parity_liq, flush=True)
    winfo = {}
    for key, cands, _, _ in uLA:
        for c in cands:
            bar = RS.liq_bar(days[key[0]][key[1]], int(c["er"]), int(c["book"]))
            wok = None if bar is None else bool(RS.RR.passes_absorption(*bar, _side(c)))
            g = gates.get(G8.ckey("LIQ", key[0], key[1].toordinal(), int(c["er"]), c["side"]), {})
            winfo[(key[0], key[1], int(c["er"]), c["side"], int(c["book"]))] = (wok, g.get("str"), g.get("fk"))
    for name, (up3, fk) in G8.LIQ_SETS.items():
        def keepL(key, c, up3=up3, fk=fk, name=name):
            w, s, f = winfo[(key[0], key[1], int(c["er"]), c["side"], int(c["book"]))]
            return G8.liq_keep(key[0], w, s, f, up3, fk, name)
        us = _filtered(uLA, keepL)
        for x in SM.EXIT_IDS:
            tr = walked(eng, "LIQ", us, x)
            cells[(f"LIQ:{name}", x)] = cell(tr)
            trades[(f"LIQ:{name}", x)] = tr
            a = cells[(f"LIQ:{name}", x)]["all"]
            print("LIQ", name, x, a["trades"], a["win"], a["net"], a["net_2x"], flush=True)
    gate_cov = dict(
        r72=dict(cands=len(info), str_known=sum(v[2] is not None for v in info.values()),
                 fk_known=sum(v[3] is not None for v in info.values())),
        liq=dict(cands=len(winfo), str_known=sum(v[1] is not None for v in winfo.values()),
                 fk_known=sum(v[2] is not None for v in winfo.values())))
    return cells, trades, gate_cov, uLA


def part2(eng: Engine, uLA: list) -> dict:
    """R196's trade lists as fixed entries on this engine (no re-walk), from 20 Nov 2024, R196's ATM strike."""
    import pandas as pd
    fxl = {}
    for key, cands, _, _ in uLA:
        for c in cands:
            fxl[(key[0], key[1], int(c["er"]), c["side"], int(c["book"]))] = c.get("fx", -1)
    out = {}
    for name, (arm, fn) in PART2.items():
        df = pd.read_parquet(R196_TRADES / f"{fn}.parquet")
        df = df[(df.day >= LO) & (df.day <= HI)]
        rows = []
        for r in df.to_dict("records"):
            und = r["index"] if arm == "R72" else r["und"]
            hhmm = r["time"] if arm == "R72" else r["entry_time"]
            h, m = (int(x) for x in str(hhmm).split(":"))
            er = h * 60 + m - 555
            side = r["side"] if arm == "R72" else ("C" if int(r["side"]) > 0 else "P")
            c = dict(er=er, side=side, strike=float(r["strike"]), fx=-1)
            matched = None
            if arm == "LIQ":
                matched = fxl.get((und, r["day"], er, side, int(r["minutes"])))
                c["fx"] = -1 if matched is None else matched
            rows.append((und, r["day"], c, float(r["net"]), float(r["net_2x"]), matched is not None))
        res = {"rows_from_20nov2024": len(rows)}
        if arm == "LIQ":
            res["matched_app_candidate"] = sum(x[5] for x in rows)
        priced = {}
        for x in SM.EXIT_IDS:
            p1, p2 = [], []
            for und, d, c, *_ in rows:
                D = eng.days(und).get(d)
                if D is None:
                    p1.append(None)
                    p2.append(None)
                    continue
                p1.append(eng.price(arm, und, D, [c], x)[0])
                p2.append(eng.price(arm, und, D, [c], x, SLIP2)[0])
            priced[x] = (p1, p2)
        ok = [i for i in range(len(rows)) if all(priced[x][0][i] is not None for x in SM.EXIT_IDS)]
        res["priced_all_exits"] = len(ok)
        ref = [dict(day=rows[i][1], net=rows[i][3], net2=rows[i][4], und=rows[i][0], why="r29") for i in ok]
        res["R29_X1_same_trades"] = L.by_period(ref)
        for x in SM.EXIT_IDS:
            tr = [dict(priced[x][0][i], net2=priced[x][1][i]["net"]) for i in ok]
            for t in tr:
                t["day"] = t["day"] if isinstance(t["day"], date) else date.fromisoformat(str(t["day"]))
            res[x] = L.by_period(tr)
            res[x]["all"]["exit_reasons"] = L.reason_mix(tr)
        a = np.array([rows[i][3] for i in ok])
        b = np.array([priced["X1"][0][i]["net"] for i in ok])
        res["engine_parity_X1"] = dict(n=len(ok), r29_net=round(float(a.sum())), r186_net=round(float(b.sum())),
                                       corr=round(float(np.corrcoef(a, b)[0, 1]), 4) if len(ok) > 2 else None,
                                       win_agree=round(float(np.mean((a > 0) == (b > 0))), 4) if len(ok) else None,
                                       median_abs_diff=round(float(np.median(np.abs(a - b))), 2) if len(ok) else None)
        out[name] = res
        print("part2", name, {k: res[k]["all"]["net"] for k in SM.EXIT_IDS}, res["engine_parity_X1"], flush=True)
    return out


def analyse(cells: dict) -> dict:
    """PREREG attribution and the shadow pick."""
    pairs = {"R72": ("R72:APP", "R72:PR19FK"), "LIQ": ("LIQ:APP", "LIQ:FK")}
    split_w, split_n = {}, {}
    for arm, (ea, ef) in pairs.items():
        for p in ("P1", "P2", "P3", "all"):
            f = {k: cells[k][p] for k in ((ea, "APP"), (ea, "X1"), (ef, "APP"), (ef, "X1"))}
            if any(v["trades"] == 0 for v in f.values()):
                continue
            w = L.shapley2(f[(ea, "APP")]["win"], f[(ea, "X1")]["win"], f[(ef, "APP")]["win"], f[(ef, "X1")]["win"])
            n = L.shapley2(f[(ea, "APP")]["net"], f[(ea, "X1")]["net"], f[(ef, "APP")]["net"], f[(ef, "X1")]["net"])
            split_w[f"{arm}|{p}"] = {k: round(v, 4) for k, v in w.items()}
            split_n[f"{arm}|{p}"] = {k: round(v) for k, v in n.items()}
    drv = L.driver({k: v for k, v in split_w.items() if k.split("|")[1] in ("P1", "P2")})
    pick = L.shadow_pick(cells, {"app": ["R72:APP", "LIQ:APP"], "fk": ["R72:PR19FK", "LIQ:FK"]})
    return dict(win_split=split_w, net_split=split_n, driver=drv, shadow=pick)


def cmd_run():
    gates = json.loads((CACHE / "gates.json").read_text())
    eng = Engine()
    cells, trades, cov, uLA = part1(eng, gates)
    p2 = part2(eng, uLA)
    pvals = {}
    for (e, x), v in cells.items():
        pvals[f"part1|{e}|{x}"] = L.p_one_sided(v["all"]["day_t"], v["all"]["days"])
    for name, v in p2.items():
        for x in SM.EXIT_IDS:
            pvals[f"part2|{name}|{x}"] = L.p_one_sided(v[x]["all"]["day_t"], v[x]["all"]["days"])
    q = L.bh(pvals)
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), window=f"{LO} .. {HI}",
                         periods={k: [str(a), str(b)] for k, (a, b) in L.PERIODS.items()},
                         parity_app_vs_r186=dict(R72=eng.parity_r72, LIQ=eng.parity_liq), gate_coverage=cov,
                         cells=len(pvals)),
           "part1": {f"{e}|{x}": v for (e, x), v in cells.items()},
           "part2": p2,
           "analysis": analyse(cells),
           "bh": {k: dict(p=None if pvals[k] is None else round(pvals[k], 6), q=q[k]) for k in pvals}}
    (CACHE / "r198_trades.json").write_text(json.dumps(
        {f"{e}|{x}": [dict(und=t["und"], day=str(t["day"]), side=t["side"], er=int(t["er_sig"]), net=round(t["net"], 2),
                           net2=round(t["net2"], 2), why=t["why"]) for t in tr] for (e, x), tr in trades.items()}, default=str))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r198.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out["analysis"], indent=1, default=str))
    return out


if __name__ == "__main__":
    {"cands": cmd_cands, "run": cmd_run}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
