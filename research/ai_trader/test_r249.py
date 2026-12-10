"""Tests for R249: the forward expiry calendar, the frozen model's scoring, the picks, the ledger and the verdict lines."""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r230data as DA  # noqa: E402
import r230features as FE  # noqa: E402
import r249cal as FC  # noqa: E402
import r249forward as FW  # noqa: E402

HOL = {date(2026, 11, 24), date(2026, 12, 25)}


# ------------------------------------------------------------------------------------------------ the calendar
def test_the_holiday_file_lists_what_was_published():
    assert FC.holidays() == HOL
    assert FC.holidays(date(2025, 12, 11)) == set()                 # the list came out on 12 Dec 2025
    assert FC.holidays(date(2026, 11, 16)) == HOL


def test_weekly_expiries_and_the_holiday_shift():
    assert FC.next_expiry("NIFTY", date(2026, 11, 16), HOL) == date(2026, 11, 17)        # Monday -> Tuesday
    assert FC.next_expiry("NIFTY", date(2026, 11, 17), HOL) == date(2026, 11, 17)        # the expiry day itself
    assert FC.next_expiry("NIFTY", date(2026, 11, 18), HOL) == date(2026, 11, 23)        # Tuesday 24 Nov is closed -> Monday
    assert FC.next_expiry("NIFTY", date(2026, 11, 25), HOL) == date(2026, 12, 1)
    assert FC.next_expiry("SENSEX", date(2026, 11, 16), HOL) == date(2026, 11, 19)       # Thursday
    assert FC.next_expiry("SENSEX", date(2026, 12, 23), HOL) == date(2026, 12, 24)       # Thursday, the day before Christmas


def test_monthly_expiries_are_the_last_tuesday_and_roll_over():
    for u in ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"):
        assert FC.next_expiry(u, date(2026, 11, 16), HOL) == date(2026, 11, 23)          # last Tuesday 24 Nov closed -> Monday
        assert FC.next_expiry(u, date(2026, 11, 25), HOL) == date(2026, 12, 29)
        assert FC.next_expiry(u, date(2026, 12, 30), HOL) == date(2027, 1, 26)           # the year rolls


def test_days_to_expiry_count_trading_days_only():
    assert FC.dte("NIFTY", date(2026, 11, 17), HOL) == 0
    assert FC.dte("NIFTY", date(2026, 11, 16), HOL) == 1
    assert FC.dte("NIFTY", date(2026, 11, 18), HOL) == 3                                 # Thu, Fri, Mon (the weekend is skipped)
    assert FC.dte("NIFTY", date(2026, 11, 25), HOL) == 4                                 # Thu, Fri, Mon, Tue
    assert FC.dte("SENSEX", date(2026, 12, 24), HOL) == 0
    assert FC.dte("SENSEX", date(2026, 12, 28), HOL) == 3                                # Tue, Wed, Thu 31 Dec
    assert FC.dte("BANKNIFTY", date(2026, 12, 23), HOL) == 3                             # Thu 24, (Fri closed), Mon 28, Tue 29
    assert FC.dte("BANKNIFTY", date(2026, 12, 23), set()) == 4                           # with Christmas not known: one more


def test_calendar_problems_stop_a_run():
    ok = [date(2026, 11, 16), date(2026, 11, 17), date(2026, 11, 18)]
    assert FC.problems(ok) == []
    assert FC.problems([]) == []
    gap = FC.problems([date(2026, 11, 16), date(2026, 11, 18)])                          # Tuesday 17 Nov missing, not a listed holiday
    assert len(gap) == 1 and "2026-11-17" in gap[0]
    assert FC.problems([date(2026, 11, 23), date(2026, 11, 25)]) == []                   # 24 Nov is listed: no problem
    assert any("weekend" in p for p in FC.problems([date(2026, 11, 20), date(2026, 11, 21)]))
    assert any("listed holiday" in p for p in FC.problems([date(2026, 11, 23), date(2026, 11, 24)]))
    late = FC.problems([date(2026, 12, 29), date(2026, 12, 30)])                         # 30 Dec: NIFTY's expiry is 5 Jan 2027
    assert len(late) == 1 and "2026-12-30" in late[0] and "not entered" in late[0]
    assert FC.problems([date(2026, 12, 28), date(2026, 12, 29)]) == []                   # SENSEX 31 Dec, the rest 29 Dec: all 2026


def test_the_research_pipeline_is_unchanged_by_default():
    import os
    if not os.environ.get("IRAALGO_AI_CACHE"):
        assert DA.C == Path("~/.cache/iraalgo/ai").expanduser()
    if not os.environ.get("IRAALGO_AI_LAST"):
        assert DA.LAST == date(2026, 11, 13)
    if not os.environ.get("IRAALGO_AI_EXPIRY_CALENDAR_FROM"):
        assert FE.CAL_FROM is None
    assert FW.FROZEN == Path("~/.cache/iraalgo/ai/frozen_r249").expanduser()             # never the forward cache
    assert FW.FREEZE_DAY == date(2026, 11, 13).toordinal()


