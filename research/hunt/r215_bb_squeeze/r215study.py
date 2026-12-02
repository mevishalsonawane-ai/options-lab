"""R215 study (PREREG.md): the Bollinger squeeze filter (F1 / F2 / F3 and their neighbours) on Boss's three final
strategies, priced exactly as R214's S0 (1-ITM); the eight tests; the two phones; the unseen years (read once).

    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build main
    python3 research/hunt/r215_bb_squeeze/r215study.py run        # main window -> results/results.json, calendar.json
    python3 research/hunt/r215_bb_squeeze/r215study.py flag       # results/UNSEEN_READ (UTC), after `run`
    python3 research/hunt/r215_bb_squeeze/r215squeeze.py build unseen
    python3 research/hunt/r215_bb_squeeze/r215study.py unseen     # -> results/unseen.json (read once), the final goal
    python3 research/hunt/r215_bb_squeeze/r215study.py unseen_twins   # context after the read: random-skip twins there
    python3 research/hunt/r215_bb_squeeze/visual/r215html.py      # -> visual/r215.html

Signal source: the index (each arm's own break / sweep, unchanged); the filter reads only the index's own bars before
the signal bar (F3 also the signal bar's close). The option, its price and its exit are R214's S0. R51 / R72: a skipped
signal takes 0 lots and the list is not re-walked (it holds its side and counts in caps, as their own skips do).
Liquidity K75: a skipped candidate leaves the eligible set and the books are re-walked, as K75's own refusals are.
Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
R214 = HUNT / "r214_delta_strike"
for p in (HERE, R214, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r214study as S14  # noqa: E402
import r214data as D14  # noqa: E402
import r215squeeze as SQ  # noqa: E402
from research.validation import robust as RB  # noqa: E402

C = Path("~/.cache/iraalgo").expanduser()
RES = HERE / "results"
BLOCKS = S14.BLOCKS
SPANS = S14.SPANS
MAIN3 = ("R51V3", "R72C", "LIQK75")
UNI = {"R51V3": "R51", "R72C": "R72", "LIQK75": "LIQ"}
EPOCH = D14.EPOCH
N_TWINS, TWIN_SEED = 200, 215
Q_MAX = 0.10
VARS = SQ.variants()
VNAMES = [v.name for v in VARS]
R214_S0 = {"R51V3": (1349, 297102), "R72C": (1298, 1358343), "LIQK75": (591, 196136)}


# ================================================================================================ signal rows
def signal_info(u: str, U) -> dict:
    """Per row of R214's universe u: the signal minute er_sig and the signal timeframe tf (and the day as an ordinal)."""
    if u == "R51":
        g = pd.read_parquet(C / "r209/G/trades.parquet")
        assert (g.er.values == U.er).all()
        er_sig, tf = g.er_sig.values.astype(int), np.full(U.n, 5)
    elif u == "R72":
        z = np.load(C / "r211/C/cands.npz")
        bi = np.asarray(json.loads((C / "r211/C/cands_meta.json").read_text())["base_idx"], int)
        assert (z["er"][bi] == U.er).all()
        er_sig, tf = z["er_sig"][bi].astype(int), np.full(U.n, 5)
    elif u == "LIQ":
        z = np.load(C / "r213/C/cands.npz")
        assert (z["er"] == U.er).all() and (z["dn"] == U.dn).all()
        er_sig, tf = z["er_sig"].astype(int), z["book_unit"].astype(int)
    elif u == "R51u":
        er_sig, tf = U.er.astype(int), np.full(U.n, 5)             # R210's rows: the fill is the signal minute (er % 5 == 0)
        assert (er_sig % 5 == 0).all()
    elif u in ("R72u", "LIQu"):
        t = pd.read_parquet(C / ("r211" if u == "R72u" else "r213") / "U/unseen/trades.parquet")
        assert (t.er.values == U.er).all()
        er_sig = t.er_sig.values.astype(int)
        tf = np.full(U.n, 5) if u == "R72u" else t.book.values.astype(int)
    else:
        raise KeyError(u)
    assert (er_sig % tf == 0).all() and (er_sig <= U.er).all()
    return dict(er_sig=er_sig, tf=tf, day_ord=U.dn.astype(np.int64) + EPOCH)


