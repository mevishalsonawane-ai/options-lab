"""Liquidity K75's model and parity fixtures ("Liquidity K75: lock 750/250 + options-data gate + score skip, 1 lot", Boss's exception, 1 Dec
2026), from the research's own code on branch research/r196-pr19-reproduce (R213, research/hunt/r213_liq_enhance):

<checkout>: a checkout of the research branch research/r196-pr19-reproduce (R213, with its Y folder - research/hunt/r213_liq_enhance/Y,
committed there on 1 Dec 2026 - which `features` imports; it is not on the app's branches), and R213 G's lake under ~/.cache/iraalgo.
Run each with OMP_NUM_THREADS=1 (BLAS threads change the refit's last digits; pinned, a rerun reproduces the files):

    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> model    > android/engine/src/test/resources/liqk75/model.json
    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> kotlin   > android/engine/src/main/kotlin/com/optionslab/engine/orb/LiqK75Model.kt
    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> score    > android/engine/src/test/resources/liqk75/score.json
    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> gate     > android/engine/src/test/resources/liqk75/gate.json
    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> exit     | gzip -n -9 > android/engine/src/test/resources/liqk75/exit.json.gz
    OMP_NUM_THREADS=1 python3 android/tools/liq_k75_fixture.py <checkout> features | gzip -n -9 > android/engine/src/test/resources/liqk75/features.json.gz

model / kotlin: L's skip model L_skip_lr_r15_app as L fitted the one that scored T3 (research/hunt/r213_liq_enhance/L/r213lstudy.py: the
app's own Liquidity trades joined to R199's rows, dated before T3's cut-off 23 Jun 2026, label ret15 > 0 on the 1-ITM (ATM where missing),
r197nn.Scaler then LogisticRegression(C=0.05)), refitted here and checked against L's stored T3 test scores (fits.pkl, to 1e-9), with L's
skip cut for T3 (`variant(..., "app", "r15", "lr", "skip")`: q 0.20 of the out-of-fold scores, 0.37124351891599044) and the gate's T3
threshold (G's `threshold` on T3's training trades, C/frozen_rules.json: 0.8127798311860422). Written: the 56 input names, the training
medians (a missing input takes its median), means, scales, the clip (6), the coefficients and the intercept.

score: 200 real R199 rows of the app's three indices from 20 Nov 2024 (every 6th, in date order), each with its 56 research inputs, the
T3 model's score from all 56 and from the 49 the phone computes (the 7 cross-index inputs median-filled), and whether each is skipped.

gate: the phone's fk_semi30 on 49 real signals (every 25th of R199's rows of the app's three indices, 20 Nov 2024 - 30 Sep 2026, the first 60
taken, those without a session's expiry dropped): the index's minutes of the day (R213 G's lake),
the ATM call's and put's closes at the signal minute (the WEEK option file's offset 0), the expiry (the session `dte` sessions on), the
research's semi-volatility and Parkinson RV (R199's liqfeatures functions), the phone's IV (Black-76, r = 0, years to 15:30 on the expiry
/ 365; the Python solver below) and R199's own fk_semi30 beside (the data vendor's IV); plus synthetic minutes with gaps and the day start.

exit: R213 E's `r213esim.simulate` with the K75 shape (lock 750/250, no target, 30 minutes, ix 0), at raw prices (fb = fs = fst = 1, no
half-spread ticks), with no stop (the research's) and with the app's -80% disaster stop (stop_f 0.80), on 60 real candidates' 1-ITM minute
paths (C's cands.npz rounded to the paisa, each at its own fill row and square-off row; rows to the square-off + 3) and on 30
synthetic paths with missing minutes, gaps through the lock and
an expiry-day square-off.

features: 40 real signals - every book the app trades (BANKNIFTY 5 / 15, FINNIFTY 5 / 30 with its 60-minute frame, MIDCPNIFTY 5 / 15), each
side, one from each of T1, T2 and T3 (R213's blocks), and one more call from T3 per book where there is one - every input the phone computes, from the
research's data (kept to 40 rows: the fixture is market data, so only as much as the check needs): the index's minutes
and the book's bars folded from the 10 calendar days before (h4's fold, as R199), the VIX minutes and daily closes, the six option legs' closes,
volumes and OI (the ATM strike at the signal and one either side), the expiries and sessions; with R199's / R200's own values beside, and the
phone's own values computed here where its data differs (the ATM IV by Black-76, the ATM strike and the
straddle from the index close, not the vendor's spot column), and R213 Y's own values for the same rows (Y/r213y.py's phone_iv_inputs: its
phone IV at t and over the last 3 rows, the vendor's exact ATM IV, its semi-volatility and Parkinson RV) - an independent check of the
IV-based inputs beside the vendor's (R199's atm_iv).

Plain-English notes, 1 Dec 2026.
"""
import json
import math
import sys
from datetime import date, datetime, timedelta