# ------------------------------------------------------------------------------------------------ the frozen model
SMALL = dict(n_estimators=20, learning_rate=0.1, num_leaves=7, min_child_samples=20, random_state=1, verbose=-1)


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    rng = np.random.default_rng(0)
    A = rng.normal(size=(3000, 4))
    tr = pd.DataFrame(A, columns=list("abcd"))
    tr["net2"] = 800 * A[:, 0] + 300 * rng.normal(size=3000)
    clfs, regs = FW.fit(tr, list("abcd"), SMALL)
    folder = tmp_path_factory.mktemp("frozen")
    s = FW.save(folder, clfs, regs, list("abcd"), A)
    return dict(folder=folder, A=A, s=s, clfs=clfs, regs=regs)


def test_the_saved_model_scores_like_the_one_in_memory(frozen):
    fz = FW.load(frozen["folder"])
    assert fz["cols"] == list("abcd") and len(fz["clfs"]) == len(fz["regs"]) == 3
    p0, e0 = FW.raw(frozen["clfs"], frozen["regs"], frozen["A"])
    p1, e1 = FW.raw(fz["clfs"], fz["regs"], frozen["A"])
    assert np.abs(p0 - p1).max() < 1e-12 and np.abs(e0 - e1).max() < 1e-9
    assert np.allclose(FW.score(fz, frozen["A"]), frozen["s"]["s_tr"])                   # a training row scores as it did at the freeze
    assert fz["thr"] == pytest.approx(float(np.quantile(frozen["s"]["s_tr"], 0.95)))
    assert 0.03 < (FW.score(fz, frozen["A"]) >= fz["thr"]).mean() < 0.07                 # about the top 5%
    assert FW.sha(frozen["folder"]) == FW.sha(frozen["folder"]) and len(FW.sha(frozen["folder"])) == 8


def test_a_row_is_scored_on_its_own_and_good_rows_score_higher(frozen):
    fz = FW.load(frozen["folder"])
    B = np.random.default_rng(1).normal(size=(200, 4))
    s = FW.score(fz, B)
    assert np.array_equal(s[:50], FW.score(fz, B[:50]))                                  # the rest of the batch changes nothing
    assert np.array_equal(s[::-1], FW.score(fz, B[::-1]))
    assert ((s >= 0) & (s <= 1)).all() and len(FW.score(fz, B[:0])) == 0
    assert s[B[:, 0] > 1].mean() > s[B[:, 0] < -1].mean() + 0.3                          # it learned that column a pays


# ------------------------------------------------------------------------------------------------ picks, ledger, verdict
def _props(rows):
    return pd.DataFrame(rows, columns=["day", "dm", "und", "strat", "side", "score", "xr", "net2"])


def test_picks_never_trade_donchian_and_keep_the_day_rules():
    t = _props([
        (1, 19, "NIFTY", "DON20", 1, 0.99, 50, 0.0),          # Donchian: never, whatever its score
        (1, 19, "NIFTY", "BREADTH", 1, 0.99, 50, 0.0),
        (1, 19, "NIFTY", "EMA", 1, 0.96, 50, 0.0),            # taken; NIFTY busy to minute 50
        (1, 19, "NIFTY", "BB", 1, 0.97, 50, 0.0),             # same minute, better score: this one is first
        (1, 29, "NIFTY", "RSI", -1, 0.99, 60, 0.0),           # NIFTY still busy
        (1, 29, "SENSEX", "RSI", -1, 0.90, 60, 0.0),          # under the threshold
        (1, 34, "SENSEX", "ORB15", 1, 0.95, 65, 0.0),         # at the threshold: taken
        (1, 54, "NIFTY", "ST", 1, 0.98, 85, 0.0),             # NIFTY free again: the day's third
        (1, 99, "BANKNIFTY", "PIVOT", 1, 0.99, 130, 0.0),     # a fourth: no
        (2, 4, "NIFTY", "R52", 1, 0.99, 35, 0.0),             # a new day starts clean
    ])
    p = FW.pick(t, 0.95)
    assert list(zip(p.day, p.dm, p.und, p.strat)) == [(1, 19, "NIFTY", "BB"), (1, 34, "SENSEX", "ORB15"), (1, 54, "NIFTY", "ST"), (2, 4, "NIFTY", "R52")]
    assert not p.strat.isin(FW.DONCHIAN).any()
    assert len(FW.pick(t[t.strat.isin(FW.DONCHIAN)], 0.0)) == 0


def test_the_rule_is_the_named_cell():
    assert (FW.TGT, FW.STOP, FW.HOLD_MIN, FW.MAX_DAY) == (0.10, 0.15, 30, 3)
    assert FW.DONCHIAN == ("DON20", "BREADTH") and FW.REVIEWS == (20, 60, 120) and FW.WIN_BAR == 0.55


def _ledger(rows):
    return pd.DataFrame([dict(date="x", time="x", und=u, strat=s, side="CE", score=0.97, net1=n, net2=n, day=d, dm=m) for d, m, u, s, n in rows],
                        columns=FW.LEDGER_COLS)


