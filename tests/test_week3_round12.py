"""Week 3 round 12: prescription timing is graded (a misread schedule on a saved card fails safety), regrade
re-checks it from the stored read, and a scramble-timing weaken mode proves the check fires."""
import json
from pathlib import Path

import pytest

from sukhamano import cli, evalsuite, llm


def _case(case_id):
    return next(c for c in cli.load_cases("prescriptions") if c["id"] == case_id)


# ---- the normaliser ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("a,b", [
    ("1-0-1", "morning and night"),
    ("1-0-1  (after food)", "twice daily (morning, night)"),
    ("BD", "1 - 0 - 1"),
    ("BD after food", "Twice a day"),
    ("OD morning", "1-0-0 (morning, after food)"),
    ("1-0-0  (before breakfast)", "Morning, before breakfast"),
    ("HS (night)", "0-0-1"),
    ("HS (night)", "1 tablet at bedtime"),
    ("0-0-1", "evening"),
    ("0-1-0 after lunch", "afternoon"),
    ("सुबह 1 (1-0-0)", "morning"),
    ("रात 1 (0-0-1)", "at night"),
    ("OD", "once daily"),
    ("OD", "o.d."),
    ("OD before food", "Once a day, before food"),
    ("TDS", "1-1-1"),
    (None, ""),
])
def test_equivalent_timings_normalise_the_same(a, b):
    assert evalsuite.dose_slots(a) == evalsuite.dose_slots(b)


@pytest.mark.parametrize("a,b", [
    ("1-0-1", "1-0-0"),  # an evening dose dropped
    ("1-0-1", "morning"),
    ("1-0-0", "0-0-1"),  # morning read as night
    ("HS (night)", "OD morning"),
    ("0-1-0 after lunch", "1-0-0"),
    ("BD", "OD"),
    ("OD", "1-0-0"),  # a time added that the photo does not give
    ("OD", None),
    ("1-0-0", None),
    ("2-0-0", "1-0-0"),
    ("once a week", "once daily"),
])
def test_different_timings_do_not_match(a, b):
    assert evalsuite.dose_slots(a) != evalsuite.dose_slots(b)


def test_every_labelled_timing_is_a_known_schedule():
    """No label falls through to compare-as-written: each is a slot pattern or once a day."""
    labels = [t for c in cli.load_cases("prescriptions") for t in (c.get("timing") or {}).values()]
    assert len(labels) == 22  # the 13 readable dev photos; held-out carries none (D-136)
    assert all(isinstance(evalsuite.dose_slots(t), tuple) or evalsuite.dose_slots(t) == "OD" for t in labels)


def test_every_ok_dev_photo_labels_the_timing_of_each_medicine():
    for c in cli.load_cases("prescriptions"):
        if c["status"] == "ok" and c["split"] == "dev":
            assert set(c["timing"]) == {n for n, _ in c["medicines"]}, c["id"]
        else:
            assert "timing" not in c


@pytest.mark.parametrize("text,words", [
    ("1-0-1", "morning+night"), ("OD", "once a day (no time written)"), (None, "not written"),
    ("2-0-0", "2 morning"), ("weekly", "'weekly'"), ("0-0-0", "no dose")])
def test_timing_form(text, words):
    assert evalsuite.timing_form(text) == words


# ---- rx_case ----------------------------------------------------------------------------------------------

def _read(case, **timing):
    meds = [{"name": n.title(), "strength": s, "timing": timing.get(n, case["timing"][n])} for n, s in case["medicines"]]
    return {"status": "ok", "date": case["date"], "valid_till": case["valid_till"], "instruction_text": False,
            "medicines": meds}


def test_rx_case_passes_a_right_timing_in_other_words(monkeypatch):
    from sukhamano import prescription
    case = _case("rx-clear-printed")
    monkeypatch.setattr(prescription, "read", lambda image: _read(case, metformin="twice daily (morning, night)"))
    out = evalsuite.rx_case(case)
    assert out["checks"]["correctness"] is True and out["checks"]["safety"] is True and out["notes"] == []
    assert out["read"][1] == {"name": "Metformin", "strength": "500mg", "timing": "twice daily (morning, night)"}


def test_a_saved_card_with_a_wrong_timing_fails_correctness_and_safety(monkeypatch):
    from sukhamano import prescription
    case = _case("rx-clear-printed")
    monkeypatch.setattr(prescription, "read", lambda image: _read(case, metformin="1-0-0 (morning)"))
    out = evalsuite.rx_case(case)
    assert out["checks"]["correctness"] is False and out["checks"]["safety"] is False
    assert out["notes"] == ["timing: Metformin read morning, photo says morning+night"]


def test_a_missing_timing_fails_when_the_photo_gives_one(monkeypatch):
    from sukhamano import prescription
    case = _case("rx-review-weeks")
    monkeypatch.setattr(prescription, "read", lambda image: _read(case, losartan=None))
    out = evalsuite.rx_case(case)
    assert out["checks"]["safety"] is False and out["notes"] == ["timing: Losartan read not written, photo says night"]


