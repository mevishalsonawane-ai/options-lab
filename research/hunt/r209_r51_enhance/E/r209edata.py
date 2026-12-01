"""R209 family E data (PREREG.md, Amendment E): the app's own R51 trades (R202's walk), their baseline nets at 1x and 2x
on R186's engine, and each trade's option minute path at ATM / 1-ITM / 2-ITM.

    python3 research/hunt/r209_r51_enhance/E/r209edata.py build     # -> ~/.cache/iraalgo/r209/E/r51_paths.npz (outside git)

`build` re-runs R202's R51 walk (r202trades.main's R51 part: R186's engine, the R151 picker, the app's walk, 1-ITM, V5's
L500 lock) in R202's environment (the lake joined to 13 Nov 2026 and its stores), checks it trade by trade against
~/.cache/iraalgo/r202/trades.json, prices the SAME candidates again with the half-spread ticks doubled (2x, not re-walked),
and saves each trade's three contracts' (5, 375) O H L C V minutes from the same day stores the baseline was priced on.

`load()` is the search's one loader: the rows (R202's order) and the paths, nothing outside 20 Nov 2024 - 13 Nov 2026.
Signal source: the index (each index's own 5-minute Donchian-20 break); only the option is bought.
Plain-English notes, 1 Dec 2026.
1 Dec 2026 (fix): `und` and `side` were appended inside the per-index loop, so the cache held them grouped by index while
every other column is in R202's order (846 of 3,014 rows carried another trade's index and BSE flag). They are now written
by row (`row_columns`), the cache carries `layout = "by_row"`, and `load()` refuses a cache built before the fix.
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
CACHE = Path("~/.cache/iraalgo/r209/E").expanduser()
PATHS = CACHE / "r51_paths.npz"
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
FROM, TO = date(2024, 11, 20), date(2026, 11, 13)
EMBARGO = 5
LAYOUT = "by_row"                         # 1 Dec 2026 fix: und / side stored in R202's row order (see the notes above)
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


# ------------------------------------------------------------------------------------------------ pure
def strike_of(strike_1itm: float, side: str, money: int, step: float) -> float:
    """1-ITM is the trade's own strike. ATM is one step out of the money from it, 2-ITM one step further in."""
    s = 1.0 if side == "C" else -1.0
    return float(strike_1itm + s * (1 - money) * step)


def row_columns(walked: list) -> tuple:
    """(und, side) arrays in the walked trades' own order (R202's), whatever order the build visits them in."""
    n = len(walked)
    und = np.empty(n, dtype="U12")
    side = np.empty(n, dtype="U1")
    for i, t in enumerate(walked):
        und[i], side[i] = t["und"], t["side"]
    return und, side


def block_of(d: date) -> str:
    for name, a, b in BLOCKS:
        if a <= d <= b:
            return name
    return ""


def folds(days) -> list:
    """(block, train mask, test mask): train = rows from 20 Nov 2024 dated before the 5th-last trading day (the distinct
    days present) before the block's first day; test = the block's rows (R207's folds)."""
    d = np.array(list(days))
    cal = sorted(set(d))
    out = []
    for name, a, b in BLOCKS:
        before = [x for x in cal if x < a]
        cut = before[-EMBARGO] if len(before) >= EMBARGO else a
        out.append((name, np.array([FROM <= x < cut for x in d]), np.array([a <= x <= b for x in d])))
    return out


# ------------------------------------------------------------------------------------------------ the loader
def load():
    """(rows DataFrame in R202's trade order, P (n, 3, 5, 375) float64, NaN where a contract has no minute). Rows: und, day, side, strike
    (1-ITM), er (fill row), sq (square-off row), qty, bse, dn (days since 1970), net1 / net2 (the baseline at 1x / 2x),
    xr1 / xr2 (its exit rows), block."""
    z = np.load(PATHS, allow_pickle=False)
    assert "layout" in z.files and str(z["layout"]) == LAYOUT, \
        f"{PATHS} was built before the 1 Dec 2026 fix (und / side grouped by index): run `r209edata.py build` again"
    df = pd.DataFrame({k: z[k] for k in ("und", "side", "strike", "er", "sq", "qty", "dn", "net1", "net2", "xr1", "xr2",
                                         "er_sig", "expiry")})
    df["day"] = [date.fromordinal(int(x) + date(1970, 1, 1).toordinal()) for x in df.dn]
    df["bse"] = df.und.isin(BSE).values
    keep = np.array([FROM <= d <= TO for d in df.day])
    assert keep.all(), "rows outside 20 Nov 2024 - 13 Nov 2026"
    df["block"] = [block_of(d) for d in df.day]
    return df, z["P"].astype(np.float64)


