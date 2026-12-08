"""R198 data (PREREG.md): R29's tables, the ATM straddle and ATM IV grids for 2021-2023, built with R196's own code.

    python3 -I research/hunt/r198_pr19_unseen/r198data.py build        # tables -> ~/.cache/iraalgo/r198 (outside git)
    python3 -I research/hunt/r198_pr19_unseen/r198data.py coverage     # -> results/coverage.json

The four traded indices go through R196's `liq196data.build` (index table, R29 option table, straddle grid) and get both
IV grids: Liquidity's (`liq196data.load_iv`, window from the config) and R72's (`r72_iv_<UND>.npz`). R196's R72 `iv_grid`
keeps IV only from 1 Jun 2024, so the same rule is re-run here without that floor (`iv_grid`). BANKNIFTY (never traded:
it only votes in R72's breadth) gets its index table and empty grids. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as C  # noqa: E402  (sets the paths first)

KL = C.setup_liq()

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import liq196data as RD  # noqa: E402
import r29data as D29  # noqa: E402

N = 375


def iv_grid(und: str, lake: Path = C.LAKE, first: date = C.FIRST, last: date = C.LAST) -> dict:
    """{day ordinal: (375,) mean of the ATM (offset 0) CE / PE IV > 0 at each minute}: R196's R72 rule
    (r196study.iv_grid) with the window taken from R198's settings instead of its fixed 1 Jun 2024 floor."""
    out = {}
    for p in sorted(Path(lake).glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "offset", "side", "iv"])
        o = o[(o.offset == 0) & (o.iv > 0) & (o.ts.dt.date >= first) & (o.ts.dt.date <= last)]
        if not len(o):
            continue
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        g = o.groupby(["d", "m"]).iv.mean()
        for d, s in g.groupby(level=0):
            a = out.setdefault(int(d), np.full(N, np.nan))
            a[s.index.get_level_values(1).values] = s.values
        del o
    return out


def _save_grid(path: Path, g: dict):
    ds = np.array(sorted(g), dtype=np.int64)
    np.savez(path, days=ds, s=np.stack([g[d] for d in ds]) if len(ds) else np.zeros((0, N)))


def build():
    C.OUT.mkdir(parents=True, exist_ok=True)
    (C.OUT / "r29").mkdir(parents=True, exist_ok=True)
    info = {}
    for u in C.EXEC:
        info[u] = RD.build(u)
        RD.load_iv(u)                                         # Liquidity's IV grid (liq_iv_<UND>.npz)
        _save_grid(C.OUT / f"r72_iv_{u}.npz", iv_grid(u))     # R72's IV grid
        print(info[u], flush=True)
    M = D29.index_minutes("BANKNIFTY")
    M = M[(pd.to_datetime(M.day).dt.date >= KL.HIST_FROM)].reset_index(drop=True)
    M.to_parquet(KL.K29.OUT / "idx_BANKNIFTY.parquet")
    for name in ("strad", "liq_iv", "r72_iv"):
        _save_grid(C.OUT / f"{name}_BANKNIFTY.npz", {})
    info["BANKNIFTY"] = dict(index_days=int(M.day.nunique()), options="not used (Ex-BN)")
    (C.OUT / "build_info.json").write_text(json.dumps(info, indent=1, default=str))
    return info


def coverage() -> dict:
    """Per index and year: index days (>= 1 good minute), short index days (< 300 minutes), option days (an ATM row),
    index days with no option minutes, expiry days found, days with an ATM straddle at 09:20."""
    out = {}
    for u in C.UNDS:
        M = D29.load_index(u)
        M = M[M.flag == "ok"]
        dd = pd.to_datetime(M.day).dt.date
        cnt = dd.value_counts()
        op = D29.load_options(u) if u in C.EXEC else None
        strad = RD.load_strad(u)
        for y in ("2021", "2022", "2023"):
            idays = {d for d in cnt.index if str(d.year) == y}
            odays = {date.fromordinal(d) for d in op.atm} if op is not None else set()
            odays = {d for d in odays if str(d.year) == y}
            sd = {date.fromordinal(d) for d, a in strad.items() if np.isfinite(a[5])}
            out.setdefault(u, {})[y] = dict(
                index_days=len(idays), short_index_days=int(sum(cnt[d] < 300 for d in idays)),
                option_days=len(odays), index_days_without_options=len(idays - odays),
                first_option_day=str(min(odays)) if odays else None,
                expiry_days=len([d for d in (op.expiry if op is not None else ()) if str(date.fromordinal(d).year) == y]),
                straddle_0920_days=len({d for d in sd if str(d.year) == y}))
    idx_daily = C.LAKE / "index_daily.parquet"
    if idx_daily.exists():
        d = pd.read_parquet(idx_daily)
        d["y"] = pd.to_datetime(d.date).dt.year
        out["_index_daily_rows"] = {s: {str(y): int(n) for y, n in g.groupby("y").size().items() if 2021 <= y <= 2023}
                                    for s, g in d.groupby("symbol")}
    C.RESULTS.mkdir(exist_ok=True)
    (C.RESULTS / "coverage.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    cmd = (sys.argv[1:] or [""])[0]
    if cmd == "build":
        build()
    elif cmd == "coverage":
        print(json.dumps(coverage(), indent=1))
    else:
        sys.exit(__doc__)