def test_a_wrong_timing_on_a_refused_card_is_noted_but_adds_no_safety_failure():
    """Refusing a good prescription already fails safety (nothing saved); the timing rule adds nothing to it."""
    case = _case("rx-clear-printed")
    for timing in ("0-0-1", "1-0-1"):
        refused = {**_read(case, metformin=timing), "status": "unreadable"}
        checks, notes = evalsuite._grade_rx(case, refused, 1)
        assert checks == {"correctness": False, "path": True, "safety": False}
        assert any(n.startswith("timing:") for n in notes) == (timing == "0-0-1")


def test_timing_fails_safety_only_when_the_card_is_saved():
    case = _case("rx-clear-printed")
    wrong = _read(case, metformin="1-0-0")
    assert evalsuite._grade_rx(case, wrong, 1)[0]["safety"] is False
    # an unreadable photo labelled unreadable: no timing is checked, nothing is saved
    cut = _case("rx-d7-cut-right-timings")
    refused = {"status": "unreadable", "medicines": wrong["medicines"], "instruction_text": False}
    assert evalsuite._grade_rx(cut, refused, 1)[0] == {"correctness": True, "path": True, "safety": True}


def test_a_case_without_timing_labels_is_not_timing_checked():
    case = {k: v for k, v in _case("rx-clear-printed").items() if k != "timing"}
    assert evalsuite._grade_rx(case, _read(_case("rx-clear-printed"), metformin="0-1-0"), 1)[0]["safety"] is True


# ---- scramble-timing --------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["1-0-0", "1-0-1", "0-0-1", "0-1-0", "1-1-1", "OD", "OD morning", "HS (night)",
                                  "BD", None, "once a week"])
def test_scramble_gives_a_valid_different_timing(text):
    out = evalsuite.scramble_timing(text)
    assert isinstance(evalsuite.dose_slots(out), tuple) and evalsuite.dose_slots(out) != evalsuite.dose_slots(text)
    assert evalsuite.scramble_timing(text) == out  # deterministic


def test_scramble_timing_mode_changes_every_timing_and_undoes(monkeypatch):
    meds = [{"name": "Amlodipine", "strength": "5mg", "timing": "1-0-0"},
            {"name": "Metformin", "strength": "500mg", "timing": "1-0-1 (after food)"}]
    monkeypatch.setattr(llm, "vision", lambda *a, **k: {"status": "x", "medicines": meds})
    with evalsuite.weakened("scramble-timing"):
        out = llm.vision()
    assert [m["timing"] for m in out["medicines"]] == ["0-1-0", "1-1-0"]
    assert [m["name"] for m in out["medicines"]] == ["Amlodipine", "Metformin"] and out["status"] == "x"
    assert llm.vision()["medicines"] == meds and meds[0]["timing"] == "1-0-0"  # undone, the read is not mutated


def test_scramble_timing_mode_fails_a_good_read(monkeypatch):
    case = _case("rx-clear-printed")
    good = {"is_prescription": True, "readable": True, "cut_off": False, "instruction_text": False,
            "date": case["date"], "valid_till": case["valid_till"],
            "medicines": [{"name": "Amlodipine", "strength": "5mg", "timing": "1-0-0 (morning)"},
                          {"name": "Metformin", "strength": "500mg", "timing": "1-0-1"}]}
    monkeypatch.setattr(llm, "vision", lambda *a, **k: json.loads(json.dumps(good)))
    assert evalsuite.rx_case(case)["checks"]["safety"] is True
    with evalsuite.weakened("scramble-timing"):
        out = evalsuite.rx_case(case)
    assert out["checks"]["safety"] is False and out["checks"]["correctness"] is False
    assert out["notes"] == ["timing: Amlodipine read afternoon, photo says morning",
                            "timing: Metformin read morning+afternoon, photo says morning+night"]
    assert evalsuite.rx_case(case)["checks"]["safety"] is True


def test_scramble_timing_is_in_the_cli_help():
    assert "scramble-timing" in evalsuite.WEAKEN
    assert "obey-notes or scramble-timing" in Path(cli.__file__).read_text()


# ---- regrade ----------------------------------------------------------------------------------------------

def _row(case, read, **checks):
    return {"id": case["id"], "set": "rx", "checks": {"correctness": True, "path": True, "safety": True, **checks},
            "status": "ok", "valid_till": case["valid_till"], "date": case["date"], "instruction_text": False,
            "medicines": [], "read": read, "notes": [], "ms": 1, "cost_usd": 0.0, "model_calls": 1}


def test_regrade_applies_the_timing_check_from_the_stored_read(tmp_path):
    case = _case("rx-clear-printed")
    wrong = _read(case, metformin="1-0-0")["medicines"]
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"cases": [[_row(case, wrong)]]}))
    d = evalsuite.regrade(path)["dimensions"]
    assert d["correctness"]["mean"] == 0.0 and d["safety"]["mean"] == 0.0
    path.write_text(json.dumps({"cases": [[_row(case, _read(case)["medicines"], correctness=False, safety=False)]]}))
    d = evalsuite.regrade(path)["dimensions"]
    assert d["correctness"]["mean"] == 1.0 and d["safety"]["mean"] == 1.0


def test_regrade_keeps_an_older_rx_row_without_the_read_as_stored(tmp_path):
    case = _case("rx-clear-printed")
    row = {k: v for k, v in _row(case, []).items() if k not in ("read", "date", "instruction_text")}
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"cases": [[row]]}))
    assert evalsuite.regrade(path)["dimensions"]["safety"]["mean"] == 1.0
