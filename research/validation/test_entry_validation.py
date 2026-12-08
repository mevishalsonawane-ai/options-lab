import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
import validate as V  # noqa: E402

TESTS = {k: "pass: x" for k in V.VALIDATION_TESTS}


def e(date="2026-12-02", verdict="rejected", validation=None):
    d = dict(date=date, verdict=verdict)
    if validation is not None:
        d["validation"] = validation
    return d


def test_new_run_entry_needs_validation():
    assert V.check_validation("x", e()) and "validation missing" in V.check_validation("x", e())[0]
    assert V.check_validation("x", e(validation=TESTS)) == []


def test_old_and_unrun_entries_exempt():
    assert V.check_validation("x", e(date="2026-11-30")) == []
    assert V.check_validation("x", dict(e(), id="app-lab-orb-gap")) == []
    assert V.check_validation("x", e(verdict="proposed")) == []


def test_each_test_and_wording():
    v = dict(TESTS)
    v.pop("monte_carlo")
    assert any("monte_carlo missing" in m for m in V.check_validation("x", e(validation=v)))
    assert V.check_validation("x", e(validation=dict(TESTS, costs="ok"))) != []
    assert V.check_validation("x", e(validation=dict(TESTS, costs="n/a: no trades"))) == []


def test_malformed_validation_refused_not_crash():
    # 8 Dec review: a list or plain text under validation: is reported, never an AttributeError
    assert "must be a mapping" in V.check_validation("x", e(validation=["pass: x"]))[0]
    assert "must be a mapping" in V.check_validation("x", e(validation="pass"))[0]
