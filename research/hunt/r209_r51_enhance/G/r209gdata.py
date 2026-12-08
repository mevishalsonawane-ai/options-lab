"""R209 family G, step 1: the app's own R51 trades (R202's walk on R186's engine), each with its 2x net and its features.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r209_r51_enhance/G/r209gdata.py walk    # ~/.cache/iraalgo/r209/G/walk.json
    python3 research/hunt/r209_r51_enhance/G/r209gdata.py join          # ~/.cache/iraalgo/r209/G/trades.parquet

`walk` repeats r202trades.py's R51 walk line for line (1x prices, the picker after the walk), checks it against R202's
cached trades (same count, same nets), then prices every candidate again with R186's SLIP2 (twice the bps and twice the
half-spread ticks, charges unchanged; the lock levels take the same SLIP, as R198 / R204 priced "the same trade at SLIP2")
and gives each walked trade its 2x net (`net2`, primary); `net2t` is the same at R206 / Amendment E's 2x (ticks doubled,
bps unchanged), kept so the combination step can line up with family E. No re-walk at 2x: the same entries at both costs (Amendment G).

`join` joins each trade to R200's raw R51 dataset and R200's new causal features on (und, day, signal row er_sig, side).
The signal source is the index (each index's own 5-minute Donchian-20 break); only the option is bought.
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
CACHE = Path("~/.cache/iraalgo/r209/G").expanduser()
WALK = CACHE / "walk.json"
TRADES = CACHE / "trades.parquet"
R202 = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R200 = Path("~/.cache/iraalgo/r200/r51_dataset.parquet").expanduser()
NEWF = Path("~/.cache/iraalgo/r200/r51/newfeat.parquet").expanduser()
LO, HI = date(2024, 11, 20), date(2026, 11, 13)
KEY = ["und", "day", "er_sig", "side"]
SLIP_TK2 = (1.0005, 0.9995, 0.999, 2.0)   # the secondary 2x: half-spread ticks doubled, bps unchanged (R206 / Amendment E)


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
    us0 = S6.units("R51", LO, HI)
    usA, _ = R7.apply_rule("R51", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R51", us0)
    r51 = [t for t in S6.walk("R51", usA, Z.priced("R51", usA, 1, lock="L500")) if P.kept(t, sc, thr)]
    old = json.loads(R202.read_text())["R51"]
    assert len(r51) == len(old), (len(r51), len(old))
    for a, b in zip(r51, old):
        assert a["und"] == b["und"] and str(a["day"]) == b["day"] and abs(a["net"] - b["net"]) < 1e-6, (a, b)
    def at(slip):
        E.SLIP = tuple(slip)
        try:
            pr = Z.priced("R51", usA, 1, lock="L500")
        finally:
            E.SLIP = tuple(E.SLIP1)
        lk = {}
        for (key, cands, _, _), row in zip(usA, pr):
            for c, r in zip(cands, row):
                lk[(key[0], str(key[1]), int(c["er"]), c["side"], float(c["strike"]))] = r
        return lk

    look, lookt = at(E.SLIP2), at(SLIP_TK2)
    out, miss = [], 0
    for t in r51:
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
    WALK.write_text(json.dumps(dict(trades=out, missing_2x=miss, picker_thr=float(thr))))
    print(dict(trades=len(out), net1=round(sum(t["net"] for t in out)), missing_2x=miss,
               net2=round(np.nansum([t["net2"] for t in out])),
               net2t=round(np.nansum([t["net2t"] for t in out]))))


def join_frames(tr: pd.DataFrame, ds: pd.DataFrame, nf: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Left-join the trades to the dataset and the new features on KEY. Returns (joined, report)."""
    tr = tr.copy()
    tr["day"] = pd.to_datetime(tr["day"]).dt.date
    d = ds.rename(columns={"er": "er_sig", "strike": "atm_strike", "qty": "ds_qty", "lots": "ds_lots"}).copy()
    d["day"] = pd.to_datetime(d["day"]).dt.date
    d["_in_ds"] = True
    n = nf.rename(columns={"er": "er_sig"}).copy()
    n["day"] = pd.to_datetime(n["day"]).dt.date
    assert not d.duplicated(KEY).any() and not n.duplicated(KEY).any()
    j = tr.merge(d, on=KEY, how="left").merge(n, on=KEY, how="left")
    assert len(j) == len(tr)
    hit = j["_in_ds"].fillna(False).astype(bool)
    rep = dict(trades=int(len(tr)), joined=int(hit.sum()), join_rate=round(float(hit.mean()), 4),
               newfeat_joined=int(j["ch_atr"].notna().sum()),
               strike_eq_itm1=int((j.loc[hit, "strike"] == j.loc[hit, "strike_itm1"]).sum()))
    j["_in_ds"] = hit
    return j, rep


def join():
    w = json.loads(WALK.read_text())
    tr = pd.DataFrame(w["trades"])
    j, rep = join_frames(tr, pd.read_parquet(R200), pd.read_parquet(NEWF))
    j.to_parquet(TRADES, index=False)
    (CACHE / "join.json").write_text(json.dumps(rep))
    print(rep)


if __name__ == "__main__":
    {"walk": walk, "join": join}[sys.argv[1]]()
