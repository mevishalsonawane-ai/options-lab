"""R226 study (PREREG.md): every PyneCore run's trades mapped to NIFTY / SENSEX option buys and priced with R220's
simulator under R218's account rules, 2 Aug 2021 - 13 Nov 2026; one BH pass over all 45,144 variants; the top 10 by
R220's rank get the eight standard tests.

    python3 -I research/hunt/r226_pynecore/r226study.py run [workers]   # -> results/all_variants.csv.gz, top10.json, ...
    python3 -I research/hunt/r226_pynecore/r226study.py strategies    # -> results/top10_strategies.json (Amendment E)

Signal source: the index (PyneCore on index bars); the option is bought by the strike rule (ATM / 1-ITM); exits on the
premium (R220's simulator) plus the strategy's own same-day exit as an index exit. Plain-English notes, 7 Dec 2026.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (str(HERE), str(HUNT / "r220_online_backtest"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r220data as MD  # noqa: E402
import r220sim as SM  # noqa: E402
import r220study as R220  # noqa: E402
import r226run as RN  # noqa: E402
from research.validation import robust as RB  # noqa: E402

RES = HERE / "results"
UNDS = MD.UNDS
TFS = (5, 15)
SETS = ("s1", "s0", "s2")          # neighbour order: x0.5, default, x2
STRIKES = ("ATM", "ITM1")
STOPS = R220.STOPS
TGTS = R220.TGTS
YEARS = R220.YEARS
LAST_DECISION = 314                # 14:30 (R218)
N = 375
TOL = 0.06                         # price equal to the bar open (PyneCore rounds to the 0.05 tick)
N_VARIANTS = None                  # set from the plan in variants()


# ================================================================================================ mapping
def _row(ts: pd.Timestamp) -> int:
    return int(ts.hour * 60 + ts.minute - 555)


def _unique_entries(tr: dict) -> list:
    """One row per entry (7 Dec, Amendment C): partial take-profits and split closes give several PyneCore trade rows for one
    entry. They become one option buy (same entry bar, side and price), exited at the LAST of their exits, when the strategy
    is flat. Pyramided adds have their own entry time or price and stay separate entries."""
    groups: dict = {}
    for side, et, ep, xt, xp in zip(tr["side"], tr["et"], tr["ep"], tr["xt"], tr["xp"]):
        k = (str(et), int(side), round(float(ep), 2))
        g = groups.get(k)
        if g is None:
            groups[k] = [side, et, ep, xt, xp]
        elif xt and (not g[3] or pd.Timestamp(xt) > pd.Timestamp(g[3])):
            g[3], g[4] = xt, xp
    return list(groups.values())


def _bar_close_row(C, i: int, b: int, tf: int) -> int:
    """The bar's last minute that has a price (its close), or -1."""
    for r in range(min(b + tf, N) - 1, b - 1, -1):
        if np.isfinite(C[i, r]):
            return r
    return -1


@lru_cache(maxsize=None)
def fill_tol(stem: str) -> float:
    """Price tolerance for "filled at the bar's open / close": TOL plus the script's declared slippage (strategy(...,
    slippage=N) in ticks of 0.05), which PyneCore adds to every market fill (73 scripts declare one; 7 Dec, Amendment C)."""
    f = RN.SCR / f"{stem}.py"
    mt = re.search(r"slippage\s*=\s*(\d+)", f.read_text(errors="ignore")) if f.exists() else None
    return TOL + (int(mt.group(1)) * 0.05 if mt else 0.0)


