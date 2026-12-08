"""R204 pure pieces (PREREG.md, Amendment A). numpy / pandas only; no data is read here.

    r72_keep / liq_keep   the gates, R196's definitions and thresholds (unknown fails)
    lots_for              the sizing rule: 1 lot within Rs 50,000, or the most of 3, 2, 1 within it
    net_lots              a round trip's rupees at L lots: gross per lot x L less the charges on qty x L
    pool                  one configuration's candidates (arms, gates, indices, 13:30 cut)
    walk                  the strict one-position account across both arms (Liquidity first on a tie)
    claim_match / limits_fit / unseen_pass   the verdict rules fixed in Amendment A
    guard_unseen          the 2021-2023 read-once guard

Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import r204cfg as K

ARM_ORDER = {"LIQ": 0, "R72": 1}


def _fin(x) -> bool:
    return x is not None and isinstance(x, (int, float, np.floating, np.integer)) and math.isfinite(float(x))


# ------------------------------------------------------------------------------------------------ gates
def r72_keep(brk, wick, strad, fk, gates) -> bool:
    """R196 `r196study.keep` with the gate names given: brk >= 0.50, wick < 0.35, str > 0, fk >= 0.70. Unknown fails."""
    if "brk" in gates and not (_fin(brk) and brk >= K.MIN_BRK - K.EPS):
        return False
    if "wick" in gates and not (_fin(wick) and wick < K.MAX_WICK - K.EPS):
        return False
    if "str" in gates and not (_fin(strad) and strad > 0.0):
        return False
    if "fk" in gates and not (_fin(fk) and fk >= K.FK_R72 - K.EPS):
        return False
    return True


def liq_keep(wick, strad, fk, gates) -> bool:
    """R196 Liquidity's gates: straddle_vs_0920 > 0 (unknown fails), opposing wick < 0.35 (`passes_wick`), FK Parkinson /
    ATM IV >= 0.60 (unknown fails)."""
    if "str" in gates and not (_fin(strad) and strad > 0.0):
        return False
    if "wick" in gates and not (_fin(wick) and wick < K.MAX_WICK - K.EPS):
        return False
    if "fk" in gates and not (_fin(fk) and fk >= K.FK_LIQ - K.EPS):
        return False
    return True


# ------------------------------------------------------------------------------------------------ sizing
def lots_for(entry, qty, sized: bool, cap: float = K.CAP, max_lots: int = K.MAX_LOTS) -> int:
    """Not sized: 1 if one lot (fill x qty) is within the cap, else 0. Sized: the largest L of max_lots..1 with fill x qty x L
    within the cap, else 0 (skipped)."""
    if not (_fin(entry) and _fin(qty)) or entry <= 0 or qty <= 0:
        return 0
    top = max_lots if sized else 1
    for n in range(top, 0, -1):
        if entry * qty * n <= cap + K.EPS:
            return n
    return 0


def net_lots(entry: float, exit_px: float, qty: float, lots: int, charge) -> float:
    """(exit - entry) x qty x lots less charge(buy, price, quantity) on both orders at qty x lots."""
    q = qty * lots
    return (exit_px - entry) * q - charge(True, entry, q) - charge(False, exit_px, q)


# ------------------------------------------------------------------------------------------------ pool and walk
def pool(c: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """The candidates one configuration may take: its arms, each arm's gates, its indices and (cut) entry row <= 13:30.
    `c` columns: arm, und, e, brk, wick, strad, fk."""
    keep = np.zeros(len(c), bool)
    arm = c.arm.values
    for i, r in enumerate(c.itertuples(index=False)):
        if r.und not in cfg["unds"]:
            continue
        if cfg["cut"] and r.e > K.LAST_ENTRY_ROW:
            continue
        if arm[i] == "R72" and cfg["r72"] is not None:
            keep[i] = r72_keep(r.brk, r.wick, r.strad, r.fk, cfg["r72"])
        elif arm[i] == "LIQ" and cfg["liq"] is not None:
            keep[i] = liq_keep(r.wick, r.strad, r.fk, cfg["liq"])
    return c[keep]


def walk(c: pd.DataFrame, price: str, sized: bool, per_arm_day: int | None = None) -> pd.DataFrame:
    """Strict one position in the whole account. `c`: day, e (entry row), arm, rank (within-arm order, lower first), und and
    the pricing's columns <price>_ok, _entry, _qty, _xr. In order (day, entry row, Liquidity first, rank, index), take a
    candidate when it filled, its lots (lots_for) are >= 1, R72's index has < 3 entries that day, and its entry row is after
    the open trade's exit row. per_arm_day (Amendment B, post hoc): at most that many trades a day per arm. Returns the taken
    rows with a `lots` column."""
    if not len(c):
        return c.assign(lots=pd.Series(dtype=int))
    x = c.assign(_a=c.arm.map(ARM_ORDER)).sort_values(["day", "e", "_a", "rank", "und"], kind="mergesort")
    ok, en, qt, xr = (x[f"{price}_{k}"].values for k in ("ok", "entry", "qty", "xr"))
    days, es, arms, unds = x.day.values, x.e.values, x.arm.values, x.und.values
    taken, lots = [], []
    day, free_after, n_idx, n_arm = None, -1, {}, {}
    for i in range(len(x)):
        if days[i] != day:
            day, free_after, n_idx, n_arm = days[i], -1, {}, {}
        if not ok[i]:
            continue
        n = lots_for(float(en[i]), float(qt[i]), sized)
        if n <= 0:
            continue
        if arms[i] == "R72" and n_idx.get(unds[i], 0) >= K.MAX_PER_INDEX_DAY:
            continue
        if per_arm_day is not None and n_arm.get(arms[i], 0) >= per_arm_day:
            continue
        if es[i] <= free_after:
            continue
        taken.append(i)
        n_arm[arms[i]] = n_arm.get(arms[i], 0) + 1
        lots.append(n)
        free_after = int(xr[i])
        if arms[i] == "R72":
            n_idx[unds[i]] = n_idx.get(unds[i], 0) + 1
    out = x.iloc[taken].drop(columns=["_a"]).copy()
    out["lots"] = lots
    return out


def trade_nets(t: pd.DataFrame, price: str) -> tuple[np.ndarray, np.ndarray]:
    """1x and 2x nets of walked trades at their lots (columns <price>_net<L> and <price>_net<L>_2x)."""
    n1 = np.array([getattr(r, f"{price}_net{int(r.lots)}") for r in t.itertuples()], float) if len(t) else np.zeros(0)
    n2 = np.array([getattr(r, f"{price}_net{int(r.lots)}_2x") for r in t.itertuples()], float) if len(t) else np.zeros(0)
    return n1, n2


# ------------------------------------------------------------------------------------------------ verdict rules
def claim_match(ours: dict, claim: dict, tol: dict = K.TOL) -> dict:
    """Per field within R196's tolerance (trades +-15%, win +-4 points, net +-25%); 'reproduces' when all stated ones hold."""
    out = {}
    if claim.get("trades"):
        out["trades"] = abs(ours["trades"] - claim["trades"]) <= tol["trades"] * claim["trades"]
    if claim.get("win") is not None and ours.get("win") is not None:
        out["win"] = abs(ours["win"] - claim["win"]) <= tol["win"] + 1e-9
    if claim.get("net"):
        out["net"] = abs(ours["net"] - claim["net"]) <= tol["net"] * abs(claim["net"])
    out["reproduces"] = bool(out) and all(out.values())
    return out


