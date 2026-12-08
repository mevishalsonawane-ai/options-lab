"""R210 data (PREREG.md Amendment A1 - A2): R200's raw R51 breaks on the unseen years (2 Aug 2021 - 31 Oct 2024) with
Supertrend (10, 3) at the signal bar, the two gate features, and the 1-ITM option's minutes; plus the seen parity window
(20 Nov 2024 - 31 Mar 2025) for the path-source check, and the Supertrend parity against R186's own candidates.

    python3 -I research/hunt/r210_r51_unseen/r210data.py build    # -> ~/.cache/iraalgo/r210/rows.parquet + paths.npz

No outcome is computed here: only rows, features and option minutes. Everything is R200's code imported (r51data's
era loaders, r72data's index minutes, r196rules.bars5) and R73's supertrend_dir. R29's modules (sim, r29data) are
imported here, so R186's engine (whose module names clash) is never imported in this process.

Signal source: the index (each index's own 5-minute Donchian-20 break, Supertrend on the same bars); only the option is
bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
OUT = Path(os.environ.get("R210_OUT", "~/.cache/iraalgo/r210")).expanduser()
R200 = Path("~/.cache/iraalgo/r200").expanduser()
ROWS = OUT / "rows.parquet"
PATHS = OUT / "paths.npz"
META = OUT / "data_meta.json"

UNSEEN = (date(2021, 8, 1), date(2024, 10, 31))
PARITY = (date(2024, 11, 20), date(2025, 3, 31))       # seen (R209's training-only rows): the path-source check only
R186_SPAN = (date(2024, 11, 20), date(2026, 11, 13))
ST_N, ST_MULT = 10, 3.0                                 # DonchianArm.ST_ATR / ST_MULT (R73 T7)
KEY = ["und", "day", "er", "side"]


def window_of(d: date) -> str:
    if UNSEEN[0] <= d <= UNSEEN[1]:
        return "unseen"
    if PARITY[0] <= d <= PARITY[1]:
        return "parity"
    return ""


def st_keep(st_dir: int, side: str) -> bool:
    """R73 T7 / DonchianArm.supertrendAgrees: taken only when Supertrend points the break's way (0 = cannot be judged:
    not taken)."""
    return int(st_dir) == (1 if side == "C" else -1)


def listed_itm(op, d: int, side: str, atm: float, step: float):
    """Correction 1: the nearest listed strike at least one step in the money on day d (a call: the highest listed strike
    <= ATM - step; a put: the lowest >= ATM + step), from the day's table keys; None if there is none or no ATM."""
    if atm is None or not np.isfinite(atm):
        return None
    ks = listed(op, d, side)
    if side == "C":
        c = ks[ks <= atm - step + 1e-9]
        return float(c.max()) if len(c) else None
    c = ks[ks >= atm + step - 1e-9]
    return float(c.min()) if len(c) else None


_LISTED: dict = {}


def listed(op, d: int, side: str) -> np.ndarray:
    k = (id(op), d, side)
    if k not in _LISTED:
        if (id(op), "all") not in _LISTED:
            by = {}
            for (dd, ss, kk) in op.key:
                by.setdefault((dd, ss), []).append(kk)
            _LISTED[(id(op), "all")] = {a: np.array(sorted(b)) for a, b in by.items()}
        _LISTED[k] = _LISTED[(id(op), "all")].get((d, side), np.zeros(0))
    return _LISTED[k]


def supertrend_dir(h, l, c, n: int = ST_N, mult: float = ST_MULT) -> np.ndarray:
    sys.path.insert(0, str(HUNT / "r73"))
    import r73rules as P73
    return P73.supertrend_dir(np.asarray(h, float), np.asarray(l, float), np.asarray(c, float), n, mult)


def _r200():
    sys.path.insert(0, str(HUNT / "r200_overnight" / "r51"))
    import r51data as D
    D.R._paths()
    return D


