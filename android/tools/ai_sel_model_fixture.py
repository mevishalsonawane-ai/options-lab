"""The AI selector's model assets and parity fixtures (research R249 / R250: a frozen LightGBM blend, 3 classifiers + 3 regressors),
for the engine's AiSelModel.kt and AiSelModelTest. It reads a frozen folder as research/ai_trader/r249forward.py `save` wrote it:

    clf_<i>.txt, reg_<i>.txt   LightGBM text models, i = 0 .. seeds - 1 (binary: predict = sigmoid of the trees' sum; huber: the sum)
    train_scores.npz           `pa`, `ea`: the SORTED training predictions of the mean probability and of the mean regressor output
    meta.json                  cols (the inputs in the model's order), thr (the threshold), top, seeds, rows

and the research's scoring (r249forward.raw / score): p = the classifiers' mean, ev = the regressors' mean,
score = (searchsorted(pa, p, "right") / len(pa) + searchsorted(ea, ev, "right") / len(ea)) / 2, taken when score >= thr.

Run each with `python3 -I` (lightgbm and numpy only; no research code, no research data):

    python3 -I android/tools/ai_sel_model_fixture.py pack ~/.cache/iraalgo/ai/frozen_r249 android/app/src/main/assets/aisel
    python3 -I android/tools/ai_sel_model_fixture.py rows ~/.cache/iraalgo/ai/frozen_r249 400 | gzip -n -9 \
        > android/engine/src/test/resources/aisel/model_rows.json.gz
    python3 -I android/tools/ai_sel_model_fixture.py tiny <scratch>/tiny_frozen
    python3 -I android/tools/ai_sel_model_fixture.py pack <scratch>/tiny_frozen android/engine/src/test/resources/aisel/tiny
    python3 -I android/tools/ai_sel_model_fixture.py rows <scratch>/tiny_frozen 300 | gzip -n -9 \
        > android/engine/src/test/resources/aisel/tiny_rows.json.gz
    python3 -I android/tools/ai_sel_model_fixture.py decisions > android/engine/src/test/resources/aisel/decisions.json

pack <frozen_dir> <out_dir>: writes aisel.bin and aisel.json. Nothing here knows the number of inputs, trees or leaves: a folder
with another shape packs the same way. The text models are parsed here (thresholds and leaf values are the text's own 17-digit
numbers, read back to the same doubles); categorical splits, linear trees, more than one class and an averaged output are
refused. Before anything is written the packed arrays are re-read from the bytes and walked in Python on the `rows` fixture's
inputs: every booster's raw sum must equal Booster.predict(raw_score=True) exactly, and p / ev must match Booster.predict to 1e-15.

    aisel.bin (little-endian; T trees, N split nodes, L = N + T leaves, R training rows; the offsets are in aisel.json's `layout`):
      int32   root[T]      each tree's first node: >= 0 a split node, < 0 the leaf ~v (a tree that is one leaf); the boosters'
                           trees follow each other in aisel.json's `boosters` order
      int32   feature[N]   the input a node reads
      int32   left[N], right[N]   where it goes: >= 0 a later split node, < 0 the leaf ~v (all indices are whole-file ones)
      uint8   flags[N]     bit 0: a missing value goes left; bits 1-2: what counts as missing (0 nothing, 1 zero, 2 NaN);
                           then zero bytes up to the next multiple of 8
      float64 split[N]     left when value <= split
      float64 leaf[L]      leaf values (LightGBM has already multiplied the learning rate in)
      float64 pa[R], ea[R] the two sorted score tables

    aisel.json: format ("aisel-1"), source (the folder's name), features, threshold, top, rows, boosters (name, kind "clf" /
    "reg", sigmoid, trees), trees, nodes, leaves, layout (name, type, n, offset), bytes and the sha256 of aisel.bin.

rows <frozen_dir> [n]: prints the test fixture (n rows, default 400, plus 6 fixed ones: all NaN, all 0.0, all -0.0, all 1e300, all
-1e300, NaN and 0.0 alternating), with meta.json's cols and thr. The inputs are made WITHOUT research data, from a fixed seed:
each cell is one of a split threshold of that input taken from the model exactly, the double just under / over one, a threshold
moved by a large step, 0.0, -0.0, a value in LightGBM's zero band (|v| <= 1e-35f), a random normal, NaN (about 15%), or +-1e300.
With each row: LightGBM's own p and ev (Booster.predict, averaged as the research does), the score, `takes`, and `tie` (a table
value within 1e-15 of p: there the last digit of exp decides the rank, so the test holds the score through scoreOf(p, ev)
instead). Floats are written by repr (they read back to the same doubles); NaN is null.

tiny <out_dir>: writes a small frozen folder in the same layout that no training made: 2 seeds, 5 inputs, hand-rolled trees of
1 to 7 leaves with every decision type LightGBM has for numerical splits (missing None / Zero / NaN, each with default left and
right) and thresholds on and around zero. LightGBM itself loads these text models, so the fixture's expected values are still
LightGBM's own. The real model has no "zero is missing" split; this is what holds that path to LightGBM.

decisions: one split node as LightGBM itself answers it (a two-leaf text model, Booster.predict): for 7 split values on and around
zero and the 6 numerical decision types, which of 20 input values (NaN, the zeros, the zero band and its edges, values either
side of the split, +-1e300) go left. `flags` is the decision type as aisel.bin stores it (decision_type >> 1).

What LightGBM does with one input at one node (tree.h NumericalDecision, and the dense-row reader in front of it), as measured
on hand-written models on 11 Dec 2026 with lightgbm 4.7.0 and repeated in `walk` below:
  - an input with |v| <= 1e-35f (1.0000000180025095e-35) is read as 0.0 before any tree sees it (so -1e-35f does NOT go left at
    a split of -1e-35f, although -1e-35f <= -1e-35f);
  - NaN at a node whose missing type is not NaN is read as 0.0;
  - missing type Zero and the value is 0.0, or missing type NaN and the value is NaN: the node's default side;
  - otherwise left when value <= split.

Plain-English notes, 11 Dec 2026.
"""
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

