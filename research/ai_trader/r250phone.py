"""R250 (PREREG_PHONE.md): the small-target AI as the PHONE can run it - without the inputs the phone cannot compute.

    python3 -I research/ai_trader/r250phone.py run       # walk-forward + leave-one-year-out, both variants -> results/phone.json
    python3 -I research/ai_trader/r250ref.py build       # every session's proposals and inputs as the phone computes them
    python3 -I research/ai_trader/r250phone.py phone     # the two phone rows on those -> results/phone_rows.json
    python3 -I research/ai_trader/r250phone.py freeze    # the chosen phone row trained once to 13 Nov 2026 -> frozen_r250/

Variant A: R246's models as trained (all 217 inputs), the test rows' phone-missing inputs blank (NaN) - what the frozen
R249 model would see on the phone. Variant B: the same design trained WITHOUT those inputs. The rule is R248's named
cell (top 5%, no Donchian, +10% / -15% / 30 minutes, 3 a day, one per index, 1 lot). Signal source: the index; the
option is bought by the strike rule. Paper research. Plain-English notes, 11 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r234flow as FL  # noqa: E402
import r235meta as ME  # noqa: E402
import r245gex as GX  # noqa: E402
import r246enh as EN  # noqa: E402
import r247stress as ST  # noqa: E402
import r249forward as FW  # noqa: E402

DA, AG, SIM, RB = ME.DA, ME.AG, ME.SIM, ME.RB
RES = HERE / "results"
FROZEN_B = Path("~/.cache/iraalgo/ai/frozen_r250").expanduser()
DRIVE_B = "gdrive:IraAlgo-data-lake/brain_models/r250"
WF, LO = (2023, 2024, 2025, 2026), (2021, 2022, 2023, 2024, 2025, 2026)
WIN_BAR, DD_BAR = 0.55, 26_689          # R248's bars: 55% wins; no more drawdown than R246's exit on the same picks

# What the phone leaves blank (PREREG_PHONE.md): every input read from the option chain (the app's arms can read only
# ATM +-6 strikes, without IV, and a chain read at each of 66 five-minute bars for five indices is too heavy for the
# order path), and VIX's one-year percentile (the app keeps 45 daily VIX candles). The index, VIX, the calendar and
# NSE's daily participant file stay.
_CHAIN_ROWS = ("atm_iv", "iv_chg", "straddle_pct", "skew", "pcr_oi", "oi_c_chg", "oi_p_chg", "atm_vol5_lots", "liq_rng5", "liq_zero15", "implied_vs_real")
_AV = ("av_ratio", "av_spike", "av_loss", "av_inc_run", "av_dec_run")
PHONE_MISSING_BASE = _CHAIN_ROWS + tuple(FL.FLOW_COLS) + _AV + tuple(GX.CHAIN_COLS) + ("vix_pct1y",)


def missing_cols(cols: list, base=PHONE_MISSING_BASE) -> list:
    """The model's columns the phone leaves blank: the base inputs and their signed twins (s_<name>)."""
    b = set(base)
    return [c for c in cols if c in b or (c.startswith("s_") and c[2:] in b)]


def blank(te: pd.DataFrame, miss: list) -> pd.DataFrame:
    te = te.copy()
    te[miss] = np.nan
    return te


