"""R211 tests (PREREG.md section 10): synthetic, no data. Run: python -m pytest research/hunt/r211_direction -q"""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))
import r211cfg as K  # noqa: E402
import r211lib as L  # noqa: E402

N = K.N


# ------------------------------------------------------------------------------------------------ synthetic market
def _days(nd=30, start=date(2024, 1, 1)):
    out, d = [], start
    while len(out) < nd:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _index(rng, nd, base=20000.0):
    r = rng.normal(0, 3e-4, (nd, N)).cumsum(axis=1)
    c = base * np.exp(r + rng.normal(0, 0.003, (nd, 1)).cumsum(axis=0))
    o = c * (1 + rng.normal(0, 1e-4, c.shape))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 2e-4, c.shape)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 2e-4, c.shape)))
    A = np.stack([o, h, l, c], axis=1)
    A[:, :, 7] = np.nan                      # a missing minute
    return A


def _chain(rng, nd, spot):
    S = spot[:, 3]
    off = np.arange(-K.OFFS, K.OFFS + 1)
    step = 50.0
    atm = np.round(S / step) * step                                       # (nd, N)
    strike = atm[:, None, None, :] + off[None, None, :, None] * step
    strike = np.repeat(strike, 2, axis=1)
    close = np.abs(rng.normal(100, 30, strike.shape))
    return {"close": close, "open": close * (1 + rng.normal(0, 0.01, close.shape)),
            "iv": np.abs(rng.normal(15, 2, strike.shape)), "oi": np.abs(rng.normal(1e5, 3e4, strike.shape)),
            "vol": np.abs(rng.normal(1e4, 3e3, strike.shape)), "strike": strike, "spot": S.copy(),
            "has": np.ones(nd, dtype=bool)}


def _market(seed=1, nd=30):
    rng = np.random.default_rng(seed)
    days = _days(nd)
    IDX = {u: _index(rng, nd, 20000 + 1000 * k) for k, u in enumerate(K.ALL_IDX)}
    V = _index(rng, nd, 14.0)
    S = 6
    sc = np.stack([_index(rng, nd, 1000.0 + 50 * s)[:, 3] for s in range(S)], axis=1)
    so = sc * (1 + rng.normal(0, 1e-4, sc.shape))
    sv = np.abs(rng.normal(1e4, 2e3, sc.shape))
    CH = _chain(rng, nd, IDX["NIFTY"])
    exps = [d + timedelta(days=(1 - d.weekday()) % 7) for d in days]
    return rng, days, IDX, V, (sc, so, sv), CH, exps


def _all_inputs(days, IDX, V, stk, CH, exps, und="NIFTY"):
    own = L.own_inputs(IDX[und], days)
    f = {k: v for k, v in own.items() if not k.startswith("_")}
    f.update(L.cross_inputs(und, IDX))
    f.update(L.vix_inputs(V))
    f.update(L.chain_inputs(CH))
    T = L.minute_years_to_expiry(days, exps)
    g = L.gamma_inputs(CH, T)
    f.update(g)
    sc, so, sv = stk
    c = L.stock_inputs(sc, so, sv, own["_cf"], np.ones(sc.shape[1], dtype=bool))
    ch = c.pop("_ch")
    f.update(c)
    f.update({k: v for k, v in ch.items()})
    f.update(L.momentum_inputs(own, g["gex"], np.array([e == d for e, d in zip(exps, days)])))
    return f


def _noise_from(rng, a, i, e, axis_days=0):
    """Replace minute e.. of day i and all later days by noise (a copy)."""
    b = np.array(a, dtype=np.float64, copy=True)
    sl_today = (slice(i, i + 1),) + (slice(None),) * (b.ndim - 2) + (slice(e, None),)
    sl_later = (slice(i + 1, None),) + (slice(None),) * (b.ndim - 1)
    scale = np.nanmean(np.abs(b)) if np.isfinite(b).any() else 1.0
    b[sl_today] = np.abs(rng.normal(scale, scale * 0.1, b[sl_today].shape))
    b[sl_later] = np.abs(rng.normal(scale, scale * 0.1, b[sl_later].shape))
    return b


