"""R196 (Liquidity) study: PR 19's UP-3 and the pre-registered variants (PREREG.md), one account, one position.

    python3 -I research/hunt/r196_pr19_reproduce/liq/liq196study.py          # needs liq196data.py and liq196signals.py first

Writes results/r196_liq.json and results/summary.md (aggregates only) and <OUT>/liq_trades_<variant>.parquet (trade lists,
outside git). Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import liq196cfg as K
import liq196data as RD
import liq196signals as SG
import liq196sim as SM
import r29data as D29
import sim as S29

X1 = dict(stop=0.30, lock_arm=1000.0, lock_gap=500.0, tmax=60, be_arm=SM.INF, tgt_rs=SM.INF)
BASE = dict(books=K.EX_BN_BOOKS, wick=K.MAX_WICK, straddle=0.0, fk=None, exit="X1", itm=0, expiry_ok=False, order="htf",
            account=True, x1=X1)


def _v(**kw):
    v = dict(BASE)
    x = dict(X1)
    x.update(kw.pop("x1", {}))
    v.update(kw)
    v["x1"] = x
    return v


VARIANTS = {   # PREREG "Variants" (20)
    "A": _v(),
    "B": _v(books=K.EX_BN_HTF_BOOKS, straddle=None),
    "B0": _v(books=K.EX_BN_HTF_BOOKS, straddle=None, wick=None),
    "C": _v(straddle=None),
    "D": _v(exit="app"),
    "D2": _v(exit="app", itm=1),
    "E": _v(expiry_ok=True),
    "F": _v(itm=1),
    "G": _v(wick=None),
    "H": _v(books=K.EX_BN_BOOKS + K.BN_BOOKS),
    "I": _v(order="ltf"),
    "J": _v(account=False),
    "WR1": _v(x1=dict(lock_arm=500.0, lock_gap=250.0)),
    "WR2": _v(x1=dict(tmax=30)),
    "WR3": _v(straddle=0.05),
    "WR4": _v(wick=0.20),
    "WR5": _v(books=K.EX_BN_HTF_BOOKS),
    "WR6": _v(x1=dict(be_arm=0.10)),
    "WR7": _v(x1=dict(tgt_rs=1000.0)),
    "WR8": _v(x1=dict(stop=0.20)),
    "FK": _v(fk=RD.FK_MIN_RATIO),          # PREREG Amendment A: post-hoc, counted (21st)
}


# ------------------------------------------------------------------------------------------------ gates and order
def rank_key(minutes: int, book_pos: int, order: str = "htf") -> tuple:
    """Same-bar ranking (LiquidityRules.rankCandidates): higher timeframe first, then the PR's book order; 'ltf' flips
    the timeframe. Pure."""
    return ((-minutes if order == "htf" else minutes), book_pos)


def gate(row, v: dict, strad_val: float, expiry: bool, fk_val: float = float("nan")) -> str | None:
    """Why a signal row is dropped before the walk (None: kept). Pure."""
    if row["short_day"]:
        return "short_day"
    if not row["room_ok"]:
        return "room"
    if expiry and not v["expiry_ok"]:
        return "expiry_day"
    if v["wick"] is not None and not SG.passes_wick(row["o"], row["h"], row["l"], row["c"], row["side"], v["wick"]):
        return "wick"
    if v["straddle"] is not None and not (np.isfinite(strad_val) and strad_val > v["straddle"]):
        return "straddle"
    if v.get("fk") is not None and not (np.isfinite(fk_val) and fk_val >= v["fk"] - 1e-12):
        return "fk"
    return None


def walk(cands: list, simulate) -> tuple[list, dict]:
    """One account, one position: `cands` sorted by (day, entry row, rank). simulate(c) -> trade dict with 'exit_row', or
    a string (why it was not taken: 'no_fill', 'account'). A candidate is 'busy' while a trade of the same day is open
    (its entry row must be after the open trade's exit row). Pure apart from `simulate`."""
    out, cnt = [], {"busy": 0, "no_fill": 0, "account": 0, "taken": 0}
    day, free_after = None, -1
    for c in cands:
        if c["day"] != day:
            day, free_after = c["day"], -1
        if c["e"] <= free_after:
            cnt["busy"] += 1
            continue
        t = simulate(c)
        if isinstance(t, str):
            cnt[t] += 1
            continue
        cnt["taken"] += 1
        out.append(t)
        free_after = t["exit_row"]
    return out, cnt


# ------------------------------------------------------------------------------------------------ statistics
def stats(tr: pd.DataFrame, col: str = "net") -> dict:
    """Trades, win rate, net, profit factor, max drawdown of the daily equity, worst month / day, day-t. Pure."""
    if tr is None or not len(tr):
        return dict(trades=0, days=0, win=None, net=0.0, pf=None, max_dd=0.0, worst_month=None, worst_day=None, day_t=None)
    x = tr[col].astype(float)
    byd = tr.groupby("day")[col].sum().sort_index()
    eq = np.r_[0.0, np.cumsum(byd.values)]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    mon = tr.assign(mo=[str(d)[:7] for d in tr.day]).groupby("mo")[col].sum()
    gw, gl = float(x[x > 0].sum()), float(-x[x <= 0].sum())
    t = (float(byd.mean() / (byd.std(ddof=1) / np.sqrt(len(byd)))) if len(byd) > 2 and byd.std(ddof=1) > 0 else None)
    return dict(trades=int(len(tr)), days=int(len(byd)), win=round(float((x > 0).mean()), 4), net=round(float(x.sum())),
                pf=(round(gw / gl, 2) if gl > 0 else None), max_dd=round(dd),
                worst_month=[str(mon.idxmin()), round(float(mon.min()))],
                worst_day=[str(byd.idxmin()), round(float(byd.min()))], day_t=(round(t, 2) if t is not None else None))


def period_of(d: date, name: str) -> bool:
    a, b = K.PERIODS[name]
    return a <= d <= b


# ------------------------------------------------------------------------------------------------ data
class Data:
    def __init__(self):
        self.op, self.strad, self.ix, self.iv = {}, {}, {}, {}
        for u in K.UNDS:
            self.op[u] = D29.load_options(u)
            self.strad[u] = RD.load_strad(u)
            self.iv[u] = RD.load_iv(u)
            M = D29.load_index(u)
            M = M[M.flag == "ok"]
            g = {}
            for d, x in M.groupby(pd.to_datetime(M.day).dt.date):
                h, l = np.full(K.N, np.nan), np.full(K.N, np.nan)
                h[x.minute.values], l[x.minute.values] = x.high.values, x.low.values
                g[d.toordinal()] = (h, l)
            self.ix[u] = g


def candidates(S: pd.DataFrame, v: dict, data: Data) -> tuple[list, dict]:
    pos = {b: i for i, b in enumerate(v["books"])}
    drops = {}
    out = []
    for r in S[S.book.isin(v["books"])].to_dict("records"):
        und = r["und"]
        d_ord = r["day"].toordinal()
        op = data.op[und]
        t = int(r["done"]) - K.OPEN_M - 1 if not r["short_day"] else -1
        sv = RD.straddle_vs_0920(data.strad[und].get(d_ord), t) if t >= 0 else np.nan
        fk = np.nan
        if v.get("fk") is not None and t >= 0:
            IH, IL = data.ix[und].get(d_ord, (np.full(K.N, np.nan), np.full(K.N, np.nan)))
            ivr = data.iv[und].get(d_ord)
            fk = RD.fk_ratio(RD.parkinson_rv_pct(IH, IL, t), float(ivr[t]) if ivr is not None else np.nan)
        why = gate(r, v, sv, d_ord in op.expiry, fk)
        if why:
            drops[why] = drops.get(why, 0) + 1
            continue
        out.append(dict(r, t=t, e=t + 1, d_ord=d_ord, strad=sv, rank=rank_key(r["minutes"], pos[r["book"]], v["order"])))
    out.sort(key=lambda c: (c["day"], c["e"], c["rank"]))
    return out, drops


def make_sim(v: dict, data: Data, spread_mult: float = 1.0):
    x = v["x1"]

    def run(c):
        und, d_ord, t = c["und"], c["d_ord"], c["t"]
        op = data.op[und]
        qty = float(K.lot(und, c["day"]))
        bse = und in K.BSE
        k = S29.strike_for(op, d_ord, t, "C" if c["side"] > 0 else "P", v["itm"], K.STEP[und])
        if k is None:
            return "no_fill"
        P = op.path(d_ord, "C" if c["side"] > 0 else "P", k)
        if P is None or not np.isfinite(P[0, t + 1]):
            return "no_fill"
        cost = SM.rt_cost(float(P[0, t + 1]), qty, bse)
        if v["exit"] == "X1":
            sq = S29.sq_row(op, d_ord)
            e, xp, xr, why = SM.x1(P, t, sq, x["stop"], x["lock_arm"], x["lock_gap"], x["tmax"], qty, spread_mult,
                                   x["be_arm"], x["tgt_rs"], cost)
        else:
            sq = K.SQ_APP_EXPIRY if d_ord in op.expiry else K.SQ_APP
            IH, IL = data.ix[und].get(d_ord, (np.full(K.N, np.nan), np.full(K.N, np.nan)))
            fx = int(c["exit_at"]) - K.OPEN_M if np.isfinite(c["exit_at"]) else -1
            e, xp, xr, why = SM.app(P, IH, IL, t, c["side"], c["level"], c["target"], K.IDX_STOP[und], fx, sq, qty,
                                    spread_mult, cost, bse)
        if not np.isfinite(e):
            return "no_fill"
        buy_ch = float(S29.COSTS.charge(True, np.array([e]), np.array([qty]), bse=bse)[0])
        if v["account"] and e * qty + buy_ch > K.ACCOUNT:
            return "account"
        net = float(S29.net(np.array([e]), np.array([xp]), np.array([qty]), bse)[0])
        return dict(day=c["day"], entry_time=f"{(K.OPEN_M + t + 1) // 60:02d}:{(K.OPEN_M + t + 1) % 60:02d}",
                    und=und, book=c["book"], minutes=int(c["minutes"]), side=int(c["side"]), strike=float(k),
                    lots=1, qty=qty, entry=float(e), exit=float(xp), exit_row=int(xr), net=net,
                    exit_reason=SM.REASONS.get(int(why), str(why)), straddle_vs_0920=float(c["strad"]))
    return run


def run_variant(name: str, S: pd.DataFrame, data: Data) -> tuple[pd.DataFrame, dict]:
    v = VARIANTS[name]
    cands, drops = candidates(S, v, data)
    trades, cnt = walk(cands, make_sim(v, data, 1.0))
    run2 = make_sim(dict(v, account=False), data, 2.0)
    byid = {(c["day"], c["e"], c["book"]): c for c in cands}
    for t in trades:
        c = byid[(t["day"], int(_row_of(t["entry_time"])), t["book"])]
        t2 = run2(c)
        t["net_2x"] = t2["net"] if isinstance(t2, dict) else np.nan
    tr = pd.DataFrame(trades)
    info = dict(signals=int(len(S[S.book.isin(v["books"]) & ~S.short_day])), short_day_books=int(S[S.book.isin(v["books"]) & S.short_day].shape[0]),
                drops=drops, walk=cnt)
    return tr, info


def _row_of(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m) - K.OPEN_M


def summarise(tr: pd.DataFrame) -> dict:
    out = {}
    for p in K.PERIODS:
        x = tr[tr.day.map(lambda d: period_of(d, p))] if len(tr) else tr
        s = stats(x)
        s2 = stats(x, "net_2x") if len(x) else stats(None)
        s.update(net_2x=s2["net"], pf_2x=s2["pf"])
        s["per_index"] = {u: {k: stats(x[x.und == u])[k] for k in ("trades", "win", "net")}
                          for u in sorted(x.und.unique())} if len(x) else {}
        if p in ("claim", "all") and len(x):
            s["exit_reasons"] = x.exit_reason.value_counts().to_dict()
            s["per_book"] = {b: {k: stats(x[x.book == b])[k] for k in ("trades", "win", "net")}
                             for b in sorted(x.book.unique())}
        out[p] = s
    return out


def main(names=None):
    S = pd.read_parquet(K.OUT / "signals.parquet")
    S["day"] = pd.to_datetime(S.day).dt.date
    S["short_day"] = S.short_day.astype(bool)
    data = Data()
    res = {}
    for n in names or VARIANTS:
        tr, info = run_variant(n, S, data)
        if len(tr):
            tr.drop(columns=["exit_row"]).to_parquet(K.OUT / f"liq_trades_{n}.parquet", index=False)
        res[n] = dict(info=info, **summarise(tr))
        c = res[n]["claim"]
        print(n, c["trades"], c["win"], c["net"], c["net_2x"], c["pf"], c["max_dd"], c["worst_month"], c["day_t"], flush=True)
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r196_liq.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main(sys.argv[1:] or None)
