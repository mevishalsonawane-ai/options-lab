"""R229 page: the plain-English verdict, the catalogue counts, the top 30 with per-year 2x bars, the top 10's eight tests,
every priced item's best variant, how many variants made money each year, and the comparison rows (R220's best, R228's
best, the four app strategies' R218 rows). Every number comes from results/*.json, all_variants.csv.gz, catalog.json and
the committed R220 / R228 / R218 results.

    python3 research/hunt/r229_luxalgo/visual/r229html.py   # -> visual/r229.html

Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
CAT = HERE.parent / "catalog.json"
HUNT = HERE.parents[1]
R220_TOP = HUNT / "r220_online_backtest" / "results" / "top10.json"
R228_FIN = HUNT / "r228_pause_candle" / "results" / "finalists.json"
R218 = HUNT / "r218_small_account" / "results" / "compare.json"
sys.path.insert(0, str(HUNT / "r220_online_backtest" / "visual"))
from r220html import COND, YEARS, _wm, cls, exit_txt, pct, rs, yearbars  # noqa: E402

CUR = ("R51V3", "R72C", "LIQK75", "R52")


def params(vid):
    return vid.split("|")[1].replace(",", ", ").replace("=", " ")


def esc(x):
    return html.escape(str(x))


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    top = json.loads((RES / "top10.json").read_text())["top"]
    summ = json.loads((RES / "summary.json").read_text())
    wf = json.loads((RES / "walk_forward.json").read_text())
    cat = json.loads(CAT.read_text())
    cnt = cat["meta"]["counts"]
    items = {s["id"]: s for s in cat["items"]}
    df["tgt"] = df.tgt.where(df.tgt.notna(), None)
    base = df[df.kind == "base"].sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).reset_index(drop=True)
    base["rank"] = base.index + 1
    n = len(base)
    # ---------------------------------------------------------------- verdict and tiles
    best = top[0]
    fails = [COND[k] for k, ok in best["conds"].items() if not ok]
    any_pass = summ["any_passed"]
    ev = summ["every_year_2x"]
    verdict = (
        f"<p><b>{'Something passed: see the eight tests below.' if any_pass else 'Nothing passed.'}</b> "
        f"The LuxAlgo Library has {cnt['pages']:,} pages ({cnt['indicators']} indicators and {cnt['concepts']} encyclopedia "
        f"articles). After merging each article into its indicator, {cnt['units']:,} distinct items are left; "
        f"{cnt['with_rule']:,} state a trading rule, {cnt['testable_yes_proxy']} can be tested with our data and "
        f"{summ['items']} were priced at their page defaults with 9 exits: {n:,} variants on NIFTY and SENSEX options, "
        f"Aug 2021 - Nov 2026, 1 lot, at 2x costs. {summ['profitable_2x']:,} variants made money overall at 2x "
        f"({summ['profitable_1x']:,} at 1x); {ev} made money in every one of the six calendar years; "
        f"{summ['q_lt_010']} survived the multiple-testing check (BH q &lt; 0.10; the lowest q is {summ['min_q']:.2f}). "
        f"The best by the pre-registered rank, <b>{esc(best['title'])}</b> ({esc(params(best['id']))}; {exit_txt(best)}), "
        f"made money in {best['years_profit']} of 6 years, {rs(best['net2'])} at 2x over {best['trades']:,} trades, with a "
        f"ruin chance from Rs 50,000 of {pct(best['mc']['p_hit_floor'])}"
        + (f", and failed: {esc(', '.join(fails))}." if fails else ".")
        + (" In plain words: the LuxAlgo indicators, used as their pages say on these two indices with a 1-lot option-buying "
           "account, do not show an edge that survives real costs, every year and the luck checks." if not any_pass else "")
        + "</p>")
    if best["sid"] == "C0509":
        verdict += (
            f"<p><b>One lead, not a pass.</b> Pre-holiday Drift (the encyclopedia's article; buy a CE at 09:30 on the session "
            f"before an exchange holiday, hold to 15:15) is the only item whose luck tests are strong: sign-flip p "
            f"{best['p']:.4f}, twin p {best['twins']['p']:.3f}, ruin {pct(best['mc']['p_hit_floor'])}, every neighbouring exit "
            f"profitable. But it has only {best['trades']} trades in five years, no trade at all in 2021 (each pre-holiday session "
            f"that year was a weekly expiry day, which the account rules skip), no walk-forward pick before 2025 (under 30 "
            f"earlier trades), and after counting all {n:,} variants its q is {best['q']:.2f}. It is a small calendar effect worth "
            f"a forward look, not a strategy that passed.</p>")
    tiles = [("Pages found", f"{cnt['pages']:,}", f"{cnt['indicators']} indicators + {cnt['concepts']} articles"),
             ("Distinct items", f"{cnt['units']:,}", f"{cnt['merged']} pages merged (article into its indicator)"),
             ("With a trading rule", f"{cnt['with_rule']:,}", "the rest are definitions or displays"),
             ("Testable", f"{cnt['testable_yes_proxy']}", f"{cnt['testable'].get('proxy', 0)} of them with a stated proxy"),
             ("Priced", f"{summ['items']}", f"{n:,} variants; {len(cnt['not_priced_cap'])} over the cap"),
             ("New vs already tested", f"{summ['items'] - len(cnt['already_tested_r220'])} / {len(cnt['already_tested_r220'])}",
              "already = same rule as an R219 / R220 strategy"),
             ("Profitable at 2x", f"{summ['profitable_2x']:,}", f"{pct(summ['profitable_2x'] / max(n, 1))} of variants"),
             ("Every year at 2x", f"{ev}", "2021 - 2026, all six"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}")]
    tiles = "".join(f"<div class='tile'><div class='n'>{esc(a)}</div><div class='b'>{b}</div><div class='c'>{esc(c)}</div></div>"
                    for a, b, c in tiles)
    cls_rows = "".join(f"<tr><td class='l'>{esc(k)}</td><td>{v:,}</td></tr>" for k, v in
                       sorted(cnt["by_class"].items(), key=lambda kv: -kv[1]))
    clstab = ("<div class='wrap'><table class='t' style='max-width:420px'><tr><th class='l'>Class (distinct items)</th><th>Items</th></tr>"
              + cls_rows + "</table></div>")
    # ---------------------------------------------------------------- top 30
    t30 = base.head(30)
    mx = max(abs(t30[[f"y_{y}" for y in YEARS]].values).max(), 1)
    rows = []
    for _, r in t30.iterrows():
        s = items[r["sid"]]
        rows.append(f"<tr><td>{r['rank']}</td><td class='l'><b><a href='{esc(s['url'])}' target='_blank' rel='noopener'>"
                    f"{r['sid']} {esc(s['title'])}</a></b><div class='small'>{esc(params(r['id']))}; {exit_txt(r)}"
                    f"{'; ' + s['testable'] if s['testable'] != 'yes' else ''}</div></td><td>{yearbars(r, mx)}</td>"
                    f"<td>{int(r['years_profit'])} / 6</td><td>{int(r['trades']):,}</td><td>{pct(r['win'])}</td>"
                    f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td class='{cls(r['net1'])}'>{rs(r['net1'])}</td>"
                    f"<td class='neg'>{rs(_wm(r['worst_month'])[1])}<div class='small'>{_wm(r['worst_month'])[0]}</div></td>"
                    f"<td>{rs(r['max_dd'])}</td><td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>{pct(r['ruin'])}</td>"
                    f"<td>{r['q']:.2f}</td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Item / variant</th><th>2x net per year "
            "2021 - 2026</th><th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Net 1x</th><th>Worst month</th>"
            "<th>Max DD</th><th>Ruin</th><th>q</th></tr>" + "".join(rows) + "</table></div>")
    # ---------------------------------------------------------------- top 10 eight tests
    t3 = []
    for t in top:
        cells = "".join(f"<td class='{'pos' if t['conds'][k] else 'neg'}'>{'pass' if t['conds'][k] else 'fail'}</td>"
                        for k in COND)
        w = t["walk_forward"]
        wfc = " / ".join(rs(w[str(y)]["net"]) if w[str(y)]["net"] is not None else "none" for y in range(2022, 2027))
        t3.append(f"<tr><td>{t['rank']}</td><td class='l'>{t['sid']} {esc(t['title'])}<div class='small'>"
                  f"{esc(params(t['id']))}; {exit_txt(t)}</div></td>{cells}<td>{t['p']:.4f} / {t['twins']['p']:.3f} / "
                  f"{t['q']:.2f} / {t['q2']:.2f}<div class='small'>WF 2022-26: {wfc}</div></td>"
                  f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b></td></tr>")
    tests = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Top 10 by the rank</th>"
             + "".join(f"<th>{v}</th>" for v in COND.values()) + "<th>p / twin p / q / q2</th><th>Verdict</th></tr>"
             + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- every item's best variant
    bests = base.groupby("sid", sort=False).head(1)
    t4 = []
    for _, r in bests.iterrows():
        s = items[r["sid"]]
        w = wf.get(r["sid"], {})
        r2 = s.get("r219") or {}
        st = f"R220 {r2.get('id')} ({r2.get('match')})" if r2 else "new"
        t4.append(f"<tr><td class='l'><b><a href='{esc(s['url'])}' target='_blank' rel='noopener'>{r['sid']}</a></b> "
                  f"{esc(s['title'])}<div class='small'>{esc(s.get('family', ''))}; {esc(params(r['id']))}; {exit_txt(r)}</div></td>"
                  f"<td class='l'>{esc(s['testable'])}<div class='small'>{esc(st)}</div></td>"
                  f"<td>{int(r['years_profit'])} / 6</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                  f"<td>{pct(r['win'])}</td><td>{int(r['trades']):,}</td>"
                  f"<td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>{pct(r['ruin'])}</td><td>{r['q']:.2f}</td>"
                  f"<td>{'yes' if w.get('all_blocks_profit') else 'no'}</td><td>{r['rank']:,}</td></tr>")
    beststab = ("<div class='wrap'><table class='t'><tr><th class='l'>LuxAlgo item (its best variant by the rank)</th>"
                "<th class='l'>Data / status</th><th>Years +</th><th>Net 2x</th><th>Win</th><th>Trades</th><th>Ruin</th><th>q</th>"
                "<th>WF every block</th><th>Overall rank</th></tr>" + "".join(t4) + "</table></div>")
    # ---------------------------------------------------------------- years
    by, tr = summ["by_year_profitable"], summ["by_year_traded"]
    W, rowh = 640, 28
    bars = []
    for k, y in enumerate(YEARS):
        v = by[y]
        w = v / max(n, 1) * (W - 230)
        yy = 6 + k * rowh
        bars.append(f"<text class='lab' x='4' y='{yy + 15}'>{y}{' (Aug-Dec)' if y == '2021' else (' (to 13 Nov)' if y == '2026' else '')}</text>"
                    f"<rect x='110' y='{yy + 4}' width='{W - 230}' height='16' rx='2' fill='var(--grid)'/>"
                    f"<rect x='110' y='{yy + 4}' width='{max(w, 1):.1f}' height='16' rx='2' fill='var(--good)'/>"
                    f"<text class='ax' x='{W - 112}' y='{yy + 16}'>{v:,} of {n:,} ({pct(v / max(n, 1))}); {tr[y]:,} traded</text>")
    ysvg = f"<svg viewBox='0 0 {W} {12 + len(YEARS) * rowh}' role='img' aria-label='Variants profitable per year'>" + "".join(bars) + "</svg>"
    hist = summ["years_profit_hist"]
    htab = ("<div class='wrap'><table class='t'><tr><th class='l'>Years profitable at 2x (of 6)</th>"
            + "".join(f"<th>{k}</th>" for k in range(7)) + "</tr><tr><td class='l'>Variants</td>"
            + "".join(f"<td>{hist.get(str(k), 0):,}</td>" for k in range(7)) + "</tr></table></div>")
    # ---------------------------------------------------------------- comparison rows
    t5 = []
    b0 = top[0]
    t5.append(_row(f"R229 #1: {b0['sid']} {b0['title']}", f"{params(b0['id'])}; {exit_txt(b0)}", b0, b0["mc"]["p_hit_floor"], ""))
    r220 = json.loads(R220_TOP.read_text())["top"][0]
    t5.append(_row(f"R220 #1: {r220['sid']} {r220['name']}", f"{params(r220['id'])}; {exit_txt(r220)}", r220,
                   r220["mc"]["p_hit_floor"], "cmp"))
    f228 = json.loads(R228_FIN.read_text())["finalists"][0]
    r228 = dict(f228["row"])
    t5.append(_row("R228 #1: Pause Candle", r228["id"], r228, f228["mc"]["p_hit_floor"], "cmp"))
    cmp_ = json.loads(R218.read_text())["rows"]
    for sid in CUR:
        r = cmp_[sid]
        a = r["all"]
        yrs = {y: r["years"].get(y, {}) for y in YEARS}
        cells = "".join(f"<td class='{cls(yrs[y]['net']) if yrs[y].get('trades') else 'na'}'>"
                        f"{rs(yrs[y]['net']) if yrs[y].get('trades') else '-'}</td>" for y in YEARS)
        yp = sum(1 for y in YEARS if yrs[y].get("trades") and yrs[y]["net"] > 0)
        yt = sum(1 for y in YEARS if yrs[y].get("trades"))
        t5.append(f"<tr class='cur'><td class='l'><b>{esc(r['name'])}</b><div class='small'>app strategy, R218 row</div></td>{cells}"
                  f"<td>{yp} / {yt}</td><td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td>{rs(a['max_dd'])}</td><td class='{'pos' if r['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    cur = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
           + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Max DD</th><th>Ruin</th></tr>" + "".join(t5) + "</table></div>")
    la = summ["lookahead_all"]
    page = PAGE.format(verdict=verdict, tiles=tiles, clstab=clstab, lead=lead, tests=tests, beststab=beststab, ysvg=ysvg,
                       htab=htab, cur=cur, n=f"{n:,}", la_c=f"{la['checked']:,}", la_x=la["changed"],
                       items=summ["items"], extra=summ["extra_neighbours"], m2=f"{summ['bh_m_second_pass']:,}")
    (HERE / "r229.html").write_text(page)
    print("wrote", HERE / "r229.html")


def _row(name, sub, r, ruin, kind):
    cells = "".join(f"<td class='{cls(r[f'y_{y}'])}'>{rs(r[f'y_{y}'])}</td>" for y in YEARS)
    return (f"<tr class='{kind}'><td class='l'><b>{esc(name)}</b><div class='small'>{esc(sub)}</div></td>{cells}"
            f"<td>{r['years_profit']} / 6</td><td>{r['trades']:,}</td><td>{pct(r['win'])}</td>"
            f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td>{rs(r['max_dd'])}</td>"
            f"<td class='{'pos' if ruin < 0.10 else 'neg'}'>{pct(ruin)}</td></tr>")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R229 LuxAlgo Library</title>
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
.small {{ font-size:10.5px; color:var(--muted); font-weight:400; }} tr.cur td, tr.cmp td {{ background:var(--hl); }}
.neg {{ color:var(--bad); }} .pos {{ color:var(--good); }} .na {{ color:var(--muted); }}
</style>
</head>
<body><main>
<h1>R229: every LuxAlgo Library strategy and indicator, backtested</h1>
<p class="sub">Boss: "LuxAlgo Library: The Trading &amp; Technical Analysis Encyclopedia - go through each and every strategies
indicator present [there], and find the results from the back test". The link opens luxalgo.com/library. Every page was read and
catalogued (CATALOG.md); each item with a tradable rule we could compute was coded from its page (PREREG.md, committed before any
result), with the signal on the index and the option bought ATM, at the page's default settings on 5-minute bars, with 9 exits
(premium stop -20 / -30 / -40%, target +30 / +60% or none) plus its own index exit: {items} items, {n} variants. Every variant:
NIFTY and SENSEX, 1 lot, Aug 2021 - Nov 2026, one position at a time, at most 2 trades a day, a Rs 2,000 daily loss cap,
square-off 15:15, no expiry-day trade, 2x = R186 SLIP2 costs (the primary) and dated Zerodha charges. Research only: nothing in
the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>
{clstab}

<h2>Leaderboard: the top 30 by the pre-registered rank</h2>
<p class="sub">Rank = years profitable at 2x (of 6), then the BH q value, then 2x net. Bars: 2x net per calendar year, 2021
(Aug - Dec) to 2026 (to 13 Nov), one shared scale; hover a bar for its number. Ruin = the chance a Rs 50,000 account touches
Rs 25,000 (1,000 day resamples here; 10,000 for the top 10). q = Benjamini-Hochberg over all {n} base variants.</p>
{lead}

<h2>The top 10: the eight standard tests (all required to pass)</h2>
<p class="sub">Walk-forward: per item, each year 2022 - 2026 is traded by the exit variant that did best on the years before it
(5-day embargo); every year must make money. Twins: 200 sets of random entries on the same days (random minute in the item's
window, random side, same exits). Neighbours: every variant one step away on one axis (stop, target, bar minutes, the main
parameter) makes money at 2x; the {extra} parameter-neighbour variants were priced for this and added to a second BH pass over
{m2} variants (q2). Look-ahead: entries do not change when the future is scrambled. Survivorship: not applicable (index options).</p>
{tests}

<h2>Every priced item's best variant</h2>
<p class="sub">One row per item: its variant that ranks highest. Status: "new", or the R219 / R220 strategy with the same
(or a near) rule. "proxy" = a stand-in for data we do not hold (VWAP from the index's time-weighted price, volume from the ATM
option's volume).</p>
{beststab}

<h2>How many variants made money in each year (2x)</h2>
{ysvg}
{htab}

<h2>Against R220's best, R228's best and the four app strategies</h2>
<p class="sub">Not like for like. R220 and R228 used the same account, costs and span. The four app strategies' rows are R218's
(compare.json): they trade all five indices with their own gates and lots on Nov 2024 - Nov 2026, and exit-only at 1 lot on
2021 - 24 (R52 has no 2021 - 24 rows).</p>
{cur}

<h2>Data limits and caveats</h2>
<ul>
<li>SENSEX options exist only from 15 May 2023, so 2021 - mid-2023 is NIFTY only.</li>
<li>The index has no volume: VWAP is a time-weighted proxy; volume weights and filters use the ATM option's volume; order-flow,
delta, footprint, breadth and other-symbol tools could not be tested (listed in CATALOG.md as needs_external).</li>
<li>No untouched holdout is left: R218 - R228 read 2021 - 26 for other rules. The guard against luck is that every item is priced
at its page defaults, BH over all variants, and profit in every calendar year.</li>
<li>Each item was coded from its page's description and default settings, not from LuxAlgo's source code; where a page was vague
the reading was fixed in PREREG.md (and repainting tools were made causal: a pivot is known only after its right-hand bars).
Another reading could trade differently.</li>
<li>One setting per item (the page defaults, 5-minute bars), because the library holds more testable items than a 3,000-variant
study allows at two settings each; items over the cap are listed with the reason.</li>
<li>Pre-holiday Drift finds holidays from gaps in the session dates (a missing data day would read as a holiday), and
the account's no-expiry-day rule removes the pre-holiday sessions that were moved expiries (29 of NIFTY's 74).</li>
<li>Found along the way, in R220 (not R229): R220's Parabolic SAR (S042) never starts on SENSEX (its first 5-minute bars hold no
data), so on SENSEX it gave only CE entries and no SAR exit; R220's S042 SENSEX half is invalid. R229's SAR items start at the first
bar with data.</li>
<li>Minute data has no bid / ask: the spread is modelled from traded volume (R29); a fast market can fill worse.</li>
<li>Look-ahead scramble on real data: {la_c} checks over all priced items, {la_x} changed.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