# ================================================================================================ the look-ahead guard
@pytest.mark.parametrize("i,e", [(25, 5), (25, 120), (26, 355), (29, 200)])
def test_no_input_reads_the_future(i, e):
    rng, days, IDX, V, stk, CH, exps = _market()
    f0 = _all_inputs(days, IDX, V, stk, CH, exps)
    IDX2 = {u: _noise_from(rng, a, i, e) for u, a in IDX.items()}
    V2 = _noise_from(rng, V, i, e)
    stk2 = tuple(_noise_from(rng, a, i, e) for a in stk)
    CH2 = {k: (_noise_from(rng, v, i, e) if k in ("close", "open", "iv", "oi", "vol", "spot") else v) for k, v in CH.items()}
    # strikes of the future are also replaced (a different contract can roll in)
    st = np.array(CH["strike"], copy=True)
    st[i, ..., e:] += 50.0
    st[i + 1:] += 100.0
    CH2["strike"] = st
    f1 = _all_inputs(days, IDX2, V2, stk2, CH2, exps)
    bad = []
    for k in f0:
        a, b = f0[k][i, e - 1], f1[k][i, e - 1]
        if not ((np.isnan(a) and np.isnan(b)) or np.isclose(a, b, rtol=1e-9, atol=1e-12)):
            bad.append((k, a, b))
        a, b = f0[k][:i], f1[k][:i]
        if not np.allclose(np.nan_to_num(a, nan=-7.0), np.nan_to_num(b, nan=-7.0)):
            bad.append((k, "earlier days changed"))
    assert not bad, bad[:10]


def test_positioning_reads_earlier_days_only():
    days = _days(10)
    pos = pd.DataFrame({c: np.arange(10, dtype=float) for c in ("fii_fut_ls", "fii_fut_ls_d1", "fii_fut_ls_d5", "fii_opt_net",
                                                                  "cli_opt_net", "pro_opt_net")}, index=days)
    fpi = pd.DataFrame({"z": np.arange(10, dtype=float) * 10}, index=days)
    pcr = pd.Series(np.arange(10, dtype=float) * 100, index=days)
    f = L.positioning_inputs(days, pos, fpi, pcr)
    assert np.isnan(f["fii_fut_ls"][0, 0]) and f["fii_fut_ls"][5, 0] == 4.0     # day 5 sees day 4's file
    assert f["pcr_bhav"][5, 100] == 400.0
    assert f["fpi_z"][5, 0] == 30.0                                               # report date <= two sessions back
    assert np.isnan(f["fpi_z"][1, 0])


def test_labels_read_only_to_the_horizon():
    rng, days, IDX, *_ = _market()
    C = IDX["NIFTY"][:, 3]
    cf = L.ffill_days(C)
    es = np.array(K.DECISION)
    y0 = L.labels(C, cf, es, K.HZ)
    j = list(es).index(100)
    C2 = C.copy()
    C2[3, 100 + K.HZ:] = 1.0                                       # after the 30 minutes: changes nothing
    assert y0[3, j] == L.labels(C2, L.ffill_days(C2), es, K.HZ)[3, j]
    C3 = C.copy()
    C3[3, 100 + K.HZ - 1] = C3[3, 99] * 1.5                        # the last minute inside the horizon decides
    assert L.labels(C3, L.ffill_days(C3), es, K.HZ)[3, j] == 1.0


