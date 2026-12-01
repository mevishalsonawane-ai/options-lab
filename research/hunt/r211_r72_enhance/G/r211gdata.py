"""R211 family G, step 1: the app's own R72 trades (R202's walk on R186's engine), each with its 2x net and its features.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r211_r72_enhance/G/r211gdata.py walk    # ~/.cache/iraalgo/r211/G/walk.json
    env $X python3 research/hunt/r211_r72_enhance/G/r211gdata.py feats   # ~/.cache/iraalgo/r211/G/feats.parquet
    python3 research/hunt/r211_r72_enhance/G/r211gdata.py join           # ~/.cache/iraalgo/r211/G/trades.parquet

`walk` repeats r202trades.py's R72 walk line for line (1x prices, the R151 R72 picker after the walk), checks it against
R202's cached trades (same count, same und / day / net), then prices every candidate again at R186's SLIP2 (twice the bps
and twice the half-spread ticks, charges unchanged; the breakeven and L500 lock levels take the same SLIP, as R209
Amendment C's primary 2x) and gives each walked trade its 2x net (`net2`, primary) and `net2t` (ticks doubled, bps
unchanged, the secondary 2x). No re-walk at 2x: the same entries at both costs (R209 Amendment G, mirrored here).

`feats` builds the causal features this family adds for R72 rows (every one reads only index minutes up to the signal
minute, or candidates strictly earlier today, or earlier days):
    R200's R72 new features on the whole window (R200 built them pre-2026 only): nf_* (break counts of R72 candidates
        earlier today, the lake's minute features, IV / VIX percentiles, premium proxy)
    R51-style per-index features from R200's r51feat at the signal's 5-minute bar: n_same_today (earlier same-side
        Donchian-20 breaks of the index today), ch_atr (channel width / ATR14), twap_dist, open_dist, lead_others,
        rel_ret15, nifty_ret15
    n72_same_today / n72_all_today: the app's own R72 trades earlier today (entry strictly earlier) on the index / anywhere
        (the day's break count so far, as the app would know it)
`join` joins each trade to R199's R72 dataset (the f_* features) and these features on (und, day, signal minute, side).

Signal source: the index (R72's breadth Donchian break on the index's 5-minute bars). Only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent.parent
CACHE = Path("~/.cache/iraalgo/r211/G").expanduser()
WALK = CACHE / "walk.json"
FEATS = CACHE / "feats.parquet"
TRADES = CACHE / "trades.parquet"
R202 = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R199 = Path("~/.cache/iraalgo/r199/r72_dataset.parquet").expanduser()
R199_DROP = Path("~/.cache/iraalgo/r199/r72_dropped.parquet").expanduser()
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
KEY = ["und", "day", "er_sig", "side"]   # er_sig = the entry row of the signal (R199's `er`; signal bar closes at er_sig - 1)
SLIP_TK2 = (1.0005, 0.9995, 0.999, 2.0)   # the secondary 2x: half-spread ticks doubled, bps unchanged


def walk():
    sys.path.insert(0, str(HUNT / "r186_fixed_profit"))
    sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E                                   # hunt/r51/engine.py (the SLIP tuples)
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    us0 = S6.units("R72", LO, HI)
    usA, _ = R7.apply_rule("R72", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R72", us0)
    r72 = [t for t in S6.walk("R72", usA, Z.priced("R72", usA, 1, lock="L500")) if P.kept(t, sc, thr)]
    old = json.loads(R202.read_text())["R72"]
    assert len(r72) == len(old), (len(r72), len(old))
    for a, b in zip(r72, old):
        assert a["und"] == b["und"] and str(a["day"]) == b["day"] and abs(a["net"] - b["net"]) < 1e-6, (a, b)

    def at(slip):
        E.SLIP = tuple(slip)
        try:
            pr = Z.priced("R72", usA, 1, lock="L500")
        finally:
            E.SLIP = tuple(E.SLIP1)
        lk = {}
        for (key, cands, _, _), row in zip(usA, pr):
            for c, r in zip(cands, row):
                lk[(key[0], str(key[1]), int(c["er"]), c["side"], float(c["strike"]))] = r
        return lk

    look, lookt = at(E.SLIP2), at(SLIP_TK2)
    out, miss = [], 0
    for t in r72:
        k = (t["und"], str(t["day"]), int(t["er_sig"]), t["side"], float(t["strike"]))
        r2, rt = look.get(k), lookt.get(k)
        if r2 is None or rt is None:
            miss += 1
        s = sc.get(P.T.cand_key(t["und"], t["day"], t["er_sig"], t["side"])) if hasattr(P, "T") else None
        out.append(dict(und=t["und"], day=str(t["day"]), net=float(t["net"]), net2=float(r2["net"]) if r2 else np.nan,
                        net2t=float(rt["net"]) if rt else np.nan,
                        er=int(t["er"]), er_sig=int(t["er_sig"]), xr=int(t["xr"]), rE=float(t["rE"]), qty=float(t["qty"]),
                        side=t["side"], strike=float(t["strike"]), why=t.get("why"),
                        why2=r2.get("why") if r2 else None, pick=None if s is None else float(s)))
    CACHE.mkdir(parents=True, exist_ok=True)
    WALK.write_text(json.dumps(dict(trades=out, missing_2x=miss, picker_thr=float(thr), keys=sorted(r72[0].keys()))))
    print(dict(trades=len(out), missing_2x=miss, keys=sorted(r72[0].keys())))


# ================================================================================================ features
def app_counts(tr: pd.DataFrame) -> pd.DataFrame:
    """The app's own R72 trades earlier today (entry row strictly earlier): same index, any index. Pure."""
    n_idx, n_all = np.zeros(len(tr)), np.zeros(len(tr))
    for _, g in tr.groupby("day"):
        er, und = g["er"].to_numpy(), g["und"].to_numpy()
        for k, i in enumerate(g.index):
            e = er < er[k]
            n_all[tr.index.get_loc(i)] = float(e.sum())
            n_idx[tr.index.get_loc(i)] = float((e & (und == und[k])).sum())
    return pd.DataFrame({"n72_same_today": n_idx, "n72_all_today": n_all}, index=tr.index)


