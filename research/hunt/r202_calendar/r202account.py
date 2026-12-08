"""R202 account view (Boss, 30 Nov 2026: "Try 50k as capital, and keep lot size as 3 in setting ... And make it compound, like
use profit as a capital in next trades").

One shared account runs R51, R72 and Liquidity 15+5 together, using the trades in ~/.cache/iraalgo/r202/trades.json (the app's
exits, 1-lot nets and fills, from r202trades.py).

The rules, as the app applies them (Boss's 4 Nov rule):
- The lots setting is 3. A live buy takes 3 lots if the free cash pays for them, else 2, else 1. It never takes more than
  the setting.
- Free cash = the starting capital + every rupee won or lost so far (compounding) - the premium tied up in positions
  still open (all three arms share one account; a buy pays the full premium).
- A trade that cannot pay for even 1 lot is skipped and counted. The app's cheaper-strike step (up to 3 strikes further
  out) is NOT modelled: it would need those strikes priced. A skipped trade is therefore a slight understatement.
- Net at k lots = k x (1-lot net + B) - B. Here B = Rs 47.20 is the round trip's brokerage (Rs 20 a side + 18% GST), which
  Zerodha charges per order, not per lot. Every other charge scales with the quantity.
- Slippage is the 1-lot fill's. A larger order may fill a little worse on thin strikes; this is not modelled.
- Entries and exits are processed in time order. Positions exiting at or before a new entry's minute are booked first.
  On a tie, Liquidity is entered first, then R72, then R51.
- Everything is intraday: all positions close the same day.

"compound": free cash includes the profit so far. "fixed": free cash always starts from Rs 50,000 (profit is set aside),
for comparison.

    python3 research/hunt/r202_calendar/r202account.py            # writes calendar_50k.html and results/account.json

Signal source: the index. Only options are bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
START = 50_000.0
LOTS = 3
BROKERAGE_RT = 47.20
ORDER = {"LIQ": 0, "R72": 1, "R51": 2}


def lots_for(free: float, cost_one: float, setting: int = LOTS) -> int:
    """The most lots, up to the setting, whose premium the free cash pays for; 0 when not even one."""
    if not (cost_one > 0) or not math.isfinite(cost_one) or free < cost_one:
        return 0
    return int(min(setting, math.floor(free / cost_one)))


def net_at(net_one: float, k: int) -> float:
    return 0.0 if k <= 0 else k * (net_one + BROKERAGE_RT) - BROKERAGE_RT


def simulate(trades: dict, start: float = START, setting: int = LOTS, compound: bool = True) -> dict:
    """Walk every trade of every arm in time order through one account. Returns the sized trades, the skipped count, and
    the day-end account values."""
    rows = []
    for arm, tr in trades.items():
        for t in tr:
            rows.append(dict(t, arm=arm))
    rows.sort(key=lambda t: (t["day"], t["er"], ORDER[t["arm"]]))
    realised, open_pos, out, skipped = 0.0, [], [], Counter()
    for t in rows:
        still = []
        for p in open_pos:       # book exits at or before this entry
            if (p["day"], p["xr"]) <= (t["day"], t["er"]):
                realised += p["net_k"]
            else:
                still.append(p)
        open_pos = still
        tied = sum(p["cost_k"] for p in open_pos)
        free = (start + (realised if compound else min(realised, 0.0))) - tied
        cost_one = t["rE"] * t["qty"]
        k = lots_for(free, cost_one, setting)
        if k == 0:
            skipped[t["arm"]] += 1
            continue
        s = dict(t, lots_k=k, cost_k=k * cost_one, net_k=net_at(t["net"], k), free=free)
        out.append(s)
        open_pos.append(s)
    realised += sum(p["net_k"] for p in open_pos)
    return dict(trades=out, skipped=dict(skipped), final=start + realised)


def daily(sized: list) -> dict:
    from r202html import ARMS
    d = defaultdict(lambda: {a: [0.0, 0, 0] for a in ARMS})
    for t in sized:
        c = d[t["day"]][t["arm"]]
        c[0] += t["net_k"]
        c[1] += 1
        c[2] += t["net_k"] > 0
    return {k: {a: [round(v[0]), v[1], v[2]] for a, v in d[k].items()} for k in sorted(d)}


def summary(res: dict, start: float = START) -> dict:
    tr = res["trades"]
    by_day = defaultdict(float)
    for t in tr:
        by_day[t["day"]] += t["net_k"]
    eq, peak, dd, ddp, low, pk_day, worst = start, start, 0.0, 0.0, (start, ""), "", ("", "", 0.0, 0.0)
    for d in sorted(by_day):
        eq += by_day[d]
        if eq > peak:
            peak, pk_day = eq, d
        dd = max(dd, peak - eq)
        if (peak - eq) / peak > ddp:
            ddp, worst = (peak - eq) / peak, (pk_day, d, peak, eq)
        if eq < low[0]:
            low = (eq, d)
    lots = Counter(t["lots_k"] for t in tr)
    return dict(final=round(res["final"]), profit=round(res["final"] - start), trades=len(tr),
                skipped=res["skipped"], lots={str(k): lots[k] for k in sorted(lots)},
                max_dd=round(dd), max_dd_pct=round(100 * ddp, 1), low=[round(low[0]), low[1]],
                worst_fall=[worst[0], worst[1], round(worst[2]), round(worst[3])],
                by_arm={a: round(sum(t["net_k"] for t in tr if t["arm"] == a)) for a in ("R51", "R72", "LIQ")})


def main():
    import sys
    sys.path.insert(0, str(HERE))
    import r202html as H
    trades = json.loads(SRC.read_text())
    res = {m: simulate(trades, compound=(m == "compound")) for m in ("compound", "fixed")}
    sm = {m: summary(r) for m, r in res.items()}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "account.json").write_text(json.dumps(sm, indent=1))
    c, f = sm["compound"], sm["fixed"]
    sub = ("One shared account of Rs 50,000 runs R51, R72 and Liquidity 15+5 together, with the lots setting at 3. Each buy "
           "takes 3 lots if the free cash pays for them, else 2, else 1 (Boss's 4 Nov rule). Free cash = Rs 50,000 + every "
           "rupee won or lost so far (compounding) - the premium still tied up in open positions. A trade that cannot pay "
           "for 1 lot is skipped; the app's cheaper-strike step is not modelled. Same trades as the 1-lot calendar: the "
           "app's exits, real option prices, Zerodha charges. Research numbers, not your account. Built 30 Nov 2026.")
    extra = (f'<div class="card" style="margin:6px 0 4px;display:flex;gap:28px;flex-wrap:wrap;font-size:13px">'
             f'<div>Start<br><b style="font-size:20px">₹50,000</b></div>'
             f'<div>End (13 Nov 2026)<br><b style="font-size:20px">₹{c["final"]:,}</b></div>'
             f'<div>Max drawdown<br><b style="font-size:20px">₹{c["max_dd"]:,} ({c["max_dd_pct"]}%)</b></div>'
             f'<div>Trades at 3 / 2 / 1 lots<br><b style="font-size:20px">{c["lots"].get("3", 0):,} / {c["lots"].get("2", 0):,} / '
             f'{c["lots"].get("1", 0):,}</b></div>'
             f'<div>Skipped (no cash for 1 lot)<br><b style="font-size:20px">{sum(c["skipped"].values()):,}</b></div>'
             f'<div style="flex-basis:100%;color:var(--neg-4)">Warning: the account rose to ₹{c["worst_fall"][2]:,} by '
             f'{c["worst_fall"][0]}, then fell to ₹{c["worst_fall"][3]:,} by {c["worst_fall"][1]}, a fall of '
             f'{c["max_dd_pct"]}% in about six weeks, at 3 lots. A slightly worse run would have left too little cash to '
             f'keep trading. Without compounding (profit set aside, cash fixed at ₹50,000) it ends at ₹{f["final"]:,}.</div></div>')
    html = H.build(daily(res["compound"]["trades"]), title="₹50,000 account, lots setting 3, compounding: R51, R72 and "
                   "Liquidity 15+5, 20 Nov 2024 to 13 Nov 2026", sub=sub, extra=extra)
    html = html.replace("Running total</h2>", "Running total (profit on top of the ₹50,000)</h2>")
    (HERE / "calendar_50k.html").write_text(html)
    print(json.dumps(sm, indent=1))


if __name__ == "__main__":
    main()
