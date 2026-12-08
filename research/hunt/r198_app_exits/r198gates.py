"""R198 gates (PREREG.md "Entry sets"): R196's entry gates computed at each of R195's R186-engine candidates.

    python3 -I research/hunt/r198_app_exits/r198gates.py build    # after r198study.py cands; -> <CACHE>/gates.json

`build` runs in its own process because R29's modules (r29/engine.py) share names with R51's (r51/engine.py). It reads the
candidate list r198study.py wrote (<CACHE>/cands.json: arm, und, day ordinal, er, side, book) and, with R196's own functions
and data, writes for each one: str = straddle_vs_0920 at the signal row t = er - 1 and fk = the FK ratio (R72: directional
semi-vol / ATM IV; Liquidity: Parkinson RV / ATM IV). Unknown values are written as null (PR 19: unknown fails).

The keep rules (r72_keep / liq_keep) are pure and tested. Signal source: the index; the straddle and IV are option-chain
context around the index signal. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
CACHE = Path(os.environ.get("R198_CACHE", "~/.cache/iraalgo/r198")).expanduser()

EXEC = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")       # Ex-BANKNIFTY (PR 19)
MAX_WICK = 0.35
MIN_BRK = 0.50
FK_R72 = 0.70                                            # r196rules.FK_MIN_RATIO
FK_LIQ = 0.60                                            # liq196data.FK_MIN_RATIO
EPS = 1e-12

R72_SETS = {                     # name: (PR 19 filters on, FK on, picker on)
    "APP": (False, False, True),
    "PR19": (True, False, True),
    "PR19FK": (True, True, True),
    "PR19_NP": (True, False, False),
    "PR19FK_NP": (True, True, False),
}
LIQ_SETS = {"APP": (False, False), "EXBN8": (False, False), "UP3": (True, False), "FK": (True, True)}   # (UP-3 gates, FK)
APP_LIQ_UNDS = ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")   # LiquidityRules.UNDERLYINGS on main (the app's six books)
EXTRA_LIQ = {"NIFTY": (15, 5), "SENSEX": (15, 5)}        # PR 19's added books (Amendment A)
EXTRA_IDX_STOP = {"NIFTY": 15.0, "SENSEX": 50.0}         # PR 19 indexStopPointsEx


def ckey(arm: str, und: str, day_ord: int, er: int, side: str) -> str:
    return f"{arm}|{und}|{int(day_ord)}|{int(er)}|{side}"


def _ok(x) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x)


def r72_keep(und: str, wick, brk, strad, fk, pr19: bool, fk_on: bool) -> bool:
    """R196 B2x's filter set (Ex-BN, wick < 0.35, break strength >= 0.50, straddle_vs_0920 > 0) and F1's FK >= 0.70.
    wick: the opposing wick share (None: bar unknown, fails); brk / strad / fk: None or NaN = unknown, fails. Pure."""
    if not pr19 and not fk_on:
        return True
    if und not in EXEC:
        return False
    if not _ok(wick) or not wick < MAX_WICK - EPS:
        return False
    if not _ok(brk) or brk < MIN_BRK - EPS:
        return False
    if not _ok(strad) or not strad > 0.0:
        return False
    if fk_on and (not _ok(fk) or fk < FK_R72 - EPS):
        return False
    return True


def liq_keep(und: str, wick_ok, strad, fk, up3: bool, fk_on: bool, name: str = "") -> bool:
    """name APP: the app's own six books (no NIFTY / SENSEX book); EXBN8: PR 19's eight Ex-BN books, no gate; up3: R196 A's
    gates (Ex-BN books, wick < 0.35, straddle_vs_0920 > 0); fk_on: FK's Parkinson ratio >= 0.60. wick_ok: True / False /
    None (signal candle unknown: fails). Pure."""
    if name == "APP":
        return und in APP_LIQ_UNDS
    if und not in EXEC:
        return False
    if not up3 and not fk_on:
        return True
    if wick_ok is not True:
        return False
    if not _ok(strad) or not strad > 0.0:
        return False
    if fk_on and (not _ok(fk) or fk < FK_LIQ - EPS):
        return False
    return True


def _f(x):
    return float(x) if x is not None and math.isfinite(float(x)) else None


# ------------------------------------------------------------------------------------------------ build (R29 process)
def build() -> dict:
    """R196's gate values at every candidate in <CACHE>/cands.json -> <CACHE>/gates.json."""
    import numpy as np
    for p in (HUNT / "r196_pr19_reproduce" / "r72", HUNT / "r196_pr19_reproduce" / "liq"):
        sys.path.insert(0, str(p))
    import r196study as S72          # imports r196cfg first: lake / R29 paths
    import r196rules as R
    import liq196data as RD
    import r29data as D29

    cands = json.loads((CACHE / "cands.json").read_text())
    need = {}
    for c in cands:
        need.setdefault(c["und"], []).append(c)
    out = {}
    for und, cs in sorted(need.items()):
        strad = RD.load_strad(und)
        iv_liq = RD.load_iv(und)
        p72 = S72.K.CACHE / f"r72_iv_{und}.npz"
        iv72 = S72._grid("r72_iv", und) if p72.exists() else {}
        # R72's semi-vol: the lake's 1-minute closes (r196study.index_minutes)
        md, mm, _o, _h, _l, mc = S72.index_minutes(und)
        rows72 = {}
        starts = np.r_[0, np.flatnonzero(np.diff(md)) + 1]
        for s, e in zip(starts, np.r_[starts[1:], len(md)]):
            rows72[int(md[s])] = (s, e)
        # Liquidity's Parkinson: R29's index table (liq196study.Data)
        M = D29.load_index(und)
        M = M[M.flag == "ok"]
        hl = {}
        import pandas as pd
        for d, x in M.groupby(pd.to_datetime(M.day).dt.date):
            h, lo = np.full(RD.K.N, np.nan), np.full(RD.K.N, np.nan)
            h[x.minute.values], lo[x.minute.values] = x.high.values, x.low.values
            hl[d.toordinal()] = (h, lo)
        for c in cs:
            d, er, side = int(c["day"]), int(c["er"]), c["side"]
            t = er - 1
            sg = 1 if side == "C" else -1
            st = R.straddle_vs_0920(strad.get(d), t)
            if c["arm"] == "R72":
                semi = None
                se = rows72.get(d)
                if se is not None:
                    a, b = se
                    sel = mm[a:b] <= t
                    semi = R.semi_vol_pct(mc[a:b][sel], sg)
                iv = iv72.get(d)
                ivt = float(iv[t]) if iv is not None and 0 <= t < len(iv) and np.isfinite(iv[t]) else None
                fk = R.fk_ratio(semi, ivt)
            else:
                h, lo = hl.get(d, (None, None))
                ivr = iv_liq.get(d)
                if h is None or t < 0:
                    fk = None
                else:
                    fk = RD.fk_ratio(RD.parkinson_rv_pct(h, lo, t), float(ivr[t]) if ivr is not None else float("nan"))
            out[ckey(c["arm"], und, d, er, side)] = dict(str=_f(st), fk=_f(fk) if fk is not None else None)
        print(und, len(cs), flush=True)
    (CACHE / "gates.json").write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    {"build": build}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
