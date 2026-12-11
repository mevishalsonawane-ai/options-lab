"""R228 page: the plain-English verdict, per-year 2x bars for the best variants, the best per timeframe with the eight
tests, the index-points view, and comparison rows (R220's best, the four app strategies' R218 rows). Every number comes
from results/*.json, results/all_variants.csv.gz, R220's top10.json and R218's compare.json. The formatting helpers are
R220's (r220html), imported.

    python3 research/hunt/r228_pause_candle/visual/r228html.py   # -> visual/r228.html

Plain-English notes, 11 Dec 2026.
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
sys.path.insert(0, str(HERE.parents[1] / "r220_online_backtest" / "visual"))
import r220html as H  # noqa: E402  (rs, pct, cls, yearbars, the page style)

R220 = HERE.parents[1] / "r220_online_backtest" / "results" / "top10.json"
R218 = HERE.parents[1] / "r218_small_account" / "results" / "compare.json"
YEARS = H.YEARS
CUR = (("R51V3", "R51 V3"), ("R72C", "R72 combo"), ("LIQK75", "Liquidity K75"), ("R52", "R52 step lock"))
COND = H.COND
rs, pct, cls = H.rs, H.pct, H.cls


def exit_txt(r) -> str:
    st = "natural stop (pause candle's far side)" if str(r["stop"]) == "nat" else f"stop -{int(round(float(r['stop']) * 100))}%"
    tg = "no target" if str(r["tgt"]) in ("none", "nan", "None") else f"target +{int(round(float(r['tgt']) * 100))}%"
    tm = "to 15:15" if str(r["time"]) in ("sq", "nan", "None") else f"{int(float(r['time']))}-min exit"
    return f"{r['strike']}, {st}, {tg}, {tm}"


def entry_txt(r) -> str:
    rev = {"ema": "EMA20 cross", "swing": "swing break (lower highs / higher lows)", "flip": "day's first run flip"}[r["rev"]]
    run = {"234": "2-4", "23": "2-3", "3": "exactly 3"}[str(r["run"])]
    k = "no size filter" if str(r["k"]) in ("none", "nan", "None") else f"skip breakout > {float(r['k']):g}x avg"
    return f"{int(r['tf'])}-min, reversal = {rev}, run {run}, {k}"


def wm(x):
    if isinstance(x, str):
        x = json.loads(x.replace("'", '"'))
    return x if x else ["-", None]


def yb(r, mx):
    return H.yearbars(r, mx)


def main():
    df = pd.read_csv(RES / "all_variants.csv.gz")
    df = df.sort_values(["years_profit", "q", "net2"], ascending=[False, True, False]).reset_index(drop=True)
    df["rank"] = df.index + 1
    fin = json.loads((RES / "finalists.json").read_text())["finalists"]
    summ = json.loads((RES / "summary.json").read_text())
    pts = json.loads((RES / "points.json").read_text())
    r220 = json.loads(R220.read_text())["top"][0]
    cmp_ = json.loads(R218.read_text())["rows"]
    n = len(df)
    fby = {f["id"]: f for f in fin}
    best_tf = summ["best_per_tf"]
    # ---------------------------------------------------------------- verdict
    b = df.iloc[0]
    fb = fby[b["id"]]
    fails = [COND[k] for k, ok in fb["conds"].items() if not ok]
    pv = []
    for key, v in pts.items():
        nn = v["NIFTY"]
        if nn["signals"]:
            pv.append((nn["pts_per_trade"], key))
    pv.sort()
    verdict = (
        f"<p><b>{'Something passed: see the tests below.' if summ['any_passed'] else 'Nothing passed.'}</b> "
        f"The reel's Pause Candle rule was coded as Boss described it, with its vague parts fixed in PREREG.md before any result (reversal, a 2-4 candle run, one opposite "
        f"candle, the next candle closing beyond it, a size filter) and priced on NIFTY and SENSEX options, Aug 2021 - Nov "
        f"2026, 1 lot, at 2x costs: {n} variants. {summ['profitable_2x']} made money overall at 2x ({summ['profitable_1x']} "
        f"at 1x); {summ['years_profit_hist'].get('6', 0)} made money in all six calendar years; "
        f"{summ['q_lt_010']} survived the multiple-testing check (lowest BH q {summ['min_q']:.2f}). The best by the "
        f"pre-registered rank ({html.escape(entry_txt(b))}; {html.escape(exit_txt(b))}) made money in "
        f"{int(b['years_profit'])} of 6 years, {rs(b['net2'])} at 2x over {int(b['trades']):,} trades, ruin chance "
        f"{pct(fb['mc']['p_hit_floor'])}" + (f", and failed: {html.escape(', '.join(fails))}." if fails else ".")
        + f" In index points, as the reel counts them (no costs, every signal, natural stop or 15:15): NIFTY signals average "
        f"{pv[0][0]:+.1f} to {pv[-1][0]:+.1f} points a trade across the nine timeframe / reversal cells, and only about "
        f"16-35% of them win; the reel's "
        f"+88 / +55 / +46 are hand-picked days. Note: every year 2021-26 had already been read by R218 - R227, so there is "
        f"no untouched holdout.</p>")
    tiles = [("Variants priced", f"{n}", f"+{summ['extra_neighbours']} neighbours (BH m {summ['bh_m_second_pass']})"),
             ("Profitable at 2x", f"{summ['profitable_2x']}", f"{pct(summ['profitable_2x'] / n)} of all"),
             ("Every year at 2x", f"{summ['years_profit_hist'].get('6', 0)}", "2021 - 2026, all six"),
             ("BH q < 0.10", f"{summ['q_lt_010']}", f"lowest q {summ['min_q']:.2f}"),
             ("Ruin < 10%", f"{summ['ruin_lt_10']}", f"{summ['ruin_lt_10_profitable']} of them profitable")]
    tiles = "".join(f"<div class='tile'><div class='n'>{html.escape(a)}</div><div class='b'>{bb}</div><div class='c'>"
                    f"{html.escape(c)}</div></div>" for a, bb, c in tiles)
    # ---------------------------------------------------------------- the best 20 with year bars
    t = df.head(20)
    mx = max(abs(t[[f"y_{y}" for y in YEARS]].values).max(), 1)
    rows = []
    for _, r in t.iterrows():
        w = wm(r["worst_month"])
        rows.append(f"<tr><td>{r['rank']}</td><td class='l'><b>{html.escape(entry_txt(r))}</b><div class='small'>"
                    f"{html.escape(exit_txt(r))}</div></td><td>{yb(r, mx)}</td><td>{int(r['years_profit'])} / 6</td>"
                    f"<td>{int(r['trades']):,}</td><td>{pct(r['win'])}</td><td class='{cls(r['net2'])}'>{rs(r['net2'])}</td>"
                    f"<td class='{cls(r['net1'])}'>{rs(r['net1'])}</td><td class='neg'>{rs(w[1])}<div class='small'>{w[0]}"
                    f"</div></td><td>{rs(r['max_dd'])}</td><td class='{'pos' if r['ruin'] < 0.10 else 'neg'}'>"
                    f"{pct(r['ruin'])}</td><td>{r['q']:.2f}</td></tr>")
    lead = ("<div class='wrap'><table class='t'><tr><th>#</th><th class='l'>Variant</th><th>2x net per year 2021 - 2026"
            "</th><th>Years +</th><th>Trades</th><th>Win</th><th>Net 2x</th><th>Net 1x</th><th>Worst month</th>"
            "<th>Max DD</th><th>Ruin</th><th>q</th></tr>" + "".join(rows) + "</table></div>")
    # ---------------------------------------------------------------- best per timeframe and the eight tests
    trs = []
    for tf in (3, 5, 15):
        f = fby[best_tf[f"tf{tf}"]]
        r = f["row"]
        w = r["worst_month"] or ["-", None]
        cells = "".join(f"<td class='{'pos' if f['conds'][k] else 'neg'}'>{'pass' if f['conds'][k] else 'fail'}</td>"
                        for k in COND)
        rr = dict(r, tf=tf)
        trs.append(f"<tr><td>{tf}-min</td><td class='l'><b>{html.escape(entry_txt(rr))}</b><div class='small'>"
                   f"{html.escape(exit_txt(rr))}</div></td><td>{r['years_profit']} / 6</td><td>{r['trades']:,}</td>"
                   f"<td class='{cls(r['net2'])}'>{rs(r['net2'])}</td><td>{pct(r['win'])}</td><td class='neg'>{rs(w[1])}"
                   f"<div class='small'>{w[0]}</div></td><td>{rs(r['max_dd'])}</td><td>{pct(f['mc']['p_hit_floor'])}</td>"
                   f"<td>{r['p']:.3f}</td><td>{f['twins']['p']:.3f}</td>{cells}</tr>")
    ptf = ("<div class='wrap'><table class='t'><tr><th>TF</th><th class='l'>Best variant (by the rank)</th><th>Years +</th>"
           "<th>Trades</th><th>Net 2x</th><th>Win</th><th>Worst month</th><th>Max DD</th><th>Ruin</th><th>Sign-flip p</th>"
           "<th>Twin p</th>" + "".join(f"<th>{html.escape(v)}</th>" for v in COND.values()) + "</tr>" + "".join(trs)
           + "</table></div>")
    # ---------------------------------------------------------------- points view
    prow = []
    for key, v in pts.items():
        tf, rev = key.split("|")
        nn, ss = v["NIFTY"], v["SENSEX"]
        prow.append(f"<tr><td>{tf[2:]}-min</td><td class='l'>{rev}</td><td>{nn['signals']:,}</td>"
                    f"<td class='{cls(nn['pts_per_trade'])}'>{nn['pts_per_trade']:+.1f}</td><td>{pct(nn['win'])}</td>"
                    f"<td>{nn['median']:+.1f}</td><td>{ss['signals']:,}</td>"
                    f"<td class='{cls(ss.get('pts_per_trade_nifty_eq'))}'>"
                    f"{(ss.get('pts_per_trade_nifty_eq') or 0):+.1f}</td><td>{pct(ss['win'])}</td></tr>")
    ptab = ("<div class='wrap'><table class='t'><tr><th>TF</th><th class='l'>Reversal</th><th>NIFTY signals</th>"
            "<th>Points / trade</th><th>Win</th><th>Median</th><th>SENSEX signals</th><th>Points / trade (NIFTY-eq)</th>"
            "<th>Win</th></tr>" + "".join(prow) + "</table></div>")
    # ---------------------------------------------------------------- comparison rows
    crow = [f"<tr class='cur'><td class='l'><b>R228 best</b><div class='small'>{html.escape(entry_txt(b))}; "
            f"{html.escape(exit_txt(b))}</div></td>{''.join(f'<td class={chr(39)}{cls(b[chr(121) + chr(95) + y])}{chr(39)}>{rs(b[chr(121) + chr(95) + y])}</td>' for y in YEARS)}"
            f"<td>{int(b['trades']):,}</td><td>{pct(b['win'])}</td><td class='{cls(b['net2'])}'>{rs(b['net2'])}</td>"
            f"<td>{pct(fb['mc']['p_hit_floor'])}</td></tr>"]
    crow.append(f"<tr><td class='l'><b>R220 best</b><div class='small'>S022 Camarilla H4 / L4, 5-min, -20%, no target</div>"
                f"</td>{''.join(f'<td class={chr(39)}{cls(r220[chr(121) + chr(95) + y])}{chr(39)}>{rs(r220[chr(121) + chr(95) + y])}</td>' for y in YEARS)}"
                f"<td>{r220['trades']:,}</td><td>{pct(r220['win'])}</td><td class='{cls(r220['net2'])}'>"
                f"{rs(r220['net2'])}</td><td>{pct(r220['mc']['p_hit_floor'])}</td></tr>")
    for key, name in CUR:
        c = cmp_[key]
        ys = "".join(f"<td class='{cls(c['years'][y]['net'])}'>{rs(c['years'][y]['net'])}</td>" if y in c["years"]
                     else "<td class='na'>-</td>" for y in YEARS)
        crow.append(f"<tr><td class='l'><b>{name}</b><div class='small'>app strategy, R218 row (other indices, gates, "
                    f"lots)</div></td>{ys}<td>{c['all']['trades']:,}</td><td>{pct(c['all']['win'])}</td>"
                    f"<td class='{cls(c['all']['net'])}'>{rs(c['all']['net'])}</td><td>{pct(c['mc']['p_hit_floor'])}</td></tr>")
    ctab = ("<div class='wrap'><table class='t'><tr><th class='l'>Strategy</th>" + "".join(f"<th>{y}</th>" for y in YEARS)
            + "<th>Trades</th><th>Win</th><th>Net 2x</th><th>Ruin</th></tr>" + "".join(crow) + "</table></div>")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pause candle backtest</title>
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
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; margin:12px 0; }}
.tile {{ border:1px solid var(--border); border-radius:10px; padding:10px 12px; }}
.tile .n, .tile .c {{ font-size:12px; color:var(--muted); }} .tile .b {{ font-size:19px; font-weight:650; margin-top:2px; font-variant-numeric:tabular-nums; }}
svg.yb {{ width:132px; max-width:none; height:auto; display:block; }}
.wrap {{ overflow-x:auto; }}
table.t {{ border-collapse:collapse; font-size:12.5px; font-variant-numeric:tabular-nums; width:100%; }}
table.t th, table.t td {{ padding:5px 7px; border-bottom:1px solid var(--grid); text-align:right; vertical-align:top; }}
table.t td {{ white-space:nowrap; }} table.t td.l {{ white-space:normal; min-width:200px; }}
table.t th {{ font-weight:600; color:var(--muted); font-size:11.5px; }} .l {{ text-align:left !important; }}
.small {{ font-size:10.5px; color:var(--muted); font-weight:400; }} tr.cur td {{ background:var(--hl); }}
.neg {{ color:var(--bad); }} .pos {{ color:var(--good); }} .na {{ color:var(--muted); }}
</style></head>
<body><main>
<h1>R228: the "Pause Candle" reel, backtested</h1>
<p class="sub">Boss shared a Hindi reel (Trade Perfect): after a reversal, 2-4 candles of one colour, then exactly one
opposite "pause" candle; buy CE (PE) when the next candle closes above (below) the pause candle's high (low); skip an
unusually large breakout candle. The reel's claims are unverified. Signal on the NIFTY / SENSEX index (3 / 5 / 15-minute
candles), option bought ATM or 1-ITM. 1 lot, Rs 50,000 start, one position at a time, at most 2 trades a day, a Rs 2,000
daily loss cap, square-off 15:15, no expiry-day trade, 2x = R186 SLIP2 costs plus dated Zerodha charges. The grid and the
pass bar were committed in PREREG.md before any number. Research only: nothing in the app changes.</p>
<div class="verdict">{verdict}</div>
<div class="tiles">{tiles}</div>
<h2>Best per timeframe, with the pass bar</h2>
<p class="sub">The best variant in each timeframe by the pre-registered rank (years profitable at 2x, then BH q, then 2x
net). Ruin = chance a Rs 50,000 account touches Rs 25,000 (10,000 day resamples). Walk-forward: within the timeframe, each
year 2022-26 traded by the variant best on the years before.</p>
{ptf}
<h2>The top 20 variants, 2x net per year</h2>
<p class="sub">Bars: 2x net in 2021 (Aug-Dec), 2022, 2023, 2024, 2025, 2026 (to 13 Nov); green up, red down, one scale.</p>
{lead}
<h2>Index points, as the reel counts them (context only)</h2>
<p class="sub">Published entry (run 2-4, skip a breakout over 2x the 20-candle average range), every signal on a tradable day,
no account rules, no costs: points from the breakout close to the natural stop (if touched) or 15:15.</p>
{ptab}
<h2>Comparison (not like for like)</h2>
<p class="sub">R220's best online strategy (by its own rank) and the four app strategies as R218 built them (other indices,
gates and lots). Ruin: Rs 50,000 touching Rs 25,000.</p>
{ctab}
<h2>How this differs from earlier rejections</h2>
<ul><li>book-atb-12 (bullish flag, R104): needs a flag and pole; buys the next green candle after one red pullback, not a
close beyond the pause candle's high; stop under the pullback, pole-length target. Rejected (20 design trades, 10% wins).</li>
<li>R127 V3 (CPR video): a level strategy (pivot range, pullback to TC on 1-minute candles). Rejected (2,602 trades, 33% wins,
-Rs 9.18 lakh).</li>
<li>The pause candle uses no levels and no flag: a pure candle sequence after a reversal.</li></ul>
</main></body></html>
"""
    (HERE / "r228.html").write_text(page)
    print("wrote", HERE / "r228.html", len(page))


if __name__ == "__main__":
    main()
