"""R200 Liquidity: the holdout recipe for the finalists (finalists.json). NOT run during the search: the search's own
loader (r200load) refuses every 2026 row, so this module takes frames the HOLDOUT AGENT builds itself, with 2026 rows.

Recipe, with no choice left (PREREG.md "Holdout pass bar"):
  1. full = R199's liq_dataset.parquet, all rows to 13 Nov 2026 (the holdout agent's own read, once).
  2. New features (only if the finalist's feature set uses them): new_features(full, index_loader, r72_full, vix_full)
     with the same r200feat functions; index_loader(und) must return 1-minute rows (day, minute, o, h, l, c) through
     13 Nov 2026, r72_full = R199's r72_dataset (day, und, t, f_side) through 13 Nov 2026, vix_full = India VIX daily closes.
  3. apply(variant_id, full): train rows = day < r199models.train_cutoff(calendar of full's days, 2026-01-01) (the 5-day
     embargo); fit the variant's model on its label exactly as in the search (r200run.FIT, same grids, seeds, inner
     slice); cut = the 1/3 quantile of the training scores; 2026 rows (1 Jan - 13 Nov) get 1 lot under the cut, else 2;
     the baseline is every 2026 row at the same average lots under the same exit; money at 2x (app29_net_2x, and
     app_net_2x as the second report). Pass: beats baseline, day t >= 2.0, max DD <= baseline's.
Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200feat as FT  # noqa: E402
import r200run as R  # noqa: E402

M = R.M
HOLD = (pd.Timestamp("2026-01-01"), pd.Timestamp("2026-11-13"))


def new_features(full: pd.DataFrame, index_loader, r72_full: pd.DataFrame, vix_full: pd.Series) -> pd.DataFrame:
    full = full.copy()
    full["day"] = pd.to_datetime(full["day"])
    nf = pd.concat([FT.row_features(full), FT.lake_features(full, index_loader=index_loader),
                    FT.cross_features(full, r72_full, vix_full)], axis=1)
    return pd.concat([full, nf], axis=1)


def apply(variant_id: str, full: pd.DataFrame, exits=("app29", "app"), window=HOLD) -> dict:
    v = next(x for x in R.variants() if x["id"] == variant_id)
    assert v["kind"] == "score" and v["use"] == "size"
    df = full.copy()
    df["day"] = pd.to_datetime(df["day"])
    df = df[df["day"] <= window[1]].reset_index(drop=True)
    days = df["day"].values.astype("datetime64[D]")
    cut_day = M.train_cutoff(np.unique(days), window[0])
    tr = days < cut_day
    te = (days >= np.datetime64(window[0].date())) & (days <= np.datetime64(window[1].date()))
    feats = R.FSETS[v["feats"]] if isinstance(v["feats"], str) else v["feats"]
    X = R.matrix(df, feats)
    lab, binary = R.make_label(df, v["label"])
    trl = tr & np.isfinite(lab)
    f = R.FIT[v["model"]](X[trl], lab[trl], df["day"].values[trl], binary=binary)
    cut = float(np.quantile(f(X[trl]), 1.0 / 3.0))
    lots = np.where(f(X[te]) < cut, 1.0, 2.0)
    out = {}
    for e in exits:
        ev = R.evaluate(df, {2026: (te, lots)}, e)
        p = ev["pool"]
        out[e] = dict(diff=p.get("diff"), sys=p.get("sized"), base=p.get("base"), t=p.get("t"),
                      passes=bool(p.get("rows") and p["diff"] > 0 and (p["t"]["t"] or 0) >= 2.0
                                  and p["sized"]["max_dd"] <= p["base"]["max_dd"]))
    return out


# ------------------------------------------------------------------------------------------------ for the HOLDOUT AGENT
# These read 2026 (the locked holdout). The search never imports this module (test_r200liq.py checks); only the holdout
# agent runs `python r200holdout.py <variant id> [...]`, once, for the finalists in finalists.json.
def holdout_index_loader(und: str) -> pd.DataFrame:
    import r200load as LD
    parts = []
    for y in (2021, 2022, 2023, 2024, 2025, 2026):
        for lake in LD.LAKES:
            p = lake / f"index_1m_{und}_{y}.parquet"
            if p.exists():
                parts.append(pd.read_parquet(p, columns=["open", "high", "low", "close", "ts"]))
                break
    d = pd.concat(parts, ignore_index=True)
    ts = pd.to_datetime(d["ts"]).dt.tz_localize(None)
    out = pd.DataFrame({"day": ts.dt.normalize(), "minute": ts.dt.hour * 60 + ts.dt.minute, "o": d["open"].values,
                        "h": d["high"].values, "l": d["low"].values, "c": d["close"].values})
    out = out[out["day"] <= HOLD[1]]
    return out.sort_values(["day", "minute"]).drop_duplicates(["day", "minute"]).reset_index(drop=True)


def holdout_frame() -> pd.DataFrame:
    import r200load as LD
    full = pd.read_parquet(LD.LIQ_DS)
    full["day"] = pd.to_datetime(full["day"])
    full = full[full["day"] <= HOLD[1]].sort_values(["day", "signal_minute", "book"], kind="stable").reset_index(drop=True)
    r72 = pd.read_parquet(LD.R72_DS, columns=["day", "und", "t", "f_side"])
    r72["day"] = pd.to_datetime(r72["day"])
    vix = holdout_index_loader("INDIAVIX").groupby("day")["c"].last()
    return new_features(full, holdout_index_loader, r72[r72["day"] <= HOLD[1]], vix)


if __name__ == "__main__":
    import json
    frame = holdout_frame()
    print(json.dumps({vid: apply(vid, frame) for vid in sys.argv[1:]}, indent=1, default=str))
