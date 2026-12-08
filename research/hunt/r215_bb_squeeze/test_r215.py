"""R215 tests: Bollinger bandwidth, the causal squeeze (closed bars only), bars across days, the skip semantics and parity
with R214's S0. Plain-English notes, 2 Dec 2026.

    python3 -m pytest research/hunt/r215_bb_squeeze/test_r215.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for p in (HERE, HERE.parent / "r214_delta_strike", ROOT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import r215squeeze as SQ  # noqa: E402
from research.validation import robust as RB  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()
HAVE_CACHE = (CACHE / "r214/chain_R51.npz").exists() and (CACHE / "r215/idx_main_NIFTY.npz").exists()


def walk(n_days=30, seed=0, start=20000.0):
    rng = np.random.default_rng(seed)
    x = start + np.cumsum(rng.normal(0, 5, size=n_days * SQ.NMIN))
    dn = np.arange(738000, 738000 + n_days)
    return dn, x.reshape(n_days, SQ.NMIN)


# ------------------------------------------------------------------------------------------------ Bollinger
def test_bandwidth_matches_hand_computation():
    c = np.array([10, 11, 12, 13, 12, 11, 10, 12, 14, 15, 13, 12], float)
    b = SQ.bands(c, 5, 2.0)
    for j in range(len(c)):
        if j < 4:
            assert np.isnan(b["bw"][j])
            continue
        w = c[j - 4:j + 1]
        mid, sd = w.mean(), w.std(ddof=0)
        assert b["mid"][j] == pytest.approx(mid)
        assert b["up"][j] == pytest.approx(mid + 2 * sd)
        assert b["lo"][j] == pytest.approx(mid - 2 * sd)
        assert b["bw"][j] == pytest.approx(4 * sd / mid)


def test_bandwidth_rank_does_not_depend_on_the_multiplier():
    _, x = walk(5)
    c = x.reshape(-1)[::5]
    f15 = SQ.squeeze_flags(SQ.bands(c, 20, 1.5)["bw"], 20)
    f25 = SQ.squeeze_flags(SQ.bands(c, 20, 2.5)["bw"], 20)
    assert np.array_equal(np.nan_to_num(f15, nan=-1), np.nan_to_num(f25, nan=-1))


def test_squeeze_flags_window_and_strict_rank():
    bw = np.arange(1, 131, dtype=float)[::-1].copy()         # falling: every new value is the lowest of its window
    f = SQ.squeeze_flags(bw, 20)
    assert np.isnan(f[:119]).all() and (f[119:] == 1.0).all()
    bw2 = np.arange(1, 131, dtype=float)                       # rising: every new value is the highest
    assert (SQ.squeeze_flags(bw2, 20)[119:] == 0.0).all()
    # exactly at the edge: 24 of 120 strictly below -> 20% -> not under 20% -> no squeeze; 23 below -> squeeze
    w = np.r_[np.arange(24), np.full(95, 100.0), 24.0]
    assert SQ.squeeze_flags(w, 20)[-1] == 0.0
    w = np.r_[np.arange(23), np.full(96, 100.0), 23.0]
    assert SQ.squeeze_flags(w, 20)[-1] == 1.0
    w[50] = np.nan
    assert np.isnan(SQ.squeeze_flags(w, 20)[-1])


# ------------------------------------------------------------------------------------------------ bars across days
def test_fold_bars_from_0915_across_days_and_gaps():
    dn, x = walk(2)
    x[0, 5:10] = np.nan                                         # bar 1 of day 1 has no minute: not formed
    x[1, 7] = np.nan                                            # a gap inside bar 1 of day 2: close = its last minute
    bd, bk, cl = SQ.fold(dn, x, 5)
    assert len(cl) == 75 + 74
    assert (bd[:74] == dn[0]).all() and (bd[74:] == dn[1]).all()
    assert 1 not in set(bk[:74]) and bk[74] == 0
    assert cl[0] == x[0, 4] and cl[74 + 1] == x[1, 9]
    bd30, bk30, cl30 = SQ.fold(dn, x, 30)
    assert (bk30[bd30 == dn[1]] == np.arange(13)).all()         # 12 whole bars + the 15:15 - 15:30 part
    assert cl30[-1] == x[1, 374]


def test_history_runs_across_days():
    """A signal on the second bar of a day reads the bars of the day before (no reset at the open)."""
    dn, x = walk(4)
    B = SQ.Bars(dn, x, 5)
    s = B.signal_bar(int(dn[3]), 10)                            # bar 1 of day 4 (09:20 - 09:25) ends at er_sig 10
    assert B.bday[s] == dn[3] and B.bk[s] == 1
    assert B.bday[s - 6] == dn[2]                               # bars s-6 .. s-1 reach into day 3
    # with one day only there is not enough history: the signal is taken, as missing
    B1 = SQ.Bars(dn[:1], x[:1], 5)
    assert SQ.decide(B1, SQ.Spec("F1"), int(dn[0]), 10, "C") == (True, "missing")
    assert SQ.decide(B1, SQ.Spec("F2"), int(dn[0]), 10, "C") == (True, "missing")


def test_signal_bar_not_formed_is_missing():
    dn, x = walk(4)
    x[3, 5:10] = np.nan
    B = SQ.Bars(dn, x, 5)
    assert B.signal_bar(int(dn[3]), 10) == -1
    assert SQ.decide(B, SQ.Spec("F1"), int(dn[3]), 10, "P") == (True, "missing")


# ------------------------------------------------------------------------------------------------ the decision
def test_f2_is_f1_inverted_and_f3_needs_the_breakout_side():
    dn, x = walk(6, seed=3)
    B = SQ.Bars(dn, x, 5)
    seen = {"squeeze": 0, "none": 0}
    for er in range(10, 370, 5):
        for side in ("C", "P"):
            k1, s1 = SQ.decide(B, SQ.Spec("F1"), int(dn[5]), er, side)
            k2, s2 = SQ.decide(B, SQ.Spec("F2"), int(dn[5]), er, side)
            k3, _ = SQ.decide(B, SQ.Spec("F3"), int(dn[5]), er, side)
            assert s1 == s2 and k1 == (s1 == "squeeze") and k2 == (not k1)
            seen[s1] += 1
            if k3:
                assert k1
                s = B.signal_bar(int(dn[5]), er)
                b = B.band(20, 2.0)
                assert (B.cl[s] > b["up"][s]) if side == "C" else (B.cl[s] < b["lo"][s])
    assert seen["squeeze"] > 0 and seen["none"] > 0


def test_squeeze_reads_only_bars_before_the_signal_bar():
    """Changing the signal bar itself, or anything later, never changes F1 / F2; F3 reads the signal bar's close only."""
    dn, x = walk(6, seed=4)
    B = SQ.Bars(dn, x, 5)
    er = 200
    s = B.signal_bar(int(dn[5]), er)
    base = {k: SQ.decide(B, SQ.Spec(k), int(dn[5]), er, "C") for k in ("F1", "F2")}
    B.cl = B.cl.copy()
    B.cl[s:] = B.cl[s:] * 1.5
    B._b, B._f = {}, {}
    for k in ("F1", "F2"):
        assert SQ.decide(B, SQ.Spec(k), int(dn[5]), er, "C") == base[k]


