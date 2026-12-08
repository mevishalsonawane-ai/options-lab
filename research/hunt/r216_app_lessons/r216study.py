"""R216 study (PREREG.md): the phone's lessons as rules (G1 - G5 gates, X1 no-progress exit, and neighbours) on Boss's
three final strategies, priced exactly as R214's S0 (1-ITM); the eight tests; the L7 descriptive check; the two phones;
the unseen years (read once).

    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build main     # the index minutes (R215's cache), if missing
    python3 research/hunt/r216_app_lessons/r216study.py run             # main window -> results/results.json, calendar.json
    python3 research/hunt/r216_app_lessons/r216study.py flag            # results/UNSEEN_READ (UTC), after `run`
    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build unseen   # R211 U's index minutes, if missing
    python3 research/hunt/r216_app_lessons/r216study.py unseen          # -> results/unseen.json (read once), the final goal

Needs R214's caches (~/.cache/iraalgo/r214: chain_*, sel_*, px_*, liq_frame) and the R209 / R211 / R213 caches they read.
Signal source: the index (each arm's own break / sweep, unchanged). Gates: R51 / R72 skipped signals take 0 lots, no
re-walk; Liquidity skipped candidates leave the eligible set and the books are re-walked. X1 changes only the exit (R51 /
R72 not re-walked; Liquidity re-walked on X1's own 1x exit rows). Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
R214, R215 = HUNT / "r214_delta_strike", HUNT / "r215_bb_squeeze"
for p in (HERE, R215, R214, ROOT, HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r214study as S14  # noqa: E402
import r214data as D14  # noqa: E402
import r215squeeze as SQ  # noqa: E402
import r215study as SR  # noqa: E402
import r216rules as R  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
FLAG = RES / "UNSEEN_READ"
BLOCKS, SPANS = S14.BLOCKS, S14.SPANS
MAIN3 = ("R51V3", "R72C", "LIQK75")
UNI = {"R51V3": "R51", "R72C": "R72", "LIQK75": "LIQ"}
KS = {"R51V3": (1,), "R72C": (1, 2), "LIQK75": (1,)}
N_TWINS, SEED = 200, 216
Q_MAX = 0.10
VARS = R.variants()
VNAMES = [v.name for v in VARS]
BSE = ("SENSEX", "BANKEX")
PRIOR_TOD = (("R209 G (R51)", HUNT / "r209_r51_enhance/G/registry.csv"),
             ("R211 G (R72)", HUNT / "r211_r72_enhance/G/registry.csv"),
             ("R213 G (Liquidity)", HUNT / "r213_liq_enhance/G/registry.csv"))


def _net():
    import r206cfg  # noqa: F401  (puts research/ on the path for obuy.costs)
    import r206sim as S6
    return S6.net


# ================================================================================================ inputs per row
def contracts(u: str, U) -> np.ndarray:
    """(n, 5, 375) float64: each row's own 1-ITM contract (position S0), as the engines priced it."""
    d = D14.load(u)
    assert (d["er"] == U.er).all() and (d["dn"] == U.dn).all()
    return d["P"][U.rows, U.s0].astype(np.float64)


class MoveBank:
    def __init__(self, window: str):
        self.window, self.m, self.b = window, {}, {}

    def __call__(self, und, tf):
        k = (und, tf)
        if k not in self.b:
            if und not in self.m:
                self.m[und] = SQ.load_minutes(self.window, und)
            self.b[k] = R.MoveBars(*self.m[und], tf)
        return self.b[k]


def gate_keep(rule: R.Rule, U, info, P0, bank) -> tuple[np.ndarray, np.ndarray]:
    """(keep, status) of one gate for every row of U."""
    if rule.kind in ("G1", "G2", "G3"):
        k = R.time_keep(rule, info["er_sig"])
        return k, np.where(k, "in", "out").astype(object)
    if rule.kind == "G4":
        prem = np.array([R.lot_premium(P0[i, 3], int(info["er_sig"][i]), float(U.qty[i])) for i in range(U.n)])
        return R.premium_keep(rule, prem)
    if rule.kind == "G5":
        keep, st = np.ones(U.n, bool), np.empty(U.n, dtype=object)
        for i in range(U.n):
            keep[i], st[i] = R.move_decide(bank(str(U.und[i]), int(info["tf"][i])), rule, int(info["day_ord"][i]),
                                           int(info["er_sig"][i]))
        return keep, st
    raise KeyError(rule.kind)


