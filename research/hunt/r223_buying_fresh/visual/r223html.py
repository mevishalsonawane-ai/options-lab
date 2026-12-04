"""Builds visual/r223.html from results/ (no computation of outcomes here). python3 -I .../visual/r223html.py"""
from __future__ import annotations

import gzip
import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"

S = json.loads((RES / "summary.json").read_text())
A = json.load(gzip.open(RES / "all_variants.json.gz", "rt"))
M0 = json.loads((RES / "m0_variance_gap.json").read_text())
L = json.loads((RES / "locked.json").read_text())
CAL = json.loads((RES / "calib.json").read_text())
O = json.loads((RES / "original_calendar_clock" / "summary.json").read_text())
OA = json.load(gzip.open(RES / "original_calendar_clock" / "all_variants.json.gz", "rt"))

FAMS = {
    "F1": ("Cheap volatility: ATM straddle when implied looks cheap",
           "Buyers can only win the volatility term when the move that follows beats the price. Triggers: realised / VIX, "
           "a low VIX percentile, a HAR forecast / VIX. Holds 1 - 3 sessions."),
    "F2": ("Scheduled events: ATM straddle the session before RBI / FOMC / Budget / results",
           "If the market under-prices a known jump, buying before it is the cleanest long-volatility edge."),
    "F3": ("Positional trend: ATM / 1-ITM call or put on a 10 / 20 / 55-day closing breakout, held 2 - 4 sessions",
           "Time-series momentum is the best-documented index anomaly; holding for days makes the fixed cost a smaller share "
           "of the move."),
    "F4": ("Compression then expansion: ATM straddle after NR7 / inside day / very low 20-day volatility",
           "Quiet stretches are said to be followed by bursts; a buyer wants to own the burst."),
    "F6": ("Convexity / tail: 400 - 500 points out-of-the-money put or strangle, weekly or only in calm markets",
           "Tiny premium, capped loss, rare large payoff."),
}


def rs(x):
    if x is None:
        return "-"
    x = round(x)
    s = f"{abs(x):,}"
    # Indian grouping
    n = str(abs(x))
    if len(n) > 3:
        head, tail = n[:-3], n[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if x < 0 else "") + "Rs " + s


def cls(x):
    return "pos" if (x or 0) > 0 else ("neg" if (x or 0) < 0 else "na")


def bars(years: dict, span: list[int], w=None):
    """Small inline SVG bar chart of net by year (green up / red down)."""
    vals = [years.get(str(y), years.get(y, 0)) or 0 for y in span]
    m = max([abs(v) for v in vals] + [1])
    bw = 7
    W = len(span) * (bw + 1)
    H = 34
    out = [f'<svg class="yb" viewBox="0 0 {W} {H}" style="width:{w or W * 1.6}px" role="img" '
           f'aria-label="net by year">']
    out.append(f'<line x1="0" x2="{W}" y1="{H / 2}" y2="{H / 2}" stroke="var(--grid)"/>')
    for i, (y, v) in enumerate(zip(span, vals)):
        h = abs(v) / m * (H / 2 - 1)
        yy = H / 2 - h if v > 0 else H / 2
        c = "var(--good)" if v > 0 else "var(--bad)"
        out.append(f'<rect x="{i * (bw + 1)}" y="{yy:.1f}" width="{bw}" height="{max(h, 0.6):.1f}" fill="{c}">'
                   f'<title>{y}: {rs(v)}</title></rect>')
    out.append("</svg>")
    return "".join(out)


def best_of(fam):
    """The family's best: highest real-layer 2x net (the real prices), ties by proxy net."""
    vs = [a for a in A if a["fam"] == fam and a["real2x"]["n"] > 0]
    return max(vs, key=lambda a: (a["real2x"]["net"], a["proxy2x"]["net"]))


PY = list(range(2009, 2027))
RY = [2024, 2025, 2026]
bests = {f: best_of(f) for f in FAMS}
n_real_pos = sum(1 for a in A if a["real2x"]["net"] > 0)
n_proxy_pos = sum(1 for a in A if a["proxy2x"]["net"] > 0)
n_real_all_years = sum(1 for a in A if a["real2x"]["n"] > 0 and all(a["real2x"]["years"].get(str(y), 0) > 0 for y in RY))
n_proxy_all_years = sum(1 for a in A if a["proxy2x"]["n"] > 0 and all(v > 0 for v in a["proxy2x"]["years"].values()))
min_q = min(a["q_proxy"] for a in A)
min_qr = min(a["q_real"] for a in A)
ruin_ok = sum(1 for a in A if a["proxy2x"].get("mc", {}).get("p_ruin", 1) < 0.1 and a["real2x"].get("mc", {}).get("p_ruin", 1) < 0.1)
o_wf = {f: O["walk_forward"][f]["total"] for f in FAMS}

