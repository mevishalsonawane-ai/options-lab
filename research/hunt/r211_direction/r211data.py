"""R211 data (PREREG.md sections 1 - 3): read the lake, build the layers L1 - L4 and the coverage file.
Untrusted data: read with pandas only, run with `python3 -I`.

    python3 -I research/hunt/r211_direction/r211data.py build     # -> ~/.cache/iraalgo/r211/{L1,L2,L3,L4}
    python3 -I research/hunt/r211_direction/r211data.py upload    # -> gdrive:IraAlgo-data-lake/derived/r211 (+ check)

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import glob
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import r211cfg as K  # noqa: E402
import r211lib as L  # noqa: E402

N = K.N
OPEN_MIN = 9 * 60 + 15


def log(*a):
    print(datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def _ist_minutes(ts: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    ts = pd.to_datetime(ts)
    if ts.dt.tz is not None:
        ts = ts.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    return ts.dt.date.to_numpy(), (ts.dt.hour * 60 + ts.dt.minute - OPEN_MIN).to_numpy()


# ================================================================================================ index minutes
def index_files(sym: str) -> list[str]:
    fs = sorted(glob.glob(str(K.LAKE / "index_1m" / f"index_1m_{sym}_*.parquet")))
    fs += sorted(glob.glob(str(K.LAKE / "dhan" / sym / f"index_1m_{sym}_*.parquet")))
    return fs


def read_index(sym: str) -> pd.DataFrame:
    parts = [pd.read_parquet(f, columns=["ts", "open", "high", "low", "close"]) for f in index_files(sym)]
    df = pd.concat(parts, ignore_index=True)
    df["day"], df["r"] = _ist_minutes(df.ts)
    df = df[(df.r >= 0) & (df.r < N)]
    return df.drop_duplicates(["day", "r"], keep="first")


def trading_days() -> list[date]:
    df = read_index("NIFTY")
    n = df.groupby("day").size()
    return sorted(d for d, k in n.items() if k >= K.MIN_SESSION_MINUTES and K.FIRST_DAY <= d <= K.LAST_DAY)


def index_array(sym: str, days: list[date]) -> np.ndarray:
    df = read_index(sym)
    pos = {d: i for i, d in enumerate(days)}
    df = df[df.day.isin(pos)]
    A = np.full((len(days), 4, N), np.nan)
    di = df.day.map(pos).to_numpy()
    r = df.r.to_numpy()
    for j, c in enumerate(("open", "high", "low", "close")):
        A[di, j, r] = df[c].to_numpy(float)
    return A


# ================================================================================================ stocks
def stock_arrays(days: list[date]):
    fs = sorted(glob.glob(str(K.LAKE / "equity_1m" / "equity_1m_*.parquet")))
    fs = [f for f in fs if int(Path(f).stem.split("_")[2][:4]) >= K.FIRST_DAY.year]
    parts = []
    for f in fs:
        d = pd.read_parquet(f, columns=["symbol", "ts", "open", "close", "volume"])
        d["day"], d["r"] = _ist_minutes(d.ts)
        parts.append(d[(d.r >= 0) & (d.r < N)].drop(columns="ts"))
    df = pd.concat(parts, ignore_index=True)
    df["symbol"] = df.symbol.astype(str)
    df = df.drop_duplicates(["symbol", "day", "r"], keep="first")
    names = sorted(df.symbol.unique())
    pos = {d: i for i, d in enumerate(days)}
    df = df[df.day.isin(pos)]
    si = {s: i for i, s in enumerate(names)}
    di, ss, r = df.day.map(pos).to_numpy(), df.symbol.map(si).to_numpy(), df.r.to_numpy()
    out = {}
    for c in ("open", "close", "volume"):
        a = np.full((len(days), len(names), N), np.nan, dtype=np.float32)
        a[di, ss, r] = df[c].to_numpy(np.float32)
        out[c] = a
    out["names"] = names
    return out


# ================================================================================================ option chain
FIELDS = ("close", "open", "iv", "oi", "vol", "strike")


def chain_series(und: str, series: str, days: list[date]) -> tuple[dict, np.ndarray]:
    fs = sorted(glob.glob(str(K.LAKE / "options_rolling_1m" / f"opt_{und}_{series}_*.parquet")))
    if series == "WEEK":
        fs += sorted(glob.glob(str(K.LAKE / "dhan" / und / f"opt_{und}_WEEK_*.parquet")))
    pos = {d: i for i, d in enumerate(days)}
    A = {k: np.full((len(days), 2, 2 * K.OFFS + 1, N), np.nan, dtype=np.float32) for k in FIELDS}
    spot = np.full((len(days), N), np.nan, dtype=np.float32)
    has = np.zeros(len(days), dtype=bool)
    seen = set()
    for f in fs:
        d = pd.read_parquet(f, columns=["offset", "side", "open", "close", "iv", "volume", "strike", "oi", "spot", "ts"])
        d["day"], d["r"] = _ist_minutes(d.ts)
        d = d[(d.r >= 0) & (d.r < N) & d.day.isin(pos) & (d.offset.abs() <= K.OFFS)]
        d["side"] = d.side.astype(str).map({"C": 0, "P": 1, "CE": 0, "PE": 1, "CALL": 0, "PUT": 1})
        d = d.drop_duplicates(["day", "r", "side", "offset"], keep="first")
        # a day already read from an earlier file is skipped (the gap files repeat the fill files)
        d = d[~d.day.isin(seen)] if seen else d
        di = d.day.map(pos).to_numpy()
        s, o, r = d.side.to_numpy(int), (d.offset.to_numpy(int) + K.OFFS), d.r.to_numpy()
        for k, col in (("close", "close"), ("open", "open"), ("iv", "iv"), ("oi", "oi"), ("vol", "volume"),
                       ("strike", "strike")):
            A[k][di, s, o, r] = d[col].to_numpy(np.float32)
        z = d[d.offset == 0]
        spot[z.day.map(pos).to_numpy(), z.r.to_numpy()] = z.spot.to_numpy(np.float32)
        has[np.unique(di)] = True
        seen |= set(d.day.unique())
        del d
    return A, spot, has


def chain_nearest(und: str, days: list[date]) -> dict:
    w, ws, wh = chain_series(und, "WEEK", days)
    m, ms, mh = chain_series(und, "MONTH", days)
    use_m = ~wh & mh
    for k in FIELDS:
        w[k][use_m] = m[k][use_m]
    ws[use_m] = ms[use_m]
    del m
    out = {k: w[k] for k in FIELDS}
    out["spot"] = ws
    out["has"] = wh | mh
    out["series"] = np.where(wh, "WEEK", np.where(mh, "MONTH", ""))
    return out


# ================================================================================================ expiries, daily files
def nse_expiries() -> dict:
    """{und: sorted expiry dates} for NIFTY / BANKNIFTY from the bhavcopy (lake, to 13 Oct 2026) and the UDiFF files
    fetched for 14 Oct - 13 Nov 2026."""
    out = {"NIFTY": set(), "BANKNIFTY": set()}
    for f in sorted(glob.glob(str(K.LAKE / "participants" / "bhav_index" / "bhav_index_*.parquet"))):
        d = pd.read_parquet(f, columns=["und", "kind", "expiry"])
        d = d[d.kind.isin(["CE", "PE"])]
        for u in out:
            out[u] |= set(pd.to_datetime(d.loc[d.und == u, "expiry"]).dt.date)
    for f, d in udiff_frames():
        for u in out:
            out[u] |= set(d.loc[(d.TckrSymb == u) & d.OptnTp.isin(["CE", "PE"]), "XpryDt"].dt.date)
    return {u: sorted(v) for u, v in out.items()}


def udiff_frames():
    for f in sorted(glob.glob(str(K.EXT / "nse" / "fo_*.zip"))):
        try:
            with zipfile.ZipFile(f) as z:
                name = z.namelist()[0]
                d = pd.read_csv(io.BytesIO(z.read(name)), usecols=["TradDt", "FinInstrmTp", "TckrSymb", "XpryDt", "OptnTp",
                                                                     "OpnIntrst"])
        except (zipfile.BadZipFile, IndexError, ValueError, KeyError):
            continue
        d = d[d.FinInstrmTp == "IDO"]
        d["XpryDt"] = pd.to_datetime(d.XpryDt)
        d["TradDt"] = pd.to_datetime(d.TradDt)
        yield f, d


def sensex_expiries(days: list[date]) -> list[date]:
    e = pd.read_csv(K.ROOT / "research" / "brain" / "calendar_data" / "expiries.csv", parse_dates=["date"])
    obs = sorted(e.loc[e.und == "SENSEX", "date"].dt.date)
    hol = holidays(days)
    d = obs[-1]
    out = list(obs)
    while d < K.LAST_DAY:
        d = L.rule_expiry("SENSEX", date.fromordinal(d.toordinal() + 1), hol)
        out.append(d)
    return sorted(set(out))


def holidays(days: list[date]) -> set[date]:
    s = set(days)
    d0, d1 = days[0], days[-1]
    return {date.fromordinal(o) for o in range(d0.toordinal(), d1.toordinal() + 60)
            if date.fromordinal(o).weekday() < 5 and date.fromordinal(o) not in s and date.fromordinal(o) <= d1}


def expiry_per_day(exps: list[date], days: list[date]) -> list[date | None]:
    a = np.array(exps)
    out = []
    for d in days:
        j = np.searchsorted(a, d)
        out.append(a[j] if j < len(a) else None)
    return out


def participants() -> pd.DataFrame:
    """One row per NSE participant-OI file date: FII index futures long share and its 1 / 5-row change; FII, Client
    and Pro index options net long over gross."""
    rows = []

    def parse(text: str, d: date):
        lines = [x for x in text.splitlines() if x.strip()]
        hdr = next(i for i, x in enumerate(lines) if x.startswith("Client Type"))
        t = pd.read_csv(io.StringIO("\n".join(lines[hdr:])))
        t.columns = [c.strip() for c in t.columns]
        t["Client Type"] = t["Client Type"].astype(str).str.strip()
        t = t.set_index("Client Type")
        g = lambda who, c: float(str(t.loc[who, c]).replace(",", ""))  # noqa: E731
        r = {"date": d}
        fl, fs = g("FII", "Future Index Long"), g("FII", "Future Index Short")
        r["fii_fut_ls"] = fl / (fl + fs) if fl + fs > 0 else np.nan
        for who, k in (("FII", "fii"), ("Client", "cli"), ("Pro", "pro")):
            cl, pl = g(who, "Option Index Call Long"), g(who, "Option Index Put Long")
            cs, ps = g(who, "Option Index Call Short"), g(who, "Option Index Put Short")
            gross = cl + pl + cs + ps
            r[f"{k}_opt_net"] = ((cl - cs) - (pl - ps)) / gross if gross > 0 else np.nan
        rows.append(r)
    for z in sorted(glob.glob(str(K.LAKE / "participants" / "oi" / "oi_*.zip"))):
        with zipfile.ZipFile(z) as zz:
            for n in zz.namelist():
                s = Path(n).stem.split("_")[-1]
                try:
                    d = datetime.strptime(s, "%d%m%Y").date()
                except ValueError:
                    continue
                if d.year < 2021:
                    continue
                try:
                    parse(zz.read(n).decode("utf-8", "replace"), d)
                except (StopIteration, KeyError, ValueError):
                    pass
    for f in sorted(glob.glob(str(K.EXT / "nse" / "p_*.csv"))):
        d = datetime.strptime(Path(f).stem.split("_")[1], "%d%m%Y").date()
        txt = Path(f).read_text("utf-8", "replace")
        if txt.startswith('""Part'):
            try:
                parse(txt, d)
            except (StopIteration, KeyError, ValueError):
                pass
    p = pd.DataFrame(rows).drop_duplicates("date").sort_values("date").set_index("date")
    p["fii_fut_ls_d1"] = p.fii_fut_ls.diff(1)
    p["fii_fut_ls_d5"] = p.fii_fut_ls.diff(5)
    return p


def fpi() -> pd.DataFrame:
    f = pd.read_csv(K.LAKE / "participants" / "fpi" / "fpi_daily.csv", parse_dates=["report_date"])
    f = f.sort_values("report_date")
    f["z"] = f.eq_exch_net_cr / f.eq_exch_net_cr.rolling(60, min_periods=20).std()
    f["date"] = f.report_date.dt.date
    return f.set_index("date")[["eq_exch_net_cr", "z"]]


def pcr_bhav(und: str) -> pd.Series:
    out = {}
    for f in sorted(glob.glob(str(K.LAKE / "participants" / "bhav_index" / "bhav_index_*.parquet"))):
        if int(Path(f).stem.split("_")[-1]) < 2021:
            continue
        d = pd.read_parquet(f, columns=["date", "und", "kind", "expiry", "oi_qty"])
        d = d[(d.und == und) & d.kind.isin(["CE", "PE"])]
        for dt, g in d.groupby("date"):
            g = g[g.expiry >= dt]
            if g.empty:
                continue
            g = g[g.expiry == g.expiry.min()]
            c, p = g.loc[g.kind == "CE", "oi_qty"].sum(), g.loc[g.kind == "PE", "oi_qty"].sum()
            out[pd.Timestamp(dt).date()] = p / c if c > 0 else np.nan
    for f, d in udiff_frames():
        g = d[(d.TckrSymb == und) & d.OptnTp.isin(["CE", "PE"])]
        if g.empty:
            continue
        dt = g.TradDt.iloc[0]
        g = g[g.XpryDt >= dt]
        g = g[g.XpryDt == g.XpryDt.min()]
        c, p = g.loc[g.OptnTp == "CE", "OpnIntrst"].sum(), g.loc[g.OptnTp == "PE", "OpnIntrst"].sum()
        out[dt.date()] = p / c if c > 0 else np.nan
    return pd.Series(out).sort_index()


def foreign_bars() -> pd.DataFrame:
    y = pd.read_parquet(K.EXT / "yf_1h.parquet")
    y["start"] = pd.to_datetime(y.ts, utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    y = y.rename(columns={"Open": "open", "Close": "close"})
    y = y[(y.open > 0) & (y.close > 0)]
    return y[["symbol", "start", "open", "close"]].sort_values(["symbol", "start"]).reset_index(drop=True)


# ================================================================================================ the build
def stock_select(names: list[str], und: str) -> np.ndarray:
    if und == "BANKNIFTY":
        return np.array([n in K.BANKS for n in names])
    return np.array([n not in K.NON_NIFTY_BANKS for n in names])


def build_target(und: str, days, IDX, VIXA, STK, exps, daily, fb) -> tuple[dict, dict, dict]:
    """All minute inputs (L2) of one index, its chain arrays and its sequence channels."""
    own = L.own_inputs(IDX[und], days)
    f = {k: v for k, v in own.items() if not k.startswith("_")}
    groups = {"B": list(f)}
    x = L.cross_inputs(und, IDX)
    v = L.vix_inputs(VIXA)
    f.update(x)
    f.update(v)
    groups["B"] += list(x) + list(v)
    log(und, "chain")
    CH = chain_nearest(und, days)
    o = L.chain_inputs(CH)
    f.update(o)
    groups["B"] += list(o)
    T = L.minute_years_to_expiry(days, expiry_per_day(exps, days))
    g = L.gamma_inputs(CH, T)
    f.update(g)
    groups["D"] = list(g)
    log(und, "stocks")
    sel = stock_select(STK["names"], und)
    c = L.stock_inputs(STK["close"], STK["open"], STK["volume"], own["_cf"], sel)
    ch = c.pop("_ch")
    f.update(c)
    groups["C"] = list(c)
    exp_flag = np.array([e == d for e, d in zip(expiry_per_day(exps, days), days)])
    mo = L.momentum_inputs(own, g["gex"], exp_flag)
    f.update(mo)
    groups["M"] = list(mo)
    n = L.positioning_inputs(days, daily["pos"], daily["fpi"], daily["pcr"][und])
    f.update(n)
    groups["N"] = list(n)
    # sequence channels (per minute, known at its close)
    I = IDX[und]
    cf = own["_cf"]
    seq = {}
    with np.errstate(all="ignore"):
        seq["s_r1"] = 1e3 * L.rel(cf, L.lag_flat(cf, 1))
        seq["s_rng"] = 1e3 * L.div(I[:, 1] - I[:, 2], cf)
        seq["s_cpos"] = L.div(I[:, 3] - I[:, 2], I[:, 1] - I[:, 2]) - 0.5
        vc = L.ffill_days(VIXA[:, 3])
        seq["s_vix1"] = vc - L.lag_flat(vc, 1)
        for u in K.ALL_IDX:
            if u != und:
                cu = L.ffill_days(IDX[u][:, 3])
                seq[f"s_{u}_r1"] = 1e3 * L.rel(cu, L.lag_flat(cu, 1))
        seq["s_breadth1"] = ch["c_breadth1"] - 0.5
        seq["s_imb1"] = ch["c_imb1"]
        seq["s_vwret1"] = 1e3 * ch["c_vwret1"]
        seq["s_strad1"] = 1e3 * (o["strad"] - L.lag_day(o["strad"], 1))
        seq["s_pcr1"] = o["pcr"] - L.lag_day(o["pcr"], 1)
        F = CH["vol"]
        sl = slice(K.OFFS - K.PCR_OFFS, K.OFFS + K.PCR_OFFS + 1)
        cv = np.nansum(np.nan_to_num(F[:, 0, sl]), axis=1)
        pv = np.nansum(np.nan_to_num(F[:, 1, sl]), axis=1)
        seq["s_cvshare"] = L.div(cv, cv + pv) - 0.5
        seq["s_tod"] = np.repeat((np.arange(N) / N)[None, :], len(days), axis=0)
        seq["s_mask_stk"] = np.isfinite(seq["s_breadth1"]).astype(float)
        seq["s_mask_chain"] = np.isfinite(seq["s_strad1"]).astype(float)
    groups["_seq"] = list(seq)
    return f, groups, {"CH": CH, "seq": seq, "exp_flag": exp_flag, "cf": cf, "C": I[:, 3], "fb": fb}


def decision_table(und, days, f, extra) -> pd.DataFrame:
    es = np.array(K.DECISION)
    nd = len(days)
    cols = {k: v[:, es - 1].reshape(-1).astype(np.float32) for k, v in f.items()}
    df = pd.DataFrame(cols)
    df.insert(0, "e", np.tile(es, nd))
    df.insert(0, "day", np.repeat(np.array(days, dtype=object), len(es)))
    df.insert(0, "und", und)
    df["y30"] = L.labels(extra["C"], extra["cf"], es, K.HZ).reshape(-1)
    df["y15"] = L.labels(extra["C"], extra["cf"], es, K.HZ2).reshape(-1)
    df["expiry_day"] = np.repeat(extra["exp_flag"], len(es))
    df["period"] = [K.period(d) for d in df.day]
    return df


def standard_trades(und, days, df: pd.DataFrame, CH) -> pd.DataFrame:
    """For every decision point: the ATM call's and put's 30-minute trade (PREREG 7)."""
    sys.path.insert(0, str(K.ROOT))
    from research.obuy.costs import Costs, Fills
    fills, costs = Fills("liq"), Costs("dated")
    pos = {d: i for i, d in enumerate(days)}
    bse = und == "SENSEX"
    out = {k: np.full(len(df), np.nan) for k in ("net_ce", "net_pe", "ext_ce", "ext_pe", "ef_ce", "ef_pe")}
    for n, (d, e, ex) in enumerate(zip(df.day.to_numpy(), df.e.to_numpy(), df.expiry_day.to_numpy())):
        i = pos[d]
        if not CH["has"][i]:
            continue
        cap = K.CAP_EXPIRY if ex else K.CAP
        x = min(int(e) + K.HZ, cap)
        lot = K.lot(und, d)
        dn = (d - date(1970, 1, 1)).days
        for side, tag in ((0, "ce"), (1, "pe")):
            t = L.trade(CH, i, side, int(e), x, lot, dn, bse, fills, costs)
            if t is not None:
                out[f"net_{tag}"][n] = t["net"]
                out[f"ext_{tag}"][n] = t["ext"]
                out[f"ef_{tag}"][n] = t["ef"]
    for k, v in out.items():
        df[k] = v
    return df


def seq_tensor(days, seq: dict, df: pd.DataFrame) -> np.ndarray:
    names = list(seq)
    M = np.stack([np.nan_to_num(seq[k].reshape(-1)) for k in names], axis=1).astype(np.float32)   # (nd*N, C)
    pos = {d: i for i, d in enumerate(days)}
    g = np.array([pos[d] for d in df.day]) * N + df.e.to_numpy() - 1                             # last minute known
    idx = g[:, None] - np.arange(K.SEQ_LEN - 1, -1, -1)[None, :]
    ok = idx >= 0
    X = M[np.maximum(idx, 0)]
    X[~ok] = 0.0
    return np.clip(X, -60000, 60000).astype(np.float16)


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def build():
    out = K.OUT
    for s in ("L1", "L2", "L3", "L4"):
        (out / s).mkdir(parents=True, exist_ok=True)
    days = trading_days()
    log("days", len(days), days[0], days[-1])
    IDX = {u: index_array(u, days) for u in K.ALL_IDX}
    VIXA = index_array(K.VIX, days)
    cov = {"days": len(days), "first": str(days[0]), "last": str(days[-1]),
           "index_minutes": {u: int(np.isfinite(IDX[u][:, 3]).sum()) for u in K.ALL_IDX},
           "index_days": {u: int(np.isfinite(IDX[u][:, 3]).any(axis=1).sum()) for u in K.ALL_IDX},
           "vix_days": int(np.isfinite(VIXA[:, 3]).any(axis=1).sum())}
    log("index", cov["index_days"])
    # L1 index minutes
    rows = {"day": np.repeat(np.array(days, dtype=object), N), "m": np.tile(np.arange(N), len(days))}
    for u, A in list(IDX.items()) + [(K.VIX, VIXA)]:
        for j, c in enumerate("ohlc"):
            rows[f"{u}_{c}"] = A[:, j].reshape(-1).astype(np.float32)
    pd.DataFrame(rows).to_parquet(out / "L1" / "L1_index_minutes.parquet", compression="zstd", index=False)
    STK = stock_arrays(days)
    cov["stocks"] = STK["names"]
    cov["stock_days"] = int(np.isfinite(STK["close"]).any(axis=(1, 2)).sum())
    log("stocks", len(STK["names"]), cov["stock_days"])
    for y in sorted({d.year for d in days}):
        ii = [i for i, d in enumerate(days) if d.year == y]
        c = STK["close"][ii]
        di, si, mi = np.nonzero(np.isfinite(c))
        pd.DataFrame({"day": np.array(days, dtype=object)[np.array(ii)[di]], "m": mi.astype(np.int16),
                      "symbol": pd.Categorical(np.array(STK["names"])[si]),
                      "open": STK["open"][ii][di, si, mi], "close": c[di, si, mi],
                      "volume": STK["volume"][ii][di, si, mi]}).to_parquet(
            out / "L1" / f"L1_stock_minutes_{y}.parquet", compression="zstd", index=False)
    # daily
    exps = nse_expiries()
    exps["SENSEX"] = sensex_expiries(days)
    pos = participants()
    fp = fpi()
    pcr = {u: pcr_bhav(u) for u in K.TARGETS}
    daily = {"pos": pos, "fpi": fp, "pcr": pcr}
    cov["participants"] = {"first": str(pos.index.min()), "last": str(pos.index.max()), "rows": len(pos),
                           "missing_trading_days_after_2021": [str(d) for d in days if d not in set(pos.index)][-20:]}
    cov["fpi_last"] = str(fp.index.max())
    cov["pcr_bhav_last"] = {u: (str(s.index.max()) if len(s) else None) for u, s in pcr.items()}
    cov["expiries"] = {u: {"n": len(v), "first": str(v[0]), "last": str(v[-1])} for u, v in exps.items()}
    dl = pos.reset_index()
    dl.to_parquet(out / "L1" / "L1_participants_daily.parquet", compression="zstd", index=False)
    fp.reset_index().to_parquet(out / "L1" / "L1_fpi_daily.parquet", compression="zstd", index=False)
    pd.DataFrame([(u, d, v) for u, s in pcr.items() for d, v in s.items()], columns=["und", "date", "pcr_bhav"]).to_parquet(
        out / "L1" / "L1_pcr_bhav_daily.parquet", compression="zstd", index=False)
    pd.DataFrame([(u, d) for u, v in exps.items() for d in v], columns=["und", "expiry"]).to_parquet(
        out / "L1" / "L1_expiries.parquet", compression="zstd", index=False)
    fb = foreign_bars()
    fb.to_parquet(out / "L1" / "L1_foreign_1h.parquet", compression="zstd", index=False)
    cov["foreign"] = {s: {"first": str(g.start.min()), "last": str(g.start.max()), "bars": len(g)} for s, g in fb.groupby("symbol")}
    groups_all = {}
    tables = []
    for und in K.TARGETS:
        f, groups, extra = build_target(und, days, IDX, VIXA, STK, exps[und], daily, fb)
        groups_all[und] = groups
        CH = extra["CH"]
        cov[f"chain_days_{und}"] = int(CH["has"].sum())
        cov[f"chain_first_{und}"] = str(days[int(np.argmax(CH["has"]))])
        # L1 chain
        for y in sorted({d.year for d in days}):
            ii = np.array([i for i, d in enumerate(days) if d.year == y])
            ok = np.isfinite(CH["close"][ii]) | np.isfinite(CH["oi"][ii])
            di, s, o, m = np.nonzero(ok)
            if not len(di):
                continue
            t = {"day": np.array(days, dtype=object)[ii[di]], "m": m.astype(np.int16), "side": s.astype(np.int8),
                 "offset": (o - K.OFFS).astype(np.int8)}
            for k in FIELDS:
                t[k] = CH[k][ii][di, s, o, m]
            t["spot"] = CH["spot"][ii][di, m]
            pd.DataFrame(t).to_parquet(out / "L1" / f"L1_chain_{und}_{y}.parquet", compression="zstd", index=False)
        # L2 every-minute inputs
        l2 = {"day": np.repeat(np.array(days, dtype=object), N), "m": np.tile(np.arange(N), len(days)).astype(np.int16)}
        for k, v in f.items():
            l2[k] = v.reshape(-1).astype(np.float32)
        pd.DataFrame(l2).to_parquet(out / "L2" / f"L2_inputs_{und}.parquet", compression="zstd", index=False)
        log(und, "decisions")
        df = decision_table(und, days, f, extra)
        df = standard_trades(und, days, df, CH)
        # foreign rules' inputs (H6): latest known hourly return and whether it is new at the decision minute
        fk = L.foreign_known(days, fb[fb.symbol.isin(["ES=F", "^HSI"])])
        es = np.array(K.DECISION)
        for sym, tag in (("ES=F", "es"), ("^HSI", "hsi")):
            if sym in fk:
                R, NEW = fk[sym]
                df[f"g_{tag}_ret"] = R[:, es - 1].reshape(-1)
                # "new" since the previous decision point: any minute in (e-6, e-1] where a bar became known
                newwin = np.stack([NEW[:, max(0, e - 5):e].any(axis=1) for e in es], axis=1)
                df[f"g_{tag}_new"] = newwin.reshape(-1)
        tables.append(df)
        X = seq_tensor(days, extra["seq"], df)
        for y in sorted({d.year for d in days}):
            k = np.array([d.year == y for d in df.day])
            np.savez(out / "L4" / f"L4_seq_{und}_{y}.npz", X=X[k], day=np.array([str(d) for d in df.day[k]]),
                     e=df.e.to_numpy()[k], channels=np.array(groups["_seq"]))
        del CH, extra, f, X
    D = pd.concat(tables, ignore_index=True)
    D.to_parquet(out / "L3" / "L3_decisions.parquet", compression="zstd", index=False)
    cov["decisions"] = {p: int((D.period == p).sum()) for p in ("warm", "design", "A", "B")}
    cov["groups"] = {u: {k: v for k, v in g.items()} for u, g in groups_all.items()}
    (K.RESULTS / "coverage.json").write_text(json.dumps(cov, indent=1, default=str))
    man = {}
    for p in sorted(out.glob("L*/*")):
        man[str(p.relative_to(out))] = {"bytes": p.stat().st_size, "sha256": sha(p)}
    l0 = {}
    for p in sorted(K.LAKE.rglob("*")):
        if p.is_file() and "/raw/" not in str(p):
            l0[str(p.relative_to(K.LAKE))] = {"bytes": p.stat().st_size}
    (out / "L0_manifest.json").write_text(json.dumps(l0, indent=1))
    (out / "MANIFEST.json").write_text(json.dumps(man, indent=1))
    (out / "README.txt").write_text(LAYER_README)
    log("done", D.shape)


LAYER_README = """R211 layered dataset (research/hunt/r211_direction, PREREG.md section 2). All times IST, minute m = bar 09:15 + m.
L0_manifest.json   the lake files used (path, bytes); the lake itself is gdrive:IraAlgo-data-lake
L1/                clean minutes on one grid: index + VIX OHLC (L1_index_minutes), 59 stocks (L1_stock_minutes_YYYY),
                   the nearest-expiry chain ATM-10..+10 (L1_chain_UND_YYYY: side 0 call / 1 put, offset, strike, open,
                   close, iv, oi, vol, spot), daily NSE participant OI, NSDL FPI, bhavcopy put/call OI, expiries,
                   Yahoo 1-hour foreign bars (start in naive IST)
