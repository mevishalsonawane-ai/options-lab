"""R210 pricing (PREREG.md Amendment A5 - A7): the baseline exit on R186's engine and the leads' rupee lock on R207's
engine, at 1x and the primary 2x (SLIP2), for every Supertrend-kept row with a 1-ITM path.

    python3 research/hunt/r210_r51_unseen/r210price.py parity            # R186 env: engine parity on R209 E's paths,
                                                                          # and the path-source check on the seen window
    python3 research/hunt/r210_r51_unseen/r210price.py app unseen         # R186 env (needs results/UNSEEN_READ)
    python3 research/hunt/r210_r51_unseen/r210price.py lock std unseen    # R207 / R209 E's engine, 1x (own numba cache)
    python3 research/hunt/r210_r51_unseen/r210price.py lock slip2 unseen  # the same at SLIP2 (patched before compiling)

Every command runs in its own process: R186's modules (hunt/r51/engine.py, ...) and R207's (r206sim, r207sim) are never
mixed, and SLIP2 reaches R207's numba functions only if set before they compile (R209 C's method). Output in
~/.cache/iraalgo/r210 (outside git). Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HERE))
import r210data as RD  # noqa: E402  (pandas only)

OUT = RD.OUT
FLAG = HERE / "results" / "UNSEEN_READ"
SQ = 360                                   # the app's 15:15 square-off (R51 never trades on its expiry day)
R186_ENV = dict(IRAALGO_LAKE="~/.cache/iraalgo/r186ext_nov/lake_joined", IRAALGO_CACHE="~/.cache/iraalgo/r186ext_nov/cache",
                R51_CLEAN="1", R176_POST="1")
SLIP1 = (1.0005, 0.9995, 0.999, 1.0)
SLIP2 = (1.001, 0.999, 0.998, 2.0)
LOCK_VID = "E3|lock 1000/500 tgt none stop none time 30|1ITM"
R209 = HUNT / "r209_r51_enhance"


def need_flag(window: str):
    if window == "unseen" and not FLAG.exists():
        raise PermissionError("write results/UNSEEN_READ first: the unseen years are read once (Amendment A8)")


# ================================================================================================ R186: the app's exit
def r186():
    """Import R186's engine as R209 G / E did (environment first). Returns the modules."""
    for k, v in R186_ENV.items():
        os.environ[k] = str(Path(v).expanduser()) if v.startswith("~") else v
    for p in (HUNT / "r195_pr19_forward", HUNT / "r186_fixed_profit"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r186study as Z  # noqa: F401  (puts R176 / R152 / R106 / R101 / R51 on the path)
    import r186engine as RE
    import engine as E
    import r51cfg as K51
    import r106engine as X
    import r64engine as G
    assert tuple(E.SLIP1) == SLIP1 and tuple(E.SLIP2) == SLIP2
    return dict(Z=Z, RE=RE, E=E, K51=K51, X=X, G=G)


def app_exits(M, literal: bool = False):
    """The app's R51 exit (R186's XL: -15%, the L25 ladder, 30 minutes, 15:15) or the PREREG-literal shape (no ladder)."""
    ex = M["Z"].S6.exits("R51")
    if literal:
        from dataclasses import replace
        ex = replace(ex, steps=())
    return ex


def price_app(M, C, er: int, sq: int, qty: float, und: str, day: date, side: str, literal: bool = False):
    """One trade under the app's exit as r186engine.price prices it with lock='L500' and the V4 breakeven at +10% (no
    target, no index lock, no cap), at the SLIP currently in R51's engine.SLIP (the caller sets it). literal=True: the
    PREREG's words (-15% / +30% limit target on the raw fill / 30 min + BE10 + L500, no ladder). Returns a dict or None."""
    RE, E, X, G, K51 = M["RE"], M["E"], M["X"], M["G"], M["K51"]
    ex = app_exits(M, literal)
    ch = lambda a, b: float(E.charges(und, np.array([a]), np.array([b]), qty, day)[0])  # noqa: E731
    raw, real, ef, tks = X.entry_info(C, er, sq, qty)
    if ef < 0:
        return None
    hseg = C[1][ef:sq]
    hmax = float(np.nanmax(hseg)) if np.isfinite(hseg).any() else 0.0
    be_ = real + ch(real, real) / qty if G.needs_be(ex) else 0.0
    s0 = X.stop_price(real, qty, 0.0, ch, tks, E.SLIP[2], E.SLIP[3])
    lkt, lkk = RE.BE_X * raw * qty * (1 - 1e-12), (s0 - raw) * qty
    rt, rl = RE.lock_levels("L500", real, qty, 1, ch, tks, hmax)
    tgt = raw * 1.30 if literal else -1.0
    a, b, rE, rX, r0, r1, r, pk = RE.simulate(C, int(er), int(sq), -1, ex.stop, lkt, lkk, ex.lock_trail, ex.steps_arr(),
                                              ex.tmax, ex.need, ex.close_stop, K51.TICK, qty, be_, tgt, rt, rl, RE.NONE,
                                              np.nan, -1.0, 1.0 if side == "C" else -1.0, *E.SLIP, -1.0)
    if r == E.R_NOFILL:
        return None
    return dict(net=float((rX - rE) * qty - ch(rE, rX)), ef=int(r0), xr=int(r1), why=RE.REASONS[int(r)], rE=float(rE),
                rX=float(rX))


def at_slip(M, slip, fn):
    E = M["E"]
    E.SLIP = tuple(slip)
    try:
        return fn()
    finally:
        E.SLIP = tuple(E.SLIP1)


def cmd_parity():
    """(a) R209 E's cached R186-store paths of R202's 3,014 trades: my pricer vs R202's 1x and R209 G's SLIP2 nets. (b) the
    seen window's rows on R200's R29-table paths vs R200's ref_app_1x_itm1 (R186's engine on R186's stores)."""
    M = r186()
    z = np.load(Path("~/.cache/iraalgo/r209/E/r51_paths.npz").expanduser())
    g = pd.read_parquet(Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser())
    assert len(g) == len(z["net1"]) and (np.abs(g.net.values - z["net1"]) < 1e-6).all()
    P = z["P"][:, 1].astype(np.float64)
    out = {}
    n1, n2 = [], []
    for i in range(len(g)):
        und, side, d = g.und.iloc[i], g.side.iloc[i], date.fromisoformat(str(g.day.iloc[i])[:10])
        qty = float(z["qty"][i])
        a = at_slip(M, SLIP1, lambda: price_app(M, P[i], int(z["er_sig"][i]), int(z["sq"][i]), qty, und, d, side))
        b = at_slip(M, SLIP2, lambda: price_app(M, P[i], int(z["er_sig"][i]), int(z["sq"][i]), qty, und, d, side))
        n1.append(np.nan if a is None else a["net"])
        n2.append(np.nan if b is None else b["net"])
    n1, n2 = np.array(n1), np.array(n2)
    d1, d2 = np.abs(n1 - z["net1"]), np.abs(n2 - g.net2.values)
    out["r202_engine"] = dict(trades=int(len(g)), x1_within_1=int((d1 < 1).sum()), x1_max_abs=float(np.nanmax(d1)),
                              slip2_within_1=int((d2 < 1).sum()), slip2_max_abs=float(np.nanmax(d2)),
                              x1_sum_mine=round(float(np.nansum(n1))), x1_sum_r202=round(float(z["net1"].sum())),
                              slip2_sum_mine=round(float(np.nansum(n2))), slip2_sum_g=round(float(g.net2.sum())))
    print(out, flush=True)
    rows, Pp = RD.load("parity", with_paths=True)
    k51 = np.array([M["K51"].lot(u, d) for u, d in zip(rows.und, rows.day)], float)
    out["parity_window_lots_equal"] = bool((k51 == rows.qty.values).all())
    mine = []
    for i, r in rows.iterrows():
        x = at_slip(M, SLIP1, lambda: price_app(M, Pp[i], int(r.er), SQ, float(r.qty), r.und, r.day, r.side)) \
            if r.has_path else None
        mine.append(np.nan if x is None else x["net"])
    rows["mine"] = mine
    j = rows[(rows.app_cover_itm1 == "ok") & rows.mine.notna() & ~rows.itm_fallback]
    gap = (j.mine - j.ref_app_1x_itm1).abs()
    out["path_source_seen_window"] = dict(
        window=f"{RD.PARITY[0]} .. {RD.PARITY[1]}", rows=int(len(rows)), compared=int(len(j)),
        within_1=round(float((gap < 1).mean()), 4), within_50=round(float((gap < 50).mean()), 4),
        mean_abs_gap=round(float(gap.mean()), 1), sum_mine=round(float(j.mine.sum())),
        sum_r186_stores=round(float(j.ref_app_1x_itm1.sum())),
        same_sign=round(float((np.sign(j.mine) == np.sign(j.ref_app_1x_itm1)).mean()), 4),
        note="every raw break of the window priced alone (no walk), 1x; differences come from the path source only")
    (OUT / "parity.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1), flush=True)


def cmd_app(window: str):
    need_flag(window)
    M = r186()
    rows, P = RD.load(window, with_paths=True)
    k51 = np.array([M["K51"].lot(u, d) for u, d in zip(rows.und, rows.day)], float)
    lots_mismatch = int((k51 != rows.qty.values).sum())
    rec = []
    for i, r in rows.iterrows():
        x = dict(i=i)
        if r.st_ok and r.has_path:
            for lit, nm in ((False, "app"), (True, "lit")):
                for slip, c in ((SLIP1, "1"), (SLIP2, "2")):
                    p = at_slip(M, slip, lambda: price_app(M, P[i], int(r.er), SQ, float(k51[i]), r.und, r.day, r.side,
                                                           lit))
                    x[f"{nm}{c}"] = np.nan if p is None else p["net"]
                    if p is not None:
                        x[f"{nm}{c}_xr"], x[f"{nm}{c}_why"] = p["xr"], p["why"]
                        if nm == "app" and c == "1":
                            x["ef"] = p["ef"]
        rec.append(x)
    df = pd.DataFrame(rec)
    df["qty_used"] = k51
    df.to_parquet(OUT / f"app_{window}.parquet", index=False)
    print(window, "rows", len(df), "priced", int(df.app1.notna().sum()) if "app1" in df else 0, "lots_mismatch",
          lots_mismatch, flush=True)


# ================================================================================================ R207: the leads' lock
def cmd_lock(cost: str, window: str):
    need_flag(window)
    assert "numba" not in sys.modules
    os.environ["NUMBA_CACHE_DIR"] = str(OUT / ("numba_slip2" if cost == "slip2" else "numba_std"))
    for p in (R209 / "E", HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r206cfg  # noqa: F401
    import r206sim as S6
    if cost == "slip2":
        S6.FB, S6.FS, S6.FST = SLIP2[:3]
    else:
        assert (S6.FB, S6.FS, S6.FST) == SLIP1[:3]
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (S6.FB, S6.FS, S6.FST)
    import r209esim as S
    rec = json.loads((R209 / "E" / "recipes.json").read_text())[LOCK_VID]["recipe"]
    assert rec["money"] == 1
    shape = dict(rec, money=0)                          # the cached path IS the 1-ITM: index 0 of a one-strike stack
    if window == "r209":
        return lock_parity(S, S6, shape, cost)
    rows, P = RD.load(window, with_paths=True)
    app = pd.read_parquet(OUT / f"app_{window}.parquet")
    ok = rows.st_ok.values & rows.has_path.values
    idx = np.flatnonzero(ok)
    dn = S6.dn_of(list(rows.day.values[idx]))
    pr = S.Pricer(P[idx][:, None], rows.er.values[idx], np.full(len(idx), SQ), app.qty_used.values[idx], dn,
                  rows.und.isin(["SENSEX"]).values[idx])
    r = pr.price(shape, 2.0 if cost == "slip2" else 1.0)
    net = np.full(len(rows), np.nan)
    xr = np.full(len(rows), -1)
    why = np.zeros(len(rows), int)
    net[idx], xr[idx], why[idx] = r["net"], r["xr"], r["why"]
    np.savez_compressed(OUT / f"lock_{cost}_{window}.npz", net=net, xr=xr, why=why, recipe=json.dumps(rec),
                        fb_fs_fst=np.array([S7.FB, S7.FS, S7.FST]))
    print(cost, window, "priced", int(np.isfinite(net).sum()), "FB/FS/FST", (S7.FB, S7.FS, S7.FST), flush=True)


def lock_parity(S, S6, shape: dict, cost: str):
    """The lock shape through this file's call on R209 E's cached paths of R202's trades (entry = E's fill row, as E) must
    give R209 C's own prices of LOCK_VID (enets_std n1 at 1x, enets_slip2 ns2 at SLIP2; und / side from G's trades)."""
    z = np.load(Path("~/.cache/iraalgo/r209/E/r51_paths.npz").expanduser())
    g = pd.read_parquet(Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser())
    c = np.load(Path(f"~/.cache/iraalgo/r209/C/enets_{'slip2' if cost == 'slip2' else 'std'}.npz").expanduser())
    j = list(c["vids"]).index(LOCK_VID)
    ref = c["ns2" if cost == "slip2" else "n1"][j]
    pr = S.Pricer(z["P"][:, 1:2].astype(np.float64), z["er"], z["sq"], z["qty"], z["dn"], g.und.isin(["SENSEX"]).values)
    mine = pr.price(shape, 2.0 if cost == "slip2" else 1.0)["net"]
    d = np.abs(mine - ref)
    res = dict(cost=cost, trades=int(len(ref)), within_1=int((d < 1).sum()), max_abs=float(np.nanmax(d)),
               nan_equal=bool((np.isnan(mine) == np.isnan(ref)).all()), sum_mine=round(float(np.nansum(mine))),
               sum_r209=round(float(np.nansum(ref))))
    f = OUT / "parity_lock.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    old[cost] = res
    f.write_text(json.dumps(old, indent=1))
    print(res, flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["parity"]:
        cmd_parity()
    elif a[:1] == ["app"]:
        cmd_app(a[1])
    elif a[:1] == ["lock"]:
        cmd_lock(a[1], a[2])
    else:
        sys.exit(__doc__)
