"""R203's results page (results/heatmap.html): self-contained, no external libraries, light theme.

Per exit, a TF x N heatmap of design net at 2x (1-ITM) and one of 2025 net, on a diverging blue (profit) / red (loss) scale
with a gray midpoint, the number in each cell, a hover tooltip (trades, win %, day t), the app cell (5 / 20) outlined;
then the G2 table and the finalists. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd

TFS = (1, 3, 5, 10, 15, 30)
NS = (10, 15, 20, 30, 40, 55)
EXITS = ("OWN", "X4", "SCALED")
GRAY = (0xEF, 0xEF, 0xEF)
BLUE = (0x1A, 0x5C, 0xB0)
RED = (0xC0, 0x2B, 0x2C)
EXIT_TXT = {"OWN": "OWN: R51's own -15% stop / +30% target / 30 minutes",
            "X4": "X4: a -40% stop and a 30-minute hold",
            "SCALED": "SCALED: -15% / +30%, time stop 6 bars of the timeframe (capped at 15:15)"}


def _mix(a, b, f):
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))


def colour(v: float, vmax: float) -> tuple[str, str]:
    """(fill, text colour) for a net value: gray at 0, deeper blue for profit, deeper red for loss."""
    if v is None or not np.isfinite(v) or vmax <= 0:
        return "#ffffff", "#666666"
    f = min(abs(v) / vmax, 1.0) ** 0.6
    c = _mix(GRAY, BLUE if v > 0 else RED, f)
    lum = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return "#%02x%02x%02x" % c, "#ffffff" if lum < 140 else "#191919"


def _fmt(v) -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "-"
    return f"{v / 1000:+,.0f}k" if abs(v) >= 1000 else f"{v:+,.0f}"


def _rs(v) -> str:
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "-"
    return f"Rs {v:,.0f}"


def heat(reg: pd.DataFrame, detail: dict, ex: str, period: str, vmax: float) -> str:
    g = reg[(reg.group == "G1") & (reg.exit == ex)].set_index(["tf", "n"])
    rows = ["<tr><th class='corner'>TF \\ N</th>" + "".join(f"<th>{n}</th>" for n in NS) + "</tr>"]
    for tf in TFS:
        cells = [f"<th>{tf} min</th>"]
        for n in NS:
            if (tf, n) not in g.index:
                cells.append("<td>-</td>")
                continue
            r = g.loc[(tf, n)]
            st = (detail.get(r.vid, {}).get("itm1_2x") or {}).get(period) or {}
            v = st.get("net")
            bg, fg = colour(v, vmax)
            tip = (f"TF {tf} min, N {n}, {ex} ({period}, 2x, 1-ITM)\nnet {_rs(v)}\ntrades {st.get('trades', 0)}"
                   f"\nwin {st.get('win') if st.get('win') is not None else '-'}%\nday t {st.get('t') if st.get('t') is not None else '-'}"
                   f"\nmax drawdown {_rs(st.get('max_dd'))}")
            cls = " class='app'" if (tf, n) == (5, 20) else ""
            cells.append(f"<td{cls} style='background:{bg};color:{fg}' data-tip='{html.escape(tip, quote=True)}'>{_fmt(v)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return "<table class='heat'>" + "".join(rows) + "</table>"


def g2_table(reg: pd.DataFrame) -> str:
    g = reg[reg.group == "G2"].copy()
    g = g.sort_values("pooled_t_2x", ascending=False, na_position="last")
    head = ("<tr><th>Entry TF</th><th>N</th><th>HTF</th><th>N_H</th><th>Exit</th><th>Design net 2x</th><th>Trades</th>"
            "<th>Win %</th><th>2025 net 2x</th><th>Pooled day t</th><th>q</th><th>Stable</th></tr>")
    body = []
    for r in g.itertuples():
        body.append(f"<tr><td>{r.tf}</td><td>{r.n}</td><td>{int(r.htf)}</td><td>{int(r.nh)}</td><td>{r.exit}</td>"
                    f"<td class='num'>{_rs(r.design_net_2x)}</td><td class='num'>{r.design_trades_2x}</td>"
                    f"<td class='num'>{r.design_win_2x if pd.notna(r.design_win_2x) else '-'}</td>"
                    f"<td class='num'>{_rs(r.confirm_net_2x)}</td>"
                    f"<td class='num'>{r.pooled_t_2x if pd.notna(r.pooled_t_2x) else '-'}</td>"
                    f"<td class='num'>{f'{r.q:.3f}' if pd.notna(r.q) else '-'}</td><td>{'yes' if r.stable else 'no'}</td></tr>")
    return "<table class='list'>" + head + "".join(body) + "</table>"


CSS = """
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#fff;color:#191919;margin:24px;max-width:1180px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:28px 0 6px} h3{font-size:14px;margin:14px 0 6px;color:#333}
p,li{font-size:14px;line-height:1.5;color:#333} .note{color:#666;font-size:13px}
.grid{display:flex;flex-wrap:wrap;gap:22px}
table.heat{border-collapse:separate;border-spacing:2px;font-size:12px}
table.heat th{font-weight:600;color:#666;padding:4px 6px;text-align:center}
table.heat td{width:64px;height:34px;text-align:center;font-variant-numeric:tabular-nums;border-radius:4px;cursor:default}
table.heat td.app{outline:3px solid #191919;outline-offset:-3px}
table.list{border-collapse:collapse;font-size:12px;margin-top:6px}
table.list th,table.list td{border-bottom:1px solid #e6e6e6;padding:4px 8px;text-align:left}
table.list td.num{text-align:right;font-variant-numeric:tabular-nums}
.legend{display:flex;align-items:center;gap:8px;font-size:12px;color:#666;margin:6px 0}
.bar{width:220px;height:12px;border-radius:3px;background:linear-gradient(90deg,#c02b2c,#efefef,#1a5cb0)}
#tip{position:fixed;pointer-events:none;background:#fff;border:1px solid #ccc;border-radius:6px;padding:6px 9px;
font-size:12px;white-space:pre;box-shadow:0 2px 8px rgba(0,0,0,.12);display:none;color:#191919}
"""

JS = """
const tip=document.getElementById('tip');
document.querySelectorAll('td[data-tip]').forEach(td=>{
 td.addEventListener('mousemove',e=>{tip.textContent=td.dataset.tip;tip.style.display='block';
  tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';});
 td.addEventListener('mouseleave',()=>{tip.style.display='none';});});
"""


def write(reg: pd.DataFrame, detail: dict, path, holdout: dict | None = None):
    parts = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>R203 Donchian grid</title>"
             f"<style>{CSS}</style></head><body><div id='tip'></div>",
             "<h1>R203: Donchian across timeframes and lookbacks</h1>",
             "<p class='note'>Research only, nothing in the app changes. Signal: the index's own bars of TF minutes; a close "
             "beyond the previous N bars' high / low buys the 1-ITM option. One open trade per index, at most 2 a side a day, "
             "entries 09:20 - 15:10, never on the index's expiry day, five indices, 1 lot. Nets are rupees at twice the "
             "half-spread (2x) with dated charges, R29's engine. Design = Aug 2021 - Dec 2024; confirm = 2025. The outlined "
             "cell is the app's own R51 (5 minutes, N 20). Hover a cell for trades, win % and day t.</p>"]
    for period, title in (("design", "Design (Aug 2021 - Dec 2024) net at 2x"), ("confirm", "2025 (confirm) net at 2x")):
        vals = []
        for ex in EXITS:
            for r in reg[(reg.group == "G1") & (reg.exit == ex)].itertuples():
                v = ((detail.get(r.vid, {}).get("itm1_2x") or {}).get(period) or {}).get("net")
                if v is not None and np.isfinite(v):
                    vals.append(abs(v))
        vmax = max(vals) if vals else 1.0
        parts.append(f"<h2>{title}</h2><div class='legend'><span>loss {_rs(-vmax)}</span><div class='bar'></div>"
                     f"<span>profit {_rs(vmax)}</span><span>(gray = about zero; one scale for the three maps)</span></div>"
                     "<div class='grid'>")
        for ex in EXITS:
            parts.append(f"<div><h3>{html.escape(EXIT_TXT[ex])}</h3>{heat(reg, detail, ex, period, vmax)}</div>")
        parts.append("</div>")
    app = reg[reg.vid == "G1_TF5_N20_OWN"].iloc[0]
    parts.append("<h2>The app's own cell (5 minutes, N 20, OWN, 1-ITM)</h2>"
                 f"<p>Design: {app.design_trades_2x} trades, net {_rs(app.design_net_2x)} at 2x ({_rs(app.design_net_1x)} at "
                 f"1x), day t {app.design_t_2x}. 2025: {app.confirm_trades_2x} trades, net {_rs(app.confirm_net_2x)} at 2x, "
                 f"day t {app.confirm_t_2x}. Max drawdown, design + 2025: {_rs(app.pooled_dd_2x)}.</p>")
    fin = reg[reg.finalist_rank.notna()].sort_values("finalist_rank") if "finalist_rank" in reg else reg.iloc[:0]
    parts.append("<h2>Finalists</h2>")
    if len(fin):
        parts.append("<ul>" + "".join(f"<li>{html.escape(r.vid)}: design {_rs(r.design_net_2x)}, 2025 {_rs(r.confirm_net_2x)}"
                                      f", pooled day t {r.pooled_t_2x}, q {r.q:.3f}</li>" for r in fin.itertuples()) + "</ul>")
    else:
        parts.append("<p>None. No variant met all four bars (net above 0 at 2x on design and 2025; pooled day t 2.0 or more "
                     "with BH q 0.10 or less over all 324; stable neighbours; drawdown no worse than the app's cell). The "
                     "2026 holdout was therefore not read.</p>")
    if holdout and holdout.get("read"):
        parts.append(f"<h3>2026 holdout (read once at {html.escape(holdout['read_at'])})</h3><pre>"
                     + html.escape(json.dumps(holdout["results"], indent=1, default=str)) + "</pre>")
    parts.append("<h2>G2: two timeframes (an entry on 5 or 3 minutes kept only when the higher timeframe agrees)</h2>"
                 "<p class='note'>Agreement: the last closed higher-timeframe bar closes above (call) or below (put) the "
                 "middle of its own N_H-bar channel. Sorted by the pooled design + 2025 day t; 'Stable' judges the cells "
                 "around its base 5- or 3-minute cell.</p>" + g2_table(reg))
    parts.append(f"<script>{JS}</script></body></html>")
    with open(path, "w") as f:
        f.write("".join(parts))
