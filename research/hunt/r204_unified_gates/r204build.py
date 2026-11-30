"""R204 candidate tables (PREREG.md, Amendment A): every R72 5m break (all five indices traded) and every Liquidity 15 / 30
minute signal, with R196's gate values, priced under X1 by R198's simulator for each pricing setting. One process per era,
because R196 / R29 read their paths at import.

    python3 -I research/hunt/r204_unified_gates/r204build.py insample   # 21 Nov 2024 - 13 Nov 2026 -> <OUT>/cands_insample.parquet
    python3 -I research/hunt/r204_unified_gates/r204build.py unseen     # 1 Aug 2021 - 31 Dec 2023 (read once) -> cands_unseen.parquet

R196 / R197 / R198 / R199 modules are imported, never edited. Signal source: the index (R72: the five indices' 5-minute
bars; Liquidity: the index's 15 / 30-minute candles). Only the ATM option is bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import date
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r204cfg as K  # noqa: E402
import r204rules as RU  # noqa: E402

H = K.HUNT
R196 = H / "r196_pr19_reproduce"
for p in (K.ROOT / "research", K.ROOT, H / "r29", H / "r72", H / "r195_pr19_forward", H / "h4", R196 / "r72", R196 / "liq",
          H / "r198_gap_overlap"):
    if str(p) not in sys.path:
        sys.path.insert(1, str(p))

M = {}          # modules, filled by setup()


def setup(era: str):
    """Point R196's modules at the era (env before import, window after; R198's setup for era a), then import them."""
    if era == "a":
        os.environ["R198_LAKE"] = str(K.ERA_A_LAKE)
        os.environ["R198_OUT"] = str(K.ERA_A_OUT)
        spec = importlib.util.spec_from_file_location("r198unseen_cfg", H / "r198_pr19_unseen" / "r198cfg.py")
        U = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(U)
        U.setup_r72()
        KL = U.setup_liq()
        first, last = K.UNSEEN_FIRST, K.UNSEEN_LAST
    else:
        import liq196cfg as KL
        import r196cfg  # noqa: F401
        first, last = K.IN_FIRST, K.IN_LAST
    import liq196data as RD
    import liq196signals as SG
    import liq196study as LS
    import r195rules as RR
    import r196rules as R
    import r196study as RS
    import r29data as D29
    import r72rules as P72
    import r198sim as SM            # r198_gap_overlap's simulator (R29 X1 with R198's switches)
    import sim as S29
    M.update(KL=KL, RD=RD, SG=SG, LS=LS, RR=RR, R=R, RS=RS, D29=D29, P72=P72, SM=SM, S29=S29, first=first, last=last,
             era=era)
    assert Path(KL.K29.LAKE) == (K.ERA_A_LAKE if era == "a" else K.R196_OUT.parent / "r186ext_nov" / "lake_joined"), KL.K29.LAKE
    return M


# ------------------------------------------------------------------------------------------------ R72
def r72_candidates(data) -> list:
    """R196 `r196study.candidates`, rule for rule, with every one of the five indices traded (BANKNIFTY too) and the ATM IV
    of R196's Liquidity grid (the same rule as R72's). Window and day range from the era."""
    RS, R, RR, P72, S29, K29 = M["RS"], M["R"], M["RR"], M["P72"], M["S29"], M["KL"].K29
    bars, mins = {}, {}
    for u in K.UNDS:
        d, m, o, h, l, c = RS.index_minutes(u)
        bars[u] = R.bars5(d, m, o, h, l, c)
        mins[u] = (d, m, c)
    panel = P72.Panel({u: (b[0], b[1], b[2], b[3], b[4], b[5]) for u, b in bars.items()})
    brk4 = P72.breadth_breakout(panel, 4)
    f, la = M["first"].toordinal(), M["last"].toordinal()
    out = []
    for u in K.UNDS:
        D, B, O, H_, L, C = bars[u]
        op = data.op[u]
        if op is None:
            continue
        strad, ivg = data.strad[u], data.iv[u]
        md, mm, mc = mins[u]
        day_rows = {}
        starts = np.r_[0, np.flatnonzero(np.diff(md)) + 1]
        ends = list(starts[1:]) + [len(md)]
        for s, e in zip(starts, ends):
            day_rows[int(md[s])] = (s, e)
        for i, side, _inval in brk4[u]:
            d = int(D[i])
            er = 5 * (int(B[i]) + 1)
            if d < f or d > la or not (5 <= er <= 355):
                continue
            t = er - 1
            sd = "C" if side > 0 else "P"
            brk = RR.break_strength(H_, L, C, i, side)
            wick = RR.opposing_wick(O[i], H_[i], L[i], C[i], side)
            stv = R.straddle_vs_0920(strad.get(d), t)
            semi = None
            se = day_rows.get(d)
            if se is not None:
                a, b = se
                sel = mm[a:b] <= t
                semi = R.semi_vol_pct(mc[a:b][sel], side)
            iv = ivg.get(d)
            ivt = float(iv[t]) if iv is not None and iv[t] == iv[t] else None
            fk = R.fk_ratio(semi, ivt)
            k = S29.strike_for(op, d, t, sd, 0, K29.STEP[u])
            out.append(dict(arm="R72", und=u, book="R72", minutes=5, day=date.fromordinal(d), d_ord=d, t=t, e=er,
                            side=int(side), brk=brk, wick=wick, strad=stv, fk=fk, strike=k, expiry=d in op.expiry,
                            sq=S29.sq_row(op, d), bse=u in K29.BSE, rank=-(brk if brk is not None else -1e9)))
    return out


# ------------------------------------------------------------------------------------------------ Liquidity
def _sig_job(args):
    und, books = args
    return M["SG"].index_signals(und, books)


def liq_signals() -> "pd.DataFrame":
    """The 10 books' signals: in sample R196's signals.parquet (15 m books, FIN30) + R197's signals_extra (the other 30 m
    books, FIN15); era a R199's signals10 (R196's code on era a) + the same `index_signals` run here for the five books it
    lacks (and FIN30 again, as a parity check against R199's)."""
    if M["era"] == "in":
        S = pd.concat([pd.read_parquet(K.R196_OUT / "signals.parquet"),
                       pd.read_parquet(K.R197_OUT / "signals_extra.parquet")], ignore_index=True)
        par = None
    else:
        p = K.OUT / "signals_extra_a.parquet"
        jobs = [("FINNIFTY", {"FIN15": ("FINNIFTY", 15), "FIN30": ("FINNIFTY", 30)}),
                ("MIDCPNIFTY", {"MID30": ("MIDCPNIFTY", 30)}), ("NIFTY", {"NIFTY30": ("NIFTY", 30)}),
                ("SENSEX", {"SENSEX30": ("SENSEX", 30)}), ("BANKNIFTY", {"BN30": ("BANKNIFTY", 30)})]
        if p.exists():
            X = pd.read_parquet(p)
        else:
            with Pool(4) as pool:
                X = pd.concat(pool.map(_sig_job, jobs), ignore_index=True)
            X.to_parquet(p, index=False)
        A = pd.read_parquet(K.R199_SIGNALS_A)
        X["day"] = pd.to_datetime(X.day).dt.date
        A["day"] = pd.to_datetime(A.day).dt.date
        mine, ref = X[X.book == "FIN30"], A[A.book == "FIN30"]
        par = dict(fin30_mine=int(len(mine)), fin30_r199=int(len(ref)), fin30_equal=RU.signals_equal(mine, ref))
        S = pd.concat([A, X[X.book != "FIN30"]], ignore_index=True)
    S["day"] = pd.to_datetime(S.day).dt.date
    S["short_day"] = S.short_day.astype(bool)
    S = S[S.book.isin(list(K.LIQ_BOOKS)) & (S.day >= M["first"]) & (S.day <= M["last"])].reset_index(drop=True)
    return S, par


def liq_candidates(S, data) -> tuple[list, dict]:
    """R196's Liquidity candidates (room, no expiry day, sessions >= 300 minutes) of the 10 books, with the wick, straddle
    and FK Parkinson ratio (R196's functions) and the ATM strike."""
    LS, RD, SG, S29, KL = M["LS"], M["RD"], M["SG"], M["S29"], M["KL"]
    v = LS._v(books=tuple(K.LIQ_BOOKS), wick=None, straddle=None)
    cands, drops = LS.candidates(S, v, data)
    out = []
    for c in cands:
        und, d, t = c["und"], c["d_ord"], c["t"]
        op = data.op[und]
        IH, IL = data.ix[und].get(d, (np.full(KL.N, np.nan), np.full(KL.N, np.nan)))
        ivr = data.iv[und].get(d)
        fk = RD.fk_ratio(RD.parkinson_rv_pct(IH, IL, t), float(ivr[t]) if ivr is not None else np.nan)
        sd = "C" if c["side"] > 0 else "P"
        k = S29.strike_for(op, d, t, sd, 0, KL.STEP[und]) if op is not None else None
        out.append(dict(arm="LIQ", und=und, book=c["book"], minutes=int(c["minutes"]), day=c["day"], d_ord=d, t=t,
                        e=t + 1, side=int(c["side"]), brk=None,
                        wick=SG.opposing_wick(c["o"], c["h"], c["l"], c["c"], int(c["side"])), strad=c["strad"],
                        fk=None if not np.isfinite(fk) else float(fk), strike=k, expiry=False,
                        sq=S29.sq_row(op, d) if op is not None else 365, bse=und in KL.BSE,
                        rank=-int(c["minutes"]) * 100 + K.BOOK_POS[c["book"]]))
    return out, drops


# ------------------------------------------------------------------------------------------------ pricing
def price_all(cands: list, data, names) -> "pd.DataFrame":
    """X1 under each pricing setting at 1x and 2x: entry, exit, exit row, qty and nets at 1, 2 and 3 lots."""
    SM, K29 = M["SM"], M["KL"].K29
    rows = []
    for c in cands:
        r = {k: v for k, v in c.items()}
        sd = "C" if c["side"] > 0 else "P"
        op = data.op[c["und"]]
        paths = {0: None if c["strike"] is None else op.path(c["d_ord"], sd, c["strike"])}
        for name in names:
            pc = K.PRICING[name]
            itm = int(pc.get("itm", 0))
            if itm not in paths:               # Amendment B: the 1-ITM strike (R29 strike_for, itm steps in the money)
                k = M["S29"].strike_for(op, c["d_ord"], c["t"], sd, itm, K29.STEP[c["und"]])
                paths[itm] = None if k is None else op.path(c["d_ord"], sd, k)
            P = paths[itm]
            qty = float(K29.LOTS[c["und"]][-1][1] if pc["lots"] == "current" else K29.lot(c["und"], c["day"]))
            res = {}
            for mult in (1.0, 2.0):
                if P is None:
                    res[mult] = None
                    continue
                en, ex, xr, why = SM.run_x1(P, c["t"], c["sq"], qty, pc, mult)
                res[mult] = None if not np.isfinite(en) else (float(en), float(ex), int(xr), int(why))
            a, b = res[1.0], res[2.0]
            r[f"{name}_ok"] = a is not None
            r[f"{name}_qty"] = qty
            if a is None:
                for k_ in ("entry", "exit", "xr", "why"):
                    r[f"{name}_{k_}"] = np.nan if k_ != "xr" else -1
                for L in (1, 2, 3):
                    r[f"{name}_net{L}"] = np.nan
                    r[f"{name}_net{L}_2x"] = np.nan
                continue
            r[f"{name}_entry"], r[f"{name}_exit"], r[f"{name}_xr"], r[f"{name}_why"] = a
            b = b if b is not None else a              # R196: a trade that would not fill at 2x keeps its 1x price
            ch = (lambda buy, px, q, _m=pc["charges"]: SM.charge(buy, px, q, c["d_ord"], c["bse"], _m))
            for L in (1, 2, 3):
                r[f"{name}_net{L}"] = RU.net_lots(a[0], a[1], qty, L, ch)
                r[f"{name}_net{L}_2x"] = RU.net_lots(b[0], b[1], qty, L, ch)
        rows.append(r)
    df = pd.DataFrame(rows)
    return df


# ------------------------------------------------------------------------------------------------ parity (in sample)
def parity_insample(df) -> dict:
    """R72: our Ex-BN str + brk + wick candidates vs R197's r72_cands (R196's code); Liquidity: ours vs R197's audit of the
    15 books (R196's code, no wick / straddle gate). Nets compared with app charges (R196 / R197 used them)."""
    out = {}
    r = pd.read_parquet(K.R197_OUT / "r72_cands.parquet")
    r["day"] = pd.to_datetime(r.day).dt.date
    r = r[(r.day >= K.IN_FIRST) & (r.day <= K.IN_LAST)].add_prefix("r_")
    mine = df[(df.arm == "R72") & df.und.isin(K.EX_BN)].copy()
    mine = mine[[RU.r72_keep(a, b, c, None, ("str", "brk", "wick")) for a, b, c in zip(mine.brk, mine.wick, mine.strad)]]
    j = mine.merge(r, left_on=["und", "day", "e", "side"], right_on=["r_und", "r_day", "r_er", "r_side"], how="outer",
                   indicator=True)
    both = j[j._merge == "both"]
    ok = both[both.s_app_charges_ok.astype(bool) & both.r_ok.astype(bool)]
    out["r72"] = dict(ours=int(len(mine)), r197=int(len(r)), matched=int(len(both)),
                      strike_same=int((both.strike.astype(float) == both.r_strike.astype(float)).sum()),
                      brk_max_diff=float(np.nanmax(np.abs(both.brk.astype(float) - both.r_brk.astype(float)))),
                      fk_max_diff=float(np.nanmax(np.abs(both.fk.astype(float) - both.r_fk_r196.astype(float)))),
                      fk_known_same=int((both.fk.notna() == both.r_fk_r196.notna()).sum()),
                      net_app_compared=int(len(ok)),
                      net_app_max_diff=float(np.nanmax(np.abs(ok.s_app_charges_net1 - ok.r_net.astype(float)))))
    a = pd.read_parquet(K.R197_OUT / "liq_audit.parquet")
    a["day"] = pd.to_datetime(a.day).dt.date
    a = a[a.book.isin(list(K.LIQ_BOOKS)) & (a.day >= K.IN_FIRST) & (a.day <= K.IN_LAST)].add_prefix("a_")
    ml = df[df.arm == "LIQ"]
    j = ml.merge(a, left_on=["book", "day", "e", "side"], right_on=["a_book", "a_day", "a_er", "a_side"], how="outer",
                 indicator=True)
    both = j[j._merge == "both"]
    f = both[both.s_app_charges_ok.astype(bool) & both.a_ok.astype(bool)]
    out["liq"] = dict(ours=int(len(ml)), r197_audit=int(len(a)), matched=int(len(both)),
                      strad_max_diff=float(np.nanmax(np.abs(both.strad.astype(float) - both.a_strad.astype(float)))),
                      fk_max_diff=float(np.nanmax(np.abs(both.fk.astype(float) - both.a_fk30.astype(float)))),
                      fk_known_same=int((both.fk.notna() == both.a_fk30.notna()).sum()),
                      net_app_compared=int(len(f)),
                      net_app_max_diff=float(np.nanmax(np.abs(f.s_app_charges_net1 - f.a_net.astype(float)))),
                      note="R197's ok includes R196's Rs 56k check; nets compared where both filled")
    return out


# ------------------------------------------------------------------------------------------------ commands
def build(era: str):
    setup("a" if era == "unseen" else "in")
    M["era"] = "a" if era == "unseen" else "in"
    K.OUT.mkdir(parents=True, exist_ok=True)
    data = M["LS"].Data()
    S, par_sig = liq_signals()
    lc, drops = liq_candidates(S, data)
    rc = r72_candidates(data)
    names = list(K.PRICING) if era == "insample" else ["base"]
    df = price_all(rc + lc, data, names)
    df["strike"] = df.strike.astype(float)
    df["brk"] = df.brk.astype(float)
    df["fk"] = df.fk.astype(float)
    df.to_parquet(K.OUT / f"cands_{era}.parquet", index=False)
    info = dict(era=era, r72_candidates=len(rc), liq_signals=int(len(S)), liq_candidates=len(lc), liq_drops=drops,
                signal_parity=par_sig, r72_no_strike=int(sum(c["strike"] is None for c in rc)),
                liq_no_strike=int(sum(c["strike"] is None for c in lc)),
                first=str(M["first"]), last=str(M["last"]))
    if era == "insample":
        info["parity"] = parity_insample(df)
    (K.OUT / f"build_{era}.json").write_text(json.dumps(info, indent=1, default=str))
    print(json.dumps(info, indent=1, default=str), flush=True)


if __name__ == "__main__":
    cmd = (sys.argv[1:] or [""])[0]
    if cmd == "insample":
        build("insample")
    elif cmd == "unseen":
        RU.guard_unseen()               # writes results/UNSEEN_READ (UTC first) or refuses a second read
        build("unseen")
    else:
        sys.exit(__doc__)
