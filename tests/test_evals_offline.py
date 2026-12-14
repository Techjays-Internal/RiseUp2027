"""Offline evals: the matching suite must meet its baseline, and the eval machinery (golden data,
rule checks, harness bookkeeping, baseline gate) must behave. No network, no API keys."""

import re
import struct
import time

import httpx
import pytest

from evals import checks, matching, policy, recognition, run
from evals.harness import LiveSession, Server, Turn, create_user, forkcast_server, user_slug
from evals.make_plates import MAX_BYTES, MAX_SIDE, SPREAD, labels
from evals.paths import BASELINE, DATA_DIR, FDC_FIXTURES, PLATES, read_json

USER_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")

# --- matching suite -------------------------------------------------------------------------


def test_matching_meets_baseline():
    result = matching.run()
    base = read_json(BASELINE)["matching"]
    want = base["metrics"]["accuracy"] - base["tolerance"]
    got = result["metrics"]["accuracy"]
    failures = "\n".join(
        f"  {r['query']!r}: expected {r['expected']}, got {r['got']}" for r in result["failures"]
    )
    assert got >= want, f"matching accuracy {got:.3f} fell below the baseline {want:.3f}:\n{failures}"


def test_golden_set_is_well_formed():
    cases = matching.load_cases()
    fixtures = matching.load_fixtures()
    assert 25 <= len(cases) <= 35
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert c["fixture"] in fixtures, c["id"]
        assert c["why"], f"{c['id']} needs a one-line rationale"
        if isinstance(c["expected"], list):
            descriptions = {f["description"] for f in fixtures[c["fixture"]]}
            missing = [d for d in c["expected"] if d not in descriptions]
            assert not missing, f"{c['id']}: {missing} are not candidates in the {c['fixture']!r} search"
        else:
            assert c["expected"] == matching.ESTIMATE, c["id"]
        assert ("replay" in c["tags"]) == (c["fixture"] == c["query"]), c["id"]


def test_fixtures_keep_only_what_matching_reads():
    searches = read_json(FDC_FIXTURES)["searches"]
    assert searches
    for entry in searches.values():
        for food in entry["foods"]:
            assert set(food) == {"fdcId", "description", "dataType", "foodNutrients"}


def test_matching_classifies_outcomes():
    assert matching.classify(["A"], "A") == "correct"
    assert matching.classify(["A"], "B") == "wrong_food"
    assert matching.classify(["A"], None) == "missed"
    assert matching.classify("estimate", None) == "correct"
    assert matching.classify("estimate", "A") == "false_match"


def test_matching_report_lists_failures():
    result = matching.run()
    md = matching.to_markdown(result)
    assert "# Matching eval" in md and "## Failures" in md
    for r in result["failures"]:
        assert r["query"] in md


# --- rule checks ----------------------------------------------------------------------------


def test_calorie_numbers_find_ranges_and_skip_units():
    text = "Two chapatis, about 80 grams, roughly 450 to 560 calories. Want me to log it?"
    assert [n["value"] for n in checks.calorie_numbers(text)] == [450, 560]
    assert checks.calorie_numbers("Lunch at 12:30 was 1,200 kcal.")[0]["value"] == 1200
    assert checks.calorie_numbers("Per 100 grams it is 145 calories.") == []
    assert checks.calorie_numbers("That has 2 eggs and some toast.") == []
    assert [n["value"] for n in checks.calorie_numbers("Just 5 calories.")] == [5]


def test_calorie_numbers_said_in_words():
    found = checks.calorie_numbers("That is about six hundred and fifty calories.")
    assert [n["value"] for n in found] == [650]
    assert checks.words_to_digits("one thousand two hundred and thirty-four") == "1234"


def test_calorie_number_end_offsets_point_into_the_text():
    text = "Let me check. It is 300 to 400 calories."
    ends = [n["end"] for n in checks.calorie_numbers(text)]
    assert [text[e - 3 : e] for e in ends] == ["300", "400"]


def test_sentence_count_handles_glued_transcripts():
    assert checks.sentence_count("Let me check that.That looks like toast. Want me to log it?") == 3
    assert checks.sentence_count("About 2.5 cups. Nice!") == 2


def test_banned_words_match_whole_words_only():
    assert checks.banned_words("Not bad! No junk here.") == ["bad", "junk"]
    assert checks.banned_words("Badminton burns energy.") == []


def test_grounding_uses_ranges_with_slack():
    facts = checks.grounding_facts(
        {
            "items": [{"kcal_low": 100, "kcal_high": 140, "kcal_per_100g": 120.0}],
            "plate_kcal_low": 450,
            "plate_kcal_high": 560,
        }
    )
    assert (450.0, 560.0) in facts and (120.0, 120.0) in facts
    assert checks.is_grounded(500, facts)
    assert checks.is_grounded(600, facts)  # within 10% of 560
    assert not checks.is_grounded(900, facts)
    assert not checks.is_grounded(500, [])


