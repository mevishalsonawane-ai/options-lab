"""R227 study (PREREG.md): the three arms' walked trades (R224's rebuild, parity checked) filtered by a direction strategy's
PyneCore position at each trade's decision minute (AGREE / NOTOPP), with the pre-registered tests.

    X="IRAALGO_LAKE=~/.cache/iraalgo/r186ext_nov/lake_joined IRAALGO_CACHE=~/.cache/iraalgo/r186ext_nov/cache R51_CLEAN=1 R176_POST=1"
    env $X python3 research/hunt/r227_direction_filter/r227study.py base     # -> ~/.cache/iraalgo/r227/base.json (parity)
    python3 research/hunt/r227_direction_filter/r227study.py run             # -> results/results.json

Signal source: the index (the arms' own entries; the filter's position from PyneCore on the same index). Plain-English
notes, 9 Dec 2026.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
ROOT = HUNT.parents[1]
for p in (str(HERE), str(HUNT / "r224_stop10"), str(HUNT / "r186_fixed_profit"), str(HUNT / "r195_pr19_forward"),
          str(HUNT / "r226_pynecore"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)
import r227pos as P  # noqa: E402

CACHE = Path("~/.cache/iraalgo/r227").expanduser()
LAKE = Path(os.environ.get("R227_LAKE", "~/.cache/iraalgo/r186ext_nov/lake_joined")).expanduser()
RES = HERE / "results"
ARMS = ("R51", "R72", "LIQ")
RULES = ("AGREE", "NOTOPP")
FILTERS = {"TS": ("strategy_trend_following_breakout_vOfNuQ8n", "s2", 5),
           "HULL": ("strategy_72s_strat_backtesting_adaptive_hma_pt_1_FrjeeWdl", "s1", 15),
           "LUBE": ("strategy_lube_i9tJOtjl", "s0", 5)}
SETTINGS = ("s0", "s1", "s2")
N_TWINS, SEED = 1000, 227


# ------------------------------------------------------------------------------------------------ base (R224's rebuild)
def cmd_base():
    import r224study as R4
    import r186study as Z
    import r186engine as ENG
    Z._extend()
    Z.GAP_HI = R4.HI
    M = Z.R7.mods()
    M["C"].open_final()
    import engine as E
    assert tuple(E.SLIP) == tuple(E.SLIP1)
    R4.VARIANTS = (None,)                                  # the app today only; no point stop
    sessions = [str(d) for d in Z.S6.sessions(R4.LO, R4.HI)]
    out = dict(sessions=sessions, arms={}, parity={})
    for arm in ARMS:
        b = R4.run_arm(arm, Z, Z.S6, Z.R7, ENG, E)["base"]
        n1, s1 = len(b), round(sum(r["net"] for r in b))
        s2 = round(np.nansum([r["net2"] for r in b]))
        ok = (n1, s1) == R4.PARITY_1X[arm] and abs(s2 - R4.PARITY_2X[arm]) <= 1
        out["parity"][arm] = dict(trades=n1, net1x=s1, net2x=s2, ref_1x=list(R4.PARITY_1X[arm]), ref_2x=R4.PARITY_2X[arm], ok=ok)
        print(arm, out["parity"][arm], flush=True)
        out["arms"][arm] = b
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "base.json").write_text(json.dumps(out))
    assert all(v["ok"] for v in out["parity"].values()), "parity failed: nothing is priced (PREREG)"


# ------------------------------------------------------------------------------------------------ the filter
def side_of(r) -> int:
    return 1 if r["side"] == "C" else -1


def decision_T(r) -> float:
    """Amendment A: er_sig is the fill row (entry tried at its open), so the decision is the close of er_sig - 1."""
    return float(date.fromisoformat(r["day"]).toordinal() * 1000 + int(r["er_sig"]) - 1)


def filter_keep(rows: list, iv_by_und: dict, rule: str) -> np.ndarray:
    """Keep mask for one rule: the filter's state at each trade's decision minute on the trade's own index."""
    out = np.ones(len(rows), bool)
    for k, r in enumerate(rows):
        iv = iv_by_und.get(r["und"])
        st = P.state_at(iv, decision_T(r)) if iv is not None else 0
        out[k] = P.keep(rule, side_of(r), st)
    return out


def twin_p(net2: np.ndarray, keep: np.ndarray, n: int = N_TWINS, seed: int = SEED) -> float:
    """Random-skip twin: the same number of trades skipped at random; p = (1 + #twins >= the filter's net) / (n + 1)."""
    x = np.nan_to_num(net2)
    k = int((~keep).sum())
    real = float(x[keep].sum())
    if k == 0:
        return 1.0
    rng = np.random.default_rng(seed)
    tot = x.sum()
    tw = np.array([tot - x[rng.choice(len(x), k, replace=False)].sum() for _ in range(n)])
    return float((1 + (tw >= real).sum()) / (n + 1))


def intervals_for(stem: str, sk: str, tf: int, mins: dict) -> dict:
    import r226run as RN
    import r226study as S
    out = {}
    for und, m in mins.items():
        f = RN.RUNS / stem / f"{und}_{tf}_{sk}.json"
        r = json.loads(f.read_text()) if f.exists() else None
        if r and r.get("status") == "ok":
            out[und] = P.intervals(r["trades"], m, tf, poc=stem in S.poc_stems(), tol=S.fill_tol(stem))
    return out


