"""R197 D6 (PREREG.md): R195's reading of PR 19's NIFTY expiry-day arm (r195d6.py), unchanged, run on every NIFTY expiry day
by R29's rule: first on 21 Nov 2024 - 13 Nov 2026 (to compare with R195's 39 trades), then once on Aug 2021 - Dec 2023 (outside
PR 19's sample). Also by weekly / monthly expiry and with the signal's strike moved 1 in / out of the money.

    python3 -I research/hunt/r197_gemini_catalogue/expiry_nn/r197d6.py      # -> results/r197_d6.json

The per-day signal code is r195d6.run's loop split in two (signals, then trades) so it can run on both eras and at other
strikes; the rule's pure parts (side_at, live_call_delta, round100_break, exit_px) are imported from r195d6. Fills x1.0005
/ x0.9995, stop sold at min(open, stop) x 0.999, 15:05 exit; dated Zerodha charges (hunt/r51/engine.charges).
Signal source: the NIFTY index 5-minute close crossing a round 100, chain filters. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r197cfg as K  # noqa: E402
import r197data as DA  # noqa: E402
import r197cal as CAL  # noqa: E402
import r195d6 as D6  # noqa: E402
import r195rules as RR  # noqa: E402

sys.path.insert(0, str(K.ROOT / "research" / "hunt" / "r51"))
import r51cfg as K51  # noqa: E402
import engine as E  # noqa: E402

GRID = range(555, 930)


def day_signals(I: pd.DataFrame, O: pd.DataFrame) -> tuple:
    """r195d6.run's per-day signal loop: [(closes_at, side +1/-1, ATM strike)] in time order, and the by-strike pivots."""
    I = I.copy()
    O = O.copy()
    I["m"] = I.ts.dt.hour * 60 + I.ts.dt.minute
    O["m"] = O.ts.dt.hour * 60 + O.ts.dt.minute
    I = I.drop_duplicates("m", keep="first")              # the 2021-23 files repeat a few minutes: first print kept
    ic = I.set_index("m").close.reindex(GRID)
    piv = {f: O.pivot_table(index="m", columns=["side", "offset"], values=f, aggfunc="first").reindex(GRID)
           for f in ("close", "open", "low", "iv", "volume", "oi", "strike")}
    by_strike = {f: O.pivot_table(index="m", columns=["side", "strike"], values=f, aggfunc="first").reindex(GRID)
                 for f in ("close", "open", "low", "oi")}

    def g(f, side, off, m):
        try:
            return float(piv[f][(side, off)].get(m, np.nan))
        except KeyError:
            return float("nan")

    def strike_oi(side, k, m):
        try:
            return float(by_strike["oi"][(side, k)].get(m, np.nan))
        except KeyError:
            return float("nan")

    bars = [(m0 + 4, float(ic.get(m0 + 4, np.nan))) for m0 in range(555, 930, 5)]
    vols, deltas, sig = [], [], []
    for j, (mlast, close) in enumerate(bars):
        vol15 = np.nan
        ce_v = sum(np.nansum(piv["volume"][("C", o)].loc[mlast - 14:mlast]) for o in range(-2, 3)
                   if ("C", o) in piv["volume"])
        pe_v = sum(np.nansum(piv["volume"][("P", o)].loc[mlast - 14:mlast]) for o in range(-2, 3)
                   if ("P", o) in piv["volume"])
        if pe_v > 0:
            vol15 = ce_v / pe_v
        ce0, pe0 = g("close", "C", 0, mlast), g("close", "P", 0, mlast)
        iv = np.nanmean([g("iv", "C", 0, mlast), g("iv", "P", 0, mlast)])
        delta = D6.live_call_delta(close, ce0, pe0, iv, mlast + 1 - 555)
        prev_vols = [v for v in vols[-12:] if np.isfinite(v)]
        vols.append(vol15)
        deltas.append(delta)
        closes_at = mlast + 1
        if j == 0 or closes_at < D6.FIRST or closes_at > D6.LAST or j < 3:
            continue
        r100 = D6.round100_break(bars[j - 1][1], close)
        if r100 == 0:
            continue
        k_atm = g("strike", "C", 0, mlast)
        oi_c = {o: g("oi", "C", o, mlast) for o in range(-10, 11)}
        oi_p = {o: g("oi", "P", o, mlast) for o in range(-10, 11)}
        st_c = {o: g("strike", "C", o, mlast) for o in range(-10, 11)}
        st_p = {o: g("strike", "P", o, mlast) for o in range(-10, 11)}
        okc = [o for o in oi_c if np.isfinite(oi_c[o]) and np.isfinite(st_c[o])]
        okp = [o for o in oi_p if np.isfinite(oi_p[o]) and np.isfinite(st_p[o])]
        oc_now, oc_30 = strike_oi("C", k_atm, mlast), strike_oi("C", k_atm, mlast - 30)
        op_now, op_30 = strike_oi("P", k_atm, mlast), strike_oi("P", k_atm, mlast - 30)
        pcr_now = np.nansum([oi_p[o] for o in okp]) / max(np.nansum([oi_c[o] for o in okc]), 1.0)
        pc30 = np.nansum([g("oi", "P", o, mlast - 30) for o in range(-10, 11)])
        cc30 = np.nansum([g("oi", "C", o, mlast - 30) for o in range(-10, 11)])
        ch = dict(call_dist=(st_c[max(okc, key=lambda o: oi_c[o])] - close) / close * 100 if okc else np.nan,
                  put_dist=(st_p[max(okp, key=lambda o: oi_p[o])] - close) / close * 100 if okp else np.nan,
                  vol=vol15, vol_mean=float(np.mean(prev_vols)) if len(prev_vols) >= 3 else np.nan,
                  oi_ce=(oc_now / oc_30 - 1) * 100 if oc_30 > 0 else np.nan,
                  oi_pe=(op_now / op_30 - 1) * 100 if op_30 > 0 else np.nan,
                  pcr_chg=pcr_now - pc30 / cc30 if cc30 > 0 else np.nan)
        sd = D6.side_at(r100, delta - deltas[j - 3], ch)
        if sd != 0:
            sig.append((closes_at, sd, k_atm))
    return sig, by_strike


