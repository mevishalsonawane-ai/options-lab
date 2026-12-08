"""R217 study (PREREG.md): "sell the trade if it is in loss for more than 3 minutes" on Boss's four strategies (R51 V3, R72
combo, Liquidity K75, R52 step lock), each as built against the same rule plus the loss exit (L3, neighbours L2 / L5 / L10,
and N3 with "in loss" = net after charges < 0); the eight tests; the unseen years (read once).

    OMP_NUM_THREADS=1 python3 research/hunt/r217_loss_3min_exit/r217r52.py r207|slip2|std   # R52's prices, once each
    python3 research/hunt/r217_loss_3min_exit/r217study.py run       # main window -> results/results.json
    python3 research/hunt/r217_loss_3min_exit/r217study.py flag      # results/UNSEEN_READ (UTC), after `run`
    python3 research/hunt/r217_loss_3min_exit/r217study.py unseen    # -> results/unseen.json (read once), the final goal
    python3 research/hunt/r217_loss_3min_exit/visual/r217html.py     # -> visual/r217.html

Prices: R214's S0 (1-ITM) arrays for R51 / R72 / Liquidity (E's engines, 2x = R186 SLIP2, 1x = SLIP1, dated charges, whole
lots) and R207's engine for R52 (r217r52.py). The loss exit is r217exit.overlay on the bought contract's own minutes.
Signal source: the index (each strategy's own entry, unchanged); the new exit reads only the option's premium against its
own fill. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
R214 = HUNT / "r214_delta_strike"
R215 = HUNT / "r215_bb_squeeze"
for p in (HERE, R214, ROOT, HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r214study as S14  # noqa: E402
import r214data as D14  # noqa: E402
import r217exit as X  # noqa: E402
from research.validation import robust as RB  # noqa: E402

C = Path("~/.cache/iraalgo").expanduser()
RES = HERE / "results"
FLAG = RES / "UNSEEN_READ"
BLOCKS = ("T1", "T2", "T3")
SPAN_NAMES = ("pre", "T1", "T2", "T3")
SIDS = ("R51V3", "R72C", "LIQK75", "R52")
LABEL = {"R51V3": "R51 V3 (lock 1000/500, -30%, 45 min, breadth15 >= 4, 1 lot)",
         "R72C": "R72 combo (f_ret5 gate, lock 1500/1000, 90 min, 2/1 lots)",
         "LIQK75": "Liquidity K75 (fk gate, LR skip, lock 750/250, 30 min, 1 lot, re-walked)",
         "R52": "R52 step lock (-30%, lock 1000/500, 90 min, 1 lot)"}
UNI = {"R51V3": ("R51", "V3", (1,)), "R72C": ("R72", "L1590", (1, 2)), "LIQK75": ("LIQ", "K75", (1,))}
VNAMES = list(X.VARIANTS)
N_TWINS, TWIN_SEED = 200, 217
Q_MAX = 0.10
R215_NONE = {"R51V3": (1349, 297102), "R72C": (1298, 1358343), "LIQK75": (591, 196136)}


# ================================================================================================ the strategies
class Book:
    """One strategy x variant, realised: per row lots, nets at 2x / 1x, days, spans, the cut flags."""

    def __init__(self, sid, lots, net_s2, net_1x, days, span, cut_s2, cut_1x, xr_s2, ef_s2):
        self.sid, self.lots, self.net_s2, self.net_1x = sid, lots, net_s2, net_1x
        self.days, self.span, self.cut_s2, self.cut_1x = days, span, cut_s2, cut_1x
        self.xr_s2, self.ef_s2 = xr_s2, ef_s2

    def taken(self, mask=None):
        t = self.lots > 0
        return t if mask is None else t & mask


def _override(U, key, ks, pos0, ov):
    """A copy of the universe whose S0 net / xr are the variant's (ov[(cost, k)] = overlay result)."""
    U2 = copy.copy(U)
    U2.px = dict(U.px)
    for (c, k), o in ov.items():
        for f in ("net", "xr"):
            a = U.px[f"{key}|{c}|{k}|{f}"].copy()
            a[U.rows, pos0] = o[f]
            U2.px[f"{key}|{c}|{k}|{f}"] = a
    return U2


