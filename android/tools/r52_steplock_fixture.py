"""Parity fixture for the engine's R52StepLockTest: synthetic option minute paths priced by the research's own code -
research/hunt/r207_r52_winrate65/r207sim.py `price` (R207's engine, Amendment C, on r206sim) with the 1-lot step-lock form
Boss chose on 1 Dec 2026 (research/hunt/r207_r52_winrate65/one_lot_50k.py: geo(money=1, stop_f=0.30, rs_arm=1000,
rs_step=500, tgt_rs=0, tmax=90)) - written as JSON. The research files are on branch research/r196-pr19-reproduce.

    python3 android/tools/r52_steplock_fixture.py <a checkout of research/r196-pr19-reproduce> \
        > android/engine/src/test/resources/r52steplock/parity.json

Each case: the option's minute rows (open, high, low, close, volume; null = no minute), its lot quantity, its day, and what the
research made of it at 2x the half-spread: the raw fill E (the fill minute's open), the real fill, the fill row, the exit row,
the reason, the real exit and the net after the dated charges. The days are from 1 Apr 2026 on, where the dated charges are
today's (the app's SandboxCosts), so the nets compare to the paisa. Plain-English notes, 1 Dec 2026.
"""
import json
import math
import sys
from datetime import date, timedelta

repo = sys.argv[1]
for p in (repo, repo + "/research", repo + "/research/hunt/r206_r52_enhance", repo + "/research/hunt/r207_r52_winrate65"):
    sys.path.insert(0, p)

import numpy as np  # noqa: E402

import r206sim as S6  # noqa: E402
import r207sim as S7  # noqa: E402

N = 375
TK = 2.0
G = S7.geo(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=90)
rng = np.random.default_rng(5207)


def path(p0, drift, vol, miss=0.0, vol_lots=40.0, qty=75):
    """One option's minutes: a log random walk from p0 (o = the previous close), wicks, volume, some minutes missing."""
    c = p0 * np.exp(np.cumsum(rng.normal(drift, vol, N)))
    o = np.r_[p0, c[:-1]]
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, vol / 2, N)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, vol / 2, N)))
    v = rng.poisson(vol_lots * qty / 5, N).astype(float)
    a = np.vstack([np.round(o, 2), np.round(h, 2), np.round(lo, 2), np.round(c, 2), v])
    a[:, :5] = np.nan                                           # nothing before 09:20 but the volume the fill reads
    a[4, :5] = rng.poisson(vol_lots * qty / 5, 5)
    if miss > 0:
        k = rng.random(N) < miss
        k[:8] = False
        a[:4, k] = np.nan
    return a


cases = []
lots = [75, 30, 65, 20, 120]
start = date(2026, 4, 6)
for i in range(40):
    qty = lots[i % len(lots)]
    p0 = float(rng.uniform(40, 400))
    drift = float(rng.choice([-0.004, -0.001, 0.0, 0.001, 0.003, 0.006]))
    vol = float(rng.uniform(0.006, 0.03))
    a = path(p0, drift, vol, miss=0.03 if i % 4 == 0 else 0.0, vol_lots=float(rng.choice([0.0, 5.0, 40.0])), qty=qty)
    cases.append((a, qty, start + timedelta(days=i)))

# Hand-made edges.
qty = 75
# (a) a gap through the lock: up to +Rs 1,600 a lot gross, then the next minute opens far below the lock.
a = path(100.0, 0.0, 0.001, qty=qty)
a[:4, 5:] = 100.0
a[1, 8] = 100.0 + 1600 / qty
a[0, 9], a[1, 9], a[2, 9], a[3, 9] = 99.0, 99.5, 98.0, 98.5
cases.append((a, qty, date(2026, 6, 10)))
# (b) the high that earns the lock is in the same minute as a low under the lock-to-be: the lock acts only from the next minute.
a = path(100.0, 0.0, 0.001, qty=qty)
a[:4, 5:] = 100.0
a[0, 8], a[1, 8], a[2, 8], a[3, 8] = 100.0, 100.0 + 1100 / qty, 100.2, 101.0
a[0, 9], a[1, 9], a[2, 9], a[3, 9] = 101.0, 101.5, 106.0 - 7.0, 100.5
cases.append((a, qty, date(2026, 6, 11)))
# (c) the stop before any lock: straight down 35%.
a = path(100.0, -0.01, 0.002, qty=qty)
cases.append((a, qty, date(2026, 6, 12)))
# (d) the time stop's minute missing: out at the last close before it (the research's "missing").
a = path(100.0, 0.0, 0.002, qty=qty)
a[:4, 5 + 89] = np.nan
cases.append((a, qty, date(2026, 6, 15)))
# (e) no fill: no open in 09:20 - 09:22.
a = path(100.0, 0.0, 0.002, qty=qty)
a[:4, 5:8] = np.nan
cases.append((a, qty, date(2026, 6, 16)))
# (f) the fill a minute late (09:20's minute missing), then a steady climb through several steps.
a = path(100.0, 0.002, 0.002, qty=qty)
a[:4, 5] = np.nan
cases.append((a, qty, date(2026, 6, 17)))

P = np.ascontiguousarray(np.stack([c[0] for c in cases]), dtype=np.float64)
Q = np.array([c[1] for c in cases], float)
D = [c[2] for c in cases]
B = np.zeros(len(cases), bool)
r = S7.price(P, Q, D, B, G, TK)

# The fill and exit rows from the same simulate call price makes (checked against price's own numbers).
rows = []
for i in range(len(cases)):
    ent = S6.entry_fill(P[i], 5, 355, Q[i], TK)
    out = S7.simulate(P[i], 5, 355, 0.30, -1.0, -1.0, -1.0, S6.NOSTEPS, 0.0, 1000.0, 500.0, -1.0, 0.0, 90, 0, 0.0, Q[i], TK, 0.0, 1.0, 1.0)
    E, re_, rx, ef, xr, why = out
    assert (math.isnan(re_) and math.isnan(r["real_e"][i])) or abs(re_ - r["real_e"][i]) < 1e-9, i
    assert (math.isnan(rx) and math.isnan(r["real_x"][i])) or abs(rx - r["real_x"][i]) < 1e-9, i
    assert int(why) == int(r["why"][i]), i
    rows.append((E, re_, rx, int(ef), int(xr), S6.REASONS[int(why)], ent))


def f(x):
    x = float(x)
    return None if not math.isfinite(x) else (int(x) if x == int(x) and abs(x) < 1e12 else round(x, 10))


# The research ends every trade by the time stop's minute (row <= 5 + 2 + 89 = 96), so only the first KEEP rows are written (the
# Kotlin test leaves the rest empty); checked here.
KEEP = 100
assert all(rw[4] < KEEP for rw in rows)


out = dict(
    rule=dict(stop=0.30, rs_arm=1000.0, rs_step=500.0, tmax=90, tk=TK, e=5, sq=355, rows=KEEP),
    cases=[dict(day=str(D[i]), qty=int(Q[i]), o=[f(x) for x in P[i][0][:KEEP]], h=[f(x) for x in P[i][1][:KEEP]],
                l=[f(x) for x in P[i][2][:KEEP]], c=[f(x) for x in P[i][3][:KEEP]], v=[f(x) for x in P[i][4][:KEEP]], E=f(rows[i][0]), real_e=f(rows[i][1]), real_x=f(rows[i][2]),
                ef=rows[i][3], xr=rows[i][4], why=rows[i][5], net=f(r["net"][i])) for i in range(len(cases))],
)
json.dump(out, sys.stdout, separators=(",", ":"))
