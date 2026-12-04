"""R220 study (PREREG.md): every variant of R219's trimmed grid (109 testable strategies, 2,196 variants) on NIFTY + SENSEX
index options, 1 lot, under R218's account rules, 2 Aug 2021 - 13 Nov 2026; one BH pass; the top 10 by the pre-registered
rank get the eight standard tests and their neighbours.

    python3 research/hunt/r220_online_backtest/r220study.py signals   # entry counts per setting (no option price read)
    python3 research/hunt/r220_online_backtest/r220study.py run       # -> results/all_variants.csv.gz, top10.json, ...

Signal source: the index (r220sig); the option is bought by the strike rule (ATM; S101 an OTM premium band); exits on
the premium (r220sim) plus each strategy's own index exit. Plain-English notes, 4 Dec 2026.
"""
from __future__ import annotations

import gzip
import itertools
import json
import sys
import time
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (str(HERE), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220data as DA  # noqa: E402
import r220ind as I  # noqa: E402
import r220sig as SG  # noqa: E402
import r220sim as SM  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
CAT = HERE.parent / "r219_online_strategies" / "catalog.json"
CACHE = DA.OUT
UNDS = DA.UNDS
STOPS = (0.2, 0.3, 0.4)
TGTS = (0.3, 0.6, None)
YEARS = tuple(str(y) for y in range(2021, 2027))
WF_BLOCKS = (2022, 2023, 2024, 2025, 2026)
EMBARGO = 5
MIN_TRAIN = 30
CAP0, FLOOR = 50_000.0, 25_000.0
N_TWINS, TWIN_SEED = 200, 220
EXPIRY_FAM = ("S096", "S101", "S102", "S103")
LATE_FAM = ("S009", "S010")


# ================================================================================================ the grid
@lru_cache(maxsize=None)
def catalog() -> dict:
    return json.loads(CAT.read_text())


def settings(s: dict) -> list[dict]:
    """The strategy's signal settings: every combination of param_grid_trimmed, a parameter missing from it held at the
    first value of param_grid (R219's note)."""
    base = {k: v[0] for k, v in s["param_grid"].items()}
    keys = list(s["param_grid_trimmed"])
    out = []
    for combo in itertools.product(*[s["param_grid_trimmed"][k] for k in keys]):
        p = dict(base)
        p.update(dict(zip(keys, combo)))
        out.append(p)
    return out


def ptxt(p: dict) -> str:
    return ",".join(f"{k}={json.dumps(v, separators=(',', ':'))}" for k, v in p.items())


def variants() -> list[dict]:
    out = []
    for s in catalog()["strategies"]:
        if s["testable_with_our_data"] == "no":
            continue
        keys = list(s["param_grid_trimmed"])
        for si, p in enumerate(settings(s)):
            cellp = tuple(s["param_grid_trimmed"][k].index(p[k]) for k in keys)
            for st in STOPS:
                for tg in TGTS:
                    v = dict(sid=s["id"], si=si, p=p, stop=st, tgt=tg, cell=cellp + (STOPS.index(st), TGTS.index(tg)))
                    v["id"] = f"{s['id']}|{ptxt(p)}|stop{int(st * 100)}|tgt{'none' if tg is None else int(tg * 100)}"
                    out.append(v)
    return out


def neighbours(V: list, v: dict) -> list:
    out = []
    for w in V:
        if w["sid"] != v["sid"]:
            continue
        d = [k for k in range(len(v["cell"])) if w["cell"][k] != v["cell"][k]]
        if len(d) == 1 and abs(w["cell"][d[0]] - v["cell"][d[0]]) == 1:
            out.append(w)
    return out


# ================================================================================================ contexts and candidates
@lru_cache(maxsize=None)
def ctx(und: str) -> I.Ctx:
    m = DA.market(und)
    return I.Ctx(m.idx, m.days, m.exp, m.extras, und, atmvol(m))


def atmvol(m) -> np.ndarray:
    """Per day and minute: CE + PE volume at the strike nearest the index close (NaN where either is missing)."""
    nd = len(m.days)
    out = np.full((nd, DA.N), np.nan)
    C = m.idx[:, 3]
    for i in range(nd):
        if not m.hasopt[i]:
            continue
        k = np.round(C[i] / m.step) * m.step
        for K in np.unique(k[np.isfinite(k)]):
            rc, rp = m.row(i, 0, K), m.row(i, 1, K)
            if rc < 0 or rp < 0:
                continue
            mm = k == K
            out[i, mm] = m.P[rc, 4, mm] + m.P[rp, 4, mm]
    return out


_SIG = {}


def signals(sid: str, si: int) -> dict:
    key = (sid, si)
    if key not in _SIG:
        s = next(x for x in catalog()["strategies"] if x["id"] == sid)
        p = settings(s)[si]
        _SIG[key] = {u: SG.STRATS[sid](ctx(u), p) for u in UNDS}
    return _SIG[key]


def strike_for(close, side, step) -> float:
    if not np.isfinite(close):
        return np.nan
    return float(np.round(close / step) * step)


def band_strike(m, i, t, side, close, band):
    """S101: the OTM strike on the trade's side whose last premium close at or before minute t is inside the band,
    the one nearest the band's middle."""
    lo, hi = band
    best, bk = None, np.nan
    mid = (lo + hi) / 2
    for j in range(1, 13):
        K = (np.ceil(close / m.step) + j - 1) * m.step if side > 0 else (np.floor(close / m.step) - j + 1) * m.step
        if (side > 0 and K <= close) or (side < 0 and K >= close):
            continue
        r = m.row(i, 0 if side > 0 else 1, K)
        if r < 0:
            continue
        cc = m.P[r, 3, :t + 1]
        ok = np.isfinite(cc)
        if not ok.any():
            continue
        px = float(cc[ok][-1])
        if lo <= px <= hi and (best is None or abs(px - mid) < best):
            best, bk = abs(px - mid), K
    return bk


def pack(sid: str, si: int) -> dict:
    """The tradable candidates of one signal setting over both indices: the account's day / index rules, the strike,
    the option path (row of the market's P, or for S104 a two-day joined path), fill-from row t + 1, square-off row,
    index-exit row."""
    ev = signals(sid, si)
    expiry = sid in EXPIRY_FAM
    late = sid in LATE_FAM
    rows_ = []
    btst = any(e.kind == "btst" for e in ev.values())
    paths = []
    for uo, u in enumerate(UNDS):
        e = ev[u]
        m = DA.market(u)
        for k in range(len(e)):
            i, t, sd, xr = int(e["i"][k]), int(e["t"][k]), int(e["side"][k]), int(e["xrow"][k])
            if not m.hasopt[i] or (bool(m.exp[i]) != expiry):
                continue
            if t > I.LAST and not (late or btst):
                continue
            close = m.idx[i, 3, t]
            K = band_strike(m, i, t, sd, close, e.band) if e.band else strike_for(close, sd, m.step)
            if not np.isfinite(K):
                continue
            r = m.row(i, 0 if sd > 0 else 1, K)
            if r < 0:
                continue
            if btst:
                if i + 1 >= len(m.days) or not m.hasopt[i + 1]:
                    continue
                r2 = m.row(i + 1, 0 if sd > 0 else 1, K)
                if r2 < 0:
                    continue
                paths.append(np.concatenate([m.P[r], m.P[r2]], axis=1).astype(np.float64))
            own = float(e["own_tgt"][k]) if "own_tgt" in e else np.nan
            sq = SM.SQ_EXPIRY if expiry else (SM.BTST_EXIT if btst else SM.SQ_ROW)
            rows_.append((uo, int(m.days[i]), t, sd, K, r, t + 1, sq, xr, float(m.qty[i]), u == "SENSEX", own, i))
    cols = ["uo", "day", "t", "side", "strike", "rows", "e", "sq", "xrow", "qty", "bse", "own_tgt", "i"]
    a = list(zip(*rows_)) if rows_ else [[] for _ in cols]
    c = {k: np.asarray(v) for k, v in zip(cols, a)}
    for k, dt in (("uo", np.int64), ("day", np.int64), ("t", np.int64), ("side", np.int64), ("rows", np.int64),
                  ("e", np.int64), ("sq", np.int64), ("xrow", np.int64), ("i", np.int64)):
        c[k] = np.asarray(c[k], dt)
    for k in ("strike", "qty", "own_tgt"):
        c[k] = np.asarray(c[k], float)
    c["bse"] = np.asarray(c["bse"], bool)
    if not np.isfinite(c["own_tgt"]).any():
        c.pop("own_tgt")
    c["paths"] = np.stack(paths) if btst and paths else (np.zeros((0, 5, 750)) if btst else None)
    c["P"] = None
    return c


def price_cands(c: dict, stop, tgt, cost):
    """Prices a packed set: the rows of both markets live in two P arrays, so price per index and join."""
    if c.get("paths") is not None:
        return SM.price(c, stop, tgt, cost)
    out = {k: np.full(len(c["e"]), np.nan) for k in ("real_e", "real_x", "net")}
    out.update(ef=np.full(len(c["e"]), -1), xr=np.full(len(c["e"]), -1), why=np.zeros(len(c["e"]), int))
    for uo, u in enumerate(UNDS):
        m = c["uo"] == uo
        if not m.any():
            continue
        sub = {k: (v[m] if isinstance(v, np.ndarray) and v.ndim >= 1 and len(v) == len(m) else v) for k, v in c.items()}
        sub["P"] = DA.market(u).P
        r = SM.price(sub, stop, tgt, cost)
        for k in out:
            out[k][m] = r[k]
    return out


def run_variant(c: dict, stop, tgt) -> pd.DataFrame:
    r2 = price_cands(c, stop, tgt, "2x")
    r1 = price_cands(c, stop, tgt, "1x")
    assert (r1["xr"] == r2["xr"]).all()
    take = SM.walk(c["day"], c["t"], c["uo"], r2["ef"], r2["xr"], r2["net"])
    return pd.DataFrame(dict(day=c["day"][take], uo=c["uo"][take], side=c["side"][take], t=c["t"][take],
                             net2=r2["net"][take], net1=r1["net"][take], why=r2["why"][take],
                             real_e=r2["real_e"][take], qty=c["qty"][take]))


# ================================================================================================ statistics
def calendar() -> list:
    s = set()
    for u in UNDS:
        m = DA.market(u)
        s |= {int(d) for d, h in zip(m.days, m.hasopt) if h}
    return sorted(s)


def day_series(tr: pd.DataFrame, cal: list, col="net2") -> np.ndarray:
    s = tr.groupby("day")[col].sum()
    pos = {d: k for k, d in enumerate(cal)}
    out = np.zeros(len(cal))
    for d, x in s.items():
        out[pos[int(d)]] = x
    return out


def signflip_p(x, n=10_000, seed=2, chunk=10_000) -> float:
    """robust.sign_flip_p's null (random signs on |day P&L|, one-sided on the mean), chunked so it can run 200,000 flips."""
    x = np.asarray(x, float)
    if len(x) == 0 or not np.any(x):
        return 1.0
    if n <= chunk:
        return RB.sign_flip_p(x, n=n, seed=seed)
    rng = np.random.default_rng(seed)
    ax, mu, hit, done = np.abs(x), x.mean(), 0, 0
    while done < n:
        k = min(chunk, n - done)
        s = rng.choice((-1.0, 1.0), size=(k, len(x)))
        hit += int(((s * ax).mean(axis=1) >= mu).sum())
        done += k
    return float((1 + hit) / (n + 1))


def summarise(v: dict, tr: pd.DataFrame, cal: list, mc_n=1000) -> dict:
    yrs = np.array([date.fromordinal(int(d)).year for d in tr.day]) if len(tr) else np.zeros(0, int)
    r = dict(id=v["id"], sid=v["sid"], si=v["si"], stop=v["stop"], tgt=v["tgt"], trades=int(len(tr)))
    if len(tr):
        st = RB.stats(tr.net2.values, [date.fromordinal(int(d)) for d in tr.day])
        r.update(win=round(float((tr.net2 > 0).mean()), 4), net2=round(float(tr.net2.sum())), net1=round(float(tr.net1.sum())),
                 worst_trade=round(float(tr.net2.min())), worst_month=st["worst_month"], max_dd=st["max_dd"])
    else:
        r.update(win=None, net2=0, net1=0, worst_trade=None, worst_month=None, max_dd=0)
    for y in YEARS:
        m = yrs == int(y)
        r[f"n_{y}"] = int(m.sum())
        r[f"y_{y}"] = round(float(tr.net2[m].sum())) if m.any() else 0
    r["years_profit"] = int(sum(r[f"y_{y}"] > 0 for y in YEARS))
    for uo, u in enumerate(UNDS):
        m = tr.uo.values == uo if len(tr) else np.zeros(0, bool)
        r[f"net2_{u}"] = round(float(tr.net2[m].sum())) if len(tr) else 0
        r[f"n_{u}"] = int(m.sum()) if len(tr) else 0
    ds = day_series(tr, cal)
    r["ruin"] = RB.mc_days(ds, n=mc_n, start_capital=CAP0, floor=FLOOR)["p_hit_floor"] if len(tr) else 0.0
    p = signflip_p(ds)
    if p < 0.002:
        p = signflip_p(ds, n=200_000)
    r["p"] = p
    return r


def walk_forward(V, trades, cal) -> dict:
    """Per strategy, per block year Y: the variant with the best 2x net on the days before (5 trading days' embargo
    before 1 Jan Y; >= 30 trades) is scored on Y."""
    out = {}
    for sid in sorted({v["sid"] for v in V}):
        fv = [v for v in V if v["sid"] == sid]
        res = {}
        for Y in WF_BLOCKS:
            start = date(Y, 1, 1).toordinal()
            before = [d for d in cal if d < start]
            cut = before[-EMBARGO]
            best, key = None, None
            for v in fv:
                tr = trades[v["id"]]
                m = tr.day.values < cut
                if m.sum() < MIN_TRAIN:
                    continue
                kk = (round(float(tr.net2.values[m].sum()), 2), -int(m.sum()))
                if key is None or kk > key:
                    best, key = v, kk
            if best is None:
                res[str(Y)] = dict(pick=None, net=None, trades=0)
                continue
            tr = trades[best["id"]]
            yy = np.array([date.fromordinal(int(d)).year for d in tr.day])
            m = yy == Y
            res[str(Y)] = dict(pick=best["id"], train_net=key[0], net=round(float(tr.net2.values[m].sum())),
                               net_1x=round(float(tr.net1.values[m].sum())), trades=int(m.sum()))
        res["all_blocks_profit"] = all((res[str(Y)]["net"] or 0) > 0 for Y in WF_BLOCKS)
        out[sid] = res
    return out


# ================================================================================================ twins and look-ahead
def twins(v: dict, tr: pd.DataFrame, n=N_TWINS, seed=TWIN_SEED) -> dict:
    """Random-entry twins: each real trade replaced by one on the same day and index, the decision minute uniform in the
    strategy's entry window, the side at random, the same strike rule (ATM; S101 its band) and the same premium stop /
    target and square-off (no index exit); 2x, summed. p = robust.twin_p."""
    rng = np.random.default_rng(seed)
    ev = signals(v["sid"], v["si"])
    lo, hi = next(iter(ev.values())).win
    band = next(iter(ev.values())).band
    btst = next(iter(ev.values())).kind == "btst"
    expiry = v["sid"] in EXPIRY_FAM
    sums = []
    k = len(tr)
    for _ in range(n):
        rows = []
        for d, uo in zip(tr.day.values, tr.uo.values):
            u = UNDS[int(uo)]
            m = DA.market(u)
            i = m.day_index(int(d))
            for _try in range(6):
                t = int(rng.integers(max(lo, 0), hi + 1))
                sd = 1 if rng.random() < 0.5 else -1
                close = m.idx[i, 3, t]
                K = band_strike(m, i, t, sd, close, band) if band else strike_for(close, sd, m.step)
                if not np.isfinite(K):
                    continue
                r = m.row(i, 0 if sd > 0 else 1, K)
                if r < 0:
                    continue
                if btst:
                    r2 = m.row(i + 1, 0 if sd > 0 else 1, K) if i + 1 < len(m.days) else -1
                    if r2 < 0:
                        continue
                    path = np.concatenate([m.P[r], m.P[r2]], axis=1).astype(np.float64)
                else:
                    path = None
                if not np.isfinite(m.P[r, 0, t + 1:t + 4]).any():
                    continue
                sq = SM.SQ_EXPIRY if expiry else (SM.BTST_EXIT if btst else SM.SQ_ROW)
                rows.append((int(uo), int(d), t, r, sq, float(m.qty[i]), u == "SENSEX", path))
                break
        if not rows:
            sums.append(0.0)
            continue
        uo, d, t, r, sq, q, b, pth = zip(*rows)
        c = dict(uo=np.array(uo), day=np.array(d, np.int64), e=np.array(t, np.int64) + 1, sq=np.array(sq, np.int64),
                 xrow=np.full(len(t), -1, np.int64), qty=np.array(q), bse=np.array(b, bool), rows=np.array(r, np.int64),
                 paths=np.stack(pth) if btst else None, P=None)
        res = price_cands(c, v["stop"], v["tgt"], "2x")
        sums.append(float(np.nansum(res["net"])))
    real = float(tr.net2.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))), trades=k)