@pytest.mark.parametrize("kind", ["F1", "F2", "F3"])
@pytest.mark.parametrize("tf", [5, 15, 30])
def test_scramble_guard_on_minutes(kind, tf):
    """robust.scramble_guard: every minute from the signal minute on replaced by noise leaves the decision unchanged."""
    dn, x = walk(25, seed=tf)
    flat = x.reshape(-1)
    spec = SQ.Spec(kind)
    for er in (tf * 2, tf * 5, 330 - 330 % tf):
        t = 23 * SQ.NMIN + er - 1                              # day 24 of 25, the minute before er_sig

        def fn(block, tt, er=er):
            return SQ.decide_from_minutes(block, tt, dn, spec, tf, int(dn[23]), er, "C")
        assert RB.scramble_guard(fn, flat, t)


def test_scramble_guard_catches_a_leak():
    """Negative control: a decision that reads the bar after the signal bar (minutes from er_sig on) is caught."""
    dn, x = walk(25, seed=9)
    flat = x.reshape(-1)
    er = 100
    t = 23 * SQ.NMIN + er - 1

    def leaky(block, tt):
        B = SQ.Bars(dn, np.asarray(block, float).reshape(len(dn), SQ.NMIN), 5)
        s = B.signal_bar(int(dn[23]), er) + 1                   # the NEXT bar: minutes 100 - 104, after t
        return float(B.cl[s])
    assert not RB.scramble_guard(leaky, flat, t)

    def fair(block, tt):
        B = SQ.Bars(dn, np.asarray(block, float).reshape(len(dn), SQ.NMIN), 5)
        return float(B.cl[B.signal_bar(int(dn[23]), er)])       # the signal bar itself: minutes 95 - 99, at or before t
    assert RB.scramble_guard(fair, flat, t)


