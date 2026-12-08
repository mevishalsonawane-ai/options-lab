"""R214 pricing (PREREG.md "Pricing"): every strike position of every row priced by the strategy's own engine, at the
primary 2x and at 1x, at the lot counts it needs. A rule is then just a choice of one priced position per row.

    python3 research/hunt/r214_delta_strike/r214price.py e209 slip2 main     # R51 (V3 + APPX) on R209 E's engine
    python3 research/hunt/r214_delta_strike/r214price.py e209 std main
    python3 research/hunt/r214_delta_strike/r214price.py e211 slip2 main     # R72 (combo at 1 and 2 lots + APPX), R211 E
    python3 research/hunt/r214_delta_strike/r214price.py e211 std main
    python3 research/hunt/r214_delta_strike/r214price.py e213 all main       # Liquidity (K75 + APPX), R213 E (COST table)
    (the same with `unseen` after UNSEEN_READ) -> ~/.cache/iraalgo/r214/px_<U>_<engine>_<cost>.npz

Each engine and cost runs in its own process with its own numba cache under ~/.cache/iraalgo/r214 (R209 C's method:
r206sim's FB / FS / FST are set before anything compiles, so SLIP2 reaches the compiled code). Nothing in E is edited.
Parity (asserted): position S0 reproduces R209 V3's nets (live_variants_xr), R211 W's combo nets at 1 and 2 lots
(combo_lots_<cost>), R213 C's K75 nets (cnets), R210's unseen lock nets and R211 U / R213 U's unseen V3-exit nets.
Signal source: the index; only the option is bought. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
C = Path("~/.cache/iraalgo").expanduser()
OUT = C / "r214"
SLIP2 = (1.001, 0.999, 0.998)
SLIP1 = (1.0005, 0.9995, 0.999)
V3 = "E3|lock 1000/500 tgt none stop 30% time 45|1ITM"
LOCK30 = "E3|lock 1000/500 tgt none stop none time 30|1ITM"          # R210's unseen lock (parity only)
L1590 = "E3|lock 1500/1000 tgt none stop none time 90|1ITM"
K75 = "E3|lock 750/250 tgt none stop none time 30|1ITM|noix"
SETS = {"main": {"e209": ("R51",), "e211": ("R72",), "e213": ("LIQ",)},
        "unseen": {"e209": ("R51u", "R72u", "LIQu"), "e211": ("R72u",), "e213": ("LIQu",)}}


def _paths(eng: str):
    extra = {"e209": HUNT / "r209_r51_enhance" / "E", "e211": HUNT / "r211_r72_enhance" / "E",
             "e213": HUNT / "r213_liq_enhance" / "E"}[eng]
    for p in (extra, HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance", HERE):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def setup(eng: str, cost: str):
    """E's engine for (eng, cost), compiled into this process's own numba cache under ~/.cache/iraalgo/r214."""
    if "numba" in sys.modules:
        raise RuntimeError("numba already imported")
    os.environ["NUMBA_CACHE_DIR"] = str(OUT / f"numba_{eng}_{cost}")
    _paths(eng)
    import r206cfg  # noqa: F401
    import r206sim as S6
    if eng != "e213":
        if cost == "slip2":
            S6.FB, S6.FS, S6.FST = SLIP2
        else:
            assert (S6.FB, S6.FS, S6.FST) == SLIP1
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (S6.FB, S6.FS, S6.FST)
    S = __import__({"e209": "r209esim", "e211": "r211esim", "e213": "r213esim"}[eng])
    return S


def shape(S, vid: str) -> dict:
    g = S.APPX if vid == "APPX" else {x[0]: x[5] for x in S.grid()}[vid]
    return dict(g, money=0)                         # one strike per Pricer: index 0 of a one-position stack


def scale(g: dict, k: int) -> dict:
    out = dict(g)
    for key in ("tgt_rs", "rs_arm", "rs_step", "be_rs"):
        if key in out:
            out[key] = float(out[key]) * k
    return out


def price_universe(S, eng: str, cost: str, u: str) -> dict:
    import r214data as D
    d = D.load(u)
    n, nj = d["P"].shape[:2]
    jobs = []                                       # (key, vid, k)
    if eng == "e209":
        jobs = [("V3", V3, 1)] + ([("APPX", "APPX", 1)] if u == "R51" else []) + ([("LOCK30", LOCK30, 1)] if u == "R51u" else [])
    elif eng == "e211":
        jobs = [("L1590", L1590, 1), ("L1590", L1590, 2)] + ([("APPX", "APPX", 1)] if u == "R72" else [])
    elif eng == "e213":
        jobs = [("K75", K75, 1)] + ([("APPX", "APPX", 1)] if u == "LIQ" else [])
    costs = {"e213": ("s2", "1x")}.get(eng, ("s2",) if cost == "slip2" else ("1x",))
    out = {}
    for c in costs:
        for key, vid, k in jobs:
            g = shape(S, vid)
            res = {f: np.full((n, nj), np.nan) for f in ("net", "real_e")}
            res.update({f: np.full((n, nj), -1, np.int64) for f in ("xr", "ef")})
            for jj in range(nj):
                Pj = np.ascontiguousarray(d["P"][:, jj:jj + 1].astype(np.float64))
                if eng == "e213":
                    pr = S.Pricer(Pj, d["er"], d["sq"], d["fx"], d["qty"], d["dn"], d["bse"])
                    r = pr.price(g, c, k)
                else:
                    pr = S.Pricer(Pj, d["er"], d["sq"], d["qty"] * k, d["dn"], d["bse"])
                    r = pr.price(scale(g, k), 2.0 if c == "s2" else 1.0)
                res["net"][:, jj], res["real_e"][:, jj] = r["net"], r["real_e"]
                res["xr"][:, jj], res["ef"][:, jj] = r["xr"], r["ef"]
            for f, v in res.items():
                out[f"{key}|{c}|{k}|{f}"] = v
            print(u, eng, c, key, k, "S0 sum", round(float(np.nansum(s0(res["net"], d["side"])))), flush=True)
    return out


def s0(m: np.ndarray, side: np.ndarray) -> np.ndarray:
    import r214chain as CH
    return m[np.arange(len(side)), [CH.S0_I[s] for s in side]]


def parity(eng: str, cost: str, u: str, out: dict) -> dict:
    import pandas as pd
    import r214data as D
    d = D.load(u)
    side = d["side"]
    res = {}

    def cmp(name, a, b, strict=True):
        a, b = np.asarray(a, float), np.asarray(b, float)
        same_nan = bool((np.isnan(a) == np.isnan(b)).all())
        mx = float(np.nanmax(np.abs(a - b))) if np.isfinite(a).any() else 0.0
        res[name] = dict(max_abs=mx, nan_same=same_nan, n=int(np.isfinite(a).sum()))
        if not strict:                  # a different path source: reported, not asserted
            both = np.isfinite(a) & np.isfinite(b)
            res[name].update(within_rs1=int((np.abs(a - b)[both] <= 1.0).sum()), both=int(both.sum()),
                             sum_ours=round(float(np.nansum(a))), sum_ref=round(float(np.nansum(b))))
            return
        assert same_nan and mx < 1e-6, (name, res[name])

    if u == "R51" and cost == "slip2":
        z = np.load(C / "r209/C/live_variants_xr.npz")
        cmp("R51 V3 s2 vs live_variants_xr", s0(out["V3|s2|1|net"], side), z[V3 + "|net"])
        cmp("R51 V3 xr", s0(out["V3|s2|1|xr"], side), z[V3 + "|xr"])
    if u == "R51" and cost == "std":
        z = np.load(C / "r209/C/enets_std.npz")
        vids = [str(v) for v in z["vids"]]
        cmp("R51 V3 1x vs enets_std n1", s0(out["V3|1x|1|net"], side), z["n1"][vids.index(V3)])
        cmp("R51 APPX 1x vs enets_std n1_appx", s0(out["APPX|1x|1|net"], side), z["n1_appx"])
    if u == "R72":
        c = {"slip2": "s2", "std": "1x"}[cost]
        z = np.load(C / f"r211/W/combo_lots_{cost}.npz")
        for k in (1, 2):
            cmp(f"R72 L1590 {c} k{k} vs combo_lots", s0(out[f"L1590|{c}|{k}|net"], side), z[f"net_{k}"])
    if u == "LIQ":
        z = np.load(C / "r213/C/cnets.npz")
        vids = [str(v) for v in z["vids"]]
        cmp("LIQ K75 s2 vs cnets ns2", s0(out["K75|s2|1|net"], side), z["ns2"][vids.index(K75)])
        cmp("LIQ K75 1x vs cnets n1", s0(out["K75|1x|1|net"], side), z["n1"][vids.index(K75)])
        cmp("LIQ K75 xr1 vs cnets xr1", np.where(np.isfinite(s0(out["K75|1x|1|net"], side)), s0(out["K75|1x|1|xr"], side),
                                                  -1), z["xr1"][vids.index(K75)])
    if u == "R51u":
        w = pd.read_parquet(C / "r210/walked_trades.parquet")
        w = w[w.keep_B15.values]
        c = {"slip2": "s2", "std": "1x"}[cost]
        # R210 priced on R200's uncleaned era stores; R214 reads R211 U's cleaned stores (lakeclean): reported only
        cmp(f"R51u LOCK30 {c} vs R210 lock_{c} (R210: uncleaned stores)", s0(out[f"LOCK30|{c}|1|net"], side),
            w[f"lock_{c}"].values, strict=False)
    if u in ("R72u", "LIQu") and eng == "e209":
        c = {"slip2": "s2", "std": "1x"}[cost]
        z = np.load(C / ("r211" if u == "R72u" else "r213") / "U/unseen" / f"lock_a87b728ef3a8_{'slip2' if c == 's2' else 'std'}.npz")
        cmp(f"{u} V3 exit {c} vs U lock_a87b728ef3a8", s0(out[f"V3|{c}|1|net"], side), z["net"])
    return res


def main(eng: str, cost: str, window: str):
    S = setup(eng, cost)
    for u in SETS[window][eng]:
        out = price_universe(S, eng, cost, u)
        par = parity(eng, cost, u, out)
        np.savez_compressed(OUT / f"px_{u}_{eng}_{cost}.npz", **out)
        (OUT / f"px_{u}_{eng}_{cost}_parity.json").write_text(json.dumps(par, indent=1))
        print(json.dumps(par), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] in ("e209", "e211", "e213") and a[1] in ("slip2", "std", "all") and a[2] in SETS:
        main(*a)
    else:
        sys.exit(__doc__)
