"""R238 (PREREG_NN.md): a deep network (1-minute sequences + every table input) as the trade selector.

    python3 -I research/ai_trader/r238nn.py bank     # 1-minute channel bank -> ~/.cache/iraalgo/ai/seq_bank.npz
    python3 -I research/ai_trader/r238nn.py fit      # walk-forward networks + LightGBM scores -> nn_scores_<Y>.npz
    python3 -I research/ai_trader/r238nn.py run      # agent + tests for NN and ENS -> results/meta_nn.json, meta_ens.json

The sequence window ends at the decision minute and reads nothing after it (scramble test in test_r230.py). Signal
source: the index state; the option is bought by the strike rule. Paper research only. Plain-English notes, 9 Dec 2026.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r235meta as ME  # noqa: E402
import r236ind as IN  # noqa: E402
import r237lib as LB  # noqa: E402

DA = ME.DA
N = DA.N
WIN = 120
NCH = 14
SEEDS = (1, 2)
EPOCHS, PATIENCE, BATCH = 8, 2, 512


# ------------------------------------------------------------------------------------------------ the 1-minute channels
def _ff(x):
    return pd.Series(x).ffill().to_numpy()


def _dlog(x, scale, clip):
    f = _ff(x)
    with np.errstate(invalid="ignore", divide="ignore"):
        d = np.diff(np.log(f), prepend=np.nan) * scale
    return np.clip(np.nan_to_num(d, nan=0.0, posinf=0.0, neginf=0.0), -clip, clip)


def channels(own: dict, closes: list, vix: np.ndarray, flow: dict) -> np.ndarray:
    """(N, NCH) float32 for one index-session; row m uses minutes <= m only.
    own: close high low atm_iv straddle oi_c oi_p; closes: the five indices' closes (fixed order); flow: dC dP vol."""
    out = np.zeros((N, NCH), np.float32)
    for k, c in enumerate(closes):
        out[:, k] = _dlog(c, 1000.0, 10.0)
    cf = _ff(own["close"])
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:, 5] = np.clip(np.nan_to_num((own["high"] - own["low"]) / cf * 1000.0), 0, 10)
        out[:, 6] = _dlog(vix, 100.0, 5.0)
        out[:, 7] = np.clip(np.nan_to_num(np.diff(_ff(own["atm_iv"]), prepend=np.nan)), -3, 3)
        out[:, 8] = np.clip(np.nan_to_num(np.diff(_ff(own["straddle"]) / cf, prepend=np.nan) * 1000.0), -5, 5)
        vol = np.nan_to_num(flow["vol"])
        net = np.nan_to_num(flow["dC"]) - np.nan_to_num(flow["dP"])
        out[:, 9] = np.where(vol > 0, net / np.where(vol > 0, vol, 1), 0.0)
        rm = np.cumsum(vol) / np.arange(1, N + 1)
        out[:, 10] = np.clip(np.where(rm > 0, vol / np.where(rm > 0, rm, 1), 0.0), 0, 10)
        out[:, 11] = _dlog(np.where(own["oi_c"] > 0, own["oi_c"], np.nan), 100.0, 5.0)
        out[:, 12] = _dlog(np.where(own["oi_p"] > 0, own["oi_p"], np.nan), 100.0, 5.0)
    out[:, 13] = 1.0
    return out


def cmd_bank():
    G = {u: dict(np.load(DA.GRID / f"{u}.npz")) for u in DA.UNDS}
    pos = {u: {int(d): i for i, d in enumerate(G[u]["days"])} for u in DA.UNDS}
    vz = np.load(DA.GRID / "INDIAVIX.npz")
    vix = {int(d): r for d, r in zip(vz["days"], vz["close"])}
    FL = {u: dict(np.load(DA.GRID / f"flow_{u}.npz")) for u in DA.UNDS}
    fpos = {u: {int(d): i for i, d in enumerate(FL[u]["days"])} for u in DA.UNDS}
    nanrow = np.full(N, np.nan)
    keys, rows = [], []
    for u in DA.UNDS:
        for d, i in pos[u].items():
            if not G[u]["hasopt"][i]:
                continue
            own = {k: G[u][k][i] for k in ("close", "high", "low", "atm_iv", "straddle", "oi_c", "oi_p")}
            closes = [G[o]["close"][pos[o][d]] if d in pos[o] else nanrow for o in DA.UNDS]
            fl = {k: (FL[u][k][fpos[u][d]] if d in fpos[u] else nanrow) for k in ("dC", "dP", "vol")}
            ch = channels(own, closes, vix.get(d, nanrow), fl)
            rows.append(np.concatenate([np.zeros((WIN, NCH), np.float32), ch]))
            keys.append((DA.UNDS.index(u), d))
        print(u, len(rows), flush=True)
    np.savez(DA.C / "seq_bank.npz", bank=np.stack(rows), keys=np.array(keys, np.int64))


