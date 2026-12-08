"""R211 family C, the shared parts (PREREG_C.md sections 1 - 3): the trade universe (every R72 candidate the app's pricing
fills, with the app's 2,315 trades marked), the baseline's nets, E's exit nets and ranking, G's gate, L's sizing, and one
scorer for every row.

- Universe: `cands.npz` (r211cwalk.py), one row per candidate. The app's trades are `base_idx` (R202's order); their 1x /
  primary 2x / ticks-only 2x nets are G's `trades.parquet` (`net`, `net2`, `net2t`; equal to E's, checked).
- A row = lots per universe row (0 = not taken) and per-lot nets at 1x, ticks-only 2x and the primary 2x (NaN = no fill).
  `score` reads it per block against the baseline (the app's 2,315 trades at the primary) at the same average lots.

Signal source: the index (R72's breadth Donchian break); only the option is bought. Plain-English notes, 1 Dec 2026.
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
for p in (STUDY / "E", STUDY / "G", STUDY / "L", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
from research.validation import robust as RB  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r211/C").expanduser()
ECACHE = Path("~/.cache/iraalgo/r211/E").expanduser()
GTRADES = Path("~/.cache/iraalgo/r211/G/trades.parquet").expanduser()
GFEATS = Path("~/.cache/iraalgo/r211/G/feats.parquet").expanduser()
START = date(2024, 11, 20)
BLOCKS = (("T1", date(2025, 4, 1), date(2025, 12, 31)), ("T2", date(2026, 1, 1), date(2026, 6, 30)),
          ("T3", date(2026, 7, 1), date(2026, 11, 13)))
BN = tuple(b[0] for b in BLOCKS)
EMBARGO = 5
WIN_FLOOR = 0.60
COSTS = ("s2", "tk", "1x")
EXITS = {"V3": "E3|lock 1000/500 tgt none stop 30% time 45|1ITM",
         "L90": "E3|lock 1000/500 tgt none stop none time 90|1ITM",
         "L1590": "E3|lock 1500/1000 tgt none stop none time 90|1ITM"}
GATES = {"R20": "Q:f_ret5:ge:q20", "R33": "Q:f_ret5:ge:q33"}
GATE_NB = {"Q:f_ret5:ge:q20": ("Q:f_ret5:ge:q33",), "Q:f_ret5:ge:q33": ("Q:f_ret5:ge:q20", "Q:f_ret5:ge:q50")}
SIZES = {"SLR": ("raw", "r15", "lr", "size"), "SEN": ("raw", "r15", "ens", "size")}
EPOCH = date(1970, 1, 1).toordinal()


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
        g = pd.read_parquet(GTRADES)
        g["day"] = pd.to_datetime(g["day"]).dt.date
        c = self.c.iloc[self.base_idx]
        assert len(g) == len(self.base_idx)
        assert (g.und.values == c.und.values).all() and (np.array(list(g.day)) == np.array(list(c.day))).all()
        assert (g.er.values == c.er.values).all() and (g.er_sig.values == c.er_sig.values).all()
        assert (np.abs(g.net.values - c.net1.values) < 1e-6).all()
        self.g = g
        self.is_base = np.zeros(self.n, bool)
        self.is_base[self.base_idx] = True
        self.base = {k: np.full(self.n, np.nan) for k in COSTS}
        for k, col in (("s2", "net2"), ("tk", "net2t"), ("1x", "net")):
            self.base[k][self.base_idx] = g[col].to_numpy(float)
        self.days = np.asarray(list(self.c.day))
        self.blk = self.c.block.values
        self.F = cal_folds(g.day, self.days)          # folds on universe rows (the calendar of the app's trades)
        self.Fb = cal_folds(g.day, g.day)             # folds on the 2,315 (E's / G's)
        # gate features: G's candidate features joined on (und, day, er_sig, side); the app trades' own row where present
        f = pd.read_parquet(GFEATS)
        f["day"] = pd.to_datetime(f["day"]).dt.date
        f = f.rename(columns={"er": "er_sig"}).drop_duplicates(["und", "day", "er_sig", "side"])
        k = self.c[["und", "day", "er_sig", "side"]].merge(f, on=["und", "day", "er_sig", "side"], how="left")
        assert len(k) == self.n
        self.feat = k
        for col in ("f_ret5",):
            a, b = k[col].to_numpy(float)[self.base_idx], g[col].to_numpy(float)
            assert np.allclose(a, b, equal_nan=True), col

    def base_lots(self) -> np.ndarray:
        return np.where(self.is_base & (self.blk != ""), 1.0, 0.0)


# ================================================================================================ the scorer
def _win(x, L, taken, size):
    if not taken.any():
        return None
    w1 = float((x[taken] > 0).mean())
    if not size:
        return w1
    two = taken & (L >= 2)
    return min(w1, float((x[two] > 0).mean())) if two.any() else w1


def overlaps(u: Universe, take: np.ndarray, xr: np.ndarray | None) -> int:
    """Entries made while the row still held the previous taken trade of the same index that day (E's count)."""
    if xr is None:
        return 0
    c = u.c
    idx = np.flatnonzero(take)
    o = idx[np.lexsort((c.er.values[idx], c.dn.values[idx], c.und.values[idx]))]
    n, prev = 0, None
    for i in o:
        if prev is not None and c.und.values[i] == c.und.values[prev] and c.dn.values[i] == c.dn.values[prev] \
                and c.er.values[i] < xr[prev]:
            n += 1
        prev = i
    return n


def score(u: Universe, lots: np.ndarray, nets: dict, size: bool = False, with_p: bool = True, xr=None) -> dict:
    """One row over the universe. lots: per universe row (0 = not taken). nets: {'s2' / 'tk' / '1x': per-lot nets (NaN = no
    fill)}. Per block: trades, per-lot win, net, the baseline at the same average lots, goal. Pooled at the primary: net,
    lots, net per lot, PF, max DD (and the baseline's at the same lots), payoff, breakeven win, the paired one-sided
    sign-flip p over every T1 - T3 day with a baseline or a row trade."""
    lots = np.asarray(lots, float)
    blk = u.blk
    row, goal = {}, {k: True for k in COSTS}
    vparts, bparts = [], []
    for b in BN:
        m = blk == b
        bm = m & u.is_base
        x2 = np.asarray(nets["s2"], float)
        tk_ = m & (lots > 0) & np.isfinite(x2)
        bl = float(lots[tk_].sum() / max(tk_.sum(), 1)) if size else 1.0
        for k in COSTS:
            x = np.asarray(nets[k], float)
            taken = m & (lots > 0) & np.isfinite(x)
            w = _win(x, lots, taken, size)
            s = float((x[taken] * lots[taken]).sum())
            base = u.base[k][bm]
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
                vparts.append(pd.Series(x[taken] * lots[taken], index=u.days[taken]))
                bparts.append(pd.Series(base * bl, index=u.days[bm]))
        row[f"{b}_avg_lots"] = round(bl, 4)
    for k in COSTS:
        row["goal" if k == "s2" else f"goal_{k}"] = bool(goal[k])
    vd = pd.concat(vparts).groupby(level=0).sum()
    bd = pd.concat(bparts).groupby(level=0).sum()
    alld = vd.index.union(bd.index).sort_values()
    vd, bd = vd.reindex(alld, fill_value=0.0), bd.reindex(alld, fill_value=0.0)
    sc = blk != ""
    x2 = np.asarray(nets["s2"], float)
    taken = sc & (lots > 0) & np.isfinite(x2)
    pl = x2[taken]
    vn = pl * lots[taken]
    wins, losses = pl[pl > 0], pl[pl < 0]
    payoff = float(wins.mean() / -losses.mean()) if len(wins) and len(losses) else None
    loss = -vn[vn < 0].sum()
    diff = (vd - bd).to_numpy(float)
    for k in COSTS:
        xx = np.asarray(nets[k], float)
        t = sc & (lots > 0) & np.isfinite(xx)
        row[f"net_{k}"] = round(float((xx[t] * lots[t]).sum()))
    avg_l = lots[taken].sum() / max(taken.sum(), 1)
    row.update(trades=int(taken.sum()), lots=float(lots[taken].sum()),
               net_per_lot=round(float(vn.sum() / max(avg_l, 1e-9))),
               net_per_lot_trade=round(float(vn.sum() / max(lots[taken].sum(), 1e-9)), 1),
               win=round(float((pl > 0).mean()), 4) if len(pl) else None,
               pf=round(float(vn[vn > 0].sum() / loss), 3) if loss > 0 else None,
               max_dd=round(RB.max_drawdown(vd)), base_max_dd=round(RB.max_drawdown(bd)),
               payoff=None if payoff is None else round(payoff, 3),
               be_win=None if payoff is None else round(1.0 / (1.0 + payoff), 4),
               days=int(len(diff)), day_t=round(RB.day_t(diff), 3),
               p=(float(RB.sign_flip_p(diff)) if np.any(np.abs(diff) > 1e-9) else 1.0) if with_p else None,
               overlaps=overlaps(u, taken, xr),
               new_trades=int((taken & ~u.is_base).sum()), dropped_base=int((sc & u.is_base & ~taken).sum()))
    row["dd_ok"] = bool(row["max_dd"] <= row["base_max_dd"])
    row["min_win"] = min((row[f"{b}_win_s2"] or 0.0) for b in BN)
    return row


def train_key(u: Universe, lots: np.ndarray, x2: np.ndarray, tr: np.ndarray, size: bool) -> tuple:
    """(training goal met, training net per lot) on the training rows `tr` of the universe, against the training baseline
    at the same average lots (the C-WF ranking key; reads training rows only)."""
    t = tr & (lots > 0) & np.isfinite(x2)
    if not t.any():
        return (False, -1e18)
    bl = float(lots[t].sum() / t.sum()) if size else 1.0
    base = u.base["s2"][tr & u.is_base]
    w = _win(x2, lots, t, size)
    s = float((x2[t] * lots[t]).sum())
    ok = w >= max(float((base > 0).mean()), WIN_FLOOR) - 1e-12 and s > float(base.sum()) * bl
    return (bool(ok), s / bl)


# ================================================================================================ family E
class ENets:
    """E's grid and its nets on the 2,315 (E's caches, the primary and ticks-only), for ranking and parity."""

    def __init__(self):
        import r211esim as ES
        a, s = np.load(ECACHE / "enets_std.npz"), np.load(ECACHE / "enets_slip2.npz")
        self.vids = [str(v) for v in a["vids"]]
        assert self.vids == [str(v) for v in s["vids"]]
        self.n1, self.ntk, self.ns2 = a["n1"], a["ntk"], s["ns2"]
        self.grid = ES.grid()
        assert [g[0] for g in self.grid] == self.vids
        self.ix = {v: j for j, v in enumerate(self.vids)}
        self.shape = {g[0]: g[5] for g in self.grid}

    def neighbours(self, vid: str) -> list:
        _, fam, axes, cell, _, g = self.grid[self.ix[vid]]
        cells = {(f, gg["money"], c): v for v, f, _, c, _, gg in self.grid}
        out = []
        for i in range(len(cell)):
            for st in (-1, 1):
                nb = cell[:i] + (cell[i] + st,) + cell[i + 1:]
                if (fam, g["money"], nb) in cells:
                    out.append(cells[(fam, g["money"], nb)])
        return out

    def rank(self, base2: np.ndarray, tr: np.ndarray) -> list:
        """Every E shape ranked on the training rows (of the 2,315) by E's train_pick key: (training goal met, net)."""
        bw = float((base2[tr] > 0).mean())
        bs = float(base2[tr].sum())
        X = self.ns2[:, tr]
        f = np.isfinite(X)
        s = np.where(f, X, 0.0).sum(axis=1)
        n = f.sum(axis=1)
        w = np.where(n > 0, (np.where(f, X, 0.0) > 0).sum(axis=1) / np.maximum(n, 1), -1.0)
        ok = (n > 0) & (w >= max(bw, WIN_FLOOR) - 1e-12) & (s > bs)
        keys = sorted(((bool(ok[j]), float(s[j]), -j) for j in range(len(self.vids)) if n[j] > 0), reverse=True)
        return [self.vids[-k[2]] for k in keys]


def needed_shapes(E: ENets, u: Universe) -> tuple[list, dict]:
    """The exit shapes C prices on the candidates: the three fixed locks, their one-step neighbours, E-WF's rank 1 and 2
    per block, and APPX (the app's exit in E's engine, for the twins)."""
    base2 = u.g.net2.to_numpy(float)
    wf = {b: E.rank(base2, tr)[:2] for b, (tr, _) in u.Fb.items()}
    v = list(EXITS.values())
    for x in EXITS.values():
        v += E.neighbours(x)
    for b in BN:
        v += wf[b]
    v = list(dict.fromkeys(v)) + ["APPX"]
    return v, wf


# ================================================================================================ family G
def gate_lots(u: Universe, gid: str, rows_take: np.ndarray | None = None) -> np.ndarray:
    """1 / 0 per universe row: the gate passes, with each block's threshold from that block's training trades (the app's
    2,315, G's threshold); rows outside the blocks take the T1 threshold only for training use (pre-T1 rows: T1's)."""
    import r211gsearch as GS
    g = {x["id"]: x for x in GS.singles()}[gid]
    out = np.zeros(u.n)
    for b, (trb, _) in u.Fb.items():
        thr = GS.threshold(g, u.g[trb])
        k = GS.keep(g, u.feat, thr)
        te = u.blk == b
        out[te] = k[te].astype(float)
    return out


def gate_thresholds(u: Universe, gid: str) -> dict:
    import r211gsearch as GS
    g = {x["id"]: x for x in GS.singles()}[gid]
    return {b: float(GS.threshold(g, u.g[trb])) for b, (trb, _) in u.Fb.items()}


def gate_train_lots(u: Universe, gid: str, b: str) -> np.ndarray:
    """The block's gate (its threshold) applied to every universe row (for the block's training-span key)."""
    import r211gsearch as GS
    g = {x["id"]: x for x in GS.singles()}[gid]
    trb, _ = u.Fb[b]
    return GS.keep(g, u.feat, GS.threshold(g, u.g[trb])).astype(float)
