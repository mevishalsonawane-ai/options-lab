"""R230 tests: the look-ahead scramble on every feature, labels, lots, the agent's pricing path. Synthetic data only
(runs without the lake). python -m pytest research/ai_trader -q"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r230data as DA  # noqa: E402
import r230features as FE  # noqa: E402

N = FE.N


def _day(seed: int, gaps: bool = False):
    rng = np.random.default_rng(seed)
    c = 20000 * np.exp(np.cumsum(rng.normal(0, 4e-4, N)))
    o = np.r_[c[0] * 0.999, c[:-1]]
    h = np.maximum(o, c) * (1 + rng.uniform(0, 3e-4, N))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 3e-4, N))
    g = dict(open=o, high=h, low=l, close=c, atm_iv=rng.uniform(10, 20, N), straddle=rng.uniform(100, 200, N),
             skew=rng.normal(1, 1, N), oi_c=rng.uniform(1e6, 2e6, N), oi_p=rng.uniform(1e6, 2e6, N),
             atm_vol=rng.uniform(0, 1e5, N), atm_rng=rng.uniform(0, 0.05, N), atm_traded=(rng.uniform(0, 1, N) > 0.1) * 1.0,
             vix=rng.uniform(12, 14, N))
    if gaps:
        for k in g:
            g[k][rng.choice(N, 20, replace=False)] = np.nan
    others = {u: 30000 * np.exp(np.cumsum(rng.normal(0, 4e-4, N))) for u in ("A", "B", "C", "D")}
    ctx = dict(pc=c[0] * 0.998, ph=c[0] * 1.004, pl=c[0] * 0.993, atr=c[0] * 0.01, weekday=2, pvix=13.0,
               vix_hist=rng.uniform(10, 20, 252), lot=75.0, dte=2, part={"fut_net_fii": -0.2}, ev={"ev_rbi": 0})
    return g, ctx, others


@pytest.mark.parametrize("gaps", [False, True])
def test_no_feature_reads_after_its_minute(gaps):
    g, ctx, others = _day(1, gaps)
    base = FE.day_features(g, ctx, others)
    rng = np.random.default_rng(9)
    for m in (15, 16, 60, 137, 200, 330):
        g2 = {k: v.copy() for k, v in g.items()}
        o2 = {k: v.copy() for k, v in others.items()}
        for d in list(g2.values()) + list(o2.values()):
            d[m + 1:] = rng.permutation(d[m + 1:]) * rng.uniform(0.5, 1.5)
        sc = FE.day_features(g2, ctx, o2)
        for k in base:
            a, b = base[k][m], sc[k][m]
            assert (a == b) or (a != a and b != b), (k, m, a, b)


def test_labels_read_the_future_only_inside_the_session():
    g, _, _ = _day(2)
    y = FE.labels(g["close"], g["atm_iv"])
    assert np.isnan(y["y_dir30"][N - 30:]).all()
    m = 100
    assert y["y_dir30"][m] == float(g["close"][m + 30] > g["close"][m])
    imp = g["atm_iv"][m] / 100 * np.sqrt(30 / FE.MIN_YEAR)
    assert y["y_big30"][m] == float(abs(np.log(g["close"][m + 30] / g["close"][m])) > imp)
    assert np.isnan(y["y_trend60"][N - 60:]).all()


def test_ema_and_rolling_helpers():
    x = np.array([1.0, np.nan, 3.0, 4.0])
    e = FE._ema(x, 3)
    assert e[0] == 1 and e[1] == 1 and e[2] == pytest.approx(2.0)
    assert list(FE._rsum(np.array([1.0, 2, np.nan, 4]), 2)) == [1, 3, 2, 4]
    assert np.isnan(FE._lag(np.arange(5.0), 2)[:2]).all()


def test_dated_lots():
    assert DA.lot("NIFTY", date(2024, 5, 1)) == 25
    assert DA.lot("NIFTY", date(2026, 1, 5)) == 65
    assert DA.lot("SENSEX", date(2023, 6, 1)) == 10
    assert DA.lot("MIDCPNIFTY", date(2025, 7, 1)) == 140


def test_expiry_flag_from_time_value():
    G = dict(straddle=np.full((2, N), 100.0), close=np.full((2, N), 20000.0))
    G["straddle"][1, 300:] = 20.0          # 0.1% of spot near the close: expiring
    assert list(FE._expiry_flags(G)) == [False, True]


# ------------------------------------------------------------------------------------------------ news layer
def test_news_tone_tags_and_asof():
    from datetime import datetime
    import r230news as NW
    assert NW.tone("Nifty surges to record high") == 1.0
    assert NW.tone("Sensex falls as FII outflows rise") < 0
    assert NW.tone("Markets did not fall") == 1.0
    assert NW.tone("Weather today") == 0.0
    assert "RBI" in NW.tags("RBI keeps repo rate unchanged") and "BANKNIFTY" in NW.tags("Bank Nifty slips")
    xml = b"""<rss><channel>
      <item><title>Nifty jumps 1%</title><pubDate>Wed, 09 Dec 2026 04:00:00 GMT</pubDate></item>
      <item><title>Late feed item</title><pubDate>Wed, 09 Dec 2026 03:00:00 GMT</pubDate></item>
      <item><title>No date</title></item><item><title></title></item></channel></rss>"""
    seen = datetime(2026, 12, 9, 9, 40, tzinfo=NW.IST)
    h = NW.parse(xml, "t", seen)
    assert len(h) == 3
    assert h[0]["usable_from"] == "2026-12-09T09:40:00+05:30"      # published 09:30 IST, seen 09:40: usable 09:40
    assert h[2]["published"] is None and h[2]["usable_from"] == seen.isoformat()


# ------------------------------------------------------------------------------------------------ R231 straddle scalp
def test_straddle_scalp_exits_on_closes_and_sells_next_open():
    import r231scalp as SC
    n = N
    C = np.full((5, n), 100.0)
    P = np.full((5, n), 100.0)
    C[4] = P[4] = 1e6                          # plenty of volume: 1 tick
    C[3, 12] = 112.0                           # straddle close 212 at minute 12 (+6%)
    C[0, 13] = 111.0                           # sold at minute 13's open
    t = SC.straddle_trade(C, P, 10, 360, 0.05, 0.20, 75.0, "1x")
    re_, rx, ef, xr, why = t
    assert (ef, xr, why) == (10, 13, 3)
    assert rx[0] < 111.0 and rx[0] > 110.0
    t = SC.straddle_trade(C, P, 10, 360, 0.08, 0.20, 75.0, "1x")   # +6% never reaches 8%: out on time
    assert t[3] == 10 + SC.HOLD and t[4] == 5
    C2 = C.copy()
    C2[0, 10:13] = np.nan                      # no open for 3 minutes: no fill
    assert SC.straddle_trade(C2, P, 10, 360, 0.05, 0.2, 75.0, "1x") is None


# ------------------------------------------------------------------------------------------------ R232 iron fly sale
def test_iron_fly_sale_target_and_sign():
    import r232sell as SE
    mk = lambda v: np.vstack([np.full(N, v)] * 4 + [np.full(N, 1e6)])
    sC, sP, lC, lP = mk(100.0), mk(100.0), mk(20.0), mk(20.0)     # credit ~160 a unit
    sC[3, 50:] = sP[3, 50:] = 60.0                                # shorts decay: cost to close 80 -> profit ~80 = 0.5 credit
    sC[0, 51:] = sP[0, 51:] = 60.0
    (se, sx, le, lx), xr, why = SE.fly_trade(sC, sP, lC, lP, 10, 0.3, 1.0, 75.0, "1x")
    assert why == 3 and xr == 51
    assert sum(se) > sum(sx)                                      # sold high, bought back low
    sC2 = mk(100.0)
    sC2[3, 40:] = 300.0                                          # a blow-up: loss > 1 x credit -> stopped
    assert SE.fly_trade(sC2, sP, lC, lP, 10, 0.3, 1.0, 75.0, "1x")[2] == 1


# ------------------------------------------------------------------------------------------------ R233 arms rebuilt
def test_donchian_breaks_use_previous_bars_only():
    import r233filter as FL
    h = np.arange(30, dtype=float) + 1.0
    l = h - 2.0
    c = h - 0.5
    c[25] = h[24] + 0.1            # above the previous 20 highs (max h[5..24] = 25) -> +1
    f = FL.donchian_breaks(h, l, c)
    assert (f[:20] == -2).all() and f[25] == 1
    c2 = c.copy()
    c2[22] = l[2:22].min() - 1     # below the previous 20 lows -> -1
    assert FL.donchian_breaks(h, l, c2)[22] == -1
    c3 = c.copy()
    c3[26:] = 1e9                  # a later bar never changes an earlier flag
    assert (FL.donchian_breaks(h, l, c3)[:26] == f[:26]).all()


def test_bars5_last_printed_close_and_extremes():
    import r233filter as FL
    G = {k: np.full((1, N), 100.0) for k in ("open", "high", "low", "close")}
    G["days"] = np.array([738000])
    G["high"][0, 7] = 105.0
    G["close"][0, 9] = np.nan      # bar 1's last minute missing: its close is minute 8's
    G["close"][0, 8] = 101.0
    d, b, h, l, c = FL.bars5(G)
    assert h[1] == 105.0 and c[1] == 101.0 and len(c) == FL.NB


# ------------------------------------------------------------------------------------------------ R234 order-flow proxies
@pytest.mark.parametrize("gaps", [False, True])
def test_flow_features_read_no_later_minute(gaps):
    import r234flow as OF
    rng = np.random.default_rng(5)
    fl = dict(dC=rng.normal(0, 100, N), dP=rng.normal(0, 100, N), vol=rng.uniform(0, 1000, N))
    g, _, _ = _day(3, gaps)
    ix = {k: g[k] for k in ("high", "low", "close")}
    base = OF.flow_features(fl, ix)
    for m in (15, 44, 150, 330):
        fl2 = {k: v.copy() for k, v in fl.items()}
        ix2 = {k: v.copy() for k, v in ix.items()}
        for a in list(fl2.values()) + list(ix2.values()):
            a[m + 1:] = rng.permutation(a[m + 1:]) * 3.0
        sc = OF.flow_features(fl2, ix2)
        for k in OF.FLOW_COLS:
            a, b = base[k][m], sc[k][m]
            assert (a == b) or (a != a and b != b) or abs(a - b) < 1e-9, (k, m, a, b)


def test_delta_proxy_sign():
    import r234flow as OF
    fl = dict(dC=np.full(N, 100.0), dP=np.full(N, -100.0), vol=np.full(N, 200.0))   # calls bought, puts sold
    c = np.linspace(100, 101, N)
    f = OF.flow_features(fl, dict(high=c + 0.01, low=c - 0.01, close=c))
    assert f["of_delta15"][50] == pytest.approx(1.0) and f["of_cvd_day"][50] == pytest.approx(1.0)


# ------------------------------------------------------------------------------------------------ R235 proposers
def _bars_frame(seed=11, days=6):
    import pandas as pd
    rng = np.random.default_rng(seed)
    n = days * 75
    c = 20000 * np.exp(np.cumsum(rng.normal(0, 1.5e-3, n)))
    o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 2e-4, n))
    h = np.maximum(o, c) * (1 + rng.uniform(0, 1e-3, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 1e-3, n))
    return pd.DataFrame(dict(day=np.repeat(np.arange(738000, 738000 + days), 75), b=np.tile(np.arange(75), days), o=o, h=h, l=l, c=c))


def test_every_proposer_reads_only_bars_up_to_its_own():
    import r235meta as ME
    x = _bars_frame()
    full = ME.proposers(x)
    assert set(full) == set(ME.STRATS) - {"BREADTH"}
    assert sum(int((v != 0).sum()) for v in full.values()) > 20          # the synthetic days do fire signals
    for cut in (160, 301, 449):
        part = ME.proposers(x.iloc[:cut + 1].reset_index(drop=True))
        for k in full:
            assert (part[k] == full[k][:cut + 1]).all(), (k, cut)


def test_agent_limits_and_order():
    import pandas as pd
    import r235meta as ME
    t = pd.DataFrame(dict(day=[1] * 5, dm=[19, 19, 24, 60, 90], und=["A", "A", "A", "B", "C"], score=[0.9, 0.8, 0.9, 0.9, 0.9],
                          xr=[50, 50, 55, 95, 120]))
    a = ME.agent(t, 0.5)
    assert list(a.dm) == [19, 60, 90] and list(a.und) == ["A", "B", "C"]      # A busy at 24; 3 a day
    assert len(ME.agent(t, 0.95)) == 0


# ------------------------------------------------------------------------------------------------ R236 public indicators
def test_public_indicators_read_only_bars_up_to_their_own():
    import r236ind as IN
    x = _bars_frame(seed=21, days=8)
    v = np.random.default_rng(3).uniform(100, 1000, len(x))
    F, S = IN.indicators(x, v)
    assert sum(int((s != 0).sum()) for s in S.values()) > 10 and np.isfinite(F["pv_res_dist"]).sum() > 50
    for cut in (170, 333, 512):
        F2, S2 = IN.indicators(x.iloc[:cut + 1].reset_index(drop=True), v[:cut + 1])
        for k in S:
            assert (S2[k] == S[k][:cut + 1]).all(), (k, cut)
        for k in F:
            a, b2 = F[k][:cut + 1], F2[k]
            assert ((a == b2) | (np.isnan(a) & np.isnan(b2))).all(), (k, cut)


def test_supply_zone_and_pivot_rules():
    import pandas as pd
    import r236ind as IN
    # two 30-minute candles: small green then a red one with a 3x body -> a supply zone from the green's open up
    px = [100, 100.2, 100.4, 100.6, 100.8, 101.0,   101.0, 100.4, 99.8, 99.2, 98.6, 98.0] + [98.0] * 12 + [99.5, 99.6]
    n = len(px)
    c = np.array(px, float)
    o = np.r_[100.0, c[:-1]]
    hi = np.maximum(o, c) + 0.05
    hi[-1] = 100.3                            # the last bar pokes into the zone (bottom 100) and closes back under it
    x = pd.DataFrame(dict(day=738000, b=np.arange(n), o=o, h=hi, l=np.minimum(o, c) - 0.05, c=c))
    F, S = IN.indicators(x, None)
    assert S["SDZ"][n - 1] == -1
    assert (S["SDZ"][:n - 1] == 0).all()


# ------------------------------------------------------------------------------------------------ R237 indicator library
def test_library_inputs_read_only_bars_up_to_their_own():
    import r237lib as LB
    x = _bars_frame(seed=31, days=8)
    F = LB.library(x)
    assert len(F) == 55 and all(np.isfinite(v[-200:]).mean() > 0.9 for v in F.values())   # 54 inputs + the TDI direction
    for cut in (260, 431, 555):
        F2 = LB.library(x.iloc[:cut + 1].reset_index(drop=True))
        for k in F:
            a, b2 = F[k][:cut + 1], F2[k]
            ok = np.isclose(a, b2, rtol=1e-9, atol=1e-9) | (np.isnan(a) & np.isnan(b2))
            assert ok.all(), (k, cut, int((~ok).sum()))


def test_library_known_values():
    import pandas as pd
    import r237lib as LB
    n = 400
    c = 100 + np.arange(n) * 0.5                     # a steady rise
    x = pd.DataFrame(dict(day=738000, b=np.arange(n) % 75, o=c - 0.5, h=c + 0.1, l=c - 0.6, c=c))
    F = LB.library(x)
    assert F["os_cmo9"][-1] == pytest.approx(100.0) and F["os_rrsi14"][-1] == pytest.approx(100.0)
    assert F["os_tii"][-1] == pytest.approx(100.0) and F["os_vhf28"][-1] == pytest.approx(27 / 28)
    assert 0 < F["ma_hull14"][-1] < F["ma_wilder14"][-1] / 10       # Hull lags a straight line far less than Wilder's
    assert F["ma_wilder14"][-1] > 0 and F["ma_psar"][-1] > 0 and F["os_z20"][-1] > 1


# ------------------------------------------------------------------------------------------------ R238 network inputs
def test_sequence_channels_and_window_read_no_later_minute():
    import r238nn as NN
    rng = np.random.default_rng(8)
    g, _, _ = _day(4, gaps=True)
    own = {k: g[k] for k in ("close", "high", "low", "atm_iv", "straddle", "oi_c", "oi_p")}
    closes = [g["close"]] + [30000 * np.exp(np.cumsum(rng.normal(0, 4e-4, N))) for _ in range(4)]
    flow = dict(dC=rng.normal(0, 100, N), dP=rng.normal(0, 100, N), vol=rng.uniform(0, 1000, N))
    base = NN.channels(own, closes, g["vix"], flow)
    assert base.shape == (N, NN.NCH) and np.isfinite(base).all()
    for m in (30, 119, 250):
        o2 = {k: v.copy() for k, v in own.items()}
        c2 = [v.copy() for v in closes]
        f2 = {k: v.copy() for k, v in flow.items()}
        v2 = g["vix"].copy()
        for a in list(o2.values()) + c2 + list(f2.values()) + [v2]:
            a[m + 1:] = rng.permutation(a[m + 1:]) * 2.0
        c2[0] = o2["close"]
        sc = NN.channels(o2, c2, v2, f2)
        assert np.allclose(base[:m + 1], sc[:m + 1])
    bank = np.concatenate([np.zeros((NN.WIN, NN.NCH), np.float32), base])[None]
    w = NN.window(bank, np.array([0, 0]), np.array([19, 200]))
    assert w.shape == (2, NN.NCH, NN.WIN)
    assert np.allclose(w[1, :, -1], base[200]) and np.allclose(w[1, :, 0], base[81])
    assert w[0, 13, :100].sum() == 0 and w[0, 13, 100:].sum() == 20          # 09:15..dm real, earlier padded


def test_network_shapes_and_causal_blocks():
    import torch
    import r238nn as NN
    net = NN.build_net(10, 15, 5).eval()
    seq = torch.randn(3, NN.NCH, NN.WIN)
    w, r = net(seq, torch.randn(3, 10), torch.tensor([0, 3, 14]), torch.tensor([0, 1, 4]))
    assert w.shape == (3,) and r.shape == (3,)
    h1 = net.tcn(net.inp(seq))
    seq2 = seq.clone()
    seq2[:, :, 60:] = 0.0                                        # changing later steps never changes earlier outputs
    h2 = net.tcn(net.inp(seq2))
    assert torch.allclose(h1[:, :, :60], h2[:, :, :60], atol=1e-6)
    assert sum(1 for m in net.modules() if isinstance(m, (torch.nn.Conv1d, torch.nn.Linear))) >= 16


# ------------------------------------------------------------------------------------------------ R239 point scalp
def test_point_scalp_target_stop_and_cap():
    import r239pts as PT
    C = np.vstack([np.full(N, 200.0)] * 4 + [np.full(N, 1e6)])
    C[1, 14] = 206.0                                   # high reaches +5 points at minute 14
    t = PT.pts_trade(C.copy(), 10, 360, 5, 5, 75.0, "1x")
    assert t[3] == 14 and t[4] == 3 and t[1] == pytest.approx(205.0)          # target fills at its level
    C2 = C.copy()
    C2[2, 12] = 194.0                                  # low takes the 5-point stop first
    t = PT.pts_trade(C2, 10, 360, 5, 5, 75.0, "1x")
    assert t[3] == 12 and t[4] == 1 and t[1] < 195.0                          # stop sells below its level (slippage)
    C3 = np.vstack([np.full(N, 200.0)] * 4 + [np.full(N, 1e6)])
    t = PT.pts_trade(C3, 10, 360, 10, 10, 75.0, "1x")
    assert t[3] == 10 + PT.HOLD and t[4] == 5                                 # nothing hit: out after 15 minutes
    assert PT.pts_trade(C3, 352, 350, 10, 10, 75.0, "1x") is None             # no room before the square-off


# ------------------------------------------------------------------------------------------------ R240 CE + PE, per-leg exits
def test_pair_trade_cuts_the_loser_and_runs_the_winner():
    import r240legs as LG
    mk = lambda v: np.vstack([np.full(N, v)] * 4 + [np.full(N, 1e6)]).astype(np.float64)
    C, P = mk(100.0), mk(100.0)
    C[1, 20:] = 125.0                                  # the call's high reaches +20% at minute 20
    C[0, 20:] = C[3, 20:] = 122.0
    P[2, 15:] = 85.0                                   # the put's low takes its -10% stop at minute 15
    P[0, 15:] = P[3, 15:] = 88.0
    t = LG.pair_trade(C, P, 10, 360, 0.10, 0.20, 30, 75.0, "1x")
    re_c, rx_c, re_p, rx_p, xr, wc, wp = t
    assert (wc, wp) == (3, 1) and xr == 20
    assert rx_c == pytest.approx(120.0) and rx_p < 90.0          # target at its level; the stop sale slips under 90
    flat = LG.pair_trade(mk(100.0), mk(100.0), 10, 360, 0.10, 0.20, 30, 75.0, "1x")
    assert (flat[5], flat[6]) == (5, 5) and flat[4] == 40        # nothing hit: both sold 30 minutes after the fill
    assert LG.pair_trade(mk(100.0), mk(100.0), 10, 360, 0.10, 0.20, 0, 75.0, "1x")[4] == 360    # cap 0: held to 15:15
    o = LG.outcomes(np.array([3, 1, 5]), np.array([1, 1, 5]))
    assert o["one_stop_one_target"] == pytest.approx(1 / 3, abs=1e-4) and o["both_stopped"] == pytest.approx(1 / 3, abs=1e-4)


# ------------------------------------------------------------------------------------------------ R241 grid simulator
def _rand_path(rng, base=100.0):
    c = base * np.exp(np.cumsum(rng.normal(0, 0.01, N)))
    o = np.r_[base, c[:-1]] * (1 + rng.normal(0, 0.002, N))
    L = np.vstack([o, np.maximum(o, c) * (1 + rng.uniform(0, 0.01, N)), np.minimum(o, c) * (1 - rng.uniform(0, 0.01, N)), c,
                   rng.uniform(0, 5000, N)])
    L[:4, rng.choice(N, 12, replace=False)] = np.nan
    return L


def test_grid_pair_sim_equals_r220sim_leg_by_leg_without_breakeven():
    import r241grid as GR
    rng = np.random.default_rng(41)
    out = np.empty(6)
    checked = 0
    for _ in range(300):
        C, P = _rand_path(rng), _rand_path(rng, 80.0)
        e = int(rng.integers(5, 300))
        sq = min(e + int(rng.choice([15, 30, 60, 400])), 360)
        s, t = float(rng.choice([0.05, 0.1, 0.3])), float(rng.choice([0.1, 0.5, -1.0]))
        for cost in ("1x", "2x"):
            fb, fs, fst, tk = GR.SIM.SLIP[cost]
            a = GR.SIM.simulate(C, e, sq, -1, s, t, 75.0, fb, fs, fst, tk)
            b = GR.SIM.simulate(P, e, sq, -1, s, t, 75.0, fb, fs, fst, tk)
            ok = GR.pair_sim(C, P, e, sq, s, t, False, 75.0, fb, fs, fst, tk, out)
            if a[3] < 0 or b[3] < 0:
                assert not ok
                continue
            assert ok and out[0] == pytest.approx(a[1]) and out[1] == pytest.approx(a[2]) and out[4] == a[5]
            assert out[2] == pytest.approx(b[1]) and out[3] == pytest.approx(b[2]) and out[5] == b[5]
            checked += 1
    assert checked > 300


def test_breakeven_rule_moves_the_survivor_stop_only_after_a_stop():
    import r241grid as GR
    mk = lambda v: np.vstack([np.full(N, v)] * 4 + [np.full(N, 1e6)]).astype(np.float64)
    C, P = mk(100.0), mk(100.0)
    P[2, 15] = 85.0                                    # the put is stopped at minute 15
    C[1, 16:19] = 108.0                                # the call rises, then dips back under its fill at minute 20
    C[2, 20] = 99.0
    C[3, 20:] = C[0, 21:] = 99.5
    fb, fs, fst, tk = GR.SIM.SLIP["1x"]
    off, on = np.empty(6), np.empty(6)
    GR.pair_sim(C, P, 10, 60, 0.10, 0.50, False, 75.0, fb, fs, fst, tk, off)
    GR.pair_sim(C, P, 10, 60, 0.10, 0.50, True, 75.0, fb, fs, fst, tk, on)
    assert off[4] == 5 and on[4] == 1                  # without the rule the call runs to the cap; with it, out at breakeven
    assert on[1] == pytest.approx(100.0 * fst - 2 * tk * GR.TICK, abs=0.06) and on[5] == off[5] == 1
    assert len(GR.cells()) == 560 and len({GR.cname(c) for c in GR.cells()}) == 560


# ------------------------------------------------------------------------------------------------ R242 R52 rebuild
def test_r52_open_outside_value_signal():
    import r242arms as AR
    rng = np.random.default_rng(52)
    def day(base, first):
        c = base + rng.normal(0, 3, N)
        c[:5] = first
        return dict(open=c.copy(), high=c + 1, low=c - 1, close=c)
    d0 = day(20000.0, 20000.0)                         # value area around 20000
    up = day(20100.0, 20100.0)                         # opens and closes its first bar far above the value area -> CE
    ins = day(20100.0, 20100.0)                        # opens inside the previous day's value (around 20100) -> nothing
    dn = day(19900.0, 19900.0)                         # far below the previous day's value -> PE
    G = {u: {k: np.stack([d0[k], up[k], ins[k], dn[k]]) for k in ("open", "high", "low", "close")} for u in AR.DA.UNDS}
    base_ord = __import__("datetime").date(2024, 3, 4).toordinal()
    for u in G:
        G[u]["days"] = np.array([base_ord, base_ord + 1, base_ord + 2, base_ord + 3])
    s = AR.r52_signals(G)
    one = s[s.und == "NIFTY"].sort_values("day")
    assert list(one.side) == ["C", "P"] and list(one.day) == [base_ord + 1, base_ord + 3]
    assert (one.e == 5).all() and (one.dm == 4).all()


# ------------------------------------------------------------------------------------------------ R243 S/R, trend lines, flow
def _flow_for(x, seed=7):
    rng = np.random.default_rng(seed)
    n = len(x)
    return dict(delta=rng.uniform(-0.6, 0.6, n), vol=rng.uniform(100, 3000, n), up=rng.integers(0, 6, n), dn=rng.integers(0, 6, n))


def test_srflow_setups_read_only_bars_up_to_their_own():
    import r243srflow as SF
    x = _bars_frame(seed=43, days=10)
    fl = _flow_for(x)
    full = SF.setups(x, fl)
    assert set(full) == set(SF.SETUPS)
    fired = {k: int((v != 0).sum()) for k, v in full.items()}
    assert all(v > 0 for v in fired.values()), fired                      # every setup fires on the synthetic days
    for cut in (220, 401, 640):
        part = SF.setups(x.iloc[:cut + 1].reset_index(drop=True), {k: v[:cut + 1] for k, v in fl.items()})
        for k in full:
            assert (part[k] == full[k][:cut + 1]).all(), (k, cut)


def test_flow_setups_are_subsets_of_their_price_controls():
    import r243srflow as SF
    x = _bars_frame(seed=44, days=10)
    S = SF.setups(x, _flow_for(x, 9))
    for flow, ctrl in (("SR_ABSORB", "SR_REJECT"), ("SR_BREAK_FLOW", "SR_BREAK"), ("TL_BREAK_FLOW", "TL_BREAK")):
        k = S[flow] != 0
        assert (S[ctrl][k] == S[flow][k]).all() and k.sum() < (S[ctrl] != 0).sum()
    none = SF.setups(x, dict(delta=np.full(len(x), np.nan), vol=np.full(len(x), np.nan), up=np.zeros(len(x), int), dn=np.zeros(len(x), int)))
    assert all((none[k] == 0).all() for k in ("SR_ABSORB", "EXHAUST", "SR_BREAK_FLOW", "TL_BREAK_FLOW", "TL_BOUNCE", "FP_STACK"))   # no flow, no flow setup
    assert (none["SR_BREAK"] != 0).sum() > 0


# ------------------------------------------------------------------------------------------------ R244 debit spread
def test_debit_spread_stop_on_closes_and_time_exit():
    import r244open as OP
    mk = lambda v: np.vstack([np.full(N, v)] * 4 + [np.full(N, 1e6)]).astype(np.float64)
    L, S = mk(200.0), mk(80.0)                         # debit 120
    fb, fs, fst, tk = OP.SIM.SLIP["1x"]
    out = np.empty(6)
    assert OP.spread_sim(L, S, 5, 95, 0.70, 75.0, fb, fs, fst, tk, out)
    assert out[4] == 95 and out[5] == 5 and out[0] > 200.0 and out[2] < 80.0     # pays up for the long, gets less for the short
    L2 = L.copy()
    L2[3, 30:] = 150.0                                 # spread value 70 <= 0.7 x 120 = 84 on minute 30's close
    L2[0, 31:] = 150.0
    assert OP.spread_sim(L2, S, 5, 95, 0.70, 75.0, fb, fs, fst, tk, out)
    assert out[4] == 31 and out[5] == 1 and out[1] < 150.0 and out[3] > 80.0     # out at the next open, both legs slip
    assert not OP.spread_sim(S, L, 5, 95, 0.70, 75.0, fb, fs, fst, tk, out)      # a credit is not a debit spread


# ------------------------------------------------------------------------------------------------ R245 gamma, OI walls, max pain, trend lines
def test_chain_snapshot_walls_maxpain_and_gamma_sign():
    import r245gex as GX
    K = (20000 + 50 * np.arange(-10, 11, dtype=float))[None, :]
    S, T = np.array([20010.0]), np.array([3 / 252])
    oc, op = np.full((1, 21), 100.0), np.full((1, 21), 100.0)
    oc[0, 14] = 5000.0                                  # a call wall at 20200
    op[0, 6] = 4000.0                                   # a put wall at 19800
    iv = np.full((1, 21), 14.0)
    F = GX.chain_snapshot(S, K, oc, op, iv, iv, T)
    assert F["call_wall_dist"][0] == pytest.approx((20200 - 20010) / 20010 * 100)
    assert F["put_wall_dist"][0] == pytest.approx((20010 - 19800) / 20010 * 100)
    assert F["call_wall_share"][0] == pytest.approx(5000 / oc.sum()) and F["wall_skew"][0] > 0
    assert 19800 <= 20010 - F["maxpain_dist"][0] * 20010 / 100 <= 20200          # max pain sits between the walls
    assert -1 <= F["gex_net"][0] <= 1 and 0 < F["gex_atm_share"][0] < 1
    oc2 = oc.copy()
    oc2[0, :] = 0.0                                     # no call OI: all exposure is the puts'
    assert GX.chain_snapshot(S, K, oc2, op, iv, iv, T)["gex_net"][0] == pytest.approx(-1.0)
    nan = GX.chain_snapshot(S, K, np.full((1, 21), np.nan), np.full((1, 21), np.nan), iv, iv, T)
    assert np.isnan(nan["gex_net"][0]) and np.isnan(nan["maxpain_dist"][0])      # an empty chain is unknown, not zero


def test_trend_line_inputs_read_only_bars_up_to_their_own():
    import r245gex as GX
    x = _bars_frame(seed=45, days=8)
    F = GX.tl_feats(x)
    assert np.isfinite(F["tl_sup_dist"]).sum() > 30 and np.isfinite(F["tl_res_dist"]).sum() > 30
    for cut in (210, 377, 590):
        F2 = GX.tl_feats(x.iloc[:cut + 1].reset_index(drop=True))
        for k in F:
            a, b2 = F[k][:cut + 1], F2[k]
            assert ((a == b2) | (np.isnan(a) & np.isnan(b2))).all(), (k, cut)


# ------------------------------------------------------------------------------------------------ R246 enhanced selector
def test_percentile_blend_and_leave_one_year_out_mask():
    import pandas as pd
    import r246enh as EN
    tr = np.array([0.1, 0.2, 0.3, 0.4])
    assert list(EN.pct_of(tr, np.array([0.05, 0.2, 0.35, 0.9]))) == [0.0, 0.5, 0.75, 1.0]
    d0 = __import__("datetime").date
    days = np.array([d0(2022, 12, 20).toordinal() + i for i in range(0, 400)])       # Dec 2022 .. Jan 2024
    X = pd.DataFrame(dict(day=days))
    m = EN.loyo_mask(X, 2023, days)
    yrs = np.array([d0.fromordinal(int(d)).year for d in days])
    assert not m[yrs == 2023].any()                                                  # no test-year row trains
    first, last = np.where(yrs == 2023)[0][[0, -1]]
    assert not m[first - EN.EMB:first].any() and not m[last + 1:last + 1 + EN.EMB].any()   # embargo on both sides
    assert m[first - EN.EMB - 1] and m[last + EN.EMB + 1]


# ------------------------------------------------------------------------------------------------ R247 stress / enhancement tools
def test_be_sim_equals_r220sim_without_breakeven_and_moves_the_stop_with_it():
    import r247stress as ST
    rng = np.random.default_rng(47)
    n_ok = 0
    for _ in range(300):
        C = _rand_path(rng)
        e = int(rng.integers(5, 300))
        sq = min(e + int(rng.choice([30, 60])), 360)
        s, t = float(rng.choice([0.15, 0.2])), float(rng.choice([0.3, 0.4, -1.0]))
        fb, fs, fst, tk = ST.SIM.SLIP["2x"]
        a = ST.SIM.simulate(C, e, sq, -1, s, t, 75.0, fb, fs, fst, tk)
        b = ST.be_sim(C, e, sq, s, t, -1.0, 75.0, fb, fs, fst, tk)
        if a[3] < 0:
            assert b[2] < 0
            continue
        assert b[0] == pytest.approx(a[1]) and b[1] == pytest.approx(a[2]) and b[3] == a[4] and b[4] == a[5]
        n_ok += 1
    assert n_ok > 200
    mk = np.vstack([np.full(N, 100.0)] * 4 + [np.full(N, 1e6)]).astype(np.float64)
    mk[1, 12] = 116.0                                  # +16% high at minute 12 arms the breakeven
    mk[:4, 13:20] = 105.0                              # it holds above the fill for a while
    mk[2, 20] = 99.0                                   # then dips under the fill at minute 20
    fb, fs, fst, tk = ST.SIM.SLIP["1x"]
    off = ST.be_sim(mk, 10, 40, 0.15, 0.30, -1.0, 75.0, fb, fs, fst, tk)
    on = ST.be_sim(mk, 10, 40, 0.15, 0.30, 0.15, 75.0, fb, fs, fst, tk)
    assert off[4] == 5 and off[3] == 40 and on[4] == 1 and on[3] == 20


def test_agent_day_cap_and_day_stop():
    import pandas as pd
    import r247stress as ST
    t = pd.DataFrame(dict(day=[1] * 6, dm=[19, 30, 60, 90, 120, 150], und=list("ABCDEF"), score=[0.99] * 6,
                          xr=[25, 55, 85, 115, 145, 175], net2=[-2000.0, -1500.0, 500.0, 500.0, 500.0, 500.0]))
    assert len(ST.agent(t, 0.5)) == 3 and len(ST.agent(t, 0.5, max_day=5)) == 5
    a = ST.agent(t, 0.5, max_day=5, day_stop=3000.0)
    assert list(a.dm) == [19, 30]                      # after -3,500 closed by minute 55, nothing new is taken