def test_foreign_bar_known_62_minutes_after_its_start():
    days = [date(2025, 3, 3)]
    bars = pd.DataFrame({"symbol": ["ES=F"] * 2, "start": [datetime(2025, 3, 3, 10, 0), datetime(2025, 3, 3, 11, 0)],
                         "open": [100.0, 100.0], "close": [101.0, 99.0]})
    R, NEW = L.foreign_known(days, bars)["ES=F"]
    m_known = (11 * 60 + 2) - (9 * 60 + 15) - 1                    # close of minute m = 09:15 + m + 1 >= 11:02
    assert np.isnan(R[0, m_known - 1]) and R[0, m_known] == pytest.approx(0.01)
    assert NEW[0, m_known] and not NEW[0, m_known + 1]
    m2 = (12 * 60 + 2) - (9 * 60 + 15) - 1
    assert R[0, m2] == pytest.approx(-0.01)


def test_sequence_tensor_has_no_future():
    import r211data as D
    rng = np.random.default_rng(3)
    days = _days(5)
    seq = {"a": rng.normal(size=(5, N)), "b": rng.normal(size=(5, N))}
    df = pd.DataFrame({"day": [days[2], days[3]], "e": [5, 200]})
    X0 = D.seq_tensor(days, seq, df)
    seq2 = {k: v.copy() for k, v in seq.items()}
    for k in seq2:
        seq2[k][3, 200:] = 99.0
        seq2[k][4:] = 99.0
    X1 = D.seq_tensor(days, seq2, df)
    assert np.array_equal(X0, X1)
    assert X0.shape == (2, K.SEQ_LEN, 2)
    assert np.isclose(float(X0[1, -1, 0]), seq["a"][3, 199], atol=1e-2)       # the last row is minute e - 1
    assert np.isclose(float(X0[0, -1, 0]), seq["a"][2, 4], atol=1e-2)
    assert np.isclose(float(X0[0, -6, 0]), seq["a"][1, N - 1], atol=1e-2)     # crosses into the previous session


# ================================================================================================ gamma, expiry, folds
def test_gex_sign():
    nd = 2
    rng, days, IDX, V, stk, CH, exps = _market(nd=nd)
    T = L.minute_years_to_expiry(days, [d + timedelta(days=3) for d in days])
    calls = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in CH.items()}
    calls["oi"][:, 1] = 0.0
    puts = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in CH.items()}
    puts["oi"][:, 0] = 0.0
    assert (L.gamma_inputs(calls, T)["gex"][:, 10:] > 0).all()
    assert (L.gamma_inputs(puts, T)["gex"][:, 10:] < 0).all()
    assert (L.gamma_inputs(CH, T)["gamma_tot"][:, 10:] > 0).all()


def test_bs_gamma_matches_formula():
    g = L.bs_gamma(np.array(100.0), np.array(100.0), np.array(0.2), np.array(1.0))
    d1 = 0.1
    assert float(g) == pytest.approx(np.exp(-0.5 * d1 * d1) / np.sqrt(2 * np.pi) / (100 * 0.2), rel=1e-9)
    assert np.isnan(L.bs_gamma(np.array(100.0), np.array(100.0), np.array(0.0), np.array(1.0)))


def test_rule_expiry_moves_back_on_a_holiday():
    tue = date(2026, 11, 17)
    assert L.rule_expiry("NIFTY", date(2026, 11, 16), set()) == tue
    assert L.rule_expiry("NIFTY", date(2026, 11, 13), {tue}) == date(2026, 11, 16)
    assert L.rule_expiry("NIFTY", tue, {tue}) == date(2026, 11, 24)            # today is a holiday: next week's
    assert L.rule_expiry("SENSEX", date(2026, 11, 16), set()) == date(2026, 11, 19)
    assert L.rule_expiry("BANKNIFTY", date(2026, 11, 2), set()) == date(2026, 11, 24)
    assert L.rule_expiry("BANKNIFTY", date(2026, 11, 25), set()) == date(2026, 12, 29)


