"""R225 Amendment B: Yahoo Finance's split events (Yahoo records bonus issues as splits, e.g. WIPRO's 2019 1:3 bonus as
4:3) for every stock ever in the R225 universe or in today's Nifty 500 list (yahoo_needed.json; else every panel symbol), cached to ~/.cache/iraalgo/r225/yahoo_splits.json (outside git). Polite: one request at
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
        if e.code == 429:
            return "slow"
        return None if e.code == 404 else "retry"
    except Exception:
        return "retry"
    res = (d.get("chart") or {}).get("result")
    if not res:
        return None
    sp = (res[0].get("events") or {}).get("splits") or {}
    return [[int(v["date"]), float(v["numerator"]), float(v["denominator"])] for v in sp.values()]


def main():
    need = C / "yahoo_needed.json"         # the stocks ever in the universe + today's Nifty 500 (others never matter)
    if need.exists():
        syms = json.loads(need.read_text())
    else:
        z = np.load(C / "panel.npz")
        syms = sorted(set(str(s) for s in z["syms"]))
    got = json.loads(OUT.read_text()) if OUT.exists() else {}
    for k, s in enumerate(syms):
        if s in got:
            continue
        for a in range(6):
            r = fetch(s)
            if r not in ("retry", "slow"):
                break
            time.sleep(60 if r == "slow" else 3 * (a + 1))      # Yahoo's rate limit: wait a minute
        if r in ("retry", "slow"):
            print("gave up", s, r, flush=True)
            continue
        got[s] = r
        if k % 50 == 0:
            OUT.write_text(json.dumps(got))
            print(k, len(syms), flush=True)
        time.sleep(0.4)
    OUT.write_text(json.dumps(got))
    print("done", len(got), sum(v is not None for v in got.values()), sum(bool(v) for v in got.values()), flush=True)


if __name__ == "__main__":
    main()
