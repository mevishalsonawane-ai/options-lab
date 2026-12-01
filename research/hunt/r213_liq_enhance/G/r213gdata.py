"""R213 family G, step 1: the app's own Liquidity 15+5 trades (R202's walk on R186's engine), each with its 2x nets at 1
and 2 whole lots and its causal features. Mirrors R211 G (r211gdata.py), adapted to Liquidity.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/G/r213gdata.py walk   # ~/.cache/iraalgo/r213/G/walk.json
    python3 research/hunt/r213_liq_enhance/G/r213gdata.py feats                          # ~/.cache/iraalgo/r213/G/feats.parquet
    python3 research/hunt/r213_liq_enhance/G/r213gdata.py join                           # ~/.cache/iraalgo/r213/G/trades.parquet

`walk` repeats r202trades.py's Liquidity walk line for line (R186's engine, every book and index the app runs, Boss's
exit rule V4 / V5 = breakeven at +10% or +Rs 1,000 a lot, "LBE", 1 lot, 1x prices), checks it against R202's cached
trades (same count, same und / day / er / side, net to 1e-6), then prices the SAME walked trades again (no re-walk, the
R211 G / C / W convention) by R186's engine at:
    net2   : SLIP2 (twice the bps and the half-spread ticks, charges unchanged), the breakeven / lock levels built at SLIP2
             (engine.SLIP set before pricing, R211 C step 0; R212's Liquidity 2x), 1 lot        (the PRIMARY 2x)
    net2_2 : the same at 2 whole lots (qty = 2 lots, charges on that quantity, brokerage per order, rupee levels x 2)
    net2t  : ticks doubled, bps unchanged (secondary 2x), 1 lot
    net    : 1x, 1 lot (R202's)

`feats` reads R199's Liquidity dataset (every raw signal of the 10 books on the five indices, R199's causal features,
scramble-tested in R199's test_liqdata.py) and adds, all known at the signal bar's close:
    R200's row features (sweep_atr: how far the bar's extreme went past the level, in the book's ATR; target_atr; no_target),
    R200's pool facts from the index minutes (level_age, level_known_age, level_tests, zone_width_atr, pool_found),
    cross counts (liq_prior_same / liq_prior_opp: other indices' raw Liquidity signals today whose bar closed by this one's
    close; liq_same30 / liq_opp30: the same within the last 30 minutes, any index incl. this one's other book;
    r72_same30 / r72_opp30: R72 raw breaks of any index closed in the last 30 minutes), vix_regime (VIX / median of the
    previous 20 sessions' closes).
`join` joins each trade to that table on (und, day, book minutes, er, side) and adds the app's own Liquidity trades earlier
today (`nliq_same_today` same index, `nliq_all_today` any index; entry row strictly earlier).

Signal source: the index (Liquidity 15+5's sweep / reclaim on the index's 15- and 5-minute bars). Only the option is bought.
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
CACHE = Path("~/.cache/iraalgo/r213/G").expanduser()
WALK = CACHE / "walk.json"
FEATS = CACHE / "feats.parquet"
TRADES = CACHE / "trades.parquet"
R202 = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R199 = Path("~/.cache/iraalgo/r199/liq_dataset.parquet").expanduser()
R199_R72 = Path("~/.cache/iraalgo/r199/r72_dataset.parquet").expanduser()
LAKES = (Path("~/.cache/iraalgo/r198_lake").expanduser(), Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser())
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
OPEN_M = 9 * 60 + 15
KEY = ["und", "day", "book", "er", "side"]   # er = the fill row (minutes after 09:15) = the signal bar's close
SLIP_TK2 = (1.0005, 0.9995, 0.999, 2.0)       # the secondary 2x: half-spread ticks doubled, bps unchanged
R212_LIQ_2X = 143311                          # R212's Liquidity 2x total (1 lot, levels at SLIP2): the parity check


def walk():
    sys.path.insert(0, str(HUNT / "r186_fixed_profit"))
    sys.path.insert(0, str(HUNT / "r195_pr19_forward"))
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    u0 = S6.units("LIQ", LO, HI)
    uA, _ = R7.apply_rule("LIQ", u0, None)
    pr = Z.priced("LIQ", uA, 1, lock="LBE")
    tr = S6.walk("LIQ", uA, pr)
    old = json.loads(R202.read_text())["LIQ"]
    assert len(tr) == len(old), (len(tr), len(old))
    for a, b in zip(tr, old):
        assert (a["und"], str(a["day"]), int(a["er"]), a["side"]) == (b["und"], b["day"], b["er"], b["side"]), (a, b)
        assert abs(a["net"] - b["net"]) < 1e-6, (a, b)
    pos = {id(r): (g, j) for g, row in enumerate(pr) for j, r in enumerate(row) if r is not None}
    gj = [pos.get(id(t)) for t in tr]
    if any(x is None for x in gj):        # the walk copied the dicts: match on the trade's own fields (R212's way)
        look = {}
        for g, row in enumerate(pr):
            for j, r in enumerate(row):
                if r is not None:
                    look.setdefault((r["und"], str(r["day"]), int(r["er"]), r["side"], float(r["strike"]),
                                     round(float(r["net"]), 6)), []).append((g, j))
        gj = []
        for t in tr:
            c = look[(t["und"], str(t["day"]), int(t["er"]), t["side"], float(t["strike"]), round(float(t["net"]), 6))]
            assert len({(pr[g][j]["xr"], pr[g][j]["rE"]) for g, j in c}) == 1, "ambiguous candidate"
            gj.append(c[0])

    def at(slip, k):
        E.SLIP = tuple(slip)
        try:
            p = Z.priced("LIQ", uA, k, lock="LBE")
        finally:
            E.SLIP = tuple(E.SLIP1)
        rows = [p[g][j] for g, j in gj]
        assert all(r is not None for r in rows), (slip, k)
        assert all(int(r["lots"]) == k for r in rows)
        return rows

    r2, r22, rt = at(E.SLIP2, 1), at(E.SLIP2, 2), at(SLIP_TK2, 1)
    tot2 = round(sum(r["net"] for r in r2))
    assert abs(tot2 - R212_LIQ_2X) <= 1, (tot2, R212_LIQ_2X)
    out = []
    for t, a, b, c in zip(tr, r2, r22, rt):
        out.append(dict(und=t["und"], day=str(t["day"]), book=int(t["book"]), side=t["side"], er=int(t["er"]),
                        er_sig=int(t["er_sig"]), xr=int(t["xr"]), strike=float(t["strike"]), rE=float(t["rE"]),
                        qty=float(t["qty"]), why=t.get("why"), net=float(t["net"]), net2=float(a["net"]),
                        net2_2=float(b["net"]), net2t=float(c["net"]), why2=a.get("why"),
                        c_breadth=float(t["f_breadth"]), c_rv=float(t["f_rv"]), c_vixchg=float(t["f_vixchg"]),
                        c_vixreg=str(t["f_vixreg"]), c_dow=int(t["f_dow"])))
    CACHE.mkdir(parents=True, exist_ok=True)
    WALK.write_text(json.dumps(dict(trades=out, net2_total=tot2)))
    print(dict(trades=len(out), net2_total_matches_r212=True))


# ================================================================================================ features
def load_index(und: str, years=(2024, 2025, 2026)) -> pd.DataFrame:
    """1-minute index rows (day, minute of day, o, h, l, c), first lake that has the year."""
    parts = []
    for y in years:
        for lake in LAKES:
            p = lake / f"index_1m_{und}_{y}.parquet"
            if p.exists():
                parts.append(pd.read_parquet(p, columns=["open", "high", "low", "close", "ts"]))
                break
    d = pd.concat(parts, ignore_index=True)
    ts = pd.to_datetime(d["ts"])
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    out = pd.DataFrame({"day": ts.dt.normalize(), "minute": ts.dt.hour * 60 + ts.dt.minute,
                        "o": d["open"].values, "h": d["high"].values, "l": d["low"].values, "c": d["close"].values})
    return out.sort_values(["day", "minute"]).drop_duplicates(["day", "minute"]).reset_index(drop=True)


def cross_counts(df: pd.DataFrame, r72: pd.DataFrame) -> pd.DataFrame:
    """Pure. df: raw Liquidity signals (day, und, book, side +-1, signal_minute = the bar's close, minute of day).
    r72: R72 raw breaks (day, t = signal bar's last row, f_side 'C'/'P'). Only signals whose bar closed by this row's close.
      liq_prior_same / _opp: OTHER indices' signals closed at or before this close (R200's definition)
      liq_same30 / _opp30: any signal (any index, any book, the row itself excluded) closed in (close - 30, close]
      r72_same30 / _opp30: R72 breaks closed in (close - 30, close]"""
    out = pd.DataFrame(index=df.index, columns=["liq_prior_same", "liq_prior_opp", "liq_same30", "liq_opp30",
                                                "r72_same30", "r72_opp30"], dtype=float)
    day = pd.to_datetime(df["day"])
    r = r72.copy()
    r["done"] = OPEN_M + r["t"].astype(int) + 1
    r["sd"] = np.where(r["f_side"].astype(str) == "C", 1, -1)
    rby = {k: (v["done"].to_numpy(), v["sd"].to_numpy()) for k, v in r.groupby(pd.to_datetime(r["day"]))}
    for d, g in df.groupby(day):
        u, dn, sd = g["und"].to_numpy(), g["signal_minute"].to_numpy(int), g["side"].to_numpy(int)
        rd, rs = rby.get(d, (np.zeros(0, int), np.zeros(0, int)))
        for k, i in enumerate(g.index):
            done, s = dn[k], sd[k]
            pri = (u != u[k]) & (dn <= done)
            w = (dn <= done) & (dn > done - 30)
            w[k] = False
            rw = (rd <= done) & (rd > done - 30)
            out.loc[i] = [(pri & (sd == s)).sum(), (pri & (sd == -s)).sum(), (w & (sd == s)).sum(), (w & (sd == -s)).sum(),
                          (rw & (rs == s)).sum(), (rw & (rs == -s)).sum()]
    return out.astype(float)


def vix_regime(df: pd.DataFrame, vix_close: pd.Series) -> pd.Series:
    """VIX at the signal / median of the previous 20 sessions' daily closes (>= 10 sessions); pure."""
    vd = vix_close.sort_index()
    out = []
    for d, v in zip(pd.to_datetime(df["day"]), df["vix"].astype(float)):
        prev = vd[vd.index < d].tail(20)
        out.append(v / float(prev.median()) if len(prev) >= 10 and np.isfinite(v) else np.nan)
    return pd.Series(out, index=df.index, dtype=float)


def feats():
    sys.path.insert(0, str(HUNT / "r200_overnight" / "liq"))
    import r200feat as RF
    ds = pd.read_parquet(R199)
    ds["day"] = pd.to_datetime(ds["day"])
    lo = pd.Timestamp(date.fromordinal(LO.toordinal() - 45))
    ds = ds[(ds["day"] >= lo) & (ds["day"] <= pd.Timestamp(HI))].reset_index(drop=True)
    r72 = pd.read_parquet(R199_R72, columns=["day", "und", "t", "f_side"])
    r72["day"] = pd.to_datetime(r72["day"])
    vix = load_index("INDIAVIX")
    vclose = vix.groupby("day")["c"].last()
    rows = RF.row_features(ds)
    keep = (ds["day"] >= pd.Timestamp(LO)) & ds["und"].isin(["BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"])
    lake = pd.DataFrame(np.nan, index=ds.index, columns=list(RF.NEW_LAKE))
    lk = RF.lake_features(ds[keep], index_loader=lambda u: load_index(u))
    lake.loc[lk.index] = lk.to_numpy(float)
    cc = cross_counts(ds, r72)
    vr = vix_regime(ds, vclose).rename("vix_regime")
    out = pd.concat([ds, rows, lake, cc, vr], axis=1)
    CACHE.mkdir(parents=True, exist_ok=True)
    out.to_parquet(FEATS, index=False)
    print(dict(rows=len(out), lake_rows=int(keep.sum()), pool_found=int(np.nansum(out["pool_found"]))))


def app_counts(tr: pd.DataFrame) -> pd.DataFrame:
    """The app's own Liquidity trades earlier today (entry row strictly earlier): same index, any index. Pure."""
    n_idx, n_all = np.zeros(len(tr)), np.zeros(len(tr))
    for _, g in tr.groupby("day"):
        er, und = g["er"].to_numpy(), g["und"].to_numpy()
        for k, i in enumerate(g.index):
            e = er < er[k]
            n_all[tr.index.get_loc(i)] = float(e.sum())
            n_idx[tr.index.get_loc(i)] = float((e & (und == und[k])).sum())
    return pd.DataFrame({"nliq_same_today": n_idx, "nliq_all_today": n_all}, index=tr.index)


def join_frames(tr: pd.DataFrame, ft: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Left-join the trades to the signal table on (und, day, book minutes, er = entry_row, side)."""
    tr = tr.copy()
    tr["day"] = pd.to_datetime(tr["day"]).dt.date
    tr["side_i"] = np.where(tr["side"] == "C", 1, -1)
    n = ft.rename(columns={"entry_row": "er_ds", "side": "side_i", "book": "book_name"}).copy()
    n["day"] = pd.to_datetime(n["day"]).dt.date
    n["book"] = n["minutes"].astype(int)
    n["er"] = n["er_ds"].astype(int)
    n["_in_ds"] = True
    k = ["und", "day", "book", "er", "side_i"]
    n = n.drop(columns=[c for c in ("strike", "lots", "qty", "target") if c in n.columns])
    assert not n.duplicated(k).any()
    j = tr.merge(n, on=k, how="left")
    assert len(j) == len(tr)
    hit = j["_in_ds"].fillna(False).astype(bool)
    j["_in_ds"] = hit
    rep = dict(trades=int(len(tr)), joined=int(hit.sum()), join_rate=round(float(hit.mean()), 4),
               by_und={u: [int(hit[j.und == u].sum()), int((j.und == u).sum())] for u in sorted(j.und.unique())},
               chain_joined=int(j["atm_iv"].notna().sum()), pool_found=int(np.nansum(j["pool_found"])))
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
