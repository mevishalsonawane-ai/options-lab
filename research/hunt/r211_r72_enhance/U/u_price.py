"""R211 family U rule pricer (PREREG_U.md): price one FROZEN rule on the baseline's walked R72 trades of a window, at 1x and
the primary 2x, and log the read. Other families call `price_rule(spec)` for their own frozen leads (see summary.md).

A spec (dict, JSON-able):
    id     a unique name (the read ledger key: a rule id is read on the unseen years once)
    exit   "app"                         the app's exit (the baseline's own nets: R186 XL + V4 BE10 + V5 L500)
           {"recipe_id": "<R209 E id>"}  a recipe from research/hunt/r209_r51_enhance/E/recipes.json (1-ITM only)
           {"recipe": {...}}             an r209esim shape dict (keys of r209esim.SHAPE; money must be 1 = the trade's
                                         own 1-ITM contract, the only path cached)
    keep   None (every walked trade), or
           {"column": c, "op": "<" | "<=" | ">" | ">=", "thr": x, "nan": "take" | "skip"}  on a trade column (trades.parquet
             columns, e.g. wick, brk, score, plus R199's causal features f_* joined by (und, day, er_sig, side); a column
             missing for a row is NaN), or
           {"file": "<parquet>", "column": "keep"}  a family's own frozen decision per trade (columns und, day, er_sig, side
             and the boolean column); a trade absent from the file is taken.
    A gated-out trade is removed from the record; its place is not re-filled (no re-walk: R209 / R210's convention, and
    the app's live-skip behaviour where the paper trade keeps its place).

    from u_price import price_rule
    r = price_rule({"id": "X", "exit": "app", "keep": {"column": "wick", "op": "<", "thr": 0.35, "nan": "take"}})
    r["keep"], r["net1"], r["net2"]   # aligned with trades.parquet (NaN = no fill under the rule's exit)

Exits with a recipe run R209 E's Pricer (R207's simulate, Amendment C) in two child processes: 1x with r206sim's own
constants and tk = 1; 2x with FB / FS / FST = SLIP2 set before numba compiles (own cache dir), tk = 2 (R209 C's method).

    python3 research/hunt/r211_r72_enhance/U/u_price.py lockparity   # the child engine vs R209 C's own nets (R51 paths)

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone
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
R199_DS = Path("~/.cache/iraalgo/r199/r72_dataset.parquet").expanduser()
OPS = {"<": np.less, "<=": np.less_equal, ">": np.greater, ">=": np.greater_equal}
KEY = ["und", "day", "er_sig", "side"]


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


def ledger_check(spec: dict, window: str, force_seen: bool = False):
    """The unseen years are read once per rule id: a second read of the same id is refused (any spec)."""
    if window != "unseen":
        return
    led = json.loads(READS.read_text()) if READS.exists() else {}
    if spec["id"] in led and not force_seen:
        raise PermissionError(f"rule {spec['id']} was already read on the unseen years at {led[spec['id']]['at']}")


def ledger_write(spec: dict, window: str, summary: dict):
    if window != "unseen":
        return
    RESULTS.mkdir(parents=True, exist_ok=True)
    led = json.loads(READS.read_text()) if READS.exists() else {}
    led[spec["id"]] = dict(at=datetime.now(timezone.utc).isoformat(), hash=spec_hash(spec), spec=spec, **summary)
    READS.write_text(json.dumps(led, indent=1, default=str))


# ------------------------------------------------------------------------------------------------ data
def trades(window: str = "unseen", join_r199: bool = True) -> pd.DataFrame:
    df = pd.read_parquet(UE.UC / window / "trades.parquet")
    df["day"] = pd.to_datetime(df.day).dt.date
    if join_r199 and R199_DS.exists():
        ds = pd.read_parquet(R199_DS)
        ds["day"] = pd.to_datetime(ds.day).dt.date
        fcols = [c for c in ds.columns if c.startswith("f_")]
        ds = ds.rename(columns={"er": "er_sig"})[KEY + fcols].drop_duplicates(KEY)
        df = df.merge(ds, on=KEY, how="left")
    return df


def paths(window: str = "unseen") -> np.ndarray:
    return np.load(UE.UC / window / "paths.npz")["P"].astype(np.float64)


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
    """PREREG_U: the child engine on R209 E's cached R51 paths must give R209 C's own nets of U-a / U-b's recipes."""
    out = {}
    for vid in ("E3|lock 1000/500 tgt none stop 30% time 45|1ITM", "E3|lock 1000/500 tgt none stop 30% time 90|1ITM"):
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
    """Price one frozen rule on the window's walked trades. Returns dict(spec, keep, net1, net2, why1, days, trades) with
    arrays aligned to trades.parquet. Logs the read (unseen: once per id)."""
    if window == "unseen" and not (RESULTS / "UNSEEN_READ").exists():
        raise PermissionError("results/UNSEEN_READ is missing")
    ledger_check(spec, window)
    df = trades(window)
    keep = np.ones(len(df), bool)
    k = spec.get("keep")
    if k:
        if "file" in k:
            kf = pd.read_parquet(k["file"])
            kf["day"] = pd.to_datetime(kf.day).dt.date
            j = df[KEY].merge(kf[KEY + [k.get("column", "keep")]], on=KEY, how="left")
            keep = j[k.get("column", "keep")].fillna(True).astype(bool).values
        else:
            col = df[k["column"]].values if k["column"] in df else np.full(len(df), np.nan)
            keep = gate_keep(col, k["op"], float(k["thr"]), k.get("nan", "take"))
    shape = resolve_shape(spec["exit"])
    if shape is None:
        net1, net2, why1 = df.net1.values.astype(float), df.net2.values.astype(float), df.why.values
    else:
        r = lock_nets(shape, window)
        net1, net2, why1 = r["1x"], r["2x"], r["why1"]
    summ = dict(kept=int(keep.sum()), of=int(len(df)), net2=round(float(np.nansum(net2[keep]))))
    ledger_write(spec, window, summ)
    return dict(spec=spec, keep=keep, net1=net1, net2=net2, why1=why1, days=list(df.day), trades=df)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["_child"]:
        _child(*a[1:5])
    elif a[:1] == ["lockparity"]:
        cmd_lockparity()
    else:
        sys.exit(__doc__)
