"""R226 data (PREREG.md): NIFTY and SENSEX index bars for PyneCore, built from the Drive lake's 1-minute index files, plus
the PyneCore work folder (outside git).

    python3 -I research/hunt/r226_pynecore/r226data.py bars      # -> ~/.cache/iraalgo/r226/pw/workdir/data/*.ohlcv
    python3 -I research/hunt/r226_pynecore/r226data.py scripts   # copies the cloned compiled scripts into the work folder

Bars: 09:15-15:29 IST only, built per session (a bar never spans two sessions; the last bar of the day may be short), OHLC
clamped so high >= open/close >= low (the lake has 3 of 33,704 15-minute bars that break it). The index has no volume:
volume is 0 on every bar. Option minutes for pricing are R218's cubes (r220data.Market), built from the same lake.
Plain-English notes, 7 Dec 2026.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

C = Path("~/.cache/iraalgo").expanduser()
LAKE = Path(os.environ.get("R226_LAKE", C / "r226/lake"))
PW = Path(os.environ.get("R226_PW", C / "r226/pw"))
WORK = PW / "workdir"
PYNE = Path(os.environ.get("R226_PYNE", "/tmp/claude-0/s/588946188820/scratchpad/pyne-venv/bin/pyne"))
CLONE = Path(os.environ.get("R226_CLONE", "/tmp/claude-0/s/588946188820/scratchpad/ext/pynecore-strategies"))
UNDS = ("NIFTY", "SENSEX")
FIRST = "2021-01-01"                       # warm-up from here; trades only from 2 Aug 2021 (the option span)
LAST = "2026-11-13"
# every timeframe a script may request that we can build from the 1-minute index (TradingView strings)
INTRADAY = (1, 3, 5, 10, 15, 30, 45, 60, 120, 180, 240)
HIGHER = ("1D", "1W", "1M", "3M", "12M")
CHART_TFS = (5, 15)                        # the two chart timeframes tested (PREREG)
OPEN_MIN = 9 * 60 + 15
CLOSE_MIN = 15 * 60 + 30


def minutes(und: str) -> pd.DataFrame:
    fs = sorted(glob.glob(str(LAKE / f"index_1m_{und}_20*.parquet")))
    x = pd.concat([pd.read_parquet(f, columns=["ts", "open", "high", "low", "close"]) for f in fs])
    x["ts"] = pd.to_datetime(x.ts)
    if x.ts.dt.tz is None:
        x["ts"] = x.ts.dt.tz_localize("Asia/Kolkata")
    x["ts"] = x.ts.dt.tz_convert("Asia/Kolkata")
    m = x.ts.dt.hour * 60 + x.ts.dt.minute
    x = x[(m >= OPEN_MIN) & (m < CLOSE_MIN) & (x.close > 0)]
    x = x[(x.ts >= pd.Timestamp(FIRST, tz="Asia/Kolkata")) & (x.ts < pd.Timestamp(LAST, tz="Asia/Kolkata") + pd.Timedelta(days=1))]
    return x.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


def clamp(b: pd.DataFrame) -> pd.DataFrame:
    hi = b[["open", "high", "low", "close"]].max(axis=1)
    lo = b[["open", "high", "low", "close"]].min(axis=1)
    b = b.copy()
    b["high"], b["low"] = hi, lo
    return b


def bars(x: pd.DataFrame, tf) -> pd.DataFrame:
    """Bars of `tf` minutes (int) or '1D' / '1W' / '1M' / '3M' / '12M'. Bar time = its first minute (TradingView)."""
    agg = dict(open="first", high="max", low="min", close="last")
    if isinstance(tf, int):
        m = x.ts.dt.hour * 60 + x.ts.dt.minute - OPEN_MIN
        key = x.ts.dt.normalize() + pd.to_timedelta(OPEN_MIN + (m // tf) * tf, unit="min")
        b = x.groupby(key).agg(agg)
    else:
        d = x.ts.dt.tz_localize(None)
        per = {"1D": d.dt.to_period("D"), "1W": d.dt.to_period("W-SUN"), "1M": d.dt.to_period("M"),
               "3M": d.dt.to_period("Q"), "12M": d.dt.to_period("Y")}[tf]
        g = x.groupby(per.values)
        b = g.agg(agg)
        # the period's calendar start at 09:15 (a holiday or data gap on its first day must not shift the bar time;
        # PyneCore reads a feed's period from its smallest timestamp step)
        start = pd.PeriodIndex(g.ts.first().index).start_time if tf != "1D" else None
        if tf == "1D":
            first = pd.DatetimeIndex(g.ts.first().values).tz_localize("UTC").tz_convert("Asia/Kolkata").normalize()
        else:
            first = pd.DatetimeIndex(start).tz_localize("Asia/Kolkata")
        b.index = first + pd.Timedelta(minutes=OPEN_MIN)
    b.index.name = "ts"
    b = clamp(b.dropna().reset_index())
    b["volume"] = 0.0
    return b


def tf_name(tf) -> str:
    return str(tf) if isinstance(tf, int) else tf


def toml_text(und: str, tf) -> str:
    per = tf_name(tf)
    head = f"""[symbol]
