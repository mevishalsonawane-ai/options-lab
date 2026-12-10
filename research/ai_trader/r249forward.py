"""R249 (FORWARD.md): the frozen small-target AI and its forward test on sessions after 13 Nov 2026.

    python3 -I research/ai_trader/r249forward.py freeze        # train ONCE on everything to 13 Nov 2026 -> frozen_r249/ + manifest
    python3 -I research/ai_trader/r249forward.py check         # the frozen files match the manifest and still score the same
    python3 -I research/ai_trader/r249forward.py replay 20     # mechanics only, on the last 20 TRAINING sessions (not evidence)
    python3 -I research/ai_trader/r249forward.py calcheck      # the forward expiry calendar against the data's own, on history
    python3 -I research/ai_trader/r249forward.py expcheck      # R248's 2026 year re-scored with the expiry inputs from the calendar
    # the forward test (these three work in their own cache, ~/.cache/iraalgo/ai_fwd, so the research caches stay as they were):
    python3 -I research/ai_trader/r249forward.py restore       # on a new machine: the frozen model back from Drive, hashes checked
    python3 -I research/ai_trader/r249forward.py sync          # the Drive lake + NSE's participant OI files -> the forward cache's lake
    python3 -I research/ai_trader/r249forward.py rebuild       # grids, inputs and priced proposals, every session in the lake
    python3 -I research/ai_trader/r249forward.py run           # score, pick, price, append the ledger -> results/forward.json

Nothing is fitted after the freeze: a forward session is scored by the saved trees against the saved training scores.
Signal source: the index; the option is bought by the strike rule. Paper research only - no order is placed or proposed
anywhere here. Plain-English notes, 10 Dec 2026.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

if sys.argv[1:2] and sys.argv[1] in ("sync", "participants", "rebuild", "run"):      # before r230data / r230features are imported
    os.environ.setdefault("IRAALGO_AI_CACHE", "~/.cache/iraalgo/ai_fwd")
    os.environ.setdefault("IRAALGO_AI_LAST", "2099-12-31")
    os.environ.setdefault("IRAALGO_AI_EXPIRY_CALENDAR_FROM", "2026-11-13")

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402
import r246enh as EN  # noqa: E402
import r247stress as ST  # noqa: E402
import r249cal as FC  # noqa: E402

DA, AG, SIM, RB = ME.DA, ME.AG, ME.SIM, ME.RB
RES = HERE / "results"
FROZEN = Path("~/.cache/iraalgo/ai/frozen_r249").expanduser()      # never under IRAALGO_AI_CACHE: one frozen model
DRIVE = "gdrive:IraAlgo-data-lake/brain_models/r249"
FREEZE_DAY = date(2026, 11, 13).toordinal()                         # the last training session
DONCHIAN = ("DON20", "BREADTH")                                     # computed (confluence counts them), never traded
STOP, TGT, HOLD_MIN = 0.15, 0.10, 30                                # R248's named cell
MAX_DAY = 3
REVIEWS = (20, 60, 120)
WIN_BAR = 0.55
REF_SESSIONS = 30                                                   # training sessions whose scores are kept as a pipeline check
KEYS = ["day", "und", "strat", "dm", "side"]
LEDGER = RES / "forward_ledger.csv"
LEDGER_COLS = ["date", "time", "und", "strat", "side", "score", "net1", "net2", "day", "dm"]


# ------------------------------------------------------------------------------------------------ the frozen model
def fit(tr: pd.DataFrame, cols: list, lgb_kw: dict | None = None) -> tuple[list, list]:
    """R246's blend, trained once: per seed a win classifier and a clipped, Huber expected-value regressor."""
    import lightgbm as lgb
    import r230models as MO
    A = tr[cols].to_numpy(float)
    y, r = (tr.net2 > 0).astype(float).to_numpy(), np.clip(tr.net2.to_numpy(), -EN.CLIP, EN.CLIP)
    clfs, regs = [], []
    for s in EN.SEEDS:
        kw = {**(lgb_kw or MO.LGB), "random_state": s}
        clfs.append(lgb.LGBMClassifier(**kw).fit(A, y).booster_)
        regs.append(lgb.LGBMRegressor(objective="huber", alpha=1000.0, **kw).fit(A, r).booster_)
    return clfs, regs


