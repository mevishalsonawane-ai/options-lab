"""R215 visual: research/hunt/r215_bb_squeeze/visual/r215.html from results/results.json, calendar.json, unseen.json and
unseen_twins.json.

    python3 research/hunt/r215_bb_squeeze/visual/r215html.py

White background, as R214's: switchable calendars per strategy x filter variant with each day's P&L inside its box,
per-block tables, the share of trades kept, the unseen-year bars, the two phones' balances and an honest verdict. Every
total shown is checked here against the computed results within Rs 1 (results/visual_check.json). Plain-English notes,
2 Dec 2026.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
OUT = HERE / "r215.html"
MAIN3 = ("R51V3", "R72C", "LIQK75")
PRIM = ("F1", "F2", "F3")
NAMES = {"R51V3": "R51 V3", "R72C": "R72 combo", "LIQK75": "Liquidity K75"}
VTXT = {"F1": "F1: take only after a squeeze (primary)", "F2": "F2: skip after a squeeze",
        "F3": "F3: after a squeeze and a band breakout"}


def inr(x) -> str:
    if x is None:
        return "-"
    x = float(x)
    s = "-" if x < 0 else ""
    t = str(abs(round(x)))
    if len(t) > 3:
        head, tail = t[:-3], t[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        t = ",".join(parts) + "," + tail
    return f"{s}Rs {t}"


def checks(doc, cal, phones, un, utw) -> dict:
    out = {}
    R = doc["results"]
    for sid, vs in cal.items():
        for v, days in vs.items():
            tot = sum(x[0] for x in days.values())
            n = sum(x[1] for x in days.values())
            ref = R[sid][v]["whole"]
            assert abs(tot - ref["net"]) <= 1.0, (sid, v, tot, ref["net"])
            assert n == ref["trades"], (sid, v, n, ref["trades"])
            blocks = sum(R[sid][v][b]["net"] for b in ("pre", "T1", "T2", "T3"))
            assert abs(blocks - ref["net"]) <= 4, (sid, v, blocks, ref["net"])          # four roundings of Rs 0.5
            t13 = sum(R[sid][v][b]["net"] for b in ("T1", "T2", "T3"))
            assert abs(t13 - R[sid][v]["T1T3"]["net"]) <= 3, (sid, v)
            out[f"{sid}|{v}"] = dict(calendar_total=round(tot, 2), results_net=ref["net"], trades=n)
    for k, v in phones.items():
        if "balance" in v:
            assert abs(v["balance"][-1][1] - v["final"]) <= 1, k
            m = sum(x["pnl"] for x in v["monthly"])
            assert abs(v["start"] + m - v["final"]) <= len(v["monthly"]), k
            dsum = sum(a[0] for d in v["daily"].values() for a in d.values())
            assert abs(v["start"] + dsum - v["final"]) <= len(v["daily"]) * 1.5, k
            out[f"phone {k}"] = dict(final=v["final"], last_balance=v["balance"][-1][1])
    if un:
        for sid, o in un["rows"].items():
            for v, r in o.items():
                ys = sum(r[y]["net"] for y in ("2021", "2022", "2023", "2024"))
                assert abs(ys - r["pooled"]["net"]) <= 4, (sid, v, ys, r["pooled"]["net"])
                if v in PRIM:
                    assert utw[sid][v]["real_net"] == r["pooled"]["net"]
        out["unseen"] = "years sum to pooled within Rs 4 (rounding); twins' real nets equal pooled"
    return out


def build() -> str:
    doc = json.loads((RES / "results.json").read_text())
    cj = json.loads((RES / "calendar.json").read_text())
    un = json.loads((RES / "unseen.json").read_text())
    utw = json.loads((RES / "unseen_twins.json").read_text())
    cal = cj["cal"]
    ph = doc["phones"]
    chk = checks(doc, cal, ph, un, utw)
    (RES / "visual_check.json").write_text(json.dumps(chk, indent=1))
    R = doc["results"]
    vars_ = doc["variants"]

    def slim(sid, v):
        x = R[sid][v]
        o = {k: x[k] for k in ("pre", "T1", "T2", "T3", "T1T3", "whole", "mc")}
        o.update(p=x.get("p_vs_none"), q=x.get("q_bh"), goal2=x.get("goal_2x"), goal1=x.get("goal_1x"),
                 status=x.get("status"), meets=x.get("meets_goal"), nb=x.get("neighbours_beat_none"), twins=x.get("twins"))
        return o
    data = dict(main=list(MAIN3), prim=list(PRIM), vars=vars_, names=NAMES, vtxt=VTXT, cal=cal,
                res={sid: {v: slim(sid, v) for v in ["none"] + vars_} for sid in MAIN3},
                phones={k: dict(final=v["final"], start=v["start"], profit=v["profit"], max_dd=v["max_dd"],
                                max_dd_pct=v["max_dd_pct"], lowest=v["lowest"], trades=v["trades"],
                                skipped=v["skipped_no_cash"], p_half=v["mc"]["p_half"], win=v["win_trades_pct"],
                                bal=[b[1] for b in v["balance"]], worst_month=v["worst_month"])
                        for k, v in ph.items() if "balance" in v},
                phoneDays=[b[0] for b in ph["A_none"]["balance"]], best=doc["best"], unseen=un, utw=utw)
    T = (HERE / "r215html_template.txt").read_text()
    return T.replace("/*DATA*/", json.dumps(data, separators=(",", ":"))).replace("<!--VERDICT-->", verdict(doc, un, utw)) \
        .replace("<!--NOTES-->", notes(doc))


def ptr(x):
    return x["net"] / x["trades"] if x["trades"] else 0.0


def verdict(doc, un, utw) -> str:
    R = doc["results"]
    met = [(s, k) for s in MAIN3 for k in PRIM if R[s][k].get("meets_goal")]
    head = ("<li><b>No squeeze filter meets the pre-registered goal on any of the three strategies.</b> Keep the strategies "
            "as they are. Not one of the 81 variants (27 per strategy) beats the unfiltered net in every block, and the "
            f"lowest BH q is {min(R[s][v]['q_bh'] for s in MAIN3 for v in doc['variants']):.2f} (bar 0.10).</li>") if not met else \
        f"<li><b>Meets the goal: {met}</b></li>"
    lines = []
    for s in MAIN3:
        z = R[s]["none"]["T1T3"]
        f1, f2, f3 = (R[s][k]["T1T3"] for k in PRIM)
        tw = R[s]["F1"]["twins"]
        lines.append(
            f"<li><b>{NAMES[s]}</b> (T1 - T3, 2x): no filter {z['trades']} trades, {100 * z['win']:.1f}% won, {inr(z['net'])}. "
            f"F1 keeps {100 * f1['trades'] / z['trades']:.0f}% of the trades: {100 * f1['win']:.1f}% won, {inr(f1['net'])} "
            f"({inr(ptr(f1))} a trade vs {inr(ptr(z))}); F2 {100 * f2['trades'] / z['trades']:.0f}%: {100 * f2['win']:.1f}%, "
            f"{inr(f2['net'])}; F3 {100 * f3['trades'] / z['trades']:.0f}%: {100 * f3['win']:.1f}%, {inr(f3['net'])}. "
            f"Against 200 random skips of the same count per block, F1's net p is {tw['p_net']} and its win rate p "
            f"{tw['p_win']}.</li>")
    def cut(k):
        c = [1 - R[s][k]["T1T3"]["trades"] / R[s]["none"]["T1T3"]["trades"] for s in MAIN3]
        return f"{100 * min(c):.0f} - {100 * max(c):.0f}%"

    def per(k):
        return " / ".join(inr(ptr(R[s][k]["T1T3"])) for s in MAIN3) + " (R51 / R72 / Liquidity)"
    pa, pb = doc["phones"]["A_none"], doc["phones"]["B_none"]
    qa, qb = doc["phones"]["A_best_all"], doc["phones"]["B_best_all"]
    best = ", ".join(f"{NAMES[s]} {doc['best'][s]}" for s in MAIN3)
    uline = "; ".join(
        f"{NAMES[s]} no filter {inr(un['rows'][s]['none']['pooled']['net'])}, F1 {inr(un['rows'][s]['F1']['pooled']['net'])} "
        f"(random-skip median {inr(utw[s]['F1']['twin_net_p50'])}, p {utw[s]['F1']['p_net']})" for s in MAIN3)
    return ("<ul>" + head + "".join(lines) +
            f"<li>Why: the filter only removes trades, and each strategy makes money on most kinds of trades, so cutting "
            f"{cut('F1')} of them (F1), {cut('F3')} (F3) or {cut('F2')} (F2) cuts the money in every block. The squeeze changes "
            "the quality of the trades kept only a little: per trade, F1 earns " + per("F1") + " against no filter's "
            + per("none") + ", and F2 (the opposite) " + per("F2") + f". Liquidity's F1 win rate is "
            f"{100 * (R['LIQK75']['F1']['T1T3']['win'] - R['LIQK75']['none']['T1T3']['win']):+.1f} points (twin win p "
            f"{R['LIQK75']['F1']['twins']['p_win']}), but no primary's net beats random skips of the same count (net p "
            f"{min(R[s][k]['twins']['p_net'] for s in MAIN3 for k in PRIM):.2f} at best).</li>"
            f"<li>Two phones (Apr 2025 - Nov 2026, in-sample): the best primary per strategy by T1 - T3 net ({best}; none "
            f"met the goal) ends A {inr(qa['final'])} / B {inr(qb['final'])} with all three filtered, against no filter's "
            f"A {inr(pa['final'])} / B {inr(pb['final'])}; its deepest fall {inr(qa['max_dd'])} vs {inr(pa['max_dd'])}.</li>"
            f"<li>Unseen 2021 - 24 (read once, exit-only versions): every version loses; {uline}. Losing less there comes "
            "mostly from trading less. Against random skips of the same count per year the nearest are R72's F3 (p "
            f"{utw['R72C']['F3']['p_net']}) and Liquidity's F2 (p {utw['LIQK75']['F2']['p_net']}, the opposite of Liquidity's "
            "in-sample lean): no p under 0.05 and no direction that holds across strategies and windows.</li></ul>")


def notes(doc) -> str:
    look = doc["lookahead"]
    ch = sum(v[k]["changed"] for v in look.values() for k in PRIM)
    n = sum(v[k]["rows"] for v in look.values() for k in PRIM)
    return (
        "<ul>"
        "<li>Signal source: the index for every arm (unchanged). The filter reads the index's own bars in the strategy's "
        "signal timeframe (5-minute for R51 / R72, each Liquidity book's 5 / 15 / 30), run on across days. The squeeze reads "
        "only the K bars before the signal bar; F3 also reads the signal bar's close, which closed at the signal minute. "
        f"A scramble of every index minute from the signal minute on changed {ch} of {n} decisions.</li>"
        "<li>Bandwidth's rank among its own 120 values does not depend on the multiplier, so F1 / F2's m 1.5 / 2.5 "
        "neighbours equal F1 / F2 (said before any number; still counted in BH).</li>"
        "<li>Skips: R51 / R72's skipped signal takes 0 lots and holds its side (no re-walk); Liquidity's skipped candidate "
        "leaves the eligible set and the books are re-walked, so a later candidate in a freed book can be taken (it "
        "happened 2 times under F2, 0 under F1 and F3).</li>"
        f"<li>Parity: no filter equals R214's S0 in every span to the rupee (R51 V3 1,349 trades {inr(297102)}, R72 combo "
        f"1,298 {inr(1358343)}, Liquidity K75 591 {inr(196136)}, T1 - T3) and R214's S0 phones (A {inr(1861368)}, B "
        f"{inr(1702266)}).</li>"
        "<li>R72 combo and Liquidity K75 have no pre-T1 rows (their gate, sizing and skip have no out-of-fold model there). "
        "The unseen years price exit-only versions (no R72 gate / sizing, no Liquidity gate / skip / re-walk), as R214 did.</li>"
        "</ul>")


if __name__ == "__main__":
    OUT.write_text(build())
    print("wrote", OUT, OUT.stat().st_size)
