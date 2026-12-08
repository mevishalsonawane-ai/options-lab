"""R199 Liquidity 15+5 dataset (PREREG.md, Amendment B): one row per raw signal of R197 fk_liq's 10 books, Aug 2021 -
13 Nov 2026, with the causal features (liqfeatures.py) and the exit-free labels. No model is trained here.

    python3 -I research/hunt/r199_ml_signals/data/liqdata.py prep a       # BANKNIFTY 2021-23 tables (Drive files copied first)
    python3 -I research/hunt/r199_ml_signals/data/liqdata.py prep b       # Jan - Jun 2024 tables, all five indices
    python3 -I research/hunt/r199_ml_signals/data/liqdata.py seg a|b|c    # one era's rows -> ~/.cache/iraalgo/r199/liq/seg_<x>.parquet
    python3 -I research/hunt/r199_ml_signals/data/liqdata.py combine      # -> ~/.cache/iraalgo/r199/liq_dataset.parquet + parity

Three eras, each in its own process (R196's modules read their paths at import, as R198 does):
  a  1 Aug 2021 - 31 Dec 2023   R198's tables (r198cfg.setup_liq's lake and cache) + BANKNIFTY built here
  b  1 Jan - 30 Jun 2024        built here from the joined lake's 2024 files, index history from late Dec 2023
  c  1 Jul 2024 - 13 Nov 2026   R196's own tables and signals (the R197 audit's source), read only

Candidates = R197's "raw" (fk_liq PREREG Suite 3): LiquidityRules' own signal with its own rules only (room, no entry on the
index's expiry day, sessions >= 300 minutes), no wick / straddle gate, every book. A candidate with no option print at its
entry minute (or no ATM strike) is logged in drops_<x>.parquet and dropped. Signal source: the index; only the ATM option
(and 1-ITM as a second label set) is bought. Big files stay in ~/.cache/iraalgo/r199 (never git). Plain-English notes,
30 Nov 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
HUNT = ROOT / "research" / "hunt"
R196L = HUNT / "r196_pr19_reproduce" / "liq"
R197 = HUNT / "r197_gemini_catalogue" / "fk_liq"
CACHE = Path(os.environ.get("R199_OUT", "~/.cache/iraalgo/r199")).expanduser()
LIQ = CACHE / "liq"
DATASET = CACHE / "liq_dataset.parquet"
JOINED = Path("~/.cache/iraalgo/r186ext_nov/lake_joined").expanduser()
R198_LAKE = Path("~/.cache/iraalgo/r198_lake").expanduser()
R198_OUT = Path("~/.cache/iraalgo/r198").expanduser()
R196_OUT = Path("~/.cache/iraalgo/r196").expanduser()
R197_OUT = Path("~/.cache/iraalgo/r197").expanduser()
BN_LAKE = LIQ / "bn_lake"                     # opt_BANKNIFTY_WEEK_2021..2023 copied from Drive (options_rolling_1m)

for p in (HERE, ROOT, ROOT / "research"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

BOOKS10 = ("FIN30", "MID15", "NIFTY15", "SENSEX15", "BN15", "FIN5", "MID5", "NIFTY5", "SENSEX5", "BN5")   # R197 order
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
SEGS = {
    "a": dict(first=date(2021, 8, 1), last=date(2023, 12, 31), hist_from=date(2020, 12, 1), build_last=date(2023, 12, 31),
              lake=LIQ / "lake_a", out=LIQ / "seg_a"),
    "b": dict(first=date(2024, 1, 1), last=date(2024, 6, 30), hist_from=date(2023, 12, 15), build_last=date(2024, 7, 12),
              lake=LIQ / "lake_b", out=LIQ / "seg_b"),
    "c": dict(first=date(2024, 7, 1), last=date(2026, 11, 13), hist_from=date(2024, 6, 20), build_last=date(2026, 11, 13),
              lake=JOINED, out=R196_OUT),
}
HORIZONS = (15, 30, 60)
EPOCH = date(1970, 1, 1)
TICK = 0.05
X1 = dict(stop=0.30, lock_arm=1000.0, lock_gap=500.0, tmax=60)


# ------------------------------------------------------------------------------------------------ pure: fills and labels
def _ticks(v5_lots: float) -> float:
    """R29's half-spread in ticks by the 5-minute volume in lots (sim._ticks)."""
    return 1.0 if v5_lots >= 20.0 else (2.0 if v5_lots > 0.0 else 4.0)


def _v5(v, row: int, qty: float) -> float:
    """R29 sim._v5: volume of rows row-4..row (finite ones) in lots."""
    w = np.asarray(v, float)[max(0, row - 4):row + 1]
    return float(np.nansum(w) / qty) if len(w) else 0.0


def _r2(x: float) -> float:
    return float(np.round(x * 100.0) / 100.0)


