"""R198 study (PREREG.md): PR 19's R72 and Liquidity rules, R196's code and thresholds unchanged, on 2021-2023 (read once).

    python3 -I research/hunt/r198_pr19_unseen/r198data.py build     # first
    python3 -I research/hunt/r198_pr19_unseen/r198study.py run      # -> results/r198.json, trade lists in ~/.cache/iraalgo/r198

R72: R196's `r196study.candidates` / `price` / `keep` and `r196rules.walk` for B2x, D, F1, F1s, FD. Liquidity: R196's
`liq196signals.index_signals` (Ex-BN books) and `liq196study.candidates` / `walk` / `make_sim` for A and FK. Combined: R196's
`r196combine.day_cap` / `lots_for` (PR 19's sizing). Nets are recomputed with the dated charges (`Costs("dated")`) from the
simulator's own fills at 1x and 2x; the app-rate nets are kept as a sensitivity. Signal source: the index; only the ATM
option is bought. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as C  # noqa: E402

K72 = KL = None                 # R196's configs, pointed at 2021-2023 by init() (the scripts), never at import


def init():
    """Point R196's modules at the 2021-2023 lake and window (r198cfg.setup_*). Mutates their module settings, so only
    the scripts call it; tests snapshot and restore."""
    global K72, KL
    K72 = C.setup_r72()
    KL = C.setup_liq()
    return K72, KL

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from obuy.costs import Costs  # noqa: E402

DATED = Costs("dated")
EPOCH = date(1970, 1, 1)


# ------------------------------------------------------------------------------------------------ pure helpers
def dated_net(entry, exit_px, qty, day, bse: bool) -> float:
    """Net of one bought option at the charges in force on `day` (Costs('dated')): (exit - entry) x qty - both orders."""
    if not (np.isfinite(entry) and np.isfinite(exit_px)):
        return float("nan")
    dn = np.array([(day - EPOCH).days])
    q = np.array([float(qty)])
    ch = DATED.charge(True, np.array([entry]), q, dn, bse) + DATED.charge(False, np.array([exit_px]), q, dn, bse)
    return float((exit_px - entry) * qty - ch[0])


def stats(net, days, net2) -> dict:
    """R196's stats (r196rules.stats) at 1x, plus the day-t at 2x (the pass bar's t) and its one-sided p."""
    import r196rules as R
    net, net2 = np.asarray(net, float), np.asarray(net2, float)
    days = [str(d) for d in days]
    s = R.stats(net, days, net2)
    s2 = R.stats(net2, days)
    s["day_t_2x"] = s2["day_t"]
    s["pf_2x"] = s2["pf"]
    s["p_2x"] = None if s2["day_t"] is None else round(1.0 - _tcdf(s2["day_t"], s2["days"] - 1), 6)
    return s


def _tcdf(t: float, df: int) -> float:
    from scipy.stats import t as T
    return float(T.cdf(t, df))


def verdict(total: dict, in_win: float, win_tol: float = C.WIN_TOL, t_min: float = C.T_MIN) -> dict:
    """PREREG pass bar on the 2021-2023 total: net > 0 at 2x, day-t (2x) >= 2, win within 10 points of in-sample."""
    if not total or not total.get("trades"):
        return dict(net_2x_pos=False, t_ok=False, win_ok=False, passes=False)
    a = total["net_2x"] is not None and total["net_2x"] > 0
    b = total["day_t_2x"] is not None and total["day_t_2x"] >= t_min
    c = total["win"] is not None and abs(total["win"] - in_win) <= win_tol + 1e-12
    return dict(net_2x_pos=bool(a), t_ok=bool(b), win_ok=bool(c), win_gap_pts=round(100 * (total["win"] - in_win), 1),
                passes=bool(a and b and c))


def by_period(df: pd.DataFrame, net: str = "net", net2: str = "net_2x") -> dict:
    out = {}
    for p, (a, b) in C.YEARS.items():
        s = df[(df.day >= a) & (df.day <= b)] if len(df) else df
        out[p] = stats(s[net].values, list(s.day), s[net2].values) if len(s) else stats([], [], [])
    tot = df[(df.day >= C.FIRST) & (df.day <= C.LAST)] if len(df) else df
    if len(tot):
        out["total"]["by_index"] = {u: stats(g[net].values, list(g.day), g[net2].values) for u, g in tot.groupby("index")}
        out["total"]["by_index_year"] = {f"{u} {y}": {k: s[k] for k in ("trades", "win", "net", "net_2x")}
                                         for (u, y), g in tot.groupby(["index", tot.day.map(lambda d: d.year)])
                                         for s in [stats(g[net].values, list(g.day), g[net2].values)]}
        out["total"]["exit_reasons"] = tot.exit_reason.value_counts().to_dict()
        out["total"]["app_charges"] = {k: v for k, v in stats(tot["net_app"].values, list(tot.day),
                                                                tot["net_2x_app"].values).items()
                                       if k in ("net", "net_2x", "win", "day_t", "day_t_2x")}
    return out


# ------------------------------------------------------------------------------------------------ R72
def run_r72(tag: str = "", qty_on: date | None = None) -> tuple[dict, dict]:
    """R196's R72 variants on 2021-2023. qty_on (Amendment A, post hoc): price every trade at the lot in force on that date."""
    import r196rules as R
    import r196study as S72
    cands = S72.candidates()
    if qty_on is not None:
        for c in cands:
            c["qty"] = K72.K29.lot(c["und"], qty_on)
    p1, p2 = S72.price(cands, "X1", 1.0), S72.price(cands, "X1", 2.0)
    cov = dict(breaks=len(cands), no_option_strike=sum(c["strike"] is None for c in cands),
               not_filled=sum(not r.get("filled") for r in p1),
               by_index_year={})
    for c, r in zip(cands, p1):
        k = f"{c['und']} {date.fromordinal(c['day']).year}"
        z = cov["by_index_year"].setdefault(k, dict(breaks=0, no_option=0, not_filled=0, str_known=0))
        z["breaks"] += 1
        z["no_option"] += c["strike"] is None
        z["not_filled"] += not r.get("filled")
        z["str_known"] += bool(np.isfinite(c["str"])) if c["str"] is not None else 0
    out, trades = {}, {}
    for name in C.R72_VARIANTS:
        filters, ex, slot, noexp = K72.VARIANTS[name]
        assert ex == "X1" and not noexp
        pool = []
        for j, c in enumerate(cands):
            if not S72.keep(c, filters):
                continue
            r2 = p2[j]
            pool.append(dict(c, **p1[j], j=j, entry2=r2.get("entry"), exit2=r2.get("exit"), net2=r2.get("net")))
        if slot == "MS":
            tr = R.walk(pool, "MS", max_per_index_day=K72.MAX_PER_INDEX_DAY)
        elif slot == "S1":
            tr = R.walk(pool, "S1", cap=K72.CAP_S1, max_per_index_day=K72.MAX_PER_INDEX_DAY)
        else:
            tr = R.walk(pool, "B2", cap=K72.CAP_B2, max_per_index_day=K72.MAX_PER_INDEX_DAY,
                        last_entry_row=K72.B2_LAST_ENTRY_ROW, max_per_day=1)
        rows = []
        for t in tr:
            d = date.fromordinal(t["day"])
            e2, x2 = (t["entry2"], t["exit2"]) if t["entry2"] is not None else (t["entry"], t["exit"])
            rows.append(dict(day=d, time=f"{(555 + t['er']) // 60:02d}:{(555 + t['er']) % 60:02d}", index=t["und"],
                             side=t["side"], lots=1, qty=t["qty"], strike=t["strike"], entry=t["entry"], exit=t["exit"],
                             entry_2x=e2, exit_2x=x2,
                             net=dated_net(t["entry"], t["exit"], t["qty"], d, t["bse"]),
                             net_2x=dated_net(e2, x2, t["qty"], d, t["bse"]),
                             net_app=t["net"], net_2x_app=t["net2"] if t["net2"] is not None else t["net"],
                             exit_reason=S72.REASON.get(t["reason"], str(t["reason"])), hold_min=t["exit_row"] - t["er"],
                             brk=t["brk"], wick=t["wick"], straddle_vs_0920=t["str"], fk=t["fk"], expiry_day=t["expiry"]))
        df = pd.DataFrame(rows)
        df.to_parquet(C.OUT / f"r198{tag}_r72_{name}.parquet", index=False)
        trades[f"r72_{name}"] = df
        out[name] = dict(filters=list(filters), exit=ex, slot=slot, pool=len(pool), **by_period(df))
        t_ = out[name]["total"]
        print("R72", name, t_["trades"], t_["win"], t_["net"], t_["net_2x"], t_["pf"], t_["day_t_2x"], flush=True)
    out["_coverage"] = cov
    return out, trades