class R214Strat:
    """R51 V3, R72 combo or Liquidity K75 on R214's S0 rows and prices."""

    def __init__(self, sid, extra):
        self.sid = sid
        u, self.key, self.ks = UNI[sid]
        self.U = S14.Uni(u)
        self.extra = extra
        self.pos0, _ = self.U.picks("S0", self.key)
        P = D14.load(u)["P"]
        self.P = np.ascontiguousarray(P[self.U.rows, self.pos0].astype(np.float64))     # (n, 5, 375) the bought contract
        self.bse = np.isin(self.U.und, D14.BSE)

    def leg(self, c, k, f):
        return self.U.get(self.key, c, k, f, self.pos0)

    def overlays(self, variant):
        out = {}
        for c in ("s2", "1x"):
            for k in self.ks:
                out[(c, k)] = X.overlay(self.P, self.leg(c, k, "ef"), self.leg(c, k, "xr"), self.leg(c, k, "real_e"),
                                        self.leg(c, k, "net"), self.U.qty * k, self.U.dn, self.bse, c, variant)
        return out

    def book(self, variant=None) -> Book:
        U = self.U
        ov = self.overlays(variant) if variant else {}
        U2 = _override(U, self.key, self.ks, self.pos0, ov) if variant else U
        R = S14.Strat(self.sid, U2, self.extra).realise(self.pos0)
        lots = R["lots"]
        cut = {}
        for c in ("s2", "1x"):
            m = np.zeros(U.n, bool)
            if variant:
                for k in self.ks:
                    m |= (lots == k) & ov[(c, k)]["cut"]
            cut[c] = m
        xr = np.full(U.n, -1)
        ef = np.full(U.n, -1)
        for k in self.ks:
            s = lots == k
            xr[s] = (ov[("s2", k)]["xr"] if variant else self.leg("s2", k, "xr"))[s]
            ef[s] = self.leg("s2", k, "ef")[s]
        span = np.where(U.span == "", "", U.span)
        return Book(self.sid, lots, R["net_s2"], R["net_1x"], U.days, span, cut["s2"], cut["1x"], xr, ef)

    def legs_for_twins(self, B0: Book):
        """Per taken baseline row: (P, ef, xr, real_e, qty, dn, bse) at 2x at its own lots."""
        n = self.U.n
        ef, xr, re_, q = np.full(n, -1), np.full(n, -1), np.full(n, np.nan), np.full(n, np.nan)
        for k in self.ks:
            s = B0.lots == k
            ef[s], xr[s] = self.leg("s2", k, "ef")[s], self.leg("s2", k, "xr")[s]
            re_[s], q[s] = self.leg("s2", k, "real_e")[s], (self.U.qty * k)[s]
        return self.P, ef, xr, re_, q, self.U.dn, self.bse


class R52Strat:
    """R52 step lock on R207's rows, priced by r217r52.py."""

    sid = "R52"

    def __init__(self):
        import r207data as D
        z2, z1 = np.load(C / "r217/r52_slip2.npz"), np.load(C / "r217/r52_std.npz")
        self.z = {"s2": {k: z2[k] for k in z2.files}, "1x": {k: z1[k] for k in z1.files}}
        df, P = D.load(with_paths=True)
        assert (np.array([str(d) for d in df.day.values]) == self.z["s2"]["day"]).all()
        self.P = np.ascontiguousarray(P[1], dtype=np.float64)
        self.days = np.array(list(df.day.values))
        self.qty, self.bse = df.qty.values.astype(float), df.bse.values.astype(bool)
        import r206sim as S6
        self.dn = S6.dn_of(self.days)
        blk = df.block.values.astype(str)
        self.span = np.where(blk == "", "pre", blk)
        self.n = len(df)

    def book(self, variant=None) -> Book:
        nets, cuts, xrs = {}, {}, {}
        for c in ("s2", "1x"):
            z = self.z[c]
            if variant:
                o = X.overlay(self.P, z["ef"], z["xr"], z["real_e"], z["net"], self.qty, self.dn, self.bse, c, variant)
                nets[c], cuts[c], xrs[c] = o["net"], o["cut"], o["xr"]
            else:
                nets[c], cuts[c], xrs[c] = z["net"], np.zeros(self.n, bool), z["xr"]
        lots = np.isfinite(nets["s2"]).astype(int)
        return Book("R52", lots, np.where(lots > 0, nets["s2"], 0.0), np.where(lots > 0, np.nan_to_num(nets["1x"]), 0.0),
                    self.days, self.span, cuts["s2"] & (lots > 0), cuts["1x"] & (lots > 0), xrs["s2"], self.z["s2"]["ef"])

    def legs_for_twins(self, B0: Book):
        z = self.z["s2"]
        return self.P, z["ef"], z["xr"], z["real_e"], self.qty, self.dn, self.bse


