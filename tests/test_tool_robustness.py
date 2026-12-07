"""Tool robustness (Week 2): schema validation, suggestions, killed / slow tools, empty results, broken scenes.

Every case goes through `tools.call`, the dispatcher all runners use. Offline: geometry only, no LLM.
"""
import json
import logging
import time

import pytest

from luna import tools
from luna.scene import Box
from luna.tools import Session, call

FIX = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]  # verified on S01


@pytest.fixture
def session():
    return Session.for_scene("S01")


def err(r, code):
    """Assert r is a structured tool error with this code; the old string `error` must still be there."""
    assert r["ok"] is False, r
    assert r["code"] == code, r
    assert isinstance(r["error"], str) and r["error"]
    assert "Traceback" not in json.dumps(r)
    return r


def fix_args(edit):
    return {"clash_id": "C1", "edits": [edit]}


# ---------------------------------------------------------------- types

@pytest.mark.parametrize("edit,field", [
    ({"op": "move", "element": "D1", "dz": "up"}, "edits[0].dz"),
    ({"op": "move", "element": "D1", "dz": "-400"}, "edits[0].dz"),
    ({"op": "move", "element": "D1", "dz": 1.5}, "edits[0].dz"),
    ({"op": "move", "element": ["D1"], "dz": -400}, "edits[0].element"),
    ({"op": "resize", "element": "D1", "width": "wide", "height": 300}, "edits[0].width"),
])
def test_wrong_types(session, edit, field):
    r = err(call(session, "try_fix", fix_args(edit)), "bad_arguments")
    assert r["field"] == field
    assert field in r["error"]
    assert r["hint"]
    assert session.tries == []  # a rejected call is never recorded as a try


def test_wrong_type_message_is_actionable(session):
    r = call(session, "try_fix", fix_args({"op": "move", "element": "D1", "dz": "up"}))
    assert r["error"] == "edits[0].dz must be an integer, got 'up'"
    assert "whole number of mm" in r["hint"]


def test_clash_id_must_be_a_string(session):
    r = err(call(session, "inspect_clash", {"clash_id": 1}), "bad_arguments")
    assert r["field"] == "clash_id"


@pytest.mark.parametrize("value", [True, False])
def test_bool_is_not_an_integer(session, value):
    r = err(call(session, "try_fix", fix_args({"op": "move", "element": "D1", "dz": value})), "bad_arguments")
    assert r["field"] == "edits[0].dz"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numbers(session, value):
    r = err(call(session, "try_fix", fix_args({"op": "move", "element": "D1", "dz": value})), "bad_arguments")
    assert "finite" in r["error"]


def test_nan_inside_json_string(session):
    # json.loads accepts NaN, so it must be caught by the validator, not by geometry.
    r = call(session, "try_fix", '{"clash_id": "C1", "edits": [{"op": "move", "element": "D1", "dz": NaN}]}')
    err(r, "bad_arguments")


