"""R207 visual, step 2: the page (visual/r207_best.html) from ~/.cache/iraalgo/r207/visual.json. Daily totals only, so no
trade-level data goes into git. The template is R202's calendar adapted to three alternative R52 versions (they are not
summed). Plain-English notes, 1 Dec 2026.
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
    names = {"T1": "Apr - Dec 2025", "T2": "Jan - Jun 2026", "T3": "Jul - 13 Nov 2026"}
    rows = ""
    for k, lab in (("BASE", "R52 today"), ("LOCK", "Best 1 lot: step lock"), ("TWO", "Best 2 lots")):
        cells = ""
        for b in ("T1", "T2", "T3"):
            x = [t["net"] for t in tr[k] if t["block"] == b]
            w = 100 * sum(v > 0 for v in x) / max(1, len(x))
            cells += f'<td>{len(x)} tr · <b>{w:.1f}%</b> · <span class="{"pos" if sum(x) > 0 else "neg"}">{"−" if sum(x) < 0 else "+"}₹{abs(sum(x)):,.0f}</span></td>'
        rows += f"<tr><td>{lab}</td>{cells}</tr>"
    return ('<h2>The three test blocks (win rate and net at 2x)</h2><div class="card" style="overflow-x:auto"><table class="mt">'
            '<tr><th>Version</th>' + "".join(f"<th>{names[b]}</th>" for b in ("T1", "T2", "T3")) + "</tr>" + rows + "</table></div>"
            '<p class="sub" style="margin-top:8px">The cards below cover the whole window, including 20 Nov 2024 - Mar 2025 '
            '(before the first test block), when the 1-lot step lock lost about Rs 17k; that is why its whole-window drawdown '
            '(Rs 64k) is larger than in the test blocks (Rs 34k).</p>')


SUB = ("R52 \"Open outside value\" (the 09:20 open against the previous day's value area, on the index; the option is bought), "
       "20 Nov 2024 - 13 Nov 2026, real option prices, Zerodha charges, double slippage. Three versions: <b>R52 today</b> "
       "(the app's exit: -30% stop, L25 lock, 09:25 no-progress exit, 60 minutes); <b>the best 1-lot version</b> (step "
       "lock: at +Rs 1,000 lock +Rs 500, then steps of Rs 500; target Rs 1,500; -30% stop; 30 minutes); and <b>the best "
       "2-lot version</b> (lot 1 sells at +Rs 750; lot 2 trails 10% once up 10%; no stop; 60 minutes; skipped when an "
       "opposite signal is present). From R207: research numbers on the same window the versions were chosen on, not "
       "proven. Built 1 Dec 2026.")
NOTE = ('<p class="note"><b>Read this before trusting it:</b> the 1-lot and 2-lot versions were picked from 2,265 tried on '
        'this same window (no untouched data is left). Before Nov 2024 the "hold longer" idea behind them lost money '
        '(2023, 2024). The 2-lot version breaks even at about 62 - 64% wins and gets worse with a looser trail. The '
        '1-lot step lock is the sturdier one: its neighbouring settings also work. The honest next step is a logged-only '
        'shadow on new days.</p>')

if __name__ == "__main__":
    tr = json.loads(SRC.read_text())
    t = (HERE / "r207html_template.txt").read_text()
    html = (t.replace("__DATA__", json.dumps(daily(tr), separators=(",", ":")))
             .replace("__TITLE__", "R52 Open outside value: today vs the best versions, 20 Nov 2024 to 13 Nov 2026")
             .replace("__SUB__", SUB).replace("__EXTRA__", blocks(tr)))
    html = html.replace('<p class="note">How to read it:', NOTE + '\n<p class="note">How to read it:')
    (HERE / "r207_best.html").write_text(html)
    print("ok", len(html))
