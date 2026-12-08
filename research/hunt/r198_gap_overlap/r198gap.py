"""R198 Task A (PREREG.md): R196's R72 B2x and Liquidity A re-run with each unstated assumption switched towards PR 19's
likely reading, one at a time and as a cumulative waterfall. R196's own modules are imported, never changed; only the
trade simulator and the charges are ours (r198sim.py), and with the base settings they give R196's numbers exactly.

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

import r198cfg as K
import r198sim as SM
import liq196cfg as LK
import liq196study as LS
import r196cfg as RK
import r196rules as RR
import r196study as RS
import r196combine as C
import sim as S29

F3 = ("str", "brk", "wick")

# ------------------------------------------------------------------------------------------------ the runs
ONE_AT_A_TIME = {   # label -> the one setting changed from SM.BASE
    "fill at the signal minute's close": dict(fill="signal_close"),
    "charges at the day's rates (dated)": dict(charges="dated"),
    "slippage 1 tick, no bps": dict(slip="1tick"),
    "today's lot on every day": dict(lots="current"),
    "no X1 time stop": dict(tstop=None),
    "1-ITM strike (PR 19's arm code)": dict(strike_itm=1),
}
SENSITIVITIES = {
    "charges none (gross)": dict(charges="none"),
    "slippage zero": dict(slip="zero"),
    "X1 time stop 30 min": dict(tstop=30),
    "X1 time stop 90 min": dict(tstop=90),
    "period from 28 Nov 2024": dict(start=K.NOV24),
}
WATERFALL = tuple(ONE_AT_A_TIME)     # the fixed order: fill, charges, slippage, lots, time stop, strike


def cfg_of(**kw) -> dict:
    c = dict(SM.BASE)
    c.update(kw)
    return c


def waterfall_cfgs() -> list:
    """[(label, cfg)] for the cumulative steps, each on top of the one before. Pure."""
    out, cur = [], {}
    for lab in WATERFALL:
        cur = {**cur, **ONE_AT_A_TIME[lab]}
        out.append((lab, cfg_of(**cur)))
    return out


# ------------------------------------------------------------------------------------------------ R72
def r72_candidates(filters=F3) -> list:
    """R196's R72 candidates that pass `filters` (the other ones never trade in B2x / F1)."""
    return [c for c in RS.candidates() if RS.keep(c, filters)]


def r72_price(c: dict, cfg: dict, spread_mult: float = 1.0) -> dict:
    d = int(c["day"])
    day = date.fromordinal(d)
    k = c["strike"] if not cfg["strike_itm"] else S29.strike_for(c["_op"], d, c["t"], c["side"], cfg["strike_itm"],
                                                               K.K29.STEP[c["und"]])
    if k is None:
        return dict(filled=False)
    P = c["_op"].path(d, c["side"], k)
    if P is None:
        return dict(filled=False)
    qty = float(SM.lot_for(c["und"], day, cfg["lots"]))
    en, ex, xr, why = SM.run_x1(P, c["t"], c["sq"], qty, cfg, spread_mult)
    if not np.isfinite(en):
        return dict(filled=False)
    return dict(filled=True, entry=float(en), exit=float(ex), exit_row=int(xr), reason=int(why), qty=qty,
                net=SM.net(float(en), float(ex), qty, d, c["bse"], cfg["charges"]), cost=float(en) * qty, strike_px=k)


def r72_trades(cands: list, cfg: dict, filters=F3, slot: str = "MS") -> pd.DataFrame:
    """R196's multi-slot walk (one open trade per index, 3 a day per index) on the priced pool. One row a trade."""
    pool = []
    for c in cands:
        if not RS.keep(c, filters):
            continue
        r = r72_price(c, cfg)
        pool.append(dict(c, **r))
    tr = RR.walk(pool, "MS", max_per_index_day=RK.MAX_PER_INDEX_DAY) if slot == "MS" else []
    return pd.DataFrame(dict(day=[date.fromordinal(t["day"]) for t in tr], und=[t["und"] for t in tr],
                             er=[t["er"] for t in tr], exit_row=[t["exit_row"] for t in tr], qty=[t["qty"] for t in tr],
                             entry=[t["entry"] for t in tr], exit=[t["exit"] for t in tr], net=[t["net"] for t in tr]))


