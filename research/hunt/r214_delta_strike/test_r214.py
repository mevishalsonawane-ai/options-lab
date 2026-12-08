"""R214 tests: Black-76 IV and delta (parity with the phone's method in R213 Y), the causal OI rank (the previous minute
only), the 1-ITM fallback, the expiry lookup, the re-walk copy and whole-lot pricing.

    python3 -m pytest research/hunt/r214_delta_strike/test_r214.py -q
"""
from __future__ import annotations

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r214chain as CH  # noqa: E402

CACHE = Path("~/.cache/iraalgo").expanduser()


def _y():
    """R213 Y's own module (the phone's IV), loaded from its file without running its main."""
    spec = importlib.util.spec_from_file_location("r213y", HERE.parent / "r213_liq_enhance" / "Y" / "r213y.py")
    m = importlib.util.module_from_spec(spec)
    argv = sys.argv
    sys.argv = [argv[0], str(HERE.parents[2])]
    try:
        spec.loader.exec_module(m)
    finally:
        sys.argv = argv
    return m


# ------------------------------------------------------------------------------------------------ Black-76
def test_b76_put_call_parity_and_delta_relation():
    f, k, t, s = 24000.0, 23900.0, 5 / 365, 0.14
    c, p = float(CH.b76(f, k, t, s, True)), float(CH.b76(f, k, t, s, False))
    assert c - p == pytest.approx(f - k, abs=1e-6)                      # r = 0: C - P = F - K
    dc, dp = float(CH.delta(f, k, t, s, True)), float(CH.delta(f, k, t, s, False))
    assert dc - dp == pytest.approx(1.0, abs=1e-12)
    h = 0.01                                                              # delta is dPrice / dF
    fd = (float(CH.b76(f + h, k, t, s, True)) - float(CH.b76(f - h, k, t, s, True))) / (2 * h)
    assert dc == pytest.approx(fd, abs=1e-6)


def test_iv_round_trip_and_parity_with_phone_method():
    Y = _y()
    rng = np.random.default_rng(0)
    for _ in range(40):
        f = rng.uniform(15000, 60000)
        k = f * rng.uniform(0.97, 1.03)
        t = rng.uniform(0.5, 30) / 365
        s = rng.uniform(0.08, 0.6)
        call = bool(rng.integers(0, 2))
        px = float(CH.b76(f, k, t, s, call))
        if px <= max(f - k if call else k - f, 0) + 0.05:
            continue
        got = float(CH.iv(px, f, k, t, call)[0])
        assert got == pytest.approx(s, rel=1e-6)
        assert got * 100 == pytest.approx(Y.iv_pct(px, f, k, t, call), rel=1e-8)     # the phone's (R213 Y's) method
        assert float(CH.b76(f, k, t, 0.2, True)) == pytest.approx(Y.b76(f, k, t, 0.2, True), rel=1e-12)


def test_iv_missing_cases_and_years_to():
    assert np.isnan(CH.iv(5.0, 24000, 23900, 0.01, True)[0])            # under intrinsic: no time value
    assert np.isnan(CH.iv(np.nan, 24000, 24000, 0.01, True)[0])
    assert np.isnan(CH.iv(100.0, 24000, 24000, 0.0, True)[0])           # no time
    Y = _y()
    assert CH.years_to(date(2026, 3, 2), 100, date(2026, 3, 5)) == pytest.approx(Y.years_to(date(2026, 3, 2), 100,
                                                                                            date(2026, 3, 5)))
    # 09:15 + 375 rows: the close of the last minute (15:30) on the expiry day leaves no time
    assert CH.years_to(date(2026, 3, 5), 374, date(2026, 3, 5)) == pytest.approx(0.0, abs=1e-12)


def test_greeks_no_time_value_is_delta_one():
    strikes = np.array([23800.0, 24000.0])
    inp = dict(close=np.array([199.0, 50.0]), fwd=np.array([24000.0, 24000.0]), cm=np.array([99, 99]))
    g = CH.greeks(inp, strikes, True, date(2026, 3, 2), date(2026, 3, 5))
    assert g["notv"][0] and g["adelta"][0] == 1.0                          # 200 intrinsic, 199 price
    assert not g["notv"][1] and 0.4 < g["adelta"][1] < 0.6                 # ATM


