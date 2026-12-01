"""R207 visual, step 2: the page (visual/r207_best.html) from ~/.cache/iraalgo/r207/visual.json. Daily totals only, so no
trade-level data goes into git. The template is R202's calendar adapted to three alternative R52 versions (they are not
summed). Plain-English notes, 1 Dec 2026; Amendment C rerun the same day (the block table shows each lot's win rate for
the 2-lot version). The template (white background) is not written here.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("~/.cache/iraalgo/r207/visual.json").expanduser()
V = ("BASE", "LOCK", "TWO")


def daily(tr: dict) -> dict:
    out = defaultdict(lambda: {k: [0.0, 0, 0] for k in V})
    for k in V:
        for t in tr[k]:
            c = out[t["day"]][k]
            c[0] += t["net"]
            c[1] += 1
            c[2] += t["net"] > 0
    return {d: {k: [round(v[0]), v[1], v[2]] for k, v in out[d].items()} for d in sorted(out)}


def blocks(tr: dict) -> str:
    """The three test blocks: trades, win rate and net at 2x. For a 2-lot version each lot's own win rate is shown (lot 1 /
    lot 2, Amendment C: the 65% goal reads the lower one) and the whole position's rate beside it."""
    names = {"T1": "Apr - Dec 2025", "T2": "Jan - Jun 2026", "T3": "Jul - 13 Nov 2026"}
    rows = ""
    for k, lab in (("BASE", "R52 today"), ("LOCK", "Best 1 lot: step lock"),
                   ("TWO", "2 lots: partial + trail (lot 2 under 65%)")):
        cells = ""
        for b in ("T1", "T2", "T3"):
            x = [t for t in tr[k] if t["block"] == b]
            s = sum(t["net"] for t in x)
            n = max(1, len(x))
            if x and x[0]["lots"] == 2:
                w1 = 100 * sum(t["l1"] > 0 for t in x) / n
                w2 = 100 * sum((t["l2"] or 0) > 0 for t in x) / n
                wc = 100 * sum(t["net"] > 0 for t in x) / n
                w = (f'lot 1 <b>{w1:.1f}%</b> / lot 2 <b{" class=neg" if w2 < 65 else ""}>{w2:.1f}%</b> '
                     f'(both lots {wc:.1f}%)')
            else:
                w = f'<b>{100 * sum(t["net"] > 0 for t in x) / n:.1f}%</b>'
            cells += (f'<td>{len(x)} tr · {w} · <span class="{"pos" if s > 0 else "neg"}">{"−" if s < 0 else "+"}'
                      f'₹{abs(s):,.0f}</span></td>')
        rows += f"<tr><td>{lab}</td>{cells}</tr>"
    return ('<h2>The three test blocks (win rate and net at 2x)</h2><div class="card" style="overflow-x:auto"><table class="mt">'
            '<tr><th>Version</th>' + "".join(f"<th>{names[b]}</th>" for b in ("T1", "T2", "T3")) + "</tr>" + rows + "</table></div>"
            '<p class="sub" style="margin-top:8px">The cards below cover the whole window, including 20 Nov 2024 - Mar 2025 '
            '(before the first test block). There the 1-lot step lock lost about Rs 3k and the 2-lot version made about '
            'Rs 64k, but the 2-lot version\'s whole-window drawdown (Rs 1.42 lakh) is far larger than in the test blocks '
            '(Rs 77k); the step lock\'s is Rs 54k (Rs 50k in the blocks).</p>')


SUB = ("R52 \"Open outside value\" (the 09:20 open against the previous day's value area, on the index; the option is bought), "
       "20 Nov 2024 - 13 Nov 2026, real option prices, Zerodha charges, double slippage, re-run after a code review "
       "(R207 Amendment C: a target fills only when the price trades a tick through it, at the target less slippage; "
       "a 2-lot buy pays the slippage of a 2-lot order; each lot of a 2-lot trade is judged on its own). Three versions: "
       "<b>R52 today</b> (the app's exit: -30% stop, L25 lock, 09:25 no-progress exit, 60 minutes); <b>the best 1-lot "
       "version</b> (step lock: at +Rs 1,500 lock +Rs 1,000, then steps of Rs 500; target Rs 3,000; -30% stop; 60 "
       "minutes); and <b>the best 2-lot version</b>, at the at-the-money strike (lot 1 sells at +Rs 1,500; lot 2 trails "
       "10% once up 10%; no stop; 60 minutes). No 2-lot version reaches 65% on each lot any more: lot 2 wins 61 - 69%, so "
       "this one is shown as the closest (the highest lower-lot win rate with a profit in every block). From R207: "
       "research numbers on the same window the versions were chosen on, not proven. Built 1 Dec 2026.")
NOTE = ('<p class="note"><b>Read this before trusting it:</b> after the fixes, no version passes R207\'s full test. 216 '
        'versions (all 1 lot) reach 65% wins and a profit in every block, but none beats R52 today by more than luck once '
        'the 2,273 versions tried are counted (best q 0.996). The 1-lot step lock shown here has a larger drawdown than R52 '
        'today and its neighbouring settings do not all reach 65%. The earlier 1-lot step lock (+Rs 1,000 locks +Rs 500, '
        'target Rs 1,500, 30 minutes: 70% / 68% / 73% wins, +Rs 1.60 lakh) keeps its neighbours and a smaller drawdown. '
        'The 2-lot version breaks even at about 58% and misses 65% on lot 2. The honest next step is a logged-only shadow '
        'on new days.</p>')

if __name__ == "__main__":
    tr = json.loads(SRC.read_text())
    t = (HERE / "r207html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(daily(tr), separators=(",", ":")))
             .replace("__TITLE__", "R52 Open outside value: today vs the best versions, 20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", SUB).replace("__EXTRA__", blocks(tr)))
    html = html.replace('<p class="note">How to read it:', NOTE + '\n<p class="note">How to read it:')
    html = html.replace("Best 2 lots: partial + trail", "2 lots: partial + trail (lot 2 under 65%)")
    (HERE / "r207_best.html").write_text(html)
    print("ok", len(html))
