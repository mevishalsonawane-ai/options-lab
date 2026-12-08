"""R200 R51 Donchian 20 dataset (PREREG.md Amendment D): every raw R51 break on the five indices, Aug 2021 - 13 Nov 2026,
with R199's causal features and exit-free labels. No model is trained here.

    python3 -I research/hunt/r200_overnight/r51/r51data.py base    # candidates, features, R29 labels -> <OUT>/r51_base.parquet
    python3 -I research/hunt/r200_overnight/r51/r51data.py own     # R51's own exits on R29's engine (every row)
    python3 -I research/hunt/r200_overnight/r51/r51data.py app     # the app's exit (R198 APP engine, arm R51, 20 Nov 2024 on)
    python3 -I research/hunt/r200_overnight/r51/r51data.py join    # -> <OUT>/r51_dataset.parquet + data_report.md

OUT = R200_OUT (default ~/.cache/iraalgo/r200), outside git. Everything is R199's r72data.py imported (labels,
row_features, strikes, index minutes, option and straddle loaders); only the candidate rule (R51's single-index break, no
breadth vote), the five traded indices and the BANKNIFTY sources differ. `app` runs in its own process (R186's modules share
names with R29's).

R51's rule (android/engine/.../orb/DonchianArm.kt): the index's 5-minute bars (r196rules.bars5, one continuous series); a
close above the highest high of the previous 20 bars is a call break, below the lowest low a put break (r72rules.Panel's
per-index up / dn flags = R44's donchian); entry at the bar's close, rows 5 - 355 (09:20 - 15:10); never on the index's own
expiry day. Every break bar is a row (no walk, no caps, no Supertrend, no picker).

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
R199D = HUNT / "r199_ml_signals" / "data"
sys.path.insert(0, str(R199D))
import features as F  # noqa: E402
import r72data as R  # noqa: E402

CACHE = R.CACHE
OUT = Path(os.environ.get("R200_OUT", str(CACHE / "r200"))).expanduser()
LIQ = CACHE / "r199" / "liq"
BN_LAKE = LIQ / "bn_lake"                     # opt_BANKNIFTY_WEEK_2021..2023 (Drive copy, R199 Amendment B)
UNDS = R.UNDS                                 # the five indices: all vote in breadth and all are traded (DonchianArm.UNDERLYINGS)
EXEC = UNDS
STEP, BSE, N = R.STEP, R.BSE, R.N
FIRST, LAST, OLD_LAST, NEW_FROM, APP_FROM = R.FIRST, R.LAST, R.OLD_LAST, R.NEW_FROM, R.APP_FROM
FEATURES = R.FEATURES
SRC_EX_BN = dict(R.SRC_DIR)                   # R199's own era tables for the four Ex-BN indices (kept before any switch)


def src_dirs(und: str) -> dict:
    """R29 option / straddle tables by era: R199's for the four Ex-BN indices (as R72), R199 liq's segments for BANKNIFTY."""
    if und == "BANKNIFTY":
        return {"old": LIQ / "seg_a", "h1": LIQ / "seg_b", "new": CACHE / "r196"}
    return dict(SRC_EX_BN)


def load_opts(und: str) -> dict:
    R.SRC_DIR = src_dirs(und)
    return R.load_opts(und)


def load_strad(und: str) -> dict:
    R.SRC_DIR = src_dirs(und)
    return R.load_strad(und)


def opt_files(und: str) -> list:
    old = sorted(R.LAKE_OLD.glob(f"opt_{und}_WEEK_*.parquet"))
    if und == "BANKNIFTY":
        old = sorted(BN_LAKE.glob("opt_BANKNIFTY_WEEK_*.parquet"))
    return old + sorted(R.LAKE_NEW.glob(f"opt_{und}_WEEK_*.parquet"))


def chain_pass(und: str, days: set, keys: set) -> tuple[dict, dict]:
    """r72data.chain_pass with BANKNIFTY's 2021 - 2023 raw files from the Drive copy (same rules, line for line)."""
    R._paths()
    import r29data as D29
    iv, oi = {}, {}
    kdf = pd.DataFrame(sorted(keys), columns=["d", "side", "strike"]) if keys else None
    for p in opt_files(und):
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
    """R51's raw breaks from {und: (d, m, o, h, l, c)} minutes: every 5-minute bar whose close is beyond the previous 20
    bars' extreme (Panel up / dn), entry row 5 - 355, with the bar features and the same-way breadth counts. Each reads
    bars 0..i and panel rows 0..r only."""
    R._paths()
    import r195rules as RR
    import r196rules as RB
    import r72rules as P72
    bars = {u: RB.bars5(*mins[u]) for u in UNDS if u in mins}
    panel = P72.Panel({u: bars[u] for u in bars})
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
        fu = panel.f[u]
        for side, name in ((1, "up"), (-1, "dn")):
            for i in np.flatnonzero(fu[name]):
                i = int(i)
                d = int(D[i])
                er = 5 * (int(B[i]) + 1)
                if d < first.toordinal() or d > last.toordinal() or not (R.FIRST_ENTRY_ROW <= er <= R.LAST_ENTRY_ROW):
                    continue
                r = int(row_of[u][i])
                ch = float(fu["chi"][i] - fu["clo"][i])
                bs = RR.break_strength(H, L, C, i, side)
                out.append(dict(und=u, day=d, er=er, t=er - 1, side="C" if side > 0 else "P", s=int(side), bar_i=i,
                                f_brk_atr=float("nan") if bs is None else bs,
                                f_wick=RR.opposing_wick(O[i], H[i], L[i], C[i], side),
                                f_body=F.body_share(O[i], H[i], L[i], C[i], side),
                                f_breadth5=F.breadth_count(flags[side], panel.rs, r, 1),
                                f_breadth15=F.breadth_count(flags[side], panel.rs, r, 3),
                                ch_width=ch / float(C[i]) * 100.0 if C[i] > 0 else float("nan")))
    out.sort(key=lambda c: (c["day"], c["er"], c["und"], c["side"]))
    return out


