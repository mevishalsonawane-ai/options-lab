"""Parity fixtures for the engine's R51V3Test ("R51 V3: step lock 45 + breadth gate", Boss's exception, 1 Dec 2026), from the research's
own code on branch research/r196-pr19-reproduce:

    python3 android/tools/r51_v3_fixture.py <checkout> exit    > android/engine/src/test/resources/r51v3/exit.json
    python3 android/tools/r51_v3_fixture.py <checkout> breadth > android/engine/src/test/resources/r51v3/breadth.json

exit: synthetic option minute paths priced by research/hunt/r207_r52_winrate65/r207sim.py `price` with R209 V3's exit
(geo(money=1, stop_f=0.30, rs_arm=1000, rs_step=500, tgt_rs=0, tmax=45); R209's E3 rows run r207sim.simulate with each trade's
own entry row), each case at its own entry row (R51 enters at any bar close, 09:20 - 15:10). Each case keeps only its rows from
5 before the entry row (the fill's half-spread reads the 5 minutes before it) to the time stop: [r0, r0 + len). Written: the
raw fill E, the real fill, the fill row, the exit row, the reason, the real exit and the net after the dated charges at 2x the
half-spread. Days from 1 Apr 2026 on (today's charges, the app's SandboxCosts), so the nets compare to the paisa.

breadth: five indices' synthetic 5-minute bars over four sessions (random walks with joint bursts, some bars missing, MIDCPNIFTY
without its first session), the research's per-index up / dn flags (research/hunt/r72/r72rules.py Panel, R44's Donchian 20) and,
for every flagged bar, R200's breadth15 - research/hunt/r199_ml_signals/data/features.py breadth_count(flags[side], panel.rs, r, 3),
as research/hunt/r200_overnight/r51/r51data.py `breaks` computes it (the row of the index's bar in the panel).

Plain-English notes, 1 Dec 2026.
"""
import json
import math
import sys
from datetime import date, timedelta

repo = sys.argv[1]
what = sys.argv[2] if len(sys.argv) > 2 else "exit"
for p in (repo, repo + "/research", repo + "/research/hunt/r206_r52_enhance", repo + "/research/hunt/r207_r52_winrate65",
          repo + "/research/hunt/r72", repo + "/research/hunt/r199_ml_signals/data"):
    sys.path.insert(0, p)

import numpy as np  # noqa: E402


def f(x):
    x = float(x)
    return None if not math.isfinite(x) else (int(x) if x == int(x) and abs(x) < 1e12 else round(x, 10))


