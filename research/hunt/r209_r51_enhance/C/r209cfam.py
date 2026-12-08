"""R209 family C, step 2 (PREREG Amendment C, items 1 - 2): one trade table, one scorer, and every row of families E, G
and L rebuilt from the families' own code (imported, not edited) at the primary 2x (R186's SLIP2), the ticks-only 2x and
1x.

- The trade table: R202's 3,014 R51 trades in R202's order (G's `trades.parquet`, checked against E's path cache key by
  key), with the baseline's nets at 1x (`net1`), the primary 2x (`net2`, G's), ticks-only 2x (`net2t`) and L's own 2x
  (`net2L`, R198's Engine.price: levels at 1x, Amendment C item 1).
- A row = (lots per trade, the per-lot nets of its exit at the three costs). `score` reads it per block against the
  baseline at the same lots.
- E rows: the shapes priced by `r209ceng.py` (E's code; SLIP2 through E's constants). G rows: G's gates and per-block
  choices (r209gsearch). L rows: L's `variant` (r209lstudy) on L's trade table with the primary nets (and with L's own
  nets for parity).

Signal source: the index (each index's own 5-minute Donchian-20 break); only the option is bought.
Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import itertools
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
ROOT = HERE.parents[3]
for p in (STUDY / "E", STUDY / "G", STUDY / "L", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
from research.validation import robust as RB  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r209/C").expanduser()
GTRADES = Path("~/.cache/iraalgo/r209/G/trades.parquet").expanduser()
LBASE = Path("~/.cache/iraalgo/r209/L/base2x.parquet").expanduser()
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BN = tuple(b[0] for b in BLOCKS)
WIN_FLOOR = 0.60
COSTS = (("s2", "net2"), ("tk", "net2t"), ("1x", "net1"))      # (row suffix, the baseline's column)
LOCK = "E3|lock 1000/500 tgt none stop none time 30|1ITM"


# ================================================================================================ the trade table
def block_of(d) -> str:
    for n, a, b in BLOCKS:
        if a <= d <= b:
            return n
    return ""


def frame() -> pd.DataFrame:
    """R202's R51 trades in R202's order with the baseline's nets and G's features (G's join)."""
    g = pd.read_parquet(GTRADES)
    g["day"] = pd.to_datetime(g["day"]).dt.date
    g = g.rename(columns={"net": "net1"})
    g["i"] = np.arange(len(g))
    b = pd.read_parquet(LBASE)
    assert len(b) == len(g) and (b["und"].values == g["und"].values).all()
    assert (np.abs(b["net1"].values - g["net1"].values) < 1e-6).all()
    g["net2L"] = b["e2x"].astype(float).values
    g["block"] = [block_of(d) for d in g.day]
    return g


def check_e_order(df: pd.DataFrame) -> dict:
    """E's path cache is in the same order: und, day, side, strike, fill row; E's 2x baseline = ticks-only net2t."""
    import r209edata as ED
    e, _ = ED.load()
    same = ((np.array(list(e.day)) == np.array(list(df.day))) & (e.strike.values == df.strike.values)
            & (e.er.values == df.er.values) & (e.sq.values >= e.er.values))
    return dict(rows=int(len(e)), same_key=int(same.sum()),
                e_und_in_line=int((e.und.values == df.und.values).sum()),       # E's cache: und / side grouped by index
                e_bse_flag_wrong=int((e.bse.values != df.und.isin(("SENSEX", "BANKEX")).values).sum()),
                e_base2_eq_net2t=int((np.abs(e.net2.values - df.net2t.values) < 1e-6).sum()),
                e_base1_eq_net1=int((np.abs(e.net1.values - df.net1.values) < 1e-6).sum()))


def folds(df: pd.DataFrame) -> dict:
    """{block: (train mask, test mask)}: E's and G's folds (from 20 Nov 2024, before the 5th-last trading day)."""
    import r209gsearch as GS
    return GS.folds(df["day"])


# ================================================================================================ the scorer
def _win(x, L, taken, size):
    if not taken.any():
        return None
    w1 = float((x[taken] > 0).mean())
    if not size:
        return w1
    two = taken & (L >= 2)
    return min(w1, float((x[two] > 0).mean())) if two.any() else w1


def score(df: pd.DataFrame, lots: np.ndarray, nets: dict, size: bool = False, with_p: bool = True,
          base_cols: dict | None = None) -> dict:
    """One row. lots: per trade (0 = skipped; only block rows are read). nets: {'s2' / 'tk' / '1x': per-lot nets per trade
    (NaN = no fill: not a trade)}. Every block: trades, per-lot win, net, the baseline at the same average lots, goal.
    Pooled at the primary 2x: net, lots, net per lot, PF, max DD (and the baseline's at the same lots), payoff, breakeven
    win, the paired one-sided sign-flip p over every T1 - T3 day with a baseline trade."""
    lots = np.asarray(lots, float)
    blk = df.block.values
    bcols = dict(COSTS, **(base_cols or {}))          # base_cols: another baseline column per cost (L's own 2x: net2L)
    row = {}
    goal = {k: True for k, _ in COSTS}
    vparts, bparts = [], []
    for b in BN:
        m = blk == b
        L = lots[m]
        bl = float(L.sum() / m.sum()) if size else 1.0
        for k, _ in COSTS:
            x = np.asarray(nets[k], float)[m]
            base = df[bcols[k]].to_numpy(float)[m]
            taken = (L > 0) & np.isfinite(x)
            w = _win(x, L, taken, size)
            s = float((np.where(taken, x, 0.0) * L).sum())
            bw = float((base > 0).mean())
            bs = float(base.sum()) * bl
            ok = bool(taken.any() and w >= max(bw, WIN_FLOOR) - 1e-12 and s > bs + 1e-9)
            row[f"{b}_trades_{k}"] = int(taken.sum())
            row[f"{b}_win_{k}"] = None if w is None else round(w, 4)
            row[f"{b}_net_{k}"] = round(s)
            row[f"{b}_base_win_{k}"] = round(bw, 4)
            row[f"{b}_base_net_{k}"] = round(bs)
            row[f"{b}_goal_{k}"] = ok
            goal[k] &= ok
            if k == "s2":
                d = np.asarray(list(df.day))[m]
                vparts.append(pd.Series(np.where(taken, x, 0.0) * L, index=d))
                bparts.append(pd.Series(base * bl, index=d))
        row[f"{b}_avg_lots"] = round(float(L.sum() / m.sum()), 4)
    for k, _ in COSTS:
        row["goal" if k == "s2" else f"goal_{k}"] = bool(goal[k])
    vd = pd.concat(vparts).groupby(level=0).sum().sort_index()
    bd = pd.concat(bparts).groupby(level=0).sum().sort_index()
    sc = blk != ""
    x2 = np.asarray(nets["s2"], float)
    taken = sc & (lots > 0) & np.isfinite(x2)
    pl = x2[taken]
    vn = pl * lots[taken]
    wins, losses = pl[pl > 0], pl[pl < 0]
    payoff = float(wins.mean() / -losses.mean()) if len(wins) and len(losses) else None
    loss = -vn[vn < 0].sum()
    diff = (vd - bd).to_numpy(float)
    for k, _ in COSTS:
        xx = np.asarray(nets[k], float)
        t = sc & (lots > 0) & np.isfinite(xx)
        row[f"net_{k}"] = round(float((xx[t] * lots[t]).sum()))
    row.update(trades=int(taken.sum()), lots=float(lots[taken].sum()),
               # net per lot = pooled net / the average lots of a taken trade (= the pooled net for a 1-lot row, as E and G
               # read the PREREG's "pooled net per lot"); net per lot-trade beside it (L's registry column `net_per_lot`)
               net_per_lot=round(float(vn.sum() / max(lots[taken].sum() / max(taken.sum(), 1), 1e-9))),
               net_per_lot_trade=round(float(vn.sum() / max(lots[taken].sum(), 1e-9)), 1),
               win=round(float((pl > 0).mean()), 4) if len(pl) else None,
               pf=round(float(vn[vn > 0].sum() / loss), 3) if loss > 0 else None,
               max_dd=round(RB.max_drawdown(vd)), base_max_dd=round(RB.max_drawdown(bd)),
               payoff=None if payoff is None else round(payoff, 3),
               be_win=None if payoff is None else round(1.0 / (1.0 + payoff), 4),
               day_t=round(RB.day_t(diff), 3),
               p_t=_t_p(diff),
               p=(float(RB.sign_flip_p(diff)) if np.any(np.abs(diff) > 1e-9) else 1.0) if with_p else None)
    row["dd_ok"] = bool(row["max_dd"] <= row["base_max_dd"])
    row["min_win"] = min((row[f"{b}_win_s2"] or 0.0) for b in BN)
    row["min_net"] = min(row[f"{b}_net_s2"] for b in BN)
    return row


def _t_p(diff) -> float:
    """E's paired test for reference: one-sided Student t on the day differences (robust.day_t, n - 1 df)."""
    from scipy.stats import t as T
    d = np.asarray(diff, float)
    if len(d) < 2 or not d.std(ddof=1) > 0:
        return 1.0
    return float(T.sf(RB.day_t(d), len(d) - 1))


def base_nets(df) -> dict:
    return {"s2": df.net2.to_numpy(float), "tk": df.net2t.to_numpy(float), "1x": df.net1.to_numpy(float)}


def ones(df) -> np.ndarray:
    return np.where(df.block.values != "", 1.0, 0.0)


# ================================================================================================ family E
class ENets:
    """Every E shape's per-trade nets at 1x / ticks-only / SLIP2 (from r209ceng.py's caches) and E's grid."""

    def __init__(self):
        import r209esim as ES
        a = np.load(CACHE / "enets_std.npz")
        s = np.load(CACHE / "enets_slip2.npz")
        z = np.load(CACHE / "enets_std_asE.npz")              # E's own BSE flags: parity with E's registry only
        self.n1_asE, self.ntk_asE = z["n1"], z["ntk"]
        self.vids = [str(v) for v in a["vids"]]
        assert self.vids == [str(v) for v in s["vids"]]
        self.n1, self.ntk, self.ns2 = a["n1"], a["ntk"], s["ns2"]
        self.appx = {"1x": a["n1_appx"], "tk": a["ntk_appx"], "s2": s["ns2_appx"]}
        self.grid = ES.grid()
        self.ix = {v: j for j, v in enumerate(self.vids)}
        assert [g[0] for g in self.grid] == self.vids
        self.shape = {g[0]: g[5] for g in self.grid}

    def nets(self, vid: str) -> dict:
        j = self.ix[vid]
        return {"s2": self.ns2[j], "tk": self.ntk[j], "1x": self.n1[j]}

    def nets_asE(self, vid: str) -> dict:
        """E's own pricing (its BSE flags), to reproduce E's registry; s2 is not E's and is only a placeholder."""
        j = self.ix[vid]
        return {"s2": self.ntk_asE[j], "tk": self.ntk_asE[j], "1x": self.n1_asE[j]}

    def neighbours(self, vid: str) -> list:
        """E's one-step neighbours of a shape (same family and strike, each axis -1 / +1 where it exists)."""
        _, fam, axes, cell, _, g = self.grid[self.ix[vid]]
        cells = {(f, gg["money"], c): v for v, f, _, c, _, gg in self.grid}
        out = []
        for i in range(len(cell)):
            for st in (-1, 1):
                nb = cell[:i] + (cell[i] + st,) + cell[i + 1:]
                k = (fam, g["money"], nb)
                if k in cells:
                    out.append(cells[k])
        return out


def e_rank(E: ENets, df, tr: np.ndarray, base: np.ndarray, which: str = "ns2") -> list:
    """Every E shape ranked on the training rows by E's train_pick key: (training goal met, training net), best first."""
    M = getattr(E, which)
    bw = float((base[tr] > 0).mean())
    bs = float(base[tr].sum())
    X = M[:, tr]
    f = np.isfinite(X)
    s = np.where(f, X, 0.0).sum(axis=1)
    n = f.sum(axis=1)
    w = np.where(n > 0, (np.where(f, X, 0.0) > 0).sum(axis=1) / np.maximum(n, 1), -1.0)
    ok = (n > 0) & (w >= max(bw, WIN_FLOOR) - 1e-12) & (s > bs)
    keys = [(bool(ok[j]), float(s[j]), -j) for j in range(len(E.vids)) if n[j] > 0]
    order = sorted(keys, reverse=True)
    return [E.vids[-k[2]] for k in order]


def e_rows(E: ENets, df, F) -> tuple[list, dict]:
    """(registry rows, per-row (lots, nets)) for E's 1,746 shapes and E-WF at the primary; E-WF re-picked at SLIP2."""
    import r209esearch as ESR
    rows, data = [], {}
    lots = ones(df)
    for vid, fam, axes, cell, desc, g in E.grid:
        nets = E.nets(vid)
        data[vid] = (lots, nets, False)
    base2 = df.net2.to_numpy(float)
    picks, picks_tk = {}, {}
    nets_wf = {k: np.full(len(df), np.nan) for k in ("s2", "tk", "1x")}
    d2 = {v: E.ns2[j] for j, v in enumerate(E.vids)}
    dtk = {v: E.ntk[j] for j, v in enumerate(E.vids)}
    for b, (tr, te) in F.items():
        v = ESR.train_pick(E.vids, d2, base2, tr)
        picks[b] = v
        picks_tk[b] = ESR.train_pick(E.vids, dtk, df.net2t.to_numpy(float), tr)
        for k, arr in E.nets(v).items():
            nets_wf[k][te] = arr[te]
    data["E-WF"] = (lots, nets_wf, False)
    for vid, (lt, nets, size) in data.items():
        r = dict(id=vid, family="E", kind="wf" if vid == "E-WF" else "shape", recipe=vid if vid != "E-WF" else
                 "per block: " + ", ".join(f"{b}: {picks[b]}" for b in BN))
        r.update(score(df, lt, nets, size))
        rows.append(r)
    return rows, data, dict(slip2=picks, ticks_only=picks_tk)


def e_neighbours_ok(E: ENets, goal: dict) -> dict:
    """robust.neighbours_ok on E's grid per family and strike, value = goal at the primary."""
    grids = {}
    for vid, fam, axes, cell, desc, g in E.grid:
        grids.setdefault((fam, g["money"]), {})[cell] = 1.0 if goal[vid] else 0.0
    return {vid: bool(RB.neighbours_ok(grids[(fam, g["money"])], cell)) for vid, fam, axes, cell, desc, g in E.grid}


# ================================================================================================ family G
def g_gates():
    import r209gsearch as GS
    gates = GS.singles()
    return gates, {g["id"]: g for g in gates}


def gate_mask(df, F, per_block: dict, net_col: str = "net2", train_ok: np.ndarray | None = None) -> np.ndarray:
    """1 / 0 per trade: every gate of the block passes (thresholds from that block's training rows; G's threshold / keep).
    train_ok narrows the training rows the quantile thresholds read (no-fill rows dropped under a carried exit)."""
    import r209gsearch as GS
    out = np.zeros(len(df))
    for b, (tr, te) in F.items():
        trm = tr if train_ok is None else (tr & train_ok)
        T, X = df[trm], df[te]
        m = np.ones(len(X), bool)
        for g in per_block.get(b) or []:
            m &= GS.keep(g, X, GS.threshold(g, T))
        out[np.flatnonzero(te)[m]] = 1.0
    return out


def g_rows(df, F) -> tuple[list, dict, dict]:
    """Every G registry row rebuilt with G's code (singles, S-WF-k, P-WF-k, P-FIX), scored at the primary."""
    import r209gsearch as GS
    gates, G = g_gates()
    per = {}
    for g in gates:
        per[g["id"]] = {b: [g] for b in F}
    ch = GS.choose(df, F, gates)
    for k in range(GS.TOP):
        per[f"S-WF-{k + 1}"] = {b: [G[ch[b]["best8"][k]["id"]]] if k < len(ch[b]["best8"]) else [] for b in F}
    npair = max(len(ch[b]["pairs"]) for b in F)
    for k in range(npair):
        per[f"P-WF-{k + 1}"] = {b: [G[i] for i in ch[b]["pairs"][k]["pair"]] if k < len(ch[b]["pairs"]) else [] for b in F}
    common = [i["id"] for i in ch["T1"]["best8"] if all(i["id"] in {x["id"] for x in ch[b]["best8"]} for b in F)]
    for a, b2 in itertools.combinations(common, 2):
        per[f"P-FIX:{a}+{b2}"] = {b: [G[a], G[b2]] for b in F}
    rows, data = [], {}
    nets = base_nets(df)
    for rid, pb in per.items():
        lt = gate_mask(df, F, pb)
        data[rid] = (lt, nets, False)
        r = dict(id=rid, family="G", kind="gate", recipe=" / ".join(f"{b}:{'+'.join(g['id'] for g in pb[b])}" for b in BN))
        r.update(score(df, lt, nets))
        rows.append(r)
    return rows, data, dict(choice=ch, per=per)


# ================================================================================================ family L
class LWorld:
    """L's trade table and fits; `primary=True` swaps in the primary 2x nets and refits the app|app recipes on them."""

    def __init__(self, df, primary: bool):
        import r209lstudy as LS
        self.LS = LS
        self.raw = LS.load_raw()
        tr = LS.load_trades(self.raw)
        assert (tr["i"].values == df["i"].values).all()
        self.fits = pd.read_pickle(LS.CACHE / "fits.pkl")
        if primary:
            tr = tr.copy()
            tr["net2"] = df["net2"].to_numpy(float)
            X, ylab, cal = LS.design(self.raw), LS.raw_labels(self.raw), LS.calendar(self.raw.day)
            self.fits = dict(self.fits)
            for blk in LS.BLOCKS:
                self.fits[f"app|app|{blk}"] = LS.block_fit(self.raw, X, tr, ylab, cal, "app", "app", blk)
        self.tr = tr
        self.primary = primary

    def recipes(self):
        LS = self.LS
        return [(ts, lab, model, use) for ts in LS.TRAINSETS for lab in LS.LABELS for model in LS.MODELS for use in LS.USES]

    @staticmethod
    def name(ts, lab, model, use):
        return f"L_{use}_{model}_{lab}_{ts}"

    def lots(self, ts, lab, model, use, shift=0.0) -> tuple[np.ndarray, dict]:
        per = self.LS.variant(self.tr, self.fits, ts, lab, model, use, shift=shift)
        out = np.zeros(len(self.tr))
        for blk in self.LS.BLOCKS:
            m = self.LS._block_mask(self.tr, blk)
            out[m] = per[blk]["lots"]
        return out, per

    def scores(self, ts, lab, model, blk) -> np.ndarray:
        """The block model's score of every trade (NaN = not joined)."""
        r = self.fits[f"{ts}|{lab}|{blk}"]
        s = np.full(len(self.tr), np.nan)
        s[r["test_i"]] = r["test_scores"][model]
        return s

    def train_rank(self, blk, nets: np.ndarray, keep_train: np.ndarray | None = None) -> list:
        """The 40 skip recipes ranked on the block's training rows: each one's q from its out-of-fold scores (L's
        choose_skip_q) on the given per-trade nets, its kept training trades against all training trades, key = (training
        goal met, training net). keep_train: training trades allowed (a gate's pass, a carried exit's fills).
        Returns [(recipe, q, cut)] best first."""
        LS, tr = self.LS, self.tr
        nets = np.asarray(nets, float)
        allow = np.isfinite(nets) if keep_train is None else (np.asarray(keep_train, bool) & np.isfinite(nets))
        keys = []
        for ts in LS.TRAINSETS:
            for lab in LS.LABELS:
                r = self.fits[f"{ts}|{lab}|{blk}"]
                cut_day = r["cut"]
                trn_i = np.asarray(r["train_i"], int)
                un_i = tr.i.values[(tr.day.values < cut_day) & (tr.ri.values < 0)]
                a_sc, a_un = allow[trn_i], allow[un_i]
                ns, nu = nets[trn_i][a_sc], nets[un_i][a_un]
                allnet = np.r_[ns, nu]
                if len(ns) < 10 or not len(allnet):
                    continue
                bw, bs = float((allnet > 0).mean()), float(allnet.sum())
                for model in LS.MODELS:
                    oof = np.asarray(r["oof"][model], float)[a_sc]
                    q, cut, _ = LS.choose_skip_q(oof, ns, nu)
                    kept = np.r_[ns[oof >= cut], nu]
                    w, s = float((kept > 0).mean()), float(kept.sum())
                    ok = w >= max(bw, WIN_FLOOR) - 1e-12 and s > bs
                    keys.append(((ok, s), (ts, lab, model, "skip"), q, cut))
        keys.sort(key=lambda k: (k[0][0], k[0][1], k[1]), reverse=True)
        return [(k[1], k[2], k[3]) for k in keys]

    def skip_mask(self, recipe, blk, cut) -> np.ndarray:
        """1 = taken in the block (score >= cut, or unscored), 0 = skipped; outside the block 0."""
        ts, lab, model, _ = recipe
        m = self.LS._block_mask(self.tr, blk)
        s = self.scores(ts, lab, model, blk)
        return np.where(m & (np.isnan(s) | (s >= cut)), 1.0, 0.0)


def l_rows(df, W: LWorld, tag: str = "") -> tuple[list, dict]:
    rows, data = [], {}
    nets = base_nets(df)
    if not W.primary:
        nets = dict(nets, s2=df.net2L.to_numpy(float))
    for rec in W.recipes():
        lt, per = W.lots(*rec)
        size = rec[3] == "size"
        name = W.name(*rec)
        data[name] = (lt, nets, size)
        r = dict(id=name, family="L", kind=rec[3], recipe=name + "; q " + ", ".join(f"{b}: {per[b]['q']}" for b in BN))
        r.update(score(df, lt, nets, size, base_cols=None if W.primary else {"s2": "net2L"}))
        r["no_filtering_any"] = bool(rec[3] == "skip" and any((per[b]["lots"] > 0).mean() > 0.95 for b in BN))
        rows.append(r)
    return rows, data


def l_neighbours_ok(df, W: LWorld) -> dict:
    """L's neighbours at the primary: a skip row's q -/+0.05 in every block, a sizing row's cut at the 1/4 and 5/12 quantiles."""
    nets = base_nets(df)
    out = {}
    for rec in W.recipes():
        size = rec[3] == "size"
        shifts = W.LS.SIZE_NB if size else (-0.05, 0.05)
        out[W.name(*rec)] = all(score(df, W.lots(*rec, shift=s)[0], nets, size)["goal"] for s in shifts)
    return out
