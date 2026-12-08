"""R207 data (PREREG.md, Amendments A and B): R206's R52 rows of 20 Nov 2024 - 13 Nov 2026 only, their option paths at
ATM / 1-ITM / 2-ITM, the walk-forward blocks and the random-entry twin pool.

    python3 -I research/hunt/r207_r52_winrate65/r207data.py build    # -> ~/.cache/iraalgo/r207 (outside git)

`load()` is the one loader of the search. It keeps only the period (Amendment B: nothing before 20 Nov 2024, nothing after
13 Nov 2026) and only R206's baseline-eligible rows (not on the index's expiry day). It opens R206's 2026 path file only once
R206's holdout step has finished (its HOLDOUT_READ marker and holdout.json exist): 2026 was read once there, so it is not
virgin. Signal source: the index (R52's value area and 09:20 open); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
R206 = HERE.parent / "r206_r52_enhance"
for p in (str(HERE), str(R206)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r206cfg as K6  # noqa: E402

FROM, TO = date(2024, 11, 20), date(2026, 11, 13)
EMBARGO = 5
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)),
          ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BLOCK_NAMES = tuple(b[0] for b in BLOCKS)
MONEY = (0, 1, 2)                   # ATM, 1-ITM (R206's strike), 2-ITM
MONEY_NAME = {0: "ATM", 1: "1ITM", 2: "2ITM"}
OUT = K6.CACHE / "r207"
PATHS = OUT / "r207_paths.npz"      # ATM and 2-ITM paths of the period's rows (and the rebuilt 1-ITM, for the check)
POOL = OUT / "r207_twin_pool.npz"
HOLDOUT_MARKER = K6.RESULTS / "HOLDOUT_READ"
HOLDOUT_JSON = K6.RESULTS / "holdout.json"


def holdout_done() -> bool:
    """R206's holdout step has finished: its marker and its result both exist."""
    return HOLDOUT_MARKER.exists() and HOLDOUT_JSON.exists()


def in_period(days) -> np.ndarray:
    return np.array([FROM <= d <= TO for d in days], bool)


def block_of(d: date) -> str:
    for name, a, b in BLOCKS:
        if a <= d <= b:
            return name
    return ""


def strike_of(row, money: int) -> float:
    """ATM = R206's strike_atm; 1-ITM = R206's strike; 2-ITM = ATM - 2 steps for a call, + 2 for a put."""
    if money == 1:
        return float(row["strike"])
    return float(row["strike_atm"]) - int(row["s"]) * money * K6.STEP[row["und"]]


# ------------------------------------------------------------------------------------------------ the loader
def load(path: Path | None = None, with_paths: bool = False):
    """The period's eligible rows (sorted by day, index); with_paths: also {money: (n, 5, 375) float32} (NaN where the
    contract has no rows) - the 1-ITM paths are R206's own."""
    df = pd.read_parquet(path or K6.DATASET, filters=[("day", ">=", FROM), ("day", "<=", TO)])
    df["day"] = pd.to_datetime(df.day).dt.date
    keep = in_period(df.day) & ~df.expiry_day.values.astype(bool)
    df = df.loc[keep].sort_values(["day", "und"], kind="mergesort").reset_index(drop=True)
    assert all(FROM <= d <= TO for d in df.day)
    df["bse"] = df.und.isin(list(K6.BSE)).values
    df["block"] = [block_of(d) for d in df.day]
    if not with_paths:
        return df
    need26 = any(d >= K6.HOLDOUT_FROM for d in df.day)
    files = [K6.PATHS]
    if need26:
        if not holdout_done():
            raise PermissionError("R206's holdout step has not finished: the 2026 path file stays closed")
        files.append(K6.PATHS_HOLDOUT)
    pos, Ps = {}, []
    for k, f in enumerate(files):
        z = np.load(f)
        for i, r in enumerate(z["row_id"]):
            pos[int(r)] = (k, i)
        Ps.append(z["P"])
    P1 = np.stack([Ps[pos[int(r)][0]][pos[int(r)][1]] for r in df.row_id]).astype(np.float32)
    out = {1: P1}
    z = np.load(PATHS)
    idx = {int(r): i for i, r in enumerate(z["row_id"])}
    for m, key in ((0, "P0"), (2, "P2")):
        out[m] = z[key][[idx[int(r)] for r in df.row_id]]
    return df, out


