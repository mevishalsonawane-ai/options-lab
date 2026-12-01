"""R211 pure parts (PREREG.md): every input built from in-memory day arrays (so the look-ahead guard can be tested), the
labels, dealer gamma, the expiry calendar, the walk-forward folds, the statistics, the option-buyer money test and the
gates. No file I/O here. Plain-English notes, 1 Dec 2026.

Conventions
- A session has N = 375 minutes (09:15 .. 15:29); minute m's bar closes at 09:15 + m + 1.
- A "minute array" is (nd, N): its value at column m is what is KNOWN AT THE CLOSE OF MINUTE m (only bars <= m, and
  earlier sessions). A decision at minute e reads column e - 1.
- Index arrays: (nd, 4, N) open, high, low, close, NaN where no bar.
"""
from __future__ import annotations

import math
import warnings
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from scipy.special import ndtr

import r211cfg as K

N = K.N
SQ2PI = math.sqrt(2.0 * math.pi)


# ================================================================================================ small helpers
def ffill1(a: np.ndarray) -> np.ndarray:
    """Forward-fill NaN along the last axis (leading NaN stay NaN)."""
    a = np.asarray(a, dtype=np.float64)
    ok = np.isfinite(a)
    idx = np.where(ok, np.arange(a.shape[-1]), 0)
    np.maximum.accumulate(idx, axis=-1, out=idx)
    out = np.take_along_axis(a, idx, axis=-1)
    seen = np.maximum.accumulate(ok, axis=-1)
    out[~seen] = np.nan
    return out


def ffill_days(a: np.ndarray) -> np.ndarray:
    """(nd, ..., N) -> forward-filled across sessions (flattened over days and minutes), same shape."""
    a = np.asarray(a, dtype=np.float64)
    nd = a.shape[0]
    mid = a.shape[1:-1]
    flat = np.moveaxis(a, 0, -2).reshape(*mid, nd * N)
    f = ffill1(flat)
    return np.moveaxis(f.reshape(*mid, nd, N), -2, 0)


def lag_flat(x: np.ndarray, k: int) -> np.ndarray:
    """x (nd, ..., N) continuous over sessions: the value k minutes earlier (NaN before the start)."""
    nd = x.shape[0]
    mid = x.shape[1:-1]
    f = np.moveaxis(x, 0, -2).reshape(*mid, nd * N)
    out = np.full_like(f, np.nan)
    if k < f.shape[-1]:
        out[..., k:] = f[..., :-k] if k > 0 else f
    return np.moveaxis(out.reshape(*mid, nd, N), -2, 0)


def lag_day(x: np.ndarray, k: int) -> np.ndarray:
    """x (nd, ..., N): the value k minutes earlier in the SAME session (NaN before the open)."""
    out = np.full_like(x, np.nan, dtype=np.float64)
    if k < N:
        out[..., k:] = x[..., :N - k]
    return out


