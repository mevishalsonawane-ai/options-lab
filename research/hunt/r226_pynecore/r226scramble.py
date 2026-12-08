"""R226 look-ahead scramble (PREREG.md): two cuts on a 140-session NIFTY slice. After each cut every index minute is a
random walk from the cut's close; every timeframe file (chart and request.security) is rebuilt from those minutes. Each
strategy runs at s0, 15 minutes, on the base slice and on each scrambled slice; every entry whose signal bar ended at or
before the cut must be the same (time, side, price).

    python3 -I research/hunt/r226_pynecore/r226run.py scramble [k/n] [workers]   # -> cache/r226/scramble/<stem>.json
    (extra settings / timeframes for the top 10: r226scramble.check(stem, sk, tf))
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226data as DA  # noqa: E402
import r226run as RN  # noqa: E402

OUT = RN.CACHE / "scramble"
SESSIONS = 140
CUTS = ((11, "A"), (23, "B"))         # seeds (fixed before any run)


def _slice_minutes(seed: int):
    """The base slice and its cut: every NIFTY minute from 1 Jan 2021 to the end of sessions [a, a + 140) (a in 2022 - 2026),
    cut at session 100 - 135 of that window, a random minute (Amendment A: the whole history before it is kept, so the
    daily / weekly / yearly files and long look-backs have their warm-up)."""
    rng = np.random.default_rng(seed)
    x = DA.minutes("NIFTY")
    days = np.array(sorted(x.ts.dt.date.unique()))
    days = days[days >= pd.Timestamp("2022-01-01").date()]
    a = int(rng.integers(0, len(days) - SESSIONS))
    sl = days[a:a + SESSIONS]
    x = x[x.ts.dt.date <= sl[-1]].reset_index(drop=True)
    cut_day = sl[int(rng.integers(100, 136))]
    dm = x[x.ts.dt.date == cut_day]
    cut_ts = dm.ts.iloc[int(rng.integers(30, len(dm) - 30))]
    return x, cut_ts, rng


def scrambled(x: pd.DataFrame, cut_ts, rng) -> pd.DataFrame:
    """Every minute after cut_ts replaced by a random walk from the cut minute's close (same scale as the slice)."""
    y = x.copy()
    after = y.ts > cut_ts
    n = int(after.sum())
    c0 = float(y.loc[~after, "close"].iloc[-1])
    sd = float(np.nanstd(np.diff(np.log(x.close.values)))) or 5e-4
    path = c0 * np.exp(np.cumsum(rng.normal(0, sd, n)))
    o = np.r_[c0, path[:-1]]
    hi = np.maximum(o, path) * (1 + np.abs(rng.normal(0, sd / 2, n)))
    lo = np.minimum(o, path) * (1 - np.abs(rng.normal(0, sd / 2, n)))
    y.loc[after, "open"], y.loc[after, "close"], y.loc[after, "high"], y.loc[after, "low"] = o, path, hi, lo
    return y


def write_set(x: pd.DataFrame, tag: str):
    """Every timeframe file for a minute series, as IDX_<tag>_<tf> (NSE session settings)."""
    D = DA.WORK / "data"
    for tf in DA.INTRADAY + DA.HIGHER:
        nm = f"IDX_{tag}_{DA.tf_name(tf)}"
        if (D / f"{nm}.ohlcv").exists():
            continue
        b = DA.bars(x, tf)
        if len(b) < 2:                      # PyneCore cannot read a one-bar file (short synthetic sets only)
            continue
        out = pd.DataFrame(dict(time=b.ts.dt.tz_convert("UTC").dt.strftime("%Y-%m-%dT%H:%M:%SZ"), open=b.open,
                                high=b.high, low=b.low, close=b.close, volume=b.volume))
        csv = D / f"{nm}.csv"
        out.to_csv(csv, index=False)
        (D / f"{nm}.toml").write_text(DA.toml_text("NIFTY", tf))
        r = subprocess.run([str(DA.PYNE), "data", "convert-from", str(csv), "-p", "IDX", "-s", tag, "-tz", "UTC"],
                           cwd=DA.PW, env=dict(os.environ, PYNE_NO_LOGO="1"), capture_output=True, text=True)
        assert (D / f"{nm}.ohlcv").exists(), r.stdout + r.stderr
        csv.unlink()