# ================================================================================================ X1 prices
def add_exit(U, key: str, rule: R.Rule, P0, ks, force_rows=None, new_key=None) -> tuple[str, dict]:
    """Adds U.px[new_key|cost|k|field] = the strategy's own prices with X1 on top (only position S0 changes). With
    force_rows (the twins) the cut is forced on those rows only. Returns (new key, {cost|k: rows cut})."""
    net_of = _net()
    nk = new_key or f"{key}+{rule.name}"
    bse = np.isin(U.und, BSE)
    cut = {}
    for c in ("s2", "1x"):
        for k in ks:
            base = {f: U.px[f"{key}|{c}|{k}|{f}"] for f in ("net", "real_e", "xr", "ef")}
            ef, xr = base["ef"][U.rows, U.s0], base["xr"][U.rows, U.s0]
            filled = np.isfinite(base["net"][U.rows, U.s0])
            rows = np.flatnonzero(filled) if force_rows is None else np.flatnonzero(filled & force_rows)
            acts, nx, px = R.np_rows(P0, ef, xr, rule, U.qty * k, c, rows=rows, force=force_rows is not None)
            new = {f: v.copy() for f, v in base.items()}
            i = np.flatnonzero(acts)
            new["xr"][i, U.s0[i]] = nx[i]
            re_ = base["real_e"][i, U.s0[i]]
            new["net"][i, U.s0[i]] = net_of(re_, px[i], U.qty[i] * k, U.dn[i], bse[i])
            for f, v in new.items():
                U.px[f"{nk}|{c}|{k}|{f}"] = v
            cut[f"{c}|{k}"] = acts
    return nk, cut


def with_key(S, key):
    S2 = copy.copy(S)
    S2.key = key
    return S2


def open_at(U, key, rule, P0) -> np.ndarray:
    """Rows the strategy still holds at ef + N - 1 with every minute traded and a close there (s2, 1 lot): the twins' pool."""
    ef, xr = U.get(key, "s2", 1, "ef", U.s0), U.get(key, "s2", 1, "xr", U.s0)
    return R.np_rows(P0, ef, xr, rule, U.qty, "s2", force=True)[0]


# ================================================================================================ measuring
def goal_parts(x, m0) -> None:
    x["goal_2x"] = {b: bool(x[b]["net"] > m0[b]["net"] and (x[b]["win"] or 0) >= (m0[b]["win"] or 0)) for b in BLOCKS}
    x["goal_1x"] = {b: bool(x[b]["net_1x"] > m0[b]["net_1x"]) for b in BLOCKS}


def exit_twins(S, U, rule, P0, R_real, R0, seed=SEED) -> dict:
    """200 twins cutting the same count of trades per block at ef + N - 1, at random among the strategy's trades still
    open then; Liquidity re-walked."""
    rng = np.random.default_rng(seed)
    t13 = np.isin(U.span, BLOCKS)
    xr0 = U.get(S.key, "s2", 1, "xr", U.s0)
    xrx = U.get(f"{S.key}+{rule.name}", "s2", 1, "xr", U.s0)
    cut_real = (R_real["lots"] > 0) & (xrx != xr0)
    pool = open_at(U, S.key, rule, P0) & (R0["lots"] > 0)
    drop = {b: int((cut_real & (U.span == b)).sum()) for b in BLOCKS}
    nets, wins = [], []
    for _ in range(N_TWINS):
        f = np.zeros(U.n, bool)
        for b in BLOCKS:
            c = np.flatnonzero(pool & (U.span == b))
            if drop[b] > 0 and len(c):
                f[rng.choice(c, size=min(drop[b], len(c)), replace=False)] = True
        tk, _ = add_exit(U, S.key, rule, P0, KS[S.sid], force_rows=f, new_key=f"{S.key}+TWIN")
        Rt = SR.realise(with_key(S, tk), R0["pos"], np.ones(U.n, bool))
        t = t13 & (Rt["lots"] > 0)
        nets.append(float(Rt["net_s2"][t].sum()))
        wins.append(float((Rt["net_s2"][t] > 0).mean()) if t.any() else 0.0)
    for k in [k for k in U.px if k.startswith(f"{S.key}+TWIN|")]:
        del U.px[k]
    t = t13 & (R_real["lots"] > 0)
    rn, rw = float(R_real["net_s2"][t].sum()), float((R_real["net_s2"][t] > 0).mean())
    return dict(n=N_TWINS, cut=drop, pool={b: int((pool & (U.span == b)).sum()) for b in BLOCKS}, real_net=round(rn),
                real_win=round(rw, 4), twin_net_p50=round(float(np.median(nets))),
                twin_net_p5=round(float(np.percentile(nets, 5))), twin_net_p95=round(float(np.percentile(nets, 95))),
                twin_win_p50=round(float(np.median(wins)), 4), p_net=round(RB.twin_p(rn, nets), 4),
                p_win=round(RB.twin_p(rw, wins), 4))


