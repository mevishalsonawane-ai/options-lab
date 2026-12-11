"""The AI selector's input frame, parity fixtures (research R250: the model's inputs exactly as the PHONE can compute them), from the
research's own reference `day_frame(W, d, cols, k=20, upto=m)` in research/ai_trader/r250ref.py (branch claude/ai-trader-20261209):

    python3 -I android/tools/ai_sel_frame_fixture.py <checkout> [<out dir>] [<yyyy-mm-dd> ...]

<checkout> is a checkout that holds research/ai_trader (the reference and the research functions it calls: r235meta, r236ind,
r237lib, r245gex, r230features, r246enh, h37's sigs.profile_levels). It needs the research cache ~/.cache/iraalgo/ai (the five
indices' minute grids, India VIX, NSE's participant file, rows.parquet for the days to expiry, and the frozen model's column list
frozen_r249/meta.json). <out dir> defaults to android/engine/src/test/resources/aisel beside this tool. Nothing is read from the
network and nothing under research/ is changed.

For each day it writes frame_<yyyy-mm-dd>.json.gz (as `gzip -n -9`: no name, no time, so a rerun reproduces the file):

  - "bars": for each index present that day, the sessions `r250ref.mini(W.G[u], W.pos[u][d], 20)` gives (the 20 before and the
    day itself): their dates and each session's 375 minutes of open / high / low / close (09:15 .. 15:29; a missing minute is null);
  - "vix": India VIX's 375 minutes of the day; "vixPrev": the mean of the last 30 minutes of the VIX session before it; "part": the
    six participant inputs of NSE's file published before the day; "dte": the research's days to expiry per index (null: unknown);
    "events": the three scheduled-event flags - all exactly as `r250ref._ctx` hands them to r230features.day_features;
  - "cols": the model's phone columns, in the model's order: the 217 of frozen_r249/meta.json less `r250phone.missing_cols` (the
    45 the phone leaves blank) = 172;
  - "va": per index, h37's `profile_levels` of the session before (POC, VAH, VAL; null: not computable), for the value-area check;
  - "lib": per index, the research library's 55 indicators (`r237lib.library(r235meta.bars(mini))`) on the DAY's own 5-minute bars,
    with those bars' numbers "b" - the Kotlin test hands them to AiSelInputs.frame through its `library` argument (the library's
    own port, AiSelLib on the same branch, is held to the research by its own test), so all 172 inputs can be compared;
  - "full": the reference's frame of the whole day (`upto` None): every proposal's strat, und, b, dm, side and its 172 inputs "x"
    (NaN is null; every float is written with Python's repr, which reads back to the same double);
  - "upto": for several live minutes m (only the day's minutes <= m known), the reference's frame at m: the same fields, where a
    row whose 172 inputs are bit for bit those of a row of "full" carries that row's number "same" in place of "x".

The tool checks on the way: every index has options that day (`hasopt`, as the reference asks), the event flags are the same for
every index (the calendar has only whole-market events), the reference called with the 217 columns leaves the 45 blank ones blank
- but for three: r230features makes atm_vol5_lots 0, liq_rng5 0 and liq_zero15 15 out of an all-missing chain, and the reference
does not blank them (r250phone.blank does); none of the 45 is written here - and the library's values the reference used at every
`upto` are bit for bit the whole day's at the same bars (bars up to m only).

The days: 2026-11-03 (NIFTY's expiry day: its R52 is dropped; R52 fires on the other four; three indices have no days-to-expiry),
2026-07-23 (SENSEX's expiry day; R52 puts on the other four), 2026-11-09 (the session after Diwali's one-hour session of Sunday
8 Nov: a 70-minute session inside the 20-session history, no value area for it), 2026-11-08 (that one-hour session itself: the
day's first minute is 14:20, so most of the day's minutes are missing).

Signal source: the index's own bars (the default); VIX, the calendar and the participant file are context. Plain-English notes,
11 Dec 2026.
"""
import gzip
import json
import math
import os
import sys
import warnings
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
repo = sys.argv[1]
out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE.parent / "engine/src/test/resources/aisel"
DAYS = sys.argv[3:] or ["2026-11-03", "2026-07-23", "2026-11-09", "2026-11-08"]
sys.path.insert(0, repo + "/research/ai_trader")

import numpy as np  # noqa: E402

import r235meta as ME  # noqa: E402
import r237lib as LB  # noqa: E402
import r250phone as PH  # noqa: E402
import r250ref as R  # noqa: E402

warnings.simplefilter("ignore")           # numpy's "mean of empty slice" on minutes no index has printed yet
K = R.K_PHONE
UPTO = (4, 14, 19, 64, 149, 152, 329)     # live minutes: bar ends, one before 09:30 and one inside a bar (152)
UPTO_EXTRA = {"2026-11-08": (304, 309, 319, 322, 339, 374)}    # the one-hour session starts at minute 305
KEYS = ("strat", "und", "b", "dm", "side")


def num(x):
    x = float(x)
    assert not math.isinf(x), "an infinite value: null is the blank (NaN) only"
    return None if x != x else x


def arr(a):
    return [num(v) for v in a]


def same_bits(a, b):
    """Bit for bit the same doubles (0.0 is not -0.0), a blank matching a blank."""
    a, b = np.atleast_1d(np.asarray(a, float)), np.atleast_1d(np.asarray(b, float))
    return bool(((a.view(np.int64) == b.view(np.int64)) | (np.isnan(a) & np.isnan(b))).all())


