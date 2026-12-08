"""R211 family C, the re-walk (PREREG_C.md section 4): every R72 candidate of the window with its contract paths, and the
app's own taking walk re-run with each candidate's exit row set by a variant exit.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r211_r72_enhance/C/r211cwalk.py cands     # -> ~/.cache/iraalgo/r211/C/cands.npz
    env $X python3 research/hunt/r211_r72_enhance/C/r211cwalk.py rewalk    # reads cnets_std.npz -> rewalk.json

`cands`: R202's R72 chain (R186's engine, `R7.apply_rule`, the app's walk, the R151 picker after the walk) on 20 Nov 2024 -
13 Nov 2026, as E's `r211edata.py build`. Every candidate the app's pricing fills is kept with its unit / position, signal
and
fill rows, strike, lot size, square-off row, the app's 1x exit row and net, the picker's keep flag, and its ATM / 1-ITM /
2-ITM minute paths (E's layout). The plain walk is checked against R202's 2,315 trades.
`rewalk`: for each variant (one exit row per candidate, at 1x, from `r211ceng.py`), the same walk with the app's priced
trade dicts copied and their exit row replaced (no fill under the variant = no trade), then the picker. Output: the taken
candidates per variant. The walk decides a candidate from the exit rows of candidates taken before it only.

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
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
CACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
ARM = "R72"
FROM, TO = date(2024, 11, 20), date(2026, 11, 13)
TRADES = Path("~/.cache/iraalgo/r202/trades.json").expanduser()
ENV = dict(IRAALGO_LAKE="~/.cache/iraalgo/r186ext_nov/lake_joined", IRAALGO_CACHE="~/.cache/iraalgo/r186ext_nov/cache",
           R51_CLEAN="1", R176_POST="1")


def _env():
    for k, v in ENV.items():
        os.environ.setdefault(k, str(Path(v).expanduser()) if v.startswith("~") else v)
    for p in (HUNT / "r186_fixed_profit", HUNT / "r202_calendar", STUDY / "E"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def chain():
    _env()
    import r186study as Z
    Z._extend()
    Z.GAP_HI = TO
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    us0 = S6.units(ARM, FROM, TO)
    usA, _ = R7.apply_rule(ARM, us0, None)
    P = S6.picker()
    sc, thr = P.scores(ARM, us0)
    pr = Z.priced(ARM, usA, 1, lock="L500")
    return Z, M, S6, usA, P, sc, thr, pr


def walk_keys(S6, usA, pr, P, sc, thr) -> list:
    walked = [t for t in S6.walk(ARM, usA, pr) if P.kept(t, sc, thr)]
    return [(t["und"], str(S6._d(t["day"])), int(t["er_sig"]), t["side"]) for t in walked]


def cmd_cands():
    Z, M, S6, usA, P, sc, thr, pr = chain()
    import r211edata as ED
    import r186engine as RE
    E = RE.E
    ex = S6.exits(ARM)
    ref = json.loads(TRADES.read_text())[ARM]
    keys = walk_keys(S6, usA, pr, P, sc, thr)
    assert len(keys) == len(ref)
    for k, r in zip(keys, ref):
        assert (k[0], k[1], k[3]) == (r["und"], r["day"], r["side"]), (k, r)
    rows = []
    for g, ((key, cands, _a, _b), prs) in enumerate(zip(usA, pr)):
        for j, (c, r) in enumerate(zip(cands, prs)):
            if r is None:
                continue
            rows.append((g, j, key[0], S6._d(key[1]), c, r))
    n = len(rows)
    out = dict(g=np.zeros(n, np.int64), j=np.zeros(n, np.int64), und=np.empty(n, dtype="U12"), side=np.empty(n, dtype="U1"),
               strike=np.zeros(n), er_sig=np.zeros(n, np.int64), er=np.zeros(n, np.int64), sq=np.zeros(n, np.int64),
               qty=np.zeros(n), dn=np.zeros(n, np.int64), xr1=np.zeros(n, np.int64), net1=np.zeros(n),
               kept=np.zeros(n, bool), expiry=np.zeros(n, bool))
    Pth = np.full((n, 3, 5, 375), np.nan, np.float32)
    epoch = date(1970, 1, 1).toordinal()
    by_und: dict = {}
    for i, x in enumerate(rows):
        by_und.setdefault(x[2], []).append(i)
    for u, idx in by_und.items():
        days = M["r51data"].load(u)
        for i in idx:
            g, j, _, d, c, r = rows[i]
            D = days[d]
            out["g"][i], out["j"][i], out["und"][i], out["side"][i] = g, j, u, c["side"]
            out["strike"][i] = float(r["strike"])
            out["er_sig"][i], out["er"][i] = int(c["er"]), int(r["er"])
            out["sq"][i] = int(E.sq_row(D, ex))
            out["qty"][i] = float(r["qty"])
            out["dn"][i] = d.toordinal() - epoch
            out["xr1"][i], out["net1"][i] = int(r["xr"]), float(r["net"])
            out["kept"][i] = bool(P.kept(dict(und=u, day=d, er_sig=int(c["er"]), side=c["side"]), sc, thr))
            out["expiry"][i] = bool(D.expiry)
            for m in ED.MONEY:
                C = D.contract(c["side"], ED.strike_of(float(r["strike"]), c["side"], m, ED.STEP[u]))
                if C is not None:
                    Pth[i, m] = C
        M["r51data"]._CACHE.pop(u, None)
        E._STACKS.clear()
        print(u, len(idx), flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(CACHE / "cands.npz", P=Pth, **out)
    # the app's trades as candidate indices (R202's order)
    ix = {(out["und"][i], str(date.fromordinal(int(out["dn"][i]) + epoch)), int(out["er_sig"][i]), out["side"][i]): i
          for i in range(n)}
    base_idx = [ix[k] for k in keys]
    meta = dict(candidates=n, units=len(usA), base_trades=len(keys), base_idx=base_idx,
                has_path={ED.MONEY_NAME[m]: int(np.isfinite(Pth[:, m, 0]).any(axis=1).sum()) for m in ED.MONEY})
    (CACHE / "cands_meta.json").write_text(json.dumps(meta))
    print(json.dumps({k: v for k, v in meta.items() if k != "base_idx"}), flush=True)


def cmd_rewalk(src: str = "cnets_std.npz"):
    """Re-walk every variant in `src` (exit rows `xr_<vid>` per candidate at 1x; -1 = no fill)."""
    import copy
    Z, M, S6, usA, P, sc, thr, pr = chain()
    z = np.load(CACHE / "cands.npz")
    g, j = z["g"], z["j"]
    meta = json.loads((CACHE / "cands_meta.json").read_text())
    epoch = date(1970, 1, 1).toordinal()
    ix = {(z["und"][i], str(date.fromordinal(int(z["dn"][i]) + epoch)), int(z["er_sig"][i]), z["side"][i]): i
          for i in range(len(g))}
    # parity: the app's own exit rows reproduce the 2,315
    assert [ix[k] for k in walk_keys(S6, usA, pr, P, sc, thr)] == meta["base_idx"]
    v = np.load(CACHE / src)
    vids = [str(x) for x in v["vids"]]
    XR = v["xr"]                                     # (n_variants, n_cands) exit row at 1x, -1 = no fill
    res = {}
    # parity 2: the walk fed the app's own exit rows through this path
    variants = [("__app__", z["xr1"])] + [(vid, XR[k]) for k, vid in enumerate(vids)]
    for vid, xr in variants:
        prv = [[None] * len(p) for p in pr]
        for i in range(len(g)):
            if xr[i] < 0:
                continue
            r = copy.copy(pr[g[i]][j[i]])
            r["xr"] = int(xr[i])
            prv[g[i]][j[i]] = r
        taken = [ix[k] for k in walk_keys(S6, usA, prv, P, sc, thr)]
        res[vid] = taken
        print(vid, len(taken), flush=True)
    assert res["__app__"] == meta["base_idx"]
    (CACHE / "rewalk.json").write_text(json.dumps(res))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["cands"]:
        cmd_cands()
    elif a[:1] == ["rewalk"]:
        cmd_rewalk(*a[1:])
    else:
        sys.exit(__doc__)
