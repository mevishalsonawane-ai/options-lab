"""R212 (Boss, 1 Dec 2026: "suppose application is installed on 2 mobile, 1 with 1 lakh and 2 with 50k as a capital, so i
want to run all 3 strategies at once every day, and check some results"). Research only.

Two phones, each with its OWN Zerodha account (two phones logged in to ONE account would place every trade twice: both
apps see the same signal and both send the order). Phone A starts with Rs 1,00,000, phone B with Rs 50,000. Each runs
R51 Donchian 20, R72 Breadth Donchian and Liquidity 15+5 together every day from one cash pool, intraday.

The cash rule is the app's (Boss's 4 Nov rule, as R202's r202account.py): the lots setting L; a buy takes L lots if the
free cash pays for them, else fewer, else it is skipped (counted). Free cash = start + every rupee won or lost so far
(compounding) - the premium tied up in positions still open. Trades are walked in time order; positions that exit at or
before a new entry's minute are booked first; on a tie Liquidity enters first, then R72, then R51.

Two app versions, both at the primary 2x (R186's SLIP2, the lock levels at SLIP2), each trade's net taken from its own
engine at the k-lot quantity (charges on that quantity, brokerage once per order, the k-lot order's slippage bucket):
1. "Today's app": R202's trades (the app's walk and exits; R151 picker on R51 / R72). k = 1, 2, 3 priced by r212price.py
   (R186's engine). Lots setting 3 (as R202) and 1.
2. "With the new rules": R51 V3 (R209 live_variants: lock 1000/500, -30% stop, 45 min, breadth15 >= 4; always 1 lot;
   R209 C's E engine at SLIP2, ~/.cache/iraalgo/r209/C/live_variants_xr.npz), R72 combination (R211 W: lock 1500/1000, no
   stop, 90 min, f_ret5 gate, 2 lots or 1 by the r15 score; E's engine at 1 and 2 lots, ~/.cache/iraalgo/r211/W/), and
   Liquidity unchanged from today's app at lots setting 3. Only Apr 2025 - 13 Nov 2026 (the R72 gate and sizing have
   no out-of-fold model before Apr 2025; their training months were Nov 2024 - Mar 2025).
No arm here needed the linear formula net_k = k x (net1 + B) - B (B = Rs 47.20); it is kept for the tests and the check.

The cheaper-strike step (up to 3 strikes further out when the cash is short) is NOT modelled: a skip here may have been a
cheaper buy in the app. Entry charges are paid out of the exit's net (the free cash is not reduced by them at the buy).

    python3 research/hunt/r212_two_phones/r212account.py      # -> results/results.json, two_phones.html

Signal source: the index (each arm's own break on the index); only options are bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
sys.path.insert(0, str(HUNT / "r202_calendar"))
import r202account as R202  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()
ORDER = R202.ORDER                     # LIQ, R72, R51 on a tie
BROKERAGE_RT = R202.BROKERAGE_RT       # Rs 47.20 a round trip, per order
ARMS = ("R51", "R72", "LIQ")
PHONES = {"A": 100_000.0, "B": 50_000.0}
MAIN = (date(2025, 4, 1), date(2026, 11, 13))
FULL = (date(2024, 11, 20), date(2026, 11, 13))
V3 = "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"
MC_N, YEAR_DAYS = 10_000, 248


# ================================================================================================ the account
def net_linear(net1: float, k: int, b: float = BROKERAGE_RT) -> float:
    """The per-order brokerage formula (R202): k lots = k x (1-lot net + B) - B."""
    return R202.net_at(net1, k) if b == BROKERAGE_RT else (0.0 if k <= 0 else k * (net1 + b) - b)


def choose_lots(free: float, want: int, opts: dict) -> int:
    """The app's rule: the most lots up to `want` (never above the lots setting) that the free cash pays for; 0 = skip.
    The count comes from R202's lots_for on the 1-lot premium; then, as the k-lot fill can be a little dearer, it steps
    down while the k-lot premium is more than the free cash (so the free cash never goes negative)."""
    if want <= 0 or 1 not in opts:
        return 0
    k = R202.lots_for(free, opts[1]["cost"], want)
    while k > 0 and (k not in opts or not (opts[k]["cost"] <= free)):
        k -= 1
    return k


def simulate(rows: list, start: float, compound: bool = True) -> dict:
    """rows: dict(arm, day 'YYYY-MM-DD', er (entry minute), want (lots wanted, already capped at the setting),
    opts {k: dict(net, cost, xr)}). Returns the sized trades, skips and cuts by arm, the lowest free cash seen."""
    rows = sorted(rows, key=lambda t: (t["day"], t["er"], ORDER[t["arm"]]))
    realised, open_pos, out = 0.0, [], []
    skipped, cut = Counter(), Counter()
    min_free = math.inf
    for t in rows:
        still = []
        for p in open_pos:
            if (p["day"], p["xr"]) <= (t["day"], t["er"]):
                realised += p["net_k"]
            else:
                still.append(p)
        open_pos = still
        tied = sum(p["cost_k"] for p in open_pos)
        free = (start + (realised if compound else min(realised, 0.0))) - tied
        k = choose_lots(free, int(t["want"]), t["opts"])
        if k == 0:
            skipped[t["arm"]] += 1
            continue
        if k < t["want"]:
            cut[t["arm"]] += 1
        o = t["opts"][k]
        s = dict(arm=t["arm"], day=t["day"], er=int(t["er"]), xr=int(o["xr"]), lots_k=k, want=int(t["want"]),
                 cost_k=float(o["cost"]), net_k=float(o["net"]), free=free)
        min_free = min(min_free, free - s["cost_k"])
        out.append(s)
        open_pos.append(s)
    realised += sum(p["net_k"] for p in open_pos)
    return dict(trades=out, skipped=dict(skipped), cut=dict(cut), final=start + realised,
                min_free_after_buy=None if min_free == math.inf else min_free)


# ================================================================================================ the trades
def _in(day: str, span) -> bool:
    return span[0] <= date.fromisoformat(day) <= span[1]


def today_rows(span, setting: int, arms=ARMS) -> list:
    """Today's app: R202's trades with their k-lot SLIP2 nets (r212price.py), want = the lots setting."""
    ref = json.loads((CACHE / "r202" / "trades.json").read_text())
    z = np.load(CACHE / "r212" / "today_lots.npz")
    out = []
    for arm in arms:
        for i, t in enumerate(ref[arm]):
            if not _in(t["day"], span):
                continue
            opts = {k: dict(net=float(z[f"{arm}_net_s2_{k}"][i]),
                            cost=float(z[f"{arm}_rE_s2_{k}"][i] * z[f"{arm}_qty_s2_{k}"][i]),
                            xr=int(z[f"{arm}_xr_s2_{k}"][i])) for k in range(1, setting + 1)}
            out.append(dict(arm=arm, day=t["day"], er=int(z[f"{arm}_er_s2_1"][i]), want=setting, opts=opts))
    return out


def new_rows(span, liq_setting: int = 3) -> list:
    """With the new rules: R51 V3 (1 lot), R72 combination (2 or 1 lots by its sizing, never above the setting of 3),
    Liquidity as today's app at its lots setting."""
    import pandas as pd
    out = []
    g = pd.read_parquet(CACHE / "r209" / "G" / "trades.parquet")
    z = np.load(CACHE / "r209" / "C" / "live_variants_xr.npz")
    net, xr = z[V3 + "|net"], z[V3 + "|xr"]
    b15 = g.f_breadth15.to_numpy(float)
    gate = np.isnan(b15) | (b15 >= 4)                    # a missing breadth15 is taken (R209 G's keep)
    e2 = g.entry_2x.to_numpy(float)
    for i in np.flatnonzero(gate & np.isfinite(net)):
        d = str(g.day.iat[i])
        if not _in(d, span):
            continue
        px = e2[i] if np.isfinite(e2[i]) else float(g.rE.iat[i])
        out.append(dict(arm="R51", day=d, er=int(g.er.iat[i]), want=1,
                        opts={1: dict(net=float(net[i]), cost=float(px * g.qty.iat[i]), xr=int(xr[i]))}))
    w = pd.read_parquet(CACHE / "r211" / "W" / "trades.parquet")
    c = np.load(CACHE / "r211" / "W" / "combo_lots_slip2.npz")
    lots = (w.gate.to_numpy(float) * w["size"].to_numpy(float)) * (w.blk != "pre").to_numpy()
    for i in np.flatnonzero(lots > 0):
        d = str(w.day.iat[i])
        if not _in(d, span):
            continue
        want = int(min(lots[i], 3))
        opts = {k: dict(net=float(c[f"net_{k}"][i]), cost=float(c[f"rE_{k}"][i] * c["qty1"][i] * k), xr=int(c[f"xr_{k}"][i]))
                for k in (1, 2) if np.isfinite(c[f"net_{k}"][i])}
        out.append(dict(arm="R72", day=d, er=int(c["ef_1"][i]), want=want, opts=opts))
    out += today_rows(span, liq_setting, arms=("LIQ",))
    return out