def entry_fill(P, t: int, qty: float, sm: float) -> float:
    """R29's buy at the open of row t + 1: open x 1.0005 + half-spread ticks (by rows t-4..t's volume) x sm. NaN when
    that minute has no positive open."""
    e = t + 1
    if e >= P.shape[1] or not np.isfinite(P[0, e]) or P[0, e] <= 0:
        return float("nan")
    return _r2(float(P[0, e]) * 1.0005) + _ticks(_v5(P[4], t, qty)) * sm * TICK


def sell_fill(px: float, P, row: int, qty: float, sm: float) -> float:
    """R29's market sell at `px` in row `row`: px x 0.9995 less the half-spread ticks of rows row-5..row-1, floored at 0."""
    return max(_r2(px * 0.9995) - _ticks(_v5(P[4], row - 1, qty)) * sm * TICK, 0.0)


def fwd_labels(P, t: int, sq: int, qty: float, net_fn, sm: float = 2.0, horizons=HORIZONS, mfe_n: int = 60) -> dict:
    """PREREG labels 1-2 for one bought option. P: (5, 375) O H L C V of the strike; entry at the open of e = t + 1 (R29's
    fill at `sm` x the half-spread). ret<h> = net_fn(entry, exit) of a market sell at the open of row e + h (the square-off
    row sq if that is later; flagged); a missing open there sells at the last close in e..row-1 (R29's rule). mfe / mae =
    the best high / worst low of rows e .. e + mfe_n - 1 (before sq) over the entry, minus 1. Reads O H L C only from
    rows >= e and volume only from rows t-4..t (the entry's spread rule) and the rows before each exit."""
    out = {"entry": entry_fill(P, t, qty, sm)}
    e = t + 1
    if not np.isfinite(out["entry"]):
        for h in horizons:
            out[f"ret{h}"] = np.nan
            out[f"cut{h}"] = False
        out["mfe"] = out["mae"] = np.nan
        return out
    o, hi, lo, c = P[0], P[1], P[2], P[3]
    for h in horizons:
        r = e + h
        cut = r >= sq
        r = min(r, sq)
        px = float(o[r]) if r < len(o) and np.isfinite(o[r]) else np.nan
        if not np.isfinite(px):
            cc = c[e:r]
            cc = cc[np.isfinite(cc)]
            px = float(cc[-1]) if len(cc) else float(o[e])
        out[f"ret{h}"] = float(net_fn(out["entry"], sell_fill(px, P, r, qty, sm)))
        out[f"cut{h}"] = bool(cut)
    end = min(e + mfe_n, sq)
    hh, ll = hi[e:end], lo[e:end]
    hh, ll = hh[np.isfinite(hh)], ll[np.isfinite(ll)]
    out["mfe"] = float(hh.max() / out["entry"] - 1.0) if len(hh) else np.nan
    out["mae"] = float(ll.min() / out["entry"] - 1.0) if len(ll) else np.nan
    return out


def dated_net_fn(costs, d: date, qty: float, bse: bool):
    """net(entry, exit) of one lot bought and sold at the charges in force on day d (Costs('dated'), R198's primary)."""
    dn = np.array([(d - EPOCH).days])
    q = np.array([float(qty)])

    def f(entry, exit_px):
        if not (np.isfinite(entry) and np.isfinite(exit_px)):
            return np.nan
        ch = costs.charge(True, np.array([entry]), q, dn, bse) + costs.charge(False, np.array([exit_px]), q, dn, bse)
        return float((exit_px - entry) * qty - ch[0])
    return f


# ------------------------------------------------------------------------------------------------ era set-up
def setup(name: str, building: bool = False):
    """Point R196's Liquidity modules at era `name` (paths before import, window after), as r198cfg.setup_liq does."""
    s = SEGS[name]
    env = {"IRAALGO_LAKE": str(s["lake"]), "R29_OUT": str(s["out"] / "r29"), "R196_OUT": str(s["out"]),
           "R196_LAKE": str(s["lake"])}
    if "liq196cfg" in sys.modules:
        K = sys.modules["liq196cfg"]
        if Path(K.OUT) != s["out"]:
            raise RuntimeError("R196 was imported with other paths; run each era in its own process")
    for k, v in env.items():
        os.environ[k] = v
    for p in (R196L, HUNT / "r196_pr19_reproduce" / "r72", R197):
        if str(p) not in sys.path:
            sys.path.append(str(p))
    import liq196cfg as K
    assert Path(K.OUT) == s["out"] and Path(K.K29.LAKE) == s["lake"] and Path(K.K29.OUT) == s["out"] / "r29"
    K.K29.LAST_DAY = s["build_last"] if building else max(s["last"], s["build_last"])
    K.FIRST_TRADE = s["first"]
    K.HIST_FROM = s["hist_from"]
    K.LAST = s["build_last"] if building else s["last"]
    return K


def _link(src: Path, dst: Path):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        dst.symlink_to(src)