# ------------------------------------------------------------------------------------------------ commands
def cmd_base():
    R._paths()
    import r29cfg as K29
    OUT.mkdir(parents=True, exist_ok=True)
    mins = {u: R.index_minutes_all(u) for u in UNDS}
    print("index minutes", {u: len(v[0]) for u, v in mins.items()}, flush=True)
    core = breaks(mins)
    print("raw breaks", len(core), flush=True)
    vix, vprev, _ = R.day_arrays(R.index_minutes_all("INDIAVIX"))
    rows, dropped, ivcheck = [], [], {}
    for u in EXEC:
        cu = [c for c in core if c["und"] == u]
        ix, prev, sessions = R.day_arrays(mins[u])
        opts = load_opts(u)
        strad = load_strad(u)
        expiries = np.array(sorted({d for s, op in opts.items() if op is not None for d in op.expiry if R.src_of(d) == s}),
                            dtype=np.int64)
        need_days, need_keys = set(), set()
        for c in cu:
            op = opts[R.src_of(c["day"])]
            c["exp_day"] = bool(op is not None and c["day"] in op.expiry)
            if c["exp_day"]:
                c["k0"], c["k1"] = None, None
                continue
            c["k0"], c["k1"] = R.strikes(c, op)
            need_days.add(c["day"])
            if c["k0"] is not None:
                need_keys.update(R.oi_keys(c, c["k0"]))
        iv, oi = chain_pass(u, need_days, need_keys)
        R.SRC_DIR = src_dirs(u)
        ivcheck[u] = R._iv_check(u, iv)
        print(u, "breaks", len(cu), "chain", len(iv), len(oi), ivcheck[u], flush=True)
        for c in cu:
            d = c["day"]
            dd = date.fromordinal(d)
            op = opts[R.src_of(d)]
            qty = K29.lot(u, dd)
            ids = dict(day=dd, und=u, side=c["side"], er=c["er"], t=c["t"],
                       signal_time=f"{(555 + c['t']) // 60:02d}:{(555 + c['t']) % 60:02d}",
                       entry_time=f"{(555 + c['er']) // 60:02d}:{(555 + c['er']) % 60:02d}",
                       era="post_sebi" if F.era_of(dd) else "pre_sebi", source=R.src_of(d), strike=c["k0"],
                       strike_itm1=c["k1"], lots=1, qty=int(qty), bar_i=c["bar_i"], ch_width=c["ch_width"])
            if c["exp_day"]:
                dropped.append(dict(ids, reason="own_expiry_day"))
                continue
            if c["k0"] is None:
                dropped.append(dict(ids, reason="no_atm_strike"))
                continue
            P0 = op.path(d, c["side"], c["k0"])
            P1 = op.path(d, c["side"], c["k1"]) if c["k1"] is not None else None
            sq = R._sq_row(op, d)
            lab = R.labels(P0, c["t"], sq, qty, dd, u in BSE)
            if not lab["filled"]:
                dropped.append(dict(ids, reason="no_option_path" if P0 is None else "no_option_minute_at_entry"))
                continue
            lab1 = R.labels(P1, c["t"], sq, qty, dd, u in BSE, "_itm1")
            feats = R.row_features(c, ix.get(d), prev.get(d), vix.get(d), vprev.get(d, (np.nan,))[0], iv.get(d),
                                   strad.get(d), P0, lambda a, b, k: oi.get((a, b, k)), c["k0"], expiries, sessions, qty)
            core_f = {k: c[k] for k in ("f_brk_atr", "f_wick", "f_body", "f_breadth5", "f_breadth15")}
            rows.append({**ids, **core_f, **feats, **{k: v for k, v in lab.items() if k != "filled"}, **lab1})
        del opts, iv, oi
    df = pd.DataFrame(rows).sort_values(["day", "er", "und", "side"], kind="mergesort").reset_index(drop=True)
    dr = pd.DataFrame(dropped)
    df.to_parquet(OUT / "r51_base.parquet", index=False)
    dr.to_parquet(OUT / "r51_dropped.parquet", index=False)
    meta = dict(written=datetime.now(timezone.utc).isoformat(), candidates=len(core), kept=len(df), dropped=len(dr),
                dropped_by_reason=dr.reason.value_counts().to_dict() if len(dr) else {}, iv_vs_saved=ivcheck)
    (OUT / "r51_base_meta.json").write_text(json.dumps(meta, indent=1, default=str))
    print(meta, flush=True)