def lookahead(sid: str, per=4, seed=7, span=30) -> dict:
    """Scramble guard on a strategy's every setting: on a 30-session slice, every index minute (and the lake context)
    after a random cut is replaced by noise; no entry at or before the cut may change (robust.scramble_guard's rule)."""
    rng = np.random.default_rng(seed)
    s = next(x for x in catalog()["strategies"] if x["id"] == sid)
    checked = changed = 0
    for p in settings(s):
        for _ in range(per):
            u = UNDS[int(rng.integers(0, 2))]
            m = DA.market(u)
            cx = ctx(u)
            a = int(rng.integers(0, len(m.days) - span))
            sl = slice(a, a + span)
            k = int(rng.integers(5, span))
            r = int(rng.integers(0, DA.N))
            base = _entries_on(sid, p, m, cx, sl, None)
            for tr in range(2):
                got = _entries_on(sid, p, m, cx, sl, (k, r, int(rng.integers(0, 10 ** 9))))
                b0 = [x for x in base if (x[0], x[1]) <= (k, r)]
                g0 = [x for x in got if (x[0], x[1]) <= (k, r)]
                checked += 1
                if b0 != g0:
                    changed += 1
    return dict(checked=checked, changed=changed)


def _entries_on(sid, p, m, cx, sl, cut):
    idx = np.array(m.idx[sl], float)
    ex = {k: (np.array(v[sl], float)) for k, v in cx.x.items()}
    av = None if cx.atmvol is None else np.array(cx.atmvol[sl], float)
    if cut is not None:
        k, r, sd = cut
        rng = np.random.default_rng(sd)

        def noise(a, shape_ok=True):
            f = a.reshape(a.shape[0], -1) if a.ndim > 1 else a
            mu, sg = np.nanmean(a), np.nanstd(a) + 1.0
            return mu + sg * rng.normal(size=a.shape)

        nz = noise(idx[:, 3])
        for q in range(4):
            x = idx[:, q]
            z = nz + rng.normal(size=nz.shape) * 0.1
            x[k, r + 1:] = z[k, r + 1:]
            x[k + 1:] = z[k + 1:]
        for name, a in ex.items():
            z = noise(a)
            if a.ndim == 2:
                a[k, r + 1:] = z[k, r + 1:]
                a[k + 1:] = z[k + 1:]
            else:
                a[k + 1:] = z[k + 1:]
        if av is not None:
            z = noise(av)
            av[k, r + 1:] = z[k, r + 1:]
            av[k + 1:] = z[k + 1:]
    c = I.Ctx(idx, m.days[sl], m.exp[sl], ex, m.und if hasattr(m, "und") else "NIFTY", av)
    with np.errstate(all="ignore"):
        e = SG.STRATS[sid](c, p)
    return sorted(zip(e["i"].tolist(), e["t"].tolist(), e["side"].tolist()))