def bar_of_day(er_sig: int) -> int:
    """The bar of day whose CLOSE gave the signal: bar k spans minutes 5k .. 5k + 4 after 09:15 and the fill is at the
    next row, er_sig = 5(k + 1), so k = er_sig // 5 - 1."""
    return int(er_sig) // 5 - 1


CHAIN = ("f_atm_iv", "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
         "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5")
INDEX_F = ("f_brk_atr", "f_wick", "f_body", "f_breadth5", "f_breadth15", "f_ret5", "f_ret15", "f_ret60", "f_day_range",
           "f_dist_high", "f_dist_low", "f_gap", "f_prev_range", "f_vix", "f_vix_chg", "f_minute", "f_dte", "f_monthly")


def feats():
    """Every raw R72 candidate on all FIVE indices (R199 left BANKNIFTY out: "Ex-BN"; the app trades it since Boss
    unfroze it on 13 Oct) from 45 days before the window to its end, with R199's index-level features recomputed by
    R199's own code (r72data.breaks / row_features, chain inputs off), R199's chain features merged where R199 has the
    row (none for BANKNIFTY: no option table, so its chain gates take every BANKNIFTY trade), R200's R72 nf_* and the
    R51-style bar features. BANKNIFTY's expiry days are FINNIFTY's (both monthly on the same day since Nov 2024)."""
    sys.path.insert(0, str(HUNT / "r199_ml_signals" / "data"))
    sys.path.insert(0, str(HUNT / "r200_overnight" / "r72"))
    sys.path.insert(0, str(HUNT / "r200_overnight" / "r51"))
    import r72data as R
    import r200data as RD
    R.EXEC = R.UNDS
    lo = date.fromordinal(LO.toordinal() - 45)
    mins = {u: R.index_minutes_all(u) for u in R.UNDS}
    core = R.breaks(mins, first=lo, last=HI)
    vix, vprev, _ = R.day_arrays(R.index_minutes_all("INDIAVIX"))
    exp = {}
    for u in ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"):
        opts = R.load_opts(u)
        exp[u] = np.array(sorted({d for s_, op in opts.items() if op is not None for d in op.expiry if R.src_of(d) == s_}),
                          dtype=np.int64)
        del opts
    exp["BANKNIFTY"] = exp["FINNIFTY"]
    rows = []
    for u in R.UNDS:
        ix, prev, sessions = R.day_arrays(mins[u])
        for c in (c for c in core if c["und"] == u):
            d = c["day"]
            f = R.row_features(c, ix.get(d), prev.get(d), vix.get(d), vprev.get(d, (np.nan,))[0], None, None, None,
                               lambda *a: None, None, exp[u], sessions, 1.0)
            rows.append(dict(day=pd.Timestamp(date.fromordinal(d)), und=u, side=c["side"], er=c["er"], t=c["t"],
                             **{k: c[k] for k in ("f_brk_atr", "f_wick", "f_body", "f_breadth5", "f_breadth15")},
                             **{k: f[k] for k in INDEX_F if k in f}))
    rows = pd.DataFrame(rows).sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)
    ds = pd.read_parquet(R199)
    ds["day"] = pd.to_datetime(ds["day"])
    chk = rows.merge(ds[["day", "und", "side", "er", *INDEX_F]], on=["day", "und", "side", "er"], how="inner",
                     suffixes=("", "_r199"))
    par = {k: float(np.nanmax(np.abs(chk[k].astype(float) - chk[k + "_r199"].astype(float)))) if len(chk) else None
           for k in INDEX_F}
    rows = rows.merge(ds[["day", "und", "side", "er", *CHAIN]], on=["day", "und", "side", "er"], how="left")
    nf = RD.build_new_features(rows, rows[["day", "und", "side", "er"]], RD.lake_minutes(before=date(2026, 11, 14)))
    rows = pd.concat([rows, nf.drop(columns=["day", "und", "side", "er"])], axis=1)
    import r51feat as F
    panel, U = F.build_panel(mins)
    at = {u: {(int(d), int(b)): i for i, (d, b) in enumerate(zip(panel.f[u]["d"], panel.f[u]["b"]))} for u in U}
    cands, where = [], []
    for k, r in enumerate(rows[["day", "und", "side", "er"]].itertuples(index=False)):
        i = at.get(r.und, {}).get((_dkey(panel, r.und, r.day), bar_of_day(r.er)))
        if i is None:
            continue
        cands.append(dict(und=r.und, bar_i=i, s=1 if r.side == "C" else -1))
        where.append(k)
    bf = pd.DataFrame(F.features_for(panel, U, cands), index=where).reindex(range(len(rows)))
    out = pd.concat([rows, bf], axis=1)
    CACHE.mkdir(parents=True, exist_ok=True)
    out.to_parquet(FEATS, index=False)
    (CACHE / "feats_parity.json").write_text(json.dumps(dict(rows=len(out), matched_r199=len(chk), max_abs_diff=par)))
    print(dict(rows=len(out), matched_r199=len(chk), max_abs_diff=par, bar_feats=int(bf["ch_atr"].notna().sum())))


