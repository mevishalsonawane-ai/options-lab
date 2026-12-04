"""R221 step 0 (PREREG.md): rebuild R220's per-trade records (every one of its 2,196 variants, standalone, under the
account walk) with R220's own code (r220study.pack / run_variant), so families C and E can select on training days only.
The rebuilt totals are checked against R220's all_variants.csv.gz (trades and 2x net per variant must match).

    python3 research/hunt/r221_combinations/r221rebuild.py      # -> ~/.cache/iraalgo/r221/r220_trades.pkl (outside git)

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import gzip
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
R220 = HERE.parent / "r220_online_backtest"
for p in (str(R220), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220study as ST  # noqa: E402

CACHE = ST.CACHE.parent / "r221"
TRADES = CACHE / "r220_trades.pkl"


def _work(key):
    sid, si = key
    vs = [v for v in ST.variants() if v["sid"] == sid and v["si"] == si]
    c = ST.pack(sid, si)
    out = {v["id"]: ST.run_variant(c, v["stop"], v["tgt"]) for v in vs}
    ST._SIG.pop((sid, si), None)
    return out


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    V = ST.variants()
    keys = sorted({(v["sid"], v["si"]) for v in V})
    t0 = time.time()
    trades = {}
    with get_context("fork").Pool(4) as pool:
        for n, out in enumerate(pool.imap_unordered(_work, keys)):
            trades.update(out)
            if n % 20 == 0:
                print(n, len(keys), round(time.time() - t0), flush=True)
    assert len(trades) == len(V) == 2196
    with gzip.open(R220 / "results" / "all_variants.csv.gz", "rt") as f:
        ref = pd.read_csv(f).set_index("id")
    bad = []
    for vid, tr in trades.items():
        r = ref.loc[vid]
        if int(r.trades) != len(tr) or abs(float(r.net2) - round(float(tr.net2.sum()))) > 1:
            bad.append((vid, int(r.trades), len(tr), float(r.net2), float(tr.net2.sum())))
    print("mismatches", len(bad), bad[:5])
    assert not bad, "the rebuild must equal R220's published rows"
    pd.to_pickle(trades, TRADES)
    print("saved", TRADES, round(time.time() - t0))


if __name__ == "__main__":
    main()