def make_lakes():
    """Symlink lakes (no copies): a = R198's lake + the BANKNIFTY files; b = Dec 2023 index files (history) + 2024 files."""
    for f in R198_LAKE.glob("*.parquet"):
        _link(f, SEGS["a"]["lake"] / f.name)
    for f in BN_LAKE.glob("opt_BANKNIFTY_WEEK_*.parquet"):
        _link(f, SEGS["a"]["lake"] / f.name)
    for f in R198_LAKE.glob("index_1m_*_2023.parquet"):
        _link(f, SEGS["b"]["lake"] / f.name)
    for u in UNDS + ("INDIAVIX",):
        _link(JOINED / f"index_1m_{u}_2024.parquet", SEGS["b"]["lake"] / f"index_1m_{u}_2024.parquet")
    for u in UNDS:
        _link(JOINED / f"opt_{u}_WEEK_2024.parquet", SEGS["b"]["lake"] / f"opt_{u}_WEEK_2024.parquet")
    # era a reuses R198's built tables for the four Ex-BN indices (links; BANKNIFTY is built here)
    out = SEGS["a"]["out"]
    for u in ("NIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX"):
        _link(R198_OUT / "r29" / f"idx_{u}.parquet", out / "r29" / f"idx_{u}.parquet")
        _link(R198_OUT / "r29" / f"opt_{u}.npz", out / "r29" / f"opt_{u}.npz")
        for g in ("strad", "liq_iv"):
            _link(R198_OUT / f"{g}_{u}.npz", out / f"{g}_{u}.npz")


def cmd_prep(name: str):
    make_lakes()
    if name == "c":
        raise SystemExit("era c is R196's own tables (read only)")
    K = setup(name, building=True)
    import liq196data as RD
    SEGS[name]["out"].mkdir(parents=True, exist_ok=True)
    (SEGS[name]["out"] / "r29").mkdir(parents=True, exist_ok=True)
    info = {}
    for u in (("BANKNIFTY",) if name == "a" else UNDS):
        info[u] = RD.build(u)
        RD.load_iv(u)
        print(info[u], flush=True)
    (SEGS[name]["out"] / "build_info.json").write_text(json.dumps(info, indent=1, default=str))


# ------------------------------------------------------------------------------------------------ era rows
def seg_signals(name: str, K) -> pd.DataFrame:
    """The 10 books' signals of the era (R196's liq196signals rows)."""
    import liq196signals as SG
    s = SEGS[name]
    if name == "c":
        S = pd.read_parquet(R196_OUT / "signals.parquet")
    else:
        p = s["out"] / "signals10.parquet"
        if p.exists():
            S = pd.read_parquet(p)
        else:
            if name == "a":
                S8 = pd.read_parquet(R198_OUT / "signals.parquet")
                bn = SG.index_signals("BANKNIFTY", {b: K.BOOKS[b] for b in ("BN15", "BN5")})
                S = pd.concat([S8, bn], ignore_index=True)
            else:
                S = pd.concat([SG.index_signals(u, {b: K.BOOKS[b] for b in BOOKS10}) for u in UNDS], ignore_index=True)
            S.to_parquet(p)
    S["day"] = pd.to_datetime(S.day).dt.date
    S["short_day"] = S.short_day.astype(bool)
    S = S[S.book.isin(BOOKS10) & (S.day >= s["first"]) & (S.day <= s["last"])].reset_index(drop=True)
    return S


def day_arrays(D29, und: str) -> tuple[dict, list]:
    """{day ordinal: (o, h, l, c) (375,) each} of the index's good minutes, and the sorted session ordinals."""
    M = D29.load_index(und)
    M = M[M.flag == "ok"]
    out = {}
    for d, x in M.groupby(pd.to_datetime(M.day).dt.date):
        a = np.full((4, 375), np.nan)
        mm = x.minute.values
        a[0, mm], a[1, mm], a[2, mm], a[3, mm] = x.open.values, x.high.values, x.low.values, x.close.values
        out[d.toordinal()] = a
    return out, sorted(out)


def vix_arrays(D29, lake: Path) -> dict:
    out = {}
    for p in sorted(lake.glob("index_1m_INDIAVIX_*.parquet")):
        x = D29._read(p, ["ts", "close"])
        x = x[np.isfinite(x.close) & (x.close > 0)]
        for d, g in x.groupby(x.ts.dt.date):
            a = out.setdefault(d.toordinal(), np.full(375, np.nan))
            a[g.m.values] = g.close.values
    return out


def oi_arrays(D29, lake: Path, und: str, keys: set) -> dict:
    """{(day ordinal, 'C'/'P', strike): (375,) OI} for the wanted keys, from the era's nearest-expiry files (r197build's
    oi_table rule: first print of a minute kept)."""
    out = {}
    if not keys:
        return out
    days = {k[0] for k in keys}
    for p in sorted(lake.glob(f"opt_{und}_WEEK_*.parquet")):
        o = D29._read(p, ["ts", "side", "strike", "oi"])
        o["d"] = o.ts.dt.date.map(date.toordinal).astype(np.int64)
        o = o[o.d.isin(days)]
        if not len(o):
            continue
        o["s"] = o.side.astype(str).str[0].str.upper()
        o = o.drop_duplicates(["d", "m", "s", "strike"], keep="first")
        o["k"] = list(zip(o.d, o.s, o.strike.astype(float)))
        o = o[o.k.isin(keys)]
        for k, g in o.groupby("k"):
            a = out.setdefault(k, np.full(375, np.nan))
            a[g.m.values] = g.oi.values.astype(float)
        del o
    return out


