"""The R72 combo's model resource and parity fixtures ("R72 combo: lock 1500/1000 90 + 5-min move gate + 2/1 lots", Boss's exception,
1 Dec 2026), from the research's own code on branch research/r196-pr19-reproduce (R211, research/hunt/r211_r72_enhance):

Run each with OMP_NUM_THREADS=1 (BLAS threads change the refit's last digits by about 1.7e-13; pinned, a rerun reproduces the files;
unpinned, they agree to 1e-12, within every tolerance the tests use):

    OMP_NUM_THREADS=1 python3 android/tools/r72_combo_fixture.py <checkout> model    > android/engine/src/test/resources/r72combo/model.json
    OMP_NUM_THREADS=1 python3 android/tools/r72_combo_fixture.py <checkout> kotlin   > android/engine/src/main/kotlin/com/optionslab/engine/orb/R72ComboModel.kt
    OMP_NUM_THREADS=1 python3 android/tools/r72_combo_fixture.py <checkout> features > android/engine/src/test/resources/r72combo/features.json
    OMP_NUM_THREADS=1 python3 android/tools/r72_combo_fixture.py <checkout> exit     > android/engine/src/test/resources/r72combo/exit.json
    OMP_NUM_THREADS=1 python3 android/tools/r72_combo_fixture.py <checkout> gate     > android/engine/src/test/resources/r72combo/gate.json

model / kotlin: L's sizing model L_size_lr_r15_raw as L fitted the one that scored T3 (research/hunt/r211_r72_enhance/L/r211lstudy.py:
R199's raw R72 rows with R200's nf_* features dated before T3's cut-off 23 Jun 2026, label ret15 > 0 on the 1-ITM, r197nn.Scaler then
LogisticRegression(C=0.05)), refitted here and checked against L's stored T3 test scores (~/.cache/iraalgo/r211/L/fits.pkl, to 1e-9), with
its out-of-fold cut (the 1/3 quantile, 0.41279848049750145). Written: the 51 input names, the training medians (a missing input takes its
median), means, scales (the Scaler's), the clip (6), the coefficients and the intercept. `kotlin` writes the same numbers as the engine's
R72ComboModel.kt (the phone reads no file on its decision path); R72ComboTest holds the two equal.

features: every R199 R72 row (NIFTY, FINNIFTY, MIDCPNIFTY, SENSEX) on the three real days of the R72 picker's fixtures
(android/engine/src/test/resources/r72picker/<day>.json.gz: the five indices' and VIX's minutes and earlier sessions), with the
research's own values of all 51 inputs (R199's r72_dataset.parquet and L's newfeat_all.parquet, as r211lstudy.load_raw joins them), the
T3 model's score from all 51 and from the 37 the phone computes (the 14 option-chain ones missing, median-filled), each index's
option expiries (R199's option tables) and trading sessions (R199's index minutes) around the day, and the day's raw R72 candidates
(R199's rows plus its dropped ones: R200's candidate counts read them).

exit: synthetic option minute paths priced by research/hunt/r207_r52_winrate65/r207sim.py `simulate` (Amendment C, as R211 E's
r211esim._sim_rows calls it) with the combo's exit (E3 lock 1500/1000, no target, 90 minutes, 1-ITM) and the app's resting disaster stop
(stop_f 0.80: LiveMirror.DISASTER_PCT), each case at its own entry row through the day, at 1 lot and at 2 lots (the 2-lot quantity with
the rupee levels x 2: W's scale_shape, the same premium levels). Days from 1 Apr 2026 (today's charges, the app's SandboxCosts).

gate: R199's f_ret5 (research/hunt/r199_ml_signals/data/features.py ret_dir(c, t, 5, side): the index's close at the signal minute t
over its close 5 minutes earlier, each the latest printed close up to 4 minutes back, same day only) on synthetic minute closes with
missing minutes, the day start and gaps.

Plain-English notes, 1 Dec 2026.
"""
import json
import math
import sys
from datetime import date, timedelta

repo = sys.argv[1]
what = sys.argv[2] if len(sys.argv) > 2 else "exit"
R211 = repo + "/research/hunt/r211_r72_enhance"
for p in (repo, repo + "/research", repo + "/research/hunt/r206_r52_enhance", repo + "/research/hunt/r207_r52_winrate65",
          repo + "/research/hunt/r199_ml_signals/data", R211 + "/L"):
    sys.path.insert(0, p)

import numpy as np  # noqa: E402

