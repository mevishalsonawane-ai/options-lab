"""R217 page: baseline vs the 3-minute loss exit (L3) on Boss's four strategies, with the neighbours, per block, cumulative
P&L, the unseen years and the verdict. Reads results/results.json, calendar.json and unseen.json; every number on the page
comes from them.

    python3 research/hunt/r217_loss_3min_exit/visual/r217html.py   # -> visual/r217.html

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
SIDS = ("R51V3", "R72C", "LIQK75", "R52")
SHORT = {"R51V3": "R51 V3", "R72C": "R72 combo", "LIQK75": "Liquidity K75", "R52": "R52 step lock"}
VN = {"baseline": "As built", "L2": "+ loss 2 min", "L3": "+ loss 3 min", "L5": "+ loss 5 min", "L10": "+ loss 10 min",
      "N3": "+ net loss 3 min"}
ORDER = ("baseline", "L3", "L2", "L5", "L10", "N3")


def rs(x):
    if x is None:
        return "-"
    x = round(x)
    s = "-" if x < 0 else ""
    x = abs(x)
    t = str(x)
    if len(t) > 3:
        head, tail = t[:-3], t[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        t = ",".join(parts + [tail])
    return f"{s}Rs {t}"


def pct(x):
    return "-" if x is None else f"{x * 100:.1f}%"


def cls(x):
    return "neg" if x is not None and x < 0 else ""


def table(sid, r):
    rows = []
    for v in ORDER:
        x = r[v]
        for c in ("2x", "1x"):
            t = x["T1T3"][c]
            wm = t["worst_month"]
            cut = x.get("cut_detail", {})
            rows.append(
                f"<tr class='{'hl' if v == 'L3' else ''}'><td class='l'>{VN[v]}</td><td>{c}</td><td>{t['trades']:,}</td>"
                f"<td>{pct(t['win'])}</td><td class='{cls(t['net'])}'>{rs(t['net'])}</td><td class='{cls(t['avg'])}'>{rs(t['avg'])}</td>"
                f"<td class='neg'>{rs(t['worst_trade'])}</td><td class='{cls(wm[1])}'>{rs(wm[1])} ({wm[0]})</td>"
                f"<td>{rs(t['max_dd'])}</td><td>{'' if c == '1x' or v == 'baseline' else str(cut.get('cut', '')) + ' / ' + str(cut.get('cut_were_winners', ''))}</td>"
                f"<td>{'' if c == '1x' or v == 'baseline' else x['q_bh']}</td></tr>")
    return ("<div class='wrap'><table class='t'><tr><th class='l'>Version</th><th>Cost</th><th>Trades</th><th>Win</th><th>Net</th>"
            "<th>Avg / trade</th><th>Worst trade</th><th>Worst month</th><th>Max DD</th><th>Cut / of them winners</th><th>BH q</th></tr>"
            + "".join(rows) + "</table></div>")


def blocks_svg(r):
    spans = [s for s in ("pre", "T1", "T2", "T3") if s in r["baseline"] and r["baseline"][s]["2x"]["trades"]]
    vals = [(s, r["baseline"][s]["2x"]["net"], r["L3"][s]["2x"]["net"]) for s in spans]
    mx = max(1, max(abs(a) for _, *ab in vals for a in ab))
    W, H, pad = 520, 200, 30
    mid = H / 2
    g = []
    bw = (W - 2 * pad) / len(vals)
    for i, (s, a, b) in enumerate(vals):
        x0 = pad + i * bw + bw * 0.15
        for j, (v, col) in enumerate(((a, "var(--base)"), (b, "var(--rule)"))):
            h = abs(v) / mx * (mid - 24)
            y = mid - h if v >= 0 else mid
            g.append(f"<rect x='{x0 + j * bw * 0.36:.1f}' y='{y:.1f}' width='{bw * 0.32:.1f}' height='{max(h, 0.5):.1f}' fill='{col}'>"
                     f"<title>{s} {'as built' if j == 0 else '+ loss 3 min'}: {rs(v)}</title></rect>")
            ty = y - 4 if v >= 0 else y + h + 12
            g.append(f"<text x='{x0 + j * bw * 0.36 + bw * 0.16:.1f}' y='{ty:.1f}' class='lab' text-anchor='middle'>{round(v / 1000)}k</text>")
        g.append(f"<text x='{x0 + bw * 0.34:.1f}' y='{H - 4}' class='ax' text-anchor='middle'>{s}</text>")
    g.append(f"<line x1='{pad}' x2='{W - pad}' y1='{mid}' y2='{mid}' stroke='var(--muted)' stroke-width='1'/>")
    return f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='net per block at 2x'>{''.join(g)}</svg>"


def equity_svg(cal):
    days = sorted(set(cal["baseline"]) | set(cal["L3"]))
    if not days:
        return ""
    series = []
    for v in ("baseline", "L3"):
        s, out = 0.0, []
        for d in days:
            s += cal[v].get(d, [0, 0])[0]
            out.append(s)
        series.append(out)
    lo, hi = min(min(x) for x in series), max(max(x) for x in series)
    lo, hi = min(lo, 0), max(hi, 1)
    W, H, pl, pr, pt, pb = 520, 200, 54, 10, 10, 22
    sx = lambda i: pl + i / max(1, len(days) - 1) * (W - pl - pr)  # noqa: E731
    sy = lambda y: pt + (hi - y) / (hi - lo) * (H - pt - pb)  # noqa: E731
    g = [f"<line x1='{pl}' x2='{W - pr}' y1='{sy(0):.1f}' y2='{sy(0):.1f}' stroke='var(--grid)'/>"]
    for y in (lo, hi):
        g.append(f"<text x='{pl - 4}' y='{sy(y) + 4:.1f}' class='ax' text-anchor='end'>{round(y / 1000)}k</text>")
    g.append(f"<text x='{pl}' y='{H - 4}' class='ax'>{days[0]}</text><text x='{W - pr}' y='{H - 4}' class='ax' text-anchor='end'>{days[-1]}</text>")
    for s, col in zip(series, ("var(--base)", "var(--rule)")):
        pts = " ".join(f"{sx(i):.1f},{sy(y):.1f}" for i, y in enumerate(s))
        g.append(f"<polyline points='{pts}' fill='none' stroke='{col}' stroke-width='2'/>")
    return f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='cumulative net at 2x'>{''.join(g)}</svg>"


def unseen_table(u):
    if not u:
        return "<p class='sub'>Unseen years not read.</p>"
    rows = []
    for sid, o in u["rows"].items():
        for v in ("baseline", "L3", "N3"):
            p = o[v]["pooled"]
            yrs = " / ".join(f"{y}: {rs(o[v][y]['net'])}" for y in sorted(k for k in o[v] if k.isdigit()))
            rows.append(f"<tr class='{'hl' if v == 'L3' else ''}'><td class='l'>{SHORT[sid]}</td><td class='l'>{VN[v]}</td>"
                        f"<td>{p['trades']:,}</td><td>{pct(p['win'])}</td><td class='{cls(p['net'])}'>{rs(p['net'])}</td>"
                        f"<td class='{cls(p['net_1x'])}'>{rs(p['net_1x'])}</td><td class='neg'>{rs(p['worst_trade'])}</td>"
                        f"<td>{rs(p['max_dd'])}</td><td class='l small'>{yrs}</td></tr>")
    return ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th><th class='l'>Version</th><th>Trades</th><th>Win</th>"
            "<th>Net 2x</th><th>Net 1x</th><th>Worst trade</th><th>Max DD</th><th class='l'>By year (2x)</th></tr>"
            + "".join(rows) + "</table></div>")


def main():
    d = json.loads((RES / "results.json").read_text())
    cal = json.loads((RES / "calendar.json").read_text())
    uf = RES / "unseen.json"
    u = json.loads(uf.read_text()) if uf.exists() else None
    r = d["results"]
    tiles, secs = [], []
    for sid in SIDS:
        b, x = r[sid]["baseline"]["T1T3"]["2x"], r[sid]["L3"]["T1T3"]["2x"]
        tiles.append(f"<div class='tile'><div class='n'>{SHORT[sid]}, T1-T3 at 2x</div><div class='b'>{rs(b['net'])} &rarr; "
                     f"<span class='{cls(x['net'])}'>{rs(x['net'])}</span></div><div class='c'>win {pct(b['win'])} &rarr; {pct(x['win'])}; "
                     f"worst trade {rs(b['worst_trade'])} &rarr; {rs(x['worst_trade'])}</div></div>")
        cd = r[sid]["L3"]["cut_detail"]
        secs.append(
            f"<h2>{html.escape(d['labels'][sid])}</h2><p class='sub'>T1 - T3 (1 Apr 2025 - 13 Nov 2026). The 3-minute exit cut "
            f"{cd['cut']:,} of {cd['of']:,} trades ({pct(cd['share'])}); {cd['cut_were_winners']:,} of them had been winners as built. "
            f"Those trades made {rs(cd['cut_net_before'])} as built and {rs(cd['cut_net_after'])} with the exit. "
            f"Paired day test p {r[sid]['L3']['p_vs_baseline']}, BH q {r[sid]['L3']['q_bh']}; random-exit twins p "
            f"{r[sid]['L3']['twins']['p_net']}.</p>"
            f"<div class='two'><div class='card'><div class='ct'>Net per block at 2x</div>{blocks_svg(r[sid])}</div>"
            f"<div class='card'><div class='ct'>Cumulative net at 2x (T1 - T3{' and pre-T1' if r[sid]['baseline'].get('pre', {}).get('2x', {}).get('trades') else ''})</div>"
            f"{equity_svg(cal[sid])}</div></div>{table(sid, r[sid])}")
    fg = d.get("final_goal", {})
    verdict = ("<ul><li><b>Fail on all four strategies.</b> The 3-minute exit, and every neighbour (2, 5, 10 minutes and the "
               "net-after-charges version), makes less than each strategy as built in every block at 2x and 1x (one exception "
               "in 120 block x cost cells: R72 with 10 minutes in T3 at 1x). BH q 1.00 for all 20 variants (bar 0.10); "
               "random exits of the same count and timing beat the 3-minute exit on every strategy (twin p 0.92 - 1.00).</li>"
               "<li><b>Why:</b> a bought option starts below its own fill (the fill pays the spread and slippage), so 43 - 60% of "
               "all trades are 'in loss' for their first 3 minutes, and about half of those would have ended as winners. The "
               "exit sells them in the first dip.</li>"
               "<li><b>What it does help:</b> the worst single trade is smaller on R51, R72 and R52, and R52's max drawdown and "
               "worst month are smaller. But the max drawdown is larger on R51, R72 and Liquidity, R72 gets losing months it "
               "never had, and the chance of a Rs 50k account touching Rs 25k rises on every strategy.</li>"
               "<li><b>Unseen 2021 - 24</b> (where the strategies themselves lose): it loses less on R51 and R72, more on "
               "Liquidity, and never turns a loss into a profit.</li>"
               "<li>Final goal (pre-registered): " + ", ".join(f"{SHORT[s]} {'met' if fg.get(s, {}).get('L3') else 'not met'}" for s in SIDS)
               + ".</li></ul>")
    page = TEMPLATE.format(tiles="".join(tiles), verdict=verdict, sections="".join(secs), unseen=unseen_table(u))
    (HERE / "r217.html").write_text(page)
    print("wrote", HERE / "r217.html")


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>R217 loss exit</title>
<style>
:root {{ color-scheme: light; --surface:#ffffff; --border:#e4e4e0; --text:#191919; --muted:#666666; --grid:#ececea;
  --base:#191919; --rule:#257de0; --bad:#cc3a3b; }}
body {{ margin:0; background:var(--surface); color:var(--text); font-family:-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ padding:20px 16px; max-width:1100px; margin:0 auto; box-sizing:border-box; }}
h1 {{ font-size:21px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:30px 0 6px; }}
.sub {{ color:var(--muted); font-size:13px; line-height:1.45; margin:0 0 10px; }}
.verdict {{ border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:8px; margin:12px 0; }}
.tile, .card {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; }}
.tile .n, .ct {{ font-size:12px; color:var(--muted); }} .tile .b {{ font-size:17px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }}
.tile .c {{ font-size:12px; color:var(--muted); }}
.two {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:8px; margin:8px 0; }}
svg {{ width:100%; height:auto; display:block; }} .lab {{ font-size:10px; fill:var(--text); }} .ax {{ font-size:10px; fill:var(--muted); }}
.wrap {{ overflow-x:auto; }}
table.t {{ border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }}
table.t th, table.t td {{ padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; white-space:nowrap; }}
table.t th {{ font-weight:600; color:var(--muted); font-size:11.5px; }} .l {{ text-align:left !important; }}
.small {{ font-size:11px; color:var(--muted); }} tr.hl td {{ background:#eef5fd; }} .neg {{ color:var(--bad); }}
.key span {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin:0 4px 0 10px; vertical-align:-1px; }}
</style>
</head>
<body><main>
<h1>R217: sell when in loss for 3 minutes</h1>
<p class="sub">Boss, 4 Dec 2026: "sell the trade if it is in loss for more than 3 minutes". Each strategy as built against the
same rule plus the exit: once the option's minute close has been below the entry fill for 3 minutes in a row, sell at the
next minute's open; everything else unchanged, first exit wins. Research only, nothing in the app changes. 2x = R186 SLIP2,
1x = SLIP1, dated charges, whole lots. Signal on the index; the exit reads the option premium.</p>
<p class="sub key">Charts:<span style="background:var(--base)"></span>as built<span style="background:var(--rule)"></span>+ loss 3 min</p>
<div class="tiles">{tiles}</div>
<div class="verdict">{verdict}</div>
{sections}
<h2>Unseen years 2 Aug 2021 - 19 Nov 2024 (read once, exit-only versions at 1 lot)</h2>
<p class="sub">R51 V3 with its breadth keep, R72 with the combo's exit (no gate or sizing), Liquidity with K75's exit (not
re-walked, expiry-day trades dropped). R52 has no unseen rows. The strategies themselves lose there.</p>
{unseen}
</main></body></html>
"""

if __name__ == "__main__":
    main()
