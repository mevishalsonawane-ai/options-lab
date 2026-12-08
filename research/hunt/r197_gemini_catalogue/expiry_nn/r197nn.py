"""R197 Suite B models (PREREG.md): a pure-NumPy residual MLP (d -> 48 -> 48 + skip -> 1), AUC, the day-cluster bootstrap
and the validation-chosen keep rule. Plain-English notes, 29 Nov 2026."""
from __future__ import annotations

import numpy as np

H = 48


def auc(y, s) -> float:
    """Rank AUC (ties averaged); NaN if one class is missing."""
    y, s = np.asarray(y, float), np.asarray(s, float)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    order = np.argsort(s, kind="mergesort")
    r = np.empty(len(s))
    ss = s[order]
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        r[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def boot_auc(y, s, days, n=2000, seed=197) -> dict:
    """AUC with a day-cluster bootstrap: 95% CI and one-sided p = share of draws <= 0.5."""
    y, s, days = np.asarray(y), np.asarray(s), np.asarray(days)
    base = auc(y, s)
    ud = np.unique(days)
    idx = {d: np.flatnonzero(days == d) for d in ud}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.choice(ud, len(ud), replace=True)
        j = np.concatenate([idx[d] for d in pick])
        a = auc(y[j], s[j])
        if np.isfinite(a):
            vals.append(a)
    v = np.array(vals)
    if not len(v):
        return dict(auc=base, lo=None, hi=None, p_le_half=None, n=int(len(y)))
    return dict(auc=round(base, 4), lo=round(float(np.quantile(v, 0.025)), 4), hi=round(float(np.quantile(v, 0.975)), 4),
                p_le_half=round(float((v <= 0.5).mean()), 4), n=int(len(y)))


class Scaler:
    def fit(self, X):
        self.med = np.nanmedian(X, axis=0)
        self.med = np.where(np.isfinite(self.med), self.med, 0.0)
        Z = np.where(np.isfinite(X), X, self.med)
        self.mu, self.sd = Z.mean(axis=0), Z.std(axis=0)
        self.sd = np.where(self.sd > 1e-9, self.sd, 1.0)
        return self

    def transform(self, X):
        Z = np.where(np.isfinite(X), X, self.med)
        return np.clip((Z - self.mu) / self.sd, -6, 6)


def _sig(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


class ResMLP:
    """d -> 48 (ReLU) -> 48 (ReLU) + the first layer's output (skip) -> 1 (sigmoid). BCE + L2, Adam."""

    def __init__(self, d, seed=0, l2=1e-3, lr=1e-3):
        rng = np.random.default_rng(seed)
        self.p = {"W1": rng.normal(0, np.sqrt(2.0 / d), (d, H)), "b1": np.zeros(H),
                  "W2": rng.normal(0, np.sqrt(2.0 / H), (H, H)), "b2": np.zeros(H),
                  "w3": rng.normal(0, np.sqrt(1.0 / H), H), "b3": np.zeros(1)}
        self.l2, self.lr, self.rng = l2, lr, rng
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0

    def forward(self, X, keep=False):
        p = self.p
        z1 = X @ p["W1"] + p["b1"]
        h1 = np.maximum(z1, 0)
        z2 = h1 @ p["W2"] + p["b2"]
        h2 = np.maximum(z2, 0) + h1
        out = h2 @ p["w3"] + p["b3"][0]
        if keep:
            return out, (X, z1, h1, z2, h2)
        return out

    def predict(self, X):
        return _sig(self.forward(X))

    def grads(self, X, y):
        out, (X, z1, h1, z2, h2) = self.forward(X, keep=True)
        n = len(y)
        g = (_sig(out) - y) / n
        p = self.p
        G = {"w3": h2.T @ g + self.l2 * p["w3"], "b3": np.array([g.sum()])}
        dh2 = np.outer(g, p["w3"])
        dz2 = dh2 * (z2 > 0)
        G["W2"] = h1.T @ dz2 + self.l2 * p["W2"]
        G["b2"] = dz2.sum(0)
        dh1 = dz2 @ p["W2"].T + dh2
        dz1 = dh1 * (z1 > 0)
        G["W1"] = X.T @ dz1 + self.l2 * p["W1"]
        G["b1"] = dz1.sum(0)
        return G

    def step(self, G, b1=0.9, b2=0.999, eps=1e-8):
        self.t += 1
        for k in self.p:
            self.m[k] = b1 * self.m[k] + (1 - b1) * G[k]
            self.v[k] = b2 * self.v[k] + (1 - b2) * G[k] ** 2
            mh = self.m[k] / (1 - b1 ** self.t)
            vh = self.v[k] / (1 - b2 ** self.t)
            self.p[k] = self.p[k] - self.lr * mh / (np.sqrt(vh) + eps)

    def fit(self, X, y, Xv, yv, epochs=300, batch=64, patience=30):
        best, best_p, wait = -1.0, None, 0
        for ep in range(epochs):
            perm = self.rng.permutation(len(y))
            for s in range(0, len(y), batch):
                j = perm[s:s + batch]
                self.step(self.grads(X[j], y[j]))
            a = auc(yv, self.predict(Xv))
            if np.isfinite(a) and a > best + 1e-6:
                best, best_p, wait = a, {k: v.copy() for k, v in self.p.items()}, 0
                self.best_epoch = ep
            else:
                wait += 1
                if wait >= patience:
                    break
        if best_p is not None:
            self.p = best_p
        self.best_val_auc = best
        return self


class Ensemble:
    def __init__(self, models):
        self.models = models

    def predict(self, X):
        return np.mean([m.predict(X) for m in self.models], axis=0)


def choose_keep(scores_val, net_val, qs) -> tuple:
    """(q, cut) with the highest validation net among 'keep score >= quantile q of the validation scores' (q = 0 keeps
    all; ties go to the smaller q)."""
    best = None
    for q in qs:
        cut = -np.inf if q == 0 else float(np.quantile(scores_val, q))
        net = float(np.sum(net_val[scores_val >= cut]))
        if best is None or net > best[2] + 1e-9:
            best = (q, cut, net)
    return best[0], best[1]
