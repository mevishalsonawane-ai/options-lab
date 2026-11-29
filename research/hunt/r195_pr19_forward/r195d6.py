"""R195 D6: PR 19's NIFTY expiry-day arm (NiftyExpiryD6Arm.sideAt) on every NIFTY expiry day, 21 Nov 2024 - 13 Nov 2026,
on real NIFTY option minutes (the lake's rolling WEEK options, ATM-10..+10, expiry code 1 = the contract expiring that day).

PR 19 gives the rule but not its inputs or any exit except the 15:05 square-off, so this file fixes ONE reading of them
(written 29 Nov 2026 before it ran; PREREG.md):
- bars: NIFTY index 5-minute bars from the 1-minute file; a bar is judged at its close (closes 09:25 .. 14:35);
  prevClose = the previous 5-minute bar's close (the day's first bar has none and is skipped).
- the chain at the bar's last minute: ATM = offset 0; atmIv = the mean of ATM CE and PE iv; maxOiCallDistPct /
  maxOiPutDistPct = (strike of the largest-OI call / put among the 21 strikes - spot) / spot x 100;
  volRatio15 = CE volume / PE volume over ATM-2..+2 in the bar's last 15 minutes, its rolling mean = the mean of the
  previous 12 bars' volRatio15 (at least 3); oiCe/PeAtmChg30Pct = % change of the ATM strike's CE / PE OI over 30
  minutes (the same strike); pcrOiChg30 = (put OI / call OI over the 21 strikes) now minus 30 minutes earlier;
  deltaCeChg3 = liveCallDelta (PR 19's formula) now minus 3 bars earlier.
- trade: buy 1 lot of the signal's ATM strike (CE for +1, PE for -1) at the next minute's open; one position at a time;
  exit at 15:05 (`D6`), or also at a -15% premium stop (`D6S`, the arms' own stop). Fills as R186: buy x1.0005, sell
  x0.9995, a stop sold at min(open, stop) x 0.999; dated Zerodha charges (hunt/r51/engine.charges).
Pure functions are tested in test_r195.py. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import json
import math
import os
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r195rules as RR  # noqa: E402

FIRST, LAST, SQ = 9 * 60 + 25, 14 * 60 + 35, 15 * 60 + 5
MAX_OI_DIST_PCT, MIN_DELTA_SURGE_3BAR, PCR_CHG30 = 0.30, 0.03, 0.02
FB, FS, FST, STOP = 1.0005, 0.9995, 0.999, 0.15


def norm_cdf(x: float) -> float:
    """NiftyExpiryD6Arm.normCdf (Abramowitz-Stegun)."""
    if x < -8.0:
        return 0.0
    if x > 8.0:
        return 1.0
    sign = -1.0 if x < 0 else 1.0
    ax = abs(x) / math.sqrt(2.0)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t) \
        * math.exp(-ax * ax)
    return 0.5 * (1.0 + sign * y)


def live_call_delta(spot, ce, pe, iv_pct, minutes_from_0915) -> float:
    """NiftyExpiryD6Arm.liveCallDelta, line for line."""
    if not all(np.isfinite(v) for v in (spot, ce, pe)):
        return float("nan")
    iv = iv_pct if np.isfinite(iv_pct) else 15.0
    rem = max(5.0, 375.0 - minutes_from_0915)
    t = rem / (252.0 * 375.0)
    s = min(max(iv, 5.0), 80.0) / 100.0
    fk = min(max(1.0 + (max(ce, 0.5) - max(pe, 0.5)) / max(spot, 1000.0), 0.90), 1.10)
    d1 = (math.log(fk) + 0.5 * s * s * t) / (s * math.sqrt(t) + 1e-6)
    return norm_cdf(d1)


def round100_break(prev: float, close: float) -> int:
    if not (np.isfinite(prev) and np.isfinite(close)):
        return 0
    dn, up = math.floor(close / 100.0) * 100.0, math.ceil(close / 100.0) * 100.0
    if prev <= dn < close:
        return 1
    if prev >= up > close:
        return -1
    return 0


def side_at(r100: int, d_chg3: float, ch: dict) -> int:
    """NiftyExpiryD6Arm.sideAt after its time and round-100 checks."""
    if r100 == 0 or not np.isfinite(d_chg3):
        return 0
    if any(not np.isfinite(ch[k]) for k in ch):
        return 0
    ce_dom = ch["vol"] > ch["vol_mean"]
    pe_dom = ch["vol"] < ch["vol_mean"]
    bull = ch["oi_ce"] < 0.0 or ch["pcr_chg"] > PCR_CHG30
    bear = ch["oi_pe"] < 0.0 or ch["pcr_chg"] < -PCR_CHG30
    if r100 == 1 and ch["call_dist"] <= MAX_OI_DIST_PCT and d_chg3 > MIN_DELTA_SURGE_3BAR and ce_dom and bull:
        return 1
    if r100 == -1 and ch["put_dist"] >= -MAX_OI_DIST_PCT and d_chg3 < -MIN_DELTA_SURGE_3BAR and pe_dom and bear:
        return -1
    return 0


def exit_px(prem: np.ndarray, opens: np.ndarray, lows: np.ndarray, fill: float, start: int, sq: int, stop: bool):
    """(exit price, exit minute index, why) on one option's minute arrays from `start` (the fill minute)."""
    lvl = fill * (1.0 - STOP)
    for k in range(start, sq):
        if stop and k > start and np.isfinite(lows[k]) and lows[k] <= lvl:
            o = opens[k] if np.isfinite(opens[k]) else lvl
            return min(o, lvl) * FST, k, "stop"
    k = sq
    while k < len(opens) and not np.isfinite(opens[k]):
        k += 1
    if k < len(opens):
        return opens[k] * FS, k, "sq1505"
    last = np.flatnonzero(np.isfinite(prem[:sq]))
    return prem[last[-1]] * FS, int(last[-1]), "last"