repo = sys.argv[1]
what = sys.argv[2] if len(sys.argv) > 2 else "model"
R213 = repo + "/research/hunt/r213_liq_enhance"
for p in (repo, repo + "/research", R213 + "/L", R213 + "/C", R213 + "/E", R213 + "/G", R213 + "/Y", repo + "/research/hunt/r199_ml_signals/data",
          repo + "/research/hunt/h4"):
    sys.path.insert(0, p)

import numpy as np  # noqa: E402

CUT_T3 = 0.37124351891599044
GATE_T3 = 0.8127798311860422
APP_MISSING = ("breadth5", "breadth15", "liq_prior_same", "liq_prior_opp", "r72_same30", "r72_opp30", "other_book_same_side")
LAKE = __import__("pathlib").Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser()
OPEN_M = 9 * 60 + 15
STEP = {"BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0}


def full(x):
    x = float(x)
    return None if not math.isfinite(x) else x


def fit():
    """(raw, X, names, scaler, logistic regression, st) of L's T3 fit of L_skip_lr_r15_app, checked against L's stored T3 scores."""
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    import r213lstudy as LS
    raw = LS.load_raw()
    X = LS.design(raw)
    names = LS.FEATS + [f"idx_{u}" for u in LS.INDICES] + ["side"]
    ylab = LS.raw_labels(raw)
    tr = LS.load_trades(raw)
    fits = pd.read_pickle(LS.CACHE / "fits.pkl")
    st = fits["app|r15|T3"]
    idx = LS.train_rows(raw, tr, ylab, "app", "r15", st["cut"])
    y = LS.label_for(raw, tr, ylab, "app", "r15", idx)
    sc = LS.NN.Scaler().fit(X[idx])
    lr = LogisticRegression(C=0.05, max_iter=2000).fit(sc.transform(X[idx]), y)
    j = tr[tr.ri >= 0]
    assert np.array_equal(np.asarray(st["test_i"]), j.i.values)
    mine = score(sc, lr, X[j.ri.values])
    assert float(np.max(np.abs(mine - np.asarray(st["test_scores"]["lr"], float)))) < 1e-9
    per = LS.variant(tr, fits, "app", "r15", "lr", "skip")
    assert abs(per["T3"]["cut"] - CUT_T3) < 1e-15, per["T3"]
    return raw, X, names, sc, lr, st


def score(sc, lr, X):
    z = sc.transform(X)
    return 1.0 / (1.0 + np.exp(-(z @ lr.coef_[0] + lr.intercept_[0])))


def model_fixture():
    raw, X, names, sc, lr, st = fit()
    return dict(written="1 Dec 2026", recipe="L_skip_lr_r15_app", block="T3", cut_day=str(st["cut"]), cut=CUT_T3, gate=GATE_T3,
                features=list(names), median=[full(x) for x in sc.med], mean=[full(x) for x in sc.mu], scale=[full(x) for x in sc.sd],
                clip=6.0, coef=[full(x) for x in lr.coef_[0]], intercept=full(lr.intercept_[0]), app_missing=list(APP_MISSING),
                n_train=int(st["n_train"]))


def kotlin_source():
    m = model_fixture()

    def arr(xs):
        out, line = [], "        "
        for x in xs:
            s = repr(float(x)) + ", "
            if len(line) + len(s) > 138:
                out.append(line.rstrip())
                line = "        "
            line += s
        out.append(line.rstrip().rstrip(","))
        return "\n".join(out)

    names = ",\n".join("        \"%s\"" % n for n in m["features"])
    return f'''package com.optionslab.engine.orb

/**
 * GENERATED by android/tools/liq_k75_fixture.py (`kotlin`) from research R213 L's skip model L_skip_lr_r15_app, the fit that scored T3
 * (trained on the app's own {m["n_train"]} Liquidity trades joined to R199's rows, dated before {m["cut_day"]}; label: the 1-ITM option up 15
 * minutes after the entry, net of 2x costs), with L's T3 skip cut. Do not edit by hand: re-run the generator (LiqK75Test holds these numbers
 * to its JSON). Used by [LiqK75]. Pure constants.
 */
internal object LiqK75Model {{
    /** The 56 inputs in the model's order (R200's F1 design: R199's 37 Liquidity inputs, R200's 13, the 5 index flags, side). */
    val FEATURES = listOf(
{names})
    /** The training median of each input: a missing input takes it (r197nn.Scaler). */
    val MEDIAN = doubleArrayOf(
{arr(m["median"])})
    val MEAN = doubleArrayOf(
{arr(m["mean"])})
    val SCALE = doubleArrayOf(
{arr(m["scale"])})
    /** The standardised inputs are clipped to +/- this. */
    const val CLIP = {m["clip"]!r}
    val COEF = doubleArrayOf(
{arr(m["coef"])})
    const val INTERCEPT = {m["intercept"]!r}
    /** L's T3 skip cut (q 0.20 of the T3 fit's out-of-fold training scores): a score under it is skipped. */
    const val CUT = {m["cut"]!r}
}}
'''


def score_fixture():
    raw, X, names, sc, lr, st = fit()
    m = (raw.und.isin(["BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"]) & (raw.day >= date(2024, 11, 20))).to_numpy()
    idx = np.flatnonzero(m)[::6][:200]
    Xa = X.copy()
    Xa[:, [names.index(n) for n in APP_MISSING]] = np.nan
    s_full, s_app = score(sc, lr, X[idx]), score(sc, lr, Xa[idx])
    rows = [dict(und=raw.und.iloc[i], day=str(raw.day.iloc[i]), x=[full(v) for v in X[i]], score=full(a), score_app=full(b),
                 skipped=bool(a < CUT_T3), skipped_app=bool(b < CUT_T3)) for i, a, b in zip(idx, s_full, s_app)]
    return dict(features=list(names), cut=CUT_T3, app_missing=list(APP_MISSING), rows=rows)


# ------------------------------------------------------------------------------------------------ the phone's IV (Black-76, r = 0)
def _ncdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def b76(f, k, t, s, call):
    v = s * math.sqrt(t)
    d1 = (math.log(f / k) + 0.5 * v * v) / v
    d2 = d1 - v
    return f * _ncdf(d1) - k * _ncdf(d2) if call else k * _ncdf(-d2) - f * _ncdf(-d1)


def iv_pct(px, f, k, years, call):
    if not all(math.isfinite(x) for x in (px, f, k, years)) or px <= 0 or f <= 0 or k <= 0 or years <= 0:
        return float("nan")
    intr = max(f - k, 0.0) if call else max(k - f, 0.0)
    if px <= intr + 1e-9:
        return float("nan")
    lo, hi = 1e-4, 5.0
    if b76(f, k, years, hi, call) < px:
        return float("nan")
    for _ in range(300):
        mid = 0.5 * (lo + hi)
        if b76(f, k, years, mid, call) < px:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return 0.5 * (lo + hi) * 100.0


def years_to(day, row, expiry):
    now = datetime.combine(day, datetime.min.time()) + timedelta(minutes=OPEN_M + row + 1)
    end = datetime.combine(expiry, datetime.min.time()) + timedelta(hours=15, minutes=30)
    return (end - now).total_seconds() / (365.0 * 86400.0)


def atm(spot, step):
    return math.floor(spot / step + 0.5) * step


def lake_day(und, day):
    """(index (4, 375) o/h/l/c of the day, {(right, strike): (3, 375) close / volume / oi}) from R213 G's lake (the WEEK option file)."""
    import pandas as pd
    y = day.year
    d = pd.read_parquet(LAKE / f"index_1m_{und}_{y}.parquet", columns=["ts", "open", "high", "low", "close"])
    ts = pd.to_datetime(d.ts).dt.tz_localize(None)
    d = d[ts.dt.date == day]
    ts = pd.to_datetime(d.ts).dt.tz_localize(None)
    m = (ts.dt.hour * 60 + ts.dt.minute - OPEN_M).to_numpy()
    a = np.full((4, 375), np.nan)
    ok = (m >= 0) & (m < 375)
    a[:, m[ok]] = d[["open", "high", "low", "close"]].to_numpy(float)[ok].T
    o = pd.read_parquet(LAKE / f"opt_{und}_WEEK_{y}.parquet", columns=["ts", "offset", "side", "strike", "close", "volume", "oi"],
                        filters=[("offset", ">=", -4), ("offset", "<=", 4)])
    ts = pd.to_datetime(o.ts).dt.tz_localize(None)
    o = o[(ts.dt.date == day).to_numpy()]
    ts = pd.to_datetime(o.ts).dt.tz_localize(None)
    o = o.assign(m=(ts.dt.hour * 60 + ts.dt.minute - OPEN_M).to_numpy(), s=o.side.astype(str).str[0].str.upper())
    o = o[(o.m >= 0) & (o.m < 375)].drop_duplicates(["m", "s", "strike"])
    legs = {}
    for (s, k), g in o.groupby(["s", "strike"]):
        x = np.full((3, 375), np.nan)
        x[:, g.m.values] = g[["close", "volume", "oi"]].to_numpy(float).T
        legs[(s, float(k))] = x
    return a, legs


def gate_fixture():
    import pandas as pd
    import liqfeatures as LF
    import r213lstudy as LS
    raw = LS.load_raw()
    m = raw.und.isin(list(STEP)) & (raw.day >= date(2024, 11, 20)) & (raw.day <= date(2026, 9, 30))
    sub = raw[m].iloc[::25].head(60)
    sess = {}
    rows = []
    for _, r in sub.iterrows():
        u, d, t, side = r.und, r.day, int(r.t), (1 if r.side == "C" else -1)
        if u not in sess:
            ix = pd.read_parquet(LAKE / f"index_1m_{u}_2025.parquet", columns=["ts"])
            ix2 = pd.read_parquet(LAKE / f"index_1m_{u}_2026.parquet", columns=["ts"])
            ix3 = pd.read_parquet(LAKE / f"index_1m_{u}_2024.parquet", columns=["ts"])
            sess[u] = sorted(set(pd.to_datetime(pd.concat([ix3, ix, ix2]).ts).dt.tz_localize(None).dt.date))
        if not np.isfinite(r.dte) or d not in sess[u]:
            continue
        si = sess[u].index(d)
        ex = sess[u][si + int(r.dte)]
        a, legs = lake_day(u, d)
        spot = a[3][t]
        k = atm(spot, STEP[u]) if np.isfinite(spot) else float("nan")
        ce = legs.get(("C", k), np.full((3, 375), np.nan))[0][t]
        pe = legs.get(("P", k), np.full((3, 375), np.nan))[0][t]
        yrs = years_to(d, t, ex)
        ivs = [v for v in (iv_pct(ce, spot, k, yrs, True), iv_pct(pe, spot, k, yrs, False)) if math.isfinite(v) and v > 0]
        iv = float(np.mean(ivs)) if ivs else float("nan")
        semi = LF.semi_vol_pct(a[3][:t + 1], side)
        park = LF.parkinson_rv_pct(a[1], a[2], t)
        rows.append(dict(und=u, day=str(d), t=t, side=side, expiry=str(ex), step=STEP[u], h=[full(x) for x in a[1][:t + 1]],
                         l=[full(x) for x in a[2][:t + 1]], c=[full(x) for x in a[3][:t + 1]], strike=full(k), ce=full(ce), pe=full(pe),
                         iv=full(iv), semi=full(semi), park=full(park), fk=full(LF.vol_ratio(semi, iv)), fk_park=full(LF.vol_ratio(park, iv)),
                         research_fk=full(r.fk_semi30)))
    # synthetic: gaps, a zero close, the day start, flat minutes
    rng = np.random.default_rng(213)
    syn = []
    for case in range(12):
        n = int(rng.integers(5, 60))
        c = 20000 * np.exp(np.cumsum(rng.normal(0, 0.0008, n)))
        if case % 3 == 0:
            c[rng.integers(0, n, max(1, n // 6))] = np.nan
        if case % 4 == 1:
            c[rng.integers(0, n)] = 0.0
        if case == 5:
            c[:] = c[0]
        h = c * (1 + np.abs(rng.normal(0, 0.0005, n)))
        lo = c * (1 - np.abs(rng.normal(0, 0.0005, n)))
        if case % 5 == 2:
            h[rng.integers(0, n)] = np.nan
        side = 1 if case % 2 else -1
        t = n - 1
        syn.append(dict(t=t, side=side, h=[full(x) for x in h], l=[full(x) for x in lo], c=[full(x) for x in c],
                        semi=full(LF.semi_vol_pct(c[:t + 1], side)), park=full(LF.parkinson_rv_pct(h, lo, t))))
    return dict(gate=GATE_T3, rows=rows, synthetic=syn)


def exit_fixture():
    import r213esim as ES
    z = np.load(__import__("pathlib").Path("~/.cache/iraalgo/r213/C/cands.npz").expanduser())
    P = z["P"].astype(np.float64)
    er, sq, qty = z["er"].astype(np.int64), z["sq"].astype(np.int64), z["qty"].astype(float)
    g = dict(ES.SHAPE, **ES.grid()[[v[0] for v in ES.grid()].index("E3|lock 750/250 tgt none stop none time 30|1ITM|noix")][5])
    assert g["rs_arm"] == 750.0 and g["rs_step"] == 250.0 and g["tmax"] == 30 and g["ix"] == 0 and g["money"] == 1 and g["stop_f"] < 0
    none = np.zeros((0, 2))
    why = {ES.R_LOCK: "Liquidity K75 step lock", ES.R_STOP: "Liquidity K75 disaster stop", ES.R_TIME: "Liquidity K75 30-minute exit",
           ES.R_SQ: "square_off", ES.R_MISSING: "missing"}

    def run(C, e, s, q, stop):
        out = ES.simulate(C, int(e), int(s), -1, stop, -1.0, -1.0, none, 0.0, 750.0, 250.0, -1.0, 0.0, 30, -1.0, float(q), 0.0, 0.0,
                          1.0, 1.0, 1.0)
        E_, _re, rx, ef, xr, rs = out
        if int(rs) == ES.R_NOFILL:
            return None
        return dict(entry=full(E_), exit=full(rx), fill_row=int(ef), exit_row=int(xr), why=why[int(rs)])

    cases = []
    rng = np.random.default_rng(7213)
    pick = sorted(rng.choice(np.flatnonzero(np.isfinite(P[:, 1, 0]).any(axis=1)), 60, replace=False))
    def cut(a, s):
        return [full(x) for x in a[:min(int(s) + 4, 375)]]

    for i in pick:
        C = np.ascontiguousarray(np.round(P[i, 1], 2))
        cases.append(dict(kind="real", o=cut(C[0], sq[i]), h=cut(C[1], sq[i]), l=cut(C[2], sq[i]), c=cut(C[3], sq[i]),
                          entry_row=int(er[i]), sq=int(sq[i]), lot=int(qty[i]), none=run(C, er[i], sq[i], qty[i], -1.0),
                          disaster=run(C, er[i], sq[i], qty[i], 0.80)))
    for k in range(30):
        n = 375
        p0 = float(rng.uniform(60, 400))
        c = p0 * np.exp(np.cumsum(rng.normal(0.0004 * (1 if k % 2 else -1), 0.02 + 0.01 * (k % 3), n)))
        o = np.r_[p0, c[:-1]]
        if k % 5 == 1:
            o[150:] = o[150:] * 1.25        # gaps up through the lock steps
        h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.01, n)))
        lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.01, n)))
        if k % 4 == 0:
            gone = rng.integers(0, n, 30)
            for a_ in (o, h, lo, c):
                a_[gone] = np.nan
        e_row = int(rng.integers(5, 330))
        if k % 7 == 3:
            for a_ in (o, h, lo, c):
                a_[e_row + 8:] *= 0.15      # a crash through the -80% eight minutes after the entry
        s_row = 350 if k % 6 else 350 - 60  # an earlier (expiry-day) square-off row
        lot = int(rng.choice([30, 65, 75, 120]))
        o, h, lo, c = (np.round(x, 2) for x in (o, h, lo, c))
        C = np.vstack([o, h, lo, c, np.full(n, 1000.0)])
        cases.append(dict(kind="synthetic", o=cut(o, s_row), h=cut(h, s_row), l=cut(lo, s_row), c=cut(c, s_row),
                          entry_row=e_row, sq=s_row, lot=lot, none=run(C, e_row, s_row, lot, -1.0), disaster=run(C, e_row, s_row, lot, 0.80)))
    return dict(shape="E3|lock 750/250 tgt none stop none time 30|1ITM|noix", cases=cases)


