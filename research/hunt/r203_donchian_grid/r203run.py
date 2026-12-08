"""R203: Donchian across timeframes and lookbacks (PREREG.md + Amendment A). Research only; nothing in the app changes.

    python3 -I research/hunt/r203_donchian_grid/r203run.py parity    # R200 parity: 5 / 20 raw rows and nets (to 2025)
    python3 -I research/hunt/r203_donchian_grid/r203run.py run       # every variant walked, Aug 2021 - Dec 2025 only
    python3 -I research/hunt/r203_donchian_grid/r203run.py report    # registry.csv, r203.json, heatmap.html, finalists
    python3 -I research/hunt/r203_donchian_grid/r203run.py holdout   # writes results/HOLDOUT_READ, then 2026 for finalists

Signal source: the index's own TF-minute bars (r203bars). Only the option is bought: 1-ITM (the app's), ATM as a check.
Prices on R29's engine (sim.simulate: next minute's open, half-spread ticks by volume, 2x primary), dated charges, the
dated lot size. Priced trades are cached per index in ~/.cache/iraalgo/r203 (outside git). Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, datetime, timezone
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r203bars as B  # noqa: E402

R51, R = B.R51, B.R
HUNT = B.HUNT
sys.path.insert(0, str(HUNT / "r199_ml_signals" / "models"))

RES = HERE / "results"
CACHE = B.CACHE
TRADES = CACHE / "trades"
HOLDOUT_FLAG = RES / "HOLDOUT_READ"

TFS = (1, 3, 5, 10, 15, 30)
NS = (10, 15, 20, 30, 40, 55)
G2_TFS = (5, 3)
HTFS = (15, 30, 60)
NHS = (10, 20)
EXITS = ("OWN", "X4", "SCALED")
MULTS = (1.0, 2.0)
FIRST, LAST = R.FIRST, R.LAST                       # 1 Aug 2021 - 13 Nov 2026
DESIGN = (FIRST, date(2024, 12, 31))
CONFIRM = (date(2025, 1, 1), date(2025, 12, 31))
HOLDOUT = (date(2026, 1, 1), LAST)
MAIN_LAST = CONFIRM[1]
YEARS = (2021, 2022, 2023, 2024, 2025, 2026)
INF = R.INF
SQ_SCALED = 360                                     # 15:15 (row 0 = 09:15)
MAX_PER_SIDE = 2
APP_VID = "G1_TF5_N20_OWN"
APP_SIDE_VID = "CHECK_TF5_N20_OWN_one_a_side"       # the app's own one-position-a-side walk (Amendment A1), a check only


# ------------------------------------------------------------------------------------------------ variants
def variants() -> list:
    """All 324 variants in the run order of Amendment A12: G1, then G2 HTF 15, 30, 60."""
    out = []
    for tf in TFS:
        for n in NS:
            for ex in EXITS:
                out.append(dict(vid=f"G1_TF{tf}_N{n}_{ex}", group="G1", tf=tf, n=n, htf=None, nh=None, exit=ex))
    for htf in HTFS:
        for tf in G2_TFS:
            for n in NS:
                for nh in NHS:
                    for ex in EXITS:
                        out.append(dict(vid=f"G2_TF{tf}_N{n}_H{htf}_NH{nh}_{ex}", group="G2", tf=tf, n=n, htf=htf, nh=nh,
                                        exit=ex))
    return out


def exit_params(ex: str, tf: int) -> tuple:
    """(stop, lock_arm, lock_gap, trail_arm, trail_gap, target, tmax, sq_cap) for R29's simulate. sq_cap None = R29's own."""
    if ex == "OWN":
        return R51.OWN[:7] + (None,)
    if ex == "X4":
        import sim as S29
        return tuple(S29.EXITS["X4"]) + (None,)
    if ex == "SCALED":
        return (0.15, INF, 0.0, INF, 0.0, 0.30, 6 * int(tf), SQ_SCALED)
    raise ValueError(ex)


def scaled(P, t: int, sq: int, tf: int, qty: float, mult: float):
    """The SCALED exit (Amendment A4): -15% / +30% with the time stop at 6 bars of the entry timeframe, square-off at
    min(R29's, 15:15)."""
    import sim as S29
    a = exit_params("SCALED", tf)
    return S29.simulate(P, int(t), int(min(sq, a[7])), *a[:6], int(a[6]), float(qty), float(mult))


def guard(last: date):
    """The holdout guard (Amendment A10): nothing after 31 Dec 2025 is priced before results/HOLDOUT_READ exists."""
    if last > MAIN_LAST and not HOLDOUT_FLAG.exists():
        raise RuntimeError("2026 is the locked holdout: write results/HOLDOUT_READ first (the holdout step)")


# ------------------------------------------------------------------------------------------------ the walk
def walk(day, er, s, price, scope: str = "index", max_per_side: int = MAX_PER_SIDE) -> list:
    """The taking walk (Amendment A5, R51 common.take's convention). day / er / s: the breaks in time order. price(i) ->
    (entry, exit, exit_row, why) or None (no strike, path or fill: passed over, not counted). One open trade per index
    (scope 'index') or per side ('side', the app's), a break passed over while er <= the open trade's exit row, at most
    max_per_side filled entries a side a day. Returns [(i, entry, exit, exit_row, why)]."""
    out = []
    cur, busy, n_side = None, {}, {}
    for i in range(len(day)):
        d = int(day[i])
        if d != cur:
            cur, busy, n_side = d, {}, {}
        side = int(s[i])
        key = side if scope == "side" else 0
        if int(er[i]) <= busy.get(key, -1):
            continue
        if n_side.get(side, 0) >= max_per_side:
            continue
        r = price(i)
        if r is None:
            continue
        busy[key] = int(r[2])
        n_side[side] = n_side.get(side, 0) + 1
        out.append((i,) + tuple(r))
    return out


# ------------------------------------------------------------------------------------------------ one index
class IndexData:
    """One index's minutes, TF bars, option tables (all eras), strike and option-path caches (per day, side, strike)."""

    def __init__(self, und: str):
        R._paths()
        import r29cfg as K29
        self.K29 = K29
        self.u = und
        self.bse = und in R.BSE
        self.mins = B.minutes([und])[und]
        self.opts = R51.load_opts(und)
        self._bars, self._brk, self._paths, self._lot = {}, {}, {}, {}

    def bars(self, tf):
        if tf not in self._bars:
            self._bars[tf] = B.bars_tf(*self.mins, tf)
        return self._bars[tf]

    def op(self, d: int):
        return self.opts[R.src_of(d)]

    def lot(self, d: int) -> float:
        if d not in self._lot:
            self._lot[d] = float(self.K29.lot(self.u, date.fromordinal(d)))
        return self._lot[d]

    def path(self, d, side, k):
        key = (d, side, k)
        if key not in self._paths:
            self._paths[key] = self.op(d).path(d, side, k)
        return self._paths[key]

    def cands(self, tf: int, n: int, last: date, itm: int) -> dict:
        """The (tf, n) raw breaks, FIRST..last, off the index's expiry days, with their strike (itm 1 = 1-ITM, 0 = ATM; NaN =
        none at the signal minute) and the option path's presence."""
        guard(last)
        key = (tf, n, last, itm)
        if key in self._brk:
            return self._brk[key]
        import sim as S29
        br = B.breaks(self.bars(tf), tf, n, FIRST, last)
        m = len(br["day"])
        exp = np.zeros(m, bool)
        k = np.full(m, np.nan)
        for i in range(m):
            d = int(br["day"][i])
            op = self.op(d)
            if op is None or d in op.expiry:
                exp[i] = True
                continue
            kk = S29.strike_for(op, d, int(br["t"][i]), "C" if br["s"][i] > 0 else "P", itm, R.STEP[self.u])
            if kk is not None:
                k[i] = kk
        keep = ~exp
        out = {a: v[keep] for a, v in br.items()}
        out["k"] = k[keep]
        self._brk[key] = out
        return out

    def run_variant(self, v: dict, last: date, itm: int, mult: float, scope: str = "index") -> pd.DataFrame:
        import sim as S29
        c = self.cands(v["tf"], v["n"], last, itm)
        sel = np.ones(len(c["day"]), bool)
        if v.get("htf"):
            sel = B.htf_agree(self.bars(v["htf"]), v["htf"], v["nh"], c["day"], c["er"], c["s"])
        idx = np.flatnonzero(sel)
        day, er, s, t, k = c["day"][idx], c["er"][idx], c["s"][idx], c["t"][idx], c["k"][idx]
        a = exit_params(v["exit"], v["tf"])
        sim = S29.simulate

        def price(i):
            if not np.isfinite(k[i]):
                return None
            d = int(day[i])
            side = "C" if s[i] > 0 else "P"
            P = self.path(d, side, float(k[i]))
            if P is None:
                return None
            sq = R._sq_row(self.op(d), d)
            if a[7] is not None:
                sq = min(sq, a[7])
            en, ex, xr, why, _ = sim(P, int(t[i]), int(sq), a[0], a[1], a[2], a[3], a[4], a[5], int(a[6]), self.lot(d),
                                     float(mult))
            if not np.isfinite(en):
                return None
            return float(en), float(ex), int(xr), int(why)

        taken = walk(day, er, s, price, scope=scope)
        if not taken:
            return pd.DataFrame(columns=["day", "er", "side", "strike", "qty", "entry", "exit", "xr", "why", "net"])
        ii = np.array([x[0] for x in taken])
        df = pd.DataFrame(dict(day=day[ii], er=er[ii], side=np.where(s[ii] > 0, "C", "P"), strike=k[ii],
                               qty=[self.lot(int(d)) for d in day[ii]], entry=[x[1] for x in taken],
                               exit=[x[2] for x in taken], xr=[x[3] for x in taken], why=[x[4] for x in taken]))
        df["net"] = dated_nets(df.entry.values, df.exit.values, df.qty.values, df.day.values, self.bse)
        return df


_DATED = None


def dated_nets(entry, exit_px, qty, day_ord, bse: bool) -> np.ndarray:
    """R199's dated_net, vectorised: (exit - entry) x qty - both orders' charges at the rates in force that day."""
    global _DATED
    if _DATED is None:
        R._paths()
        from obuy.costs import Costs
        _DATED = Costs("dated")
    entry, exit_px, qty = (np.asarray(x, float) for x in (entry, exit_px, qty))
    dn = np.asarray(day_ord, np.int64) - date(1970, 1, 1).toordinal()
    ch = _DATED.charge(True, entry, qty, dn, bse) + _DATED.charge(False, exit_px, qty, dn, bse)
    out = (exit_px - entry) * qty - ch
    return np.where(np.isfinite(entry) & np.isfinite(exit_px), out, np.nan)


# ------------------------------------------------------------------------------------------------ jobs
def _job(args):
    und, vids, last, tag, label = args
    guard(last)
    t0 = time.time()
    X = IndexData(und)
    allv = {v["vid"]: v for v in variants()}
    frames = []
    for vid in vids:
        if vid == APP_SIDE_VID:
            v, scope, kinds = allv[APP_VID], "side", (1,)
        else:
            v, scope = allv[vid], "index"
            kinds = (1, 0) if (v["group"] == "G1" or tag != "main") else (1,)     # ATM: G1 and finalists (A6)
        for itm in kinds:
            for mult in MULTS:
                df = X.run_variant(v, last, itm, mult, scope)
                df["vid"], df["kind"], df["mult"] = vid, "itm1" if itm == 1 else "atm", mult
                frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["und"] = und
    TRADES.mkdir(parents=True, exist_ok=True)
    f = TRADES / f"{tag}_{und}_{label}.parquet"
    out.to_parquet(f, index=False)
    print(und, tag, len(vids), "variants", len(out), "trades", f"{time.time() - t0:.0f}s", flush=True)
    return str(f)


def cmd_run():
    vs = variants()
    g1 = [v["vid"] for v in vs if v["group"] == "G1"] + [APP_SIDE_VID]
    g2 = {h: [v["vid"] for v in vs if v["group"] == "G2" and v["htf"] == h] for h in HTFS}
    jobs = []
    for u in B.UNDS:                                   # G1 first (Amendment A12), then G2 by HTF
        jobs.append((u, g1, MAIN_LAST, "main", "G1"))
    for h in HTFS:
        for u in B.UNDS:
            jobs.append((u, g2[h], MAIN_LAST, "main", f"G2H{h}"))
    for f in TRADES.glob("main_*.parquet"):
        f.unlink()
    with Pool(int(os.environ.get("R203_PROCS", "4"))) as pool:
        files = list(pool.imap_unordered(_job, jobs))
    (CACHE / "main_files.json").write_text(json.dumps(sorted(files)))


def load_trades(tag: str) -> pd.DataFrame:
    fs = sorted(TRADES.glob(f"{tag}_*.parquet"))
    df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    df["date"] = pd.to_datetime([date.fromordinal(int(d)) for d in df.day])
    return df


# ------------------------------------------------------------------------------------------------ parity
def _parity_job(und):
    X = IndexData(und)
    import sim as S29
    c1 = X.cands(5, 20, MAIN_LAST, 1)
    c0 = X.cands(5, 20, MAIN_LAST, 0)
    rows = []
    for i in range(len(c0["day"])):
        d = int(c0["day"][i])
        side = "C" if c0["s"][i] > 0 else "P"
        x = dict(und=und, day=date.fromordinal(d), er=int(c0["er"][i]), side=side)
        for sfx, kk in (("", c0["k"][i]), ("_itm1", c1["k"][i])):
            P = X.path(d, side, float(kk)) if np.isfinite(kk) else None
            for ex in ("OWN", "X4"):
                a = exit_params(ex, 5)
                for mult, tag in ((1.0, "1x"), (2.0, "2x")):
                    col = f"ref_{ex.lower()}_{tag}{sfx}"
                    if P is None:
                        x[col] = np.nan
                        continue
                    en, exx, _, _, _ = S29.simulate(P, int(c0["t"][i]), R._sq_row(X.op(d), d), *a[:6], int(a[6]),
                                                     X.lot(d), mult)
                    x[col] = float(dated_nets([en], [exx], [X.lot(d)], [d], X.bse)[0])
        rows.append(x)
    return pd.DataFrame(rows)


def cmd_parity():
    """Amendment A9: the 5 / 20 raw rows over the whole span (keys only) and the OWN / X4 nets to 2025 vs R200."""
    mins = B.minutes()
    keys = set()
    for u in B.UNDS:
        br = B.breaks(B.bars_tf(*mins[u], 5), 5, 20, FIRST, LAST)       # keys only: no price, no outcome read
        keys |= {(u, date.fromordinal(int(d)), int(e), "C" if s > 0 else "P") for d, e, s in zip(br["day"], br["er"],
                                                                                               br["s"])}
    r200 = R51.OUT
    b = pd.read_parquet(r200 / "r51_base.parquet")
    dr = pd.read_parquet(r200 / "r51_dropped.parquet")
    k = pd.concat([b[["und", "day", "er", "side"]], dr[["und", "day", "er", "side"]]])
    k["day"] = pd.to_datetime(k.day).dt.date
    want = set(map(tuple, k.values.tolist()))
    with Pool(4) as pool:
        mine = pd.concat(pool.map(_parity_job, B.UNDS), ignore_index=True)
    ds = pd.read_parquet(r200 / "r51_dataset.parquet")
    ds["day"] = pd.to_datetime(ds.day).dt.date
    ds = ds[ds.day <= MAIN_LAST]
    j = ds.merge(mine, on=["und", "day", "er", "side"], how="left", suffixes=("", "_r203"))
    cols = [f"ref_{e}_{m}{s}" for e in ("own", "x4") for m in ("1x", "2x") for s in ("", "_itm1")]
    diffs = {}
    for c in cols:
        a, bb = j[c].astype(float), j[c + "_r203"].astype(float)
        both = a.notna() & bb.notna()
        diffs[c] = dict(compared=int(both.sum()), max_abs_diff=float((a[both] - bb[both]).abs().max()),
                        nan_mismatch=int((a.isna() != bb.isna()).sum()))
    out = dict(rows_r200=len(want), rows_r203=len(keys), missing=len(want - keys), extra=len(keys - want),
               nets_rows_to_2025=int(len(ds)), found=int(j["ref_own_1x_r203"].notna().sum()), nets=diffs,
               written=datetime.now(timezone.utc).isoformat())
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "parity.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


# ------------------------------------------------------------------------------------------------ statistics
_M = None


def M():
    global _M
    if _M is None:
        import r199models as mm
        _M = mm
    return _M


def stats(df: pd.DataFrame, lo: date, hi: date) -> dict:
    """Trades, win %, net, PF, max DD, worst day, day t (one-sided p) of the trades with lo <= day <= hi."""
    x = df[(df.day >= lo.toordinal()) & (df.day <= hi.toordinal())]
    if not len(x):
        return dict(trades=0, win=None, net=0.0, pf=None, max_dd=0.0, worst_day=None, t=None, p=None, days=0)
    ms = M().money_stats(x.date.values, x.net.values)
    dt = M().day_t(x.date.values, x.net.values)
    daily = x.groupby("day").net.sum()
    return dict(trades=int(len(x)), win=round(float((x.net > 0).mean() * 100), 2), net=round(float(x.net.sum()), 2),
                pf=ms["pf"], max_dd=ms["max_dd"], worst_day=round(float(daily.min()), 2), t=dt["t"], p=dt["p"],
                days=dt["days"])


def periods(main: bool = True) -> dict:
    p = {str(y): (max(FIRST, date(y, 1, 1)), date(y, 12, 31)) for y in YEARS if y <= 2025}
    if main == "design":
        return {k: v for k, v in p.items() if int(k) <= 2024} | {"design": DESIGN}
    p.update(design=DESIGN, confirm=CONFIRM, pooled=(DESIGN[0], CONFIRM[1]))
    if not main:
        p = {"2026": HOLDOUT, "holdout": HOLDOUT}
    return p


def stability(net_design: dict, v: dict) -> tuple[bool, list]:
    """Amendment A8: every G1 neighbour (one step in TF or N, same exit) has design net > 0 at 2x (1-ITM). G2 uses its
    base G1 cell's neighbours. net_design: {(tf, n, exit): net}. Returns (ok, neighbours)."""
    tf, n, ex = v["tf"], v["n"], v["exit"]
    ti, ni = TFS.index(tf), NS.index(n)
    nb = []
    for dt in (-1, 1):
        if 0 <= ti + dt < len(TFS):
            nb.append((TFS[ti + dt], n, ex))
    for dn in (-1, 1):
        if 0 <= ni + dn < len(NS):
            nb.append((tf, NS[ni + dn], ex))
    ok = all(net_design.get(k) is not None and net_design[k] > 0 for k in nb)
    return ok, nb


def finalist_rule(reg: pd.DataFrame, app_dd: float) -> pd.DataFrame:
    """PREREG Finalists + Amendment A7: bars 1 - 4, ranked by pooled day t (ties: variant id), at most 3."""
    r = reg.copy()
    r["bar1"] = (r.design_net_2x > 0) & (r.confirm_net_2x > 0)
    r["bar2"] = (r.pooled_t_2x.fillna(-99) >= 2.0) & (r.q.fillna(1.0) <= 0.10)
    r["bar3"] = r.stable.astype(bool)
    r["bar4"] = r.pooled_dd_2x <= app_dd + 1e-9
    f = r[r.bar1 & r.bar2 & r.bar3 & r.bar4]
    return r, f.sort_values(["pooled_t_2x", "vid"], ascending=[False, True]).head(3)


def build_registry(tr: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    vs = variants()
    per = periods()
    detail = {}
    rows = []
    g = {k: x for k, x in tr.groupby(["vid", "kind", "mult"])}
    empty = tr.iloc[:0]
    for v in vs + [dict(vid=APP_SIDE_VID, group="CHECK", tf=5, n=20, htf=None, nh=None, exit="OWN")]:
        row = {k: v[k] for k in ("vid", "group", "tf", "n", "htf", "nh", "exit")}
        row["ran"] = any((v["vid"], "itm1", m) in g for m in MULTS)
        d = {}
        for kind in ("itm1", "atm"):
            for mult in MULTS:
                x = g.get((v["vid"], kind, mult))
                if x is None:
                    continue
                d[f"{kind}_{int(mult)}x"] = {p: stats(x, *rng) for p, rng in per.items()}
        detail[v["vid"]] = d
        for mult in MULTS:
            s = d.get(f"itm1_{int(mult)}x")
            tag = f"{int(mult)}x"
            for p in ("design", "confirm", "pooled") + tuple(str(y) for y in YEARS if y <= 2025):
                st = s[p] if s else stats(empty, *per[p])
                for f in ("trades", "win", "net", "pf", "max_dd", "worst_day", "t"):
                    if mult == 1.0 and f not in ("trades", "net", "t") :
                        continue
                    if p not in ("design", "confirm", "pooled") and f not in ("trades", "net", "t"):
                        continue
                    key = {"max_dd": "dd"}.get(f, f)
                    row[f"{p}_{key}_{tag}"] = st[f]
            if mult == 2.0:
                row["pooled_p_2x"] = s["pooled"]["p"] if s else None
        a = d.get("atm_2x")
        row["atm_design_net_2x"] = a["design"]["net"] if a else None
        row["atm_confirm_net_2x"] = a["confirm"]["net"] if a else None
        rows.append(row)
    reg = pd.DataFrame(rows)
    main = reg.group != "CHECK"
    p = [1.0 if (x is None or not np.isfinite(x)) else float(x) for x in reg.loc[main, "pooled_p_2x"]]
    reg.loc[main, "q"] = M().bh(p)
    nd = {(r.tf, r.n, r.exit): r.design_net_2x for r in reg[reg.group == "G1"].itertuples()}
    reg["stable"] = False
    reg["neighbours"] = ""
    for i, r in reg[main].iterrows():
        ok, nb = stability(nd, dict(tf=r.tf, n=r.n, exit=r.exit))
        reg.at[i, "stable"] = bool(ok)
        reg.at[i, "neighbours"] = ";".join(f"{a}/{b}/{c}" for a, b, c in nb)
    return reg, detail


def design_table(tr: pd.DataFrame):
    """The design table, written before any 2025 number is computed (PREREG Periods)."""
    rows = []
    for (vid, kind, mult), x in tr[tr.day <= DESIGN[1].toordinal()].groupby(["vid", "kind", "mult"]):
        for p, rng in periods("design").items():
            rows.append(dict(vid=vid, kind=kind, mult=mult, period=p, **stats(x, *rng)))
    RES.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(RES / "design_table.csv", index=False)
    (RES / "DESIGN_WRITTEN").write_text(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")


def cmd_report():
    tr = load_trades("main")
    assert tr.day.max() <= MAIN_LAST.toordinal(), "2026 trade in the main run"
    if not (RES / "DESIGN_WRITTEN").exists():
        design_table(tr)
    reg, detail = build_registry(tr)
    app = reg[reg.vid == APP_VID].iloc[0]
    reg_all, fin = finalist_rule(reg[reg.group != "CHECK"], float(app.pooled_dd_2x))
    reg = reg.merge(reg_all[["vid", "bar1", "bar2", "bar3", "bar4"]], on="vid", how="left")
    reg["finalist_rank"] = None
    for k, vid in enumerate(fin.vid, 1):
        reg.loc[reg.vid == vid, "finalist_rank"] = k
    RES.mkdir(parents=True, exist_ok=True)
    reg.to_csv(RES / "registry.csv", index=False)
    out = dict(study="R203", written=datetime.now(timezone.utc).isoformat(), variants=int((reg.group != "CHECK").sum()),
               ran=int(reg[reg.group != "CHECK"].ran.sum()), app_cell=APP_VID, app_check_one_a_side=APP_SIDE_VID,
               finalists=list(fin.vid), app_pooled_dd_2x=float(app.pooled_dd_2x),
               bars_passed=dict(bar1=int(reg.bar1.fillna(False).sum()), bar2=int(reg.bar2.fillna(False).sum()),
                                bar3=int(reg.bar3.fillna(False).sum()), bar4=int(reg.bar4.fillna(False).sum())),
               q_le_010=int((reg.q.fillna(1) <= 0.10).sum()), detail=detail, holdout=None)
    (RES / "r203.json").write_text(json.dumps(out, indent=1, default=str))
    import r203html as H
    H.write(reg, detail, RES / "heatmap.html")
    print("registry", len(reg), "finalists", list(fin.vid))


# ------------------------------------------------------------------------------------------------ holdout (read once)
def cmd_holdout():
    reg = pd.read_csv(RES / "registry.csv")
    fin = list(reg[reg.finalist_rank.notna()].sort_values("finalist_rank").vid)
    js = json.loads((RES / "r203.json").read_text())
    if not fin:
        js["holdout"] = dict(read=False, why="no finalist: the 2026 holdout is not read (Amendment A10)")
        (RES / "r203.json").write_text(json.dumps(js, indent=1, default=str))
        print("no finalist; holdout not read")
        return
    if HOLDOUT_FLAG.exists():
        raise RuntimeError("the holdout was already read once: " + HOLDOUT_FLAG.read_text())
    HOLDOUT_FLAG.write_text(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")
    vids = sorted(set(fin) | {APP_VID})
    jobs = [(u, vids, HOLDOUT[1], "holdout", "fin") for u in B.UNDS]
    with Pool(4) as pool:
        list(pool.imap_unordered(_job, jobs))
    tr = load_trades("holdout")
    tr = tr[tr.day >= HOLDOUT[0].toordinal()]
    res = {}
    app = stats(tr[(tr.vid == APP_VID) & (tr.kind == "itm1") & (tr.mult == 2.0)], *HOLDOUT)
    for vid in vids:
        d = {}
        for kind in ("itm1", "atm"):
            for mult in MULTS:
                x = tr[(tr.vid == vid) & (tr.kind == kind) & (tr.mult == mult)]
                if len(x):
                    d[f"{kind}_{int(mult)}x"] = stats(x, *HOLDOUT)
        s2 = d.get("itm1_2x", {})
        if vid in fin:
            d["pass"] = dict(net_pos=bool(s2.get("net", 0) > 0), t_ge_2=bool((s2.get("t") or -99) >= 2.0),
                             beats_app=bool(s2.get("net", 0) > app["net"]))
            d["pass"]["all"] = all(d["pass"].values())
        res[vid] = d
    js["holdout"] = dict(read=True, read_at=HOLDOUT_FLAG.read_text().strip(), span=[str(HOLDOUT[0]), str(HOLDOUT[1])],
                         finalists=fin, results=res)
    (RES / "r203.json").write_text(json.dumps(js, indent=1, default=str))
    for vid in fin:
        s = res[vid].get("itm1_2x", {})
        reg.loc[reg.vid == vid, "holdout_net_2x"] = s.get("net")
        reg.loc[reg.vid == vid, "holdout_t_2x"] = s.get("t")
        reg.loc[reg.vid == vid, "holdout_trades_2x"] = s.get("trades")
        reg.loc[reg.vid == vid, "holdout_pass"] = res[vid]["pass"]["all"]
    reg.loc[reg.vid == APP_VID, "holdout_net_2x"] = app["net"]
    reg.loc[reg.vid == APP_VID, "holdout_t_2x"] = app["t"]
    reg.loc[reg.vid == APP_VID, "holdout_trades_2x"] = app["trades"]
    reg.to_csv(RES / "registry.csv", index=False)
    import r203html as H
    H.write(reg, js["detail"], RES / "heatmap.html", holdout=js["holdout"])
    print(json.dumps(js["holdout"], indent=1, default=str))


if __name__ == "__main__":
    {"parity": cmd_parity, "run": cmd_run, "report": cmd_report, "holdout": cmd_holdout}.get(
        (sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
