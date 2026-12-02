"""R214 selection (PREREG.md "Strike rules"): for every row of a universe, the causal chain inputs at the minute before the
fill, Black-76 IV and |delta| per position, and the position each rule picks (before the no-fill fallback, which needs
the prices).

    python3 research/hunt/r214_delta_strike/r214select.py main      # -> ~/.cache/iraalgo/r214/sel_<U>.npz
    python3 research/hunt/r214_delta_strike/r214select.py unseen    # (after UNSEEN_READ)

Signal source: the index; the chain only picks the contract. Plain-English notes, 2 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r214chain as CH  # noqa: E402
import r214data as D  # noqa: E402

REASONS = ("", "oi", "iv", "nodelta")


def minute_block(d: dict, i: int) -> np.ndarray:
    """One row's minute inputs as a (375, 3 x NJ + 1) array: OI, close, volume per position, then the index close.
    The scramble guard replaces the minutes after er - 1 of exactly this array."""
    return np.concatenate([d["OI"][i].T, d["P"][i, :, 3].T, d["P"][i, :, 4].T, d["FWD"][i][:, None]], axis=1)


def decide(block: np.ndarray, er: int, side: str, strikes: np.ndarray, day, expiry) -> tuple:
    """All rules' picks for one row from its minute block (minutes < er only are read)."""
    nj = CH.NJ
    oi, close, vol, fwd = block[:, :nj].T, block[:, nj:2 * nj].T, block[:, 2 * nj:3 * nj].T, block[:, 3 * nj]
    inp = CH.inputs_at(oi, close, vol, fwd, er)
    gr = CH.greeks(inp, strikes, side == "C", day, expiry)
    picks = [CH.choose(r, side, inp, gr) for r in CH.RULES]
    return inp, gr, picks, CH.top3(inp, gr)


def select(u: str) -> dict:
    d = D.load(u)
    n = len(d["er"])
    out = dict(oi=np.full((n, CH.NJ), np.nan), vol5=np.zeros((n, CH.NJ)), close=np.full((n, CH.NJ), np.nan),
               iv=np.full((n, CH.NJ), np.nan), adelta=np.full((n, CH.NJ), np.nan), notv=np.zeros((n, CH.NJ), bool),
               pick=np.zeros((n, len(CH.RULES)), np.int64), why=np.zeros((n, len(CH.RULES)), np.int64),
               top3=np.full((n, 3), -1, np.int64))
    for i in range(n):
        e = None if d["exp_dn"][i] < 0 else D.dn_day(d["exp_dn"][i])
        inp, gr, picks, t3 = decide(minute_block(d, i), int(d["er"][i]), str(d["side"][i]), d["strikes"][i], d["day"][i], e)
        out["oi"][i], out["vol5"][i], out["close"][i] = inp["oi"], inp["vol5"], inp["close"]
        out["iv"][i], out["adelta"][i], out["notv"][i] = gr["iv"], gr["adelta"], gr["notv"]
        for k, (p, w) in enumerate(picks):
            out["pick"][i, k], out["why"][i, k] = p, REASONS.index(w)
        if t3:
            out["top3"][i] = t3
    # the vendor IV check at 1-ITM (the solved IV / the vendor's; the vendor's is in %)
    s0 = np.array([CH.S0_I[s] for s in d["side"]])
    mine = out["iv"][np.arange(n), s0] * 100
    vend = d["VIV"][np.arange(n), s0].astype(float)
    ok = np.isfinite(mine) & np.isfinite(vend) & (vend > 0)
    ratio = mine[ok] / vend[ok]
    chk = dict(rows=n, both=int(ok.sum()), median_ratio=round(float(np.median(ratio)), 4) if ok.any() else None,
               share_within_10pct=round(float(np.mean(np.abs(ratio - 1) <= 0.10)), 4) if ok.any() else None,
               by_index={u2: round(float(np.median(ratio[d["und"][ok] == u2])), 4) for u2 in np.unique(d["und"][ok])},
               by_side={s_: round(float(np.median(ratio[d["side"][ok] == s_])), 4) for s_ in ("C", "P")})
    np.savez_compressed(D.OUT / f"sel_{u}.npz", rules=np.array(CH.RULES), **out)
    (D.OUT / f"sel_{u}_ivcheck.json").write_text(json.dumps(chk, indent=1))
    print(u, json.dumps(chk), flush=True)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] and a[0] in D.UNIVERSES:
        if a[0] == "unseen" and not D.FLAG.exists():
            sys.exit("UNSEEN_READ first")
        for u in (a[1:] or D.UNIVERSES[a[0]]):
            select(u)
    else:
        sys.exit(__doc__)
