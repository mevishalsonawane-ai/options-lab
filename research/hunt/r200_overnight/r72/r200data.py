"""R200 R72 data (PREREG.md): the one loader of R199's R72 dataset for the overnight search, with the holdout guard, and the
new causal features built tonight.

The holdout guard: `load()` drops every row dated 1 Jan 2026 or later at load time, before anything else sees the frame,
and asserts none is left. Every script in this folder loads through it. The 2026 read is done later, once, by someone
else, for the finalists only (`build_new_features` is a pure function they can run on their own rows).

New features (all causal: each reads only the index minutes 0..t of the signal minute t, or candidates that came strictly
before the row's own entry minute, or rows from earlier trading days):
    nf_er_day        signed efficiency ratio of the day so far: side x (close_t - first open) / sum |minute moves|
    nf_trend_share   share of today's minute moves (1..t) in the trade's direction
    nf_rv30          sd of the last 30 one-minute returns (x 1e4)
    nf_lead_bn5      BANKNIFTY's 5-minute return in the trade's direction minus the index's own
    nf_lead_nf5      NIFTY's, the same (0 on NIFTY itself)
    nf_lag_bn        BANKNIFTY's return over t-10..t-5 minus the index's own over the same minutes ("moved first")
    nf_xret5         mean 5-minute return (trade's direction) of the other four indices minus the index's own
    nf_nbrk_idx      raw R72 candidates (kept or dropped) on the same index earlier today (entry minute strictly earlier)
    nf_nbrk_opp      ... of them on the other side
    nf_nbrk_all      raw candidates on any traded index earlier today
    nf_since_last    minutes since the index's previous candidate today (NaN if none)
    nf_iv_pct20      share of the index's rows on the 20 earlier trading days with a lower ATM IV
    nf_vix_pct20     share of the 20 earlier sessions whose VIX (first row's) was lower
    nf_prem_proxy    ATM IV x sqrt((trading days to expiry + 1) / 252): the premium's share of spot, roughly
    nf_brk_breadth   f_brk_atr x f_breadth5 (an interaction)

Signal source: the index. Only the option is bought. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
R199_DATA = ROOT / "research" / "hunt" / "r199_ml_signals" / "data"
CACHE = Path("~/.cache/iraalgo").expanduser()
DATASET = CACHE / "r199" / "r72_dataset.parquet"
DROPPED = CACHE / "r199" / "r72_dropped.parquet"
OUT = CACHE / "r200" / "r72"
HOLDOUT_START = pd.Timestamp("2026-01-01")
N = 375
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
NEW_FEATURES = ("nf_er_day", "nf_trend_share", "nf_rv30", "nf_lead_bn5", "nf_lead_nf5", "nf_lag_bn", "nf_xret5",
                "nf_nbrk_idx", "nf_nbrk_opp", "nf_nbrk_all", "nf_since_last", "nf_iv_pct20", "nf_vix_pct20",
                "nf_prem_proxy", "nf_brk_breadth")
LAKE_FEATURES = NEW_FEATURES[:7]
NAN = float("nan")


# ------------------------------------------------------------------------------------------------ holdout guard
def drop_holdout(df: pd.DataFrame) -> pd.DataFrame:
    """Every row dated 1 Jan 2026 or later goes, whatever else is in the frame."""
    d = pd.to_datetime(df["day"])
    out = df.loc[d < HOLDOUT_START].copy()
    out["day"] = pd.to_datetime(out["day"])
    assert (out["day"] < HOLDOUT_START).all()
    return out.reset_index(drop=True)


def load(path: Path = DATASET, with_new: bool = True) -> pd.DataFrame:
    """The R72 dataset, pre-2026 rows only, with the new features merged on (built and cached on first use)."""
    df = drop_holdout(pd.read_parquet(path))
    if with_new:
        nf = new_features_cached(df)
        df = df.merge(nf, on=["day", "und", "side", "er"], how="left", validate="one_to_one")
        df = drop_holdout(df)
    return df


def load_dropped(path: Path = DROPPED) -> pd.DataFrame:
    return drop_holdout(pd.read_parquet(path))


# ------------------------------------------------------------------------------------------------ lake features (pure)
def _lv(c, t, back=4):
    for j in range(min(t, len(c) - 1), max(t - back, 0) - 1, -1):
        if np.isfinite(c[j]) and c[j] > 0:
            return float(c[j])
    return NAN


def _ret(c, a, b):
    """close at b / close at a - 1 (latest printed close up to 4 rows back), NaN if a < 0."""
    if c is None or a < 0:
        return NAN
    x, y = _lv(c, b), _lv(c, a)
    return x / y - 1.0 if np.isfinite(x) and np.isfinite(y) else NAN


def lake_row(own, others: dict, t: int, side: int, und: str) -> dict:
    """The lake features of one candidate. `own` = (o, h, l, c) arrays of its index's day; `others` = {und: (o,h,l,c)}
    for the other indices that day. Reads rows 0..t only."""
    o, h, l, c = own
    cc = np.asarray(c[:t + 1], float)
    oo = np.asarray(o[:t + 1], float)
    ok = cc[np.isfinite(cc)]
    first_open = oo[np.isfinite(oo)][0] if np.isfinite(oo).any() else NAN
    out = {k: NAN for k in LAKE_FEATURES}
    if len(ok) >= 2 and np.isfinite(first_open):
        dc = np.diff(ok)
        tot = np.abs(dc).sum()
        out["nf_er_day"] = float(side * (ok[-1] - ok[0]) / tot) if tot > 0 else NAN
        nz = dc[dc != 0]
        out["nf_trend_share"] = float((np.sign(nz) == side).mean()) if len(nz) else NAN
        r = np.diff(np.log(ok[-31:]))
        out["nf_rv30"] = float(r.std(ddof=1) * 1e4) if len(r) >= 5 else NAN
    own5 = side * _ret(c, t - 5, t)
    own_lag = side * _ret(c, t - 10, t - 5)

    def oth(u, a, b):
        return side * _ret(others[u][3], a, b) if u in others else NAN

    if und == "BANKNIFTY":
        out["nf_lead_bn5"], out["nf_lag_bn"] = 0.0, 0.0
    else:
        out["nf_lead_bn5"] = oth("BANKNIFTY", t - 5, t) - own5
        out["nf_lag_bn"] = oth("BANKNIFTY", t - 10, t - 5) - own_lag
    out["nf_lead_nf5"] = 0.0 if und == "NIFTY" else oth("NIFTY", t - 5, t) - own5
    xs = [oth(u, t - 5, t) for u in UNDS if u != und]
    xs = [x for x in xs if np.isfinite(x)]
    out["nf_xret5"] = float(np.mean(xs) - own5) if xs else NAN
    return out


# ------------------------------------------------------------------------------------------------ row features (pure)
def candidate_features(rows: pd.DataFrame, raw: pd.DataFrame) -> pd.DataFrame:
    """Break counts from the raw candidates `raw` (day, und, side, er): only candidates of the same day with an entry
    minute strictly earlier than the row's own count."""
    raw = raw[["day", "und", "side", "er"]].copy()
    raw["day"] = pd.to_datetime(raw["day"])
    g = {d: x for d, x in raw.groupby("day")}
    out = []
    for r in rows[["day", "und", "side", "er"]].itertuples(index=False):
        x = g.get(pd.Timestamp(r.day))
        if x is None:
            out.append((0.0, 0.0, 0.0, NAN))
            continue
        e = x[x.er < r.er]
        same = e[e.und == r.und]
        out.append((float(len(same)), float((same.side != r.side).sum()), float(len(e)),
                    float(r.er - same.er.max()) if len(same) else NAN))
    return pd.DataFrame(out, columns=["nf_nbrk_idx", "nf_nbrk_opp", "nf_nbrk_all", "nf_since_last"], index=rows.index)


