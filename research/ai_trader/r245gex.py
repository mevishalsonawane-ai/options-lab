"""R245 (PREREG_GEX.md): gamma exposure, OI walls, max pain and trend lines as inputs to the AI selector.

    python3 -I research/ai_trader/r245gex.py build    # -> ~/.cache/iraalgo/ai/gex_feats.parquet
    python3 -I research/ai_trader/r245gex.py run      # -> results/meta_gex.json

Chain inputs are one minute's snapshot of the nearest-expiry chain (ATM-10..+10) at the decision bar's last minute; the
trend-line inputs read bars up to the decision bar (prefix test in test_r230.py). Signal source: the index; the chain is
context. Paper research only. Plain-English notes, 10 Dec 2026.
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
import r235meta as ME  # noqa: E402
import r236ind as IN  # noqa: E402
import r237lib as LB  # noqa: E402

DA = ME.DA
RES = HERE / "results"
CHAIN_COLS = ("gex_net", "gex_size", "gex_flip_dist", "gex_atm_share", "call_wall_dist", "put_wall_dist", "call_wall_share",
              "put_wall_share", "wall_skew", "maxpain_dist")
TL_COLS = ("tl_sup_dist", "tl_res_dist", "tl_sup_slope", "tl_res_slope")
SIGNED = ("gex_net", "gex_flip_dist", "wall_skew", "maxpain_dist")
SW = 5


def chain_snapshot(S, K, oc, op, ivc, ivp, T) -> dict:
    """Vectorised over snapshots. S (n,), T (n,) years; K, oc, op, ivc, ivp (n, 21) by strike offset -10..+10 (NaN ok).
    Returns the CHAIN_COLS arrays."""
    n = len(S)
    oc, op = np.nan_to_num(oc), np.nan_to_num(op)
    atm = np.nanmean(np.stack([ivc[:, 10], ivp[:, 10]]), 0) if n else np.zeros(0)
    atm = np.where(np.isfinite(atm) & (atm > 0), atm, 15.0)

    def gamma(iv):
        sg = np.where(np.isfinite(iv) & (iv > 0), iv, atm[:, None]) / 100.0
        st = sg * np.sqrt(T)[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            d1 = (np.log(S[:, None] / K) + 0.5 * sg * sg * T[:, None]) / st
            g = np.exp(-0.5 * d1 * d1) / np.sqrt(2 * np.pi) / (S[:, None] * st)
        return np.nan_to_num(g)

    ec = gamma(ivc) * oc * (S ** 2)[:, None] / 100.0
    ep = gamma(ivp) * op * (S ** 2)[:, None] / 100.0
    tc, tp = ec.sum(1), ep.sum(1)
    tot = tc + tp
    out = {}
    with np.errstate(invalid="ignore", divide="ignore"):
        out["gex_net"] = np.where(tot > 0, (tc - tp) / tot, np.nan)
        out["gex_size"] = np.where((oc + op).sum(1) > 0, tot / (S * (oc + op).sum(1)), np.nan)
        out["gex_atm_share"] = np.where(tot > 0, (ec[:, 8:13].sum(1) + ep[:, 8:13].sum(1)) / tot, np.nan)
        cum = np.cumsum(ec - ep, 1)
        sign = np.sign(cum)
        chg = (sign[:, 1:] * sign[:, :-1]) < 0
        first = np.where(chg.any(1), chg.argmax(1) + 1, -1)
        kf = np.where(first >= 0, K[np.arange(n), np.maximum(first, 0)], np.nan)
        out["gex_flip_dist"] = (S - kf) / S * 100.0
        above, below = K >= S[:, None], K <= S[:, None]
        ocm, opm = np.where(above, oc, -1.0), np.where(below, op, -1.0)
        ci, pi = ocm.argmax(1), opm.argmax(1)
        okc, okp = ocm.max(1) > 0, opm.max(1) > 0
        out["call_wall_dist"] = np.where(okc, (K[np.arange(n), ci] - S) / S * 100.0, np.nan)
        out["put_wall_dist"] = np.where(okp, (S - K[np.arange(n), pi]) / S * 100.0, np.nan)
        out["call_wall_share"] = np.where(okc & (oc.sum(1) > 0), oc[np.arange(n), ci] / oc.sum(1), np.nan)
        out["put_wall_share"] = np.where(okp & (op.sum(1) > 0), op[np.arange(n), pi] / op.sum(1), np.nan)
        out["wall_skew"] = out["put_wall_dist"] - out["call_wall_dist"]
        Kf = np.where(np.isfinite(K), K, 0.0)
        pain = (oc[:, None, :] * np.maximum(Kf[:, :, None] - Kf[:, None, :], 0)).sum(2) + (op[:, None, :] * np.maximum(Kf[:, None, :] - Kf[:, :, None], 0)).sum(2)
        pain = np.where(np.isfinite(K), pain, np.inf)
        mp = K[np.arange(n), pain.argmin(1)]
        out["maxpain_dist"] = np.where((oc + op).sum(1) > 0, (S - mp) / S * 100.0, np.nan)
    return out


def chain_feats(und: str, dte: dict) -> pd.DataFrame:
    parts = []
    for f in sorted(glob.glob(str(DA.LAKE / f"opt_{und}_WEEK_20*.parquet"))):
        o = pd.read_parquet(f, columns=["ts", "offset", "side", "iv", "strike", "oi", "spot"])
        o["ts"] = pd.to_datetime(o.ts).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
        m = o.ts.dt.hour * 60 + o.ts.dt.minute - DA.OPEN_MIN
        o = o[(m >= 0) & (m < DA.N) & (m % 5 == 4) & (o.offset.abs() <= 10)].copy()
        o["side"] = o.side.astype(str)
        o = o.drop_duplicates(["ts", "side", "offset"], keep="last")
        ts = np.sort(o.ts.unique())
        pos = pd.Series(np.arange(len(ts)), index=ts)
        ti = pos.reindex(o.ts).to_numpy()
        oi_ = (o.offset.to_numpy() + 10).astype(int)
        A = {k: np.full((len(ts), 21), np.nan) for k in ("Kc", "Kp", "oc", "op", "ivc", "ivp")}
        S = np.full(len(ts), np.nan)
        c = (o.side == "C").to_numpy()
        for nm, col, mask in (("Kc", "strike", c), ("oc", "oi", c), ("ivc", "iv", c), ("Kp", "strike", ~c), ("op", "oi", ~c), ("ivp", "iv", ~c)):
            A[nm][ti[mask], oi_[mask]] = o[col].to_numpy(float)[mask]
        S[ti] = o.spot.to_numpy(float)
        K = np.where(np.isfinite(A["Kc"]), A["Kc"], A["Kp"])
        tsd = pd.DatetimeIndex(ts)
        day = np.array([t.toordinal() for t in tsd.date])
        mm = (tsd.hour * 60 + tsd.minute - DA.OPEN_MIN).to_numpy()
        d_ = np.array([dte.get((und, int(d)), 5.0) for d in day])
        T = np.maximum((np.clip(np.nan_to_num(d_, nan=5.0), 0, 30) + (DA.N - mm) / DA.N) / 252.0, 1.0 / (252 * DA.N))
        F = chain_snapshot(S, K, A["oc"], A["op"], A["ivc"], A["ivp"], T)
        parts.append(pd.DataFrame({"und": und, "day": day, "b": (mm - 4) // 5, **F}))
        print("  ", Path(f).name, len(ts), flush=True)
    return pd.concat(parts, ignore_index=True).drop_duplicates(["und", "day", "b"], keep="last")


def tl_feats(x: pd.DataFrame) -> dict:
    """Trend-line distances for one index's continuous 5-minute bars (R243's lines). Bar i reads bars <= i only."""
    h, l, c = (x[k].to_numpy(float) for k in ("h", "l", "c"))
    n = len(x)
    atr = pd.Series(h - l).rolling(75).mean().shift(1).to_numpy()
    F = {k: np.full(n, np.nan) for k in TL_COLS}
    sl, sh = [], []
    for i in range(n):
        j = i - 1 - SW
        if j - SW >= 0:
            if l[j] < l[j - SW:j].min() and l[j] <= l[j + 1:j + SW + 1].min():
                sl = (sl + [(j, l[j])])[-2:]
            if h[j] > h[j - SW:j].max() and h[j] >= h[j + 1:j + SW + 1].max():
                sh = (sh + [(j, h[j])])[-2:]
        a = atr[i]
        if not (a == a and a > 0):
            continue
        if len(sl) == 2 and sl[1][1] > sl[0][1]:
            s_ = (sl[1][1] - sl[0][1]) / (sl[1][0] - sl[0][0])
            F["tl_sup_dist"][i] = (c[i] - (sl[1][1] + s_ * (i - sl[1][0]))) / a
            F["tl_sup_slope"][i] = s_ / a
        if len(sh) == 2 and sh[1][1] < sh[0][1]:
            s_ = (sh[1][1] - sh[0][1]) / (sh[1][0] - sh[0][0])
            F["tl_res_dist"][i] = ((sh[1][1] + s_ * (i - sh[1][0])) - c[i]) / a
            F["tl_res_slope"][i] = s_ / a
    return F


def cmd_build():
    rows = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "dte"])
    dte = {(u, int(d)): float(v) for u, d, v in rows.groupby(["und", "day"]).dte.first().reset_index().itertuples(index=False)}
    paths = ME.AG.Paths()
    out = []
    for u in DA.UNDS:
        print(u, flush=True)
        ch = chain_feats(u, dte)
        x = ME.bars(paths.G[u])
        tl = pd.DataFrame({"und": u, "day": x.day, "b": x.b, **tl_feats(x)})
        out.append(tl.merge(ch, on=["und", "day", "b"], how="left"))
    f = pd.concat(out, ignore_index=True)
    f.to_parquet(DA.C / "gex_feats.parquet")
    print(f.shape, f[list(CHAIN_COLS + TL_COLS)].notna().mean().round(3).to_dict())


def cmd_run():
    import lightgbm as lgb
    import r230models as MO
    X, _, c237 = LB.build_X()
    X = X.merge(pd.read_parquet(DA.C / "gex_feats.parquet"), on=["und", "day", "b"], how="left")
    new = list(CHAIN_COLS + TL_COLS)
    for c in SIGNED:
        X[f"s_{c}"] = X.side * X[c]
        new.append(f"s_{c}")
    X["s_tl"] = X.side * (X.tl_res_dist.fillna(0) - X.tl_sup_dist.fillna(0))
    new.append("s_tl")
    cols = c237 + new
    out = ME.evaluate(X, cols, "meta_gex", "meta_gex_scored", strats=IN.ALL_STRATS)
    tr = X[X.year <= 2025]
    m = lgb.LGBMClassifier(**MO.LGB, importance_type="gain").fit(tr[cols].to_numpy(float), (tr.net2 > 0).astype(float).to_numpy())
    g = m.booster_.feature_importance("gain")
    imp = dict(sorted(zip(cols, g / g.sum()), key=lambda t: -t[1]))
    out["new_inputs_gain_share"] = round(float(sum(imp[c] for c in new)), 4)
    out["new_inputs_rank"] = {c: [list(imp).index(c) + 1, round(float(imp[c]), 4)] for c in new}
    out["top15_inputs"] = {k: round(float(v), 4) for k, v in list(imp.items())[:15]}
    json.dump(out, open(RES / "meta_gex.json", "w"), indent=1, default=float)
    print("new inputs gain share", out["new_inputs_gain_share"], out["new_inputs_rank"])
    print("top15", out["top15_inputs"])


if __name__ == "__main__":
    {"build": cmd_build, "run": cmd_run}[sys.argv[1]]()
