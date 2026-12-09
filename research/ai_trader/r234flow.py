"""R234 (PREREG_FLOW.md): delta, absorption and exhaustion proxies from the option chain's 1-minute volume, added to R230.

    python3 -I research/ai_trader/r234flow.py build    # -> ~/.cache/iraalgo/ai/grid/flow_<IDX>.npz, rows_flow.parquet
    python3 -I research/ai_trader/r234flow.py models   # -> results/flow_models.json

Proxy, not true order flow: the index has no volume and expired futures minutes are not in the lake, so a contract
minute's volume is signed by the tick rule on minute closes (R77 measured option volume against futures volume: rank
correlation 0.18-0.38). Signal source: the index state; the chain's volume is context. Plain-English, 9 Dec 2026.
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r230data as DA  # noqa: E402
import r230features as FE  # noqa: E402

N = DA.N
RES = HERE / "results"
OFFS = 2
FLOW_COLS = ("of_delta5", "of_delta15", "of_delta30", "of_cvd_day", "of_vol_z5", "of_absorb5", "of_absorb_lo",
             "of_absorb_hi", "of_exh15", "of_climax")


def flow_grid(und: str):
    days_all, parts = [], []
    for f in sorted(glob.glob(str(DA.LAKE / f"opt_{und}_WEEK_20*.parquet"))):
        o = pd.read_parquet(f, columns=["ts", "offset", "side", "close", "volume", "strike"])
        o["ts"] = pd.to_datetime(o.ts).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        o["side"] = o.side.astype(str)
        o = o.drop_duplicates(["ts", "side", "strike"], keep="last").sort_values(["side", "strike", "ts"])
        o["d"] = o.ts.dt.date
        prev = o.groupby(["side", "strike", "d"]).close.shift(1)          # the same contract's previous minute, same day
        o["sgn"] = np.sign((o.close - prev).fillna(0.0))
        o["vol"] = o.volume.clip(lower=0).astype(float)
        o = o[o.offset.abs() <= OFFS]
        o["sv"] = o.sgn * o.vol
        a = o.groupby(["ts", "side"]).agg(sv=("sv", "sum"), vol=("vol", "sum")).unstack("side").fillna(0.0)
        df = pd.DataFrame({"dC": a[("sv", "C")], "dP": a[("sv", "P")], "vol": a[("vol", "C")] + a[("vol", "P")]})
        df.index.name = "ts"
        days, gr = DA._grid_of(df.reset_index(), ["dC", "dP", "vol"])
        days_all.append(days)
        parts.append(gr)
        print(f"  {Path(f).name}: {len(days)}", flush=True)
    days = np.concatenate(days_all)
    out = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    keep = {}
    for i, d in enumerate(days):
        n = np.isfinite(out["vol"][i]).sum()
        if d not in keep or n > keep[d][1]:
            keep[d] = (i, n)
    idx = np.array([keep[d][0] for d in sorted(keep)])
    return days[idx], {k: v[idx] for k, v in out.items()}


def flow_features(fl: dict, ix: dict) -> dict:
    """fl: dC dP vol (N,); ix: high low close (N,). Entry m uses only minutes <= m."""
    net = np.nan_to_num(fl["dC"]) - np.nan_to_num(fl["dP"])
    vol = np.nan_to_num(fl["vol"])
    f = {}
    for k in (5, 15, 30):
        v = FE._rsum(vol, k)
        f[f"of_delta{k}"] = np.where(v > 0, FE._rsum(net, k) / np.where(v > 0, v, 1), np.nan)
    cv = np.cumsum(vol)
    f["of_cvd_day"] = np.where(cv > 0, np.cumsum(net) / np.where(cv > 0, cv, 1), np.nan)
    vol5 = FE._rsum(vol, 5)
    mins = np.arange(1, N + 1, dtype=float)
    mean5 = cv / mins * 5.0
    f["of_vol_z5"] = np.where(mean5 > 0, vol5 / np.where(mean5 > 0, mean5, 1), np.nan)
    h, l, c = ix["high"], ix["low"], FE._ffill(ix["close"])
    hh = np.where(np.isfinite(h), h, -np.inf)
    ll = np.where(np.isfinite(l), l, np.inf)
    rh = np.array([hh[max(0, m - 4):m + 1].max() for m in range(N)])
    rl = np.array([ll[max(0, m - 4):m + 1].min() for m in range(N)])
    rng5 = np.where(np.isfinite(rh) & np.isfinite(rl), rh - rl, np.nan)
    ok = np.isfinite(rng5).astype(float)
    mean_rng = np.cumsum(np.nan_to_num(rng5)) / np.maximum(np.cumsum(ok), 1)
    rel = rng5 / np.where(mean_rng > 0, mean_rng, np.nan)
    f["of_absorb5"] = f["of_vol_z5"] / np.where(rel > 0, rel, np.nan)
    hi = np.maximum.accumulate(hh)
    lo = np.minimum.accumulate(ll)
    pos = (c - lo) / np.where(hi > lo, hi - lo, np.nan)
    f["of_absorb_lo"] = np.where(pos <= 0.2, np.nan_to_num(f["of_absorb5"]), 0.0)
    f["of_absorb_hi"] = np.where(pos >= 0.8, np.nan_to_num(f["of_absorb5"]), 0.0)
    lc = np.log(c)
    r15 = lc - FE._lag(lc, 15)
    f["of_exh15"] = np.sign(r15) * (f["of_delta15"] - f["of_delta30"])
    newx = (hi > FE._lag(hi, 5)) | (lo < FE._lag(lo, 5))
    cmax = np.maximum.accumulate(vol5)
    f["of_climax"] = np.where(newx & (cmax > 0), vol5 / np.where(cmax > 0, cmax, 1), 0.0)
    return f


def build():
    R = pd.read_parquet(DA.C / "rows.parquet")
    parts = []
    for u in DA.UNDS:
        fd, fg = flow_grid(u)
        np.savez_compressed(DA.GRID / f"flow_{u}.npz", days=fd, **fg)
        G = dict(np.load(DA.GRID / f"{u}.npz"))
        gpos = {int(d): i for i, d in enumerate(G["days"])}
        fpos = {int(d): i for i, d in enumerate(fd)}
        sub = R[R.und == u][["day", "m"]]
        for d, g in sub.groupby("day"):
            if int(d) not in fpos:
                continue
            i, j = gpos[int(d)], fpos[int(d)]
            F = flow_features({k: fg[k][j] for k in ("dC", "dP", "vol")},
                              {k: G[k][i] for k in ("high", "low", "close")})
            ms = g.m.to_numpy()
            parts.append(pd.DataFrame({"und": u, "day": int(d), "m": ms, **{k: F[k][ms] for k in FLOW_COLS}}))
        print(u, "done", flush=True)
    Fl = pd.concat(parts, ignore_index=True)
    R2 = R.merge(Fl, on=["und", "day", "m"], how="left")
    R2.to_parquet(DA.C / "rows_flow.parquet")
    print(R2.shape, R2[list(FLOW_COLS)].notna().mean().round(3).to_dict())


def models():
    import r230models as MO
    MO.LABELS = ("y_dir15", "y_dir30", "y_dir60", "y_big30")
    R = pd.read_parquet(DA.C / "rows_flow.parquet")
    num = R.select_dtypes("number").columns
    R[num] = R[num].replace([np.inf, -np.inf], np.nan)
    R["und_id"] = R.und.map({u: i for i, u in enumerate(DA.UNDS)}).astype(float)
    R["bucket"] = (R.m // 30).astype(int)
    cols = MO.features(R) + ["und_id"]
    assert all(c in cols for c in FLOW_COLS)
    old_wf = json.load(open(RES / "models_wf.json"))["results"]
    old_h = json.load(open(RES / "models_holdout.json"))["results"]
    out = {}
    for Y in (2023, 2024, 2025, 2026):
        test = (R.year == Y).to_numpy()
        train = (R.day <= MO.HOLD_TRAIN_TO.toordinal()).to_numpy() if Y == 2026 else MO._train_mask(R, int(R.day[test].min()))
        res, _ = MO.run_split(R, cols, test, train, f"flow {Y}", ci=(Y == 2026))
        old = old_h if Y == 2026 else old_wf[str(Y)]
        for y in MO.LABELS:
            res[y]["lgb"]["r230_brier"] = old[y]["lgb"]["brier"]
            res[y]["lgb"]["r230_auc"] = old[y]["lgb"]["auc"]
            res[y]["lgb"]["better_than_r230"] = res[y]["lgb"]["brier"] < old[y]["lgb"]["brier"]
        out[str(Y)] = res
    imp = MO.importance(R, cols, (R.year <= 2025).to_numpy(), "y_dir30")
    json.dump(dict(results=out, importance_dir30=imp), open(RES / "flow_models.json", "w"), indent=1, default=float)
    for Y, r in out.items():
        for y in MO.LABELS:
            L = r[y]["lgb"]
            print(Y, y, "auc", L["auc"], "(r230", L["r230_auc"], ") bss_b0", L["bss_b0"], "bss_b1", L["bss_b1"],
                  "better", L["better_than_r230"], L.get("auc_ci95", ""))
    print("importance dir30", list(imp.items())[:10])


if __name__ == "__main__":
    {"build": build, "models": models}[sys.argv[1]]()