def cmd_seg(name: str):
    import liqfeatures as LF
    K = setup(name)
    import liq196study as LS
    import liq196sim as SM
    import r29data as D29
    import sim as S29
    from obuy.costs import Costs
    dated = Costs("dated")
    s = SEGS[name]
    S = seg_signals(name, K)
    data = LS.Data()
    v = LS._v(books=BOOKS10, wick=None, straddle=None)          # R197's raw: room, no expiry day, >= 300 minutes
    cands, gate_drops = LS.candidates(S, v, data)
    print(name, "signals", len(S), "candidates", len(cands), gate_drops, flush=True)
    idx = {u: day_arrays(D29, u) for u in UNDS}
    vix = vix_arrays(D29, s["lake"])
    vix_days = sorted(vix)
    # signals known per day (every book, before any gate; short days have none)
    live = S[~S.short_day]
    sig_day = {}
    for r in live.itertuples():
        sig_day.setdefault(r.day.toordinal(), []).append((r.und, int(r.done), int(r.side), r.book))
    # ATM strike and the OI keys each candidate needs
    need = {}
    for c in cands:
        op = data.op[c["und"]]
        k = S29.strike_for(op, c["d_ord"], c["t"], "C", 0, K.STEP[c["und"]])
        c["k0"] = k
        if k is not None:
            st = K.STEP[c["und"]]
            for sd in ("C", "P"):
                for kk in (k - st, k, k + st):
                    need.setdefault(c["und"], set()).add((c["d_ord"], sd, float(kk)))
    ois = {u: oi_arrays(D29, s["lake"], u, ks) for u, ks in need.items()}
    print(name, "oi keys", {u: len(x) for u, x in ois.items()}, flush=True)
    rows, drops = [], []
    for c in cands:
        und, d_ord, t, side = c["und"], c["d_ord"], c["t"], int(c["side"])
        d = c["day"]
        op = data.op[und]
        step = K.STEP[und]
        qty = float(K.lot(und, d))
        bse = und in K.BSE
        typ = "C" if side > 0 else "P"
        base = dict(day=d, und=und, book=c["book"], minutes=int(c["minutes"]), side=side, t=int(t),
                    signal_minute=int(c["done"]), seg=name)
        k = S29.strike_for(op, d_ord, t, typ, 0, step)
        P = op.path(d_ord, typ, k) if k is not None else None
        if k is None or P is None or not np.isfinite(P[0, t + 1]) or P[0, t + 1] <= 0:
            drops.append(dict(base, why="no_atm_strike" if k is None else "no_option_minute"))
            continue
        net_d = dated_net_fn(dated, d, qty, bse)
        sq = S29.sq_row(op, d_ord)
        lab = fwd_labels(P, t, sq, qty, net_d, 2.0)
        ki = S29.strike_for(op, d_ord, t, typ, 1, step)
        Pi = op.path(d_ord, typ, ki) if ki is not None else None
        labi = fwd_labels(Pi, t, sq, qty, net_d, 2.0) if Pi is not None else None
        # references (never for fitting): X1, X4 and the app's exits on R29's engine, 1x and 2x
        ref = {}
        cost1 = SM.rt_cost(float(P[0, t + 1]), qty, bse)
        for sm, tag in ((1.0, "1x"), (2.0, "2x")):
            e1, x1, xr1, why1 = SM.x1(P, t, sq, X1["stop"], X1["lock_arm"], X1["lock_gap"], X1["tmax"], qty, sm,
                                      SM.INF, SM.INF, cost1)
            ref[f"x1_net_{tag}"] = net_d(e1, x1)
            ref[f"x1_exit_row_{tag}"] = int(xr1)
            ref[f"x1_reason_{tag}"] = SM.REASONS.get(int(why1), str(why1))
            if tag == "1x":
                ref["x1_entry_1x"] = float(e1)
                ref["x1_net_1x_appch"] = float(S29.net(np.array([e1]), np.array([x1]), np.array([qty]), bse)[0])
                ref["buy_cost_1x"] = float(e1 * qty + S29.COSTS.charge(True, np.array([e1]), np.array([qty]), bse=bse)[0])
            e4, x4, xr4, why4, _ = S29.run(P, t, sq, "X4", qty, sm)
            ref[f"x4_net_{tag}"] = net_d(e4, x4)
            sqa = K.SQ_APP_EXPIRY if d_ord in op.expiry else K.SQ_APP
            IH, IL = data.ix[und].get(d_ord, (np.full(K.N, np.nan), np.full(K.N, np.nan)))
            fx = int(c["exit_at"]) - K.OPEN_M if np.isfinite(c["exit_at"]) else -1
            ea, xa, xra, whya = SM.app(P, IH, IL, t, side, c["level"], c["target"], K.IDX_STOP[und], fx, sqa, qty, sm,
                                       cost1, bse)
            ref[f"app29_net_{tag}"] = net_d(ea, xa)
            ref[f"app29_reason_{tag}"] = SM.REASONS.get(int(whya), str(whya))
        # features
        A = idx[und][0].get(d_ord)
        sess = idx[und][1]
        i = int(np.searchsorted(sess, d_ord))
        prev = idx[und][0].get(sess[i - 1]) if i > 0 else None
        hist = []
        for dd in sess[max(0, i - 12):i]:
            if dd >= d_ord - 10:
                a = idx[und][0][dd]
                dt = date.fromordinal(dd)
                hist += [(dt, K.OPEN_M + m, float(a[0, m]), float(a[1, m]), float(a[2, m]), float(a[3, m]))
                         for m in range(375) if np.isfinite(a[:, m]).all()]
        pc = prev[3][np.isfinite(prev[3])] if prev is not None else np.array([])
        j = int(np.searchsorted(vix_days, d_ord))
        vprev = vix[vix_days[j - 1]] if j > 0 else None
        vpc = vprev[np.isfinite(vprev)] if vprev is not None else np.array([])
        daysig = sig_day.get(d_ord, [])
        ctx = LF.DayCtx(und=und, d_ord=d_ord, o=A[0], h=A[1], l=A[2], c=A[3], hist=hist,
                        prev_close=float(pc[-1]) if len(pc) else np.nan,
                        prev_high=float(np.nanmax(prev[1])) if prev is not None else np.nan,
                        prev_low=float(np.nanmin(prev[2])) if prev is not None else np.nan,
                        vix=vix.get(d_ord), vix_prev_close=float(vpc[-1]) if len(vpc) else np.nan,
                        iv=data.iv[und].get(d_ord), strad=data.strad[und].get(d_ord),
                        expiries=tuple(sorted(op.expiry)), sessions=tuple(sess),
                        sigs=[(u, dn, sd) for u, dn, sd, _ in daysig],
                        book_sigs={b: [(dn, sd) for u, dn, sd, bb in daysig if bb == b]
                                   for b in BOOKS10 if K.BOOKS[b][0] == und},
                        oi={(sd, kk): ois.get(und, {})[(d_ord, sd, kk)] for sd in ("C", "P")
                            for kk in (c["k0"] - step, c["k0"], c["k0"] + step)
                            if c["k0"] is not None and (d_ord, sd, kk) in ois.get(und, {})})
        f = LF.features(ctx, dict(t=t, done=int(c["done"]), side=side, minutes=int(c["minutes"]), book=c["book"],
                                  level=float(c["level"]), o=float(c["o"]), h=float(c["h"]), l=float(c["l"]),
                                  c=float(c["c"]), strike=float(c["k0"]) if c["k0"] is not None else np.nan,
                                  step=step, v=P[4], qty=qty, strad=float(c["strad"])))
        row = dict(base, era="post" if d >= LF.F.SEBI_CHANGE else "pre", strike=float(k),
                   strike_itm1=float(ki) if Pi is not None else np.nan, lots=1, qty=qty,
                   expiry_day=bool(d_ord in op.expiry), level=float(c["level"]), target=float(c["target"]),
                   sig_o=float(c["o"]), sig_h=float(c["h"]), sig_l=float(c["l"]), sig_c=float(c["c"]),
                   entry_row=int(t + 1), entry_2x=lab["entry"])
        row.update(f)
        for h in HORIZONS:
            row[f"ret{h}"] = lab[f"ret{h}"]
            row[f"ret{h}_cut"] = lab[f"cut{h}"]
        row["mfe60"], row["mae60"] = lab["mfe"], lab["mae"]
        row["y"] = float(lab["ret30"] > 0) if np.isfinite(lab["ret30"]) else np.nan
        for h in HORIZONS:
            row[f"ret{h}_itm1"] = labi[f"ret{h}"] if labi else np.nan
        row["mfe60_itm1"] = labi["mfe"] if labi else np.nan
        row["mae60_itm1"] = labi["mae"] if labi else np.nan
        row["y_itm1"] = float(labi["ret30"] > 0) if labi and np.isfinite(labi["ret30"]) else np.nan
        row.update(ref)
        rows.append(row)
    df = pd.DataFrame(rows)
    dr = pd.DataFrame(drops if drops else [dict(day=None, und=None, book=None, why=None)]).dropna(how="all")
    LIQ.mkdir(parents=True, exist_ok=True)
    df.to_parquet(LIQ / f"seg_{name}.parquet", index=False)
    dr.to_parquet(LIQ / f"drops_{name}.parquet", index=False)
    info = dict(signals=int(len(S)), short_day_book_days=int(S.short_day.sum()), gate_drops=gate_drops,
                candidates=len(cands), rows=len(df), dropped_no_option=len(dr))
    (LIQ / f"info_{name}.json").write_text(json.dumps(info, indent=1, default=str))
    print(name, info, flush=True)


