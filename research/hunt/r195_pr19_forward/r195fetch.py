"""R195 gap fetcher: Dhan v2 1-minute index bars and rolling index options (WEEK, expiry code 1, ATM-10..+10) for
14 - 28 Nov 2026, the days after the Drive lake ends (13 Nov). It is r185fetch.py with another tag and its own raw cache,
so the 20 Oct - 13 Nov gap files are never touched.

    python -I research/hunt/r195_pr19_forward/r195fetch.py --und NIFTY            # fetch (resumable)
    python -I research/hunt/r195_pr19_forward/r195fetch.py --und NIFTY --build    # -> *_2026_gap1128.parquet in $R195_LAKE

Credentials come from the environment (dhan_client); nothing here prints or stores them. Plain-English notes, 29 Nov 2026.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "r185_absorption_year"))
import r185fetch as F  # noqa: E402

LO, HI = dt.date(2026, 11, 14), dt.date(2026, 11, 28)
TAG = "gap1128"
RAW = Path(os.path.expanduser("~/.cache/iraalgo/dhan_r195"))
LAKE = Path(os.environ.get("R195_LAKE", "~/.cache/iraalgo/r186ext_nov/lake")).expanduser()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--und", required=True, choices=sorted(F.UND))
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--manifest", default=None)
    a = ap.parse_args(argv)
    if a.build:
        old, F.TAG = F.TAG, TAG
        try:
            m = F.build(a.und, root=RAW, out=LAKE)
        finally:
            F.TAG = old                      # r185's own gap files keep their tag
        if a.manifest:
            Path(a.manifest).write_text(json.dumps(m, indent=1))
        print(json.dumps({k: v for k, v in m.items() if k not in ("per_day", "files")}, indent=1))
        return
    r = F.run(F.default_post(), a.und, LO, HI, a.threads, root=RAW)
    print(json.dumps({k: (v if k != "errors" else v[:10]) for k, v in r.items()}, indent=1, default=str))


if __name__ == "__main__":
    main()