def test_walk_forward_refit_never_trains_on_the_quarter():
    for q in K.QUARTERS:
        assert L.wf_train_end(q, False) == q
        h = L.wf_train_end(q, True)
        assert h <= q and (q - h).days < 190
    assert L.wf_train_end(date(2023, 4, 1), True) == date(2023, 1, 1)
    assert L.wf_train_end(date(2023, 7, 1), True) == date(2023, 7, 1)


# ================================================================================================ statistics
def test_auc_bootstrap_finds_a_signal_and_not_a_coin():
    rng = np.random.default_rng(0)
    n = 6000
    day = np.repeat(np.arange(300), 20)
    y = rng.integers(0, 2, n).astype(float)
    p_sig = 0.5 + 0.15 * (y - 0.5) + rng.normal(0, 0.1, n)
    p_coin = rng.normal(0.5, 0.1, n)
    assert L.boot_auc(y, p_sig, day, n=300)["p"] < 0.01
    assert L.boot_auc(y, p_coin, day, n=300)["p"] > 0.05
    assert L.boot_auc(y, p_sig, day, n=300, p_ref=p_coin)["p"] < 0.01
    assert L.auc(np.array([0, 0, 1, 1.0]), np.array([0.1, 0.2, 0.8, 0.9])) == 1.0


def test_top_accuracy():
    y = np.array([1, 0, 1, 0, 1, 0, 1, 0, 1, 0.0])
    p = np.array([0.9, 0.1, 0.55, 0.52, 0.45, 0.48, 0.5, 0.5, 0.95, 0.6])
    acc, n, _ = L.top_acc(y, p, frac=0.3)
    assert n == 3 and acc == 1.0


def test_hit_test():
    day = np.repeat(np.arange(200), 5)
    assert L.hit_test(np.ones(1000) * (np.arange(1000) % 10 < 7), day, n=300)["p"] < 0.01
    assert L.hit_test((np.arange(1000) % 2).astype(float), day, n=300)["p"] > 0.2


def test_twin():
    a = np.full(100, 50.0)
    o = np.full(100, -60.0)
    assert L.twin_p(a, o, n=500) < 0.01
    assert L.twin_p(o, a, n=500) > 0.9


def test_bh():
    q = L.bh({"a": 1e-6, "b": 0.5}, 10)
    assert q["a"] == pytest.approx(1e-5) and q["b"] == pytest.approx(1.0)


# ================================================================================================ the money test
class _F:
    def buy(self, p, v):
        return np.asarray(p) + 1.0

    def sell(self, p, v):
        return np.asarray(p) - 1.0


class _C:
    def charge(self, buy, price, qty, dn, bse):
        return np.array([20.0])


def _flat_chain(price_path):
    nd = 1
    shape = (nd, 2, 2 * K.OFFS + 1, N)
    strike = np.full(shape, np.nan)
    for j, o in enumerate(range(-K.OFFS, K.OFFS + 1)):
        strike[:, :, j, :] = 20000 + 50 * o
    op = np.full(shape, np.nan)
    op[0, 0, K.OFFS, :] = price_path
    return {"strike": strike, "open": op, "vol": np.ones(shape) * 100, "close": op}


def test_trade_fill_exit_and_charges():
    path = np.arange(N, dtype=float) + 100.0
    CH = _flat_chain(path)
    t = L.trade(CH, 0, 0, 100, 130, 75, 0, False, _F(), _C())
    assert t["ent"] == 100 and t["ext"] == 130
    assert t["net"] == pytest.approx(((230 - 1) - (200 + 1)) * 75 - 40)
    path2 = path.copy()
    path2[100:103] = np.nan                                           # no fill within 2 minutes: no trade
    assert L.trade(_flat_chain(path2), 0, 0, 100, 130, 75, 0, False, _F(), _C()) is None
    path3 = path.copy()
    path3[130:] = np.nan                                              # no exit print: the last one before
    assert L.trade(_flat_chain(path3), 0, 0, 100, 130, 75, 0, False, _F(), _C())["ext"] == 129
    assert L.trade(CH, 0, 0, 355, 355, 75, 0, False, _F(), _C()) is None   # the cap leaves no time


