"""Tests for the agent tools (docs/DESIGN.md §7). Offline: geometry only, no LLM."""
import json

import pytest

from luna import tools
from luna.tools import (MAX_OPTIONS, TOOL_SCHEMAS, Session, call, inspect_clash, list_clashes, schemas,
                        submit_options, try_fix)

FIX = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]  # verified on S01: duct drops under the beam
TOO_LOW = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -500}]  # resolves the clash but leaves the void


def option(edits=FIX, title="Drop the duct 400 mm", why="Passes under the beam inside the void."):
    return {"title": title, "edits": edits, "why": why}


@pytest.fixture
def session():
    return Session.for_scene("S01")


def _is_error(r):
    return isinstance(r, dict) and isinstance(r.get("error"), str) and r["error"]


# ---------------------------------------------------------------- call() never raises

def test_call_unknown_tool(session):
    r = call(session, "apply_fix", {})
    assert _is_error(r)
    assert "unknown tool" in r["error"]


def test_call_args_as_json_string(session):
    r = call(session, "inspect_clash", json.dumps({"clash_id": "C1"}))
    assert "error" not in r
    assert r["clash"]["id"] == "C1"


def test_call_empty_string_args_means_no_args(session):
    r = call(session, "list_clashes", "")
    assert "error" not in r
    assert [c["id"] for c in r["clashes"]] == ["C1"]


@pytest.mark.parametrize("args", ["{not json", "{'clash_id': 'C1'}", "[1, 2"])
def test_call_invalid_json_args(session, args):
    assert _is_error(call(session, "inspect_clash", args))


@pytest.mark.parametrize("args", [None, [], ["C1"], 42, "[]", "null", '"C1"', "7"])
def test_call_non_dict_args(session, args):
    r = call(session, "inspect_clash", args)
    assert _is_error(r)
    assert "JSON object" in r["error"]


@pytest.mark.parametrize("name,args", [
    ("inspect_clash", {}),
    ("try_fix", {"clash_id": "C1"}),
    ("try_fix", {"edits": FIX}),
    ("submit_options", {"verdict": "fixed"}),
    ("submit_options", {"message": "hello"}),
])
def test_call_missing_required_args(session, name, args):
    r = call(session, name, args)
    assert _is_error(r)
    assert name in r["error"]
    assert session.submission is None


def test_call_unexpected_arg(session):
    assert _is_error(call(session, "list_clashes", {"clash_id": "C1"}))


def test_call_edits_as_garbage_string(session):
    r = call(session, "try_fix", {"clash_id": "C1", "edits": "move the duct down please"})
    assert _is_error(r)


def test_call_edits_as_json_string(session):
    r = call(session, "try_fix", {"clash_id": "C1", "edits": json.dumps(FIX)})
    assert "error" not in r
    assert r["ok"] is True


def test_call_edits_as_single_dict(session):
    r = call(session, "try_fix", {"clash_id": "C1", "edits": FIX[0]})
    assert "error" not in r
    assert r["ok"] is True


@pytest.mark.parametrize("edits", [42, None, [], [1, "x", None], [{"op": "teleport"}], {"nonsense": True},
                                   [{"op": "move", "element": ["D1"], "dz": -400}],
                                   [{"op": "move", "element": "D1", "dz": "down"}],
                                   [{"op": "move", "element": "D1", "dz": 1.5}],
                                   [{"op": "resize", "element": "D1", "width": 0, "height": 300}]])
def test_call_edits_wrong_types(session, edits):
    r = call(session, "try_fix", {"clash_id": "C1", "edits": edits})
    assert isinstance(r, dict)
    assert _is_error(r) or (r["ok"] is False and r["violations"])
    json.dumps(r)


@pytest.mark.parametrize("name,args", [
    ("inspect_clash", {"clash_id": "C99"}),
    ("inspect_clash", {"clash_id": ""}),
    ("inspect_clash", {"clash_id": 1}),
    ("try_fix", {"clash_id": "C99", "edits": FIX}),
    ("submit_options", {"verdict": "fixed", "message": "done", "clash_id": "C99", "options": [option()]}),
    ("submit_options", {"verdict": "no_verified_fix", "message": "nothing works", "clash_id": "C99"}),
])
def test_call_unknown_clash_id(session, name, args):
    r = call(session, name, args)
    assert _is_error(r)
    assert "C99" in r["error"] or "clash" in r["error"]
    assert session.tries == []
    assert session.submission is None


def test_call_results_are_json_serialisable(session):
    for name, args in [("list_clashes", {}), ("inspect_clash", {"clash_id": "C1"}),
                       ("try_fix", {"clash_id": "C1", "edits": TOO_LOW}),
                       ("submit_options", {"verdict": "fixed", "message": "ok", "clash_id": "C1",
                                           "options": [option()]})]:
        json.dumps(call(session, name, args))


# ---------------------------------------------------------------- list_clashes

