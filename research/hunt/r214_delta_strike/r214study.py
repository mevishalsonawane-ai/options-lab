"""R214 study (PREREG.md): S0 (1-ITM) against the delta / liquidity strike rules on Boss's three final strategies and, for
context, on the three arms as the app runs them today; the eight tests; the two phones; the unseen years (read once).

    python3 research/hunt/r214_delta_strike/r214study.py run       # main window -> results/results.json
    python3 research/hunt/r214_delta_strike/r214study.py flag      # results/UNSEEN_READ (UTC), after `run`
    (then r214data.py build unseen, r214price.py ... unseen, r214select.py unseen)
    python3 research/hunt/r214_delta_strike/r214study.py unseen    # -> results/unseen.json (read once)
    python3 research/hunt/r214_delta_strike/visual/r214html.py     # -> visual/r214.html

Signal source: the index (each arm's own break / sweep on the index); only the option bought changes. Rupee locks are per
lot, so a dearer strike makes the same rupee lock a smaller share of its premium. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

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
for p in (HERE, ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r214chain as CH  # noqa: E402
import r214data as D  # noqa: E402
from research.validation import robust as RB  # noqa: E402

C = Path("~/.cache/iraalgo").expanduser()
RES = HERE / "results"
SPANS = (("pre", date(2024, 11, 20), date(2025, 3, 31)), ("T1", date(2025, 4, 1), date(2025, 12, 31)),
         ("T2", date(2026, 1, 1), date(2026, 6, 30)), ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BLOCKS = ("T1", "T2", "T3")
RULES = CH.RULES
VARIANTS = RULES[1:]
N_TWINS, TWIN_SEED = 200, 214
STRATS = {   # id: (label, universe, price key, lot rule, re-walk, context)
    "R51V3": ("R51 V3 (lock 1000/500, -30%, 45 min, breadth15 >= 4, 1 lot)", "R51", "V3", False),
    "R72C": ("R72 combo (lock 1500/1000, 90 min, f_ret5 gate, 2/1 lots)", "R72", "L1590", False),
    "LIQK75": ("Liquidity K75 (lock 750/250, 30 min, fk gate, LR skip, 1 lot, re-walked)", "LIQ", "K75", False),
    "R51T": ("R51 as the app runs it today (R202's trades, APPX exit, 1 lot)", "R51", "APPX", True),
    "R72T": ("R72 as the app runs it today (R202's trades, APPX exit, 1 lot)", "R72", "APPX", True),
    "LIQT": ("Liquidity as the app runs it today (R202's trades, APPX exit with index exits, 1 lot)", "LIQ", "APPX", True),
}
PX = {"R51": ("px_R51_e209_slip2", "px_R51_e209_std"), "R72": ("px_R72_e211_slip2", "px_R72_e211_std"),
      "LIQ": ("px_LIQ_e213_all", "px_LIQ_e213_all"),
      "R51u": ("px_R51u_e209_slip2", "px_R51u_e209_std"), "R72u": ("px_R72u_e211_slip2", "px_R72u_e211_std"),
      "LIQu": ("px_LIQu_e213_all", "px_LIQu_e213_all")}


def span_of(d: date) -> str:
    for n, a, b in SPANS:
        if a <= d <= b:
            return n
    return ""


# ================================================================================================ the universes
class Uni:
    """One universe's chain, selections and prices."""

    def __init__(self, u: str):
        self.u = u
        z = np.load(D.OUT / f"chain_{u}.npz")
        self.und, self.side, self.qty = z["und"], z["side"], z["qty"]
        self.er, self.dn, self.strikes = z["er"], z["dn"], z["strikes"]
        self.days = np.array([D.dn_day(x) for x in self.dn])
        self.span = np.array([span_of(d) for d in self.days])
        self.n = len(self.er)
        s = np.load(D.OUT / f"sel_{u}.npz")
        assert [str(r) for r in s["rules"]] == list(RULES)
        self.sel = {k: s[k] for k in s.files}
        a, b = PX[u]
        p2, p1 = np.load(D.OUT / f"{a}.npz"), np.load(D.OUT / f"{b}.npz")
        self.px = {**{k: p2[k] for k in p2.files if "|s2|" in k}, **{k: p1[k] for k in p1.files if "|1x|" in k}}
        self.s0 = np.array([CH.S0_I[x] for x in self.side])
        self.rows = np.arange(self.n)

    def get(self, key, cost, k, f, pos):
        return self.px[f"{key}|{cost}|{k}|{f}"][self.rows, pos]

    def picks(self, rule: str, key: str) -> tuple:
        """(position per row, reason per row) with the no-fill fallback (the rule's contract has no s2 fill at 1 lot)."""
        k = RULES.index(rule)
        pos = self.sel["pick"][:, k].copy()
        why = np.array(["", "oi", "iv", "nodelta"], dtype=object)[self.sel["why"][:, k]]
        nf = ~np.isfinite(self.get(key, "s2", 1, "net", pos)) & (pos != self.s0)
        pos[nf] = self.s0[nf]
        why[nf] = "nofill"
        return pos, why