def prior_tod() -> list:
    """The 33 earlier fixed time-of-day rows (R209 G / R211 G / R213 G), counted in BH (PREREG condition 3)."""
    out = []
    for name, f in PRIOR_TOD:
        r = pd.read_csv(f)
        r = r[r.id.str.startswith("F:tod_")]
        assert len(r) == 11, (name, len(r))
        out += [(name, str(i), float(p)) for i, p in zip(r.id, r.p)]
    return out


def scramble(S, U, info, P0, n=200, seed=6, ndays=25) -> dict:
    """robust.scramble_guard: G4 on the option minutes from er_sig on; G5 on the index minutes from er_sig on (25-day
    slice, also checked equal to the full history); X1 on the option minutes after ef + N - 1."""
    rng = np.random.default_rng(seed)
    rows = rng.choice(U.n, size=min(n, U.n), replace=False)
    out = {"G1-G3": "by construction: the decision reads er_sig only"}
    g4 = R.PRIMARY["G4"]
    bad = 0
    for i in rows:
        es, q = int(info["er_sig"][i]), float(U.qty[i])
        if not RB.scramble_guard(lambda b, t, es=es, q=q: R.lot_premium(b, es, q) >= g4.floor, P0[i, 3].copy(), es - 1):
            bad += 1
    out["G4"] = dict(rows=int(len(rows)), changed=bad)
    g5, bank = R.PRIMARY["G5"], MoveBank("main")
    bad = same = 0
    for i in rows:
        und, tf, dord, es = str(U.und[i]), int(info["tf"][i]), int(info["day_ord"][i]), int(info["er_sig"][i])
        dn, cl = bank.m.get(und) or SQ.load_minutes("main", und)
        bank.m[und] = (dn, cl)
        j = int(np.searchsorted(dn, dord))
        sl = slice(max(0, j - ndays + 1), j + 2)
        dsub, csub = dn[sl], cl[sl]
        t = (j - sl.start) * SQ.NMIN + es - 1

        def fn(block, tt, dsub=dsub, tf=tf, dord=dord, es=es):
            return R.move_decide_from_minutes(block, tt, dsub, g5, tf, dord, es)
        if not RB.scramble_guard(fn, csub.reshape(-1), t):
            bad += 1
        full = R.move_decide(bank(und, tf), g5, dord, es)
        same += int(fn(csub.reshape(-1), t) == (int(full[0]), full[1]))
    out["G5"] = dict(rows=int(len(rows)), changed=bad, slice_equals_full=same)
    x1 = R.PRIMARY["X1"]
    ef, xr = U.get(S.key, "s2", 1, "ef", U.s0), U.get(S.key, "s2", 1, "xr", U.s0)
    bad = tried = 0
    for i in rows:
        if ef[i] < 0 or ef[i] + x1.N >= SQ.NMIN:
            continue
        tried += 1
        npend = int(ef[i]) + x1.N - 1
        flat = np.ascontiguousarray(P0[i].T).reshape(-1)

        def fx(block, t, i=i):
            return R.np_exit(block.reshape(SQ.NMIN, 5).T, int(ef[i]), int(xr[i]), x1.N, x1.g, float(U.qty[i]), "s2")
        if not RB.scramble_guard(fx, flat, npend * 5 + 4):
            bad += 1
    out["X1"] = dict(rows=tried, changed=bad)
    return out