# ------------------------------------------------------------------------------------------------ causal inputs
def _chain(er=100):
    oi = np.full((CH.NJ, 375), np.nan)
    close = np.full((CH.NJ, 375), np.nan)
    vol = np.zeros((CH.NJ, 375))
    for i in range(CH.NJ):
        oi[i, :er] = 1000 + 10 * i
        close[i, :er] = 100 + i
        vol[i, :er] = 5
    return oi, close, vol, np.full(375, 24000.0)


def test_inputs_read_only_minutes_before_the_fill():
    er = 100
    oi, close, vol, fwd = _chain(er)
    base = CH.inputs_at(oi, close, vol, fwd, er)
    oi2, close2, vol2, fwd2 = oi.copy(), close.copy(), vol.copy(), fwd.copy()
    for a in (oi2, close2, vol2):
        a[:, er:] = 9e9                                                    # the fill minute and later: noise
    fwd2[er:] = 1.0
    got = CH.inputs_at(oi2, close2, vol2, fwd2, er)
    for k in base:
        assert np.allclose(base[k], got[k], equal_nan=True), k


def test_oi_is_the_previous_minute_print():
    er = 100
    oi, close, vol, fwd = _chain(er)
    oi[3, er - 1] = 7.0                                                    # the newest print wins
    oi[4, er - 1] = np.nan                                                 # missing at er-1: the print at er-2
    oi[4, er - 2] = 55.0
    oi[5, er - 3:er] = np.nan                                              # nothing in [er-3, er-1]: missing (no carry)
    oi[6, er] = 1e9                                                        # the fill minute: never read
    x = CH.inputs_at(oi, close, vol, fwd, er)
    assert x["oi"][3] == 7.0 and x["oi"][4] == 55.0 and np.isnan(x["oi"][5]) and x["oi"][6] == 1000 + 60
    assert x["vol5"][0] == 25.0                                            # er-5 .. er-1


def test_rank_by_oi_then_volume_and_by_volume():
    oi = np.full(CH.NJ, np.nan)
    vol = np.zeros(CH.NJ)
    a = CH.ATM_I
    oi[a - 2], oi[a], oi[a + 1], oi[a + 3], oi[a + 6] = 500, 900, 900, 100, 99999   # a+6 is outside +/- 5
    vol[a], vol[a + 1], vol[a - 2], vol[a + 3] = 10, 20, 50, 70
    assert CH.rank_top(oi, vol, 5, "oi") == [a + 1, a, a - 2]                       # the 900 tie goes to more volume
    assert CH.rank_top(oi, vol, 5, "vol") == [a + 3, a - 2, a + 1]
    assert CH.rank_top(oi, vol, 7, "oi")[0] == a + 6                                # the wider window sees it
    oi2 = np.full(CH.NJ, np.nan)
    oi2[a], oi2[a + 1] = 10, 20
    assert CH.rank_top(oi2, vol, 5) == []                                           # fewer than 3 OI prints


# ------------------------------------------------------------------------------------------------ the rules and fallback
def _gr(adelta):
    return dict(adelta=np.asarray(adelta, float))


def test_s1_picks_highest_delta_of_top3_and_falls_back():
    a = CH.ATM_I
    oi = np.full(CH.NJ, np.nan)
    oi[a - 3], oi[a], oi[a + 2] = 300, 900, 600           # call side: a-3 is 3-ITM
    inp = dict(oi=oi, vol5=np.zeros(CH.NJ))
    ad = np.linspace(0.95, 0.05, CH.NJ)                     # calls: delta falls with the strike
    assert CH.choose("S1", "C", inp, _gr(ad)) == (a - 3, "")
    ad2 = ad.copy()
    ad2[a + 2] = np.nan                                     # an IV missing among the top 3
    assert CH.choose("S1", "C", inp, _gr(ad2)) == (CH.S0_I["C"], "iv")
    oi3 = np.full(CH.NJ, np.nan)
    oi3[a] = 5
    assert CH.choose("S1", "C", dict(oi=oi3, vol5=np.zeros(CH.NJ)), _gr(ad)) == (CH.S0_I["C"], "oi")
    assert CH.choose("S0", "P", inp, _gr(ad)) == (CH.S0_I["P"], "")
    assert CH.S0_I["C"] == a - 1 and CH.S0_I["P"] == a + 1