# ================================================================================================ measuring
def span_stats(B: Book, mask) -> dict:
    t = B.taken(mask)
    out = {}
    for c, x in (("2x", B.net_s2[t]), ("1x", B.net_1x[t])):
        st = RB.stats(x, B.days[t])
        out[c] = dict(trades=st["trades"], win=st["win"], net=st["net"], avg=round(float(x.mean())) if len(x) else None,
                      worst_trade=round(float(x.min())) if len(x) else None, best_trade=round(float(x.max())) if len(x) else None,
                      worst_month=st["worst_month"], worst_day=st["worst_day"], max_dd=st["max_dd"], pf=st["pf"])
    out["cut"] = int((t & B.cut_s2).sum())
    out["cut_1x"] = int((t & B.cut_1x).sum())
    return out


def measure(B: Book, B0: Book | None = None) -> dict:
    out = {s: span_stats(B, B.span == s) for s in SPAN_NAMES if (B.span == s).any()}
    t13 = np.isin(B.span, BLOCKS)
    out["T1T3"] = span_stats(B, t13)
    if B0 is not None:
        both = B.taken(t13) & B0.taken(t13)
        cut = both & B.cut_s2
        out["cut_detail"] = dict(cut=int(cut.sum()), of=int(both.sum()),
                                 share=round(float(cut.sum() / max(1, both.sum())), 4),
                                 cut_were_winners=int((cut & (B0.net_s2 > 0)).sum()),
                                 cut_were_losers=int((cut & (B0.net_s2 <= 0)).sum()),
                                 cut_net_before=round(float(B0.net_s2[cut].sum())), cut_net_after=round(float(B.net_s2[cut].sum())),
                                 hold_minutes_p50=float(np.median(B.xr_s2[cut] - B.ef_s2[cut])) if cut.any() else None,
                                 new_trades=int((B.taken(t13) & ~B0.taken(t13)).sum()),
                                 dropped_trades=int((B0.taken(t13) & ~B.taken(t13)).sum()))
    return out


def day_series(B: Book, mask, dl) -> np.ndarray:
    t = B.taken(mask)
    return RB.day_pnl(B.net_s2[t], B.days[t]).reindex(dl).fillna(0.0).to_numpy(float)


def paired_p(B, B0) -> tuple:
    t13 = np.isin(B.span, BLOCKS)
    dl = sorted(set(B.days[B.taken(t13)]) | set(B0.days[B0.taken(t13)]))
    diff = day_series(B, t13, dl) - day_series(B0, t13, dl)
    return (1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)), len(dl)


def mc(B) -> dict:
    t13 = np.isin(B.span, BLOCKS)
    dp = day_series(B, t13, sorted(set(B.days[B.taken(t13)])))
    o = {str(int(s)): RB.mc_days(dp, start_capital=s, floor=s / 2) for s in (50_000.0, 100_000.0)}
    return {k: dict(p_half=v["p_hit_floor"], dd_p95=v["dd_p95"], p_loss=v["p_loss"], final_p50=v["final_p50"]) for k, v in o.items()}


