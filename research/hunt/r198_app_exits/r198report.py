"""R198 report: results/r198.json -> results/summary.md (aggregates only).

    python3 research/hunt/r198_app_exits/r198report.py

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r198lib as L  # noqa: E402

EXITS = ("APP", "X1", "X4", "HYB", "X1BE")
EXIT_LABEL = {"APP": "APP (V5 today)", "X1": "X1", "X4": "X4", "HYB": "HYB (app + X1 trail)", "X1BE": "X1 + BE10"}
R72_E = ("R72:APP", "R72:PR19", "R72:PR19FK", "R72:PR19_NP", "R72:PR19FK_NP")
LIQ_E = ("LIQ:APP", "LIQ:EXBN8", "LIQ:UP3", "LIQ:FK")


READING = """## Reading (plain English)

- **What the app would earn with PR 19 + FK entries (its own exits, 1 lot, 2x cost):** R72 PR19FK made Rs 35,713 (164 trades,
  70.7% wins) in 20 Nov 2024 - Dec 2025 and Rs 67,338 (119, 61.3%) in Jan - Oct 2026. Liquidity FK (on PR 19's eight Ex-BN
  books, NIFTY / SENSEX added) made Rs 17,341 (115, 67.8%) and Rs 64,873 (105, 59.1%). In 1 - 13 Nov 2026 R72 PR19FK lost
  Rs 7,439 (5 trades) and Liquidity FK took no trade. The win rate is 59-71%, not 75-78%. The money is far below the app's
  own entries (R72 APP: Rs 1,04,605 and Rs 1,79,014; Liquidity APP: Rs 1,08,225 and Rs 73,222), because the gates cut 83-88%
  of the trades. Per trade the FK entries earn more and draw down far less (max DD Rs 6,744 / Rs 11,200 vs Rs 1,00,582 /
  Rs 42,286 for R72).
- **Is X1 the driver?** Partly (pre-registered reading: mixed). Going from the app (its entries, its exits) to FK entries + X1,
  R72 gains +6.9 win-rate points in P1 (exit +2.8, entries +4.1) and +12.6 in P2 (exit +9.2, entries +3.4). Liquidity gains
  +24.0 in P1 (exit +11.2, entries +12.8) and +30.7 in P2 (exit +17.5, entries +13.2). So about half of the gain comes from
  X1 and half from the gates. X1's high win rate comes from many small trail exits. On the app's own entries it wins more often but does not
  reliably make more money: R72 APP Rs 1,89,170 vs Rs 1,04,605 in P1 but Rs 1,63,195 vs Rs 1,79,014 in P2; Liquidity APP
  Rs 70,038 / Rs 35,687 under X1 vs Rs 1,08,225 / Rs 73,222 under APP.
