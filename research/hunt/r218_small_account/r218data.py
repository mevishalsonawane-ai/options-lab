"""R218 data (PREREG.md): NIFTY and SENSEX index minutes and option minutes from the clean day stores, packed into flat
arrays ("cubes") outside git, plus family 5's existing R51 / R72 rows.

    python3 -I research/hunt/r218_small_account/r218data.py build main     # 21 Nov 2024 - 13 Nov 2026 (R186 stores)
    python3 -I research/hunt/r218_small_account/r218data.py build unseen   # 2 Aug 2021 - 19 Nov 2024 (R211 U stores)
    -> ~/.cache/iraalgo/r218/<window>_<UND>_*.npy

`Cube.load(window, und, lo, hi)` is the one loader: the search passes the search span only, and the unseen window can only be
opened once results/UNSEEN_READ exists. No outcome is computed here. Signal source: the index. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import json
import pickle
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HUNT / "r51"))
import r51data  # noqa: E402,F401  (the Day class, for the pickles)

C = Path("~/.cache/iraalgo").expanduser()
OUT = C / "r218"
STORES = {"main": C / "r186ext_nov/cache/r51/clean_post", "unseen": C / "r211/U/cache_unseen/r51/clean_post"}
UNDS = ("NIFTY", "SENSEX")
STEP = {"NIFTY": 50.0, "SENSEX": 100.0}
FLAG = HERE / "results" / "UNSEEN_READ"
N = 375
LOTS = {
    "NIFTY": [("2000-01-01", 75), ("2021-07-23", 50), ("2024-04-26", 25), ("2024-11-28", 75), ("2025-12-31", 65)],
    "SENSEX": [("2000-01-01", 10), ("2024-11-28", 20)],
}


def lot(und: str, d: date) -> float:
    q = None
    for s, v in LOTS[und]:
        if d >= date.fromisoformat(s):
            q = v
    return float(q)


# ------------------------------------------------------------------------------------------------ build
def build(window: str):
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {}
    for und in UNDS:
        with open(STORES[window] / f"day_{und}.pkl", "rb") as f:
            days = pickle.load(f)
        ds = sorted(days)
        nd = len(ds)
        idx = np.full((nd, 4, N), np.nan)
        exp = np.zeros(nd, bool)
        has_opt = np.zeros(nd, bool)
        keys, P = [], []
        for i, d in enumerate(ds):
            D = days[d]
            idx[i] = D.idx
            exp[i] = bool(D.expiry)
            if D.atm is not None and len(D.con):
                has_opt[i] = True
                for (s, k), a in sorted(D.con.items()):
                    keys.append((i, 0 if s == "C" else 1, float(k)))
                    P.append(np.asarray(a, np.float32))
        kk = np.array(keys, float)
        np.save(OUT / f"{window}_{und}_days.npy", np.array([d.toordinal() for d in ds], np.int64))
        np.save(OUT / f"{window}_{und}_idx.npy", idx)
        np.save(OUT / f"{window}_{und}_exp.npy", exp)
        np.save(OUT / f"{window}_{und}_hasopt.npy", has_opt)
        np.save(OUT / f"{window}_{und}_keys.npy", kk)
        np.save(OUT / f"{window}_{und}_P.npy", np.stack(P))
        opt_days = [d for d, h in zip(ds, has_opt) if h]
        meta[und] = dict(days=nd, first=str(ds[0]), last=str(ds[-1]), option_days=len(opt_days),
                         option_first=str(opt_days[0]), option_last=str(opt_days[-1]), expiry_days=int(exp.sum()),
                         contracts=len(P))
        print(window, und, meta[und], flush=True)
        del days, P
    (OUT / f"{window}_meta.json").write_text(json.dumps(meta, indent=1))
    build_rows(window)


def build_rows(window: str):
    """Family 5: R51 / R72's own NIFTY and SENSEX entries (und, day ordinal, side, fill row, own 1-ITM strike)."""
    out = []
    if window == "main":
        g = pd.read_parquet(C / "r209/G/trades.parquet")
        z = np.load(C / "r209/E/r51_paths.npz")
        assert (g.strike.values == z["strike"]).all() and (g.er.values == z["er"]).all()
        for u, s, k, e, dn in zip(g.und, g.side, z["strike"], z["er"], z["dn"]):
            out.append(("R51", u, int(dn) + 719163, s, int(e), float(k)))
        z = np.load(C / "r211/C/cands.npz")
        bi = np.asarray(json.loads((C / "r211/C/cands_meta.json").read_text())["base_idx"], int)
        for u, s, k, e, dn in zip(z["und"][bi], z["side"][bi], z["strike"][bi], z["er"][bi], z["dn"][bi]):
            out.append(("R72", str(u), int(dn) + 719163, str(s), int(e), float(k)))
    else:
        w = pd.read_parquet(C / "r210/walked_trades.parquet")
        for u, d, s, k, e in zip(w.und, w.day, w.side, w.strike_used, w.er):
            out.append(("R51", u, pd.Timestamp(d).date().toordinal(), s, int(e), float(k)))
        t = pd.read_parquet(C / "r211/U/unseen/trades.parquet")
        for u, s, k, e, dn in zip(t.und, t.side, t.strike, t.er, t.dn):
            out.append(("R72", u, int(dn) + 719163, s, int(e), float(k)))
    df = pd.DataFrame(out, columns=["sig", "und", "day", "side", "er", "strike"])
    df = df[df.und.isin(UNDS)].sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)
    df.to_parquet(OUT / f"{window}_rows.parquet", index=False)
    print(window, "family-5 rows", df.groupby(["sig", "und"]).size().to_dict(), flush=True)


