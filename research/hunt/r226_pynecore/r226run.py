"""R226 runner (PREREG.md): runs every cloned PyneCore strategy, unmodified, through PyneCore on the NIFTY and SENSEX index
bars (5 and 15 minutes; every other timeframe a script requests is supplied from the same 1-minute index) at its published
defaults and at two neighbours of its main length input, and keeps only its entries and exits (time, side, price).
No option price is read here.

    python3 -I research/hunt/r226_pynecore/r226run.py plan                 # -> cache/r226/plan.json (settings per strategy)
    python3 -I research/hunt/r226_pynecore/r226run.py run [k/n] [workers]  # slice k of n of the strategy list
    python3 -I research/hunt/r226_pynecore/r226run.py scramble [k/n]       # look-ahead scramble runs (PREREG)
    python3 -I research/hunt/r226_pynecore/r226run.py status

Every run writes cache/r226/runs/<stem>/<und>_<tf>_s<k>.json: status, PyneCore's own statistics on the index (as published:
the script's own sizing and costs, context only) and the trades as lists. Resumable: a run whose file exists is skipped.
The scripts are third-party (theonetrade/pynecore-strategies, MIT; each Pine source keeps its own TradingView licence): they
are copied outside git, run only by PyneCore, never edited, and none of their code is committed. Plain-English notes, 7 Dec
2026.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226data as DA  # noqa: E402

CACHE = DA.C / "r226"
RUNS = CACHE / "runs"
PLAN = CACHE / "plan.json"
SCR = DA.WORK / "scripts"
SEC_TFS = tuple(DA.tf_name(t) for t in DA.INTRADAY + DA.HIGHER)
SEC_ALIAS = {"1D": "D", "1W": "W", "1M": "M"}
TIMEOUT = 900                     # seconds per run; longer is recorded as a timeout (never retried silently)
SETTINGS = ("s0", "s1", "s2")     # s0 = published defaults; s1 / s2 = the main length input x0.5 / x2

# ------------------------------------------------------------------------------------------------ the main input
LENGTH_RX = re.compile(r"len|length|period|lookback|look_back|atr|rsi|ema|sma|wma|hma|\bma\b|fast|slow|window|bars|pivot|"
                       r"channel|smooth|signal|donchian|band|kc|bb|n_?bars|range|swing|depth|cycle", re.I)
EXCLUDE_RX = re.compile(r"year|month|day|hour|minute|session|time|width|line|label|size|transp|offset|font|color|"
                        r"table|max_?bars|show|display|plot|alert|qty|capital|percent|pct|risk|commission|leverage|"
                        r"pyramid|decimal|tick|start|end|from|to_|history|count_?back|text", re.I)


def toml_inputs(text: str) -> list[dict]:
    """The [inputs.X] blocks of a PyneCore-generated settings file: name, type, default, title, min / max."""
    out = []
    for m in re.finditer(r"^\[inputs\.([^\]]+)\]\n(.*?)(?=^\[|\Z)", text, re.S | re.M):
        name, body = m.group(1), m.group(2)

        def meta(k):
            mm = re.search(rf"^#\s*{k}:\s*(.*)$", body, re.M)
            return mm.group(1).strip() if mm else None
        out.append(dict(name=name, type=(meta("input_type") or "").strip('"'), defval=meta("defval"),
                        title=(meta("title") or "").strip('"'), minval=meta("minval"), maxval=meta("maxval")))
    return out


def main_input(inputs: list[dict]) -> dict | None:
    """The one input whose x0.5 / x2 neighbours are tested (PREREG): the first int or float input whose name or title
    reads as a length / period, not a date, display or sizing field, with a default of at least 2; failing that, the
    first such int input of any name. None: defaults only."""
    def num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None

    cands = []
    for i in inputs:
        if i["type"] not in ("int", "float"):
            continue
        v = num(i["defval"])
        if v is None or v < 2:
            continue
        label = f"{i['name']} {i['title']}"
        if EXCLUDE_RX.search(label):
            continue
        cands.append((0 if LENGTH_RX.search(label) else 1, inputs.index(i), i))
    if not cands:
        return None
    cands.sort(key=lambda c: (c[0], c[1]))
    if cands[0][0] == 1 and cands[0][2]["type"] != "int":
        return None
    return cands[0][2]


def neighbours(i: dict) -> tuple:
    v = float(i["defval"])
    lo, hi = v * 0.5, v * 2.0
    if i["type"] == "int":
        lo, hi = max(1, int(round(lo))), int(round(hi))
    mn, mx = (float(i["minval"]) if i["minval"] not in (None, "na") else None,
              float(i["maxval"]) if i["maxval"] not in (None, "na") else None)
    if mn is not None:
        lo, hi = max(lo, mn), max(hi, mn)
    if mx is not None:
        lo, hi = min(lo, mx), min(hi, mx)
    if i["type"] == "int":
        lo, hi = int(lo), int(hi)
    return lo, hi


# ------------------------------------------------------------------------------------------------ running PyneCore
def stems() -> list[str]:
    return sorted(p.stem for p in SCR.glob("strategy_*.py") if "__" not in p.stem)   # copies: __s1 / __s2 settings, __mag magnifier


def _sec_args(und: str) -> list[str]:
    out = []
    for t in SEC_TFS:
        if (DA.WORK / "data" / f"{DA.data_name(und, t)}.ohlcv").exists():    # a short synthetic set lacks 3M / 12M
            out += ["--security", f"{t}=" + DA.data_name(und, t)]
            # 7 Dec: PyneCore matches the timeframe text literally, and Pine asks for "D" / "W" / "M" (the same
            # charts as "1D" / "1W" / "1M"), so those requests found no data (19 strategies errored). Map both.
            if t in SEC_ALIAS:
                out += ["--security", f"{SEC_ALIAS[t]}=" + DA.data_name(und, t)]
    return out


def pyne_run(script: str, und: str, tf: int, tag: str, timeout: int = TIMEOUT, data: str | None = None,
             sec_und: str | None = None, extra: list | None = None) -> dict:
    """One PyneCore backtest; returns status, PyneCore's index statistics and the trade rows."""
    tmp = CACHE / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    tp, sp = tmp / f"{tag}_trade.csv", tmp / f"{tag}_strat.csv"
    for f in (tp, sp):
        f.unlink(missing_ok=True)
    cmd = [str(DA.PYNE), "run", script, data or DA.data_name(und, tf), "--no-plot", "-tp", str(tp), "-sp", str(sp)]
    cmd += _sec_args(sec_und or und) + list(extra or [])
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=DA.PW, env=dict(os.environ, PYNE_NO_LOGO="1", COLUMNS="200"), capture_output=True,
                           text=True, timeout=timeout)
        err = (r.stdout + r.stderr)[-1500:] if r.returncode else ""
        status = "ok" if r.returncode == 0 and tp.exists() else "error"
    except subprocess.TimeoutExpired:
        status, err = "timeout", f"over {timeout} s"
    out = dict(status=status, secs=round(time.time() - t0, 1), err=err)
    if status == "ok":
        out["trades"] = parse_trades(tp)
        out["stats"] = parse_stats(sp) if sp.exists() else {}
    for f in (tp, sp):
        f.unlink(missing_ok=True)
    return out