def history_features(rows: pd.DataFrame) -> pd.DataFrame:
    """IV and VIX percentiles against the 20 earlier trading days (strictly earlier days, the row's own index for IV)."""
    d = pd.to_datetime(rows["day"])
    iv = np.full(len(rows), NAN)
    vx = np.full(len(rows), NAN)
    days = np.array(sorted(d.unique()))
    pos = {x: i for i, x in enumerate(days)}
    vday = rows.assign(_d=d).sort_values(["_d", "er"]).groupby("_d")["f_vix"].first()
    vday = vday.reindex(days).values
    for u, idx in rows.groupby("und").groups.items():
        sub = rows.loc[idx]
        sd = pd.to_datetime(sub["day"]).values
        su = np.array(sorted(np.unique(sd)))
        for k, i in enumerate(idx):
            dd = pd.Timestamp(sd[k])
            j = np.searchsorted(su, np.datetime64(dd), side="left")
            prev = su[max(0, j - 20):j]
            if len(prev) < 5:
                continue
            m = (sd >= prev[0]) & (sd <= prev[-1])
            hist = sub["f_atm_iv"].values[m]
            hist = hist[np.isfinite(hist)]
            v = rows.at[i, "f_atm_iv"]
            if len(hist) and np.isfinite(v):
                iv[rows.index.get_loc(i)] = float((hist < v).mean())
    for k, x in enumerate(d.values):
        j = pos[pd.Timestamp(x)]
        h = vday[max(0, j - 20):j]
        h = h[np.isfinite(h)]
        v = rows["f_vix"].values[k]
        if len(h) >= 5 and np.isfinite(v):
            vx[k] = float((h < v).mean())
    return pd.DataFrame({"nf_iv_pct20": iv, "nf_vix_pct20": vx}, index=rows.index)


