"""R213 Y (1 Dec 2026): the app-exact re-pricing of Liquidity K75 (C row C-K75-FK-SLR-1lot-rw), Boss's exception of 1 Dec ("Highest
win rate, 1 lot use this"), as the phone will run it. A measurement for the app build, not a new search: no choice is made from it.

    OMP_NUM_THREADS=1 python3 Y/r213y.py <options-lab checkout>      # -> Y/results.json (beside this file)

The row as C scored it: per block, the gate fk_semi30 >= the block's own training threshold (G's `threshold`, T1 0.9720 / T2 0.8414 /
T3 0.8128), L's skip L_skip_lr_r15_app with the block's own model and cut, E's exit `E3|lock 750/250 tgt none stop none time 30|1ITM|noix`,
1 lot, re-walked (gates and skips before Liquidity's walk). The app has ONE threshold, model and cut - T3's, frozen - on every day.

Rows here (all re-walked, 1 lot, the primary 2x = R186's SLIP2 with the levels at SLIP2; 1x beside):
  C        C's own row, reproduced (asserted: 591 trades, 74.62%, Rs 1,96,136).
  F        frozen: T3's gate threshold, T3's model and T3's cut on every block (T1 / T2 are then in-sample for the gate and the skip:
           T3's training rows run to 23 Jun 2026).
  A        F with the inputs as the phone computes them: the seven cross-index / cross-arm inputs (breadth5, breadth15, liq_prior_same,
           liq_prior_opp, r72_same30, r72_opp30, other_book_same_side) median-filled (the phone does not read the other indices'
           signals); the ATM IV as the phone solves it (Black-76, forward = the index close at the minute, r = 0, years = calendar time to
           15:30 on the expiry day / 365; the mean of the ATM call's and put's that solve) in place of the data vendor's IV, which moves
           fk_semi30 (the gate and the input), fk_park30, atm_iv and atm_iv_chg; the 09:20 straddle and IV only when the 09:20 ATM strike
           is one of the three strikes the phone reads (the signal's ATM and one either side), else missing.
  A-STOP   A with the app's -80% disaster stop resting from the entry (stop_f 0.80 in E's engine).
  F-STOP   F with the disaster stop.

Signal source: the index (Liquidity 15+5's sweep / reclaim); options data (IV, OI, volume) only as context around it; only the option is
bought; the lock and stop are on the option premium. Plain-English notes.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/user/options-lab").resolve()
STUDY = ROOT / "research" / "hunt" / "r213_liq_enhance"
for p in (STUDY / "C", STUDY / "L", STUDY / "G", ROOT / "research" / "hunt" / "r199_ml_signals" / "data"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

LAKE = Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser()
GATE_ID = "Q:fk_semi30:ge:q50"
GATE_T3 = 0.8127798311860422
CUT_T3 = 0.37124351891599044
CROSS = ("breadth5", "breadth15", "liq_prior_same", "liq_prior_opp", "r72_same30", "r72_opp30", "other_book_same_side")
STEP = {"BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "NIFTY": 50.0, "SENSEX": 100.0}
OPEN_M = 9 * 60 + 15
R_STOP = 1


# ------------------------------------------------------------------------------------------------ the phone's IV (pure)
def _ncdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def b76(f: float, k: float, t: float, s: float, call: bool) -> float:
    v = s * math.sqrt(t)
    d1 = (math.log(f / k) + 0.5 * v * v) / v
    d2 = d1 - v
    return f * _ncdf(d1) - k * _ncdf(d2) if call else k * _ncdf(-d2) - f * _ncdf(-d1)


def iv_pct(px: float, f: float, k: float, years: float, call: bool) -> float:
    """Black-76 IV in percent (r = 0) by bisection on [1e-4, 5]; NaN with no time value, no time or no price."""
    if not all(np.isfinite(x) for x in (px, f, k, years)) or px <= 0 or f <= 0 or k <= 0 or years <= 0:
        return float("nan")
    intr = max(f - k, 0.0) if call else max(k - f, 0.0)
    if px <= intr + 1e-9:
        return float("nan")
    lo, hi = 1e-4, 5.0
    if b76(f, k, years, hi, call) < px:
        return float("nan")
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if b76(f, k, years, mid, call) < px:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    return 0.5 * (lo + hi) * 100.0


def years_to(day: date, row: int, expiry: date) -> float:
    """Calendar years from the close of minute `row` to 15:30 on the expiry day."""
    now = datetime.combine(day, datetime.min.time()) + timedelta(minutes=OPEN_M + row + 1)
    end = datetime.combine(expiry, datetime.min.time()) + timedelta(hours=15, minutes=30)
    return (end - now).total_seconds() / (365.0 * 86400.0)


def vol_ratio(rv: float, iv: float) -> float:
    """R199's vol_ratio: RV / max(1, IV); NaN when either is unknown, RV < 0 or IV <= 0."""
    if not (np.isfinite(rv) and np.isfinite(iv)) or rv < 0 or iv <= 0:
        return float("nan")
    return float(rv / max(1.0, iv))


