"""R226 test fixture (PREREG "Tests in code"): PyneCore's own trades for two scripts on SYNTHETIC index minutes (a seeded
random walk, 40 NSE sessions in 2025), so test_r226.py can check an independent numpy re-implementation of their signals
against PyneCore bar by bar without any market data in git.

    python3 -I research/hunt/r226_pynecore/r226fixture.py     # -> research/hunt/r226_pynecore/tests_fixture/pyne_synth.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r226data as DA  # noqa: E402
import r226run as RN  # noqa: E402
import r226scramble as SC  # noqa: E402

OUT = HERE / "tests_fixture" / "pyne_synth.json"
SCRIPTS = ("strategy_supertrend_strategy_P5Gu6F8k", "strategy_donchain_breakout_fF9nC8iP")
TAG = "SYNTH"


def synth_minutes(seed: int = 226, sessions: int = 40) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2025-03-03", periods=sessions)
    ts, o, h, lo, c = [], [], [], [], []
    px = 22000.0
    for d in days:
        for k in range(375):
            t = pd.Timestamp(d) + pd.Timedelta(minutes=555 + k)
            op = px
            px = px * float(np.exp(rng.normal(0, 6e-4)))
            ts.append(t)
            o.append(round(op, 2))
            c.append(round(px, 2))
            h.append(round(max(op, px) * (1 + abs(rng.normal(0, 2e-4))), 2))
            lo.append(round(min(op, px) * (1 - abs(rng.normal(0, 2e-4))), 2))
    x = pd.DataFrame(dict(ts=pd.DatetimeIndex(ts).tz_localize("Asia/Kolkata"), open=o, high=h, low=lo, close=c))
    return x


def main():
    x = synth_minutes()
    SC.write_set(x, TAG)
    b = DA.bars(x, 15)
    out = dict(note="synthetic minutes (seed 226), 15-minute bars; PyneCore 6.12.1 trades at defaults",
               bars=dict(ts=[str(t) for t in b.ts], open=b.open.round(4).tolist(), high=b.high.round(4).tolist(),
                         low=b.low.round(4).tolist(), close=b.close.round(4).tolist()), trades={})
    for s in SCRIPTS:
        r = RN.pyne_run(s, "NIFTY", 15, f"fixture_{s}", data=f"IDX_{TAG}_15", sec_und=TAG)
        assert r["status"] == "ok", r["err"]
        out["trades"][s] = r["trades"]
        print(s, r["trades"]["n"])
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out))


if __name__ == "__main__":
    main()
