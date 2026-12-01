"""R211 visual: the page visual/r211.html (R72 Breadth Donchian, today vs the study's versions), mirroring R209's page.

    OMP_NUM_THREADS=1 python3 research/hunt/r211_r72_enhance/visual/r211html.py build   # -> ~/.cache/iraalgo/r211/visual/daily.json
    python3 research/hunt/r211_r72_enhance/visual/r211html.py                            # -> visual/r211.html

`build` regenerates every version's per-trade nets from the family code and caches (nothing is typed in): C's World
(C/r211csearch.py, the universe, G's trades and C's SLIP2 exit nets) and E's nets on the app's 2,315 trades (C/r211cfam.ENets,
E's enets_slip2.npz). It sums them per day, checks each version's T1 - T3 totals against the registries (C/registry.csv,
E/registry.csv, G/registry.csv and C's joint.csv) within Rs 1, and stops on any mismatch. Only daily sums go into the HTML;
the trade rows stay in the cache folder outside git.

Versions (each at the primary 2x: R186's SLIP2, levels at that SLIP; not summed):
- BASE   R72 today (the app's exit: -15% stop, R72 ladder, breakeven at +10%, Rs 500 step lock, 30 min, 1-ITM, 1 lot);
- HIWIN  E's highest win rate beating the baseline's net in every block: lock 1000 / 500, no target, no stop, 90 min;
- V3     R209-V3's exit on R72: lock 1000 / 500, -30% stop, 45 min;
- GATE   G's one goal row: skip the bottom 20% of the 5-minute index return in the trade's direction (thresholds per block from
         earlier trades only, so T1 - T3 only);
- COMBO  C's top row C-L1590-R33-SLR-nr: lock 1500 / 1000, no stop, 90 min + f_ret5 >= q33 + L's lr r15 sizing (2 lots, 1 on
         the weakest third), about 1.84 lots a trade (T1 - T3 only: the gate and the model were trained before T1);
- CBASE  R72 today at the combination's average lots per block (its paired comparison).
The fixed exits and the baseline are shown over the whole window (pre-T1 = 20 Nov 2024 - 31 Mar 2025 included).
Signal source: the index (R72's breadth Donchian break on the index's 5-minute bars); only the option is bought.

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
CACHE = Path("~/.cache/iraalgo/r211/visual").expanduser()
DAILY = CACHE / "daily.json"
CCACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
V = ("BASE", "HIWIN", "V3", "GATE", "COMBO", "CBASE")
BLOCKS = ("pre", "T1", "T2", "T3")
EXITS = {"HIWIN": "E3|lock 1000/500 tgt none stop none time 90|1ITM",
         "V3": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"}
GATE = "Q:f_ret5:ge:q20"
COMBO = "C-L1590-R33-SLR-nr"
NAMES = {"pre": "Pre-T1 (20 Nov 24 - Mar 25)", "T1": "T1 Apr - Dec 2025", "T2": "T2 Jan - Jun 2026",
         "T3": "T3 Jul - 13 Nov 2026"}


# ================================================================================================ build (heavy)
def build():
    import numpy as np
    import pandas as pd
    sys.path.insert(0, str(STUDY / "C"))
    import r211cfam as C  # noqa: E402
    import r211csearch as CS  # noqa: E402
    from r211cfam import RB  # noqa: E402

    W = CS.World()
    u = W.u
    g = u.g                                                     # the app's 2,315 trades (R202's order)
    gday = np.asarray([str(d) for d in g.day])
    gblk = np.asarray([C.block_of(d) or "pre" for d in g.day])
    uday = np.asarray([str(d) for d in u.days])
    ublk = np.asarray([b or "pre" for b in u.blk])
    trades = {}

    # BASE: the app's trades at SLIP2 (G's net2), the whole window
    n = g.net2.to_numpy(float)
    trades["BASE"] = (gday, n, gblk, np.ones(len(n)))
    # HIWIN / V3: E's nets on the same 2,315 (no fill = NaN = no trade)
    for k, vid in EXITS.items():
        x = np.asarray(W.E.ns2[W.E.ix[vid]], float)
        f = np.isfinite(x)
        trades[k] = (gday[f], x[f], gblk[f], np.ones(int(f.sum())))
    # GATE: G's gate on the universe (thresholds from each block's training trades), the app's nets
    lots = W.take(W.exit_per_block(None), False) * C.gate_lots(u, C.GATES["R20"])
    x = u.base["s2"]
    t = (lots > 0) & np.isfinite(x)
    trades["GATE"] = (uday[t], x[t], ublk[t], lots[t])
    # COMBO: C's own row (C.score reads the same lots and nets)
    lots, nets, size, xr, ex = W.row("L1590", "R33", "SLR", False)
    x = np.asarray(nets["s2"], float)
    t = (lots > 0) & np.isfinite(x)
    trades["COMBO"] = (uday[t], x[t], ublk[t], lots[t])
    sc = C.score(u, lots, nets, size, xr=xr)
    # CBASE: the app's trades in T1 - T3 times the combination's average lots in each block (C.score's same-lots baseline)
    x2 = np.asarray(nets["s2"], float)                       # C.score's per-block average lots, unrounded
    bl = {}
    for b in C.BN:
        tk_ = (u.blk == b) & (lots > 0) & np.isfinite(x2)
        bl[b] = float(lots[tk_].sum() / max(tk_.sum(), 1))
        assert abs(bl[b] - sc[f"{b}_avg_lots"]) < 1e-4
    m = gblk != "pre"
    trades["CBASE"] = (gday[m], n[m], gblk[m], np.asarray([bl[b] for b in gblk[m]]))

    out = {"daily": defaultdict(dict), "stats": {}, "checks": {}}
    for k in V:
        d, net, blk, lt = trades[k]
        val = net * lt                                          # rupees at the version's lots
        dfv = pd.DataFrame(dict(day=d, val=val, win=net > 0, blk=blk, lots=lt))
        for day, grp in dfv.groupby("day"):
            out["daily"][day][k] = [round(float(grp.val.sum())), int(len(grp)), int(grp.win.sum())]
        st = {}
        for b in BLOCKS:
            s = dfv[dfv.blk == b]
            st[b] = None if not len(s) else dict(trades=int(len(s)), win=round(float(s.win.mean()), 4),
                                                 net=round(float(s.val.sum())))
        s = dfv[dfv.blk != "pre"]
        ds = s.groupby("day").val.sum().sort_index()
        # max DD on the union of T1 - T3 days with a baseline or a row trade (C.score's series; zero days do not move it)
        mon = s.assign(m=s.day.str[:7]).groupby("m").val.sum()
        st["pooled"] = dict(trades=int(len(s)), win=round(float(s.win.mean()), 4), net=round(float(s.val.sum())),
                            max_dd=round(RB.max_drawdown(ds)), worst_month=[mon.idxmin(), round(float(mon.min()))],
                            avg_lots=round(float(s.lots.mean()), 4))
        w = dfv
        st["whole"] = dict(trades=int(len(w)), net=round(float(w.val.sum())))
        out["stats"][k] = st

    # ---- checks against the registries (T1 - T3 at the primary 2x), within Rs 1
    J = pd.read_csv(CCACHE / "joint.csv").set_index("id")
    E = pd.read_csv(STUDY / "E" / "registry.csv").set_index("vid")
    G = pd.read_csv(STUDY / "G" / "registry.csv").set_index("id")
    Cr = pd.read_csv(STUDY / "C" / "registry.csv").set_index("id")
    ref = {"BASE": (E.loc["BASE"], "net", "trades", "win", "max_dd", {b: (f"{b}_net", f"{b}_trades") for b in C.BN}),
           "HIWIN": (E.loc[EXITS["HIWIN"]], "net", "trades", "win", "max_dd", {b: (f"{b}_net", f"{b}_trades") for b in C.BN}),
           "V3": (E.loc[EXITS["V3"]], "net", "trades", "win", "max_dd", {b: (f"{b}_net", f"{b}_trades") for b in C.BN}),
           "GATE": (G.loc[GATE], "net2", "n", "win", "max_dd", {b: (f"{b}_net", f"{b}_n") for b in C.BN}),
           "COMBO": (Cr.loc[COMBO], "net_s2", "trades", "win", "max_dd",
                     {b: (f"{b}_net_s2", f"{b}_trades_s2") for b in C.BN})}
    bad = []
    for k, (r, cn, ct, cw, cd, cb) in ref.items():
        st = out["stats"][k]
        chk = dict(net=(st["pooled"]["net"], int(r[cn])), trades=(st["pooled"]["trades"], int(r[ct])),
                   win=(st["pooled"]["win"], float(r[cw])), max_dd=(st["pooled"]["max_dd"], int(r[cd])))
        for b, (bn, bt) in cb.items():
            chk[f"{b}_net"] = (st[b]["net"], int(r[bn]))
            chk[f"{b}_trades"] = (st[b]["trades"], int(r[bt]))
        out["checks"][k] = chk
        for nm, (a, b2) in chk.items():
            tol = 1e-3 if nm == "win" else (0 if "trades" in nm else 1)
            if abs(a - b2) > tol:
                bad.append((k, nm, a, b2))
    # CBASE: C.score's same-lots baseline per block and its drawdown
    cr = Cr.loc[COMBO]
    chk = {f"{b}_net": (out["stats"]["CBASE"][b]["net"], int(cr[f"{b}_base_net_s2"])) for b in C.BN}
    chk["max_dd"] = (out["stats"]["CBASE"]["pooled"]["max_dd"], int(cr["base_max_dd"]))
    out["checks"]["CBASE"] = chk
    bad += [("CBASE", nm, a, b2) for nm, (a, b2) in chk.items() if abs(a - b2) > 1]
    # worst month cross-check where G records one
    for k, gid in (("BASE", "BASE"), ("GATE", GATE)):
        a, b2 = out["stats"][k]["pooled"]["worst_month"][1], int(G.loc[gid, "worst_month"])
        out["checks"][k]["worst_month"] = (a, b2)
        if abs(a - b2) > 1:
            bad.append((k, "worst_month", a, b2))
    q = {"HIWIN": EXITS["HIWIN"], "V3": EXITS["V3"], "GATE": GATE, "COMBO": COMBO}
    out["q_joint"] = {k: float(J.loc[v, "q_joint"]) for k, v in q.items()}
    out["p"] = {k: float(J.loc[v, "p"]) for k, v in q.items()}
    out["joint"] = dict(rows=int(len(J)), goal=int(J.goal.sum()), min_q=float(J.q_joint.min()))
    out["daily"] = {d: out["daily"][d] for d in sorted(out["daily"])}
    out["mismatches"] = bad
    CACHE.mkdir(parents=True, exist_ok=True)
    DAILY.write_text(json.dumps(out, default=str))
    print(json.dumps({k: out["stats"][k]["pooled"] for k in V}, indent=0, default=str))
    print("whole", {k: out["stats"][k]["whole"] for k in V})
    print("pre", {k: out["stats"][k]["pre"] for k in V})
    print("mismatches", bad)
    if bad:
        sys.exit(1)


# ================================================================================================ render (light)
def inr(x: float) -> str:
    """Indian grouping, sign first (−₹3,24,147)."""
    s = str(abs(round(x)))
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail
        head = head[:-2]
    s = (head + "," + tail) if head else tail
    return ("−" if x < 0 else "+") + "₹" + s


def blk_cell(x: dict | None, why: str = "") -> str:
    if x is None:
        return f'<td style="color:var(--text-secondary)">{why or "–"}</td>'
    return (f'<td>{x["trades"]:,} · {100 * x["win"]:.1f}% · '
            f'<span class="{"pos" if x["net"] > 0 else "neg"}">{inr(x["net"])}</span></td>')


def table(D: dict, long: dict) -> str:
    rows = ""
    for k in V:
        st = D["stats"][k]
        p = st["pooled"]
        q = D["q_joint"].get(k)
        qs = "–" if q is None else f"{q:.3f}"
        why = "not scored (gate / model trained here)" if k in ("GATE", "COMBO") else \
            ("not compared (T1 - T3 only)" if k == "CBASE" else "")
        wm = p["worst_month"]
        rows += (f'<tr><td style="max-width:300px">{long[k]}</td><td>{p["trades"]:,}</td>'
                 f'<td>{100 * p["win"]:.1f}%</td><td class="{"pos" if p["net"] > 0 else "neg"}"><b>{inr(p["net"])}</b></td>'
                 f'<td>{inr(-p["max_dd"])}</td><td>{inr(wm[1])} <span style="color:var(--text-secondary)">{wm[0]}</span></td>'
                 + "".join(blk_cell(st[b]) for b in ("T1", "T2", "T3")) + blk_cell(st["pre"], why)
                 + f"<td>{qs}</td></tr>")
    return ('<h2>Every version (primary 2x; trades · win rate · net per block)</h2>'
            '<div class="card" style="overflow-x:auto"><table class="mt"><tr><th>Version</th><th>Trades T1-T3</th>'
            '<th>Win</th><th>Net T1-T3</th><th>Max DD</th><th>Worst month</th>'
            + "".join(f"<th>{NAMES[b]}</th>" for b in ("T1", "T2", "T3", "pre")) + "<th>Joint BH q</th></tr>" + rows
            + '</table><p class="note" style="margin-top:8px">Trades, win, net, max drawdown and worst month are over the '
              'three test blocks T1 - T3 (20 Nov 2024 - 31 Mar 2025 is the training span), as the registries score them; '
              'pre-T1 is shown alone and is not in those totals. Win rate is per trade (the combination\'s is per lot-'
              'weighted trade, as C scores it). Joint BH q: Benjamini-Hochberg across all '
              f'{D["joint"]["rows"]:,} versions tried in E, G, L and C, from a one-sided paired day test against R72 today at the '
              'same lots; the bar was 0.10. R72 today has no q (it is the comparison).</p></div>')


def unseen_chart(U: dict) -> str:
    """Yearly bars, unseen 2021 (Sep - Dec) - 2024 at 2x, R72 as the app runs it (U/results/results.json)."""
    yrs = ("2021", "2022", "2023", "2024")
    b = U["baseline"]["2x"]
    lo = min(b[y]["net"] for y in yrs)
    Wd, Ht, L, T, B = 760, 230, 70, 16, 40
    bw = (Wd - L - 20) / len(yrs)
    y0 = T
    sc = lambda v: (Ht - T - B) * (-v) / (-lo * 1.08)  # noqa: E731
    g = ""
    for v in range(0, int(lo * 1.08) - 1, -50000):
        yy = y0 + sc(v)
        g += (f'<line x1="{L}" x2="{Wd - 10}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="var(--grid)"/>'
              f'<text x="{L - 8}" y="{yy + 4:.1f}" font-size="11" text-anchor="end" fill="var(--text-secondary)">'
              f'{"0" if v == 0 else f"{v / 1e5:.1f}L"}</text>')
    for i, y in enumerate(yrs):
        r = b[y]
        x = L + i * bw + bw * 0.2
        h = sc(r["net"])
        g += (f'<rect x="{x:.1f}" y="{y0}" width="{bw * 0.6:.1f}" height="{h:.1f}" fill="var(--neg-3)" rx="2"/>'
              f'<text x="{x + bw * 0.3:.1f}" y="{y0 + h + 14:.1f}" font-size="12" font-weight="650" text-anchor="middle" '
              f'fill="var(--neg-5)">{inr(r["net"])}</text>'
              f'<text x="{x + bw * 0.3:.1f}" y="{Ht - 20}" font-size="12" text-anchor="middle" fill="var(--text-primary)">'
              f'{y}{" (Sep - Dec)" if y == "2021" else ""}</text>'
              f'<text x="{x + bw * 0.3:.1f}" y="{Ht - 5}" font-size="11" text-anchor="middle" fill="var(--text-secondary)">'
              f'{r["trades"]:,} trades · {100 * r["win"]:.1f}% won</text>')
    g += f'<line x1="{L}" x2="{Wd - 10}" y1="{y0}" y2="{y0}" stroke="var(--text-secondary)"/>'
    p = b["pooled"]
    return ('<h2>R72 today on unseen years, 2021 - 2024 (2x, read once by family U)</h2><div class="card">'
            f'<svg viewBox="0 0 {Wd} {Ht}" style="width:100%;max-width:{Wd}px;height:auto" role="img" '
            'aria-label="R72 net by unseen year, all negative">' + g + '</svg>'
            f'<p class="note" style="margin-top:6px">Pooled 1 Sep 2021 - 19 Nov 2024: {p["trades"]:,} trades, '
            f'{100 * p["win"]:.1f}% won, <b class="neg">{inr(p["net"])}</b> at 2x (1x: '
            f'{inr(U["baseline"]["1x"]["pooled"]["net"])}), max drawdown {inr(-p["max_dd"])}, profit factor {p["pf"]}. '
            'Every index lost. The same code reproduces R202\'s 496 trades of 20 Nov 2024 - 31 Mar 2025 exactly. Limits: no '
            'SENSEX options before 15 May 2023, no MIDCPNIFTY before 31 Jan 2022, thin FINNIFTY 2021-22, a listed-strike '
            'fallback on 273 trades. The combination was not priced there (no gate features for BANKNIFTY; the sizing '
            'model trained on those years).</p></div>')


def render():
    D = json.loads(DAILY.read_text())
    if D["mismatches"]:
        sys.exit(f"build reported mismatches: {D['mismatches']}")
    U = json.loads((STUDY / "U" / "results" / "results.json").read_text())
    st = D["stats"]
    lots = st["COMBO"]["pooled"]["avg_lots"]
    long = {"BASE": "<b>R72 today</b> (the app's exit: -15% stop, ladder, breakeven at +10%, Rs 500 step lock, 30 min, "
                    "1-ITM, 1 lot)",
            "HIWIN": "<b>Highest win rate</b>: lock +Rs 1,000 locks +Rs 500 (steps Rs 500), no target, no stop, 90 min, 1-ITM",
            "V3": "<b>R209-V3 exit on R72</b>: lock 1,000 / 500, -30% stop, 45 min, 1-ITM",
            "GATE": "<b>Gate f_ret5 >= q20</b>: skip the bottom 20% of the 5-minute index return in the trade's direction; "
                    "the app's exit",
            "COMBO": f"<b>Top combination {COMBO}</b>: lock 1,500 / 1,000, no stop, 90 min + f_ret5 >= q33 + learned sizing "
                     f"(2 lots, 1 on the weakest third); about {lots:.2f} lots a trade",
            "CBASE": f"<b>R72 today at the same lots</b> as the combination (x{lots:.2f} on average; "
                     "each block at the combination's own average lots there, as C scores it)"}
    short = {"BASE": "R72 today", "HIWIN": "Highest win (lock 1000/500, 90 min)", "V3": "R209-V3 exit",
             "GATE": "Gate f_ret5 ≥ q20", "COMBO": f"Combination (~{lots:.2f} lots)",
             "CBASE": f"R72 today × {lots:.2f} lots"}
    tag = {"BASE": "Today", "HIWIN": "Hi-win", "V3": "V3", "GATE": "Gate", "COMBO": "Combo", "CBASE": "Today×lots"}
    J = D["joint"]
    b2 = U["baseline"]["2x"]
    per_year = "; ".join(f'{y}{" (Sep-Dec)" if y == "2021" else ""} {b2[y]["trades"]:,} trades, {100 * b2[y]["win"]:.1f}%, '
                         f'{inr(b2[y]["net"])}' for y in ("2021", "2022", "2023", "2024"))
    cr = st["COMBO"]["pooled"]
    cb = st["CBASE"]["pooled"]
    verdict = (
        '<div class="verdict"><div class="vh">Verdict: no finalist. Nothing here is ready for the app.</div><ul>'
        f'<li><b>No version passed the joint test.</b> {J["rows"]:,} versions were tried (exits, gates, learned scores '
        f'including R197\'s neural network, combinations); {J["goal"]} reached the goal in every block at 2x, but the lowest '
        f'joint Benjamini-Hochberg q is <b>{J["min_q"]:.3f}</b> (the bar is 0.10). Every number on this page is in-sample: '
        'the versions were chosen on this same window, which R186 - R202 had already read.</li>'
        '<li><b>The walk-forward versions fail T1.</b> When the choices are made only on earlier data, E-WF (exits) made '
        '₹27,099 in T1 against R72 today\'s ₹1,61,377, and C-WF (combinations) ₹2,74,715 against ₹2,92,870 at the same lots.</li>'
        f'<li><b>R72 itself lost every unseen year.</b> On 2021 - 2024 (never used to build it): {b2["pooled"]["trades"]:,} '
        f'trades, {100 * b2["pooled"]["win"]:.1f}% won, <b>{inr(b2["pooled"]["net"])}</b> at 2x ({per_year}). '
        'R209-V3\'s exit lost more there (−₹3,65,601 on the same 2,934 trades), and so did R52\'s (lock 1,000 / 500, -30% '
        'stop, 90 min: −₹4,40,753); the no-stop 90-minute lock shown here was not priced on those years.</li>'
        f'<li><b>The combination doubles the size.</b> It trades about {lots:.2f} lots: {inr(cr["net"])} against '
        f'{inr(cb["net"])} for R72 today at the same lots (T1 - T3, {cr["trades"]:,} vs {cb["trades"]:,} trades), but its 1-lot '
        'core fails its neighbours, and more lots raise live risk. It was not priced on the unseen years.</li>'
        '<li>Honest next step, if Boss wants one: a logged-only shadow on new days. No live or paper change.</li></ul></div>')
    sub = ("R72 Breadth Donchian (each index's breadth Donchian break on its 5-minute bars; the option is bought), 20 Nov 2024 "
           "- 13 Nov 2026, real option prices, Zerodha charges, double slippage (R186's SLIP2: twice the bps and twice the "
           "half-spread ticks, lock levels at that slippage). Six series, not summed: R72 today, four versions from R211, and "
           "R72 today at the combination's lots. Research numbers on the window the versions were chosen on, not proven. "
           "Built 1 Dec 2026.")
    data = {d: {k: r.get(k, [0, 0, 0]) for k in V} for d, r in D["daily"].items()}
    t = (HERE / "r211html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(data, separators=(",", ":")))
             .replace("__TITLE__", "R72 Breadth Donchian: today vs R211's versions, 20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", sub).replace("__VERDICT__", verdict)
             .replace("__TABLE__", table(D, long)).replace("__UNSEEN__", unseen_chart(U))
             .replace("__ARMS__", json.dumps(list(V)))
             .replace("__NAMES__", json.dumps(short, ensure_ascii=False))
             .replace("__TAGS__", json.dumps(tag, ensure_ascii=False))
             .replace("__BUTTONS__", "\n".join(
                 f'  <button data-arm="{k}" aria-pressed="{"true" if k == "BASE" else "false"}">{H.escape(short[k])}</button>'
                 for k in V)))
    assert "__" not in html.replace("__proto__", ""), "a placeholder was left"
    (HERE / "r211.html").write_text(html)
    print("ok", len(html), {k: st[k]["pooled"]["net"] for k in V})


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        build()
    else:
        render()