def cell(picks: dict, att: dict, yd: dict) -> dict:
    """R248's numbers for one variant's picks (keys ("wf", Y) and ("lo", Y)) under +10% / -15% / 30 minutes."""
    n2 = {k: ST.reprice(p, att[k], FW.STOP, FW.TGT, FW.HOLD_MIN, SIM.SLIP["2x"]) for k, p in picks.items()}
    n1 = {k: ST.reprice(p, att[k], FW.STOP, FW.TGT, FW.HOLD_MIN, SIM.SLIP["1x"]) for k, p in picks.items()}
    n3 = {k: ST.reprice(p, att[k], FW.STOP, FW.TGT, FW.HOLD_MIN, ST.SLIP3) for k, p in picks.items() if k[0] == "wf"}
    late = {k: ST.reprice(p, att[k], FW.STOP, FW.TGT, FW.HOLD_MIN, SIM.SLIP["2x"], delay=1) for k, p in picks.items() if k[0] == "wf"}
    alld = np.concatenate([yd[Y] for Y in (2024, 2025, 2026)])
    v = np.concatenate([n2[("wf", Y)] for Y in (2024, 2025, 2026)])
    d = np.concatenate([picks[("wf", Y)].day.to_numpy() for Y in (2024, 2025, 2026)])
    ok = np.isfinite(v)
    s = pd.Series(np.nan_to_num(v), index=d).groupby(level=0).sum().reindex(alld, fill_value=0.0)
    w, l = v[ok & (v > 0)], v[ok & (v <= 0)]

    def yr(n, k):
        return dict(trades=int(np.isfinite(n[k]).sum()), win=round(float((n[k] > 0).sum() / max(np.isfinite(n[k]).sum(), 1)), 4), net=round(float(np.nansum(n[k]))))

    return dict(
        walk_forward={str(Y): {**yr(n2, ("wf", Y)), "net1": round(float(np.nansum(n1[("wf", Y)])))} for Y in WF},
        leave_one_year_out={str(Y): yr(n2, ("lo", Y)) for Y in LO},
        y2024_26=dict(trades=int(ok.sum()), per_day=round(ok.sum() / len(alld), 2), win=round(float((v[ok] > 0).mean()), 4), net2=round(float(v[ok].sum())),
                      net1=round(float(sum(np.nansum(n1[("wf", Y)]) for Y in (2024, 2025, 2026)))),
                      net3=round(float(sum(np.nansum(n3[("wf", Y)]) for Y in (2024, 2025, 2026)))),
                      late_fill_net2=round(float(sum(np.nansum(late[("wf", Y)]) for Y in (2024, 2025, 2026)))),
                      late_fill_by_year={str(Y): round(float(np.nansum(late[("wf", Y)]))) for Y in WF},
                      avg_win=round(float(w.mean()), 1) if len(w) else None, avg_loss=round(float(l.mean()), 1) if len(l) else None,
                      max_dd=round(RB.max_drawdown(s.to_numpy())), worst_day=round(float(s.min())),
                      sign_flip_p=round(RB.sign_flip_p(s.to_numpy()), 4), mc_floor=RB.mc_days(s.to_numpy(), start_capital=50_000.0, floor=25_000.0)["p_hit_floor"]),
        _day_series=s)


def passes(c: dict, q: float) -> bool:
    y = c["y2024_26"]
    return bool(all(c["walk_forward"][str(Y)]["net"] > 0 for Y in (2024, 2025, 2026)) and c["leave_one_year_out"]["2021"]["net"] > 0
                and c["leave_one_year_out"]["2022"]["net"] > 0 and y["win"] >= WIN_BAR and y["max_dd"] <= DD_BAR and q < 0.10)


def twins(picks: dict, X: pd.DataFrame, paths, exp, seed: int = 250) -> dict:
    """The same exit on random non-Donchian proposals of the same days (2024-26)."""
    t = pd.concat([picks[("wf", Y)] for Y in (2024, 2025, 2026)])
    pool = X[X.day.isin(set(t.day)) & ~X.strat.isin(FW.DONCHIAN)].drop_duplicates(["und", "day", "dm", "side"])
    pool = FW._trade(pool, paths, exp)
    real = FW._trade(t, paths, exp)
    return FW._twins(FW._ledger_rows(real.assign(score=0.0)), pool, seed)


