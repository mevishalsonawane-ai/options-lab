"""R196 (Liquidity) report: results/r196_liq.json -> results/summary.md (aggregates only). The verdict and the 70-75%
pick follow PREREG.md's fixed rules (`verdict`, `pick`). Plain-English notes, 29 Nov 2026.

    python3 -I research/hunt/r196_pr19_reproduce/liq/liq196report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import liq196cfg as K

CLAIM = dict(trades=292, win=0.688, net=120233)
WR = [f"WR{i}" for i in range(1, 9)]
NAMES = {"A": "UP-3 as read (PR 19)", "B": "HTF-only fallback, wick on", "B0": "HTF-only, no wick",
         "C": "UP-3 without straddle gate", "D": "UP-3, app's exits (ATM)", "D2": "UP-3, app's exits, 1-ITM",
         "E": "UP-3, expiry days traded", "F": "UP-3, 1-ITM", "G": "UP-3 without wick", "H": "UP-3 + BANKNIFTY books",
         "I": "UP-3, lower timeframe first", "J": "UP-3, no Rs 56k check", "WR1": "lock at +500, gap 250",
         "WR2": "time stop 30 min", "WR3": "straddle > +5%", "WR4": "wick < 0.20", "WR5": "HTF books, both gates",
         "WR6": "+ breakeven at close +10%", "WR7": "+ target nets +Rs 1,000", "WR8": "stop -20%", "FK": "UP-3 + FK Parkinson >= 0.60 (post-hoc)"}


def verdict(a: dict) -> tuple[bool, str]:
    """PREREG: N within +-15% of 292, win within +-4 points of 68.8%, net within +-25% of Rs 1,20,233. Pure."""
    ok_n = abs(a["trades"] - CLAIM["trades"]) <= 0.15 * CLAIM["trades"]
    ok_w = a["win"] is not None and abs(a["win"] - CLAIM["win"]) <= 0.04 + 1e-9
    ok_r = abs(a["net"] - CLAIM["net"]) <= 0.25 * CLAIM["net"]
    return ok_n and ok_w and ok_r, f"N {'ok' if ok_n else 'off'}, win {'ok' if ok_w else 'off'}, net {'ok' if ok_r else 'off'}"


def pick(res: dict) -> str | None:
    """PREREG: among WR1-WR8, design win >= 70% and design net >= 75% of A's design net; the highest design net. Pure."""
    bar = 0.75 * res["A"]["design"]["net"]
    ok = [n for n in WR if n in res and (res[n]["design"]["win"] or 0) >= 0.70 and res[n]["design"]["net"] >= bar]
    return max(ok, key=lambda n: res[n]["design"]["net"]) if ok else None


def _rs(x):
    return "-" if x is None else f"{x:,.0f}"


def _row(n, p, s):
    w = "-" if s["win"] is None else f"{100 * s['win']:.1f}%"
    wm = "-" if not s["worst_month"] else f"{s['worst_month'][0]} {_rs(s['worst_month'][1])}"
    wd = "-" if not s["worst_day"] else f"{s['worst_day'][0]} {_rs(s['worst_day'][1])}"
    return (f"| {n} | {p} | {s['trades']} | {w} | {_rs(s['net'])} | {_rs(s['net_2x'])} | {s['pf'] or '-'} | "
            f"{_rs(s['max_dd'])} | {wm} | {wd} | {s['day_t'] if s['day_t'] is not None else '-'} |")


def main():
    res = json.loads((K.RESULTS / "r196_liq.json").read_text())
    ok, why = verdict(res["A"]["claim"])
    pk = pick(res)
    L = ["# R196 (Liquidity): PR 19's UP-3 rebuilt on real 1-minute option prices", "",
         "Pre-registration: `PREREG.md` (written before any number). Signal source: the index candles; only options are "
         "bought. 1 lot, R29's fills and charges (Costs('app')), one account, one position. Rupees net after charges. "
         "Jul 2024 - Oct 2026 is PR 19's own window (it chose UP-3 there: in sample); only 1 - 13 Nov 2026 (9 sessions) "
         "is after it. 21 variants tried (20 pre-registered + FK, post-hoc), all shown.", "",
         f"**Reproduction (PREREG rule): {'reproduces' if ok else 'does not reproduce'}** ({why}) on Jul 2024 - Oct 2026.",
         f"**70-75% pick (PREREG rule, design only):** {pk or 'none'}.", "",
         "| variant | period | trades | win | net Rs | net 2x | PF | max DD | worst month | worst day | day-t |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for n in res:
        for p in ("claim", "design", "holdout", "post"):
            L.append(_row(f"{n} {NAMES[n]}" if p == "claim" else "", {"claim": "Jul 24-Oct 26", "design": "Jul 24-Dec 25",
                                                                     "holdout": "Jan-Oct 26", "post": "1-13 Nov 26"}[p],
                          res[n][p]))
    L += ["", "Per index, Jul 2024 - Oct 2026 (trades / win / net Rs):", "",
          "| variant | NIFTY | FINNIFTY | MIDCPNIFTY | SENSEX | BANKNIFTY |", "|---|---|---|---|---|---|"]
    for n in res:
        pi = res[n]["claim"]["per_index"]
        cell = lambda u: (f"{pi[u]['trades']} / {100 * pi[u]['win']:.0f}% / {_rs(pi[u]['net'])}" if u in pi else "-")
        L.append(f"| {n} | " + " | ".join(cell(u) for u in ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX", "BANKNIFTY")) + " |")
    a = res["A"]
    L += ["", f"A's funnel (all days): {a['info']['signals']} raw book signals; dropped: {a['info']['drops']}; "
              f"walk: {a['info']['walk']}. A's exits (Jul 2024 - Oct 2026): {a['claim']['exit_reasons']}.",
          f"A per book (Jul 2024 - Oct 2026): {a['claim']['per_book']}."]
    (K.RESULTS / "summary.md").write_text("\n".join(L) + "\n")
    print(ok, why, pk)


if __name__ == "__main__":
    main()
