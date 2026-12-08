"""R212 final (Boss, 1 Dec 2026: "provide me final results of 3 strategies with 2 phones"). Research only.

The two phones of R212 (each its own Zerodha account; phone A Rs 1,00,000, phone B Rs 50,000; all three arms from one cash
pool, intraday, the app's cash rule: the lots wanted if the free cash pays, else fewer, else skip; compounding; whole lots;
the primary 2x: R186's SLIP2 with the lock levels at SLIP2, each lot count priced by its own engine, brokerage per order),
re-run with Boss's FINAL rule set - what the app runs with all three switches on:
- R51 V3 (R209 live_variants V3: lock 1000/500, -30% stop, 45 min, breadth15 >= 4), always 1 lot. As R212's "new rules".
- R72 combination (R211 W: lock 1500/1000, 90 min, f_ret5 gate, 2 lots or 1 by the r15 score), lots setting 3 so never
  above 2. The app's -80% disaster stop is left out of the prices: R211 X found it changes no trade (0 of 1,298, Rs 0).
- Liquidity K75 (R213 C row C-K75-FK-SLR-1lot-rw: lock 750/250, 30 min, 1-ITM, the app's index exits dropped, fk_semi30
  gate, the LR r15 app skip, re-walked), always 1 lot. Its trade nets at 1 lot are R213 C's own (r212fliq.py rebuilds the
  row through C's code, 591 trades, Rs 1,96,136, asserted). There is no 2-lot version. R213 Y (app-exact repricing) did not
  exist on 1 Dec 2026, so C's prices are used.
For comparison: R212's "today's app" at lots 1, and R212's earlier "new rules" (R51 V3, R72 combination, Liquidity as the
app runs it today at lots 3).

Window 1 Apr 2025 - 13 Nov 2026 (R72's gate / sizing and Liquidity K75's gate / skip have no out-of-fold choice before
that). Liquidity K75's gate threshold and skip model are R213 C's per-block frozen choices: T1 (Apr - Dec 2025) fitted on
20 Nov 2024 - late Mar 2025, T2 (Jan - Jun 2026) on 20 Nov 2024 - late Dec 2025, T3 (Jul - 13 Nov 2026) on 20 Nov 2024 -
late Jun 2026.

    OMP_NUM_THREADS=1 python3 research/hunt/r212_two_phones/final/r212fliq.py    # once: -> ~/.cache/iraalgo/r212/final/
    python3 research/hunt/r212_two_phones/final/r212final.py                     # -> final/results/results.json, final.html

Signal source: the index (each arm's own break on the index); only options are bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
R212_DIR = HERE.parent
ROOT = R212_DIR.parents[2]
for p in (str(R212_DIR), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r212account as A  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r212/final").expanduser()
LIQ_FILE = CACHE / "liq_k75.npz"
SPAN = A.MAIN
SETTING = 3


def k75_rows(span=SPAN, path: Path = LIQ_FILE) -> list:
    """Liquidity K75: R213 C's re-walked trades, 1 lot each (want = 1 whatever the lots setting)."""
    z = np.load(path)
    out = []
    for i in range(len(z["net"])):
        d = str(z["day"][i])
        if not A._in(d, span):
            continue
        out.append(dict(arm="LIQ", day=d, er=int(z["er"][i]), want=1,
                        opts={1: dict(net=float(z["net"][i]), cost=float(z["real_e"][i] * z["qty"][i]), xr=int(z["xr"][i]))}))
    return out


def final_rows(span=SPAN) -> list:
    """R51 V3 (1 lot) and R72 combination (2 / 1, capped at the setting) as R212's new rules, plus Liquidity K75 (1 lot)."""
    return [r for r in A.new_rows(span, SETTING) if r["arm"] != "LIQ"] + k75_rows(span)


RUNS = {   # id: (label, builder)
    "final": ("FINAL rules: R51 V3 1 lot, R72 combination 2/1, Liquidity K75 1 lot (lots setting 3)", final_rows),
    "new": ("R212's earlier new rules: R51 V3 1 lot, R72 combination 2/1, Liquidity as today at lots 3",
            lambda: A.new_rows(SPAN, SETTING)),
    "today1": ("Today's app, lots setting 1", lambda: A.today_rows(SPAN, 1)),
}