def cmd_run():
    X, cols = EN.build()
    miss = missing_cols(cols)
    keep = [c for c in cols if c not in miss]
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in LO}
    paths, exp = AG.Paths(), ME.expiry_map()
    out = {"inputs": dict(all=len(cols), phone=len(keep), blank_on_the_phone=miss), "variants": {}}
    P = {"A_frozen_design_blank_inputs": {}, "B_trained_without_them": {}}
    for kind, years in (("wf", WF), ("lo", LO)):
        for Y in years:
            te = X[X.year == Y]
            tr = ME.train_split(X, Y, days_all)[0] if kind == "wf" else X[EN.loyo_mask(X, Y, days_all)]
            for nm, te_, cc in (("A_frozen_design_blank_inputs", blank(te, miss), cols), ("B_trained_without_them", te, keep)):
                s_tr, s_te = EN.blend(tr, te_, cc)
                P[nm][(kind, Y)] = FW.pick(te.assign(score=s_te), float(np.quantile(s_tr, EN.TOP)))
                print(kind, Y, nm, len(P[nm][(kind, Y)]), flush=True)
    cells, ps = {}, []
    for nm, picks in P.items():
        cells[nm] = cell(picks, ST.attach(picks, paths, exp), yd)
        ps.append(cells[nm]["y2024_26"]["sign_flip_p"])
    for (nm, c), q in zip(cells.items(), RB.bh(ps)):
        c.pop("_day_series")
        c["bh_q"] = round(float(q), 4)
        c["twins"] = twins(P[nm], X, paths, exp)
        c["passes"] = passes(c, q) and c["twins"]["p"] < 0.05
        out["variants"][nm] = c
        print(nm, c["y2024_26"], {y: v["net"] for y, v in c["walk_forward"].items()}, "LO21/22", c["leave_one_year_out"]["2021"]["net"],
              c["leave_one_year_out"]["2022"]["net"], "twins", c["twins"], "PASS" if c["passes"] else "FAIL", flush=True)
    a, b = out["variants"]["A_frozen_design_blank_inputs"], out["variants"]["B_trained_without_them"]
    ok = [nm for nm in ("B_trained_without_them", "A_frozen_design_blank_inputs") if out["variants"][nm]["passes"]]      # a tie goes to B
    out["chosen"] = max(ok, key=lambda nm: out["variants"][nm]["y2024_26"]["net2"]) if ok else None
    json.dump(out, open(RES / "phone.json", "w"), indent=1, default=float)
    print("chosen:", out["chosen"])


def walk_own(t: pd.DataFrame, thr: float, paths, exp) -> pd.DataFrame:
    """The phone's walk: non-Donchian proposals in time order (best score first inside a minute), score >= thr, at most
    3 a day, and the index free - busy until the earlier trade's OWN +10% / -15% / 30-minute exit row."""
    t = t[~t.strat.isin(FW.DONCHIAN)].sort_values(["day", "dm", "score"], ascending=[True, True, False])
    fb, fs, fst, tk = SIM.SLIP["2x"]
    take = []
    for day, g in t.groupby("day", sort=True):
        busy, n = {}, 0
        for r in g.itertuples():
            if n >= FW.MAX_DAY:
                break
            if r.score < thr or busy.get(r.und, -1) >= r.dm:
                continue
            Cp, _ = paths.contract(r.und, int(day), int(r.dm), "C" if r.side > 0 else "P")
            sq_day = AG.SQ_EXP if exp.get((r.und, int(day)), 0) == 1 else AG.SQ
            e = int(r.dm) + 1
            if Cp is None or e >= sq_day:
                continue
            a = ST.be_sim(np.asarray(Cp, np.float64), e, min(e + FW.HOLD_MIN, sq_day), FW.STOP, FW.TGT, -1.0, DA.lot(r.und, date.fromordinal(int(day))), fb, fs, fst, tk)
            if a[2] < 0:
                continue
            busy[r.und] = int(a[3])
            n += 1
            take.append(r.Index)
    return t.loc[take]


def _ref() -> pd.DataFrame:
    import r250ref as RF
    R = pd.read_parquet(DA.C / f"ref_k{RF.K_PHONE}.parquet")
    return R.sort_values(["day", "dm", "und", "strat"]).reset_index(drop=True)


