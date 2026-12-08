"""R224: R206's R52 dataset built by R206's own code, restricted to the July 2024 - 13 Nov 2026 era (R196's option tables),
because R224 only prices R52 from 20 Nov 2024 (PREREG.md). R206's 2021 - Jun 2024 eras (R199 seg_a / seg_b tables) are not
in this container. Nothing in R206 is edited: its settings module is patched in memory before `build` runs.

    python3 -I research/hunt/r224_stop10/r224_r52build.py     # -> ~/.cache/iraalgo/r206 (outside git)

Parity is checked downstream (R207's rows and R217's R52 nets). Plain-English notes, 6 Dec 2026.
"""
import sys
from datetime import date
from pathlib import Path

HUNT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HUNT / "r206_r52_enhance"))
import r206cfg as K  # noqa: E402

K.FIRST = date(2024, 7, 1)
K.ERA_DIRS = {"c": K.ERA_DIRS["c"]}
K.era_of = lambda d: "c"
import r206data as D  # noqa: E402

if __name__ == "__main__":
    D.cmd_build()
