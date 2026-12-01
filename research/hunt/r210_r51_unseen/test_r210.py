"""Tests for R210 (PREREG.md + Amendment A): the leads' settings equal R209's recipes; the look-ahead scramble of the gate
features (NIFTY 15-minute return, breadth15) and of Supertrend; the walk rules (R106's side2 walk as the app's taking
rules); the hand-worked locks (R207's gross rupee lock 1000/500, and R186's L500 net levels in a separate process); the
gate's keep rule, the pass bar and the random-selection twins; and the cached data / results when they exist.

    python3 -m pytest research/hunt/r210_r51_unseen -q

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
HUNT = HERE.parent
sys.path.insert(0, str(HERE))
import r210data as RD  # noqa: E402
import r210study as ST  # noqa: E402
from research.validation import robust as RB  # noqa: E402

R209 = HUNT / "r209_r51_enhance"


# ------------------------------------------------------------------------------------------------ the leads = R209's
def test_lead_thresholds_equal_r209_recipes():
    rec = json.loads((R209 / "G" / "recipes.json").read_text())["rows"]
    for q in ("q20", "q33"):
        pb = rec[f"Q:nifty_ret15:ge:{q}"]["per_block"]
        for b in ("T1", "T2", "T3"):
            assert pb[b][0]["thr"] == ST.NQ[q][b]
    for b in ("T1", "T2", "T3"):
        assert rec["F:b15_ge:4"]["per_block"][b][0]["thr"] == ST.B15_MIN
    # the fixed value is T3's (Amendment A7)
    assert ST.threshold(("nifty_ret15", "q20")) == 0.000726 and ST.threshold(("nifty_ret15", "q33")) == 0.001073


def test_lock_recipe_equals_r209():
    import r210price as PR
    rec = json.loads((R209 / "E" / "recipes.json").read_text())[PR.LOCK_VID]["recipe"]
    assert rec == {"money": 1, "stop_f": -1.0, "tgt_rs": 0.0, "steps": "NONE", "rs_arm": 1000.0, "rs_step": 500.0,
                   "tr_arm": -1.0, "tr_gap": 0.0, "tmax": 30, "be_rs": 0.0}
    assert ST.LEADS["LOCK30"]["r209_id"] == PR.LOCK_VID
    summ = json.loads((R209 / "results" / "summary.json").read_text())
    lead = [x for x in summ["leads_for_information"] if x["id"] == ST.LEADS["LOCK+NQ33"]["r209_id"]]
    assert lead and f"{PR.LOCK_VID} + Q:nifty_ret15:ge:q33" in lead[0]["recipe"]
    assert any(x["id"] == ST.LEADS["NQ20"]["r209_id"] for x in summ["leads_for_information"])
    c = json.loads((R209 / "C" / "results.json").read_text())
    assert "F:b15_ge:4" in json.dumps(c["rows_detail"])
    assert [k for k, v in ST.LEADS.items() if v["exit"] == "lock"] == ["LOCK+NQ33", "LOCK30"]
    assert [k for k, v in ST.LEADS.items() if v["exit"] == "app"] == ["NQ20", "B15"]


def test_gate_keep_rule_takes_missing():
    v = np.array([np.nan, 0.0007, 0.000726, 0.001, -0.002])
    assert list(ST.gate_keep(v, 0.000726)) == [True, False, True, True, False]
    assert list(ST.gate_keep([3.0, 4.0, 5.0, np.nan], 4.0)) == [False, True, True, True]


# ------------------------------------------------------------------------------------------------ look-ahead scramble
def _r200_synthetic():
    sys.path.insert(0, str(HUNT / "r200_overnight" / "r51"))
    sys.path.insert(0, str(HUNT / "r199_ml_signals" / "data"))
    import r51data as D
    import r51feat as NF
    import test_r72data as T72
    D.R._paths()
    return D, NF, T72


def test_gate_features_and_supertrend_pass_the_scramble():
    """Every index minute after a break's signal minute scrambled: the break is still found and its breadth15, NIFTY
    15-minute return and Supertrend direction at the signal bar are unchanged."""
    D, NF, T72 = _r200_synthetic()
    import r196rules as RB5
    mins = T72._market(n_days=6)
    days = sorted({int(x) for x in mins["NIFTY"][0]})
    first, last = date.fromordinal(days[0]), date.fromordinal(days[-1])
    cands = D.breaks(mins, first, last)
    panel, U = NF.build_panel(mins)
    rng = np.random.default_rng(210)
    picks = [cands[i] for i in sorted(rng.choice(len(cands), size=12, replace=False))]
    f0 = NF.features_for(panel, U, picks)

    def st_at(m, c):
        d, b, o, h, l, cl = RB5.bars5(*m[c["und"]])
        return int(RD.supertrend_dir(h, l, cl)[c["bar_i"]])

    for c, n0 in zip(picks, f0):
        s0 = st_at(mins, c)
        m2 = T72._scramble_after(mins, c["day"], c["t"])
        c2 = [x for x in D.breaks(m2, first, last)
              if (x["und"], x["day"], x["er"], x["side"]) == (c["und"], c["day"], c["er"], c["side"])]
        assert len(c2) == 1
        assert T72.same(c["f_breadth15"], c2[0]["f_breadth15"])
        p2, U2 = NF.build_panel(m2)
        n1 = NF.features_for(p2, U2, c2)[0]
        assert T72.same(n0["nifty_ret15"], n1["nifty_ret15"])
        assert c2[0]["bar_i"] == c["bar_i"] and st_at(m2, c2[0]) == s0


def test_supertrend_scramble_guard_and_keep_rule():
    rng = np.random.default_rng(3)
    c = 100 + np.cumsum(rng.normal(size=400))
    data = np.c_[c + 0.5, c - 0.5, c]

    def fn(arr, t):
        return RD.supertrend_dir(arr[: t + 1, 0], arr[: t + 1, 1], arr[: t + 1, 2])[t]

    for t in (30, 200, 399):
        assert RB.scramble_guard(fn, data, t)
    # the full-series value equals the truncated one (it reads bars 0..t only)
    full = RD.supertrend_dir(data[:, 0], data[:, 1], data[:, 2])
    assert all(full[t] == fn(data, t) for t in range(0, 400, 37))
    assert RD.st_keep(1, "C") and RD.st_keep(-1, "P") and not RD.st_keep(0, "C") and not RD.st_keep(1, "P")


def test_gate_decision_reads_only_its_own_row():
    rng = np.random.default_rng(5)
    data = rng.normal(scale=0.002, size=(300, 1))

    def fn(arr, t):
        return float(ST.gate_keep(arr[t: t + 1, 0], ST.threshold(("nifty_ret15", "q33")))[0])

    for t in (0, 150, 299):
        assert RB.scramble_guard(fn, data, t)


# ------------------------------------------------------------------------------------------------ the walk
def test_walk_rules_one_a_side_two_a_side_no_fill_takes_no_place():
    d = date(2022, 3, 2)
    spec = [  # (und, er, side, st_ok, net (NaN no fill), xr)
        ("NIFTY", 10, "C", True, 100.0, 40),     # taken (1st call)
        ("NIFTY", 20, "C", True, 50.0, 60),      # busy: the call is held until row 40
        ("NIFTY", 40, "C", True, 50.0, 70),      # still busy at its exit row (er <= busy)
        ("NIFTY", 45, "C", True, -30.0, 80),     # taken (2nd call)
        ("NIFTY", 100, "C", True, 10.0, 120),    # 2 a side already
        ("NIFTY", 15, "P", True, -20.0, 25),     # taken (1st put)
        ("NIFTY", 30, "P", True, np.nan, -1),    # no fill: no place used
        ("NIFTY", 31, "P", False, 70.0, 50),     # Supertrend disagrees: not a candidate
        ("NIFTY", 50, "P", True, 70.0, 90),      # taken (2nd put)
        ("NIFTY", 200, "P", True, 5.0, 230),     # 2 a side already
        ("BANKNIFTY", 20, "C", True, 1.0, 30),   # another index: its own places
        ("BANKNIFTY", 35, "C", True, 1.0, 50),
        ("BANKNIFTY", 60, "C", True, 1.0, 70),
    ]
    rows = pd.DataFrame([dict(und=u, day=d, er=er, side=s, st_ok=ok) for u, er, s, ok, _, _ in spec])
    net1 = np.array([x[4] for x in spec])
    xr1 = np.array([x[5] for x in spec])
    W = ST.walk(rows, net1, xr1)
    assert list(W) == [0, 3, 5, 8, 10, 11]
    # a second day starts afresh
    rows2 = pd.concat([rows, rows.assign(day=date(2022, 3, 3))], ignore_index=True)
    W2 = ST.walk(rows2, np.r_[net1, net1], np.r_[xr1, xr1])
    assert list(W2) == [0, 3, 5, 8, 10, 11] + [x + len(spec) for x in (0, 3, 5, 8, 10, 11)]


# ------------------------------------------------------------------------------------------------ hand-worked locks
def _path(o, h, l, c, v=5000.0):
    P = np.full((5, 375), np.nan)
    for j, (a, b, cc, dd) in enumerate(zip(o, h, l, c)):
        P[:, 5 + j] = (a, b, cc, dd, v)
    P[4, :5] = v                                     # volume before the fill: >= 20 lots -> 1 half-spread tick
    return P


def test_hand_worked_rupee_lock_1000_500():
    """R207's gross rupee lock (the leads' exit), qty 50, raw fill 100 at row 5 (real 100.05 + 1 tick = 100.10):
    - row 6 high 125: best +Rs 1,250 gross -> lock 100 + 500 / 50 = 110 from row 7;
    - row 7 opens 120, low 109: stopped at 110 -> 110 x 0.999 = 109.89 less 2 ticks = 109.79."""
    sys.path.insert(0, str(HUNT / "r207_r52_winrate65"))
    sys.path.insert(0, str(HUNT / "r206_r52_enhance"))
    import r207sim as S7
    P = _path(o=[100, 110, 120, 115], h=[101, 125, 121, 116], l=[99, 108, 109, 114], c=[100, 120, 112, 115])
    E_, re_, rx, ef, xr, why = S7.simulate(P, 5, 360, -1.0, -1.0, -1.0, -1.0, np.zeros((0, 2)), 0.0, 1000.0, 500.0, -1.0,
                                           0.0, 30, 0, 0.0, 50.0, 1.0, 0.0, 1.0, 1.0)
    assert (E_, round(re_, 2), round(rx, 2), ef, xr, why) == (100.0, 100.10, 109.79, 5, 7, S7.R_LOCK)
    # one step more: a best of +Rs 1,500 gross (high 130) locks 100 + 1,000 / 50 = 120
    P = _path(o=[100, 110, 125, 118], h=[101, 130, 126, 119], l=[99, 108, 119, 117], c=[100, 128, 121, 118])
    E_, re_, rx, ef, xr, why = S7.simulate(P, 5, 360, -1.0, -1.0, -1.0, -1.0, np.zeros((0, 2)), 0.0, 1000.0, 500.0, -1.0,
                                           0.0, 30, 0, 0.0, 50.0, 1.0, 0.0, 1.0, 1.0)
    assert (round(rx, 2), xr, why) == (round(round(120 * 0.999, 2) - 0.10, 2), 7, S7.R_LOCK)
    # never reached: out at the close of the 30th minute (row 34), market sale x 0.9995 less a tick
    P = _path(o=[100] * 40, h=[105] * 40, l=[96] * 40, c=[102] * 40)
    E_, re_, rx, ef, xr, why = S7.simulate(P, 5, 360, -1.0, -1.0, -1.0, -1.0, np.zeros((0, 2)), 0.0, 1000.0, 500.0, -1.0,
                                           0.0, 30, 0, 0.0, 50.0, 1.0, 0.0, 1.0, 1.0)
    assert (xr, why, round(rx, 2)) == (34, S7.R_TIME, round(round(102 * 0.9995, 2) - 0.05, 2))


_L500_CHECK = r'''
import sys, json
sys.path.insert(0, %r)
import r210price as PR
import numpy as np
from datetime import date
M = PR.r186()
E, RE, X = M["E"], M["RE"], M["X"]
qty, real, tks = 50.0, 100.10, 1.0
d = date(2022, 3, 2)
ch = lambda a, b: float(E.charges("NIFTY", np.array([a]), np.array([b]), qty, d)[0])
rt, rl = RE.lock_levels("L500", real, qty, 1, ch, tks, 200.0)
out = []
for k in range(3):
    t, s = float(rt[k]), float(rl[k])
    net_t = (t - real) * qty - ch(real, t)
    sx = round(s * 0.999, 2) - 2 * tks * 0.05
    net_s = (sx - real) * qty - ch(real, sx)
    out.append([t, s, net_t, net_s])
print(json.dumps(out))
'''


def test_hand_worked_l500_net_levels():
    """R186's V5 L500 (the baseline's lock), computed in its own process (R186's module names clash with R200's): at
    +Rs 1,000 + 500k net a lot the stop rises to the premium whose stop sale (x 0.999 less 2 ticks) nets +Rs 500 + 500k,
    each on the tick grid rounded up (so at most one tick x qty above the amount)."""
    r = subprocess.run([sys.executable, "-c", _L500_CHECK % str(HERE)], capture_output=True, text=True, timeout=600,
                       cwd=str(HUNT.parents[1]))
    assert r.returncode == 0, r.stderr[-2000:]
    lv = json.loads(r.stdout.strip().splitlines()[-1])
    for k, (t, s, net_t, net_s) in enumerate(lv):
        assert 1000 + 500 * k <= net_t + 1e-6 < 1000 + 500 * k + 0.05 * 50 + 1
        assert 500 + 500 * k <= net_s + 1e-6 < 500 + 500 * k + 0.05 * 50 + 1
        assert s < t


# ------------------------------------------------------------------------------------------------ pass bar and twins
def _fake(net_pooled, win, dd, yrs):
    s = {"pooled": dict(net=net_pooled, win=win, max_dd=dd)}
    s.update({str(y): dict(net=v) for y, v in yrs.items()})
    return {"s2": s}


def test_pass_bar():
    base = _fake(100, 0.60, 50, {2022: 10, 2023: 10, 2024: 10})
    good = _fake(200, 0.62, 40, {2022: 20, 2023: 5, 2024: 20})
    assert ST.pass_bar(good, base, 0.01, 0.04)["passed"]
    r = ST.pass_bar(good, base, 0.01, 0.2)
    assert not r["passed"] and r["fails"] == ["bh_q_le_0.10"]
    r = ST.pass_bar(_fake(200, 0.59, 60, {2022: 20, 2023: 5, 2024: 5}), base, 0.2, 0.2)
    assert set(r["fails"]) == {"p_le_0.05", "bh_q_le_0.10", "win_ge_baseline", "dd_le_baseline", "beats_2_of_3_full_years"}


def test_selection_twins_keep_the_per_year_counts():
    yrs = np.array([2021] * 10 + [2022] * 20)
    keep = np.zeros(30, bool)
    keep[[1, 2, 15, 16, 17]] = True
    nets = np.arange(30, dtype=float) - 10
    tn, tw = ST.selection_twins(yrs, keep, nets, n=50, seed=1)
    assert tn.shape == (50,) and ((tw >= 0) & (tw <= 1)).all()
    # every twin uses 2 trades of 2021 (nets -10..-1) and 3 of 2022 (0..19): bounds
    assert (tn >= (-10 - 9) + (0 + 1 + 2)).all() and (tn <= (-1 - 2) + (19 + 18 + 17)).all()
    tn2, _ = ST.selection_twins(yrs, np.ones(30, bool), nets, n=5, seed=1)
    assert np.allclose(tn2, nets.sum())                  # keeping every trade: the twin is the real list


def test_p_losing_year_and_years():
    assert ST.p_losing_year(np.full(50, 10.0), 20) == 0.0
    assert ST.p_losing_year(np.full(50, -10.0), 20) == 1.0
    assert ST.year_of(date(2021, 8, 2)) == 2021 and ST.year_of(date(2024, 10, 31)) == 2024
    assert ST.year_of(date(2024, 11, 1)) == 0 and ST.year_of(date(2021, 7, 30)) == 0


# ------------------------------------------------------------------------------------------------ cached data / results
@pytest.mark.skipif(not RD.ROWS.exists(), reason="data not built")
def test_cached_rows():
    df = RD.load()
    u = df[df.window == "unseen"]
    assert u.day.min() >= date(2021, 8, 1) and u.day.max() <= date(2024, 10, 31)
    assert u.er.between(5, 355).all()
    f = df[df.itm_fallback]
    step = f.und.map({"NIFTY": 50.0, "BANKNIFTY": 100.0, "FINNIFTY": 50.0, "MIDCPNIFTY": 25.0, "SENSEX": 100.0})
    call = f.side == "C"
    assert (f.strike_used[call] <= f.strike[call] - step[call] + 1e-9).all()
    assert (f.strike_used[~call] >= f.strike[~call] + step[~call] - 1e-9).all()
    ok = df.has_path & ~df.itm_fallback
    assert (df.strike_used[ok] == df.strike_itm1[ok]).all()


@pytest.mark.skipif(not ST.OUT_JSON.exists(), reason="study not run")
def test_results_consistent():
    r = json.loads(ST.OUT_JSON.read_text())
    assert ST.FLAG.exists() and r["unseen_read"] == ST.FLAG.read_text().strip()
    assert r["unseen_read"] < r["written"]
    assert set(r["leads"]) == set(ST.LEADS)
    ps = [r["leads"][k]["paired_vs_baseline"]["p"] for k in ST.LEADS]
    qs = RB.bh(ps)
    for k, q in zip(ST.LEADS, qs):
        L = r["leads"][k]
        assert abs(L["bh_q"] - round(float(q), 4)) < 1e-9
        assert r["verdict"][k] == ("PASS" if L["pass_bar"]["passed"] else "FAIL")
        assert L["s2"]["pooled"]["trades"] == L["kept"] <= r["walk"]["walked"]
    assert r["baseline"]["s2"]["pooled"]["trades"] == r["walk"]["walked"]
    assert r["leads"]["LOCK30"]["kept"] == r["walk"]["walked"]
    assert sum(r["baseline"]["s2"][str(y)]["trades"] for y, _, _ in ST.YEARS) == r["walk"]["walked"]
