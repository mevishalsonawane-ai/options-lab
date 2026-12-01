"""R213 family E data (PREREG_E.md): the app's own Liquidity 15+5 trades (R202's walk, as R212 re-runs it), their baseline
nets at 1x, at the primary 2x (R186's engine with E.SLIP = SLIP2, levels at SLIP2) at 1 and 2 whole lots, at ticks-only
2x, and each trade's option minute path at ATM / 1-ITM / 2-ITM, its book, signal row and the app's forced index-exit row.
Mirrors R211's E (research/hunt/r211_r72_enhance/E/r211edata.py); every column is stored per row in R202's order.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/E/r213edata.py build   # -> ~/.cache/iraalgo/r213/E/liq_paths.npz

`load()` is the search's one loader. Signal source: the index (Liquidity 15+5's sweep / reclaim on the index bars); only
the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent.parent
CACHE = Path("~/.cache/iraalgo/r213/E").expanduser()
PATHS = CACHE / "liq_paths.npz"
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
R212 = Path("~/.cache/iraalgo/r212/today_lots.npz").expanduser()
ARM = "LIQ"
FROM, TO = date(2024, 11, 20), date(2026, 11, 13)
EMBARGO = 5
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)),
          ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BLOCK_NAMES = tuple(b[0] for b in BLOCKS)
MONEY = (0, 1, 2)                         # ATM, 1-ITM (the trade's own strike), 2-ITM
MONEY_NAME = {0: "ATM", 1: "1ITM", 2: "2ITM"}
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0}
BSE = ("SENSEX", "BANKEX")
ENV = dict(IRAALGO_LAKE="~/.cache/iraalgo/r186ext_nov/lake_joined", IRAALGO_CACHE="~/.cache/iraalgo/r186ext_nov/cache",
           R51_CLEAN="1", R176_POST="1")
COLS = ("und", "side", "strike", "er", "sq", "fx", "qty", "dn", "book", "net1", "net2", "net2_k2", "net2t", "xr1", "xr2",
        "xr2_k2", "xr2t", "er_sig", "expiry")


# ------------------------------------------------------------------------------------------------ pure
def strike_of(strike_1itm: float, side: str, money: int, step: float) -> float:
    """1-ITM is the trade's own strike. ATM is one step out of the money from it, 2-ITM one step further in."""
    s = 1.0 if side == "C" else -1.0
    return float(strike_1itm + s * (1 - money) * step)


def block_of(d: date) -> str:
    for name, a, b in BLOCKS:
        if a <= d <= b:
            return name
    return ""


def folds(days) -> list:
    """(block, train mask, test mask): train = rows from 20 Nov 2024 dated before the 5th-last trading day (the distinct
    days present) before the block's first day; test = the block's rows (R207 / R209 / R211 folds)."""
    d = np.array(list(days))
    cal = sorted(set(d))
    out = []
    for name, a, b in BLOCKS:
        before = [x for x in cal if x < a]
        cut = before[-EMBARGO] if len(before) >= EMBARGO else a
        out.append((name, np.array([FROM <= x < cut for x in d]), np.array([a <= x <= b for x in d])))
    return out


# ------------------------------------------------------------------------------------------------ the loader
def load(path: Path = PATHS):
    """(rows DataFrame in R202's trade order, P (n, 3, 5, 375) float64, NaN where a contract has no minute)."""
    z = np.load(path, allow_pickle=False)
    df = pd.DataFrame({k: z[k] for k in COLS})
    df["day"] = [date.fromordinal(int(x) + date(1970, 1, 1).toordinal()) for x in df.dn]
    df["bse"] = df.und.isin(BSE).values
    keep = np.array([FROM <= d <= TO for d in df.day])
    assert keep.all(), "rows outside 20 Nov 2024 - 13 Nov 2026"
    df["block"] = [block_of(d) for d in df.day]
    return df, z["P"].astype(np.float64)


def check_against_r202(df: pd.DataFrame, ref: list) -> None:
    """Every row's und / day / side / strike / fill row / 1x net equals R202's trade at the same position."""
    assert len(df) == len(ref), (len(df), len(ref))
    for i, r in enumerate(ref):
        x = df.iloc[i]
        assert (x.und, str(x.day), x.side, float(x.strike), int(x.er)) == \
            (r["und"], r["day"], r["side"], float(r["strike"]), int(r["er"])), (i, r)
        assert abs(float(x.net1) - float(r["net"])) < 1.0, (i, r)


