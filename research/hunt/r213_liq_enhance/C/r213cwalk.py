"""R213 family C, the universe and the re-walk (../PREREG_C.md section 1): every Liquidity 15+5 candidate of the window that
the app's own pricing fills, with its contract paths and the app exit's own nets, and Liquidity's taking walk re-run with
each candidate's exit row set by a variant exit. Mirrors R211 C (research/hunt/r211_r72_enhance/C/r211cwalk.py).

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213cwalk.py cands   # -> ~/.cache/iraalgo/r213/C/cands.npz

`cands`: R202's Liquidity chain (R186's engine, S6.units("LIQ"), R7.apply_rule, lock "LBE", 1-ITM, the app's walk), as E's
`r213edata.py build`. Every candidate the app's pricing fills is kept with its unit (index-day-book) and position, signal
and fill rows, strike, lot size, square-off row, the app's forced index-exit row, the app exit's nets (1x, ticks-only 2x and
the primary 2x at 1 lot; 1x and the primary 2x at 2 whole lots), its 1x exit row, and its ATM / 1-ITM / 2-ITM minute paths.
The app's 1,296 trades are mapped to candidate indices in R202's order (`base_idx`).

`walk_units` is Liquidity's taking walk (R106's walk_day with re = False and how = "book": per unit, a candidate is taken
when it fills and its signal row is after the exit row of the unit's last taken trade). It is pure and decides a candidate
from earlier candidates' exit rows only; the build asserts it reproduces S6.walk's 1,296 trades on the app's own exit rows.

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
HUNT = STUDY.parent
CACHE = Path("~/.cache/iraalgo/r213/C").expanduser()
CANDS = CACHE / "cands.npz"
ARM = "LIQ"
FROM, TO = date(2024, 11, 20), date(2026, 11, 13)
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
ENV = dict(IRAALGO_LAKE="~/.cache/iraalgo/r186ext_nov/lake_joined", IRAALGO_CACHE="~/.cache/iraalgo/r186ext_nov/cache",
           R51_CLEAN="1", R176_POST="1")
EPOCH = date(1970, 1, 1).toordinal()


# ------------------------------------------------------------------------------------------------ the walk (pure)
def walk_units(unit, er_sig, xr, filled) -> np.ndarray:
    """Liquidity's taking walk on candidate arrays (one position a unit). unit: unit id per candidate; er_sig: the signal
    row (the walk's clock); xr: the exit row under the row's exit (1x); filled: the candidate fills under that exit.
    Candidates must be sorted by (unit, er_sig) within a unit (the build stores them in that order). Returns the taken
    candidate indices, ascending. A candidate is decided from earlier candidates of its unit only."""
    unit, er_sig, xr, filled = (np.asarray(a) for a in (unit, er_sig, xr, filled))
    out = []
    last_u, busy = None, -1
    for i in range(len(unit)):
        if unit[i] != last_u:
            last_u, busy = unit[i], -1
        if not filled[i] or er_sig[i] <= busy:
            continue
        busy = int(xr[i])
        out.append(i)
    return np.asarray(out, int)


# ------------------------------------------------------------------------------------------------ the build
def _env():
    for k, v in ENV.items():
        os.environ.setdefault(k, str(Path(v).expanduser()) if v.startswith("~") else v)
    for p in (HUNT / "r186_fixed_profit", HUNT / "r195_pr19_forward", STUDY / "E"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def cmd_cands():
    _env()
    import r186study as Z
    Z._extend()
    Z.GAP_HI = TO
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    import engine as E
    import r213edata as ED
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    u0 = S6.units(ARM, FROM, TO)
    uA, _ = R7.apply_rule(ARM, u0, None)
    pr = Z.priced(ARM, uA, 1, lock="LBE")
    walked = S6.walk(ARM, uA, pr)
    ref = json.loads(TRADES.read_text())[ARM]
    assert len(walked) == len(ref)
    rows = []
    for g, ((key, cands, _a, _b), prs) in enumerate(zip(uA, pr)):
        last = -1
        for j, (c, r) in enumerate(zip(cands, prs)):
            assert int(c["er"]) >= last, "candidates in time order"
            last = int(c["er"])
            if r is None:
                continue
            rows.append((g, j, key, c, r))
    n = len(rows)
    print("candidates filled by the app's pricing:", n, "of", sum(len(u[1]) for u in uA), flush=True)
    priced = {}
    for tag, slip, k in (("s2_1", tuple(E.SLIP2), 1), ("s2_2", tuple(E.SLIP2), 2), ("1x_2", tuple(E.SLIP1), 2),
                         ("tk_1", (E.SLIP1[0], E.SLIP1[1], E.SLIP1[2], 2.0), 1)):
        E.SLIP = slip
        try:
            priced[tag] = Z.priced(ARM, uA, k, lock="LBE")
        finally:
            E.SLIP = tuple(E.SLIP1)
        print("priced", tag, flush=True)
    f = lambda: np.full(n, np.nan)  # noqa: E731
    out = dict(g=np.zeros(n, np.int64), j=np.zeros(n, np.int64), und=np.empty(n, dtype="U12"), side=np.empty(n, dtype="U1"),
               strike=np.zeros(n), er_sig=np.zeros(n, np.int64), er=np.zeros(n, np.int64), sq=np.zeros(n, np.int64),
               fx=np.full(n, -1, np.int64), qty=np.zeros(n), dn=np.zeros(n, np.int64), book_unit=np.zeros(n, np.int64),
               book_c=np.full(n, -1, np.int64), book_r=np.full(n, -1, np.int64), xr1=np.zeros(n, np.int64),
               app_1x_1=f(), app_s2_1=f(), app_s2_2=f(), app_1x_2=f(), app_tk_1=f(), expiry=np.zeros(n, bool))
    Pth = np.full((n, 3, 5, 375), np.nan, np.float32)
    by_und: dict = {}
    for i, x in enumerate(rows):
        by_und.setdefault(x[2][0], []).append(i)
    ex = S6.exits(ARM)
    for u, idx in by_und.items():
        days = M["r51data"].load(u)
        for i in idx:
            g, j, key, c, r = rows[i]
            d = S6._d(key[1])
            D = days[d]
            out["g"][i], out["j"][i], out["und"][i], out["side"][i] = g, j, u, c["side"]
            out["strike"][i] = float(r["strike"])
            out["er_sig"][i], out["er"][i] = int(c["er"]), int(r["er"])
            out["sq"][i] = int(E.sq_row(D, ex))
            fx = c.get("fx", -1)
            out["fx"][i] = int(fx if fx is not None else -1)
            out["qty"][i] = float(r["qty"])
            out["dn"][i] = d.toordinal() - EPOCH
            out["book_unit"][i] = int(key[2]) if key[2] is not None else -1
            out["book_c"][i] = int(c.get("book") or -1)
            out["book_r"][i] = int(r.get("book") or -1)
            out["xr1"][i], out["app_1x_1"][i] = int(r["xr"]), float(r["net"])
            for tag, col in (("s2_1", "app_s2_1"), ("s2_2", "app_s2_2"), ("1x_2", "app_1x_2"), ("tk_1", "app_tk_1")):
                rr = priced[tag][g][j]
                if rr is not None:
                    out[col][i] = float(rr["net"])
            out["expiry"][i] = bool(D.expiry)
            for m in ED.MONEY:
                C = D.contract(c["side"], ED.strike_of(float(r["strike"]), c["side"], m, ED.STEP[u]))
                if C is not None:
                    Pth[i, m] = C
        M["r51data"]._CACHE.pop(u, None)
        E._STACKS.clear()
        print(u, len(idx), flush=True)
    # the app's trades as candidate indices (R202's order), by (und, day, signal row, side, fill row)
    ix = {}
    for i in range(n):
        ix.setdefault((out["und"][i], int(out["dn"][i]), int(out["er"][i]), out["side"][i], float(out["strike"][i])),
                      []).append(i)
    # the pure walk on the app's own 1x exit rows; a trade's twin candidates (the same signal in two books of one index)
    # are told apart by the walk's own choice
    taken = walk_units(out["g"], out["er_sig"], out["xr1"], np.ones(n, bool))
    tset = set(taken.tolist())
    base_idx = []
    for t in walked:
        k = (t["und"], S6._d(t["day"]).toordinal() - EPOCH, int(t["er"]), t["side"], float(t["strike"]))
        c = [i for i in ix[k] if int(out["er_sig"][i]) == int(t["er_sig"]) and abs(out["app_1x_1"][i] - t["net"]) < 1e-6]
        if len(c) > 1:
            c = [i for i in c if i in tset and i not in base_idx]
        if len(c) > 1:                       # identical twins: the unit whose book the walked trade carries, else the first
            cb = [i for i in c if int(out["book_unit"][i]) == int(t.get("book") or -2)]
            c = cb[:1] if len(cb) >= 1 else sorted(c)[:1]
        assert len(c) == 1, (k, c)
        base_idx.append(c[0])
    # parity 1: the pure walk gives the same 1,296 candidates as S6.walk
    assert sorted(base_idx) == list(taken), "pure walk != S6.walk"
    # parity 2: the candidates' app nets equal E's (R202's order)
    df, _ = ED.load()
    bi = np.asarray(base_idx)
    par = dict(candidates=n, units=len(uA), base_trades=len(bi),
               s2_1=float(np.abs(out["app_s2_1"][bi] - df.net2.values).max()),
               s2_2=float(np.abs(out["app_s2_2"][bi] - df.net2_k2.values).max()),
               tk_1=float(np.abs(out["app_tk_1"][bi] - df.net2t.values).max()),
               x1_1=float(np.abs(out["app_1x_1"][bi] - df.net1.values).max()),
               fx_diff=int((out["fx"][bi] != df.fx.values).sum()), fx_diff_rows=[int(x) for x in np.flatnonzero(out["fx"][bi] != df.fx.values)], sq_equal=bool((out["sq"][bi] == df.sq.values).all()),
               paths_equal=bool(np.array_equal(np.nan_to_num(Pth[bi]), np.nan_to_num(np.load(ED.PATHS)["P"]))),
               app_nan={k: int(np.isnan(out[k]).sum()) for k in ("app_s2_1", "app_s2_2", "app_1x_2", "app_tk_1")},
               has_path={ED.MONEY_NAME[m]: int(np.isfinite(Pth[:, m, 0]).any(axis=1).sum()) for m in ED.MONEY})
    print(json.dumps(par), flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CANDS, P=Pth, **out)
    (CACHE / "cands_meta.json").write_text(json.dumps(dict(par, base_idx=[int(x) for x in base_idx])))
    assert max(par["s2_1"], par["s2_2"], par["tk_1"], par["x1_1"]) < 1e-6 and par["sq_equal"], par


if __name__ == "__main__":
    {"cands": cmd_cands}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