h = []
h.append("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R223 Buying Fresh</title>
<style>
:root { color-scheme: light; --surface:#ffffff; --border:#e4e4e0; --text:#191919; --muted:#666666; --grid:#ececea;
  --good:#1f8a4c; --bad:#cc3a3b; --hl:#f4f6fa; --link:#2a5db0; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { color-scheme: dark; --surface:#17181a; --border:#33353a;
  --text:#ececec; --muted:#a0a0a0; --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; --link:#8ab4f8; } }
:root[data-theme="dark"] { color-scheme: dark; --surface:#17181a; --border:#33353a; --text:#ececec; --muted:#a0a0a0;
  --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; --link:#8ab4f8; }
body { margin:0; background:var(--surface); color:var(--text); font-family:-apple-system,"Segoe UI",Roboto,sans-serif; }
main { padding:20px 16px; max-width:1200px; margin:0 auto; box-sizing:border-box; }
h1 { font-size:21px; margin:0 0 4px; } h2 { font-size:16px; margin:30px 0 6px; }
.sub, li { color:var(--muted); font-size:13px; line-height:1.5; } .sub { margin:0 0 10px; }
.verdict { border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:8px; margin:12px 0; }
.tile { border:1px solid var(--border); border-radius:10px; padding:10px 12px; }
.tile .n, .tile .c { font-size:12px; color:var(--muted); } .tile .b { font-size:19px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }
svg.yb { height:auto; display:block; }
.wrap { overflow-x:auto; }
table.t { border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }
table.t th, table.t td { padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; }
table.t td { white-space:nowrap; } table.t td.l { white-space:normal; min-width:220px; }
table.t th { font-weight:600; color:var(--muted); font-size:11.5px; } .l { text-align:left !important; }
.small { font-size:10.5px; color:var(--muted); font-weight:400; }
.neg { color:var(--bad); } .pos { color:var(--good); } .na { color:var(--muted); }
</style>
</head>
<body><main>
<h1>R223: option buying with a fresh angle</h1>
<p class="sub">Boss: "Only option buying, start a new session with fresh perspective." Pre-registered in PREREG.md (commit
a50800900, before any number) with one amendment (5d1fa6865, the proxy's clock, before any amended number). NIFTY only, 1 lot
at today's lot (65), signal on the index, buy the option. 93 variants in 5 families, every one priced on real option minutes
(Apr 2024 - Apr 2026) and on an 18-year synthetic proxy (2009 - Nov 2026), at 1x and 2x costs.</p>
""")
h.append(f"""<div class="verdict"><p><b>Verdict: nothing passed.</b> Not one of 93 buying variants made money at 2x costs in
every year on the real option prices ({n_real_all_years} of 93) and every year on the 18-year proxy ({n_proxy_all_years} of
93). Every Benjamini-Hochberg q is {min_q:.2f} on the proxy and {min_qr:.2f} on the real layer (bar 0.10). No family's
walk-forward passed on the corrected proxy except the event family, whose variants all lose on real prices.</p>
<p><b>Why, in one line:</b> NIFTY's options were priced <i>above</i> the move that followed in every one of the 18 years and in
every state tested (low VIX, high realised volatility, a high volatility forecast, quiet days); event straddles lost on real prices too. A buyer pays that gap plus costs on every
trade. Holding longer, buying rarely, or picking calm or event days did not flip it. The only real-price winners are small
samples (10 - 76 trades) that lost in 2025 and lose badly on the long proxy.</p></div>
<div class="tiles">
<div class="tile"><div class="n">variants</div><div class="b">93</div><div class="c">5 families, all reported</div></div>
<div class="tile"><div class="n">passed the bar</div><div class="b">0</div><div class="c">all eight tests needed</div></div>
<div class="tile"><div class="n">real 2x net &gt; 0</div><div class="b">{n_real_pos} / 93</div><div class="c">{n_real_all_years} in every real year</div></div>
<div class="tile"><div class="n">proxy 2x net &gt; 0</div><div class="b">{n_proxy_pos} / 93</div><div class="c">{n_proxy_all_years} in every proxy year</div></div>
<div class="tile"><div class="n">ruin &lt; 10% on both</div><div class="b">{ruin_ok} / 93</div><div class="c">Rs 50k touching Rs 25k</div></div>
<div class="tile"><div class="n">lowest BH q</div><div class="b">{min_q:.2f}</div><div class="c">bar 0.10</div></div>
</div>""")

# ---- the variance gap
h.append("""<h2>Why buyers lose: the variance gap (M0, a measurement, not a test)</h2>
<p class="sub">India VIX at each close against the realised volatility of the next 5 sessions (NIFTY daily, 2009 - 13 Nov 2026),
in volatility points. Negative = options were dearer than the move that followed (the buyer's loss before any cost). And on
real prices: the weekly ATM implied volatility at 15:19 against the realised volatility until the session before expiry.</p>
<div class="wrap"><table class="t"><tr><th class="l">state at the close</th><th>days</th><th>realised - VIX<br><span class="small">vol points, mean</span></th><th>days realised &gt; VIX</th></tr>""")
for k, v in M0["by_state"].items():
    h.append(f'<tr><td class="l">{html.escape(k)}</td><td>{v["n"]:,}</td><td class="{cls(v["mean_gap_volpts"])}">{v["mean_gap_volpts"]:+.2f}</td><td>{100 * v["share_rv_above"]:.0f}%</td></tr>')
h.append("</table></div>")
yr = M0["by_year"]
h.append('<div class="wrap"><table class="t"><tr><th class="l">year</th>' + "".join(f"<th>{y}</th>" for y in yr) + "</tr>")
h.append('<tr><td class="l">realised - VIX, vol points</td>' + "".join(f'<td class="{cls(v["mean_gap_volpts"])}">{v["mean_gap_volpts"]:+.1f}</td>' for v in yr.values()) + "</tr>")
h.append('<tr><td class="l">days realised &gt; VIX</td>' + "".join(f'<td>{100 * v["share_rv_above"]:.0f}%</td>' for v in yr.values()) + "</tr></table></div>")
rw = M0["real_weekly"]
h.append('<div class="wrap"><table class="t"><tr><th class="l">real weekly options (NIFTY)</th><th>days</th><th>ATM implied</th><th>realised to expiry</th><th>days realised &gt; implied</th></tr>')
for y, v in rw.items():
    h.append(f'<tr><td class="l">{y}</td><td>{v["n"]}</td><td>{v["iv"]:.1f}%</td><td>{v["rv"]:.1f}%</td><td>{100 * v["share_rv_above"]:.0f}%</td></tr>')
h.append('</table></div><p class="sub">2026 (Jan - 13 Apr) came closest: realised nearly matched implied and beat it on almost half '
         'the days; it is also why several real-layer winners below show 2026 profits.</p>')

# ---- ideas
h.append("<h2>The ideas tried, and why</h2><ul>")
h.append("<li><b>The reasoning (PREREG section 1).</b> A bought option makes money only from direction, or from realised "
         "volatility beating implied; costs are a fixed toll per trade while the move grows with the square root of time. "
         "R209 - R222 traded 1-minute signals: the most tolls for the least move. So R223 traded rarely, held for days where "
         "the data allow, and bought only in states where direction or the volatility gap might favour a buyer.</li>")
for f, (t, why) in FAMS.items():
    n = sum(1 for a in A if a["fam"] == f)
    h.append(f"<li><b>{f}: {html.escape(t)}</b> ({n} variants). {html.escape(why)}</li>")
h.append("<li><b>Not run:</b> gap continuation (R192 K6 and R146 already tested it), next-month positional options (no monthly "
         "series in this container), SENSEX (no SENSEX option prices here).</li></ul>")

# ---- best per idea
h.append("""<h2>The best of each idea</h2>
<p class="sub">Best = the highest 2x net on the REAL option prices (ties by the proxy). Real: NIFTY weekly option minutes,
1 Apr 2024 - 13 Apr 2026, 1 lot of 65. Proxy: Black-Scholes on India VIX with the trading-time clock (Amendment A), 2009 - 13 Nov
2026 (events from Aug 2021), constant notional (65 x 25,000 / index). Ruin: 10,000 resampled paths from Rs 50,000, touching
Rs 25,000 (proxy paths 1,250 sessions; real paths the real layer's length). Bars: 2x net by year, green up, red down.</p>
<div class="wrap"><table class="t"><tr><th class="l">idea / best variant</th><th>real trades</th><th>real 2x net</th><th>real 1x</th>
<th>real by year<br><span class="small">2024 / 25 / 26</span></th><th>win</th><th>worst month</th><th>max DD</th><th>ruin real</th>
<th>proxy trades</th><th>proxy 2x net</th><th>proxy years +</th><th class="l">proxy by year 2009 - 2026</th><th>ruin proxy</th></tr>""")
for f, b in bests.items():
    r, p = b["real2x"], b["proxy2x"]
    ry = " / ".join(f'<span class="{cls(r["years"].get(str(y)))}">{rs(r["years"].get(str(y), 0))}</span>' for y in RY)
    h.append(f'<tr><td class="l"><b>{f}</b> {html.escape(b["name"])}</td><td>{r["n"]}</td><td class="{cls(r["net"])}">{rs(r["net"])}</td>'
             f'<td class="{cls(b["real1x"]["net"])}">{rs(b["real1x"]["net"])}</td><td>{ry}</td><td>{100 * r["win"]:.1f}%</td>'
             f'<td class="neg">{rs(r["worst_month"])}<br><span class="small">{r["worst_month_at"]}</span></td><td>{rs(r["max_dd"])}</td>'
             f'<td>{100 * r["mc"]["p_ruin"]:.1f}%</td><td>{p["n"]}</td><td class="{cls(p["net"])}">{rs(p["net"])}</td>'
             f'<td>{b["proxy_years_pos"]} / {b["proxy_years_n"]}</td><td class="l">{bars(p["years"], PY if f != "F2" else list(range(2021, 2027)))}</td>'
             f'<td>{100 * p["mc"]["p_ruin"]:.1f}%</td></tr>')
h.append("</table></div>")

# ---- 8 tests
h.append('<h2>The eight standard tests for each idea\'s best</h2><div class="wrap"><table class="t"><tr><th class="l">test</th>' +
         "".join(f"<th class='l'>{f}</th>" for f in FAMS) + "</tr>")


def tests(f, b):
    r, p, wf = b["real2x"], b["proxy2x"], S["walk_forward"][f]
    ck = b["checks"]
    yes = lambda x: '<b class="pos">pass</b>' if x else '<b class="neg">fail</b>'
    return {
        "1. costs (1x and 2x, real and proxy, every year)": f'{yes(ck["real_years"] and ck["proxy_years"])}: real 2x {rs(r["net"])} / 1x {rs(b["real1x"]["net"])}; proxy 2x {rs(p["net"])} / 1x {rs(b["proxy1x"]["net"])}; proxy years + {b["proxy_years_pos"]} / {b["proxy_years_n"]}',
        "2. walk-forward (proxy, family)": f'{yes(wf["passed"])}: {rs(wf["total"])}, {wf["positive_years"]} / {wf["years"]} test years +',
        "3. Monte Carlo ruin (both &lt; 10%)": f'{yes(ck["ruin"])}: real {100 * r["mc"]["p_ruin"]:.1f}%, proxy {100 * p["mc"]["p_ruin"]:.1f}%',
        "4. permutation / twins (p &lt; 0.05)": f'{yes(p.get("signflip_p", 1) < 0.05 and p.get("twin_p", 1) < 0.05)}: sign-flip {p.get("signflip_p")}, twins {p.get("twin_p")}',
        "5. overfitting (BH over 93, neighbours)": f'{yes(ck["luck"] and ck["neighbours"])}: q {b["q_proxy"]:.2f} (real {b["q_real"]:.2f}); neighbours {"all +" if ck["neighbours"] else "not all +"}',
        "6. look-ahead scramble": f'{yes(ck["lookahead"])}: {S["scramble"]["checked"]} checks, {S["scramble"]["changed"]} changed',
        "7. survivorship": '<span class="na">n/a</span>: index options',
        "8. paper / forward": '<span class="na">n/a</span>: nothing passed; locked slice below',
    }


T = {f: tests(f, b) for f, b in bests.items()}
for k in T["F1"]:
    h.append(f'<tr><td class="l">{k}</td>' + "".join(f'<td class="l">{T[f][k]}</td>' for f in FAMS) + "</tr>")
h.append("</table></div>")

# ---- walk forward
h.append('<h2>Walk-forward on the proxy (each year traded by the family\'s best variant on all earlier years)</h2>'
         '<div class="wrap"><table class="t"><tr><th class="l">family</th><th>total</th><th>years +</th><th class="l">by year</th></tr>')
for f in FAMS:
    wf = S["walk_forward"][f]
    yrs = {r["year"]: r["test_net"] for r in wf["rows"]}
    h.append(f'<tr><td class="l">{f}</td><td class="{cls(wf["total"])}">{rs(wf["total"])}</td><td>{wf["positive_years"]} / {wf["years"]}</td>'
             f'<td class="l">{bars(yrs, sorted(yrs))}</td></tr>')
h.append("</table></div>")

# ---- proxy credibility
h.append("""<h2>Can the proxy be trusted? Same entries on both layers, Apr 2024 - Apr 2026</h2>
<p class="sub">Per trade at 2x, the same entry sessions priced by the proxy and by real option minutes. The first run's calendar
clock overstated a straddle buyer by about Rs 1,700 - 2,500 a trade; the trading-time clock cut that to Rs 360 - 1,600, still
optimistic. So proxy profits are an UPPER bound for a buyer.</p>
<div class="wrap"><table class="t"><tr><th class="l">structure</th><th>trades</th><th>real mean</th><th>proxy mean<br><span class="small">trading clock</span></th>
<th>correlation</th><th>proxy mean<br><span class="small">calendar clock</span></th></tr>""")
for k, v in S["proxy_vs_real"].items():
    if v.get("n", 0) < 10:
        continue
    c0 = S["proxy_vs_real_calendar_clock"][k]
    h.append(f'<tr><td class="l">{k}</td><td>{v["n"]}</td><td class="{cls(v["real_mean"])}">{rs(v["real_mean"])}</td>'
             f'<td class="{cls(v["proxy_mean"])}">{rs(v["proxy_mean"])}</td><td>{v["corr"]:.2f}</td><td class="{cls(c0["proxy_mean"])}">{rs(c0["proxy_mean"])}</td></tr>')
h.append("</table></div>")
h.append(f"""<p class="sub">The first run (calendar clock, kept in results/original_calendar_clock/) showed proxy walk-forward
totals of F1 {rs(o_wf["F1"])} and F4 {rs(o_wf["F4"])} with every test year positive, while the same F1 rules lost on every real
variant. That was the clock handing a same-day buyer a quarter of a day's theta for most of a day's move, not an edge
(PREREG Amendment A). Its numbers are not used for any verdict.</p>""")

# ---- locked
lv = {k: v for k, v in L["variants"].items() if v["n"] > 0}
fam_tot = {}
for k, v in lv.items():
    t = fam_tot.setdefault(k[:2], [0, 0])
    t[0] += v["n"]
    t[1] += v["net2x"]
h.append(f"""<h2>Locked slice: 14 Nov - 3 Dec 2026, read once</h2>
<p class="sub">{len(L["sessions"])} sessions newer than any data any study has read, proxy layer only (no option prices exist
for it here). Read at {L["read"]} after every other number was written. {len(lv)} of 93 variants traded. Too short to judge;
and the proxy overstates a buyer (above).</p><div class="wrap"><table class="t"><tr><th class="l">family</th><th>trades (all its variants)</th><th>2x net (sum of its variants)</th></tr>""")
for f, (n, s) in sorted(fam_tot.items()):
    h.append(f'<tr><td class="l">{f}</td><td>{n}</td><td class="{cls(s)}">{rs(s)}</td></tr>')
h.append("</table></div>")

# ---- comparison
h.append("""<h2>Against R220's best and the four app strategies</h2>
<p class="sub">Numbers as those studies reported them (not like for like: different windows, indices and rules).</p>
<div class="wrap"><table class="t"><tr><th class="l">strategy</th><th>trades</th><th>2x net</th><th>years +</th><th>ruin (Rs 50k -&gt; 25k)</th></tr>
<tr><td class="l">R220 best online buying strategy (S022), Aug 2021 - Nov 2026</td><td>914</td><td class="pos">Rs 1,07,645</td><td>5 / 6</td><td>43.5%</td></tr>
<tr><td class="l">R51 V3 (app, R218 rows)</td><td>5,255</td><td class="neg">-Rs 2,30,396</td><td>-</td><td>98.5%</td></tr>
<tr><td class="l">R72 combo (app, R218 rows; 2021-24 -Rs 3,52,669)</td><td>4,231</td><td class="pos">Rs 10,05,674</td><td>-</td><td>49.2%</td></tr>
<tr><td class="l">Liquidity K75 (app, R218 rows)</td><td>1,816</td><td class="pos">Rs 1,39,154</td><td>-</td><td>24.1%</td></tr>
<tr><td class="l">R52 (Nov 2024 - Nov 2026 only)</td><td>1,036</td><td class="pos">Rs 1,98,801</td><td>-</td><td>26.8%</td></tr>""")
for f, b in bests.items():
    r = b["real2x"]
    yp = sum(1 for y in RY if r["years"].get(str(y), 0) > 0)
    h.append(f'<tr><td class="l">R223 {f} best (real layer, Apr 2024 - Apr 2026): {html.escape(b["name"])}</td><td>{r["n"]}</td>'
             f'<td class="{cls(r["net"])}">{rs(r["net"])}</td><td>{yp} / 3</td><td>{100 * r["mc"]["p_ruin"]:.1f}%</td></tr>')
h.append("</table></div>")

# ---- limits and next
h.append(f"""<h2>Data limits and caveats</h2><ul>
<li>Real option prices only for NIFTY weekly options, 1 Apr 2024 - 13 Apr 2026 (499 sessions; the repo's public release). The
Drive lake used by R218 - R222 (2021 - 2026, SENSEX too) could not be opened in this session (the Dhan token has expired and the
Drive tool was not allowed to be installed). 2024 is Apr - Dec, 2026 is Jan - 13 Apr.</li>
<li>Only the nearest weekly series, 20 strikes around the morning price: nothing can be held into a later expiry, holds are cut
at the session before expiry, and far strikes drift out of the data (real tail trades with a missing 15:20 mark, priced against
us: put 8-out {S["real_missing_marks_by_structure"]["TAIL_put_d8_3x"]["with_missing_mark"]} of {S["real_missing_marks_by_structure"]["TAIL_put_d8_3x"]["trades"]};
strangle 8-out {S["real_missing_marks_by_structure"]["TAIL_strangle_d8_3x"]["with_missing_mark"]} of {S["real_missing_marks_by_structure"]["TAIL_strangle_d8_3x"]["trades"]};
10-out strangles never had both legs).</li>
<li>No monthly or next-month series: the "positional with longer-dated options" direction is untestable here.</li>
<li>The proxy is synthetic (Black-Scholes on VIX, k and skew measured on Apr - Dec 2024; overnight share g = {CAL["overnight_share_g"]:.3f} of a
session's variance from 2009 - 2023). It remains optimistic for a buyer by a few hundred rupees a trade; weekly options only exist from 2019.</li>
<li>Events exist from Aug 2021 only (research/hunt/r98/events.csv). Stops and targets are on a 15:20 closing basis.</li>
<li>The real dates (2024 - 26) were read by earlier studies; no R223 rule was fitted on them. The 18-year daily history was read by R192 / R102.</li>
</ul>
<h2>What I would do next</h2><ul>
<li>Stop searching for a buying edge in NIFTY index options with these tools: across R209 - R223 (about 3,500 variants) the
variance gap is the wall, and it is the same sign in every year since 2009.</li>
<li>If Boss still wants to buy options, the honest form is a capped, small-premium paper experiment (not live) - and only after
the Drive data is restored, to check the two thin real-price winners (calm-market strangle, 10 trades; low-volatility straddle,
47 - 76 trades) on 2021 - 2024 prices. Both lost in 2025 and on the long proxy; expect them to fail.</li>
<li>The only systematic tilt the real data showed was on the put side (index fell in the 2026 stretch). That is one regime, not
an edge, and it was not tested as a rule here.</li>
</ul>
<p class="sub">Files: research/hunt/r223_buying_fresh (PREREG.md, r223data.py, r223sig.py, r223price.py, r223study.py,
test_r223.py, results/). Entry: research/experiments/entries/r223-buying-fresh.yaml. Research only; nothing in the app changes.</p>
</main></body></html>""")
(HERE / "r223.html").write_text("\n".join(h))
print("wrote", HERE / "r223.html")