def twins(S, B0: Book, variant: str, seed=TWIN_SEED) -> dict:
    """200 random-exit twins on the baseline's T1 - T3 trades: per block, as many trades cut as the variant cut, each at the
    same holding minute h as a real cut (sold at the open of fill + h), on a trade drawn at random from the block's trades
    still open at the close of fill + h - 1. The real figure is the variant applied to the same baseline trades (Liquidity:
    no re-walk)."""
    P, ef, xr, re_, q, dn, bse = S.legs_for_twins(B0)
    t13 = B0.taken(np.isin(B0.span, BLOCKS))
    rows = np.flatnonzero(t13)
    n_min, kind = X.VARIANTS[variant]
    net0 = B0.net_s2
    o = X.overlay(P[rows], ef[rows], xr[rows], re_[rows], net0[rows], q[rows], dn[rows], bse[rows], "s2", variant)
    h_real = np.where(o["cut"], o["t"] + 1 - ef[rows], -1)
    real = float(net0[rows].sum() + (o["net"][o["cut"]] - net0[rows][o["cut"]]).sum())
    hmax = int(max(1, h_real.max()))
    NA = X.net_if_sold(P, rows, ef, xr, re_, q, dn, bse, "s2", hmax)
    for j in np.flatnonzero(o["cut"]):                              # the matrix reproduces the real cut's net
        assert abs(NA[j, h_real[j]] - o["net"][j]) < 1e-6
    rng = np.random.default_rng(seed)
    blk = B0.span[rows]
    base = float(net0[rows].sum())
    nets = []
    for _ in range(N_TWINS):
        tot = base
        for b in BLOCKS:
            inb = np.flatnonzero(blk == b)
            hs = h_real[inb][h_real[inb] > 0]
            used = np.zeros(len(rows), bool)
            for h in rng.permutation(hs):
                cand = inb[np.isfinite(NA[inb, h]) & ~used[inb]]
                if not len(cand):
                    continue
                j = rng.choice(cand)
                used[j] = True
                tot += NA[j, h] - net0[rows][j]
        nets.append(tot)
    return dict(n=N_TWINS, cut=int(o["cut"].sum()), real_net=round(real), baseline=round(base),
                twin_net_p5=round(float(np.percentile(nets, 5))), twin_net_p50=round(float(np.median(nets))),
                twin_net_p95=round(float(np.percentile(nets, 95))), p_net=round(RB.twin_p(real, nets), 4))


def lookahead(S, B0: Book, n=200, seed=7) -> dict:
    """robust.scramble_guard on L3's trigger: the option's minutes after the trigger minute t replaced by noise must not
    change t; the sale is at t + 1 (after the decision)."""
    P, ef, xr, re_, q, dn, bse = S.legs_for_twins(B0)
    rows = np.flatnonzero(B0.taken(np.isin(B0.span, ("pre",) + BLOCKS)))
    o = X.overlay(P[rows], ef[rows], xr[rows], re_[rows], B0.net_s2[rows], q[rows], dn[rows], bse[rows], "s2", X.PRIMARY)
    cut = rows[o["cut"]]
    tt = o["t"][o["cut"]]
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(cut), size=min(n, len(cut)), replace=False)
    bad = 0
    for j in pick:
        i, t = int(cut[j]), int(tt[j])
        raw = float(P[i, 0, ef[i]])

        def fn(c, _t, i=i, raw=raw):
            return X.trigger_minute(c, int(ef[i]), int(xr[i]), raw, float(re_[i]), 3)
        assert fn(P[i, 3].copy(), t) == t
        if not RB.scramble_guard(fn, P[i, 3].copy(), t):
            bad += 1
    return dict(rows=int(len(pick)), changed=bad, sale_after_decision=True)


def disaster_hits(S, B0: Book) -> dict:
    """Baseline trades whose option low reached 20% of the raw fill while open (the -80% stop would have acted)."""
    P, ef, xr, *_ = S.legs_for_twins(B0)
    rows = np.flatnonzero(B0.taken())
    hits = 0
    for i in rows:
        lo = np.nanmin(P[i, 2, ef[i]:xr[i] + 1]) if xr[i] >= ef[i] else np.nan
        if lo == lo and lo <= 0.2 * P[i, 0, ef[i]]:
            hits += 1
    return dict(trades=int(len(rows)), reached_minus80=hits)


def cal(B: Book) -> dict:
    t = B.taken(B.span != "")
    out = {}
    for d, x in zip(B.days[t], B.net_s2[t]):
        a = out.setdefault(str(d), [0.0, 0])
        a[0] += float(x)
        a[1] += 1
    return {k: [round(v[0]), v[1]] for k, v in sorted(out.items())}


# ================================================================================================ run
def strategies():
    extra = dict(liq=S14.liq_frame(), r72=S14.r72_frame())
    return {sid: (R214Strat(sid, extra) if sid != "R52" else R52Strat()) for sid in SIDS}


