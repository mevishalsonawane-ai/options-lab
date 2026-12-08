"""R211 X's checks (1 Dec 2026): the disaster-stop re-pricing and the app's sizing comparison hold their own parity, and the app's model
export is the refit L used. Reads only X's results and the cache's model export (run r211xfit.py, r211xstop.py and r211xsize.py first).

    python3 -m pytest research/hunt/r211_r72_enhance/X/test_r211x.py -q
"""
import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
MODEL = Path("~/.cache/iraalgo/r211/X/model.json").expanduser()


def _load(name):
    p = HERE / name
    if not p.exists():
        pytest.skip(f"{name} not written yet")
    return json.loads(p.read_text())


def test_no_stop_reproduces_w_exactly():
    r = _load("stop_results.json")
    assert r["parity"]["max_abs_k1"] < 1e-6 and r["parity"]["max_abs_k2"] < 1e-6
    p = r["rows"]["none"]["pooled"]
    assert (p["trades"], p["net"], p["lots_2"], p["lots_1"], p["max_dd"]) == (1298, 1358343, 1076, 222, 61014)


def test_a_wider_stop_never_helps_and_the_disaster_stop_changes_nothing():
    r = _load("stop_results.json")["rows"]
    nets = [r[k]["pooled"]["net"] for k in ("none", "disaster -80%", "-50%", "-30% (the app's safety stop)")]
    assert nets[0] == nets[1] and r["disaster -80%"]["pooled"]["trades_changed"] == 0
    assert nets[1] >= nets[2] >= nets[3]


def test_the_sizing_comparison_keeps_the_research_row_and_its_trades():
    r = _load("size_results.json")
    rows = r["rows"]
    res = rows["research (per-block fits)"]["pooled"]
    assert (res["trades"], res["net"]) == (1298, 1358343)
    for v in rows.values():
        assert v["pooled"]["trades"] == 1298, "sizing never changes which trades are taken"
    assert r["agreement"]["research (per-block fits)"] == {"T1": 1.0, "T2": 1.0, "T3": 1.0}
    assert r["agreement"]["T3 fit, all 51 inputs"]["T3"] == 1.0, "T3's own fit is the research's T3 sizing"
    assert len(r["app_missing"]) == 14


def test_the_model_export_is_l_s_t3_fit():
    if not MODEL.exists():
        pytest.skip("model.json not written yet")
    m = json.loads(MODEL.read_text())
    assert m["parity"]["max_abs"] < 1e-9 and m["cut"] == 0.41279848049750145
    assert len(m["features"]) == len(m["coef"]) == len(m["median"]) == len(m["mean"]) == len(m["scale"]) == 51
    assert m["cut_day"] == "2026-06-23", "trained only on rows before T3's cut-off (no look-ahead into T3)"
