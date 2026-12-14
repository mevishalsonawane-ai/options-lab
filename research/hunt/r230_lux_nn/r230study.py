"""R230 study (PREREG.md): all 306 R229 LuxAlgo items at once, combined by a neural network (and, as baselines, a linear
model and a plain vote), trained walk-forward on the index's direction, traded as ATM option buys on NIFTY + SENSEX under
R218's account rules, priced by R220's engine.

    python3 research/hunt/r230_lux_nn/r230study.py fit      # walk-forward models -> ~/.cache/iraalgo/r230/pred_*.npz
    python3 research/hunt/r230_lux_nn/r230study.py run      # pricing, BH, top 10 eight tests -> results/

Walk-forward: for each test year Y in 2022 - 2026 a model is trained on every decision row of BOTH indices on days before
1 Jan Y less 5 trading days (embargo; every label ends the same day, so no label reaches the test year), and predicts
only Y. 2021 (Aug - Dec) is training data only and is never traded. Signal source: the index (R229's items); the option
is bought ATM; exits on the premium plus a time exit at the label's horizon. Plain-English notes, 14 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import time
import types
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
for p in (str(HERE), str(HUNT / "r229_luxalgo"), str(HUNT / "r220_online_backtest"), str(HUNT / "r218_small_account"),
          str(HUNT.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220ind as I  # noqa: E402
import r220study as ST  # noqa: E402
import r230feat as F  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CACHE = F.OUT
UNDS = F.UNDS
TEST_YEARS = (2022, 2023, 2024, 2025, 2026)
WF_BLOCKS = (2023, 2024, 2025, 2026)           # the variant pick needs an earlier out-of-sample year
EMBARGO = 5
MODELS = ("logreg", "mlp64", "mlp128x64")       # ordered by capacity (the neighbour axis)
HS = (15, 30)
QS = (0.90, 0.95, 0.98)
SEEDS = (11, 12, 13)
STOPS, TGTS = ST.STOPS, ST.TGTS
OOS = tuple(str(y) for y in TEST_YEARS)
CAP0, FLOOR = ST.CAP0, ST.FLOOR


# ================================================================================================ data
def load():
    z = np.load(CACHE / "feat.npz")
    out = {}
    for u in UNDS:
        X = z[f"X_{u}"]
        nd, nr, k = X.shape
        days = z[f"days_{u}"]
        yr = np.array([date.fromordinal(int(d)).year for d in days])
        tod = np.broadcast_to((z["dec_rows"] / 375.0)[None, :], (nd, nr))
        out[u] = dict(X=X, days=days, year=yr, tod=tod, y={h: z[f"y{h}_{u}"] for h in HS})
    return out, z["dec_rows"], list(z["items"])


def design(D, u):
    """Flat rows (nd * nr, n_items + 2): the item features, time of day, index id."""
    d = D[u]
    nd, nr, k = d["X"].shape
    X = np.concatenate([d["X"].reshape(nd * nr, k), d["tod"].reshape(-1, 1).astype(np.float32),
                        np.full((nd * nr, 1), UNDS.index(u), np.float32)], 1)
    return X


def train_cut(D, Y: int) -> int:
    """The last day ordinal allowed in training for test year Y: 5 trading days (either index's calendar) before 1 Jan Y."""
    cal = sorted(set(np.concatenate([D[u]["days"] for u in UNDS]).tolist()))
    before = [d for d in cal if d < date(Y, 1, 1).toordinal()]
    return before[-EMBARGO - 1]


# ================================================================================================ the models
def _fit_predict(model: str, Xtr, ytr, Xte, seed: int):
    from sklearn.linear_model import LogisticRegression
    from sklearn.neural_network import MLPClassifier
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    A, B = (Xtr - mu) / sd, (Xte - mu) / sd
    if model == "logreg":
        m = LogisticRegression(C=1.0, max_iter=1000)
    else:
        hid = (64,) if model == "mlp64" else (128, 64)
        m = MLPClassifier(hidden_layer_sizes=hid, alpha=1e-3, batch_size=512, learning_rate_init=1e-3, max_iter=100,
                          early_stopping=True, validation_fraction=0.1, n_iter_no_change=8, random_state=seed)
    m.fit(A, ytr)
    cls = list(m.classes_)
    def edge(P):
        return P[:, cls.index(1)] - P[:, cls.index(-1)]
    return edge(m.predict_proba(A)).astype(np.float32), edge(m.predict_proba(B)).astype(np.float32)


def _job(model, h, Y, seed):
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    D, _, _ = load()
    cut = train_cut(D, Y)
    Xtr, ytr, Xte, idx_te = [], [], [], {}
    for u in UNDS:
        d = D[u]
        X = design(D, u)
        y = d["y"][h].reshape(-1)
        dd = np.repeat(d["days"], X.shape[0] // len(d["days"]))
        tr = (dd <= cut) & (y != -9)
        Xtr.append(X[tr]); ytr.append(y[tr])
        te = np.repeat(d["year"], X.shape[0] // len(d["days"])) == Y
        idx_te[u] = np.flatnonzero(te)
        Xte.append(X[te])
    Xtr, ytr = np.concatenate(Xtr), np.concatenate(ytr)
    assert len(Xtr) and max(int(D[u]["days"].max()) for u in UNDS) > cut
    etr, ete = _fit_predict(model, Xtr, ytr, np.concatenate(Xte), seed)
    out, k = {}, 0
    for u in UNDS:
        n = len(idx_te[u])
        out[u] = (idx_te[u], ete[k:k + n])
        k += n
    return dict(model=model, h=h, Y=Y, seed=seed, cut=cut, n_train=len(Xtr), edge_train=etr, test=out)


def cmd_fit(n_jobs=4):
    from joblib import Parallel, delayed
    CACHE.mkdir(parents=True, exist_ok=True)
    jobs = [(m, h, Y, s) for m in MODELS for h in HS for Y in TEST_YEARS for s in (SEEDS if m != "logreg" else SEEDS[:1])]
    t0 = time.time()
    res = Parallel(n_jobs=n_jobs, verbose=5)(delayed(_job)(*j) for j in jobs)
    D, dec_rows, _ = load()
    for m in MODELS:
        for h in HS:
            blob, meta = {}, {}
            for u in UNDS:
                nd, nr = D[u]["X"].shape[:2]
                blob[f"edge_{u}"] = np.full(nd * nr, np.nan, np.float32)
            for Y in TEST_YEARS:
                rs = [r for r in res if r["model"] == m and r["h"] == h and r["Y"] == Y]
                for u in UNDS:
                    ii = rs[0]["test"][u][0]
                    blob[f"edge_{u}"][ii] = np.mean([r["test"][u][1] for r in rs], 0)
                etr = np.mean([r["edge_train"] for r in rs], 0)
                for q in QS:
                    blob[f"thr_{Y}_{int(q * 100)}"] = np.float32(np.quantile(np.abs(etr), q))
                meta[str(Y)] = dict(cut=str(date.fromordinal(rs[0]["cut"])), n_train=rs[0]["n_train"], seeds=len(rs))
            np.savez_compressed(CACHE / f"pred_{m}_h{h}.npz", **blob)
            (CACHE / f"pred_{m}_h{h}.json").write_text(json.dumps(meta))
    print("fit done", round(time.time() - t0), "s", flush=True)


def vote_preds(D, h):
    """Baseline: the plain sum of all item features (no learning); its threshold = the q-quantile of |sum| on the same
    training days the models use."""
    blob = {}
    for u in UNDS:
        blob[f"edge_{u}"] = D[u]["X"].sum(-1).reshape(-1).astype(np.float32)
    for Y in TEST_YEARS:
        cut = train_cut(D, Y)
        a = np.concatenate([np.abs(blob[f"edge_{u}"][np.repeat(D[u]["days"], D[u]["X"].shape[1]) <= cut]) for u in UNDS])
        for q in QS:
            blob[f"thr_{Y}_{int(q * 100)}"] = np.float32(np.quantile(a, q))
    for u in UNDS:                                      # only test years are traded
        yy = np.repeat(D[u]["year"], D[u]["X"].shape[1])
        blob[f"edge_{u}"][~np.isin(yy, TEST_YEARS)] = np.nan
    return blob


# ================================================================================================ entries
def entries(D, dec_rows, blob, q, h) -> dict:
    """Per index: an entry at decision row d where |edge| >= that year's training threshold; side = sign(edge); a time
    exit h minutes after the fill (the label's horizon)."""
    out = {}
    for u in UNDS:
        nd, nr = D[u]["X"].shape[:2]
        e = blob[f"edge_{u}"].reshape(nd, nr)
        thr = np.full(nd, np.inf, np.float32)
        for Y in TEST_YEARS:
            thr[D[u]["year"] == Y] = blob[f"thr_{Y}_{int(q * 100)}"]
        hit = np.isfinite(e) & (np.abs(e) >= thr[:, None])
        i, j = np.nonzero(hit)
        ev = I.Ev(i, dec_rows[j], np.sign(e[i, j]).astype(np.int64), None, (int(dec_rows[0]), int(dec_rows[-1])))
        out[u] = I.exits(ST.ctx(u), ev, tstop=h)
    return out


SETS: dict = {}
_EV: dict = {}


def variants():
    V = []
    for sid, models in (("R230-NN", MODELS), ("R230-VOTE", ("vote",))):
        si = 0
        for mi, m in enumerate(models):
            for hi, h in enumerate(HS):
                for qi, q in enumerate(QS):
                    p = dict(model=m, h=h, q=q)
                    SETS[(sid, si)] = p
                    pc = (mi, hi, qi) if sid == "R230-NN" else (hi, qi)
                    for st in STOPS:
                        for tg in TGTS:
                            v = dict(sid=sid, si=si, p=p, stop=st, tgt=tg, cell=pc + (STOPS.index(st), TGTS.index(tg)))
                            v["id"] = f"{sid}|{ST.ptxt(p)}|stop{int(st * 100)}|tgt{'none' if tg is None else int(tg * 100)}"
                            V.append(v)
                    si += 1
    return V


def _install(D, dec_rows):
    blobs = {}

    def signals(sid, si):
        if (sid, si) not in _EV:
            p = SETS[(sid, si)]
            key = (p["model"], p["h"])
            if key not in blobs:
                blobs[key] = vote_preds(D, p["h"]) if p["model"] == "vote" else dict(np.load(CACHE / f"pred_{p['model']}_h{p['h']}.npz"))
            _EV[(sid, si)] = entries(D, dec_rows, blobs[key], p["q"], p["h"])
        return _EV[(sid, si)]
    ST.signals = signals
    ST.SG = types.SimpleNamespace(STRATS={}, NOT_TESTABLE=())
    ST.EXPIRY_FAM, ST.LATE_FAM = (), ()
    ST.WF_BLOCKS = WF_BLOCKS


# ================================================================================================ look-ahead
def feature_lookahead(n_slices=4, span=30, seed=230) -> dict:
    """Every item's decayed feature on real 30-session slices: all index minutes (and lake context) after a random cut
    replaced by noise (R220's _entries_on noise); no feature value at a decision row at or before the cut may change."""
    import r220data as DA
    import r229sig as SG
    SG.load_all()
    ids, params = F.items(), F.item_params()
    rng = np.random.default_rng(seed)
    checked = changed = 0
    bad = set()
    for _ in range(n_slices):
        u = UNDS[int(rng.integers(0, 2))]
        m = DA.market(u)
        cx = ST.ctx(u)
        a = int(rng.integers(0, len(m.days) - span))
        sl = slice(a, a + span)
        k, r = int(rng.integers(5, span)), int(rng.integers(20, 330))
        idx = np.array(m.idx[sl], float)
        ex = {kk: np.array(v[sl], float) for kk, v in cx.x.items()}
        z = idx.copy()
        nz = np.random.default_rng(int(rng.integers(0, 10 ** 9)))
        mu, sg = np.nanmean(idx[:, 3]), np.nanstd(idx[:, 3]) + 1.0
        noise = mu + sg * nz.normal(size=idx[:, 3].shape)
        for qq in range(4):
            z[k, qq, r + 1:] = noise[k, r + 1:]
            z[k + 1:, qq] = noise[k + 1:]
        av = np.array(cx.atmvol[sl], float)
        ez, avz = {kk: v.copy() for kk, v in ex.items()}, av.copy()
        for a2 in list(ez.values()) + [avz]:
            nzz = np.nanmean(a2) + (np.nanstd(a2) + 1.0) * nz.normal(size=a2.shape)
            if a2.ndim == 2:
                a2[k, r + 1:] = nzz[k, r + 1:]
            a2[k + 1:] = nzz[k + 1:]
        c0 = I.Ctx(idx, m.days[sl], m.exp[sl], ex, u, av)
        c1 = I.Ctx(z, m.days[sl], m.exp[sl], ez, u, avz)
        A = F.build_index(c0, ids, params)
        B = F.build_index(c1, ids, params)
        okrows = np.zeros(A.shape[:2], bool)
        okrows[:k] = True
        okrows[k, F.DEC_ROWS <= r] = True
        diff = np.abs(A[okrows] - B[okrows]).max(0) > 1e-6
        checked += len(ids)
        changed += int(diff.sum())
        bad |= {ids[q] for q in np.flatnonzero(diff)}
    return dict(checked=checked, changed=changed, items_changed=sorted(bad))


# ================================================================================================ run
def cmd_run():
    RES.mkdir(parents=True, exist_ok=True)
    D, dec_rows, ids = load()
    _install(D, dec_rows)
    V = variants()
    assert len(V) == 216, len(V)
    cal = ST.calendar()
    rows, trades = [], {}
    by_set = {}
    for v in V:
        by_set.setdefault((v["sid"], v["si"]), []).append(v)
    for (sid, si), vs in by_set.items():
        c = ST.pack(sid, si)
        for v in vs:
            tr = ST.run_variant(c, v["stop"], v["tgt"])
            trades[v["id"]] = tr
            r = ST.summarise(v, tr, cal)
            r.update(model=v["p"]["model"], h=v["p"]["h"], qthr=v["p"]["q"])     # qthr: the call threshold (q is BH's)
            r["years_profit_oos"] = int(sum(r[f"y_{y}"] > 0 for y in OOS))
            rows.append(r)
        print(sid, SETS[(sid, si)], len(c["e"]), rows[-1]["trades"], rows[-1]["net2"], flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    pd.to_pickle(trades, CACHE / "trades.pkl")
    pd.to_pickle(rows, CACHE / "rows.pkl")
    finish(V, rows, trades, cal)


def cmd_finish():
    """Re-score from the saved pricing (no new option price): rows get qthr from their variant."""
    D, dec_rows, _ = load()
    _install(D, dec_rows)
    V = variants()
    Vb = {v["id"]: v for v in V}
    rows = pd.read_pickle(CACHE / "rows.pkl")
    for r in rows:
        r["qthr"] = Vb[r["id"]]["p"]["q"]
    finish(V, rows, pd.read_pickle(CACHE / "trades.pkl"), ST.calendar())


def rank_key(r):
    return (-r["years_profit_oos"], r["q"], -r["net2"])


def finish(V, rows, trades, cal):
    by_id = {r["id"]: r for r in rows}
    Vb = {v["id"]: v for v in V}
    wf = ST.walk_forward(V, trades, cal)
    look = feature_lookahead()
    top = sorted(rows, key=rank_key)[:10]
    top_out = []
    for k, r in enumerate(top):
        v = Vb[r["id"]]
        tr = trades[v["id"]]
        mc = RB.mc_days(ST.day_series(tr, cal), start_capital=CAP0, floor=FLOOR)
        tw = ST.twins(v, tr)
        grid = {w["cell"]: by_id[w["id"]]["net2"] for w in V if w["sid"] == v["sid"]}
        conds = dict(
            every_oos_year_profit_2x=r["years_profit_oos"] == len(OOS),
            costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
            walk_forward_every_block=bool(wf[v["sid"]]["all_blocks_profit"]),
            ruin_under_10pct=bool(mc["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(r["p"] < 0.05),
            twin_p_lt_005=bool(tw["p"] < 0.05),
            bh_q_lt_010=bool(r["q"] < 0.10),
            neighbours_profit=bool(RB.neighbours_ok(grid, v["cell"])),
            lookahead_clean=bool(look["changed"] == 0 and look["checked"] > 0),
        )
        nbs = {w["id"]: by_id[w["id"]]["net2"] for w in V if w["sid"] == v["sid"] and _one_step(w["cell"], v["cell"])}
        top_out.append(dict(rank=k + 1, **r, mc=mc, twins=tw, walk_forward=wf[v["sid"]], neighbours=nbs, conds=conds,
                            passed=bool(all(conds.values()))))
        print("top", k + 1, r["id"], r["years_profit_oos"], r["net2"], r["q"], tw["p"], mc["p_hit_floor"], conds, flush=True)
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if not isinstance(w, (list, tuple)) else f"{w[0]}:{w[1]}")
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df.drop(columns=["si"]).to_csv(f, index=False)
    meta = {f"{m}_h{h}": json.loads((CACHE / f"pred_{m}_h{h}.json").read_text()) for m in MODELS for h in HS}
    best_model = (df.sort_values(["years_profit_oos", "q", "net2"], ascending=[False, True, False])
                  .groupby(["model", "h"]).head(1)[["model", "h", "qthr", "q", "id", "trades", "win", "net2", "years_profit_oos", "ruin"]])
    summ = dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), variants=len(rows), items=len(F.items()),
                calendar_days=len(cal), profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
                every_oos_year_2x=int((df.years_profit_oos == len(OOS)).sum()), q_lt_010=int((df.q < 0.10).sum()),
                min_q=float(df.q.min()), min_p=float(df.p.min()), ruin_lt_010=int((df.ruin < 0.10).sum()),
                by_year_profitable={y: int((df[f"y_{y}"] > 0).sum()) for y in OOS},
                years_profit_oos_hist={str(k): int(v) for k, v in df.years_profit_oos.value_counts().sort_index().items()},
                by_model={f"{m}_h{h}": dict(profitable=int(((df.model == m) & (df.h == h) & (df.net2 > 0)).sum()),
                                            best_net2=int(df[(df.model == m) & (df.h == h)].net2.max()))
                          for m in MODELS + ("vote",) for h in HS},
                best_per_model=best_model.to_dict(orient="records"),
                wf_all_blocks=[s for s, w in wf.items() if w["all_blocks_profit"]], any_passed=any(t["passed"] for t in top_out),
                passed=[t["id"] for t in top_out if t["passed"]], lookahead=look, train=meta)
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "top10.json").write_text(json.dumps(dict(rank_rule="out-of-sample years profitable at 2x (desc), BH q (asc), 2x net (desc)",
                                                    top=top_out), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    print(json.dumps({k: v for k, v in summ.items() if k not in ("train", "best_per_model")}, indent=1, default=str))


def _one_step(a, b):
    d = [k for k in range(len(a)) if a[k] != b[k]]
    return len(d) == 1 and abs(a[d[0]] - b[d[0]]) == 1


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"fit": cmd_fit, "run": cmd_run, "finish": cmd_finish}.get(a, lambda: sys.exit(__doc__))()