# ------------------------------------------------------------------------------------------------ Liquidity
class LiqData:
    def __init__(self):
        self.S = pd.read_parquet(LK.OUT / "signals.parquet")
        self.S["day"] = pd.to_datetime(self.S.day).dt.date
        self.S["short_day"] = self.S.short_day.astype(bool)
        self.data = LS.Data()


def liq_make_sim(v: dict, data, cfg: dict, spread_mult: float = 1.0):
    """liq196study.make_sim's X1 path with cfg's assumptions; also returns the exit row and minute."""

    def run(c):
        und, d_ord, t = c["und"], c["d_ord"], c["t"]
        op = data.op[und]
        qty = float(SM.lot_for(und, c["day"], cfg["lots"]))
        bse = und in LK.BSE
        k = S29.strike_for(op, d_ord, t, "C" if c["side"] > 0 else "P", v["itm"] + cfg["strike_itm"], LK.STEP[und])
        if k is None:
            return "no_fill"
        P = op.path(d_ord, "C" if c["side"] > 0 else "P", k)
        if P is None or not np.isfinite(P[0, t + 1]):
            return "no_fill"
        sq = S29.sq_row(op, d_ord)
        e, xp, xr, why = SM.run_x1(P, t, sq, qty, cfg, spread_mult)
        if not np.isfinite(e):
            return "no_fill"
        buy_ch = SM.charge(True, float(e), qty, d_ord, bse, cfg["charges"])
        if v["account"] and e * qty + buy_ch > LK.ACCOUNT:
            return "account"
        return dict(day=c["day"], entry_time=hhmm(t + 1), exit_time=hhmm(int(xr)), und=und, book=c["book"],
                    minutes=int(c["minutes"]), side=int(c["side"]), strike=float(k), lots=1, qty=qty, entry=float(e),
                    exit=float(xp), exit_row=int(xr), e=int(t + 1), rank=c["rank"],
                    net=SM.net(float(e), float(xp), qty, d_ord, bse, cfg["charges"]),
                    exit_reason=LS.SM.REASONS.get(int(why), str(why)), straddle_vs_0920=float(c["strad"]))
    return run


def hhmm(row: int) -> str:
    m = LK.OPEN_M + int(row)
    return f"{m // 60:02d}:{m % 60:02d}"


def liq_trades(ld: LiqData, cfg: dict, variant: str = "A") -> pd.DataFrame:
    v = LS.VARIANTS[variant]
    cands, _ = LS.candidates(ld.S, v, ld.data)
    tr, _ = LS.walk(cands, liq_make_sim(v, ld.data, cfg))
    return pd.DataFrame(tr)


# ------------------------------------------------------------------------------------------------ waterfall
def window(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    a, b = max(K.CLAIM[0], cfg["start"]), K.CLAIM[1]
    return df[(df.day >= a) & (df.day <= b)] if len(df) else df


def summ(df: pd.DataFrame) -> dict:
    s = C.stats(df.net, df.day) if len(df) else C.stats(pd.Series([], dtype=float), pd.Series([], dtype=object))
    return dict(trades=s["trades"], win=s["win"], net=s["net"], pf=s["pf"], max_dd=s["max_dd"])


def gap_table(run_arm, claim: dict) -> dict:
    """run_arm(cfg) -> trade DataFrame. Base, one at a time, sensitivities and the cumulative waterfall vs the claim."""
    base = summ(window(run_arm(cfg_of()), cfg_of()))
    one = {}
    for lab, kw in {**ONE_AT_A_TIME, **SENSITIVITIES}.items():
        c = cfg_of(**kw)
        s = summ(window(run_arm(c), c))
        one[lab] = dict(s, delta=s["net"] - base["net"], sensitivity=lab in SENSITIVITIES)
    wf, prev = [], base["net"]
    for lab, c in waterfall_cfgs():
        s = one[lab] if lab == WATERFALL[0] else summ(window(run_arm(c), c))
        s = {k: v for k, v in s.items() if k not in ("delta", "sensitivity")}
        wf.append(dict(step=lab, **s, step_delta=s["net"] - prev))
        prev = s["net"]
    gap = claim["net"] - base["net"]
    return dict(base=base, claim=claim, gap=gap, one_at_a_time=one, waterfall=wf,
                residual=claim["net"] - wf[-1]["net"])
