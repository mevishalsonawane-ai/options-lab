"""R226 direction check (Boss, 9 Dec 2026: "From 449 strategies, which strategy finds the most correct direction").

Exploratory, after R226's results (not pre-registered; stated). For every strategy, setting (s0 / s1 / s2) and chart (5 / 15
minutes), each PyneCore entry is mapped to its decision minute exactly as the study does (r226study.map_trades: no look-ahead),
and the index close H minutes later (H = 15, 30, 60; same day only, never past 15:29) is compared with the close at the decision
minute. A "hit" is a move the signal's way (long: up, short: down; an unchanged close is a miss).

Market drift is removed: an entry's expected hit is the share of ALL minutes of that index and year whose H-minute move went
the signal's way (long: the up share, short: the down share), so a long-only strategy in a rising year gets no credit for the
rise. The baseline is per index-year, not per time of day (9 Dec review): entries bunched at particular times may carry
some intraday seasonality. Edge = hit rate - expected rate. Luck: the day sums of (hit - expected) are sign-flipped (robust.sign_flip_p, 10,000
flips), and Benjamini-Hochberg runs over every (strategy, setting, chart, H) cell with at least 100 entries.

Signal source: the index (NIFTY / SENSEX 1-minute closes); no option price is read.

    python3 -I research/hunt/r226_pynecore/r226direction.py      # -> results/direction.json, results/direction_cells.csv.gz
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))
import r226run as RN  # noqa: E402
import r226study as S  # noqa: E402
from research.validation import robust as RB  # noqa: E402

HS = (15, 30, 60)
N_MIN = 100
SETTINGS = ("s0", "s1", "s2")
TFS = (5, 15)


def base_rates(C: np.ndarray, years: np.ndarray, h: int) -> dict:
    """{year: (up share, down share)} of every minute's h-minute move inside its day (C: days x minutes closes)."""
    mv = C[:, h:] - C[:, :-h]
    out = {}
    for y in np.unique(years):
        x = mv[years == y]
        x = x[np.isfinite(x)]
        out[int(y)] = (float((x > 0).mean()), float((x < 0).mean())) if x.size else (0.5, 0.5)
    return out


def score(C: np.ndarray, i: int, t: int, side: int, h: int, rate: tuple) -> tuple | None:
    """(hit, expected) of one entry decided at minute t of day i, or None when t + h leaves the day or a close is missing."""
    if t + h >= C.shape[1]:
        return None
    a, b = C[i, t], C[i, t + h]
    if not (np.isfinite(a) and np.isfinite(b)):
        return None
    hit = float(b > a) if side > 0 else float(b < a)
    return hit, rate[0] if side > 0 else rate[1]


def cell(stem: str, sk: str, tf: int, mk: dict, rates: dict) -> dict | None:
    rec = {h: [] for h in HS}                         # (day key, hit, expected, side)
    for u in S.UNDS:
        r = S.load_run(stem, u, tf, sk)
        if not r or r.get("status") != "ok":
            continue
        m = mk[u]
        C = m.idx[:, 3]
        for i, t, sd, _, why in S.map_trades(r["trades"], m, tf, poc=stem in S.poc_stems(), tol=S.fill_tol(stem)):
            if why != "ok" or t < 0:
                continue
            y = int(pd.Timestamp.fromordinal(int(m.days[i])).year)
            for h in HS:
                s = score(C, i, t, sd, h, rates[(u, h)][y])
                if s is not None:
                    rec[h].append((f"{u}:{int(m.days[i])}", s[0], s[1], sd))
    out = {}
    for h, xs in rec.items():
        if not xs:
            continue
        d = pd.DataFrame(xs, columns=["day", "hit", "exp", "side"])
        lo, sh = d[d.side > 0], d[d.side < 0]
        ex = (d.hit - d.exp).groupby(d.day).sum()
        out[h] = dict(n=len(d), hit=float(d.hit.mean()), expected=float(d.exp.mean()), edge=float((d.hit - d.exp).mean()),
                      long_n=len(lo), long_hit=float(lo.hit.mean()) if len(lo) else None,
                      short_n=len(sh), short_hit=float(sh.hit.mean()) if len(sh) else None,
                      days=int(ex.size), p=RB.sign_flip_p(ex.values) if len(d) >= N_MIN else None)
    return out or None


def main():
    mk = {u: S.market(u) for u in S.UNDS}
    rates = {}
    for u, m in mk.items():
        yrs = np.array([pd.Timestamp.fromordinal(int(d)).year for d in m.days])
        for h in HS:
            rates[(u, h)] = base_rates(m.idx[:, 3], yrs, h)
    rows = []
    stems = RN.stems()
    for k, stem in enumerate(stems):
        for sk in SETTINGS:
            for tf in TFS:
                c = cell(stem, sk, tf, mk, rates)
                for h, v in (c or {}).items():
                    rows.append(dict(stem=stem, title=S.title(stem), sk=sk, tf=tf, h=h, **v))
        if k % 50 == 0:
            print(k, len(stems), stem, flush=True)
    df = pd.DataFrame(rows)
    ok = df.p.notna()
    df.loc[ok, "q"] = RB.bh(df.loc[ok, "p"].values)
    df.to_csv(HERE / "results" / "direction_cells.csv.gz", index=False)
    top = df[ok].sort_values(["q", "edge"], ascending=[True, False])
    best_edge = df[ok & (df.n >= 300)].sort_values("edge", ascending=False)
    best_hit = df[ok & (df.n >= 300)].sort_values("hit", ascending=False)
    keep = ["stem", "title", "sk", "tf", "h", "n", "hit", "expected", "edge", "long_n", "long_hit", "short_n", "short_hit",
            "days", "p", "q"]
    res = dict(cells=int(len(df)), tested=int(ok.sum()), q_lt_010=int((df.q < 0.10).sum()),
               base_rates={f"{u}:{h}": {str(y): v for y, v in r.items()} for (u, h), r in rates.items()},
               top_by_q=top[keep].head(25).to_dict("records"),
               top_by_edge_n300=best_edge[keep].head(25).to_dict("records"),
               top_by_raw_hit_n300=best_hit[keep].head(25).to_dict("records"))
    (HERE / "results" / "direction.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps({k: v for k, v in res.items() if not isinstance(v, (list, dict))}))


if __name__ == "__main__":
    main()
