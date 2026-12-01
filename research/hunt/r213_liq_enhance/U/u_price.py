"""R213 family U rule pricer (PREREG_U.md): price one FROZEN rule on Liquidity 15+5's baseline of a window (the app's walked
trades), at 1x and the primary 2x (fills and levels at SLIP2), and log the read. Family C calls `price_rule(spec)` for its
own frozen leads (see summary.md).

A spec (dict, JSON-able):
    id      a unique name (the read ledger key: a rule id is read on the unseen years once)
    exit    "app"                          the app's exit (R186 engine, Liquidity's own exits + V4 / V5 breakeven, LBE)
            {"recipe_id": "<R209 E id>"}   a recipe from research/hunt/r209_r51_enhance/E/recipes.json (money 1 only)
            {"recipe": {...}}              an r209esim shape dict (money must be 1 = the trade's own 1-ITM contract)
            A recipe REPLACES every Liquidity exit (index exits and breakeven included); square-off = the arm's own row.
    keep    None (every walked trade), or
            {"column": c, "op": "<" | "<=" | ">" | ">=", "thr": x, "nan": "take" | "skip"} on a column (trades.parquet
              for a trade gate; the candidates table - und, day, book, er, side, strike, wick, itm_fallback - for a
              re-walk gate), or
            {"file": "<parquet>", "column": "keep"}: a family's own frozen decision per row, keyed by und, day, er_sig,
              side (trade gate) or und, day, er, side, book (re-walk gate); a row absent from the file is taken.
    rewalk  False (default): a gated-out trade is removed, its place is not re-filled (an R51 / R72 live copy's skip).
            True: the gate acts on the CANDIDATES before the walk, so the book is free for a later signal (Liquidity's own
              live skip: it has no paper twin while live). The walk runs on the 1x prices; each taken trade's 2x net is
              its own candidate's SLIP2 price (R212's convention). Only with exit "app".

    from u_price import price_rule
    r = price_rule({"id": "C-x", "exit": "app", "keep": {"column": "wick", "op": "<", "thr": 0.35}, "rewalk": True})
    r["trades"]   # the rule's trades (und, day, net1, net2, why1, ...), 1 lot

    python3 research/hunt/r213_liq_enhance/U/u_price.py lockparity   # the child engine vs R209 C's own nets (R51 paths)

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import u_env as UE  # noqa: E402  (no heavy imports)

R209E = HUNT / "r209_r51_enhance" / "E"
RESULTS = HERE / "results"
READS = RESULTS / "reads.json"
SLIP2 = (1.001, 0.999, 0.998)
OPS = {"<": np.less, "<=": np.less_equal, ">": np.greater, ">=": np.greater_equal}
TKEY = ["und", "day", "er_sig", "side"]
CKEY = ["und", "day", "er", "side", "book"]


# ------------------------------------------------------------------------------------------------ pure parts
def gate_keep(values, op: str, thr: float, nan: str = "take") -> np.ndarray:
    v = np.asarray(values, float)
    with np.errstate(invalid="ignore"):
        k = OPS[op](v, thr)
    return np.where(np.isnan(v), nan == "take", k)


def spec_hash(spec: dict) -> str:
    s = {k: v for k, v in spec.items() if k != "note"}
    return hashlib.sha1(json.dumps(s, sort_keys=True, default=str).encode()).hexdigest()[:12]


def resolve_shape(exit_spec) -> dict | None:
    if exit_spec == "app":
        return None
    if "recipe_id" in exit_spec:
        rec = json.loads((R209E / "recipes.json").read_text())[exit_spec["recipe_id"]]["recipe"]
    else:
        rec = dict(exit_spec["recipe"])
    if rec.get("money", 1) != 1:
        raise ValueError("only the trade's own 1-ITM path is cached (money must be 1)")
    return dict(rec, money=0)                          # the cached path IS the 1-ITM: index 0 of a one-strike stack


def keep_mask(frame: pd.DataFrame, k: dict | None, key: list) -> np.ndarray:
    if not k:
        return np.ones(len(frame), bool)
    if "file" in k:
        kf = pd.read_parquet(k["file"])
        kf["day"] = pd.to_datetime(kf.day).dt.date
        col = k.get("column", "keep")
        j = frame[key].merge(kf[key + [col]].drop_duplicates(key), on=key, how="left")
        return j[col].fillna(True).astype(bool).values
    col = frame[k["column"]].values if k["column"] in frame else np.full(len(frame), np.nan)
    return gate_keep(col, k["op"], float(k["thr"]), k.get("nan", "take"))


def filter_units(units: list, pr1: list, pr2: list, keep_gj: set) -> tuple:
    """Units / priced rows with only the candidates whose (g, j) is in keep_gj (candidate pricing is independent)."""
    u2, a, b = [], [], []
    for g, (key, cands, res, how) in enumerate(units):
        js = [j for j in range(len(cands)) if (g, j) in keep_gj]
        if not js:
            continue
        u2.append((key, [cands[j] for j in js], res, how))
        a.append([pr1[g][j] for j in js])
        b.append([pr2[g][j] for j in js])
    return u2, a, b


def ledger_check(spec: dict, window: str):
    """The unseen years are read once per rule id: a second read of the same id is refused (any spec)."""
    if window != "unseen":
        return
    led = json.loads(READS.read_text()) if READS.exists() else {}
    if spec["id"] in led:
        raise PermissionError(f"rule {spec['id']} was already read on the unseen years at {led[spec['id']]['at']}")


def ledger_write(spec: dict, window: str, summary: dict):
    if window != "unseen":
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    led = json.loads(READS.read_text()) if READS.exists() else {}
    led[spec["id"]] = dict(at=datetime.now(timezone.utc).isoformat(), hash=spec_hash(spec), spec=spec, **summary)
    READS.write_text(json.dumps(led, indent=1, default=str))


# ------------------------------------------------------------------------------------------------ data
def trades(window: str = "unseen") -> pd.DataFrame:
    df = pd.read_parquet(UE.UC / window / "trades.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    return df


def paths(window: str = "unseen") -> np.ndarray:
    return np.load(UE.UC / window / "paths.npz")["P"].astype(np.float64)


def cands(window: str = "unseen") -> dict:
    return pickle.loads((UE.UC / window / "cands.pkl").read_bytes())


_WALK: dict = {}


def walker(window: str):
    """S6.walk('LIQ', units, priced) with the window's module settings (no store is loaded by the walk itself)."""
    if window not in _WALK:
        if _WALK:
            raise RuntimeError("one window per process")
        UE.setup(window)
        import r186study as Z
        Z.R7.mods()
        _WALK[window] = Z.S6.walk
    return _WALK[window]


