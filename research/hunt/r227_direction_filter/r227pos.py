"""R227 position state (PREREG.md): a filter strategy's PyneCore position (long / short / flat) at an arm's decision minute,
from decisions known at or before that minute only.

Pure parts (tested in test_r227.py): `Minutes` (the index's 1-minute grid per session), `decision_key` (R226's mapping of a
fill to the minute that decided it, Amendment G order), `intervals` (each PyneCore position as [entry decision, exit
decision) in (day ordinal, minute row) keys) and `state_at`. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import glob
from pathlib import Path

import numpy as np
import pandas as pd

N = 375                                     # 09:15 .. 15:29
OPEN_MIN, CLOSE_MIN = 9 * 60 + 15, 15 * 60 + 30
TOL = 0.06
INF = float("inf")


class Minutes:
    """One index's minutes per session: days (ordinals), idx (days, 4, N) O H L C, NaN where the lake has no minute."""

    def __init__(self, days: np.ndarray, idx: np.ndarray):
        self.days = np.asarray(days, np.int64)
        self.idx = idx
        self._pos = {int(d): k for k, d in enumerate(self.days)}

    def day_index(self, ordinal: int) -> int:
        return self._pos.get(int(ordinal), -1)

    @classmethod
    def from_lake(cls, lake: Path, und: str, first: str = "2021-01-01") -> "Minutes":
        fs = sorted(glob.glob(str(Path(lake) / f"index_1m_{und}_20[0-9][0-9].parquet")))
        x = pd.concat([pd.read_parquet(f, columns=["ts", "open", "high", "low", "close"]) for f in fs])
        x["ts"] = pd.to_datetime(x.ts)
        if x.ts.dt.tz is None:
            x["ts"] = x.ts.dt.tz_localize("Asia/Kolkata")
        x["ts"] = x.ts.dt.tz_convert("Asia/Kolkata")
        m = x.ts.dt.hour * 60 + x.ts.dt.minute
        x = x[(m >= OPEN_MIN) & (m < CLOSE_MIN) & (x.close > 0) & (x.ts >= pd.Timestamp(first, tz="Asia/Kolkata"))]
        x = x.drop_duplicates("ts").sort_values("ts")
        d = x.ts.dt.date.map(lambda v: v.toordinal()).values
        r = (x.ts.dt.hour * 60 + x.ts.dt.minute - OPEN_MIN).values
        days = np.unique(d)
        k = np.searchsorted(days, d)
        idx = np.full((len(days), 4, N), np.nan)
        for j, c in enumerate(("open", "high", "low", "close")):
            idx[k, j, r] = x[c].values
        return cls(days, idx)


def _row(ts: pd.Timestamp) -> int:
    return int(ts.hour * 60 + ts.minute - OPEN_MIN)


def decision_key(m: Minutes, ts, price: float, tf: int, poc: bool = False, tol: float = TOL):
    """The (day ordinal, minute row) whose close decided a PyneCore fill at bar time `ts` and `price`, or None.
    R226's rules, Amendment G's order: with poc a fill at the bar's close -> the bar's last minute; a fill at the bar's open
    -> the minute before (a session's first bar: its own first minute, never earlier than the data); else the first minute
    of the bar touching the price; no minute touching it -> the bar's last minute (known no earlier than that)."""
    if ts is None or ts == "" or not np.isfinite(price):
        return None
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("Asia/Kolkata")
    t = t.tz_convert("Asia/Kolkata")
    o = t.date().toordinal()
    i = m.day_index(o)
    b = _row(t)
    if i < 0 or not 0 <= b < N:
        return None
    O, H, L, C = m.idx[i]
    last = -1
    for r in range(min(b + tf, N) - 1, b - 1, -1):
        if np.isfinite(C[r]):
            last = r
            break
    if poc and last >= 0 and abs(C[last] - price) <= tol:
        return (o, last)
    if np.isfinite(O[b]) and abs(O[b] - price) <= tol:
        return (o, b - 1 if b > 0 else 0)
    for r in range(b, min(b + tf, N)):
        if np.isfinite(L[r]) and L[r] - tol <= price <= H[r] + tol:
            return (o, r)
    return (o, last) if last >= 0 else None


def key_num(k) -> float:
    return INF if k is None else float(k[0] * 1000 + k[1])


def intervals(tr: dict, m: Minutes, tf: int, poc: bool = False, tol: float = TOL) -> np.ndarray:
    """Each PyneCore position as a row (start, end, side): start = its entry's decision key, end = its exit's decision key
    (inf while open at the data's end); sorted by start. Partial-exit rows of one entry are one position (its last exit)."""
    if not tr or not tr.get("n"):
        return np.zeros((0, 3))
    groups = {}
    for side, et, ep, xt, xp in zip(tr["side"], tr["et"], tr["ep"], tr["xt"], tr["xp"]):
        k = (str(et), int(side), round(float(ep), 2))
        g = groups.get(k)
        if g is None:
            groups[k] = [int(side), et, float(ep), xt, xp]
        elif xt and (not g[3] or pd.Timestamp(xt) > pd.Timestamp(g[3])):
            g[3], g[4] = xt, xp
    rows = []
    for side, et, ep, xt, xp in groups.values():
        s = decision_key(m, et, ep, tf, poc, tol)
        if s is None:
            continue
        e = decision_key(m, xt, float(xp), tf, poc, tol) if xt else None
        en = key_num(e) if xt else INF
        if xt and e is None:                          # an exit the minutes cannot place: past the data -> still open;
            xo = pd.Timestamp(xt).date().toordinal()  # else on a day / minute the lake lacks -> closed from its bar time
            en = INF if xo > int(m.days[-1]) else float(xo * 1000 + max(0, min(N - 1, _row(pd.Timestamp(xt)))))
        rows.append((key_num(s), en, side))
    a = np.array(sorted(rows), float) if rows else np.zeros((0, 3))
    return a


def state_at(iv: np.ndarray, T: float, look_back: int = 200) -> int:
    """+1 long / -1 short / 0 flat at decision key T: the latest-entered position with start <= T < end."""
    if not len(iv):
        return 0
    j = int(np.searchsorted(iv[:, 0], T, side="right")) - 1
    for k in range(j, max(-1, j - look_back), -1):
        if iv[k, 0] <= T < iv[k, 1]:
            return int(iv[k, 2])
    return 0


def keep(rule: str, side: int, st: int) -> bool:
    """AGREE: the filter must hold the trade's side; NOTOPP: it must not hold the opposite side."""
    if rule == "AGREE":
        return st == side
    if rule == "NOTOPP":
        return st != -side
    raise ValueError(rule)