def cmd_app():
    """The app's exit for R51 (R198 Part 2's fixed-entry pricing: APP on R186's engine, arm R51, its V5 lock L500) at each
    kept candidate from 20 Nov 2024, ATM and 1-ITM, at 1x and 2x; plus R186's own R51 candidates (S6.units) for parity."""
    env = {"IRAALGO_LAKE": str(R.LAKE_NEW), "IRAALGO_CACHE": str(CACHE / "r186ext_nov" / "cache"), "R51_CLEAN": "1",
           "R176_POST": "1"}
    for k, v in env.items():
        os.environ[k] = v
    sys.path.insert(0, str(HUNT / "r198_app_exits"))
    import r198study as A
    A.V5_LOCK.setdefault("R51", "L500")               # the app's V5 for R51 (CLAUDE.md: step lock for R51 / R72)
    base = pd.read_parquet(OUT / "r51_base.parquet")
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
            p1 = eng.price("R51", r.und, D, [c], "APP", A.SLIP1)[0]
            p2 = eng.price("R51", r.und, D, [c], "APP", A.SLIP2)[0]
            if p1 is None:
                x[f"app_cover{sfx}"] = "no_contract_or_fill"
                continue
            x[f"app_cover{sfx}"] = "ok"
            x[f"ref_app_1x{sfx}"] = float(p1["net"])
            x[f"ref_app_2x{sfx}"] = float(p2["net"]) if p2 is not None else float("nan")
            x[f"ref_app_why{sfx}"] = p1["why"]
        rows.append(x)
    df = pd.DataFrame(rows)
    df.to_parquet(OUT / "r51_app.parquet", index=False)
    print("app rows", len(df), df.get("app_cover", pd.Series(dtype=str)).value_counts().to_dict(), flush=True)
    # R186's own R51 candidates (before its walk) on the same span, for the parity check
    try:
        us0, _ = eng.units("R51")
        pr = []
        for key, cands, _res, _how in us0:
            for c in cands:
                pr.append(dict(und=key[0], day=key[1] if type(key[1]) is date else key[1].date(), er=int(c["er"]),
                               side=c["side"] if isinstance(c["side"], str) else ("C" if c["side"] > 0 else "P"),
                               strike=float(c["strike"])))
        pd.DataFrame(pr).to_parquet(OUT / "r186_r51_cands.parquet", index=False)
        print("r186 R51 candidates", len(pr), flush=True)
    except Exception as e:                            # noqa: BLE001 - parity is reported as not done, never faked
        (OUT / "r186_r51_cands.err").write_text(repr(e))
        print("r186 candidates failed", repr(e), flush=True)