- **The other way (R196's own ATM entries on the app engine, Part 2):** X1 on this engine reproduces R196's R29 nets (corr
  0.98-0.99, the same win / loss on 99-100% of trades). The app's exits on those same entries keep far less: R72 F1 drops
  from Rs 93,847 / Rs 1,10,757 (X1) to Rs 46,568 / Rs 42,324 (APP); Liquidity FK from Rs 49,382 / Rs 31,621 to Rs 21,729 /
  Rs 9,853. On PR 19's own entries, X1 is clearly better than the app's exits.
- **Shadow pick (pre-registered rule): none.** No exit beats the app's exits in both periods on both the app's entries and
  the FK entries within the drawdown limit. X1 loses to APP on the app's Liquidity entries and on R72 APP in Jan - Oct 2026,
  with a larger drawdown. HYB and X1 + BE10 fail the same way.
- **Not pre-registered as a pick, noted for a new study:** X4 (-40% stop, 30 minutes, no lock) on the app's own entries
  made the most money by far: R72 APP Rs 3,16,743 / Rs 4,37,588 (54-55% wins, max DD about the same as APP's) and
  Liquidity APP Rs 1,74,863 / Rs 1,91,375 (50-52% wins, max DD Rs 29,651 / Rs 29,499 vs APP's Rs 25,771 / Rs 60,281). It
  failed the rule only on the FK entries' drawdown (P1) and Liquidity FK's P2 net. This says the app's tight -15% stop and
  its early locks may cut winners. Both periods were read many times and X4's win rate is near 50%, so it needs its own
  pre-registered test before anything changes.
"""


def rs(x) -> str:
    if x is None:
        return "-"
    x = round(x)
    s = f"{abs(x):,}"
    return ("-" if x < 0 else "") + "Rs " + s


def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def num(x, nd=2) -> str:
    return "-" if x is None else f"{x:.{nd}f}"


def row(s: dict) -> str:
    wm = s.get("worst_month")
    return (f"{s['trades']} | {pct(s['win'])} | {rs(s['net'])} | {rs(s['net_2x'])} | {num(s['pf'])} | {rs(s['max_dd'])} | "
            f"{'-' if not wm else wm[0] + ' ' + rs(wm[1])} | {num(s['day_t'])} / {num(s['day_t_2x'])}")


HEAD = ("| Trades | Win | Net 1x | Net 2x | PF | Max DD | Worst month | day-t 1x / 2x |", "|---|---|---|---|---|---|---|---|")


def matrix(p1: dict, ents, period: str) -> list:
    lines = ["| Entries \\ exits | " + " | ".join(EXIT_LABEL[x] for x in EXITS) + " |",
             "|---|" + "---|" * len(EXITS)]
    for e in ents:
        cells = []
        for x in EXITS:
            s = p1[f"{e}|{x}"][period]
            cells.append(f"{s['trades']} / {pct(s['win'])} / {rs(s['net_2x'])}")
        lines.append(f"| {e} | " + " | ".join(cells) + " |")
    return lines


def detail(p1: dict, ents) -> list:
    out = []
    for e in ents:
        out.append(f"\n**{e}**\n")
        out.append("| Exit | Period " + HEAD[0])
        out.append("|---|---" + HEAD[1])
        for x in EXITS:
            for p in ("P1", "P2", "P3"):
                out.append(f"| {x if p == 'P1' else ''} | {L.LABEL[p]} | " + row(p1[f"{e}|{x}"][p]) + " |")
    return out


def main():
    R = json.loads((HERE / "results" / "r198.json").read_text())
    p1, p2, an, meta = R["part1"], R["part2"], R["analysis"], R["_meta"]
    o = ["# R198: PR 19's entries under the app's exits, and how much of the win rate is X1's", "",
         "Written 29 Nov 2026 for Boss. Research only; nothing in the app changes. Pre-registration: `PREREG.md` (with "
         "Amendment A: PR 19's NIFTY / SENSEX Liquidity books added, before any trade was priced).", "",
         "- **Signal source:** the index (R72: the five indices' 5-minute breadth break; Liquidity: the index's own candles). "
         "Only the option is bought. The straddle and ATM IV used by the gates are option-chain context.",
         "- **Engine (Part 1):** R186's, as R195 ran the app: real option minutes, the app's 1-ITM strike, R17 fills, dated "
         "Zerodha charges, 1 lot, the app's walk (Liquidity one position a book; R72 one a side, 2 fresh fills a side a day). "
         "2x = R186's SLIP2 (twice the bps and the half-spread). Stores start 20 Nov 2024.",
         f"- **Check:** the APP exit on R198's simulator equals R186's own pricing on every candidate: "
         f"R72 {meta['parity_app_vs_r186']['R72']}, Liquidity {meta['parity_app_vs_r186']['LIQ']}.",
         f"- **Gate coverage** (R196's straddle and FK values found at the candidates): {meta['gate_coverage']}. "
         "Unknown fails, as PR 19.",
         "- **Exits:** APP = V5 today (arm's own exits + breakeven at +10% + R72 L500 / Liquidity LBE). X1 = -30% stop, trail "
         "best close - Rs 500 a lot after +Rs 1,000 a lot, 60 min. X4 = -40%, 30 min. HYB = APP with its step lock replaced by "
         "X1's trail. X1 + BE10 = X1 plus the app's breakeven at +10%. Every exit keeps the arm's square-off.",
         "- **Caveat:** PR 19's filters and the FK gates were chosen on Jul 2024 - Oct 2026. Only 1 - 13 Nov 2026 (9 sessions) "
         "is after it. Nothing here passes a gate.", ""]
    o += [READING, "## 1. Entries x exits (Part 1, the app's engine)", "",
          "Each cell: trades / win rate / net at 2x cost, 1 lot.", ""]
    for p in ("P1", "P2", "P3", "all"):
        o += [f"### {L.LABEL[p]}", ""] + matrix(p1, R72_E + LIQ_E, p) + [""]
    o += ["## 2. What the app would earn with PR 19 (+FK) entries under its own exits", ""]
    for e in ("R72:APP", "R72:PR19", "R72:PR19FK", "LIQ:APP", "LIQ:EXBN8", "LIQ:UP3", "LIQ:FK"):
        o += [f"**{e} under APP**", "", "| Period " + HEAD[0], "|---" + HEAD[1]]
        for p in ("P1", "P2", "P3", "all"):
            o.append(f"| {L.LABEL[p]} | " + row(p1[f"{e}|APP"][p]) + " |")
        o.append("")
    o += ["## 3. Is X1 the driver of the high win rate?", "",
          "Two-factor split (Shapley) from the app's entries + APP exits to the FK entries + X1 (R72: APP -> PR19FK; "
          "Liquidity: APP -> FK). Win rate in points, net in rupees (1x).", "",
          "| Arm, period | Win: total | from the exit | from the entries | Net: total | from the exit | from the entries |",
          "|---|---|---|---|---|---|---|"]
    for k, w in an["win_split"].items():
        n = an["net_split"][k]
        arm, p = k.split("|")
        o.append(f"| {arm}, {L.LABEL[p]} | {100 * w['total']:+.1f} | {100 * w['exit']:+.1f} | {100 * w['entry']:+.1f} | "
                 f"{rs(n['total'])} | {rs(n['exit'])} | {rs(n['entry'])} |")
    o += ["", f"Pre-registered reading (P1 and P2, both arms): **{an['driver']}**.", ""]
    sh = an["shadow"]
    o += ["## 4. Which exit to put in shadow", "",
          f"Pre-registered rule: beat APP's 2x net in P1 and P2 on the app's entries and on the FK entries, with max drawdown "
          f"at most 1.25 x APP's. Eligible: {sh['eligible'] or 'none'}. Pick: **{sh['pick'] or 'none (keep APP)'}**.", ""]
    for x, f in sh["why"].items():
        o.append(f"- {x}: " + ("passes" if not f else "; ".join(f[:6]) + (" ..." if len(f) > 6 else "")))
    o += ["", "## 5. The other way: R196's own entries priced on the app's engine (Part 2)", "",
          "R196's trade lists from 20 Nov 2024 as fixed entries (R196's ATM strike, no re-walk: under another exit the "
          "one-position / multi-slot walk would take other trades). R29 X1 = R196's own nets on the same trades.", ""]
    for name, v in p2.items():
        par = v["engine_parity_X1"]
        o += [f"**{name}** ({v['rows_from_20nov2024']} trades from 20 Nov 2024, {v['priced_all_exits']} priced under every "
              f"exit" + (f", {v.get('matched_app_candidate')} matched an app candidate for the index exits" if 'matched_app_candidate' in v else "")
              + f"; X1 on R186 vs R29: corr {par['corr']}, same win / loss {pct(par['win_agree'])}, median gap "
              f"{rs(par['median_abs_diff'])})", "", "| Exit | Period " + HEAD[0], "|---|---" + HEAD[1]]
        for x in ("R29_X1_same_trades",) + EXITS:
            lab = "R29 X1 (R196)" if x.startswith("R29") else x
            for p in ("P1", "P2", "P3"):
                o.append(f"| {lab if p == 'P1' else ''} | {L.LABEL[p]} | " + row(v[x][p]) + " |")
        o.append("")
    o += ["## 6. Detail per entry set (Part 1)", ""] + detail(p1, R72_E + LIQ_E)
    o += ["", "## 7. Exit reasons (Part 1, whole window)", "", "| Cell | Reasons |", "|---|---|"]
    for k, v in p1.items():
        o.append(f"| {k} | " + ", ".join(f"{a} {b}" for a, b in v["all"]["exit_reasons"].items()) + " |")
    qs = [(k, v["q"]) for k, v in R["bh"].items() if v["q"] is not None]
    best = sorted(qs, key=lambda z: z[1])[:8]
    o += ["", f"## 8. Multiple testing", "", f"{meta['cells']} cells; one-sided p of the whole-window day-t (1x); "
          "Benjamini-Hochberg q, descriptive only (in sample). Lowest q: " + ", ".join(f"{k} {q}" for k, q in best) + "."]
    (HERE / "results" / "summary.md").write_text("\n".join(o) + "\n")


if __name__ == "__main__":
    main()