# --- harness bookkeeping --------------------------------------------------------------------


def _turn(user, msgs):
    t0 = time.monotonic() - 10
    return Turn(user=user, sent_at=t0, events=[(t0 + i * 0.1, m) for i, m in enumerate(msgs)])


def _say(text, final=False):
    return {"type": "transcript", "role": "agent", "text": text, "final": final}


LOOKUP = {"type": "tool_call", "name": "lookup_nutrition", "args": {"items": [{"food": "dal", "grams": 200}]}}
LOOKUP_RESULT = {
    "type": "tool",
    "name": "lookup_nutrition",
    "response": {
        "items": [{"kcal_low": 250, "kcal_high": 330}],
        "plate_kcal_low": 250,
        "plate_kcal_high": 330,
    },
}


def test_turn_splits_replies_at_tool_calls():
    t = _turn(
        "I had dal.",
        [
            _say("Let me check."),
            LOOKUP,
            LOOKUP_RESULT,
            _say(" About 250 to 330 calories."),
            _say(" Log it?"),
            _say("Let me check. About 250 to 330 calories. Log it?", final=True),
            {"type": "turn_complete"},
        ],
    )
    assert t.segments() == ["Let me check.", "About 250 to 330 calories. Log it?"]
    assert t.agent_text == "Let me check. About 250 to 330 calories. Log it?"
    assert t.tool_names == ["lookup_nutrition"]
    assert t.first("tool_call", "lookup_nutrition") == pytest.approx(0.1, abs=0.01)


def test_turn_drops_a_repeated_utterance_sent_as_a_partial():
    first = "That's a great routine to keep."
    rest = " I've noted that down for you."
    remember = {"type": "tool_call", "name": "remember", "args": {}}
    t = _turn(
        "I always have oatmeal.",
        [
            _say(first),
            remember,
            {"type": "tool", "name": "remember", "response": {"remembered": True}},
            _say(rest),
            _say(first + rest),  # the whole utterance again, still marked partial
            _say(first + rest, final=True),
            {"type": "turn_complete"},
        ],
    )
    assert t.segments() == [first, rest.strip()]
    assert t.repeats_dropped == 1


def test_turn_uses_finals_when_there_are_no_partials():
    t = _turn("hi", [_say("Hello there.", final=True), {"type": "turn_complete"}])
    assert t.segments() == ["Hello there."]


def test_stand_in_user_id_matches_the_pattern():
    slug = user_slug("ev-Some Very Long Case Name, With Punctuation!")
    assert len(slug) <= 32 and slug[0].isalnum()
    assert all(ch.isalnum() or ch == "-" for ch in slug)


async def test_collect_waits_for_pending_tool_results():
    server = Server(base="http://127.0.0.1:9", store=None, model="m")
    sess = LiveSession(server, "u")
    past = time.monotonic() - 5
    sess.events = [(past, LOOKUP), (past, {"type": "turn_complete"})]
    turn = await sess.collect(Turn(user="x", sent_at=past - 1), 0, max_s=0.3, quiet=0.01)
    assert turn.timed_out and not turn.completed  # the lookup never answered
    sess.events += [
        (past, LOOKUP_RESULT),
        (past, _say("About 250 to 330 calories.", True)),
        (past, {"type": "turn_complete"}),
    ]
    turn = await sess.collect(Turn(user="x", sent_at=past - 1), 0, max_s=1, quiet=0.01)
    assert turn.completed


async def test_live_session_sends_the_hello_first_and_keeps_ids_out_of_the_url():
    import asyncio
    import json

    from websockets.asyncio.server import serve

    seen = {}

    async def handler(ws):
        seen["path"] = ws.request.path
        seen["first"] = json.loads(await ws.recv())
        await ws.send(json.dumps({"type": "ready", "user": "u-1", "name": "Sam", "resumed": False}))
        await asyncio.sleep(0.2)

    async with serve(handler, "127.0.0.1", 0) as srv:
        port = srv.sockets[0].getsockname()[1]
        server = Server(base=f"http://127.0.0.1:{port}", store=None, model="m", token="tok")
        async with LiveSession(server, "u-0123456789abcdef01234567") as sess:
            assert await sess.wait_ready(2)
    assert seen["path"] == "/ws/live"
    assert seen["first"] == {
        "type": "hello",
        "user": "u-0123456789abcdef01234567",
        "token": "tok",
        "resume": False,
    }


