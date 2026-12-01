"""R212 final4 (Boss, 1 Dec 2026: "also R52"): R212 final's two phones with R52 Open outside value as a fourth strategy.
Research only.

Everything is R212 final's (research/hunt/r212_two_phones/final/r212final.py and r212account.py, imported, not copied):
phone A Rs 1,00,000 and phone B Rs 50,000, each its own Zerodha account; one cash pool per phone, intraday; the app's cash
rule (the lots wanted if the free cash pays, else fewer, else skip); compounding; whole lots; the primary 2x (R186 SLIP2 with
the lock levels at SLIP2 for R51 / R72 / Liquidity); brokerage per order; 1 Apr 2025 - 13 Nov 2026; lots setting 3.

Two versions per phone:
- FINAL3: R212 final's "final" run unchanged (R51 V3 1 lot, R72 combination 2 / 1, Liquidity K75 1 lot). Asserted equal
  to final/results/results.json (A Rs 18,77,760, B Rs 17,07,262).
- FINAL4: FINAL3 + R52 with its step-lock switch on (1 lot, -30% stop, R207 rupee step lock 1,000 / 500, 90 min, 1-ITM),
  R207's own nets at 2x with Amendment C fills (r212f4r52.py; 859 trades, +Rs 2,36,984 at 1 lot, R207's reported number).
  R52 buys 1 lot whatever the lots setting (the app's rule: never more than 1).
Same-minute entries are taken in the order LIQ, R72, R51, R52 (R52's several indices at 09:20 in R207's index order). R212's
account code knows three arms; it is run with R52 added to its arm list and tie order (_four_arms), which changes nothing for
rows without R52 (FINAL3 is checked to the rupee).

    python3 research/hunt/r212_two_phones/final4/r212f4r52.py     # once: -> ~/.cache/iraalgo/r212/final4/
    python3 research/hunt/r212_two_phones/final4/r212final4.py    # -> final4/results/results.json, final4.html

Signal source: the index (each arm's own break on the index; R52's value area and 09:20 open); only options are bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FINAL = HERE.parent / "final"
R212_DIR = HERE.parent
ROOT = R212_DIR.parents[2]
for p in (str(FINAL), str(R212_DIR), str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r212account as A  # noqa: E402
import r212final as F  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r212/final4").expanduser()
R52_FILE = CACHE / "r52_steplock.npz"
ARMS4 = ("R51", "R72", "LIQ", "R52")
ORDER4 = {"LIQ": 0, "R72": 1, "R51": 2, "R52": 3}
EXPECT3 = {"A": 1_877_760, "B": 1_707_262}


@contextlib.contextmanager
def _four_arms():
    """R212's account code with R52 added to its arm list and same-minute order (restored afterwards)."""
    old = A.ARMS, A.ORDER
    A.ARMS, A.ORDER = ARMS4, ORDER4
    try:
        yield
    finally:
        A.ARMS, A.ORDER = old


def r52_rows(span=F.SPAN, path: Path = R52_FILE) -> list:
    """R52 step lock: R207's trades, 1 lot each (want = 1 whatever the lots setting); cost = the fill premium x qty."""
    z = np.load(path)
    out = []
    for i in range(len(z["net"])):
        d = str(z["day"][i])
        if not A._in(d, span):
            continue
        out.append(dict(arm="R52", day=d, er=int(z["er"][i]), want=1,
                        opts={1: dict(net=float(z["net"][i]), cost=float(z["real_e"][i] * z["qty"][i]), xr=int(z["xr"][i]))}))
    return out


def final4_rows(span=F.SPAN) -> list:
    return F.final_rows(span) + r52_rows(span)


RUNS = {
    "final3": ("FINAL3: R51 V3 1 lot, R72 combination 2/1, Liquidity K75 1 lot (lots setting 3)", F.final_rows),
    "final4": ("FINAL4: FINAL3 + R52 step lock 1 lot (lots setting 3)", final4_rows),
}


def arm_stats(res: dict) -> dict:
    out = {}
    for a in ARMS4:
        x = [t["net_k"] for t in res["trades"] if t["arm"] == a]
        out[a] = dict(trades=len(x), win_pct=round(100 * float(np.mean([v > 0 for v in x])), 1) if x else None,
                      profit=round(sum(x)), avg=round(sum(x) / len(x)) if x else None)
    return out


def sessions(rows, span=F.SPAN) -> list:
    """R212's trading days (A.sessions), plus any day only R52 traded (counted in the results)."""
    base = A.sessions(span)
    return sorted(set(base) | {r["day"] for r in rows})


