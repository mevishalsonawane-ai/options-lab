"""Builds visual/r225.html from results/results.json (Amendment B) and results/results_amendA.json (no outcome is computed
here). python3 -I research/hunt/r225_vcp/visual/r225html.py"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = json.loads((HERE.parent / "results" / "results.json").read_text())
A = json.loads((HERE.parent / "results" / "results_amendA.json").read_text())
PK = "T3.6_N0.92_V1.3_rr3_40"
CSS = (HERE / "style_block.html").read_text()      # the <style> block shared with R224's page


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


def pct(x, d=2):
    return "-" if x is None else f"{x:+.{d}f}%"


def y(ok):
    return '<b class="pos">pass</b>' if ok else '<b class="neg">fail</b>'


p = R["variants"][PK]
pf = R["portfolio"]
ml = R["marketlab_universe"]
ck = R["checks"]
yrs = p["all"]["years"]
pos_years = sum(1 for k in range(2017, 2027) if yrs.get(str(k), {}).get("avg", -1) > 0)
h = [f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R225 VCP Test</title>
{CSS}</head><body><main>
<h1>R225: market-lab's "VCP tightening break", tested properly</h1>
<p class="sub">Boss: "Test the VCP rule properly". market-lab (github.com/heysanjeevv/market-lab, commit ba3f771) promotes this
swing rule on today's Nifty 500 over 5 years, which only contains stocks that survived. R225 re-runs its exact rule on every
NSE stock that traded since 2016 (delisted ones included), with the universe chosen each day from data known that day, at
Boss's size (Rs 50,000 in 10 positions of Rs 5,000) with real delivery charges, and on 2017 - 2021, years its author never
saw. Pre-registered in PREREG.md before any result; Amendments A and B fix the split / bonus adjustment (B after results were
seen, as a data fix only). 2x costs primary.</p>
<div class="verdict"><p><b>Verdict: {"PASSED" if R["passed"] else "rejected"}.</b> """]
fails = [k for k, v in ck.items() if not v]
h.append(("It passed every check." if R["passed"] else
          f"It failed {len(fails)} of {len(ck)} checks ({', '.join(fails)}). ") +
         f"The single trades do make money on average ({pct(p['all']['avg'])} a trade after 2x costs, {p['all']['n']:,} trades, "
         f"{p['all']['win']}% won), but only in {pos_years} of 10 years, and the Rs 50,000 portfolio ends at {rs(pf['all']['end'])} "
         f"against {rs(pf['all']['nifty_end'])} for simply holding NIFTY 50 ({pf['all']['cagr']}% a year vs {pf['all']['nifty_cagr']}%), "
         f"with a {pf['all']['max_dd']}% fall on the way. On market-lab's own survivor list the same code shows {pct(ml['all']['avg'])} "
         f"a trade and {rs(ml['portfolio']['end'])}: most of the shine is survivorship.</p></div>")
h.append('<div class="tiles">')
for n, b, c, v in [("net per trade, 2017 - 2026", pct(p["all"]["avg"]), f'{p["all"]["n"]:,} trades, 2x, Rs 5,000', p["all"]["avg"]),
                   ("Rs 50,000 becomes", rs(pf["all"]["end"]), f'{pf["all"]["cagr"]}% a year, 2x', pf["all"]["end"] - 50000),
                   ("NIFTY 50 held instead", rs(pf["all"]["nifty_end"]), f'{pf["all"]["nifty_cagr"]}% a year', 1),
                   ("worst fall", f'{pf["all"]["max_dd"]}%', f'worst month {pf["all"]["worst_month"]}% ({pf["all"]["worst_month_at"]})', -1),
                   ("market-lab's survivor list", rs(ml["portfolio"]["end"]), f'{pct(ml["all"]["avg"])} a trade, same code', 1)]:
    h.append(f'<div class="tile"><div class="n">{n}</div><div class="b {cls(v)}">{b}</div><div class="c">{c}</div></div>')
h.append("</div>")

