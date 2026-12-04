"""R222 page: the verdict, each family's best with per-year 2x bars and the eight tests, the worst days, every
sub-family's spread of results, and a comparison with R220's best buying strategy and the four app strategies (R218 rows).
Every number comes from results/*.json, all_variants.csv.gz, R220's top10.json and R218's compare.json.

    python3 research/hunt/r222_hedged_selling/visual/r222html.py   # -> visual/r222.html

Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
R220 = HERE.parents[1] / "r220_online_backtest" / "results" / "top10.json"
R218 = HERE.parents[1] / "r218_small_account" / "results" / "compare.json"
YEARS = ("2021", "2022", "2023", "2024", "2025", "2026")
CUR = ("R51V3", "R72C", "LIQK75", "R52")
FAM = {"1": "Iron condor / iron fly", "2": "Directional credit spreads", "3": "Hedged straddle / strangle",
       "4": "Context filters on fixed bases"}
SUB = {"1a": "NIFTY condor / fly, expiry day", "1b": "NIFTY condor / fly, entered 1 session before expiry (overnight)",
       "1c": "NIFTY condor / fly, entered 2 - 4 sessions before expiry (overnight)", "1d": "SENSEX condor / fly, expiry day",
       "2": "NIFTY credit spreads, non-expiry days", "3": "NIFTY hedged straddle / strangle", "4": "Filters (VIX, gap, events)"}
COND = {"margin_fits_50k": "Margin fits Rs 50k", "every_year_profit_2x": "Profit every year (2x)",
        "costs_1x_2x_positive": "Net 1x and 2x > 0", "walk_forward_every_block": "Walk-forward every block",
        "ruin_tail_under_10pct": "Ruin < 10% (tail stress)", "signflip_p_lt_005": "Sign-flip p < 0.05",
        "twin_p_lt_005": "Twin p < 0.05", "bh_q_lt_010": "BH q < 0.10", "neighbours_profit": "Neighbours profitable",
        "lookahead_clean": "Look-ahead clean"}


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


def desc(r) -> str:
    """A variant in words."""
    f = r["fam"]
    s, w = int(r["s"]), int(r["w"])
    days = {"exp": "expiry day", "non": "non-expiry days", "dte1": "1 session before expiry, held to expiry",
            "dte24": "2 - 4 sessions before expiry, held to expiry"}[r["days"]]
    ex = r["exit"]
    if ex.startswith("L"):
        ex = f"per-leg stop {ex[1:]}%"
    elif ex == "COMB":
        ex = "combined stop 1.25x"
    else:
        t, st = ex.split("/")
        ex = f"target {t[1:]}% of credit, " + ("no premium stop" if st == "Smax" else f"stop {st[1:]}x credit")
    if f.startswith("1") or (f == "4" and r["dir"] == "both" and r["exit"].startswith("T")):
        shape = "iron fly" if s == 0 else f"iron condor, shorts +/-{s}"
        txt = f"{r['und']} {shape}, wings {w} out; {days}, entry {r['entry']}; {ex}"
    elif f == "2" or r["dir"].startswith("D"):
        shape = "spread at ATM" if s == 0 else f"spread {s} OTM"
        txt = f"{r['und']} {r['dir'][2:].replace('_', ' ')} direction: credit {shape}, wing {w}; {days}; {ex}"
    else:
        shape = "straddle" if s == 0 else f"strangle +/-{s}"
        txt = f"{r['und']} hedged {shape}, wings {w} beyond; {days}, entry {r['entry']}; {ex}"
    if isinstance(r.get("filt"), str) and r["filt"]:
        txt += f"; filter {r['filt'][2:].replace('_', ' ')}"
    return txt


def yearbars(r, mx):
    W, H = 132, 30
    out = [f"<svg class='yb' viewBox='0 0 {W} {H}' role='img' aria-label='2x net per year'>",
           f"<line x1='0' x2='{W}' y1='{H / 2}' y2='{H / 2}' stroke='var(--grid)'/>"]
    for k, y in enumerate(YEARS):
        v = float(r[f"y_{y}"])
        n = int(r[f"n_{y}"])
        h = min(abs(v) / mx, 1) * (H / 2 - 1) if mx else 0
        x = 2 + k * 22
        yy = H / 2 - h if v >= 0 else H / 2
        col = "var(--good)" if v > 0 else ("var(--bad)" if v < 0 else "var(--muted)")
        out.append(f"<rect x='{x}' y='{yy:.1f}' width='16' height='{max(h, 0.8):.1f}' fill='{col}'><title>{y}: {rs(v)} "
                   f"({n} trades)</title></rect>")
    out.append("</svg>")
    return "".join(out)


def _wm(w):
    if isinstance(w, (list, tuple)):
        return w[0], float(w[1])
    if not isinstance(w, str) or ":" not in w:
        return "-", None
    a, b = w.split(":")
    return a, float(b)


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    best = json.loads((RES / "best.json").read_text())["best"]
    summ = json.loads((RES / "summary.json").read_text())
    wf = json.loads((RES / "walk_forward.json").read_text())
    r220 = json.loads(R220.read_text())["top"][0]
    cmp_ = json.loads(R218.read_text())["rows"]
    n = len(df)
    # ---------------------------------------------------------------- verdict
    passed = [f for f, b in best.items() if b["passed"]]
    el = summ["eligible"]
    b2 = best["2"]
    verdict = (
        f"<p><b>{'Something passed: see the tests below.' if passed else 'Nothing passed.'}</b> "
        f"All {n} pre-registered hedged-selling variants were priced on NIFTY (and SENSEX from May 2023) weekly options, "
        f"Aug 2021 - Nov 2026, 1 lot, every leg at 2x costs with dated charges. "
        f"Only {el} of them fit a Rs 50,000 account at today's margin (single credit spreads on non-expiry days): every "
        f"condor, fly and hedged straddle needs about Rs 78,000 or more today, because the exchange charges a 2% exposure margin on "
        f"each short leg with no credit for the wings, and another 2% on expiry day. "
        f"{summ['profitable_2x']} variants made money over the whole span at 2x ({summ['profitable_2x_eligible']} of the "
        f"eligible ones); {summ['every_year_2x']} made money in every year with options; "
        f"{summ['q_lt_010']} survived the multiple-testing check (lowest BH q {summ['min_q']:.2f}). "
        f"The best eligible structure, {html.escape(desc(b2))}, made {rs(b2['net2'])} at 2x over {b2['trades']:,} trades, "
        f"profitable in {b2['years_profit']} of {b2['years_n']} years, with a tail-stress ruin chance of "
        f"{pct(b2['ruin_tail'])}. The most profitable family best, {html.escape(desc(best['3']))}, made "
        f"{rs(best['3']['net2'])} at 2x over {best['3']['trades']:,} trades but lost in "
        f"{best['3']['years_n'] - best['3']['years_profit']} of {best['3']['years_n']} years, failed walk-forward and BH "
        f"(q {best['3']['q']:.2f}) and needs {rs(best['3']['margin_today'])} of margin today. In plain words: selling hedged premium on these two indices did not show an edge that "
        f"survives real costs, every year and the luck checks, and the four-leg versions do not even fit the account.</p>")
    tiles = [("Variants priced", f"{n}", "4 families, one BH pass"),
             ("Fit Rs 50k margin", f"{el}", "today's lot and spot"),
             ("Profitable at 2x", f"{summ['profitable_2x']}", f"{summ['profitable_2x_eligible']} of them eligible"),
             ("Every year at 2x", f"{summ['every_year_2x']}", f"{summ['every_year_2x_eligible']} eligible"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}"),
             ("Walk-forward every block", f"{len(summ['wf_all_blocks'])} of 4", "families, 2022 - 2026")]
    tiles = "".join(f"<div class='tile'><div class='n'>{html.escape(a)}</div><div class='b'>{b}</div><div class='c'>"
                    f"{html.escape(c)}</div></div>" for a, b, c in tiles)
    # ---------------------------------------------------------------- family bests
    mx = max(max(abs(float(b[f"y_{y}"])) for y in YEARS) for b in best.values()) or 1
    rows = []
    for f, b in best.items():
        wmn, wmv = _wm(b["worst_month"])
        rows.append(
            f"<tr><td class='l'><b>{f}. {FAM[f]}</b><div class='small'>{html.escape(desc(b))}</div></td>"
            f"<td>{yearbars(b, mx)}</td><td>{b['years_profit']} / {b['years_n']}</td><td>{b['trades']:,}</td>"
            f"<td class='{cls(b['net2'])}'>{rs(b['net2'])}</td><td class='{cls(b['net1'])}'>{rs(b['net1'])}</td>"
            f"<td>{pct(b['win'])}</td><td>{rs(b['avg_win'])} / {rs(b['avg_loss'])}</td>"
            f"<td class='neg'>{rs(b['worst_day'])}</td><td class='neg'>{rs(wmv)}<div class='small'>{wmn}</div></td>"
            f"<td>{rs(b['max_dd'])}</td><td class='{'pos' if b['ruin_tail'] < 0.10 else 'neg'}'>{pct(b['ruin_tail'])}"
            f"<div class='small'>plain {pct(b['mc']['p_hit_floor'])}</div></td>"
            f"<td class='{'pos' if b['eligible'] else 'neg'}'>{rs(b['margin_today'])}<div class='small'>"
            f"{'fits' if b['eligible'] else 'over Rs 50k'}</div></td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th class='l'>Family: its best variant (eligible first, then years "
            "profitable, BH q, 2x net)</th><th>2x net per year 2021 - 2026</th><th>Years +</th><th>Trades</th>"
            "<th>Net 2x</th><th>Net 1x</th><th>Win</th><th>Avg win / loss</th><th>Worst day</th><th>Worst month</th>"
            "<th>Max DD</th><th>Ruin</th><th>Margin today</th></tr>" + "".join(rows) + "</table></div>")
    # ---------------------------------------------------------------- eight tests
    t3 = []
    for f, b in best.items():
        cells = "".join(f"<td class='{'pos' if b['conds'][k] else 'neg'}'>{'pass' if b['conds'][k] else 'fail'}</td>"
                        for k in COND)
        w = b["walk_forward"]
        wfc = " / ".join(rs(w[str(y)]["net"]) if w[str(y)]["net"] is not None else "none" for y in range(2022, 2027))
        t3.append(f"<tr><td class='l'><b>{f}. {FAM[f]}</b></td>{cells}<td>{b['p']:.4f} / {b['twins']['p']:.3f} / "
                  f"{b['q']:.2f}<div class='small'>WF 2022-26: {wfc}</div></td>"
                  f"<td class='{'pos' if b['passed'] else 'neg'}'><b>{'PASS' if b['passed'] else 'FAIL'}</b></td></tr>")
    tests = ("<div class='wrap'><table class='t'><tr><th class='l'>Family best</th>" + "".join(f"<th>{v}</th>" for v in COND.values())
             + "<th>p / twin p / q</th><th>Verdict</th></tr>" + "".join(t3) + "</table></div>")
    # ---------------------------------------------------------------- worst days
    t4 = []
    for f, b in best.items():
        w5 = ", ".join(f"{x['day']} {rs(x['pnl_2x'])}" for x in b["worst5"])
        g = ", ".join(f"{x['day']} (gap {x['gap_pct']:+.2f}%): {rs(x['pnl_2x']) if x['pnl_2x'] else 'no trade'}"
                      for x in b["gap_days"])
        t4.append(f"<tr><td class='l'><b>{f}. {FAM[f]}</b></td><td class='l'>{w5}</td><td class='l'>{g}</td></tr>")
    worst = ("<div class='wrap'><table class='t'><tr><th class='l'>Family best</th><th class='l'>5 worst days (2x)</th>"
             "<th class='l'>The index's 5 largest opening gaps, and the variant's P&amp;L those days</th></tr>"
             + "".join(t4) + "</table></div>")
    # ---------------------------------------------------------------- sub-families
    t5 = []
    for sf, g in df.groupby("fam", sort=True):
        top = g.sort_values("net2", ascending=False).iloc[0]
        t5.append(f"<tr><td class='l'><b>{sf}</b> {html.escape(SUB[sf])}</td><td>{len(g)}</td><td>{int(g.eligible.sum())}</td>"
                  f"<td>{int((g.net2 > 0).sum())}</td><td>{int((g.years_profit == g.years_n).sum())}</td>"
                  f"<td class='{cls(g.net2.median())}'>{rs(g.net2.median())}</td>"
                  f"<td class='{cls(top.net2)}'>{rs(top.net2)}<div class='small'>{html.escape(desc(top))}</div></td>"
                  f"<td>{g.q.min():.2f}</td></tr>")
    subs = ("<div class='wrap'><table class='t'><tr><th class='l'>Sub-family</th><th>Variants</th><th>Eligible</th>"
            "<th>Profitable 2x</th><th>Every year</th><th>Median net 2x</th><th>Largest net 2x</th><th>Lowest q</th></tr>"
            + "".join(t5) + "</table></div>")
    # ---------------------------------------------------------------- comparison
    t6 = []
    for f, b in best.items():
        cells = "".join(f"<td class='{cls(b[f'y_{y}']) if b[f'n_{y}'] else 'na'}'>{rs(b[f'y_{y}']) if b[f'n_{y}'] else '-'}</td>"
                        for y in YEARS)
        t6.append(f"<tr><td class='l'><b>R222 {f}. {FAM[f]}</b><div class='small'>{html.escape(desc(b))}</div></td>{cells}"
                  f"<td>{b['years_profit']} / {b['years_n']}</td><td>{b['trades']:,}</td><td>{pct(b['win'])}</td>"
                  f"<td class='{cls(b['net2'])}'>{rs(b['net2'])}</td><td>{rs(b['max_dd'])}</td>"
                  f"<td class='{'pos' if b['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(b['mc']['p_hit_floor'])}</td></tr>")
    b = r220
    cells = "".join(f"<td class='{cls(b[f'y_{y}'])}'>{rs(b[f'y_{y}'])}</td>" for y in YEARS)
    t6.append(f"<tr class='cur'><td class='l'><b>R220 best buying: {b['sid']} {html.escape(b['name'])}</b><div class='small'>"
              f"stop -20%, no target, ATM buy</div></td>{cells}<td>{b['years_profit']} / 6</td><td>{b['trades']:,}</td>"
              f"<td>{pct(b['win'])}</td><td class='{cls(b['net2'])}'>{rs(b['net2'])}</td><td>{rs(b['max_dd'])}</td>"
              f"<td class='neg'>{pct(b['mc']['p_hit_floor'])}</td></tr>")
    for sid in CUR:
        r = cmp_[sid]
        a = r["all"]
        yp = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades") and r["years"][y]["net"] > 0)
        yt = sum(1 for y in YEARS if r["years"].get(y, {}).get("trades"))
        cells = "".join(f"<td class='{cls(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else 'na'}'>"
                        f"{rs(r['years'][y]['net']) if r['years'].get(y, {}).get('trades') else '-'}</td>" for y in YEARS)
        t6.append(f"<tr class='cur'><td class='l'><b>App: {html.escape(r['name'])}</b><div class='small'>R218 row</div></td>"
                  f"{cells}<td>{yp} / {yt}</td><td>{a['trades']:,}</td><td>{pct(a['win'])}</td>"
                  f"<td class='{cls(a['net'])}'>{rs(a['net'])}</td><td>{rs(a['max_dd'])}</td>"
                  f"<td class='{'pos' if r['mc']['p_hit_floor'] < 0.10 else 'neg'}'>{pct(r['mc']['p_hit_floor'])}</td></tr>")
    comp = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
            + "<th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Max DD</th><th>Ruin</th></tr>"
            + "".join(t6) + "</table></div>")
    la = summ["lookahead_all"]
    cov = json.loads((RES / "coverage.json").read_text())
    c5 = cov["NIFTY"]["both_legs_at_offset"]["09:20"]["500"]
    c5t = " / ".join(f"{c5[y]:.2f}" for y in YEARS if y in c5)
    page = PAGE.format(verdict=verdict, tiles=tiles, lead=lead, tests=tests, worst=worst, subs=subs, comp=comp, n=n,
                       la_c=la["checked"], la_x=la["changed"], c5t=c5t)
    (HERE / "r222.html").write_text(page)
    print("wrote", HERE / "r222.html")


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>R222 Hedged Selling</title>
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
.sub, li {{ color:var(--muted); font-size:13px; line-height:1.5; }} .sub {{ margin:0 0 10px; }}
.verdict {{ border:2px solid var(--text); border-radius:10px; padding:4px 16px; font-size:14px; line-height:1.5; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:8px; margin:12px 0; }}
.tile {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; }}
.tile .n, .tile .c {{ font-size:12px; color:var(--muted); }} .tile .b {{ font-size:19px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }}
svg.yb {{ width:132px; height:auto; display:block; }}
.wrap {{ overflow-x:auto; }}
table.t {{ border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }}
table.t th, table.t td {{ padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; }}
table.t td {{ white-space:nowrap; }} table.t td.l {{ white-space:normal; min-width:220px; }}
table.t th {{ font-weight:600; color:var(--muted); font-size:11.5px; }} .l {{ text-align:left !important; }}
.small {{ font-size:10.5px; color:var(--muted); font-weight:400; }} tr.cur td {{ background:var(--hl); }}
.neg {{ color:var(--bad); }} .pos {{ color:var(--good); }} .na {{ color:var(--muted); }}
</style>
</head>
<body><main>
<h1>R222: hedged option selling for a Rs 50k account</h1>
<p class="sub">Boss chose: "study hedged option selling (defined-risk credit structures, time decay on our side)". {n} variants,
pre-registered in PREREG.md and committed before any price: iron condors and flies (expiry day, and held 1 or 2 - 4 sessions
into expiry), directional credit spreads (9 index direction rules), hedged straddles / strangles with per-leg or combined
stops, and VIX / gap / event filters on three fixed bases. Every variant: 1 lot, one structure at a time, wings bought first and
sold last, a Rs 2,000 daily loss cap that closes everything, time exit 15:15, fills at the next minute's open per leg with
R186 SLIP2 slippage (2x, the primary) and dated Zerodha charges on every order. Research only: nothing in the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>

<h2>The best of each family</h2>
<p class="sub">Bars: 2x net per calendar year, 2021 (Aug - Dec) to 2026 (to 13 Nov), one shared scale; hover a bar for its number
and trade count (grey = no trades: SENSEX has no options before May 2023). Ruin: the chance a Rs 50,000 account touches
Rs 25,000 in 10,000 day resamples, on the tail stress (stop and cap exits at +50% slippage, plus the variant's 5 worst days and its
largest-gap days replayed in every path); "plain" is without the stress. Margin today: SPAN (the worst side's maximum loss) +
2% of notional per short leg, + 2% per short leg on expiry day, at NIFTY lot 65 / SENSEX lot 20 and the 13 Nov 2026 close.</p>
{lead}

<h2>The eight standard tests for each family's best (all required)</h2>
<p class="sub">Walk-forward: per family, each year 2022 - 2026 is traded by the family's variant that made the most on the
earlier days (5-day embargo, 30+ trades). Twins: 200 sets of random entry minutes (09:19 - 14:30) on the same days with the
same structure and exits (family 2 also a random side). Neighbours: every grid point one step away makes money at 2x.
Look-ahead: decisions do not change when every later index minute and VIX value is scrambled. Survivorship: not applicable
(index options). Paper / forward: not applicable, nothing passed.</p>
{tests}

<h2>The worst days</h2>
{worst}

<h2>Every sub-family</h2>
{subs}

<h2>Against buying: R220's best and the four app strategies (R218 rows)</h2>
<p class="sub">Not like for like. R220's best buying strategy traded NIFTY and SENSEX at 1 lot over the same span. The app rows are
R218's: all five indices with their own gates and lots on Nov 2024 - Nov 2026, exit-only at 1 lot on 2021 - 24 (R52 has no
2021 - 24 rows).</p>
{comp}

<h2>Data limits and caveats</h2>
<ul>
<li>Options are the nearest weekly series only (the lake's rolling chain, ATM +/- 10 strikes): nothing beyond 500 NIFTY points
or 1,000 SENSEX points from spot. Both legs 500 points out were present at 09:20 on only {c5t} of NIFTY option days (2021 -
2026); a structure with a leg not listed is not entered that day. A leg that drifts out of the chain later is valued at its last
close, and at an exit with no print it is bought back at max(last close, intrinsic) or sold at intrinsic (against us); those
exits are counted per variant ("stale_exits" in all_variants.csv.gz).</li>
<li>SENSEX options exist only from 15 May 2023, so SENSEX variants cover 2023 - 26 only.</li>
<li>The span is not virgin for selling: R103 priced NIFTY condors and flies on Aug 2021 - Oct 2026 and R173 / R201 priced credit
spreads on the arms' signals (all rejected). No untouched holdout is left; the guards are BH over all {n} variants, profit in
every year, and walk-forward selection inside the span.</li>
<li>Overnight holds (entered 1 or 2 - 4 sessions before expiry) are NRML; the gap is in the data, so gap risk is counted.
Nothing is held to settlement, so there is no STT on exercise.</li>
<li>Stops, targets and the cap are judged on minute closes and filled at the next minute's open; a fast market can fill worse
(the tail stress adds 50% to stop slippage). Minute data has no bid / ask: spreads are modelled from each leg's volume.</li>
<li>The margin model is an approximation (checked against two public Zerodha numbers); real SPAN can differ by a few thousand
rupees, which does not change which structures fit.</li>
<li>Look-ahead scramble on real data: {la_c} checks over every family, direction rule and filter, {la_x} changed.</li>
</ul>
</main></body></html>
"""

if __name__ == "__main__":
    main()