FORMAT = "aisel-1"
KZERO = float(np.float32(1e-35))            # LightGBM's kZeroThreshold
SEED = 249
ROWS = 400
IDENTITY = ("regression", "regression_l1", "huber", "fair", "quantile")     # objectives whose prediction is the raw sum


# ------------------------------------------------------------------------------------------------ reading a text model
def parse_text(text: str) -> dict:
    """One LightGBM text model: its header and its trees, numbers as the text has them."""
    head, _, rest = text.partition("\nTree=")
    assert rest, "no trees"
    hdr = dict(line.split("=", 1) for line in head.splitlines() if "=" in line)
    assert hdr.get("num_class") == "1" and hdr.get("num_tree_per_iteration") == "1", "one output per iteration only"
    assert "average_output" not in head.splitlines(), "an averaged output (random forest) is not supported"
    obj = hdr["objective"].split()
    if obj[0] == "binary":
        assert obj[1:] == ["sigmoid:1"], f"binary objective with {obj[1:]}: only sigmoid:1 is supported"
        sigmoid = True
    else:
        assert obj[0] in IDENTITY and "sqrt" not in obj, f"objective {obj} is not supported"
        sigmoid = False
    body = ("Tree=" + rest).split("\nend of trees")[0]
    trees = []
    for block in body.split("Tree=")[1:]:
        kv = dict(line.split("=", 1) for line in block.splitlines()[1:] if "=" in line)
        n = int(kv["num_leaves"])
        assert int(kv["num_cat"]) == 0, "categorical splits are not supported"
        assert int(kv.get("is_linear", "0")) == 0, "linear trees are not supported"
        leaf = [float(v) for v in kv["leaf_value"].split()]
        assert len(leaf) == n and all(math.isfinite(v) for v in leaf)
        t = dict(leaf=leaf, feature=[], split=[], dtype=[], left=[], right=[])
        if n > 1:
            t.update(feature=[int(v) for v in kv["split_feature"].split()], split=[float(v) for v in kv["threshold"].split()],
                     dtype=[int(v) for v in kv["decision_type"].split()], left=[int(v) for v in kv["left_child"].split()],
                     right=[int(v) for v in kv["right_child"].split()])
            assert all(len(t[k]) == n - 1 for k in ("feature", "split", "dtype", "left", "right"))
            assert all(d & 1 == 0 for d in t["dtype"]), "categorical splits are not supported"
            assert all((d >> 2) & 3 in (0, 1, 2) and d < 16 for d in t["dtype"]), "unknown decision type"
            # (11 Dec 2026: +inf is a real split - "is this input known?": every number goes left, a missing one by the node's
            # default. R250's model has one, on sd_sup_dist. Only NaN and -inf are refused; the engine's check is the same.)
            assert all(not math.isnan(v) and v != -math.inf for v in t["split"])
            for i in range(n - 1):
                for c in (t["left"][i], t["right"][i]):
                    assert i < c < n - 1 or 0 <= ~c < n, "a child must be a later node or a leaf"
        trees.append(t)
    return dict(features=int(hdr["max_feature_idx"]) + 1, sigmoid=sigmoid, trees=trees)