def cmd_phone():
    """The two phone rows (PREREG_PHONE.md's addendum): P = the chosen of A / B scored on the phone's inputs; C = trained
    and scored on the phone's inputs and proposals. -> results/phone_rows.json"""
    ab = json.load(open(RES / "phone.json"))
    X, cols = EN.build()
    miss = missing_cols(cols)
    keep = [c for c in cols if c not in miss]
    R = _ref()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in LO}
    paths, exp = AG.Paths(), ME.expiry_map()
    rows = {"C_trained_on_phone_inputs": {}}
    if ab["chosen"]:
        rows["P_" + ab["chosen"][0] + "_on_phone_inputs"] = {}
    for kind, years in (("wf", WF), ("lo", LO)):
        for Y in years:
            te = R[R.year == Y]
            for nm in rows:
                if nm.startswith("C_"):
                    tr = ME.train_split(R, Y, days_all)[0] if kind == "wf" else R[EN.loyo_mask(R, Y, days_all)]
                    cc = keep
                else:
                    tr = ME.train_split(X, Y, days_all)[0] if kind == "wf" else X[EN.loyo_mask(X, Y, days_all)]
                    cc = cols if nm.startswith("P_A") else keep
                # (the reference leaves three chain inputs at 0 / 0 / 15, not blank: a 217-input model must see them blank)
                s_tr, s_te = EN.blend(tr, blank(te, miss) if nm.startswith("P_A") else te, cc)
                rows[nm][(kind, Y)] = walk_own(te.assign(score=s_te), float(np.quantile(s_tr, EN.TOP)), paths, exp)
                print(kind, Y, nm, len(rows[nm][(kind, Y)]), flush=True)
    out = {"history_sessions": int(__import__("r250ref").K_PHONE), "reference_proposals": int(len(R)), "research_proposals": int(len(X)),
           "A_B": {k: dict(passes=v["passes"], p=v["y2024_26"]["sign_flip_p"]) for k, v in ab["variants"].items()}, "rows": {}}
    cells = {nm: cell(picks, ST.attach(picks, paths, exp), yd) for nm, picks in rows.items()}
    ps = [v["p"] for v in out["A_B"].values()] + [c["y2024_26"]["sign_flip_p"] for c in cells.values()]
    qs = RB.bh(ps)[len(out["A_B"]):]
    for (nm, c), q in zip(cells.items(), qs):
        c.pop("_day_series")
        c["bh_q_4_rows"] = round(float(q), 4)
        t = pd.concat([rows[nm][("wf", Y)] for Y in (2024, 2025, 2026)])
        pool = FW._trade(R[R.day.isin(set(t.day)) & ~R.strat.isin(FW.DONCHIAN)].drop_duplicates(["und", "day", "dm", "side"]), paths, exp)
        c["twins"] = FW._twins(FW._ledger_rows(FW._trade(t, paths, exp)), pool, 250)
        c["by_proposer"] = t.strat.value_counts().to_dict()
        c["passes"] = passes(c, q) and c["twins"]["p"] < 0.05
        out["rows"][nm] = c
        print(nm, c["y2024_26"], {y: v["net"] for y, v in c["walk_forward"].items()}, "LO21/22", c["leave_one_year_out"]["2021"]["net"],
              c["leave_one_year_out"]["2022"]["net"], "twins", c["twins"], "PASS" if c["passes"] else "FAIL", flush=True)
    ok = [nm for nm in sorted(out["rows"]) if out["rows"][nm]["passes"]]                 # sorted: C first, so a tie goes to C
    out["chosen"] = max(ok, key=lambda nm: out["rows"][nm]["y2024_26"]["net2"]) if ok else None
    json.dump(out, open(RES / "phone_rows.json", "w"), indent=1, default=float)
    print("chosen phone row:", out["chosen"])


