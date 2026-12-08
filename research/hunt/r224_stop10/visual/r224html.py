"""Builds visual/r224.html from results/results.json (no computation of outcomes). python3 -I .../visual/r224html.py"""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE.parent / "results" / "results.json").read_text())
ARMS = {"R51": "R51 Donchian 20 (+ Supertrend)", "R72": "R72 Breadth Donchian", "LIQ": "Liquidity 15+5",
        "R52": "R52 Open outside value (step lock)"}
OWN = {"R51": "-15%", "R72": "-15%", "LIQ": "-15%", "R52": "-30%"}
VAR = ("base", "S5", "S10", "S15", "S20")
VNAME = {"base": "as the app runs it", "S5": "+ 5-point stop", "S10": "+ 10-point stop (primary)", "S15": "+ 15-point stop",
         "S20": "+ 20-point stop"}
PER = ("P1", "P2", "P3")


def rs(x):
    if x is None:
        return "-"
    x = round(x)
    n = str(abs(x))
    if len(n) > 3:
        head, tail = n[:-3], n[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        n = ",".join(parts) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + n


def cls(x):
    return "pos" if (x or 0) > 0 else ("neg" if (x or 0) < 0 else "na")


arms = [a for a in ARMS if a in R]
tot = {v: sum(R[a][v]["2x"]["net"] for a in arms) for v in VAR}
n_pass = sum(1 for a in arms for v in VAR[1:] if R[a][v].get("passed"))
h = ["""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R224 Point Stop</title>
<style>
:root { color-scheme: light; --surface:#ffffff; --border:#e4e4e0; --text:#191919; --muted:#666666; --grid:#ececea;
  --good:#1f8a4c; --bad:#cc3a3b; --hl:#f4f6fa; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { color-scheme: dark; --surface:#17181a; --border:#33353a;
  --text:#ececec; --muted:#a0a0a0; --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; } }
:root[data-theme="dark"] { color-scheme: dark; --surface:#17181a; --border:#33353a; --text:#ececec; --muted:#a0a0a0;
  --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; }
body { margin:0; background:var(--surface); color:var(--text); font-family:-apple-system,"Segoe UI",Roboto,sans-serif; }
main { padding:20px 16px; max-width:1200px; margin:0 auto; box-sizing:border-box; }
h1 { font-size:21px; margin:0 0 4px; } h2 { font-size:16px; margin:30px 0 6px; }
.sub, li { color:var(--muted); font-size:13px; line-height:1.5; } .sub { margin:0 0 10px; }
.verdict { border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin:12px 0; }
.tile { border:1px solid var(--border); border-radius:10px; padding:10px 12px; }
.tile .n, .tile .c { font-size:12px; color:var(--muted); } .tile .b { font-size:19px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }
.wrap { overflow-x:auto; }
table.t { border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }
table.t th, table.t td { padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; white-space:nowrap; }
table.t th { font-weight:600; color:var(--muted); font-size:11.5px; } .l { text-align:left !important; white-space:normal !important; } table.t td.l { min-width:140px; }
tr.base td { background:var(--hl); } .neg { color:var(--bad); } .pos { color:var(--good); } .na { color:var(--muted); }
</style></head><body><main>
<h1>R224: a 10-point stop on the app's four strategies</h1>
<p class="sub">Boss: "What if we add a stop loss for the existing strategies we created liquidity, r51, r52, r72" and "Run the
10 points stop test on all four". Pre-registered in PREREG.md (commit 5e7873628) before any trade with the new stop was
priced. Each strategy is rebuilt exactly as the app runs it and checked to the rupee against the earlier studies, then a
resting stop at the real fill minus P premium points is added (only where tighter than the strategy's own stop), with
P = 10 (primary) and 5 / 15 / 20 as neighbours. Real NIFTY / BANKNIFTY / FINNIFTY / MIDCPNIFTY / SENSEX option minutes,
20 Nov 2024 - 13 Nov 2026, 1 lot, 2x costs primary.</p>
"""]
worse = [a for a in arms if R[a]["S10"]["2x"]["net"] < R[a]["base"]["2x"]["net"]]
head = ("the 10-point stop makes every strategy worse" if len(worse) == len(arms) else
        f"the 10-point stop makes {len(worse)} of {len(arms)} strategies worse")
h.append(f"""<div class="verdict"><p><b>Verdict: {head}.</b> {n_pass} of {len(arms) * 4} stop variants passed the bar.
All {len(arms)} strategies together at 2x: {rs(tot['base'])} as the app runs them, {rs(tot['S10'])} with a 10-point stop
(win rate per strategy: """ + "; ".join(f'{a} {100 * R[a]["base"]["2x"]["win"]:.0f}% -> {100 * R[a]["S10"]["2x"]["win"]:.0f}%'
                                          for a in arms) + """).</p></div>
<div class="tiles">""")
for v in VAR:
    h.append(f'<div class="tile"><div class="n">all four, {html.escape(VNAME[v])}</div><div class="b {cls(tot[v])}">'
             f'{rs(tot[v])}</div><div class="c">2x costs, 1 lot</div></div>')
h.append("</div>")

for a in arms:
    h.append(f"<h2>{html.escape(ARMS[a])} <span class='sub'>(own stop {OWN[a]})</span></h2>")
    h.append('<div class="wrap"><table class="t"><tr><th class="l">version</th><th>trades</th><th>win</th><th>2x net</th>'
             '<th>1x net</th><th>P1 2x<br>Nov 24 - Jun 25</th><th>P2 2x<br>Jul 25 - Feb 26</th><th>P3 2x<br>Mar - Nov 26</th>'
             '<th>avg win</th><th>avg loss</th><th>worst trade</th><th>worst month</th><th>max DD</th><th>ruin</th>'
             '<th>trades changed</th><th>p vs app</th><th>q</th><th>pass</th></tr>')
    for v in VAR:
        d = R[a][v]
        x2, x1 = d["2x"], d["1x"]
        wm = x2["worst_month"]
        wmv = wm.get("net") if isinstance(wm, dict) else (wm[-1] if isinstance(wm, (list, tuple)) else wm)
        ch = d.get("changed", {}).get("trades", "")
        ps = "" if v == "base" else ('<b class="pos">pass</b>' if d.get("passed") else '<b class="neg">fail</b>')
        h.append(f'<tr class="{"base" if v == "base" else ""}"><td class="l">{html.escape(VNAME[v])}</td><td>{x2["trades"]:,}</td>'
                 f'<td>{100 * x2["win"]:.1f}%</td><td class="{cls(x2["net"])}">{rs(x2["net"])}</td>'
                 f'<td class="{cls(x1["net"])}">{rs(x1["net"])}</td>'
                 + "".join(f'<td class="{cls(d[p]["net2"])}">{rs(d[p]["net2"])}</td>' for p in PER)
                 + f'<td>{rs(x2["avg_win"])}</td><td>{rs(x2["avg_loss"])}</td><td class="neg">{rs(x2["worst_trade"])}</td>'
                 f'<td class="{cls(wmv)}">{rs(wmv)}</td><td>{rs(x2["max_dd"])}</td><td>{100 * d["ruin"]:.1f}%</td>'
                 f'<td>{ch}</td><td>{d.get("p_vs_base", "")}</td><td>{d.get("q", "")}</td><td>{ps}</td></tr>')
    h.append("</table></div>")

h.append("""<h2>The eight standard tests (for the 10-point stop on each strategy)</h2>
<div class="wrap"><table class="t"><tr><th class="l">test</th>""" + "".join(f"<th class='l'>{a}</th>" for a in arms) + "</tr>")


def t8(a):
    d, b = R[a]["S10"], R[a]["base"]
    c = d["checks"]
    y = lambda x: '<b class="pos">pass</b>' if x else '<b class="neg">fail</b>'
    return [
        ("1. costs (1x and 2x)", f'{y(d["2x"]["net"] >= b["2x"]["net"] and d["1x"]["net"] >= b["1x"]["net"])}: 2x {rs(d["2x"]["net"])} vs {rs(b["2x"]["net"])}; 1x {rs(d["1x"]["net"])} vs {rs(b["1x"]["net"])}'),
        ("2. walk-forward (fixed rule, each period)", f'{y(c["periods"])}: ' + " / ".join(f'{rs(d[p]["net2"])} vs {rs(b[p]["net2"])}' for p in PER)),
        ("3. Monte Carlo ruin (Rs 50k -> 25k)", f'{y(c["ruin"])}: {100 * d["ruin"]:.1f}% vs {100 * b["ruin"]:.1f}%'),
        ("4. permutation (paired day sign-flip)", f'{y(d["p_vs_base"] < 0.05 and d["2x"]["net"] > b["2x"]["net"])}: p {d["p_vs_base"]} (one-sided: stop better)'),
        ("5. overfitting (BH over 16, neighbours)", f'{y(c["luck"] and c["neighbours"])}: q {d["q"]}; 5 / 15-point neighbours ' + ("all at least the app" if c["neighbours"] else "below the app")),
        ("6. look-ahead", '<b class="pos">pass</b>: the stop reads minutes from the fill to the exit only (test_r224.py scrambles later minutes, catches a planted leak)'),
        ("7. survivorship", '<span class="na">n/a</span>: index options'),
        ("8. paper / forward", '<span class="na">n/a</span>: nothing passed; nothing goes to the app'),
    ]


rows = {a: t8(a) for a in arms}
for i in range(8):
    h.append(f'<tr><td class="l">{rows[arms[0]][i][0]}</td>' + "".join(f'<td class="l">{rows[a][i][1]}</td>' for a in arms) + "</tr>")
h.append("</table></div>")
par = R.get("parity", {})
h.append(f"""<h2>How exact the rebuild is</h2><ul>
<li>The Drive lake (2024 - 13 Nov 2026) was joined and R186's clean day stores rebuilt; R195's published results came out
identical (only the timestamp differs) and R202's app trades matched: """ + "; ".join(
    f'{a} {v["trades"]:,} trades, {rs(v["net1x"])} at 1x, {rs(v["net2x"])} at 2x (published {rs(v["ref_2x"])})' for a, v in par.items()) + """.</li>
<li>R52: R206's dataset (Jul 2024 - Nov 2026 era) and R207's rows rebuilt; R217's R52 prices reproduced row by row (1,036
trades, Rs 1,98,801 at 2x over the window; 859 / Rs 2,36,984 in R207's T1 - T3 at R207's cost level).</li>
<li>The stop goes in through each engine's own entry-stop hook (R186 `stop_abs` for R51 / R72 / Liquidity, R207's `sabs` for
R52): a stop order from the fill minute, R17 stop slippage; every other exit unchanged; the app's walk re-run, so an earlier
exit can free the slot for a later signal (hence slightly more trades).</li>
<li>Not covered: 2021 - 2024 (its stores need R198's lake and R211 U's build); R217's research versions (R51 V3, R72 combo,
Liquidity K75), which need R199 / R200 learned datasets. The app's own rules are what is tested.</li></ul>
<h2>What this means</h2><ul>
<li>Do not add a 10-point (or 5 / 15 / 20-point) stop to these strategies. Their -15% / -30% stops are already the tighter
choice that still lets normal noise pass; a fixed point stop is hit by ordinary wiggles in the first minutes.</li>
<li>If the worry is a big single loss, the account-level limits (daily loss cap, the account stop rule, 1 lot) cap it without
cutting the winners.</li></ul>
<p class="sub">Files: research/hunt/r224_stop10 (PREREG.md, r224study.py, r224r52.py, r224_r52build.py, test_r224.py,
results/results.json). Entry: research/experiments/entries/r224-stop10.yaml. Research only; nothing in the app changes.</p>
</main></body></html>""")
(HERE / "r224.html").write_text("\n".join(h))
print("wrote", HERE / "r224.html")
