"""R206 Part 3: the locked holdout, 1 Jan - 13 Nov 2026, read once (PREREG.md "Locked holdout", Amendment A).

    python3 -I research/hunt/r206_r52_enhance/results/r206holdout.py      # results/holdout.json

The three finalists of finalists.json and the baseline (the app's exit, 1 lot), exactly by their recipes
(r206search.apply_recipe). Each learned part is fitted on every baseline-eligible row before the 5-trading-day embargo
ahead of 1 Jan 2026 (robust.walk_forward_folds with test year 2026, as the search's folds). Nothing is tuned here.
Reported for Jan - Oct 2026, 1 - 13 Nov 2026 and the total, at 1x and 2x; the PREREG's holdout pass on the total at 2x;
robust.mc_days for each system and robust.sign_flip_p on the finalist-minus-baseline day differences.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import r206cfg as K  # noqa: E402
import r206search as R  # noqa: E402
import r206sim as S  # noqa: E402
from research.validation import robust as RB  # noqa: E402
from scipy.stats import t as T  # noqa: E402

OUT = K.RESULTS / "holdout.json"
NOV = date(2026, 11, 1)


def load_all():
    """Every baseline-eligible row: before 2026 with r52_paths.npz, 2026 with r52_paths_2026.npz (aligned by row_id)."""
    df = pd.read_parquet(K.DATASET)
    df["day"] = pd.to_datetime(df.day).dt.date
    df = df.loc[[d <= K.LAST for d in df.day]].reset_index(drop=True)
    P = np.full((len(df), 5, K.N), np.nan, dtype=np.float32)
    for f in (K.PATHS, K.PATHS_HOLDOUT):
        z = np.load(f)
        pos = {int(r): i for i, r in enumerate(z["row_id"])}
        idx = [i for i, r in enumerate(df.row_id) if int(r) in pos]
        P[idx] = z["P"][[pos[int(df.row_id[i])] for i in idx]]
    e = R.eligible(df)
    df, P = df[e].reset_index(drop=True), P[e]
    df["bse"] = df.und.isin(list(K.BSE)).values
    df["year"] = [d.year for d in df.day]
    return df, P


def period_stats(net2, net1, take, days, base2, base1, btake, mask) -> dict:
    st, bt = take & mask & np.isfinite(net2), btake & mask & np.isfinite(base2)
    out = {}
    for tag, s, b in (("2x", net2, base2), ("1x", net1, base1)):
        a = RB.stats(s[st], days[st])
        bb = RB.stats(b[bt], days[bt])
        dd = R.day_diff(s, st, b, bt, days)
        n = len(dd)
        t = RB.day_t(dd.values)
        out[tag] = dict(sys=a, base=bb, diff=round(float(dd.sum())), diff_days=n, diff_day_t=round(t, 3),
                        diff_p_t=float(T.sf(t, n - 1)) if n > 1 and dd.std() > 0 else 1.0,
                        win_diff=None if a["win"] is None or bb["win"] is None else round(a["win"] - bb["win"], 4),
                        dd_diff=a["max_dd"] - bb["max_dd"])
    return out


def main():
    fin = json.loads(K.FINALISTS.read_text())["finalists"]
    df, P = load_all()
    days = df.day.values
    (_, tr, te), = RB.walk_forward_folds(df.day, [2026], K.EMBARGO)
    assert not (tr & te).any() and all(d < K.HOLDOUT_FROM for d in days[tr]) and all(d >= K.HOLDOUT_FROM for d in days[te])
    trd, trP = df[tr].reset_index(drop=True), P[tr]
    ted, teP = df[te].reset_index(drop=True), P[te]
    assert np.isfinite(teP).any(axis=(1, 2)).all(), "a 2026 row without its option path"
    tdays = ted.day.values
    masks = {"jan_oct": np.array([d < NOV for d in tdays]), "nov_1_13": np.array([d >= NOV for d in tdays]),
             "total": np.ones(len(ted), bool)}

    base = R.apply_recipe({"exit": {"spec": S.exit_spec()}}, trd, trP, ted, teP)
    b2, b1 = base["net2x"], base["net1x"]
    btake = np.isfinite(b2)
    out = dict(written=datetime.now(timezone.utc).isoformat(), holdout_read_marker=(K.RESULTS / "HOLDOUT_READ").read_text().strip(),
               train=dict(rows=int(tr.sum()), first=str(min(days[tr])), last=str(max(days[tr]))),
               test=dict(rows=int(te.sum()), first=str(min(tdays)), last=str(max(tdays)),
                         rows_jan_oct=int(masks["jan_oct"].sum()), rows_nov=int(masks["nov_1_13"].sum())),
               baseline={}, finalists={})
    for k, m in masks.items():
        bm = btake & m
        out["baseline"][k] = {"2x": RB.stats(b2[bm], tdays[bm]), "1x": RB.stats(b1[bm], tdays[bm])}
    bd = RB.day_pnl(b2[btake], tdays[btake])
    out["baseline"]["mc_2x"] = RB.mc_days(bd.values, start_capital=200000.0, floor=160000.0)
    out["baseline"]["sign_flip_own_p_2x"] = RB.sign_flip_p(bd.values)

    for f in fin:
        rec = f["recipe"]
        assert int(f["baseline_lots"]) == 1
        got = R.apply_recipe(rec, trd, trP, ted, teP)
        n2, n1 = got["net2x"], got["net1x"]
        take = got["lots"] > 0
        assert set(np.unique(got["lots"])) <= {0.0, 1.0}
        res = dict(desc=f["desc"], recipe=rec, taken=int(take.sum()), skipped=int((~take).sum()),
                   periods={k: period_stats(n2, n1, take, tdays, b2, b1, btake, m) for k, m in masks.items()})
        st = take & np.isfinite(n2)
        sd = RB.day_pnl(n2[st], tdays[st])
        dd = R.day_diff(n2, st, b2, btake, tdays)
        res["mc_2x"] = RB.mc_days(sd.values, start_capital=200000.0, floor=160000.0)
        res["sign_flip_diff_p_2x"] = RB.sign_flip_p(dd.values)
        res["sign_flip_own_p_2x"] = RB.sign_flip_p(sd.values)
        tot = res["periods"]["total"]["2x"]
        checks = dict(beats_baseline_2x=tot["diff"] > 0, day_t_ge_2=tot["diff_day_t"] >= 2.0,
                      win_ge_baseline=tot["sys"]["win"] is not None and tot["sys"]["win"] >= tot["base"]["win"] - 1e-12,
                      dd_no_worse=tot["sys"]["max_dd"] <= tot["base"]["max_dd"])
        res["pass_checks"] = checks
        res["holdout"] = "PASS" if all(checks.values()) else "FAIL"
        out["finalists"][f["id"]] = res
    OUT.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({k: v["holdout"] for k, v in out["finalists"].items()}))


if __name__ == "__main__":
    main()