def liq_frame() -> dict:
    """R213 C's universe parts for the re-walk: unit, signal row, scored mask, the K75 eligibility (C's per-block fk gate
    and LR r15 skip), the app's trades. Cached under ~/.cache/iraalgo/r214 (C's World is slow to build)."""
    f = D.OUT / "liq_frame.npz"
    if not f.exists():
        sys.path.insert(0, str(HUNT / "r213_liq_enhance" / "C"))
        import r213csearch as CS
        import r213cfam as CF
        W = CS.World()
        u = W.u
        elig = W.gate(CF.GATES["FK"]) & W.skip("SLR")
        lots, nets, *_ = W.row("K75", "FK", "SLR", None, True)
        np.savez(f, unit=u.unit, er_sig=u.er_sig, sc=u.sc, elig=elig, is_base=u.is_base, c_lots=lots,
                 c_net=nets[("s2", 1)])
    z = np.load(f)
    return {k: z[k] for k in z.files}


def r72_frame() -> dict:
    w = pd.read_parquet(C / "r211/W/trades.parquet")
    lots = (w.gate.to_numpy(float) * w["size"].to_numpy(float)) * (w.blk != "pre").to_numpy()
    return dict(lots=lots.astype(int), blk=w.blk.values)


def r51_gate() -> np.ndarray:
    g = pd.read_parquet(C / "r209/G/trades.parquet")
    b = g.f_breadth15.to_numpy(float)
    return np.isnan(b) | (b >= 4)


# ================================================================================================ one strategy x rule
def walk_units(unit, er_sig, xr, filled) -> np.ndarray:
    """R213 C's Liquidity walk (r213cwalk.walk_units), copied so this file needs no numba: one position a unit."""
    out, last_u, busy = [], None, -1
    for i in range(len(unit)):
        if unit[i] != last_u:
            last_u, busy = unit[i], -1
        if not filled[i] or er_sig[i] <= busy:
            continue
        busy = int(xr[i])
        out.append(i)
    return np.asarray(out, int)


