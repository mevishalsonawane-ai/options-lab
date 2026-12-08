"""R206 Part 1: every raw R52 "Open outside value" signal, Aug 2021 - 13 Nov 2026, with the causal features at 09:20, the
exit-free labels and the reference nets (PREREG.md, Amendment A). No model is trained here.

    python3 -I research/hunt/r206_r52_enhance/r206data.py build     # -> ~/.cache/iraalgo/r206/r52_dataset.parquet etc.
    python3 -I research/hunt/r206_r52_enhance/r206data.py parity    # R52's own results where they overlap (2025 only)

Built the way R199 built R72's dataset (r72data.py, features.py; imported): the index minutes over R198's lake and the
joined lake (one continuous series), R29 option tables by era (seg_a / seg_b / R196), R29's fills at 1x and 2x with dated
charges and the dated lot. Outputs (outside git): the dataset, the option paths of the bought contract (pre-2026 and 2026
in separate files: the search never opens the 2026 file) and the twin pool (every index x side at 09:20 on the days up to
31 Dec 2025, priced with the app's exit). The printed summary shows 2026 only as a row count: no 2026 outcome is shown.

Signal source: the index (the previous session's TPO value area and the 09:20 open); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r206cfg as K  # noqa: E402
import r206sim as S  # noqa: E402

NAN = float("nan")
NUMERIC = ("f_gap_atr", "f_gap_pct", "f_va_width", "f_open_poc_atr", "f_prev_range", "f_prev_trend", "f_prev_pos",
           "f_f5_ret", "f_f5_wick", "f_f5_body", "f_f5_range_atr", "f_f5_beyond_atr", "f_vix", "f_vix_chg", "f_atm_iv",
           "f_straddle", "f_opt_vol5", "f_dte", "f_monthly", "f_weekday", "f_breadth", "f_breadth_opp", "f_era")
FEATURES = NUMERIC + ("f_index", "f_side")


# ------------------------------------------------------------------------------------------------ pure: levels and signal
def levels(prev_day) -> tuple:
    """(POC, VAH, VAL) of one session's (4, 375) O H L C (h37 profile_levels, TPO 30, 0.02% bins, 70%); NaNs if none."""
    import sigs as S37
    a = np.asarray(prev_day, float)
    lev = S37.profile_levels(a[1][None, :], a[2][None, :], a[3][None, :])[0]
    return float(lev[0]), float(lev[1]), float(lev[2])


def first_bar(today, sig_row: int = K.SIG_ROW):
    """The first 5-minute bar (rows 0..4) as OovArm / PassedArms.bars5 build it: open of its first minute with a close,
    max high, min low, close of its last. None when no minute of 09:15-09:19 has a close. Reads rows <= sig_row only."""
    t = np.asarray(today, float)
    rows = [r for r in range(0, sig_row + 1) if np.isfinite(t[3, r])]
    if not rows:
        return None
    return (float(t[0, rows[0]]), float(np.nanmax(t[1, rows])), float(np.nanmin(t[2, rows])), float(t[3, rows[-1]]))


def day_open(today) -> float:
    o = np.asarray(today, float)[0]
    f = np.flatnonzero(np.isfinite(o))
    return float(o[f[0]]) if len(f) else NAN


def signal(today, lev) -> int:
    """OovArm.signal: +1 call / -1 put / 0. Reads today's rows 0..4 only (the first open is the first minute's)."""
    poc, vah, val = lev
    if not np.isfinite(poc):
        return 0
    b = first_bar(today)
    op = day_open(np.asarray(today, float)[:, :K.SIG_ROW + 1])
    if b is None or not np.isfinite(op):
        return 0
    c = b[3]
    if op > vah and c > vah:
        return 1
    if op < val and c < val:
        return -1
    return 0


def itm_strike(spot: float, und: str, side: int) -> float:
    """PassedArms.itmStrike(money = 1): OrbRules.atmStrike (half up) minus side x step."""
    st = K.STEP[und]
    return float(np.floor(spot / st + 0.5) * st - side * st)


def atm_strike(spot: float, und: str) -> float:
    st = K.STEP[und]
    return float(np.floor(spot / st + 0.5) * st)


