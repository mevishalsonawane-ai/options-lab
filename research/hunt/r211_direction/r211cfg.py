"""R211 settings (PREREG.md): one more deep look at intraday direction. Plain-English notes, 1 Dec 2026.

    lake      ~/.cache/iraalgo/lake (a copy of gdrive:IraAlgo-data-lake; never committed)
    ext       ~/.cache/iraalgo/r211/ext (Yahoo hourly bars, NSE participant / bhavcopy files fetched 1 Dec 2026)
    out       ~/.cache/iraalgo/r211 (layers L1 - L4, predictions; uploaded to gdrive:IraAlgo-data-lake/derived/r211)
    models    research/hunt/r211_direction/models (small) and gdrive:IraAlgo-data-lake/brain_models/r211
    results   research/hunt/r211_direction/results (small JSON / markdown only)
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HOME = Path.home() / ".cache" / "iraalgo"
LAKE = HOME / "lake"
EXT = HOME / "r211" / "ext"
OUT = HOME / "r211"
RESULTS = HERE / "results"
MODELS = HERE / "models"
HOLDOUT_FLAG = RESULTS / "HOLDOUT_READ"
DRIVE_DERIVED = "gdrive:IraAlgo-data-lake/derived/r211"
DRIVE_MODELS = "gdrive:IraAlgo-data-lake/brain_models/r211"

TARGETS = ("NIFTY", "BANKNIFTY", "SENSEX")
OTHERS = ("FINNIFTY", "MIDCPNIFTY", "BANKEX")
ALL_IDX = TARGETS + OTHERS
VIX = "INDIAVIX"

FIRST_DAY, LAST_DAY = date(2021, 10, 1), date(2026, 11, 13)
MIN_SESSION_MINUTES = 300          # a session with fewer index minutes (e.g. a Sunday muhurat hour) is not a trading day
TRAIN_FROM = date(2022, 1, 3)
DESIGN_END = date(2026, 3, 31)
HOLD_A = (date(2026, 4, 1), date(2026, 10, 5))
HOLD_B = (date(2026, 10, 6), date(2026, 11, 13))
QUARTERS = tuple(date(y, m, 1) for y in (2023, 2024, 2025, 2026) for m in (1, 4, 7, 10))[:13]   # 2023Q1 .. 2026Q1
HALF_REFITS = tuple(date(y, m, 1) for y in (2023, 2024, 2025, 2026) for m in (1, 7))[:7]        # 2023-01 .. 2026-01

N = 375                            # 09:15 .. 15:29
DECISION = tuple(range(5, 356, 5)) # 09:20 .. 15:10
HZ = 30                            # primary label: 30 minutes
HZ2 = 15                           # secondary label
SEQ_LEN = 120
CAP = 355                          # money test: out by 15:10
CAP_EXPIRY = 350                   # on the index's expiry day: 15:05
FILL_SLACK = 2
EXIT_SLACK = 10

OFFS = 10                          # ATM-10 .. ATM+10 kept
PCR_OFFS = 5
SKEW_OFF = 2

BANKS = ("HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK", "INDUSINDBK", "BANKBARODA", "PNB", "CANBK", "AUBANK",
         "FEDERALBNK", "IDFCFIRSTB", "UNIONBANK", "YESBANK")
NON_NIFTY_BANKS = ("BANKBARODA", "PNB", "CANBK", "AUBANK", "FEDERALBNK", "IDFCFIRSTB", "UNIONBANK", "YESBANK")
WEIGHT_DAYS = 20
TOP_STOCKS = 5

YF = ("ES=F", "NQ=F", "^N225", "^HSI", "INR=X", "BZ=F", "DX-Y.NYB")
YF_KNOWN_AFTER_MIN = 62            # a 1-hour bar is known 60 + 2 minutes after its start

LOTS = {
    "NIFTY": [("2000-01-01", 75), ("2021-07-23", 50), ("2024-04-26", 25), ("2024-11-28", 75), ("2025-12-31", 65)],
    "BANKNIFTY": [("2000-01-01", 25), ("2023-07-21", 15), ("2024-11-28", 30), ("2025-06-27", 35), ("2025-12-31", 30)],
    "SENSEX": [("2000-01-01", 10), ("2024-11-28", 20)],
}

# ------------------------------------------------------------------------------------------------ models (PREREG 5)
LOG_C = 1.0
CLIP_Q = (0.005, 0.995)
GBM = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0,
           early_stopping=False, random_state=211)
DEEP = dict(hidden=(512, 512, 256, 256, 128, 64), dropout=0.25, lr=1e-3, wd=1e-4, batch=1024, epochs=30, patience=4,
            val_frac=0.15, seeds=(211, 212, 213))
SEQ = dict(conv=((32, 5, 1), (64, 5, 2), (64, 5, 4)), pool=4, gru=64, tab=(256, 128), head=(128, 64), dropout=0.25)
MODELS_ALL = ("M1-LOG-B", "M2-LOG", "M3-GBM", "M4-DEEP", "M5-SEQ")
CANDIDATES = ("M2-LOG", "M3-GBM", "M4-DEEP", "M5-SEQ")
ABLATION = (("B",), ("B", "C"), ("B", "D"), ("B", "M"), ("B", "N"), ("B", "C", "D", "M", "N"))

# ------------------------------------------------------------------------------------------------ tests (PREREG 6 - 8)
X_GRID = (0.02, 0.05, 0.10, 0.20)
TOP = 0.20
AUC_MIN = 0.530
TOP_ACC = 0.55
TOP_ACC_B = 0.53
TOP_QUARTERS = 9
MONEY_QUARTERS = 8
MIN_TRADES = 40
RULE_ACC = 0.53
H_TOP = 0.20
BOOT = 2000
TWINS = 2000
SEED = 211
GATE_P, GATE_Q = 0.05, 0.10
N_PRIOR = 4922
TESTS = ("T1-LOG", "T1-GBM", "T1-DEEP", "T1-SEQ", "T2-MONEY", "T3-H1a", "T3-H1b", "T3-H2", "T3-H3", "T3-H4", "T3-H5",
         "T3-H6a", "T3-H6b")
M_TOTAL = N_PRIOR + len(TESTS)     # 4,935
RULES = ("H1a", "H1b", "H2", "H3", "H4", "H5", "H6a", "H6b")


def lot(und: str, d: date) -> int:
    out = 0
    for s, n in LOTS[und]:
        if d >= date.fromisoformat(s):
            out = n
    return out


def period(d: date) -> str:
    if d < TRAIN_FROM:
        return "warm"
    if d <= DESIGN_END:
        return "design"
    if HOLD_A[0] <= d <= HOLD_A[1]:
        return "A"
    if HOLD_B[0] <= d <= HOLD_B[1]:
        return "B"
    return "out"