class Strat:
    def __init__(self, sid: str, U: Uni, extra: dict):
        self.sid, self.U = sid, U
        self.label, _, self.key, self.context = STRATS[sid]
        self.extra = extra
        n = U.n
        if sid == "R51V3":
            self.want = r51_gate().astype(int)
        elif sid == "R72C":
            self.want = extra["r72"]["lots"]
        elif sid in ("R51T", "R72T"):
            self.want = np.ones(n, int)
        elif sid == "LIQT":
            self.want = extra["liq"]["is_base"].astype(int)
        else:
            self.want = None                                     # re-walked per rule

    def realise(self, pos: np.ndarray) -> dict:
        """Per row: lots (0 = not taken), nets at s2 and 1x at those lots, premium, fill / exit rows, |delta|."""
        U, key = self.U, self.key
        if self.sid == "LIQK75":
            L = self.extra["liq"]
            x1 = U.get(key, "1x", 1, "net", pos)
            xr1 = U.get(key, "1x", 1, "xr", pos)
            idx = walk_units(L["unit"], L["er_sig"], xr1, np.isfinite(x1) & L["elig"])
            lots = np.zeros(U.n, int)
            lots[idx] = 1
            lots *= L["sc"]
        else:
            lots = self.want.copy()
        out = dict(lots=lots, pos=pos)
        for c in ("s2", "1x"):
            net = np.zeros(U.n)
            for k in (1, 2):
                m = lots == k
                if m.any():
                    net[m] = U.get(key, c, k, "net", pos)[m]
            out[f"net_{c}"] = net
        filled = np.isfinite(out["net_s2"])
        out["lots"] = np.where(filled, lots, 0)
        out["net_s2"] = np.where(out["lots"] > 0, out["net_s2"], 0.0)
        out["net_1x"] = np.where(out["lots"] > 0, np.nan_to_num(out["net_1x"]), 0.0)
        re_ = np.zeros(U.n)
        ef = np.full(U.n, -1)
        xr = np.full(U.n, -1)
        for k in (1, 2):
            m = out["lots"] == k
            if m.any():
                re_[m] = U.get(key, "s2", k, "real_e", pos)[m]
                ef[m] = U.get(key, "s2", k, "ef", pos)[m]
                xr[m] = U.get(key, "s2", k, "xr", pos)[m]
        out["prem"] = re_ * U.qty * out["lots"]
        out["ef"], out["xr"] = ef, xr
        out["adelta"] = U.sel["adelta"][U.rows, pos]
        return out


# ================================================================================================ measuring
def payoff(x: np.ndarray):
    w, l_ = x[x > 0], x[x <= 0]
    return round(float(w.mean() / -l_.mean()), 3) if len(w) and len(l_) and l_.mean() < 0 else None


def span_stats(R: dict, U: Uni, mask: np.ndarray) -> dict:
    t = mask & (R["lots"] > 0)
    x, x1 = R["net_s2"][t], R["net_1x"][t]
    st = RB.stats(x, U.days[t])
    ad = R["adelta"][t]
    return dict(trades=int(t.sum()), lots=int(R["lots"][t].sum()), win=st["win"], net=st["net"],
                win_1x=round(float((x1 > 0).mean()), 4) if len(x1) else None, net_1x=round(float(x1.sum())),
                max_dd=st["max_dd"], payoff=payoff(x), worst_month=st["worst_month"], worst_day=st["worst_day"],
                pf=st["pf"], prem_mean=round(float(R["prem"][t].mean())) if t.any() else None,
                prem_max=round(float(R["prem"][t].max())) if t.any() else None,
                over_50k=int((R["prem"][t] > 50_000).sum()), over_1l=int((R["prem"][t] > 100_000).sum()),
                adelta_mean=round(float(np.nanmean(ad)), 3) if np.isfinite(ad).any() else None,
                adelta_known=int(np.isfinite(ad).sum()))


def day_series(R: dict, U: Uni, mask: np.ndarray, dlist) -> np.ndarray:
    t = mask & (R["lots"] > 0)
    s = RB.day_pnl(R["net_s2"][t], U.days[t])
    return s.reindex(dlist).fillna(0.0).to_numpy(float)