class BarBank:
    """Bars per (index, timeframe) for one window, built once."""

    def __init__(self, window: str):
        self.window, self.m, self.b = window, {}, {}

    def minutes(self, und):
        if und not in self.m:
            self.m[und] = SQ.load_minutes(self.window, und)
        return self.m[und]

    def __call__(self, und, tf):
        k = (und, tf)
        if k not in self.b:
            self.b[k] = SQ.Bars(*self.minutes(und), tf)
        return self.b[k]


def keeps(U, info, bank, side=None) -> dict:
    """{variant name: (keep, status)} for every row of U."""
    out = {}
    for v in VARS:
        out[v.name] = SQ.decide_rows(bank, v, U.und, info["day_ord"], info["er_sig"], info["tf"],
                                     U.side if side is None else side)
    return out


# ================================================================================================ realise with a filter
def realise(S, pos, keep):
    """R214's Strat.realise with the filter as one more gate: R51 / R72 rows not kept take 0 lots (no re-walk); Liquidity
    candidates not kept leave the eligible set and the books are re-walked."""
    S2 = copy.copy(S)
    if S.sid == "LIQK75":
        L = dict(S.extra["liq"])
        L["elig"] = L["elig"] & keep
        S2.extra = {**S.extra, "liq": L}
    else:
        S2.want = S.want * keep.astype(int)
    R = S2.realise(pos)
    R["want_rows"], R["want_k"] = R["lots"] > 0, R["lots"]
    return R


def day_series(R, U, mask, dl):
    return S14.day_series(R, U, mask, dl)


def measure(S, R, R0, keep, status) -> dict:
    U = S.U
    out = {}
    for name, _, _ in SPANS:
        out[name] = S14.span_stats(R, U, U.span == name)
    t13 = np.isin(U.span, BLOCKS)
    out["T1T3"] = S14.span_stats(R, U, t13)
    out["whole"] = S14.span_stats(R, U, U.span != "")
    for k in [s[0] for s in SPANS] + ["T1T3", "whole"]:
        base = R0[k]["trades"] if isinstance(R0, dict) and k in R0 else None
        out[k]["kept_share"] = None if not base else round(out[k]["trades"] / base, 4)
    return out


def paired_p(S, R, R0) -> tuple[float, int]:
    U = S.U
    t13 = np.isin(U.span, BLOCKS)
    dl = sorted(set(U.days[(R["lots"] > 0) & t13]) | set(U.days[(R0["lots"] > 0) & t13]))
    diff = day_series(R, U, t13, dl) - day_series(R0, U, t13, dl)
    return (1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)), len(dl)


def mc(S, R) -> dict:
    U = S.U
    t13 = np.isin(U.span, BLOCKS)
    dp = day_series(R, U, t13, sorted(set(U.days[(R["lots"] > 0) & t13])))
    o = {str(int(s)): RB.mc_days(dp, start_capital=s, floor=s / 2) for s in (50_000.0, 100_000.0)}
    return {k: dict(p_half=v["p_hit_floor"], dd_p95=v["dd_p95"], p_loss=v["p_loss"]) for k, v in o.items()}


