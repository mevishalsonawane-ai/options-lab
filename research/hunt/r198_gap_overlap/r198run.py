"""R198 runner (PREREG.md): Task A (the gap waterfall) and Task B (Liquidity lists with the exit minute; one position across
the account). Needs R196's caches (~/.cache/iraalgo/r196: option tables, signals, straddle and IV grids, trade lists).

    python3 -I research/hunt/r198_gap_overlap/r198run.py          # -> results/r198_gap.json, results/r198_overlap.json

Writes aggregates only to results/; the Liquidity lists with the exit minute go to ~/.cache/iraalgo/r198_gap (outside git).
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r198cfg as K  # noqa: E402
import r198gap as G  # noqa: E402
import r198overlap as O  # noqa: E402


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def check_lists(mine: pd.DataFrame, r196: pd.DataFrame, cols) -> dict:
    """Does our base re-run equal R196's saved list (same trades, nets to the paisa)?"""
    a = mine.sort_values(cols).reset_index(drop=True)
    b = r196.sort_values(cols).reset_index(drop=True)
    same = len(a) == len(b) and all((a[c].astype(str) == b[c].astype(str)).all() for c in cols)
    return dict(trades_mine=int(len(a)), trades_r196=int(len(b)), same_trades=bool(same),
                net_mine=round(float(a.net.sum()), 2), net_r196=round(float(b.net.sum()), 2),
                max_abs_net_diff=(round(float(np.max(np.abs(a.net.values - b.net.values))), 4) if same else None))


def main():
    K.RESULTS.mkdir(exist_ok=True)
    meta = dict(written=datetime.now(timezone.utc).isoformat(), claim_window=[str(x) for x in K.CLAIM])

    log("R72 candidates")
    rc = G.r72_candidates(G.F3)
    log("R72 candidates", len(rc))
    log("Liquidity data")
    ld = G.LiqData()

    # ---- reproduction checks (base == R196)
    r72b = G.r72_trades(rc, G.cfg_of())
    r196_b2x = pd.read_parquet(K.R196_TRADES / "r72_trades_B2x.parquet")
    r196_b2x["day"] = pd.to_datetime(r196_b2x.day).dt.date
    m72 = r72b.assign(index=r72b.und, time=[G.hhmm(int(x)) for x in r72b.er], net=r72b.net.round(2))
    chk = {"R72 B2x": check_lists(m72, r196_b2x, ["day", "time", "index"])}
    exits = O.liq_exit_lists(ld, ("A", "FK"))
    for v, df in exits.items():
        r = pd.read_parquet(K.R196_TRADES / f"liq_trades_{v}.parquet")
        r["day"] = pd.to_datetime(r.day).dt.date
        chk[f"Liquidity {v}"] = check_lists(df, r, ["day", "entry_time", "book"])
    log("checks", chk)

    # ---- Task A
    def run_r72(cfg):
        return G.r72_trades(rc, cfg)

    def run_liq(cfg):
        return G.liq_trades(ld, cfg, "A")

    gap = {"_meta": meta, "_checks": chk}
    for arm, fn in (("R72 B2x", run_r72), ("Liquidity A", run_liq)):
        log("gap", arm)
        gap[arm] = G.gap_table(fn, K.PR19["R72" if arm.startswith("R72") else "LIQ"])
        for w in gap[arm]["waterfall"]:
            log("  ", w)
    (K.RESULTS / "r198_gap.json").write_text(json.dumps(gap, indent=1, default=str))

    # ---- Task B
    log("overlap")
    rc_all = rc                               # FK is a subset of F3; r72_events applies each combo's filters
    ov = {"_meta": meta, "exit_lists": {v: dict(trades=int(len(df)), file=f"~/.cache/iraalgo/r198_gap/liq_trades_{v}_exit.parquet",
                                                exit_reasons=df.exit_reason.value_counts().to_dict())
                                        for v, df in exits.items()}}
    for label, (filters, lv, r72_list, liq_list) in O.COMBOS.items():
        evs = O.r72_events(rc_all, filters) + O.liq_events(ld, lv)
        res = {"R196 per-arm combine (as is)": O.r196_combine(r72_list, liq_list)}
        for name, acct in (("per-arm walk (no account rule)", False), ("strict one position", True)):
            res[name] = {}
            for sized in (False, True):
                taken, cnt = O.strict_walk(evs, sized=sized, account=acct)
                res[name]["sized" if sized else "1 lot"] = dict(counts=cnt, periods=O.period_stats(taken))
        ov[label] = res
        log(label, json.dumps({k: (v["1 lot"]["periods"]["Jan - Oct 2026"]["stats"] if "periods" in v.get("1 lot", {})
                                   else v["Jan - Oct 2026"]["1 lot"]) for k, v in res.items()}, default=str))
    (K.RESULTS / "r198_overlap.json").write_text(json.dumps(ov, indent=1, default=str))
    log("done")


if __name__ == "__main__":
    main()
