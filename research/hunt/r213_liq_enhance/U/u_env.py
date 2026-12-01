"""R213 family U environment (PREREG_U.md): R211 U's day stores (unseen 2 Aug 2021 - 19 Nov 2024; parity 20 Nov 2024 -
31 Mar 2025) linked read-only into this family's cache, and the one way every U script imports R186's app path on them.

    python3 research/hunt/r213_liq_enhance/U/u_env.py link     # symlinks -> ~/.cache/iraalgo/r213/U/cache_<window>

No outcome is computed here. Everything is R51's / R186's code imported; only module settings (dates, folders) change.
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
UC = CACHE / "r213" / "U"
R211U = CACHE / "r211" / "U"
LAKE = R211U / "lake"                      # R211 U's lake of links (read only)
UNDS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "SENSEX")
LIQ_UNDS = ("BANKNIFTY", "FINNIFTY", "MIDCPNIFTY")
# (WARM_START, START, END, trade window lo, hi): R211 U's store settings; Liquidity needs no picker warm-up
WINDOWS = {"unseen": (date(2021, 8, 2), date(2021, 8, 2), date(2024, 11, 19), date(2021, 8, 2), date(2024, 11, 19)),
           "parity": (date(2024, 9, 1), date(2024, 11, 20), date(2025, 3, 31), date(2024, 11, 20), date(2025, 3, 31))}
SEEN_FROM = date(2024, 11, 20)             # the strike-gap fallback acts only before this day


def cmd_link():
    for w in WINDOWS:
        src = R211U / f"cache_{w}" / "r51" / "clean_post"
        dst = UC / f"cache_{w}" / "r51" / "clean_post"
        dst.mkdir(parents=True, exist_ok=True)
        for p in src.iterdir():
            q = dst / p.name
            if q.is_symlink() or q.exists():
                q.unlink()
            q.symlink_to(p)
        print(w, sorted(p.name for p in dst.iterdir()))


def setup(window: str):
    """Environment and module settings for one window, BEFORE R186's modules are used. Returns (lo, hi)."""
    warm, start, end, lo, hi = WINDOWS[window]
    os.environ.update(IRAALGO_LAKE=str(LAKE), IRAALGO_CACHE=str(UC / f"cache_{window}"), R51_CLEAN="1", R176_POST="1")
    for p in (HUNT / "r186_fixed_profit", HUNT / "r195_pr19_forward", HUNT / "r202_calendar"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    import r186study  # noqa: F401
    import r101cfg
    import r106cfg
    import r51cfg
    r106cfg.POST_END = end
    r51cfg.WARM_START, r51cfg.START, r51cfg.END = warm, start, end
    r101cfg.START = min(r101cfg.START, start)
    return lo, hi


if __name__ == "__main__":
    if sys.argv[1:2] == ["link"]:
        cmd_link()
    else:
        sys.exit(__doc__)