def run():
    strats = strategies()
    res, cals, books0 = {}, {}, {}
    r215 = json.loads((R215 / "results/results.json").read_text())["results"]
    for sid, S in strats.items():
        B0 = S.book(None)
        books0[sid] = B0
        m0 = measure(B0)
        if sid in R215_NONE:
            for k in ("pre", "T1", "T2", "T3", "T1T3"):
                if k not in r215[sid]["none"] or (k == "pre" and r215[sid]["none"][k]["trades"] == 0):
                    continue
                ref = r215[sid]["none"][k]
                got = m0.get(k, {"2x": dict(trades=0, net=0), "1x": dict(net=0)})
                assert (got["2x"]["trades"], got["2x"]["net"], got["1x"]["net"]) == (ref["trades"], ref["net"], ref["net_1x"]), (sid, k)
            assert (m0["T1T3"]["2x"]["trades"], m0["T1T3"]["2x"]["net"]) == R215_NONE[sid]
        res[sid] = {"baseline": m0 | dict(mc=mc(B0), disaster_stop=disaster_hits(S, B0))}
        cals[sid] = {"baseline": cal(B0)}
        for v in VNAMES:
            B = S.book(v)
            x = measure(B, B0)
            x["p_vs_baseline"], x["diff_days"] = paired_p(B, B0)
            x["mc"] = mc(B)
            x["goal_2x"] = {b: bool(x[b]["2x"]["net"] >= m0[b]["2x"]["net"]) for b in BLOCKS}
            x["goal_1x"] = {b: bool(x[b]["1x"]["net"] >= m0[b]["1x"]["net"]) for b in BLOCKS}
            x["dd_not_higher"] = bool(x["T1T3"]["2x"]["max_dd"] <= m0["T1T3"]["2x"]["max_dd"])
            res[sid][v] = x
            cals[sid][v] = cal(B)
            print(sid, v, x["T1T3"]["2x"]["trades"], x["T1T3"]["2x"]["win"], x["T1T3"]["2x"]["net"], "base",
                  m0["T1T3"]["2x"]["net"], "cut", x["cut_detail"]["cut"], "p", x["p_vs_baseline"], flush=True)
    keys = [(s, v) for s in SIDS for v in VNAMES]
    q = RB.bh([res[s][v]["p_vs_baseline"] for s, v in keys])
    for (s, v), qq in zip(keys, q):
        res[s][v]["q_bh"] = round(float(qq), 4)
    for sid in SIDS:
        base_net = res[sid]["baseline"]["T1T3"]["2x"]["net"]
        nb = {n: bool(res[sid][n]["T1T3"]["2x"]["net"] > base_net) for n in X.NEIGHBOURS}
        for v in VNAMES:
            x = res[sid][v]
            x["twins"] = twins(strats[sid], books0[sid], v)
            if v in (X.PRIMARY, "N3"):
                x["neighbours_beat_baseline"] = nb
                x["goal_in_sample"] = bool(all(x["goal_2x"].values()) and x["dd_not_higher"] and x["q_bh"] <= Q_MAX
                                           and all(nb.values()) and all(x["goal_1x"].values()))
            print("twins", sid, v, x["twins"], flush=True)
        res[sid]["lookahead_L3"] = lookahead(strats[sid], books0[sid])
    doc = dict(study="R217: exit once the option has been in loss for N minutes, on R51 V3, R72 combo, Liquidity K75, R52 step lock"
               " (research only)", written="4 Dec 2026", boss="sell the trade if it is in loss for more than 3 minutes",
               prereg="research/hunt/r217_loss_3min_exit/PREREG.md", labels=LABEL, variants=X.VARIANTS, primary=X.PRIMARY,
               spans={"pre": "20 Nov 2024 - 31 Mar 2025", "T1": "1 Apr - 31 Dec 2025", "T2": "1 Jan - 30 Jun 2026",
                      "T3": "1 Jul - 13 Nov 2026"},
               results=res, bh_rows=len(keys), q_max=Q_MAX,
               parity=dict(r215_none=R215_NONE, r52_r207=json.loads((C / "r217/r52_r207.json").read_text())["t1t3"]))
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))
    (RES / "calendar.json").write_text(json.dumps(cals))
    return doc


# ================================================================================================ unseen (read once)
UNSEEN = {"R51V3": ("R51u", "V3"), "R72C": ("R72u", "L1590"), "LIQK75": ("LIQu", "K75")}