def _dkey(panel, und, day) -> int:
    """The panel's day key (an ordinal) for a timestamp."""
    return pd.Timestamp(day).date().toordinal()


def join_frames(tr: pd.DataFrame, nf: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Left-join the trades (entry row of the signal er_sig) to the candidate features on (und, day, er_sig, side)."""
    tr = tr.copy()
    tr["day"] = pd.to_datetime(tr["day"]).dt.date
    n = nf.rename(columns={"er": "er_sig"}).copy()
    n["day"] = pd.to_datetime(n["day"]).dt.date
    n["_in_ds"] = True
    assert not n.duplicated(KEY).any()
    j = tr.merge(n, on=KEY, how="left")
    assert len(j) == len(tr)
    hit = j["_in_ds"].fillna(False).astype(bool)
    j["_in_ds"] = hit
    rep = dict(trades=int(len(tr)), joined=int(hit.sum()), join_rate=round(float(hit.mean()), 4),
               by_und={u: [int(hit[j.und == u].sum()), int((j.und == u).sum())] for u in sorted(j.und.unique())},
               chain_joined=int(j["f_atm_iv"].notna().sum()), bar_feats=int(j["ch_atr"].notna().sum()))
    j = j.join(app_counts(j))
    return j, rep


def join():
    w = json.loads(WALK.read_text())
    tr = pd.DataFrame(w["trades"])
    j, rep = join_frames(tr, pd.read_parquet(FEATS))
    j.to_parquet(TRADES, index=False)
    (CACHE / "join.json").write_text(json.dumps(rep))
    print(rep)


if __name__ == "__main__":
    {"walk": walk, "feats": feats, "join": join}[sys.argv[1]]()
