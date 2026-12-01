"""R213 family U baseline (PREREG_U.md): Liquidity 15+5 as the app runs it (R202's chain, line for line) on a window's
day stores, the 2x reprice (R212's method: fills and breakeven levels at SLIP2), each walked trade's 1-ITM path, the
candidates' wick facts, and every candidate's 1x / 2x priced row (for gates that re-walk).

    python3 research/hunt/r213_liq_enhance/U/u_run.py parity   # 20 Nov 2024 - 31 Mar 2025 vs R202 / R212's LIQ trades
    python3 research/hunt/r213_liq_enhance/U/u_run.py unseen   # needs results/UNSEEN_READ; 2 Aug 2021 - 19 Nov 2024

Output (outside git): ~/.cache/iraalgo/r213/U/<window>/trades.parquet, paths.npz, cands.pkl, info.json.
Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import pickle
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import u_env as UE  # noqa: E402

FLAG = HERE / "results" / "UNSEEN_READ"
R202 = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R212 = Path("~/.cache/iraalgo/r212/today_lots.npz").expanduser()
LOCK = "LBE"


def listed_itm(keys, side: str, atm: float, step: float):
    """PREREG_U strike gap: the nearest listed strike one step or more in the money (call: highest <= ATM - step; put:
    lowest >= ATM + step) among the day's listed (side, strike) keys; None if there is none."""
    ks = np.array(sorted(k for s, k in keys if s == side), float)
    if side == "C":
        c = ks[ks <= atm - step + 1e-9]
        return float(c.max()) if len(c) else None
    c = ks[ks >= atm + step - 1e-9]
    return float(c.min()) if len(c) else None


def fix_strikes(units: list, load, steps: dict, seen_from: date) -> set:
    """On days before seen_from only: a candidate whose named 1-ITM strike is not listed that day takes the listed one
    (listed_itm, ATM = the signal's own: strike + step for a call, strike - step for a put). Reads only the day's listed
    keys. Mutates the candidates; returns the changed (und, day, er, side) set."""
    log = set()
    for key, cands, _, _ in units:
        und, d = key[0], key[1]
        if d >= seen_from:
            continue
        D = load(und)[d]
        for c in cands:
            if (c["side"], float(c["strike"])) in D.con:
                continue
            st = float(steps[und])
            atm = float(c["strike"]) + st if c["side"] == "C" else float(c["strike"]) - st
            k2 = listed_itm(D.con.keys(), c["side"], atm, st)
            if k2 is not None:
                c["strike_named"] = float(c["strike"])
                c["strike"] = k2
                log.add((und, d, int(c["er"]), c["side"]))
    return log


def tag(pr: list) -> None:
    for g, row in enumerate(pr):
        for j, r in enumerate(row):
            if r is not None:
                r["_gj"] = (g, j)


