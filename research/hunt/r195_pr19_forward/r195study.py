"""R195 (PREREG.md): PR 19's R72 and Liquidity entry filters on 20 Nov 2024 - 13 Nov 2026, with and without each one, on
R186's engine (real option minutes, dated Zerodha charges, R17 fills) and the exit rule the app runs today.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r186_fixed_profit/r186study.py gap-build        # R51 clean stores to 13 Nov 2026
    env $X python3 research/hunt/r195_pr19_forward/r195study.py run              # -> results/r195.json

Signal source: the index (R72: the five indices' 5-minute Donchian-20 breadth break; Liquidity 15+5: the index's 15 / 5
minute bars). Only the option is traded. The trades stay in ~/.cache (never in git). Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "r186_fixed_profit"))
import r195rules as RR  # noqa: E402

LO, HI = date(2024, 11, 20), date(2026, 11, 13)
PERIODS = {"all": (LO, HI), "2024-11..2025-12": (LO, date(2025, 12, 31)),
           "2026-01..2026-10": (date(2026, 1, 1), date(2026, 10, 31)), "2026-11-01..13": (date(2026, 11, 1), HI)}
LAST_ENTRY_ROW = 255            # HybridBudgetSizing.LAST_ENTRY_MINUTE (13:30)
R72_VARIANTS = {                # name: (exbn, wick, strength, sizing day cap)
    "APP": (False, False, False, False),
    "EXBN": (True, False, False, False),
    "WICK": (False, True, False, False),
    "BRK": (False, False, True, False),
    "PR19": (True, True, True, False),
    "PR19+DAY1": (True, True, True, True),
}
LIQ_VARIANTS = {"APP": (False, False), "EXBN": (True, False), "WICK": (False, True), "UP3_NO_STRADDLE": (True, True)}


def _filtered(us: list, keep) -> list:
    """R115's filtered(): a candidate dropped before the walk frees its place (PR 19 drops the signal itself)."""
    out = []
    for key, cands, res, how in us:
        idx = [j for j, c in enumerate(cands) if keep(key, c)]
        if idx:
            out.append((key, [cands[j] for j in idx], [res[j] for j in idx], how))
    return out


def _side(c) -> int:
    return 1 if c["side"] == "C" else -1