def map_trades(tr: dict, m, tf: int, poc: bool = False, tol: float = TOL) -> list:
    """PyneCore trades -> (day index i, decision row t, side, index-exit row xrow, why). Rules in PREREG: a fill at the bar's
    open is decided on the previous bar's last minute (a session's first bar: 09:15's close, bought 09:16); a fill inside
    the bar is decided on the first minute touching its price; the strategy's own exit counts only on the same day.
    Amendment C (7 Dec): with process_orders_on_close (poc) a fill AT the bar's close is decided on the bar's last minute
    (bought the minute after), never on an earlier minute that touched the same price; an exit there sells the minute after
    the bar's last minute. Several rows of one entry are one buy (_unique_entries)."""
    out = []
    if not tr or not tr.get("n"):
        return out
    O, H, L, C = m.idx[:, 0], m.idx[:, 1], m.idx[:, 2], m.idx[:, 3]
    for side, et, ep, xt, xp in _unique_entries(tr):
        ts = pd.Timestamp(et)
        i = m.day_index(ts.date().toordinal())
        if i < 0:
            continue
        b = _row(ts)
        if not 0 <= b < N:
            continue
        t = None
        cb = _bar_close_row(C, i, b, tf) if poc else -1
        # 8 Dec review: with poc the close is checked FIRST; a close fill that also sits near the open must never be
        # decided a bar early (before its signal existed)
        if cb >= 0 and abs(C[i, cb] - ep) <= tol:
            t = cb
        elif np.isfinite(O[i, b]) and abs(O[i, b] - ep) <= tol:
            t = b - 1 if b > 0 else 0
        else:
            for r in range(b, min(b + tf, N)):
                if np.isfinite(L[i, r]) and L[i, r] - tol <= ep <= H[i, r] + tol:
                    t = r
                    break
        if t is None:
            out.append((i, -1, int(side), -1, "no_touch"))
            continue
        xrow = -1
        if xt:
            xs = pd.Timestamp(xt)
            if xs.date() == ts.date():
                xb = _row(xs)
                if 0 <= xb < N:
                    xc = _bar_close_row(C, i, xb, tf) if poc else -1
                    if xc >= 0 and abs(C[i, xc] - xp) <= tol:         # poc: the close first (8 Dec review)
                        xrow = min(xc + 1, N - 1)
                    elif np.isfinite(O[i, xb]) and abs(O[i, xb] - xp) <= tol:
                        xrow = xb
                    else:
                        xrow = min(xb + tf, N - 1)
                        for r in range(xb, min(xb + tf, N)):
                            if np.isfinite(L[i, r]) and L[i, r] - tol <= xp <= H[i, r] + tol:
                                xrow = r + 1
                                break
        out.append((i, t, int(side), xrow, "ok"))
    return out


def strike(close: float, side: int, step: float, kind: str) -> float:
    if not np.isfinite(close):
        return np.nan
    k = float(np.round(close / step) * step)
    if kind == "ITM1":
        k = k - step if side > 0 else k + step
    return k


@lru_cache(maxsize=None)
def market(u: str):
    return MD.market(u)


@lru_cache(maxsize=1)
def poc_stems() -> frozenset:
    """Scripts that declare process_orders_on_close (results/strategies.csv, read from the source text)."""
    d = pd.read_csv(RES / "strategies.csv")
    return frozenset(f[:-3] for f, p in zip(d.file, d.process_on_close) if str(p).strip().lower() == "true")


def load_run(stem: str, und: str, tf: int, sk: str) -> dict | None:
    f = RN.RUNS / stem / f"{und}_{tf}_{sk}.json"
    return json.loads(f.read_text()) if f.exists() else None


