"""R212 page: two_phones.html (white background; each day's P&L written inside its calendar box, as R202's calendar).
Built by r212account.py from results/results.json's numbers and the day totals (no trade-level rows, no raw data).
The style sheet is R202's (r202html.TEMPLATE's <style> block), reused. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r202_calendar"))
import r202html as R202H  # noqa: E402

STYLE = re.search(r"<style>(.*?)</style>", R202H.TEMPLATE, re.S).group(1)
LINES = (("A_today3_main", "Phone A, today's app (lots 3)", "#257de0"), ("A_new_main", "Phone A, new rules", "#00b894"),
         ("B_today3_main", "Phone B, today's app (lots 3)", "#f47230"), ("B_new_main", "Phone B, new rules", "#8a5cd6"))
ORDER = ("today3_main", "new_main", "today1_main", "today3_full", "today1_full")
SHORT = {"today3_main": "Today's app, lots 3", "new_main": "New rules", "today1_main": "Today's app, lots 1",
         "today3_full": "Today's app, lots 3, from Nov 2024", "today1_full": "Today's app, lots 1, from Nov 2024"}


def inr(x: float) -> str:
    s = f"{abs(round(x)):,}"
    # Indian grouping
    n = str(abs(round(x)))
    if len(n) > 3:
        head, tail = n[:-3], n[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("−" if x < 0 else "") + "₹" + s


def fmt_month(m: str) -> str:
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{mon[int(m[5:7]) - 1]} {m[:4]}"


def phone_card(doc: dict, ph: str) -> str:
    runs = doc["runs"]
    start = runs[f"{ph}_today3_main"]["start"]
    rows = ""
    for rid in ORDER:
        s = runs[f"{ph}_{rid}"]
        rows += (f"<tr><td>{SHORT[rid]}</td><td>{inr(s['final'])}</td><td class=\"{'pos' if s['profit'] >= 0 else 'neg'}\">"
                 f"{inr(s['profit'])}</td><td>{inr(s['max_dd'])} ({s['max_dd_pct']}%)</td>"
                 + (f"<td>{inr(s['lowest']['balance'])} <span class=muted>{s['lowest']['day']}</span></td>"
                    if s['lowest']['balance'] < s['start'] else "<td>never below the start</td>") +
                 f"<td class=neg>{inr(s['worst_month']['pnl'])} <span class=muted>{fmt_month(s['worst_month']['month'])}</span></td>"
                 f"<td>{sum(s['skipped_no_cash'].values())}</td><td>{100 * s['mc']['p_half']:.1f}%</td>"
                 f"<td>{100 * s['mc']['p_losing_year']:.1f}%</td></tr>")
    return (f"<div class=card style=\"margin-bottom:12px\"><h3 style=\"margin:0 0 6px;font-size:16px\">Phone {ph}: starts with "
            f"{inr(start)} (its own Zerodha account)</h3><div style=\"overflow-x:auto\"><table class=mt><tr><th>Version</th>"
            f"<th>End balance</th><th>Profit</th><th>Max drawdown (from peak)</th><th>Lowest balance</th><th>Worst month</th>"
            f"<th>Skipped (no cash)</th><th>MC: touches half the start</th><th>MC: losing year</th></tr>{rows}</table></div>"
            f"<p class=muted style=\"margin:6px 0 0\">Rows 1-3: 1 Apr 2025 - 13 Nov 2026. Rows 4-5: 20 Nov 2024 - 13 Nov 2026 "
            f"(today's app only; the new rules' gate and sizing were trained on Nov 2024 - Mar 2025).</p></div>")


def path_note(r: dict) -> str:
    f = lambda k: inr(r[k]["final"])
    return ("<li><b>Lots setting 3 is a coin toss on the path.</b> The same trades give very different ends depending on the "
            f"start and the capital: lots 3 from 1 Apr 2025 ends {f('A_today3_main')} on phone A but {f('B_today3_main')} on "
            f"phone B; from 20 Nov 2024 it ends {f('A_today3_full')} on phone A and {f('B_today3_full')} on phone B. A run of "
            "losses at 3 lots shrinks the account until it can only buy 1 lot or nothing, and it misses the recovery. Lots "
            f"setting 1 ends {f('A_today1_main')} / {f('B_today1_main')} (A / B, from Apr 2025) with smaller falls.</li>")


def build(doc: dict, days: dict) -> str:
    data = {}
    for k, s in doc["runs"].items():
        data[k] = dict(label=s["label"], phone=s["phone"], start=s["start"], span=s["span"], balance=s["balance"],
                       monthly=s["monthly"], days=days[k],
                       s={x: s[x] for x in ("final", "profit", "return_pct", "max_dd", "max_dd_pct", "lowest", "worst_day",
                                            "best_day", "worst_month", "best_month", "trades", "skipped_no_cash",
                                            "fewer_lots_than_wanted", "lots_used", "profit_by_arm", "winning_days_pct",
                                            "days_traded", "losing_months", "months", "years", "mc", "worst_fall",
                                            "win_trades_pct")})
    html = (TEMPLATE.replace("__STYLE__", STYLE).replace("__CARDS__", phone_card(doc, "A") + phone_card(doc, "B"))
            .replace("__DATA__", json.dumps(data, separators=(",", ":")))
            .replace("__LINES__", json.dumps(LINES)).replace("__ORDER__", json.dumps(ORDER))
            .replace("__SHORT__", json.dumps(SHORT)).replace("__PATH__", path_note(doc["runs"])))
    return html


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Two phones, two accounts: R51 + R72 + Liquidity 15+5 every day</title>
<style>__STYLE__
.muted { color: var(--text-secondary); font-size: 12px; }
.notes { border: 1px solid var(--neg-2); background: #fff8f6; border-radius: 10px; padding: 12px 16px; font-size: 13px; line-height: 1.5; }
.notes li { margin: 3px 0; }
.alert { border: 1px solid var(--border); border-left: 4px solid var(--s2); border-radius: 8px; padding: 10px 14px; font-size: 13px; margin: 0 0 14px; }
#bal { width: 100%; height: 340px; display: block; }
.sel { display: flex; gap: 6px; flex-wrap: wrap; margin: 8px 0; align-items: center; }
.sel span { font-size: 13px; color: var(--text-secondary); margin-right: 4px; }
.sel button { font: inherit; font-size: 13px; padding: 6px 12px; border-radius: 999px; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface-1); color: var(--text-primary); }
.sel button[aria-pressed="true"] { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
</style>
</head>
<body>
<div class="viz-root">
<h1>Two phones, two accounts: R51, R72 and Liquidity 15+5 together every day</h1>
<p class="sub">Boss, 1 Dec 2026: "suppose application is installed on 2 mobile, 1 with 1 lakh and 2 with 50k as a capital, so i want
to run all 3 strategies at once every day, and check some results". A backtest, research only: phone A starts with ₹1,00,000 and
phone B with ₹50,000; each runs all three arms from one cash pool, intraday, with the app's cash rule (buy the lots setting if the
free cash pays, else fewer, else skip), compounding. Costs at the primary 2x (twice the slippage, real Zerodha charges, brokerage
once per order, each trade priced at its own lot count). Signals are read on the index; only the option is bought. Built 1 Dec 2026.</p>
<div class="alert"><b>Two phones need two Zerodha accounts.</b> Each phone here is its own account with its own cash. Two phones
logged in to ONE account would both act on every signal and place every trade twice (double the lots, double the risk, and each
app's cash check would not see the other's orders).</div>

__CARDS__

<h2>Running balance (1 Apr 2025 - 13 Nov 2026)</h2>
<div class="card">
  <div class="legend" id="ballegend"></div>
  <svg id="bal" role="img" aria-label="Running balance of the four accounts"></svg>
  <div class="muted">Scale: <button id="lin" style="font:inherit;font-size:12px">rupees</button> <button id="log" style="font:inherit;font-size:12px">log (equal % steps)</button></div>
</div>

<h2>Calendar and details</h2>
<div class="sel" id="selph" role="group" aria-label="Phone"><span>Phone:</span></div>
<div class="sel" id="selv" role="group" aria-label="Version"><span>Version:</span></div>
<div class="tiles" id="tiles"></div>
<div class="scale" id="scale" style="margin-top:12px"></div>
<div class="months" id="months"></div>
<h2>Month by month <span class="muted" id="mlab"></span></h2>
<div class="card" style="overflow-x:auto"><table class="mt" id="mtab"></table></div>

<h2>Read this first</h2>
<div class="notes"><ul>
<li><b>Research numbers, not a promise.</b> They come from past prices; the future will differ. Real fills, missed signals,
app or network failures and Zerodha's own limits are not in them.</li>
<li><b>In-sample window.</b> These trades were studied and tuned on the same months. "Today's app" settings (the R151 picker, the
locks) and the new rules were all chosen after looking at this period, so the results flatter them.</li>
<li><b>R51 and R72 lost money in every year 2021 - 2024</b> on data they had never seen (R210 for R51, R211 U for R72). The profit
here comes from Nov 2024 - Nov 2026 only.</li>
<li><b>The new rules failed the research gates</b> (R209: R51 V3; R211 C / W: the R72 combination, joint BH min q 0.148, not priced
on 2021 - 24). They are shown because Boss asked; they are not proven.</li>
<li><b>R72 combination has no stop</b> in the research (lock 1500/1000, 90 minutes). The app adds a disaster stop; it is not
modelled here (R211 X has no priced result), so a crash day could lose more or less than shown.</li>
<li><b>Not modelled:</b> the cheaper-strike step when cash is short (a skip here may have been a cheaper buy in the app);
fills on bigger orders beyond the engine's volume buckets (3-lot orders on thin strikes may fill worse); the daily loss limit, kill
switch and day lock (they would cut some bad days short).</li>
<li><b>Monte Carlo</b> resamples the account's rupee day P&L (10,000 paths). It ignores that P&L grows with the balance, so it is a
rough guide, not a probability you can rely on. Drawdown is measured on day-end balances; intraday dips are deeper.</li>
__PATH__
<li>Sample sizes are in the tiles (trades per arm and sessions). Calendar: blue days made money, red lost it; the amount is in each box
(k = thousand, L = lakh).</li>
</ul></div>
</div>
<div id="tip"></div>

<script>
const RUNS = __DATA__;
const LINES = __LINES__;
const ORDER = __ORDER__;
const SHORT = __SHORT__;
const ARMS = ["R51", "R72", "LIQ"];
const NAME = {R51: "R51 Donchian 20", R72: "R72 Breadth Donchian", LIQ: "Liquidity 15+5"};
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

/* ---------- running balance: four lines ---------- */
let logScale = false;
function balance() {
  const svg = document.getElementById("bal"); const W = svg.clientWidth || 1000, H = 340, L = 64, R = 150, T = 12, B = 28;
  const days = RUNS[LINES[0][0]].balance.map(r => r[0]);
  const ser = LINES.map(([k]) => RUNS[k].balance.map(r => r[1]));
  const f = v => logScale ? Math.log10(Math.max(v, 1000)) : v;
  let lo = Infinity, hi = -Infinity; for (const s of ser) for (const v of s) { lo = Math.min(lo, f(v)); hi = Math.max(hi, f(v)); }
  lo = Math.min(lo, f(0.4e5)); const pad = (hi - lo) * .05; lo = logScale ? lo - pad : Math.max(0, lo - pad); hi += pad;
  const x = i => L + (W - L - R) * i / (days.length - 1), y = v => T + (H - T - B) * (hi - f(v)) / (hi - lo);
  let g = "";
  const ticks = [];
  if (logScale) { for (const v of [25e3, 5e4, 1e5, 2e5, 5e5, 1e6, 2e6, 5e6, 1e7, 2e7, 5e7]) if (f(v) >= lo && f(v) <= hi) ticks.push(v); }
  else { const st = niceStep((hi - lo) / 5); for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) ticks.push(v); }
  for (const v of ticks) g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(--grid)"/><text x="${L - 8}" y="${y(v) + 4}" font-size="11" text-anchor="end" fill="var(--text-secondary)">${lakh(v)}</text>`;
  let lastM = ""; days.forEach((d, i) => { const m = d.slice(0, 7); if (m !== lastM && +d.slice(5, 7) % 3 === 1)
    g += `<text x="${x(i)}" y="${H - 8}" font-size="11" text-anchor="middle" fill="var(--text-secondary)">${MON[+d.slice(5, 7) - 1]} ${d.slice(2, 4)}</text>`; lastM = m; });
  let lines = "", labs = [];
  LINES.forEach(([k, nm, c], j) => { const p = ser[j].map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    lines += `<path d="${p}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/>`;
    labs.push([nm, y(ser[j][ser[j].length - 1]), c, ser[j][ser[j].length - 1]]); });
  labs.sort((p, q) => p[1] - q[1]); for (let i = 1; i < labs.length; i++) labs[i][1] = Math.max(labs[i][1], labs[i - 1][1] + 14);
  for (const [nm, yy, c, v] of labs) lines += `<text x="${W - R + 6}" y="${yy + 4}" font-size="11" fill="${c}">${nm.replace("Phone ", "").replace(", today's app (lots 3)", " today").replace(", new rules", " new")} ${lakh(v)}</text>`;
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

/* ---------- selected run: tiles, calendar, month table ---------- */
let ph = "A", ver = "today3_main";
function sel() {
  const a = document.getElementById("selph"), b = document.getElementById("selv");
  a.innerHTML = "<span>Phone:</span>" + ["A", "B"].map(p => `<button data-p="${p}" aria-pressed="${p === ph}">Phone ${p} (${inr(RUNS[p + "_today3_main"].start)})</button>`).join("");
  b.innerHTML = "<span>Version:</span>" + ORDER.map(v => `<button data-v="${v}" aria-pressed="${v === ver}">${SHORT[v]}</button>`).join("");
  a.querySelectorAll("button").forEach(x => x.onclick = () => { ph = x.dataset.p; sel(); show(); });
  b.querySelectorAll("button").forEach(x => x.onclick = () => { ver = x.dataset.v; sel(); show(); });
}
function show() {
  const R = RUNS[ph + "_" + ver], s = R.s;
  const lotsTxt = a => { const l = s.lots_used[a] || {}; return [3, 2, 1].filter(k => l[k]).map(k => `${l[k]} at ${k}`).join(", ") || "none"; };
  const t = document.getElementById("tiles");
  t.innerHTML = `<div class="tile"><div class="name">Phone ${ph}: ${R.label}</div><div class="big ${s.profit >= 0 ? "pos" : "neg"}">${inr(R.start)} → ${inr(s.final)}</div>
    <table><tr><td>Window</td><td>${R.span}</td></tr><tr><td>Profit</td><td>${sinr(s.profit)} (${s.return_pct}%)</td></tr>
    <tr><td>Max drawdown from peak</td><td>${inr(s.max_dd)} (${s.max_dd_pct}%)</td></tr>
    <tr><td>Biggest % fall</td><td>${s.worst_fall ? `${inr(s.worst_fall[2])} (${fmtD(s.worst_fall[0])}) → ${inr(s.worst_fall[3])} (${fmtD(s.worst_fall[1])})` : "–"}</td></tr>
    <tr><td>Lowest balance</td><td>${inr(s.lowest.balance)} on ${fmtD(s.lowest.day)}</td></tr>
    <tr><td>Worst / best day</td><td>${sinr(s.worst_day.pnl)} (${fmtD(s.worst_day.day)}) / ${sinr(s.best_day.pnl)} (${fmtD(s.best_day.day)})</td></tr>
    <tr><td>Worst / best month</td><td>${sinr(s.worst_month.pnl)} (${s.worst_month.month}) / ${sinr(s.best_month.pnl)} (${s.best_month.month})</td></tr>
    <tr><td>Losing months</td><td>${s.losing_months} of ${s.months}</td></tr>
    <tr><td>Winning days</td><td>${s.winning_days_pct}% of ${s.days_traded}</td></tr>
    <tr><td>MC: touches half the start / losing year</td><td>${(100 * s.mc.p_half).toFixed(1)}% / ${(100 * s.mc.p_losing_year).toFixed(1)}%</td></tr></table></div>`
   + ARMS.map(a => `<div class="tile"><div class="name">${NAME[a]}</div><div class="big ${s.profit_by_arm[a] >= 0 ? "pos" : "neg"}">${sinr(s.profit_by_arm[a])}</div>
    <table><tr><td>Trades taken</td><td>${s.trades[a].toLocaleString("en-IN")}</td></tr>
    <tr><td>Skipped (no cash for 1 lot)</td><td>${s.skipped_no_cash[a]}</td></tr>
    <tr><td>Fewer lots than wanted</td><td>${s.fewer_lots_than_wanted[a]}</td></tr>
    <tr><td>Lots used</td><td>${lotsTxt(a)}</td></tr></table></div>`).join("");
  calendar(R); monthTable(R);
}
function calendar(R) {
  const D = R.days, days = Object.keys(D).sort();
  const net = d => D[d] ? ARMS.reduce((s, a) => s + D[d][a][0], 0) : null;
  const v = days.map(d => Math.abs(net(d))).filter(x => x > 0).sort((p, q) => p - q);
  const q = f => v[Math.min(v.length - 1, Math.floor(f * v.length))] || 1; const b = [q(.2), q(.45), q(.7), q(.9)];
  const shade = x => { if (x === null) return ["var(--empty)", false]; const ax = Math.abs(x); if (ax < 50) return ["var(--zero)", false];
    const k = ax < b[0] ? 1 : ax < b[1] ? 2 : ax < b[2] ? 3 : ax < b[3] ? 4 : 5; return [`var(--${x > 0 ? "pos" : "neg"}-${k})`, k >= 4]; };
  document.getElementById("scale").innerHTML = `<span class="lab">Loss</span>` + [5, 4, 3, 2, 1].map(k => `<span class="sw" style="background:var(--neg-${k})"></span>`).join("")
    + `<span class="sw" style="background:var(--zero)"></span>` + [1, 2, 3, 4, 5].map(k => `<span class="sw" style="background:var(--pos-${k})"></span>`).join("")
    + `<span class="lab">Profit · day steps at ${b.map(inr).join(", ")}</span>`;
  const el = document.getElementById("months"); el.innerHTML = "";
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
    const rows = ARMS.map(a => { tot += r[a][0]; tn += r[a][1]; return `<tr><td>${a === "LIQ" ? "Liquidity" : a}</td><td>${r[a][1] ? r[a][1] + " tr, " + r[a][2] + " lots" : ""}</td><td>${r[a][1] ? sinr(r[a][0]) : "–"}</td></tr>`; }).join("");
    tip(e, `<div class="t">${fmtD(c.dataset.d)}</div><table>${rows}<tr><td><b>Total</b></td><td>${tn} tr</td><td><b>${sinr(tot)}</b></td></tr></table>`); };
    c.onmouseleave = hideTip; });
}
function monthTable(R) {
  document.getElementById("mlab").textContent = `· Phone ${ph}, ${R.label}`;
  const by = {}; for (const d in R.days) { const m = d.slice(0, 7); by[m] = by[m] || {R51: 0, R72: 0, LIQ: 0}; for (const a of ARMS) by[m][a] += R.days[d][a][0]; }
  const cell = v => `<td class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${sinr(v)}</td>`;
  let h = `<tr><th>Month</th><th>Trades</th><th>R51</th><th>R72</th><th>Liquidity</th><th>Month P&amp;L</th><th>Balance at month end</th></tr>`;
  for (const r of R.monthly) { const a = by[r.month] || {R51: 0, R72: 0, LIQ: 0};
    h += `<tr><td>${MON[+r.month.slice(5) - 1]} ${r.month.slice(0, 4)}</td><td>${r.trades}</td>${cell(a.R51)}${cell(a.R72)}${cell(a.LIQ)}${cell(r.pnl)}<td>${inr(r.end)}</td></tr>`; }
  document.getElementById("mtab").innerHTML = h;
}
sel(); show(); balance(); addEventListener("resize", balance);
</script>
</body>
</html>
"""