def simple_features(rows: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"nf_prem_proxy": rows["f_atm_iv"].values * np.sqrt((rows["f_dte"].values + 1.0) / 252.0),
                         "nf_brk_breadth": rows["f_brk_atr"].values * rows["f_breadth5"].values}, index=rows.index)


def lake_minutes(before: date = date(2026, 1, 1)) -> dict:
    """{und: {day ordinal: (4, 375) o/h/l/c}} from R199's lake reader, days before `before` only (pre-2026 during the
    search; only r200final.py, run by the holdout agent with --allow-holdout, passes a later day)."""
    sys.path.insert(0, str(R199_DATA))
    import r72data as R
    cut = before.toordinal()
    out = {}
    for u in UNDS:
        d, m, o, h, l, c = R.index_minutes_all(u)
        k = d < cut
        arr, _, _ = R.day_arrays((d[k], m[k], o[k], h[k], l[k], c[k]))
        out[u] = arr
    return out


def lake_features(rows: pd.DataFrame, mins: dict) -> pd.DataFrame:
    res = []
    for r in rows[["day", "und", "side", "t"]].itertuples(index=False):
        dord = pd.Timestamp(r.day).date().toordinal()
        own = mins.get(r.und, {}).get(dord)
        s = 1 if r.side == "C" else -1
        if own is None:
            res.append({k: NAN for k in LAKE_FEATURES})
            continue
        others = {u: mins[u][dord] for u in UNDS if u != r.und and dord in mins.get(u, {})}
        res.append(lake_row(own, others, int(r.t), s, r.und))
    return pd.DataFrame(res, columns=list(LAKE_FEATURES), index=rows.index)


def build_new_features(rows: pd.DataFrame, raw: pd.DataFrame, mins: dict) -> pd.DataFrame:
    """All new features of `rows` (keys day, und, side, er). `raw` = every raw candidate (kept + dropped); `mins` from
    lake_minutes(). Pure given its inputs: the holdout agent can call it on its own rows."""
    rows = rows.reset_index(drop=True)
    parts = [rows[["day", "und", "side", "er"]].assign(day=pd.to_datetime(rows["day"])),
             lake_features(rows, mins), candidate_features(rows, raw), history_features(rows), simple_features(rows)]
    return pd.concat(parts, axis=1)


def new_features_cached(df: pd.DataFrame) -> pd.DataFrame:
    p = OUT / "new_features_pre2026.parquet"
    if p.exists():
        nf = pd.read_parquet(p)
        nf = drop_holdout(nf)
        if len(nf) == len(df):
            return nf
    OUT.mkdir(parents=True, exist_ok=True)
    raw = pd.concat([df[["day", "und", "side", "er"]], load_dropped()[["day", "und", "side", "er"]]], ignore_index=True)
    nf = build_new_features(df, raw, lake_minutes())
    nf = drop_holdout(nf)
    nf.to_parquet(p, index=False)
    return nf


if __name__ == "__main__":
    x = load()
    print(x.shape, x["day"].min(), x["day"].max())
    print(x[list(NEW_FEATURES)].describe().T.to_string())
