"""R237 (PREREG_LIB.md): 54 indicator inputs (moving averages, channels, oscillators) fed to the R235 / R236 selector.

    python3 -I research/ai_trader/r237lib.py build    # -> ~/.cache/iraalgo/ai/lib_feats.parquet
    python3 -I research/ai_trader/r237lib.py run      # -> results/meta_lib.json

The list follows github.com/f13end/tradingview-custom-indicators (movings / oscillators / channels, MIT notices). Each is
written here from its standard definition with the library's default length where it lists one; this is not a
line-by-line port. Every value at a bar uses bars up to it only (prefix test in test_r230.py). Signal source: the index.
Paper research only. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402
import r236ind as IN  # noqa: E402

DA = ME.DA
PI = np.pi


def _s(x):
    return pd.Series(np.asarray(x, float))


def sma(x, n):
    return _s(x).rolling(n).mean().to_numpy()


def ema(x, n):
    return _s(x).ewm(span=n, adjust=False).mean().to_numpy()


def rma(x, n):
    return _s(x).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()


def wsum(x, w):
    """Rolling weighted mean, w[-1] on the newest bar."""
    w = np.asarray(w, float)
    return _s(x).rolling(len(w)).apply(lambda v: float(np.dot(v, w)), raw=True).to_numpy() / w.sum()


def wma(x, n):
    return wsum(x, np.arange(1, n + 1))


def lag(x, k):
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[:-k] if k else x
    return out


def hi(x, n):
    return _s(x).rolling(n).max().to_numpy()


def lo(x, n):
    return _s(x).rolling(n).min().to_numpy()


def rsum(x, n):
    return _s(x).rolling(n).sum().to_numpy()


def rsi(x, n):
    d = np.r_[0.0, np.diff(x)]
    u, dn = rma(np.maximum(d, 0), n), rma(np.maximum(-d, 0), n)
    return 100 * u / np.where(u + dn > 0, u + dn, np.nan)


def _ssf(x, n):
    a1 = np.exp(-np.sqrt(2) * PI / n)
    b1 = 2 * a1 * np.cos(np.sqrt(2) * PI / n)
    c2, c3 = b1, -a1 * a1
    c1 = 1 - c2 - c3
    out = np.zeros(len(x))
    for i in range(len(x)):
        xi = x[i] if x[i] == x[i] else 0.0
        out[i] = c1 * xi + c2 * (out[i - 1] if i > 0 else 0.0) + c3 * (out[i - 2] if i > 1 else 0.0)
    return out


def library(x: pd.DataFrame) -> dict:
    """{name: array} for one index's continuous 5-minute bars (day, b, o, h, l, c). Bar i reads bars <= i only."""
    o, h, l, c = (x[k].to_numpy(float) for k in ("o", "h", "l", "c"))
    n = len(c)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr = rma(tr, 14)
    atr = np.where(atr > 0, atr, np.nan)
    d = np.r_[0.0, np.diff(c)]
    up, dn = np.maximum(d, 0), np.maximum(-d, 0)
    F, MA = {}, {}
    # ---- moving averages
    MA["hull14"] = wma(2 * wma(c, 7) - wma(c, 14), 4)
    vol14 = rsum(np.abs(d), 14)
    er = np.abs(c - lag(c, 14)) / np.where(vol14 > 0, vol14, np.nan)
    sc = (np.nan_to_num(er) * (2 / 3 - 2 / 31) + 2 / 31) ** 2
    kama = np.zeros(n)
    hh10, ll10, hh20, ll20 = hi(h, 10), lo(l, 10), hi(h, 20), lo(l, 20)
    n1, n2, n3 = (hh10 - ll10) / 10, (lag(hh10, 10) - lag(ll10, 10)) / 10, (hh20 - ll20) / 20
    with np.errstate(invalid="ignore", divide="ignore"):
        D = (np.log(n1 + n2) - np.log(n3)) / np.log(2)
    fa = np.clip(np.exp(-4.6 * (D - 1)), 0.01, 1.0)
    frama = np.zeros(n)
    cmo9 = 100 * (rsum(up, 9) - rsum(dn, 9)) / np.where(rsum(up, 9) + rsum(dn, 9) > 0, rsum(up, 9) + rsum(dn, 9), np.nan)
    vk = np.nan_to_num(np.abs(cmo9) / 100) * (2 / 10)
    vidya = np.zeros(n)
    mcg = np.zeros(n)
    L = np.zeros((4, n))
    holt, hb = np.zeros(n), np.zeros(n)
    ahr = np.zeros(n)
    ha, hg = 2 / 21, 2 / 21
    for i in range(n):
        p = i - 1
        kama[i] = c[i] if i == 0 else sc[i] * c[i] + (1 - sc[i]) * kama[p]
        a = fa[i] if fa[i] == fa[i] else 1.0
        frama[i] = c[i] if i == 0 else a * c[i] + (1 - a) * frama[p]
        vidya[i] = c[i] if i == 0 else vk[i] * c[i] + (1 - vk[i]) * vidya[p]
        mcg[i] = c[i] if i == 0 else mcg[p] + (c[i] - mcg[p]) / (0.6 * 14 * (c[i] / mcg[p]) ** 4)
        if i == 0:
            L[:, 0] = c[0]
            holt[0] = c[0]
            ahr[0] = c[0]
        else:
            L[0, i] = 0.7 * c[i] + 0.3 * L[0, p]
            L[1, i] = -0.3 * L[0, i] + L[0, p] + 0.3 * L[1, p]
            L[2, i] = -0.3 * L[1, i] + L[1, p] + 0.3 * L[2, p]
            L[3, i] = -0.3 * L[2, i] + L[2, p] + 0.3 * L[3, p]
            holt[i] = (1 - ha) * (holt[p] + hb[p]) + ha * c[i]
            hb[i] = (1 - hg) * hb[p] + hg * (holt[i] - holt[p])
            back = ahr[i - 9] if i >= 9 else ahr[0]
            ahr[i] = ahr[p] + (c[i] - (ahr[p] + back) / 2) / 9
    MA["kama14"], MA["frama20"], MA["vidya9"], MA["mcg14"], MA["holt20"], MA["ahrens9"] = kama, frama, vidya, mcg, holt, ahr
    MA["lag07"] = (L[0] + 2 * L[1] + 2 * L[2] + L[3]) / 6
    e = c
    es = []
    for _ in range(6):
        e = ema(e, 5)
        es.append(e)
    a_ = 0.7
    MA["t3_5"] = (-a_ ** 3) * es[5] + (3 * a_ ** 2 + 3 * a_ ** 3) * es[4] + (-6 * a_ ** 2 - 3 * a_ - 3 * a_ ** 3) * es[3] + (1 + 3 * a_ + a_ ** 3 + 3 * a_ ** 2) * es[2]
    MA["zlema20"] = ema(c + (c - np.nan_to_num(lag(c, 9), nan=c[0])), 20)
    k = np.arange(9)
    MA["alma9"] = wsum(c, np.exp(-((k - 0.85 * 8) ** 2) / (2 * (9 / 6) ** 2)))
    w14, s14 = wma(c, 14), sma(c, 14)
    MA["lsma14"] = 3 * w14 - 2 * s14
    MA["ssf15"] = np.where(np.arange(n) >= 30, _ssf(c, 15), np.nan)
    e14 = ema(c, 14)
    MA["dema14"] = 2 * e14 - ema(e14, 14)
    MA["tma20"] = sma(sma(c, 10), 11)
    MA["swma20"] = wsum(c, np.sin((np.arange(20) + 1) * PI / 21))
    MA["median14"] = _s(c).rolling(14).median().to_numpy()
    MA["wilder14"] = rma(c, 14)
    # parabolic SAR (0.02, 0.02, 0.2)
    sar = np.zeros(n)
    up_tr, ep, af = True, h[0], 0.02
    sar[0] = l[0]
    for i in range(1, n):
        s = sar[i - 1] + af * (ep - sar[i - 1])
        if up_tr:
            s = min(s, l[i - 1], l[i - 2] if i > 1 else l[i - 1])
            if l[i] < s:
                up_tr, s, ep, af = False, ep, l[i], 0.02
            elif h[i] > ep:
                ep, af = h[i], min(af + 0.02, 0.2)
        else:
            s = max(s, h[i - 1], h[i - 2] if i > 1 else h[i - 1])
            if h[i] > s:
                up_tr, s, ep, af = True, ep, h[i], 0.02
            elif l[i] < ep:
                ep, af = l[i], min(af + 0.02, 0.2)
        sar[i] = s
    MA["psar"] = sar
    for k_, v in MA.items():
        F[f"ma_{k_}"] = (c - v) / atr
    # ---- channels (position inside, 0..1 and beyond)
    def pos(u, d_):
        return (c - d_) / np.where(u > d_, u - d_, np.nan)
    F["ch_don20"] = pos(lag(hh20, 1), lag(ll20, 1))
    wdt = 4 * (h - l) / (h + l)
    F["ch_accel20"] = pos(sma(h * (1 + wdt), 20), sma(l * (1 - wdt), 20))
    F["ch_starc"] = pos(sma(c, 6) + 2 * rma(tr, 15), sma(c, 6) - 2 * rma(tr, 15))
    F["ch_mac20"] = pos(sma(h, 20), sma(l, 20))
    # ---- oscillators
    cu = np.maximum(L[0] - L[1], 0) + np.maximum(L[1] - L[2], 0) + np.maximum(L[2] - L[3], 0)
    cd = np.maximum(L[1] - L[0], 0) + np.maximum(L[2] - L[1], 0) + np.maximum(L[3] - L[2], 0)
    F["os_lrsi"] = np.where(cu + cd > 0, cu / np.where(cu + cd > 0, cu + cd, 1), 0.0)
    F["os_cmo9"] = cmo9
    dmx, dmn = np.maximum(h - lag(h, 1), 0), np.maximum(lag(l, 1) - l, 0)
    F["os_dem14"] = sma(dmx, 14) / np.where(sma(dmx, 14) + sma(dmn, 14) > 0, sma(dmx, 14) + sma(dmn, 14), np.nan)
    F["os_cg10"] = -wsum(c, np.arange(10, 0, -1)) * 55 / rsum(c, 10) + 5.5
    al = (np.cos(2 * PI / (48 * np.sqrt(2))) + np.sin(2 * PI / (48 * np.sqrt(2))) - 1) / np.cos(2 * PI / (48 * np.sqrt(2)))
    hp = np.zeros(n)
    for i in range(2, n):
        hp[i] = (1 - al / 2) ** 2 * (c[i] - 2 * c[i - 1] + c[i - 2]) + 2 * (1 - al) * hp[i - 1] - (1 - al) ** 2 * hp[i - 2]
    roof = _ssf((hp + np.r_[0.0, hp[:-1]]) / 2, 10)
    roof = np.where(np.arange(n) >= 100, roof, np.nan)
    F["os_roof"] = roof / atr
    rmx, rmn = hi(roof, 20), lo(roof, 20)
    F["os_estoch"] = (roof - rmn) / np.where(rmx > rmn, rmx - rmn, np.nan)
    F["os_erg"] = 100 * ema(ema(d, 25), 13) / np.where(ema(ema(np.abs(d), 25), 13) > 0, ema(ema(np.abs(d), 25), 13), np.nan)
    slope = 6 * (w14 - s14) / 13
    F["os_fosc14"] = 100 * (c - lag(MA["lsma14"] + slope, 1)) / c
    g, ls_ = np.maximum(c - o, 0), np.maximum(o - c, 0)
    F["os_imi14"] = 100 * rsum(g, 14) / np.where(rsum(g, 14) + rsum(ls_, 14) > 0, rsum(g, 14) + rsum(ls_, 14), np.nan)
    F["os_kri14"] = 100 * (c - s14) / s14
    F["os_kurt20"] = _s(d).rolling(20).kurt().to_numpy()
    F["os_rvgi10"] = sma(c - o, 10) / np.where(sma(h - l, 10) > 0, sma(h - l, 10), np.nan)
    F["os_ppo"] = 100 * (ema(c, 12) - ema(c, 26)) / ema(c, 26)
    F["os_pgo14"] = (c - s14) / np.where(ema(tr, 14) > 0, ema(tr, 14), np.nan)
    roc1 = 100 * d / pc
    F["os_pmo"] = _s(_s(roc1 * 10).ewm(alpha=2 / 35, adjust=False).mean()).ewm(alpha=2 / 20, adjust=False).mean().to_numpy()
    den = rma(tr, 14) * np.sqrt(14)
    F["os_rwi14"] = ((h - lag(l, 14)) - (lag(h, 14) - l)) / np.where(den > 0, den, np.nan)
    F["os_ravi"] = 100 * (sma(c, 7) - sma(c, 65)) / sma(c, 65)
    m5 = c - lag(c, 5)
    u5, d5 = rma(np.nan_to_num(np.maximum(m5, 0)), 14), rma(np.nan_to_num(np.maximum(-m5, 0)), 14)
    F["os_rmi"] = np.where(np.arange(n) >= 20, 100 * u5 / np.where(u5 + d5 > 0, u5 + d5, np.nan), np.nan)
    sd10 = _s(c).rolling(10).std(ddof=0).to_numpy()
    uu, dd = ema(np.nan_to_num(np.where(d > 0, sd10, 0)), 14), ema(np.nan_to_num(np.where(d < 0, sd10, 0)), 14)
    F["os_rvi"] = np.where(np.arange(n) >= 24, 100 * uu / np.where(uu + dd > 0, uu + dd, np.nan), np.nan)
    e13 = ema(c, 13)
    F["os_sroc"] = 100 * (e13 - lag(e13, 21)) / lag(e13, 21)
    streak = np.zeros(n)
    for i in range(1, n):
        streak[i] = (streak[i - 1] + 1 if streak[i - 1] > 0 else 1) if d[i] > 0 else ((streak[i - 1] - 1 if streak[i - 1] < 0 else -1) if d[i] < 0 else 0)
    prank = _s(roc1).rolling(100).apply(lambda v: float((v[:-1] < v[-1]).mean() * 100), raw=True).to_numpy()
    F["os_crsi"] = (rsi(c, 3) + rsi(streak, 2) + prank) / 3
    rel, rng_ = c - (hh10 + ll10) / 2, hh10 - ll10
    F["os_smi"] = 200 * ema(ema(np.nan_to_num(rel), 3), 3) / np.where(ema(ema(np.nan_to_num(rng_), 3), 3) > 0, ema(ema(np.nan_to_num(rng_), 3), 3), np.nan)
    F["os_smi"] = np.where(np.arange(n) >= 16, F["os_smi"], np.nan)
    cfp, cfm = np.zeros(n), np.zeros(n)
    for i in range(1, n):
        cfp[i] = up[i] + cfp[i - 1] if up[i] > 0 else 0.0
        cfm[i] = dn[i] + cfm[i - 1] if dn[i] > 0 else 0.0
    F["os_tcf35"] = ((rsum(up, 35) - rsum(cfm, 35)) - (rsum(dn, 35) - rsum(cfp, 35))) / (atr * 35)
    m20 = c - lag(c, 20)
    F["os_tdi_dir"] = rsum(m20, 20) / (atr * 20)
    F["os_tdi"] = (np.abs(rsum(m20, 20)) - (rsum(np.abs(m20), 40) - rsum(np.abs(m20), 20))) / (atr * 20)
    s60 = sma(c, 60)
    dv = c - s60
    ps_, ng_ = rsum(np.maximum(dv, 0), 30), rsum(np.maximum(-dv, 0), 30)
    F["os_tii"] = 100 * ps_ / np.where(ps_ + ng_ > 0, ps_ + ng_, np.nan)
    hh15, ll15 = hi(h, 15), lo(l, 15)
    bp, sp = hh15 - lag(ll15, 15), lag(hh15, 15) - ll15
    F["os_ttf15"] = 100 * (bp - sp) / np.where(bp + sp != 0, 0.5 * (bp + sp), np.nan)
    F["os_vhf28"] = (hi(c, 28) - lo(c, 28)) / np.where(rsum(np.abs(d), 28) > 0, rsum(np.abs(d), 28), np.nan)
    F["os_volratio14"] = tr / np.where(ema(tr, 14) > 0, ema(tr, 14), np.nan)
    sd20 = _s(c).rolling(20).std(ddof=0).to_numpy()
    F["os_z20"] = (c - sma(c, 20)) / np.where(sd20 > 0, sd20, np.nan)
    r14 = rsi(c, 14)
    s2 = ema(ema(np.nan_to_num(r14, nan=50.0), 5), 3)
    F["os_deriv"] = s2 - sma(s2, 9)
    F["os_rrsi14"] = 100 * rsum(up, 14) / np.where(rsum(up, 14) + rsum(dn, 14) > 0, rsum(up, 14) + rsum(dn, 14), np.nan)
    return {k_: np.where(np.isfinite(v), v, np.nan) for k_, v in F.items()}