def measure(S: Strat, rule: str, R: dict, R0: dict, why: np.ndarray) -> dict:
    U = S.U
    out = {}
    for name, _, _ in SPANS:
        out[name] = span_stats(R, U, U.span == name)
    t13 = np.isin(U.span, BLOCKS)
    out["T1T3"] = span_stats(R, U, t13)
    out["whole"] = span_stats(R, U, U.span != "")
    taken = (R["lots"] > 0) & t13
    taken0 = (R0["lots"] > 0) & t13
    dl = sorted(set(U.days[taken]) | set(U.days[taken0]))
    diff = day_series(R, U, t13, dl) - day_series(R0, U, t13, dl)
    out["p_vs_s0"] = 1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)
    out["diff_days"] = len(dl)
    dp = day_series(R, U, t13, sorted(set(U.days[taken])))
    out["mc"] = {str(int(s)): RB.mc_days(dp, start_capital=s, floor=s / 2) for s in (50_000.0, 100_000.0)}
    out["mc"] = {k: dict(p_half=v["p_hit_floor"], dd_p95=v["dd_p95"], p_loss=v["p_loss"]) for k, v in out["mc"].items()}
    wc = Counter(why[(R["lots"] > 0) & (U.span != "")])
    out["fallback"] = {k or "own_pick": int(v) for k, v in sorted(wc.items())}
    out["same_as_s0"] = int(((R["pos"] == U.s0) & (R["lots"] > 0) & (U.span != "")).sum())
    out["depth"] = {str(int(k)): int(v) for k, v in zip(*np.unique(depth(U, R["pos"])[(R["lots"] > 0) & (U.span != "")],
                                                                     return_counts=True))}
    out["goal_blocks"] = {b: bool(out[b]["net"] > R0_STATS[S.sid][b]["net"] and
                                  (out[b]["win"] or 0) >= (R0_STATS[S.sid][b]["win"] or 0)) for b in BLOCKS} \
        if rule != "S0" else None
    return out


def depth(U: Uni, pos) -> np.ndarray:
    """ITM depth of a position: 1 = 1-ITM, 0 = ATM, negative = out of the money."""
    return np.where(U.side == "C", CH.ATM_I - pos, pos - CH.ATM_I)


R0_STATS: dict = {}


def twins(S: Strat, R_real: dict, seed: int = TWIN_SEED) -> dict:
    """200 random-strike twins: each row with S1's top 3 buys one of them at random (fallback rows keep 1-ITM); T1 - T3
    net and win at 2x."""
    U = S.U
    t3 = U.sel["top3"]
    ok = (t3 >= 0).all(axis=1)
    rng = np.random.default_rng(seed)
    t13 = np.isin(U.span, BLOCKS)
    nets, wins = [], []
    for _ in range(N_TWINS):
        pos = U.s0.copy()
        ch = t3[np.arange(U.n), rng.integers(0, 3, U.n)]
        pos[ok] = ch[ok]
        nf = ~np.isfinite(U.get(S.key, "s2", 1, "net", pos)) & (pos != U.s0)
        pos[nf] = U.s0[nf]
        R = S.realise(pos)
        t = t13 & (R["lots"] > 0)
        nets.append(float(R["net_s2"][t].sum()))
        wins.append(float((R["net_s2"][t] > 0).mean()) if t.any() else 0.0)
    t = t13 & (R_real["lots"] > 0)
    real_net, real_win = float(R_real["net_s2"][t].sum()), float((R_real["net_s2"][t] > 0).mean())
    return dict(n=N_TWINS, real_net=round(real_net), real_win=round(real_win, 4),
                twin_net_p50=round(float(np.median(nets))), twin_net_p95=round(float(np.percentile(nets, 95))),
                p_net=round(RB.twin_p(real_net, nets), 4), p_win=round(RB.twin_p(real_win, wins), 4))


def scramble(U: Uni, n: int = 200, seed: int = 5) -> dict:
    """robust.scramble_guard on the chooser: the minutes from er on replaced by noise must not change any rule's pick."""
    import r214select as SEL
    d = D.load(U.u)
    rng = np.random.default_rng(seed)
    rows = rng.choice(U.n, size=min(n, U.n), replace=False)
    bad = 0
    for i in rows:
        e = None if d["exp_dn"][i] < 0 else D.dn_day(d["exp_dn"][i])
        er = int(d["er"][i])

        def fn(block, t, i=i, e=e, er=er):
            return [p for p, _ in SEL.decide(block, er, str(d["side"][i]), d["strikes"][i], d["day"][i], e)[2]]
        if not RB.scramble_guard(fn, SEL.minute_block(d, i), er - 1):
            bad += 1
    return dict(rows=int(len(rows)), changed=bad)