# ------------------------------------------------------------------------------------------------ Liquidity
def liq_signals() -> pd.DataFrame:
    import liq196signals as SG
    books = {b: KL.BOOKS[b] for b in KL.EX_BN_BOOKS}
    p = C.OUT / "signals.parquet"
    if p.exists():
        S = pd.read_parquet(p)
    else:
        S = pd.concat([SG.index_signals(u, books) for u in C.EXEC], ignore_index=True)
        S.to_parquet(p)
    S["day"] = pd.to_datetime(S.day).dt.date
    S["short_day"] = S.short_day.astype(bool)
    return S


def run_liq(tag: str = "", qty_on: date | None = None) -> tuple[dict, dict]:
    """R196's Liquidity variants on 2021-2023. qty_on (Amendment A, post hoc): every trade at the lot in force on that date."""
    import liq196study as LS
    S = liq_signals()
    data = LS.Data()
    lot0 = LS.K.lot
    if qty_on is not None:
        LS.K.lot = lambda und, d: KL.K29.lot(und, qty_on)
    out, trades = {}, {}
    for name in C.LIQ_VARIANTS:
        v = LS.VARIANTS[name]
        cands, drops = LS.candidates(S, v, data)
        tr, cnt = LS.walk(cands, LS.make_sim(v, data, 1.0))
        run2 = LS.make_sim(dict(v, account=False), data, 2.0)
        byid = {(c["day"], c["e"], c["book"]): c for c in cands}
        rows = []
        for t in tr:
            c = byid[(t["day"], LS._row_of(t["entry_time"]), t["book"])]
            t2 = run2(c)
            e2, x2 = (t2["entry"], t2["exit"]) if isinstance(t2, dict) else (t["entry"], t["exit"])
            bse = t["und"] in KL.BSE
            rows.append(dict(day=t["day"], entry_time=t["entry_time"], index=t["und"], book=t["book"],
                             minutes=t["minutes"], side=t["side"], lots=1, qty=t["qty"], strike=t["strike"],
                             entry=t["entry"], exit=t["exit"], entry_2x=e2, exit_2x=x2,
                             net=dated_net(t["entry"], t["exit"], t["qty"], t["day"], bse),
                             net_2x=dated_net(e2, x2, t["qty"], t["day"], bse),
                             net_app=t["net"], net_2x_app=t2["net"] if isinstance(t2, dict) else t["net"],
                             exit_reason=t["exit_reason"], straddle_vs_0920=t["straddle_vs_0920"]))
        df = pd.DataFrame(rows)
        df.to_parquet(C.OUT / f"r198{tag}_liq_{name}.parquet", index=False)
        trades[f"liq_{name}"] = df
        info = dict(signals=int((~S.short_day).sum()), short_day_books=int(S.short_day.sum()), drops=drops, walk=cnt,
                    signals_by_index_year={f"{u} {y}": int(n) for (u, y), n in
                                           S[~S.short_day].groupby(["und", S.day.map(lambda d: d.year)]).size().items()})
        out[name] = dict(info=info, **by_period(df))
        t_ = out[name]["total"]
        print("LIQ", name, t_["trades"], t_["win"], t_["net"], t_["net_2x"], t_["pf"], t_["day_t_2x"], flush=True)
    LS.K.lot = lot0
    return out, trades