def spot_0919(today) -> float:
    """The index close at or before 09:19 (DayBars.closeAtOrBefore(4))."""
    c = np.asarray(today, float)[3, :K.SIG_ROW + 1]
    f = np.flatnonzero(np.isfinite(c))
    return float(c[f[-1]]) if len(f) else NAN


# ------------------------------------------------------------------------------------------------ pure: features
def _lv(a, t=K.SIG_ROW, positive=True) -> float:
    import features as F
    return F.last_valid(a, t, t, positive) if a is not None else NAN


def row_features(today, prev, atr14, lev, side, vix_today, vix_prev, iv_today, atm_c, atm_p, P1, qty, breadth,
                 breadth_opp, dte, monthly, d: date) -> dict:
    """The causal features of one signal (Amendment A). today: (4, 375) index O H L C; prev: the previous session's
    (open, high, low, close); every array of today is read at rows <= 4 only."""
    import features as F
    import r195rules as RR
    t = np.asarray(today, float)
    t4 = t[:, :K.SIG_ROW + 1]
    poc, vah, val = lev
    po, ph, pl, pc = prev
    op = day_open(t4)
    b = first_bar(t4)
    s = int(side)
    edge = vah if s > 0 else val
    f = {}
    ok_atr = np.isfinite(atr14) and atr14 > 0
    f["f_gap_atr"] = s * (op - edge) / atr14 if ok_atr else NAN
    f["f_gap_pct"] = F.gap_dir(op, pc, s)
    f["f_va_width"] = (vah - val) / pc if np.isfinite(pc) and pc > 0 else NAN
    f["f_open_poc_atr"] = s * (op - poc) / atr14 if ok_atr else NAN
    f["f_prev_range"] = F.prev_range(ph, pl, pc)
    f["f_prev_trend"] = s * (pc / po - 1.0) if np.isfinite(po) and po > 0 and np.isfinite(pc) else NAN
    rng = ph - pl
    pos = (pc - pl) / rng if np.isfinite(rng) and rng > 0 else NAN
    f["f_prev_pos"] = (pos if s > 0 else 1.0 - pos) if np.isfinite(pos) else NAN
    if b is not None:
        bo, bh, bl, bc = b
        f["f_f5_ret"] = s * (bc / op - 1.0) if op > 0 else NAN
        f["f_f5_wick"] = RR.opposing_wick(bo, bh, bl, bc, s)
        f["f_f5_body"] = F.body_share(bo, bh, bl, bc, s)
        f["f_f5_range_atr"] = (bh - bl) / atr14 if ok_atr else NAN
        f["f_f5_beyond_atr"] = s * (bc - edge) / atr14 if ok_atr else NAN
    else:
        f.update(f_f5_ret=NAN, f_f5_wick=NAN, f_f5_body=NAN, f_f5_range_atr=NAN, f_f5_beyond_atr=NAN)
    vx = _lv(vix_today)
    f["f_vix"] = vx
    f["f_vix_chg"] = F.pct_change(vx, vix_prev)
    f["f_atm_iv"] = _lv(iv_today)
    spot = spot_0919(t4)
    cc = _lv(atm_c[3]) if atm_c is not None else NAN
    pp = _lv(atm_p[3]) if atm_p is not None else NAN
    f["f_straddle"] = (cc + pp) / spot if np.isfinite(cc) and np.isfinite(pp) and spot > 0 else NAN
    f["f_opt_vol5"] = F.vol_sum(P1[4], K.SIG_ROW, 5) / qty if P1 is not None and qty > 0 else NAN
    f["f_dte"] = dte
    f["f_monthly"] = monthly
    f["f_weekday"] = float(d.weekday())
    f["f_breadth"] = float(breadth)
    f["f_breadth_opp"] = float(breadth_opp)
    f["f_era"] = float(F.era_of(d))
    return f


