"""R213 family C, the unseen reads (../PREREG_C.md section 7): the top 3 C combinations, frozen at 1 lot and not re-walked,
priced on unseen 2 Aug 2021 - 19 Nov 2024 with family U's `price_rule(spec)` (U/u_price.py; read once per id, U's ledger).

Which rows (fixed in PREREG_C section 5 / 7 before any C number): the best original-goal C row (by checks passed, then net
per lot), the best Goal-65 C row (by its checks, then net per lot; none: the highest-win C row with net > 0 in every
block) and the C goal row with the lowest joint q; each replaced by the next C row of its kind that U can express (exit =
the app's or a 1-ITM shape; U caches the 1-ITM path only). A re-walked row is read as its `-nr` twin.
What is frozen: the T3 block's exit; each gate at its T3 training threshold, applied through a keep file built from R199's
signal table for 2021 - 24 (the same columns G read; missing = taken); L_skip_lr_r15_app with T3's model (trained on the
app's trades from Nov 2024 only) and T3's cut, applied to R199's 2021 - 24 rows (unscored = taken). Dropped and stated:
L_keep30_ens_own_raw and R200's lr_c001 (trained on raw rows from 2021, so these years are not unseen for them) and the
sizing (U prices 1 lot).

    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213cunseen.py pick      # -> C/frozen_rules.json
    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213cunseen.py dry       # the same specs on U's seen parity window
    OMP_NUM_THREADS=1 python3 research/hunt/r213_liq_enhance/C/r213cunseen.py read      # the one unseen read -> C/unseen.json

Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(STUDY / "U"))
import r213cfam as C  # noqa: E402

CACHE = C.CACHE
FROZEN = HERE / "frozen_rules.json"
UNSEEN = HERE / "unseen.json"
R209_KEYS = ("money", "stop_f", "tgt_rs", "steps", "rs_arm", "rs_step", "tr_arm", "tr_gap", "tmax", "be_rs")


def to_r209(g: dict) -> dict:
    """An r213esim shape as r209esim's (U's child engine): the same knobs; index exits off and no 'need' / % target."""
    assert int(g.get("ix", 0)) == 0 and float(g.get("need", -1)) < 0 and float(g.get("tgt_f", -1)) < 0, g
    return {k: g[k] for k in R209_KEYS}


def parse(rid: str) -> tuple:
    parts = rid[2:].rsplit("-", 1)[0].split("-")
    ek, gk, sk, zk = (None if x in ("app", "nogate", "noskip", "1lot") else x for x in parts)
    return ek, gk, sk, zk


def exit_t3(ek):
    if ek is None:
        return None
    if ek == "EWF":
        return json.loads((CACHE / "wf_shapes.json").read_text())["T3"][0]
    return C.EXITS[ek]


def expressible(rid: str, E) -> bool:
    ek, gk, sk, zk = parse(rid)
    v = exit_t3(ek)
    return v is None or (int(E.shape[v]["money"]) == 1 and int(E.shape[v]["ix"]) == 0)


def cmd_pick():
    reg = pd.read_csv(HERE / "registry.csv", low_memory=False)
    tb = lambda s: s.astype(str).str.lower().eq("true")  # noqa: E731
    P = reg[reg.kind == "fixed"].copy()
    for c in ("goal", "g65", "neighbours_ok", "g65_neighbours_ok", "dd_ok", "pos_all"):
        P[c] = tb(P[c])
    P["checks"] = (P.q_joint <= 0.10).astype(int) + P.dd_ok.astype(int) + P.neighbours_ok.astype(int)
    P["checks65"] = (P.q_joint <= 0.10).astype(int) + P.dd_ok.astype(int) + P.g65_neighbours_ok.astype(int)
    E = C.ENets()
    P["ok_u"] = [expressible(r, E) for r in P.id]
    P["nr"] = [r[:-3] + "-nr" for r in P.id]
    orders = {
        "best original-goal C row": P[P.goal].sort_values(["checks", "net_per_lot"], ascending=False),
        "best Goal-65 C row": (P[P.g65].sort_values(["checks65", "net_per_lot"], ascending=False) if P.g65.any()
                               else P[P.pos_all].sort_values(["min_win", "net_per_lot"], ascending=False)),
        "lowest joint q C goal row": P[P.goal].sort_values(["q_joint", "net_per_lot"], ascending=[True, False])}
    chosen, keys, out = [], [], []

    def priced_key(rid):                   # what U actually prices (sizing, K30 and Z200 dropped)
        ek, gk, sk, zk = parse(rid)
        return (exit_t3(ek), gk, sk if sk == "SLR" else None)

    for kind, df in orders.items():
        first = df.id.iloc[0] if len(df) else None
        for _, r in df.iterrows():
            if r.ok_u and r.nr not in chosen and priced_key(r.nr) not in keys:
                chosen.append(r.nr)
                keys.append(priced_key(r.nr))
                out.append(dict(kind=kind, top_row=first, replaced=bool(first != r.id), row=r.id, read_as=r.nr))
                break
    W = None
    rules = []
    u = C.Universe()
    L = C.LParts(u)
    for o in out:
        ek, gk, sk, zk = parse(o["read_as"])
        v = exit_t3(ek)
        lim = []
        spec = dict(id=f"R213C:{o['read_as']}", exit="app" if v is None else {"recipe": to_r209(E.shape[v]), "e_vid": v},
                    keep=None)
        gate = None
        if gk:
            gid = C.GATES[gk]
            thr = {b: C.gate_thr(u, gid, b) for b in C.BN}
            gd = C.gate_def(gid)
            gate = dict(id=gid, column=gd["col"], op=gd["op"], thr_T3=float(thr["T3"]), thr=thr)
            lim.append(f"gate {gid} at T3's training threshold {thr['T3']:.6g} (T1 {thr['T1']:.6g}, T2 {thr['T2']:.6g})")
        skip = None
        if sk == "SLR":
            skip = dict(id=C.L_NAME[sk], cut_T3=float(L.per(sk)["T3"]["cut"]), model="app|r15 lr, T3's training rows")
            lim.append("L_skip_lr_r15_app with T3's model and cut (trained on the app's trades Nov 2024 - Jun 2026 only)")
        elif sk == "K30":
            lim.append("L_keep30_ens_own_raw DROPPED (trained on raw rows from Aug 2021: not unseen there)")
        if zk:
            lim.append(f"sizing {C.L_NAME[zk]} DROPPED (U prices 1 lot)")
        if ek == "EWF":
            lim.append("EWF frozen at T3's pick")
        if o["row"].endswith("-rw"):
            lim.append("read not re-walked (U prices lock exits on the app's walked trades only)")
        spec["note"] = "; ".join(lim) if lim else "fully expressible"
        rules.append(dict(o, spec=spec, gate=gate, skip=skip, exit_t3=v))
    FROZEN.write_text(json.dumps(dict(written="1 Dec 2026", format="family U's price_rule(spec) (U/u_price.py); keep is "
                                      "a per-trade file built by r213cunseen.py from R199's signal table", rules=rules),
                                 indent=1, default=str))
    print(json.dumps(rules, indent=1, default=str))


# ------------------------------------------------------------------------------------------------ keep files
def keep_file(rule: dict, window: str) -> Path | None:
    """Per U trade (und, day, er_sig, side): keep = the frozen gate and skip pass (missing / unscored = taken)."""
    if not rule["gate"] and not rule["skip"]:
        return None
    import u_price as UP
    sys.path.insert(0, str(STUDY / "L"))
    import r213lstudy as LS
    t = UP.trades(window)
    raw = LS.load_raw()
    r = raw[LS.KEY].copy()
    r["ri"] = np.arange(len(raw))
    j = t[["und", "day", "er", "side", "book"]].merge(r, on=LS.KEY, how="left")
    assert len(j) == len(t)
    ri = j.ri.fillna(-1).astype(int).values
    keep = np.ones(len(t), bool)
    info = dict(trades=int(len(t)), joined=int((ri >= 0).sum()))
    if rule["gate"]:
        g = rule["gate"]
        col = np.where(ri >= 0, raw[g["column"]].to_numpy(float)[np.maximum(ri, 0)], np.nan)
        thr = g["thr_T3"]
        with np.errstate(invalid="ignore"):
            k = col >= thr if g["op"] == "ge" else col <= thr if g["op"] == "le" else col < thr
        keep &= k | ~np.isfinite(col)
        info["gate_missing"] = int((~np.isfinite(col)).sum())
        info["gate_kept"] = int((k | ~np.isfinite(col)).sum())
    if rule["skip"]:
        X = LS.design(raw)
        tr = LS.load_trades(raw)
        fits = pd.read_pickle(LS.CACHE / "fits.pkl")
        f = LS.fit_on(raw, X, tr, LS.raw_labels(raw), "app", "r15", fits["app|r15|T3"]["cut"])
        s = np.full(len(t), np.nan)
        ok = ri >= 0
        s[ok] = f.predict(X[ri[ok]])["lr"]
        ks = np.isnan(s) | (s >= rule["skip"]["cut_T3"])
        keep &= ks
        info["skip_unscored"] = int(np.isnan(s).sum())
        info["skip_kept"] = int(ks.sum())
        info["skip_train_before"] = str(fits["app|r15|T3"]["cut"])
        assert all(d < date(2024, 11, 20) for d in t.day) or window != "unseen"
    info["kept"] = int(keep.sum())
    out = CACHE / f"keep_{window}_{abs(hash(rule['spec']['id'])) % 10**8}.parquet"
    pd.DataFrame(dict(und=t.und.values, day=t.day.values, er_sig=t.er_sig.values, side=t.side.values, keep=keep)).to_parquet(out)
    rule["_keep_info"] = info
    return out


def price(window: str) -> dict:
    import u_price as UP
    import u_study as US
    fr = json.loads(FROZEN.read_text())
    base = UP.trades(window)
    out = {}
    for rule in fr["rules"]:
        spec = dict(rule["spec"])
        spec.pop("note", None)
        if window != "unseen":
            spec["id"] = spec["id"] + " (dry)"
        kf = keep_file(rule, window)
        spec["keep"] = None if kf is None else {"file": str(kf), "column": "keep"}
        ex = spec["exit"]
        if isinstance(ex, dict):
            spec["exit"] = {"recipe": ex["recipe"]}
        r = UP.price_rule(spec, window)
        rep = US.report(r["trades"], base)
        out[rule["read_as"]] = dict(kind=rule["kind"], spec=spec, note=rule["spec"]["note"], keep_info=rule.get("_keep_info"),
                                    n_dropped=r["n_dropped"], report=rep)
        print(rule["read_as"], json.dumps(rep["2x"], default=str)[:600], flush=True)
    out["_baseline"] = US.report(base.assign(why1=base.why), base)
    return out


def _js(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)


if __name__ == "__main__":
    a = (sys.argv[1:] or [""])[0]
    if a == "pick":
        cmd_pick()
    elif a == "dry":
        (CACHE / "unseen_dry.json").write_text(json.dumps(price("parity"), indent=1, default=_js))
    elif a == "read":
        UNSEEN.write_text(json.dumps(price("unseen"), indent=1, default=_js))
    else:
        sys.exit(__doc__)
