"""R209 visual: the page visual/r209.html from ~/.cache/iraalgo/r209/visual.json (written by C/r209csearch.py run, the
trade lists outside git) and results/summary.json. Daily totals only go into the HTML. Three R51 versions, not summed:
R51 today, the best version meeting the goal (or the best lead when no finalist), and the highest win-rate version with
net > 0 in every block, each at the primary 2x (R186's SLIP2). The template is R207's (white background, each day's P&L in
its box), copied here as r209html_template.txt with its labels made generic.

    python3 research/hunt/r209_r51_enhance/visual/r209html.py

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import html as H
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("~/.cache/iraalgo/r209/visual.json").expanduser()
SUMMARY = HERE.parent / "results" / "summary.json"
V = ("BASE", "BEST", "HIWIN")
NAMES = {"T1": "Apr - Dec 2025", "T2": "Jan - Jun 2026", "T3": "Jul - 13 Nov 2026"}


def daily(vis: dict) -> dict:
    out = defaultdict(lambda: {k: [0.0, 0, 0] for k in V})
    for k in V:
        for t in vis[k]["trades"]:
            c = out[t["day"]][k]
            c[0] += t["net"]
            c[1] += 1
            c[2] += t["net"] > 0
    return {d: {k: [round(v[0]), v[1], v[2]] for k, v in out[d].items()} for d in sorted(out)}


def inr(x: float) -> str:
    s = f"{abs(round(x)):,}"
    return ("−" if x < 0 else "+") + "₹" + s


def label(row: dict) -> str:
    """A plain name for a registry row."""
    rid = row["id"]
    if rid == "BASE":
        return "R51 today"
    if rid.startswith("E") and "|" in rid:
        fam, desc, money = rid.split("|")
        return f"Exit: {desc} ({money})"
    if rid.startswith(("F:", "Q:", "I:", "S:", "M:")):
        return f"Gate: {rid}"
    if rid.startswith("L_size_"):
        _, _, model, lab, ts = rid.split("_")
        return (f"2 lots, 1 lot on the weakest third of a learned score ({MODEL.get(model, model)}, label {lab}, "
                f"trained on {ts} breaks); the app's exit")
    if rid.startswith("L_skip_"):
        _, _, model, lab, ts = rid.split("_")
        return f"Skip the weakest by a learned score ({MODEL.get(model, model)}, label {lab}, {ts})"
    if rid.startswith("C-FX"):
        parts = {"C-FX1": "lock + breadth15 >= 4", "C-FX2": "lock + NIFTY 15-min return >= q50",
                 "C-FX3": "lock + LR ret30 skip", "C-FX4": "breadth15 >= 4 + LR ret30 skip",
                 "C-FX5": "lock + breadth15 >= 4 + LR ret30 skip"}
        base, _, nb = rid.partition("-nb:")
        txt = "Combination: " + parts[base] + " (lock = +Rs 1,000 locks +Rs 500, steps Rs 500, no target, no stop, 30 min, 1-ITM)"
        if nb:
            txt += f"; neighbour: {nb.replace('|', ' ')}"
        return txt
    return rid


MODEL = {"ens": "rank ensemble", "lr": "logistic", "hgb": "boosted trees", "nn": "ResMLP"}


def block_table(s: dict, vis: dict) -> str:
    rows = ""
    for k in V:
        rid = vis[k]["id"]
        r = s["baseline"] if rid == "BASE" else next(
            (x for x in s["finalists"] + s["leads_for_information"] + s["top_goal_rows"] + s["lowest_q"] +
             [s["highest_win_net_pos_every_block"]] if x["id"] == rid), None)
        cells = ""
        for b in ("T1", "T2", "T3"):
            x = r["blocks"][b]["s2"]
            net = x["net"]
            cells += (f'<td>{x["trades"]} tr · <b>{100 * (x["win"] or 0):.1f}%</b> · '
                      f'<span class="{"pos" if net > 0 else "neg"}">{inr(net)}</span>'
                      f'{" ✓" if x["goal"] else ""}</td>')
        q = "" if rid == "BASE" else f'q {r["q_joint"]:.2f} · '
        rows += (f'<tr><td>{H.escape(SHORT[k])}</td>{cells}<td>{q}DD ₹{r["max_dd"]:,}</td></tr>')
    return ('<h2>The three test blocks (win rate and net at double slippage; ✓ = the goal in that block)</h2>'
            '<div class="card" style="overflow-x:auto"><table class="mt"><tr><th>Version</th>'
            + "".join(f"<th>{NAMES[b]}</th>" for b in ("T1", "T2", "T3")) + "<th>Joint q · drawdown</th></tr>" + rows
            + "</table></div>")


SHORT = {}

if __name__ == "__main__":
    vis = json.loads(SRC.read_text())
    s = json.loads(SUMMARY.read_text())
    fin = bool(s["finalists"])
    best_id, hi_id = vis["BEST"]["id"], vis["HIWIN"]["id"]
    SHORT.update(BASE="R51 today", BEST=("Best finalist" if fin else "Best lead (not a finalist)"),
                 HIWIN="Highest win rate, net > 0 every block")
    long_best = f"{SHORT['BEST']}: {label(dict(id=best_id))}"
    long_hi = f"{SHORT['HIWIN']}: {label(dict(id=hi_id))}"
    c = s["counts"]
    sub = ("R51 Donchian 20 (each index's own 5-minute Donchian-20 break on the index; the option is bought), 20 Nov 2024 - "
           "13 Nov 2026, real option prices, Zerodha charges, double slippage (R186's SLIP2: twice the bps and twice the "
           "half-spread ticks). Three versions, not summed: <b>R51 today</b> (the app's exit: -15% stop, ladder, breakeven at "
           f"+10%, Rs 500 step lock, 30 minutes, 1-ITM, 1 lot); <b>{H.escape(long_best)}</b>; and <b>{H.escape(long_hi)}</b>. "
           f"From R209: {c['total_rows']:,} versions tried (exits, gates, learned skips, combinations), research numbers "
           "on the same window the versions were chosen on, not proven. Built 1 Dec 2026.")
    if fin:
        note = (f'<p class="note"><b>Read this before trusting it:</b> {c["finalists"]} version(s) passed R209\'s joint '
                'test (the goal in every block, BH q <= 0.10 across every version tried, a drawdown no worse than R51 '
                "today's and neighbours that also pass). No locked data is left: at most a logged-only shadow switch "
                'on new days.</p>')
    else:
        note = ('<p class="note"><b>Read this before trusting it:</b> no version passed R209\'s joint test. '
                f'{c["goal"]} of {c["total_rows"]:,} versions reach the goal in every block at double slippage, but the '
                f'best paired test against R51 today gives q {c["min_q_joint"]:.2f} after counting every version tried '
                '(the bar is 0.10). The middle version is shown for information only. The honest next step is a '
                'logged-only shadow on new days.</p>')
    t = (HERE / "r209html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(daily(vis), separators=(",", ":")))
             .replace("__TITLE__", "R51 Donchian 20: today vs the best versions, 20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", sub).replace("__EXTRA__", block_table(s, vis))
             .replace("__N_BEST__", H.escape(SHORT["BEST"])).replace("__N_HIWIN__", H.escape(SHORT["HIWIN"]))
             .replace("__S_BEST__", "Best" if fin else "Lead").replace("__S_HIWIN__", "Top win %"))
    html = html.replace('<p class="note">How to read it:', note + '\n<p class="note">How to read it:')
    html = html.replace("before 1 Apr 2025 is T1's training span", "before 1 Apr 2025 is T1's training span; versions "
                        "chosen per block or learned trade only inside the blocks")
    (HERE / "r209.html").write_text(html)
    print("ok", len(html), {k: vis[k]["id"] for k in V})
