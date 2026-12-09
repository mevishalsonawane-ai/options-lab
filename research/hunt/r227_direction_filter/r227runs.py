"""R227 PyneCore runs (PREREG.md): the three filter strategies (and their two neighbour settings) on BANKNIFTY, FINNIFTY and
MIDCPNIFTY, which R226 never ran. Bars are built exactly as R226's (r226data.bars / toml_text) from the joined lake
(~/.cache/iraalgo/r186ext_nov/lake_joined, 2024 - 13 Nov 2026), and runs are stored in R226's run cache layout
(~/.cache/iraalgo/r226/runs/<stem>/<UND>_<tf>_<sk>.json), outside git. NIFTY / SENSEX use R226's existing runs.

    python3 -I research/hunt/r227_direction_filter/r227runs.py bars
    python3 -I research/hunt/r227_direction_filter/r227runs.py run
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R226 = HERE.parent / "r226_pynecore"
sys.path.insert(0, str(R226))
import r226data as DA  # noqa: E402
import r226run as RN  # noqa: E402
import r226study as S  # noqa: E402

LAKE = Path(os.environ.get("R227_LAKE", "~/.cache/iraalgo/r186ext_nov/lake_joined")).expanduser()
NEW_UNDS = ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
FILTERS = {"TS": ("strategy_trend_following_breakout_vOfNuQ8n", "s2", 5),
           "HULL": ("strategy_72s_strat_backtesting_adaptive_hma_pt_1_FrjeeWdl", "s1", 15),
           "LUBE": ("strategy_lube_i9tJOtjl", "s0", 5)}
SETTINGS = ("s0", "s1", "s2")


def cmd_bars():
    DA.LAKE = LAKE
    D = DA.WORK / "data"
    for und in NEW_UNDS:
        x = DA.minutes(und)
        print(und, len(x), x.ts.min(), x.ts.max(), flush=True)
        for tf in DA.INTRADAY + DA.HIGHER:
            b = DA.bars(x, tf)
            nm = DA.data_name(und, tf)
            out = __import__("pandas").DataFrame(dict(
                time=b.ts.dt.tz_convert("UTC").dt.strftime("%Y-%m-%dT%H:%M:%SZ"), open=b.open, high=b.high, low=b.low,
                close=b.close, volume=b.volume))
            csv = D / f"{nm}.csv"
            out.to_csv(csv, index=False)
            for f in (D / f"{nm}.ohlcv", D / f"{nm}.toml"):
                f.unlink(missing_ok=True)
            (D / f"{nm}.toml").write_text(DA.toml_text(und, tf))
            r = subprocess.run([str(DA.PYNE), "data", "convert-from", str(csv), "-p", "IDX", "-s", und, "-tz", "UTC"],
                               cwd=DA.PW, env=dict(os.environ, PYNE_NO_LOGO="1"), capture_output=True, text=True)
            assert (D / f"{nm}.ohlcv").exists(), r.stdout + r.stderr
            csv.unlink()


def cmd_run():
    plan = S.plan()
    for fid, (stem, _, tf) in FILTERS.items():
        for sk in SETTINGS:
            script = RN.setting_script(stem, sk, plan[stem]["settings"].get(sk, {}))
            for und in NEW_UNDS:
                f = RN.RUNS / stem / f"{und}_{tf}_{sk}.json"
                if f.exists():
                    continue
                r = RN.pyne_run(script, und, tf, f"r227_{fid}_{sk}_{und}")
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(r))
                print(fid, sk, und, r["status"], (r.get("trades") or {}).get("n"), r.get("err", "")[-200:], flush=True)


if __name__ == "__main__":
    {"bars": cmd_bars, "run": cmd_run}[sys.argv[1]]()