def run() -> dict:
    lake = Path(os.environ["IRAALGO_LAKE"]).expanduser()
    sys.path.insert(0, str(HERE.parent / "r51"))
    import r51cfg as K51
    K51.END = date(2026, 11, 13)
    K51.OUT = K51.OUT.parent / "clean_post"          # the stores R186's gap-build wrote
    import r51data
    import engine as E
    exp_days = sorted(d for d, D in r51data.load("NIFTY").items() if D.expiry and d >= date(2024, 11, 20))
    idx = pd.concat([pd.read_parquet(lake / f"index_1m_NIFTY_{y}.parquet") for y in (2024, 2025, 2026)])
    idx["ts"] = pd.to_datetime(idx.ts).dt.tz_convert("Asia/Kolkata")
    opt = pd.concat([pd.read_parquet(lake / f"opt_NIFTY_WEEK_{y}.parquet") for y in (2024, 2025, 2026)])
    opt["ts"] = pd.to_datetime(opt.ts).dt.tz_convert("Asia/Kolkata")
    opt["side"] = opt.side.astype(str)
    ed = set(exp_days)
    idx = idx[idx.ts.dt.date.isin(ed)]
    opt = opt[opt.ts.dt.date.isin(ed)]
    out = {"D6": [], "D6S": []}
    missing = []
    for d in exp_days:
        I = idx[idx.ts.dt.date == d].copy()
        O = opt[opt.ts.dt.date == d].copy()
        if len(I) < 300 or len(O) == 0:
            missing.append(str(d))
            continue
        I["m"] = I.ts.dt.hour * 60 + I.ts.dt.minute
        O["m"] = O.ts.dt.hour * 60 + O.ts.dt.minute
        ic = I.set_index("m").close.reindex(range(555, 930))
        grid = range(555, 930)
        piv = {f: O.pivot_table(index="m", columns=["side", "offset"], values=f, aggfunc="first").reindex(grid)
               for f in ("close", "open", "low", "iv", "volume", "oi", "strike")}
        by_strike = {f: O.pivot_table(index="m", columns=["side", "strike"], values=f, aggfunc="first").reindex(grid)
                     for f in ("close", "open", "low", "oi")}

        def g(f, side, off, m):
            try:
                return float(piv[f][(side, off)].get(m, np.nan))
            except KeyError:
                return float("nan")

        bars = [(m0 + 4, float(ic.get(m0 + 4, np.nan))) for m0 in range(555, 930, 5)]   # (last minute, close)
        vols, deltas = [], []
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
            delta = live_call_delta(close, ce0, pe0, iv, mlast + 1 - 555)
            prev_vols = [v for v in vols[-12:] if np.isfinite(v)]
            vols.append(vol15)
            deltas.append(delta)
            closes_at = mlast + 1
            if j == 0 or closes_at < FIRST or closes_at > LAST or j < 3:
                continue
            r100 = round100_break(bars[j - 1][1], close)
            if r100 == 0:
                continue
            k_atm = g("strike", "C", 0, mlast)
            oi_c = {o: g("oi", "C", o, mlast) for o in range(-10, 11)}
            oi_p = {o: g("oi", "P", o, mlast) for o in range(-10, 11)}
            st_c = {o: g("strike", "C", o, mlast) for o in range(-10, 11)}
            st_p = {o: g("strike", "P", o, mlast) for o in range(-10, 11)}
            okc = [o for o in oi_c if np.isfinite(oi_c[o]) and np.isfinite(st_c[o])]
            okp = [o for o in oi_p if np.isfinite(oi_p[o]) and np.isfinite(st_p[o])]

            def strike_oi(side, k, m):
                try:
                    return float(by_strike["oi"][(side, k)].get(m, np.nan))
                except KeyError:
                    return float("nan")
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
            sd = side_at(r100, delta - deltas[j - 3], ch)
            if sd == 0:
                continue
            for name, stop in (("D6", False), ("D6S", True)):
                busy = [t for t in out[name] if t["day"] == str(d) and t["exit_m"] >= closes_at]
                if busy:
                    continue
                side = "C" if sd > 0 else "P"
                try:
                    o_ = by_strike["open"][(side, k_atm)].to_numpy(float)
                    l_ = by_strike["low"][(side, k_atm)].to_numpy(float)
                    c_ = by_strike["close"][(side, k_atm)].to_numpy(float)
                except KeyError:
                    continue
                st = closes_at - 555
                fi = next((k for k in range(st, min(st + 3, 375)) if np.isfinite(o_[k])), None)
                if fi is None:
                    continue
                fill = o_[fi] * FB
                px, xk, why = exit_px(c_, o_, l_, fill / FB, fi, SQ - 555, stop)
                qty = float(K51.lot("NIFTY", d))
                ch_rs = float(E.charges("NIFTY", [fill], [px], qty, d)[0])
                out[name].append(dict(und="NIFTY", day=str(d), side=side, strike=k_atm, entry_m=555 + fi,
                                      exit_m=555 + xk, why=why, net=(px - fill) * qty - ch_rs))
    res = {"expiry_days": len(exp_days), "first": str(exp_days[0]), "last": str(exp_days[-1]), "missing": missing}
    for name, tr in out.items():
        for t in tr:
            t["day"] = date.fromisoformat(t["day"])
        res[name] = {"all": RR.stats(tr),
                     "2024-11..2025-12": RR.stats([t for t in tr if t["day"] <= date(2025, 12, 31)]),
                     "2026-01..2026-10": RR.stats([t for t in tr if date(2026, 1, 1) <= t["day"] <= date(2026, 10, 31)]),
                     "2026-11-01..13": RR.stats([t for t in tr if t["day"] >= date(2026, 11, 1)])}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "r195_d6.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: (v["all"] if isinstance(v, dict) and "all" in v else v) for k, v in res.items()}, default=str))
    return res


if __name__ == "__main__":
    run()
