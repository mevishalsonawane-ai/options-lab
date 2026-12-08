"""R196 (Liquidity) signals: LiquidityRules.kt's pool-on-swing break on each book's index candles, via h4's port
(research/hunt/h4/comps.py: fold, swing_zones, pool_zones - the same code h4 validated), with the facts the gates and
the exits need. Signal source: the index. PREREG.md "The base recipe".

    python3 -I research/hunt/r196_pr19_reproduce/liq/liq196signals.py      # -> <OUT>/signals.parquet

Each row is one book's signal bar (before any gate): index, book, minutes, day, done (bar close, minute of day), side,
level (the pool's edge), target (the next level ahead or NaN), the bar's O H L C, room_ok (hasRoom), and exit_at (h4: the
first failed-break / new-liquidity bar close after it, minute of day, NaN if none). Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import liq196cfg as K
import r29data as D29
import comps as H4                     # research/hunt/h4/comps.py


def opposing_wick(o: float, h: float, l: float, c: float, side: int) -> float:
    """LiquidityRules.opposingWick: the wick against the trade as a share of the bar's range (call: upper wick; put:
    lower wick); 0 for a flat bar or a non-finite price. Pure."""
    if not all(np.isfinite(x) for x in (o, h, l, c)):
        return 0.0
    rng = h - l
    if not rng > 0.0:
        return 0.0
    w = h - max(o, c) if side > 0 else min(o, c) - l
    return float(min(max(w / rng, 0.0), 1.0))


def passes_wick(o, h, l, c, side: int, max_wick: float = K.MAX_WICK) -> bool:
    """LiquidityRules.passesAbsorptionGate: strictly below the ceiling. Pure."""
    return side != 0 and opposing_wick(o, h, l, c, side) < max_wick - 1e-12


def has_room(side: int, target, close: float, istop: float) -> bool:
    """LiquidityRules.hasRoom: no level ahead counts as room; else the target must be >= 1 index stop away. Pure."""
    if target is None or not np.isfinite(target):
        return True
    return side * (target - close) >= istop


def book_signals(ones: list, day: date, tf: int, istop: float) -> list:
    """The signals on `day` of one book from 1-minute index rows `ones` [(day, minute of day, o, h, l, c)] covering the
    history and the day. h4's liq_ext_signals loop, without the room / expiry decision (kept as a column)."""
    bars = H4.fold(ones, tf)
    if len(bars) < 2 * H4.L + 2:
        return []
    O = np.array([b[2] for b in bars]); Hh = np.array([b[3] for b in bars])
    Lo = np.array([b[4] for b in bars]); Cl = np.array([b[5] for b in bars])
    sw_, po = H4.swing_zones(Hh, Lo, Cl), H4.pool_zones(O, Hh, Lo, Cl)
    zones = sw_ + po
    n = len(bars)
    is_today = [b[0] == day for b in bars]
    bar_end = [b[1] + tf if is_today[k] else -1 for k, b in enumerate(bars)]
    by_break = {}
    for p in po:
        if p.broken >= 0:
            by_break.setdefault(p.broken, []).append(p)
    out = []
    for i in range(n):
        if not is_today[i] or bars[i][1] + tf > 930 or i not in by_break:
            continue
        pool = None
        for p in by_break[i]:
            if p.known > i:
                continue
            if any(s.side == p.side and s.bottom <= p.top and p.bottom <= s.top and s.known <= i
                   and (s.broken < 0 or s.broken >= i) for s in sw_):
                pool = p
                break
        if pool is None:
            continue
        done = bar_end[i]
        if done < K.WIN_FROM or done > K.WIN_TO:
            continue
        side, close = pool.side, Cl[i]
        ahead = [q.edge for q in zones if q.side == side and q.known <= i and (q.broken < 0 or q.broken > i)
                 and side * (q.edge - close) > 0]
        target = (min(ahead) if side > 0 else max(ahead)) if ahead else np.nan
        level = pool.edge
        fb = next((bar_end[k] for k in range(i + 1, n) if side * (Cl[k] - level) < 0), None)
        nl = [bar_end[z.known] for z in zones if z.side == side and z.known >= i + 1]
        nl = min(nl) if nl else None
        xa = [v for v in (fb, nl) if v is not None and v > 0]
        out.append(dict(done=int(done), side=int(side), level=float(level), target=float(target),
                        o=float(O[i]), h=float(Hh[i]), l=float(Lo[i]), c=float(close),
                        room_ok=bool(has_room(side, target, close, istop)),
                        exit_at=float(min(xa)) if xa else np.nan))
    return out


def index_signals(und: str, books: dict) -> pd.DataFrame:
    """Every signal of the books of one index, 1 Jul 2024 - 13 Nov 2026."""
    M = D29.load_index(und)
    M = M[M.flag == "ok"]
    M["d"] = pd.to_datetime(M.day).dt.date
    byday = {d: [(d, int(m) + K.OPEN_M, float(o), float(h), float(lo), float(c))
                 for m, o, h, lo, c in zip(g.minute.values, g.open.values, g.high.values, g.low.values, g.close.values)]
             for d, g in M.groupby("d")}
    days = sorted(byday)
    rows = []
    for d in days:
        if d < K.FIRST_TRADE or d > K.LAST:
            continue
        today = byday[d]
        hist = [b for dd in days if d - timedelta(days=K.HIST_DAYS) <= dd < d for b in byday[dd]]
        enough = len(today) >= K.MIN_MINUTES
        for name, (u, tf) in books.items():
            if u != und:
                continue
            if not enough:
                rows.append(dict(und=und, book=name, minutes=tf, day=d, short_day=True))
                continue
            for s in book_signals(hist + today, d, tf, K.IDX_STOP[und]):
                rows.append(dict(und=und, book=name, minutes=tf, day=d, short_day=False, **s))
    return pd.DataFrame(rows)


def build() -> pd.DataFrame:
    parts = [index_signals(u, K.BOOKS) for u in K.UNDS]
    S = pd.concat(parts, ignore_index=True)
    S.to_parquet(K.OUT / "signals.parquet")
    return S


if __name__ == "__main__":
    S = build()
    print(S.groupby("book").size().to_dict())