def exit_fixture():
    import r206sim as S6
    import r207sim as S7

    N = 375
    TK = 2.0
    SQ = 360                                   # R51's square-off, 15:15 (no case reaches it: every entry row is at most 300)
    G = S7.geo(money=1, stop_f=0.30, rs_arm=1000.0, rs_step=500.0, tgt_rs=0.0, tmax=45)
    rng = np.random.default_rng(5109)

    def path(e, p0, drift, vol, miss=0.0, vol_lots=40.0, qty=75):
        """One option's minutes from row e: a log random walk from p0 (o = the previous close), wicks, volume, some minutes missing."""
        c = p0 * np.exp(np.cumsum(rng.normal(drift, vol, N)))
        o = np.r_[p0, c[:-1]]
        h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, vol / 2, N)))
        lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, vol / 2, N)))
        v = rng.poisson(vol_lots * qty / 5, N).astype(float)
        a = np.vstack([np.round(o, 2), np.round(h, 2), np.round(lo, 2), np.round(c, 2), v])
        a[:4, :e] = np.nan                                       # nothing before the entry row but the volume the fill reads
        if miss > 0:
            k = rng.random(N) < miss
            k[:e + 3] = False
            a[:4, k] = np.nan
        return a

    cases = []
    lots = [75, 30, 65, 20, 120]
    rows = [5, 40, 125, 200, 300, 75]
    start = date(2026, 4, 6)
    for i in range(42):
        qty = lots[i % len(lots)]
        e = rows[i % len(rows)]
        p0 = float(rng.uniform(40, 400))
        drift = float(rng.choice([-0.006, -0.002, 0.0, 0.002, 0.004, 0.008]))
        vol = float(rng.uniform(0.006, 0.03))
        a = path(e, p0, drift, vol, miss=0.04 if i % 4 == 0 else 0.0, vol_lots=float(rng.choice([0.0, 5.0, 40.0])), qty=qty)
        cases.append((a, qty, start + timedelta(days=i), e))

    qty = 75
    # (a) a gap through the lock: up to +Rs 1,600 a lot gross, then the next minute opens far below the lock (entry 11:20).
    e = 125
    a = path(e, 100.0, 0.0, 0.001, qty=qty)
    a[:4, e:] = 100.0
    a[1, e + 3] = 100.0 + 1600 / qty
    a[0, e + 4], a[1, e + 4], a[2, e + 4], a[3, e + 4] = 99.0, 99.5, 98.0, 98.5
    cases.append((a, qty, date(2026, 6, 10), e))
    # (b) the high that earns the lock is in the same minute as a low under the lock-to-be: the lock acts only from the next minute.
    a = path(e, 100.0, 0.0, 0.001, qty=qty)
    a[:4, e:] = 100.0
    a[0, e + 3], a[1, e + 3], a[2, e + 3], a[3, e + 3] = 100.0, 100.0 + 1100 / qty, 100.2, 101.0
    a[0, e + 4], a[1, e + 4], a[2, e + 4], a[3, e + 4] = 101.0, 101.5, 99.0, 100.5
    cases.append((a, qty, date(2026, 6, 11), e))
    # (c) the stop before any lock: straight down 35% (entry 09:20).
    a = path(5, 100.0, -0.02, 0.002, qty=qty)
    cases.append((a, qty, date(2026, 6, 12), 5))
    # (d) the time stop's minute missing: out at the last close before it (the research's "missing").
    a = path(e, 100.0, 0.0, 0.002, qty=qty)
    a[:4, e + 44] = np.nan
    cases.append((a, qty, date(2026, 6, 15), e))
    # (e) no fill: no open in the entry minute or the 2 after it.
    a = path(e, 100.0, 0.0, 0.002, qty=qty)
    a[:4, e:e + 3] = np.nan
    cases.append((a, qty, date(2026, 6, 16), e))
    # (f) the fill a minute late (its first minute missing), then a steady climb through several steps.
    a = path(e, 100.0, 0.003, 0.002, qty=qty)
    a[:4, e] = np.nan
    cases.append((a, qty, date(2026, 6, 17), e))
    # (g) a flat trade: out at the 45th minute's close.
    a = path(200, 100.0, 0.0, 0.0005, qty=qty)
    cases.append((a, qty, date(2026, 6, 18), 200))

    out_cases = []
    for (a, q, d, e) in cases:
        P = np.ascontiguousarray(a[None, :, :], dtype=np.float64)
        r = S7.price(P, np.array([q], float), [d], np.zeros(1, bool), G, TK, e=e, sq=SQ)
        E, re_, rx, ef, xr, why = S7.simulate(P[0], e, SQ, 0.30, -1.0, -1.0, -1.0, S6.NOSTEPS, 0.0, 1000.0, 500.0, -1.0, 0.0, 45, 0, 0.0,
                                              float(q), TK, 0.0, 1.0, 1.0)
        assert (math.isnan(re_) and math.isnan(r["real_e"][0])) or abs(re_ - r["real_e"][0]) < 1e-9
        assert (math.isnan(rx) and math.isnan(r["real_x"][0])) or abs(rx - r["real_x"][0]) < 1e-9
        assert int(why) == int(r["why"][0])
        r0 = e - 5
        n = 5 + 3 + 45 + 2
        assert int(xr) < r0 + n
        out_cases.append(dict(day=str(d), qty=int(q), e=int(e), r0=int(r0), o=[f(x) for x in a[0][r0:r0 + n]], h=[f(x) for x in a[1][r0:r0 + n]],
                              l=[f(x) for x in a[2][r0:r0 + n]], c=[f(x) for x in a[3][r0:r0 + n]], v=[f(x) for x in a[4][r0:r0 + n]],
                              E=f(E), real_e=f(re_), real_x=f(rx), ef=int(ef), xr=int(xr), why=S6.REASONS[int(why)], net=f(r["net"][0])))
    return dict(rule=dict(stop=0.30, rs_arm=1000.0, rs_step=500.0, tmax=45, tk=TK, sq=SQ), cases=out_cases)


