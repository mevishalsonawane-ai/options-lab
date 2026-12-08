"""R199 study run (PREREG.md, Amendment C): walk-forward fits of M0 / M1 / M2 per arm, then the AUC, money and pass-bar
report.

    python3 -I research/hunt/r199_ml_signals/models/r199study.py fit --arm r72 --model M2   # one arm x model -> cache
    python3 -I research/hunt/r199_ml_signals/models/r199study.py fit                        # all six
    python3 -I research/hunt/r199_ml_signals/models/r199study.py report                     # results/r199.json + summary.md

Models, settings and test predictions go to ~/.cache/iraalgo/r199/models/ (outside git). Every fit sees only its fold's
training rows; the test rows' labels are read only by `report`. Signal source: the index. Plain-English notes,
29 Nov 2026.
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r199models as M  # noqa: E402

CACHE = Path.home() / ".cache" / "iraalgo" / "r199"
OUT = CACHE / "models"
RESULTS = HERE / "results"
DATA = {"r72": CACHE / "r72_dataset.parquet", "liq": CACHE / "liq_dataset.parquet"}
ARMS = ("r72", "liq")
MODELS = ("M0", "M1", "M2")
ARM_NAME = {"r72": "R72 Breadth Donchian", "liq": "Liquidity 15+5"}
MODEL_NAME = {"M0": "M0 logistic", "M1": "M1 HistGradientBoosting", "M2": "M2 ResMLP (3 seeds)"}
EXIT_NAME = {"app": "app's exits (R198 engine)", "x4": "X4", "x1": "X1 (reference)", "app29": "app29 (R196 port, reference)"}


def load(arm: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA[arm]).reset_index(drop=True)
    df["day"] = pd.to_datetime(df["day"])
    return df


def cal() -> np.ndarray:
    return M.calendar(*(pd.read_parquet(DATA[a], columns=["day"]).day for a in ARMS))


def fit(arm: str, model: str):
    OUT.mkdir(parents=True, exist_ok=True)
    df = load(arm)
    X, names = M.design(df, arm)
    y = M.label(df)
    rows, meta = [], {"arm": arm, "model": model, "inputs": names, "folds": {},
                      "written": datetime.now(timezone.utc).isoformat()}
    objs = {}
    for f in M.folds(df.day, cal()):
        t0 = time.time()
        r = M.run_fold(X, y, df.day.values, f, model)
        fi = r["fitted"]
        idx = np.flatnonzero(f.test)
        rows.append(pd.DataFrame({"row": idx, "fold": f.name, "score": r["test_scores"], "cut": r["cut"]}))
        meta["folds"][f.name] = dict(train_rows=int(f.train.sum()), test_rows=int(f.test.sum()),
                                     train_last_day=str(df.day[f.train].max().date()), cutoff=str(f.cutoff),
                                     params=fi.params, inner_val_auc=round(fi.val_auc, 4), grid=fi.grid,
                                     cut=r["cut"], seconds=round(time.time() - t0, 1))
        objs[f.name] = getattr(fi, "obj", None)
        print(arm, model, f.name, json.dumps(meta["folds"][f.name]["params"]), "inner val AUC",
              round(fi.val_auc, 4), f"{time.time() - t0:.0f}s", flush=True)
    pd.concat(rows).to_parquet(OUT / f"pred_{arm}_{model}.parquet", index=False)
    (OUT / f"meta_{arm}_{model}.json").write_text(json.dumps(meta, indent=1, default=str))
    with open(OUT / f"model_{arm}_{model}.pkl", "wb") as fh:
        pickle.dump(objs, fh)


# ------------------------------------------------------------------------------------------------ report
def _strip(d):
    if isinstance(d, dict):
        return {k: _strip(v) for k, v in d.items() if not k.startswith("_")}
    return d


def cell_tables(df, pred, arm):
    """Per exit: per test year and pooled, sized / baseline / skip; plus Nov."""
    out = {}
    for ex, col, _judged in M.EXITS[arm]:
        net = df[col].values.astype(float)
        e = {"years": {}, "skip_years": {}}
        parts, sparts = [], []
        for fold in [str(y) for y in M.TEST_YEARS] + ["nov2026"]:
            p = pred[pred.fold == fold]
            if not len(p):
                continue
            rr = p.row.values
            r = M.sized_vs_base(df.day.values[rr], net[rr], M.lots_sized(p.score.values, p.cut.values[0]))
            s = M.sized_vs_base(df.day.values[rr], net[rr], M.lots_skip(p.score.values, p.cut.values[0]))
            if fold == "nov2026":
                e["nov"], e["nov_skip"] = r, s
                continue
            e["years"][fold], e["skip_years"][fold] = r, s
            parts.append(r)
            sparts.append(s)
        e["pooled"] = M.pooled(parts)
        e["skip_pooled"] = M.pooled(sparts)
        e["years_beaten"] = sum(bool(e["years"].get(str(y), {}).get("beats", False)) for y in M.TEST_YEARS)
        out[ex] = e
    return out


def report():
    RESULTS.mkdir(exist_ok=True)
    res = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), prereg="PREREG.md Amendment C",
                         note="money = sum over candidates (raw signals overlap within a day; no walk)")}
    cells = []
    for arm in ARMS:
        df = load(arm)
        y = M.label(df)
        res[arm] = {}
        for model in MODELS:
            pred = pd.read_parquet(OUT / f"pred_{arm}_{model}.parquet")
            meta = json.loads((OUT / f"meta_{arm}_{model}.json").read_text())
            test = pred[pred.fold != "nov2026"]
            rr = test.row.values
            auc = {"pooled": M.boot_auc(y[rr], test.score.values, df.day.values[rr], n=2000, seed=199), "years": {}}
            for fold, p in pred.groupby("fold"):
                auc["years"][fold] = dict(auc=round(M.fast_auc(y[p.row.values], p.score.values), 4), n=int(len(p)),
                                          bottom_share=round(float((p.score.values < p.cut.values[0]).mean()), 4))
            tabs = cell_tables(df, pred, arm)
            r = dict(auc=auc, exits=tabs, folds={k: {kk: v[kk] for kk in ("train_rows", "test_rows", "train_last_day",
                                                                          "params", "inner_val_auc", "cut")}
                                                 for k, v in meta["folds"].items()})
            for ex, _col, judged in M.EXITS[arm]:
                if judged:
                    cells.append(dict(arm=arm, model=model, exit=ex, auc_lo=auc["pooled"]["lo"],
                                      years_beaten=tabs[ex]["years_beaten"], t=tabs[ex]["pooled"]["t"]["t"],
                                      p=tabs[ex]["pooled"]["t"]["p"],
                                      dd_sized=tabs[ex]["pooled"]["sized"]["max_dd"],
                                      dd_base=tabs[ex]["pooled"]["base"]["max_dd"]))
            res[arm][model] = r
            print(arm, model, "pooled AUC", auc["pooled"], flush=True)
    q = M.bh([c["p"] for c in cells])
    for c, qq in zip(cells, q):
        c["q"] = qq
        c["c1_auc"] = c["auc_lo"] is not None and c["auc_lo"] > 0.52
        c["c2_years"] = c["years_beaten"] >= 3
        c["c3_t_q"] = c["t"] is not None and c["t"] >= 2.0 and qq is not None and qq <= 0.10
        c["c4_dd"] = c["dd_sized"] <= c["dd_base"]
        c["pass"] = bool(c["c1_auc"] and c["c2_years"] and c["c3_t_q"] and c["c4_dd"])
    res["cells"] = cells
    passed = [c for c in cells if c["pass"]]
    app_pass = [c for c in passed if c["exit"] == "app"]
    if not passed:
        res["verdict"] = "rejected"
    elif app_pass:
        res["verdict"] = "passed under the app's exits: " + ", ".join(f"{c['arm']} {c['model']}" for c in app_pass)
    else:
        res["verdict"] = ("no cell passes under the app's exits; passed under X4 only (a lead that needs X4 itself "
                          "first, Amendment C): " + ", ".join(f"{c['arm']} {c['model']}" for c in passed))
    (RESULTS / "r199.json").write_text(json.dumps(_strip(res), indent=1, default=str))
    (RESULTS / "summary.md").write_text(summary(res))
    print(res["verdict"])


def _rs(x):
    if x is None:
        return "-"
    return f"{x:,.0f}"


def _row(label, m):
    if not m or not m.get("rows"):
        return f"| {label} | 0 | | | | | | | |"
    s, b = m["sized"], m["base"]
    return (f"| {label} | {m['rows']} | {_rs(s['net'])} | {_rs(b['net'])} | {_rs(m['diff'])} | "
            f"{s['pf'] if s['pf'] is not None else '-'} / {b['pf'] if b['pf'] is not None else '-'} | "
            f"{_rs(s['max_dd'])} / {_rs(b['max_dd'])} | {_rs(s['worst_month'])} / {_rs(b['worst_month'])} |")


READING = """## Reading (plain English)