def prepare() -> dict:
    """Builds the base and scrambled data sets once; returns {cut: (base tag, scrambled tag, cut time ISO)}."""
    meta_f = OUT / "cuts.json"
    if meta_f.exists():
        return json.loads(meta_f.read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {}
    for seed, name in CUTS:
        x, cut_ts, rng = _slice_minutes(seed)
        write_set(x, f"SCRBASE{name}")
        write_set(scrambled(x, cut_ts, rng), f"SCRX{name}")
        meta[name] = dict(base=f"SCRBASE{name}", scr=f"SCRX{name}", cut=cut_ts.isoformat(), first=str(x.ts.iloc[0]),
                          last=str(x.ts.iloc[-1]))
    meta_f.write_text(json.dumps(meta, indent=1))
    return meta


def _run_on(script: str, tag: str, tf, label: str) -> dict:
    """PyneCore on one data set: chart = IDX_<tag>_<tf>, every request.security timeframe from the same set."""
    return RN.pyne_run(script, "NIFTY", tf, label, data=f"IDX_{tag}_{DA.tf_name(tf)}", sec_und=tag)


def entries_before(tr: dict, cut, tf) -> list:
    """Entries whose signal bar ended at or before the cut (bar start + tf <= cut)."""
    if not tr or not tr.get("n"):
        return []
    out = []
    for t, s, p in zip(tr["et"], tr["side"], tr["ep"]):
        ts = pd.Timestamp(t)
        if ts + pd.Timedelta(minutes=tf) <= cut:
            out.append((str(ts), int(s), round(float(p), 2)))
    # 7 Dec: PyneCore lists trades in the order they CLOSE, and partial exits split one entry into several rows; both depend
    # on prices after the cut. The entries themselves are compared: unique, in time order.
    return sorted(set(out))


def _first_diff(eb: list, es: list):
    """The first entry that differs; when one list is a longer copy of the other, the first extra entry (7 Dec)."""
    if eb == es:
        return None
    for x, y in zip(eb, es):
        if x != y:
            return [x, y]
    n = min(len(eb), len(es))
    return [eb[n] if n < len(eb) else None, es[n] if n < len(es) else None]


def check(stem: str, sk: str = "s0", tf: int = 15, vals: dict | None = None) -> dict:
    meta = prepare()
    script = RN.setting_script(stem, sk, vals or {})
    res = dict(stem=stem, setting=sk, tf=tf, cuts={})
    for name, m in meta.items():
        cut = pd.Timestamp(m["cut"])
        b = _run_on(script, m["base"], tf, f"scr_{stem}_{sk}_{tf}_{name}_b")
        s = _run_on(script, m["scr"], tf, f"scr_{stem}_{sk}_{tf}_{name}_s")
        if b["status"] != "ok" or s["status"] != "ok":
            res["cuts"][name] = dict(status=f"{b['status']}/{s['status']}", err=(b.get("err") or s.get("err"))[-400:])
            continue
        eb, es = entries_before(b.get("trades"), cut, tf), entries_before(s.get("trades"), cut, tf)
        res["cuts"][name] = dict(status="ok", checked=len(eb), changed=int(eb != es),
                                 first_diff=_first_diff(eb, es))
    oks = [c for c in res["cuts"].values() if c["status"] == "ok"]
    res["clean"] = bool(oks) and all(c["changed"] == 0 for c in oks)
    res["entries_checked"] = sum(c["checked"] for c in oks)
    return res


def _one(stem):
    f = OUT / f"{stem}.json"
    if f.exists():
        return stem, "cached"
    r = check(stem)
    f.write_text(json.dumps(r))
    return stem, r["clean"]


def run(spec=None, workers=4):
    prepare()
    todo = RN._slice(RN.stems(), spec)
    with ProcessPoolExecutor(workers) as ex:
        for n, (s, c) in enumerate(ex.map(_one, todo), 1):
            if n % 20 == 0 or c is False:
                print("scramble", n, len(todo), s, c, flush=True)
    print("scramble done", spec, flush=True)
