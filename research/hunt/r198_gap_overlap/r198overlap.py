"""R198 Task B (PREREG.md): Liquidity trade lists with the exit minute, and R72 + Liquidity under ONE open position in the
whole account (Liquidity first on the same minute, otherwise first come first served), with PR 19's sizing (one trade a day
per arm, entries until 13:30, R72 Rs 40k up to 2 lots, Liquidity Rs 50k up to 5).

Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

import r198cfg as K
import r198gap as G
import r198sim as SM
import liq196study as LS
import r196combine as C

COMBOS = {"PR19 (R72 B2x + Liq A)": (("str", "brk", "wick"), "A", "r72_trades_B2x", "liq_trades_A"),
          "PR19+FK (R72 F1 + Liq FK)": (("str", "brk", "wick", "fk"), "FK", "r72_trades_F1", "liq_trades_FK")}
ARM_ORDER = {"LIQ": 0, "R72": 1}


# ------------------------------------------------------------------------------------------------ the walk (pure)
def strict_walk(events: list, *, sized: bool, account: bool = True, last_row: int = K.LAST_ENTRY_ROW,
                budgets: dict = K.BUDGET) -> tuple[list, dict]:
    """Events: dicts with day, arm ('R72' | 'LIQ'), e (entry row), exit_row, rank (within-arm order), entry, qty, net.
    In time order (same minute: Liquidity first, then the arm's own rank), take an event when its entry is by `last_row`,
    its arm has not traded that day, (sized) one lot fits the arm's budget, and (account) no trade of either arm is open
    (its entry row must be after the open trade's exit row). Returns (taken events with 'lots', counts of skips)."""
    order = sorted(events, key=lambda x: (x["day"], x["e"], ARM_ORDER[x["arm"]], x["rank"]))
    busy = None
    done: set = set()
    out, cnt = [], {"late": 0, "arm_done": 0, "budget": 0, "busy": 0, "taken": 0}
    for x in order:
        if x["e"] > last_row:
            cnt["late"] += 1
            continue
        if (x["day"], x["arm"]) in done:
            cnt["arm_done"] += 1
            continue
        lots = 1
        if sized:
            b, m = budgets[x["arm"]]
            lots = C.lots_for(x["entry"], x["qty"], b, m)
            if lots <= 0:
                cnt["budget"] += 1
                continue
        if account and busy is not None and busy[0] == x["day"] and x["e"] <= busy[1]:
            cnt["busy"] += 1
            continue
        busy = (x["day"], x["exit_row"])
        done.add((x["day"], x["arm"]))
        cnt["taken"] += 1
        out.append(dict(x, lots=lots))
    return out, cnt


def period_stats(taken: list) -> dict:
    df = pd.DataFrame(taken) if taken else pd.DataFrame(columns=["day", "arm", "net", "lots"])
    out = {}
    for p, (a, b) in K.PERIODS.items():
        s = df[(df.day >= a) & (df.day <= b)] if len(df) else df
        out[p] = dict(stats=C.stats(s.net.astype(float) * s.lots.astype(float), s.day) if len(s)
                      else C.stats(pd.Series([], dtype=float), pd.Series([], dtype=object)),
                      by_arm={arm: g.shape[0] for arm, g in s.groupby("arm")} if len(s) else {})
    return out


# ------------------------------------------------------------------------------------------------ inputs
def liq_events(ld: G.LiqData, variant: str, cfg: dict | None = None) -> list:
    """Every gated Liquidity signal of `variant`, priced alone (R196 defaults), as an event."""
    cfg = cfg or G.cfg_of()
    v = LS.VARIANTS[variant]
    cands, _ = LS.candidates(ld.S, v, ld.data)
    run = G.liq_make_sim(v, ld.data, cfg)
    out = []
    for c in cands:
        t = run(c)
        if isinstance(t, str):
            continue
        out.append(dict(day=t["day"], arm="LIQ", e=t["e"], exit_row=t["exit_row"], rank=t["rank"], entry=t["entry"],
                        qty=t["qty"], net=t["net"], und=t["und"], book=t["book"]))
    return out


def r72_events(cands: list, filters, cfg: dict | None = None) -> list:
    """Every R72 break passing `filters`, priced alone (R196 defaults), as an event (rank: highest break strength)."""
    cfg = cfg or G.cfg_of()
    out = []
    for c in cands:
        if not G.RS.keep(c, filters):
            continue
        r = G.r72_price(c, cfg)
        if not r["filled"]:
            continue
        out.append(dict(day=date.fromordinal(int(c["day"])), arm="R72", e=int(c["er"]), exit_row=r["exit_row"],
                        rank=(-(c["brk"] if c["brk"] is not None else -1e9), c["und"]), entry=r["entry"], qty=r["qty"],
                        net=r["net"], und=c["und"], book=None))
    return out


def r196_combine(r72_list: str, liq_list: str) -> dict:
    """R196's per-arm combine as it is (its saved lists, first trade a day by 13:30), without writing its results."""
    t = pd.concat([C.load(r72_list, "R72"), C.load(liq_list, "LIQ")], ignore_index=True)
    out = {}
    for p, (a, b) in K.PERIODS.items():
        s = t[(t.day >= a) & (t.day <= b)]
        z = s[s.sized_lots > 0]
        out[p] = {"1 lot": C.stats(s.net, s.day), "sized": C.stats(z.net * z.sized_lots, z.day)}
    return out


def liq_exit_lists(ld: G.LiqData, variants=("A", "FK")) -> dict:
    """R196's Liquidity lists re-run with the exit minute; saved to <OUT>/liq_trades_<v>_exit.parquet."""
    K.OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    for v in variants:
        df = G.liq_trades(ld, G.cfg_of(), v)
        keep = ["day", "entry_time", "exit_time", "und", "book", "minutes", "side", "strike", "lots", "qty", "entry", "exit",
                "exit_row", "net", "exit_reason", "straddle_vs_0920"]
        df[keep].to_parquet(K.OUT / f"liq_trades_{v}_exit.parquet", index=False)
        res[v] = df[keep]
    return res