def load(folder: Path) -> dict:
    """The frozen folder: meta, the two tables, the parsed text models and LightGBM's own boosters."""
    import lightgbm as lgb
    meta = json.load(open(folder / "meta.json"))
    z = np.load(folder / "train_scores.npz")
    pa, ea = np.asarray(z["pa"], dtype=np.float64), np.asarray(z["ea"], dtype=np.float64)
    assert pa.ndim == 1 and pa.shape == ea.shape == (meta["rows"],) and len(pa) > 0, "the tables are not meta.json's rows"
    assert np.isfinite(pa).all() and np.isfinite(ea).all() and (np.diff(pa) >= 0).all() and (np.diff(ea) >= 0).all(), "tables not sorted"
    names = [f"{kind}_{i}" for kind in ("clf", "reg") for i in range(meta["seeds"])]
    parsed = {n: parse_text((folder / f"{n}.txt").read_text()) for n in names}
    for n, m in parsed.items():
        assert m["features"] == len(meta["cols"]), f"{n} has {m['features']} inputs, meta.json {len(meta['cols'])}"
        assert m["sigmoid"] == n.startswith("clf"), f"{n}: a classifier must be binary, a regressor must not be"
        assert all(0 <= f < m["features"] for t in m["trees"] for f in t["feature"])
    return dict(folder=folder, meta=meta, pa=pa, ea=ea, names=names, parsed=parsed,
                boosters={n: lgb.Booster(model_file=str(folder / f"{n}.txt")) for n in names})


