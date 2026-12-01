"""R211 report: results/report.md (every table) and the 13 entries in research/experiments/entries/.

    python3 -I r211report.py

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r211cfg as K  # noqa: E402


def f(x, p=4):
    return "-" if x is None else (f"{x:.{p}f}" if isinstance(x, float) else str(x))


def pc(x):
    return "-" if x is None else f"{100 * x:.1f}%"


def rs(x):
    return "-" if x is None else f"Rs {x:,.0f}"


def main():
    wf = json.loads((K.RESULTS / "wf.json").read_text())
    ho = json.loads((K.RESULTS / "holdout.json").read_text()) if (K.RESULTS / "holdout.json").exists() else None
    de = json.loads((K.RESULTS / "decision.json").read_text()) if (K.RESULTS / "decision.json").exists() else None
    L = ["# R211 results (every table)", "",
         "Pre-registration: `PREREG.md` (with Amendments A and B). Signal source: the underlying; option-chain data as "
         "context only. Research only: nothing in the app changes.", ""]
    L += ["## Walk-forward, 2023 Q1 - 2026 Q1 (design)", "",
          f"Decision points scored: {wf['n_design_points']:,}.", "",
          "| model | n | AUC | p (AUC > 0.5) | right | top 20% right | quarters with top 20% >= 55% | NIFTY / BANKNIFTY / SENSEX AUC |",
          "|---|---|---|---|---|---|---|---|"]
    for m, r in wf["models"].items():
        bi = " / ".join(f(r["by_index"][u]) for u in K.TARGETS)
        L.append(f"| {m} | {r['n']:,} | {f(r['auc'])} | {f(r.get('auc_p'))} | {pc(r['right'])} | {pc(r['top20'])} | "
                 f"{r['quarters_top20_ok']} of 13 | {bi} |")
    L += ["", f"Chosen for the holdout and the money test (highest walk-forward AUC of M2 - M5): **{wf['chosen']}**.", ""]
    L += ["### Selective prediction: keep only the most confident calls (walk-forward)", "",
          "| model | " + " | ".join(f"top {int(c['keep'] * 100)}%" for c in next(iter(wf["models"].values()))["coverage"]) + " |",
          "|---|" + "---|" * len(next(iter(wf["models"].values()))["coverage"])]
    for m, r in wf["models"].items():
        L.append(f"| {m} | " + " | ".join(f"{pc(c['right'])} ({c['n']:,})" for c in r["coverage"]) + " |")
    L += ["", "### By quarter: AUC / top-20% right", "", "| quarter | " + " | ".join(wf["models"]) + " |",
          "|---|" + "---|" * len(wf["models"])]
    for q in next(iter(wf["models"].values()))["quarters"]:
        L.append(f"| {q} | " + " | ".join(f"{f(r['quarters'][q]['auc'], 3)} / {pc(r['quarters'][q]['top20'])}"
                                          for r in wf["models"].values()) + " |")
    L += ["", "### Input-group ablation (M3 trees, walk-forward AUC)", "", "| inputs | AUC | right | top 20% right |", "|---|---|---|---|"]
    for k, r in wf["ablation"].items():
        L.append(f"| {k.replace('ABL-GBM-', '')} | {f(r['auc'])} | {pc(r['right'])} | {pc(r['top20'])} |")
    L += ["", "### 15-minute label (secondary, not gated)", "", "| model | AUC | right | top 20% right |", "|---|---|---|---|"]
    for k, r in wf["y15"].items():
        L.append(f"| {k} | {f(r['auc'])} | {pc(r['right'])} | {pc(r['top20'])} |")
    L += ["", f"### Money test in the walk-forward ({wf['chosen']}, ATM option, 30 minutes, 1 lot, real fills and charges)", "",
          "| keep top X% | trades | net | per trade | won | direction right | quarters > 0 |", "|---|---|---|---|---|---|---|"]
    for x, r in wf["money"]["by_x"].items():
        qp = sum(1 for v in r.get("quarters", {}).values() if v > 0)
        L.append(f"| {float(x):.0%} | {r['n']:,} | {rs(r['net'])} | {rs(r.get('per_trade'))} | {pc(r.get('win'))} | "
                 f"{pc(r.get('right'))} | {qp} of 13 |")
    L += ["", f"X chosen on the design: {float(wf['money']['x']):.0%}.", ""]
    L += ["### The literature rules, design", "", "| rule | calls | right | p | option trades | net | per trade |", "|---|---|---|---|---|---|---|"]
    for r, v in wf["rules"].items():
        L.append(f"| {r} | {v['n']:,} | {pc(v['share'])} | {f(v['p'], 3)} | {v['trades']:,} | {rs(v['net'])} | {rs(v['per_trade'])} |")
    h2 = wf["rules"].get("H2", {})
    sub = [k for k in h2 if k.startswith(("before", "20 Nov", "after"))]
    if sub:
        L += ["", "H2 (expiry day) by era: " + "; ".join(f"{k}: {h2[k]['n']} calls, {pc(h2[k]['share'])} right, "
                                                         f"{rs(h2[k]['net'])}" for k in sub) + "."]
    if ho:
        L += ["", "## Holdout, read once (A = 1 Apr - 5 Oct 2026, a second look; B = 6 Oct - 13 Nov 2026, fresh)", "",
              "| model | A + B n | AUC | p | top 20% right | A AUC / top 20% | B AUC / top 20% | vs M1 (AUC diff, p) |",
              "|---|---|---|---|---|---|---|---|"]
        for m, r in ho["models"].items():
            vb = r.get("vs_base")
            vbs = f"{vb['stat']:+.4f}, {vb['p']:.3f}" if vb else "-"
            L.append(f"| {m} | {r['A+B']['n']:,} | {f(r['A+B']['auc'])} | {f(r['A+B'].get('auc_p'), 4)} | {pc(r['A+B']['top20'])} | "
                     f"{f(r['A']['auc'])} / {pc(r['A']['top20'])} | {f(r['B']['auc'])} / {pc(r['B']['top20'])} | {vbs} |")
        L += ["", "### Selective prediction on the holdout (A + B)", "",
              "| model | " + " | ".join(f"top {int(c['keep'] * 100)}%" for c in next(iter(ho["models"].values()))["coverage"]) + " |",
              "|---|" + "---|" * len(next(iter(ho["models"].values()))["coverage"])]
        for m, r in ho["models"].items():
            L.append(f"| {m} | " + " | ".join(f"{pc(c['right'])} ({c['n']:,})" for c in r["coverage"]) + " |")
        mo = ho["money"]
        L += ["", f"### Money test on the holdout ({mo['chosen']}, top {float(mo['x']):.0%})", "",
              "| window | trades | net | per trade | won | direction right |", "|---|---|---|---|---|---|"]
        for w in ("A+B", "A", "B"):
            r = mo[w]
            L.append(f"| {w} | {r['n']:,} | {rs(r['net'])} | {rs(r.get('per_trade'))} | {pc(r.get('win'))} | {pc(r.get('right'))} |")
        L += ["", f"Random-side twin p (A + B): {mo['twin_p']:.3f}.", "",
              "### The literature rules, holdout", "", "| rule | A + B calls | right | p | trades | net | A right | B right |",
              "|---|---|---|---|---|---|---|---|"]
        for r, v in ho["rules"].items():
            a = v["A+B"]
            L.append(f"| {r} | {a['n']:,} | {pc(a['share'])} | {f(a['p'], 3)} | {a['trades']:,} | {rs(a['net'])} | "
                     f"{pc(v['A']['share'])} | {pc(v['B']['share'])} |")
    if de:
        L += ["", f"## Gates (BH over m = {de['m_total']:,})", "", "| test | p | q | pass | why not |", "|---|---|---|---|---|"]
        for t, v in de["tests"].items():
            L.append(f"| {t} | {f(v['p'], 4)} | {f(v['q'], 3)} | {'yes' if v['pass'] else 'no'} | {'; '.join(v['why'])} |")
        L += ["", f"**Passed: {len(de['passed'])} of {len(de['tests'])}.**"]
    (K.RESULTS / "report.md").write_text("\n".join(L) + "\n")
    if de and ho:
        entries(wf, ho, de)


DESC = {
    "T1-LOG": ("logistic regression", "M2-LOG"), "T1-GBM": ("gradient-boosted trees", "M3-GBM"),
    "T1-DEEP": ("a 6-layer neural network", "M4-DEEP"), "T1-SEQ": ("a convolution + GRU network over the last 120 minutes", "M5-SEQ"),
}
RULE_TXT = {
    "H1a": "late-day momentum: the side of yesterday's close -> 14:39, for 14:40 -> 15:10 (Baltussen et al. 2021)",
    "H1b": "late-day momentum switched by dealer gamma (momentum when GEX < 0, reversal when > 0)",
    "H2": "expiry day: the opposite of the 09:15 -> 11:59 move, for 12:00 -> 15:00 (SEBI's 3 Jul 2025 order's pattern)",
    "H3": "constituent order flow: the side of the stocks' 15-minute signed-volume imbalance (top 20%), next 30 minutes",
    "H4": "constituents ahead of the index: the side of stocks' 5-minute return minus the index's (top 20%), next 30 minutes",
    "H5": "FII disagreeing with the gap: yesterday's FII index-futures long-share change against the gap, 09:20 -> 10:15",
    "H6a": "ES futures lead: the side of the latest completed ES=F hour, next 30 minutes",
    "H6b": "Hang Seng leads: the side of the latest completed ^HSI hour, next 30 minutes",
}


def entries(wf, ho, de):
    out = K.ROOT / "research" / "experiments" / "entries"
    base = {"date": "2026-12-01", "doc": "research/hunt/r211_direction/results/report.md",
            "data_version": "gdrive:IraAlgo-data-lake (index, VIX, 59 stocks and the nearest-expiry option chain at 1 minute, "
                            "1 Oct 2021 - 13 Nov 2026; NSE participant OI and bhavcopies; NSDL FPI; Yahoo 1-hour foreign "
                            "bars from Jul 2024), layers at gdrive:IraAlgo-data-lake/derived/r211",
            "period": {"design": "2022-01-03..2026-03-31 (walk-forward quarters 2023 Q1 - 2026 Q1)",
                       "holdout": "A 2026-04-01..2026-10-05 (second look) + B 2026-10-06..2026-11-13 (fresh), read once"},
            "instruments": list(K.TARGETS), "prereg": "research/hunt/r211_direction/PREREG.md"}
    for t, v in de["tests"].items():
        e = dict(base)
        e["id"] = f"r211-{t.lower()}"
        e["holdout_read"] = True
        e["verdict"] = "passed" if v["pass"] else "rejected"
        e["variants_tried"] = 1
        e["notes"] = "Research only; nothing in the app changes."
        if t in DESC:
            name, m = DESC[t]
            h = ho["models"][m]
            w = wf["models"][m]
            e["title"] = f"R211 {t}: does {name} over every input family predict the index's 30-minute direction usefully?"
            e["family"] = "ml"
            e["features"] = ["signal source: the underlying (index, stocks, other indices, VIX, daily positioning); option "
                             "chain only as context (IV, OI, dealer gamma)"]
            e["hypothesis"] = ("holdout AUC > 0.5 (p < 0.05) and >= 0.530, top 20% right >= 55% (fresh months >= 53%), "
                               "above M1-LOG-B, and >= 55% in 9 of 13 walk-forward quarters")
            e["model_or_rule"] = f"{m} (r211study.SPEC, r211nets)"
            e["settings"] = "research/hunt/r211_direction/r211cfg.py; PREREG.md sections 3 - 5 and Amendments A, B"
            e["results"] = {"summary": (f"Walk-forward {w['n']} points: AUC {w['auc']:.4f}, right {100 * w['right']:.1f}%, "
                                        f"top 20% right {100 * w['top20']:.1f}%. Holdout {h['A+B']['n']} points: AUC "
                                        f"{h['A+B']['auc']:.4f} (p {h['boot']['p']:.4f}), top 20% right "
                                        f"{100 * h['A+B']['top20']:.1f}%. " + ("Passes." if v["pass"] else
                                                                            "Does not pass: " + "; ".join(v["why"]))),
                            "costs": "none (index direction only)"}
        elif t == "T2-MONEY":
            mo = ho["money"]
            wm = wf["money"]["by_x"][str(wf["money"]["x"])]
            e["title"] = f"R211 T2: does {mo['chosen']}'s most confident {float(mo['x']):.0%} pay an ATM option buyer (30 minutes)?"
            e["family"] = "options-buy"
            e["features"] = ["signal source: the underlying; the trade buys the ATM option of the predicted side"]
            e["hypothesis"] = "net > 0 in the design, A and B; random-side twin p < 0.05; >= 8 of 13 design quarters > 0"
            e["model_or_rule"] = f"{mo['chosen']}, confidence in the top {float(mo['x']):.0%} of its training rows"
            e["settings"] = "PREREG.md section 7; research/obuy/costs.py ('liq' fills, 'dated' charges); 1 lot"
            e["results"] = {"summary": (f"Design {wm['n']} trades, net Rs {wm['net']:,.0f}; holdout {mo['A+B']['n']} trades, "
                                        f"net Rs {mo['A+B']['net']:,.0f} (A Rs {mo['A']['net']:,.0f}, B Rs {mo['B']['net']:,.0f}); "
                                        f"twin p {mo['twin_p']:.3f}. " + ("Passes." if v["pass"] else
                                                                          "Does not pass: " + "; ".join(v["why"]))),
                            "costs": "real: 'liq' fills (5 bps + 1 - 4 ticks), 'dated' charges, 1 lot"}
        else:
            r = t.split("-")[1]
            d, h = wf["rules"][r], ho["rules"][r]["A+B"]
            e["title"] = f"R211 {t}: {RULE_TXT[r]}"
            e["family"] = "direction"
            e["features"] = ["signal source: the underlying" + (" (dealer gamma from the option chain as the switch)"
                                                                 if r == "H1b" else "")]
            e["hypothesis"] = "share right > 50% (p < 0.05) in the design and the holdout, >= 53% on the holdout, option net > 0 in both"
            e["model_or_rule"] = RULE_TXT[r]
            e["settings"] = "PREREG.md section 6 and Amendment A"
            e["results"] = {"summary": (f"Design {d['n']} calls, {100 * d['share']:.1f}% right (p {d['p']:.3f}), option net "
                                        f"Rs {d['net']:,.0f} over {d['trades']} trades. Holdout {h['n']} calls, "
                                        f"{100 * h['share']:.1f}% right (p {h['p']:.3f}), net Rs {h['net']:,.0f} over "
                                        f"{h['trades']} trades. " + ("Passes." if v["pass"] else
                                                                     "Does not pass: " + "; ".join(v["why"]))),
                            "costs": "real: 'liq' fills, 'dated' charges, 1 lot"}
        e["results"]["bh"] = f"q {v['q']:.3g} over m = {de['m_total']}"
        (out / f"{e['id']}.yaml").write_text(to_yaml(e))


def to_yaml(e: dict) -> str:
    import yaml
    order = ["id", "title", "family", "date", "doc", "data_version", "period", "instruments", "features", "hypothesis",
             "model_or_rule", "settings", "prereg", "variants_tried", "results", "holdout_read", "verdict", "notes"]
    return yaml.safe_dump({k: e[k] for k in order if k in e}, sort_keys=False, allow_unicode=True, width=120)


if __name__ == "__main__":
    main()