# ================================================================================================ the commands
def cmd_signals():
    """Entry counts per signal setting (index only: no option price is read)."""
    out = {}
    t0 = time.time()
    for s in catalog()["strategies"]:
        if s["testable_with_our_data"] == "no":
            continue
        for si, _ in enumerate(settings(s)):
            ev = signals(s["id"], si)
            out[f"{s['id']}#{si}"] = {u: len(ev[u]) for u in UNDS}
        print(s["id"], {k: v for k, v in out.items() if k.startswith(s["id"])}, round(time.time() - t0), flush=True)
    (CACHE / "signal_counts.json").write_text(json.dumps(out, indent=0))


def cmd_run():
    RES.mkdir(parents=True, exist_ok=True)
    V = variants()
    assert len(V) == 2196, len(V)
    cal = calendar()
    rows, trades = [], {}
    t0 = time.time()
    by_set = {}
    for v in V:
        by_set.setdefault((v["sid"], v["si"]), []).append(v)
    for n, ((sid, si), vs) in enumerate(by_set.items()):
        c = pack(sid, si)
        for v in vs:
            tr = run_variant(c, v["stop"], v["tgt"])
            trades[v["id"]] = tr
            rows.append(summarise(v, tr, cal))
        _SIG.pop((sid, si), None)
        if n % 10 == 0:
            print(n, sid, si, len(c["e"]), rows[-1]["trades"], rows[-1]["net2"], round(time.time() - t0), flush=True)
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    pd.to_pickle(trades, CACHE / "trades.pkl")
    pd.to_pickle(rows, CACHE / "rows.pkl")
    finish(V, rows, trades, cal)