h.append("""<h2>The rule's trades (Rs 5,000 each, after all charges)</h2>
<div class="wrap"><table class="t"><tr><th class="l">period</th><th>trades</th><th>win</th><th>avg net 2x</th><th>avg win</th>
<th>avg loss</th></tr>""")
for k, lab in [("U", "2017 - Oct 2021 (unseen by market-lab)"), ("M", "Nov 2021 - 3 Nov 2026 (market-lab's years)"),
               ("N", "4 Nov 2026 - 4 Dec 2026 (new)"), ("all", "2017 - 2026, 2x"), ("all_1x", "2017 - 2026, 1x")]:
    d = p[k]
    h.append(f'<tr><td class="l">{lab}</td><td>{d["n"]:,}</td><td>{d["win"]}%</td><td class="{cls(d["avg"])}">{pct(d["avg"])}</td>'
             f'<td>{pct(d["avg_win"])}</td><td>{pct(d["avg_loss"])}</td></tr>')
pl = R["primary_lakh"]
h.append(f'<tr><td class="l">2017 - 2026 at Rs 1 lakh a position (market-lab\'s size), 2x</td><td>{pl["all"]["n"]:,}</td>'
         f'<td>{pl["all"]["win"]}%</td><td class="{cls(pl["all"]["avg"])}">{pct(pl["all"]["avg"])}</td><td>{pct(pl["all"]["avg_win"])}</td>'
         f'<td>{pct(pl["all"]["avg_loss"])}</td></tr></table></div>')

h.append('<h2>Year by year</h2><div class="wrap"><table class="t"><tr><th class="l">year</th><th>trades</th><th>avg net a trade</th>'
         '<th>Rs 50k portfolio</th><th>NIFTY 50</th></tr>')
for k in range(2017, 2027):
    d = yrs.get(str(k), {})
    a, b = pf["all"]["years"].get(str(k)), pf["all"]["nifty_years"].get(str(k))
    h.append(f'<tr><td class="l">{k}</td><td>{d.get("n", 0):,}</td><td class="{cls(d.get("avg"))}">{pct(d.get("avg"))}</td>'
             f'<td class="{cls(a)}">{pct(a, 1)}</td><td class="{cls(b)}">{pct(b, 1)}</td></tr>')
h.append("</table></div>")

h.append('<h2>The Rs 50,000 portfolio (10 slots, sized from the previous close, strongest signals first)</h2><div class="wrap">'
         '<table class="t"><tr><th class="l">run</th><th>ends at</th><th>a year</th><th>NIFTY ends at</th><th>NIFTY a year</th>'
         '<th>max fall</th><th>worst month</th><th>ruin (touch Rs 25k)</th></tr>')
for k, lab in [("U", "2017 - Oct 2021"), ("M", "Nov 2021 - Nov 2026"), ("all", "2017 - 2026, 2x (primary)"),
               ("all_1x", "2017 - 2026, 1x"), ("all_k5", "2017 - 2026, 5 slots of Rs 10,000")]:
    d = pf[k]
    h.append(f'<tr class="{"base" if k == "all" else ""}"><td class="l">{lab}</td><td class="{cls(d["end"] - 50000)}">{rs(d["end"])}</td>'
             f'<td>{d["cagr"]}%</td><td>{rs(d["nifty_end"])}</td><td>{d["nifty_cagr"]}%</td><td class="neg">{d["max_dd"]}%</td>'
             f'<td>{d["worst_month"]}% ({d["worst_month_at"]})</td><td>{(format(100 * d["ruin"], ".1f") + "%") if "ruin" in d else ""}</td></tr>')
h.append("</table></div>")