def breadth_fixture():
    import features as F
    import r72rules as P72

    UNDS = ["NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"]
    base = dict(NIFTY=25_000.0, BANKNIFTY=56_000.0, FINNIFTY=26_500.0, MIDCPNIFTY=13_000.0, SENSEX=82_000.0)
    rng = np.random.default_rng(5151)
    days = [date(2026, 11, 23) + timedelta(days=k) for k in range(4)]
    B = 75
    common = rng.normal(0, 0.0012, (len(days), B))
    # joint bursts: a few slots where every index moves together (so 4 or 5 of them break at once)
    for (k, b, s) in ((1, 2, 1), (1, 30, -1), (2, 0, 1), (2, 44, 1), (3, 10, -1), (3, 60, 1)):
        common[k, b:b + 2] += s * 0.006
    data, out_bars = {}, {}
    for ui, u in enumerate(UNDS):
        D, Bb, O, H, L, C = [], [], [], [], [], []
        px = base[u]
        for k, d in enumerate(days):
            if u == "MIDCPNIFTY" and k == 0:
                continue                                         # its first session missing: a short history on day 2
            for b in range(B):
                ret = common[k, b] + rng.normal(0, 0.0012)
                if u == "SENSEX" and k == 3 and b in (11, 12):
                    ret -= 0.006                                 # SENSEX's own break, one bar after the joint one
                o = px
                c = px * math.exp(ret)
                h = max(o, c) * (1 + abs(rng.normal(0, 0.0004)))
                lo = min(o, c) * (1 - abs(rng.normal(0, 0.0004)))
                px = c
                if rng.random() < 0.03 and not (k == 3 and b in (10, 11, 12)):
                    continue                                     # a missing bar (never the hand-made ones)
                if u == "FINNIFTY" and k == 2 and 40 <= b <= 46:
                    continue                                     # FINNIFTY's feed down for half an hour
                D.append(d.toordinal()); Bb.append(b); O.append(round(o, 2)); H.append(round(h, 2)); L.append(round(lo, 2)); C.append(round(c, 2))
        data[u] = (np.array(D, np.int64), np.array(Bb, np.int64), np.array(O), np.array(H), np.array(L), np.array(C))
        out_bars[u] = dict(d=[str(date.fromordinal(int(x))) for x in D], b=[int(x) for x in Bb], o=O, h=H, l=L, c=C)
    panel = P72.Panel(data)
    U = panel.unds
    nr = len(panel.keys)
    flags = {1: np.zeros((nr, len(U)), bool), -1: np.zeros((nr, len(U)), bool)}
    row_of = {}
    for k, u in enumerate(U):
        jj = panel.j[u]
        ok = jj >= 0
        flags[1][ok, k] = panel.f[u]["up"][jj[ok]]
        flags[-1][ok, k] = panel.f[u]["dn"][jj[ok]]
        inv = np.full(len(data[u][0]), -1, np.int64)
        inv[jj[ok]] = np.flatnonzero(ok)
        row_of[u] = inv
    breaks = []
    for u in UNDS:
        D, Bb = data[u][0], data[u][1]
        fu = panel.f[u]
        for side, name in ((1, "up"), (-1, "dn")):
            for i in np.flatnonzero(fu[name]):
                r = int(row_of[u][int(i)])
                breaks.append(dict(und=u, day=str(date.fromordinal(int(D[i]))), b=int(Bb[i]), side=side,
                                   breadth15=int(F.breadth_count(flags[side], panel.rs, r, 3))))
    breaks.sort(key=lambda x: (x["day"], x["b"], x["und"], x["side"]))
    return dict(indices=UNDS, bars=out_bars, breaks=breaks)


class _Enc(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, np.ndarray):
            return [f(x) for x in o]
        return super().default(o)


json.dump(exit_fixture() if what == "exit" else breadth_fixture(), sys.stdout, separators=(",", ":"), cls=_Enc)
