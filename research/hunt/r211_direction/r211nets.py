"""R211 networks (PREREG.md section 5): M4-DEEP (6 hidden layers) and M5-SEQ (convolutions + GRU over the last 120
minutes, joined with the tabular inputs). PyTorch on CPU. Plain-English notes, 1 Dec 2026.

Both are trained the same way: AdamW, batch 1,024, at most 30 epochs, early stopping (patience 4) on the log loss of the
latest 15% of the training DAYS (whole days, chronological), the best epoch's weights kept; an average of 3 seeds.
"""
from __future__ import annotations

import io
import math

import numpy as np
import torch
from torch import nn

import r211cfg as K

import os

torch.set_num_threads(int(os.environ.get("R211_THREADS", "4")))


# ================================================================================================ inputs
class Prep:
    """Clip each column to the training rows' 0.5% / 99.5% quantiles, standardise, NaN -> 0 plus a missing flag for
    columns with missing values in the training rows (R209's Amendment A, also used by M1 / M2)."""

    def fit(self, X: np.ndarray):
        X = np.asarray(X, dtype=np.float64)
        with np.errstate(all="ignore"):
            self.lo = np.nanquantile(X, K.CLIP_Q[0], axis=0)
            self.hi = np.nanquantile(X, K.CLIP_Q[1], axis=0)
            Z = np.clip(X, self.lo, self.hi)
            self.mu = np.nanmean(Z, axis=0)
            self.sd = np.nanstd(Z, axis=0)
        self.lo, self.hi = np.nan_to_num(self.lo), np.nan_to_num(self.hi)
        self.mu = np.nan_to_num(self.mu)
        self.sd = np.where(np.isfinite(self.sd) & (self.sd > 0), self.sd, 1.0)
        self.flag = np.isnan(X).any(axis=0)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        miss = np.isnan(X[:, self.flag]).astype(np.float32)
        Z = (np.clip(X, self.lo, self.hi) - self.mu) / self.sd
        Z = np.nan_to_num(Z).astype(np.float32)
        return np.concatenate([Z, miss], axis=1)

    def state(self) -> dict:
        return {k: getattr(self, k).tolist() for k in ("lo", "hi", "mu", "sd", "flag")}


class SeqPrep:
    """Per-channel mean / standard deviation of the training sequences (a sample of rows), clipped to +-10."""

    def fit(self, S: np.ndarray, rng: np.random.Generator):
        k = rng.choice(len(S), min(len(S), 20000), replace=False)
        x = S[k].astype(np.float32).reshape(-1, S.shape[2])
        self.mu = x.mean(axis=0)
        sd = x.std(axis=0)
        self.sd = np.where(sd > 0, sd, 1.0).astype(np.float32)
        return self

    def __call__(self, S: np.ndarray) -> torch.Tensor:
        x = (S.astype(np.float32) - self.mu) / self.sd
        return torch.from_numpy(np.clip(x, -10, 10))


# ================================================================================================ networks
class DeepMLP(nn.Module):
    def __init__(self, nin: int, hidden=K.DEEP["hidden"], dropout=K.DEEP["dropout"]):
        super().__init__()
        layers, d = [], nin
        for h in hidden:
            layers += [nn.Linear(d, h), nn.BatchNorm1d(h), nn.GELU(), nn.Dropout(dropout)]
            d = h
        layers.append(nn.Linear(d, 1))
        self.net = nn.Sequential(*layers)

    def forward(self, x, s=None):
        return self.net(x).squeeze(-1)


