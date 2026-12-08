"""R225 data (PREREG.md section 2 and Amendment A): every NSE cash-market bhavcopy (EQ and BE series) into date x ISIN panels,
prices back-adjusted for splits / bonuses, plus NIFTY 50 daily (Yahoo, cached by R223).

    python3 -I research/hunt/r225_vcp/r225data.py build     # -> ~/.cache/iraalgo/r225/panel.npz (outside git)

Adjustment (Amendment A): a session whose open gaps from the previous close by a standard split / bonus ratio (within 4%,
the stock at Rs 10 or more, the new level holding over the next 5 closes) is a corporate action; so is one whose PREVCLOSE
differs from the previous close by over 2%. Every earlier price is multiplied by the ratio (volumes divided by it). `raw` keeps
the cumulative factor so a rupee price on any day = adjusted price / raw factor. No outcome is computed here.
Plain-English notes, 6 Dec 2026.
"""
from __future__ import annotations

import glob
import io
import json
import os
import sys
import zipfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

C = Path("~/.cache/iraalgo/r225").expanduser()
BHAV = C / "bhav"
PANEL = C / "panel.npz"
NIFTY_CSV = Path("~/.cache/iraalgo/r223/daily/NSEI.csv").expanduser()
EVENT_TOL = 0.02


def read_one(fn: str) -> pd.DataFrame:
    z = zipfile.ZipFile(fn)
    d = pd.read_csv(z.open(z.namelist()[0]))
    day = date.fromisoformat(Path(fn).name[:10])
    if "SYMBOL" in d.columns:
        d = d.rename(columns={"SYMBOL": "sym", "SERIES": "ser", "OPEN": "o", "HIGH": "h", "LOW": "l", "CLOSE": "c",
                              "PREVCLOSE": "pc", "TOTTRDQTY": "v", "TOTTRDVAL": "val", "ISIN": "isin"})
    else:
        d = d.rename(columns={"TckrSymb": "sym", "SctySrs": "ser", "OpnPric": "o", "HghPric": "h", "LwPric": "l",
                              "ClsPric": "c", "PrvsClsgPric": "pc", "TtlTradgVol": "v", "TtlTrfVal": "val", "ISIN": "isin"})
    d["ser"] = d["ser"].astype(str).str.strip()
    d = d[d.ser.isin(["EQ", "BE"])]
    d = d[["sym", "ser", "o", "h", "l", "c", "pc", "v", "val", "isin"]].copy()
    d["day"] = day
    return d


# Amendment A (6 Dec 2026, before any signal): NSE's PREVCLOSE is NOT adjusted on split / bonus ex-dates (checked on
# TATASTEEL 28 Jul 2022, IRCTC 28 Oct 2021, NESTLEIND 5 Jan 2024), so the action is read from the open's gap instead: a
# gap within +/- GAP_TOL of a standard split / bonus / consolidation ratio, at least 30% in size. Where PREVCLOSE itself
# was adjusted (it differs from the previous close by over 2%), that ratio is used.
RATIOS = (1 / 2, 1 / 3, 2 / 3, 1 / 4, 1 / 5, 2 / 5, 1 / 10, 1 / 2.5, 3 / 5, 1 / 20, 2.0, 3.0, 4.0, 5.0, 10.0)
GAP_TOL = 0.04


MIN_PRICE = 10.0          # a one-tick jump in a penny stock (Rs 0.05 -> 0.10) is not a split
HOLD_TOL = 0.25           # a split's new level holds: the median of the next 5 closes within 25% of prev close x ratio


