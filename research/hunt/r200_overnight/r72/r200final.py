"""R200 R72 finalist recipe for the holdout agent (never run during the search): retrain one registry variant on every
row before 1 Jan 2026 less R199's 5-trading-day embargo, exactly as its walk-forward folds were trained, and score the
rows of a parquet the holdout agent supplies (R199's dataset schema). Writes the scores, lots and, when the exit's column
is in the rows, the money against the same-average-lots baseline and the day-level t.

    python3 r200final.py --spec "VARIANT_ID" --score-rows PATH --out PATH.json --allow-holdout
      (or: python3 r200run.py final ...)

VARIANT_ID is the registry's variant_id, e.g. "A_M2_y_base|size3|x4". Nothing is chosen here: the model, label, inputs,
grid, seeds, use and exit all come from the variant. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200data as D  # noqa: E402
import r200run as R  # noqa: E402

M = R.M


def train_mask(days, test_start) -> np.ndarray:
    d = pd.to_datetime(pd.Series(days)).values.astype("datetime64[D]")
    ts = np.datetime64(pd.Timestamp(test_start).date(), "D")
    cut = M.train_cutoff(np.unique(d[d < ts]), test_start)
    return d < cut


def final_scores(df: pd.DataFrame, spec: R.Spec, tr: np.ndarray, te: np.ndarray):
    if spec.model.startswith("RANK:"):
        return R.rank_combine([final_scores(df, R.SPECS[c], tr, te) for c in spec.model[5:].split("+")])
    return R.fold_scores(df, spec, tr, te)


def score(hist: pd.DataFrame, rows: pd.DataFrame, variant: str, test_start="2026-01-01") -> pd.DataFrame:
    """Fit on hist's rows before the embargoed cutoff of test_start; score `rows`. Returns rows' keys, pct and lots."""
    R.all_specs()
    sid, use, _exit = variant.split("|")
    spec = R.SPECS[sid]
    allr = pd.concat([hist.assign(_part="hist"), rows.assign(_part="rows")], ignore_index=True)
    tr = np.flatnonzero(train_mask(allr["day"].values, test_start) & (allr["_part"] == "hist").values)
    te = np.flatnonzero((allr["_part"] == "rows").values)
    trs, tes = final_scores(allr, spec, tr, te)
    pct = R._rank_pct(trs, tes)
    out = rows[["day", "und", "side", "er"]].copy().reset_index(drop=True)
    out["score"], out["pct"], out["lots"] = tes, pct, R.lots_for(use, pct)
    return out


def main(a=None):
    if a is None:
        ap = argparse.ArgumentParser()
        ap.add_argument("--spec", required=True)
        ap.add_argument("--score-rows", required=True)
        ap.add_argument("--out", required=True)
        ap.add_argument("--allow-holdout", action="store_true")
        a = ap.parse_args()
    if not a.allow_holdout:
        raise SystemExit("final scoring is for the holdout agent only: pass --allow-holdout")
    sid, use, exit_ = a.spec.split("|")
    R.all_specs()
    hist = D.load()                                   # pre-2026 rows, new features merged
    rows = pd.read_parquet(a.score_rows)
    rows["day"] = pd.to_datetime(rows["day"])
    rows = rows[rows["day"] >= D.HOLDOUT_START].reset_index(drop=True)
    need = [c for c in D.NEW_FEATURES if c not in rows.columns]
    if need and (R.SPECS[sid].feats != "base" or R.SPECS[sid].model.startswith("RANK:")):
        raw = pd.concat([pd.read_parquet(D.DATASET)[["day", "und", "side", "er"]],
                         pd.read_parquet(D.DROPPED)[["day", "und", "side", "er"]]], ignore_index=True)
        ctx = pd.concat([hist[rows.columns.intersection(hist.columns)], rows], ignore_index=True)
        nf = D.build_new_features(ctx, raw, D.lake_minutes(before=date(2100, 1, 1)))
        nf = nf.iloc[len(ctx) - len(rows):].reset_index(drop=True)
        rows = pd.concat([rows, nf[list(D.NEW_FEATURES)]], axis=1)
    sc = score(hist, rows, a.spec)
    res = dict(variant=a.spec, rows=int(len(sc)), trained_before="2026-01-01 less 5 trading days")
    col = R.EXITS[exit_]
    if col in rows.columns:
        net = rows[col].astype(float).values
        ok = np.isfinite(net)
        lots = sc["lots"].values
        avg = lots[ok].mean()
        d = rows["day"].values[ok]
        s, b = net[ok] * lots[ok], net[ok] * avg
        res.update(sized=M.money_stats(d, s), base=M.money_stats(d, b), diff=round(float(s.sum() - b.sum()), 2),
                   t=M.day_t(d, s - b), avg_lots=round(float(avg), 4))
    sc.to_parquet(str(a.out).replace(".json", "") + "_scores.parquet", index=False)
    Path(a.out).write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, default=str)[:2000])


if __name__ == "__main__":
    main()