def test_trade_follows_the_strike_when_it_changes_row():
    path = np.arange(N, dtype=float) + 100.0
    CH = _flat_chain(path)
    # from minute 110 the entry strike (offset 0 at e - 1) sits in offset -1's row (the index rose a step)
    CH["strike"][0, 0, K.OFFS - 1, 110:] = 20000
    CH["strike"][0, 0, K.OFFS, 110:] = 20050
    CH["open"][0, 0, K.OFFS - 1, 110:] = 500.0
    CH["open"][0, 0, K.OFFS, 110:] = 1.0
    t = L.trade(CH, 0, 0, 100, 130, 1, 0, False, _F(), _C())
    assert t["xf"] == 499.0


def test_one_trade_at_a_time():
    rows = pd.DataFrame({"und": ["NIFTY"] * 4, "day": [date(2024, 1, 1)] * 4, "e": [10, 20, 40, 45], "ext": [40, 50, 70, 75]})
    k = L.one_at_a_time(rows)
    assert list(k.e) == [10, 40]


# ================================================================================================ gates
def _ok_t1():
    return dict(h_auc={"stat": 0.04, "p": 0.001}, h_top=0.56, b_top=0.54, vs_base={"stat": 0.01, "p": 0.01}, wf_quarters_ok=10)


def test_gate_t1_each_item_fails_alone():
    assert L.gate_t1(**_ok_t1()) == []
    for k, bad in (("h_auc", {"stat": 0.04, "p": 0.2}), ("h_auc", {"stat": 0.02, "p": 0.001}), ("h_top", 0.54),
                   ("b_top", 0.52), ("vs_base", {"stat": 0.01, "p": 0.2}), ("wf_quarters_ok", 8)):
        a = _ok_t1()
        a[k] = bad
        assert len(L.gate_t1(**a)) == 1, k


def test_gate_money_each_item_fails_alone():
    ok = dict(design_net=1.0, a_net=1.0, b_net=1.0, twin=0.01, q_pos=9, n_design=50, n_hold=50)
    assert L.gate_money(**ok) == []
    for k, bad in (("design_net", -1.0), ("a_net", 0.0), ("b_net", -5.0), ("twin", 0.2), ("q_pos", 7), ("n_hold", 10)):
        a = dict(ok)
        a[k] = bad
        assert len(L.gate_money(**a)) == 1, k


def test_gate_rule_each_item_fails_alone():
    good = {"share": 0.56, "p": 0.01, "n": 100}
    assert L.gate_rule(good, good, 1.0, 1.0) == []
    assert len(L.gate_rule({**good, "p": 0.2}, good, 1.0, 1.0)) == 1
    assert len(L.gate_rule(good, {**good, "share": 0.52, "p": 0.01}, 1.0, 1.0)) == 1
    assert len(L.gate_rule(good, good, -1.0, 1.0)) == 1
    assert len(L.gate_rule(good, good, 1.0, -1.0)) == 1
    assert len(L.gate_rule(good, {**good, "n": 10}, 1.0, 1.0)) == 1


def test_lots_and_periods():
    assert K.lot("NIFTY", date(2024, 12, 2)) == 75 and K.lot("NIFTY", date(2026, 1, 5)) == 65
    assert K.lot("SENSEX", date(2024, 1, 1)) == 10 and K.lot("BANKNIFTY", date(2025, 7, 1)) == 35
    assert K.period(date(2026, 3, 31)) == "design" and K.period(date(2026, 4, 1)) == "A"
    assert K.period(date(2026, 10, 6)) == "B" and K.period(date(2021, 12, 1)) == "warm"
    assert K.M_TOTAL == 4935