def rows_of(X, keep, full=None):
    """(the frame's rows, their inputs as an array); with `full` (the whole day's pair) a row with the same key and bit-equal
    inputs points at the whole day's row."""
    out = []
    vals = X[keep].to_numpy(float) if len(X) else np.zeros((0, len(keep)))
    at = {} if full is None else {tuple(r[k] for k in KEYS): n for n, r in enumerate(full[0])}
    for n, r in enumerate(X.itertuples(index=False)):
        rec = dict(strat=r.strat, und=r.und, b=int(r.b), dm=int(r.dm), side=int(r.side))
        j = at.get(tuple(rec[k] for k in KEYS))
        if j is not None and same_bits(full[1][j], vals[n]):
            rec["same"] = j
        else:
            rec["x"] = [num(v) for v in vals[n]]
        out.append(rec)
    return out, vals


def one(W, ds, cols, keep, miss):
    d = date.fromisoformat(ds).toordinal()
    unds = [u for u in R.DA.UNDS if d in W.pos[u]]
    M = {u: R.mini(W.G[u], W.pos[u][d], K) for u in unds}
    assert all(bool(W.G[u]["hasopt"][W.pos[u][d]]) for u in unds), "an index without options that day: the phone port has no such case"
    vix = W.vix.get(d, np.full(R.N, np.nan))
    ctx = {u: R._ctx(W, u, d, vix) for u in unds}
    c0 = next(c for c in ctx.values() if c is not None)
    for c in ctx.values():
        assert c is None or (c["ev"] == c0["ev"] and same_bits(c["pvix"], c0["pvix"]) and all(same_bits(c["part"][k], c0["part"][k]) for k in c0["part"]))
    out = dict(day=ds, k=K, unds=unds, cols=keep,
               bars={u: dict(days=[date.fromordinal(int(v)).isoformat() for v in M[u]["days"]],
                             o=[arr(r) for r in M[u]["open"]], h=[arr(r) for r in M[u]["high"]],
                             l=[arr(r) for r in M[u]["low"]], c=[arr(r) for r in M[u]["close"]]) for u in unds},
               vix=arr(vix), vixPrev=num(c0["pvix"]), part={k: num(v) for k, v in c0["part"].items()},
               dte={u: num(W.dte.get((u, d), np.nan)) for u in unds}, events={k: float(v) for k, v in c0["ev"].items()})
    out["va"] = {}
    for u in unds:
        g = M[u]
        lev = R.AR.H37.profile_levels(g["high"][-2:-1], g["low"][-2:-1], g["close"][-2:-1])[0] if len(g["days"]) >= 2 else [np.nan] * 3
        out["va"][u] = None if not lev[0] == lev[0] else [float(v) for v in lev]
    lib = {}
    for u in unds:
        x = ME.bars(M[u])
        today = (x.day == d).to_numpy()
        lib[u] = dict(b=[int(v) for v in x.b[today]], f={k: v[today] for k, v in LB.library(x).items()})
    out["lib"] = {u: dict(b=v["b"], f={k: arr(a) for k, a in v["f"].items()}) for u, v in lib.items()}
    libcols = [c for c in keep if c in next(iter(lib.values()))["f"]]
    assert len(libcols) == 55, len(libcols)

    notblank = set()

    def frame(upto):
        X = R.day_frame(W, d, cols, k=K, upto=upto)
        if len(X):
            notblank.update(c for c in miss if X[c].notna().any())
            for r in X.itertuples(index=False):         # the library is read bar by bar: the same values at every upto
                at = lib[r.und]["b"].index(int(r.b))
                assert all(same_bits(getattr(r, c), lib[r.und]["f"][c][at]) for c in libcols), (ds, upto, r.strat, r.und, r.b)
        return X

    full = rows_of(frame(None), keep)
    out["full"] = full[0]
    out["upto"] = {str(m): rows_of(frame(m), keep, full)[0] for m in sorted(set(UPTO + UPTO_EXTRA.get(ds, ())))}
    # day_features fills three chain inputs from an all-missing chain with a constant (0 lots, 0 range, 15 untraded minutes) and the
    # reference does not blank them, where r250phone.blank does. The phone's columns are the 172: none of the 45 is written.
    assert notblank <= {"atm_vol5_lots", "liq_rng5", "liq_zero15"}, notblank
    return out


def main():
    cols = json.load(open(os.path.expanduser("~/.cache/iraalgo/ai/frozen_r249/meta.json")))["cols"]
    miss = PH.missing_cols(cols)
    keep = [c for c in cols if c not in set(miss)]
    assert (len(cols), len(miss), len(keep)) == (217, 45, 172)
    W = R.World()
    out_dir.mkdir(parents=True, exist_ok=True)
    for ds in DAYS:
        f = one(W, ds, cols, keep, miss)
        raw = json.dumps(f, separators=(",", ":"), allow_nan=False).encode()
        path = out_dir / f"frame_{ds}.json.gz"
        with open(path, "wb") as fh, gzip.GzipFile(filename="", mode="wb", fileobj=fh, compresslevel=9, mtime=0) as z:
            z.write(raw)
        own = {m: sum("x" in r for r in rows) for m, rows in f["upto"].items()}
        print(ds, "proposals", len(f["full"]), {m: len(rows) for m, rows in f["upto"].items()}, "rows not the whole day's", own,
              "R52", [(r["und"], r["side"]) for r in f["full"] if r["strat"] == "R52"], "bytes", path.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