def action_factor(pc, prev_c, gap, next_closes=None):
    """(factor, how) for a session, or (None, None). factor multiplies every earlier price. next_closes = the raw closes
    of this session and up to 4 after it (only used to confirm a gap event; the factor itself is a standard ratio)."""
    if np.isfinite(pc) and pc > 0 and np.isfinite(prev_c) and abs(pc / prev_c - 1) > EVENT_TOL:
        return float(pc / prev_c), "prevclose"
    if not (np.isfinite(gap) and gap > 0) or 0.7 < gap < 1.4 or not (prev_c >= MIN_PRICE):
        return None, None
    for r in RATIOS:
        if abs(gap / r - 1) <= GAP_TOL:
            if next_closes is not None:
                nc = np.asarray(next_closes, float)
                nc = nc[np.isfinite(nc)]
                if len(nc) == 0 or abs(np.median(nc) / (prev_c * r) - 1) > HOLD_TOL:
                    return None, None
            return float(r), "gap"
    return None, None


# Amendment B (6 Dec 2026): Yahoo's split events (bonuses included) where its date's open gap in the bhavcopy agrees with
# the ratio within YAHOO_TOL; found after Amendment A missed bonuses at 0.75 / 0.8 / 0.83 (inside the 0.7 - 1.4 band).
YAHOO = C / "yahoo_splits.json"
YAHOO_TOL = 0.10