def twins(S, R_real, R0, keep, seed=TWIN_SEED) -> dict:
    """200 random-skip twins skipping the same count per block. R51 / R72: the same number of the unfiltered trades of
    each block, at random. Liquidity: the same number of eligible candidates of each block, at random, then re-walked."""
    U = S.U
    rng = np.random.default_rng(seed)
    t13 = np.isin(U.span, BLOCKS)
    ones = np.ones(U.n, bool)
    if S.sid == "LIQK75":
        pool = S.extra["liq"]["elig"].copy()
        drop = {b: int((pool & ~keep & (U.span == b)).sum()) for b in BLOCKS}
    else:
        pool = R0["lots"] > 0
        drop = {b: int((pool & (U.span == b)).sum() - ((R_real["lots"] > 0) & (U.span == b)).sum()) for b in BLOCKS}
    nets, wins = [], []
    for _ in range(N_TWINS):
        k = ones.copy()
        for b in BLOCKS:
            c = np.flatnonzero(pool & (U.span == b))
            if drop[b] > 0:
                k[rng.choice(c, size=drop[b], replace=False)] = False
        R = realise(S, R0["pos"], k)
        t = t13 & (R["lots"] > 0)
        nets.append(float(R["net_s2"][t].sum()))
        wins.append(float((R["net_s2"][t] > 0).mean()) if t.any() else 0.0)
    t = t13 & (R_real["lots"] > 0)
    rn, rw = float(R_real["net_s2"][t].sum()), float((R_real["net_s2"][t] > 0).mean())
    return dict(n=N_TWINS, dropped=drop, real_net=round(rn), real_win=round(rw, 4),
                twin_net_p50=round(float(np.median(nets))), twin_net_p5=round(float(np.percentile(nets, 5))),
                twin_net_p95=round(float(np.percentile(nets, 95))), twin_win_p50=round(float(np.median(wins)), 4),
                p_net=round(RB.twin_p(rn, nets), 4), p_win=round(RB.twin_p(rw, wins), 4))


def scramble(U, info, sid, n=200, seed=6, ndays=25) -> dict:
    """robust.scramble_guard on the filter decision: every index minute from the signal minute er_sig on (and every later
    day) replaced by noise must not change it; 200 rows per strategy and primary. Also checks that the 25-day slice gives
    the same decision as the full history."""
    rng = np.random.default_rng(seed)
    rows = rng.choice(U.n, size=min(n, U.n), replace=False)
    bank = BarBank("main")
    out = {}
    for kind in SQ.PRIMARIES:
        spec = SQ.Spec(kind)
        bad = same_full = 0
        for i in rows:
            und, tf, dord, es, sd = str(U.und[i]), int(info["tf"][i]), int(info["day_ord"][i]), int(info["er_sig"][i]), str(U.side[i])
            dn, cl = bank.minutes(und)
            j = int(np.searchsorted(dn, dord))
            assert dn[j] == dord
            sl = slice(max(0, j - ndays + 1), j + 2)                    # 25 days to the signal day, plus the next day
            dsub, csub = dn[sl], cl[sl]
            t = (j - sl.start) * SQ.NMIN + es - 1                         # the last minute before the signal minute

            def fn(block, tt, dsub=dsub, tf=tf, dord=dord, es=es, sd=sd):
                return SQ.decide_from_minutes(block, tt, dsub, spec, tf, dord, es, sd)
            if not RB.scramble_guard(fn, csub.reshape(-1), t):
                bad += 1
            full = SQ.decide(bank(und, tf), spec, dord, es, sd)
            same_full += int(fn(csub.reshape(-1), t) == (int(full[0]), full[1]))
        out[kind] = dict(rows=int(len(rows)), changed=bad, slice_equals_full=same_full)
    return out


# ================================================================================================ the two phones
def two_phones(strats, best, reals) -> dict:
    sys.path.insert(0, str(HUNT / "r212_two_phones"))
    import r212account as A
    span = A.MAIN
    sess = A.sessions(span)
    out = {}
    r214 = json.loads((R214 / "results/results.json").read_text())["phones"]
    runs = {"none": {s: "none" for s in MAIN3}}
    for sid in MAIN3:
        runs[f"best_{sid}"] = {**runs["none"], sid: best[sid]}
    runs["best_all"] = dict(best)
    for rid, ch in runs.items():
        rows = []
        for sid in MAIN3:
            rows += S14.phone_rows(strats[sid], reals[sid][ch[sid]], span)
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
        out[f"{ph}_parity_r214_S0"] = dict(r215_none=out[f"{ph}_none"]["final"], r214_S0=r214[f"{ph}_S0"]["final"])
    return out