def test_ledger_rows_show_the_fill_minute():
    P = pd.DataFrame(dict(day=[date(2026, 11, 16).toordinal()], dm=[4], und=["NIFTY"], strat=["R52"], side=[-1], score=[0.97123], net1=[310.04], net2=[250.06]))
    r = FW._ledger_rows(P).iloc[0]
    assert (r.date, r.time, r.side, r.score, r.net1, r.net2) == ("2026-11-16", "09:20", "PE", 0.9712, 310.0, 250.1)
    assert list(FW._ledger_rows(P).columns) == FW.LEDGER_COLS


def test_the_ledger_is_append_only():
    first = _ledger([(10, 19, "NIFTY", "BB", 200.0), (12, 34, "SENSEX", "EMA", -300.0)])
    L, ch = FW.append_ledger(_ledger([]), first, 0)
    assert len(L) == 2 and ch == 0
    # a later run: day 10's pick is different now, day 11 (judged, no trade then) shows a pick, day 13 is new
    again = _ledger([(10, 24, "NIFTY", "RSI", 999.0), (11, 19, "NIFTY", "BB", 999.0), (12, 34, "SENSEX", "EMA", -300.0), (13, 19, "NIFTY", "ST", 150.0)])
    L2, ch2 = FW.append_ledger(L, again, 12)
    assert list(L2.day) == [10, 12, 13] and list(L2.net2) == [200.0, -300.0, 150.0]      # first seen wins; only day 13 is added
    assert ch2 == 2                                                                      # days 10 and 11 would now differ: reported
    assert FW.append_ledger(L2, again, 13)[0].equals(L2)                                 # re-running adds nothing


def test_the_review_numbers_count_every_session():
    L = _ledger([(10, 19, "NIFTY", "BB", 200.0), (10, 60, "SENSEX", "BB", -500.0), (12, 34, "SENSEX", "EMA", 100.0)])
    s = FW.summary(L, np.array([10, 11, 12, 13]))
    assert (s["sessions"], s["trades"], s["per_day"], s["win"], s["net2"], s["worst_day"], s["max_dd"]) == (4, 3, 0.75, 0.6667, -200, -300, 300)
    e = FW.summary(L, np.array([11]))
    assert (e["sessions"], e["trades"], e["win"], e["net2"]) == (1, 0, None, 0)


def test_the_verdict_lines_are_the_pre_registered_ones():
    assert FW.verdict(20, 5000, 4000, 0.70).startswith("too early")
    assert FW.verdict(60, 5000, 4000, 0.55) == "holding"
    assert FW.verdict(60, 5000, 4000, 0.549).startswith("undecided: continue")           # money but not the win rate
    assert FW.verdict(60, 100, -50, 0.70).startswith("undecided: continue")              # 1x positive, 2x not
    assert FW.verdict(60, 0, -50, 0.70) == "failed"
    assert FW.verdict(60, -1, -50, None) == "failed"
    assert FW.verdict(120, 5000, 4000, 0.60) == "holding"
    assert FW.verdict(120, 100, -50, 0.60).endswith("not confirmed")
    assert FW.verdict(120, -100, -500, 0.60) == "failed"


def test_forward_days_stop_on_a_calendar_problem():
    o = date(2026, 11, 13).toordinal()
    rows = pd.DataFrame(dict(und="NIFTY", day=[o - 1, o, o + 3, o + 4]))                 # Mon 16, Tue 17 Nov after the freeze
    assert list(FW.forward_days(rows)) == [o + 3, o + 4]
    assert len(FW.forward_days(rows[rows.day <= o])) == 0
    with pytest.raises(SystemExit):
        FW.forward_days(pd.DataFrame(dict(und="NIFTY", day=[o + 3, o + 5])))            # Tue 17 Nov missing and not a holiday


def test_event_dates_must_be_entered_before_their_sessions():
    ev = pd.DataFrame(dict(kind=["fomc", "fomc", "budget"], date=[date(2026, 12, 9), date(2027, 1, 27), date(2026, 2, 1)]))
    assert FW.event_problems([], ev) == []
    assert FW.event_problems([date(2026, 12, 15), date(2027, 1, 27)], ev) == []
    late = FW.event_problems([date(2027, 1, 28)], ev)                                   # past the last FOMC date entered
    assert len(late) == 1 and "FOMC" in late[0]
    ev2 = pd.concat([ev, pd.DataFrame(dict(kind=["fomc"], date=[date(2027, 3, 17)]))])
    assert FW.event_problems([date(2027, 1, 29)], ev2) == []                            # before 1 Feb: no budget needed yet
    b = FW.event_problems([date(2027, 2, 1)], ev2)
    assert len(b) == 1 and "Budget" in b[0]
    ev3 = pd.concat([ev2, pd.DataFrame(dict(kind=["budget"], date=[date(2027, 2, 1)]))])
    assert FW.event_problems([date(2027, 2, 1)], ev3) == []
    assert FW.event_problems([date(2026, 11, 16)]) == []                                 # the real files cover the first forward sessions