def cmd_sens():
    """Descriptive (PREREG_PHONE.md): the chosen row on days the participant file cannot be had - its six inputs and the
    signed twin blank on EVERY test day (the worst case). -> results/phone_sens.json"""
    res = json.load(open(RES / "phone_rows.json"))
    assert res["chosen"] == "P_B_on_phone_inputs", "written for the chosen row"
    X, cols = EN.build()
    keep = [c for c in cols if c not in missing_cols(cols)]
    part = [c for c in keep if "fii" in c or "client" in c]
    R = _ref()
    days_all = np.sort(pd.read_parquet(DA.C / "rows.parquet", columns=["day"]).day.unique())
    dy = np.array([date.fromordinal(int(d)).year for d in days_all])
    yd = {Y: days_all[dy == Y] for Y in LO}
    paths, exp = AG.Paths(), ME.expiry_map()
    picks = {}
    for kind, years in (("wf", WF), ("lo", LO)):
        for Y in years:
            tr = ME.train_split(X, Y, days_all)[0] if kind == "wf" else X[EN.loyo_mask(X, Y, days_all)]
            te = R[R.year == Y]
            s_tr, s_te = EN.blend(tr, blank(te, part), keep)
            picks[(kind, Y)] = walk_own(te.assign(score=s_te), float(np.quantile(s_tr, EN.TOP)), paths, exp)
            print(kind, Y, len(picks[(kind, Y)]), flush=True)
    c = cell(picks, ST.attach(picks, paths, exp), yd)
    c.pop("_day_series")
    json.dump(dict(blank=part, row=c), open(RES / "phone_sens.json", "w"), indent=1, default=float)
    print(c["y2024_26"], {y: v["net"] for y, v in c["walk_forward"].items()}, "LO21/22", c["leave_one_year_out"]["2021"]["net"], c["leave_one_year_out"]["2022"]["net"])


def cmd_freeze():
    """The chosen phone row trained once on everything to 13 Nov 2026 -> frozen_r250/ (a P_A row is R249's frozen model
    itself: nothing to freeze)."""
    res = json.load(open(RES / "phone_rows.json"))
    ch = res["chosen"]
    if not ch or ch.startswith("P_A"):
        sys.exit(f"not freezing: the pre-registered choice is {ch}")
    if (FROZEN_B / "meta.json").exists():
        sys.exit("already frozen: " + str(FROZEN_B))
    X, cols = EN.build()
    keep = [c for c in cols if c not in missing_cols(cols)]
    T = _ref() if ch.startswith("C_") else X
    assert int(T.day.max()) <= FW.FREEZE_DAY
    clfs, regs = FW.fit(T, keep)
    A = T[keep].to_numpy(float)
    s = FW.save(FROZEN_B, clfs, regs, keep, A)
    fz = FW.load(FROZEN_B)
    days = np.sort(T.day.unique())
    k = (T.day >= days[-FW.REF_SESSIONS]).to_numpy()
    T[k][FW.KEYS].assign(score=FW.score(fz, A[k])).to_parquet(FROZEN_B / "ref_scores.parquet")
    man = dict(study="R250", row=ch, frozen_on=date.today().isoformat(), trained_to=date.fromordinal(int(T.day.max())).isoformat(),
               trained_from=date.fromordinal(int(T.day.min())).isoformat(), proposals=int(len(T)), sessions=int(len(days)), inputs=len(keep),
               history_sessions=res["history_sessions"], threshold=s["thr"], top=EN.TOP,
               in_sample_share_over_threshold=round(float((s["s_tr"] >= s["thr"]).mean()), 4), drive=DRIVE_B, sha256=FW.sha(FROZEN_B))
    json.dump(man, open(RES / "frozen_manifest_r250.json", "w"), indent=1)
    print(json.dumps({kk: v for kk, v in man.items() if kk != "sha256"}, indent=1))


if __name__ == "__main__":
    {"run": cmd_run, "phone": cmd_phone, "sens": cmd_sens, "freeze": cmd_freeze}[sys.argv[1]]()
