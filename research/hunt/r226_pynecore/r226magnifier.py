"""R226 bar-magnifier check (Amendment E, 7 Dec 2026): the two strategies that passed take most exits from an ATR trailing
stop filled INSIDE a 15-minute bar. Without lower-timeframe data PyneCore (like TradingView) must assume the order of the
bar's high and low, and a trail measured from the bar's high can book a profit lock that the real minutes never allowed.
This re-runs each passing variant's strategy with use_bar_magnifier=True on the 1-minute index file (chart -tf 15), so every
intrabar stop, trail and limit is filled minute by minute, then prices it exactly as the study did.

    python3 -I research/hunt/r226_pynecore/r226magnifier.py <variant id> [<variant id> ...]
    # -> results/magnifier.json
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226data as DA  # noqa: E402
import r226run as RN  # noqa: E402
import r226study as S  # noqa: E402

OUT = HERE / "results" / "magnifier.json"
DECOR = re.compile(r"@script\.strategy\(")


def magnifier_source(src: str) -> str:
    """The script with use_bar_magnifier=True added to its strategy() declaration (nothing else changes)."""
    m = DECOR.search(src)
    if not m:
        raise ValueError("no @script.strategy( declaration")
    if re.search(r"use_bar_magnifier\s*=", src[m.end():m.end() + 4000]):
        return re.sub(r"use_bar_magnifier\s*=\s*\w+", "use_bar_magnifier=True", src, count=1)
    depth, i, q = 1, m.end(), None
    while depth:                                          # the declaration's closing bracket (strings skipped)
        ch = src[i]
        if q:
            if ch == "\\":
                i += 1
            elif ch == q:
                q = None
        elif ch in "'\"":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        i += 1
    return src[:i - 1].rstrip().rstrip(",") + ", use_bar_magnifier=True)" + src[i:]


def mag_script(stem: str, sk: str) -> str:
    base = RN.setting_script(stem, sk, S.plan()[stem]["settings"].get(sk, {}))
    name = f"{stem}__mag{sk}"
    (RN.SCR / f"{name}.py").write_text(magnifier_source((RN.SCR / f"{base}.py").read_text()))
    shutil.copyfile(RN.SCR / f"{base}.toml", RN.SCR / f"{name}.toml")
    return name


def entries(tr: dict) -> set:
    if not tr or not tr.get("n"):
        return set()
    return {(str(t), int(s)) for t, s in zip(tr["et"], tr["side"])}


def check(vid: str) -> dict:
    v = next(x for x in S.variants() if x["id"] == vid)
    stem, sk, tf = v["stem"], v["sk"], v["tf"]
    name = mag_script(stem, sk)
    out = dict(id=vid, script=name, runs={})
    for und in DA.UNDS:
        r = RN.pyne_run(name, und, tf, f"mag_{stem}_{und}", data=DA.data_name(und, 1), extra=["-tf", str(tf)])
        f = RN.RUNS / name / f"{und}_{tf}_{sk}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(r))
        orig = S.load_run(stem, und, tf, sk) or {}
        a, b = entries(orig.get("trades")), entries(r.get("trades"))
        out["runs"][und] = dict(status=r["status"], err=r.get("err", "")[-300:], trades=(r.get("trades") or {}).get("n"),
                                orig_trades=(orig.get("trades") or {}).get("n"), same_entries=len(a & b),
                                only_orig=len(a - b), only_mag=len(b - a))
    cal = S.calendar()
    S.poc_stems.cache_clear()
    poc = stem in S.poc_stems()
    if poc:
        base = S.poc_stems()
        S.poc_stems = lambda: base | {name}           # same order flag as the original script
    c, cnt = S.pack(name, sk, tf, v["kind"])
    tr = S.R220.run_variant(c, v["stop"], v["tgt"]) if len(c["e"]) else None
    out["counts"] = cnt
    if tr is not None:
        row = S.summarise(v, tr, cal)
        mc = S.RB.mc_days(S.R220.day_series(tr, cal), start_capital=S.R220.CAP0, floor=S.R220.FLOOR)
        out["magnified"] = {k: row[k] for k in ("trades", "win", "net2", "net1", "years_profit", "worst_month", "max_dd",
                                                 "p") + tuple(f"y_{y}" for y in S.YEARS)}
        out["magnified"]["ruin"] = mc["p_hit_floor"]
        out["magnified"]["exits"] = {str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))}
    return out


if __name__ == "__main__":
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    for vid in sys.argv[1:]:
        res[vid] = check(vid)
        print(json.dumps(res[vid], default=str)[:1500], flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=str))
