"""R197 (fk_liq) tables: every candidate of both arms, priced once by R196 / R29's code, with the FK ratios at each window
and Suite 3's filter facts. Outside git: <R197_OUT>/r72_cands.parquet, liq_cands.parquet, liq_audit.parquet.

    python3 -I research/hunt/r197_gemini_catalogue/fk_liq/r197build.py [r72|liq|audit ...]

Needs R196's tables in ~/.cache/iraalgo/r196 (option tables, straddle and IV grids, signals.parquet). Signal source: the
index; only the ATM option is bought. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import r197cfg as K
import r197rules as R
import liq196cfg as KL
import liq196data as RD
import liq196signals as SG
import liq196study as ST
import r196rules as R72R
import r196study as S72
import r29data as D29


# ------------------------------------------------------------------------------------------------ R72 arm
def build_r72() -> pd.DataFrame:
    cands = S72.candidates()
    pool = [c for c in cands if S72.keep(c, ("str", "brk", "wick"))]
    r1, r2 = S72.price(pool, "X1", 1.0), S72.price(pool, "X1", 2.0)
    closes = {}
    for u in K72_EXEC():
        d, m, o, h, l, c = S72.index_minutes(u)
        starts = np.r_[0, np.flatnonzero(np.diff(d)) + 1]
        closes[u] = {int(d[s]): (m[s:e], c[s:e]) for s, e in zip(starts, np.r_[starts[1:], len(d)])}
    ivs = {u: S72._grid("r72_iv", u) for u in K72_EXEC()}
    rows = []
    for c, a, b in zip(pool, r1, r2):
        side = 1 if c["side"] == "C" else -1
        mm, cc = closes[c["und"]].get(c["day"], (np.zeros(0, int), np.zeros(0)))
        cl = cc[mm <= c["t"]]
        iv = ivs[c["und"]].get(c["day"])
        ivt = float(iv[c["t"]]) if iv is not None and np.isfinite(iv[c["t"]]) else None
        row = dict(arm="R72", und=c["und"], day=date.fromordinal(c["day"]), er=c["er"], t=c["t"], side=side,
                   brk=c["brk"], wick=c["wick"], strad=c["str"], strike=c["strike"], qty=float(c["qty"]),
                   expiry=bool(c["expiry"]), fk_r196=c["fk"], ok=bool(a.get("filled", False)),
                   entry=a.get("entry", np.nan), exit=a.get("exit", np.nan), exit_row=a.get("exit_row", -1),
                   net=a.get("net", np.nan), cost=a.get("cost", np.nan),
                   net_2x=(b.get("net") if b.get("filled") else a.get("net", np.nan)))
        for w in K.WINDOWS:
            semi = R72R.semi_vol_pct(cl, side, window=w, min_bars=R.min_bars_for(w))
            fk = R72R.fk_ratio(semi, ivt)
            row[f"fk{w}"] = np.nan if fk is None else fk
        rows.append(row)
    df = pd.DataFrame(rows)
    df["order"] = -df.brk.astype(float).fillna(-1e9)
    return df


def K72_EXEC():
    return K.K72.EXEC


# ------------------------------------------------------------------------------------------------ Liquidity
_DATA = None


def data() -> ST.Data:
    global _DATA
    if _DATA is None:
        _DATA = ST.Data()
    return _DATA


def priced_liq(S: pd.DataFrame, v: dict) -> pd.DataFrame:
    """Every gated candidate of variant `v` priced at 1x (with the Rs 56k check) and 2x, plus Parkinson FK ratios."""
    dt = data()
    cands, drops = ST.candidates(S, v, dt)
    sim1 = ST.make_sim(v, dt, 1.0)
    sim2 = ST.make_sim(dict(v, account=False), dt, 2.0)
    rows = []
    for c in cands:
        a, b = sim1(c), sim2(c)
        und, d_ord, t = c["und"], c["d_ord"], c["t"]
        IH, IL = dt.ix[und].get(d_ord, (np.full(KL.N, np.nan), np.full(KL.N, np.nan)))
        ivr = dt.iv[und].get(d_ord)
        ivt = float(ivr[t]) if ivr is not None else np.nan
        row = dict(arm="LIQ", und=und, book=c["book"], minutes=int(c["minutes"]), day=c["day"], d_ord=d_ord, t=t,
                   er=t + 1, side=int(c["side"]), o=c["o"], h=c["h"], l=c["l"], c=c["c"], strad=c["strad"],
                   rank_min=-int(c["minutes"]), ok=isinstance(a, dict),
                   why=(a if isinstance(a, str) else "taken"),
                   entry=(a["entry"] if isinstance(a, dict) else np.nan),
                   exit_row=(a["exit_row"] if isinstance(a, dict) else -1),
                   net=(a["net"] if isinstance(a, dict) else np.nan),
                   net_2x=(b["net"] if isinstance(b, dict) else (a["net"] if isinstance(a, dict) else np.nan)),
                   qty=(a["qty"] if isinstance(a, dict) else np.nan), strike=(a["strike"] if isinstance(a, dict) else np.nan),
                   cost=(a["entry"] * a["qty"] if isinstance(a, dict) else np.nan))
        for w in K.WINDOWS:
            row[f"fk{w}"] = RD.fk_ratio(RD.parkinson_rv_pct(IH, IL, t, w, R.min_bars_for(w)), ivt)
        rows.append(row)
    return pd.DataFrame(rows), drops


def load_signals() -> pd.DataFrame:
    S = pd.read_parquet(KL.OUT / "signals.parquet")
    S["day"] = pd.to_datetime(S.day).dt.date
    S["short_day"] = S.short_day.astype(bool)
    return S


def build_liq() -> pd.DataFrame:
    S = load_signals()
    v = ST.VARIANTS["A"]
    df, drops = priced_liq(S, v)
    pos = {b: i for i, b in enumerate(v["books"])}
    df["order"] = [ST.rank_key(m, pos[b], "htf")[0] * 100 + pos[b] for m, b in zip(df.minutes, df.book)]
    return df


def extra_signals() -> pd.DataFrame:
    p = K.OUT / "signals_extra.parquet"
    if p.exists():
        S = pd.read_parquet(p)
        S["day"] = pd.to_datetime(S.day).dt.date
        return S
    parts = []
    for u in sorted({u for u, _ in K.EXTRA_BOOKS.values()}):
        books = {b: ut for b, ut in K.EXTRA_BOOKS.items() if ut[0] == u}
        parts.append(SG.index_signals(u, books))
        print("extra signals", u, flush=True)
    S = pd.concat(parts, ignore_index=True)
    S.to_parquet(p)
    S["day"] = pd.to_datetime(S.day).dt.date
    return S


def nifty_ema_table() -> dict:
    """{(day ordinal, 5-minute bar b): (close, EMA20)} of NIFTY's continuous 5-minute bars (R196 bars5), from 20 Jun 2024."""
    d, m, o, h, l, c = S72.index_minutes("NIFTY")
    D, B, O, H, L, C = R72R.bars5(d, m, o, h, l, c)
    E = R.ema(C, 20)
    return {(int(a), int(b)): (float(x), float(e)) for a, b, x, e in zip(D, B, C, E)}