def test_list_clashes_s01(session):
    r = list_clashes(session)
    assert r["scene"] == "S01"
    assert len(r["clashes"]) == 1
    c = r["clashes"][0]
    assert c["id"] == "C1"
    assert {c["a"], c["b"]} == {"B1", "D1"}
    names = {c["a"]: c["a_name"], c["b"]: c["b_name"]}
    assert names["B1"] == "Steel beam GL-B (UB 457)"
    assert names["D1"] == "Supply air duct 600x400"
    assert c["kind"] == "hard"
    assert c["required_mm"] == 25


# ---------------------------------------------------------------- inspect_clash

def test_inspect_clash_s01(session):
    r = inspect_clash(session, "C1")
    assert r["clash"]["id"] == "C1"
    assert set(r["elements"]) == {"B1", "D1"}
    assert r["elements"]["B1"]["system"] == "structure"
    assert r["elements"]["D1"]["can_resize"] is True
    assert r["void"] == {"bottom": 2700, "top": 3600}
    assert r["required_clearance_mm"] == 25
    assert isinstance(r["neighbours"], list)
    assert r["neighbours"] == []  # S01 holds only the beam and the duct
    assert r["hints"]
    assert any("structure" in h and "never move" in h for h in r["hints"])
    assert any("D1" in h and "400 mm of void below" in h for h in r["hints"])
    assert set(r["edit_format"]) == {"move", "resize", "opening"}
    assert r["edit_format"]["move"]["op"] == "move"


# ---------------------------------------------------------------- try_fix

def test_try_fix_verified(session):
    r = try_fix(session, "C1", FIX)
    assert r["ok"] is True
    assert r["target_resolved"] is True
    assert r["violations"] == []
    assert r["new_clashes"] == []
    assert r["summary"].startswith("Verified")


def test_try_fix_outside_void_not_verified(session):
    r = try_fix(session, "C1", TOO_LOW)
    assert r["ok"] is False
    assert "outside_ceiling_void" in [v["code"] for v in r["violations"]]
    assert r["summary"].startswith("Not verified")


def test_try_fix_does_not_change_scene(session):
    before = session.scene.elements["D1"].box.to_dict()
    try_fix(session, "C1", FIX)
    assert session.scene.elements["D1"].box.to_dict() == before


def test_try_fix_records_tries(session):
    assert session.tries == []
    try_fix(session, "C1", FIX)
    try_fix(session, "C1", TOO_LOW)
    assert len(session.tries) == 2
    assert session.tries[0] == {"clash_id": "C1", "edits": FIX, "ok": True}
    assert session.tries[1]["ok"] is False
    assert session.tries[1]["edits"] == TOO_LOW


def test_try_fix_structure_cannot_move(session):
    r = try_fix(session, "C1", [{"op": "move", "element": "B1", "dz": 500}])
    assert r["ok"] is False
    assert "structure_cannot_move" in [v["code"] for v in r["violations"]]


# ---------------------------------------------------------------- submit_options

def test_submit_rejects_unverified_option(session):
    r = submit_options(session, "fixed", "Drop the duct.", "C1", [option(TOO_LOW)])
    assert _is_error(r)
    assert "rejected" in r["error"]
    assert session.submission is None
    assert session.done is False


def test_submit_rejects_mixed_options(session):
    r = submit_options(session, "fixed", "Two ways.", "C1", [option(), option(TOO_LOW, title="Too low")])
    assert _is_error(r)
    assert "option 2" in r["error"]
    assert session.submission is None


@pytest.mark.parametrize("options", [None, []])
def test_submit_fixed_needs_options(session, options):
    r = submit_options(session, "fixed", "Fixed.", "C1", options)
    assert _is_error(r)
    assert session.submission is None


def test_submit_rejects_more_than_max_options(session):
    opts = [option(title=f"Option {i}") for i in range(MAX_OPTIONS + 1)]
    r = submit_options(session, "fixed", "Many ways.", "C1", opts)
    assert _is_error(r)
    assert str(MAX_OPTIONS) in r["error"]
    assert session.submission is None


def test_submit_accepts_max_options(session):
    opts = [option(title=f"Option {i}") for i in range(MAX_OPTIONS)]
    r = submit_options(session, "fixed", "Three ways.", "C1", opts)
    assert r["accepted"] is True
    assert r["options"] == MAX_OPTIONS


@pytest.mark.parametrize("verdict", ["maybe", "", None, "FIXED", ["fixed"]])
def test_submit_rejects_bad_verdict(session, verdict):
    r = submit_options(session, verdict, "Fixed.", "C1", [option()])
    assert _is_error(r)
    assert "verdict" in r["error"]
    assert session.submission is None


@pytest.mark.parametrize("message", ["", "   \n", None, 42])
def test_submit_rejects_empty_message(session, message):
    r = submit_options(session, "fixed", message, "C1", [option()])
    assert _is_error(r)
    assert "message" in r["error"]
    assert session.submission is None