UNSIGNED = ("os_kurt20", "os_tdi", "os_vhf28", "os_volratio14")
CENTER = {"os_lrsi": 0.5, "os_dem14": 0.5, "os_estoch": 0.5, "os_imi14": 50, "os_rmi": 50, "os_rvi": 50, "os_crsi": 50,
          "os_tii": 50, "os_rrsi14": 50, "ch_don20": 0.5, "ch_accel20": 0.5, "ch_starc": 0.5, "ch_mac20": 0.5}


def cmd_build():
    paths = ME.AG.Paths()
    out = []
    for u in DA.UNDS:
        x = ME.bars(paths.G[u])
        F = library(x)
        out.append(pd.DataFrame({"und": u, "day": x.day, "b": x.b, **F}))
        print(u, len(x), len(F), flush=True)
    f = pd.concat(out, ignore_index=True)
    f.to_parquet(DA.C / "lib_feats.parquet")
    print(f.shape, f.drop(columns=["und", "day", "b"]).notna().mean().round(3).min())


def build_X(extra_pool: pd.DataFrame | None = None, strats=None) -> tuple[pd.DataFrame, list, list]:
    """R236's 15-proposer pool with every input: (X, R236's columns, R237's columns). R246 adds a pool (R52) and its name."""
    pools = [pd.read_parquet(DA.C / "meta_pool.parquet"), pd.read_parquet(DA.C / "ind_pool.parquet")]
    if extra_pool is not None:
        pools.append(extra_pool)
    p = pd.concat(pools, ignore_index=True)
    p = p.sort_values(["day", "dm", "und", "strat"]).reset_index(drop=True)
    X, cols = ME.design(p, strats=strats or IN.ALL_STRATS)
    X = X.merge(pd.read_parquet(DA.C / "ind_feats.parquet"), on=["und", "day", "b"], how="left")
    lib = pd.read_parquet(DA.C / "lib_feats.parquet")
    lcols = [c for c in lib.columns if c not in ("und", "day", "b")]
    X = X.merge(lib, on=["und", "day", "b"], how="left")
    signed = {}
    for c in lcols:
        if c not in UNSIGNED:
            signed[f"s_{c}"] = X.side * (X[c] - CENTER.get(c, 0.0))
    X = pd.concat([X, pd.DataFrame(signed)], axis=1)
    c236 = cols + list(IN.IND_COLS)
    return X, c236, c236 + lcols + list(signed)


def cmd_run():
    X, _, c237 = build_X()
    ME.evaluate(X, c237, "meta_lib", "meta_lib_scored", strats=IN.ALL_STRATS)


if __name__ == "__main__":
    {"build": cmd_build, "run": cmd_run}[sys.argv[1]]()
