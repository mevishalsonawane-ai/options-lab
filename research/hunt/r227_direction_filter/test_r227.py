"""R227 tests: the decision minute of a fill (R226's rules, Amendment G order), position intervals across days, the state
at a minute, the two rules, and the look-ahead guard (a decision after T never changes the state at T). Synthetic minutes,
no cache needed.

    python -m pytest research/hunt/r227_direction_filter -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r227pos as P  # noqa: E402

D1, D2 = pd.Timestamp("2025-03-04").toordinal(), pd.Timestamp("2025-03-05").toordinal()


def mk():
    rng = np.random.default_rng(3)
    idx = np.full((2, 4, P.N), np.nan)
    for i in range(2):
        c = 22000 + np.cumsum(rng.normal(0, 3, P.N))
        o = np.r_[c[0] - 1, c[:-1]]
        idx[i] = np.stack([o, np.maximum(o, c) + 1, np.minimum(o, c) - 1, c])
    return P.Minutes(np.array([D1, D2]), idx)


def ts(day, hhmm):
    return f"{day}T{hhmm}:00+0530"


def test_open_fill_decided_previous_minute_and_first_bar_at_its_own_minute():
    m = mk()
    assert P.decision_key(m, ts("2025-03-04", "09:45"), float(m.idx[0, 0, 30]), 5) == (D1, 29)
    assert P.decision_key(m, ts("2025-03-04", "09:15"), float(m.idx[0, 0, 0]), 5) == (D1, 0)


def test_poc_close_checked_before_open():
    m = mk()
    b = 60
    m.idx[0, 0, b] = m.idx[0, 3, b + 14] + 0.05              # the open sits within tolerance of the close
    assert P.decision_key(m, ts("2025-03-04", "10:15"), float(m.idx[0, 3, b + 14]), 15, poc=True) == (D1, b + 14)


def test_intrabar_first_touch_and_untouched_falls_to_bar_end():
    m = mk()
    b = 90
    px = float(m.idx[0, 1, b + 3]) + 0.5
    m.idx[0, 1, b + 3] = px + 1
    for r in range(b, b + 3):
        m.idx[0, 1, r] = min(m.idx[0, 1, r], px - 5)
    assert P.decision_key(m, ts("2025-03-04", "10:45"), px, 5) == (D1, b + 3)
    assert P.decision_key(m, ts("2025-03-04", "10:45"), 99999.0, 5) == (D1, b + 4)
    assert P.decision_key(m, ts("2025-03-06", "10:45"), 22000.0, 5) is None          # a day not in the data


def test_overnight_position_and_state():
    m = mk()
    tr = dict(n=2, side=[1, -1], et=[ts("2025-03-04", "14:00"), ts("2025-03-05", "11:00")],
              ep=[float(m.idx[0, 0, 285]), float(m.idx[1, 0, 105])],
              xt=[ts("2025-03-05", "10:00"), ""], xp=[float(m.idx[1, 0, 45]), np.nan])
    iv = P.intervals(tr, m, 5)
    assert iv.shape == (2, 3)
    assert P.state_at(iv, D1 * 1000 + 284) == 1                # decided at 13:59's close
    assert P.state_at(iv, D1 * 1000 + 283) == 0
    assert P.state_at(iv, D2 * 1000 + 30) == 1                 # held overnight
    assert P.state_at(iv, D2 * 1000 + 44) == 0                 # exit decided at 09:59
    assert P.state_at(iv, D2 * 1000 + 200) == -1               # open at the data's end


def test_rules():
    assert P.keep("AGREE", 1, 1) and not P.keep("AGREE", 1, 0) and not P.keep("AGREE", -1, 1)
    assert P.keep("NOTOPP", 1, 0) and P.keep("NOTOPP", 1, 1) and not P.keep("NOTOPP", 1, -1)


def test_lookahead_later_decisions_never_change_earlier_state():
    m = mk()
    base = dict(n=1, side=[1], et=[ts("2025-03-04", "10:00")], ep=[float(m.idx[0, 0, 45])],
                xt=[ts("2025-03-04", "12:00")], xp=[float(m.idx[0, 0, 165])])
    plant = dict(n=2, side=[1, -1], et=base["et"] + [ts("2025-03-04", "13:00")],
                 ep=base["ep"] + [float(m.idx[0, 0, 225])], xt=base["xt"] + [""], xp=base["xp"] + [np.nan])
    a, b = P.intervals(base, m, 5), P.intervals(plant, m, 5)
    T_cut = D1 * 1000 + 224
    for T in range(D1 * 1000, T_cut):
        assert P.state_at(a, T) == P.state_at(b, T)
    assert P.state_at(b, D1 * 1000 + 224) == -1                # and the planted short shows from its own decision on


def test_twin_p_skipping_losers_beats_random_skips():
    import r227study as ST
    net = np.array([100.0] * 80 + [-300.0] * 20)
    keep = np.r_[np.ones(80, bool), np.zeros(20, bool)]           # skips exactly the losers
    assert ST.twin_p(net, keep, n=200) < 0.01
    keep2 = np.r_[np.zeros(20, bool), np.ones(80, bool)]          # skips winners
    assert ST.twin_p(net, keep2, n=200) > 0.5
    assert ST.twin_p(net, np.ones(100, bool), n=50) == 1.0        # nothing skipped


def test_filter_keep_reads_the_trades_own_index_and_decision_minute():
    import r227study as ST
    iv = {"NIFTY": np.array([[D1 * 1000 + 30, D1 * 1000 + 60, 1.0]])}
    day = pd.Timestamp.fromordinal(D1).date().isoformat()
    rows = [dict(und="NIFTY", day=day, er_sig=41, side="C"), dict(und="NIFTY", day=day, er_sig=41, side="P"),
            dict(und="NIFTY", day=day, er_sig=71, side="P"), dict(und="SENSEX", day=day, er_sig=41, side="P")]
    assert ST.filter_keep(rows, iv, "AGREE").tolist() == [True, False, False, False]
    assert ST.filter_keep(rows, iv, "NOTOPP").tolist() == [True, False, True, True]


def test_decision_minute_is_the_row_before_the_fill_row():
    import r227study as ST
    day = pd.Timestamp.fromordinal(D1).date().isoformat()
    assert ST.decision_T(dict(day=day, er_sig=31)) == D1 * 1000 + 30
    # a filter entry decided at the fill row's own minute must not count (that minute closes after the decision)
    iv = {"NIFTY": np.array([[D1 * 1000 + 31, P.INF, 1.0]])}
    assert ST.filter_keep([dict(und="NIFTY", day=day, er_sig=31, side="C")], iv, "AGREE").tolist() == [False]


def test_lookahead_gate_reads_r226_scramble():
    import r227study as ST
    assert ST.scramble_clean("strategy_trend_following_breakout_vOfNuQ8n") is True
    assert ST.scramble_clean("no_such_strategy") is False
    g = ST.gates({p: dict(net2=1) for p in ("P1", "P2", "P3")} | dict(ruin=0.1), {p: dict(net2=0) for p in ("P1", "P2", "P3")} |
                 dict(ruin=0.2), 0.01, 0.001, True, False)
    assert g["lookahead"] is False and g["passed"] is False
