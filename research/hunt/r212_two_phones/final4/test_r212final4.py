"""R212 final4 tests: R52 as a fourth arm on the two-phone account (always 1 lot, inside the window, last on a same-minute
tie, skipped when the cash left cannot pay), the account code restored after the four-arm run, and on the real caches:
R52's total equals R207's reported row, FINAL3 equals R212 final exactly. Plain-English notes, 1 Dec 2026.

    python -m pytest research/hunt/r212_two_phones/final4 -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parent / "final"), str(HERE.parent)):
    sys.path.insert(0, p)
import r212final4 as F4  # noqa: E402
import r212account as A  # noqa: E402


def fake_r52(tmp_path, n=40, seed=5) -> Path:
    rng = np.random.default_rng(seed)
    days = np.array([f"2025-{5 + i % 4:02d}-{1 + i % 27:02d}" for i in range(n)] + ["2025-03-31", "2026-11-14"])
    m = len(days)
    er = np.full(m, 5)
    p = tmp_path / "r52.npz"
    np.savez(p, day=days, er=er, xr=er + rng.integers(1, 91, m), real_e=rng.uniform(80, 600, m), qty=np.full(m, 75.0),
             net=rng.normal(250, 1_500, m))
    return p


def test_r52_rows_one_lot_inside_the_window(tmp_path):
    rows = F4.r52_rows(F4.F.SPAN, fake_r52(tmp_path))
    assert len(rows) == 40                                   # 31 Mar 2025 and 14 Nov 2026 are outside the window
    for r in rows:
        assert r["arm"] == "R52" and r["want"] == 1 and set(r["opts"]) == {1}
        assert r["opts"][1]["cost"] > 0 and 0 < r["opts"][1]["xr"] - r["er"] <= 90


def test_four_arms_restores_the_account_code():
    before = (A.ARMS, dict(A.ORDER))
    with F4._four_arms():
        assert A.ARMS == ("R51", "R72", "LIQ", "R52") and A.ORDER["R52"] > max(before[1].values())
    assert (A.ARMS, A.ORDER) == before
    with pytest.raises(RuntimeError):
        with F4._four_arms():
            raise RuntimeError
    assert (A.ARMS, A.ORDER) == before


def _row(arm, er, cost, xr, net=0.0, want=1, day="2025-04-02"):
    return dict(arm=arm, day=day, er=er, want=want, opts={1: dict(net=net, cost=cost, xr=xr)})


def test_r52_last_on_a_tie_and_skipped_when_the_cash_is_gone():
    rows = [_row("R52", 5, 20_000, 60), _row("R51", 5, 20_000, 30), _row("LIQ", 5, 20_000, 20)]
    with F4._four_arms():
        res = A.simulate(rows, 50_000)
    assert [t["arm"] for t in res["trades"]] == ["LIQ", "R51"]   # R52 comes last and finds 10k
    assert res["skipped"] == {"R52": 1}


def test_r52_never_more_than_one_lot_and_frees_cash_at_its_exit():
    rows = [_row("R52", 5, 30_000, 40, net=1_000), _row("R72", 41, 30_000, 80, want=2) | {
        "opts": {1: dict(net=0, cost=30_000, xr=80), 2: dict(net=0, cost=60_000, xr=80)}}]
    with F4._four_arms():
        res = A.simulate(rows, 100_000)
        s = A.summary(res, 100_000, ["2025-04-02"])
    assert [(t["arm"], t["lots_k"]) for t in res["trades"]] == [("R52", 1), ("R72", 2)]
    assert s["trades"]["R52"] == 1 and s["profit_by_arm"]["R52"] == 1_000
    assert s["lots_used"]["R52"] == {1: 1}


def test_no_r52_rows_means_the_same_result_with_four_arms():
    rng = np.random.default_rng(9)
    rows = [_row(str(rng.choice(["R51", "R72", "LIQ"])), int(rng.integers(0, 300)), float(rng.uniform(5e3, 4e4)),
                 0, float(rng.normal(100, 2e3))) for _ in range(300)]
    for r in rows:
        r["opts"][1]["xr"] = r["er"] + int(rng.integers(1, 60))
    a = A.simulate(rows, 50_000)
    with F4._four_arms():
        b = A.simulate(rows, 50_000)
    assert a == b


CACHED = F4.R52_FILE.exists() and F4.F.LIQ_FILE.exists() and (A.CACHE / "r211" / "W" / "combo_lots_slip2.npz").exists()


@pytest.mark.skipif(not CACHED, reason="needs the R209 / R211 / R212 final / final4 caches")
def test_real_r52_matches_r207_and_final3_matches_final():
    import r212f4r52 as R
    rep = R.reported()
    rows = F4.r52_rows()
    assert len(rows) == rep["trades"] == 859
    assert round(sum(r["opts"][1]["net"] for r in rows)) == rep["net"] == 236984
    assert all(r["er"] >= 5 and 0 < r["opts"][1]["xr"] - r["er"] <= 90 for r in rows)
    res, _days, _x = F4.run_all()
    F4.check_final3(res)                                    # asserts A Rs 18,77,760 and B Rs 17,07,262, every key number
    for ph in ("A", "B"):
        s = res[f"{ph}_final4"]
        assert s["trades"]["R52"] + s["skipped_no_cash"]["R52"] == 859
        assert set(s["lots_used"]["R52"]) == {1}


@pytest.mark.skipif(not (HERE / "results" / "results.json").exists(), reason="run r212final4.py first")
def test_page_builds_white_with_r52():
    import r212f4html as H
    doc = json.loads((HERE / "results" / "results.json").read_text())
    days = {k: {} for k in doc["runs"]}
    html = H.build(doc, days)
    assert "--surface-0: #ffffff" in html and "R52 step lock (1 lot)" in html and "FINAL4" in html
    assert "failed the locked holdout" in html and "__" not in html.split("<script>")[0]
