"""R230 page: the verdict, the network against its baselines, the top 30 with per-year 2x bars, the top 10's tests, and
R229's best single item, R220's best and the app strategies for comparison. Every number comes from results/*.json,
all_variants.csv.gz and the committed R229 / R220 / R218 results.

    python3 research/hunt/r230_lux_nn/visual/r230html.py   # -> visual/r230.html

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
HUNT = HERE.parents[1]
sys.path.insert(0, str(HUNT / "r220_online_backtest" / "visual"))
sys.path.insert(0, str(HUNT / "r229_luxalgo" / "visual"))
from r220html import YEARS, _wm, cls, exit_txt, pct, rs, yearbars  # noqa: E402
from r229html import PAGE as _P229, _row  # noqa: E402,F401

COND = {"every_oos_year_profit_2x": "Profit every year 2022-26 (2x)", "costs_1x_2x_positive": "Net 1x and 2x > 0",
        "walk_forward_every_block": "Walk-forward pick every block", "ruin_under_10pct": "Ruin < 10%",
        "signflip_p_lt_005": "Sign-flip p < 0.05", "twin_p_lt_005": "Twin p < 0.05", "bh_q_lt_010": "BH q < 0.10",
        "neighbours_profit": "Neighbours profitable", "lookahead_clean": "Look-ahead clean"}
NAMES = {"mlp64": "Neural network (64)", "mlp128x64": "Neural network (128-64)", "logreg": "Linear (logistic)",
         "vote": "Plain vote (sum of all)"}
OOS = ("2022", "2023", "2024", "2025", "2026")


def esc(x):
    return html.escape(str(x))


def label(r):
    return f"{NAMES[r['model']]}, {int(r['h'])}-min target, top {int(round((1 - float(r['qthr'])) * 100))}% calls"


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    top = json.loads((RES / "top10.json").read_text())["top"]
    s = json.loads((RES / "summary.json").read_text())
    df["tgt"] = df.tgt.where(df.tgt.notna(), None)
    df = df.sort_values(["years_profit_oos", "q", "net2"], ascending=[False, True, False]).reset_index(drop=True)
    df["rank"] = df.index + 1
    n = len(df)
    b = top[0]
    fails = [COND[k] for k, ok in b["conds"].items() if not ok]
    nn = df[df.model.isin(["mlp64", "mlp128x64"])]
    verdict = (
        f"<p><b>{'Something passed: see the tests below.' if s['any_passed'] else 'Nothing passed.'}</b> All "
        f"{s['items']} LuxAlgo items from R229 were fed together into a neural network (and, to check whether the network "
        f"adds anything, into a linear model and a plain vote). Each model was trained only on years before the year it "
        f"traded (walk-forward 2022 - 2026). Of the {n} variants, {s['profitable_2x']} made money at 2x over 2022 - 2026 "
        f"({int((nn.net2 > 0).sum())} of the {len(nn)} neural-network ones); {s['every_oos_year_2x']} made money in every "
        f"year; {s['q_lt_010']} survived the multiple-testing check (lowest q {s['min_q']:.2f}). The best by the "
        f"pre-registered rank, <b>{esc(label(b))}</b> ({exit_txt(b)}), made {rs(b['net2'])} at 2x over {b['trades']:,} "
        f"trades, money in {b['years_profit_oos']} of 5 years, ruin {pct(b['mc']['p_hit_floor'])}"
        + (f", and failed: {esc(', '.join(fails))}." if fails else ".")
        + (" In plain words: putting all the indicators together in a network does not find an edge that the single "
           "indicators lacked; on unseen years it does not beat the costs reliably." if not s["any_passed"] else "")
        + "</p>")
    tiles = [("Inputs", f"{s['items']}", "R229 items + time of day + index"),
             ("Variants", f"{n}", "3 models + vote x 2 targets x 3 thresholds x 9 exits"),
             ("Profitable at 2x", f"{s['profitable_2x']}", "2022 - 2026, unseen by each model"),
             ("Every year 2022-26", f"{s['every_oos_year_2x']}", "at 2x"),
             ("BH q < 0.10", f"{s['q_lt_010']}", f"lowest q {s['min_q']:.2f}"),
             ("Look-ahead", f"{s['lookahead']['changed']} changed", f"of {s['lookahead']['checked']:,} item checks")]
    tiles = "".join(f"<div class='tile'><div class='n'>{esc(a)}</div><div class='b'>{v}</div><div class='c'>{esc(c)}</div></div>"
                    for a, v, c in tiles)
    # ---------------------------------------------------------------- model comparison
    mrows = []
    for m in ("mlp128x64", "mlp64", "logreg", "vote"):
        for h in (15, 30):
            g = df[(df.model == m) & (df.h == h)]
            bb = g.iloc[0]
            mrows.append(f"<tr><td class='l'><b>{esc(NAMES[m])}</b>, {h}-min target</td><td>{int((g.net2 > 0).sum())} / {len(g)}</td>"
                         f"<td class='{cls(g.net2.median())}'>{rs(g.net2.median())}</td><td class='{cls(bb.net2)}'>{rs(bb.net2)}</td>"
                         f"<td>{int(bb.years_profit_oos)} / 5</td><td>{int(bb.trades):,}</td><td>{pct(bb.win)}</td>"
                         f"<td class='{'pos' if bb.ruin < 0.10 else 'neg'}'>{pct(bb.ruin)}</td></tr>")
    mtab = ("<div class='wrap'><table class='t'><tr><th class='l'>Model</th><th>Variants profitable</th><th>Median 2x net</th>"
            "<th>Best 2x net</th><th>Its years +</th><th>Trades</th><th>Win</th><th>Ruin</th></tr>" + "".join(mrows) + "</table></div>")
    hit = json.loads((RES / "direction_hit_posthoc.json").read_text())
    hrow = "".join(f"<tr><td class='l'>{esc(NAMES[k.split('_h')[0]])}, {k.split('_h')[1].split('_')[0]}-min, top "
                   f"{int(round((1 - float(k.split('_q')[1])) * 100))}% calls</td><td>{v[0]:,}</td><td>{pct(v[1])}</td></tr>"
                   for k, v in hit.items())
    mtab += ("<p class='sub'>Post-hoc description (not a test, computed after the run): how often each model's calls on the "
             "unseen years got the index's direction right over its horizon. A coin is 50%.</p><div class='wrap'><table class='t' "
             "style='max-width:560px'><tr><th class='l'>Model, calls</th><th>Calls</th><th>Direction right</th></tr>" + hrow +
             "</table></div>")
    # ---------------------------------------------------------------- top 30
    t30 = df.head(30)
    mx = max(abs(t30[[f"y_{y}" for y in YEARS]].values).max(), 1)
    rows = []
    for _, r in t30.iterrows():
        rows.append(f"<tr><td>{r['rank']}</td><td class='l'><b>{esc(label(r))}</b><div class='small'>{exit_txt(r)}</div></td>"
                    f"<td>{yearbars(r, mx)}</td><td>{int(r['years_profit_oos'])} / 5</td><td>{int(r['trades']):,}</td>"
                    f"<td>{pct(r['win'])}</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td class='{cls(r['net1'])}'>{rs(r['net1'])}</td>"
                    f"<td class='neg'>{rs(_wm(r['worst_month'])[1])}<div class='small'>{_wm(r['worst_month'])[0]}</div></td>"
                    f"<td>{rs(r['max_dd'])}</td><td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>{pct(r['ruin'])}</td><td>{r['q']:.2f}</td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Model / variant</th><th>2x net per year 2021 - 2026</th>"
            "<th>Years + (2022-26)</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Net 1x</th><th>Worst month</th><th>Max DD</th>"
            "<th>Ruin</th><th>q</th></tr>" + "".join(rows) + "</table></div>")
    # ---------------------------------------------------------------- top 10 tests
    t3 = []
    for t in top:
        cells = "".join(f"<td class='{'pos' if t['conds'][k] else 'neg'}'>{'pass' if t['conds'][k] else 'fail'}</td>" for k in COND)
        w = t["walk_forward"]
        wfc = " / ".join(rs(w[str(y)]["net"]) if w.get(str(y), {}).get("net") is not None else "none" for y in range(2023, 2027))
        t3.append(f"<tr><td>{t['rank']}</td><td class='l'>{esc(label(t))}<div class='small'>{exit_txt(t)}</div></td>{cells}"
                  f"<td>{t['p']:.4f} / {t['twins']['p']:.3f} / {t['q']:.2f}<div class='small'>WF 2023-26: {wfc}</div></td>"
                  f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b></td></tr>")
    tests = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Top 10 by the rank</th>"
             + "".join(f"<th>{v}</th>" for v in COND.values()) + "<th>p / twin p / q</th><th>Verdict</th></tr>" + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- comparison
    t5 = [_row(f"R230 #1: {label(b)}", exit_txt(b), dict(b, years_profit=b["years_profit_oos"]), b["mc"]["p_hit_floor"], "")]
    r229 = json.loads((HUNT / "r229_luxalgo/results/top10.json").read_text())["top"][0]
    t5.append(_row(f"R229 #1 (one item alone): {r229['title']}", f"{exit_txt(r229)}; all six years", r229, r229["mc"]["p_hit_floor"], "cmp"))
    r220 = json.loads((HUNT / "r220_online_backtest/results/top10.json").read_text())["top"][0]
    t5.append(_row(f"R220 #1: {r220['name']}", exit_txt(r220), r220, r220["mc"]["p_hit_floor"], "cmp"))
    cmp_ = json.loads((HUNT / "r218_small_account/results/compare.json").read_text())["rows"]
    for sid in ("R51V3", "R72C", "LIQK75", "R52"):
        r = cmp_[sid]
        a = r["all"]
        yrs = {y: r["years"].get(y, {}) for y in YEARS}
        cells = "".join(f"<td class='{cls(yrs[y]['net']) if yrs[y].get('trades') else 'na'}'>{rs(yrs[y]['net']) if yrs[y].get('trades') else '-'}</td>"
                        for y in YEARS)
        yp = sum(1 for y in YEARS if yrs[y].get("trades") and yrs[y]["net"] > 0)
        yt = sum(1 for y in YEARS if yrs[y].get("trades"))
        t5.append(f"<tr class='cur'><td class='l'><b>{esc(r['name'])}</b><div class='small'>app strategy, R218 row</div></td>{cells}"
                  f"<td>{yp} / {yt}</td><td>{a['trades']:,}</td><td>{pct(a['win'])}</td><td class='{cls(a['net'])}'>{rs(a['net'])}</td>"
                  f"<td>{rs(a['max_dd'])}</td><td class='{'pos' if r['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    cur = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
           + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Max DD</th><th>Ruin</th></tr>" + "".join(t5) + "</table></div>")
    style = _P229[_P229.index("<style>"):_P229.index("</style>") + 8]
    page = (f"<!doctype html>\n<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>R230 Indicator Network</title>{style.replace('{{', '{').replace('}}', '}')}</head><body><main>"
            "<h1>R230: all LuxAlgo indicators together in a neural network</h1>"
            "<p class='sub'>Boss: \"Try combination of all at once, add all indicator togather in neuro network, find the best results\". "
            f"Inputs: the latest signal of each of R229's {s['items']} LuxAlgo items (signed up / down, fading over 15 minutes), at "
            "every 5-minute bar from 09:30 to 14:30. Target: the index's direction 15 or 30 minutes ahead. Each year 2022 - 2026 is "
            "traded by models trained only on the years before it. The model's strongest calls (top 10 / 5 / 2% of its training "
            "calls) buy an ATM CE or PE, priced like R229: NIFTY and SENSEX, 1 lot, max 2 trades a day, Rs 2,000 daily loss cap, "
            "square-off 15:15, premium stop -20 / -30 / -40% and target +30 / +60% / none, plus a time exit at the horizon, 2x costs. "
            "Research only: nothing in the app changes.</p>"
            f"<div class='verdict'>{verdict}</div><div class='tiles'>{tiles}</div>"
            "<h2>Does the network add anything? Each model's variants</h2><p class='sub'>The plain vote and the linear model are "
            "the baselines: a network that only matched them would add nothing.</p>" + mtab +
            "<h2>Leaderboard: the top 30 by the pre-registered rank</h2><p class='sub'>Rank = years profitable at 2x in 2022 - 2026 "
            "(of 5), then BH q, then 2x net. 2021 is training only (no trades). q = Benjamini-Hochberg over all "
            f"{n} variants.</p>" + lead +
            "<h2>The top 10: the eight standard tests</h2><p class='sub'>Walk-forward pick: each year 2023 - 2026 traded by the "
            "variant best on the earlier unseen years. Twins: 200 sets of random entries on the same days. Neighbours: every "
            "variant one step away (model size, target, threshold, stop, target %) makes money at 2x. Look-ahead: every item's "
            "input unchanged when the future is scrambled.</p>" + tests +
            "<h2>Against R229's best single item, R220's best and the app strategies</h2><p class='sub'>Not like for like: "
            "R229 / R220 traded all six years with no learning; the app rows are R218's.</p>" + cur +
            "<h2>Data limits and caveats</h2><ul><li>SENSEX options only from 15 May 2023; the index has no volume (R229's proxies).</li>"
            "<li>The items' inputs are R229's codings of the LuxAlgo pages (page defaults); 201 testable items R229 did not price "
            "are not inputs.</li><li>The design came after R229's results were known; each model is blind to its test year, "
            "but no holdout is left untouched by earlier studies.</li><li>One network family (small multilayer perceptrons, 3 "
            "seeds averaged); a different network or more inputs could differ.</li></ul></main></body></html>")
    (HERE / "r230.html").write_text(page)
    print("wrote", HERE / "r230.html")


if __name__ == "__main__":
    main()