def folds(df: pd.DataFrame) -> list:
    """(block, train mask, test mask): train = rows from 20 Nov 2024 dated before the 5th-last trading day (the distinct
    days present) before the block's first day; test = the block's rows."""
    d = np.array(list(df.day))
    cal = sorted(set(d))
    out = []
    for name, a, b in BLOCKS:
        before = [x for x in cal if x < a]
        cut = before[-EMBARGO] if len(before) >= EMBARGO else a
        tr = np.array([FROM <= x < cut for x in d])
        te = np.array([a <= x <= b for x in d])
        out.append((name, tr, te))
    return out


def thresholds_span(df: pd.DataFrame) -> np.ndarray:
    """T1's training rows: the only rows the family-B quantile thresholds are read from (features only)."""
    return folds(df)[0][1]


# ------------------------------------------------------------------------------------------------ build (ATM / 2-ITM paths, twins)
def cmd_build():
    import r206data as D6
    import r29cfg as K29
    OUT.mkdir(parents=True, exist_ok=True)
    full = pd.read_parquet(K6.DATASET, filters=[("day", ">=", FROM), ("day", "<=", TO)])
    full["day"] = pd.to_datetime(full.day).dt.date
    full = full[in_period(full.day)].reset_index(drop=True)
    n = len(full)
    P0 = np.full((n, 5, K6.N), np.nan, np.float32)
    P2 = np.full((n, 5, K6.N), np.nan, np.float32)
    P1r = np.full((n, 5, K6.N), np.nan, np.float32)
    sig_days = sorted(set(full.day[~full.expiry_day.values.astype(bool)]))
    pool_meta, pool_P = [], []
    for u in K6.UNDS:
        tabs = D6.load_tables(u)
        arr, days = D6.index_days(u)
        dset = set(days)
        for i in np.flatnonzero(full.und.values == u):
            r = full.iloc[i]
            op = tabs[r.era]
            d = r.day.toordinal()
            for m, A in ((0, P0), (1, P1r), (2, P2)):
                p = op.path(d, r.side, strike_of(r, m)) if op is not None else None
                if p is not None:
                    A[i] = p
        # twin pool: every index x side x strike at 09:20 on the signal days (not its own expiry day)
        for dd in sig_days:
            d = dd.toordinal()
            op = tabs[K6.era_of(dd)]
            if op is None or d in op.expiry or d not in dset:
                continue
            k = days.index(d)
            if k == 0:
                continue
            spot = D6.spot_0919(arr[d])
            if not np.isfinite(spot):
                continue
            qty = int(K29.lot(u, dd))
            atm = D6.atm_strike(spot, u)
            for s in (1, -1):
                typ = "C" if s > 0 else "P"
                for m in MONEY:
                    p = op.path(d, typ, atm - s * m * K6.STEP[u])
                    if p is None:
                        continue
                    pool_meta.append((d, u, s, m, qty))
                    pool_P.append(p.astype(np.float32))
        print(u, "rows", int((full.und.values == u).sum()), "pool", len(pool_P), flush=True)
        del tabs
    np.savez_compressed(PATHS, row_id=full.row_id.values.astype(np.int64), P0=P0, P1r=P1r, P2=P2)
    pm = pd.DataFrame(pool_meta, columns=["day", "und", "s", "money", "qty"])
    np.savez_compressed(POOL, day=pm.day.values.astype(np.int64), und=pm.und.values.astype(str), s=pm.s.values,
                        money=pm.money.values, qty=pm.qty.values, P=np.stack(pool_P))
    has = {MONEY_NAME[m]: int(np.isfinite(A[:, 0]).any(axis=1).sum()) for m, A in ((0, P0), (1, P1r), (2, P2))}
    meta = dict(rows=n, has_path=has, pool=len(pool_P), signal_days=len(sig_days))
    (OUT / "r207_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


def load_pool():
    z = np.load(POOL, allow_pickle=True)   # our own file (the index names were saved as objects)
    meta = pd.DataFrame(dict(day=[date.fromordinal(int(x)) for x in z["day"]], und=z["und"], s=z["s"], money=z["money"],
                             qty=z["qty"]))
    keep = in_period(meta.day)
    return meta[keep].reset_index(drop=True), z["P"][keep]


if __name__ == "__main__":
    {"build": cmd_build}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
