"""R211 family U environment (PREREG_U.md): the lake of links and R51's day stores on the unseen years (2 Aug 2021 -
19 Nov 2024) and on R186's parity window, and the one way every U script imports R186's app path on them.

    python3 research/hunt/r211_r72_enhance/U/u_env.py lake            # links -> ~/.cache/iraalgo/r211/U/lake (no copies)
    python3 research/hunt/r211_r72_enhance/U/u_env.py build unseen    # R51 clean stores, 2 Aug 2021 - 19 Nov 2024
    python3 research/hunt/r211_r72_enhance/U/u_env.py build parity    # R186's window settings, 20 Nov 2024 - 31 Mar 2025

No outcome is computed here: only links and day stores (index minutes, held contracts, expiry flags). Everything is
R51's / R186's code imported; only module settings (dates, folders) are pointed at this family's cache.
Signal source: the index; only the option is bought. Plain-English notes, 1 Dec 2026.
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
HUNT = HERE.parents[1]
CACHE = Path("~/.cache/iraalgo").expanduser()
UC = CACHE / "r211" / "U"
LAKE = UC / "lake"
SRC = dict(old=CACHE / "r198_lake", bn=CACHE / "r199" / "liq" / "bn_lake", new=CACHE / "r186ext_nov" / "lake_joined")
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
# (WARM_START, START, END, trade window lo, hi)
WINDOWS = {"unseen": (date(2021, 8, 2), date(2021, 8, 2), date(2024, 11, 19), date(2021, 9, 1), date(2024, 11, 19)),
           "parity": (date(2024, 9, 1), date(2024, 11, 20), date(2025, 3, 31), date(2024, 11, 20), date(2025, 3, 31))}
SEEN_FROM = date(2024, 11, 20)          # the strike-gap fallback acts only before this day (PREREG_U)


def lake_plan() -> dict:
    """{link name: source path} for the lake of links (PREREG_U Data)."""
    plan = {}
    for u in UNDS + ("INDIAVIX",):
        for y in (2021, 2022, 2023):
            p = SRC["old"] / f"index_1m_{u}_{y}.parquet"
            if p.exists():
                plan[p.name] = p
        for y in (2024, 2025):
            p = SRC["new"] / f"index_1m_{u}_{y}.parquet"
            if p.exists():
                plan[p.name] = p
    for u in UNDS:
        for y in (2021, 2022, 2023):
            p = (SRC["bn"] if u == "BANKNIFTY" else SRC["old"]) / f"opt_{u}_WEEK_{y}.parquet"
            if p.exists():
                plan[p.name] = p
        for y in (2024, 2025):
            p = SRC["new"] / f"opt_{u}_WEEK_{y}.parquet"
            if p.exists():
                plan[p.name] = p
    plan["index_daily.parquet"] = SRC["new"] / "index_daily.parquet"
    return plan


def cmd_lake():
    LAKE.mkdir(parents=True, exist_ok=True)
    for name, src in lake_plan().items():
        dst = LAKE / name
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(src)
    print(sorted(p.name for p in LAKE.iterdir()))


def setup(window: str):
    """Environment and module settings for one window, BEFORE R186's modules are used. Returns (lo, hi)."""
    warm, start, end, lo, hi = WINDOWS[window]
    os.environ.update(IRAALGO_LAKE=str(LAKE), IRAALGO_CACHE=str(UC / f"cache_{window}"), R51_CLEAN="1", R176_POST="1")
    for p in (HUNT / "r186_fixed_profit", HUNT / "r195_pr19_forward", HUNT / "r202_calendar"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r186study  # noqa: F401  (puts R176 / R152 / R106 / R101 / R51 on the path; modules are loaded lazily)
    import r101cfg
    import r106cfg
    import r51cfg
    r106cfg.POST_END = end
    r51cfg.WARM_START, r51cfg.START, r51cfg.END = warm, start, end
    r101cfg.START = min(r101cfg.START, start)
    return lo, hi


def cmd_build(window: str):
    setup(window)
    import r106cfg
    import r51cfg
    r51cfg.END = r106cfg.POST_END
    r51cfg.OUT = r51cfg.OUT.parent / "clean_post"           # where R106's mods() reads them with R176_POST=1
    import r51data
    for u in (sys.argv[3:] or UNDS):
        print(r51data.build(u), flush=True)
        r51data._CACHE.clear()


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["lake"]:
        cmd_lake()
    elif a[:1] == ["build"] and a[1:2] and a[1] in WINDOWS:
        cmd_build(a[1])
    else:
        sys.exit(__doc__)