L2/                L2_inputs_UND: every input at every minute, known at the close of that minute (only the past)
L3/                L3_decisions: one row per index x day x decision minute e (09:20 .. 15:10, every 5): the inputs at
                   e - 1, labels y30 / y15, the ATM call's and put's 30-minute trade net (1 lot, real fills and charges)
L4/                L4_seq_UND_YYYY.npz: X (n, 120, channels) float16 - the last 120 minutes before each decision
MANIFEST.json      every layer file's bytes and sha256
Research only (no app use). Built by r211data.py build.
"""


def rules():
    """The two rule windows that are not the standard 30 minutes (PREREG 6): H2 (expiry day, 12:00 -> 15:00, its morning
    09:15 open -> 11:59 close) and H5 (09:20 -> 10:15). Labels from the index; both sides' option trades (PREREG 7)."""
    sys.path.insert(0, str(K.ROOT))
    from research.obuy.costs import Costs, Fills
    fills, costs = Fills("liq"), Costs("dated")
    days = trading_days()
    exps = nse_expiries()
    exps["SENSEX"] = sensex_expiries(days)
    rows = []
    for und in K.TARGETS:
        I = index_array(und, days)
        C = I[:, 3]
        cf = L.ffill_days(C)
        fo = L.first_valid(I[:, 0])
        CH = chain_nearest(und, days)
        ex = expiry_per_day(exps[und], days)
        bse = und == "SENSEX"
        for i, d in enumerate(days):
            r = {"und": und, "day": d, "expiry_day": ex[i] == d, "period": K.period(d)}
            r["h2_morning"] = cf[i, 164] / fo[i] - 1.0 if np.isfinite(fo[i]) else np.nan
            mv2 = L.move(C[i], 165, 345, cf[i, 164])
            mv5 = L.move(C[i], 5, 60, cf[i, 4])
            r["h2_y"] = np.nan if not (mv2 == mv2) or mv2 == 0 else float(mv2 > 0)
            r["h5_y"] = np.nan if not (mv5 == mv5) or mv5 == 0 else float(mv5 > 0)
            lot = K.lot(und, d)
            dn = (d - date(1970, 1, 1)).days
            for tag, e, x in (("h2", 165, 345), ("h5", 5, 60)):
                for side, s in ((0, "ce"), (1, "pe")):
                    t = L.trade(CH, i, side, e, x, lot, dn, bse, fills, costs) if CH["has"][i] else None
                    r[f"{tag}_net_{s}"] = t["net"] if t else np.nan
            rows.append(r)
        log(und, "rule windows")
        del CH
    pd.DataFrame(rows).to_parquet(K.OUT / "L3" / "L3_rule_windows.parquet", compression="zstd", index=False)


def upload():
    out = K.OUT
    for args in (["rclone", "copy", "--checksum", str(out), K.DRIVE_DERIVED, "--exclude", "ext/**", "--exclude", "preds/**",
                  "--transfers", "4"],
                 ["rclone", "check", str(out), K.DRIVE_DERIVED, "--exclude", "ext/**", "--exclude", "preds/**", "--one-way"]):
        log(" ".join(args[:4]))
        r = subprocess.run(args, capture_output=True, text=True)
        print(r.stdout[-2000:], r.stderr[-2000:])
        if r.returncode != 0:
            sys.exit(r.returncode)


if __name__ == "__main__":
    {"build": build, "rules": rules, "upload": upload}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