h.append(f"""<h2>Survivorship: what market-lab's test was really measuring</h2>
<div class="wrap"><table class="t"><tr><th class="l">universe (same code, same costs)</th><th>trades</th><th>avg net 2x</th>
<th>2017 - Oct 2021</th><th>Nov 2021 - Nov 2026</th><th>Rs 50k ends at</th><th>a year</th></tr>
<tr class="base"><td class="l">every NSE stock, top 500 by traded value each day (point in time)</td><td>{p["all"]["n"]:,}</td>
<td class="{cls(p["all"]["avg"])}">{pct(p["all"]["avg"])}</td><td>{pct(p["U"]["avg"])}</td><td>{pct(p["M"]["avg"])}</td>
<td>{rs(pf["all"]["end"])}</td><td>{pf["all"]["cagr"]}%</td></tr>
<tr><td class="l">today's Nifty 500 list ({ml["names"]} names; market-lab's choice)</td><td>{ml["all"]["n"]:,}</td>
<td class="{cls(ml["all"]["avg"])}">{pct(ml["all"]["avg"])}</td><td>{pct(ml["U"]["avg"])}</td><td>{pct(ml["M"]["avg"])}</td>
<td>{rs(ml["portfolio"]["end"])}</td><td>{ml["portfolio"]["cagr"]}%</td></tr></table></div>
<p class="sub">{R["_meta"]["ever_in_universe"]:,} stocks were in the point-in-time universe at some time; {R["_meta"]["stopped_trading"]} of
them stopped trading before the end (delisted, merged or suspended). Today's list only holds stocks that did well enough to be
large now, so a breakout rule tested on it is helped by knowing the future.</p>""")

v = R["variants"]
h.append('<h2>Every variant tried (82 tests)</h2><div class="wrap"><table class="t"><tr><th class="l">exit</th><th>variants</th>'
         '<th>avg net per trade, range</th><th>positive in both U and M</th><th>BH q &lt; 0.10</th></tr>')
for e, lab in [("rr3_40", "3R target or 40 sessions (market-lab's)"), ("rr2_20", "2R or 20 sessions"),
               ("trail3", "3-ATR trail, breakeven at 1R, 120 sessions")]:
    ks = [k for k in v if k.endswith(e)]
    a = [v[k]["all"]["avg"] for k in ks]
    both = sum(1 for k in ks if (v[k]["U"]["avg"] or -1) > 0 and (v[k]["M"]["avg"] or -1) > 0)
    qq = sum(1 for k in ks if R["bh"][k] < 0.10)
    h.append(f'<tr><td class="l">{lab}</td><td>{len(ks)}</td><td>{pct(min(a))} to {pct(max(a))}</td><td>{both}</td><td>{qq}</td></tr>')
h.append("</table></div><p class='sub'>Every variant's average trade is above zero, which is why the per-trade luck test "
         "passes; but a positive average trade is not the bar. Per-trade averages weight every signal equally, while the "
         "portfolio can hold only 10, buys whole shares and pays a Rs 15.93 DP charge per sale on Rs 5,000.</p>")

