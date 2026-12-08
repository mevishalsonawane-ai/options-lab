"""R198 report: results/summary.md tables from results/r198_gap.json and results/r198_overlap.json (aggregates only).

    python3 -I research/hunt/r198_gap_overlap/r198report.py      # prints the tables; summary.md quotes them

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as K  # noqa: E402


def rs(x) -> str:
    if x is None:
        return "-"
    x = round(float(x))
    s = f"{abs(x):,}"
    head, _, tail = s.rpartition(",")
    if head:                                 # Indian grouping: 1,83,508
        h = head.replace(",", "")
        g = []
        while len(h) > 2:
            g.insert(0, h[-2:])
            h = h[:-2]
        if h:
            g.insert(0, h)
        s = ",".join(g) + "," + tail
    return ("-Rs " if x < 0 else "Rs ") + s


def signed(x) -> str:
    return ("+" if x >= 0 else "") + rs(x).replace("Rs ", "Rs ")


def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def gap_tables(g: dict) -> str:
    out = []
    for arm in ("R72 B2x", "Liquidity A"):
        a = g[arm]
        b, c = a["base"], a["claim"]
        out.append(f"### {arm}: R196 base {b['trades']} trades, {pct(b['win'])}, {rs(b['net'])}, PF {b['pf']}; PR 19 claim "
                   f"{c['trades'] or '-'} trades, {pct(c['win'])}, {rs(c['net'])}, PF {c['pf']}; gap {rs(a['gap'])}\n")
        out.append("One switch at a time (from R196's base):\n")
        out.append("| switch | trades | win | net | change | PF |")
        out.append("|---|---|---|---|---|---|")
        for lab, s in a["one_at_a_time"].items():
            tag = " (sensitivity)" if s["sensitivity"] else ""
            out.append(f"| {lab}{tag} | {s['trades']} | {pct(s['win'])} | {rs(s['net'])} | {signed(s['delta'])} | {s['pf']} |")
        out.append("\nCumulative waterfall (each step on top of the last):\n")
        out.append("| step | trades | win | net | step change | share of the gap | PF |")
        out.append("|---|---|---|---|---|---|---|")
        out.append(f"| R196 base | {b['trades']} | {pct(b['win'])} | {rs(b['net'])} | | | {b['pf']} |")
        for w in a["waterfall"]:
            share = f"{100 * w['step_delta'] / a['gap']:.0f}%" if a["gap"] else "-"
            out.append(f"| + {w['step']} | {w['trades']} | {pct(w['win'])} | {rs(w['net'])} | {signed(w['step_delta'])} | "
                       f"{share} | {w['pf']} |")
        out.append(f"| PR 19 claim | {c['trades'] or '-'} | {pct(c['win'])} | {rs(c['net'])} | residual "
                   f"{signed(a['residual'])} | | {c['pf']} |\n")
    return "\n".join(out)


def overlap_tables(o: dict) -> str:
    out = []
    for label in [k for k in o if not k.startswith("_") and k != "exit_lists"]:
        out.append(f"### {label}\n")
        out.append("| period | walk | trades | win | net | PF | max DD | worst month | trades sized | net sized | PF sized | "
                   "max DD sized | worst month sized |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for p in K.PERIODS:
            for name, r in o[label].items():
                if "1 lot" in r and "periods" in r["1 lot"]:
                    a, s = r["1 lot"]["periods"][p]["stats"], r["sized"]["periods"][p]["stats"]
                else:
                    a, s = r[p]["1 lot"], r[p]["sized"]
                wm = lambda z: "-" if not z["worst_month"] else f"{z['worst_month'][0]} {rs(z['worst_month'][1])}"
                out.append(f"| {p} | {name} | {a['trades']} | {pct(a['win'])} | {rs(a['net'])} | {a['pf'] or '-'} | "
                           f"{rs(a['max_dd'])} | {wm(a)} | {s['trades']} | {rs(s['net'])} | {s['pf'] or '-'} | "
                           f"{rs(s['max_dd'])} | {wm(s)} |")
        st = o[label]["strict one position"]
        out.append(f"\nStrict walk skips (whole sample): 1 lot {st['1 lot']['counts']}; sized {st['sized']['counts']}\n")
    return "\n".join(out)


if __name__ == "__main__":
    g = json.loads((K.RESULTS / "r198_gap.json").read_text())
    o = json.loads((K.RESULTS / "r198_overlap.json").read_text())
    print("checks:", json.dumps(g["_checks"], indent=1))
    print(gap_tables(g))
    print(overlap_tables(o))
