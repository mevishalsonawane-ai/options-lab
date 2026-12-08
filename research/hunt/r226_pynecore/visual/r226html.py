"""R226 page: the verdict, every strategy's best variant, the top 20 with per-year 2x bars, the top 10's eight tests, and
the comparison with R220's best and the four app strategies (R218's rows). Every number comes from results/ (all_variants,
per_strategy, top10, summary, walk_forward, slices/) and R218 / R220's committed results.

    python3 -I research/hunt/r226_pynecore/visual/r226html.py   # -> visual/r226.html

Plain-English notes, 7 Dec 2026.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
HUNT = HERE.parents[1]
sys.path.insert(0, str(HUNT / "r220_online_backtest" / "visual"))
import r220html as H  # noqa: E402  (number formats, year bars, the four app strategies' names)

R218 = HUNT / "r218_small_account" / "results" / "compare.json"
R220TOP = HUNT / "r220_online_backtest" / "results" / "top10.json"
YEARS = H.YEARS
COND = H.COND
rs, pct, cls, yearbars, _wm = H.rs, H.pct, H.cls, H.yearbars, H._wm


def name_of(title, stem) -> str:
    """The script's title; scripts without one get a readable name from the file name (strategy_<name>_<TradingView id>)."""
    if isinstance(title, str) and title.strip():
        return title
    m = re.match(r"strategy_(.*)_[A-Za-z0-9]{8}$", str(stem))
    return (m.group(1) if m else str(stem)).replace("_", " ").strip().capitalize()


def exit_txt(r):
    t = "no target" if r["tgt"] is None or r["tgt"] != r["tgt"] else f"target +{int(round(float(r['tgt']) * 100))}%"
    return f"{r['kind']}, {int(r['tf'])}m, {r['sk']}, stop -{int(round(float(r['stop']) * 100))}%, {t}"