def coverage(U: Uni) -> dict:
    """Per index and span: rows, rows with an OI chain (>= 3 OI prints in +/- 5), S1's own picks, S1 / S2 fallbacks."""
    k1, k2 = RULES.index("S1"), RULES.index("S2")
    oi_n = (np.isfinite(U.sel["oi"][:, CH.ATM_I - 5:CH.ATM_I + 6]) & (U.sel["oi"][:, CH.ATM_I - 5:CH.ATM_I + 6] > 0)).sum(1)
    out = {}
    for und in sorted(set(U.und)):
        for sp in [s[0] for s in SPANS] + ([""] if (U.span == "").any() else []):
            m = (U.und == und) & (U.span == sp)
            if not m.any():
                continue
            out[f"{und} {sp or 'other'}"] = dict(
                rows=int(m.sum()), oi_chain=int((oi_n[m] >= 3).sum()), s1_oi_fallback=int((U.sel["why"][m, k1] == 1).sum()),
                s1_iv_fallback=int((U.sel["why"][m, k1] == 2).sum()), s2_iv_fallback=int((U.sel["why"][m, k2] == 2).sum()),
                no_time_value_positions=int(U.sel["notv"][m].sum()))
    return out


# ================================================================================================ the two phones
def phone_rows(S: Strat, R: dict, span) -> list:
    U = S.U
    arm = {"R51V3": "R51", "R72C": "R72", "LIQK75": "LIQ"}[S.sid]
    out = []
    for i in np.flatnonzero(R["want_rows"]):
        d = U.days[i]
        if not span[0] <= d <= span[1]:
            continue
        opts = {}
        for k in ((1, 2) if S.sid == "R72C" else (1,)):
            net = U.get(S.key, "s2", k, "net", R["pos"])[i]
            if np.isfinite(net):
                opts[k] = dict(net=float(net), cost=float(U.get(S.key, "s2", k, "real_e", R["pos"])[i] * U.qty[i] * k),
                               xr=int(U.get(S.key, "s2", k, "xr", R["pos"])[i]))
        if 1 not in opts:
            continue
        out.append(dict(arm=arm, day=str(d), er=int(U.get(S.key, "s2", 1, "ef", R["pos"])[i]),
                        want=int(min(R["want_k"][i], 2)), opts=opts))
    return out


def two_phones(strats: dict, best: dict, reals: dict) -> dict:
    sys.path.insert(0, str(HUNT / "r212_two_phones"))
    sys.path.insert(0, str(HUNT / "r212_two_phones" / "final"))
    import r212account as A
    import r212final as F
    span = A.MAIN
    sess = A.sessions(span)
    out = {}
    # R212 final as published (its own rows), reproduced
    pub = json.loads((HUNT / "r212_two_phones/final/results/results.json").read_text())["runs"]
    rows_pub = F.final_rows()
    for ph, start in A.PHONES.items():
        r = A.simulate(rows_pub, start)
        out[f"{ph}_r212_final"] = dict(final=round(r["final"]), published=pub[f"{ph}_final"]["final"])
        assert abs(out[f"{ph}_r212_final"]["final"] - pub[f"{ph}_final"]["final"]) <= 1

    def rows_for(choice: dict) -> list:
        rows = []
        for sid in ("R51V3", "R72C", "LIQK75"):
            R = reals[sid][choice[sid]]
            rows += phone_rows(strats[sid], R, span)
        return rows

    runs = {"S0": {s: "S0" for s in ("R51V3", "R72C", "LIQK75")}}
    for sid in ("R51V3", "R72C", "LIQK75"):
        runs[f"best_{sid}"] = {**runs["S0"], sid: best[sid]}
    runs["best_all"] = dict(best)
    for rid, ch in runs.items():
        rows = rows_for(ch)
        for ph, start in A.PHONES.items():
            res = A.simulate(rows, start)
            s = A.summary(res, start, sess)
            keep = {k: s[k] for k in ("start", "final", "profit", "return_pct", "max_dd", "max_dd_pct", "lowest", "worst_day",
                                      "worst_month", "trades", "skipped_no_cash", "fewer_lots_than_wanted", "win_trades_pct",
                                      "profit_by_arm", "losing_months", "months")}
            keep["mc"] = dict(p_half=s["mc"]["p_half"], p_losing_year=s["mc"]["p_losing_year"], dd_p95=s["mc"]["dd_p95"])
            keep["balance"] = s["balance"]
            keep["monthly"] = s["monthly"]
            keep["rules"] = ch
            keep["daily"] = A.daily_by_arm(res)
            out[f"{ph}_{rid}"] = keep
    return out


