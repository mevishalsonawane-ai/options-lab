"""R201: does option writing beat buying on R72, R51 and Liquidity 15+5? (PREREG.md + Amendment A)

    python3 -I research/hunt/r201_writing/r201study.py read      # price + tables, 1 Aug 2021 - 31 Dec 2025 only
    python3 -I research/hunt/r201_writing/r201study.py holdout   # writes results/HOLDOUT_READ first, then reads 2026 once

Structures (the strike chosen at the signal from the rolling ATM; legs then fixed, same expiry):
    S0 BUY       buy the ATM option in the signal's direction (bull: CE)            stop: value <= 70% of the debit
    S1 SELL-OPP  sell the ATM option of the other side (bull: sell the PE)          stop: short at 1.5 x the credit
    S2 CREDIT    S1 + buy the same side 2 listed strikes further out                stop: loss >= 50% of the max loss
    S3 DEBIT     S0 + sell the same side 2 listed strikes further out               stop: value <= 70% of the debit
Exits E30 / E60 / EOD (15:15; 15:05 on expiry days), each with the structure's stop. Fills R29's per leg (2x half-spread
primary, 1x reported), dated charges per order and leg. Signal source: the index (each arm's own rows), unchanged.

Caches (big) go to ~/.cache/iraalgo/r201 (never git); results/r201.json holds the numbers. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HUNT = ROOT / "research" / "hunt"
for _p in (HERE, ROOT, ROOT / "research", HUNT / "r29"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))
import r201price as RP  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()
OUT = Path(os.environ.get("R201_OUT", str(CACHE / "r201"))).expanduser()
RESULTS = HERE / "results"
HOLDOUT_FLAG = RESULTS / "HOLDOUT_READ"
DATASETS = {"R72": CACHE / "r199" / "r72_dataset.parquet", "R51": CACHE / "r200" / "r51_dataset.parquet",
            "LIQ": CACHE / "r199" / "liq_dataset.parquet"}
ARMS = ("R72", "R51", "LIQ")
STRUCTS = ("S0", "S1", "S2", "S3")
KIND = {"S0": "long", "S1": "short", "S2": "credit", "S3": "long"}
EXIT_NAMES = tuple(RP.EXITS)
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
BSE = {"SENSEX"}
FIRST, READ_LAST = date(2021, 8, 1), date(2025, 12, 31)
H_FIRST, H_LAST = date(2026, 1, 1), date(2026, 11, 13)
YEARS = (2021, 2022, 2023, 2024, 2025)
OLD_LAST, NEW_FROM = date(2023, 12, 31), date(2024, 7, 1)

# option-table directories (<dir>/opt_<U>.npz, R29's format), as each dataset was priced (Amendment A)
D198, DH1, D196 = CACHE / "r198" / "r29", CACHE / "r199" / "h1" / "r29", CACHE / "r196" / "r29"
LSA, LSB = CACHE / "r199" / "liq" / "seg_a" / "r29", CACHE / "r199" / "liq" / "seg_b" / "r29"
IDX_DIRS = (D198, LSA, LSB, D196)            # idx_<U>.parquet sources for the spot (deduplicated by time)


def era(d: date) -> str:
    return "old" if d <= OLD_LAST else ("h1" if d < NEW_FROM else "new")


def table_dir(arm: str, und: str, d: date, seg: str | None = None) -> Path:
    """R72 / R51: R200 r51data.src_dirs (R199's for the Ex-BN indices, liq segments for BANKNIFTY); Liquidity: its own
    era segment's tables."""
    if arm == "LIQ":
        return {"a": LSA, "b": LSB, "c": D196}[seg]
    e = era(d)
    if und == "BANKNIFTY":
        return {"old": LSA, "h1": LSB, "new": D196}[e]
    return {"old": D198, "h1": DH1, "new": D196}[e]


# ------------------------------------------------------------------------------------------------ signals
def load_signals(first: date, last: date) -> pd.DataFrame:
    """Each arm's rows as signals (day, t, index, direction, ATM strike, qty; Liquidity's book and segment). No label or
    feature is read."""
    parts = []
    for arm, p in DATASETS.items():
        cols = ["day", "und", "side", "t", "strike", "qty"] + (["book", "seg"] if arm == "LIQ" else [])
        x = pd.read_parquet(p, columns=cols)
        x["day"] = pd.to_datetime(x["day"]).dt.date
        x = x[(x.day >= first) & (x.day <= last)].copy()
        x["arm"] = arm
        x["bull"] = (x.side == 1) if arm == "LIQ" else (x.side == "C")
        if arm != "LIQ":
            x["book"] = x.und
            x["seg"] = None
        x["sid"] = arm + ":" + x.index.astype(str)
        parts.append(x[["arm", "sid", "day", "und", "book", "seg", "t", "bull", "strike", "qty"]])
    s = pd.concat(parts, ignore_index=True)
    s["t"] = s.t.astype(int)
    s["qty"] = s.qty.astype(float)
    return s


# ------------------------------------------------------------------------------------------------ data access
def _load_opt(path_dir: Path, und: str):
    import r29cfg as K29
    import r29data as D29
    K29.OUT = path_dir
    return D29.load_options(und)


def strike_lists(op) -> dict:
    out: dict = {}
    for (d, s, k) in op.key:
        out.setdefault((d, s), []).append(k)
    return {k: np.array(sorted(v)) for k, v in out.items()}


def spot_table(und: str) -> dict:
    """{day ordinal: (375,) index close} from the R29 idx tables (good minutes only)."""
    parts = []
    for d in IDX_DIRS:
        f = d / f"idx_{und}.parquet"
        if f.exists():
            parts.append(pd.read_parquet(f, columns=["ts", "minute", "flag", "close"]))
    x = pd.concat(parts, ignore_index=True).drop_duplicates("ts").sort_values("ts")
    x = x[(x.flag == "ok") & (x.minute >= 0) & (x.minute < RP.N)]
    dd = pd.to_datetime(x.ts).dt.date.map(date.toordinal).values
    out = {}
    for d in np.unique(dd):
        m = dd == d
        a = np.full(RP.N, np.nan)
        a[x.minute.values[m]] = x.close.values[m]
        out[int(d)] = a
    return out


def spot_at(sp: dict, d: int, t: int) -> float:
    a = sp.get(d)
    if a is None:
        return float("nan")
    w = a[:t + 1]
    f = np.flatnonzero(np.isfinite(w))
    return float(w[f[-1]]) if len(f) else float("nan")


def further(ks: np.ndarray, k: float, side: str, n: int = 2):
    """The n-th listed strike beyond k on the out-of-the-money side (calls up, puts down); None if not listed."""
    if ks is None:
        return None
    if side == "C":
        up = ks[ks > k + 1e-9]
        return float(up[n - 1]) if len(up) >= n else None
    dn = ks[ks < k - 1e-9][::-1]
    return float(dn[n - 1]) if len(dn) >= n else None


def structures(op, ks_of, d: int, k: float, bull: bool):
    """{struct: (legs [(P, sign)], width)} or a reason string when a strike has no path."""
    own, opp = ("C", "P") if bull else ("P", "C")
    k_own2 = further(ks_of.get((d, own)), k, own)
    k_opp2 = further(ks_of.get((d, opp)), k, opp)
    if k_own2 is None or k_opp2 is None:
        return "no_wing_strike"
    P = {}
    for s, kk in ((own, k), (opp, k), (own, k_own2), (opp, k_opp2)):
        p = op.path(d, s, kk)
        if p is None:
            return "no_leg_path"
        P[(s, kk)] = p
    return {
        "S0": ([(P[(own, k)], 1)], 0.0),
        "S1": ([(P[(opp, k)], -1)], 0.0),
        "S2": ([(P[(opp, k)], -1), (P[(opp, k_opp2)], 1)], abs(k_opp2 - k)),
        "S3": ([(P[(own, k)], 1), (P[(own, k_own2)], -1)], abs(k_own2 - k)),
    }


def price_signal(op, ks_of, sp, r) -> tuple[list, str | None]:
    """Every structure x exit of one signal at 1x and 2x, or ([], reason) when any is unpriceable (paired drop)."""
    d = r.day.toordinal()
    exp = d in op.expiry
    sq = RP.sq_row(exp)
    st = structures(op, ks_of, d, float(r.strike), bool(r.bull))
    if isinstance(st, str):
        return [], st
    spot = spot_at(sp, d, int(r.t))
    if not np.isfinite(spot):
        return [], "no_spot"
    bse = r.und in BSE
    res = {}
    for s in STRUCTS:
        legs, w = st[s]
        for sm in (1.0, 2.0):
            o = RP.price(legs, int(r.t), sq, KIND[s], float(r.qty), r.day, bse, sm, struct=s, width=w, spot=spot,
                         expiry=exp)
            if o is None:
                return [], f"unpriceable_{s}"
            res[(s, sm)] = o
    rows = []
    for s in STRUCTS:
        for x in EXIT_NAMES:
            a, b = res[(s, 2.0)][x], res[(s, 1.0)][x]
            rows.append(dict(arm=r.arm, sid=r.sid, day=r.day, und=r.und, book=r.book, t=int(r.t), e=int(r.t) + 1,
                             expiry=exp, struct=s, exit=x, net2=a["net"], net1=b["net"], gross2=a["gross"],
                             charges2=a["charges"], margin=a["margin"], reason=a["reason"], exit_row=a["exit_row"],
                             beyond=a["beyond"], gap=a["gap"], width=st[s][1]))
    return rows, None


def _worker(args):
    und, sig = args
    sp = spot_table(und)
    rows, drops = [], []
    groups = {}
    for r in sig.itertuples(index=False):
        groups.setdefault(table_dir(r.arm, und, r.day, r.seg), []).append(r)
    for dpath, rs in groups.items():
        op = _load_opt(dpath, und)
        ks_of = strike_lists(op) if op is not None else {}
        for r in rs:
            if op is None:
                drops.append(dict(arm=r.arm, sid=r.sid, day=r.day, und=und, reason="no_table"))
                continue
            rr, why = price_signal(op, ks_of, sp, r)
            if why:
                drops.append(dict(arm=r.arm, sid=r.sid, day=r.day, und=und, reason=why))
            rows.extend(rr)
        del op, ks_of
    return rows, drops


def price_all(sig: pd.DataFrame, tag: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(u, sig[sig.und == u]) for u in UNDS if (sig.und == u).any()]
    rows, drops = [], []
    with ProcessPoolExecutor(max_workers=4) as ex:
        for rr, dd in ex.map(_worker, jobs):
            rows.extend(rr)
            drops.extend(dd)
    tr = pd.DataFrame(rows)
    dr = pd.DataFrame(drops, columns=["arm", "sid", "day", "und", "reason"])
    tr.to_parquet(OUT / f"trades_{tag}.parquet", index=False)
    dr.to_parquet(OUT / f"drops_{tag}.parquet", index=False)
    return tr, dr


# ------------------------------------------------------------------------------------------------ account walk
UORD = {u: i for i, u in enumerate(UNDS)}


def walk(c: pd.DataFrame, last_entry_row: int = RP.LAST_ENTRY_ROW) -> pd.DataFrame:
    """One open position per arm: candidates (one structure x exit) in time order (day, entry row, index order, book); a
    candidate is taken if its entry row <= 14:30 and it comes after the held position's exit row."""
    if not len(c):
        return c
    o = c.assign(_u=c.und.map(UORD)).sort_values(["day", "e", "_u", "book"], kind="mergesort")
    keep = []
    held_day, held_exit = None, -1
    for i, d, e, xr in zip(o.index, o.day.values, o.e.values, o.exit_row.values):
        if e > last_entry_row:
            continue
        if held_day == d and e <= held_exit:
            continue
        keep.append(i)
        held_day, held_exit = d, int(xr)
    return o.loc[keep].drop(columns="_u")


# ------------------------------------------------------------------------------------------------ statistics
def stats(tr: pd.DataFrame) -> dict:
    """The plan's "Reported" list for one trade list (account walk or ranking view)."""
    n = len(tr)
    if n == 0:
        return dict(trades=0)
    net = tr.net2.values.astype(float)
    peak = float(tr.margin.max())
    avg = float(tr.margin.mean())
    days = pd.Series(net, index=tr.day.values).groupby(level=0).sum().sort_index()
    mons = pd.Series(net, index=[str(d)[:7] for d in tr.day.values]).groupby(level=0).sum()
    eq = np.r_[0.0, np.cumsum(days.values)]
    dd = float(np.max(np.maximum.accumulate(eq) - eq))
    gw, gl = net[net > 0].sum(), -net[net < 0].sum()
    ll = float(min(net.min(), 0.0))
    pct = (lambda v: None if not peak > 0 else round(100.0 * v / peak, 2))
    gap_days = tr[tr.gap].day.nunique()
    return dict(trades=n, win=round(float((net > 0).mean()), 4), net=round(float(net.sum())),
                net_1x=round(float(tr.net1.sum())), gross=round(float(tr.gross2.sum())),
                charges=round(float(tr.charges2.sum())), pf=None if gl <= 0 else round(float(gw / gl), 3),
                peak_margin=round(peak), avg_margin=round(avg),
                rom=None if not avg > 0 else round(float(net.sum() / avg), 4),
                net_over_peak=None if not peak > 0 else round(float(net.sum() / peak), 4),
                max_dd=round(dd), max_dd_pct=pct(dd),
                worst_day=[str(days.idxmin()), round(float(days.min())), pct(float(days.min()))],
                worst_month=[str(mons.idxmin()), round(float(mons.min())), pct(float(mons.min()))],
                largest_loss=round(ll), largest_loss_pct=pct(ll),
                stops=int((tr.reason == "stop").sum()), beyond_stop=int(tr.beyond.sum()), gap_losses=int(tr.gap.sum()),
                gap_day_share=round(gap_days / days.size, 4), days=int(days.size))


def period_masks(tr: pd.DataFrame, holdout: bool) -> dict:
    y = pd.to_datetime(tr.day).dt.year
    if holdout:
        return {"2026": y == 2026}
    out = {str(k): y == k for k in YEARS}
    out["2021-2025"] = (y >= 2021) & (y <= 2025)
    return out


def day_t(rank: pd.DataFrame, arm: str, s: str, x: str) -> dict:
    """Ranking view, same signals: per trade return on margin, per day the mean of (structure - S0); one-sample t."""
    a = rank[(rank.arm == arm) & (rank.exit == x) & (rank.struct == s)].set_index("sid")
    b = rank[(rank.arm == arm) & (rank.exit == x) & (rank.struct == "S0")].set_index("sid")
    j = a[["day", "net2", "margin"]].join(b[["net2", "margin"]], rsuffix="_0", how="inner")
    diff = j.net2 / j.margin - j.net2_0 / j.margin_0
    dv = diff.groupby(j.day).mean()
    n = len(dv)
    if n < 2 or dv.std(ddof=1) <= 0:
        return dict(days=n, t=None, p=None)
    t = float(dv.mean() / (dv.std(ddof=1) / math.sqrt(n)))
    return dict(days=n, mean_day_diff=round(float(dv.mean()), 5), t=round(t, 3), p=RP.t_one_sided_p(t, n - 1))


def bh(pvals: dict) -> dict:
    items = sorted([(k, p) for k, p in pvals.items() if p is not None and np.isfinite(p)], key=lambda z: z[1])
    m = len(items)
    out = {k: None for k in pvals}
    prev = 1.0
    for i in range(m - 1, -1, -1):
        prev = min(prev, items[i][1] * m / (i + 1))
        out[items[i][0]] = prev
    return out


def tables(tr: pd.DataFrame, holdout: bool) -> dict:
    """{arm: {struct: {exit: {"walk": {period: stats}, "rank": {period: stats}}}}}."""
    out = {}
    for arm in ARMS:
        out[arm] = {}
        for s in STRUCTS:
            out[arm][s] = {}
            for x in EXIT_NAMES:
                c = tr[(tr.arm == arm) & (tr.struct == s) & (tr.exit == x)]
                w = walk(c)
                pm, pw = period_masks(c, holdout), period_masks(w, holdout)
                out[arm][s][x] = dict(walk={k: stats(w[m.values]) for k, m in pw.items()},
                                      rank={k: stats(c[m.values]) for k, m in pm.items()})
    return out


def verdict_read(tab: dict, tr: pd.DataFrame) -> dict:
    """Bars 1 - 3 on 2021 - 2025 (bar 4 waits for the 2026 read)."""
    rank = tr[pd.to_datetime(tr.day).dt.year <= 2025]
    tt = {}
    for arm in ARMS:
        for s in STRUCTS[1:]:
            for x in EXIT_NAMES:
                tt[f"{arm}|{s}|{x}"] = day_t(rank, arm, s, x)
    q = bh({k: v["p"] for k, v in tt.items()})
    out = {}
    for k, v in tt.items():
        arm, s, x = k.split("|")
        W, W0 = tab[arm][s][x]["walk"], tab[arm]["S0"][x]["walk"]
        T, T0 = W["2021-2025"], W0["2021-2025"]
        pos_years = sum(1 for y in YEARS if W.get(str(y), {}).get("trades", 0) and W[str(y)]["net"] > 0)
        nop, nop0 = T.get("net_over_peak"), T0.get("net_over_peak")
        b1 = nop is not None and nop0 is not None and nop > nop0 and pos_years >= 4
        b2 = v["t"] is not None and v["t"] >= 2.0 and q[k] is not None and q[k] <= 0.10
        b3 = (T.get("max_dd_pct") is not None and T0.get("max_dd_pct") is not None and T["max_dd_pct"] <= T0["max_dd_pct"]
              and T.get("largest_loss_pct") is not None and -T["largest_loss_pct"] < 25.0)
        out[k] = dict(net_over_peak=nop, s0_net_over_peak=nop0, positive_years=pos_years, bar1=bool(b1),
                      t=v["t"], p=None if v["p"] is None else round(v["p"], 6), q=None if q[k] is None else round(q[k], 5),
                      days=v["days"], mean_day_rom_diff=v.get("mean_day_diff"), bar2=bool(b2),
                      max_dd_pct=T.get("max_dd_pct"), s0_max_dd_pct=T0.get("max_dd_pct"),
                      largest_loss_pct=T.get("largest_loss_pct"), bar3=bool(b3))
    return out


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def drop_summary(sig: pd.DataFrame, dr: pd.DataFrame) -> dict:
    out = {}
    for arm in ARMS:
        n = int((sig.arm == arm).sum())
        d = dr[dr.arm == arm]
        out[arm] = dict(signals=n, unpriceable=int(len(d)), priced=n - int(len(d)),
                        reasons={k: int(v) for k, v in d.reason.value_counts().items()})
    return out


def cmd_read():
    if HOLDOUT_FLAG.exists():
        sys.exit("the 2026 holdout was already read; the read tables are frozen")
    sig = load_signals(FIRST, READ_LAST)
    assert pd.to_datetime(sig.day).dt.year.max() <= 2025
    tr, dr = price_all(sig, "read")
    assert pd.to_datetime(tr.day).dt.year.max() <= 2025
    tab = tables(tr, holdout=False)
    ver = verdict_read(tab, tr)
    RESULTS.mkdir(parents=True, exist_ok=True)
    res = dict(study="R201", written_read=datetime.now(timezone.utc).isoformat(), period_read="2021-08-01..2025-12-31",
               primary="2x half-spread, account walk", signals_read=drop_summary(sig, dr), read=tab, verdict_read=ver)
    (RESULTS / "r201.json").write_text(json.dumps(_clean(res), indent=1))
    print(json.dumps(_clean(drop_summary(sig, dr))), flush=True)


def cmd_holdout():
    res = json.loads((RESULTS / "r201.json").read_text())
    if "verdict_read" not in res:
        sys.exit("write the 2021 - 2025 tables first")
    if HOLDOUT_FLAG.exists():
        sys.exit("the 2026 holdout was already read once")
    HOLDOUT_FLAG.write_text(datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") +
                            " R201 2026 (1 Jan - 13 Nov) read once, after the 2021 - 2025 tables were written\n")
    sig = load_signals(H_FIRST, H_LAST)
    tr, dr = price_all(sig, "holdout")
    tab = tables(tr, holdout=True)
    final = {}
    for k, v in res["verdict_read"].items():
        arm, s, x = k.split("|")
        T = tab[arm][s][x]["walk"]["2026"]
        T0 = tab[arm]["S0"][x]["walk"]["2026"]
        nop, nop0 = T.get("net_over_peak"), T0.get("net_over_peak")
        b4 = nop is not None and nop0 is not None and nop > nop0 and T.get("net", 0) > 0
        final[k] = dict(v, net_over_peak_2026=nop, s0_net_over_peak_2026=nop0, net_2026=T.get("net"), bar4=bool(b4),
                        passed=bool(v["bar1"] and v["bar2"] and v["bar3"] and b4))
    res.update(written_holdout=datetime.now(timezone.utc).isoformat(), signals_2026=drop_summary(sig, dr),
               holdout=tab, verdict=final)
    (RESULTS / "r201.json").write_text(json.dumps(_clean(res), indent=1))
    print(json.dumps(_clean(drop_summary(sig, dr))), flush=True)


if __name__ == "__main__":
    {"read": cmd_read, "holdout": cmd_holdout}.get((sys.argv[1:] or [""])[0], lambda: sys.exit(__doc__))()