def unseen():
    doc = json.loads((RES / "results.json").read_text())
    r214u = json.loads((R214 / "results/unseen.json").read_text())
    out = dict(read_at=FLAG.read_text().strip(),
               note=("exit-only versions as R214 / R215: R51 V3 with its breadth15 >= 4 keep (R210's rows); R72 the combo's exit "
                     "at 1 lot (no gate or sizing); Liquidity K75's exit at 1 lot, not re-walked, expiry-day trades dropped "
                     "(the rule refuses them) after the parity check; R52 has no unseen rows"), rows={})
    for sid, (u, key) in UNSEEN.items():
        U = S14.Uni(u)
        d = D14.load(u)
        pos0, _ = U.picks("S0", key)
        P = np.ascontiguousarray(d["P"][U.rows, pos0].astype(np.float64))
        bse = np.isin(U.und, D14.BSE)
        leg = {(c, f): U.get(key, c, 1, f, pos0) for c in ("s2", "1x") for f in ("ef", "xr", "real_e", "net")}
        t0 = np.isfinite(leg[("s2", "net")])
        ref = r214u["rows"][sid]["S0"]["pooled"]
        assert (int(t0.sum()), round(float(leg[("s2", "net")][t0].sum()))) == (ref["trades"], ref["net"]), sid
        expiry = d["dn"] == d["exp_dn"]
        t0 = t0 & ~expiry
        yrs = np.array([x.year for x in U.days])
        o = {"expiry_dropped": int((np.isfinite(leg[("s2", "net")]) & expiry).sum())}
        nets = {}
        for name in ["baseline"] + VNAMES:
            if name == "baseline":
                n2, n1, cut = leg[("s2", "net")], leg[("1x", "net")], np.zeros(U.n, bool)
            else:
                a = {c: X.overlay(P, leg[(c, "ef")], leg[(c, "xr")], leg[(c, "real_e")], leg[(c, "net")], U.qty, U.dn, bse,
                                  c, name) for c in ("s2", "1x")}
                n2, n1, cut = a["s2"]["net"], a["1x"]["net"], a["s2"]["cut"]
            nets[name] = n2
            r = {}
            for y in sorted(set(yrs[t0])):
                m = t0 & (yrs == y)
                st = RB.stats(n2[m], U.days[m])
                r[str(y)] = dict(trades=st["trades"], win=st["win"], net=st["net"], net_1x=round(float(np.nansum(n1[m]))),
                                 max_dd=st["max_dd"], worst_trade=round(float(n2[m].min())), cut=int((cut & m).sum()))
            st = RB.stats(n2[t0], U.days[t0])
            st1 = RB.stats(np.nan_to_num(n1[t0]), U.days[t0])
            r["pooled"] = dict(trades=st["trades"], win=st["win"], net=st["net"], avg=round(float(n2[t0].mean())),
                               worst_trade=round(float(n2[t0].min())), worst_month=st["worst_month"], max_dd=st["max_dd"],
                               win_1x=st1["win"], net_1x=st1["net"], worst_trade_1x=round(float(np.nanmin(n1[t0]))),
                               worst_month_1x=st1["worst_month"], max_dd_1x=st1["max_dd"], cut=int((cut & t0).sum()))
            if name != "baseline":
                dl = sorted(set(U.days[t0]))
                a_ = RB.day_pnl(n2[t0], U.days[t0]).reindex(dl).fillna(0.0).to_numpy()
                b_ = RB.day_pnl(nets["baseline"][t0], U.days[t0]).reindex(dl).fillna(0.0).to_numpy()
                diff = a_ - b_
                r["p_vs_baseline"] = 1.0 if not np.any(np.abs(diff) > 1e-9) else round(float(RB.sign_flip_p(diff)), 5)
                r["beats_baseline_pooled"] = bool(r["pooled"]["net"] > o["baseline"]["pooled"]["net"])
            o[name] = r
        out["rows"][sid] = o
        print(sid, {n: (o[n]["pooled"]["trades"], o[n]["pooled"]["win"], o[n]["pooled"]["net"]) for n in ["baseline"] + VNAMES},
              flush=True)
    (RES / "unseen.json").write_text(json.dumps(out, indent=1, default=str))
    final = {}
    for sid in SIDS:
        final[sid] = {}
        for v in (X.PRIMARY, "N3"):
            x = doc["results"][sid][v]
            u_ok = out["rows"][sid][v]["beats_baseline_pooled"] if sid in out["rows"] else None
            x["unseen_beats_baseline"] = u_ok
            x["meets_goal"] = bool(x["goal_in_sample"] and (u_ok is not False))
            final[sid][v] = x["meets_goal"]
    doc["final_goal"] = final
    (RES / "results.json").write_text(json.dumps(doc, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "run":
        run()
    elif a == "flag":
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
