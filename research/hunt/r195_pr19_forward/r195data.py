"""R195 lake: the Drive lake's 2024-2026 index and option files with each 2026 file joined to its 20 Oct - 13 Nov 2026
fill parts (*_fill1020-1113, *_gap1113), first print of a minute kept, as R190's r190data.join does. BANKNIFTY's MONTH
2026 file is joined with the WEEK gap part too (its weekly options ended in 2024).

    python3 -I research/hunt/r195_pr19_forward/r195data.py      # raw -> ~/.cache/iraalgo/r186ext_nov/lake_joined

Raw copies live in ~/.cache/iraalgo/r186ext_nov/lake (rclone from gdrive:IraAlgo-data-lake, 29 Nov 2026); nothing raw
goes into git. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r190_best_hunt"))
from r190data import KEYS, _link, join  # noqa: E402

ROOT = Path(os.environ.get("R195_ROOT", "~/.cache/iraalgo/r186ext_nov")).expanduser()
RAW, LAKE = ROOT / "lake", ROOT / "lake_joined"
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")


def build(raw: Path = RAW, lake: Path = LAKE) -> list:
    lake.mkdir(parents=True, exist_ok=True)
    done = []
    for p in sorted(raw.glob("*_20??.parquet")):
        if p.name.endswith("_2026.parquet") and not p.name.startswith("index_1m_BANKEX"):
            continue
        _link(p, lake / p.name)
    for u in UNDS + ("INDIAVIX",):
        parts = [raw / f"index_1m_{u}_2026.parquet"] + sorted(raw.glob(f"index_1m_{u}_2026_*.parquet"))
        join(parts, KEYS["index"]).to_parquet(lake / f"index_1m_{u}_2026.parquet", index=False)
        done.append(f"index_1m_{u}_2026")
    for u in UNDS:
        gap = raw / f"opt_{u}_WEEK_2026_gap1113.parquet"
        for s in ("WEEK", "MONTH"):
            src = raw / f"opt_{u}_{s}_2026.parquet"
            parts = [src, gap] if (s == "WEEK" or u == "BANKNIFTY") and gap.exists() else [src]
            dst = lake / f"opt_{u}_{s}_2026.parquet"
            if dst.is_symlink():
                dst.unlink()
            join(parts, KEYS["opt"]).to_parquet(dst, index=False)
            done.append(dst.stem)
    d = pd.concat([pd.read_parquet(p) for p in sorted(raw.glob("index_daily*.parquet"))], ignore_index=True)
    d = d.drop_duplicates(["symbol", "date"], keep="first").sort_values(["symbol", "date"])
    d.to_parquet(lake / "index_daily.parquet", index=False)
    return done


if __name__ == "__main__":
    print(build())