# ------------------------------------------------------------------------------------------------ combine and parity
def walk_table(df: pd.DataFrame, books) -> pd.DataFrame:
    """R197's one-position walk input from dataset rows: ok = filled and the Rs 56k check, HTF-first order."""
    pos = {b: i for i, b in enumerate(books)}
    x = df[df.book.isin(books)].copy()
    x["arm"] = "LIQ"
    x["er"] = x.entry_row
    x["exit_row"] = x.x1_exit_row_1x
    x["ok"] = np.isfinite(x.x1_entry_1x) & (x.buy_cost_1x <= 56_000.0)
    x["order"] = [-m * 100 + pos[b] for m, b in zip(x.minutes, x.book)]
    x["cost"] = 0.0
    x["fkn"] = np.nan
    x["net"] = x.x1_net_1x_appch
    return x


def parity(df: pd.DataFrame) -> dict:
    """Era c against R197's audit (every candidate: count and X1 net) and the two walks (R197 raw10, R196 H)."""
    sys.path.append(str(R197))
    import r197rules as R
    sys.path.append(str(R196L))
    a = pd.read_parquet(R197_OUT / "liq_audit.parquet")
    a = a[a.book.isin(BOOKS10)].copy()
    a["day"] = pd.to_datetime(a.day).dt.date
    c = df[df.seg == "c"]
    key = ["und", "day", "book", "t", "side"]
    m = c.merge(a[key + ["why", "net", "entry"]], on=key, how="outer", indicator=True)
    both = m[m._merge == "both"]
    taken = both[both.why == "taken"]
    diff = (taken.x1_net_1x_appch - taken.net).abs()
    out = dict(audit_candidates=int(len(a)), audit_filled=int(a.why.isin(["taken", "account"]).sum()),
               audit_no_fill=int((a.why == "no_fill").sum()), ours_rows_c=int(len(c)),
               only_audit=int((m._merge == "right_only").sum()), only_ours=int((m._merge == "left_only").sum()),
               only_audit_why=m[m._merge == "right_only"].why.value_counts().to_dict(),
               x1_net_compared=int(len(taken)), x1_net_max_abs_diff=round(float(diff.max()), 6) if len(diff) else None)
    res = json.loads((R197 / "results" / "r197_liqbooks.json").read_text())["raw10"]
    w = R.shared_walk(walk_table(c, BOOKS10), "liq")
    out["raw10_walk"] = {}
    for p, (x, y) in (("design", (date(2024, 7, 1), date(2025, 12, 31))), ("jan_oct_2026", (date(2026, 1, 1), date(2026, 10, 31))),
                      ("nov_2026", (date(2026, 11, 1), date(2026, 11, 13))), ("jul24_oct26", (date(2024, 7, 1), date(2026, 10, 31)))):
        s = R.summary(R.in_period(w, x, y))
        out["raw10_walk"][p] = dict(ours=(s["trades"], s["net"]), r197=(res[p]["trades"], res[p]["net"]))
    import liq196signals as SG
    wt = walk_table(c, BOOKS10)
    up3 = np.array([SG.passes_wick(o, h, l, cc, sd, 0.35) for o, h, l, cc, sd in zip(wt.sig_o, wt.sig_h, wt.sig_l, wt.sig_c, wt.side)])
    up3 &= np.isfinite(wt.strad_vs_0920.values) & (wt.strad_vs_0920.values > 0)
    wh = R.shared_walk(wt[up3], "liq")
    H = pd.read_parquet(R196_OUT / "liq_trades_H.parquet")
    out["r196_H"] = dict(ours=(int(len(wh)), round(float(wh.net.sum()))), r196=(int(len(H)), round(float(H.net.sum()))))
    # era a: R198's Liq A (8 Ex-BN books, UP-3, one position) on the same rows, app-rate nets
    ex = ("FIN30", "MID15", "NIFTY15", "SENSEX15", "FIN5", "MID5", "NIFTY5", "SENSEX5")
    aa = df[(df.seg == "a")]
    wa = walk_table(aa, ex)
    g = np.array([SG.passes_wick(o, h, l, cc, sd, 0.35) for o, h, l, cc, sd in zip(wa.sig_o, wa.sig_h, wa.sig_l, wa.sig_c, wa.side)])
    g &= np.isfinite(wa.strad_vs_0920.values) & (wa.strad_vs_0920.values > 0)
    wA = R.shared_walk(wa[g], "liq")
    ref = pd.read_parquet(R198_OUT / "r198_liq_A.parquet")
    ref["day"] = pd.to_datetime(ref.day).dt.date
    ref = ref[ref.day >= SEGS["a"]["first"]]
    out["r198_liqA_from_aug2021"] = dict(ours=(int(len(wA)), round(float(wA.net.sum()))),
                                         r198=(int(len(ref)), round(float(ref.net_app.sum()))))
    return out


