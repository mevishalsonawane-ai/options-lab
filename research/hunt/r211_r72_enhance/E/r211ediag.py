"""R211 family E diagnostic (PREREG_E.md, the addendum written after the first run): the goal rows, the named rows and the
highest-win rows that beat the baseline's net in every block, with every entry dropped that the variant would still be
holding (one R72 trade per index at a time, entries in order, kept only if filled at or after the last kept trade's exit
row; not a re-walk), and each goal row's failing neighbours. Reported beside the registry, never replacing it.

    python3 research/hunt/r211_r72_enhance/E/r211ediag.py     # -> E/diag.json

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import r211edata as D  # noqa: E402
import r211esearch as R  # noqa: E402
from research.validation import robust as RB  # noqa: E402

OUT = HERE / "diag.json"


def one_at_a_time(und, dn, er, xr, filled) -> np.ndarray:
    """Keep mask: per (index, day) in entry order, a filled trade is kept only if its fill row is at or after the last
    kept trade's exit row (reads only the trades before it that day)."""
    keep = np.zeros(len(und), bool)
    last: dict = {}
    for i in np.lexsort((er, dn, und)):
        if not filled[i]:
            continue
        k = (und[i], dn[i])
        if k in last and er[i] < last[k]:
            continue
        keep[i] = True
        last[k] = xr[i]
    return keep


def run():
    df, _ = D.load()
    days = np.array(list(df.day))
    blk = df.block.values
    scored = blk != ""
    base2 = df.net2.values.astype(float)
    z = np.load(D.CACHE / "enets_slip2.npz")
    vids = list(z["vids"])
    ix = {v: i for i, v in enumerate(vids)}
    reg = pd.read_csv(R.REGISTRY)
    var = reg[~reg.vid.isin(["BASE", "E-WF"])]
    rows = list(var[var.goal].vid) + [v for v in var[var.named.fillna("") != ""].vid] + \
        list(var[var.beats_net_all].sort_values(["min_win", "net"], ascending=False).head(15).vid)
    rows = list(dict.fromkeys(rows))
    signs = R.flip_signs(len(RB.day_pnl(np.zeros(int(scored.sum())), days[scored])))
    und, dn, er = df.und.values, df.dn.values, df.er.values
    out = {}
    grid = {}
    for _, r in var.iterrows():
        grid.setdefault((r.fam, r.money), {})[tuple(json.loads(r.cell))] = (r.vid, bool(r.goal))
    for v in rows:
        n2 = z["ns2"][ix[v]].copy()
        f = np.isfinite(n2)
        k = one_at_a_time(und, dn, er, z["xr_ns2"][ix[v]], f)
        n2k = np.where(k, n2, np.nan)
        s = R.block_stats(n2k, None, blk, base2)
        p = R.pooled(n2k, days, scored)
        t, pt, pf, _ = R.paired(n2k, base2, days, scored, signs)
        rr = var[var.vid == v].iloc[0]
        cell = tuple(json.loads(rr.cell))
        fails = []
        for i in range(len(cell)):
            for st in (-1, 1):
                nb = cell[:i] + (cell[i] + st,) + cell[i + 1:]
                g = grid[(rr.fam, rr.money)].get(nb)
                if g is not None and not g[1]:
                    x = var[var.vid == g[0]].iloc[0]
                    why = [f"{b} win {x[f'{b}_win']} net {int(x[f'{b}_net'])}" for b in D.BLOCK_NAMES if not x[f"{b}_goal"]]
                    fails.append(dict(vid=g[0], fails=why))
        out[v] = dict(named=rr.named if isinstance(rr.named, str) else "", goal_as_registered=bool(rr.goal),
                      overlaps=int(rr.overlaps), dropped=int((f & ~k).sum()),
                      one_at_a_time=dict(goal=s["goal"], net=p["net"], trades=p["trades"], win=p["win"], max_dd=p["max_dd"],
                                         p=pf, blocks={b: dict(trades=s[f"{b}_trades"], win=s[f"{b}_win"],
                                                               net=s[f"{b}_net"], goal=s[f"{b}_goal"])
                                                       for b in D.BLOCK_NAMES}),
                      failing_neighbours=fails)
    res = dict(note="diagnostic written after the first run (PREREG_E addendum); not a registry row", rows=out,
               goal_rows=int(var.goal.sum()),
               goal_one_at_a_time=sum(o["one_at_a_time"]["goal"] for v, o in out.items() if o["goal_as_registered"]))
    OUT.write_text(json.dumps(res, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print(res["goal_rows"], res["goal_one_at_a_time"])


if __name__ == "__main__":
    run()
