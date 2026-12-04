"""R221 page: the verdict, the top 20 by the pre-registered rank with per-year 2x bars, each family's best with the eight
tests, and comparison rows (R220's best single strategies and the four current app strategies from R218). Every number
comes from results/all_variants.csv.gz, tested.json, summary.json, walk_forward.json, R220's top10.json and R218's
compare.json. Helpers and the page style are R220's (r220html).

    python3 research/hunt/r221_combinations/visual/r221html.py   # -> visual/r221.html

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
R220V = HERE.parents[1] / "r220_online_backtest" / "visual"
sys.path.insert(0, str(R220V))
import r220html as H  # noqa: E402

R220TOP = HERE.parents[1] / "r220_online_backtest" / "results" / "top10.json"
R218 = H.R218
YEARS = H.YEARS
FAMS = {"A-raw": "A vote (raw count)", "A-bal": "A vote (one per category)", "B": "B category consensus",
        "C-port": "C walk-forward top-N portfolio", "C-vote": "C walk-forward top-N vote", "D": "D learned (walk-forward)",
        "E": "E uncorrelated portfolio"}
rs, pct, cls = H.rs, H.pct, H.cls


def yearbars(r, mx):
    return H.yearbars(r, mx)


def desc(r):
    s = json.loads(r["setting"]) if isinstance(r["setting"], str) else r["setting"]
    f = r["fam"]
    if f == "A-raw":
        t = f"at least {s['k']} of 104 strategies agree within {s['w']} min, at most {s['m']} against"
    elif f == "A-bal":
        t = f"at least {s['k']} of 15 categories agree within {s['w']} min, none against"
    elif f == "B":
        t = f"{s['rule']} of trend / oscillator / level groups (a group needs {s['g']}+), window {s['w']} min"
    elif f == "C-port":
        t = f"top {s['N']} R220 variants (chosen on earlier years) traded together"
    elif f == "C-vote":
        t = f"top {s['N']} R220 variants vote: {s['k']}+ agree within {s['w']} min"
    elif f == "D":
        t = ("logistic regression" if s["model"] == "logit" else "gradient boosting") + " on all signals"
    else:
        t = f"up to {s['N']} R220 variants with daily P&L correlation at most {s['cap']}"
    if f not in ("C-port", "E"):
        tg = "no target" if r["tgt"] is None or r["tgt"] != r["tgt"] else f"target +{int(round(float(r['tgt']) * 100))}%"
        t += f"; stop -{int(round(float(r['stop']) * 100))}%, {tg}"
    else:
        t += "; each member keeps its own R220 exits"
    return t


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    df["tgt"] = df.tgt.where(df.tgt.notna(), None)
    summ = json.loads((RES / "summary.json").read_text())
    T = json.loads((RES / "tested.json").read_text())
    tested = {r["id"]: r for r in T["rows"]}
    wf = json.loads((RES / "walk_forward.json").read_text())
    r220 = json.loads(R220TOP.read_text())["top"]
    cmp_ = json.loads(R218.read_text())["rows"]
    n = len(df)
    best = {f: tested[i] for f, i in T["best_per_family"].items()}
    top1 = tested[T["top10"][0]]
    fails = [H.COND[k] for k, ok in top1["tests"]["conds"].items() if not ok]
    verdict = (
        f"<p><b>{'Something passed: see the tests below.' if summ['any_passed'] else 'Nothing passed.'}</b> "
        f"{n} combinations of R220's strategies were priced on NIFTY and SENSEX options, 1 lot, at 2x costs, under R218's "
        f"account rules. {summ['profitable_2x']} made money overall at 2x ({summ['profitable_1x']} at 1x); "
        f"{summ['every_year_2x']} made money in every eligible calendar year at 2x; {summ['q_lt_010']} survived the "
        f"multiple-testing check (BH q &lt; 0.10; the lowest q is {summ['min_q']:.2f}). The best by the pre-registered "
        f"rank, <b>{html.escape(FAMS[top1['fam']])}</b> ({html.escape(desc(top1))}), made money in {top1['years_profit']} of "
        f"{top1['years_elig']} years, {rs(top1['net2'])} at 2x over {top1['trades']:,} trades, ruin chance "
        f"{pct((top1['tests']['mc'] or {}).get('p_hit_floor'))}"
        + (f", and failed: {html.escape(', '.join(fails))}." if fails else ".")
        + " In plain words: putting the online strategies together - by voting, by requiring different kinds of signal to "
          "agree, by picking the past winners year by year, by a learned model, or by mixing unrelated ones - does not "
          "give an edge that survives real costs every year and the luck checks.</p>")
    tiles = [("Combinations priced", f"{n}", "5 families, one BH pass"),
             ("Profitable at 2x", f"{summ['profitable_2x']}", f"{pct(summ['profitable_2x'] / n)} of all"),
             ("Every year at 2x", f"{summ['every_year_2x']}", "A, B: 2021-26; C, D, E: 2022-26"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}"),
             ("Ruin < 10%", f"{summ['ruin_lt_010']}", f"of which {int(((df.ruin < 0.10) & (df.net2 > 0)).sum())} profitable"),
             ("No trade at all", f"{summ['zero_trade_variants']}", "rules that never fired")]
    tiles = "".join(f"<div class='tile'><div class='n'>{html.escape(a)}</div><div class='b'>{b}</div><div class='c'>"
                    f"{html.escape(c)}</div></div>" for a, b, c in tiles)
    # ------------------------------------------------------------------- leaderboard
    d20 = df.sort_values("rank").head(20)
    mx = max(1.0, float(d20[[f"y_{y}" for y in YEARS]].abs().max().max()))
    rows = []
    for _, r in d20.iterrows():
        a, b = H._wm(r["worst_month"])
        rows.append(f"<tr><td>{int(r['rank'])}</td><td class='l'><b>{html.escape(FAMS[r['fam']])}</b><div class='small'>"
                    f"{html.escape(desc(r))}</div></td><td>{yearbars(r, mx)}</td><td>{int(r['years_profit'])} / "
                    f"{int(r['years_elig'])}</td><td>{int(r['trades']):,}</td><td>{pct(r['win'])}</td>"
                    f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td class='{cls(r['net1'])}'>{rs(r['net1'])}</td>"
                    f"<td>{a} <span class='{cls(b)}'>{rs(b)}</span></td><td>{rs(r['max_dd'])}</td><td>{pct(r['ruin'])}</td>"
                    f"<td>{r['q']:.2f}</td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Combination</th><th>2x net per year</th>"
            "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Net 1x</th><th>Worst month</th><th>Max DD</th>"
            "<th>Ruin</th><th>q</th></tr>" + "".join(rows) + "</table></div>")
    # ------------------------------------------------------------------- best per family + tests
    t2 = []
    for f in FAMS:
        r = best[f]
        t = r["tests"]
        c = t["conds"]
        a, b = (r["worst_month"] if isinstance(r["worst_month"], (list, tuple)) else ("-", None))
        cells = "".join(f"<td class='{'pos' if ok else 'neg'}'>{'pass' if ok else 'fail'}</td>" for ok in c.values())
        t2.append(f"<tr><td class='l'><b>{html.escape(FAMS[f])}</b><div class='small'>{html.escape(desc(r))}</div></td>"
                  f"<td>{r['years_profit']} / {r['years_elig']}</td><td>{r['trades']:,}</td><td>{pct(r['win'])}</td>"
                  f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td>{a} <span class='{cls(b)}'>{rs(b)}</span></td>"
                  f"<td>{rs(r['max_dd'])}</td><td>{pct((t['mc'] or {}).get('p_hit_floor'))}</td><td>{r['p']:.3f}</td>"
                  f"<td>{t['twins'].get('p', 1.0):.3f}</td><td>{r['q']:.2f}</td>{cells}</tr>")
    fam = ("<div class='wrap'><table class='t'><tr><th class='l'>Family best</th><th>Years +</th><th>Trades</th><th>Win</th>"
           "<th>Net 2x</th><th>Worst month</th><th>Max DD</th><th>Ruin (10k)</th><th>Sign-flip p</th><th>Twin p</th><th>q</th>"
           + "".join(f"<th>{html.escape(v)}</th>" for v in H.COND.values()) + "</tr>" + "".join(t2) + "</table></div>")
    # ------------------------------------------------------------------- walk-forward detail
    wrows = []
    for f, w in wf["fixed_families"].items():
        cells = "".join(f"<td class='{cls(w[str(Y)]['net'])}'>{rs(w[str(Y)]['net'])}</td>" for Y in range(2022, 2027))
        wrows.append(f"<tr><td class='l'>{html.escape(FAMS[f])}: the best variant before each year, traded on it</td>{cells}"
                     f"<td>{'yes' if w['all_blocks_profit'] else 'no'}</td></tr>")
    for f in ("C-port", "C-vote", "D", "E"):
        r = best[f]
        cells = "".join(f"<td class='{cls(r[f'y_{Y}'])}'>{rs(r[f'y_{Y}'])}</td>" for Y in range(2022, 2027))
        ok = all(r[f"y_{Y}"] > 0 for Y in range(2022, 2027))
        wrows.append(f"<tr><td class='l'>{html.escape(FAMS[f])} best ({html.escape(desc(r))})</td>{cells}"
                     f"<td>{'yes' if ok else 'no'}</td></tr>")
    wft = ("<div class='wrap'><table class='t'><tr><th class='l'>Walk-forward (2x)</th>"
           + "".join(f"<th>{Y}</th>" for Y in range(2022, 2027)) + "<th>Every block +</th></tr>" + "".join(wrows)
           + "</table></div>")
    # ------------------------------------------------------------------- comparisons
    t5 = []
    for r in r220[:5]:
        cells = "".join(f"<td class='{cls(r[f'y_{y}'])}'>{rs(r[f'y_{y}'])}</td>" for y in YEARS)
        t5.append(f"<tr><td class='l'><b>R220 #{r['rank']}: {r['sid']} {html.escape(r['name'])}</b><div class='small'>"
                  f"{html.escape(H.params(r['id']))}; {H.exit_txt(r)}</div></td>{cells}<td>{r['years_profit']} / 6</td>"
                  f"<td>{r['trades']:,}</td><td>{pct(r['win'])}</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                  f"<td>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    for sid in H.CUR:
        r = cmp_[sid]
        a = r["all"]
        yp = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades") and r["years"][y]["net"] > 0)
        yt = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades"))
        cells = "".join(f"<td class='{cls(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else 'na'}'>"
                        f"{rs(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else '-'}</td>" for y in YEARS)
        t5.append(f"<tr class='cur'><td class='l'><b>App: {html.escape(r['name'])}</b> (R218 row)</td>{cells}<td>{yp} / {yt}"
                  f"</td><td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    r = top1
    cells = "".join(f"<td class='{cls(r[f'y_{y}']) if r[f'n_{y}'] else 'na'}'>{rs(r[f'y_{y}']) if r[f'n_{y}'] else '-'}</td>"
                    for y in YEARS)
    t5.insert(0, f"<tr><td class='l'><b>R221 #1: {html.escape(FAMS[r['fam']])}</b><div class='small'>{html.escape(desc(r))}"
                 f"</div></td>{cells}<td>{r['years_profit']} / {r['years_elig']}</td><td>{r['trades']:,}</td>"
                 f"<td>{pct(r['win'])}</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                 f"<td>{pct((r['tests']['mc'] or {}).get('p_hit_floor'))}</td></tr>")
    cur = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
           + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Ruin</th></tr>" + "".join(t5) + "</table></div>")
    la = summ["lookahead"]["pool"]
    le = summ["lookahead"].get("pool_every_day", {})
    raw = (f"Compared on every day instead (the raw check), {le.get('changed', 0)} of {le.get('checked', 0)} changed: all "
           f"S105 (volume breakout) on SENSEX days with no options, where its rule asks whether the day has any ATM volume "
           f"at all (a whole-day read); on such days nothing can trade, so the trades are not affected." if le.get("changed")
           else "")
    style = H.PAGE[H.PAGE.index("<style>"):H.PAGE.index("</style>") + 8].replace("{{", "{").replace("}}", "}")
    page = PAGE.format(verdict=verdict, tiles=tiles, lead=lead, fam=fam, wft=wft, cur=cur, n=n, la_c=la["checked"],
                       la_x=la["changed"], lf_c=la.get("features_checked", 0), lf_x=la.get("features_changed", 0),
                       raw=raw).replace("@STYLE@", style)
    (HERE / "r221.html").write_text(page)
    print("wrote", HERE / "r221.html")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R221 Strategy Combinations</title>
@STYLE@
</head>
<body><main>
<h1>R221: the online strategies, combined</h1>
<p class="sub">Boss: "Now try combination of all strategies togather". R220 tested 109 online option-buying strategies one by one
and none passed. R221 combines them five ways, all pre-registered (PREREG.md, committed before any result): A, enter when many
strategies agree (a raw count, or one vote per category); B, require trend, oscillator and level / price-action signals to agree;
C, each year pick the best R220 variants on the earlier years only and trade them together or as a vote; D, a logistic
regression and a small gradient-boosting model trained on earlier years on all the strategies' signals; E, a mix of variants
whose daily results moved apart on earlier years. {n} variants in all, one Benjamini-Hochberg pass. Every variant: NIFTY and
SENSEX options bought ATM on an index signal, 1 lot, one position at a time, at most 2 trades a day, a Rs 2,000 daily loss cap,
square-off 15:15, no expiry-day trade, 2x = R186 SLIP2 costs and dated Zerodha charges. Research only: nothing in the app
changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>

<h2>Leaderboard: the top 20 by the pre-registered rank</h2>
<p class="sub">Rank = share of eligible years profitable at 2x (A, B: 6 years 2021 - 2026; C, D, E trade only 2022 - 2026, the
walk-forward years), then BH q, then 2x net. Bars: 2x net per calendar year 2021 - 2026 on one shared scale (hover for the
number). Ruin = the chance a Rs 50,000 account touches Rs 25,000 (1,000 resamples here).</p>
{lead}

<h2>Best of each family, with the eight standard tests</h2>
<p class="sub">Every condition must pass. Ruin with 10,000 resamples. Twins: 200 sets of random entries on the same days and
index (random minute 09:20 - 14:30, random side, ATM, the same premium exits). Neighbours: every grid point one step away makes
money at 2x. Look-ahead: on real data, {la_c} scrambled checks of every A / B rule's entries changed {la_x}; {lf_c} checks of
family D's features changed {lf_x}; C and E select only on rows before each cut (asserted, and tested with a planted test-block
profit). {raw} Survivorship: not applicable (index options). Paper / forward: only if something passes.</p>
{fam}

<h2>Walk-forward, year by year</h2>
{wft}

<h2>Against R220's best single strategies and the four current app strategies</h2>
<p class="sub">R220 rows: its top 5 by the same kind of rank (single strategies, whole span). App rows from R218 (compare.json),
not like for like: they trade all five indices with their own gates and lots on Nov 2024 - Nov 2026 and are exit-only at 1
lot on 2021 - 24.</p>
{cur}

<h2>Data limits and caveats</h2>
<ul>
<li>No untouched holdout: R218 and R220 read the whole 2021 - 2026 span, and R220's results were known when this was designed.
A and B use each strategy's first listed setting (not R220's best) to avoid using those results; C, D and E choose only on
earlier years (walk-forward), which is the main defence.</li>
<li>SENSEX options exist only from 15 May 2023, so 2021 - mid-2023 is NIFTY only; SENSEX chain OI is patchy (640 days).</li>
<li>Many strategies take one entry a day, so votes are sparse; strict rules (high k) trade rarely or never. All are counted.</li>
<li>C and E select on R220's standalone per-trade records, then trade the chosen variants together under one account walk.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
