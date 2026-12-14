"""R230 features (PREREG.md): every R229 priced LuxAlgo item at once, as one row per index per 5-minute decision bar.

For each decision row d (the last minute of a 5-minute bar, 09:30 - 14:30 decisions, R229's WIN) of each day and index:
- one feature per item k: side x exp(-age / 15), where side (+1 up / -1 down) and age (minutes) belong to item k's latest
  entry decided at or before d on the SAME day (0 if none yet today). Item entries come from R229's own causal functions
  (r229sig.STRATS) on the index, so a feature at d reads only minutes <= d;
- the time of day (d / 375) and the index (0 NIFTY / 1 SENSEX).
Labels (training only, never a feature): the index's return from the close of d to the close of d + h (h = 15 or 30
minutes; capped at row 359, the minute before the 15:15 square-off), 3 classes: up (> +x), down (< -x), flat, with
x = 0.07% (h 15) / 0.10% (h 30).

    python3 research/hunt/r230_lux_nn/r230feat.py build    # -> ~/.cache/iraalgo/r230/feat.npz (no option price read)

Signal source: the index. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (str(HUNT / "r229_luxalgo"), str(HUNT / "r220_online_backtest"), str(HUNT / "r218_small_account"), str(HUNT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r229sig as SG  # noqa: E402

OUT = Path("~/.cache/iraalgo/r230").expanduser()
UNDS = ("NIFTY", "SENSEX")
DEC_ROWS = np.arange(SG.WIN[0], SG.WIN[1] + 1, 5)          # 14, 19, ..., 314: 5-minute bar ends 09:29 .. 14:29
TAU = 15.0
HORIZONS = {15: 0.0007, 30: 0.0010}
LAST_LABEL_ROW = 359


def items() -> list:
    cat = json.loads((HUNT / "r229_luxalgo" / "catalog.json").read_text())["items"]
    return sorted(r["id"] for r in cat if r.get("priced"))


def item_params() -> dict:
    cat = json.loads((HUNT / "r229_luxalgo" / "catalog.json").read_text())["items"]
    return {r["id"]: r["params"] for r in cat if r.get("priced")}


def decay_feature(e, nd: int, dec_rows=DEC_ROWS) -> np.ndarray:
    """(nd, len(dec_rows)): side x exp(-age / TAU) of the latest entry at or before each decision row, same day; 0 if none."""
    out = np.zeros((nd, len(dec_rows)), np.float32)
    if len(e) == 0:
        return out
    i, t, s = np.asarray(e["i"]), np.asarray(e["t"]), np.asarray(e["side"])
    key = i.astype(np.int64) * 1000 + t
    o = np.argsort(key, kind="stable")
    key, i, t, s = key[o], i[o], t[o], s[o]
    for j, d in enumerate(dec_rows):
        q = np.arange(nd, dtype=np.int64) * 1000 + d
        k = np.searchsorted(key, q, side="right") - 1
        ok = (k >= 0) & (i[np.clip(k, 0, None)] == np.arange(nd))
        kk = k[ok]
        out[ok, j] = s[kk] * np.exp(-(d - t[kk]) / TAU)
    return out


def labels(C: np.ndarray, h: int, x: float, dec_rows=DEC_ROWS):
    """(nd, nr) class (+1 / 0 / -1; -9 where unknown) and the raw return, from the close of d to the last close at or
    before min(d + h, 359)."""
    nd = C.shape[0]
    y = np.full((nd, len(dec_rows)), -9, np.int8)
    r = np.full((nd, len(dec_rows)), np.nan, np.float32)
    for j, d in enumerate(dec_rows):
        e = min(d + h, LAST_LABEL_ROW)
        c0 = C[:, d]
        seg = C[:, d + 1:e + 1]
        last = np.full(nd, np.nan)
        for q in range(seg.shape[1] - 1, -1, -1):
            m = np.isnan(last) & np.isfinite(seg[:, q])
            last[m] = seg[m, q]
        ret = last / c0 - 1
        r[:, j] = ret
        ok = np.isfinite(ret)
        y[ok, j] = np.where(ret[ok] > x, 1, np.where(ret[ok] < -x, -1, 0))
    return y, r


def build_index(ctx, ids, params) -> np.ndarray:
    feats = []
    for lid in ids:
        with np.errstate(all="ignore"):
            e = SG.STRATS[lid](ctx, params[lid])
        feats.append(decay_feature(e, ctx.nd))
    return np.stack(feats, axis=-1)          # (nd, nr, n_items)


def build():
    import r229data as D
    SG.load_all()
    ids, params = items(), item_params()
    OUT.mkdir(parents=True, exist_ok=True)
    blob = {"items": np.array(ids), "dec_rows": DEC_ROWS}
    for u in UNDS:
        t0 = time.time()
        c = D.index_ctx(u)
        blob[f"X_{u}"] = build_index(c, ids, params)
        blob[f"days_{u}"] = c.days
        for h, x in HORIZONS.items():
            y, r = labels(c.C, h, x)
            blob[f"y{h}_{u}"], blob[f"r{h}_{u}"] = y, r
        print(u, blob[f"X_{u}"].shape, round(time.time() - t0), "s", flush=True)
    np.savez_compressed(OUT / "feat.npz", **blob)


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"]:
        build()
    else:
        sys.exit(__doc__)
