"""R202: build a self-contained HTML calendar of R51, R72 and Liquidity 15+5 day by day (20 Nov 2024 - 13 Nov 2026), from
~/.cache/iraalgo/r202/trades.json (r202trades.py). Writes research/hunt/r202_calendar/calendar.html. Daily totals only, no
trade-level rows, so no raw data goes into git. Plain-English notes, 30 Nov 2026.

    python3 research/hunt/r202_calendar/r202html.py
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
ARMS = ("R51", "R72", "LIQ")


def daily(trades: dict) -> dict:
    """{day: {arm: [net, trades, wins]}} rounded to rupees."""
    out = defaultdict(lambda: {a: [0.0, 0, 0] for a in ARMS})
    for arm in ARMS:
        for t in trades.get(arm, []):
            c = out[t["day"]][arm]
            c[0] += t["net"]
            c[1] += 1
            c[2] += t["net"] > 0
    return {d: {a: [round(v[0]), v[1], v[2]] for a, v in out[d].items()} for d in sorted(out)}


TITLE = "R51, R72 and Liquidity 15+5: every trading day, 20 Nov 2024 to 13 Nov 2026"
SUB = ("A backtest of the arms as the app runs them today: R186's engine, the app's exits (R51 and R72 with the R151 picker, "
       "breakeven at +10% and the Rs 500 step lock; Liquidity with breakeven at +10% or +Rs 1,000), real option prices, "
       "Zerodha charges, 1 lot. Signals are read on the index and only the option is bought. These are research numbers, "
       "not your account. Built 30 Nov 2026.")


def build(days: dict, title: str = TITLE, sub: str = SUB, extra: str = "") -> str:
    return (TEMPLATE.replace("__DATA__", json.dumps(days, separators=(",", ":"))).replace("__TITLE__", title)
            .replace("__SUB__", sub).replace("__EXTRA__", extra))


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
.viz-root {
  color-scheme: light;
  --surface-0: #ffffff; --surface-1: #ffffff; --border: #e4e4e0;
  --text-primary: #191919; --text-secondary: #666666; --grid: #ececea;
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --total: #191919;
  --pos-1: #cce3fd; --pos-2: #84b9f3; --pos-3: #338ced; --pos-4: #1b64be; --pos-5: #0e3d7e;
  --neg-1: #fbd5d5; --neg-2: #f4a3a3; --neg-3: #ec6b6b; --neg-4: #cc3a3b; --neg-5: #8f2223;
  --zero: #efefef; --empty: #fafaf8;
}

body { margin: 0; background: var(--surface-0); }
.viz-root { font-family: -apple-system, "Segoe UI", Roboto, sans-serif; color: var(--text-primary);
  background: var(--surface-0); padding: 20px; max-width: 1200px; margin: 0 auto; }
h1 { font-size: 21px; margin: 0 0 4px; }
h2 { font-size: 16px; margin: 26px 0 10px; }
.sub { color: var(--text-secondary); font-size: 13px; margin: 0 0 14px; line-height: 1.45; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.filters { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0 16px; align-items: center; }
.filters span { font-size: 13px; color: var(--text-secondary); margin-right: 4px; }
.filters button { font: inherit; font-size: 13px; padding: 6px 12px; border-radius: 999px; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface-1); color: var(--text-primary); }
.filters button[aria-pressed="true"] { background: var(--text-primary); color: var(--surface-1); border-color: var(--text-primary); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 10px; }
.tile { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
.tile .name { font-size: 13px; color: var(--text-secondary); display: flex; align-items: center; gap: 6px; }
.tile .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.tile .big { font-size: 24px; font-weight: 650; margin: 4px 0 6px; font-variant-numeric: tabular-nums; }
.tile table { font-size: 12px; color: var(--text-secondary); border-collapse: collapse; width: 100%; }
.tile td { padding: 1px 0; font-variant-numeric: tabular-nums; }
.tile td:last-child { text-align: right; color: var(--text-primary); }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--text-secondary); margin: 0 0 6px; flex-wrap: wrap; }
.legend i { display: inline-block; width: 14px; height: 3px; border-radius: 2px; vertical-align: middle; margin-right: 5px; }
#eq { width: 100%; height: 300px; display: block; }
.months { display: grid; grid-template-columns: repeat(auto-fill, minmax(310px, 1fr)); gap: 12px; }
.month { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 8px 10px 10px; }
.month .mh { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 6px; }
.month .mh b { font-weight: 600; }
.month .mh span { font-variant-numeric: tabular-nums; color: var(--text-secondary); }
.grid { display: grid; grid-template-columns: repeat(5, 1fr) 0.55fr 0.55fr; gap: 2px; }
.cell.we { aspect-ratio: auto; background: transparent; min-height: 24px; }
.cell.we.trade { outline: 1px dashed var(--text-secondary); }
.dow { font-size: 9px; color: var(--text-secondary); text-align: center; }
.cell { min-height: 40px; border-radius: 3px; background: var(--empty); position: relative; cursor: default; }
.cell.trade { cursor: pointer; }
.cell .dn { position: absolute; top: 1px; left: 3px; font-size: 8px; color: var(--text-secondary); }
.cell.dark .dn { color: #ffffffcc; }
.cell .pv { position: absolute; bottom: 3px; left: 0; right: 0; text-align: center; font-size: 10.5px; font-weight: 650; color: var(--text-primary); font-variant-numeric: tabular-nums; letter-spacing: -0.2px; }
.cell.dark .pv { color: #ffffff; }
.cell:hover { outline: 2px solid var(--text-primary); outline-offset: 0; }
.scale { display: flex; align-items: center; gap: 2px; font-size: 11px; color: var(--text-secondary); margin: 4px 0 12px; flex-wrap: wrap; }
.scale .sw { width: 22px; height: 12px; border-radius: 3px; }
.scale .lab { margin: 0 6px; }
#tip { position: fixed; pointer-events: none; background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; font-size: 12px; box-shadow: 0 4px 14px #0002;
  display: none; z-index: 10; min-width: 170px; }
#tip table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
#tip td { padding: 1px 4px; } #tip td:last-child { text-align: right; }
#tip .t { font-weight: 600; margin-bottom: 4px; }
table.mt { border-collapse: collapse; width: 100%; font-size: 12.5px; font-variant-numeric: tabular-nums; }
table.mt th, table.mt td { padding: 5px 8px; border-bottom: 1px solid var(--grid); text-align: right; }
table.mt th:first-child, table.mt td:first-child { text-align: left; }
table.mt th { color: var(--text-secondary); font-weight: 600; }
.pos { color: var(--pos-4); } .neg { color: var(--neg-4); }
.note { font-size: 12px; color: var(--text-secondary); line-height: 1.5; margin-top: 18px; }
</style>
</head>
<body>
<div class="viz-root">
<h1>__TITLE__</h1>
<p class="sub">__SUB__</p>
__EXTRA__

<div class="filters" role="group" aria-label="Arm">
  <span>Show:</span>
  <button data-arm="ALL" aria-pressed="true">All three</button>
  <button data-arm="R51" aria-pressed="false">R51 Donchian 20</button>
  <button data-arm="R72" aria-pressed="false">R72 Breadth Donchian</button>
  <button data-arm="LIQ" aria-pressed="false">Liquidity 15+5</button>
</div>

<div class="tiles" id="tiles"></div>

<h2>Running total</h2>
<div class="card">
  <div class="legend" id="eqlegend"></div>
  <svg id="eq" role="img" aria-label="Cumulative profit by arm"></svg>
</div>

<h2>Calendar <span style="font-weight:400;color:var(--text-secondary);font-size:13px" id="calarm"></span></h2>
<div class="scale" id="scale"></div>
<div class="months" id="months"></div>

<h2>Month by month</h2>
<div class="card" style="overflow-x:auto"><table class="mt" id="mtab"></table></div>

<p class="note">How to read it: blue days made money and red days lost it; the darker the colour, the bigger the amount.
Grey days had trades that summed to about zero, and blank days had no trade. Each day shows its profit or loss in the box (k = thousand, L = lakh); hover for each arm's numbers.
Weekend columns are narrow and stay empty, except for special sessions (Budget days on 1 Feb 2025 and 1 Feb 2026, and Diwali Muhurat trading), which show with a dashed outline. Drawdown is the largest fall from a previous high in the running total.</p>
</div>
<div id="tip"></div>

<script>
const DATA = __DATA__;
const ARMS = ["R51", "R72", "LIQ"];
const NAME = {R51: "R51 Donchian 20", R72: "R72 Breadth Donchian", LIQ: "Liquidity 15+5", ALL: "All three"};
const COL = {R51: "--s1", R72: "--s2", LIQ: "--s3", ALL: "--total"};
const days = Object.keys(DATA).sort();
const css = v => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(v).trim();
const inr = x => { const s = Math.round(Math.abs(x)).toString(); let r = s.slice(-3), rest = s.slice(0, -3);
  while (rest.length > 2) { r = rest.slice(-2) + "," + r; rest = rest.slice(0, -2); } if (rest) r = rest + "," + r;
  return (x < 0 ? "−" : "") + "₹" + r; };
const sinr = x => (x > 0 ? "+" : "") + inr(x);
function shortInr(x) { const a = Math.abs(x), s = x > 0 ? "+" : x < 0 ? "−" : "";
  return a >= 100000 ? s + (a / 100000).toFixed(1) + "L" : a >= 1000 ? s + (a / 1000).toFixed(1) + "k" : s + Math.round(a); }
let arm = "ALL";

function dayNet(d, a) { const r = DATA[d]; if (!r) return null;
  if (a === "ALL") { const n = ARMS.reduce((s, k) => s + r[k][1], 0); return n ? ARMS.reduce((s, k) => s + r[k][0], 0) : null; }
  return r[a][1] ? r[a][0] : null; }

function stats(a) {
  let net = 0, n = 0, w = 0, peak = 0, dd = 0, best = [null, -1e18], worst = [null, 1e18], up = 0, td = 0;
  for (const d of days) { const r = DATA[d]; const ks = a === "ALL" ? ARMS : [a];
    let dn = 0, dc = 0; for (const k of ks) { dn += r[k][0]; dc += r[k][1]; w += r[k][2]; }
    if (!dc) continue; n += dc; td++; net += dn; if (dn > 0) up++;
    peak = Math.max(peak, net); dd = Math.max(dd, peak - net);
    if (dn > best[1]) best = [d, dn]; if (dn < worst[1]) worst = [d, dn]; }
  return {net, n, w, dd, best, worst, up, td};
}

function tiles() {
  const el = document.getElementById("tiles"); el.innerHTML = "";
  for (const a of ["ALL", ...ARMS]) { const s = stats(a);
    const t = document.createElement("div"); t.className = "tile";
    if (arm !== "ALL" && a !== arm && a !== "ALL") t.style.opacity = .45;
    t.innerHTML = `<div class="name"><span class="dot" style="background:var(${COL[a]})"></span>${NAME[a]}</div>
      <div class="big ${s.net >= 0 ? "pos" : "neg"}">${sinr(s.net)}</div>
      <table><tr><td>Trades / win rate</td><td>${s.n.toLocaleString("en-IN")} / ${(100 * s.w / Math.max(1, s.n)).toFixed(1)}%</td></tr>
      <tr><td>Days traded / up days</td><td>${s.td} / ${(100 * s.up / Math.max(1, s.td)).toFixed(0)}%</td></tr>
      <tr><td>Max drawdown</td><td>${inr(-s.dd)}</td></tr>
      <tr><td>Best day</td><td>${sinr(s.best[1])} <span style="color:var(--text-secondary)">${fmtD(s.best[0])}</span></td></tr>
      <tr><td>Worst day</td><td>${sinr(s.worst[1])} <span style="color:var(--text-secondary)">${fmtD(s.worst[0])}</span></td></tr></table>`;
    el.appendChild(t); }
}
const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
function fmtD(d) { if (!d) return ""; const [y, m, dd] = d.split("-"); return `${+dd} ${MON[+m - 1]} ${y.slice(2)}`; }

/* ---------- running total (one y-axis, rupees) ---------- */
function equity() {
  const svg = document.getElementById("eq"); const W = svg.clientWidth || 1000, H = 300, L = 70, R = 92, T = 12, B = 28;
  const series = {}; const show = arm === "ALL" ? ["ALL", ...ARMS] : [arm];
  for (const a of show) { let c = 0; series[a] = days.map(d => (c += (a === "ALL" ? ARMS.reduce((s, k) => s + DATA[d][k][0], 0) : DATA[d][a][0]))); }
  let lo = 0, hi = 0; for (const a in series) for (const v of series[a]) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  const pad = (hi - lo) * .06 || 1; lo -= pad; hi += pad;
  const x = i => L + (W - L - R) * i / (days.length - 1), y = v => T + (H - T - B) * (hi - v) / (hi - lo);
  const step = niceStep((hi - lo) / 5); let g = "";
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step)
    g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="var(${v === 0 ? "--text-secondary" : "--grid"})" stroke-width="1"/>
      <text x="${L - 8}" y="${y(v) + 4}" font-size="11" text-anchor="end" fill="var(--text-secondary)">${lakh(v)}</text>`;
  let lastM = ""; days.forEach((d, i) => { const m = d.slice(0, 7); if (m !== lastM && +d.slice(5, 7) % 3 === 1) {
    g += `<text x="${x(i)}" y="${H - 8}" font-size="11" text-anchor="middle" fill="var(--text-secondary)">${MON[+d.slice(5, 7) - 1]} ${d.slice(2, 4)}</text>`; } lastM = m; });
  let lines = "", labs = [];
  for (const a of show) { const p = series[a].map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    lines += `<path d="${p}" fill="none" stroke="var(${COL[a]})" stroke-width="${a === "ALL" ? 2.5 : 2}" stroke-linejoin="round"/>`;
    labs.push([a, y(series[a][series[a].length - 1])]); }
  labs.sort((p, q) => p[1] - q[1]); for (let i = 1; i < labs.length; i++) labs[i][1] = Math.max(labs[i][1], labs[i - 1][1] + 14);
  for (const [a, yy] of labs) lines += `<text x="${W - R + 6}" y="${yy + 4}" font-size="11" fill="var(--text-primary)">${a === "ALL" ? "Total" : a === "LIQ" ? "Liquidity" : a}</text>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = g + lines + `<line id="xh" y1="${T}" y2="${H - B}" stroke="var(--text-secondary)" stroke-width="1" visibility="hidden"/>
    <rect x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" id="hit"/>`;
  const hit = svg.querySelector("#hit"), xh = svg.querySelector("#xh");
  hit.onmousemove = e => { const b = svg.getBoundingClientRect(); const px = (e.clientX - b.left) * W / b.width;
    const i = Math.max(0, Math.min(days.length - 1, Math.round((px - L) / (W - L - R) * (days.length - 1))));
    xh.setAttribute("x1", x(i)); xh.setAttribute("x2", x(i)); xh.setAttribute("visibility", "visible");
    tip(e, `<div class="t">${fmtD(days[i])}: running total</div><table>${show.map(a => `<tr><td><span class="dot" style="display:inline-block;width:8px;height:8px;border-radius:50%;background:var(${COL[a]})"></span> ${a === "ALL" ? "Total" : NAME[a]}</td><td>${sinr(series[a][i])}</td></tr>`).join("")}</table>`); };
  hit.onmouseleave = () => { xh.setAttribute("visibility", "hidden"); hideTip(); };
  document.getElementById("eqlegend").innerHTML = show.map(a => `<span><i style="background:var(${COL[a]})"></i>${a === "ALL" ? "Total of the three" : NAME[a]}</span>`).join("");
}
function niceStep(r) { const p = Math.pow(10, Math.floor(Math.log10(r))); const f = r / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; }
function lakh(v) { return Math.abs(v) >= 1e5 ? (v / 1e5).toFixed(Math.abs(v) >= 1e6 ? 0 : 1) + "L" : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(0) + "k" : v.toFixed(0); }

/* ---------- calendar ---------- */
function bins(a) { const v = days.map(d => Math.abs(dayNet(d, a) ?? 0)).filter(x => x > 0).sort((p, q) => p - q);
  const q = f => v[Math.min(v.length - 1, Math.floor(f * v.length))] || 1; return [q(.2), q(.45), q(.7), q(.9)]; }
function shade(x, b) { if (x === null) return ["var(--empty)", false]; const ax = Math.abs(x);
  if (ax < 50) return ["var(--zero)", false];
  const k = ax < b[0] ? 1 : ax < b[1] ? 2 : ax < b[2] ? 3 : ax < b[3] ? 4 : 5;
  return [`var(--${x > 0 ? "pos" : "neg"}-${k})`, k >= 4]; }
function calendar() {
  const b = bins(arm); const el = document.getElementById("months"); el.innerHTML = "";
  document.getElementById("calarm").textContent = "· " + NAME[arm];
  const sc = document.getElementById("scale");
  sc.innerHTML = `<span class="lab">Loss</span>` + [5, 4, 3, 2, 1].map(k => `<span class="sw" style="background:var(--neg-${k})" title="loss"></span>`).join("")
    + `<span class="sw" style="background:var(--zero)"></span>` + [1, 2, 3, 4, 5].map(k => `<span class="sw" style="background:var(--pos-${k})"></span>`).join("")
    + `<span class="lab">Profit</span><span class="lab">· day steps at ${b.map(v => inr(v)).join(", ")}</span><span class="sw" style="background:var(--empty);border:1px solid var(--border)"></span><span class="lab">no trade</span>`;
  const first = new Date(days[0] + "T00:00:00"), last = new Date(days[days.length - 1] + "T00:00:00");
  for (let y = first.getFullYear(), m = first.getMonth(); y < last.getFullYear() || (y === last.getFullYear() && m <= last.getMonth()); m === 11 ? (y++, m = 0) : m++) {
    const box = document.createElement("div"); box.className = "month";
    let mnet = 0, any = false; const cells = [];
    const d1 = new Date(y, m, 1), nd = new Date(y, m + 1, 0).getDate();
    const lead = (d1.getDay() + 6) % 7;   // Mon = 0 ... Sun = 6; weekends show only when there was a special session
    for (let i = 0; i < lead; i++) cells.push(`<div></div>`);
    for (let d = 1; d <= nd; d++) { const dt = new Date(y, m, d), wd = dt.getDay(), we = wd === 0 || wd === 6;
      const key = `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      const v = dayNet(key, arm); if (v !== null) { mnet += v; any = true; }
      const [c, dark] = shade(v, b);
      if (we && v === null) { cells.push(`<div class="cell we"></div>`); continue; }
      const pv = v === null ? "" : `<span class="pv">${shortInr(v)}</span>`;
      cells.push(`<div class="cell${v !== null ? " trade" : ""}${we ? " we" : ""}${dark ? " dark" : ""}" data-d="${key}" style="background:${c}"><span class="dn">${d}</span>${pv}</div>`); }
    box.innerHTML = `<div class="mh"><b>${MON[m]} ${y}</b><span class="${mnet > 0 ? "pos" : mnet < 0 ? "neg" : ""}">${any ? sinr(mnet) : "–"}</span></div>
      <div class="grid">${["M", "T", "W", "T", "F", "S", "S"].map(s => `<div class="dow">${s}</div>`).join("")}${cells.join("")}</div>`;
    el.appendChild(box); }
  el.querySelectorAll(".cell.trade").forEach(c => { c.onmousemove = e => { const d = c.dataset.d, r = DATA[d];
    let tot = 0, tn = 0; const rows = ARMS.map(a => { tot += r[a][0]; tn += r[a][1];
      return `<tr style="${arm !== "ALL" && a !== arm ? "opacity:.5" : ""}"><td><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:var(${COL[a]})"></span> ${a === "LIQ" ? "Liquidity" : a}</td><td>${r[a][1] ? r[a][1] + " tr" : ""}</td><td>${r[a][1] ? sinr(r[a][0]) : "–"}</td></tr>`; }).join("");
    tip(e, `<div class="t">${new Date(d + "T00:00:00").toLocaleDateString("en-IN", {weekday: "short", day: "numeric", month: "short", year: "numeric"})}</div>
      <table>${rows}<tr style="border-top:1px solid var(--border)"><td><b>Total</b></td><td>${tn} tr</td><td><b>${sinr(tot)}</b></td></tr></table>`); };
    c.onmouseleave = hideTip; });
}

/* ---------- month table ---------- */
function monthTable() {
  const by = {}; for (const d of days) { const m = d.slice(0, 7); by[m] = by[m] || {R51: [0, 0], R72: [0, 0], LIQ: [0, 0]};
    for (const a of ARMS) { by[m][a][0] += DATA[d][a][0]; by[m][a][1] += DATA[d][a][1]; } }
  const cell = v => `<td class="${v > 0 ? "pos" : v < 0 ? "neg" : ""}">${sinr(v)}</td>`;
  let h = `<tr><th>Month</th><th>R51 (trades)</th><th>R51</th><th>R72 (trades)</th><th>R72</th><th>Liquidity (trades)</th><th>Liquidity</th><th>Total</th></tr>`;
  const tot = {R51: [0, 0], R72: [0, 0], LIQ: [0, 0]};
  for (const m of Object.keys(by).sort()) { const r = by[m]; let t = 0;
    h += `<tr><td>${MON[+m.slice(5) - 1]} ${m.slice(0, 4)}</td>` + ARMS.map(a => { t += r[a][0]; tot[a][0] += r[a][0]; tot[a][1] += r[a][1]; return `<td>${r[a][1]}</td>${cell(r[a][0])}`; }).join("") + cell(t) + `</tr>`; }
  h += `<tr style="font-weight:650"><td>Total</td>` + ARMS.map(a => `<td>${tot[a][1]}</td>${cell(tot[a][0])}`).join("") + cell(ARMS.reduce((s, a) => s + tot[a][0], 0)) + `</tr>`;
  document.getElementById("mtab").innerHTML = h;
}

const tipEl = document.getElementById("tip");
function tip(e, html) { tipEl.innerHTML = html; tipEl.style.display = "block";
  const w = tipEl.offsetWidth, h = tipEl.offsetHeight; let x = e.clientX + 14, y = e.clientY + 14;
  if (x + w > innerWidth - 8) x = e.clientX - w - 14; if (y + h > innerHeight - 8) y = e.clientY - h - 14;
  tipEl.style.left = x + "px"; tipEl.style.top = y + "px"; }
function hideTip() { tipEl.style.display = "none"; }

function render() { tiles(); equity(); calendar(); }
document.querySelectorAll(".filters button").forEach(b => b.onclick = () => {
  arm = b.dataset.arm; document.querySelectorAll(".filters button").forEach(x => x.setAttribute("aria-pressed", x === b)); render(); });
addEventListener("resize", equity);
render(); monthTable();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    d = daily(json.loads(SRC.read_text()))
    (HERE / "calendar.html").write_text(build(d))
    print(len(d), "days")