# ------------------------------------------------------------------------------------------------ skip semantics
class FakeStrat:
    def __init__(self, sid, want=None, elig=None):
        self.sid, self.want = sid, want
        self.extra = {"liq": {"elig": elig, "unit": np.array([1, 1, 1, 2]), "er_sig": np.array([10, 20, 60, 10])}}
        self.U = None

    def realise(self, pos):
        if self.sid == "LIQK75":
            L = self.extra["liq"]
            xr = np.array([50, 30, 80, 20])                      # candidate 0 holds book 1 until row 50
            import r214study as S14
            idx = S14.walk_units(L["unit"], L["er_sig"], xr, L["elig"])
            lots = np.zeros(4, int)
            lots[idx] = 1
        else:
            lots = self.want.copy()
        return dict(lots=lots, pos=pos)


def test_skip_r51_r72_is_not_rewalked():
    import r215study as ST
    S = FakeStrat("R72C", want=np.array([2, 1, 0, 2]))
    R = ST.realise(S, np.zeros(4, int), np.array([True, False, True, True]))
    assert R["lots"].tolist() == [2, 0, 0, 2]                    # skipped row takes 0 lots; nothing new is added
    assert S.want.tolist() == [2, 1, 0, 2]                       # the strategy itself is untouched


def test_skip_liquidity_is_rewalked():
    import r215study as ST
    S = FakeStrat("LIQK75", elig=np.array([True, True, True, True]))
    R0 = ST.realise(S, np.zeros(4, int), np.ones(4, bool))
    assert R0["lots"].tolist() == [1, 0, 1, 1]                   # candidate 1 (er 20) falls inside candidate 0's trade
    R = ST.realise(S, np.zeros(4, int), np.array([False, True, True, True]))
    assert R["lots"].tolist() == [0, 1, 1, 1]                    # skip 0 -> the book is free for candidate 1
    assert S.extra["liq"]["elig"].all()


def test_variants_are_27_with_one_step_neighbours():
    v = SQ.variants()
    assert len(v) == 27 and len({x.name for x in v}) == 27
    assert [x.name for x in v[:9]] == ["F1", "F1_X10", "F1_X30", "F1_K3", "F1_K12", "F1_L15", "F1_L30", "F1_m1.5", "F1_m2.5"]


# ------------------------------------------------------------------------------------------------ parity with R214 S0
@pytest.mark.skipif(not HAVE_CACHE, reason="needs ~/.cache/iraalgo/r214 and r215 (outside git)")
def test_parity_with_r214_s0():
    import r214study as S14
    import r215study as ST
    r214 = json.loads((HERE.parent / "r214_delta_strike/results/results.json").read_text())["results"]
    extra = dict(liq=S14.liq_frame(), r72=S14.r72_frame())
    for sid, u in ST.UNI.items():
        U = S14.Uni(u)
        S = S14.Strat(sid, U, extra)
        pos0, _ = U.picks("S0", S.key)
        R0 = ST.realise(S, pos0, np.ones(U.n, bool))
        for b in ("pre", "T1", "T2", "T3", "T1T3"):
            x = S14.span_stats(R0, U, (U.span == b) if b != "T1T3" else np.isin(U.span, ST.BLOCKS))
            assert (x["trades"], x["net"], x["net_1x"]) == (r214[sid]["S0"][b]["trades"], r214[sid]["S0"][b]["net"],
                                                            r214[sid]["S0"][b]["net_1x"])


@pytest.mark.skipif(not HAVE_CACHE, reason="needs the caches")
def test_results_f1_reproduce():
    """The written F1 rows equal a fresh computation (the study is deterministic)."""
    import r214study as S14
    import r215study as ST
    res = json.loads((HERE / "results/results.json").read_text())["results"]
    U = S14.Uni("R51")
    S = S14.Strat("R51V3", U, dict(liq=None, r72=None))
    info = ST.signal_info("R51", U)
    keep = ST.K_of(S, info, ST.BarBank("main"), "F1")
    pos0, _ = U.picks("S0", S.key)
    R = ST.realise(S, pos0, keep)
    x = S14.span_stats(R, U, np.isin(U.span, ST.BLOCKS))
    assert (x["trades"], x["net"]) == (res["R51V3"]["F1"]["T1T3"]["trades"], res["R51V3"]["F1"]["T1T3"]["net"])
