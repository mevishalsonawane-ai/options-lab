"""R226 inventory (PREREG.md): every strategy in the cloned theonetrade/pynecore-strategies, read as TEXT only (never
imported or run): its title, TradingView id, category (bit-exact / verified), Pine version, licence line, inputs and what it
needs (volume, other timeframes, libraries, time of day, shorts), joined with the settings plan (r226run.py plan).

    python3 -I research/hunt/r226_pynecore/r226inventory.py <clone> research/hunt/r226_pynecore/results/strategies.csv
"""
import csv, json, re, sys
from pathlib import Path
R = Path(sys.argv[1]); out = Path(sys.argv[2])
PLAN = json.loads((Path("~/.cache/iraalgo/r226/plan.json").expanduser()).read_text())
cat = {}
for c in ("bit-exact", "verified"):
    for p in (R / "assets/strategy" / c).glob("*.pine"):
        cat[p.stem] = (c, p)
rows = []
for f in sorted((R / "scripts").glob("strategy_*.py")):
    stem = f.stem[len("strategy_"):]
    t = f.read_text(errors="replace")
    m = re.search(r"@script\.strategy\((['\"])(.*?)\1(.*?)\)\n", t, re.S)
    title = m.group(2) if m else ""
    deco = m.group(3) if m else ""
    sid = stem.rsplit("_", 1)[-1]
    c, pine = cat.get(stem, ("?", None))
    ps = pine.read_text(errors="replace") if pine else ""
    ver = (re.search(r"//@version=(\d)", ps) or [None, "?"])[1]
    lic = ""
    for line in ps.splitlines()[:15]:
        if re.search(r"licen|Mozilla|creativecommons|CC BY|copyright|©", line, re.I):
            lic = line.strip()[:120]; break
    inputs = re.findall(r"^\s{4}(\w+)(?::[^=]+)?=\s*input(?:\.(\w+))?\((.*)\),?$", t, re.M)
    num = []
    for name, kind, args in inputs:
        dv = re.search(r"defval=([-\d.]+)", args) or re.match(r"\s*([-\d.]+)\s*[,)]?", args)
        if kind in ("int", "float", "") and dv and re.fullmatch(r"-?\d+(\.\d+)?", dv.group(1)):
            num.append(f"{name}={dv.group(1)}")
    secs = sorted(set(re.findall(r"request\.security\([^,]*,\s*['\"]?([\w]+)['\"]?", t)))
    feats = dict(
        uses_volume=bool(re.search(r"\bvolume\b|ta\.vwap|\bvwap\b|ta\.obv|ta\.mfi|ta\.pvt|ta\.accdist", t)),
        security=";".join(secs), security_calls=t.count("request.security"),
        lower_tf=bool(re.search(r"request\.security_lower_tf", t)),
        uses_time=bool(re.search(r"\b(hour|minute|dayofweek|time_close|session\.|input\.session|time\()", t)),
        shorts=bool(re.search(r"strategy\.short", t)),
        longs=bool(re.search(r"strategy\.long", t)),
        exits=bool(re.search(r"strategy\.exit\(", t)),
        libs=";".join(sorted(set(re.findall(r"import lib\.([\w.]+)", t)))),
        pyramiding=(re.search(r"pyramiding=(\d+)", deco) or [None, "0"])[1],
        process_on_close="process_orders_on_close=True" in deco,
        calc_every_tick="calc_on_every_tick=True" in deco,
        lookahead_on=bool(re.search(r"lookahead\s*=\s*barmerge\.lookahead_on", t)),
        bar_magnifier="use_bar_magnifier=True" in deco,
    )
    pl = PLAN.get(f.stem, {})
    mi = pl.get("main") or {}
    rows.append(dict(tv_id=sid, file=f.name, title=title, category=c, pine_version=ver, license=lic,
                     n_inputs=len(inputs), numeric_inputs=" ".join(num[:12]), **feats,
                     main_input=mi.get("name", ""), main_title=mi.get("title", ""), main_default=mi.get("defval", ""),
                     s1=mi.get("lo", ""), s2=mi.get("hi", ""), settings=len(pl.get("settings", {})),
                     url=f"https://www.tradingview.com/script/{sid}/"))
with out.open("w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
import collections
print(len(rows), collections.Counter(r["category"] for r in rows))
for k in ("uses_volume", "lower_tf", "uses_time", "shorts", "lookahead_on", "process_on_close", "calc_every_tick", "bar_magnifier"):
    print(k, sum(bool(r[k]) for r in rows))
print("security", sum(r["security_calls"] > 0 for r in rows), "libs", sum(bool(r["libs"]) for r in rows))
print(collections.Counter(r["license"].split(" ")[0] if r["license"] else "none" for r in rows).most_common(6))
