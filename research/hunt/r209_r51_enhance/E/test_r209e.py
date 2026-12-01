"""Tests for R209 family E (PREREG.md, Amendment E): the path loader (strikes, period, blocks and embargo; the built cache
against R202's trades where it exists), the per-row engine's parity with R207's own pricing, hand-worked exits (stop, gap,
target traded through, time stop, % trail, rupee step lock, breakeven move, square-off), the look-ahead guard (an exit reads
no minute after its exit row; no exit before the fill), and the scoring (goal per block, paired test, overlaps, the
walk-forward pick reads its training span only).

    python3 -m pytest research/hunt/r209_r51_enhance/E/test_r209e.py -q

Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(HERE))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import r209edata as D  # noqa: E402
import r209esim as S  # noqa: E402
import r209esearch as R  # noqa: E402
from research.validation import robust as RB  # noqa: E402

N = 375
QTY = 75.0
BIG = 1e6                     # volume: >= 20 lots in the 5 minutes before -> 1 half-spread tick


def path(rows: dict, n=N):
    """(5, n) O H L C V; rows {r: (o, h, l, c)}; NaN elsewhere."""
    C = np.full((5, n), np.nan)
    C[4] = BIG
    for r, (o, h, l, c) in rows.items():
        C[:4, r] = (o, h, l, c)
    return C


def one(C, g, e=10, sq=60, tk=1.0, money=1, dn=None):
    """Price one path under shape g (placed at `money`; the other strikes empty)."""
    P = np.full((1, 3, 5, N), np.nan)
    P[0, money] = C
    dn = dn if dn is not None else (date(2025, 6, 2) - date(1970, 1, 1)).days
    pr = S.Pricer(P, [e], [sq], [QTY], [dn], [False])
    return pr, pr.price(dict(g, money=money), tk)


def r2(x):
    return np.round(x * 100.0) / 100.0


REAL_E = r2(100 * 1.0005) + 0.05          # the fill at 100 with 1 half-spread tick: 100.10


# ------------------------------------------------------------------------------------------------ the path loader
def test_strikes_atm_1itm_2itm():
    # a call's 1-ITM is one step under ATM; 2-ITM one more step under
    assert D.strike_of(23350.0, "C", 1, 50.0) == 23350.0
    assert D.strike_of(23350.0, "C", 0, 50.0) == 23400.0
    assert D.strike_of(23350.0, "C", 2, 50.0) == 23300.0
    # a put's 1-ITM is one step over ATM
    assert D.strike_of(50300.0, "P", 0, 100.0) == 50200.0
    assert D.strike_of(50300.0, "P", 2, 100.0) == 50400.0


def test_blocks_and_embargo():
    assert D.block_of(date(2025, 3, 31)) == "" and D.block_of(date(2025, 4, 1)) == "T1"
    assert D.block_of(date(2026, 1, 1)) == "T2" and D.block_of(date(2026, 7, 1)) == "T3"
    assert D.block_of(date(2026, 11, 13)) == "T3" and D.block_of(date(2026, 11, 16)) == ""
    days, d = [], date(2024, 11, 20)
    while d <= date(2026, 11, 13):
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    for name, tr, te in D.folds(days):
        first = min(x for x, t in zip(days, te) if t)
        last_tr = max(x for x, t in zip(days, tr) if t)
        gap = [x for x in days if last_tr < x < first]
        assert len(gap) == D.EMBARGO                                    # 5 trading days held out
        assert not (tr & te).any()


CACHE_OK = D.PATHS.exists() and D.TRADES.exists()


@pytest.mark.skipif(not CACHE_OK, reason="the family E cache is built outside git")
def test_cache_matches_r202_trades():
    df, P = D.load()
    ref = json.loads(D.TRADES.read_text())["R51"]
    assert len(df) == len(ref)
    assert abs(df.net1.sum() - sum(t["net"] for t in ref)) < 1.0
    assert all(D.FROM <= d <= D.TO for d in df.day)
    assert list(df.und[:3]) == [t["und"] for t in ref[:3]] and list(df.er[:3]) == [t["er"] for t in ref[:3]]
    # the 1-ITM path trades at the fill row for every trade (the baseline was priced on it)
    o = P[np.arange(len(df)), 1, 0, df.er.values]
    assert np.isfinite(o).all() and (o > 0).all()
    # 2x costs more in total; a few trades end better at 2x because R186 builds the breakeven / L500 levels from the 2x fill
    # (a different level can take a different exit), so this is checked on the share, not on every trade
    assert df.net2.sum() < df.net1.sum()
    assert (df.net2.values <= df.net1.values + 1.0).mean() > 0.97


def test_row_columns_keep_row_order_when_visited_by_index():
    # 1 Dec 2026 fix: the build visits trades grouped by index; und / side must still land on their own rows
    walked = [dict(und="NIFTY", side="C"), dict(und="SENSEX", side="P"), dict(und="NIFTY", side="P"),
              dict(und="BANKNIFTY", side="C"), dict(und="SENSEX", side="C")]
    und, side = D.row_columns(walked)
    assert list(und) == ["NIFTY", "SENSEX", "NIFTY", "BANKNIFTY", "SENSEX"]
    assert list(side) == ["C", "P", "P", "C", "C"]
    und0, side0 = D.row_columns([])
    assert len(und0) == 0 and len(side0) == 0


def test_load_refuses_a_cache_built_before_the_fix(tmp_path, monkeypatch):
    z = dict(und=np.array(["NIFTY"]), side=np.array(["C"]), strike=np.array([23350.0]), er=np.array([10]),
             sq=np.array([360]), qty=np.array([75.0]), dn=np.array([(date(2025, 6, 2) - date(1970, 1, 1)).days]),
             net1=np.array([1.0]), net2=np.array([0.5]), xr1=np.array([20]), xr2=np.array([20]), er_sig=np.array([9]),
             expiry=np.array([False]), P=np.full((1, 3, 5, N), np.nan, np.float32))
    old = tmp_path / "old.npz"
    np.savez_compressed(old, **z)
    monkeypatch.setattr(D, "PATHS", old)
    with pytest.raises(AssertionError, match="before the 1 Dec 2026 fix"):
        D.load()
    new = tmp_path / "new.npz"
    np.savez_compressed(new, layout=np.array(D.LAYOUT), **z)
    monkeypatch.setattr(D, "PATHS", new)
    df, _ = D.load()
    assert list(df.und) == ["NIFTY"] and not df.bse.any()


@pytest.mark.skipif(not CACHE_OK, reason="the family E cache is built outside git")
def test_cache_und_side_match_r202_trades_row_by_row():
    # every row's index, side (and so its BSE flag), day, strike and fill row are R202's own, in R202's order
    df, _ = D.load()
    ref = json.loads(D.TRADES.read_text())["R51"]
    assert len(df) == len(ref)
    bad = [i for i, (u, s, d, k, e, t) in enumerate(zip(df.und, df.side, df.day, df.strike, df.er, ref))
           if (u, s, str(d), float(k), int(e)) != (t["und"], t["side"], t["day"], float(t["strike"]), int(t["er"]))]
    assert not bad, f"{len(bad)} rows out of line, first {bad[:5]}"
    assert (df.bse.values == np.array([t["und"] in D.BSE for t in ref])).all()


# ------------------------------------------------------------------------------------------------ parity with R207's own pricing
def test_per_row_engine_equals_r207_price_at_one_entry_row():
    rng = np.random.default_rng(5)
    n = 40
    P = np.full((n, 5, N), np.nan)
    for i in range(n):
        x = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, N)))
        P[i, 0], P[i, 3] = x, x * np.exp(rng.normal(0, 0.005, N))
        P[i, 1] = np.maximum(P[i, 0], P[i, 3]) * 1.01
        P[i, 2] = np.minimum(P[i, 0], P[i, 3]) * 0.99
        P[i, 4] = rng.integers(0, 3000, N)
        P[i, :, rng.integers(0, N, 30)] = np.nan
    qty = np.full(n, 75.0)
    days = [date(2025, 6, 2)] * n
    dn = (np.array([d.toordinal() for d in days]) - date(1970, 1, 1).toordinal())
    bse = np.zeros(n, bool)
    import r207sim as S7
    pr = S.Pricer(np.repeat(P[:, None], 3, axis=1), np.full(n, 5), np.full(n, 355), qty, dn, bse)
    for g7, g in ((S7.geo(stop_f=0.2, tgt_rs=1000.0, tmax=30), S.shape(stop_f=0.2, tgt_rs=1000.0, tmax=30)),
                  (S7.geo(stop_f=-1.0, tr_arm=0.1, tr_gap=0.1, tmax=60), S.shape(tr_arm=0.1, tr_gap=0.1, tmax=60)),
                  (S7.geo(rs_arm=1000.0, rs_step=500.0, stop_f=0.3, tmax=90),
                   S.shape(rs_arm=1000.0, rs_step=500.0, stop_f=0.3, tmax=90)),
                  (S7.geo(be_rs=500.0, tgt_rs=2000.0, tmax=60), S.shape(be_rs=500.0, tgt_rs=2000.0, tmax=60))):
        for tk in (1.0, 2.0):
            a = S7.price(P, qty, days, bse, g7, tk, e=5, sq=355)
            b = pr.price(g, tk)
            assert np.allclose(np.nan_to_num(a["net"], nan=-9e9), np.nan_to_num(b["net"], nan=-9e9))


@pytest.mark.skipif(not R.RESULTS.exists(), reason="the search has not run")
def test_parity_row_reported():
    res = json.loads(R.RESULTS.read_text())
    for tag in ("1x", "2x"):
        p = res["parity"][tag]
        assert p["rows"] == res["rows"] and p["filled"] <= p["rows"]
        assert set(p) >= {"total_gap", "mean_abs_gap", "within_50"}


# ------------------------------------------------------------------------------------------------ hand-worked exits
def test_stop_fill_and_gap():
    g = S.shape(stop_f=0.20, tmax=-1)
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 101, 99, 100), 12: (90, 92, 75, 80)}), g)
    assert r["real_e"][0] == pytest.approx(REAL_E)
    assert r["real_x"][0] == pytest.approx(r2(80 * 0.999) - 0.10)        # the stop at 80 less 2 ticks
    assert r["xr"][0] == 12 and r["why"][0] == S.S6.R_STOP
    _, r = one(path({10: (100, 100, 100, 100), 12: (70, 72, 65, 70)}), g)   # opened under the stop: sold at the open
    assert r["real_x"][0] == pytest.approx(r2(70 * 0.999) - 0.10)


def test_time_stop_at_the_close_of_the_last_minute():
    g = S.shape(tmax=3)
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 103, 99, 102), 12: (102, 106, 101, 105),
                     13: (105, 140, 104, 139)}), g)
    assert r["xr"][0] == 12 and r["why"][0] == S.S6.R_TIME
    assert r["real_x"][0] == pytest.approx(r2(105 * 0.9995) - 0.05)


def test_target_fills_only_when_traded_through():
    g = S.shape(tgt_rs=1000.0, tmax=-1)
    pr, _ = one(path({10: (100, 100, 100, 100)}), g)
    T = float(pr.tabs(1, 1.0, 1000.0)[0])
    assert T > 100 + 1000 / QTY                                          # charges on top
    touch = path({10: (100, 100, 100, 100), 11: (110, T, 109, 110), 30: (110, 111, 109, 110)})
    _, r = one(touch, g, sq=30)
    assert r["why"][0] == S.S6.R_SQ                                      # a touch is not a fill
    thru = path({10: (100, 100, 100, 100), 11: (110, T + 0.05, 109, 110)})
    _, r = one(thru, g)
    assert r["why"][0] == S.S6.R_TARGET and r["xr"][0] == 11
    assert r["real_x"][0] == pytest.approx(r2(T * 0.9995) - 0.05)
    assert r["net"][0] < 1000.0                                          # the market sale's slippage comes off


def test_percent_trail():
    g = S.shape(tr_arm=0.10, tr_gap=0.10, tmax=-1)
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 120, 99, 118), 12: (110, 111, 105, 106)}), g)
    assert r["xr"][0] == 12 and r["why"][0] == S.S6.R_LOCK
    assert r["real_x"][0] == pytest.approx(r2(108 * 0.999) - 0.10)


def test_rupee_step_lock():
    g = S.shape(rs_arm=1000.0, rs_step=500.0, tmax=-1)
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 120, 99, 118), 12: (115, 116, 110, 111)}), g)
    lv = 100 + 1000.0 / QTY                     # best +1,500 gross: one step past the arm -> lock +1,000
    assert r["why"][0] == S.S6.R_LOCK
    assert r["real_x"][0] == pytest.approx(r2(lv * 0.999) - 0.10)


def test_breakeven_move():
    g = S.shape(be_rs=500.0, tmax=-1)
    pr, r = one(path({10: (100, 100, 100, 100), 11: (100, 110, 99, 109), 12: (105, 106, 100, 101)}), g)
    be = float(pr.entries(1, 1.0)[2][0])
    assert REAL_E < be < REAL_E + 1.0
    assert r["why"][0] == S.S6.R_LOCK and r["real_x"][0] == pytest.approx(r2(be * 0.999) - 0.10)
    # +Rs 500 not reached (best 106: (106 - 100.10) x 75 = 442): no move, held to the square-off
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 106, 99, 105), 12: (101, 102, 100, 101), 30: (99, 99, 99, 99)}),
               g, sq=30)
    assert r["why"][0] == S.S6.R_SQ and r["real_x"][0] == pytest.approx(r2(99 * 0.9995) - 0.05)


def test_ten_percent_breakeven_step():
    g = S.shape(steps="BE10", tmax=-1)
    pr, r = one(path({10: (100, 100, 100, 100), 11: (100, 110, 99, 109), 12: (105, 106, 100, 101)}), g)
    be = float(pr.entries(1, 1.0)[2][0])
    assert r["why"][0] == S.S6.R_LOCK and r["real_x"][0] == pytest.approx(r2(be * 0.999) - 0.10)
    _, r = one(path({10: (100, 100, 100, 100), 11: (100, 109.9, 99, 109), 12: (105, 106, 100, 101),
                     30: (99, 99, 99, 99)}), g, sq=30)
    assert r["why"][0] == S.S6.R_SQ


def test_no_fill_and_two_x_costs_more():
    g = S.shape(tmax=5)
    _, r = one(path({20: (100, 100, 100, 100)}), g, e=10)                # nothing trades in rows 10 - 12
    assert not np.isfinite(r["net"][0])
    C = path({10: (100, 100, 100, 100), 14: (100, 101, 99, 100)})
    C[4] = 0.0                                                            # no volume: 4 ticks
    _, a = one(C, g, tk=1.0)
    _, b = one(C, g, tk=2.0)
    assert b["real_e"][0] == pytest.approx(a["real_e"][0] + 0.20) and b["net"][0] < a["net"][0]


# ------------------------------------------------------------------------------------------------ look-ahead
@pytest.mark.parametrize("gi", range(0, 1746, 97))
def test_exit_reads_no_minute_after_its_exit_row(gi):
    vid, fam, axes, cell, desc, g = S.grid()[gi]
    rng = np.random.default_rng(gi)
    x = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, N)))
    C = np.full((5, N), np.nan)
    C[0], C[3] = x, x * np.exp(rng.normal(0, 0.01, N))
    C[1], C[2] = np.maximum(C[0], C[3]) * 1.02, np.minimum(C[0], C[3]) * 0.98
    C[4] = rng.integers(0, 5000, N)
    e, sq = 40, 355
    _, r = one(C, g, e=e, sq=sq, money=g["money"])
    xr = int(r["xr"][0])
    assert e <= r["ef"][0] <= xr <= sq + 3

    def fn(data, t):
        _, rr = one(np.ascontiguousarray(data.T), g, e=e, sq=sq, money=g["money"])
        return np.array([rr["real_e"][0], rr["real_x"][0], rr["xr"][0]])

    assert RB.scramble_guard(fn, C.T.copy(), xr)


# ------------------------------------------------------------------------------------------------ scoring
def test_goal_needs_every_block():
    blk = np.array(["T1"] * 4 + ["T2"] * 4 + ["T3"] * 4)
    base = np.array([100, -50, 100, -50] * 3, float)                   # 50% wins, +100 a block
    v = np.array([100, 100, 100, -50] * 3, float)                      # 75% wins, +250 a block
    assert R.block_stats(v, v, blk, base)["goal"]
    v2 = v.copy()
    v2[8:] = [100, 100, -400, -50]                                     # T3 net under the baseline
    s = R.block_stats(v2, v2, blk, base)
    assert not s["goal"] and s["T1_goal"] and not s["T3_goal"]
    v3 = np.array([500, -10, -10, 500] * 3, float)                     # more money, 50% wins: under 60%
    assert not R.block_stats(v3, v3, blk, base)["goal"]


def test_paired_test_and_overlaps():
    days = np.array([date(2025, 4, 1) + timedelta(days=i // 2) for i in range(40)])
    base = np.zeros(40)
    v = np.full(40, 10.0) + np.random.default_rng(1).normal(0, 1, 40)
    t, p, nd = R.paired_p(v, base, days, np.ones(40, bool))
    assert p < 0.01 and nd == 20
    t, p, _ = R.paired_p(-v, base, days, np.ones(40, bool))
    assert p > 0.99
    und = np.array(["NIFTY", "NIFTY", "NIFTY", "SENSEX"])
    dn = np.array([1, 1, 1, 1])
    er = np.array([10, 30, 80, 20])
    xr = np.array([40, 50, 90, 200])
    assert R.overlaps(und, dn, er, xr, np.ones(4, bool)) == 1          # NIFTY's 2nd entered at 30 while held to 40


def test_walk_forward_pick_reads_training_rows_only():
    n = 60
    tr = np.zeros(n, bool)
    tr[:30] = True
    base = np.where(np.arange(n) % 2 == 0, 100.0, -50.0)
    a = base.copy()
    a[:30] = 200.0                                                     # best on training rows
    b = base.copy()
    b[30:] = 999.0                                                     # best only on the test rows
    nets = {"a": a, "b": b}
    assert R.train_pick(["a", "b"], nets, base, tr) == "a"
    b2 = b.copy()
    b2[30:] = -999.0                                                   # scrambling the test rows changes nothing
    assert R.train_pick(["a", "b"], {"a": a, "b": b2}, base, tr) == "a"


def test_grid_size_and_parity_shape():
    G = S.grid()
    assert 1000 <= len(G) <= 2000 and len({x[0] for x in G}) == len(G)
    app = [x for x in G if x[0] == S.APPX_VID]
    assert len(app) == 1 and app[0][5] == dict(S.APPX, money=1)


@pytest.mark.skipif(not R.REGISTRY.exists(), reason="the search has not run")
def test_registry_has_every_row():
    import pandas as pd
    reg = pd.read_csv(R.REGISTRY)
    assert len(reg) == len(S.grid()) + 2                                # + BASE and E-WF
    assert reg.vid.is_unique and not reg.superseded.any()
    rec = json.loads(R.RECIPES.read_text())
    assert set(reg.vid) - {"BASE"} <= set(rec)