def features_fixture():
    import pandas as pd
    import r213lstudy as LS
    import comps as H4
    import liqfeatures as LF
    raw, X, names, sc, lr, st = fit()
    out = dict(features=list(names), app_missing=list(APP_MISSING), rows=[])
    vix = {}
    for y in (2024, 2025, 2026):
        d = pd.read_parquet(LAKE / f"index_1m_INDIAVIX_{y}.parquet", columns=["ts", "close"])
        ts = pd.to_datetime(d.ts).dt.tz_localize(None)
        d = d.assign(day=ts.dt.date, m=(ts.dt.hour * 60 + ts.dt.minute - OPEN_M).to_numpy())
        for dd, g in d.groupby("day"):
            a = np.full(375, np.nan)
            ok = (g.m >= 0) & (g.m < 375)
            a[g.m.values[ok]] = g.close.values[ok]
            vix[dd] = a
    vdays = sorted(vix)
    blocks = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)), ("T3", date(2026, 7, 1), date(2026, 11, 13)))
    books = (("BANKNIFTY", 5), ("BANKNIFTY", 15), ("FINNIFTY", 5), ("FINNIFTY", 30), ("MIDCPNIFTY", 5), ("MIDCPNIFTY", 15))
    picks = []
    for und, tf_ in books:
        for side in ("C", "P"):
            for bn, b0, b1 in blocks:
                g = raw[(raw.und == und) & (raw.minutes == tf_) & (raw.side == side) & (raw.day >= b0) & (raw.day <= b1)
                        & raw.oi_chg30_own.notna() & raw.dte.notna() & (raw.t >= 60)]
                if len(g) == 0:
                    continue
                for j in sorted({len(g) // 2, (2 * len(g)) // 3} if (bn == "T3" and side == "C") else {len(g) // 2}):
                    picks.append((bn, int(raw.index.get_loc(g.index[j]))))
    import r213y as Y
    yv = Y.phone_iv_inputs(raw.iloc[[i for _, i in picks]])
    for bn, i in picks:
        r = raw.iloc[i]
        und, side = r.und, r.side
        d, t, tf = r.day, int(r.t), int(r.minutes)
        yr = yv.loc[raw.index[i]]
        a, legs = lake_day(und, d)
        # the earlier sessions (the 10 calendar days before, as R199 / R200's ones_for) from the lake
        idxd =pd.read_parquet(LAKE / f"index_1m_{und}_{d.year}.parquet", columns=["ts", "open", "high", "low", "close"])
        if d.month == 1:
            idxd = pd.concat([pd.read_parquet(LAKE / f"index_1m_{und}_{d.year - 1}.parquet", columns=["ts", "open", "high", "low", "close"]), idxd])
        ts = pd.to_datetime(idxd.ts).dt.tz_localize(None)
        idxd = idxd.assign(day=ts.dt.date, minute=(ts.dt.hour * 60 + ts.dt.minute).to_numpy())
        h_rows = idxd[(idxd.day >= d - timedelta(days=10)) & (idxd.day < d)].sort_values(["day", "minute"]).drop_duplicates(["day", "minute"])
        hist = [(r_.day, int(r_.minute), float(r_.open), float(r_.high), float(r_.low), float(r_.close)) for r_ in h_rows.itertuples()
                if all(np.isfinite([r_.open, r_.high, r_.low, r_.close]))]
        today = [(d, OPEN_M + m_, float(a[0][m_]), float(a[1][m_]), float(a[2][m_]), float(a[3][m_])) for m_ in range(t + 1)
                 if np.isfinite(a[:, m_]).all()]
        done = OPEN_M + t + 1
        bars = [b_ for b_ in H4.fold(hist + today, tf) if not (b_[0] == d and b_[1] + tf > done)]
        prev_day = max(x[0] for x in hist)
        pv = [x for x in hist if x[0] == prev_day]
        sessions = sorted(set(pd.to_datetime(idxd.ts).dt.tz_localize(None).dt.date))
        si = sessions.index(d)
        ex = sessions[si + int(r.dte)] if si + int(r.dte) < len(sessions) else None
        if ex is None:
            continue
        step = STEP[und]
        k0 = atm(a[3][t], step)
        chain = {f"{s}|{k}": [[full(x) for x in legs[(s, k)][j][:t + 1]] for j in range(3)] for s in ("C", "P") for k in (k0 - step, k0, k0 + step)
                 if (s, k) in legs}
        vi = vdays.index(d)
        vd = [float(np.nanmax(vix[x][np.isfinite(vix[x])][-1:])) for x in vdays[max(0, vi - 20):vi]]
        # the phone's IV values here (as LiqK75.atmIvAt)
        def iv_at(row):
            spot = a[3][row]
            if not np.isfinite(spot):
                return float("nan")
            k = atm(spot, step)
            if abs(k - k0) > step + 1e-9:
                return float("nan")
            v = [iv_pct(legs[(s, k)][0][row], spot, k, years_to(d, row, ex), s == "C") for s in ("C", "P") if (s, k) in legs]
            v = [x for x in v if math.isfinite(x) and x > 0]
            return float(np.mean(v)) if v else float("nan")
        ivt = next((iv_at(j) for j in range(t, max(t - 3, 0) - 1, -1) if math.isfinite(iv_at(j)) and iv_at(j) > 0), float("nan"))
        iv5 = iv_at(5)
        sd = 1 if side == "C" else -1

        def strad_at(row):
            spot = a[3][row]
            if not np.isfinite(spot) or spot <= 0:
                return float("nan")
            k = atm(spot, step)
            if abs(k - k0) > step + 1e-9 or ("C", k) not in legs or ("P", k) not in legs:
                return float("nan")
            return float((legs[("C", k)][0][row] + legs[("P", k)][0][row]) / spot * 100.0)
        st_t, st_5 = strad_at(t), strad_at(5)
        phone = dict(atm_iv=full(ivt), atm_iv_chg=full(ivt - iv5) if math.isfinite(ivt) and math.isfinite(iv5) else None,
                     strad_vs_0920=full(st_t / st_5 - 1.0) if math.isfinite(st_t) and math.isfinite(st_5) and st_5 > 0 else None,
                     fk_semi30=full(LF.vol_ratio(LF.semi_vol_pct(a[3][:t + 1], sd), iv_at(t))),
                     fk_park30=full(LF.vol_ratio(LF.parkinson_rv_pct(a[1], a[2], t), iv_at(t))))
        out["rows"].append(dict(
            und=und, day=str(d), t=t, tf=tf, side=sd, level=full(r.level), target=full(r.target), lot=int(r.qty),
            o=[full(x) for x in a[0][:t + 1]], h=[full(x) for x in a[1][:t + 1]], l=[full(x) for x in a[2][:t + 1]], c=[full(x) for x in a[3][:t + 1]],
            bars=[[str(b_[0]), int(b_[1]), full(b_[2]), full(b_[3]), full(b_[4]), full(b_[5])] for b_ in bars],
            prev_close=full(pv[-1][5]), prev_high=full(max(x[3] for x in pv)), prev_low=full(min(x[4] for x in pv)),
            vix=[full(x) for x in vix[d][:t + 1]], vix_prev_close=full(vix[vdays[vi - 1]][np.isfinite(vix[vdays[vi - 1]])][-1]), vix_daily=[full(x) for x in vd],
            k0=full(k0), step=step, expiry=str(ex), chain=chain,
            expiries=[str(ex)],
            sessions=[str(x) for x in sessions[max(0, si - 5):si + 40]],
            research=[full(v) for v in X[i]], phone=phone, block=bn,
            y=dict(iv_t=full(yr.ivp_t), iv_last=full(yr.ivp_l), iv_vendor=full(yr.ivv), semi=full(yr.semi), park=full(yr.park))))
    return out


if __name__ == "__main__":
    fn = dict(model=lambda: json.dumps(model_fixture()), kotlin=kotlin_source, score=lambda: json.dumps(score_fixture()),
              gate=lambda: json.dumps(gate_fixture()), exit=lambda: json.dumps(exit_fixture()),
              features=lambda: json.dumps(features_fixture()))[what]
    sys.stdout.write(fn())