def pack(stem: str, sk: str, tf: int, kind: str) -> tuple[dict, dict]:
    """Candidates of one (strategy, setting, timeframe, strike) over both indices, R220's layout; plus counts."""
    rows, cnt = [], dict(trades=0, no_touch=0, late=0, expiry=0, no_option=0, runs_ok=0)
    for uo, u in enumerate(UNDS):
        r = load_run(stem, u, tf, sk)
        if not r or r.get("status") != "ok":
            continue
        cnt["runs_ok"] += 1
        m = market(u)
        for i, t, sd, xr, why in map_trades(r["trades"], m, tf, poc=stem in poc_stems(), tol=fill_tol(stem)):
            cnt["trades"] += 1
            if why != "ok":
                cnt[why] += 1
                continue
            if t > LAST_DECISION:
                cnt["late"] += 1
                continue
            if not m.hasopt[i]:
                cnt["no_option"] += 1
                continue
            if m.exp[i]:
                cnt["expiry"] += 1
                continue
            K = strike(m.idx[i, 3, t], sd, m.step, kind)
            rr = m.row(i, 0 if sd > 0 else 1, K) if np.isfinite(K) else -1
            if rr < 0:
                cnt["no_option"] += 1
                continue
            rows.append((uo, int(m.days[i]), t, sd, K, rr, t + 1, SM.SQ_ROW, xr, float(m.qty[i]), u == "SENSEX", i))
    cols = ["uo", "day", "t", "side", "strike", "rows", "e", "sq", "xrow", "qty", "bse", "i"]
    a = list(zip(*rows)) if rows else [[] for _ in cols]
    c = {k: np.asarray(v) for k, v in zip(cols, a)}
    for k in ("uo", "day", "t", "side", "rows", "e", "sq", "xrow", "i"):
        c[k] = np.asarray(c[k], np.int64)
    for k in ("strike", "qty"):
        c[k] = np.asarray(c[k], float)
    c["bse"] = np.asarray(c["bse"], bool)
    c["paths"], c["P"] = None, None
    return c, cnt


# ================================================================================================ the grid
def plan() -> dict:
    return json.loads(RN.PLAN.read_text())


def variants() -> list[dict]:
    out = []
    for stem, p in sorted(plan().items()):
        for sk in SETS:
            if sk not in p["settings"]:
                continue
            for ti, tf in enumerate(TFS):
                for ki, kind in enumerate(STRIKES):
                    for si, st in enumerate(STOPS):
                        for gi, tg in enumerate(TGTS):
                            out.append(dict(stem=stem, sk=sk, tf=tf, kind=kind, stop=st, tgt=tg,
                                            cell=(SETS.index(sk), ti, ki, si, gi),
                                            id=f"{stem}|{sk}|{tf}m|{kind}|stop{int(st * 100)}|tgt"
                                               f"{'none' if tg is None else int(tg * 100)}"))
    return out


def summarise(v: dict, tr: pd.DataFrame, cal: list, mc_n: int = 1000) -> dict:
    r = R220.summarise(dict(id=v["id"], sid=v["stem"], si=v["sk"], stop=v["stop"], tgt=v["tgt"]), tr, cal, mc_n=mc_n)
    r.update(stem=v["stem"], sk=v["sk"], tf=v["tf"], kind=v["kind"])
    return r


def walk_forward(vs: list, trades: dict, cal: list) -> dict:
    vv = [dict(v, sid=v["stem"]) for v in vs]
    return R220.walk_forward(vv, trades, cal)[vs[0]["stem"]]


def _stem_job(stem: str) -> tuple:
    """Every variant of one strategy: rows (no q yet), its walk-forward, and the pack counts."""
    cal = calendar()
    vs = [v for v in variants() if v["stem"] == stem]
    rows, trades, counts = [], {}, {}
    packs = {}
    for v in vs:
        key = (v["sk"], v["tf"], v["kind"])
        if key not in packs:
            packs[key] = pack(stem, *key)
            counts["|".join(map(str, key))] = packs[key][1]
        c = packs[key][0]
        if len(c["e"]):
            tr = R220.run_variant(c, v["stop"], v["tgt"])
        else:
            tr = pd.DataFrame(dict(day=[], uo=[], side=[], t=[], net2=[], net1=[], why=[], real_e=[], qty=[]))
        trades[v["id"]] = tr
        rows.append(summarise(v, tr, cal))
    wf = walk_forward(vs, trades, cal) if vs else {}
    return stem, rows, wf, counts


@lru_cache(maxsize=1)
def calendar() -> list:
    s = set()
    for u in UNDS:
        m = market(u)
        s |= {int(d) for d, h in zip(m.days, m.hasopt) if h}
    return sorted(s)