# ------------------------------------------------------------------------------------------------ pure: labels
def labels(P, qty, d: date, bse: bool) -> dict:
    """Exit-free labels at 2x from the fill minute on (the fill row ef = first open in 09:20 - 09:22). The entry's spread
    reads the volume of the 5 minutes before ef (known at the fill)."""
    out = {}
    E_, real_e, ef, tks = S.entry_fill(P, K.ENTRY_ROW, K.SQ_ROW, float(qty), 2.0)
    if ef < 0:
        return dict(filled=False)
    out["filled"] = True
    out["fill_row"] = int(ef)
    dn = S.dn_of([d])
    b = np.array([bse])
    q = np.array([float(qty)])
    for H in (15, 30, 60):
        x = S.hold_exit(P, ef, ef + H, float(qty), 2.0)
        out[f"ret{H}"] = float(S.net([real_e], [x], q, dn, b)[0])
    x = S.hold_exit(P, ef, K.ROW_1515, float(qty), 2.0)
    out["ret_1515"] = float(S.net([real_e], [x], q, dn, b)[0])
    hi, lo = P[1], P[2]
    for tag, end in (("60", min(ef + 60, K.N)), ("_close", K.N)):
        hh, ll = hi[ef:end], lo[ef:end]
        out[f"mfe{tag}"] = float((np.nanmax(hh) - real_e) * qty) if np.isfinite(hh).any() else NAN
        out[f"mae{tag}"] = float((np.nanmin(ll) - real_e) * qty) if np.isfinite(ll).any() else NAN
    up, dn_ = E_ * 1.20, E_ * 0.85
    yb = 0
    for m in range(ef, min(ef + 60, K.N)):
        if np.isfinite(lo[m]) and lo[m] <= dn_:
            break
        if np.isfinite(hi[m]) and hi[m] >= up:
            yb = 1
            break
    out["y_bar"] = yb
    return out


REF_SPECS = {
    "app": S.exit_spec(),
    "t500": S.exit_spec(tgt_rs=500.0),
    "t1000": S.exit_spec(tgt_rs=1000.0),
    "t1500": S.exit_spec(tgt_rs=1500.0),
}


def references(P, qty, d: date, bse: bool) -> dict:
    """Reference nets (never for fitting): the app's exit and R106's targets (this engine), R29's X1 / X4 (R29 simulate,
    signal row 09:19, square-off 15:10), at 1x and 2x."""
    import sim as S29
    out = {}
    one = P[None]
    for name, spec in REF_SPECS.items():
        for tk, tag in ((1.0, "1x"), (2.0, "2x")):
            r = S.price(one, [qty], [d], [bse], spec, tk)
            out[f"ref_{name}_{tag}"] = float(r["net"][0])
            if name == "app":
                out[f"app_why_{tag}"] = S.REASONS[int(r["why"][0])]
                out[f"app_real_e_{tag}"] = float(r["real_e"][0])
                out[f"app_real_x_{tag}"] = float(r["real_x"][0])
    q = np.array([float(qty)])
    dn = S.dn_of([d])
    b = np.array([bse])
    for name in ("X1", "X4"):
        a = S29.EXITS[name]
        for mult, tag in ((1.0, "1x"), (2.0, "2x")):
            en, ex, _, _, _ = S29.simulate(P, K.SIG_ROW, K.SQ_ROW, a[0], a[1], a[2], a[3], a[4], a[5], a[6], float(qty), mult)
            out[f"ref_{name.lower()}_{tag}"] = float(S.net([en], [ex], q, dn, b)[0]) if np.isfinite(en) else NAN
    return out


# ------------------------------------------------------------------------------------------------ inputs
def _r29():
    import r29cfg as K29
    import r29data as D29
    return K29, D29


def load_tables(und: str) -> dict:
    K29, D29 = _r29()
    out = {}
    for era, d in K.ERA_DIRS.items():
        K29.OUT = d / "r29"
        out[era] = D29.load_options(und)
    return out


def load_iv(und: str) -> dict:
    out = {}
    for era, d in K.ERA_DIRS.items():
        f = d / f"liq_iv_{und}.npz"
        if not f.exists():
            continue
        z = np.load(f)
        for dd, a in zip(z["days"], z["s"]):
            if K.era_of(date.fromordinal(int(dd))) == era:
                out[int(dd)] = a
    return out