# ================================================================================================ run
def cal_days(S: Strat, R: dict) -> dict:
    """{day: [net, trades]} of the rule's taken trades at 2x (every span)."""
    U = S.U
    t = (R["lots"] > 0) & (U.span != "")
    out = {}
    for d, x in zip(U.days[t], R["net_s2"][t]):
        k = str(d)
        a = out.setdefault(k, [0.0, 0])
        a[0] += float(x)
        a[1] += 1
    return {k: [round(v[0], 2), v[1]] for k, v in sorted(out.items())}


def run():
    unis = {u: Uni(u) for u in ("R51", "R72", "LIQ")}
    extra = dict(liq=liq_frame(), r72=r72_frame())
    strats = {sid: Strat(sid, unis[v[1]], extra) for sid, v in STRATS.items()}
    res, reals, cal, picks = {}, {}, {}, {}
    for sid, S in strats.items():
        U = S.U
        reals[sid], res[sid], cal[sid] = {}, {}, {}
        pos0, why0 = U.picks("S0", S.key)
        R0 = S.realise(pos0)
        R0["want_rows"] = R0["lots"] > 0
        R0["want_k"] = R0["lots"]
        reals[sid]["S0"] = R0
        R0_STATS[sid] = {b: span_stats(R0, U, U.span == b) for b in BLOCKS}
        for rule in RULES:
            pos, why = U.picks(rule, S.key)
            R = S.realise(pos)
            R["want_rows"], R["want_k"] = R["lots"] > 0, R["lots"]
            reals[sid][rule] = R
            res[sid][rule] = measure(S, rule, R, R0, why)
            cal[sid][rule] = cal_days(S, R)
            picks[f"{sid}|{rule}"] = dict(
                rows=int(((R["lots"] > 0) & (U.span != "")).sum()),
                prem=[round(float(x)) for x in R["prem"][(R["lots"] > 0) & (U.span != "")]],
                adelta=[None if not np.isfinite(x) else round(float(x), 3)
                        for x in R["adelta"][(R["lots"] > 0) & (U.span != "")]])
        print(sid, {r: (res[sid][r]["T1T3"]["trades"], res[sid][r]["T1T3"]["win"], res[sid][r]["T1T3"]["net"],
                        res[sid][r]["p_vs_s0"]) for r in RULES}, flush=True)
    # parity: S0 of the three strategies equals R212 final's sources
    lf = extra["liq"]
    par = dict(LIQK75_S0_T1T3=(res["LIQK75"]["S0"]["T1T3"]["trades"], res["LIQK75"]["S0"]["T1T3"]["net"]),
               LIQK75_C_row=(int(((lf["c_lots"] > 0) & np.isfinite(lf["c_net"]) & lf["sc"]).sum()),
                             round(float(np.nansum(np.where((lf["c_lots"] > 0) & lf["sc"], lf["c_net"], 0.0))))),
               R51T_S0_vs_R202=dict(appx_s2=res["R51T"]["S0"]["whole"]["net"],
                                    r202_r186_s2=round(float(pd.read_parquet(C / "r209/G/trades.parquet").net2.sum()))),
               R72T_S0_vs_R202=dict(appx_s2=res["R72T"]["S0"]["whole"]["net"],
                                    r202_r186_s2=round(float(pd.read_parquet(C / "r211/G/trades.parquet").net2.sum()))),
               LIQT_S0_vs_R202=dict(appx_s2=res["LIQT"]["S0"]["whole"]["net"],
                                    r202_r186_s2=round(float(pd.read_parquet(C / "r213/G/trades.parquet").net2.sum()))))
    assert par["LIQK75_S0_T1T3"] == par["LIQK75_C_row"] == (591, 196136), par
    # BH over every variant tried (7 rules x 6 rows)
    keys = [(sid, r) for sid in STRATS for r in VARIANTS]
    q = RB.bh([res[s][r]["p_vs_s0"] for s, r in keys])
    for (s, r), qq in zip(keys, q):
        res[s][r]["q_bh"] = round(float(qq), 4)
    # the goal, neighbours, twins
    for sid in STRATS:
        for r in VARIANTS:
            x = res[sid][r]
            x["meets_goal"] = bool(all(x["goal_blocks"].values()) and x["q_bh"] < 0.05)
        nb = [res[sid][r]["T1T3"]["net"] > res[sid]["S0"]["T1T3"]["net"] for r in ("S1", "S1v", "S1w3", "S1w7")]
        res[sid]["S1"]["neighbours_beat_s0"] = dict(zip(("S1", "S1v", "S1w3", "S1w7"), nb))
        res[sid]["S1"]["twins"] = twins(strats[sid], reals[sid]["S1"])
        print("twins", sid, res[sid]["S1"]["twins"], flush=True)
    # the best rule per strategy (PREREG): meets the goal with the highest T1 - T3 net, else the highest T1 - T3 net
    best, best_note = {}, {}
    for sid in ("R51V3", "R72C", "LIQK75"):
        ok = [r for r in VARIANTS if res[sid][r]["meets_goal"]]
        pool = ok or list(VARIANTS)
        best[sid] = max(pool, key=lambda r: res[sid][r]["T1T3"]["net"])
        best_note[sid] = "meets the goal" if ok else "did not meet the goal (highest T1 - T3 net at 2x)"
    phones = two_phones(strats, best, reals)
    look = {u: scramble(U) for u, U in unis.items()}
    cov = {u: coverage(U) for u, U in unis.items()}
    ivchk = {u: json.loads((D.OUT / f"sel_{u}_ivcheck.json").read_text()) for u in unis}
    chain_meta = {u: json.loads((D.OUT / f"chain_{u}.json").read_text()) for u in unis}
    pxpar = {f.stem: json.loads(f.read_text()) for f in sorted(D.OUT.glob("px_*_parity.json")) if "u_" not in f.stem}
    doc = dict(study="R214: strike by delta among the most liquid options (research only)", written="2 Dec 2026",
               boss=("for the 3 strategies, from the options chain, from top 3 options, we should buy only the options whose "
                     "delta is more, then what will be the results, and provide me with visual presentation"),
               prereg="research/hunt/r214_delta_strike/PREREG.md",
               spans={n: f"{a} - {b}" for n, a, b in SPANS}, rules=list(RULES),
               strategies={k: v[0] for k, v in STRATS.items()}, results=res, parity=par, price_parity=pxpar,
               best=best, best_note=best_note, phones=phones, lookahead=look, coverage=cov, iv_check=ivchk,
               chain_meta=chain_meta, bh_rows=len(keys))
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))
    (RES / "calendar.json").write_text(json.dumps(dict(cal=cal, picks=picks), default=str))
    return doc