# ================================================================================================ twins
def twins(v: dict, tr: pd.DataFrame, n: int = R220.N_TWINS, seed: int = R220.TWIN_SEED) -> dict:
    """Each real trade replaced by one on the same day and index, the decision minute uniform in 09:15 - 14:30, the side
    at random, the same strike rule, stop, target and square-off (no index exit); 2x, summed; robust.twin_p."""
    rng = np.random.default_rng(seed)
    sums = []
    for _ in range(n):
        rows = []
        for d, uo in zip(tr.day.values, tr.uo.values):
            u = UNDS[int(uo)]
            m = market(u)
            i = m.day_index(int(d))
            for _try in range(6):
                t = int(rng.integers(0, LAST_DECISION + 1))
                sd = 1 if rng.random() < 0.5 else -1
                K = strike(m.idx[i, 3, t], sd, m.step, v["kind"])
                r = m.row(i, 0 if sd > 0 else 1, K) if np.isfinite(K) else -1
                if r < 0 or not np.isfinite(m.P[r, 0, t + 1:t + 4]).any():
                    continue
                rows.append((int(uo), int(d), t, r, float(m.qty[i]), u == "SENSEX"))
                break
        if not rows:
            sums.append(0.0)
            continue
        uo, d, t, r, q, b = zip(*rows)
        c = dict(uo=np.array(uo), day=np.array(d, np.int64), e=np.array(t, np.int64) + 1,
                 sq=np.full(len(t), SM.SQ_ROW, np.int64), xrow=np.full(len(t), -1, np.int64), qty=np.array(q),
                 bse=np.array(b, bool), rows=np.array(r, np.int64), paths=None, P=None)
        res = R220.price_cands(c, v["stop"], v["tgt"], "2x")
        sums.append(float(np.nansum(res["net"])))
    real = float(tr.net2.sum())
    return dict(n=n, real=round(real), p=round(RB.twin_p(real, sums), 4), median=round(float(np.median(sums))),
                p95=round(float(np.percentile(sums, 95))), trades=int(len(tr)))


# ================================================================================================ run
def rank_key(r):
    return (-r["years_profit"], r["q"], -r["net2"])


def as_published(stem: str) -> dict:
    out = {}
    for u in UNDS:
        for tf in TFS:
            r = load_run(stem, u, tf, "s0")
            if r is None:
                out[f"{u}_{tf}"] = dict(status="missing")
            elif r.get("status") != "ok":
                out[f"{u}_{tf}"] = dict(status=r.get("status"), err=(r.get("err") or "")[-200:])
            else:
                st = r.get("stats") or {}
                out[f"{u}_{tf}"] = dict(status="ok", trades=st.get("Total trades"), net_points=st.get("Net profit"),
                                        win_pct=st.get("Percent profitable"), max_dd=st.get("Max equity drawdown"),
                                        commission=st.get("Commission paid"))
    return out


def run_status(stem: str) -> dict:
    s = {}
    p = plan()[stem]
    for sk in p["settings"]:
        for u in UNDS:
            for tf in TFS:
                r = load_run(stem, u, tf, sk)
                k = "missing" if r is None else r.get("status")
                s[k] = s.get(k, 0) + 1
    return s


def cmd_run(workers: int = 4):
    RES.mkdir(parents=True, exist_ok=True)
    V = variants()
    stems = sorted({v["stem"] for v in V})
    t0 = time.time()
    rows, wf, counts = [], {}, {}
    with ProcessPoolExecutor(workers) as ex:
        for n, (stem, rr, w, c) in enumerate(ex.map(_stem_job, stems), 1):
            rows += rr
            wf[stem] = w
            counts[stem] = c
            if n % 25 == 0:
                print(n, len(stems), stem, round(time.time() - t0), flush=True)
    assert len(rows) == len(V), (len(rows), len(V))
    q = RB.bh([r["p"] for r in rows])
    for r, qq in zip(rows, q):
        r["q"] = float(qq)
    pd.to_pickle(dict(rows=rows, wf=wf, counts=counts), RN.CACHE / "study_rows.pkl")
    finish(V, rows, wf, counts)