- **One cell of twelve passes the bar: R72 with M2 (the 3-seed ResMLP) under X4.** Its pooled out-of-sample AUC is 0.536
  (95% day-bootstrap 0.522 - 0.552; 13,160 rows, 896 days), just above the 0.52 bar; sized beat the baseline in all four test
  years under X4 (+Rs 8,892 / +Rs 53,564 / +Rs 1,09,869 / +Rs 2,33,778), day t 3.25, BH q 0.007, and its drawdown was smaller.
- **Under the app's own exits the same model fails.** It beat the baseline in 2025 (+Rs 55,128) and 2026 (+Rs 91,191) but not
  in 2024's six priced weeks (21 Nov - 31 Dec: -Rs 41 on 400 rows), and the bar, fixed before any result, counts that as not
  beaten (2023 has no app-exit row and cannot count). Its day t there is 2.08 (q 0.056).
- **Why X4 is the easy case.** X4 (-40% stop, 30-minute exit) is almost the label itself: on R72 its 2x net equals ret30 on
  90% of rows (correlation 0.98, the sign agrees on 99%); on Liquidity 97% (0.99). The app's exits are much further from the
  label (correlation 0.65 on R72, 0.51 on Liquidity). So the X4 pass says the model ranks its own target a little; it says
  much less about the trades the app actually makes.
