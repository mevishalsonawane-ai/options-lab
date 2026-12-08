"""R198 pure pieces (PREREG.md): statistics, the attribution split, the shadow pick and Benjamini-Hochberg.
numpy only (scipy for the t distribution, imported where used). Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import math
from datetime import date

import numpy as np

PERIODS = {
    "P1": (date(2024, 11, 20), date(2025, 12, 31)),
    "P2": (date(2026, 1, 1), date(2026, 10, 31)),
    "P3": (date(2026, 11, 1), date(2026, 11, 13)),
    "all": (date(2024, 11, 20), date(2026, 11, 13)),
}
LABEL = {"P1": "20 Nov 2024 - Dec 2025", "P2": "Jan - Oct 2026", "P3": "1 - 13 Nov 2026", "all": "20 Nov 2024 - 13 Nov 2026"}


def day_t(nets, days):
    """t of the daily totals (mean / standard error); None with fewer than 2 days or no spread."""
    by = {}
    for x, d in zip(nets, days):
        by[d] = by.get(d, 0.0) + float(x)
    v = np.array(list(by.values()), float)
    if len(v) < 2 or not v.std(ddof=1) > 0:
        return None
    return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))))


def stats(nets, days, nets2=None) -> dict:
    """trades, win, net, net_2x, pf, pf_2x, max_dd (daily equity), worst month / day, days, day_t, day_t_2x.
    days: date objects (or ISO strings); months from str(day)[:7]."""
    nets = np.asarray(nets, float)
    n = len(nets)
    if n == 0:
        return dict(trades=0, win=None, net=0, net_2x=0, pf=None, pf_2x=None, max_dd=0, worst_month=None,
                    worst_day=None, days=0, day_t=None, day_t_2x=None)
    days = [str(d) for d in days]
    by_day, by_mon = {}, {}
    for x, d in zip(nets, days):
        by_day[d] = by_day.get(d, 0.0) + x
        by_mon[d[:7]] = by_mon.get(d[:7], 0.0) + x
    dv = np.array([by_day[d] for d in sorted(by_day)])
    eq = np.r_[0.0, np.cumsum(dv)]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))

    def pf(x):
        gw, gl = x[x > 0].sum(), -x[x < 0].sum()
        return None if gl <= 0 else round(float(gw / gl), 3)

    wd = min(by_day.items(), key=lambda z: z[1])
    wm = min(by_mon.items(), key=lambda z: z[1])
    t1 = day_t(nets, days)
    out = dict(trades=n, win=round(float((nets > 0).mean()), 4), net=round(float(nets.sum())), pf=pf(nets),
               max_dd=round(dd), worst_month=[wm[0], round(wm[1])], worst_day=[wd[0], round(wd[1])], days=len(by_day),
               day_t=None if t1 is None else round(t1, 3))
    if nets2 is not None:
        n2 = np.asarray(nets2, float)
        t2 = day_t(n2, days)
        out.update(net_2x=round(float(n2.sum())), pf_2x=pf(n2), day_t_2x=None if t2 is None else round(t2, 3))
    else:
        out.update(net_2x=None, pf_2x=None, day_t_2x=None)
    return out


def by_period(trades: list, net2: list | None = None) -> dict:
    """{period: stats} for trade dicts with 'day' (date) and 'net' (and net2 aligned, or t['net2'])."""
    out = {}
    for p, (a, b) in PERIODS.items():
        idx = [i for i, t in enumerate(trades) if a <= t["day"] <= b]
        n1 = [trades[i]["net"] for i in idx]
        n2 = [(net2[i] if net2 is not None else trades[i].get("net2")) for i in idx]
        n2 = None if any(x is None for x in n2) else n2
        out[p] = stats(n1, [trades[i]["day"] for i in idx], n2)
    return out


def shapley2(f_aa: float, f_ab: float, f_ba: float, f_bb: float) -> dict:
    """Two-factor split of f(entry, exit) from (app entries, app exit) = f_aa to (FK entries, X1) = f_bb.
    f_ab = f(app entries, X1), f_ba = f(FK entries, APP exit). exit = mean of the two exit steps, entry = mean of the two
    entry steps; exit + entry = f_bb - f_aa. Pure."""
    ex = 0.5 * ((f_ab - f_aa) + (f_bb - f_ba))
    en = 0.5 * ((f_ba - f_aa) + (f_bb - f_ab))
    return dict(exit=ex, entry=en, total=f_bb - f_aa)


def driver(splits: dict) -> str:
    """splits: {(arm, period): shapley2 of the win rate} over both arms and P1 / P2. 'X1' if the exit effect is larger in
    every one, 'entries' if the entry effect is larger in every one, else 'mixed'. Pure."""
    if not splits:
        return "mixed"
    if all(s["exit"] > s["entry"] for s in splits.values()):
        return "X1"
    if all(s["entry"] > s["exit"] for s in splits.values()):
        return "entries"
    return "mixed"


def shadow_pick(cells: dict, entries: dict, exits=("X1", "X4", "HYB", "X1BE"), dd_mult: float = 1.25) -> dict:
    """PREREG "Which exit to put in shadow". cells[(entry_id, exit_id)][period] = stats; entries = {'app': [R72:APP,
    LIQ:APP], 'fk': [R72:PR19FK, LIQ:FK]}. Returns dict(pick, eligible, why). Pure."""
    why = {}
    elig = []
    for x in exits:
        fails = []
        for grp in ("app", "fk"):
            for e in entries[grp]:
                for p in ("P1", "P2"):
                    a, b = cells[(e, "APP")][p], cells[(e, x)][p]
                    if not (b["net_2x"] is not None and a["net_2x"] is not None and b["net_2x"] > a["net_2x"]):
                        fails.append(f"{e} {p}: 2x net {b['net_2x']} <= APP {a['net_2x']}")
                    if b["max_dd"] > dd_mult * max(a["max_dd"], 1.0):
                        fails.append(f"{e} {p}: max DD {b['max_dd']} > {dd_mult} x APP {a['max_dd']}")
        why[x] = fails
        if not fails:
            elig.append(x)
    if not elig:
        return dict(pick=None, eligible=[], why=why)
    tot = {x: sum(cells[(e, x)][p]["net_2x"] for e in entries["app"] for p in ("P1", "P2")) for x in elig}
    return dict(pick=max(tot, key=tot.get), eligible=elig, totals=tot, why=why)


def p_one_sided(t, n_days: int):
    if t is None or n_days < 2:
        return None
    from scipy.stats import t as T
    return float(1.0 - T.cdf(t, n_days - 1))


def bh(pvals: dict) -> dict:
    """Benjamini-Hochberg q-values for {name: p} (None kept as None). Pure."""
    items = [(k, p) for k, p in pvals.items() if p is not None]
    m = len(items)
    out = {k: None for k in pvals}
    if not m:
        return out
    items.sort(key=lambda z: z[1])
    q = [0.0] * m
    prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, items[i][1] * m / (i + 1))
        q[i] = prev
    for (k, _), v in zip(items, q):
        out[k] = round(v, 4)
    return out


def reason_mix(trades: list) -> dict:
    out = {}
    for t in trades:
        out[t["why"]] = out.get(t["why"], 0) + 1
    return dict(sorted(out.items(), key=lambda z: -z[1]))