def cmd_build():
    D = _r200()
    import r196rules as RB
    OUT.mkdir(parents=True, exist_ok=True)
    ds = pd.read_parquet(R200 / "r51_dataset.parquet")
    ds["day"] = pd.to_datetime(ds.day).dt.date
    nf = pd.read_parquet(R200 / "r51" / "newfeat.parquet")
    nf["day"] = pd.to_datetime(nf.day).dt.date
    ds = ds.merge(nf[KEY + ["nifty_ret15"]], on=KEY, how="left")
    ds["window"] = [window_of(d) for d in ds.day]
    # Supertrend on every index's continuous 5-minute bars (the series R200's bar_i indexes)
    st_of = {}
    for u in D.UNDS:
        mins = D.R.index_minutes_all(u)
        Db, Bb, Ob, Hb, Lb, Cb = RB.bars5(*mins)
        st = supertrend_dir(Hb, Lb, Cb)
        sub = ds[ds.und == u]
        bi = sub.bar_i.values.astype(np.int64)
        assert (Db[bi] == np.array([d.toordinal() for d in sub.day])).all(), u
        assert (5 * (Bb[bi] + 1) == sub.er.values).all(), u
        for ix, v in zip(sub.index, st[bi]):
            st_of[ix] = int(v)
        print(u, "bars", len(Db), "rows", len(sub), flush=True)
    ds["st"] = pd.Series(st_of)
    ds["st_ok"] = [st_keep(a, s) for a, s in zip(ds.st, ds.side)]
    par = st_parity(ds)
    rows = ds[ds.window != ""].copy().reset_index(drop=True)
    # the 1-ITM option minutes (R200's era tables), float32 as stored
    P = np.full((len(rows), 5, D.N), np.nan, np.float32)
    has = np.zeros(len(rows), bool)
    fb = np.zeros(len(rows), bool)
    kk = np.full(len(rows), np.nan)
    for u in D.UNDS:
        idx = np.flatnonzero(rows.und.values == u)
        if not len(idx):
            continue
        opts = D.load_opts(u)
        for i in idx:
            r = rows.iloc[i]
            d = r.day.toordinal()
            op = opts[D.R.src_of(d)]
            if op is None:
                continue
            k = r.strike_itm1
            p = op.path(d, r.side, float(k)) if k is not None and np.isfinite(k) else None
            if p is None:                                   # Correction 1: a wider listed strike gap that day
                k = listed_itm(op, d, r.side, r.strike, D.STEP[u])
                p = op.path(d, r.side, k) if k is not None else None
                fb[i] = p is not None
            if p is not None:
                P[i] = p
                has[i] = True
                kk[i] = float(k)
        del opts
        print(u, "paths", int(has[idx].sum()), "of", len(idx), flush=True)
    rows["has_path"] = has
    rows["itm_fallback"] = fb
    rows["strike_used"] = kk
    keep_cols = KEY + ["t", "s", "bar_i", "strike", "strike_itm1", "strike_used", "itm_fallback", "qty", "source", "window", "st", "st_ok", "f_breadth15",
                       "nifty_ret15", "has_path", "ref_app_1x_itm1", "ref_app_2x_itm1", "app_cover_itm1"]
    rows["s"] = np.where(rows.side == "C", 1, -1)
    rows[keep_cols].to_parquet(ROWS, index=False)
    np.savez_compressed(PATHS, P=P)
    meta = dict(written=datetime.now(timezone.utc).isoformat(), rows=len(rows),
                by_window=rows.window.value_counts().to_dict(),
                unseen_rows=int((rows.window == "unseen").sum()),
                unseen_st_kept=int(((rows.window == "unseen") & rows.st_ok).sum()),
                unseen_st_zero=int(((rows.window == "unseen") & (rows.st == 0)).sum()),
                unseen_no_path=int(((rows.window == "unseen") & ~rows.has_path).sum()),
                unseen_itm_fallback=rows[(rows.window == "unseen") & rows.itm_fallback].groupby("und").size().to_dict(),
                supertrend_parity=par)
    META.write_text(json.dumps(meta, indent=1, default=str))
    print(json.dumps(meta, indent=1, default=str), flush=True)


def st_parity(ds: pd.DataFrame) -> dict:
    """On R186's span: my Supertrend-kept R200 rows against R186's own Supertrend-kept R51 candidates (before its walk)."""
    p = R200 / "r186_r51_cands.parquet"
    if not p.exists():
        return {"available": False}
    a = pd.read_parquet(p)
    a["day"] = pd.to_datetime(a.day).dt.date
    a = a.drop_duplicates(KEY)
    lo, hi = a.day.min(), a.day.max()
    mine = ds[(ds.day >= lo) & (ds.day <= hi)]
    j = mine.merge(a[KEY].assign(r186=True), on=KEY, how="left")
    j["r186"] = j.r186.fillna(False).astype(bool)
    both = int((j.st_ok & j.r186).sum())
    return dict(available=True, span=[str(lo), str(hi)], r200_rows=int(len(j)), r186_cands=int(len(a)),
                r186_in_r200_rows=int(j.r186.sum()), mine_kept=int(j.st_ok.sum()), both=both,
                recall_of_r186=round(both / max(int(j.r186.sum()), 1), 4),
                precision_vs_r186=round(both / max(int(j.st_ok.sum()), 1), 4))


def load(window: str | None = None, with_paths: bool = False):
    """The cached rows (and paths as float64) of one window ('unseen' / 'parity') or all."""
    df = pd.read_parquet(ROWS)
    df["day"] = pd.to_datetime(df.day).dt.date
    m = np.ones(len(df), bool) if window is None else (df.window.values == window)
    out = df[m].reset_index(drop=True)
    if not with_paths:
        return out
    P = np.load(PATHS)["P"][m].astype(np.float64)
    return out, P


if __name__ == "__main__":
    {"build": cmd_build}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