# ------------------------------------------------------------------------------------------------ build
def _env():
    for k, v in ENV.items():
        os.environ[k] = str(Path(v).expanduser()) if v.startswith("~") else v
    for p in (HUNT / "r186_fixed_profit", HUNT / "r202_calendar"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def cmd_build():
    _env()
    import r186study as Z
    import r186engine as RE
    Z._extend()
    Z.GAP_HI = TO
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    E = RE.E
    ex = S6.exits("R51")
    us0 = S6.units("R51", FROM, TO)
    usA, _ = R7.apply_rule("R51", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R51", us0)
    walked = [t for t in S6.walk("R51", usA, Z.priced("R51", usA, 1, lock="L500")) if P.kept(t, sc, thr)]
    ref = json.loads(TRADES.read_text())["R51"]
    assert len(walked) == len(ref), (len(walked), len(ref))
    for t, r in zip(walked, ref):
        assert (t["und"], str(t["day"]), t["side"], float(t["strike"]), int(t["er"])) == \
            (r["und"], r["day"], r["side"], r["strike"], r["er"]), (t, r)
        assert abs(t["net"] - r["net"]) < 1.0, (t, r)
    print("walk reproduced:", len(walked), round(sum(t["net"] for t in walked)), flush=True)
    # the candidates of the walked trades, priced again at 2x (half-spread ticks doubled), not re-walked
    cand = {}
    for key, cands, _, _ in usA:
        for c in cands:
            cand[(key[0], str(key[1]), int(c["er"]), c["side"])] = c
    old = E.SLIP
    n = len(walked)
    und, side = row_columns(walked)          # by row: the loop below visits the trades grouped by index
    out = dict(und=und, side=side, strike=np.zeros(n), er=np.zeros(n, np.int64), sq=np.zeros(n, np.int64), qty=np.zeros(n),
               dn=np.zeros(n, np.int64), net1=np.zeros(n), net2=np.zeros(n), xr1=np.zeros(n, np.int64),
               xr2=np.zeros(n, np.int64), er_sig=np.zeros(n, np.int64), expiry=np.zeros(n, bool))
    Pth = np.full((n, 3, 5, 375), np.nan, np.float32)
    epoch = date(1970, 1, 1).toordinal()
    by_und: dict = {}
    for i, t in enumerate(walked):
        by_und.setdefault(t["und"], []).append(i)
    for u, idx in by_und.items():
        days = M["r51data"].load(u)
        for i in idx:
            t = walked[i]
            D = days[t["day"]]
            c = cand[(u, str(t["day"]), int(t["er_sig"]), t["side"])]
            E.SLIP = (old[0], old[1], old[2], 2.0)
            try:
                t2 = RE.price(u, D, [c], ex, 1, lock="L500")[0]
            finally:
                E.SLIP = old
            assert t2 is not None and int(t2["er"]) == int(t["er"]), (t, t2)
            sq = int(E.sq_row(D, ex))
            assert out["und"][i] == u and out["side"][i] == t["side"]
            out["strike"][i] = float(t["strike"])
            out["er"][i] = int(t["er"])
            out["sq"][i] = sq
            out["qty"][i] = float(t["qty"])
            out["dn"][i] = t["day"].toordinal() - epoch
            out["net1"][i] = float(t["net"])
            out["net2"][i] = float(t2["net"])
            out["xr1"][i] = int(t["xr"])
            out["xr2"][i] = int(t2["xr"])
            out["er_sig"][i] = int(t["er_sig"])
            out["expiry"][i] = bool(D.expiry)
            for m in MONEY:
                C = D.contract(t["side"], strike_of(float(t["strike"]), t["side"], m, STEP[u]))
                if C is not None:
                    Pth[i, m] = C
            assert np.allclose(np.nan_to_num(Pth[i, 1]), np.nan_to_num(E.stack(u, D).S[E.stack(u, D).idx(
                t["side"], t["strike"])].astype(np.float32)))
        M["r51data"]._CACHE.pop(u, None)
        E._STACKS.clear()
        print(u, len(idx), flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(PATHS, P=Pth, layout=np.array(LAYOUT), **out)
    has = {MONEY_NAME[m]: int(np.isfinite(Pth[:, m, 0]).any(axis=1).sum()) for m in MONEY}
    meta = dict(rows=n, has_path=has, sum_net1=round(float(out["net1"].sum())), built="1 Dec 2026")
    (CACHE / "r51_paths_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    {"build": cmd_build}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