def setting_txt(sk, plan):
    m = plan.get("main") if plan else None
    if sk == "s0" or not m:
        return "defaults"
    v = m["lo"] if sk == "s1" else m["hi"]
    return f"{m['title'] or m['name']} {v} (default {m['defval']:g})"


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    per = pd.read_csv(RES / "per_strategy.csv")
    top = json.loads((RES / "top10.json").read_text())["top"]
    tops = json.loads((RES / "top10_strategies.json").read_text())["top"]
    mag = json.loads((RES / "magnifier.json").read_text()) if (RES / "magnifier.json").exists() else {}
    summ = json.loads((RES / "summary.json").read_text())
    plans = json.loads((Path("~/.cache/iraalgo/r226/plan.json").expanduser()).read_text()) \
        if Path("~/.cache/iraalgo/r226/plan.json").expanduser().exists() else {}
    slices = [json.loads(p.read_text()) for p in sorted((RES / "slices").glob("slice_*.json"))]
    cmp_ = json.loads(R218.read_text())["rows"]
    r220 = json.loads(R220TOP.read_text())["top"][0]
    df["tgt"] = df.tgt.where(df.tgt.notna(), None)
    df = df.sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).reset_index(drop=True)
    df["rank"] = df.index + 1
    n = len(df)
    rank_of = dict(zip(df.id, df["rank"]))
    # ---------------------------------------------------------------- verdict
    best = top[0]
    fails = [COND[k] for k, ok in best["conds"].items() if not ok]
    nt = int((~per.testable).sum())
    passed = [t for t in tops if t["passed"]]
    real = [t for t in passed if mag.get(t["id"], {}).get("magnified", {}).get("years_profit") == len(YEARS)]
    pnames = " and ".join(f"<b>{html.escape(name_of(t['title'], t['stem']))}</b>" for t in passed)
    verdict = (
        f"<p><b>{'No winner.' if not real else 'Winner(s): ' + ', '.join(html.escape(name_of(t['title'], t['stem'])) for t in real)}</b> "
        f"All {len(per)} strategies in theonetrade/pynecore-strategies were run, unmodified, through PyneCore on the NIFTY "
        f"and SENSEX index ({summ['testable_strategies']} ran; {nt} could not run on our data), and every long / short "
        f"became an ATM or 1-ITM option buy: {n:,} variants, Aug 2021 - Nov 2026, 1 lot, at 2x costs. "
        f"{summ['profitable_2x']:,} made money overall at 2x ({summ['profitable_1x']:,} at 1x); {summ['every_year_2x']:,} made "
        f"money in every one of the six calendar years; {summ['q_lt_010']} survived the multiple-testing check (BH q &lt; "
        f"0.10), all of them variants of two strategies.</p>"
        + (f"<p>{pnames} passed all eight pre-registered tests on 15-minute bars "
           + "; ".join(f"{html.escape(name_of(t['title'], t['stem']))}: {rs(t['net2'])} at 2x over {t['trades']:,} trades, {pct(t['win'])} won, "
                       f"every year profitable" for t in passed)
           + ". <b>Both are artifacts of how a 15-minute bar is filled.</b> Their profit comes from a tight ATR trailing stop "
           "filled inside the 15-minute bar, where PyneCore (like TradingView without its bar magnifier) must guess whether "
           "the bar's high or low came first. Re-run with the bar magnifier on the real 1-minute index (VoVix's entries are all "
           "identical; Hybrid's partly change, because its entries follow its earlier exits), "
           + "; ".join(f"{html.escape(name_of(t['title'], t['stem']))} makes {rs(mag[t['id']]['magnified']['net2'])} at 2x, "
                       f"{mag[t['id']]['magnified']['years_profit']} of 6 years profitable, {pct(mag[t['id']]['magnified']['win'])} won, "
                       f"ruin {pct(mag[t['id']]['magnified']['ruin'])}" for t in passed if t["id"] in mag)
           + ". So nothing passes once the fills are real.</p>" if passed else "")
        + "<p>In plain words: none of these TradingView strategies, turned into NIFTY / SENSEX option buys, shows an edge "
          "that survives real costs, every year, the luck checks and minute-accurate fills with a 1-lot account.</p>")
    tiles = [("Strategies", f"{len(per)}", f"{summ['testable_strategies']} ran on the index; {summ['traded_strategies']} traded"),
             ("Variants priced", f"{n:,}", "settings x 5/15 min x ATM/1-ITM x 9 exits"),
             ("Profitable at 2x", f"{summ['profitable_2x']:,}", f"{pct(summ['profitable_2x'] / n)} of all"),
             ("Every year at 2x", f"{summ['every_year_2x']:,}", "2021 - 2026, all six"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}"),
             ("Look-ahead clean", f"{summ['lookahead']['clean']} / {summ['lookahead']['checked']}",
              f"{summ['lookahead']['not_checked']} had no entry to check")]
    tiles = "".join(f"<div class='tile'><div class='n'>{html.escape(a)}</div><div class='b'>{b}</div><div class='c'>"
                    f"{html.escape(c)}</div></div>" for a, b, c in tiles)
    # ---------------------------------------------------------------- top 20
    t20 = df.head(20)
    mx = max(abs(t20[[f"y_{y}" for y in YEARS]].values).max(), 1)
    rows = []
    for _, r in t20.iterrows():
        rows.append(f"<tr><td>{r['rank']}</td><td class='l'><b>{html.escape(name_of(r['title'], r['stem']))}</b><div class='small'>"
                    f"{html.escape(setting_txt(r['sk'], plans.get(r['stem'])))}; {html.escape(exit_txt(r))}</div></td>"
                    f"<td>{yearbars(r, mx)}</td><td>{int(r['years_profit'])} / 6</td><td>{int(r['trades']):,}</td>"
                    f"<td>{pct(r['win'])}</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                    f"<td class='{cls(r['net1'])}'>{rs(r['net1'])}</td>"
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
        wfc = " / ".join(rs(w[str(y)]["net"]) if w.get(str(y), {}).get("net") is not None else "none"
                         for y in range(2022, 2027))
        t3.append(f"<tr><td>{t['rank']}</td><td class='l'>{html.escape(name_of(t['title'], t['stem']))}<div class='small'>"
                  f"{html.escape(exit_txt(t))}</div></td>{cells}<td>{t['p']:.4f} / {t['twins']['p']:.3f} / {t['q']:.2f}"
                  f"<div class='small'>WF 2022-26: {wfc}</div></td>"
                  f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b></td></tr>")
    tests = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Top 10 by the rank</th>"
             + "".join(f"<th>{v}</th>" for v in COND.values()) + "<th>p / twin p / q</th><th>Verdict</th></tr>"
             + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- top 10 strategies + minute fills
    t6 = []
    for t in tops:
        mg = mag.get(t["id"], {}).get("magnified")
        mcell = (f"<td class='{cls(mg['net2'])}'>{rs(mg['net2'])}</td><td>{mg['years_profit']} / 6</td><td>{pct(mg['win'])}</td>"
                 f"<td class='{'pos' if mg['ruin'] < 0.10 else 'neg'}'>{pct(mg['ruin'])}</td>") if mg else \
            "<td colspan=4 class='na'>not run</td>"
        fails = [COND[k] for k, ok in t["conds"].items() if not ok]
        t6.append(f"<tr><td>{t['rank']}</td><td class='l'><b>{html.escape(name_of(t['title'], t['stem']))}</b><div class='small'>"
                  f"{html.escape(setting_txt(t['sk'], plans.get(t['stem'])))}; {html.escape(exit_txt(t))}</div></td>"
                  f"<td>{t['years_profit']} / 6</td><td>{t['trades']:,}</td><td>{pct(t['win'])}</td>"
                  f"<td class='{cls(t['net2'])}'>{rs(t['net2'])}</td><td>{t['q']:.3f}</td>"
                  f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b>"
                  f"<div class='small'>{html.escape(', '.join(fails))}</div></td>{mcell}</tr>")
    tstrat = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Strategy (its best variant)</th>"
              "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>q</th><th>Eight tests (15-min fills)</th>"
              "<th>Net 2x, 1-min fills</th><th>Years +</th><th>Win</th><th>Ruin</th></tr>" + "".join(t6) + "</table></div>")
    # ---------------------------------------------------------------- every strategy's best variant
    t4 = []
    per = per.assign(_r=per.best_id.map(rank_of)).sort_values("_r")
    for _, r in per.iterrows():
        if not r["testable"]:
            continue
        b = df.loc[df.id == r["best_id"]].iloc[0]
        chk = r.get("lookahead_checked")                   # 8 Dec review: nothing compared is "not checked", never clean
        chk = 0 if chk is None or pd.isna(chk) else int(chk)
        la = "not checked" if chk == 0 else ("clean" if r["lookahead_clean"] is True or r["lookahead_clean"] == True  # noqa: E712
                                            else "changed" if r["lookahead_clean"] is False or r["lookahead_clean"] == False  # noqa: E712
                                            else "-")
        t4.append(f"<tr><td class='l'><a href='https://www.tradingview.com/script/{html.escape(str(r['tv_id']))}/' "
                  f"rel='noopener' target='_blank'>{html.escape(name_of(r['title'], r['stem']))}</a>"
                  f"{' <span class=small>(volume 0)</span>' if r['uses_volume'] else ''}<div class='small'>"
                  f"{html.escape(setting_txt(b['sk'], plans.get(r['stem'])))}; {html.escape(exit_txt(b))}</div></td>"
                  f"<td>{int(r['best_years_profit'])} / 6</td><td class='{cls(r['best_net2'])}'>{rs(r['best_net2'])}</td>"
                  f"<td>{pct(r['best_win'])}</td><td>{int(r['best_trades']):,}</td>"
                  f"<td class='{'pos' if r['best_ruin'] < 0.10 else 'neg'}'>{pct(r['best_ruin'])}</td><td>{r['best_q']:.2f}</td>"
                  f"<td>{'yes' if r['wf_all_blocks'] else 'no'}</td><td>{la}</td>"
                  f"<td class='{cls(r['pub_NIFTY_15_points'])}'>{_pts(r['pub_NIFTY_15_points'])}</td>"
                  f"<td>{int(r['_r']):,}</td></tr>")
    beststab = ("<div class='wrap tall'><table class='t'><tr><th class='l'>Strategy (its best variant by the rank)</th>"
                "<th>Years +</th><th>Net 2x</th><th>Win</th><th>Trades</th><th>Ruin</th><th>q</th><th>WF every block</th>"
                "<th>Look-ahead</th><th>As published: NIFTY 15m points</th><th>Overall rank</th></tr>"
                + "".join(t4) + "</table></div>")
    # ---------------------------------------------------------------- not testable
    nt_rows = []
    reasons = {}
    for s in slices:
        for x in s.get("not_testable", []):
            reasons[x["stem"]] = x.get("reason", "")
    for _, r in per[~per.testable].iterrows():
        nt_rows.append(f"<tr><td class='l'>{html.escape(name_of(r['title'], r['stem']))}</td><td class='l'>"
                       f"{html.escape(reasons.get(r['stem'], 'every run failed'))}</td></tr>")
    nttab = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th><th class='l'>Why it could not run</th></tr>"
             + "".join(nt_rows) + "</table></div>") if nt_rows else "<p class='sub'>None.</p>"
    # ---------------------------------------------------------------- comparison
    t5 = []
    b = top[0]
    cells = "".join(f"<td class='{cls(b[f'y_{y}'])}'>{rs(b[f'y_{y}'])}</td>" for y in YEARS)
    t5.append(f"<tr><td class='l'><b>R226 #1: {html.escape(name_of(b['title'], b['stem']))}</b><div class='small'>{html.escape(exit_txt(b))}"
              f"</div></td>{cells}<td>{b['years_profit']} / 6</td><td>{b['trades']:,}</td><td>{pct(b['win'])}</td>"
              f"<td class='{cls(b['net2'])}'>{rs(b['net2'])}</td>"
              f"<td class='{'pos' if b['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(b['mc']['p_hit_floor'])}</td></tr>")
    cells = "".join(f"<td class='{cls(r220[f'y_{y}'])}'>{rs(r220[f'y_{y}'])}</td>" for y in YEARS)
    t5.append(f"<tr><td class='l'><b>R220 #1: {r220['sid']} {html.escape(r220['name'])}</b><div class='small'>"
              f"{html.escape(H.params(r220['id']))}; {H.exit_txt(r220)}</div></td>{cells}<td>{r220['years_profit']} / 6</td>"
              f"<td>{r220['trades']:,}</td><td>{pct(r220['win'])}</td><td class='{cls(r220['net2'])}'>{rs(r220['net2'])}</td>"
              f"<td class='{'pos' if r220['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r220['mc']['p_hit_floor'])}</td></tr>")
    for sid in H.CUR:
        r = cmp_[sid]
        a = r["all"]
        yp = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades") and r["years"][y]["net"] > 0)
        yt = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades"))
        cells = "".join(f"<td class='{cls(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else 'na'}'>"
                        f"{rs(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else '-'}</td>" for y in YEARS)
        t5.append(f"<tr class='cur'><td class='l'><b>{html.escape(r['name'])}</b> (app, R218)</td>{cells}<td>{yp} / {yt}</td>"
                  f"<td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td class='{'pos' if r['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    cur = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
           + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Ruin</th></tr>" + "".join(t5) + "</table></div>")
    hist = summ["years_profit_hist"]
    htab = ("<div class='wrap'><table class='t'><tr><th class='l'>Years profitable at 2x (of 6)</th>"
            + "".join(f"<th>{k}</th>" for k in range(7)) + "</tr><tr><td class='l'>Variants</td>"
            + "".join(f"<td>{hist.get(str(k), 0):,}</td>" for k in range(7)) + "</tr></table></div>")
    mc = summ["map_counts"]
    page = PAGE.format(verdict=verdict, tiles=tiles, lead=lead, tests=tests, tstrat=tstrat,
                       la_nc=summ["lookahead"]["not_checked"], beststab=beststab, nttab=nttab, cur=cur,
                       htab=htab, n=f"{n:,}", la_c=summ["lookahead"]["checked"], la_ok=summ["lookahead"]["clean"],
                       la_bad=html.escape(", ".join([name_of(a, b) for a, b in per.loc[per.stem.isin(summ["lookahead"]["not_clean"]), ["title", "stem"]].values]) or "none"),
                       mc_tr=f"{mc['trades']:,}", mc_nt=f"{mc['no_touch']:,}", mc_late=f"{mc['late']:,}",
                       mc_exp=f"{mc['expiry']:,}", mc_no=f"{mc['no_option']:,}",
                       nvol=int(per.uses_volume.sum()))
    (HERE / "r226.html").write_text(page)
    print("wrote", HERE / "r226.html")


def _pts(x):
    return "-" if x is None or x != x else f"{x:+,.0f}"


PAGE = H.PAGE.split("<body>")[0].replace("<title>R220 Online Strategies</title>", "<title>R226 PyneCore Strategies</title>") \
    .replace("</style>", ".tall {{ max-height:720px; overflow-y:auto; }}\n</style>") + """<body><main>
<h1>R226: every PyneCore strategy, as NIFTY / SENSEX option buys</h1>
<p class="sub">Boss: "test each and every strategies from https://github.com/theonetrade/pynecore-strategies.git, use multiple
agents to test it, for data fetch it from [the Drive folder]". The repository holds 449 TradingView community strategies
compiled to PyneCore (384 bit-exact and 65 verified against TradingView by PyneSys). Each was run unmodified through PyneCore
6.12.1 on the NIFTY and SENSEX index (5- and 15-minute bars from the Drive lake's 1-minute index), at its published defaults
and at x0.5 / x2 of its main length input. Every long became a CE buy and every short a PE buy (ATM or 1-ITM), priced on the
real option minutes with R220's simulator and R218's account rules: 1 lot, one position at a time, at most 2 trades a day, a
Rs 2,000 daily loss cap, no entry after 14:30 or on expiry day, square-off 15:15, premium stop -20 / -30 / -40% and target
+30 / +60% / none, plus the strategy's own same-day exit. 2x = R186 SLIP2 costs (primary), dated Zerodha charges. Four agents
ran a quarter of the list each. PREREG.md was committed before any result. Research only: nothing in the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>

<h2>The top 10 strategies: eight tests, then the same trades with minute-accurate fills</h2>
<p class="sub">The pre-registered top 10 (below) are ten variants of one strategy, so the same eight tests were also run on the
best variant of each of the ten best strategies (Amendment E). The last four columns re-run each strategy in PyneCore with its
bar magnifier on the 1-minute index (chart still 15 or 5 minutes): every intrabar stop, trail and target is filled minute by
minute instead of from a guessed high / low order, then priced exactly as before. Added after the results, as a fidelity
check of the fills, not a new gate chosen to fail anything.</p>
{tstrat}

<h2>Leaderboard: the top 20 by the pre-registered rank</h2>
<p class="sub">These are 15-minute / 5-minute fills; see the section above for what minute fills do to the top two.</p>
<p class="sub">Rank = years profitable at 2x (of 6), then the BH q value, then 2x net. Bars: 2x net per calendar year, 2021
(Aug - Dec) to 2026 (to 13 Nov), one shared scale; hover a bar for its number. Ruin = the chance a Rs 50,000 account touches
Rs 25,000. q = Benjamini-Hochberg over all {n} variants.</p>
{lead}

<h2>The top 10: the eight standard tests (all required to pass)</h2>
<p class="sub">Walk-forward: per strategy, each year 2022 - 2026 is traded by its variant that did best on the years before
(5-day embargo, 30+ trades); every year must make money. Twins: 200 sets of random entries on the same days (random minute
09:15 - 14:30, random side, same strike rule and exits). Neighbours: every grid point one step away (setting, timeframe,
strike, stop, target) makes money at 2x. Look-ahead: entries before a cut do not change when every minute after it is
scrambled (two cuts at the defaults and two at the variant's own setting). Survivorship: not applicable (two indices; every
script in the clone was run, none dropped).</p>
{tests}

<h2>Every strategy's best variant</h2>
<p class="sub">One row per strategy that ran, sorted by the overall rank of its best variant. "As published" is PyneCore's own
result on the NIFTY index at 15 minutes and defaults (index points with the author's sizing and costs): context only, not
a test (the scripts were verified on BTC/USDT, not on an Indian index). "volume 0" marks scripts that read volume, which the
index does not have.</p>
{beststab}

<h2>Strategies that could not run on this data</h2>
{nttab}

<h2>Years profitable</h2>
{htab}

<h2>Against R220's best and the four app strategies (R218's rows)</h2>
<p class="sub">R220 = the online Indian option-buying strategies (same account rules and span). The app rows come from R218
(compare.json) and are not like for like: those strategies trade all five indices with their own gates and lots on
Nov 2024 - Nov 2026, and are exit-only at 1 lot on 2021 - 24 (R52 has no 2021 - 24 rows).</p>
{cur}

<h2>Data limits and caveats</h2>
<ul>
<li>Data: Boss's IraAlgo data lake on Google Drive (the folder given): NIFTY / SENSEX 1-minute index and weekly option minutes
(ATM -10..+10), 2 Aug 2021 - 13 Nov 2026. SENSEX options exist only from 15 May 2023, so 2021 - mid-2023 is NIFTY only.</li>
<li>Instrument mismatch: the scripts were verified on Gate.io BTC/USDT, a 24-hour market with volume. Here they run on a
6-hour-15-minute index session with no volume: {nvol} scripts read volume and see 0.</li>
<li>Only the scripts' entries, sides and same-day exits are used; their own sizing, pyramiding, overnight holding and costs
are replaced by 1 lot of an option, intraday, with real charges. A strategy whose edge lives in overnight holds cannot show it.</li>
<li>Mapping counts over every run: {mc_tr} PyneCore trades on option days; {mc_nt} had a fill price the minutes never touched
(dropped), {mc_late} decided after 14:30, {mc_exp} on expiry days, {mc_no} with no option minutes at the strike.</li>
<li>No untouched holdout is left: R218 - R222 read 2021 - 26 for other rules. The guard against luck is that every variant is
reported, BH over all {n}, and profit in every calendar year and walk-forward block.</li>
<li>Look-ahead scramble: {la_c} strategies had entries before a cut to compare, {la_ok} clean; changed: {la_bad};
{la_nc} had no entry to check (most never trade) and count as not checked.</li>
<li>Intrabar fills: on 5- and 15-minute bars PyneCore must guess whether a bar's high or low came first. Tight trailing stops
and targets filled inside a bar can look far better than the minutes allow (the top two strategies lost money once filled
minute by minute). Every 5 / 15-minute number on this page carries that optimism; only the section above re-checks it.</li>
<li>Minute data has no bid / ask: the spread is modelled from traded volume (R29); a fast market can fill worse.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