def index_days(und: str):
    """{day ordinal: (4, 375)} and the sorted sessions, over R198's lake + the joined lake (R199's reader)."""
    import r72data as RD
    arr, _, days = RD.day_arrays(RD.index_minutes_all(und))
    return arr, [int(x) for x in days]


def atr14(arr: dict, days: list) -> dict:
    """Mean true range of the 14 sessions before each day (NaN with fewer)."""
    tr = []
    for k, d in enumerate(days):
        a = arr[d]
        h, l = np.nanmax(a[1]), np.nanmin(a[2])
        pc = RDlast(arr[days[k - 1]]) if k else NAN
        tr.append(max(h - l, abs(h - pc), abs(l - pc)) if np.isfinite(pc) else h - l)
    tr = np.array(tr, float)
    out = {}
    for k, d in enumerate(days):
        out[d] = float(tr[k - 14:k].mean()) if k >= 14 else NAN
    return out


def RDlast(a) -> float:
    c = np.asarray(a, float)[3]
    f = np.flatnonzero(np.isfinite(c))
    return float(c[f[-1]]) if len(f) else NAN


def prev_ohlc(a) -> tuple:
    o = np.asarray(a, float)
    return (day_open(o), float(np.nanmax(o[1])), float(np.nanmin(o[2])), RDlast(o))