# ------------------------------------------------------------------------------------------------ data
def lake_minutes(und: str, years) -> tuple:
    """{day: (o, h, l, c) 375-row arrays} of the index; {day: {(side, strike): (close, iv, spot) arrays, "atm": the vendor's ATM strike
    per minute}} of the WEEK option file's strikes within 3 steps of the money; the sorted sessions."""
    idx, opt = {}, {}
    for y in years:
        p = LAKE / f"index_1m_{und}_{y}.parquet"
        if p.exists():
            d = pd.read_parquet(p, columns=["ts", "open", "high", "low", "close"])
            ts = pd.to_datetime(d.ts).dt.tz_localize(None)
            d["day"], d["m"] = ts.dt.date, ts.dt.hour * 60 + ts.dt.minute - OPEN_M
            d = d[(d.m >= 0) & (d.m < 375)].drop_duplicates(["day", "m"])
            for dd, g in d.groupby("day"):
                a = np.full((4, 375), np.nan)
                a[:, g.m.values] = g[["open", "high", "low", "close"]].to_numpy(float).T
                idx[dd] = a
        q = LAKE / f"opt_{und}_WEEK_{y}.parquet"
        if q.exists():
            o = pd.read_parquet(q, columns=["ts", "offset", "side", "strike", "spot", "close", "iv"])
            o = o[o.offset.abs() <= 3]
            ts = pd.to_datetime(o.ts).dt.tz_localize(None)
            o["day"], o["m"] = ts.dt.date, ts.dt.hour * 60 + ts.dt.minute - OPEN_M
            o["s"] = o.side.astype(str).str[0].str.upper()
            o = o[(o.m >= 0) & (o.m < 375)].drop_duplicates(["day", "m", "s", "strike"])
            for dd, g in o.groupby("day"):
                dm = {}
                for (s, k), h in g.groupby(["s", "strike"]):
                    a = np.full((3, 375), np.nan)
                    a[:, h.m.values] = h[["close", "iv", "spot"]].to_numpy(float).T
                    dm[(s, float(k))] = a
                atm = g[g.offset == 0].drop_duplicates(["m"])
                av = np.full(375, np.nan)
                av[atm.m.values] = atm.strike.to_numpy(float)
                dm["atm"] = av
                opt[dd] = dm
    return idx, opt, sorted(idx)