def rank_key(r):
    return (-r["years_profit"], r["q"], -r["net2"])


def finish(V, rows, trades, cal):
    by_id = {r["id"]: r for r in rows}
    wf = walk_forward(V, trades, cal)
    ranked = sorted(rows, key=rank_key)
    top = ranked[:10]
    Vb = {v["id"]: v for v in V}
    look_cache = {}
    top_out = []
    for k, r in enumerate(top):
        v = Vb[r["id"]]
        tr = trades[v["id"]]
        ds = day_series(tr, cal)
        mc = RB.mc_days(ds, start_capital=CAP0, floor=FLOOR)
        mc1 = RB.mc_days(day_series(tr, cal, "net1"), start_capital=CAP0, floor=FLOOR)
        tw = twins(v, tr)
        nb = neighbours(V, v)
        grid = {Vb[x["id"]]["cell"]: x["net2"] for x in rows if x["sid"] == v["sid"]}
        if v["sid"] not in look_cache:
            look_cache[v["sid"]] = lookahead(v["sid"])
        lk = look_cache[v["sid"]]
        conds = dict(
            every_year_profit_2x=r["years_profit"] == len(YEARS),
            costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
            walk_forward_every_block=bool(wf[v["sid"]]["all_blocks_profit"]),
            ruin_under_10pct=bool(mc["p_hit_floor"] < 0.10),
            signflip_p_lt_005=bool(r["p"] < 0.05),
            twin_p_lt_005=bool(tw["p"] < 0.05),
            bh_q_lt_010=bool(r["q"] < 0.10),
            neighbours_profit=bool(RB.neighbours_ok(grid, v["cell"])),
            lookahead_clean=bool(lk["changed"] == 0),
        )
        top_out.append(dict(rank=k + 1, **r, mc=mc, mc_1x=mc1, twins=tw, walk_forward=wf[v["sid"]],
                            neighbours={x["id"]: by_id[x["id"]]["net2"] for x in nb}, lookahead=lk, conds=conds,
                            passed=bool(all(conds.values())), name=_name(v["sid"]),
                            exits={str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))}))
        print("top", k + 1, r["id"], r["years_profit"], r["net2"], r["q"], tw["p"], mc["p_hit_floor"], conds, flush=True)
    # look-ahead on every strategy (one cut per setting) for the record
    look_all = {}
    for s in catalog()["strategies"]:
        if s["testable_with_our_data"] != "no":
            look_all[s["id"]] = look_cache.get(s["id"]) or lookahead(s["id"], per=1, seed=11)
    write_outputs(V, rows, top_out, wf, look_all, cal)