def walk_frame(window: str, units: list, pr1: list, pr2: list) -> pd.DataFrame:
    lo, hi = UE.WINDOWS[window][3:]
    for g, row in enumerate(pr1):
        for j, r in enumerate(row):
            if r is not None:
                r["_gj2"] = (g, j)
    tr = [t for t in walker(window)("LIQ", units, pr1) if lo <= t["day"] <= hi]
    rows = []
    for t in tr:
        g, j = t["_gj2"]
        t2 = pr2[g][j]
        rows.append(dict(und=t["und"], day=t["day"], book=int(t["book"]), side=t["side"], er_sig=int(t["er_sig"]),
                         er=int(t["er"]), strike=float(t["strike"]), net1=float(t["net"]),
                         net2=float(t2["net"]) if t2 is not None else np.nan, why1=str(t.get("why"))))
    return pd.DataFrame(rows, columns=["und", "day", "book", "side", "er_sig", "er", "strike", "net1", "net2", "why1"])


# ------------------------------------------------------------------------------------------------ the lock child
def _child(cost: str, window: str, shape_json: str, out: str):
    """Runs in its own process: R209 E's Pricer on the window's 1-ITM paths (or R209 E's R51 paths for 'r209')."""
    assert "numba" not in sys.modules
    os.environ["NUMBA_CACHE_DIR"] = str(UE.UC / ("numba_slip2" if cost == "slip2" else "numba_std"))
    for p in (R209E, HUNT / "r207_r52_winrate65", HUNT / "r206_r52_enhance"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r206cfg  # noqa: F401
    import r206sim as S6
    if cost == "slip2":
        S6.FB, S6.FS, S6.FST = SLIP2
    else:
        assert (S6.FB, S6.FS, S6.FST) == (1.0005, 0.9995, 0.999)
    import r207sim as S7
    assert (S7.FB, S7.FS, S7.FST) == (S6.FB, S6.FS, S6.FST)
    import r209esim as S
    shape = json.loads(shape_json)
    tk = 2.0 if cost == "slip2" else 1.0
    if window == "r209":
        z = np.load(Path("~/.cache/iraalgo/r209/E/r51_paths.npz").expanduser())
        g = pd.read_parquet(Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser())
        pr = S.Pricer(z["P"][:, 1:2].astype(np.float64), z["er"], z["sq"], z["qty"], z["dn"], g.und.isin(["SENSEX"]).values)
    else:
        df = pd.read_parquet(UE.UC / window / "trades.parquet")
        P = paths(window)
        pr = S.Pricer(P[:, None], df.er.values, df.sq.values, df.qty.values, df.dn.values, df.und.isin(["SENSEX"]).values)
    r = pr.price(shape, tk)
    np.savez_compressed(out, net=r["net"], xr=r["xr"], why=r["why"], fb_fs_fst=np.array([S7.FB, S7.FS, S7.FST]))


def lock_nets(shape: dict, window: str) -> dict:
    """{'1x': nets, '2x': nets, 'why1': ...} from the two child processes."""
    sj = json.dumps(shape, sort_keys=True)
    h = hashlib.sha1((sj + window).encode()).hexdigest()[:12]
    res = {}
    for cost, lab in (("std", "1x"), ("slip2", "2x")):
        out = UE.UC / window / f"lock_{h}_{cost}.npz" if window != "r209" else UE.UC / f"lockpar_{h}_{cost}.npz"
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "_child", cost, window, sj, str(out)], check=True)
        z = np.load(out)
        res[lab] = z["net"]
        res["why" + lab[0]] = z["why"]
        res["xr" + lab[0]] = z["xr"]
    return res