# ================================================================================================ run
def run():
    unis = {u: S14.Uni(u) for u in ("R51", "R72", "LIQ")}
    extra = dict(liq=S14.liq_frame(), r72=S14.r72_frame())
    strats = {sid: S14.Strat(sid, unis[UNI[sid]], extra) for sid in MAIN3}
    bank = BarBank("main")
    res, reals, cal, kept, infos = {}, {}, {}, {}, {}
    for sid, S in strats.items():
        U = S.U
        info = infos[sid] = signal_info(U.u, U)
        K = keeps(U, info, bank)
        pos0, _ = U.picks("S0", S.key)
        R0 = realise(S, pos0, np.ones(U.n, bool))
        m0 = measure(S, R0, None, None, None)
        # parity with R214's S0, to the rupee, every span
        r214 = json.loads((R214 / "results/results.json").read_text())["results"][sid]["S0"]
        for k in ("pre", "T1", "T2", "T3", "T1T3", "whole"):
            assert (m0[k]["trades"], m0[k]["net"], m0[k]["net_1x"]) == (r214[k]["trades"], r214[k]["net"], r214[k]["net_1x"]), \
                (sid, k, m0[k], r214[k])
        assert (m0["T1T3"]["trades"], m0["T1T3"]["net"]) == R214_S0[sid]
        reals[sid] = {"none": R0}
        res[sid] = {"none": m0 | dict(mc=mc(S, R0))}
        cal[sid] = {"none": S14.cal_days(S, R0)}
        # the rows each variant could act on: the unfiltered trades (R51 / R72) or the eligible candidates (Liquidity)
        base = (R0["lots"] > 0) if sid != "LIQK75" else extra["liq"]["elig"].astype(bool)
        base = base & (U.span != "")
        for v in VARS:
            keep, st = K[v.name]
            R = realise(S, pos0, keep)
            reals[sid][v.name] = R
            x = measure(S, R, m0, keep, st)
            x["p_vs_none"], x["diff_days"] = paired_p(S, R, R0)
            x["mc"] = mc(S, R)
            x["status"] = {k: int(n) for k, n in sorted(Counter(st[base]).items())}
            x["status_by_block"] = {b: {k: int(n) for k, n in sorted(Counter(st[base & (U.span == b)]).items())}
                                    for b in [s[0] for s in SPANS]}
            x["goal_2x"] = {b: bool(x[b]["net"] > m0[b]["net"] and (x[b]["win"] or 0) >= (m0[b]["win"] or 0)) for b in BLOCKS}
            x["goal_1x"] = {b: bool(x[b]["net_1x"] > m0[b]["net_1x"]) for b in BLOCKS}
            res[sid][v.name] = x
            cal[sid][v.name] = S14.cal_days(S, R)
            kept[f"{sid}|{v.name}"] = {b: x[b]["kept_share"] for b in ("pre", "T1", "T2", "T3", "T1T3")}
        print(sid, "none", (m0["T1T3"]["trades"], m0["T1T3"]["win"], m0["T1T3"]["net"]),
              {p: (res[sid][p]["T1T3"]["trades"], res[sid][p]["T1T3"]["win"], res[sid][p]["T1T3"]["net"],
                   res[sid][p]["p_vs_none"]) for p in SQ.PRIMARIES}, flush=True)
    # BH over every variant tried on all three strategies (27 x 3 = 81)
    keys = [(sid, v) for sid in MAIN3 for v in VNAMES]
    q = RB.bh([res[s][v]["p_vs_none"] for s, v in keys])
    for (s, v), qq in zip(keys, q):
        res[s][v]["q_bh"] = round(float(qq), 4)
    # neighbours, twins, the in-sample part of the goal (conditions 1 - 4 and the 1x half of 5)
    for sid in MAIN3:
        for kind in SQ.PRIMARIES:
            x = res[sid][kind]
            nb = {n: bool(res[sid][n]["T1T3"]["net"] > res[sid]["none"]["T1T3"]["net"]) for n in SQ.neighbours_of(kind)}
            x["neighbours_beat_none"] = nb
            x["twins"] = twins(strats[sid], reals[sid][kind], reals[sid]["none"], K_of(strats[sid], infos[sid], bank, kind))
            x["goal_in_sample"] = bool(all(x["goal_2x"].values()) and x["q_bh"] <= Q_MAX and all(nb.values())
                                       and all(x["goal_1x"].values()))
            print("twins", sid, kind, x["twins"], flush=True)
    best, best_note = {}, {}
    for sid in MAIN3:
        ok = [k for k in SQ.PRIMARIES if res[sid][k]["goal_in_sample"]]
        pool = ok or list(SQ.PRIMARIES)
        best[sid] = max(pool, key=lambda k: res[sid][k]["T1T3"]["net"])
        best_note[sid] = ("meets the in-sample goal (the unseen half of condition 5 is read later)" if ok
                          else "did not meet the goal (the primary with the highest T1 - T3 net at 2x)")
    phones = two_phones(strats, best, reals)
    look = {sid: scramble(strats[sid].U, infos[sid], sid) for sid in MAIN3}
    doc = dict(study="R215: the Bollinger squeeze filter on R51 V3, R72 combo, Liquidity K75 (research only)",
               written="2 Dec 2026", boss="Test the squeeze filter on all 3 strategies",
               prereg="research/hunt/r215_bb_squeeze/PREREG.md", spans={n: f"{a} - {b}" for n, a, b in SPANS},
               variants=VNAMES, specs={v.name: dict(kind=v.kind, L=v.L, m=v.m, X=v.X, K=v.K) for v in VARS},
               results=res, best=best, best_note=best_note, phones=phones, lookahead=look, bh_rows=len(keys), q_max=Q_MAX,
               parity=dict(r214_S0={sid: R214_S0[sid] for sid in MAIN3}, every_span_equal=True,
                           phones={k: v for k, v in phones.items() if k.endswith("parity_r214_S0")}))
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))
    (RES / "calendar.json").write_text(json.dumps(dict(cal=cal, kept=kept), default=str))
    return doc