prefix = "{'BSE' if und == 'SENSEX' else 'NSE'}"
description = "{und} index (IraAlgo lake, 1-minute Dhan)"
ticker = "{und}"
currency = "INR"
basecurrency = "INR"
period = "{per}"
type = "index"
mintick = 0.05000000
pricescale = 20
minmove = 1
pointvalue = 1.00000000
mincontract = 0.00010000  # PyneCore's own default; 1 floored small strategy sizes to 0 (7 Dec, Amendment C)
timezone = "Asia/Kolkata"
session = "regular"
volumetype = "base"

"""
    # 7 Dec (Amendment F): every weekday, Saturday and Sunday included: NSE / BSE held special weekend sessions (20 Jan,
    # 2 Mar, 18 May 2024; budget days 1 Feb 2025 / 2026; Muhurat 8 Nov 2026) that are in the data, and a Monday - Friday
    # calendar made PyneCore's request.security reject their bars (5 strategies could not run).
    s = "# Opening hours\n" + "".join(f'[[opening_hours]]\nday = {d}\nstart = "09:15:00"\nend = "15:29:59"\n\n' for d in range(7))
    s += "# Session starts\n" + "".join(f'[[session_starts]]\nday = {d}\ntime = "09:15:00"\n\n' for d in range(7))
    s += "# Session ends\n" + "".join(f'[[session_ends]]\nday = {d}\ntime = "15:29:59"\n\n' for d in range(7))
    return head + s


def data_name(und: str, tf) -> str:
    return f"IDX_{und}_{tf_name(tf)}"


def cmd_bars():
    D = WORK / "data"
    D.mkdir(parents=True, exist_ok=True)
    for und in UNDS:
        x = minutes(und)
        print(und, len(x), x.ts.min(), x.ts.max(), flush=True)
        for tf in INTRADAY + HIGHER:
            b = bars(x, tf)
            nm = data_name(und, tf)
            out = pd.DataFrame(dict(time=b.ts.dt.tz_convert("UTC").dt.strftime("%Y-%m-%dT%H:%M:%SZ"), open=b.open,
                                    high=b.high, low=b.low, close=b.close, volume=b.volume))
            csv = D / f"{nm}.csv"
            out.to_csv(csv, index=False)
            for f in (D / f"{nm}.ohlcv", D / f"{nm}.toml"):
                f.unlink(missing_ok=True)
            (D / f"{nm}.toml").write_text(toml_text(und, tf))      # first, so the converter keeps its period and zone
            r = subprocess.run([str(PYNE), "data", "convert-from", str(csv), "-p", "IDX", "-s", und, "-tz", "UTC"],
                               cwd=PW, env=dict(os.environ, PYNE_NO_LOGO="1"), capture_output=True, text=True)
            assert (D / f"{nm}.ohlcv").exists(), r.stdout + r.stderr
            csv.unlink()
            print(" ", nm, len(b), flush=True)


def cmd_scripts():
    S = WORK / "scripts"
    if S.exists():
        shutil.rmtree(S)
    shutil.copytree(CLONE / "scripts", S)
    (WORK / "output").mkdir(parents=True, exist_ok=True)
    (WORK / "config").mkdir(parents=True, exist_ok=True)
    print(len(list(S.glob("strategy_*.py"))), "strategies copied")


if __name__ == "__main__":
    {"bars": cmd_bars, "scripts": cmd_scripts}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
