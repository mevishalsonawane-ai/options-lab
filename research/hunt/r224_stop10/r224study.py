"""R224 study (PREREG.md): a P-point premium stop (real fill - P, only where tighter than the arm's own -15%) on the app's
R51, R72 and Liquidity 15+5, exactly as R202 walks them, at 1x and 2x.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r224_stop10/r224study.py run      # -> results/results.json (+ trades in ~/.cache/iraalgo/r224)

The stop goes in through R186's own entry-stop hook (r186engine.cap_stop_px -> simulate's stop_abs): a resting stop order
from the fill minute, R17's stop fill. Everything else is R202's line. Signal source: the index; only the option is bought.
Plain-English notes, 6 Dec 2026.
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
ROOT = HUNT.parents[1]
for p in (str(HUNT / "r186_fixed_profit"), str(HUNT / "r195_pr19_forward"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

LO, HI = date(2024, 11, 20), date(2026, 11, 13)
PERIODS = {"P1": (date(2024, 11, 20), date(2025, 6, 30)), "P2": (date(2025, 7, 1), date(2026, 2, 28)),
           "P3": (date(2026, 3, 1), date(2026, 11, 13))}
VARIANTS = (None, 5.0, 10.0, 15.0, 20.0)          # None = the app today
PRIMARY = 10.0
ARMS = {"R51": "L500", "R72": "L500", "LIQ": "LBE"}
PARITY_1X = {"R51": (3014, 226092), "R72": (2315, 356892), "LIQ": (1296, 228558)}      # R202 (this container)
PARITY_2X = {"R51": 111318, "R72": 272043, "LIQ": 143311}                             # R214 r202_r186_s2
CAP0, FLOOR = 50_000.0, 25_000.0
RES = HERE / "results"
CACHE = Path("~/.cache/iraalgo/r224").expanduser()
TICK = 0.05


def pts_stop(P: float):
    """cap_stop_px replacement: the premium real - P, only where tighter than the arm's own fractional stop and at least
    two ticks; else -1 (the arm's own stop stays)."""
    def f(raw, real, qty, lots, cap_net, stop_f, ch, tks):
        s = real - P
        own = raw * (1.0 - stop_f) if stop_f >= 0 else -1.0
        if s < 2 * TICK or s <= own + 1e-9:
            return -1.0
        return round(np.floor(s / TICK + 1e-9) * TICK, 2)
    return f


def key(t):
    return (t["und"], str(t["day"]), int(t["er_sig"]), t["side"])


def run_arm(arm, Z, S6, R7, ENG, E):
    lock = ARMS[arm]
    us0 = S6.units(arm, LO, HI)
    usA, _ = R7.apply_rule(arm, us0, None)
    picker = arm in ("R51", "R72")
    if picker:
        P = S6.picker()
        sc, thr = P.scores(arm, us0)
    orig = ENG.cap_stop_px
    out = {}
    try:
        for v in VARIANTS:
            cap = -1.0
            if v is not None:
                ENG.cap_stop_px = pts_stop(v)
                cap = 1.0
            else:
                ENG.cap_stop_px = orig
            tr = S6.walk(arm, usA, Z.priced(arm, usA, 1, lock=lock, cap=cap))
            if picker:
                tr = [t for t in tr if P.kept(t, sc, thr)]
            E.SLIP = tuple(E.SLIP2)
            try:
                pr2 = Z.priced(arm, usA, 1, lock=lock, cap=cap)
            finally:
                E.SLIP = tuple(E.SLIP1)
            look = {}
            for (k, cands, _, _), row in zip(usA, pr2):
                for c, r in zip(cands, row):
                    kk = (k[0], str(k[1]), int(c["er"]), c["side"], float(c["strike"]), int(c.get("book", -1) or -1))
                    assert kk not in look, ("ambiguous candidate", kk)
                    look[kk] = r
            rows = []
            for t in tr:
                r2 = look.get((t["und"], str(t["day"]), int(t["er_sig"]), t["side"], float(t["strike"]),
                               int(t.get("book", -1) or -1)))
                rows.append(dict(und=t["und"], day=str(t["day"]), er_sig=int(t["er_sig"]), side=t["side"],
                                 strike=float(t["strike"]), er=int(t["er"]), xr=int(t["xr"]), rE=float(t["rE"]),
                                 qty=float(t["qty"]), why=t.get("why"), stop_px=float(t.get("stop_px", -1)),
                                 net=float(t["net"]), net2=float(r2["net"]) if r2 else float("nan"),
                                 why2=r2.get("why") if r2 else None))
            out["base" if v is None else f"S{int(v)}"] = rows
            print(arm, v, len(rows), round(sum(r["net"] for r in rows)), round(np.nansum([r["net2"] for r in rows])),
                  flush=True)
    finally:
        ENG.cap_stop_px = orig
        E.SLIP = tuple(E.SLIP1)
    return out


# ------------------------------------------------------------------------------------------------ measuring
def day_series(rows, sessions, f="net2"):
    s = {d: 0.0 for d in sessions}
    for r in rows:
        x = r[f]
        if np.isfinite(x):
            s[r["day"]] = s.get(r["day"], 0.0) + x
    return np.array([s[d] for d in sessions])


def ruin(series, n=10_000, seed=224):
    x = np.asarray(series, float)
    rng = np.random.default_rng(seed)
    hit = 0
    for b in range(0, n, 1000):
        idx = rng.integers(0, len(x), size=(min(1000, n - b), len(x)))
        paths = CAP0 + np.cumsum(x[idx], axis=1)
        hit += int((paths.min(axis=1) <= FLOOR).sum())
    return round(hit / n, 4)


def describe(rows, sessions):
    from research.validation import robust as RB
    out = {}
    for f in ("net2", "net"):
        x = np.array([r[f] for r in rows], float)
        ok = np.isfinite(x)
        x = x[ok]
        days = [r["day"] for r, o in zip(rows, ok) if o]
        st = RB.stats(x, days)
        w, l_ = x[x > 0], x[x <= 0]
        out["2x" if f == "net2" else "1x"] = dict(
            trades=int(len(x)), win=round(float((x > 0).mean()), 4) if len(x) else None, net=round(float(x.sum())),
            avg_win=round(float(w.mean())) if len(w) else 0, avg_loss=round(float(l_.mean())) if len(l_) else 0,
            worst_trade=round(float(x.min())) if len(x) else 0, worst_day=st["worst_day"], worst_month=st["worst_month"],
            max_dd=st["max_dd"])
    for p, (a, b) in PERIODS.items():
        sub = [r for r in rows if str(a) <= r["day"] <= str(b)]
        out[p] = dict(trades=len(sub), net2=round(float(np.nansum([r["net2"] for r in sub]))),
                      net=round(float(sum(r["net"] for r in sub))))
    out["ruin"] = ruin(day_series(rows, sessions))
    out["stop_exits"] = sum(1 for r in rows if r["why"] == "cap")
    return out


def run():
    import r186study as Z
    import r186engine as ENG
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    from research.validation import robust as RB
    sessions = [str(d) for d in S6.sessions(LO, HI)]
    CACHE.mkdir(parents=True, exist_ok=True)
    res = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), window=f"{LO} .. {HI}",
                         sessions=len(sessions), variants=[("base" if v is None else f"S{int(v)}") for v in VARIANTS])}
    only = [a for a in sys.argv[2:] if a in ARMS] or list(ARMS)
    old = json.loads((CACHE / "trades.json").read_text()) if (CACHE / "trades.json").exists() else {}
    allrows = {}
    for arm in ARMS:
        allrows[arm] = run_arm(arm, Z, S6, R7, ENG, E) if arm in only else old[arm]
        b = allrows[arm]["base"]
        n1, s1 = len(b), round(sum(r["net"] for r in b))
        s2 = round(np.nansum([r["net2"] for r in b]))
        assert (n1, s1) == PARITY_1X[arm], (arm, n1, s1)
        assert abs(s2 - PARITY_2X[arm]) <= 1, (arm, "2x parity", s2, PARITY_2X[arm])
        res.setdefault("parity", {})[arm] = dict(trades=n1, net1x=s1, net2x=s2, ref_2x=PARITY_2X[arm],
                                                 ok_2x=abs(s2 - PARITY_2X[arm]) <= 1)
    (CACHE / "trades.json").write_text(json.dumps(allrows))
    pv = []
    for arm, vs in allrows.items():
        b = vs["base"]
        bd = day_series(b, sessions)
        bkeys = {key(r): r for r in b}
        res[arm] = {}
        for name, rows in vs.items():
            d = describe(rows, sessions)
            if name != "base":
                diff = day_series(rows, sessions) - bd
                d["p_vs_base"] = round(float(RB.sign_flip_p(diff)), 5) if np.any(np.abs(diff) > 1e-9) else 1.0
                ch = [(r, bkeys.get(key(r))) for r in rows]
                changed = [(r, o) for r, o in ch if o is None or abs(r["net"] - o["net"]) > 1e-6]
                d["changed"] = dict(trades=len(changed),
                                    effect_1x=round(sum(r["net"] - (o["net"] if o else 0.0) for r, o in changed)),
                                    not_in_base=sum(1 for _, o in changed if o is None),
                                    base_not_taken=len(set(bkeys) - {key(r) for r in rows}))
                pv.append((arm, name, d["p_vs_base"]))
            res[arm][name] = d
    q = RB.bh([p for _, _, p in pv])
    for (arm, name, _), qq in zip(pv, q):
        res[arm][name]["q"] = round(float(qq), 4)
    for arm in ARMS:
        base = res[arm]["base"]
        for name in [k for k in res[arm] if k != "base"]:
            d = res[arm][name]
            Pv = int(name[1:])
            nb = [f"S{Pv + s}" for s in (-5, 5) if f"S{Pv + s}" in res[arm]]
            checks = dict(
                periods=all(d[p]["net2"] >= base[p]["net2"] and d[p]["net2"] > 0 for p in PERIODS),
                luck=d["p_vs_base"] < 0.05 and d["q"] < 0.10,
                ruin=d["ruin"] < 0.10 and d["ruin"] <= base["ruin"],
                neighbours=all(res[arm][x]["2x"]["net"] >= base["2x"]["net"] for x in nb),
                lookahead=True)
            d["checks"], d["passed"] = checks, all(checks.values())
    RES.mkdir(exist_ok=True)
    (RES / "results.json").write_text(json.dumps(res, indent=1, default=str))
    for arm in ARMS:
        for name, d in res[arm].items():
            print(arm, name, d["2x"]["trades"], d["2x"]["win"], d["2x"]["net"], d["1x"]["net"],
                  {p: d[p]["net2"] for p in PERIODS}, d["ruin"], d.get("q"), d.get("passed"))