def run_all() -> tuple:
    out, days, extra = {}, {}, {}
    base_sess = A.sessions(F.SPAN)
    for rid, (label, build) in RUNS.items():
        rows = build()
        sess = base_sess if rid == "final3" else sessions(rows)
        extra[rid] = len(sess) - len(base_sess)
        with _four_arms():
            for ph, start in A.PHONES.items():
                res = A.simulate(rows, start)
                assert all(t["lots_k"] <= t["want"] <= F.SETTING for t in res["trades"])
                assert all(t["lots_k"] == 1 for t in res["trades"] if t["arm"] == "R52")
                assert res["min_free_after_buy"] is None or res["min_free_after_buy"] >= -1e-6
                s = A.summary(res, start, sess)
                s.update(label=label, span=f"{F.SPAN[0]} - {F.SPAN[1]}", phone=ph, source_trades=len(rows),
                         source_by_arm={a: sum(r["arm"] == a for r in rows) for a in ARMS4}, by_arm=arm_stats(res))
                out[f"{ph}_{rid}"] = s
                days[f"{ph}_{rid}"] = A.daily_by_arm(res)
    return out, days, extra


def check_final3(res: dict) -> dict:
    """FINAL3 must equal R212 final's 'final' run exactly (every key number)."""
    ref = json.loads((FINAL / "results" / "results.json").read_text())["runs"]
    keys = ("final", "profit", "max_dd", "max_dd_pct", "lowest", "worst_day", "worst_month", "best_month", "losing_months",
            "winning_days_pct", "monthly", "balance", "mc", "years")
    out = {}
    for ph in A.PHONES:
        a, b = res[f"{ph}_final3"], ref[f"{ph}_final"]
        assert a["final"] == EXPECT3[ph] == b["final"], (ph, a["final"], b["final"])
        for k in keys:
            assert a[k] == b[k], (ph, k)
        for k in ("trades", "skipped_no_cash", "fewer_lots_than_wanted", "profit_by_arm"):
            assert {x: a[k][x] for x in ("R51", "R72", "LIQ")} == b[k], (ph, k)
        out[ph] = dict(final=a["final"], equal_to_final_results_json=True)
    return out


def main():
    res, days, extra = run_all()
    same = check_final3(res)
    r52 = json.loads((CACHE / "r52_steplock.json").read_text())
    base = json.loads((FINAL / "results" / "results.json").read_text())
    doc = dict(
        study="R212 final4: two phones, two accounts, Boss's final rule set + R52 step lock (research only)",
        written="1 Dec 2026", boss="also R52",
        accounts=base["accounts"], costs=base["costs"] + "; R52: R207's engine, 2x (tk 2.0), Amendment C fills, dated charges",
        window=base["window"], lots_setting=F.SETTING,
        tie_order="same-minute entries: LIQ, R72, R51, R52 (R52's indices at 09:20 in R207's index order)",
        rules=dict(base["rules"], R52="R52 Open outside value, step-lock switch on (CLAUDE.md R52 exception, PR #21): 1 lot, "
                                       "1-ITM, -30% stop, lock +Rs 500 at +Rs 1,000 gross then Rs 500 steps, no target, 90 min"),
        liq_source=base["liq_source"],
        r52_source=dict(r52, note="R207 follow-up one_lot_50k.py row 'Step lock Tnone M90', re-priced through the same "
                                  "r207sim.price call; window total checked against R207's reported number (match)"),
        final3_check=same, sessions_added_by_r52=extra["final4"],
        runs=res,
        not_modelled=base["not_modelled"] + [
            "R52's lock measured from the app's own fill (incl. entry slippage), so in the app it arms slightly later",
            "R52 on expiry days (R207's rows exclude the index's expiry day; the app's R52 rules decide there)"])
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "results.json").write_text(json.dumps(doc, indent=1, default=float))
    import r212f4html as H
    (HERE / "final4.html").write_text(H.build(doc, days))
    for k, s in res.items():
        print(k, s["final"], s["profit"], s["max_dd"], s["max_dd_pct"], s["lowest"], s["worst_day"], s["worst_month"]["pnl"],
              s["best_month"]["pnl"], s["trades"], s["skipped_no_cash"], s["by_arm"], s["winning_days_pct"],
              s["mc"]["p_half"], s["mc"]["p_losing_year"])
    print("FINAL3 == final/results.json:", same, "sessions added by R52:", extra)


if __name__ == "__main__":
    main()
