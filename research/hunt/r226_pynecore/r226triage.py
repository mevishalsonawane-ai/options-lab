"""R226 triage (7 Dec): reads every PyneCore run and scramble result and writes results/slices/slice_all.json with the
strategies that could not be tested (and why, from PyneCore's own error text), the ones that never traded, and the scramble
summary. No option price is read here.

    python3 -I research/hunt/r226_pynecore/r226triage.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226run as RN  # noqa: E402

OUT = HERE / "results" / "slices" / "slice_all.json"

RULES = (
    (re.compile(r"No OHLCV data found for security context \(symbol='([^']*)', timeframe='([^']*)'"),
     lambda m: f"asks for data we do not have: {m.group(1)} at timeframe {m.group(2) or 'chart'}"),
    (re.compile(r"NotImplementedError: (.*?) is not yet implemented"), lambda m: f"PyneCore cannot run {m.group(1)}"),
    (re.compile(r"over (\d+) s"), lambda m: f"PyneCore run took over {m.group(1)} s (timed out)"),
)


def reason(err: str) -> str:
    err = err or ""
    for rx, f in RULES:
        m = rx.search(err)
        if m:
            return f(m)
    lines = err.splitlines()
    exc = [i for i, x in enumerate(lines) if re.match(r"\w+(Error|Exception): ", x)]
    if exc:                                               # the exception line (+ its wrapped tail), not trailing warnings
        i = exc[-1]
        msg = lines[i].rstrip() + (" " + lines[i + 1].strip() if i + 1 < len(lines) and lines[i + 1].strip()
                          and not lines[i + 1].startswith(("/", " ")) else "")
        return "PyneCore error: " + msg.strip()[:200]
    last = [x for x in lines if x.strip()]
    return ("PyneCore error: " + last[-1].strip()[:160]) if last else "PyneCore error with no message"


def triage() -> dict:
    nt, zero, partly, counts = [], [], [], Counter()
    for stem in RN.stems():
        runs = [json.loads(f.read_text()) for f in sorted((RN.RUNS / stem).glob("*.json"))]
        ok = [r for r in runs if r.get("status") == "ok"]
        bad = [r for r in runs if r.get("status") != "ok"]
        counts["runs"] += len(runs)
        counts["ok"] += len(ok)
        counts["error"] += len(bad)
        if runs and not ok:
            why = Counter(reason(r.get("err", "")) for r in bad).most_common(1)[0][0]
            nt.append(dict(stem=stem, reason=why, runs=len(runs)))
        elif bad:
            partly.append(dict(stem=stem, failed=len(bad), of=len(runs), reason=reason(bad[0].get("err", ""))))
        if ok and all(not (r.get("trades") or {}).get("n") for r in ok):
            zero.append(stem)
    scr = []
    for stem in RN.stems():
        f = RN.CACHE / "scramble" / f"{stem}.json"
        if f.exists():
            scr.append(json.loads(f.read_text()))
    tested = [s for s in scr if s.get("entries_checked", 0) > 0]
    return dict(slice="all", strategies=len(RN.stems()), runs=dict(counts), not_testable=nt, partly_failed=partly,
                zero_trades=zero,
                scramble=dict(files=len(scr), with_entries=len(tested), clean=sum(bool(s.get("clean")) for s in tested),
                              not_clean=[s["stem"] for s in tested if not s.get("clean")],
                              no_entries_to_check=sum(1 for s in scr if s.get("entries_checked", 0) == 0)))


if __name__ == "__main__":
    t = triage()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(t, indent=1))
    print(json.dumps({k: (v if not isinstance(v, list) else len(v)) for k, v in t.items()}, indent=1))