def cmd_lockparity() -> dict:
    """The child engine on R209 E's cached R51 paths must give R209 C's own nets of U-a's recipe (1x and 2x)."""
    out = {}
    for vid in ("E3|lock 1000/500 tgt none stop 30% time 45|1ITM",):
        r = lock_nets(resolve_shape({"recipe_id": vid}), "r209")
        for lab, f, k in (("1x", "enets_std.npz", "n1"), ("2x", "enets_slip2.npz", "ns2")):
            c = np.load(Path(f"~/.cache/iraalgo/r209/C/{f}").expanduser())
            ref = c[k][list(c["vids"]).index(vid)]
            d = np.abs(r[lab] - ref)
            out[f"{vid} {lab}"] = dict(trades=int(len(ref)), within_1=int(np.nansum(d < 1)),
                                       max_abs=float(np.nanmax(d)), nan_equal=bool((np.isnan(r[lab]) == np.isnan(ref)).all()),
                                       sum_mine=round(float(np.nansum(r[lab]))), sum_r209=round(float(np.nansum(ref))))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "lock_parity.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return out


# ------------------------------------------------------------------------------------------------ the one entry point
def price_rule(spec: dict, window: str = "unseen") -> dict:
    """Price one frozen rule on the window. Returns dict(spec, trades = the rule's trades frame (net1, net2 at 1 lot;
    net NaN = no fill under the rule's exit), keep = mask on the baseline trades (None for a re-walk), n_dropped =
    candidates or trades the gate removed). Logs the read (unseen: once per id)."""
    if window == "unseen" and not (RESULTS / "UNSEEN_READ").exists():
        raise PermissionError("results/UNSEEN_READ is missing")
    ledger_check(spec, window)
    if spec.get("rewalk"):
        if spec["exit"] != "app":
            raise ValueError("a re-walk gate is priced with the app's exit only (paths exist for walked trades only)")
        cz = cands(window)
        cf = pd.DataFrame(cz["cands"])
        cf["day"] = pd.to_datetime(cf.day).dt.date
        km = keep_mask(cf, spec.get("keep"), CKEY)
        u2, a, b = filter_units(cz["units"], cz["pr1"], cz["pr2"], set(zip(cf.g[km], cf.j[km])))
        out = walk_frame(window, u2, a, b)
        keep, dropped = None, int((~km).sum())
    else:
        df = trades(window)
        keep = keep_mask(df, spec.get("keep"), TKEY)
        shape = resolve_shape(spec["exit"])
        if shape is None:
            net1, net2, why1 = df.net1.values.astype(float), df.net2.values.astype(float), df.why.values
        else:
            r = lock_nets(shape, window)
            net1, net2, why1 = r["1x"], r["2x"], r["why1"]
        out = df.assign(net1=net1, net2=net2, why1=why1)[keep].reset_index(drop=True)
        dropped = int((~keep).sum())
    summ = dict(trades=int(len(out)), dropped=dropped, net2=round(float(np.nansum(out.net2))))
    ledger_write(spec, window, summ)
    return dict(spec=spec, trades=out, keep=keep, n_dropped=dropped)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["_child"]:
        _child(*a[1:5])
    elif a[:1] == ["lockparity"]:
        cmd_lockparity()
    else:
        sys.exit(__doc__)