def sessions(span) -> list:
    """Trading days in the span: every day any arm's source trade list has (R51 trades nearly every session)."""
    ref = json.loads((CACHE / "r202" / "trades.json").read_text())
    return sorted({t["day"] for a in ARMS for t in ref[a] if _in(t["day"], span)})


# ================================================================================================ the numbers
def mc_year(day_pnl: np.ndarray, n: int = MC_N, days: int = YEAR_DAYS, seed: int = 4) -> float:
    """The chance a year of `days` sessions, resampled with replacement from the day P&Ls (no-trade days 0), ends <= 0."""
    x = np.asarray(day_pnl, float)
    rng = np.random.default_rng(seed)
    return round(float((x[rng.integers(0, len(x), size=(n, days))].sum(axis=1) <= 0).mean()), 4)


def summary(res: dict, start: float, sess: list) -> dict:
    from research.validation import robust as RB
    tr = res["trades"]
    by_day = defaultdict(float)
    for t in tr:
        by_day[t["day"]] += t["net_k"]
    series = np.array([by_day.get(d, 0.0) for d in sess])
    eq, peak, pk_day = start, start, sess[0]
    dd, ddp, fall, low = 0.0, 0.0, None, (start, sess[0])
    bal = []
    for d, v in zip(sess, series):
        eq += v
        bal.append(eq)
        if eq > peak:
            peak, pk_day = eq, d
        if peak - eq > dd:
            dd = peak - eq
        if (peak - eq) / peak > ddp:
            ddp, fall = (peak - eq) / peak, [pk_day, d, round(peak), round(eq)]
        if eq < low[0]:
            low = (eq, d)
    months = defaultdict(lambda: dict(pnl=0.0, trades=0))
    for t in tr:
        m = months[t["day"][:7]]
        m["pnl"] += t["net_k"]
        m["trades"] += 1
    mt, run = [], start
    for m in sorted({d[:7] for d in sess}):
        p = months[m]["pnl"] if m in months else 0.0
        run += p
        mt.append(dict(month=m, pnl=round(p), trades=months[m]["trades"] if m in months else 0, end=round(run)))
    years = defaultdict(float)
    for d, v in zip(sess, series):
        years[d[:4]] += v
    traded = [d for d in sess if d in by_day]
    lots = {a: dict(Counter(t["lots_k"] for t in tr if t["arm"] == a)) for a in ARMS}
    worst_day = min(by_day.items(), key=lambda kv: kv[1]) if by_day else (None, 0.0)
    best_day = max(by_day.items(), key=lambda kv: kv[1]) if by_day else (None, 0.0)
    mc = RB.mc_days(series, n=MC_N, start_capital=start, floor=start / 2)
    return dict(
        start=round(start), final=round(res["final"]), profit=round(res["final"] - start),
        return_pct=round(100 * (res["final"] - start) / start, 1),
        max_dd=round(dd), max_dd_pct=round(100 * ddp, 1), worst_fall=fall,
        lowest=dict(balance=round(low[0]), day=low[1]),
        worst_day=dict(day=worst_day[0], pnl=round(worst_day[1])), best_day=dict(day=best_day[0], pnl=round(best_day[1])),
        worst_month=min(mt, key=lambda r: r["pnl"]), best_month=max(mt, key=lambda r: r["pnl"]),
        losing_months=sum(r["pnl"] < 0 for r in mt), months=len(mt),
        trades={a: sum(t["arm"] == a for t in tr) for a in ARMS}, skipped_no_cash={a: res["skipped"].get(a, 0) for a in ARMS},
        fewer_lots_than_wanted={a: res["cut"].get(a, 0) for a in ARMS}, lots_used=lots,
        win_trades_pct=round(100 * float(np.mean([t["net_k"] > 0 for t in tr])), 1) if tr else None,
        profit_by_arm={a: round(sum(t["net_k"] for t in tr if t["arm"] == a)) for a in ARMS},
        sessions=len(sess), days_traded=len(traded),
        winning_days_pct=round(100 * float(np.mean([by_day[d] > 0 for d in traded])), 1) if traded else None,
        years={y: round(v) for y, v in sorted(years.items())},
        min_free_after_buy=None if res["min_free_after_buy"] is None else round(res["min_free_after_buy"]),
        mc=dict(method="robust.mc_days: the account's day P&L in rupees over every session (0 on no-trade days), "
                       "resampled with replacement, same length, 10,000 paths; p_half = chance the balance touches half "
                       "the start; p_losing_year = chance 248 resampled sessions sum to <= 0",
                p_half=mc["p_hit_floor"], p_loss_whole_span=mc["p_loss"], dd_p50=mc["dd_p50"], dd_p95=mc["dd_p95"],
                final_p5=mc["final_p5"], final_p50=mc["final_p50"], p_losing_year=mc_year(series)),
        monthly=mt, balance=[[d, round(b)] for d, b in zip(sess, bal)])


