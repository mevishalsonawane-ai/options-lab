"""R211 W: the lot comparison of C's top row re-run with WHOLE LOTS ONLY (Boss, 1 Dec 2026: "indian market dont support
only whole number of lots"; "re-run the comparison properly with whole lots only").

What was wrong: C scored C-L1590-R33-SLR-nr (lock 1500/1000, no stop, 90 min + f_ret5 >= q33 + L's lr r15 sizing: 2 lots,
1 lot on the weakest out-of-fold third) against "R72 today at the same average lots" = the 1-lot baseline x ~1.83, which
no account can trade, and it scaled lots linearly (brokerage not per order, a bigger order's slippage not modelled).

What W does (no new idea, no new search: the same rows, priced properly):
1. Every trade is priced by its own engine at k = 1 and k = 2 whole lots on the k-lot quantity (W/r211wprice.py): real
   charges on the k-lot quantity, Zerodha's brokerage once per order, the slippage bucket of the k-lot order. R72 today:
   R186's engine (r186engine.price(lots=k)) at SLIP2 with its levels at SLIP2 (the primary 2x) and at SLIP1 (1x). The
   combination's exit: E's engine (R207's simulate) at SLIP2 (tk 2) and 1x. k = 1 reproduces G's / C's nets exactly.
2. Rows, all whole lots: R72 today at 1 lot; R72 today at 2 lots; the combination's 1-lot core (exit + gate, no sizing)
   at 1 and at 2 lots; the combination with its 2/1 sizing; L's sizing alone (L_size_lr_r15_raw) on R72 today. A fair
   whole-lot control: R72 today with the SAME number of 2-lot trades per block as the combination, those trades chosen at
   random (200 draws, the rest at 1 lot), and the paired day sign-flip p of the combination vs R72 at 2 lots.
3. A Rs 50,000 account with the app's lots rule (r202account.simulate's logic, one arm): lots setting 2, buy 2 lots if the
   free cash pays for them, else 1, else skip; the combination buys 1 where its sizing wants 1. Compounding and fixed.
   Monte Carlo (robust.mc_days) chance of falling to Rs 25,000.

    OMP_NUM_THREADS=1 python3 research/hunt/r211_r72_enhance/W/r211w.py      # -> W/results.json, ~/.cache/iraalgo/r211/W/trades.parquet

The joint BH of C (5,680 rows, min q 0.148, no finalist) is not re-run: W changes no p of the selection, it re-prices one
comparison. Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes,
1 Dec 2026.
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
WCACHE = Path("~/.cache/iraalgo/r211/W").expanduser()
BROKERAGE_RT = 47.20           # Rs 20 a side + 18% GST, per order (r202account.BROKERAGE_RT); used only for the check
START, FLOOR = 50_000.0, 25_000.0
BN = ("T1", "T2", "T3")
COMBO = "C-L1590-R33-SLR-nr"
N_DRAWS = 200
ROWS = {
    "R72_1": "R72 today, 1 lot every trade",
    "R72_2": "R72 today, 2 lots every trade",
    "CORE_1": "Combination's core (lock 1500/1000 no stop 90 min + f_ret5 >= q33), 1 lot",
    "CORE_2": "Combination's core, 2 lots every trade",
    "COMBO": "Combination C-L1590-R33-SLR-nr: the core with L's sizing (2 lots, 1 on the weakest third)",
    "LSIZE": "L's sizing alone (L_size_lr_r15_raw) on R72 today: 2 lots, 1 on the weakest third",
}


# ================================================================================================ pure helpers
def net_linear(net1, k, b: float = BROKERAGE_RT):
    """The per-order brokerage formula: k lots = k x (1-lot net + B) - B (B charged once per order, not per lot). Only
    a check here: W's numbers come from the engine at the k-lot quantity."""
    net1 = np.asarray(net1, float)
    k = np.asarray(k, float)
    return np.where(k > 0, k * (net1 + b) - b, 0.0)


