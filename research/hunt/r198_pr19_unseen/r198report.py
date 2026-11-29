"""R198 report: results/r198.json + results/coverage.json -> results/tables.md (aggregates only, generated).

    python3 -I research/hunt/r198_pr19_unseen/r198report.py

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as C  # noqa: E402


def rs(x) -> str:
    if x is None:
        return "-"
    x = round(float(x))
    s = f"{abs(x):,}"
    return ("-" if x < 0 else "") + "Rs " + s


def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def row(name: str, period: str, s: dict) -> str:
    wm = s.get("worst_month")
    wm = f"{wm[0]} {rs(wm[1])}" if wm else "-"
    return (f"| {name} | {period} | {s['trades']} | {pct(s['win'])} | {rs(s['net'])} | {rs(s.get('net_2x'))} | "
            f"{'-' if s['pf'] is None else s['pf']} | {rs(s['max_dd'])} | {wm} | "
            f"{'-' if s['day_t'] is None else s['day_t']} | {'-' if s.get('day_t_2x') is None else s['day_t_2x']} |")


HEAD = ("| variant | period | trades | win | net 1x | net 2x | PF | max DD | worst month | day-t 1x | day-t 2x |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|")


def tables(res: dict) -> str:
    out = ["# R198 tables (generated from r198.json; 1 lot unless 'sized'; dated charges)", "", HEAD]
    for v in C.R72_VARIANTS:
        for p in C.YEARS:
            out.append(row(f"R72 {v}", p, res["r72"][v][p]))
    for v in C.LIQ_VARIANTS:
        for p in C.YEARS:
            out.append(row(f"Liq {v}", p, res["liq"][v][p]))
    for k in C.COMBOS:
        for p in C.YEARS:
            out.append(row(f"{k} 1 lot", p, res["combo"][k][p]["1 lot"]))
            out.append(row(f"{k} sized", p, res["combo"][k][p]["sized"]))
    out += ["", "## By index (2021-2023 total)", "", HEAD.replace("| period |", "| index |")]
    for v in C.R72_VARIANTS:
        for u, s in res["r72"][v]["total"].get("by_index", {}).items():
            out.append(row(f"R72 {v}", u, s))
    for v in C.LIQ_VARIANTS:
        for u, s in res["liq"][v]["total"].get("by_index", {}).items():
            out.append(row(f"Liq {v}", u, s))
    for k in C.COMBOS:
        for u, s in res["combo"][k]["total"].get("sized_by_index", {}).items():
            out.append(row(f"{k} sized", u, s))
    out += ["", "## Pass bar (PREREG)", "",
            "| row | in-sample win | 2021-23 win | gap (pts) | net 2x > 0 | day-t 2x >= 2 | win within 10 pts | BH q (2x) | passes |",
            "|---|---|---|---|---|---|---|---|---|"]
    tot = {**{f"R72 {v}": res["r72"][v]["total"] for v in C.R72_VARIANTS},
           **{f"Liq {v}": res["liq"][v]["total"] for v in C.LIQ_VARIANTS},
           **{f"{k} combo": res["combo"][k]["total"]["sized"] for k in C.COMBOS}}
    for k, vd in res["verdicts"].items():
        yn = lambda b: "yes" if b else "no"  # noqa: E731
        out.append(f"| {k} | {pct(vd['in_sample_win'])} | {pct(tot[k]['win'])} | {vd.get('win_gap_pts', '-')} | "
                   f"{yn(vd['net_2x_pos'])} | {yn(vd['t_ok'])} | {yn(vd['win_ok'])} | {vd['bh_q_2x']} | "
                   f"**{yn(vd['passes'])}** |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    res = json.loads((C.RESULTS / "r198.json").read_text())
    (C.RESULTS / "tables.md").write_text(tables(res))
    print(tables(res))