def raw(clfs: list, regs: list, A: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean win probability and mean expected value over the seeds."""
    return sum(c.predict(A) for c in clfs) / len(clfs), sum(g.predict(A) for g in regs) / len(regs)


def save(folder: Path, clfs: list, regs: list, cols: list, A_train: np.ndarray) -> dict:
    """Write the trees, then RELOAD them and take the training scores and the threshold from the reloaded trees, so the
    folder alone defines every later score."""
    import lightgbm as lgb
    folder.mkdir(parents=True, exist_ok=True)
    for i, (c, g) in enumerate(zip(clfs, regs)):
        c.save_model(str(folder / f"clf_{i}.txt"))
        g.save_model(str(folder / f"reg_{i}.txt"))
    n = len(clfs)
    c2 = [lgb.Booster(model_file=str(folder / f"clf_{i}.txt")) for i in range(n)]
    g2 = [lgb.Booster(model_file=str(folder / f"reg_{i}.txt")) for i in range(n)]
    pa, ea = raw(c2, g2, A_train)
    pa_s, ea_s = np.sort(pa), np.sort(ea)
    s_tr = (np.searchsorted(pa_s, pa, side="right") / len(pa_s) + np.searchsorted(ea_s, ea, side="right") / len(ea_s)) / 2
    thr = float(np.quantile(s_tr, EN.TOP))
    np.savez_compressed(folder / "train_scores.npz", pa=pa_s, ea=ea_s)
    json.dump(dict(cols=list(cols), thr=thr, top=EN.TOP, seeds=n, rows=int(len(pa))), open(folder / "meta.json", "w"), indent=1)
    return dict(thr=thr, s_tr=s_tr)


def load(folder: Path = FROZEN) -> dict:
    import lightgbm as lgb
    m = json.load(open(folder / "meta.json"))
    z = np.load(folder / "train_scores.npz")
    return dict(clfs=[lgb.Booster(model_file=str(folder / f"clf_{i}.txt")) for i in range(m["seeds"])],
                regs=[lgb.Booster(model_file=str(folder / f"reg_{i}.txt")) for i in range(m["seeds"])],
                pa=z["pa"], ea=z["ea"], cols=m["cols"], thr=m["thr"])


def score(fz: dict, A: np.ndarray) -> np.ndarray:
    """A proposal's score: where its two predictions fall among the frozen training predictions (0..1), averaged. Each
    row is scored on its own: no other row of the batch can change it."""
    if not len(A):
        return np.zeros(0)
    pb, eb = raw(fz["clfs"], fz["regs"], A)
    return (np.searchsorted(fz["pa"], pb, side="right") / len(fz["pa"]) + np.searchsorted(fz["ea"], eb, side="right") / len(fz["ea"])) / 2


def sha(folder: Path) -> dict:
    return {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.iterdir()) if f.is_file()}


# ------------------------------------------------------------------------------------------------ the rule
def pick(t: pd.DataFrame, thr: float) -> pd.DataFrame:
    """R248's picks: non-Donchian proposals in time order (best score first inside a minute), score >= thr, the index
    free (until the earlier trade's -15% / +30% / 30-minute exit row, as R248 walked it), at most 3 a day."""
    t = t[~t.strat.isin(DONCHIAN)].sort_values(["day", "dm", "score"], ascending=[True, True, False])
    return ST.agent(t, thr, max_day=MAX_DAY)


def event_problems(sessions: list, ev: pd.DataFrame | None = None) -> list:
    """The scheduled-event inputs must be entered before the sessions they touch: FOMC dates to past the last session,
    and the year's Union Budget day once a session is on or after 1 February (events.csv / events_extra.csv)."""
    if not sessions:
        return []
    if ev is None:
        import r230features as FE
        ev = FE.events()
    out, last = [], max(sessions)
    if last > max(ev[ev.kind == "fomc"].date):
        out.append(f"{last}: no FOMC date is entered after {max(ev[ev.kind == 'fomc'].date)} (events_extra.csv)")
    if last >= date(last.year, 2, 1) and last.year > 2026 and not any(d.year == last.year for d in ev[ev.kind == "budget"].date):
        out.append(f"{last}: {last.year}'s Union Budget day is not entered (research/brain/calendar_data/events.csv)")
    return out


def forward_days(rows: pd.DataFrame, freeze_day: int = FREEZE_DAY) -> np.ndarray:
    """The forward sessions in the lake, in order. Each one's expiry comes from r249cal (known that morning), so a
    session is final the day it is in the lake; a calendar problem stops the run before anything is written."""
    days = np.sort(rows[rows.day > freeze_day].day.unique()).astype(int)
    bad = FC.problems([date.fromordinal(int(d)) for d in days]) + event_problems([date.fromordinal(int(d)) for d in days])
    if bad:
        sys.exit("FORWARD RUN STOPPED, nothing written - fix r249cal / holidays_fwd.csv first:\n  " + "\n  ".join(bad[:10]))
    return days


def append_ledger(old: pd.DataFrame, new: pd.DataFrame, judged_to: int = 0) -> tuple[pd.DataFrame, int]:
    """First seen wins: a session already judged (day <= judged_to, the last session of the earlier run) is never
    rewritten, traded or not. Returns (ledger, number of judged sessions whose picks would now be different - a data
    revision, reported, not applied)."""
    if not judged_to:
        return new.reset_index(drop=True), 0
    changed = 0
    for d in sorted(set(old.day) | set(new.day[new.day <= judged_to])):
        a, b = old[old.day == d], new[new.day == d]
        changed += int(list(zip(a.und, a.strat, a.dm.astype(int), a.side)) != list(zip(b.und, b.strat, b.dm.astype(int), b.side)))
    return pd.concat([old, new[new.day > judged_to]], ignore_index=True), changed


def verdict(sessions: int, net1: float, net2: float, win: float | None) -> str:
    """FORWARD.md's lines, on the first 60 (then 120) sessions."""
    if sessions < 60:
        return "too early (reported only)"
    if net2 > 0 and win is not None and win >= WIN_BAR:
        return "holding"
    if net1 <= 0:
        return "failed"
    return "undecided: continue to 120 sessions" if sessions < 120 else "undecided at 120 sessions: not confirmed"


def summary(L: pd.DataFrame, days: np.ndarray) -> dict:
    """The review numbers for the sessions `days` (every session counts, also one with no trade)."""
    t = L[L.day.isin(days)]
    s2 = t.groupby("day").net2.sum().reindex(days, fill_value=0.0)
    return dict(sessions=int(len(days)), trades=int(len(t)), per_day=round(len(t) / max(len(days), 1), 2),
                win=round(float((t.net2 > 0).mean()), 4) if len(t) else None, net1=round(float(t.net1.sum())), net2=round(float(t.net2.sum())),
                max_dd=round(RB.max_drawdown(s2.to_numpy())) if len(days) else 0, worst_day=round(float(s2.min())) if len(days) else 0)


# ------------------------------------------------------------------------------------------------ commands
def cmd_freeze():
    if (FROZEN / "meta.json").exists():
        sys.exit("already frozen: " + str(FROZEN) + " (a second freeze would be a new study)")
    X, cols = EN.build()
    assert int(X.day.max()) <= FREEZE_DAY, "training data past 13 Nov 2026"
    clfs, regs = fit(X, cols)
    A = X[cols].to_numpy(float)
    pa0, ea0 = raw(clfs, regs, A)
    s = save(FROZEN, clfs, regs, cols, A)
    fz = load()
    pa1, ea1 = raw(fz["clfs"], fz["regs"], A)
    days = np.sort(X.day.unique())
    k = ((X.day >= days[-REF_SESSIONS]) & X.dte.notna()).to_numpy()    # rows whose expiry was already in the data: they cannot change
    ref = X[k][KEYS].assign(score=score(fz, A[k]))
    ref.to_parquet(FROZEN / "ref_scores.parquet")
    man = dict(study="R249", frozen_on="2026-12-10", trained_to=date.fromordinal(int(X.day.max())).isoformat(),
               trained_from=date.fromordinal(int(X.day.min())).isoformat(), proposals=int(len(X)), sessions=int(len(days)), inputs=len(cols),
               proposers=sorted(set(X.strat)), never_traded=list(DONCHIAN), seeds=list(EN.SEEDS), threshold=s["thr"], top=EN.TOP,
               exit=dict(target=TGT, stop=STOP, minutes=HOLD_MIN, max_a_day=MAX_DAY, lots=1, strike="1-ITM"),
               reload_max_diff=dict(p=float(np.abs(pa0 - pa1).max()), ev=float(np.abs(ea0 - ea1).max())),
               in_sample_share_over_threshold=round(float((s["s_tr"] >= s["thr"]).mean()), 4), drive=DRIVE, sha256=sha(FROZEN))
    json.dump(man, open(RES / "frozen_manifest.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in man.items() if k != "sha256"}, indent=1))


def cmd_upload():
    subprocess.run([str(Path("~/.local/bin/rclone").expanduser()), "copy", str(FROZEN), DRIVE], check=True)
    out = subprocess.run([str(Path("~/.local/bin/rclone").expanduser()), "sha256sum", DRIVE], check=False, capture_output=True, text=True).stdout
    print(out or "uploaded (Drive gave no sha256 listing)")


def cmd_check():
    man = json.load(open(RES / "frozen_manifest.json"))
    now = sha(FROZEN)
    bad = [k for k, v in man["sha256"].items() if now.get(k) != v]
    print("files:", "all match the manifest" if not bad else f"MISMATCH {bad}")
    fz = load()
    X, cols = EN.build()
    assert cols == fz["cols"], "the inputs' names or order changed"
    ref = pd.read_parquet(FROZEN / "ref_scores.parquet")
    m = ref.merge(X[KEYS].assign(now=score(fz, X[cols].to_numpy(float))), on=KEYS, how="left")
    d = np.abs(m.score - m.now)
    print(f"reference rows: {len(m)}, missing now: {int(m.now.isna().sum())}, largest score change: {float(d.max()):.2e}")
    if bad or m.now.isna().any() or d.max() > 1e-9:
        sys.exit("CHECK FAILED: the frozen model or the pipeline under it is not what was frozen")


def _trade(P: pd.DataFrame, paths, exp) -> pd.DataFrame:
    """P with the small-target exit's nets at 1x and 2x (rows that cannot fill are dropped)."""
    att = ST.attach({("f", 0): P}, paths, exp)[("f", 0)]
    P = P.assign(net1=ST.reprice(P, att, STOP, TGT, HOLD_MIN, SIM.SLIP["1x"]), net2=ST.reprice(P, att, STOP, TGT, HOLD_MIN, SIM.SLIP["2x"]))
    return P[np.isfinite(P.net2)]


def _ledger_rows(P: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(dict(date=[date.fromordinal(int(d)).isoformat() for d in P.day],
                             time=[f"{(555 + int(m) + 1) // 60:02d}:{(555 + int(m) + 1) % 60:02d}" for m in P.dm], und=P.und.to_numpy(),
                             strat=P.strat.to_numpy(), side=np.where(P.side > 0, "CE", "PE"), score=P.score.round(4).to_numpy(),
                             net1=P.net1.round(1).to_numpy(), net2=P.net2.round(1).to_numpy(), day=P.day.astype(int).to_numpy(),
                             dm=P.dm.astype(int).to_numpy()), columns=LEDGER_COLS)


def _twins(L: pd.DataFrame, pool: pd.DataFrame, seed: int = 249) -> dict:
    """The same exit on random proposals of the same days (as many a day as the AI took)."""
    if not len(L):
        return {}
    rng = np.random.default_rng(seed)
    by = {d: g.net2.to_numpy() for d, g in pool.groupby("day")}
    tw = np.zeros(1000)
    for d, k in L.groupby("day").size().items():
        if d not in by:
            continue
        tw += by[d][rng.integers(0, len(by[d]), size=(1000, k))].sum(1)
    real = float(L.net2.sum())
    return dict(real=round(real), median=round(float(np.median(tw))), p95=round(float(np.percentile(tw, 95))), p=round(RB.twin_p(real, tw), 4))


def cmd_replay(n: int):
    """Mechanics only: the frozen model scored these sessions' proposals in training, so the money below is NOT evidence."""
    fz = load()
    X, cols = EN.build()
    days = np.sort(X.day.unique())[-n:]
    t = X[X.day.isin(days)].assign(score=score(fz, X[X.day.isin(days)][cols].to_numpy(float)))
    P = _trade(pick(t, fz["thr"]), AG.Paths(), ME.expiry_map())
    print("IN-SAMPLE MECHANICS CHECK (not evidence):", summary(_ledger_rows(P), days))
    print(_ledger_rows(P).drop(columns=["day", "dm"]).tail(10).to_string(index=False))


def cmd_calcheck():
    """Does r249cal count days-to-expiry as the studies' data did? On history, with the lake's closed weekdays as the
    holiday list. The weekly / last-Tuesday rules hold from Oct 2025; from 29 Jul 2026 the data's own reading is unreliable."""
    r = pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day", "dte"]).groupby(["und", "day"]).dte.first().reset_index()
    hol = _lake_holidays()
    out = {}
    for nm, lo, hi in (("2025-10-01..2026-07-28", date(2025, 10, 1), date(2026, 7, 28)), ("2026-07-29..2026-11-13", date(2026, 7, 29), date(2026, 11, 13))):
        out[nm] = {}
        for u, g in r.groupby("und"):
            n = same = none = 0
            for d, v in zip(g.day, g.dte):
                dd = date.fromordinal(int(d))
                if lo <= dd <= hi and dd.weekday() < 5:
                    n += 1
                    none += int(v != v)
                    same += int(v == v and FC.dte(u, dd, hol) == v)
            out[nm][u] = dict(sessions=n, same=same, data_had_none=none, different=n - same - none)
    json.dump(out, open(RES / "forward_calendar_check.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


def _lake_holidays() -> set:
    """The lake's closed weekdays to 13 Nov 2026 (history's holiday list) plus the file's."""
    sess = {date.fromordinal(int(x)) for x in np.load(DA.GRID / "NIFTY.npz")["days"]}
    hol, x = FC.holidays(), date(2025, 9, 1)
    while x <= date.fromordinal(FREEZE_DAY):
        if x.weekday() < 5 and x not in sess:
            hol.add(x)
        x += timedelta(days=1)
    return hol


def cmd_expcheck():
    """How much did the unreliable expiry reading of 29 Jul - 13 Nov 2026 matter to R248's 2026 walk-forward year? The
    2026 model (trained to 2025, as R246) scores that year twice: with the inputs as they were, and with days-to-expiry
    and the expiry-day flag from the calendar (the gamma inputs, which also use days-to-expiry, are NOT recomputed; R52
    is dropped on a true expiry day; the square-off is 15:05 on one). Descriptive: one check, reported whatever it says."""
    X, cols = EN.build()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    tr, _ = ME.train_split(X, 2026, days_all)
    te = X[X.year == 2026].copy()
    clfs, regs = fit(tr, cols)
    pa, ea = raw(clfs, regs, tr[cols].to_numpy(float))
    fz = dict(clfs=clfs, regs=regs, pa=np.sort(pa), ea=np.sort(ea))
    thr = float(np.quantile(score(fz, tr[cols].to_numpy(float)), EN.TOP))
    hol, lo = _lake_holidays(), date(2026, 7, 29).toordinal()
    fix = te.copy()
    k = (fix.day >= lo).to_numpy() & np.array([date.fromordinal(int(d)).weekday() < 5 for d in fix.day])
    new = {(u, int(d)): FC.dte(u, date.fromordinal(int(d)), hol) for u, d in set(zip(fix.und[k], fix.day[k]))}
    fix.loc[k, "dte"] = [float(new[(u, int(d))]) for u, d in zip(fix.und[k], fix.day[k])]
    fix.loc[k, "is_expiry"] = (fix.loc[k, "dte"] == 0).astype(float)
    fix = fix[~((fix.strat == "R52") & (fix.is_expiry == 1) & k)]
    paths, exp = AG.Paths(), ME.expiry_map()
    exp2 = {**exp, **{key: int(v == 0) for key, v in new.items()}}
    out = dict(threshold=thr, rows_changed=int(((te.dte.to_numpy()[k] != fix.reindex(te.index).dte.to_numpy()[k])).sum()), rows_in_period=int(k.sum()))
    P = {}
    for nm, t, e in (("as_tested", te, exp), ("expiry_from_calendar", fix, exp2)):
        P[nm] = _trade(pick(t.assign(score=score(fz, t[cols].to_numpy(float))), thr), paths, e)
        for lab, sub in (("2026", P[nm]), ("29 Jul - 13 Nov 2026", P[nm][P[nm].day >= lo]), ("1 Jan - 28 Jul 2026", P[nm][P[nm].day < lo])):
            out.setdefault(lab, {})[nm] = dict(trades=int(len(sub)), win=round(float((sub.net2 > 0).mean()), 4) if len(sub) else None,
                                               net1=round(float(sub.net1.sum())), net2=round(float(sub.net2.sum())))
    a, b = P["as_tested"], P["expiry_from_calendar"]
    ka, kb = set(zip(a.und, a.day, a.dm, a.strat)), set(zip(b.und, b.day, b.dm, b.strat))
    out["picks"] = dict(as_tested=len(ka), calendar=len(kb), same=len(ka & kb))
    json.dump(out, open(RES / "forward_expiry_check.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


def cmd_sync():
    lake = DA.LAKE
    lake.mkdir(parents=True, exist_ok=True)
    rc = str(Path("~/.local/bin/rclone").expanduser())
    idx = "{" + ",".join(DA.UNDS + ("INDIAVIX",)) + "}"
    subprocess.run([rc, "copy", "gdrive:IraAlgo-data-lake/index_1m", str(lake), "--include", f"index_1m_{idx}_20*.parquet"], check=True)
    subprocess.run([rc, "copy", "gdrive:IraAlgo-data-lake/options_rolling_1m", str(lake), "--include", "opt_" + "{" + ",".join(DA.UNDS) + "}" + "_{WEEK,MONTH}_20*.parquet"], check=True)
    subprocess.run([rc, "copy", "gdrive:IraAlgo-data-lake/participants", str(lake / "participants")], check=True)
    cmd_participants()
    print(len(list(lake.glob("*.parquet"))), "lake files in", lake)


def cmd_participants(frm: date = date(2026, 10, 14)):
    """NSE's public participant-wise OI files (one per session, as on its close) that the lake does not hold, from frm
    to today, into participants/oi/oi_<year>_fill.zip. The Drive lake's own zips end 13 Oct 2026."""
    import io
    import time
    import urllib.request
    import zipfile
    folder = DA.LAKE / "participants" / "oi"
    folder.mkdir(parents=True, exist_ok=True)
    have = {n for z in folder.glob("oi_20*.zip") for n in zipfile.ZipFile(z).namelist()}
    d, got, hol = frm, 0, FC.holidays()
    while d <= date.today():
        name = f"fao_participant_oi_{d:%d%m%Y}.csv"
        if d.weekday() < 5 and d not in hol and name not in have:
            try:
                req = urllib.request.Request(f"https://archives.nseindia.com/content/nsccl/{name}", headers={"User-Agent": "Mozilla/5.0"})
                body = urllib.request.urlopen(req, timeout=30).read()
                if b"Client Type" in body:
                    with zipfile.ZipFile(folder / f"oi_{d.year}_fill.zip", "a", zipfile.ZIP_DEFLATED) as zf:
                        zf.writestr(name, body)
                    got += 1
            except Exception as e:                       # a holiday or a file not out yet: that day has no participant row
                print(" ", name, "not fetched:", str(e)[:60])
            time.sleep(0.3)
        d += timedelta(days=1)
    print(got, "participant files added")


def cmd_restore():
    """A new machine: the frozen model back from Drive, then checked against the manifest's hashes."""
    FROZEN.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(Path("~/.local/bin/rclone").expanduser()), "copy", DRIVE, str(FROZEN)], check=True)
    man, now = json.load(open(RES / "frozen_manifest.json")), sha(FROZEN)
    bad = [k for k, v in man["sha256"].items() if now.get(k) != v]
    sys.exit(f"RESTORE FAILED: {bad} do not match the manifest") if bad else print("frozen model restored; every file matches the manifest")


def cmd_rebuild():
    """Every cache the selector reads, from the lake, in the order the studies built them."""
    import r230features as FE
    import r234flow as FL
    import r236ind as IN
    import r237lib as LB
    import r242arms as AR
    import r245gex as GX
    DA.build()
    FE.build()
    FL.build()
    ME.cmd_pool()
    IN.cmd_build()
    LB.cmd_build()
    GX.cmd_build()
    paths, exp = AG.Paths(), ME.expiry_map()
    s = AR.r52_signals(paths.G, years=tuple(range(2021, date.today().year + 2)))
    s = s[[exp.get((u, int(d)), 0) != 1 for u, d in zip(s.und, s.day)]]          # R52 never on its index's expiry day
    p = pd.DataFrame(dict(strat="R52", und=s.und, day=s.day.astype(int), b=0, side=np.where(s.side == "C", 1, -1), dm=4, e=5, year=s.year))
    ME.price_pool(ME.tradable(p.sort_values(["day", "und"]), paths), paths, exp).to_parquet(DA.C / "r52_pool.parquet")


def cmd_run():
    cmd_check()                                             # the rebuilt pipeline must still give the frozen reference scores
    fz = load()
    X, cols = EN.build()
    days = forward_days(pd.read_parquet(DA.C / "rows.parquet", columns=["und", "day"]))
    out = dict(study="R249", sessions=int(len(days)),
               first=date.fromordinal(int(days[0])).isoformat() if len(days) else None, last=date.fromordinal(int(days[-1])).isoformat() if len(days) else None)
    if not len(days):
        print("no forward session in the lake yet:", out)
        json.dump(out, open(RES / "forward.json", "w"), indent=1)
        return
    t = X[X.day.isin(days)]
    t = t.assign(score=score(fz, t[cols].to_numpy(float)))
    paths, exp = AG.Paths(), ME.expiry_map()
    new = _ledger_rows(_trade(pick(t, fz["thr"]), paths, exp))
    old = pd.read_csv(LEDGER) if LEDGER.exists() else pd.DataFrame(columns=LEDGER_COLS)
    prev = json.load(open(RES / "forward.json")) if (RES / "forward.json").exists() else {}
    L, changed = append_ledger(old, new, date.fromisoformat(prev["last"]).toordinal() if prev.get("last") else 0)
    L.to_csv(LEDGER, index=False)
    out["old_sessions_whose_picks_changed"] = changed
    out["all"] = summary(L, days)
    pool = _trade(t[~t.strat.isin(DONCHIAN)].drop_duplicates(["und", "day", "dm", "side"]), paths, exp)
    out["all"]["twins"] = _twins(L, pool)
    for n in REVIEWS:
        if len(days) >= n:
            r = summary(L, days[:n])
            r["verdict"] = verdict(n, r["net1"], r["net2"], r["win"])
            out[f"first_{n}_sessions"] = r
    json.dump(out, open(RES / "forward.json", "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "replay":
        cmd_replay(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    else:
        {"freeze": cmd_freeze, "upload": cmd_upload, "check": cmd_check, "calcheck": cmd_calcheck, "expcheck": cmd_expcheck, "sync": cmd_sync, "participants": cmd_participants, "restore": cmd_restore, "rebuild": cmd_rebuild, "run": cmd_run}[c]()