def parse_trades(path: Path) -> dict:
    """PyneCore's trade list -> columns: trade no, entry / exit time (IST, ISO), side (+1 long / -1 short), entry / exit
    price, entry / exit signal name. An open trade at the end has no exit (empty)."""
    d = pd.read_csv(path)
    if not len(d):
        return dict(n=0)
    d.columns = [c.strip() for c in d.columns]
    pcol = next(c for c in d.columns if c.startswith("Price"))
    rows = {}
    for no, typ, sig, ts, px in zip(d["Trade #"], d["Type"], d["Signal"], d["Date/Time"], d[pcol]):
        r = rows.setdefault(int(no), dict(side=0, et="", ep=np.nan, es="", xt="", xp=np.nan, xs=""))
        typ = str(typ).lower()
        if typ.startswith("entry"):
            r.update(side=1 if "long" in typ else -1, et=str(ts), ep=float(px), es=str(sig))
        elif typ.startswith("exit"):
            r.update(xt=str(ts), xp=float(px), xs=str(sig))
    nos = sorted(rows)
    return dict(n=len(nos), no=nos, **{k: [rows[i][k] for i in nos] for k in ("side", "et", "ep", "es", "xt", "xp", "xs")})


def parse_stats(path: Path) -> dict:
    d = pd.read_csv(path)
    out = {}
    for _, r in d.iterrows():
        k = str(r.iloc[0]).strip()
        if k in ("Net profit", "Total trades", "Percent profitable", "Max equity drawdown", "Profit factor",
                 "Commission paid", "Buy & hold return"):
            v = r.iloc[1] if pd.notna(r.iloc[1]) else r.iloc[2]
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                out[k] = None
    return out


