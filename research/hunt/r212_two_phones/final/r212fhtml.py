"""R212 final page: final.html (white background; each day's P&L written inside its calendar box; a calendar per phone x
version). Built by r212final.py from results/results.json's numbers and the day totals (no trade-level rows, no raw data).
The style sheet is R202's (via r212html.STYLE), reused. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import r212html as R212H  # noqa: E402

inr, fmt_month, STYLE = R212H.inr, R212H.fmt_month, R212H.STYLE
ORDER = ("final", "new", "today1")
SHORT = {"final": "FINAL rules", "new": "Earlier new rules (Liquidity lots 3)", "today1": "Today's app, lots 1"}
LINES = (("A_final", "Phone A, final", "#257de0"), ("B_final", "Phone B, final", "#00b894"),
         ("A_new", "Phone A, earlier new", "#9bbbe6"), ("B_new", "Phone B, earlier new", "#8fd6c4"),
         ("A_today1", "Phone A, today lots 1", "#f47230"), ("B_today1", "Phone B, today lots 1", "#8a5cd6"))
ARMNAME = {"R51": "R51 V3 (1 lot)", "R72": "R72 combination (2 / 1)", "LIQ": "Liquidity"}


def key_table(runs: dict) -> str:
    rows = ""
    for ph in ("A", "B"):
        for rid in ORDER:
            s = runs[f"{ph}_{rid}"]
            low = (f"{inr(s['lowest']['balance'])} <span class=muted>{s['lowest']['day']}</span>"
                   if s["lowest"]["balance"] < s["start"] else "never below the start")
            bold = ' style="font-weight:600"' if rid == "final" else ""
            rows += (f"<tr{bold}><td>Phone {ph} ({inr(s['start'])})</td>"
                     f"<td>{SHORT[rid]}</td><td>{inr(s['final'])}</td>"
                     f"<td class=\"{'pos' if s['profit'] >= 0 else 'neg'}\">{inr(s['profit'])}</td>"
                     f"<td>{inr(s['max_dd'])} ({s['max_dd_pct']}%)</td><td>{low}</td>"
                     f"<td class=neg>{inr(s['worst_day']['pnl'])} <span class=muted>{s['worst_day']['day']}</span></td>"
                     f"<td class=neg>{inr(s['worst_month']['pnl'])} <span class=muted>{fmt_month(s['worst_month']['month'])}</span></td>"
                     f"<td class=pos>{inr(s['best_month']['pnl'])} <span class=muted>{fmt_month(s['best_month']['month'])}</span></td>"
                     f"<td>{s['winning_days_pct']}%</td><td>{s['losing_months']} of {s['months']}</td>"
                     f"<td>{sum(s['skipped_no_cash'].values())}</td><td>{100 * s['mc']['p_half']:.1f}%</td>"
                     f"<td>{100 * s['mc']['p_losing_year']:.2f}%</td></tr>")
    return ("<div class=card style=\"overflow-x:auto\"><table class=mt><tr><th>Phone</th><th>Version</th><th>End balance</th>"
            "<th>Profit</th><th>Max drawdown (from peak)</th><th>Lowest balance</th><th>Worst day</th><th>Worst month</th>"
            "<th>Best month</th><th>Winning days</th><th>Losing months</th><th>Skipped (no cash)</th>"
            "<th>MC: touches half the start</th><th>MC: losing year</th></tr>" + rows + "</table></div>")


def arm_table(runs: dict) -> str:
    rows = ""
    for ph in ("A", "B"):
        for rid in ORDER:
            s = runs[f"{ph}_{rid}"]
            for a in ("R51", "R72", "LIQ"):
                b = s["by_arm"][a]
                lots = ", ".join(f"{n} at {k}" for k, n in sorted(s["lots_used"][a].items(), key=lambda kv: -int(kv[0])))
                name = ARMNAME[a] if a != "LIQ" else ("Liquidity K75 (1 lot)" if rid == "final" else
                                                     "Liquidity, today's app" + (" (lots 3)" if rid == "new" else " (1 lot)"))
                if rid == "today1" and a != "LIQ":
                    name = {"R51": "R51, today's app (1 lot)", "R72": "R72, today's app (1 lot)"}[a]
                rows += (f"<tr><td>Phone {ph}</td><td>{SHORT[rid]}</td><td>{name}</td><td>{b['trades']:,}</td>"
                         f"<td>{s['skipped_no_cash'][a]}</td><td>{s['fewer_lots_than_wanted'][a]}</td><td>{lots or 'none'}</td>"
                         f"<td>{b['win_pct']}%</td><td class=\"{'pos' if b['profit'] >= 0 else 'neg'}\">{inr(b['profit'])}</td>"
                         f"<td>{inr(b['avg'])}</td></tr>")
    return ("<div class=card style=\"overflow-x:auto\"><table class=mt><tr><th>Phone</th><th>Version</th><th>Arm</th>"
            "<th>Trades taken</th><th>Skipped (no cash)</th><th>Fewer lots than wanted</th><th>Lots used</th><th>Win rate</th>"
            "<th>Profit</th><th>Per trade</th></tr>" + rows + "</table></div>")


def notes(doc: dict) -> str:
    liq = doc["liq_source"]
    return f"""<div class="notes"><ul>