# ------------------------------------------------------------------------------------------------ combined
def sized(df: pd.DataFrame, arm: str, time_col: str) -> pd.DataFrame:
    """PR 19's sizing on one arm's 1-lot list (r196combine.day_cap / lots_for): first trade a day by 13:30, lots by budget."""
    import r196combine as CB
    if not len(df):
        return pd.DataFrame(columns=["day", "arm", "net", "net_2x", "sized_lots"])
    d = CB.day_cap(df, time_col)
    b, m = CB.BUDGET[arm]
    d = d.assign(arm=arm, sized_lots=[CB.lots_for(e, q, b, m) for e, q in zip(d["entry"], d["qty"])])
    return d[["day", "arm", "index", "net", "net_2x", "sized_lots"]]


def run_combo(trades: dict) -> dict:
    out = {}
    for label, (r72, liq) in C.COMBOS.items():
        t = pd.concat([sized(trades[r72], "R72", "time"), sized(trades[liq], "LIQ", "entry_time")], ignore_index=True)
        out[label] = {}
        for p, (a, b) in C.YEARS.items():
            s = t[(t.day >= a) & (t.day <= b)]
            z = s[s.sized_lots > 0]
            out[label][p] = {"1 lot": stats(s.net.values, list(s.day), s.net_2x.values),
                             "sized": stats((z.net * z.sized_lots).values, list(z.day), (z.net_2x * z.sized_lots).values),
                             "by_arm_1lot": {arm: stats(g.net.values, list(g.day), g.net_2x.values)
                                             for arm, g in s.groupby("arm")}}
        z = t[t.sized_lots > 0]
        out[label]["total"]["sized_by_index"] = {u: stats((g.net * g.sized_lots).values, list(g.day),
                                                          (g.net_2x * g.sized_lots).values) for u, g in z.groupby("index")}
        print("COMBO", label, out[label]["total"]["sized"]["trades"], out[label]["total"]["sized"]["win"],
              out[label]["total"]["sized"]["net_2x"], out[label]["total"]["sized"]["day_t_2x"], flush=True)
    return out