CUT_T3 = 0.41279848049750145
APP_MISSING = ("f_atm_iv", "f_iv_chg_0920", "f_str_0920", "f_fk_park", "f_fk_semi", "f_oi_own_chg15", "f_oi_own_chg30",
               "f_oi_opp_chg15", "f_oi_opp_chg30", "f_pcr3", "f_opt_vol5", "nf_iv_pct20", "nf_vix_pct20", "nf_prem_proxy")
DAYS = ("2026-04-07", "2026-06-24", "2026-09-01")


def f(x):
    x = float(x)
    return None if not math.isfinite(x) else (int(x) if x == int(x) and abs(x) < 1e12 else round(x, 12))


def full(x):
    x = float(x)
    return None if not math.isfinite(x) else x


def fit():
    """(raw, X, names, scaler, logistic regression) of L's T3 fit, checked against L's stored T3 scores."""
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    import r211lstudy as LS
    import r200run as R200
    import r197nn as NN
    raw = LS.load_raw()
    X, names = R200.design(raw, "new")
    ylab = LS.raw_labels(raw)
    tr = LS.load_trades(raw)
    st = pd.read_pickle(LS.CACHE / "fits.pkl")["raw|r15|T3"]
    idx = LS.train_rows(raw, tr, ylab, "raw", "r15", st["cut"])
    sc = NN.Scaler().fit(X[idx])
    lr = LogisticRegression(C=0.05, max_iter=1000).fit(sc.transform(X[idx]), ylab["r15"][idx])
    j = tr[tr.ri >= 0]
    mine = score(sc, lr, X[j.ri.values])
    assert float(np.max(np.abs(mine - np.asarray(st["test_scores"]["lr"], float)))) < 1e-9
    assert abs(float(np.quantile(st["oof"]["lr"], 1 / 3)) - CUT_T3) < 1e-15
    return raw, X, names, sc, lr, st


def score(sc, lr, X):
    z = sc.transform(X)
    return 1.0 / (1.0 + np.exp(-(z @ lr.coef_[0] + lr.intercept_[0])))


def model_fixture():
    raw, X, names, sc, lr, st = fit()
    return dict(written="1 Dec 2026", recipe="L_size_lr_r15_raw", block="T3", cut_day=str(st["cut"]), cut=CUT_T3,
                features=list(names), median=[full(x) for x in sc.med], mean=[full(x) for x in sc.mu], scale=[full(x) for x in sc.sd],
                clip=6.0, coef=[full(x) for x in lr.coef_[0]], intercept=full(lr.intercept_[0]), app_missing=list(APP_MISSING))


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
 * GENERATED by android/tools/r72_combo_fixture.py (`kotlin`) from research R211 L's sizing model L_size_lr_r15_raw, the fit that scored
 * T3 (trained on R199's raw R72 rows with R200's features dated before {m["cut_day"]}; label: the 1-ITM option up 15 minutes after the
 * entry), with its out-of-fold cut. Do not edit by hand: re-run the generator (R72ComboTest holds these numbers to its JSON). Used by
 * [R72Combo.Size]. Pure constants.
 */
