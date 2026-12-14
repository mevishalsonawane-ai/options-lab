"""R231 page: when the LuxAlgo items win or lose (the pattern by condition and year), what the learned filters did on the
years they never saw, the closest candidates with their tests, and where the money goes (costs). Every number comes from
results/*.json and items_filtered.csv.gz.

    python3 research/hunt/r231_lux_regimes/visual/r231html.py   # -> visual/r231.html

Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
HUNT = HERE.parents[1]
sys.path.insert(0, str(HUNT / "r220_online_backtest" / "visual"))
sys.path.insert(0, str(HUNT / "r229_luxalgo" / "visual"))
from r220html import pct, rs  # noqa: E402
from r229html import PAGE as _P229  # noqa: E402

NAMES = dict(vix="India VIX at entry", vix_chg="VIX change vs yesterday", gap_al="Opening gap, in the trade's direction",
             move_al="Index move since the open, in the trade's direction", trend_al="Index vs its 20-day mean, in the trade's direction",
             prev_rng="Yesterday's range (high - low)", rng_sofar="Today's range so far vs the 10-day average",
             tod="Minutes after 09:15", dte="Sessions to the weekly expiry")
COND = {"every_test_period_profit_2x": "Profit every test period", "costs_1x_2x_positive": "1x and 2x > 0",
        "ruin_under_10pct": "Ruin < 10%", "signflip_p_lt_005": "Sign-flip p < 0.05", "twin_p_lt_005": "Twin p < 0.05",
        "bh_q_lt_010": "BH q < 0.10", "neighbours_profit": "Neighbours profitable", "lookahead_clean": "Look-ahead clean",
        "walk_forward_filter_frozen": "Filter learned before the test"}
YRS = ("2021", "2022", "2023", "2024", "2025", "2026")


def esc(x):
    return html.escape(str(x))


def fmt(f, x):
    if x is None:
        return ""
    if f in ("tod", "dte"):
        return f"{x:.0f}"
    if f == "vix":
        return f"{x:.1f}"
    return f"{x * 100:+.2f}%"


def bars(f, v):
    """One row per quintile bucket: mean return per trade (2x, all years) as a bar, then six per-year dots."""
    b = {k: x for k, x in v["buckets"].items() if k != "-1"}
    mx = max(max(abs(x["ret"]) for x in b.values()), 0.005)
    W, rh = 640, 24
    out = [f"<svg viewBox='0 0 {W} {len(b) * rh + 22}' role='img' aria-label='{esc(NAMES[f])}'>"]
    out.append(f"<text class='ax' x='250' y='12'>mean return per trade (all years)</text><text class='ax' x='437' y='12'>by year 2021 - 26</text>")
    zero = 330
    for n, (k, x) in enumerate(sorted(b.items(), key=lambda kv: int(kv[0]))):
        y = 18 + n * rh
        lab = f"{fmt(f, x['lo']) or 'lowest'} to {fmt(f, x['hi']) or 'highest'}"
        w = abs(x["ret"]) / mx * 100
        col = "var(--good)" if x["ret"] > 0 else "var(--bad)"
        xx = zero if x["ret"] >= 0 else zero - w
        out.append(f"<text class='lab' x='4' y='{y + 14}'>{esc(lab)}</text>"
                   f"<line x1='{zero}' x2='{zero}' y1='{y}' y2='{y + rh - 4}' stroke='var(--grid)'/>"
                   f"<rect x='{xx:.1f}' y='{y + 4}' width='{max(w, 1):.1f}' height='{rh - 10}' fill='{col}'><title>{x['ret'] * 100:+.2f}% per trade, "
                   f"win {x['win'] * 100:.1f}%, {x['n']:,} trades</title></rect>"
                   f"<text class='ax' x='{zero + 104}' y='{y + 14}' text-anchor='end'>{x['ret'] * 100:+.1f}%</text>")
        for j, yr in enumerate(YRS):
            r = x["years"].get(yr)
            if not r or r["n"] < 50:
                continue
            c = "var(--good)" if r["ret"] > 0 else "var(--bad)"
            out.append(f"<circle cx='{445 + j * 25}' cy='{y + 10}' r='6' fill='{c}'><title>{yr}: {r['ret'] * 100:+.2f}% per trade, "
                       f"{r['n']:,} trades</title></circle>")
        out.append(f"<text class='ax' x='{640 - 2}' y='{y + 14}' text-anchor='end'>win {x['win'] * 100:.0f}%</text>")
    out.append("</svg>")
    return "".join(out)


def main():
    pat = json.loads((RES / "pattern.json").read_text())
    fl = json.loads((RES / "filters.json").read_text())
    s = json.loads((RES / "summary.json").read_text())
    top = json.loads((RES / "top10.json").read_text())["top"]
    cost = json.loads((RES / "costs_posthoc.json").read_text())
    ay = pat["all_years"]
    allr = sum(v["ret"] * v["n"] for v in ay.values()) / sum(v["n"] for v in ay.values())
    best = top[0]
    verdict = (
        "<p><b>Nothing passed, and the pattern is clear.</b> Over R229's 365,757 indicator trades (306 LuxAlgo items, -30% "
        f"premium stop, 2x costs) the average trade loses {pct(-allr if allr < 0 else allr)} of the premium paid "
        f"(about {rs(-cost['net2_per_trade'])} a trade) and wins {pct(cost['win2'])} of the time. That is true in EVERY market "
        "condition we can see at the moment of entry: high or low VIX, gap with or against, with or against the trend, morning or "
        "afternoon, near or far from expiry, CE or PE, NIFTY or SENSEX. No condition bucket made money year after year.</p>"
        "<p><b>Why:</b> before any costs the average signal is about break-even (about -Rs 30 a trade): the indicators are right "
        "about as often as a coin. Charges (about Rs 55 - 60 a round trip) and slippage (about Rs 20) turn that into a loss.</p>"
        "<p><b>The filters learned on earlier data did not carry over.</b> 2021 - 24's best rule (trade with the 20-day trend) "
        "made 2025 - 26 worse; the new-market rule (trade after a quiet previous day) cut the 2026 loss to about zero but did not make "
        "a profit, and the items that looked good with it were mostly items that were already good in 2026 without it. "
        f"0 of 612 item-and-filter candidates survive the luck check (lowest q {s['min_q']:.2f}).</p>")
    tiles = [("Trades studied", f"{s['trades']:,}", f"{s['items']} items, 2021 - 2026"),
             ("Win rate", pct(cost["win2"]), "the same in every condition"),
             ("Average trade (2x)", rs(cost["net2_per_trade"]), f"on {rs(cost['avg_premium_paid'])} of premium"),
             ("Before slippage", rs(cost["no_slippage_per_trade"]), "charges only"),
             ("Candidates passing", f"{len(s['passed'])}", "of 612 (306 items x 2 filters)")]
    tiles = "".join(f"<div class='tile'><div class='n'>{esc(a)}</div><div class='b'>{b}</div><div class='c'>{esc(c)}</div></div>"
                    for a, b, c in tiles)
    yrow = "".join(f"<td class='{'neg' if v['ret'] < 0 else 'pos'}'>{v['ret'] * 100:+.2f}%<div class='small'>{v['n']:,} trades, win "
                   f"{v['win'] * 100:.0f}%</div></td>" for k, v in sorted(ay.items()))
    ytab = ("<div class='wrap'><table class='t'><tr><th class='l'>All indicator trades</th>" + "".join(f"<th>{y}</th>" for y in sorted(ay))
            + f"</tr><tr><td class='l'>Mean return per trade (2x)</td>{yrow}</tr></table></div>")
    charts = "".join(f"<h3>{esc(NAMES[f])}</h3>{bars(f, v)}" for f, v in pat["numeric"].items())
    cat = []
    for f, lab in (("side", "CE / PE"), ("uo", "Index"), ("dow", "Weekday (0 = Monday)")):
        for k, v in pat["categorical"][f].items():
            if v["n"] < 2000:
                continue
            cat.append(f"<tr><td class='l'>{esc(lab)}: {esc(k)}</td><td>{v['n']:,}</td><td>{pct(v['win'])}</td>"
                       f"<td class='{'neg' if v['ret'] < 0 else 'pos'}'>{v['ret'] * 100:+.2f}%</td><td>{rs(v['net_per_trade'])}</td></tr>")
    cattab = ("<div class='wrap'><table class='t' style='max-width:640px'><tr><th class='l'>Group</th><th>Trades</th><th>Win</th>"
              "<th>Return / trade</th><th>Rs / trade</th></tr>" + "".join(cat) + "</table></div>")
    frows = []
    for sp, v in fl.items():
        ph = v["posthoc"]
        rule = "; ".join(x["rule"] for x in v["log"]) or "none"
        frows.append(f"<tr><td class='l'><b>{sp}</b>: {esc(rule)}<div class='small'>design {pct(v['design']['all']['ret'], 2)} -> "
                     f"{pct(v['design']['kept']['ret'], 2)} per trade, keeps {v['log'][0]['keep'] * 100:.0f}%</div></td>"
                     f"<td>{pct(ph['all']['ret'], 2)}<div class='small'>win {pct(ph['all']['win'])}</div></td>"
                     f"<td class='{'neg' if ph['kept']['ret'] < ph['all']['ret'] else 'pos'}'>{pct(ph['kept']['ret'], 2)}"
                     f"<div class='small'>win {pct(ph['kept']['win'])}</div></td>"
                     f"<td>{ph['items_profitable']['all']} -> {ph['items_profitable']['kept']}</td></tr>")
    ftab = ("<div class='wrap'><table class='t'><tr><th class='l'>Filter learned on the design years</th><th>Test: all trades</th>"
            "<th>Test: kept trades</th><th>Items profitable in test</th></tr>" + "".join(frows) + "</table></div>")
    trs = []
    for t in top:
        cells = "".join(f"<td class='{'pos' if t['conds'][k] else 'neg'}'>{'pass' if t['conds'][k] else 'fail'}</td>" for k in COND)
        trs.append(f"<tr><td>{t['rank']}</td><td class='l'><b>{esc(t['item'])} {esc(t['title'])}</b><div class='small'>filter {t['split']}; "
                   f"periods {' / '.join(rs(x) for x in t['periods'])}</div></td><td>{t['trades']}</td><td>{pct(t['win'])}</td>"
                   f"<td class='{'pos' if t['net2'] > 0 else 'neg'}'>{rs(t['net2'])}</td><td>{rs(t['avg_win'])} / {rs(t['avg_loss'])}</td>"
                   f"<td>{rs(t['max_dd'])}</td><td>{pct(t['mc']['p_hit_floor'])}</td>{cells}"
                   f"<td class='{'pos' if t['passed'] else 'neg'}'><b>{'PASS' if t['passed'] else 'FAIL'}</b></td></tr>")
    ttab = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Item + filter (test window only)</th><th>Trades</th><th>Win</th>"
            "<th>Net 2x</th><th>Avg win / loss</th><th>Max DD</th><th>Ruin</th>" + "".join(f"<th>{v}</th>" for v in COND.values())
            + "<th>Verdict</th></tr>" + "".join(trs) + "</table></div>")
    style = _P229[_P229.index("<style>"):_P229.index("</style>") + 8].replace("{{", "{").replace("}}", "}")
    page = ("<!doctype html>\n<html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>R231 When Indicators Work</title>{style}<style>h3{{font-size:13.5px;margin:18px 0 2px}}</style></head><body><main>"
            "<h1>R231: when do the LuxAlgo indicators win, and when do they fail?</h1>"
            "<p class='sub'>Boss: \"this indicator are been used by lakhs of persons, and they find it good, can you find pattern, when its "
            "getting passed/failed\". Every R229 indicator trade (306 LuxAlgo items, NIFTY and SENSEX ATM options, 1 lot, -30% premium "
            "stop, no target, the item's own exit, 2x costs, Aug 2021 - Nov 2026) was tagged with the market conditions at the minute it "
            "was taken. Then a 1 - 2 condition filter was learned on earlier years only and tried on later years (PREREG.md, committed "
            "before any result). Research only: nothing in the app changes.</p>"
            f"<div class='verdict'>{verdict}</div><div class='tiles'>{tiles}</div>"
            "<h2>Year by year</h2><p class='sub'>The biggest difference is between years, not between conditions: 2026 was close to "
            "break-even for the average indicator trade, 2025 the worst in rupees (bigger lots and premiums).</p>" + ytab +
            "<h2>The pattern, condition by condition</h2><p class='sub'>Each row is one fifth of the trades (thresholds from 2021 - 24). "
            "Bar: mean return per trade on the premium, all years, 2x. Dots: the same per year 2021 - 2026 (green = profit; hover for "
            "numbers). A condition that \"makes indicators work\" would show a green bar with six green dots. There is none.</p>"
            + charts + "<h3>Groups</h3>" + cattab +
            "<h2>The filters, learned on earlier years and tried on later ones</h2><p class='sub'>S1: learned on Aug 2021 - Dec 2024, tried "
            "on 2025 - 2026. S2 (the market after NSE's Nov 2024 weekly-expiry change): learned on Nov 2024 - Dec 2025, tried on 2026. "
            "Return per trade on the premium, 2x, R229's trades.</p>" + ftab +
            "<h2>The closest candidates (item + filter, re-walked, test window only)</h2><p class='sub'>Every item's signals filtered "
            "before the account rules, priced on the test window only; ranked by test periods profitable, BH q (over 612), net. These "
            "are 31 - 177 trades each; most were already profitable in 2026 without the filter.</p>" + ttab +
            "<h2>Data limits and caveats</h2><ul><li>One exit (-30% stop, no target, the item's own exit) for the pattern; other exits "
            "change the win rate (a small target wins more often, but costs eat small targets).</li><li>The index has no volume; SENSEX "
            "options only from May 2023.</li><li>The test years were read by earlier studies (R218 - R230); only the filters never saw them.</li>"
            f"<li>Look-ahead: the conditions scrambled after a random cut on real slices: {s['lookahead']['changed']} of "
            f"{s['lookahead']['checked']} changed; test_r231.py.</li></ul></main></body></html>")
    (HERE / "r231.html").write_text(page)
    print("wrote", HERE / "r231.html")


if __name__ == "__main__":
    main()