# ------------------------------------------------------------------------------------------------ packing
def layout(T: int, N: int, R: int) -> tuple[list, int]:
    """The sections of aisel.bin in order, each at a multiple of its item size, and the file's size."""
    out, at = [], 0
    for name, typ, n in (("root", "i4", T), ("feature", "i4", N), ("left", "i4", N), ("right", "i4", N), ("flags", "u1", N),
                         ("split", "f8", N), ("leaf", "f8", N + T), ("pa", "f8", R), ("ea", "f8", R)):
        size = int(typ[1])
        at = -(-at // size) * size
        out.append(dict(name=name, type=typ, n=n, offset=at))
        at += n * size
    return out, at


def pack(fz: dict) -> tuple[bytes, dict]:
    """(aisel.bin's bytes, aisel.json's object)."""
    root, feature, left, right, flags, split, leaf, boosters = [], [], [], [], [], [], [], []
    for name in fz["names"]:
        m = fz["parsed"][name]
        for t in m["trees"]:
            nb, lb = len(feature), len(leaf)
            glob = lambda c: nb + c if c >= 0 else ~(lb + ~c)        # noqa: E731  a tree's own index -> the file's
            root.append(nb if t["feature"] else ~lb)
            feature += t["feature"]
            left += [glob(c) for c in t["left"]]
            right += [glob(c) for c in t["right"]]
            flags += [d >> 1 for d in t["dtype"]]
            split += t["split"]
            leaf += t["leaf"]
        boosters.append(dict(name=name, kind=name.split("_")[0], sigmoid=m["sigmoid"], trees=len(m["trees"])))
    T, N, R = len(root), len(feature), len(fz["pa"])
    assert len(leaf) == N + T and max(len(feature), len(leaf)) < 2 ** 31
    lay, size = layout(T, N, R)
    data = dict(root=root, feature=feature, left=left, right=right, flags=flags, split=split, leaf=leaf, pa=fz["pa"], ea=fz["ea"])
    buf = bytearray(size)
    for s in lay:
        fmt = {"i4": "<i4", "u1": "u1", "f8": "<f8"}[s["type"]]
        raw = np.asarray(data[s["name"]], dtype=fmt).tobytes()
        buf[s["offset"]:s["offset"] + len(raw)] = raw
    blob = bytes(buf)
    meta = fz["meta"]
    js = dict(format=FORMAT, source=fz["folder"].name, features=list(meta["cols"]), threshold=float(meta["thr"]), top=float(meta["top"]),
              rows=R, boosters=boosters, trees=T, nodes=N, leaves=N + T, layout=lay, bytes=size,
              sha256=hashlib.sha256(blob).hexdigest())
    return blob, js


def unpack(blob: bytes, js: dict) -> dict:
    """The arrays back from the bytes, by aisel.json's layout (what the app's reader does)."""
    assert len(blob) == js["bytes"] and hashlib.sha256(blob).hexdigest() == js["sha256"]
    fmt = {"i4": "<i4", "u1": "u1", "f8": "<f8"}
    return {s["name"]: np.frombuffer(blob, dtype=fmt[s["type"]], count=s["n"], offset=s["offset"]) for s in js["layout"]}


def walk(a: dict, js: dict, X: np.ndarray) -> dict:
    """Each booster's raw sum on every row of X, tree after tree in the file's order, as LightGBM adds them."""
    n = len(X)
    Xz = np.where(np.abs(X) <= KZERO, 0.0, X)                      # the zero band is read as 0.0 (NaN stays NaN)
    rows = np.arange(n)
    out, t0 = {}, 0
    for b in js["boosters"]:
        s = np.zeros(n)
        for t in range(t0, t0 + b["trees"]):
            node = np.full(n, a["root"][t], dtype=np.int64)
            while True:
                on = node >= 0
                if not on.any():
                    break
                i = node[on]
                v = Xz[rows[on], a["feature"][i]]
                fl = a["flags"][i].astype(np.int64)
                missing, dleft = fl >> 1, (fl & 1) == 1
                v = np.where(np.isnan(v) & (missing != 2), 0.0, v)
                default = ((missing == 1) & (v == 0.0)) | ((missing == 2) & np.isnan(v))
                with np.errstate(invalid="ignore"):
                    go_left = np.where(default, dleft, v <= a["split"][i])
                node[on] = np.where(go_left, a["left"][i], a["right"][i])
            s = s + a["leaf"][~node]
        out[b["name"]] = s
        t0 += b["trees"]
    return out


def expected(fz: dict, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """LightGBM's own p, ev and the research's score (r249forward.raw / score)."""
    clfs = [fz["boosters"][n] for n in fz["names"] if n.startswith("clf")]
    regs = [fz["boosters"][n] for n in fz["names"] if n.startswith("reg")]
    p, ev = sum(c.predict(X) for c in clfs) / len(clfs), sum(g.predict(X) for g in regs) / len(regs)
    sc = (np.searchsorted(fz["pa"], p, side="right") / len(fz["pa"]) + np.searchsorted(fz["ea"], ev, side="right") / len(fz["ea"])) / 2
    return p, ev, sc


def verify(fz: dict, blob: bytes, js: dict, X: np.ndarray) -> dict:
    """The packed bytes against LightGBM on X: raw sums exactly, p and ev to 1e-15, the score exactly where p is exact."""
    raw = walk(unpack(blob, js), js, X)
    worst_raw = 0.0
    for name, b in fz["boosters"].items():
        worst_raw = max(worst_raw, float(np.max(np.abs(raw[name] - b.predict(X, raw_score=True)))))
    outs = {k: (np.array([1.0 / (1.0 + math.exp(-v)) for v in s]) if k.startswith("clf") else s) for k, s in raw.items()}
    mine_p = sum(outs[k] for k in fz["names"] if k.startswith("clf")) / fz["meta"]["seeds"]
    mine_ev = sum(outs[k] for k in fz["names"] if k.startswith("reg")) / fz["meta"]["seeds"]
    p, ev, sc = expected(fz, X)
    mine_sc = (np.searchsorted(fz["pa"], mine_p, side="right") / len(fz["pa"]) + np.searchsorted(fz["ea"], mine_ev, side="right") / len(fz["ea"])) / 2
    same = mine_p == p
    d = dict(rows=len(X), raw=worst_raw, p=float(np.max(np.abs(mine_p - p))), ev=float(np.max(np.abs(mine_ev - ev))),
             score=float(np.max(np.abs(mine_sc - sc)[same])) if same.any() else 0.0, p_exact=int(same.sum()))
    assert d["raw"] == 0.0 and d["ev"] == 0.0, f"the packed trees do not reproduce LightGBM: {d}"
    assert d["p"] <= 1e-15 and d["score"] == 0.0, f"the packed model does not reproduce LightGBM: {d}"
    return d


# ------------------------------------------------------------------------------------------------ the fixture rows
def make_rows(fz: dict, n: int) -> np.ndarray:
    """n seeded rows of inputs made from the model's own split thresholds (no research data), then 6 fixed rows."""
    F = len(fz["meta"]["cols"])
    rng = np.random.default_rng(SEED)
    thr = [[] for _ in range(F)]
    for m in fz["parsed"].values():
        for t in m["trees"]:
            for f, s in zip(t["feature"], t["split"]):
                thr[f].append(s)
    thr = [np.unique(np.array(v)) for v in thr]
    band = np.array([KZERO, -KZERO, np.nextafter(KZERO, 1), np.nextafter(-KZERO, -1), 5e-36, -5e-36])
    X = np.empty((n + 6, F))
    kinds = rng.choice(9, size=(n, F), p=[0.15, 0.24, 0.16, 0.10, 0.07, 0.03, 0.04, 0.15, 0.06])
    for r in range(n):
        for f in range(F):
            k = kinds[r, f]
            if k in (1, 2, 3) and len(thr[f]) == 0:
                k = 7                                              # an input no tree reads: a random value instead
            if k == 0:
                v = math.nan
            elif k == 1:
                v = rng.choice(thr[f])                             # a split threshold exactly
            elif k == 2:
                v = np.nextafter(rng.choice(thr[f]), rng.choice([-math.inf, math.inf]))      # the double just under / over one
            elif k == 3:
                t = rng.choice(thr[f])
                v = t + rng.choice([-1.0, 1.0]) * (abs(t) + 1.0) * rng.uniform(0.01, 10.0)   # a large step from one
            elif k == 4:
                v = 0.0
            elif k == 5:
                v = -0.0
            elif k == 6:
                v = rng.choice(band)                               # LightGBM's zero band and its edges
            elif k == 7:
                v = rng.normal() * rng.choice([1.0, 100.0])
            else:
                v = rng.choice([1e300, -1e300])
            # (11 Dec 2026: a +inf split - "is this input known?" - gives inf or NaN here; the fixture's JSON carries neither as a
            # number, and no input of the phone is infinite: the largest double stands in, on the same side of every split.)
            if math.isinf(v) or (k in (1, 2, 3) and math.isnan(v)):
                v = 1e300
            X[r, f] = v
    X[n], X[n + 1], X[n + 2], X[n + 3], X[n + 4] = math.nan, 0.0, -0.0, 1e300, -1e300
    X[n + 5] = np.where(np.arange(F) % 2 == 0, math.nan, 0.0)
    return X


def rows_fixture(fz: dict, n: int) -> dict:
    X = make_rows(fz, n)
    p, ev, sc = expected(fz, X)
    thr = fz["meta"]["thr"]
    lo, hi = np.searchsorted(fz["pa"], p - 1e-15, side="left"), np.searchsorted(fz["pa"], p + 1e-15, side="right")
    cell = lambda v: None if math.isnan(v) else float(v)           # noqa: E731
    return dict(source=fz["folder"].name, seed=SEED, cols=list(fz["meta"]["cols"]), threshold=float(thr),
                rows=[dict(x=[cell(v) for v in X[i]], p=float(p[i]), ev=float(ev[i]), score=float(sc[i]), takes=bool(sc[i] >= thr),
                           tie=bool(hi[i] > lo[i])) for i in range(len(X))])


# ------------------------------------------------------------------------------------------------ the tiny folder
def tiny_tree(rng, index: int, leaves: int, features: int, dtype: list) -> str:
    """One hand-rolled tree as LightGBM writes it: node k splits an existing leaf; its right child is the new leaf k + 1."""
    lines = [f"Tree={index}", f"num_leaves={leaves}", "num_cat=0"]
    if leaves > 1:
        left, right, where = [], [], {0: None}                    # where: leaf -> (its parent node, "l" / "r")
        for k in range(leaves - 1):
            leaf = int(rng.choice(sorted(where)))
            at = where[leaf]
            if at is not None:
                (left if at[1] == "l" else right)[at[0]] = k
            left.append(~leaf)
            right.append(~(k + 1))
            where[leaf], where[k + 1] = (k, "l"), (k, "r")
        splits = [KZERO, -KZERO, 0.0, 5e-36, -5e-36, 0.5, -0.5, 1.25, -2.0, 3.0]
        num = lambda v: repr(float(v))                             # noqa: E731
        one = " ".join("1" for _ in range(leaves - 1))
        lines += ["split_feature=" + " ".join(str(int(rng.integers(features))) for _ in range(leaves - 1)), "split_gain=" + one,
                  "threshold=" + " ".join(num(rng.choice(splits)) for _ in range(leaves - 1)),
                  "decision_type=" + " ".join(str(d) for d in dtype),
                  "left_child=" + " ".join(map(str, left)), "right_child=" + " ".join(map(str, right))]
    lines.append("leaf_value=" + " ".join(repr(float(v)) for v in rng.normal(0.0, 0.4, leaves)))
    if leaves > 1:
        ones = " ".join("1" for _ in range(leaves))
        lines += ["leaf_weight=" + ones, "leaf_count=" + ones, "internal_value=" + one.replace("1", "0"), "internal_weight=" + one,
                  "internal_count=" + one]
    return "\n".join(lines + ["is_linear=0", "shrinkage=1", "", "", ""])


def tiny_model(rng, objective: str, shapes: list, features: int) -> str:
    types = [0, 2, 4, 6, 8, 10]                                    # missing None / Zero / NaN, default right / left
    need = sum(n - 1 for n in shapes)
    deal = [types[i % 6] for i in rng.permutation(max(need, 6))][:need]
    trees, at = [], 0
    for i, n in enumerate(shapes):
        trees.append(tiny_tree(rng, i, n, features, deal[at:at + n - 1]))
        at += n - 1
    return model_text(objective, "".join(trees), features)


def model_text(objective: str, trees: str, features: int) -> str:
    """A LightGBM text model around the given tree blocks (no tree_sizes line: LightGBM then finds the trees itself)."""
    names = " ".join(f"Column_{i}" for i in range(features))
    infos = " ".join("[-1:1]" for _ in range(features))
    return (f"tree\nversion=v4\nnum_class=1\nnum_tree_per_iteration=1\nlabel_index=0\nmax_feature_idx={features - 1}\n"
            f"objective={objective}\nfeature_names={names}\nfeature_infos={infos}\n\n" + trees +
            "end of trees\n\nfeature_importances:\n\nparameters:\n[boosting: gbdt]\n\nend of parameters\n\npandas_categorical:null\n")


def tiny(out: Path) -> None:
    """A frozen folder nothing trained: 2 seeds, 5 inputs, trees of 1 to 7 leaves with every numerical decision type."""
    rng = np.random.default_rng(SEED + 1)
    out.mkdir(parents=True, exist_ok=True)
    cols = ["alpha", "beta", "gamma", "delta", "eps"]
    shapes = {"clf_0": [1, 2, 7, 4, 3, 5, 6, 2], "clf_1": [6, 1, 3, 3, 7, 4], "reg_0": [4, 7, 1, 2, 5, 3, 6], "reg_1": [1, 5, 7, 2, 4, 6, 3, 2, 1]}
    for name, sh in shapes.items():
        (out / f"{name}.txt").write_text(tiny_model(rng, "binary sigmoid:1" if name.startswith("clf") else "huber", sh, len(cols)))
    json.dump(dict(cols=cols, thr=0.0, top=0.95, seeds=2, rows=1), open(out / "meta.json", "w"), indent=1)
    np.savez_compressed(out / "train_scores.npz", pa=np.zeros(1), ea=np.zeros(1))
    fz = load(out)                                                 # LightGBM's own predictions of the text just written
    A = make_rows(fz, 240)
    A = np.vstack([A, A[:60]])                                     # repeated rows: ties inside the tables
    pa, ea, _ = expected(fz, A)
    pa_s, ea_s = np.sort(pa), np.sort(ea)
    s_tr = (np.searchsorted(pa_s, pa, side="right") / len(pa_s) + np.searchsorted(ea_s, ea, side="right") / len(ea_s)) / 2
    top = 0.7
    np.savez_compressed(out / "train_scores.npz", pa=pa_s, ea=ea_s)
    json.dump(dict(cols=cols, thr=float(np.quantile(s_tr, top)), top=top, seeds=2, rows=int(len(pa_s))), open(out / "meta.json", "w"), indent=1)


def decisions() -> dict:
    """LightGBM's own left / right at one split node, for each split value, decision type and input value below."""
    import lightgbm as lgb
    values = [math.nan, 0.0, -0.0, KZERO, -KZERO, float(np.nextafter(KZERO, 1)), float(np.nextafter(-KZERO, -1)), 5e-36, -5e-36, 1e-30,
              -1e-30, 1.0, -1.0, 0.5, float(np.nextafter(0.5, 1)), float(np.nextafter(0.5, 0)), -0.5, float(np.nextafter(-0.5, -1)),
              1e300, -1e300]
    X = np.array([[v, 0.0] for v in values])
    cases = []
    for split in (KZERO, -KZERO, 0.0, 5e-36, -5e-36, 0.5, -0.5):
        for dtype in (0, 2, 4, 6, 8, 10):
            tree = (f"Tree=0\nnum_leaves=2\nnum_cat=0\nsplit_feature=0\nsplit_gain=1\nthreshold={split!r}\ndecision_type={dtype}\n"
                    "left_child=-1\nright_child=-2\nleaf_value=1 2\nleaf_weight=1 1\nleaf_count=1 1\ninternal_value=0\n"
                    "internal_weight=2\ninternal_count=2\nis_linear=0\nshrinkage=1\n\n\n")
            out = lgb.Booster(model_str=model_text("huber", tree, 2)).predict(X)
            assert set(out) <= {1.0, 2.0}
            cases.append(dict(split=split, decision_type=dtype, flags=dtype >> 1, left="".join("L" if v == 1.0 else "R" for v in out)))
    return dict(values=[None if math.isnan(v) else v for v in values], cases=cases)


# ------------------------------------------------------------------------------------------------ the commands
def main(argv: list) -> None:
    what = argv[1] if len(argv) > 1 else ""
    if what == "pack" and len(argv) == 4:
        fz = load(Path(argv[2]).expanduser())
        blob, js = pack(fz)
        d = verify(fz, blob, js, make_rows(fz, ROWS))
        out = Path(argv[3])
        out.mkdir(parents=True, exist_ok=True)
        (out / "aisel.bin").write_bytes(blob)
        (out / "aisel.json").write_text(json.dumps(js, indent=1) + "\n")
        print(f"packed {js['trees']} trees, {js['nodes']} nodes, {js['rows']} table rows, {js['bytes']} bytes; against LightGBM on "
              f"{d['rows']} rows: raw {d['raw']}, p {d['p']} ({d['p_exact']} exact), ev {d['ev']}, score {d['score']}", file=sys.stderr)
    elif what == "rows" and len(argv) in (3, 4):
        fz = load(Path(argv[2]).expanduser())
        fx = rows_fixture(fz, int(argv[3]) if len(argv) == 4 else ROWS)
        json.dump(fx, sys.stdout, separators=(",", ":"), allow_nan=False)
        sys.stdout.write("\n")
        print(f"{len(fx['rows'])} rows, {sum(r['takes'] for r in fx['rows'])} taken, {sum(r['tie'] for r in fx['rows'])} ties with the "
              f"table", file=sys.stderr)
    elif what == "tiny" and len(argv) == 3:
        tiny(Path(argv[2]))
    elif what == "decisions" and len(argv) == 2:
        json.dump(decisions(), sys.stdout, indent=1, allow_nan=False)
        sys.stdout.write("\n")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