def daily_by_arm(res: dict) -> dict:
    d = defaultdict(lambda: {a: [0.0, 0, 0] for a in ARMS})
    for t in res["trades"]:
        c = d[t["day"]][t["arm"]]
        c[0] += t["net_k"]
        c[1] += 1
        c[2] += t["lots_k"]
    return {k: {a: [round(v[0]), v[1], v[2]] for a, v in d[k].items()} for k in sorted(d)}


RUNS = {   # id: (label, builder, span, lots setting shown)
    "today3_main": ("Today's app, lots setting 3", lambda: today_rows(MAIN, 3), MAIN),
    "today1_main": ("Today's app, lots setting 1", lambda: today_rows(MAIN, 1), MAIN),
    "new_main": ("With the new rules (R51 V3 1 lot, R72 combination 2/1, Liquidity 3)", lambda: new_rows(MAIN, 3), MAIN),
    "today3_full": ("Today's app, lots setting 3, from 20 Nov 2024", lambda: today_rows(FULL, 3), FULL),
    "today1_full": ("Today's app, lots setting 1, from 20 Nov 2024", lambda: today_rows(FULL, 1), FULL),
}


def run_all() -> dict:
    out, days = {}, {}
    for rid, (label, build, span) in RUNS.items():
        rows = build()
        sess = sessions(span)
        for ph, start in PHONES.items():
            res = simulate(rows, start)
            s = summary(res, start, sess)
            s.update(label=label, span=f"{span[0]} - {span[1]}", phone=ph, source_trades=len(rows))
            out[f"{ph}_{rid}"] = s
            days[f"{ph}_{rid}"] = daily_by_arm(res)
    return out, days


