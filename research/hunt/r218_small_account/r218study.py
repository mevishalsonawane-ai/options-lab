"""R218 study (PREREG.md): a small-account search on NIFTY + SENSEX index options at 1 lot.

    python3 research/hunt/r218_small_account/r218study.py search   # D + W1 - W3 only -> results/search.json
    python3 research/hunt/r218_small_account/r218study.py final    # writes results/UNSEEN_READ first; H + U once
                                                                   # -> results/final.json
Signal source: the index (r218sig); the option is bought by the strike rule; exits on the premium (r218sim). 272 variants,
one BH pass. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r218data as DA  # noqa: E402
import r218sig as SG  # noqa: E402
import r218sim as SM  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
FLAG = DA.FLAG
SPANS = {"D": (date(2024, 11, 21), date(2025, 6, 30)), "W1": (date(2025, 7, 1), date(2025, 9, 30)),
         "W2": (date(2025, 10, 1), date(2025, 12, 31)), "W3": (date(2026, 1, 1), date(2026, 5, 15)),
         "H": (date(2026, 5, 16), date(2026, 11, 13)), "U": (date(2021, 8, 2), date(2024, 11, 19))}
SEARCH = (SPANS["D"][0], SPANS["W3"][1])
WF = ("W1", "W2", "W3")
EMBARGO = 5
MIN_TRADES = 30
FAMS = ("ORB", "MOM", "VWAP", "PDH", "EXIST")
FAM_NAME = {"ORB": "1 Opening-range breakout", "MOM": "2 First-hour momentum / trend day", "VWAP": "3 VWAP (TWAP proxy) reclaim / reject",
            "PDH": "4 Previous-day high / low break", "EXIST": "5 R51 / R72 re-cut (NIFTY + SENSEX, 1 lot)"}
STRIKES = ("ATM", "ITM1")
STOPS = (0.2, 0.3)
PROFITS = ("lock", "target")
TIMES = (60, 120)
SIGS = ("R51", "R72")
CAP0, FLOOR = 50_000.0, 25_000.0
N_TWINS, TWIN_SEED = 200, 218


# ================================================================================================ variants
def variants() -> list[dict]:
    out = []
    for fam in ("ORB", "MOM", "VWAP", "PDH"):
        for ei, p in enumerate(SG.ENTRIES[fam]):
            for sk in STRIKES:
                for st in STOPS:
                    for pr in PROFITS:
                        for tm in TIMES:
                            out.append(dict(fam=fam, entry=ei, p=p, strike=sk, stop=st, profit=pr, time=tm))
    for sig in SIGS:
        for st in STOPS:
            for pr in PROFITS:
                for tm in TIMES:
                    out.append(dict(fam="EXIST", entry=SIGS.index(sig), p=dict(sig=sig), strike="OWN", stop=st, profit=pr,
                                    time=tm))
    for v in out:
        v["id"] = vid(v)
    return out


def vid(v) -> str:
    p = ",".join(f"{k}={x}" for k, x in v["p"].items())
    return f"{v['fam']}|{p}|{v['strike']}|stop{int(v['stop'] * 100)}|{v['profit']}|t{v['time']}"


def cell(v) -> tuple:
    """Parameter-grid position (entry axes, strike, stop, profit, time) for the neighbour check."""
    if v["fam"] == "EXIST":
        ent = (v["entry"] * 10,)    # R51 and R72 are different rules, not neighbours: kept apart on a far axis
    else:
        ent = tuple(vals.index(v["p"][k]) for k, vals in SG.AXES[v["fam"]])
    sk = 0 if v["strike"] in ("ATM", "OWN") else 1
    return ent + (sk, STOPS.index(v["stop"]), PROFITS.index(v["profit"]), TIMES.index(v["time"]))


# ================================================================================================ candidates
class Env:
    """The cubes and family-5 rows of one window over [lo, hi]."""

    def __init__(self, window, lo, hi):
        self.window, self.lo, self.hi = window, lo, hi
        self.cube = {u: DA.Cube(window, u, lo, hi) for u in DA.UNDS}
        self.rows = DA.rows(window, lo, hi)
        self._cache = {}

    def tradable(self, u, i) -> bool:
        c = self.cube[u]
        return bool(c.hasopt[i]) and not bool(c.exp[i])

    def trading_days(self) -> list:
        """Every day either index has options (the Monte Carlo's calendar)."""
        s = set()
        for u in DA.UNDS:
            c = self.cube[u]
            s |= {int(d) for d, h in zip(c.days, c.hasopt) if h}
        return sorted(s)

    def candidates(self, fam, ei, strike) -> dict:
        key = (fam, ei, strike)
        if key in self._cache:
            return self._cache[key]
        ev = []                         # (und_order, day i, t, side, strike)
        if fam == "EXIST":
            sig = SIGS[ei]
            r = self.rows[self.rows.sig == sig]
            for u, d, s, e, k in zip(r.und, r.day, r.side, r.er, r.strike):
                c = self.cube[u]
                i = c.day_index(int(d))
                if i < 0 or not self.tradable(u, i) or e - 1 > SM.LAST_DECISION:
                    continue
                ev.append((DA.UNDS.index(u), i, int(e) - 1, 1 if s == "C" else -1, float(k)))
        else:
            p = SG.ENTRIES[fam][ei]
            for uo, u in enumerate(DA.UNDS):
                c = self.cube[u]
                for i in range(len(c.days)):
                    if not self.tradable(u, i):
                        continue
                    a = c.idx[i]
                    for t, side in SG.scan(fam, a, p, c.prev_hl[i, 0], c.prev_hl[i, 1]):
                        if t > SM.LAST_DECISION:
                            continue
                        ev.append((uo, i, int(t), int(side), strike_for(a[3, t], side, c.step, strike)))
        self._cache[key] = self._pack(ev)
        return self._cache[key]

    def _pack(self, ev) -> dict:
        n = len(ev)
        P = np.zeros((n, 5, 375))
        e = np.full(n, -1, np.int64)
        out = dict(uo=np.zeros(n, int), day=np.zeros(n, np.int64), t=np.zeros(n, int), side=np.zeros(n, int),
                   strike=np.zeros(n), qty=np.zeros(n), bse=np.zeros(n, bool))
        for j, (uo, i, t, side, k) in enumerate(ev):
            u = DA.UNDS[uo]
            c = self.cube[u]
            out["uo"][j], out["day"][j], out["t"][j], out["side"][j], out["strike"][j] = uo, c.days[i], t, side, k
            out["qty"][j], out["bse"][j] = c.qty[i], u == "SENSEX"
            pth = c.path(i, 0 if side > 0 else 1, k) if np.isfinite(k) else None
            if pth is not None:
                P[j], e[j] = pth, t + 1
        out["P"], out["e"] = P, e
        return out


def strike_for(close, side, step, rule) -> float:
    """ATM = the strike nearest the index close at the decision minute; 1-ITM one step in the money."""
    if not np.isfinite(close):
        return np.nan
    atm = float(np.round(close / step) * step)
    return atm if rule == "ATM" else atm - side * step


def run_variant(env: Env, v: dict) -> pd.DataFrame:
    """The taken trades of one variant on one window: day, und, side, t, net2, net1, why."""
    c = env.candidates(v["fam"], v["entry"], v["strike"] if v["fam"] != "EXIST" else "OWN")
    ex = dict(stop=v["stop"], profit=v["profit"], time=v["time"])
    r2 = SM.price(c["P"], c["e"], c["qty"], c["day"], c["bse"], ex, "2x")
    r1 = SM.price(c["P"], c["e"], c["qty"], c["day"], c["bse"], ex, "1x")
    assert (r2["xr"] == r1["xr"]).all()            # every level is on the raw fill / gross rupees: same exit rows
    take = SM.walk(c["day"], c["t"], c["uo"], r2["ef"], r2["xr"], r2["net"])
    return pd.DataFrame(dict(day=c["day"][take], und=np.array(DA.UNDS)[c["uo"][take]], side=c["side"][take],
                             t=c["t"][take], net2=r2["net"][take], net1=r1["net"][take], why=r2["why"][take],
                             real_e=r2["real_e"][take], qty=c["qty"][take]))


def span_of(day_ord) -> np.ndarray:
    d = np.asarray(day_ord)
    out = np.full(len(d), "", object)
    for k, (a, b) in SPANS.items():
        out[(d >= a.toordinal()) & (d <= b.toordinal())] = k
    return out


def summ(tr: pd.DataFrame, net="net2") -> dict:
    if len(tr) == 0:
        return dict(trades=0, win=None, net=0, avg=None, worst_trade=None, worst_month=None, max_dd=0)
    days = [date.fromordinal(int(x)) for x in tr.day]
    st = RB.stats(tr[net].values, days)
    return dict(trades=st["trades"], win=st["win"], net=st["net"], avg=round(float(tr[net].mean())),
                worst_trade=round(float(tr[net].min())), worst_month=st["worst_month"], max_dd=st["max_dd"])


def day_series(tr: pd.DataFrame, cal: list, net="net2") -> np.ndarray:
    s = tr.groupby("day")[net].sum()
    return np.array([float(s.get(d, 0.0)) for d in cal])


# ================================================================================================ search (D + W only)
def search():
    if FLAG.exists():
        sys.exit("UNSEEN_READ exists: the search is closed")
    RES.mkdir(parents=True, exist_ok=True)
    env = Env("main", *SEARCH)
    V = variants()
    assert len(V) == 272, len(V)
    rows, trades = [], {}
    for k, v in enumerate(V):
        tr = run_variant(env, v)
        tr["span"] = span_of(tr.day.values)
        assert set(tr.span) <= {"D", "W1", "W2", "W3"}
        trades[v["id"]] = tr
        r = dict(id=v["id"], fam=v["fam"], all=summ(tr), all_1x=summ(tr, "net1"))
        for s in ("D",) + WF:
            m = tr.span.values == s
            r[s] = dict(trades=int(m.sum()), net=round(float(tr.net2[m].sum())), net_1x=round(float(tr.net1[m].sum())),
                        win=round(float((tr.net2[m] > 0).mean()), 4) if m.any() else None)
        dser = tr.groupby("day").net2.sum().values
        r["p_signflip"] = RB.sign_flip_p(dser) if len(dser) else 1.0
        rows.append(r)
        if k % 16 == 15:
            print(k + 1, v["id"], r["all"]["trades"], r["all"]["net"], flush=True)
    q = RB.bh([r["p_signflip"] for r in rows])
    for r, qq in zip(rows, q):
        r["q_bh"] = round(float(qq), 4)
        r["p_signflip"] = round(float(r["p_signflip"]), 5)
    by_id = {r["id"]: r for r in rows}
    # ---------------------------------------------------------------- walk-forward picks
    cal = sorted(set(int(d) for c in env.cube.values() for d, h in zip(c.days, c.hasopt) if h))
    wf = {}
    for fam in FAMS:
        fv = [v for v in V if v["fam"] == fam]
        wf[fam] = {}
        for b in WF:
            start = SPANS[b][0].toordinal()
            before = [d for d in cal if d < start]
            cut = before[-EMBARGO]
            best, key = None, None
            for v in fv:
                tr = trades[v["id"]]
                m = tr.day.values < cut
                if m.sum() < MIN_TRADES:
                    continue
                kk = (round(float(tr.net2[m].sum()), 2), -int(m.sum()))
                if key is None or kk > key:
                    best, key = v, kk
            if best is None:
                wf[fam][b] = dict(pick=None, net=None)
                continue
            m = trades[best["id"]].span.values == b
            wf[fam][b] = dict(pick=best["id"], train_net=key[0], net=round(float(trades[best["id"]].net2[m].sum())),
                              trades=int(m.sum()), net_1x=round(float(trades[best["id"]].net1[m].sum())))
        wf[fam]["all_blocks_profit"] = all((wf[fam][b]["net"] or 0) > 0 for b in WF)
    # ---------------------------------------------------------------- finalists
    fin = {}
    for fam in FAMS:
        fv = [v for v in V if v["fam"] == fam and by_id[v["id"]]["all"]["trades"] >= MIN_TRADES]
        best = max(fv, key=lambda v: (by_id[v["id"]]["all"]["net"], -by_id[v["id"]]["all"]["trades"]))
        grid = {cell(v): by_id[v["id"]]["all"]["net"] for v in V if v["fam"] == fam}
        nb = neighbours(V, best)
        fin[fam] = dict(id=best["id"], cell=list(cell(best)), neighbours=[n["id"] for n in nb],
                        neighbours_ok_DW=bool(RB.neighbours_ok(grid, cell(best))),
                        neighbour_nets_DW={n["id"]: by_id[n["id"]]["all"]["net"] for n in nb},
                        twins=twins(env, best, trades[best["id"]]))
        print(fam, fin[fam]["id"], by_id[best["id"]]["all"], fin[fam]["twins"]["p"], flush=True)
    look = lookahead(env)
    doc = dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), spans={k: [str(a), str(b)] for k, (a, b) in SPANS.items()},
               variants=len(V), rows=rows, walk_forward=wf, finalists=fin, lookahead=look,
               n_sig_q10=int(sum(r["q_bh"] < 0.10 for r in rows)))
    (RES / "search.json").write_text(json.dumps(doc, indent=1, default=str))
    print("q<0.10:", doc["n_sig_q10"], "lookahead", look["changed"], flush=True)


