"""R225 Amendment B: Yahoo Finance's split events (Yahoo records bonus issues as splits, e.g. WIPRO's 2019 1:3 bonus as
4:3) for every symbol in the panel, cached to ~/.cache/iraalgo/r225/yahoo_splits.json (outside git). Polite: one request at
a time, 0.4 s apart, resumable. A symbol Yahoo does not know (mostly delisted ones) is stored as null.

    python3 -I research/hunt/r225_vcp/r225yahoo.py
Plain-English notes, 6 Dec 2026.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

C = Path("~/.cache/iraalgo/r225").expanduser()
OUT = C / "yahoo_splits.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?period1=1451606400&period2=1796000000&interval=1mo&events=split"


def fetch(sym: str):
    req = urllib.request.Request(URL.format(urllib.parse.quote(sym + ".NS")), headers={"User-Agent": "Mozilla/5.0"})
    try:
        d = json.loads(urllib.request.urlopen(req, timeout=30).read())
    except urllib.error.HTTPError as e:
        return None if e.code == 404 else "retry"
    except Exception:
        return "retry"
    res = (d.get("chart") or {}).get("result")
    if not res:
        return None
    sp = (res[0].get("events") or {}).get("splits") or {}
    return [[int(v["date"]), float(v["numerator"]), float(v["denominator"])] for v in sp.values()]


def main():
    z = np.load(C / "panel.npz")
    syms = sorted(set(str(s) for s in z["syms"]))
    got = json.loads(OUT.read_text()) if OUT.exists() else {}
    for k, s in enumerate(syms):
        if s in got:
            continue
        for _ in range(3):
            r = fetch(s)
            if r != "retry":
                break
            time.sleep(3)
        if r == "retry":
            continue
        got[s] = r
        if k % 100 == 0:
            OUT.write_text(json.dumps(got))
            print(k, len(syms), flush=True)
        time.sleep(0.4)
    OUT.write_text(json.dumps(got))
    print("done", len(got), sum(v is not None for v in got.values()), sum(bool(v) for v in got.values()), flush=True)


if __name__ == "__main__":
    main()
