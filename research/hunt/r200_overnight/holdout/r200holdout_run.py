"""R200 holdout driver (PREREG.md "Locked holdout", "Finalists", "Holdout pass bar"): reads 1 Jan - 13 Nov 2026 ONCE for
the nine finalists fixed in r72/, liq/ and r51/finalists.json, through each arm's own recipe. Nothing is tuned or chosen
here: every model, label, input, grid, seed, cut and lot rule comes from the arm's recipe code.

    python3 r200holdout_run.py r72 | liq | r51      (one arm per call, run one after another)

Per finalist and slice (Jan - Oct 2026, 1 - 13 Nov 2026, the whole holdout): system and baseline net, the difference,
PF, max DD, the day-level t of the per-day differences, the AUC with a 95% day-cluster bootstrap, rows and days. The
baseline is every candidate of that slice with a net under the exit, at the system's average lots over those rows, same
exit (as each arm's recipe does for the whole window). The pass bar is read on the whole holdout only. The app's real
exit is reported as SECONDARY information, outside the pass bar, with the same scores and lots.

Each arm first runs a 2025 parity check of its recipe (history before 2025, scored on 2025) against the search's 2025
walk-forward numbers. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from argparse import Namespace  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OUT = HERE / "results.json"
WORK = HERE / "work"
H0, H1, NOV = pd.Timestamp("2026-01-01"), pd.Timestamp("2026-11-13"), pd.Timestamp("2026-11-01")
SLICES = {"jan_oct_2026": (H0, pd.Timestamp("2026-10-31")), "nov_1_13_2026": (NOV, H1), "total_2026": (H0, H1)}


def _imp(arm: str):
    p = str(BASE / arm)
    if p not in sys.path:
        sys.path.insert(0, p)


_imp("r72")
import r200run as _R72  # noqa: E402  (only for r199models, shared by all three arms)

M = _R72.M


def stats(day, net, lots, score=None, ylab=None) -> dict:
    """One finalist on one slice: sized vs every row at the same average lots (rows with a net), AUC on rows with a
    known label and score."""
    day = pd.to_datetime(pd.Series(day)).values
    net, lots = np.asarray(net, float), np.asarray(lots, float)
    out = {}
    for name, (a, b) in SLICES.items():
        m = (day >= np.datetime64(a)) & (day <= np.datetime64(b))
        ok = m & np.isfinite(net)
        r = dict(rows=int(ok.sum()), days=int(len(np.unique(day[ok]))))
        if ok.any():
            avg = float(lots[ok].mean())
            s, bs = net[ok] * lots[ok], net[ok] * avg
            ms, mb = M.money_stats(day[ok], s), M.money_stats(day[ok], bs)
            t = M.day_t(day[ok], s - bs)
            r.update(avg_lots=round(avg, 4), one_lot_or_less_share=round(float((lots[ok] < 2).mean()), 4),
                     sys_net=ms["net"], base_net=mb["net"], diff=round(float(s.sum() - bs.sum()), 2),
                     sys_pf=ms["pf"], base_pf=mb["pf"], sys_dd=ms["max_dd"], base_dd=mb["max_dd"],
                     sys_worst_month=ms["worst_month"], base_worst_month=mb["worst_month"],
                     day_t=t["t"], p_one_sided=t["p"])
        if score is not None and ylab is not None:
            sc, yl = np.asarray(score, float), np.asarray(ylab, float)
            k = m & np.isfinite(sc) & np.isfinite(yl)
            if k.sum() > 10 and 0 < yl[k].mean() < 1:
                bo = M.boot_auc(yl[k], sc[k], day[k], n=2000)
                r.update(auc=bo["auc"], auc_lo=bo["lo"], auc_hi=bo["hi"], auc_rows=bo["n"], auc_days=bo["days"])
        out[name] = r
    return out


def passes(tot: dict) -> dict:
    beat = bool(tot.get("rows") and tot["diff"] > 0)
    t_ok = bool((tot.get("day_t") or 0) >= 2.0)
    dd_ok = bool(tot.get("rows") and tot["sys_dd"] <= tot["base_dd"])
    return dict(beats_baseline=beat, day_t_ge_2=t_ok, dd_no_worse=dd_ok, result="PASS" if beat and t_ok and dd_ok else "FAIL")


def save(arm: str, res: dict):
    allr = json.loads(OUT.read_text()) if OUT.exists() else {}
    allr[arm] = res
    OUT.write_text(json.dumps(allr, indent=1, default=str))


# ------------------------------------------------------------------------------------------------ R72
def run_r72() -> dict:
    _imp("r72")
    import r200data as D
    import r200final as FIN
    import r200run as R
    t0 = time.time()
    fin = json.loads((BASE / "r72" / "finalists.json").read_text())["finalists"]
    R.all_specs()
    reg = pd.read_csv(BASE / "r72" / "registry.csv")
    res = dict(parity_2025={}, finalists={}, runtime_s={})
    # 2025 parity (r200verify's check, re-run here; it writes nothing in r72/)
    hist_all = D.load()
    for f in fin:
        vid = f["variant_id"]
        sid, use, _ = vid.split("|")
        sc = R.score_spec(hist_all, R.SPECS[sid])[2025]
        hist = hist_all[hist_all["day"] < pd.Timestamp("2025-01-01")]
        rows = hist_all[pd.to_datetime(hist_all["day"]).dt.year == 2025]
        s = FIN.score(hist, rows, vid, test_start="2025-01-01")
        res["parity_2025"][vid] = dict(
            max_abs_score_diff=float(np.nanmax(np.abs(s["score"].values - sc["te_score"]))),
            lots_equal=bool(np.array_equal(s["lots"].values, R.lots_for(use, R._rank_pct(sc["tr_score"], sc["te_score"])))))
        print("parity", vid, res["parity_2025"][vid], flush=True)
    res["runtime_s"]["parity"] = round(time.time() - t0, 1)
    # the 2026 rows (R199 R72 dataset), 1 Jan - 13 Nov 2026
    WORK.mkdir(parents=True, exist_ok=True)
    full = pd.read_parquet(D.DATASET)
    full["day"] = pd.to_datetime(full["day"])
    rows26 = full[(full["day"] >= H0) & (full["day"] <= H1)].reset_index(drop=True)
    rp = WORK / "r72_rows_2026.parquet"
    rows26.to_parquet(rp, index=False)
    for f in fin:
        t1 = time.time()
        vid = f["variant_id"]
        sid, use, ex = vid.split("|")
        o = WORK / f"r72_{sid}.json"
        FIN.main(Namespace(spec=vid, score_rows=str(rp), out=str(o), allow_holdout=True))   # the recipe, as written
        rec = json.loads(o.read_text())
        sc = pd.read_parquet(str(o).replace(".json", "") + "_scores.parquet")
        assert len(sc) == len(rows26) and (sc[["und", "side", "er"]].values == rows26[["und", "side", "er"]].values).all()
        auc_lab = str(reg.loc[reg.variant_id == vid, "auc_label"].iloc[0])
        ylab = R.label(rows26, auc_lab)
        prim = stats(rows26["day"], rows26[R.EXITS[ex]], sc["lots"], sc["score"], ylab)
        sec = stats(rows26["day"], rows26[R.EXITS["app"]], sc["lots"])
        # cross-check against the recipe's own whole-window numbers
        assert abs(rec["diff"] - prim["total_2026"]["diff"]) < 0.05, (rec["diff"], prim["total_2026"]["diff"])
        res["finalists"][vid] = dict(exit=ex, exit_column=R.EXITS[ex], auc_label=auc_lab, recipe_output=rec,
                                     primary=prim, pass_bar=passes(prim["total_2026"]),
                                     secondary_app_exit=dict(exit_column=R.EXITS["app"], **sec))
        res["runtime_s"][vid] = round(time.time() - t1, 1)
        print(vid, json.dumps(res["finalists"][vid]["pass_bar"]), json.dumps(prim["total_2026"], default=str), flush=True)
        save("r72", res)
    return res


# ------------------------------------------------------------------------------------------------ Liquidity
def run_liq() -> dict:
    _imp("liq")
    for k in ("r200run", "r200feat", "r200load"):          # the arms share module names: load Liquidity's own
        sys.modules.pop(k, None)
    os.chdir(BASE / "liq")
    import r200holdout as HO
    import r200run as R
    assert Path(R.__file__).parent.name == "liq"
    t0 = time.time()
    fin = json.loads((BASE / "liq" / "finalists.json").read_text())["finalists"]
    res = dict(parity_2025={}, finalists={}, runtime_s={})
    frame = HO.holdout_frame()                             # the recipe's own read of the data, to 13 Nov 2026
    res["runtime_s"]["frame"] = round(time.time() - t0, 1)
    reg = pd.read_csv(BASE / "liq" / "registry.csv")
    pre = frame[frame["day"] < H0].reset_index(drop=True)
    for f in fin:
        vid = f["variant_id"]
        p = HO.apply(vid, pre, window=(pd.Timestamp("2025-01-01"), pd.Timestamp("2025-12-31")))
        want = reg[(reg.variant_id == vid)].set_index("exit")["d2025"]
        res["parity_2025"][vid] = {e: dict(apply_2025=p[e]["diff"], registry_2025=float(want[e])) for e in p}
        print("parity", vid, res["parity_2025"][vid], flush=True)
    for f in fin:
        t1 = time.time()
        vid = f["variant_id"]
        rec = HO.apply(vid, frame)                         # the recipe, as written (whole holdout window)
        # the same lines as HO.apply, kept to get the per-row scores and lots for the slices and the AUC
        v = next(x for x in R.variants() if x["id"] == vid)
        df = frame[frame["day"] <= HO.HOLD[1]].reset_index(drop=True)
        days = df["day"].values.astype("datetime64[D]")
        tr = days < M.train_cutoff(np.unique(days), HO.HOLD[0])
        te = (days >= np.datetime64(HO.HOLD[0].date())) & (days <= np.datetime64(HO.HOLD[1].date()))
        feats = R.FSETS[v["feats"]] if isinstance(v["feats"], str) else v["feats"]
        X = R.matrix(df, feats)
        lab, binary = R.make_label(df, v["label"])
        trl = tr & np.isfinite(lab)
        fit = R.FIT[v["model"]](X[trl], lab[trl], df["day"].values[trl], binary=binary)
        cut = float(np.quantile(fit(X[trl]), 1.0 / 3.0))
        s_te = fit(X[te])
        lots = np.where(s_te < cut, 1.0, 2.0)
        d26 = df.loc[te].reset_index(drop=True)
        prim = stats(d26["day"], d26[R.EXIT_COLS["app29"]], lots, s_te, lab[te])
        sec = stats(d26["day"], d26[R.EXIT_COLS["app"]], lots)
        assert abs(rec["app29"]["diff"] - prim["total_2026"]["diff"]) < 0.05, (rec["app29"]["diff"], prim["total_2026"])
        res["finalists"][vid] = dict(exit="app29", exit_column=R.EXIT_COLS["app29"], auc_label=v["label"],
                                     train_rows=int(trl.sum()), cut=cut, recipe_output=rec, primary=prim,
                                     pass_bar=passes(prim["total_2026"]),
                                     secondary_app_exit=dict(exit_column=R.EXIT_COLS["app"], **sec))
        res["runtime_s"][vid] = round(time.time() - t1, 1)
        print(vid, json.dumps(res["finalists"][vid]["pass_bar"]), json.dumps(prim["total_2026"], default=str), flush=True)
        save("liq", res)
    return res


# ------------------------------------------------------------------------------------------------ R51
def run_r51() -> dict:
    _imp("r51")
    import r51search as S
    t0 = time.time()
    fin = json.loads((BASE / "r51" / "finalists.json").read_text())["finalists"]
    reg = pd.read_csv(BASE / "r51" / "registry.csv")
    res = dict(parity_2025={}, finalists={}, runtime_s={})
    df = S.load_full_for_holdout()
    raw_n = len(pd.read_parquet(S.DATASET, columns=["day"]))
    res["rows_full"], res["rows_raw"] = int(len(df)), int(raw_n)
    assert len(df) == raw_n, "the new-feature merge changed the row count"
    from datetime import date
    groups = {}
    for f in fin:
        groups.setdefault((f["model"], f["label"], f["features"]), []).append(f)
    # 2025 parity: the recipe pointed at 2025 (rows before 2026 only) against the registry's 2025 numbers
    pre = df[pd.to_datetime(df.day) < H0].reset_index(drop=True)
    for (model, lab, feats), fs in groups.items():
        r = S.holdout_score(pre, model, lab, feats, test_from=date(2025, 1, 1))
        net = pre[S.EXITS["own"]].astype(float).values
        for f in fs:
            lots = r["lots_size"] if f["use"] == "size" else r["lots_skip"]
            ok = np.isfinite(lots) & np.isfinite(net)
            d = float((net[ok] * lots[ok]).sum() - (net[ok] * lots[ok].mean()).sum())
            want = float(reg.loc[reg.variant_id == f["variant_id"], "d2025"].iloc[0])
            res["parity_2025"][f["variant_id"]] = dict(recipe_2025=round(d, 2), registry_2025=want)
            print("parity", f["variant_id"], res["parity_2025"][f["variant_id"]], flush=True)
    res["runtime_s"]["parity"] = round(time.time() - t0, 1)
    for (model, lab, feats), fs in groups.items():
        t1 = time.time()
        r = S.holdout_score(df, model, lab, feats)        # the recipe, as written: train < cutoff(2026-01-01), score 2026
        dd = pd.to_datetime(df.day)
        te = ((dd >= H0) & (dd <= H1)).values
        d26 = df.loc[te].reset_index(drop=True)
        ylab = np.where(S.label_ok(d26, lab), S.make_label(d26, lab), np.nan)
        for f in fs:
            lots = (r["lots_size"] if f["use"] == "size" else r["lots_skip"])[te]
            prim = stats(d26["day"], d26[f["exit_column"]], lots, r["scores"][te], ylab)
            sec = stats(d26["day"], d26[S.EXITS["app"]], lots)
            res["finalists"][f["variant_id"]] = dict(
                exit=f["exit"], exit_column=f["exit_column"], auc_label=lab, cut=r["cut"], train_rows=r["train_rows"],
                cutoff=r["cutoff"], primary=prim, pass_bar=passes(prim["total_2026"]),
                secondary_app_exit=dict(exit_column=S.EXITS["app"], **sec))
            print(f["variant_id"], json.dumps(res["finalists"][f["variant_id"]]["pass_bar"]),
                  json.dumps(prim["total_2026"], default=str), flush=True)
        res["runtime_s"]["+".join(f["variant_id"] for f in fs)] = round(time.time() - t1, 1)
        save("r51", res)
    return res


if __name__ == "__main__":
    arm = sys.argv[1]
    t = time.time()
    out = {"r72": run_r72, "liq": run_liq, "r51": run_r51}[arm]()
    out["runtime_s"]["arm_total"] = round(time.time() - t, 1)
    save(arm, out)
    print("done", arm, round(time.time() - t, 1), "s", flush=True)