def l7_check(strats, unis, extra, P0_liq) -> dict:
    """PREREG's descriptive check for L7 on T1 - T3: 'gave back' (best open gain >= Rs 1,000 a lot and 2x net under half of
    it) and 'exited early' (the option traded >= the close at the exit row x 1.30 within 30 minutes after it), for
    Liquidity as the app ran it (R214 LIQT) and K75."""
    out = {}
    U = unis["LIQ"]
    for sid in ("LIQT", "LIQK75"):
        S = strats.get(sid) or S14.Strat(sid, U, extra)
        R0 = SR.realise(S, U.s0.copy(), np.ones(U.n, bool))
        t = np.flatnonzero((R0["lots"] > 0) & np.isin(U.span, BLOCKS))
        ef, xr = R0["ef"], R0["xr"]
        re_ = U.get(S.key, "s2", 1, "real_e", U.s0)
        gave = early = known = 0
        for i in t:
            C = P0_liq[i]
            if ef[i] < 0 or xr[i] < ef[i]:
                continue
            known += 1
            best = np.nanmax(C[1, ef[i]:xr[i] + 1]) if np.isfinite(C[1, ef[i]:xr[i] + 1]).any() else np.nan
            gain = (best - re_[i]) * U.qty[i]
            if np.isfinite(gain) and gain >= 1000 and R0["net_s2"][i] < 0.5 * gain:
                gave += 1
            after = C[1, xr[i] + 1:xr[i] + 31]
            cx = C[3, xr[i]] if np.isfinite(C[3, xr[i]]) else np.nan
            if np.isfinite(cx) and np.isfinite(after).any() and np.nanmax(after) >= cx * 1.30:
                early += 1
        out[sid] = dict(trades=int(len(t)), known=known, gave_back=gave, gave_back_share=round(gave / max(known, 1), 4),
                        exited_early=early, exited_early_share=round(early / max(known, 1), 4))
    return out


# ================================================================================================ the two phones
def two_phones(strats, best, reals, keys) -> dict:
    """R214 / R215's two phones; each strategy's rows read its own price key (X1 has its own)."""
    sys.path.insert(0, str(HUNT / "r212_two_phones"))
    import r212account as A
    span, sess = A.MAIN, A.sessions(A.MAIN)
    r214 = json.loads((R214 / "results/results.json").read_text())["phones"]
    runs = {"none": {s: "none" for s in MAIN3}}
    for sid in MAIN3:
        runs[f"best_{sid}"] = {**runs["none"], sid: best[sid]}
    runs["best_all"] = dict(best)
    out = {}
    for rid, ch in runs.items():
        rows = []
        for sid in MAIN3:
            rows += S14.phone_rows(with_key(strats[sid], keys[sid][ch[sid]]), reals[sid][ch[sid]], span)
        for ph, start in A.PHONES.items():
            res = A.simulate(rows, start)
            s = A.summary(res, start, sess)
            keep = {k: s[k] for k in ("start", "final", "profit", "return_pct", "max_dd", "max_dd_pct", "lowest", "worst_day",
                                      "worst_month", "trades", "skipped_no_cash", "fewer_lots_than_wanted", "win_trades_pct",
                                      "profit_by_arm", "losing_months", "months")}
            keep["mc"] = dict(p_half=s["mc"]["p_half"], p_losing_year=s["mc"]["p_losing_year"], dd_p95=s["mc"]["dd_p95"])
            keep["balance"], keep["monthly"], keep["rules"] = s["balance"], s["monthly"], ch
            keep["daily"] = A.daily_by_arm(res)
            out[f"{ph}_{rid}"] = keep
    for ph in A.PHONES:
        assert abs(out[f"{ph}_none"]["final"] - r214[f"{ph}_S0"]["final"]) <= 1, (ph, out[f"{ph}_none"]["final"])
        out[f"{ph}_parity_r214_S0"] = dict(r216_none=out[f"{ph}_none"]["final"], r214_S0=r214[f"{ph}_S0"]["final"])
    return out