def lookahead_ok(*scrambles: dict) -> bool:
    """8 Dec review: the look-ahead gate passes only when every scramble is clean AND compared at least one entry
    (a scramble with nothing to compare proves nothing)."""
    return bool(scrambles) and all(s.get("clean") is True and (s.get("entries_checked") or 0) > 0 for s in scrambles)


def eight_tests(r, V, rows, wf, Vb=None, by_id=None) -> dict:
    """The eight standard tests on one variant (PREREG): MC at 2x / 1x, twins, walk-forward, neighbours, both scrambles."""
    import r226scramble as SC
    cal = calendar()
    Vb = Vb or {v["id"]: v for v in V}
    by_id = by_id or {x["id"]: x for x in rows}
    v = Vb[r["id"]]
    c, _ = pack(v["stem"], v["sk"], v["tf"], v["kind"])
    tr = R220.run_variant(c, v["stop"], v["tgt"])
    ds = R220.day_series(tr, cal)
    mc = RB.mc_days(ds, start_capital=R220.CAP0, floor=R220.FLOOR)
    mc1 = RB.mc_days(R220.day_series(tr, cal, "net1"), start_capital=R220.CAP0, floor=R220.FLOOR)
    tw = twins(v, tr)
    grid = {Vb[x["id"]]["cell"]: x["net2"] for x in rows if x["stem"] == v["stem"]}
    nb = [w for w in V if w["stem"] == v["stem"] and sum(a != b for a, b in zip(w["cell"], v["cell"])) == 1
          and sum(abs(a - b) for a, b in zip(w["cell"], v["cell"])) == 1]
    sf = RN.CACHE / "scramble" / f"{v['stem']}.json"
    lk0 = json.loads(sf.read_text()) if sf.exists() else dict(clean=None)
    lk1 = SC.check(v["stem"], v["sk"], v["tf"], plan()[v["stem"]]["settings"].get(v["sk"], {}))
    conds = dict(
        every_year_profit_2x=r["years_profit"] == len(YEARS),
        costs_1x_2x_positive=bool(r["net1"] > 0 and r["net2"] > 0),
        walk_forward_every_block=bool(wf[v["stem"]].get("all_blocks_profit")),
        ruin_under_10pct=bool(mc["p_hit_floor"] < 0.10),
        signflip_p_lt_005=bool(r["p"] < 0.05),
        twin_p_lt_005=bool(tw["p"] < 0.05),
        bh_q_lt_010=bool(r["q"] < 0.10),
        neighbours_profit=bool(RB.neighbours_ok(grid, v["cell"])),
        lookahead_clean=lookahead_ok(lk0, lk1),
    )
    return dict(**r, mc=mc, mc_1x=mc1, twins=tw, walk_forward=wf[v["stem"]],
                neighbours={x["id"]: by_id[x["id"]]["net2"] for x in nb},
                lookahead=dict(s0_15m=lk0, own=lk1), conds=conds, passed=bool(all(conds.values())),
                title=title(v["stem"]), as_published=as_published(v["stem"]),
                exits={str(a): int(b) for a, b in zip(*np.unique(tr.why.values, return_counts=True))},
                by_month=_by_month(tr))


def finish(V, rows, wf, counts):
    Vb = {v["id"]: v for v in V}
    by_id = {r["id"]: r for r in rows}
    ranked = sorted(rows, key=rank_key)
    top_out = []
    for k, r in enumerate(ranked[:10]):
        t = dict(rank=k + 1, **eight_tests(r, V, rows, wf, Vb, by_id))
        top_out.append(t)
        print("top", k + 1, r["id"], r["years_profit"], r["net2"], r["q"], t["twins"]["p"], t["mc"]["p_hit_floor"],
              t["conds"], flush=True)
    write_outputs(V, rows, top_out, wf, counts)


