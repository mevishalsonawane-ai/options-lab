"""R218 page: the best candidate of each family against Boss's four current strategies, per year at 2x and 1x, with the
pass bar, the walk-forward picks and the data limits. Every number comes from results/search.json, final.json and
compare.json.

    python3 research/hunt/r218_small_account/visual/r218html.py   # -> visual/r218.html

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
FAMS = ("ORB", "MOM", "VWAP", "PDH", "EXIST")
FN = {"ORB": "1 Opening-range breakout", "MOM": "2 First-hour momentum", "VWAP": "3 VWAP (TWAP proxy) reclaim / reject",
      "PDH": "4 Previous-day high / low break", "EXIST": "5 R72 re-cut (NIFTY + SENSEX, 1 lot)"}
CUR = ("R51V3", "R72C", "LIQK75", "R52")
YEARS = ("2021", "2022", "2023", "2024", "2025", "2026")
COND = {"every_year_profit_2x": "Profit every year (2x)", "walk_forward_every_block": "Walk-forward profit every block",
        "ruin_under_10pct": "Ruin chance < 10%", "signflip_p_lt_005": "Sign-flip p < 0.05", "twin_p_lt_005": "Twin p < 0.05",
        "bh_q_lt_010": "BH q < 0.10", "neighbours_profit": "Neighbours profitable", "lookahead_clean": "Look-ahead clean"}


def rs(x):
    if x is None:
        return "-"
    x = round(x)
    s = "-" if x < 0 else ""
    t = str(abs(x))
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
    return "neg" if x is not None and x < 0 else ("pos" if x is not None and x > 0 else "")


def describe(vid: str) -> str:
    fam, p, sk, st, pr, tm = vid.split("|")
    sk = {"ATM": "ATM", "ITM1": "1-ITM", "OWN": "own 1-ITM"}[sk]
    pr = "lock +1,000 -> +500" if pr == "lock" else "target +40%"
    return f"{p.replace(',', ', ')}; {sk}; stop -{st[4:]}%; {pr}; time {tm[1:]} min"


def main():
    s = json.loads((RES / "search.json").read_text())
    f = json.loads((RES / "final.json").read_text())
    c = json.loads((RES / "compare.json").read_text())
    by = {r["id"]: r for r in s["rows"]}
    rows = []                       # (name, detail, all, mc, years, all_1x, kind)
    for fam in FAMS:
        k = f["verdict"][fam]["id"]
        r = f["rows"][k]
        a = dict(r["all"])
        a["net_1x"], a["win_1x"] = r["all_1x"]["net"], r["all_1x"]["win"]
        rows.append((FN[fam], describe(k), a, r["mc"], r["years"], "cand"))
    for sid in CUR:
        r = c["rows"][sid]
        rows.append((r["name"] + " (as built)", "current strategy; " + ("2021-24 exit-only at 1 lot" if sid != "R52" else
                                                                        "Nov 2024 - Nov 2026 only"), r["all"], r["mc"], r["years"], "cur"))
    # ---------------------------------------------------------------- the summary table
    t1 = []
    for name, det, a, mc, _, kind in rows:
        wm = a["worst_month"]
        t1.append(f"<tr class='{kind}'><td class='l'><b>{html.escape(name)}</b><div class='small'>{html.escape(det)}</div></td>"
                  f"<td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td class='{cls(a['net_1x'])}'>{rs(a['net_1x'])}</td><td class='neg'>{rs(a['worst_trade'])}</td>"
                  f"<td class='{cls(wm[1])}'>{rs(wm[1])}<div class='small'>{wm[0]}</div></td><td>{rs(a['max_dd'])}</td>"
                  f"<td class='{'neg' if mc['p_hit_floor'] >= 0.10 else 'pos'}'>{pct(mc['p_hit_floor'])}</td></tr>")
    summary = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th><th>Trades</th><th>Win (2x)</th><th>Net 2x</th>"
               "<th>Net 1x</th><th>Worst trade</th><th>Worst month</th><th>Max DD</th><th>Ruin from Rs 50k</th></tr>"
               + "".join(t1) + "</table></div>")
    # ---------------------------------------------------------------- per year
    t2 = []
    for name, _, _, _, yrs, kind in rows:
        cells = []
        for y in YEARS:
            x = yrs.get(y)
            if not x or not x.get("trades"):
                cells.append("<td class='na'>-</td>")
                continue
            cells.append(f"<td class='{cls(x['net'])} cell'>{rs(x['net'])}<div class='small'>1x {rs(x['net_1x'])} | "
                         f"{x['trades']} tr | win {pct(x['win'])}</div></td>")
        t2.append(f"<tr class='{kind}'><td class='l'><b>{html.escape(name)}</b></td>{''.join(cells)}</tr>")
    peryear = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
               + "</tr>" + "".join(t2) + "</table></div>")
    # ---------------------------------------------------------------- the pass bar
    t3 = []
    for fam in FAMS:
        v = f["verdict"][fam]
        g = by[v["id"]]
        tw = s["finalists"][fam]["twins"]["p"]
        cells = "".join(f"<td class='{'pos' if v['conds'][k] else 'neg'}'>{'pass' if v['conds'][k] else 'fail'}</td>" for k in COND)
        t3.append(f"<tr><td class='l'>{FN[fam]}</td>{cells}<td>{g['p_signflip']} / {tw} / {g['q_bh']}</td>"
                  f"<td class='neg'><b>{'PASS' if v['passed'] else 'FAIL'}</b></td></tr>")
    passbar = ("<div class='wrap'><table class='t'><tr><th class='l'>Family (finalist)</th>"
               + "".join(f"<th>{v}</th>" for v in COND.values()) + "<th>p / twin p / q</th><th>Verdict</th></tr>"
               + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- walk-forward
    t4 = []
    for fam in FAMS:
        w = s["walk_forward"][fam]
        cells = "".join(f"<td class='{cls(w[b]['net'])}'>{rs(w[b]['net'])}<div class='small'>{w[b]['trades']} tr; "
                        f"{html.escape(describe(w[b]['pick']))}</div></td>" for b in ("W1", "W2", "W3"))
        spans = f["rows"][f["verdict"][fam]["id"]]["spans"]
        t4.append(f"<tr><td class='l'>{FN[fam]}</td>{cells}<td class='{cls(spans['H']['net'])}'>{rs(spans['H']['net'])}"
                  f"<div class='small'>{spans['H']['trades']} tr</div></td><td class='{cls(spans['U']['net'])}'>"
                  f"{rs(spans['U']['net'])}<div class='small'>{spans['U']['trades']} tr</div></td></tr>")
    wf = ("<div class='wrap'><table class='t'><tr><th class='l'>Family</th><th>W1 Jul-Sep 2025</th><th>W2 Oct-Dec 2025</th>"
          "<th>W3 Jan-15 May 2026</th><th>Holdout 16 May-13 Nov 2026</th><th>Unseen Aug 2021-Nov 2024</th></tr>"
          + "".join(t4) + "</table></div>")
    # ---------------------------------------------------------------- family counts
    t5 = []
    for fam in FAMS:
        rr = [r for r in s["rows"] if r["fam"] == fam]
        pos = sum(r["all"]["net"] > 0 for r in rr)
        t5.append(f"<tr><td class='l'>{FN[fam]}</td><td>{len(rr)}</td><td>{pos}</td>"
                  f"<td>{min(r['p_signflip'] for r in rr)}</td><td>{min(r['q_bh'] for r in rr)}</td></tr>")
    fams = ("<div class='wrap'><table class='t'><tr><th class='l'>Family</th><th>Variants</th><th>Profitable at 2x (D + W)</th>"
            "<th>Lowest p</th><th>Lowest q</th></tr>" + "".join(t5) + "</table></div>")
    # ---------------------------------------------------------------- bars: total 2x net
    mx = max(abs(r[2]["net"]) for r in rows)
    bars = []
    W, rowh = 640, 26
    for i, (name, _, a, _, _, kind) in enumerate(rows):
        y = 8 + i * rowh
        w = abs(a["net"]) / mx * (W / 2 - 150)
        x = W / 2 + 60 if a["net"] >= 0 else W / 2 + 60 - w
        col = "var(--good)" if a["net"] >= 0 else "var(--bad)"
        bars.append(f"<text class='lab' x='4' y='{y + 13}'>{html.escape(name[:34])}</text><rect x='{x:.1f}' y='{y + 3}' "
                    f"width='{max(w, 1):.1f}' height='14' rx='2' fill='{col}' opacity='{0.95 if kind == 'cand' else 0.55}'/>"
                    f"<text class='ax' x='{(x + w + 4) if a['net'] >= 0 else (x - 4):.1f}' y='{y + 14}' "
                    f"text-anchor='{'start' if a['net'] >= 0 else 'end'}'>{rs(a['net'])}</text>")
    svg = (f"<svg viewBox='0 0 {W} {8 + len(rows) * rowh}' role='img' aria-label='Total net at 2x'>"
           f"<line x1='{W / 2 + 60}' x2='{W / 2 + 60}' y1='0' y2='{8 + len(rows) * rowh}' stroke='var(--grid)'/>"
           + "".join(bars) + "</svg>")
    any_pass = f["any_passed"]
    verdict = ("<p><b>Nothing passed.</b> No candidate in the four new families made money in every calendar year at 2x, none "
               "held up in every walk-forward block, and none has a ruin chance from Rs 50,000 under 10%. The lowest BH q over "
               f"all 272 variants is {min(r['q_bh'] for r in s['rows'])}. The R72 re-cut (family 5) was the only finalist "
               "positive overall and in every walk-forward block, but it lost in every unseen year 2021-24, and its neighbours "
               "lost on the holdout plus unseen years.</p>" if not any_pass else "<p><b>A candidate passed: see the table.</b></p>")
    tiles = "".join(f"<div class='tile'><div class='n'>{FN[fam]}</div><div class='b {cls(f['rows'][f['verdict'][fam]['id']]['all']['net'])}'>"
                    f"{rs(f['rows'][f['verdict'][fam]['id']]['all']['net'])}</div><div class='c'>2x, Aug 2021 - Nov 2026; ruin "
                    f"{pct(f['rows'][f['verdict'][fam]['id']]['mc']['p_hit_floor'])}</div></div>" for fam in FAMS)
    page = PAGE.format(verdict=verdict, tiles=tiles, summary=summary, peryear=peryear, passbar=passbar, wf=wf, fams=fams,
                       svg=svg, read_at=html.escape(f["read_at"]))
    (HERE / "r218.html").write_text(page)
    print("wrote", HERE / "r218.html")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R218 Small Account</title>
<style>
:root {{ color-scheme: light; --surface:#ffffff; --border:#e4e4e0; --text:#191919; --muted:#666666; --grid:#ececea;
  --good:#1f8a4c; --bad:#cc3a3b; --hl:#f4f6fa; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; --surface:#17181a; --border:#33353a;
  --text:#ececec; --muted:#a0a0a0; --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; }} }}
:root[data-theme="dark"] {{ color-scheme: dark; --surface:#17181a; --border:#33353a; --text:#ececec; --muted:#a0a0a0;
  --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; }}
body {{ margin:0; background:var(--surface); color:var(--text); font-family:-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ padding:20px 16px; max-width:1150px; margin:0 auto; box-sizing:border-box; }}
h1 {{ font-size:21px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:30px 0 6px; }}
.sub, li {{ color:var(--muted); font-size:13px; line-height:1.5; }} .sub {{ margin:0 0 10px; }}
.verdict {{ border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:8px; margin:12px 0; }}
.tile {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; }}
.tile .n, .tile .c {{ font-size:12px; color:var(--muted); }} .tile .b {{ font-size:17px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }}
svg {{ width:100%; max-width:760px; height:auto; display:block; }} .lab {{ font-size:11px; fill:var(--text); }} .ax {{ font-size:10px; fill:var(--muted); }}
.wrap {{ overflow-x:auto; }}
table.t {{ border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }}
table.t th, table.t td {{ padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; }}
table.t td {{ white-space:nowrap; }} table.t td.l {{ white-space:normal; min-width:170px; }}
table.t th {{ font-weight:600; color:var(--muted); font-size:11.5px; }} .l {{ text-align:left !important; }}
.small {{ font-size:10.5px; color:var(--muted); font-weight:400; }} tr.cur td {{ background:var(--hl); }}
.neg {{ color:var(--bad); }} .pos {{ color:var(--good); }} .na {{ color:var(--muted); }}
</style>
</head>
<body><main>
<h1>R218: a strategy for a small account</h1>
<p class="sub">Boss, 4 Dec 2026: "Yes, start the search". Pre-registered (PREREG.md) before any number. Every candidate: 1 lot,
NIFTY and SENSEX index options only (SENSEX on BFO), signal on the index, the option bought ATM or 1-ITM, a premium stop and a
time stop plus a lock or a target, square-off 15:15, one position at a time, at most 2 trades a day, a Rs 2,000 daily loss
cap, no trade on the index's expiry day. 2x = R186 SLIP2 (the primary), 1x = SLIP1, dated Zerodha charges, whole lots.
272 variants in one Benjamini-Hochberg pass. Research only: nothing in the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>

<h2>Best candidate per family vs the four current strategies (all years priced)</h2>
<p class="sub">Candidates: 2 Aug 2021 - 13 Nov 2026 (design, walk-forward, holdout and unseen years together). Current
strategies (shaded): as built on 20 Nov 2024 - 13 Nov 2026 (every index, their own gates and lots, from R217), plus
2021-24 as R214 / R217's exit-only versions at 1 lot (R52 has no unseen rows). Ruin = the Monte Carlo chance (10,000 day
resamples, no-trade days kept) that a Rs 50,000 account touches Rs 25,000 at 2x.</p>
{svg}
{summary}

<h2>Per calendar year at 2x (1x below)</h2>
<p class="sub">2021 is August - December only. SENSEX options exist only from 15 May 2023, so 2021 - mid-2023 is NIFTY only.</p>
{peryear}

<h2>The pre-registered pass bar (all required)</h2>
{passbar}

<h2>Walk-forward (the pick made on earlier data only, then scored) and the locked spans</h2>
<p class="sub">Each block's pick is the family's best 2x net on the earlier days (5-trading-day embargo, at least 30 trades).
The holdout and the unseen years are the final finalist's, read once at {read_at} (results/UNSEEN_READ).</p>
{wf}

<h2>How each family did in the search (design + walk-forward, 21 Nov 2024 - 15 May 2026)</h2>
{fams}

<h2>Data limits and caveats</h2>
<ul>
<li>SENSEX options cannot be priced before 15 May 2023 (no data); those days are NIFTY only.</li>
<li>Liquidity 15+5 has no NIFTY or SENSEX signals in any store (it runs on BANKNIFTY, FINNIFTY, MIDCPNIFTY), so it could not
be re-cut under the NIFTY + SENSEX rule; family 5 is R51 and R72 only.</li>
<li>The index has no volume, so family 3's "VWAP" is a time-weighted proxy (running mean of the typical price).</li>
<li>The holdout and 2021-24 were locked for R218's rules but are not virgin data: earlier studies read them for other rules.</li>
<li>Minute data has no bid / ask: the spread is modelled from traded volume (R29); a fast market can fill worse than modelled.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