def run(window: str) -> dict:
    if window == "unseen" and not FLAG.exists():
        raise PermissionError("write results/UNSEEN_READ first (u_study.py flag): the unseen years are read once")
    lo, hi = UE.setup(window)
    import r186study as Z
    import r195rules as RR
    import r195study as R195
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E
    import r51cfg
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    ex = S6.exits("LIQ")
    load = M["r51data"].load
    uL = S6.units("LIQ", lo, hi)
    fb = fix_strikes(uL, load, r51cfg.STEP, UE.SEEN_FROM)
    aL, _ = R7.apply_rule("LIQ", uL, None)
    pr1 = Z.priced("LIQ", aL, 1, lock=LOCK)
    E.SLIP = tuple(E.SLIP2)
    try:
        pr2 = Z.priced("LIQ", aL, 1, lock=LOCK)
    finally:
        E.SLIP = tuple(E.SLIP1)
    tag(pr1)
    walked = [t for t in S6.walk("LIQ", aL, pr1) if lo <= t["day"] <= hi]
    info = dict(window=window, lo=str(lo), hi=str(hi), units=len(aL), candidates=sum(len(u[1]) for u in aL),
                walked=len(walked), itm_fallback_candidates=len(fb))
    nofill, ncand, nday = Counter(), Counter(), Counter()
    for (key, cands, _, _), row in zip(aL, pr1):
        for c, t in zip(cands, row):
            ncand[f"{key[0]} {key[1].year}"] += 1
            if t is None:
                nofill[f"{key[0]} {key[1].year}"] += 1
    for u in UE.LIQ_UNDS:
        days = load(u)
        for d in days:
            if lo <= d <= hi:
                D = days[d]
                nday[f"{u} {d.year} index_days"] += 1
                nday[f"{u} {d.year} expiry_days"] += int(bool(D.expiry))
                nday[f"{u} {d.year} option_days"] += int(len(D.con) > 0)
    info["candidates_by_index_year"] = dict(sorted(ncand.items()))
    info["nofill_by_index_year"] = dict(sorted(nofill.items()))
    info["days_by_index_year"] = dict(sorted(nday.items()))
    # every candidate: wick, fallback, 1x / 2x priced rows (gates that re-walk use these; no stores needed then)
    crow = []
    for g, (key, cands, _, _) in enumerate(aL):
        D = load(key[0])[key[1]]
        for j, c in enumerate(cands):
            s = 1 if c["side"] == "C" else -1
            bar = R195.liq_bar(D, int(c["er"]), int(c["book"]))
            crow.append(dict(g=g, j=j, und=key[0], day=key[1], book=int(c["book"]), er=int(c["er"]), side=c["side"],
                             strike=float(c["strike"]), wick=np.nan if bar is None else RR.opposing_wick(*bar, s),
                             filled=pr1[g][j] is not None,
                             itm_fallback=(key[0], key[1], int(c["er"]), c["side"]) in fb))
    lite = [(key, cands, None, how) for key, cands, _, how in aL]
    out = UE.UC / window
    out.mkdir(parents=True, exist_ok=True)
    (out / "cands.pkl").write_bytes(pickle.dumps(dict(units=lite, pr1=pr1, pr2=pr2, cands=crow),
                                                 protocol=pickle.HIGHEST_PROTOCOL))
    rows = []
    n = len(walked)
    Pth = np.full((n, 5, 375), np.nan, np.float32)
    epoch = date(1970, 1, 1).toordinal()
    wick_of = {(c["und"], c["day"], c["er"], c["side"], c["book"]): c["wick"] for c in crow}
    for i, t in enumerate(walked):
        g, j = t["_gj"]
        t2 = pr2[g][j]
        assert t2 is not None and int(t2["er"]) == int(t["er"]), (t, t2)
        u, d = t["und"], t["day"]
        D = load(u)[d]
        Pth[i] = D.contract(t["side"], t["strike"])
        rows.append(dict(und=u, day=d, book=int(t["book"]), side=t["side"], strike=float(t["strike"]), er=int(t["er"]),
                         er_sig=int(t["er_sig"]), xr=int(t["xr"]), why=str(t.get("why")), qty=float(t["qty"]),
                         rE=float(t["rE"]), net1=float(t["net"]), net2=float(t2["net"]), xr2=int(t2["xr"]),
                         why2=str(t2.get("why")), sq=int(E.sq_row(D, ex)), dn=d.toordinal() - epoch,
                         expiry=bool(D.expiry), g=g, j=j,
                         wick=wick_of.get((u, d, int(t["er_sig"]), t["side"], int(t["book"])), np.nan),
                         itm_fallback=(u, d, int(t["er_sig"]), t["side"]) in fb))
    df = pd.DataFrame(rows)
    df.to_parquet(out / "trades.parquet", index=False)
    np.savez_compressed(out / "paths.npz", P=Pth)
    if window == "parity":
        info["parity"] = parity(df, lo, hi)
    (out / "info.json").write_text(json.dumps(info, indent=1, default=str))
    print(json.dumps({k: v for k, v in info.items() if "by_index" not in k}, default=str), flush=True)
    return info


def parity(df: pd.DataFrame, lo: date, hi: date) -> dict:
    """Multiset match (two books can hold the same contract at the same minute): (und, day, side, strike, er) with the 1x
    net (R202) and the 2x net (R212, levels at SLIP2), each to the paisa."""
    from collections import Counter as Cn
    allr = json.loads(R202.read_text())["LIQ"]
    z = np.load(R212)
    n2 = z["LIQ_net_s2_1"]
    assert len(n2) == len(allr)
    ref = [(r, float(n2[i])) for i, r in enumerate(allr) if lo <= date.fromisoformat(r["day"]) <= hi]
    a = Cn((r["und"], r["day"], r["side"], float(r["strike"]), int(r["er"]), round(r["net"], 2), round(x2, 2))
           for r, x2 in ref)
    b = Cn((r.und, str(r.day), r.side, float(r.strike), int(r.er), round(r.net1, 2), round(r.net2, 2))
           for r in df.itertuples())
    return dict(r202_trades=len(ref), mine=len(df), matched=sum((a & b).values()), only_r202=sum((a - b).values()),
                only_mine=sum((b - a).values()), sum_r202_x1=round(sum(r["net"] for r, _ in ref)),
                sum_mine_x1=round(float(df.net1.sum())), sum_r212_x2=round(sum(x for _, x in ref)),
                sum_mine_x2=round(float(df.net2.sum())))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] and a[0] in UE.WINDOWS:
        run(a[0])
    else:
        sys.exit(__doc__)