def _name(sid):
    return next(x["name"] for x in catalog()["strategies"] if x["id"] == sid)


def write_outputs(V, rows, top_out, wf, look_all, cal):
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if w is None else f"{w[0]}:{w[1]}")
    df["name"] = df.sid.map(_name)
    cols = ["id", "sid", "name", "si", "stop", "tgt", "trades", "win", "net1", "net2"] + [f"y_{y}" for y in YEARS] + \
        [f"n_{y}" for y in YEARS] + ["years_profit", "worst_trade", "worst_month", "max_dd", "ruin", "p", "q",
                                     "net2_NIFTY", "n_NIFTY", "net2_SENSEX", "n_SENSEX"]
    df = df[cols].sort_values(["sid", "si", "stop", "tgt"], key=lambda s: s.fillna(9) if s.name == "tgt" else s)
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df.to_csv(f, index=False)
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        variants=len(rows), strategies=int(df.sid.nunique()), calendar_days=len(cal),
        profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
        every_year_2x=int((df.years_profit == len(YEARS)).sum()),
        q_lt_010=int((df.q < 0.10).sum()), min_q=float(df.q.min()), min_p=float(df.p.min()),
        ruin_lt_010=int((df.ruin < 0.10).sum()),
        by_year_profitable={y: int((df[f"y_{y}"] > 0).sum()) for y in YEARS},
        by_year_traded={y: int((df[f"n_{y}"] > 0).sum()) for y in YEARS},
        years_profit_hist={str(k): int(v) for k, v in df.years_profit.value_counts().sort_index().items()},
        wf_all_blocks=[s for s, w in wf.items() if w["all_blocks_profit"]],
        any_passed=any(t["passed"] for t in top_out),
        lookahead_all={"checked": sum(x["checked"] for x in look_all.values()),
                       "changed": sum(x["changed"] for x in look_all.values()),
                       "by_strategy_changed": {k: x["changed"] for k, x in look_all.items() if x["changed"]}},
        not_testable=list(SG.NOT_TESTABLE),
    )
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "top10.json").write_text(json.dumps(dict(rank_rule="years profitable at 2x (desc), BH q (asc), 2x net (desc)",
                                                    top=top_out), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    print(json.dumps({k: v for k, v in summ.items() if k != "lookahead_all"}, indent=1, default=str))


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    {"signals": cmd_signals, "run": cmd_run}.get(a, lambda: sys.exit(__doc__))()