def neighbours(V, best) -> list:
    c0 = cell(best)
    out = []
    for v in V:
        if v["fam"] != best["fam"]:
            continue
        c = cell(v)
        diff = [i for i in range(len(c0)) if c[i] != c0[i]]
        if len(diff) == 1 and abs(c[diff[0]] - c0[diff[0]]) == 1:
            out.append(v)
    return out


# ================================================================================================ the twins
def twins(env: Env, v: dict, tr: pd.DataFrame, n=N_TWINS, seed=TWIN_SEED) -> dict:
    """200 random-entry twins: each real trade replaced by one on the same day and index, the minute uniform in the
    family's entry window, the side at random, the same strike rule and exit; 2x, summed. p = robust.twin_p."""
    rng = np.random.default_rng(seed)
    fam = v["fam"]
    lo, hi = SG.window(fam, v["p"]) if fam != "EXIST" else (5, SM.LAST_DECISION)
    rule = v["strike"] if fam != "EXIST" else "ITM1"
    ex = dict(stop=v["stop"], profit=v["profit"], time=v["time"])
    k = len(tr)
    sums = []
    for _ in range(n):
        P = np.zeros((k, 5, 375))
        e = np.full(k, -1, np.int64)
        qty, bse, days = np.zeros(k), np.zeros(k, bool), tr.day.values.astype(np.int64)
        for j, (d, u) in enumerate(zip(tr.day.values, tr.und.values)):
            c = env.cube[u]
            i = c.day_index(int(d))
            qty[j], bse[j] = c.qty[i], u == "SENSEX"
            for _try in range(5):
                t = int(rng.integers(lo, hi + 1))
                side = 1 if rng.random() < 0.5 else -1
                kk = strike_for(c.idx[i, 3, t], side, c.step, rule)
                pth = c.path(i, 0 if side > 0 else 1, kk) if np.isfinite(kk) else None
                if pth is not None and np.isfinite(pth[0, t + 1:t + 4]).any():
                    P[j], e[j] = pth, t + 1
                    break
        r = SM.price(P, e, qty, days, bse, ex, "2x")
        sums.append(float(np.nansum(r["net"])))
    real = float(tr.net2.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))))