def yahoo_session(rows, day_ix, ts):
    """Index k into the ISIN's sessions such that rows[k + 1] is the first of its sessions on or after Yahoo's event date
    (Yahoo stamps 09:15 IST, so the UTC date is the Indian date). None when outside its history."""
    d = date.fromordinal(date(1970, 1, 1).toordinal() + (int(ts) + 19800) // 86400)
    pos = int(np.searchsorted(day_ix[rows], d.toordinal()))
    if pos < 1 or pos >= len(rows):
        return None
    return pos - 1


def chain_isins(t: pd.DataFrame):
    """A split or face-value change gives a stock a new ISIN. Link ISIN A -> B when B's first session is the session after
    A's last one and A's last symbol is B's first symbol; every row of B (and its own successors) takes A's root ISIN, so
    the series runs on and NSE's PREVCLOSE on B's first day carries the adjustment. Returns (t, links)."""
    sess = sorted(t.day.unique())
    nxt = {d: sess[k + 1] for k, d in enumerate(sess[:-1])}
    t = t.sort_values(["day"])
    g = t.groupby("isin")
    first_day, last_day = g.day.min(), g.day.max()
    first_sym, last_sym = g.sym.first(), g.sym.last()
    starts = {}
    for isin, d in first_day.items():
        starts.setdefault((d, first_sym[isin]), []).append(isin)
    parent = {}
    links = []
    for a, d in last_day.items():
        n = nxt.get(d)
        if n is None:
            continue
        cand = [b for b in starts.get((n, last_sym[a]), []) if b != a]
        if len(cand) == 1:
            parent[cand[0]] = a
            links.append((a, cand[0], str(n), last_sym[a]))

    def root(x):
        while x in parent:
            x = parent[x]
        return x
    t = t.copy()
    t["isin"] = t["isin"].map(lambda x: root(x) if x in parent else x)
    return t, links


def build():
    fs = sorted(glob.glob(str(BHAV / "*.csv.zip")))
    parts = []
    for i, f in enumerate(fs):
        try:
            parts.append(read_one(f))
        except Exception as e:                              # a damaged file is reported, never filled
            print("skip", f, e, flush=True)
        if i % 250 == 0:
            print(i, len(fs), flush=True)
    t = pd.concat(parts, ignore_index=True)
    t, links = chain_isins(t)
    t = t.sort_values(["isin", "day", "ser"]).drop_duplicates(["isin", "day"], keep="first")    # EQ before BE
    days = sorted(t.day.unique())
    isins = sorted(t["isin"].unique())
    di = {d: k for k, d in enumerate(days)}
    ii = {s: k for k, s in enumerate(isins)}
    r, c = t.day.map(di).values, t["isin"].map(ii).values
    shp = (len(days), len(isins))

    def mat(col, dtype=np.float64):
        m = np.full(shp, np.nan, dtype)
        m[r, c] = t[col].values.astype(dtype)
        return m

    O, H, L, CL, PC, V, VAL = (mat(k) for k in ("o", "h", "l", "c", "pc", "v", "val"))
    EQ = np.zeros(shp, bool)
    EQ[r, c] = (t.ser.values == "EQ")
    # corporate-action factors per ISIN: f_t = PC_t / previous traded close
    F = np.ones(shp)
    events = []
    sym_of = t.groupby("isin").sym.last().to_dict()
    ysp = json.loads(YAHOO.read_text()) if YAHOO.exists() else {}
    day_ix = np.array([d.toordinal() for d in days])
    yahoo_seen = yahoo_used = 0
    for j in range(shp[1]):
        rows = np.flatnonzero(np.isfinite(CL[:, j]))
        if len(rows) < 2:
            continue
        prev_c = CL[rows[:-1], j]
        pc = PC[rows[1:], j]
        gap = O[rows[1:], j] / prev_c
        ydone = set()
        for ts, num, den in (ysp.get(sym_of[isins[j]]) or []):
            yahoo_seen += 1
            k = yahoo_session(rows, day_ix, ts)
            if k is None or not (num > 0 and den > 0):
                continue
            f = den / num
            if np.isfinite(gap[k]) and abs(gap[k] / f - 1) <= YAHOO_TOL:
                F[rows[k + 1], j] = f
                ydone.add(k)
                yahoo_used += 1
                events.append((isins[j], str(days[rows[k + 1]]), float(f), "yahoo"))
        for k in range(len(rows) - 1):
            if k in ydone:
                continue
            f, how = action_factor(pc[k], prev_c[k], gap[k], CL[rows[k + 1:k + 6], j])
            if f is not None:
                F[rows[k + 1], j] = f
                events.append((isins[j], str(days[rows[k + 1]]), float(f), how))
    # cumulative factor applied to every session BEFORE the event (product of later factors)
    cum = np.ones(shp)
    run = np.ones(shp[1])
    for k in range(shp[0] - 1, -1, -1):
        cum[k] = run
        run = run * F[k]
    O, H, L, CL = O * cum, H * cum, L * cum, CL * cum
    V = V / cum
    sym_last = t.groupby("isin").sym.last().reindex(isins).values
    n = pd.read_csv(NIFTY_CSV, parse_dates=["t"])
    n["t"] = n.t.dt.date
    n = n.drop_duplicates("t", keep="last").set_index("t").close
    nifty = n.reindex(days).ffill().values
    np.savez_compressed(PANEL, days=np.array([d.toordinal() for d in days]), isins=np.array(isins), syms=np.array([str(x) for x in sym_last]),
                        o=O.astype(np.float32), h=H.astype(np.float32), l=L.astype(np.float32), c=CL.astype(np.float32),
                        v=V.astype(np.float32), val=VAL.astype(np.float32), eq=EQ, raw=cum.astype(np.float32),
                        nifty=nifty.astype(np.float64), nifty_full_days=np.array([d.toordinal() for d in n.index]),
                        nifty_full=n.values.astype(np.float64))
    ev = pd.DataFrame(events, columns=["isin", "day", "ratio", "how"])
    ev["sym"] = ev["isin"].map(dict(zip(isins, sym_last)))
    ev.to_csv(C / "events.csv", index=False)
    meta = dict(days=len(days), first=str(days[0]), last=str(days[-1]), isins=len(isins), events=len(ev),
                missing_files=len(glob.glob(str(BHAV / "*.missing"))))
    meta["isin_links"] = len(links)
    meta["yahoo_events_seen"], meta["yahoo_events_used"] = yahoo_seen, yahoo_used
    pd.DataFrame(links, columns=["from", "to", "day", "sym"]).to_csv(C / "isin_links.csv", index=False)
    (C / "panel_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta), flush=True)


def load() -> dict:
    z = np.load(PANEL, allow_pickle=False)
    out = {k: z[k] for k in z.files}
    out["dates"] = [date.fromordinal(int(x)) for x in out["days"]]
    return out


if __name__ == "__main__":
    {"build": build}[sys.argv[1]]()