def test_no_expiry_within_45_days_is_missing():
    days = [date(2022, 1, 3), date(2022, 1, 4)]
    T = L.minute_years_to_expiry(days, [date(2023, 5, 26), date(2022, 1, 6)])
    assert np.isnan(T[0]).all() and (T[1] > 0).all()
    assert T[1, -1] * 365 * 1440 == pytest.approx(2 * 1440)                # minute 374 closes at 15:30: two days to go


# ================================================================================================ networks
def test_networks_shapes_prep_and_whole_day_validation():
    torch = pytest.importorskip("torch")
    import r211nets as NN
    X = np.array([[1.0, np.nan], [2.0, 5.0], [1000.0, 6.0], [3.0, 7.0]])
    pp = NN.Prep().fit(X)
    Z = pp.transform(X)
    assert Z.shape == (4, 3) and Z[0, 2] == 1.0 and np.isfinite(Z).all()       # a missing flag for column 2
    days = np.repeat(np.arange(20), 10)
    va = NN.val_split(days)
    assert set(days[va]) == {17, 18, 19}                                         # the latest 15% of DAYS, whole
    m = NN.DeepMLP(5)
    m.eval()
    assert m(torch.randn(3, 5)).shape == (3,)
    s = NN.SeqNet(4, 5)
    s.eval()
    assert s(torch.randn(3, 5), torch.randn(3, K.SEQ_LEN, 4)).shape == (3,)
    assert len([x for x in m.net if isinstance(x, torch.nn.Linear)]) == len(K.DEEP["hidden"]) + 1


def test_saved_networks_load_back_from_float16():
    """The saved files (models/README.md) load into a fresh network and give the same answers, up to float16 rounding."""
    torch = pytest.importorskip("torch")
    import io
    import r211nets as NN
    torch.manual_seed(0)
    for net, x, s in ((NN.DeepMLP(5), torch.randn(6, 5), None),
                      (NN.SeqNet(4, 5), torch.randn(6, 5), torch.randn(6, K.SEQ_LEN, 4))):
        net.eval()
        saved = torch.load(io.BytesIO(NN.state_bytes(net)))
        assert all(v.dtype == torch.float16 for v in saved.values() if v.is_floating_point())
        fresh = type(net)(5) if s is None else NN.SeqNet(4, 5)
        fresh.load_state_dict({k: v.float() if v.is_floating_point() else v for k, v in saved.items()})
        fresh.eval()
        with torch.no_grad():
            a, b = torch.sigmoid(net(x, s)), torch.sigmoid(fresh(x, s))
        assert torch.allclose(a, b, atol=0.01)


def test_model_trades_and_rules_use_the_side_called():
    import r211study as ST
    D = pd.DataFrame({"und": ["NIFTY"] * 4, "day": [date(2024, 1, 2)] * 4, "e": [100, 110, 200, 325],
                      "net_ce": [10.0, 20.0, 30.0, 40.0], "net_pe": [-1.0, -2.0, -3.0, -4.0],
                      "ext_ce": [130, 140, 230, 355], "ext_pe": [130, 140, 230, 355], "y30": [1, 0, 1, 0.0],
                      "period": ["design"] * 4, "q": [date(2024, 1, 1)] * 4, "rod": [0.01, 0.0, 0.0, -0.02],
                      "gex": [0.0, 0.0, 0.0, 0.5]})
    p = np.array([0.9, 0.2, 0.7, 0.5])
    t = ST.model_trades(D, p, np.full(4, 0.1), np.ones(4, dtype=bool))
    assert list(t.e) == [100, 200]                     # 110 is skipped: the 100 trade is open to 130
    assert t.net.tolist() == [10.0, 30.0]
    c = ST.rule_calls(D, None, "H1a")
    assert c.side.tolist() == [-1.0] and c.net.tolist() == [-4.0] and c.right.tolist() == [1.0]
    c = ST.rule_calls(D, None, "H1b")                  # gex > 0: reversal
    assert c.side.tolist() == [1.0] and c.net.tolist() == [40.0]