<li><b>Research numbers, not a promise.</b> Past prices, the research engines' fills (2x slippage, real charges). Real fills,
missed signals, app or network failures and Zerodha's own limits are not in them.</li>
<li><b>In-sample window.</b> 1 Apr 2025 - 13 Nov 2026 is the window every one of these rules was found and tuned on. The gates,
skips and sizes are fitted only on earlier months per block (Liquidity K75: T1 Apr - Dec 2025 fitted on 20 Nov 2024 - late Mar
2025; T2 Jan - Jun 2026 on data to late Dec 2025; T3 Jul - 13 Nov 2026 on data to late Jun 2026), but the exits and the recipes
themselves were picked after reading the whole window. That flatters every number on this page.</li>
<li><b>On data they had never seen (2021 - 2024), R51 and R72 lost money in every year</b> (R210, R211 U), and Liquidity was about
flat (R213 U: 1,228 trades, 43.1% won, +₹23,949 over four years). The profits here come from Nov 2024 - Nov 2026 only.</li>
<li><b>All three final rules failed the research gates</b>: R51 V3 (R209), the R72 combination (R211 C / W), Liquidity K75 (R213 C:
591 trades, 74.6% won, ₹1,96,136 at 1 lot vs ₹1,24,347 for today's Liquidity; p 0.20, BH q 0.90, neighbours fail). They are shown
because Boss asked for the final results; they are not proven.</li>
<li><b>Liquidity K75's closest unseen version lost ₹51,176</b> (2021 - 24, the lock 1000/250 + fk gate row, 1 lot, 2x: 837 trades,
49.8% won). K75 itself and its learned skip cannot be read on those years (the skip was trained on 2024 - 26 trades).</li>
<li><b>Liquidity K75's prices</b> are R213 C's research engine ({liq['trades']} trades, ₹{liq['net']:,} at 1 lot, rebuilt and checked
here). No app-exact repricing of K75 exists yet (R213 Y was not run); the app's own exit code may differ.</li>
<li><b>R72's disaster stop (-80%)</b> is in the final rules but changes no trade in the research (R211 X: 0 of 1,298 trades).</li>
<li><b>Not modelled:</b> the cheaper-strike step when cash is short (a skip here may have been a cheaper buy); fills on bigger
orders beyond the engine's volume buckets; the daily loss limit, kill switch, day lock and Stop for today (they would cut some
bad days short); entry charges taken from the free cash at the buy (they are in each trade's net); the shadow switches (funds,
fresh bar, opposing wick, stale history), off by default.</li>
<li><b>Monte Carlo</b> (robust.mc_days, 10,000 paths) resamples the account's rupee day P&amp;L from the start balance. Late days
are much bigger (the balance has grown), so the chance of touching half the start is overstated, and the losing-year chance
understated; a rough guide only. Drawdown is on day-end balances; intraday dips are deeper.</li>
<li>Calendar: blue days made money, red lost it; the amount is in each box (k = thousand, L = lakh). Hover a day for each arm.</li>
</ul></div>"""


def build(doc: dict, days: dict) -> str:
    data = {}
    for k, s in doc["runs"].items():
        data[k] = dict(label=s["label"], phone=s["phone"], start=s["start"], span=s["span"], balance=s["balance"],
                       monthly=s["monthly"], days=days[k],
                       s={x: s[x] for x in ("final", "profit", "return_pct", "max_dd", "max_dd_pct", "lowest", "worst_day",
                                            "best_day", "worst_month", "best_month", "trades", "skipped_no_cash",
                                            "fewer_lots_than_wanted", "lots_used", "profit_by_arm", "winning_days_pct",
                                            "days_traded", "losing_months", "months", "mc", "worst_fall", "by_arm")})
    return (TEMPLATE.replace("__STYLE__", STYLE).replace("__KEY__", key_table(doc["runs"]))
            .replace("__ARMS__", arm_table(doc["runs"])).replace("__NOTES__", notes(doc))
            .replace("__DATA__", json.dumps(data, separators=(",", ":"))).replace("__LINES__", json.dumps(LINES))
            .replace("__ORDER__", json.dumps(ORDER)).replace("__SHORT__", json.dumps(SHORT)))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Final results: three strategies on two phones</title>
<style>__STYLE__
.muted { color: var(--text-secondary); font-size: 12px; }
.notes { border: 1px solid var(--neg-2); background: #fff8f6; border-radius: 10px; padding: 12px 16px; font-size: 13px; line-height: 1.5; }
.notes li { margin: 3px 0; }
.alert { border: 1px solid var(--border); border-left: 4px solid var(--s2); border-radius: 8px; padding: 10px 14px; font-size: 13px; margin: 0 0 14px; }
#bal { width: 100%; height: 360px; display: block; }
details.run { border: 1px solid var(--border); border-radius: 10px; padding: 10px 14px; margin: 0 0 14px; background: var(--surface-1); }
details.run > summary { cursor: pointer; font-weight: 600; font-size: 15px; }
</style>
</head>
<body>
<div class="viz-root">
<h1>Final results: R51, R72 and Liquidity together on two phones</h1>
<p class="sub">Boss, 1 Dec 2026: "provide me final results of 3 strategies with 2 phones". A backtest, research only (R212 re-run
with the final rule set: what the app runs with all three switches on). Phone A starts with ₹1,00,000 and phone B with ₹50,000,
each its own Zerodha account; each runs all three arms from one cash pool, intraday, with the app's cash rule (buy the lots wanted
if the free cash pays, else fewer, else skip), compounding, whole lots. Lots setting 3: R51 V3 always 1 lot, R72 combination 2 or
1 by its score, Liquidity K75 always 1 lot. Costs at the primary 2x (twice the slippage, real Zerodha charges, brokerage once per
order, each lot count priced by its own engine). 1 Apr 2025 - 13 Nov 2026. Signals are read on the index; only the option is
bought. Built 1 Dec 2026.</p>
<div class="alert"><b>Read the notes below before the numbers.</b> These are in-sample research numbers: all three final rules
failed the research gates, and on unseen years (2021 - 24) R51 and R72 lost money every year while Liquidity was about flat.</div>

<h2>The key table</h2>
__KEY__

<h2>Running balance</h2>
<div class="card">
  <div class="legend" id="ballegend"></div>
  <svg id="bal" role="img" aria-label="Running balance of the six accounts"></svg>
  <div class="muted">Scale: <button id="lin" style="font:inherit;font-size:12px">rupees</button> <button id="log" style="font:inherit;font-size:12px">log (equal % steps)</button></div>
</div>

<h2>Per arm</h2>
__ARMS__

<h2>Read this first</h2>
__NOTES__

<h2>Calendars (one per phone and version)</h2>
<div id="runs"></div>
</div>
<div id="tip"></div>

<script>
const RUNS = __DATA__;
const LINES = __LINES__;
const ORDER = __ORDER__;
const SHORT = __SHORT__;
const ARMS = ["R51", "R72", "LIQ"];
const NAME = {R51: "R51", R72: "R72", LIQ: "Liquidity"};
const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const inr = x => { const s = Math.round(Math.abs(x)).toString(); let r = s.slice(-3), rest = s.slice(0, -3);
  while (rest.length > 2) { r = rest.slice(-2) + "," + r; rest = rest.slice(0, -2); } if (rest) r = rest + "," + r;
  return (x < 0 ? "−" : "") + "₹" + r; };
const sinr = x => (x > 0 ? "+" : "") + inr(x);
function shortInr(x) { const a = Math.abs(x), s = x > 0 ? "+" : x < 0 ? "−" : "";
  return a >= 100000 ? s + (a / 100000).toFixed(1) + "L" : a >= 1000 ? s + (a / 1000).toFixed(1) + "k" : s + Math.round(a); }
function fmtD(d) { if (!d) return ""; const [y, m, dd] = d.split("-"); return `${+dd} ${MON[+m - 1]} ${y.slice(2)}`; }
function lakh(v) { return Math.abs(v) >= 1e5 ? "₹" + (v / 1e5).toFixed(Math.abs(v) >= 1e6 ? 0 : 1) + "L" : "₹" + (v / 1e3).toFixed(0) + "k"; }
function niceStep(r) { const p = Math.pow(10, Math.floor(Math.log10(r))); const f = r / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; }
const tipEl = document.getElementById("tip");
function tip(e, html) { tipEl.innerHTML = html; tipEl.style.display = "block";
  const w = tipEl.offsetWidth, h = tipEl.offsetHeight; let x = e.clientX + 14, y = e.clientY + 14;
  if (x + w > innerWidth - 8) x = e.clientX - w - 14; if (y + h > innerHeight - 8) y = e.clientY - h - 14;
  tipEl.style.left = x + "px"; tipEl.style.top = y + "px"; }
function hideTip() { tipEl.style.display = "none"; }

/* ---------- running balance ---------- */
let logScale = true;
function balance() {
  const svg = document.getElementById("bal"); const W = svg.clientWidth || 1000, H = 360, L = 64, R = 170, T = 12, B = 28;
  const days = RUNS[LINES[0][0]].balance.map(r => r[0]);
  const ser = LINES.map(([k]) => RUNS[k].balance.map(r => r[1]));
  const f = v => logScale ? Math.log10(Math.max(v, 1000)) : v;
  let lo = Infinity, hi = -Infinity; for (const s of ser) for (const v of s) { lo = Math.min(lo, f(v)); hi = Math.max(hi, f(v)); }
  const pad = (hi - lo) * .05; lo = logScale ? lo - pad : Math.max(0, lo - pad); hi += pad;
  const x = i => L + (W - L - R) * i / (days.length - 1), y = v => T + (H - T - B) * (hi - f(v)) / (hi - lo);
  let g = ""; const ticks = [];
  if (logScale) { for (const v of [25e3, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6, 5e6, 1e7]) if (f(v) >= lo && f(v) <= hi) ticks.push(v); }
  else { const st = niceStep((hi - lo) / 5); for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) ticks.push(v); }
  for (const v of ticks) g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L - 8}" y="${y(v) + 4}" font-size="11" text-anchor="end" fill="var(--text-secondary)">${lakh(v)}</text>`;
  let lastM = ""; days.forEach((d, i) => { const m = d.slice(0, 7); if (m !== lastM && +d.slice(5, 7) % 3 === 1)
    g += `<text x="${x(i)}" y="${H - 8}" font-size="11" text-anchor="middle" fill="var(--text-secondary)">${MON[+d.slice(5, 7) - 1]} ${d.slice(2, 4)}</text>`; lastM = m; });
  let lines = "", labs = [];
  LINES.forEach(([k, nm, c], j) => { const p = ser[j].map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    lines += `<path d="${p}" fill="none" stroke="${c}" stroke-width="${k.endsWith("final") ? 2.5 : 1.5}" stroke-linejoin="round"/>`;
    labs.push([nm.replace("Phone ", ""), y(ser[j][ser[j].length - 1]), c, ser[j][ser[j].length - 1]]); });
  labs.sort((p, q) => p[1] - q[1]); for (let i = 1; i < labs.length; i++) labs[i][1] = Math.max(labs[i][1], labs[i - 1][1] + 14);
  for (const [nm, yy, c, v] of labs) lines += `<text x="${W - R + 6}" y="${yy + 4}" font-size="11" fill="${c}">${nm} ${lakh(v)}</text>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = g + lines + `<line id="xh" y1="${T}" y2="${H - B}" stroke="var(--text-secondary)" visibility="hidden"/><rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" id="hit"/>`;
  const hit = svg.querySelector("#hit"), xh = svg.querySelector("#xh");
  hit.onmousemove = e => { const b = svg.getBoundingClientRect(); const px = (e.clientX - b.left) * W / b.width;
    const i = Math.max(0, Math.min(days.length - 1, Math.round((px - L) / (W - L - R) * (days.length - 1))));
    xh.setAttribute("x1", x(i)); xh.setAttribute("x2", x(i)); xh.setAttribute("visibility", "visible");
    tip(e, `<div class="t">${fmtD(days[i])}: balance</div><table>${LINES.map(([k, nm, c], j) => `<tr><td><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${c}"></span> ${nm}</td><td>${inr(ser[j][i])}</td></tr>`).join("")}</table>`); };
  hit.onmouseleave = () => { xh.setAttribute("visibility", "hidden"); hideTip(); };
  document.getElementById("ballegend").innerHTML = LINES.map(([k, nm, c]) => `<span><i style="background:${c}"></i>${nm}</span>`).join("");
}
document.getElementById("lin").onclick = () => { logScale = false; balance(); };
document.getElementById("log").onclick = () => { logScale = true; balance(); };

/* ---------- one section per phone x version: tiles, calendar, month table ---------- */
function section(ph, ver) {
  const R = RUNS[ph + "_" + ver], s = R.s;
  const el = document.createElement("details"); el.className = "run"; if (ver === "final") el.open = true;
  const lotsTxt = a => { const l = s.lots_used[a] || {}; return [3, 2, 1].filter(k => l[k]).map(k => `${l[k]} at ${k}`).join(", ") || "none"; };
  const tiles = `<div class="tile"><div class="name">Phone ${ph}: ${R.label}</div><div class="big ${s.profit >= 0 ? "pos" : "neg"}">${inr(R.start)} → ${inr(s.final)}</div>
    <table><tr><td>Profit</td><td>${sinr(s.profit)} (${s.return_pct}%)</td></tr>
    <tr><td>Max drawdown from peak</td><td>${inr(s.max_dd)} (${s.max_dd_pct}%)</td></tr>
    <tr><td>Biggest % fall</td><td>${s.worst_fall ? `${inr(s.worst_fall[2])} (${fmtD(s.worst_fall[0])}) → ${inr(s.worst_fall[3])} (${fmtD(s.worst_fall[1])})` : "–"}</td></tr>
    <tr><td>Lowest balance</td><td>${inr(s.lowest.balance)} on ${fmtD(s.lowest.day)}</td></tr>
    <tr><td>Worst / best day</td><td>${sinr(s.worst_day.pnl)} (${fmtD(s.worst_day.day)}) / ${sinr(s.best_day.pnl)} (${fmtD(s.best_day.day)})</td></tr>
    <tr><td>Worst / best month</td><td>${sinr(s.worst_month.pnl)} (${s.worst_month.month}) / ${sinr(s.best_month.pnl)} (${s.best_month.month})</td></tr>
    <tr><td>Losing months</td><td>${s.losing_months} of ${s.months}</td></tr>
    <tr><td>Winning days</td><td>${s.winning_days_pct}% of ${s.days_traded}</td></tr>
    <tr><td>MC: touches half the start / losing year</td><td>${(100 * s.mc.p_half).toFixed(1)}% / ${(100 * s.mc.p_losing_year).toFixed(2)}%</td></tr></table></div>`
   + ARMS.map(a => `<div class="tile"><div class="name">${NAME[a]}</div><div class="big ${s.by_arm[a].profit >= 0 ? "pos" : "neg"}">${sinr(s.by_arm[a].profit)}</div>
    <table><tr><td>Trades taken</td><td>${s.trades[a].toLocaleString("en-IN")}</td></tr>
    <tr><td>Win rate</td><td>${s.by_arm[a].win_pct}%</td></tr>
    <tr><td>Skipped (no cash for 1 lot)</td><td>${s.skipped_no_cash[a]}</td></tr>
    <tr><td>Fewer lots than wanted</td><td>${s.fewer_lots_than_wanted[a]}</td></tr>
    <tr><td>Lots used</td><td>${lotsTxt(a)}</td></tr></table></div>`).join("");
  el.innerHTML = `<summary>Phone ${ph} (${inr(R.start)}) · ${SHORT[ver]} · ${inr(R.start)} → ${inr(s.final)}</summary>
    <div class="tiles" style="margin-top:10px">${tiles}</div><div class="scale" style="margin-top:12px"></div><div class="months"></div>
    <h3 style="font-size:14px;margin:16px 0 8px">Month by month</h3><div class="card" style="overflow-x:auto"><table class="mt"></table></div>`;
  document.getElementById("runs").appendChild(el);
  calendar(R, el); monthTable(R, el);
}
function calendar(R, root) {
  const D = R.days, days = Object.keys(D).sort();
  const net = d => D[d] ? ARMS.reduce((s, a) => s + D[d][a][0], 0) : null;
  const v = days.map(d => Math.abs(net(d))).filter(x => x > 0).sort((p, q) => p - q);
  const q = f => v[Math.min(v.length - 1, Math.floor(f * v.length))] || 1; const b = [q(.2), q(.45), q(.7), q(.9)];
  const shade = x => { if (x === null) return ["var(--empty)", false]; const ax = Math.abs(x); if (ax < 50) return ["var(--zero)", false];
    const k = ax < b[0] ? 1 : ax < b[1] ? 2 : ax < b[2] ? 3 : ax < b[3] ? 4 : 5; return [`var(--${x > 0 ? "pos" : "neg"}-${k})`, k >= 4]; };
  root.querySelector(".scale").innerHTML = `<span class="lab">Loss</span>` + [5, 4, 3, 2, 1].map(k => `<span class="sw" style="background:var(--neg-${k})"></span>`).join("")
    + `<span class="sw" style="background:var(--zero)"></span>` + [1, 2, 3, 4, 5].map(k => `<span class="sw" style="background:var(--pos-${k})"></span>`).join("")
    + `<span class="lab">Profit · day steps at ${b.map(inr).join(", ")}</span>`;
  const el = root.querySelector(".months");
  const [y0, m0] = R.span.slice(0, 7).split("-").map(Number), [y1, m1] = R.span.slice(13, 20).split("-").map(Number);
  const mend = {}; for (const r of R.monthly) mend[r.month] = r;
  for (let y = y0, m = m0 - 1; y < y1 || (y === y1 && m <= m1 - 1); m === 11 ? (y++, m = 0) : m++) {
    const key0 = `${y}-${String(m + 1).padStart(2, "0")}`; const mr = mend[key0];
    const box = document.createElement("div"); box.className = "month"; const cells = [];
    const lead = (new Date(y, m, 1).getDay() + 6) % 7, nd = new Date(y, m + 1, 0).getDate();
    for (let i = 0; i < lead; i++) cells.push(`<div></div>`);
    for (let d = 1; d <= nd; d++) { const wd = new Date(y, m, d).getDay(), we = wd === 0 || wd === 6;
      const key = `${key0}-${String(d).padStart(2, "0")}`; const x = net(key); const [c, dark] = shade(x);
      if (we && x === null) { cells.push(`<div class="cell we"></div>`); continue; }
      cells.push(`<div class="cell${x !== null ? " trade" : ""}${we ? " we" : ""}${dark ? " dark" : ""}" data-d="${key}" style="background:${c}"><span class="dn">${d}</span>${x === null ? "" : `<span class="pv">${shortInr(x)}</span>`}</div>`); }
    box.innerHTML = `<div class="mh"><b>${MON[m]} ${y}</b><span class="${mr && mr.pnl > 0 ? "pos" : mr && mr.pnl < 0 ? "neg" : ""}">${mr ? sinr(mr.pnl) + " · end " + inr(mr.end) : "–"}</span></div>
      <div class="grid">${["M", "T", "W", "T", "F", "S", "S"].map(s => `<div class="dow">${s}</div>`).join("")}${cells.join("")}</div>`;
    el.appendChild(box); }
  el.querySelectorAll(".cell.trade").forEach(c => { c.onmousemove = e => { const r = D[c.dataset.d]; let tot = 0, tn = 0;
    const rows = ARMS.map(a => { tot += r[a][0]; tn += r[a][1]; return `<tr><td>${NAME[a]}</td><td>${r[a][1] ? r[a][1] + " tr, " + r[a][2] + " lots" : ""}</td><td>${r[a][1] ? sinr(r[a][0]) : "–"}</td></tr>`; }).join("");
    tip(e, `<div class="t">${fmtD(c.dataset.d)}</div><table>${rows}<tr><td><b>Total</b></td><td>${tn} tr</td><td><b>${sinr(tot)}</b></td></tr></table>`); };
    c.onmouseleave = hideTip; });
}
function monthTable(R, root) {
  const by = {}; for (const d in R.days) { const m = d.slice(0, 7); by[m] = by[m] || {R51: 0, R72: 0, LIQ: 0}; for (const a of ARMS) by[m][a] += R.days[d][a][0]; }
  const cell = v => `<td class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${sinr(v)}</td>`;
  let h = `<tr><th>Month</th><th>Trades</th><th>R51</th><th>R72</th><th>Liquidity</th><th>Month P&amp;L</th><th>Balance at month end</th></tr>`;
  for (const r of R.monthly) { const a = by[r.month] || {R51: 0, R72: 0, LIQ: 0};
    h += `<tr><td>${MON[+r.month.slice(5) - 1]} ${r.month.slice(0, 4)}</td><td>${r.trades}</td>${cell(a.R51)}${cell(a.R72)}${cell(a.LIQ)}${cell(r.pnl)}<td>${inr(r.end)}</td></tr>`; }
  root.querySelector("table.mt").innerHTML = h;
}
for (const ph of ["A", "B"]) for (const v of ORDER) section(ph, v);
balance(); addEventListener("resize", balance);
</script>
</body>
</html>
"""
