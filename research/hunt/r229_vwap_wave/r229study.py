"""R229 study (PREREG.md): Drysdale's VWAP Wave on NIFTY / SENSEX, 2021 - 2026, as 1-lot option buys through R220 / R226's
engine and R218's account rules; 96 variants in one BH pass, the eight tests on each setup's primary.

    python3 -I research/hunt/r229_vwap_wave/r229study.py run     # -> results/results.json, results/variants.csv

Signal source: the index (time-weighted VWAP proxy and its bands from the index's 1-minute bars); a long buys a CE, a short
a PE. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (str(HERE), str(HUNT / "r226_pynecore"), str(HUNT / "r220_online_backtest"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r229sig as G  # noqa: E402

RES = HERE / "results"
KS = (0.75, 1.0, 1.5)
TFS = (5, 1)
KINDS = ("ITM1", "ATM")
STOPS = (0.4, 0.3)
PRIMARY = dict(k=1.0, tf=5, kind="ITM1", stop=0.4)


def vid(v) -> str:
    return f"{v['setup']}|k{v['k']}|{v['tf']}m|{v['kind']}|stop{int(v['stop'] * 100)}"


def variants() -> list[dict]:
    out = []
    for s in G.SETUPS:
        for k in KS:
            for tf in TFS:
                for kind in KINDS:
                    for stop in STOPS:
                        v = dict(setup=s, k=k, tf=tf, kind=kind, stop=stop, tgt=None, sid=s, si=0)
                        v["id"] = vid(v)
                        v["primary"] = (k, tf, kind, stop) == tuple(PRIMARY.values())
                        out.append(v)
    return out


def _sig_job(args):
    und, setup, k, tf = args
    import r226study as S
    m = S.market(und)
    rows = []
    for i in range(len(m.days)):
        if not m.hasopt[i] or m.exp[i]:
            continue
        for t, sd, stop, tgt, inval in G.signals(m.idx[i], tf, k, setup):
            x = G.exit_row(m.idx[i], t, sd, stop, tgt, tf, k if inval else None)
            rows.append((i, t, sd, x))
    return (und, setup, k, tf), rows


def all_signals() -> dict:
    import r226study as S
    jobs = [(u, s, k, tf) for u in S.UNDS for s in G.SETUPS for k in KS for tf in TFS]
    with ProcessPoolExecutor(4) as ex:
        return dict(ex.map(_sig_job, jobs))


def pack(sig: dict, v: dict) -> dict:
    import r226study as S
    SM = S.SM
    rows = []
    for uo, u in enumerate(S.UNDS):
        m = S.market(u)
        for i, t, sd, x in sig[(u, v["setup"], v["k"], v["tf"])]:
            K = S.strike(m.idx[i, 3, t], sd, m.step, v["kind"])
            rr = m.row(i, 0 if sd > 0 else 1, K) if np.isfinite(K) else -1
            if rr < 0:
                continue
            rows.append((uo, int(m.days[i]), t, sd, K, rr, t + 1, SM.SQ_ROW, x, float(m.qty[i]), u == "SENSEX", i))
    cols = ["uo", "day", "t", "side", "strike", "rows", "e", "sq", "xrow", "qty", "bse", "i"]
    a = list(zip(*rows)) if rows else [[] for _ in cols]
    c = {k_: np.asarray(x) for k_, x in zip(cols, a)}
    for k_ in ("uo", "day", "t", "side", "rows", "e", "sq", "xrow", "i"):
        c[k_] = np.asarray(c[k_], np.int64)
    for k_ in ("strike", "qty"):
        c[k_] = np.asarray(c[k_], float)
    c["bse"] = np.asarray(c["bse"], bool)
    c["paths"], c["P"] = None, None
    return c


def neighbours(V, v) -> list:
    """One step on each axis from v: k, bars, strike, stop."""
    out = []
    for w in V:
        if w["setup"] != v["setup"] or w["id"] == v["id"]:
            continue
        diff = [w["k"] != v["k"], w["tf"] != v["tf"], w["kind"] != v["kind"], w["stop"] != v["stop"]]
        if sum(diff) == 1 and (w["k"] == v["k"] or abs(KS.index(w["k"]) - KS.index(v["k"])) == 1):
            out.append(w)
    return out


def lookahead(setup: str, k: float, tf: int, n_days: int = 40, seed: int = 229) -> dict:
    """PREREG 6: on random sessions, every minute after a random cut is replaced by a seeded random walk; no decision at
    or before the cut may change."""
    import r226study as S
    rng = np.random.default_rng(seed)
    changed, checked = 0, 0
    for u in S.UNDS:
        m = S.market(u)
        ok = [i for i in range(len(m.days)) if m.hasopt[i] and np.isfinite(m.idx[i, 3]).sum() > 300]
        for i in rng.choice(ok, size=min(n_days, len(ok)), replace=False):
            a = m.idx[i]
            cut = int(rng.integers(60, 300))
            b = a.copy()
            walk = a[3, cut] + np.cumsum(rng.normal(0, a[3, cut] * 0.0005, G.N - cut - 1))
            b[:, cut + 1:] = walk
            b[1, cut + 1:] += 2.0
            b[2, cut + 1:] -= 2.0
            sa = [x[:2] for x in G.signals(a, tf, k, setup) if x[0] <= cut]
            sb = [x[:2] for x in G.signals(b, tf, k, setup) if x[0] <= cut]
            checked += len(sa)
            changed += int(sa != sb)
    return dict(sessions_changed=changed, decisions_checked=checked, clean=changed == 0)


def cmd_run():
    import r226study as S
    R220, RB = S.R220, S.RB
    RES.mkdir(parents=True, exist_ok=True)
    V = variants()
    sig = all_signals()
    cal = R220.calendar()
    rows, trades = [], {}
    for v in V:
        c = pack(sig, v)
        tr = R220.run_variant(c, v["stop"], v["tgt"]) if len(c["e"]) else pd.DataFrame(
            columns=["day", "uo", "side", "t", "net2", "net1", "why", "real_e", "qty"])
        trades[v["id"]] = tr
        r = R220.summarise(v, tr, cal, mc_n=1000)
        r.update(setup=v["setup"], k=v["k"], tf=v["tf"], kind=v["kind"], primary=v["primary"])
        rows.append(r)
        print(v["id"], r["trades"], r.get("win"), r["net2"], r["years_profit"], flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    wf = R220.walk_forward(V, trades, cal)
    by_id = {r["id"]: r for r in rows}
    prim = {}
    for v in V:
        if not v["primary"]:
            continue
        r = by_id[v["id"]]
        tr = trades[v["id"]]
        mc = RB.mc_days(R220.day_series(tr, cal), start_capital=R220.CAP0, floor=R220.FLOOR)
        tw = S.twins(v, tr) if len(tr) else dict(p=1.0)
        nb = {w["id"]: by_id[w["id"]]["net2"] for w in neighbours(V, v)}
        la = lookahead(v["setup"], v["k"], v["tf"])
        conds = dict(every_year_2x=r["years_profit"] == 6, net_1x_positive=r["net1"] > 0,
                     walk_forward=bool(wf[v["setup"]]["all_blocks_profit"]), ruin_under_10=mc["p_hit_floor"] < 0.10,
                     signflip_p=r["p"] < 0.05, twin_p=tw["p"] < 0.05, bh_q=r["q"] < 0.10,
                     neighbours=all(x > 0 for x in nb.values()), lookahead=la["clean"])
        prim[v["setup"]] = dict(row=r, mc=mc, twins=tw, neighbours=nb, walk_forward=wf[v["setup"]], lookahead=la,
                                conds=conds, passed=all(conds.values()))
        print(v["setup"], "PASSED" if prim[v["setup"]]["passed"] else "failed", conds, flush=True)
    pd.DataFrame(rows).to_csv(RES / "variants.csv", index=False)
    out = dict(_meta=dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), variants=len(V),
                          span=f"{date.fromordinal(cal[0])} .. {date.fromordinal(cal[-1])}", sessions=len(cal)),
               primaries=prim, best_by_setup={s: max((r for r in rows if r["setup"] == s), key=lambda r: r["net2"])
                                              for s in G.SETUPS},
               counts=dict(profitable_2x=sum(r["net2"] > 0 for r in rows), q_lt_010=sum(r["q"] < 0.10 for r in rows),
                           every_year=sum(r["years_profit"] == 6 for r in rows)),
               passed=sorted(s for s, p in prim.items() if p["passed"]))
    (RES / "results.json").write_text(json.dumps(out, indent=1, default=str))
    print("passed:", out["passed"], out["counts"])


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
