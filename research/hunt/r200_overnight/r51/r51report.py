"""R200 R51: data_report.md from the built dataset (counts, missing shares, drops, label base rates, parity). No feature is
compared with a label here. Plain-English notes, 30 Nov 2026.

    python3 -I research/hunt/r200_overnight/r51/r51report.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r51data as D  # noqa: E402
import r51feat as NF  # noqa: E402

_tbl = D.R._tbl


def main():
    df = pd.read_parquet(D.OUT / "r51_dataset.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    dr = pd.read_parquet(D.OUT / "r51_dropped.parquet")
    dr["day"] = pd.to_datetime(dr.day).dt.date
    meta = json.loads((D.OUT / "r51_base_meta.json").read_text())
    par = json.loads((D.OUT / "r51_parity.json").read_text())
    nf = pd.read_parquet(D.OUT / "r51" / "newfeat.parquet") if (D.OUT / "r51" / "newfeat.parquet").exists() else None
    y = df.day.map(lambda d: d.year)
    t1 = pd.crosstab(y.rename("year"), df.und, margins=True, margins_name="all")
    miss = pd.DataFrame({"missing share": [round(float(df[f].isna().mean()), 4) for f in D.FEATURES]},
                        index=pd.Index(D.FEATURES, name="feature"))
    dy = dr.day.map(lambda d: d.year)
    t3 = pd.crosstab([dy.rename("year"), dr.und], dr.reason, margins=True, margins_name="all")
    t3.index = [" ".join(str(x) for x in (k if isinstance(k, tuple) else (k,))) for k in t3.index]
    t3.index.name = "year index"
    g = df.groupby(y.rename("year"))
    br = pd.DataFrame({"rows": g.size(), "y = ret30 > 0": g.y.mean().round(4),
                       "ret15 > 0": g.ret15.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "ret60 > 0": g.ret60.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "mean ret30 (Rs)": g.ret30.mean().round(1),
                       "1-ITM rows": g.filled_itm1.sum(),
                       "own 2x > 0": g.ref_own_2x.apply(lambda s: round(float((s.dropna() > 0).mean()), 4)),
                       "X4 2x > 0": g.ref_x4_2x.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "app rows": g.ref_app_1x.apply(lambda s: int(s.notna().sum()))})
    r72 = par["r72_shared_rows"]
    r186 = par["r186_r51"]
    worst = {c: v for c, v in r72["columns"].items()}
    r186txt = (json.dumps(r186) if not isinstance(r186, dict) else
               f"R186's R51 candidates (R198 `Engine.units('R51')`, R186's own candidate units before its walk, app-engine stores, {r186['span'][0]} - "
               f"{r186['span'][1]}): {r186['r186_candidates']}; found among this dataset's raw breaks (not on an expiry day) at the "
               f"same entry row: {r186['matched_er_shift_0']} (shifted by -1 / +1 / -5 / +5 rows: {r186['matched_er_shift_-1']} / "
               f"{r186['matched_er_shift_1']} / {r186['matched_er_shift_-5']} / {r186['matched_er_shift_5']}); strike equal to this "
               f"dataset's 1-ITM: {r186['strike_equal_itm1']}, to its ATM: {r186['strike_equal_atm']}. This dataset's raw breaks in "
               f"the span: {r186['mine_raw']} ({r186['mine_not_expiry']} not dropped as expiry-day breaks).")
    nftxt = ""
    if nf is not None:
        nftxt = "\n## New causal features (r51feat.py; all pass the scramble test)\n\n" + _tbl(
            nf[list(NF.NEW)].describe().T[["count", "mean", "50%", "min", "max"]].round(3).rename_axis("feature")) + "\n"
    txt = f"""# R200 R51 Donchian 20 dataset: data report

Built {meta['written'][:10]} by `r51data.py` (PREREG.md Amendment D). Dataset: `~/.cache/iraalgo/r200/r51_dataset.parquet`
(outside git), one row per raw R51 break with a tradable ATM option minute. Signal source: the index; only the option is
bought. No model was trained and no feature was compared with a label here. Sample sizes are row counts.

- R51's rule (the app's `DonchianArm`): the index's own 5-minute bar closes beyond the previous 20 bars' high (call) / low
  (put); entry at the bar's close, 09:20 - 15:10; never on the index's own expiry day. No breadth vote, no walk, no caps, no
  Supertrend, no R151 picker: every break bar is a row.
- Indices: all five (NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY, SENSEX), the app's `DonchianArm.UNDERLYINGS`.
- Raw breaks (Aug 2021 - 13 Nov 2026): {meta['candidates']}; kept {meta['kept']}; dropped {meta['dropped']}
  ({json.dumps(meta['dropped_by_reason'])}). `no_atm_strike` is mostly MIDCPNIFTY and SENSEX before their option files
  start in the old lake (as in R199's R72 data) and BANKNIFTY / FINNIFTY / MIDCPNIFTY days without a nearest-expiry table.
- Strikes: ATM at the signal minute (primary, as R199); the 1-ITM strike (the app's) in `*_itm1`.
- Exits: ret15 / 30 / 60 (exit-free), X1 / X4 (R29), `ref_own_*` = R51's own exits (-15% / +30% / 30 minutes) on R29's
  engine for every row (R29's square-off 15:20 / 15:05, not the app's 15:15), and `ref_app_*` = R198's APP engine for arm
  R51 (its V5 step lock L500) from 20 Nov 2024 only.

## Parity

- R199's R72 dataset (every R72 candidate is also a single-index Donchian break): {r72['r72_rows']} R72 rows;
  {r72['found_in_r51_candidates']} found among R51's raw breaks; {r72['matched']} matched to a kept R51 row, strike equal on
  {r72['strike_equal']}; the R72 rows not kept here were dropped as {json.dumps(r72['r51_dropped_as'])}. Largest
  |difference| on the matched rows, by column: {json.dumps({c: v['max_abs_diff'] for c, v in worst.items()})}; NaN mismatches:
  {json.dumps({c: v['nan_mismatch'] for c, v in worst.items()})}.
- {r186txt}

## Rows per year and index

{_tbl(t1)}

## Share missing per feature (kept rows)

{_tbl(miss)}

## Candidates dropped

{_tbl(t3)}

## Label base rates per year (kept rows)

{_tbl(br)}
{nftxt}
## Definitions

As R199's R72 dataset (research/hunt/r199_ml_signals/data/r72_report.md), with `f_breadth5` / `f_breadth15` = how many of
the five indices made a same-way Donchian-20 break in this 5-minute bar / the day's last three bars (the break itself
counts), and `ch_width` = the channel's width as % of the close (not a model input; `ch_atr` is).
"""
    (HERE / "data_report.md").write_text(txt)
    print("written", HERE / "data_report.md")


if __name__ == "__main__":
    main()
