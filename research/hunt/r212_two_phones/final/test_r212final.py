"""R212 final tests: the final rule set's rows on the two-phone account (cash rule, whole lots, never above the setting or the
arm's own cap, no negative free cash), on synthetic trades; plus checks on the real cache when it is there.
Plain-English notes, 1 Dec 2026.

    python -m pytest research/hunt/r212_two_phones/final -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import r212final as F  # noqa: E402
import r212account as A  # noqa: E402


def fake_k75(tmp_path, n=60, seed=3) -> Path:
    rng = np.random.default_rng(seed)
    days = np.array([f"2025-{4 + i % 3:02d}-{1 + i % 27:02d}" for i in range(n)] + ["2024-12-02", "2026-11-20"])
    m = len(days)
    er = rng.integers(5, 300, m)
    p = tmp_path / "liq.npz"
    np.savez(p, day=days, er=er, xr=er + rng.integers(1, 31, m), real_e=rng.uniform(80, 600, m),
             qty=np.full(m, 75.0), net=rng.normal(200, 1_500, m))
    return p


def test_k75_rows_always_one_lot_and_inside_the_window(tmp_path):
    rows = F.k75_rows(F.SPAN, fake_k75(tmp_path))
    assert len(rows) == 60                               # the two out-of-window days are dropped
    for r in rows:
        assert r["arm"] == "LIQ" and r["want"] == 1 and set(r["opts"]) == {1}
        assert r["opts"][1]["cost"] > 0 and r["opts"][1]["xr"] > r["er"]


def synth_final(rng, n=500):
    """Rows shaped like the final set: R51 1 lot, R72 2 or 1 (priced at 1 and 2), Liquidity K75 1 lot."""
    out = []
    for _ in range(n):
        arm = str(rng.choice(A.ARMS))
        d = f"2025-06-{1 + int(rng.integers(0, 25)):02d}"
        er = int(rng.integers(0, 360))
        xr = er + int(rng.integers(1, 90))
        c1, n1 = float(rng.uniform(3_000, 40_000)), float(rng.normal(100, 2_000))
        want = int(rng.choice((1, 2))) if arm == "R72" else 1
        opts = {1: dict(net=n1, cost=c1, xr=xr)}
        if arm == "R72":
            opts[2] = dict(net=A.net_linear(n1, 2) - 10, cost=2 * c1 * 1.002, xr=xr)
        out.append(dict(arm=arm, day=d, er=er, want=want, opts=opts))
    return out


@pytest.mark.parametrize("start", [50_000.0, 100_000.0, 8_000.0])
def test_final_rows_cash_rule(start):
    rows = synth_final(np.random.default_rng(int(start)))
    res = A.simulate(rows, start)
    for t in res["trades"]:
        assert isinstance(t["lots_k"], int) and 1 <= t["lots_k"] <= t["want"] <= F.SETTING
        if t["arm"] != "R72":
            assert t["lots_k"] == 1                      # R51 V3 and Liquidity K75 are always 1 lot
        assert t["lots_k"] <= 2
        assert t["cost_k"] <= t["free"] + 1e-9           # never buys what the free cash cannot pay
    assert res["min_free_after_buy"] is None or res["min_free_after_buy"] >= -1e-9
    assert len(res["trades"]) + sum(res["skipped"].values()) == len(rows)


def test_r72_two_lots_cut_to_one_then_skip():
    o = {1: dict(net=0, cost=30_000, xr=50), 2: dict(net=0, cost=60_100, xr=50)}
    assert A.choose_lots(60_000, 2, o) == 1              # 2 x 30k fits on paper, the 2-lot fill does not
    assert A.choose_lots(70_000, 2, o) == 2
    assert A.choose_lots(29_999, 2, o) == 0


def test_tied_cash_blocks_a_second_buy_until_the_exit():
    rows = [dict(arm="LIQ", day="2025-04-01", er=10, want=1, opts={1: dict(net=500, cost=40_000, xr=40)}),
            dict(arm="R51", day="2025-04-01", er=20, want=1, opts={1: dict(net=0, cost=20_000, xr=60)}),
            dict(arm="R72", day="2025-04-01", er=40, want=2, opts={1: dict(net=0, cost=25_000, xr=80),
                                                                   2: dict(net=0, cost=50_000, xr=80)})]
    res = A.simulate(rows, 50_000)
    assert res["skipped"] == {"R51": 1}                  # 10k free while Liquidity holds 40k
    assert [t["lots_k"] for t in res["trades"]] == [1, 2]   # Liquidity's exit at 40 frees 50.5k for R72's 2 lots


CACHED = (F.LIQ_FILE.exists() and (A.CACHE / "r202" / "trades.json").exists()
          and (A.CACHE / "r211" / "W" / "combo_lots_slip2.npz").exists())


@pytest.mark.skipif(not CACHED, reason="needs the R209 / R211 / R212 final caches")
def test_real_final_rows():
    rows = F.final_rows()
    by = {a: [r for r in rows if r["arm"] == a] for a in A.ARMS}
    assert len(by["LIQ"]) == 591 and round(sum(r["opts"][1]["net"] for r in by["LIQ"])) == 196136
    assert all(r["want"] == 1 for r in by["R51"] + by["LIQ"])
    assert {r["want"] for r in by["R72"]} <= {1, 2}
    for start in A.PHONES.values():
        res = A.simulate(rows, start)
        assert res["min_free_after_buy"] >= -1e-6
        assert all(t["lots_k"] <= t["want"] for t in res["trades"])