# ================================================================================================ run
def setup():
    unis = {u: S14.Uni(u) for u in ("R51", "R72", "LIQ")}
    extra = dict(liq=S14.liq_frame(), r72=S14.r72_frame())
    strats = {sid: S14.Strat(sid, unis[UNI[sid]], extra) for sid in MAIN3}
    return unis, extra, strats


def parity_only() -> dict:
    """The run with no rule, per span (the test compares it with R214's S0 to the rupee)."""
    _, _, strats = setup()
    out = {}
    for sid, S in strats.items():
        R0 = SR.realise(S, S.U.s0.copy(), np.ones(S.U.n, bool))
        out[sid] = SR.measure(S, R0, None, None, None)
    return out


def run():
    unis, extra, strats = setup()
    bank = MoveBank("main")
    res, reals, cal, keys, infos, P0s, keepd = {}, {}, {}, {}, {}, {}, {}
    for sid, S in strats.items():
        U = S.U
        info = infos[sid] = SR.signal_info(U.u, U)
        P0 = P0s[sid] = contracts(U.u, U)
        pos0 = U.s0.copy()
        R0 = SR.realise(S, pos0, np.ones(U.n, bool))
        m0 = SR.measure(S, R0, None, None, None)
        r214 = json.loads((R214 / "results/results.json").read_text())["results"][sid]["S0"]
        for k in ("pre", "T1", "T2", "T3", "T1T3", "whole"):
            assert (m0[k]["trades"], m0[k]["net"], m0[k]["net_1x"]) == (r214[k]["trades"], r214[k]["net"], r214[k]["net_1x"]), \
                (sid, k, m0[k], r214[k])
        assert (m0["T1T3"]["trades"], m0["T1T3"]["net"]) == SR.R214_S0[sid]
        reals[sid], keys[sid] = {"none": R0}, {"none": S.key}
        res[sid] = {"none": m0 | dict(mc=SR.mc(S, R0))}
        cal[sid] = {"none": S14.cal_days(S, R0)}
        keepd[sid] = {}
        base = ((R0["lots"] > 0) if sid != "LIQK75" else extra["liq"]["elig"].astype(bool)) & (U.span != "")
        for v in VARS:
            if v.is_exit:
                nk, cut = add_exit(U, S.key, v, P0, KS[sid])
                Sx = with_key(S, nk)
                R_ = SR.realise(Sx, pos0, np.ones(U.n, bool))
                xr0, xrx = U.get(S.key, "s2", 1, "xr", pos0), U.get(nk, "s2", 1, "xr", pos0)
                cutm = (R_["lots"] > 0) & (xrx != xr0)
                st_counts = {b: int((cutm & (U.span == b)).sum()) for b in [s[0] for s in SPANS]}
                keys[sid][v.name] = nk
                x = SR.measure(Sx, R_, m0, None, None)
                x["cut_by_block"] = st_counts
            else:
                keep, st = gate_keep(v, U, info, P0, bank)
                keepd[sid][v.name] = keep
                R_ = SR.realise(S, pos0, keep)
                keys[sid][v.name] = S.key
                x = SR.measure(S, R_, m0, keep, st)
                x["status"] = {k: int(n) for k, n in sorted(Counter(st[base]).items())}
                x["status_by_block"] = {b: {k: int(n) for k, n in sorted(Counter(st[base & (U.span == b)]).items())}
                                        for b in [s[0] for s in SPANS]}
            reals[sid][v.name] = R_
            x["p_vs_none"], x["diff_days"] = SR.paired_p(S, R_, R0)
            x["mc"] = SR.mc(S, R_)
            goal_parts(x, m0)
            res[sid][v.name] = x
            cal[sid][v.name] = S14.cal_days(S, R_)
        print(sid, "none", (m0["T1T3"]["trades"], m0["T1T3"]["win"], m0["T1T3"]["net"]),
              {p: (res[sid][p]["T1T3"]["trades"], res[sid][p]["T1T3"]["win"], res[sid][p]["T1T3"]["net"],
                   res[sid][p]["p_vs_none"]) for p in R.PRIMARIES}, flush=True)
    # BH over the 60 R216 variants and the 33 earlier time-of-day rows, one pass
    rows = [(sid, v) for sid in MAIN3 for v in VNAMES]
    prior = prior_tod()
    q = RB.bh([res[s][v]["p_vs_none"] for s, v in rows] + [p for *_, p in prior])
    for (s, v), qq in zip(rows, q[:len(rows)]):
        res[s][v]["q_bh"] = round(float(qq), 4)
    prior_q = [dict(study=a, id=b, p=p, q=round(float(qq), 4)) for (a, b, p), qq in zip(prior, q[len(rows):])]
    for sid in MAIN3:
        S, U = strats[sid], strats[sid].U
        for kind in R.PRIMARIES:
            x = res[sid][kind]
            nb = {n: bool(res[sid][n]["T1T3"]["net"] > res[sid]["none"]["T1T3"]["net"]) for n in R.neighbours_of(kind)}
            x["neighbours_beat_none"] = nb
            if kind == "X1":
                x["twins"] = exit_twins(S, U, R.PRIMARY["X1"], P0s[sid], reals[sid]["X1"], reals[sid]["none"])
            else:
                x["twins"] = SR.twins(S, reals[sid][kind], reals[sid]["none"], keepd[sid][kind], seed=SEED)
            x["goal_in_sample"] = bool(all(x["goal_2x"].values()) and x["q_bh"] <= Q_MAX and all(nb.values())
                                       and all(x["goal_1x"].values()))
            print("twins", sid, kind, x["twins"], flush=True)
    best, best_note = {}, {}
    for sid in MAIN3:
        ok = [k for k in R.PRIMARIES if res[sid][k]["goal_in_sample"]]
        best[sid] = max(ok or list(R.PRIMARIES), key=lambda k: res[sid][k]["T1T3"]["net"])
        best_note[sid] = ("meets the in-sample goal (the unseen half of condition 5 is read later)" if ok
                          else "did not meet the goal (the primary with the highest T1 - T3 net at 2x)")
    phones = two_phones(strats, best, reals, keys)
    look = {sid: scramble(strats[sid], strats[sid].U, infos[sid], P0s[sid]) for sid in MAIN3}
    l7 = l7_check(strats, unis, extra, P0s["LIQK75"])
    doc = dict(study="R216: the phone's lessons as rules on R51 V3, R72 combo, Liquidity K75 (research only)",
               written="2 Dec 2026", prereg="research/hunt/r216_app_lessons/PREREG.md",
               spans={n: f"{a} - {b}" for n, a, b in SPANS}, variants=VNAMES,
               specs={v.name: dict(kind=v.kind, lo=v.lo, hi=v.hi, floor=v.floor, X=v.X, N=v.N, g=v.g) for v in VARS},
               results=res, best=best, best_note=best_note, phones=phones, lookahead=look, l7_check=l7,
               bh_rows=len(rows) + len(prior), prior_tod=prior_q, q_max=Q_MAX,
               parity=dict(r214_S0={sid: SR.R214_S0[sid] for sid in MAIN3}, every_span_equal=True,
                           phones={k: v for k, v in phones.items() if k.endswith("parity_r214_S0")}))
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))
    (RES / "calendar.json").write_text(json.dumps(dict(cal=cal), default=str))
    return doc


