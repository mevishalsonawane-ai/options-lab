"""R229 catalogue (PREREG.md): merges the 8 slices' rows (parts/catalog_<x>.json) into catalog.json and CATALOG.md, and
checks them: every LuxAlgo Library page (857 indicators + 801 concepts, fetched 14 Dec 2026 from the library's own
markdown index, https://www.luxalgo.com/library.md, and its sitemaps) appears exactly once, merges point at real rows, the
priced items are registered in r229sig, and the variant count stays under 3,000.

    python3 research/hunt/r229_luxalgo/r229catalog.py      # -> catalog.json, CATALOG.md

No page text is stored: rules are short paraphrases with the page's URL (the library's licence: free with attribution,
https://www.luxalgo.com/library/license/). Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "r220_online_backtest"), str(HERE.parent / "r218_small_account")):
    if p not in sys.path:
        sys.path.insert(0, p)

CLASSES = ("rule", "no_rule", "needs_external", "option_selling", "long_term", "duplicate")
N_IND, N_CON = 857, 801
SOURCE = dict(
    request="LuxAlgo Library: The Trading & Technical Analysis Encyclopedia https://share.google/ILl2aizgB06fKyygO",
    resolved="https://share.google/ILl2aizgB06fKyygO -> 302 https://www.google.com/share.google?q=ILl2aizgB06fKyygO -> "
             "https://www.luxalgo.com/library/",
    index="https://www.luxalgo.com/library.md (857 indicators in 16 families) + sitemaps https://www.luxalgo.com/sitemap-0.xml, "
          "https://www.luxalgo.com/server-sitemap.xml (857 indicator + 801 concept pages)",
    pages="each page read as its markdown copy (<page>.md, served by the site for machine readers); fetched 14 Dec 2026, "
          "3 at a time; none refused",
    licence="https://www.luxalgo.com/library/license/ (v1.0, free with attribution)",
)


def load_parts() -> list:
    rows = []
    for f in sorted((HERE / "parts").glob("catalog_*.json")):
        part = json.loads(f.read_text())
        for r in part:
            r["slice"] = f.stem.split("_")[1]
        rows += part
    return rows


def check(rows: list) -> dict:
    ids = collections.Counter(r["id"] for r in rows)
    dup = [k for k, v in ids.items() if v > 1]
    assert not dup, f"ids twice: {dup[:10]}"
    ind = [r for r in rows if r["kind"] == "indicator"]
    con = [r for r in rows if r["kind"] == "concept"]
    by = {r["id"]: r for r in rows}
    bad_merge = [r["id"] for r in rows if r.get("merged_into") and r["merged_into"] not in by]
    bad_cls = [r["id"] for r in rows if r.get("class") not in CLASSES]
    priced = [r for r in rows if r.get("priced")]
    for r in priced:
        assert r.get("testable") in ("yes", "proxy") and not r.get("merged_into"), r["id"]
        assert r.get("params") and "tf" in r["params"], r["id"]
    import r229sig as SG
    SG.load_all()
    reg = set(SG.STRATS)
    out = dict(indicators=len(ind), concepts=len(con), expected=(N_IND, N_CON), bad_merge=bad_merge, bad_class=bad_cls,
               priced=len(priced), variants=9 * len(priced), registered=len(reg),
               priced_not_registered=sorted({r["id"] for r in priced} - reg),
               registered_not_priced=sorted(reg - {r["id"] for r in priced}),
               per_slice=dict(collections.Counter(r["slice"] for r in priced)))
    return out


def counts(rows: list) -> dict:
    c = collections.Counter
    units = [r for r in rows if not r.get("merged_into")]
    return dict(
        pages=len(rows), indicators=sum(r["kind"] == "indicator" for r in rows), concepts=sum(r["kind"] == "concept" for r in rows),
        merged=sum(bool(r.get("merged_into")) for r in rows), units=len(units),
        by_class=dict(c(r["class"] for r in units)),
        by_class_kind={k: dict(c(r["class"] for r in units if r["kind"] == k)) for k in ("indicator", "concept")},
        with_rule=sum(r["class"] in ("rule", "needs_external", "option_selling", "long_term") for r in units),
        testable=dict(c(r.get("testable", "no") for r in units)),
        testable_yes_proxy=sum(r.get("testable") in ("yes", "proxy") for r in units),
        priced=sum(bool(r.get("priced")) for r in units),
        not_priced_cap=sorted(r["id"] for r in units if r.get("testable") in ("yes", "proxy") and not r.get("priced")),
        already_tested_r220=sorted(r["id"] for r in units if r.get("status") == "already_tested_r220"),
        r219_near=sorted(r["id"] for r in units if (r.get("r219") or {}).get("match") == "near"),
    )


def md(rows: list, cnt: dict) -> str:
    L = ["# R229 catalogue: the LuxAlgo Library (every page)", "",
         "Boss asked (14 Dec 2026): \"LuxAlgo Library: The Trading & Technical Analysis Encyclopedia "
         "https://share.google/ILl2aizgB06fKyygO - Go through each and every strategies indicator present the above url, "
         "and find the results from the back test\".", "",
         f"- The link: {SOURCE['resolved']}.",
         f"- The list: {SOURCE['index']}.", f"- Reading: {SOURCE['pages']}.", f"- Licence: {SOURCE['licence']}.",
         "- Rules below are short paraphrases; every row links its page. Built by the 8 slice agents, checked and merged "
         "by `r229catalog.py`. Machine-readable: `catalog.json`.", "",
         "## Counts", "",
         f"- Pages: {cnt['pages']} ({cnt['indicators']} indicators, {cnt['concepts']} concepts); {cnt['merged']} merged into "
         f"another row (a concept page into its indicator, or a true duplicate), leaving {cnt['units']} distinct items.",
         f"- By class (distinct items): " + ", ".join(f"{k} {v}" for k, v in sorted(cnt['by_class'].items())) + ".",
         f"- Testable: yes / proxy {cnt['testable_yes_proxy']}; priced in R229 {cnt['priced']} "
         f"(x 9 exits = {9 * cnt['priced']} variants); testable but not priced (the 3,000-variant cap) "
         f"{len(cnt['not_priced_cap'])}.",
         f"- Already tested in R219 / R220 (same rule): {len(cnt['already_tested_r220'])}; near an R219 rule: "
         f"{len(cnt['r219_near'])}; the rest are new.", "",
         "Classes: rule = a tradable entry with a direction on price; no_rule = definition, education or display only; "
         "needs_external = a rule needing data we lack (index volume, order flow, other symbols, news...); option_selling / "
         "long_term = listed, not tested (Boss buys options intraday); duplicate = merged.", ""]
    fams = collections.defaultdict(list)
    for r in rows:
        fams[(r["kind"], r.get("family") or "")].append(r)
    for (kind, fam), rs in sorted(fams.items()):
        L += [f"## {kind.title()}s: {fam or 'unlabelled'} ({len(rs)})", "",
              "| id | item | class | testable | priced | R219 / R220 | rule (as written, short) |", "|---|---|---|---|---|---|---|"]
        for r in sorted(rs, key=lambda r: r["id"]):
            ru = r.get("rules") or {}
            txt = "; ".join(x for x in (ru.get("entry_long"), ru.get("entry_short"), ru.get("exits") and f"exit: {ru['exits']}")
                            if x) if r["class"] != "no_rule" else ""
            if r.get("merged_into"):
                txt = f"merged into {r['merged_into']}"
            r2 = r.get("r219") or {}
            rr = f"{r2.get('id')} ({r2.get('match')})" if r2 else ""
            pr = "yes" if r.get("priced") else ("cap" if r.get("testable") in ("yes", "proxy") and not r.get("merged_into") else "")
            t = r.get("testable", "no")
            why = r.get("testable_why", "")
            L.append(f"| {r['id']} | [{r['title']}]({r['url']}) | {r['class']} | {t}{': ' + why if t != 'yes' and why else ''} "
                     f"| {pr} | {rr} | {txt.replace('|', '/')[:300]} |")
        L.append("")
    return "\n".join(L)


MARK = "The table is generated from `catalog.json` (each function's docstring, `rule_as_coded`), below."


def prereg_table(rows: list):
    """Append (or refresh) the priced items' rules as coded in PREREG.md, after its marker line."""
    import r229sig as SG
    SG.load_all()
    p = HERE / "PREREG.md"
    head = p.read_text().split(MARK)[0] + MARK + "\n\n"
    L = ["| id | item | data | settings (defaults) | grid (neighbours) | rule as coded |", "|---|---|---|---|---|---|"]
    for r in sorted((r for r in rows if r.get("priced")), key=lambda r: r["id"]):
        doc = " ".join((SG.STRATS[r["id"]].__doc__ or "").split())
        L.append(f"| {r['id']} | [{r['title']}]({r['url']}) | {r['testable']} | "
                 f"{json.dumps(r['params'], separators=(',', ':'))} | {json.dumps(r.get('grid') or {}, separators=(',', ':'))} | "
                 f"{doc.replace('|', '/')} |")
    p.write_text(head + "\n".join(L) + "\n")


def main():
    rows = load_parts()
    chk = check(rows)
    print(json.dumps(chk, indent=1))
    cnt = counts(rows)
    print(json.dumps({k: v for k, v in cnt.items() if not isinstance(v, list)}, indent=1))
    out = dict(meta=dict(source=SOURCE, counts=cnt, check=chk, schema=dict(
        classes=CLASSES, testable=("yes", "proxy", "no"),
        note="params = the page's defaults + tf (bar minutes); grid = tf [3, 5, 15] + at most one main parameter; only "
             "the defaults are priced first, grid neighbours only for the top 10")),
        items=sorted(rows, key=lambda r: (r["kind"] != "indicator", r["id"])))
    (HERE / "catalog.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    (HERE / "CATALOG.md").write_text(md(rows, cnt))
    prereg_table(rows)
    return chk


if __name__ == "__main__":
    main()