# ------------------------------------------------------------------------------------------------ build
def cmd_build():
    import features as F
    import r29cfg as K29
    K.OUT.mkdir(parents=True, exist_ok=True)
    idx = {u: index_days(u) for u in K.UNDS}
    varr, vdays = index_days("INDIAVIX")
    vdays_a = np.array(vdays, dtype=np.int64)
    print("index sessions", {u: len(v[1]) for u, v in idx.items()}, "vix", len(vdays), flush=True)
    # 1. raw signals (every index, every session with a previous session)
    sigs = []
    lev_of = {}
    for u in K.UNDS:
        arr, days = idx[u]
        for k in range(1, len(days)):
            d = days[k]
            dd = date.fromordinal(d)
            if dd < K.FIRST or dd > K.LAST:
                continue
            lev = levels(arr[days[k - 1]])
            lev_of[(u, d)] = lev
            s = signal(arr[d], lev)
            if s:
                sigs.append((u, d, s))
    print("raw signals", len(sigs), flush=True)
    same = {}
    for u, d, s in sigs:
        same.setdefault((d, s), 0)
        same[(d, s)] += 1
    rows, drops, paths, pool = [], [], {}, []
    rid = 0
    for u in K.UNDS:
        arr, days = idx[u]
        pos = {d: k for k, d in enumerate(days)}
        atr = atr14(arr, days)
        tabs = load_tables(u)
        iv = load_iv(u)
        expiries = np.array(sorted({x for era, op in tabs.items() if op is not None for x in op.expiry
                                    if K.era_of(date.fromordinal(int(x))) == era}), dtype=np.int64)
        sessions = np.array(days, dtype=np.int64)
        bse = u in K.BSE
        mine = [(d, s) for uu, d, s in sigs if uu == u]
        for d, s in mine:
            dd = date.fromordinal(d)
            era = K.era_of(dd)
            op = tabs[era]
            today = arr[d]
            spot = spot_0919(today)
            k1 = itm_strike(spot, u, s)
            k0 = atm_strike(spot, u)
            qty = int(K29.lot(u, dd))
            typ = "C" if s > 0 else "P"
            ids = dict(row_id=rid, day=dd, und=u, side=typ, s=int(s), era=era, strike=k1, strike_atm=k0, spot=spot,
                       qty=qty, expiry_day=bool(op is not None and d in op.expiry), poc=lev_of[(u, d)][0],
                       vah=lev_of[(u, d)][1], val=lev_of[(u, d)][2])
            rid += 1
            P1 = op.path(d, typ, k1) if op is not None else None
            if P1 is None:
                drops.append(dict(ids, reason="no_table" if op is None else "no_contract_rows"))
                continue
            lab = labels(P1, qty, dd, bse)
            if not lab["filled"]:
                drops.append(dict(ids, reason="no_fill_0920_0922"))
                continue
            prev = prev_ohlc(arr[days[pos[d] - 1]])
            vk = int(np.searchsorted(vdays_a, d, side="left"))
            vprev = RDlast(varr[int(vdays_a[vk - 1])]) if vk > 0 else NAN
            nexp = F.next_expiry(d, expiries)
            feats = row_features(today, prev, atr[d], lev_of[(u, d)], s, varr[d][3] if d in varr else None, vprev,
                                 iv.get(d), op.path(d, "C", k0), op.path(d, "P", k0), P1, qty, same[(d, s)],
                                 same.get((d, -s), 0), F.dte_trading(d, expiries, sessions),
                                 F.is_monthly_expiry(nexp, expiries), dd)
            feats["f_index"], feats["f_side"] = u, typ
            ref = references(P1, qty, dd, bse)
            rows.append({**ids, **feats, **{k: v for k, v in lab.items() if k != "filled"}, **ref})
            paths[ids["row_id"]] = P1.astype(np.float32)
        # 2. twin pool: every index x side at 09:20 on each session up to 31 Dec 2025 (not its expiry day)
        sig_days = sorted({d for _, d, _ in sigs if date.fromordinal(d) < K.HOLDOUT_FROM})
        for d in sig_days:
            if d not in arr:
                continue
            dd = date.fromordinal(d)
            op = tabs[K.era_of(dd)]
            if op is None or d in op.expiry or (u, d) not in lev_of:
                continue
            spot = spot_0919(arr[d])
            if not np.isfinite(spot):
                continue
            qty = int(K29.lot(u, dd))
            for s in (1, -1):
                typ = "C" if s > 0 else "P"
                P = op.path(d, typ, itm_strike(spot, u, s))
                if P is None:
                    continue
                x = {"day": dd, "und": u, "side": typ}
                for tk, tag in ((1.0, "1x"), (2.0, "2x")):
                    x[f"net_{tag}"] = float(S.price(P[None], [qty], [dd], [bse], S.exit_spec(), tk)["net"][0])
                if np.isfinite(x["net_2x"]):
                    pool.append(x)
        print(u, "rows", sum(r["und"] == u for r in rows), "drops", sum(r["und"] == u for r in drops), flush=True)
        del tabs
    df = pd.DataFrame(rows).sort_values(["day", "und"], kind="mergesort").reset_index(drop=True)
    dr = pd.DataFrame(drops)
    df.to_parquet(K.DATASET, index=False)
    dr.to_parquet(K.OUT / "r52_dropped.parquet", index=False)
    pd.DataFrame(pool).to_parquet(K.POOL, index=False)
    pre = df[[d < K.HOLDOUT_FROM for d in df.day]]
    hol = df[[d >= K.HOLDOUT_FROM for d in df.day]]
    for f, sub in ((K.PATHS, pre), (K.PATHS_HOLDOUT, hol)):
        ids = sub.row_id.values.astype(np.int64)
        np.savez_compressed(f, row_id=ids, P=np.stack([paths[int(i)] for i in ids]) if len(ids) else np.zeros((0, 5, K.N)))
    meta = dict(written=datetime.now(timezone.utc).isoformat(), raw_signals=len(sigs), kept=len(df), dropped=len(dr),
                kept_before_2026=len(pre), kept_2026_count_only=len(hol), pool=len(pool),
                drop_reasons=dr.reason.value_counts().to_dict() if len(dr) else {})
    (K.OUT / "r52_meta.json").write_text(json.dumps(meta, indent=1, default=str))
    print(json.dumps(meta, indent=1, default=str), flush=True)


# ------------------------------------------------------------------------------------------------ parity (2025 only)
R52_G17_FOLDS = {"2025Q2": 18973.49, "2025Q3": 76109.20, "2025Q4": 36924.59}     # results/design.json H37-10 g17 by_fold
R52_ORIG_FOLDS = {"2025Q2": -11512.04, "2025Q3": -13403.17, "2025Q4": 4868.23}   # wf_orig test nets (P15_10)