def checks() -> dict:
    """The linear formula vs the engine at k lots (how much the per-order formula would overstate bigger orders)."""
    ref = json.loads((CACHE / "r202" / "trades.json").read_text())
    z = np.load(CACHE / "r212" / "today_lots.npz")
    out = {}
    for a in ARMS:
        n1 = z[f"{a}_net_s2_1"]
        out[a] = {f"k{k}": dict(engine=round(float(z[f"{a}_net_s2_{k}"].sum())),
                                linear=round(float(sum(net_linear(x, k) for x in n1))))
                  for k in (1, 2, 3)}
        out[a]["trades"] = len(ref[a])
        out[a]["net_1x_1lot"] = round(sum(t["net"] for t in ref[a]))
    return out


def main():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    res, days = run_all()
    par = json.loads((CACHE / "r212" / "today_parity.json").read_text())
    doc = dict(study="R212: two phones, two accounts, R51 + R72 + Liquidity 15+5 every day (research only)",
               written="1 Dec 2026", boss=("suppose application is installed on 2 mobile, 1 with 1 lakh and 2 with 50k as a "
                                          "capital, so i want to run all 3 strategies at once every day, and check some results"),
               accounts=("Each phone its own Zerodha account and its own cash. Two phones on ONE account would place every "
                         "trade twice (both apps act on the same signal)."),
               costs="2x primary: R186 SLIP2 (1.001 / 0.999 / 0.998, two half-spread ticks), lock levels at SLIP2, dated "
                     "Zerodha charges on the k-lot quantity, brokerage once per order, the k-lot order's slippage bucket",
               parity=par, engine_vs_linear=checks(), runs=res,
               not_modelled=["the cheaper-strike step (a skip may have been a cheaper buy)",
                             "partial fills and the market impact of orders beyond the engine's volume buckets",
                             "R72's disaster stop (the research combination has no stop; R211 X has no priced result)",
                             "entry charges reducing the free cash at the buy (they are in each trade's net)"])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.json").write_text(json.dumps(doc, indent=1, default=float))
    import r212html as H
    (HERE / "two_phones.html").write_text(H.build(doc, days))
    keys = ("final", "profit", "max_dd", "max_dd_pct", "lowest", "worst_day", "worst_month", "trades", "skipped_no_cash")
    for k, s in res.items():
        print(k, {x: s[x] for x in keys}, s["mc"]["p_half"], s["mc"]["p_losing_year"])


if __name__ == "__main__":
    main()
