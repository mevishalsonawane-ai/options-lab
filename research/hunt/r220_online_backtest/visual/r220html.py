"""R220 page: the verdict, the top 30 with per-year bars, the top 10's eight tests, every strategy's best variant, how
many variants made money each year, and the four current strategies' R218 rows. Every number comes from
results/all_variants.csv.gz, top10.json, summary.json, walk_forward.json and R218's compare.json.

    python3 research/hunt/r220_online_backtest/visual/r220html.py   # -> visual/r220.html

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
CAT = HERE.parents[1] / "r219_online_strategies" / "catalog.json"
R218 = HERE.parents[1] / "r218_small_account" / "results" / "compare.json"
YEARS = ("2021", "2022", "2023", "2024", "2025", "2026")
CUR = ("R51V3", "R72C", "LIQK75", "R52")
COND = {"every_year_profit_2x": "Profit every year (2x)", "costs_1x_2x_positive": "Net 1x and 2x > 0",
        "walk_forward_every_block": "Walk-forward every block", "ruin_under_10pct": "Ruin < 10%",
        "signflip_p_lt_005": "Sign-flip p < 0.05", "twin_p_lt_005": "Twin p < 0.05", "bh_q_lt_010": "BH q < 0.10",
        "neighbours_profit": "Neighbours profitable", "lookahead_clean": "Look-ahead clean"}


def rs(x):
    if x is None or x != x:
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


def pct(x, d=1):
    return "-" if x is None or x != x else f"{x * 100:.{d}f}%"


def cls(x):
    return "neg" if x is not None and x == x and x < 0 else ("pos" if x is not None and x == x and x > 0 else "")


def exit_txt(r):
    t = "no target" if r["tgt"] != r["tgt"] or r["tgt"] is None else f"target +{int(round(float(r['tgt']) * 100))}%"
    return f"stop -{int(round(float(r['stop']) * 100))}%, {t}"


def params(vid):
    return vid.split("|")[1].replace(",", ", ").replace("=", " ")


def yearbars(r, mx):
    """Six small bars (2021 - 2026), green up / red down, on a shared scale."""
    W, H = 132, 30
    out = [f"<svg class='yb' viewBox='0 0 {W} {H}' role='img' aria-label='2x net per year'>",
           f"<line x1='0' x2='{W}' y1='{H / 2}' y2='{H / 2}' stroke='var(--grid)'/>"]
    for k, y in enumerate(YEARS):
        v = float(r[f"y_{y}"])
        h = min(abs(v) / mx, 1) * (H / 2 - 1) if mx else 0
        x = 2 + k * 22
        yy = H / 2 - h if v >= 0 else H / 2
        col = "var(--good)" if v > 0 else ("var(--bad)" if v < 0 else "var(--muted)")
        out.append(f"<rect x='{x}' y='{yy:.1f}' width='16' height='{max(h, 0.8):.1f}' fill='{col}'><title>{y}: {rs(v)} "
                   f"({int(r[f'n_{y}'])} trades)</title></rect>")
    out.append("</svg>")
    return "".join(out)


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    top = json.loads((RES / "top10.json").read_text())["top"]
    summ = json.loads((RES / "summary.json").read_text())
    wf = json.loads((RES / "walk_forward.json").read_text())
    cat = {s["id"]: s for s in json.loads(CAT.read_text())["strategies"]}
    cmp_ = json.loads(R218.read_text())["rows"]
    df["tgt"] = df.tgt.where(df.tgt.notna(), None)
    df = df.sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).reset_index(drop=True)
    df["rank"] = df.index + 1
    n = len(df)
    # ---------------------------------------------------------------- verdict and tiles
    best = top[0]
    fails = [COND[k] for k, ok in best["conds"].items() if not ok]
    any_pass = summ["any_passed"]
    ev = summ["every_year_2x"]
    verdict = (
        f"<p><b>{'Something passed: see the eight tests below.' if any_pass else 'Nothing passed.'}</b> "
        f"All {n:,} variants of the {summ['strategies']} testable online strategies were priced on NIFTY and SENSEX options, "
        f"Aug 2021 - Nov 2026, 1 lot, at 2x costs. {summ['profitable_2x']:,} made money overall at 2x "
        f"({summ['profitable_1x']:,} at 1x); {ev} made money in every one of the six calendar years at 2x; "
        f"{summ['q_lt_010']} survived the multiple-testing check (BH q &lt; 0.10; the lowest q is {summ['min_q']:.2f}). "
        f"The best by the pre-registered rank, <b>{html.escape(best['name'])}</b> ({html.escape(params(best['id']))}; "
        f"{exit_txt(best)}), made money in {best['years_profit']} of 6 years, {rs(best['net2'])} at 2x over "
        f"{best['trades']:,} trades, with a ruin chance from Rs 50,000 of {pct(best['mc']['p_hit_floor'])}"
        + (f", and failed: {html.escape(', '.join(fails))}." if fails else ".")
        + " In plain words: the strategies that are popular online do not show an edge that survives real costs, every year "
          "and luck checks on these two indices with a 1-lot account.</p>")
    tiles = [("Variants priced", f"{n:,}", f"{summ['strategies']} strategies; 4 not testable"),
             ("Profitable at 2x", f"{summ['profitable_2x']:,}", f"{pct(summ['profitable_2x'] / n)} of all"),
             ("Every year at 2x", f"{ev}", "2021 - 2026, all six"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}"),
             ("Ruin < 10%", f"{summ['ruin_lt_010']}",
              f"Rs 50k to Rs 25k; {int(((df.ruin < 0.10) & (df.trades >= 100)).sum())} of them with 100+ trades, "
              f"{int(((df.ruin < 0.10) & (df.net2 > 0)).sum())} profitable")]
    tiles = "".join(f"<div class='tile'><div class='n'>{html.escape(a)}</div><div class='b'>{b}</div><div class='c'>"
                    f"{html.escape(c)}</div></div>"
                    for a, b, c in tiles)
    # ---------------------------------------------------------------- top 30
    t30 = df.head(30)
    mx = max(abs(t30[[f"y_{y}" for y in YEARS]].values).max(), 1)
    rows = []
    for _, r in t30.iterrows():
        rows.append(f"<tr><td>{r['rank']}</td><td class='l'><b>{r['sid']} {html.escape(r['name'])}</b><div class='small'>"
                    f"{html.escape(params(r['id']))}; {exit_txt(r)}</div></td><td>{yearbars(r, mx)}</td>"
                    f"<td>{int(r['years_profit'])} / 6</td><td>{int(r['trades']):,}</td><td>{pct(r['win'])}</td>"
                    f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td class='{cls(r['net1'])}'>{rs(r['net1'])}</td>"
                    f"<td class='neg'>{rs(_wm(r['worst_month'])[1])}<div class='small'>{_wm(r['worst_month'])[0]}</div></td>"
                    f"<td>{rs(r['max_dd'])}</td><td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>{pct(r['ruin'])}</td>"
                    f"<td>{r['q']:.2f}</td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Strategy / variant</th><th>2x net per year "
            "2021 - 2026</th><th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Net 1x</th><th>Worst month</th>"
            "<th>Max DD</th><th>Ruin</th><th>q</th></tr>" + "".join(rows) + "</table></div>")
    # ---------------------------------------------------------------- top 10 eight tests
    t3 = []
    for t in top:
        cells = "".join(f"<td class='{'pos' if t['conds'][k] else 'neg'}'>{'pass' if t['conds'][k] else 'fail'}</td>"
                        for k in COND)
        w = t["walk_forward"]
        wfc = " / ".join(rs(w[str(y)]["net"]) if w[str(y)]["net"] is not None else "none" for y in range(2022, 2027))
        t3.append(f"<tr><td>{t['rank']}</td><td class='l'>{t['sid']} {html.escape(t['name'])}<div class='small'>"
                  f"{html.escape(params(t['id']))}; {exit_txt(t)}</div></td>{cells}<td>{t['p']:.4f} / {t['twins']['p']:.3f} / "
                  f"{t['q']:.2f}<div class='small'>WF 2022-26: {wfc}</div></td>"
                  f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b></td></tr>")
    tests = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Top 10 by the rank</th>"
             + "".join(f"<th>{v}</th>" for v in COND.values()) + "<th>p / twin p / q</th><th>Verdict</th></tr>"
             + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- every strategy's best variant
    bests = df.groupby("sid", sort=False).head(1)
    t4 = []
    for _, r in bests.iterrows():
        s = cat[r["sid"]]
        u = s["source_urls"][0] if s["source_urls"] else ""
        dom = urlparse(u).netloc.replace("www.", "") if u else "-"
        more = f" +{len(s['source_urls']) - 1}" if len(s["source_urls"]) > 1 else ""
        w = wf.get(r["sid"], {})
        t4.append(f"<tr><td class='l'><b>{r['sid']}</b> {html.escape(r['name'])}<div class='small'>"
                  f"{html.escape(params(r['id']))}; {exit_txt(r)}</div></td>"
                  f"<td class='l'><a href='{html.escape(u)}' rel='noopener' target='_blank'>{html.escape(dom)}</a>{more}"
                  f"<div class='small'>{s['testable_with_our_data']}</div></td>"
                  f"<td>{int(r['years_profit'])} / 6</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                  f"<td>{pct(r['win'])}</td><td>{int(r['trades']):,}</td>"
                  f"<td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>{pct(r['ruin'])}</td><td>{r['q']:.2f}</td>"
                  f"<td>{'yes' if w.get('all_blocks_profit') else 'no'}</td><td>{r['rank']:,}</td></tr>")
    beststab = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy (its best variant by the rank)</th>"
                "<th class='l'>Source</th><th>Years +</th><th>Net 2x</th><th>Win</th><th>Trades</th><th>Ruin</th><th>q</th>"
                "<th>WF every block</th><th>Overall rank</th></tr>" + "".join(t4) + "</table></div>")
    # ---------------------------------------------------------------- years
    by = summ["by_year_profitable"]
    tr = summ["by_year_traded"]
    W, rowh = 640, 28
    bars = []
    for k, y in enumerate(YEARS):
        v = by[y]
        w = v / n * (W - 230)
        yy = 6 + k * rowh
        bars.append(f"<text class='lab' x='4' y='{yy + 15}'>{y}{' (Aug-Dec)' if y == '2021' else (' (to 13 Nov)' if y == '2026' else '')}</text>"
                    f"<rect x='110' y='{yy + 4}' width='{W - 230}' height='16' rx='2' fill='var(--grid)'/>"
                    f"<rect x='110' y='{yy + 4}' width='{max(w, 1):.1f}' height='16' rx='2' fill='var(--good)'/>"
                    f"<text class='ax' x='{W - 112}' y='{yy + 16}'>{v:,} of {n:,} ({pct(v / n)}); {tr[y]:,} traded</text>")
    ysvg = f"<svg viewBox='0 0 {W} {12 + len(YEARS) * rowh}' role='img' aria-label='Variants profitable per year'>" + "".join(bars) + "</svg>"
    hist = summ["years_profit_hist"]
    htab = ("<div class='wrap'><table class='t'><tr><th class='l'>Years profitable at 2x (of 6)</th>"
            + "".join(f"<th>{k}</th>" for k in range(7)) + "</tr><tr><td class='l'>Variants</td>"
            + "".join(f"<td>{hist.get(str(k), 0):,}</td>" for k in range(7)) + "</tr></table></div>")
    # ---------------------------------------------------------------- the four current strategies (R218)
    t5 = []
    for sid in CUR:
        r = cmp_[sid]
        a = r["all"]
        yp = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades") and r["years"][y]["net"] > 0)
        yt = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades"))
        cells = "".join(f"<td class='{cls(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else 'na'}'>"
                        f"{rs(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else '-'}</td>" for y in YEARS)
        t5.append(f"<tr class='cur'><td class='l'><b>{html.escape(r['name'])}</b></td>{cells}<td>{yp} / {yt}</td>"
                  f"<td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td class='{'pos' if r['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    b = top[0]
    cells = "".join(f"<td class='{cls(b[f'y_{y}'])}'>{rs(b[f'y_{y}'])}</td>" for y in YEARS)
    t5.insert(0, f"<tr><td class='l'><b>R220 #1: {b['sid']} {html.escape(b['name'])}</b><div class='small'>"
                 f"{html.escape(params(b['id']))}; {exit_txt(b)}</div></td>{cells}<td>{b['years_profit']} / 6</td>"
                 f"<td>{b['trades']:,}</td><td>{pct(b['win'])}</td><td class='{cls(b['net2'])}'>{rs(b['net2'])}</td>"
                 f"<td class='{'pos' if b['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(b['mc']['p_hit_floor'])}</td></tr>")
    cur = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
           + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Ruin</th></tr>" + "".join(t5) + "</table></div>")
    la = summ["lookahead_all"]
    page = PAGE.format(verdict=verdict, tiles=tiles, lead=lead, tests=tests, beststab=beststab, ysvg=ysvg, htab=htab,
                       cur=cur, n=f"{n:,}", la_c=f"{la['checked']:,}", la_x=la["changed"])
    (HERE / "r220.html").write_text(page)
    print("wrote", HERE / "r220.html")


def _wm(w):
    if not isinstance(w, str) or ":" not in w:
        return "-", None
    a, b = w.split(":")
    return a, float(b)


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R220 Online Strategies</title>
<style>
:root {{ color-scheme: light; --surface:#ffffff; --border:#e4e4e0; --text:#191919; --muted:#666666; --grid:#ececea;
  --good:#1f8a4c; --bad:#cc3a3b; --hl:#f4f6fa; --link:#2a5db0; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; --surface:#17181a; --border:#33353a;
  --text:#ececec; --muted:#a0a0a0; --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; --link:#8ab4f8; }} }}
:root[data-theme="dark"] {{ color-scheme: dark; --surface:#17181a; --border:#33353a; --text:#ececec; --muted:#a0a0a0;
  --grid:#2a2c30; --good:#4cc27e; --bad:#f07070; --hl:#20232a; --link:#8ab4f8; }}
body {{ margin:0; background:var(--surface); color:var(--text); font-family:-apple-system,"Segoe UI",Roboto,sans-serif; }}
main {{ padding:20px 16px; max-width:1200px; margin:0 auto; box-sizing:border-box; }}
h1 {{ font-size:21px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:30px 0 6px; }}
a {{ color:var(--link); }}
.sub, li {{ color:var(--muted); font-size:13px; line-height:1.5; }} .sub {{ margin:0 0 10px; }}
.verdict {{ border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin:12px 0; }}
.tile {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; }}
.tile .n, .tile .c {{ font-size:12px; color:var(--muted); }} .tile .b {{ font-size:19px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }}
svg {{ width:100%; max-width:760px; height:auto; display:block; }} svg.yb {{ width:132px; max-width:none; }}
.lab {{ font-size:11px; fill:var(--text); }} .ax {{ font-size:10px; fill:var(--muted); }}
.wrap {{ overflow-x:auto; }}
table.t {{ border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }}
table.t th, table.t td {{ padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; }}
table.t td {{ white-space:nowrap; }} table.t td.l {{ white-space:normal; min-width:200px; }}
table.t th {{ font-weight:600; color:var(--muted); font-size:11.5px; }} .l {{ text-align:left !important; }}
.small {{ font-size:10.5px; color:var(--muted); font-weight:400; }} tr.cur td {{ background:var(--hl); }}
.neg {{ color:var(--bad); }} .pos {{ color:var(--good); }} .na {{ color:var(--muted); }}
</style>
</head>
<body><main>
<h1>R220: every online Indian option-buying strategy, backtested</h1>
<p class="sub">Boss: "find all indian options buying strategies online, and test each and every strategies, with multiple
parameters changes also". R219 catalogued 113 strategies from Indian broker blogs, AlgoTest / Tradetron, TradingView and
courses; 109 could be tested. Each was coded from its catalogue rule (PREREG.md, committed before any result), with the signal
on the index and the option bought ATM, and run on its grid with 9 exits (premium stop -20 / -30 / -40%, target +30 / +60% or
none) plus its own index exit: {n} variants. Every variant: NIFTY and SENSEX, 1 lot, Aug 2021 - Nov 2026, one position at a
time, at most 2 trades a day, a Rs 2,000 daily loss cap, square-off 15:15, no expiry-day trade (except the expiry families),
2x = R186 SLIP2 costs (the primary) and dated Zerodha charges. Research only: nothing in the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>

<h2>Leaderboard: the top 30 by the pre-registered rank</h2>
<p class="sub">Rank = years profitable at 2x (of 6), then the BH q value, then 2x net. Bars: 2x net per calendar year, 2021
(Aug - Dec) to 2026 (to 13 Nov), one shared scale; hover a bar for its number. Ruin = the chance a Rs 50,000 account touches
Rs 25,000 (1,000 day resamples here; 10,000 for the top 10 below). q = Benjamini-Hochberg over all {n} variants.</p>
{lead}

<h2>The top 10: the eight standard tests (all required to pass)</h2>
<p class="sub">Walk-forward: per strategy, each year 2022 - 2026 is traded by the variant that did best on the years before it
(5-day embargo); every year must make money. Twins: 200 sets of random entries on the same days (random minute in the
strategy's window, random side, same exits). Neighbours: every grid point one step away makes money at 2x. Look-ahead: the
strategy's entries do not change when the future is scrambled. Survivorship: not applicable (index options).</p>
{tests}

<h2>Every strategy's best variant</h2>
<p class="sub">One row per strategy: its variant that ranks highest. Source = the first page R219 found it on (+ how many
more); "proxy" = a stand-in for data we do not hold (VWAP from the index's time-weighted price, OI / VIX from the Dhan lake,
the open gap for GIFT Nifty).</p>
{beststab}

<h2>How many variants made money in each year (2x)</h2>
{ysvg}
{htab}

<h2>Against the four current app strategies (R218's rows)</h2>
<p class="sub">From R218 (compare.json), not like for like: the current strategies trade all five indices with their own gates
and lots on Nov 2024 - Nov 2026, and are exit-only at 1 lot on 2021 - 24 (R52 has no 2021 - 24 rows).</p>
{cur}

<h2>Data limits and caveats</h2>
<ul>
<li>SENSEX options exist only from 15 May 2023, so 2021 - mid-2023 is NIFTY only. SENSEX OI in the lake is zero before 2024 and
patchy in 2024 (640 days with OI), so the OI strategies (S092 - S096) are mostly NIFTY.</li>
<li>No untouched holdout is left: R218 and earlier studies read 2021 - 26 for other rules. The guard against luck is that every
grid point is reported, BH over all {n} variants, and profit in every calendar year.</li>
<li>The index has no volume: "VWAP" is a time-weighted proxy of the typical price. GIFT Nifty is replaced by the index's own
open gap. Volume filters use the ATM option's volume.</li>
<li>Exceptions (pre-registered): S009 / S010 may enter after 14:30; S096 and S101 - S103 trade only expiry days (square-off
15:05, entries to 14:30); S104 (BTST) is held overnight to the next day's 10:00.</li>
<li>Vague online wording ("strong candle", "at support") was turned into a fixed rule in PREREG.md; another reading of the
same idea could trade differently.</li>
<li>Minute data has no bid / ask: the spread is modelled from traded volume (R29); a fast market can fill worse.</li>
<li>Look-ahead scramble on real data: {la_c} checks over all 109 strategies, {la_x} changed.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