def bh(pvals: dict) -> dict:
    import r196rules as R
    return R.bh(pvals)


def run() -> dict:
    init()
    flag = C.RESULTS / "UNSEEN_READ"
    if flag.exists():
        raise SystemExit("2021-2023 was already read once (results/UNSEEN_READ); PREREG allows one read")
    C.RESULTS.mkdir(exist_ok=True)
    flag.write_text(datetime.now(timezone.utc).isoformat() + "\n")
    r72, t72 = run_r72()
    liq, tl = run_liq()
    combo = run_combo({**t72, **tl})
    rows = {f"R72 {v}": r72[v]["total"] for v in C.R72_VARIANTS}
    rows.update({f"Liq {v}": liq[v]["total"] for v in C.LIQ_VARIANTS})
    rows.update({f"{k} combo": combo[k]["total"]["sized"] for k in C.COMBOS})
    q = bh({k: s.get("p_2x") for k, s in rows.items()})
    verdicts = {k: dict(verdict(s, C.IN_SAMPLE[k][1]), in_sample_win=C.IN_SAMPLE[k][1], in_sample_trades=C.IN_SAMPLE[k][0],
                        bh_q_2x=q[k]) for k, s in rows.items()}
    res = dict(_meta=dict(written=datetime.now(timezone.utc).isoformat(), charges="dated (primary); app kept as sensitivity",
                          years={k: [str(a), str(b)] for k, (a, b) in C.YEARS.items()}),
               r72=r72, liq=liq, combo=combo, verdicts=verdicts)
    (C.RESULTS / "r198.json").write_text(json.dumps(res, indent=1, default=str))
    return res


def posthoc() -> dict:
    """PREREG Amendment A (post hoc, after the read): S1 today's lots; S2 the read's lists without FINNIFTY 2021."""
    init()
    out = {"_note": "POST HOC (PREREG Amendment A): never changes a pre-registered verdict"}
    r72, _ = run_r72("_s1", date(2026, 1, 1))
    liq, _ = run_liq("_s1", date(2026, 1, 1))
    out["S1_today_lots"] = {**{f"R72 {v}": {p: r72[v][p] for p in C.YEARS} for v in C.R72_VARIANTS},
                            **{f"Liq {v}": {p: liq[v][p] for p in C.YEARS} for v in C.LIQ_VARIANTS}}
    s2 = {}
    for arm, vs in (("r72", C.R72_VARIANTS), ("liq", C.LIQ_VARIANTS)):
        for v in vs:
            df = pd.read_parquet(C.OUT / f"r198_{arm}_{v}.parquet")
            df["day"] = pd.to_datetime(df.day).dt.date
            df = df[~((df["index"] == "FINNIFTY") & (df.day.map(lambda d: d.year) == 2021))]
            s2[f"{'R72' if arm == 'r72' else 'Liq'} {v}"] = stats(df.net.values, list(df.day), df.net_2x.values)
    out["S2_no_finnifty_2021"] = s2
    (C.RESULTS / "r198_posthoc.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    {"run": run, "posthoc": posthoc}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