# ================================================================================================ look-ahead
def lookahead(env: Env, per=300, seed=7) -> dict:
    """robust.scramble_guard on each family's scan: index minutes after t replaced by noise must change no signal at or
    before t."""
    rng = np.random.default_rng(seed)
    out = dict(checked=0, changed=0, by_family={})
    for fam in ("ORB", "MOM", "VWAP", "PDH"):
        bad = 0
        for _ in range(per):
            u = DA.UNDS[int(rng.integers(0, 2))]
            c = env.cube[u]
            i = int(rng.integers(0, len(c.days)))
            p = SG.ENTRIES[fam][int(rng.integers(0, 4))]
            t = int(rng.integers(5, 330))
            pdh, pdl = c.prev_hl[i]

            def fn(data, tt, fam=fam, p=p, pdh=pdh, pdl=pdl):
                ev = SG.scan(fam, np.ascontiguousarray(np.asarray(data, float).T), p, pdh, pdl)
                return tuple(map(tuple, ev[ev[:, 0] <= tt])) if len(ev) else ()

            if not RB.scramble_guard(fn, c.idx[i].T.copy(), t):
                bad += 1
        out["by_family"][fam] = dict(checked=per, changed=bad)
        out["checked"] += per
        out["changed"] += bad
    return out


# ================================================================================================ final (H + U, once)
def final():
    if FLAG.exists() or (RES / "final.json").exists():
        sys.exit("already read once (results/UNSEEN_READ)")
    s = json.loads((RES / "search.json").read_text())
    FLAG.write_text(datetime.now(timezone.utc).isoformat(timespec="seconds") + "\n")
    V = {v["id"]: v for v in variants()}
    ids = []
    for fam in FAMS:
        ids += [s["finalists"][fam]["id"]] + s["finalists"][fam]["neighbours"]
    ids = list(dict.fromkeys(ids))
    envs = {"main": Env("main", SPANS["D"][0], SPANS["H"][1]), "unseen": Env("unseen", *SPANS["U"])}
    cal = sorted(set(envs["main"].trading_days()) | set(envs["unseen"].trading_days()))
    by_id = {r["id"]: r for r in s["rows"]}
    out = dict(read_at=FLAG.read_text().strip(), rows={})
    for k in ids:
        v = V[k]
        tr = pd.concat([run_variant(envs["unseen"], v), run_variant(envs["main"], v)], ignore_index=True)
        tr["span"] = span_of(tr.day.values)
        sr = tr[tr.span.isin(["D"] + list(WF))]
        assert round(float(sr.net2.sum())) == by_id[k]["all"]["net"] and len(sr) == by_id[k]["all"]["trades"], k
        yrs = np.array([date.fromordinal(int(d)).year for d in tr.day])
        r = dict(fam=v["fam"], spans={}, years={})
        for sp in ("U", "D") + WF + ("H",):
            m = tr.span.values == sp
            r["spans"][sp] = dict(**summ(tr[m]), net_1x=round(float(tr.net1[m].sum())))
        for y in range(2021, 2027):
            m = yrs == y
            r["years"][str(y)] = dict(**summ(tr[m]), net_1x=round(float(tr.net1[m].sum())), win_1x=(
                round(float((tr.net1[m] > 0).mean()), 4) if m.any() else None))
        hu = tr[tr.span.isin(["H", "U"])]
        r["HU"] = summ(hu)
        r["all"] = summ(tr)
        r["all_1x"] = summ(tr, "net1")
        ds = day_series(tr, cal)
        r["mc"] = RB.mc_days(ds, start_capital=CAP0, floor=FLOOR)
        r["mc_1x"] = RB.mc_days(day_series(tr, cal, "net1"), start_capital=CAP0, floor=FLOOR)
        r["by_und"] = {u: summ(tr[tr.und.values == u]) for u in DA.UNDS}
        r["exits"] = {str(SMR): int(c) for SMR, c in zip(*np.unique(tr.why.values, return_counts=True))}
        out["rows"][k] = r
        print(k, r["all"]["trades"], r["all"]["net"], {y: r["years"][y]["net"] for y in r["years"]}, flush=True)
    # ---------------------------------------------------------------- the pass bar
    verdict = {}
    for fam in FAMS:
        f = s["finalists"][fam]
        k = f["id"]
        r = out["rows"][k]
        g = by_id[k]
        years_ok = all(r["years"][y]["net"] > 0 for y in r["years"] if r["years"][y]["trades"] > 0)
        nb_hu = {n: out["rows"][n]["HU"]["net"] for n in f["neighbours"]}
        conds = dict(
            every_year_profit_2x=bool(years_ok),
            walk_forward_every_block=bool(s["walk_forward"][fam]["all_blocks_profit"]),
            ruin_under_10pct=bool(r["mc"]["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(g["p_signflip"] < 0.05),
            twin_p_lt_005=bool(f["twins"]["p"] < 0.05),
            bh_q_lt_010=bool(g["q_bh"] < 0.10),
            neighbours_profit=bool(f["neighbours_ok_DW"] and all(x > 0 for x in nb_hu.values())),
            lookahead_clean=bool(s["lookahead"]["changed"] == 0),
        )
        verdict[fam] = dict(id=k, conds=conds, passed=bool(all(conds.values())), neighbour_nets_HU=nb_hu)
    out["verdict"] = verdict
    out["any_passed"] = any(v["passed"] for v in verdict.values())
    out["calendar_days"] = len(cal)
    (RES / "final.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({f: (v["passed"], v["conds"]) for f, v in verdict.items()}, indent=1))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"search": search, "final": final}.get(a, lambda: sys.exit(__doc__))()
