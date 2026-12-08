"""R213 visual: the page visual/r213.html (Liquidity 15+5 today vs the study's rows), mirroring R211's page
(research/hunt/r211_r72_enhance/visual/r211html.py and its template): white background, each day's P&L written inside its
calendar box, switchable calendars, per-block tables, unseen 2021 - 24 yearly bars and an honest verdict box.

    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/visual/r213html.py build   # -> ~/.cache/iraalgo/r213/visual/daily.json
    python3 research/hunt/r213_liq_enhance/visual/r213html.py                            # -> visual/r213.html

`build` regenerates every version's per-trade nets with family C's own code (C/r213csearch.World.row and r213cfam.score:
nothing is typed in), sums them per day, checks every version's T1 - T3 totals (trades, win, net, max DD and each block's
trades and net) against C/registry.csv, C/results.json and E's registry within Rs 1, and stops on any mismatch. Only daily
sums go into the HTML; trade rows stay in the cache outside git.

Versions (primary 2x: R186's SLIP2 with the levels at that SLIP; whole lots; not summed):
- BASE   Liquidity 15+5 today (the app's exit, R202's trades, 1 lot), whole window;
- BASE2  the same at 2 whole lots on every trade, whole window;
- ORIG   the best original-goal row (C's top row by checks passed, then net per lot): C-TR-FK-noskip-ZNN-nr;
- G65    the best Goal-65 row (by its checks, then net per lot): C-K10L-FK-SLR-ZNN-nr;
- G65_1  the Goal-65 row at 1 lot with the highest net: C-K75-FK-SLR-1lot-rw;
- COMBO  the top combination by joint q (the third of the eight-test rows): C-TR-FK-SLR-Z200-nr.
The study's rows have trades from 1 Apr 2025 only (their gates and models are fixed on earlier rows).
Signal source: the index (Liquidity 15+5's sweep / reclaim on the index bars); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import html as H
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
CACHE = Path("~/.cache/iraalgo/r213/visual").expanduser()
DAILY = CACHE / "daily.json"
V = ("BASE", "BASE2", "ORIG", "G65", "G65_1", "COMBO")
ROWS = {"ORIG": "C-TR-FK-noskip-ZNN-nr", "G65": "C-K10L-FK-SLR-ZNN-nr", "G65_1": "C-K75-FK-SLR-1lot-rw",
        "COMBO": "C-TR-FK-SLR-Z200-nr"}
BLOCKS = ("pre", "T1", "T2", "T3")
NAMES = {"pre": "Pre-T1 (20 Nov 24 - Mar 25)", "T1": "T1 Apr - Dec 2025", "T2": "T2 Jan - Jun 2026",
         "T3": "T3 Jul - 13 Nov 2026"}


def parse(rid):
    parts = rid[2:].rsplit("-", 1)
    ek, gk, sk, zk = (None if x in ("app", "nogate", "noskip", "1lot") else x for x in parts[0].split("-"))
    return ek, gk, sk, zk, parts[1] == "rw"


# ================================================================================================ build (heavy)
def build():
    import numpy as np
    import pandas as pd
    sys.path.insert(0, str(STUDY / "C"))
    import r213cfam as C  # noqa: E402
    import r213csearch as CS  # noqa: E402
    from r213cfam import RB  # noqa: E402

    W = CS.World()
    u = W.u
    uday = np.asarray([str(d) for d in u.days])
    ublk = np.asarray([b or "pre" for b in u.blk])
    pre = (u.blk == "") & u.is_base
    trades, scored = {}, {}
    lots, nets, size, xr, ex = W.row(None, None, None, None, False)
    for k, lt in (("BASE", 1.0), ("BASE2", 2.0)):
        L = np.where(u.is_base, lt, 0.0)
        x = C.pick(nets[("s2", 1)], nets[("s2", 2)], L)
        t = L > 0
        trades[k] = (uday[t], x[t], ublk[t], L[t])
        scored[k] = C.score(u, np.where(u.sc, L, 0.0), nets, lt == 2.0)
    for k, rid in ROWS.items():
        ek, gk, sk, zk, rw = parse(rid)
        lots, nets, size, xr, ex = W.row(ek, gk, sk, zk, rw)
        x = C.pick(nets[("s2", 1)], nets[("s2", 2)], lots)
        t = (lots > 0) & np.isfinite(x)
        trades[k] = (uday[t], x[t], ublk[t], lots[t])
        scored[k] = C.score(u, lots, nets, size, xr1=xr)
    out = {"daily": defaultdict(dict), "stats": {}, "checks": {}}
    for k in V:
        d, val, blk, lt = trades[k]
        dfv = pd.DataFrame(dict(day=d, val=val, win=val > 0, blk=blk, lots=lt))
        for day, grp in dfv.groupby("day"):
            out["daily"][day][k] = [round(float(grp.val.sum())), int(len(grp)), int(grp.win.sum())]
        st = {}
        for b in BLOCKS:
            s = dfv[dfv.blk == b]
            st[b] = None if not len(s) else dict(trades=int(len(s)), win=round(float(s.win.mean()), 4),
                                                 net=round(float(s.val.sum())), two_lot=int((s.lots == 2).sum()))
        s = dfv[dfv.blk != "pre"]
        ds = s.groupby("day").val.sum().sort_index()
        mon = s.assign(m=s.day.str[:7]).groupby("m").val.sum()
        st["pooled"] = dict(trades=int(len(s)), win=round(float(s.win.mean()), 4), net=round(float(s.val.sum())),
                            max_dd=round(RB.max_drawdown(ds)), worst_month=[mon.idxmin(), round(float(mon.min()))],
                            two_lot=int((s.lots == 2).sum()), worst_day=[ds.idxmin(), round(float(ds.min()))])
        st["whole"] = dict(trades=int(len(dfv)), net=round(float(dfv.val.sum())))
        out["stats"][k] = st
    # ---- checks within Rs 1 against the registries / results (T1 - T3, primary 2x)
    reg = pd.read_csv(STUDY / "C" / "registry.csv", low_memory=False).set_index("id")
    res = json.loads((STUDY / "C" / "results.json").read_text())
    E = pd.read_csv(STUDY / "E" / "registry.csv", low_memory=False).set_index("vid")
    bad = []

    def cmp(k, chk):
        out["checks"][k] = chk
        for nm, (a, b2) in chk.items():
            tol = 1e-3 if nm == "win" else (0 if "trades" in nm else 1)
            if abs(float(a) - float(b2)) > tol:
                bad.append((k, nm, a, b2))

    for k in V:
        st = out["stats"][k]
        if k == "BASE":
            r = E.loc["BASE"]
            ref = dict(net=r.net, trades=r.trades, win=r.win, max_dd=r.max_dd,
                       **{f"{b}_net": r[f"{b}_net"] for b in C.BN}, **{f"{b}_trades": r[f"{b}_trades"] for b in C.BN})
        elif k == "BASE2":
            r = res["baseline_2lot"]
            ref = dict(net=r["net"], trades=r["trades"], win=r["win"], max_dd=r["max_dd"],
                       **{f"{b}_net": r["blocks"][b]["net"] for b in C.BN},
                       **{f"{b}_trades": r["blocks"][b]["trades"] for b in C.BN})
        else:
            r = reg.loc[ROWS[k]]
            ref = dict(net=r.net, trades=r.trades, win=r.win, max_dd=r.max_dd,
                       **{f"{b}_net": r[f"{b}_net"] for b in C.BN}, **{f"{b}_trades": r[f"{b}_trades"] for b in C.BN})
        mine = dict(net=st["pooled"]["net"], trades=st["pooled"]["trades"], win=st["pooled"]["win"],
                    max_dd=st["pooled"]["max_dd"], **{f"{b}_net": st[b]["net"] for b in C.BN},
                    **{f"{b}_trades": st[b]["trades"] for b in C.BN})
        if k not in ("BASE", "BASE2") and bool(scored[k]["two_lot_share"]):
            mine["win"] = scored[k]["win"]       # a sizing row's registry win is per lot (the same trades), checked here
        cmp(k, {nm: (mine[nm], ref[nm]) for nm in ref})
    out["rows"] = ROWS
    out["registry"] = {k: {c: (None if pd.isna(reg.loc[v, c]) else (reg.loc[v, c].item() if hasattr(reg.loc[v, c], "item")
                                                                    else reg.loc[v, c]))
                           for c in ("p", "q_joint", "goal", "g65", "neighbours_ok", "g65_neighbours_ok", "base_net",
                                     "net_per_lot", "lots", "payoff", "be_win", "base_max_dd", "random_pct", "p_vs_2lot",
                                     "base2_net", "recipe", "T1_win", "T2_win", "T3_win", "T1_base_net", "T2_base_net",
                                     "T3_base_net") if c in reg.columns}
                       for k, v in ROWS.items()}
    out["counts"] = res["counts"]
    out["daily"] = {d: {k: out["daily"][d].get(k, [0, 0, 0]) for k in V} for d in sorted(out["daily"])}
    out["mismatches"] = bad
    CACHE.mkdir(parents=True, exist_ok=True)
    DAILY.write_text(json.dumps(out, default=str))
    print(json.dumps({k: out["stats"][k]["pooled"] for k in V}, indent=0, default=str))
    print("mismatches", bad)
    if bad:
        sys.exit(1)


# ================================================================================================ render (light)
def inr(x: float) -> str:
    s = str(abs(round(x)))
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    s = (head + "," + tail) if head else tail
    return ("−" if x < 0 else "+") + "₹" + s


def blk_cell(x, why=""):
    if x is None:
        return f'<td style="color:var(--text-secondary)">{why or "–"}</td>'
    return (f'<td>{x["trades"]:,} · {100 * x["win"]:.1f}% · '
            f'<span class="{"pos" if x["net"] > 0 else "neg"}">{inr(x["net"])}</span></td>')


def table(D: dict, long: dict) -> str:
    rows = ""
    for k in V:
        st = D["stats"][k]
        p = st["pooled"]
        rg = D["registry"].get(k, {})
        q = rg.get("q_joint")
        flags = "–" if k in ("BASE", "BASE2") else (
            f'{"yes" if rg.get("goal") else "no"} / {"yes" if rg.get("g65") else "no"}')
        wm = p["worst_month"]
        rows += (f'<tr><td style="max-width:320px">{long[k]}</td><td>{p["trades"]:,}'
                 + (f' <span style="color:var(--text-secondary)">({p["two_lot"]:,} at 2 lots)</span>' if p["two_lot"] and k != "BASE2" else "")
                 + f'</td><td>{100 * p["win"]:.1f}%</td><td class="{"pos" if p["net"] > 0 else "neg"}"><b>{inr(p["net"])}</b></td>'
                 f'<td>{inr(-p["max_dd"])}</td><td>{inr(wm[1])} <span style="color:var(--text-secondary)">{wm[0]}</span></td>'
                 + "".join(blk_cell(st[b]) for b in ("T1", "T2", "T3"))
                 + blk_cell(st["pre"], "no trades (fixed on it)") + f"<td>{flags}</td>"
                 + f'<td>{"–" if q is None else f"{q:.3f}"}</td></tr>')
    c = D["counts"]
    return ('<h2>Every version (primary 2x; trades · win rate · net per block)</h2>'
            '<div class="card" style="overflow-x:auto"><table class="mt"><tr><th>Version</th><th>Trades T1-T3</th>'
            '<th>Win</th><th>Net T1-T3</th><th>Max DD</th><th>Worst month</th>'
            + "".join(f"<th>{NAMES[b]}</th>" for b in ("T1", "T2", "T3", "pre"))
            + "<th>Goal / Goal 65 in every block</th><th>Joint BH q</th></tr>" + rows
            + '</table><p class="note" style="margin-top:8px">Trades, win, net, max drawdown and worst month are over the three '
              'test blocks T1 - T3, as the registries score them; pre-T1 (20 Nov 2024 - 31 Mar 2025) is the first training span. '
              'Win rate is per trade (a 2-lot trade is one order, so it is each lot\'s too). Whole lots only. Goal (the plan): '
              'win rate at least Liquidity today\'s and 50% and net above Liquidity today at the same whole lots, in every block. '
              'Goal 65 (Boss, 1 Dec): win rate 65% or more and net above zero in every block. Joint BH q: Benjamini-Hochberg '
              f'across all {c["total_rows"]:,} versions tried in E, G, L and C, from a one-sided paired day test against '
              'Liquidity today at the same whole lots; the bar was 0.10. A sized row is compared with Liquidity today with '
              'the same number of 2-lot trades placed at random.</p></div>')


def sizing_box(D: dict) -> str:
    st = D["stats"]
    rows = ""
    for k in ("ORIG", "G65", "COMBO"):
        rg = D["registry"][k]
        if rg.get("random_pct") is None:
            continue
        rows += (f'<tr><td>{k}: {H.escape(D["rows"][k])}</td><td>{inr(st[k]["pooled"]["net"])}</td>'
                 f'<td>{inr(rg["base_net"])}</td><td>{inr(rg["base2_net"])}</td><td>{inr(st["BASE"]["pooled"]["net"])}</td>'
                 f'<td>{100 * rg["random_pct"]:.0f}%</td><td>{rg["p"]:.4f}</td><td>{rg["p_vs_2lot"]:.4f}</td></tr>')
    return ('<h2>Sized rows against whole-lot baselines (T1 - T3, primary 2x)</h2><div class="card" style="overflow-x:auto">'
            '<table class="mt"><tr><th>Row</th><th>Net</th><th>Liquidity today, same 2-lot count at random (expected)</th>'
            '<th>Liquidity today, 2 lots every trade</th><th>Liquidity today, 1 lot</th><th>Above this share of 1,000 random '
            'placements</th><th>p vs same lots</th><th>p vs 2 lots every trade</th></tr>' + rows + '</table>'
            '<p class="note" style="margin-top:8px">The sized rows buy 2 lots, 1 on the weakest third of a learned score. Their '
            'trades differ from Liquidity today\'s (another exit, a gate, a skip), so these comparisons mix the parts; the '
            'random placement uses Liquidity today\'s own trades.</p></div>')


def unseen_chart(U: dict) -> str:
    """Yearly bars on unseen 2021 (Aug - Dec) - 2024 at 2x: Liquidity today (U) and the three frozen C rules (read once)."""
    yrs = ("2021", "2022", "2023", "2024")
    series = [("Liquidity today", U["_baseline"]["2x"], "--s1")]
    cols = ("--s5", "--s2", "--s4")
    for (rid, v), c in zip([(k, v) for k, v in U.items() if not k.startswith("_")], cols):
        series.append((rid, v["report"]["2x"], c))
    vals = [s[1][y]["net"] for s in series for y in yrs]
    lo, hi = min(0, min(vals)), max(0, max(vals))
    Wd, Ht, L, T, B = 860, 270, 70, 16, 46
    span = (hi - lo) * 1.15 or 1
    y = lambda v: T + (Ht - T - B) * (hi + 0.05 * span - v) / span  # noqa: E731
    gw = (Wd - L - 20) / len(yrs)
    bw = gw * 0.8 / len(series)
    g = ""
    for v in range(int(lo // 20000) * 20000, int(hi) + 20001, 20000):
        if v < lo - 20000 or v > hi + 20000:
            continue
        g += (f'<line x1="{L}" x2="{Wd - 10}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--grid)"/>'
              f'<text x="{L - 8}" y="{y(v) + 4:.1f}" font-size="11" text-anchor="end" fill="var(--text-secondary)">'
              f'{"0" if v == 0 else f"{v / 1000:.0f}k"}</text>')
    for i, yr in enumerate(yrs):
        x0 = L + i * gw + gw * 0.1
        for j, (nm, s, c) in enumerate(series):
            v = s[yr]["net"]
            x = x0 + j * bw
            top, bot = (y(v), y(0)) if v >= 0 else (y(0), y(v))
            g += (f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw * 0.9:.1f}" height="{max(1, bot - top):.1f}" '
                  f'fill="var({c})" rx="2"><title>{H.escape(nm)} {yr}: {inr(v)} ({s[yr]["trades"]} trades, '
                  f'{100 * (s[yr]["win"] or 0):.1f}% won)</title></rect>'
                  f'<text x="{x + bw * 0.45:.1f}" y="{(top - 4) if v >= 0 else (bot + 12):.1f}" font-size="9.5" '
                  f'text-anchor="middle" fill="var(--text-primary)">{v / 1000:+.0f}k</text>')
        g += (f'<text x="{x0 + gw * 0.4:.1f}" y="{Ht - 24}" font-size="12" text-anchor="middle" fill="var(--text-primary)">'
              f'{yr}{" (Aug - Dec)" if yr == "2021" else " (to 19 Nov)" if yr == "2024" else ""}</text>')
    g += f'<line x1="{L}" x2="{Wd - 10}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="var(--text-secondary)"/>'
    leg = "".join(f'<span><i style="background:var({c})"></i>{H.escape(nm)}</span>' for nm, _, c in series)
    rows = ""
    for nm, s, _ in series:
        p = s["pooled"]
        rows += (f'<tr><td>{H.escape(nm)}</td><td>{p["trades"]:,}</td><td>{100 * p["win"]:.1f}%</td>'
                 f'<td class="{"pos" if p["net"] > 0 else "neg"}"><b>{inr(p["net"])}</b></td><td>{inr(-p["max_dd"])}</td></tr>')
    notes = "; ".join(f'{k}: {v["note"]}' for k, v in U.items() if not k.startswith("_"))
    return ('<h2>Unseen years 2021 - 2024 (2x, 1 lot; each frozen rule read once through family U)</h2><div class="card">'
            f'<div class="legend">{leg}</div><svg viewBox="0 0 {Wd} {Ht}" style="width:100%;max-width:{Wd}px;height:auto" '
            'role="img" aria-label="Net by unseen year">' + g + '</svg>'
            '<table class="mt" style="margin-top:8px"><tr><th>Rule (1 lot)</th><th>Trades</th><th>Win</th><th>Net 2021 - 24</th>'
            '<th>Max DD</th></tr>' + rows + '</table>'
            f'<p class="note" style="margin-top:6px">What could be frozen and priced there: {H.escape(notes)}. The top rows '
            'with a 2-ITM exit (the % trail, the 1000 / 250 lock held 90 minutes) cannot be priced by U (it holds the 1-ITM '
            'option only), so the next rows U can express were read instead.</p></div>')


def render():
    D = json.loads(DAILY.read_text())
    if D["mismatches"]:
        sys.exit(f"build reported mismatches: {D['mismatches']}")
    U = json.loads((STUDY / "C" / "unseen.json").read_text())
    res = json.loads((STUDY / "C" / "results.json").read_text())
    st = D["stats"]
    long = {"BASE": "<b>Liquidity 15+5 today</b> (the app's exit: -15% stop, 20 min unless +5%, index exits, breakeven at "
                    "+10% or +₹1,000 a lot; 1-ITM, 1 lot)",
            "BASE2": "<b>Liquidity today at 2 lots</b> on every trade (each priced at the 2-lot quantity)",
            "ORIG": "<b>Best original-goal row</b>: % trail 10 / 10 (2-ITM, 30 min, no stop, no index exits) + fk_semi30 at or "
                    "above its median + learned sizing (ResMLP, 2 lots, 1 on the weakest third)",
            "G65": "<b>Best Goal-65 row</b>: lock +₹1,000 keeps +₹750 (₹250 steps), 2-ITM, 90 min, no stop + fk_semi30 gate + "
                   "learned skip (lr r15) + learned sizing (ResMLP)",
            "G65_1": "<b>Goal-65 row at 1 lot, highest net</b>: lock +₹750 keeps +₹500 (₹250 steps), 1-ITM, 30 min, no stop + "
                     "fk_semi30 gate + learned skip, re-walked",
            "COMBO": "<b>Top combination by joint q</b>: % trail 10 / 10 + fk_semi30 gate + learned skip + R200's sizing"}
    short = {"BASE": "Liquidity today (1 lot)", "BASE2": "Liquidity today (2 lots)", "ORIG": "Best original-goal row",
             "G65": "Best Goal-65 row", "G65_1": "Goal 65, 1 lot", "COMBO": "Top combination"}
    tag = {"BASE": "Today 1L", "BASE2": "Today 2L", "ORIG": "Orig", "G65": "G65", "G65_1": "G65 1L", "COMBO": "Combo"}
    c = res["counts"]
    b = st["BASE"]["pooled"]
    o, g6, g1 = st["ORIG"]["pooled"], st["G65"], st["G65_1"]
    ub = U["_baseline"]["2x"]["pooled"]
    uread = [(k, v["report"]["2x"]["pooled"]) for k, v in U.items() if not k.startswith("_")]
    wf = {r["id"]: r for r in res["c_wf"]}
    cwf, cwf65 = wf["C-WF-nr"], wf["C-WF-65-nr"]
    verdict = (
        '<div class="verdict"><div class="vh">Verdict: no finalist, and the Goal-65 rows fail on unseen years. Nothing here '
        'is ready for the app.</div><ul>'
        f'<li><b>Goal 65 can be reached in-sample, not out of it.</b> {c["by_family"]["C"]["g65"]:,} combinations won 65% or '
        f'more in every block with net above zero (E alone: 18 rows, G and L: none). The 1-lot one with the highest net won '
        f'{100 * g1["pooled"]["win"]:.1f}% ({", ".join(f"{100 * g1[x]["win"]:.1f}%" for x in ("T1", "T2", "T3"))}) and made '
        f'{inr(g1["pooled"]["net"])} against Liquidity today\'s {inr(b["net"])}, but its paired p is '
        f'{D["registry"]["G65_1"]["p"]:.2f} and its neighbours fail. High win rate comes from small locks: average win about '
        'half the average loss.</li>'
        f'<li><b>No finalist for the original goal.</b> {c["by_family"]["C"]["goal"]:,} combinations met it and many have a '
        f'joint BH q under 0.10 (lowest {c["min_q_joint"]:.3f}), but the plan also asked the walk-forward version to pass: '
        f'C-WF (each block\'s recipe chosen on earlier data only) won {100 * cwf["blocks"]["T2"]["win"]:.1f}% in T2, under '
        f'the 50% bar, and C-WF-65 won {100 * cwf65["blocks"]["T2"]["win"]:.1f}% in T2. Every fixed row here was picked after '
        'reading this window, which R186 - R212 had already read.</li>'
        f'<li><b>The unseen years say no.</b> On 2021 - 2024 Liquidity today made {inr(ub["net"])} ({ub["trades"]:,} trades, '
        f'{100 * ub["win"]:.1f}% won). The three frozen C rules that could be priced there made '
        + ", ".join(f'{inr(p["net"])} ({100 * p["win"]:.1f}% won)' for _, p in uread)
        + ': all below Liquidity today and below zero. The best Goal-65 shape (1000 / 250 lock, 30 min, fk gate) won '
        'about half its trades there, not 65%.</li>'
        f'<li><b>The big in-sample rows lean on a 2-ITM % trail and 2-lot sizing.</b> The best original-goal row made '
        f'{inr(o["net"])} on {o["trades"]:,} trades in T1 - T3; the % trail could not be priced on the unseen years, and 2 '
        'lots double live risk.</li>'
        '<li>Honest next step, if Boss wants one: a logged-only shadow of one rule on new days. No live or paper change.</li>'
        '</ul></div>')
    sub = ("Liquidity 15+5 (each index's sweep and reclaim of a liquidity pool on its 15- / 30- and 5-minute bars; the option "
           "is bought), 20 Nov 2024 - 13 Nov 2026, real option prices, Zerodha charges, double slippage (R186's SLIP2 with the "
           "breakeven levels at that slippage). Whole lots only: every trade at 1 or 2 lots, priced at that quantity "
           "(brokerage per order). Six series, not summed. Research numbers on the window the versions were chosen on, not "
           "proven. Built 1 Dec 2026.")
    data = D["daily"]
    t = (HERE / "r213html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(data, separators=(",", ":")))
             .replace("__TITLE__", "Liquidity 15+5: today vs R213's versions, 20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", sub).replace("__VERDICT__", verdict)
             .replace("__TABLE__", table(D, long) + sizing_box(D)).replace("__UNSEEN__", unseen_chart(U))
             .replace("__ARMS__", json.dumps(list(V)))
             .replace("__NAMES__", json.dumps(short, ensure_ascii=False))
             .replace("__TAGS__", json.dumps(tag, ensure_ascii=False))
             .replace("__BUTTONS__", "\n".join(
                 f'  <button data-arm="{k}" aria-pressed="{"true" if k == "BASE" else "false"}">{H.escape(short[k])}</button>'
                 for k in V)))
    assert "__" not in html.replace("__proto__", ""), "a placeholder was left"
    (HERE / "r213.html").write_text(html)
    print("ok", len(html), {k: st[k]["pooled"]["net"] for k in V})


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        build()
    else:
        render()
