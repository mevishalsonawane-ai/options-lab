"""R200 R72 delayed entry (PREREG.md "entry delay"): for every pre-2026 R72 candidate, the same ATM option bought 5 minutes
later (signal row t + 5, filled at the open of t + 6 with R29's fill), and whether the option had moved against the trade
by then (its close at t + 5 below the open of the original entry minute t + 1, which is known at t + 5's close).

    python3 r200delay.py build      # -> ~/.cache/iraalgo/r200/r72/delay_pre2026.parquet
    python3 r200delay.py run        # registry rows

Delayed nets (2x cost, dated charges, 1 lot, R29's simulate): d_h30 (sold 30 minutes after the delayed entry, no stop),
d_x4, d_x1. Rows come only from r200data.load() (no 2026 row). Signal source: the index. Plain-English notes, 30 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r200data as D  # noqa: E402

DELAY = 5
P_OUT = D.OUT / "delay_pre2026.parquet"
INF = 1e18


def delayed_row(P, t: int, sq: int, qty: float, d: date, bse: bool, R, S29) -> dict:
    """Delayed-entry nets of one candidate from its option path P (5, 375). Reads the path from t + 1 on only for the
    move check (known at t + 5's close) and from t + 6 on for the delayed trade."""
    nan = float("nan")
    out = dict(d_cond=nan, d_move5=nan, d_h30=nan, d_x4=nan, d_x1=nan)
    if P is None:
        return out
    t5 = t + DELAY
    if t5 + 1 >= sq:
        return out
    o0 = P[0][t + 1]
    c5 = D._lv(np.asarray(P[3], float), t5, 4)
    if np.isfinite(o0) and o0 > 0 and np.isfinite(c5):
        out["d_move5"] = float(c5 / o0 - 1.0)
        out["d_cond"] = float(c5 >= o0)
    S = S29.simulate
    en, ex, *_ = S(P, t5, sq, 2.0, INF, 0.0, INF, 0.0, INF, 30, float(qty), 2.0)
    out["d_h30"] = R.dated_net(en, ex, qty, d, bse)
    for name, col in (("X4", "d_x4"), ("X1", "d_x1")):
        a = S29.EXITS[name]
        en, ex, *_ = S(P, t5, sq, a[0], a[1], a[2], a[3], a[4], a[5], a[6], float(qty), 2.0)
        out[col] = R.dated_net(en, ex, qty, d, bse)
    return out


def build():
    sys.path.insert(0, str(D.R199_DATA))
    import r72data as R
    R._paths()
    import sim as S29
    df = D.load(with_new=False)
    res = []
    for u in R.EXEC:
        sub = df[df.und == u]
        opts = R.load_opts(u)
        for r in sub.itertuples(index=False):
            dd = pd.Timestamp(r.day).date()
            dord = dd.toordinal()
            op = opts[R.src_of(dord)]
            P = op.path(dord, r.side, r.strike) if op is not None else None
            sq = R._sq_row(op, dord) if op is not None else 0
            x = delayed_row(P, int(r.t), sq, float(r.qty), dd, u in R.BSE, R, S29)
            res.append(dict(day=pd.Timestamp(dd), und=u, side=r.side, er=int(r.er), **x))
        del opts
        print(u, "done", flush=True)
    out = D.drop_holdout(pd.DataFrame(res))
    out.to_parquet(P_OUT, index=False)
    print(out.describe().T.to_string())


def run():
    import r200run as RR
    df = D.load()
    dl = D.drop_holdout(pd.read_parquet(P_OUT))
    df = df.merge(dl, on=["day", "und", "side", "er"], how="left", validate="one_to_one")
    days = df["day"].values
    yrs = pd.to_datetime(df["day"]).dt.year.values
    for ex, imm, dcol in (("h30", "ret30", "d_h30"), ("x4", "ref_x4_2x", "d_x4"), ("x1", "ref_x1_2x", "d_x1")):
        for kind in ("cond", "all"):
            vid = f"D_delay5_{kind}|delay|{ex}"
            if vid in RR.registry_ids():
                continue
            per = {}
            for y in RR.YEARS:
                m = (yrs == y) & np.isfinite(df[imm].values)
                a = df[imm].values[m]
                b = df[dcol].values[m]
                c = df["d_cond"].values[m]
                if kind == "cond":   # enter at +5 only if not moved against; else no trade
                    lots = np.where((c == 1) & np.isfinite(b), 2.0, 0.0)
                    sys_net = np.where(lots > 0, b, 0.0) * lots
                    base = a * lots.mean()
                else:                 # always enter at +5 (immediate where the delayed entry has no fill)
                    sys_net = 2 * np.where(np.isfinite(b), b, a)
                    base = 2 * a
                per[y] = (days[m], sys_net, base)
            row = dict(variant_id=vid, description=("enter 5 min late only if the option has not moved against the "
                                                    "trade (else skip)" if kind == "cond" else
                                                    "always enter 5 min late") + f", {ex} from the delayed entry",
                       model="rule (no fit)", label="", features="option path at t+5", use="delay", exit=ex,
                       eligible=True, note="baseline: immediate entry, same average lots, same exit")
            row.update(RR.evaluate_parts(df, per))
            RR.append_row(row)
            print(vid, {k: row.get(k) for k in ("d2023", "d2024", "d2025", "day_t", "sys_dd", "base_dd")}, flush=True)


if __name__ == "__main__":
    {"build": build, "run": run}[sys.argv[1]]()
