"""R197 scans report: results/r197_scans.json -> results/summary.md (aggregates only). 29 Nov 2026.

    python3 -I research/hunt/r197_gemini_catalogue/scans/scanreport.py
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"


def rs(x) -> str:
    if x is None:
        return "-"
    return f"-Rs {abs(x):,.0f}" if x < 0 else f"Rs {x:,.0f}"


def row(name: str, s: dict) -> str:
    w = "-" if s.get("win") is None else f"{100 * s['win']:.1f}%"
    pf = "-" if s.get("pf") is None else f"{s['pf']:.2f}"
    t = "-" if s.get("day_t") is None else f"{s['day_t']:.2f}"
    return f"| {name} | {s['trades']} | {w} | {rs(s['net'])} | {pf} | {rs(s['max_dd'])} | {t} |"


HEAD = "| | trades | win | net | PF | max DD | day-t |\n|---|---|---|---|---|---|---|"
PASS = {True: "PASS", False: "FAIL"}


def main():
    J = json.loads((RES / "r197_scans.json").read_text())
    s5, s6, s7, bh = J["suite5"], J["suite6"], J["suite7"], J["screen_bh"]
    L = ["# R197 scans: Gemini's suites 5, 6 and 7 re-tested", "",
         "Pre-registration: `PREREG.md` (written before any number). 1 lot, R29's fills and `Costs(\"app\")` charges, "
         "ATM option bought at the next minute's open. Signal source: the index's own bars (suite 7's flow-only arm reads "
         "the option chain: labelled, not the default rule). Suites 5-6: design Jul 2024 - Dec 2025, holdout Jan - Oct 2026 "
         "(read by many earlier studies: weak); suite 7: Nov 2024 - Oct 2026. **1 - 13 Nov 2026 (9 sessions) is the only "
         f"out-of-sample period** and is shown on its own. Holdout reads by this script: {J['_meta']['holdout_reads']}. "
         f"BH across all {bh['m']} variants tried here.", ""]
    # suite 5
    kt = s5["kill_tests"]
    L += ["## Suite 5: Bollinger Band breakout (25, 2.25 SD, 5-minute index bars, 5 indices, X1) - 6 kill tests", "",
          f"Breaks found: {s5['candidates']}.", "", HEAD]
    for p in ("design", "holdout", "full", "oos_nov"):
        L.append(row(f"X1 1x, {p}", s5["x1"][p]))
    L += ["", "| kill test | result | numbers |", "|---|---|---|"]
    c = s5["cost"]
    L.append(f"| 1 cost stress (spread and charges x1 / x2 / x3) | {PASS[kt['1_cost_stress']]} | full: {rs(c['1x']['full']['net'])} / "
             f"{rs(c['2x']['full']['net'])} / {rs(c['3x']['full']['net'])} ({c['1x']['full']['trades']} / {c['2x']['full']['trades']} / "
             f"{c['3x']['full']['trades']} trades) |")
    L.append(f"| 2 X1 vs X4 | {PASS[kt['2_x1_vs_x4']]} | X1 {rs(s5['x1']['full']['net'])} ({s5['x1']['full']['trades']}), X4 "
             f"{rs(s5['x4']['full']['net'])} ({s5['x4']['full']['trades']}) |")
    sc = s5["surface_check"]
    L.append(f"| 3 49-cell surface | {PASS[kt['3_surface']]} | {sc['cells_positive']} of 49 cells net > 0; base's 8 "
             f"neighbours' median {rs(sc['neighbour_median'])} |")
    L.append(f"| 4 design vs holdout sign | {PASS[kt['4_design_vs_holdout']]} | design {rs(s5['x1']['design']['net'])} "
             f"({s5['x1']['design']['trades']}), holdout {rs(s5['x1']['holdout']['net'])} ({s5['x1']['holdout']['trades']}) |")
    tw = s5["twins"]
    L.append(f"| 5 100 random twins | {PASS[kt['5_random_twins']]} | real {rs(tw['real_net'])} on {tw['n_trades']} trades; "
             f"twins median {rs(tw['twins_median'])} (5th-95th {rs(tw['twins_p5'])} .. {rs(tw['twins_p95'])}); "
             f"percentile {tw['percentile']:.0f} |")
    L.append(f"| 6 survives all | {PASS[kt['6_survives_all']]} | |")
    L += ["", "Reading: test 5 passes only in the narrow sense written in PREREG (the real rule loses less than random entries, "
          "which pay the spread and time decay at random); the rule itself loses money at 1x. X4 is positive on the full "
          "window, so the exit, not the break, decides the sign.", "", "By index (X1, full window):", "", HEAD]
    for u, v in s5["x1_by_index"].items():
        L.append(row(u, v["full"]))
    L += ["", "Secondary: the same rule on raw 1-minute bars (X1):", "", HEAD]
    for p in ("design", "holdout", "full", "oos_nov"):
        L.append(row(p, s5["one_minute_x1"][p]))
    L += ["", "Surface (full-window net, X1, 1x; rows = length, columns = SD multiplier):", ""]
    lens = sorted({int(k.split("x")[0]) for k in s5["surface"]})
    mults = sorted({k.split("x")[1] for k in s5["surface"]}, key=float)
    L.append("| length | " + " | ".join(mults) + " |")
    L.append("|---|" + "---|" * len(mults))
    for n in lens:
        L.append(f"| {n} | " + " | ".join(f"{s5['surface'][f'{n}x{m}']['full']['net']:,}" for m in mults) + " |")
    # suite 6
    L += ["", "## Suite 6: alternative scans (screen: PF > 1.30, day-t >= 2.0, max DD <= Rs 40k on Jul 2024 - Oct 2026; "
          "a standalone pass also needs net > 0 in design and holdout and BH q <= 0.10)", "",
          "| variant | trades | net full | PF | day-t | max DD | design | holdout | 1-13 Nov (trades) | screen | q | arm? |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in bh["table"].items():
        if not k.startswith("S6_"):
            continue
        L.append(f"| {k[3:]} | {v['trades']} | {rs(v['net'])} | {v['pf'] if v['pf'] is not None else '-'} | {v['day_t']} | "
                 f"{rs(v['max_dd'])} | {rs(v['design_net'])} | {rs(v['holdout_net'])} | {rs(v['oos_nov_net'])} "
                 f"({v['oos_nov_trades']}) | {PASS[v['screen']['all']]} | {v['bh_q']} | {'yes' if v['passes'] else 'no'} |")
    L += ["", "Reading: ORB_APP takes more trades than R169's ORB (1,290 here on Jul 2024 - Oct 2026 vs R169's 231 in Apr 2025 - "
          "Mar 2026) because this rebuild lets it re-enter after an exit (the app's cool-down, cap 3 a day) and uses R29's "
          "fills; the first-break-only rows (F) are the closer read of one-trade-a-day, and they lose too.", "",
          f"S10: skipped. {s6['S10']['why']}.", ""]
    # suite 7
    L += ["## Suite 7: regimes and order flow (Nov 2024 - Oct 2026)", "",
          "Regime thresholds (design Nov 2024 - Dec 2025, 5 indices pooled): " + json.dumps(
              {k: round(v, 3) for k, v in s7["thresholds_eod"].items()}) + f"; index-days by end-of-day label: "
          + json.dumps(s7["index_day_counts_eod"]) + ".", "",
          "End-of-day labels use the whole day (look-ahead, descriptive only); 'so far' labels use only the minutes up to "
          "the trade's signal (tradable).", "",
          "| arm | label kind | label | trades | win | net | PF | net / trade |", "|---|---|---|---|---|---|---|---|"]
    for name, arm in s7["arms"].items():
        a = arm["all"]["full"]
        win = "-" if a["win"] is None else f"{100 * a['win']:.1f}%"
        L.append(f"| {name} | all | all | {a['trades']} | {win} | "
                 f"{rs(a['net'])} | {a['pf']} | {rs(a['net'] / a['trades']) if a['trades'] else '-'} |")
        for kind in ("eod", "sofar"):
            for lb, st in arm[kind].items():
                f = st["full"]
                if not f["trades"]:
                    continue
                L.append(f"| | {kind} | {lb} | {f['trades']} | {100 * f['win']:.1f}% | {rs(f['net'])} | {f['pf']} | "
                         f"{rs(f['net'] / f['trades'])} |")
    L += ["", "Reading: on end-of-day labels both arms earn most of their money on trending days and lose on sideways days "
          "(PR 19 + FK: trending 320 trades +Rs 2.70 lakh, sideways 59 trades -Rs 16,640), but that label needs the whole day. "
          "On the tradable 'so far' label the split disappears (sideways-so-far is small and positive), so no regime switch "
          "built from these three measures would have kept the trending-day money and dropped the sideways losses.", "",
          "Flow as a filter (keep a trade only when the 15-minute option flow at its signal agrees with its side):", "",
          "| arm | unfiltered full (N) | kept full (N) | filter's lift, full | kept holdout (N) | kept 1-13 Nov (N) | "
          "flow agrees with side | no flow data |",
          "|---|---|---|---|---|---|---|---|"]
    for name, v in s7["flow_filter"].items():
        u, k = v["unfiltered"], v["kept"]
        ag = "-" if v.get("agree_share") is None else f"{100 * v['agree_share']:.1f}% of {v['in_window']}"
        L.append(f"| {name} | {rs(u['full']['net'])} ({u['full']['trades']}) | {rs(k['full']['net'])} ({k['full']['trades']}) | "
                 f"{rs(k['full']['net'] - u['full']['net'])} | "
                 f"{rs(k['holdout']['net'])} ({k['holdout']['trades']}) | {rs(k['oos_nov']['net'])} ({k['oos_nov']['trades']}) | "
                 f"{ag} | {v['no_flow']} |")
    L += ["", "Reading: tick-rule flow (buyer volume = the option's price rose that minute) mostly restates the index move: "
          "at an index break up, the CE rose and the PE fell, so the score agrees with the side 91-99% of the time. It adds "
          "no independent information, and the filter removes a few trades and lowers net in 8 of 9 lists."]
    L += ["", "Flow-only arm (signal from the option chain's own volume and OI: NOT the default rule; X1, MS slots):", "", HEAD]
    for name, v in s7["flow_only"].items():
        for p in ("design", "holdout", "full", "oos_nov"):
            L.append(row(f"{name} {p}", v[p]))
        L.append(f"| {name}: screen {PASS[v['screen_full']['all']]}, stands in for R72 / Liquidity: "
                 f"{'yes' if v['stands_in'] else 'no'} | | | | | | |")
    L += ["", "## BH (all variants)", "", "Variants passing every gate: "
          + (", ".join(k for k, v in bh["table"].items() if v["passes"]) or "none") + ".", "",
          "The only rows that pass are the S7_filter rows: they are R196's R72 / Liquidity trade lists (already chosen on this "
          "window by PR 19, so in sample) with 1-5% of trades removed by the flow filter, and the filter lowers their net. "
          "They are not new arms and are not evidence for the filter. No suite 5, suite 6 or flow-only variant passes.", ""]
    (RES / "summary.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
