"""R197 (fk_liq) report: results/r197_fk.json + results/r197_liqbooks.json -> results/summary.md (aggregates only).
The verdicts follow PREREG.md's fixed rules (`close`). Plain-English notes, 29 Nov 2026.

    python3 -I research/hunt/r197_gemini_catalogue/fk_liq/r197report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import r197cfg as K

PN = {"design": "Jul 24-Dec 25", "jan_oct_2026": "Jan-Oct 26", "nov_2026": "1-13 Nov 26", "jul24_oct26": "Jul 24-Oct 26"}


def rs(x):
    return "-" if x is None else f"{x:,.0f}"


def pc(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def close(ours: dict, claim: dict) -> str:
    """PREREG Suite 4: N within +-15%, win within +-4 points, net within +-25%. Pure."""
    ok_n = abs(ours["trades"] - claim["trades"]) <= 0.15 * claim["trades"]
    ok_w = ours["win"] is not None and abs(ours["win"] - claim["win"]) <= 0.04 + 1e-9
    ok_r = abs(ours["net"] - claim["net"]) <= 0.25 * abs(claim["net"])
    return "reproduces" if (ok_n and ok_w and ok_r) else ("partly" if (ok_n or ok_w or ok_r) else "doesn't")


def close_net(ours: float, claim: float) -> bool:
    return abs(ours - claim) <= 0.25 * abs(claim)


def row(lab, s, extra=""):
    return (f"| {lab} | {s['trades']} | {pc(s['win'])} | {rs(s['net'])} | {rs(s['net_2x'])} | {s['pf'] or '-'} | "
            f"{rs(s['max_dd'])} | {s['day_t'] if s['day_t'] is not None else '-'} |{extra}")


HDR = "| | trades | win | net Rs | net 2x | PF | max DD | day-t |\n|---|---|---|---|---|---|---|---|"


def suite4(r: dict) -> list:
    g = r["gemini_claim"]
    L = ["## Suite 4: FK robustness", "",
         "Both arms as R196 built them (R72 = F1's pool: str + brk + wick, X1; Liquidity = UP-3, X1), ATM, 1 lot. Parity: "
         f"R72 alone = R196 F1s ({r['checks']['r72_alone_vs_F1s']['r197']} trades, both), Liquidity alone = R196 FK "
         f"({r['checks']['liq_alone_vs_FK']['r197']}), the R196 combine on Jan - Oct 2026 = "
         f"{r['checks']['combine_jan_oct_2026']['trades']} trades, {pc(r['checks']['combine_jan_oct_2026']['win'])}, "
         f"Rs {rs(r['checks']['combine_jan_oct_2026']['net'])} (R196: 113 / 78.8% / Rs 65,230).", "",
         "### Gemini's 167 (Jan - Oct 2026, fixed 0.60 / 0.70, 30 minutes): which reading gives it", "",
         "| reading | trades | win | net Rs | net 2x | PF | max DD | day-t | verdict vs claim |",
         "|---|---|---|---|---|---|---|---|---|",
         row("**Gemini's claim**", dict(trades=g["trades"], win=g["win"], net=g["net"], net_2x=g["net_2x"], pf=g["pf"],
                                         max_dd=g["max_dd"], day_t=g["day_t"]), " - |")]
    for k, s in r["gemini_readings_jan_oct_2026"].items():
        L.append(row(k, s, f" {close(s, g)} |"))
    # grids
    ga = r["grid_arm_p1"]
    L += ["", "### Grid (each arm alone, first trade a day <= 13:30; net Rs / trades)", ""]
    for arm, fx in (("R72", "w30_t0.70"), ("LIQ", "w30_t0.60")):
        for p in ("design", "jan_oct_2026"):
            v = {k: x[p]["net"] for k, x in ga[arm].items()}
            arr = np.array(list(v.values()))
            w2030 = np.array([x for k, x in v.items() if k.startswith(("w20", "w30"))])
            L.append(f"- {arm}, {PN[p]}: the published config ({fx}) makes Rs {rs(v[fx])} "
                     f"({ga[arm][fx][p]['trades']} trades), rank {int((arr > v[fx]).sum()) + 1} of 52; best "
                     f"{max(v, key=v.get)} Rs {rs(max(arr))}; median of all 52 Rs {rs(float(np.median(arr)))}, of the "
                     f"20 / 30-minute ones Rs {rs(float(np.median(w2030)))}.")
    L += ["", "| R72 net Rs, Jan-Oct 26 | " + " | ".join(f"{t:.2f}" for t in K.THRESHOLDS) + " |",
          "|---|" + "---|" * len(K.THRESHOLDS)]
    for w in K.WINDOWS:
        L.append(f"| w{w} | " + " | ".join(rs(ga["R72"][f"w{w}_t{t:.2f}"]["jan_oct_2026"]["net"]) for t in K.THRESHOLDS) + " |")
    L += ["", "| Liq net Rs, Jan-Oct 26 | " + " | ".join(f"{t:.2f}" for t in K.THRESHOLDS) + " |",
          "|---|" + "---|" * len(K.THRESHOLDS)]
    for w in K.WINDOWS:
        L.append(f"| w{w} | " + " | ".join(rs(ga["LIQ"][f"w{w}_t{t:.2f}"]["jan_oct_2026"]["net"]) for t in K.THRESHOLDS) + " |")
    gc = r["grid_comb_thresholds_w30"]
    for p in ("design", "jan_oct_2026"):
        v = np.array([x[p]["net"] for x in gc.values()])
        fx = gc["r72t0.70_liqt0.60"][p]["net"]
        L.append(f"\nCombined (R196 combine), 13 x 13 threshold pairs at 30 minutes, {PN[p]}: the published pair makes "
                 f"Rs {rs(fx)}, rank {int((v > fx).sum()) + 1} of 169; min Rs {rs(v.min())}, median Rs "
                 f"{rs(float(np.median(v)))}, max Rs {rs(v.max())}.")
    gw = r["grid_comb_windows"]
    L.append("\nCombined, window pairs at 0.70 / 0.60 (Jan - Oct 2026 net Rs): " + "; ".join(
        f"{k} {rs(x['jan_oct_2026']['net'])}" for k, x in gw.items()) + ".")
    L += ["", "Tie-breakers (P2, one shared position, fixed config):", "", HDR.replace("| |", "| tie, period |", 1)]
    for tb, s in r["p2_tiebreak_fixed"].items():
        for p in ("design", "jan_oct_2026", "nov_2026"):
            L.append(row(f"{tb}, {PN[p]}", s[p]))
    # walk-forward P1
    w = r["wf_p1"]
    L += ["", "### Anchored walk-forward, P1 (R196 combine; primary)", "",
          "Each quarter's windows and thresholds picked per arm on 1 Jul 2024 - the day before the quarter (highest "
          "day-t, >= 30 trades), then applied to the quarter only.", "",
          "| quarter | R72 pick (w, thr) | Liq pick (w, thr) | WF trades | WF win | WF net | WF net 2x | WF PF | WF DD | WF day-t | fixed net | fixed trades | no-FK net |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, (lab, _, _) in enumerate(K.QUARTERS):
        s, f, n = w["combined"]["quarters"][lab], w["fixed"]["quarters"][lab], w["no_fk"]["quarters"][lab]
        p72, pl = w["R72"]["picks"][i]["config"], w["LIQ"]["picks"][i]["config"]
        L.append(f"| {lab} | {p72[0]}, {p72[1]:.2f} | {pl[0]}, {pl[1]:.2f} | {s['trades']} | {pc(s['win'])} | "
                 f"{rs(s['net'])} | {rs(s['net_2x'])} | {s['pf'] or '-'} | {rs(s['max_dd'])} | {s['day_t']} | "
                 f"{rs(f['net'])} | {f['trades']} | {rs(n['net'])} |")
    L += ["", HDR.replace("| |", "| Apr 2025 - Oct 2026 (6 quarters) |", 1),
          row("walk-forward (honest)", w["combined"]["quarters"]["total"]),
          row("fixed 0.60 / 0.70, 30 min (in sample)", w["fixed"]["quarters"]["total"]),
          row("no FK gate", w["no_fk"]["quarters"]["total"]),
          row("R72 arm, walk-forward", w["R72"]["quarters"]["total"]),
          row("R72 arm, fixed", w["fixed"]["R72"]["total"]),
          row("Liq arm, walk-forward", w["LIQ"]["quarters"]["total"]),
          row("Liq arm, fixed", w["fixed"]["LIQ"]["total"])]
    g1 = w["overfit_gap_total"]
    L.append(f"\n**Overfit gap (P1):** fixed minus walk-forward = Rs {rs(g1['net'])} ({100 * g1['share_of_fixed_net']:.0f}% "
             f"of the fixed net; 2x Rs {rs(g1['net_2x'])}), win {100 * g1['win']:+.1f} points, day-t {g1['day_t']:+.2f}. "
             f"Per arm: R72 Rs {rs(w['overfit_gap_per_arm']['R72']['net'])} "
             f"({100 * w['overfit_gap_per_arm']['R72']['share_of_fixed_net']:.0f}%), Liquidity Rs "
             f"{rs(w['overfit_gap_per_arm']['LIQ']['net'])} ({100 * w['overfit_gap_per_arm']['LIQ']['share_of_fixed_net']:.0f}%).")
    L.append(f"\n1 - 13 Nov 2026 (7th step, trained to 31 Oct; R72 {w['R72']['nov_pick']['config']}, Liq "
             f"{w['LIQ']['nov_pick']['config']}): walk-forward {w['combined']['nov']['trades']} trades, "
             f"{pc(w['combined']['nov']['win'])}, Rs {rs(w['combined']['nov']['net'])}; fixed {w['fixed']['nov']['trades']} "
             f"trades, Rs {rs(w['fixed']['nov']['net'])}; no FK {w['no_fk']['nov']['trades']} trades, Rs "
             f"{rs(w['no_fk']['nov']['net'])}. Too few to judge.")
    # walk-forward P2
    w2 = r["wf_p2"]
    L += ["", "### Anchored walk-forward, P2 (one shared position; tie-breaker also picked on training)", "",
          "| quarter | R72 pick | Liq pick | tie | trades | win | net | net 2x | PF | DD | day-t |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, (lab, _, _) in enumerate(K.QUARTERS):
        s, pk = w2["quarters"][lab], w2["picks"][i]
        L.append(f"| {lab} | {pk['r72'][0]}, {pk['r72'][1]:.2f} | {pk['liq'][0]}, {pk['liq'][1]:.2f} | {pk['tiebreak']} | "
                 f"{s['trades']} | {pc(s['win'])} | {rs(s['net'])} | {rs(s['net_2x'])} | {s['pf'] or '-'} | "
                 f"{rs(s['max_dd'])} | {s['day_t']} |")
    L += ["", HDR.replace("| |", "| Apr 2025 - Oct 2026, P2 |", 1), row("walk-forward", w2["quarters"]["total"])]
    for tb in K.TIEBREAKS:
        L.append(row(f"fixed, tie {tb}", w2["fixed"][tb]["total"]))
    L.append(row("no FK gate (tie liq)", w2["no_fk"]["total"]))
    L.append(f"\nOverfit gap (P2, fixed tie r72 - walk-forward): Rs {rs(w2['overfit_gap_total']['r72']['net'])} "
             f"({100 * w2['overfit_gap_total']['r72']['share_of_fixed_net']:.0f}%). 1 - 13 Nov 2026: walk-forward "
             f"{w2['nov']['trades']} trades Rs {rs(w2['nov']['net'])}; fixed {w2['fixed_nov']['r72']['trades']} trades Rs "
             f"{rs(w2['fixed_nov']['r72']['net'])}.")
    return L


def suite3(r: dict) -> list:
    L = ["", "## Suite 3 extension: Liquidity full book audit", "",
         f"Parity: the 8 Ex-BN books with UP-3's gates give R196 A ({r['checks']['A']['r197']} trades, Rs "
         f"{rs(r['checks']['A']['net_r197'])}, both), the 10 books give R196 H ({r['checks']['H']['r197']}). Raw = "
         "LiquidityRules' own rules only (room, no expiry day); X1, ATM, 1 lot, one position.", "",
         "### Every book alone (Jul 2024 - Oct 2026; descriptive)", "",
         "| book | raw trades | raw win | raw net | raw PF | raw day-t | raw Jan-Oct 26 | UP-3 trades | UP-3 win | UP-3 net | UP-3 PF | UP-3 day-t | UP-3 Jan-Oct 26 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for b, v in r["per_book"].items():
        x, u = v["raw"]["jul24_oct26"], v["up3"]["jul24_oct26"]
        lab = b if b in K.BOOKS10 else f"{b} (extension)"
        L.append(f"| {lab} | {x['trades']} | {pc(x['win'])} | {rs(x['net'])} | {x['pf'] or '-'} | {x['day_t']} | "
                 f"{rs(v['raw']['jan_oct_2026']['net'])} | {u['trades']} | {pc(u['win'])} | {rs(u['net'])} | "
                 f"{u['pf'] or '-'} | {u['day_t']} | {rs(v['up3']['jan_oct_2026']['net'])} |")
    L += ["", "### Single-filter ablations on the pooled 10-chart raw base (one position)", "",
          "Paired test: daily (filtered - raw) over the days either traded, one-sided for 'adds money'; BH across the 12.", "",
          "| filter | pass rate | trades | win | net | net 2x | PF | max DD | own day-t | paired mean Rs/day | paired t | p | BH q | design paired mean | Jan-Oct 26 net | Jan-Oct 26 paired t | helps |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    raw = r["raw10"]["jul24_oct26"]
    L.append(f"| raw (base) | 100% | {raw['trades']} | {pc(raw['win'])} | {rs(raw['net'])} | {rs(raw['net_2x'])} | "
             f"{raw['pf']} | {rs(raw['max_dd'])} | {raw['day_t']} | - | - | - | - | - | "
             f"{rs(r['raw10']['jan_oct_2026']['net'])} | - | - |")
    for f, e in r["ablations"].items():
        s, pd_ = e["periods"]["jul24_oct26"], e["paired"]["jul24_oct26"]
        L.append(f"| {f} | {pc(r['funnel']['filter_pass_rate'][f])} | {s['trades']} | {pc(s['win'])} | {rs(s['net'])} | "
                 f"{rs(s['net_2x'])} | {s['pf'] or '-'} | {rs(s['max_dd'])} | {s['day_t']} | {pd_['mean']} | {pd_['t']} | "
                 f"{pd_['p']} | {e['bh_q_jul24_oct26']} | {e['paired']['design']['mean']} | "
                 f"{rs(e['periods']['jan_oct_2026']['net'])} | {e['paired']['jan_oct_2026']['t']} | "
                 f"{'yes' if e['helps'] else 'no'} |")
    nh = sum(e["helps"] for e in r["ablations"].values())
    L.append(f"\nFilters that pass the pre-registered bar (BH q <= 0.10 and a positive paired mean on both design and "
             f"Jan - Oct 2026): {nh} of 12.")
    g = r["gemini_claim"]
    L += ["", "### Gemini's numbers under three readings (Jul 2024 - Oct 2026)", "",
          "| reading | raw net | wick net | expanding net / PF / DD | decaying net |", "|---|---|---|---|---|",
          f"| **Gemini** | {rs(g['raw']['net'])} | {rs(g['wick']['net'])} | {rs(g['strad_exp']['net'])} / "
          f"{g['strad_exp']['pf']} / {rs(g['strad_exp']['max_dd'])} | {rs(g['strad_dec']['net'])} |"]
    for lab, v in r["gemini_readings"].items():
        e = v["strad_exp"]["jul24_oct26"]
        L.append(f"| {lab} | {rs(v['raw']['jul24_oct26']['net'])} ({v['raw']['jul24_oct26']['trades']}) | "
                 f"{rs(v['wick']['jul24_oct26']['net'])} ({v['wick']['jul24_oct26']['trades']}) | {rs(e['net'])} / {e['pf']} / "
                 f"{rs(e['max_dd'])} ({e['trades']}) | {rs(v['strad_dec']['jul24_oct26']['net'])} "
                 f"({v['strad_dec']['jul24_oct26']['trades']}) |")
    return L


READING = [
    "## Reading (plain English)", "",
    "**Suite 4 (FK robustness).**",
    "- Gemini's 167 is the two arms in ONE shared account with one position at a time and R72 first on a tie: 172 trades, "
    "73.8% wins, Rs 74,293 (2x Rs 72,180) on Jan - Oct 2026 - within the tolerance on N, win and net, but PF 1.68 (claim 1.80), "
    "max DD Rs 14,995 (claim 12,789) and day-t 2.19 (claim 2.86) are weaker. R196's combine (one trade a day per arm) is 113 / "
    "78.8% / Rs 65,230.",
    "- The published Liquidity gate (Parkinson 30 min >= 0.60) is the single best of 52 configs on BOTH Jul 2024 - Dec 2025 and "
    "Jan - Oct 2026, and the published pair is the best of 169 threshold pairs on the design period: a peak, not a plateau. R72's "
    "semi-vol gate is flatter (0.40 - 0.65 all similar; 0.70 is mid-pack in 2026).",
    "- Liquidity's 45 / 60-minute windows collapse (Jan - Oct 2026 about -Rs 5k to -Rs 15k) because the ratio needs 23 / 30 "
    "bars of today's session, so nothing before about 09:38 / 09:45 can pass. Of the 419 gated UP-3 candidates (before FK), "
    "the 100 with a signal minute up to 09:36 net +Rs 83,586 together, the other 319 +Rs 63,267 (each priced alone, all "
    "periods). The window choice is really 'trade the first half hour or not'.",
    "- The honest number: the 6-quarter anchored walk-forward (P1) made 187 trades, 74.9%, Rs 1,04,934 (2x Rs 1,02,642), PF "
    "2.28, max DD Rs 9,828, day-t 4.23 on Apr 2025 - Oct 2026, against Rs 1,31,385 (220 trades, day-t 4.92) for the fixed "
    "in-sample config: an overfit gap of Rs 26,451 (20%; Liquidity 26%, R72 14%). It still beats no FK gate (304 trades, 68.1%, "
    "Rs 83,820, PF 1.48, day-t 2.45). Every quarter is positive, but Q3 2025 (t 0.37) and Q6 2026 (t 0.93) are weak.",
    "- In the shared one-position account (P2) the gap is larger: walk-forward Rs 1,05,133 (279 trades, 72.0%, PF 1.62, t 2.84) "
    "against Rs 1,57,170 fixed (tie r72): 33%; and the walk-forward FK system makes about the same as no FK gate (Rs 1,08,030, "
    "465 trades, 65.2%). There the gate buys a higher win rate and PF, not more money.",
    "- Caveat that no walk-forward fixes: the arms' other filters and the X1 exit were chosen by PR 19 on all of Jul 2024 - Oct "
    "2026, so even the walk-forward 2025 quarters are in its sample. 1 - 13 Nov 2026: 3 - 5 trades, all variants lost money.",
    "",
    "**Suite 3 (Liquidity books).**",
    "- Raw Liquidity (its own rules only) on the 10 charts in one account: 1,192 trades, 59.2%, Rs 26,135, PF 1.03, max DD "
    "Rs 75,096, day-t 0.43; Jan - Oct 2026 -Rs 20,298. On its own it has no edge.",
    "- No single filter passes Benjamini-Hochberg (0 of 12 at q <= 0.10). The opposing wick is the strongest (+Rs 83,609 on "
    "1,061 trades; paired p 0.019, BH q 0.23); the expanding straddle makes Rs 77,726 on 419 trades (PF 1.31, DD Rs 27,425) "
    "but its paired test is weak (p 0.17) and it lost Rs 2,913 on Jan - Oct 2026; the decaying straddle loses Rs 17,391 (753). "
    "NIFTY EMA20 alignment passes 96% of signals (nearly redundant); sub-HL order, body, OI unwinding, DTE >= 3, morning / "
    "afternoon and 5m / HTF all add nothing.",
    "- Gemini's raw +Rs 64,258 and wick +Rs 1,02,650 look like the 10 books each run alone and summed (ours Rs 68,388 and "
    "Rs 1,20,763), not one account. Its expanding-straddle PF 1.51 / DD Rs 19,179 is better than any reading here (PF 1.28 - "
    "1.33, DD Rs 15,861 - 27,425).",
    "- Per book, BANKNIFTY loses with UP-3's gates (BN15 -Rs 1,982, BN5 -Rs 14,751), in line with PR 19's Ex-BN choice; of the "
    "extension books SENSEX30 and BN30 lose raw and gated.",
    "",
]


def main():
    fk = json.loads((K.RESULTS / "r197_fk.json").read_text())
    lb = json.loads((K.RESULTS / "r197_liqbooks.json").read_text())
    L = ["# R197 (fk_liq): re-testing Gemini's FK robustness suite and Liquidity full book audit", "",
         "Pre-registration: `PREREG.md` (written before any R197 number). Signal source: the index (1 / 5 / 15 / 30-minute "
         "candles); ATM IV, straddle and OI are chain context; only ATM options are bought. R196 / R29's engine, fills and "
         "charges (`Costs('app')`), X1 exit, 1 lot, rupees net. 2x = twice the half-spread. Day-t = t of daily totals on "
         "days with a trade. Sample sizes are the trade counts in each row.", "",
         "**Honesty caveat.** PR 19 / Gemini chose the arms' filters (UP-3; str + brk + wick), the X1 exit and the FK gates on "
         "Jul 2024 - Oct 2026. The walk-forward below only removes the look-ahead in the FK threshold and window choice; it "
         "cannot remove the rest. Only 1 - 13 Nov 2026 (9 sessions) is truly after the data. Nothing here changes the app.", ""]
    L += READING + suite4(fk) + suite3(lb)
    (K.RESULTS / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