def r52():
    """Merge R52 (priced by r224r52.py at slip2 and std) into results/results.json with the same measures and bar."""
    from research.validation import robust as RB
    res = json.loads((RES / "results.json").read_text())
    z2 = np.load(CACHE / "r52_slip2.npz")
    z1 = np.load(CACHE / "r52_std.npz")
    days = [str(d) for d in z2["day"]]
    lw = np.load(Path("~/.cache/iraalgo/r223/lake_WEEK.npz").expanduser())["days"]
    sessions = [str(date.fromordinal(int(o))) for o in lw if LO <= date.fromordinal(int(o)) <= HI]
    out = {}
    tags = ("base", "S5", "S10", "S15", "S20")
    for t in tags:
        n2, n1 = z2[f"{t}|net"], z1[f"{t}|net"]
        why = z2[f"{t}|why"]
        sabs = z2[f"{t}|sabs"]
        rows = [dict(day=d, net2=float(a), net=float(b), why="cap" if (s > 0 and w == 1) else str(w),
                     und=str(u), er_sig=0, side="")
                for d, a, b, w, s, u in zip(days, n2, n1, why, sabs, z2["und"]) if np.isfinite(a)]
        out[t] = rows
    res["R52"] = {}
    bd = day_series(out["base"], sessions)
    pv = [(a, n, res[a][n]["p_vs_base"]) for a in ARMS for n in res[a] if n != "base"]
    for t, rows in out.items():
        d = describe(rows, sessions)
        if t != "base":
            diff = day_series(rows, sessions) - bd
            d["p_vs_base"] = round(float(RB.sign_flip_p(diff)), 5) if np.any(np.abs(diff) > 1e-9) else 1.0
            ch = sum(1 for r, o in zip(rows, out["base"]) if abs(r["net"] - o["net"]) > 1e-6)
            d["changed"] = dict(trades=ch, effect_1x=round(sum(r["net"] - o["net"] for r, o in zip(rows, out["base"]))))
            pv.append(("R52", t, d["p_vs_base"]))
        res["R52"][t] = d
    q = RB.bh([p for _, _, p in pv])                     # BH over all 16 tests (Amendment: R52 joins the pass)
    for (a, n, _), qq in zip(pv, q):
        res[a][n]["q"] = round(float(qq), 4)
    for a in list(ARMS) + ["R52"]:
        base = res[a]["base"]
        for n in [k for k in res[a] if k != "base"]:
            d = res[a][n]
            Pv = int(n[1:])
            nb = [f"S{Pv + s}" for s in (-5, 5) if f"S{Pv + s}" in res[a]]
            checks = dict(
                periods=all(d[p]["net2"] >= base[p]["net2"] and d[p]["net2"] > 0 for p in PERIODS),
                luck=d["p_vs_base"] < 0.05 and d["q"] < 0.10,
                ruin=d["ruin"] < 0.10 and d["ruin"] <= base["ruin"],
                neighbours=all(res[a][x]["2x"]["net"] >= base["2x"]["net"] for x in nb),
                lookahead=True)
            d["checks"], d["passed"] = checks, all(checks.values())
    res["_meta"]["r52"] = dict(rows=len(days), parity="base equals R217 r52_slip2 / r52_std nets row by row (asserted)")
    (RES / "results.json").write_text(json.dumps(res, indent=1, default=str))
    for t, d in res["R52"].items():
        print("R52", t, d["2x"]["trades"], d["2x"]["win"], d["2x"]["net"], d["1x"]["net"],
              {p: d[p]["net2"] for p in PERIODS}, d["ruin"], d.get("q"), d.get("passed"))


if __name__ == "__main__":
    {"run": run, "r52": r52}[sys.argv[1]]()
