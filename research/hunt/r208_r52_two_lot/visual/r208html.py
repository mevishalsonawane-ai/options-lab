"""R208 visual, step 2: the page (visual/r208.html) from ~/.cache/iraalgo/r208/visual.json. Daily totals only, so no
trade-level data goes into git. The template is R207's (white background, each day's amount inside its calendar box),
copied to r208html_template.txt and relabelled for three 2-lot versions (they are alternatives, not summed). The block
table shows each lot's own win rate. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SRC = Path("~/.cache/iraalgo/r208/visual.json").expanduser()
V = ("BASE", "A4", "LINK")
LAB = {"BASE": "R52 today, 2 lots", "A4": "R207: partial + trail (lot 2 on its own)",
       "LINK": "R208: linked (lot 2 locked once lot 1 sells)"}


def daily(tr: dict) -> dict:
    out = defaultdict(lambda: {k: [0.0, 0, 0] for k in V})
    for k in V:
        for t in tr[k]:
            c = out[t["day"]][k]
            c[0] += t["net"]
            c[1] += 1
            c[2] += t["net"] > 0
    return {d: {k: [round(v[0]), v[1], v[2]] for k, v in out[d].items()} for d in sorted(out)}


def dd(xs) -> float:
    eq = np.r_[0.0, np.cumsum(xs)]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def inr(x) -> str:
    return f'{"−" if x < 0 else "+"}₹{abs(x):,.0f}'


def blocks(tr: dict) -> str:
    """T1 / T2 / T3: trades, lot 1 / lot 2 win rates (the 65% goal reads the lower one), both lots together, net at 2x."""
    names = {"T1": "Apr - Dec 2025", "T2": "Jan - Jun 2026", "T3": "Jul - 13 Nov 2026"}
    rows = ""
    for k in V:
        cells = ""
        for b in ("T1", "T2", "T3"):
            x = [t for t in tr[k] if t["block"] == b]
            s = sum(t["net"] for t in x)
            n = max(1, len(x))
            w1 = 100 * sum(t["l1"] > 0 for t in x) / n
            w2 = 100 * sum(t["l2"] > 0 for t in x) / n
            wc = 100 * sum(t["net"] > 0 for t in x) / n
            cls = lambda w: ' class="neg"' if w < 65 else ""
            cells += (f'<td>{len(x)} tr · lot 1 <b{cls(w1)}>{w1:.1f}%</b> / lot 2 <b{cls(w2)}>{w2:.1f}%</b> '
                      f'(both {wc:.1f}%) · <span class="{"pos" if s > 0 else "neg"}">{inr(s)}</span></td>')
        allb = [t for t in tr[k] if t["block"]]
        tot = sum(t["net"] for t in allb)
        dl = defaultdict(float)
        for t in allb:
            dl[t["day"]] += t["net"]
        cells += f'<td>{inr(tot)} · {inr(tot / 2)} a lot · drawdown {inr(-dd([dl[d] for d in sorted(dl)]))}</td>'
        rows += f"<tr><td>{LAB[k]}</td>{cells}</tr>"
    return ('<h2>The three test blocks (each lot\'s win rate and the net at 2x; red = under 65%)</h2>'
            '<div class="card" style="overflow-x:auto"><table class="mt"><tr><th>Version</th>'
            + "".join(f"<th>{names[b]}</th>" for b in ("T1", "T2", "T3")) + "<th>All three blocks</th></tr>" + rows
            + "</table></div>")


def pre_t1(tr: dict) -> str:
    """The rows before the first block (20 Nov 2024 - 31 Mar 2025): shown in the cards and calendar, never scored."""
    s = {k: sum(t["net"] for t in tr[k] if not t["block"]) for k in V}
    return (f'<p class="sub" style="margin-top:8px">The cards, the running total and the calendar below cover the whole '
            f'window, including 20 Nov 2024 - 31 Mar 2025 (before the first test block, never used to judge): there R52 '
            f'today made {inr(s["BASE"])}, R207\'s version {inr(s["A4"])} and R208\'s linked version {inr(s["LINK"])}.</p>')


if __name__ == "__main__":
    tr = json.loads(SRC.read_text())
    best = tr["ids"]["LINK"]
    sub = ("R52 \"Open outside value\" (the 09:20 open against the previous day's value area, on the index; the option is "
           "bought), 2 lots, 20 Nov 2024 - 13 Nov 2026, real option prices, Zerodha charges, double slippage, R207's fills "
           "(a target fills only when the price trades a tick through it, at the target less slippage; the 2-lot buy pays "
           "a 2-lot order's slippage). Three versions: <b>R52 today</b> on both lots (the app's exit: -30% stop, L25 lock, "
           "09:25 no-progress exit, 60 minutes); <b>R207's closest 2-lot version</b> (at the money: lot 1 sells at +₹1,500 a "
           "lot; lot 2 trails 10% once up 10%, on its own; no stop; 60 minutes); and <b>R208's linked version</b> "
           "(in the money: lot 1 sells at +₹1,000 a lot; from the next minute lot 2's stop rises to +₹500 a lot, then "
           "₹500 higher for each further ₹500; no stop before that; 90 minutes). From R208 (1 Dec 2026): research numbers "
           "on the same window the versions were chosen on, not proven.")
    note = ('<p class="note"><b>Read this before trusting it:</b> R208 tried 216 linked versions. 67 reach 65% on each lot '
            'and a profit in every block (R207\'s 2-lot rows never did on lot 2), so the link does lift lot 2\'s win rate. '
            'But none passes R208\'s full test: against R52 today at 2 lots the best paired p is 0.033, and once the 2,489 '
            'versions tried in R207 and R208 are counted the lowest q is 0.925 (the bar is 0.10). The linked version shown here (the one with the '
            'highest win rate in its weakest block) wins 78 / 73 / 76% on lot 2, but its average win is about a third of its '
            'average loss (it needs about 73% wins to break even), its drawdown in the blocks (₹1.00 lakh) is above R52 '
            'today\'s at 2 lots (₹83k), and it makes less than R207\'s unlinked version (₹1.64 lakh a lot vs ₹2.28 lakh). '
            'A lock at breakeven (L = 0) never helps lot 2\'s win rate: its stop sale pays slippage and charges, so it '
            'closes a little under zero. The honest next step, if Boss wants one, is a logged-only shadow on new days.</p>')
    t = (HERE / "r208html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(daily(tr), separators=(",", ":")))
             .replace("__TITLE__", "R52 Open outside value, 2 lots: today vs R207's partial + trail vs R208's linked lots, "
                                   "20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", sub).replace("__EXTRA__", blocks(tr) + pre_t1(tr)))
    html = html.replace('<p class="note">How to read it:', note + '\n<p class="note">How to read it:')
    (HERE / "r208.html").write_text(html)
    print("ok", len(html), best)