def K_of(S, info, bank, kind):
    return SQ.decide_rows(bank, SQ.Spec(kind), S.U.und, info["day_ord"], info["er_sig"], info["tf"], S.U.side)[0]


# ================================================================================================ unseen (read once)
UNSEEN = {"R51V3": ("R51u", "V3"), "R72C": ("R72u", "L1590"), "LIQK75": ("LIQu", "K75")}
YEARS = S14.YEARS


def unseen():
    doc = json.loads((RES / "results.json").read_text())
    r214u = json.loads((R214 / "results/unseen.json").read_text())
    bank = BarBank("unseen")
    out = dict(read_at=SQ.FLAG.read_text().strip(), frozen_best=doc["best"],
               note=("exit-only versions as R214: R51 V3 with its breadth15 >= 4 keep (R210's rows); R72 the combo's exit at 1 "
                     "lot (no gate or sizing: they cannot be priced there); Liquidity K75's exit at 1 lot, NOT re-walked (only "
                     "the app's trades exist there; a skip just drops the trade)"), rows={}, missing={})
    for sid, (u, key) in UNSEEN.items():
        U = S14.Uni(u)
        info = signal_info(u, U)
        pos0, _ = U.picks("S0", key)
        x2, x1 = U.get(key, "s2", 1, "net", pos0), U.get(key, "1x", 1, "net", pos0)
        t0 = np.isfinite(x2)
        o = {}
        for name in ["none"] + VNAMES:
            if name == "none":
                keep, st = np.ones(U.n, bool), np.array(["-"] * U.n, dtype=object)
            else:
                keep, st = SQ.decide_rows(bank, next(v for v in VARS if v.name == name), U.und, info["day_ord"],
                                          info["er_sig"], info["tf"], U.side)
            t = t0 & keep
            r = {}
            for y, a, b in YEARS:
                m = t & np.array([a <= d <= b for d in U.days])
                m0 = t0 & np.array([a <= d <= b for d in U.days])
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
                b_ = RB.day_pnl(x2[t0], U.days[t0]).reindex(dl).fillna(0.0).to_numpy()
                diff = a_ - b_
                r["p_vs_none"] = 1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)
                r["status"] = {k: int(n) for k, n in sorted(Counter(st[t0]).items())}
                r["beats_none_pooled"] = bool(r["pooled"]["net"] > o["none"]["pooled"]["net"])
                r["beats_none_every_year"] = all(r[str(y)]["net"] > o["none"][str(y)]["net"] for y, *_ in YEARS
                                                 if o["none"][str(y)]["trades"])
            o[name] = r
        out["rows"][sid] = o
        print(sid, {n: (o[n]["pooled"]["trades"], o[n]["pooled"]["win"], o[n]["pooled"]["net"]) for n in ["none", *SQ.PRIMARIES]},
              flush=True)
    (RES / "unseen.json").write_text(json.dumps(out, indent=1, default=str))
    # the final goal: condition 5's unseen half
    final = {}
    for sid in MAIN3:
        final[sid] = {}
        for k in SQ.PRIMARIES:
            x = doc["results"][sid][k]
            u_ok = out["rows"][sid][k]["beats_none_pooled"]
            x["unseen_beats_none"] = u_ok
            x["meets_goal"] = bool(x["goal_in_sample"] and u_ok)
            final[sid][k] = x["meets_goal"]
    doc["final_goal"] = final
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))


