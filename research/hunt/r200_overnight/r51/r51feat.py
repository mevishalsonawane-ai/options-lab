"""R200 R51: the new causal features built tonight (PREREG "Features": new ones must pass a look-ahead scramble test).

All are read at the signal bar i of the candidate's index (bars 0..i of the continuous 5-minute series, panel rows 0..r):

    n_same_today   earlier same-side breaks of this index today (bars before i)
    n_opp_today    earlier opposite-side breaks of this index today
    since_same     minutes since this index's last same-side break today (NaN if none: missing coded as missing)
    first_same     1 if this is the day's first same-side break of the index
    ch_atr         Donchian channel width (previous 20 bars' high - low) / ATR14 of the 5-minute bars
    twap_dist      (close - the mean typical price (h + l + c) / 3 of today's bars 0..i) / ATR14, in the trade's direction
                   (the index has no volume, so this is the equal-weight VWAP-like anchor)
    open_dist      (close - today's first open) / ATR14, in the trade's direction
    lead_others    other indices (of the five) whose same-way break came in the 3 panel rows BEFORE this one, today
    rel_ret15      own 3-bar (15-minute) return minus the mean of the other indices' 3-bar return, in the trade's direction
    nifty_ret15    NIFTY's 3-bar return in the trade's direction (0 for NIFTY itself is not forced: its own return)

Pure numpy given the bars; `table` builds them from the index minutes. Signal source: the index. Plain-English notes,
30 Nov 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r51data as D  # noqa: E402

NEW = ("n_same_today", "n_opp_today", "since_same", "first_same", "ch_atr", "twap_dist", "open_dist", "lead_others",
       "rel_ret15", "nifty_ret15")


def _ret3(c, i, ds):
    """Close at i / close at i - 3 - 1 (same day only), NaN otherwise."""
    if i - 3 < ds[i] or not (c[i - 3] > 0):
        return np.nan
    return c[i] / c[i - 3] - 1.0


def features_for(panel, U: list, cands: list) -> list:
    """New features for candidates (dicts with und, bar_i, s). panel: r72rules.Panel of the five indices' bars."""
    import r71rules as R71
    import r196rules as RB  # noqa: F401  (paths)
    pre = {}
    for u in U:
        f = panel.f[u]
        T = len(f["c"])
        ds = f["ds"]
        tp = (f["h"] + f["l"] + f["c"]) / 3.0
        cs = np.cumsum(tp)
        twap = np.empty(T)
        for i in range(T):
            a = ds[i]
            twap[i] = (cs[i] - (cs[a - 1] if a > 0 else 0.0)) / (i - a + 1)
        pre[u] = dict(twap=twap, atr=R71.atr(f["h"], f["l"], f["c"], 14))
    # panel row of each (und, bar)
    row_of = {}
    for u in U:
        jj = panel.j[u]
        inv = np.full(len(panel.f[u]["c"]), -1, np.int64)
        ok = jj >= 0
        inv[jj[ok]] = np.flatnonzero(ok)
        row_of[u] = inv
    out = []
    for c in cands:
        u, i, s = c["und"], int(c["bar_i"]), int(c["s"])
        f, p = panel.f[u], pre[u]
        ds = f["ds"]
        a = int(ds[i])
        own = f["up"] if s > 0 else f["dn"]
        opp = f["dn"] if s > 0 else f["up"]
        prev_same = np.flatnonzero(own[a:i]) + a
        x = dict(n_same_today=float(len(prev_same)), n_opp_today=float(opp[a:i].sum()),
                 since_same=float(5 * (i - prev_same[-1])) if len(prev_same) else np.nan,
                 first_same=float(len(prev_same) == 0))
        at = p["atr"][i]
        ok = np.isfinite(at) and at > 0
        x["ch_atr"] = float((f["chi"][i] - f["clo"][i]) / at) if ok else np.nan
        x["twap_dist"] = float(s * (f["c"][i] - p["twap"][i]) / at) if ok else np.nan
        x["open_dist"] = float(s * (f["c"][i] - f["o"][a]) / at) if ok else np.nan
        r = int(row_of[u][i])
        rs = int(panel.rs[r])
        lead = 0
        rets = []
        for v in U:
            if v == u:
                continue
            fv = panel.f[v]
            name = "up" if s > 0 else "dn"
            for rr in range(max(rs, r - 3), r):
                j = panel.j[v][rr]
                if j >= 0 and fv[name][j]:
                    lead += 1
                    break
            j = panel.j[v][r]
            if j >= 0:
                rv = _ret3(fv["c"], int(j), fv["ds"])
                if np.isfinite(rv):
                    rets.append(rv)
        x["lead_others"] = float(lead)
        ro = _ret3(f["c"], i, ds)
        x["rel_ret15"] = float(s * (ro - np.mean(rets))) if np.isfinite(ro) and rets else np.nan
        jn = panel.j["NIFTY"][r] if "NIFTY" in panel.j else -1
        if jn >= 0:
            fn = panel.f["NIFTY"]
            rn = _ret3(fn["c"], int(jn), fn["ds"])
            x["nifty_ret15"] = float(s * rn) if np.isfinite(rn) else np.nan
        else:
            x["nifty_ret15"] = np.nan
        out.append(x)
    return out


def build_panel(mins: dict):
    D.R._paths()
    import r196rules as RB
    import r72rules as P72
    bars = {u: RB.bars5(*mins[u]) for u in D.UNDS if u in mins}
    return P72.Panel(bars), list(bars)


def table() -> pd.DataFrame:
    """New features for every raw break (keyed und, day, er, side), cached in <OUT>/r51/newfeat.parquet."""
    out = D.OUT / "r51" / "newfeat.parquet"
    if out.exists():
        return pd.read_parquet(out)
    mins = {u: D.R.index_minutes_all(u) for u in D.UNDS}
    core = D.breaks(mins)
    panel, U = build_panel(mins)
    feats = features_for(panel, U, core)
    from datetime import date
    df = pd.DataFrame([dict(und=c["und"], day=date.fromordinal(c["day"]), er=c["er"], side=c["side"], **x)
                       for c, x in zip(core, feats)])
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return df


if __name__ == "__main__":
    t = table()
    print(len(t), t.describe().T.round(3).to_string())