def ema_lookup(tab: dict, d_ord: int, done_row: int):
    """The last NIFTY 5-minute bar of day d_ord that ends at or before row `done_row` (bar b ends at row 5(b+1))."""
    b = done_row // 5 - 1
    while b >= 0:
        if (d_ord, b) in tab:
            return tab[(d_ord, b)]
        b -= 1
    return (np.nan, np.nan)


def oi_table(und: str, keys: set) -> dict:
    """{(day ordinal, side 'C'/'P', strike): (375,) OI} for the wanted keys, from the lake's nearest-expiry files."""
    out = {}
    if not keys:
        return out
    days = {k[0] for k in keys}
    for p in sorted(KL.LAKE.glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "side", "strike", "oi"])
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        o = o[o.d.isin(days)]
        if not len(o):
            continue
        o["s"] = o.side.astype(str).str[0].str.upper()
        o = o.drop_duplicates(["d", "m", "s", "strike"], keep="first")
        o["k"] = list(zip(o.d, o.s, o.strike.astype(float)))
        o = o[o.k.isin(keys)]
        for k, g in o.groupby("k"):
            a = out.setdefault(k, np.full(KL.N, np.nan))
            a[g.m.values] = g.oi.values.astype(float)
        del o
    return out


def build_audit() -> pd.DataFrame:
    S = pd.concat([load_signals(), extra_signals()], ignore_index=True)
    S = S[S.book.isin(list(K.ALL_BOOKS))]
    books = tuple(K.ALL_BOOKS)
    v = ST._v(books=books, wick=None, straddle=None)
    df, drops = priced_liq(S, v)
    pos = {b: i for i, b in enumerate(books)}
    df["order"] = [-m * 100 + pos[b] for m, b in zip(df.minutes, df.book)]
    dt = data()
    tab = nifty_ema_table()
    ema_c, ema_e, sub, dte, oi = [], [], [], [], []
    exp_sorted = {u: np.array(sorted(dt.op[u].expiry), np.int64) for u in KL.UNDS}
    need = {}
    for r in df.itertuples():
        if np.isfinite(r.strike):
            need.setdefault(r.und, set()).add((r.d_ord, "C" if r.side > 0 else "P", float(r.strike)))
    ois = {u: oi_table(u, ks) for u, ks in need.items()}
    for r in df.itertuples():
        x, e = ema_lookup(tab, r.d_ord, r.t + 1)
        ema_c.append(x)
        ema_e.append(e)
        IH, IL = dt.ix[r.und].get(r.d_ord, (np.full(KL.N, np.nan), np.full(KL.N, np.nan)))
        a0 = max(0, r.t - r.minutes + 1)
        sub.append(R.subhl_pass(IH[a0:r.t + 1], IL[a0:r.t + 1], r.side))
        dte.append(R.dte_days(r.d_ord, exp_sorted[r.und]))
        arr = ois.get(r.und, {}).get((r.d_ord, "C" if r.side > 0 else "P", float(r.strike))) if np.isfinite(r.strike) else None
        oi.append(R.oi_unwind(arr, r.t, K.OI_LOOKBACK))
    df["nifty5_close"], df["nifty5_ema20"] = ema_c, ema_e
    df["subhl"], df["dte"], df["oi_unwind"] = sub, dte, oi
    df.attrs["drops"] = drops
    return df


def main(parts):
    K.OUT.mkdir(parents=True, exist_ok=True)
    if "r72" in parts:
        d = build_r72()
        d.to_parquet(K.OUT / "r72_cands.parquet", index=False)
        print("r72", len(d), flush=True)
    if "liq" in parts:
        d = build_liq()
        d.to_parquet(K.OUT / "liq_cands.parquet", index=False)
        print("liq", len(d), flush=True)
    if "audit" in parts:
        d = build_audit()
        d.to_parquet(K.OUT / "liq_audit.parquet", index=False)
        print("audit", len(d), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["r72", "liq", "audit"])