def rel(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where((b != 0) & np.isfinite(a) & np.isfinite(b), a / b - 1.0, np.nan)


def div(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where((b != 0) & np.isfinite(a) & np.isfinite(b), a / b, np.nan)


def roll_sum_day(x: np.ndarray, k: int) -> np.ndarray:
    """Sum of the last k minutes (m-k+1 .. m) inside the session, NaN counted as 0."""
    z = np.nan_to_num(np.asarray(x, dtype=np.float64))
    c = np.cumsum(z, axis=-1)
    out = c.copy()
    out[..., k:] = c[..., k:] - c[..., :-k]
    return out


def first_valid(x: np.ndarray) -> np.ndarray:
    """(nd, ..., N) -> (nd, ...) the first finite value of each session."""
    ok = np.isfinite(x)
    j = np.argmax(ok, axis=-1)
    v = np.take_along_axis(x, j[..., None], axis=-1)[..., 0]
    return np.where(ok.any(axis=-1), v, np.nan)


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    a = 2.0 / (n + 1.0)
    e = math.nan
    for i, v in enumerate(np.asarray(x, float)):
        if v == v:
            e = v if e != e else e + a * (v - e)
        out[i] = e
    return out


def supertrend_dir(h, l, c, n=10, mult=3.0) -> np.ndarray:
    """+1 / -1 / 0 (unknown) on a bar series; a missing bar carries the last direction (R209's)."""
    h, l, c = (np.asarray(v, float) for v in (h, l, c))
    out = np.zeros(len(c))
    atr = math.nan
    seed = []
    pc = ub = lb = math.nan
    d = 0
    for i in range(len(c)):
        if not (c[i] == c[i] and h[i] == h[i] and l[i] == l[i]):
            out[i] = d
            continue
        tr = h[i] - l[i] if pc != pc else max(h[i] - l[i], abs(h[i] - pc), abs(l[i] - pc))
        if atr != atr:
            seed.append(tr)
            if len(seed) >= n:
                atr = float(np.mean(seed))
        else:
            atr = (atr * (n - 1) + tr) / n
        if atr == atr:
            mid = (h[i] + l[i]) / 2.0
            bu, bl = mid + mult * atr, mid - mult * atr
            if ub != ub:
                ub, lb = bu, bl
                d = 1 if c[i] >= mid else -1
            else:
                ub = bu if (bu < ub or pc > ub) else ub
                lb = bl if (bl > lb or pc < lb) else lb
                if d == 1 and c[i] < lb:
                    d = -1
                elif d == -1 and c[i] > ub:
                    d = 1
        pc = c[i]
        out[i] = d
    return out


def _bcast(v: np.ndarray) -> np.ndarray:
    """(nd,) -> (nd, N)."""
    return np.repeat(np.asarray(v, dtype=np.float64)[:, None], N, axis=1)


# ================================================================================================ B: own index (R209's P)
def own_inputs(I: np.ndarray, days: list[date]) -> dict:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return _own_inputs(I, days)


def _own_inputs(I, days):
    nd = I.shape[0]
    O, H, L, C = I[:, 0], I[:, 1], I[:, 2], I[:, 3]
    cf = ffill_days(C)
    f = {}
    for k in (1, 5, 15, 30, 60):
        f[f"r{k}"] = rel(cf, lag_flat(cf, k))
    fo = first_valid(O)
    day_last = cf[:, -1]
    prev_close = np.concatenate([[np.nan], day_last[:-1]])
    prev2 = np.concatenate([[np.nan, np.nan], day_last[:-2]])[:nd]
    seen = np.maximum.accumulate(np.isfinite(C), axis=1)
    f["ropen"] = np.where(seen, rel(cf, _bcast(fo)), np.nan)
    f["gap"] = np.where(seen, _bcast(rel(fo, prev_close)), np.nan)
    f["prev_ret"] = _bcast(rel(prev_close, prev2))
    hs = np.fmax.accumulate(np.where(np.isfinite(H), H, -np.inf), axis=1)
    ls = np.fmin.accumulate(np.where(np.isfinite(L), L, np.inf), axis=1)
    hs[~np.isfinite(hs)] = np.nan
    ls[~np.isfinite(ls)] = np.nan
    f["pos"] = div(cf - ls, hs - ls)
    tp = (H + L + C) / 3.0
    okt = np.isfinite(tp)
    cnt = np.cumsum(okt, axis=1)
    tw = np.where(cnt > 0, np.cumsum(np.where(okt, tp, 0.0), axis=1) / np.maximum(cnt, 1), np.nan)
    f["dvwap"] = rel(cf, tw)
    lr = np.log(cf) - np.log(lag_flat(cf, 1))
    lr = np.where(np.isfinite(lr), lr, 0.0)
    s1 = roll_sum_flat(lr, 30)
    s2 = roll_sum_flat(lr * lr, 30)
    f["rv30"] = np.sqrt(np.maximum(s2 / 30 - (s1 / 30) ** 2, 0.0))
    hh = pd.DataFrame(H.T).rolling(15, min_periods=1).max().to_numpy().T
    ll = pd.DataFrame(L.T).rolling(15, min_periods=1).min().to_numpy().T
    r15 = hh - ll
    avg = pd.DataFrame(r15).shift(1).rolling(20, min_periods=10).mean().to_numpy()
    f["rng15"] = div(r15, avg)
    # 5-minute bars (bar b of a session = minutes 5b .. 5b+4, complete at the close of minute 5b+4)
    B = I.reshape(nd, 4, 75, 5)
    bh = np.nanmax(B[:, 1], axis=2).reshape(-1)
    bl = np.nanmin(B[:, 2], axis=2).reshape(-1)
    bc = cf.reshape(nd, 75, 5)[:, :, 4].reshape(-1)
    bc = np.where(np.isfinite(B[:, 3]).any(axis=2).reshape(-1), bc, np.nan)
    st = supertrend_dir(bh, bl, bc)
    e20, e50 = ema(bc, 20), ema(bc, 50)
    dh = pd.Series(bh).rolling(20, min_periods=20).max().to_numpy()
    dl = pd.Series(bl).rolling(20, min_periods=20).min().to_numpy()
    m = np.arange(N)
    kb = (np.arange(nd)[:, None] * 75 + (m[None, :] + 1) // 5 - 1)          # last complete 5-minute bar
    okb = kb >= 0
    kbc = np.maximum(kb, 0)
    f["don"] = np.where(okb, div(cf - dh[kbc], dh[kbc] - dl[kbc]), np.nan)
    f["st"] = np.where(okb, st[kbc], 0.0)
    f["emad"] = np.where(okb, div(e20[kbc] - e50[kbc], cf), np.nan)
    f["tod"] = np.repeat((m + 1.0)[None, :], nd, axis=0)
    f["dow"] = _bcast(np.array([d.weekday() for d in days], dtype=float))
    f["_cf"] = cf
    f["_prev_close"] = _bcast(prev_close)
    f["_first_open"] = _bcast(fo)
    return f


def roll_sum_flat(x: np.ndarray, k: int) -> np.ndarray:
    """Sum of the last k minutes, continuous over sessions."""
    nd = x.shape[0]
    flat = np.nan_to_num(x.reshape(-1))
    c = np.cumsum(flat)
    out = c.copy()
    out[k:] = c[k:] - c[:-k]
    return out.reshape(nd, N)


# ================================================================================================ X, V: other indices, VIX
def cross_inputs(own: str, idx: dict) -> dict:
    """The other indices' 5 / 15 / 60-minute returns (fixed order), how many of the six are up over 5 and 15 minutes."""
    f = {}
    cfs = {u: ffill_days(idx[u][:, 3]) for u in K.ALL_IDX}
    up5 = 0
    up15 = 0
    for u in K.ALL_IDX:
        r5 = rel(cfs[u], lag_flat(cfs[u], 5))
        r15 = rel(cfs[u], lag_flat(cfs[u], 15))
        up5 = up5 + np.nan_to_num(r5 > 0)
        up15 = up15 + np.nan_to_num(r15 > 0)
        if u == own:
            continue
        f[f"x_{u}_r5"] = r5
        f[f"x_{u}_r15"] = r15
        f[f"x_{u}_r60"] = rel(cfs[u], lag_flat(cfs[u], 60))
    f["x_up5"] = up5.astype(float)
    f["x_up15"] = up15.astype(float)
    return f


def vix_inputs(V: np.ndarray) -> dict:
    cf = ffill_days(V[:, 3])
    fo = first_valid(V[:, 0])
    seen = np.maximum.accumulate(np.isfinite(V[:, 3]), axis=1)
    return {"vix": cf, "vix_d5": cf - lag_flat(cf, 5), "vix_d15": cf - lag_flat(cf, 15), "vix_d60": cf - lag_flat(cf, 60),
            "vix_dopen": np.where(seen, cf - _bcast(fo), np.nan)}


# ================================================================================================ the option chain
# CH: dict of arrays (nd, 2, 2*OFFS+1, N): close, open, iv, oi, vol, strike (side 0 = call, 1 = put; offset -OFFS..+OFFS);
#     spot (nd, N). NaN where no row.
def _off(o: int) -> int:
    return o + K.OFFS


def chain_filled(CH: dict) -> dict:
    """Forward-fill each (side, offset) row's close / iv / oi / strike and the spot within the session."""
    out = dict(CH)
    for k in ("close", "iv", "oi", "strike"):
        out[k] = ffill1(CH[k])
    out["spot"] = ffill1(CH["spot"])
    return out


def chain_inputs(CH: dict) -> dict:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        F = chain_filled(CH)
        f = {}
        civ = F["iv"][:, 0, _off(0)]
        piv = F["iv"][:, 1, _off(0)]
        civ = np.where(civ > 0, civ, np.nan)
        piv = np.where(piv > 0, piv, np.nan)
        sk = F["iv"][:, 1, _off(-K.SKEW_OFF)] - F["iv"][:, 0, _off(K.SKEW_OFF)]
        f["civ"], f["piv"], f["skew"] = civ, piv, sk
        f["civ_d15"], f["piv_d15"], f["skew_d15"] = civ - lag_day(civ, 15), piv - lag_day(piv, 15), sk - lag_day(sk, 15)
        sl = slice(_off(-K.PCR_OFFS), _off(K.PCR_OFFS) + 1)
        coi = np.nansum(F["oi"][:, 0, sl], axis=1)
        poi = np.nansum(F["oi"][:, 1, sl], axis=1)
        has = np.isfinite(F["oi"][:, 0, sl]).any(axis=1)
        coi, poi = np.where(has, coi, np.nan), np.where(has, poi, np.nan)
        pcr = div(poi, coi)
        f["pcr"] = pcr
        f["pcr_d15"], f["pcr_d30"] = pcr - lag_day(pcr, 15), pcr - lag_day(pcr, 30)
        f["coi15"], f["poi15"] = rel(coi, lag_day(coi, 15)), rel(poi, lag_day(poi, 15))
        st = F["close"][:, 0, _off(0)] + F["close"][:, 1, _off(0)]
        f["strad"] = div(st, F["spot"])
        f["strad_d15"] = f["strad"] - lag_day(f["strad"], 15)
        cv = roll_sum_day(np.nansum(np.nan_to_num(CH["vol"][:, 0, sl]), axis=1), 15)
        pv = roll_sum_day(np.nansum(np.nan_to_num(CH["vol"][:, 1, sl]), axis=1), 15)
        f["pcrv15"] = div(pv, cv)
        return f


def bs_gamma(S, Kx, sig, T):
    """Black-Scholes gamma (r = 0); NaN where an input is missing or not positive."""
    with np.errstate(all="ignore"):
        ok = (S > 0) & (Kx > 0) & (sig > 0) & (T > 0)
        sq = sig * np.sqrt(T)
        d1 = (np.log(S / Kx) + 0.5 * sig * sig * T) / sq
        g = np.exp(-0.5 * d1 * d1) / (SQ2PI * S * sq)
    return np.where(ok, g, np.nan)


def minute_years_to_expiry(days: list[date], expiry: list[date | None]) -> np.ndarray:
    """(nd, N): years (365-day) from the close of minute m to 15:30 on the expiry day, at least 15 minutes. Missing when
    there is no expiry within 45 days (SENSEX before its options were relaunched in May 2023)."""
    out = np.full((len(days), N), np.nan)
    m = np.arange(N)
    for i, (d, x) in enumerate(zip(days, expiry)):
        if x is None or (x - d).days > 45:
            continue
        mins = (x - d).days * 1440 + (15 * 60 + 30) - (9 * 60 + 15 + m + 1)
        out[i] = np.maximum(mins, 15) / (365.0 * 1440.0)
    return out


def gamma_inputs(CH: dict, T: np.ndarray) -> dict:
    """D1 (calls +, puts -), D2 (both), the pin and the largest-gamma strike, days to expiry, D1's 30-minute change."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        F = chain_filled(CH)
        S = F["spot"][:, None, None, :]
        Kx = F["strike"]
        sig = np.where(F["iv"] > 0, F["iv"] / 100.0, np.nan)
        g = bs_gamma(S, Kx, sig, T[:, None, None, :])
        oi = F["oi"]
        go = g * oi
        okg = np.isfinite(go)
        cg = np.nansum(np.where(okg[:, 0], go[:, 0], 0.0), axis=1)
        pg = np.nansum(np.where(okg[:, 1], go[:, 1], 0.0), axis=1)
        tot = np.nansum(np.where(okg, oi, 0.0), axis=(1, 2))
        sp = F["spot"]
        has = okg.any(axis=(1, 2)) & (tot > 0)
        d1 = np.where(has, 0.01 * sp * (cg - pg) / np.where(tot > 0, tot, 1.0), np.nan)
        d2 = np.where(has, 0.01 * sp * (cg + pg) / np.where(tot > 0, tot, 1.0), np.nan)
        # pin: the strike with the largest total OI (calls + puts at the same strike), the largest gamma x OI strike
        oi_tot = np.nan_to_num(oi[:, 0]) + np.nan_to_num(oi[:, 1])                       # (nd, 21, N), by offset
        kk = np.where(np.isfinite(Kx[:, 0]), Kx[:, 0], Kx[:, 1])
        jo = np.argmax(oi_tot, axis=1)
        kpin = np.take_along_axis(kk, jo[:, None, :], axis=1)[:, 0]
        gtot = np.nan_to_num(go[:, 0]) + np.nan_to_num(go[:, 1])
        jg = np.argmax(gtot, axis=1)
        kg = np.take_along_axis(kk, jg[:, None, :], axis=1)[:, 0]
        anyoi = (oi_tot > 0).any(axis=1)
        f = {"gex": d1, "gamma_tot": d2,
             "pin": np.where(anyoi, div(sp - kpin, sp), np.nan),
             "gpin": np.where(has, div(sp - kg, sp), np.nan),
             "dte": T * 365.0}
        f["gex_d30"] = d1 - lag_day(d1, 30)
        return f


# ================================================================================================ C: constituent stocks
def stock_weights(close: np.ndarray, vol: np.ndarray) -> np.ndarray:
    """(nd, S): each stock's mean daily traded value over the previous WEIGHT_DAYS sessions (0 before enough)."""
    tv = np.nansum(np.nan_to_num(close) * np.nan_to_num(vol), axis=2)                 # (nd, S)
    w = pd.DataFrame(tv).shift(1).rolling(K.WEIGHT_DAYS, min_periods=K.WEIGHT_DAYS).mean().to_numpy()
    return np.nan_to_num(w)


def stock_inputs(close: np.ndarray, opn: np.ndarray, vol: np.ndarray, idx_cf: np.ndarray, sel: np.ndarray) -> dict:
    """C inputs over the selected stocks (sel: bool (S,)). close / opn / vol: (nd, S, N)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        c, o, v = close[:, sel].astype(np.float64), opn[:, sel].astype(np.float64), vol[:, sel].astype(np.float64)
        w = stock_weights(c, v)                                                       # (nd, s)
        wsum = w.sum(axis=1)
        wn = np.where(wsum[:, None] > 0, w / np.where(wsum[:, None] > 0, wsum[:, None], 1.0), np.nan)
        cf = ffill_days(c)
        f = {}
        ch = {}

        def wmean(x):                                                                 # value-weighted mean over stocks
            ok = np.isfinite(x)
            ww = np.where(ok, wn[:, :, None], 0.0)
            s = ww.sum(axis=1)
            return np.where(s > 0, np.nansum(np.where(ok, x, 0.0) * ww, axis=1) / np.where(s > 0, s, 1.0), np.nan)

        def emean(x):
            ok = np.isfinite(x)
            n = ok.sum(axis=1)
            return np.where(n > 0, np.nansum(np.where(ok, x, 0.0), axis=1) / np.maximum(n, 1), np.nan)

        for k in (1, 5, 15, 30):
            rk = rel(cf, lag_flat(cf, k))
            up = np.where(np.isfinite(rk), (rk > 0).astype(float), np.nan)
            if k == 1:
                ch["c_breadth1"] = emean(up)
                ch["c_vwret1"] = wmean(rk)
                continue
            f[f"c_br{k}"] = emean(up)
            f[f"c_wbr{k}"] = wmean(up)
            if k in (5, 15):
                vr = wmean(rk)
                f[f"c_lead{k}"] = vr - rel(idx_cf, lag_flat(idx_cf, k))
                top = np.zeros_like(wn, dtype=bool)
                order = np.argsort(-np.nan_to_num(w), axis=1)[:, :K.TOP_STOCKS]
                np.put_along_axis(top, order, True, axis=1)
                wt = np.where(top, wn, 0.0)
                okr = np.isfinite(rk)
                s = np.where(okr, wt[:, :, None], 0.0).sum(axis=1)
                f[f"c_top{k}"] = np.where(s > 0, np.nansum(np.where(okr, rk, 0.0) * wt[:, :, None], axis=1) / np.where(s > 0, s, 1.0), np.nan)
            if k == 15:
                f["c_disp15"] = np.nanstd(rk, axis=1)
        fo = first_valid(o)
        seen = np.maximum.accumulate(np.isfinite(c), axis=2)
        upo = np.where(seen & np.isfinite(cf), (cf > fo[:, :, None]).astype(float), np.nan)
        f["c_bropen"] = emean(upo)
        f["c_wbropen"] = wmean(upo)
        sv = np.sign(np.nan_to_num(c - o)) * np.nan_to_num(c) * np.nan_to_num(v)
        av = np.nan_to_num(c) * np.nan_to_num(v)
        for k in (1, 5, 15, 30):
            num = roll_sum_day(sv, k).sum(axis=1)
            den = roll_sum_day(av, k).sum(axis=1)
            x = np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)
            if k == 1:
                ch["c_imb1"] = x
            else:
                f[f"c_imb{k}"] = x
        f["_ch"] = ch
        return f


# ================================================================================================ M, N
def momentum_inputs(own: dict, gex: np.ndarray, expiry_flag: np.ndarray) -> dict:
    m = np.arange(N)
    cf = own["_cf"]
    nd = cf.shape[0]
    f = {"rod": rel(cf, own["_prev_close"])}
    c29 = cf[:, 29]
    f30 = rel(c29, own["_first_open"][:, 0])
    f["first30"] = np.where(m[None, :] >= 29, _bcast(f30), 0.0)
    f["gap_left"] = own["gap"] * (N - 1 - m)[None, :] / N
    ef = _bcast(expiry_flag.astype(float))
    f["expiry"] = ef
    f["exp_ropen"] = ef * own["ropen"]
    f["to_close"] = np.repeat((N - 1.0 - m)[None, :], nd, axis=0)
    f["gsign_ropen"] = np.sign(np.nan_to_num(gex)) * own["ropen"]
    return f


POS_COLS = ("fii_fut_ls", "fii_fut_ls_d1", "fii_fut_ls_d5", "fii_opt_net", "cli_opt_net", "pro_opt_net", "fpi_z", "pcr_bhav")


def positioning_inputs(days: list[date], pos: pd.DataFrame, fpi: pd.DataFrame, pcr_bhav: pd.Series) -> dict:
    """N inputs. pos: participant rows by file date (FII / Client / Pro columns, see r211data); fpi: report_date, net,
    z; pcr_bhav: the index's near-expiry put / call OI by bhavcopy date. Day d uses: pos and pcr_bhav of the last date
    before d; fpi of the last report date on or before the trading day two sessions before d."""
    out = {c: np.full(len(days), np.nan) for c in POS_COLS}
    pdates = np.array(sorted(pos.index)) if len(pos) else np.array([])
    fdates = np.array(sorted(fpi.index)) if len(fpi) else np.array([])
    bdates = np.array(sorted(pcr_bhav.index)) if len(pcr_bhav) else np.array([])
    for i, d in enumerate(days):
        j = np.searchsorted(pdates, d) - 1 if len(pdates) else -1
        if j >= 0:
            r = pos.loc[pdates[j]]
            for c in ("fii_fut_ls", "fii_fut_ls_d1", "fii_fut_ls_d5", "fii_opt_net", "cli_opt_net", "pro_opt_net"):
                out[c][i] = r[c]
        if i >= 2 and len(fdates):
            j = np.searchsorted(fdates, days[i - 2], side="right") - 1
            if j >= 0:
                out["fpi_z"][i] = fpi.loc[fdates[j], "z"]
        j = np.searchsorted(bdates, d) - 1 if len(bdates) else -1
        if j >= 0:
            out["pcr_bhav"][i] = pcr_bhav.loc[bdates[j]]
    return {c: _bcast(v) for c, v in out.items()}


# ================================================================================================ foreign hourly bars
def foreign_known(days: list[date], bars: pd.DataFrame) -> dict:
    """{symbol: (ret (nd, N), new (nd, N) bool)}: the latest 1-hour bar known at the close of minute m (start + 62 min
    <= the close of m) - its close over its open - 1; `new` marks the first minute a bar becomes known.
    bars: symbol, start (naive IST datetime), open, close."""
    out = {}
    for sym, g in bars.groupby("symbol"):
        g = g.sort_values("start")
        known = (g["start"] + pd.Timedelta(minutes=K.YF_KNOWN_AFTER_MIN)).to_numpy()
        ret = (g["close"] / g["open"] - 1.0).to_numpy(float)
        R = np.full((len(days), N), np.nan)
        NEW = np.zeros((len(days), N), dtype=bool)
        for i, d in enumerate(days):
            base = np.datetime64(datetime(d.year, d.month, d.day, 9, 15))
            closes = base + (np.arange(N) + 1) * np.timedelta64(1, "m")
            j = np.searchsorted(known, closes, side="right") - 1
            okj = j >= 0
            # only bars that started on this session's day or the night before (no stale bar from days ago)
            st = g["start"].to_numpy()
            fresh = okj & (st[np.maximum(j, 0)] >= base - np.timedelta64(18, "h"))
            R[i] = np.where(fresh, ret[np.maximum(j, 0)], np.nan)
            jj = np.where(fresh, j, -1)
            NEW[i, 1:] = (jj[1:] != jj[:-1]) & (jj[1:] >= 0)
            NEW[i, 0] = jj[0] >= 0
        out[sym] = (R, NEW)
    return out


# ================================================================================================ expiry calendar
def rule_expiry(und: str, d: date, holidays: set[date]) -> date:
    """After the bhavcopy's last date: NIFTY every Tuesday, BANKNIFTY the last Tuesday of the month, SENSEX every
    Thursday; a holiday (or weekend) moves the expiry to the previous trading day."""
    def back(x):
        while x.weekday() >= 5 or x in holidays:
            x -= timedelta(days=1)
        return x
    if und == "SENSEX":
        x = d + timedelta(days=(3 - d.weekday()) % 7)
        if back(x) < d:
            x += timedelta(days=7)
        return back(x)
    if und == "NIFTY":
        x = d + timedelta(days=(1 - d.weekday()) % 7)
        if back(x) < d:
            x += timedelta(days=7)
        return back(x)
    # BANKNIFTY: the last Tuesday of d's month, else of the next month

    def last_tue(y, mth):
        nxt = date(y + (mth == 12), mth % 12 + 1, 1)
        x = nxt - timedelta(days=1)
        while x.weekday() != 1:
            x -= timedelta(days=1)
        return back(x)
    x = last_tue(d.year, d.month)
    if x < d:
        x = last_tue(d.year + (d.month == 12), d.month % 12 + 1)
    return x


# ================================================================================================ labels and windows
def move(cday: np.ndarray, e: int, x: int, c0: float) -> float:
    """The move from the close of minute e - 1 (c0) to the last close at or before minute x - 1 (needs a print in
    e .. x - 1); NaN when there is none."""
    seg = cday[e:min(x, N)]
    ok = np.flatnonzero(np.isfinite(seg))
    if not len(ok) or not (c0 == c0):
        return np.nan
    return seg[ok[-1]] / c0 - 1.0


def labels(C: np.ndarray, cf: np.ndarray, es: np.ndarray, hz: int) -> np.ndarray:
    """(nd, len(es)) 1 up, 0 down, NaN tie or no print. C raw closes, cf continuous filled closes."""
    out = np.full((C.shape[0], len(es)), np.nan)
    for i in range(C.shape[0]):
        for j, e in enumerate(es):
            mv = move(C[i], int(e), int(e) + hz, cf[i, e - 1])
            if mv == mv and mv != 0:
                out[i, j] = 1.0 if mv > 0 else 0.0
    return out


# ================================================================================================ the money test
def contract_rows(CH: dict, i: int, side: int, strike: float) -> tuple[np.ndarray, np.ndarray]:
    """(open (N,), volume (N,)) of the contract with this strike, from whichever offset row holds it each minute."""
    Kx = CH["strike"][i, side]
    hit = np.isclose(Kx, strike) & np.isfinite(CH["open"][i, side])
    o = np.where(hit, CH["open"][i, side], np.nan)
    v = np.where(hit, np.nan_to_num(CH["vol"][i, side]), 0.0)
    jo = np.where(hit.any(axis=0), np.nanmax(o, axis=0), np.nan)
    vv = v.sum(axis=0)
    return jo, vv


def trade(CH: dict, i: int, side: int, e: int, x: int, lot: int, dn: int, bse: bool, fills, costs) -> dict | None:
    """Buy the ATM option (offset 0 at minute e - 1) of `side` at minute e's open (or up to FILL_SLACK minutes later),
    sell it at minute x's open or the next print up to EXIT_SLACK minutes later, else the last print before x.
    Returns the net rupees for 1 lot, or None when there is no contract or no fill."""
    if e < 1 or x <= e:
        return None
    Kx = CH["strike"][i, side, _off(0), :e]
    okk = np.flatnonzero(np.isfinite(Kx))
    if not len(okk):
        return None
    strike = float(Kx[okk[-1]])
    o, v = contract_rows(CH, i, side, strike)
    ent = next((p for p in range(e, min(e + K.FILL_SLACK + 1, N)) if np.isfinite(o[p]) and o[p] > 0), None)
    if ent is None or ent >= x:
        return None
    ext = next((p for p in range(x, min(x + K.EXIT_SLACK + 1, N)) if np.isfinite(o[p]) and o[p] > 0), None)
    if ext is None:
        prior = [p for p in range(ent + 1, min(x, N)) if np.isfinite(o[p]) and o[p] > 0]
        if not prior:
            return None
        ext = prior[-1]
    v5e = v[max(0, ent - 5):ent].sum() / lot
    v5x = v[max(0, ext - 5):ext].sum() / lot
    ef = float(fills.buy(np.array([o[ent]]), np.array([v5e]))[0])
    xf = float(fills.sell(np.array([o[ext]]), np.array([v5x]))[0])
    ch = float(costs.charge(True, np.array([ef]), np.array([lot]), np.array([dn]), bse)[0]
               + costs.charge(False, np.array([xf]), np.array([lot]), np.array([dn]), bse)[0])
    return {"strike": strike, "ent": ent, "ext": ext, "ef": ef, "xf": xf, "net": (xf - ef) * lot - ch}


def one_at_a_time(rows: pd.DataFrame) -> pd.DataFrame:
    """rows: und, day, e, ext (minute the position is closed). Keeps a trade only when the index has no open one."""
    keep = []
    for (_, _), g in rows.sort_values(["und", "day", "e"]).groupby(["und", "day"], sort=False):
        busy = -1
        for ix, r in g.iterrows():
            if r.e >= busy:
                keep.append(ix)
                busy = r.ext
    return rows.loc[keep]


# ================================================================================================ folds
def wf_train_end(q: date, half: bool) -> date:
    """The first day the model may NOT train on, for quarter q: q itself (quarterly refit) or the latest half-year
    refit date on or before q."""
    if not half:
        return q
    return max(r for r in K.HALF_REFITS if r <= q)


def quarter_of(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


# ================================================================================================ statistics
def auc(y: np.ndarray, p: np.ndarray) -> float:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    ok = np.isfinite(y) & np.isfinite(p)
    y, p = y[ok], p[ok]
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = pd.Series(p).rank().to_numpy()
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def _day_groups(day: np.ndarray):
    u, inv = np.unique(day, return_inverse=True)
    return u, inv


def boot_auc(y, p, day, n=K.BOOT, seed=K.SEED, p_ref=None) -> dict:
    """Day-block bootstrap of AUC (and of AUC - AUC(p_ref) when p_ref is given). p = normal-tail p of > 0.5 (or > 0)."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    ok = np.isfinite(y) & np.isfinite(p)
    if p_ref is not None:
        p_ref = np.asarray(p_ref, float)
        ok &= np.isfinite(p_ref)
    y, p, day = y[ok], p[ok], np.asarray(day)[ok]
    pr = p_ref[ok] if p_ref is not None else None
    u, inv = _day_groups(day)
    order = np.argsort(inv, kind="stable")
    starts = np.searchsorted(inv[order], np.arange(len(u)))
    ends = np.append(starts[1:], len(inv))
    rng = np.random.default_rng(seed)
    a0 = auc(y, p) - (auc(y, pr) if pr is not None else 0.5)
    stats = []
    for _ in range(n):
        pick = rng.integers(0, len(u), len(u))
        ix = np.concatenate([order[starts[k]:ends[k]] for k in pick])
        a = auc(y[ix], p[ix]) - (auc(y[ix], pr[ix]) if pr is not None else 0.5)
        stats.append(a)
    sd = float(np.nanstd(stats))
    z = a0 / sd if sd > 0 else 0.0
    return {"stat": float(a0), "sd": sd, "z": float(z), "p": float(1.0 - ndtr(z))}


def top_acc(y, p, frac=K.TOP, thr=None) -> tuple[float, int, float]:
    """Share right among the most confident `frac` of calls (|p - 0.5| at or above the (1 - frac) quantile, or above a
    given threshold). Returns (share right, n, threshold)."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    ok = np.isfinite(y) & np.isfinite(p)
    y, p = y[ok], p[ok]
    c = np.abs(p - 0.5)
    if thr is None:
        thr = float(np.quantile(c, 1.0 - frac)) if len(c) else float("nan")
    k = c >= thr
    if not k.any():
        return float("nan"), 0, thr
    right = ((p[k] >= 0.5) == (y[k] == 1)).mean()
    return float(right), int(k.sum()), thr


def hit_test(right: np.ndarray, day: np.ndarray, n=K.BOOT, seed=K.SEED) -> dict:
    """Share right and a day-block bootstrap normal-tail p of > 50%."""
    right = np.asarray(right, float)
    ok = np.isfinite(right)
    right, day = right[ok], np.asarray(day)[ok]
    if not len(right):
        return {"n": 0, "share": float("nan"), "p": 1.0}
    u, inv = _day_groups(day)
    s = np.bincount(inv, weights=right)
    c = np.bincount(inv)
    rng = np.random.default_rng(seed)
    b = []
    for _ in range(n):
        pick = rng.integers(0, len(u), len(u))
        b.append(s[pick].sum() / c[pick].sum())
    sd = float(np.std(b))
    sh = float(right.mean())
    z = (sh - 0.5) / sd if sd > 0 else 0.0
    return {"n": int(len(right)), "share": sh, "p": float(1.0 - ndtr(z))}


def twin_p(net_actual: np.ndarray, net_other: np.ndarray, n=K.TWINS, seed=K.SEED) -> float:
    """The same entries and exits with the side drawn at random: p = share of twins whose total >= the actual total.
    net_actual: each trade's net on the side taken; net_other: the same trade on the other side (NaN: no fill there,
    counted as the actual side)."""
    a = np.asarray(net_actual, float)
    o = np.where(np.isfinite(net_other), net_other, a)
    tot = a.sum()
    rng = np.random.default_rng(seed)
    flip = rng.random((n, len(a))) < 0.5
    tw = np.where(flip, o[None, :], a[None, :]).sum(axis=1)
    return float((1 + (tw >= tot).sum()) / (n + 1))


def bh(pvals: dict, m_total: int, q: float = K.GATE_Q) -> dict:
    """Benjamini-Hochberg q-values of this family inside m_total tests (earlier ones counted at p = 1)."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    out = {}
    prev = 1.0
    for rank in range(len(items), 0, -1):
        k, p = items[rank - 1]
        prev = min(prev, p * m_total / rank)
        out[k] = min(prev, 1.0)
    return out


# ================================================================================================ gates
def gate_t1(h_auc: dict, h_top: float, b_top: float, vs_base: dict, wf_quarters_ok: int) -> list[str]:
    why = []
    if not (h_auc["stat"] > 0 and h_auc["p"] < K.GATE_P):
        why.append(f"holdout AUC not above 0.5 (p {h_auc['p']:.4f})")
    if not (h_auc["stat"] + 0.5 >= K.AUC_MIN):
        why.append(f"holdout AUC {h_auc['stat'] + 0.5:.4f} < {K.AUC_MIN}")
    if not (h_top >= K.TOP_ACC):
        why.append(f"holdout top-20% right {h_top:.1%} < 55%")
    if not (b_top >= K.TOP_ACC_B):
        why.append(f"fresh months (B) top-20% right {b_top:.1%} < 53%")
    if not (vs_base["stat"] > 0 and vs_base["p"] < K.GATE_P):
        why.append(f"not above the baseline M1-LOG-B (AUC difference {vs_base['stat']:+.4f}, p {vs_base['p']:.3f})")
    if not (wf_quarters_ok >= K.TOP_QUARTERS):
        why.append(f"walk-forward top-20% >= 55% in {wf_quarters_ok} of 13 quarters < {K.TOP_QUARTERS}")
    return why


def gate_money(design_net, a_net, b_net, twin, q_pos, n_design, n_hold) -> list[str]:
    why = []
    for name, v in (("design", design_net), ("A", a_net), ("B", b_net)):
        if not (v > 0):
            why.append(f"net {name} Rs {v:,.0f} <= 0")
    if not (twin < K.GATE_P):
        why.append(f"random-side twin p {twin:.3f} >= 0.05")
    if not (q_pos >= K.MONEY_QUARTERS):
        why.append(f"net > 0 in {q_pos} of 13 design quarters < {K.MONEY_QUARTERS}")
    if n_design < K.MIN_TRADES or n_hold < K.MIN_TRADES:
        why.append(f"too few trades (design {n_design}, holdout {n_hold})")
    return why


def gate_rule(design_hit: dict, hold_hit: dict, design_net: float, hold_net: float) -> list[str]:
    why = []
    if not (design_hit["share"] > 0.5 and design_hit["p"] < K.GATE_P):
        why.append(f"design share right {design_hit['share']:.1%} (p {design_hit['p']:.3f})")
    if not (hold_hit["share"] > 0.5 and hold_hit["p"] < K.GATE_P):
        why.append(f"holdout share right {hold_hit['share']:.1%} (p {hold_hit['p']:.3f})")
    if not (hold_hit["share"] >= K.RULE_ACC):
        why.append(f"holdout share right {hold_hit['share']:.1%} < 53%")
    if not (design_net > 0):
        why.append(f"design option net Rs {design_net:,.0f} <= 0")
    if not (hold_net > 0):
        why.append(f"holdout option net Rs {hold_net:,.0f} <= 0")
    if design_hit["n"] < K.MIN_TRADES or hold_hit["n"] < K.MIN_TRADES:
        why.append(f"too few calls (design {design_hit['n']}, holdout {hold_hit['n']})")
    return why
