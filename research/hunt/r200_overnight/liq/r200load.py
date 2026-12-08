"""R200 Liquidity 15+5: the ONE loader for everything in this folder (PREREG.md: the search may use only rows dated up to
31 Dec 2025; the locked holdout 1 Jan - 13 Nov 2026 is never read here).

Every table this folder reads comes through a function below, and each drops every row dated 2026-01-01 or later at load
time, before any caller sees it. Index minute files of 2026 are never even opened. test_r200liq.py proves it.
Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HOLDOUT_START = pd.Timestamp("2026-01-01")
CACHE = Path("~/.cache/iraalgo/r200/liq").expanduser()
LIQ_DS = Path("~/.cache/iraalgo/r199/liq_dataset.parquet").expanduser()
R72_DS = Path("~/.cache/iraalgo/r199/r72_dataset.parquet").expanduser()
LAKES = (Path("~/.cache/iraalgo/r198_lake").expanduser(),            # 2021 - 2023 index minutes
         Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser())  # 2024 - 2026 (2026 never opened)
YEARS = (2021, 2022, 2023, 2024, 2025)


def drop_holdout(df: pd.DataFrame, col: str = "day") -> pd.DataFrame:
    """Rows strictly before 2026-01-01 only; `col` becomes a Timestamp (normalised to the day)."""
    out = df.copy()
    out[col] = pd.to_datetime(out[col])
    if getattr(out[col].dt, "tz", None) is not None:
        out[col] = out[col].dt.tz_localize(None)
    out = out[out[col] < HOLDOUT_START].reset_index(drop=True)
    assert (out[col] < HOLDOUT_START).all()
    return out


def load_liq(path: Path = LIQ_DS) -> pd.DataFrame:
    """R199's Liquidity dataset, 2021 - 2025 rows only, sorted by day and signal minute."""
    df = drop_holdout(pd.read_parquet(path), "day")
    return df.sort_values(["day", "signal_minute", "book"], kind="stable").reset_index(drop=True)


def load_r72(path: Path = R72_DS) -> pd.DataFrame:
    """R199's R72 candidates (day, und, side C/P, t), 2021 - 2025 rows only (cross-arm context features)."""
    df = pd.read_parquet(path, columns=["day", "und", "t", "f_side"])
    return drop_holdout(df, "day")


def load_index(und: str, years=YEARS) -> pd.DataFrame:
    """1-minute index rows of `und` (day, minute of day, o, h, l, c) for years <= 2025 only; a 2026 file is refused."""
    parts = []
    for y in years:
        if int(y) >= HOLDOUT_START.year:
            raise ValueError("2026 index minutes are the locked holdout")
        for lake in LAKES:
            p = lake / f"index_1m_{und}_{y}.parquet"
            if p.exists():
                parts.append(pd.read_parquet(p, columns=["open", "high", "low", "close", "ts"]))
                break
    if not parts:
        return pd.DataFrame(columns=["day", "minute", "o", "h", "l", "c"])
    d = pd.concat(parts, ignore_index=True)
    ts = pd.to_datetime(d["ts"])
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    out = pd.DataFrame({"day": ts.dt.normalize(), "minute": ts.dt.hour * 60 + ts.dt.minute,
                        "o": d["open"].values, "h": d["high"].values, "l": d["low"].values, "c": d["close"].values})
    out = drop_holdout(out, "day")
    return out.sort_values(["day", "minute"]).drop_duplicates(["day", "minute"]).reset_index(drop=True)


def years_of(df: pd.DataFrame) -> np.ndarray:
    return pd.to_datetime(df["day"]).dt.year.values


OPT_LAKES = LAKES + (Path("~/.cache/iraalgo/r199/liq/bn_lake").expanduser(),)


def load_opt_oi(und: str, year: int, days=None) -> pd.DataFrame:
    """Nearest-expiry (WEEK) option minutes of `und` in `year` <= 2025: (day, m = minute - 09:15, s 'C'/'P', strike,
    oi); first print of a minute kept (R199's oi_table rule); a 2026 year is refused; rows >= 2026 are dropped."""
    if int(year) >= HOLDOUT_START.year:
        raise ValueError("2026 option minutes are the locked holdout")
    for lake in OPT_LAKES:
        p = lake / f"opt_{und}_WEEK_{year}.parquet"
        if p.exists():
            o = pd.read_parquet(p, columns=["ts", "side", "strike", "oi", "close"])
            break
    else:
        return pd.DataFrame(columns=["day", "m", "s", "strike", "oi"])
    ts = pd.to_datetime(o["ts"])
    if getattr(ts.dt, "tz", None) is not None:
        ts = ts.dt.tz_localize(None)
    out = pd.DataFrame({"day": ts.dt.normalize(), "m": (ts.dt.hour * 60 + ts.dt.minute - (9 * 60 + 15)).values,
                        "s": o["side"].astype(str).str[0].str.upper().values, "strike": o["strike"].astype(float).values,
                        "oi": o["oi"].astype(float).values, "close": o["close"].astype(float).values})
    if days is not None:
        out = out[out["day"].isin(pd.to_datetime(pd.Series(list(days))))]
    out = drop_holdout(out, "day")
    return out.drop_duplicates(["day", "m", "s", "strike"], keep="first").reset_index(drop=True)
