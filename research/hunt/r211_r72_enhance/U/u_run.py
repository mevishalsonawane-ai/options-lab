"""R211 family U baseline (PREREG_U.md): R72 as the app runs it (R202's chain, line for line) on a window's day stores, the
2x reprice, each walked trade's 1-ITM path, and the R195 wick facts; R195's own re-walked wick form for information.

    python3 research/hunt/r211_r72_enhance/U/u_run.py parity   # 20 Nov 2024 - 31 Mar 2025 vs R202's R72 trades
    python3 research/hunt/r211_r72_enhance/U/u_run.py unseen   # needs results/UNSEEN_READ; 1 Sep 2021 - 19 Nov 2024

Output (outside git): ~/.cache/iraalgo/r211/U/<window>/trades.parquet, paths.npz, info.json. Signal source: the index;
only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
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
SLIP2 = (1.001, 0.999, 0.998, 2.0)
R202 = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
WICK_MAX = 0.35


def listed_itm(keys, side: str, atm: float, step: float):
    """PREREG_U strike gap: the nearest listed strike one step or more in the money (call: highest <= ATM - step; put:
    lowest >= ATM + step) among the day's listed (side, strike) keys; None if there is none."""
    ks = np.array(sorted(k for s, k in keys if s == side), float)
    if side == "C":
        c = ks[ks <= atm - step + 1e-9]
        return float(c.max()) if len(c) else None
    c = ks[ks >= atm + step - 1e-9]
    return float(c.min()) if len(c) else None


def patch_strike(E, steps: dict, seen_from: date, log: set):
    """Wrap R51's strike_for: on days before seen_from only, a 1-ITM strike not in the day's store becomes the listed one
    (listed_itm). Reads only the day's listed keys and the ATM at the decision row (never later minutes)."""
    orig = E.strike_for

    def strike_for(D, und, side, row, money=0):
        k = orig(D, und, side, row, money)
        if k is None or money != 1 or D.d >= seen_from or (side, float(k)) in D.con:
            return k
        st = steps[und]
        atm = k + st if side == "C" else k - st
        k2 = listed_itm(D.con.keys(), side, atm, st)
        if k2 is None:
            return k
        log.add((und, D.d, int(row) + 1, side))
        return k2

    strike_for._orig = orig
    E.strike_for = strike_for