def phone_iv_inputs(raw: pd.DataFrame) -> pd.DataFrame:
    """Per raw row of the app's three indices from 20 Nov 2024: the research's own semi / Parkinson RV (from the index minutes), the
    vendor's exact ATM IV at t (the research's), and the phone's IV at t (and back 3 rows, at the ATM within one step) and at row 5,
    with whether the 09:20 ATM strike is among the three strikes the phone reads."""
    import liqfeatures as LF
    out = []
    for und in ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"):
        g = raw[(raw.und == und) & (raw.day >= date(2024, 11, 20))]
        idx, opt, sess = lake_minutes(und, (2024, 2025, 2026))
        step = STEP[und]
        for i, r in g.iterrows():
            d, t, side = r.day, int(r.t), (1 if r.side == "C" else -1)
            a = idx.get(d)
            rec = dict(ri=i, semi=np.nan, park=np.nan, ivv=np.nan, ivp_t=np.nan, ivp_l=np.nan, ivp_5=np.nan, row5_ok=False)
            if a is not None:
                rec["semi"] = LF.semi_vol_pct(a[3][:t + 1], side)
                rec["park"] = LF.parkinson_rv_pct(a[1], a[2], t)
            om = opt.get(d)
            dte = r.dte
            if om is not None and np.isfinite(dte) and d in sess and a is not None:
                si = sess.index(d)
                if si + int(dte) < len(sess):
                    ex = sess[si + int(dte)]
                    k0 = om["atm"][t]

                    def phone_at(row, k):
                        if not np.isfinite(k):
                            return np.nan
                        spot = a[3][row]
                        vals = []
                        for s_ in ("C", "P"):
                            m = om.get((s_, float(k)))
                            if m is None or not np.isfinite(m[0][row]):
                                continue
                            v = iv_pct(float(m[0][row]), float(spot), float(k), years_to(d, row, ex), s_ == "C")
                            if np.isfinite(v):
                                vals.append(v)
                        return float(np.mean(vals)) if vals else np.nan

                    def vend_at(row):
                        k = om["atm"][row]
                        if not np.isfinite(k):
                            return np.nan
                        vals = [om[(s_, float(k))][1][row] for s_ in ("C", "P") if (s_, float(k)) in om]
                        vals = [v for v in vals if np.isfinite(v) and v > 0]
                        return float(np.mean(vals)) if vals else np.nan

                    rec["ivv"] = vend_at(t)
                    rec["ivp_t"] = phone_at(t, k0)
                    lv = np.nan
                    for j in range(t, max(t - 3, 0) - 1, -1):
                        kj = om["atm"][j]
                        if np.isfinite(kj) and np.isfinite(k0) and abs(kj - k0) <= step + 1e-9:
                            v = phone_at(j, kj)
                            if np.isfinite(v) and v > 0:
                                lv = v
                                break
                    rec["ivp_l"] = lv
                    k5 = om["atm"][5] if t >= 5 else np.nan
                    rec["row5_ok"] = bool(np.isfinite(k5) and np.isfinite(k0) and abs(k5 - k0) <= step + 1e-9)
                    rec["ivp_5"] = phone_at(5, k5) if rec["row5_ok"] else np.nan
            out.append(rec)
    return pd.DataFrame(out).set_index("ri")


# ------------------------------------------------------------------------------------------------ rows
def block_rows(C, W, lots, nets, extra=None) -> dict:
    r = C.score(W.u, lots, nets, False, None, with_p=True)
    keep = ["trades", "win", "net", "net_1x", "max_dd", "base_max_dd", "payoff", "be_win", "pf", "p", "base_net", "new_trades",
            "dropped_base"]
    out = {k: r[k] for k in keep}
    for b in C.BN:
        out[b] = dict(trades=r[f"{b}_trades"], win=r[f"{b}_win"], net=r[f"{b}_net"], net_1x=r[f"{b}_net_1x"],
                      base_win=r[f"{b}_base_win"], base_net=r[f"{b}_base_net"], g65=r[f"{b}_g65"])
    if extra:
        out.update(extra)
    return out