tw, sc, s = R["twins"], R["scramble"], R["sensitivity_unlinked_events"]
nb = R["neighbours"]
tests = [
    ("1. costs (1x and 2x)", f'{y(ck["portfolio"])}: Rs 50k ends at {rs(pf["all"]["end"])} at 2x and {rs(pf["all_1x"]["end"])} at 1x, against NIFTY {rs(pf["all"]["nifty_end"])}'),
    ("2. walk-forward / unseen years", f'{y(ck["trades"] and ck["portfolio"])}: trades {pct(p["U"]["avg"])} in the unseen 2017 - 2021 and {pct(p["M"]["avg"])} in market-lab\'s years, but positive in only {pos_years} of 10 years (bar 7); the portfolio is below NIFTY in both ({rs(pf["U"]["end"])} vs {rs(pf["U"]["nifty_end"])}; {rs(pf["M"]["end"])} vs {rs(pf["M"]["nifty_end"])})'),
    ("3. Monte Carlo ruin", f'{y(ck["ruin"])}: {100 * pf["all"]["ruin"]:.1f}% chance Rs 50k touches Rs 25k (10 slots); {100 * pf["all_k5"]["ruin"]:.1f}% with 5 slots'),
    ("4. permutation (random twins)", f'{y(tw["p"] < 0.05)}: real {pct(tw["real"])} a trade vs {tw["n"]} random-entry twins in uptrending stocks (median {pct(tw["twin_median"])}, 95th {pct(tw["twin_p95"])}), p {tw["p"]}'),
    ("5. overfitting (BH over 82, neighbours)", f'{y(ck["luck"] and ck["neighbours"])}: primary q {R["bh"][PK] if R["bh"][PK] >= 0.0001 else "&lt; 0.0001"}; neighbours ' + ", ".join(f"{pct(x)}" for _, x in nb)),
    ("6. look-ahead", f'{y(ck["lookahead"])}: scramble on {sc["checked"]} random stock-days changed {sc["changed"]} decisions; the universe reads only earlier sessions (tested); market-lab\'s same-day sizing replaced by the previous close'),
    ("7. survivorship", '<b class="pos">pass</b>: by construction (every traded stock, point-in-time universe); the survivor list is shown above for size'),
    ("8. paper / forward", '<span class="na">n/a</span>: rejected; the app has no stock-delivery arm and nothing goes to it'),
]
h.append('<h2>The eight standard tests</h2><div class="wrap"><table class="t"><tr><th class="l">test</th><th class="l">result</th></tr>')
h += [f'<tr><td class="l">{a}</td><td class="l">{b}</td></tr>' for a, b in tests]
h.append("</table></div>")

pa, pfa = A["variants"][PK], A["portfolio"]
h.append(f"""<h2>Data checks (corporate actions)</h2><ul>
<li>NSE's bhavcopy previous close is not adjusted on split dates, so splits and bonuses are read from the opening gap at
standard ratios (Amendment A) and, for bonuses at 0.75 - 0.83 that A missed, from Yahoo's split records confirmed by the
bhavcopy's own gap (Amendment B). Amendment A's run: {pa["all"]["n"]:,} trades, {pct(pa["all"]["avg"])} a trade, Rs 50k to
{rs(pfa["all"]["end"])}; with B: {p["all"]["n"]:,}, {pct(p["all"]["avg"])}, {rs(pf["all"]["end"])}. The verdict is the same.</li>
<li>Sensitivity: dropping the {s["removed"]} trades near a gap-read event not confirmed by an ISIN change gives
{pct(s["all"]["avg"])} a trade and Rs 50k to {rs(s["portfolio"]["end"])}.</li>
<li>Not adjusted: demergers (e.g. ADANIENT's Aug 2018 Adani Gas demerger) and rights issues; a trade holding through one books
the drop as a loss. market-lab's own guard (no trade near a 35% move) stays.</li></ul>
<h2>What this means for Boss</h2><ul>
<li>Do not trade this rule with Rs 50,000. Over ten years it would have ended {"below" if pf["all"]["end"] < pf["all"]["nifty_end"] else "above"} a NIFTY index fund, with
deeper falls ({pf["all"]["max_dd"]}%) and long losing years (2018 {pct(pf["all"]["years"].get("2018"), 1)}, 2019
{pct(pf["all"]["years"].get("2019"), 1)}, 2022 {pct(pf["all"]["years"].get("2022"), 1)}).</li>
<li>market-lab's backtest looks better because it only tests today's winners. That is the main lesson of this check.</li>
<li>The single-trade edge is real but small and comes in bursts (2017, 2021, 2023 bull runs). At Rs 5,000 a position the
fixed charges (STT both sides, stamp, Rs 15.93 DP per sale) take about 0.5% of every trade.</li></ul>
<p class="sub">Files: research/hunt/r225_vcp (PREREG.md, r225fetch.py, r225data.py, r225yahoo.py, r225study.py, test_r225.py,
results/). Entry: research/experiments/entries/r225-vcp.yaml. Data (NSE bhavcopy 2016 - 2026, Yahoo splits) stays outside git.
Research only; nothing in the app changes.</p>
</main></body></html>""")
(HERE / "r225.html").write_text("\n".join(h))
print("wrote", HERE / "r225.html")