def run(window: str) -> dict:
    if window == "unseen" and not FLAG.exists():
        raise PermissionError("write results/UNSEEN_READ first (u_study.py flag): the unseen years are read once")
    lo, hi = UE.setup(window)
    import r186study as Z
    import r186engine as RE
    import r195rules as RR
    import r195study as R195
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    E = RE.E
    import r51cfg
    fb_log: set = set()
    patch_strike(E, r51cfg.STEP, UE.SEEN_FROM, fb_log)
    ex = S6.exits("R72")
    u72 = S6.units("R72", lo, hi)
    a72, _ = R7.apply_rule("R72", u72, None)
    P = S6.picker()
    s72, h72 = P.scores("R72", u72)
    walked = S6.walk("R72", a72, Z.priced("R72", a72, 1, lock="L500"))
    kept = [t for t in walked if P.kept(t, s72, h72)]
    info = dict(window=window, lo=str(lo), hi=str(hi), units=len(u72), candidates=sum(len(u[1]) for u in u72),
                walked_before_picker=len(walked), kept=len(kept), picker_threshold=float(h72),
                scored=len(s72), itm_fallback_candidates=len(fb_log))
    # candidates with no fill (no contract / no traded open): counted by index and year
    nofill = Counter()
    pr1 = Z.priced("R72", a72, 1, lock="L500")
    for (key, cands, _, _), row in zip(a72, pr1):
        for c, t in zip(cands, row):
            if t is None:
                nofill[(key[0], key[1].year)] += 1
    info["nofill_by_index_year"] = {f"{u} {y}": n for (u, y), n in sorted(nofill.items())}
    info["candidates_by_index_year"] = dict(sorted(Counter(f"{k[0]} {k[1].year}" for k, c, _, _ in a72
                                                            for _ in c).items()))
    cand = {(k[0], k[1], int(c["er"]), c["side"]): c for k, cs, _, _ in a72 for c in cs}
    get = R195.r72_bar_lookup()
    n = len(kept)
    rows = []
    Pth = np.full((n, 5, 375), np.nan, np.float32)
    epoch = date(1970, 1, 1).toordinal()
    old = E.SLIP
    for i, t in enumerate(kept):
        u, d = t["und"], t["day"]
        D = M["r51data"].load(u)[d]
        c = cand[(u, d, int(t["er_sig"]), t["side"])]
        E.SLIP = SLIP2
        try:
            t2 = RE.price(u, D, [c], ex, 1, lock="L500")[0]
        finally:
            E.SLIP = old
        assert t2 is not None and int(t2["er"]) == int(t["er"]), (t, t2)
        C = D.contract(t["side"], t["strike"])
        Pth[i] = C
        s = 1 if t["side"] == "C" else -1
        bar, brk = get(u, d, int(t["er_sig"]), s)
        sc = s72.get((u, d, int(t["er_sig"]), t["side"]))
        rows.append(dict(und=u, day=d, side=t["side"], strike=float(t["strike"]), er=int(t["er"]),
                         er_sig=int(t["er_sig"]), xr=int(t["xr"]), why=str(t.get("why")), qty=float(t["qty"]),
                         rE=float(t["rE"]), net1=float(t["net"]), net2=float(t2["net"]), xr2=int(t2["xr"]),
                         why2=str(t2.get("why")), sq=int(E.sq_row(D, ex)), dn=d.toordinal() - epoch,
                         expiry=bool(D.expiry), score=np.nan if sc is None else float(sc),
                         wick=np.nan if bar is None else RR.opposing_wick(*bar, s),
                         brk=np.nan if brk is None else float(brk),
                         itm_fallback=(u, d, int(t["er_sig"]), t["side"]) in fb_log))
    df = pd.DataFrame(rows)
    out = UE.UC / window
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "trades.parquet", index=False)
    np.savez_compressed(out / "paths.npz", P=Pth)
    # R195's own wick form (information): breaks dropped before the walk, places re-filled, picker after, 1x and 2x
    wk = {}
    for k, cs, _, _ in a72:
        for c in cs:
            bar, _ = get(k[0], k[1], int(c["er"]), 1 if c["side"] == "C" else -1)
            wk[(k[0], k[1], int(c["er"]), c["side"])] = bar is None or RR.passes_absorption(*bar, 1 if c["side"] == "C" else -1)
    fa = R195._filtered(a72, lambda key, c: wk[(key[0], key[1], int(c["er"]), c["side"])])
    rw = [t for t in S6.walk("R72", fa, Z.priced("R72", fa, 1, lock="L500")) if P.kept(t, s72, h72)]
    candf = {(k[0], k[1], int(c["er"]), c["side"]): c for k, cs, _, _ in fa for c in cs}
    rw_rows = []
    for t in rw:
        D = M["r51data"].load(t["und"])[t["day"]]
        E.SLIP = SLIP2
        try:
            t2 = RE.price(t["und"], D, [candf[(t["und"], t["day"], int(t["er_sig"]), t["side"])]], ex, 1, lock="L500")[0]
        finally:
            E.SLIP = old
        rw_rows.append(dict(und=t["und"], day=t["day"], side=t["side"], er_sig=int(t["er_sig"]), net1=float(t["net"]),
                            net2=float(t2["net"])))
    pd.DataFrame(rw_rows).to_parquet(out / "wick_rewalk.parquet", index=False)
    info["wick_rewalk_trades"] = len(rw_rows)
    if window == "parity":
        info["parity_r202"] = parity(df, lo, hi)
    (out / "info.json").write_text(json.dumps(info, indent=1, default=str))
    print(json.dumps({k: v for k, v in info.items() if "by_index" not in k}, default=str), flush=True)
    return info


def parity(df: pd.DataFrame, lo: date, hi: date) -> dict:
    ref = [r for r in json.loads(R202.read_text())["R72"] if lo <= date.fromisoformat(r["day"]) <= hi]
    a = {(r["und"], r["day"], r["side"], float(r["strike"]), int(r["er"])): r["net"] for r in ref}
    b = {(r.und, str(r.day), r.side, float(r.strike), int(r.er)): r.net1 for r in df.itertuples()}
    both = set(a) & set(b)
    gap = np.array([abs(a[k] - b[k]) for k in both])
    return dict(r202_trades=len(a), mine=len(b), matched=len(both), only_r202=len(set(a) - set(b)),
                only_mine=len(set(b) - set(a)), within_1=int((gap < 1).sum()) if len(gap) else 0,
                max_abs=float(gap.max()) if len(gap) else None, sum_r202=round(sum(a.values())),
                sum_mine=round(sum(b.values())))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] and a[0] in UE.WINDOWS:
        run(a[0])
    else:
        sys.exit(__doc__)
