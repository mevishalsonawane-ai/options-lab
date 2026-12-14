"""R231 conditions at entry (PREREG.md): for entries (day i, decision row t, side) of one index, the market conditions
known at that minute. Causal: a value at (i, t) reads minutes <= t of day i and earlier days only (the expiry calendar is
published in advance by the exchange). Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import numpy as np

NUMERIC = ("vix", "vix_chg", "gap_al", "move_al", "trend_al", "prev_rng", "rng_sofar", "tod", "dte")


def _ffill_rows(a: np.ndarray) -> np.ndarray:
    """Carry the last finite value forward along each day's minutes (never across days)."""
    a = np.array(a, float)
    for r in range(1, a.shape[1]):
        m = ~np.isfinite(a[:, r])
        a[m, r] = a[m, r - 1]
    return a


class DayCtx:
    """Per-index arrays the conditions read, built once from R220's Ctx."""

    def __init__(self, ctx):
        nd = ctx.nd
        self.C = _ffill_rows(ctx.C)
        vx = ctx.x.get("vix")
        self.V = _ffill_rows(vx) if vx is not None else np.full((nd, ctx.C.shape[1]), np.nan)
        last_v = np.array([row[np.isfinite(row)][-1] if np.isfinite(row).any() else np.nan for row in self.V])
        self.v_prev = np.r_[np.nan, last_v[:-1]]
        dC = ctx.dC
        self.sma20 = np.full(nd, np.nan)
        for i in range(20, nd):
            w = dC[i - 20:i]
            if np.isfinite(w).sum() >= 15:
                self.sma20[i] = np.nanmean(w)
        rng = (ctx._dH - ctx._dL) / dC
        self.prev_rng = np.r_[np.nan, rng[:-1]]
        self.avg10 = np.full(nd, np.nan)
        for i in range(10, nd):
            w = rng[i - 10:i]
            if np.isfinite(w).sum() >= 7:
                self.avg10[i] = np.nanmean(w)
        self.dte = np.full(nd, np.nan)
        nxt = np.nan
        for i in range(nd - 1, -1, -1):
            if ctx.exp[i]:
                nxt = i
            self.dte[i] = nxt - i if np.isfinite(nxt) else np.nan
        self.dO, self.pC = ctx.dO, ctx.pC
        self.runH, self.runL = ctx.runH, ctx.runL
        self.wd = ctx.wd


def conditions(dc: DayCtx, i, t, side) -> dict:
    """The conditions for entries (arrays i, t, side)."""
    i, t, s = np.asarray(i, int), np.asarray(t, int), np.asarray(side, float)
    c = dc.C[i, t]
    with np.errstate(all="ignore"):
        out = dict(
            vix=dc.V[i, t],
            vix_chg=dc.V[i, t] / dc.v_prev[i] - 1,
            gap_al=s * (dc.dO[i] / dc.pC[i] - 1),
            move_al=s * (c / dc.dO[i] - 1),
            trend_al=s * (c / dc.sma20[i] - 1),
            prev_rng=dc.prev_rng[i],
            rng_sofar=(dc.runH[i, t] - dc.runL[i, t]) / dc.dO[i] / dc.avg10[i],
            tod=t.astype(float),
            dte=dc.dte[i],
            dow=dc.wd[i].astype(float),
        )
    return out


def keep_mask(cond: dict, rules: list) -> np.ndarray:
    """rules: [(name, '<=' or '>=', threshold)]. An entry with an unknown (NaN) condition is dropped by a rule on it."""
    n = len(next(iter(cond.values())))
    m = np.ones(n, bool)
    for name, op, thr in rules:
        x = cond[name]
        m &= np.isfinite(x) & ((x <= thr) if op == "<=" else (x >= thr))
    return m