def test_s2_is_two_itm_unless_ivs_reverse_and_s3_nearest():
    a = CH.ATM_I
    ad_put = np.linspace(0.05, 0.95, CH.NJ)                 # puts: delta grows with the strike
    inp = dict(oi=np.full(CH.NJ, 1.0), vol5=np.zeros(CH.NJ))
    assert CH.choose("S2", "P", inp, _gr(ad_put)) == (a + 2, "")
    rev = ad_put.copy()
    rev[a + 1] = 0.99                                       # own IVs reverse the order: 1-ITM wins
    assert CH.choose("S2", "P", inp, _gr(rev)) == (a + 1, "")
    ad = np.full(CH.NJ, np.nan)
    ad[a - 1], ad[a - 2], ad[a - 3] = 0.55, 0.64, 0.72
    assert CH.choose("S3_60", "C", inp, _gr(ad)) == (a - 2, "")
    assert CH.choose("S3_70", "C", inp, _gr(ad)) == (a - 3, "")
    assert CH.choose("S3_60", "C", inp, _gr(np.full(CH.NJ, np.nan))) == (CH.S0_I["C"], "nodelta")


def test_expiry_lookup():
    fl = [date(2026, 10, 6), date(2026, 10, 13), date(2026, 10, 20)]
    assert CH.expiry_for(date(2026, 10, 7), fl, True) == date(2026, 10, 13)
    assert CH.expiry_for(date(2026, 10, 13), fl, True) == date(2026, 10, 13)
    assert CH.expiry_for(date(2026, 10, 22), fl, True) == date(2026, 10, 27)          # after the last flag: +7 days
    assert CH.expiry_for(date(2026, 11, 5), [date(2026, 10, 27)], False) == date(2026, 11, 24)   # last Tuesday
    assert CH.expiry_for(date(2026, 1, 1), fl, True) == date(2026, 10, 6)
    assert CH.expiry_for(date(2026, 10, 1), [], True) is None


# ------------------------------------------------------------------------------------------------ re-walk and lots
def test_walk_copy_matches_r213_walk():
    import r214study as ST
    sys.path.insert(0, str(HERE.parent / "r213_liq_enhance" / "C"))
    import r213cwalk as CW
    rng = np.random.default_rng(1)
    unit = np.sort(rng.integers(0, 30, 400))
    er = np.concatenate([np.sort(rng.integers(0, 300, (unit == u).sum())) for u in np.unique(unit)])
    xr = er + rng.integers(1, 40, len(er))
    filled = rng.random(len(er)) > 0.1
    assert (ST.walk_units(unit, er, xr, filled) == CW.walk_units(unit, er, xr, filled)).all()


def test_scale_multiplies_rupee_knobs_per_lot():
    import r214price as PR
    g = dict(rs_arm=1500.0, rs_step=1000.0, tgt_rs=0.0, be_rs=0.0, stop_f=-1.0, tmax=90)
    s = PR.scale(g, 2)
    assert (s["rs_arm"], s["rs_step"], s["stop_f"], s["tmax"]) == (3000.0, 2000.0, -1.0, 90)


@pytest.mark.skipif(not (CACHE / "r214/px_R72_e211_slip2.npz").exists(), reason="R214 prices not built")
def test_whole_lot_prices_are_the_engines_at_k_lots():
    """S0 at 1 and 2 lots equals R211 W's whole-lot engine prices (not 2 x the 1-lot net); a 2-lot trade pays its own
    brokerage once per order, so it is not twice the 1-lot net."""
    z = np.load(CACHE / "r214/px_R72_e211_slip2.npz")
    w = np.load(CACHE / "r211/W/combo_lots_slip2.npz")
    side = np.load(CACHE / "r214/chain_R72.npz")["side"]
    s0 = np.array([CH.S0_I[s] for s in side])
    n1 = z["L1590|s2|1|net"][np.arange(len(s0)), s0]
    n2 = z["L1590|s2|2|net"][np.arange(len(s0)), s0]
    assert np.allclose(n1, w["net_1"], equal_nan=True) and np.allclose(n2, w["net_2"], equal_nan=True)
    ok = np.isfinite(n1)
    assert np.mean(np.abs(n2[ok] - 2 * n1[ok]) > 1.0) > 0.5


@pytest.mark.skipif(not (CACHE / "r214/sel_R51.npz").exists(), reason="R214 selections not built")
def test_realise_uses_lot_count_prices():
    import r214study as ST
    U = ST.Uni("R72")
    S = ST.Strat("R72C", U, dict(r72=ST.r72_frame()))
    R = S.realise(U.s0)
    two = R["lots"] == 2
    assert two.any()
    assert np.allclose(R["net_s2"][two], U.get("L1590", "s2", 2, "net", U.s0)[two])
    assert np.allclose(R["prem"][two], U.get("L1590", "s2", 2, "real_e", U.s0)[two] * U.qty[two] * 2)