def r72_bar_lookup():
    """(und, day, er) -> (o, h, l, c, break strength) from fam_r44's continuous 5-minute bars (the bars R72 reads)."""
    import fam_r44
    look = {}
    for u in ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"):
        d, b, o, h, l, c = fam_r44.bars5(u)
        h, l, c, o = (np.asarray(x, float) for x in (h, l, c, o))
        look[u] = (d, b, o, h, l, c, {(d[i], int(b[i])): i for i in range(len(d))})
    def get(und, day, er, side):
        d, b, o, h, l, c, pos = look[und]
        i = pos.get((day, er // 5 - 1))
        if i is None:
            return None, None
        return (o[i], h[i], l[i], c[i]), RR.break_strength(h, l, c, i, side)
    return get


def liq_bar(D, er: int, minutes: int):
    """The signal candle of a Liquidity book: index minutes er-minutes .. er-1 of the day (D.idx rows O, H, L, C)."""
    a = max(0, er - minutes)
    seg = D.idx[:, a:er]
    ok = np.isfinite(seg[3])
    if not ok.any():
        return None
    o = seg[0][ok][0]
    return (o, float(np.nanmax(seg[1][ok])), float(np.nanmin(seg[2][ok])), seg[3][ok][-1])


def run() -> dict:
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7, K6 = Z.S6, Z.R7, Z.K6
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), window=f"{LO} .. {HI}",
                         periods={k: [str(a), str(b)] for k, (a, b) in PERIODS.items()})}
    trades_all = {}

    # ---------------------------------------------------------------------------------------------- R72
    us0 = S6.units("R72", LO, HI)
    usA, _ = R7.apply_rule("R72", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R72", us0)
    get = r72_bar_lookup()
    info = {}
    for key, cands, _, _ in usA:
        for c in cands:
            info[(key[0], key[1], int(c["er"]), c["side"])] = get(key[0], key[1], int(c["er"]), _side(c))
    for name, (exbn, wick, strength, day1) in R72_VARIANTS.items():
        def keep(key, c, exbn=exbn, wick=wick, strength=strength, day1=day1):
            bar, brk = info[(key[0], key[1], int(c["er"]), c["side"])]
            if day1 and int(c["er"]) > LAST_ENTRY_ROW:
                return False
            if bar is None:
                return not (wick or strength) and (not exbn or key[0] in RR.EXEC_UNDERLYINGS)
            return RR.r72_keep(key[0], _side(c), bar, brk, exbn=exbn, wick=wick, strength=strength)
        us = _filtered(usA, keep)
        tr = S6.walk("R72", us, Z.priced("R72", us, 1, lock="L500"))
        tr = [t for t in tr if P.kept(t, sc, thr)]
        if day1:
            seen, tr2 = set(), []
            for t in sorted(tr, key=lambda t: (t["day"], t.get("er", 0))):
                if t["day"] not in seen:
                    seen.add(t["day"])
                    tr2.append(t)
            tr = tr2
        trades_all[f"R72:{name}"] = tr
        print("R72", name, len(tr), round(sum(t["net"] for t in tr)), flush=True)

    # ---------------------------------------------------------------------------------------------- Liquidity 15+5
    uL0 = S6.units("LIQ", LO, HI)
    uLA, _ = R7.apply_rule("LIQ", uL0, None)
    days = {u: M["r51data"].load(u) for u in {k[0] for k, *_ in uLA}}
    for name, (exbn, wick) in LIQ_VARIANTS.items():
        def keepL(key, c, exbn=exbn, wick=wick):
            if exbn and key[0] not in RR.EXEC_UNDERLYINGS:
                return False
            if wick:
                bar = liq_bar(days[key[0]][key[1]], int(c["er"]), int(c["book"]))
                return bar is not None and RR.passes_absorption(*bar, _side(c))
            return True
        us = _filtered(uLA, keepL)
        tr = S6.walk("LIQ", us, Z.priced("LIQ", us, 1, lock="LBE"))
        trades_all[f"LIQ:{name}"] = tr
        print("LIQ", name, len(tr), round(sum(t["net"] for t in tr)), flush=True)

    for k, tr in trades_all.items():
        for t in tr:
            t["day"] = t["day"] if isinstance(t["day"], date) else date.fromisoformat(str(t["day"]))
        out[k] = {}
        for p, (a, b) in PERIODS.items():
            sub = [t for t in tr if a <= t["day"] <= b]
            out[k][p] = RR.stats(sub)
            if p == "all":
                out[k]["by_index"] = {u: RR.stats([t for t in sub if t["und"] == u])
                                      for u in sorted({t["und"] for t in sub})}
    cache = Path(Z.os.environ["IRAALGO_CACHE"]) / "r195_trades.json"
    cache.write_text(json.dumps({k: [dict(und=t["und"], day=str(t["day"]), net=float(t["net"]), side=t.get("side"),
                                          why=t.get("why")) for t in v] for k, v in trades_all.items()}))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r195.json").write_text(json.dumps(out, indent=1, default=str))
    return out


def run_final() -> dict:
    """Amendment A: the shipped switch. OFF = today's app; ON = R72's app trades minus absorbed live copies (no re-fill),
    Liquidity's absorbed live entries refused (removed before the walk, as the app spends the bar)."""
    import r186study as Z
    Z._extend()
    Z.GAP_HI = HI
    M = Z.R7.mods()
    M["C"].open_final()
    S6, R7 = Z.S6, Z.R7
    out = {"_meta": dict(written=datetime.now(timezone.utc).isoformat(), window=f"{LO} .. {HI}", amendment="A",
                         periods={k: [str(a), str(b)] for k, (a, b) in PERIODS.items()})}
    sets = {}
    us0 = S6.units("R72", LO, HI)
    usA, _ = R7.apply_rule("R72", us0, None)
    P = S6.picker()
    sc, thr = P.scores("R72", us0)
    get = r72_bar_lookup()
    app = [t for t in S6.walk("R72", usA, Z.priced("R72", usA, 1, lock="L500")) if P.kept(t, sc, thr)]

    def absorbed(t):
        side = 1 if t["side"] == "C" else -1
        day = t["day"] if isinstance(t["day"], date) else date.fromisoformat(str(t["day"]))
        bar, _ = get(t["und"], day, int(t["er_sig"]), side)
        return None if bar is None else not RR.passes_absorption(*bar, side)
    on, held = RR.drop_absorbed(app, absorbed)
    sets["R72:OFF"], sets["R72:ON"], sets["R72:HELD_BACK"] = app, on, held
    print("R72", len(app), len(on), len(held), round(sum(t["net"] for t in held)), flush=True)
    uL0 = S6.units("LIQ", LO, HI)
    uLA, _ = R7.apply_rule("LIQ", uL0, None)
    days = {u: M["r51data"].load(u) for u in {k[0] for k, *_ in uLA}}
    sets["LIQ:OFF"] = S6.walk("LIQ", uLA, Z.priced("LIQ", uLA, 1, lock="LBE"))

    def keepL(key, c):
        bar = liq_bar(days[key[0]][key[1]], int(c["er"]), int(c["book"]))
        return bar is None or RR.passes_absorption(*bar, _side(c))
    usW = _filtered(uLA, keepL)
    sets["LIQ:ON"] = S6.walk("LIQ", usW, Z.priced("LIQ", usW, 1, lock="LBE"))
    for k, tr in sets.items():
        for t in tr:
            t["day"] = t["day"] if isinstance(t["day"], date) else date.fromisoformat(str(t["day"]))
        out[k] = {p: RR.stats([t for t in tr if a <= t["day"] <= b]) for p, (a, b) in PERIODS.items()}
        out[k]["by_index"] = {u: RR.stats([t for t in tr if t["und"] == u]) for u in sorted({t["und"] for t in tr})}
        print(k, out[k]["all"], flush=True)
    cache = Path(Z.os.environ["IRAALGO_CACHE"]) / "r195_final_trades.json"
    cache.write_text(json.dumps({k: [dict(und=t["und"], day=str(t["day"]), net=float(t["net"])) for t in v] for k, v in sets.items()}))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r195_final.json").write_text(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    {"run": run, "final": run_final}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