# ------------------------------------------------------------------------------------------------ build
def _env():
    for k, v in ENV.items():
        os.environ[k] = str(Path(v).expanduser()) if v.startswith("~") else v
    for p in (HUNT / "r186_fixed_profit", HUNT / "r195_pr19_forward"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def cmd_build():
    _env()
    import r186study as Z
    Z._extend()
    Z.GAP_HI = TO
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E                                   # hunt/r51/engine.py (the SLIP tuples)
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    u0 = S6.units(ARM, FROM, TO)
    uA, _ = R7.apply_rule(ARM, u0, None)
    pr = Z.priced(ARM, uA, 1, lock="LBE")
    walked = S6.walk(ARM, uA, pr)
    ref = json.loads(TRADES.read_text())[ARM]
    assert len(walked) == len(ref), (len(walked), len(ref))
    # each walked trade's (unit, candidate) position (R212's matching: by identity, else on the trade's own fields)
    pos = {id(r): (g, j) for g, row in enumerate(pr) for j, r in enumerate(row) if r is not None}
    gj = [pos.get(id(t)) for t in walked]
    if any(x is None for x in gj):
        look = {}
        for g, row in enumerate(pr):
            for j, r in enumerate(row):
                if r is not None:
                    look.setdefault((r["und"], str(r["day"]), int(r["er"]), r["side"], float(r["strike"]),
                                     round(float(r["net"]), 6)), []).append((g, j))
        gj = []
        for t in walked:
            c = look[(t["und"], str(S6._d(t["day"])), int(t["er"]), t["side"], float(t["strike"]),
                      round(float(t["net"]), 6))]
            assert len({(pr[g][j]["xr"], pr[g][j]["rE"]) for g, j in c}) == 1, "ambiguous candidate"
            gj.append(c[0])
    for t, r, (g, j) in zip(walked, ref, gj):
        assert (t["und"], str(S6._d(t["day"])), t["side"], float(t["strike"]), int(t["er"])) == \
            (r["und"], r["day"], r["side"], float(r["strike"]), int(r["er"])), (t, r)
        assert abs(pr[g][j]["net"] - r["net"]) < 1.0, (t, r)
    print("walk reproduced:", len(walked), flush=True)
    n = len(walked)
    out = dict(und=np.empty(n, dtype="U12"), side=np.empty(n, dtype="U1"), strike=np.zeros(n), er=np.zeros(n, np.int64),
               sq=np.zeros(n, np.int64), fx=np.full(n, -1, np.int64), qty=np.zeros(n), dn=np.zeros(n, np.int64),
               book=np.zeros(n, np.int64), net1=np.zeros(n), net2=np.full(n, np.nan), net2_k2=np.full(n, np.nan),
               net2t=np.full(n, np.nan), xr1=np.zeros(n, np.int64), xr2=np.full(n, -1, np.int64),
               xr2_k2=np.full(n, -1, np.int64), xr2t=np.full(n, -1, np.int64), er_sig=np.zeros(n, np.int64),
               expiry=np.zeros(n, bool))
    # baseline 2x at 1 / 2 lots (levels at SLIP2) and ticks-only, on the same units (not re-walked)
    for key, slip, k in (("2", tuple(E.SLIP2), 1), ("2_k2", tuple(E.SLIP2), 2),
                         ("2t", (E.SLIP1[0], E.SLIP1[1], E.SLIP1[2], 2.0), 1)):
        E.SLIP = slip
        try:
            prk = Z.priced(ARM, uA, k, lock="LBE")
        finally:
            E.SLIP = tuple(E.SLIP1)
        for i, (g, j) in enumerate(gj):
            r = prk[g][j]
            assert r is not None and int(r["er"]) == int(walked[i]["er"]), (key, i)
            out["net" + key][i] = float(r["net"])
            out["xr" + key][i] = int(r["xr"])
        print("priced", key, round(float(np.nansum(out["net" + key]))), flush=True)
    Pth = np.full((n, 3, 5, 375), np.nan, np.float32)
    epoch = date(1970, 1, 1).toordinal()
    ex = S6.exits(ARM)
    by_und: dict = {}
    for i, t in enumerate(walked):
        by_und.setdefault(t["und"], []).append(i)
    for u, idx in by_und.items():
        days = M["r51data"].load(u)
        for i in idx:                                  # every column written at the row's own index i
            t = walked[i]
            g, j = gj[i]
            c = uA[g][1][j]
            d = S6._d(t["day"])
            D = days[d]
            assert (c["side"], float(c["strike"])) == (t["side"], float(t["strike"]))
            out["und"][i] = u
            out["side"][i] = t["side"]
            out["strike"][i] = float(t["strike"])
            out["er"][i] = int(t["er"])
            out["sq"][i] = int(E.sq_row(D, ex))
            fx = c.get("fx", -1)
            out["fx"][i] = int(fx if fx is not None else -1)
            out["qty"][i] = float(t["qty"])
            out["dn"][i] = d.toordinal() - epoch
            out["book"][i] = int(c.get("book") or uA[g][0][2])
            out["net1"][i] = float(t["net"])
            out["xr1"][i] = int(t["xr"])
            out["er_sig"][i] = int(c["er"])
            out["expiry"][i] = bool(D.expiry)
            for m in MONEY:
                C = D.contract(t["side"], strike_of(float(t["strike"]), t["side"], m, STEP[u]))
                if C is not None:
                    Pth[i, m] = C
            st = E.stack(u, D)
            assert np.allclose(np.nan_to_num(Pth[i, 1]), np.nan_to_num(st.S[st.idx(t["side"], t["strike"])].astype(np.float32)))
        M["r51data"]._CACHE.pop(u, None)
        E._STACKS.clear()
        print(u, len(idx), flush=True)
    # parity with R212 (the same method, its own run)
    z = np.load(R212)
    par = dict(vs_r212_k1=float(np.abs(out["net2"] - z["LIQ_net_s2_1"]).max()),
               vs_r212_k2=float(np.abs(out["net2_k2"] - z["LIQ_net_s2_2"]).max()))
    print(par, flush=True)
    assert par["vs_r212_k1"] < 1e-6 and par["vs_r212_k2"] < 1e-6, par
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(PATHS, P=Pth, **out)
    df, _ = load()
    check_against_r202(df, ref)
    has = {MONEY_NAME[m]: int(np.isfinite(Pth[:, m, 0]).any(axis=1).sum()) for m in MONEY}
    meta = dict(rows=n, has_path=has, fx_set=int((out["fx"] >= 0).sum()), books=sorted(set(out["book"].tolist())),
                expiry_rows=int(out["expiry"].sum()), **par, built="1 Dec 2026")
    (CACHE / "liq_paths_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    {"build": cmd_build}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