class SeqNet(nn.Module):
    def __init__(self, nch: int, ntab: int, cfg=K.SEQ):
        super().__init__()
        convs, c = [], nch
        for out, k, dil in cfg["conv"]:
            convs += [nn.Conv1d(c, out, k, padding=dil * (k - 1) // 2, dilation=dil), nn.BatchNorm1d(out), nn.GELU()]
            c = out
        self.conv = nn.Sequential(*convs)
        self.pool = nn.MaxPool1d(cfg["pool"])                    # Amendment B: 120 -> 30 steps before the GRU
        self.gru = nn.GRU(c, cfg["gru"], batch_first=True)
        tl, d = [], ntab
        for h in cfg["tab"]:
            tl += [nn.Linear(d, h), nn.BatchNorm1d(h), nn.GELU(), nn.Dropout(cfg["dropout"])]
            d = h
        self.tab = nn.Sequential(*tl)
        hl, d = [], cfg["gru"] + d
        for h in cfg["head"]:
            hl += [nn.Linear(d, h), nn.GELU(), nn.Dropout(cfg["dropout"])]
            d = h
        hl.append(nn.Linear(d, 1))
        self.head = nn.Sequential(*hl)

    def forward(self, x, s):
        z = self.pool(self.conv(s.transpose(1, 2))).transpose(1, 2)        # (b, T / pool, c)
        _, h = self.gru(z)
        return self.head(torch.cat([h[-1], self.tab(x)], dim=1)).squeeze(-1)


# ================================================================================================ training
def val_split(days: np.ndarray) -> np.ndarray:
    """True for rows in the latest val_frac of the training days (whole days)."""
    u = np.unique(days)
    cut = u[int(math.floor(len(u) * (1 - K.DEEP["val_frac"])))]
    return days >= cut


def _batches(n, bs, rng=None):
    idx = rng.permutation(n) if rng is not None else np.arange(n)
    for i in range(0, n, bs):
        yield idx[i:i + bs]


def _predict(model, X, S, sp, bs=4096) -> np.ndarray:
    model.eval()
    out = []
    with torch.no_grad():
        for b in _batches(len(X), bs):
            xb = torch.from_numpy(X[b])
            sb = sp(S[b]) if S is not None else None
            out.append(torch.sigmoid(model(xb, sb)).numpy())
    return np.concatenate(out) if out else np.zeros(0)


def train_one(kind: str, Xtr, ytr, dtr, Str, seed: int, log=print) -> tuple[nn.Module, dict]:
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    va = val_split(dtr)
    sp = SeqPrep().fit(Str[~va], rng) if Str is not None else None
    model = DeepMLP(Xtr.shape[1]) if kind == "DEEP" else SeqNet(Str.shape[2], Xtr.shape[1])
    opt = torch.optim.AdamW(model.parameters(), lr=K.DEEP["lr"], weight_decay=K.DEEP["wd"])
    lossf = nn.BCEWithLogitsLoss()
    tr = np.flatnonzero(~va)
    vi = np.flatnonzero(va)
    yt = torch.from_numpy(ytr.astype(np.float32))
    best, best_state, bad, hist = math.inf, None, 0, []
    for ep in range(K.DEEP["epochs"]):
        model.train()
        for b in _batches(len(tr), K.DEEP["batch"], rng):
            ix = tr[b]
            if len(ix) < 2:
                continue
            xb = torch.from_numpy(Xtr[ix])
            sb = sp(Str[ix]) if Str is not None else None
            opt.zero_grad()
            loss = lossf(model(xb, sb), yt[ix])
            loss.backward()
            opt.step()
        pv = _predict(model, Xtr[vi], Str[vi] if Str is not None else None, sp)
        pv = np.clip(pv, 1e-6, 1 - 1e-6)
        yv = ytr[vi]
        vl = float(-np.mean(yv * np.log(pv) + (1 - yv) * np.log(1 - pv)))
        hist.append(vl)
        log(f"    {kind} seed {seed} epoch {ep + 1} val logloss {vl:.5f}")
        if vl < best - 1e-6:
            best, bad = vl, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= K.DEEP["patience"]:
                break
    model.load_state_dict(best_state)
    meta = {"seed": seed, "epochs_run": len(hist), "best_epoch": int(np.argmin(hist)) + 1, "val_logloss": hist,
            "seq_mu": sp.mu.tolist() if sp else None, "seq_sd": sp.sd.tolist() if sp else None}
    model._sp = sp
    return model, meta


def fit_predict(kind: str, Xtr, ytr, dtr, Str, Xpreds: list, Spreds: list, log=print):
    """Train 3 seeds; return (list of mean probabilities for each prediction set, models, metas)."""
    outs = [np.zeros(len(x)) for x in Xpreds]
    models, metas = [], []
    for s in K.DEEP["seeds"]:
        m, meta = train_one(kind, Xtr, ytr, dtr, Str, s, log)
        for j, (x, sq) in enumerate(zip(Xpreds, Spreds)):
            outs[j] += _predict(m, x, sq, m._sp) / len(K.DEEP["seeds"])
        models.append(m)
        metas.append(meta)
    return outs, models, metas


def state_bytes(model: nn.Module, half: bool = True) -> bytes:
    sd = {k: (v.half() if half and v.is_floating_point() else v) for k, v in model.state_dict().items()}
    buf = io.BytesIO()
    torch.save(sd, buf)
    return buf.getvalue()