# ------------------------------------------------------------------------------------------------ plan and settings
def plan_one(stem: str) -> dict:
    """Asks PyneCore for the script's data needs only (--list-data: no bar is run, no result exists), which writes its
    settings file with every input; then picks the main input and its neighbours. The plan is fixed before any run."""
    t = SCR / f"{stem}.toml"
    if not t.exists():
        subprocess.run([str(DA.PYNE), "run", stem, DA.data_name("NIFTY", 15), "--list-data"], cwd=DA.PW,
                       env=dict(os.environ, PYNE_NO_LOGO="1"), capture_output=True, text=True, timeout=300)
    ins = toml_inputs(t.read_text()) if t.exists() else []
    mi = main_input(ins)
    p = dict(stem=stem, inputs=len(ins), toml=t.exists(), main=None, settings={"s0": {}})
    if mi is not None:
        lo, hi = neighbours(mi)
        dv = float(mi["defval"])
        p["main"] = dict(name=mi["name"], title=mi["title"], type=mi["type"], defval=dv, lo=lo, hi=hi)
        if float(lo) != dv:
            p["settings"]["s1"] = {mi["name"]: lo}
        if float(hi) != dv:
            p["settings"]["s2"] = {mi["name"]: hi}
    return p


def setting_script(stem: str, sk: str, values: dict) -> str:
    """s0 runs the script itself; s1 / s2 run a byte-for-byte copy named <stem>__sK with its settings file's one input set."""
    if not values:
        return stem
    name = f"{stem}__{sk}"
    src = SCR / f"{stem}.py"
    dst = SCR / f"{name}.py"
    if not dst.exists():
        shutil.copyfile(src, dst)
    t = (SCR / f"{stem}.toml").read_text()
    for k, v in values.items():
        i = t.index(f"[inputs.{k}]")
        j = t.index("#value =", i)
        t = t[:j] + f"value = {v}" + t[j + len("#value ="):]
    (SCR / f"{name}.toml").write_text(t)
    return name


def tasks_for(p: dict) -> list:
    out = []
    for sk, vals in p["settings"].items():
        for und in DA.UNDS:
            for tf in DA.CHART_TFS:
                out.append((p["stem"], sk, vals, und, tf))
    return out


def run_task(task) -> tuple:
    stem, sk, vals, und, tf = task
    f = RUNS / stem / f"{und}_{tf}_{sk}.json"
    if f.exists():
        return stem, sk, und, tf, "cached"
    f.parent.mkdir(parents=True, exist_ok=True)
    script = setting_script(stem, sk, vals)
    r = pyne_run(script, und, tf, f"{stem}_{und}_{tf}_{sk}")
    r["setting"] = vals
    f.write_text(json.dumps(r))
    return stem, sk, und, tf, r["status"]


def _slice(items, spec):
    if not spec:
        return items
    k, n = (int(x) for x in spec.split("/"))
    return items[k - 1::n]


def cmd_plan(spec=None, workers=4):
    plans = json.loads(PLAN.read_text()) if PLAN.exists() else {}
    todo = [s for s in _slice(stems(), spec) if s not in plans]
    with ProcessPoolExecutor(workers) as ex:
        for p in ex.map(plan_one, todo):
            plans[p["stem"]] = p
            print("plan", p["stem"], p["main"], flush=True)
    # several slices may write plan.json: merge with what is on disk now
    disk = json.loads(PLAN.read_text()) if PLAN.exists() else {}
    disk.update(plans)
    PLAN.write_text(json.dumps(disk, indent=0))


def cmd_run(spec=None, workers=4):
    plans = json.loads(PLAN.read_text())
    todo = [t for s in _slice(stems(), spec) if s in plans for t in tasks_for(plans[s])]
    t0, n = time.time(), 0
    with ProcessPoolExecutor(workers) as ex:
        for res in ex.map(run_task, todo):
            n += 1
            if n % 20 == 0 or res[-1] not in ("ok", "cached"):
                print(n, len(todo), *res, round(time.time() - t0), flush=True)
    print("done", spec, n, round(time.time() - t0), flush=True)


def cmd_status():
    plans = json.loads(PLAN.read_text()) if PLAN.exists() else {}
    st = {}
    for s in stems():
        for f in (RUNS / s).glob("*.json") if (RUNS / s).exists() else []:
            st[json.loads(f.read_text())["status"]] = st.get(json.loads(f.read_text())["status"], 0) + 1
    print(dict(strategies=len(stems()), planned=len(plans), runs=st,
               with_neighbours=sum(1 for p in plans.values() if len(p["settings"]) > 1)))


if __name__ == "__main__":
    a = sys.argv[1:] + [None, None, None]
    cmd, spec, w = a[0], a[1], int(a[2]) if a[2] else 4
    if cmd == "plan":
        cmd_plan(spec, w)
    elif cmd == "run":
        cmd_run(spec, w)
    elif cmd == "status":
        cmd_status()
    elif cmd == "scramble":
        import r226scramble
        r226scramble.run(spec, w)
    else:
        sys.exit(__doc__)