internal object R72ComboModel {{
    /** The 51 inputs in the model's order (R200's R72 "new" design: R199's 31 numeric, the 4 index flags, side, R200's 15). */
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
    /** The out-of-fold cut (the T3 fit's training trades' 1/3 quantile): a score at or above it buys 2 lots. */
    const val CUT = {m["cut"]!r}
}}
'''


def features_fixture():
    import gzip
    import pandas as pd
    import r72data as R
    raw, X, names, sc, lr, st = fit()
    Xa = X.copy()
    Xa[:, [names.index(n) for n in APP_MISSING]] = np.nan
    s_full = score(sc, lr, X)
    s_app = score(sc, lr, Xa)
    dropped = pd.read_parquet(LS_DROP())
    dropped["day"] = pd.to_datetime(dropped.day).dt.date
    out = dict(days=[], app_missing=list(APP_MISSING), features=list(names))
    exp, ses = {}, {}
    for u in ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"):
        opts = R.load_opts(u)
        exp[u] = sorted({d for s_, op in opts.items() if op is not None for d in op.expiry if R.src_of(d) == s_})
        del opts
        ses[u] = sorted(set(int(x) for x in R.index_minutes_all(u)[0]))
    for day in DAYS:
        d = date.fromisoformat(day)
        lo, hi = (d - timedelta(days=10)).toordinal(), (d + timedelta(days=75)).toordinal()
        m = (raw.day == d).to_numpy()
        rows = []
        for i in np.flatnonzero(m):
            r = raw.iloc[i]
            rows.append(dict(und=r.und, er=int(r.er), side=r.side, x=[full(v) for v in X[i]], score=full(s_full[i]),
                             score_app=full(s_app[i])))
        rawc = [dict(und=r.und, er=int(r.er), side=r.side) for r in raw[m].itertuples()] + \
               [dict(und=r.und, er=int(r.er), side=r.side) for r in dropped[dropped.day == d].itertuples()]
        out["days"].append(dict(
            day=day, rows=rows, raw=sorted(rawc, key=lambda c: (c["er"], c["und"], c["side"])),
            expiries={u: [str(date.fromordinal(int(e))) for e in v if lo <= e <= hi] for u, v in exp.items()},
            sessions={u: [str(date.fromordinal(int(e))) for e in v if lo <= e <= hi] for u, v in ses.items()}))
    return out


def LS_DROP():
    import r211lstudy as LS
    return LS.R199DROP


def exit_fixture():
    import r206sim as S6
    import r207sim as S7

    N = 375
    TK = 2.0
    SQ = 360                                   # R72's square-off, 15:15 (Donchian's)
    STOP, ARM, STEP, TMAX = 0.80, 1500.0, 1000.0, 90
    rng = np.random.default_rng(7211)

    def path(e, p0, drift, vol, miss=0.0, vol_lots=40.0, qty=75):
        c = p0 * np.exp(np.cumsum(rng.normal(drift, vol, N)))
        o = np.r_[p0, c[:-1]]
        h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, vol / 2, N)))
        lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, vol / 2, N)))
        v = rng.poisson(vol_lots * qty / 5, N).astype(float)
        a = np.vstack([np.round(o, 2), np.round(h, 2), np.round(lo, 2), np.round(c, 2), v])
        a[:4, :e] = np.nan
        if miss > 0:
            k = rng.random(N) < miss
            k[:e + 3] = False
            a[:4, k] = np.nan
        return a

    cases = []
    lots = [75, 30, 65, 20, 120]
    rows = [5, 40, 125, 200, 255, 75]
    start = date(2026, 4, 6)
    for i in range(44):
        lot = lots[i % len(lots)]
        e = rows[i % len(rows)]
        p0 = float(rng.uniform(40, 400))
        drift = float(rng.choice([-0.006, -0.002, 0.0, 0.002, 0.004, 0.008]))
        vol = float(rng.uniform(0.006, 0.03))
        k = 2 if i % 3 == 1 else 1
        a = path(e, p0, drift, vol, miss=0.04 if i % 4 == 0 else 0.0, vol_lots=float(rng.choice([0.0, 5.0, 40.0])), qty=lot)
        cases.append((a, lot, k, start + timedelta(days=i), e))

    lot = 75
    e = 125
    # (a) a gap through the lock: up to +Rs 1,600 a lot gross (lock +500 a lot), then the next minute opens below the lock.
    a = path(e, 100.0, 0.0, 0.001, qty=lot)
    a[:4, e:] = 100.0
    a[1, e + 3] = 100.0 + 1600 / lot
    a[0, e + 4], a[1, e + 4], a[2, e + 4], a[3, e + 4] = 99.0, 99.5, 98.0, 98.5
    cases.append((a, lot, 1, date(2026, 6, 10), e))
    # (a2) the same at 2 lots: the same premium levels.
    cases.append((a.copy(), lot, 2, date(2026, 6, 10), e))
    # (b) the high that earns the lock is in the same minute as a low under the lock-to-be: it acts only from the next minute.
    a = path(e, 100.0, 0.0, 0.001, qty=lot)
    a[:4, e:] = 100.0
    a[0, e + 3], a[1, e + 3], a[2, e + 3], a[3, e + 3] = 100.0, 100.0 + 1600 / lot, 100.2, 101.0
    a[0, e + 4], a[1, e + 4], a[2, e + 4], a[3, e + 4] = 101.0, 101.5, 99.0, 100.5
    cases.append((a, lot, 1, date(2026, 6, 11), e))
    # (c) the disaster stop before any lock: straight down past -80% (entry 09:20).
    a = path(5, 100.0, -0.03, 0.002, qty=lot)
    cases.append((a, lot, 1, date(2026, 6, 12), 5))
    cases.append((a.copy(), lot, 2, date(2026, 6, 12), 5))
    # (d) the time stop's minute missing: out at the last close before it (the research's "missing").
    a = path(e, 100.0, 0.0, 0.002, qty=lot)
    a[:4, e + 89] = np.nan
    cases.append((a, lot, 1, date(2026, 6, 15), e))
    # (e) no fill: no open in the entry minute or the 2 after it.
    a = path(e, 100.0, 0.0, 0.002, qty=lot)
    a[:4, e:e + 3] = np.nan
    cases.append((a, lot, 1, date(2026, 6, 16), e))
    # (f) the fill a minute late, then a steady climb through several Rs 1,000 steps (2 lots).
    a = path(e, 100.0, 0.004, 0.002, qty=lot)
    a[:4, e] = np.nan
    cases.append((a, lot, 2, date(2026, 6, 17), e))
    # (g) a flat trade: out at the 90th minute's close.
    a = path(200, 100.0, 0.0, 0.0005, qty=lot)
    cases.append((a, lot, 1, date(2026, 6, 18), 200))
    # (h) a fall to -70% that never reaches the disaster stop, then back: held (the research had no stop at all).
    a = path(e, 100.0, 0.0, 0.0005, qty=lot)
    a[:4, e:] = 100.0
    a[0, e + 10], a[1, e + 10], a[2, e + 10], a[3, e + 10] = 100.0, 100.0, 30.0, 35.0
    a[:4, e + 11:] = 40.0
    cases.append((a, lot, 1, date(2026, 6, 19), e))

    out_cases = []
    for (a, lot_, k, d, e) in cases:
        P = np.ascontiguousarray(a, dtype=np.float64)
        qty = float(lot_ * k)
        E, re_, rx, ef, xr, why = S7.simulate(P, e, SQ, STOP, -1.0, -1.0, -1.0, S6.NOSTEPS, 0.0, ARM * k, STEP * k, -1.0, 0.0, TMAX, 0, 0.0,
                                              qty, TK, 0.0, 1.0, 1.0)
        net = S6.net(np.array([re_]), np.array([rx]), np.array([qty]), S6.dn_of([d]), np.zeros(1, bool))[0]
        # the research with NO stop (the combo as priced): the same exit unless the disaster stop fired
        _, _, rx0, _, xr0, why0 = S7.simulate(P, e, SQ, -1.0, -1.0, -1.0, -1.0, S6.NOSTEPS, 0.0, ARM * k, STEP * k, -1.0, 0.0, TMAX, 0, 0.0,
                                              qty, TK, 0.0, 1.0, 1.0)
        r0 = e - 5
        n = 5 + 3 + TMAX + 2
        assert int(xr) < r0 + n
        out_cases.append(dict(day=str(d), lot=int(lot_), lots=int(k), e=int(e), r0=int(r0),
                              o=[f(x) for x in a[0][r0:r0 + n]], h=[f(x) for x in a[1][r0:r0 + n]],
                              l=[f(x) for x in a[2][r0:r0 + n]], c=[f(x) for x in a[3][r0:r0 + n]], v=[f(x) for x in a[4][r0:r0 + n]],
                              E=f(E), real_e=f(re_), real_x=f(rx), ef=int(ef), xr=int(xr), why=S6.REASONS[int(why)], net=f(net),
                              nostop_why=S6.REASONS[int(why0)], nostop_xr=int(xr0)))
    return dict(rule=dict(stop=STOP, rs_arm=ARM, rs_step=STEP, tmax=TMAX, tk=TK, sq=SQ), cases=out_cases)


def gate_fixture():
    import features as F
    rng = np.random.default_rng(1017)
    cases = []
    for i in range(60):
        c = 25000.0 * np.exp(np.cumsum(rng.normal(0, 0.0007, 375)))
        c = np.round(c, 2)
        if i % 3 == 0:
            c[rng.random(375) < 0.08] = np.nan               # missing minutes
        if i % 7 == 0:
            c[100:110] = np.nan                               # a feed gap of 10 minutes
        t = int(rng.choice([0, 3, 4, 5, 6, 9, 24, 104, 107, 109, 112, 200, 354]))
        side = int(rng.choice([1, -1]))
        cases.append(dict(t=t, side=side, c=[f(x) for x in c[:t + 1]], ret5=f(F.ret_dir(c, t, 5, side))))
    return dict(threshold=0.0010168349798553855, cases=cases)


class _Enc(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, np.ndarray):
            return [f(x) for x in o]
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return f(o)
        return super().default(o)


if what == "kotlin":
    sys.stdout.write(kotlin_source())
else:
    out = {"model": model_fixture, "features": features_fixture, "exit": exit_fixture, "gate": gate_fixture}[what]()
    json.dump(out, sys.stdout, separators=(",", ":"), cls=_Enc)