# ================================================================================================ unseen (read once)
UNSEEN = {"R51V3": ("R51u", "V3"), "R72C": ("R72u", "L1590"), "LIQK75": ("LIQu", "K75")}


def unseen():
    doc = json.loads((RES / "results.json").read_text())
    r214u = json.loads((R214 / "results/unseen.json").read_text())
    bank = MoveBank("unseen")
    out = dict(read_at=FLAG.read_text().strip(), frozen_best=doc["best"],
               note=("exit-only versions as R214: R51 V3 with its breadth15 >= 4 keep (R210's rows); R72 the combo's exit at 1 "
                     "lot (no gate or sizing); Liquidity K75's exit at 1 lot, NOT re-walked (a skip drops the trade; X1 only "
                     "changes the exit)"), rows={})
    for sid, (u, key) in UNSEEN.items():
        U = S14.Uni(u)
        info = SR.signal_info(u, U)
        P0 = contracts(u, U)
        x2_0, x1_0 = U.get(key, "s2", 1, "net", U.s0), U.get(key, "1x", 1, "net", U.s0)
        t0 = np.isfinite(x2_0)
        o = {}
        for name in ["none"] + VNAMES:
            v = None if name == "none" else next(r for r in VARS if r.name == name)
            x2, x1, keep = x2_0, x1_0, np.ones(U.n, bool)
            if v is not None and v.is_exit:
                nk, _ = add_exit(U, key, v, P0, (1,))
                x2, x1 = U.get(nk, "s2", 1, "net", U.s0), U.get(nk, "1x", 1, "net", U.s0)
            elif v is not None:
                keep, _ = gate_keep(v, U, info, P0, bank)
            t = t0 & keep
            r = {}
            for y, a, b in S14.YEARS:
                inyr = np.array([a <= d <= b for d in U.days])
                m, m0 = t & inyr, t0 & inyr
                s_ = RB.stats(x2[m], U.days[m])
                r[str(y)] = dict(trades=s_["trades"], win=s_["win"], net=s_["net"], net_1x=round(float(np.nansum(x1[m]))),
                                 max_dd=s_["max_dd"], kept_share=round(int(m.sum()) / int(m0.sum()), 4) if m0.any() else None)
            s_ = RB.stats(x2[t], U.days[t])
            r["pooled"] = dict(trades=s_["trades"], win=s_["win"], net=s_["net"], net_1x=round(float(np.nansum(x1[t]))),
                               max_dd=s_["max_dd"], worst_month=s_["worst_month"],
                               kept_share=round(int(t.sum()) / int(t0.sum()), 4))
            if name == "none":
                ref = r214u["rows"][sid]["S0"]["pooled"]
                assert (r["pooled"]["trades"], r["pooled"]["net"]) == (ref["trades"], ref["net"]), (sid, r["pooled"], ref)
            else:
                dl = sorted(set(U.days[t]) | set(U.days[t0]))
                a_ = RB.day_pnl(x2[t], U.days[t]).reindex(dl).fillna(0.0).to_numpy()
                b_ = RB.day_pnl(x2_0[t0], U.days[t0]).reindex(dl).fillna(0.0).to_numpy()
                diff = a_ - b_
                r["p_vs_none"] = 1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)
                r["beats_none_pooled"] = bool(r["pooled"]["net"] > o["none"]["pooled"]["net"])
                r["beats_none_every_year"] = all(r[str(y)]["net"] > o["none"][str(y)]["net"] for y, *_ in S14.YEARS
                                                 if o["none"][str(y)]["trades"])
            o[name] = r
        out["rows"][sid] = o
        print(sid, {n: (o[n]["pooled"]["trades"], o[n]["pooled"]["win"], o[n]["pooled"]["net"]) for n in ["none", *R.PRIMARIES]},
              flush=True)
    (RES / "unseen.json").write_text(json.dumps(out, indent=1, default=str))
    final = {}
    for sid in MAIN3:
        final[sid] = {}
        for k in R.PRIMARIES:
            x = doc["results"][sid][k]
            x["unseen_beats_none"] = out["rows"][sid][k]["beats_none_pooled"]
            x["meets_goal"] = bool(x["goal_in_sample"] and x["unseen_beats_none"])
            final[sid][k] = x["meets_goal"]
    doc["final_goal"] = final
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "run":
        run()
    elif a == "flag":
        if not (RES / "results.json").exists():
            sys.exit("run first")
        RES.mkdir(exist_ok=True)
        if not FLAG.exists():
            FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
        print(FLAG.read_text())
    elif a == "unseen":
        if not FLAG.exists():
            sys.exit("flag first")
        if (RES / "unseen.json").exists():
            sys.exit("unseen already read once (results/unseen.json)")
        unseen()
    else:
        sys.exit(__doc__)