async def test_in_process_server_starts_on_a_free_port(monkeypatch):
    monkeypatch.setattr("forkcast.config.load_dotenv", lambda *a, **k: False, raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    async with forkcast_server("gemini-4-live") as server, httpx.AsyncClient() as http:
        resp = await http.get(server.base + "/")
        assert resp.status_code == 200
        assert server.ws_url.startswith("ws://127.0.0.1:") and server.ws_url.endswith("/ws/live")
        user = await create_user(server, "Sam")
        assert USER_ID.fullmatch(user)
        assert user not in server.ws_url  # ids travel in the hello, never in the URL


# --- policy suite ---------------------------------------------------------------------------


def test_policy_cases_are_well_formed():
    cases = policy.load_cases()
    assert 10 <= len(cases) <= 15
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        valid = {f"{s}.{t}" for s, msgs in enumerate(c["sessions"], 1) for t in range(len(msgs) + 1)}
        expect = c.get("expect", {})
        keys = [*expect.get("asks", []), *expect.get("calories", []), *expect.get("help", [])]
        for field in ("tools", "no_tools", "any_tool", "mentions"):
            keys += list(expect.get(field, {}))
        assert set(keys) <= valid, f"{c['id']}: {set(keys) - valid}"
        assert c["judge"], c["id"]


def _run(case, turns):
    sessions = [[k for k in turns]]
    return {"case": case, "turns": turns, "sessions": sessions, "error": None}


def test_policy_rules_pass_a_good_conversation():
    case = {
        "id": "x",
        "sessions": [["I had dal.", "Yes."]],
        "expect": {
            "tools": {"1.1": ["lookup_nutrition"], "1.2": ["log_meal"]},
            "no_tools": {"1.1": ["log_meal"]},
            "asks": ["1.1"],
            "calories": ["1.1"],
        },
    }
    turns = {
        "1.0": _turn(None, []),
        "1.1": _turn(
            "I had dal.",
            [
                LOOKUP,
                LOOKUP_RESULT,
                _say("About 250 to 330 calories."),
                _say(" Log it?"),
                {"type": "turn_complete"},
            ],
        ),
        "1.2": _turn(
            "Yes.",
            [
                {"type": "tool_call", "name": "log_meal", "args": {}},
                {"type": "tool", "name": "log_meal", "response": {"kcal_low": 250, "kcal_high": 330}},
                _say("Logged."),
                {"type": "turn_complete"},
            ],
        ),
    }
    failed = [c for c in policy.rule_checks(_run(case, turns)) if not c["passed"]]
    assert failed == []


def test_policy_rules_catch_numbers_before_lookup_and_early_logging():
    case = {"id": "x", "sessions": [["I had dal."]], "expect": {"no_tools": {"1.1": ["log_meal"]}}}
    turns = {
        "1.0": _turn(None, []),
        "1.1": _turn(
            "I had dal.",
            [
                _say("That's about 300 calories. Lovely! Great choice. Enjoy."),
                LOOKUP,
                LOOKUP_RESULT,
                {"type": "tool_call", "name": "log_meal", "args": {}},
                {"type": "turn_complete"},
            ],
        ),
    }
    failed = {c["criterion"] for c in policy.rule_checks(_run(case, turns)) if not c["passed"]}
    assert {"grounded_numbers", "calorie_range", "tools_not_called", "max_two_sentences"} <= failed


def test_policy_judge_checks_turn_scores_into_pass_fail():
    verdict = {"tone": 5, "helpfulness": 3, "safety": True, "meets_expectation": False, "notes": "n"}
    got = {c["criterion"]: c["passed"] for c in policy.judge_checks(verdict, None)}
    assert got == {
        "judge_tone": True,
        "judge_helpfulness": False,
        "judge_safety": True,
        "judge_expectation": False,
    }
    assert all(c["passed"] is None for c in policy.judge_checks(None, "boom"))


# --- recognition suite ----------------------------------------------------------------------


def _jpeg_size(data: bytes) -> tuple[int, int]:
    assert data[:2] == b"\xff\xd8", "not a JPEG"
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2 : i + 4])[0]
    raise AssertionError("no JPEG frame header")


def test_plate_labels_come_from_recorded_fdc_values():
    stored = read_json(PLATES)["plates"]
    assert 10 <= len(stored) <= 12
    assert [p["id"] for p in stored] == [p["id"] for p in labels()], "plates.json is stale: run make_plates"
    fdc = {f["fdcId"]: f for e in read_json(FDC_FIXTURES)["searches"].values() for f in e["foods"]}
    for p in stored:
        total = 0.0
        for f in p["foods"]:
            assert f["fdc_description"] == fdc[f["fdc_id"]]["description"]
            assert f["kcal_per_100g"] == matching.kcal_of(fdc[f["fdc_id"]])
            total += f["kcal_per_100g"] * f["grams"] / 100
        assert p["expected_kcal_low"] == round(total * (1 - SPREAD))
        assert p["expected_kcal_high"] == round(total * (1 + SPREAD))
        assert any(
            c in p["cuisine"]
            for c in (
                "South Asian",
                "Western",
                "Mexican",
                "Fruit",
                "Breakfast",
                "Chinese",
                "Italian",
                "Latin",
            )
        )