def scramble_clean(stem: str) -> bool:
    """PREREG 5 (review, 9 Dec: was hard-coded True): R226's look-ahead scramble for the filter strategy, clean AND with entries
    checked (results/per_strategy.csv)."""
    import pandas as pd
    d = pd.read_csv(HUNT / "r226_pynecore" / "results" / "per_strategy.csv").set_index("stem")
    if stem not in d.index:
        return False
    r = d.loc[stem]
    return bool(r.lookahead_clean is True or str(r.lookahead_clean) == "True") and float(r.lookahead_checked or 0) > 0


def gates(d: dict, base: dict, q: float, twin: float, nb_ok: bool, la_ok: bool) -> dict:
    per = all(d[p]["net2"] >= base[p]["net2"] and d[p]["net2"] > 0 for p in ("P1", "P2", "P3"))
    c = dict(costs_and_periods=per, luck_twin=twin < 0.05 and q < 0.10, ruin_not_above_base=d["ruin"] <= base["ruin"],
             neighbours=nb_ok, lookahead=la_ok)
    c["passed"] = all(c.values())
    return c


def cmd_run():
    import r224study as R4
    from research.validation import robust as RB
    B = json.loads((CACHE / "base.json").read_text())
    assert all(v["ok"] for v in B["parity"].values()), "parity failed"
    sessions = B["sessions"]
    unds = sorted({r["und"] for rows in B["arms"].values() for r in rows})
    mins = {u: P.Minutes.from_lake(LAKE, u, first="2024-01-01") for u in unds}
    ivs = {(fid, sk): intervals_for(stem, sk, tf, mins) for fid, (stem, _, tf) in FILTERS.items() for sk in SETTINGS}
    res = dict(_meta=dict(written=datetime.now(timezone.utc).isoformat(timespec="seconds"), window=f"{R4.LO} .. {R4.HI}",
                          sessions=len(sessions), twins=N_TWINS, seed=SEED,
                          filter_runs={f"{fid}:{sk}": sorted(v) for (fid, sk), v in ivs.items()}),
               parity=B["parity"], base={}, tests={})
    cells = []
    for arm in ARMS:
        rows = B["arms"][arm]
        assert all(int(r["er"]) >= int(r["er_sig"]) for r in rows), "a fill before its tried row (Amendment A)"
        base = R4.describe(rows, sessions)
        res["base"][arm] = base
        net2 = np.array([r["net2"] for r in rows], float)
        bd = R4.day_series(rows, sessions)
        for fid, (stem, sk0, tf) in FILTERS.items():
            for sk in SETTINGS:
                for rule in RULES:
                    kp = filter_keep(rows, ivs[(fid, sk)], rule)
                    kept = [r for r, k in zip(rows, kp) if k]
                    skipped = [r for r, k in zip(rows, kp) if not k]
                    d = R4.describe(kept, sessions)
                    diff = R4.day_series(kept, sessions) - bd
                    sk2 = np.array([r["net2"] for r in skipped], float)
                    d.update(skipped=dict(trades=len(skipped), net2=round(float(np.nansum(sk2))),
                                          win=round(float((sk2[np.isfinite(sk2)] > 0).mean()), 4) if len(skipped) else None),
                             twin_p=round(twin_p(net2, kp), 4),
                             signflip_p=round(float(RB.sign_flip_p(diff)), 5) if np.any(np.abs(diff) > 1e-9) else 1.0,
                             primary=sk == sk0)
                    cells.append((arm, fid, sk, rule, d))
    q = RB.bh([c[4]["twin_p"] for c in cells])
    for (arm, fid, sk, rule, d), qq in zip(cells, q):
        d["q"] = round(float(qq), 4)
        res["tests"][f"{arm}:{fid}:{sk}:{rule}"] = d
    for (arm, fid, sk, rule, d) in cells:
        if not d["primary"]:
            continue
        nbs = [res["tests"][f"{arm}:{fid}:{s}:{rule}"]["2x"]["net"] for s in SETTINGS if s != sk]
        d["neighbours_2x"] = nbs
        d["gates"] = gates(d, res["base"][arm], d["q"], d["twin_p"], all(n >= res["base"][arm]["2x"]["net"] for n in nbs),
                           scramble_clean(FILTERS[fid][0]))
    res["passed"] = sorted(k for k, d in res["tests"].items() if d.get("gates", {}).get("passed"))
    RES.mkdir(parents=True, exist_ok=True)
    (RES / "results.json").write_text(json.dumps(res, indent=1, default=float))
    print("passed:", res["passed"])
    for k, d in res["tests"].items():
        if d["primary"]:
            print(k, d["2x"]["trades"], d["2x"]["net"], {p: d[p]["net2"] for p in ("P1", "P2", "P3")}, "skip",
                  d["skipped"], "twin", d["twin_p"], "q", d["q"], d["gates"])


if __name__ == "__main__":
    {"base": cmd_base, "run": cmd_run}[sys.argv[1]]()