OWN = (0.15, R.INF, 0.0, R.INF, 0.0, 0.30, 30)       # R51's own exits on R29's engine: -15% stop, +30% target, 30 minutes


def cmd_own():
    """R51's own exits (DonchianArm.EXITS: -15% / +30% / 30 minutes; R29's square-off 15:20 / 15:05, not the app's 15:15)
    on R29's engine for every kept row, ATM and 1-ITM, 1x and 2x, dated charges: a named exit covering every year
    (`ref_own_*`). Reference / money column only, never a label."""
    R._paths()
    import r29cfg as K29
    import sim as S29
    base = pd.read_parquet(OUT / "r51_base.parquet")
    base["day"] = pd.to_datetime(base.day).dt.date
    rows = []
    for u in EXEC:
        b = base[base.und == u]
        opts = load_opts(u)
        for r in b.itertuples(index=False):
            d = r.day.toordinal()
            op = opts[R.src_of(d)]
            qty = float(K29.lot(u, r.day))
            sq = R._sq_row(op, d)
            x = dict(und=u, day=r.day, er=int(r.er), side=r.side)
            for sfx, k in (("", r.strike), ("_itm1", r.strike_itm1)):
                P = op.path(d, r.side, k) if k is not None and np.isfinite(k) else None
                for mult, tag in ((1.0, "1x"), (2.0, "2x")):
                    if P is None:
                        x[f"ref_own_{tag}{sfx}"] = float("nan")
                        continue
                    en, ex, xr, why, _ = S29.simulate(P, int(r.t), sq, *OWN[:6], OWN[6], qty, mult)
                    x[f"ref_own_{tag}{sfx}"] = R.dated_net(en, ex, qty, r.day, u in BSE)
                    if mult == 1.0:
                        x[f"ref_own_why{sfx}"] = int(why)
            rows.append(x)
        del opts
        print(u, "own done", flush=True)
    pd.DataFrame(rows).to_parquet(OUT / "r51_own.parquet", index=False)


def cmd_join():
    base = pd.read_parquet(OUT / "r51_base.parquet")
    base["day"] = pd.to_datetime(base.day).dt.date
    app = pd.read_parquet(OUT / "r51_app.parquet")
    app["day"] = pd.to_datetime(app.day).dt.date
    df = base.merge(app, on=["und", "day", "er", "side"], how="left")
    df["app_cover"] = df.app_cover.fillna("before_20nov2024")
    df["app_cover_itm1"] = df.app_cover_itm1.fillna("before_20nov2024")
    own = pd.read_parquet(OUT / "r51_own.parquet")
    own["day"] = pd.to_datetime(own.day).dt.date
    df = df.merge(own, on=["und", "day", "er", "side"], how="left")
    assert len(df) == len(base)
    df.to_parquet(OUT / "r51_dataset.parquet", index=False)
    dr = pd.read_parquet(OUT / "r51_dropped.parquet")
    dr["day"] = pd.to_datetime(dr.day).dt.date
    par = parity(df, dr)
    (OUT / "r51_parity.json").write_text(json.dumps(par, indent=1, default=str))
    print("dataset", len(df), OUT / "r51_dataset.parquet", json.dumps(par, default=str), flush=True)