def finish_strategies(V, rows, wf, n=10):
    """Amendment E (7 Dec): the pre-registered top 10 variants were all one strategy, so the same eight tests also run on the
    best variant (the same rank) of each of the top n STRATEGIES -> results/top10_strategies.json. An addition only: the
    pre-registered top 10 and every count stay as they are."""
    Vb = {v["id"]: v for v in V}
    by_id = {r["id"]: r for r in rows}
    best = {}
    for r in sorted(rows, key=rank_key):
        if r["trades"] and r["stem"] not in best:
            best[r["stem"]] = r
        if len(best) >= n:
            break
    out = []
    for k, r in enumerate(best.values()):
        t = dict(rank=k + 1, **eight_tests(r, V, rows, wf, Vb, by_id))
        out.append(t)
        print("strategy", k + 1, r["id"], r["years_profit"], r["net2"], r["q"], t["twins"]["p"], t["mc"]["p_hit_floor"],
              t["passed"], flush=True)
    (RES / "top10_strategies.json").write_text(json.dumps(dict(
        rank_rule="each strategy's best variant by: years profitable at 2x (desc), BH q (asc), 2x net (desc)", top=out),
        indent=1, default=str))


def _by_month(tr):
    if not len(tr):
        return {}
    mo = [date.fromordinal(int(d)).strftime("%Y-%m") for d in tr.day]
    return {k: round(float(v)) for k, v in tr.assign(mo=mo).groupby("mo").net2.sum().items()}


@lru_cache(maxsize=1)
def _titles() -> dict:
    d = pd.read_csv(RES / "strategies.csv")
    return {f[:-3]: (t, tv, bool(vol)) for f, t, tv, vol in zip(d.file, d.title, d.tv_id, d.uses_volume)}


def title(stem):
    return _titles().get(stem, (stem, "", False))[0]