def limits_fit(s: dict, col: str = "1x", lim: dict = K.LIMITS) -> dict:
    """Max DD of the daily equity <= Rs 40,000 and worst month >= -Rs 13,000."""
    dd = s.get("max_dd") or 0
    wm = s["worst_month"][1] if s.get("worst_month") else 0
    return dict(max_dd=dd, worst_month=wm, dd_ok=dd <= lim["max_dd"], month_ok=wm >= lim["worst_month"],
                fits=bool(dd <= lim["max_dd"] and wm >= lim["worst_month"]))


def unseen_pass(total: dict, in_win, pas: dict = K.PASS) -> dict:
    """Amendment A's bar on the 2021-2023 total: net at 2x > 0, day-t at 2x >= 2.0, win within 10 points of in-sample."""
    n2 = total.get("net_2x")
    t2 = total.get("day_t_2x")
    w = total.get("win")
    c1 = n2 is not None and n2 > 0
    c2 = t2 is not None and t2 >= pas["t_min"]
    c3 = w is not None and in_win is not None and abs(w - in_win) <= pas["win_tol"] + 1e-9
    return dict(net_2x_pos=c1, day_t_2x_ge_2=c2, win_within_10=c3, passes=bool(c1 and c2 and c3))


def signals_equal(a: pd.DataFrame, b: pd.DataFrame, tol: float = 1e-9) -> bool:
    """Two signal tables of one book are the same, row by row (NaN equals NaN): day, short_day, room_ok and the numbers."""
    if len(a) != len(b):
        return False
    a, b = a.reset_index(drop=True), b.reset_index(drop=True)
    def norm(v):
        if v is None or (isinstance(v, float) and v != v):
            return "none"
        return str(bool(v)) if isinstance(v, (bool, np.bool_)) else str(v)
    for col in ("day", "short_day", "room_ok"):
        if [norm(v) for v in a[col].tolist()] != [norm(v) for v in b[col].tolist()]:
            return False
    for col in ("done", "side", "level", "target", "o", "h", "l", "c", "exit_at"):
        x, y = a[col].astype(float).values, b[col].astype(float).values
        if not ((np.isnan(x) == np.isnan(y)).all() and np.allclose(np.nan_to_num(x), np.nan_to_num(y), rtol=0, atol=tol)):
            return False
    return True


def guard_unseen(flag: Path = K.UNSEEN_FLAG) -> str:
    """Read-once guard: refuses if the flag exists; else writes the UTC time first and returns it."""
    flag = Path(flag)
    if flag.exists():
        raise RuntimeError(f"2021-2023 already read for R204 at {flag.read_text().strip()}; refusing a second read")
    flag.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    flag.write_text(now + "\n")
    return now