def arm_stats(res: dict) -> dict:
    out = {}
    for a in A.ARMS:
        x = [t["net_k"] for t in res["trades"] if t["arm"] == a]
        out[a] = dict(trades=len(x), win_pct=round(100 * float(np.mean([v > 0 for v in x])), 1) if x else None,
                      profit=round(sum(x)), avg=round(sum(x) / len(x)) if x else None)
    return out


def run_all() -> tuple:
    out, days = {}, {}
    sess = A.sessions(SPAN)
    for rid, (label, build) in RUNS.items():
        rows = build()
        for ph, start in A.PHONES.items():
            res = A.simulate(rows, start)
            assert all(t["lots_k"] <= t["want"] <= SETTING for t in res["trades"])
            assert res["min_free_after_buy"] is None or res["min_free_after_buy"] >= -1e-6
            s = A.summary(res, start, sess)
            s.update(label=label, span=f"{SPAN[0]} - {SPAN[1]}", phone=ph, source_trades=len(rows),
                     source_by_arm={a: sum(r["arm"] == a for r in rows) for a in A.ARMS}, by_arm=arm_stats(res))
            out[f"{ph}_{rid}"] = s
            days[f"{ph}_{rid}"] = A.daily_by_arm(res)
    return out, days


def main():
    res, days = run_all()
    liq = json.loads((CACHE / "liq_k75.json").read_text())
    doc = dict(
        study="R212 final: two phones, two accounts, Boss's final rule set (research only)",
        written="1 Dec 2026", boss="provide me final results of 3 strategies with 2 phones",
        accounts="Each phone its own Zerodha account and its own cash (two phones on one account would trade everything twice).",
        costs="2x primary: R186 SLIP2, lock levels at SLIP2, dated Zerodha charges on the k-lot quantity, brokerage once per order; "
              "R72's 2-lot trades priced by the engine at 2 lots",
        window=f"{SPAN[0]} - {SPAN[1]}", lots_setting=SETTING,
        rules=dict(R51="R209 V3: lock 1000/500, -30% stop, 45 min, breadth15 >= 4; always 1 lot",
                   R72="R211 W combination: lock 1500/1000, no stop in the prices (the -80% disaster stop changes 0 of 1,298 "
                       "trades, R211 X), 90 min, f_ret5 >= block q33, 2 lots or 1 by the r15 score",
                   LIQ="R213 C-K75-FK-SLR-1lot-rw: lock 750/250, no stop, 30 min, 1-ITM, index exits dropped, fk_semi30 >= "
                       "block median, L_skip_lr_r15_app, re-walked; always 1 lot"),
        liq_source=dict(liq, note="R213 C's own nets (cnets / r213esim at SLIP2, 1 lot), rebuilt and asserted by "
                                  "r212fliq.py; R213 Y (app-exact repricing) did not exist, so not used",
                        frozen="per-block frozen gate threshold and skip model (T1 fitted 20 Nov 2024 - late Mar 2025, "
                               "T2 to late Dec 2025, T3 to late Jun 2026)"),
        runs=res,
        not_modelled=["the cheaper-strike step (a skip may have been a cheaper buy)",
                      "fills and market impact beyond the engine's volume buckets",
                      "the daily loss limit, kill switch, day lock and Stop for today",
                      "entry charges reducing the free cash at the buy (they are in each trade's net)",
                      "Liquidity K75's exit as the app will code it (R213 C's research engine; no app-exact repricing yet)",
                      "the funds / fresh-bar / opposing-wick / stale-history switches (off by default)"])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.json").write_text(json.dumps(doc, indent=1, default=float))
    sys.path.insert(0, str(HERE))
    import r212fhtml as H
    (HERE / "final.html").write_text(H.build(doc, days))
    for k, s in res.items():
        print(k, s["final"], s["profit"], s["max_dd"], s["max_dd_pct"], s["lowest"], s["worst_day"], s["worst_month"]["pnl"],
              s["best_month"]["pnl"], s["trades"], s["skipped_no_cash"], s["by_arm"], s["winning_days_pct"],
              s["mc"]["p_half"], s["mc"]["p_losing_year"])


if __name__ == "__main__":
    main()