def pick(n1: np.ndarray, n2: np.ndarray, lots: np.ndarray) -> np.ndarray:
    """The whole-lot net of each trade: the 1-lot engine net where lots == 1, the 2-lot engine net where lots == 2, 0 where
    not taken. Any other lot count is refused."""
    lots = np.asarray(lots, float)
    if not np.isin(lots, (0.0, 1.0, 2.0)).all():
        raise ValueError("whole lots only: 0, 1 or 2")
    return np.where(lots == 2, n2, np.where(lots == 1, n1, 0.0))


def random_two_lots(blk: np.ndarray, n2_by_block: dict, rng) -> np.ndarray:
    """R72 today's lots for one control draw: in each block exactly n2_by_block[b] of the block's trades at 2 lots (chosen
    at random, without replacement), every other trade of the block at 1 lot; trades outside the blocks 0."""
    blk = np.asarray(blk)
    out = np.zeros(len(blk))
    for b, n2 in n2_by_block.items():
        idx = np.flatnonzero(blk == b)
        if n2 > len(idx):
            raise ValueError(f"{b}: {n2} two-lot trades but only {len(idx)} trades")
        out[idx] = 1.0
        out[rng.choice(idx, size=int(n2), replace=False)] = 2.0
    return out


def row_stats(net: np.ndarray, lots: np.ndarray, days: np.ndarray) -> dict:
    """Trades, win (share of taken trades with a positive net: both lots of a trade are bought and sold together, so it is
    also the per-lot win), net, max DD on day P&L, worst month, worst day, PF, lots used."""
    t = np.asarray(lots) > 0
    x = np.asarray(net, float)[t]
    if not t.any():
        return dict(trades=0)
    d = pd.Series(x, index=pd.Index(np.asarray(days)[t])).groupby(level=0).sum().sort_index()
    eq = d.cumsum()
    dd = float((eq.cummax().clip(lower=0) - eq).max())
    mon = d.groupby([str(k)[:7] for k in d.index]).sum()
    loss = -x[x < 0].sum()
    lc = Counter(np.asarray(lots)[t].astype(int).tolist())
    return dict(trades=int(t.sum()), win=round(float((x > 0).mean()), 4), net=round(float(x.sum())), max_dd=round(dd),
                worst_month=[str(mon.idxmin()), round(float(mon.min()))],
                worst_day=[str(d.idxmin()), round(float(d.min()))],
                pf=round(float(x[x > 0].sum() / loss), 3) if loss > 0 else None,
                lots_1=int(lc.get(1, 0)), lots_2=int(lc.get(2, 0)), lots_total=int(lc.get(1, 0) + 2 * lc.get(2, 0)))


