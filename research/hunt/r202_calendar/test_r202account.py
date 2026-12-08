import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import r202account as A  # noqa: E402


def t(day, er, xr, net, rE, qty=75, arm="R72"):
    return dict(day=day, er=er, xr=xr, net=net, rE=rE, qty=qty, und="NIFTY", side="C", strike=0.0)


def test_lots_for():
    assert A.lots_for(50_000, 15_000) == 3          # 45k fits
    assert A.lots_for(40_000, 15_000) == 2
    assert A.lots_for(20_000, 15_000) == 1
    assert A.lots_for(10_000, 15_000) == 0          # not even one lot: skipped
    assert A.lots_for(1e9, 100) == 3                # never more than the setting


def test_net_at_brokerage_once():
    assert A.net_at(1000, 1) == 1000
    assert abs(A.net_at(1000, 3) - (3 * 1047.2 - 47.2)) < 1e-9
    assert A.net_at(-500, 0) == 0


def test_shared_cash_and_compounding():
    # R72 buys 3 lots at 200 x 75 = 15k each (45k tied); Liquidity at the same minute has 5k left -> skipped.
    trades = {"R72": [t("2025-01-01", 10, 40, 1000, 200)],
              "LIQ": [t("2025-01-01", 20, 50, 500, 100)],
              "R51": [t("2025-01-02", 10, 20, 100, 250)]}
    r = A.simulate(trades)
    arms = [(x["arm"], x["lots_k"]) for x in r["trades"]]
    assert ("R72", 3) in arms and r["skipped"] == {"LIQ": 1}
    # next day: cash = 50k + 3*(1047.2)-47.2 = 53,094.4; R51 costs 18,750 a lot -> 2 lots
    assert ("R51", 2) in arms


def test_exit_before_entry_frees_cash():
    trades = {"R72": [t("2025-01-01", 10, 20, -2000, 200), t("2025-01-01", 20, 30, 0, 200)], "LIQ": [], "R51": []}
    r = A.simulate(trades)
    # first exits at 20, so the second (entry 20) sees 50k - (3*(-1952.8)+47.2)... = 44,094.4 free -> 2 lots
    assert [x["lots_k"] for x in r["trades"]] == [3, 2]


def test_fixed_mode_does_not_use_profit():
    trades = {"R72": [t("2025-01-01", 10, 20, 20_000, 200), t("2025-01-02", 10, 20, 0, 300)], "LIQ": [], "R51": []}
    assert [x["lots_k"] for x in A.simulate(trades, compound=True)["trades"]] == [3, 3]
    assert [x["lots_k"] for x in A.simulate(trades, compound=False)["trades"]] == [3, 2]