def main():
    import r213cfam as C
    import r213csearch as CS
    K75 = C.EXITS["K75"]
    W = CS.World()
    u = W.u
    L = W.L
    LS = L.LS
    ex = W.exit_per_block("K75")
    assert all(v == K75 for v in ex.values())
    res = {}

    # C: C's own row
    lots, nets, size, xr, _ = W.row("K75", "FK", "SLR", None, True)
    res["C"] = block_rows(C, W, lots, nets)
    assert res["C"]["trades"] == 591 and res["C"]["net"] == 196136 and abs(res["C"]["win"] - 0.7462) < 1e-4, res["C"]

    # F: frozen T3 gate, model and cut on every block
    gdef = C.gate_def(GATE_ID)
    thr3 = C.gate_thr(u, GATE_ID, "T3")
    assert abs(thr3 - GATE_T3) < 1e-15, thr3
    per = L.per("SLR")
    assert abs(per["T3"]["cut"] - CUT_T3) < 1e-15, per["T3"]["cut"]
    gate_f = C._gs().keep(gdef, u.feat, thr3)
    s3 = L.cand_scores("SLR", "T3")
    skip_f = LS.lots_for("skip", s3, CUT_T3) > 0
    elig_f = gate_f & skip_f
    take_f = W.take(ex, True, elig_f)
    res["F"] = block_rows(C, W, take_f.astype(float), W.nets(ex))

    # A: the phone's inputs
    raw = LS.load_raw()
    X = LS.design(raw)
    names = LS.FEATS + [f"idx_{x}" for x in LS.INDICES] + ["side"]
    st = L.fits["app|r15|T3"]
    ylab = LS.raw_labels(raw)
    tr = L.tr
    idx_tr = LS.train_rows(raw, tr, ylab, "app", "r15", st["cut"])
    y = LS.label_for(raw, tr, ylab, "app", "r15", idx_tr)
    from sklearn.linear_model import LogisticRegression
    sc = LS.NN.Scaler().fit(X[idx_tr])
    lr = LogisticRegression(C=0.05, max_iter=2000).fit(sc.transform(X[idx_tr]), y)
    ri = L.lc["cand_ri"]
    ok = ri >= 0
    ref = lr.predict_proba(sc.transform(X[ri[ok]]))[:, 1]
    # the refit is L's T3 model: on the candidates' raw rows its scores equal C's (L's stored scores on the app's trades, the refit's elsewhere)
    fin = np.isfinite(s3[ok])
    par_model = float(np.max(np.abs(ref[fin] - s3[ok][fin])))
    ph = phone_iv_inputs(raw)
    Xa = X.copy()
    for c in CROSS:
        Xa[:, names.index(c)] = np.nan
    j = names.index
    semi_chk, fk_app = [], np.full(len(raw), np.nan)
    for rr, p in ph.iterrows():
        fk_r = raw.at[rr, "fk_semi30"]
        if np.isfinite(fk_r):
            semi_chk.append(abs(vol_ratio(p.semi, p.ivv) - fk_r))
        fa = vol_ratio(p.semi, p.ivp_t)
        fk_app[rr] = fa
        Xa[rr, j("fk_semi30")] = fa
        Xa[rr, j("fk_park30")] = vol_ratio(p.park, p.ivp_t)
        Xa[rr, j("atm_iv")] = p.ivp_l
        Xa[rr, j("atm_iv_chg")] = p.ivp_l - p.ivp_5 if np.isfinite(p.ivp_l) and np.isfinite(p.ivp_5) else np.nan
        if not p.row5_ok:
            Xa[rr, j("strad_vs_0920")] = np.nan
    s_app = np.full(len(ri), np.nan)
    s_app[ok] = lr.predict_proba(sc.transform(Xa[ri[ok]]))[:, 1]
    skip_a = LS.lots_for("skip", s_app, CUT_T3) > 0
    feat_a = u.feat.copy()
    fk_c = np.where(ok, fk_app[np.maximum(ri, 0)], np.nan)
    # a candidate the phone scores from a raw row takes the phone's fk; any other keeps C's gate feature (G's join)
    feat_a["fk_semi30"] = np.where(ok, fk_c, feat_a["fk_semi30"].to_numpy(float))
    gate_a = C._gs().keep(gdef, feat_a, thr3)
    elig_a = gate_a & skip_a
    take_a = W.take(ex, True, elig_a)
    m = u.sc
    fk_r_all = u.feat["fk_semi30"].to_numpy(float)
    agree = dict(gate=round(float((gate_a == gate_f)[m].mean()), 4), skip=round(float((skip_a == skip_f)[m].mean()), 4),
                 both=round(float((elig_a == elig_f)[m].mean()), 4), taken_same=int((take_a & take_f).sum()),
                 taken_only_frozen=int((take_f & ~take_a).sum()), taken_only_phone=int((take_a & ~take_f).sum()),
                 candidates_t1_t3=int(m.sum()), model_parity_max_abs=par_model,
                 fk_research_recomputed_max_abs=float(np.max(semi_chk)) if semi_chk else None,
                 fk_research_recomputed_n=len(semi_chk),
                 phone_iv_vs_vendor_median_ratio=round(float(np.nanmedian((ph.ivp_t / ph.ivv).to_numpy(float))), 4),
                 fk_missing_research=round(float(np.isnan(fk_r_all)[m].mean()), 4),
                 fk_missing_phone=round(float(np.isnan(feat_a["fk_semi30"].to_numpy(float))[m].mean()), 4),
                 row5_outside_three_strikes=int((~ph.row5_ok).sum()), rows_phone=int(len(ph)))
    res["A"] = block_rows(C, W, take_a.astype(float), W.nets(ex), dict(agreement=agree))

    # the disaster stop: E's engine with stop_f 0.80
    import r213ceng as CE
    S = CE.setup()
    cc, P = CE.load_cands()
    pr = CE.pricer(S, cc, P)
    g = dict(CE.shape_of(S, K75), stop_f=0.80)
    vid = K75 + " +disaster80"
    W.xn[vid] = {}
    whys = None
    for key, cost, k in CE.RUNS:
        r = pr.price(g, cost, k)
        ck = {"n1": ("1x", 1), "ntk": ("tk", 1), "ns2": ("s2", 1), "n1k2": ("1x", 2), "ns2k2": ("s2", 2)}[key]
        W.xn[vid][ck] = r["net"]
        if key == "n1":
            W.xr1v[vid] = np.where(np.isfinite(r["net"]), r["xr"], -1)
        if key == "ns2":
            whys = r["why"]
    W.xn[vid][("tk", 2)] = np.full(u.n, np.nan)
    exs = {b: vid for b in C.BN}
    for name, elig in (("F-STOP", elig_f), ("A-STOP", elig_a), ("C-STOP", None)):
        if elig is None:      # C's own per-block gates and skips with the stop
            elig = np.ones(u.n, bool)
            for b in C.BN:
                te = u.blk == b
                gk = C.gate_keep(u, GATE_ID, b)
                sk = LS.lots_for("skip", L.cand_scores("SLR", b), per[b]["cut"]) > 0
                elig[te] = (gk & sk)[te]
        t = W.take(exs, True, elig)
        res[name] = block_rows(C, W, t.astype(float), W.nets(exs), dict(stop_exits=int(((whys == R_STOP) & t).sum())))
    base_ns2 = W.xn[K75][("s2", 1)]
    both = np.isfinite(base_ns2) & np.isfinite(W.xn[vid][("s2", 1)])
    res["stop_effect"] = dict(candidates_reaching_minus80=int((whys == R_STOP).sum()), candidates=int(u.n),
                              max_net_change_any_candidate=float(np.max(np.abs(W.xn[vid][("s2", 1)][both] - base_ns2[both]))))
    res["notes"] = dict(gate_T3=thr3, cut_T3=CUT_T3, exit=K75,
                        frozen_in_sample="T1 and T2 are in-sample for F / A: T3's gate threshold and model were fitted on trades before "
                                         "23 Jun 2026; only T3 is out of sample")
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
