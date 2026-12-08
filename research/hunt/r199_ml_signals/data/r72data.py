"""R199 R72 dataset (PREREG.md, Amendment A): every raw R72 Breadth Donchian-20 candidate, Aug 2021 - 13 Nov 2026, with
the pre-registered causal features and the exit-free labels. No model is trained here.

    python3 -I research/hunt/r199_ml_signals/data/r72data.py h1      # R29 option table + straddle, Jan - 5 Jul 2024
    python3 -I research/hunt/r199_ml_signals/data/r72data.py base    # candidates, features, R29 labels -> <OUT>/r72_base.parquet
    python3 -I research/hunt/r199_ml_signals/data/r72data.py app     # the app's exits (R198 / R186 engine, 20 Nov 2024 on)
    python3 -I research/hunt/r199_ml_signals/data/r72data.py join    # -> <OUT>/r72_dataset.parquet + r72_report.md

OUT = R199_OUT (default ~/.cache/iraalgo/r199), outside git. `app` runs in its own process (R186's modules share names
with R29's: engine, sim); the others never import R186.

Candidates are R196's (r196study.candidates, variant B0 / A0): the five indices' 5-minute bars (r196rules.bars5), R72's
breadth break with M = 4 of the five (r72rules.breadth_breakout), entries 09:20 - 15:10 on the four traded indices (Ex-BN).
The index series is one continuous series over R198's lake (2021 - 2023) and the joined lake (2024 - 13 Nov 2026).
Option tables (R29's format, ATM = offset 0 at the signal minute, expiry days by R25's rule) by date: R198's (to 2023),
this study's Jan - Jun 2024 build (liq196data.build_options, R196's builder), R196's (Jul 2024 on).

Labels (R29's fill: next minute's open + 5 bps + 1 / 2 / 4 half-spread ticks by the last 5 minutes' volume; here 2x):
ret15 / ret30 / ret60 = sold at market at the open of entry + H (R29 time-stop rule), no stop, no target, capped by R29's
square-off (15:20, 15:05 on expiry days; `_trunc` marks a cap); dated charges (obuy Costs("dated")), 1 lot. MFE60 / MAE60
= best high / worst low over the 60 minutes from the entry minute vs the 2x fill, x qty (gross). y = ret30 > 0. Reference
nets (never for fitting): R29's X1 and X4 at 1x and 2x (dated), R29's X1 at 1x with app charges (R196's own number, for
parity), and the app's exit (R198 APP on R186's engine) from 20 Nov 2024. The same for the 1-ITM strike (`_itm1`).

Signal source: the index. Option-chain data only as context. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HUNT = ROOT / "research" / "hunt"
sys.path.insert(0, str(HERE))
import features as F  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()
OUT = Path(os.environ.get("R199_OUT", str(CACHE / "r199"))).expanduser()
LAKE_OLD = CACHE / "r198_lake"
LAKE_NEW = CACHE / "r186ext_nov" / "lake_joined"
SRC_DIR = {"old": CACHE / "r198", "h1": OUT / "h1", "new": CACHE / "r196"}     # <dir>/r29/opt_<U>.npz, <dir>/strad_<U>.npz
R196_DIR = CACHE / "r196"

FIRST, LAST = date(2021, 8, 1), date(2026, 11, 13)
OLD_LAST = date(2023, 12, 31)
H1_FROM, H1_BUILD_TO = date(2024, 1, 1), date(2024, 7, 5)       # built a few days past June so 28 Jun's expiry is seen
NEW_FROM = date(2024, 7, 1)
APP_FROM = date(2024, 11, 20)                                   # R198's app-exit engine (R186 stores) starts here
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
EXEC = ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0}
BSE = {"SENSEX"}
N = 375
FIRST_ENTRY_ROW, LAST_ENTRY_ROW = 5, 355
HORIZONS = (15, 30, 60)
MFE_WIN = 60
INF = 1e18

FEATURES = ("f_brk_atr", "f_wick", "f_body", "f_ret5", "f_ret15", "f_ret60", "f_day_range", "f_gap", "f_prev_range",
            "f_dist_high", "f_dist_low", "f_breadth5", "f_breadth15", "f_vix", "f_vix_chg", "f_atm_iv", "f_iv_chg_0920",
            "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30", "f_oi_opp_chg15",
            "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "f_minute", "f_dte", "f_monthly", "f_weekday", "f_index", "f_side",
            "f_era")


def _paths():
    for p in (ROOT / "research", ROOT, HUNT / "r29", HUNT / "r72", HUNT / "r195_pr19_forward",
              HUNT / "r196_pr19_reproduce" / "r72", HUNT / "r196_pr19_reproduce" / "liq"):
        if str(p) not in sys.path:
            sys.path.append(str(p))


def src_of(d_ord: int) -> str:
    d = date.fromordinal(int(d_ord))
    return "old" if d <= OLD_LAST else ("h1" if d < NEW_FROM else "new")


# ------------------------------------------------------------------------------------------------ pure: costs, labels
_DATED = None


def dated_net(entry, exit_px, qty, d: date, bse: bool) -> float:
    """Net of one bought option at the charges in force on day d (R198's dated_net): (exit - entry) x qty - both orders."""
    global _DATED
    if not (np.isfinite(entry) and np.isfinite(exit_px)):
        return float("nan")
    if _DATED is None:
        _paths()
        from obuy.costs import Costs
        _DATED = Costs("dated")
    dn = np.array([(d - date(1970, 1, 1)).days])
    q = np.array([float(qty)])
    ch = _DATED.charge(True, np.array([entry]), q, dn, bse) + _DATED.charge(False, np.array([exit_px]), q, dn, bse)
    return float((exit_px - entry) * qty - ch[0])


def labels(P, t: int, sq: int, qty: float, d: date, bse: bool, sfx: str = "") -> dict:
    """Exit-free labels and the R29 reference nets of one held strike. P: (5, 375) O H L C V or None. Reads the path only
    from the entry minute t + 1 on, except the volume of rows t-4..t that sets R29's entry spread (known at the signal)."""
    _paths()
    import sim as S29
    nan = float("nan")
    out = {f"filled{sfx}": False}
    if P is None:
        return out
    S = S29.simulate
    en2, ex2, xr2, _, _ = S(P, t, sq, 2.0, INF, 0.0, INF, 0.0, INF, HORIZONS[0], float(qty), 2.0)
    if not np.isfinite(en2):
        return out
    out[f"filled{sfx}"] = True
    e = t + 1
    out[f"entry_2x{sfx}"] = float(en2)
    for H in HORIZONS:
        en, ex, xr, _, _ = S(P, t, sq, 2.0, INF, 0.0, INF, 0.0, INF, H, float(qty), 2.0)
        out[f"ret{H}{sfx}"] = dated_net(en, ex, qty, d, bse)
        out[f"ret{H}_pct{sfx}"] = out[f"ret{H}{sfx}"] / (en * qty) if en > 0 else nan
        out[f"ret{H}_trunc{sfx}"] = bool(e + H > sq)
    hi = P[1][e:min(e + MFE_WIN, sq)]
    lo = P[2][e:min(e + MFE_WIN, sq)]
    out[f"mfe60{sfx}"] = float((np.nanmax(hi) - en2) * qty) if np.isfinite(hi).any() else nan
    out[f"mae60{sfx}"] = float((np.nanmin(lo) - en2) * qty) if np.isfinite(lo).any() else nan
    out[f"y{sfx}"] = bool(out[f"ret30{sfx}"] > 0)
    for name in ("X1", "X4"):
        a = S29.EXITS[name]
        for mult, tag in ((1.0, "1x"), (2.0, "2x")):
            en, ex, xr, why, _ = S(P, t, sq, a[0], a[1], a[2], a[3], a[4], a[5], a[6], float(qty), mult)
            out[f"ref_{name.lower()}_{tag}{sfx}"] = dated_net(en, ex, qty, d, bse)
            if name == "X1" and mult == 1.0:
                out[f"ref_x1_1x_app{sfx}"] = float(S29.net(np.array([en]), np.array([ex]), qty, bse)[0])
                out[f"ref_x1_entry_1x{sfx}"] = float(en)
                out[f"ref_x1_exit_1x{sfx}"] = float(ex)
    return out


# ------------------------------------------------------------------------------------------------ inputs
def index_minutes_all(und: str):
    """(day ordinal, m, o, h, l, c) of every good minute of `und` over R198's lake and the joined lake, oldest first."""
    _paths()
    import r29cfg as K29
    import r29data as D29
    parts = []
    for lake, last in ((LAKE_OLD, OLD_LAST), (LAKE_NEW, LAST)):
        K29.LAKE, K29.LAST_DAY = lake, last
        parts.append(D29.index_minutes(und))
    M = pd.concat(parts, ignore_index=True).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    M = M[M.flag == "ok"]
    d = pd.to_datetime(M.day).dt.date.map(date.toordinal).values.astype(np.int64)
    return d, M.minute.values.astype(np.int64), M.open.values, M.high.values, M.low.values, M.close.values


def day_arrays(mins) -> tuple[dict, dict, np.ndarray]:
    """{day: (o, h, l, c) (375,) arrays}, {day: (previous session's close, high, low, today's first open)}, sessions."""
    d, m, o, h, l, c = mins
    out = {}
    starts = np.r_[0, np.flatnonzero(np.diff(d)) + 1] if len(d) else np.zeros(0, int)
    for s, e in zip(starts, np.r_[starts[1:], len(d)]):
        a = np.full((4, N), np.nan)
        mm = m[s:e]
        for j, x in enumerate((o, h, l, c)):
            a[j, mm] = x[s:e]
        out[int(d[s])] = a
    days = np.array(sorted(out), dtype=np.int64)
    prev = {}
    for k in range(len(days)):
        a = out[int(days[k])]
        fo = _first(a[0])
        if k == 0:
            prev[int(days[k])] = (np.nan, np.nan, np.nan, fo)
            continue
        p = out[int(days[k - 1])]
        prev[int(days[k])] = (F.last_valid(p[3], N - 1, N - 1, True), float(np.nanmax(p[1])), float(np.nanmin(p[2])), fo)
    return out, prev, days


def _first(a) -> float:
    a = np.asarray(a, float)
    f = np.flatnonzero(np.isfinite(a))
    return float(a[f[0]]) if len(f) else float("nan")


def load_opts(und: str) -> dict:
    _paths()
    import r29cfg as K29
    import r29data as D29
    out = {}
    for s, p in SRC_DIR.items():
        K29.OUT = p / "r29"
        out[s] = D29.load_options(und)
    return out


def load_strad(und: str) -> dict:
    out = {}
    for s, p in SRC_DIR.items():
        f = p / f"strad_{und}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        for d, a in zip(z["days"], z["s"]):
            if src_of(int(d)) == s:
                out[int(d)] = a
    return out


def chain_pass(und: str, days: set, keys: set) -> tuple[dict, dict]:
    """One read of every raw option file of `und`: the ATM IV grid (R196's R72 rule: mean IV > 0 of the offset-0 rows
    per minute, no date floor) on `days`, and {(day, side, strike): (375,) OI} for `keys` (first print of a minute)."""
    _paths()
    import r29data as D29
    iv, oi = {}, {}
    kdf = pd.DataFrame(sorted(keys), columns=["d", "side", "strike"]) if keys else None
    files = sorted(LAKE_OLD.glob(f"opt_{und}_WEEK_*.parquet")) + sorted(LAKE_NEW.glob(f"opt_{und}_WEEK_*.parquet"))
    for p in files:
        o = D29._read(p, ["ts", "offset", "side", "strike", "iv", "oi"])
        dd = o.ts.dt.date
        o = o[(dd >= FIRST) & (dd <= LAST)]
        if not len(o):
            continue
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        o = o[o.d.isin(days)]
        a = o[(o.offset == 0) & (o.iv > 0)]
        g = a.groupby(["d", "m"]).iv.mean()
        for d, s in g.groupby(level=0):
            arr = iv.setdefault(int(d), np.full(N, np.nan))
            arr[s.index.get_level_values(1).values] = s.values
        if kdf is not None:
            o["side"] = o.side.astype(str).str[0].str.upper()
            o = o.drop_duplicates(["d", "m", "side", "strike"], keep="first")
            x = o.merge(kdf, on=["d", "side", "strike"], how="inner")
            for (d, s, k), gg in x.groupby(["d", "side", "strike"]):
                arr = oi.setdefault((int(d), s, float(k)), np.full(N, np.nan))
                v = gg.oi.values.astype(float)
                arr[gg.m.values] = np.where(v > 0, v, np.nan)
        del o
    return iv, oi


# ------------------------------------------------------------------------------------------------ candidates
def breaks(mins: dict, first: date = FIRST, last: date = LAST) -> list:
    """R196's raw R72 candidates (r196study.candidates' rule) from {und: (d, m, o, h, l, c)} minutes, with the bar
    features (break strength, wick, body) and the breadth counts. Each reads bars 0..i and panel rows 0..r only."""
    _paths()
    import r195rules as RR
    import r196rules as R
    import r72rules as P72
    bars = {u: R.bars5(*mins[u]) for u in UNDS if u in mins}
    panel = P72.Panel({u: bars[u] for u in bars})
    brk4 = P72.breadth_breakout(panel, 4)
    U = panel.unds
    nr = len(panel.keys)
    flags = {1: np.zeros((nr, len(U)), bool), -1: np.zeros((nr, len(U)), bool)}
    row_of = {}
    for k, u in enumerate(U):
        jj = panel.j[u]
        ok = jj >= 0
        flags[1][ok, k] = panel.f[u]["up"][jj[ok]]
        flags[-1][ok, k] = panel.f[u]["dn"][jj[ok]]
        inv = np.full(len(bars[u][0]), -1, np.int64)
        inv[jj[ok]] = np.flatnonzero(ok)
        row_of[u] = inv
    out = []
    for u in EXEC:
        if u not in bars:
            continue
        D, B, O, H, L, C = bars[u]
        for i, side, _inval in brk4[u]:
            d = int(D[i])
            er = 5 * (int(B[i]) + 1)
            if d < first.toordinal() or d > last.toordinal() or not (FIRST_ENTRY_ROW <= er <= LAST_ENTRY_ROW):
                continue
            r = int(row_of[u][i])
            out.append(dict(und=u, day=d, er=er, t=er - 1, side="C" if side > 0 else "P", s=int(side),
                            f_brk_atr=RR.break_strength(H, L, C, i, side),
                            f_wick=RR.opposing_wick(O[i], H[i], L[i], C[i], side),
                            f_body=F.body_share(O[i], H[i], L[i], C[i], side),
                            f_breadth5=F.breadth_count(flags[side], panel.rs, r, 1),
                            f_breadth15=F.breadth_count(flags[side], panel.rs, r, 3)))
    for c in out:
        if c["f_brk_atr"] is None:
            c["f_brk_atr"] = float("nan")
    return out


def strikes(c: dict, op) -> tuple:
    """(ATM strike, 1-ITM strike) at the signal minute (R29 strike_for); (None, None) without an ATM there."""
    _paths()
    import sim as S29
    if op is None:
        return None, None
    k0 = S29.strike_for(op, c["day"], c["t"], c["side"], 0, STEP[c["und"]])
    k1 = S29.strike_for(op, c["day"], c["t"], c["side"], 1, STEP[c["und"]])
    return k0, k1


def _sq_row(op, d: int) -> int:
    _paths()
    import sim as S29
    return int(S29.sq_row(op, d))


def oi_keys(c: dict, k0) -> list:
    st = STEP[c["und"]]
    return [(c["day"], s, float(k)) for s in ("C", "P") for k in (k0 - st, k0, k0 + st)]


def row_features(c: dict, ix, prev, vix, vprev, iv, strad, P0, oi_get, k0, expiries, sessions, qty) -> dict:
    """The day- and chain-level features of one candidate at its signal minute t. ix: today's (4, 375) index O H L C;
    prev: (previous close, high, low, today's first open); vix: today's (4, 375) VIX or None, vprev its previous close;
    iv / strad: today's (375,) grids or None; P0: the ATM option's (5, 375) path or None; oi_get(day, side, strike) ->
    (375,) or None. Every array is read at rows <= t only."""
    _paths()
    import liq196data as RD
    import r196rules as R
    t, s, d = c["t"], c["s"], c["day"]
    nan = float("nan")
    o, h, l, cl = (ix[j] for j in range(4)) if ix is not None else (None,) * 4
    f = {}
    if ix is not None:
        f["f_ret5"], f["f_ret15"], f["f_ret60"] = (F.ret_dir(cl, t, k, s) for k in (5, 15, 60))
        f["f_day_range"] = F.day_range(h, l, cl, t)
        f["f_dist_high"], f["f_dist_low"] = F.dist_to_high(h, l, cl, t), F.dist_to_low(h, l, cl, t)
        semi = R.semi_vol_pct(cl[:t + 1], s)
        park = RD.parkinson_rv_pct(h, l, t)
    else:
        f.update(f_ret5=nan, f_ret15=nan, f_ret60=nan, f_day_range=nan, f_dist_high=nan, f_dist_low=nan)
        semi, park = None, nan
    pc, ph, pl, fo = prev if prev is not None else (nan,) * 4
    f["f_gap"] = F.gap_dir(fo, pc, s)
    f["f_prev_range"] = F.prev_range(ph, pl, pc)
    vx = F.last_valid(vix[3], t, 4, True) if vix is not None else nan
    f["f_vix"], f["f_vix_chg"] = vx, F.pct_change(vx, vprev)
    ivt = float(iv[t]) if iv is not None and np.isfinite(iv[t]) else nan
    f["f_atm_iv"] = ivt
    f["f_iv_chg_0920"] = F.pct_change(ivt, iv[5]) if iv is not None and t >= 5 else nan
    f["f_str_0920"] = R.straddle_vs_0920(strad, t)
    f["f_fk_park"] = RD.fk_ratio(park, ivt)
    fk = R.fk_ratio(semi, ivt if np.isfinite(ivt) else None)
    f["f_fk_semi"] = nan if fk is None else fk
    if k0 is not None:
        st = STEP[c["und"]]
        ks = (k0 - st, k0, k0 + st)
        own, opp = c["side"], "P" if c["side"] == "C" else "C"
        A = {sd: [oi_get(d, sd, float(k)) for k in ks] for sd in ("C", "P")}
        A = {sd: (None if any(a is None for a in v) else v) for sd, v in A.items()}
        for lab, sd in (("own", own), ("opp", opp)):
            for k in (15, 30):
                f[f"f_oi_{lab}_chg{k}"] = F.oi_change(A[sd], t, k) if A[sd] is not None else nan
        f["f_pcr3"] = F.pcr(A["P"], A["C"], t) if A["P"] is not None and A["C"] is not None else nan
    else:
        f.update(f_oi_own_chg15=nan, f_oi_own_chg30=nan, f_oi_opp_chg15=nan, f_oi_opp_chg30=nan, f_pcr3=nan)
    f["f_opt_vol5"] = F.vol_sum(P0[4], t, 5) / qty if P0 is not None and qty > 0 else nan
    f["f_minute"] = float(c["er"])
    f["f_dte"] = F.dte_trading(d, expiries, sessions)
    f["f_monthly"] = F.is_monthly_expiry(F.next_expiry(d, expiries), expiries)
    dd = date.fromordinal(d)
    f["f_weekday"] = float(dd.weekday())
    f["f_index"], f["f_side"], f["f_era"] = c["und"], c["side"], F.era_of(dd)
    return f


# ------------------------------------------------------------------------------------------------ commands
def cmd_h1():
    """Jan - 5 Jul 2024 R29 option table and straddle grid with R196's own builder (liq196data.build_options)."""
    _paths()
    import liq196cfg as KL
    import liq196data as RD
    import r29cfg as K29
    import r29data as D29
    link = OUT / "h1_lake"
    link.mkdir(parents=True, exist_ok=True)
    (OUT / "h1" / "r29").mkdir(parents=True, exist_ok=True)
    for u in EXEC:
        src = LAKE_NEW / f"opt_{u}_WEEK_2024.parquet"
        dst = link / src.name
        if not dst.exists():
            dst.symlink_to(src)
    KL.LAKE, KL.HIST_FROM, KL.LAST = link, H1_FROM, H1_BUILD_TO
    KL.OUT = OUT / "h1"
    K29.OUT = OUT / "h1" / "r29"
    K29.LAST_DAY = H1_BUILD_TO
    info = {}
    for u in EXEC:
        op, strad = RD.build_options(u)
        D29.save_options(u, op)
        RD.save_strad(u, strad)
        od = sorted(op.atm)
        info[u] = dict(option_days=len(od), first=str(date.fromordinal(od[0])), last=str(date.fromordinal(od[-1])),
                       expiry_days=len(op.expiry), strad_days=len(strad))
        print(u, info[u], flush=True)
        del op
    (OUT / "h1" / "build_info.json").write_text(json.dumps(info, indent=1))


def cmd_base():
    _paths()
    import r29cfg as K29
    OUT.mkdir(parents=True, exist_ok=True)
    mins = {u: index_minutes_all(u) for u in UNDS}
    print("index minutes", {u: len(v[0]) for u, v in mins.items()}, flush=True)
    core = breaks(mins)
    print("candidates", len(core), flush=True)
    vix_min = index_minutes_all("INDIAVIX")
    vix, vprev, _ = day_arrays(vix_min)
    rows, dropped, ivcheck = [], [], {}
    for u in EXEC:
        cu = [c for c in core if c["und"] == u]
        ix, prev, sessions = day_arrays(mins[u])
        opts = load_opts(u)
        strad = load_strad(u)
        expiries = np.array(sorted({d for s, op in opts.items() if op is not None for d in op.expiry if src_of(d) == s}),
                            dtype=np.int64)
        need_days, need_keys = set(), set()
        for c in cu:
            op = opts[src_of(c["day"])]
            c["k0"], c["k1"] = strikes(c, op)
            need_days.add(c["day"])
            if c["k0"] is not None:
                need_keys.update(oi_keys(c, c["k0"]))
        iv, oi = chain_pass(u, need_days, need_keys)
        ivcheck[u] = _iv_check(u, iv)
        print(u, "chain", len(iv), len(oi), ivcheck[u], flush=True)
        for c in cu:
            d = c["day"]
            dd = date.fromordinal(d)
            op = opts[src_of(d)]
            qty = K29.lot(u, dd)
            ids = dict(day=dd, und=u, side=c["side"], er=c["er"], t=c["t"],
                       signal_time=f"{(555 + c['t']) // 60:02d}:{(555 + c['t']) % 60:02d}",
                       entry_time=f"{(555 + c['er']) // 60:02d}:{(555 + c['er']) % 60:02d}",
                       era="post_sebi" if F.era_of(dd) else "pre_sebi", source=src_of(d), strike=c["k0"],
                       strike_itm1=c["k1"], lots=1, qty=int(qty), expiry_day=bool(op is not None and d in op.expiry))
            if c["k0"] is None:
                dropped.append(dict(ids, reason="no_atm_strike"))
                continue
            P0 = op.path(d, c["side"], c["k0"])
            P1 = op.path(d, c["side"], c["k1"]) if c["k1"] is not None else None
            sq = _sq_row(op, d)
            lab = labels(P0, c["t"], sq, qty, dd, u in BSE)
            if not lab["filled"]:
                dropped.append(dict(ids, reason="no_option_path" if P0 is None else "no_option_minute_at_entry"))
                continue
            lab1 = labels(P1, c["t"], sq, qty, dd, u in BSE, "_itm1")
            feats = row_features(c, ix.get(d), prev.get(d), vix.get(d), vprev.get(d, (np.nan,))[0], iv.get(d),
                                 strad.get(d), P0, lambda a, b, k: oi.get((a, b, k)), c["k0"], expiries, sessions, qty)
            core_f = {k: c[k] for k in ("f_brk_atr", "f_wick", "f_body", "f_breadth5", "f_breadth15")}
            rows.append({**ids, **core_f, **feats, **{k: v for k, v in lab.items() if k != "filled"}, **lab1})
        del opts, iv, oi
    df = pd.DataFrame(rows).sort_values(["day", "er", "und"], kind="mergesort").reset_index(drop=True)
    dr = pd.DataFrame(dropped)
    df.to_parquet(OUT / "r72_base.parquet", index=False)
    dr.to_parquet(OUT / "r72_dropped.parquet", index=False)
    meta = dict(written=datetime.now(timezone.utc).isoformat(), candidates=len(core), kept=len(df), dropped=len(dr),
                iv_vs_saved=ivcheck)
    (OUT / "r72_base_meta.json").write_text(json.dumps(meta, indent=1, default=str))
    print(meta, flush=True)


def _iv_check(und: str, iv: dict) -> dict:
    """Max |difference| of this study's IV grid against R196's (Jul 2024 on) and R198's (2021 - 2023) saved grids."""
    out = {}
    for s in ("old", "new"):
        f = SRC_DIR[s] / f"r72_iv_{und}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        n, mx = 0, 0.0
        for d, a in zip(z["days"], z["s"]):
            b = iv.get(int(d))
            if b is None or src_of(int(d)) != s:
                continue
            ok = np.isfinite(a) | np.isfinite(b)
            both = np.isfinite(a) & np.isfinite(b)
            n += 1
            if (ok & ~both).any():
                mx = float("inf")
            elif both.any():
                mx = max(mx, float(np.max(np.abs(a[both] - b[both]))))
        out[s] = dict(days=n, max_abs_diff=mx)
    return out


def cmd_app():
    """The app's exit (R198 Part 2's fixed-entry pricing: APP on R186's engine, arm R72) at each kept candidate from
    20 Nov 2024, ATM and 1-ITM, at 1x (SLIP1) and 2x (SLIP2). Own process: sets R186's environment before its imports."""
    env = {"IRAALGO_LAKE": str(LAKE_NEW), "IRAALGO_CACHE": str(CACHE / "r186ext_nov" / "cache"), "R51_CLEAN": "1",
           "R176_POST": "1"}
    for k, v in env.items():
        os.environ[k] = v
    sys.path.insert(0, str(HUNT / "r198_app_exits"))
    import r198study as A
    base = pd.read_parquet(OUT / "r72_base.parquet")
    base["day"] = pd.to_datetime(base.day).dt.date
    b = base[base.day >= APP_FROM]
    eng = A.Engine()
    cache = {}
    rows = []
    for r in b.itertuples(index=False):
        if r.und not in cache:
            cache[r.und] = eng.days(r.und)
        D = cache[r.und].get(r.day)
        x = dict(und=r.und, day=r.day, er=int(r.er), side=r.side)
        for sfx, k in (("", r.strike), ("_itm1", r.strike_itm1)):
            if D is None or k is None or not np.isfinite(k):
                x[f"app_cover{sfx}"] = "no_store_day" if D is None else "no_strike"
                continue
            c = dict(er=int(r.er), side=r.side, strike=float(k), fx=-1)
            p1 = eng.price("R72", r.und, D, [c], "APP", A.SLIP1)[0]
            p2 = eng.price("R72", r.und, D, [c], "APP", A.SLIP2)[0]
            if p1 is None:
                x[f"app_cover{sfx}"] = "no_contract_or_fill"
                continue
            x[f"app_cover{sfx}"] = "ok"
            x[f"ref_app_1x{sfx}"] = float(p1["net"])
            x[f"ref_app_2x{sfx}"] = float(p2["net"]) if p2 is not None else float("nan")
            x[f"ref_app_why{sfx}"] = p1["why"]
        rows.append(x)
    df = pd.DataFrame(rows)
    df.to_parquet(OUT / "r72_app.parquet", index=False)
    print("app rows", len(df), df.get("app_cover", pd.Series(dtype=str)).value_counts().to_dict(), flush=True)


def cmd_join():
    base = pd.read_parquet(OUT / "r72_base.parquet")
    base["day"] = pd.to_datetime(base.day).dt.date
    app = pd.read_parquet(OUT / "r72_app.parquet")
    app["day"] = pd.to_datetime(app.day).dt.date
    df = base.merge(app, on=["und", "day", "er", "side"], how="left")
    df["app_cover"] = df.app_cover.fillna("before_20nov2024")
    df["app_cover_itm1"] = df.app_cover_itm1.fillna("before_20nov2024")
    assert len(df) == len(base)
    df.to_parquet(OUT / "r72_dataset.parquet", index=False)
    dr = pd.read_parquet(OUT / "r72_dropped.parquet")
    dr["day"] = pd.to_datetime(dr.day).dt.date
    par = parity(df, dr)
    (OUT / "r72_parity.json").write_text(json.dumps(par, indent=1, default=str))
    write_report(df, dr, json.loads((OUT / "r72_base_meta.json").read_text()), par)
    print("dataset", len(df), OUT / "r72_dataset.parquet", flush=True)


# ------------------------------------------------------------------------------------------------ parity and report
R198_BREAKS = dict(breaks=10031, no_option_strike=3477)        # R198's results/r198.json r72._coverage (2021 - 2023)


def parity(df: pd.DataFrame, dr: pd.DataFrame) -> dict:
    """R196: the Jul 2024 - 13 Nov 2026 raw candidate count and the count with an ATM strike (results/r196_r72.json
    _meta), and every B0 trade's X1 net at 1x (app charges) against this dataset's row of the same candidate. R198: the
    2021 - 2023 break and no-strike counts."""
    allc = pd.concat([df[["day", "und", "er", "side", "strike"]], dr[["day", "und", "er", "side", "strike"]]])
    w = allc[allc.day >= NEW_FROM]
    meta = json.loads((HUNT / "r196_pr19_reproduce" / "r72" / "results" / "r196_r72.json").read_text())["_meta"]
    out = dict(r196_candidates=dict(mine=int(len(w)), r196=int(meta["candidates"])),
               r196_with_option=dict(mine=int(w.strike.notna().sum()), r196=int(meta["candidates_with_option"])))
    b0 = pd.read_parquet(R196_DIR / "r72_trades_B0.parquet")
    b0["day"] = pd.to_datetime(b0.day).dt.date
    b0["er"] = [int(x[:2]) * 60 + int(x[3:]) - 555 for x in b0.time]
    j = b0.merge(df.rename(columns={"und": "index"}), on=["day", "index", "er", "side"], how="left", suffixes=("", "_d"))
    found = j.ref_x1_1x_app.notna()
    dif = (j.net - j.ref_x1_1x_app.round(2)).abs()
    out["r196_b0_x1"] = dict(trades=int(len(b0)), matched=int(found.sum()), strike_equal=int((j.strike == j.strike_d).sum()),
                            max_abs_net_diff=float(dif[found].max()) if found.any() else None,
                            sum_net_r196=round(float(b0.net.sum()), 2),
                            sum_net_mine=round(float(j.ref_x1_1x_app[found].round(2).sum()), 2))
    o = allc[allc.day <= OLD_LAST]
    out["r198_2021_2023"] = dict(mine_breaks=int(len(o)), r198_breaks=R198_BREAKS["breaks"],
                                 mine_no_strike=int(o.strike.isna().sum()), r198_no_strike=R198_BREAKS["no_option_strike"])
    return out


def _tbl(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join([df.index.name or ""] + cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for k, r in df.iterrows():
        lines.append("| " + " | ".join([str(k)] + [str(v) for v in r.values]) + " |")
    return "\n".join(lines)


def write_report(df: pd.DataFrame, dr: pd.DataFrame, meta: dict, par: dict):
    y = df.day.map(lambda d: d.year)
    t1 = pd.crosstab(y.rename("year"), df.und, margins=True, margins_name="all")
    miss = pd.DataFrame({"missing share": [round(float(df[f].isna().mean()), 4) for f in FEATURES]},
                        index=pd.Index(FEATURES, name="feature"))
    dy = dr.day.map(lambda d: d.year)
    t3 = pd.crosstab([dy.rename("year"), dr.und], dr.reason, margins=True, margins_name="all")
    t3.index = [" ".join(str(x) for x in (k if isinstance(k, tuple) else (k,))) for k in t3.index]
    t3.index.name = "year index"
    g = df.groupby(y.rename("year"))
    br = pd.DataFrame({"rows": g.size(), "y = ret30 > 0": g.y.mean().round(4),
                       "ret15 > 0": g.ret15.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "ret60 > 0": g.ret60.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "mean ret30 (Rs)": g.ret30.mean().round(1),
                       "1-ITM rows": g.filled_itm1.sum(), "y_itm1": g.y_itm1.apply(lambda s: round(float(s.dropna().mean()), 4)),
                       "X1 1x > 0": g.ref_x1_1x.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "X4 1x > 0": g.ref_x4_1x.apply(lambda s: round(float((s > 0).mean()), 4)),
                       "app rows": g.ref_app_1x.apply(lambda s: int(s.notna().sum())),
                       "app 1x > 0": g.ref_app_1x.apply(lambda s: round(float((s.dropna() > 0).mean()), 4) if s.notna().any() else "")})
    tr = df.groupby(y.rename("year"))[["ret15_trunc", "ret30_trunc", "ret60_trunc"]].mean().round(4)
    txt = f"""# R199 R72 dataset: data report

Built {meta['written'][:10]} by `r72data.py` (PREREG.md, Amendment A). Dataset: `~/.cache/iraalgo/r199/r72_dataset.parquet`
(outside git), one row per raw R72 candidate with a tradable ATM option minute. Signal source: the index; only the option
is bought. No model was trained and no feature was compared with a label here. Sample sizes are row counts.

- Raw candidates (Aug 2021 - 13 Nov 2026, the four traded indices): {meta['candidates']}; kept {meta['kept']};
  dropped (no tradable option minute, logged in `r72_dropped.parquet`) {meta['dropped']}.
- 1-ITM: built for every kept row where the 1-ITM strike has a fill (`filled_itm1`); the rest are NaN.
- The app's exit (R198 APP on R186's engine) covers 20 Nov 2024 - 13 Nov 2026 only; earlier rows are `app_cover =
  before_20nov2024`, NaN nets.

## Parity

- R196 (Jul 2024 - 13 Nov 2026): raw candidates {par['r196_candidates']['mine']} vs R196's {par['r196_candidates']['r196']};
  with an ATM strike {par['r196_with_option']['mine']} vs {par['r196_with_option']['r196']}.
- R196 B0's walked X1 trades: {par['r196_b0_x1']['trades']}, matched {par['r196_b0_x1']['matched']}, same strike
  {par['r196_b0_x1']['strike_equal']}; largest |net difference| Rs {par['r196_b0_x1']['max_abs_net_diff']}; total Rs
  {par['r196_b0_x1']['sum_net_mine']} vs R196's Rs {par['r196_b0_x1']['sum_net_r196']} (1x, app charges, as R196).
- R198 (2021 - 2023): breaks {par['r198_2021_2023']['mine_breaks']} vs R198's {par['r198_2021_2023']['r198_breaks']}; without
  an ATM strike {par['r198_2021_2023']['mine_no_strike']} vs {par['r198_2021_2023']['r198_no_strike']}.
- ATM IV grid recomputed from the raw files vs the saved R196 / R198 grids (max |diff|, by index): {json.dumps(meta['iv_vs_saved'])}

## Rows per year and index

{_tbl(t1)}

## Share missing per feature (kept rows)

{_tbl(miss)}

## Candidates dropped for having no tradable option minute

{_tbl(t3)}

## Label base rates per year (kept rows)

{_tbl(br)}

Share of rows whose horizon was capped by R29's square-off (15:20; 15:05 on expiry days):

{_tbl(tr)}

## Definitions

- Entry: the ATM strike at the signal minute (R29 `strike_for`), bought at the next minute's open with R29's fill at 2x
  half-spread; dated charges (obuy `Costs("dated")`), 1 lot at the dated lot size.
- ret15 / ret30 / ret60: net (Rs, 1 lot) sold at market at the open of entry + H minutes (R29's time-stop rule: a minute
  with no print moves the exit to the next printed one), no stop or target; capped at the square-off (`_trunc`).
  `_pct` = net / (entry x qty). y = ret30 > 0.
- mfe60 / mae60: (best high / worst low over the 60 minutes from the entry minute - the 2x fill) x qty, gross.
- ref_x1_* / ref_x4_*: R29's X1 / X4 (r29/sim.py) at 1x and 2x, dated charges; ref_x1_1x_app: X1 at 1x with the app's
  charges (R196's number). ref_app_*: R198 APP (the app's V5 exits, R186 engine, R17 fills SLIP1 / SLIP2). Reference only.
- Features (all at the signal bar's close, rows <= t): f_brk_atr, f_wick (R195), f_body (body in the trade's direction /
  range); f_ret5 / 15 / 60 (index return in the trade's direction, same day only); f_day_range, f_dist_high, f_dist_low
  (% of the close); f_gap (trade's direction), f_prev_range; f_breadth5 / 15 (indices of the five with the same-way
  Donchian break in this 5-minute bar / the last three bars of the day); f_vix and f_vix_chg (vs the previous close);
  f_atm_iv (R196's ATM IV at t), f_iv_chg_0920 (vs 09:20); f_str_0920 (R30 / R196); f_fk_park (R196 Liquidity's
  Parkinson RV / ATM IV) and f_fk_semi (R196 R72's directional semi-vol / ATM IV); f_oi_own / opp_chg15 / 30 (OI of the
  ATM and the two nearest strikes of the bought / other type, now vs 15 / 30 minutes ago) and f_pcr3 (put / call OI of
  those three strikes); f_opt_vol5 (the ATM option's volume over the last 5 minutes, in lots); f_minute (entry row,
  minutes after 09:15), f_dte (trading days to the next expiry), f_monthly (that expiry is the month's last), f_weekday,
  f_index, f_side, f_era (0 before 20 Nov 2024, 1 from it).
"""
    (HERE / "r72_report.md").write_text(txt)


if __name__ == "__main__":
    {"h1": cmd_h1, "base": cmd_base, "app": cmd_app, "join": cmd_join}.get(
        (sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