def unseen_twins():
    """Context added after the single read (not part of the goal): on the unseen years, 200 random-skip twins per primary,
    skipping the same count per year from the unfiltered trades, as the main window's permutation test does. Same rows,
    same prices; nothing is re-tuned."""
    doc = json.loads((RES / "unseen.json").read_text())
    bank = BarBank("unseen")
    out = {}
    for sid, (u, key) in UNSEEN.items():
        U = S14.Uni(u)
        info = signal_info(u, U)
        pos0, _ = U.picks("S0", key)
        x2 = U.get(key, "s2", 1, "net", pos0)
        t0 = np.isfinite(x2)
        yr = np.array([d.year for d in U.days])
        rng = np.random.default_rng(TWIN_SEED)
        out[sid] = {}
        for k in SQ.PRIMARIES:
            keep, _ = SQ.decide_rows(bank, SQ.Spec(k), U.und, info["day_ord"], info["er_sig"], info["tf"], U.side)
            t = t0 & keep
            real = float(x2[t].sum())
            assert round(real) == doc["rows"][sid][k]["pooled"]["net"]
            nets = []
            for _ in range(N_TWINS):
                m = np.zeros(U.n, bool)
                for y in np.unique(yr[t0]):
                    c = np.flatnonzero(t0 & (yr == y))
                    m[rng.choice(c, size=int((t & (yr == y)).sum()), replace=False)] = True
                nets.append(float(x2[m].sum()))
            exp = sum(float(x2[t0 & (yr == y)].sum()) * (t & (yr == y)).sum() / max(1, (t0 & (yr == y)).sum())
                      for y in np.unique(yr[t0]))
            out[sid][k] = dict(real_net=round(real), expected_same_share=round(exp), twin_net_p50=round(float(np.median(nets))),
                               twin_net_p5=round(float(np.percentile(nets, 5))), twin_net_p95=round(float(np.percentile(nets, 95))),
                               p_net=round(RB.twin_p(real, nets), 4))
        print(sid, out[sid], flush=True)
    (RES / "unseen_twins.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "run":
        run()
    elif a == "flag":
        RES.mkdir(exist_ok=True)
        if not SQ.FLAG.exists():
            SQ.FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
        print(SQ.FLAG.read_text())
    elif a == "unseen":
        if not SQ.FLAG.exists():
            sys.exit("flag first")
        if (RES / "unseen.json").exists():
            sys.exit("unseen already read once (results/unseen.json)")
        unseen()
    elif a == "unseen_twins":
        unseen_twins()
    else:
        sys.exit(__doc__)