# ================================================================================================ unseen (read once)
UNSEEN_STRATS = {"R51V3": ("R51u", "V3"), "R72C": ("R72u", "L1590"), "LIQK75": ("LIQu", "K75")}
YEARS = ((2021, date(2021, 8, 1), date(2021, 12, 31)), (2022, date(2022, 1, 1), date(2022, 12, 31)),
         (2023, date(2023, 1, 1), date(2023, 12, 31)), (2024, date(2024, 1, 1), date(2024, 11, 19)))


def unseen():
    doc = json.loads((RES / "results.json").read_text())
    frozen = doc["best"]
    out = dict(read_at=D.FLAG.read_text().strip(), frozen_best=frozen,
               note=("exit-only versions: R51 V3 with its breadth15 >= 4 keep (R210's rows); R72 the combo's exit at 1 lot "
                     "(no gate or sizing); Liquidity K75's exit at 1 lot, not re-walked (no gate or skip)"), rows={})
    for sid, (u, key) in UNSEEN_STRATS.items():
        U = Uni(u)
        o = {}
        R0 = None
        for rule in RULES:
            pos, why = U.picks(rule, key)
            x2 = U.get(key, "s2", 1, "net", pos)
            x1 = U.get(key, "1x", 1, "net", pos)
            t = np.isfinite(x2)
            if rule == "S0":
                R0 = (x2, t)
            r = {}
            for y, a, b in YEARS:
                m = t & np.array([a <= d <= b for d in U.days])
                st = RB.stats(x2[m], U.days[m])
                r[str(y)] = dict(trades=st["trades"], win=st["win"], net=st["net"], net_1x=round(float(np.nansum(x1[m]))),
                                 max_dd=st["max_dd"], payoff=payoff(x2[m]))
            st = RB.stats(x2[t], U.days[t])
            prem = U.get(key, "s2", 1, "real_e", pos) * U.qty
            r["pooled"] = dict(trades=st["trades"], win=st["win"], net=st["net"], max_dd=st["max_dd"], payoff=payoff(x2[t]),
                               worst_month=st["worst_month"], prem_mean=round(float(np.nanmean(prem[t]))),
                               adelta_mean=round(float(np.nanmean(U.sel["adelta"][U.rows, pos][t])), 3))
            dl = sorted(set(U.days[t]) | set(U.days[R0[1]]))
            a_ = RB.day_pnl(x2[t], U.days[t]).reindex(dl).fillna(0.0).to_numpy()
            b_ = RB.day_pnl(R0[0][R0[1]], U.days[R0[1]]).reindex(dl).fillna(0.0).to_numpy()
            diff = a_ - b_
            r["p_vs_s0"] = 1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)
            r["fallback"] = {k or "own_pick": int(v) for k, v in Counter(why[t]).items()}
            r["beats_s0_every_year"] = None if rule == "S0" else all(
                r[str(y)]["net"] > o["S0"][str(y)]["net"] and (r[str(y)]["win"] or 0) >= (o["S0"][str(y)]["win"] or 0)
                for y, *_ in YEARS if o["S0"][str(y)]["trades"])
            o[rule] = r
        out["rows"][sid] = o
        out.setdefault("coverage", {})[u] = coverage(U)
        out.setdefault("price_parity", {})[u] = {f.stem: json.loads(f.read_text())
                                                 for f in D.OUT.glob(f"px_{u}_*_parity.json")}
        print(sid, {r: (o[r]["pooled"]["trades"], o[r]["pooled"]["win"], o[r]["pooled"]["net"]) for r in RULES}, flush=True)
    (RES / "unseen.json").write_text(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "run":
        run()
    elif a == "flag":
        RES.mkdir(exist_ok=True)
        if not D.FLAG.exists():
            D.FLAG.write_text(datetime.now(timezone.utc).isoformat() + "\n")
        print(D.FLAG.read_text())
    elif a == "unseen":
        if not D.FLAG.exists():
            sys.exit("flag first")
        if (RES / "unseen.json").exists():
            sys.exit("unseen already read once (results/unseen.json)")
        unseen()
    else:
        sys.exit(__doc__)
