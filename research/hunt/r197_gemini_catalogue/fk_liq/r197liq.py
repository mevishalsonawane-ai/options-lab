"""R197 Suite 3 extension: the Liquidity full book audit (PREREG.md) - every book alone, the pooled 10-chart raw base and
12 single-filter ablations with a paired day-level test and Benjamini-Hochberg.

    python3 -I research/hunt/r197_gemini_catalogue/fk_liq/r197liq.py      # needs r197build.py audit first

Writes results/r197_liqbooks.json (aggregates only). Signal source: the index; only the ATM option is bought.
Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

import r197cfg as K
import r197rules as R
import liq196signals as SG

GEMINI = {"strad_exp": dict(net=120550, pf=1.51, max_dd=19179), "wick": dict(net=102650), "raw": dict(net=64258),
          "strad_dec": dict(net=-37606)}
EX_BN = ("FIN30", "MID15", "NIFTY15", "SENSEX15", "FIN5", "MID5", "NIFTY5", "SENSEX5")


def load() -> pd.DataFrame:
    a = pd.read_parquet(K.OUT / "liq_audit.parquet")
    a["day"] = pd.to_datetime(a.day).dt.date
    a["arm"] = "LIQ"
    return a


def masks(a: pd.DataFrame) -> dict:
    """PREREG's 12 single filters as boolean masks over the audit table."""
    wick = np.array([SG.passes_wick(o, h, l, c, s, K.KL.MAX_WICK) for o, h, l, c, s in zip(a.o, a.h, a.l, a.c, a.side)])
    body = np.array([R.body_pass(o, h, l, c, s, 0.50) for o, h, l, c, s in zip(a.o, a.h, a.l, a.c, a.side)])
    ema = np.array([R.ema_pass(x, e, s) for x, e, s in zip(a.nifty5_close, a.nifty5_ema20, a.side)])
    st = a.strad.astype(float)
    return {"wick": wick, "subhl": a.subhl.astype(bool).values, "body": body,
            "strad_exp": (np.isfinite(st) & (st > 0)).values, "strad_dec": (np.isfinite(st) & (st < 0)).values,
            "ema": ema, "oi": a.oi_unwind.astype(bool).values,
            "dte": (np.isfinite(a.dte.astype(float)) & (a.dte.astype(float) >= K.DTE_MIN)).values,
            "morning": (a.er < K.NOON_ROW).values, "afternoon": (a.er >= K.NOON_ROW).values,
            "ltf5": (a.minutes == 5).values, "htf": (a.minutes > 5).values}


def walk(c: pd.DataFrame) -> pd.DataFrame:
    """One account, one position, HTF-first (the table's `order`), R196's Liquidity rules (ok = filled and Rs 56k)."""
    return R.shared_walk(c, "liq")


def short(s: dict) -> dict:
    return {k: s[k] for k in ("trades", "days", "win", "net", "net_2x", "pf", "max_dd", "worst_month", "day_t")}


def periods(tr: pd.DataFrame) -> dict:
    return {p: short(R.both(R.in_period(tr, a, b))) for p, (a, b) in K.PERIODS.items()}


def main():
    a = load()
    M = masks(a)
    res = {"funnel": dict(candidates=int(len(a)), usable=int(a.ok.sum()),
                          by_book={b: int(n) for b, n in a.groupby("book").size().items()},
                          filter_pass_rate={k: round(float(v.mean()), 4) for k, v in M.items()})}
    # parity with R196: the 8 Ex-BN books with UP-3's two gates = R196 A; the 10 books with them = R196 H
    up3 = M["wick"] & M["strad_exp"]
    chk = {}
    for name, books in (("A", EX_BN), ("H", K.BOOKS10)):
        w = walk(a[a.book.isin(books) & up3])
        ref = pd.read_parquet(K.KL.OUT / f"liq_trades_{name}.parquet")
        chk[name] = dict(r197=int(len(w)), r196=int(len(ref)), net_r197=round(float(w.net.sum())),
                         net_r196=round(float(ref.net.sum())))
    res["checks"] = chk
    print(chk, flush=True)
    # every book alone
    res["per_book"] = {b: {"raw": periods(walk(a[a.book == b])), "up3": periods(walk(a[(a.book == b) & up3]))}
                       for b in K.ALL_BOOKS}
    # pooled 10-chart raw base and the ablations
    base = a.book.isin(K.BOOKS10).values
    raw = walk(a[base])
    res["raw10"] = periods(raw)
    abl, p_full, p_hold = {}, {}, {}
    for f in K.FILTERS:
        tr = walk(a[base & M[f]])
        e = {"periods": periods(tr), "paired": {}}
        for p, (x, y) in K.PERIODS.items():
            e["paired"][p] = R.paired_day_test(R.in_period(tr, x, y), R.in_period(raw, x, y))
        abl[f] = e
        p_full[f] = e["paired"]["jul24_oct26"]["p"]
        p_hold[f] = e["paired"]["jan_oct_2026"]["p"]
    q_full, q_hold = R.bh(p_full), R.bh(p_hold)
    for f in K.FILTERS:
        abl[f]["bh_q_jul24_oct26"] = q_full[f]
        abl[f]["bh_q_jan_oct_2026"] = q_hold[f]
        pd_ = abl[f]["paired"]
        abl[f]["helps"] = bool(q_full[f] is not None and q_full[f] <= K.BH_Q
                               and (pd_["design"]["mean"] or 0) > 0 and (pd_["jan_oct_2026"]["mean"] or 0) > 0)
    res["ablations"] = abl
    # Gemini's numbers under three readings (descriptive)
    exbn = a.book.isin(EX_BN).values
    readings = {}
    for lab, sel, how in (("pooled 10 books, one position", base, "pool"), ("10 books each alone, summed", base, "sum"),
                          ("pooled Ex-BN 8 books, one position", exbn, "pool")):
        r = {}
        for f in ("raw", "wick", "strad_exp", "strad_dec"):
            m = sel if f == "raw" else (sel & M[f])
            if how == "pool":
                tr = walk(a[m])
            else:
                tr = pd.concat([walk(a[m & (a.book == b).values]) for b in K.BOOKS10], ignore_index=True)
            r[f] = periods(tr)
        readings[lab] = r
    res["gemini_readings"] = readings
    res["gemini_claim"] = GEMINI
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_liqbooks.json").write_text(json.dumps(res, indent=1, default=str))
    for f in K.FILTERS:
        s = abl[f]["periods"]["jul24_oct26"]
        print(f, s["trades"], s["win"], s["net"], s["pf"], s["max_dd"], s["day_t"], abl[f]["paired"]["jul24_oct26"],
              abl[f]["bh_q_jul24_oct26"], abl[f]["helps"], flush=True)
    print("raw", res["raw10"]["jul24_oct26"])
    return res


if __name__ == "__main__":
    main()