@pytest.mark.parametrize("verdict", ["no_verified_fix", "needs_clarification"])
def test_submit_rejects_options_with_non_fixed_verdict(session, verdict):
    r = submit_options(session, verdict, "No fix.", "C1", [option()])
    assert _is_error(r)
    assert "must not include options" in r["error"]
    assert session.submission is None


def test_submit_rejects_option_without_edits(session):
    r = submit_options(session, "fixed", "Fixed.", "C1", [{"title": "Nothing", "why": "no edits"}])
    assert _is_error(r)
    assert "missing edits" in r["error"]
    assert session.submission is None


def test_submit_accepts_verified_option(session):
    r = submit_options(session, "fixed", "  Drop the duct 400 mm under the beam.  ", "C1", [option()])
    assert r["accepted"] is True
    assert r["verdict"] == "fixed"
    assert r["options"] == 1
    assert session.done is True
    sub = session.submission
    assert sub["verdict"] == "fixed"
    assert sub["clash_id"] == "C1"
    assert sub["message"] == "Drop the duct 400 mm under the beam."
    assert len(sub["options"]) == 1
    assert all(o["verified"] is True for o in sub["options"])
    assert sub["options"][0]["edits"] == FIX
    assert sub["options"][0]["title"] == "Drop the duct 400 mm"
    json.dumps(sub)


def test_submit_options_as_json_string(session):
    r = submit_options(session, "fixed", "Fixed.", "C1", json.dumps([option()]))
    assert r["accepted"] is True
    assert session.submission["options"][0]["verified"] is True


def test_submit_twice_is_an_error(session):
    assert submit_options(session, "fixed", "Fixed.", "C1", [option()])["accepted"] is True
    first = dict(session.submission)
    r = submit_options(session, "no_verified_fix", "Changed my mind.", "C1")
    assert _is_error(r)
    assert "already submitted" in r["error"]
    assert session.submission == first


def test_submit_needs_clarification_without_clash_id(session):
    r = submit_options(session, "needs_clarification", "Which level is this on?")
    assert r["accepted"] is True
    assert r["options"] == 0
    assert session.done is True
    assert session.submission["verdict"] == "needs_clarification"
    assert session.submission["clash_id"] is None
    assert session.submission["options"] == []


def test_submit_no_verified_fix(session):
    r = submit_options(session, "no_verified_fix", "Nothing fits in the void.", "C1")
    assert r["accepted"] is True
    assert session.submission["clash_id"] == "C1"
    assert session.submission["options"] == []


def test_submit_via_call(session):
    r = call(session, "submit_options", json.dumps({"verdict": "fixed", "message": "Fixed.", "clash_id": "C1",
                                                    "options": [option()]}))
    assert r["accepted"] is True
    assert session.done is True


# ---------------------------------------------------------------- known defects

@pytest.mark.parametrize("edits", [FIX[0], json.dumps(FIX)])
def test_submit_accepts_option_edits_in_forms_try_fix_accepts(session, edits):
    assert try_fix(session, "C1", edits)["ok"] is True
    r = submit_options(session, "fixed", "Fixed.", "C1", [option(edits)])
    assert r.get("accepted") is True


def test_submit_options_non_list_does_not_raise(session):
    r = submit_options(session, "fixed", "Fixed.", "C1", options=5)
    assert _is_error(r)


def test_call_catches_non_list_options(session):
    r = call(session, "submit_options", {"verdict": "fixed", "message": "Fixed.", "clash_id": "C1", "options": 5})
    assert _is_error(r)
    assert session.submission is None


# ---------------------------------------------------------------- schemas

def test_tool_schemas_shape():
    assert len(TOOL_SCHEMAS) == 4
    names = []
    for s in TOOL_SCHEMAS:
        assert s["type"] == "function"
        fn = s["function"]
        assert isinstance(fn["name"], str) and fn["name"]
        assert isinstance(fn["description"], str) and fn["description"]
        assert fn["parameters"]["type"] == "object"
        assert isinstance(fn["parameters"]["properties"], dict)
        names.append(fn["name"])
    assert names == list(tools.TOOLS)
    json.dumps(TOOL_SCHEMAS)


def test_tool_schemas_required_args_match_signatures():
    req = {s["function"]["name"]: s["function"]["parameters"].get("required", []) for s in TOOL_SCHEMAS}
    assert req["list_clashes"] == []
    assert req["inspect_clash"] == ["clash_id"]
    assert set(req["try_fix"]) == {"clash_id", "edits"}
    assert set(req["submit_options"]) == {"verdict", "message"}


def test_schemas_filter():
    only = schemas(["try_fix"])
    assert len(only) == 1
    assert only[0]["function"]["name"] == "try_fix"
    assert schemas() == TOOL_SCHEMAS
    assert [s["function"]["name"] for s in schemas(["submit_options", "list_clashes"])] == ["list_clashes",
                                                                                           "submit_options"]
    assert schemas(["nope"]) == []