def write_outputs(V, rows, top_out, wf, counts):
    df = pd.DataFrame(rows)
    df["worst_month"] = df.worst_month.apply(lambda w: "" if w is None or (isinstance(w, float)) else f"{w[0]}:{w[1]}")
    df["title"] = df.stem.map(title)
    cols = ["id", "stem", "title", "sk", "tf", "kind", "stop", "tgt", "trades", "win", "net1", "net2"] + \
        [f"y_{y}" for y in YEARS] + [f"n_{y}" for y in YEARS] + \
        ["years_profit", "worst_trade", "worst_month", "max_dd", "ruin", "p", "q", "net2_NIFTY", "n_NIFTY", "net2_SENSEX",
         "n_SENSEX"]
    df = df[cols]
    with gzip.open(RES / "all_variants.csv.gz", "wt") as f:
        df.to_csv(f, index=False)
    # one row per strategy: run status, as published, its best variant (R220's rank inside the strategy)
    per = []
    scr = RN.CACHE / "scramble"
    for stem, g in df.groupby("stem"):
        b = g.assign(_k=list(zip(-g.years_profit, g.q, -g.net2))).sort_values("_k").iloc[0]
        sf = scr / f"{stem}.json"
        sc = json.loads(sf.read_text()) if sf.exists() else {}
        st = run_status(stem)
        ap = as_published(stem)
        per.append(dict(stem=stem, title=title(stem), tv_id=_titles().get(stem, ("", "", False))[1],
                        uses_volume=_titles().get(stem, ("", "", False))[2], runs_ok=st.get("ok", 0),
                        runs_failed=sum(v for k, v in st.items() if k != "ok"),
                        testable=st.get("ok", 0) > 0, variants=len(g), traded_variants=int((g.trades > 0).sum()),
                        best_id=b.id, best_trades=int(b.trades), best_win=b.win, best_net2=int(b.net2),
                        best_net1=int(b.net1), best_years_profit=int(b.years_profit), best_q=float(b.q),
                        best_ruin=float(b.ruin), best_max_dd=int(b.max_dd), best_worst_month=b.worst_month,
                        **{f"best_y_{y}": int(b[f"y_{y}"]) for y in YEARS},
                        wf_all_blocks=bool(wf.get(stem, {}).get("all_blocks_profit")),
                        lookahead_clean=sc.get("clean"), lookahead_checked=sc.get("entries_checked"),
                        pub_NIFTY_15_trades=ap["NIFTY_15"].get("trades"), pub_NIFTY_15_points=ap["NIFTY_15"].get("net_points"),
                        pub_NIFTY_15_win=ap["NIFTY_15"].get("win_pct"), pub_SENSEX_15_points=ap["SENSEX_15"].get("net_points"),
                        pub_NIFTY_5_points=ap["NIFTY_5"].get("net_points"), pub_SENSEX_5_points=ap["SENSEX_5"].get("net_points")))
    pdf = pd.DataFrame(per)
    pdf.to_csv(RES / "per_strategy.csv", index=False)
    summ = dict(
        written=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        variants=len(df), strategies=int(df.stem.nunique()), testable_strategies=int(pdf.testable.sum()),
        traded_strategies=int((pdf.best_trades > 0).sum()), calendar_days=len(calendar()),
        profitable_2x=int((df.net2 > 0).sum()), profitable_1x=int((df.net1 > 0).sum()),
        every_year_2x=int((df.years_profit == len(YEARS)).sum()),
        q_lt_010=int((df.q < 0.10).sum()), min_q=float(df.q.min()), min_p=float(df.p.min()),
        ruin_lt_010_traded=int(((df.ruin < 0.10) & (df.trades > 0)).sum()),
        years_profit_hist={str(k): int(v) for k, v in df.years_profit.value_counts().sort_index().items()},
        wf_all_blocks=[s for s, w in wf.items() if w.get("all_blocks_profit")],
        any_passed=any(t["passed"] for t in top_out),
        # 7 Dec: a strategy counts as checked only when entries before a cut were compared; one whose scramble runs failed
        # or that had no entry before either cut is "not checked", never clean or not clean.
        lookahead={"checked": int((pdf.lookahead_checked.fillna(0) > 0).sum()),
                   "clean": int(((pdf.lookahead_checked.fillna(0) > 0) & (pdf.lookahead_clean == True)).sum()),  # noqa: E712
                   "not_clean": sorted(pdf.stem[(pdf.lookahead_checked.fillna(0) > 0) & (pdf.lookahead_clean == False)].tolist()),  # noqa: E712
                   "not_checked": int((pdf.lookahead_checked.fillna(0) == 0).sum())},
        map_counts={k: int(sum(c.get(k, 0) for cc in counts.values() for c in cc.values()))
                    for k in ("trades", "no_touch", "late", "expiry", "no_option")},
    )
    (RES / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    (RES / "top10.json").write_text(json.dumps(dict(rank_rule="years profitable at 2x (desc), BH q (asc), 2x net (desc)",
                                                    top=top_out), indent=1, default=str))
    (RES / "walk_forward.json").write_text(json.dumps(wf, indent=1, default=str))
    print(json.dumps({k: v for k, v in summ.items() if k not in ("wf_all_blocks",)}, indent=1, default=str)[:3000])


if __name__ == "__main__":
    a = sys.argv[1:] + [None, None]
    if a[0] == "run":
        cmd_run(int(a[1]) if a[1] else 4)
    elif a[0] == "finish":
        d = pd.read_pickle(RN.CACHE / "study_rows.pkl")
        finish(variants(), d["rows"], d["wf"], d["counts"])
    elif a[0] == "strategies":
        d = pd.read_pickle(RN.CACHE / "study_rows.pkl")
        finish_strategies(variants(), d["rows"], d["wf"])
    else:
        sys.exit(__doc__)