def cmd_combine():
    parts = [pd.read_parquet(LIQ / f"seg_{x}.parquet") for x in SEGS]
    df = pd.concat(parts, ignore_index=True)
    df["day"] = pd.to_datetime(df.day).dt.date
    df = df.sort_values(["day", "signal_minute", "und", "book"], kind="mergesort").reset_index(drop=True)
    a = LIQ / "app186.parquet"                          # liqapp.py: the app's exits on R198's engine (from 20 Nov 2024)
    if a.exists():
        ap = pd.read_parquet(a)
        ap["day"] = pd.to_datetime(ap.day).dt.date
        df = df.merge(ap, on=["und", "day", "book", "t", "side"], how="left", validate="one_to_one")
    else:
        df["app_net_1x"] = df["app_net_2x"] = np.nan
        df["app_reason"], df["app_fx_matched"] = None, False
    df["app_fx_matched"] = df.app_fx_matched.fillna(False).astype(bool)
    p = parity(df)
    print(json.dumps(p, indent=1, default=str), flush=True)
    (LIQ / "parity.json").write_text(json.dumps(p, indent=1, default=str))
    df.to_parquet(DATASET, index=False)
    print("rows", len(df), "->", DATASET)


def _md(t: pd.DataFrame) -> str:
    cols = [str(c) for c in t.columns]
    lines = ["| " + " | ".join([t.index.name or ""] + cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for i, r in t.iterrows():
        lines.append("| " + " | ".join([str(i)] + [("" if (isinstance(v, float) and np.isnan(v)) else
                                                     (f"{v:,.3f}" if isinstance(v, float) else str(v))) for v in r]) + " |")
    return "\n".join(lines)


def cmd_report():
    import liqfeatures as LF
    df = pd.read_parquet(DATASET)
    df["day"] = pd.to_datetime(df.day).dt.date
    df["year"] = [d.year for d in df.day]
    par = json.loads((LIQ / "parity.json").read_text())
    info = {x: json.loads((LIQ / f"info_{x}.json").read_text()) for x in SEGS}
    dr = pd.concat([pd.read_parquet(LIQ / f"drops_{x}.parquet") for x in SEGS], ignore_index=True)
    dr["year"] = [pd.Timestamp(d).year for d in dr.day]
    L = ["# R199 Liquidity 15+5 dataset (data only; no model, no feature-label numbers)", "",
         "Written 30 Nov 2026 for Boss by `liqdata.py` (PREREG.md, Amendment B). One row per raw signal of R197 fk_liq's 10",
         "books (room, no expiry-day entry, sessions >= 300 minutes; no wick / straddle / FK gate, no walk) that has an option",
         "print at its entry minute, 1 Aug 2021 - 13 Nov 2026. Signal source: the index; only the option is bought (ATM; 1-ITM",
         "as a second label set). Dataset: `~/.cache/iraalgo/r199/liq_dataset.parquet` (outside git), "
         f"{len(df):,} rows x {df.shape[1] - 1} columns.", "",
         "## Funnel per era", "",
         "| era | dates | signals (10 books) | short-day book-days | room fails | expiry day | candidates | no option minute | rows |",
         "|---|---|---|---|---|---|---|---|---|"]
    for x, s in SEGS.items():
        i = info[x]
        g = i["gate_drops"]
        L.append(f"| {x} | {s['first']} - {s['last']} | {i['signals']:,} | {g.get('short_day', 0)} | {g.get('room', 0):,} | "
                 f"{g.get('expiry_day', 0)} | {i['candidates']:,} | {i['dropped_no_option']} | {i['rows']:,} |")
    L += ["", "Each era's levels start from its own history (as R196 / R198). Indices with no options yet (SENSEX before May",
          "2023, MIDCPNIFTY's thin 2022, FINNIFTY's thin 2021) lose their candidates as \"no option minute\"; on such days R29's",
          "expiry detection has no series, so an expiry-day signal there is dropped as no option rather than as expiry day.", "",
          "## Rows per year and index", "", _md(pd.crosstab(df.year, df.und, margins=True, margins_name="all").rename_axis("year")), "",
          "## Rows per year and book", "", _md(pd.crosstab(df.year, df.book, margins=True, margins_name="all").rename_axis("year")), "",
          "## Candidates dropped for no option minute (or no ATM strike)", "",
          _md(pd.crosstab(dr.year, dr.und, margins=True, margins_name="all").rename_axis("year")) if len(dr) else "None.", "",
          "Reasons: " + ", ".join(f"{k} {v}" for k, v in dr.why.value_counts().items()) + ".", "",
          "## Share missing per feature (NaN), by era", ""]
    miss = pd.DataFrame({x: df[df.seg == x][list(LF.FEATURES)].isna().mean() for x in SEGS})
    miss["all"] = df[list(LF.FEATURES)].isna().mean()
    miss.index.name = "feature"
    L += [_md(miss.round(3)), "",
          "OI and option volume exist only where the lake has those minutes; ret60_dir is NaN in the first hour (it reads",
          "today only); htf_agree is NaN before the first higher-timeframe bar closes; dte is NaN where no later expiry is",
          "known inside the era (the last days of an era).", "",
          "## Label base rates per year (primary label y = the +30-minute net at 2x cost > 0; ATM, 1 lot, dated charges)", ""]
    g = df.groupby("year")
    base = pd.DataFrame({"rows": g.size(), "y (ATM)": g.y.mean(), "y (1-ITM)": g.y_itm1.mean(),
                         "ret15 > 0": g.ret15.apply(lambda s: (s > 0).mean()),
                         "ret60 > 0": g.ret60.apply(lambda s: (s > 0).mean()),
                         "+30 cut by square-off": g.ret30_cut.mean(),
                         "X1 2x > 0": g.x1_net_2x.apply(lambda s: (s > 0).mean()),
                         "X4 2x > 0": g.x4_net_2x.apply(lambda s: (s > 0).mean()),
                         "app (R29 port) 2x > 0": g.app29_net_2x.apply(lambda s: (s > 0).mean()),
                         "app engine rows": g.app_net_2x.apply(lambda s: int(np.isfinite(s).sum()))})
    base.loc["all"] = [len(df), df.y.mean(), df.y_itm1.mean(), (df.ret15 > 0).mean(), (df.ret60 > 0).mean(),
                       df.ret30_cut.mean(), (df.x1_net_2x > 0).mean(), (df.x4_net_2x > 0).mean(),
                       (df.app29_net_2x > 0).mean(), int(np.isfinite(df.app_net_2x).sum())]
    base.index.name = "year"
    base["rows"] = base["rows"].astype(int).astype(str)
    base["app engine rows"] = base["app engine rows"].astype(int).astype(str)
    L += [_md(base), "",
          "Win shares only (a base rate per label); no rupee total, no feature is compared with a label here.", "",
          "## Parity (era c, 1 Jul 2024 - 13 Nov 2026)", "",
          f"- R197 fk_liq audit, 10 books: {par['audit_candidates']:,} candidates, {par['audit_filled']:,} with an option minute; "
          f"ours {par['ours_rows_c']:,} rows, {par['only_ours']} rows not in the audit, the {par['only_audit']} audit rows we lack are all "
          f"{list(par['only_audit_why'])}. X1 net (today's charges, 1x) on {par['x1_net_compared']:,} shared filled rows: max "
          f"difference Rs {par['x1_net_max_abs_diff']}.",
          "- R197's pooled 10-book raw one-position walk rebuilt from our rows (trades, net): " +
          "; ".join(f"{k} ours {tuple(v['ours'])} vs R197 {tuple(v['r197'])}" for k, v in par["raw10_walk"].items()) + ".",
          f"- R196 variant H (10 books + UP-3 gates, one position): ours {tuple(par['r196_H']['ours'])} vs R196 "
          f"{tuple(par['r196_H']['r196'])}.",
          f"- Era a: R198's Liq A (Ex-BN 8 books, UP-3, today's charges), from 1 Aug 2021: ours "
          f"{tuple(par['r198_liqA_from_aug2021']['ours'])} vs R198 {tuple(par['r198_liqA_from_aug2021']['r198'])}.",
          f"- R198's app engine (liqapp.py) priced {int(np.isfinite(df.app_net_1x).sum()):,} of the "
          f"{int((df.day >= date(2024, 11, 20)).sum()):,} rows from 20 Nov 2024; its index exits were found for "
          f"{int(df.app_fx_matched.sum()):,}.", "",
          "Edge noted: R29's expiry rule needs the next session, so an era's last trading day cannot be found as an expiry",
          "day (29 Dec 2023 in era a, as in R198's own tables; era b's tables run to 12 Jul 2024 to avoid it).", "",
          "## Columns", "",
          "- ids: day, signal_minute (bar close, minute of day), t (its last row), entry_row (t + 1), und, book, minutes, side "
          "(+1 call / -1 put), seg (era a / b / c), era (pre / post 20 Nov 2024), strike (ATM at t), strike_itm1, lots (1), "
          "qty, expiry_day, the signal bar (sig_o/h/l/c), level, target.",
          "- features: " + ", ".join(LF.FEATURES) + ".",
          "- labels (ATM, 2x half-spread, dated charges, 1 lot): entry_2x, ret15 / ret30 / ret60 (Rs; *_cut = sold at the "
          "square-off before the horizon), mfe60 / mae60 (best high / worst low in 60 minutes over the entry, minus 1), "
          "y = ret30 > 0; the same with _itm1.",
          "- references (never for fitting; dated charges): x1_net_1x / _2x, x4_net_1x / _2x, app29_net_1x / _2x (R196's "
          "port of the app's exits on R29's engine, every row), app_net_1x / _2x (R198's app engine, from 20 Nov 2024; "
          "app_fx_matched = its index exits were found), x1_net_1x_appch and buy_cost_1x (parity only)."]
    (HERE / "liq_report.md").write_text("\n".join(L) + "\n")
    print("report written")


if __name__ == "__main__":
    a = sys.argv[1:] or [""]
    if a[0] == "prep":
        cmd_prep(a[1])
    elif a[0] == "seg":
        cmd_seg(a[1])
    elif a[0] == "combine":
        cmd_combine()
    elif a[0] == "report":
        cmd_report()
    else:
        sys.exit(__doc__)