def test_whole_float_is_accepted_and_normalised(session):
    r = call(session, "try_fix", fix_args({"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400.0}))
    assert r["ok"] is True
    assert session.tries[0]["edits"] == FIX
    assert isinstance(session.tries[0]["edits"][0]["dz"], int)


# ---------------------------------------------------------------- required / extra keys

@pytest.mark.parametrize("name,args,missing", [
    ("inspect_clash", {}, "clash_id"),
    ("try_fix", {"clash_id": "C1"}, "edits"),
    ("submit_options", {"verdict": "fixed"}, "message"),
])
def test_missing_required(session, name, args, missing):
    r = err(call(session, name, args), "bad_arguments")
    assert r["field"] == missing
    assert name in r["error"] and missing in r["error"]


@pytest.mark.parametrize("edit,missing", [
    ({"op": "resize", "element": "D1", "width": 800}, "height"),
    ({"op": "opening", "host": "B1"}, "through"),
    ({"op": "move", "dz": -400}, "element"),
])
def test_missing_required_edit_key(session, edit, missing):
    r = err(call(session, "try_fix", fix_args(edit)), "bad_arguments")
    assert r["field"] == f"edits[0].{missing}"


def test_extra_top_level_key(session):
    r = err(call(session, "try_fix", {"clash_id": "C1", "edits": FIX, "force": True}), "bad_arguments")
    assert r["field"] == "force"
    assert "clash_id" in r["allowed"] and "edits" in r["allowed"]


def test_extra_key_gets_a_suggestion(session):
    r = err(call(session, "inspect_clash", {"clash": "C1"}), "bad_arguments")
    assert r["did_you_mean"] == "clash_id"


def test_extra_key_inside_an_edit(session):
    r = err(call(session, "try_fix", fix_args({"op": "move", "element": "D1", "dz": -400, "width": 800})),
            "bad_arguments")
    assert r["field"] == "edits[0].width"
    assert "resize" in r["error"]  # says which op the key belongs to


def test_null_optional_args_are_ignored(session):
    r = call(session, "submit_options", {"verdict": "needs_clarification", "message": "Which level?",
                                         "clash_id": None, "options": None})
    assert r["accepted"] is True


def test_extra_key_in_an_option(session):
    opt = {"title": "Drop", "edits": FIX, "why": "fits", "score": 9}
    r = err(call(session, "submit_options", {"verdict": "fixed", "message": "ok", "clash_id": "C1",
                                             "options": [opt]}), "bad_arguments")
    assert r["field"] == "options[0].score"
    assert session.submission is None


# ---------------------------------------------------------------- enums and ranges

def test_bad_verdict_with_suggestion(session):
    r = err(call(session, "submit_options", {"verdict": "FIXED", "message": "ok", "clash_id": "C1",
                                             "options": []}), "bad_arguments")
    assert r["did_you_mean"] == "fixed"
    assert set(r["allowed"]) == set(tools.VERDICTS)


@pytest.mark.parametrize("edit,field", [
    ({"op": "move", "element": "D1", "dz": -5000}, "edits[0].dz"),
    ({"op": "move", "element": "D1", "dy": 10 ** 12}, "edits[0].dy"),
    ({"op": "resize", "element": "D1", "width": 0, "height": 300}, "edits[0].width"),
    ({"op": "resize", "element": "D1", "width": 800, "height": 99_999}, "edits[0].height"),
])
def test_out_of_range(session, edit, field):
    r = err(call(session, "try_fix", fix_args(edit)), "bad_arguments")
    assert r["field"] == field
    assert "between" in r["error"]


def test_shift_limit_matches_schema(session):
    dz = tools._EDIT["properties"]["dz"]
    assert dz["maximum"] == tools.geometry.MAX_SHIFT_MM and dz["minimum"] == -tools.geometry.MAX_SHIFT_MM
    edge = {"op": "move", "element": "D1", "dz": -tools.geometry.MAX_SHIFT_MM}
    r = call(session, "try_fix", fix_args(edge))
    assert "error" not in r  # in range: the geometry answers (here: outside the void, so not ok)


def test_too_many_options(session):
    opt = {"title": "Drop", "edits": FIX, "why": "fits"}
    r = err(call(session, "submit_options", {"verdict": "fixed", "message": "ok", "clash_id": "C1",
                                             "options": [opt] * (tools.MAX_OPTIONS + 1)}), "bad_arguments")
    assert r["field"] == "options"


@pytest.mark.parametrize("edits", [[], "[]"])
def test_empty_edit_list(session, edits):
    err(call(session, "try_fix", {"clash_id": "C1", "edits": edits}), "bad_arguments")


# ---------------------------------------------------------------- wrong edit op / key, with suggestions

@pytest.mark.parametrize("op,guess", [("shift", "move"), ("Move", "move"), ("resise", "resize"),
                                      ("sleeve", "opening"), ("translate", "move")])
def test_wrong_edit_op_suggests_closest(session, op, guess):
    r = err(call(session, "try_fix", fix_args({"op": op, "element": "D1", "dz": -400})), "bad_arguments")
    assert r["field"] == "edits[0].op"
    assert r["did_you_mean"] == guess
    assert r["allowed"] == ["move", "resize", "opening"]
    assert f"unknown op '{op}'" in r["error"] and "allowed: move, resize, opening" in r["error"]
    assert f"did you mean '{guess}'?" in r["error"]


def test_wrong_op_key_name(session):
    r = err(call(session, "try_fix", fix_args({"type": "move", "element": "D1", "dz": -400})), "bad_arguments")
    assert r["field"] == "edits[0].op"
    assert "'type'" in r["error"] and "'op'" in r["error"]
    assert r["did_you_mean"] == "move"


def test_unknown_op_with_no_close_match(session):
    r = err(call(session, "try_fix", fix_args({"op": "teleport", "element": "D1"})), "bad_arguments")
    assert r.get("did_you_mean") is None
    assert "allowed: move, resize, opening" in r["error"]


def test_opening_with_element_key_suggests_through(session):
    r = err(call(session, "try_fix", fix_args({"op": "opening", "host": "B1", "element": "D1"})), "bad_arguments")
    assert r["did_you_mean"] == "through"


def test_geometry_unknown_op_message_suggests(session):
    """Direct geometry callers (web apply, solver) get the same suggestion in the violation detail."""
    r = tools.try_fix(session, "C1", [{"op": "shift", "element": "D1", "dz": -400}])
    v = r["violations"][0]
    assert v["code"] == "unknown_op"
    assert "allowed ops: move, resize, opening" in v["detail"] and "did you mean 'move'?" in v["detail"]


# ---------------------------------------------------------------- unknown ids

@pytest.mark.parametrize("bad,guess", [("d1", "D1"), ("D11", "D1"), ("DI", "D1"), ("supply", "D1")])
def test_unknown_element_suggests_close_id(session, bad, guess):
    r = err(call(session, "try_fix", fix_args({"op": "move", "element": bad, "dz": -400})), "unknown_element")
    assert r["field"] == "edits[0].element"
    assert r["did_you_mean"] == guess
    assert set(r["allowed"]) == {"B1", "D1"}
    assert session.tries == []


def test_geometry_unknown_element_detail_suggests(session):
    r = tools.try_fix(session, "C1", [{"op": "move", "element": "D11", "dz": -400}])
    v = r["violations"][0]
    assert v["code"] == "unknown_element"
    assert v["detail"].startswith("no such element") and "'D1'" in v["detail"]


def test_unknown_clash_suggests(session):
    r = err(call(session, "inspect_clash", {"clash_id": "c1x"}), "unknown_clash")
    assert r["allowed"] == ["C1"]
    r = err(call(session, "inspect_clash", {"clash_id": "C11"}), "unknown_clash")
    assert r["did_you_mean"] == "C1"


@pytest.mark.parametrize("name,guess", [("teleport", None), ("apply_fix", "try_fix"), ("tryfix", "try_fix"), ("list_clash", "list_clashes")])
def test_unknown_tool_lists_tools(session, name, guess):
    r = err(call(session, name, {}), "unknown_tool")
    assert r["allowed"] == list(tools.TOOLS)
    assert r.get("did_you_mean") == guess
    for t in tools.TOOLS:
        assert t in r["error"]


# ---------------------------------------------------------------- killed tool and timeouts

def test_killed_tool_is_caught_and_logged(session, monkeypatch, caplog):
    def boom(session, **kw):
        raise RuntimeError("geometry kernel died: /internal/path/secret.py line 42")

    monkeypatch.setitem(tools.TOOLS, "try_fix", boom)
    with caplog.at_level(logging.ERROR, logger="luna.tools"):
        r = call(session, "try_fix", {"clash_id": "C1", "edits": FIX})
    err(r, "tool_failed")
    assert "RuntimeError" in r["error"]
    assert "secret.py" not in json.dumps(r)  # no stack or internal detail in the model's message
    assert r["hint"]
    assert any("try_fix" in rec.getMessage() and "RuntimeError" in rec.getMessage() for rec in caplog.records)


def test_killed_tool_inline_mode(session, monkeypatch):
    monkeypatch.setenv("LUNA_TOOL_TIMEOUT_S", "0")
    monkeypatch.setitem(tools.TOOLS, "list_clashes", lambda session: 1 / 0)
    err(call(session, "list_clashes", {}), "tool_failed")


def test_internal_type_error_is_not_blamed_on_the_arguments(session, monkeypatch):
    def broken(session, clash_id):
        return len(None)  # a TypeError inside the tool, with valid arguments

    monkeypatch.setitem(tools.TOOLS, "inspect_clash", broken)
    err(call(session, "inspect_clash", {"clash_id": "C1"}), "tool_failed")


def test_tool_returning_garbage(session, monkeypatch):
    monkeypatch.setitem(tools.TOOLS, "list_clashes", lambda session: None)
    err(call(session, "list_clashes", {}), "tool_failed")


def test_slow_tool_times_out(session, monkeypatch, caplog):
    monkeypatch.setenv("LUNA_TOOL_TIMEOUT_S", "0.2")
    monkeypatch.setitem(tools.TOOLS, "list_clashes", lambda session: time.sleep(2) or {"clashes": []})
    t0 = time.perf_counter()
    with caplog.at_level(logging.WARNING, logger="luna.tools"):
        r = call(session, "list_clashes", {})
    assert time.perf_counter() - t0 < 1.5  # did not wait for the tool
    err(r, "tool_timeout")
    assert "0.2" in r["error"]
    assert any("timed out" in rec.getMessage() for rec in caplog.records)


def test_timeout_default_and_bad_env(monkeypatch):
    monkeypatch.delenv("LUNA_TOOL_TIMEOUT_S", raising=False)
    assert tools.tool_timeout_s() == 10.0
    monkeypatch.setenv("LUNA_TOOL_TIMEOUT_S", "soon")
    assert tools.tool_timeout_s() == 10.0


def test_fast_tool_under_limit(session, monkeypatch):
    monkeypatch.setenv("LUNA_TOOL_TIMEOUT_S", "5")
    assert call(session, "try_fix", {"clash_id": "C1", "edits": FIX})["ok"] is True


# ---------------------------------------------------------------- empty results and malformed scene data

def test_empty_clash_list_is_explicit(session):
    session.scene.elements.pop("B1")  # only the duct is left: nothing clashes
    r = call(session, "list_clashes", {})
    assert r["ok"] is True
    assert r["clashes"] == []
    assert "no open clashes" in r["note"].lower()


def test_unknown_clash_on_empty_scene(session):
    session.scene.elements.pop("B1")
    r = err(call(session, "inspect_clash", {"clash_id": "C1"}), "unknown_clash")
    assert r["allowed"] == []
    assert "no open clashes" in r["error"]


def test_scene_with_no_elements(session):
    session.scene.elements.clear()
    r = call(session, "list_clashes", {})
    assert r["ok"] is True and r["clashes"] == []


@pytest.mark.parametrize("box", [Box([0, 0, float("nan")], [1, 1, 1]), Box([0, 0, 0], [1, 1, float("inf")]),
                                 Box([0, 0, 0], [1, 1, 10 ** 15]), Box([0, 0], [1, 1]), None])
@pytest.mark.parametrize("name,args", [("list_clashes", {}), ("inspect_clash", {"clash_id": "C1"}),
                                       ("try_fix", {"clash_id": "C1", "edits": FIX})])
def test_malformed_scene_is_a_clean_error(session, box, name, args):
    session.scene.elements["D1"].box = box
    r = err(call(session, name, args), "bad_scene")
    assert r["field"] == "D1"


def test_element_that_is_not_an_element(session):
    session.scene.elements["X9"] = None
    r = err(call(session, "list_clashes", {}), "bad_scene")
    assert r["field"] == "X9"


def test_missing_element_referenced_by_clash(session, monkeypatch):
    """A clash that points at an element the scene no longer has: no traceback, a structured error."""
    monkeypatch.setattr(tools.geometry, "detect", lambda scene: [tools.geometry.Clash("C1", "B1", "GONE", "hard", 0,
                                                                                      [1, 1, 1], 25)])
    r = call(session, "list_clashes", {})
    err(r, "tool_failed")


# ---------------------------------------------------------------- shape compatibility

def test_success_results_carry_ok_true(session):
    assert call(session, "list_clashes", {})["ok"] is True
    assert call(session, "inspect_clash", {"clash_id": "C1"})["ok"] is True
    r = call(session, "submit_options", {"verdict": "no_verified_fix", "message": "none", "clash_id": "C1"})
    assert r["ok"] is True and r["accepted"] is True


def test_tool_level_errors_share_the_shape(session):
    """Errors raised inside the tools (not by the validator) use the same structure."""
    r = err(call(session, "submit_options", {"verdict": "fixed", "message": "ok", "clash_id": "C1",
                                             "options": [{"title": "Low", "why": "x",
                                                          "edits": [{"op": "move", "element": "D1", "dz": -500}]}]}),
            "option_not_verified")
    assert "rejected" in r["error"]
    call(session, "submit_options", {"verdict": "no_verified_fix", "message": "none", "clash_id": "C1"})
    err(call(session, "submit_options", {"verdict": "no_verified_fix", "message": "again", "clash_id": "C1"}),
        "already_submitted")


def test_bad_json_args(session):
    err(call(session, "inspect_clash", "{not json"), "bad_json")


def test_every_error_is_json_serialisable(session):
    for name, args in [("nope", {}), ("try_fix", {"clash_id": "C1", "edits": [{"op": "shift"}]}),
                       ("try_fix", {"clash_id": "C9", "edits": FIX}), ("inspect_clash", "[]")]:
        json.dumps(call(session, name, args))
