"""R213 family C, the shared parts (../PREREG_C.md sections 1 - 4): the candidate universe (every Liquidity candidate the
app's pricing fills, the app's 1,296 trades marked), the app exit's and E's exit nets at whole lots, G's gates, L's skips
and sizes, the re-walk, and one scorer for every row.

- Universe: `cands.npz` (r213cwalk.py). The app's trades are `base_idx` (R202's order); their nets equal E / G / L's
  (asserted in the build). A row = lots per candidate (0 = not taken, 1, 2) under one exit per block.
- Whole lots: 1 lot = the k = 1 price, 2 lots = the k = 2 price (R186's engine for the app's exit, r213esim for a variant
  exit; qty x 2, charges on it, brokerage per order, the 2-lot slippage bucket, rupee knobs x 2).

Signal source: the index (Liquidity 15+5's sweep / reclaim); only the option is bought. Plain-English notes, 1 Dec 2026.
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
ROOT = HERE.parents[3]
for p in (HERE, STUDY / "E", STUDY / "G", STUDY / "L", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
from research.validation import robust as RB  # noqa: E402
import r213cwalk as CW  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r213/C").expanduser()
ECACHE = Path("~/.cache/iraalgo/r213/E").expanduser()
GTRADES = Path("~/.cache/iraalgo/r213/G/trades.parquet").expanduser()
GFEATS = Path("~/.cache/iraalgo/r213/G/feats.parquet").expanduser()
START = date(2024, 11, 20)
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BN = tuple(b[0] for b in BLOCKS)
EMBARGO = 5
WIN_FLOOR = 0.50
G65 = 0.65
EPOCH = date(1970, 1, 1).toordinal()
NFLIP, SEED = 10_000, 2
N_RANDOM = 1000

EXITS = {"X1": "E3|lock 2000/1000 tgt none stop none time 30|1ITM|noix",
         "X2": "E3|lock 2000/1000 tgt none stop none time 30|2ITM|noix",
         "TR": "E2|trail 10/10 stop none time 30 tgt none|2ITM|noix",
         "K75": "E3|lock 750/250 tgt none stop none time 30|1ITM|noix",
         "K10": "E3|lock 1000/250 tgt none stop none time 30|1ITM|noix",
         "K10L": "E3|lock 1000/250 tgt none stop none time 90|2ITM|noix"}
EXIT_KEYS = tuple(EXITS) + ("EWF",)
GATES = {"PR": "Q:prev_range:le:q50", "FK": "Q:fk_semi30:ge:q50", "WK": "F:wick_lt:0.35", "OV": "Q:opt_vol5_lots:ge:q67"}
GATE_NB = {"Q:prev_range:le:q50": ("Q:prev_range:le:q33", "Q:prev_range:le:q67"),
           "Q:fk_semi30:ge:q50": ("Q:fk_semi30:ge:q33", "Q:fk_semi30:ge:q67"),
           "F:wick_lt:0.35": ("F:wick_lt:0.2", "F:wick_lt:0.5"),
           "Q:opt_vol5_lots:ge:q67": ("Q:opt_vol5_lots:ge:q50", "Q:opt_vol5_lots:ge:q80")}
GATE_COLS = ("prev_range", "fk_semi30", "opp_wick", "opt_vol5_lots")
SKIPS = {"K30": ("raw", "own", "ens", "keep30"), "SLR": ("app", "r15", "lr", "skip")}
SIZES = {"ZNN": ("app", "r15", "nn", "size"), "Z200": ("R200", None, None, "size")}
L_NAME = {"K30": "L_keep30_ens_own_raw", "SLR": "L_skip_lr_r15_app", "ZNN": "L_size_nn_r15_app",
          "Z200": "L_R200_SC_lr_c001_app29_pos_F0_size"}
R200 = "SC_lr_c001_app29_pos_F0_size"
SIZE_Q, SIZE_NB = 1.0 / 3.0, (0.25, 5.0 / 12.0)
SKIP_NB = (-0.05, 0.05)


def block_of(d) -> str:
    for n, a, b in BLOCKS:
        if a <= d <= b:
            return n
    return ""


def cal_folds(days_all, days_rows) -> dict:
    """{block: (train mask, test mask)} on `days_rows`: train = from 20 Nov 2024, before the 5th-last trading day (of
    `days_all`, the app trades' distinct days, as E / G) before the block's first day."""
    cal = sorted(set(days_all))
    d = np.asarray(list(days_rows))
    out = {}
    for b, lo, hi in BLOCKS:
        cut = [x for x in cal if x < lo][-EMBARGO]
        out[b] = (np.array([START <= x < cut for x in d]), np.array([lo <= x <= hi for x in d]))
    return out


# ================================================================================================ the universe
class Universe:
    def __init__(self):
        z = np.load(CACHE / "cands.npz")
        self.c = pd.DataFrame({k: z[k] for k in z.files if k != "P"})
        self.c["day"] = [date.fromordinal(int(x) + EPOCH) for x in self.c.dn]
        self.c["block"] = [block_of(d) for d in self.c.day]
        self.n = len(self.c)
        meta = json.loads((CACHE / "cands_meta.json").read_text())
        self.base_idx = np.asarray(meta["base_idx"], int)
        self.is_base = np.zeros(self.n, bool)
        self.is_base[self.base_idx] = True
        g = pd.read_parquet(GTRADES)
        g["day"] = pd.to_datetime(g["day"]).dt.date
        cb = self.c.iloc[self.base_idx]
        assert (g.und.values == cb.und.values).all() and (g.er.values == cb.er.values).all()
        assert (np.abs(g.net2.values - cb.app_s2_1.values) < 1e-6).all()
        self.g = g
        self.app = {("s2", 1): self.c.app_s2_1.values, ("s2", 2): self.c.app_s2_2.values,
                    ("1x", 1): self.c.app_1x_1.values, ("1x", 2): self.c.app_1x_2.values,
                    ("tk", 1): self.c.app_tk_1.values, ("tk", 2): np.full(self.n, np.nan)}
        self.days = np.asarray(list(self.c.day))
        self.blk = self.c.block.values
        self.sc = self.blk != ""
        self.F = cal_folds(g.day, self.days)
        self.Fb = cal_folds(g.day, g.day)
        # the fixed day list of the paired test: every T1 - T3 day with any candidate
        self.dlist = np.array(sorted(set(self.days[self.sc])))
        dpos = {d: k for k, d in enumerate(self.dlist)}
        self.dix = np.array([dpos.get(d, -1) for d in self.days])
        self.signs = np.random.default_rng(SEED).choice((-1.0, 1.0), size=(NFLIP, len(self.dlist)))
        # gate features: the app's trades take G's own joined row; other candidates join G's signal table on
        # (und, day, book minutes, entry row, side), as G did
        f = pd.read_parquet(GFEATS)
        f["day"] = pd.to_datetime(f["day"]).dt.date
        f = f.rename(columns={"entry_row": "er"})
        f["book"] = f["minutes"].astype(int)
        f["side"] = np.where(f["side"].astype(int) > 0, "C", "P")
        f = f.drop_duplicates(["und", "day", "book", "er", "side"])
        k = self.c[["und", "day", "book_unit", "er", "side"]].rename(columns={"book_unit": "book"}).merge(
            f[["und", "day", "book", "er", "side"] + list(GATE_COLS)], on=["und", "day", "book", "er", "side"], how="left")
        assert len(k) == self.n
        feat = k[list(GATE_COLS)].copy()
        own = g[list(GATE_COLS)].to_numpy(float)
        cand_base = feat.to_numpy(float)[self.base_idx]
        agree = np.all(np.isclose(own, cand_base, equal_nan=True), axis=1)
        self.feat_parity = dict(base=int(len(g)), same_row=int(agree.sum()), differ=int((~agree).sum()),
                                cand_joined=int(k[list(GATE_COLS)].notna().any(axis=1).sum()))
        feat.iloc[self.base_idx] = own
        self.feat = feat
        self.unit = self.c.g.values
        self.er_sig = self.c.er_sig.values
        self.xr1_app = self.c.xr1.values

    def take_nr(self) -> np.ndarray:
        return self.is_base.copy()

    def walk(self, xr1: np.ndarray, filled: np.ndarray, eligible: np.ndarray) -> np.ndarray:
        """The re-walk: taken mask under per-candidate 1x exit rows; only eligible candidates enter the walk."""
        idx = CW.walk_units(self.unit, self.er_sig, xr1, filled & eligible)
        m = np.zeros(self.n, bool)
        m[idx] = True
        return m

    def day_series(self, x: np.ndarray, mask: np.ndarray) -> np.ndarray:
        m = mask & self.sc & np.isfinite(x)
        return np.bincount(self.dix[m], weights=x[m], minlength=len(self.dlist))

    def p_flip(self, diff: np.ndarray) -> float:
        if not np.any(np.abs(diff) > 1e-9):
            return 1.0
        null = (self.signs @ np.abs(diff)) / len(diff)
        return float((1 + (null >= diff.mean()).sum()) / (NFLIP + 1))


# ================================================================================================ family E
class ENets:
    """E's grid, its primary 2x nets on the 1,296 (for ranking EWF and parity) and the grid neighbours."""

    def __init__(self):
        import r213esim as ES
        z = np.load(ECACHE / "enets.npz")
        self.vids = [str(v) for v in z["vids"]]
        self.ns2 = z["ns2"]
        self.grid = ES.grid()
        assert [g[0] for g in self.grid] == self.vids
        self.ix = {v: j for j, v in enumerate(self.vids)}
        self.shape = {g[0]: g[5] for g in self.grid}
        self._cells = {(f, gg["money"], gg["ix"], c): v for v, f, _, c, _, gg in self.grid}

    def neighbours(self, vid: str) -> list:
        _, fam, axes, cell, _, g = self.grid[self.ix[vid]]
        out = []
        for i in range(len(cell)):
            for st in (-1, 1):
                nb = cell[:i] + (cell[i] + st,) + cell[i + 1:]
                k = (fam, g["money"], g["ix"], nb)
                if k in self._cells:
                    out.append(self._cells[k])
        return out

    def rank(self, base2: np.ndarray, tr: np.ndarray, top: int = 2) -> list:
        """E's train_pick key by net, vectorised: (training win >= max(baseline's, 50%) and training net > baseline's,
        training net), ties to the earlier grid row (E's loop keeps the first of equal keys). Reads rows in `tr` only."""
        bw = float((base2[tr] > 0).mean())
        bs = float(np.nansum(base2[tr]))
        X = self.ns2[:, tr]
        f = np.isfinite(X)
        s = np.where(f, X, 0.0).sum(axis=1)
        n = f.sum(axis=1)
        w = (np.where(f, X, 0.0) > 0).sum(axis=1) / np.maximum(n, 1)
        ok = (n > 0) & (w >= max(bw, WIN_FLOOR) - 1e-12) & (s > bs)
        order = np.lexsort((np.arange(len(s)), -s, ~ok))
        order = [j for j in order if n[j] > 0]
        return [self.vids[j] for j in order[:top]]


# ================================================================================================ family G
def _gs():
    import r213gsearch as GS
    return GS


def gate_def(gid: str) -> dict:
    return {x["id"]: x for x in _gs().singles()}[gid]


def gate_thr(u: Universe, gid: str, b: str):
    """The gate's threshold for block b: G's `threshold` on the block's training trades (the app's 1,296)."""
    trb, _ = u.Fb[b]
    return _gs().threshold(gate_def(gid), u.g[trb])


def gate_keep(u: Universe, gid: str, b: str) -> np.ndarray:
    """True per candidate: the gate (block b's threshold) passes; a missing feature is taken (G's `keep`)."""
    return _gs().keep(gate_def(gid), u.feat, gate_thr(u, gid, b))


# ================================================================================================ family L
class LParts:
    """L's skip and size recipes: per block the cut (L's `variant`, unchanged), the app trades' stored test scores and every
    candidate's score (the refit, r213cl.py; R200's own per raw row)."""

    def __init__(self, u: Universe):
        import r213lstudy as LS
        self.LS = LS
        raw = LS.load_raw()
        self.tr = LS.load_trades(raw)
        assert (np.abs(self.tr.net2.values - u.app[("s2", 1)][u.base_idx]) < 1e-6).all()
        self.fits = pd.read_pickle(LS.CACHE / "fits.pkl")
        self.r2 = pd.read_pickle(LS.CACHE / "r200.pkl")
        self.lc = pd.read_pickle(CACHE / "lfits.pkl")
        self.u = u
        self._cache = {}
        # the refit's parity on the app trades joined to the same raw row as L
        ri_c = self.lc["cand_ri"][u.base_idx]
        same = ri_c == self.tr.ri.values
        par = {}
        for key, sc in self.lc["scores"].items():
            if key.startswith("R200"):
                continue
            st = self.fits[key]
            ti = np.asarray(st["test_i"], int)
            m = same[ti]
            par[key] = {mo: float(np.nanmax(np.abs(sc[mo][u.base_idx[ti]][m] - np.asarray(st["test_scores"][mo])[m])))
                        for mo in LS.MODELS}
        self.parity = dict(same_raw_row=int(same.sum()), other_raw_row=int((~same).sum()),
                           max_abs_on_same_row=max(max(v.values()) for v in par.values()), by_fit=par)

    def per(self, comp: str, shift: float | None = None) -> dict:
        """L's per-block dict (q, cut, lots of the app trades) for a skip / size component; shift = L's neighbour."""
        key = (comp, shift)
        if key in self._cache:
            return self._cache[key]
        if comp == "Z200":
            c = SIZE_Q if shift is None else shift
            per = self.LS.r200_variant(self.tr, self.r2, R200, c)
        else:
            ts, lab, model, use = (SKIPS.get(comp) or SIZES[comp])
            sh = 0.0 if shift is None else shift
            per = self.LS.variant(self.tr, self.fits, ts, lab, model, use, shift=sh)
        self._cache[key] = per
        return per

    def cand_scores(self, comp: str, b: str) -> np.ndarray:
        """Every candidate's block-b score: the app trades' stored L test scores (exactly L's), others the refit's."""
        u = self.u
        if comp == "Z200":
            s = np.array(self.lc["scores"][f"R200|{b}"], float)
            ri = self.tr.ri.values
            st = self.r2[f"{R200}|{b}"]["scores"]
            s[u.base_idx] = np.where(ri >= 0, st[np.maximum(ri, 0)], np.nan)
            return s
        ts, lab, model, _ = (SKIPS.get(comp) or SIZES[comp])
        s = np.array(self.lc["scores"][f"{ts}|{lab}|{b}"][model], float)
        st = self.fits[f"{ts}|{lab}|{b}"]
        sb = np.full(len(self.tr), np.nan)
        sb[np.asarray(st["test_i"], int)] = st["test_scores"][model]
        s[u.base_idx] = sb
        return s

    def lots(self, comp: str, shift: float | None = None) -> np.ndarray:
        """Per candidate in T1 - T3: skip -> 1 / 0, size -> 2 / 1 (unscored: 1 / 2), by the block's score and cut."""
        u = self.u
        per = self.per(comp, shift)
        use = (SKIPS.get(comp) or SIZES[comp])[3]
        out = np.zeros(u.n)
        for b in BN:
            te = u.blk == b
            s = self.cand_scores(comp, b)
            out[te] = self.LS.lots_for(use, s, per[b]["cut"])[te]
        return out

    def train_lots(self, comp: str, b: str) -> np.ndarray:
        """The block's skip / size on its training app trades (L's out-of-fold scores; unscored: taken / 2 lots), per
        candidate (non-base 0). Z200 has no out-of-fold score (not used in C-WF)."""
        u = self.u
        ts, lab, model, use = (SKIPS.get(comp) or SIZES[comp])
        r = self.fits[f"{ts}|{lab}|{b}"]
        s = np.full(len(self.tr), np.nan)
        s[np.asarray(r["train_i"], int)] = np.asarray(r["oof"][model], float)
        cut = self.per(comp)[b]["cut"]
        out = np.zeros(u.n)
        out[u.base_idx] = self.LS.lots_for(use, s, cut)
        return out


# ================================================================================================ the scorer
def pick(n1, n2, lots):
    lots = np.asarray(lots, float)
    if not np.isin(lots, (0.0, 1.0, 2.0)).all():
        raise ValueError("whole lots only: 0, 1 or 2")
    return np.where(lots == 2, n2, np.where(lots == 1, n1, 0.0))


def _win(x, lots, taken, size):
    if not taken.any():
        return None
    w1 = float((x[taken] > 0).mean())
    if not size:
        return w1
    two = taken & (lots >= 2)
    return min(w1, float((x[two] > 0).mean())) if two.any() else w1


def base_same(u: Universe, lots: np.ndarray, taken: np.ndarray, size: bool, cost: str = "s2") -> tuple:
    """The baseline at the same whole lots per candidate (NaN off the app's trades): 1 lot (a 1-lot row), or the app's
    trades with the row's count of 2-lot trades per block placed at random (exact expectation per trade). Returns
    (per-candidate baseline net, {block: share of 2-lot})."""
    n1, n2 = u.app[(cost, 1)], u.app[(cost, 2)]
    out = np.full(u.n, np.nan)
    pis = {}
    for b in BN:
        bm = (u.blk == b) & u.is_base
        if size:
            n_two = int((taken & (u.blk == b) & (lots == 2)).sum())
            pi = min(1.0, n_two / max(int(bm.sum()), 1))
        else:
            pi = 0.0
        pis[b] = pi
        out[bm] = (1.0 - pi) * n1[bm] + pi * n2[bm]
    return out, pis


def score(u: Universe, lots: np.ndarray, nets: dict, size: bool, xr1=None, with_p: bool = True,
          random_pct: bool = False) -> dict:
    """One row. lots: per candidate (0 / 1 / 2). nets: {(cost, k): per-candidate net at k whole lots (NaN = no fill)}.
    Per block at the primary: trades, per-lot win, net, the 1-lot baseline's win, the same-lots baseline's net, goal and
    Goal 65. Pooled: net, lots, net per lot, win, PF, max DD and the same-lots baseline's, payoff, breakeven win, 1x and
    ticks-only nets, the paired sign-flip p (and for a sizing row against 2 lots and 1 lot every trade)."""
    lots = np.asarray(lots, float)
    x2 = pick(nets[("s2", 1)], nets[("s2", 2)], lots)
    taken = (lots > 0) & np.isfinite(x2) & u.sc
    bsame, pis = base_same(u, lots, taken, size)
    row = {}
    goal = g65 = True
    for b in BN:
        m = u.blk == b
        t = taken & m
        bm = m & u.is_base
        w = _win(x2, lots, t, size)
        s = float(x2[t].sum())
        bw = float((u.app[("s2", 1)][bm] > 0).mean())
        bs = float(bsame[bm].sum())
        ok = bool(t.any() and w >= max(bw, WIN_FLOOR) - 1e-12 and s > bs + 1e-9)
        ok65 = bool(t.any() and w >= G65 - 1e-12 and s > 0)
        row.update({f"{b}_trades": int(t.sum()), f"{b}_two_lot": int((t & (lots == 2)).sum()),
                    f"{b}_win": None if w is None else round(w, 4), f"{b}_net": round(s), f"{b}_base_win": round(bw, 4),
                    f"{b}_base_net": round(bs), f"{b}_goal": ok, f"{b}_g65": ok65})
        x1 = pick(nets[("1x", 1)], nets[("1x", 2)], lots)
        t1 = (lots > 0) & np.isfinite(x1) & m
        row[f"{b}_net_1x"] = round(float(x1[t1].sum()))
        goal &= ok
        g65 &= ok65
    pl = (x2 / np.where(lots > 0, lots, 1))[taken]
    vn = x2[taken]
    wins, losses = pl[pl > 0], pl[pl < 0]
    payoff = float(wins.mean() / -losses.mean()) if len(wins) and len(losses) else None
    loss = -vn[vn < 0].sum()
    vd = u.day_series(x2, taken)
    bd = u.day_series(bsame, u.is_base)
    diff = vd - bd
    avg_l = float(lots[taken].sum() / max(taken.sum(), 1))
    x1 = pick(nets[("1x", 1)], nets[("1x", 2)], lots)
    xt = pick(nets[("tk", 1)], nets[("tk", 2)], lots)
    t1 = (lots > 0) & np.isfinite(x1) & u.sc
    tt = (lots > 0) & np.isfinite(xt) & u.sc
    row.update(goal=bool(goal), g65=bool(g65), trades=int(taken.sum()), lots=float(lots[taken].sum()),
               net=round(float(vn.sum())), net_per_lot=round(float(vn.sum() / max(avg_l, 1e-9))),
               base_net=round(float(np.nansum(bsame[u.is_base & u.sc]))),
               win=round(float((pl > 0).mean()), 4) if len(pl) else None,
               pf=round(float(vn[vn > 0].sum() / loss), 3) if loss > 0 else None,
               max_dd=round(RB.max_drawdown(vd)), base_max_dd=round(RB.max_drawdown(bd)),
               payoff=None if payoff is None else round(payoff, 3),
               be_win=None if payoff is None else round(1.0 / (1.0 + payoff), 4),
               net_1x=round(float(x1[t1].sum())),
               net_tk=round(float(xt[tt].sum())) if (not size or not (lots[tt] == 2).any()) and tt.sum() == taken.sum() else None,
               day_t=round(RB.day_t(diff), 3), p=u.p_flip(diff) if with_p else None,
               new_trades=int((taken & ~u.is_base).sum()), dropped_base=int((u.sc & u.is_base & ~taken).sum()),
               nofill=int(((lots > 0) & u.sc & ~np.isfinite(x2)).sum()),
               two_lot_share={b: round(v, 4) for b, v in pis.items()} if size else None)
    row["overlaps"] = overlaps(u, taken, xr1)
    row["dd_ok"] = bool(row["max_dd"] <= row["base_max_dd"])
    ws = [row[f"{b}_win"] for b in BN]
    row["min_win"] = min((w if w is not None else 0.0) for w in ws)
    row["pos_all"] = all(row[f"{b}_net"] > 0 for b in BN)
    row["beats_net_all"] = all(row[f"{b}_net"] > row[f"{b}_base_net"] for b in BN)
    if size and with_p:
        b2 = u.day_series(u.app[("s2", 2)], u.is_base)
        b1 = u.day_series(u.app[("s2", 1)], u.is_base)
        row["p_vs_2lot"] = u.p_flip(vd - b2)
        row["p_vs_1lot"] = u.p_flip(vd - b1)
        row["base2_net"] = round(float(np.nansum(u.app[("s2", 2)][u.is_base & u.sc])))
        if random_pct:
            row["random_pct"], row["random_mean"] = random_place(u, lots, taken, float(vn.sum()))
    return row


def random_place(u: Universe, lots, taken, row_net: float, n=N_RANDOM, seed=213) -> tuple:
    """The app's trades with the row's count of 2-lot trades per block placed at random (n draws, the rest 1 lot): the
    row's percentile among the draws' T1 - T3 totals and the draws' mean."""
    n1, n2 = u.app[("s2", 1)], u.app[("s2", 2)]
    tot = np.zeros(n)
    rng = np.random.default_rng(seed)
    for b in BN:
        bm = np.flatnonzero((u.blk == b) & u.is_base)
        n_two = min(int((taken & (u.blk == b) & (lots == 2)).sum()), len(bm))
        d = n2[bm] - n1[bm]
        base = float(n1[bm].sum())
        tot += np.array([base + d[rng.permutation(len(d))[:n_two]].sum() for _ in range(n)])
    return round(float((tot < row_net).mean()), 4), round(float(tot.mean()))


def overlaps(u: Universe, taken: np.ndarray, xr1) -> int:
    """Entries made while the row still held the unit's previous taken trade (signal row <= its 1x exit row): the app holds
    one a book. 0 for a re-walked row by construction."""
    if xr1 is None:
        return 0
    idx = np.flatnonzero(taken)
    n, prev = 0, None
    for i in idx:                                         # candidates are stored by unit, then signal row
        if prev is not None and u.unit[i] == u.unit[prev] and u.er_sig[i] <= xr1[prev]:
            n += 1
        prev = i
    return n