def window(bank: np.ndarray, row: np.ndarray, dm: np.ndarray) -> np.ndarray:
    """(B, NCH, WIN): the WIN minutes ending at each decision minute dm (padded rows before 09:15)."""
    idx = dm[:, None] + 1 + np.arange(WIN)[None, :]
    return np.ascontiguousarray(bank[row[:, None], idx].transpose(0, 2, 1))


# ------------------------------------------------------------------------------------------------ the network
def build_net(n_tab: int, n_strat: int, n_und: int):
    import torch
    import torch.nn as nn

    class Block(nn.Module):
        def __init__(self, ch, dil):
            super().__init__()
            self.pad = 2 * dil
            self.c1 = nn.Conv1d(ch, ch, 3, padding=self.pad, dilation=dil)
            self.c2 = nn.Conv1d(ch, ch, 3, padding=self.pad, dilation=dil)
            self.do = nn.Dropout(0.1)

        def forward(self, x):
            y = torch.relu(self.c1(x)[:, :, :-self.pad])        # causal: drop the right overhang
            y = self.do(torch.relu(self.c2(y)[:, :, :-self.pad]))
            return x + y

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.inp = nn.Conv1d(NCH, 48, 1)
            self.tcn = nn.Sequential(*[Block(48, d) for d in (1, 2, 4, 8, 16, 32)])
            self.es = nn.Embedding(n_strat, 8)
            self.eu = nn.Embedding(n_und, 4)
            self.tab = nn.Sequential(nn.Linear(n_tab, 256), nn.ReLU(), nn.Dropout(0.2), nn.Linear(256, 128), nn.ReLU(), nn.Dropout(0.2))
            self.fuse = nn.Sequential(nn.Linear(96 + 128 + 12, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 64), nn.ReLU())
            self.win = nn.Linear(64, 1)
            self.net = nn.Linear(64, 1)

        def forward(self, seq, tab, st, un):
            h = self.tcn(self.inp(seq))
            z = torch.cat([h[:, :, -1], h.mean(2), self.tab(tab), self.es(st), self.eu(un)], 1)
            z = self.fuse(z)
            return self.win(z).squeeze(1), self.net(z).squeeze(1)

    return Net()


def tab_prep(tr: pd.DataFrame, cols: list):
    A = tr[cols].to_numpy(np.float32)
    med = np.nan_to_num(np.nanmedian(A, 0))
    A = np.where(np.isfinite(A), A, med)
    lo, hi = np.percentile(A, 1, 0), np.percentile(A, 99, 0)
    A = np.clip(A, lo, hi)
    mu, sd = A.mean(0), A.std(0) + 1e-6
    return dict(med=med, lo=lo, hi=hi, mu=mu, sd=sd)


def tab_apply(df: pd.DataFrame, cols: list, st: dict) -> np.ndarray:
    A = df[cols].to_numpy(np.float32)
    A = np.where(np.isfinite(A), A, st["med"])
    return ((np.clip(A, st["lo"], st["hi"]) - st["mu"]) / st["sd"]).astype(np.float32)