- **M0 and M1 on R72** rank a little (AUC 0.528 and 0.517) but their bootstrap lows (0.513, 0.503) are under 0.52.
- **Liquidity 15+5: nothing works.** Pooled AUCs 0.511 / 0.518 / 0.496, every lower bound under 0.5; under X4 the sized
  system lost to the baseline for M0 and M1, and no Liquidity cell has a day t near 2.
- **Money is a sum over overlapping raw candidates**, not an account: raw R72 candidates lose money at 2x cost in every priced
  year of 2023 - 2025 under every exit (sized and baseline alike); the score only moves lots between candidates.
- **What it means.** Under the rule written beforehand no model passes under the app's exits, so nothing can go to the app,
  not even as a shadow switch. The R72 + ResMLP + X4 result is a lead that would first need X4 adopted as R72's exit (R198
  found X4 the most money on the app's own entries post hoc, but it failed R198's shadow rule on the FK entries' drawdown) and then a new pre-registered forward test.
"""


def summary(res) -> str:
    L = ["# R199 results: can a learned score improve R72 and Liquidity 15+5?", "",
         "Written 29 Nov 2026 for Boss by `models/r199study.py`, under PREREG.md and its Amendment C (written before any "
         "model was fitted). Research only: nothing in the app changes.", "",
         "Signal source: the index for every feature that drives an entry; option-chain columns are context only. The "
         "label is y = the +30-minute net (2x cost, ATM, 1 lot) > 0.", "",
         "**How to read the money.** Every candidate is a row and candidates overlap within a day (raw signals, no "
         "one-position walk), so the money is the SUM over candidates: a ranking test, not an account. Sized = the "
         "candidate's 1-lot net at 2x cost x its lots (bottom training-fold tercile 1 lot, the rest 2). Baseline = every "
         "candidate of that year at the sized system's average lots (same total lots). Skip = bottom tercile dropped, the "
         "rest 2 lots, against its own baseline. Rupees; DD = max drawdown of the daily totals; worst month on the same. "
         "Skip lots are exactly 2 x sized lots - 2, so skip minus its baseline is exactly twice sized minus its baseline "
         "and has the same day t.",
         "", f"**Verdict: {res['verdict']}.**", "", READING, "## Pass bar (12 cells, BH across them)", "",
         "| arm | model | exit | AUC 95% low > 0.52 | years beaten (of 4) | day t | BH q | DD sized / base | pass |",
         "|---|---|---|---|---|---|---|---|---|"]
    for c in res["cells"]:
        L.append(f"| {c['arm']} | {c['model']} | {c['exit']} | {c['auc_lo']} {'yes' if c['c1_auc'] else 'no'} | "
                 f"{c['years_beaten']} {'yes' if c['c2_years'] else 'no'} | {c['t']} | "
                 f"{'-' if c['q'] is None else round(c['q'], 3)} {'yes' if c['c3_t_q'] else 'no'} | "
                 f"{_rs(c['dd_sized'])} / {_rs(c['dd_base'])} {'yes' if c['c4_dd'] else 'no'} | "
                 f"{'PASS' if c['pass'] else 'fail'} |")
    L += ["", "Under the app's exits (from 21 Nov 2024) 2023 has no priced row and counts as not beaten (Amendment C), so "
          "those cells need all of 2024 (21 Nov - 31 Dec), 2025 and 2026.", ""]
    for arm in ARMS:
        L += [f"## {ARM_NAME[arm]}", ""]
        L += ["| model | pooled AUC [95%] (rows, days) | 2023 | 2024 | 2025 | 2026 | 1-13 Nov |", "|---|---|---|---|---|---|---|"]
        for model in MODELS:
            a = res[arm][model]["auc"]
            yrs = " | ".join(str(a["years"].get(k, {}).get("auc", "-")) for k in ("2023", "2024", "2025", "2026", "nov2026"))
            p = a["pooled"]
            L.append(f"| {MODEL_NAME[model]} | {p['auc']} [{p['lo']}, {p['hi']}] ({p['n']}, {p['days']}) | {yrs} |")
        L += ["", "Share of each test year's rows below the training-fold tercile cut-off (1 lot): " + "; ".join(
            f"{model} " + ", ".join(f"{k} {v['bottom_share']:.2f}" for k, v in res[arm][model]["auc"]["years"].items())
            for model in MODELS) + ". The cut-off comes from the model's scores on its own training fold, so the share "
            "moves with each year's base rate; the baseline always uses the same average lots.", ""]
        for model in MODELS:
            r = res[arm][model]
            L += [f"### {ARM_NAME[arm]}, {MODEL_NAME[model]}", "",
                  "Chosen settings per fold: " + "; ".join(f"{k}: {v['params']}" for k, v in r["folds"].items()), ""]
            for ex, _col, judged in M.EXITS[arm]:
                e = r["exits"][ex]
                L += [f"**{EXIT_NAME[ex]}**{'' if judged else ' (not in the pass bar)'}", "",
                      "| period | rows | sized | baseline | sized - base | PF s / b | DD s / b | worst month s / b |",
                      "|---|---|---|---|---|---|---|---|"]
                for yv in M.TEST_YEARS:
                    L.append(_row(str(yv) + (" (Jan-Oct)" if yv == 2026 else ""), e["years"].get(str(yv))))
                pt = e["pooled"].get("t", {}) if e["pooled"].get("rows") else {}
                L.append(_row(f"pooled (day t {pt.get('t')})", e["pooled"]))
                L.append(_row("1-13 Nov 2026", e.get("nov")))
                sp = e["skip_pooled"]
                L.append(_row(f"skip, pooled (day t {sp.get('t', {}).get('t') if sp.get('rows') else '-'})", sp))
                L.append("")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fit", "report"])
    ap.add_argument("--arm", choices=ARMS)
    ap.add_argument("--model", choices=MODELS)
    a = ap.parse_args()
    if a.cmd == "fit":
        for arm in ([a.arm] if a.arm else ARMS):
            for model in ([a.model] if a.model else MODELS):
                fit(arm, model)
    else:
        report()


if __name__ == "__main__":
    main()