def parity() -> dict:
    """R52's own results where they overlap this dataset before 2026: the g17 rule (1-ITM, out after 60 minutes, no stop)
    and the original P15_10 (premium points: -10 stop, +15 target) by quarter of 2025 at 1x, dated charges; and the signal
    count of h37's own `mp_signals` (fam_h25h37.h37_mp's call) against this dataset's raw signals, 20 Nov 2024 - 2025."""
    import sigs as S37
    df, P = K.load(with_paths=True)
    out = {}
    keep = (~df.expiry_day.values) & np.array([d >= date(2025, 4, 1) for d in df.day])
    sub, Ps = df[keep].reset_index(drop=True), P[keep]
    q = np.array([f"{d.year}Q{(d.month - 1) // 3 + 1}" for d in sub.day])
    bse = sub.und.isin(list(K.BSE)).values
    g17 = S.price(Ps, sub.qty.values, sub.day.values, bse, S.exit_spec(stop_f=-1.0, steps="NONE", np_m=0), 1.0)
    # P15_10: points on the premium (r52 h37_exit: stop_pts 10, tgt_pts 15; square-off 15:10)
    n = len(sub)
    orig_net = np.full(n, np.nan)
    for i in range(n):
        E_, re_, ef, _ = S.entry_fill(Ps[i], K.ENTRY_ROW, K.SQ_ROW, float(sub.qty[i]), 1.0)
        if ef < 0:
            continue
        r = S.simulate(Ps[i], K.ENTRY_ROW, K.SQ_ROW, -1.0, E_ - 10.0, -1.0, E_ + 15.0, S.NOSTEPS, 0.0, 0.0, 1.0, -1.0, 0.0,
                       0, 0, 0.0, float(sub.qty[i]), 1.0)
        orig_net[i] = S.net([r[1]], [r[2]], [sub.qty[i]], S.dn_of([sub.day[i]]), [bse[i]])[0]
    for name, ref, v in (("g17_T60", R52_G17_FOLDS, g17["net"]), ("orig_P15_10", R52_ORIG_FOLDS, orig_net)):
        out[name] = {k: dict(r52=ref[k], mine=round(float(np.nansum(v[q == k])), 2), trades=int(np.isfinite(v[q == k]).sum()))
                     for k in ref}
    # signal parity with h37's mp_signals (first 5-minute bar of the day, whatever its time) from 20 Nov 2024
    cnt = dict(mine=0, h37=0, both=0)
    for u in K.UNDS:
        arr, days = index_days(u)
        days = [d for d in days if date.fromordinal(d) < K.HOLDOUT_FROM]
        M = {k: np.stack([arr[d][j] for d in days]) for j, k in enumerate("ohlc")}
        lev = S37.profile_levels(M["h"], M["l"], M["c"])
        levp = np.vstack([np.full((1, 3), np.nan), lev[:-1]])
        B = S37.bars(M, 5)
        s = S37.mp_signals(B, M["o"], M["h"], M["l"], levp)["MP_OOV"]
        h37 = {(days[B["dpos"][i]], int(s[i])) for i in np.nonzero(s)[0]}
        h37 = {x for x in h37 if date.fromordinal(x[0]) >= date(2024, 11, 20)}
        mine = {(d.toordinal(), int(ss)) for d, ss, uu in zip(df.day, df.s, df.und) if uu == u and d >= date(2024, 11, 20)}
        dr = pd.read_parquet(K.OUT / "r52_dropped.parquet")
        dr["day"] = pd.to_datetime(dr.day).dt.date
        mine |= {(d.toordinal(), int(ss)) for d, ss, uu in zip(dr.day, dr.s, dr.und)
                 if uu == u and date(2024, 11, 20) <= d < K.HOLDOUT_FROM}
        cnt["mine"] += len(mine)
        cnt["h37"] += len(h37)
        cnt["both"] += len(mine & h37)
    out["signals_20nov2024_2025"] = cnt
    (K.RESULTS / "parity.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    K.RESULTS.mkdir(parents=True, exist_ok=True)
    {"build": cmd_build, "parity": parity}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
