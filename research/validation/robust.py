"""The standard strategy test kit (Boss, 1 Dec 2026: "make sure every strategy goes through below test, after every change").

Every strategy study (a new rule, a changed rule, a gate, an exit, a sizing change) uses these pieces. The study's
experiment entry records each test's outcome under `validation:` (research/experiments/README.md). The pieces:

- **Costs:** `stats` reports net, PF, drawdown and day-level t from per-trade nets. A study prices every trade at 1x and 2x
  slippage with real charges (R29's fills, Costs("dated")) and calls `stats` on both.
- **Walk-forward:** `walk_forward_folds`: expanding folds, each test year trained only on earlier days, with an embargo.
- **Monte Carlo:** `mc_days` resamples whole trading days with replacement (days keep their own trades, so same-day
  dependence stays). It gives the spread of final P&L and max drawdown, and the chance of falling below a floor.
- **Permutation:** `sign_flip_p` tests the null that day P&L is centred on zero (random signs). `twin_p` tests the real
  result against random-entry twins: the same trade count, random bars and sides, priced by the study's own engine.
- **Overfitting:** `bh` (Benjamini-Hochberg across every variant tried) and `neighbours_ok` (a cell counts only if its
  parameter neighbours agree).
- **Look-ahead:** `scramble_guard` checks that a feature or signal function gives the same answer when every input after
  the decision time is scrambled.

Paper / forward testing and survivorship are process checks, recorded in the entry:
- the app's paper arm or a logged-only shadow switch before live;
- point-in-time instrument lists for stocks; indices are not subject to survivorship.

Pure numpy / pandas. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Iterable

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------------------------- statistics
def day_pnl(net: Iterable[float], days: Iterable) -> pd.Series:
    """Per-day sums, in date order."""
    return pd.Series(list(net), index=pd.Index(list(days), name="day")).groupby(level=0).sum().sort_index()


def max_drawdown(day_series: pd.Series | np.ndarray) -> float:
    eq = np.r_[0.0, np.cumsum(np.asarray(day_series, float))]
    return float(np.max(np.maximum.accumulate(eq) - eq))


def day_t(day_series) -> float:
    x = np.asarray(day_series, float)
    if len(x) < 2 or not x.std(ddof=1) > 0:
        return 0.0
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))


def stats(net: Iterable[float], days: Iterable) -> dict:
    """Trades, win rate, net, PF, max drawdown, worst day, worst month and day-level t."""
    net = np.asarray(list(net), float)
    days = list(days)
    if len(net) == 0:
        return dict(trades=0, win=None, net=0, pf=None, max_dd=0, worst_day=None, worst_month=None, day_t=0.0)
    d = day_pnl(net, days)
    mon = d.groupby(pd.Index([str(x)[:7] for x in d.index])).sum()
    loss = -net[net < 0].sum()
    return dict(trades=int(len(net)), win=round(float((net > 0).mean()), 4), net=round(float(net.sum())),
                pf=round(float(net[net > 0].sum() / loss), 3) if loss > 0 else None, max_dd=round(max_drawdown(d)),
                worst_day=round(float(d.min())), worst_month=[mon.idxmin(), round(float(mon.min()))], day_t=round(day_t(d), 3))


# ---------------------------------------------------------------------------------------------- walk-forward
def walk_forward_folds(days: Iterable, test_years: Iterable[int], embargo_days: int = 5) -> list[tuple[int, np.ndarray, np.ndarray]]:
    """Expanding folds: for each test year Y, train = every row before the last `embargo_days` trading days before 1 Jan Y;
    test = every row in Y. Trading days are the distinct days present. Returns (Y, train_mask, test_mask)."""
    d = pd.to_datetime(pd.Series(list(days))).dt.date.to_numpy()
    cal = sorted(set(d))
    out = []
    for y in test_years:
        start = date(y, 1, 1)
        before = [x for x in cal if x < start]
        cut = before[-embargo_days] if len(before) >= embargo_days and embargo_days > 0 else start
        train = np.array([x < cut for x in d])
        test = np.array([x.year == y for x in d])
        out.append((y, train, test))
    return out


# ---------------------------------------------------------------------------------------------- Monte Carlo
def mc_days(day_series: pd.Series | np.ndarray, n: int = 10_000, seed: int = 1, start_capital: float | None = None,
            floor: float | None = None) -> dict:
    """Resample the trading days with replacement (same count) n times. Report percentiles of the final P&L and the max
    drawdown, the chance the final P&L is <= 0, and (with start_capital and floor) the chance the equity ever falls to the
    floor or below."""
    x = np.asarray(day_series, float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), size=(n, len(x)))
    paths = np.cumsum(x[idx], axis=1)
    finals = paths[:, -1]
    run_max = np.maximum.accumulate(np.concatenate([np.zeros((n, 1)), paths], axis=1), axis=1)[:, 1:]
    dds = np.max(run_max - paths, axis=1)
    out = dict(n=n, final_p5=round(float(np.percentile(finals, 5))), final_p50=round(float(np.percentile(finals, 50))),
               final_p95=round(float(np.percentile(finals, 95))), p_loss=round(float((finals <= 0).mean()), 4),
               dd_p50=round(float(np.percentile(dds, 50))), dd_p95=round(float(np.percentile(dds, 95))),
               dd_p99=round(float(np.percentile(dds, 99))), dd_actual=round(max_drawdown(x)))
    if start_capital is not None and floor is not None:
        out["p_hit_floor"] = round(float(((start_capital + paths).min(axis=1) <= floor).mean()), 4)
    return out


# ---------------------------------------------------------------------------------------------- permutation
def sign_flip_p(day_series, n: int = 10_000, seed: int = 2) -> float:
    """One-sided p-value for mean day P&L > 0 under random signs (the null: no edge, symmetric around zero)."""
    x = np.asarray(day_series, float)
    if len(x) == 0:
        return 1.0
    rng = np.random.default_rng(seed)
    signs = rng.choice((-1.0, 1.0), size=(n, len(x)))
    null = (signs * np.abs(x)).mean(axis=1)
    return float((1 + (null >= x.mean()).sum()) / (n + 1))


def twin_p(real: float, twins: Iterable[float]) -> float:
    """One-sided p-value of the real result against random-entry twins (same trade count, random bars / sides)."""
    t = np.asarray(list(twins), float)
    return float((1 + (t >= real).sum()) / (len(t) + 1))


# ---------------------------------------------------------------------------------------------- overfitting
def bh(pvals: Iterable[float]) -> np.ndarray:
    """Benjamini-Hochberg q-values, in the input order. A missing p (NaN) counts as 1 (8 Dec review: one NaN used to turn
    every q into NaN, so no finalist would ever show); it still counts in m, as the test was tried."""
    p = np.asarray(list(pvals), float)
    p = np.where(np.isnan(p), 1.0, p)
    m = len(p)
    if m == 0:
        return p
    o = np.argsort(p)
    q = p[o] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(m)
    out[o] = np.minimum(q, 1.0)
    return out


def neighbours_ok(grid: dict, cell: tuple, ok: Callable[[float], bool] = lambda v: v > 0) -> bool:
    """True if the cell and every cell one step away on each parameter axis (where it exists) pass `ok`. grid maps
    parameter tuples (each index into its axis) to a value."""
    if cell not in grid or not ok(grid[cell]):
        return False
    for i in range(len(cell)):
        for step in (-1, 1):
            nb = cell[:i] + (cell[i] + step,) + cell[i + 1:]
            if nb in grid and not ok(grid[nb]):
                return False
    return True


# ---------------------------------------------------------------------------------------------- look-ahead
def scramble_guard(fn: Callable[[np.ndarray, int], object], data: np.ndarray, t: int, seed: int = 3, tries: int = 3) -> bool:
    """True if fn(data, t) is unchanged when every row after t is replaced by noise (several times). fn must read only
    rows <= t to pass."""
    base = fn(np.array(data, copy=True), t)
    rng = np.random.default_rng(seed)
    for _ in range(tries):
        d = np.array(data, dtype=float, copy=True)
        if t + 1 < len(d):
            d[t + 1:] = rng.normal(size=d[t + 1:].shape) * (np.nanstd(d) + 1.0) + np.nanmean(d)
        got = fn(d, t)
        if not _same(base, got):
            return False
    return True


def _same(a, b) -> bool:
    try:
        return bool(np.allclose(np.asarray(a, float), np.asarray(b, float), equal_nan=True))
    except (TypeError, ValueError):
        return a == b


# ---------------------------------------------------------------------------------------------- the record
TESTS = ("costs", "walk_forward", "monte_carlo", "permutation", "overfitting", "lookahead", "survivorship", "paper_forward")


def record(**outcomes: str) -> dict:
    """The `validation:` block for an experiment entry. Every test in TESTS must be given. Each value starts with
    "pass", "fail" or "n/a", then a short reason with numbers."""
    missing = [k for k in TESTS if k not in outcomes]
    if missing:
        raise ValueError(f"validation needs every test; missing {missing}")
    bad = [k for k, v in outcomes.items() if not str(v).lower().startswith(("pass", "fail", "n/a"))]
    if bad:
        raise ValueError(f"each outcome starts with pass / fail / n/a: {bad}")
    return {k: outcomes[k] for k in TESTS}