def fit_predict_nn(tr, te, cols, bank, brow, seed: int):
    import torch
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(4)
    st = tab_prep(tr, cols)
    days = np.sort(tr.day.unique())
    vcut = days[int(len(days) * 0.9)]
    is_val = (tr.day >= vcut).to_numpy()

    def pack(df):
        return dict(tab=tab_apply(df, cols, st), row=brow[df.index.to_numpy()], dm=df.dm.to_numpy(np.int64),
                    st=df.strat_id.to_numpy(np.int64), un=df.und_id.to_numpy(np.int64),
                    y=df.y.to_numpy(np.float32), r=np.clip(df.net2.to_numpy(np.float32) / 1000.0, -3, 3))

    Ptr, Pte = pack(tr), pack(te)
    net = build_net(len(cols), len(IN.ALL_STRATS), len(DA.UNDS))
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    bce, hub = torch.nn.BCEWithLogitsLoss(), torch.nn.HuberLoss()

    def batch(P, ix):
        return (torch.from_numpy(window(bank, P["row"][ix], P["dm"][ix])), torch.from_numpy(P["tab"][ix]),
                torch.from_numpy(P["st"][ix]), torch.from_numpy(P["un"][ix]))

    def predict(P, ix=None):
        net.eval()
        ix = np.arange(len(P["y"])) if ix is None else ix
        out = []
        with torch.no_grad():
            for a in range(0, len(ix), 2048):
                w, _ = net(*batch(P, ix[a:a + 2048]))
                out.append(torch.sigmoid(w).numpy())
        return np.concatenate(out)

    tri, vai = np.where(~is_val)[0], np.where(is_val)[0]
    best, best_state, bad = 1e9, None, 0
    rng = np.random.default_rng(seed)
    for ep in range(EPOCHS):
        net.train()
        perm = rng.permutation(tri)
        for a in range(0, len(perm), BATCH):
            ix = perm[a:a + BATCH]
            w, r = net(*batch(Ptr, ix))
            loss = bce(w, torch.from_numpy(Ptr["y"][ix])) + 0.5 * hub(r, torch.from_numpy(Ptr["r"][ix]))
            opt.zero_grad()
            loss.backward()
            opt.step()
        pv = np.clip(predict(Ptr, vai), 1e-6, 1 - 1e-6)
        yv = Ptr["y"][vai]
        vl = float(-np.mean(yv * np.log(pv) + (1 - yv) * np.log(1 - pv)))
        print(f"   seed {seed} epoch {ep} val logloss {vl:.5f}", flush=True)
        if vl < best - 1e-5:
            best, bad = vl, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    net.load_state_dict(best_state)
    return predict(Ptr), predict(Pte)


def cmd_fit():
    import lightgbm as lgb
    import r230models as MO
    X, c236, c237 = LB.build_X()
    X["y"] = (X.net2 > 0).astype(float)
    z = np.load(DA.C / "seq_bank.npz")
    bank = z["bank"]
    kmap = {(int(u), int(d)): i for i, (u, d) in enumerate(z["keys"])}
    brow = np.array([kmap[(int(u), int(d))] for u, d in zip(X.und_id, X.day)])
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    for Y in ME.YEARS:
        tr, te = ME.train_split(X, Y, days_all)
        print(Y, len(tr), len(te), flush=True)
        ptr, pte = np.zeros(len(tr)), np.zeros(len(te))
        for s in SEEDS:
            a, b = fit_predict_nn(tr, te, c237, bank, brow, s)
            ptr += a / len(SEEDS)
            pte += b / len(SEEDS)
        m = lgb.LGBMClassifier(**MO.LGB).fit(tr[c236].to_numpy(float), tr.y.to_numpy())
        ltr, lte = m.predict_proba(tr[c236].to_numpy(float))[:, 1], m.predict_proba(te[c236].to_numpy(float))[:, 1]
        np.savez(DA.C / f"nn_scores_{Y}.npz", idx_tr=tr.index.to_numpy(), idx_te=te.index.to_numpy(), nn_tr=ptr, nn_te=pte,
                 lgb_tr=ltr, lgb_te=lte)
        print(Y, "auc nn", round(MO.auc(te.y.to_numpy(), pte), 4), "lgb", round(MO.auc(te.y.to_numpy(), lte), 4),
              "ens", round(MO.auc(te.y.to_numpy(), (pte + lte) / 2), 4), flush=True)


def cmd_run():
    X, _, c237 = LB.build_X()

    def scorer(kind):
        def f(tr, te, cols, Y):
            z = np.load(DA.C / f"nn_scores_{Y}.npz")
            assert (z["idx_tr"] == tr.index.to_numpy()).all() and (z["idx_te"] == te.index.to_numpy()).all()
            if kind == "nn":
                return z["nn_tr"], z["nn_te"]
            return (z["nn_tr"] + z["lgb_tr"]) / 2, (z["nn_te"] + z["lgb_te"]) / 2
        return f

    for kind in ("nn", "ens"):
        print("=====", kind, flush=True)
        ME.evaluate(X.copy(), c237, f"meta_{kind}", f"meta_{kind}_scored", strats=IN.ALL_STRATS, scorer=scorer(kind))


if __name__ == "__main__":
    {"bank": cmd_bank, "fit": cmd_fit, "run": cmd_run}[sys.argv[1]]()