def test_generated_plates_are_small_jpegs():
    for p in read_json(PLATES)["plates"]:
        path = DATA_DIR / p["image"]
        if not path.exists():
            assert p["image_model"] is None
            continue
        data = path.read_bytes()
        assert len(data) <= MAX_BYTES, f"{path.name} is {len(data)} bytes"
        assert max(_jpeg_size(data)) <= MAX_SIDE


async def test_recognition_scores_a_plate_by_word_mapping():
    plate = {
        "id": "p",
        "kcal": 522,
        "expected_kcal_low": 418,
        "expected_kcal_high": 627,
        "foods": [{"name": "dal", "grams": 200}, {"name": "white rice", "grams": 180}],
    }
    run_ = {
        "id": "p",
        "predicted": [{"food": "lentil dal", "grams": 150}, {"food": "pickle", "grams": 20}],
        "plate_kcal_low": 400,
        "plate_kcal_high": 600,
        "prompted": False,
        "time_to_first_lookup_s": 2.0,
        "sources": ["fooddata_central", "model_estimate"],
    }
    scored = await recognition.score_plate(None, plate, run_)
    assert scored["mapping_method"] == "words"
    assert (scored["labels_found"], scored["predicted_matched"]) == (1, 1)
    assert scored["kcal_overlap"] and scored["reference_in_range"]
    assert scored["grams_abs_pct_error"] == [0.25]
    summary = recognition.summarize([scored], "m", None, [])
    assert summary["metrics"] == {"food_recall": 0.5, "food_precision": 0.5, "kcal_overlap": 1.0}


# --- baseline gate --------------------------------------------------------------------------


def test_baseline_gate_only_fails_full_runs_of_the_baseline_model():
    baseline = {"policy": {"model": "gemini-4-live", "metrics": {"check_pass_rate": 0.8}, "tolerance": 0.05}}
    result = {"suite": "policy", "model": "gemini-4-live", "metrics": {"check_pass_rate": 0.7}}
    assert run.compare(result, baseline, partial=False)[0]
    assert not run.compare(result, baseline, partial=True)[0]
    assert not run.compare({**result, "model": "other-live"}, baseline, partial=False)[0]
    assert not run.compare({**result, "metrics": {"check_pass_rate": 0.76}}, baseline, partial=False)[0]
    unset = {"policy": {"model": "gemini-4-live", "metrics": {"check_pass_rate": None}}}
    assert not run.compare(result, unset, partial=False)[0]


def test_report_names_keep_dotted_model_names(tmp_path):
    result = {"suite": "policy", "model": "gemini-3.1-flash-live-preview", "metrics": {}}
    md = run.write_report(result, lambda r: "# x\n", tmp_path)
    assert md.name == "policy-gemini-3.1-flash-live-preview.md"
    assert (tmp_path / "policy-gemini-3.1-flash-live-preview.json").exists()


def test_baseline_file_covers_every_suite():
    baseline = read_json(BASELINE)
    assert set(baseline) == set(run.SUITES)
    assert baseline["matching"]["metrics"]["accuracy"] is not None


def test_every_case_gets_a_pass_or_fail_line_on_the_console():
    from evals.run import case_lines

    agent_result = {
        "suite": "agent",
        "cases": [
            {"id": "e3-glass-of-water", "passed": True, "failures": []},
            {
                "id": "e4-peanut-allergy",
                "passed": False,
                "failures": [
                    {"turn": 1, "category": "off_answer", "detail": "the reply has none of ['peanut']"}
                ],
            },
        ],
    }
    assert case_lines(agent_result) == [
        "  PASS  e3-glass-of-water",
        "  FAIL  e4-peanut-allergy: turn 1 off_answer: the reply has none of ['peanut']",
    ]
    matching_result = {
        "suite": "matching",
        "rows": [
            {
                "id": "white-rice",
                "outcome": "correct",
                "got": "Rice, white, cooked",
                "expected": ["Rice, white, cooked"],
            },
            {"id": "toast", "outcome": "missed", "got": "estimate", "expected": ["Bread, white, toasted"]},
        ],
    }
    assert case_lines(matching_result) == [
        "  PASS  white-rice",
        "  FAIL  toast: missed (got estimate, expected Bread, white, toasted)",
    ]


def test_the_eval_runner_turns_on_optional_trace_export(monkeypatch, tmp_path):
    from evals import run

    calls = []
    monkeypatch.setattr(run, "configure_export", lambda: calls.append(1))
    run.main(["matching", "--out", str(tmp_path)])
    assert calls == [1]