def parity(df: pd.DataFrame, dr: pd.DataFrame) -> dict:
    """(1) R199's R72 dataset: every R72 candidate is also a single-index Donchian break, so each R72 row not on an
    expiry day must be an R51 row with the same strike, labels and shared features (same code, same data). (2) R186's
    own R51 candidates (the app-engine stores, 20 Nov 2024 - 13 Nov 2026, before R186's walk), if `app` saved them."""
    out = {}
    r72 = pd.read_parquet(CACHE / "r199" / "r72_dataset.parquet")
    r72["day"] = pd.to_datetime(r72.day).dt.date
    k = ["und", "day", "er", "side"]
    allc = pd.concat([df[k + ["strike"]].assign(kept=True), dr[k + ["strike"]].assign(kept=False, reason=dr.reason)])
    j = r72.merge(allc, on=k, how="left", suffixes=("", "_51"))
    j72 = r72.merge(df, on=k, how="inner", suffixes=("", "_51"))
    cols = ["ret15", "ret30", "ret60", "mfe60", "mae60", "ref_x1_2x", "ref_x4_2x", "ret30_itm1", "f_ret15", "f_atm_iv",
            "f_oi_own_chg15", "f_vix", "f_dte", "f_brk_atr", "f_wick", "f_breadth5", "f_breadth15"]
    diffs = {}
    for c in cols:
        a, b = j72[c].astype(float), j72[c + "_51"].astype(float)
        both = a.notna() & b.notna()
        diffs[c] = dict(max_abs_diff=float((a[both] - b[both]).abs().max()) if both.any() else None,
                        nan_mismatch=int((a.isna() != b.isna()).sum()))
    out["r72_shared_rows"] = dict(r72_rows=int(len(r72)), found_in_r51_candidates=int(j.kept.notna().sum()),
                                  matched=int(len(j72)), strike_equal=int((j72.strike == j72.strike_51).sum()),
                                  r51_dropped_as=j[j.kept == False].reason.value_counts().to_dict(),  # noqa: E712
                                  max_abs_ret30_diff=diffs["ret30"]["max_abs_diff"], columns=diffs)
    p = OUT / "r186_r51_cands.parquet"
    if p.exists():
        a = pd.read_parquet(p)
        a["day"] = pd.to_datetime(a.day).dt.date
        a = a.drop_duplicates(k)
        lo, hi = a.day.min(), a.day.max()
        mine = allc[(allc.day >= lo) & (allc.day <= hi)]
        mine_ne = mine[~((mine.kept == False) & (mine.get("reason") == "own_expiry_day"))]  # noqa: E712
        res = dict(span=[str(lo), str(hi)], r186_candidates=int(len(a)), mine_raw=int(len(mine)),
                   mine_not_expiry=int(len(mine_ne)))
        for sh in (0, -1, 1, 5, -5):
            b = a.assign(er=a.er + sh)
            m = b.merge(mine_ne, on=k, how="inner", suffixes=("", "_51"))
            res[f"matched_er_shift_{sh}"] = int(len(m))
            if sh == 0:
                res["strike_equal_atm"] = int((m.strike == m.strike_51).sum())
        a1 = a.merge(df[k + ["strike_itm1"]], on=k, how="inner")
        res["strike_equal_itm1"] = int((a1.strike == a1.strike_itm1).sum())
        out["r186_r51"] = res
    else:
        out["r186_r51"] = "not available: " + ((OUT / "r186_r51_cands.err").read_text()
                                               if (OUT / "r186_r51_cands.err").exists() else "app not run")
    return out


if __name__ == "__main__":
    {"base": cmd_base, "own": cmd_own, "app": cmd_app, "join": cmd_join}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