def day_diff(a: np.ndarray, b: np.ndarray, days: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Day P&L of a minus b over the union of days in `mask` (a zero day where neither trades)."""
    s = pd.Series(np.asarray(a, float)[mask] - np.asarray(b, float)[mask], index=pd.Index(np.asarray(days)[mask]))
    return s.groupby(level=0).sum().sort_index().to_numpy(float)


# ---- the account (r202account.simulate's logic, one arm)
def lots_whole(free: float, cost1: float, cost2: float, want: int) -> int:
    """Boss's 4 Nov rule with the lots setting `want` (1 or 2): 2 lots if wanted and the free cash pays for the 2-lot buy,
    else 1 if it pays for 1, else 0 (skipped)."""
    for k, c in ((2, cost2), (1, cost1)):
        if k <= want and math.isfinite(c) and c > 0 and free >= c:
            return k
    return 0


def simulate(tr: list, start: float = START, compound: bool = True) -> dict:
    """tr: dicts with day, er, xr (entry / exit rows), cost1 / cost2 (premium of a 1- / 2-lot buy at its own fill),
    net1 / net2 (engine nets at 1 / 2 lots), want (the lots setting for that trade: 2, or 1 where the sizing wants 1) and
    seq (a tie-break). Free cash = start + realised (compound; fixed: + min(realised, 0)) - premium tied in open trades.
    Exits at or before a new entry's minute are booked first. Returns the sized trades, skipped count, final."""
    rows = sorted(tr, key=lambda t: (t["day"], t["er"], t["seq"]))
    realised, open_pos, out, skipped = 0.0, [], [], 0
    for t in rows:
        still = []
        for p in open_pos:
            if (p["day"], p["xr"]) <= (t["day"], t["er"]):
                realised += p["net_k"]
            else:
                still.append(p)
        open_pos = still
        tied = sum(p["cost_k"] for p in open_pos)
        free = start + (realised if compound else min(realised, 0.0)) - tied
        k = lots_whole(free, t["cost1"], t["cost2"], int(t["want"]))
        if k == 0:
            skipped += 1
            continue
        s = dict(t, lots_k=k, cost_k=t["cost2"] if k == 2 else t["cost1"], net_k=t["net2"] if k == 2 else t["net1"],
                 xr=t.get("xr2", t["xr"]) if k == 2 else t["xr"], free=free)
        out.append(s)
        open_pos.append(s)
    realised += sum(p["net_k"] for p in open_pos)
    return dict(trades=out, skipped=skipped, final=start + realised)


def account_summary(res: dict, start: float = START, floor: float = FLOOR, mc=None) -> dict:
    by_day = pd.Series([t["net_k"] for t in res["trades"]], index=[t["day"] for t in res["trades"]]).groupby(level=0).sum()
    by_day = by_day.sort_index()
    eq = start + by_day.cumsum()
    peak = np.maximum.accumulate(np.concatenate([[start], eq.to_numpy()]))[1:]
    ddp = float(((peak - eq.to_numpy()) / peak).max()) if len(eq) else 0.0
    fall = None
    if len(eq):
        j = int(np.argmax((peak - eq.to_numpy()) / peak))
        i = int(np.argmax(eq.to_numpy()[: j + 1])) if eq.iloc[: j + 1].max() >= start else -1
        fall = [str(eq.index[i]) if i >= 0 else "start", str(eq.index[j]), round(float(peak[j])), round(float(eq.iloc[j]))]
    lots = Counter(t["lots_k"] for t in res["trades"])
    out = dict(final=round(res["final"]), profit=round(res["final"] - start), trades=len(res["trades"]),
               skipped=int(res["skipped"]), lots_2=int(lots.get(2, 0)), lots_1=int(lots.get(1, 0)),
               max_dd=round(float((peak - eq.to_numpy()).max())) if len(eq) else 0, max_dd_pct=round(100 * ddp, 1),
               low=round(float(min(start, eq.min()))) if len(eq) else start, worst_fall=fall)
    if mc is not None:
        m = mc(by_day.to_numpy(float), start_capital=start, floor=floor)
        out["mc_p_hit_25k"] = m["p_hit_floor"]
        out["mc"] = m
    return out


# ================================================================================================ the run
def load():
    """The app's 2,315 trades in R202's order with: block, day, gate (f_ret5 >= q33, per block), size (L's 2/1), and the
    engine nets / fills / rows at 1 and 2 lots for R72 today and for the combination's exit, at 2x and 1x."""
    sys.path.insert(0, str(STUDY / "C"))
    import r211cfam as C
    import r211csearch as CS
    W = CS.World()
    u = W.u
    bi = u.base_idx
    b = np.load(WCACHE / "base_lots.npz")
    cs2, c1x = np.load(WCACHE / "combo_lots_slip2.npz"), np.load(WCACHE / "combo_lots_std.npz")
    assert (b["base_idx"] == bi).all() and (cs2["base_idx"] == bi).all() and (c1x["base_idx"] == bi).all()
    gate = C.gate_lots(u, C.GATES["R33"])[bi]
    size = W.size_lots("SLR")[bi]
    lots_c, nets_c, _, _, _ = W.row("L1590", "R33", "SLR", False)
    assert np.array_equal(lots_c[bi], gate * size) and lots_c.sum() == lots_c[bi].sum()
    df = pd.DataFrame(dict(und=u.g.und.values, day=[str(d) for d in u.g.day], blk=[x or "pre" for x in u.blk[bi]],
                           side=u.g.side.values, gate=gate, size=size, qty1=b["qty_s2_1"]))
    for cost in ("s2", "1x"):
        for k in (1, 2):
            df[f"r72_{cost}_{k}"] = b[f"net_{cost}_{k}"]
            df[f"r72_rE_{cost}_{k}"] = b[f"rE_{cost}_{k}"]
            df[f"r72_er_{cost}_{k}"] = b[f"er_{cost}_{k}"]
            df[f"r72_xr_{cost}_{k}"] = b[f"xr_{cost}_{k}"]
            z = cs2 if cost == "s2" else c1x
            df[f"cmb_{cost}_{k}"] = z[f"net_{k}"]
            df[f"cmb_rE_{cost}_{k}"] = z[f"rE_{k}"]
            df[f"cmb_er_{cost}_{k}"] = z[f"ef_{k}"]
            df[f"cmb_xr_{cost}_{k}"] = z[f"xr_{k}"]
    # parity with G / C (k = 1) and with C's registry row (its linear lots on the same nets)
    assert np.allclose(df.r72_s2_1, u.g.net2.values) and np.allclose(df["r72_1x_1"], u.g.net.values)
    reg = pd.read_csv(STUDY / "C" / "registry.csv").set_index("id").loc[COMBO]
    m = df.blk != "pre"
    lin = float((df.cmb_s2_1 * df.gate * df["size"])[m].sum())
    assert abs(lin - float(reg.net_s2)) <= 1, (lin, reg.net_s2)
    assert int(((df.gate * df["size"]) > 0)[m].sum()) == int(reg.trades)
    return W, df, reg


def lots_of(df: pd.DataFrame) -> dict:
    """Per row: (net source, lots per trade). Pre-T1 trades only in the R72 rows (the gate and the sizing model were
    trained before T1)."""
    inb = (df.blk != "pre").to_numpy()
    allr = np.ones(len(df))
    g = df.gate.to_numpy(float)
    s = df["size"].to_numpy(float)
    return {"R72_1": ("r72", allr), "R72_2": ("r72", 2 * allr), "CORE_1": ("cmb", g * inb), "CORE_2": ("cmb", 2 * g * inb),
            "COMBO": ("cmb", g * s * inb), "LSIZE": ("r72", s * inb)}


def table(df: pd.DataFrame, cost: str) -> dict:
    days = df.day.to_numpy()
    out = {}
    for rid, (src, lots) in lots_of(df).items():
        net = pick(df[f"{src}_{cost}_1"].to_numpy(float), df[f"{src}_{cost}_2"].to_numpy(float), lots)
        r = {}
        for b in ("pre",) + BN:
            m = (df.blk == b).to_numpy()
            st = row_stats(net[m], lots[m], days[m])
            r[b] = st if st["trades"] else None
        m = (df.blk != "pre").to_numpy()
        r["pooled"] = row_stats(net[m], lots[m], days[m])
        lin = net_linear(df[f"{src}_{cost}_1"].to_numpy(float), lots)
        r["pooled"]["linear_formula_net"] = round(float(lin[m].sum()))
        r["pooled"]["engine_minus_linear"] = round(float(net[m].sum() - lin[m].sum()))
        out[rid] = r
    return out


def control(df: pd.DataFrame, cost: str, seed: int = 211) -> dict:
    """R72 today with the combination's number of 2-lot trades per block, those trades at random (N_DRAWS draws)."""
    m = (df.blk != "pre").to_numpy()
    lots_c = lots_of(df)["COMBO"][1]
    n2 = {b: int(((df.blk == b).to_numpy() & (lots_c == 2)).sum()) for b in BN}
    combo = pick(df[f"cmb_{cost}_1"].to_numpy(float), df[f"cmb_{cost}_2"].to_numpy(float), lots_c)
    r1, r2 = df[f"r72_{cost}_1"].to_numpy(float), df[f"r72_{cost}_2"].to_numpy(float)
    blk = df.blk.to_numpy()
    rng = np.random.default_rng(seed)
    tot = {b: [] for b in BN + ("pooled",)}
    dds = []
    days = df.day.to_numpy()
    for _ in range(N_DRAWS):
        L = random_two_lots(blk, n2, rng)
        assert all(int(((blk == b) & (L == 2)).sum()) == n2[b] for b in BN)
        x = pick(r1, r2, L)
        for b in BN:
            tot[b].append(float(x[blk == b].sum()))
        tot["pooled"].append(float(x[m].sum()))
        dds.append(row_stats(x[m], L[m], days[m])["max_dd"])
    res = dict(two_lot_trades=n2, draws=N_DRAWS, seed=seed)
    for b in BN + ("pooled",):
        c = float(combo[blk == b].sum()) if b != "pooled" else float(combo[m].sum())
        t = np.asarray(tot[b])
        res[b] = dict(control_mean=round(float(t.mean())), control_p5=round(float(np.percentile(t, 5))),
                      control_p95=round(float(np.percentile(t, 95))), combo=round(c),
                      combo_percentile=round(100.0 * float((t < c).mean()), 1))
    res["pooled"]["control_max_dd_mean"] = round(float(np.mean(dds)))
    return res


def paired(df: pd.DataFrame, cost: str) -> dict:
    from research.validation import robust as RB
    L = lots_of(df)
    days = df.day.to_numpy()
    blk = df.blk.to_numpy()

    def nets(rid):
        src, lots = L[rid]
        return pick(df[f"{src}_{cost}_1"].to_numpy(float), df[f"{src}_{cost}_2"].to_numpy(float), lots)

    out = {}
    for a, b in (("COMBO", "R72_2"), ("COMBO", "R72_1"), ("CORE_2", "R72_2"), ("CORE_1", "R72_1"), ("LSIZE", "R72_2")):
        r = {}
        for nm, m in [("pooled", blk != "pre")] + [(x, blk == x) for x in BN]:
            d = day_diff(nets(a), nets(b), days, m)
            r[nm] = dict(days=int(len(d)), mean_day=round(float(d.mean()), 1), p=float(RB.sign_flip_p(d)))
        out[f"{a}_vs_{b}"] = r
    return out


def accounts(df: pd.DataFrame, cost: str) -> dict:
    from research.validation import robust as RB
    out = {}
    q = df.qty1.to_numpy(float)
    L = lots_of(df)
    for name, src, rid, span in (("R72_T1T3", "r72", "R72_2", "T1-T3"), ("COMBO_T1T3", "cmb", "COMBO", "T1-T3"),
                                 ("R72_whole", "r72", "R72_2", "20 Nov 2024 - 13 Nov 2026")):
        lots = L[rid][1].copy()
        if span == "T1-T3":
            lots = lots * (df.blk != "pre").to_numpy()
        tr = []
        for i in np.flatnonzero(lots > 0):
            tr.append(dict(seq=int(i), day=df.day.iat[i], blk=df.blk.iat[i],
                           er=int(df[f"{src}_er_{cost}_1"].iat[i]), xr=int(df[f"{src}_xr_{cost}_1"].iat[i]),
                           xr2=int(df[f"{src}_xr_{cost}_2"].iat[i]),
                           cost1=float(df[f"{src}_rE_{cost}_1"].iat[i] * q[i]),
                           cost2=float(df[f"{src}_rE_{cost}_2"].iat[i] * 2 * q[i]),
                           net1=float(df[f"{src}_{cost}_1"].iat[i]), net2=float(df[f"{src}_{cost}_2"].iat[i]),
                           want=int(lots[i])))
        out[name] = {"span": span}
        for mode in ("compound", "fixed"):
            res = simulate(tr, compound=(mode == "compound"))
            out[name][mode] = account_summary(res, mc=RB.mc_days)
    return out


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def main():
    W, df, reg = load()
    par = {k: json.loads((WCACHE / f).read_text()) for k, f in (("base", "base_parity.json"),
                                                                ("combo_s2", "combo_parity_slip2.json"),
                                                                ("combo_1x", "combo_parity_std.json"))}
    res = dict(study="R211 W: C's lot comparison with whole lots only", written="1 Dec 2026",
               boss="1 Dec 2026: \"indian market dont support only whole number of lots\"; \"re-run the comparison "
                    "properly with whole lots only\"",
               pricing=("each trade re-priced by its own engine at the k-lot quantity (k = 1, 2): charges on that quantity, "
                        "brokerage once per order, the k-lot order's slippage bucket on the buy and the sale; rupee levels "
                        "per lot. R72 today: R186's engine (lots=k), primary 2x = SLIP2 with levels at SLIP2, 1x = SLIP1. "
                        "The combination's exit: E's engine (R207 simulate) at SLIP2 / tk 2 and at 1x. No re-walk at 2 lots "
                        "(the 1-lot walk's entries)."),
               parity=par, rows=ROWS,
               c_registry_row=dict(id=COMBO, net_s2_linear=int(reg.net_s2), trades=int(reg.trades),
                                   same_lots_baseline=int(reg.T1_base_net_s2 + reg.T2_base_net_s2 + reg.T3_base_net_s2),
                                   p=float(reg.p), q_joint=float(reg.q_joint)),
               tables={}, control={}, paired={}, accounts={})
    for cost in ("s2", "1x"):
        res["tables"][cost] = table(df, cost)
        res["control"][cost] = control(df, cost)
        res["paired"][cost] = paired(df, cost)
        res["accounts"][cost] = accounts(df, cost)
    # per-trade whole-lot nets for the visual page (cache, outside git)
    keep = ["und", "day", "blk", "side", "gate", "size"] + [c for c in df.columns if c.startswith(("r72_s2", "cmb_s2"))]
    df[keep].to_parquet(WCACHE / "trades.parquet", index=False)
    res["notes"] = [
        "win = share of taken trades with a positive net at their whole lots (both lots of a trade are bought and sold in "
        "one order, so it is also each lot's win rate)",
        "max DD on day P&L over the row's own days (T1 - T3 for 'pooled'); worst month by calendar month",
        "linear_formula_net = k x (1-lot net + Rs 47.20) - Rs 47.20 (r202account's per-order brokerage formula), shown "
        "only to size the effect of the bigger order's slippage the engine adds",
        "control: R72 today, every T1 - T3 trade, exactly the combination's number of 2-lot trades in each block chosen at "
        "random (the rest at 1 lot); the combination's percentile = the share of draws below it",
        "p: robust.sign_flip_p (one-sided, 10,000 flips, seed 2) on the day P&L difference over the union of days",
        "accounts: one arm, Rs 50,000; lots setting 2 (the combination: 1 where its sizing wants 1); the buy's cost = the "
        "engine's real fill x quantity at that size; compounding (free cash includes profit) and fixed (profit set aside); "
        "the app's cheaper-strike step is not modelled (a skipped trade is an understatement, as R202)",
        "the joint BH over C's 5,680 rows is unchanged (W adds no row to the selection): min q 0.148, no finalist",
    ]
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1))
    t = res["tables"]["s2"]
    for rid in ROWS:
        p = t[rid]["pooled"]
        print(rid, p["trades"], p["win"], p["net"], p["max_dd"], p["pf"], p["engine_minus_linear"],
              {b: (t[rid][b] or {}).get("net") for b in ("pre",) + BN})
    print("control", json.dumps(res["control"]["s2"]["pooled"]))
    print("p", json.dumps(res["paired"]["s2"]["COMBO_vs_R72_2"]["pooled"]))
    for k, v in res["accounts"]["s2"].items():
        print(k, {m: {x: v[m][x] for x in ("final", "max_dd_pct", "skipped", "lots_2", "lots_1", "mc_p_hit_25k")}
                  for m in ("compound", "fixed")})


if __name__ == "__main__":
    main()