# ------------------------------------------------------------------------------------------------ the loader
class Cube:
    """One index in one window, restricted to [lo, hi]: days (ordinals), idx (nd, 4, 375), exp, hasopt, and the option
    lookup path(i, side, strike) -> (5, 375) float64 or None. prev_hl[i] = (high, low) of the previous session in the
    store (NaN for the first)."""

    def __init__(self, window, und, lo: date, hi: date):
        if window == "unseen" and not FLAG.exists():
            raise PermissionError("the unseen window opens only after results/UNSEEN_READ (r218study.py final)")
        if window == "main" and hi > date(2026, 5, 15) and not FLAG.exists():
            raise PermissionError("the holdout (16 May - 13 Nov 2026) opens only after results/UNSEEN_READ")
        self.window, self.und = window, und
        days = np.load(OUT / f"{window}_{und}_days.npy")
        idx = np.load(OUT / f"{window}_{und}_idx.npy", mmap_mode="r")
        hl = np.full((len(days), 2), np.nan)
        hl[1:, 0] = np.nanmax(idx[:-1, 1], axis=1)
        hl[1:, 1] = np.nanmin(idx[:-1, 2], axis=1)
        keep = (days >= lo.toordinal()) & (days <= hi.toordinal())
        pos = np.flatnonzero(keep)
        self.days = days[pos]
        self.idx = np.ascontiguousarray(idx[pos])
        self.prev_hl = hl[pos]
        self.exp = np.load(OUT / f"{window}_{und}_exp.npy")[pos]
        self.hasopt = np.load(OUT / f"{window}_{und}_hasopt.npy")[pos]
        keys = np.load(OUT / f"{window}_{und}_keys.npy")
        self._P = np.load(OUT / f"{window}_{und}_P.npy", mmap_mode="r")
        remap = {int(p): j for j, p in enumerate(pos)}
        self.lookup = {}
        for r, (i, s, k) in enumerate(keys):
            j = remap.get(int(i))
            if j is not None:
                self.lookup[(j, int(s), float(k))] = r
        self.step = STEP[und]
        self.qty = np.array([lot(und, date.fromordinal(int(d))) for d in self.days])

    def path(self, i: int, side: int, strike: float):
        r = self.lookup.get((i, side, float(strike)))
        return None if r is None else np.asarray(self._P[r], np.float64)

    def day_index(self, ordinal: int):
        k = np.searchsorted(self.days, ordinal)
        return int(k) if k < len(self.days) and self.days[k] == ordinal else -1


def rows(window: str, lo: date, hi: date) -> pd.DataFrame:
    if window == "unseen" and not FLAG.exists():
        raise PermissionError("unseen rows open only after results/UNSEEN_READ")
    if window == "main" and hi > date(2026, 5, 15) and not FLAG.exists():
        raise PermissionError("the holdout rows open only after results/UNSEEN_READ")
    df = pd.read_parquet(OUT / f"{window}_rows.parquet")
    return df[(df.day >= lo.toordinal()) & (df.day <= hi.toordinal())].reset_index(drop=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"] and sys.argv[2] in STORES:
        build(sys.argv[2])
    else:
        sys.exit(__doc__)