def day_trades(d: date, sig: list, by_strike: dict, stop: bool, itm: int = 0, step: float = 50.0) -> list:
    """r195d6.run's trade loop for one variant: one position at a time, the signal's ATM strike moved `itm` in the money."""
    out = []
    for closes_at, sd, k_atm in sig:
        if any(t["exit_m"] >= closes_at for t in out):
            continue
        side = "C" if sd > 0 else "P"
        if not np.isfinite(k_atm):
            continue
        k = k_atm - itm * step if side == "C" else k_atm + itm * step
        try:
            o_ = by_strike["open"][(side, k)].to_numpy(float)
            l_ = by_strike["low"][(side, k)].to_numpy(float)
            c_ = by_strike["close"][(side, k)].to_numpy(float)
        except KeyError:
            continue
        st = closes_at - 555
        fi = next((x for x in range(st, min(st + 3, 375)) if np.isfinite(o_[x])), None)
        if fi is None:
            continue
        fill = o_[fi] * D6.FB
        px, xk, why = D6.exit_px(c_, o_, l_, fill / D6.FB, fi, D6.SQ - 555, stop)
        qty = float(K51.lot("NIFTY", d))
        ch_rs = float(E.charges("NIFTY", [fill], [px], qty, d)[0])
        out.append(dict(day=d, side=side, strike=k, entry_m=555 + fi, exit_m=555 + xk, why=why,
                        net=(px - fill) * qty - ch_rs))
    return out


def era(lake: Path, years, exp_days: list) -> dict:
    """{(variant, itm): trades} over `exp_days` from the lake's NIFTY files of `years`."""
    ed = set(exp_days)
    idx = pd.concat([pd.read_parquet(lake / f"index_1m_NIFTY_{y}.parquet") for y in years])
    idx["ts"] = pd.to_datetime(idx.ts).dt.tz_convert("Asia/Kolkata")
    idx = idx[idx.ts.dt.date.isin(ed)]
    out, missing = {}, []
    for y in years:
        opt = pd.read_parquet(lake / f"opt_NIFTY_WEEK_{y}.parquet")
        opt["ts"] = pd.to_datetime(opt.ts).dt.tz_convert("Asia/Kolkata")
        opt["side"] = opt.side.astype(str)
        opt = opt[opt.ts.dt.date.isin(ed)]
        for d in sorted(x for x in ed if x.year == y):
            I = idx[idx.ts.dt.date == d]
            O = opt[opt.ts.dt.date == d]
            if len(I) < 300 or len(O) == 0:
                missing.append(str(d))
                continue
            sig, bs = day_signals(I, O)
            for name, stop in (("D6", False), ("D6S", True)):
                for itm in (1, 0, -1):
                    out.setdefault((name, itm), []).extend(day_trades(d, sig, bs, stop, itm))
        del opt
    return out, missing


def summ(tr: list, monthly: set) -> dict:
    res = {"all": RR.stats(tr)}
    res["monthly_expiry"] = RR.stats([t for t in tr if t["day"] in monthly])
    res["weekly_expiry"] = RR.stats([t for t in tr if t["day"] not in monthly])
    nets = np.array([t["net"] for t in tr])
    gw, gl = nets[nets > 0].sum() if len(nets) else 0, -nets[nets < 0].sum() if len(nets) else 0
    res["all"]["pf"] = None if gl <= 0 else round(float(gw / gl), 3)
    return res


def run() -> dict:
    res = {"_meta": dict(written=datetime.now(timezone.utc).isoformat())}
    for name, (a, b), out_dir, lake, years in (
            ("2024-11..2026-11 (R195 window)", K.D6_NEW, K.OUT_NEW, K.LAKE_NEW, (2024, 2025, 2026)),
            ("2021-08..2023-12 (outside PR 19)", K.D6_OLD, K.OUT_OLD, K.LAKE_OLD, (2021, 2022, 2023))):
        exp = [e for e in DA.expiries(out_dir, "NIFTY") if a <= e <= b]
        mon = CAL.monthly_set(DA.expiries(out_dir, "NIFTY"))
        tr, missing = era(lake, years, exp)
        r = {"expiry_days": len(exp), "monthly_expiry_days": len([e for e in exp if e in mon]), "missing": missing}
        for (v, itm), t in sorted(tr.items()):
            r[f"{v}|itm{itm:+d}"] = summ(t, mon)
            if v == "D6" and itm == 0 and name.startswith("2024"):
                for lab, (x, y) in (("2024-11..2025-12", (date(2024, 11, 1), date(2025, 12, 31))),
                                    ("2026-01..2026-10", (date(2026, 1, 1), date(2026, 10, 31))),
                                    ("2026-11-01..13", (date(2026, 11, 1), K.LAST))):
                    r[f"D6|itm+0|{lab}"] = RR.stats([q for q in t if x <= q["day"] <= y])
        res[name] = r
        print(name, {k: v["all"] for k, v in r.items() if isinstance(v, dict) and "all" in v}, flush=True)
    K.RESULTS.mkdir(exist_ok=True)
    (K.RESULTS / "r197_d6.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    run()
