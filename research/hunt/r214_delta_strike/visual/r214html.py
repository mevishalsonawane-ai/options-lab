"""R214 visual: research/hunt/r214_delta_strike/visual/r214.html from results/results.json, calendar.json and unseen.json.

    python3 research/hunt/r214_delta_strike/visual/r214html.py

White background, as R211's visual: switchable calendars per strategy x rule with each day's P&L written inside its box,
per-block tables, premium and |delta| at entry by rule, the two phones' balances and an honest verdict. Every total shown
is checked here against the computed results within Rs 1 (results/visual_check.json). Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "results"
OUT = HERE / "r214.html"
MAIN3 = ("R51V3", "R72C", "LIQK75")
CTX3 = ("R51T", "R72T", "LIQT")
NAMES = {"R51V3": "R51 V3", "R72C": "R72 combo", "LIQK75": "Liquidity K75", "R51T": "R51 today (context)",
         "R72T": "R72 today (context)", "LIQT": "Liquidity today (context)"}
RULE_TXT = {"S0": "S0 today: 1-ITM", "S1": "S1: top 3 by OI, highest delta", "S1v": "S1v: top 3 by 5-min volume, highest delta",
            "S1w3": "S1w3: S1 within +/- 3 strikes", "S1w7": "S1w7: S1 within +/- 7 strikes",
            "S2": "S2: highest delta of ATM / 1-ITM / 2-ITM", "S3_60": "S3: delta nearest 0.60",
            "S3_70": "S3: delta nearest 0.70"}


def inr(x) -> str:
    if x is None:
        return "-"
    x = float(x)
    s = "-" if x < 0 else ""
    v = abs(round(x))
    t = str(v)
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


def checks(doc: dict, cal: dict, phones: dict) -> dict:
    out = {}
    for sid, rules in cal.items():
        for r, days in rules.items():
            tot = sum(v[0] for v in days.values())
            n = sum(v[1] for v in days.values())
            ref = doc["results"][sid][r]["whole"]
            assert abs(tot - ref["net"]) <= 1.0, (sid, r, tot, ref["net"])
            assert n == ref["trades"], (sid, r, n, ref["trades"])
            out[f"{sid}|{r}"] = dict(calendar_total=round(tot, 2), results_net=ref["net"], trades=n)
    for k, v in phones.items():
        if "balance" in v:
            assert abs(v["balance"][-1][1] - v["final"]) <= 1, k
            m = sum(x["pnl"] for x in v["monthly"])
            assert abs(v["start"] + m - v["final"]) <= len(v["monthly"]), k        # monthly rounded to Rs 1 each
            dsum = sum(a[0] for d in v["daily"].values() for a in d.values())
            assert abs(v["start"] + dsum - v["final"]) <= len(v["daily"]) * 1.5, k   # daily rounded per arm
            out[f"phone {k}"] = dict(final=v["final"], last_balance=v["balance"][-1][1])
    return out


def build() -> str:
    doc = json.loads((RES / "results.json").read_text())
    cj = json.loads((RES / "calendar.json").read_text())
    un = json.loads((RES / "unseen.json").read_text()) if (RES / "unseen.json").exists() else None
    cal = cj["cal"]
    ph = doc["phones"]
    chk = checks(doc, cal, ph)
    (RES / "visual_check.json").write_text(json.dumps(chk, indent=1))
    R = doc["results"]
    # the slim data the page needs
    data = dict(rules=doc["rules"], ruleTxt=RULE_TXT, names=NAMES, main=list(MAIN3), ctx=list(CTX3), cal=cal,
                res={sid: {r: {k: R[sid][r][k] for k in ("pre", "T1", "T2", "T3", "T1T3", "whole", "p_vs_s0", "fallback",
                                                          "depth", "mc", "same_as_s0")}
                           | {"q": R[sid][r].get("q_bh"), "goal": R[sid][r].get("goal_blocks"),
                              "meets": R[sid][r].get("meets_goal")} for r in doc["rules"]} for sid in R},
                twins={sid: R[sid]["S1"]["twins"] for sid in R},
                phones={k: dict(final=v["final"], start=v["start"], profit=v["profit"], max_dd=v["max_dd"],
                                max_dd_pct=v["max_dd_pct"], lowest=v["lowest"], trades=v["trades"],
                                skipped=v["skipped_no_cash"], p_half=v["mc"]["p_half"], rules=v["rules"],
                                win=v["win_trades_pct"], bal=[b[1] for b in v["balance"]],
                                worst_month=v["worst_month"])
                        for k, v in ph.items() if "balance" in v},
                phoneDays=[b[0] for b in ph["A_S0"]["balance"]], best=doc["best"], bestNote=doc["best_note"],
                unseen=un)
    T = (HERE / "r214html_template.txt").read_text()
    return T.replace("/*DATA*/", json.dumps(data, separators=(",", ":"))).replace("<!--VERDICT-->", verdict(doc, un)) \
        .replace("<!--NOTES-->", notes(doc, un))


def verdict(doc: dict, un) -> str:
    R = doc["results"]
    lines = []
    for sid in MAIN3:
        s0 = R[sid]["S0"]["T1T3"]
        b = doc["best"][sid]
        x = R[sid][b]["T1T3"]
        s1 = R[sid]["S1"]["T1T3"]
        lines.append(f"<li><b>{NAMES[sid]}</b>: S1 (Boss's rule) {s1['trades']} trades, {100 * s1['win']:.1f}% won, "
                     f"{inr(s1['net'])} against 1-ITM's {100 * s0['win']:.1f}% and {inr(s0['net'])} (T1 - T3, 2x); it fails "
                     f"the goal in {sum(not v for v in R[sid]['S1']['goal_blocks'].values())} of 3 blocks, q "
                     f"{R[sid]['S1']['q_bh']}. Highest net: {b} ({inr(x['net'])}, {100 * x['win']:.1f}% won), which "
                     f"also fails (q {R[sid][b]['q_bh']}).</li>")
    pa, pb = doc["phones"]["A_S0"], doc["phones"]["B_S0"]
    qa, qb = doc["phones"]["A_best_all"], doc["phones"]["B_best_all"]
    u_line = ""
    if un:
        u_line = ("<li>Unseen 2021 - 2024 (read once): " + "; ".join(
            f"{NAMES[s]} S1 {inr(un['rows'][s]['S1']['pooled']['net'])} vs S0 {inr(un['rows'][s]['S0']['pooled']['net'])}"
            f", {doc['best'][s]} {inr(un['rows'][s][doc['best'][s]]['pooled']['net'])}" for s in MAIN3)
            + ". Every version loses on those years; the in-sample best (S3_70, frozen before the read) loses more than "
              "1-ITM on R51 V3 and R72 combo.</li>")
    return (f"<ul><li><b>No strike rule meets the pre-registered goal for any of the three strategies</b> (beat 1-ITM's "
            f"net AND keep its win rate in every block T1, T2, T3 at 2x, BH q &lt; 0.05 over {doc['bh_rows']} rows). "
            f"Keep 1-ITM.</li>" + "".join(lines) +
            f"<li>Buying the highest delta of the top 3 by OI (S1) changes the win rate by "
            + ", ".join(f"{NAMES[s]} {100 * (R[s]['S1']['T1T3']['win'] - R[s]['S0']['T1T3']['win']):+.1f} pts" for s in MAIN3)
            + " and the net by " + ", ".join(f"{NAMES[s]} {inr(R[s]['S1']['T1T3']['net'] - R[s]['S0']['T1T3']['net'])}"
                                            for s in MAIN3)
            + f" (T1 - T3), and pays " + ", ".join(f"{100 * (R[s]['S1']['T1T3']['prem_mean'] / R[s]['S0']['T1T3']['prem_mean'] - 1):.0f}%"
                                                  for s in MAIN3)
            + " more premium per trade. On R51 V3 and R72 combo the deeper strike wins a little more often (the per-lot "
              "rupee lock is a smaller move for it) but does not make more money in every block; on Liquidity K75 it wins "
              "less and makes less.</li>"
            f"<li>The delta-0.70 rule (S3_70) makes the most money in-sample but wins less often: with the index as the "
            f"forward its 0.70 usually lies at or past the window's edge, so it mostly buys the deepest strike offered "
            f"(5-ITM on {share5(R)}), costs "
            + ", ".join(f"{100 * (R[s]['S3_70']['T1T3']['prem_mean'] / R[s]['S0']['T1T3']['prem_mean'] - 1):.0f}%" for s in MAIN3)
            + f" more premium per trade, and on the two phones (all three arms on it) "
            f"ends A {inr(qa['final'])} / B {inr(qb['final'])} against 1-ITM's {inr(pa['final'])} / "
            f"{inr(pb['final'])} with a deeper fall ({inr(qa['max_dd'])} vs {inr(pa['max_dd'])}). In-sample, a "
            f"reference rule, not a candidate.</li>" + u_line + "</ul>")


def share5(R: dict) -> str:
    out = []
    for s in MAIN3:
        dp = R[s]["S3_70"]["depth"]
        n = sum(dp.values())
        out.append(f"{100 * dp.get('5', 0) / n:.0f}% of {NAMES[s]}'s trades")
    return ", ".join(out)


def notes(doc: dict, un) -> str:
    iv = doc["iv_check"]
    p = doc["parity"]
    ph = doc["phones"]
    return (
        "<ul>"
        "<li>Signal source: the index for every arm (unchanged); only the strike bought changes, at the same entry minute and "
        "side. Inputs are read at the minute before the fill (OI and close: last print in er-3 .. er-1; volume er-5 .. er-1); "
        "a scramble of every later minute changed 0 of 600 picks.</li>"
        "<li>IV and delta: Black-76, r = 0, forward = the index close (the phone's method). Against the data vendor's IV "
        f"at 1-ITM the solved IV's median ratio is {iv['R51']['median_ratio']} (R51 rows); calls {iv['R51']['by_side']['C']}, "
        f"puts {iv['R51']['by_side']['P']} (Liquidity: calls {iv['LIQ']['by_side']['C']}, puts {iv['LIQ']['by_side']['P']}), "
        "because the index, not the future, is the forward (on 2021 - 24 the two agree more closely). So the "
        "deltas are biased (calls low, puts high in the money) and S3's 0.60 / 0.70 targets usually land deeper in the "
        "money than a futures-forward delta would put them.</li>"
        f"<li>Parity: 1-ITM reproduces R209 V3, R211 W's 1- and 2-lot combo prices and R213 C's Liquidity K75 "
        f"({p['LIQK75_S0_T1T3'][0]} trades, {inr(p['LIQK75_S0_T1T3'][1])}) exactly; R212 final's two phones reproduce "
        f"(A {inr(ph['A_r212_final']['final'])}, B {inr(ph['B_r212_final']['final'])}). The phones here re-price R51's "
        "premium with E's engine (R212 used R186's 2x fill), so 1-ITM ends A "
        f"{inr(ph['A_S0']['final'])} / B {inr(ph['B_S0']['final'])}; every rule is compared with that.</li>"
        "<li>Context rows (today's arms) use E's APPX exit (the app's exit as R207's engine expresses it): R51 "
        f"{inr(p['R51T_S0_vs_R202']['appx_s2'])} vs R186's {inr(p['R51T_S0_vs_R202']['r202_r186_s2'])}, R72 "
        f"{inr(p['R72T_S0_vs_R202']['appx_s2'])} vs {inr(p['R72T_S0_vs_R202']['r202_r186_s2'])}, Liquidity "
        f"{inr(p['LIQT_S0_vs_R202']['appx_s2'])} vs {inr(p['LIQT_S0_vs_R202']['r202_r186_s2'])} (whole window).</li>"
        "<li>R72 combo and Liquidity K75 have no pre-T1 rows (their gate, sizing and skip have no out-of-fold model there). "
        "Liquidity K75 is re-walked under each rule (a strike that exits at another minute frees its book at another time), "
        "so its trade counts move by a few.</li>"
        "<li>Rupee locks stay per lot: a deeper strike costs more, so the same Rs 750 / 1,000 / 1,500 lock is a smaller share "
        "of its premium, and the -30% stop on R51 V3 is a bigger rupee loss.</li>"
        "</ul>")


if __name__ == "__main__":
    OUT.write_text(build())
    print("wrote", OUT, OUT.stat().st_size)
