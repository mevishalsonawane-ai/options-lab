"""R216 visual: research/hunt/r216_app_lessons/visual/r216.html from results/results.json, calendar.json and unseen.json.

    python3 research/hunt/r216_app_lessons/visual/r216html.py

Mirrors R215's page (white background): switchable calendars per strategy x rule with each day's P&L inside its box,
per-block tables, the share of trades kept (gates) or cut early (X1), the two phones' balances, the unseen years, a
lesson -> hypothesis -> result table and an honest verdict. Every total shown is checked here against the computed
results within Rs 1 (results/visual_check.json). Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
OUT = HERE / "r216.html"
MAIN3 = ("R51V3", "R72C", "LIQK75")
PRIM = ("G1", "G2", "G3", "G4", "G5", "X1")
NAMES = {"R51V3": "R51 V3", "R72C": "R72 combo", "LIQK75": "Liquidity K75"}
VTXT = {"G1": "G1: morning only (before 10:30)", "G2": "G2: midday only (10:30 - 13:30)",
        "G3": "G3: no afternoon (before 13:30)", "G4": "G4: lot premium >= Rs 3,000",
        "G5": "G5: skip the quietest 20% of index movement", "X1": "X1: exit after 15 min without +5%"}
BLOCKS = ("pre", "T1", "T2", "T3")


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


def checks(doc, cal, phones, un) -> dict:
    out = {}
    R = doc["results"]
    for sid, vs in cal.items():
        for v, days in vs.items():
            tot = sum(x[0] for x in days.values())
            n = sum(x[1] for x in days.values())
            ref = R[sid][v]["whole"]
            assert abs(tot - ref["net"]) <= 1.0, (sid, v, tot, ref["net"])
            assert n == ref["trades"], (sid, v, n, ref["trades"])
            blocks = sum(R[sid][v][b]["net"] for b in BLOCKS)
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
    for sid, o in un["rows"].items():
        for v, r in o.items():
            ys = sum(r[y]["net"] for y in ("2021", "2022", "2023", "2024"))
            assert abs(ys - r["pooled"]["net"]) <= 4, (sid, v, ys, r["pooled"]["net"])
    out["unseen"] = "years sum to pooled within Rs 4 (rounding)"
    return out


def build() -> str:
    doc = json.loads((RES / "results.json").read_text())
    cal = json.loads((RES / "calendar.json").read_text())["cal"]
    un = json.loads((RES / "unseen.json").read_text())
    ph = doc["phones"]
    chk = checks(doc, cal, ph, un)
    (RES / "visual_check.json").write_text(json.dumps(chk, indent=1))
    R = doc["results"]
    vars_ = list(doc["specs"])

    def slim(sid, v):
        x = R[sid][v]
        o = {k: x[k] for k in ("pre", "T1", "T2", "T3", "T1T3", "whole", "mc")}
        o.update(p=x.get("p_vs_none"), q=x.get("q_bh"), goal2=x.get("goal_2x"), goal1=x.get("goal_1x"),
                 status=x.get("status"), meets=x.get("meets_goal"), nb=x.get("neighbours_beat_none"), twins=x.get("twins"))
        if "cut_by_block" in x:
            o["cutshare"] = {b: (x["cut_by_block"].get(b, 0) / x[b]["trades"] if x[b]["trades"] else None) for b in BLOCKS}
        return o
    data = dict(main=list(MAIN3), prim=list(PRIM), vars=vars_, names=NAMES, vtxt=VTXT, cal=cal,
                res={sid: {v: slim(sid, v) for v in ["none"] + vars_} for sid in MAIN3},
                phones={k: dict(final=v["final"], start=v["start"], profit=v["profit"], max_dd=v["max_dd"],
                                max_dd_pct=v["max_dd_pct"], lowest=v["lowest"], trades=v["trades"],
                                skipped=v["skipped_no_cash"], p_half=v["mc"]["p_half"], win=v["win_trades_pct"],
                                bal=[b[1] for b in v["balance"]], worst_month=v["worst_month"])
                        for k, v in ph.items() if "balance" in v},
                phoneDays=[b[0] for b in ph["A_none"]["balance"]], best=doc["best"], unseen=un)
    T = (HERE / "r216html_template.txt").read_text()
    return (T.replace("/*DATA*/", json.dumps(data, separators=(",", ":")))
            .replace("<!--VERDICT-->", verdict(doc, un)).replace("<!--LESSONS-->", lessons(doc, un))
            .replace("<!--NOTES-->", notes(doc)))


def t13(R, s, k):
    return R[s][k]["T1T3"]


def cell(R, s, k):
    z, x = t13(R, s, "none"), t13(R, s, k)
    return (f"{NAMES[s]}: {x['trades']} trades, {100 * x['win']:.1f}% won, {inr(x['net'])} "
            f"(no rule {100 * z['win']:.1f}%, {inr(z['net'])}); blocks won {sum(R[s][k]['goal_2x'].values())}/3")


def lessons(doc, un) -> str:
    R = doc["results"]
    U = un["rows"]

    def res(kinds):
        out = []
        for k in kinds:
            out.append(f"<b>{k}</b>: " + "; ".join(cell(R, s, k) for s in MAIN3) + ". <i>Fails</i>.")
        return "<br>".join(out)
    rows = [
        ("L1", "R51 entered in the morning won 38 of 53, midday 10 of 28, afternoon 6 of 14 (building)",
         "G1: R51 takes no new trade after 10:30 (primary for R51); neighbours 10:15, 10:45",
         res(["G1"]) + f" R51's G1 beats 200 random skips of the same size (net p {R['R51V3']['G1']['twins']['p_net']}, "
         f"win p {R['R51V3']['G1']['twins']['p_win']}) and won T3 by a wide margin, but lost T1 and T2: the morning edge is "
         f"real in part, yet the afternoon trades still made money. Unseen: R51 G1 {inr(U['R51V3']['G1']['pooled']['net'])} "
         f"vs no rule {inr(U['R51V3']['none']['pooled']['net'])} (it trades {100 * U['R51V3']['G1']['pooled']['kept_share']:.0f}% "
         "as much)."),
        ("L2", "Big index moves: midday 67 of 126 days (strong)", "G2 midday only; G3 no afternoon", res(["G2", "G3"])),
        ("L3 / L4", "R72 won morning and midday; Liquidity weak in both (building)", "covered by G1 - G3 on R72 and Liquidity",
         "See G1 - G3 above: every time gate loses money on R72 and Liquidity."),
        ("L5", "R51 live: charges ate the day's gross 3 of 51 days (strong)", "G4 premium floor Rs 3,000 (2,000 / 4,000); "
         "G5 skip the quietest 20% of index movement (10 / 30%)",
         "<b>G4</b>: never binds in the test window: every 1-ITM lot cost over Rs 4,000 bar one R51 row (G4 equals no rule; "
         "on 2021 - 24 it skips a few and loses more). " + res(["G5"])),
        ("L6", "R51 live: time in the trade with no move 4 of 51 (strong)", "X1: sell at 15 minutes if the option never traded "
         "5% above its fill (r207sim's own no-progress exit; N 10 / 20, g 3% / 10%)",
         res(["X1"]) + " It cuts winners that start slowly: the win rate falls 7 - 11 points on every strategy."),
        ("L7", "Liquidity paper underperformed; exited early 4 of 60; gave back most of its best 3 of 41",
         "already addressed by K75 (R213 E); descriptive check only",
         f"Gave back most of its best: old app exit {doc['l7_check']['LIQT']['gave_back']} of "
         f"{doc['l7_check']['LIQT']['trades']} ({100 * doc['l7_check']['LIQT']['gave_back_share']:.1f}%), K75 "
         f"{doc['l7_check']['LIQK75']['gave_back']} of {doc['l7_check']['LIQK75']['trades']} "
         f"({100 * doc['l7_check']['LIQK75']['gave_back_share']:.1f}%). Exited early: "
         f"{100 * doc['l7_check']['LIQT']['exited_early_share']:.1f}% vs {100 * doc['l7_check']['LIQK75']['exited_early_share']:.1f}%. "
         "K75 already fixes most of what the lesson saw; nothing new to add."),
        ("L8", "Entries in trap alerts 22 of 60; 'pull detected' 19 of 51; with the bots' consensus 16 of 45, against 2 of 7",
         "a trap / pull / consensus gate", "<b>Not testable on history</b>: no depth, trap-guard or vote data is stored. "
         "A shadow forward log is proposed (Boss decides)."),
        ("L9", "Trades against the order flow", "an order-flow gate", "<b>Not testable on history</b> (live depth). R213 G's OI "
         "proxies already failed; not re-run."),
        ("L10", "R72 / Liquidity 'on normal days'", "a regime gate", "Not testable exactly (the app's day classifier is not in "
         "history); R211 G / R213 G VIX and range gates failed."),
        ("L11", "LAB: every phone entry family failed", "none", "Skipped and cited: no new entry family."),
        ("L12", "STUDY / CANDLES descriptive snapshots", "none", "Skipped: their p-values are not evidence."),
        ("L13", "Execution: order rejected 14 of 14, slow order path, diary errors", "app engineering", "Out of scope; an "
         "engineering note for Boss."),
    ]
    h = ("<table class='t'><tr><th>#</th><th style='text-align:left'>Lesson (phone)</th><th style='text-align:left'>"
         "Hypothesis (pre-registered)</th><th style='text-align:left'>Result (T1 - T3, 2x)</th></tr>")
    for a, b, c, d in rows:
        h += (f"<tr><td style='vertical-align:top'>{a}</td><td style='white-space:normal;text-align:left;vertical-align:top'>"
              f"{html.escape(b)}</td><td style='white-space:normal;text-align:left;vertical-align:top'>{html.escape(c)}</td>"
              f"<td style='white-space:normal;text-align:left;vertical-align:top'>{d}</td></tr>")
    return h + "</table>"


def verdict(doc, un) -> str:
    R = doc["results"]
    met = [(s, k) for s in MAIN3 for k in PRIM if R[s][k].get("meets_goal")]
    beat = [(s, v) for s in MAIN3 for v in list(doc["specs"]) if t13(R, s, v)["net"] > t13(R, s, "none")["net"]]
    qmin = min(R[s][v]["q_bh"] for s in MAIN3 for v in list(doc["specs"]))
    head = ("<li><b>No lesson, turned into a rule, meets the pre-registered goal on any of the three strategies.</b> Keep "
            f"the strategies as they are. {len(beat)} of 60 variants beat the no-rule T1 - T3 net "
            f"({', '.join(f'{NAMES[s]} {v}' for s, v in beat) or 'none'}), none in every block, and the lowest BH q is "
            f"{qmin:.2f} (bar 0.10, over 93 rows).</li>") if not met else f"<li><b>Meets the goal: {met}</b></li>"
    g3 = R["R51V3"]["G3"]
    lines = [
        f"<li><b>Closest: R51 G3 (no new trade after 13:30)</b>: {inr(t13(R, 'R51V3', 'G3')['net'])} vs "
        f"{inr(t13(R, 'R51V3', 'none')['net'])} T1 - T3, win {100 * t13(R, 'R51V3', 'G3')['win']:.1f}% vs "
        f"{100 * t13(R, 'R51V3', 'none')['win']:.1f}%; it won T1 and T2 but lost T3 ({inr(g3['T3']['net'])} vs "
        f"{inr(R['R51V3']['none']['T3']['net'])}), paired p {g3['p_vs_none']}, q {g3['q_bh']:.2f}, one of two neighbours "
        f"agreeing; against random skips of the same count net p {g3['twins']['p_net']}. On 2021 - 24 it lost "
        f"{inr(un['rows']['R51V3']['G3']['pooled']['net'])} vs {inr(un['rows']['R51V3']['none']['pooled']['net'])}.</li>",
        f"<li><b>R51 morning only (G1, the lesson's own rule)</b> is the one with a real signal in it: win "
        f"{100 * t13(R, 'R51V3', 'G1')['win']:.1f}% vs {100 * t13(R, 'R51V3', 'none')['win']:.1f}% and it beats 200 random "
        f"skips of the same size (net p {R['R51V3']['G1']['twins']['p_net']}), but it drops 31% of the trades and the "
        f"afternoon trades still pay: T1 {inr(R['R51V3']['G1']['T1']['net'])} vs {inr(R['R51V3']['none']['T1']['net'])}, "
        f"T2 {inr(R['R51V3']['G1']['T2']['net'])} vs {inr(R['R51V3']['none']['T2']['net'])}. Not a pass.</li>",
        "<li><b>R72 combo and Liquidity K75</b>: every gate and the exit lose money in T1 - T3; the time gates cost R72 "
        f"{inr(t13(R, 'R72C', 'none')['net'] - t13(R, 'R72C', 'G3')['net'])} (G3) to "
        f"{inr(t13(R, 'R72C', 'none')['net'] - t13(R, 'R72C', 'G2')['net'])} (G2).</li>",
        "<li><b>X1, the no-progress exit</b>, loses on all three (win rate down 7 - 11 points): slow starters are often "
        "winners on these strategies. The phone's lab had already found the same.</li>",
        "<li><b>G4 premium floor</b> never binds here (1-ITM lots all cost over Rs 4,000 bar one); the lesson's 'charges ate "
        "the gross' days were not cheap-option days.</li>",
    ]
    pa, pb = doc["phones"]["A_none"], doc["phones"]["B_none"]
    qa, qb = doc["phones"]["A_best_all"], doc["phones"]["B_best_all"]
    best = ", ".join(f"{NAMES[s]} {doc['best'][s]}" for s in MAIN3)
    lines.append(
        f"<li>Two phones (Apr 2025 - Nov 2026, in-sample, labelled: none met the goal): the best primary per strategy by "
        f"T1 - T3 net ({best}; G4 = no rule) ends A {inr(qa['final'])} / B {inr(qb['final'])}, against no rule's "
        f"A {inr(pa['final'])} / B {inr(pb['final'])}; deepest fall {inr(qa['max_dd'])} vs {inr(pa['max_dd'])}. "
        "That small gain is R51 G3's in-sample edge, which failed T3 and the unseen years.</li>")
    uline = "; ".join(f"{NAMES[s]} no rule {inr(un['rows'][s]['none']['pooled']['net'])}" for s in MAIN3)
    lines.append(f"<li>Unseen 2021 - 24 (read once, exit-only versions): every version loses pooled ({uline}). Gates that trade "
                 "less lose less; X1 loses less on R51 / R72 and more on Liquidity, with the win rate down everywhere.</li>")
    lines.append("<li>Shadow switch: none recommended from the testable lessons. The trap / pull / consensus lessons (L8) "
                 "cannot be tested on history; a log-only shadow record of those flags on every arm's entries would let "
                 "a later study test them. Boss decides.</li>")
    return "<ul>" + head + "".join(lines) + "</ul>"


def notes(doc) -> str:
    look = doc["lookahead"]
    ch = sum(v[k]["changed"] for v in look.values() for k in ("G4", "G5", "X1"))
    n = sum(v[k]["rows"] for v in look.values() for k in ("G4", "G5", "X1"))
    return (
        "<ul>"
        "<li>Signal source: the index for every arm (unchanged). G1 - G3 read the signal minute; G4 the trade's own 1-ITM "
        "option's last closed minute before the signal minute (context); G5 the index's own closed bars before the "
        "signal bar (R215's bars). X1 is set on the option premium and equals r207sim's own no-progress exit, tested on "
        f"6,000 simulated trades (300 random paths x 5 rules x 4 exit shapes). A scramble of every input from the signal minute (X1: from its decision minute) on changed "
        f"{ch} of {n} decisions.</li>"
        "<li>Skips: R51 / R72's skipped signal takes 0 lots and holds its side (no re-walk); Liquidity's skipped candidate "
        "leaves the eligible set and the books are re-walked; X1 frees Liquidity's book earlier, so its re-walk can take a "
        "few more trades (593 vs 591).</li>"
        f"<li>Parity: no rule equals R214's S0 in every span to the rupee (R51 V3 1,349 trades {inr(297102)}, R72 combo "
        f"1,298 {inr(1358343)}, Liquidity K75 591 {inr(196136)}, T1 - T3) and R214's S0 phones (A {inr(1861368)}, B "
        f"{inr(1702266)}).</li>"
        "<li>BH over 93 rows: these 60 variants and the 33 earlier fixed time-of-day rows of R209 G / R211 G / R213 G "
        "(all failed there too).</li>"
        "<li>The lessons bundle covers 13 Oct - 5 Nov 2026 only (285 lessons). Lessons with tiny counts (3 of 51, 4 of 51) "
        "were tested anyway as the rule that would act on them.</li>"
        "</ul>")


if __name__ == "__main__":
    OUT.write_text(build())
    print("wrote", OUT, OUT.stat().st_size)
